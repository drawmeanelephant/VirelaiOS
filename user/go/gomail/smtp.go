package main

// smtp.go — the SMTP submission (RFC 5321/6409) subset GOMAIL speaks:
// 220 greeting, EHLO, AUTH PLAIN, MAIL FROM, RCPT TO per recipient,
// DATA with dot-stuffing, QUIT. A plain message is Content-Type:
// text/plain; a send with attachments composes bounded multipart/mixed
// parts with canonical base64 payloads and sanitized filenames. STARTTLS
// is out of scope by the card's own words: TLS rides tls.Dial at the
// transport boundary (dial.go), never an in-protocol upgrade.

import (
	"strings"

	"virelai/vi"
)

// smtpClient is one submission session over an injected WireConn.
type smtpClient struct {
	conn WireConn
	buf  []byte
	now  func() int64
}

func newSMTP(conn WireConn) *smtpClient {
	return &smtpClient{conn: conn, now: vi.Nanos}
}

// smtpReplyMax caps the lines one multiline reply may carry — a server
// streaming '<code>-' continuations cannot grow text past it (#3396:
// the per-line bound alone left the aggregate unbounded).
const smtpReplyMax = 64

// reply reads one SMTP reply: "<code> text" or the "<code>-...*<code> "
// multiline form; returns the numeric code and the text lines.
func (s *smtpClient) reply() (int, []string, error) {
	// One absolute deadline bounds the WHOLE reply; arming per read
	// would let a byte-drip hold the command alive forever (#3396).
	s.conn.SetReadDeadline(s.now() + cmdWaitNs)
	var text []string
	code := -1
	for {
		line, err := s.readLine()
		if err != nil {
			return 0, nil, err
		}
		if len(line) < 4 || line[0] < '0' || line[0] > '9' {
			return 0, nil, protoErr("smtp bad reply: ", string(line))
		}
		c := int(line[0]-'0')*100 + int(line[1]-'0')*10 + int(line[2]-'0')
		if code < 0 {
			code = c
		}
		text = append(text, string(line[4:]))
		if line[3] == ' ' {
			return c, text, nil
		}
		if line[3] != '-' {
			return 0, nil, protoErr("smtp bad reply: ", string(line))
		}
		if len(text) > smtpReplyMax {
			return 0, nil, protoErr("smtp reply flood", "")
		}
	}
}

// readLine is the SMTP CRLF framer over the shared buffered reader.
func (s *smtpClient) readLine() ([]byte, error) {
	for {
		for i := 0; i+1 < len(s.buf); i++ {
			if s.buf[i] == '\r' && s.buf[i+1] == '\n' {
				line := s.buf[:i]
				s.buf = s.buf[i+2:]
				return line, nil
			}
		}
		if len(s.buf) > 8192 {
			return nil, protoErr("smtp overlong reply", "")
		}
		b := make([]byte, 8192)
		n, err := s.conn.Read(b)
		if n > 0 {
			s.buf = append(s.buf, b[:n]...)
		}
		if err != nil {
			return nil, err
		}
		if n == 0 {
			return nil, protoErr("smtp eof", "")
		}
	}
}

// cmd writes one line and returns its reply code/text.
func (s *smtpClient) cmd(line string) (int, []string, error) {
	if _, err := s.conn.Write([]byte(line + "\r\n")); err != nil {
		return 0, nil, err
	}
	return s.reply()
}

// expect runs a command that must answer `want`; anything else is a
// named refusal carrying the server's code+text.
func (s *smtpClient) expect(verb, line string, want int) error {
	code, text, err := s.cmd(line)
	if err != nil {
		return err
	}
	if code != want {
		return protoErr("smtp "+verb+" refused: ", itoa(int64(code))+" "+strings.Join(text, " "))
	}
	return nil
}

// b64encode is the standard-alphabet base64 AUTH PLAIN needs — the same
// ~20 lines goirc carries against pulling encoding/base64 into the
// guest build surface.
const b64alpha = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"

func b64encode(p []byte) string {
	out := make([]byte, 0, (len(p)+2)/3*4)
	for i := 0; i < len(p); i += 3 {
		var w uint32
		n := len(p) - i
		w = uint32(p[i]) << 16
		if n > 1 {
			w |= uint32(p[i+1]) << 8
		}
		if n > 2 {
			w |= uint32(p[i+2])
		}
		out = append(out, b64alpha[(w>>18)&63], b64alpha[(w>>12)&63])
		if n > 1 {
			out = append(out, b64alpha[(w>>6)&63])
		} else {
			out = append(out, '=')
		}
		if n > 2 {
			out = append(out, b64alpha[w&63])
		} else {
			out = append(out, '=')
		}
	}
	return string(out)
}

// normalizeCRLF renders the text body's line endings in SMTP form.
func normalizeCRLF(body string) string {
	body = strings.ReplaceAll(body, "\r\n", "\n")
	body = strings.ReplaceAll(body, "\r", "\n")
	return strings.ReplaceAll(body, "\n", "\r\n")
}

func headerValueSafe(s string) bool {
	for i := 0; i < len(s); i++ {
		if s[i] < 0x20 || s[i] == 0x7f {
			return false
		}
	}
	return true
}

func headerNameSafe(s string) bool {
	if s == "" {
		return false
	}
	for i := 0; i < len(s); i++ {
		c := s[i]
		if c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c >= '0' && c <= '9' ||
			strings.IndexByte("!#$%&'*+-.^_`|~", c) >= 0 {
			continue
		}
		return false
	}
	return true
}

func smtpAtext(c byte) bool {
	return c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c >= '0' && c <= '9' ||
		strings.IndexByte("!#$%&'*+-/=?^_`{|}~", c) >= 0
}

func smtpDotStringOK(s string) bool {
	if s == "" {
		return false
	}
	for _, part := range strings.Split(s, ".") {
		if part == "" {
			return false
		}
		for i := 0; i < len(part); i++ {
			if !smtpAtext(part[i]) {
				return false
			}
		}
	}
	return true
}

func smtpQuotedStringOK(s string) bool {
	if len(s) < 2 || s[0] != '"' || s[len(s)-1] != '"' {
		return false
	}
	for i := 1; i < len(s)-1; i++ {
		c := s[i]
		if c == '\\' {
			i++
			if i >= len(s)-1 {
				return false
			}
			c = s[i]
			if c < 0x20 || c > 0x7e {
				return false
			}
			continue
		}
		if c == '"' || c < 0x20 || c > 0x7e {
			return false
		}
	}
	return true
}

func splitSMTPMailbox(s string) (local, domain string, hasAt, ok bool) {
	if len(s) == 0 || len(s) > 254 {
		return "", "", false, false
	}
	inQuote := false
	escaped := false
	at := -1
	for i := 0; i < len(s); i++ {
		c := s[i]
		if c < 0x20 || c > 0x7e {
			return "", "", false, false
		}
		if escaped {
			escaped = false
			continue
		}
		if inQuote {
			if c == '\\' {
				escaped = true
			} else if c == '"' {
				inQuote = false
			}
			continue
		}
		if c == '"' {
			inQuote = true
			continue
		}
		if c == '@' {
			if at >= 0 {
				return "", "", false, false
			}
			at = i
		}
	}
	if inQuote || escaped {
		return "", "", false, false
	}
	if at < 0 {
		return s, "", false, true
	}
	if at == 0 || at == len(s)-1 {
		return "", "", false, false
	}
	return s[:at], s[at+1:], true, true
}

func smtpAlnum(c byte) bool {
	return c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c >= '0' && c <= '9'
}

func smtpSnumOK(part string) bool {
	if len(part) == 0 || len(part) > 3 {
		return false
	}
	n := 0
	for i := 0; i < len(part); i++ {
		if part[i] < '0' || part[i] > '9' {
			return false
		}
		n = n*10 + int(part[i]-'0')
	}
	return n <= 255
}

func smtpIPv4LiteralOK(s string) bool {
	parts := strings.Split(s, ".")
	if len(parts) != 4 {
		return false
	}
	for _, part := range parts {
		if !smtpSnumOK(part) {
			return false
		}
	}
	return true
}

func smtpIPv6HexOK(part string) bool {
	if len(part) == 0 || len(part) > 4 {
		return false
	}
	for i := 0; i < len(part); i++ {
		c := part[i]
		if c >= '0' && c <= '9' || c >= 'a' && c <= 'f' || c >= 'A' && c <= 'F' {
			continue
		}
		return false
	}
	return true
}

// smtpIPv6Side parses one side of an IPv6 literal around "::". The return
// count is hex groups only; a trailing dotted quad reports v4 separately.
func smtpIPv6Side(s string) (hexes int, v4 bool, ok bool) {
	if s == "" {
		return 0, false, true
	}
	parts := strings.Split(s, ":")
	for i, part := range parts {
		if part == "" {
			return 0, false, false
		}
		if strings.Contains(part, ".") {
			if i != len(parts)-1 || !smtpIPv4LiteralOK(part) {
				return 0, false, false
			}
			return hexes, true, true
		}
		if !smtpIPv6HexOK(part) {
			return 0, false, false
		}
		hexes++
	}
	return hexes, false, true
}

// smtpIPv6AddrOK is RFC 5321's IPv6-addr grammar (including its rule
// that compressed forms elide at least two zero groups).
func smtpIPv6AddrOK(s string) bool {
	if s == "" {
		return false
	}
	if i := strings.Index(s, "::"); i >= 0 {
		if strings.Contains(s[i+2:], "::") {
			return false
		}
		headHex, headV4, ok := smtpIPv6Side(s[:i])
		if !ok || headV4 {
			return false
		}
		tailHex, tailV4, ok := smtpIPv6Side(s[i+2:])
		if !ok {
			return false
		}
		groups := headHex + tailHex
		if tailV4 {
			groups += 2
		}
		return groups <= 6
	}
	hexes, v4, ok := smtpIPv6Side(s)
	if !ok {
		return false
	}
	if v4 {
		return hexes == 6
	}
	return hexes == 8
}

func smtpAddressLiteralOK(domain string) bool {
	if len(domain) < 3 || domain[0] != '[' || domain[len(domain)-1] != ']' {
		return false
	}
	inner := domain[1 : len(domain)-1]
	if smtpIPv4LiteralOK(inner) {
		return true
	}
	// IPv6 is the only registered address-literal tag; unregistered
	// standardized-tag spellings are not valid SMTP mailboxes.
	if len(inner) >= len("IPv6:") && asciiEqualFold(inner[:len("IPv6:")], "IPv6:") {
		return smtpIPv6AddrOK(inner[len("IPv6:"):])
	}
	return false
}

func smtpDomainOK(domain string) bool {
	if len(domain) == 0 || len(domain) > 255 {
		return false
	}
	if domain[0] == '[' {
		return smtpAddressLiteralOK(domain)
	}
	for _, label := range strings.Split(domain, ".") {
		if len(label) == 0 || len(label) > 63 || !smtpAlnum(label[0]) || !smtpAlnum(label[len(label)-1]) {
			return false
		}
		for i := 1; i+1 < len(label); i++ {
			if !smtpAlnum(label[i]) && label[i] != '-' {
				return false
			}
		}
	}
	return true
}

func smtpLocalPartOK(local string) bool {
	if local == "" || len(local) > 64 {
		return false
	}
	if strings.HasPrefix(local, "\"") {
		return smtpQuotedStringOK(local)
	}
	return smtpDotStringOK(local)
}

// smtpMailboxOK is the SMTP Mailbox production: local-part '@' domain
// (or address literal). This is also the strict addr-spec shape GOMAIL
// may place in RFC 5322 From/To headers.
func smtpMailboxOK(s string) bool {
	local, domain, hasAt, ok := splitSMTPMailbox(s)
	return ok && hasAt && smtpLocalPartOK(local) && smtpDomainOK(domain)
}

func smtpAddressOK(s string) bool { return smtpMailboxOK(s) }

// smtpForwardPathOK adds RFC 5321's RCPT-only unqualified Postmaster
// exception to the Mailbox production.
func smtpForwardPathOK(s string) bool {
	local, _, hasAt, ok := splitSMTPMailbox(s)
	if !ok {
		return false
	}
	if !hasAt {
		return asciiEqualFold(local, "postmaster")
	}
	return smtpMailboxOK(s)
}

// smtpReversePathOK is the MAIL reverse-path: a Mailbox or the null
// reverse-path, represented here as the empty string. The RCPT-only
// Postmaster exception deliberately does not apply.
func smtpReversePathOK(s string) bool {
	if s == "" {
		return true
	}
	return smtpMailboxOK(s)
}

func validateSMTPAddress(kind, addr string, valid func(string) bool) error {
	if !valid(addr) {
		return protoErr("refuse "+kind+" address", "")
	}
	return nil
}

func validateEnvelope(from string, to []string) error {
	if err := validateSMTPAddress("sender", from, smtpReversePathOK); err != nil {
		return err
	}
	if len(to) == 0 {
		return protoErr("refuse recipient address", "")
	}
	for _, rcpt := range to {
		if err := validateSMTPAddress("recipient", rcpt, smtpForwardPathOK); err != nil {
			return err
		}
	}
	return nil
}

func extraHeaderSafe(line string) bool {
	if !headerValueSafe(line) {
		return false
	}
	i := strings.IndexByte(line, ':')
	return i > 0 && headerNameSafe(line[:i])
}

func validateComposition(from string, to []string, subject string, atts []sendAttachment, extraHeaders []string) error {
	// Composition has two boundaries at once: the SMTP envelope paths and
	// the RFC 5322 header fields. From is mandatory in the header, so the
	// null reverse-path and forward-only Postmaster can never reach it;
	// recipients are still validated as forward paths here and filtered to
	// addr-spec form when the To header renders below.
	if err := validateSMTPAddress("sender", from, smtpAddressOK); err != nil {
		return err
	}
	if len(to) == 0 {
		return protoErr("refuse recipient address", "")
	}
	for _, rcpt := range to {
		if err := validateSMTPAddress("recipient", rcpt, smtpForwardPathOK); err != nil {
			return err
		}
	}
	if !headerValueSafe(subject) {
		return protoErr("refuse subject header", "")
	}
	for _, h := range extraHeaders {
		if !extraHeaderSafe(h) {
			return protoErr("refuse extra header", "")
		}
	}
	for _, a := range atts {
		if !headerValueSafe(a.name) || !headerValueSafe(a.mime) {
			return protoErr("refuse attachment header", "")
		}
	}
	return nil
}

// headerAddressList keeps only the recipients representable as RFC 5322
// addr-spec text. The one forward-path-only spelling RFC 5321 carries —
// unqualified Postmaster — stays in the SMTP envelope and is not copied
// into an invalid To field; RFC 5322 makes To optional.
func headerAddressList(addrs []string) []string {
	out := make([]string, 0, len(addrs))
	for _, addr := range addrs {
		if smtpAddressOK(addr) {
			out = append(out, addr)
		}
	}
	return out
}

// buildMessage renders the submit payload: minimal headers + a
// normalised-CRLF plaintext body. With no attachments this byte shape is
// exactly the pre-multipart one.
func buildMessage(from string, to []string, subject, body string) ([]byte, error) {
	return buildMessageWithAttachments(from, to, subject, body, nil)
}

// sendAttachment is one bounded local file staged for multipart
// composition: path is where it came from, name the sanitized basename the
// wire declares, mime the part's Content-Type, data the decoded payload.
type sendAttachment struct {
	path string
	name string
	mime string
	data []byte
}

const (
	sendAttachCountMax = 4          // files one composed message may carry
	sendAttachBytesMax = 64 * 1024  // one decoded file's ceiling
	sendAttachTotalMax = 128 * 1024 // decoded bytes across the whole message
)

// sendReadFile is the local-file seam — vi.ReadFileAll on the guest, a
// stub in tests.
var sendReadFile = vi.ReadFileAll

// loadSendAttachments reads and validates the --attach list before any
// socket opens. The read ceiling is max+1 so a too-large file is a named
// refusal rather than silent truncation (ReadFileAll truncates at its cap).
func loadSendAttachments(paths []string) ([]sendAttachment, error) {
	if len(paths) == 0 {
		return nil, nil
	}
	if len(paths) > sendAttachCountMax {
		return nil, protoErr("refuse attach count", "")
	}
	out := make([]sendAttachment, 0, len(paths))
	total := 0
	for _, path := range paths {
		if path == "" {
			return nil, protoErr("refuse attach empty", "")
		}
		data, rc := sendReadFile(path, sendAttachBytesMax+1)
		if rc < 0 {
			return nil, protoErr("refuse attach unreadable ", path)
		}
		if len(data) > sendAttachBytesMax {
			return nil, protoErr("refuse attach too-large ", path)
		}
		total += len(data)
		if total > sendAttachTotalMax {
			return nil, protoErr("refuse attach total", "")
		}
		name := sanitizeAttachName(path)
		out = append(out, sendAttachment{
			path: path, name: name, mime: attachmentMIME(path, data), data: data,
		})
	}
	return out, nil
}

// attachmentMIME is the small truthful media table for outbound parts:
// magic first where the format has one, the extension second, and
// application/octet-stream when neither can honestly say more. This is not
// the desk's broad virelai/mime family table — the wire needs the exact
// MIME spelling.
func attachmentMIME(name string, data []byte) string {
	has := func(prefix string) bool { return strings.HasPrefix(string(data), prefix) }
	switch {
	case has("%PDF-"):
		return "application/pdf"
	case has("\x89PNG\r\n\x1a\n"):
		return "image/png"
	case len(data) >= 3 && data[0] == 0xff && data[1] == 0xd8 && data[2] == 0xff:
		return "image/jpeg"
	case has("GIF87a") || has("GIF89a"):
		return "image/gif"
	case has("qoif"):
		return "image/qoi"
	case len(data) >= 12 && string(data[:4]) == "RIFF" && string(data[8:12]) == "WEBP":
		return "image/webp"
	case len(data) >= 12 && string(data[:4]) == "RIFF" && string(data[8:12]) == "WAVE":
		return "audio/wav"
	case has("PK\x03\x04"):
		return "application/zip"
	case has("\x1f\x8b"):
		return "application/gzip"
	case has("OggS"):
		return "audio/ogg"
	case has("ID3"):
		return "audio/mpeg"
	case has("\x7fELF"):
		return "application/octet-stream"
	}
	ext := ""
	if i := strings.LastIndexByte(name, '.'); i >= 0 && i+1 < len(name) {
		ext = lowerASCII(name[i+1:])
	}
	switch ext {
	case "txt", "text", "log":
		return "text/plain"
	case "md", "markdown":
		return "text/markdown"
	case "html", "htm":
		return "text/html"
	case "csv":
		return "text/csv"
	case "json":
		return "application/json"
	case "ics":
		return "text/calendar"
	case "vcf":
		return "text/vcard"
	case "svg":
		return "image/svg+xml"
	case "png":
		return "image/png"
	case "jpg", "jpeg":
		return "image/jpeg"
	case "gif":
		return "image/gif"
	case "qoi":
		return "image/qoi"
	case "webp":
		return "image/webp"
	case "pdf":
		return "application/pdf"
	case "zip":
		return "application/zip"
	case "gz":
		return "application/gzip"
	case "wav":
		return "audio/wav"
	case "mp3":
		return "audio/mpeg"
	case "ogg":
		return "audio/ogg"
	case "go", "zig", "c", "h", "py", "rs", "sh":
		return "text/plain"
	}
	return "application/octet-stream"
}

// b64Lines renders canonical MIME base64: the standard alphabet folded at
// 76 columns with CRLF and a final line ending.
func b64Lines(data []byte) string {
	flat := b64encode(data)
	var b strings.Builder
	for len(flat) > 76 {
		b.WriteString(flat[:76])
		b.WriteString("\r\n")
		flat = flat[76:]
	}
	b.WriteString(flat)
	b.WriteString("\r\n")
	return b.String()
}

// multipartBoundary chooses a delimiter absent from the text body. The
// base64 attachment bytes cannot contain '-' by alphabet, so the body is
// the only variable payload to check.
func multipartBoundary(body string) string {
	base := "gomail-mime-boundary"
	for i := 1; ; i++ {
		cand := base
		if i > 1 {
			cand += "-" + itoa(int64(i))
		}
		if !strings.Contains(body, cand) {
			return cand
		}
	}
}

// buildMessageWithAttachments renders multipart/mixed when atts is
// non-empty: part 1 is the same normalised text body, each following part
// a bounded base64 file with an exact Content-Type and a sanitized
// filename. No attachment means the historical single-part plaintext form.
func buildMessageWithAttachments(from string, to []string, subject, body string, atts []sendAttachment) ([]byte, error) {
	return buildMessageWithHeaders(from, to, subject, body, atts, nil)
}

// buildMessageWithHeaders is the composition core; extraHeaders are whole
// header lines the action verbs validated before composition (threading
// headers today — caller-controlled text never becomes a raw header line).
func buildMessageWithHeaders(from string, to []string, subject, body string, atts []sendAttachment, extraHeaders []string) ([]byte, error) {
	if err := validateComposition(from, to, subject, atts, extraHeaders); err != nil {
		return nil, err
	}
	headerTo := headerAddressList(to)
	if len(atts) == 0 {
		var b strings.Builder
		b.WriteString("From: " + from + "\r\n")
		if len(headerTo) > 0 {
			b.WriteString("To: " + strings.Join(headerTo, ", ") + "\r\n")
		}
		b.WriteString("Subject: " + subject + "\r\n")
		for _, h := range extraHeaders {
			b.WriteString(h + "\r\n")
		}
		b.WriteString("Content-Type: text/plain; charset=utf-8\r\n")
		b.WriteString("\r\n")
		norm := normalizeCRLF(body)
		b.WriteString(norm)
		if len(body) > 0 && !strings.HasSuffix(norm, "\r\n") {
			b.WriteString("\r\n")
		}
		return []byte(b.String()), nil
	}

	norm := normalizeCRLF(body)
	boundary := multipartBoundary(norm)
	var b strings.Builder
	b.WriteString("From: " + from + "\r\n")
	if len(headerTo) > 0 {
		b.WriteString("To: " + strings.Join(headerTo, ", ") + "\r\n")
	}
	b.WriteString("Subject: " + subject + "\r\n")
	for _, h := range extraHeaders {
		b.WriteString(h + "\r\n")
	}
	b.WriteString("MIME-Version: 1.0\r\n")
	b.WriteString("Content-Type: multipart/mixed; boundary=\"" + boundary + "\"\r\n")
	b.WriteString("\r\n")
	b.WriteString("--" + boundary + "\r\n")
	b.WriteString("Content-Type: text/plain; charset=utf-8\r\n")
	b.WriteString("\r\n")
	b.WriteString(norm)
	if len(norm) == 0 || !strings.HasSuffix(norm, "\r\n") {
		b.WriteString("\r\n")
	}
	for _, a := range atts {
		b.WriteString("--" + boundary + "\r\n")
		b.WriteString("Content-Type: " + a.mime + "; name=\"" + a.name + "\"\r\n")
		b.WriteString("Content-Transfer-Encoding: base64\r\n")
		b.WriteString("Content-Disposition: attachment; filename=\"" + a.name + "\"\r\n")
		b.WriteString("\r\n")
		b.WriteString(b64Lines(a.data))
	}
	b.WriteString("--" + boundary + "--\r\n")
	return []byte(b.String()), nil
}

// dotStuff inserts the transparency dot on every line starting with '.'.
func dotStuff(msg []byte) []byte {
	s := string(msg)
	var out []string
	for _, l := range strings.Split(s, "\r\n") {
		if strings.HasPrefix(l, ".") {
			l = "." + l
		}
		out = append(out, l)
	}
	return []byte(strings.Join(out, "\r\n"))
}

// hello runs the session front half: greeting, EHLO, optional AUTH
// PLAIN — the single-round-trip credential form (\0user\0pass in b64).
func (s *smtpClient) hello(user, pass string) error {
	code, text, err := s.reply()
	if err != nil {
		return err
	}
	if code != 220 {
		return protoErr("smtp greeting refused: ", itoa(int64(code))+" "+strings.Join(text, " "))
	}
	if err := s.expect("ehlo", "EHLO virelai", 250); err != nil {
		return err
	}
	if user != "" {
		cred := b64encode([]byte("\x00" + user + "\x00" + pass))
		if err := s.expect("auth", "AUTH PLAIN "+cred, 235); err != nil {
			return err
		}
	}
	return nil
}

// submit runs the envelope+data half after hello.
func (s *smtpClient) submit(from string, to []string, msg []byte) error {
	if err := validateEnvelope(from, to); err != nil {
		return err
	}
	if err := s.expect("mail", "MAIL FROM:<"+from+">", 250); err != nil {
		return err
	}
	for _, rcpt := range to {
		if err := s.expect("rcpt", "RCPT TO:<"+rcpt+">", 250); err != nil {
			return err
		}
	}
	if err := s.expect("data", "DATA", 354); err != nil {
		return err
	}
	if _, err := s.conn.Write(append(dotStuff(msg), []byte("\r\n.\r\n")...)); err != nil {
		return err
	}
	code, text, err := s.reply()
	if err != nil {
		return err
	}
	if code != 250 {
		return protoErr("smtp data refused: ", itoa(int64(code))+" "+strings.Join(text, " "))
	}
	_, _, _ = s.cmd("QUIT") // 221 or a dead peer — the message is already in
	return s.conn.Close()
}
