package main

import (
	"bytes"
	"testing"
)

func TestBlobValidationChecksDistinctSpanLayouts(t *testing.T) {
	h := newTestHarness(t)
	const rel = "decls.go"
	src := []byte("package p\nvar A = 1\nvar B = 2\n")
	writeFile(t, h, "/host/src/"+rel, src)
	good := parseTree(t, h, "/host/src", []string{rel})
	if err := storeFileBodies(h.fs, h.root, rel, src, good); err != nil {
		t.Fatal(err)
	}
	bad := append([]StoredAtom(nil), good...)
	bad[1].Span = bad[0].Span

	err := validateAtomTablesMaterializableWithSource([][]StoredAtom{good, bad}, atomBodySourceWithOverlay(h.fs, h.root, nil))
	if !refusalIs(err, "body_mismatch") {
		t.Fatalf("invalid prefix layout: got %v, want body_mismatch", err)
	}
}

func TestAtomOverlayPrefersCommittedV2OverStagedV1(t *testing.T) {
	h := newTestHarness(t)
	const rel = "decls.go"
	src := []byte("package p\nvar A = 1\nvar B = 1\n")
	writeFile(t, h, "/host/src/"+rel, src)
	atoms := parseTree(t, h, "/host/src", []string{rel})
	a, b := atoms[0], atoms[1]
	if a.Hash != b.Hash {
		t.Fatal("fixture needs a hash-only collision")
	}
	key, err := atomBodyKey(a)
	if err != nil {
		t.Fatal(err)
	}
	if err := storeBlob(h.fs, h.root, key, src[a.Span.Start:a.Span.End]); err != nil {
		t.Fatal(err)
	}
	overlay := map[string][]byte{b.Hash: src[b.Span.Start:b.Span.End]}
	if err := validateAtomTablesMaterializableWithSource([][]StoredAtom{atoms}, atomBodySourceWithOverlay(h.fs, h.root, overlay)); err != nil {
		t.Fatalf("staged legacy B shadowed committed v2 A: %v", err)
	}
}

func TestRemoteRejectsCorruptSharedSpanAtom(t *testing.T) {
	srv := newFakeServer()
	h := newRemoteHarness(t, srv)
	const rel = "decls.go"
	src := []byte("package p\nvar A, B = 1, 2\n")
	writeFile(t, h.testHarness, "/host/src/"+rel, src)
	for _, step := range [][]string{
		{"init", "--name=w", "--src=/host/src"},
		{"add", "/host/src"},
		{"commit", "-m", "shared span"},
	} {
		if rc, logs := h.runCmd(step...); rc != 0 {
			t.Fatalf("%v: %v", step, logs)
		}
	}
	atoms := headAtomTableForTest(t, h, "main")
	aKey, err := atomBodyKey(atoms[0])
	if err != nil {
		t.Fatal(err)
	}
	bKey, err := atomBodyKey(atoms[1])
	if err != nil {
		t.Fatal(err)
	}
	bad := []byte("A, B = 1, 3")
	push := []string{"push", "--remote=10.0.0.2:4748", "--stream=main"}

	t.Run("push rejects before writing", func(t *testing.T) {
		writeFile(t, h.testHarness, blobPath(h.root, bKey), bad)
		rc, logs := h.runCmd(push...)
		if rc != 1 {
			t.Fatalf("corrupt shared-span key accepted: rc=%d logs=%v", rc, logs)
		}
		mustOneLog(t, logs, "flint: refuse body_mismatch")
		if len(srv.blobs) != 0 || len(srv.appendBatches) != 0 {
			t.Fatalf("rejected push wrote %d blobs and %d history batches", len(srv.blobs), len(srv.appendBatches))
		}
	})

	t.Run("clone rejects before storing", func(t *testing.T) {
		// A differently formatted but valid copy under B must be accepted.
		writeFile(t, h.testHarness, blobPath(h.root, bKey), []byte("A, /* different formatting */ B = 1, 2"))
		if rc, logs := h.runCmd(push...); rc != 0 {
			t.Fatalf("push with equivalent copy: %v", logs)
		}
		srv.blobs[bKey] = bad
		dst := newRemoteHarness(t, srv)
		rc, logs := dst.runCmd("clone", "10.0.0.2:4748", "main")
		if rc != 1 {
			t.Fatalf("corrupt shared-span key accepted: rc=%d logs=%v", rc, logs)
		}
		mustOneLog(t, logs, "flint: refuse body_mismatch")
		idx, err := LoadStoreIndex(dst.fs, dst.root)
		if err != nil {
			t.Fatal(err)
		}
		if len(idx.Streams) != 0 || dst.fs.Exists(blobPath(dst.root, aKey)) || dst.fs.Exists(blobPath(dst.root, bKey)) {
			t.Fatal("rejected clone persisted history or staged Atom bodies")
		}
	})
}

func TestRemotePushReadsExistingAtomBodyOnce(t *testing.T) {
	srv := newFakeServer()
	h := newRemoteHarness(t, srv)
	commitSampleForBlobTest(t, h)
	atoms := headAtomTableForTest(t, h, "main")
	key, err := atomBodyKey(atoms[0])
	if err != nil {
		t.Fatal(err)
	}
	body, err := readBlob(h.fs, h.root, key)
	if err != nil || body == nil {
		t.Fatalf("fixture body missing: %v", err)
	}
	srv.blobs[key] = body
	if rc, logs := h.runCmd("push", "--remote=10.0.0.2:4748", "--stream=main"); rc != 0 {
		t.Fatalf("push: %v", logs)
	}
	if srv.blobReads[key] != 1 || !bytes.Equal(srv.blobs[key], body) {
		t.Fatalf("existing body read %d times, want 1", srv.blobReads[key])
	}
}

func TestBlobValidationRejectsBodiesSwappedBetweenKeys(t *testing.T) {
	h := newTestHarness(t)
	const rel = "decls.go"
	src := []byte("package p\nvar A = 1\nvar B = 2\n")
	writeFile(t, h, "/host/src/"+rel, src)
	atoms := parseTree(t, h, "/host/src", []string{rel})
	bodies := map[string][]byte{}
	for i, a := range atoms {
		key, err := atomBodyKey(a)
		if err != nil {
			t.Fatal(err)
		}
		other := atoms[1-i].Span
		bodies[key] = src[other.Start:other.End]
	}
	err := validateAtomTablesMaterializableWithSource([][]StoredAtom{atoms}, atomBodySourceFromMap(bodies))
	if !refusalIs(err, "body_mismatch") {
		t.Fatalf("swapped keys: got %v, want body_mismatch", err)
	}
}

func TestUploadOptionalFileBlobsUnknownOpDegrades(t *testing.T) {
	srv := newFakeServer()
	srv.disableBlobs = true
	h := newTestHarness(t)
	const rel = "decls.go"
	src := []byte("package p\nvar A = 1\n")
	writeFile(t, h, "/host/src/"+rel, src)
	atoms := parseTree(t, h, "/host/src", []string{rel})
	if err := storeFileBodies(h.fs, h.root, rel, src, atoms); err != nil {
		t.Fatal(err)
	}
	client := &syncClient{conn: &loopConn{srv: srv}, specRev: 4, specRevKnown: true}
	prevConsole := consoleFn
	defer func() { consoleFn = prevConsole }()
	logs := []string{}
	consoleFn = func(line string) { logs = append(logs, line) }
	if err := client.uploadOptionalFileBlobs(h.fs, h.root, atoms); err != nil {
		t.Fatalf("optional file upload to an unknown-op peer: %v", err)
	}
	want := "flint: remote spec_rev=4 content=upstream-manifest degraded=history-only unknown-op=blob_read"
	if len(logs) != 1 || logs[0] != want {
		t.Fatalf("logs=%v, want %q", logs, want)
	}
	if !client.blobUnsupported {
		t.Fatal("unknown-op optional upload did not latch blobUnsupported")
	}
}

func TestRemoteSkipsCorruptOptionalFileReplica(t *testing.T) {
	srv := newFakeServer()
	src := newRemoteHarness(t, srv)
	commitSampleForBlobTest(t, src)
	atoms := headAtomTableForTest(t, src, "main")
	rel := atoms[0].Span.File
	key, err := fileBlobKey(rel, fileAtomGroup(atoms, rel))
	if err != nil {
		t.Fatal(err)
	}
	bad := []byte("package invalid\nvar Wrong = 3\n")
	writeFile(t, src.testHarness, blobPath(src.root, key), bad)
	if rc, logs := src.runCmd("push", "--remote=10.0.0.2:4748", "--stream=main"); rc != 0 {
		t.Fatalf("push with invalid optional replica: %v", logs)
	}
	if _, ok := srv.blobs[key]; ok {
		t.Fatal("push uploaded corrupt optional replica")
	}
	srv.blobs[key] = bad
	dst := newRemoteHarness(t, srv)
	if rc, logs := dst.runCmd("clone", "10.0.0.2:4748", "main"); rc != 0 {
		t.Fatalf("clone with invalid optional replica: %v", logs)
	}
	if dst.fs.Exists(blobPath(dst.root, key)) {
		t.Fatal("clone persisted corrupt optional replica")
	}
	if rc, logs := dst.runCmd("checkout", "--stream=main", "--dir=/host/out"); rc != 0 {
		t.Fatalf("checkout from mandatory Atom bodies: %v", logs)
	}
}

func TestRemotePushChecksFirstWriteWinnerBeforeAppend(t *testing.T) {
	srv := newFakeServer()
	h := newRemoteHarness(t, srv)
	commitSampleForBlobTest(t, h)
	atoms := headAtomTableForTest(t, h, "main")
	key, err := atomBodyKey(atoms[0])
	if err != nil {
		t.Fatal(err)
	}
	srv.beforeBlobWrite = func(written string) {
		if written == key {
			srv.blobs[key] = []byte("Wrong = 0")
		}
	}
	rc, logs := h.runCmd("push", "--remote=10.0.0.2:4748", "--stream=main")
	if rc != 1 {
		t.Fatalf("push accepted a different first-write winner: rc=%d logs=%v", rc, logs)
	}
	mustOneLog(t, logs, "flint: refuse body_mismatch")
	if len(srv.appendBatches) != 0 {
		t.Fatal("push published history for the unverified winner")
	}
}
