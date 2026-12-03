package main

import (
	"bytes"
	"crypto/hmac"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"testing"
	ved25519 "virelai/ed25519"
	"virelai/flintstore"

	"virelai/sshlib"
)

// ---------------------------------------------------------------------------
// Golden transcript replay: testdata/sync/*.ndjson is pinned verbatim from
// drawmeanelephant/flint-server @ 492ec039c81213f495d33af6eeeda8f39cd09e07
// (SPECREV 4; VirelaiOS proprietary source-available license — not GPL-family). Lines
// starting `> ` are requests a conforming client emits; `< ` are responses.
// The tests below drive the real client ops and compare every emitted
// request line byte-for-byte.
// ---------------------------------------------------------------------------

type wireStep struct {
	op   string // parsed from the want line, for diagnostics
	want string // exact request line the client must emit ("" = shape-only)
	give string // response line the transport feeds back
}

func loadTranscript(t *testing.T, name string) []wireStep {
	t.Helper()
	raw, err := os.ReadFile(filepath.Join("testdata", "sync", name))
	if err != nil {
		t.Fatalf("read transcript %s: %v", name, err)
	}
	var steps []wireStep
	var pending *wireStep
	for _, line := range strings.Split(string(raw), "\n") {
		switch {
		case strings.HasPrefix(line, "> "):
			steps = append(steps, wireStep{want: strings.TrimPrefix(line, "> ")})
			pending = &steps[len(steps)-1]
			var req map[string]json.RawMessage
			if json.Unmarshal([]byte(pending.want), &req) == nil {
				var op string
				if json.Unmarshal(req["op"], &op) == nil {
					pending.op = op
				}
			}
		case strings.HasPrefix(line, "< "):
			if pending == nil || pending.give != "" {
				t.Fatalf("transcript %s: response without request: %q", name, line)
			}
			pending.give = strings.TrimPrefix(line, "< ")
		}
	}
	return steps
}

// scriptConn replays a transcript: each Send must carry the want line
// byte-for-byte (marked shape-only steps compare structure instead) and the
// next Recv feeds the give line back in small chunks.
type scriptConn struct {
	t     *testing.T
	steps []wireStep
	out   []byte
}

func (c *scriptConn) Send(p []byte) (int, error) {
	if len(c.steps) == 0 {
		c.t.Fatalf("client sent unexpected request: %q", p)
	}
	step := c.steps[0]
	c.steps = c.steps[1:]
	got := strings.TrimRight(string(p), "\n")
	if step.want != "" && got != step.want {
		c.t.Fatalf("request %s bytes mismatch:\n got: %s\nwant: %s", step.op, got, step.want)
	}
	c.out = []byte(step.give + "\n")
	return len(p), nil
}

func (c *scriptConn) Recv(p []byte) (int, error) {
	if len(c.out) == 0 {
		return 0, errors.New("script: response drained")
	}
	const chunk = 37 // deliberately awkward: forces partial-line accumulation
	if len(p) > chunk {
		p = p[:chunk]
	}
	n := copy(p, c.out)
	c.out = c.out[n:]
	return n, nil
}

func (c *scriptConn) Close() error { return nil }

// transcriptField extracts one JSON field from a transcript request line.
func transcriptField(t *testing.T, want, name string) json.RawMessage {
	t.Helper()
	var req map[string]json.RawMessage
	if err := json.Unmarshal([]byte(want), &req); err != nil {
		t.Fatalf("transcript request not JSON: %v", err)
	}
	v, ok := req[name]
	if !ok {
		t.Fatalf("transcript request missing field %q: %s", name, want)
	}
	return v
}

func transcriptStr(t *testing.T, want, name string) string {
	t.Helper()
	var s string
	if err := json.Unmarshal(transcriptField(t, want, name), &s); err != nil {
		t.Fatalf("field %s: %v", name, err)
	}
	return s
}

func TestGoldenHelloList(t *testing.T) {
	steps := loadTranscript(t, "hello_list.ndjson")
	c := &syncClient{conn: &scriptConn{t: t, steps: steps}}
	if err := c.handshake(nil); err != nil {
		t.Fatalf("handshake: %v", err)
	}
	streams, err := c.list()
	if err != nil {
		t.Fatalf("list: %v", err)
	}
	if !c.specRevKnown || c.specRev != 4 {
		t.Fatalf("hello spec_rev known=%v value=%d, want upstream 4", c.specRevKnown, c.specRev)
	}
	if len(streams) != 0 {
		t.Fatalf("expected empty stream list, got %v", streams)
	}
	heads, err := c.heads()
	if err != nil {
		t.Fatalf("heads: %v", err)
	}
	if len(heads) != 0 {
		t.Fatalf("expected empty heads map, got %v", heads)
	}
	if len(c.conn.(*scriptConn).steps) != 0 {
		t.Fatalf("%d transcript steps unconsumed", len(c.conn.(*scriptConn).steps))
	}
}

func TestGoldenPushPull(t *testing.T) {
	steps := loadTranscript(t, "push_pull.ndjson")
	c := &syncClient{conn: &scriptConn{t: t, steps: steps}}
	if err := c.handshake(nil); err != nil {
		t.Fatalf("handshake: %v", err)
	}

	// create: args come from the golden request itself so byte-fidelity is
	// self-extracting.
	var rec Stream
	createWant := steps[1].want
	if err := json.Unmarshal(transcriptField(t, createWant, "record"), &rec); err != nil {
		t.Fatalf("record: %v", err)
	}
	if err := c.create(&rec); err != nil {
		t.Fatalf("create: %v", err)
	}

	appendWant := steps[2].want
	var changes [][]byte
	var rawChanges []string
	if err := json.Unmarshal(transcriptField(t, appendWant, "changes"), &rawChanges); err != nil {
		t.Fatalf("changes: %v", err)
	}
	for _, s := range rawChanges {
		changes = append(changes, []byte(s))
	}
	head, err := c.append(transcriptStr(t, appendWant, "stream"), nil, changes)
	if err != nil {
		t.Fatalf("append: %v", err)
	}
	if head != "0199de2d-dc00-7000-8000-000000000101" {
		t.Fatalf("append head=%q", head)
	}

	st, err := c.open("main")
	if err != nil {
		t.Fatalf("open: %v", err)
	}
	if st.ID != rec.ID || st.Head == nil || *st.Head != head {
		t.Fatalf("open record=%+v", st)
	}

	heads, err := c.heads()
	if err != nil {
		t.Fatalf("heads: %v", err)
	}
	if heads[rec.ID] == nil || *heads[rec.ID] != head {
		t.Fatalf("heads=%v", heads)
	}

	readWant := steps[5].want
	after := transcriptStr(t, readWant, "after")
	page, err := c.read(transcriptStr(t, readWant, "stream"), &after, 256)
	if err != nil {
		t.Fatalf("read: %v", err)
	}
	if page.more || len(page.changes) != 1 {
		t.Fatalf("read page: %+v", page)
	}
	if !bytes.Equal(page.changes[0], changes[1]) {
		t.Fatalf("read change bytes mismatch:\n got: %s\nwant: %s", page.changes[0], changes[1])
	}

	// The final golden leg: stale expected_head + empty batch → stale_head.
	var expHead string
	if err := json.Unmarshal(transcriptField(t, steps[6].want, "expected_head"), &expHead); err != nil {
		t.Fatalf("expected_head: %v", err)
	}
	if _, err := c.append(transcriptStr(t, steps[6].want, "stream"), &expHead, nil); err == nil {
		t.Fatal("expected refusal")
	} else if re, ok := err.(*RefuseError); !ok || re.Code != "stale_head" {
		t.Fatalf("expected stale_head, got %v", err)
	}
	if len(c.conn.(*scriptConn).steps) != 0 {
		t.Fatalf("%d transcript steps unconsumed", len(c.conn.(*scriptConn).steps))
	}
}

func TestGoldenUpstreamContentOps(t *testing.T) {
	steps := loadTranscript(t, "upstream_ops.ndjson")
	c := &syncClient{conn: &scriptConn{t: t, steps: steps}}
	if err := c.handshake(nil); err != nil {
		t.Fatalf("handshake: %v", err)
	}
	if !c.specRevKnown || c.specRev != 4 {
		t.Fatalf("hello spec_rev known=%v value=%d, want upstream 4", c.specRevKnown, c.specRev)
	}

	var rec Stream
	if err := json.Unmarshal(transcriptField(t, steps[1].want, "record"), &rec); err != nil {
		t.Fatalf("record: %v", err)
	}
	if err := c.create(&rec); err != nil {
		t.Fatalf("create: %v", err)
	}
	var rawChanges []string
	if err := json.Unmarshal(transcriptField(t, steps[2].want, "changes"), &rawChanges); err != nil {
		t.Fatalf("changes: %v", err)
	}
	changes := make([][]byte, 0, len(rawChanges))
	for _, line := range rawChanges {
		changes = append(changes, []byte(line))
	}
	head, err := c.append(transcriptStr(t, steps[2].want, "stream"), nil, changes)
	if err != nil {
		t.Fatalf("append: %v", err)
	}
	if head != "0199de2d-dc00-7000-8000-000000000101" {
		t.Fatalf("append head=%q", head)
	}

	blobHex := transcriptStr(t, steps[3].want, "hex")
	blobBody, err := hex.DecodeString(blobHex)
	if err != nil {
		t.Fatal(err)
	}
	blobID := transcriptStr(t, steps[3].want, "id")
	for _, step := range []int{3, 4} {
		if err := c.blobPut(blobID, blobBody); err != nil {
			t.Fatalf("blob_put step %d: %v", step+1, err)
		}
	}
	zigBody, err := hex.DecodeString(transcriptStr(t, steps[5].want, "hex"))
	if err != nil {
		t.Fatal(err)
	}
	if err := c.blobPut(transcriptStr(t, steps[5].want, "id"), zigBody); err != nil {
		t.Fatalf("blob_put zig: %v", err)
	}
	if err := c.blobPut(transcriptStr(t, steps[6].want, "id"), blobBody); err == nil {
		t.Fatal("mismatched blob_put unexpectedly succeeded")
	} else if re, ok := err.(*RefuseError); !ok || re.Code != "blob_malformed" {
		t.Fatalf("mismatched blob_put: %v", err)
	}
	// A client never emits invalid hex through blobPut (it hex-encodes bytes);
	// replay this oracle-shaped request through the transport to pin the
	// server refusal envelope without pretending the typed helper can produce it.
	_ = c.nextSeq()
	if _, err := c.send([]byte(steps[7].want + "\n")); err != nil {
		t.Fatalf("invalid-hex blob_put transport: %v", err)
	}
	if _, err := c.blobGet(transcriptStr(t, steps[8].want, "id")); err == nil {
		t.Fatal("missing blob_get unexpectedly succeeded")
	} else if re, ok := err.(*RefuseError); !ok || re.Code != "blob_missing" {
		t.Fatalf("missing blob_get: %v", err)
	}

	putLines := func(step int) []string {
		t.Helper()
		var lines []string
		if err := json.Unmarshal(transcriptField(t, steps[step].want, "lines"), &lines); err != nil {
			t.Fatalf("lines step %d: %v", step+1, err)
		}
		return lines
	}
	stored, err := c.putManifest(transcriptStr(t, steps[9].want, "stream"), putLines(9))
	if err != nil || stored != 2 {
		t.Fatalf("put_manifest stored=%d err=%v, want 2", stored, err)
	}
	stored, err = c.putManifest(transcriptStr(t, steps[10].want, "stream"), putLines(10))
	if err != nil || stored != 0 {
		t.Fatalf("idempotent put_manifest stored=%d err=%v, want 0", stored, err)
	}
	for _, tc := range []struct {
		step       int
		wantRefuse string
	}{
		{11, "change_malformed"},
		{12, "manifest_torn"},
		{13, "change_malformed"},
		{14, "change_missing"},
	} {
		if _, err := c.putManifest(transcriptStr(t, steps[tc.step].want, "stream"), putLines(tc.step)); err == nil {
			t.Fatalf("put_manifest step %d unexpectedly succeeded", tc.step+1)
		} else if re, ok := err.(*RefuseError); !ok || re.Code != tc.wantRefuse {
			t.Fatalf("put_manifest step %d: want %s, got %v", tc.step+1, tc.wantRefuse, err)
		}
	}

	all, err := c.getManifest(transcriptStr(t, steps[15].want, "stream"), nil)
	if err != nil || len(all) != 2 {
		t.Fatalf("get_manifest null lines=%d err=%v, want 2", len(all), err)
	}
	if all[0] != putLines(9)[0] || all[1] != putLines(9)[1] {
		t.Fatal("get_manifest null did not return raw signed lines verbatim")
	}
	after100 := "0199de2d-dc00-7000-8000-000000000100"
	suffix, err := c.getManifest(transcriptStr(t, steps[16].want, "stream"), &after100)
	if err != nil || len(suffix) != 1 || suffix[0] != putLines(9)[1] {
		t.Fatalf("get_manifest after first lines=%v err=%v", suffix, err)
	}
	after101 := "0199de2d-dc00-7000-8000-000000000101"
	empty, err := c.getManifest(transcriptStr(t, steps[17].want, "stream"), &after101)
	if err != nil || len(empty) != 0 {
		t.Fatalf("get_manifest at head lines=%v err=%v", empty, err)
	}
	after999 := "0199de2d-dc00-7000-8000-000000000999"
	if _, err := c.getManifest(transcriptStr(t, steps[18].want, "stream"), &after999); err == nil {
		t.Fatal("get_manifest unknown cursor unexpectedly succeeded")
	} else if re, ok := err.(*RefuseError); !ok || re.Code != "change_missing" {
		t.Fatalf("get_manifest unknown cursor: %v", err)
	}
	c.inListHint = true
	_, missingStreamErr := c.getManifest(transcriptStr(t, steps[19].want, "stream"), nil)
	c.inListHint = false
	if missingStreamErr == nil {
		t.Fatal("get_manifest missing stream unexpectedly succeeded")
	} else if re, ok := missingStreamErr.(*RefuseError); !ok || re.Code != "stream_missing" {
		t.Fatalf("get_manifest missing stream: %v", missingStreamErr)
	}
	gotBody, err := c.blobGet(blobID)
	if err != nil {
		t.Fatalf("blob_get: %v", err)
	}
	if !bytes.Equal(gotBody, blobBody) {
		t.Fatalf("blob_get bytes differ: got %x want %x", gotBody, blobBody)
	}
	heads, err := c.heads()
	if err != nil {
		t.Fatalf("heads: %v", err)
	}
	if heads[rec.ID] == nil || *heads[rec.ID] != head {
		t.Fatalf("manifest/blob publication moved heads=%v", heads)
	}
	if len(c.conn.(*scriptConn).steps) != 0 {
		t.Fatalf("%d transcript steps unconsumed", len(c.conn.(*scriptConn).steps))
	}
}

func TestGoldenAuthRefuse(t *testing.T) {
	steps := loadTranscript(t, "auth_refuse.ndjson")
	// The auth request's hmac is key-dependent; the pinned zeros key is
	// unknown, so that step compares shape, not bytes.
	for i := range steps {
		if steps[i].op == "auth" {
			steps[i].want = ""
		}
	}
	conn := &scriptConn{t: t, steps: steps}
	c := &syncClient{conn: conn}

	// hello returns ok + nonce; with no configured key the client must
	// refuse auth_required (it never answers a challenge it cannot compute).
	err := c.handshake(nil)
	if err == nil {
		t.Fatal("handshake without key: expected refusal")
	}
	if re, ok := err.(*RefuseError); !ok || re.Code != "auth_required" {
		t.Fatalf("handshake: expected auth_required, got %v", err)
	}
	if !c.specRevKnown || c.specRev != 4 {
		t.Fatalf("auth-challenge hello spec_rev known=%v value=%d, want upstream 4", c.specRevKnown, c.specRev)
	}

	if _, err := c.list(); err == nil {
		t.Fatal("list before auth: expected refusal")
	} else if re, ok := err.(*RefuseError); !ok || re.Code != "auth_required" {
		t.Fatalf("list: expected auth_required, got %v", err)
	}

	var k [32]byte // any wrong key: the fixture refuses auth_failed regardless
	if err := c.sendAuth(&k, "000102030405060708090a0b0c0d0e0f"); err == nil {
		t.Fatal("sendAuth: expected refusal")
	} else if re, ok := err.(*RefuseError); !ok || re.Code != "auth_failed" {
		t.Fatalf("sendAuth: expected auth_failed, got %v", err)
	}
	if len(conn.steps) != 0 {
		t.Fatalf("%d transcript steps unconsumed", len(conn.steps))
	}
}

// TestComputeAuthHMAC checks the challenge answer against the host stdlib's
// independent HMAC-SHA256 (test-only import; the guest build bans crypto/*).
func TestComputeAuthHMAC(t *testing.T) {
	var key [32]byte
	for i := range key {
		key[i] = byte(i * 3)
	}
	nonceHex := "000102030405060708090a0b0c0d0e0f"
	got, err := computeAuthHMAC(&key, nonceHex)
	if err != nil {
		t.Fatalf("computeAuthHMAC: %v", err)
	}
	nonce, _ := hex.DecodeString(nonceHex)
	msg := append([]byte("FLINT-SYNC-AUTH/1\x00"), nonce...)
	mac := hmac.New(sha256.New, key[:])
	mac.Write(msg)
	want := hex.EncodeToString(mac.Sum(nil))
	if got != want {
		t.Fatalf("hmac mismatch:\n got: %s\nwant: %s", got, want)
	}
	if _, err := computeAuthHMAC(&key, "not-hex"); err == nil {
		t.Fatal("expected refusal on bad nonce")
	} else if re, ok := err.(*RefuseError); !ok || re.Code != "auth_failed" {
		t.Fatalf("expected auth_failed, got %v", err)
	}
}

func TestHandshakeLegacyAuthRequiredHelloCarriesSpecRev(t *testing.T) {
	var key [32]byte
	steps := []wireStep{
		{
			op:   "hello",
			want: `{"op":"hello","seq":1,"proto":"FLINT-SYNC/1"}`,
			give: `{"seq":1,"ok":false,"refuse":"auth_required","detail":"000102030405060708090a0b0c0d0e0f"}`,
		},
		{op: "auth", want: "", give: `{"seq":2,"ok":true}`},
		{
			op:   "hello",
			want: `{"op":"hello","seq":3,"proto":"FLINT-SYNC/1"}`,
			give: `{"seq":3,"ok":true,"proto":"FLINT-SYNC/1","server":"flintd","spec_rev":4}`,
		},
	}
	conn := &scriptConn{t: t, steps: steps}
	c := &syncClient{conn: conn}
	if err := c.handshake(&key); err != nil {
		t.Fatalf("legacy auth handshake: %v", err)
	}
	if !c.specRevKnown || c.specRev != 4 {
		t.Fatalf("post-auth hello spec_rev known=%v value=%d, want 4", c.specRevKnown, c.specRev)
	}
	if len(conn.steps) != 0 {
		t.Fatalf("%d transcript steps unconsumed", len(conn.steps))
	}
}

func TestParseRemoteURL(t *testing.T) {
	cases := []struct {
		in, host string
		port     uint16
		ok       bool
	}{
		{"tcp://10.0.0.2:4748", "10.0.0.2", 4748, true},
		{"10.0.0.2:4748", "10.0.0.2", 4748, true},
		{"tcp://host.name:1", "host.name", 1, true},
		{"tcp://:4748", "", 0, false},
		{"tcp://10.0.0.2", "", 0, false},
		{"tcp://10.0.0.2:0", "", 0, false},
		{"tcp://10.0.0.2:70000", "", 0, false},
		{"http://10.0.0.2:4748", "", 0, false},
		{"tcp://a/b:4748", "", 0, false},
		{"", "", 0, false},
	}
	for _, tc := range cases {
		host, port, err := parseRemoteURL(tc.in)
		if !tc.ok {
			if err == nil {
				t.Fatalf("parseRemoteURL(%q) = %s:%d, want refusal", tc.in, host, port)
			}
			if re, ok := err.(*RefuseError); !ok || re.Code != "remote_malformed" {
				t.Fatalf("parseRemoteURL(%q): expected remote_malformed, got %v", tc.in, err)
			}
			continue
		}
		if err != nil || host != tc.host || port != tc.port {
			t.Fatalf("parseRemoteURL(%q) = %s:%d %v", tc.in, host, port, err)
		}
	}
	if u, err := normalizeRemote("10.0.0.2:4748"); err != nil || u != "tcp://10.0.0.2:4748" {
		t.Fatalf("normalizeRemote: %q %v", u, err)
	}
}

// ---------------------------------------------------------------------------
// In-process fake flintd: speaks FLINT-SYNC/1 server-side per
// docs/flint-server-spec.md §2 so the verbs run end to end — verbatim raw
// bytes, refusal names, head bookkeeping.
// ---------------------------------------------------------------------------

type fakeStream struct {
	rec   *Stream
	lines [][]byte
}

type fakeServer struct {
	streams         map[string]*fakeStream
	blobs           map[string][]byte
	contentBlobs    map[string][]byte
	manifests       map[string][]string
	enableUpstream  bool
	blobReads       map[string]int
	beforeBlobWrite func(string)
	disableBlobs    bool
	authKey         *[32]byte
	authed          bool
	nonce           string
	nonceSeq        uint64
	appendBatches   []int
	// specRev is emitted verbatim in hello when non-nil, including malformed
	// values so tests can prove non-integer revisions degrade to unannounced.
	specRev any
}

func newFakeServer() *fakeServer {
	return &fakeServer{
		streams:      map[string]*fakeStream{},
		blobs:        map[string][]byte{},
		contentBlobs: map[string][]byte{},
		manifests:    map[string][]string{},
		blobReads:    map[string]int{},
		nonce:        "000102030405060708090a0b0c0d0e0f",
	}
}

func (s *fakeServer) addStream(st *Stream, lines [][]byte) {
	s.streams[st.ID] = &fakeStream{rec: st, lines: lines}
}

func (s *fakeServer) streamByNameOrID(arg string) *fakeStream {
	if fs, ok := s.streams[arg]; ok {
		return fs
	}
	for _, fs := range s.streams {
		if fs.rec.Name == arg {
			return fs
		}
	}
	return nil
}

func (s *fakeServer) handle(reqLine []byte) []byte {
	var req map[string]json.RawMessage
	resp := func(seq uint64, m map[string]any) []byte {
		m["seq"] = seq
		b, _ := json.Marshal(m)
		return b
	}
	refuseResp := func(seq uint64, name, detail string) []byte {
		b, _ := json.Marshal(map[string]any{"seq": seq, "ok": false, "refuse": name, "detail": detail})
		return b
	}
	if err := json.Unmarshal(reqLine, &req); err != nil {
		return refuseResp(0, "usage", "")
	}
	seq := uint64(0)
	if raw, ok := req["seq"]; ok {
		_ = json.Unmarshal(raw, &seq)
	}
	op, _ := jsonFieldStr(req, "op")
	if s.authKey != nil && !s.authed && op != "hello" && op != "auth" {
		return refuseResp(seq, "auth_required", "authentication required")
	}
	switch op {
	case "hello":
		proto, _ := jsonFieldStr(req, "proto")
		if proto != protoVersion {
			return refuseResp(seq, "proto_version", "")
		}
		m := map[string]any{"ok": true, "proto": protoVersion, "server": "flintd"}
		if s.specRev != nil {
			m["spec_rev"] = s.specRev
		}
		if s.authKey != nil {
			// Like real flintd: every hello regenerates the session nonce
			// (and un-auths the session).
			s.authed = false
			s.nonceSeq++
			s.nonce = fmt.Sprintf("%032x", s.nonceSeq)
			m["nonce"] = s.nonce
		}
		return resp(seq, m)
	case "auth":
		nonce, _ := jsonFieldStr(req, "nonce")
		got, _ := jsonFieldStr(req, "hmac")
		want, err := computeAuthHMAC(s.authKey, nonce)
		if nonce != s.nonce || err != nil || got != want {
			return refuseResp(seq, "auth_failed", "hmac mismatch")
		}
		s.authed = true
		return resp(seq, map[string]any{"ok": true})
	case "list":
		ids := make([]string, 0, len(s.streams))
		for id := range s.streams {
			ids = append(ids, id)
		}
		sort.Strings(ids)
		recs := make([]*Stream, 0, len(ids))
		for _, id := range ids {
			recs = append(recs, s.streams[id].rec)
		}
		return resp(seq, map[string]any{"ok": true, "streams": recs})
	case "heads":
		ids := make([]string, 0, len(s.streams))
		for id := range s.streams {
			ids = append(ids, id)
		}
		sort.Strings(ids)
		heads := map[string]*string{}
		for _, id := range ids {
			heads[id] = s.streams[id].rec.Head
		}
		return resp(seq, map[string]any{"ok": true, "heads": heads})
	case "open":
		arg, _ := jsonFieldStr(req, "stream")
		fs := s.streamByNameOrID(arg)
		if fs == nil {
			return refuseResp(seq, "stream_missing", arg)
		}
		return resp(seq, map[string]any{"ok": true, "record": fs.rec})
	case "read":
		arg, _ := jsonFieldStr(req, "stream")
		fs := s.streamByNameOrID(arg)
		if fs == nil {
			return refuseResp(seq, "stream_missing", arg)
		}
		limit := defaultReadLimit
		if raw, ok := req["limit"]; ok {
			var l int
			if json.Unmarshal(raw, &l) == nil && l > 0 {
				if l > 1024 {
					l = 1024
				}
				limit = l
			}
		}
		start := 0
		var after *string
		if raw, ok := req["after"]; ok {
			_ = json.Unmarshal(raw, &after)
		}
		if after != nil {
			found := -1
			for i, line := range fs.lines {
				c, err := ParseChange(line)
				if err == nil && c.ID == *after {
					found = i
					break
				}
			}
			if found < 0 {
				return refuseResp(seq, "change_missing", *after)
			}
			start = found + 1
		}
		end := start + limit
		more := false
		if end < len(fs.lines) {
			more = true
		} else {
			end = len(fs.lines)
		}
		page := make([]string, 0, end-start)
		for _, l := range fs.lines[start:end] {
			page = append(page, string(l))
		}
		return resp(seq, map[string]any{
			"ok": true, "record": fs.rec, "head": fs.rec.Head,
			"changes": page, "more": more,
		})
	case "blob_write":
		if s.disableBlobs {
			return refuseResp(seq, "usage", "unknown op")
		}
		key, _ := jsonFieldStr(req, "key")
		hexBody, _ := jsonFieldStr(req, "hex")
		if len(key) != 64 || len(hexBody)%2 != 0 {
			return refuseResp(seq, "blob_malformed", "")
		}
		body, err := hex.DecodeString(hexBody)
		if err != nil {
			return refuseResp(seq, "blob_malformed", "")
		}
		if len(body) > maxBlobWireBytes {
			return refuseResp(seq, "blob_too_large", "")
		}
		if s.beforeBlobWrite != nil {
			s.beforeBlobWrite(key)
		}
		if _, ok := s.blobs[key]; !ok {
			s.blobs[key] = append([]byte(nil), body...)
		}
		return resp(seq, map[string]any{"ok": true})
	case "blob_read":
		if s.disableBlobs {
			return refuseResp(seq, "usage", "unknown op")
		}
		key, _ := jsonFieldStr(req, "key")
		if len(key) != 64 {
			return refuseResp(seq, "blob_malformed", "")
		}
		s.blobReads[key]++
		body, ok := s.blobs[key]
		if !ok {
			return refuseResp(seq, "blob_missing", key)
		}
		if len(body) > maxBlobWireBytes {
			return refuseResp(seq, "blob_too_large", "")
		}
		return resp(seq, map[string]any{"ok": true, "hex": hex.EncodeToString(body)})
	case "blob_put":
		if !s.enableUpstream {
			return refuseResp(seq, "usage", "unknown op")
		}
		id, _ := jsonFieldStr(req, "id")
		hexBody, _ := jsonFieldStr(req, "hex")
		body, err := hex.DecodeString(hexBody)
		if len(id) != 64 || err != nil || len(body) > flintstore.MaxBlobBytes {
			return refuseResp(seq, "blob_malformed", "blob id does not match content")
		}
		sum := sha256.Sum256(body)
		if hex.EncodeToString(sum[:]) != id {
			return refuseResp(seq, "blob_malformed", "blob id does not match content")
		}
		if _, ok := s.contentBlobs[id]; !ok {
			s.contentBlobs[id] = append([]byte(nil), body...)
		}
		return resp(seq, map[string]any{"ok": true})
	case "blob_get":
		if !s.enableUpstream {
			return refuseResp(seq, "usage", "unknown op")
		}
		id, _ := jsonFieldStr(req, "id")
		body, ok := s.contentBlobs[id]
		if len(id) != 64 {
			return refuseResp(seq, "blob_malformed", "invalid blob id")
		}
		if !ok {
			return refuseResp(seq, "blob_missing", "blob not found")
		}
		sum := sha256.Sum256(body)
		if hex.EncodeToString(sum[:]) != id {
			return refuseResp(seq, "blob_malformed", "blob id does not match content")
		}
		return resp(seq, map[string]any{"ok": true, "hex": hex.EncodeToString(body)})
	case "put_manifest":
		if !s.enableUpstream {
			return refuseResp(seq, "usage", "unknown op")
		}
		arg, _ := jsonFieldStr(req, "stream")
		fs := s.streamByNameOrID(arg)
		if fs == nil {
			return refuseResp(seq, "stream_missing", "stream not found")
		}
		var lines []string
		if raw, ok := req["lines"]; !ok || json.Unmarshal(raw, &lines) != nil {
			return refuseResp(seq, "usage", "lines must be an array")
		}
		if len(lines) == 0 || len(lines) > 256 {
			return refuseResp(seq, "change_malformed", "malformed change")
		}
		existing := append([]string(nil), s.manifests[fs.rec.ID]...)
		stored := 0
		for _, line := range lines {
			m, err := flintstore.ParseManifestLine([]byte(line))
			if err != nil {
				return refuseResp(seq, flintstore.RefusalName(err), "malformed change")
			}
			if m.Stream != fs.rec.ID {
				return refuseResp(seq, "change_malformed", "malformed change")
			}
			dup := false
			for _, prior := range existing {
				pm, _ := flintstore.ParseManifestLine([]byte(prior))
				if pm.Change == m.Change {
					if prior != line {
						return refuseResp(seq, "change_malformed", "id conflict")
					}
					dup = true
					break
				}
			}
			if dup {
				continue
			}
			var bound *Change
			for _, rawLine := range fs.lines {
				c, err := ParseChange(rawLine)
				if err == nil && c.ID == m.Change {
					bound = &c
					break
				}
			}
			if bound == nil {
				return refuseResp(seq, "change_missing", "change not found")
			}
			if bound.Author != m.Author || !flintstore.VerifyManifestSig(&m) {
				return refuseResp(seq, "sig_invalid", "signature verification failed")
			}
			existing = append(existing, line)
			stored++
		}
		s.manifests[fs.rec.ID] = existing
		return resp(seq, map[string]any{"ok": true, "stored": stored})
	case "get_manifest":
		if !s.enableUpstream {
			return refuseResp(seq, "usage", "unknown op")
		}
		arg, _ := jsonFieldStr(req, "stream")
		fs := s.streams[arg]
		if fs == nil {
			return refuseResp(seq, "stream_missing", "stream not found")
		}
		var after *string
		if raw, ok := req["after"]; ok {
			_ = json.Unmarshal(raw, &after)
		}
		wanted := map[string]bool{}
		if after != nil {
			found := -1
			ids := []string{}
			for _, rawLine := range fs.lines {
				c, err := ParseChange(rawLine)
				if err != nil {
					return refuseResp(seq, "change_malformed", "malformed change")
				}
				ids = append(ids, c.ID)
				if c.ID == *after {
					found = len(ids) - 1
				}
			}
			if found < 0 {
				return refuseResp(seq, "change_missing", "after change not found in stream")
			}
			for _, id := range ids[found+1:] {
				wanted[id] = true
			}
		}
		out := []string{}
		for _, line := range s.manifests[arg] {
			m, err := flintstore.ParseManifestLine([]byte(line))
			if err != nil {
				return refuseResp(seq, "manifest_torn", "manifest log torn or path not normalized")
			}
			if after != nil && !wanted[m.Change] {
				continue
			}
			out = append(out, line)
		}
		return resp(seq, map[string]any{"ok": true, "lines": out})
	case "create":
		raw, ok := req["record"]
		if !ok {
			return refuseResp(seq, "stream_malformed", "")
		}
		var st Stream
		if err := json.Unmarshal(raw, &st); err != nil || st.ID == "" || st.Name == "" || st.Created == 0 {
			return refuseResp(seq, "stream_malformed", "")
		}
		if s.streamByNameOrID(st.ID) != nil || s.streamByNameOrID(st.Name) != nil {
			return refuseResp(seq, "stream_exists", st.Name)
		}
		if st.ForkedFrom != nil {
			if s.streams[st.ForkedFrom.Stream] == nil {
				return refuseResp(seq, "stream_missing", st.ForkedFrom.Stream)
			}
		}
		rec := st
		s.addStream(&rec, nil)
		return resp(seq, map[string]any{"ok": true})
	case "append":
		arg, _ := jsonFieldStr(req, "stream")
		fs := s.streamByNameOrID(arg)
		if fs == nil {
			return refuseResp(seq, "stream_missing", arg)
		}
		var expected *string
		if raw, ok := req["expected_head"]; ok {
			_ = json.Unmarshal(raw, &expected)
		}
		if !ptrEqual(fs.rec.Head, expected) {
			return refuseResp(seq, "stale_head", "expected_head mismatch")
		}
		var rawLines []string
		if raw, ok := req["changes"]; ok {
			_ = json.Unmarshal(raw, &rawLines)
		}
		if len(rawLines) == 0 {
			return refuseResp(seq, "change_malformed", "empty batch")
		}
		s.appendBatches = append(s.appendBatches, len(rawLines))
		prev := expected
		var parsed []Change
		for _, rl := range rawLines {
			c, err := ParseChange([]byte(rl))
			if err != nil {
				return refuseResp(seq, "change_malformed", "")
			}
			if c.Stream != fs.rec.ID {
				return refuseResp(seq, "change_malformed", "stream mismatch")
			}
			if err := validateCommitMessage(c.Message); err != nil {
				return refuseResp(seq, "message_invalid", "")
			}
			if prev == nil {
				if c.Parent != nil {
					return refuseResp(seq, "change_malformed", "non-null root parent")
				}
			} else if c.Parent == nil || *c.Parent != *prev {
				return refuseResp(seq, "change_malformed", "parent mismatch")
			}
			ok, err := VerifyChange(&c)
			if err != nil || !ok {
				return refuseResp(seq, "sig_invalid", "")
			}
			prev = &c.ID
			parsed = append(parsed, c)
		}
		for _, rl := range rawLines {
			fs.lines = append(fs.lines, []byte(rl))
		}
		fs.rec.Head = &parsed[len(parsed)-1].ID
		return resp(seq, map[string]any{"ok": true, "head": *fs.rec.Head})
	default:
		return refuseResp(seq, "usage", "")
	}
}

// loopConn wires the client to a fakeServer request/response loop.
type loopConn struct {
	srv *fakeServer
	in  bytes.Buffer
	out bytes.Buffer
}

func (c *loopConn) Send(p []byte) (int, error) {
	c.in.Write(p)
	for {
		i := bytes.IndexByte(c.in.Bytes(), '\n')
		if i < 0 {
			break
		}
		req := append([]byte(nil), c.in.Bytes()[:i]...)
		c.in.Next(i + 1)
		resp := c.srv.handle(req)
		c.out.Write(resp)
		c.out.WriteByte('\n')
	}
	return len(p), nil
}

func (c *loopConn) Recv(p []byte) (int, error) {
	if c.out.Len() == 0 {
		return 0, errors.New("loop: no response pending")
	}
	return c.out.Read(p)
}

func (c *loopConn) Close() error { return nil }

// dupConn simulates the runner relay's non-dedup re-delivery: every request
// line reaches the server twice and every response line reaches the client
// twice — the exact duplication pattern captured on the wire in the
// go-flint run-11 gate. The client must keep the LAST hello response (a
// re-processed hello regenerates the nonce) and discard the stale copies
// of every later response by seq.
type dupConn struct {
	srv *fakeServer
	in  bytes.Buffer
	out bytes.Buffer
}

func (c *dupConn) Send(p []byte) (int, error) {
	c.in.Write(p)
	for {
		i := bytes.IndexByte(c.in.Bytes(), '\n')
		if i < 0 {
			break
		}
		req := append([]byte(nil), c.in.Bytes()[:i]...)
		c.in.Next(i + 1)
		// Two deliveries of the same request → two processed requests →
		// two identical responses back.
		resp1 := c.srv.handle(req)
		resp2 := c.srv.handle(req)
		c.out.Write(resp1)
		c.out.WriteByte('\n')
		c.out.Write(resp2)
		c.out.WriteByte('\n')
	}
	return len(p), nil
}

func (c *dupConn) Recv(p []byte) (int, error) {
	if c.out.Len() == 0 {
		return 0, errors.New("dup: no response pending")
	}
	return c.out.Read(p)
}

func (c *dupConn) Close() error { return nil }

// SetRecvDeadline enables the handshake drain path in tests.
func (c *dupConn) SetRecvDeadline(int64) {}

// ---------------------------------------------------------------------------
// remoteHarness: a testHarness plus the remote seams — remoteDialFn feeds a
// loopConn to a fakeServer, and storeGetFn serves both `agent-sign` and the
// `flint-remote` shared secret.
// ---------------------------------------------------------------------------

type remoteHarness struct {
	*testHarness
	srv          *fakeServer
	remoteHex    string
	hasRemoteKey bool
	dialed       []string
	connFn       func() wireConn // nil → loopConn
}

func newRemoteHarness(t *testing.T, srv *fakeServer) *remoteHarness {
	h := &remoteHarness{
		testHarness:  newTestHarness(t),
		srv:          srv,
		remoteHex:    strings.Repeat("ab", 32),
		hasRemoteKey: false,
	}
	// M101b: clone/pull verify fetched Changes against the pinned keyring —
	// the default TRUSTED.TXT trusts the RFC 8032 key every signed fixture
	// uses. Refusal legs overwrite or remove it.
	if err := h.fs.WriteFileSafe(keyringPath(h.root), []byte(
		keyringHeader+"\nkey="+testRFC8032PubHex+" name=rfc8032\n",
	)); err != nil {
		t.Fatal(err)
	}
	return h
}

func (h *remoteHarness) runCmd(args ...string) (int, []string) {
	prevFS := activeFS
	prevRoot := storeRoot
	prevUUID := defaultUUIDGen
	prevLog := consoleFn
	prevStoreGet := storeGetFn
	prevDial := remoteDialFn
	defer func() {
		activeFS = prevFS
		storeRoot = prevRoot
		defaultUUIDGen = prevUUID
		consoleFn = prevLog
		storeGetFn = prevStoreGet
		remoteDialFn = prevDial
	}()

	h.logs = nil
	activeFS = h.fs
	storeRoot = h.root
	defaultUUIDGen = h.uuid
	storeGetFn = func(name string, out []byte) int {
		switch name {
		case secretAgentSign:
			if !h.hasSecret {
				return -1
			}
			n := len(h.secretHex)
			if n > len(out) {
				n = len(out)
			}
			copy(out, h.secretHex[:n])
			return n
		case secretRemoteKey:
			if !h.hasRemoteKey {
				return -1
			}
			n := len(h.remoteHex)
			if n > len(out) {
				n = len(out)
			}
			copy(out, h.remoteHex[:n])
			return n
		}
		return -1
	}
	consoleFn = func(s string) {
		h.logs = append(h.logs, s)
	}
	remoteDialFn = func(remote string) (wireConn, error) {
		if _, _, err := parseRemoteURL(remote); err != nil {
			return nil, err
		}
		h.dialed = append(h.dialed, remote)
		if h.connFn != nil {
			return h.connFn(), nil
		}
		return &loopConn{srv: h.srv}, nil
	}
	rc := run(args)
	return rc, append([]string(nil), h.logs...)
}

// signServerChange signs c with the pinned RFC 8032 test seed (the same key
// the sig vectors use) so fakeServer's signature gate passes.
func signServerChange(t *testing.T, c *Change) {
	t.Helper()
	signChangeHexSeed(t, c, testRFC8032SeedHex)
}

// signChangeHexSeed signs c with the 64-hex seed — the M101b wrong-key leg
// uses a second pinned key the keyring does not trust.
func signChangeHexSeed(t *testing.T, c *Change, seedHex string) {
	t.Helper()
	seed, err := hex.DecodeString(seedHex)
	if err != nil {
		t.Fatal(err)
	}
	if err := signChangeWithSeed(c, seed); err != nil {
		t.Fatalf("signChangeWithSeed: %v", err)
	}
}

// pubHexForSeed derives the Ed25519 public key hex for a 64-hex seed, for
// building keyring rows in tests.
func pubHexForSeed(t *testing.T, seedHex string) string {
	t.Helper()
	seed, err := hex.DecodeString(seedHex)
	if err != nil {
		t.Fatal(err)
	}
	var arr [32]byte
	copy(arr[:], seed)
	pub := ved25519.EdDerivePublic(arr)
	return sshlib.EncodeHex(pub[:])
}

// mkSignedStream builds a stream record + n signed Changes (ops can be
// empty) chained parent→child, returns the record and the raw lines.
func mkSignedStream(t *testing.T, h *remoteHarness, name string, n int) (*Stream, [][]byte) {
	t.Helper()
	return mkSignedStreamSeed(t, h, name, n, testRFC8032SeedHex)
}

func mkSignedStreamSeed(t *testing.T, h *remoteHarness, name string, n int, seedHex string) (*Stream, [][]byte) {
	t.Helper()
	sid, err := h.uuid.New()
	if err != nil {
		t.Fatal(err)
	}
	st := &Stream{ID: sid, Name: name, Head: nil, Created: 1760000000000, ForkedFrom: nil}
	var lines [][]byte
	var parent *string
	for i := 0; i < n; i++ {
		cid, err := h.uuid.New()
		if err != nil {
			t.Fatal(err)
		}
		c := Change{
			ID: cid, Parent: parent, Stream: sid,
			TS: 1760000000000 + int64(i+1)*1000, Message: "srv change",
			Ops: []Op{}, Merged: nil,
		}
		signChangeHexSeed(t, &c, seedHex)
		line, err := MarshalChangeLine(c)
		if err != nil {
			t.Fatal(err)
		}
		lines = append(lines, bytes.TrimRight(line, "\n"))
		parent = &c.ID
	}
	st.Head = parent
	return st, lines
}

func mustOneLog(t *testing.T, logs []string, prefix string) string {
	t.Helper()
	if len(logs) != 1 || !strings.HasPrefix(logs[0], prefix) {
		t.Fatalf("logs=%v, want single %q line", logs, prefix)
	}
	return logs[0]
}

func TestRemoteClonePullVerify(t *testing.T) {
	srv := newFakeServer()
	h := newRemoteHarness(t, srv)
	st, lines := mkSignedStream(t, h, "main", 2)
	srv.addStream(st, lines)

	rc, logs := h.runCmd("clone", "10.0.0.2:4748", "main")
	if rc != 0 {
		t.Fatalf("clone rc=%d logs=%v", rc, logs)
	}
	mustOneLog(t, logs, "flint: clone ok stream=main changes=2")
	if len(h.dialed) != 1 || h.dialed[0] != "tcp://10.0.0.2:4748" {
		t.Fatalf("dialed=%v", h.dialed)
	}

	// Raw bytes landed verbatim in streams/<id>.jsonl.
	got, err := h.fs.ReadFile("/host/FLINT/streams/"+st.ID+".jsonl", MaxFileReadBytes)
	if err != nil {
		t.Fatalf("read local log: %v", err)
	}
	want := bytes.Join(lines, []byte("\n"))
	want = append(want, '\n')
	if !bytes.Equal(got, want) {
		t.Fatalf("local log not verbatim:\n got: %s\nwant: %s", got, want)
	}
	recBytes, err := h.fs.ReadFile("/host/FLINT/streams/"+st.ID+".json", MaxFileReadBytes)
	if err != nil {
		t.Fatal(err)
	}
	var rec Stream
	if err := json.Unmarshal(recBytes, &rec); err != nil {
		t.Fatal(err)
	}
	if rec.Head == nil || *rec.Head != *st.Head {
		t.Fatalf("local head=%v want %v", rec.Head, st.Head)
	}

	// REMOTE.json binds the remote + stream for bare pull/push.
	rcfg, err := loadRemoteConfig(h.fs, h.root)
	if err != nil || rcfg == nil {
		t.Fatalf("REMOTE.json: %v", err)
	}
	if rcfg.Remote != "tcp://10.0.0.2:4748" || rcfg.Stream != st.ID {
		t.Fatalf("REMOTE.json=%+v", rcfg)
	}

	// Cloned history verifies.
	rc, logs = h.runCmd("verify", "--all")
	if rc != 0 || len(logs) != 2 {
		t.Fatalf("verify --all rc=%d logs=%v", rc, logs)
	}
	for _, l := range logs {
		if !strings.HasSuffix(l, "sig: verified") {
			t.Fatalf("verify line: %q", l)
		}
	}

	// Bare pull resolves remote+stream from REMOTE.json: up to date.
	rc, logs = h.runCmd("pull")
	if rc != 0 {
		t.Fatalf("pull rc=%d logs=%v", rc, logs)
	}
	mustOneLog(t, logs, "flint: pull up to date")

	// Remote-side append: pull lands the new Change verbatim.
	extra, err := h.uuid.New()
	if err != nil {
		t.Fatal(err)
	}
	c3 := Change{
		ID: extra, Parent: st.Head, Stream: st.ID,
		TS: 1760000003000, Message: "srv third",
		Ops: []Op{}, Merged: nil,
	}
	signServerChange(t, &c3)
	l3, err := MarshalChangeLine(c3)
	if err != nil {
		t.Fatal(err)
	}
	srv.streams[st.ID].lines = append(srv.streams[st.ID].lines, bytes.TrimRight(l3, "\n"))
	srv.streams[st.ID].rec.Head = &c3.ID

	rc, logs = h.runCmd("pull")
	if rc != 0 {
		t.Fatalf("pull2 rc=%d logs=%v", rc, logs)
	}
	mustOneLog(t, logs, "flint: pull ok stream=main changes=1")
	got, _ = h.fs.ReadFile("/host/FLINT/streams/"+st.ID+".jsonl", MaxFileReadBytes)
	gl, err := ReadJSONLLines(got)
	if err != nil || len(gl) != 3 {
		t.Fatalf("local log lines=%d err=%v", len(gl), err)
	}
	if !bytes.Equal(gl[2], bytes.TrimRight(l3, "\n")) {
		t.Fatal("pulled line not verbatim")
	}
}

func TestRemotePushAndLsRemote(t *testing.T) {
	srv := newFakeServer()
	h := newRemoteHarness(t, srv)
	if err := h.fs.WriteFileSafe("/host/src/go/sample.go", readCorpusFile(t, "go/sample.go")); err != nil {
		t.Fatal(err)
	}
	if rc, logs := h.runCmd("init", "--name=w", "--src=/host/src"); rc != 0 {
		t.Fatalf("init: %v", logs)
	}
	if rc, logs := h.runCmd("add", "/host/src"); rc != 0 {
		t.Fatalf("add: %v", logs)
	}
	if rc, logs := h.runCmd("commit", "-m", "first"); rc != 0 {
		t.Fatalf("commit: %v", logs)
	}

	// ls-remote before the stream exists remotely: empty list, exit 0.
	rc, logs := h.runCmd("ls-remote", "10.0.0.2:4748")
	if rc != 0 || len(logs) != 0 {
		t.Fatalf("ls-remote empty: rc=%d logs=%v", rc, logs)
	}

	rc, logs = h.runCmd("push", "--remote=10.0.0.2:4748", "--stream=main")
	if rc != 0 {
		t.Fatalf("push rc=%d logs=%v", rc, logs)
	}
	mustOneLog(t, logs, "flint: push ok stream=main changes=1")

	// The server holds the stream and the exact local Change bytes.
	if len(srv.streams) != 1 {
		t.Fatalf("server streams=%d", len(srv.streams))
	}
	var srvSt *fakeStream
	for _, fs := range srv.streams {
		srvSt = fs
	}
	if srvSt.rec.Name != "main" || len(srvSt.lines) != 1 {
		t.Fatalf("server stream=%+v lines=%d", srvSt.rec, len(srvSt.lines))
	}
	local, err := h.fs.ReadFile("/host/FLINT/streams/"+srvSt.rec.ID+".jsonl", MaxFileReadBytes)
	if err != nil {
		t.Fatal(err)
	}
	ll, err := ReadJSONLLines(local)
	if err != nil || len(ll) != 1 {
		t.Fatalf("local lines=%d", len(ll))
	}
	if !bytes.Equal(ll[0], srvSt.lines[0]) {
		t.Fatal("pushed bytes not verbatim")
	}

	// Second push: heads equal → up to date.
	rc, logs = h.runCmd("push", "--remote=10.0.0.2:4748", "--stream=main")
	if rc != 0 {
		t.Fatalf("push2 rc=%d logs=%v", rc, logs)
	}
	mustOneLog(t, logs, "flint: push up to date")

	// ls-remote now lists it.
	rc, logs = h.runCmd("ls-remote", "10.0.0.2:4748")
	if rc != 0 || len(logs) != 1 {
		t.Fatalf("ls-remote: rc=%d logs=%v", rc, logs)
	}
	want := "flint: stream main id=" + srvSt.rec.ID + " head=" + *srvSt.rec.Head
	if logs[0] != want {
		t.Fatalf("ls-remote line=%q want %q", logs[0], want)
	}
}

func TestAppendBatchEndCapsPayload(t *testing.T) {
	mk := func(n int) []byte { return bytes.Repeat([]byte{'x'}, n) }
	// q() adds 2 bytes of quoting for opaque lines: 600-byte lines batch
	// one per request (602 + 602 > maxBatchBytes).
	lines := [][]byte{mk(600), mk(600), mk(600)}
	if got := appendBatchEnd(lines, 0); got != 1 {
		t.Fatalf("batch end=%d want 1", got)
	}
	if got := appendBatchEnd(lines, 1); got != 2 {
		t.Fatalf("batch end=%d want 2", got)
	}
	// 300-byte lines fit three per request (3*302 <= 1024, 4*302 > 1024).
	lines = [][]byte{mk(300), mk(300), mk(300), mk(300)}
	if got := appendBatchEnd(lines, 0); got != 3 {
		t.Fatalf("batch end=%d want 3", got)
	}
	// A single line over the cap still batches alone.
	lines = [][]byte{mk(2000), mk(10)}
	if got := appendBatchEnd(lines, 0); got != 1 {
		t.Fatalf("oversize batch end=%d want 1", got)
	}
	if got := appendBatchEnd(lines, 1); got != 2 {
		t.Fatalf("tail batch end=%d want 2", got)
	}
}

func TestRemotePushBatchesByBytes(t *testing.T) {
	// Two commits on the sample corpus each serialize to most of the
	// segment cap, so the suffix ships as two single-Change appends
	// rather than one ~1.9 KiB request the relay corrupts (M107d).
	srv := newFakeServer()
	h := newRemoteHarness(t, srv)
	if err := h.fs.WriteFileSafe("/host/src/go/sample.go", readCorpusFile(t, "go/sample.go")); err != nil {
		t.Fatal(err)
	}
	if rc, logs := h.runCmd("init", "--name=w", "--src=/host/src"); rc != 0 {
		t.Fatalf("init: %v", logs)
	}
	if rc, logs := h.runCmd("add", "/host/src"); rc != 0 {
		t.Fatalf("add: %v", logs)
	}
	if rc, logs := h.runCmd("commit", "-m", "first"); rc != 0 {
		t.Fatalf("commit1: %v", logs)
	}
	edited := []byte("package sample\n\nconst Answer = 43\n\ntype Point struct {\n\tX, Y int\n}\n\nfunc Add(a, b int) int {\n\treturn a + b\n}\n\nfunc Mul(a, b int) int {\n\treturn a * b\n}\n")
	if err := h.fs.WriteFileSafe("/host/src/go/sample.go", edited); err != nil {
		t.Fatal(err)
	}
	if rc, logs := h.runCmd("add", "/host/src"); rc != 0 {
		t.Fatalf("add2: %v", logs)
	}
	if rc, logs := h.runCmd("commit", "-m", "second"); rc != 0 {
		t.Fatalf("commit2: %v", logs)
	}

	rc, logs := h.runCmd("push", "--remote=10.0.0.2:4748", "--stream=main")
	if rc != 0 {
		t.Fatalf("push rc=%d logs=%v", rc, logs)
	}
	mustOneLog(t, logs, "flint: push ok stream=main changes=2")

	// Both commits were larger than half the cap, so each shipped in its
	// own append request with the expected_head chain intact.
	var srvSt *fakeStream
	for _, fs := range srv.streams {
		srvSt = fs
	}
	if srvSt == nil || len(srvSt.lines) != 2 {
		t.Fatalf("server stream lines=%v", srvSt)
	}
	if len(srv.appendBatches) != 2 || srv.appendBatches[0] != 1 || srv.appendBatches[1] != 1 {
		t.Fatalf("append batches=%v want [1 1]", srv.appendBatches)
	}
	// The first append is itself a publishable head. Its pre-edit Answer body
	// must be present even though the final head no longer contains that version.
	first, err := ParseChange(srvSt.lines[0])
	if err != nil {
		t.Fatal(err)
	}
	idx, err := LoadStoreIndex(h.fs, h.root)
	if err != nil {
		t.Fatal(err)
	}
	changes, err := LoadAllStreamChanges(h.fs, h.root, idx)
	if err != nil {
		t.Fatal(err)
	}
	firstAtoms, _, err := ReplayStreamAtoms(&first.ID, changes)
	if err != nil {
		t.Fatal(err)
	}
	for _, a := range firstAtoms {
		key, err := atomBodyKey(a)
		if err != nil {
			t.Fatal(err)
		}
		if _, ok := srv.blobs[key]; !ok {
			t.Fatalf("intermediate-head atom body missing for %s key %s", a.Name, key)
		}
	}
}

func TestRemotePushEmptyForkUploadsForkPointBodies(t *testing.T) {
	srv := newFakeServer()
	h := newRemoteHarness(t, srv)
	commitSampleForBlobTest(t, h)
	if rc, logs := h.runCmd("fork", "main", "feature"); rc != 0 {
		t.Fatalf("fork: %v", logs)
	}
	src := readCorpusFile(t, "go/sample.go")
	edited := bytes.Replace(src, []byte("const Answer = 42"), []byte("const Answer = 43"), 1)
	if bytes.Equal(edited, src) {
		t.Fatal("sample corpus does not contain pinned Answer constant")
	}
	if err := h.fs.WriteFileSafe("/host/src/go/sample.go", edited); err != nil {
		t.Fatal(err)
	}
	for _, step := range [][]string{{"add", "/host/src"}, {"commit", "-m", "advance main"}} {
		if rc, logs := h.runCmd(step...); rc != 0 {
			t.Fatalf("%v: %v", step, logs)
		}
	}
	if rc, logs := h.runCmd("push", "--remote=10.0.0.2:4748", "--stream=feature"); rc != 0 {
		t.Fatalf("push fork: rc=%d logs=%v", rc, logs)
	}
	idx, err := LoadStoreIndex(h.fs, h.root)
	if err != nil {
		t.Fatal(err)
	}
	feature := idx.StreamsByName["feature"]
	if feature == nil || feature.ForkedFrom == nil {
		t.Fatal("local feature fork missing")
	}
	changes, err := LoadAllStreamChanges(h.fs, h.root, idx)
	if err != nil {
		t.Fatal(err)
	}
	forkAtoms, _, err := ReplayStreamAtoms(&feature.ForkedFrom.Change, changes)
	if err != nil {
		t.Fatal(err)
	}
	for _, a := range forkAtoms {
		key, err := atomBodyKey(a)
		if err != nil {
			t.Fatal(err)
		}
		if _, ok := srv.blobs[key]; !ok {
			t.Fatalf("fork-point atom body missing for %s key %s", a.Name, key)
		}
	}
}

func TestRemotePushStaleHead(t *testing.T) {
	srv := newFakeServer()
	h := newRemoteHarness(t, srv)
	if err := h.fs.WriteFileSafe("/host/src/go/sample.go", readCorpusFile(t, "go/sample.go")); err != nil {
		t.Fatal(err)
	}
	for _, step := range [][]string{
		{"init", "--name=w", "--src=/host/src"},
		{"add", "/host/src"},
		{"commit", "-m", "first"},
	} {
		if rc, logs := h.runCmd(step...); rc != 0 {
			t.Fatalf("%v: %v", step, logs)
		}
	}
	if rc, logs := h.runCmd("push", "--remote=10.0.0.2:4748", "--stream=main"); rc != 0 {
		t.Fatalf("push: %v", logs)
	}

	// A second client appends a diverging Change on the server.
	var srvSt *fakeStream
	for _, fs := range srv.streams {
		srvSt = fs
	}
	div, err := h.uuid.New()
	if err != nil {
		t.Fatal(err)
	}
	dc := Change{
		ID: div, Parent: srvSt.rec.Head, Stream: srvSt.rec.ID,
		TS: 1760000009000, Message: "other client",
		Ops: []Op{}, Merged: nil,
	}
	signServerChange(t, &dc)
	dl, err := MarshalChangeLine(dc)
	if err != nil {
		t.Fatal(err)
	}
	srvSt.lines = append(srvSt.lines, bytes.TrimRight(dl, "\n"))
	srvSt.rec.Head = &dc.ID

	// Local commits on top of the old head, then pushes: remote head is not
	// in local history → the server's stale_head surfaces by name.
	if err := h.fs.WriteFileSafe("/host/src/go/sample.go", bytes.ReplaceAll(
		readCorpusFile(t, "go/sample.go"), []byte("return a + b"), []byte("return a + b + 1"))); err != nil {
		t.Fatal(err)
	}
	for _, step := range [][]string{
		{"add", "/host/src"},
		{"commit", "-m", "second"},
	} {
		if rc, logs := h.runCmd(step...); rc != 0 {
			t.Fatalf("%v: %v", step, logs)
		}
	}
	rc, logs := h.runCmd("push", "--remote=10.0.0.2:4748", "--stream=main")
	if rc != 1 || len(logs) != 1 || logs[0] != "flint: refuse stale_head" {
		t.Fatalf("push stale_head: rc=%d logs=%v", rc, logs)
	}
}

// TestRemotePullShortRead: a remote that ends the read before its
// advertised head must not leave the replica looking current — pull
// refuses stream_malformed and records nothing, mirroring the head
// checks clone and verify --remote already run.
func TestRemotePullShortRead(t *testing.T) {
	srv := newFakeServer()
	h := newRemoteHarness(t, srv)
	st, lines := mkSignedStream(t, h, "main", 2)
	srv.addStream(st, lines)
	if rc, logs := h.runCmd("clone", "10.0.0.2:4748", "main"); rc != 0 {
		t.Fatalf("clone: %v", logs)
	}

	// The remote serves one new Change but advertises a head beyond it.
	cid, err := h.uuid.New()
	if err != nil {
		t.Fatal(err)
	}
	c3 := Change{
		ID: cid, Parent: st.Head, Stream: st.ID,
		TS: 1760000003000, Message: "srv third",
		Ops: []Op{}, Merged: nil,
	}
	signServerChange(t, &c3)
	l3, err := MarshalChangeLine(c3)
	if err != nil {
		t.Fatal(err)
	}
	clonedHead := *st.Head
	srvSt := srv.streams[st.ID]
	srvSt.lines = append(srvSt.lines, bytes.TrimRight(l3, "\n"))
	ghost, err := h.uuid.New()
	if err != nil {
		t.Fatal(err)
	}
	srvSt.rec.Head = &ghost

	rc, logs := h.runCmd("pull")
	if rc != 1 || len(logs) != 1 || logs[0] != "flint: refuse stream_malformed head mismatch" {
		t.Fatalf("pull short read: rc=%d logs=%v", rc, logs)
	}
	// Nothing landed: the local log and record stay at the cloned head.
	got, err := h.fs.ReadFile("/host/FLINT/streams/"+st.ID+".jsonl", MaxFileReadBytes)
	if err != nil {
		t.Fatal(err)
	}
	gl, err := ReadJSONLLines(got)
	if err != nil || len(gl) != 2 {
		t.Fatalf("local log lines=%d err=%v", len(gl), err)
	}
	recBytes, _ := h.fs.ReadFile("/host/FLINT/streams/"+st.ID+".json", MaxFileReadBytes)
	var rec Stream
	if err := json.Unmarshal(recBytes, &rec); err != nil {
		t.Fatal(err)
	}
	if rec.Head == nil || *rec.Head != clonedHead {
		t.Fatalf("record head=%v want %v", rec.Head, clonedHead)
	}
}

func TestRemotePullForkNeeded(t *testing.T) {
	srv := newFakeServer()
	h := newRemoteHarness(t, srv)
	st, lines := mkSignedStream(t, h, "main", 2)
	srv.addStream(st, lines)

	if rc, logs := h.runCmd("clone", "10.0.0.2:4748", "main"); rc != 0 {
		t.Fatalf("clone: %v", logs)
	}

	// Diverge: the server rewinds to a sibling head the local log lacks.
	st2, lines2 := mkSignedStream(t, h, "main", 1)
	srvSt := srv.streams[st.ID]
	srvSt.lines = lines2
	srvSt.rec.Head = st2.Head

	rc, logs := h.runCmd("pull")
	if rc != 1 || len(logs) != 1 || !strings.HasPrefix(logs[0], "flint: refuse fork_needed") {
		t.Fatalf("pull fork_needed: rc=%d logs=%v", rc, logs)
	}
}

func TestRemoteCloneStreamMissingHint(t *testing.T) {
	srv := newFakeServer()
	h := newRemoteHarness(t, srv)
	st, lines := mkSignedStream(t, h, "main", 1)
	srv.addStream(st, lines)

	rc, logs := h.runCmd("clone", "10.0.0.2:4748", "nope")
	if rc != 1 || len(logs) != 1 {
		t.Fatalf("rc=%d logs=%v", rc, logs)
	}
	if !strings.HasPrefix(logs[0], "flint: refuse stream_missing") ||
		!strings.Contains(logs[0], "(available streams: main)") {
		t.Fatalf("hint line: %q", logs[0])
	}
}

func TestRemoteCloneSigInvalidWritesNothing(t *testing.T) {
	srv := newFakeServer()
	h := newRemoteHarness(t, srv)
	st, lines := mkSignedStream(t, h, "main", 2)
	// Tamper with the second line's sig (flip one nibble).
	bad := append([]byte(nil), lines[1]...)
	i := bytes.LastIndex(bad, []byte(`"sig":"`)) + len(`"sig":"`)
	if bad[i] == 'a' {
		bad[i] = 'b'
	} else {
		bad[i] = 'a'
	}
	lines[1] = bad
	srv.addStream(st, lines)

	rc, logs := h.runCmd("clone", "10.0.0.2:4748", "main")
	if rc != 1 || len(logs) != 1 || logs[0] != "flint: refuse sig_invalid" {
		t.Fatalf("rc=%d logs=%v", rc, logs)
	}
	if h.fs.Exists("/host/FLINT/streams/"+st.ID+".jsonl") ||
		h.fs.Exists("/host/FLINT/streams/"+st.ID+".json") ||
		h.fs.Exists("/host/FLINT/REMOTE.json") {
		t.Fatal("sig_invalid clone wrote store files")
	}
}

func TestRemoteAuthSession(t *testing.T) {
	keyBytes, err := hex.DecodeString(strings.Repeat("ab", 32))
	if err != nil {
		t.Fatal(err)
	}
	var key [32]byte
	copy(key[:], keyBytes)

	srv := newFakeServer()
	srv.authKey = &key
	srv.specRev = 4
	h := newRemoteHarness(t, srv)
	st, lines := mkSignedStream(t, h, "main", 1)
	srv.addStream(st, lines)

	// No flint-remote secret → hello's nonce can't be answered.
	rc, logs := h.runCmd("ls-remote", "10.0.0.2:4748")
	if rc != 1 || len(logs) != 1 || logs[0] != "flint: refuse auth_required" {
		t.Fatalf("auth_required: rc=%d logs=%v", rc, logs)
	}

	// Wrong secret → auth_failed by name.
	h.hasRemoteKey = true
	h.remoteHex = strings.Repeat("cd", 32)
	rc, logs = h.runCmd("ls-remote", "10.0.0.2:4748")
	if rc != 1 || len(logs) != 1 || logs[0] != "flint: refuse auth_failed" {
		t.Fatalf("auth_failed: rc=%d logs=%v", rc, logs)
	}

	// Right secret → session opens.
	h.remoteHex = strings.Repeat("ab", 32)
	rc, logs = h.runCmd("ls-remote", "10.0.0.2:4748")
	if rc != 0 || len(logs) != 2 || logs[0] != "flint: remote spec_rev=4" ||
		!strings.HasPrefix(logs[1], "flint: stream main id=") {
		t.Fatalf("authed ls-remote: rc=%d logs=%v", rc, logs)
	}

	// Malformed secret (not 64 lowercase hex) → secret_malformed.
	h.remoteHex = "zz" + strings.Repeat("ab", 31)
	rc, logs = h.runCmd("ls-remote", "10.0.0.2:4748")
	if rc != 1 || len(logs) != 1 || logs[0] != "flint: refuse secret_malformed" {
		t.Fatalf("secret_malformed: rc=%d logs=%v", rc, logs)
	}
}

// TestRemoteDupDelivery replays the run-11 wire pattern: the runner relay
// forwards a retransmitted guest segment to flintd without dedup, so each
// request is processed twice and each response arrives twice. The client
// must (a) use the LAST hello nonce — a re-processed hello regenerates it —
// and (b) keep the request/response pairing by seq, or every later verb
// consumes a stale copy.
func TestRemoteDupDelivery(t *testing.T) {
	keyBytes, err := hex.DecodeString(strings.Repeat("ab", 32))
	if err != nil {
		t.Fatal(err)
	}
	var key [32]byte
	copy(key[:], keyBytes)

	srv := newFakeServer()
	srv.authKey = &key
	h := newRemoteHarness(t, srv)
	h.hasRemoteKey = true
	h.connFn = func() wireConn { return &dupConn{srv: srv} }
	st, lines := mkSignedStream(t, h, "main", 2)
	srv.addStream(st, lines)

	rc, logs := h.runCmd("clone", "10.0.0.2:4748", "main")
	if rc != 0 {
		t.Fatalf("clone under dup delivery: rc=%d logs=%v", rc, logs)
	}
	mustOneLog(t, logs, "flint: clone ok stream=main changes=2")

	got, err := h.fs.ReadFile("/host/FLINT/streams/"+st.ID+".jsonl", MaxFileReadBytes)
	if err != nil {
		t.Fatal(err)
	}
	want := append(bytes.Join(lines, []byte("\n")), '\n')
	if !bytes.Equal(got, want) {
		t.Fatal("cloned log not verbatim under dup delivery")
	}
}

func TestRemoteMissingAndMalformed(t *testing.T) {
	srv := newFakeServer()
	h := newRemoteHarness(t, srv)

	rc, logs := h.runCmd("pull")
	if rc != 1 || len(logs) != 1 || logs[0] != "flint: refuse stream_missing" {
		t.Fatalf("pull no store: rc=%d logs=%v", rc, logs)
	}
	rc, logs = h.runCmd("push", "--remote=10.0.0.2:4748")
	if rc != 1 || len(logs) != 1 || logs[0] != "flint: refuse stream_missing" {
		t.Fatalf("push no stream: rc=%d logs=%v", rc, logs)
	}

	// A resolvable local stream with no remote binding → remote_missing.
	sid, err := h.uuid.New()
	if err != nil {
		t.Fatal(err)
	}
	if err := h.fs.WriteFileSafe("/host/FLINT/streams/"+sid+".json",
		[]byte(`{"id":"`+sid+`","name":"main","head":null,"created":1,"forked_from":null}`+"\n")); err != nil {
		t.Fatal(err)
	}
	rc, logs = h.runCmd("pull", "--stream=main")
	if rc != 1 || len(logs) != 1 || logs[0] != "flint: refuse remote_missing" {
		t.Fatalf("remote_missing: rc=%d logs=%v", rc, logs)
	}
	rc, logs = h.runCmd("ls-remote", "http://x:1")
	if rc != 1 || len(logs) != 1 || logs[0] != "flint: refuse remote_malformed" {
		t.Fatalf("remote_malformed: rc=%d logs=%v", rc, logs)
	}
	rc, logs = h.runCmd("clone")
	if rc != 2 || len(logs) != 1 || logs[0] != "flint: refuse usage" {
		t.Fatalf("clone usage: rc=%d logs=%v", rc, logs)
	}
}

func commitSampleForBlobTest(t *testing.T, h *remoteHarness) {
	t.Helper()
	if err := h.fs.WriteFileSafe("/host/src/go/sample.go", readCorpusFile(t, "go/sample.go")); err != nil {
		t.Fatal(err)
	}
	for _, step := range [][]string{
		{"init", "--name=w", "--src=/host/src"},
		{"add", "/host/src"},
		{"commit", "-m", "first"},
	} {
		if rc, logs := h.runCmd(step...); rc != 0 {
			t.Fatalf("%v: %v", step, logs)
		}
	}
}

func headAtomTableForTest(t *testing.T, h *remoteHarness, streamName string) []StoredAtom {
	t.Helper()
	idx, err := LoadStoreIndex(h.fs, h.root)
	if err != nil {
		t.Fatal(err)
	}
	st := idx.StreamsByName[streamName]
	if st == nil {
		t.Fatalf("stream %s missing", streamName)
	}
	changes, err := LoadAllStreamChanges(h.fs, h.root, idx)
	if err != nil {
		t.Fatal(err)
	}
	atoms, _, err := ReplayStreamAtoms(st.Head, changes)
	if err != nil {
		t.Fatal(err)
	}
	if len(atoms) == 0 {
		t.Fatal("test fixture produced no atoms")
	}
	return atoms
}

func TestRemoteBlobRoundTripCloneCheckout(t *testing.T) {
	srv := newFakeServer()
	h1 := newRemoteHarness(t, srv)
	commitSampleForBlobTest(t, h1)
	if rc, logs := h1.runCmd("push", "--remote=10.0.0.2:4748", "--stream=main"); rc != 0 {
		t.Fatalf("push: %v", logs)
	}
	if len(srv.blobs) == 0 {
		t.Fatal("push uploaded no blob bodies")
	}

	h2 := newRemoteHarness(t, srv)
	if rc, logs := h2.runCmd("clone", "10.0.0.2:4748", "main"); rc != 0 {
		t.Fatalf("clone: %v", logs)
	}
	n, err := blobCount(h2.fs, h2.root)
	if err != nil || n == 0 {
		t.Fatalf("clone blob count=%d err=%v", n, err)
	}
	if rc, logs := h2.runCmd("checkout", "--stream=main", "--dir=/host/out"); rc != 0 {
		t.Fatalf("checkout: %v", logs)
	}
	got, err := h2.fs.ReadFile("/host/out/go/sample.go", MaxFileReadBytes)
	if err != nil {
		t.Fatalf("read checked out source: %v", err)
	}
	if want := readCorpusFile(t, "go/sample.go"); !bytes.Equal(got, want) {
		t.Fatalf("checked out source differs: got %d bytes want %d", len(got), len(want))
	}
}

func TestRemoteUpstreamContentRoundTripCloneCheckout(t *testing.T) {
	srv := newFakeServer()
	srv.enableUpstream = true
	h1 := newRemoteHarness(t, srv)
	commitSampleForBlobTest(t, h1)
	if rc, logs := h1.runCmd("push", "--remote=10.0.0.2:4748", "--stream=main"); rc != 0 {
		t.Fatalf("push: %v", logs)
	}
	idx, err := LoadStoreIndex(h1.fs, h1.root)
	if err != nil {
		t.Fatal(err)
	}
	st := idx.StreamsByName["main"]
	if st == nil {
		t.Fatal("fixture stream missing")
	}
	if len(srv.contentBlobs) == 0 {
		t.Fatal("push uploaded no upstream content blobs")
	}
	if len(srv.manifests[st.ID]) == 0 {
		t.Fatal("push uploaded no upstream signed manifest lines")
	}
	if len(srv.blobs) == 0 {
		t.Fatal("push stopped dual-writing legacy atom blobs")
	}

	h2 := newRemoteHarness(t, srv)
	if rc, logs := h2.runCmd("clone", "10.0.0.2:4748", "main"); rc != 0 {
		t.Fatalf("clone: %v", logs)
	}
	if _, err := h2.fs.ReadFile(ManifestLogPath(h2.root, st.ID), MaxFileReadBytes); err != nil {
		t.Fatalf("clone did not commit upstream manifest locally: %v", err)
	}
	if rc, logs := h2.runCmd("checkout", "--stream=main", "--dir=/host/out"); rc != 0 {
		t.Fatalf("checkout: %v", logs)
	}
	got, err := h2.fs.ReadFile("/host/out/go/sample.go", MaxFileReadBytes)
	if err != nil {
		t.Fatalf("read checked out source: %v", err)
	}
	if want := readCorpusFile(t, "go/sample.go"); !bytes.Equal(got, want) {
		t.Fatalf("checked out source differs: got %d bytes want %d", len(got), len(want))
	}
}

func TestRemoteUpstreamCloneRepairsOutOfOrderManifestLog(t *testing.T) {
	srv := newFakeServer()
	srv.enableUpstream = true
	h1 := newRemoteHarness(t, srv)
	commitSampleForBlobTest(t, h1)
	src := readCorpusFile(t, "go/sample.go")
	edited := bytes.Replace(src, []byte("return a + b"), []byte("return a + b + 1"), 1)
	if bytes.Equal(edited, src) {
		t.Fatal("sample corpus does not contain the pinned addition body")
	}
	if err := h1.fs.WriteFileSafe("/host/src/go/sample.go", edited); err != nil {
		t.Fatal(err)
	}
	for _, step := range [][]string{{"add", "/host/src"}, {"commit", "-m", "second"}} {
		if rc, logs := h1.runCmd(step...); rc != 0 {
			t.Fatalf("%v: %v", step, logs)
		}
	}
	if rc, logs := h1.runCmd("push", "--remote=10.0.0.2:4748", "--stream=main"); rc != 0 {
		t.Fatalf("push: %v", logs)
	}
	idx, err := LoadStoreIndex(h1.fs, h1.root)
	if err != nil {
		t.Fatal(err)
	}
	st := idx.StreamsByName["main"]
	if st == nil || len(srv.manifests[st.ID]) != 2 {
		t.Fatalf("fixture stream=%v uploaded manifests=%d", st != nil, len(srv.manifests[st.ID]))
	}
	lines := srv.manifests[st.ID]
	lines[0], lines[1] = lines[1], lines[0]

	h2 := newRemoteHarness(t, srv)
	if rc, logs := h2.runCmd("clone", "10.0.0.2:4748", "main"); rc != 0 {
		t.Fatalf("clone: %v", logs)
	}
	rawManifests, err := h2.fs.ReadFile(ManifestLogPath(h2.root, st.ID), MaxFileReadBytes)
	if err != nil {
		t.Fatal(err)
	}
	manifestLines, err := ReadJSONLLines(rawManifests)
	if err != nil {
		t.Fatal(err)
	}
	rawChanges, err := h2.fs.ReadFile("/host/FLINT/streams/"+st.ID+".jsonl", MaxFileReadBytes)
	if err != nil {
		t.Fatal(err)
	}
	changeLines, err := ReadJSONLLines(rawChanges)
	if err != nil {
		t.Fatal(err)
	}
	if len(manifestLines) != len(changeLines) || len(changeLines) != 2 {
		t.Fatalf("manifests=%d changes=%d, want 2/2", len(manifestLines), len(changeLines))
	}
	for i := range changeLines {
		chg, err := ParseChange(changeLines[i])
		if err != nil {
			t.Fatal(err)
		}
		m, err := flintstore.ParseManifestLine(manifestLines[i])
		if err != nil {
			t.Fatal(err)
		}
		if m.Change != chg.ID {
			t.Fatalf("manifest order[%d]=%s, want stream order %s", i, m.Change, chg.ID)
		}
	}
}

func TestRemoteUpstreamCloneRejectsBadSignatureAndBlobBeforeHistory(t *testing.T) {
	for _, poison := range []string{"manifest-sig", "blob-body"} {
		t.Run(poison, func(t *testing.T) {
			srv := newFakeServer()
			srv.enableUpstream = true
			h1 := newRemoteHarness(t, srv)
			commitSampleForBlobTest(t, h1)
			if rc, logs := h1.runCmd("push", "--remote=10.0.0.2:4748", "--stream=main"); rc != 0 {
				t.Fatalf("push: %v", logs)
			}
			idx, err := LoadStoreIndex(h1.fs, h1.root)
			if err != nil {
				t.Fatal(err)
			}
			st := idx.StreamsByName["main"]
			if st == nil {
				t.Fatal("fixture stream missing")
			}
			if poison == "manifest-sig" {
				line := srv.manifests[st.ID][0]
				var fields map[string]any
				if err := json.Unmarshal([]byte(line), &fields); err != nil {
					t.Fatal(err)
				}
				fields["sig"] = strings.Repeat("00", 64)
				bad, err := json.Marshal(fields)
				if err != nil {
					t.Fatal(err)
				}
				srv.manifests[st.ID][0] = string(bad)
			} else {
				for id := range srv.contentBlobs {
					srv.contentBlobs[id] = []byte("poison")
					break
				}
			}

			h2 := newRemoteHarness(t, srv)
			rc, logs := h2.runCmd("clone", "10.0.0.2:4748", "main")
			if rc == 0 {
				t.Fatalf("clone unexpectedly succeeded: %v", logs)
			}
			want := "flint: refuse sig_invalid"
			if poison == "blob-body" {
				want = "flint: refuse blob_malformed"
			}
			mustOneLog(t, logs, want)
			idx2, err := LoadStoreIndex(h2.fs, h2.root)
			if err != nil {
				t.Fatal(err)
			}
			if len(idx2.Streams) != 0 {
				t.Fatalf("invalid upstream content clone wrote %d stream records", len(idx2.Streams))
			}
		})
	}
}

func TestRemoteCloneMissingAtomBodyRefusesWithoutHistory(t *testing.T) {
	srv := newFakeServer()
	h1 := newRemoteHarness(t, srv)
	commitSampleForBlobTest(t, h1)
	if rc, logs := h1.runCmd("push", "--remote=10.0.0.2:4748", "--stream=main"); rc != 0 {
		t.Fatalf("push: %v", logs)
	}
	atoms := headAtomTableForTest(t, h1, "main")
	key, err := atomBodyKey(atoms[0])
	if err != nil {
		t.Fatal(err)
	}
	if _, ok := srv.blobs[key]; !ok {
		t.Fatalf("server lacks uploaded atom body key %s", key)
	}
	delete(srv.blobs, key)

	h2 := newRemoteHarness(t, srv)
	rc, logs := h2.runCmd("clone", "10.0.0.2:4748", "main")
	if rc == 0 {
		t.Fatalf("clone unexpectedly succeeded: %v", logs)
	}
	mustOneLog(t, logs, "flint: refuse blob_missing")
	idx, err := LoadStoreIndex(h2.fs, h2.root)
	if err != nil {
		t.Fatal(err)
	}
	if len(idx.Streams) != 0 {
		t.Fatalf("blob_missing clone wrote %d stream records", len(idx.Streams))
	}
}

func TestRemoteCloneRejectsStaleHashOnlyFallbackBeforeHistory(t *testing.T) {
	srv := newFakeServer()
	h1 := newRemoteHarness(t, srv)
	commitSampleForBlobTest(t, h1)
	if rc, logs := h1.runCmd("push", "--remote=10.0.0.2:4748", "--stream=main"); rc != 0 {
		t.Fatalf("push: %v", logs)
	}
	atoms := headAtomTableForTest(t, h1, "main")
	target := atoms[0]
	keyV2, err := atomBodyKey(target)
	if err != nil {
		t.Fatal(err)
	}
	if _, ok := srv.blobs[keyV2]; !ok {
		t.Fatalf("server lacks uploaded name-aware body key %s", keyV2)
	}
	delete(srv.blobs, keyV2)
	// The legacy key is name-insensitive. A body for a different declaration
	// must not satisfy this Atom merely because canonical hashes blank names.
	srv.blobs[target.Hash] = []byte("Wrong = 0\n")

	h2 := newRemoteHarness(t, srv)
	rc, logs := h2.runCmd("clone", "10.0.0.2:4748", "main")
	if rc == 0 {
		t.Fatalf("clone unexpectedly succeeded: %v", logs)
	}
	mustOneLog(t, logs, "flint: refuse body_mismatch")
	idx, err := LoadStoreIndex(h2.fs, h2.root)
	if err != nil {
		t.Fatal(err)
	}
	if len(idx.Streams) != 0 {
		t.Fatalf("body_mismatch clone wrote %d stream records", len(idx.Streams))
	}
	if body, err := readBlob(h2.fs, h2.root, target.Hash); err != nil || body != nil {
		t.Fatalf("rejected fallback became local first-write state body=%v err=%v", body, err)
	}
}

func TestRemotePushRejectsPoisonedFirstWriteBeforeAppend(t *testing.T) {
	srv := newFakeServer()
	h := newRemoteHarness(t, srv)
	commitSampleForBlobTest(t, h)
	atoms := headAtomTableForTest(t, h, "main")
	key, err := atomBodyKey(atoms[0])
	if err != nil {
		t.Fatal(err)
	}
	// The server lane is first-write-wins. A poisoned body already under the
	// name-aware key means the client's correct write will be ignored; push
	// must discover that by read-back validation rather than trust the ack.
	srv.blobs[key] = []byte("Wrong = 0\n")
	rc, logs := h.runCmd("push", "--remote=10.0.0.2:4748", "--stream=main")
	if rc != 1 || len(logs) != 1 || logs[0] != "flint: refuse body_mismatch go/sample.go" {
		t.Fatalf("push poisoned blob: rc=%d logs=%v", rc, logs)
	}
	if len(srv.appendBatches) != 0 {
		t.Fatalf("poisoned content published history batches=%v", srv.appendBatches)
	}
	for _, st := range srv.streams {
		if st.rec.Head != nil || len(st.lines) != 0 {
			t.Fatalf("poisoned content exposed head=%v lines=%d", st.rec.Head, len(st.lines))
		}
	}
}

func TestRemotePullMissingAtomBodyRefusesBeforeAppend(t *testing.T) {
	srv := newFakeServer()
	h1 := newRemoteHarness(t, srv)
	commitSampleForBlobTest(t, h1)
	if rc, logs := h1.runCmd("push", "--remote=10.0.0.2:4748", "--stream=main"); rc != 0 {
		t.Fatalf("initial push: %v", logs)
	}
	h2 := newRemoteHarness(t, srv)
	if rc, logs := h2.runCmd("clone", "10.0.0.2:4748", "main"); rc != 0 {
		t.Fatalf("clone: %v", logs)
	}

	// Edit one declaration body, commit it, and push the new head's blobs.
	src := readCorpusFile(t, "go/sample.go")
	edited := bytes.Replace(src, []byte("return a + b"), []byte("return a + b + 1"), 1)
	if bytes.Equal(edited, src) {
		t.Fatal("sample corpus does not contain the pinned addition body")
	}
	if err := h1.fs.WriteFileSafe("/host/src/go/sample.go", edited); err != nil {
		t.Fatal(err)
	}
	for _, step := range [][]string{{"add", "/host/src"}, {"commit", "-m", "second"}} {
		if rc, logs := h1.runCmd(step...); rc != 0 {
			t.Fatalf("%v: %v", step, logs)
		}
	}
	if rc, logs := h1.runCmd("push"); rc != 0 {
		t.Fatalf("second push: %v", logs)
	}
	atoms := headAtomTableForTest(t, h1, "main")
	var changed StoredAtom
	for _, a := range atoms {
		if a.Name == "Add" || strings.HasSuffix(a.Name, ".Add") {
			changed = a
			break
		}
	}
	if changed.ID == "" {
		t.Fatal("head table lacks add atom")
	}
	key, err := atomBodyKey(changed)
	if err != nil {
		t.Fatal(err)
	}
	if _, ok := srv.blobs[key]; !ok {
		t.Fatalf("server lacks second-version atom body key %s", key)
	}
	delete(srv.blobs, key)

	beforeLog, err := h2.fs.ReadFile("/host/FLINT/streams/"+h2StoreStreamID(t, h2, "main")+".jsonl", MaxFileReadBytes)
	if err != nil {
		t.Fatal(err)
	}
	rc, logs := h2.runCmd("pull")
	if rc == 0 {
		t.Fatalf("pull unexpectedly succeeded: %v", logs)
	}
	mustOneLog(t, logs, "flint: refuse blob_missing")
	afterLog, err := h2.fs.ReadFile("/host/FLINT/streams/"+h2StoreStreamID(t, h2, "main")+".jsonl", MaxFileReadBytes)
	if err != nil {
		t.Fatal(err)
	}
	if !bytes.Equal(beforeLog, afterLog) {
		t.Fatal("blob_missing pull appended history")
	}
}

func TestRemoteCloneUnknownBlobOpDegradesHistoryOnly(t *testing.T) {
	srv := newFakeServer()
	h1 := newRemoteHarness(t, srv)
	commitSampleForBlobTest(t, h1)
	if rc, logs := h1.runCmd("push", "--remote=10.0.0.2:4748", "--stream=main"); rc != 0 {
		t.Fatalf("initial push: %v", logs)
	}

	srv.disableBlobs = true
	srv.specRev = 3
	h2 := newRemoteHarness(t, srv)
	rc, logs := h2.runCmd("clone", "10.0.0.2:4748", "main")
	if rc != 0 {
		t.Fatalf("clone to history-only peer: rc=%d logs=%v", rc, logs)
	}
	if len(logs) != 2 ||
		logs[0] != "flint: remote spec_rev=3 content=none degraded=history-only unknown-op=blob_read" ||
		logs[1] != "flint: clone ok stream=main changes=1" {
		t.Fatalf("clone degradation logs=%v", logs)
	}
	idx, err := LoadStoreIndex(h2.fs, h2.root)
	if err != nil {
		t.Fatal(err)
	}
	if len(idx.Streams) != 1 {
		t.Fatalf("history-only clone streams=%d, want 1", len(idx.Streams))
	}
	rc, checkoutLogs := h2.runCmd("checkout", "--stream=main", "--dir=/host/out")
	if rc != 1 || len(checkoutLogs) != 1 ||
		!strings.HasPrefix(checkoutLogs[0], "flint: refuse body_missing ") {
		t.Fatalf("history-only replica materialized: rc=%d logs=%v", rc, checkoutLogs)
	}
}

func TestRemotePushHistoryOnlyServerKeepsAppendCompatibility(t *testing.T) {
	srv := newFakeServer()
	srv.disableBlobs = true
	h := newRemoteHarness(t, srv)
	commitSampleForBlobTest(t, h)
	rc, logs := h.runCmd("push", "--remote=10.0.0.2:4748", "--stream=main")
	if rc != 0 {
		t.Fatalf("push to history-only server: rc=%d logs=%v", rc, logs)
	}
	if len(logs) != 2 ||
		logs[0] != "flint: remote spec_rev=unannounced content=unannounced degraded=history-only unknown-op=blob_read" ||
		logs[1] != "flint: push ok stream=main changes=1" {
		t.Fatalf("history-only degradation logs=%v", logs)
	}
	if len(srv.blobs) != 0 {
		t.Fatalf("history-only server received %d blobs", len(srv.blobs))
	}
	if len(srv.streams) != 1 {
		t.Fatalf("push did not create the stream: %d", len(srv.streams))
	}
}

func TestRemoteSpecRevUnknownOpEvidence(t *testing.T) {
	cases := []struct {
		name    string
		specRev any
		want    string
	}{
		{"rev3 history-only", 3, "flint: remote spec_rev=3 content=none degraded=history-only unknown-op=blob_read"},
		{"rev4 upstream", 4, "flint: remote spec_rev=4 content=upstream-manifest degraded=history-only unknown-op=blob_read"},
		{"unannounced peer", nil, "flint: remote spec_rev=unannounced content=unannounced degraded=history-only unknown-op=blob_read"},
		{"non-integer spec_rev", 3.5, "flint: remote spec_rev=unannounced content=unannounced degraded=history-only unknown-op=blob_read"},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			srv := newFakeServer()
			srv.disableBlobs = true
			srv.specRev = tc.specRev
			h := newRemoteHarness(t, srv)
			commitSampleForBlobTest(t, h)
			rc, logs := h.runCmd("push", "--remote=10.0.0.2:4748", "--stream=main")
			if rc != 0 {
				t.Fatalf("push rc=%d logs=%v", rc, logs)
			}
			if len(logs) != 2 || logs[0] != tc.want || logs[1] != "flint: push ok stream=main changes=1" {
				t.Fatalf("logs=%v, want degradation %q then push ok", logs, tc.want)
			}
		})
	}
}

func TestRemoteLsRemotePrintsAnnouncedSpecRev(t *testing.T) {
	srv := newFakeServer()
	srv.specRev = 4
	h := newRemoteHarness(t, srv)
	st, lines := mkSignedStream(t, h, "main", 1)
	srv.addStream(st, lines)
	rc, logs := h.runCmd("ls-remote", "--remote=10.0.0.2:4748")
	if rc != 0 {
		t.Fatalf("ls-remote rc=%d logs=%v", rc, logs)
	}
	if len(logs) != 2 || logs[0] != "flint: remote spec_rev=4" ||
		!strings.HasPrefix(logs[1], "flint: stream main id=") {
		t.Fatalf("ls-remote logs=%v", logs)
	}
}

func h2StoreStreamID(t *testing.T, h *remoteHarness, name string) string {
	t.Helper()
	idx, err := LoadStoreIndex(h.fs, h.root)
	if err != nil {
		t.Fatal(err)
	}
	st := idx.StreamsByName[name]
	if st == nil {
		t.Fatalf("stream %s missing", name)
	}
	return st.ID
}
