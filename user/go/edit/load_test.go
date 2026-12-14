package main

import (
	"bytes"
	"testing"

	"virelai/vi"
)

func TestDocumentShortReads(t *testing.T) {
	k := recoveryDisk(t)
	k.files[firstFile] = bytes.Repeat([]byte("abc\n"), 65536)
	file := vi.SyscallHookForTest()
	var fault int64
	failAt := maxBuffer
	vi.SetSyscallHookForTest(func(num, a, b, c, d uintptr) int64 {
		if num == vi.SlotFileRead {
			if h := k.fds[uint32(a)]; h != nil && h.path == firstFile {
				if h.cursor == failAt && fault != 0 {
					return fault
				}
				c = min(c, 997)
			}
		}
		return file(num, a, b, c, d)
	})
	e := launchEditor(nil)
	if !bytes.Equal(e.buf, k.files[firstFile]) {
		t.Fatal("short read treated as EOF")
	}
	e.releaseAllLeases()
	for _, failAt = range []int{997, maxBuffer} {
		for _, fault = range []int64{-vi.ErrEIO, -vi.ErrENOENT} {
			e = launchEditor(nil)
			if !e.banner.Open || len(e.buf) != 0 || e.save() {
				t.Fatalf("read error %d at %d allowed an incomplete document", fault, failAt)
			}
		}
	}
}

func TestDocumentBoundary(t *testing.T) {
	k := recoveryDisk(t)
	exact := bytes.Repeat([]byte("abc\n"), 65536)
	over := append(bytes.Clone(exact), '!')
	k.files[firstFile] = bytes.Clone(exact)
	e := launchEditor(nil)
	e.backspace()
	e.insert('X')
	exact[len(exact)-1] = 'X'
	if !e.save() || !bytes.Equal(k.files[firstFile], exact) {
		t.Fatal("same-size edit lost bytes at 262144")
	}
	e.releaseAllLeases()

	k.files[firstFile] = bytes.Clone(over)
	e = launchEditor(nil)
	if !e.banner.Open || len(e.buf) != 0 {
		t.Errorf("oversize open: banner=%v loaded=%d", e.banner.Open, len(e.buf))
	}
	e.backspace()
	e.insert('Y')
	saved := e.save()
	all := e.saveAllDirty()
	if saved || all || !bytes.Equal(k.files[firstFile], over) {
		t.Fatalf("refused path: save=%v all=%v disk=%d", saved, all, len(k.files[firstFile]))
	}
}

func TestFailedOpenPreservesDirtyDocument(t *testing.T) {
	k := recoveryDisk(t)
	k.files[secondFile] = bytes.Repeat([]byte("!"), maxBuffer+1)
	e := launchEditor(nil)
	e.insert('x')
	e.checkpointDue(vi.Nanos() + 1e9)
	lease := e.lease
	if e.openBuf(secondFile) || !e.banner.Open || len(e.docs) != 1 {
		t.Fatal("oversize file entered the ring")
	}
	e.key(usDown(0x29, 0, 0x1b))
	e.openPick(false)
	e.handleKey(usDown(0, 0, 'B'))
	e.handleKey(usDown(0x28, 0, '\r'))
	if !e.banner.Open || e.path != firstFile || !e.dirty || string(e.buf) != "abcx" ||
		e.lease != lease || string(recoveredDrafts(t)[firstFile].buf) != "abcx" {
		t.Fatal("failed replacement lost the active document, lease or draft")
	}
	if !e.saveAllDirty() || string(k.files[firstFile]) != "abcx" || len(k.files[secondFile]) != maxBuffer+1 {
		t.Fatal("Save All published to the wrong path")
	}
	delete(k.files, secondFile)
	if !e.openBuf(secondFile) || len(e.buf) != 0 {
		t.Fatal("missing file did not open empty")
	}
	e.insert('y')
	if !e.save() || string(k.files[secondFile]) != "y" {
		t.Fatal("cannot create missing file")
	}
}

func TestSessionRefusesOversizedRecords(t *testing.T) {
	k := recoveryDisk(t)
	e := launchEditor(nil)
	e.openBuf(secondFile)
	e.insert('x')
	blob := e.saveState()
	e.releaseAllLeases()
	k.files[firstFile] = bytes.Repeat([]byte("a"), maxBuffer+1)
	e = launchEditor(blob)
	if !e.banner.Open || len(e.docs) != 1 || e.path != secondFile || string(e.buf) != "defx" {
		t.Fatal("failed secondary restore displaced the dirty active file")
	}
	e.releaseAllLeases()
	k.files[secondFile] = k.files[firstFile]
	e = launchEditor(blob)
	if !e.banner.Open || e.dirty || e.save() || len(k.files[secondFile]) != maxBuffer+1 {
		t.Fatal("failed active restore left a save target")
	}
}

func TestDraftAtDocumentBoundary(t *testing.T) {
	k := recoveryDisk(t)
	base := bytes.Repeat([]byte("a"), maxBuffer)
	k.files[secondFile] = base
	r := draftRecord{path: secondFile, baseLen: len(base), baseHash: fnv1a64(base), buf: []byte("draft")}
	e := launchEditor(nil)
	if err := e.restoreDraft(r); err != nil || e.path != secondFile {
		t.Fatal("unchanged exact-limit source treated as a conflict")
	}
	over := append(bytes.Clone(base), '!')
	k.files[secondFile] = bytes.Clone(over)
	if e.save() || !bytes.Equal(k.files[secondFile], over) {
		t.Fatal("recovered save missed a trailing byte")
	}
	e.releaseAllLeases()
	e = launchEditor(nil)
	if err := e.restoreDraft(r); err != nil || e.path != secondFile+".recovered" {
		t.Fatal("oversize source did not produce a conflict copy")
	}
	k.files[e.path] = []byte("existing")
	if e.save() || string(k.files[e.path]) != "existing" || !bytes.Equal(k.files[secondFile], over) {
		t.Fatal("conflict save overwrote existing bytes")
	}
}
