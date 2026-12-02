package main

// pointer.go — click-to-caret and drag selection in the document body.
// The mapping is the same fixed-cell geometry draw() uses: textX/textY are
// the only x/y arithmetic, so a hit and the painted cell cannot drift apart.

import (
	"unicode/utf8"

	"virelai/vi"
	"virelai/webrender/font"
)

func textX(col int) int { return textOrigin + col*font.Advance(1) }
func textY(row int) int { return chromeH + 4 + row*lineH }

// byteAtRuneCol is the byte offset col rune cells into [start,end), clamped
// to end. The editor's glyphs are fixed-advance cells, so rune count IS the
// x coordinate; byte width never enters it.
func byteAtRuneCol(buf []byte, start, end, col int) int {
	if col <= 0 {
		return start
	}
	pos := start
	for c := 0; c < col && pos < end; c++ {
		_, size := utf8.DecodeRune(buf[pos:end])
		pos += size
	}
	return pos
}

// visibleLineBounds maps a row in visible-line coordinates (the coordinate
// scrollTop counts) to its buffer line, skipping folded-away rows exactly
// like draw(). A target past the end clamps to the last visible line.
func (e *editor) visibleLineBounds(target int) (start, end int) {
	if target < 0 {
		target = 0
	}
	vis := 0
	start = 0
	lastStart, lastEnd := 0, 0
	for i := 0; i <= len(e.buf); i++ {
		if i != len(e.buf) && e.buf[i] != '\n' {
			continue
		}
		if !e.lineHidden(start) {
			lastStart, lastEnd = start, i
			if vis == target {
				return start, i
			}
			vis++
		}
		start = i + 1
	}
	return lastStart, lastEnd
}

// visibleByteRange is the byte interval covering the rows draw() can paint
// now. The syntax classifier stores classes only inside this interval while
// still scanning the prefix it needs for multiline strings/comments.
func (e *editor) visibleByteRange() (lo, hi int) {
	top := e.scrollTop
	if maxTop := e.maxScrollTop(); top > maxTop {
		top = maxTop
	}
	if top < 0 {
		top = 0
	}
	visIdx, line, start := 0, 0, 0
	seen := false
	for i := 0; i <= len(e.buf); i++ {
		if i != len(e.buf) && e.buf[i] != '\n' {
			continue
		}
		if e.lineHidden(start) {
			start = i + 1
			continue
		}
		if visIdx < top {
			visIdx++
			start = i + 1
			continue
		}
		if line >= maxLines {
			break
		}
		if !seen {
			lo, seen = start, true
		}
		hi = i
		visIdx++
		line++
		start = i + 1
	}
	if !seen {
		return 0, 0
	}
	return lo, hi
}

// hitText maps a window-local point to a byte caret. Rows are scroll-aware
// (scrollTop is in visible lines), folded rows do not occupy cells, x rounds
// to the nearest caret boundary, and both long lines and clicks below the
// buffer clamp instead of wrapping.
func (e *editor) hitText(x, y int) int {
	row := (y - (chromeH + 4)) / lineH
	if row < 0 {
		row = 0
	}
	if maxRow := e.viewLines() - 1; row > maxRow {
		row = maxRow
	}
	top := e.scrollTop
	if maxTop := e.maxScrollTop(); top > maxTop {
		top = maxTop
	}
	if top < 0 {
		top = 0
	}
	visTarget := top + row
	if n := e.visibleLines(); visTarget >= n {
		visTarget = n - 1
	}
	if visTarget < 0 {
		visTarget = 0
	}
	start, end := e.visibleLineBounds(visTarget)
	col := 0
	if x > textOrigin {
		col = (x - textOrigin + font.Advance(1)/2) / font.Advance(1)
	}
	if maxCol := utf8.RuneCount(e.buf[start:end]); col > maxCol {
		col = maxCol
	}
	return byteAtRuneCol(e.buf, start, end, col)
}

// pointInDocument is the initial-press test. drags use hitText's clamping
// instead, so motion inside the window but outside the text band does not
// strand the selection gesture.
func (e *editor) pointInDocument(x, y int) bool {
	w, h := natW, natH
	if e.ta != nil {
		if int(e.ta.W) > 0 {
			w = int(e.ta.W)
		}
		if int(e.ta.H) > 0 {
			h = int(e.ta.H)
		}
	}
	right := w
	if e.minimap {
		right -= miniW
	}
	return x >= 0 && x < right && y >= chromeH+4 && y < h
}

func (e *editor) mouseDown(ev vi.Event) bool {
	if e.mode != modeEdit || ev.Flags&vi.BtnLeft == 0 {
		return false
	}
	x, y := int(ev.Arg0), int(ev.Arg1)
	if !e.pointInDocument(x, y) {
		return false
	}
	off := e.hitText(x, y)
	e.moveCaret(off, false, "pointer")
	e.ptrDrag = true
	vi.ConsoleLine(markerPointer + "down off=" + vi.Itoa64(int64(off)))
	return true
}

func (e *editor) mouseMove(ev vi.Event) bool {
	if !e.ptrDrag {
		return false
	}
	off := e.hitText(int(ev.Arg0), int(ev.Arg1))
	if off == e.cur {
		return false
	}
	e.moveCaret(off, true, "pointer")
	return true
}

func (e *editor) mouseUp(ev vi.Event) bool {
	if !e.ptrDrag {
		return false
	}
	e.ptrDrag = false
	off := e.hitText(int(ev.Arg0), int(ev.Arg1))
	e.moveCaret(off, true, "pointer")
	if e.sel == e.cur {
		e.selSet = false // a click, or a drag that returned to its anchor
	}
	n := 0
	if lo, hi, ok := e.selRange(); ok {
		n = hi - lo
	}
	vi.ConsoleLine(markerPointer + "up off=" + vi.Itoa64(int64(off)) +
		" sel=" + vi.Itoa64(int64(n)))
	return true
}
