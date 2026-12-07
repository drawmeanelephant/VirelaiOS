package main

// actions_test.go — the M227a host protocol half: UID action commands,
// capability gates and fallbacks, APPEND's continuation literal, threaded
// reply/forward composition, server NO/BAD refusals, consent, and cache
// coherence. Every session is a recorded transcript over fakeConn.

import (
	"strings"
	"testing"
)

func actionScript(caps string, tail string) string {
	return "* OK fixture ready\r\n" +
		"a1 OK Login completed\r\n" +
		"* 3 EXISTS\r\n" +
		"a2 OK [READ-WRITE] Select completed\r\n" +
		"* CAPABILITY " + caps + "\r\n" +
		"a3 OK Capability completed\r\n" +
		"* 1 FETCH (UID 101)\r\n" +
		"a4 OK Fetch completed\r\n" + tail
}

func newActionClient(t *testing.T, caps, tail string) (*imapClient, *fakeConn) {
	t.Helper()
	c, fc := newScriptedIMAP(actionScript(caps, tail))
	if err := c.greeting(); err != nil {
		t.Fatalf("greeting: %v", err)
	}
	if err := c.login("gate", "gate-pass"); err != nil {
		t.Fatalf("login: %v", err)
	}
	if exists, err := c.selectBox("INBOX"); err != nil || exists != 3 {
		t.Fatalf("select exists=%d err=%v", exists, err)
	}
	return c, fc
}

func actionUID(t *testing.T, c *imapClient) (map[string]bool, int) {
	t.Helper()
	caps, err := c.capabilities()
	if err != nil {
		t.Fatalf("capabilities: %v", err)
	}
	uid, err := c.uidForSeq(1)
	if err != nil || uid != 101 {
		t.Fatalf("uid=%d err=%v", uid, err)
	}
	return caps, uid
}

func TestCapabilityAndUIDDecode(t *testing.T) {
	c, fc := newActionClient(t, "IMAP4rev1 UIDPLUS MOVE", "a5 OK done\r\n")
	caps, _ := actionUID(t, c)
	if !caps["move"] || !caps["uidplus"] || !caps["imap4rev1"] || caps["missing"] {
		t.Fatalf("caps %+v", caps)
	}
	w := allWrites(fc)
	for _, want := range []string{"a3 CAPABILITY\r\n", "a4 FETCH 1 (UID)\r\n"} {
		if !strings.Contains(w, want) {
			t.Fatalf("write %q missing from %q", want, w)
		}
	}
}

func TestFlagCopyMoveWireForms(t *testing.T) {
	c, fc := newActionClient(t, "IMAP4rev1 UIDPLUS MOVE",
		"a5 OK Store completed\r\na6 OK Copy completed\r\na7 OK Move completed\r\n")
	_, uid := actionUID(t, c)
	if err := c.uidStoreFlags(uid, "+", "\\Seen"); err != nil {
		t.Fatalf("store: %v", err)
	}
	if err := c.uidCopy(uid, "Sent"); err != nil {
		t.Fatalf("copy: %v", err)
	}
	if err := c.uidMove(uid, "Trash"); err != nil {
		t.Fatalf("move: %v", err)
	}
	w := allWrites(fc)
	for _, want := range []string{
		"a5 UID STORE 101 +FLAGS.SILENT (\\Seen)\r\n",
		"a6 UID COPY 101 \"Sent\"\r\n",
		"a7 UID MOVE 101 \"Trash\"\r\n",
	} {
		if !strings.Contains(w, want) {
			t.Fatalf("write %q missing from %q", want, w)
		}
	}
}

func TestMoveUIDPLUSFallbackAndMissingCapability(t *testing.T) {
	// No MOVE, but UIDPLUS: COPY + STORE \Deleted + UID EXPUNGE is the only
	// safe fallback shape.
	c, fc := newActionClient(t, "IMAP4rev1 UIDPLUS",
		"a5 OK Copy completed\r\na6 OK Store completed\r\na7 OK Expunge completed\r\n")
	caps, uid := actionUID(t, c)
	attempted, err := moveWithCaps(c, caps, uid, "Trash", "move")
	if err != nil || !attempted {
		t.Fatalf("fallback attempted=%v err=%v", attempted, err)
	}
	w := allWrites(fc)
	for _, want := range []string{
		"a5 UID COPY 101 \"Trash\"\r\n",
		"a6 UID STORE 101 +FLAGS.SILENT (\\Deleted)\r\n",
		"a7 UID EXPUNGE 101\r\n",
	} {
		if !strings.Contains(w, want) {
			t.Fatalf("fallback write %q missing from %q", want, w)
		}
	}

	// Neither MOVE nor UIDPLUS: the refusal happens before any mutating
	// command — plain EXPUNGE would be unsafe on other deleted mail.
	c2, fc2 := newActionClient(t, "IMAP4rev1", "")
	caps2, uid2 := actionUID(t, c2)
	before := allWrites(fc2)
	attempted, err = moveWithCaps(c2, caps2, uid2, "Trash", "move")
	if err == nil || err.Error() != "gomail: refuse move capability" || attempted {
		t.Fatalf("missing capability attempted=%v err=%v", attempted, err)
	}
	if allWrites(fc2) != before {
		t.Fatalf("capability refusal wrote bytes: %q", allWrites(fc2))
	}
}

func TestPermanentDeleteWireForm(t *testing.T) {
	c, fc := newActionClient(t, "IMAP4rev1 UIDPLUS MOVE",
		"a5 OK Store completed\r\na6 OK Expunge completed\r\n")
	_, uid := actionUID(t, c)
	if err := c.uidStoreFlags(uid, "+", "\\Deleted"); err != nil {
		t.Fatalf("store deleted: %v", err)
	}
	if err := c.uidExpunge(uid); err != nil {
		t.Fatalf("uid expunge: %v", err)
	}
	w := allWrites(fc)
	if !strings.Contains(w, "a5 UID STORE 101 +FLAGS.SILENT (\\Deleted)\r\n") ||
		!strings.Contains(w, "a6 UID EXPUNGE 101\r\n") {
		t.Fatalf("permanent delete wire %q", w)
	}
}

func TestDeleteConsentPrecedesDial(t *testing.T) {
	err := runDelete(Config{}, "INBOX", 1, true, false)
	if err == nil || err.Error() != "gomail: refuse delete consent" {
		t.Fatalf("consent err=%v", err)
	}
}

func TestAppendContinuationLiteral(t *testing.T) {
	msg := []byte("From: gate@fixture.local\r\n\r\nhello\r\n")
	c, fc := newScriptedIMAP("+ Ready for literal data\r\na1 OK Append completed\r\n")
	if err := c.appendMessage("Drafts", []string{"\\Draft"}, msg); err != nil {
		t.Fatalf("append: %v", err)
	}
	want := "a1 APPEND \"Drafts\" (\\Draft) {" + itoa(int64(len(msg))) + "}\r\n" + string(msg) + "\r\n"
	if allWrites(fc) != want {
		t.Fatalf("append write\n%q\nwant\n%q", allWrites(fc), want)
	}
}

func TestActionServerNOandBAD(t *testing.T) {
	// One NO/BAD shape for each mutating protocol verb: the server's own
	// status text rides the named refusal and never reports success.
	for _, tc := range []struct {
		name   string
		run    func(*imapClient) error
		script string
		want   string
	}{
		{"store-no", func(c *imapClient) error { return c.uidStoreFlags(101, "+", "\\Seen") },
			"a1 NO cannot store\r\n", "store refused: NO cannot store"},
		{"copy-bad", func(c *imapClient) error { return c.uidCopy(101, "Sent") },
			"a1 BAD bad copy\r\n", "copy refused: BAD bad copy"},
		{"move-no", func(c *imapClient) error { return c.uidMove(101, "Trash") },
			"a1 NO move failed\r\n", "move refused: NO move failed"},
		{"expunge-no", func(c *imapClient) error { return c.uidExpunge(101) },
			"a1 NO expunge failed\r\n", "expunge refused: NO expunge failed"},
	} {
		c, _ := newScriptedIMAP(tc.script)
		err := tc.run(c)
		if err == nil || !strings.Contains(err.Error(), tc.want) {
			t.Fatalf("%s err=%v want %q", tc.name, err, tc.want)
		}
	}

	// APPEND can refuse instead of the continuation, or answer BAD after it.
	c, _ := newScriptedIMAP("a1 NO mailbox full\r\n")
	if err := c.appendMessage("Sent", nil, []byte("x")); err == nil ||
		!strings.Contains(err.Error(), "append refused: NO mailbox full") {
		t.Fatalf("append NO err=%v", err)
	}
	c2, _ := newScriptedIMAP("+ go\r\na1 BAD bad literal\r\n")
	if err := c2.appendMessage("Sent", nil, []byte("x")); err == nil ||
		!strings.Contains(err.Error(), "append refused: BAD bad literal") {
		t.Fatalf("append BAD err=%v", err)
	}
}

func composeScript() string {
	body := "line one of the gate body\r\nsecond line"
	env := "\"Wed, 21 Oct 2026 10:00:00 +0000\" \"gate hello\" " +
		"((\"Alice\" NIL \"alice\" \"fixture.local\")) NIL NIL " +
		"((\"Gate\" NIL \"gate\" \"fixture.local\")) " +
		"((\"Carol\" NIL \"carol\" \"fixture.local\")) NIL " +
		"\"<parent@fixture>\" \"<m1@fixture>\""
	return "* OK fixture ready\r\n" +
		"a1 OK Login completed\r\n" +
		"* 3 EXISTS\r\n" +
		"a2 OK [READ-WRITE] Select completed\r\n" +
		"* 1 FETCH (UID 101 ENVELOPE (" + env + "))\r\n" +
		"a3 OK Fetch completed\r\n" +
		"* 1 FETCH (BODYSTRUCTURE (\"TEXT\" \"PLAIN\" NIL NIL NIL \"7BIT\" " + itoa(int64(len(body))) + " 2))\r\n" +
		"a4 OK Fetch completed\r\n" +
		"* 1 FETCH (BODY[TEXT] {" + itoa(int64(len(body))) + "}\r\n" + body + ")\r\n" +
		"a5 OK Fetch completed\r\n"
}

func TestLoadComposableAndReplyAllComposition(t *testing.T) {
	c, fc := newScriptedIMAP(composeScript())
	if err := c.greeting(); err != nil {
		t.Fatalf("greeting: %v", err)
	}
	if err := c.login("gate", "gate-pass"); err != nil {
		t.Fatalf("login: %v", err)
	}
	h, mime, data, err := loadComposable(c, "INBOX", 1)
	if err != nil {
		t.Fatalf("loadComposable: %v", err)
	}
	if mime != "text/plain" || !strings.Contains(string(data), "second line") {
		t.Fatalf("body mime=%q data=%q", mime, data)
	}
	if h.FromAddr != "alice@fixture.local" || h.MessageID != "<m1@fixture>" ||
		h.InReplyTo != "<parent@fixture>" || len(h.To) != 1 || len(h.Cc) != 1 {
		t.Fatalf("envelope %+v", h)
	}
	to := replyRecipients(h, true, "gate@fixture.local")
	if len(to) != 2 || to[0] != "alice@fixture.local" || to[1] != "carol@fixture.local" {
		t.Fatalf("reply-all recipients %v", to)
	}
	if to := replyRecipients(h, false, "gate@fixture.local"); len(to) != 1 || to[0] != "alice@fixture.local" {
		t.Fatalf("reply recipients %v", to)
	}
	extra, err := threadingHeaders(h, "reply")
	if err != nil {
		t.Fatalf("threadingHeaders: %v", err)
	}
	body := composeReplyBody("thanks", h, mime, data)
	msgb, err := buildMessageWithHeaders("gate@fixture.local", to,
		subjectWithPrefix("Re:", h.Subject), body, nil, extra)
	if err != nil {
		t.Fatalf("build reply: %v", err)
	}
	msg := string(msgb)
	for _, want := range []string{
		"Subject: Re: gate hello\r\n",
		"In-Reply-To: <m1@fixture>\r\n",
		"References: <parent@fixture> <m1@fixture>\r\n",
		"thanks\r\n\r\nOn Wed, 21 Oct 2026 10:00:00 +0000, Alice wrote:\r\n",
		"> line one of the gate body\r\n> second line",
	} {
		if !strings.Contains(msg, want) {
			t.Fatalf("reply message missing %q in\n%q", want, msg)
		}
	}
	w := allWrites(fc)
	if !strings.Contains(w, "a3 FETCH 1:1 (UID ENVELOPE)\r\n") ||
		!strings.Contains(w, "a4 FETCH 1 (BODYSTRUCTURE)\r\n") ||
		!strings.Contains(w, "a5 FETCH 1 (BODY[TEXT])\r\n") {
		t.Fatalf("compose imap wire %q", w)
	}
}

func TestReplyAllSMTPWire(t *testing.T) {
	h := Header{
		From: "Alice", FromAddr: "alice@fixture.local", Subject: "gate hello",
		Date: "Wed", To: []string{"gate@fixture.local"}, Cc: []string{"carol@fixture.local"},
		MessageID: "<m1@fixture>", InReplyTo: "<parent@fixture>",
	}
	to := replyRecipients(h, true, "gate@fixture.local")
	extra, err := threadingHeaders(h, "reply")
	if err != nil {
		t.Fatalf("threadingHeaders: %v", err)
	}
	msg, err := buildMessageWithHeaders("gate@fixture.local", to, subjectWithPrefix("Re:", h.Subject),
		composeReplyBody("thanks", h, "text/plain", []byte("original body")), nil, extra)
	if err != nil {
		t.Fatalf("build reply smtp: %v", err)
	}
	script := "220 ready\r\n250 ehlo\r\n235 auth\r\n250 sender\r\n" +
		"250 rcpt one\r\n250 rcpt two\r\n354 data\r\n250 queued\r\n221 bye\r\n"
	fc := &fakeConn{reads: []byte(script)}
	s := newSMTP(fc)
	s.now = func() int64 { return 0 }
	if err := s.hello("gate", "gate-pass"); err != nil {
		t.Fatalf("hello: %v", err)
	}
	if err := s.submit("gate@fixture.local", to, msg); err != nil {
		t.Fatalf("submit: %v", err)
	}
	w := allWrites(fc)
	for _, want := range []string{
		"RCPT TO:<alice@fixture.local>\r\n", "RCPT TO:<carol@fixture.local>\r\n",
		"In-Reply-To: <m1@fixture>\r\n", "References: <parent@fixture> <m1@fixture>\r\n",
		"> original body",
	} {
		if !strings.Contains(w, want) {
			t.Fatalf("smtp reply wire missing %q in %q", want, w)
		}
	}
}

func TestForwardComposition(t *testing.T) {
	h := Header{
		From: "Alice", FromAddr: "alice@fixture.local", Subject: "gate hello",
		Date: "Wed", To: []string{"gate@fixture.local"}, MessageID: "<m1@fixture>",
	}
	extra, err := threadingHeaders(h, "forward")
	if err != nil {
		t.Fatalf("threadingHeaders: %v", err)
	}
	msgb, err := buildMessageWithHeaders("gate@fixture.local", []string{"bob@fixture.local"},
		subjectWithPrefix("Fwd:", h.Subject), composeForwardBody("fyi", h, "text/plain", []byte("original body")), nil, extra)
	if err != nil {
		t.Fatalf("build forward: %v", err)
	}
	msg := string(msgb)
	for _, want := range []string{
		"Subject: Fwd: gate hello\r\n", "In-Reply-To: <m1@fixture>\r\n",
		"References: <m1@fixture>\r\n", "fyi\r\n\r\n--- forwarded message ---\r\n",
		"From: Alice\r\n", "> original body",
	} {
		if !strings.Contains(msg, want) {
			t.Fatalf("forward missing %q in\n%q", want, msg)
		}
	}
	// The forward verb's protocol half is the same recorded SMTP shape:
	// one recipient, threading headers inside DATA, queued before success.
	fc := &fakeConn{reads: []byte(smtpScript())}
	smtp := newSMTP(fc)
	smtp.now = func() int64 { return 0 }
	if err := smtp.hello("gate", "gate-pass"); err != nil {
		t.Fatalf("forward smtp hello: %v", err)
	}
	if err := smtp.submit("gate@fixture.local", []string{"bob@fixture.local"}, []byte(msg)); err != nil {
		t.Fatalf("forward smtp submit: %v", err)
	}
	w := allWrites(fc)
	if !strings.Contains(w, "RCPT TO:<bob@fixture.local>\r\n") ||
		!strings.Contains(w, "Subject: Fwd: gate hello\r\n") ||
		!strings.Contains(w, "In-Reply-To: <m1@fixture>\r\n") {
		t.Fatalf("forward smtp wire %q", w)
	}

	// No Message-ID means no invented threading headers.
	if _, err := threadingHeaders(Header{Subject: "x"}, "reply"); err == nil ||
		err.Error() != "gomail: refuse reply no-message-id" {
		t.Fatalf("missing id err=%v", err)
	}
}

func TestFlagValidationAndCacheInvalidation(t *testing.T) {
	if op, flag, canon, err := canonicalFlagOp("+SEEN"); err != nil || op != "+" || flag != "\\Seen" || canon != "+seen" {
		t.Fatalf("canonical flag %q %q %q %v", op, flag, canon, err)
	}
	if _, _, _, err := canonicalFlagOp("+deleted"); err == nil || err.Error() != "gomail: refuse flag +deleted" {
		t.Fatalf("deleted flag err=%v", err)
	}

	f := swapCache(t)
	f.put("HDRS", "INBOX\t1\tAlice\tgate hello\tWed\nSent\t1\tme\tsent\tWed\n")
	f.put("BODIES", "@INBOX\t1\t1\ttext/plain\t4\nbody\n@Sent\t1\t1\ttext/plain\t4\nsent\n")
	cacheInvalidateBox("INBOX")
	if rows := cacheHdrsFor("INBOX"); len(rows) != 0 {
		t.Fatalf("INBOX headers survived %+v", rows)
	}
	if rows := cacheHdrsFor("Sent"); len(rows) != 1 {
		t.Fatalf("Sent headers dropped %+v", rows)
	}
	if _, ok := cacheGetBody("INBOX", 1); ok {
		t.Fatal("INBOX body survived invalidation")
	}
	if _, ok := cacheGetBody("Sent", 1); !ok {
		t.Fatal("Sent body dropped by invalidation")
	}
}

func TestParseActionArgs(t *testing.T) {
	for _, tc := range []struct {
		args []string
		verb string
		all  bool
		exp  bool
		conf bool
		file string
	}{
		{[]string{"--confirm", "--expunge", "delete", "INBOX", "1"}, "delete", false, true, true, ""},
		{[]string{"--all", "reply", "1"}, "reply", true, false, false, ""},
		{[]string{"--file=/host/D", "append", "Drafts"}, "append", false, false, false, "/host/D"},
	} {
		o, ok := parseArgs(tc.args)
		if !ok || o.verb != tc.verb || o.all != tc.all || o.expunge != tc.exp || o.confirm != tc.conf || o.file != tc.file {
			t.Fatalf("parse %v = %+v ok=%v", tc.args, o, ok)
		}
	}
	mbox, seq, rest, ok := parseMsgSeqArgs([]string{"INBOX", "2", "Sent"})
	if !ok || mbox != "INBOX" || seq != 2 || len(rest) != 1 || rest[0] != "Sent" {
		t.Fatalf("parseMsgSeqArgs %q %d %v %v", mbox, seq, rest, ok)
	}
	mbox, seq, rest, ok = parseMsgSeqArgs([]string{"2", "Sent"})
	if !ok || mbox != "" || seq != 2 || len(rest) != 1 {
		t.Fatalf("parseMsgSeqArgs remembered %q %d %v %v", mbox, seq, rest, ok)
	}
}

func TestAppendContinuationToleratesUntagged(t *testing.T) {
	msg := []byte("From: gate@fixture.local\r\n\r\nhello\r\n")
	script := "* 2 EXISTS\r\n* 1 RECENT\r\n+ Ready for literal data\r\na1 OK Append completed\r\n"
	c, fc := newScriptedIMAP(script)
	if err := c.appendMessage("Drafts", []string{"\\Draft"}, msg); err != nil {
		t.Fatalf("append with legal untagged data: %v", err)
	}
	want := "a1 APPEND \"Drafts\" (\\Draft) {" + itoa(int64(len(msg))) + "}\r\n" + string(msg) + "\r\n"
	if allWrites(fc) != want {
		t.Fatalf("append write\n%q\nwant\n%q", allWrites(fc), want)
	}
}

func TestAppendContinuationAndTaggedFreeText(t *testing.T) {
	msg := []byte("From: gate@fixture.local\r\n\r\nhello\r\n")
	script := "* 2 EXISTS\r\n+ ready) {4}\r\na1 OK appended) {3}\r\n"
	c, fc := newScriptedIMAP(script)
	if err := c.appendMessage("Drafts", []string{"\\Draft"}, msg); err != nil {
		t.Fatalf("append with legal continuation/tagged free text: %v", err)
	}
	want := "a1 APPEND \"Drafts\" (\\Draft) {" + itoa(int64(len(msg))) + "}\r\n" + string(msg) + "\r\n"
	if allWrites(fc) != want {
		t.Fatalf("append write\n%q\nwant\n%q", allWrites(fc), want)
	}
}

func TestAppendUntaggedStatusCurlyTailBeforeContinuation(t *testing.T) {
	msg := []byte("From: gate@fixture.local\r\n\r\nhello\r\n")
	script := "* OK still here {4}\r\n+ go\r\na1 OK Append completed\r\n"
	c, fc := newScriptedIMAP(script)
	if err := c.appendMessage("Drafts", []string{"\\Draft"}, msg); err != nil {
		t.Fatalf("append after untagged status free text: %v", err)
	}
	want := "a1 APPEND \"Drafts\" (\\Draft) {" + itoa(int64(len(msg))) + "}\r\n" + string(msg) + "\r\n"
	if allWrites(fc) != want {
		t.Fatalf("append write\n%q\nwant\n%q", allWrites(fc), want)
	}
}

func TestAppendContinuationToleratesStructuredLiteral(t *testing.T) {
	msg := []byte("From: gate@fixture.local\r\n\r\nhello\r\n")
	script := "* LIST (\\HasNoChildren) \"/\" {5}\r\nINBOX\r\n+ go\r\na1 OK Append completed\r\n"
	c, fc := newScriptedIMAP(script)
	if err := c.appendMessage("Drafts", []string{"\\Draft"}, msg); err != nil {
		t.Fatalf("append after structured untagged literal: %v", err)
	}
	want := "a1 APPEND \"Drafts\" (\\Draft) {" + itoa(int64(len(msg))) + "}\r\n" + string(msg) + "\r\n"
	if allWrites(fc) != want {
		t.Fatalf("append write\n%q\nwant\n%q", allWrites(fc), want)
	}
}

func TestAppendContinuationBadCharsetLiteral(t *testing.T) {
	msg := []byte("From: gate@fixture.local\r\n\r\nhello\r\n")
	script := "+ [BADCHARSET ({5}\r\nUTF-8)] go\r\na1 OK Append completed\r\n"
	c, fc := newScriptedIMAP(script)
	if err := c.appendMessage("Drafts", []string{"\\Draft"}, msg); err != nil {
		t.Fatalf("append after continuation BADCHARSET literal: %v", err)
	}
	want := "a1 APPEND \"Drafts\" (\\Draft) {" + itoa(int64(len(msg))) + "}\r\n" + string(msg) + "\r\n"
	if allWrites(fc) != want {
		t.Fatalf("append write\n%q\nwant\n%q", allWrites(fc), want)
	}
}

func TestCapabilityAndUIDFixedStringsCaseInsensitive(t *testing.T) {
	script := "* OK fixture ready\r\n" +
		"a1 OK Login completed\r\n" +
		"* 3 EXISTS\r\n" +
		"a2 OK [READ-WRITE] Select completed\r\n" +
		"* capability imap4rev1 uidplus move\r\n" +
		"a3 OK Capability completed\r\n" +
		"* 1 FETCH (uid 101)\r\n" +
		"a4 OK Fetch completed\r\n"
	c, _ := newScriptedIMAP(script)
	if err := c.greeting(); err != nil {
		t.Fatalf("greeting: %v", err)
	}
	if err := c.login("gate", "gate-pass"); err != nil {
		t.Fatalf("login: %v", err)
	}
	if _, err := c.selectBox("INBOX"); err != nil {
		t.Fatalf("select: %v", err)
	}
	caps, err := c.capabilities()
	if err != nil {
		t.Fatalf("lower-case capability row: %v", err)
	}
	if !caps["move"] || !caps["uidplus"] {
		t.Fatalf("caps %+v", caps)
	}
	uid, err := c.uidForSeq(1)
	if err != nil || uid != 101 {
		t.Fatalf("lower-case uid item uid=%d err=%v", uid, err)
	}
}

func TestServerDerivedSubjectCannotSplitOutgoingHeaders(t *testing.T) {
	h := Header{
		FromAddr: "alice@fixture.local", Subject: "gate hello\r\nX-Injected: yes",
		MessageID: "<m1@fixture.local>",
	}
	extra, err := threadingHeaders(h, "reply")
	if err != nil {
		t.Fatalf("threadingHeaders: %v", err)
	}
	_, err = buildMessageWithHeaders("gate@fixture.local", []string{"alice@fixture.local"},
		subjectWithPrefix("Re:", h.Subject), "body", nil, extra)
	if err == nil || !strings.Contains(err.Error(), "subject header") {
		t.Fatalf("hostile subject err=%v, want named header refusal", err)
	}

	if _, err := threadingHeaders(Header{MessageID: "<m1@fixture>\x7f"}, "reply"); err == nil {
		t.Fatal("control byte in Message-ID accepted")
	}
}

func TestMutationIdentityAcceptsProvenUID(t *testing.T) {
	env := "\"Wed\" \"gate hello\" ((\"Alice\" NIL \"alice\" \"fixture.local\")) NIL NIL NIL NIL NIL NIL \"<m1@fixture>\""
	script := "* 3 EXISTS\r\n* OK [UIDVALIDITY 7] UIDs valid\r\na1 OK Select completed\r\n" +
		"* 1 FETCH (UID 101 ENVELOPE (" + env + "))\r\na2 OK Fetch completed\r\n"
	c, _ := newScriptedIMAP(script)
	if _, err := c.selectBox("INBOX"); err != nil {
		t.Fatalf("select: %v", err)
	}
	if c.uidValidity != 7 {
		t.Fatalf("uidvalidity=%d", c.uidValidity)
	}
	if err := validateMutationIdentity(c, cachedHdr{box: "INBOX", seq: 1, uid: 101, uidv: 7}); err != nil {
		t.Fatalf("proven identity refused: %v", err)
	}
}

func TestMutationIdentityRefusesStaleCachedRow(t *testing.T) {
	// The cached row names UID 101 in UIDVALIDITY generation 7. A mailbox
	// whose generation moved to 8 is not revalidated and no mutation command
	// may follow the stale row.
	script := "* 8 EXISTS\r\n* OK [UIDVALIDITY 8] UIDs valid\r\na1 OK Select completed\r\n"
	c, fc := newScriptedIMAP(script)
	if _, err := c.selectBox("INBOX"); err != nil {
		t.Fatalf("select: %v", err)
	}
	err := validateMutationIdentity(c, cachedHdr{box: "INBOX", seq: 1, uid: 101, uidv: 7})
	if err == nil || err.Error() != "gomail: refuse stale message" {
		t.Fatalf("uidvalidity mismatch err=%v", err)
	}
	if strings.Contains(allWrites(fc), "UID STORE") || strings.Contains(allWrites(fc), "UID MOVE") {
		t.Fatalf("mutation followed stale row: %q", allWrites(fc))
	}

	// Same generation, but the UID no longer resolves: equally unproven.
	script = "* 8 EXISTS\r\n* OK [UIDVALIDITY 7] UIDs valid\r\na1 OK Select completed\r\n" +
		"a2 OK Fetch completed\r\n"
	c, fc = newScriptedIMAP(script)
	if _, err := c.selectBox("INBOX"); err != nil {
		t.Fatalf("select: %v", err)
	}
	err = validateMutationIdentity(c, cachedHdr{box: "INBOX", seq: 1, uid: 101, uidv: 7})
	if err == nil || err.Error() != "gomail: refuse stale message" {
		t.Fatalf("missing uid err=%v", err)
	}
	if !strings.Contains(allWrites(fc), "UID FETCH 101 (UID ENVELOPE)\r\n") {
		t.Fatalf("identity revalidation wire %q", allWrites(fc))
	}
}

// swapIMAPDial routes the production dial seam at one scripted client for
// the duration of a test, so runMoveIdentity/runDeleteIdentity/prefillAction
// run end-to-end without a socket.
func swapIMAPDial(t *testing.T, c *imapClient) {
	t.Helper()
	old := imapDial
	imapDial = func(Config) (*imapClient, error) { return c, nil }
	t.Cleanup(func() { imapDial = old })
}

func TestSelectUIDVALIDITYCaseInsensitive(t *testing.T) {
	// RFC 3501's atom rule: a compliant lowercase response code carries the
	// same meaning. Before the fix this parsed as 0, and the cache reader
	// then dropped every freshly fetched row as identity-less.
	script := "* 3 EXISTS\r\n* OK [uidvalidity 7] UIDs valid\r\na1 OK Select completed\r\n"
	c, _ := newScriptedIMAP(script)
	if _, err := c.selectBox("INBOX"); err != nil {
		t.Fatalf("select: %v", err)
	}
	if c.uidValidity != 7 {
		t.Fatalf("lowercase uidvalidity parsed as %d", c.uidValidity)
	}
	script = "* 3 EXISTS\r\n* OK [UidValidity 42] UIDs valid\r\na1 OK Select completed\r\n"
	c, _ = newScriptedIMAP(script)
	if _, err := c.selectBox("INBOX"); err != nil {
		t.Fatalf("select mixed: %v", err)
	}
	if c.uidValidity != 42 {
		t.Fatalf("mixed-case uidvalidity parsed as %d", c.uidValidity)
	}
}

func staleSelectScript(uidvalidityLine, tail string) string {
	return "* 8 EXISTS\r\n" + uidvalidityLine + "\r\na1 OK Select completed\r\n" +
		"* CAPABILITY IMAP4rev1 UIDPLUS MOVE\r\na2 OK Capability completed\r\n" + tail
}

func TestRunMoveDeleteIdentityRefuseStaleEndToEnd(t *testing.T) {
	swapCache(t)
	row := cachedHdr{box: "INBOX", seq: 1, uid: 101, uidv: 7}

	// UIDVALIDITY moved on: the cached row is memory of another generation.
	// Neither verb may emit one mutating command.
	c, fc := newScriptedIMAP(staleSelectScript("* OK [UIDVALIDITY 8] UIDs valid", ""))
	swapIMAPDial(t, c)
	err := runMoveIdentity(Config{}, row, "Trash")
	if err == nil || err.Error() != "gomail: refuse stale message" {
		t.Fatalf("move uidvalidity err=%v", err)
	}
	if w := allWrites(fc); strings.Contains(w, "UID MOVE") || strings.Contains(w, "UID COPY") ||
		strings.Contains(w, "UID STORE") || strings.Contains(w, "UID FETCH") {
		t.Fatalf("move mutation/probe followed stale row: %q", w)
	}

	c, fc = newScriptedIMAP(staleSelectScript("* OK [UIDVALIDITY 8] UIDs valid", ""))
	swapIMAPDial(t, c)
	err = runDeleteIdentity(Config{}, row, false, true)
	if err == nil || err.Error() != "gomail: refuse stale message" {
		t.Fatalf("delete uidvalidity err=%v", err)
	}
	if w := allWrites(fc); strings.Contains(w, "UID MOVE") || strings.Contains(w, "UID COPY") ||
		strings.Contains(w, "UID STORE") || strings.Contains(w, "UID FETCH") {
		t.Fatalf("delete mutation/probe followed stale row: %q", w)
	}

	// Same generation but the UID no longer resolves: equally unproven, and
	// the probe is the only non-mutating fetch allowed on the wire.
	c, fc = newScriptedIMAP(staleSelectScript("* OK [UIDVALIDITY 7] UIDs valid", "a3 OK Fetch completed\r\n"))
	swapIMAPDial(t, c)
	err = runDeleteIdentity(Config{}, row, false, true)
	if err == nil || err.Error() != "gomail: refuse stale message" {
		t.Fatalf("delete missing-uid err=%v", err)
	}
	w := allWrites(fc)
	if !strings.Contains(w, "UID FETCH 101 (UID ENVELOPE)\r\n") {
		t.Fatalf("identity probe missing from %q", w)
	}
	if strings.Contains(w, "UID MOVE") || strings.Contains(w, "UID COPY") || strings.Contains(w, "UID STORE") {
		t.Fatalf("delete mutation followed stale row: %q", w)
	}
}

func TestRunDeleteIdentityMutatesRevalidatedUID(t *testing.T) {
	swapCache(t)
	// Cached row says seq 1/UID 101; the server now keeps UID 101 at seq 2
	// (a replacement occupies seq 1). The mutation must still address UID
	// 101 — never whatever the stale seq would have resolved to.
	env := "\"Wed\" \"gate hello\" ((\"Alice\" NIL \"alice\" \"fixture.local\")) NIL NIL NIL NIL NIL NIL \"<m1@fixture>\""
	script := staleSelectScript("* OK [UIDVALIDITY 7] UIDs valid",
		"* 2 FETCH (UID 101 ENVELOPE ("+env+"))\r\na3 OK Fetch completed\r\na4 OK Move completed\r\n")
	c, fc := newScriptedIMAP(script)
	swapIMAPDial(t, c)
	row := cachedHdr{box: "INBOX", seq: 1, uid: 101, uidv: 7}
	if err := runDeleteIdentity(Config{}, row, false, true); err != nil {
		t.Fatalf("delete identity: %v", err)
	}
	w := allWrites(fc)
	if !strings.Contains(w, "a4 UID MOVE 101 \"Trash\"\r\n") {
		t.Fatalf("uid-addressed mutation missing from %q", w)
	}
}

func prefillScript(uidvalidityLine, tail string) string {
	return "* 3 EXISTS\r\n" + uidvalidityLine + "\r\na1 OK [READ-WRITE] Select completed\r\n" + tail
}

func TestPrefillRefusesStaleIdentity(t *testing.T) {
	row := cachedHdr{box: "INBOX", seq: 1, uid: 101, uidv: 7}

	// UIDVALIDITY moved on: refuse before even probing, and compose nothing.
	c, fc := newScriptedIMAP(prefillScript("* OK [UIDVALIDITY 8] UIDs valid", ""))
	swapIMAPDial(t, c)
	_, err := prefillAction(Config{}, row, "reply")
	if err == nil || err.Error() != "gomail: refuse stale message" {
		t.Fatalf("prefill uidvalidity err=%v", err)
	}
	if w := allWrites(fc); strings.Contains(w, "FETCH") {
		t.Fatalf("prefill fetched against a stale generation: %q", w)
	}

	// Same generation, UID gone: the probe fires and the refusal follows.
	c, fc = newScriptedIMAP(prefillScript("* OK [UIDVALIDITY 7] UIDs valid", "a2 OK Fetch completed\r\n"))
	swapIMAPDial(t, c)
	_, err = prefillAction(Config{}, row, "reply")
	if err == nil || err.Error() != "gomail: refuse stale message" {
		t.Fatalf("prefill missing-uid err=%v", err)
	}
	if w := allWrites(fc); strings.Contains(w, "BODYSTRUCTURE") {
		t.Fatalf("prefill composed a body for a dead uid: %q", w)
	}

	// A row with no cached identity at all never reaches the wire.
	_, err = prefillAction(Config{}, cachedHdr{box: "INBOX", seq: 1}, "reply")
	if err == nil || err.Error() != "gomail: refuse message identity" {
		t.Fatalf("prefill identity-less err=%v", err)
	}
}

func TestPrefillComposesRevalidatedUIDAtCurrentSeq(t *testing.T) {
	// The reviewer's probe: cached seq 1 is UID 101, but the mailbox was
	// renumbered — UID 101 now sits at seq 2 and a REPLACEMENT message
	// occupies seq 1. The reply must quote UID 101's body (fetched at its
	// current position), never the replacement's.
	body := "alice original body line"
	env := "\"Wed, 21 Oct 2026 10:00:00 +0000\" \"gate hello\" " +
		"((\"Alice\" NIL \"alice\" \"fixture.local\")) NIL NIL " +
		"((\"Gate\" NIL \"gate\" \"fixture.local\")) NIL NIL NIL " +
		"\"<m1@fixture>\""
	tail := "* 2 FETCH (UID 101 ENVELOPE (" + env + "))\r\na2 OK Fetch completed\r\n" +
		"* 2 FETCH (UID 101 BODYSTRUCTURE (\"TEXT\" \"PLAIN\" NIL NIL NIL \"7BIT\" " + itoa(int64(len(body))) + " 1))\r\na3 OK Fetch completed\r\n" +
		"* 2 FETCH (UID 101 BODY[TEXT] {" + itoa(int64(len(body))) + "}\r\n" + body + ")\r\na4 OK Fetch completed\r\n"
	c, fc := newScriptedIMAP(prefillScript("* OK [UIDVALIDITY 7] UIDs valid", tail))
	swapIMAPDial(t, c)
	row := cachedHdr{box: "INBOX", seq: 1, uid: 101, uidv: 7}
	out, err := prefillAction(Config{}, row, "reply")
	if err != nil {
		t.Fatalf("prefill: %v", err)
	}
	if len(out.to) != 1 || out.to[0] != "alice@fixture.local" {
		t.Fatalf("prefill recipients %v", out.to)
	}
	if !strings.Contains(out.quote, "alice original body line") {
		t.Fatalf("prefill quote %q", out.quote)
	}
	w := allWrites(fc)
	for _, want := range []string{
		"a2 UID FETCH 101 (UID ENVELOPE)\r\n",
		"a3 UID FETCH 101 (UID BODYSTRUCTURE)\r\n",
		"a4 UID FETCH 101 (UID BODY[TEXT])\r\n",
	} {
		if !strings.Contains(w, want) {
			t.Fatalf("prefill wire missing %q in %q", want, w)
		}
	}
	// After the SELECT no sequence-addressed command may appear at all:
	// renumbering cannot retarget a fetch the sequence number never names.
	rest := strings.SplitN(w, "a2 UID FETCH", 2)
	if len(rest) == 2 {
		for _, line := range strings.Split(rest[1], "\r\n") {
			if strings.HasPrefix(line, "a") && strings.Contains(line, " FETCH ") &&
				!strings.HasPrefix(line[strings.IndexByte(line, ' ')+1:], "UID FETCH") {
				t.Fatalf("sequence-addressed fetch after the probe: %q in %q", line, w)
			}
		}
	}
}

func TestPrefillRefusesStaleWhenUIDDiesAfterProbe(t *testing.T) {
	// The race shape: the identity probe succeeds, then a concurrent expunge
	// removes the message before the body structure fetch. The UID-addressed
	// command comes back empty and the whole composition refuses stale —
	// it can never quote whichever replacement slid into the renumbered seq.
	env := "\"Wed\" \"gate hello\" ((\"Alice\" NIL \"alice\" \"fixture.local\")) NIL NIL NIL NIL NIL NIL \"<m1@fixture>\""
	tail := "* 2 FETCH (UID 101 ENVELOPE (" + env + "))\r\na2 OK Fetch completed\r\n" +
		"a3 OK Fetch completed\r\n" // empty: UID 101 gone by the structure fetch
	c, fc := newScriptedIMAP(prefillScript("* OK [UIDVALIDITY 7] UIDs valid", tail))
	swapIMAPDial(t, c)
	row := cachedHdr{box: "INBOX", seq: 1, uid: 101, uidv: 7}
	_, err := prefillAction(Config{}, row, "reply")
	if err == nil || err.Error() != "gomail: refuse stale message" {
		t.Fatalf("post-probe death err=%v", err)
	}
	if w := allWrites(fc); strings.Contains(w, "BODY[") {
		t.Fatalf("section fetch continued after the uid died: %q", w)
	}
}
