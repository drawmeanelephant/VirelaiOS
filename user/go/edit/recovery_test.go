package main

import (
	"testing"

	"virelai/vi"
)

const (
	firstFile  = "/host/EDIT/A"
	secondFile = "/host/EDIT/B"
)

func recoveryDisk(t *testing.T) *draftDisk {
	k := installDraftDisk(t)
	k.editorIO = true
	k.files[firstFile], k.files[secondFile] = []byte("abc"), []byte("def")
	return k
}

func launchEditor(blob []byte) *editor {
	e := usEditor("")
	e.path = firstFile
	if len(blob) > 0 {
		e.noteState(blob)
	}
	e.docs = []doc{e.doc}
	e.load()
	e.applyRestored()
	e.ensureLease()
	e.findDrafts()
	return e
}

func TestCheckpointRingAndRelaunch(t *testing.T) {
	k := recoveryDisk(t)
	e := launchEditor(nil)
	writes := k.writes
	e.checkpointDue(vi.Nanos() + 60e9)
	if k.writes != writes {
		t.Fatal("idle clean buffer wrote")
	}
	e.insert('x')
	e.openBuf(secondFile)
	e.insert('y')
	e.checkpointDue(vi.Nanos())
	if len(recoveredDrafts(t)) != 0 {
		t.Fatal("no coalescing")
	}
	e.checkpointDue(vi.Nanos() + 1e9)
	got := recoveredDrafts(t)
	if string(got[firstFile].buf) != "abcx" || string(got[secondFile].buf) != "defy" {
		t.Fatal(got)
	}
	e.releaseAllLeases()

	e = launchEditor(nil)
	e.key(usDown(0, 0, '1'))
	e.key(usDown(0, 0, '1'))
	if len(e.docs) != 2 || !e.dirty || string(e.buf) != "defy" || string(k.files[secondFile]) != "def" {
		t.Fatal("ordinary launch did not recover both")
	}
	e.closeBufAsk()
	e.dialogKey(usDown(0x28, 0, '\r'))
	if len(recoveredDrafts(t)) != 2 {
		t.Fatal("cancel discarded")
	}
	e.closeBufAsk()
	e.dlg.Focus = 0
	e.dialogKey(usDown(0x28, 0, '\r'))
	if len(recoveredDrafts(t)) != 1 || !e.save() || string(k.files[firstFile]) != "abcx" {
		t.Fatal("discard or save")
	}
	e.releaseAllLeases()
	if clean := launchEditor(nil); clean.banner.Open || clean.dirty || len(recoveredDrafts(t)) != 0 {
		t.Fatal("clean relaunch offered retired drafts")
	}
}

func TestContinuousTypingAndRetry(t *testing.T) {
	k := recoveryDisk(t)
	e := launchEditor(nil)
	var now int64
	draftNow = func() int64 { return now }
	t.Cleanup(func() { draftNow = vi.Nanos })
	for n := 0; n <= 10; n++ {
		now = int64(n) * 500e6
		e.insert('x')
		e.checkpointDue(now)
		if n < 10 && len(recoveredDrafts(t)) != 0 {
			t.Fatal("published before quiet period or deadline")
		}
	}
	if string(recoveredDrafts(t)[firstFile].buf) != "abcxxxxxxxxxxx" {
		t.Fatal("continuous typing missed five-second deadline")
	}
	k.failReplace = true
	e.insert('y')
	e.checkpointDue(now + 1e9)
	if !e.draftWarning || e.banner.Open {
		t.Fatal("missing or blocking warning")
	}
	e.key(usDown(0x1d, 0, 'z'))
	k.failReplace = false
	e.checkpointDue(now + 3e9)
	if e.draftWarning || string(recoveredDrafts(t)[firstFile].buf) != "abcxxxxxxxxxxxyz" {
		t.Fatal("retry did not include new typing")
	}
}

func TestRecoveredUndoAndStaleDiscard(t *testing.T) {
	k := recoveryDisk(t)
	e := launchEditor(nil)
	e.insert('x')
	e.checkpointDue(vi.Nanos() + 1e9)
	e.releaseAllLeases()
	e = launchEditor(nil)
	e.key(usDown(0, 0, '1'))
	e.undo()
	if string(e.buf) != "abc" {
		t.Fatal("recovery was not undoable")
	}
	e.redo()
	k.files[firstFile] = []byte("modified after restore")
	if e.save() || string(k.files[firstFile]) != "modified after restore" {
		t.Fatal("save overwrote a late conflict")
	}
	k.files[vi.LeasePathFor(secondFile)] = []byte("VLEASE1\npid=0\nts=1\ntoken=0102030405060708\npath=" + secondFile + "\n")
	if e.saveAs(secondFile) || e.path != firstFile || string(e.buf) != "abcx" || !e.dirty {
		t.Fatal("failed Save As changed the document")
	}
	g := recoveredDrafts(t)[firstFile].generation
	e.releaseAllLeases()
	e = launchEditor(nil)
	newer := doc{dirty: true, path: firstFile, buf: []byte("newer")}
	mustCheckpoint(t, &newer, g)
	e.key(usDown(0, 0, '3'))
	if string(recoveredDrafts(t)[firstFile].buf) != "newer" {
		t.Fatal("stale discard removed newer draft")
	}
}

func TestDraftSessionUndoAndLease(t *testing.T) {
	k := recoveryDisk(t)
	e := launchEditor(nil)
	e.insert('x')
	e.checkpointDue(vi.Nanos() + 1e9)
	blob := e.saveState()
	e.releaseAllLeases()
	e = launchEditor(blob)
	if e.banner.Open || string(e.buf) != "abcx" {
		t.Fatal("duplicate prompt or lost session")
	}
	e.undo()
	if string(e.buf) != "abc" {
		t.Fatal("lost undo")
	}
	k.files[vi.LeasePathFor(firstFile)] = []byte("VLEASE1\npid=0\nts=1\ntoken=0102030405060708\npath=" + firstFile + "\n")
	if e.save() || !e.dirty || string(recoveredDrafts(t)[firstFile].buf) != "abcx" {
		t.Fatal("failed save retired draft")
	}
	e = launchEditor(nil)
	e.key(usDown(0, 0, '3'))
	if len(recoveredDrafts(t)) != 1 {
		t.Fatal("discard ignored foreign lease")
	}
	delete(k.files, vi.LeasePathFor(firstFile))
	e = launchEditor(nil)
	e.key(usDown(0, 0, '2'))
	if e.dirty || len(recoveredDrafts(t)) != 1 {
		t.Fatal("defer lost work")
	}
	e.releaseAllLeases()
	e = launchEditor(nil)
	e.key(usDown(0, 0, '3'))
	if len(recoveredDrafts(t)) != 0 {
		t.Fatal("explicit discard")
	}
}

func TestDraftConflict(t *testing.T) {
	for _, tc := range []struct {
		name, source string
		occupied     bool
	}{
		{"changed", "changed", false},
		{"changed-occupied", "changed", true},
		{"missing-occupied", "", true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			source := tc.source
			k := recoveryDisk(t)
			e := launchEditor(nil)
			e.insert('x')
			e.checkpointDue(vi.Nanos() + 1e9)
			e.releaseAllLeases()
			if source == "" {
				delete(k.files, firstFile)
			} else {
				k.files[firstFile] = []byte(source)
			}
			e = launchEditor(nil)
			e.key(usDown(0, 0, '1'))
			const copyPath = firstFile + ".recovered"
			if e.path != copyPath || string(e.buf) != "abcx" || !e.dirty {
				t.Fatal("expected separate recovered copy")
			}
			e.insert('y')
			e.checkpointDue(vi.Nanos() + 1e9)
			if string(recoveredDrafts(t)[firstFile].buf) != "abcxy" {
				t.Fatal("copy edits unprotected")
			}
			protectNeighbor(t, k.editKernel, copyPath)
			if !tc.occupied {
				if !e.save() || e.dirty || string(k.files[copyPath]) != "abcxy" || string(k.files[firstFile]) != source || len(recoveredDrafts(t)) != 0 {
					t.Fatal("recovered copy not published independently")
				}
				return
			}
			k.files[copyPath] = []byte("occupied")
			if e.save() || !e.dirty || string(k.files[copyPath]) != "occupied" || len(recoveredDrafts(t)) != 1 {
				t.Fatal("copy clobbered existing file")
			}
			protectNeighbor(t, k.editKernel, secondFile)
			if !e.saveAs(secondFile) || e.dirty || e.path != secondFile || string(k.files[secondFile]) != "abcxy" {
				t.Fatal("Save As did not publish the recovered edits")
			}
			if string(k.files[firstFile]) != source || string(k.files[copyPath]) != "occupied" || len(recoveredDrafts(t)) != 0 {
				t.Fatal("save as damaged original or left draft")
			}
		})
	}
}
