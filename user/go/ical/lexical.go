package ical

import (
	"strings"
	"unicode/utf8"
)

// lexical.go — the byte/line/token surface beneath the property grammar.
//
// RFC 5545 §3.1 is strict here: content lines end in CRLF, folding is CRLF
// followed by one SP or HTAB, property and parameter names are ASCII
// iana-token/x-name bytes, parameter text uses the SAFE-CHAR/QSAFE-CHAR
// classes, values contain no CONTROL or DEL bytes, and non-ASCII bytes must
// form valid UTF-8. Bare LF, a missing final CRLF, a stray CR, invalid
// UTF-8, and malformed parameter chunks are the named "lexical" refusal.
// Recovery may trim a stray trailing CR or split a bare LF solely so the
// damaged component can still be counted and bounded; recovery never clears
// the lexical refusal. Folding is byte concatenation before UTF-8 validation
// so a legal fold inside one multi-octet sequence reconstitutes that sequence.
//
// Case-insensitive tokens are ASCII-only. Go's Unicode case folding is not
// used anywhere in this layer: non-ASCII bytes can appear in parameter/text
// values where RFC 5545 permits UTF-8, but they can never fold into an ASCII
// property name, parameter name, component name, or enumerated token.

type inputLine struct {
	text string
	bad  bool
}

type paramValue struct {
	text   string
	quoted bool
}

type parameter struct {
	name   string
	values []paramValue
}

type contentLine struct {
	name          string
	params        []parameter
	value         string
	paramsPresent bool
	valid         bool
}

// lines splits strict CRLF physical lines and unfolds continuations. LF is
// still useful as damage recovery input, so it splits records too but marks
// the logical line bad; a valid CRLF never does. The final content line must
// also end in CRLF. An orphan continuation is malformed rather than silently
// becoming a line of its own.
func lines(b []byte) []inputLine {
	type physical struct {
		text string
		bad  bool
	}
	var phys []physical
	start := 0
	for i := 0; i < len(b); i++ {
		if b[i] != '\n' {
			continue
		}
		rec := b[start:i]
		bad := false
		if len(rec) == 0 || rec[len(rec)-1] != '\r' {
			bad = true
		} else {
			rec = rec[:len(rec)-1]
		}
		if len(rec) > 0 && rec[len(rec)-1] == '\r' {
			bad = true
			for len(rec) > 0 && rec[len(rec)-1] == '\r' {
				rec = rec[:len(rec)-1]
			}
		}
		phys = append(phys, physical{text: string(rec), bad: bad})
		start = i + 1
	}
	if start < len(b) {
		rec := b[start:]
		for len(rec) > 0 && rec[len(rec)-1] == '\r' {
			rec = rec[:len(rec)-1]
		}
		phys = append(phys, physical{text: string(rec), bad: true})
	}

	out := make([]inputLine, 0, len(phys))
	for _, rec := range phys {
		s := rec.text
		if len(s) > 0 && (s[0] == ' ' || s[0] == '\t') {
			if len(out) == 0 {
				out = append(out, inputLine{text: s[1:], bad: true})
				continue
			}
			out[len(out)-1].text += s[1:]
			out[len(out)-1].bad = out[len(out)-1].bad || rec.bad
			continue
		}
		out = append(out, inputLine{text: s, bad: rec.bad})
	}
	for i := range out {
		if !validContentBytes(out[i].text) {
			out[i].bad = true
		}
	}
	return out
}

func validContentBytes(s string) bool {
	if !utf8.ValidString(s) {
		return false
	}
	for i := 0; i < len(s); i++ {
		c := s[i]
		if (c < 0x20 && c != '\t') || c == 0x7f {
			return false
		}
	}
	return true
}

// prop lexes one unfolded content line. Quoting is significant only in the
// parameter half: a colon inside a quoted parameter value is data, while the
// first colon outside quotes is the name/value separator. The recovered
// fields are returned even when valid=false so the structural parser can
// count and close the damaged component without accepting it.
func prop(ln string) contentLine {
	var cl contentLine
	head, value, ok := cutContentHead(ln)
	cl.value = value
	if !ok {
		cl.name = asciiUpper(head)
		return cl
	}
	nameEnd := len(head)
	for i := 0; i < len(head); i++ {
		if head[i] == ';' {
			nameEnd = i
			break
		}
	}
	rawName := head[:nameEnd]
	cl.name = asciiUpper(rawName)
	cl.valid = tokenASCII(rawName)
	if nameEnd == len(head) {
		return cl
	}
	cl.paramsPresent = true
	params, ok := parseParameters(head[nameEnd+1:])
	cl.params = params
	cl.valid = cl.valid && ok
	return cl
}

func cutContentHead(ln string) (head, value string, ok bool) {
	inQuote := false
	seenSemi := false
	for i := 0; i < len(ln); i++ {
		c := ln[i]
		if c == ';' && !inQuote {
			seenSemi = true
			continue
		}
		if seenSemi && c == '"' {
			inQuote = !inQuote
			continue
		}
		if c == ':' && !inQuote {
			return ln[:i], ln[i+1:], true
		}
	}
	return ln, "", false
}

func parseParameters(s string) ([]parameter, bool) {
	chunks, closed := splitQuoted(s, ';')
	out := make([]parameter, 0, len(chunks))
	ok := closed
	for _, chunk := range chunks {
		k, v, found := strings.Cut(chunk, "=")
		if !found || !tokenASCII(k) {
			ok = false
			continue
		}
		values, validValues := parseParameterValues(v)
		out = append(out, parameter{name: asciiUpper(k), values: values})
		ok = ok && validValues
	}
	return out, ok
}

func parseParameterValues(s string) ([]paramValue, bool) {
	parts, closed := splitQuoted(s, ',')
	out := make([]paramValue, 0, len(parts))
	ok := closed
	for _, part := range parts {
		if len(part) >= 2 && part[0] == '"' && part[len(part)-1] == '"' {
			inner := part[1 : len(part)-1]
			if strings.Contains(inner, "\"") || !validQSafe(inner) {
				ok = false
			}
			out = append(out, paramValue{text: inner, quoted: true})
			continue
		}
		if strings.Contains(part, "\"") || !validParamText(part) {
			ok = false
		}
		out = append(out, paramValue{text: part})
	}
	return out, ok
}

func splitQuoted(s string, sep byte) ([]string, bool) {
	var out []string
	inQuote := false
	start := 0
	for i := 0; i < len(s); i++ {
		switch s[i] {
		case '"':
			inQuote = !inQuote
		case sep:
			if !inQuote {
				out = append(out, s[start:i])
				start = i + 1
			}
		}
	}
	out = append(out, s[start:])
	return out, !inQuote
}

func validParamText(s string) bool {
	for i := 0; i < len(s); i++ {
		c := s[i]
		if c < 0x80 && (c == '"' || c == ';' || c == ':' || c == ',' || c < 0x20 && c != '\t' || c == 0x7f) {
			return false
		}
	}
	return true
}

func validQSafe(s string) bool {
	for i := 0; i < len(s); i++ {
		c := s[i]
		if c < 0x80 && (c == '"' || c < 0x20 && c != '\t' || c == 0x7f) {
			return false
		}
	}
	return true
}

// tokenASCII is the RFC 5234 ASCII token used for iana-token/x-name. It is
// deliberately not Unicode case folding: lowercase ASCII folds, every other
// byte is either literal ASCII token data or invalid.
func tokenASCII(s string) bool {
	if s == "" {
		return false
	}
	for i := 0; i < len(s); i++ {
		c := s[i]
		if (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '-' {
			continue
		}
		return false
	}
	return true
}

func asciiUpper(s string) string {
	var b strings.Builder
	b.Grow(len(s))
	for i := 0; i < len(s); i++ {
		c := s[i]
		if c >= 'a' && c <= 'z' {
			c -= 'a' - 'A'
		}
		b.WriteByte(c)
	}
	return b.String()
}

func asciiEqualFold(a, b string) bool {
	if len(a) != len(b) {
		return false
	}
	for i := 0; i < len(a); i++ {
		ca, cb := a[i], b[i]
		if ca >= 'a' && ca <= 'z' {
			ca -= 'a' - 'A'
		}
		if cb >= 'a' && cb <= 'z' {
			cb -= 'a' - 'A'
		}
		if ca != cb {
			return false
		}
	}
	return true
}

func componentToken(s string) bool {
	return tokenASCII(s)
}
