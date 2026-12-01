package main

import (
	"os"
	"testing"

	"virelai/pdf"
	"virelai/tabapp"
	"virelai/vi"
)

func TestTextSpansAndCaretGeometry(t *testing.T) {
	pages := extractPages(twoPageTextDoc())
	if len(pages) != 2 || pages[1].state != extractHasText {
		t.Fatalf("extract state/pages = %+v", pages)
	}
	spans := textSpans(pages[1].glyphs)
	if len(spans) == 0 {
		t.Fatal("no spans")
	}
	sp := spans[0]
	if sp.start != 0 || sp.end != len(pages[1].text) {
		t.Fatalf("span range = %d..%d text len %d", sp.start, sp.end, len(pages[1].text))
	}
	// THE ZOOKEEPER SANG starts at Tm x=4pt -> 5px; the merged line extends
	// rightwards by its 18 glyphs at 8px each. The exact extraction band is
	// already pinned in extract_test; these looser bounds pin the span as a
	// page-coordinate object rather than a text-only string.
	if sp.rect.X0 < 4 || sp.rect.X0 > 8 || sp.rect.X1 < 140 || sp.rect.X1 > 152 {
		t.Fatalf("span x band = %+v", sp.rect)
	}
	if sp.rect.Y0 < 0 || sp.rect.Y0 > 12 || sp.rect.Y1 < sp.rect.Y0+8 {
		t.Fatalf("span y band = %+v", sp.rect)
	}

	// Clicking just before Z (byte 4) lands the caret at 4; dragging just
	// after R (byte 12) lands it at 13, selecting exactly ZOOKEEPER.
	zx := 37
	zy := (sp.rect.Y0 + sp.rect.Y1) / 2
	start, ok := caretOffsetAt(pages[1], zx, zy)
	if !ok || start != 4 {
		t.Fatalf("caret before Z = %d,%v want 4", start, ok)
	}
	endX := int(pages[1].glyphs[12].x1) + 1
	end, ok := caretOffsetAt(pages[1], endX, zy)
	if !ok || end != 13 {
		t.Fatalf("caret after R = %d,%v want 13", end, ok)
	}
	s, e, ok := orderedRange(end, start)
	if !ok || s != 4 || e != 13 {
		t.Fatalf("ordered drag range = %d,%d,%v", s, e, ok)
	}
	if got := string(pages[1].text[s:e]); got != "ZOOKEEPER" {
		t.Fatalf("selected text = %q", got)
	}
}

func TestSelectionAcrossLinesKeepsNewline(t *testing.T) {
	font := testFont(5)
	objs := []string{
		"<< /Type /Catalog /Pages 2 0 R >>",
		"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
		"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 96 72] " +
			"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
		testStream("BT /F1 6 Tf 1 0 0 1 4 60 Tm (ALPHA) Tj 0 -12 Td (BETA) Tj ET"),
	}
	objs = append(objs, font...)
	pages := extractPages(testPDF(objs...))
	if len(pages) != 1 || pages[0].state != extractHasText {
		t.Fatalf("two-line extract = %+v", pages)
	}
	if got := string(pages[0].text); got != "ALPHA\nBETA" {
		t.Fatalf("two-line text = %q", got)
	}
	gs := pages[0].glyphs
	first, last := gs[0], gs[len(gs)-1]
	y0 := (int(first.y0) + int(first.y1)) / 2
	y1 := (int(last.y0) + int(last.y1)) / 2
	a, ok := caretOffsetAt(pages[0], int(first.x0)-1, y0)
	if !ok || a != 0 {
		t.Fatalf("line-start caret = %d,%v", a, ok)
	}
	b, ok := caretOffsetAt(pages[0], int(last.x1)+1, y1)
	if !ok || b != len(pages[0].text) {
		t.Fatalf("line-end caret = %d,%v want %d", b, ok, len(pages[0].text))
	}
	s, e, ok := orderedRange(a, b)
	if !ok || string(pages[0].text[s:e]) != "ALPHA\nBETA" {
		t.Fatalf("multiline selection = %q range %d,%d", pages[0].text[s:e], s, e)
	}
}

func TestGateDragGeometrySelectsZookeeper(t *testing.T) {
	pages := extractPages(twoPageTextDoc())
	if len(pages) != 2 || pages[1].state != extractHasText {
		t.Fatalf("extract state/pages = %+v", pages)
	}

	drag := func(a *app, pts ...[2]uint32) string {
		t.Helper()
		if len(pts) < 2 {
			t.Fatal("test drag needs a down and an up point")
		}
		a.mouseDown(vi.Event{Kind: vi.EvMouseDown, Flags: vi.BtnLeft, Arg0: pts[0][0], Arg1: pts[0][1]})
		for _, pt := range pts[1 : len(pts)-1] {
			a.mouseMove(vi.Event{Kind: vi.EvMouseMove, Flags: vi.BtnLeft, Arg0: pt[0], Arg1: pt[1]})
		}
		last := pts[len(pts)-1]
		// The release itself carries the final point: no terminal move packet
		// is required (the VM gate lost exactly that packet once).
		a.mouseUp(vi.Event{Kind: vi.EvMouseUp, Flags: vi.BtnLeft, Arg0: last[0], Arg1: last[1]})
		sel, ok := a.selectionText()
		if !ok {
			t.Fatalf("no selection (anchor/caret %d/%d)", a.selAnchor, a.selCaret)
		}
		return string(sel)
	}

	// Run 01's bare window is scanout (40,24); the injected scanout drag
	// x 378..490 y 60 is therefore window-local x 338..450 y 36 at 150%.
	bare := &app{ta: &tabapp.TabApp{W: windowW, H: windowH}, st: loadOkay,
		pg: pager{page: 1, pages: 2}, pw: 128, ph: 96, zoomIdx: 3, texts: pages,
		page_: pdf.Page{Pix: make([]uint32, 128*96), Width: 128, Height: 96, Stride: 128}}
	if got := drag(bare, [2]uint32{338, 36}, [2]uint32{370, 36}, [2]uint32{412, 36}, [2]uint32{450, 36}); got != "ZOOKEEPER" {
		t.Fatalf("bare gate drag selected %q", got)
	}

	// Run 06's full-viewport seat surface uses scanout coordinates as the
	// client canvas at 100%; x 612..688 y 29 crosses the same word.
	seat := &app{ta: &tabapp.TabApp{W: 1280, H: 720}, st: loadOkay,
		pg: pager{page: 1, pages: 2}, pw: 128, ph: 96, zoomIdx: zoomDefaultIdx, texts: pages,
		page_: pdf.Page{Pix: make([]uint32, 128*96), Width: 128, Height: 96, Stride: 128}}
	if got := drag(seat, [2]uint32{612, 29}, [2]uint32{650, 29}, [2]uint32{688, 29}); got != "ZOOKEEPER" {
		t.Fatalf("seat gate drag selected %q", got)
	}
}

func TestCopyEmptyStatesNamed(t *testing.T) {
	for _, tc := range []struct {
		state extractState
		want  string
	}{
		{extractEmpty, markerCopy + "empty"},
		{extractImageOnly, markerCopy + "image-only"},
		{extractFailed, markerCopy + "extraction-failure"},
	} {
		a := &app{st: loadOkay, texts: []pageText{{state: tc.state}}}
		if !a.copySelection() {
			t.Fatalf("copy state %d not handled", tc.state)
		}
		if len(a.pendingLog) != 1 || a.pendingLog[0] != tc.want {
			t.Fatalf("state %d log = %v want %q", tc.state, a.pendingLog, tc.want)
		}
	}
	// A short extraction table is itself the failure state.
	a := &app{st: loadOkay}
	a.copySelection()
	if len(a.pendingLog) != 1 || a.pendingLog[0] != markerCopy+"extraction-failure" {
		t.Fatalf("missing extraction log = %v", a.pendingLog)
	}
}

func TestCanvasToPageInverse(t *testing.T) {
	vp := viewport{X: 0, Y: 16, W: 760, H: 400}
	// A 128x96 page at 150% displays 192x144, centered at canvas x=284.
	px, py, ok := canvasToPage(vp, 128, 96, 150, 0, 0, 339, 28)
	if !ok {
		t.Fatal("canvas point outside page")
	}
	if px != 36 || py != 8 {
		t.Fatalf("canvasToPage = %d,%d want 36,8", px, py)
	}
	if _, _, ok = canvasToPage(vp, 128, 96, 150, 0, 0, 283, 28); ok {
		t.Fatal("left margin accepted as page")
	}
	if _, _, ok = canvasToPage(vp, 128, 96, 150, 0, 0, 339, 15); ok {
		t.Fatal("chrome row accepted as page")
	}
}

func TestInvertDisplayRGB(t *testing.T) {
	src := []uint32{0xffffffff, 0xff000000, 0xff336699}
	disp := append([]uint32(nil), src...)
	invertDisplayRGB(disp)
	if disp[0] != 0xff000000 || disp[1] != 0xffffffff || disp[2] != 0xffcc9966 {
		t.Fatalf("invert = %08x %08x %08x", disp[0], disp[1], disp[2])
	}
	if src[0] != 0xffffffff || src[1] != 0xff000000 || src[2] != 0xff336699 {
		t.Fatal("inversion mutated the source pixels")
	}
}

func TestNightModeUsesOnlyTheDisplayCopy(t *testing.T) {
	src := []uint32{0xffffffff, 0xff204060}
	a := &app{st: loadOkay, pw: 2, ph: 1,
		page_: pdf.Page{Pix: append([]uint32(nil), src...), Width: 2, Height: 1, Stride: 2}}
	if !a.toggleNight() || !a.night {
		t.Fatal("night toggle did not engage")
	}
	if a.disp[0] != 0xff000000 || a.disp[1] != 0xffdfbf9f {
		t.Fatalf("night display = %08x %08x", a.disp[0], a.disp[1])
	}
	if a.page_.Pix[0] != src[0] || a.page_.Pix[1] != src[1] {
		t.Fatal("night mode mutated the arena page copy")
	}
	if !a.toggleNight() || a.night {
		t.Fatal("night toggle did not disengage")
	}
	if a.disp[0] != src[0] || a.disp[1] != src[1] {
		t.Fatalf("day display after toggling back = %08x %08x", a.disp[0], a.disp[1])
	}
}

func TestExtractStates(t *testing.T) {
	// Text operators without a usable font are an extraction failure, not an
	// image-only page.
	doc := testPDF(
		"<< /Type /Catalog /Pages 2 0 R >>",
		"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
		"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 48 48] /Contents 4 0 R >>",
		testStream("BT /F1 6 Tf 1 0 0 1 4 40 Tm (AAAA) Tj ET"),
	)
	pages := extractPages(doc)
	if len(pages) != 1 || pages[0].state != extractFailed {
		t.Fatalf("fontless text state = %+v", pages)
	}

	// The committed DCT fixture carries one image and no text operators.
	dct, err := os.ReadFile("testdata/dct.pdf")
	if err != nil {
		t.Fatal(err)
	}
	pages = extractPages(dct)
	if len(pages) != 1 || pages[0].state != extractImageOnly {
		t.Fatalf("DCT state = %+v", pages)
	}
}
