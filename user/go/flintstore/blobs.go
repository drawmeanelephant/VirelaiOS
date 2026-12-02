package flintstore

import (
	"encoding/binary"
	"encoding/hex"
	"sort"
	"strings"

	"virelai/sshlib"
	"virelai/vi"
)

// Blob lane (M215a, ADR 0049 amendment — the additive store extension):
// <root>/blobs/<hex64> holds two body classes that let a replayed Atom
// table materialize back into source.
//
//   - Atom bodies: blobs/<atomBodyKey> = the raw span bytes
//     src[span.start:span.end] of that Atom version, written by `flint add`
//     for every Atom of every touched file. Readers fall back to the M215a
//     hash-only key for pre-rename stores.
//   - File bodies: blobs/<fileKey> = the complete source file bytes of one
//     file version, where fileKey derives from the file's Atom name/hash
//     tuple (see FileBlobKey). The file's Atom identities name its body:
//     replaying a head reproduces the tuple, so the file body is locatable
//     from the Atom table alone — no schema change to Op or Change.
//
// These keys are identity digests, not SHA-256 digests of the stored bytes.
// Bodies whose canonical Atom form is identical share one key; first write
// wins. Materialization verifies a body by reparsing it against the signed
// Atom table before trusting it.

const srcBlobDomain = "FLINT-SRC/1\x00"
const srcBlobDomainV2 = "FLINT-SRC/2\x00"
const atomBodyBlobDomainV2 = "FLINT-ATOM-BODY/2\x00"

// BlobsDir returns <root>/blobs.
func BlobsDir(root string) string { return root + "/blobs" }

// BlobPath returns <root>/blobs/<key>.
func BlobPath(root, key string) string { return BlobsDir(root) + "/" + key }

func blobString(buf []byte, s string) []byte {
	var le [4]byte
	binary.LittleEndian.PutUint32(le[:], uint32(len(s)))
	buf = append(buf, le[:]...)
	return append(buf, s...)
}

func atomHashBytes(a StoredAtom) ([]byte, error) {
	hb, err := hex.DecodeString(a.Hash)
	if err != nil || len(hb) != 32 {
		return nil, Refuse("atom_malformed", a.Name)
	}
	return hb, nil
}

// FileBlobKeyV1 is the M215a key derivation, retained only as a read
// fallback for stores written before M215b.
func FileBlobKeyV1(rel string, atoms []StoredAtom) (string, error) {
	buf := append([]byte(srcBlobDomain), blobString(nil, rel)...)
	var le [4]byte
	binary.LittleEndian.PutUint32(le[:], uint32(len(atoms)))
	buf = append(buf, le[:]...)
	for _, a := range atoms {
		hb, err := atomHashBytes(a)
		if err != nil {
			return "", err
		}
		buf = append(buf, hb...)
	}
	sum := sshlib.SHA256Sum(buf)
	return hex.EncodeToString(sum[:]), nil
}

// FileBlobKey derives the content id of one file version. M215b uses
// FLINT-SRC/2 and includes each Atom's name beside its hash: ADR 0049
// deliberately excludes names from canonical hashes, so the M215a tuple
// could not distinguish a renamed declaration's file version.
func FileBlobKey(rel string, atoms []StoredAtom) (string, error) {
	buf := append([]byte(srcBlobDomainV2), blobString(nil, rel)...)
	var le [4]byte
	binary.LittleEndian.PutUint32(le[:], uint32(len(atoms)))
	buf = append(buf, le[:]...)
	for _, a := range atoms {
		hb, err := atomHashBytes(a)
		if err != nil {
			return "", err
		}
		buf = blobString(buf, a.Name)
		buf = append(buf, hb...)
	}
	sum := sshlib.SHA256Sum(buf)
	return hex.EncodeToString(sum[:]), nil
}

// AtomBodyKey is the M215b name-aware Atom body key. The legacy key was the
// canonical hash alone; a pure rename keeps that hash but changes the raw
// declaration bytes, so the old key cannot name both bodies.
func AtomBodyKey(a StoredAtom) (string, error) {
	hb, err := atomHashBytes(a)
	if err != nil {
		return "", err
	}
	buf := append([]byte(atomBodyBlobDomainV2), blobString(nil, a.Name)...)
	buf = append(buf, hb...)
	sum := sshlib.SHA256Sum(buf)
	return hex.EncodeToString(sum[:]), nil
}

// PutBlob writes one body under blobs/<key> idempotently (WriteFileSafe is
// temp + fsync + rename), enforcing the 4 MiB body bound and the 4096-entry
// lane bound, counting newly written keys through *n so a batch caller pays
// one count-file write instead of one per body. The bound is a count file,
// never a listing: the guest's paged directory snapshot stops at 256
// entries (the legacy window at 16), so a lane that can reach 4096 bodies
// cannot be enumerated. The count is bumped only after bodies land, so a
// crash undercounts — loosening, never tightening — the bound.
func PutBlob(fs FS, root, key string, body []byte, n *int) error {
	if len(body) > MaxFileReadBytes {
		return Refuse("store_too_large", "blob")
	}
	if err := EnsureDirAll(fs, BlobsDir(root)); err != nil {
		return err
	}
	p := BlobPath(root, key)
	if fs.Exists(p) {
		// Exists is deliberately type-agnostic (a directory answers true on
		// both backends). A blob key occupied by a non-file is lane corruption,
		// never an idempotently successful write.
		if _, err := fs.ReadFile(p, MaxFileReadBytes); err != nil {
			return err
		}
		return nil
	}
	if *n >= MaxBlobEntries {
		return Refuse("store_too_large", "blobs")
	}
	if err := fs.WriteFileSafe(p, body); err != nil {
		return err
	}
	*n++
	return nil
}

// StoreBlob is the single-body PutBlob: it owns the count read/write.
func StoreBlob(fs FS, root, key string, body []byte) error {
	n, err := BlobCount(fs, root)
	if err != nil {
		return err
	}
	m := n
	if err := PutBlob(fs, root, key, body, &m); err != nil {
		return err
	}
	if m != n {
		return WriteBlobCount(fs, root, m)
	}
	return nil
}

// BlobCountPath is the lane's bookkeeping sibling — outside blobs/ so its
// name can never collide with a <hex64> content key.
func BlobCountPath(root string) string { return root + "/blobs.count" }

// BlobCount reads the lane's write-side entry count; an absent counter is
// an empty lane (older stores and fresh checkouts have none).
func BlobCount(fs FS, root string) (int, error) {
	p := BlobCountPath(root)
	if !fs.Exists(p) {
		return 0, nil
	}
	b, err := fs.ReadFile(p, 64)
	if err != nil {
		return 0, err
	}
	s := strings.TrimSpace(string(b))
	if s == "" {
		return 0, Refuse("store_malformed", "blobs.count")
	}
	n := 0
	for _, c := range s {
		if c < '0' || c > '9' {
			return 0, Refuse("store_malformed", "blobs.count")
		}
		n = n*10 + int(c-'0')
		if n > MaxBlobEntries {
			return 0, Refuse("store_malformed", "blobs.count")
		}
	}
	return n, nil
}

// WriteBlobCount writes the lane's entry count.
func WriteBlobCount(fs FS, root string, n int) error {
	if n < 0 || n > MaxBlobEntries {
		return Refuse("store_malformed", "blobs.count")
	}
	return fs.WriteFileSafe(BlobCountPath(root), []byte(vi.Itoa64(int64(n))+"\n"))
}

// ReadBlob loads blobs/<key> bounded; it returns (nil, nil) when the lane
// has no such body — callers name the refusal.
func ReadBlob(fs FS, root, key string) ([]byte, error) {
	p := BlobPath(root, key)
	if !fs.Exists(p) {
		return nil, nil
	}
	body, err := fs.ReadFile(p, MaxFileReadBytes)
	if err == nil && body == nil {
		body = []byte{}
	}
	return body, err
}

// StoreFileBodies writes the blob lane's share of one staged file version:
// every Atom body keyed by its name-aware identity plus the complete file
// body keyed by the file's Atom identity tuple. `atoms` is the file's
// entries in the new table order. Capacity is preflighted before the first
// body write, and the count is persisted after each landed body so an
// ordinary partial failure cannot leave written keys uncounted.
func StoreFileBodies(fs FS, root, rel string, src []byte, atoms []StoredAtom) error {
	type planned struct {
		key  string
		body []byte
	}
	plans := make([]planned, 0, len(atoms)+1)
	seen := make(map[string]bool, len(atoms)+1)
	for _, a := range atoms {
		if int(a.Span.End) > len(src) || a.Span.Start >= a.Span.End {
			return Refuse("atom_malformed", rel+" "+a.Name)
		}
		bodyKey, err := AtomBodyKey(a)
		if err != nil {
			return err
		}
		if seen[bodyKey] {
			continue
		}
		seen[bodyKey] = true
		plans = append(plans, planned{key: bodyKey, body: src[a.Span.Start:a.Span.End]})
	}
	key, err := FileBlobKey(rel, atoms)
	if err != nil {
		return err
	}
	if !seen[key] {
		seen[key] = true
		plans = append(plans, planned{key: key, body: src})
	}

	n, err := BlobCount(fs, root)
	if err != nil {
		return err
	}
	missing := 0
	for _, plan := range plans {
		if !fs.Exists(BlobPath(root, plan.key)) {
			missing++
		}
	}
	if n+missing > MaxBlobEntries {
		return Refuse("store_too_large", "blobs")
	}

	m := n
	for _, plan := range plans {
		before := m
		if err := PutBlob(fs, root, plan.key, plan.body, &m); err != nil {
			return err
		}
		if m != before {
			if err := WriteBlobCount(fs, root, m); err != nil {
				return err
			}
		}
	}
	return nil
}

// FileAtomGroup filters a table-sorted Atom list down to one file, keeping
// order.
func FileAtomGroup(atoms []StoredAtom, rel string) []StoredAtom {
	out := make([]StoredAtom, 0, 8)
	for _, a := range atoms {
		if a.Span.File == rel {
			out = append(out, a)
		}
	}
	return out
}

// GroupAtomsByFile buckets a table-sorted Atom list by file and returns the
// file names in sorted order.
func GroupAtomsByFile(atoms []StoredAtom) (map[string][]StoredAtom, []string) {
	byFile := map[string][]StoredAtom{}
	for _, a := range atoms {
		byFile[a.Span.File] = append(byFile[a.Span.File], a)
	}
	files := make([]string, 0, len(byFile))
	for rel := range byFile {
		files = append(files, rel)
	}
	sort.Strings(files)
	return byFile, files
}
