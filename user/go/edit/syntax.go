package main

// syntax.go — bounded Go syntax painting. walkGoSpans is the single span
// scanner: classifyGo uses it for the bracket lexer's whole-buffer table,
// while the paint path stores classes only for the rows in the viewport.
// Keyword recognition is a switch, not a map or generated table: writable
// data is a measured image budget here, so this feature does not buy its
// convenience with runtime-initialized tables.

import (
	"unicode/utf8"

	"virelai/theme"
	"virelai/webrender/font"
)

// walkGoSpans reports each string/rune literal and comment span in buf.
// It is the scanning half of classifyGo, kept exact so brackets and paint
// never maintain two Go lexers. end is exclusive; line comments and
// newline-terminated quoted literals leave the newline itself as code.
func walkGoSpans(buf []byte, fn func(start, end int, cls byte)) {
	i := 0
	for i < len(buf) {
		switch buf[i] {
		case '/':
			if i+1 < len(buf) && buf[i+1] == '/' {
				end := i + 2
				for end < len(buf) && buf[end] != '\n' {
					end++
				}
				fn(i, end, clsCmt)
				i = end
				continue
			}
			if i+1 < len(buf) && buf[i+1] == '*' {
				end := i + 2
				for end+1 < len(buf) && !(buf[end] == '*' && buf[end+1] == '/') {
					end++
				}
				if end+1 < len(buf) {
					end += 2 // the closing */
				} else {
					end = len(buf)
				}
				fn(i, end, clsCmt)
				i = end
				continue
			}
			i++
		case '"', '\'':
			q := buf[i]
			end := i + 1
			for end < len(buf) && buf[end] != q && buf[end] != '\n' {
				if buf[end] == '\\' && end+1 < len(buf) {
					end++
				}
				end++
			}
			if end < len(buf) && buf[end] == q {
				end++
			}
			fn(i, end, clsStr)
			i = end
		case '`':
			end := i + 1
			for end < len(buf) && buf[end] != '`' {
				end++
			}
			if end < len(buf) {
				end++
			}
			fn(i, end, clsStr)
			i = end
		default:
			i++
		}
	}
}

// classifyGoViewport returns classes for buf[lo:hi] only. The walk still
// scans the prefix so a block comment or raw string that opened above the
// viewport classifies the visible rows correctly; the representation is
// bounded by the viewport, never by the file.
func classifyGoViewport(buf []byte, lo, hi int) []byte {
	if lo < 0 {
		lo = 0
	}
	if hi > len(buf) {
		hi = len(buf)
	}
	if hi < lo {
		hi = lo
	}
	out := make([]byte, hi-lo)
	walkGoSpans(buf, func(start, end int, cls byte) {
		if start < lo {
			start = lo
		}
		if end > hi {
			end = hi
		}
		for i := start; i < end; i++ {
			out[i-lo] = cls
		}
	})
	return out
}

func goClassAt(cls []byte, base, off int) byte {
	if off < base || off-base >= len(cls) {
		return clsCode
	}
	return cls[off-base]
}

func goIdentStart(b byte) bool {
	return b == '_' || b >= 0x80 || b >= 'a' && b <= 'z' || b >= 'A' && b <= 'Z'
}

func goIdentPart(b byte) bool {
	return goIdentStart(b) || b >= '0' && b <= '9'
}

// isGoKeyword recognizes Go's small fixed keyword set without a map. A
// switch keeps the words in rodata and costs no writable data segment.
func isGoKeyword(s string) bool {
	switch s {
	case "break", "case", "chan", "const", "continue", "default", "defer",
		"else", "fallthrough", "for", "func", "go", "goto", "if", "import",
		"interface", "map", "package", "range", "return", "select", "struct",
		"switch", "type", "var":
		return true
	}
	return false
}

// drawGoRange paints one byte range with comment/string/keyword coloring.
// x is the pixel position of start, so callers can shift the post-caret
// half for a staged dead key without forking the classification logic.
func (e *editor) drawGoRange(x, y, start, end, base int, cls []byte) {
	if start >= end {
		return
	}
	tok := theme.Current
	adv := font.Advance(1)
	cx := x
	for pos := start; pos < end; {
		class := goClassAt(cls, base, pos)
		next := pos + 1
		color := tok.Ink
		if class == clsCode && goIdentStart(e.buf[pos]) {
			for next < end && goIdentPart(e.buf[next]) {
				next++
			}
			if isGoKeyword(string(e.buf[pos:next])) {
				color = tok.Accent
			}
		} else {
			switch class {
			case clsCmt:
				color = tok.Success
			case clsStr:
				color = tok.Warning
			}
			for next < end && goClassAt(cls, base, next) == class &&
				(class != clsCode || !goIdentStart(e.buf[next])) {
				next++
			}
		}
		e.drawText(cx, y, string(e.buf[pos:next]), color)
		cx += utf8.RuneCount(e.buf[pos:next]) * adv
		pos = next
	}
}
