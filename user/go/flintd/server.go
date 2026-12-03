package main

import (
	"bytes"
	"encoding/hex"
	"encoding/json"

	"virelai/flintstore"
	"virelai/vi"
)

// storeFS is the daemon's store backend: the guest /host channel in the
// guest, MemFS in host tests.
var storeFS flintstore.FS = flintstore.GuestFS{}

// randomFn fills the 16-byte hello nonce. Tests substitute a fixed challenge;
// the guest uses vi.Random.
var randomFn = func(b []byte) error {
	_, err := vi.Random(b)
	return err
}

// connStream is the byte stream a session answers on: a *vi.Conn in the
// guest, a scripted buffer in tests.
type connStream interface {
	Recv(p []byte) (int, error)
	Send(p []byte) (int, error)
}

// sessionConfig carries the per-daemon write gates. root is the store root;
// authKey enables the HMAC challenge and allowAuthors enables the independent
// --allow-author admission check. nil means "not configured".
type sessionConfig struct {
	root         string
	authKey      *[32]byte
	allowAuthors map[string]bool
}

// session is one connection's protocol state. A hello under an auth-configured
// daemon issues a fresh nonce and resets the authenticated bit, exactly like
// the host oracle.
type session struct {
	cfg       sessionConfig
	log       func(string)
	nonce     [16]byte
	nonceHex  string
	helloDone bool
	authed    bool
}

// serveSession runs one unauthenticated connection. Tests use it directly.
func serveSession(conn connStream, root string, log func(string)) {
	serveSessionConfig(conn, sessionConfig{root: root}, log)
}

// serveSessionConfig runs one connection: accumulate bytes into NDJSON lines,
// answer each complete line in order, and stop on a framing error, a peer
// close, a send failure or a verb that closes after its refusal (auth_failed).
// One request is in flight at a time; coalesced bytes stay buffered for the
// next turn, so pipelining gains no concurrency.
func serveSessionConfig(conn connStream, cfg sessionConfig, log func(string)) {
	s := &session{cfg: cfg, log: log}
	var rx []byte
	chunk := make([]byte, 1460)
	for {
		if i := bytes.IndexByte(rx, '\n'); i >= 0 {
			line := rx[:i]
			rx = rx[i+1:]
			resp, closeAfter := s.handleLine(line)
			if len(resp) > 0 {
				if _, err := conn.Send(resp); err != nil {
					return
				}
			}
			if closeAfter {
				return
			}
			continue
		}
		if len(rx) > maxLineBytes {
			// No newline and more than a maximum line buffered: the peer is
			// sending an over-bound request. Answer once with seq 0 (the
			// request's seq is unknowable) and close, like the host oracle.
			resp := refusalLine(0, "store_too_large", "line exceeds 4 MiB")
			_, _ = conn.Send(resp)
			return
		}
		n, err := conn.Recv(chunk)
		if err != nil {
			return
		}
		if n <= 0 {
			return
		}
		rx = append(rx, chunk[:n]...)
	}
}

// handleLine is the stateless test seam: one request against one fresh
// unauthenticated session.
func handleLine(raw []byte, root string, log func(string)) ([]byte, bool) {
	s := &session{cfg: sessionConfig{root: root}, log: log}
	return s.handleLine(raw)
}

// handleLine processes one request line (without '\n'). It returns the exact
// response bytes, empty when the line must simply be dropped, and whether the
// session closes after the reply.
func (s *session) handleLine(raw []byte) ([]byte, bool) {
	line := raw
	if len(line) > 0 && line[len(line)-1] == '\r' {
		line = line[:len(line)-1]
	}
	if len(line) > maxLineBytes {
		return refusalLine(0, "store_too_large", "line exceeds 4 MiB"), true
	}
	if len(line) == 0 {
		return refusalLine(0, "usage", "empty request line"), false
	}

	var obj map[string]json.RawMessage
	if err := json.Unmarshal(line, &obj); err != nil || obj == nil {
		return refusalLine(0, "usage", "malformed json request"), false
	}

	seq, ok := parseSeq(obj["seq"])
	if !ok {
		return refusalLine(0, "usage", "invalid seq"), false
	}

	op, ok := jsonString(obj["op"])
	if !ok || op == "" {
		return refusalLine(seq, "usage", "missing op"), false
	}

	if s.log != nil {
		s.log("flintd: request seq=" + itoa64(seq) + " op=" + op)
	}

	var resp []byte
	closeAfter := false
	switch op {
	case "hello":
		resp, closeAfter = s.handleHello(seq, obj)
	case "auth":
		resp, closeAfter = s.handleAuth(seq, obj)
	default:
		if s.cfg.authKey != nil && !s.authed {
			// The challenge was a successful nonce hello; protected verbs
			// wait for that challenge to be answered.
			resp = refusalLine(seq, "auth_required", "authentication required")
			break
		}
		switch op {
		case "list":
			resp = handleList(seq, s.cfg.root)
		case "heads":
			resp = handleHeads(seq, s.cfg.root)
		case "open":
			resp = handleOpen(seq, obj, s.cfg.root)
		case "read":
			resp = handleRead(seq, obj, s.cfg.root)
		case "create":
			resp = s.handleCreate(seq, obj)
		case "append":
			resp = s.handleAppend(seq, obj)
		case "blob_write":
			resp = s.handleBlobWrite(seq, obj)
		case "blob_read":
			resp = s.handleBlobRead(seq, obj)
		case "put_manifest":
			resp = s.handlePutManifest(seq, obj)
		case "get_manifest":
			resp = s.handleGetManifest(seq, obj)
		case "blob_put":
			resp = s.handleBlobPut(seq, obj)
		case "blob_get":
			resp = s.handleBlobGet(seq, obj)
		default:
			resp = refusalLine(seq, "usage", "unknown op")
		}
	}
	if s.log != nil {
		logReply(s.log, seq, resp)
	}
	if len(resp) > maxLineBytes {
		resp = refusalLine(seq, "store_too_large", "response line exceeds 4 MiB")
	}
	return resp, closeAfter
}

func (s *session) handleHello(seq uint64, obj map[string]json.RawMessage) ([]byte, bool) {
	proto, ok := jsonString(obj["proto"])
	if !ok {
		return refusalLine(seq, "proto_version", "missing proto"), false
	}
	if proto != protoVersion {
		return refusalLine(seq, "proto_version", "expected FLINT-SYNC/1"), false
	}
	s.helloDone = true
	if s.cfg.authKey == nil {
		s.authed = true
		return jsonLine(helloResponse{Seq: seq, OK: true, Proto: protoVersion, Server: serverName, SpecRev: specRev}), false
	}
	s.authed = false
	if err := randomFn(s.nonce[:]); err != nil {
		return refusalLine(seq, "auth_failed", "nonce unavailable"), true
	}
	s.nonceHex = encodeHex(s.nonce[:])
	return jsonLine(helloResponse{
		Seq: seq, OK: true, Proto: protoVersion, Server: serverName, Nonce: s.nonceHex, SpecRev: specRev,
	}), false
}

func (s *session) handleAuth(seq uint64, obj map[string]json.RawMessage) ([]byte, bool) {
	if s.cfg.authKey == nil {
		return refusalLine(seq, "usage", "auth not enabled on this server"), false
	}
	if !s.helloDone {
		return refusalLine(seq, "auth_failed", "hello required before auth"), true
	}
	nonce, ok := jsonString(obj["nonce"])
	if !ok {
		return refusalLine(seq, "auth_failed", "missing nonce"), true
	}
	if nonce != s.nonceHex {
		return refusalLine(seq, "auth_failed", "nonce mismatch"), true
	}
	hmac, ok := jsonString(obj["hmac"])
	if !ok {
		return refusalLine(seq, "auth_failed", "missing hmac"), true
	}
	want := computeAuthHMAC(s.cfg.authKey, s.nonce)
	if !hmacHexEqual(hmac, want) {
		return refusalLine(seq, "auth_failed", "hmac mismatch"), true
	}
	s.authed = true
	return jsonLine(okResponse{Seq: seq, OK: true}), false
}

func (s *session) handleCreate(seq uint64, obj map[string]json.RawMessage) []byte {
	raw, ok := obj["record"]
	if !ok {
		return refusalLine(seq, "stream_malformed", "missing record")
	}
	trimmed := bytes.TrimSpace(raw)
	if len(trimmed) == 0 || trimmed[0] != '{' {
		return refusalLine(seq, "stream_malformed", "record must be an object")
	}
	var st flintstore.Stream
	if err := json.Unmarshal(trimmed, &st); err != nil {
		return refusalLine(seq, "stream_malformed", "invalid stream record")
	}
	if err := flintstore.CreateStream(storeFS, s.cfg.root, &st); err != nil {
		return refusalForStoreError(seq, err)
	}
	return jsonLine(okResponse{Seq: seq, OK: true})
}

func (s *session) handleAppend(seq uint64, obj map[string]json.RawMessage) []byte {
	streamID, ok := jsonString(obj["stream"])
	if !ok {
		return refusalLine(seq, "usage", "missing stream")
	}
	if streamID == "" {
		return refusalLine(seq, "usage", "empty stream")
	}

	var expectedHead *string
	if raw, present := obj["expected_head"]; present {
		if string(bytes.TrimSpace(raw)) != "null" {
			var head string
			if err := json.Unmarshal(raw, &head); err != nil {
				return refusalLine(seq, "usage", "invalid expected_head")
			}
			if head != "" {
				expectedHead = &head
			}
		}
	}

	rawChanges, present := obj["changes"]
	if !present {
		return refusalLine(seq, "usage", "missing changes")
	}
	if trimmed := bytes.TrimSpace(rawChanges); len(trimmed) == 0 || trimmed[0] != '[' {
		return refusalLine(seq, "usage", "changes must be an array")
	}
	var items []json.RawMessage
	if err := json.Unmarshal(rawChanges, &items); err != nil {
		return refusalLine(seq, "usage", "changes must be an array")
	}
	lines := make([][]byte, 0, len(items))
	for _, item := range items {
		var line string
		if err := json.Unmarshal(item, &line); err != nil {
			return refusalLine(seq, "change_malformed", "change entry must be a raw JSONL string")
		}
		lines = append(lines, []byte(line))
	}

	var allowAuthor func(string) bool
	if s.cfg.allowAuthors != nil {
		allowAuthor = func(author string) bool { return s.cfg.allowAuthors[author] }
	}
	st, err := flintstore.AppendStreamBatch(storeFS, s.cfg.root, streamID, expectedHead, lines, allowAuthor)
	if err != nil {
		return refusalForStoreError(seq, err)
	}
	return jsonLine(appendResponse{Seq: seq, OK: true, Head: st.Head})
}

func validLowerHex(s string) bool {
	for i := 0; i < len(s); i++ {
		c := s[i]
		if (c < '0' || c > '9') && (c < 'a' || c > 'f') {
			return false
		}
	}
	return true
}

func validBlobKey(key string) bool {
	return len(key) == 64 && validLowerHex(key)
}

// handleBlobWrite stores one M215 body in the daemon's flat blobs lane. The
// key is an identity digest, not a body hash, so an existing key is an
// idempotent success and first write wins.
func (s *session) handleBlobWrite(seq uint64, obj map[string]json.RawMessage) []byte {
	key, ok := jsonString(obj["key"])
	if !ok {
		return refusalLine(seq, "usage", "missing key")
	}
	hexBody, ok := jsonString(obj["hex"])
	if !ok {
		return refusalLine(seq, "usage", "missing hex")
	}
	if !validBlobKey(key) || len(hexBody)%2 != 0 || !validLowerHex(hexBody) {
		return refusalLine(seq, "blob_malformed", "invalid key or hex body")
	}
	body, err := hex.DecodeString(hexBody)
	if err != nil {
		return refusalLine(seq, "blob_malformed", "invalid hex body")
	}
	if len(body) == 0 {
		return refusalLine(seq, "blob_malformed", "empty blob body")
	}
	if len(body) == 0 {
		return refusalLine(seq, "blob_malformed", "empty blob body")
	}
	if len(body) > flintstore.MaxBlobWireBytes {
		return refusalLine(seq, "blob_too_large", "blob exceeds wire bound")
	}
	if err := flintstore.StoreBlob(storeFS, s.cfg.root, key, body); err != nil {
		return refusalForStoreError(seq, err)
	}
	return jsonLine(okResponse{Seq: seq, OK: true})
}

// handleBlobRead returns one complete body as lowercase hex. Bodies larger
// than the wire cap are named rather than truncated.
func (s *session) handleBlobRead(seq uint64, obj map[string]json.RawMessage) []byte {
	key, ok := jsonString(obj["key"])
	if !ok {
		return refusalLine(seq, "usage", "missing key")
	}
	if !validBlobKey(key) {
		return refusalLine(seq, "blob_malformed", "invalid key")
	}
	body, err := flintstore.ReadBlob(storeFS, s.cfg.root, key)
	if err != nil {
		return refusalForStoreError(seq, err)
	}
	if body == nil {
		return refusalLine(seq, "blob_missing", key)
	}
	if len(body) > flintstore.MaxBlobWireBytes {
		return refusalLine(seq, "blob_too_large", "blob exceeds wire bound")
	}
	return jsonLine(blobReadResponse{Seq: seq, OK: true, Hex: hex.EncodeToString(body)})
}

// handleBlobPut stores one upstream rev-4 content-addressed blob. Unlike the
// transitional M215 lane, the id is the SHA-256 of the exact decoded bytes;
// empty files are valid content, and an id/body mismatch is blob_malformed.
func (s *session) handleBlobPut(seq uint64, obj map[string]json.RawMessage) []byte {
	id, ok := jsonString(obj["id"])
	if !ok {
		return refusalLine(seq, "usage", "missing id")
	}
	hexBody, ok := jsonString(obj["hex"])
	if !ok {
		return refusalLine(seq, "usage", "missing hex")
	}
	if len(id) != 64 || !validLowerHex(id) || len(hexBody)%2 != 0 || !validLowerHex(hexBody) {
		return refusalLine(seq, "blob_malformed", "blob id does not match content")
	}
	body, err := hex.DecodeString(hexBody)
	if err != nil {
		return refusalLine(seq, "blob_malformed", "blob id does not match content")
	}
	if len(body) > flintstore.MaxBlobBytes {
		return refusalLine(seq, "change_too_large", "blob exceeds 1,800,000 bytes")
	}
	if flintstore.BlobID(body) != id {
		return refusalLine(seq, "blob_malformed", "blob id does not match content")
	}
	if _, err := flintstore.WriteContentBlob(storeFS, s.cfg.root, body); err != nil {
		return refusalForStoreError(seq, err)
	}
	return jsonLine(okResponse{Seq: seq, OK: true})
}

// handleBlobGet returns one authenticated content-addressed blob as lowercase
// hex. ReadContentBlob re-checks the id against the bytes on every read.
func (s *session) handleBlobGet(seq uint64, obj map[string]json.RawMessage) []byte {
	id, ok := jsonString(obj["id"])
	if !ok {
		return refusalLine(seq, "usage", "missing id")
	}
	if len(id) != 64 || !validLowerHex(id) {
		return refusalLine(seq, "blob_malformed", "invalid blob id")
	}
	body, err := flintstore.ReadContentBlob(storeFS, s.cfg.root, id)
	if err != nil {
		return refusalForStoreError(seq, err)
	}
	return jsonLine(blobReadResponse{Seq: seq, OK: true, Hex: hex.EncodeToString(body)})
}

type manifestLogEntry struct {
	raw      string
	manifest flintstore.Manifest
}

// readManifestLogEntries loads the rev-4 manifest log as verbatim line
// strings plus their parsed forms. A missing log is empty; malformed lines
// and bad signatures make the whole log manifest_torn.
func readManifestLogEntries(root, streamID string) ([]manifestLogEntry, error) {
	path := flintstore.ManifestLogPath(root, streamID)
	if !storeFS.Exists(path) {
		return nil, nil
	}
	raw, err := storeFS.ReadFile(path, flintstore.MaxFileReadBytes)
	if err != nil {
		if flintstore.RefusalName(err) == "store_too_large" {
			return nil, err
		}
		return nil, flintstore.Refuse("manifest_torn", "")
	}
	lines, err := flintstore.ReadJSONLLines(raw)
	if err != nil {
		return nil, flintstore.Refuse("manifest_torn", "")
	}
	if len(lines) > flintstore.MaxManifestLines {
		return nil, flintstore.Refuse("store_too_large", "manifests")
	}
	out := make([]manifestLogEntry, 0, len(lines))
	for _, line := range lines {
		m, err := flintstore.ParseManifestLine(line)
		if err != nil {
			return nil, err
		}
		if m.Stream != streamID || !flintstore.VerifyManifestSig(&m) {
			return nil, flintstore.Refuse("manifest_torn", "")
		}
		out = append(out, manifestLogEntry{raw: string(line), manifest: m})
	}
	return out, nil
}

func manifestParseRefusal(seq uint64, err error) []byte {
	if re, ok := err.(*flintstore.RefuseError); ok && re.Code == "manifest_torn" && re.Detail == "path" {
		return refusalLine(seq, "manifest_torn", "manifest log torn or path not normalized")
	}
	return refusalLine(seq, "change_malformed", "malformed change")
}

// handlePutManifest validates and appends upstream rev-4 signed inventory
// lines. The whole batch validates before anything is written; resending a
// byte-identical line is idempotent, while the same change id under different
// bytes is an id conflict.
func (s *session) handlePutManifest(seq uint64, obj map[string]json.RawMessage) []byte {
	streamArg, ok := jsonString(obj["stream"])
	if !ok {
		return refusalLine(seq, "usage", "missing stream")
	}
	if streamArg == "" {
		return refusalLine(seq, "usage", "empty stream")
	}
	raw, present := obj["lines"]
	if !present {
		return refusalLine(seq, "usage", "missing lines")
	}
	if trimmed := bytes.TrimSpace(raw); len(trimmed) == 0 || trimmed[0] != '[' {
		return refusalLine(seq, "usage", "lines must be an array")
	}
	var items []json.RawMessage
	if err := json.Unmarshal(raw, &items); err != nil {
		return refusalLine(seq, "usage", "lines must be an array")
	}
	lines := make([]string, 0, len(items))
	for _, item := range items {
		var line string
		if err := json.Unmarshal(item, &line); err != nil {
			return refusalLine(seq, "change_malformed", "manifest line must be a raw JSONL string")
		}
		lines = append(lines, string(bytes.TrimRight([]byte(line), "\r\n")))
	}
	if len(lines) == 0 || len(lines) > 256 {
		return refusalLine(seq, "change_malformed", "malformed change")
	}

	idx, err := flintstore.LoadStoreIndexStrict(storeFS, s.cfg.root)
	if err != nil {
		return refusalForStoreError(seq, err)
	}
	st := idx.FindByNameOrID(streamArg)
	if st == nil {
		return refusalLine(seq, "stream_missing", "stream not found")
	}
	loaded, err := flintstore.LoadStreamFull(storeFS, s.cfg.root, st.ID)
	if err != nil {
		return refusalForStoreError(seq, err)
	}
	entries, err := readManifestLogEntries(s.cfg.root, st.ID)
	if err != nil {
		if re, ok := err.(*flintstore.RefuseError); ok && re.Code == "manifest_torn" {
			return refusalLine(seq, "manifest_torn", "manifest log torn or path not normalized")
		}
		return refusalForStoreError(seq, err)
	}

	type pendingManifest struct {
		raw string
		m   flintstore.Manifest
	}
	pending := []pendingManifest{}
	var appendBuf bytes.Buffer
	for _, line := range lines {
		m, err := flintstore.ParseManifestLine([]byte(line))
		if err != nil {
			return manifestParseRefusal(seq, err)
		}
		if m.Stream != st.ID {
			return refusalLine(seq, "change_malformed", "malformed change")
		}
		duplicate := false
		conflict := false
		for _, entry := range entries {
			if entry.manifest.Change == m.Change {
				duplicate = entry.raw == line
				conflict = entry.raw != line
				break
			}
		}
		if !duplicate && !conflict {
			for _, pm := range pending {
				if pm.m.Change == m.Change {
					duplicate = pm.raw == line
					conflict = pm.raw != line
					break
				}
			}
		}
		if conflict {
			return refusalLine(seq, "change_malformed", "id conflict")
		}
		if duplicate {
			continue
		}

		var bound *flintstore.Change
		for i := range loaded.Changes {
			if loaded.Changes[i].ID == m.Change {
				bound = &loaded.Changes[i]
				break
			}
		}
		if bound == nil {
			return refusalLine(seq, "change_missing", "change not found")
		}
		if bound.Author != m.Author {
			return refusalLine(seq, "change_malformed", "malformed change")
		}
		if !flintstore.VerifyManifestSig(&m) {
			return refusalLine(seq, "sig_invalid", "signature verification failed")
		}
		if s.cfg.allowAuthors != nil && !s.cfg.allowAuthors[m.Author] {
			return refusalLine(seq, "author_not_allowed", "author not in allowlist")
		}
		pending = append(pending, pendingManifest{raw: line, m: m})
		appendBuf.WriteString(line)
		appendBuf.WriteByte('\n')
	}

	if len(entries)+len(pending) > flintstore.MaxManifestLines {
		return refusalLine(seq, "store_too_large", "store bound exceeded")
	}
	logPath := flintstore.ManifestLogPath(s.cfg.root, st.ID)
	existingLen := 0
	if storeFS.Exists(logPath) {
		existing, err := storeFS.ReadFile(logPath, flintstore.MaxFileReadBytes)
		if err != nil {
			return refusalForStoreError(seq, err)
		}
		existingLen = len(existing)
	}
	if existingLen+appendBuf.Len() > flintstore.MaxFileReadBytes {
		return refusalLine(seq, "store_too_large", "store bound exceeded")
	}
	if len(pending) > 0 {
		if err := flintstore.EnsureDirAll(storeFS, s.cfg.root+"/manifests"); err != nil {
			return refusalForStoreError(seq, err)
		}
		if err := storeFS.AppendSync(logPath, appendBuf.Bytes()); err != nil {
			return refusalForStoreError(seq, err)
		}
	}
	return jsonLine(putManifestResponse{Seq: seq, OK: true, Stored: len(pending)})
}

// handleGetManifest returns verbatim rev-4 manifest lines whose bound Change
// is after the same history cursor `read` uses. A null after selects the
// whole manifest log; manifest publication never moves the stream head.
func (s *session) handleGetManifest(seq uint64, obj map[string]json.RawMessage) []byte {
	streamID, ok := jsonString(obj["stream"])
	if !ok {
		return refusalLine(seq, "usage", "missing stream")
	}
	if streamID == "" {
		return refusalLine(seq, "usage", "empty stream")
	}
	var after *string
	if raw, present := obj["after"]; present {
		if string(bytes.TrimSpace(raw)) != "null" {
			var value string
			if err := json.Unmarshal(raw, &value); err != nil {
				return refusalLine(seq, "usage", "invalid after")
			}
			if value != "" {
				after = &value
			}
		}
	}

	idx, err := flintstore.LoadStoreIndexStrict(storeFS, s.cfg.root)
	if err != nil {
		return refusalForStoreError(seq, err)
	}
	st := idx.FindByID(streamID)
	if st == nil {
		return refusalLine(seq, "stream_missing", "stream not found")
	}
	loaded, err := flintstore.LoadStreamFull(storeFS, s.cfg.root, st.ID)
	if err != nil {
		return refusalForStoreError(seq, err)
	}
	var wanted map[string]bool
	if after != nil {
		matched := false
		for i := range loaded.Changes {
			if loaded.Changes[i].ID == *after {
				wanted = map[string]bool{}
				for _, c := range loaded.Changes[i+1:] {
					wanted[c.ID] = true
				}
				matched = true
				break
			}
		}
		if !matched && loaded.Stream.ForkedFrom != nil {
			reachable, rerr := flintstore.ChangeReachableInForkChain(
				storeFS, s.cfg.root, loaded.Stream.ForkedFrom.Stream,
				*after, &loaded.Stream.ForkedFrom.Change, len(idx.Streams)+1)
			if rerr != nil {
				return refusalForStoreError(seq, rerr)
			}
			matched = reachable
		}
		if !matched {
			return refusalLine(seq, "change_missing", "after change not found in stream")
		}
	}
	entries, err := readManifestLogEntries(s.cfg.root, st.ID)
	if err != nil {
		if re, ok := err.(*flintstore.RefuseError); ok && re.Code == "manifest_torn" {
			return refusalLine(seq, "manifest_torn", "manifest log torn or path not normalized")
		}
		return refusalForStoreError(seq, err)
	}
	lines := make([]string, 0, len(entries))
	for _, entry := range entries {
		if wanted != nil && !wanted[entry.manifest.Change] {
			continue
		}
		lines = append(lines, entry.raw)
	}
	return jsonLine(getManifestResponse{Seq: seq, OK: true, Lines: lines})
}

func handleList(seq uint64, root string) []byte {
	idx, err := flintstore.LoadStoreIndexStrict(storeFS, root)
	if err != nil {
		return refusalForStoreError(seq, err)
	}
	return jsonLine(listResponse{Seq: seq, OK: true, Streams: idx.Streams})
}

func handleHeads(seq uint64, root string) []byte {
	idx, err := flintstore.LoadStoreIndexStrict(storeFS, root)
	if err != nil {
		return refusalForStoreError(seq, err)
	}
	byID := idx.SortedByID()
	heads := make(map[string]*string, len(byID))
	for _, st := range byID {
		heads[st.ID] = st.Head
	}
	return jsonLine(headsResponse{Seq: seq, OK: true, Heads: heads})
}

func handleOpen(seq uint64, obj map[string]json.RawMessage, root string) []byte {
	stream, ok := jsonString(obj["stream"])
	if !ok {
		stream, ok = jsonString(obj["name"])
	}
	if !ok {
		return refusalLine(seq, "usage", "missing stream")
	}
	if stream == "" {
		return refusalLine(seq, "usage", "empty stream")
	}
	idx, err := flintstore.LoadStoreIndexStrict(storeFS, root)
	if err != nil {
		return refusalForStoreError(seq, err)
	}
	st := idx.FindByNameOrID(stream)
	if st == nil {
		return refusalLine(seq, "stream_missing", "stream not found")
	}
	return jsonLine(openResponse{Seq: seq, OK: true, Record: st})
}

func handleRead(seq uint64, obj map[string]json.RawMessage, root string) []byte {
	stream, ok := jsonString(obj["stream"])
	if !ok {
		return refusalLine(seq, "usage", "missing stream")
	}
	if stream == "" {
		return refusalLine(seq, "usage", "empty stream")
	}

	var after *string
	if raw, present := obj["after"]; present {
		var s string
		if err := json.Unmarshal(raw, &s); err == nil {
			if s != "" {
				after = &s
			}
		} else if string(bytes.TrimSpace(raw)) != "null" {
			return refusalLine(seq, "usage", "invalid after")
		}
	}

	limit := flintstore.DefaultReadLimit
	if raw, present := obj["limit"]; present {
		if string(bytes.TrimSpace(raw)) != "null" {
			var n int64
			if err := json.Unmarshal(raw, &n); err != nil {
				return refusalLine(seq, "usage", "invalid limit")
			}
			if n <= 0 {
				return refusalLine(seq, "usage", "invalid limit")
			}
			if n > int64(flintstore.MaxReadLimit) {
				n = int64(flintstore.MaxReadLimit)
			}
			limit = int(n)
		}
	}

	idx, err := flintstore.LoadStoreIndexStrict(storeFS, root)
	if err != nil {
		return refusalForStoreError(seq, err)
	}
	found := idx.FindByID(stream)
	if found == nil {
		return refusalLine(seq, "stream_missing", "stream not found")
	}
	loaded, err := flintstore.LoadStreamFull(storeFS, root, found.ID)
	if err != nil {
		return refusalForStoreError(seq, err)
	}

	start := 0
	if after != nil {
		matched := false
		for i := range loaded.Changes {
			if loaded.Changes[i].ID == *after {
				start = i + 1
				matched = true
				break
			}
		}
		if !matched && loaded.Stream.ForkedFrom != nil {
			reachable, rerr := flintstore.ChangeReachableInForkChain(
				storeFS, root, loaded.Stream.ForkedFrom.Stream,
				*after, &loaded.Stream.ForkedFrom.Change, len(idx.Streams)+1)
			if rerr != nil {
				return refusalForStoreError(seq, rerr)
			}
			if reachable {
				start = 0
				matched = true
			}
		}
		if !matched {
			return refusalLine(seq, "change_missing", "after change not found in stream")
		}
	}

	remaining := loaded.RawLines[start:]
	count := len(remaining)
	if count > limit {
		count = limit
	}
	lines := make([]string, 0, count)
	for _, raw := range remaining[:count] {
		lines = append(lines, string(raw))
	}
	return jsonLine(readResponse{
		Seq:     seq,
		OK:      true,
		Record:  loaded.Stream,
		Head:    loaded.Stream.Head,
		Changes: lines,
		More:    len(remaining) > limit,
	})
}

// logReply prints a one-line serial receipt naming the reply shape (never the
// payload), so a gate transcript shows exactly which verb answered or refused.
func logReply(log func(string), seq uint64, resp []byte) {
	var obj struct {
		OK     bool   `json:"ok"`
		Refuse string `json:"refuse"`
	}
	_ = json.Unmarshal(resp, &obj)
	if obj.OK {
		log("flintd: reply seq=" + itoa64(seq) + " ok")
		return
	}
	log("flintd: refuse seq=" + itoa64(seq) + " name=" + obj.Refuse)
}

func refusalForStoreError(seq uint64, err error) []byte {
	name := flintstore.RefusalName(err)
	detail := "invalid request"
	switch name {
	case "stream_missing":
		detail = "stream not found"
	case "stream_exists":
		detail = "stream already exists"
	case "stale_head":
		detail = "expected_head mismatch"
	case "change_malformed":
		detail = "malformed change"
	case "change_missing":
		detail = "change not found"
	case "sig_invalid":
		detail = "signature verification failed"
	case "store_too_large":
		detail = "store bound exceeded"
	case "stream_malformed":
		detail = "malformed stream record"
	case "stream_torn":
		detail = "jsonl missing trailing newline"
	case "message_invalid":
		detail = "invalid commit message"
	case "author_not_allowed":
		detail = "author not in allowlist"
	case "manifest_torn":
		detail = "manifest log torn or path not normalized"
	case "blob_missing":
		detail = "blob not found"
	case "blob_malformed":
		detail = "blob id does not match content"
	case "change_too_large":
		detail = "blob exceeds 1,800,000 bytes"
	case "store_malformed":
		detail = "malformed store metadata"
	case "stream_too_large":
		detail = "store bound exceeded"
	case "usage":
		detail = "invalid request"
	case "":
		name = "stream_malformed"
		detail = "io error"
	}
	return refusalLine(seq, name, detail)
}

// ---------------------------------------------------------------------------
// wire encoders — field order and Go JSON escaping match the host flintd
// (docs/flint-server-spec.md §2.1) byte-for-byte for the read verbs.
// ---------------------------------------------------------------------------

type helloResponse struct {
	Seq     uint64 `json:"seq"`
	OK      bool   `json:"ok"`
	Proto   string `json:"proto"`
	Server  string `json:"server"`
	Nonce   string `json:"nonce,omitempty"`
	SpecRev int    `json:"spec_rev"`
}

type okResponse struct {
	Seq uint64 `json:"seq"`
	OK  bool   `json:"ok"`
}

type blobReadResponse struct {
	Seq uint64 `json:"seq"`
	OK  bool   `json:"ok"`
	Hex string `json:"hex"`
}

type putManifestResponse struct {
	Seq    uint64 `json:"seq"`
	OK     bool   `json:"ok"`
	Stored int    `json:"stored"`
}

type getManifestResponse struct {
	Seq   uint64   `json:"seq"`
	OK    bool     `json:"ok"`
	Lines []string `json:"lines"`
}

type appendResponse struct {
	Seq  uint64  `json:"seq"`
	OK   bool    `json:"ok"`
	Head *string `json:"head"`
}

type listResponse struct {
	Seq     uint64               `json:"seq"`
	OK      bool                 `json:"ok"`
	Streams []*flintstore.Stream `json:"streams"`
}

type headsResponse struct {
	Seq   uint64             `json:"seq"`
	OK    bool               `json:"ok"`
	Heads map[string]*string `json:"heads"`
}

type openResponse struct {
	Seq    uint64             `json:"seq"`
	OK     bool               `json:"ok"`
	Record *flintstore.Stream `json:"record"`
}

type readResponse struct {
	Seq     uint64             `json:"seq"`
	OK      bool               `json:"ok"`
	Record  *flintstore.Stream `json:"record"`
	Head    *string            `json:"head"`
	Changes []string           `json:"changes"`
	More    bool               `json:"more"`
}

type refusalResponse struct {
	Seq    uint64 `json:"seq"`
	OK     bool   `json:"ok"`
	Refuse string `json:"refuse"`
	Detail string `json:"detail"`
}

func jsonLine(v any) []byte {
	b, err := json.Marshal(v)
	if err != nil {
		return refusalLine(0, "store_too_large", "encode failure")
	}
	return append(b, '\n')
}

func refusalLine(seq uint64, code, detail string) []byte {
	return jsonLine(refusalResponse{Seq: seq, OK: false, Refuse: code, Detail: detail})
}

func jsonString(raw json.RawMessage) (string, bool) {
	if len(raw) == 0 {
		return "", false
	}
	var s string
	if err := json.Unmarshal(raw, &s); err != nil {
		return "", false
	}
	return s, true
}

// parseSeq accepts a JSON integer in [0, u32max]; anything else is usage.
func parseSeq(raw json.RawMessage) (uint64, bool) {
	if len(raw) == 0 {
		return 0, false
	}
	var n uint64
	if err := json.Unmarshal(raw, &n); err != nil {
		return 0, false
	}
	if n > 0xffffffff {
		return 0, false
	}
	return n, true
}

func itoa64(v uint64) string {
	if v == 0 {
		return "0"
	}
	var buf [20]byte
	i := len(buf)
	for v > 0 {
		i--
		buf[i] = byte('0' + v%10)
		v /= 10
	}
	return string(buf[i:])
}
