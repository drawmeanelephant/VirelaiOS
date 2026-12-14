// Command edit opens and edits files on the host share. Each buffer owns
// its path, history and write lease. The window reports unsaved changes
// if any buffer is dirty.
package main

import (
	"strings"
	"unicode/utf8"

	"virelai/appkit"
	"virelai/art"
	"virelai/draw"
	"virelai/find"
	"virelai/heap"
	"virelai/layout"
	"virelai/settings"
	"virelai/tabapp"
	"virelai/theme"
	"virelai/vi"
	"virelai/vsys"
	"virelai/webrender/font"
	"virelai/widgets"
)

const (
	appName  = "GOEDIT.ELF"
	appTitle = "Edit"
	natW     = 512
	natH     = 384

	// The marker lines the class-B gate greps.
	markerOpen    = "goedit: open id="
	markerDeclare = "goedit: declare accepted"
	markerRead    = "goedit: read "
	markerPresent = "goedit: present"
	// Report the first painted frame of each transition to empty.
	markerEmpty    = "goedit: empty "
	markerEmptyArt = "goedit: empty art qoi "
	markerDirty    = "goedit: dirty"
	markerSaved    = "goedit: saved "
	markerSaveErr  = "goedit: save error "
	markerClose    = "goedit: close"
	markerOK       = "goedit OK"
	markerOpenErr  = "goedit: error open "

	markerFind = "goedit: find '"
	markerGoto = "goedit: goto line="

	// Report a pending accent only after presenting the frame that shows it.
	markerLayout = "goedit: layout "
	markerStage  = "goedit: stage "

	markerUnsaved = "goedit: win_unsaved"

	markerPickOpen   = "goedit: pick open "
	markerPickSave   = "goedit: pick save "
	markerPickCancel = "goedit: pick cancel"

	markerExport        = "edit: export pdf "
	markerExportRefused = "edit: export refused "
	markerPrint         = "edit: print "
	markerPrintRefused  = "edit: print refused "

	markerErrs = "goedit: errors "

	// Clipboard failures report the kernel code, including permission denials.
	markerStatus = "goedit: status "
	markerUndo   = "goedit: undo "
	markerRedo   = "goedit: redo "
	markerMark   = "goedit: mark "
	markerCopy   = "goedit: copy "
	markerCut    = "goedit: cut "
	markerPaste  = "goedit: paste "
	markerDrop = "goedit: drop "
	markerSelPub   = "goedit: selpub "
	markerSelPaste = "goedit: sel-paste "
	markerRepl     = "goedit: replace '"
	markerReplAll  = "goedit: replace-all '"
	markerRegions = "goedit: regions txt"

	markerMatch  = "goedit: match "
	markerFormat = "goedit: format "

	// An automatic unfold reports which operation moved the caret into the fold.
	markerFold = "goedit: fold "

	// Report a new profile mapping only when the result changes.
	markerHeat = "goedit: heat "

	// Report the banner only after presenting its frame.
	markerBanner    = "goedit: banner "
	markerBannerAct = "goedit: banner act "
	markerHints    = "goedit: hints "
	markerHintsRow = "goedit: hints row "

	// A live writer blocks save with -ErrEAGAIN.
	markerLeaseOK   = "goedit: lease acquired pid="
	markerLeaseHeld = "goedit: lease held rc="
	markerLeaseRel  = "goedit: lease released"
	markerLeaseFixture = "goedit: lease fixture "

	// Report a theme change after presenting the new palette.
	markerThemeSub     = "goedit: settings subscribed key=theme"
	markerThemeRepaint = "goedit: settings repaint "
	markerMiniOn       = "goedit: minimap on"
	markerMinimap      = "goedit: minimap line="

	markerPointer = "goedit: pointer "

	markerBufSwitch = "goedit: buffer switch i="
	markerBufFull   = "goedit: buffer full n="
	markerBufLast   = "goedit: buffer last"

	markerQOpen = "goedit: qopen "

	// modCtrl is the ADR 0009 Ctrl modifier bit; every chord below tests it.
	modCtrl = uint16(0x0002)
	// keyS/keyF/keyG are the LOWERCASE Unicode codepoints. kernel/src/input.zig
	// puts the decoded Unicode codepoint in arg1; Ctrl chord handling retains
	// the established ASCII control-code convention ('s' & 0x1f = 0x13), so
	// both spellings are accepted for the save chord.
	keyS     = 0x73
	keyCtrlS = 0x13
	keyF     = 0x66
	keyCtrlF = 0x06
	keyG     = 0x67
	keyCtrlG = 0x07
	keyR     = 0x72
	keyCtrlR = 0x12

	markerState = "goedit: state "
	keyE     = 0x65
	keyCtrlE = 0x05
	keyN     = 0x6e
	keyCtrlN = 0x0e
	keyP     = 0x70
	keyCtrlP = 0x10
	// Ctrl-O replaces the active buffer. Ctrl-Shift-O opens another.
	// Ctrl-W closes a buffer. The seat owns Ctrl-Shift-W for window close.
	keyW     = 0x77
	keyCtrlW = 0x17
	keyO     = 0x6f
	keyCtrlO = 0x0f
	// usagePageUp/usagePageDown are the HID usages the buffer-paging
	// chords match on (the usage column survives every arg1 encoding).
	usagePageUp   = 0x4b
	usagePageDown = 0x4e
	// Ctrl-comma and Ctrl-< share the same HID usage for previous diagnostic.
	usageComma = 0x36
	// backspace/delete/return/escape codepoints (the kernel sends the
	// codepoint in arg1).
	codeBackspace = 0x08
	codeDelete    = 0x7f
	codeReturn    = 0x0d
	codeNewline   = 0x0a
	codeEscape    = 0x1b
	// Use HID usages because the encoding of Ctrl chords in arg1 varies.
	// chord derives letter usages from the offset of the letter from a.
	usageEsc    = 0x29
	usageTab    = 0x2b
	usageHome   = 0x4a
	usageFwdDel = 0x4c
	usageEnd    = 0x4d
	usageRight  = 0x4f
	usageLeft   = 0x50
	usageDown   = 0x51
	usageUp     = 0x52

	// barMax bounds the find pattern and the goto digits; gotoDigitsMax is the
	// Zig app's 5-digit bound on a goto line number.
	barMax        = 32
	gotoDigitsMax = 5
	// diagRowsMax bounds the visible rows in the error panel.
	diagRowsMax = 8

	// defaultPath is the share fixture the gate seeds.
	defaultPath = "/host/EDIT/SEED.TXT"
	// maxBuffer bounds the buffer to the SDK's file bound.
	maxBuffer = vi.MaxFileBytes
)

// Event kinds the SDK does not name. WIN_UNSAVED (kernel/src/events.zig kind
// 17) carries the unsaved-changes dialog's choice in arg0: 0 save, 1 don't
// save, 2 cancel. vi.EvTimer (9), vi.EvWinClose (8) and vi.EvWinResize (10)
// come from the SDK.
const evWinUnsaved uint16 = 17

// Keep the caret and bracket accents constant across themes for pixel probes.
const (
	colCaret = uint32(0xffd75f)
	colMatch = uint32(0x3fbf9f)
)

// inputMode selects the surface that owns the keyboard.
type inputMode uint8

const (
	modeEdit inputMode = iota
	modeFind
	modeGoto
	modeReplace
	modeDiags
	modePicker
	modeDialog
	modeHints     // The '?' chord-hint overlay owns the keyboard
	modeQuickOpen // The ctrl+p palette owns the keyboard
)

// Clipboard slots 38/39 require CAP_CLIPBOARD. Report -EACCES rather than
// falling back to a private clipboard. Host tests replace these functions.
var (
	// ClipboardSetTyped rejects invalid UTF-8 for text/plain. Paste accepts
	// only text classes, not images or arbitrary bytes.
	clipWrite = func(mime string, p []byte) (int, int64) {
		return vsys.ClipboardSetTyped(mime, p)
	}
	// Use the full 512-byte kernel clipboard capacity. The 256-byte vsys
	// staging pool would truncate larger host pastes.
	clipRead = func() (string, []byte, int64) {
		var buf [512]byte
		mime, n, r := vsys.ClipboardGetTyped(buf[:])
		return mime, buf[:n], r
	}
	// The settings-bus poll is a package seam too — a host test
	// substitutes the delivered notice without a seat on the other end.
	pollChange = func(winID uint32) (string, string, bool) {
		return settings.PollChange(winID)
	}
)

// fill is one clamped background rectangle through the bound window canvas
// (or the FillerCanvas degradation path — tabapp.Canvas() picks). Opaque
// mirrors the kernel fill's byte contract on the raster path.
func (e *editor) fill(x, y, w, h int, rgb uint32) {
	if w <= 0 || h <= 0 || x < 0 || y < 0 {
		return
	}
	if e.rec != nil {
		e.rec(x, y, w, h, rgb)
		return
	}
	e.ta.Canvas().FillRect(widgets.Rect{X: x, Y: y, W: w, H: h}, draw.Opaque(rgb))
}

// drawText paints text with the VirelaiOS 8x8 face (virelai/webrender/font),
// coalescing each row's lit run into ONE fill. It is deliberately local: the
// full webrender package drags in layout + HTML parsing, and the Go runtime's
// init then exceeds the kernel's 16-region sbrk budget (observed live as
// "runtime: cannot allocate memory" in mallocinit).
func (e *editor) drawText(x, y int, text string, rgb uint32) {
	cx := x
	for _, ch := range text {
		g := font.Glyph8(ch)
		for row := 0; row < 8; row++ {
			bits := g[row]
			col := 0
			for col < 8 {
				if bits&(1<<uint(col)) == 0 {
					col++
					continue
				}
				run := 1
				for col+run < 8 && bits&(1<<uint(col+run)) != 0 {
					run++
				}
				e.fill(cx+col, y+row, run, 1, rgb)
				col += run
			}
		}
		cx += font.Advance(1)
	}
}

// editor is the whole app state: the embedded doc is the ACTIVE buffer
// (ring.go owns the ring); the rest is the session chrome — the bars, the
// picker, the banner, the hint overlay — that sits above whichever buffer
// is live.
type editor struct {
	ta *tabapp.TabApp
	// doc is the ACTIVE buffer — path, bytes, caret,
	// selection, dirty flag, history, lease, disk fingerprints and the
	// find/goto histories, all promoted so the pre-ring code addresses it
	// unchanged. docs is the ring (at most bufMax entries); docs[active]
	// is the parked snapshot syncDocs refreshes — docList() is the walk
	// that always sees the live doc.
	doc
	docs   []doc
	active int
	// rec, when set, receives every fill instead of the window canvas. It is
	// nil in the guest; host tests set it to observe the frame geometry.
	rec func(x, y, w, h int, rgb uint32)

	// mode says which bar owns the keyboard; bar holds that bar's
	// typed text; bar2 is the replace bar's second field (the replacement)
	// with bar2At its focus. status dedupes emitStatus.
	mode   inputMode
	bar    []byte
	bar2   []byte
	bar2At bool
	status string

	// The dead-key stage. It sits in front of whichever surface
	// owns the keyboard (the document or a bar) and hands it the text a
	// sequence resolves to. marked is the accent whose `stage` marker was last
	// printed, so the marker is an edge like markDirty.
	stage  layout.Stage
	marked layout.Accent

	// The loaded build-error list. diagsPath is the
	// ERRORS.TXT it came from and diagsMtime that file's stamp at load —
	// the baseline the jump-time staleness check compares file mtimes
	// against. diagsSel is the panel selection AND the last-jumped row (-1
	// before any landing). diagsArg is the --diags= override.
	diags      []diagRow
	diagsPath  string
	diagsMtime int64
	diagsSel   int
	diagsArg   string

	// pend holds decoded records, active first, waiting for
	// load() to produce the buffer record 0 applies against; pendBad
	// marks a blob that failed to decode.
	pend    []*editState
	pendBad bool

	// The window's kind-20 unsaved bit mirrors the RING's
	// dirty state, not just the active doc's — syncUnsaved diffs it once
	// per loop pass and spends the slot-53 syscall only on a transition.
	unsavedSent bool

	// pickOpenAsk confirms replacement of a dirty buffer. pickNewBuf
	// preserves that buffer. closeAsk confirms a Ctrl-W close.
	pick        appkit.FilePicker
	dlg         appkit.Dialog
	pickOpenAsk bool
	pickNewBuf  bool
	closeAsk    bool

	// The shared error banner — the inline strip across the
	// top of the document band for open/save failures (banner.go owns the
	// raise/route/resolve half). bannerFresh latches a raise so the marker
	// prints only after the strip's own frame is on scanout.
	banner       appkit.ErrorBanner
	bannerFresh  bool
	offers       []draftRecord
	offering     bool
	draftWarning bool

	// The shared '?' chord-hint overlay — the registry rows
	// for this app's scope plus the seat's globals. hintsEmit latches the
	// open/close edge so the marker prints only after its frame is on the
	// scanout (the bannerFresh discipline).
	hints     appkit.ChordHints
	hintsEmit int // 1 = open receipt pending, 2 = close receipt pending

	// The appkit menubar shares the chrome row — titles at
	// the left, the buffer row and status right of them — and an open menu
	// plates over the document. Every row calls the identical method its
	// chord calls in handleKey. menuOpen tracks the open transition so the
	// `goedit: menu open` receipt prints once.
	mbar     appkit.MenuBar
	menuOpen bool

	// The last staged #a11y v1 body — publishOutline's
	// dedup, so a quiet loop pass costs a compare, never a write.
	a11yLast string

	// The -minimap flag — the document's right-edge column
	// of one pixel row per buffer line, and the press-to-jump arm.
	minimap bool
	// ptrDrag is the live press-drag selection gesture. It is session input
	// state, not document state: the selection itself remains sel+cur.
	ptrDrag bool

	// The quick-open palette. recents is the session MRU
	// (envelope-seeded, open/close-fed); qo is the candidate list built
	// at summon, qoMatch the indices matching the bar's query, qoSel the
	// selection inside it, qoTrunc the bound that stopped the walk.
	recents []string
	qo      []qoItem
	qoMatch []int
	qoSel   int
	qoTrunc string

	// The --prof= profile — the parsed .folded capture,
	// session-wide. Each doc's heatSpans/heatDone maps it per buffer;
	// heatLast dedupes the mapping receipt across recomputes.
	heat     *heatData
	heatLast string
}

// leaseFixture writes a foreign VLEASE1 record before acquisition.
// PID zero makes liveness depend on the timestamp alone. Use a far
// future stamp for live and ts=1 for stale.
func leaseFixture(path, mode string) bool {
	ts := "1"
	if mode == "live" {
		ts = "9999999999"
	} else if mode != "stale" {
		return false
	}
	lp := vi.LeasePathFor(path)
	if lp == "" {
		return false
	}
	// The record's directory may not exist yet (the fixture can run before
	// any acquire); the MODE_DIR create triple's EEXIST is fine.
	h, rc := vi.FileOpen(vi.LeaseDir, vi.ModeWrite|vi.ModeCreate|vi.ModeDir)
	if rc < 0 && rc != -9 {
		vi.ConsoleLine(markerLeaseFixture + mode + " rc=" + vi.Itoa64(rc))
		return false
	}
	if rc >= 0 {
		vi.FileClose(uint32(h))
	}
	rec := "VLEASE1\npid=0\nts=" + ts + "\ntoken=fedcba9876543210\npath=" + path + "\n"
	if rc := vi.WriteFileSafe(lp, []byte(rec)); rc < 0 {
		vi.ConsoleLine(markerLeaseFixture + mode + " rc=" + vi.Itoa64(rc))
		return false
	}
	vi.ConsoleLine(markerLeaseFixture + mode)
	return true
}

// loadGuestTheme applies the persisted theme at boot — the same
// /host/SETTINGS.TXT read every themed Go app does (GOCALC's shape). A
// missing or unreadable file leaves the Dark default standing.
func loadGuestTheme() {
	b, r := vi.ReadFileAll("/host/SETTINGS.TXT", 2048)
	if r < 0 || b == nil {
		return
	}
	_ = theme.ApplySettings(b)
}

func main() {
	loadGuestTheme()
	args := vi.Args()
	path := defaultPath
	diagPath := ""
	profPath := ""
	minimap := false
	if len(args) > 1 && len(args[1]) > 0 {
		path = args[1]
	}
	if len(args) > 2 {
		for _, a := range args[2:] {
			if a == "-heap" {
				heap.Publish(appName, 1)
			}
			if a == "-minimap" {
				minimap = true
			}
			if strings.HasPrefix(a, "--lease-fixture=") {
				leaseFixture(path, strings.TrimPrefix(a, "--lease-fixture="))
			}
			if strings.HasPrefix(a, "--diags=") {
				diagPath = strings.TrimPrefix(a, "--diags=")
			}
			if strings.HasPrefix(a, "--prof=") {
				profPath = strings.TrimPrefix(a, "--prof=")
			}
		}
	}

	// The editor must exist before Init — the seat's
	// restore_answer fires the RestoreState hook INSIDE it, so the blob
	// decodes into the app's own state before the buffer even loads. The
	// decoded path wins over argv: a session re-exec runs the bare bin.
	e := &editor{doc: doc{path: path}, diagsArg: diagPath, minimap: minimap}
	e.buildMenus()
	ta := tabapp.Init(tabapp.Config{
		Name:  appName,
		Title: appTitle,
		X:     32,
		Y:     32,
		W:     natW,
		H:     natH,

		StateVersion: stateAppVer,
		SaveState:    e.saveState,
		RestoreState: e.noteState,
		// The drop target. The seat's opens=text,binary
		// admission already filtered the mime; a delivered payload splices
		// at the caret through the same op path as paste, then repaints —
		// the callback runs inside PollDrag, where no frame is pending.
		DropTarget: func(offer tabapp.DragOffer) {
			e.drop(offer)
			e.draw()
			e.ta.Present()
			e.markStage()
			e.emitStatus()
		},
		// The primary-selection paste sink — a seat
		// delivery (middle-click into this pane, shift+insert focused)
		// splices the bytes at the caret through the same op path.
		SelPaste: func(text []byte) {
			e.selPaste(text)
			e.draw()
			e.ta.Present()
			e.markStage()
			e.emitStatus()
		},
		HandleUndo: func() bool {
			e.undo()
			return true
		},
	})
	if ta == nil {
		vi.ConsoleLine(markerOpenErr + "-1")
		vi.Exit(1)
	}
	e.ta = ta
	vi.ConsoleLine(markerOpen + vi.Itoa64(int64(ta.Win)))
	if ta.TabAware {
		vi.ConsoleLine(markerDeclare)
	} else {
		vi.ConsoleLine("goedit: declare refused")
	}
	// subscribe to the settings bus's theme key. Under a seat that
	// hosts the bus (gotabwm) a GOSET publish reaches pollThemeChange as a
	// kind-15 notice; under the shim or the Zig seat the request fails or
	// is ignored and the boot palette simply stands.
	if settings.Subscribe("theme", uint32(ta.Win), ta.Name) {
		vi.ConsoleLine(markerThemeSub)
	}
	// publish the cursor zones once the bind exists — the seat
	// holds window-local rects, so WIN_RESIZE re-declares below.
	e.declareRegions()

	// The boot buffer is ring slot 0 — materialize the ring after
	// noteState had its say on the path, then load. applyRestored appends
	// whatever buffers the blob's other records restore.
	e.docs = []doc{e.doc}
	e.load()
	// The blob applies to the loaded buffer — staleness, ring replay and
	// caret/selection all land here, before the layout/lease/draw pass.
	e.applyRestored()
	// The .folded capture reads once at open — the named
	// refusals print here; the fns/mapped receipt lands with the first
	// buffer mapping, inside the first draw.
	if profPath != "" {
		e.loadHeat(profPath)
	}
	// The layout is read once, at open: it decides which physical keys are
	// dead. A change made in GOSET while this editor is open applies to the
	// next one; until then an unmapped dead key is ignored, as it always was.
	e.stage.SetLayout(layoutFor(settings.Load()))
	vi.ConsoleLine(markerLayout + string(e.stage.Layout()))
	// The session's advisory write lease. A refusal is reported and
	// the editor stays usable — every save retries the acquire, so a
	// writer that lets go while we edit is honored on the next Ctrl-S.
	if e.path != "" {
		if rc := e.ensureLease(); rc < 0 {
			vi.ConsoleLine(markerLeaseHeld + vi.Itoa64(rc))
		}
	}
	e.findDrafts()
	e.draw()
	ta.Present()
	// The first frame is on the scanout: the gate releases the injected
	// keystrokes on this marker, so the editor is already in its event loop.
	vi.ConsoleLine(markerPresent)
	if e.minimap {
		vi.ConsoleLine(markerMiniOn)
	}
	e.bannerFlush()
	e.emitStatus()

	for {
		// The seat's save notice is a mailbox message, not
		// an input event — answer it each pass so a snapshot/close ask is
		// serviced before the window dies (the GOTABAPP discipline).
		ta.PollStateAsk()
		// seat drag frames for this window — a delivered drop runs
		// DropTarget (which repaints itself) here, one poll per loop turn.
		ta.PollDrag()
		// The ring's dirty aggregate is the window's unsaved bit —
		// a switch to a clean buffer must not clear it while a parked doc
		// still holds edits, and a save on the last dirty doc must.
		e.syncUnsaved()
		if e.checkpointDue(vi.Nanos()) {
			e.draw()
			ta.Present()
			if e.draftWarning {
				vi.ConsoleLine("goedit: draft protection unavailable")
			}
		}
		// seat primary-selection deliveries land the same
		// way; and a selection the user just changed publishes itself the
		// same pass (publishSel diffs, so a quiet pass costs a compare).
		ta.PollSelPaste()
		e.publishSel()
		// The a11y outline rides the same deduped per-pass publish.
		e.publishOutline()
		// A published theme change repaints the frame it applies
		// to, and its receipt prints after that frame is on the scanout —
		// the bannerFresh discipline.
		if key, value, applied := e.pollThemeChange(); applied {
			e.draw()
			ta.Present()
			e.bannerFlush()
			e.emitStatus()
			vi.ConsoleLine(markerThemeRepaint + "key=" + key + " value=" + value)
		}
		ev, r, ok := vi.PollEventRaw()
		if !ok {
			if r < 0 {
				break
			}
			vi.Sleep(1)
			continue
		}
		// Handle the dialog decision before tabapp sees the generic close.
		if ev.Kind == evWinUnsaved {
			e.unsavedExit(ev)
		}
		switch ta.Dispatch(ev) {
		case tabapp.ActionClosed:
			e.releaseAllLeases()
			e.unpublishOutline()
			vi.ConsoleLine(markerClose)
			vi.ConsoleLine(markerOK)
			ta.CloseAndExit(0)
		case tabapp.ActionResized:
			e.declareRegions()
			e.draw()
			ta.Present()
			e.bannerFlush()
			e.emitStatus()
		case tabapp.ActionUndo:
			// The seat's ctrl+z routed here — the same repaint
			// discipline as a handled key.
			if ta.Undo() {
				e.draw()
				ta.Present()
				e.bannerFlush()
				e.markStage()
				e.emitStatus()
				e.hintsFlush()
			}
		case tabapp.ActionNone:
			if e.handle(ev) {
				e.draw()
				ta.Present()
				e.bannerFlush()
				e.markStage()
				e.emitStatus()
				e.hintsFlush()
			}
		}
	}
	// The event loop broke on a poll error — the same exit discipline as the
	// clean paths, so a lease is not left standing on a dead session.
	e.releaseAllLeases()
	e.unpublishOutline()
}

// Unlike vi.ReadFileAll, never return a prefix. Only an open-time ENOENT
// permits creation. Once open, even a full buffer needs a zero-byte read.
var bufRead = readBounded

func readBounded(path string, limit int) ([]byte, int64) {
	h, rc := vi.FileOpen(path, vi.ModeRead)
	if rc < 0 {
		return nil, rc
	}
	defer vi.FileClose(uint32(h))
	var b []byte
	var chunk [4096]byte
	for len(b) <= limit {
		n, rc := vi.FileRead(uint32(h), chunk[:min(len(chunk), limit+1-len(b))])
		if rc == vi.ErrFileNotFound {
			return nil, -vi.ErrEIO
		}
		if rc < 0 {
			return nil, rc
		}
		if n == 0 {
			return b, int64(len(b))
		}
		b = append(b, chunk[:n]...)
	}
	return nil, -vi.ErrENOSPC
}

// The export publish seam — vi.WriteFileSafe in the guest,
// substituted in host tests so the written PDF is inspectable (the same
// shape bufRead takes for the read).
var bufWrite = func(p string, b []byte) int64 {
	return vi.WriteFileSafe(p, b)
}

func (e *editor) load() {
	// A refused boot document leaves an untitled buffer, not a save target.
	e.doc, _ = e.readDoc(e.path)
	e.syncDocs()
}

// Stage the entire document before replacing a live buffer or its lease.
func (e *editor) readDoc(path string) (doc, int64) {
	b, rc := bufRead(path, maxBuffer)
	if rc < 0 {
		vi.ConsoleLine(markerRead + path + " n=0 rc=" + vi.Itoa64(rc))
		if rc != -vi.ErrENOENT {
			msg := "open " + path + " failed rc=" + vi.Itoa64(rc)
			if rc == -vi.ErrENOSPC {
				msg = "File too large: " + path
			}
			e.raiseBanner(msg)
			return doc{}, rc
		}
		b = nil
	} else {
		vi.ConsoleLine(markerRead + path + " n=" + vi.Itoa64(int64(len(b))))
	}
	return doc{path: path, buf: b, base: b, cur: len(b), diskLen: len(b), diskHash: fnv1a64(b)}, rc
}

// layoutFor is the keyboard layout the kernel is translating under: the
// settings file's keyboard_layout, else the compiled default. A value the
// layout package does not know (the kernel refuses it too) is US.
func layoutFor(f settings.File) layout.ID {
	v, _ := f.Effective("keyboard_layout")
	if id, ok := layout.Parse(v); ok {
		return id
	}
	return layout.US
}

// handle is the loop's entry for events that are not window lifecycle. Losing
// focus types a staged accent as its literal, so a sequence abandoned by
// switching tabs is never swallowed.
func (e *editor) handle(ev vi.Event) bool {
	if ev.Kind == vi.EvWinBlur {
		return e.commitAll(e.stage.Flush())
	}
	// A press inside the open banner's strip is the banner's; while
	// the strip stands it owns every press.
	if e.banner.Open && ev.Kind == vi.EvMouseDown {
		return e.bannerPress(int(ev.Arg0), int(ev.Arg1))
	}
	// A press inside the minimap column jumps the caret to that
	// line; the rest of the band is the document's pointer surface.
	if e.minimap && ev.Kind == vi.EvMouseDown {
		if line, ok := e.minimapHit(int(ev.Arg0), int(ev.Arg1)); ok {
			e.minimapJump(line)
			return true
		}
	}
	// A press on the bar (or anywhere while a menu is up) is the
	// bar's — the kit's own convention.
	if ev.Kind == vi.EvMouseDown && (e.mbar.HitTest(int(ev.Arg0), int(ev.Arg1)) || e.mbar.Active) {
		e.mbar.OnClick(int(ev.Arg0), int(ev.Arg1))
		return true
	}
	if ev.Kind == vi.EvMouseDown && e.mouseDown(ev) {
		return true
	}
	if ev.Kind == vi.EvMouseMove && e.mouseMove(ev) {
		return true
	}
	if ev.Kind == vi.EvMouseUp && e.mouseUp(ev) {
		return true
	}
	if ev.Kind == vi.EvMouseScroll {
		return e.handleScroll(ev)
	}
	return e.key(ev)
}

func (e *editor) visibleLines() int {
	n, start := 0, 0
	for i := 0; i <= len(e.buf); i++ {
		if i != len(e.buf) && e.buf[i] != '\n' {
			continue
		}
		if !e.lineHidden(start) {
			n++
		}
		start = i + 1
	}
	return n
}

func (e *editor) viewLines() int {
	h := natH
	if e.ta != nil && int(e.ta.H) > 0 {
		h = int(e.ta.H)
	}
	n := (h - chromeH - 4) / lineH
	if n < 1 {
		n = 1
	}
	if n > maxLines {
		n = maxLines
	}
	return n
}

func (e *editor) maxScrollTop() int {
	m := e.visibleLines() - e.viewLines()
	if m < 0 {
		return 0
	}
	return m
}

func (e *editor) scrollBy(delta int) bool {
	if delta == 0 {
		return false
	}
	next := e.scrollTop + delta
	if next < 0 {
		next = 0
	}
	if m := e.maxScrollTop(); next > m {
		next = m
	}
	if next == e.scrollTop {
		return false
	}
	e.scrollTop = next
	return true
}

// caretVisLine is the caret's row in visible (non-folded) lines — the
// coordinate scrollTop counts.
func (e *editor) caretVisLine() int {
	n, start := 0, 0
	for i := 0; i < e.cur && i < len(e.buf); i++ {
		if e.buf[i] != '\n' {
			continue
		}
		if !e.lineHidden(start) {
			n++
		}
		start = i + 1
	}
	return n
}

// revealCaret pulls the view back over the caret after a wheel scroll parked
// it elsewhere: every caret-moving path calls here so the next arrow, edit,
// find or goto never lands on a line the window is not showing.
func (e *editor) revealCaret() {
	cl := e.caretVisLine()
	if cl < e.scrollTop {
		e.scrollTop = cl
		return
	}
	if cl >= e.scrollTop+e.viewLines() {
		e.scrollTop = cl - e.viewLines() + 1
	}
}

func (e *editor) handleScroll(ev vi.Event) bool {
	if e.banner.Open || e.mbar.Active || e.mbar.Open {
		return false
	}
	s := vi.DecodeScroll(ev)
	if !s.Wheel || s.Axis != vi.ScrollVertical || s.Delta == 0 {
		return false
	}
	switch e.mode {
	case modeHints:
		return e.hints.Move(s.Delta)
	case modeEdit:
		return e.scrollBy(s.Delta)
	default:
		return false
	}
}

// key runs one key-down through the dead-key stage and then, unless the stage
// consumed it, through handleKey. Whatever the stage resolved to is inserted
// first, so a key that ends a sequence without being text (Ctrl-S, Return)
// still finds the accent already in the buffer. It reports whether the frame
// needs a redraw, which a changed pending state also requires.
func (e *editor) key(ev vi.Event) bool {
	if ev.Kind != vi.EvKeyDown {
		return false
	}
	// The open banner owns the keyboard ahead of even the dead-key
	// stage — a pending accent stays pending and no key reaches the
	// document or a bar while the strip stands.
	if e.banner.Open {
		return e.bannerKey(ev)
	}
	before, _ := e.stage.Pending()
	step := e.stage.Feed(layout.Input{
		Usage: ev.Arg0,
		Shift: ev.Flags&vi.ModShift != 0,
		Chord: ev.Flags&(vi.ModCtrl|vi.ModAlt) != 0,
		Sym:   rune(ev.Arg1),
	})
	changed := e.commitAll(step.Commit)
	if after, _ := e.stage.Pending(); after != before {
		changed = true
	}
	if !step.Pass {
		return changed
	}
	return e.handleKey(ev) || changed
}

// commitAll inserts resolved text into the surface that owns the keyboard.
func (e *editor) commitAll(rs []rune) bool {
	changed := false
	for _, r := range rs {
		if e.mode == modeEdit {
			changed = e.insert(r) || changed
		} else if e.mode != modeDiags && e.mode != modePicker && e.mode != modeDialog && e.mode != modeHints {
			changed = e.barAppend(r) || changed
		}
	}
	// A committed accent lands in the palette's query like a typed
	// key — the incremental match re-runs for it too.
	if changed && e.mode == modeQuickOpen {
		e.qoFilter()
	}
	return changed
}

// markStage prints the `stage` marker when an accent becomes pending. Call it
// after the frame that shows the mark was presented.
func (e *editor) markStage() {
	if m := e.stageMarker(); m != "" {
		vi.ConsoleLine(m)
	}
}

// stageMarker is the line markStage prints now, or "" when the pending state
// has not changed since the last one. It is separate so a host test can pin
// the edge without a console (vi.ConsoleLine does not go through the
// syscall-hook seam).
func (e *editor) stageMarker() string {
	a, ok := e.stage.Pending()
	if !ok {
		e.marked = 0
		return ""
	}
	if a == e.marked {
		return ""
	}
	e.marked = a
	return markerStage + a.Name()
}

// handleKey feeds one event to the buffer or to the focused bar, and reports
// whether the frame needs a redraw. The bar chords own the keyboard from ANY
// mode, so a Ctrl-G straight after a find's Return opens the goto bar instead
// of being swallowed as text.
func (e *editor) handleKey(ev vi.Event) bool {
	if ev.Kind != vi.EvKeyDown {
		return false
	}
	// A modal surface owns the whole keyboard while it is up — the
	// bar chords below must not fire under the picker or its guard dialog.
	switch e.mode {
	case modePicker:
		return e.pickerKey(ev)
	case modeDialog:
		return e.dialogKey(ev)
	case modeHints:
		return e.hintsKey(ev)
	}
	// The menubar engages on F10/Alt from any non-modal mode and
	// owns the keyboard while it stands — its rows call the identical
	// methods the chords below dispatch to.
	e.syncMenu()
	if k, ok := appkit.NormalizeKey(ev); ok && e.mbar.OnKey(k) {
		if e.mbar.Open && !e.menuOpen {
			vi.ConsoleLine("goedit: menu open")
		}
		e.menuOpen = e.mbar.Open
		return true
	}
	e.menuOpen = e.mbar.Open
	// '?' opens the chord-hint overlay from the document or
	// the diagnostics panel — the registry's app + seat rows painted over
	// the buffer. A bar keeps '?' as text (a find pattern may literally be
	// '?'); the modals above own the keyboard while they stand.
	if (e.mode == modeEdit || e.mode == modeDiags) && ev.Arg1 == '?' &&
		ev.Flags&(modCtrl|vi.ModAlt) == 0 {
		e.hints = appkit.NewChordHints(appName)
		e.mode = modeHints
		e.hintsEmit = 1
		return true
	}
	if isChord(ev, keyF, keyCtrlF) {
		return e.openBar(modeFind)
	}
	if isChord(ev, keyG, keyCtrlG) {
		return e.openBar(modeGoto)
	}
	if isChord(ev, keyR, keyCtrlR) {
		return e.openBar(modeReplace)
	}
	// Ctrl-E loads the build diagnostics and opens the list panel —
	// a bar-style chord, so it answers from any mode like the bars do.
	if isChord(ev, keyE, keyCtrlE) {
		return e.openErrors()
	}
	// Ctrl-P opens the palette. The seat owns Ctrl-Shift-P.
	if isChord(ev, keyP, keyCtrlP) {
		return e.openQuick()
	}
	switch e.mode {
	case modeFind:
		return e.barKey(ev, e.runFind)
	case modeGoto:
		return e.barKey(ev, e.runGoto)
	case modeReplace:
		return e.replaceBarKey(ev)
	case modeDiags:
		return e.diagsKey(ev)
	case modeQuickOpen:
		return e.qopenKey(ev)
	}
	// Match HID usages so shifted chords stay distinct. tabapp.Dispatch
	// already routes Ctrl-Z to HandleUndo. Binding it here would undo twice.
	if chord(ev, 'z', true) || chord(ev, 'y', false) {
		e.redo()
		return true
	}
	if chord(ev, 'm', true) {
		return e.toggleMark()
	}
	if chord(ev, 'a', false) {
		e.selectAll()
		return true
	}
	// Load diagnostics on first use and step relative to the last landing.
	if chord(ev, 'n', false) {
		return e.stepDiag(1)
	}
	if commaChord(ev) {
		return e.stepDiag(-1)
	}
	if chord(ev, 'x', false) {
		e.cut()
		return true
	}
	if chord(ev, 'c', false) {
		e.copy()
		return true
	}
	if chord(ev, 'v', false) {
		e.paste()
		return true
	}
	// Ctrl-B jumps to the match of the bracket under the
	// caret — unshifted, free in both tab seats (checked against tabwm and
	// gotabwm like Ctrl-R above).
	if chord(ev, 'b', false) {
		return e.jumpMatch()
	}
	// Ctrl-K toggles the innermost brace block at the caret,
	// Ctrl-U unfolds everything — both free in both tab seats, checked like
	// Ctrl-R/Ctrl-B above.
	if chord(ev, 'k', false) {
		return e.toggleFold()
	}
	if chord(ev, 'u', false) {
		return e.clearFolds()
	}
	// Check Save As before isSave, which ignores Shift. Opening a new
	// buffer needs no discard prompt because it preserves the active one.
	if chord(ev, 'o', true) {
		return e.startPickBuf()
	}
	if chord(ev, 'o', false) {
		return e.startPick(false)
	}
	if chord(ev, 's', true) {
		return e.startPick(true)
	}
	if chord(ev, 'w', false) {
		return e.closeBufAsk()
	}
	if ev.Flags&modCtrl != 0 && ev.Flags&vi.ModAlt == 0 {
		switch ev.Arg0 {
		case usagePageDown:
			return e.switchBuf(1)
		case usagePageUp:
			return e.switchBuf(-1)
		}
	}
	if isSave(ev) {
		// A failed Ctrl-S leaves the app alive and the buffer dirty: the
		// error marker is the receipt, and the next Ctrl-S tries again.
		// (Only the dialog's Save choice treats failure as terminal --
		// there the user asked to publish and close.)
		if !e.save() {
			return true
		}
		return true
	}
	if ev.Flags&modCtrl != 0 {
		return false
	}
	// Nav keys move the caret; Shift extends the selection from it, as does
	// a set mark. Alt-nav belongs to the seat, not the document.
	if ev.Flags&vi.ModAlt == 0 {
		extend := ev.Flags&vi.ModShift != 0 || e.markOn
		switch ev.Arg0 {
		case usageLeft:
			e.moveCaret(moveLeft(e.buf, e.cur), extend, "move")
			return true
		case usageRight:
			e.moveCaret(moveRight(e.buf, e.cur), extend, "move")
			return true
		case usageUp:
			e.moveCaret(e.moveLineVis(e.cur, -1), extend, "move")
			return true
		case usageDown:
			e.moveCaret(e.moveLineVis(e.cur, 1), extend, "move")
			return true
		case usageHome:
			e.moveCaret(moveHome(e.buf, e.cur), extend, "move")
			return true
		case usageEnd:
			e.moveCaret(moveEnd(e.buf, e.cur), extend, "move")
			return true
		case usageFwdDel:
			return e.deleteForward()
		}
	}
	if ev.Arg1 == codeBackspace || ev.Arg1 == codeDelete {
		return e.backspace()
	}
	if ch, ok := insertionFor(ev); ok {
		return e.insert(ch)
	}
	return false
}

// chord reports a ctrl+<letter> chord on the letter's HID usage, with the
// arg1 spellings as fallbacks (the letter — either case, since a shifted
// chord capitalizes it — and the ASCII control code). shift pins the Shift
// flag: false refuses the shifted spelling so ctrl-shift-z never re-fires
// undo, true requires it.
func chord(ev vi.Event, letter uint32, shift bool) bool {
	if ev.Kind != vi.EvKeyDown || ev.Flags&modCtrl == 0 {
		return false
	}
	if (ev.Flags&vi.ModShift != 0) != shift {
		return false
	}
	if letter >= 'a' && letter <= 'z' {
		if ev.Arg0 == letter-'a'+0x04 {
			return true
		}
		return ev.Arg1 == letter || ev.Arg1 == letter-'a'+'A' ||
			ev.Arg1 == letter-'a'+1
	}
	return false
}

// isChord reports whether ev is the Ctrl chord for a key, accepting either the
// bare codepoint or its derived control code (the duality isSave has always
// handled).
func isChord(ev vi.Event, key, ctrlCode uint32) bool {
	if ev.Kind != vi.EvKeyDown || ev.Flags&modCtrl == 0 {
		return false
	}
	if ev.Arg1 == key || ev.Arg1 == ctrlCode {
		return true
	}
	// The arg0 usage is the spelling that survives every arg1 encoding.
	return key >= 'a' && key <= 'z' && ev.Arg0 == key-'a'+0x04
}

// isSave reports whether the event is the Ctrl-S save chord.
func isSave(ev vi.Event) bool { return isChord(ev, keyS, keyCtrlS) }

// commaChord reports a ctrl+comma — the ',<' key. chord() matches letters
// only, so the punctuation chord tests the usage column like the
// buffer-paging pair; shift is ignored so ctrl+< steps the same way.
func commaChord(ev vi.Event) bool {
	return ev.Kind == vi.EvKeyDown && ev.Flags&modCtrl != 0 &&
		ev.Flags&vi.ModAlt == 0 && ev.Arg0 == usageComma
}

// openBar focuses a bar with an empty entry — and, for replace, an empty
// second field with the focus back on the pattern. Opening a bar is a mode
// change, so it also closes an open typing run.
func (e *editor) openBar(m inputMode) bool {
	e.mode = m
	e.bar = e.bar[:0]
	e.bar2 = e.bar2[:0]
	e.bar2At = false
	e.hist.breakRun()
	return true
}

// closeBar hands the keyboard back to the document.
func (e *editor) closeBar() {
	e.mode = modeEdit
	e.bar = e.bar[:0]
	e.bar2 = e.bar2[:0]
	e.bar2At = false
}

// startPick asks before replacing a dirty buffer. Save As keeps its contents.
func (e *editor) startPick(save bool) bool {
	if !save && e.dirty {
		e.dlg = appkit.NewConfirm("Unsaved buffer", "Open a file and discard the unsaved changes?")
		e.pickOpenAsk = true
		e.mode = modeDialog
		return true
	}
	e.openPick(save)
	return true
}

// openPick raises the shared picker over the editor's own window. The start
// directory is the buffer's parent; save-as also pretypes the current name.
func (e *editor) openPick(save bool) {
	kind := appkit.PickOpen
	if save {
		kind = appkit.PickSave
	}
	dir := dirOf(e.path)
	if dir == "" {
		dir = "/host"
	}
	e.pick = appkit.NewFilePicker(kind, dir)
	if save {
		e.pick.Input = baseOf(e.path)
	}
	e.mode = modePicker
}

// startPickBuf opens another buffer without discarding the current one.
func (e *editor) startPickBuf() bool {
	e.openPick(false)
	e.pickNewBuf = true
	return true
}

// pickerKey routes one key to the open picker and lands its Result: an open
// re-loads the buffer at the picked path (the session's lease moves with the
// path), a save-as republishes under the picked name, and cancel just hands
// the keyboard back.
func (e *editor) pickerKey(ev vi.Event) bool {
	_, done := e.pick.HandleKey(ev)
	if !done {
		return true
	}
	save := e.pick.Kind == appkit.PickSave
	res := e.pick.Result
	e.mode = modeEdit
	if res == "cancel" {
		e.pickNewBuf = false // a cancelled new-buffer pick forgets its flag
		vi.ConsoleLine(markerPickCancel)
		return true
	}
	if save {
		vi.ConsoleLine(markerPickSave + res)
		// A .pdf name is an export, not a save-as — the session's
		// path and the buffer's dirty state stay with the text file.
		if exportPath(res) {
			e.exportPDF(res)
			return true
		}
		e.saveAs(res)
		return true
	}
	// A new-buffer pick reuses an open path or needs a free slot.
	vi.ConsoleLine(markerPickOpen + res)
	if e.pickNewBuf {
		e.pickNewBuf = false
		e.openBuf(res)
		return true
	}
	d, _ := e.readDoc(res)
	if d.path == "" {
		return true
	}
	e.retireDraft()
	e.releaseLease()
	e.doc = d
	e.pushRecent(res)
	e.ensureLease()
	return true
}

// hintsKey routes one key to the open '?' overlay: Esc (or a second '?')
// closes it back to the document, the nav keys scroll a list longer than
// the plate — every other key is consumed, the modal contract.
func (e *editor) hintsKey(ev vi.Event) bool {
	if _, done := e.hints.HandleKey(ev); done {
		e.mode = modeEdit
		e.hintsEmit = 2
	}
	return true
}

// hintsFlush prints the latched hints receipt after the frame it describes
// is on the scanout — the same post-present discipline bannerFlush keeps.
// The row dump is the serial-readable copy of the plate's content: it is
// built from the registry's own rows, so a hard-coded cheat sheet could
// never produce it.
func (e *editor) hintsFlush() {
	switch e.hintsEmit {
	case 1:
		vi.ConsoleLine(markerHints + "n=" + vi.Itoa64(int64(e.hints.ChordRows())))
		for _, l := range e.hints.RowLines() {
			vi.ConsoleLine(markerHintsRow + l)
		}
	case 2:
		vi.ConsoleLine(markerHints + "close")
	}
	e.hintsEmit = 0
}

// dialogKey routes the discard-confirms: Yes continues into whatever the
// guard was raised for — the picker's replace-open or Ctrl-W's close;
// anything else (No, Escape) returns to the buffer.
func (e *editor) dialogKey(ev vi.Event) bool {
	_, done := e.dlg.HandleKey(ev)
	if !done {
		return true
	}
	yes := e.dlg.Result == "Yes"
	openAsk := e.pickOpenAsk
	closeAsk := e.closeAsk
	e.pickOpenAsk = false
	e.closeAsk = false
	e.mode = modeEdit
	if yes && openAsk {
		e.openPick(false)
	}
	if yes && closeAsk {
		e.closeDoc()
	}
	return true
}

// baseOf is a path's last segment (dirOf's counterpart, already package-local
// for the diagnostics jump).
func baseOf(p string) string {
	if i := strings.LastIndexByte(p, '/'); i >= 0 {
		return p[i+1:]
	}
	return p
}

// barKey handles one key while a find/goto bar owns the keyboard: Return runs
// the bar's action and closes it, Escape closes it without one, backspace
// trims it, and printable codepoints append (bounded by barMax).
func (e *editor) barKey(ev vi.Event, run func()) bool {
	if ev.Flags&modCtrl != 0 {
		return false
	}
	if ev.Arg1 == codeEscape || ev.Arg0 == usageEsc {
		e.closeBar()
		return true
	}
	if ev.Arg1 == codeReturn || ev.Arg1 == codeNewline {
		run()
		return true
	}
	if ev.Arg1 == codeBackspace || ev.Arg1 == codeDelete {
		if len(e.bar) == 0 {
			return false
		}
		_, size := utf8.DecodeLastRune(e.bar)
		e.bar = e.bar[:len(e.bar)-size]
		return true
	}
	if ch, ok := insertionFor(ev); ok {
		return e.barAppend(ch)
	}
	return false
}

// replaceBarKey is the replace bar's two-field variant: Tab moves the
// focus between pattern and replacement, Return replaces the current match,
// Ctrl-A replaces all, and the rest follows barKey's rules.
func (e *editor) replaceBarKey(ev vi.Event) bool {
	if ev.Arg1 == codeEscape || ev.Arg0 == usageEsc {
		e.closeBar()
		return true
	}
	if ev.Arg0 == usageTab && ev.Flags&modCtrl == 0 {
		e.bar2At = !e.bar2At
		return true
	}
	if chord(ev, 'a', false) {
		e.runReplaceAll()
		return true
	}
	if ev.Flags&modCtrl != 0 {
		return false
	}
	if ev.Arg1 == codeReturn || ev.Arg1 == codeNewline {
		e.runReplace()
		return true
	}
	if ev.Arg1 == codeBackspace || ev.Arg1 == codeDelete {
		dst := &e.bar
		if e.bar2At {
			dst = &e.bar2
		}
		if len(*dst) == 0 {
			return false
		}
		_, size := utf8.DecodeLastRune(*dst)
		*dst = (*dst)[:len(*dst)-size]
		return true
	}
	if ch, ok := insertionFor(ev); ok {
		return e.barAppend(ch)
	}
	return false
}

// barAppend adds one scalar to the focused bar field — replace's Tab picks
// between them — bounded by barMax.
func (e *editor) barAppend(ch rune) bool {
	dst := &e.bar
	if e.mode == modeReplace && e.bar2At {
		dst = &e.bar2
	}
	if len(*dst)+utf8.RuneLen(ch) > barMax {
		return false
	}
	*dst = append(*dst, []byte(string(ch))...)
	return true
}

// runFind closes the bar and selects the case-sensitive match so the next
// edit replaces it. A miss leaves the caret in place. Empty input is silent.
func (e *editor) runFind() {
	pat := e.bar
	e.mode, e.bar = modeEdit, e.bar[:0]
	if len(pat) == 0 {
		return
	}
	e.pushFind(pat)
	total, ordinal, off := find.From(e.buf, pat, e.cur)
	if off < 0 {
		vi.ConsoleLine(findMissMarker(pat))
		return
	}
	e.hist.breakRun()
	e.sel, e.selSet, e.markOn = off+len(pat), true, false
	e.cur = off
	vi.ConsoleLine(findMarker(pat, ordinal, total))
	e.unfoldAt(off, "find")
	e.revealCaret()
}

// runGoto runs the goto bar's Return: move the caret to 1-based line n and
// report where that is, or how many lines the buffer actually has. An empty,
// non-digit, zero or over-long entry reports nothing (the Zig app's rule).
func (e *editor) runGoto() {
	digits := e.bar
	e.mode, e.bar = modeEdit, e.bar[:0]
	n, ok := parseLine(digits)
	if !ok {
		return
	}
	e.pushGoto(n)
	off := lineOffset(e.buf, n)
	if off < 0 {
		vi.ConsoleLine(gotoMissMarker(n, countLines(e.buf)))
		return
	}
	e.hist.breakRun()
	e.selSet, e.markOn = false, false
	e.cur = off
	vi.ConsoleLine(gotoMarker(n, off))
	e.unfoldAt(off, "goto")
	e.revealCaret()
}

// saveAllDirty is the Save choice's publish pass: every dirty
// buffer in ring order, through the active doc's save path so each one
// takes its lease, writes and reports like a Ctrl-S. False when any save
// failed — the caller keeps the non-zero exit.
func (e *editor) saveAllDirty() bool {
	published := true
	e.syncDocs()
	for i := 0; i < len(e.docs); i++ {
		if !e.docs[i].dirty {
			continue
		}
		e.activateDoc(i)
		if !e.save() {
			published = false
		}
		e.syncDocs()
	}
	return published
}

// Only WIN_UNSAVED conveys consent to save or discard. WIN_CLOSE alone
// must not publish the buffer or retire its draft.
func (e *editor) unsavedExit(ev vi.Event) {
	published := true
	switch ev.Arg0 {
	case 0:
		// Checkpoint any remaining dirty buffers before exiting on failure.
		published = e.saveAllDirty()
		if !published {
			now := vi.Nanos()
			for i := range e.docList() {
				d := e.liveDoc(i)
				if d.dirty {
					d.draft.due = now
				}
			}
			e.checkpointDue(now)
		}
	case 1:
		for i := range e.docList() {
			e.activateDoc(i)
			e.retireDraft()
		}
	default: // Cancel or an unrecognized choice.
		return
	}
	e.releaseAllLeases()
	e.unpublishOutline()
	vi.ConsoleLine(markerUnsaved)
	vi.ConsoleLine(markerClose)
	if !published {
		// A failed Save must not report a clean exit.
		e.ta.CloseAndExit(1)
	}
	vi.ConsoleLine(markerOK)
	e.ta.CloseAndExit(0)
}

// insertionFor maps a key event to the Unicode scalar it inserts. The kernel
// puts the decoded codepoint in arg1 (ADR 0014); Return becomes a newline.
func insertionFor(ev vi.Event) (rune, bool) {
	if ev.Kind != vi.EvKeyDown || ev.Flags&modCtrl != 0 {
		return 0, false
	}
	if ev.Arg1 == codeReturn || ev.Arg1 == codeNewline {
		return '\n', true
	}
	if (ev.Arg1 >= 0x20 && ev.Arg1 < 0x7f || ev.Arg1 >= 0xa0) &&
		ev.Arg1 <= utf8.MaxRune &&
		(ev.Arg1 < 0xd800 || ev.Arg1 > 0xdfff) {
		return rune(ev.Arg1), true
	}
	return 0, false
}

// --- selection -----------------------------------------------------------
// The selection is an anchor (sel) plus the caret — nothing else.
// selRange is the only reader; every editor state it draws from or splices
// goes through it, so "what is selected" has exactly one definition.

// selRange returns [lo,hi) when a selection is pinned and non-empty.
func (e *editor) selRange() (lo, hi int, ok bool) {
	e.clampCaret()
	if !e.selSet || e.sel == e.cur {
		return 0, 0, false
	}
	lo, hi = e.sel, e.cur
	if lo > hi {
		lo, hi = hi, lo
	}
	if lo < 0 {
		lo = 0
	}
	if hi > len(e.buf) {
		hi = len(e.buf)
	}
	return lo, hi, lo < hi
}

// selBytes returns a COPY of the selected bytes — the clipboard stores
// bytes, not aliases, and a cut splices the buffer out from under them.
func (e *editor) selBytes() ([]byte, bool) {
	lo, hi, ok := e.selRange()
	if !ok {
		return nil, false
	}
	return append([]byte{}, e.buf[lo:hi]...), true
}

// moveCaret lands the caret at to. With extend (a Shift modifier or the
// ctrl-shift-m mark) the selection grows from its anchor; without it the
// selection collapses. Either way a caret move closes an open run.
// Open every fold hiding the new caret position. The reason identifies
// the operation that moved it.
func (e *editor) moveCaret(to int, extend bool, reason string) {
	e.clampCaret()
	if to < 0 {
		to = 0
	}
	if to > len(e.buf) {
		to = len(e.buf)
	}
	e.hist.breakRun()
	if extend {
		if !e.selSet {
			e.sel, e.selSet = e.cur, true
		}
	} else {
		e.selSet, e.markOn = false, false
	}
	e.cur = to
	e.unfoldAt(to, reason)
	e.revealCaret()
}

// selectAll is Ctrl-A in the document: anchor at 0, caret at the end.
func (e *editor) selectAll() {
	e.hist.breakRun()
	e.sel, e.selSet, e.markOn = 0, true, false
	e.cur = len(e.buf)
	e.revealCaret()
}

// toggleMark is Ctrl-Shift-M: with the mark set, plain arrows extend the
// selection — the runner's chord table cannot spell shift+arrow, so this is
// the live seat's selection gesture; clearing the mark drops the selection.
func (e *editor) toggleMark() bool {
	e.markOn = !e.markOn
	if !e.markOn {
		e.selSet = false
		vi.ConsoleLine(markerMark + "clear")
	} else {
		vi.ConsoleLine(markerMark + "set")
	}
	return true
}

// --- bounded undo/redo ----------------------------------------------------
// applyOp is the ONE path a document edit takes: splice, caret, record. Runs
// merge inside push(); every other caller-facing path (moves, mode changes,
// clipboard ops, undo/redo) calls hist.breakRun() first so a run only ever
// joins truly consecutive keystrokes.
func (e *editor) applyOp(o editOp, cur int) {
	e.buf = applySplices(e.buf, o.sp, false)
	e.shiftFolds(o.sp, false)
	e.heatDone = false // splices move declarations; remap on next paint
	e.cur = cur
	e.revealCaret()
	e.hist.push(o)
	e.selSet, e.markOn = false, false
	e.markDirty()
}

// undo reverts the newest op and parks the caret at the END of the reverted
// region's old text — the position a fresh find-from-caret scans past. An
// empty stack prints the `none` variant the gates count separately.
func (e *editor) undo() {
	o, ok := e.hist.popUndo()
	if !ok {
		vi.ConsoleLine(markerUndo + "none")
		return
	}
	e.buf = applySplices(e.buf, o.sp, true)
	e.shiftFolds(o.sp, true)
	e.heatDone = false
	e.cur = o.sp[0].pos + len(o.sp[0].old)
	e.selSet, e.markOn = false, false
	e.markDirty()
	vi.ConsoleLine(markerUndo + "n=" + vi.Itoa64(int64(len(e.hist.undo))) +
		" cur=" + vi.Itoa64(int64(e.cur)))
	e.unfoldAt(e.cur, "undo")
	e.revealCaret()
}

// redo reapplies the newest undone op, caret after its inserted text.
func (e *editor) redo() {
	o, ok := e.hist.popRedo()
	if !ok {
		vi.ConsoleLine(markerRedo + "none")
		return
	}
	e.buf = applySplices(e.buf, o.sp, false)
	e.shiftFolds(o.sp, false)
	e.heatDone = false
	// Caret after the last splice's inserted text — in APPLIED-buffer
	// coordinates, so shift the original pos by the earlier splices' delta.
	shift := 0
	for _, s := range o.sp[:len(o.sp)-1] {
		shift += len(s.ins) - len(s.old)
	}
	last := o.sp[len(o.sp)-1]
	e.cur = last.pos + shift + len(last.ins)
	e.selSet, e.markOn = false, false
	e.markDirty()
	vi.ConsoleLine(markerRedo + "n=" + vi.Itoa64(int64(len(e.hist.redo))) +
		" cur=" + vi.Itoa64(int64(e.cur)))
	e.unfoldAt(e.cur, "redo")
	e.revealCaret()
}

// --- clipboard ------------------------------------------------------------
// Use the system clipboard even when access is denied. Report the kernel
// error so callers can distinguish a refusal from an empty clipboard.

// copy stages the selection; it never touches the buffer.
func (e *editor) copy() {
	b, ok := e.selBytes()
	if !ok {
		vi.ConsoleLine(markerCopy + "none")
		return
	}
	n, r := clipWrite(vsys.ClipText, b)
	if r < 0 {
		vi.ConsoleLine(markerCopy + "rc=" + vi.Itoa64(r))
		return
	}
	vi.ConsoleLine(markerCopy + "n=" + vi.Itoa64(int64(n)))
}

// cut is copy plus the delete splice; a refused write leaves the buffer
// alone (the bytes stay where they were, selection included).
func (e *editor) cut() {
	lo, hi, ok := e.selRange()
	if !ok {
		vi.ConsoleLine(markerCut + "none")
		return
	}
	n, r := clipWrite(vsys.ClipText, e.buf[lo:hi])
	if r < 0 {
		vi.ConsoleLine(markerCut + "rc=" + vi.Itoa64(r))
		return
	}
	old := append([]byte{}, e.buf[lo:hi]...)
	e.applyOp(editOp{kind: opEdit, sp: []splice{{pos: lo, old: old}}}, lo)
	vi.ConsoleLine(markerCut + "n=" + vi.Itoa64(int64(n)))
}

// paste splices the clipboard at the caret — over the selection when one is
// pinned, so paste-over-selection is one undoable op too. The typed read's
// class rules the splice: the text shapes (plain, uri-list, html, csv — all
// valid-UTF-8 bodies) are text the buffer can hold; an image or unnamed
// payload is refused BY NAME, because splicing it would drop undecodable
// bytes into a text buffer and call them content.
func (e *editor) paste() {
	mime, b, r := clipRead()
	if r < 0 {
		vi.ConsoleLine(markerPaste + "rc=" + vi.Itoa64(r))
		return
	}
	if len(b) == 0 {
		vi.ConsoleLine(markerPaste + "empty")
		return
	}
	if !strings.HasPrefix(mime, "text/") {
		vi.ConsoleLine(markerPaste + "refused " + mime)
		return
	}
	e.clampCaret()
	pos := e.cur
	var old []byte
	if lo, hi, ok := e.selRange(); ok {
		pos = lo
		old = append([]byte{}, e.buf[lo:hi]...)
	}
	if splicedLen(len(e.buf), []splice{{pos: pos, old: old, ins: b}}, false) > maxBuffer {
		vi.ConsoleLine(markerPaste + "rc=" + vi.Itoa64(-vsys.ErrENOMEM))
		return
	}
	e.applyOp(editOp{kind: opEdit, sp: []splice{{pos: pos, old: old, ins: b}}}, pos+len(b))
	vi.ConsoleLine(markerPaste + "n=" + vi.Itoa64(int64(len(b))))
}

// drop replaces the selection in one undoable edit, like paste.
// A nil payload means the seat supplied no envelope.
func (e *editor) drop(offer tabapp.DragOffer) {
	b := offer.Blob
	if b == nil {
		vi.ConsoleLine(markerDrop + "no-payload")
		return
	}
	if len(b) == 0 {
		vi.ConsoleLine(markerDrop + "empty")
		return
	}
	e.clampCaret()
	pos := e.cur
	var old []byte
	if lo, hi, ok := e.selRange(); ok {
		pos = lo
		old = append([]byte{}, e.buf[lo:hi]...)
	}
	if splicedLen(len(e.buf), []splice{{pos: pos, old: old, ins: b}}, false) > maxBuffer {
		vi.ConsoleLine(markerDrop + "rc=" + vi.Itoa64(-vsys.ErrENOMEM))
		return
	}
	e.applyOp(editOp{kind: opEdit, sp: []splice{{pos: pos, old: old, ins: b}}}, pos+len(b))
	vi.ConsoleLine(markerDrop + offer.Mime + " n=" + vi.Itoa64(int64(len(b))))
}

// --- primary selection ---------------------------------------
// The seat owns the PRIMARY buffer; this app publishes its selection on
// change and splices a delivered paste at the caret. Both directions are
// gated by the manifest's selection=primary — the app speaks either way
// and the seat's refusal is the opt-out, so the code below never checks
// the cap itself.

// selPub records the last-published range so publishSel only spends an RPC
// on a real change. A cleared selection is never published — PRIMARY keeps
// the LAST selection, not the current caret state.
var (
	selPubLo, selPubHi int
	selPubOK           bool
)

// publishSel pushes the live selection to the seat's primary buffer when
// it changed since the last publish. One compare per loop pass is the
// whole idle cost; an RPC (stage + kind-27) fires only on a new non-empty
// range. A refused ack (cap off, oversize) just means no publish — the
// next change tries again, and the marker names the attempt honestly.
func (e *editor) publishSel() {
	if e.ta == nil || !e.ta.TabAware {
		return
	}
	lo, hi, ok := e.selRange()
	if !ok {
		return
	}
	if selPubOK && lo == selPubLo && hi == selPubHi {
		return
	}
	b := append([]byte{}, e.buf[lo:hi]...)
	if vi.SelPublish(uint32(e.ta.Win), b, appName) {
		selPubOK, selPubLo, selPubHi = true, lo, hi
		vi.ConsoleLine(markerSelPub + "n=" + vi.Itoa64(int64(len(b))))
	}
}

// selPaste splices a seat-delivered primary paste at the caret — the
// paste()/drop() shape again: over the selection when one is pinned, one
// undoable op, the marker naming the byte count it actually took.
func (e *editor) selPaste(b []byte) {
	if len(b) == 0 {
		vi.ConsoleLine(markerSelPaste + "empty")
		return
	}
	e.clampCaret()
	pos := e.cur
	var old []byte
	if lo, hi, ok := e.selRange(); ok {
		pos = lo
		old = append([]byte{}, e.buf[lo:hi]...)
	}
	if splicedLen(len(e.buf), []splice{{pos: pos, old: old, ins: b}}, false) > maxBuffer {
		vi.ConsoleLine(markerSelPaste + "rc=" + vi.Itoa64(-vsys.ErrENOMEM))
		return
	}
	e.applyOp(editOp{kind: opEdit, sp: []splice{{pos: pos, old: old, ins: b}}}, pos+len(b))
	vi.ConsoleLine(markerSelPaste + "n=" + vi.Itoa64(int64(len(b))))
}

// --- status line ----------------------------------------------------------

// statusText is the chrome row's right-aligned status AND the serial
// marker's body: `line=L/T col=C [sel=N] [err=I/N] [*]` — one rule, two
// readers.
func (e *editor) statusText() string {
	line, col := caretLineCol(e.buf, e.cur)
	s := "line=" + vi.Itoa64(int64(line)) + "/" + vi.Itoa64(int64(countLines(e.buf))) +
		" col=" + vi.Itoa64(int64(col))
	if lo, hi, ok := e.selRange(); ok {
		s += " sel=" + vi.Itoa64(int64(hi-lo))
	}
	// The diagnostics count rides the status line while a list is
	// loaded — `err=N` before a landing, `err=I/N` once jumpDiag selected
	// a row (diagsSel is also the last-jumped index).
	if len(e.diags) > 0 {
		s += " err="
		if e.diagsSel >= 0 {
			s += vi.Itoa64(int64(e.diagsSel+1)) + "/"
		}
		s += vi.Itoa64(int64(len(e.diags)))
	}
	// The live fold count rides the status only while folds exist,
	// so a foldless session's status text is byte-identical to before.
	if len(e.folds) > 0 {
		s += " fold=" + vi.Itoa64(int64(len(e.folds)))
	}
	if e.dirty {
		s += " *"
	}
	return s
}

// emitStatus publishes the status line on its edges: the serial marker fires
// only when the text changed, so a caret walk prints once per landing, not
// once per key.
func (e *editor) emitStatus() {
	s := e.statusText()
	if s == e.status {
		return
	}
	e.status = s
	vi.ConsoleLine(markerStatus + s)
}

// --- replace ---------------------------------------------------------------

// runReplace replaces the match find would land on — same scan, same ordinal
// — then parks the caret after the replacement.
func (e *editor) runReplace() {
	pat := append([]byte{}, e.bar...)
	repl := append([]byte{}, e.bar2...)
	e.closeBar()
	if len(pat) == 0 {
		vi.ConsoleLine(markerRepl + "' -> '" + string(repl) + "' no-pattern")
		return
	}
	total, ordinal, off := find.From(e.buf, pat, e.cur)
	if off < 0 {
		vi.ConsoleLine(markerRepl + string(pat) + "' -> '" + string(repl) + "' no-match")
		return
	}
	old := append([]byte{}, e.buf[off:off+len(pat)]...)
	if len(e.buf)-len(old)+len(repl) > maxBuffer {
		vi.ConsoleLine(markerRepl + string(pat) + "' -> '" + string(repl) +
			"' rc=" + vi.Itoa64(-vsys.ErrENOMEM))
		return
	}
	e.hist.breakRun()
	e.applyOp(editOp{kind: opEdit, sp: []splice{{pos: off, old: old, ins: repl}}}, off+len(repl))
	vi.ConsoleLine(markerRepl + string(pat) + "' -> '" + string(repl) + "' hit=" +
		vi.Itoa64(int64(ordinal)) + "/" + vi.Itoa64(int64(total)))
	e.unfoldAt(e.cur, "replace")
}

// runReplaceAll splices every match in one op — a single Ctrl-Z reverts the
// whole pass. n equals find's total for the same pattern: both walk the same
// non-overlapping scan, and the splices are computed against the ORIGINAL
// buffer so a replacement containing the pattern cannot re-match itself.
func (e *editor) runReplaceAll() {
	pat := append([]byte{}, e.bar...)
	repl := append([]byte{}, e.bar2...)
	e.closeBar()
	if len(pat) == 0 {
		vi.ConsoleLine(markerReplAll + "' -> '" + string(repl) + "' no-pattern")
		return
	}
	sp := replaceAllSplices(e.buf, pat, repl)
	if len(sp) == 0 {
		vi.ConsoleLine(markerReplAll + string(pat) + "' -> '" + string(repl) + "' n=0")
		return
	}
	if splicedLen(len(e.buf), sp, false) > maxBuffer {
		vi.ConsoleLine(markerReplAll + string(pat) + "' -> '" + string(repl) +
			"' rc=" + vi.Itoa64(-vsys.ErrENOMEM))
		return
	}
	e.hist.breakRun()
	e.applyOp(editOp{kind: opEdit, sp: sp}, sp[0].pos+len(repl))
	vi.ConsoleLine(markerReplAll + string(pat) + "' -> '" + string(repl) +
		"' n=" + vi.Itoa64(int64(len(sp))))
	e.unfoldAt(e.cur, "replace")
}

// insert splices one UTF-8 encoded scalar at the byte caret and marks the
// buffer dirty (the dirty marker prints once, on the first edit). Over a
// selection the delete+insert is one composite op, so one Ctrl-Z restores
// the selected text AND removes the typed rune.
func (e *editor) insert(ch rune) bool {
	encoded := []byte(string(ch))
	e.clampCaret()
	if lo, hi, ok := e.selRange(); ok {
		if len(e.buf)-(hi-lo)+len(encoded) > maxBuffer {
			return false
		}
		old := append([]byte{}, e.buf[lo:hi]...)
		e.applyOp(editOp{kind: opEdit, sp: []splice{{pos: lo, old: old, ins: encoded}}}, lo+len(encoded))
		return true
	}
	if len(e.buf)+len(encoded) > maxBuffer {
		return false
	}
	e.applyOp(editOp{kind: opInsRun, sp: []splice{{pos: e.cur, ins: encoded}}}, e.cur+len(encoded))
	return true
}

// backspace removes the Unicode scalar before the byte caret — or the whole
// selection, as one op.
func (e *editor) backspace() bool {
	e.clampCaret()
	if lo, hi, ok := e.selRange(); ok {
		old := append([]byte{}, e.buf[lo:hi]...)
		e.applyOp(editOp{kind: opEdit, sp: []splice{{pos: lo, old: old}}}, lo)
		return true
	}
	if e.cur == 0 {
		return false
	}
	prev := moveLeft(e.buf, e.cur)
	old := append([]byte{}, e.buf[prev:e.cur]...)
	e.applyOp(editOp{kind: opDelRun, sp: []splice{{pos: prev, old: old}}}, prev)
	return true
}

// deleteForward is the Del key — the same run merge, forward direction.
func (e *editor) deleteForward() bool {
	e.clampCaret()
	if lo, hi, ok := e.selRange(); ok {
		old := append([]byte{}, e.buf[lo:hi]...)
		e.applyOp(editOp{kind: opEdit, sp: []splice{{pos: lo, old: old}}}, lo)
		return true
	}
	if e.cur >= len(e.buf) {
		return false
	}
	next := moveRight(e.buf, e.cur)
	old := append([]byte{}, e.buf[e.cur:next]...)
	e.applyOp(editOp{kind: opDelRun, sp: []splice{{pos: e.cur, old: old}}}, e.cur)
	return true
}

// clampCaret keeps the caret inside the buffer, so a buffer that shrank under
// it (a host test builds an editor by hand) cannot make an index panic.
func (e *editor) clampCaret() {
	if e.cur < 0 {
		e.cur = 0
	}
	if e.cur > len(e.buf) {
		e.cur = len(e.buf)
	}
}

func (e *editor) markDirty() {
	e.draft.changed(draftNow())
	if e.dirty {
		return
	}
	e.dirty = true
	vi.ConsoleLine(markerDirty)
}

// syncUnsaved pushes the ring's dirty aggregate to the window's slot-53
// unsaved bit — ON while any open buffer holds edits, OFF when the last
// one saves or closes. The diff latch keeps the syscall off the keystroke
// path: a quiet pass costs one slice walk, a transition costs one call.
func (e *editor) syncUnsaved() {
	on := false
	for _, d := range e.docList() {
		if d.dirty {
			on = true
			break
		}
	}
	if on == e.unsavedSent {
		return
	}
	e.unsavedSent = on
	vi.WinSetUnsaved(int(e.winID()), on)
}

// save reports whether the whole buffer reached the share. Callers must
// not report a clean exit on failure. Use crash-safe publication rather
// than truncating the live path. Conflict copies must not overwrite files.
func (e *editor) save() bool {
	return e.saveAs(e.path)
}

func (e *editor) saveAs(path string) bool {
	if path == "" {
		e.raiseBanner("No file open. Use Save As.")
		return false
	}
	target := &e.doc
	if path != e.path {
		if e.docIndex(path) >= 0 {
			e.raiseBanner("Already open: " + path)
			return false
		}
		target = &doc{path: path}
	}
	// format-on-save — a .go buffer is formatted before the publish
	// (a format error leaves it alone and shows the diagnostic). Either
	// way the write below still decides the save.
	e.formatGo(path)
	if rc := ensureLeaseOf(target); rc < 0 {
		vi.ConsoleLine(markerSaveErr + path + " " + vi.Itoa64(rc))
		e.raiseBanner("save " + path + " refused rc=" + vi.Itoa64(rc))
		return false
	}
	var rc int64
	if e.draft.copyOf != "" && path == e.path {
		_, rc = vi.WriteFileNoOverwriteAny([]string{path}, e.buf)
	} else {
		if e.draft.restored && path == e.path {
			if _, same := unchangedSource(path, e.diskLen, e.diskHash); !same {
				e.raiseBanner("Original changed. Use Save As.")
				return false
			}
		}
		rc = vi.WriteFileSafe(path, e.buf)
	}
	if rc < 0 {
		vi.ConsoleLine(markerSaveErr + path + " " + vi.Itoa64(rc))
		e.raiseBanner("save " + path + " failed rc=" + vi.Itoa64(rc))
		if target != &e.doc {
			releaseLeaseOf(target)
		}
		return false
	}
	e.retireDraft()
	if target != &e.doc {
		e.releaseLease()
		e.path, e.lease = path, target.lease
	}
	e.dirty = false
	e.diskLen = len(e.buf)
	e.diskHash = fnv1a64(e.buf)
	vi.ConsoleLine(markerSaved + e.path + " n=" + vi.Itoa64(int64(len(e.buf))))
	return true
}

// The lease pair lives in ring.go with the ring: ensureLease/releaseLease
// operate on the active doc, ensureLeaseOf/releaseLeaseOf on any doc, and
// releaseAllLeases is the exit path for the whole ring.

// findMarker is the find bar's serial result, in the Zig app's exact shape:
// the ordinal is 1-based among all matches.
func findMarker(pat []byte, ordinal, total int) string {
	return markerFind + string(pat) + "' hit=" + vi.Itoa64(int64(ordinal)) + "/" + vi.Itoa64(int64(total))
}

// findMissMarker is the find bar's no-match shape.
func findMissMarker(pat []byte) string {
	return markerFind + string(pat) + "' no-match"
}

// gotoMarker is the goto bar's success shape.
func gotoMarker(line, offset int) string {
	return markerGoto + vi.Itoa64(int64(line)) + " offset=" + vi.Itoa64(int64(offset))
}

// gotoMissMarker is the goto bar's beyond-the-buffer shape.
func gotoMissMarker(line, lines int) string {
	return markerGoto + vi.Itoa64(int64(line)) + " miss lines=" + vi.Itoa64(int64(lines))
}

// countLines is the number of '\n'-separated lines. An empty buffer is one
// empty line, and a trailing newline opens a final empty one - the Zig app's
// count_lines rule verbatim, because the goto bar reports it.
func countLines(buf []byte) int {
	n := 1
	for _, b := range buf {
		if b == '\n' {
			n++
		}
	}
	return n
}

// lineOffset is the byte offset where 1-based line n starts (0 for line 1), or
// -1 when the buffer has fewer than n lines.
func lineOffset(buf []byte, n int) int {
	if n < 1 {
		return -1
	}
	if n == 1 {
		return 0
	}
	line := 1
	for i, b := range buf {
		if b != '\n' {
			continue
		}
		line++
		if line == n {
			return i + 1
		}
	}
	return -1
}

// parseLine accepts up to five digits for a one-based line number.
// Invalid input produces no result marker.
func parseLine(digits []byte) (int, bool) {
	if len(digits) == 0 || len(digits) > gotoDigitsMax {
		return 0, false
	}
	v := 0
	for _, c := range digits {
		if c < '0' || c > '9' {
			return 0, false
		}
		v = v*10 + int(c-'0')
		if v > 99999 {
			return 0, false
		}
	}
	if v == 0 {
		return 0, false
	}
	return v, true
}

// Layout constants for the frame.
const (
	chromeH    = 24
	lineH      = 10
	maxLines   = 64
	textOrigin = 6
	caretW     = 2
)

// draw repaints the frame: a chrome bar with the path, the buffer line by
// line through the text surface, the caret, and the focused bar's label.
func (e *editor) draw() {
	w, h := int(e.ta.W), int(e.ta.H)
	if w <= 0 || h <= 0 {
		w, h = natW, natH
	}
	tok := theme.Current
	e.fill(0, 0, w, chromeH, tok.ChromeBg)
	e.fill(0, chromeH, w, h-chromeH, tok.Bg)

	adv := font.Advance(1)
	// Reserve room for the status text before sizing the buffer tabs.
	status := e.statusText()
	if e.draftWarning {
		status = "Draft protection unavailable"
	}
	sw := utf8.RuneCountInString(status) * adv
	if sw < w-textOrigin {
		e.drawText(w-textOrigin-sw, 8, status, tok.InkMuted)
	}
	// A staged accent belongs to the surface that owns the keyboard, so
	// the document shows it only in edit mode; a bar shows it below.
	pre := e.stage.Preedit()
	inDoc := pre != "" && e.mode == modeEdit

	slo, shi, selOn := e.selRange()
	// The caret bracket's match cell — one scan per paint, and only
	// while the caret sits on a bracket (matchCell refuses otherwise).
	mOff, mOK := e.matchCell()
	y := chromeH + 4
	// The profile gutter — one 4-px strip per painted line that
	// falls inside a matched function's span. The lazy getter computes
	// (and reports) the map once per buffer state.
	heatSpans := e.gutter()
	// line is the painted (visible) row; hidden fold lines are
	// skipped without consuming a row, so a folded block reads as its
	// opening line plus a `{...}` tail and the close line follows it.
	synBase, synEnd := e.visibleByteRange()
	var synCls []byte
	if isGoPath(e.path) && synEnd > synBase {
		synCls = classifyGoViewport(e.buf, synBase, synEnd)
	}
	top := e.scrollTop
	if maxTop := e.maxScrollTop(); top > maxTop {
		top = maxTop
	}
	if top < 0 {
		top = 0
	}
	visIdx, line, start := 0, 0, 0
	caretRow, caretCol := -1, 0
	for i := 0; i <= len(e.buf); i++ {
		if i != len(e.buf) && e.buf[i] != '\n' {
			continue
		}
		if e.lineHidden(start) {
			start = i + 1
			continue
		}
		if visIdx < top {
			visIdx++
			start = i + 1
			continue
		}
		visIdx++
		if line >= maxLines {
			break
		}
		if b := heatAt(heatSpans, start); b >= 0 {
			e.fill(heatX, y, heatW, 8, colHeat[b])
		}
		// The selection paints UNDER this row's text: the cells of the
		// [start,i) byte range the [slo,shi) selection covers, plus one cell
		// for a covered newline so a selection trailing a line still reads.
		if selOn {
			loB, hiB := slo, shi
			if loB < start {
				loB = start
			}
			if hiB > i {
				hiB = i
			}
			c0, c1 := -1, -1
			if loB < hiB {
				c0 = utf8.RuneCount(e.buf[start:loB])
				c1 = utf8.RuneCount(e.buf[start:hiB])
				if shi > i && i < len(e.buf) && hiB == i {
					c1++ // the covered newline's cell
				}
			} else if loB == i && shi > i && i < len(e.buf) {
				c0 = utf8.RuneCount(e.buf[start:i])
				c1 = c0 + 1 // a selection starting exactly on the newline
			}
			if c0 >= 0 {
				e.fill(textX(c0), y, (c1-c0)*adv, 8, tok.Selection)
			}
		}
		// The match paints under this row's text too, the selection's own
		// trick: the bracket's cell, teal, so the pair reads at a glance.
		if mOK && mOff >= start && mOff < i {
			mc := utf8.RuneCount(e.buf[start:mOff])
			e.fill(textX(mc), y, adv, 8, colMatch)
		}
		onCaret := e.cur >= start && e.cur <= i
		if inDoc && onCaret {
			// The accent is drawn where it will land, and the text after the
			// caret moves right one cell, as it will when the accent commits.
			col := utf8.RuneCount(e.buf[start:e.cur])
			if synCls != nil {
				e.drawGoRange(textX(0), y, start, e.cur, synBase, synCls)
				e.drawPreedit(textX(col), y, pre)
				e.drawGoRange(textX(col+1), y, e.cur, i, synBase, synCls)
			} else {
				e.drawText(textX(0), y, string(e.buf[start:e.cur]), tok.Ink)
				e.drawPreedit(textX(col), y, pre)
				e.drawText(textX(col+1), y, string(e.buf[e.cur:i]), tok.Ink)
			}
		} else if i > start {
			if synCls != nil {
				e.drawGoRange(textX(0), y, start, i, synBase, synCls)
			} else {
				e.drawText(textX(0), y, string(e.buf[start:i]), tok.Ink)
			}
		}
		// A fold's opening line carries the `{...}` tail a cell past
		// its text — muted, so it reads as an annotation, not buffer bytes.
		if e.foldOnLine(start, i) >= 0 {
			tx := textX(utf8.RuneCount(e.buf[start:i]) + 1)
			if inDoc && onCaret {
				tx += adv // the staged accent's spare cell, same shift
			}
			e.drawText(tx, y, "{...}", tok.InkMuted)
		}
		if onCaret {
			caretRow, caretCol = line, utf8.RuneCount(e.buf[start:e.cur])
			if inDoc {
				caretCol++
			}
		}
		y += lineH
		line++
		start = i + 1
	}
	// An empty buffer gets the shared empty-state plate —
	// icon, headline and the chords that answer on a blank document — under
	// the caret, which still paints at the text origin (type to insert).
	if len(e.buf) == 0 && e.mode != modePicker && e.mode != modeDialog && e.mode != modeDiags && e.mode != modeHints && e.mode != modeQuickOpen {
		(&widgets.EmptyState{
			R:        widgets.Rect{X: textOrigin, Y: chromeH + 4, W: w - 2*textOrigin, H: h - chromeH - 8},
			Icon:     "|",
			Headline: "Empty buffer",
			Hints:    []string{"type to insert", "^O open · ^S save · ^F find · ^G goto"},
			// The delivered blank-document spot paints on a
			// full canvas; the Icon row remains the degrade.
			Spot: art.Spot(art.SpotDocument),
		}).Draw(e.ta.Canvas())
		if !e.emptyShown {
			e.emptyShown = true
			vi.ConsoleLine(markerEmpty + e.path)
			if sp := art.Load(art.SpotDocument); sp != nil {
				vi.ConsoleLine(markerEmptyArt +
					vi.Itoa64(int64(sp.W)) + "x" + vi.Itoa64(int64(sp.H)))
			}
		}
	}
	if len(e.buf) != 0 {
		e.emptyShown = false
	}
	if caretRow >= 0 && caretRow < maxLines {
		e.fill(textX(caretCol), textY(caretRow), caretW, 8, colCaret)
	}
	// The minimap column paints over the document's right edge —
	// after the text so a long line's tail cannot bleed into the strip —
	// but under every modal surface below.
	if e.minimap {
		e.drawMinimap(w, h)
	}
	if e.mode == modeDiags {
		e.drawDiags(w, h)
	} else if e.mode == modeQuickOpen {
		e.drawQuick(w, h)
	} else if e.mode != modeEdit && e.mode != modePicker && e.mode != modeDialog && e.mode != modeHints {
		label := "Find: "
		if e.mode == modeGoto {
			label = "Goto: "
		} else if e.mode == modeReplace {
			label = "Repl: "
		}
		barY := h - lineH - 2
		e.drawText(textOrigin, barY, label+string(e.bar), tok.InkMuted)
		if e.mode == modeReplace {
			// The second field follows `->`; a small block under it marks
			// which field Tab has focused.
			fx := textOrigin + (utf8.RuneCountInString(label)+utf8.RuneCount(e.bar))*adv
			e.drawText(fx, barY, " -> ", tok.InkMuted)
			fx += 4 * adv
			e.drawText(fx, barY, string(e.bar2), tok.InkMuted)
			fx += utf8.RuneCount(e.bar2) * adv
			if e.bar2At {
				e.fill(fx, barY+8, adv, 1, colCaret)
			} else {
				e.fill(textOrigin+(utf8.RuneCountInString(label)+utf8.RuneCount(e.bar))*adv, barY+8, adv, 1, colCaret)
			}
		}
		if pre != "" {
			col := utf8.RuneCountInString(label) + utf8.RuneCount(e.bar)
			e.drawPreedit(textOrigin+col*adv, barY, pre)
		}
	}
	// The modal surfaces paint over the document — the picker's own
	// canvas plate, then the guard dialog if one is up.
	if e.mode == modePicker {
		e.pick.Draw(e.ta.Canvas())
	} else if e.mode == modeDialog {
		e.dlg.Draw(e.ta.Canvas())
	} else if e.mode == modeHints {
		e.hints.Draw(e.ta.Canvas())
	}
	// The menubar paints over the document (an open menu's popover
	// drops onto the text) but under every modal surface and the banner.
	// The buffer row follows it on the shared chrome row, starting right
	// of the menu titles.
	e.mbar.R = widgets.Rect{X: 0, Y: 0, W: w, H: chromeH}
	e.mbar.Draw(e.ta.Canvas())
	menuEnd := textOrigin
	if n := len(e.mbar.Menus); n > 0 {
		menuEnd = e.mbar.TitleRect(n-1).Right() + adv
	}
	e.drawBufRow(w, sw, menuEnd)
	// The error strip paints last of all — it stands over whatever
	// the frame already drew.
	if e.banner.Open && e.ta != nil {
		e.banner.R = e.bannerRect()
		e.banner.Draw(e.ta.Canvas())
	}
}

// drawDiags paints the error panel: up to diagRowsMax rows anchored
// above the bar row — each the ERRORS.TXT line it came from, the selection
// under-painted like the text selection — and a bar line naming the
// selected row's file:line:col. Rows wider than the window are clipped at
// the last full cell, never split mid-glyph.
func (e *editor) drawDiags(w, h int) {
	if len(e.diags) == 0 {
		e.mode = modeEdit
		return
	}
	if e.diagsSel < 0 || e.diagsSel >= len(e.diags) {
		e.diagsSel = 0
	}
	tok := theme.Current
	adv := font.Advance(1)
	cols := (w - 2*textOrigin) / adv
	barY := h - lineH - 2
	// The window shows at most diagRowsMax rows ending near the selection;
	// a longer list scrolls by that anchor, bottom-aligned.
	first := e.diagsSel - diagRowsMax + 1
	if first < 0 {
		first = 0
	}
	y := barY - lineH
	for i := first + diagRowsMax - 1; i >= first; i-- {
		if i < len(e.diags) {
			text := e.diags[i].raw
			if utf8.RuneCountInString(text) > cols && cols > 0 {
				cut := cols
				for cut > 0 && cut < len(text) && !utf8.RuneStart(text[cut]) {
					cut--
				}
				text = text[:cut]
			}
			if i == e.diagsSel {
				e.fill(0, y, w, lineH, tok.Selection)
			}
			e.drawText(textOrigin, y, text, tok.Ink)
		}
		y -= lineH
	}
	r := e.diags[e.diagsSel]
	label := "Err " + vi.Itoa64(int64(e.diagsSel+1)) + "/" +
		vi.Itoa64(int64(len(e.diags))) + ": " + r.file + ":" +
		vi.Itoa64(int64(r.line)) + ":" + vi.Itoa64(int64(r.col))
	e.drawText(textOrigin, barY, label, tok.InkMuted)
}

// drawPreedit paints a pending dead-key accent in the caret colour with an
// underline in the spare pixel row under the glyph (lines are lineH apart and
// glyphs are 8 rows), so it reads as text that is not committed yet.
func (e *editor) drawPreedit(x, y int, mark string) {
	e.drawText(x, y, mark, colCaret)
	e.fill(x, y+8, font.Advance(1), 1, colCaret)
}

// --- themes + minimap -------------------------------------------------

// winID is the bound window id for the settings-bus calls, or 0 before
// tabapp.Init has run (host tests leave e.ta nil; the substituted seams
// ignore the id anyway).
func (e *editor) winID() uint32 {
	if e.ta == nil {
		return 0
	}
	return uint32(e.ta.Win)
}

// pollThemeChange consumes one settings-bus notice. An applied theme change
// reports itself so the loop repaints and receipts it; a key that is not
// `theme` or a value theme.Set refuses (amber/custom — GOEDIT ships the two
// token tables, no more) leaves the frame and reports nothing.
func (e *editor) pollThemeChange() (key, value string, applied bool) {
	key, value, ok := pollChange(e.winID())
	if !ok || key != "theme" || !theme.Set(value) {
		return "", "", false
	}
	return key, value, true
}

// declareRegion is the kind-31 syscall seam (vi.DeclareRegion in the
// guest); the indirection lets host tests pin the declared geometry
// without a guest kernel.
var declareRegion = vi.DeclareRegion

// declareRegions publishes this window's cursor zones to the seat (the
// kind-31 WM_RPC call): the document band is editable text — the
// staged txt pick — while the chrome row (menus, buffer tabs, status)
// and the minimap column keep the arrow, so slot 0 stops short of each.
// Re-issued on every WIN_RESIZE because the seat holds the window-local
// rect verbatim and does not rescale it. A refused declare — the Zig
// seats know no kind 31 — degrades to the arrow and nothing else
// changes.
func (e *editor) declareRegions() {
	if e.ta == nil || !e.ta.TabAware {
		return
	}
	w, h := int(e.ta.W), int(e.ta.H)
	right := w
	if e.minimap {
		right -= miniW
	}
	if right <= 0 || h <= chromeH {
		return
	}
	if declareRegion(uint32(e.ta.Win), 0, vi.CursorTxt,
		0, chromeH, uint16(right), uint16(h-chromeH), appTitle, appName) {
		vi.ConsoleLine(markerRegions)
	}
}

// miniW is the minimap column's width in pixels.
const miniW = 16

// minimapHit maps a window-local press to a 1-based buffer line, or refuses
// it: the press must land inside the column (x >= w-miniW) and in the
// document band (chromeH <= y < h). A row below the buffer's last line
// clamps to it — the column is a map, and the map's bottom edge is the end
// of the file.
func (e *editor) minimapHit(x, y int) (int, bool) {
	w, h := natW, natH
	if e.ta != nil {
		if int(e.ta.W) > 0 {
			w = int(e.ta.W)
		}
		if int(e.ta.H) > 0 {
			h = int(e.ta.H)
		}
	}
	if x < w-miniW || y < chromeH || y >= h {
		return 0, false
	}
	line := y - chromeH + 1
	if n := countLines(e.buf); line > n {
		line = n
	}
	return line, true
}

// minimapJump parks the caret at the start of the clicked line — the same
// landing the goto bar's Return produces, selection and mark dropped. The
// receipt names the 1-based line so the gate can pin the mapping against
// the status line that follows.
func (e *editor) minimapJump(line int) {
	off := lineOffset(e.buf, line)
	if off < 0 {
		off = len(e.buf)
	}
	e.moveCaret(off, false, "minimap")
	vi.ConsoleLine(markerMinimap + vi.Itoa64(int64(line)))
}

// drawMinimap paints the column: a Gutter band down the document's right
// edge, and one pixel row per buffer line whose width is that line's rune
// count scaled to the buffer's widest line — the silhouette a real minimap
// reads as. The caret's line carries the constant amber accent instead of
// the muted ink, so the strip also answers "where am I". Lines past the
// band's height clip at the window edge, like the text view's own 64 rows.
func (e *editor) drawMinimap(w, h int) {
	tok := theme.Current
	x := w - miniW
	e.fill(x, chromeH, miniW, h-chromeH, tok.Gutter)
	rows := h - chromeH
	if rows <= 0 {
		return
	}
	// Widest visible line is the scale — a single pass before the paint.
	maxRunes := 1
	line, start := 0, 0
	for i := 0; i <= len(e.buf) && line < rows; i++ {
		if i != len(e.buf) && e.buf[i] != '\n' {
			continue
		}
		if n := utf8.RuneCount(e.buf[start:i]); n > maxRunes {
			maxRunes = n
		}
		line++
		start = i + 1
	}
	caretLine, _ := caretLineCol(e.buf, e.cur)
	line, start = 0, 0
	for i := 0; i <= len(e.buf) && line < rows; i++ {
		if i != len(e.buf) && e.buf[i] != '\n' {
			continue
		}
		n := utf8.RuneCount(e.buf[start:i])
		bw := n * miniW / maxRunes
		col := tok.Muted
		if line+1 == caretLine {
			col = colCaret
			if bw < 2 {
				bw = 2 // the accent must stay visible on a short or empty line
			}
		}
		if bw > 0 {
			e.fill(x, chromeH+line, bw, 1, col)
		}
		line++
		start = i + 1
	}
}

// buildMenus shares actions with keyboard dispatch. syncMenu updates
// which actions are available.
func (e *editor) buildMenus() {
	mi := func(label, chord string, f func() bool) appkit.MenuItem {
		return appkit.MenuItem{Label: label, Shortcut: chord, Action: func() bool {
			vi.ConsoleLine("goedit: menu " + strings.ReplaceAll(label, "&", ""))
			f()
			return true
		}}
	}
	e.mbar.Menus = []appkit.Menu{
		{Title: "&File", Items: []appkit.MenuItem{
			mi("&Open…", "ctrl+o", func() bool { return e.startPick(false) }),
			mi("Open in &New Buffer", "ctrl+shift+o", func() bool { return e.startPickBuf() }),
			mi("&Quick Open…", "ctrl+p", func() bool { return e.openQuick() }),
			mi("&Save", "ctrl+s", func() bool { e.save(); return true }),
			mi("Save &As…", "ctrl+shift+s", func() bool { return e.startPick(true) }),
			mi("&Close Buffer", "ctrl+w", func() bool { return e.closeBufAsk() }),
			mi("N&ext Buffer", "ctrl+pagedown", func() bool { return e.switchBuf(1) }),
			mi("&Previous Buffer", "ctrl+pageup", func() bool { return e.switchBuf(-1) }),
			// The print verb lives on the menu — ctrl+p is
			// the quick-open summon and the seat's ctrl+shift+p palette is
			// a different dispatch point, so no chord spells print here.
			// The mnemonic is 'r' because '&Previous Buffer' owns 'p'.
			mi("P&rint…", "", func() bool { return e.printDoc() }),
		}},
		{Title: "&Edit", Items: []appkit.MenuItem{
			mi("&Undo", "ctrl+z", func() bool { e.undo(); return true }),
			mi("&Redo", "ctrl+shift+z", func() bool { e.redo(); return true }),
			mi("Cu&t", "ctrl+x", func() bool { e.cut(); return true }),
			mi("&Copy", "ctrl+c", func() bool { e.copy(); return true }),
			mi("&Paste", "ctrl+v", func() bool { e.paste(); return true }),
			mi("Select &All", "ctrl+a", func() bool { e.selectAll(); return true }),
			mi("&Mark", "ctrl+shift+m", func() bool { return e.toggleMark() }),
		}},
		{Title: "&Search", Items: []appkit.MenuItem{
			mi("&Find", "ctrl+f", func() bool { return e.openBar(modeFind) }),
			mi("&Replace", "ctrl+r", func() bool { return e.openBar(modeReplace) }),
			mi("&Goto Line", "ctrl+g", func() bool { return e.openBar(modeGoto) }),
			mi("&Errors", "ctrl+e", func() bool { return e.openErrors() }),
			mi("Ne&xt Error", "ctrl+n", func() bool { return e.stepDiag(1) }),
			mi("Pre&v Error", "ctrl+,", func() bool { return e.stepDiag(-1) }),
		}},
		{Title: "&View", Items: []appkit.MenuItem{
			mi("Match &Bracket", "ctrl+b", func() bool { return e.jumpMatch() }),
			mi("&Fold Block", "ctrl+k", func() bool { return e.toggleFold() }),
			mi("&Unfold All", "ctrl+u", func() bool { return e.clearFolds() }),
			mi("Chord &hints", "?", func() bool {
				e.hints = appkit.NewChordHints(appName)
				e.mode = modeHints
				e.hintsEmit = 1
				return true
			}),
		}},
	}
}

// syncMenu refreshes Disabled against live state before each key reaches
// the bar: one-buffer ring, empty undo/redo stacks, no selection, an empty
// clipboard, no diagnostics, no bracket match, no folds.
func (e *editor) syncMenu() {
	if len(e.mbar.Menus) < 4 {
		return
	}
	f, ed, s, v := &e.mbar.Menus[0], &e.mbar.Menus[1], &e.mbar.Menus[2], &e.mbar.Menus[3]
	oneBuf := len(e.docList()) <= 1
	f.Items[5].Disabled = oneBuf
	f.Items[6].Disabled = oneBuf
	f.Items[7].Disabled = oneBuf
	ed.Items[0].Disabled = len(e.hist.undo) == 0
	ed.Items[1].Disabled = len(e.hist.redo) == 0
	_, _, selOn := e.selRange()
	ed.Items[2].Disabled = !selOn
	ed.Items[3].Disabled = !selOn
	mime, cb, rc := clipRead()
	ed.Items[4].Disabled = rc < 0 || len(cb) == 0 || !strings.HasPrefix(mime, "text/")
	s.Items[4].Disabled = len(e.diags) == 0
	s.Items[5].Disabled = len(e.diags) == 0
	_, mOK := e.matchCell()
	v.Items[0].Disabled = !mOK
	v.Items[2].Disabled = len(e.folds) == 0
}
