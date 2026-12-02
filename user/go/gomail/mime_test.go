package main

// mime_test.go — the BODYSTRUCTURE policy half: readable-part picking,
// attachment naming/refusal, and the HTML stripper.

import (
	"strings"
	"testing"
)

func mustParse(t *testing.T, s string) []form {
	t.Helper()
	toks, err := parseRecord([]byte(s))
	if err != nil {
		t.Fatalf("parse %q: %v", s, err)
	}
	l, ok := formList(toks[0])
	if !ok {
		t.Fatalf("not a list: %q", s)
	}
	return l
}

// --- canonical transfer decoding -------------------------------------------

func TestB64DecodeCanonicalAndMalformed(t *testing.T) {
	// RFC examples, including both padding widths.
	for _, tc := range []struct{ wire, want string }{
		{"", ""},
		{"QQ==", "A"},
		{"QUI=", "AB"},
		{"QUJD", "ABC"},
		{"QUJDRA==", "ABCD"},
	} {
		got, why := b64decodeCanon([]byte(tc.wire), 64)
		if why != "" || string(got) != tc.want {
			t.Fatalf("decode %q = %q why=%q", tc.wire, got, why)
		}
	}
	// MIME folding whitespace is ignored inside an otherwise canonical stream.
	got, why := b64decodeCanon([]byte("QkVHSU46VkNB\r\nTEVOREFS"), 64)
	if why != "" || string(got) != "BEGIN:VCALENDAR" {
		t.Fatalf("folded = %q why=%q", got, why)
	}
	// Malformed shapes fail whole-stream: bad alphabet, incomplete or
	// misplaced padding, excess padding, and non-zero canonical pad bits.
	for _, bad := range []string{
		"!!!!", "Q", "QQ", "QUI", "QQ=Q", "====", "AAAA==",
		"QR==", "QQL=", "QU==", "QUJ=",
	} {
		if got, why := b64decodeCanon([]byte(bad), 64); why != "base64" || got != nil {
			t.Fatalf("malformed %q decoded %q why=%q", bad, got, why)
		}
	}
	// The output ceiling refuses before producing a truncated prefix.
	if got, why := b64decodeCanon([]byte("QUJD"), 2); why != "too-large" || got != nil {
		t.Fatalf("bound got %q why=%q", got, why)
	}
	if got, why := b64decodeCanon([]byte("QUJD"), 3); why != "" || string(got) != "ABC" {
		t.Fatalf("exact bound got %q why=%q", got, why)
	}
}

func TestQPDecodeCanonicalAndMalformed(t *testing.T) {
	got, why := qpDecodeCanon([]byte("hello=20world=0Asecond=20line"), 128)
	if why != "" || string(got) != "hello world\nsecond line" {
		t.Fatalf("hex decode = %q why=%q", got, why)
	}
	// Lowercase hex is valid input; a soft break contributes no byte.
	got, why = qpDecodeCanon([]byte("one=20=\r\ntwo=ff"), 128)
	if why != "" || string(got) != "one two\xff" {
		t.Fatalf("soft/lower decode = %q why=%q", got, why)
	}
	for _, bad := range []string{"tail=", "bad=0", "bad=zz", "bad=\nnext", "=X1", "==20"} {
		if got, why := qpDecodeCanon([]byte(bad), 128); why != "quoted-printable" || got != nil {
			t.Fatalf("malformed %q decoded %q why=%q", bad, got, why)
		}
	}
	if got, why := qpDecodeCanon([]byte("abcdef"), 3); why != "too-large" || got != nil {
		t.Fatalf("bound got %q why=%q", got, why)
	}
}

func TestDecodeTransferPolicy(t *testing.T) {
	wire := []byte("wire")
	for _, enc := range []string{"", "7BIT", "8bit", "binary"} {
		got, why := decodeTransfer(enc, wire, 10)
		if why != "" || string(got) != "wire" {
			t.Fatalf("identity %q got=%q why=%q", enc, got, why)
		}
	}
	if _, why := decodeTransfer("x-unknown", wire, 10); why != "encoding" {
		t.Fatalf("unknown encoding why=%q", why)
	}
}

// encodedReadScript is the two-command transcript readOne drives:
// BODYSTRUCTURE first, then the literal body section it selected.
func encodedReadScript(media, sub, enc, payload string) string {
	return `* 1 FETCH (BODYSTRUCTURE ("` + media + `" "` + sub + `" ("CHARSET" "UTF-8") NIL NIL "` + enc + `" ` +
		itoa(int64(len(payload))) + ` 1))` + "\r\n" +
		"a1 OK Fetch completed\r\n" +
		"* 1 FETCH (BODY[TEXT] {" + itoa(int64(len(payload))) + "}\r\n" + payload + ")\r\n" +
		"a2 OK Fetch completed\r\n"
}

func TestReadOneDecodesEncodedTextBodies(t *testing.T) {
	plain := "encoded plain body\r\nsecond line"
	c, _ := newScriptedIMAP(encodedReadScript("TEXT", "PLAIN", "BASE64", b64encode([]byte(plain))))
	mime, data, err := readOne(c, "INBOX", 1)
	if err != nil || mime != "text/plain" || string(data) != plain {
		t.Fatalf("base64 read mime=%q data=%q err=%v", mime, data, err)
	}

	htmlWire := "=3Chtml=3E=3Cbody=3E=3Cp=3Equoted html=3C/p=3E=3C/body=3E=3C/html=3E"
	c2, _ := newScriptedIMAP(encodedReadScript("TEXT", "HTML", "QUOTED-PRINTABLE", htmlWire))
	mime, data, err = readOne(c2, "INBOX", 1)
	if err != nil || mime != "text/html" ||
		string(data) != "<html><body><p>quoted html</p></body></html>" {
		t.Fatalf("qp read mime=%q data=%q err=%v", mime, data, err)
	}
	if stripped := stripHTML(string(data)); !strings.Contains(stripped, "quoted html") ||
		strings.Contains(stripped, "<p>") {
		t.Fatalf("decoded html strip %q", stripped)
	}
}

func TestReadOneRefusesMalformedEncodedBody(t *testing.T) {
	c, _ := newScriptedIMAP(encodedReadScript("TEXT", "PLAIN", "QUOTED-PRINTABLE", "bad=zz"))
	_, _, err := readOne(c, "INBOX", 1)
	if err == nil || err.Error() != "gomail: refuse 1 body quoted-printable" {
		t.Fatalf("malformed read err=%v", err)
	}
}

func TestWalkSinglePart(t *testing.T) {
	root := walkPart(mustParse(t,
		`("TEXT" "PLAIN" ("CHARSET" "US-ASCII") NIL NIL "7BIT" 52 3)`), "")
	if root.media != "text" || root.sub != "plain" || root.size != 52 {
		t.Fatalf("leaf %+v", root)
	}
	if !root.isReadable() || root.isAttachment() {
		t.Fatalf("readable leaf %+v", root)
	}
	if root.section() != "TEXT" {
		t.Fatalf("section %q", root.section())
	}
}

func TestWalkMultipart(t *testing.T) {
	root := walkPart(mustParse(t,
		`(("TEXT" "PLAIN" ("CHARSET" "US-ASCII") NIL NIL "7BIT" 16 1) ("APPLICATION" "PDF" NIL NIL NIL "BASE64" 2048 NIL ("attachment" ("filename" "report.pdf")) NIL NIL) "MIXED")`), "")
	if root.media != "multipart" || root.multiSub != "mixed" || len(root.kids) != 2 {
		t.Fatalf("multipart %+v", root)
	}
	pdf := root.kids[1]
	if !pdf.isAttachment() || pdf.attachName() != "report.pdf" ||
		pdf.mimeType() != "application/pdf" {
		t.Fatalf("attachment %+v name=%q", pdf, pdf.attachName())
	}
	body := pickBody(root)
	if body == nil || body.num != "1" || body.section() != "1" {
		t.Fatalf("pickBody %+v", body)
	}
	atts := attachments(root)
	if len(atts) != 1 || atts[0].attachName() != "report.pdf" {
		t.Fatalf("attachments %v", atts)
	}
}

func TestPickBodyPrefersPlain(t *testing.T) {
	// multipart/alternative: plain first or not, plain wins.
	root := walkPart(mustParse(t,
		`(("TEXT" "HTML" NIL NIL NIL "7BIT" 40) ("TEXT" "PLAIN" NIL NIL NIL "7BIT" 30) "ALTERNATIVE")`), "")
	body := pickBody(root)
	if body == nil || body.sub != "plain" || body.num != "2" {
		t.Fatalf("pickBody %+v", body)
	}
	// HTML-only falls back to the html part (rendered stripped).
	root2 := walkPart(mustParse(t,
		`(("TEXT" "HTML" NIL NIL NIL "7BIT" 40) "ALTERNATIVE")`), "")
	// one-child alternative is degenerate but walkable
	body2 := pickBody(root2)
	if body2 == nil || body2.sub != "html" {
		t.Fatalf("pickBody html-only %+v", body2)
	}
	// No readable part at all → nil (the caller's named refusal).
	root3 := walkPart(mustParse(t,
		`(("APPLICATION" "PDF" NIL NIL NIL "BASE64" 9 NIL ("attachment" ("filename" "a.pdf")) NIL NIL) "MIXED")`), "")
	if pickBody(root3) != nil {
		t.Fatal("picked an attachment")
	}
}

func TestAttachNameFallback(t *testing.T) {
	p := walkPart(mustParse(t,
		`("IMAGE" "PNG" NIL NIL NIL "BASE64" 999)`), "2")
	if p.attachName() != "part-2.png" {
		t.Fatalf("attachName %q", p.attachName())
	}
	// text/calendar is M187d's domain: lists, refuses here.
	cal := walkPart(mustParse(t,
		`("TEXT" "CALENDAR" ("NAME" "invite.ics") NIL "7BIT" 100)`), "3")
	if !cal.isAttachment() || cal.attachName() != "invite.ics" {
		t.Fatalf("calendar %+v name=%q", cal, cal.attachName())
	}
}

func TestStripHTML(t *testing.T) {
	in := "<html><head><style>body{color:red}</style></head>" +
		"<body><p>html <b>hello</b></p><p>second &amp; third&nbsp;x</p>" +
		"<script>var x=1;</script></body></html>"
	out := stripHTML(in)
	if strings.Contains(out, "color:red") || strings.Contains(out, "var x") ||
		strings.Contains(out, "<") || strings.Contains(out, "&amp;") ||
		strings.Contains(out, "&nbsp;") {
		t.Fatalf("strip leaked markup: %q", out)
	}
	for _, want := range []string{"html hello", "second & third x"} {
		if !strings.Contains(out, want) {
			t.Fatalf("strip missing %q in %q", want, out)
		}
	}
}
