// select.go is the pure text-selection geometry half of GOREADER: extracted
// glyph bands become line spans, canvas points become page points, page
// points become caret offsets, and night mode inverts a display copy. No
// kernel or window state lives here, so the host tests pin the geometry
// exactly.
package main

// textSpan is one visual line fragment of extracted text: byte range in
// page text plus its band in 96 dpi page pixels.
type textSpan struct {
	start, end int
	rect       hitRect
}

// textSpans groups glyph bands into visual line fragments in extraction
// (reading) order. Adjacent glyphs on one band merge across the small gaps
// the Type3 pen leaves; a new line or a large jump starts a new span.
func textSpans(glyphs []glyphPos) []textSpan {
	var out []textSpan
	for _, g := range glyphs {
		r := hitRect{int(g.x0), int(g.y0), int(g.x1), int(g.y1)}
		if r.X1 <= r.X0 {
			r.X1 = r.X0 + 1
		}
		if r.Y1 <= r.Y0 {
			r.Y1 = r.Y0 + 1
		}
		if n := len(out); n > 0 {
			prev := &out[n-1]
			gap := r.X0 - prev.rect.X1
			if r.Y0 <= prev.rect.Y1 && r.Y1 >= prev.rect.Y0 && gap >= -2 && gap <= 8 {
				if r.X1 > prev.rect.X1 {
					prev.rect.X1 = r.X1
				}
				if r.Y0 < prev.rect.Y0 {
					prev.rect.Y0 = r.Y0
				}
				if r.Y1 > prev.rect.Y1 {
					prev.rect.Y1 = r.Y1
				}
				if g.off+glyphLen(g) > prev.end {
					prev.end = g.off + glyphLen(g)
				}
				if g.off < prev.start {
					prev.start = g.off
				}
				continue
			}
		}
		out = append(out, textSpan{start: g.off, end: g.off + glyphLen(g), rect: r})
	}
	return out
}

// caretOffsetAt maps a page-pixel point to the nearest insertion offset in
// the extracted byte text. The page's visual text spans are the geometry
// table: vertical distance picks the nearest span row first, horizontal
// distance breaks same-row ties, and the nearest glyph midpoint inside that
// span decides whether the caret sits before or after it. false means the
// page has no usable positions.
func caretOffsetAt(pt pageText, x, y int) (int, bool) {
	spans := pt.spans
	if len(spans) == 0 {
		return 0, false
	}
	best := spans[0]
	bestDY, bestDX := 1<<30, 1<<30
	for _, sp := range spans {
		dy := 0
		if y < sp.rect.Y0 {
			dy = sp.rect.Y0 - y
		} else if y > sp.rect.Y1 {
			dy = y - sp.rect.Y1
		}
		dx := 0
		if x < sp.rect.X0 {
			dx = sp.rect.X0 - x
		} else if x > sp.rect.X1 {
			dx = x - sp.rect.X1
		}
		if dy < bestDY || (dy == bestDY && dx < bestDX) {
			bestDY, bestDX = dy, dx
			best = sp
		}
	}
	var bestG glyphPos
	bestDX = 1 << 30
	found := false
	for _, g := range pt.glyphs {
		if g.off < best.start || g.off >= best.end {
			continue
		}
		x0, x1 := int(g.x0), int(g.x1)
		dx := 0
		if x < x0 {
			dx = x0 - x
		} else if x > x1 {
			dx = x - x1
		}
		if !found || dx < bestDX {
			found = true
			bestDX = dx
			bestG = g
		}
	}
	if !found {
		return 0, false
	}
	if float64(x) < (bestG.x0+bestG.x1)/2 {
		return bestG.off, true
	}
	return bestG.off + glyphLen(bestG), true
}

// orderedRange normalizes a drag's anchor/caret byte offsets.
func orderedRange(a, b int) (int, int, bool) {
	if a == b {
		return 0, 0, false
	}
	if a < b {
		return a, b, true
	}
	return b, a, true
}

// canvasToPage is the exact inverse of blit's nearest-neighbour page map:
// canvas coordinates inside the displayed page become 96 dpi page-pixel
// coordinates; anything outside the displayed page is not a text gesture.
func canvasToPage(vp viewport, pw, ph int, z, ox, oy, cx, cy uint32) (int, int, bool) {
	if pw <= 0 || ph <= 0 || z == 0 {
		return 0, 0, false
	}
	dw, dh := displayedSize(uint32(pw), uint32(ph), z)
	dx, dy := pageLayout(vp, dw, dh)
	limW := minU32(dw, vp.W)
	limH := minU32(dh, vp.H)
	if cx < dx || cy < dy || cx >= dx+limW || cy >= dy+limH {
		return 0, 0, false
	}
	sx, sy := cx-dx, cy-dy
	px := ox + sx*uint32(pw)/dw
	py := oy + sy*uint32(ph)/dh
	if px >= uint32(pw) || py >= uint32(ph) {
		return 0, 0, false
	}
	return int(px), int(py), true
}

// invertDisplayRGB inverts the page display copy in place. The alpha byte
// is preserved; the source page bitmap in the render arena is not touched.
func invertDisplayRGB(pix []uint32) {
	for i, p := range pix {
		pix[i] = p ^ 0x00ffffff
	}
}
