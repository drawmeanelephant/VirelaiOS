package main

import (
	"bytes"
	"testing"

	"virelai/appkit"
	"virelai/tabapp"
	"virelai/vi"
	"virelai/webrender/font"
)

func pointerTestApp(body string) *app {
	a := &app{buf: NewBuffer(), top: 1, ta: &tabapp.TabApp{W: natW, H: natH}}
	a.find = appkit.NewFind()
	a.find.Scan = a.findScan
	a.find.Show = a.findShow
	a.find.Miss = a.findMiss
	a.buf.Load([]byte(body))
	return a
}

func pointerTestLines(n int) string {
	var b bytes.Buffer
	for i := 0; i < n; i++ {
		if i != 0 {
			b.WriteByte('\n')
		}
		b.WriteString("line")
	}
	return b.String()
}

func mouseDownAt(x, y int) vi.Event {
	return vi.Event{Kind: vi.EvMouseDown, Flags: vi.BtnLeft, Arg0: uint32(x), Arg1: uint32(y)}
}

func wheelAt(x, y, delta int) vi.Event {
	mag := delta
	arg0 := uint32(0)
	if delta < 0 {
		mag = -delta
	} else {
		arg0 = 0x8000
	}
	return vi.Event{
		Kind:  vi.EvMouseScroll,
		Flags: vi.ScrollWheel,
		Arg0:  arg0 | uint32(mag),
		Arg1:  uint32(x) | uint32(y)<<16,
	}
}

func TestHitTextGeometry(t *testing.T) {
	a := pointerTestApp(pointerTestLines(20))
	a.top = 2
	x := textOrigin + 2*font.Advance(1)
	y := chromeH + 4 + lineH + 2
	if got := a.hitText(x, y); got != 12 {
		t.Fatalf("scrolled hit = %d want line 3 col 2 at byte 12", got)
	}

	a.top = 1
	y = chromeH + 4 + 2
	if got := a.hitText(textOrigin+3, y); got != 0 {
		t.Fatalf("left-of-midpoint hit = %d want byte 0", got)
	}
	if got := a.hitText(textOrigin+4, y); got != 1 {
		t.Fatalf("right-of-midpoint hit = %d want byte 1", got)
	}

	uni := pointerTestApp("aé\nzz")
	if got := uni.hitText(textOrigin+2*font.Advance(1), y); got != 3 {
		t.Fatalf("unicode end hit = %d want byte 3", got)
	}

	line := "0123456789"
	clamped := pointerTestApp(line)
	if got := clamped.hitText(natW-2, y); got != len(line) {
		t.Fatalf("right-edge hit = %d want line end %d", got, len(line))
	}

	short := pointerTestApp("one\ntwo")
	if got := short.hitText(textOrigin, natH-statusH-1); got != 4 {
		t.Fatalf("below-document hit = %d want line 2 start byte 4", got)
	}
}

func TestPointerClickCanvasBounds(t *testing.T) {
	a := pointerTestApp(pointerTestLines(10))
	x := textOrigin + font.Advance(1)
	y := chromeH + 4 + lineH + 2
	if !a.pointer(mouseDownAt(x, y)) {
		t.Fatal("a text-canvas click was ignored")
	}
	if a.buf.Line() != 2 || a.buf.Col() != 1 || a.buf.Cursor() != 6 {
		t.Fatalf("click caret = line %d col %d byte %d, want 2/1/6", a.buf.Line(), a.buf.Col(), a.buf.Cursor())
	}
	if a.dirty {
		t.Fatal("clicking dirtied the buffer")
	}
	if got := pointerMarker(2, 1); got != "note: pointer line=2 col=1" {
		t.Fatalf("pointer marker = %q", got)
	}

	cur := a.buf.Cursor()
	cases := []struct {
		name  string
		x, y  int
		flags uint16
		open  bool
	}{
		{"chrome", x, chromeH - 1, vi.BtnLeft, false},
		{"status", x, natH - statusH, vi.BtnLeft, false},
		{"find bar", x, natH - findH + 1, vi.BtnLeft, true},
		{"right edge", natW, y, vi.BtnLeft, false},
		{"no left button", x, y, 0, false},
	}
	for _, c := range cases {
		a.find.Open = c.open
		ev := vi.Event{Kind: vi.EvMouseDown, Flags: c.flags, Arg0: uint32(c.x), Arg1: uint32(c.y)}
		if a.pointer(ev) {
			t.Fatalf("%s click was accepted", c.name)
		}
		if a.buf.Cursor() != cur {
			t.Fatalf("%s click moved caret to %d", c.name, a.buf.Cursor())
		}
		if a.dirty {
			t.Fatalf("%s click dirtied the buffer", c.name)
		}
	}
	a.find.Open = false
}

func TestWheelScrollClampsAndHitTests(t *testing.T) {
	a := pointerTestApp(pointerTestLines(90))
	if rows := a.rowsIn(); rows != 34 {
		t.Fatalf("test geometry rowsIn = %d want 34", rows)
	}
	x, y := textOrigin+20, chromeH+40

	if !a.pointer(wheelAt(x, y, 40)) {
		t.Fatal("valid wheel-down was ignored")
	}
	if a.top != 41 {
		t.Fatalf("wheel +40 top = %d want 41", a.top)
	}
	if !a.pointer(wheelAt(x, y, 99)) {
		t.Fatal("large wheel-down was ignored")
	}
	if a.top != 57 {
		t.Fatalf("large wheel top = %d want document maximum 57", a.top)
	}
	if a.pointer(wheelAt(x, y, 1)) || a.top != 57 {
		t.Fatalf("wheel past maximum top = %d", a.top)
	}

	for _, ev := range []vi.Event{
		wheelAt(x, natH-statusH, -1),
		wheelAt(x, chromeH-1, -1),
		{Kind: vi.EvMouseScroll, Flags: vi.ScrollWheel, Arg0: 0x8000 | 0x4000 | 3, Arg1: uint32(x) | uint32(y)<<16},
		{Kind: vi.EvMouseScroll, Arg0: 0x8000 | 1, Arg1: uint32(x) | uint32(y)<<16},
	} {
		if a.pointer(ev) || a.top != 57 {
			t.Fatalf("non-canvas/non-vertical scroll changed top to %d: %+v", a.top, ev)
		}
	}

	if !a.pointer(wheelAt(x, y, -2)) {
		t.Fatal("valid wheel-up was ignored")
	}
	if a.top != 55 {
		t.Fatalf("wheel -2 top = %d want 55", a.top)
	}
	if a.buf.Cursor() != 0 || a.dirty {
		t.Fatalf("wheel moved caret to %d or dirtied=%v", a.buf.Cursor(), a.dirty)
	}
	if got := wheelMarker(55); got != "note: wheel top=55" {
		t.Fatalf("wheel marker = %q", got)
	}
}

func TestCaretInputRevealsAfterWheelScroll(t *testing.T) {
	a := pointerTestApp(pointerTestLines(90))
	x, y := textOrigin+20, chromeH+40
	if !a.input(wheelAt(x, y, 40)) || a.top != 41 {
		t.Fatalf("wheel input top = %d want 41", a.top)
	}
	if !a.input(keyDown(hidRight, 0)) {
		t.Fatal("caret key did not report a change")
	}
	if a.top != 1 {
		t.Fatalf("caret input left top = %d want 1", a.top)
	}
	if a.buf.Cursor() != 1 {
		t.Fatalf("caret key cursor = %d want 1", a.buf.Cursor())
	}
}

func openFindForTest(t *testing.T, a *app) {
	t.Helper()
	ev := vi.Event{Kind: vi.EvKeyDown, Flags: modCtrl, Arg1: keyF}
	if !a.input(ev) || !a.find.Open {
		t.Fatal("Ctrl-F did not open the find bar")
	}
}

func typeFindPattern(t *testing.T, a *app, pat string) {
	t.Helper()
	for _, ch := range pat {
		if !a.input(keyDown(0, uint32(ch))) {
			t.Fatalf("find pattern rune %q was not accepted", ch)
		}
	}
}

func TestChromeKeysDoNotRevealAfterWheelScroll(t *testing.T) {
	_, restore := fakeSaveGateway(t)
	defer restore()

	a := pointerTestApp(pointerTestLines(90))
	a.path = defaultPath
	x, y := textOrigin+20, chromeH+40
	if !a.input(wheelAt(x, y, 40)) || a.top != 41 {
		t.Fatalf("wheel input top = %d want 41", a.top)
	}

	openFindForTest(t, a)
	if a.top != 41 {
		t.Fatalf("Ctrl-F revealed the caret: top = %d want 41", a.top)
	}
	typeFindPattern(t, a, "line")
	if a.top != 41 {
		t.Fatalf("editing the find pattern revealed the caret: top = %d want 41", a.top)
	}
	if !a.input(keyDown(0x29, 0x1b)) || a.find.Open {
		t.Fatal("Escape did not close the find bar")
	}
	if a.top != 41 {
		t.Fatalf("closing find revealed the caret: top = %d want 41", a.top)
	}

	save := vi.Event{Kind: vi.EvKeyDown, Flags: modCtrl, Arg1: keyS}
	if !a.input(save) {
		t.Fatal("Ctrl-S did not report a frame change")
	}
	if a.top != 41 {
		t.Fatalf("Ctrl-S revealed the caret: top = %d want 41", a.top)
	}
}

func TestFindStepRevealsAfterWheelScroll(t *testing.T) {
	a := pointerTestApp(pointerTestLines(90))
	x, y := textOrigin+20, chromeH+40
	if !a.input(wheelAt(x, y, 40)) || a.top != 41 {
		t.Fatalf("wheel input top = %d want 41", a.top)
	}
	openFindForTest(t, a)
	typeFindPattern(t, a, "line")
	if !a.input(keyDown(0x28, '\r')) {
		t.Fatal("find Enter did not report a frame change")
	}
	if a.buf.Cursor() != 0 {
		t.Fatalf("first hit cursor = %d want 0", a.buf.Cursor())
	}
	if a.top != 1 {
		t.Fatalf("successful find step left top = %d want 1", a.top)
	}
}

func TestFindMissDoesNotRevealAfterWheelScroll(t *testing.T) {
	a := pointerTestApp(pointerTestLines(90))
	x, y := textOrigin+20, chromeH+40
	if !a.input(wheelAt(x, y, 40)) || a.top != 41 {
		t.Fatalf("wheel input top = %d want 41", a.top)
	}
	openFindForTest(t, a)
	typeFindPattern(t, a, "zz")
	if !a.input(keyDown(0x28, '\r')) {
		t.Fatal("find miss did not report a frame change")
	}
	if a.top != 41 {
		t.Fatalf("find miss revealed the caret: top = %d want 41", a.top)
	}
}

func TestFindCloseClampsWithoutCaretReveal(t *testing.T) {
	a := pointerTestApp(pointerTestLines(90))
	x, y := textOrigin+20, chromeH+40
	openFindForTest(t, a)
	openMax := a.maxTop()
	if !a.input(wheelAt(x, y, 99)) || a.top != openMax {
		t.Fatalf("open-find wheel top = %d want maximum %d", a.top, openMax)
	}
	if !a.input(keyDown(0x29, 0x1b)) || a.find.Open {
		t.Fatal("Escape did not close the find bar")
	}
	closedMax := a.maxTop()
	if openMax <= closedMax {
		t.Fatalf("test geometry does not exercise clamping: open max %d closed max %d", openMax, closedMax)
	}
	if a.top != closedMax {
		t.Fatalf("closing find left top = %d want clamped maximum %d", a.top, closedMax)
	}
}

func resizeForTest(t *testing.T, a *app, w, h int) {
	t.Helper()
	rowsBefore := a.rowsIn()
	action := a.ta.Dispatch(vi.Event{Kind: vi.EvWinResize, Arg0: uint32(w), Arg1: uint32(h)})
	if action != tabapp.ActionResized {
		t.Fatalf("resize dispatch action = %v, want ActionResized", action)
	}
	a.relayout(rowsBefore)
}

func TestFindOccludedCaretResizeStillFollows(t *testing.T) {
	a := pointerTestApp(pointerTestLines(100))
	a.ta.W = 1280
	a.ta.H = 720
	for i := 0; i < 67; i++ {
		if !a.input(keyDown(hidDown, 0)) {
			t.Fatalf("Down %d did not move the caret", i+1)
		}
	}
	if a.buf.Line() != 68 || a.top != 1 {
		t.Fatalf("caret/top = %d/%d, want 68/1", a.buf.Line(), a.top)
	}
	openFindForTest(t, a)
	if rowsBefore := a.rowsIn(); rowsBefore != 67 {
		t.Fatalf("open-find rowsIn = %d want 67", rowsBefore)
	}
	if a.buf.Line() < a.top+a.rowsIn() {
		t.Fatal("test geometry does not occlude the caret behind the find bar")
	}

	resizeForTest(t, a, 1280, 360)
	if !a.input(keyDown(0x29, 0x1b)) || a.find.Open {
		t.Fatal("Escape did not close the find bar")
	}
	if rows := a.rowsIn(); rows != 32 {
		t.Fatalf("closed rowsIn = %d want 32", rows)
	}
	if a.top != 38 {
		t.Fatalf("resize after incidental find occlusion left top = %d want caret-following 38", a.top)
	}
	if line := a.buf.Line(); line < a.top || line >= a.top+a.rowsIn() {
		t.Fatalf("caret line %d remains outside top=%d rows=%d", line, a.top, a.rowsIn())
	}
}

func TestWidthResizePreservesOffCaretWheelViewport(t *testing.T) {
	a := pointerTestApp(pointerTestLines(90))
	x, y := textOrigin+20, chromeH+40
	if a.buf.Line() != 1 {
		t.Fatalf("initial caret line = %d want 1", a.buf.Line())
	}
	if !a.input(wheelAt(x, y, 40)) || a.top != 41 {
		t.Fatalf("wheel input top = %d want 41", a.top)
	}

	resizeForTest(t, a, natW+128, natH)
	if a.top != 41 {
		t.Fatalf("width-only resize revealed the off-screen caret: top = %d want 41", a.top)
	}
}

func TestShrinkResizeFollowsCaretVisibleBeforeResize(t *testing.T) {
	a := pointerTestApp(pointerTestLines(90))
	x, y := textOrigin+20, chromeH+40
	for i := 0; i < 69; i++ {
		if !a.input(keyDown(hidDown, 0)) {
			t.Fatalf("Down %d did not move the caret", i+1)
		}
	}
	if !a.input(wheelAt(x, y, 99)) || a.top != 57 {
		t.Fatalf("wheel-to-bottom top = %d want 57", a.top)
	}
	if a.buf.Line() != 70 {
		t.Fatalf("caret line = %d want 70", a.buf.Line())
	}

	resizeForTest(t, a, natW, 136)
	if rows := a.rowsIn(); rows != 10 {
		t.Fatalf("shrunk rowsIn = %d want 10", rows)
	}
	if a.top != 61 {
		t.Fatalf("shrink resize left top = %d want caret-following 61", a.top)
	}
}

func TestResizeClampsWheelScrolledViewport(t *testing.T) {
	a := pointerTestApp(pointerTestLines(90))
	x, y := textOrigin+20, chromeH+40
	for i := 0; i < 69; i++ {
		if !a.input(keyDown(hidDown, 0)) {
			t.Fatalf("Down %d did not move the caret", i+1)
		}
	}
	if a.buf.Line() != 70 {
		t.Fatalf("caret line = %d want 70", a.buf.Line())
	}
	if !a.input(wheelAt(x, y, 99)) || a.top != 57 {
		t.Fatalf("wheel-to-bottom top = %d want 57", a.top)
	}

	resizeForTest(t, a, natW, 444)
	if rows := a.rowsIn(); rows != 40 {
		t.Fatalf("grown rowsIn = %d want 40", rows)
	}
	if a.top != 51 {
		t.Fatalf("resize left top = %d want clamped maximum 51", a.top)
	}
	if a.input(wheelAt(x, y, 1)) {
		t.Fatal("wheel-down at the clamped bottom was accepted")
	}
	if a.top != 51 {
		t.Fatalf("wheel-down at bottom changed top = %d want 51", a.top)
	}
}
