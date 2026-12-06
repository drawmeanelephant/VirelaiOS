package main

// compose.go — M208b (issue #3823), grown by M227b (issue #4119): the
// window's compose pane — To, Subject, Body, attachments — submitting through
// the exact send path the CLI's `send` verb runs (runSend), so the markers and
// refusals it emits are the same vocabulary. Tab/Enter walk the fields (Enter
// in Body is a newline), printable bytes append, Backspace trims a rune,
// Ctrl-S submits, Ctrl-O raises the shared FilePicker for an attachment,
// Ctrl-N starts a fresh draft slot, Ctrl-D discards the draft behind the
// window's confirm, and Esc closes the pane. Every edit autosaves the bounded
// local draft in draft.go; quote is the read-only reply/forward text rendered
// after the editable body and sent after it.
//
// The model is host-testable: composeKey mutates fields and reports the
// action; the draw pass only reads. sendFn is the wire seam — runSend on the
// guest, a stub in tests.

import "strings"

const (
	compFieldMax  = 120      // To / Subject byte bound
	compAttachMax = 240      // comma-separated attachment paths byte bound (commas in one path refuse)
	compBodyMax   = 4 * 1024 // editable Body byte bound
	compLinesMax  = 56       // rows composeLines materializes for the paint loop
)

const (
	compFieldTo = iota // field ring: To -> Subject -> Body -> Attach
	compFieldSubject
	compFieldBody
	compFieldAttach
	compFieldCount
)

// composeModel is the pane's state — the field texts, the focused one, the
// validated threading headers a reply/forward prefill carries, and the fixed
// draft slot backing the pane. live says the pane owns the keyboard.
type composeModel struct {
	live         bool
	to           []byte
	subject      []byte
	body         []byte
	quote        []byte
	attach       []byte
	field        int
	extraHeaders []string
	draftSlot    int
	draftSeq     int64
}

// compAct is what a key did — the view repaints on any of them and owns the
// actions that need a modal or the wire.
type compAct int

const (
	compNone compAct = iota
	compEdit
	compCancel
	compSend
	compPick
	compNew
	compDiscard
)

// fieldText returns the focused field's buffer.
func (c *composeModel) buf() *[]byte {
	switch c.field {
	case compFieldTo:
		return &c.to
	case compFieldSubject:
		return &c.subject
	case compFieldBody:
		return &c.body
	}
	return &c.attach
}

func (c *composeModel) fieldBound() int {
	switch c.field {
	case compFieldBody:
		return compBodyMax
	case compFieldAttach:
		return compAttachMax
	}
	return compFieldMax
}

// recipients decodes the To field into runSend's --to list. Commas separate
// recipients except inside a quoted local part, so the RFC-valid
// "a,b"@example.com survives as one address.
func (c *composeModel) recipients() []string {
	return recipientList(string(c.to))
}

func recipientList(s string) []string {
	var out []string
	start := 0
	quoted, escaped := false, false
	cut := func(end int) {
		if t := strings.TrimSpace(s[start:end]); t != "" {
			out = append(out, t)
		}
	}
	for i := 0; i < len(s); i++ {
		ch := s[i]
		if escaped {
			escaped = false
			continue
		}
		if quoted && ch == '\\' {
			escaped = true
			continue
		}
		if ch == '"' {
			quoted = !quoted
			continue
		}
		if ch == ',' && !quoted {
			cut(i)
			start = i + 1
		}
	}
	cut(len(s))
	return out
}

// attachmentPaths decodes the Attach field into --attach paths. Commas are
// the only separator and whitespace is significant, so leading/trailing-space
// filenames round-trip; a path containing a comma cannot be represented and
// the picker refuses it by name instead of corrupting it.
func (c *composeModel) attachmentPaths() []string {
	var out []string
	for _, t := range strings.Split(string(c.attach), ",") {
		if t != "" {
			out = append(out, t)
		}
	}
	return out
}

// bodyForSend is the editable body followed by the prefilled quotation, the
// same user-text-then-quote ordering composeReplyBody/composeForwardBody pin.
func (c *composeModel) bodyForSend() string {
	body := string(c.body)
	quote := string(c.quote)
	if quote == "" {
		return body
	}
	if body == "" {
		return quote
	}
	return body + "\n\n" + quote
}

// addAttachmentPath appends one picker result inside the field bound. False
// means full or already present; the caller names the refusal and the field
// stays unchanged.
func (c *composeModel) addAttachmentPath(path string) bool {
	if path == "" || strings.Contains(path, ",") {
		return false
	}
	for _, p := range c.attachmentPaths() {
		if p == path {
			return false
		}
	}
	add := path
	if len(c.attach) != 0 {
		add = "," + path
	}
	if len(c.attach)+len(add) > compAttachMax {
		return false
	}
	c.attach = append(c.attach, add...)
	return true
}

func ctrlLetter(arg0, arg1 uint32, usage uint32, ch byte) bool {
	return arg0 == usage || byte(arg1) == ch || byte(arg1) == ch-'a'+'A'
}

// composeKey routes one EvKeyDown while the pane lives. It swallows every
// printable byte and the editing cluster; nothing leaks to the mail panes'
// letter bindings (a typed 'q' is a 'q', not quit).
func (c *composeModel) composeKey(arg0, arg1 uint32, ctrl bool) compAct {
	if ctrl {
		switch {
		case ctrlLetter(arg0, arg1, 0x16, 's'):
			return compSend
		case ctrlLetter(arg0, arg1, 0x12, 'o'):
			return compPick
		case ctrlLetter(arg0, arg1, 0x11, 'n'):
			return compNew
		case ctrlLetter(arg0, arg1, 0x07, 'd'):
			return compDiscard
		}
		return compNone
	}
	switch arg0 {
	case 0x29: // Esc — close back to the mail panes; the draft remains saved.
		c.live = false
		return compCancel
	case 0x2b: // Tab — next field, always.
		c.field = (c.field + 1) % compFieldCount
		return compEdit
	case 0x28: // Enter — newline in Body, next field above it.
		if c.field == compFieldBody {
			return c.put('\n')
		}
		c.field = (c.field + 1) % compFieldCount
		return compEdit
	case 0x2a: // Backspace — one rune off the focused field.
		b := c.buf()
		if n := len(*b); n > 0 {
			cut := n - 1
			for cut > 0 && (*b)[cut]&0xc0 == 0x80 {
				cut--
			}
			*b = (*b)[:cut]
		}
		return compEdit
	case 0x4f: // Right — next field (the pane's only horizontal).
		c.field = (c.field + 1) % compFieldCount
		return compEdit
	case 0x50: // Left — previous field.
		c.field = (c.field + compFieldCount - 1) % compFieldCount
		return compEdit
	}
	if arg1 >= 0x20 && arg1 < 0x7f {
		return c.put(byte(arg1))
	}
	return compNone
}

// put appends one byte inside the field bound — a full field refuses silently
// (the bound is the pane's, the text stays whole).
func (c *composeModel) put(ch byte) compAct {
	b := c.buf()
	if len(*b) >= c.fieldBound() {
		return compEdit
	}
	*b = append(*b, ch)
	return compEdit
}

func appendBodyLines(out []string, body []byte, prefix string) []string {
	for _, l := range strings.Split(string(body), "\n") {
		if len(out) >= compLinesMax {
			return out
		}
		out = append(out, prefix+l)
	}
	return out
}

// composeLines renders the pane's rows for the draw pass: a title, the
// single-line fields, the editable body unwrapped, the read-only quotation,
// the attachment row, and the key hint. The focused field's row carries the
// '>' marker.
func (c *composeModel) composeLines() []string {
	title := "Compose"
	if c.draftSlot > 0 {
		title += " — " + draftSlotName(c.draftSlot)
	}
	out := []string{title}
	out = append(out, fieldRow("To", string(c.to), c.field == compFieldTo))
	out = append(out, fieldRow("Subject", string(c.subject), c.field == compFieldSubject))
	out = append(out, fieldRow("Body", "", c.field == compFieldBody))
	out = appendBodyLines(out, c.body, "  ")
	if len(c.quote) != 0 {
		if len(out) < compLinesMax {
			out = append(out, "")
		}
		out = appendBodyLines(out, c.quote, "  ")
	}
	if len(out) < compLinesMax {
		out = append(out, fieldRow("Attach", string(c.attach), c.field == compFieldAttach))
	}
	if len(out) < compLinesMax {
		out = append(out, "")
	}
	if len(out) < compLinesMax {
		out = append(out, "tab/enter next · ctrl-s send · ctrl-o attach · esc close")
	}
	return out
}

func fieldRow(name, val string, focus bool) string {
	mark := " "
	if focus {
		mark = ">"
	}
	return mark + " " + name + ": " + val
}
