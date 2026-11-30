package main

import (
	"virelai/flintstore"
)

// Blob-lane migration bindings: the CLI, FLINTD.ELF, and the sync client
// share the implementation in virelai/flintstore. These wrappers preserve
// the CLI package's historical spellings for its materialization tests.

func blobsDir(root string) string      { return flintstore.BlobsDir(root) }
func blobPath(root, key string) string { return flintstore.BlobPath(root, key) }

func fileBlobKeyV1(rel string, atoms []StoredAtom) (string, error) {
	return flintstore.FileBlobKeyV1(rel, atoms)
}

func fileBlobKey(rel string, atoms []StoredAtom) (string, error) {
	return flintstore.FileBlobKey(rel, atoms)
}

func atomBodyKey(a StoredAtom) (string, error) { return flintstore.AtomBodyKey(a) }

func putBlob(fs FS, root, key string, body []byte, n *int) error {
	return flintstore.PutBlob(fs, root, key, body, n)
}

func storeBlob(fs FS, root, key string, body []byte) error {
	return flintstore.StoreBlob(fs, root, key, body)
}

func blobCountPath(root string) string { return flintstore.BlobCountPath(root) }

func blobCount(fs FS, root string) (int, error) { return flintstore.BlobCount(fs, root) }

func writeBlobCount(fs FS, root string, n int) error {
	return flintstore.WriteBlobCount(fs, root, n)
}

func readBlob(fs FS, root, key string) ([]byte, error) {
	return flintstore.ReadBlob(fs, root, key)
}

func storeFileBodies(fs FS, root, rel string, src []byte, atoms []StoredAtom) error {
	return flintstore.StoreFileBodies(fs, root, rel, src, atoms)
}

func fileAtomGroup(atoms []StoredAtom, rel string) []StoredAtom {
	return flintstore.FileAtomGroup(atoms, rel)
}

func groupAtomsByFile(atoms []StoredAtom) (map[string][]StoredAtom, []string) {
	return flintstore.GroupAtomsByFile(atoms)
}
