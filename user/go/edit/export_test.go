package main

// export_test.go pins the M153b (#2922) .pdf save-as export: the wrap and
// page-break rules as pure functions, the written document parsed and
// rendered back through user/go/pdf (page count and a first-page bitmap
// golden), the over-64 refusal, and the session untouched by the export.

import (
	"bytes"
	"os"
	"strings"
	"testing"

	"virelai/pdf"
	"virelai/printq"
	"virelai/vi"
	"virelai/webrender/font"
)

// captureWrite substitutes the publish seam and records what was written.
func captureWrite(t *testing.T) (path *string, body *[]byte, calls *int) {
	var p string
	var b []byte
	n := 0
	old := bufWrite
	bufWrite = func(dst string, data []byte) int64 {
		p, b, n = dst, data, n+1
		return 0
	}
	t.Cleanup(func() { bufWrite = old })
	return &p, &b, &n
}

// memorySource adapts a byte slice to the reader's Source contract (the
// same shim pdfwrite's own tests keep).
type memorySource struct{ data []byte }

func (s *memorySource) Length() int64 { return int64(len(s.data)) }
func (s *memorySource) ReadAt(dst []byte, off int64, l *pdf.Ledger) (int, pdf.Code) {
	if off < 0 || off > int64(len(s.data)) {
		return 0, pdf.ReadFailed
	}
	n := min(len(dst), len(s.data)-int(off))
	if c := l.Read(uint64(n)); c != pdf.OK {
		return 0, c
	}
	copy(dst[:n], s.data[off:int(off)+n])
	return n, pdf.OK
}

func exportRender(t *testing.T, src []byte, page int) (pdf.Page, pdf.Stats) {
	t.Helper()
	l := &pdf.Ledger{Max: pdf.MaxWork}
	p, st, f := pdf.Render(&memorySource{data: src}, page, make([]byte, pdf.ArenaBytes), l)
	if f.Code != pdf.OK {
		t.Fatalf("render page %d: %+v (%s)", page, f, f.Error())
	}
	if p.Width != pdfwrite_PageW || p.Height != pdfwrite_PageH {
		t.Fatalf("page %d geometry %dx%d", page, p.Width, p.Height)
	}
	return p, st
}

// The reader's page geometry, named locally so the test does not import
// the writer's unexported internals.
const (
	pdfwrite_PageW = 816
	pdfwrite_PageH = 1056
)

// exportPixels rasterizes the page's shown cells the way the writer
// emits them: an 8px font8x8 cell per byte at (Left, Top + row*lead),
// black on white — the bitmap golden the first-page render must match.
func exportPixels(lines []string) []uint32 {
	pix := make([]uint32, pdfwrite_PageW*pdfwrite_PageH)
	for i := range pix {
		pix[i] = 0xffffffff
	}
	for row, line := range lines {
		for col := 0; col < len(line); col++ {
			g := font.Font8x8[line[col]-0x20]
			for r := 0; r < 8; r++ {
				for c := 0; c < 8; c++ {
					if g[r]>>c&1 == 0 {
						continue
					}
					y := exportTop + row*exportLead + r
					x := exportLeft + col*8 + c
					pix[y*pdfwrite_PageW+x] = 0xff000000
				}
			}
		}
	}
	return pix
}

func TestExportWrapRules(t *testing.T) {
	// Hard wrap at the column bound: 92 bytes become 90 + 2.
	rows := exportWrap([]byte(strings.Repeat("a", 92)), nil)
	if len(rows) != 2 || len(rows[0]) != exportCols || rows[1] != "aa" {
		t.Fatalf("wrap: %q", rows)
	}
	// An empty line still emits one row; a line of exactly the bound does
	// not grow a trailing blank row.
	if rows = exportWrap(nil, nil); len(rows) != 1 || rows[0] != "" {
		t.Fatalf("empty wrap: %q", rows)
	}
	if rows = exportWrap([]byte(strings.Repeat("b", exportCols)), nil); len(rows) != 1 {
		t.Fatalf("full-row wrap: %d rows", len(rows))
	}
	// Tabs advance to the next multiple-of-8 column: "x\ty" lands y at
	// column 8.
	rows = exportWrap([]byte("x\ty"), nil)
	if len(rows) != 1 || len(rows[0]) != 9 || rows[0][0] != 'x' || rows[0][8] != 'y' {
		t.Fatalf("tab wrap: %q", rows)
	}
	// A tab at a column boundary wraps mid-expansion like any cells: the
	// last column takes one space, the next row gets the rest.
	rows = exportWrap([]byte(strings.Repeat("c", exportCols-1)+"\t"), nil)
	if len(rows) != 2 || len(rows[0]) != exportCols || len(rows[1]) != exportTabW-2 {
		t.Fatalf("edge tab wrap: %d rows widths %d %d", len(rows), len(rows[0]), len(rows[1]))
	}
	// A multi-byte rune is one fixed cell, not one per UTF-8 byte; a
	// control and a malformed byte are one cell each and reach the
	// writer verbatim, which substitutes and counts them.
	rows = exportWrap([]byte("aéb\t\x01\xff"), nil)
	if len(rows) != 1 || rows[0] != "aéb     \x01\xff" {
		t.Fatalf("substitution wrap: %q", rows)
	}
	rows = exportWrap([]byte(strings.Repeat("é", exportCols)+"\xff"), nil)
	if len(rows) != 2 || rows[1] != "\xff" {
		t.Fatalf("malformed byte wrap: %q", rows)
	}
}

func TestExportPageCount(t *testing.T) {
	// 80 rows fill page one; the 81st breaks onto page two.
	buf := []byte(strings.Repeat("\n", 80))
	if pages := (len(exportWrapAll(buf)) + exportPageRows - 1) / exportPageRows; pages != 2 {
		t.Fatalf("81 rows -> %d pages", pages)
	}
}

func TestExportPDFParsesAndRenders(t *testing.T) {
	// An 81-line buffer: "HELLO" on row 0, 79 blank lines, and "TAIL" on
	// row 80 — the first row of page two.
	var b strings.Builder
	b.WriteString("HELLO")
	for i := 0; i < 80; i++ {
		b.WriteByte('\n')
	}
	b.WriteString("TAIL")
	p, w, n := captureWrite(t)
	e := usEditor(b.String())
	if !e.exportPDF("/host/EDIT/EXPORT.PDF") {
		t.Fatalf("export refused: %q", e.banner.Text)
	}
	if *n != 1 || *p != "/host/EDIT/EXPORT.PDF" {
		t.Fatalf("publish calls=%d path=%q", *n, *p)
	}
	out := *w
	if !strings.HasPrefix(string(out), "%PDF-1.") {
		t.Fatal("not a PDF")
	}
	// The page count is the reader's own page-tree walk, not the marker.
	p0, st := exportRender(t, out, 0)
	if st.Pages != 2 {
		t.Fatalf("pages %d want 2", st.Pages)
	}
	// First-page bitmap golden: HELLO on row 0, the centered "1 / 2"
	// footer on row 81, nothing else.
	lines := make([]string, exportFooterRow+1)
	lines[0] = "HELLO"
	for i := 1; i < exportFooterRow; i++ {
		lines[i] = ""
	}
	lines[exportFooterRow] = exportFooter(1, 2)
	want := exportPixels(lines)
	for i := range want {
		if p0.Pix[i] != want[i] {
			t.Fatalf("pixel (%d,%d): got %08x want %08x", i%pdfwrite_PageW, i/pdfwrite_PageW, p0.Pix[i], want[i])
		}
	}
	// Page two carries TAIL at row 0 and "2 / 2".
	p1, _ := exportRender(t, out, 1)
	for i := range lines {
		lines[i] = ""
	}
	lines[0] = "TAIL"
	lines[exportFooterRow] = exportFooter(2, 2)
	want = exportPixels(lines)
	for i := range want {
		if p1.Pix[i] != want[i] {
			t.Fatalf("p2 pixel (%d,%d): got %08x want %08x", i%pdfwrite_PageW, i/pdfwrite_PageW, p1.Pix[i], want[i])
		}
	}
}

// useRepoFonts points the export font seam at the repository's bundled
// faces, using the frozen 8.3 share names as keys.
func useRepoFonts(t *testing.T) {
	t.Helper()
	old := exportLoadFont
	exportLoadFont = func(name string) ([]byte, bool) {
		paths := map[string]string{
			"FIRACODE.TTF": "../../../image/fonts/FiraCode-Regular.ttf",
			"INTER.TTF":    "../../../image/fonts/Inter-Regular.ttf",
			"NOTOSERF.TTF": "../../../image/fonts/NotoSerif-Regular.ttf",
			"NOTOHEB.TTF":  "../../../image/fonts/NotoSansHebrew-Regular.ttf",
			"NOTOARAB.TTF": "../../../image/fonts/NotoNaskhArabic-Regular.ttf",
			"NOTOCJK.TTF":  "../../../image/fonts/NotoSansJP-Regular.ttf",
		}
		data, err := os.ReadFile(paths[name])
		return data, err == nil
	}
	t.Cleanup(func() { exportLoadFont = old })
}

func TestExportUnicodePDFRendersAndNamesRunes(t *testing.T) {
	useRepoFonts(t)
	e := usEditor("Aé Γα שב حير あ日\n")
	out, pages, subs, why := e.exportBuild("UNICODE")
	if why != "" {
		t.Fatalf("exportBuild refused: %s", why)
	}
	if pages != 1 || subs != 0 {
		t.Fatalf("pages=%d subs=%d, want 1/0", pages, subs)
	}
	for _, needle := range [][]byte{[]byte("/uni00E9"), []byte("/uni0393"), []byte("/uni05E9"), []byte("/uni062D"), []byte("/uni3042")} {
		if !bytes.Contains(out, needle) {
			t.Fatalf("export lacks %s", needle)
		}
	}
	p, _ := exportRender(t, out, 0)
	black := 0
	for _, px := range p.Pix {
		if px == 0xff000000 {
			black++
		}
	}
	if black < 80 {
		t.Fatalf("only %d black pixels in unicode export", black)
	}
}

func TestExportUnicodeSubstitutionCount(t *testing.T) {
	old := exportLoadFont
	exportLoadFont = func(string) ([]byte, bool) { return nil, false }
	t.Cleanup(func() { exportLoadFont = old })
	e := usEditor("Aé\n")
	_, _, subs, why := e.exportBuild("SUBS")
	if why != "" {
		t.Fatalf("exportBuild refused: %s", why)
	}
	if subs != 1 {
		t.Fatalf("subs=%d want 1", subs)
	}
}

// bodyInk counts black pixels in the first body cell's neighborhood, the
// rows and columns a glyph drawn at row 0, column 0 can reach.
func bodyInk(p pdf.Page) int {
	ink := 0
	for y := exportTop - 4; y < exportTop+exportLead+4; y++ {
		for x := exportLeft - 4; x < exportLeft+16; x++ {
			if p.Pix[y*pdfwrite_PageW+x] == 0xff000000 {
				ink++
			}
		}
	}
	return ink
}

// Small marks rasterize below majority coverage at the 8 px em. They are
// covered, so they are not substitutions, and they must keep visible ink
// in the body — asserted on the rendered page, apart from the name the
// extraction path reads.
func TestExportSubMajorityMarksKeepInk(t *testing.T) {
	useRepoFonts(t)
	for _, mark := range []struct {
		text, name string
	}{{"。", "/uni3002"}, {"؛", "/uni061B"}} {
		e := usEditor(mark.text + "\n")
		out, _, subs, why := e.exportBuild("MARK")
		if why != "" || subs != 0 {
			t.Fatalf("%s: why=%q subs=%d", mark.text, why, subs)
		}
		p, _ := exportRender(t, out, 0)
		if ink := bodyInk(p); ink == 0 {
			t.Fatalf("%s rendered no body ink", mark.text)
		}
		if !bytes.Contains(out, []byte(mark.name)) {
			t.Fatalf("%s: export lacks %s", mark.text, mark.name)
		}
	}
}

// Every replacement is counted on both writer paths: controls on the ASCII
// path, malformed bytes on the Unicode path, and a literal U+FFFD is a
// covered rune, not a substitution.
func TestExportSubstitutionsCounted(t *testing.T) {
	useRepoFonts(t)
	for _, c := range []struct {
		buf    string
		subs   int
		golden string // ASCII rendering of row 0, when the row is all font8x8
	}{
		{"A\x01B\n", 1, "A?B"},
		{"A\x7fB\n", 1, "A?B"},
		{"A\xffB\n", 1, "A?B"},
		{"A\xff\xfeB\x01\n", 3, "A??B?"},
		{"A\uFFFDB\n", 0, ""},
		{"é\xff\n", 1, ""},
	} {
		e := usEditor(c.buf)
		out, _, subs, why := e.exportBuild("SUBS")
		if why != "" || subs != c.subs {
			t.Fatalf("%q: why=%q subs=%d want %d", c.buf, why, subs, c.subs)
		}
		p, _ := exportRender(t, out, 0)
		if c.golden != "" {
			lines := make([]string, exportFooterRow+1)
			lines[0] = c.golden
			lines[exportFooterRow] = exportFooter(1, 1)
			want := exportPixels(lines)
			for i := range want {
				if p.Pix[i] != want[i] {
					t.Fatalf("%q pixel (%d,%d): got %08x want %08x", c.buf, i%pdfwrite_PageW, i/pdfwrite_PageW, p.Pix[i], want[i])
				}
			}
		}
		if strings.Contains(c.buf, "\uFFFD") && !bytes.Contains(out, []byte("/uniFFFD")) {
			t.Fatalf("%q: literal U+FFFD not drawn from the bundled face", c.buf)
		}
	}
}

// The print verb stages exportBuild's document, so its subs= is the same
// count and the staged page draws the same '?' cell.
func TestPrintStagesTheCountedDocument(t *testing.T) {
	useRepoFonts(t)
	var staged [][]byte
	old := printq.Guest
	printq.Guest = printq.IO{
		WriteSafe: func(path string, b []byte) int64 { staged = append(staged, append([]byte(nil), b...)); return 0 },
		IsDir:     func(string) bool { return true },
	}
	t.Cleanup(func() { printq.Guest = old })
	e := usEditor("A\xffB\n")
	if !e.printDoc() {
		t.Fatalf("print refused: %q", e.banner.Text)
	}
	if _, _, subs, _ := e.exportBuild("UNTITLED"); len(staged) != 2 || subs != 1 {
		t.Fatalf("staged %d writes, subs=%d", len(staged), subs)
	}
	p, _ := exportRender(t, staged[0], 0)
	lines := make([]string, exportFooterRow+1)
	lines[0] = "A?B"
	lines[exportFooterRow] = exportFooter(1, 1)
	want := exportPixels(lines)
	for i := range want {
		if p.Pix[i] != want[i] {
			t.Fatalf("staged pixel (%d,%d): got %08x want %08x", i%pdfwrite_PageW, i/pdfwrite_PageW, p.Pix[i], want[i])
		}
	}
}

// The independent review's boundary: 64 consecutive kana exported with
// subs=0 into a PDF the reader refused with SceneLimit. The export is now
// the writer's named refusal, nothing is published, and a prefix the
// writer admits renders.
func TestExportRefusesUnrenderableKana(t *testing.T) {
	useRepoFonts(t)
	var kana strings.Builder
	for r := rune(0x3041); r <= 0x3080; r++ {
		kana.WriteRune(r)
	}
	_, _, n := captureWrite(t)
	e := usEditor(kana.String() + "\n")
	if e.exportPDF("/host/EDIT/KANA.PDF") {
		t.Fatal("unrenderable kana export published")
	}
	if *n != 0 || !strings.Contains(e.banner.Text, "page_too_large") {
		t.Fatalf("writes=%d banner=%q", *n, e.banner.Text)
	}
	e = usEditor(string([]rune(kana.String())[:16]) + "\n")
	out, _, subs, why := e.exportBuild("KANA")
	if why != "" || subs != 0 {
		t.Fatalf("16 kana: why=%q subs=%d", why, subs)
	}
	exportRender(t, out, 0)
	// The ASCII path shares the admission: 100 '#' cells exceed the
	// reader's contours and are refused by name rather than published.
	e = usEditor(strings.Repeat("#", 100) + "\n")
	if _, _, _, why := e.exportBuild("HASH"); why != "page_too_large" {
		t.Fatalf("100 #: why=%q", why)
	}
}

func TestExportLeavesTheSession(t *testing.T) {
	_, _, n := captureWrite(t)
	e := usEditor("dirty note\n")
	e.path = "/host/EDIT/SEED.TXT"
	e.dirty = true
	if !e.exportPDF("/host/EDIT/OUT.PDF") {
		t.Fatal("export refused")
	}
	if *n != 1 || !e.dirty || e.path != "/host/EDIT/SEED.TXT" || string(e.buf) != "dirty note\n" {
		t.Fatalf("session moved: calls=%d dirty=%v path=%q buf=%q", *n, e.dirty, e.path, e.buf)
	}
}

func TestExportRefusesOver64Pages(t *testing.T) {
	_, _, n := captureWrite(t)
	// 5202 one-blank rows -> 66 pages, over the writer's bound.
	e := usEditor(strings.Repeat("\n", 5201))
	e.dirty = true
	if e.exportPDF("/host/EDIT/BIG.PDF") {
		t.Fatal("66-page export published")
	}
	if *n != 0 {
		t.Fatal("refused export still wrote")
	}
	if !strings.Contains(e.banner.Text, "pages=66") {
		t.Fatalf("banner %q want pages=66", e.banner.Text)
	}
	if !e.dirty {
		t.Fatal("refusal cleared dirty")
	}
}

func TestExportPickerSaveAsPDF(t *testing.T) {
	// The picker landing: ctrl-shift-s pretypes the basename, a typed
	// .pdf name exports instead of moving the save path.
	_, _, n := captureWrite(t)
	e := usEditor("export me\n")
	e.path = "/host/EDIT/SEED.TXT"
	e.handleKey(usDown(0x16, modCtrl|vi.ModShift, 'S'))
	if e.mode != modePicker {
		t.Fatalf("mode %d", e.mode)
	}
	e.pick.Input = "EXPORT.PDF"
	e.handleKey(usDown(0x28, 0, '\r'))
	if *n != 1 || e.path != "/host/EDIT/SEED.TXT" {
		t.Fatalf("calls=%d path=%q", *n, e.path)
	}
}

func TestExportPathSuffix(t *testing.T) {
	for path, want := range map[string]bool{
		"/host/EDIT/EXPORT.PDF": true,
		"/host/EDIT/note.pdf":   true,
		"/host/EDIT/note.PdF":   true,
		"/host/EDIT/note.txt":   false,
		"/host/EDIT/pdf":        false,
		"/host/EDIT/.pdf":       true,
		"a.pdf":                 true,
	} {
		if exportPath(path) != want {
			t.Fatalf("exportPath(%q) = %v want %v", path, exportPath(path), want)
		}
	}
}

func TestExportMarkerShapes(t *testing.T) {
	// The go-edit gate greps these literal shapes — a drift here fails on
	// the host before it can fail live.
	if markerExport != "edit: export pdf " {
		t.Fatalf("markerExport = %q", markerExport)
	}
	if markerExportRefused != "edit: export refused " {
		t.Fatalf("markerExportRefused = %q", markerExportRefused)
	}
}
