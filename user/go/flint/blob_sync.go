package main

import (
	"encoding/hex"
	"encoding/json"

	"virelai/flintstore"
	"virelai/vi"
)

const maxBlobWireBytes = flintstore.MaxBlobWireBytes

// Blob transport (M215c): replicate the content lane beside signed history.
// Atom bodies are required because a later merge can combine Atoms into a
// file version that never existed verbatim; file bodies ride beside them so
// checkout can preserve the exact source representation when one exists.

type blobAtomNeed struct {
	name string
	keys []string // M215b name-aware first, M215a hash-only fallback
}

type blobFileNeed struct {
	rel      string
	fileKeys []string // M215b name-aware first, M215a hash-only fallback
	atoms    []blobAtomNeed
}

func blobNeedsForAtoms(atoms []StoredAtom) ([]blobFileNeed, error) {
	byFile, files := groupAtomsByFile(atoms)
	out := make([]blobFileNeed, 0, len(files))
	for _, rel := range files {
		group := byFile[rel]
		fileV2, err := fileBlobKey(rel, group)
		if err != nil {
			return nil, err
		}
		fileV1, err := fileBlobKeyV1(rel, group)
		if err != nil {
			return nil, err
		}
		need := blobFileNeed{rel: rel, fileKeys: []string{fileV2, fileV1}}
		for _, a := range group {
			keyV2, err := atomBodyKey(a)
			if err != nil {
				return nil, err
			}
			need.atoms = append(need.atoms, blobAtomNeed{
				name: a.Name,
				keys: []string{keyV2, a.Hash},
			})
		}
		out = append(out, need)
	}
	return out, nil
}

func localBlobBody(fs FS, root, key string) ([]byte, bool, error) {
	body, err := readBlob(fs, root, key)
	if err != nil {
		return nil, false, err
	}
	return body, body != nil, nil
}

func refusalIs(err error, names ...string) bool {
	re, ok := err.(*RefuseError)
	if !ok {
		return false
	}
	for _, name := range names {
		if re.Code == name {
			return true
		}
	}
	return false
}

func (c *syncClient) blobWrite(key string, body []byte) error {
	if len(body) > maxBlobWireBytes {
		return refuse("blob_too_large", key)
	}
	seq := c.nextSeq()
	req := `{"op":"blob_write","seq":` + vi.Itoa64(int64(seq)) + `,"key":` + q(key) + `,"hex":` + q(hex.EncodeToString(body)) + `}`
	obj, err := c.send([]byte(req))
	if err != nil {
		return err
	}
	if _, err := c.checkOK(obj, seq); err != nil {
		return err
	}
	if c.blobPresent == nil {
		c.blobPresent = map[string]bool{}
	}
	c.blobPresent[key] = true
	return nil
}

func (c *syncClient) blobRead(key string) ([]byte, error) {
	seq := c.nextSeq()
	req := `{"op":"blob_read","seq":` + vi.Itoa64(int64(seq)) + `,"key":` + q(key) + `}`
	resp, err := c.send([]byte(req))
	if err != nil {
		return nil, err
	}
	if _, err := c.checkOK(resp, seq); err != nil {
		return nil, err
	}
	raw, ok := resp["hex"]
	if !ok {
		return nil, refuse("remote_malformed", "missing hex")
	}
	var hexBody string
	if err := json.Unmarshal(raw, &hexBody); err != nil {
		return nil, refuse("remote_malformed", "hex must be a string")
	}
	if len(hexBody)%2 != 0 {
		return nil, refuse("remote_malformed", "odd hex body")
	}
	for i := 0; i < len(hexBody); i++ {
		ch := hexBody[i]
		if (ch < '0' || ch > '9') && (ch < 'a' || ch > 'f') {
			return nil, refuse("remote_malformed", "non-lowercase hex body")
		}
	}
	body, err := hex.DecodeString(hexBody)
	if err != nil {
		return nil, refuse("remote_malformed", "bad hex body")
	}
	if len(body) > maxBlobWireBytes {
		return nil, refuse("remote_malformed", "blob exceeds wire bound")
	}
	if c.blobPresent == nil {
		c.blobPresent = map[string]bool{}
	}
	c.blobPresent[key] = true
	return body, nil
}

func (c *syncClient) blobKnownRemote(key string) bool {
	return c.blobPresent != nil && c.blobPresent[key]
}

// remoteBlobPresent probes one key. Missing or oversized bodies are both
// "not usable here"; transport and server failures remain hard errors.
func (c *syncClient) remoteBlobPresent(key string) (bool, error) {
	if c.blobKnownRemote(key) {
		return true, nil
	}
	_, err := c.blobRead(key)
	if err == nil {
		return true, nil
	}
	if refusalIs(err, "blob_missing", "blob_too_large") {
		return false, nil
	}
	return false, err
}

func (c *syncClient) uploadOneLocalBlob(fs FS, root, key string) (bool, bool, error) {
	if c.blobUnsupported {
		return true, false, nil
	}
	body, ok, err := localBlobBody(fs, root, key)
	if err != nil || !ok {
		return false, false, err
	}
	if len(body) > maxBlobWireBytes {
		return false, true, nil
	}
	if c.blobKnownRemote(key) {
		return true, false, nil
	}
	if err := c.blobWrite(key, body); err != nil {
		// spec_rev-3/history-only servers answer usage for an unknown op.
		// Preserve append compatibility with them; a blob-aware pull still
		// fails closed if the body never becomes fetchable.
		if refusalIs(err, "usage") {
			c.blobUnsupported = true
			return true, false, nil
		}
		return false, false, err
	}
	return true, false, nil
}

// uploadBlobsForAtoms publishes the content needed by one stream head before
// the append that can make that head visible remotely. Atom bodies are
// mandatory; file bodies are replicated when a transportable local copy
// exists, but a remote without one can still synthesize from Atom bodies.
func (c *syncClient) uploadBlobsForAtoms(fs FS, root string, atoms []StoredAtom) error {
	needs, err := blobNeedsForAtoms(atoms)
	if err != nil {
		return err
	}
	for _, fileNeed := range needs {
		for _, key := range fileNeed.fileKeys {
			_, _, err := c.uploadOneLocalBlob(fs, root, key)
			if err != nil {
				return err
			}
		}
		for _, atomNeed := range fileNeed.atoms {
			uploaded := false
			oversized := false
			for _, key := range atomNeed.keys {
				ok, big, err := c.uploadOneLocalBlob(fs, root, key)
				if err != nil {
					return err
				}
				oversized = oversized || big
				if ok {
					uploaded = true
					break
				}
			}
			if !uploaded {
				for _, key := range atomNeed.keys {
					present, err := c.remoteBlobPresent(key)
					if err != nil {
						return err
					}
					if present {
						uploaded = true
						break
					}
				}
			}
			if !uploaded {
				if oversized {
					return refuse("blob_too_large", fileNeed.rel+" "+atomNeed.name)
				}
				return refuse("blob_missing", fileNeed.rel+" "+atomNeed.name)
			}
		}
	}
	return nil
}

func (c *syncClient) fetchOptionalFileBlob(fs FS, root string, fileNeed blobFileNeed) error {
	for _, key := range fileNeed.fileKeys {
		_, ok, err := localBlobBody(fs, root, key)
		if err != nil {
			return err
		}
		if ok {
			return nil
		}
	}
	for _, key := range fileNeed.fileKeys {
		body, err := c.blobRead(key)
		if err != nil {
			if refusalIs(err, "blob_missing", "blob_too_large") {
				continue
			}
			return err
		}
		return storeBlob(fs, root, key, body)
	}
	return nil
}

func (c *syncClient) fetchOneAtomBlob(fs FS, root, rel string, atomNeed blobAtomNeed) error {
	for _, key := range atomNeed.keys {
		_, ok, err := localBlobBody(fs, root, key)
		if err != nil {
			return err
		}
		if ok {
			return nil
		}
	}
	oversized := false
	for _, key := range atomNeed.keys {
		body, err := c.blobRead(key)
		if err != nil {
			if refusalIs(err, "blob_missing") {
				continue
			}
			if refusalIs(err, "blob_too_large") {
				oversized = true
				continue
			}
			return err
		}
		return storeBlob(fs, root, key, body)
	}
	if oversized {
		return refuse("blob_too_large", rel+" "+atomNeed.name)
	}
	return refuse("blob_missing", rel+" "+atomNeed.name)
}

// fetchBlobsForAtoms completes the local content lane for one replicated
// head before its history is published locally.
func (c *syncClient) fetchBlobsForAtoms(fs FS, root string, atoms []StoredAtom) error {
	needs, err := blobNeedsForAtoms(atoms)
	if err != nil {
		return err
	}
	for _, fileNeed := range needs {
		if err := c.fetchOptionalFileBlob(fs, root, fileNeed); err != nil {
			return err
		}
		for _, atomNeed := range fileNeed.atoms {
			if err := c.fetchOneAtomBlob(fs, root, fileNeed.rel, atomNeed); err != nil {
				return err
			}
		}
	}
	return nil
}
