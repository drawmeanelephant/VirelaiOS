package main

import (
	"testing"

	"virelai/tabapp"
	"virelai/vi"
)

// pointer_test.go pins #3999's document-input geometry on the host: the
// press/drag/up event triple moves the same caret + selection state the
// keyboard commands own, while hitText shares the painter's row/cell rules
// including scrollTop, folds, long lines, and UTF-8 rune cells.

func mouseEv(kind uint16, x, y int, flags uint16) vi.Event {
	return vi.Event{Kind: kind, Flags: flags, Arg0: uint32(x), Arg1: uint32(y)}
}

func ptrEditor(text string) *editor {
	e := usEditor(text)
	e.ta = &tabapp.TabApp{Win: 1, W: natW, H: natH}
	return e
}

func scrollBody() string {
	var b []byte
	for i := 0; i < 50; i++ {
		b = append(b, "ln\n"...)
	}
	return string(b)
}

func TestPointerMarkerShape(t *testing.T) {
	if markerPointer != "goedit: pointer " {
		t.Fatalf("markerPointer = %q", markerPointer)
	}
}

func TestHitTextUsesPaintedRowAndCellGeometry(t *testing.T) {
	e := ptrEditor(scrollBody())
	e.scrollTop = 2
	// Row zero on glass is visible line 3 once two lines are scrolled off.
	if got := e.hitText(textX(1)+2, textY(0)+2); got != lineOffset(e.buf, 3)+1 {
		t.Fatalf("row-zero hit = %d want %d", got, lineOffset(e.buf, 3)+1)
	}
	// The first half of a cell rounds left; its second half rounds right.
	if got := e.hitText(textX(1)+1, textY(0)+2); got != lineOffset(e.buf, 3)+1 {
		t.Fatalf("first-half hit = %d", got)
	}
	if got := e.hitText(textX(1)+6, textY(0)+2); got != lineOffset(e.buf, 3)+2 {
		t.Fatalf("second-half hit = %d", got)
	}
}

func TestHitTextClampsLongLinesAndCountsRunes(t *testing.T) {
	e := ptrEditor("short\naéz\n")
	if got, want := e.hitText(natW-2, textY(0)+2), 5; got != want {
		t.Fatalf("long-line hit = %d want end-of-line %d", got, want)
	}
	long := ptrEditor(string(make([]byte, 0)) + "abcdefghijklmnopqrstuvwxyz0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789\n")
	if got := long.hitText(natW-2, textY(0)+2); got >= len(long.buf) {
		t.Fatalf("right-edge hit on a long line ran off glass to %d", got)
	}
	// é is one rune and therefore one display cell even though it is two
	// bytes: cell 2 is after it, at byte offset len("aé").
	if got, want := e.hitText(textX(2)-1, textY(1)+2), 6+len("aé"); got != want {
		t.Fatalf("unicode hit = %d want %d", got, want)
	}
}

func TestHitTextSkipsFoldedRows(t *testing.T) {
	body := "func f() {\n\ta\n\tb\n}\nnext\n"
	e := ptrEditor(body)
	f, ok := e.foldTarget(0)
	if !ok {
		t.Fatal("fixture must have a fold target")
	}
	e.folds = []fold{f}
	// Row 1 is the close brace while the fold is on; rows 2/3 in the byte
	// file are hidden and can never be hit through glass geometry.
	if got, want := e.hitText(textX(0), textY(1)+2), lineOffset(e.buf, 4); got != want {
		t.Fatalf("folded row hit = %d want close-line offset %d", got, want)
	}
}

func TestPointerClickAndDragSelection(t *testing.T) {
	e := ptrEditor("abcdef\nsecond\n")
	down := mouseEv(vi.EvMouseDown, textX(1)+2, textY(0)+2, vi.BtnLeft)
	if !e.handle(down) || e.cur != 1 || e.selSet || !e.ptrDrag {
		t.Fatalf("down: cur=%d sel=%v drag=%v", e.cur, e.selSet, e.ptrDrag)
	}
	// End of cell 3 rounds into caret 4. Drag, then release there: bytes
	// [1,4) are selected with the caret at the moving end.
	move := mouseEv(vi.EvMouseMove, textX(4)-1, textY(0)+2, vi.BtnLeft)
	if !e.handle(move) || e.cur != 4 {
		t.Fatalf("move: cur=%d selSet=%v", e.cur, e.selSet)
	}
	up := mouseEv(vi.EvMouseUp, textX(4)-1, textY(0)+2, 0)
	if !e.handle(up) || e.ptrDrag {
		t.Fatalf("up: cur=%d drag=%v", e.cur, e.ptrDrag)
	}
	lo, hi, ok := e.selRange()
	if !ok || lo != 1 || hi != 4 || string(e.buf[lo:hi]) != "bcd" {
		t.Fatalf("selection = (%d,%d,%v), want bytes [1,4)", lo, hi, ok)
	}
}

func TestPointerClickIsScrollAware(t *testing.T) {
	e := ptrEditor(scrollBody())
	e.scrollTop = 2
	e.handle(mouseEv(vi.EvMouseDown, textX(0)+1, textY(0)+2, vi.BtnLeft))
	e.handle(mouseEv(vi.EvMouseUp, textX(0)+1, textY(0)+2, 0))
	if got, want := e.cur, lineOffset(e.buf, 3); got != want {
		t.Fatalf("scrolled click landed at %d want %d", got, want)
	}
}

func TestPointerInputIgnoresBarsAndNonLeftPresses(t *testing.T) {
	e := ptrEditor("abc\n")
	e.mode = modeFind
	cur := e.cur
	if e.handle(mouseEv(vi.EvMouseDown, textX(0)+1, textY(0)+2, vi.BtnLeft)) || e.cur != cur {
		t.Fatal("a document press in bar mode must stay with the bar")
	}
	e.mode = modeEdit
	if e.handle(mouseEv(vi.EvMouseDown, textX(0)+1, textY(0)+2, 0)) || e.cur != cur {
		t.Fatal("a press without the left button must not move the caret")
	}
}
