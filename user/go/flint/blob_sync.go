package main

import (
	"encoding/hex"
	"encoding/json"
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
				rel:  rel,
				name: a.Name,
				keys: []string{keyV2, a.Hash},
			})
		}
		out = append(out, need)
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
				keys: []string{keyV2, a.Hash},
			})
		}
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
	if c.blobBodies != nil {
		if body, ok := c.blobBodies[key]; ok {
			return append([]byte(nil), body...), nil
		}
	}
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
	present, err := c.remoteBlobPresent(key)
	if err != nil {
		if refusalIs(err, "usage") {
			c.blobUnsupported = true
			return true, false, nil
		}
		return false, false, err
	}
	if present {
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

// uploadAtomNeeds publishes required Atom bodies. A body is acceptable only
// when a transportable local copy exists or the remote already carries one of
// its keys; required replication never depends on the optional file lane.
func (c *syncClient) uploadAtomNeeds(fs FS, root string, atomNeeds []blobAtomNeed) error {
	for _, atomNeed := range atomNeeds {
		uploaded := false
		oversized := false
		// Prefer a correct name-aware body anywhere over a legacy hash-only
		// fallback everywhere; the fallback cannot prove which declaration name
		// its raw bytes carry.
		for pass := 0; pass < 2 && !uploaded; pass++ {
			keys := atomNeed.keys[:1]
			if pass == 1 {
				keys = atomNeed.keys[1:]
			}
			for _, key := range keys {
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
			if uploaded {
				break
			}
			for _, key := range keys {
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
				return refuse("blob_too_large", atomNeed.name)
			}
			return refuse("blob_missing", atomNeed.name)
		}
	}
	return nil
}

// uploadOptionalFileBlobs replicates exact file representations after all
// required Atom bodies are accounted for. File blobs are deliberately
// best-effort: lane exhaustion or an absent/oversized optional body must not
// block synthesis from the mandatory Atom lane.
func (c *syncClient) uploadOptionalFileBlobs(fs FS, root string, atoms []StoredAtom) error {
	needs, err := blobNeedsForAtoms(atoms)
	if err != nil {
		return err
	}
	for _, fileNeed := range needs {
		done := false
		for _, key := range fileNeed.fileKeys {
			if c.blobKnownRemote(key) {
				done = true
				break
			}
			ok, _, err := c.uploadOneLocalBlob(fs, root, key)
			if err != nil {
				if refusalIs(err, "store_too_large") {
					continue
				}
				return err
			}
			if ok {
				done = true
				break
			}
			present, err := c.remoteBlobPresent(key)
			if err != nil {
				return err
			}
			if present {
				done = true
				break
			}
		}
		_ = done // absence is legal for an optional representation
	}
	return nil
}

// remoteAtomBodies reads the first available key for every required Atom in
// v2-before-v1 order. blob_write is first-write-wins, so neither a write
// acknowledgement nor key existence can prove which bytes the remote carries;
// these reads are the pre-append evidence and are cached inside syncClient.
func (c *syncClient) remoteAtomBodies(atomNeeds []blobAtomNeed) (map[string][]byte, error) {
	bodies := map[string][]byte{}
	for _, atomNeed := range atomNeeds {
		found := false
		oversized := false
		for pass := 0; pass < 2 && !found; pass++ {
			keys := atomNeed.keys[:1]
			if pass == 1 {
				keys = atomNeed.keys[1:]
			}
			for _, key := range keys {
				body, err := c.blobRead(key)
				if err == nil {
					bodies[key] = body
					found = true
					break
				}
				if refusalIs(err, "blob_missing") {
					continue
				}
				if refusalIs(err, "blob_too_large") {
					oversized = true
					continue
				}
				return nil, err
			}
		}
		if !found {
			if oversized {
				return nil, refuse("blob_too_large", atomNeed.name)
			}
			return nil, refuse("blob_missing", atomNeed.name)
		}
	}
	return bodies, nil
}

// validateRemoteAtomTablesMaterializable proves the exact remote content lane
// can synthesize every head before the first append publishes that history.
func (c *syncClient) validateRemoteAtomTablesMaterializable(atomNeeds []blobAtomNeed, tables ...[]StoredAtom) error {
	if c.blobUnsupported {
		return nil
	}
	bodies, err := c.remoteAtomBodies(atomNeeds)
	if err != nil {
		return err
	}
	return validateAtomTablesMaterializableWithSource(tables, atomBodySourceFromMap(bodies))
}

// uploadBlobsForAtomSets publishes content for finalAtoms plus the union of
// every crash-publishable head in coverageTables. Required Atom bodies go
// first; exact file bodies for the final head are best-effort replicas. The
// mandatory lane is read back and materialized before signed history may
// append because first-write-wins can make an acknowledgement mean "some
// older body", not "the body just sent".
func (c *syncClient) uploadBlobsForAtomSets(fs FS, root string, finalAtoms []StoredAtom, coverageTables ...[]StoredAtom) error {
	tables := append([][]StoredAtom{finalAtoms}, coverageTables...)
	atomNeeds, err := blobAtomNeedsForTables(tables...)
	if err != nil {
		return err
	}
	if err := c.uploadAtomNeeds(fs, root, atomNeeds); err != nil {
		return err
	}
	if err := c.validateRemoteAtomTablesMaterializable(atomNeeds, tables...); err != nil {
		return err
	}
	return c.uploadOptionalFileBlobs(fs, root, finalAtoms)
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

func (c *syncClient) fetchOneAtomBlob(fs FS, root, rel string, atomNeed blobAtomNeed, staged map[string][]byte) error {
	oversized := false
	for pass := 0; pass < 2; pass++ {
		keys := atomNeed.keys[:1]
		if pass == 1 {
			keys = atomNeed.keys[1:]
		}
		for _, key := range keys {
			_, ok, err := localBlobBody(fs, root, key)
			if err != nil {
				return err
			}
			if ok {
				return nil
			}
		}
		for _, key := range keys {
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
			staged[key] = append([]byte(nil), body...)
			return nil
		}
	}
	if oversized {
		return refuse("blob_too_large", rel+" "+atomNeed.name)
	}
	return refuse("blob_missing", rel+" "+atomNeed.name)
}

// atomBodySourceWithOverlay reads staged bytes before the committed local
// lane, preserving the v2-before-v1 lookup order for each Atom. It is the
// fetch-side pre-commit view: validation can prove remote bytes before they
// become first-write-wins local state.
func atomBodySourceWithOverlay(fs FS, root string, overlay map[string][]byte) func(StoredAtom) ([]byte, error) {
	return func(a StoredAtom) ([]byte, error) {
		key, err := atomBodyKey(a)
		if err != nil {
			return nil, err
		}
		if body, ok := overlay[key]; ok {
			return body, nil
		}
		if body, ok := overlay[a.Hash]; ok {
			return body, nil
		}
		return readAtomBody(fs, root, a)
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
// pre-publication refusal instead of a later checkout failure. File versions
// repeat across heads, so the file-identity key dedupes the parse work.
func validateAtomTablesMaterializableWithSource(tables [][]StoredAtom, source func(StoredAtom) ([]byte, error)) error {
	validated := map[string]bool{}
	for _, atoms := range tables {
		byFile, files := groupAtomsByFile(atoms)
		for _, rel := range files {
			group := byFile[rel]
			key, err := fileBlobKey(rel, group)
			if err != nil {
				return err
			}
			if validated[key] {
				continue
			}
			if _, err := emitCanonicalFileWithBodySource(rel, group, source); err != nil {
				return err
			}
			validated[key] = true
		}
	}
	return nil
}

// fetchBlobsForAtomSets completes the local content lane before replicated
// history is published locally. coverageTables are every prefix head a torn
// append or crash recovery could make visible; finalAtoms supplies the
// optional exact file representations.
func (c *syncClient) fetchBlobsForAtomSets(fs FS, root string, finalAtoms []StoredAtom, coverageTables ...[]StoredAtom) error {
	tables := append([][]StoredAtom{finalAtoms}, coverageTables...)
	atomNeeds, err := blobAtomNeedsForTables(tables...)
	if err != nil {
		return err
	}
	staged := map[string][]byte{}
	for _, atomNeed := range atomNeeds {
		if err := c.fetchOneAtomBlob(fs, root, atomNeed.rel, atomNeed, staged); err != nil {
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
	needs, err := blobNeedsForAtoms(finalAtoms)
	if err != nil {
		return err
	}
	for _, fileNeed := range needs {
		if err := c.fetchOptionalFileBlob(fs, root, fileNeed); err != nil {
			if refusalIs(err, "store_too_large") {
				continue
			}
			return err
		}
	}
	return nil
}
