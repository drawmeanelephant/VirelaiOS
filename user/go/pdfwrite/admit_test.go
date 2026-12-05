package pdfwrite

import (
	"errors"
	"math/rand"
	"strings"
	"testing"

	"virelai/pdf"
)

func readerRender(src []byte, page int) (pdf.Page, pdf.Stats, pdf.Failure) {
	l := &pdf.Ledger{Max: pdf.MaxWork}
	return pdf.Render(&memorySource{data: src}, page, make([]byte, pdf.ArenaBytes), l)
}

func solidGlyph(w, h int) UnicodeGlyph {
	a := make([]byte, w*h)
	for i := range a {
		a[i] = 255
	}
	return UnicodeGlyph{Width: w, Height: h, BearingY: h, Alpha: a}
}

// checkerGlyph is the most rectangles a w x h mask can need: every other
// pixel set, so no two set pixels share a rectangle.
func checkerGlyph(w, h int) UnicodeGlyph {
	a := make([]byte, w*h)
	for y := 0; y < h; y++ {
		for x := (y & 1); x < w; x += 2 {
			a[y*w+x] = 255
		}
	}
	return UnicodeGlyph{Width: w, Height: h, BearingY: h, Alpha: a}
}

func constSource(g UnicodeGlyph) UnicodeSource {
	return func(rune, int) (UnicodeGlyph, bool) { return g, true }
}

// highByteRaster is deterministic nearly incompressible input for the
// fixed-Huffman stream: every sample uses a nine-bit literal when it is not
// part of a rare incidental match, so raster decode work tracks the large
// compressed stream instead of vanishing with the expanded output.
func highByteRaster(w, h int) []byte {
	rng := rand.New(rand.NewSource(4106))
	rgb := make([]byte, w*h*3)
	for i := range rgb {
		rgb[i] = byte(144 + rng.Intn(112))
	}
	return rgb
}

// runes returns n distinct CJK-block code points starting at base, cut into
// rows of at most cols cells.
func runeRows(base rune, n, cols int) []string {
	var rows []string
	var b strings.Builder
	for i := 0; i < n; i++ {
		b.WriteRune(base + rune(i))
		if (i+1)%cols == 0 {
			rows = append(rows, b.String())
			b.Reset()
		}
	}
	if b.Len() > 0 {
		rows = append(rows, b.String())
	}
	return rows
}

type corpusDoc struct {
	name  string
	build func(*Document) error
}

func uniPage(lines []string, src UnicodeSource) func(*Document) error {
	return func(d *Document) error {
		_, err := d.AddUnicodeTextPage(lines, UnicodeTextOptions{Left: 48, Top: 48, LineAdvance: 12}, src)
		return err
	}
}

func textPage(lines []string, scale int) func(*Document) error {
	return func(d *Document) error {
		_, err := d.AddTextPage(lines, TextOptions{Scale: scale, Left: 48, Top: 48, LineAdvance: 12 * scale})
		return err
	}
}

func pagesOf(builds ...func(*Document) error) func(*Document) error {
	return func(d *Document) error {
		for _, b := range builds {
			if err := b(d); err != nil {
				return err
			}
		}
		return nil
	}
}

func admissionCorpus(t *testing.T) []corpusDoc {
	faces := testUnicodeSource(t)
	rng := rand.New(rand.NewSource(4106))
	ascii := func(n int) string {
		b := make([]byte, n)
		for i := range b {
			b[i] = byte(0x20 + rng.Intn(95))
		}
		return string(b)
	}
	repeat := func(s string, n int) []string {
		out := make([]string, n)
		for i := range out {
			out[i] = s
		}
		return out
	}
	var kana strings.Builder
	for r := rune(0x3041); r <= 0x3080; r++ {
		kana.WriteRune(r)
	}
	pool := []rune("éüßçñΓαβΩשבלוםحيرسمあいう日本語。؛")
	mixed := func(n int) string {
		var b strings.Builder
		for i := 0; i < n; i++ {
			if rng.Intn(3) == 0 {
				b.WriteByte(byte(0x21 + rng.Intn(94)))
			} else {
				b.WriteRune(pool[rng.Intn(len(pool))])
			}
		}
		return b.String()
	}
	docs := []corpusDoc{
		{"ascii hello", textPage([]string{"Hi, OS!", "", "AB\tCD"}, 1)},
		{"ascii random 40", textPage([]string{ascii(40)}, 1)},
		{"ascii random 2x30 scale 2", textPage([]string{ascii(30), ascii(30)}, 2)},
		{"ascii random 12 scale 3", textPage([]string{ascii(12)}, 3)},
		{"ascii # 50", textPage([]string{strings.Repeat("#", 50)}, 1)},
		{"ascii # 100", textPage([]string{strings.Repeat("#", 90), strings.Repeat("#", 10)}, 1)},
		{"ascii spaces 1x90", textPage([]string{strings.Repeat(" ", 90)}, 1)},
		{"ascii spaces 16x90", textPage(repeat(strings.Repeat(" ", 90), 16), 1)},
		{"ascii spaces 81x90", textPage(repeat(strings.Repeat(" ", 90), 81), 1)},
		{"ascii printable", textPage([]string{"!\"#$%&'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ"}, 1)},
		{"ascii 4 pages", pagesOf(textPage([]string{"page one"}, 1), textPage([]string{"page two"}, 1),
			textPage(nil, 1), textPage([]string{"", "four"}, 1))},
		{"ascii footer pages", pagesOf(textPage(append(repeat("", 81), "                                          1 / 3"), 1),
			textPage(append(repeat("", 81), "                                          2 / 3"), 1),
			textPage(append(repeat("", 81), "                                          3 / 3"), 1))},
		{"unicode fixture line", uniPage([]string{unicodeTestLine}, faces)},
		{"unicode kana 8", uniPage([]string{kana.String()[:3*8]}, faces)},
		{"unicode kana 24", uniPage([]string{kana.String()[:3*24]}, faces)},
		{"unicode kana 64", uniPage([]string{kana.String()}, faces)},
		{"unicode mixed 30", uniPage([]string{mixed(30)}, faces)},
		{"unicode mixed 2 pages", pagesOf(uniPage([]string{mixed(20)}, faces), uniPage([]string{mixed(20)}, faces))},
		{"unicode marks", uniPage([]string{"。 ؛ 、 ، ˙"}, faces)},
		{"one-pixel 16", uniPage(runeRows(0x4e00, 16, 90), constSource(solidGlyph(1, 1)))},
		{"one-pixel 160", uniPage(runeRows(0x4e00, 160, 90), constSource(solidGlyph(1, 1)))},
		{"one-pixel 240", uniPage(runeRows(0x4e00, 240, 90), constSource(solidGlyph(1, 1)))},
		{"blank 90", uniPage([]string{strings.Repeat("\u3000", 90)}, constSource(UnicodeGlyph{}))},
		{"blank 900", uniPage(repeat(strings.Repeat("\u3000", 90), 10), constSource(UnicodeGlyph{}))},
		{"blank 2700", uniPage(repeat(strings.Repeat("\u3000", 90), 30), constSource(UnicodeGlyph{}))},
		{"blank distinct 240", uniPage(runeRows(0x4e00, 240, 90), constSource(UnicodeGlyph{}))},
		{"block 8 x20", uniPage([]string{strings.Repeat("\u4e00", 20)}, constSource(solidGlyph(8, 8)))},
		{"block 32 x4", uniPage([]string{strings.Repeat("\u4e00", 4)}, constSource(solidGlyph(32, 32)))},
		{"block 64 x2", uniPage([]string{strings.Repeat("\u4e00", 2)}, constSource(solidGlyph(64, 64)))},
		{"checker 16x8 x2", uniPage([]string{strings.Repeat("\u4e00", 2)}, constSource(checkerGlyph(16, 8)))},
		{"checker 16x16 x3", uniPage([]string{strings.Repeat("\u4e00", 3)}, constSource(checkerGlyph(16, 16)))},
		{"checker 64x1 x8", uniPage([]string{strings.Repeat("\u4e00", 8)}, constSource(checkerGlyph(64, 1)))},
		{"checker 64x2 x4", uniPage([]string{strings.Repeat("\u4e00", 4)}, constSource(checkerGlyph(64, 2)))},
		{"checker 64x4 x2", uniPage([]string{strings.Repeat("\u4e00", 2)}, constSource(checkerGlyph(64, 4)))},
		{"checker 32x1 distinct 10", uniPage(runeRows(0x4e00, 10, 90), constSource(checkerGlyph(32, 1)))},
		{"font switch every cell", uniPage(repeat(strings.Repeat("a\u4e00", 45), 4), constSource(solidGlyph(1, 1)))},
		{"font switch 15 fonts", uniPage(append(runeRows(0x4e00, 240, 90), func() string {
			var b strings.Builder
			for i := 0; i < 90; i++ {
				b.WriteRune(rune(0x4e00 + 16*(i%15)))
			}
			return b.String()
		}()), constSource(UnicodeGlyph{}))},
		{"ascii span ' ~'", textPage([]string{strings.Repeat(" ~", 45)}, 1)},
		{"ascii 40 distinct x3 pages", pagesOf(textPage([]string{ascii(40)}, 1), textPage([]string{ascii(8)}, 1), textPage([]string{"."}, 1))},
		{"ascii scale 8", textPage([]string{"Wq"}, 8)},
		{"ascii 64 pages", func(d *Document) error {
			for p := 0; p < 64; p++ {
				if err := textPage([]string{"."}, 1)(d); err != nil {
					return err
				}
			}
			return nil
		}},
		{"unicode 64 pages", func(d *Document) error {
			for p := 0; p < 64; p++ {
				if err := uniPage([]string{"\u3000"}, constSource(UnicodeGlyph{}))(d); err != nil {
					return err
				}
			}
			return nil
		}},
		{"empty lines 84", uniPage(repeat("", 84), faces)},
		{"spread fonts 6 pages", func(d *Document) error {
			src := constSource(solidGlyph(1, 2))
			for p := 0; p < 6; p++ {
				var b strings.Builder
				for f := 0; f < 6; f++ {
					b.WriteRune(rune(0x4e00 + 16*f + p))
				}
				if err := uniPage([]string{b.String(), "abc"}, src)(d); err != nil {
					return err
				}
			}
			return nil
		}},
		{"raster beyond the source window then text", func(d *Document) error {
			rgb := make([]byte, 160*160*3)
			rng.Read(rgb)
			if err := d.AddRasterPage(rgb, 160, 160); err != nil {
				return err
			}
			return uniPage([]string{mixed(40), mixed(40)}, faces)(d)
		}},
		{"text then raster beyond the source window then text", func(d *Document) error {
			if err := uniPage([]string{mixed(30)}, faces)(d); err != nil {
				return err
			}
			rgb := make([]byte, 160*160*3)
			rng.Read(rgb)
			if err := d.AddRasterPage(rgb, 160, 160); err != nil {
				return err
			}
			return uniPage([]string{mixed(30)}, faces)(d)
		}},
		{"raster only high-byte large", func(d *Document) error {
			return d.AddRasterPage(highByteRaster(512, 384), 512, 384)
		}},
		{"raster only compressed blank 16 pages", func(d *Document) error {
			blank := make([]byte, 128*128*3)
			for p := 0; p < 16; p++ {
				if err := d.AddRasterPage(blank, 128, 128); err != nil {
					return err
				}
			}
			return nil
		}},
		{"mixed text and raster", func(d *Document) error {
			if err := uniPage([]string{unicodeTestLine}, faces)(d); err != nil {
				return err
			}
			rgb := make([]byte, 64*64*3)
			rng.Read(rgb)
			return d.AddRasterPage(rgb, 64, 64)
		}},
	}
	return docs
}

// TestReaderAdmissionContract is the writer/reader contract for admit.go:
// every admitted document renders on every page, the contour and
// expanded-stream counts are the reader's exactly, the work bound never
// falls below the reader's ledger, a refused document that would still
// render was near the ceiling, and a glyph document past the reader's
// source window is refused unpriced.
func TestReaderAdmissionContract(t *testing.T) {
	minRatio := 1e9
	for _, doc := range admissionCorpus(t) {
		d := New(Meta{Title: doc.name, Now: fixedNow})
		if err := doc.build(d); err != nil {
			t.Logf("%s: add refused %v", doc.name, err)
			continue
		}
		out, fonts, pages, err := d.assemble()
		if err != nil {
			t.Logf("%s: assemble refused %v", doc.name, err)
			continue
		}
		admitted := admit(fonts, pages, len(out))
		if len(out) > readerWindow && len(fonts) != 0 {
			if !errors.Is(admitted, ErrOutputBudget) {
				t.Fatalf("%s: %d glyph bytes past the reader's window, admit %v", doc.name, len(out), admitted)
			}
			t.Logf("%s: %d glyph bytes past the reader's window refused", doc.name, len(out))
			continue
		}
		allRender, maxWorkSeen := true, uint64(0)
		validationExpanded, _, _ := expansionCost(fonts, pages)
		for s := range pages {
			_, st, f := readerRender(out, s)
			contours, work, vectorWork := readerCost(fonts, pages, len(out), s)
			_, selectedExpanded := pageExpansion(fonts, pages[s])
			if f.Code != pdf.OK {
				allRender = false
				if admitted == nil {
					t.Fatalf("%s page %d: admitted but the reader refused %s (estimate contours=%d work=%d)", doc.name, s, f.Error(), contours, work)
				}
				t.Logf("%s page %d: refused %v, reader %s", doc.name, s, admitted, f.Error())
				continue
			}
			if uint32(contours) != st.Contours {
				t.Fatalf("%s page %d: contours %d, reader %d", doc.name, s, contours, st.Contours)
			}
			if uint64(validationExpanded+selectedExpanded) != uint64(st.Expanded) {
				t.Fatalf("%s page %d: expanded %d, reader %d", doc.name, s, validationExpanded+selectedExpanded, st.Expanded)
			}
			if uint64(work) < st.Work {
				t.Fatalf("%s page %d: work bound %d below the reader's %d", doc.name, s, work, st.Work)
			}
			if uint64(vectorWork) < st.VectorWork {
				t.Fatalf("%s page %d: vector bound %d below the reader's %d", doc.name, s, vectorWork, st.VectorWork)
			}
			ratio := float64(work) / float64(st.Work)
			minRatio = min(minRatio, ratio)
			maxWorkSeen = max(maxWorkSeen, st.Work)
			t.Logf("%s page %d: admitted=%v bytes=%d contours=%d work=%d bound=%d ratio=%.3f", doc.name, s, admitted == nil, len(out), st.Contours, st.Work, work, ratio)
		}
		if admitted != nil && allRender && maxWorkSeen < maxWork/2 {
			t.Fatalf("%s: refused %v although the reader used only %d work and every page rendered", doc.name, admitted, maxWorkSeen)
		}
	}
	t.Logf("tightest work bound ratio %.3f", minRatio)
}

// The independent review's two boundaries: 64 consecutive kana exhaust the
// reader's 1,024 contours, and 160 distinct one-pixel glyphs exhausted its
// work ledger inside one 256-code font. Both must end as renderable output
// or a named refusal before any byte is published.
func TestReaderAdmissionReviewBoundaries(t *testing.T) {
	faces := testUnicodeSource(t)
	var kana []rune
	for r := rune(0x3041); r <= 0x3080; r++ {
		kana = append(kana, r)
	}
	// The contour bound is exact, so the admitted/refused edge is the
	// reader's own edge: the last admitted prefix renders and the first
	// refused one is SceneLimit in the reader too.
	last := 0
	for n := 1; n <= len(kana); n++ {
		d := New(Meta{Now: fixedNow})
		if _, err := d.AddUnicodeTextPage([]string{string(kana[:n])}, UnicodeTextOptions{Left: 48, Top: 48, LineAdvance: 12}, faces); err != nil {
			t.Fatal(err)
		}
		out, err := d.Bytes()
		if err == nil {
			if _, _, f := readerRender(out, 0); f.Code != pdf.OK {
				t.Fatalf("kana prefix %d published but the reader refused %s", n, f.Error())
			}
			last = n
			continue
		}
		if !errors.Is(err, ErrPageTooLarge) {
			t.Fatalf("kana prefix %d: refusal %v, want page_too_large", n, err)
		}
		unchecked, _, _, aerr := d.assemble()
		if aerr != nil {
			t.Fatal(aerr)
		}
		if _, _, f := readerRender(unchecked, 0); f.Code != pdf.SceneLimit {
			t.Fatalf("kana prefix %d refused, but the reader answers %q, not SceneLimit", n, f.Error())
		}
		break
	}
	if last == 0 || last == len(kana) {
		t.Fatalf("kana boundary at %d of %d", last, len(kana))
	}
	t.Logf("kana: %d admitted and rendered; %d refused page_too_large (reader SceneLimit)", last, last+1)

	d := New(Meta{Now: fixedNow})
	subs, err := d.AddUnicodeTextPage(runeRows(0x4e00, 160, 90), UnicodeTextOptions{Left: 48, Top: 48, LineAdvance: 12}, constSource(solidGlyph(1, 1)))
	if err != nil || subs != 0 {
		t.Fatalf("160 one-pixel glyphs: subs=%d err=%v", subs, err)
	}
	out, err := d.Bytes()
	if err != nil {
		t.Fatalf("160 one-pixel glyphs refused: %v", err)
	}
	if _, st, f := readerRender(out, 0); f.Code != pdf.OK {
		t.Fatalf("160 one-pixel glyphs: reader %s", f.Error())
	} else {
		t.Logf("160 one-pixel glyphs: work %d of %d", st.Work, pdf.MaxWork)
	}

	// A page of blank cells is work-bound, not contour-bound: each shown
	// glyph is a whole isolated CharProc execution in the reader. The
	// writer refuses it by name; the unchecked bytes exhaust the ledger.
	d = New(Meta{Now: fixedNow})
	lines := make([]string, 81)
	for i := range lines {
		lines[i] = strings.Repeat("\u3000", 90)
	}
	if _, err := d.AddUnicodeTextPage(lines, UnicodeTextOptions{Left: 48, Top: 48, LineAdvance: 12}, constSource(UnicodeGlyph{})); err != nil {
		t.Fatal(err)
	}
	if _, err := d.Bytes(); !errors.Is(err, ErrPageTooLarge) {
		t.Fatalf("blank page: %v, want page_too_large", err)
	}
	unchecked, _, _, _ := d.assemble()
	if _, _, f := readerRender(unchecked, 0); f.Code != pdf.WorkLimit {
		t.Fatalf("blank page unchecked bytes: reader %q, want WorkLimit", f.Error())
	}
}

// Scaled legacy ASCII paint rows carry edge, crossing, sorting, coverage and
// blend work in the vector rasterizer, not just a fixed per-row price. These
// are the independently reviewed scale/overlap inputs whose unchecked bytes
// exhaust the reader's vector ledger; the writer must never publish them.
func TestScaledOverlappingASCIIAdmission(t *testing.T) {
	for _, tc := range []struct {
		scale, rows int
	}{
		{64, 8},
		{80, 6},
		{100, 5},
		{100, 6},
	} {
		lines := make([]string, tc.rows)
		for i := range lines {
			lines[i] = "#"
		}
		d := New(Meta{Now: fixedNow})
		if _, err := d.AddTextPage(lines, TextOptions{Scale: tc.scale, Left: 0, Top: 0, LineAdvance: 1}); err != nil {
			t.Fatalf("scale %d rows %d: AddTextPage: %v", tc.scale, tc.rows, err)
		}
		out, err := d.Bytes()
		if err == nil {
			if _, _, f := readerRender(out, 0); f.Code != pdf.OK {
				t.Fatalf("scale %d rows %d: writer published bytes the reader refuses with %s", tc.scale, tc.rows, f.Error())
			}
			continue
		}
		if !errors.Is(err, ErrPageTooLarge) {
			t.Fatalf("scale %d rows %d: refusal %v, want page_too_large", tc.scale, tc.rows, err)
		}
		unchecked, _, _, aerr := d.assemble()
		if aerr != nil {
			t.Fatalf("scale %d rows %d: assemble: %v", tc.scale, tc.rows, aerr)
		}
		if _, _, f := readerRender(unchecked, 0); f.Code != pdf.WorkLimit {
			t.Fatalf("scale %d rows %d: unchecked reader %q, want WorkLimit", tc.scale, tc.rows, f.Error())
		}
	}

	// The row immediately below each first failing boundary is admitted and
	// renders, so the vector price is not merely a conservative blanket refusal.
	for _, tc := range []struct {
		scale, rows int
	}{
		{64, 7},
		{80, 5},
		{100, 4},
	} {
		lines := make([]string, tc.rows)
		for i := range lines {
			lines[i] = "#"
		}
		d := New(Meta{Now: fixedNow})
		if _, err := d.AddTextPage(lines, TextOptions{Scale: tc.scale, Left: 0, Top: 0, LineAdvance: 1}); err != nil {
			t.Fatalf("admitted scale %d rows %d: AddTextPage: %v", tc.scale, tc.rows, err)
		}
		out, err := d.Bytes()
		if err != nil {
			t.Fatalf("admitted scale %d rows %d: Bytes: %v", tc.scale, tc.rows, err)
		}
		if _, _, f := readerRender(out, 0); f.Code != pdf.OK {
			t.Fatalf("admitted scale %d rows %d: reader %s", tc.scale, tc.rows, f.Error())
		}
	}
}

// Unicode bearings are serialized into Type 3 coordinates. The writer's
// validity boundary is the reader's ±32768 coordinate bound after the worst
// fixed-cell placement admitted by AddUnicodeTextPage. Inside the boundary
// renders; one unit outside is substituted before any glyph is stored.
func TestUnicodeBearingCoordinateBoundaries(t *testing.T) {
	for _, tc := range []struct {
		name               string
		width, height      int
		bearingX, bearingY int
		left, top, advance int
		covered            bool
	}{
		{"x positive inside", 1, 1, 31959, 1, 808, 0, 8, true},
		{"x positive outside", 1, 1, 31960, 1, 808, 0, 8, false},
		{"x width positive inside", 2, 1, 31958, 1, 808, 0, 8, true},
		{"x width positive outside", 2, 1, 31959, 1, 808, 0, 8, false},
		{"x negative inside", 1, 1, -32768, 1, 0, 0, 8, true},
		{"x negative outside", 1, 1, -32769, 1, 0, 0, 8, false},
		{"y positive inside", 1, 1, 0, 32768, 0, 0, 8, true},
		{"y positive outside", 1, 1, 0, 32769, 0, 0, 8, false},
		{"y height negative inside", 1, 2, 0, -31710, 0, 1048, 8, true},
		{"y height negative outside", 1, 2, 0, -31711, 0, 1048, 8, false},
		{"y negative inside", 1, 1, 0, -31711, 0, 1048, 8, true},
		{"y negative outside", 1, 1, 0, -31712, 0, 1048, 8, false},
		{"review positive", 1, 1, 32767, 1, 48, 48, 12, false},
		{"review negative", 1, 1, -40000, 1, 48, 48, 12, false},
	} {
		alpha := make([]byte, tc.width*tc.height)
		for i := range alpha {
			alpha[i] = 255
		}
		g := UnicodeGlyph{Width: tc.width, Height: tc.height, BearingX: tc.bearingX, BearingY: tc.bearingY, Alpha: alpha}
		source := func(rune, int) (UnicodeGlyph, bool) { return g, true }
		d := New(Meta{Now: fixedNow})
		subs, err := d.AddUnicodeTextPage([]string{"一"}, UnicodeTextOptions{Left: tc.left, Top: tc.top, LineAdvance: tc.advance}, source)
		if err != nil {
			t.Fatalf("%s: AddUnicodeTextPage: %v", tc.name, err)
		}
		wantSubs := 0
		if !tc.covered {
			wantSubs = 1
		}
		if subs != wantSubs {
			t.Fatalf("%s: subs=%d want %d", tc.name, subs, wantSubs)
		}
		out, err := d.Bytes()
		if err != nil {
			t.Fatalf("%s: Bytes: %v", tc.name, err)
		}
		if _, _, f := readerRender(out, 0); f.Code != pdf.OK {
			t.Fatalf("%s: writer published bytes the reader refuses with %s", tc.name, f.Error())
		}
	}
}

func TestAlternatingUnicodeASCIIAdmissionBoundary(t *testing.T) {
	line := strings.Repeat(" \u3000", 45)
	build := func(rows int) *Document {
		lines := make([]string, rows)
		for i := range lines {
			lines[i] = line
		}
		d := New(Meta{Now: fixedNow})
		subs, err := d.AddUnicodeTextPage(lines, UnicodeTextOptions{Left: 0, Top: 0, LineAdvance: 8}, constSource(UnicodeGlyph{}))
		if err != nil || subs != 0 {
			t.Fatalf("alternating rows %d: subs=%d err=%v", rows, subs, err)
		}
		return d
	}

	for _, rows := range []int{20, 21} {
		d := build(rows)
		out, err := d.Bytes()
		if err != nil {
			t.Fatalf("alternating rows %d: Bytes: %v", rows, err)
		}
		_, st, f := readerRender(out, 0)
		if f.Code != pdf.OK {
			t.Fatalf("alternating rows %d: reader %s", rows, f.Error())
		}
		fonts, pages := mustAssembleCost(t, d)
		_, bound, vectorBound := readerCost(fonts, pages, len(out), 0)
		if uint64(bound) < st.Work {
			t.Fatalf("alternating rows %d: work bound %d below reader %d", rows, bound, st.Work)
		}
		if uint64(vectorBound) < st.VectorWork {
			t.Fatalf("alternating rows %d: vector bound %d below reader %d", rows, vectorBound, st.VectorWork)
		}
	}

	d := build(22)
	out, err := d.Bytes()
	if err == nil {
		t.Fatalf("alternating rows 22: writer published %d bytes the reader refuses", len(out))
	}
	if !errors.Is(err, ErrPageTooLarge) {
		t.Fatalf("alternating rows 22: refusal %v, want page_too_large", err)
	}
	unchecked, _, _, aerr := d.assemble()
	if aerr != nil {
		t.Fatalf("alternating rows 22: assemble: %v", aerr)
	}
	if _, _, f := readerRender(unchecked, 0); f.Code != pdf.WorkLimit {
		t.Fatalf("alternating rows 22: unchecked reader %q, want WorkLimit", f.Error())
	}

	grouped := strings.Repeat(" ", 45) + strings.Repeat("\u3000", 45)
	lines := make([]string, 22)
	for i := range lines {
		lines[i] = grouped
	}
	d = New(Meta{Now: fixedNow})
	subs, err := d.AddUnicodeTextPage(lines, UnicodeTextOptions{Left: 0, Top: 0, LineAdvance: 8}, constSource(UnicodeGlyph{}))
	if err != nil || subs != 0 {
		t.Fatalf("grouped rows 22: subs=%d err=%v", subs, err)
	}
	out, err = d.Bytes()
	if err != nil {
		t.Fatalf("grouped rows 22: Bytes: %v", err)
	}
	if _, _, f := readerRender(out, 0); f.Code != pdf.OK {
		t.Fatalf("grouped rows 22: reader %s", f.Error())
	}
}

// Raster-only documents have no font admission path to catch their work:
// the reader still decodes every image twice in whole-document validation
// and once more for the selected page, and a nearly incompressible stream
// crosses the work ceiling inside legal image dimensions. The last admitted
// deterministic height renders below the reader budget, the next height is
// refused before publication, and the independently reviewed 1,075-row case
// is both writer-refused and a non-vacuous reader WorkLimit when its
// unchecked bytes are fed directly to the reader.
func TestRasterOnlyWorkAdmissionBoundary(t *testing.T) {
	build := func(h int) *Document {
		d := New(Meta{Now: fixedNow})
		if err := d.AddRasterPage(highByteRaster(1024, h), 1024, h); err != nil {
			t.Fatalf("raster height %d: AddRasterPage: %v", h, err)
		}
		return d
	}
	cost := func(t *testing.T, d *Document, size int) int64 {
		fonts, pages := mustAssembleCost(t, d)
		_, bound, _ := readerCost(fonts, pages, size, 0)
		return bound
	}

	d := build(976)
	out, err := d.Bytes()
	if err != nil {
		t.Fatalf("raster height 976: Bytes: %v", err)
	}
	_, st, f := readerRender(out, 0)
	if f.Code != pdf.OK {
		t.Fatalf("raster height 976: writer published bytes the reader refuses with %s", f.Error())
	}
	bound := cost(t, d, len(out))
	if uint64(bound) < st.Work {
		t.Fatalf("raster height 976: work bound %d below reader %d", bound, st.Work)
	}
	t.Logf("raster height 976: reader work %d, bound %d", st.Work, bound)

	for _, h := range []int{977, 1075} {
		d = build(h)
		out, err = d.Bytes()
		if !errors.Is(err, ErrPageTooLarge) {
			t.Fatalf("raster height %d: Bytes error %v, want page_too_large", h, err)
		}
		if out != nil {
			t.Fatalf("raster height %d: Bytes published %d bytes with its refusal", h, len(out))
		}
		unchecked, _, _, aerr := d.assemble()
		if aerr != nil {
			t.Fatalf("raster height %d: assemble: %v", h, aerr)
		}
		_, st, f = readerRender(unchecked, 0)
		if h == 1075 {
			if f.Code != pdf.WorkLimit {
				t.Fatalf("raster height 1075 unchecked bytes: reader %q, want WorkLimit", f.Error())
			}
		} else if f.Code != pdf.OK && f.Code != pdf.WorkLimit {
			t.Fatalf("raster height 977 unchecked bytes: unexpected reader refusal %s", f.Error())
		} else if f.Code == pdf.OK && st.Work < maxWork/2 {
			t.Fatalf("raster height 977 was refused although unchecked reader work was only %d", st.Work)
		}
		t.Logf("raster height %d: writer refused; unchecked reader failure=%q work=%d", h, f.Error(), st.Work)
	}
}

// Multi-page raster streams near the reader's 64 KiB source window are
// scan/reset thrashers: objectValue jumps to endstream, the decoder resets
// to the stream start, and the next page returns to the small page objects
// at the front of the file. The reviewed 64x296 shape must be refused
// before publication, the last admitted 64-page height must still render
// with the bound above the reader ledger, and the compressed-stream cost
// must remain visible in the admission bound.
func TestRasterWindowReloadAdmissionBoundary(t *testing.T) {
	build := func(h int) *Document {
		d := New(Meta{Now: fixedNow})
		for page := 0; page < 64; page++ {
			if err := d.AddRasterPage(highByteRaster(64, h), 64, h); err != nil {
				t.Fatalf("64-page raster height %d page %d: AddRasterPage: %v", h, page, err)
			}
		}
		return d
	}
	cost := func(t *testing.T, d *Document, size, page int) int64 {
		fonts, pages := mustAssembleCost(t, d)
		_, bound, _ := readerCost(fonts, pages, size, page)
		return bound
	}

	d := build(261)
	out, err := d.Bytes()
	if err != nil {
		t.Fatalf("64-page raster height 261: Bytes: %v", err)
	}
	_, st, f := readerRender(out, 0)
	if f.Code != pdf.OK {
		t.Fatalf("64-page raster height 261: writer published bytes the reader refuses with %s", f.Error())
	}
	bound := cost(t, d, len(out), 0)
	if uint64(bound) < st.Work {
		t.Fatalf("64-page raster height 261: work bound %d below reader %d", bound, st.Work)
	}
	fonts, pages := mustAssembleCost(t, d)
	if len(fonts) != 0 || rasterWindowCost(pages, len(out), 0) == 0 {
		t.Fatalf("64-page raster height 261: raster window cost was not exercised")
	}
	t.Logf("64-page raster height 261: reader work %d, bound %d", st.Work, bound)

	for _, h := range []int{262, 280, 296} {
		d = build(h)
		out, err = d.Bytes()
		if !errors.Is(err, ErrOutputBudget) {
			t.Fatalf("64-page raster height %d: Bytes error %v, want output_over_budget", h, err)
		}
		if out != nil {
			t.Fatalf("64-page raster height %d: Bytes published %d bytes with its refusal", h, len(out))
		}
		unchecked, _, uncheckedPages, aerr := d.assemble()
		if aerr != nil {
			t.Fatalf("64-page raster height %d: assemble: %v", h, aerr)
		}
		if h == 296 {
			if len(unchecked) >= pdf.MaxSource {
				t.Fatalf("64-page raster height 296: unchecked length %d is not below the reader source cap", len(unchecked))
			}
			if uncheckedPages[0].compressed != 63572 {
				t.Fatalf("64-page raster height 296: compressed stream %d, want the reviewed 63572", uncheckedPages[0].compressed)
			}
		}
		_, st, f = readerRender(unchecked, 0)
		if h == 296 {
			if f.Code != pdf.WorkLimit {
				t.Fatalf("64-page raster height 296 unchecked bytes: reader %q, want WorkLimit", f.Error())
			}
		} else if f.Code != pdf.OK && f.Code != pdf.WorkLimit {
			t.Fatalf("64-page raster height %d unchecked bytes: unexpected reader refusal %s", h, f.Error())
		} else if f.Code == pdf.OK && st.Work < maxWork/2 {
			t.Fatalf("64-page raster height %d was refused although unchecked reader work was only %d", h, st.Work)
		}
		t.Logf("64-page raster height %d: writer refused; unchecked reader failure=%q work=%d", h, f.Error(), st.Work)
	}
}

// readIOWork is the lower bound the independent review measured: source
// bytes read plus one IO operation per source read. Overlap copies inside a
// retained window are additional reader work and deliberately are not in
// this lower bound.
func readIOWork(src []byte, page int) (int64, pdf.Stats, pdf.Failure) {
	l := &pdf.Ledger{Max: pdf.MaxWork}
	_, st, f := pdf.Render(&memorySource{data: src}, page, make([]byte, pdf.ArenaBytes), l)
	return int64(st.Reads + l.Counts[pdf.IO]), st, f
}

// The blocking review's two-page counterexample: two nearly incompressible
// 64x296 RGB streams straddle the 64 KiB source window. The replay must
// price the real object order exactly for this zero-overlap shape: physical
// validation, graph order, the Pages Count re-read, trailer/Info order,
// retained page-resource scans, decoder suspension after the Do delimiter,
// and the selected page. At the reviewed layout the compressed input
// position at that suspension is byte 25 of the content stream.
func TestRasterWindowTwoPageCounterexample(t *testing.T) {
	d := New(Meta{Now: fixedNow})
	for page := 0; page < 2; page++ {
		if err := d.AddRasterPage(highByteRaster(64, 296), 64, 296); err != nil {
			t.Fatalf("two-page counterexample page %d: %v", page, err)
		}
	}
	out, err := d.Bytes()
	if err != nil {
		t.Fatalf("two-page counterexample: Bytes: %v", err)
	}
	fonts, pages := mustAssembleCost(t, d)
	if len(fonts) != 0 {
		t.Fatal("two-page counterexample unexpectedly has fonts")
	}
	if len(out) != 128412 || pages[0].compressed != 63572 {
		t.Fatalf("two-page counterexample layout len=%d compressed=%d, want 128412/63572", len(out), pages[0].compressed)
	}
	if pages[0].compressedInterrupt != 25 {
		t.Fatalf("two-page counterexample decoder interruption at compressed byte %d, want 25", pages[0].compressedInterrupt)
	}
	model := rasterWindowCost(pages, len(out), 1)
	actual, st, failure := readIOWork(out, 1)
	if failure.Code != pdf.OK {
		t.Fatalf("two-page counterexample: reader %s", failure.Error())
	}
	if model != actual {
		t.Fatalf("two-page counterexample: window model %d, reader read+IO %d (reads=%d io=%d)", model, actual, st.Reads, actual-int64(st.Reads))
	}
	if model != 1590551 {
		t.Fatalf("two-page counterexample: window model %d, want reviewed exact 1590551", model)
	}
}

// Object-layout perturbations exercise the same stateful replay where forward
// fills retain overlap: page count, stream width/height, metadata length and
// empty pages all move object boundaries relative to the window. The model is
// allowed to be above read+IO by exactly the real overlap-copy work, but it
// must never fall below that lower bound.
func TestRasterWindowCostObjectLayouts(t *testing.T) {
	buildRaster := func(pages, w, h, title int, emptyEvery int) *Document {
		d := New(Meta{Title: strings.Repeat("t", title), Now: fixedNow})
		for page := 0; page < pages; page++ {
			if emptyEvery != 0 && page%emptyEvery == emptyEvery-1 {
				if _, err := d.AddTextPage(nil, TextOptions{}); err != nil {
					t.Fatalf("layout %d pages empty %d: %v", pages, page, err)
				}
				continue
			}
			if err := d.AddRasterPage(highByteRaster(w, h), w, h); err != nil {
				t.Fatalf("layout %d pages raster %d: %v", pages, page, err)
			}
		}
		return d
	}
	cases := []struct {
		name                      string
		pages, w, h, title, empty int
		selections                []int
	}{
		{"two 64x304 overlap", 2, 64, 304, 0, 0, []int{0, 1}},
		{"three 64x296", 3, 64, 296, 0, 0, []int{0, 1, 2}},
		{"four 64x296", 4, 64, 296, 0, 0, []int{0, 3}},
		{"two 128x148", 2, 128, 148, 0, 0, []int{1}},
		{"two metadata 1000", 2, 64, 296, 1000, 0, []int{1}},
		{"five with empty third", 5, 64, 296, 0, 3, []int{2, 4}},
	}
	for _, tc := range cases {
		d := buildRaster(tc.pages, tc.w, tc.h, tc.title, tc.empty)
		out, err := d.Bytes()
		if err != nil {
			t.Fatalf("%s: Bytes: %v", tc.name, err)
		}
		_, pages := mustAssembleCost(t, d)
		for _, sel := range tc.selections {
			model := rasterWindowCost(pages, len(out), sel)
			actual, st, failure := readIOWork(out, sel)
			if failure.Code != pdf.OK {
				t.Fatalf("%s page %d: reader %s", tc.name, sel, failure.Error())
			}
			if model < actual {
				t.Fatalf("%s page %d: window model %d below reader read+IO lower bound %d", tc.name, sel, model, actual)
			}
			t.Logf("%s page %d: model=%d read+IO=%d overlap slack=%d", tc.name, sel, model, actual, model-actual)
			_ = st
		}
	}
}

func mustAssembleCost(t *testing.T, d *Document) ([]fontCost, []pageCost) {
	t.Helper()
	_, fonts, pages, err := d.assemble()
	if err != nil {
		t.Fatal(err)
	}
	return fonts, pages
}
