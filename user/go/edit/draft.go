package main

import (
	"errors"
	"strings"

	"virelai/settings"
	"virelai/vi"
)

// One slot per possible open buffer, per principal. Never follow the movable
// data root: its fallback would put unsaved text on the host share.
const (
	draftRoot     = settings.DataRootDisk + "/GOEDIT"
	draftSlots    = bufMax
	draftMagic    = "GOEDIT\x01"
	draftPathMax  = 512
	draftBytesMax = len(draftMagic) + 4 + 8 + 4 + 8 + 2 + 4 + draftPathMax + maxBuffer + 8
)

var (
	errDraftUnavailable = errors.New("draft storage unavailable")
	errDraftFull        = errors.New("draft storage full")
	errDraftInvalid     = errors.New("invalid draft")
	errDraftStale       = errors.New("draft generation changed")
)

// The base is the last load or save, not the older undo anchor (doc.base).
type draftRecord struct {
	path       string
	generation uint64
	baseLen    int
	baseHash   uint64
	buf        []byte
}

func (r draftRecord) valid() bool {
	return r.path != "" && len(r.path) <= draftPathMax && !strings.ContainsRune(r.path, 0) &&
		!strings.HasPrefix(r.path, draftRoot+"/") && r.generation != 0 &&
		r.baseLen >= 0 && r.baseLen <= maxBuffer && len(r.buf) <= maxBuffer
}

func (r draftRecord) encode(uid uint32) []byte {
	w := enc{out: make([]byte, 0, draftBytesMax-maxBuffer+len(r.buf))}
	w.bytes([]byte(draftMagic))
	w.u32(int(uid))
	w.u64(r.generation)
	w.u32(r.baseLen)
	w.u64(r.baseHash)
	w.u16(len(r.path))
	w.u32(len(r.buf))
	w.bytes([]byte(r.path))
	w.bytes(r.buf)
	w.u64(fnv1a64(w.out))
	return w.out
}

func decodeDraft(b []byte, uid uint32) (draftRecord, error) {
	d := dec{b: b}
	if len(b) > draftBytesMax || string(d.take(len(draftMagic))) != draftMagic || d.u32() != int(uid) {
		return draftRecord{}, errDraftUnavailable
	}
	r := draftRecord{generation: d.u64(), baseLen: d.u32(), baseHash: d.u64()}
	pathLen, size := d.u16(), d.u32()
	r.path = string(d.take(pathLen))
	r.buf = d.take(size)
	sum := d.u64()
	if d.bad || d.off != len(b) || !r.valid() || sum != fnv1a64(b[:len(b)-8]) {
		return draftRecord{}, errDraftUnavailable
	}
	return r, nil
}

// ReadFileAll clamps at maxBuffer. Read one byte past the record bound so
// even a full-size document can carry its header and reject trailing data.
func readDraft(path string, uid uint32) (draftRecord, error) {
	h, rc := vi.FileOpen(path, vi.ModeRead)
	if rc == vi.ErrFileNotFound {
		return draftRecord{}, nil
	}
	if rc < 0 {
		return draftRecord{}, errDraftUnavailable
	}
	defer vi.FileClose(uint32(h))
	var b []byte
	var chunk [4096]byte
	for len(b) <= draftBytesMax {
		n, rc := vi.FileRead(uint32(h), chunk[:min(len(chunk), draftBytesMax+1-len(b))])
		if rc < 0 {
			return draftRecord{}, errDraftUnavailable
		}
		if n == 0 {
			return decodeDraft(b, uid)
		}
		b = append(b, chunk[:n]...)
	}
	return draftRecord{}, errDraftUnavailable
}

type draftStore struct {
	uid   uint32
	slots [draftSlots]draftRecord
}

func (s *draftStore) name(i int) string {
	return draftRoot + "/" + vi.Itoa64(int64(s.uid)) + "-" + vi.Itoa64(int64(i))
}

// An unmounted disk and a free slot both return ENOENT. Probe the volume
// first. Keep readable drafts available even if a sibling is unreadable.
func scanDrafts() (draftStore, error) {
	uid, _, ok := vi.Principal()
	// VLFS creates unowned, world-readable files for UID zero.
	if !ok || uid == 0 || !settings.DiskMounted() {
		return draftStore{}, errDraftUnavailable
	}
	s := draftStore{uid: uid}
	var err error
	for i := range s.slots {
		r, e := readDraft(s.name(i), uid)
		if e != nil {
			err = e
		}
		s.slots[i] = r
	}
	return s, err
}

// expected is zero for a new draft. The caller serializes edits to the same
// document under its lease. Distinct documents can race for an empty slot,
// so only a matching generation may use replacement.
func checkpointDraft(d *doc, expected uint64) (uint64, error) {
	r := draftRecord{path: d.path, generation: expected + 1, baseLen: d.diskLen, baseHash: d.diskHash, buf: d.buf}
	if !d.dirty || !r.valid() {
		return 0, errDraftInvalid
	}
	s, err := scanDrafts()
	if err != nil {
		return 0, err
	}
	var free []string
	for i, old := range s.slots {
		if old.path == "" {
			free = append(free, s.name(i))
		} else if old.path == d.path {
			if expected != old.generation {
				return 0, errDraftStale
			}
			if vi.WriteFileSafe(s.name(i), r.encode(s.uid)) < 0 {
				return 0, errDraftUnavailable
			}
			return r.generation, nil
		}
	}
	if expected != 0 {
		return 0, errDraftStale
	}
	if len(free) == 0 {
		return 0, errDraftFull
	}
	h, rc := vi.FileOpen(draftRoot, vi.ModeWrite|vi.ModeCreate|vi.ModeDir)
	if rc >= 0 {
		vi.FileClose(uint32(h))
	} else if rc != vi.ErrFileExists {
		return 0, errDraftUnavailable
	}
	// A stale discard must not match a new draft after removal and reuse.
	var seed [8]byte
	if n, err := vi.Random(seed[:]); err != nil || n != len(seed) {
		return 0, errDraftUnavailable
	}
	r.generation = ((&dec{b: seed[:]}).u64() >> 1) + 1
	_, rc = vi.WriteFileNoOverwriteAny(free, r.encode(s.uid))
	if rc < 0 {
		return 0, errDraftUnavailable
	}
	return r.generation, nil
}

func removeDraft(path string, generation uint64) error {
	s, err := scanDrafts()
	for i, r := range s.slots {
		if r.path == "" || r.path != path {
			continue
		}
		if r.generation != generation {
			return errDraftStale
		}
		if rc := vi.FileDelete(s.name(i)); rc < 0 && rc != vi.ErrFileNotFound {
			return errDraftUnavailable
		}
		return nil
	}
	return err
}
