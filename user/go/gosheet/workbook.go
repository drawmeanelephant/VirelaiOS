// M224b (#4104): the native workbook container of ADR 0063 — magic,
// container version, CRC-32/IEEE, then the sheet envelope byte-for-byte.
// Decode is total and ordered: no cell, format, cursor or scroll state
// moves until every container and envelope rule has passed.
package main

import (
	"encoding/binary"
	"hash/crc32"

	"virelai/mime"
	"virelai/vi"
)

const (
	workbookMagic   = "VLSHEET\x00"
	workbookVersion = 1
	workbookHdrLen  = 13 // magic(8) + version(1) + crc32(4)
)

// The guest file seams, substitutable in host tests (the GOPAINT precedent).
var (
	wbOpenFile  = vi.FileOpen
	wbReadFile  = vi.FileRead
	wbCloseFile = vi.FileClose
	wbWriteSafe = vi.WriteFileSafe
	wbExists    = vi.FileExists
)

// encodeWorkbook serializes the live sheet as one ADR 0063 v1 container.
// The body is the same v2 envelope session state uses, but the file budget
// is the larger native-document budget: header + body may exactly fill
// vi.MaxFileBytes. refusal is empty on success.
func encodeWorkbook(a *app) (out []byte, refusal string) {
	body := a.encodeStateLimit(vi.MaxFileBytes - workbookHdrLen)
	if body == nil {
		return nil, "workbook_too_large"
	}
	out = make([]byte, workbookHdrLen+len(body))
	copy(out[:8], workbookMagic)
	out[8] = workbookVersion
	binary.LittleEndian.PutUint32(out[9:13], crc32.ChecksumIEEE(body))
	copy(out[workbookHdrLen:], body)
	return out, ""
}

// decodeWorkbook is ADR 0063 D1's ordered total decode. The empty refusal
// means the state is fully validated; every failure is one D2 token.
func decodeWorkbook(b []byte) (st *sheetState, refusal string) {
	if len(b) > vi.MaxFileBytes {
		return nil, "workbook_too_large"
	}
	if len(b) < 8 {
		return nil, "truncated"
	}
	if string(b[:8]) != workbookMagic {
		return nil, "bad_magic"
	}
	if len(b) < 9 {
		return nil, "truncated"
	}
	switch {
	case b[8] == 0:
		return nil, "malformed"
	case b[8] > workbookVersion:
		return nil, "unsupported_version"
	}
	if len(b) < workbookHdrLen+1 {
		return nil, "truncated"
	}
	want := binary.LittleEndian.Uint32(b[9:13])
	if crc32.ChecksumIEEE(b[workbookHdrLen:]) != want {
		return nil, "crc_mismatch"
	}
	return decodeStateDetail(b[workbookHdrLen:])
}

// readWorkbookFile reads at most MaxFileBytes+1 bytes. The one-byte probe
// is how an exactly-at-cap workbook remains distinct from an oversized one:
// vi.ReadFileAll's max clamp cannot express that boundary.
func readWorkbookFile(path string) ([]byte, int64) {
	h, r := wbOpenFile(path, vi.ModeRead)
	if r < 0 {
		return nil, r
	}
	defer wbCloseFile(uint32(h))
	limit := vi.MaxFileBytes + 1
	out := make([]byte, 0, 8192)
	buf := make([]byte, 4096)
	for len(out) < limit {
		n, rr := wbReadFile(uint32(h), buf)
		if rr < 0 {
			return out, rr
		}
		if n == 0 {
			break
		}
		take := n
		if len(out)+take > limit {
			take = limit - len(out)
		}
		out = append(out, buf[:take]...)
		if take < n {
			break
		}
	}
	return out, 0
}

// workbookSniffed is the app's document-dispatch question, answered by the
// central MIME table rather than a private extension rule: magic beats the
// name, .sheet is the extension fallback, and a corrupt .sheet still reaches
// the workbook decoder so the refusal is named there.
func workbookSniffed(path string) bool {
	head, rc := vi.ReadFileAll(path, mime.HeadBytes)
	return rc >= 0 && mime.Sniff(path, head) == mime.Workbook
}

// openWorkbookPath reads, validates, and only then replaces the live sheet.
// A refusal leaves the old document byte-for-byte intact.
func (a *app) openWorkbookPath(path string) bool {
	b, rc := readWorkbookFile(path)
	if rc < 0 {
		vi.ConsoleLine(markerBook + "open refused read rc=" + vi.Itoa64(rc))
		return false
	}
	st, refusal := decodeWorkbook(b)
	if refusal != "" {
		vi.ConsoleLine(markerBook + "open refused " + refusal)
		return false
	}
	a.sheet = sheetFromState(st)
	a.applyStateView(st)
	a.ring = undoRing{}
	a.markOn = false
	a.lastCycle = ""
	a.docPath = path
	a.setDirty(false)
	vi.ConsoleLine(markerBook + "open " + path + " cells=" +
		vi.Itoa64(int64(a.sheet.filled())) + " fmts=" +
		vi.Itoa64(int64(a.sheet.fmtCount())))
	vi.ConsoleLine(markerBook + "formulas " + workbookFormulaReport(a.sheet))
	a.syncBar()
	return true
}

// workbookFormulaReport is the load receipt's deterministic formula view:
// row-major cell names with their exact raw source, bounded like the other
// recalc reports so a dense sheet cannot flood serial. It is a receipt,
// never the decode authority — sheetFromState has already recalculated the
// validated model by the time it prints.
func workbookFormulaReport(s *Sheet) string {
	n, shown := 0, 0
	out := ""
	for _, r := range s.sortedRefs() {
		raw := s.raw(r)
		if len(raw) == 0 || raw[0] != '=' {
			continue
		}
		n++
		if shown < 4 {
			if shown != 0 {
				out += " "
			}
			// The receipt is bounded even though a valid workbook cell may be
			// far larger than the interactive edit line. The decoded cell keeps
			// the exact bytes; only this serial excerpt truncates.
			shownRaw := raw
			if len(shownRaw) > 96 {
				shownRaw = shownRaw[:93] + "..."
			}
			out += r.String() + "='" + shownRaw + "'->" + display(s.cells[r].val)
			shown++
		}
	}
	report := "n=" + vi.Itoa64(int64(n))
	if shown != 0 {
		report += " " + out
	}
	if n > shown {
		report += " +" + vi.Itoa64(int64(n-shown)) + " more"
	}
	return report
}

// saveWorkbook publishes the native workbook through the crash-safe
// temp+fsync+replace path. Only a successful publish changes the document
// association or the dirty bit.
func (a *app) saveWorkbook(path string) bool {
	enc, refusal := encodeWorkbook(a)
	if refusal != "" {
		vi.ConsoleLine(markerBook + "save refused " + refusal)
		return false
	}
	if rc := wbWriteSafe(path, enc); rc != 0 {
		vi.ConsoleLine(markerBook + "save refused rc=" + vi.Itoa64(rc))
		return false
	}
	a.docPath = path
	a.setDirty(false)
	vi.ConsoleLine(markerBook + "save " + path + " n=" + vi.Itoa64(int64(len(enc))))
	return true
}
