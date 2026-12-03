package flintstore

import (
	"encoding/json"
	"sort"
	"strings"

	"virelai/ed25519"
	"virelai/sshlib"
)

// Content-layer bounds and wire identity adopted from the pinned upstream
// SPECREV 4 model (M218a). Blob bytes are SHA-256 content addressed; the
// signed manifest is the complete path inventory binding those ids.
const (
	MaxBlobBytes              = 1_800_000
	MaxManifestLines          = MaxChanges
	ManifestReasonTooLarge    = "too_large"
	ManifestReasonUnsupported = "unsupported"
	manifestSigDomain         = "flint-manifest-v1\n"
)

// ManifestFile is one inventory row. Blob nil is an explicit incomplete
// entry and must carry Reason; a present Blob never carries one.
type ManifestFile struct {
	Path   string  `json:"path"`
	Blob   *string `json:"blob"`
	Bytes  uint64  `json:"bytes"`
	Mode   uint32  `json:"mode"`
	Reason *string `json:"reason,omitempty"`
}

// Manifest is the signed complete source inventory for one Change.
type Manifest struct {
	Stream string         `json:"stream"`
	Change string         `json:"change"`
	Author string         `json:"author"`
	Files  []ManifestFile `json:"files"`
	Sig    string         `json:"sig"`
}

type manifestCanonical struct {
	Stream string         `json:"stream"`
	Change string         `json:"change"`
	Author string         `json:"author"`
	Files  []ManifestFile `json:"files"`
}

// ManifestLogPath is the per-stream additive manifest log.
func ManifestLogPath(root, streamID string) string {
	return root + "/manifests/" + streamID + ".jsonl"
}

// ContentBlobPath shards one content-addressed blob id beneath blobs/.
func ContentBlobPath(root, blobID string) string {
	return root + "/blobs/" + blobID[:2] + "/" + blobID[2:]
}

// BlobID returns the upstream rev-4 content id: lowercase SHA-256 hex of
// the exact file bytes.
func BlobID(body []byte) string {
	sum := sshlib.SHA256Sum(body)
	return sshlib.EncodeHex(sum[:])
}

func validManifestPath(path string) bool {
	if path == "" || strings.HasPrefix(path, "/") || strings.ContainsRune(path, 0) {
		return false
	}
	for _, part := range strings.Split(path, "/") {
		if part == "" || part == "." || part == ".." {
			return false
		}
	}
	return true
}

func validManifestReason(reason string) bool {
	return reason == ManifestReasonTooLarge || reason == ManifestReasonUnsupported
}

// ValidateManifestShape enforces the semantic invariants upstream assigns to
// manifests rather than to JSON decoding: normalized sorted paths, lower-hex
// identities, and exact blob/reason pairing.
func ValidateManifestShape(m *Manifest) error {
	if m == nil {
		return Refuse("manifest_torn", "")
	}
	if _, ok := ParseUUID(m.Stream); !ok {
		return Refuse("manifest_torn", "stream")
	}
	if _, ok := ParseUUID(m.Change); !ok {
		return Refuse("manifest_torn", "change")
	}
	if _, ok := parseHex32Lower(m.Author); !ok {
		return Refuse("manifest_torn", "author")
	}
	if _, ok := parseHex64Lower(m.Sig); !ok {
		return Refuse("manifest_torn", "sig")
	}
	prev := ""
	for i := range m.Files {
		f := &m.Files[i]
		if !validManifestPath(f.Path) {
			return Refuse("manifest_torn", "path")
		}
		if i > 0 && prev >= f.Path {
			return Refuse("manifest_torn", "files")
		}
		prev = f.Path
		if f.Blob == nil {
			if f.Reason == nil || !validManifestReason(*f.Reason) {
				return Refuse("manifest_torn", "reason")
			}
			continue
		}
		if f.Reason != nil {
			return Refuse("manifest_torn", "reason")
		}
		if _, ok := parseHex32Lower(*f.Blob); !ok {
			return Refuse("manifest_torn", "blob")
		}
	}
	return nil
}

// MarshalCanonicalManifest returns the JSON half of the rev-4 signature
// preimage: stream, change, author, files, with sig excluded.
func MarshalCanonicalManifest(m *Manifest) ([]byte, error) {
	c := manifestCanonical{Stream: m.Stream, Change: m.Change, Author: m.Author, Files: m.Files}
	return json.Marshal(c)
}

// ManifestSigMsg returns domain || canonical JSON.
func ManifestSigMsg(m *Manifest) ([]byte, error) {
	canon, err := MarshalCanonicalManifest(m)
	if err != nil {
		return nil, Refuse("manifest_torn", "")
	}
	out := make([]byte, 0, len(manifestSigDomain)+len(canon))
	out = append(out, manifestSigDomain...)
	out = append(out, canon...)
	return out, nil
}

// SignManifestWithSeed fills Author and Sig for one already complete files
// inventory. The caller remains responsible for wiping seed.
func SignManifestWithSeed(m *Manifest, seed []byte) error {
	var seedArr [32]byte
	copy(seedArr[:], seed)
	defer sshlib.Wipe(seedArr[:])
	pub := ed25519.EdDerivePublic(seedArr)
	m.Author = sshlib.EncodeHex(pub[:])
	msg, err := ManifestSigMsg(m)
	if err != nil {
		return err
	}
	sig := ed25519.EdSign(msg, seedArr)
	m.Sig = sshlib.EncodeHex(sig[:])
	return nil
}

// VerifyManifestSig checks m's Ed25519 signature against its embedded author.
func VerifyManifestSig(m *Manifest) bool {
	if ValidateManifestShape(m) != nil {
		return false
	}
	msg, err := ManifestSigMsg(m)
	if err != nil {
		return false
	}
	pub, _ := parseHex32Lower(m.Author)
	sig, _ := parseHex64Lower(m.Sig)
	return ed25519.EdVerify(sig, msg, pub)
}

// MarshalManifestLine serializes one complete signed manifest line.
func MarshalManifestLine(m *Manifest) ([]byte, error) {
	if err := ValidateManifestShape(m); err != nil {
		return nil, err
	}
	body, err := json.Marshal(m)
	if err != nil {
		return nil, Refuse("manifest_torn", "")
	}
	return append(body, '\n'), nil
}

type manifestWire struct {
	Stream *string         `json:"stream"`
	Change *string         `json:"change"`
	Author *string         `json:"author"`
	Files  json.RawMessage `json:"files"`
	Sig    *string         `json:"sig"`
}

type manifestFileWire struct {
	Path   *string         `json:"path"`
	Blob   json.RawMessage `json:"blob"`
	Bytes  *int64          `json:"bytes"`
	Mode   *int64          `json:"mode"`
	Reason json.RawMessage `json:"reason"`
}

func rawNullOrAbsent(raw json.RawMessage) bool {
	return len(raw) == 0 || string(raw) == "null"
}

// ParseManifestLine parses and validates one manifest JSONL line. Unlike a
// plain struct decode it distinguishes absent fields from zero values: every
// inventory row must carry path/blob/bytes/mode exactly as the rev-4 shape
// requires, while blob (and only blob) may be JSON null.
func ParseManifestLine(line []byte) (Manifest, error) {
	var m Manifest
	if len(line) == 0 || len(line) > MaxFileReadBytes || !json.Valid(line) {
		return m, Refuse("manifest_torn", "")
	}
	var w manifestWire
	if err := json.Unmarshal(line, &w); err != nil {
		return m, Refuse("manifest_torn", "")
	}
	if w.Stream == nil || w.Change == nil || w.Author == nil || w.Sig == nil || len(w.Files) == 0 || string(w.Files) == "null" {
		return m, Refuse("manifest_torn", "")
	}
	var raws []json.RawMessage
	if err := json.Unmarshal(w.Files, &raws); err != nil {
		return m, Refuse("manifest_torn", "")
	}
	m = Manifest{Stream: *w.Stream, Change: *w.Change, Author: *w.Author, Sig: *w.Sig, Files: []ManifestFile{}}
	for _, raw := range raws {
		var fw manifestFileWire
		if err := json.Unmarshal(raw, &fw); err != nil {
			return m, Refuse("manifest_torn", "")
		}
		if fw.Path == nil || len(fw.Blob) == 0 || fw.Bytes == nil || fw.Mode == nil || *fw.Bytes < 0 || *fw.Mode < 0 || uint64(*fw.Mode) > uint64(^uint32(0)) {
			return m, Refuse("manifest_torn", "")
		}
		f := ManifestFile{Path: *fw.Path, Bytes: uint64(*fw.Bytes), Mode: uint32(*fw.Mode)}
		if string(fw.Blob) != "null" {
			var blob string
			if err := json.Unmarshal(fw.Blob, &blob); err != nil {
				return m, Refuse("manifest_torn", "")
			}
			f.Blob = &blob
		}
		if !rawNullOrAbsent(fw.Reason) {
			var reason string
			if err := json.Unmarshal(fw.Reason, &reason); err != nil {
				return m, Refuse("manifest_torn", "")
			}
			f.Reason = &reason
		}
		m.Files = append(m.Files, f)
	}
	if err := ValidateManifestShape(&m); err != nil {
		return m, err
	}
	return m, nil
}

// ReadManifestLog loads a stream's manifest log. Missing logs are empty;
// malformed lines are manifest_torn rather than silently ignored.
func ReadManifestLog(fs FS, root, streamID string) ([]Manifest, error) {
	path := ManifestLogPath(root, streamID)
	if !fs.Exists(path) {
		return nil, nil
	}
	raw, err := fs.ReadFile(path, MaxFileReadBytes)
	if err != nil {
		if RefusalName(err) == "store_too_large" {
			return nil, Refuse("store_too_large", "manifests")
		}
		return nil, err
	}
	lines, err := ReadJSONLLines(raw)
	if err != nil {
		return nil, Refuse("manifest_torn", "")
	}
	if len(lines) > MaxManifestLines {
		return nil, Refuse("store_too_large", "manifests")
	}
	out := make([]Manifest, 0, len(lines))
	for _, line := range lines {
		m, err := ParseManifestLine(line)
		if err != nil {
			return nil, err
		}
		if !VerifyManifestSig(&m) {
			return nil, Refuse("manifest_torn", "sig")
		}
		out = append(out, m)
	}
	return out, nil
}

// FindManifest returns the manifest bound to changeID, or nil when absent.
func FindManifest(fs FS, root, streamID, changeID string) (*Manifest, error) {
	ms, err := ReadManifestLog(fs, root, streamID)
	if err != nil {
		return nil, err
	}
	for i := range ms {
		if ms[i].Change == changeID {
			cp := ms[i]
			return &cp, nil
		}
	}
	return nil, nil
}

// AppendManifest validates and durably appends one signed manifest line.
func AppendManifest(fs FS, root string, m *Manifest) error {
	if !VerifyManifestSig(m) {
		return Refuse("sig_invalid", "")
	}
	line, err := MarshalManifestLine(m)
	if err != nil {
		return err
	}
	if len(line) > MaxFileReadBytes {
		return Refuse("store_too_large", "manifests")
	}
	if err := EnsureDirAll(fs, root+"/manifests"); err != nil {
		return err
	}
	return fs.AppendSync(ManifestLogPath(root, m.Stream), line)
}

// WriteContentBlob writes body under its content id. Occupied slots are
// first-write-wins: exact bytes are reused, while any mismatch is corrupt
// content and fails before a replacement write is even attempted.
func WriteContentBlob(fs FS, root string, body []byte) (string, error) {
	if len(body) > MaxBlobBytes {
		return "", Refuse("store_too_large", "blob")
	}
	id := BlobID(body)
	path := ContentBlobPath(root, id)
	if fs.Exists(path) {
		existing, err := fs.ReadFile(path, MaxBlobBytes+1)
		if err != nil || BlobID(existing) != id {
			return "", Refuse("blob_malformed", path)
		}
		return id, nil
	}
	if err := EnsureDirAll(fs, root+"/blobs/"+id[:2]); err != nil {
		return "", err
	}
	if err := fs.WriteFileSafe(path, body); err != nil {
		return "", err
	}
	return id, nil
}

// ReadContentBlob reads and authenticates one content-addressed blob.
func ReadContentBlob(fs FS, root, blobID string) ([]byte, error) {
	if _, ok := parseHex32Lower(blobID); !ok {
		return nil, Refuse("blob_malformed", blobID)
	}
	path := ContentBlobPath(root, blobID)
	if !fs.Exists(path) {
		return nil, Refuse("blob_missing", blobID)
	}
	body, err := fs.ReadFile(path, MaxBlobBytes+1)
	if err != nil {
		return nil, Refuse("blob_malformed", blobID)
	}
	if BlobID(body) != blobID {
		return nil, Refuse("blob_malformed", blobID)
	}
	return body, nil
}

// ManifestFilesEqual compares inventory rows exactly, including explicit
// incomplete-state metadata.
func ManifestFilesEqual(a, b []ManifestFile) bool {
	if len(a) != len(b) {
		return false
	}
	for i := range a {
		av, bv := a[i], b[i]
		if av.Path != bv.Path || av.Bytes != bv.Bytes || av.Mode != bv.Mode {
			return false
		}
		if (av.Blob == nil) != (bv.Blob == nil) || (av.Reason == nil) != (bv.Reason == nil) {
			return false
		}
		if av.Blob != nil && *av.Blob != *bv.Blob {
			return false
		}
		if av.Reason != nil && *av.Reason != *bv.Reason {
			return false
		}
	}
	return true
}

func sortManifestFiles(files []ManifestFile) {
	sort.Slice(files, func(i, j int) bool { return files[i].Path < files[j].Path })
}
