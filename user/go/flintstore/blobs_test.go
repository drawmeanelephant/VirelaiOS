package flintstore

import (
	"strings"
	"testing"
)

func testAtomForBlob(name string, start, end uint32) StoredAtom {
	return StoredAtom{
		ID:      strings.Repeat("a", 32),
		Kind:    "fn",
		Name:    name,
		Hash:    strings.Repeat("11", 32),
		SigHash: strings.Repeat("22", 32),
		Span:    Span{File: "x.go", Start: start, End: end},
	}
}

func TestBlobCountRejectsEmptyOverflowAndOutOfRange(t *testing.T) {
	fs := NewMemFS()
	root := "/host/FLINT"
	for _, body := range []string{"", "   \n", "4097\n", "184467440737095516160000\n"} {
		if err := fs.WriteFileSafe(BlobCountPath(root), []byte(body)); err != nil {
			t.Fatal(err)
		}
		if _, err := BlobCount(fs, root); RefusalName(err) != "store_malformed" {
			t.Fatalf("count %q err=%v want store_malformed", body, err)
		}
	}
	if err := WriteBlobCount(fs, root, MaxBlobEntries+1); RefusalName(err) != "store_malformed" {
		t.Fatalf("write out-of-range count err=%v", err)
	}
}

func TestStoreFileBodiesCapacityPreflightLeavesNoPartialBatch(t *testing.T) {
	fs := NewMemFS()
	root := "/host/FLINT"
	if err := WriteBlobCount(fs, root, MaxBlobEntries-1); err != nil {
		t.Fatal(err)
	}
	src := []byte("abcdef")
	atoms := []StoredAtom{
		testAtomForBlob("A", 0, 3),
		testAtomForBlob("B", 3, 6),
	}
	err := StoreFileBodies(fs, root, "x.go", src, atoms)
	if RefusalName(err) != "store_too_large" {
		t.Fatalf("StoreFileBodies err=%v want store_too_large", err)
	}
	entries, _ := fs.List(BlobsDir(root))
	if len(entries) != 0 {
		t.Fatalf("capacity refusal wrote %d blob entries", len(entries))
	}
	n, err := BlobCount(fs, root)
	if err != nil || n != MaxBlobEntries-1 {
		t.Fatalf("count=%d err=%v after refused batch", n, err)
	}
}

func TestBlobExistingDirectoryIsNotSuccessfulWrite(t *testing.T) {
	fs := NewMemFS()
	root := "/host/FLINT"
	key := strings.Repeat("ab", 32)
	if err := EnsureDirAll(fs, BlobsDir(root)); err != nil {
		t.Fatal(err)
	}
	fs.Dirs[BlobPath(root, key)] = true
	if err := StoreBlob(fs, root, key, []byte("body")); err == nil {
		t.Fatal("directory at blob key was accepted as an existing body")
	}
}

func TestBlobIdempotentWriteAtFullLane(t *testing.T) {
	fs := NewMemFS()
	root := "/host/FLINT"
	key := strings.Repeat("cd", 32)
	if err := StoreBlob(fs, root, key, []byte("body")); err != nil {
		t.Fatal(err)
	}
	if err := WriteBlobCount(fs, root, MaxBlobEntries); err != nil {
		t.Fatal(err)
	}
	if err := StoreBlob(fs, root, key, []byte("body")); err != nil {
		t.Fatalf("existing key at full lane: %v", err)
	}
}
