// M149a (issue #2806): the spacebar QuickLook pane. Space on a selected
// entry takes over the frame with a mime-sniffed preview: a decoded image
// painted through the terminal's sixel image layer (webrender.DecodeImage
// + the M85a primary protocol, the same encoder imgcat proved), the first
// qlTextLines of a text file, a document page rendered by the M89 pdf
// engine into the same sixel path at the same 96x64 cap (M192e #3250),
// a .vcf's painted contact card with its GOMAIL hand-off (M193c #3255),
// or a type/size/mtime card for everything else (mtime by the M134a
// slot-79 stat — meta_guest.go/meta_host.go own the platform half).
// Space or Esc hands the frame back to the list; j/k scroll a text arm
// taller than the pane, n/N step document pages, =/- zoom an image arm,
// h/j/k/l pan a zoomed image, and o/Enter reuses the open dispatch.
//
// The model stays pure: openQuickLook decides and marks, render.go owns
// the frame (the sixel is bytes appended after a CUP — image cells
// replace the blank body rows the frame painted), and every syscall is
// behind the same host-stubbed seams the rest of the app uses.
package main

import (
	"bytes"
	"errors"
	"strings"
	"sync"

	"virelai/clockfmt"
	"virelai/mime"
	"virelai/pdf"
	"virelai/rss/keys"
	"virelai/vcard"
	"virelai/vi"
	"virelai/webrender"
)

const (
	// qlTextLines is the card's text bound: the pane holds the FIRST 40
	// lines of a text file — a longer file scrolls inside that window,
	// never silently reads past it.
	qlTextLines = 40
	// The kernel image bank's per-image bound (term_image max_w/max_h):
	// the thumbnail is scaled inside it, never emitted past it.
	qlImageMaxW = 96
	qlImageMaxH = 64
	// qlZoomMax is the image inspector's magnification bound: zero is the
	// fit-to-pane raster, each step doubles it, and 3 stops at 8x. The
	// source decoder and the sixel bank cap both allocations either side.
	qlZoomMax = 3
	// qlPanStep is one bounded viewport move in logical scaled pixels.
	qlPanStep = 8
	// One read serves the sniff head AND the arm's body (the decode
	// buffer for an image, the line source for text).
	maxQuickBytes = vi.MaxFileBytes
)

// qlKind is the arm the sniff chose for the pane.
type qlKind uint8

const (
	qlCard qlKind = iota // the type/size/mtime card — also the fallback
	qlImage
	qlText
)

// quickLook is the open pane's whole state. name/path identify the entry;
// kind picks the arm; the rest are per-arm payloads (lines for text,
// sixel + tile geometry for image, the facts block for card).
type quickLook struct {
	name     string
	path     string
	kind     qlKind
	typeName string // the card's type word (mime id, "directory", "volume")
	size     uint64
	mtOK     bool
	mtSec    int64
	ctOK     bool // the same stat wire's ctime — the card's "changed" row
	ctSec    int64
	vol      string // volume rows: the mount's state words ("mounted rw")
	refuse   string // a named refusal the card carries ("SourceLimit", an ADR 0040 code)

	lines  []string // qlText: the first qlTextLines sanitized lines
	scroll int      // qlText: first visible line

	imgW, imgH int    // decoded dims (the marker's evidence)
	thW, thH   int    // thumbnail dims (<= qlImageMaxW/H)
	sixel      []byte // encoded once at open; re-placed by every frame
	cellW      uint32 // the grid rung at open (tile geometry)
	cellH      uint32
	img        *webrender.Image // qlImage files: decoded source for zoom/pan
	zoom       int              // qlImage files: 0 fit .. qlZoomMax (powers of two)
	panX, panY int              // logical scaled-pixel viewport origin, clamped
	doc        bool             // the raster is a document page, not an image file
	pages      int              // the document's page count (the subtitle's page/N)
	page       int              // zero-based page currently rendered
	pageErr    string           // a named render refusal for the current page
	docData    []byte           // admitted document bytes, retained for page steps

	// M193c (#3255): the contact-card face's payload on the card arm —
	// non-nil when the pane shows a .vcf's parsed cards instead of the
	// type/size/mtime facts.
	ct *qlContact
}

// qlContact is the M193c contact face's state: the parse's honoured
// prefix and its refusals, the one card the face paints (idx — a
// multi-card file steps with n/N, never a taller card), the highlighted
// email row the mail hand-off fires on (mail), or the named refusal the
// bytes earned (refuse — the same honesty rule as the card arm's
// refuse word).
type qlContact struct {
	res    vcard.Result
	idx    int
	mail   int
	refuse string
}

// decodeImage is the decode seam — webrender.DecodeImage in both builds —
// a var so the host tests can pin the refusal arm without a real raster.
var decodeImage = webrender.DecodeImage

// statTimes is the stat seam (M134a #2759; ctime with M160c #2994): the
// slot-79 stat op on the guest (meta_guest.go), os.Stat in host builds
// (meta_host.go) — one call carrying mtime and ctime, each flagged. A
// var so the card arm is pinnable without either.
var statTimes = fileTimes

// termCell is the grid rung seam — vi.TerminalCell in both builds.
var termCell = vi.TerminalCell

// qlRenderPage is the document arm's render seam — pdf.Render in both
// builds. A var so the host tests can pin the refusal arm and observe
// page selection without standing up the engine.
var qlRenderPage = func(src pdf.Source, page int, arena []byte, l *pdf.Ledger) (pdf.Page, pdf.Stats, pdf.Failure) {
	return pdf.Render(src, page, arena, l)
}

// qlPDFNanos is the render deadline's clock — vi.Nanos in both builds.
var qlPDFNanos = func() uint64 { return uint64(vi.Nanos()) }

// qlPDFHooks installs the adapter's DCTDecode hook once (ADR 0040 A4 —
// the engine owns no image codec; a PDF's embedded JPEG decodes through
// the same webrender path the image arm uses). qlPDFArena is the
// engine's fixed 9 MiB POD partition, allocated lazily on the first
// document arm and retained for the app's life — a fresh 9 MiB per
// spacebar press is churn the arena's caller-owned contract already
// forbids paying (the goreader heap-slice precedent).
var (
	qlPDFHooks sync.Once
	qlPDFArena []byte
)

// qlPDFSource is the pane's pdf.Source over the already-read document
// bytes: the whole file is in memory (bounded by the preview's read cap),
// so reads charge the ledger and copy — the same shape goreader's
// memSource proves.
type qlPDFSource struct{ data []byte }

func (s *qlPDFSource) Length() int64 { return int64(len(s.data)) }

func (s *qlPDFSource) ReadAt(dst []byte, offset int64, l *pdf.Ledger) (int, pdf.Code) {
	if offset < 0 || int64(len(dst)) > s.Length()-offset {
		return 0, pdf.ReadFailed
	}
	if c := l.Read(uint64(len(dst))); c != pdf.OK {
		return 0, c
	}
	copy(dst, s.data[offset:offset+int64(len(dst))])
	return len(dst), pdf.OK
}

// openQuickLook is the space chord: sniff the selection and open the arm
// it earns — image bytes that decode paint as sixel, text shows its first
// qlTextLines, and anything else (directories and mount-table rows
// included) is the type/size/mtime card. No selection is a status line,
// like every other nothing-selected op.
func (m *model) openQuickLook() {
	e, ok := m.selEntry()
	if !ok {
		m.status = "quicklook: nothing selected"
		return
	}
	ql := quickLook{
		name: e.NameString(),
		size: uint64(e.Size),
	}
	switch {
	case m.path == volsPath:
		// A mount-table row: the reserved bytes already carry the kernel's
		// own state/kind words (M134b) — the card names them, no stat.
		mt := vi.MountFromEntry(e)
		ql.kind = qlCard
		ql.typeName = "volume"
		ql.vol = mt.KindName() + " " + mt.StateName()
		if mt.Mounted() {
			ql.vol += " " + mt.AccessName()
		}
		m.openQL(ql)
		return
	case m.path == favsView:
		// M167b: a pin row's card names the pin's real path — a gone pin
		// says missing rather than claiming a directory.
		ql.kind = qlCard
		ql.typeName = "pin"
		if m.sel < len(m.favs) {
			ql.path = m.favs[m.sel]
		}
		if m.favMissing(e) {
			ql.typeName = "pin · missing"
		}
		m.openQL(ql)
		return
	case m.tar != nil:
		// M167c: the member's own bytes and header mtime arm the same
		// panes — the pane never learns the path was virtual.
		m.qlTar(&ql, e)
		m.openQL(ql)
		return
	case e.Dir():
		ql.kind = qlCard
		ql.typeName = "directory"
		ql.path = m.qlDirPath(ql.name)
	default:
		p, ok := joinPath(m.path, ql.name)
		if !ok {
			m.status = "quicklook: path too long"
			return
		}
		ql.path = p
		data, rc := readHead(p, maxQuickBytes)
		var head []byte
		if rc >= 0 {
			head = data
		}
		id := mime.Sniff(ql.name, head)
		ql.typeName = id.String()
		switch {
		case isVCFPath(ql.name):
			// M193c (#3255): a .vcf's claim is the contact face —
			// extension-named like the opens=text/vcard route itself.
			// The listing's own size refuses SourceLimit before the
			// read (the document arm's rule); the read's own failure
			// and the parse's refusals name themselves on the card.
			ql.typeName = "text/vcard"
			if ql.size > maxContactBytes {
				ql.ct = &qlContact{refuse: "SourceLimit"}
			} else {
				ql.ct = armContact(data, rc)
			}
		case rc < 0:
			ql.kind = qlCard
		case id == mime.Image && ql.armImage(data):
			// armImage set kind/dims/sixel on success.
		case id == mime.Text:
			ql.kind = qlText
			ql.lines = quickLines(data)
		case id == mime.Document && ql.armDocument(data):
			// armDocument set kind/dims/sixel + the page count; a
			// refusal named itself on ql.refuse for the card.
		default:
			ql.kind = qlCard
		}
	}
	// mtime and ctime from the M134a stat — a /host path only, one wire
	// read; absent stamps read as "—" on the card, never a fabricated
	// stamp.
	if ql.path != "" {
		mt, ct, mtOK, ctOK := statTimes(ql.path)
		if mtOK {
			ql.mtOK = true
			ql.mtSec = mt / 1e9
		}
		if ctOK {
			ql.ctOK = true
			ql.ctSec = ct / 1e9
		}
	}
	m.openQL(ql)
}

// qlDirPath resolves a directory row's own path for the stat half of its
// card — the dir itself, not a child.
func (m *model) qlDirPath(name string) string {
	p, ok := joinPath(m.path, name)
	if !ok {
		return ""
	}
	return p
}

// openQL latches the armed pane, emits the DECISION marker, and takes the
// frame. kind=image carries the decoded dims and the thumb's, kind=text
// the line count, kind=card the type word — the serial line states which
// arm the sniff chose, never just "opened".
func (m *model) openQL(ql quickLook) {
	m.ql = ql
	m.mode = modeQuickLook
	switch ql.kind {
	case qlImage:
		kind := "image"
		if ql.doc {
			kind = "pdf"
		}
		m.emit(markerQuick + ql.name + " kind=" + kind + " " +
			vi.Itoa64(int64(ql.imgW)) + "x" + vi.Itoa64(int64(ql.imgH)) +
			" thumb=" + vi.Itoa64(int64(ql.thW)) + "x" + vi.Itoa64(int64(ql.thH)))
	case qlText:
		m.emit(markerQuick + ql.name + " kind=text lines=" +
			vi.Itoa64(int64(len(ql.lines))))
	default:
		if ql.ct != nil {
			// M193c: the contact face's DECISION names itself, then
			// the shown card's rows — the same marker family the
			// serial face printed, post-paint like every receipt.
			msg := markerQuick + ql.name + " kind=contact"
			if ql.ct.refuse != "" {
				msg += " refused=" + ql.ct.refuse
			}
			m.emit(msg)
			m.emitContact()
			break
		}
		msg := markerQuick + ql.name + " kind=card type=" + ql.typeName
		if ql.refuse != "" {
			msg += " refused=" + ql.refuse
		}
		m.emit(msg)
	}
	m.status = "quicklook " + ql.name
}

func (m *model) previewWave() {
	// A pathless Quick Look cannot dispatch Enter to an editor or the
	// selected file underneath the practice document.
	ql := quickLook{name: "Welcome wave", typeName: "image"}
	data, rc := readHead("/host/ART/MSC_WAVE.QOI", maxQuickBytes)
	if rc < 0 || !ql.armWave(data) {
		m.status = "Sample unavailable. Press W to retry or click Welcome to skip."
		m.emit(markerQuick + "sample unavailable")
		return
	}
	m.openQL(ql)
}

func (ql *quickLook) armWave(data []byte) bool {
	im, err := decodeImage(data)
	if err != nil || im == nil || im.Width != 64 || im.Height != 64 {
		return false
	}
	// The staged wave exceeds the terminal's 256 colour registers.
	// Reduce only this preview to four levels per channel, preserving alpha.
	for i, px := range im.Pix {
		im.Pix[i] = px&0xff000000 | (px>>6&0x030303)*85
	}
	return ql.armRaster(im)
}

// closeQuickLook dismisses the pane — space, Esc, or a pointer press —
// restoring the list frame underneath (the listing/preview were never
// touched). The close marker rides pending like the open's.
func (m *model) closeQuickLook() {
	if m.mode != modeQuickLook {
		return
	}
	m.mode = modeNormal
	m.ql = quickLook{}
	m.emit(markerQuickClose)
	m.status = "listed"
}

// qlKey is the modeQuickLook keyboard contract: space/Esc/backspace close,
// text scrolls inside its 40-line window, document pages step with n/N or
// the horizontal arrows, an image arm zooms with =/- and pans with h/j/k/l,
// and o/Enter dispatches the previewed file through the ordinary default-open
// path. The contact face owns its own contract (contactKey — M193c) except
// for that same explicit open hand-off. Every other key is swallowed — the
// pane owns the keyboard while it stands, like every other modal surface.
func (m *model) qlKey(ev keys.Event) {
	if m.ql.ct != nil {
		m.contactKey(ev)
		return
	}
	switch ev.Key {
	case keys.KeyEsc, keys.KeyBackspace:
		m.closeQuickLook()
	case keys.KeyEnter:
		m.qlOpenDefault()
	case keys.KeyDown:
		if m.ql.kind == qlImage && !m.ql.doc {
			m.qlPanImage(0, qlPanStep)
		} else {
			m.qlScroll(1)
		}
	case keys.KeyUp:
		if m.ql.kind == qlImage && !m.ql.doc {
			m.qlPanImage(0, -qlPanStep)
		} else {
			m.qlScroll(-1)
		}
	case keys.KeyRight:
		if m.ql.doc {
			m.qlDocStep(1)
		} else {
			m.qlPanImage(qlPanStep, 0)
		}
	case keys.KeyLeft:
		if m.ql.doc {
			m.qlDocStep(-1)
		} else {
			m.qlPanImage(-qlPanStep, 0)
		}
	case keys.KeyPageDown:
		if m.ql.doc {
			m.qlDocStep(1)
		} else {
			m.qlScroll(m.bodyRows())
		}
	case keys.KeyPageUp:
		if m.ql.doc {
			m.qlDocStep(-1)
		} else {
			m.qlScroll(-m.bodyRows())
		}
	case keys.KeyHome:
		m.ql.scroll = 0
	case keys.KeyEnd:
		m.ql.scroll = m.qlMaxScroll()
	case keys.KeyCtrlC:
		m.quit = true
	case keys.KeyRune:
		switch ev.Rune {
		case ' ':
			m.closeQuickLook()
		case 'j':
			if m.ql.kind == qlImage && !m.ql.doc {
				m.qlPanImage(0, qlPanStep)
			} else {
				m.qlScroll(1)
			}
		case 'k':
			if m.ql.kind == qlImage && !m.ql.doc {
				m.qlPanImage(0, -qlPanStep)
			} else {
				m.qlScroll(-1)
			}
		case 'h':
			m.qlPanImage(-qlPanStep, 0)
		case 'l':
			m.qlPanImage(qlPanStep, 0)
		case 'n':
			m.qlDocStep(1)
		case 'N':
			m.qlDocStep(-1)
		case '=', '+':
			m.qlZoomImage(1)
		case '-':
			m.qlZoomImage(-1)
		case '0':
			m.qlZoomReset()
		case 'o':
			m.qlOpenDefault()
		}
	}
}

// qlMaxScroll is the deepest first-line the text arm can show.
func (m *model) qlMaxScroll() int {
	v := len(m.ql.lines) - m.bodyRows()
	if v < 0 {
		return 0
	}
	return v
}

// qlScroll moves the text arm's window by delta, clamped. The image and
// card arms have nothing to scroll — scroll stays put, honestly.
func (m *model) qlScroll(delta int) {
	if m.ql.kind != qlText {
		return
	}
	m.ql.scroll += delta
	if m.ql.scroll < 0 {
		m.ql.scroll = 0
	}
	if max := m.qlMaxScroll(); m.ql.scroll > max {
		m.ql.scroll = max
	}
}

func (m *model) qlHandleScroll(ev vi.Event) bool {
	if m.mode != modeQuickLook || m.ql.ct != nil || m.ql.kind != qlText {
		return false
	}
	s := vi.DecodeScroll(ev)
	if !s.Wheel || s.Axis != vi.ScrollVertical || s.Delta == 0 {
		return false
	}
	before := m.ql.scroll
	m.qlScroll(s.Delta)
	return m.ql.scroll != before
}

// qlImageGeometry is the inspector's logical zoom geometry. zoom=0 is the
// same fit-to-pane raster QuickLook always showed; each positive zoom step
// doubles that logical image, while the emitted viewport remains inside the
// kernel image bank's fixed 96x64 bound.
func qlImageGeometry(im *webrender.Image, zoom int) (logicalW, logicalH, outW, outH int) {
	if im == nil || im.Width < 1 || im.Height < 1 {
		return 0, 0, 0, 0
	}
	if zoom < 0 {
		zoom = 0
	}
	if zoom > qlZoomMax {
		zoom = qlZoomMax
	}
	baseW, baseH := fitDims(im.Width, im.Height, qlImageMaxW, qlImageMaxH)
	scale := 1 << zoom
	logicalW, logicalH = baseW*scale, baseH*scale
	outW, outH = logicalW, logicalH
	if outW > qlImageMaxW {
		outW = qlImageMaxW
	}
	if outH > qlImageMaxH {
		outH = qlImageMaxH
	}
	return logicalW, logicalH, outW, outH
}

// qlImageView renders the zoomed viewport by nearest-neighbour sampling the
// decoded source. pan is in logical scaled pixels and is clamped to the
// viewport; at fit zoom the logical image is wholly visible, so both pan
// clamps are zero. No backing logical image is ever allocated.
func qlImageView(im *webrender.Image, zoom, panX, panY int) (*webrender.Image, int, int) {
	logicalW, logicalH, outW, outH := qlImageGeometry(im, zoom)
	if outW < 1 || outH < 1 {
		return nil, 0, 0
	}
	maxX, maxY := logicalW-outW, logicalH-outH
	if maxX < 0 {
		maxX = 0
	}
	if maxY < 0 {
		maxY = 0
	}
	if panX < 0 {
		panX = 0
	}
	if panY < 0 {
		panY = 0
	}
	if panX > maxX {
		panX = maxX
	}
	if panY > maxY {
		panY = maxY
	}
	out := &webrender.Image{Width: outW, Height: outH, Pix: make([]uint32, outW*outH)}
	for y := 0; y < outH; y++ {
		sy := (panY + y) * im.Height / logicalH
		if sy >= im.Height {
			sy = im.Height - 1
		}
		for x := 0; x < outW; x++ {
			sx := (panX + x) * im.Width / logicalW
			if sx >= im.Width {
				sx = im.Width - 1
			}
			out.Pix[y*outW+x] = im.Pix[sy*im.Width+sx]
		}
	}
	return out, panX, panY
}

// redrawImage encodes the current zoom/pan viewport. It is the only place
// image inspection mutates the sixel payload, so every repaint continues to
// use the same append-after-frame path as the original fit view.
func (ql *quickLook) redrawImage() string {
	if ql.img == nil || ql.doc {
		return ""
	}
	view, panX, panY := qlImageView(ql.img, ql.zoom, ql.panX, ql.panY)
	seq, err := sixelEncode(view)
	if err != nil {
		return err.Error()
	}
	ql.panX, ql.panY = panX, panY
	ql.thW, ql.thH = view.Width, view.Height
	ql.sixel = seq
	ql.cellW, ql.cellH = termCell()
	return ""
}

func (m *model) qlImageMarker() {
	ql := m.ql
	m.emit(markerQuick + ql.name +
		" zoom=" + vi.Itoa64(int64(1<<ql.zoom)) + "x" +
		" pan=" + vi.Itoa64(int64(ql.panX)) + "," + vi.Itoa64(int64(ql.panY)) +
		" view=" + vi.Itoa64(int64(ql.thW)) + "x" + vi.Itoa64(int64(ql.thH)))
}

// qlZoomImage changes the bounded power-of-two zoom while preserving the
// viewport's logical centre. At either end the status says so rather than
// pretending the magnification changed.
func (m *model) qlZoomImage(delta int) {
	ql := &m.ql
	if ql.kind != qlImage || ql.doc || ql.img == nil {
		return
	}
	target := ql.zoom + delta
	if target < 0 || target > qlZoomMax {
		m.status = "quicklook: zoom bounded at " + vi.Itoa64(int64(1<<ql.zoom)) + "x"
		return
	}
	oldZoom, oldPX, oldPY := ql.zoom, ql.panX, ql.panY
	oldLW, oldLH, oldOW, oldOH := qlImageGeometry(ql.img, ql.zoom)
	cx, cy := ql.panX+oldOW/2, ql.panY+oldOH/2
	ql.zoom = target
	newLW, newLH, newOW, newOH := qlImageGeometry(ql.img, ql.zoom)
	if oldLW > 0 {
		ql.panX = cx*newLW/oldLW - newOW/2
	}
	if oldLH > 0 {
		ql.panY = cy*newLH/oldLH - newOH/2
	}
	if fail := ql.redrawImage(); fail != "" {
		ql.zoom, ql.panX, ql.panY = oldZoom, oldPX, oldPY
		m.status = "quicklook zoom: " + fail
		return
	}
	m.qlImageMarker()
	m.status = "quicklook zoom " + vi.Itoa64(int64(1<<ql.zoom)) + "x"
}

// qlZoomReset returns an image to its fit-to-pane view and clears pan.
func (m *model) qlZoomReset() {
	if m.ql.kind != qlImage || m.ql.doc || m.ql.img == nil || m.ql.zoom == 0 {
		return
	}
	m.ql.zoom, m.ql.panX, m.ql.panY = 0, 0, 0
	if fail := m.ql.redrawImage(); fail != "" {
		m.status = "quicklook zoom: " + fail
		return
	}
	m.qlImageMarker()
	m.status = "quicklook zoom 1x"
}

// qlPanImage moves the zoomed viewport by a bounded step. At fit zoom the
// clamps leave the origin at zero, so no marker claims movement that did
// not happen.
func (m *model) qlPanImage(dx, dy int) {
	ql := &m.ql
	if ql.kind != qlImage || ql.doc || ql.img == nil || ql.zoom == 0 {
		return
	}
	beforeX, beforeY := ql.panX, ql.panY
	ql.panX += dx
	ql.panY += dy
	if fail := ql.redrawImage(); fail != "" {
		m.status = "quicklook pan: " + fail
		return
	}
	if ql.panX == beforeX && ql.panY == beforeY {
		m.status = "quicklook: pan bounded"
		return
	}
	m.qlImageMarker()
	m.status = "quicklook pan " + vi.Itoa64(int64(ql.panX)) + "," + vi.Itoa64(int64(ql.panY))
}

// qlOpenDefault hands the previewed path to the same default-open dispatch
// a list-row Enter uses. Archive members have bytes but no executable host
// path, so the pane names that boundary instead of fabricating a target.
func (m *model) qlOpenDefault() {
	if m.ql.path == "" {
		m.status = "quicklook: no file path to open"
		return
	}
	if m.tar != nil {
		m.status = "quicklook: archive member has no open path"
		return
	}
	m.openDispatch(m.ql.name, m.ql.path)
}

// armImage is the image arm's load: decode once, then scale/encode the
// fit-to-pane view. The decoded source stays in ql.img so zoom and pan can
// crop a new bounded view without re-reading or re-decoding the file.
// ok=false leaves kind at qlCard — an image that will not decode or encode
// is still named type=image on the card, never painted as text.
func (ql *quickLook) armImage(data []byte) bool {
	im, err := decodeImage(data)
	return err == nil && ql.armRaster(im)
}

func (ql *quickLook) armRaster(im *webrender.Image) bool {
	if im == nil || im.Width < 1 || im.Height < 1 ||
		len(im.Pix) != im.Width*im.Height {
		return false
	}
	th := thumbnail(im, qlImageMaxW, qlImageMaxH)
	seq, err := sixelEncode(th)
	if err != nil {
		return false
	}
	ql.kind = qlImage
	ql.img = im
	ql.imgW, ql.imgH = im.Width, im.Height
	ql.thW, ql.thH = th.Width, th.Height
	ql.sixel = seq
	ql.cellW, ql.cellH = termCell()
	return true
}

// armDocument is the document arm's load: page zero through the M89
// engine inside the pane's own bounds — the preview read cap as the
// source admission, the ledger's work bound plus a pdf.MaxNanos
// deadline so a hostile document can never hang the grid — then the
// image arm's sixel path at the same 96x64 cap. The admitted bytes stay
// in docData so n/N can re-render one page at a time; there is no
// continuous-scroll document model and no second editor behind the pane.
// ok=false leaves kind at qlCard and names the refusal on ql.refuse:
// SourceLimit when the source never fit the read, the engine's own
// code word otherwise — never a silent card.
func (ql *quickLook) armDocument(data []byte) bool {
	if ql.size > uint64(maxQuickBytes) {
		ql.refuse = "SourceLimit" // the pane's read bound — goreader's word
		return false
	}
	ql.docData = data
	_, fail := ql.renderDocumentPage(0)
	if fail != "" {
		ql.refuse = fail
		ql.docData = nil
		return false
	}
	return true
}

// renderDocumentPage renders one admitted page and replaces the pane's
// sixel view only after the page, raster geometry, scaling, and encoding
// all succeed. The failure string is the engine/encoder's own code word.
func (ql *quickLook) renderDocumentPage(page int) (pdf.Stats, string) {
	qlPDFHooks.Do(func() {
		pdf.SetImageDecoder(func(data []byte) (w, h int, pix []uint32, err error) {
			im, err := decodeImage(data)
			if err != nil {
				return 0, 0, nil, err
			}
			return im.Width, im.Height, im.Pix, nil
		})
	})
	if qlPDFArena == nil {
		qlPDFArena = make([]byte, pdf.ArenaBytes)
	}
	l := &pdf.Ledger{Max: pdf.MaxWork}
	l.Now = qlPDFNanos
	l.Deadline = qlPDFNanos() + pdf.MaxNanos
	p, st, f := qlRenderPage(&qlPDFSource{data: ql.docData}, page, qlPDFArena, l)
	if f.Code != pdf.OK {
		return st, f.Error()
	}
	if p.Width < 1 || p.Height < 1 || len(p.Pix) != p.Width*p.Height {
		return st, "Malformed"
	}
	th := thumbnail(&webrender.Image{Width: p.Width, Height: p.Height, Pix: p.Pix},
		qlImageMaxW, qlImageMaxH)
	seq, err := sixelEncode(th)
	if err != nil {
		return st, err.Error()
	}
	ql.kind = qlImage
	ql.doc = true
	ql.pages = int(st.Pages)
	ql.page = page
	ql.pageErr = ""
	ql.imgW, ql.imgH = p.Width, p.Height
	ql.thW, ql.thH = th.Width, th.Height
	ql.sixel = seq
	ql.cellW, ql.cellH = termCell()
	return st, ""
}

// qlDocStep moves the document inspector one page in either direction,
// clamped rather than wrapping. A target page that fails to render is the
// page the pane names: the old raster is dropped and pageErr/subtitle state
// the refusal instead of silently showing page one under a page-two label.
func (m *model) qlDocStep(delta int) {
	ql := &m.ql
	if !ql.doc || len(ql.docData) == 0 {
		return
	}
	if ql.pages < 2 {
		m.status = "quicklook: document has one page"
		return
	}
	target := ql.page + delta
	if target < 0 {
		target = 0
	}
	if target >= ql.pages {
		target = ql.pages - 1
	}
	if target == ql.page {
		m.status = "quicklook: already page " + vi.Itoa64(int64(target+1)) + "/" + vi.Itoa64(int64(ql.pages))
		return
	}
	ql.page = target
	_, fail := ql.renderDocumentPage(target)
	label := " page " + vi.Itoa64(int64(target+1)) + "/" + vi.Itoa64(int64(ql.pages))
	if fail != "" {
		ql.pageErr = fail
		ql.sixel = nil
		ql.thW, ql.thH = 0, 0
		m.emit(markerQuick + ql.name + label + " refused=" + fail)
		m.status = "quicklook page " + vi.Itoa64(int64(target+1)) + ": " + fail
		return
	}
	m.emit(markerQuick + ql.name + label + " " +
		vi.Itoa64(int64(ql.imgW)) + "x" + vi.Itoa64(int64(ql.imgH)) +
		" thumb=" + vi.Itoa64(int64(ql.thW)) + "x" + vi.Itoa64(int64(ql.thH)))
	m.status = "quicklook page " + vi.Itoa64(int64(target+1)) + "/" + vi.Itoa64(int64(ql.pages))
}

// qlTiles is the thumbnail's footprint in cells on the rung it was armed
// under (ceil — a partial tile still covers a whole cell).
func (ql quickLook) qlTiles() (cols, rows int) {
	cw, ch := int(ql.cellW), int(ql.cellH)
	if cw < 1 {
		cw = 8
	}
	if ch < 1 {
		ch = 16
	}
	return (ql.thW + cw - 1) / cw, (ql.thH + ch - 1) / ch
}

// qlOrigin is the cell the sixel's top-left tile lands on: centred in the
// body band, clamped so the placement's IND steps can never reach the
// scroll bottom (an image that scrolls the region would take the frame's
// text with it).
func (m model) qlOrigin() (row, col int) {
	tw, th := m.ql.qlTiles()
	row = 2 + (m.bodyRows()-th)/2
	if row < 2 {
		row = 2
	}
	if row+th > m.rows-2 {
		row = m.rows - 2 - th
		if row < 2 {
			row = 2
		}
	}
	col = (m.cols - tw) / 2
	if col < 0 {
		col = 0
	}
	return row, col
}

// qlSubtitle is the pane's facts row — the type word plus the arm's own
// dims/count so the header says WHAT is being shown.
func (m model) qlSubtitle() string {
	switch m.ql.kind {
	case qlImage:
		if m.ql.doc {
			sub := "pdf page " + vi.Itoa64(int64(m.ql.page+1)) + "/" + vi.Itoa64(int64(m.ql.pages))
			if m.ql.pageErr != "" {
				return sub + " · refused " + m.ql.pageErr
			}
			return sub + " · " +
				vi.Itoa64(int64(m.ql.imgW)) + "x" + vi.Itoa64(int64(m.ql.imgH))
		}
		sub := "image " + vi.Itoa64(int64(m.ql.imgW)) + "x" +
			vi.Itoa64(int64(m.ql.imgH))
		if m.ql.zoom > 0 {
			sub += " · zoom " + vi.Itoa64(int64(1<<m.ql.zoom)) + "x"
		}
		return sub
	case qlText:
		return "text · " + vi.Itoa64(int64(len(m.ql.lines))) + " lines"
	default:
		if ct := m.ql.ct; ct != nil {
			// M193c: the contact face's facts row — the refusal when
			// the bytes never yielded a card, the 1/N position in the
			// honoured prefix otherwise.
			if ct.refuse != "" {
				return "contact · refused " + ct.refuse
			}
			if len(ct.res.Cards) == 0 {
				return "contact · no honoured card"
			}
			return "contact · card " + vi.Itoa64(int64(ct.idx+1)) + "/" +
				vi.Itoa64(int64(len(ct.res.Cards)))
		}
		return "card · " + m.ql.typeName
	}
}

// qlCardRows is the card arm's body: name, type, size, mtime and ctime —
// and for a mount-table row the kernel's own state words instead of a
// stat it cannot serve. A .vcf's card is the M193c contact face instead.
func (m model) qlCardRows() []string {
	if m.ql.ct != nil {
		return m.contactRows()
	}
	out := []string{"  " + m.ql.name}
	if m.ql.vol != "" {
		out = append(out,
			"  type      volume",
			"  volume    "+m.ql.vol)
		return out
	}
	out = append(out,
		"  type      "+m.ql.typeName,
		"  size      "+vi.Itoa64(int64(m.ql.size))+" B")
	if m.ql.refuse != "" {
		out = append(out, "  refused   "+m.ql.refuse)
	}
	mod, changed := "—", "—"
	if m.ql.mtOK {
		mod = clockfmt.Format(m.ql.mtSec, clockfmt.UTC)
	}
	if m.ql.ctOK {
		changed = clockfmt.Format(m.ql.ctSec, clockfmt.UTC)
	}
	out = append(out, "  modified  "+mod, "  changed   "+changed)
	return out
}

// quickLines is the text arm's source: the sanitizer's safe printables,
// cut to the card's 40-line bound.
func quickLines(data []byte) []string {
	lines := strings.Split(sanitizePreview(data), "\n")
	if len(lines) > 0 && lines[len(lines)-1] == "" {
		lines = lines[:len(lines)-1] // a trailing newline is not a line
	}
	if len(lines) > qlTextLines {
		lines = lines[:qlTextLines]
	}
	return lines
}

// fitDims is the largest whole-pixel fit inside maxW x maxH.
func fitDims(w, h, maxW, maxH int) (int, int) {
	s := float64(maxW) / float64(w)
	if t := float64(maxH) / float64(h); t < s {
		s = t
	}
	outW := int(float64(w) * s)
	outH := int(float64(h) * s)
	if outW < 1 {
		outW = 1
	}
	if outH < 1 {
		outH = 1
	}
	if outW > maxW {
		outW = maxW
	}
	if outH > maxH {
		outH = maxH
	}
	return outW, outH
}

// thumbnail scales im to the largest whole-pixel fit inside maxW x maxH,
// nearest-neighbour both ways (a small image reads as a clean zoom, never
// a smear). An image already inside the bounds passes through.
func thumbnail(im *webrender.Image, maxW, maxH int) *webrender.Image {
	if im == nil || im.Width < 1 || im.Height < 1 {
		return im
	}
	outW, outH := fitDims(im.Width, im.Height, maxW, maxH)
	if outW == im.Width && outH == im.Height {
		return im
	}
	out := &webrender.Image{Width: outW, Height: outH, Pix: make([]uint32, outW*outH)}
	for y := 0; y < outH; y++ {
		sy := y * im.Height / outH
		for x := 0; x < outW; x++ {
			out.Pix[y*outW+x] = im.Pix[sy*im.Width+x*im.Width/outW]
		}
	}
	return out
}

var errSixelPalette = errors.New("quicklook: image exceeds 256 sixel colours")
var errSixelBounds = errors.New("quicklook: image exceeds the 96x64 bank bound")

// sixelEncode is the M85a primary protocol for one bounded raster — the
// same encoder imgcat proved (user/go/imgcat/sixel.go), plus "!n" RLE so
// a flat thumbnail does not cost a payload byte per column. Registers are
// RGB percentages, six rows a band, transparent pixels unset; the raster
// declaration fixes the extent at the edges. A raster over the kernel's
// 96x64 or 256-register bound refuses BEFORE the DCS opens — a bad image
// can never leave a partial graphic on the bound terminal.
func sixelEncode(im *webrender.Image) ([]byte, error) {
	if im == nil || im.Width < 1 || im.Height < 1 ||
		im.Width > qlImageMaxW || im.Height > qlImageMaxH ||
		len(im.Pix) != im.Width*im.Height {
		return nil, errSixelBounds
	}
	var colours []uint32
	indices := make([]int16, len(im.Pix))
	seen := make(map[uint32]int16)
	for i, px := range im.Pix {
		if px>>24 < 128 {
			indices[i] = -1
			continue
		}
		rgb := sixelQuantize(px)
		id, ok := seen[rgb]
		if !ok {
			if len(colours) == 256 {
				return nil, errSixelPalette
			}
			id = int16(len(colours))
			colours = append(colours, rgb)
			seen[rgb] = id
		}
		indices[i] = id
	}
	var out bytes.Buffer
	out.WriteString("\x1bPq\"1;1;")
	sixelNumber(&out, im.Width)
	out.WriteByte(';')
	sixelNumber(&out, im.Height)
	for y := 0; y < im.Height; y += 6 {
		if y > 0 {
			out.WriteByte('-')
		}
		for id, rgb := range colours {
			if id > 0 {
				out.WriteByte('$')
			}
			out.WriteByte('#')
			sixelNumber(&out, id)
			out.WriteString(";2;")
			sixelNumber(&out, int(rgb>>16&0xff))
			out.WriteByte(';')
			sixelNumber(&out, int(rgb>>8&0xff))
			out.WriteByte(';')
			sixelNumber(&out, int(rgb&0xff))
			// One sixel byte per column, RLE-compressed at runs of 4+.
			run := 0
			var runB byte
			flush := func() {
				if run == 0 {
					return
				}
				if run >= 4 {
					out.WriteByte('!')
					sixelNumber(&out, run)
					out.WriteByte(runB)
				} else {
					for i := 0; i < run; i++ {
						out.WriteByte(runB)
					}
				}
				run = 0
			}
			for x := 0; x < im.Width; x++ {
				var bits byte
				for bit := 0; bit < 6 && y+bit < im.Height; bit++ {
					if indices[(y+bit)*im.Width+x] == int16(id) {
						bits |= 1 << bit
					}
				}
				c := '?' + bits
				if run > 0 && c == runB {
					run++
					continue
				}
				flush()
				run, runB = 1, c
			}
			flush()
		}
	}
	out.WriteString("\x1b\\")
	return out.Bytes(), nil
}

// sixelQuantize maps one 0xAARRGGBB pixel to the percent-encoded RGB a
// colour register takes (imgcat's quantize, verbatim: the kernel decodes
// both encoders through the same percent path).
func sixelQuantize(px uint32) uint32 {
	channel := func(v uint32) uint32 { return (v*100 + 127) / 255 }
	return channel(px>>16&0xff)<<16 | channel(px>>8&0xff)<<8 | channel(px&0xff)
}

func sixelNumber(b *bytes.Buffer, n int) {
	var digits [10]byte
	i := len(digits)
	for {
		i--
		digits[i] = '0' + byte(n%10)
		n /= 10
		if n == 0 {
			break
		}
	}
	b.Write(digits[i:])
}

// --- .vcf contact-card face (M193c #3255) ----------------------------------
//
// One face, three doors. The opens=text/vcard exec line (`exec
// GOFILES.ELF <path>.vcf`) opens the pane on the parsed card over the
// parent dir's listing (main hands the path to openContact); space on a
// .vcf row arms the same face through the sniff switch; a .vcf dropped
// mid-session paints where it lands (dropContact → openContactBlob).
// What the pane shows is a bounded renderer over vcard.Parse: FN/ORG/
// TEL/EMAIL rows, the unhonoured properties named-counted, one honoured
// card at a time — never M187d's serial rows in a window.
//
// The highlighted email row is the 'mail this address' hand-off: Enter
// (or 'm') queues GOMAIL.ELF's `send --to <addr>` — the only compose
// entrypoint GOMAIL owns — through the same launch seam every other
// open dispatch takes, so the kernel's refusal is named by drainLaunch
// rather than faked here.
//
// Field values pass contactField (sanitizePreview flattened to one
// line) so a hostile FN cannot smuggle escape bytes into the frame or a
// serial marker — the serial face's own rule.

// markerContact is the contact face's marker family — `gofiles: contact
// fn=…` rows mirroring the painted card, and `mail <addr>` naming the
// hand-off the exec line carries.
const markerContact = "gofiles: contact "

// maxContactBytes bounds the .vcf read — one contact file is a few
// hundred bytes; the cap is the honest too-large boundary.
const maxContactBytes = 64 * 1024

// contactFieldMax bounds one list the face paints (tels, emails, and
// the mail cursor's reach): past it the rows count what they cannot
// show ("+n more"), never a taller card.
const contactFieldMax = 6

// isVCFPath is the face's admission: the opens= route and the sniff
// switch both route on the extension, exactly like fileMime's
// text/vcard spelling. A directory named *.vcf parses as a refusal, not
// a listing — the same refusal any non-vcard file gets.
func isVCFPath(p string) bool {
	return strings.HasSuffix(strings.ToLower(p), ".vcf")
}

// armContact decides the face's payload: the honoured parse, or the
// named refusal — an unreadable read, the SourceLimit the read bound
// earns (a ≥64 KiB .vcf is refused by name, never parsed halfway), or
// the parser's own "not-vcard".
func armContact(data []byte, rc int64) *qlContact {
	ct := &qlContact{}
	switch {
	case rc < 0:
		ct.refuse = "unreadable rc=" + vi.Itoa64(rc)
	case len(data) >= maxContactBytes:
		ct.refuse = "SourceLimit" // the read bound — goreader's word
	default:
		res, ok := vcard.Parse(data)
		if !ok {
			ct.refuse = "not-vcard"
		} else {
			ct.res = res
		}
	}
	return ct
}

// openContact is the opens=text/vcard exec line's face: the .vcf the
// kernel handed argv parses into the pane over the parent's listing.
func (m *model) openContact(path string) {
	ql := quickLook{name: baseName(path), path: path, kind: qlCard, typeName: "text/vcard"}
	data, rc := readHead(path, maxContactBytes)
	ql.ct = armContact(data, rc)
	m.openQL(ql)
}

// openContactBlob is the drop half of opens=text/vcard: the seat's
// admission already filtered the mime, so the payload paints where it
// lands — the same face, fed by bytes instead of a path.
func (m *model) openContactBlob(b []byte) {
	ql := quickLook{name: "drop", kind: qlCard, typeName: "text/vcard"}
	ql.ct = armContact(b, int64(len(b)))
	m.openQL(ql)
}

// contactRows is the contact face's body: the honoured card's FN
// headline, ORG/TEL/EMAIL rows inside the field bound (overflows named
// "+n more"), the highlighted email row carrying the hand-off's own
// words, the unhonoured properties named-counted, then the accounting —
// the 1/N card position, each refused card's why, the truncated tail.
func (m model) contactRows() []string {
	ct := m.ql.ct
	if ct.refuse != "" {
		return []string{
			"  " + contactField(m.ql.name),
			"  refused  " + ct.refuse,
		}
	}
	res := ct.res
	if len(res.Cards) == 0 {
		out := []string{
			"  " + contactField(m.ql.name),
			"  (no honoured card)",
		}
		for _, rf := range res.Refusals {
			out = append(out, "  refused  "+rf.Why)
		}
		return out
	}
	c := res.Cards[ct.idx]
	out := []string{"  " + contactField(c.FN)}
	if c.ORG != "" {
		out = append(out, "  org      "+contactField(c.ORG))
	}
	for i, t := range c.TEL {
		if i >= contactFieldMax {
			out = append(out, "  tel      +"+vi.Itoa64(int64(len(c.TEL)-i))+" more")
			break
		}
		out = append(out, "  tel      "+contactField(t))
	}
	shown := len(c.EMAIL)
	if shown > contactFieldMax {
		shown = contactFieldMax
	}
	for i := 0; i < shown; i++ {
		cur := "  "
		if i == ct.mail {
			cur = "> "
		}
		row := cur + "email    " + contactField(c.EMAIL[i])
		if i == ct.mail {
			row += "  · enter mails via GOMAIL"
		}
		out = append(out, row)
	}
	if len(c.EMAIL) > shown {
		out = append(out, "  email    +"+vi.Itoa64(int64(len(c.EMAIL)-shown))+" more")
	}
	if len(c.EMAIL) == 0 {
		out = append(out, "  mail     — (no address)")
	}
	if len(c.Other) > 0 {
		out = append(out, "  also     "+otherFieldsLine(c.Other))
	}
	if len(res.Cards) > 1 {
		out = append(out, "  cards    "+vi.Itoa64(int64(ct.idx+1))+"/"+
			vi.Itoa64(int64(len(res.Cards)))+" · n/N steps")
	}
	for _, rf := range res.Refusals {
		out = append(out, "  refused  "+rf.Why)
	}
	if over := res.Total - len(res.Cards) - len(res.Refusals); over > 0 {
		out = append(out, "  truncated "+vi.Itoa64(int64(over))+" over the parse bound")
	}
	return out
}

// otherFieldsLine renders the named-count of properties the bound does
// not carry — "ADR=2 N=1" in name order, the tail counted past six
// names. Sorted so the row never depends on map order.
func otherFieldsLine(other map[string]int) string {
	names := make([]string, 0, len(other))
	for n := range other {
		names = append(names, n)
	}
	for i := 1; i < len(names); i++ {
		for j := i; j > 0 && names[j] < names[j-1]; j-- {
			names[j], names[j-1] = names[j-1], names[j]
		}
	}
	var b strings.Builder
	const maxOtherNames = 6
	for i, n := range names {
		if i >= maxOtherNames {
			b.WriteString(" +")
			b.WriteString(vi.Itoa64(int64(len(names) - i)))
			break
		}
		if i > 0 {
			b.WriteByte(' ')
		}
		b.WriteString(n)
		b.WriteByte('=')
		b.WriteString(vi.Itoa64(int64(other[n])))
	}
	return b.String()
}

// emitContact mirrors the painted card to serial — the same rows the
// face shows, so a gate reading markers sees exactly what painted. On a
// card step the new card's rows re-emit: the serial always describes
// the card on screen, never the whole file.
func (m *model) emitContact() {
	ct := m.ql.ct
	if ct.refuse != "" {
		m.emit(markerContact + "refused " + ct.refuse)
		return
	}
	res := ct.res
	if len(res.Cards) == 0 {
		m.emit(markerContact + "refused empty")
		for _, rf := range res.Refusals {
			m.emit(markerContact + "refused " + rf.Why)
		}
		return
	}
	c := res.Cards[ct.idx]
	m.emit(markerContact + "fn=" + contactField(c.FN))
	if c.ORG != "" {
		m.emit(markerContact + "org=" + contactField(c.ORG))
	}
	for i, t := range c.TEL {
		if i >= contactFieldMax {
			m.emit(markerContact + "truncated tel +" +
				vi.Itoa64(int64(len(c.TEL)-i)))
			break
		}
		m.emit(markerContact + "tel=" + contactField(t))
	}
	shown := len(c.EMAIL)
	if shown > contactFieldMax {
		shown = contactFieldMax
	}
	for i := 0; i < shown; i++ {
		m.emit(markerContact + "email=" + contactField(c.EMAIL[i]))
	}
	if len(c.EMAIL) > shown {
		m.emit(markerContact + "truncated email +" +
			vi.Itoa64(int64(len(c.EMAIL)-shown)))
	}
	if len(c.Other) > 0 {
		m.emit(markerContact + "also=" + otherFieldsLine(c.Other))
	}
	for _, rf := range res.Refusals {
		m.emit(markerContact + "refused " + rf.Why)
	}
	line := markerContact + "done cards=" + vi.Itoa64(int64(len(res.Cards)))
	if res.Total != len(res.Cards) {
		line += " total=" + vi.Itoa64(int64(res.Total))
	}
	m.emit(line)
}

// contactKey is the contact face's keyboard contract: j/k and the
// verticals move the mail cursor inside the shown card's bounded email
// list, n/N or the horizontals step the honoured cards one at a time,
// Enter/'m' fires the mail hand-off, space/Esc/backspace close,
// Ctrl-C quits.
func (m *model) contactKey(ev keys.Event) {
	switch ev.Key {
	case keys.KeyEsc, keys.KeyBackspace:
		m.closeQuickLook()
	case keys.KeyUp:
		m.contactStep(-1)
	case keys.KeyDown:
		m.contactStep(1)
	case keys.KeyLeft:
		m.contactCardStep(-1)
	case keys.KeyRight:
		m.contactCardStep(1)
	case keys.KeyEnter:
		m.contactMail()
	case keys.KeyCtrlC:
		m.quit = true
	case keys.KeyRune:
		switch ev.Rune {
		case ' ':
			m.closeQuickLook()
		case 'j':
			m.contactStep(1)
		case 'k':
			m.contactStep(-1)
		case 'n':
			m.contactCardStep(1)
		case 'N':
			m.contactCardStep(-1)
		case 'm':
			m.contactMail()
		case 'o':
			m.qlOpenDefault()
		}
	}
}

// contactStep moves the mail cursor inside the shown card's painted
// email list — the bound's own reach, clamped at both ends.
func (m *model) contactStep(delta int) {
	ct := m.ql.ct
	if ct == nil || ct.refuse != "" || len(ct.res.Cards) == 0 {
		return
	}
	shown := len(ct.res.Cards[ct.idx].EMAIL)
	if shown > contactFieldMax {
		shown = contactFieldMax
	}
	if shown == 0 {
		return
	}
	ct.mail += delta
	if ct.mail < 0 {
		ct.mail = 0
	}
	if ct.mail >= shown {
		ct.mail = shown - 1
	}
}

// contactCardStep turns a multi-card file one card at a time, clamped —
// the cursor lands on the new card's first mail row and the marker set
// re-mirrors the card now on screen.
func (m *model) contactCardStep(delta int) {
	ct := m.ql.ct
	if ct == nil || len(ct.res.Cards) < 2 {
		return
	}
	ct.idx += delta
	if ct.idx < 0 {
		ct.idx = 0
	}
	if ct.idx >= len(ct.res.Cards) {
		ct.idx = len(ct.res.Cards) - 1
	}
	ct.mail = 0
	m.emitContact()
}

// contactMail is the 'mail this address' hand-off: the highlighted
// email row queues GOMAIL.ELF's `send --to <addr>` through the launch
// seam — the decision marker names the address and the handler, and
// drainLaunch names the outcome. A card with no address says so on the
// status row instead of queueing a doomed exec.
func (m *model) contactMail() {
	ct := m.ql.ct
	if ct == nil || ct.refuse != "" || len(ct.res.Cards) == 0 {
		m.status = "contact: no card to mail"
		return
	}
	c := ct.res.Cards[ct.idx]
	shown := len(c.EMAIL)
	if shown > contactFieldMax {
		shown = contactFieldMax
	}
	if shown == 0 {
		m.status = "contact: no address to mail"
		return
	}
	if ct.mail >= shown {
		ct.mail = shown - 1
	}
	addr := c.EMAIL[ct.mail]
	m.emit(markerContact + "mail " + contactField(addr) + " handler=GOMAIL.ELF")
	m.launch = launchReq{bin: "GOMAIL.ELF", args: []string{"send", "--to", addr}}
	m.status = "mail " + contactField(addr) + " via GOMAIL"
}

// contactField is the face-safe form of one card field: sanitized like
// a preview line, flattened to one line — the serial face's own rule.
func contactField(s string) string {
	return strings.ReplaceAll(sanitizePreview([]byte(s)), "\n", " ")
}
