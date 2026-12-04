package pdfwrite

// Reader admission (ADR 0040 A5.3). pdf.Render validates the whole
// document on every page call — every CharProc of every font each page
// names, every shown glyph of every page — and then renders the selected
// page; its contour count and work ledger are cumulative across both. A
// document whose glyph pages would exhaust either for any selected page is
// refused here with the same named refusals as the other budgets, so the
// writer never publishes a file the reader answers with SceneLimit or
// WorkLimit.
//
// Contours are exact: every CharProc rectangle is one `re`, so one
// contour, five normalized commands and four expanded edges. Holding
// contours to the reader's 1,024 therefore holds commands (5,120 of
// 8,192), edges (4,096 of 8,192) and paints (one per painted glyph, never
// more than its contours) to theirs.
//
// Work is a conservative linear bound over the reader's own operation
// counts: each CharProc execution copies and zeroes the reader's isolated
// content state three times, each shown glyph re-reads its font and scans
// its Differences and CharProcs, font validation scans them once per
// (glyph, code) pair, and each painted row on the selected page samples a
// full device row twice. The constants are upper bounds for the reader at
// this revision; TestReaderAdmissionContract renders a corpus through
// user/go/pdf and fails if any estimate falls below the reader's ledger.
//
// The bound holds only while the whole document sits in the reader's
// 64 KiB source window. Past it, every shown glyph's jump from content to
// font to CharProc and back can refill the window, which this bound does
// not price, so a larger glyph document is refused instead.
const (
	readerWindow = 65_536 // the reader's source window

	workDocument    = 120_000
	workDocByte     = 64
	workPage        = 100_000
	workContentByte = 128
	workBackground  = PageWidth * PageHeight * 4
	workFont        = 40_000
	workFontByte    = 3
	workLookupByte  = 4
	workExec        = 52_000
	workShow        = 3_000
	workRect        = 400
	workProcByte    = 12
	workRow         = 2 * 9 * PageWidth // zero 8 bytes plus normalize one coverage cell per pixel, preflight and replay
	workRowRect     = 96

	workRasterValidate = 64 // per sample, both validation decodes
	workRasterRender   = 32 // per sample, the selected page's decode
	workRasterPixel    = 12 // per device pixel the selected image covers
)

// glyphCost is one CharProc: its rectangles, the device rows its paint
// spans at one unit per pixel, and its stream bytes.
type glyphCost struct{ rects, rows, proc int }

// fontCost is one emitted Type 3 font: its glyphs in CharProcs order, the
// FirstChar..LastChar span, the font dictionary's bytes and the bytes of
// its Differences array and CharProcs dictionary.
type fontCost struct {
	glyphs       []glyphCost
	span         int
	body, lookup int
}

type shownGlyph struct {
	font, glyph int
	n           uint32
}

// pageCost is one page as the reader meets it: the fonts its resources
// name, the glyphs its content shows, its F1 scale, its decoded content
// bytes and its image samples.
type pageCost struct {
	fonts                   []int
	shown                   []shownGlyph
	scale, content, samples int
}

func (f *fontCost) exec(g glyphCost) int64 {
	return workExec + workRect*int64(g.rects) + workProcByte*int64(g.proc)
}

func (f *fontCost) show(g glyphCost) int64 {
	return f.exec(g) + workShow + workFontByte*int64(f.body) + workLookupByte*int64(f.lookup)
}

// validate is one page's validateFont pass over f.
func (f *fontCost) validate() (contours, work int64) {
	n := int64(len(f.glyphs))
	work = workFont + workFontByte*int64(f.body) + workLookupByte*int64(f.lookup)*n*int64(f.span+1)
	for _, g := range f.glyphs {
		contours += int64(g.rects)
		work += f.exec(g)
	}
	return contours, work
}

// cost is the page's share of the whole-document validation pass (vc, vw)
// and the extra cost of rendering it as the selected page (sc, sw).
func (p *pageCost) cost(fonts []fontCost) (vc, vw, sc, sw int64) {
	pass := workPage + workContentByte*int64(p.content)
	vw, sw = pass, pass+workBackground
	if p.samples > 0 {
		vw += workRasterValidate * int64(p.samples)
		sw += workRasterRender*int64(p.samples) + workRasterPixel*PageWidth*PageHeight
	}
	for _, f := range p.fonts {
		c, w := fonts[f].validate()
		vc += c
		vw += w
	}
	for _, s := range p.shown {
		f := &fonts[s.font]
		g := f.glyphs[s.glyph]
		n := int64(s.n)
		w := f.show(g)
		vc += n * int64(g.rects)
		sc += n * int64(g.rects)
		vw += n * w
		if g.rects > 0 {
			w += int64(g.rows*p.scale) * (workRow + workRowRect*int64(g.rects))
		}
		sw += n * w
	}
	return vc, vw, sc, sw
}

// pageExpansion is one page's validation and selected-render expanded
// stream bytes. Whole-document validation decodes every page content
// stream once, every image twice (once as a page resource and once when
// its page content executes the image), every CharProc of every font a
// page names once, and every shown glyph once per showing. Rendering the
// selected page decodes its content, image and shown glyphs once more.
// Raw streams count the same as Flate streams under ADR 0040 §5.
func pageExpansion(fonts []fontCost, p pageCost) (validation, selected int64) {
	validation, selected = int64(p.content), int64(p.content)
	if p.samples > 0 {
		validation += 2 * int64(p.samples)
		selected += int64(p.samples)
	}
	for _, fi := range p.fonts {
		for _, g := range fonts[fi].glyphs {
			validation += int64(g.proc)
		}
	}
	for _, shown := range p.shown {
		proc := int64(fonts[shown.font].glyphs[shown.glyph].proc)
		n := int64(shown.n)
		validation += n * proc
		selected += n * proc
	}
	return validation, selected
}

// expansionCost aggregates pageExpansion over the whole document.
func expansionCost(fonts []fontCost, pages []pageCost) (validation, worstSelected, worstSingle int64) {
	for _, p := range pages {
		v, s := pageExpansion(fonts, p)
		validation += v
		worstSelected = max(worstSelected, s)
		worstSingle = max(worstSingle, v+s)
	}
	return validation, worstSelected, worstSingle
}

// readerCost is the bound for rendering page sel of a size-byte document.
func readerCost(fonts []fontCost, pages []pageCost, size, sel int) (contours, work int64) {
	work = workDocument + workDocByte*int64(size)
	for i := range pages {
		vc, vw, sc, sw := pages[i].cost(fonts)
		contours += vc
		work += vw
		if i == sel {
			contours += sc
			work += sw
		}
	}
	return contours, work
}

// admit refuses a document unless every page renders within the reader's
// per-call expanded-stream budget; glyph pages must also fit their contour
// and work budgets. page_too_large names one page that cannot render even
// alone; output_over_budget names whole-document validation that leaves no
// selected page room, or a glyph document outside the reader's source
// window.
func admit(fonts []fontCost, pages []pageCost, size int) error {
	validation, worstSelected, worstSingle := expansionCost(fonts, pages)
	if worstSingle > maxDecoded {
		return ErrPageTooLarge
	}
	if validation+worstSelected > maxDecoded {
		return ErrOutputBudget
	}
	if len(fonts) == 0 {
		return nil
	}
	if size > readerWindow {
		return ErrOutputBudget
	}
	base := workDocument + workDocByte*int64(size)
	var contours, work, worstC, worstW int64
	for i := range pages {
		vc, vw, sc, sw := pages[i].cost(fonts)
		if vc+sc > maxContours || base+vw+sw > maxWork {
			return ErrPageTooLarge
		}
		contours += vc
		work += vw
		worstC = max(worstC, sc)
		worstW = max(worstW, sw)
	}
	if contours+worstC > maxContours || base+work+worstW > maxWork {
		return ErrOutputBudget
	}
	return nil
}
