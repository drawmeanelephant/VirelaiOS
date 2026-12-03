package main

import (
	"bytes"
	"encoding/hex"
	"encoding/json"
	"sort"
	"strings"

	"virelai/flintstore"
	"virelai/vi"
)

// Upstream rev-4 content transport: signed complete manifests plus
// SHA-256-addressed file bodies. The legacy M215 atom-body lane remains in
// parallel during migration because VirelaiOS semantic merge can synthesize
// file versions that never existed as exact whole-file bytes.

const (
	upstreamUnknown = iota
	upstreamActive
	upstreamUnsupported
)

// upstreamContent records that at least one signed inventory or content blob
// actually crossed the rev-4 lane in this session. upstreamActive alone only
// means the verbs are known; an empty/missing manifest set must still expose
// legacy-lane degradation visibly.

type localManifestEntry struct {
	raw string
	m   flintstore.Manifest
}

func jsonUintField(obj map[string]json.RawMessage, name string) (uint64, bool) {
	return jsonFieldUint(obj, name)
}

// blobPut stores one exact content blob upstream (`blob_put`). The server
// authenticates id=SHA-256(body); the client also sends only ids it derived
// or validated locally.
func (c *syncClient) blobPut(id string, body []byte) error {
	if len(body) > flintstore.MaxBlobBytes {
		return refuse("change_too_large", id)
	}
	seq := c.nextSeq()
	req := `{"op":"blob_put","seq":` + vi.Itoa64(int64(seq)) + `,"id":` + q(id) + `,"hex":` + q(hex.EncodeToString(body)) + `}`
	obj, err := c.send([]byte(req))
	if err != nil {
		return err
	}
	_, err = c.checkOK(obj, seq)
	return err
}

// blobGet fetches and authenticates one exact content blob (`blob_get`).
func (c *syncClient) blobGet(id string) ([]byte, error) {
	seq := c.nextSeq()
	req := `{"op":"blob_get","seq":` + vi.Itoa64(int64(seq)) + `,"id":` + q(id) + `}`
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
	if len(body) > flintstore.MaxBlobBytes {
		return nil, refuse("change_too_large", id)
	}
	if flintstore.BlobID(body) != id {
		return nil, refuse("blob_malformed", id)
	}
	return body, nil
}

// putManifest ships raw signed inventory lines (`put_manifest`). Batches are
// bounded exactly like the upstream surface: 1-256 lines per request.
func (c *syncClient) putManifest(stream string, lines []string) (int, error) {
	if len(lines) == 0 || len(lines) > 256 {
		return 0, refuse("change_malformed", "manifest batch")
	}
	seq := c.nextSeq()
	var b strings.Builder
	b.WriteString(`{"op":"put_manifest","seq":` + vi.Itoa64(int64(seq)) + `,"stream":` + q(stream) + `,"lines":[`)
	for i, line := range lines {
		if i > 0 {
			b.WriteByte(',')
		}
		b.WriteString(q(line))
	}
	b.WriteString(`]}`)
	obj, err := c.send([]byte(b.String()))
	if err != nil {
		return 0, err
	}
	if _, err := c.checkOK(obj, seq); err != nil {
		return 0, err
	}
	stored, ok := jsonUintField(obj, "stored")
	if !ok || stored > uint64(len(lines)) {
		return 0, refuse("remote_malformed", "bad stored count")
	}
	return int(stored), nil
}

// getManifest fetches raw signed inventory lines after the same change cursor
// used by `read` (`get_manifest`).
func (c *syncClient) getManifest(stream string, after *string) ([]string, error) {
	seq := c.nextSeq()
	req := `{"op":"get_manifest","seq":` + vi.Itoa64(int64(seq)) + `,"stream":` + q(stream) + `,"after":`
	if after != nil {
		req += q(*after)
	} else {
		req += "null"
	}
	req += `}`
	obj, err := c.send([]byte(req))
	if err != nil {
		return nil, err
	}
	if _, err := c.checkOK(obj, seq); err != nil {
		return nil, err
	}
	raw, ok := obj["lines"]
	if !ok {
		return nil, refuse("remote_malformed", "missing lines")
	}
	var lines []string
	if err := json.Unmarshal(raw, &lines); err != nil {
		return nil, refuse("remote_malformed", "lines must be strings")
	}
	for _, line := range lines {
		if len(line) == 0 || strings.ContainsAny(line, "\r\n") {
			return nil, refuse("remote_malformed", "manifest line framing")
		}
	}
	return lines, nil
}

func readLocalManifestEntries(fs FS, root, streamID string) ([]localManifestEntry, error) {
	path := flintstore.ManifestLogPath(root, streamID)
	if !fs.Exists(path) {
		return nil, nil
	}
	raw, err := fs.ReadFile(path, MaxFileReadBytes)
	if err != nil {
		return nil, err
	}
	lines, err := ReadJSONLLines(raw)
	if err != nil {
		return nil, flintstore.Refuse("manifest_torn", "")
	}
	out := make([]localManifestEntry, 0, len(lines))
	for _, line := range lines {
		m, err := flintstore.ParseManifestLine(line)
		if err != nil {
			return nil, err
		}
		if m.Stream != streamID || !flintstore.VerifyManifestSig(&m) {
			return nil, refuse("manifest_torn", streamID)
		}
		out = append(out, localManifestEntry{raw: string(line), m: m})
	}
	return out, nil
}

func localManifestsForChanges(fs FS, root, streamID string, changeIDs []string) ([]localManifestEntry, error) {
	entries, err := readLocalManifestEntries(fs, root, streamID)
	if err != nil {
		return nil, err
	}
	want := make(map[string]bool, len(changeIDs))
	for _, id := range changeIDs {
		want[id] = true
	}
	ordered := make([]localManifestEntry, 0, len(changeIDs))
	byChange := map[string]localManifestEntry{}
	for _, entry := range entries {
		byChange[entry.m.Change] = entry
	}
	for _, id := range changeIDs {
		if entry, ok := byChange[id]; ok && want[id] {
			ordered = append(ordered, entry)
		}
	}
	return ordered, nil
}

// uploadUpstreamBlobs publishes every content blob named by the selected
// signed manifests before either history append or manifest publication.
// Pre-M218b revisions have no manifest and simply contribute nothing.
func (c *syncClient) uploadUpstreamBlobs(fs FS, root, streamID string, changeIDs []string) error {
	if c.upstreamState == upstreamUnsupported {
		return nil
	}
	entries, err := localManifestsForChanges(fs, root, streamID, changeIDs)
	if err != nil {
		return err
	}
	uploaded := map[string]bool{}
	for _, entry := range entries {
		for _, row := range entry.m.Files {
			if row.Blob == nil {
				continue
			}
			id := *row.Blob
			if uploaded[id] {
				continue
			}
			body, err := flintstore.ReadContentBlob(fs, root, id)
			if err != nil {
				return err
			}
			if uint64(len(body)) != row.Bytes {
				return refuse("blob_malformed", row.Path)
			}
			if err := c.blobPut(id, body); err != nil {
				if refusalIs(err, "usage") {
					c.upstreamState = upstreamUnsupported
					return nil
				}
				return err
			}
			c.upstreamState = upstreamActive
			c.upstreamContent = true
			uploaded[id] = true
		}
	}
	return nil
}

// putUpstreamManifests publishes manifest lines after their bound Changes
// exist on the remote. Blob bodies for every non-null row have already been
// uploaded by uploadUpstreamBlobs.
func (c *syncClient) putUpstreamManifests(fs FS, root, streamID string, changeIDs []string) error {
	if c.upstreamState == upstreamUnsupported {
		return nil
	}
	entries, err := localManifestsForChanges(fs, root, streamID, changeIDs)
	if err != nil {
		return err
	}
	for start := 0; start < len(entries); start += 256 {
		end := start + 256
		if end > len(entries) {
			end = len(entries)
		}
		lines := make([]string, 0, end-start)
		for _, entry := range entries[start:end] {
			lines = append(lines, entry.raw)
		}
		if _, err := c.putManifest(streamID, lines); err != nil {
			if refusalIs(err, "usage") {
				c.upstreamState = upstreamUnsupported
				return nil
			}
			return err
		}
		c.upstreamState = upstreamActive
		c.upstreamContent = true
	}
	return nil
}

func manifestEntryMap(lines []string, streamID string, changes map[string]Change) ([]localManifestEntry, error) {
	seen := map[string]string{}
	out := []localManifestEntry{}
	for _, line := range lines {
		m, err := flintstore.ParseManifestLine([]byte(line))
		if err != nil {
			return nil, err
		}
		if m.Stream != streamID {
			return nil, refuse("change_malformed", "manifest stream mismatch")
		}
		if !flintstore.VerifyManifestSig(&m) {
			return nil, refuse("sig_invalid", m.Change)
		}
		if prior, ok := seen[m.Change]; ok {
			if prior != line {
				return nil, refuse("change_malformed", "manifest id conflict")
			}
			continue
		}
		seen[m.Change] = line
		bound, ok := changes[m.Change]
		if !ok {
			// Upstream rev 3 can carry detached Changes this guest revision
			// does not replicate. Their manifests are not needed for head
			// materialization, so they are validated as wire input but not
			// committed locally.
			continue
		}
		if bound.Author != m.Author {
			return nil, refuse("change_malformed", "manifest author mismatch")
		}
		out = append(out, localManifestEntry{raw: line, m: m})
	}
	return out, nil
}

// commitFetchedManifests merges validated upstream lines into the local
// per-stream log in bound-Change order. Upstream's additive log can carry a
// publisher's out-of-order put_manifest batch; the local materialization
// contract uses stream order, so repair is a whole-log rewrite of already
// authenticated lines. Exact duplicate delivery remains idempotent, while
// the same Change bound to different bytes is a conflict refusal.
func commitFetchedManifests(fs FS, root, streamID string, fetchedEntries []localManifestEntry, fetchedRaw [][]byte) error {
	existing, err := readLocalManifestEntries(fs, root, streamID)
	if err != nil {
		return err
	}
	combined := append([]localManifestEntry(nil), existing...)
	for _, entry := range fetchedEntries {
		conflict := false
		duplicate := false
		for _, prior := range combined {
			if prior.m.Change == entry.m.Change {
				if prior.raw != entry.raw {
					conflict = true
				} else {
					duplicate = true
				}
				break
			}
		}
		if conflict {
			return refuse("change_malformed", "manifest id conflict")
		}
		if !duplicate {
			combined = append(combined, entry)
		}
	}
	if len(combined) == 0 {
		return nil
	}

	order := []string{}
	seenOrder := map[string]bool{}
	addOrder := func(id string) {
		if !seenOrder[id] {
			seenOrder[id] = true
			order = append(order, id)
		}
	}
	localRaw, err := readStreamRawLines(fs, root, streamID)
	if err != nil {
		return err
	}
	for _, raw := range localRaw {
		chg, err := ParseChange(raw)
		if err != nil {
			return err
		}
		addOrder(chg.ID)
	}
	for _, raw := range fetchedRaw {
		chg, err := ParseChange(raw)
		if err != nil {
			return err
		}
		addOrder(chg.ID)
	}
	rank := make(map[string]int, len(order))
	for i, id := range order {
		rank[id] = i
	}
	for _, entry := range combined {
		if _, ok := rank[entry.m.Change]; !ok {
			return refuse("manifest_torn", entry.m.Change)
		}
	}
	sort.SliceStable(combined, func(i, j int) bool {
		return rank[combined[i].m.Change] < rank[combined[j].m.Change]
	})

	unchanged := len(combined) == len(existing)
	if unchanged {
		for i := range combined {
			if combined[i].raw != existing[i].raw {
				unchanged = false
				break
			}
		}
	}
	if unchanged {
		return nil
	}
	var buf bytes.Buffer
	for _, entry := range combined {
		buf.WriteString(entry.raw)
		buf.WriteByte('\n')
	}
	if buf.Len() > MaxFileReadBytes {
		return refuse("store_too_large", "manifests")
	}
	if err := ensureDirAll(fs, root+"/manifests"); err != nil {
		return err
	}
	return fs.WriteFileSafe(flintstore.ManifestLogPath(root, streamID), buf.Bytes())
}

// fetchUpstreamContent validates fetched manifests and every content blob
// they name, then commits those validated objects locally before the caller
// publishes fetched history. Missing pre-content manifests are migration
// facts, not errors; the legacy M215 lane remains the dual-read fallback.
func (c *syncClient) fetchUpstreamContent(fs FS, root, streamID string, after *string, fetched [][]byte) error {
	if c.upstreamState == upstreamUnsupported {
		return nil
	}
	lines, err := c.getManifest(streamID, after)
	if err != nil {
		if refusalIs(err, "usage") {
			c.upstreamState = upstreamUnsupported
			return nil
		}
		return err
	}
	c.upstreamState = upstreamActive
	changes := map[string]Change{}
	for _, raw := range fetched {
		chg, err := ParseChange(raw)
		if err != nil {
			return err
		}
		changes[chg.ID] = chg
	}
	entries, err := manifestEntryMap(lines, streamID, changes)
	if err != nil {
		return err
	}
	for _, entry := range entries {
		for _, row := range entry.m.Files {
			if row.Blob == nil {
				continue
			}
			id := *row.Blob
			body, err := c.blobGet(id)
			if err != nil {
				if refusalIs(err, "usage") {
					c.upstreamState = upstreamUnsupported
					return nil
				}
				return err
			}
			if uint64(len(body)) != row.Bytes {
				return refuse("blob_malformed", row.Path)
			}
			if _, err := flintstore.WriteContentBlob(fs, root, body); err != nil {
				return err
			}
		}
	}
	// Every blob named by every fetched manifest has now been authenticated
	// and committed to the content-addressed lane. The signed manifest lines
	// themselves are dormant until the caller appends the bound history.
	if len(entries) != 0 {
		c.upstreamContent = true
	}
	return commitFetchedManifests(fs, root, streamID, entries, fetched)
}

func printLegacyBlobUnsupported(c *syncClient, op string) {
	if !c.upstreamContent {
		c.printBlobUnsupported(op)
		return
	}
	content := "unannounced"
	if c.specRevKnown {
		content = "none"
		if c.specRev >= 4 {
			content = "upstream-manifest"
		}
	}
	consoleFn("flint: remote spec_rev=" + c.specRevString() + " content=" + content +
		" degraded=legacy-atom-only unknown-op=" + op)
}

func idsOfRawChanges(rawLines [][]byte) ([]string, error) {
	ids := make([]string, 0, len(rawLines))
	for _, raw := range rawLines {
		c, err := ParseChange(raw)
		if err != nil {
			return nil, err
		}
		ids = append(ids, c.ID)
	}
	return ids, nil
}

func trimRawLine(line []byte) string {
	return string(bytes.TrimRight(line, "\r\n"))
}
