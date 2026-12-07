package main

// imap.go — the IMAP4rev1 (RFC 3501) subset GOMAIL speaks: greeting,
// LOGIN, LIST "" "*", SELECT, bounded FETCH ENVELOPE (the header list),
// FETCH BODYSTRUCTURE, FETCH BODY[section] for the one readable part,
// LOGOUT. Tagged-command/untagged-data only — no IDLE, no unsolicited
// EXPUNGE handling (a fetch-and-quit client sees none), no SASL.
//
// The wire shape is the card's "protocol-state" half: every command is
// one tagged write followed by records until the tagged status lands;
// literals ride INSIDE a record as '{n}\r\n<payload>' (RFC 3501's
// synchronising literal — the fixture's bodies are small enough that
// non-synchronising '+' handling is out of scope and named-refused at
// the parser bound).

import (
	"strings"

	"virelai/vi"
	"virelai/vsys"
)

// mailError is the named-refusal / protocol-error carrier — its text IS
// the marker vocabulary the gate matches.
type mailError struct{ s string }

func (e mailError) Error() string { return e.s }

// errNoUID is the identity-addressed fetch miss: the UID the caller proved
// moments ago no longer resolves, which the action layer translates into
// the stale refusal rather than a bare protocol error.
type errNoUID struct{ uid int }

func (e errNoUID) Error() string { return "gomail: imap no uid " + itoa(int64(e.uid)) }

func protoErr(format string, a string) error {
	return mailError{"gomail: " + format + a}
}

const (
	cmdWaitNs        = int64(30 * 1000 * 1000 * 1000) // per-command bound — one absolute deadline armed per command()/greeting(), never re-armed per read (#3396)
	maxUntagged      = 512                            // records per command
	untaggedBytesMax = 2 * 1024 * 1024                // total record bytes per command — the count cap alone allowed ~256 MiB of parsed forms (#3396)
)

// itoa is the decimal formatter the tag counter and FETCH sets use.
func itoa(v int64) string { return vsys.Itoa64(v) }

// Header is one FETCH ENVELOPE row the headers verb prints. The display
// From stays the human spelling; the action verbs read the address and
// threading fields the same envelope carries.
type Header struct {
	Seq       int
	UID       int
	From      string
	FromAddr  string
	Subject   string
	Date      string
	To        []string
	Cc        []string
	ReplyTo   []string
	InReplyTo string
	MessageID string
}

// imapClient is one IMAP session over an injected WireConn — the tests
// drive it with recorded transcripts, the guest with dialOne.
type imapClient struct {
	conn        WireConn
	tag         int
	buf         []byte
	now         func() int64
	uidValidity int
}

func newIMAP(conn WireConn) *imapClient {
	return &imapClient{conn: conn, now: vi.Nanos}
}

// --- record layer -----------------------------------------------------

// fill appends at least one read to buf (or the read error). The read
// deadline is NOT armed here: command()/greeting() arm one absolute
// deadline for the whole exchange — a per-read re-arm would let a
// byte-drip hold a command alive indefinitely (#3396).
func (c *imapClient) fill() error {
	b := make([]byte, 8192)
	n, err := c.conn.Read(b)
	if n > 0 {
		c.buf = append(c.buf, b[:n]...)
	}
	if err != nil {
		return err
	}
	if n == 0 {
		return protoErr("imap eof", "")
	}
	return nil
}

// readLine returns the bytes before the next CRLF (consumed).
func (c *imapClient) readLine() ([]byte, error) {
	for {
		for i := 0; i+1 < len(c.buf); i++ {
			if c.buf[i] == '\r' && c.buf[i+1] == '\n' {
				if i > recordMax {
					return nil, protoErr("imap overlong record", "")
				}
				line := c.buf[:i]
				c.buf = c.buf[i+2:]
				return line, nil
			}
		}
		if len(c.buf) > recordMax {
			return nil, protoErr("imap overlong record", "")
		}
		if err := c.fill(); err != nil {
			return nil, err
		}
	}
}

// readN consumes exactly n bytes (a literal payload).
func (c *imapClient) readN(n int) ([]byte, error) {
	for len(c.buf) < n {
		if err := c.fill(); err != nil {
			return nil, err
		}
	}
	out := make([]byte, n)
	copy(out, c.buf[:n])
	c.buf = c.buf[n:]
	return out, nil
}

// literalTail reports whether line ends with '{digits}' — the marker
// saying a literal payload continues this record — and returns n.
func literalTail(line []byte) (int, bool) {
	n, _, ok := literalTailSpan(line)
	return n, ok
}

func literalTailSpan(line []byte) (n, start int, ok bool) {
	i := len(line) - 1
	if i < 0 || line[i] != '}' {
		return 0, 0, false
	}
	j := i - 1
	for j >= 0 && line[j] >= '0' && line[j] <= '9' {
		j--
	}
	if j < 0 || line[j] != '{' || j == i-1 {
		return 0, 0, false
	}
	for k := j + 1; k < i; k++ {
		n = n*10 + int(line[k]-'0')
		if n > literalMax {
			return literalMax + 1, j, true
		}
	}
	return n, j, true
}

func appendRecordBytes(rec, part []byte) ([]byte, error) {
	if len(rec)+len(part) > recordMax {
		return nil, protoErr("imap overlong record", "")
	}
	return append(rec, part...), nil
}

// readRecordForTag reads one logical response line: text to CRLF, with
// every grammatical '{n}\r\n<payload>' literal sequence embedded inline so
// parseRecord can tokenise it as a string form. The response grammar decides
// whether a trailing '{n}' is literal syntax; in free text it stays bytes.
func (c *imapClient) readRecordForTag(tag string) ([]byte, error) {
	var rec []byte
	var scan *recordLiteralScanner
	first := true
	for {
		line, err := c.readLine()
		if err != nil {
			return nil, err
		}
		n, mark, hasTail := literalTailSpan(line)
		segment := line
		if hasTail {
			segment = line[:mark]
		}
		if first {
			scan = newRecordLiteralScanner(line, tag)
			first = false
		}
		scan.feedText(segment)
		rec, err = appendRecordBytes(rec, line)
		if err != nil {
			return nil, err
		}
		if !hasTail || !scan.literalOK() {
			return rec, nil
		}
		if n > literalMax {
			return nil, protoErr("imap oversized literal", "")
		}
		if len(rec)+n+2 > recordMax {
			return nil, protoErr("imap overlong record", "")
		}
		rec, err = appendRecordBytes(rec, []byte{'\r', '\n'})
		if err != nil {
			return nil, err
		}
		lit, err := c.readN(n)
		if err != nil {
			return nil, err
		}
		rec, err = appendRecordBytes(rec, lit)
		if err != nil {
			return nil, err
		}
		scan.feedLiteral()
	}
}

func (c *imapClient) readRecord() ([]byte, error) { return c.readRecordForTag("") }

// responseToken returns the space-delimited token starting at or after at,
// and the index of its delimiter. It is a lexer helper for the fixed response
// atoms, not the general form parser.
func responseToken(rec []byte, at int) (string, int) {
	for at < len(rec) && rec[at] == ' ' {
		at++
	}
	end := at
	for end < len(rec) && rec[end] != ' ' {
		end++
	}
	return string(rec[at:end]), end
}

// untaggedLiteralsOK reports whether this untagged response family carries
// form data in RFC 3501: LIST/LSUB/STATUS mailbox data and numeric FETCH
// message data. Status response text is scanned under resp-text-code instead.
func untaggedLiteralsOK(line []byte) bool {
	star, at := responseToken(line, 0)
	if star != "*" {
		return false
	}
	second, end := responseToken(line, at)
	if asciiEqualFold(second, "LIST") || asciiEqualFold(second, "LSUB") || asciiEqualFold(second, "STATUS") {
		return true
	}
	if n, ok := parseUint(second); !ok || n == 0 {
		return false
	}
	third, _ := responseToken(line, end)
	return asciiEqualFold(third, "FETCH")
}

type recordLiteralKind int

const (
	recordLiteralNone recordLiteralKind = iota
	recordLiteralForm
	recordLiteralStatus
)

type statusScanState int

const (
	statusRespStart statusScanState = iota
	statusFreeText
	statusCodeAtom
	statusCodeOther
	statusBadAfterName
	statusBadList
	statusBadAfterList
)

type badCharsetMode int

const (
	badExpectValue badCharsetMode = iota
	badInAtom
	badInQuoted
	badAfterValue
)

type recordLiteralScanner struct {
	kind recordLiteralKind
	drop int

	formTokenStart bool
	formQuoted     bool
	formEscaped    bool

	statusState statusScanState
	statusCode  []byte
	badMode     badCharsetMode
	badEscaped  bool
}

func newRecordLiteralScanner(line []byte, tag string) *recordLiteralScanner {
	if start, ok := statusRespTextStart(line, tag); ok {
		return &recordLiteralScanner{kind: recordLiteralStatus, drop: start, statusState: statusRespStart}
	}
	if untaggedLiteralsOK(line) {
		return &recordLiteralScanner{kind: recordLiteralForm}
	}
	return &recordLiteralScanner{kind: recordLiteralNone}
}

func statusRespTextStart(line []byte, tag string) (int, bool) {
	head, at := responseToken(line, 0)
	if head == "+" {
		if at < len(line) && line[at] == ' ' {
			return at + 1, true
		}
		return 0, false
	}
	untagged := head == "*"
	tagged := tag != "" && head == tag
	if !untagged && !tagged {
		return 0, false
	}
	atom, end := responseToken(line, at)
	valid := asciiEqualFold(atom, "OK") || asciiEqualFold(atom, "NO") || asciiEqualFold(atom, "BAD")
	if untagged {
		valid = valid || asciiEqualFold(atom, "BYE") || asciiEqualFold(atom, "PREAUTH")
	}
	if !valid || end >= len(line) || line[end] != ' ' {
		return 0, false
	}
	return end + 1, true
}

func (s *recordLiteralScanner) feedText(p []byte) {
	if s.drop > 0 {
		if len(p) <= s.drop {
			s.drop -= len(p)
			return
		}
		p = p[s.drop:]
		s.drop = 0
	}
	for _, c := range p {
		switch s.kind {
		case recordLiteralForm:
			s.feedFormByte(c)
		case recordLiteralStatus:
			s.feedStatusByte(c)
		}
	}
}

func (s *recordLiteralScanner) literalOK() bool {
	switch s.kind {
	case recordLiteralForm:
		return s.formTokenStart && !s.formQuoted
	case recordLiteralStatus:
		return s.statusState == statusBadList && s.badMode == badExpectValue
	default:
		return false
	}
}

func (s *recordLiteralScanner) feedLiteral() {
	switch s.kind {
	case recordLiteralForm:
		s.formTokenStart = false
	case recordLiteralStatus:
		if s.statusState == statusBadList && s.badMode == badExpectValue {
			s.badMode = badAfterValue
		}
	}
}

func (s *recordLiteralScanner) feedFormByte(c byte) {
	if s.formQuoted {
		if s.formEscaped {
			s.formEscaped = false
			return
		}
		if c == '\\' {
			s.formEscaped = true
			return
		}
		if c == '"' {
			s.formQuoted = false
			s.formTokenStart = false
		}
		return
	}
	switch c {
	case ' ', '(':
		s.formTokenStart = true
	case ')':
		s.formTokenStart = false
	case '"':
		s.formQuoted = true
		s.formEscaped = false
	default:
		s.formTokenStart = false
	}
}

func atomChar(c byte) bool {
	if c <= ' ' || c >= 0x7f {
		return false
	}
	switch c {
	case '(', ')', '{', '%', '*', '"', '\\', ']':
		return false
	}
	return true
}

func astringChar(c byte) bool {
	if c <= ' ' || c >= 0x7f {
		return false
	}
	switch c {
	case '(', ')', '{', '%', '*', '"', '\\':
		return false
	}
	return true
}

func quotedChar(c byte) bool {
	return c != 0 && c < 0x80 && c != '\r' && c != '\n' && c != '"' && c != '\\'
}

func (s *recordLiteralScanner) feedStatusByte(c byte) {
	switch s.statusState {
	case statusRespStart:
		if c == '[' {
			s.statusState = statusCodeAtom
			s.statusCode = s.statusCode[:0]
		} else {
			s.statusState = statusFreeText
		}
	case statusCodeAtom:
		switch {
		case c == ']':
			s.statusState = statusFreeText
		case c == ' ':
			if string(s.statusCode) == "BADCHARSET" {
				s.statusState = statusBadAfterName
			} else {
				s.statusState = statusCodeOther
			}
		case atomChar(c):
			if c >= 'a' && c <= 'z' {
				c -= 32
			}
			s.statusCode = append(s.statusCode, c)
		default:
			s.statusState = statusCodeOther
		}
	case statusBadAfterName:
		switch c {
		case '(':
			s.statusState = statusBadList
			s.badMode = badExpectValue
			s.badEscaped = false
		case ']':
			s.statusState = statusFreeText
		default:
			s.statusState = statusCodeOther
		}
	case statusBadList:
		s.feedBadCharsetByte(c)
	case statusBadAfterList:
		if c == ']' {
			s.statusState = statusFreeText
		} else {
			s.statusState = statusCodeOther
		}
	case statusCodeOther:
		if c == ']' {
			s.statusState = statusFreeText
		}
	}
}

func (s *recordLiteralScanner) feedBadCharsetByte(c byte) {
	switch s.badMode {
	case badExpectValue:
		switch {
		case astringChar(c):
			s.badMode = badInAtom
		case c == '"':
			s.badMode = badInQuoted
			s.badEscaped = false
		default:
			s.statusState = statusCodeOther
		}
	case badInAtom:
		switch {
		case astringChar(c):
		case c == ' ':
			s.badMode = badExpectValue
		case c == ')':
			s.statusState = statusBadAfterList
		default:
			s.statusState = statusCodeOther
		}
	case badInQuoted:
		if s.badEscaped {
			if c != '"' && c != '\\' {
				s.statusState = statusCodeOther
			}
			s.badEscaped = false
			return
		}
		switch c {
		case '\\':
			s.badEscaped = true
		case '"':
			s.badMode = badAfterValue
		default:
			if !quotedChar(c) {
				s.statusState = statusCodeOther
			}
		}
	case badAfterValue:
		switch c {
		case ' ':
			s.badMode = badExpectValue
		case ')':
			s.statusState = statusBadAfterList
		default:
			s.statusState = statusCodeOther
		}
	}
}

// untaggedStatusText recognises resp-cond-state/resp-cond-bye-style untagged
// responses. Their tail is resp-text: bytes the form grammar must not
// reinterpret as lists, quoted strings, or literals.
func untaggedStatusText(rec []byte) (kind, text string, ok bool) {
	star, at := responseToken(rec, 0)
	if star != "*" {
		return "", "", false
	}
	atom, end := responseToken(rec, at)
	switch {
	case asciiEqualFold(atom, "OK"), asciiEqualFold(atom, "NO"), asciiEqualFold(atom, "BAD"),
		asciiEqualFold(atom, "BYE"), asciiEqualFold(atom, "PREAUTH"):
	default:
		return "", "", false
	}
	if end < len(rec) && rec[end] == ' ' {
		end++
	}
	return upperASCII(atom), string(rec[end:]), true
}

// parseUntaggedRecord decodes structured untagged data as forms while keeping
// RFC 3501 free-text responses as text. The trailing free text rides one
// string token; callers already select the structured rows they consume.
func parseUntaggedRecord(rec []byte) ([]form, error) {
	if kind, text, ok := untaggedStatusText(rec); ok {
		if text == "" {
			return []form{"*", kind}, nil
		}
		return []form{"*", kind, text}, nil
	}
	return parseRecord(rec)
}

// recordHead returns the response's first space-delimited atom without
// parsing the rest of the line. Continuation text and tagged response text
// are RFC 3501 free text, not S-expressions.
func recordHead(rec []byte) string {
	end := len(rec)
	for i, c := range rec {
		if c == ' ' {
			end = i
			break
		}
	}
	return string(rec[:end])
}

// parseTaggedResponse decodes 'tag SP status [SP text]'. The trailing text
// is deliberately kept as bytes-after-the-status, never tokenised as a form:
// parentheses and other resp-text characters are legal there.
func parseTaggedResponse(rec []byte, tag string) (status string, tagged bool, err error) {
	if recordHead(rec) != tag {
		return "", false, nil
	}
	if len(rec) <= len(tag) || rec[len(tag)] != ' ' {
		return "", true, protoErr("imap bare tagged reply", "")
	}
	rest := string(rec[len(tag)+1:])
	if rest == "" {
		return "", true, protoErr("imap bare tagged reply", "")
	}
	end := strings.IndexByte(rest, ' ')
	atom := rest
	text := ""
	if end >= 0 {
		atom = rest[:end]
		text = rest[end+1:]
	}
	if atom == "" {
		return "", true, protoErr("imap bare tagged reply", "")
	}
	if !asciiEqualFold(atom, "OK") && !asciiEqualFold(atom, "NO") && !asciiEqualFold(atom, "BAD") {
		return "", true, protoErr("imap bad tagged status", "")
	}
	if text == "" {
		return atom, true, nil
	}
	return atom + " " + text, true, nil
}

// collect reads untagged records until tag's status. The caller arms the
// one absolute deadline for the whole command before calling, so an APPEND
// continuation and its tagged completion share the same bound.
func (c *imapClient) collect(tag string) (unt [][]form, status string, err error) {
	untBytes := 0
	for i := 0; i < maxUntagged; i++ {
		rec, err := c.readRecordForTag(tag)
		if err != nil {
			return nil, "", err
		}
		untBytes += len(rec)
		if untBytes > untaggedBytesMax {
			return nil, "", protoErr("imap untagged aggregate", "")
		}
		if s, tagged, terr := parseTaggedResponse(rec, tag); tagged {
			if terr != nil {
				return nil, "", terr
			}
			return unt, s, nil
		}
		toks, err := parseUntaggedRecord(rec)
		if err != nil {
			return nil, "", err
		}
		if len(toks) == 0 {
			continue
		}
		unt = append(unt, toks)
	}
	return nil, "", protoErr("imap untagged flood", "")
}

// command writes one tagged command and collects untagged records until
// the tagged status. Returns the untagged token streams and the status
// ("OK"/"NO"/"BAD" + trailing text for the refusal name).
func (c *imapClient) command(cmd string) (unt [][]form, status string, err error) {
	c.tag++
	tag := "a" + itoa(int64(c.tag))
	if _, err := c.conn.Write([]byte(tag + " " + cmd + "\r\n")); err != nil {
		return nil, "", err
	}
	c.conn.SetReadDeadline(c.now() + cmdWaitNs)
	return c.collect(tag)
}

func imapStatusOK(status string) bool {
	if i := strings.IndexByte(status, ' '); i >= 0 {
		status = status[:i]
	}
	return asciiEqualFold(status, "OK")
}

// commandOK runs a command that must end tagged-OK; the failure string
// carries the server's own refusal text.
func (c *imapClient) commandOK(verb, cmd string) ([]form, error) {
	unt, status, err := c.command(cmd)
	if err != nil {
		return nil, err
	}
	if !imapStatusOK(status) {
		return nil, protoErr("imap "+verb+" refused: ", status)
	}
	// Flatten: callers want the row records, one []form each.
	out := make([]form, len(unt))
	for i := range unt {
		out[i] = unt[i]
	}
	return out, nil
}

// --- session verbs ----------------------------------------------------

// greeting consumes the server banner: '* OK'/'* PREAUTH' connect, a
// '* BYE' refuses by name.
func (c *imapClient) greeting() error {
	c.conn.SetReadDeadline(c.now() + cmdWaitNs)
	rec, err := c.readRecord()
	if err != nil {
		return err
	}
	toks, err := parseUntaggedRecord(rec)
	if err != nil {
		return err
	}
	if len(toks) < 2 {
		return protoErr("imap short greeting", "")
	}
	star, _ := formStr(toks[0])
	kind, _ := formStr(toks[1])
	if star != "*" {
		return protoErr("imap bad greeting", "")
	}
	switch {
	case asciiEqualFold(kind, "OK"), asciiEqualFold(kind, "PREAUTH"):
		return nil
	default:
		return protoErr("imap greeting refused", "")
	}
}

func imapStringSafe(s string) bool {
	for i := 0; i < len(s); i++ {
		if s[i] < 0x20 || s[i] == 0x7f {
			return false
		}
	}
	return true
}

// quote renders an IMAP quoted string (escape \ and ").
func quote(s string) string {
	var b strings.Builder
	b.WriteByte('"')
	for i := 0; i < len(s); i++ {
		if s[i] == '"' || s[i] == '\\' {
			b.WriteByte('\\')
		}
		b.WriteByte(s[i])
	}
	b.WriteByte('"')
	return b.String()
}

func (c *imapClient) login(user, pass string) error {
	if user == "" {
		return protoErr("imap login refused: no user", "")
	}
	if !imapStringSafe(user) || !imapStringSafe(pass) {
		return protoErr("refuse login string", "")
	}
	_, err := c.commandOK("login", "LOGIN "+quote(user)+" "+quote(pass))
	return err
}

// list returns mailbox names from LIST "" "*".
func (c *imapClient) list() ([]string, error) {
	unt, err := c.commandOK("list", "LIST "+quote("")+" "+quote("*"))
	if err != nil {
		return nil, err
	}
	var out []string
	for _, u := range unt {
		toks, _ := u.([]form)
		if len(toks) < 4 {
			continue
		}
		star, _ := formStr(toks[0])
		verb, _ := formStr(toks[1])
		if star != "*" || !asciiEqualFold(verb, "LIST") {
			continue
		}
		// The name is the last token — quoted, literal, or atom.
		name, ok := formStr(toks[len(toks)-1])
		if !ok {
			continue
		}
		out = append(out, name)
	}
	return out, nil
}

// selectBox SELECTs mbox and returns the EXISTS count.
func (c *imapClient) selectBox(mbox string) (int, error) {
	if !imapStringSafe(mbox) {
		return 0, protoErr("refuse mailbox", "")
	}
	c.uidValidity = 0
	unt, err := c.commandOK("select", "SELECT "+quote(mbox))
	if err != nil {
		return 0, err
	}
	exists := -1
	for _, u := range unt {
		toks, _ := u.([]form)
		if len(toks) < 3 {
			continue
		}
		star, _ := formStr(toks[0])
		num, _ := formStr(toks[1])
		kind, _ := formStr(toks[2])
		if star == "*" && asciiEqualFold(kind, "EXISTS") {
			if n, ok := parseUint(num); ok {
				exists = int(n)
			}
		}
		if star == "*" && asciiEqualFold(num, "OK") && len(toks) >= 3 {
			text, _ := formStr(toks[2])
			// RFC 3501 response-code atoms are protocol tokens: case-insensitive
			// like every other atom, so a compliant lowercase [uidvalidity n]
			// carries the same meaning.
			const uvPrefix = "[UIDVALIDITY "
			if len(text) > len(uvPrefix) && asciiEqualFold(text[:len(uvPrefix)], uvPrefix) {
				end := strings.IndexByte(text, ']')
				if end > len(uvPrefix) {
					if n, ok := parseUint(text[len(uvPrefix):end]); ok && n > 0 {
						c.uidValidity = int(n)
					}
				}
			}
		}
	}
	if exists < 0 {
		return 0, protoErr("imap select: no EXISTS for ", mbox)
	}
	return exists, nil
}

// fetchItems issues FETCH <set> (<items>) and returns each untagged
// '* <seq> FETCH (<pairs>)' items list keyed by its data-item names.
func (c *imapClient) fetchItems(set, items string) ([]form, error) {
	unt, err := c.commandOK("fetch", "FETCH "+set+" ("+items+")")
	if err != nil {
		return nil, err
	}
	var out []form
	for _, u := range unt {
		toks, _ := u.([]form)
		if len(toks) < 4 {
			continue
		}
		star, _ := formStr(toks[0])
		verb, _ := formStr(toks[2])
		if star != "*" || !asciiEqualFold(verb, "FETCH") {
			continue
		}
		out = append(out, toks)
	}
	return out, nil
}

// fetchPairs extracts the (KEY value KEY value) items of a FETCH row. It is
// total over every legal untagged input: short rows, non-FETCH updates like
// EXISTS/RECENT/EXPUNGE, and noise are !ok — never a panic — because RFC 3501
// lets a server interleave them into any command's responses.
func fetchPairs(toks []form) (seq int, pairs map[string]form, ok bool) {
	if len(toks) != 4 {
		return 0, nil, false // short rows are noise; trailing forms are garbage
	}
	star, _ := formStr(toks[0])
	verb, _ := formStr(toks[2])
	if star != "*" || !asciiEqualFold(verb, "FETCH") {
		return 0, nil, false
	}
	seqs, _ := formStr(toks[1])
	n, _ := parseUint(seqs)
	l, isL := formList(toks[3])
	if n <= 0 || !isL {
		return 0, nil, false
	}
	pairs = map[string]form{}
	for i := 0; i+1 < len(l); i += 2 {
		k, ok := formStr(l[i])
		if !ok {
			continue
		}
		pairs[upperASCII(k)] = l[i+1]
	}
	return int(n), pairs, true
}

// addrEmail renders one address list entry as the mbox@host spelling an
// envelope recipient or reply target needs.
func addrEmail(f form) string {
	l, ok := formList(f)
	if !ok || len(l) < 4 {
		return ""
	}
	mbox := formStrOr(l[2], "")
	host := formStrOr(l[3], "")
	if mbox == "" {
		return ""
	}
	if host == "" {
		return mbox
	}
	return mbox + "@" + host
}

// addrText renders one (name adl mbox host) address list entry.
func addrText(f form) string {
	l, ok := formList(f)
	if !ok || len(l) < 4 {
		return "?"
	}
	if name := formStrOr(l[0], ""); name != "" {
		return name
	}
	if addr := addrEmail(f); addr != "" {
		return addr
	}
	return "?"
}

// addrList decodes an ENVELOPE address-list field into email spellings.
func addrList(f form) []string {
	l, ok := formList(f)
	if !ok {
		return nil
	}
	var out []string
	for _, a := range l {
		if addr := addrEmail(a); addr != "" {
			out = append(out, addr)
		}
	}
	return out
}

func headerAddressesOK(h Header) bool {
	if h.FromAddr != "" && !smtpAddressOK(h.FromAddr) {
		return false
	}
	for _, addrs := range [][]string{h.ReplyTo, h.To, h.Cc} {
		for _, addr := range addrs {
			if !smtpAddressOK(addr) {
				return false
			}
		}
	}
	return true
}

func envelopeFromPairs(seq int, pairs map[string]form) (Header, error) {
	env, ok := formList(pairs["ENVELOPE"])
	if !ok || len(env) < 3 {
		return Header{}, protoErr("imap envelope malformed", "")
	}
	uids, ok := formStr(pairs["UID"])
	uid, yes := parseUint(uids)
	if !ok || !yes || uid <= 0 {
		return Header{}, protoErr("imap envelope uid missing", "")
	}
	h := Header{Seq: seq, UID: int(uid), Date: formStrOr(env[0], ""), Subject: formStrOr(env[1], "")}
	if froms, ok := formList(env[2]); ok && len(froms) > 0 {
		h.From = addrText(froms[0])
		h.FromAddr = addrEmail(froms[0])
	}
	if len(env) > 4 {
		h.ReplyTo = addrList(env[4])
	}
	if len(env) > 5 {
		h.To = addrList(env[5])
	}
	if len(env) > 6 {
		h.Cc = addrList(env[6])
	}
	if len(env) > 8 {
		h.InReplyTo = formStrOr(env[8], "")
	}
	if len(env) > 9 {
		h.MessageID = formStrOr(env[9], "")
	}
	if !headerAddressesOK(h) {
		return Header{}, protoErr("refuse envelope address", "")
	}
	return h, nil
}

// envelopes fetches UID+ENVELOPE rows for seq lo..hi (bounded by the caller).
// The UID rides the same wire proof because window mutations must target the
// displayed message's identity, not the mutable sequence number alone.
func (c *imapClient) envelopes(lo, hi int) ([]Header, error) {
	rows, err := c.fetchItems(itoa(int64(lo))+":"+itoa(int64(hi)), "UID ENVELOPE")
	if err != nil {
		return nil, err
	}
	var out []Header
	for _, r := range rows {
		toks, _ := r.([]form)
		seq, pairs, ok := fetchPairs(toks)
		if !ok {
			continue
		}
		if _, has := pairs["ENVELOPE"]; !has {
			continue // interleaved flags/uid-only update — not an envelope row
		}
		h, err := envelopeFromPairs(seq, pairs)
		if err != nil {
			return nil, err
		}
		out = append(out, h)
	}
	return out, nil
}

// envelopeForUID revalidates one message identity in the selected mailbox.
// Only a row that both proves the UID and carries the ENVELOPE item is
// evidence: interleaved updates for other messages — or flags-only updates
// for this one — are skipped, never misparsed as malformed envelopes.
func (c *imapClient) envelopeForUID(uid int) (Header, error) {
	unt, err := c.commandOK("fetch", "UID FETCH "+itoa(int64(uid))+" (UID ENVELOPE)")
	if err != nil {
		return Header{}, err
	}
	for _, r := range unt {
		toks, _ := r.([]form)
		seq, pairs, ok := fetchPairs(toks)
		if !ok {
			continue
		}
		uids, ok := formStr(pairs["UID"])
		u, yes := parseUint(uids)
		if !ok || !yes || int(u) != uid {
			continue
		}
		if _, has := pairs["ENVELOPE"]; !has {
			continue
		}
		h, err := envelopeFromPairs(seq, pairs)
		if err != nil {
			return Header{}, err
		}
		if h.UID == uid {
			return h, nil
		}
	}
	return Header{}, errNoUID{uid}
}

// structure FETCHes one message's BODYSTRUCTURE into a partInfo tree.
func (c *imapClient) structure(seq int) (*partInfo, error) {
	rows, err := c.fetchItems(itoa(int64(seq)), "BODYSTRUCTURE")
	if err != nil {
		return nil, err
	}
	for _, r := range rows {
		toks, _ := r.([]form)
		got, pairs, ok := fetchPairs(toks)
		if !ok || got != seq {
			continue
		}
		raw, has := pairs["BODYSTRUCTURE"]
		if !has {
			continue
		}
		bs, ok := formList(raw)
		if !ok {
			return nil, protoErr("imap bodystructure not a list", "")
		}
		return walkPart(bs, ""), nil
	}
	return nil, protoErr("imap no bodystructure for ", itoa(int64(seq)))
}

// rowMentionsSection reports whether the exact section key appears as an
// ATOM anywhere in the row's token tree — as a well-formed key, a partial
// `key<n>` spelling RFC 3501 forbids unless the client asked for a partial
// fetch (gomail never does), or a dangling key. Only atoms can be evidence:
// literal or quoted bytes mentioning the spelling are content, never keys.
func rowMentionsSection(f form, key string) bool {
	switch v := f.(type) {
	case atom:
		s := upperASCII(string(v))
		return s == key || strings.HasPrefix(s, key+"<")
	case []form:
		for _, e := range v {
			if rowMentionsSection(e, key) {
				return true
			}
		}
	}
	return false
}

// fetchItem is one LOSSLESSLY decoded item of a FETCH row's parenthesized
// list: the pair order and duplicates are preserved exactly as sent, a key
// that arrived as a quoted string or literal rather than an atom is carried
// with keyAtom=false (RFC 3501 item names are atoms — anything else is
// malformed evidence, never a key), and a dangling trailing key is carried
// with hasVal=false instead of being silently dropped.
type fetchItem struct {
	key     string
	keyAtom bool
	value   form
	hasVal  bool
}

// decodeItems is the lossless item-list decode the policy layer scans.
// Nothing is overwritten, dropped, or reordered: the map normalization
// that used to erase duplicates, dangling keys, and key typing lives no
// longer anywhere on the section path.
func decodeItems(l []form) []fetchItem {
	var out []fetchItem
	for i := 0; i < len(l); i++ {
		var it fetchItem
		if a, ok := l[i].(atom); ok {
			it.key = upperASCII(string(a))
			it.keyAtom = true
		} else if sv, ok := formStr(l[i]); ok {
			it.key = upperASCII(sv)
		}
		if i+1 < len(l) {
			it.value = l[i+1]
			it.hasVal = true
			i++
		}
		out = append(out, it)
	}
	return out
}

// fetchRowShape validates the exact '* <seq> FETCH (<items>)' shape and
// returns the raw item list undecoded. Anything else — interleaved noise,
// short rows, trailing garbage — is !ok, and the caller decides what the
// row's raw tokens still prove.
func fetchRowShape(toks []form) (seq int, items []form, ok bool) {
	if len(toks) != 4 {
		return 0, nil, false
	}
	star, _ := formStr(toks[0])
	verb, _ := formStr(toks[2])
	if star != "*" || !asciiEqualFold(verb, "FETCH") {
		return 0, nil, false
	}
	seqs, _ := formStr(toks[1])
	n, _ := parseUint(seqs)
	l, isL := formList(toks[3])
	if n <= 0 || !isL {
		return 0, nil, false
	}
	return int(n), l, true
}

// Row classification for the section policy.
const (
	rowNoise    = iota // validly about another message — skipped entirely
	rowOurs            // attributed to the queried message — may answer
	rowUnproven        // cannot be attributed — scanned for poison, NEVER answers
)

// pickSectionRows scans every untagged row of one section-fetch response
// over the LOSSLESS item decode and decides the section's content. classify
// attributes each shape-valid row (sequence number for the seq reader, UID
// for the identity reader); shape-broken rows are always rowUnproven.
//
// The whole-response exact-presence contract:
//   - per-item evidence scanning precedes key acceptance: a partial key<n>
//     spelling, a non-atom key, or a dangling key anywhere in a row poisons
//     even when the same row also carries a well-formed exact pair;
//   - a well-formed exact item whose value is a genuine nstring is content;
//     NIL, atoms, numbers and lists are never content — they poison;
//   - contradictory duplicates — exact or fallback — are poison; duplicates
//     that agree are one answer. Contradictory UID identity makes its row
//     unproven, and unproven rows never answer;
//   - poison is sticky: it beats content AND fallback wherever they appear;
//   - the fallback (the documented single-part TEXT-for-1 equivalence) may
//     answer only when no exact evidence exists anywhere in the response.
func pickSectionRows(rows []form, key string, singlePart bool, classify func(seqN int, items []fetchItem) int) ([]byte, bool) {
	poison := false
	var content string
	haveContent := false
	var alt string
	haveAlt := false
	fallbackKey := "BODY[TEXT]"
	useFallback := singlePart && key == "BODY[1]"

	for _, r := range rows {
		toks, isL := r.([]form)
		if !isL || len(toks) < 3 {
			continue
		}
		seqN, itemList, shapeOK := fetchRowShape(toks)
		if !shapeOK {
			// A structurally broken row cannot be attributed away; whatever
			// exact-section evidence its raw tokens carry is poison.
			if rowMentionsSection(toks, key) {
				poison = true
			}
			continue
		}
		items := decodeItems(itemList)
		cls := classify(seqN, items)
		if cls == rowNoise {
			continue
		}
		// Per-item scan FIRST — malformed exact evidence in the row poisons
		// before any well-formed pair in the same row may answer.
		rowPoison := false
		var exactVals []string
		var altVals []string
		for _, it := range items {
			partial := strings.HasPrefix(it.key, key+"<")
			exactSpelling := it.key == key
			switch {
			case !it.hasVal:
				rowPoison = true // odd trailing item — a dangling key is never noise
			case partial:
				rowPoison = true // partial spelling — never requested, always malformed
			case exactSpelling && !it.keyAtom:
				rowPoison = true // quoted/literal key — item names are atoms only
			case exactSpelling && !it.hasVal:
				rowPoison = true // dangling key
			case exactSpelling:
				if sv, ok := formNstring(it.value); ok {
					exactVals = append(exactVals, sv)
				} else {
					rowPoison = true // NIL/atom/number/list exact value
				}
			case useFallback && it.keyAtom && it.key == fallbackKey && it.hasVal:
				if sv, ok := formNstring(it.value); ok {
					altVals = append(altVals, sv)
				}
			}
		}
		if rowPoison {
			poison = true
			continue
		}
		if cls != rowOurs {
			continue // unproven rows never answer — content or fallback
		}
		for _, v := range exactVals {
			if haveContent && content != v {
				poison = true // contradictory exact duplicates
			} else {
				content, haveContent = v, true
			}
		}
		for _, v := range altVals {
			if haveAlt && alt != v {
				poison = true // contradictory fallback duplicates
			} else {
				alt, haveAlt = v, true
			}
		}
	}
	if poison {
		return nil, false
	}
	if haveContent {
		return []byte(content), true
	}
	if haveAlt {
		return []byte(alt), true
	}
	return nil, false
}

// section FETCHes BODY[part] of seq and returns the literal bytes.
// part "TEXT" is the single-part spelling. singlePart tells the spelling
// equivalence whether TEXT may stand in for part 1 — callers compute it
// from the BODYSTRUCTURE they already hold (root.media != "multipart").
func (c *imapClient) section(seq int, part string, singlePart bool) ([]byte, error) {
	key := "BODY[" + part + "]"
	// Raw untagged rows — NOT a prefiltered view: both readers implement
	// the same whole-response contract, and malformed FETCH-shaped exact
	// evidence a prefilter would drop must still poison.
	rows, err := c.commandOK("fetch", "FETCH "+itoa(int64(seq))+" ("+key+")")
	if err != nil {
		return nil, err
	}
	classify := func(seqN int, items []fetchItem) int {
		if seqN == seq {
			return rowOurs
		}
		return rowNoise
	}
	if data, ok := pickSectionRows(rows, key, singlePart, classify); ok {
		return data, nil
	}
	return nil, protoErr("imap no body for ", itoa(int64(seq)))
}

// fetchUIDItems issues UID FETCH <uid> (UID <items>) and returns only the
// untagged rows whose UID item proves they answer for THAT identity — a row
// without the matching UID is not evidence either way.
func (c *imapClient) fetchUIDItems(uid int, items string) ([]form, error) {
	unt, err := c.commandOK("fetch", "UID FETCH "+itoa(int64(uid))+" (UID "+items+")")
	if err != nil {
		return nil, err
	}
	var out []form
	for _, r := range unt {
		toks, _ := r.([]form)
		_, pairs, ok := fetchPairs(toks)
		if !ok {
			continue
		}
		uids, ok := formStr(pairs["UID"])
		u, yes := parseUint(uids)
		if !ok || !yes || int(u) != uid {
			continue
		}
		out = append(out, r)
	}
	return out, nil
}

// structureUID is structure's identity-addressed form: renumbering between
// the probe and this command cannot retarget it — the fetch either answers
// for the proven UID or the UID is gone, which errNoUID names.
func (c *imapClient) structureUID(uid int) (*partInfo, error) {
	rows, err := c.fetchUIDItems(uid, "BODYSTRUCTURE")
	if err != nil {
		return nil, err
	}
	for _, r := range rows {
		toks, _ := r.([]form)
		_, pairs, ok := fetchPairs(toks)
		if !ok {
			continue
		}
		raw, has := pairs["BODYSTRUCTURE"]
		if !has {
			continue // same-uid flags update interleaved — the real row may follow
		}
		bs, ok := formList(raw)
		if !ok {
			return nil, protoErr("imap bodystructure not a list", "")
		}
		return walkPart(bs, ""), nil
	}
	return nil, errNoUID{uid}
}

// sectionUID is section's identity-addressed form under the same proof.
func (c *imapClient) sectionUID(uid int, part string, singlePart bool) ([]byte, error) {
	key := "BODY[" + part + "]"
	// Raw untagged rows, NOT fetchUIDItems' UID-filtered view: malformed
	// rows that cannot yield their UID are exact-section evidence too, and
	// dropping them before analysis would erase the poison they carry.
	rows, err := c.commandOK("fetch", "UID FETCH "+itoa(int64(uid))+" (UID "+key+")")
	if err != nil {
		return nil, err
	}
	// Same exact-presence contract as the seq path, over the lossless item
	// stream. A row answers for the proven identity only when it carries
	// exactly one consistent numeric UID item and it matches: missing,
	// NIL, non-numeric, or contradictory-duplicate UID items make the row
	// unproven — scanned for poison but NEVER an answer row. Only a row
	// validly carrying a DIFFERENT single UID is legal noise and skipped.
	classify := func(seqN int, items []fetchItem) int {
		uidVal := -1
		uidSeen := false
		contradictory := false
		for _, it := range items {
			if !it.keyAtom || it.key != "UID" || !it.hasVal {
				continue
			}
			uids, ok := it.value.(atom)
			u, yes := parseUint(string(uids))
			if !ok || !yes {
				return rowUnproven // non-numeric or NIL UID
			}
			if uidSeen && uidVal != int(u) {
				contradictory = true
			}
			uidVal, uidSeen = int(u), true
		}
		if contradictory || !uidSeen {
			return rowUnproven
		}
		if uidVal == uid {
			return rowOurs
		}
		return rowNoise
	}
	if data, ok := pickSectionRows(rows, key, singlePart, classify); ok {
		return data, nil
	}
	return nil, errNoUID{uid}
}

// logout sends LOGOUT and drains the BYE; a dead peer is fine.
func (c *imapClient) logout() {
	_, _, _ = c.command("LOGOUT")
	_ = c.conn.Close()
}
