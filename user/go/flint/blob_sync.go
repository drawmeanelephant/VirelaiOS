package main

import (
	"bytes"
	"encoding/hex"
	"encoding/json"
	"slices"
	"sort"

	"virelai/flintstore"
	"virelai/vi"
)

const maxBlobWireBytes = flintstore.MaxBlobWireBytes

// Blob transport (M215c): replicate the content lane beside signed history.
// Atom bodies are required because a later merge can combine Atoms into a
// file version that never existed verbatim; file bodies ride beside them so
// checkout can preserve the exact source representation when one exists.

type blobAtomNeed struct {
	rel  string
	name string
	v2   string
	v1   string
}

type blobFileNeed struct {
	rel      string
	fileKeys []string // M215b name-aware first, M215a hash-only fallback
	atoms    []StoredAtom
}

func fileBlobNeeds(atoms []StoredAtom) ([]blobFileNeed, error) {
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
		out = append(out, blobFileNeed{rel: rel, fileKeys: []string{fileV2, fileV1}, atoms: group})
	}
	return out, nil
}

// blobAtomNeedsForTables unions required Atom bodies across every head that
// can become visible. Atom identity, not file membership, is the requirement
// here: a crash-recovered prefix may name an Atom version that the final head
// later renames, modifies, moves, or deletes.
func blobAtomNeedsForTables(tables ...[]StoredAtom) ([]blobAtomNeed, error) {
	seen := map[string]bool{}
	out := []blobAtomNeed{}
	for _, atoms := range tables {
		for _, a := range atoms {
			keyV2, err := atomBodyKey(a)
			if err != nil {
				return nil, err
			}
			if seen[keyV2] {
				continue
			}
			seen[keyV2] = true
			out = append(out, blobAtomNeed{
				rel:  a.Span.File,
				name: a.Name,
				v2:   keyV2,
				v1:   a.Hash,
			})
		}
	}
	return out, nil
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
	_, err = c.checkOK(obj, seq)
	return err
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
	return body, nil
}

// readRemoteCandidate distinguishes absence from an occupied, oversized key.
// The latter cannot accept a replacement in a first-write-wins lane.
func (c *syncClient) readRemoteCandidate(key string) (body []byte, oversized bool, err error) {
	body, err = c.blobRead(key)
	switch {
	case refusalIs(err, "blob_missing"):
		return nil, false, nil
	case refusalIs(err, "blob_too_large"):
		return nil, true, nil
	default:
		return body, false, err
	}
}

// planAtomUpload selects the remote body or a local candidate for the v2
// slot. A local v1 body can populate that slot only after validation against
// the name-aware identity.
func (c *syncClient) planAtomUpload(fs FS, root string, need blobAtomNeed, bodies, pending map[string][]byte) error {
	v2, remoteV2Big, err := c.readRemoteCandidate(need.v2)
	if err != nil {
		return err
	}
	if v2 != nil {
		bodies[need.v2] = v2
		return nil
	}
	var localV2Big bool
	if !remoteV2Big {
		local, err := readBlob(fs, root, need.v2)
		if err != nil {
			return err
		}
		localV2Big = len(local) > maxBlobWireBytes
		if local != nil && !localV2Big {
			bodies[need.v2], pending[need.v2] = local, local
			return nil
		}
	}
	if bodies[need.v1] != nil {
		return nil // another name already read this hash-only fallback
	}
	v1, remoteV1Big, err := c.readRemoteCandidate(need.v1)
	if err != nil {
		return err
	}
	if v1 != nil {
		bodies[need.v1] = v1
		return nil
	}
	local, err := readBlob(fs, root, need.v1)
	if err != nil {
		return err
	}
	if local != nil && !remoteV2Big && len(local) <= maxBlobWireBytes {
		bodies[need.v2], pending[need.v2] = local, local
		return nil
	}
	if remoteV2Big || localV2Big || remoteV1Big || len(local) > maxBlobWireBytes {
		return refuse("blob_too_large", need.name)
	}
	return refuse("blob_missing", need.name)
}

// uploadOptionalFileBlobs replicates verified exact source when available.
// Only v2 keys receive new uploads; legacy files can supply their bytes.
func (c *syncClient) uploadOptionalFileBlobs(fs FS, root string, atoms []StoredAtom) error {
	needs, err := fileBlobNeeds(atoms)
	if err != nil {
		return err
	}
	for _, need := range needs {
		for _, key := range need.fileKeys {
			body, err := readBlob(fs, root, key)
			if err != nil || body == nil || len(body) > maxBlobWireBytes || verifyFileBody(need.rel, body, need.atoms) != nil {
				continue
			}
			v2 := need.fileKeys[0]
			remote, oversized, err := c.readRemoteCandidate(v2)
			if err != nil {
				if refusalIs(err, "usage") {
					printLegacyBlobUnsupported(c, "blob_read")
					c.blobUnsupported = true
					return nil
				}
				return err
			}
			if remote == nil && !oversized {
				if err := c.blobWrite(v2, body); err != nil {
					if refusalIs(err, "usage") {
						printLegacyBlobUnsupported(c, "blob_write")
						c.blobUnsupported = true
						return nil
					}
					if !refusalIs(err, "store_too_large") {
						return err
					}
				}
			}
			break
		}
	}
	return nil
}

// uploadBlobsForAtomSets proves the prospective remote lane before writing
// any body, then checks which bytes landed before history can be appended.
func (c *syncClient) uploadBlobsForAtomSets(fs FS, root string, finalAtoms []StoredAtom, coverageTables ...[]StoredAtom) error {
	tables := append([][]StoredAtom{finalAtoms}, coverageTables...)
	atomNeeds, err := blobAtomNeedsForTables(tables...)
	if err != nil {
		return err
	}
	if c.blobUnsupported {
		return nil
	}
	bodies, pending := map[string][]byte{}, map[string][]byte{}
	for _, need := range atomNeeds {
		if err := c.planAtomUpload(fs, root, need, bodies, pending); err != nil {
			// Keep compatibility with pre-content history-only servers, but
			// say which wire shape caused the degradation.
			if refusalIs(err, "usage") {
				printLegacyBlobUnsupported(c, "blob_read")
				c.blobUnsupported = true
				return nil
			}
			return err
		}
	}
	source := atomBodySourceFromMap(bodies)
	if err := validateAtomTablesMaterializableWithSource(tables, source); err != nil {
		return err
	}
	changed := false
	for _, need := range atomNeeds {
		key := need.v2
		body, ok := pending[key]
		if !ok {
			continue
		}
		if err := c.blobWrite(key, body); err != nil {
			if refusalIs(err, "usage") {
				printLegacyBlobUnsupported(c, "blob_write")
				c.blobUnsupported = true
				return nil
			}
			return err
		}
		// Read back the actual winner in case another writer filled the
		// slot after the absent probe.
		actual, err := c.blobRead(key)
		if err != nil {
			return err
		}
		changed = changed || !bytes.Equal(actual, body)
		bodies[key] = actual
	}
	if changed {
		if err := validateAtomTablesMaterializableWithSource(tables, source); err != nil {
			return err
		}
	}
	return c.uploadOptionalFileBlobs(fs, root, finalAtoms)
}

func (c *syncClient) fetchOptionalFileBlob(fs FS, root string, need blobFileNeed) error {
	for _, key := range need.fileKeys {
		local, err := readBlob(fs, root, key)
		if err != nil {
			continue
		}
		if local != nil {
			if verifyFileBody(need.rel, local, need.atoms) == nil {
				return nil
			}
			continue // an occupied slot cannot be repaired by a fetch
		}
		body, _, err := c.readRemoteCandidate(key)
		if err != nil {
			return err
		}
		if body != nil && verifyFileBody(need.rel, body, need.atoms) == nil {
			return storeBlob(fs, root, key, body)
		}
	}
	return nil
}

func (c *syncClient) fetchOneAtomBlob(fs FS, root string, need blobAtomNeed, staged map[string][]byte) error {
	oversized := false
	for _, key := range []string{need.v2, need.v1} {
		local, err := readBlob(fs, root, key)
		if err != nil {
			return err
		}
		if local != nil || staged[key] != nil {
			return nil
		}
		body, big, err := c.readRemoteCandidate(key)
		if err != nil {
			return err
		}
		oversized = oversized || big
		if body != nil {
			staged[key] = body
			return nil
		}
	}
	if oversized {
		return refuse("blob_too_large", need.rel+" "+need.name)
	}
	return refuse("blob_missing", need.rel+" "+need.name)
}

// atomBodySourceWithOverlay models the committed lane after the staged
// writes: v2 precedes v1, and a local key keeps its first-written bytes.
func atomBodySourceWithOverlay(fs FS, root string, overlay map[string][]byte) func(StoredAtom) ([]byte, error) {
	return func(a StoredAtom) ([]byte, error) {
		return readAtomBodyWithOverlay(fs, root, a, overlay)
	}
}

// atomBodySourceFromMap proves a remote lane without consulting local state.
func atomBodySourceFromMap(bodies map[string][]byte) func(StoredAtom) ([]byte, error) {
	return func(a StoredAtom) ([]byte, error) {
		key, err := atomBodyKey(a)
		if err != nil {
			return nil, err
		}
		if body, ok := bodies[key]; ok {
			return body, nil
		}
		if body, ok := bodies[a.Hash]; ok {
			return body, nil
		}
		return nil, nil
	}
}

// validateAtomTablesMaterializableWithSource proves the mandatory Atom lane
// can synthesize every file version that history may publish. The emitter
// reparses its synthesis against the signed Atom identities; running it here
// turns a stale hash-only fallback or poisoned first-write body into a
// pre-publication refusal instead of a later checkout failure. Repeated
// versions can share a proof only when their identities and spans match.
func validateAtomTablesMaterializableWithSource(tables [][]StoredAtom, source func(StoredAtom) ([]byte, error)) error {
	validated := map[string][]StoredAtom{}
	for _, atoms := range tables {
		byFile, files := groupAtomsByFile(atoms)
		for _, rel := range files {
			group := byFile[rel]
			if slices.EqualFunc(validated[rel], group, func(a, b StoredAtom) bool {
				return a.Kind == b.Kind && a.Name == b.Name && a.Hash == b.Hash &&
					a.SigHash == b.SigHash && a.Span == b.Span
			}) {
				continue
			}
			if _, err := emitCanonicalFileWithBodySource(rel, group, source); err != nil {
				return err
			}
			validated[rel] = group
		}
	}
	return nil
}

// fetchBlobsForAtomSets completes the local content lane before replicated
// history is published locally. coverageTables are every prefix head a torn
// append or crash recovery could make visible; finalAtoms supplies the
// optional exact file representations.
func (c *syncClient) fetchBlobsForAtomSets(fs FS, root string, finalAtoms []StoredAtom, coverageTables ...[]StoredAtom) error {
	if c.blobUnsupported {
		return nil
	}
	tables := append([][]StoredAtom{finalAtoms}, coverageTables...)
	atomNeeds, err := blobAtomNeedsForTables(tables...)
	if err != nil {
		return err
	}
	staged := map[string][]byte{}
	for _, atomNeed := range atomNeeds {
		if err := c.fetchOneAtomBlob(fs, root, atomNeed, staged); err != nil {
			if refusalIs(err, "usage") {
				printLegacyBlobUnsupported(c, "blob_read")
				c.blobUnsupported = true
				return nil
			}
			return err
		}
	}
	if err := validateAtomTablesMaterializableWithSource(tables, atomBodySourceWithOverlay(fs, root, staged)); err != nil {
		return err
	}
	keys := make([]string, 0, len(staged))
	for key := range staged {
		keys = append(keys, key)
	}
	sort.Strings(keys)
	for _, key := range keys {
		if err := storeBlob(fs, root, key, staged[key]); err != nil {
			return err
		}
	}
	needs, err := fileBlobNeeds(finalAtoms)
	if err != nil {
		return err
	}
	for _, fileNeed := range needs {
		if err := c.fetchOptionalFileBlob(fs, root, fileNeed); err != nil {
			if refusalIs(err, "usage") {
				printLegacyBlobUnsupported(c, "blob_read")
				c.blobUnsupported = true
				return nil
			}
			if refusalIs(err, "store_too_large") {
				continue
			}
			return err
		}
	}
	return nil
}
