package main

import (
	"bytes"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"virelai/ed25519"
	"virelai/flintstore"
	"virelai/sshlib"
	"virelai/vi"
)

// testSeed is RFC 8032 §7.1 TEST 1 (the same fixture FLINT's CLI tests pin).
func testSeed(t *testing.T) [32]byte {
	t.Helper()
	b, ok := sshlib.ParseHex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
	if !ok {
		t.Fatal("bad seed")
	}
	var seed [32]byte
	copy(seed[:], b)
	return seed
}

func signedChange(t *testing.T, seed [32]byte, c flintstore.Change) flintstore.Change {
	t.Helper()
	pub := ed25519.EdDerivePublic(seed)
	c.Author = sshlib.EncodeHex(pub[:])
	msg, err := flintstore.SigMsg(&c)
	if err != nil {
		t.Fatal(err)
	}
	sig := ed25519.EdSign(msg, seed)
	c.Sig = sshlib.EncodeHex(sig[:])
	return c
}

type memStore struct {
	fs    *flintstore.MemFS
	root  string
	lines [][]byte
}

// seedStore builds a valid ADR 0049 store with n signed linear changes.
func seedStore(t *testing.T, n int) *memStore {
	t.Helper()
	fs := flintstore.NewMemFS()
	root := "/host/FLINT"
	streamID := "0199de2d-dc00-7000-8000-00000000a010"
	if err := fs.Mkdir(root); err != nil {
		t.Fatal(err)
	}
	if err := fs.Mkdir(flintstore.StreamsDir(root)); err != nil {
		t.Fatal(err)
	}
	seed := testSeed(t)
	var parent *string
	var changes []flintstore.Change
	var lines [][]byte
	for i := 1; i <= n; i++ {
		id := fmt.Sprintf("0199de2d-dc00-7000-8000-%012d", i)
		c := signedChange(t, seed, flintstore.Change{
			ID:      id,
			Parent:  parent,
			Stream:  streamID,
			TS:      int64(1760000000000 + i),
			Message: fmt.Sprintf("pinned change %03d %s", i, strings.Repeat("x", 96)),
			Ops:     []flintstore.Op{},
		})
		changes = append(changes, c)
		line, err := flintstore.MarshalChangeLine(c)
		if err != nil {
			t.Fatal(err)
		}
		lines = append(lines, bytes.TrimSuffix(line, []byte{'\n'}))
		parent = &changes[len(changes)-1].ID
	}
	head := parent
	st := &flintstore.Stream{ID: streamID, Name: "seed", Head: head, Created: 1760000000000}
	if err := flintstore.WriteStreamRecord(fs, root, st); err != nil {
		t.Fatal(err)
	}
	var log bytes.Buffer
	for _, line := range lines {
		log.Write(line)
		log.WriteByte('\n')
	}
	if err := fs.WriteFileSafe(flintstore.StreamLogPath(root, streamID), log.Bytes()); err != nil {
		t.Fatal(err)
	}
	old := storeFS
	storeFS = fs
	t.Cleanup(func() { storeFS = old })
	return &memStore{fs: fs, root: root, lines: lines}
}

type scriptConn struct {
	chunks [][]byte
	out    bytes.Buffer
}

func (c *scriptConn) Recv(p []byte) (int, error) {
	if len(c.chunks) == 0 {
		return 0, io.EOF
	}
	chunk := c.chunks[0]
	c.chunks = c.chunks[1:]
	if len(chunk) > len(p) {
		c.chunks = append([][]byte{chunk[len(p):]}, c.chunks...)
		chunk = chunk[:len(p)]
	}
	copy(p, chunk)
	return len(chunk), nil
}

func (c *scriptConn) Send(p []byte) (int, error) {
	c.out.Write(p)
	return len(p), nil
}

func (c *scriptConn) responses(t *testing.T) []map[string]json.RawMessage {
	t.Helper()
	var out []map[string]json.RawMessage
	for _, line := range strings.Split(strings.TrimSuffix(c.out.String(), "\n"), "\n") {
		if line == "" {
			continue
		}
		var obj map[string]json.RawMessage
		if err := json.Unmarshal([]byte(line), &obj); err != nil {
			t.Fatalf("response line is not JSON: %q: %v", line, err)
		}
		out = append(out, obj)
	}
	return out
}

func strField(t *testing.T, obj map[string]json.RawMessage, name string) string {
	t.Helper()
	var s string
	if err := json.Unmarshal(obj[name], &s); err != nil {
		t.Fatalf("field %s: %v", name, err)
	}
	return s
}

func boolField(t *testing.T, obj map[string]json.RawMessage, name string) bool {
	t.Helper()
	var b bool
	if err := json.Unmarshal(obj[name], &b); err != nil {
		t.Fatalf("field %s: %v", name, err)
	}
	return b
}

// TestHelloListHeadsGolden replays the pinned upstream rev-4 transcript
// against the guest dispatcher. During the M218 transition the one deliberate
// byte difference is hello's spec_rev: upstream is 4, while the guest
// truthfully announces 1. Everything else remains byte-for-byte.
func TestHelloListHeadsGolden(t *testing.T) {
	// A store root with an empty streams/ directory.
	fs := flintstore.NewMemFS()
	root := "/host/FLINT"
	if err := fs.Mkdir(flintstore.StreamsDir(root)); err != nil {
		t.Fatal(err)
	}
	old := storeFS
	storeFS = fs
	defer func() { storeFS = old }()

	raw, err := os.ReadFile(filepath.Join("..", "flint", "testdata", "sync", "hello_list.ndjson"))
	if err != nil {
		t.Fatal(err)
	}
	var requests, responses []string
	for _, line := range strings.Split(string(raw), "\n") {
		switch {
		case strings.HasPrefix(line, "> "):
			requests = append(requests, strings.TrimPrefix(line, "> "))
		case strings.HasPrefix(line, "< "):
			responses = append(responses, strings.TrimPrefix(line, "< "))
		}
	}
	if len(responses) == 0 || !strings.Contains(responses[0], `"spec_rev":4`) {
		t.Fatal("upstream hello fixture lost its pinned spec_rev=4")
	}
	responses[0] = strings.Replace(responses[0], `"spec_rev":4`, `"spec_rev":1`, 1)
	conn := &scriptConn{chunks: [][]byte{[]byte(strings.Join(requests, "\n") + "\n")}}
	serveSession(conn, root, nil)
	want := strings.Join(responses, "\n") + "\n"
	if conn.out.String() != want {
		t.Fatalf("golden transcript mismatch:\n got: %q\nwant: %q", conn.out.String(), want)
	}
}

// TestUpstreamContentOpsGolden replays the rev-4 content transcript derived
// from the pinned upstream oracle. The guest daemon still truthfully announces
// spec_rev=1 because deposit/store_io are outside this transition card; every
// other response is byte-for-byte the upstream envelope.
func TestUpstreamContentOpsGolden(t *testing.T) {
	fs := flintstore.NewMemFS()
	root := "/host/FLINT"
	if err := fs.Mkdir(flintstore.StreamsDir(root)); err != nil {
		t.Fatal(err)
	}
	old := storeFS
	storeFS = fs
	defer func() { storeFS = old }()

	raw, err := os.ReadFile(filepath.Join("..", "flint", "testdata", "sync", "upstream_ops.ndjson"))
	if err != nil {
		t.Fatal(err)
	}
	var requests, responses []string
	for _, line := range strings.Split(string(raw), "\n") {
		switch {
		case strings.HasPrefix(line, "> "):
			requests = append(requests, strings.TrimPrefix(line, "> "))
		case strings.HasPrefix(line, "< "):
			responses = append(responses, strings.TrimPrefix(line, "< "))
		}
	}
	if len(responses) == 0 || !strings.Contains(responses[0], `"spec_rev":4`) {
		t.Fatal("upstream content fixture lost its pinned spec_rev=4")
	}
	responses[0] = strings.Replace(responses[0], `"spec_rev":4`, `"spec_rev":1`, 1)
	conn := &scriptConn{chunks: [][]byte{[]byte(strings.Join(requests, "\n") + "\n")}}
	serveSession(conn, root, nil)
	want := strings.Join(responses, "\n") + "\n"
	if conn.out.String() != want {
		t.Fatalf("upstream content golden mismatch:\n got: %q\nwant: %q", conn.out.String(), want)
	}
}

// TestReadRawBytesAndPagination proves a seeded store is served as the
// original raw Change line bytes (never a re-serialized Change) and that the
// default 256 / maximum-1024 pagination and `more` flag are exact.
func TestReadRawBytesAndPagination(t *testing.T) {
	st := seedStore(t, 300)
	streamID := "0199de2d-dc00-7000-8000-00000000a010"

	read := func(request string) map[string]json.RawMessage {
		conn := &scriptConn{chunks: [][]byte{[]byte(request + "\n")}}
		serveSession(conn, st.root, nil)
		resps := conn.responses(t)
		if len(resps) != 1 {
			t.Fatalf("want 1 response, got %d", len(resps))
		}
		return resps[0]
	}

	page := read(`{"op":"read","seq":41,"stream":"` + streamID + `"}`)
	if !boolField(t, page, "ok") {
		t.Fatalf("read refused: %s", page["refuse"])
	}
	var changes []string
	if err := json.Unmarshal(page["changes"], &changes); err != nil {
		t.Fatal(err)
	}
	if len(changes) != flintstore.DefaultReadLimit {
		t.Fatalf("default page = %d changes, want %d", len(changes), flintstore.DefaultReadLimit)
	}
	if !boolField(t, page, "more") {
		t.Fatal("expected more=true on the first default page")
	}
	for i, got := range changes {
		if got != string(st.lines[i]) {
			t.Fatalf("change %d raw bytes mismatch:\n got: %s\nwant: %s", i, got, st.lines[i])
		}
	}
	var seq uint64
	if err := json.Unmarshal(page["seq"], &seq); err != nil || seq != 41 {
		t.Fatalf("seq echo = %v (%v), want 41", seq, err)
	}
	var head string
	if err := json.Unmarshal(page["head"], &head); err != nil || head != fmt.Sprintf("0199de2d-dc00-7000-8000-%012d", 300) {
		t.Fatalf("head = %q, want last change", head)
	}

	rest := read(`{"op":"read","seq":42,"stream":"` + streamID + `","after":"0199de2d-dc00-7000-8000-` +
		fmt.Sprintf("%012d", 256) + `","limit":1024}`)
	if err := json.Unmarshal(rest["changes"], &changes); err != nil {
		t.Fatal(err)
	}
	if len(changes) != 44 || boolField(t, rest, "more") {
		t.Fatalf("after-256 page = %d changes more=%v, want 44/false", len(changes), boolField(t, rest, "more"))
	}
	if changes[0] != string(st.lines[256]) {
		t.Fatalf("after-256 first raw line mismatch")
	}

	// A limit above the maximum clamps to 1024 rather than refusing.
	clamped := read(`{"op":"read","seq":43,"stream":"` + streamID + `","limit":5000}`)
	if err := json.Unmarshal(clamped["changes"], &changes); err != nil {
		t.Fatal(err)
	}
	if len(changes) != 300 || boolField(t, clamped, "more") {
		t.Fatalf("clamped page = %d more=%v, want 300/false", len(changes), boolField(t, clamped, "more"))
	}
}

// TestFramingFragmentedCoalescedLarge exercises partial-line accumulation,
// two requests coalesced into one receive, and requests/responses larger than
// one 1460-byte TCP segment.
func TestFramingFragmentedCoalescedLarge(t *testing.T) {
	st := seedStore(t, 300)
	streamID := "0199de2d-dc00-7000-8000-00000000a010"

	hello := `{"op":"hello","seq":1,"proto":"FLINT-SYNC/1"}`
	list := `{"op":"list","seq":2}`
	read := `{"op":"read","seq":3,"stream":"` + streamID + `"}`
	// Split hello mid-line, coalesce its tail with hello's newline + list, and
	// split the read request into 7-byte fragments.
	var chunks [][]byte
	chunks = append(chunks, []byte(hello[:9]))
	chunks = append(chunks, []byte(hello[9:]+"\n"+list+"\n"))
	for i := 0; i < len(read); i += 7 {
		end := i + 7
		if end > len(read) {
			end = len(read)
		}
		chunks = append(chunks, []byte(read[i:end]))
	}
	chunks = append(chunks, []byte("\n"))

	conn := &scriptConn{chunks: chunks}
	serveSession(conn, st.root, nil)
	resps := conn.responses(t)
	if len(resps) != 3 {
		t.Fatalf("want 3 responses, got %d: %q", len(resps), conn.out.String())
	}
	for i, want := range []uint64{1, 2, 3} {
		var seq uint64
		if err := json.Unmarshal(resps[i]["seq"], &seq); err != nil || seq != want {
			t.Fatalf("response %d seq=%d want %d", i, seq, want)
		}
		if !boolField(t, resps[i], "ok") {
			t.Fatalf("response %d refused: %s", i, resps[i]["refuse"])
		}
	}
	if len(conn.out.String()) <= 1460 {
		t.Fatalf("read response did not exceed one TCP segment: %d bytes", len(conn.out.String()))
	}
	var pageChanges []string
	if err := json.Unmarshal(resps[2]["changes"], &pageChanges); err != nil {
		t.Fatal(err)
	}
	if len(pageChanges) == 0 || pageChanges[0] != string(st.lines[0]) {
		t.Fatal("large response lost the first raw Change line")
	}
	// Every emitted response line is complete and newline-terminated.
	if !bytes.HasSuffix(conn.out.Bytes(), []byte("\n")) {
		t.Fatal("response stream did not end on a line boundary")
	}

	// CRLF framing is accepted and stripped once.
	crlf := &scriptConn{chunks: [][]byte{[]byte(hello + "\r\n")}}
	serveSession(crlf, st.root, nil)
	if got := crlf.responses(t); len(got) != 1 || !boolField(t, got[0], "ok") {
		t.Fatalf("CRLF hello: %q", crlf.out.String())
	}
}

// TestReadRefusals covers the named refusals the read half owes.
func TestReadRefusals(t *testing.T) {
	st := seedStore(t, 3)
	streamID := "0199de2d-dc00-7000-8000-00000000a010"
	cases := []struct {
		name string
		line string
		code string
	}{
		{"missing stream", `{"op":"read","seq":1}`, "usage"},
		{"empty stream", `{"op":"read","seq":1,"stream":""}`, "usage"},
		{"unknown stream", `{"op":"read","seq":1,"stream":"0199de2d-dc00-7000-8000-00000000ffff"}`, "stream_missing"},
		{"unknown after", `{"op":"read","seq":1,"stream":"` + streamID + `","after":"0199de2d-dc00-7000-8000-00000000ffff"}`, "change_missing"},
		{"bad limit", `{"op":"read","seq":1,"stream":"` + streamID + `","limit":0}`, "usage"},
		{"bad after type", `{"op":"read","seq":1,"stream":"` + streamID + `","after":7}`, "usage"},
		{"proto mismatch", `{"op":"hello","seq":1,"proto":"FLINT-SYNC/2"}`, "proto_version"},
		{"missing proto", `{"op":"hello","seq":1}`, "proto_version"},
		{"missing seq", `{"op":"list"}`, "usage"},
		{"negative seq", `{"op":"list","seq":-1}`, "usage"},
		{"malformed json", `{"op":`, "usage"},
		{"unknown op", `{"op":"frobnicate","seq":1}`, "usage"},
		{"open missing", `{"op":"open","seq":1,"stream":"nope"}`, "stream_missing"},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			resp, closeAfter := handleLine([]byte(tc.line), st.root, nil)
			if closeAfter {
				t.Fatal("ordinary refusal must not close the session")
			}
			var obj map[string]json.RawMessage
			if err := json.Unmarshal(resp, &obj); err != nil {
				t.Fatalf("refusal is not JSON: %s", resp)
			}
			if boolField(t, obj, "ok") {
				t.Fatalf("want refusal, got ok: %s", resp)
			}
			if got := strField(t, obj, "refuse"); got != tc.code {
				t.Fatalf("refuse = %q, want %q (%s)", got, tc.code, resp)
			}
		})
	}

	// An over-4-MiB request line answers store_too_large with seq 0 and closes.
	big := bytes.Repeat([]byte{'x'}, flintstore.MaxLineBytes+1)
	resp, closeAfter := handleLine(big, st.root, nil)
	if !closeAfter {
		t.Fatal("over-bound line must close the session")
	}
	var obj map[string]json.RawMessage
	if err := json.Unmarshal(resp, &obj); err != nil {
		t.Fatal(err)
	}
	if got := strField(t, obj, "refuse"); got != "store_too_large" {
		t.Fatalf("refuse = %q, want store_too_large", got)
	}
	var seq uint64
	if err := json.Unmarshal(obj["seq"], &seq); err != nil || seq != 0 {
		t.Fatalf("over-bound seq = %v, want 0", seq)
	}

	// serveSession enforces the same bound while accumulating without a newline.
	conn := &scriptConn{chunks: [][]byte{big}}
	serveSession(conn, st.root, nil)
	if !bytes.Contains(conn.out.Bytes(), []byte(`"store_too_large"`)) {
		t.Fatalf("accumulation bound did not refuse: %q", conn.out.String())
	}
}

// serveWithCfg runs one scripted connection through a configured session.
func serveWithCfg(cfg sessionConfig, requests ...string) *scriptConn {
	conn := &scriptConn{chunks: [][]byte{[]byte(strings.Join(requests, "\n") + "\n")}}
	serveSessionConfig(conn, cfg, nil)
	return conn
}

func lineString(t *testing.T, c flintstore.Change) string {
	t.Helper()
	b, err := flintstore.MarshalChangeLine(c)
	if err != nil {
		t.Fatal(err)
	}
	return string(bytes.TrimSuffix(b, []byte{'\n'}))
}

func changeLineJSON(t *testing.T, c flintstore.Change) string {
	t.Helper()
	return string(mustJSON(t, lineString(t, c)))
}

func mustJSON(t *testing.T, s string) []byte {
	t.Helper()
	b, err := json.Marshal(s)
	if err != nil {
		t.Fatal(err)
	}
	return b
}

// TestCreateAndAppendWire proves the daemon's write half over its real wire
// shapes: create validates and refuses collisions, append publishes one
// batch and returns its head, stale_head wins over an invalid batch, and
// rejected batches leave log bytes and the record head unchanged.
func TestCreateAndAppendWire(t *testing.T) {
	st := seedStore(t, 2)
	streamID := "0199de2d-dc00-7000-8000-00000000a010"
	newID := "0199de2d-dc00-7000-8000-00000000d010"
	seed := testSeed(t)

	// create: a fresh stream writes the record only.
	rec := `{"id":"` + newID + `","name":"wire","head":null,"created":1760000000000,"forked_from":null}`
	conn := serveWithCfg(sessionConfig{root: st.root},
		`{"op":"create","seq":1,"record":`+rec+`}`,
		`{"op":"create","seq":2,"record":`+rec+`}`,
		`{"op":"create","seq":3,"record":`+`{"id":"`+newID+`","name":"Bad_Name","head":null,"created":1,"forked_from":null}`+`}`,
	)
	resps := conn.responses(t)
	if len(resps) != 3 {
		t.Fatalf("create responses = %d", len(resps))
	}
	if !boolField(t, resps[0], "ok") {
		t.Fatalf("create refused: %s", resps[0]["refuse"])
	}
	if got := strField(t, resps[1], "refuse"); got != "stream_exists" {
		t.Fatalf("duplicate create = %q, want stream_exists", got)
	}
	if got := strField(t, resps[2], "refuse"); got != "stream_malformed" {
		t.Fatalf("malformed create = %q, want stream_malformed", got)
	}
	if !st.fs.Exists(flintstore.StreamRecordPath(st.root, newID)) {
		t.Fatal("create did not write the new stream record")
	}
	if st.fs.Exists(flintstore.StreamLogPath(st.root, newID)) {
		t.Fatal("create must leave the .jsonl to the first append")
	}

	mk := func(id string, parent *string, msg string) flintstore.Change {
		return signedChange(t, seed, flintstore.Change{
			ID: id, Parent: parent, Stream: newID, TS: 1760000001000,
			Message: msg, Ops: []flintstore.Op{},
		})
	}
	first := mk("0199de2d-dc00-7000-8000-00000000d101", nil, "first wire change")
	second := mk("0199de2d-dc00-7000-8000-00000000d102", &first.ID, "second wire change")

	// Valid append through the wire, then a stale-head append carrying a
	// malformed line: stale_head must come before change_malformed.
	validReq := `{"op":"append","seq":10,"stream":"` + newID +
		`","expected_head":null,"changes":[` + changeLineJSON(t, first) + `]}`
	staleReq := `{"op":"append","seq":11,"stream":"` + newID +
		`","expected_head":null,"changes":["{"]}`
	conn = serveWithCfg(sessionConfig{root: st.root}, validReq, staleReq)
	resps = conn.responses(t)
	if !boolField(t, resps[0], "ok") {
		t.Fatalf("append refused: %s", resps[0]["refuse"])
	}
	if got := strField(t, resps[0], "head"); got != first.ID {
		t.Fatalf("append head = %q, want %q", got, first.ID)
	}
	if got := strField(t, resps[1], "refuse"); got != "stale_head" {
		t.Fatalf("stale append = %q, want stale_head", got)
	}

	logBefore, _ := st.fs.ReadFile(flintstore.StreamLogPath(st.root, newID), flintstore.MaxFileReadBytes)
	if string(logBefore) != lineString(t, first)+"\n" {
		t.Fatalf("append log bytes = %q", logBefore)
	}

	// A batch whose second line has a bad signature appends nothing.
	bad := signedChange(t, seed, flintstore.Change{
		ID: "0199de2d-dc00-7000-8000-00000000d103", Parent: &second.ID,
		Stream: newID, TS: 1760000002000, Message: "bad signature",
		Ops: []flintstore.Op{},
	})
	lastChar := bad.Sig[len(bad.Sig)-1]
	if lastChar == '0' {
		bad.Sig = bad.Sig[:len(bad.Sig)-1] + "1"
	} else {
		bad.Sig = bad.Sig[:len(bad.Sig)-1] + "0"
	}
	badBatch := `{"op":"append","seq":12,"stream":"` + newID +
		`","expected_head":"` + first.ID + `","changes":[` + changeLineJSON(t, second) + `,` + changeLineJSON(t, bad) + `]}`
	badMsg := signedChange(t, seed, flintstore.Change{
		ID: "0199de2d-dc00-7000-8000-00000000d104", Parent: &first.ID,
		Stream: newID, TS: 1760000002000, Message: strings.Repeat("x", 513),
		Ops: []flintstore.Op{},
	})
	msgReq := `{"op":"append","seq":13,"stream":"` + newID +
		`","expected_head":"` + first.ID + `","changes":[` + changeLineJSON(t, badMsg) + `]}`
	conn = serveWithCfg(sessionConfig{root: st.root}, badBatch, msgReq)
	resps = conn.responses(t)
	if got := strField(t, resps[0], "refuse"); got != "sig_invalid" {
		t.Fatalf("bad batch = %q, want sig_invalid", got)
	}
	if got := strField(t, resps[1], "refuse"); got != "message_invalid" {
		t.Fatalf("long message = %q, want message_invalid", got)
	}
	logAfter, _ := st.fs.ReadFile(flintstore.StreamLogPath(st.root, newID), flintstore.MaxFileReadBytes)
	if !bytes.Equal(logBefore, logAfter) {
		t.Fatal("a rejected batch changed the log")
	}
	recBytes, _ := st.fs.ReadFile(flintstore.StreamRecordPath(st.root, newID), flintstore.MaxFileReadBytes)
	if !bytes.Contains(recBytes, []byte(first.ID)) {
		t.Fatalf("rejected batches moved the record head: %s", recBytes)
	}

	// Existing stream + stale head refuses before touching the batch.
	staleExisting := `{"op":"append","seq":14,"stream":"` + streamID +
		`","expected_head":"0199de2d-dc00-7000-8000-000000000001","changes":["{"]}`
	conn = serveWithCfg(sessionConfig{root: st.root}, staleExisting)
	resps = conn.responses(t)
	if got := strField(t, resps[0], "refuse"); got != "stale_head" {
		t.Fatalf("seeded stale head = %q, want stale_head", got)
	}

	// A non-array changes field is a usage error, not an empty batch.
	conn = serveWithCfg(sessionConfig{root: st.root},
		`{"op":"append","seq":20,"stream":"`+newID+`","expected_head":null,"changes":null}`)
	if got := conn.responses(t); len(got) != 1 || strField(t, got[0], "refuse") != "usage" {
		t.Fatalf("null changes: %q", conn.out.String())
	}
}

// TestBlobWireRoundTripAndRefusals pins the M215c blob verbs: exact body
// round-trip, first-write-wins idempotence, named malformed/missing/oversize
// refusals, and the lane-count bound.
func TestBlobWireRoundTripAndRefusals(t *testing.T) {
	st := seedStore(t, 1)
	key := strings.Repeat("ab", 32)
	body := []byte("package sample\n\nfunc Add(a, b int) int {\n\treturn a + b\n}\n")
	hexBody := hex.EncodeToString(body)

	write := `{"op":"blob_write","seq":1,"key":"` + key + `","hex":"` + hexBody + `"}`
	read := `{"op":"blob_read","seq":2,"key":"` + key + `"}`
	conn := serveWithCfg(sessionConfig{root: st.root}, write, read)
	resps := conn.responses(t)
	if !boolField(t, resps[0], "ok") {
		t.Fatalf("blob_write refused: %s", resps[0]["refuse"])
	}
	if got := strField(t, resps[1], "hex"); got != hexBody {
		t.Fatalf("blob_read hex mismatch:\n got: %q\nwant: %q", got, hexBody)
	}
	stored, err := st.fs.ReadFile(flintstore.BlobPath(st.root, key), flintstore.MaxFileReadBytes)
	if err != nil || !bytes.Equal(stored, body) {
		t.Fatalf("stored body err=%v bytes=%q", err, stored)
	}

	// Rewriting the key is idempotent and first-write-wins because the key
	// names canonical identity, not the body's byte digest.
	replacement := hex.EncodeToString([]byte("canonical-equivalent replacement"))
	overwrite := `{"op":"blob_write","seq":3,"key":"` + key + `","hex":"` + replacement + `"}`
	reread := `{"op":"blob_read","seq":4,"key":"` + key + `"}`
	conn = serveWithCfg(sessionConfig{root: st.root}, overwrite, reread)
	resps = conn.responses(t)
	if !boolField(t, resps[0], "ok") || strField(t, resps[1], "hex") != hexBody {
		t.Fatalf("first-write-wins mismatch: %s", conn.out.String())
	}

	cases := []struct {
		name string
		line string
		want string
	}{
		{"read missing", `{"op":"blob_read","seq":10,"key":"` + strings.Repeat("cd", 32) + `"}`, "blob_missing"},
		{"read short key", `{"op":"blob_read","seq":11,"key":"abcd"}`, "blob_malformed"},
		{"write uppercase key", `{"op":"blob_write","seq":12,"key":"` + strings.Repeat("AB", 32) + `","hex":"00"}`, "blob_malformed"},
		{"write odd hex", `{"op":"blob_write","seq":13,"key":"` + strings.Repeat("ef", 32) + `","hex":"0"}`, "blob_malformed"},
		{"write uppercase hex", `{"op":"blob_write","seq":14,"key":"` + strings.Repeat("ef", 32) + `","hex":"AA"}`, "blob_malformed"},
		{"write missing hex", `{"op":"blob_write","seq":15,"key":"` + strings.Repeat("ef", 32) + `"}`, "usage"},
		{"write empty body", `{"op":"blob_write","seq":16,"key":"` + strings.Repeat("ef", 32) + `","hex":""}`, "blob_malformed"},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			resp, closeAfter := handleLine([]byte(tc.line), st.root, nil)
			if closeAfter {
				t.Fatal("blob refusal closed the session")
			}
			var obj map[string]json.RawMessage
			if err := json.Unmarshal(resp, &obj); err != nil {
				t.Fatal(err)
			}
			if got := strField(t, obj, "refuse"); got != tc.want {
				t.Fatalf("refuse=%q want %q (%s)", got, tc.want, resp)
			}
		})
	}

	// One byte over the decoded wire cap is named before storage.
	bigKey := strings.Repeat("01", 32)
	bigHex := hex.EncodeToString(bytes.Repeat([]byte{'x'}, flintstore.MaxBlobWireBytes+1))
	big := `{"op":"blob_write","seq":20,"key":"` + bigKey + `","hex":"` + bigHex + `"}`
	resp, _ := handleLine([]byte(big), st.root, nil)
	var obj map[string]json.RawMessage
	if err := json.Unmarshal(resp, &obj); err != nil {
		t.Fatal(err)
	}
	if got := strField(t, obj, "refuse"); got != "blob_too_large" {
		t.Fatalf("oversize write refuse=%q want blob_too_large", got)
	}
	if st.fs.Exists(flintstore.BlobPath(st.root, bigKey)) {
		t.Fatal("oversize write stored its key")
	}

	// The lane's 4096-entry bound still applies to a fresh key.
	if err := flintstore.WriteBlobCount(st.fs, st.root, flintstore.MaxBlobEntries); err != nil {
		t.Fatal(err)
	}
	full := `{"op":"blob_write","seq":21,"key":"` + strings.Repeat("02", 32) + `","hex":"00"}`
	resp, _ = handleLine([]byte(full), st.root, nil)
	if err := json.Unmarshal(resp, &obj); err != nil {
		t.Fatal(err)
	}
	if got := strField(t, obj, "refuse"); got != "store_too_large" {
		t.Fatalf("full lane refuse=%q want store_too_large", got)
	}
}

// TestBlobVerbsRespectAuth proves blob bodies are inside the same connection
// authentication posture as history verbs.
func TestBlobVerbsRespectAuth(t *testing.T) {
	st := seedStore(t, 1)
	key := testSeed(t)
	oldRandom := randomFn
	t.Cleanup(func() { randomFn = oldRandom })
	randomFn = func(b []byte) error {
		for i := range b {
			b[i] = byte(i)
		}
		return nil
	}
	cfg := sessionConfig{root: st.root, authKey: &key}
	blobKey := strings.Repeat("ab", 32)
	conn := serveWithCfg(cfg,
		`{"op":"hello","seq":1,"proto":"FLINT-SYNC/1"}`,
		`{"op":"blob_read","seq":2,"key":"`+blobKey+`"}`,
		`{"op":"blob_write","seq":3,"key":"`+blobKey+`","hex":"00"}`,
	)
	resps := conn.responses(t)
	for i, want := range []string{"auth_required", "auth_required"} {
		if got := strField(t, resps[i+1], "refuse"); got != want {
			t.Fatalf("protected blob response %d=%q want %q", i+1, got, want)
		}
	}
}

// TestAuthChallengeGoldenAndGating pins the successful-nonce hello the host
// oracle emits under --auth-key: hello stays ok and carries a 16-byte hex
// challenge, protected verbs refuse auth_required until auth answers it, a
// wrong answer refuses auth_failed and closes the session.
func TestAuthChallengeGoldenAndGating(t *testing.T) {
	st := seedStore(t, 1)
	key := testSeed(t)
	oldRandom := randomFn
	t.Cleanup(func() { randomFn = oldRandom })
	randomFn = func(b []byte) error {
		for i := range b {
			b[i] = byte(i)
		}
		return nil
	}
	cfg := sessionConfig{root: st.root, authKey: &key}

	hello := `{"op":"hello","seq":1,"proto":"FLINT-SYNC/1"}`
	conn := serveWithCfg(cfg, hello, `{"op":"list","seq":2}`)
	resps := conn.responses(t)
	wantHello := `{"seq":1,"ok":true,"proto":"FLINT-SYNC/1","server":"flintd","nonce":"000102030405060708090a0b0c0d0e0f","spec_rev":1}`
	if lines := strings.Split(strings.TrimSuffix(conn.out.String(), "\n"), "\n"); lines[0] != wantHello {
		t.Fatalf("hello golden mismatch:\n got: %s\nwant: %s", lines[0], wantHello)
	}
	if got := strField(t, resps[1], "refuse"); got != "auth_required" {
		t.Fatalf("list before auth = %q, want auth_required", got)
	}

	// A wrong HMAC refuses auth_failed and closes: the session emits no
	// answer for a following request.
	wrong := serveWithCfg(cfg, hello,
		`{"op":"auth","seq":2,"nonce":"000102030405060708090a0b0c0d0e0f","hmac":"`+strings.Repeat("00", 32)+`"}`,
		`{"op":"list","seq":3}`)
	resps = wrong.responses(t)
	if len(resps) != 2 {
		t.Fatalf("auth_failed session answered %d requests, want 2 (close after refusal)", len(resps))
	}
	if got := strField(t, resps[1], "refuse"); got != "auth_failed" {
		t.Fatalf("wrong hmac = %q, want auth_failed", got)
	}

	// auth before hello also fails closed by name.
	early := serveWithCfg(cfg,
		`{"op":"auth","seq":1,"nonce":"000102030405060708090a0b0c0d0e0f","hmac":"`+strings.Repeat("00", 32)+`"}`)
	if got := early.responses(t); len(got) != 1 || strField(t, got[0], "refuse") != "auth_failed" {
		t.Fatalf("auth before hello: %q", early.out.String())
	}

	// The correct HMAC admits the session; a later hello resets it.
	var nonce [16]byte
	for i := range nonce {
		nonce[i] = byte(i)
	}
	hmac := computeAuthHMAC(&key, nonce)
	good := serveWithCfg(cfg,
		`{"op":"hello","seq":1,"proto":"FLINT-SYNC/1"}`,
		`{"op":"auth","seq":2,"nonce":"000102030405060708090a0b0c0d0e0f","hmac":"`+hmac+`"}`,
		`{"op":"list","seq":3}`,
		`{"op":"hello","seq":4,"proto":"FLINT-SYNC/1"}`,
		`{"op":"heads","seq":5}`,
	)
	resps = good.responses(t)
	if !boolField(t, resps[1], "ok") || !boolField(t, resps[2], "ok") {
		t.Fatalf("authenticated session refused: %s / %s", resps[1], resps[2])
	}
	if got := strField(t, resps[4], "refuse"); got != "auth_required" {
		t.Fatalf("hello did not reset auth: %q", got)
	}
}

// TestAuthorGateIsIndependent proves --allow-author is an admission check
// distinct from authentication and signature verification.
func TestAuthorGateIsIndependent(t *testing.T) {
	st := seedStore(t, 1)
	streamID := "0199de2d-dc00-7000-8000-00000000a010"
	seed := testSeed(t)
	var other [32]byte
	for i := range other {
		other[i] = 0x22
	}
	allowedAuthor := signedChange(t, seed, flintstore.Change{
		ID: "0199de2d-dc00-7000-8000-0000000000aa", Stream: streamID,
		TS: 1, Message: "author", Ops: []flintstore.Op{},
	}).Author
	cfg := sessionConfig{root: st.root, allowAuthors: map[string]bool{allowedAuthor: true}}

	head := "0199de2d-dc00-7000-8000-000000000001"
	allowed := signedChange(t, seed, flintstore.Change{
		ID: "0199de2d-dc00-7000-8000-0000000000b1", Parent: &head,
		Stream: streamID, TS: 1760000001000, Message: "allowed", Ops: []flintstore.Op{},
	})
	foreign := signedChange(t, other, flintstore.Change{
		ID: "0199de2d-dc00-7000-8000-0000000000b2", Parent: &head,
		Stream: streamID, TS: 1760000001000, Message: "foreign", Ops: []flintstore.Op{},
	})
	req := func(seq int, c flintstore.Change) string {
		return `{"op":"append","seq":` + fmt.Sprint(seq) + `,"stream":"` + streamID +
			`","expected_head":"` + head + `","changes":[` + changeLineJSON(t, c) + `]}`
	}
	conn := serveWithCfg(cfg, req(1, foreign), req(2, allowed))
	resps := conn.responses(t)
	if got := strField(t, resps[0], "refuse"); got != "author_not_allowed" {
		t.Fatalf("foreign author = %q, want author_not_allowed", got)
	}
	if !boolField(t, resps[1], "ok") {
		t.Fatalf("allowed author refused: %s", resps[1]["refuse"])
	}

	head2 := allowed.ID
	foreignBad := signedChange(t, other, flintstore.Change{
		ID: "0199de2d-dc00-7000-8000-0000000000b3", Parent: &head2,
		Stream: streamID, TS: 1760000002000, Message: "foreign bad sig",
		Ops: []flintstore.Op{},
	})
	last := foreignBad.Sig[len(foreignBad.Sig)-1]
	if last == '0' {
		foreignBad.Sig = foreignBad.Sig[:len(foreignBad.Sig)-1] + "1"
	} else {
		foreignBad.Sig = foreignBad.Sig[:len(foreignBad.Sig)-1] + "0"
	}
	badReq := `{"op":"append","seq":3,"stream":"` + streamID +
		`","expected_head":"` + head2 + `","changes":[` + changeLineJSON(t, foreignBad) + `]}`
	conn = serveWithCfg(cfg, badReq)
	if got := conn.responses(t); len(got) != 1 || strField(t, got[0], "refuse") != "sig_invalid" {
		t.Fatalf("bad signature under allowlist: %q", conn.out.String())
	}
}

// TestAuthConfigFiles proves the key/allowlist file formats §3.2 names.
func TestAuthConfigFiles(t *testing.T) {
	fs := flintstore.NewMemFS()
	keyHex := strings.Repeat("ab", 32)
	if err := fs.WriteFileSafe("/host/auth.key", []byte(keyHex+"\n")); err != nil {
		t.Fatal(err)
	}
	key, err := loadAuthKeyFile(fs, "/host/auth.key")
	if err != nil {
		t.Fatalf("load key: %v", err)
	}
	if got := sshlib.EncodeHex(key[:]); got != keyHex {
		t.Fatalf("key = %s, want %s", got, keyHex)
	}
	for name, body := range map[string]string{
		"short":     "ab\n",
		"uppercase": strings.Repeat("AB", 32) + "\n",
		"garbage":   "not hex\n",
	} {
		if err := fs.WriteFileSafe("/host/"+name+".key", []byte(body)); err != nil {
			t.Fatal(err)
		}
		if _, err := loadAuthKeyFile(fs, "/host/"+name+".key"); flintstore.RefusalName(err) != "secret_malformed" {
			t.Fatalf("%s key: want secret_malformed, got %v", name, err)
		}
	}
	if _, err := loadAuthKeyFile(fs, "/host/missing.key"); flintstore.RefusalName(err) != "secret_malformed" {
		t.Fatalf("missing key: want secret_malformed, got %v", err)
	} else if !strings.Contains(err.Error(), "/host/missing.key") {
		t.Fatalf("missing key detail lost the path: %v", err)
	} else if refusalDetail(err) == "malformed" {
		t.Fatalf("missing key refusalDetail fell back to malformed")
	}

	author := strings.Repeat("cd", 32)
	if err := fs.WriteFileSafe("/host/authors.txt", []byte("# trusted\n\n  "+author+"  \n")); err != nil {
		t.Fatal(err)
	}
	authors, err := loadAllowAuthorFile(fs, "/host/authors.txt")
	if err != nil {
		t.Fatalf("load allowlist: %v", err)
	}
	if len(authors) != 1 || !authors[author] {
		t.Fatalf("allowlist = %v", authors)
	}
	if err := fs.WriteFileSafe("/host/bad-authors.txt", []byte(author+"\nzz\n")); err != nil {
		t.Fatal(err)
	}
	if _, err := loadAllowAuthorFile(fs, "/host/bad-authors.txt"); flintstore.RefusalName(err) != "secret_malformed" {
		t.Fatalf("bad allowlist: want secret_malformed, got %v", err)
	}
}

// TestParseArgsWriteFlags proves the daemon accepts the write gates and the
// advertisement name in both spellings, and still refuses empty values.
func TestParseArgsWriteFlags(t *testing.T) {
	cfg, err := parseArgs([]string{"--store=/host/FLINT", "--port", "4750",
		"--advertise", "hubflint",
		"--auth-key=/host/auth.key", "--allow-author", "/host/authors.txt"})
	if err != nil {
		t.Fatalf("parseArgs: %v", err)
	}
	if cfg.store != "/host/FLINT" || cfg.port != 4750 ||
		cfg.advertise != "hubflint" ||
		cfg.authKeyPath != "/host/auth.key" || cfg.allowAuthorPath != "/host/authors.txt" {
		t.Fatalf("cfg = %+v", cfg)
	}
	cfg, err = parseArgs([]string{"--advertise=hubflint"})
	if err != nil || cfg.advertise != "hubflint" {
		t.Fatalf("--advertise= form: cfg=%+v err=%v", cfg, err)
	}
	if _, err := parseArgs([]string{"--advertise="}); flintstore.RefusalName(err) != "usage" {
		t.Fatalf("empty advertise: want usage, got %v", err)
	}
	if _, err := parseArgs([]string{"--advertise"}); flintstore.RefusalName(err) != "usage" {
		t.Fatalf("dangling advertise: want usage, got %v", err)
	}
	if _, err := parseArgs([]string{"--auth-key="}); flintstore.RefusalName(err) != "usage" {
		t.Fatalf("empty auth path: want usage, got %v", err)
	}
}

// TestParseArgsIdleExit bounds the optional CLI-phase lifetime. The
// default must stay zero (a persistent supervised service).
func TestParseArgsIdleExit(t *testing.T) {
	cfg, err := parseArgs(nil)
	if err != nil || cfg.idleExitS != 0 {
		t.Fatalf("default idle-exit = %d, err=%v; want persistent 0", cfg.idleExitS, err)
	}
	cfg, err = parseArgs([]string{"--idle-exit=30"})
	if err != nil || cfg.idleExitS != 30 {
		t.Fatalf("--idle-exit=30: cfg=%+v err=%v", cfg, err)
	}
	cfg, err = parseArgs([]string{"--idle-exit", "3600"})
	if err != nil || cfg.idleExitS != 3600 {
		t.Fatalf("--idle-exit 3600: cfg=%+v err=%v", cfg, err)
	}
	for _, bad := range []string{"--idle-exit=0", "--idle-exit=3601",
		"--idle-exit=", "--idle-exit=2s", "--idle-exit"} {
		if _, err := parseArgs([]string{bad}); flintstore.RefusalName(err) != "usage" {
			t.Fatalf("%s: want usage, got %v", bad, err)
		}
	}
}

// TestAcceptPlanProvesSupervisedLifetime is the daemon's supervision
// contract: bounded accept-wait expiry never ends the service; a
// configured --idle-exit ends it cleanly after that idle span; any
// other listener error is terminal.
func TestAcceptPlanProvesSupervisedLifetime(t *testing.T) {
	const sec = int64(1000 * 1000 * 1000)
	last := int64(5 * sec)
	// A routine 30 s wait expiry keeps the listener live.
	if retry, exit := acceptPlan(vi.ErrConnTimeout, 0, last+30*sec, last); !retry || exit {
		t.Fatalf("timeout with persistent default: retry=%v exit=%v", retry, exit)
	}
	// The optional phase bound exits only once the whole idle span elapsed.
	if retry, exit := acceptPlan(vi.ErrConnTimeout, 30, last+29*sec, last); !retry || exit {
		t.Fatalf("idle-exit before bound: retry=%v exit=%v", retry, exit)
	}
	if retry, exit := acceptPlan(vi.ErrConnTimeout, 30, last+30*sec, last); retry || !exit {
		t.Fatalf("idle-exit at bound: retry=%v exit=%v", retry, exit)
	}
	// A served connection resets the idle clock (the caller passes the new
	// lastActive), so a busy phase is not cut short.
	if retry, exit := acceptPlan(vi.ErrConnTimeout, 30, last+31*sec, last+20*sec); !retry || exit {
		t.Fatalf("idle-exit measured from last served connection: retry=%v exit=%v", retry, exit)
	}
	// Terminal listener errors never masquerade as idleness.
	for _, err := range []error{vi.ErrConnClosed, vi.ErrPeerGone} {
		if retry, exit := acceptPlan(err, 30, last+3600*sec, last); retry || exit {
			t.Fatalf("%v must be terminal: retry=%v exit=%v", err, retry, exit)
		}
	}
}

// TestReadRecoversStaleHead proves the served history is complete after a
// crash between the log append and the record rewrite: the full contiguous
// suffix is returned and the record is rolled forward on disk.
func TestReadRecoversStaleHead(t *testing.T) {
	st := seedStore(t, 3)
	streamID := "0199de2d-dc00-7000-8000-00000000a010"
	// Rewind the record head to the first change (as if a two-change append
	// had landed and the record rewrite crashed).
	first := "0199de2d-dc00-7000-8000-000000000001"
	if err := flintstore.WriteStreamRecord(st.fs, st.root,
		&flintstore.Stream{ID: streamID, Name: "seed", Head: &first, Created: 1760000000000}); err != nil {
		t.Fatal(err)
	}
	conn := &scriptConn{chunks: [][]byte{[]byte(`{"op":"read","seq":7,"stream":"` + streamID + `","after":"` + first + `"}` + "\n")}}
	serveSession(conn, st.root, nil)
	resps := conn.responses(t)
	var changes []string
	if err := json.Unmarshal(resps[0]["changes"], &changes); err != nil {
		t.Fatal(err)
	}
	if len(changes) != 2 {
		t.Fatalf("recovered suffix = %d changes, want 2", len(changes))
	}
	if changes[0] != string(st.lines[1]) || changes[1] != string(st.lines[2]) {
		t.Fatal("recovered suffix bytes mismatch")
	}
	rec, err := st.fs.ReadFile(flintstore.StreamRecordPath(st.root, streamID), flintstore.MaxFileReadBytes)
	if err != nil {
		t.Fatal(err)
	}
	var stream flintstore.Stream
	if err := json.Unmarshal(rec, &stream); err != nil {
		t.Fatal(err)
	}
	if stream.Head == nil || *stream.Head != "0199de2d-dc00-7000-8000-000000000003" {
		t.Fatalf("record head was not rolled forward: %v", stream.Head)
	}
}

// TestOpenAndHeadsShapes checks the canonical list/heads/open reply shapes.
func TestOpenAndHeadsShapes(t *testing.T) {
	st := seedStore(t, 2)
	conn := &scriptConn{chunks: [][]byte{[]byte(
		`{"op":"list","seq":1}` + "\n" +
			`{"op":"heads","seq":2}` + "\n" +
			`{"op":"open","seq":3,"stream":"seed"}` + "\n")}}
	serveSession(conn, st.root, nil)
	lines := strings.Split(strings.TrimSuffix(conn.out.String(), "\n"), "\n")
	if len(lines) != 3 {
		t.Fatalf("want 3 replies, got %q", conn.out.String())
	}
	var list struct {
		Streams []flintstore.Stream `json:"streams"`
	}
	if err := json.Unmarshal([]byte(lines[0]), &list); err != nil {
		t.Fatal(err)
	}
	if len(list.Streams) != 1 || list.Streams[0].Name != "seed" || list.Streams[0].ForkedFrom != nil {
		t.Fatalf("list record = %+v", list.Streams)
	}
	if lines[1] != `{"seq":2,"ok":true,"heads":{"0199de2d-dc00-7000-8000-00000000a010":"0199de2d-dc00-7000-8000-000000000002"}}` {
		t.Fatalf("heads reply = %s", lines[1])
	}
	var open struct {
		Record flintstore.Stream `json:"record"`
	}
	if err := json.Unmarshal([]byte(lines[2]), &open); err != nil {
		t.Fatal(err)
	}
	if open.Record.ID != "0199de2d-dc00-7000-8000-00000000a010" || open.Record.Head == nil {
		t.Fatalf("open record = %+v", open.Record)
	}
}
