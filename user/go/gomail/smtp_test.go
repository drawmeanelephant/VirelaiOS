package main

// smtp_test.go — recorded SMTP submission sessions through the fake
// WireConn: reply codes, multiline EHLO, the AUTH PLAIN credential line,
// and dot-stuffing on the DATA payload.

import (
	"strings"
	"testing"
)

func smtpScript() string {
	var b strings.Builder
	b.WriteString("220 fixture ESMTP ready\r\n")
	b.WriteString("250-fixture greets virelai\r\n")
	b.WriteString("250 AUTH PLAIN\r\n")
	b.WriteString("235 2.7.0 authenticated\r\n")
	b.WriteString("250 2.1.0 sender ok\r\n")
	b.WriteString("250 2.1.5 rcpt ok\r\n")
	b.WriteString("354 end with <CR><LF>.<CR><LF>\r\n")
	b.WriteString("250 2.0.0 queued as m001\r\n")
	b.WriteString("221 2.0.0 bye\r\n")
	return b.String()
}

func TestSMTPRecordedSession(t *testing.T) {
	fc := &fakeConn{reads: []byte(smtpScript())}
	s := newSMTP(fc)
	s.now = func() int64 { return 0 }

	if err := s.hello("gate", "gate-pass"); err != nil {
		t.Fatalf("hello: %v", err)
	}
	msg, err := buildMessage("gate@fixture.local", []string{"alice@fixture.local"},
		"gate-one", "see report\r\n.dot line\r\nend")
	if err != nil {
		t.Fatalf("build message: %v", err)
	}
	if err := s.submit("gate@fixture.local", []string{"alice@fixture.local"}, msg); err != nil {
		t.Fatalf("submit: %v", err)
	}

	w := allWrites(fc)
	for _, want := range []string{
		"EHLO virelai\r\n",
		"AUTH PLAIN " + b64encode([]byte("\x00gate\x00gate-pass")) + "\r\n",
		"MAIL FROM:<gate@fixture.local>\r\n",
		"RCPT TO:<alice@fixture.local>\r\n",
		"DATA\r\n",
		"QUIT\r\n",
	} {
		if !strings.Contains(w, want) {
			t.Fatalf("write %q missing from %q", want, w)
		}
	}
	// The leading-dot body line must be stuffed ('..' on the wire) and
	// the DATA phase must end with the lone-dot terminator.
	if !strings.Contains(w, "\r\n..dot line\r\n") {
		t.Fatalf("dot-stuffing missing in %q", w)
	}
	if !strings.HasSuffix(w, "\r\n.\r\nQUIT\r\n") {
		t.Fatalf("terminator/QUIT tail wrong in %q", w)
	}
	// The credential is exactly b64("\0gate\0gate-pass").
	if b64encode([]byte("\x00gate\x00gate-pass")) != "AGdhdGUAZ2F0ZS1wYXNz" {
		t.Fatal("b64encode drift")
	}
}

func TestParseArgsAttach(t *testing.T) {
	o, ok := parseArgs([]string{"--tls", "send", "--to=a@x", "--attach=/host/one.pdf", "--attach", "/host/two.txt"})
	if !ok || o.verb != "send" || len(o.attach) != 2 ||
		o.attach[0] != "/host/one.pdf" || o.attach[1] != "/host/two.txt" {
		t.Fatalf("parse %+v ok=%v", o, ok)
	}
}

func TestBuildMultipartMessage(t *testing.T) {
	pdf := []byte("%PDF-1.4 compose fixture\n")
	atts := []sendAttachment{{
		path: "/host/final report.pdf", name: sanitizeAttachName("/host/final report.pdf"),
		mime: attachmentMIME("/host/final report.pdf", pdf), data: pdf,
	}}
	msgb, err := buildMessageWithAttachments("gate@fixture.local",
		[]string{"alice@fixture.local"}, "with file", "see attached\nsecond", atts)
	if err != nil {
		t.Fatalf("build multipart: %v", err)
	}
	msg := string(msgb)
	for _, want := range []string{
		"MIME-Version: 1.0\r\n",
		"Content-Type: multipart/mixed; boundary=\"gomail-mime-boundary\"\r\n",
		"--gomail-mime-boundary\r\nContent-Type: text/plain; charset=utf-8\r\n",
		"see attached\r\nsecond\r\n",
		"Content-Type: application/pdf; name=\"final_report.pdf\"\r\n",
		"Content-Transfer-Encoding: base64\r\n",
		"Content-Disposition: attachment; filename=\"final_report.pdf\"\r\n",
		b64encode(pdf) + "\r\n",
		"--gomail-mime-boundary--\r\n",
	} {
		if !strings.Contains(msg, want) {
			t.Fatalf("multipart missing %q in\n%q", want, msg)
		}
	}
	// The single-part shape is byte-for-byte the pre-multipart contract.
	plain, err := buildMessage("f@fixture.local", []string{"t@fixture.local"}, "s", "body")
	if err != nil {
		t.Fatalf("build plain: %v", err)
	}
	multiNil, err := buildMessageWithAttachments("f@fixture.local", []string{"t@fixture.local"}, "s", "body", nil)
	if err != nil {
		t.Fatalf("build nil multipart: %v", err)
	}
	if string(plain) != string(multiNil) || strings.Contains(string(plain), "multipart") {
		t.Fatalf("singlepart drift:\n%q\n---\n%q", plain, multiNil)
	}
	// A body carrying the first boundary spelling forces a different one.
	collisionb, err := buildMessageWithAttachments("f@fixture.local", []string{"t@fixture.local"}, "s",
		"mentions gomail-mime-boundary", atts)
	if err != nil {
		t.Fatalf("build collision: %v", err)
	}
	collision := string(collisionb)
	if strings.Contains(collision, "boundary=\"gomail-mime-boundary\"") ||
		!strings.Contains(collision, "boundary=\"gomail-mime-boundary-2\"") {
		t.Fatalf("boundary collision unresolved\n%s", collision)
	}
}

func TestB64LinesCanonicalFold(t *testing.T) {
	payload := make([]byte, 120)
	for i := range payload {
		payload[i] = byte(i)
	}
	lines := strings.Split(strings.TrimSuffix(b64Lines(payload), "\r\n"), "\r\n")
	for _, line := range lines {
		if len(line) > 76 {
			t.Fatalf("overlong line %d", len(line))
		}
	}
	joined := strings.Join(lines, "")
	if joined != b64encode(payload) {
		t.Fatal("fold changed stream")
	}
	decoded, why := b64decodeCanon([]byte(strings.Join(lines, "\r\n")), len(payload))
	if why != "" || string(decoded) != string(payload) {
		t.Fatalf("canonical fold decode why=%q len=%d", why, len(decoded))
	}
}

func TestAttachmentMIME(t *testing.T) {
	cases := []struct {
		name string
		data []byte
		want string
	}{
		{"/x/report.pdf", []byte("not really pdf"), "application/pdf"},
		{"/x/wrong.bin", []byte("%PDF-1.7\n"), "application/pdf"},
		{"/x/picture.png", []byte("\x89PNG\r\n\x1a\nrest"), "image/png"},
		{"/x/card.vcf", []byte("BEGIN:VCARD"), "text/vcard"},
		{"/x/invite.ics", []byte("BEGIN:VCALENDAR"), "text/calendar"},
		{"/x/blob", []byte{0, 1, 2}, "application/octet-stream"},
		{"/x/source.go", []byte("package main"), "text/plain"},
	}
	for _, tc := range cases {
		if got := attachmentMIME(tc.name, tc.data); got != tc.want {
			t.Fatalf("mime %s = %q want %q", tc.name, got, tc.want)
		}
	}
}

// swapSendRead installs a map-backed attachment file seam.
func swapSendRead(t *testing.T, files map[string][]byte) {
	t.Helper()
	old := sendReadFile
	sendReadFile = func(path string, max int) ([]byte, int64) {
		b, ok := files[path]
		if !ok {
			return nil, -1
		}
		if len(b) > max {
			return append([]byte(nil), b[:max]...), int64(max)
		}
		return append([]byte(nil), b...), int64(len(b))
	}
	t.Cleanup(func() { sendReadFile = old })
}

func TestLoadSendAttachmentsAndBounds(t *testing.T) {
	pdf := []byte("%PDF-1.4 bounded")
	files := map[string][]byte{
		"/host/final report.pdf": pdf,
		"/host/notes.txt":        []byte("notes"),
	}
	swapSendRead(t, files)
	atts, err := loadSendAttachments([]string{"/host/final report.pdf", "/host/notes.txt"})
	if err != nil || len(atts) != 2 {
		t.Fatalf("load atts=%+v err=%v", atts, err)
	}
	if atts[0].name != "final_report.pdf" || atts[0].mime != "application/pdf" ||
		string(atts[0].data) != string(pdf) {
		t.Fatalf("first %+v", atts[0])
	}
	if atts[1].mime != "text/plain" {
		t.Fatalf("second %+v", atts[1])
	}

	// Missing files, the per-file ceiling, the count ceiling, and the
	// aggregate ceiling are all named before any socket work.
	if _, err := loadSendAttachments([]string{"/host/missing.pdf"}); err == nil ||
		!strings.Contains(err.Error(), "refuse attach unreadable") {
		t.Fatalf("unreadable %v", err)
	}
	files["/host/big.bin"] = make([]byte, sendAttachBytesMax+1)
	if _, err := loadSendAttachments([]string{"/host/big.bin"}); err == nil ||
		!strings.Contains(err.Error(), "refuse attach too-large") {
		t.Fatalf("too-large %v", err)
	}
	delete(files, "/host/big.bin")
	if _, err := loadSendAttachments([]string{"/host/notes.txt", "/host/notes.txt", "/host/notes.txt", "/host/notes.txt", "/host/notes.txt"}); err == nil ||
		!strings.Contains(err.Error(), "refuse attach count") {
		t.Fatalf("count %v", err)
	}
	files["/host/half1.bin"] = make([]byte, sendAttachBytesMax)
	files["/host/half2.bin"] = make([]byte, sendAttachBytesMax)
	if _, err := loadSendAttachments([]string{"/host/half1.bin", "/host/half2.bin", "/host/notes.txt"}); err == nil ||
		!strings.Contains(err.Error(), "refuse attach total") {
		t.Fatalf("total %v", err)
	}
}

func TestSMTPRefusals(t *testing.T) {
	// greeting refusal
	fc := &fakeConn{reads: []byte("554 go away\r\n")}
	s := newSMTP(fc)
	s.now = func() int64 { return 0 }
	if err := s.hello("gate", "x"); err == nil ||
		!strings.Contains(err.Error(), "greeting refused") {
		t.Fatalf("greeting refusal %v", err)
	}

	// RCPT refusal names the server code+text.
	fc2 := &fakeConn{reads: []byte(
		"220 ready\r\n250 ehlo ok\r\n235 auth ok\r\n250 sender ok\r\n" +
			"550 5.1.1 no such user\r\n")}
	s2 := newSMTP(fc2)
	s2.now = func() int64 { return 0 }
	if err := s2.hello("gate", "x"); err != nil {
		t.Fatalf("hello2: %v", err)
	}
	err := s2.submit("g@f", []string{"nobody@f"}, []byte("x\r\n"))
	if err == nil || !strings.Contains(err.Error(), "rcpt refused") ||
		!strings.Contains(err.Error(), "550") {
		t.Fatalf("rcpt refusal %v", err)
	}
}

func TestSMTPReplyFlood(t *testing.T) {
	// A server streaming '<code>-' continuations trips the line cap:
	// readLine bounds ONE line, smtpReplyMax bounds the reply (#3396).
	var b strings.Builder
	for i := 0; i < smtpReplyMax+4; i++ {
		b.WriteString("250-more\r\n")
	}
	b.WriteString("250 done\r\n")
	fc := &fakeConn{reads: []byte(b.String())}
	s := newSMTP(fc)
	s.now = func() int64 { return 0 }
	if _, _, err := s.reply(); err == nil ||
		!strings.Contains(err.Error(), "reply flood") {
		t.Fatalf("reply flood: %v", err)
	}

	// A reply at the cap still parses.
	var ok strings.Builder
	for i := 0; i < smtpReplyMax-1; i++ {
		ok.WriteString("250-more\r\n")
	}
	ok.WriteString("250 done\r\n")
	fc2 := &fakeConn{reads: []byte(ok.String())}
	s2 := newSMTP(fc2)
	s2.now = func() int64 { return 0 }
	code, text, err := s2.reply()
	if err != nil || code != 250 || len(text) != smtpReplyMax {
		t.Fatalf("capped reply: code=%d lines=%d err=%v", code, len(text), err)
	}
}

func TestSMTPDeadlinePerReply(t *testing.T) {
	// Byte-drip service forces many reads inside one reply; the
	// deadline is armed ONCE per reply() — a drip cannot re-arm it
	// per read (#3396).
	fc := &fakeConn{reads: []byte("220-a\r\n220 b\r\n"), chunk: 1}
	s := newSMTP(fc)
	tick := int64(0)
	s.now = func() int64 { tick += 1e9; return tick }
	code, text, err := s.reply()
	if err != nil || code != 220 || len(text) != 2 {
		t.Fatalf("reply: code=%d text=%v err=%v", code, text, err)
	}
	if len(fc.deadlines) != 1 || fc.deadlines[0] != 1e9+cmdWaitNs {
		t.Fatalf("deadlines %v, want one arm per reply", fc.deadlines)
	}
}

func TestDotStuff(t *testing.T) {
	in := "a\r\n.b\r\n..c\r\n"
	out := string(dotStuff([]byte(in)))
	if out != "a\r\n..b\r\n...c\r\n" {
		t.Fatalf("dotStuff %q", out)
	}
}

func TestSMTPRejectsHostileEnvelopeAddresses(t *testing.T) {
	for _, tc := range []struct {
		name string
		from string
		to   string
	}{
		{"recipient-crlf", "gate@fixture.local", "alice@fixture.local>\r\nRCPT TO:<attacker@fixture.local"},
		{"sender-crlf", "gate@fixture.local>\r\nRCPT TO:<attacker@fixture.local", "alice@fixture.local"},
		{"recipient-space", "gate@fixture.local", "alice @fixture.local"},
		{"recipient-two-at", "gate@fixture.local", "alice@fixture.local@example"},
		{"recipient-ctl", "gate@fixture.local", "alice\x01@fixture.local"},
	} {
		fc := &fakeConn{}
		s := newSMTP(fc)
		s.now = func() int64 { return 0 }
		err := s.submit(tc.from, []string{tc.to}, []byte("Subject: x\r\n\r\nbody\r\n"))
		if err == nil || !strings.Contains(err.Error(), "address") {
			t.Fatalf("%s err=%v, want named address refusal", tc.name, err)
		}
		if w := allWrites(fc); w != "" {
			t.Fatalf("%s wrote bytes before validation: %q", tc.name, w)
		}
	}
}

func TestBuildMessageRejectsHeaderInjection(t *testing.T) {
	for _, tc := range []struct {
		name    string
		subject string
		extra   []string
	}{
		{"subject-crlf", "gate hello\r\nX-Injected: yes", nil},
		{"subject-ctl", "gate hello\x1f", nil},
		{"extra-crlf", "gate hello", []string{"References: <m1@fixture>\r\nX-Injected: yes"}},
		{"extra-bad-shape", "gate hello", []string{"not-a-header"}},
	} {
		var msg []byte
		var err error
		if tc.extra == nil {
			msg, err = buildMessage("gate@fixture.local", []string{"bob@fixture.local"}, tc.subject, "body")
		} else {
			msg, err = buildMessageWithHeaders("gate@fixture.local", []string{"bob@fixture.local"}, tc.subject, "body", nil, tc.extra)
		}
		if err == nil || !strings.Contains(err.Error(), "header") {
			t.Fatalf("%s err=%v, want named header refusal", tc.name, err)
		}
		if msg != nil {
			t.Fatalf("%s composed bytes despite refusal: %q", tc.name, msg)
		}
	}
}

func TestSMTPForwardReversePathDistinctions(t *testing.T) {
	// The RCPT-only Postmaster exception is legal in the forward path,
	// but it is not a reverse-path mailbox.
	if err := validateEnvelope("gate@fixture.local", []string{"Postmaster"}); err != nil {
		t.Fatalf("RCPT-only unqualified Postmaster refused as recipient: %v", err)
	}
	if err := validateEnvelope("Postmaster", []string{"alice@fixture.local"}); err == nil ||
		!strings.Contains(err.Error(), "sender address") {
		t.Fatalf("unqualified Postmaster accepted as reverse path: %v", err)
	}
	if err := validateEnvelope("", []string{"alice@fixture.local"}); err != nil {
		t.Fatalf("null reverse path refused: %v", err)
	}
	if err := validateEnvelope("gate@fixture.local", []string{""}); err == nil {
		t.Fatal("empty forward path accepted")
	}
	if err := validateEnvelope("gate@fixture.local", []string{"bob"}); err == nil {
		t.Fatal("unqualified non-Postmaster forward path accepted")
	}
}

func TestSMTPAddressLiteralGrammar(t *testing.T) {
	for _, addr := range []string{
		"a@[127.0.0.1]",
		"a@[IPv6:::1]",
		"a@[IPv6:2001:db8:0:0:0:0:2:1]",
		"a@[IPv6:1:2:3:4:5:6:1.2.3.4]",
		"a@[IPv6:::ffff:1.2.3.4]",
	} {
		if err := validateEnvelope(addr, []string{"b@fixture.local"}); err != nil {
			t.Fatalf("valid address-literal sender %q refused: %v", addr, err)
		}
	}
	for _, addr := range []string{
		"a@[bogus]",
		"a@[127.0.0]",
		"a@[127.0.0.256]",
		"a@[IPv4:127.0.0.1]",
		"a@[IPv6:]",
		"a@[IPv6:1:2:3:4:5:6:7::8]",
		"a@[IPv6::ffff:999.1.1.1]",
	} {
		if err := validateEnvelope(addr, []string{"b@fixture.local"}); err == nil {
			t.Fatalf("invalid address-literal sender %q accepted", addr)
		}
	}
}

func TestBuildMessageDoesNotEmitForwardOnlyPostmaster(t *testing.T) {
	msgb, err := buildMessage("gate@fixture.local", []string{"Postmaster"}, "gate sync", "body")
	if err != nil {
		t.Fatalf("forward-only Postmaster composition refused: %v", err)
	}
	msg := string(msgb)
	if strings.Contains(msg, "To: Postmaster\r\n") {
		t.Fatalf("forward-only Postmaster propagated into RFC5322 To header:\n%q", msg)
	}
	if strings.Contains(msg, "\r\nTo:") || strings.HasPrefix(msg, "To:") {
		t.Fatalf("empty RFC5322 To header emitted for forward-only recipient:\n%q", msg)
	}

	mixedb, err := buildMessage("gate@fixture.local", []string{"alice@fixture.local", "Postmaster"}, "gate sync", "body")
	if err != nil {
		t.Fatalf("mixed recipient composition refused: %v", err)
	}
	mixed := string(mixedb)
	if !strings.Contains(mixed, "To: alice@fixture.local\r\n") || strings.Contains(mixed, "Postmaster") {
		t.Fatalf("mixed recipients rendered wrong RFC5322 To header:\n%q", mixed)
	}
}

func TestSMTPAddressSyntax(t *testing.T) {
	for _, addr := range []string{
		"alice@fixture.local",
		"first.last+tag@example.com",
		"\"a b\"@example.com",
		"a@[127.0.0.1]",
	} {
		if !smtpAddressOK(addr) {
			t.Fatalf("valid address %q refused", addr)
		}
	}
	for _, addr := range []string{
		"", "bob", "@example.com", "alice@", "alice@@example.com", ".alice@example.com",
		"alice..smith@example.com", "alice smith@example.com", "alice@exa mple.com",
		"alice@-example.com", "alice@example.com-", "alice@example..com", "alice@exa_mple.com",
		"alice\x7f@example.com", "alice@example.com>",
	} {
		if smtpAddressOK(addr) {
			t.Fatalf("invalid address %q accepted", addr)
		}
	}
}
