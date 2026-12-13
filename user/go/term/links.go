package main

import "strings"

// Underline OSC 8 spans without interpreting the text between them. The
// kernel owns placement and URI storage. Only an unfinished OSC survives
// a write boundary, bounded by the tty's osc_max.
type underlineFilter struct {
	esc, collecting bool
	osc             [768]byte
	n               int
}

func (f *underlineFilter) filter(b []byte) []byte {
	var out []byte
	start := 0
	for i, c := range b {
		if f.collecting && (c == '\a' || f.esc && c == '\\') {
			if f.n <= len(f.osc) {
				raw := strings.TrimLeft(string(f.osc[:f.n]), "0")
				if strings.HasPrefix(raw, "8;") {
					_, uri, ok := strings.Cut(raw[2:], ";")
					out = append(out, b[start:i+1]...)
					start = i + 1
					if ok && uri != "" {
						out = append(out, "\x1b[4m"...)
					} else {
						out = append(out, "\x1b[24m"...)
					}
				}
			}
			f.collecting, f.esc = false, false
			continue
		}
		if f.esc {
			f.collecting, f.n = c == ']', 0
		} else if c == 0x18 || c == 0x1a {
			f.collecting = false
		} else if f.collecting && c != 0x1b && f.n <= len(f.osc) {
			if f.n < len(f.osc) {
				f.osc[f.n] = c
			}
			f.n++
		}
		f.esc = c == 0x1b
	}
	if start == 0 {
		return b
	}
	return append(out, b[start:]...)
}

// linkURIScheme is the scheme a URI leads with, lower-cased — the name a
// refusal prints. "" when the URI has no scheme prefix.
func linkURIScheme(uri string) string {
	i := strings.IndexByte(uri, ':')
	if i <= 0 {
		return ""
	}
	s := uri[:i]
	for j := 0; j < len(s); j++ {
		c := s[j]
		ok := (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
			(j > 0 && (c >= '0' && c <= '9' || c == '+' || c == '-' || c == '.'))
		if !ok {
			return ""
		}
	}
	return strings.ToLower(s)
}

// --- input-side: SGR mouse reports (M73i encodeMouse ?1006 form) ---

// mouseRep is one decoded SGR mouse report.
type mouseRep struct {
	btn     uint8
	col     int
	row     int
	release bool // final 'm' (release) vs 'M' (press/drag/wheel)
}

// mouseFilter strips `ESC [ < b ; x ; y M|m` reports out of the tty input
// stream before the shlib editor sees them. Any other byte sequence —
// including every other escape — passes through byte-identically and in
// order. A partial report survives across reads; a sequence that stops
// matching flushes back to the editor verbatim. The matcher is a small
// explicit state: 0 ground, 1 saw ESC, 2 saw `[`, 3 collecting the
// report's numeric body.
type mouseFilter struct {
	pend     [mouseRepMax]byte
	pendN    int
	reps     []mouseRep
	pressC   int // click bookkeeping: press cell, -1 = none
	pressR   int
	pressURI string
}

func newMouseFilter() *mouseFilter { return &mouseFilter{pressC: -1} }

const mouseRepMax = 32

// extract splits chunk into editor-clean input plus any complete mouse
// reports, preserving order.
func (m *mouseFilter) extract(chunk []byte) ([]byte, []mouseRep) {
	var clean []byte
	m.reps = m.reps[:0]
	flush := func() {
		clean = append(clean, m.pend[:m.pendN]...)
		m.pendN = 0
	}
	for _, c := range chunk {
		if m.pendN == 0 {
			if c == 0x1b {
				m.pend[0] = c
				m.pendN = 1
			} else {
				clean = append(clean, c)
			}
			continue
		}
		if m.pendN >= mouseRepMax {
			flush()
			if c == 0x1b {
				m.pend[0] = c
				m.pendN = 1
			} else {
				clean = append(clean, c)
			}
			continue
		}
		m.pend[m.pendN] = c
		m.pendN++
		switch {
		case m.pendN == 2:
			if c != '[' {
				flush()
			}
		case m.pendN == 3:
			if c != '<' {
				flush()
			}
		case c == 'M' || c == 'm':
			if r, ok := decodeMouseRep(m.pend[:m.pendN]); ok {
				m.reps = append(m.reps, r)
				m.pendN = 0
			} else {
				flush()
			}
		case (c < '0' || c > '9') && c != ';':
			flush()
		}
	}
	return clean, m.reps
}

// decodeMouseRep parses `ESC [ < b ; x ; y M|m` (pend includes the ESC).
func decodeMouseRep(p []byte) (mouseRep, bool) {
	var r mouseRep
	if len(p) < 7 {
		return r, false
	}
	final := p[len(p)-1]
	if final != 'm' && final != 'M' {
		return r, false
	}
	r.release = final == 'm'
	var vals [3]int
	vi := 0
	for i := 3; i < len(p)-1; i++ {
		c := p[i]
		if c == ';' {
			vi++
			if vi > 2 {
				return r, false
			}
			continue
		}
		vals[vi] = vals[vi]*10 + int(c-'0')
	}
	if vi != 2 {
		return r, false
	}
	r.btn = uint8(vals[0])
	r.col, r.row = vals[1], vals[2]
	return r, true
}

// A same-cell left click can still miss: scrolling or new output may
// have changed the target since the press.
func (m *mouseFilter) clickLink(r mouseRep, lookup func(int, int) string) (string, bool) {
	col, row, uri := m.pressC, m.pressR, m.pressURI
	m.pressC, m.pressURI = -1, ""
	if r.btn&0x3 != 0 || r.btn&0x40 != 0 || r.col < 1 || r.row < 1 {
		return "", false
	}
	if !r.release {
		m.pressC, m.pressR, m.pressURI = r.col, r.row, lookup(r.col, r.row)
		return "", false
	}
	if col != r.col || row != r.row {
		return "", false
	}
	if uri == "" || lookup(col, row) != uri {
		return "", true
	}
	return uri, true
}
