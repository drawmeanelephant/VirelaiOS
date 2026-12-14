package main

import (
	"bytes"
	"reflect"
	"strings"
	"testing"
	"unsafe"

	"virelai/vi"
)

// Keep the editor's file ABI fake below the real SDK read, sync and rename
// paths. Only the volume, principal and fault injection are draft-specific.
type draftDisk struct {
	*editKernel
	uid         byte
	offline     bool
	failReplace bool
	editorIO    bool
	writes      int
}

func installDraftDisk(t *testing.T) *draftDisk {
	d := &draftDisk{editKernel: installEditKernel(t, 1), uid: 7}
	file := vi.SyscallHookForTest()
	var seed byte
	vi.SetSyscallHookForTest(func(num, a, b, c, e uintptr) int64 {
		switch num {
		case vi.SlotFileWrite:
			d.writes++
		case vi.SlotPrincipal:
			*(*byte)(unsafe.Pointer(a)) = d.uid
			return vi.PrincipalBytes
		case vi.SlotGetpid:
			return 32
		case vi.SlotGetRandom:
			seed++
			*(*byte)(unsafe.Pointer(a)) = seed * 16
			return int64(b)
		case vi.SlotDirList:
			if d.offline || hookStrAt(a, b) != "/disk" {
				return vi.ErrFileNotFound
			}
			return 0
		case vi.SlotFileRename:
			if d.editorIO && strings.HasPrefix(hookStrAt(c, e), "/host/") {
				break
			}
			if d.failReplace && b&vi.FileRenameReplace != 0 {
				return -vi.ErrEIO
			}
			if !strings.HasPrefix(hookStrAt(c, e), "/disk/") {
				t.Fatal("draft published outside guest disk")
			}
		case vi.SlotFileOpen, vi.SlotFileDelete:
			if d.editorIO && strings.HasPrefix(hookStrAt(a, b), "/host/") {
				break
			}
			if !strings.HasPrefix(hookStrAt(a, b), "/disk/") {
				t.Fatal("draft store accessed the share")
			}
			if d.offline {
				return vi.ErrFileNotFound
			}
		}
		return file(num, a, b, c, e)
	})
	return d
}

func mustCheckpoint(t *testing.T, d *doc, expected uint64) uint64 {
	t.Helper()
	g, err := checkpointDraft(d, expected)
	if err != nil || g == 0 || g == expected {
		t.Fatalf("checkpoint generation %d: %v", g, err)
	}
	return g
}

func recoveredDrafts(t *testing.T) map[string]draftRecord {
	t.Helper()
	s, err := scanDrafts()
	if err != nil {
		t.Fatal(err)
	}
	got := make(map[string]draftRecord)
	for _, r := range s.slots {
		if r.path != "" {
			if _, ok := got[r.path]; ok {
				t.Fatal("duplicate draft identity")
			}
			got[r.path] = r
		}
	}
	return got
}

func TestDraftAfterUndoEviction(t *testing.T) {
	disk := installDraftDisk(t)
	e := stateEditor("original")
	disk.files[e.path] = bytes.Clone(e.buf)
	saveEdit(e, 0, "", strings.Repeat("private\x00", 9000))
	for i := 0; i < histCap; i++ {
		saveEdit(e, len(e.buf), "", "!")
	}
	if e.hist.dropped == 0 || len(e.buf) <= 64*1024 {
		t.Fatal("test did not evict the large edit")
	}
	want := bytes.Clone(e.buf)
	path := e.path
	g := mustCheckpoint(t, &e.doc, 0)
	clear(e.buf)
	e = nil
	r := recoveredDrafts(t)[path]
	if r.generation != g || r.baseLen != len("original") || r.baseHash != fnv1a64([]byte("original")) || !bytes.Equal(r.buf, want) {
		t.Fatal("standalone draft lost bytes or fingerprint")
	}
	if string(disk.files[path]) != "original" || strings.Contains(disk.console.String(), "private") {
		t.Fatal("draft changed the source or leaked to console")
	}
}

func TestDraftReplacement(t *testing.T) {
	disk := installDraftDisk(t)
	d := doc{dirty: true, path: "/disk/src/a", buf: []byte("first")}
	disk.files[d.path] = []byte("unchanged")
	first := mustCheckpoint(t, &d, 0)
	d.buf = bytes.Repeat([]byte{0xff}, maxBuffer)
	disk.failReplace = true
	if _, err := checkpointDraft(&d, first); err != errDraftUnavailable {
		t.Fatalf("failed replace: %v", err)
	}
	if r := recoveredDrafts(t)[d.path]; r.generation != first || string(r.buf) != "first" {
		t.Fatal("failed replace lost prior generation")
	}
	disk.failReplace = false
	// After an ambiguous rename another writer may own the stage name.
	store := draftStore{uid: uint32(disk.uid)}
	protectNeighbor(t, disk.editKernel, store.name(0))
	next := mustCheckpoint(t, &d, first)
	if err := removeDraft(d.path, first); err != errDraftStale {
		t.Fatalf("stale removal: %v", err)
	}
	if _, err := checkpointDraft(&d, first); err != errDraftStale {
		t.Fatalf("stale replacement: %v", err)
	}
	if r := recoveredDrafts(t)[d.path]; r.generation != next || !bytes.Equal(r.buf, d.buf) {
		t.Fatal("full-size replacement did not survive")
	}
	d.buf = append(d.buf, 0)
	if _, err := checkpointDraft(&d, next); err != errDraftInvalid {
		t.Fatalf("oversize checkpoint: %v", err)
	}
	if err := removeDraft(d.path, next); err != nil {
		t.Fatal(err)
	}
	if len(disk.files) != 2 || string(disk.files[d.path]) != "unchanged" {
		t.Fatal("replacement or removal touched the source or left a temp")
	}
}

func TestDraftCapacityAndRemoval(t *testing.T) {
	disk := installDraftDisk(t)
	if len(recoveredDrafts(t)) != 0 {
		t.Fatal("fresh store not empty")
	}
	d := doc{dirty: true}
	want := make(map[string]draftRecord)
	for i := 0; i < draftSlots; i++ {
		d.path = "/disk/" + vi.Itoa64(int64(i)) + "/same.txt"
		d.buf = []byte{byte(i)}
		disk.files[d.path] = []byte("base")
		d.diskLen, d.diskHash = 4, fnv1a64(disk.files[d.path])
		g := mustCheckpoint(t, &d, 0)
		want[d.path] = draftRecord{d.path, g, 4, d.diskHash, d.buf}
	}
	extra := doc{dirty: true, path: "/disk/extra/same.txt"}
	if _, err := checkpointDraft(&extra, 0); err != errDraftFull {
		t.Fatalf("full store: %v", err)
	}
	for range 2 {
		if !reflect.DeepEqual(recoveredDrafts(t), want) {
			t.Fatal("enumeration lost or changed a draft")
		}
	}
	disk.uid++
	if len(recoveredDrafts(t)) != 0 {
		t.Fatal("enumerated another principal's drafts")
	}
	disk.uid--
	g := want[d.path].generation
	for range 2 {
		if err := removeDraft(d.path, g); err != nil {
			t.Fatal(err)
		}
	}
	delete(want, d.path)
	if !reflect.DeepEqual(recoveredDrafts(t), want) || string(disk.files[d.path]) != "base" {
		t.Fatal("removal changed a sibling or the source")
	}
	mustCheckpoint(t, &d, 0)
	if err := removeDraft(d.path, g); err != errDraftStale {
		t.Fatalf("reused generation: %v", err)
	}
}

func TestDraftUnavailable(t *testing.T) {
	disk := installDraftDisk(t)
	d := doc{dirty: true, path: "/host/a", buf: []byte("draft")}
	disk.uid = 0
	if _, err := checkpointDraft(&d, 0); err != errDraftUnavailable || len(disk.files) != 0 {
		t.Fatal("accepted an unowned draft")
	}
	disk.uid = 7
	g := mustCheckpoint(t, &d, 0)
	disk.offline = true
	if _, err := scanDrafts(); err != errDraftUnavailable {
		t.Fatalf("offline enumeration: %v", err)
	}
	if _, err := checkpointDraft(&d, g); err != errDraftUnavailable {
		t.Fatalf("offline checkpoint: %v", err)
	}
	if err := removeDraft(d.path, g); err != errDraftUnavailable {
		t.Fatalf("offline removal: %v", err)
	}
	disk.offline = false
	if r := recoveredDrafts(t)[d.path]; r.generation != g || !bytes.Equal(r.buf, d.buf) {
		t.Fatal("old generation unavailable after remount")
	}
	for path, b := range disk.files {
		for _, n := range []int{0, 1, len(b) / 2, len(b) - 1} {
			disk.files[path] = b[:n]
			if _, err := scanDrafts(); err != errDraftUnavailable {
				t.Fatalf("truncated record (%d bytes): %v", n, err)
			}
			if _, err := checkpointDraft(&d, 0); err != errDraftUnavailable {
				t.Fatalf("reused unreadable slot: %v", err)
			}
		}
		disk.files[path] = b
		b[len(b)-9] ^= 1
		if _, err := scanDrafts(); err != errDraftUnavailable {
			t.Fatalf("damaged payload: %v", err)
		}
	}
}
