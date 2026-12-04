package pdfwrite

import (
	"bytes"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"virelai/ttf"
	"virelai/webrender/font"
)

var unicodeTestFontPaths = []string{
	"../../../image/fonts/FiraCode-Regular.ttf",
	"../../../image/fonts/Inter-Regular.ttf",
	"../../../image/fonts/NotoSerif-Regular.ttf",
	"../../../image/fonts/NotoSansHebrew-Regular.ttf",
	"../../../image/fonts/NotoNaskhArabic-Regular.ttf",
	"../../../image/fonts/NotoSansJP-Regular.ttf",
}

func testUnicodeSource(t *testing.T) UnicodeSource {
	t.Helper()
	faces := make([]*ttf.Face, 0, len(unicodeTestFontPaths))
	for _, path := range unicodeTestFontPaths {
		data, err := os.ReadFile(path)
		if err != nil {
			t.Fatalf("read %s: %v", path, err)
		}
		face, err := ttf.Parse(data)
		if err != nil {
			t.Fatalf("parse %s: %v", path, err)
		}
		faces = append(faces, face)
	}
	return func(r rune, px int) (UnicodeGlyph, bool) {
		for _, face := range faces {
			gid := face.GlyphIndex(r)
			if gid == 0 {
				continue
			}
			mask, _, err := face.Glyph(gid, px)
			if err != nil || mask == nil {
				return UnicodeGlyph{}, false
			}
			return UnicodeGlyph{
				Width: mask.Width, Height: mask.Height,
				BearingX: mask.BearingX, BearingY: mask.BearingY,
				Alpha: mask.Alpha,
			}, true
		}
		return UnicodeGlyph{}, false
	}
}

const unicodeTestLine = "Aé Γα שב حير あ日"

func unicodeTestDocument(t *testing.T) ([]byte, int) {
	t.Helper()
	source := testUnicodeSource(t)
	var subs int
	src := document(t, func(d *Document) {
		var err error
		subs, err = d.AddUnicodeTextPage([]string{unicodeTestLine}, UnicodeTextOptions{Left: 32, Top: 32, LineAdvance: 12}, source)
		if err != nil {
			t.Fatalf("AddUnicodeTextPage: %v", err)
		}
	})
	return src, subs
}

func TestUnicodePageRendersCoveragePixels(t *testing.T) {
	source := testUnicodeSource(t)
	opts := UnicodeTextOptions{Left: 32, Top: 32, LineAdvance: 12}
	src := document(t, func(d *Document) {
		subs, err := d.AddUnicodeTextPage([]string{unicodeTestLine}, opts, source)
		if err != nil {
			t.Fatalf("AddUnicodeTextPage: %v", err)
		}
		if subs != 0 {
			t.Fatalf("covered fixture substituted %d runes", subs)
		}
	})
	p := render(t, src, 0)
	want := make([]uint32, PageWidth*PageHeight)
	for i := range want {
		want[i] = 0xffffffff
	}
	masks := map[rune]UnicodeGlyph{}
	col := 0
	for _, r := range unicodeTestLine {
		if r >= 0x20 && r <= 0x7e {
			g := font.Font8x8[r-0x20]
			for yy := 0; yy < 8; yy++ {
				for xx := 0; xx < 8; xx++ {
					if g[yy]>>xx&1 != 0 {
						x := opts.Left + col*8 + xx
						y := opts.Top + yy
						want[y*PageWidth+x] = 0xff000000
					}
				}
			}
			col++
			continue
		}
		g, ok := masks[r]
		if !ok {
			var covered bool
			g, covered = source(r, unicodeEmPx)
			if !covered {
				t.Fatalf("test rune %U is not covered", r)
			}
			masks[r] = g
		}
		// Majority coverage, or half the glyph's own peak when nothing
		// reaches majority.
		peak := 0
		for _, a := range g.Alpha {
			peak = max(peak, int(a))
		}
		on := 128
		if peak < 128 {
			on = (peak + 1) / 2
		}
		for yy := 0; yy < g.Height; yy++ {
			for xx := 0; xx < g.Width; xx++ {
				if a := int(g.Alpha[yy*g.Width+xx]); a == 0 || a < on {
					continue
				}
				x := opts.Left + col*8 + g.BearingX + xx
				y := opts.Top + unicodeEmPx - g.BearingY + yy
				if x >= 0 && x < PageWidth && y >= 0 && y < PageHeight {
					want[y*PageWidth+x] = 0xff000000
				}
			}
		}
		col++
	}
	samePixels(t, p, want)
}

func TestUnicodeSubsetSerialization(t *testing.T) {
	src, subs := unicodeTestDocument(t)
	if subs != 0 {
		t.Fatalf("covered fixture substituted %d runes", subs)
	}
	for _, needle := range [][]byte{
		[]byte("/uni00E9"), []byte("/uni0393"), []byte("/uni05E9"),
		[]byte("/uni062D"), []byte("/uni3042"), []byte("/FontMatrix [0.125 0 0 0.125 0 0]"),
	} {
		if !bytes.Contains(src, needle) {
			t.Fatalf("serialized document lacks %s", needle)
		}
	}
	render(t, src, 0)
}

func TestUnicodeSubstitutionCount(t *testing.T) {
	d := New(Meta{Now: fixedNow})
	subs, err := d.AddUnicodeTextPage([]string{"ok \U0001f600\t\x01"}, UnicodeTextOptions{}, nil)
	if err != nil {
		t.Fatal(err)
	}
	if subs != 3 {
		t.Fatalf("substitutions %d want 3", subs)
	}
}

// Direct writer callers get the same accounting GOEDIT does: each
// malformed UTF-8 byte is one counted '?' cell, a literal U+FFFD is a
// covered scalar drawn from its face, and the line width counts cells.
func TestUnicodeMalformedBytesAreCountedCells(t *testing.T) {
	faces := testUnicodeSource(t)
	opts := UnicodeTextOptions{Left: 32, Top: 32, LineAdvance: 12}
	var subs int
	src := document(t, func(d *Document) {
		var err error
		if subs, err = d.AddUnicodeTextPage([]string{"A\xffB\xfe\x80", "\x01\x7f"}, opts, faces); err != nil {
			t.Fatal(err)
		}
	})
	if subs != 5 {
		t.Fatalf("substitutions %d want 5", subs)
	}
	if bytes.Contains(src, []byte("/uniFFFD")) {
		t.Fatal("a malformed byte was drawn as the bundled U+FFFD glyph")
	}
	samePixels(t, render(t, src, 0), expectedText(t, []string{"A?B??", "??"}, TextOptions{Left: 32, Top: 32, LineAdvance: 12}))

	src = document(t, func(d *Document) {
		var err error
		if subs, err = d.AddUnicodeTextPage([]string{"A\uFFFDB"}, opts, faces); err != nil {
			t.Fatal(err)
		}
	})
	if subs != 0 || !bytes.Contains(src, []byte("/uniFFFD")) {
		t.Fatalf("literal U+FFFD: subs=%d named=%v", subs, bytes.Contains(src, []byte("/uniFFFD")))
	}

	if _, err := New(Meta{}).AddUnicodeTextPage([]string{strings.Repeat("\xff", PageWidth/unicodeCell)}, UnicodeTextOptions{}, nil); err != nil {
		t.Fatalf("a full row of malformed bytes: %v", err)
	}
	if _, err := New(Meta{}).AddUnicodeTextPage([]string{strings.Repeat("\xff", PageWidth/unicodeCell+1)}, UnicodeTextOptions{}, nil); !errors.Is(err, ErrPageTooLarge) {
		t.Fatalf("one malformed byte past the row: %v", err)
	}
}

// Marks whose coverage never reaches majority at the 8 px em keep their
// strongest pixels; a mask with no coverage stays blank; a glyph that
// reaches majority is thresholded exactly as before.
func TestUnicodeSubMajorityCoverage(t *testing.T) {
	faces := testUnicodeSource(t)
	for _, r := range []rune{0x3002, 0x061B} {
		g, ok := faces(r, unicodeEmPx)
		if !ok {
			t.Fatalf("%U not covered", r)
		}
		if len(maskRects(g)) == 0 {
			t.Fatalf("%U lost its coverage", r)
		}
		opts := UnicodeTextOptions{Left: 32, Top: 32, LineAdvance: 12}
		src := document(t, func(d *Document) {
			if subs, err := d.AddUnicodeTextPage([]string{string(r)}, opts, faces); err != nil || subs != 0 {
				t.Fatalf("%U: subs=%d err=%v", r, subs, err)
			}
		})
		p := render(t, src, 0)
		ink := 0
		for y := 24; y < 48; y++ {
			for x := 24; x < 48; x++ {
				if p.Pix[y*PageWidth+x] == 0xff000000 {
					ink++
				}
			}
		}
		if ink == 0 {
			t.Fatalf("%U rendered no ink", r)
		}
	}
	for _, g := range []UnicodeGlyph{{}, {Width: 3, Height: 1, Alpha: []byte{0, 0, 0}}} {
		if rects := maskRects(g); rects != nil {
			t.Fatalf("blank mask %+v drew %v", g, rects)
		}
	}
	if rects := maskRects(UnicodeGlyph{Width: 3, Height: 1, Alpha: []byte{200, 127, 128}}); len(rects) != 2 {
		t.Fatalf("majority threshold moved: %v", rects)
	}
	if rects := maskRects(UnicodeGlyph{Width: 3, Height: 1, Alpha: []byte{100, 49, 50}}); len(rects) != 2 {
		t.Fatalf("half-peak threshold: %v", rects)
	}
}

// A page refused for its content budget registers no glyph, so the next
// Bytes never carries an orphan font the reader would reject.
func TestUnicodeRefusedPageLeavesNoGlyph(t *testing.T) {
	d := New(Meta{Now: fixedNow})
	src := constSource(solidGlyph(2, 2))
	if _, err := d.AddUnicodeTextPage([]string{"\u4e00"}, UnicodeTextOptions{}, src); err != nil {
		t.Fatal(err)
	}
	decoded := d.decoded
	d.decoded = maxDecoded - 8
	if _, err := d.AddUnicodeTextPage([]string{"\u4e01\u4e02"}, UnicodeTextOptions{}, src); !errors.Is(err, ErrOutputBudget) {
		t.Fatalf("content budget: %v", err)
	}
	d.decoded = decoded
	if _, ok := d.uindex['\u4e01']; ok || len(d.uglyphs) != 1 {
		t.Fatalf("refused page left %d glyphs", len(d.uglyphs))
	}
	out, err := d.Bytes()
	if err != nil {
		t.Fatal(err)
	}
	render(t, out, 0)
}

func TestUnicodeGlyphBudget(t *testing.T) {
	d := New(Meta{Now: fixedNow})
	mask := UnicodeGlyph{Width: 1, Height: 1, BearingY: 1, Alpha: []byte{255}}
	source := func(r rune, px int) (UnicodeGlyph, bool) { return mask, true }
	d.uindex = make(map[rune]int)
	for i := 0; i < unicodeGlyphsMax; i++ {
		r := rune(0x1000 + i)
		d.uindex[r] = i
		d.uglyphs = append(d.uglyphs, unicodeGlyph{r: r, font: i / unicodeFontGlyphs, code: i % unicodeFontGlyphs, proc: []byte("8 0 0 0 0 0 d1")})
	}
	_, err := d.AddUnicodeTextPage([]string{"\U00010000"}, UnicodeTextOptions{}, source)
	if !errors.Is(err, ErrGlyphBudget) {
		t.Fatalf("glyph budget: %v", err)
	}
}

func authoredUnicodeFixture() []byte {
	faces := make([]*ttf.Face, 0, len(unicodeTestFontPaths))
	for _, path := range unicodeTestFontPaths {
		data, err := os.ReadFile(path)
		if err != nil {
			panic(err)
		}
		face, err := ttf.Parse(data)
		if err != nil {
			panic(err)
		}
		faces = append(faces, face)
	}
	source := func(r rune, px int) (UnicodeGlyph, bool) {
		for _, face := range faces {
			gid := face.GlyphIndex(r)
			if gid == 0 {
				continue
			}
			mask, _, err := face.Glyph(gid, px)
			if err != nil || mask == nil {
				return UnicodeGlyph{}, false
			}
			return UnicodeGlyph{Width: mask.Width, Height: mask.Height, BearingX: mask.BearingX, BearingY: mask.BearingY, Alpha: mask.Alpha}, true
		}
		return UnicodeGlyph{}, false
	}
	d := New(Meta{Title: "VirelaiOS pdfwrite unicode", Producer: "virelai pdfwrite", Now: fixedNow})
	if _, err := d.AddUnicodeTextPage([]string{unicodeTestLine}, UnicodeTextOptions{Left: 32, Top: 32, LineAdvance: 12}, source); err != nil {
		panic(err)
	}
	out, err := d.Bytes()
	if err != nil {
		panic(err)
	}
	return out
}

func TestCommittedUnicodeFixture(t *testing.T) {
	committed, err := os.ReadFile("testdata/unicode.pdf")
	if err != nil {
		t.Skip("testdata/unicode.pdf not yet authored")
	}
	if !bytes.Equal(committed, authoredUnicodeFixture()) {
		t.Fatal("testdata/unicode.pdf differs from authoredUnicodeFixture output")
	}
	render(t, committed, 0)
}

func TestAuthorUnicodeFixture(t *testing.T) {
	if os.Getenv("PDFWRITE_AUTHOR_FIXTURE") != "1" {
		return
	}
	if err := os.MkdirAll("testdata", 0755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join("testdata", "unicode.pdf"), authoredUnicodeFixture(), 0644); err != nil {
		t.Fatal(err)
	}
}

func TestUnicodeLineTooWideCountsRunes(t *testing.T) {
	if _, err := New(Meta{}).AddUnicodeTextPage([]string{strings.Repeat("あ", 200)}, UnicodeTextOptions{}, nil); !errors.Is(err, ErrPageTooLarge) {
		t.Fatalf("wide unicode line: %v", err)
	}
}
