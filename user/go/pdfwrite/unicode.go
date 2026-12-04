package pdfwrite

import (
	"errors"
	"strconv"
	"unicode/utf8"
)

// The Unicode text grid is deliberately the same fixed 8x8 cell grid the
// legacy bitmap writer emits. A glyph mask is rasterized at an 8 px em; one
// Type 3 glyph-space unit is one device pixel through FontMatrix 1/8 and a
// 6 pt text size. Keeping the grid fixed is what lets GOEDIT's export retain
// its columns without becoming a layout engine.
const (
	unicodeEmPx      = 8
	unicodeCell      = 8
	unicodeFontsMax  = 15 // plus the legacy F1 font: the reader's 16/page bound
	unicodeGlyphsMax = unicodeFontsMax * 256
)

var ErrGlyphBudget = errors.New("pdfwrite: glyph_budget")

// UnicodeGlyph is one caller-rasterized glyph coverage mask. The geometry is
// the geometry of virelai/ttf.Mask, duplicated here so pdfwrite does not drag
// the font package (or its init-time tables) into every existing pdfwrite
// caller. Alpha is row-major Width*Height coverage; BearingX is the left edge
// relative to the pen and BearingY is the top edge above the baseline.
type UnicodeGlyph struct {
	Width, Height      int
	BearingX, BearingY int
	Alpha              []byte
}

// UnicodeSource resolves one rune to its raster at px. false means no bundled
// face covers the rune (or the face cannot rasterize it); the writer then uses
// the same counted '?' substitution the legacy bitmap path uses.
type UnicodeSource func(r rune, px int) (UnicodeGlyph, bool)

// UnicodeTextOptions places fixed 8 px cells on a page. Left and Top are the
// first cell's top-left origin in 96-dpi device pixels; LineAdvance is the
// distance between rows and defaults to the cell height.
type UnicodeTextOptions struct {
	Left        int
	Top         int
	LineAdvance int
}

type unicodeGlyph struct {
	r        rune
	font     int
	code     int
	proc     []byte
	box      [4]int
	rects    int
	nonempty bool
}

func validUnicodeGlyph(g UnicodeGlyph) bool {
	if g.Width < 0 || g.Height < 0 || g.Width > 64 || g.Height > 64 {
		return false
	}
	if g.Width == 0 || g.Height == 0 {
		return len(g.Alpha) == 0
	}
	return len(g.Alpha) >= g.Width*g.Height
}

// unicodeName is the extraction-carrying glyph name: uniXXXX inside the BMP,
// uXXXXXX for supplementary code points (the Adobe glyph-name convention the
// ADR amendment admits, never a ToUnicode map).
func unicodeName(r rune) []byte {
	const digits = "0123456789ABCDEF"
	if r >= 0 && r <= 0xffff {
		return []byte{'u', 'n', 'i', digits[r>>12&15], digits[r>>8&15], digits[r>>4&15], digits[r&15]}
	}
	return []byte{'u', digits[r>>20&15], digits[r>>16&15], digits[r>>12&15], digits[r>>8&15], digits[r>>4&15], digits[r&15]}
}

// maskRects converts an 8-bit coverage mask to filled pixel rectangles at the
// majority-coverage threshold. Rectangles are greedy maximal rectangles, the
// same space-saving shape the bitmap font's converter uses; output order is
// deterministic because the scan order is deterministic.
func maskRects(g UnicodeGlyph) [][4]int {
	w, h := g.Width, g.Height
	if w == 0 || h == 0 || len(g.Alpha) < w*h {
		return nil
	}
	bits := make([]bool, w*h)
	any := false
	for i, a := range g.Alpha[:w*h] {
		if a >= 128 {
			bits[i] = true
			any = true
		}
	}
	if !any {
		return nil
	}
	var rects [][4]int
	for {
		best, area := [4]int{}, 0
		for y0 := 0; y0 < h; y0++ {
			for x0 := 0; x0 < w; x0++ {
				if !bits[y0*w+x0] {
					continue
				}
				for rw := 1; x0+rw <= w; rw++ {
					for rh := 1; y0+rh <= h; rh++ {
						ok := true
						for y := y0; y < y0+rh && ok; y++ {
							for x := x0; x < x0+rw; x++ {
								if !bits[y*w+x] {
									ok = false
									break
								}
							}
						}
						if ok && rw*rh > area {
							best, area = [4]int{x0, y0, rw, rh}, rw*rh
						}
					}
				}
			}
		}
		if area == 0 {
			return rects
		}
		x0, y0, rw, rh := best[0], best[1], best[2], best[3]
		for y := y0; y < y0+rh; y++ {
			for x := x0; x < x0+rw; x++ {
				bits[y*w+x] = false
			}
		}
		rects = append(rects, best)
	}
}

// unicodeProc authors one Type 3 CharProc. wx is the fixed cell width; bbox
// and the rectangle coordinates are integer device-pixel units with the pen
// baseline as y=0. Mask row zero is the top row, so its PDF y coordinate is
// BearingY-row-1.
func unicodeProc(g UnicodeGlyph) ([]byte, [4]int, int, bool) {
	rects := maskRects(g)
	if len(rects) == 0 {
		return []byte("8 0 0 0 0 0 d1"), [4]int{}, 0, false
	}
	minx, miny := 1<<30, 1<<30
	maxx, maxy := -1<<30, -1<<30
	type outRect struct{ x, y, w, h int }
	out := make([]outRect, 0, len(rects))
	for _, r := range rects {
		x0 := g.BearingX + r[0]
		x1 := g.BearingX + r[0] + r[2]
		y1 := g.BearingY - r[1]
		y0 := g.BearingY - r[1] - r[3]
		if x0 < minx {
			minx = x0
		}
		if y0 < miny {
			miny = y0
		}
		if x1 > maxx {
			maxx = x1
		}
		if y1 > maxy {
			maxy = y1
		}
		out = append(out, outRect{x0, y0, r[2], r[3]})
	}
	b := []byte("8 0 ")
	b = strconv.AppendInt(b, int64(minx), 10)
	b = append(b, ' ')
	b = strconv.AppendInt(b, int64(miny), 10)
	b = append(b, ' ')
	b = strconv.AppendInt(b, int64(maxx), 10)
	b = append(b, ' ')
	b = strconv.AppendInt(b, int64(maxy), 10)
	b = append(b, " d1"...)
	for _, r := range out {
		for _, v := range []int{r.x, r.y, r.w, r.h} {
			b = append(b, ' ')
			b = strconv.AppendInt(b, int64(v), 10)
		}
		b = append(b, " re"...)
	}
	b = append(b, " f"...)
	return b, [4]int{minx, miny, maxx, maxy}, len(out), true
}

// AddUnicodeTextPage appends a page of fixed-cell text whose non-ASCII runes
// are drawn from caller-supplied TrueType raster glyphs. Printable ASCII stays
// in the legacy font8x8 Type 3 font, so mixed lines keep GOEDIT's grid and a
// rune no source covers becomes one counted '?' cell. Distinct covered runes
// are subset per document into up to unicodeFontsMax 256-code Type 3 fonts;
// crossing that hard document bound is ErrGlyphBudget, never a silent font
// substitution.
func (d *Document) AddUnicodeTextPage(lines []string, opts UnicodeTextOptions, source UnicodeSource) (int, error) {
	if len(d.pages) >= maxPages {
		return 0, ErrTooManyPages
	}
	advance := opts.LineAdvance
	if advance == 0 {
		advance = unicodeCell
	}
	if advance < 1 || advance > PageHeight || opts.Left < 0 || opts.Left > PageWidth ||
		opts.Top < 0 || opts.Top > PageHeight || opts.Top > PageHeight-unicodeCell {
		return 0, ErrPageTooLarge
	}
	if len(lines) > 0 && len(lines)-1 > (PageHeight-unicodeCell-opts.Top)/advance {
		return 0, ErrPageTooLarge
	}
	for _, line := range lines {
		if int64(utf8.RuneCountInString(line))*unicodeCell > int64(PageWidth-opts.Left) {
			return 0, ErrPageTooLarge
		}
	}

	if d.uindex == nil {
		d.uindex = make(map[rune]int)
	}
	newMasks := make(map[rune]UnicodeGlyph)
	var newOrder []rune
	uncovered := make(map[rune]bool)
	for _, line := range lines {
		for _, r := range line {
			if r >= 0x20 && r <= 0x7e {
				continue
			}
			if r < 0x20 || r == 0x7f {
				uncovered[r] = true
				continue
			}
			if _, ok := d.uindex[r]; ok {
				continue
			}
			if _, ok := newMasks[r]; ok {
				continue
			}
			if uncovered[r] {
				continue
			}
			var g UnicodeGlyph
			ok := false
			if source != nil {
				g, ok = source(r, unicodeEmPx)
			}
			if !ok || !validUnicodeGlyph(g) {
				uncovered[r] = true
				continue
			}
			newMasks[r] = g
			newOrder = append(newOrder, r)
		}
	}
	if len(d.uglyphs)+len(newOrder) > unicodeGlyphsMax {
		return 0, ErrGlyphBudget
	}
	for _, r := range newOrder {
		g := newMasks[r]
		proc, box, rects, nonempty := unicodeProc(g)
		i := len(d.uglyphs)
		d.uindex[r] = i
		d.uglyphs = append(d.uglyphs, unicodeGlyph{
			r: r, font: i / 256, code: i % 256,
			proc: proc, box: box, rects: rects, nonempty: nonempty,
		})
	}

	subs := 0
	var p page
	p.ucounts = make(map[int]uint32)
	var content []byte
	content = append(content, "BT "...)
	content = quarter(content, 3*int64(advance))
	content = append(content, " TL 1 0 0 1 "...)
	content = quarter(content, 3*int64(opts.Left))
	content = append(content, ' ')
	content = quarter(content, 4*letterPtH-3*int64(opts.Top)-24)
	content = append(content, " Tm"...)

	type segKind struct {
		unicode bool
		font    int
	}
	open := false
	cur := segKind{}
	var hexbuf []byte
	closeSeg := func() {
		if open {
			content = append(content, hexbuf...)
			content = append(content, "> Tj"...)
			hexbuf = hexbuf[:0]
			open = false
		}
	}
	startSeg := func(k segKind) {
		if open && cur == k {
			return
		}
		closeSeg()
		content = append(content, ' ')
		if k.unicode {
			content = append(content, "/U"...)
			content = strconv.AppendInt(content, int64(k.font), 10)
			content = append(content, " 6 Tf <"...)
		} else {
			content = append(content, "/F1 "...)
			content = quarter(content, 3)
			content = append(content, " Tf <"...)
		}
		cur = k
		open = true
	}
	putHex := func(b byte) {
		const digits = "0123456789abcdef"
		hexbuf = append(hexbuf, digits[b>>4], digits[b&15])
	}

	for i, line := range lines {
		if i > 0 {
			closeSeg()
			content = append(content, " T*"...)
		}
		for _, r := range line {
			if r >= 0x20 && r <= 0x7e {
				startSeg(segKind{})
				putHex(byte(r))
				p.counts[r]++
				p.font = true
				continue
			}
			idx, ok := d.uindex[r]
			if !ok || r < 0x20 || r == 0x7f {
				startSeg(segKind{})
				putHex('?')
				p.counts['?']++
				p.font = true
				subs++
				continue
			}
			ug := &d.uglyphs[idx]
			startSeg(segKind{unicode: true, font: ug.font})
			putHex(byte(ug.code))
			p.ucounts[idx]++
			p.ufonts[ug.font] = true
		}
	}
	closeSeg()
	content = append(content, " ET"...)
	if len(lines) == 0 {
		content = nil
	}
	if 2*int64(len(content)) > maxDecoded-d.decoded {
		return 0, ErrOutputBudget
	}
	d.decoded += 2 * int64(len(content))
	p.content = content
	d.pages = append(d.pages, p)
	return subs, nil
}
