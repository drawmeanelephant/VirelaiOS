// M69f1 (#1537): persistent recall — the shell's own history file at the
// host seam, moved wholesale out of user/go/sh/main.go with the M73b split
// (issue #1626): the front-end drives it, the host tests test it, so it
// belongs to the core.
//
// The monitor's HISTORY.TXT (M18 T4) belongs to the kernel actor; GOSH's
// recall was session-only, so a reboot cost the Up arrow. This is the
// shell's own file on the same share: a different name, the same
// one-line-per-entry LF shape, so a human can cat it and neither writer can
// clobber the other.
package shlib

import (
	"encoding/base64"
	"strings"

	"virelai/settings"
	"virelai/vi"
)

const (
	// M69f1 (#1537): the shell's own persistent history. NOT the monitor's
	// HISTORY.TXT -- mixing the kernel actor's `virelai>` verbs into GOSH's
	// Up-arrow recall would be worse than no persistence at all.
	histName = "GOSH-HISTORY.TXT"
	// M69f1 (#1537) D3: persistence is best-effort. ONE line, once, and the
	// session continues -- a share that refuses the write must not end a
	// shell.
	markerHistFail = "gosh: history not persisted"
	// M100f (#2311): the data-root lines — printed once per process at the
	// latched resolution, and only when the row opted in. `not_mounted` is
	// the kernel's named refusal for an absent VLFS mount (ADR 0050 D6).
	markerHistRoot         = "gosh: data_root=/disk"
	markerHistRootFallback = "gosh: data_root=disk but /disk not_mounted; using /host"
)

// histPath is where the history file lives this boot: the share path unless
// the data_root row opted in AND a VLFS data disk mounted (M100f, ADR 0050
// D6). Resolved lazily on first use and latched — the mount table is fixed
// for a boot, and a mid-session `data_root` flip must not split one shell's
// history across two volumes.
var histPath = settings.DataRootHost + "/" + histName

// histResolved latches the boot's resolution; histResolve is the seam itself
// (a var so host tests pin the disk and fallback legs).
var histResolved bool
var histResolve = func() (string, bool) {
	return settings.Load().ResolveDataRoot()
}

func resolveHistPath() {
	if histResolved {
		return
	}
	histResolved = true
	root, fellBack := histResolve()
	if root == "" {
		root = settings.DataRootHost
	}
	histPath = root + "/" + histName
	switch {
	case fellBack:
		vi.ConsoleLine(markerHistRootFallback)
	case root == settings.DataRootDisk:
		vi.ConsoleLine(markerHistRoot)
	}
}

// Reserve a non-text prefix, not printable shell syntax. Escape the prefix
// itself and a final CR, which a legacy CRLF reader would otherwise strip.
const historyTag = "\x00GOSH1:"

var maxHistoryRecord = len(historyTag) + base64.StdEncoding.EncodedLen(maxLineBytes) + 1 // LF
var maxHistoryBytes = historyMax * maxHistoryRecord

func appendRecord(dst []byte, line string) []byte {
	if strings.Contains(line, "\n") || strings.HasSuffix(line, "\r") || strings.HasPrefix(line, historyTag) {
		dst = append(dst, historyTag...)
		dst = base64.StdEncoding.AppendEncode(dst, []byte(line))
	} else {
		dst = append(dst, line...)
	}
	return append(dst, '\n')
}

type historyDecoder struct {
	ring       *History
	row        []byte
	rows, size int
}

func (d *historyDecoder) consume(chunk []byte) {
	d.size += len(chunk)
	for _, c := range chunk {
		if c != '\n' {
			// Retain one overflow byte to reject the entire oversized row.
			if len(d.row) <= maxHistoryRecord {
				d.row = append(d.row, c)
			}
			continue
		}
		d.rows++
		if len(d.row) > maxHistoryRecord {
			d.row = d.row[:0]
			continue
		}
		line := strings.TrimSuffix(string(d.row), "\r")
		d.row = d.row[:0]
		if payload, ok := strings.CutPrefix(line, historyTag); ok {
			raw, err := base64.StdEncoding.DecodeString(payload)
			if err != nil {
				continue
			}
			line = string(raw)
		}
		d.ring.Push(line)
	}
}

// HistoryReader streams to EOF in both frontends. ReadFileAll can return
// a successful prefix, which is not a safe basis for compaction.
type HistoryReader struct{}

func (HistoryReader) ReadHistory(path string, consume func([]byte)) error {
	fd, rc := vi.FileOpen(path, vi.ModeRead)
	if rc == -vi.ErrENOENT {
		return nil
	}
	if rc < 0 {
		return NewOpenError(path, vi.ErrnoName(rc))
	}
	defer vi.FileClose(uint32(fd))
	buf := make([]byte, 4096)
	for {
		n, rc := vi.FileRead(uint32(fd), buf)
		if rc < 0 {
			return NewOpenError(path, vi.ErrnoName(rc))
		}
		if n == 0 {
			return nil
		}
		consume(buf[:n])
	}
}

type histStore interface {
	ReadHistory(path string, consume func([]byte)) error
	WriteFile(path string, b []byte, appendMode bool) error
}

// HistorySink tracks the physical file, including rows collapsed by Push.
type HistorySink struct {
	last             string
	rows, size       int
	torn, unreadable bool
	warned           bool // the one-line failure report is emitted at most once
}

// LoadHistory seeds the ring from the share. A missing file is an empty
// ring, not an error; a read failure is treated the same way (D3: the file
// is a convenience, and a share that cannot answer must not stop the boot).
func LoadHistory(st histStore, h *History, s *HistorySink) {
	resolveHistPath()
	var loaded History
	d := historyDecoder{ring: &loaded}
	if err := st.ReadHistory(histPath, d.consume); err != nil {
		s.unreadable = true
		return
	}
	*h = loaded
	*s = HistorySink{rows: d.rows, size: d.size, torn: len(d.row) != 0}
	if len(h.entries) > 0 {
		s.last = h.entries[len(h.entries)-1]
	}
}

// SaveHistory appends one submitted line and keeps the file inside the ring
// bound (D2). Runs AFTER the editor pushed the line into the ring, so the
// ring is the writer's source of truth: once the appends alone would push
// the file past the bound, it is rewritten whole from the ring, which has
// already dropped the oldest lines.
func SaveHistory(st histStore, h *History, line string, s *HistorySink) {
	resolveHistPath()
	// Idempotent: the editor already pushed this line when it submitted, so
	// this is a no-op in the shell and the reason the function is honest on
	// its own in a test.
	h.Push(line)
	if line == "" || len(line) > maxLineBytes || line == s.last {
		return
	}
	if s.unreadable {
		s.warn()
		return
	}
	b := appendRecord(nil, line)
	rows, size := s.rows+1, s.size+len(b)
	// Both hosts publish replacements safely. Never append after a torn
	// record: its bytes would become part of the next command.
	appendMode := !s.torn && rows <= historyMax && size <= maxHistoryBytes
	if !appendMode {
		b = b[:0]
		for _, entry := range h.entries {
			b = appendRecord(b, entry)
		}
		rows, size = len(h.entries), len(b)
	}
	if err := st.WriteFile(histPath, b, appendMode); err != nil {
		s.torn = true
		s.warn()
		return
	}
	s.last, s.rows, s.size, s.torn = line, rows, size, false
}

// warn reports a persistence failure ONCE, on one serial line, and never
// ends the session (D3).
func (s *HistorySink) warn() {
	if s.warned {
		return
	}
	s.warned = true
	vi.ConsoleLine(markerHistFail)
}
