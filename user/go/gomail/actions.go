package main

// actions.go — M227a (issue #4118): the mail actions engine. Reply and
// forward compose threaded, quoted submissions from a message the IMAP
// wire just proved; flag/copy/move/delete mutate through UID commands;
// append publishes one composed or file-backed RFC822 message. MOVE is a
// capability, UIDPLUS is the only safe fallback (UID COPY + UID STORE
// \Deleted + UID EXPUNGE), and permanent delete stands behind the
// explicit --confirm consent bit. Mutations conservatively invalidate the
// affected mailbox cache: memory never keeps sequence rows a renumbering
// server action may have invalidated.

import "strings"

const appendBytesMax = bodyByteMax

// --- IMAP action protocol -------------------------------------------------

// capabilities issues CAPABILITY and decodes the untagged row into a
// lower-case token set. The action verbs probe before depending on MOVE or
// UIDPLUS; baseline IMAP4rev1 verbs still tolerate a sparse row.
func (c *imapClient) capabilities() (map[string]bool, error) {
	unt, err := c.commandOK("capability", "CAPABILITY")
	if err != nil {
		return nil, err
	}
	out := map[string]bool{}
	for _, u := range unt {
		toks, _ := u.([]form)
		if len(toks) < 2 {
			continue
		}
		star, _ := formStr(toks[0])
		verb, _ := formStr(toks[1])
		if star != "*" || !asciiEqualFold(verb, "CAPABILITY") {
			continue
		}
		for _, t := range toks[2:] {
			if s, ok := formStr(t); ok {
				out[lowerASCII(s)] = true
			}
		}
	}
	if len(out) == 0 {
		return nil, protoErr("imap capability missing", "")
	}
	return out, nil
}

// uidForSeq resolves the selected mailbox's sequence number to its UID.
// Mutation verbs use the UID command forms so a renumbering between SELECT
// and the action cannot retarget the wire operation.
func (c *imapClient) uidForSeq(seq int) (int, error) {
	rows, err := c.commandOK("fetch", "FETCH "+itoa(int64(seq))+" (UID)")
	if err != nil {
		return 0, err
	}
	uid := 0
	proven := false
	for _, r := range rows {
		toks, _ := r.([]form)
		seqN, seqOK, itemList, shapeOK := fetchRowShape(toks)
		if !shapeOK || !seqOK || seqN != seq {
			continue
		}
		// The resolved UID targets mutation commands: it must be exactly
		// one consistent canonical atom in the lossless stream. Missing
		// means an interleaved flags update — the real row may follow —
		// but malformed or contradictory identity evidence never yields
		// a partial answer, and two rows disagreeing fail closed.
		u, state := uidEvidence(decodeItems(itemList))
		if state == uidMissing {
			continue
		}
		if state != uidProven {
			return 0, protoErr("imap uid evidence malformed for ", itoa(int64(seq)))
		}
		if proven && uid != u {
			return 0, protoErr("imap contradictory uid for ", itoa(int64(seq)))
		}
		uid, proven = u, true
	}
	if proven {
		return uid, nil
	}
	return 0, protoErr("imap no uid for ", itoa(int64(seq)))
}

func (c *imapClient) uidStoreFlags(uid int, op, flag string) error {
	_, err := c.commandOK("store", "UID STORE "+itoa(int64(uid))+" "+op+"FLAGS.SILENT ("+flag+")")
	return err
}

func (c *imapClient) uidCopy(uid int, dest string) error {
	if !imapStringSafe(dest) {
		return protoErr("refuse mailbox", "")
	}
	_, err := c.commandOK("copy", "UID COPY "+itoa(int64(uid))+" "+quote(dest))
	return err
}

func (c *imapClient) uidMove(uid int, dest string) error {
	if !imapStringSafe(dest) {
		return protoErr("refuse mailbox", "")
	}
	_, err := c.commandOK("move", "UID MOVE "+itoa(int64(uid))+" "+quote(dest))
	return err
}

func (c *imapClient) uidExpunge(uid int) error {
	_, err := c.commandOK("expunge", "UID EXPUNGE "+itoa(int64(uid)))
	return err
}

// appendMessage runs one APPEND with a synchronising literal. The command
// continuation and the tagged completion share command()'s one absolute
// deadline; a server that answers NO/BAD instead of '+' is named through
// the same refusal shape as every other tagged command.
func (c *imapClient) appendMessage(box string, flags []string, msg []byte) error {
	if !imapStringSafe(box) {
		return protoErr("refuse mailbox", "")
	}
	cmd := "APPEND " + quote(box)
	if len(flags) > 0 {
		cmd += " (" + strings.Join(flags, " ") + ")"
	}
	cmd += " {" + itoa(int64(len(msg))) + "}"

	c.tag++
	tag := "a" + itoa(int64(c.tag))
	if _, err := c.conn.Write([]byte(tag + " " + cmd + "\r\n")); err != nil {
		return err
	}
	c.conn.SetReadDeadline(c.now() + cmdWaitNs)
	untBytes := 0
	for i := 0; i < maxUntagged; i++ {
		rec, err := c.readRecordForTag(tag)
		if err != nil {
			return err
		}
		untBytes += len(rec)
		if untBytes > untaggedBytesMax {
			return protoErr("imap untagged aggregate", "")
		}
		head := recordHead(rec)
		if head == "*" {
			// RFC 3501 permits untagged data while the continuation is
			// pending. APPEND has no use for it here; the count and byte
			// caps above remain its bounds.
			continue
		}
		if head == "+" {
			if _, err := c.conn.Write(append(append([]byte(nil), msg...), '\r', '\n')); err != nil {
				return err
			}
			_, status, err := c.collect(tag)
			if err != nil {
				return err
			}
			if !imapStatusOK(status) {
				return protoErr("imap append refused: ", status)
			}
			return nil
		}
		if head == tag {
			status, _, err := parseTaggedResponse(rec, tag)
			if err != nil {
				return err
			}
			return protoErr("imap append refused: ", status)
		}
		return protoErr("imap append bad continuation", "")
	}
	return protoErr("imap append continuation flood", "")
}

// --- argv shape and validation ---------------------------------------------

// parseMsgSeqArgs decodes the shared '[mbox] <seq>' prefix. A numeric
// first token is the sequence on the remembered box; otherwise the first
// token is the mailbox and the second must be numeric.
func parseMsgSeqArgs(args []string) (mbox string, seq int, rest []string, ok bool) {
	if len(args) == 0 {
		return "", 0, nil, false
	}
	if n, yes := parseUint(args[0]); yes {
		if n <= 0 {
			return "", 0, nil, false
		}
		return "", int(n), args[1:], true
	}
	if len(args) < 2 {
		return "", 0, nil, false
	}
	n, yes := parseUint(args[1])
	if !yes || n <= 0 {
		return "", 0, nil, false
	}
	return args[0], int(n), args[2:], true
}

// mailboxNameOK is the wire boundary for names the action verbs quote into
// IMAP commands: one bounded line, never CRLF command injection.
func mailboxNameOK(s string) bool {
	return s != "" && len(s) <= 128 && imapStringSafe(s)
}

func refuseBadMailbox(_ string) error {
	return protoErr("refuse mailbox", "")
}

// canonicalFlagOp validates '+seen'/'-flagged'-style input and returns the
// wire operation and flag spelling. \Deleted is deliberately not a flag
// verb shortcut: delete owns the destructive path and its consent rule.
func canonicalFlagOp(s string) (op, flag, canon string, err error) {
	if len(s) < 2 || (s[0] != '+' && s[0] != '-') {
		return "", "", "", protoErr("refuse flag ", s)
	}
	name := lowerASCII(s[1:])
	wire := ""
	switch name {
	case "seen":
		wire = "\\Seen"
	case "answered":
		wire = "\\Answered"
	case "flagged":
		wire = "\\Flagged"
	case "draft":
		wire = "\\Draft"
	default:
		return "", "", "", protoErr("refuse flag ", s)
	}
	return string(s[0]), wire, string(s[0]) + name, nil
}

// --- mutation sessions ------------------------------------------------------

// prepareMutation dials, SELECTs the mailbox, probes capabilities, and
// resolves the sequence number to a UID. Any failure closes the session;
// the caller owns the client only on success.
func prepareMutation(cfg Config, mbox string, seq int) (*imapClient, map[string]bool, int, error) {
	if !mailboxNameOK(mbox) {
		return nil, nil, 0, refuseBadMailbox(mbox)
	}
	c, err := dialIMAP(cfg)
	if err != nil {
		return nil, nil, 0, err
	}
	ok := false
	defer func() {
		if !ok {
			c.logout()
		}
	}()
	exists, err := c.selectBox(mbox)
	if err != nil {
		return nil, nil, 0, err
	}
	say("gomail: select " + mbox + " exists=" + itoa(int64(exists)))
	if seq > exists {
		return nil, nil, 0, protoErr("refuse ", itoa(int64(seq))+" past exists")
	}
	caps, err := c.capabilities()
	if err != nil {
		return nil, nil, 0, err
	}
	uid, err := c.uidForSeq(seq)
	if err != nil {
		return nil, nil, 0, err
	}
	say("gomail: uid " + itoa(int64(seq)) + " " + itoa(int64(uid)))
	ok = true
	return c, caps, uid, nil
}

func refuseStaleMessage() error { return mailError{"gomail: refuse stale message"} }

// revalidateIdentity proves the cached row still names a live message:
// UIDVALIDITY generation matches and the UID still resolves. The returned
// envelope carries the message's CURRENT sequence number, which the prefill
// composer needs because renumbering never changes the UID but always
// changes the seq a body fetch must ask for.
func revalidateIdentity(c *imapClient, h cachedHdr) (Header, error) {
	if c.uidValidity == 0 || c.uidValidity != h.uidv {
		return Header{}, refuseStaleMessage()
	}
	eh, err := c.envelopeForUID(h.uid)
	if err != nil {
		return Header{}, refuseStaleMessage()
	}
	return eh, nil
}

func validateMutationIdentity(c *imapClient, h cachedHdr) error {
	_, err := revalidateIdentity(c, h)
	return err
}

// prepareMutationIdentity revalidates the cached message identity the window
// displayed. UIDVALIDITY must still match and the UID must still resolve in
// the selected mailbox; anything else means the cached row is memory of a
// different mailbox generation or a message that is no longer there.
func prepareMutationIdentity(cfg Config, h cachedHdr) (*imapClient, map[string]bool, int, error) {
	if !mailboxNameOK(h.box) {
		return nil, nil, 0, refuseBadMailbox(h.box)
	}
	if h.uid <= 0 || h.uidv <= 0 {
		return nil, nil, 0, mailError{"gomail: refuse message identity"}
	}
	c, err := imapDial(cfg)
	if err != nil {
		return nil, nil, 0, err
	}
	ok := false
	defer func() {
		if !ok {
			c.logout()
		}
	}()
	exists, err := c.selectBox(h.box)
	if err != nil {
		return nil, nil, 0, err
	}
	say("gomail: select " + h.box + " exists=" + itoa(int64(exists)))
	caps, err := c.capabilities()
	if err != nil {
		return nil, nil, 0, err
	}
	if err := validateMutationIdentity(c, h); err != nil {
		return nil, nil, 0, err
	}
	say("gomail: uid " + itoa(int64(h.seq)) + " " + itoa(int64(h.uid)))
	ok = true
	return c, caps, h.uid, nil
}

// moveWithCaps performs the move the server can honestly support. MOVE is
// the single-command form; without it UIDPLUS is the only safe fallback
// because UID EXPUNGE cannot expunge unrelated \Deleted mail. attempted is
// true once any mutating command reached the wire, so the caller can drop
// cache memory even when a later half fails.
func moveWithCaps(c *imapClient, caps map[string]bool, uid int, dest, verb string) (attempted bool, err error) {
	if caps["move"] {
		return true, c.uidMove(uid, dest)
	}
	if !caps["uidplus"] {
		return false, protoErr("refuse "+verb+" ", "capability")
	}
	if err := c.uidCopy(uid, dest); err != nil {
		return true, err
	}
	if err := c.uidStoreFlags(uid, "+", "\\Deleted"); err != nil {
		return true, err
	}
	if err := c.uidExpunge(uid); err != nil {
		return true, err
	}
	return true, nil
}

func cacheInvalidateBoxes(boxes ...string) {
	seen := map[string]bool{}
	for _, box := range boxes {
		key := cacheBoxKey(box)
		if box == "" || seen[key] {
			continue
		}
		seen[key] = true
		cacheInvalidateBox(box)
	}
}

func runFlag(cfg Config, mbox string, seq int, flagArg string) error {
	op, flag, canon, err := canonicalFlagOp(flagArg)
	if err != nil {
		return err
	}
	c, _, uid, err := prepareMutation(cfg, mbox, seq)
	if err != nil {
		return err
	}
	defer c.logout()
	if err := c.uidStoreFlags(uid, op, flag); err != nil {
		return err
	}
	say("gomail: flag " + itoa(int64(seq)) + " " + canon)
	return nil
}

func runCopy(cfg Config, mbox string, seq int, dest string) error {
	if !mailboxNameOK(dest) {
		return refuseBadMailbox(dest)
	}
	c, _, uid, err := prepareMutation(cfg, mbox, seq)
	if err != nil {
		return err
	}
	defer c.logout()
	if err := c.uidCopy(uid, dest); err != nil {
		return err
	}
	say("gomail: copy " + itoa(int64(seq)) + " " + dest)
	cacheInvalidateBox(dest)
	return nil
}

func finishMove(c *imapClient, caps map[string]bool, mbox string, seq, uid int, dest string) error {
	defer c.logout()
	attempted, err := moveWithCaps(c, caps, uid, dest, "move")
	if attempted {
		cacheInvalidateBoxes(mbox, dest)
	}
	if err != nil {
		return err
	}
	say("gomail: move " + itoa(int64(seq)) + " " + dest)
	return nil
}

func runMove(cfg Config, mbox string, seq int, dest string) error {
	if !mailboxNameOK(dest) {
		return refuseBadMailbox(dest)
	}
	c, caps, uid, err := prepareMutation(cfg, mbox, seq)
	if err != nil {
		return err
	}
	return finishMove(c, caps, mbox, seq, uid, dest)
}

// runMoveIdentity is the window move path: it mutates the revalidated UID the
// user saw, never whichever message happens to occupy the row's old sequence.
func runMoveIdentity(cfg Config, h cachedHdr, dest string) error {
	if !mailboxNameOK(dest) {
		return refuseBadMailbox(dest)
	}
	c, caps, uid, err := prepareMutationIdentity(cfg, h)
	if err != nil {
		return err
	}
	return finishMove(c, caps, h.box, h.seq, uid, dest)
}

// runDelete is move-to-Trash by default. --expunge selects the permanent
// form, which both requires UIDPLUS (so UID EXPUNGE cannot destroy unrelated
// deleted mail) and the explicit --confirm consent bit checked before any
// socket opens.
func finishDelete(c *imapClient, caps map[string]bool, mbox string, seq, uid int, expunge bool) error {
	defer c.logout()
	if !expunge {
		attempted, err := moveWithCaps(c, caps, uid, "Trash", "delete")
		if attempted {
			cacheInvalidateBoxes(mbox, "Trash")
		}
		if err != nil {
			return err
		}
		say("gomail: delete " + itoa(int64(seq)) + " trash")
		return nil
	}
	if !caps["uidplus"] {
		return protoErr("refuse expunge capability ", "uidplus")
	}
	mutated := false
	if err := c.uidStoreFlags(uid, "+", "\\Deleted"); err != nil {
		return err
	}
	mutated = true
	if err := c.uidExpunge(uid); err != nil {
		if mutated {
			cacheInvalidateBox(mbox)
		}
		return err
	}
	cacheInvalidateBox(mbox)
	say("gomail: delete " + itoa(int64(seq)) + " expunge")
	return nil
}

func runDelete(cfg Config, mbox string, seq int, expunge, confirm bool) error {
	if expunge && !confirm {
		return mailError{"gomail: refuse delete consent"}
	}
	c, caps, uid, err := prepareMutation(cfg, mbox, seq)
	if err != nil {
		return err
	}
	return finishDelete(c, caps, mbox, seq, uid, expunge)
}

// runDeleteIdentity is the window delete path behind the same identity proof
// as runMoveIdentity. The in-window confirm supplies the consent bit before
// any socket opens.
func runDeleteIdentity(cfg Config, h cachedHdr, expunge, confirm bool) error {
	if expunge && !confirm {
		return mailError{"gomail: refuse delete consent"}
	}
	c, caps, uid, err := prepareMutationIdentity(cfg, h)
	if err != nil {
		return err
	}
	return finishDelete(c, caps, h.box, h.seq, uid, expunge)
}

// appendFlags gives the two named use cases honest default flags: drafts
// are drafts, sent copies are already read. Other boxes carry no flags.
func appendFlags(box string) []string {
	switch lowerASCII(box) {
	case "drafts":
		return []string{"\\Draft"}
	case "sent":
		return []string{"\\Seen"}
	}
	return nil
}

func normalizeRFC822(msg []byte) []byte {
	s := normalizeCRLF(string(msg))
	if !strings.HasSuffix(s, "\r\n") {
		s += "\r\n"
	}
	return []byte(s)
}

// runAppend publishes one RFC822 message through APPEND. --file appends
// the file's own message bytes (CRLF-normalised inside the bound); without
// it the same composer as send renders the --to/--subject/--body/--attach
// form, so Drafts and Sent never need a second message grammar.
func runAppend(cfg Config, box string, o options) error {
	// Resolve the external credential before the local composer allocates;
	// dialIMAP reuses the one answer rather than consulting the store twice.
	if err := cfg.resolvePass(); err != nil {
		return err
	}
	if !mailboxNameOK(box) {
		return refuseBadMailbox(box)
	}
	var msg []byte
	if o.file != "" {
		data, rc := sendReadFile(o.file, appendBytesMax+1)
		if rc < 0 {
			return protoErr("refuse append unreadable ", o.file)
		}
		if len(data) > appendBytesMax {
			return protoErr("refuse append too-large ", o.file)
		}
		if len(data) == 0 {
			return protoErr("refuse append empty ", o.file)
		}
		msg = normalizeRFC822(data)
	} else {
		atts, err := loadSendAttachments(o.attach)
		if err != nil {
			return err
		}
		from := cfg.fromAddr()
		if from == "" {
			return protoErr("append needs from (file or --from)", "")
		}
		msg, err = buildMessageWithAttachments(from, o.to, o.subject, o.body, atts)
		if err != nil {
			return err
		}
	}
	if len(msg) > appendBytesMax {
		return protoErr("refuse append too-large ", box)
	}
	c, err := dialIMAP(cfg)
	if err != nil {
		return err
	}
	defer c.logout()
	if err := c.appendMessage(box, appendFlags(box), msg); err != nil {
		return err
	}
	say("gomail: append " + box + " bytes=" + itoa(int64(len(msg))))
	cacheInvalidateBox(box)
	return nil
}

// --- reply/forward composition ----------------------------------------------

// envelopeOne fetches the one envelope the action verbs compose from.
func envelopeOne(c *imapClient, seq int) (Header, error) {
	hdrs, err := c.envelopes(seq, seq)
	if err != nil {
		return Header{}, err
	}
	for _, h := range hdrs {
		if h.Seq == seq {
			return h, nil
		}
	}
	return Header{}, protoErr("imap no envelope for ", itoa(int64(seq)))
}

// loadComposable SELECTs the mailbox and loads the envelope plus readable
// body the reply/forward composer quotes.
func loadComposable(c *imapClient, mbox string, seq int) (Header, string, []byte, error) {
	exists, err := c.selectBox(mbox)
	if err != nil {
		return Header{}, "", nil, err
	}
	say("gomail: select " + mbox + " exists=" + itoa(int64(exists)))
	if seq > exists {
		return Header{}, "", nil, protoErr("refuse ", itoa(int64(seq))+" past exists")
	}
	h, err := envelopeOne(c, seq)
	if err != nil {
		return Header{}, "", nil, err
	}
	_, body, data, err := fetchReadable(c, seq)
	if err != nil {
		return Header{}, "", nil, err
	}
	if body == nil {
		return Header{}, "", nil, protoErr("refuse ", itoa(int64(seq))+" no readable text")
	}
	return h, body.mimeType(), data, nil
}

func quoteText(mime string, data []byte) string {
	text := string(data)
	if mime == "text/html" {
		text = stripHTML(text)
	}
	text = strings.ReplaceAll(text, "\r\n", "\n")
	text = strings.ReplaceAll(text, "\r", "\n")
	return strings.TrimRight(text, "\n")
}

func quoteLines(text string) string {
	if text == "" {
		return ">"
	}
	var out []string
	for _, line := range strings.Split(text, "\n") {
		out = append(out, "> "+line)
	}
	return strings.Join(out, "\n")
}

func composeReplyBody(userBody string, h Header, mime string, data []byte) string {
	prefix := ""
	if userBody != "" {
		prefix = userBody + "\n\n"
	}
	who := h.From
	if who == "" || who == "?" {
		who = h.FromAddr
	}
	return prefix + "On " + h.Date + ", " + who + " wrote:\n" + quoteLines(quoteText(mime, data))
}

func composeForwardBody(userBody string, h Header, mime string, data []byte) string {
	prefix := ""
	if userBody != "" {
		prefix = userBody + "\n\n"
	}
	to := strings.Join(h.To, ", ")
	return prefix + "--- forwarded message ---\n" +
		"From: " + h.From + "\n" +
		"To: " + to + "\n" +
		"Subject: " + h.Subject + "\n" +
		"Date: " + h.Date + "\n\n" +
		quoteLines(quoteText(mime, data))
}

func subjectWithPrefix(prefix, subject string) string {
	if strings.HasPrefix(lowerASCII(subject), lowerASCII(prefix)) {
		return subject
	}
	return prefix + " " + subject
}

func headerLineUnsafe(s string) bool {
	return !headerValueSafe(s)
}

// threadingHeaders renders the reply/forward threading pair. A message
// without a Message-ID cannot honestly thread, so that is a named refusal
// rather than a silently invented header.
func threadingHeaders(h Header, verb string) ([]string, error) {
	if h.MessageID == "" {
		return nil, protoErr("refuse "+verb+" ", "no-message-id")
	}
	if headerLineUnsafe(h.MessageID) || headerLineUnsafe(h.InReplyTo) {
		return nil, protoErr("refuse "+verb+" ", "bad-message-id")
	}
	refs := strings.TrimSpace(h.InReplyTo + " " + h.MessageID)
	return []string{
		"In-Reply-To: " + h.MessageID,
		"References: " + refs,
	}, nil
}

func sameAddr(a, b string) bool { return lowerASCII(a) == lowerASCII(b) }

func appendRecipient(out []string, seen map[string]bool, addr, self string) []string {
	if addr == "" || sameAddr(addr, self) {
		return out
	}
	key := lowerASCII(addr)
	if seen[key] {
		return out
	}
	seen[key] = true
	return append(out, addr)
}

// replyRecipients chooses the reply target: Reply-To when the envelope
// carries one, else the author. --all adds the original To/Cc audience,
// excluding the sender's own address and deduplicating case-insensitively.
func replyRecipients(h Header, all bool, self string) []string {
	base := h.ReplyTo
	if len(base) == 0 && h.FromAddr != "" {
		base = []string{h.FromAddr}
	}
	seen := map[string]bool{}
	var out []string
	for _, a := range base {
		out = appendRecipient(out, seen, a, self)
	}
	if all {
		for _, a := range h.To {
			out = appendRecipient(out, seen, a, self)
		}
		for _, a := range h.Cc {
			out = appendRecipient(out, seen, a, self)
		}
	}
	return out
}

func sendActionMessage(cfg Config, to []string, subject, body string, extra []string) error {
	from := cfg.fromAddr()
	if from == "" {
		return protoErr("send needs from (file or --from)", "")
	}
	msg, err := buildMessageWithHeaders(from, to, subject, body, nil, extra)
	if err != nil {
		return err
	}
	return sendMessage(cfg, from, to, msg)
}

// fetchWireComposition loads the envelope and readable body once, then closes
// the IMAP session before any compose/send work. The window's prefill and the
// CLI verbs share this exact wire path.
func fetchWireComposition(cfg Config, mbox string, seq int) (Header, string, []byte, error) {
	c, err := dialIMAP(cfg)
	if err != nil {
		return Header{}, "", nil, err
	}
	h, mime, data, err := loadComposable(c, mbox, seq)
	c.logout()
	return h, mime, data, err
}

func runReply(cfg Config, mbox string, seq int, all bool, o options) error {
	h, mime, data, err := fetchWireComposition(cfg, mbox, seq)
	if err != nil {
		return err
	}
	extra, err := threadingHeaders(h, "reply")
	if err != nil {
		return err
	}
	to := replyRecipients(h, all, cfg.fromAddr())
	if len(to) == 0 {
		return protoErr("refuse reply ", "no-recipient")
	}
	body := composeReplyBody(o.body, h, mime, data)
	subject := subjectWithPrefix("Re:", h.Subject)
	if err := sendActionMessage(cfg, to, subject, body, extra); err != nil {
		return err
	}
	verb := "reply"
	if all {
		verb = "reply-all"
	}
	say("gomail: " + verb + " " + itoa(int64(seq)) + " to=" + strings.Join(to, ","))
	return nil
}

func runForward(cfg Config, mbox string, seq int, o options) error {
	if len(o.to) == 0 {
		return protoErr("forward needs --to", "")
	}
	h, mime, data, err := fetchWireComposition(cfg, mbox, seq)
	if err != nil {
		return err
	}
	extra, err := threadingHeaders(h, "forward")
	if err != nil {
		return err
	}
	body := composeForwardBody(o.body, h, mime, data)
	subject := subjectWithPrefix("Fwd:", h.Subject)
	if err := sendActionMessage(cfg, o.to, subject, body, extra); err != nil {
		return err
	}
	say("gomail: forward " + itoa(int64(seq)) + " to=" + strings.Join(o.to, ","))
	return nil
}

// actionPrefill is the window's editable draft seed. quote is the read-only
// quoted/forwarded text generated by the M227a composition functions with an
// empty user body; the pane sends editable-text + blank line + quote.
type actionPrefill struct {
	to      []string
	subject string
	quote   string
	extra   []string
}

// prefillAction composes a reply/reply-all/forward seed from the wire-proven
// message without submitting anything. The window acts on the DISPLAYED
// message, so the cached row's UID/UIDVALIDITY identity is revalidated before
// any composition — renumbering between the fetch and the keypress can never
// silently retarget the reply onto a replacement message. Every refusal is
// the same named refusal the CLI action would produce before SMTP.
func prefillAction(cfg Config, h cachedHdr, verb string) (actionPrefill, error) {
	var out actionPrefill
	switch verb {
	case "reply", "reply-all", "forward":
	default:
		return out, protoErr("refuse prefill ", verb)
	}
	if !mailboxNameOK(h.box) {
		return out, refuseBadMailbox(h.box)
	}
	if h.uid <= 0 || h.uidv <= 0 {
		return out, mailError{"gomail: refuse message identity"}
	}
	c, err := imapDial(cfg)
	if err != nil {
		return out, err
	}
	defer c.logout()
	exists, err := c.selectBox(h.box)
	if err != nil {
		return out, err
	}
	say("gomail: select " + h.box + " exists=" + itoa(int64(exists)))
	eh, err := revalidateIdentity(c, h)
	if err != nil {
		return out, err
	}
	// The body fetch stays UID-addressed end-to-end: a concurrent expunge
	// after the probe can only fail the fetch — never quote a replacement
	// occupant of the renumbered seq, and never mix two occupants' halves.
	// eh's envelope/threading and the quoted body are the same identity.
	_, body, data, err := fetchReadableUID(c, h.uid)
	if err != nil {
		if _, gone := err.(errNoUID); gone {
			return out, refuseStaleMessage()
		}
		return out, err
	}
	if body == nil {
		return out, protoErr("refuse ", itoa(int64(eh.Seq))+" no readable text")
	}
	mime := body.mimeType()
	extra, err := threadingHeaders(eh, "reply")
	if err != nil {
		return out, err
	}
	out.extra = extra
	switch verb {
	case "reply", "reply-all":
		out.to = replyRecipients(eh, verb == "reply-all", cfg.fromAddr())
		if len(out.to) == 0 {
			return out, protoErr("refuse reply ", "no-recipient")
		}
		out.subject = subjectWithPrefix("Re:", eh.Subject)
		out.quote = composeReplyBody("", eh, mime, data)
	case "forward":
		out.subject = subjectWithPrefix("Fwd:", eh.Subject)
		out.quote = composeForwardBody("", eh, mime, data)
	}
	return out, nil
}
