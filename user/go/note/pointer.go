package main

import (
	"unicode/utf8"

	"virelai/vi"
	"virelai/webrender/font"
)

func textX(col int) int { return textOrigin + col*font.Advance(1) }

func textY(row int) int { return chromeH + 4 + row*lineH }

func (a *app) frameSize() (int, int) {
	w, h := natW, natH
	if a.ta != nil {
		w, h = int(a.ta.W), int(a.ta.H)
		if w <= 0 || h <= 0 {
			w, h = natW, natH
		}
	}
	return w, h
}

func (a *app) pointInText(x, y int) bool {
	w, h := a.frameSize()
	return x >= 0 && x < w && y >= chromeH && y < h-statusH-a.bottomChrome()
}

func (a *app) hitText(x, y int) int {
	row := (y - textY(0)) / lineH
	if row < 0 {
		row = 0
	}
	if maxRow := a.rowsIn() - 1; row > maxRow {
		row = maxRow
	}
	lines := a.buf.LineCount()
	top := clamp(a.top, 1, lines)
	line := clamp(top+row, 1, lines)
	start, end := a.buf.lineBounds(line)
	col := 0
	if x > textOrigin {
		col = (x - textOrigin + font.Advance(1)/2) / font.Advance(1)
	}
	if maxCol := utf8.RuneCount(a.buf.Bytes()[start:end]); col > maxCol {
		col = maxCol
	}
	return start + runeOffset(a.buf.Bytes()[start:end], col)
}

func (a *app) maxTop() int {
	m := a.buf.LineCount() - a.rowsIn() + 1
	if m < 1 {
		return 1
	}
	return m
}

func (a *app) caretVisible(rows int) bool {
	line := a.buf.Line()
	return line >= a.top && line < a.top+rows
}

func (a *app) revealCaret() {
	a.top = a.buf.Follow(a.top, a.rowsIn())
	a.independentScroll = false
}

func (a *app) relayout(rowsBeforeResize int) {
	if !a.independentScroll || a.caretVisible(rowsBeforeResize) {
		a.revealCaret()
	}
	a.top = clamp(a.top, 1, a.maxTop())
	if a.caretVisible(a.rowsIn()) {
		a.independentScroll = false
	}
}

func (a *app) scrollBy(delta int) bool {
	next := clamp(a.top+delta, 1, a.maxTop())
	if next == a.top {
		return false
	}
	a.top = next
	return true
}

func pointerMarker(line, col int) string {
	return markerPointer + vi.Itoa64(int64(line)) + " col=" + vi.Itoa64(int64(col))
}

func wheelMarker(top int) string {
	return markerWheel + vi.Itoa64(int64(top))
}

func (a *app) pointer(ev vi.Event) bool {
	switch ev.Kind {
	case vi.EvMouseDown:
		if ev.Flags&vi.BtnLeft == 0 {
			return false
		}
		x, y := int(ev.Arg0), int(ev.Arg1)
		if !a.pointInText(x, y) {
			return false
		}
		a.buf.SetCursor(a.hitText(x, y))
		a.revealCaret()
		vi.ConsoleLine(pointerMarker(a.buf.Line(), a.buf.Col()))
		return true
	case vi.EvMouseScroll:
		s := vi.DecodeScroll(ev)
		if !s.Wheel || s.Axis != vi.ScrollVertical || s.Delta == 0 || !a.pointInText(s.X, s.Y) {
			return false
		}
		if !a.scrollBy(s.Delta) {
			return false
		}
		a.independentScroll = !a.caretVisible(a.rowsIn())
		vi.ConsoleLine(wheelMarker(a.top))
		return true
	}
	return false
}

func (a *app) input(ev vi.Event) bool {
	if r := a.keyEffect(ev); r.repaint {
		if r.reveal {
			a.revealCaret()
		}
		a.top = clamp(a.top, 1, a.maxTop())
		if a.caretVisible(a.rowsIn()) {
			a.independentScroll = false
		}
		return true
	}
	return a.pointer(ev)
}
