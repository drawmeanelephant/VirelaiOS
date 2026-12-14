package main

import (
	"bytes"
	"strings"
	"testing"
)

func headChangeForTest(t *testing.T, h *testHarness) Change {
	t.Helper()
	idx, err := LoadStoreIndex(h.fs, h.root)
	if err != nil {
		t.Fatal(err)
	}
	st := idx.StreamsByName["main"]
	if st == nil || st.Head == nil {
		t.Fatal("main head missing")
	}
	changes, err := ReadStreamChanges(h.fs, h.root, st.ID)
	if err != nil {
		t.Fatal(err)
	}
	for _, c := range changes {
		if c.ID == *st.Head {
			return c
		}
	}
	t.Fatal("head Change missing")
	return Change{}
}

func headManifestForTest(t *testing.T, h *testHarness) Manifest {
	t.Helper()
	idx, err := LoadStoreIndex(h.fs, h.root)
	if err != nil {
		t.Fatal(err)
	}
	st := idx.StreamsByName["main"]
	if st == nil || st.Head == nil {
		t.Fatal("main head missing")
	}
	m, err := FindManifest(h.fs, h.root, st.ID, *st.Head)
	if err != nil {
		t.Fatal(err)
	}
	if m == nil {
		t.Fatal("head manifest missing")
	}
	if !VerifyManifestSig(m) {
		t.Fatal("head manifest signature invalid")
	}
	return *m
}

func manifestRow(m Manifest, path string) *ManifestFile {
	for i := range m.Files {
		if m.Files[i].Path == path {
			return &m.Files[i]
		}
	}
	return nil
}

func writeMixedTree(t *testing.T, h *testHarness) map[string][]byte {
	t.Helper()
	files := map[string][]byte{
		"calc.go":       []byte("package calc\n\n// exported entrypoint\nfunc Add(a, b int) int { return a + b }\n"),
		"util.zig":      []byte("pub fn double(x: i32) i32 {\n    return x * 2;\n}\n"),
		"README.md":     []byte("# mixed tree\nnot parser source\n"),
		"tool.sh":       []byte("#!/bin/sh\necho mixed\n"),
		"asset.bin":     {0, 1, 2, 3, 0xff, 0xfe, 0, 7},
		"docs/note.txt": []byte("nested non-source content\n"),
	}
	for rel, body := range files {
		writeFile(t, h, "/host/src/"+rel, body)
	}
	h.fs.Modes["/host/src/tool.sh"] = 0o100755
	return files
}

func TestCaptureInventorySortsNestedPathsBytewise(t *testing.T) {
	h := newTestHarness(t)
	writeFile(t, h, "/host/src/a/b.txt", []byte("nested"))
	writeFile(t, h, "/host/src/a.txt", []byte("sibling"))
	files, err := CaptureInventory(h.fs, h.root, "/host/src")
	if err != nil {
		t.Fatal(err)
	}
	if len(files) != 2 || files[0].Path != "a.txt" || files[1].Path != "a/b.txt" {
		t.Fatalf("inventory order = %+v, want a.txt before a/b.txt", files)
	}
}

func TestCommitInventoriesCompleteMixedTree(t *testing.T) {
	h := newTestHarness(t)
	files := writeMixedTree(t, h)
	for _, step := range [][]string{
		{"init", "--name=w", "--src=/host/src"},
		{"add", "/host/src"},
		{"commit", "-m", "mixed base"},
	} {
		if rc, logs := h.runCmd(step...); rc != 0 {
			t.Fatalf("%v: %v", step, logs)
		}
	}

	m := headManifestForTest(t, h)
	if len(m.Files) != len(files) {
		t.Fatalf("manifest files=%d want %d: %+v", len(m.Files), len(files), m.Files)
	}
	for rel, body := range files {
		row := manifestRow(m, rel)
		if row == nil || row.Blob == nil || row.Reason != nil {
			t.Fatalf("%s row = %+v, want content row", rel, row)
		}
		if row.Bytes != uint64(len(body)) {
			t.Fatalf("%s bytes=%d want %d", rel, row.Bytes, len(body))
		}
		wantMode := uint32(644)
		if rel == "tool.sh" {
			wantMode = 755
		}
		if row.Mode != wantMode {
			t.Fatalf("%s mode=%d want rev-4 permission spelling %d", rel, row.Mode, wantMode)
		}
		if *row.Blob != BlobID(body) {
			t.Fatalf("%s blob id is not the exact-content SHA-256", rel)
		}
	}

	rc, logs := h.runCmd("checkout", "--stream=main", "--dir=/host/out")
	if rc != 0 {
		t.Fatalf("checkout: rc=%d logs=%v", rc, logs)
	}
	for rel, body := range files {
		got, err := h.fs.ReadFile("/host/out/"+rel, MaxFileReadBytes)
		if err != nil || !bytes.Equal(got, body) {
			t.Fatalf("%s checkout mismatch len=%d err=%v", rel, len(got), err)
		}
	}
}

func TestForkHeadUsesOriginCompleteInventory(t *testing.T) {
	h := newTestHarness(t)
	files := writeMixedTree(t, h)
	for _, step := range [][]string{
		{"init", "--name=w", "--src=/host/src"},
		{"add", "/host/src"},
		{"commit", "-m", "mixed base"},
		{"fork", "main", "feature"},
	} {
		if rc, logs := h.runCmd(step...); rc != 0 {
			t.Fatalf("%v: %v", step, logs)
		}
	}

	// No bytes moved: even in a workspace bound to the fork, the unchanged
	// tree is not a new content-only revision because the parent inventory
	// resolves through the origin stream.
	for rel, body := range files {
		writeFile(t, h, "/host/srcf/"+rel, body)
	}
	h.fs.Modes["/host/srcf/tool.sh"] = 0o100755
	if rc, logs := h.runCmd("init", "--name=f", "--src=/host/srcf", "--stream=feature"); rc != 0 {
		t.Fatalf("init fork workspace: %v", logs)
	}
	for _, cmd := range []string{"status", "diff"} {
		if rc, logs := h.runCmd(cmd, "--ws=f"); rc != 0 || len(logs) != 1 || !strings.Contains(logs[0], "stream=feature ") {
			t.Fatalf("%s fork: %v", cmd, logs)
		}
	}
	if rc, logs := h.runCmd("commit", "--ws=f", "-m", "noop"); rc != 1 || len(logs) != 1 || logs[0] != "flint: refuse nothing_to_commit" {
		t.Fatalf("fork noop commit: rc=%d logs=%v", rc, logs)
	}

	rc, logs := h.runCmd("checkout", "--stream=feature", "--dir=/host/forkout")
	if rc != 0 {
		t.Fatalf("fork checkout: rc=%d logs=%v", rc, logs)
	}
	for rel, body := range files {
		got, err := h.fs.ReadFile("/host/forkout/"+rel, MaxFileReadBytes)
		if err != nil || !bytes.Equal(got, body) {
			t.Fatalf("fork checkout %s mismatch len=%d err=%v", rel, len(got), err)
		}
	}
}

func TestInventoryOnlyDeletionAndCommentEditCommit(t *testing.T) {
	h := newTestHarness(t)
	writeMixedTree(t, h)
	for _, step := range [][]string{
		{"init", "--name=w", "--src=/host/src"},
		{"add", "/host/src"},
		{"commit", "-m", "mixed base"},
	} {
		if rc, logs := h.runCmd(step...); rc != 0 {
			t.Fatalf("%v: %v", step, logs)
		}
	}

	if err := h.fs.Remove("/host/src/README.md"); err != nil {
		t.Fatal(err)
	}
	commentOnly := []byte("package calc\n\n// comment-only revision\nfunc Add(a, b int) int { return a + b }\n")
	writeFile(t, h, "/host/src/calc.go", commentOnly)
	writeFile(t, h, "/host/src/notes.txt", []byte("new\n"))
	store := &remoteHarness{testHarness: h}
	before := storeSnapshot(store)
	for _, cmd := range []string{"status", "diff"} {
		rc, logs := h.runCmd(cmd)
		assertStoreIdentical(t, store, before)
		if rc != 0 || len(logs) != 4 || !strings.Contains(logs[0], " staged=0 ") ||
			logs[1] != "flint: inventory delete README.md" ||
			logs[2] != "flint: inventory modify calc.go" ||
			logs[3] != "flint: inventory add notes.txt" {
			t.Errorf("%s: rc=%d logs=%v", cmd, rc, logs)
		}
	}
	rc, logs := h.runCmd("commit", "-m", "content only")
	if rc != 0 || len(logs) != 1 || !strings.Contains(logs[0], " ops=0 ") {
		t.Fatalf("content-only commit: rc=%d logs=%v", rc, logs)
	}
	head := headChangeForTest(t, h)
	if len(head.Ops) != 0 {
		t.Fatalf("content-only Change Ops=%d want 0", len(head.Ops))
	}
	for _, cmd := range []string{"status", "diff"} {
		if rc, logs := h.runCmd(cmd); rc != 0 || len(logs) != 1 || !strings.Contains(logs[0], " staged=0 ") {
			t.Fatalf("%s after commit: %v", cmd, logs)
		}
	}
	m := headManifestForTest(t, h)
	if manifestRow(m, "README.md") != nil {
		t.Fatal("deleted README remained in complete inventory")
	}
	row := manifestRow(m, "calc.go")
	if row == nil || row.Blob == nil || *row.Blob != BlobID(commentOnly) {
		t.Fatalf("comment-only calc.go row = %+v", row)
	}

	rc, logs = h.runCmd("checkout", "--stream=main", "--dir=/host/out")
	if rc != 0 {
		t.Fatalf("checkout content-only head: rc=%d logs=%v", rc, logs)
	}
	if h.fs.Exists("/host/out/README.md") {
		t.Fatal("deleted README materialized")
	}
	if got, err := h.fs.ReadFile("/host/out/notes.txt", MaxFileReadBytes); err != nil || string(got) != "new\n" {
		t.Fatalf("added file checkout: %q err=%v", got, err)
	}
	got, err := h.fs.ReadFile("/host/out/calc.go", MaxFileReadBytes)
	if err != nil || !bytes.Equal(got, commentOnly) {
		t.Fatalf("comment-only checkout mismatch err=%v", err)
	}
}

func TestReviewMissingWorkspaceIsNotClean(t *testing.T) {
	h := newTestHarness(t)
	writeFile(t, h, "/host/src/README.md", []byte("base\n"))
	if rc, logs := h.runCmd("init", "--name=w", "--src=/host/src"); rc != 0 {
		t.Fatal(logs)
	}
	delete(h.fs.Files, "/host/src/README.md")
	delete(h.fs.Dirs, "/host/src")
	for _, cmd := range []string{"status", "diff"} {
		if rc, logs := h.runCmd(cmd); rc == 0 || strings.Contains(strings.Join(logs, "\n"), " staged=") {
			t.Fatalf("%s missing workspace: %v", cmd, logs)
		}
	}
}

func TestReviewRecoversHeadWithoutWriting(t *testing.T) {
	h := newTestHarness(t)
	writeMixedTree(t, h)
	for _, step := range [][]string{{"init", "--name=w", "--src=/host/src"}, {"commit", "-m", "base"}} {
		if rc, logs := h.runCmd(step...); rc != 0 {
			t.Fatalf("%v: %v", step, logs)
		}
	}
	idx, err := LoadStoreIndex(h.fs, h.root)
	if err != nil {
		t.Fatal(err)
	}
	st := idx.StreamsByName["main"]
	st.Head = nil
	if err := WriteStreamRecord(h.fs, h.root, st); err != nil {
		t.Fatal(err)
	}
	store := &remoteHarness{testHarness: h}
	before := storeSnapshot(store)
	for _, cmd := range []string{"status", "diff"} {
		if rc, logs := h.runCmd(cmd); rc != 0 || len(logs) != 1 || !strings.Contains(logs[0], " staged=0 ") {
			t.Fatalf("%s stale record: %v", cmd, logs)
		}
		assertStoreIdentical(t, store, before)
	}
	writeFile(t, h, ManifestLogPath(h.root, st.ID), []byte("torn"))
	for _, cmd := range []string{"status", "diff"} {
		if rc, logs := h.runCmd(cmd); rc == 0 || len(logs) != 1 || !strings.HasPrefix(logs[0], "flint: refuse manifest_torn") {
			t.Fatalf("%s unreadable head: %v", cmd, logs)
		}
	}
}

func TestCheckoutRefusesLinkLikeDestinationPrefixBeforeWrites(t *testing.T) {
	h := newTestHarness(t)
	writeFile(t, h, "/host/src/sub/file.txt", []byte("nested"))
	for _, step := range [][]string{
		{"init", "--name=w", "--src=/host/src"},
		{"add", "/host/src"},
		{"commit", "-m", "base"},
	} {
		if rc, logs := h.runCmd(step...); rc != 0 {
			t.Fatalf("%v: %v", step, logs)
		}
	}
	h.fs.Dirs["/host/out"] = true
	h.fs.Unsupported["/host/out/sub"] = true
	rc, logs := h.runCmd("checkout", "--stream=main", "--dir=/host/out")
	if rc != 1 || len(logs) != 1 || logs[0] != "flint: refuse path_unsafe sub/file.txt" {
		t.Fatalf("link-like prefix checkout: rc=%d logs=%v", rc, logs)
	}
	if h.fs.Exists("/host/out/sub/file.txt") {
		t.Fatal("unsafe checkout wrote through the link-like prefix")
	}
}

func TestInventoryExplicitOversizedAndUnsupportedRows(t *testing.T) {
	h := newTestHarness(t)
	oversized := bytes.Repeat([]byte{'x'}, MaxBlobBytes+1)
	writeFile(t, h, "/host/src/big.bin", oversized)
	h.fs.Unsupported["/host/src/link"] = true
	h.fs.Dirs["/host/src"] = true
	if rc, logs := h.runCmd("init", "--name=w", "--src=/host/src"); rc != 0 {
		t.Fatalf("init: %v", logs)
	}
	if rc, logs := h.runCmd("commit", "-m", "explicit incomplete"); rc != 0 {
		t.Fatalf("commit: %v", logs)
	}
	m := headManifestForTest(t, h)
	big := manifestRow(m, "big.bin")
	if big == nil || big.Blob != nil || big.Reason == nil || *big.Reason != "too_large" || big.Bytes != uint64(len(oversized)) {
		t.Fatalf("oversized row = %+v", big)
	}
	link := manifestRow(m, "link")
	if link == nil || link.Blob != nil || link.Reason == nil || *link.Reason != "unsupported" || link.Bytes != 0 || link.Mode != 0 {
		t.Fatalf("unsupported row = %+v", link)
	}
	rc, logs := h.runCmd("checkout", "--stream=main", "--dir=/host/out")
	if rc != 1 || len(logs) != 1 || !strings.HasPrefix(logs[0], "flint: refuse blob_missing ") {
		t.Fatalf("incomplete checkout: rc=%d logs=%v", rc, logs)
	}
	if h.fs.Exists("/host/out/big.bin") || h.fs.Exists("/host/out/link") {
		t.Fatal("incomplete checkout wrote a partial file")
	}
}

func TestCorruptContentBlobFailsBeforeCheckoutWrites(t *testing.T) {
	h := newTestHarness(t)
	writeMixedTree(t, h)
	for _, step := range [][]string{
		{"init", "--name=w", "--src=/host/src"},
		{"add", "/host/src"},
		{"commit", "-m", "mixed base"},
	} {
		if rc, logs := h.runCmd(step...); rc != 0 {
			t.Fatalf("%v: %v", step, logs)
		}
	}
	m := headManifestForTest(t, h)
	row := manifestRow(m, "asset.bin")
	if row == nil || row.Blob == nil {
		t.Fatal("asset row missing")
	}
	if err := h.fs.WriteFileSafe(ContentBlobPath(h.root, *row.Blob), []byte("poison")); err != nil {
		t.Fatal(err)
	}
	rc, logs := h.runCmd("checkout", "--stream=main", "--dir=/host/out")
	if rc != 1 || len(logs) != 1 || logs[0] != "flint: refuse blob_malformed asset.bin" {
		t.Fatalf("corrupt checkout: rc=%d logs=%v", rc, logs)
	}
	entries, err := h.fs.List("/host/out")
	if err == nil && len(entries) != 0 {
		t.Fatalf("corrupt checkout wrote partial tree: %+v", entries)
	}
}

func TestOccupiedCorruptContentSlotRefusesCommitBeforeHistoryWrite(t *testing.T) {
	h := newTestHarness(t)
	body := []byte("asset bytes\n")
	writeFile(t, h, "/host/src/asset.bin", body)
	if rc, logs := h.runCmd("init", "--name=w", "--src=/host/src"); rc != 0 {
		t.Fatalf("init: %v", logs)
	}
	id := BlobID(body)
	if err := h.fs.WriteFileSafe(ContentBlobPath(h.root, id), []byte("poison")); err != nil {
		t.Fatal(err)
	}
	rc, logs := h.runCmd("commit", "-m", "must fail")
	if rc != 1 || len(logs) != 1 || !strings.HasPrefix(logs[0], "flint: refuse blob_malformed ") {
		t.Fatalf("corrupt occupied slot: rc=%d logs=%v", rc, logs)
	}
	idx, err := LoadStoreIndex(h.fs, h.root)
	if err != nil {
		t.Fatal(err)
	}
	st := idx.StreamsByName["main"]
	if st == nil || st.Head != nil {
		t.Fatalf("refused commit advanced history: %+v", st)
	}
}
