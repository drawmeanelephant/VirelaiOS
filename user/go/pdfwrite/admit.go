package pdfwrite

import "virelai/vector"

// Reader admission (ADR 0040 A5.3). pdf.Render validates the whole
// document on every page call — every CharProc of every font each page
// names, every shown glyph of every page — and then renders the selected
// page; its contour count and work ledger are cumulative across both. A
// document that would exhaust either for any selected page is refused here
// with the same named refusals as the other budgets, so the writer never
// publishes a file the reader answers with SceneLimit or WorkLimit.
//
// Contours are exact: every CharProc rectangle is one `re`, so one
// contour, five normalized commands and four expanded edges. Holding
// contours to the reader's 1,024 therefore holds commands (5,120 of
// 8,192), edges (4,096 of 8,192) and paints (one per painted glyph, never
// more than its contours) to theirs.
//
// Work is a conservative bound over the reader's own operation counts:
// each CharProc execution copies and zeroes the reader's isolated content
// state three times, each emitted Tj segment re-reads its selected font and
// each Tf re-walks the page font resources, each shown glyph scans its
// Differences and CharProcs, and font validation scans them once per
// (glyph, code) pair. Segment and selection counts therefore come from the
// writer's emitted content, not from glyph frequencies. Vector work is
// accounted with the rasterizer's own
// arithmetic for these rectangle-only paints: validation, both expansion
// passes, both sampling passes, row zeroing/normalization, edge tests,
// crossings, heapsort, winding, spans, coverage and blending. The writer's
// cell geometry keeps every coordinate integral, so the scaled ASCII cost is
// exact; clipping of extreme-bearing Unicode masks can only lower the cost,
// making that side conservative. The constants are upper bounds for the
// non-vector reader work at this revision; TestReaderAdmissionContract
// renders a corpus through user/go/pdf and fails if any estimate falls
// below the reader's ledger.
//
// Raster image decode work is priced from the compressed stream the writer
// actually emits. The fixed-Huffman decoder spends at most one Huffman step
// per compressed bit, so 16 operations per compressed byte cover input bits
// and symbol walks; one more covers the examine of each compressed byte.
// Each expanded sample costs five more operations in the worst case:
// decode-byte accounting, the decoder window write, Adler-32, the image row
// copy, and the examine of a backreference-produced byte. Compressed blank
// rasters therefore stay cheap, while incompressible rasters carry the decode
// cost that previously bypassed admission.
//
// Source-window reloads are not proportional to compressed length. The
// reader scans each stream object to endstream, rescans its dictionary,
// resets to the stream start, and decodes; multi-page raster documents also
// jump between those streams and the small page objects near the start of
// the file. For a fontless document outside the window, admit therefore
// replays the writer's deterministic object order through a window-cost
// model and prices every fill at the reader's charged copy+read+IO work.
// Glyph work is bounded only while the whole document sits in the reader's
// 64 KiB source window. Past it, every shown glyph's jump from content to
// font to CharProc and back can refill the window, which this bound does not
// price, so a larger glyph document is refused instead.
const (
	readerWindow = 65_536 // the reader's source window

	workDocument    = 120_000
	workDocByte     = 64
	workPage        = 100_000
	workContentByte = 32
	workBackground  = PageWidth * PageHeight * 4
	workLookupByte  = 4
	workExec        = 49_800
	workShow        = 500

	workShowFontByte         = 68
	workShowASCII            = 12_280
	workShowASCIIGlyph       = 1_205
	workShowASCIISpan        = 174
	workShowUnicode          = 12_700
	workShowUnicodeGlyph     = 1_220
	workFontSelect           = 600
	workFontSelectExtraEntry = 200
	workRect                 = 400
	workProcByte             = 12

	workRasterCompressedByte = 17    // input bits, Huffman steps and compressed-byte examines
	workRasterDecodeSample   = 5     // decode/copy/checksum/image-row work per expanded sample
	workRasterDecodeFixed    = 5_000 // fixed tables and decoder open/close work per decode
	workRasterPixel          = 12    // per device pixel the selected image covers
)

// rectCost is one emitted rectangle in glyph space. Uniform translation does
// not change raster work; x/y order and w/h do.
type rectCost struct{ x, y, w, h int }

// glyphCost is one CharProc: its rectangle count, stream bytes, and
// rectangle geometry for vector accounting.
type glyphCost struct {
	rects, proc int
	shape       []rectCost
}

// fontCost is one emitted Type 3 font: its glyphs in CharProcs order, the
// FirstChar..LastChar span, the font dictionary's bytes and the bytes of
// its Differences array and CharProcs dictionary.
type fontCost struct {
	glyphs       []glyphCost
	span         int
	body, lookup int
	unicode      bool
}

type shownGlyph struct {
	font, glyph int
	n           uint32
}

// objectSpan is the physical layout of one writer-emitted indirect object.
// streamStart/streamEnd are zero for non-stream objects.
type objectSpan struct {
	start, end, dict       int
	streamStart, streamEnd int
}

// documentLayout is the deterministic object layout the reader scans. The
// slice is indexed by object number; element zero is unused.
type documentLayout struct {
	size, xref int
	objects    []objectSpan
}

// pageCost is one page as the reader meets it: the fonts its resources
// name, the glyphs its content shows, its F1 scale, its decoded content
// bytes, and its image samples and compressed image stream bytes. The
// object numbers and layout let admission replay fontless raster source
// window movement; layout is shared by every page of one document.
type pageCost struct {
	fonts                               []int
	shown                               []shownGlyph
	segments, selects                   [16]uint32
	scale, content, samples, compressed int
	pageObject, contentObject           int
	imageObject                         int
	layout                              documentLayout
}

// rectCosts preserves rectangle geometry in the same order the CharProc
// emits it; vector heapsort work depends on that order.
func rectCosts(rects [][4]int) []rectCost {
	out := make([]rectCost, len(rects))
	for i, r := range rects {
		out[i] = rectCost{r[0], r[1], r[2], r[3]}
	}
	return out
}

// vectorOutlineCost is one empty-clip Rasterize over one nonempty
// rectangle-only CharProc: scene validation plus the dry and replay
// expansion passes. Sampling is skipped for an empty clip.
func vectorOutlineCost(rects int) int64 {
	if rects == 0 {
		return 0
	}
	r := int64(rects)
	// Validation: one paint, 5R commands and 4R transformed points.
	// Each expansion: 4R transformed points, 4R emitted rectangle edges and
	// one paint-plan write. Rasterize performs expansion twice.
	return 1 + 9*r + 2*(1+8*r)
}

// vectorValidationCost is the exact cost of executing one nonempty
// rectangle-only CharProc in whole-document validation. The PDF engine first
// admits every batch through Rasterize with empty clips and then replays it
// through Rasterize with the batch's real (also empty) clips.
func vectorValidationCost(rects int) int64 {
	return 2 * vectorOutlineCost(rects)
}

type crossingCost struct{ x, dir int }

// sortCrossingsCost applies vector's in-place heapsort to the same crossing
// sequence and returns its exact comparison/move charge. The input is
// mutated just as the rasterizer's crossing slice is.
func sortCrossingsCost(a []crossingCost) int64 {
	var cost int64
	sift := func(root, end int) {
		for root*2+1 < end {
			child := root*2 + 1
			if child+1 < end {
				cost++
				if a[child].x < a[child+1].x {
					child++
				}
			}
			cost++
			if a[root].x >= a[child].x {
				break
			}
			cost += 3
			a[root], a[child] = a[child], a[root]
			root = child
		}
	}
	for i := len(a)/2 - 1; i >= 0; i-- {
		sift(i, len(a))
	}
	for end := len(a) - 1; end > 0; end-- {
		cost += 3
		a[0], a[end] = a[end], a[0]
		sift(0, end)
	}
	return cost
}

// fillSpans walks sorted crossings with the rasterizer's nonzero winding
// rule. It returns the number of addSpan calls and their unclipped integral
// pixel coverage. Clipping can only reduce coverage, so the unclipped value
// is a safe upper bound for extreme-bearing Unicode glyphs.
func fillSpans(a []crossingCost) (spans, cover int64) {
	wind := int64(0)
	for k := 0; k < len(a); {
		x := a[k].x
		for k < len(a) && a[k].x == x {
			wind += int64(a[k].dir)
			k++
		}
		if wind != 0 && k < len(a) {
			spans++
			if width := int64(a[k].x - x); width > 0 {
				cover += width
			}
		}
	}
	return spans, cover
}

// vectorSampleCost is one sampling pass over one scaled rectangle paint with
// a nonempty full-page clip. Writer geometry is integral, so every device
// row inside a rectangle activates all four subpixel rows. Horizontal or
// vertical clipping of Unicode bearing overflow is not credited; that keeps
// the result conservative while ASCII cells, which always lie on the page,
// are exact.
func vectorSampleCost(shape []rectCost, scale int) int64 {
	if len(shape) == 0 {
		return 0
	}
	scaled := make([]rectCost, len(shape))
	miny, maxy := 1<<30, -1<<30
	for i, r := range shape {
		scaled[i] = rectCost{r.x * scale, r.y * scale, r.w * scale, r.h * scale}
		miny = min(miny, scaled[i].y)
		maxy = max(maxy, scaled[i].y+scaled[i].h)
	}
	edges := int64(4 * len(shape))
	cost := edges // the low/high scan touches every edge once
	for y := miny; y < maxy; y++ {
		cost += int64(PageWidth * 8) // zero the coverage row
		crossings := make([]crossingCost, 0, 2*len(scaled))
		for _, r := range scaled {
			if r.y <= y && y < r.y+r.h {
				// re emits the right vertical edge before the left one.
				crossings = append(crossings,
					crossingCost{x: r.x + r.w, dir: -1},
					crossingCost{x: r.x, dir: 1})
			}
		}
		n := int64(len(crossings))
		sortCost := sortCrossingsCost(crossings)
		spans, cover := fillSpans(crossings)
		subrow := edges + n + sortCost + n + spans + cover
		cost += 4 * subrow
		cost += int64(PageWidth) // normalize the accumulated row
		cost += cover            // integral rectangles blend every covered pixel
	}
	return cost
}

// vectorSelectedCost is the empty-clip admission call plus the real-clip
// call (validation and both sampling passes) for one shown glyph on the
// selected page.
func vectorSelectedCost(shape []rectCost, scale int) int64 {
	if len(shape) == 0 {
		return 0
	}
	return vectorValidationCost(len(shape)) + 2*vectorSampleCost(shape, scale)
}

func (f *fontCost) exec(g glyphCost) int64 {
	return workExec + workRect*int64(g.rects) + workProcByte*int64(g.proc)
}

func (f *fontCost) parse() int64 {
	n := int64(len(f.glyphs))
	structural := workShowUnicode + workShowUnicodeGlyph*n
	if !f.unicode {
		structural = workShowASCII + workShowASCIIGlyph*n + workShowASCIISpan*int64(f.span)
	}
	return max(workShowFontByte*int64(f.body), structural)
}

func (f *fontCost) show(g glyphCost) int64 {
	return f.exec(g) + workShow + workLookupByte*int64(f.lookup)
}

// validate is one page's validateFont pass over f.
func (f *fontCost) validate() (contours, work, vectorWork int64) {
	n := int64(len(f.glyphs))
	work = f.parse() + workLookupByte*int64(f.lookup)*n*int64(f.span+1)
	for _, g := range f.glyphs {
		contours += int64(g.rects)
		v := vectorValidationCost(g.rects)
		vectorWork += v
		work += f.exec(g) + v
	}
	return contours, work, vectorWork
}

// rasterDecodeCost is one complete decode of one writer-emitted image
// stream, excluding source-window fills. The compressed-byte term is
// deliberately in units of the stream length rather than the expanded
// length: a compressible blank image avoids Huffman work proportional to
// its pixels, while an incompressible image cannot evade it.
func rasterDecodeCost(samples, compressed int) int64 {
	return workRasterDecodeFixed + workRasterCompressedByte*int64(compressed) + workRasterDecodeSample*int64(samples)
}

// cost is the page's share of the whole-document validation pass (vc, vw)
// and the extra cost of rendering it as the selected page (sc, sw). vv and
// sv are the vector-budget shares inside vw and sw.
func (p *pageCost) cost(fonts []fontCost) (vc, vw, sc, sw, vv, sv int64) {
	pass := workPage + workContentByte*int64(p.content)
	vw, sw = pass, pass+workBackground
	if p.samples > 0 {
		decode := rasterDecodeCost(p.samples, p.compressed)
		vw += 2 * decode
		sw += decode + workRasterPixel*PageWidth*PageHeight
	}
	for _, f := range p.fonts {
		c, w, v := fonts[f].validate()
		vc += c
		vw += w
		vv += v
	}
	for fi, count := range p.segments {
		if count == 0 {
			continue
		}
		w := int64(count) * fonts[fi].parse()
		vw += w
		sw += w
	}
	selectWork := int64(workFontSelect)
	if len(p.fonts) > 1 {
		selectWork += workFontSelectExtraEntry * int64(len(p.fonts)-1)
	}
	for _, count := range p.selects {
		if count == 0 {
			continue
		}
		w := int64(count) * selectWork
		vw += w
		sw += w
	}
	for _, s := range p.shown {
		f := &fonts[s.font]
		g := f.glyphs[s.glyph]
		n := int64(s.n)
		w := f.show(g)
		validateVector := vectorValidationCost(g.rects)
		selectedVector := vectorSelectedCost(g.shape, p.scale)
		vc += n * int64(g.rects)
		sc += n * int64(g.rects)
		vw += n * (w + validateVector)
		sw += n * (w + selectedVector)
		vv += n * validateVector
		sv += n * selectedVector
	}
	return vc, vw, sc, sw, vv, sv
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

// windowSim replays the reader's single 64 KiB source window. cost is
// work, not ReadBytes: a forward fill's overlap copy plus newly read bytes
// always totals the window length (or the EOF-shortened length), and each
// source read also charges one IO operation.
type windowSim struct {
	size, winStart, winN int
	cost                 int64
}

func (w *windowSim) access(pos int) {
	if pos < 0 || pos >= w.size {
		return
	}
	if w.winStart <= pos && pos < w.winStart+w.winN {
		return
	}
	start, kept := pos, 0
	if w.winStart >= 0 && pos >= w.winStart+w.winN {
		start = max(w.winStart, pos-readerWindow/2)
		kept = max(0, w.winStart+w.winN-start)
	}
	n := min(readerWindow, w.size-start)
	if n <= kept {
		return
	}
	w.cost += int64(n + 1)
	w.winStart, w.winN = start, n
}

// scan is a contiguous forward scan. It advances window-by-window rather
// than byte-by-byte; bytes inside the current window cannot change the
// window state.
func (w *windowSim) scan(start, end int) {
	for pos := start; pos < end; {
		w.access(pos)
		if w.winStart <= pos && pos < w.winStart+w.winN {
			pos = min(end, w.winStart+w.winN)
		} else {
			pos++
		}
	}
}

func (w *windowSim) object(layout documentLayout, n int) {
	if n <= 0 || n >= len(layout.objects) {
		return
	}
	o := layout.objects[n]
	if o.streamStart == 0 {
		w.scan(o.start, o.end)
		return
	}
	w.scan(o.start, o.streamStart)
	w.scan(o.streamEnd, o.end)
}

func (w *windowSim) objectDict(layout documentLayout, n int) {
	w.object(layout, n)
	if n <= 0 || n >= len(layout.objects) {
		return
	}
	o := layout.objects[n]
	end := o.end
	if o.streamStart != 0 {
		end = o.streamStart
	}
	w.scan(o.dict, end)
}

// streamDecode replays the object scan, dictionary rescans, decoder reset
// and compressed-byte pass shared by content and image streams. When an
// image interrupts a content stream, the remaining compressed content is
// scanned only after the interruption, preserving the reload that a purely
// sequential model would miss.
func (w *windowSim) streamDecode(layout documentLayout, n int, interruption func()) {
	if n <= 0 || n >= len(layout.objects) {
		return
	}
	o := layout.objects[n]
	w.object(layout, n)
	w.scan(o.dict, o.streamStart)
	w.object(layout, n)
	w.scan(o.dict, o.streamStart)
	if interruption == nil {
		w.scan(o.streamStart, o.streamEnd)
		return
	}
	mid := max(o.streamStart, o.streamEnd-8)
	w.scan(o.streamStart, mid)
	interruption()
	w.scan(mid, o.streamEnd)
}

// rasterWindowCost replays the reader's source-window movement for a
// fontless writer document. The order mirrors Render: physical object
// validation, graph traversal, page-tree resource image validation, then
// whole-document page validation followed by the selected page. Stream
// objects are scanned to endstream without scanning their payload; only
// decoder passes scan compressed bytes.
func rasterWindowCost(pages []pageCost, size, sel int) int64 {
	if size <= readerWindow || len(pages) == 0 {
		return 0
	}
	layout := pages[0].layout
	if layout.size != size || len(layout.objects) == 0 {
		return 0
	}
	w := windowSim{size: size, winStart: -1}
	// Header, final xref/trailer probe, and return to the first object.
	w.scan(0, 9)
	w.scan(max(0, size-32), size)
	w.scan(layout.xref, size)
	if len(layout.objects) > 1 {
		w.scan(8, layout.objects[1].start)
	}
	// structure() validates every object physically in xref order.
	for n := 1; n < len(layout.objects); n++ {
		w.objectDict(layout, n)
	}
	// graph(root) follows the writer's reference order: catalog, pages node,
	// then each page with its content stream before its image.
	w.objectDict(layout, 1)
	w.objectDict(layout, 2)
	for _, p := range pages {
		w.objectDict(layout, p.pageObject)
		w.objectDict(layout, p.contentObject)
		w.objectDict(layout, p.imageObject)
	}
	// The semantic catalog/page-tree pass validates every image resource.
	w.objectDict(layout, 1)
	w.objectDict(layout, 2)
	for _, p := range pages {
		w.objectDict(layout, p.pageObject)
		if p.imageObject != 0 {
			w.streamDecode(layout, p.imageObject, nil)
		}
	}
	// Info is the final object in writer output. It is small, but scanning
	// it preserves the window state before whole-document validation.
	w.objectDict(layout, len(layout.objects)-1)
	render := func(p pageCost) {
		w.objectDict(layout, p.pageObject)
		if p.contentObject == 0 {
			return
		}
		if p.imageObject == 0 {
			w.streamDecode(layout, p.contentObject, nil)
			return
		}
		w.streamDecode(layout, p.contentObject, func() {
			w.objectDict(layout, p.pageObject)
			w.streamDecode(layout, p.imageObject, nil)
		})
	}
	for _, p := range pages {
		render(p)
	}
	if sel >= 0 && sel < len(pages) {
		render(pages[sel])
	}
	return w.cost
}

// documentWork bounds syntax/object work outside stream payload decoding.
// Stream bytes are not scanned as document syntax, so the linear term need
// only cover documents inside the source window; larger raster documents
// have the same bounded object syntax plus separately priced sequential
// stream reads.
func documentWork(size int) int64 {
	return workDocument + workDocByte*int64(min(size, readerWindow))
}

// readerCost is the bound for rendering page sel of a size-byte document.
func readerCost(fonts []fontCost, pages []pageCost, size, sel int) (contours, work, vectorWork int64) {
	work = documentWork(size)
	for i := range pages {
		vc, vw, sc, sw, vv, sv := pages[i].cost(fonts)
		contours += vc
		work += vw
		vectorWork += vv
		if i == sel {
			contours += sc
			work += sw
			vectorWork += sv
		}
	}
	if len(fonts) == 0 {
		work += rasterWindowCost(pages, size, sel)
	}
	return contours, work, vectorWork
}

// admit refuses a document unless every page renders within the reader's
// per-call expanded-stream, contour and work budgets. page_too_large names
// one page that cannot render even alone; output_over_budget names
// whole-document validation that leaves no selected page room, or a glyph
// document outside the reader's source window.
func admit(fonts []fontCost, pages []pageCost, size int) error {
	validation, worstSelected, worstSingle := expansionCost(fonts, pages)
	if worstSingle > maxDecoded {
		return ErrPageTooLarge
	}
	if validation+worstSelected > maxDecoded {
		return ErrOutputBudget
	}
	if len(fonts) != 0 && size > readerWindow {
		return ErrOutputBudget
	}
	base := documentWork(size)
	window := make([]int64, len(pages))
	if len(fonts) == 0 {
		for i := range pages {
			window[i] = rasterWindowCost(pages, size, i)
		}
	}
	var contours, work, worstC, worstW, vectorWork, worstV, worstWindow int64
	for i := range pages {
		vc, vw, sc, sw, vv, sv := pages[i].cost(fonts)
		if vc+sc > maxContours || base+vw+sw+window[i] > maxWork || vv+sv > int64(vector.MaxWork) {
			return ErrPageTooLarge
		}
		contours += vc
		work += vw
		worstC = max(worstC, sc)
		worstW = max(worstW, sw)
		worstWindow = max(worstWindow, window[i])
		vectorWork += vv
		worstV = max(worstV, sv)
	}
	if contours+worstC > maxContours || base+work+worstW+worstWindow > maxWork || vectorWork+worstV > int64(vector.MaxWork) {
		return ErrOutputBudget
	}
	return nil
}
