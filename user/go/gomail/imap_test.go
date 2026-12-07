package main

// imap_test.go — the class-A protocol-state half: recorded IMAP sessions
// driven through a scripted WireConn, asserting both what the client
// parsed and the exact bytes it wrote.

import (
	"errors"
	"strings"
	"testing"
)

var errFakeEOF = errors.New("fake: peer gone")

// fakeConn serves a scripted read stream and records writes verbatim.
// chunk > 0 drips the stream that many bytes per Read, and every armed
// deadline lands in deadlines so tests can prove one arm per command.
type fakeConn struct {
	reads     []byte
	writes    []string
	closed    bool
	deadline  int64
	deadlines []int64
	chunk     int
}

func (f *fakeConn) Read(p []byte) (int, error) {
	if len(f.reads) == 0 {
		return 0, errFakeEOF
	}
	if f.chunk > 0 && len(p) > f.chunk {
		p = p[:f.chunk]
	}
	n := copy(p, f.reads)
	f.reads = f.reads[n:]
	return n, nil
}

func (f *fakeConn) Write(p []byte) (int, error) {
	f.writes = append(f.writes, string(p))
	return len(p), nil
}

func (f *fakeConn) SetReadDeadline(at int64) {
	f.deadline = at
	f.deadlines = append(f.deadlines, at)
}
func (f *fakeConn) Close() error { f.closed = true; return nil }

func allWrites(f *fakeConn) string { return strings.Join(f.writes, "") }

// imapScript is the recorded session the fixture server also speaks:
// greeting, LOGIN, LIST with two boxes, SELECT INBOX (3 exists), then
// per-seq FETCH ENVELOPE / BODYSTRUCTURE / BODY[...] rows.
func imapScript() string {
	var b strings.Builder
	b.WriteString("* OK fixture IMAP4rev1 ready\r\n")
	// a1 LOGIN
	b.WriteString("a1 OK Login completed\r\n")
	// a2 LIST
	b.WriteString("* LIST (\\HasNoChildren) \"/\" \"INBOX\"\r\n")
	b.WriteString("* LIST (\\HasNoChildren) \"/\" Sent\r\n")
	b.WriteString("a2 OK List completed\r\n")
	// a3 SELECT
	b.WriteString("* 3 EXISTS\r\n")
	b.WriteString("* 1 RECENT\r\n")
	b.WriteString("* FLAGS (\\Seen \\Answered)\r\n")
	b.WriteString("* OK [UIDVALIDITY 7] UIDs valid\r\n")
	b.WriteString("a3 OK [READ-WRITE] Select completed\r\n")
	// a4 FETCH 1:3 (UID ENVELOPE)
	b.WriteString("* 1 FETCH (UID 1 ENVELOPE (\"Wed, 21 Oct 2026 10:00:00 +0000\" \"gate hello\" " +
		"((\"Alice\" NIL \"alice\" \"fixture.local\")) NIL NIL NIL NIL NIL NIL \"<m1@fixture>\"))\r\n")
	b.WriteString("* 2 FETCH (UID 2 ENVELOPE (\"Wed, 21 Oct 2026 10:05:00 +0000\" \"html issue\" " +
		"((NIL NIL \"bob\" \"fixture.local\")) NIL NIL NIL NIL NIL NIL \"<m2@fixture>\"))\r\n")
	b.WriteString("* 3 FETCH (UID 3 ENVELOPE (\"Wed, 21 Oct 2026 10:10:00 +0000\" \"report attached\" " +
		"((\"Carol\" NIL \"carol\" \"fixture.local\")) NIL NIL NIL NIL NIL NIL \"<m3@fixture>\"))\r\n")
	b.WriteString("a4 OK Fetch completed\r\n")
	// a5 FETCH 1 (BODYSTRUCTURE)
	b.WriteString("* 1 FETCH (BODYSTRUCTURE (\"TEXT\" \"PLAIN\" (\"CHARSET\" \"US-ASCII\") NIL NIL \"7BIT\" 52 3))\r\n")
	b.WriteString("a5 OK Fetch completed\r\n")
	// a6 FETCH 1 (BODY[TEXT]) — literal
	body1 := "line one of the gate body\r\nsecond line\r\nthird line"
	b.WriteString("* 1 FETCH (BODY[TEXT] {" + itoa(int64(len(body1))) + "}\r\n" + body1 + ")\r\n")
	b.WriteString("a6 OK Fetch completed\r\n")
	return b.String()
}

func newScriptedIMAP(script string) (*imapClient, *fakeConn) {
	fc := &fakeConn{reads: []byte(script)}
	c := newIMAP(fc)
	c.now = func() int64 { return 0 }
	return c, fc
}

func TestIMAPRecordedSession(t *testing.T) {
	c, fc := newScriptedIMAP(imapScript())

	if err := c.greeting(); err != nil {
		t.Fatalf("greeting: %v", err)
	}
	if err := c.login("gate", "gate-pass"); err != nil {
		t.Fatalf("login: %v", err)
	}
	boxes, err := c.list()
	if err != nil {
		t.Fatalf("list: %v", err)
	}
	if len(boxes) != 2 || boxes[0] != "INBOX" || boxes[1] != "Sent" {
		t.Fatalf("boxes %v", boxes)
	}
	exists, err := c.selectBox("INBOX")
	if err != nil || exists != 3 {
		t.Fatalf("select exists=%d err=%v", exists, err)
	}
	hdrs, err := c.envelopes(1, 3)
	if err != nil {
		t.Fatalf("envelopes: %v", err)
	}
	if len(hdrs) != 3 {
		t.Fatalf("hdrs %d", len(hdrs))
	}
	if hdrs[0].Seq != 1 || hdrs[0].From != "Alice" || hdrs[0].Subject != "gate hello" {
		t.Fatalf("hdr[0] %+v", hdrs[0])
	}
	if hdrs[1].From != "bob@fixture.local" || hdrs[1].Subject != "html issue" {
		t.Fatalf("hdr[1] %+v", hdrs[1])
	}
	root, err := c.structure(1)
	if err != nil {
		t.Fatalf("structure: %v", err)
	}
	if root.media != "text" || root.sub != "plain" {
		t.Fatalf("structure %+v", root)
	}
	body, err := c.section(1, "TEXT", true)
	if err != nil {
		t.Fatalf("section: %v", err)
	}
	if !strings.Contains(string(body), "second line") {
		t.Fatalf("body %q", body)
	}

	// The wire half: exact command bytes the transcript answered.
	w := allWrites(fc)
	for _, want := range []string{
		"a1 LOGIN \"gate\" \"gate-pass\"\r\n",
		"a2 LIST \"\" \"*\"\r\n",
		"a3 SELECT \"INBOX\"\r\n",
		"a4 FETCH 1:3 (UID ENVELOPE)\r\n",
		"a5 FETCH 1 (BODYSTRUCTURE)\r\n",
		"a6 FETCH 1 (BODY[TEXT])\r\n",
	} {
		if !strings.Contains(w, want) {
			t.Fatalf("write %q missing from %q", want, w)
		}
	}
}

func TestIMAPRefusals(t *testing.T) {
	// A NO to LOGIN is a named refusal carrying the server's text.
	c, _ := newScriptedIMAP("* OK ready\r\n" + "a1 NO bad credentials\r\n")
	if err := c.greeting(); err != nil {
		t.Fatalf("greeting: %v", err)
	}
	err := c.login("gate", "wrong")
	if err == nil || !strings.Contains(err.Error(), "refused") ||
		!strings.Contains(err.Error(), "bad credentials") {
		t.Fatalf("login refusal %v", err)
	}

	// A BYE banner refuses the session.
	c2, _ := newScriptedIMAP("* BYE go away\r\n")
	if err := c2.greeting(); err == nil || !strings.Contains(err.Error(), "refused") {
		t.Fatalf("bye greeting %v", err)
	}

	// Literal split across reads must reassemble — feed it byte-dribbled.
	lit := "ab"
	script := "* OK x\r\n* 9 FETCH (BODY[TEXT] {2}\r\n" + lit + ")\r\na1 OK done\r\n"
	c3, _ := newScriptedIMAP(script)
	if err := c3.greeting(); err != nil {
		t.Fatalf("greeting3: %v", err)
	}
	body, err := c3.section(9, "TEXT", true)
	if err != nil || string(body) != "ab" {
		t.Fatalf("section3 %q %v", body, err)
	}
}

func TestIMAPTaggedFreeText(t *testing.T) {
	c, _ := newScriptedIMAP("a1 OK completed) yes\r\n")
	_, status, err := c.command("NOOP")
	if err != nil {
		t.Fatalf("tagged free text rejected: %v", err)
	}
	if !imapStatusOK(status) || !strings.Contains(status, "completed) yes") {
		t.Fatalf("tagged free text status %q", status)
	}
}

func TestIMAPUntaggedStatusCurlyTailIsFreeText(t *testing.T) {
	c, _ := newScriptedIMAP("* OK still here {4}\r\na1 OK noop done\r\n")
	_, status, err := c.command("NOOP")
	if err != nil {
		t.Fatalf("untagged status free text desynchronised the command: %v", err)
	}
	if !imapStatusOK(status) || !strings.Contains(status, "noop done") {
		t.Fatalf("status after untagged free text %q", status)
	}
}

func TestIMAPUntaggedBadCharsetLiteral(t *testing.T) {
	script := "* NO [BADCHARSET ({5}\r\nUTF-8 \"US-ASCII\")] charset rejected\r\n" +
		"a1 OK noop done\r\n"
	c, _ := newScriptedIMAP(script)
	unt, status, err := c.command("NOOP")
	if err != nil {
		t.Fatalf("untagged BADCHARSET literal desynchronised the command: %v", err)
	}
	if !imapStatusOK(status) || !strings.Contains(status, "noop done") {
		t.Fatalf("status after untagged BADCHARSET %q", status)
	}
	if len(unt) != 1 || len(unt[0]) < 3 {
		t.Fatalf("untagged rows %v", unt)
	}
	text, ok := formStr(unt[0][2])
	if !ok || !strings.Contains(text, "UTF-8") || !strings.Contains(text, "charset rejected") {
		t.Fatalf("untagged BADCHARSET text %q ok=%v", text, ok)
	}
}

func TestIMAPTaggedBadCharsetLiteralsDoNotPoisonNextCommand(t *testing.T) {
	script := "a1 NO [BadCharset ({5}\r\nUTF-8 {0}\r\n)] append refused\r\n" +
		"a2 OK noop done\r\n"
	c, _ := newScriptedIMAP(script)
	_, status, err := c.command("NOOP")
	if err != nil {
		t.Fatalf("tagged BADCHARSET literal failed: %v", err)
	}
	if !strings.Contains(status, "UTF-8") || !strings.Contains(status, "append refused") {
		t.Fatalf("tagged BADCHARSET status %q", status)
	}
	_, status, err = c.command("NOOP")
	if err != nil {
		t.Fatalf("next command after tagged BADCHARSET failed: %v", err)
	}
	if !imapStatusOK(status) || !strings.Contains(status, "noop done") {
		t.Fatalf("next command status %q", status)
	}
}

func TestIMAPBadCharsetLiteralPayloadIsOpaque(t *testing.T) {
	payload := "]) (x\r\n"
	script := "* NO [BADCHARSET (\"US-ASCII\" {" + itoa(int64(len(payload))) + "}\r\n" + payload + ")] charset rejected\r\n" +
		"a1 OK noop done\r\n"
	fc := &fakeConn{reads: []byte(script), chunk: 1}
	c := newIMAP(fc)
	c.now = func() int64 { return 0 }
	_, status, err := c.command("NOOP")
	if err != nil {
		t.Fatalf("opaque BADCHARSET payload desynchronised the command: %v", err)
	}
	if !imapStatusOK(status) || !strings.Contains(status, "noop done") {
		t.Fatalf("status after opaque BADCHARSET payload %q", status)
	}
}

func TestIMAPBadCharsetAstringListForms(t *testing.T) {
	for _, tc := range []struct {
		name string
		list string
	}{
		{"atom-then-literal", "(UTF-8 {5}\r\nUTF-8)"},
		{"zero-then-atom", "({0}\r\n UTF-8)"},
		{"quoted", "(\"US-ASCII\" {5}\r\nUTF-8)"},
		{"resp-special-in-atom", "(X]Y {5}\r\nUTF-8)"},
	} {
		script := "* NO [BADCHARSET " + tc.list + "] charset rejected\r\na1 OK noop done\r\n"
		c, _ := newScriptedIMAP(script)
		_, status, err := c.command("NOOP")
		if err != nil {
			t.Fatalf("%s BADCHARSET list: %v", tc.name, err)
		}
		if !imapStatusOK(status) || !strings.Contains(status, "noop done") {
			t.Fatalf("%s status %q", tc.name, status)
		}
	}
}

func TestIMAPStatusCurlyTailOutsideBadCharsetListIsFreeText(t *testing.T) {
	for _, line := range []string{
		"* OK [BADCHARSET] still here {4}",
		"* OK [BADCHARSET (UTF-8)] still here {4}",
		"* OK note [BADCHARSET ({4}",
		"* OK still here {999999}",
	} {
		c, _ := newScriptedIMAP(line + "\r\na1 OK noop done\r\n")
		_, status, err := c.command("NOOP")
		if err != nil {
			t.Fatalf("%q desynchronised the command: %v", line, err)
		}
		if !imapStatusOK(status) || !strings.Contains(status, "noop done") {
			t.Fatalf("%q status %q", line, status)
		}
	}
}

func TestIMAPStructuredLiteralFamilies(t *testing.T) {
	for _, tc := range []struct {
		name string
		rec  string
	}{
		{"list", "* LIST (\\HasNoChildren) \"/\" {5}\r\nINBOX\r\n"},
		{"lsub", "* LSUB (\\HasNoChildren) \"/\" {5}\r\nINBOX\r\n"},
		{"status", "* STATUS {5}\r\nINBOX (MESSAGES 3)\r\n"},
		{"fetch", "* 1 FETCH (BODY[TEXT] {2}\r\nab)\r\n"},
		{"fetch-zero", "* 1 FETCH (BODY[TEXT] {0}\r\n)\r\n"},
	} {
		c, _ := newScriptedIMAP(tc.rec + "a1 OK noop done\r\n")
		unt, status, err := c.command("NOOP")
		if err != nil {
			t.Fatalf("%s structured literal: %v", tc.name, err)
		}
		if !imapStatusOK(status) || len(unt) != 1 {
			t.Fatalf("%s status=%q unt=%v", tc.name, status, unt)
		}
	}
}

func paddedFreeTextRecord(prefix string, total int) string {
	return prefix + strings.Repeat("x", total-len(prefix))
}

func TestIMAPFreeTextRecordMaxBoundary(t *testing.T) {
	for _, tc := range []struct {
		name   string
		prefix string
	}{
		{"untagged", "* OK "},
		{"tagged", "a1 OK "},
	} {
		line := paddedFreeTextRecord(tc.prefix, recordMax)
		script := line + "\r\n"
		if tc.name == "untagged" {
			script += "a1 OK noop done\r\n"
		}
		c, _ := newScriptedIMAP(script)
		_, _, err := c.command("NOOP")
		if err != nil {
			t.Fatalf("%s recordMax free text refused: %v", tc.name, err)
		}
	}
}

func TestIMAPStructuredOverRecordMaxRefusesAtRecordBoundary(t *testing.T) {
	lit := strings.Repeat("y", 200000)
	prefix := "* 1 FETCH (BODY[TEXT] {200000}"
	fixed := len(prefix) + 2 + len(lit) + 1 // marker CRLF, payload, closing paren
	line := prefix + "\r\n" + lit + ")" + strings.Repeat("x", recordMax+5-fixed)
	c, _ := newScriptedIMAP(line + "\r\na1 OK noop done\r\n")
	_, _, err := c.command("NOOP")
	if err == nil || !strings.Contains(err.Error(), "overlong record") {
		t.Fatalf("structured over-recordMax err=%v, want overlong record refusal", err)
	}
}

func TestIMAPOverLiteralMaxInGrammaticalPositionRefuses(t *testing.T) {
	over := itoa(int64(literalMax + 1))
	for _, script := range []string{
		"* 1 FETCH (BODY[TEXT] {" + over + "}\r\n",
		"* NO [BADCHARSET ({" + over + "}\r\n",
	} {
		c, _ := newScriptedIMAP(script)
		_, _, err := c.command("NOOP")
		if err == nil || !strings.Contains(err.Error(), "oversized literal") {
			t.Fatalf("over-literalMax err=%v, want oversized literal refusal", err)
		}
	}
}

func TestIMAPFreeTextOverRecordMaxRefuses(t *testing.T) {
	for _, tc := range []struct {
		name   string
		prefix string
	}{
		{"untagged", "* OK "},
		{"tagged", "a1 OK "},
		{"continuation", "+ "},
	} {
		t.Run(tc.name, func(t *testing.T) {
			line := paddedFreeTextRecord(tc.prefix, recordMax+5)
			script := line + "\r\n"
			if tc.name == "untagged" {
				script += "a1 OK noop done\r\n"
			}
			c, _ := newScriptedIMAP(script)
			_, _, err := c.command("NOOP")
			if err == nil || !strings.Contains(err.Error(), "overlong record") {
				t.Fatalf("over-recordMax err=%v, want overlong record refusal", err)
			}
		})
	}
}

func TestIMAPDeadlinePerCommand(t *testing.T) {
	// Byte-drip service forces many fills inside one exchange; the
	// deadline is armed ONCE per greeting()/command() — a drip cannot
	// re-arm it per read (#3396).
	script := "* OK x\r\n* 1 EXISTS\r\na1 OK done\r\n"
	fc := &fakeConn{reads: []byte(script), chunk: 1}
	c := newIMAP(fc)
	tick := int64(0)
	c.now = func() int64 { tick += 1e9; return tick }
	if err := c.greeting(); err != nil {
		t.Fatalf("greeting: %v", err)
	}
	if _, _, err := c.command("NOOP"); err != nil {
		t.Fatalf("command: %v", err)
	}
	if len(fc.deadlines) != 2 {
		t.Fatalf("deadlines %v, want exactly one arm per greeting+command", fc.deadlines)
	}
	// Each armed value is fixed at its unit's start: the drip read
	// path never pushes a later deadline onto the conn.
	if fc.deadlines[0] != 1e9+cmdWaitNs || fc.deadlines[1] != 2e9+cmdWaitNs {
		t.Fatalf("armed deadlines %v", fc.deadlines)
	}
}

func TestIMAPUntaggedByteCap(t *testing.T) {
	// maxUntagged bounds record COUNT; untaggedBytesMax bounds the
	// aggregate bytes — a few huge records must trip it well before
	// the count cap (#3396: 512 x 512 KiB was ~256 MiB per command).
	var b strings.Builder
	b.WriteString("* OK x\r\n")
	lit := strings.Repeat("x", 200000)
	for i := 0; i < 12; i++ {
		b.WriteString("* 1 FETCH (BODY[TEXT] {200000}\r\n" + lit + ")\r\n")
	}
	b.WriteString("a1 OK done\r\n")
	fc := &fakeConn{reads: []byte(b.String())}
	c := newIMAP(fc)
	c.now = func() int64 { return 0 }
	if err := c.greeting(); err != nil {
		t.Fatalf("greeting: %v", err)
	}
	_, _, err := c.command("FETCH 1 (BODY[TEXT])")
	if err == nil || !strings.Contains(err.Error(), "untagged aggregate") {
		t.Fatalf("byte cap: %v", err)
	}
}

func TestLiteralTail(t *testing.T) {
	if n, ok := literalTail([]byte("x {52}")); !ok || n != 52 {
		t.Fatalf("literalTail {52}: %d %v", n, ok)
	}
	if _, ok := literalTail([]byte("x {52} y")); ok {
		t.Fatal("literalTail accepted trailing text")
	}
	if _, ok := literalTail([]byte("{}")); ok {
		t.Fatal("literalTail accepted empty digits")
	}
}

func TestEnvelopeRejectsHostileAddress(t *testing.T) {
	evil := "alice@fixture.local>\r\nRCPT TO:<attacker@fixture.local"
	env := "\"Wed\" \"gate hello\" ((\"Alice\" NIL {" + itoa(int64(len(evil))) + "}\r\n" + evil +
		" \"fixture.local\")) NIL NIL NIL NIL NIL NIL \"<m1@fixture>\""
	script := "* 1 FETCH (UID 1 ENVELOPE (" + env + "))\r\na1 OK Fetch completed\r\n"
	c, _ := newScriptedIMAP(script)
	if _, err := c.envelopes(1, 1); err == nil || !strings.Contains(err.Error(), "envelope address") {
		t.Fatalf("hostile envelope err=%v, want named address refusal", err)
	}
}

func TestIMAPFixedAtomsCaseInsensitive(t *testing.T) {
	script := "* ok fixture ready\r\n" +
		"a1 ok Login completed\r\n" +
		"* list (\\HasNoChildren) \"/\" \"InBoX\"\r\n" +
		"a2 ok List completed\r\n" +
		"* 3 exists\r\n" +
		"a3 ok Select completed\r\n" +
		"* 1 fetch (uid 1 envelope (\"Wed\" \"lower atoms\" nil nil nil nil nil nil nil nil))\r\n" +
		"a4 ok Fetch completed\r\n"
	c, _ := newScriptedIMAP(script)
	if err := c.greeting(); err != nil {
		t.Fatalf("lower-case greeting: %v", err)
	}
	if err := c.login("gate", "gate-pass"); err != nil {
		t.Fatalf("lower-case tagged login status: %v", err)
	}
	boxes, err := c.list()
	if err != nil || len(boxes) != 1 || boxes[0] != "InBoX" {
		t.Fatalf("lower-case LIST boxes=%v err=%v", boxes, err)
	}
	exists, err := c.selectBox("InBoX")
	if err != nil || exists != 3 {
		t.Fatalf("lower-case EXISTS exists=%d err=%v", exists, err)
	}
	hdrs, err := c.envelopes(1, 1)
	if err != nil || len(hdrs) != 1 || hdrs[0].Subject != "lower atoms" {
		t.Fatalf("lower-case FETCH/ENVELOPE hdrs=%+v err=%v", hdrs, err)
	}
}

func TestIMAPRejectsUnsafeCommandStrings(t *testing.T) {
	for _, tc := range []struct {
		name string
		run  func(*imapClient) error
	}{
		{"login-user", func(c *imapClient) error { return c.login("gate\r\na9 NOOP", "x") }},
		{"login-pass", func(c *imapClient) error { return c.login("gate", "x\na9 NOOP") }},
		{"select", func(c *imapClient) error { _, err := c.selectBox("INBOX\r\na9 NOOP"); return err }},
		{"copy-dest", func(c *imapClient) error { return c.uidCopy(1, "Sent\r\na9 NOOP") }},
		{"move-dest", func(c *imapClient) error { return c.uidMove(1, "Trash\x01") }},
		{"append-box", func(c *imapClient) error { return c.appendMessage("Drafts\r\na9 NOOP", nil, []byte("x")) }},
	} {
		c, fc := newScriptedIMAP("")
		err := tc.run(c)
		if err == nil || !strings.Contains(err.Error(), "refuse") {
			t.Fatalf("%s err=%v, want named refusal", tc.name, err)
		}
		if w := allWrites(fc); w != "" {
			t.Fatalf("%s wrote bytes before validation: %q", tc.name, w)
		}
	}
}

// Interleaved untagged noise is legal mid-command in RFC 3501: simultaneous
// access produces EXISTS/RECENT updates and unsolicited flags rows inside any
// response. The identity-addressed fetches must skip them — never panic,
// never misparse them as the requested item.
func TestUIDFetchesTolerateInterleavedUntagged(t *testing.T) {
	env := "\"Wed\" \"gate hello\" ((\"Alice\" NIL \"alice\" \"fixture.local\")) NIL NIL NIL NIL NIL NIL \"<m1@fixture>\""
	bs := "(\"TEXT\" \"PLAIN\" NIL NIL NIL \"7BIT\" 11 1)"
	body := "hello world"

	// The reviewer's crash probe: '* 4 EXISTS' (three tokens) interleaved
	// before the valid structure row. Before the bounds fix this panicked
	// indexing toks[3]; now the row parses normally.
	script := "* 4 EXISTS\r\n" +
		"* 1 RECENT\r\n" +
		"* 2 FETCH (UID 101 BODYSTRUCTURE " + bs + ")\r\n" +
		"a1 OK Fetch completed\r\n"
	c, _ := newScriptedIMAP(script)
	root, err := c.structureUID(101)
	if err != nil || root == nil {
		t.Fatalf("structureUID after interleaved EXISTS: root=%v err=%v", root, err)
	}

	// Flags noise in every legal spelling around the envelope probe: an
	// unsolicited flags row with no UID, one for a DIFFERENT uid, and a
	// same-uid flags update — none of them is the envelope row, and none
	// may shadow the real one that follows.
	script = "* 2 FETCH (FLAGS (\\Seen))\r\n" +
		"* 2 FETCH (UID 999 FLAGS (\\Seen))\r\n" +
		"* 2 FETCH (UID 101 FLAGS (\\Seen))\r\n" +
		"* 4 EXISTS\r\n" +
		"* 2 FETCH (UID 101 ENVELOPE (" + env + "))\r\n" +
		"a1 OK Fetch completed\r\n"
	c, _ = newScriptedIMAP(script)
	h, err := c.envelopeForUID(101)
	if err != nil {
		t.Fatalf("envelopeForUID through flags noise: %v", err)
	}
	if h.FromAddr != "alice@fixture.local" || h.UID != 101 {
		t.Fatalf("envelope %+v", h)
	}

	// structureUID: a same-uid flags update arrives first. Before the fix
	// the first UID row won and the probe died with 'not a list'; now the
	// itemless row is skipped and the real structure row is reached.
	script = "* 2 FETCH (UID 101 FLAGS (\\Seen))\r\n" +
		"* 2 FETCH (UID 101 BODYSTRUCTURE " + bs + ")\r\n" +
		"a1 OK Fetch completed\r\n"
	c, _ = newScriptedIMAP(script)
	root, err = c.structureUID(101)
	if err != nil || root == nil {
		t.Fatalf("structureUID past same-uid flags row: root=%v err=%v", root, err)
	}

	// sectionUID: same shape — the flags row must not end the scan, and the
	// body row after it delivers its literal.
	script = "* 2 FETCH (UID 101 FLAGS (\\Seen))\r\n" +
		"* 4 EXISTS\r\n" +
		"* 2 FETCH (UID 101 BODY[TEXT] {11}\r\n" + body + ")\r\n" +
		"a1 OK Fetch completed\r\n"
	c, _ = newScriptedIMAP(script)
	data, err := c.sectionUID(101, "TEXT", true)
	if err != nil || string(data) != body {
		t.Fatalf("sectionUID past noise: data=%q err=%v", data, err)
	}

	// The seq-addressed readers share the noise-tolerance: a flags update
	// inside the structure/body responses is skipped, not fatal.
	script = "* 1 FETCH (FLAGS (\\Seen))\r\n" +
		"* 1 FETCH (BODYSTRUCTURE " + bs + ")\r\n" +
		"a1 OK Fetch completed\r\n"
	c, _ = newScriptedIMAP(script)
	if root, err = c.structure(1); err != nil || root == nil {
		t.Fatalf("seq structure past flags row: root=%v err=%v", root, err)
	}
	script = "* 1 FETCH (FLAGS (\\Seen))\r\n" +
		"* 1 FETCH (BODY[TEXT] {11}\r\n" + body + ")\r\n" +
		"a1 OK Fetch completed\r\n"
	c, _ = newScriptedIMAP(script)
	if data, err = c.section(1, "TEXT", true); err != nil || string(data) != body {
		t.Fatalf("seq section past flags row: data=%q err=%v", data, err)
	}

	// envelopes: a flags-only row inside the range is not a malformed
	// envelope — the real rows around it still decode.
	script = "* 1 FETCH (UID 1 ENVELOPE (" + env + "))\r\n" +
		"* 2 FETCH (FLAGS (\\Seen))\r\n" +
		"* 2 FETCH (UID 2 ENVELOPE (" + env + "))\r\n" +
		"a1 OK Fetch completed\r\n"
	c, _ = newScriptedIMAP(script)
	hdrs, err := c.envelopes(1, 2)
	if err != nil || len(hdrs) != 2 {
		t.Fatalf("envelopes past interleaved flags: hdrs=%v err=%v", hdrs, err)
	}
}

// Round-5 probes: same-seq flags noise must not end the uid scan, a wrong
// section's content must never stand in for the requested one, and trailing
// garbage after the item list invalidates the whole row.
func TestFetchRowStrictnessProbes(t *testing.T) {
	bs := "(\"TEXT\" \"PLAIN\" NIL NIL NIL \"7BIT\" 11 1)"
	body := "hello world"

	// uidForSeq: an unsolicited same-seq flags row before the real UID row
	// is skipped — before the fix the scan broke and reported no uid.
	script := "* 1 FETCH (FLAGS (\\Seen))\r\n" +
		"* 1 FETCH (UID 101)\r\n" +
		"a1 OK Fetch completed\r\n"
	c, _ := newScriptedIMAP(script)
	uid, err := c.uidForSeq(1)
	if err != nil || uid != 101 {
		t.Fatalf("uidForSeq past flags noise uid=%d err=%v", uid, err)
	}

	// The wrong-section probe: BODY[HEADER] content precedes the real
	// BODY[TEXT] row. Neither reader may quote the header as the body.
	wrongfirst := "* 2 FETCH (UID 101 BODY[HEADER] {13}\r\nX-Not-Body: 1)\r\n" +
		"* 2 FETCH (UID 101 BODY[TEXT] {11}\r\n" + body + ")\r\n" +
		"a1 OK Fetch completed\r\n"
	c, _ = newScriptedIMAP(wrongfirst)
	data, err := c.sectionUID(101, "TEXT", true)
	if err != nil || string(data) != body {
		t.Fatalf("sectionUID wrong-section-first data=%q err=%v", data, err)
	}
	wrongfirstSeq := "* 1 FETCH (BODY[HEADER] {13}\r\nX-Not-Body: 1)\r\n" +
		"* 1 FETCH (BODY[TEXT] {11}\r\n" + body + ")\r\n" +
		"a1 OK Fetch completed\r\n"
	c, _ = newScriptedIMAP(wrongfirstSeq)
	data, err = c.section(1, "TEXT", true)
	if err != nil || string(data) != body {
		t.Fatalf("section wrong-section-first data=%q err=%v", data, err)
	}

	// Only wrong sections on the wire: fail closed, never quote them.
	onlywrong := "* 2 FETCH (UID 101 BODY[HEADER] {13}\r\nX-Not-Body: 1)\r\n" +
		"a1 OK Fetch completed\r\n"
	c, _ = newScriptedIMAP(onlywrong)
	if _, err = c.sectionUID(101, "TEXT", true); err == nil {
		t.Fatal("sectionUID quoted a wrong section as the body")
	}

	// The documented single-part equivalence still holds: asked BODY[1], a
	// server answering BODY[TEXT] is the same part — that one spelling is
	// the whole fallback.
	alt := "* 1 FETCH (BODY[TEXT] {11}\r\n" + body + ")\r\na1 OK Fetch completed\r\n"
	c, _ = newScriptedIMAP(alt)
	data, err = c.section(1, "1", true)
	if err != nil || string(data) != body {
		t.Fatalf("single-part TEXT-for-1 data=%q err=%v", data, err)
	}

	// Trailing garbage after the item list invalidates the row: the junk
	// row's content must not win over the valid row that follows.
	garbage := "* 2 FETCH (UID 101 BODYSTRUCTURE (\"TEXT\" \"HTML\" NIL NIL NIL \"7BIT\" 4 1)) EXTRA\r\n" +
		"* 2 FETCH (UID 101 BODYSTRUCTURE " + bs + ")\r\n" +
		"a1 OK Fetch completed\r\n"
	c, _ = newScriptedIMAP(garbage)
	root, err := c.structureUID(101)
	if err != nil || root == nil {
		t.Fatalf("structureUID past garbage row: root=%v err=%v", root, err)
	}
	if root.mimeType() != "text/plain" {
		t.Fatalf("garbage row content won: mime %q", root.mimeType())
	}

	// Trailing garbage in the identity probe is equally invalid.
	env := "\"Wed\" \"gate hello\" ((\"Alice\" NIL \"alice\" \"fixture.local\")) NIL NIL NIL NIL NIL NIL \"<m1@fixture>\""
	script = "* 2 FETCH (UID 101 ENVELOPE (" + env + ") EXTRA)\r\n" +
		"a1 OK Fetch completed\r\n"
	c, _ = newScriptedIMAP(script)
	h, err := c.envelopeForUID(101)
	if err != nil {
		t.Fatalf("envelope with trailing form inside items: %v", err)
	}
	if h.UID != 101 {
		t.Fatalf("envelope uid %d", h.UID)
	}
	// …but garbage AFTER the closing paren is a malformed row: no identity.
	script = "* 2 FETCH (UID 101 ENVELOPE (" + env + ")) EXTRA\r\n" +
		"a1 OK Fetch completed\r\n"
	c, _ = newScriptedIMAP(script)
	if _, err = c.envelopeForUID(101); err == nil {
		t.Fatal("trailing-garbage row accepted as identity proof")
	}
}

// Round-6 probes: the TEXT-for-1 equivalence is false inside a multipart,
// and an exact answer anywhere in the response beats a fallback row that
// arrived earlier.
func TestBodySectionMultipartAndOrderingProbes(t *testing.T) {
	body := "hello world"
	part1 := "leaf one text"

	// The reviewer's multipart probe at the reader level: asked BODY[1] on
	// a multipart message, the server answers only BODY[TEXT] — the raw
	// multipart body. singlePart=false must refuse the equivalence in both
	// readers; the same wire with singlePart=true accepts it (positive
	// control for the documented single-part case).
	wire := "* 1 FETCH (BODY[TEXT] {11}\r\n" + body + ")\r\na1 OK Fetch completed\r\n"
	c, _ := newScriptedIMAP(wire)
	if _, err := c.section(1, "1", false); err == nil {
		t.Fatal("multipart section accepted TEXT as leaf 1")
	}
	c, _ = newScriptedIMAP(wire)
	if data, err := c.section(1, "1", true); err != nil || string(data) != body {
		t.Fatalf("single-part TEXT-for-1 data=%q err=%v", data, err)
	}
	wireUID := "* 2 FETCH (UID 101 BODY[TEXT] {11}\r\n" + body + ")\r\na1 OK Fetch completed\r\n"
	c, _ = newScriptedIMAP(wireUID)
	if _, err := c.sectionUID(101, "1", false); err == nil {
		t.Fatal("multipart sectionUID accepted TEXT as leaf 1")
	}
	c, _ = newScriptedIMAP(wireUID)
	if data, err := c.sectionUID(101, "1", true); err != nil || string(data) != body {
		t.Fatalf("single-part uid TEXT-for-1 data=%q err=%v", data, err)
	}

	// Ordering probe: the fallback row arrives FIRST, the exact row second.
	// Exact is authoritative across the whole response — the early fallback
	// must not win. Both readers share the scan.
	order := "* 1 FETCH (BODY[TEXT] {11}\r\n" + body + ")\r\n" +
		"* 1 FETCH (BODY[1] {13}\r\n" + part1 + ")\r\n" +
		"a1 OK Fetch completed\r\n"
	c, _ = newScriptedIMAP(order)
	if data, err := c.section(1, "1", true); err != nil || string(data) != part1 {
		t.Fatalf("exact-after-fallback section data=%q err=%v", data, err)
	}
	orderUID := "* 2 FETCH (UID 101 BODY[TEXT] {11}\r\n" + body + ")\r\n" +
		"* 2 FETCH (UID 101 BODY[1] {13}\r\n" + part1 + ")\r\n" +
		"a1 OK Fetch completed\r\n"
	c, _ = newScriptedIMAP(orderUID)
	if data, err := c.sectionUID(101, "1", true); err != nil || string(data) != part1 {
		t.Fatalf("exact-after-fallback sectionUID data=%q err=%v", data, err)
	}

	// The end-to-end shape the reviewer reproduced: multipart structure,
	// leaf 1 read answered only with BODY[TEXT] — fetchReadable must fail,
	// never return the raw multipart body as the leaf's content.
	multiBS := "((\"TEXT\" \"PLAIN\" NIL NIL NIL \"7BIT\" 13 1)(\"APPLICATION\" \"OCTET-STREAM\" NIL NIL NIL \"7BIT\" 5) \"MIXED\")"
	script := "* 1 FETCH (BODYSTRUCTURE " + multiBS + ")\r\na1 OK Fetch completed\r\n" +
		"* 1 FETCH (BODY[TEXT] {11}\r\n" + body + ")\r\na2 OK Fetch completed\r\n"
	c, _ = newScriptedIMAP(script)
	_, _, data, err := fetchReadable(c, 1)
	if err == nil {
		t.Fatalf("multipart leaf quoted raw multipart body %q", data)
	}
	// And the honest wire — the server answers BODY[1] exactly — still reads.
	script = "* 1 FETCH (BODYSTRUCTURE " + multiBS + ")\r\na1 OK Fetch completed\r\n" +
		"* 1 FETCH (BODY[1] {13}\r\n" + part1 + ")\r\na2 OK Fetch completed\r\n"
	c, _ = newScriptedIMAP(script)
	_, bp, data, err := fetchReadable(c, 1)
	if err != nil || bp == nil || string(data) != part1 {
		t.Fatalf("honest multipart leaf data=%q err=%v", data, err)
	}

	// NIL-exact probe, all four arrangements (seq/uid x row orders): a
	// BODY[1] row whose value is NIL is still an EXACT row — it suppresses
	// the fallback wherever the fallback appears, and the reader fails
	// closed rather than substituting the other spelling's content.
	fallback := "fallback text" // 13 bytes
	nilFirst := "* 1 FETCH (BODY[1] NIL)\r\n" +
		"* 1 FETCH (BODY[TEXT] {13}\r\n" + fallback + ")\r\n" +
		"a1 OK Fetch completed\r\n"
	nilSecond := "* 1 FETCH (BODY[TEXT] {13}\r\n" + fallback + ")\r\n" +
		"* 1 FETCH (BODY[1] NIL)\r\n" +
		"a1 OK Fetch completed\r\n"
	for _, wire := range []string{nilFirst, nilSecond} {
		c, _ := newScriptedIMAP(wire)
		if data, err := c.section(1, "1", true); err == nil {
			t.Fatalf("seq nil-exact accepted fallback content %q", data)
		}
	}
	nilFirstUID := "* 2 FETCH (UID 101 BODY[1] NIL)\r\n" +
		"* 2 FETCH (UID 101 BODY[TEXT] {13}\r\n" + fallback + ")\r\n" +
		"a1 OK Fetch completed\r\n"
	nilSecondUID := "* 2 FETCH (UID 101 BODY[TEXT] {13}\r\n" + fallback + ")\r\n" +
		"* 2 FETCH (UID 101 BODY[1] NIL)\r\n" +
		"a1 OK Fetch completed\r\n"
	for _, wire := range []string{nilFirstUID, nilSecondUID} {
		c, _ := newScriptedIMAP(wire)
		if data, err := c.sectionUID(101, "1", true); err == nil {
			t.Fatalf("uid nil-exact accepted fallback content %q", data)
		}
	}

}

// TestSectionEvidencePoisonProbes pins the round-8 parse-layer contract:
// malformed exact-section evidence anywhere in the response poisons the
// fallback, and bare atoms/numbers are never nstring content.
func TestSectionEvidencePoisonProbes(t *testing.T) {
	fallback := "fallback text" // 13 bytes
	fb := "{13}\r\n" + fallback
	seqRow := func(items string) string { return "* 1 FETCH (" + items + ")\r\n" }
	seqRowT := func(items, tail string) string { return "* 1 FETCH (" + items + ") " + tail + "\r\n" }
	uidRow := func(items string) string { return "* 2 FETCH (UID 101 " + items + ")\r\n" }
	end := "a1 OK Fetch completed\r\n"

	refuseSeq := func(name, wire string) {
		c, _ := newScriptedIMAP(wire)
		if data, err := c.section(1, "1", true); err == nil {
			t.Fatalf("%s: seq accepted %q", name, data)
		}
	}
	refuseUID := func(name, wire string) {
		c, _ := newScriptedIMAP(wire)
		if data, err := c.sectionUID(101, "1", true); err == nil {
			t.Fatalf("%s: uid accepted %q", name, data)
		}
	}

	// (b) partial <0> spelling before/after the fallback, seq and uid.
	refuseSeq("partial-first", seqRow("BODY[1]<0> NIL")+seqRow("BODY[TEXT] "+fb)+end)
	refuseSeq("partial-second", seqRow("BODY[TEXT] "+fb)+seqRow("BODY[1]<0> NIL")+end)
	refuseUID("uid-partial-first", uidRow("BODY[1]<0> NIL")+uidRow("BODY[TEXT] "+fb)+end)
	refuseUID("uid-partial-second", uidRow("BODY[TEXT] "+fb)+uidRow("BODY[1]<0> NIL")+end)

	// (a) dangling exact key before/after the fallback, seq and uid.
	refuseSeq("dangling-first", seqRow("BODY[1]")+seqRow("BODY[TEXT] "+fb)+end)
	refuseSeq("dangling-second", seqRow("BODY[TEXT] "+fb)+seqRow("BODY[1]")+end)
	refuseUID("uid-dangling-first", uidRow("BODY[1]")+uidRow("BODY[TEXT] "+fb)+end)
	refuseUID("uid-dangling-second", uidRow("BODY[TEXT] "+fb)+uidRow("BODY[1]")+end)

	// trailing garbage invalidates the exact row — its evidence still poisons.
	refuseSeq("garbage-exact", seqRowT("BODY[1] {7}\r\ncontent", "EXTRA")+seqRow("BODY[TEXT] "+fb)+end)
	refuseUID("uid-garbage-exact", "* 2 FETCH (UID 101 BODY[1] {7}\r\ncontent) EXTRA\r\n"+uidRow("BODY[TEXT] "+fb)+end)

	// bare atoms/numbers are not nstring content — exact or fallback.
	refuseSeq("numeric-exact", seqRow("BODY[1] 123")+end)
	refuseSeq("numeric-exact-with-fallback", seqRow("BODY[1] 123")+seqRow("BODY[TEXT] "+fb)+end)
	refuseSeq("bare-atom-exact", seqRow("BODY[1] abc")+end)
	refuseSeq("numeric-fallback-only", seqRow("BODY[TEXT] 123")+end)
	refuseSeq("bare-atom-fallback-only", seqRow("BODY[TEXT] abc")+end)
	refuseUID("uid-numeric-exact", uidRow("BODY[1] 123")+uidRow("BODY[TEXT] "+fb)+end)

	// duplicate-exact policy: any NIL/malformed exact poisons, in either
	// order; contradictory valid duplicates are poison; agreeing duplicates
	// are one answer.
	content := "content" // 7 bytes
	refuseSeq("content-then-nil", seqRow("BODY[1] {7}\r\n"+content)+seqRow("BODY[1] NIL")+end)
	refuseSeq("nil-then-content", seqRow("BODY[1] NIL")+seqRow("BODY[1] {7}\r\n"+content)+end)
	refuseSeq("contradictory", seqRow("BODY[1] {7}\r\n"+content)+seqRow("BODY[1] {7}\r\notherxx")+end)

	// Positive controls: agreeing duplicates read once; literal content
	// mentioning the key spelling is data, never evidence.
	c, _ := newScriptedIMAP(seqRow("BODY[1] {7}\r\n" + content) + seqRow("BODY[1] {7}\r\n" + content) + end)
	if data, err := c.section(1, "1", true); err != nil || string(data) != content {
		t.Fatalf("agreeing duplicates data=%q err=%v", data, err)
	}
	// fallback content that itself contains the text BODY[1] must not
	// poison itself — literal bytes are not key evidence.
	tricky := "see BODY[1]" // 11 bytes
	c, _ = newScriptedIMAP(seqRow("BODY[TEXT] {11}\r\n" + tricky) + end)
	if data, err := c.section(1, "1", true); err != nil || string(data) != tricky {
		t.Fatalf("literal-mention fallback data=%q err=%v", data, err)
	}
}

// TestSectionLosslessPolicyProbes pins the round-9 restructure: identity
// proof for answer rows, per-item evidence precedence, lossless duplicate
// handling, raw-scan parity between readers, and atom-only item names.
func TestSectionLosslessPolicyProbes(t *testing.T) {
	content := "content" // 7 bytes
	end := "a1 OK Fetch completed\r\n"
	uidRow := func(items string) string { return "* 2 FETCH (UID 101 " + items + ")\r\n" }

	refuseUID := func(name, wire string) {
		c, _ := newScriptedIMAP(wire)
		if data, err := c.sectionUID(101, "1", true); err == nil {
			t.Fatalf("%s: uid accepted %q", name, data)
		}
	}
	refuseSeq := func(name, wire string) {
		c, _ := newScriptedIMAP(wire)
		if data, err := c.section(1, "1", true); err == nil {
			t.Fatalf("%s: seq accepted %q", name, data)
		}
	}

	// Finding 1 — rows without UID proof never answer, however plausible.
	refuseUID("uid-missing", "* 2 FETCH (BODY[1] {7}\r\n"+content+")\r\n"+end)
	refuseUID("uid-nonnumeric", "* 2 FETCH (UID abc BODY[1] {7}\r\n"+content+")\r\n"+end)
	refuseUID("uid-nil", "* 2 FETCH (UID NIL BODY[1] {7}\r\n"+content+")\r\n"+end)
	refuseUID("uid-contradictory", "* 2 FETCH (UID 999 UID 101 BODY[1] {7}\r\n"+content+")\r\n"+end)
	// a contradictory-identity row must not even answer when content agrees.
	refuseUID("uid-contradictory-reverse", "* 2 FETCH (UID 101 UID 999 BODY[1] {7}\r\n"+content+")\r\n"+end)

	// Finding 2 — malformed exact evidence inside a valid exact row poisons,
	// in either item order; dangling in-row key likewise.
	refuseSeq("partial-then-exact", "* 1 FETCH (BODY[1]<0> NIL BODY[1] {7}\r\n"+content+")\r\n"+end)
	refuseSeq("exact-then-partial", "* 1 FETCH (BODY[1] {7}\r\n"+content+" BODY[1]<0> NIL)\r\n"+end)
	refuseUID("uid-partial-then-exact", uidRow("BODY[1]<0> NIL BODY[1] {7}\r\n"+content)+end)
	refuseSeq("dangling-in-row", "* 1 FETCH (BODY[1] {7}\r\n"+content+" BODY[1])\r\n"+end)
	refuseUID("uid-dangling-in-row", uidRow("BODY[1] {7}\r\n"+content+" BODY[1]")+end)

	// Finding 3 — lossless duplicates: contradictions fail closed in-row,
	// odd trailing items poison even when unrelated to the section.
	refuseSeq("in-row-contradiction", "* 1 FETCH (BODY[1] {7}\r\n"+content+" BODY[1] {7}\r\notherxx)\r\n"+end)
	refuseSeq("odd-trailing-item", "* 1 FETCH (BODY[1] {7}\r\n"+content+" X)\r\n"+end)
	refuseUID("uid-odd-trailing", uidRow("BODY[1] {7}\r\n"+content+" X")+end)
	refuseSeq("fallback-contradiction", "* 1 FETCH (BODY[TEXT] {3}\r\nabc BODY[TEXT] {3}\r\ndef)\r\n"+end)

	// Finding 4 — both readers scan raw rows with the same contract: a
	// shape-broken exact row poisons the seq reader exactly like the uid one.
	refuseSeq("seq-shapeless-exact", "* FETCH (BODY[1] NIL)\r\n* 1 FETCH (BODY[TEXT] {13}\r\nfallback text)\r\n"+end)
	refuseUID("uid-shapeless-exact", "* FETCH (BODY[1] NIL)\r\n"+uidRow("BODY[TEXT] {13}\r\nfallback text")+end)

	// Finding 5 — only atoms are item names: quoted or literal keys are
	// malformed exact evidence, never authoritative answers.
	refuseSeq("quoted-key", "* 1 FETCH (\"BODY[1]\" {7}\r\n"+content+")\r\n"+end)
	refuseSeq("literal-key", "* 1 FETCH ({7}\r\nBODY[1] {7}\r\n"+content+")\r\n"+end)
	refuseUID("uid-quoted-key", uidRow("\"BODY[1]\" {7}\r\n"+content)+end)

	// Positive controls: proven identity still answers in both readers.
	c, _ := newScriptedIMAP(uidRow("BODY[1] {7}\r\n" + content) + end)
	if data, err := c.sectionUID(101, "1", true); err != nil || string(data) != content {
		t.Fatalf("proven uid exact data=%q err=%v", data, err)
	}
	c, _ = newScriptedIMAP("* 1 FETCH (BODY[1] {7}\r\n" + content + ")\r\n" + end)
	if data, err := c.section(1, "1", true); err != nil || string(data) != content {
		t.Fatalf("seq exact data=%q err=%v", data, err)
	}
	// noise rows validly about other messages still skip without poison.
	c, _ = newScriptedIMAP("* 9 FETCH (UID 999 BODY[1] {7}\r\nnotmine)\r\n" + uidRow("BODY[1] {7}\r\n" + content) + end)
	if data, err := c.sectionUID(101, "1", true); err != nil || string(data) != content {
		t.Fatalf("uid noise-skip data=%q err=%v", data, err)
	}
}

func TestIdentityBoundaryProbes(t *testing.T) {
	content := "content" // 7 bytes
	end := "a1 OK Fetch completed\r\n"
	uidRow := func(items string) string { return "* 2 FETCH (UID 101 " + items + ")\r\n" }

	refuseUID := func(name, wire string) {
		c, _ := newScriptedIMAP(wire)
		if data, err := c.sectionUID(101, "1", true); err == nil {
			t.Fatalf("%s: uid accepted %q", name, data)
		}
	}
	refuseSeq := func(name, wire string) {
		c, _ := newScriptedIMAP(wire)
		if data, err := c.section(1, "1", true); err == nil {
			t.Fatalf("%s: seq accepted %q", name, data)
		}
	}

	// Finding 2 — unproven rows feed the poison and exact-presence record
	// even though they never answer: in-row contradictory exact duplicates
	// in an unproven row poison a response whose proven row is clean.
	refuseUID("unproven-contradiction-poisons",
		"* 2 FETCH (BODY[1] {7}\r\naaaaaaa BODY[1] {7}\r\nbbbbbbb)\r\n"+uidRow("BODY[1] {7}\r\n"+content)+end)
	// unproven exact evidence suppresses the fallback in either row order.
	refuseUID("unproven-exact-then-fallback",
		"* 2 FETCH (BODY[1] {7}\r\n"+content+")\r\n"+uidRow("BODY[TEXT] {13}\r\nfallback text")+end)
	refuseUID("fallback-then-unproven-exact",
		uidRow("BODY[TEXT] {13}\r\nfallback text")+"* 2 FETCH (BODY[1] {7}\r\n"+content+")\r\n"+end)
	// the seq reader suppresses identically: an exact row for a malformed
	// sequence identity is unproven evidence, never noise.
	refuseSeq("seq-unproven-exact-suppresses",
		"* 01 FETCH (BODY[1] {7}\r\n"+content+")\r\n* 1 FETCH (BODY[TEXT] {13}\r\nfallback text)\r\n"+end)

	// Finding 3 — strict nz-number identity boundaries in both readers.
	// UID 0 is not a valid identity: the row is unproven, so its partial
	// exact evidence poisons instead of vanishing as noise.
	refuseUID("uid-zero-partial-poisons",
		"* 2 FETCH (UID 0 BODY[1]<0> NIL)\r\n"+uidRow("BODY[TEXT] {13}\r\nfallback text")+end)
	refuseUID("uid-too-wide-partial-poisons",
		"* 2 FETCH (UID 4294967296 BODY[1]<0> NIL)\r\n"+uidRow("BODY[TEXT] {13}\r\nfallback text")+end)
	// leading-zero UIDs never attribute, so their rows never answer.
	refuseUID("uid-leading-zero", "* 2 FETCH (UID 0101 BODY[1] {7}\r\n"+content+")\r\n"+end)
	// the seq boundary parallel: non-canonical or out-of-range sequence
	// numbers are unproven evidence — never answers, never noise.
	refuseSeq("seq-leading-zero-answer", "* 01 FETCH (BODY[1] {7}\r\n"+content+")\r\n"+end)
	refuseSeq("seq-too-wide-suppresses",
		"* 4294967296 FETCH (BODY[1] {7}\r\n"+content+")\r\n* 1 FETCH (BODY[TEXT] {13}\r\nfallback text)\r\n"+end)
	refuseSeq("seq-zero-suppresses",
		"* 0 FETCH (BODY[1] {7}\r\n"+content+")\r\n* 1 FETCH (BODY[TEXT] {13}\r\nfallback text)\r\n"+end)

	// Positive controls: agreeing exact evidence across proven+unproven
	// rows is one answer; the fallback still answers when no exact
	// evidence exists anywhere.
	c, _ := newScriptedIMAP("* 2 FETCH (BODY[1] {7}\r\n" + content + ")\r\n" + uidRow("BODY[1] {7}\r\n"+content) + end)
	if data, err := c.sectionUID(101, "1", true); err != nil || string(data) != content {
		t.Fatalf("agreeing exact across rows data=%q err=%v", data, err)
	}
	c, _ = newScriptedIMAP(uidRow("BODY[TEXT] {13}\r\nfallback text") + end)
	if data, err := c.sectionUID(101, "1", true); err != nil || string(data) != "fallback text" {
		t.Fatalf("clean fallback data=%q err=%v", data, err)
	}
	// canonical maximal-width identities still attribute correctly.
	c, _ = newScriptedIMAP("* 1 FETCH (BODY[1] {7}\r\n" + content + ")\r\n" + end)
	if data, err := c.section(1, "1", true); err != nil || string(data) != content {
		t.Fatalf("canonical seq data=%q err=%v", data, err)
	}
}

func TestIdentityConsumerLosslessProbes(t *testing.T) {
	end := "a1 OK Fetch completed\r\n"
	env := "\"Wed\" \"gate hello\" ((\"Alice\" NIL \"alice\" \"fixture.local\")) NIL NIL NIL NIL NIL NIL \"<m1@fixture>\""
	bs := "(\"TEXT\" \"PLAIN\" NIL NIL NIL \"7BIT\" 11 1)"

	// uidForSeq — contradictory duplicate UIDs fail closed in BOTH orders:
	// the resolution targets mutation commands and may never pick one.
	for _, wire := range []string{
		"* 1 FETCH (UID 999 UID 101)\r\n" + end,
		"* 1 FETCH (UID 101 UID 999)\r\n" + end,
	} {
		c, _ := newScriptedIMAP(wire)
		if uid, err := c.uidForSeq(1); err == nil {
			t.Fatalf("uidForSeq contradictory accepted %d from %q", uid, wire)
		}
	}
	// quoted and literal numeric UIDs are not protocol atoms.
	for name, wire := range map[string]string{
		"quoted":  "* 1 FETCH (UID \"101\")\r\n" + end,
		"literal": "* 1 FETCH (UID {3}\r\n101)\r\n" + end,
		"zero":    "* 1 FETCH (UID 0)\r\n" + end,
		"leading": "* 1 FETCH (UID 0101)\r\n" + end,
		"wide":    "* 1 FETCH (UID 4294967296)\r\n" + end,
	} {
		c, _ := newScriptedIMAP(wire)
		if uid, err := c.uidForSeq(1); err == nil {
			t.Fatalf("uidForSeq %s accepted %d", name, uid)
		}
	}
	// positive control: one canonical atom resolves.
	c, _ := newScriptedIMAP("* 1 FETCH (UID 101)\r\n" + end)
	if uid, err := c.uidForSeq(1); err != nil || uid != 101 {
		t.Fatalf("uidForSeq canonical uid=%d err=%v", uid, err)
	}

	// envelopeForUID — contradictory identity is no proof in either order.
	for _, wire := range []string{
		"* 2 FETCH (UID 999 UID 101 ENVELOPE (" + env + "))\r\n" + end,
		"* 2 FETCH (UID 101 UID 999 ENVELOPE (" + env + "))\r\n" + end,
	} {
		c, _ := newScriptedIMAP(wire)
		if h, err := c.envelopeForUID(101); err == nil {
			t.Fatalf("envelopeForUID contradictory accepted %+v", h)
		}
	}
	// positive control: clean proof still answers.
	c, _ = newScriptedIMAP("* 2 FETCH (UID 101 ENVELOPE (" + env + "))\r\n" + end)
	if h, err := c.envelopeForUID(101); err != nil || h.UID != 101 {
		t.Fatalf("envelopeForUID canonical h=%+v err=%v", h, err)
	}

	// structureUID — contradictory identity is no proof in either order.
	for _, wire := range []string{
		"* 2 FETCH (UID 999 UID 101 BODYSTRUCTURE " + bs + ")\r\n" + end,
		"* 2 FETCH (UID 101 UID 999 BODYSTRUCTURE " + bs + ")\r\n" + end,
	} {
		c, _ := newScriptedIMAP(wire)
		if root, err := c.structureUID(101); err == nil {
			t.Fatalf("structureUID contradictory accepted %v", root)
		}
	}
	// positive control: clean proof still answers.
	c, _ = newScriptedIMAP("* 2 FETCH (UID 101 BODYSTRUCTURE " + bs + ")\r\n" + end)
	if root, err := c.structureUID(101); err != nil || root == nil {
		t.Fatalf("structureUID canonical root=%v err=%v", root, err)
	}
}
