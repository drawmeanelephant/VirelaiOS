package main

// view.go — M208a (issue #3822): the no-argument face of GOMAIL — a
// tabapp window with three panes (mailboxes, the selected box's headers,
// the selected message's body) plus a status line. Everything the panes
// paint comes out of the MAIL/ cache the verbs already write — a bare
// launch never dials. The 'f' Fetch key runs the existing fetch path
// (runFetch) for the selected box, and the markers/refusals it emits
// land in the status line by name through the sayTap seam.
//
// Panes and model are host-testable (view_test.go drives them over the
// fake share): key/stroke handling mutates the view, drawing only reads
// it. Serial markers keep the CLI's own spellings where the fact is the
// same — 'gomail: box', 'gomail: hdr', 'gomail: body', 'gomail: text'
// mean the same rows a console leg prints.
//
// Keys: Up/Down or k/j move the selection inside the focused pane;
// Left/Right, h/l or Tab cycle the pane focus; 'f' fetches; 'q' quits;
// the seat's rail close stays the WIN_CLOSE path. A click picks a box or
// header row directly. The letter spellings ride alongside the arrows
// because the seat's own chord palette can claim unmodified arrows —
// the letters always reach the app.

import (
	"strings"

	"virelai/appkit"
	uidraw "virelai/draw"
	"virelai/tabapp"
	"virelai/theme"
	"virelai/vi"
	"virelai/widgets"
)

const (
	viewNatW = 640
	viewNatH = 400

	viewRailW   = 150 // the mailboxes column
	viewHeadH   = 20  // the title strip
	viewStatusH = 18  // the status strip at the foot
	viewRowH    = 14  // one list row (the goirc rail arithmetic)

	paneBoxes = iota
	paneHdrs
	paneBody
	paneCount
)

// USB HID usages (the same table goclock/goirc pin).
const (
	keyEnter = 0x28
	keyTab   = 0x2b
	keyPgUp  = 0x4b
	keyPgDn  = 0x4e
	keyRight = 0x4f
	keyLeft  = 0x50
	keyDown  = 0x51
	keyUp    = 0x52
)

// mailView is the window's model — every field the draw pass reads and
// the key/mouse handlers mutate. The cache is the only data source until
// fetch() runs the wire path.
type mailView struct {
	cfg Config

	boxes  []string    // the BOXES corpus
	boxSel int         // picked mailbox
	hdrs   []cachedHdr // the picked box's envelope rows
	hdrSel int         // picked envelope
	body   []string    // the picked message's rendered lines
	bodyAt int         // scroll offset into body
	pane   int         // focused pane
	status string      // the status strip's line — marker text by name

	// M208b: the compose pane ('c') and the attachment ring ('o').
	comp     composeModel
	attachAt int // next attachment of the picked message 'o' opens

	// Wire seams: runFetch/runSend and the M227a mutation/prefill paths on
	// the guest, stubs in tests so the view model runs without a socket.
	fetchFn   func(cfg Config, box string, seqs []int) error
	sendFn    func(cfg Config, o options) error
	moveFn    func(cfg Config, h cachedHdr, dest string) error
	deleteFn  func(cfg Config, h cachedHdr, expunge, confirm bool) error
	prefillFn func(cfg Config, h cachedHdr, verb string) (actionPrefill, error)
}

func (v *mailView) curBox() string {
	if v.boxSel < 0 || v.boxSel >= len(v.boxes) {
		return ""
	}
	return v.boxes[v.boxSel]
}

func (v *mailView) curHdr() (cachedHdr, bool) {
	if v.hdrSel < 0 || v.hdrSel >= len(v.hdrs) {
		return cachedHdr{}, false
	}
	return v.hdrs[v.hdrSel], true
}

// load reads the whole view out of the cache: the remembered folder
// list, then the selected box. The remembered `use` (resolveBox's own
// rule) picks the initial box; absent that, INBOX leads the list.
func (v *mailView) load() {
	// A reload keeps the box the user is on — captured BEFORE the list
	// repaints; the first load has no pick yet and falls to the
	// remembered `use` (resolveBox's own rule), INBOX failing that.
	want := v.curBox()
	if want == "" {
		want = resolveBox("")
	}
	v.boxes = cacheLoadBoxes()
	for _, b := range v.boxes {
		say("gomail: box " + b)
	}
	v.boxSel = 0
	for i, b := range v.boxes {
		if b == want {
			v.boxSel = i
			break
		}
	}
	v.loadBox(false)
}

// loadBox repaints the picked box's header list out of the cache and the
// picked header's body. mark reports the selection marker — the initial
// load stays quiet (the box rows just printed carry the same fact).
func (v *mailView) loadBox(mark bool) {
	v.hdrs = cacheHdrsFor(v.curBox())
	v.hdrSel = 0
	if mark {
		say("gomail: sel " + v.curBox())
	}
	for _, h := range v.hdrs {
		say("gomail: hdr " + itoa(int64(h.seq)) + " " + h.from + ": " + h.subject)
	}
	v.loadBody()
}

// loadBody repaints the message pane for the picked envelope. A cached
// text/plain body renders its lines; any other remembered mime gets the
// named not-rendered row (HTML rendering is out of scope); a body the
// cache does not hold is a cache-miss, never invented text.
func (v *mailView) loadBody() {
	v.body = nil
	v.bodyAt = 0
	h, ok := v.curHdr()
	if !ok {
		return
	}
	rec, hit := cacheGetBody(v.curBox(), h.seq)
	if !hit {
		miss := "gomail: cache-miss " + v.curBox() + " " + itoa(int64(h.seq))
		say(miss)
		v.status = miss
		v.body = []string{"(no cached body — f fetches)"}
		return
	}
	if rec.mime != "text/plain" {
		say("gomail: body " + itoa(int64(h.seq)) + " " + rec.mime + " bytes=" + itoa(int64(len(rec.data))))
		nr := "gomail: not-rendered " + rec.mime + " " + itoa(int64(h.seq))
		say(nr)
		v.status = nr
		v.body = []string{rec.mime + " body — not rendered"}
		return
	}
	printBodyRows(h.seq, rec.mime, false, rec.data)
	text := strings.TrimRight(string(rec.data), "\r\n")
	v.body = strings.Split(text, "\n")
	for i := range v.body {
		v.body[i] = strings.TrimRight(v.body[i], "\r")
	}
	if len(v.body) > bodyLineMax {
		v.body = v.body[:bodyLineMax]
	}
	v.attachRows()
}

// attachRows appends the picked message's saved attachments to the body
// pane — the ATTACH index rows fetch wrote, painted like text so 'o'
// has something honest to act on. A message with no saved rows shows
// nothing — never an invented list.
func (v *mailView) attachRows() {
	h, ok := v.curHdr()
	if !ok {
		return
	}
	for _, r := range attachFor(v.curBox(), h.seq) {
		if len(v.body) >= bodyLineMax {
			return
		}
		v.body = append(v.body, "attach: "+r.saved+" ("+r.mt+")")
	}
	v.attachAt = 0
}

// move steps the focused pane's selection by d (clamped): the box list,
// the header list, or the body pane's scroll. A moved selection repaints
// what it points at — the pick IS the open.
func (v *mailView) move(d int) {
	switch v.pane {
	case paneBoxes:
		if len(v.boxes) == 0 {
			return
		}
		sel := v.boxSel + d
		if sel < 0 {
			sel = 0
		}
		if sel >= len(v.boxes) {
			sel = len(v.boxes) - 1
		}
		if sel != v.boxSel {
			v.boxSel = sel
			v.loadBox(true)
		}
	case paneHdrs:
		if len(v.hdrs) == 0 {
			return
		}
		sel := v.hdrSel + d
		if sel < 0 {
			sel = 0
		}
		if sel >= len(v.hdrs) {
			sel = len(v.hdrs) - 1
		}
		if sel != v.hdrSel {
			v.hdrSel = sel
			v.loadBody()
		}
	case paneBody:
		v.bodyAt += d
		if v.bodyAt < 0 {
			v.bodyAt = 0
		}
		if max := len(v.body) - 1; v.bodyAt > max {
			v.bodyAt = max
		}
		if v.bodyAt < 0 {
			v.bodyAt = 0
		}
	}
}

// setPane moves the focus ring. Entering the body pane from the header
// list leaves the picked message open — the pane is its reader.
func (v *mailView) setPane(p int) {
	if p < 0 {
		p = 0
	}
	if p >= paneCount {
		p = paneCount - 1
	}
	v.pane = p
}

// fetch runs the existing fetch path for the picked box — the same
// runFetch the 'fetch' verb drives, seqs bound to the picked envelope so
// a body read joins the headers when one is selected. Every marker the
// wire path emits also lands in the status line by name via sayTap; a
// refusal or a dead transport names itself there instead of killing the
// window.
func (v *mailView) fetch() {
	box := v.curBox()
	if box == "" {
		v.status = "gomail: cache-miss boxes"
		say("gomail: cache-miss boxes")
		return
	}
	if v.cfg.Host == "" {
		v.status = "gomail: account missing host"
		say(v.status)
		return
	}
	var seqs []int
	if h, ok := v.curHdr(); ok {
		seqs = []int{h.seq}
	}
	say("gomail: fetch " + box)
	last := ""
	sayTap = func(s string) { last = s }
	err := v.fetchFn(v.cfg, box, seqs)
	sayTap = nil
	if err != nil {
		s := err.Error()
		if !strings.HasPrefix(s, "gomail:") {
			s = "gomail: error " + s
		}
		say(s)
		v.status = s
		return
	}
	if last == "" {
		last = "gomail: fetch " + box + " ok"
	}
	// The wire just proved a newer corpus — repaint it, then mark the
	// fetch's end AFTER the fresh rows printed so the marker orders
	// last. The fetch's own status is assigned after the repaint so a
	// reloaded pane's cache-miss cannot clobber it.
	v.load()
	v.status = last
	say("gomail: fetch done")
}

// fetchRun is the guest's fetchFn — the unmodified fetch path.
func fetchRun(cfg Config, box string, seqs []int) error {
	return runFetch(cfg, box, seqs, true)
}

// --- the app shell ------------------------------------------------------------

type mailUI struct {
	ta    *tabapp.TabApp
	v     mailView
	dirty bool
	quit  bool

	bar      appkit.MenuBar
	pick     appkit.FilePicker
	dlg      *appkit.Dialog
	drafts   []draftSlotState
	draftSel int
	// dlgAct names which destructive/input flow a closed dialog answers.
	dlgAct int
	dlgBox string
	dlgSeq int
	dlgHdr cachedHdr
}

func (u *mailUI) layout() (head, rail, hdrs, body, status widgets.Rect) {
	w, h := int(u.ta.W), int(u.ta.H)
	head = widgets.Rect{X: 0, Y: 0, W: w, H: viewHeadH}
	u.bar.R = head
	rail = widgets.Rect{X: 0, Y: viewHeadH, W: viewRailW, H: h - viewHeadH - viewStatusH}
	rest := h - viewHeadH - viewStatusH
	hh := rest / 2
	hdrs = widgets.Rect{X: viewRailW, Y: viewHeadH, W: w - viewRailW, H: hh}
	body = widgets.Rect{X: viewRailW, Y: viewHeadH + hh, W: w - viewRailW, H: rest - hh}
	status = widgets.Rect{X: 0, Y: h - viewStatusH, W: w, H: viewStatusH}
	return
}

// openAttach is the 'o' key: open the picked message's next saved
// attachment through the opens= route — each press steps the ring so a
// multi-attachment message reaches them all. The outcome (handler, or
// the named refusal) lands in the status strip by name.
func (v *mailView) openAttach() {
	h, ok := v.curHdr()
	if !ok {
		v.status = "gomail: no message"
		return
	}
	rows := attachFor(v.curBox(), h.seq)
	if len(rows) == 0 {
		v.status = "gomail: no attachments " + v.curBox() + " " + itoa(int64(h.seq))
		return
	}
	if v.attachAt >= len(rows) {
		v.attachAt = 0
	}
	r := rows[v.attachAt]
	v.attachAt++
	err := openAttach(r.orig)
	if err != nil {
		v.status = err.Error()
		return
	}
	v.status = "gomail: open " + r.orig
}

// saveCompose publishes the pane's draft after a mutation. A publish refusal
// is named and the in-memory pane stays editable — persistence failure never
// eats the composition.
func (v *mailView) saveCompose(c composeModel) bool {
	if err := saveDraft(c); err != nil {
		say(err.Error())
		v.status = err.Error()
		return false
	}
	v.status = ""
	return true
}

// composeStart opens the most recent saved draft when one exists; otherwise
// it allocates the first free fixed slot for a blank draft. Capacity and
// corrupt-slot refusals name themselves instead of opening a draftless pane.
func (v *mailView) composeStart() {
	if v.comp.live {
		v.saveCompose(v.comp)
		return
	}
	if st, ok := latestDraft(); ok {
		v.restoreDraft(st)
		return
	}
	v.composeNew()
}

func (v *mailView) composeNew() {
	v.composeOpen(composeModel{})
}

// Don't replace a live draft until both it and the new slot are durable.
func (v *mailView) composeOpen(c composeModel) bool {
	if v.comp.live && !v.saveCompose(v.comp) {
		return false
	}
	slot, seq, err := allocDraft()
	if err != nil {
		say(err.Error())
		v.status = err.Error()
		return false
	}
	c.live, c.draftSlot, c.draftSeq = true, slot, seq
	saved := v.saveCompose(c)
	if saved || !v.comp.live {
		v.comp = c
		say("gomail: compose")
	}
	return saved
}

// composePrefill opens a new draft seeded by the M227a action composition.
func (v *mailView) composePrefill(verb string, p actionPrefill, seq int) {
	to := strings.Join(p.to, ", ")
	if len(to) > compFieldMax || len(p.subject) > compFieldMax || len(p.quote) > bodyByteMax {
		v.status = "gomail: refuse prefill field-full"
		say(v.status)
		return
	}
	c := composeModel{
		to:           []byte(to),
		subject:      []byte(p.subject),
		quote:        []byte(p.quote),
		extraHeaders: append([]string(nil), p.extra...),
	}
	if !v.composeOpen(c) {
		return
	}
	line := "gomail: prefill " + verb + " " + itoa(int64(seq))
	if len(p.to) != 0 {
		line += " to=" + strings.Join(p.to, ",")
	}
	say(line)
	v.status = line
}

// actionPrefill runs the IMAP composition half for reply/reply-all/forward,
// then opens the editable pane. Nothing submits until Ctrl-S.
func (v *mailView) actionPrefill(verb string) {
	h, ok := v.curHdr()
	if !ok {
		v.status = "gomail: no message"
		return
	}
	last := ""
	sayTap = func(s string) { last = s }
	p, err := v.prefillFn(v.cfg, h, verb)
	sayTap = nil
	if err != nil {
		s := err.Error()
		if !strings.HasPrefix(s, "gomail:") {
			s = "gomail: error " + s
		}
		say(s)
		v.status = s
		return
	}
	_ = last
	v.composePrefill(verb, p, h.seq)
}

// composeSend submits the pane's fields through runSend — the same path the
// `send` verb drives. A success deletes only that draft slot and closes the
// pane; a refusal names itself and the draft stays.
func (v *mailView) composeSend() {
	o := options{
		to:           v.comp.recipients(),
		subject:      string(v.comp.subject),
		body:         v.comp.bodyForSend(),
		attach:       v.comp.attachmentPaths(),
		extraHeaders: append([]string(nil), v.comp.extraHeaders...),
	}
	last := ""
	sayTap = func(s string) { last = s }
	err := v.sendFn(v.cfg, o)
	sayTap = nil
	if err != nil {
		s := err.Error()
		if !strings.HasPrefix(s, "gomail:") {
			s = "gomail: error " + s
		}
		v.status = s
		return
	}
	slot := v.comp.draftSlot
	v.comp = composeModel{}
	if err := deleteDraft(slot); err != nil {
		say(err.Error())
	}
	v.status = last
	say("gomail: compose sent")
}

// runMutation reports one move/delete result and repaints the cache memory
// left after the engine's conservative invalidation.
func (v *mailView) runMutation(fn func() error) {
	last := ""
	sayTap = func(s string) { last = s }
	err := fn()
	sayTap = nil
	if err != nil {
		s := err.Error()
		if !strings.HasPrefix(s, "gomail:") {
			s = "gomail: error " + s
		}
		say(s)
		v.status = s
		return
	}
	v.load()
	if last != "" {
		v.status = last
	}
}

func (v *mailView) moveMessage(h cachedHdr, dest string) {
	if h.box == "" {
		v.status = "gomail: no message"
		return
	}
	v.runMutation(func() error { return v.moveFn(v.cfg, h, dest) })
}

func (v *mailView) deleteMessage(h cachedHdr) {
	if h.box == "" {
		v.status = "gomail: no message"
		return
	}
	v.runMutation(func() error { return v.deleteFn(v.cfg, h, false, true) })
}

// restoreLatestDraft is the relaunch half: a valid local draft opens before
// the first frame, so close/restart returns to the compose pane by evidence
// of the MAIL/ file rather than session memory.
func (v *mailView) restoreLatestDraft() bool {
	reportDraftCorrupt()
	st, ok := latestDraft()
	if ok {
		v.restoreDraft(st)
	}
	return ok
}

func (v *mailView) restoreDraft(st draftSlotState) {
	v.comp = composeFromDraft(st.rec, st.slot)
	v.status = ""
	say("gomail: draft restore " + draftSlotName(st.slot))
	say("gomail: compose")
}

// Save before taking the snapshot. The list owns all input until dismissed.
func (u *mailUI) resumeDraft() bool {
	if u.v.comp.live && !u.v.saveCompose(u.v.comp) {
		return true
	}
	u.drafts = savedDrafts()
	u.draftSel = 0
	if len(u.drafts) == 0 {
		u.v.status = "No readable local drafts"
	}
	return true
}

func (u *mailUI) draftList(r widgets.Rect) widgets.List {
	var labels []string
	for _, st := range u.drafts {
		label := strings.TrimSpace(st.rec.subject)
		if label == "" {
			label = strings.TrimSpace(st.rec.to)
		}
		if label == "" {
			label = "(untitled)"
		}
		labels = append(labels, draftSlotName(st.slot)+"  "+label)
	}
	tok := theme.Current
	return widgets.List{R: r, RowH: viewRowH, Items: labels, Sel: u.draftSel,
		Focused: true, Fg: tok.Text, Bg: tok.Surface, SelBg: tok.Selection}
}

func (u *mailUI) chooseDraft(i int) {
	u.v.restoreDraft(u.drafts[i])
	u.drafts = nil
}

const (
	dlgNone = iota
	dlgDelete
	dlgMove
	dlgDiscardDraft
)

// modal centers one appkit dialog in the window and installs it with the
// action context applyDialog needs.
func (u *mailUI) modal(d appkit.Dialog, act, seq int) {
	x, y := 0, 0
	if u.ta != nil {
		x = (int(u.ta.W) - d.R.W) / 2
		y = (int(u.ta.H) - d.R.H) / 2
	}
	d.R = widgets.Rect{X: x, Y: y, W: d.R.W, H: d.R.H}
	u.dlg = &d
	u.dlgAct = act
	u.dlgSeq = seq
	u.dlgBox = u.v.curBox()
}

func (u *mailUI) askDelete() {
	h, ok := u.v.curHdr()
	if !ok {
		u.v.status = "gomail: no message"
		return
	}
	d := appkit.NewConfirm("Delete message",
		"Move "+u.v.curBox()+" message "+itoa(int64(h.seq))+" to Trash?")
	u.modal(d, dlgDelete, h.seq)
	u.dlgHdr = h
	say("gomail: confirm delete " + itoa(int64(h.seq)))
}

func (u *mailUI) askMove() {
	h, ok := u.v.curHdr()
	if !ok {
		u.v.status = "gomail: no message"
		return
	}
	d := appkit.NewPrompt("Move message", "Destination mailbox for "+u.v.curBox()+" message "+itoa(int64(h.seq))+":")
	u.modal(d, dlgMove, h.seq)
	u.dlgHdr = h
	say("gomail: move prompt " + itoa(int64(h.seq)))
}

func (u *mailUI) askDiscardDraft() {
	if !u.v.comp.live || u.v.comp.draftSlot == 0 {
		return
	}
	d := appkit.NewConfirm("Discard draft", "Delete "+draftSlotName(u.v.comp.draftSlot)+"? The saved draft is removed.")
	u.modal(d, dlgDiscardDraft, u.v.comp.draftSlot)
	u.dlgHdr = cachedHdr{}
	say("gomail: confirm draft " + draftSlotName(u.v.comp.draftSlot))
}

// applyDialog consumes a closed modal. No is NewConfirm's default and cancel
// always changes nothing; only Yes/OK runs the destructive or input action.
func (u *mailUI) applyDialog() {
	d := u.dlg
	act, seq := u.dlgAct, u.dlgSeq
	box, msg := u.dlgBox, u.dlgHdr
	u.dlg, u.dlgAct, u.dlgHdr = nil, dlgNone, cachedHdr{}
	if act == dlgDelete || act == dlgMove {
		msg.box = box
		msg.seq = seq
	} else if msg.box == "" {
		msg.box = box
	}
	if d.Result == "cancel" || d.Result == "Cancel" || d.Result == "No" {
		switch act {
		case dlgDelete:
			say("gomail: delete cancelled")
			u.v.status = "gomail: delete cancelled"
		case dlgDiscardDraft:
			say("gomail: draft discard cancelled")
			u.v.status = "gomail: draft discard cancelled"
		}
		return
	}
	switch act {
	case dlgDelete:
		if d.Result == "Yes" {
			u.v.deleteMessage(msg)
		}
	case dlgMove:
		if d.Result != "" {
			u.v.moveMessage(msg, d.Result)
		}
	case dlgDiscardDraft:
		if d.Result == "Yes" {
			slot := seq
			if err := deleteDraft(slot); err != nil {
				say(err.Error())
				u.v.status = err.Error()
				return
			}
			if u.v.comp.draftSlot == slot {
				u.v.comp = composeModel{}
			}
			u.v.status = "gomail: draft drop " + draftSlotName(slot)
			say("gomail: draft discard " + draftSlotName(slot))
		}
	}
}

// openAttachPicker raises the shared M124b picker in open mode. Its result is
// appended to the compose attachment field; the file is never read until the
// send path stages it.
func (u *mailUI) openAttachPicker() {
	u.pick = appkit.NewFilePicker(appkit.PickOpen, "/host")
	say("gomail: pick attach")
}

func (u *mailUI) pickDone() {
	res := u.pick.Result
	if res == "cancel" {
		say("gomail: pick cancel")
		u.v.status = "gomail: pick cancel"
		return
	}
	if strings.Contains(res, ",") {
		u.v.status = "gomail: refuse attach comma"
		say(u.v.status)
		return
	}
	if !u.v.comp.addAttachmentPath(res) {
		u.v.status = "gomail: refuse attach field-full"
		say(u.v.status)
		return
	}
	if !u.v.saveCompose(u.v.comp) {
		return
	}
	say("gomail: pick attach " + res)
	u.v.status = "gomail: pick attach " + res
}

// key routes one EvKeyDown. True means the frame changed.
func (u *mailUI) key(ev vi.Event) bool {
	v := &u.v
	if u.pick.Open {
		if _, done := u.pick.HandleKey(ev); done {
			u.pickDone()
		}
		return true
	}
	if u.dlg != nil && u.dlg.Open {
		if _, done := u.dlg.HandleKey(ev); done {
			u.applyDialog()
		}
		return true
	}
	if n := len(u.drafts); n != 0 {
		switch ev.Arg0 {
		case 0x29: // Escape
			u.drafts = nil
		case keyUp:
			u.draftSel = (u.draftSel + n - 1) % n
		case keyDown, keyTab:
			u.draftSel = (u.draftSel + 1) % n
		case keyEnter:
			u.chooseDraft(u.draftSel)
		}
		return true
	}
	if ev.Flags&vi.ModCtrl != 0 && ctrlLetter(ev.Arg0, ev.Arg1, 0x15, 'r') {
		u.bar.Close()
		return u.resumeDraft()
	}
	// The compose pane owns the keyboard while it lives.
	if v.comp.live {
		switch v.comp.composeKey(ev.Arg0, ev.Arg1, ev.Flags&vi.ModCtrl != 0) {
		case compCancel:
			if v.saveCompose(v.comp) {
				v.comp.live = false
				v.status = "gomail: compose closed " + draftSlotName(v.comp.draftSlot)
			}
			return true
		case compSend:
			v.composeSend()
			return true
		case compPick:
			u.openAttachPicker()
			return true
		case compNew:
			v.composeNew()
			return true
		case compDiscard:
			u.askDiscardDraft()
			return true
		case compEdit:
			v.saveCompose(v.comp)
			return true
		}
		return false
	}
	if k, ok := appkit.NormalizeKey(ev); ok && u.bar.OnKey(k) {
		return true
	}
	if ev.Flags&vi.ModCtrl != 0 {
		return false
	}
	switch ev.Arg0 {
	case keyLeft:
		v.setPane(v.pane - 1)
		return true
	case keyRight, keyTab:
		v.setPane(v.pane + 1)
		return true
	case keyUp:
		v.move(-1)
		return true
	case keyDown:
		v.move(1)
		return true
	case keyEnter:
		if v.pane < paneCount-1 {
			v.setPane(v.pane + 1)
			return true
		}
		return false
	case keyPgUp:
		v.setPane(paneBody)
		v.move(-8)
		return true
	case keyPgDn:
		v.setPane(paneBody)
		v.move(8)
		return true
	}
	switch ch := byte(ev.Arg1); ch {
	case 'q', 'Q':
		u.quit = true
		return false
	case 'f':
		v.fetch()
		return true
	case 'c', 'C':
		v.composeStart()
		return true
	case 'o', 'O':
		v.openAttach()
		return true
	case 'r':
		v.actionPrefill("reply")
		return true
	case 'R':
		v.actionPrefill("reply-all")
		return true
	case 'w', 'W':
		v.actionPrefill("forward")
		return true
	case 'm', 'M':
		u.askMove()
		return true
	case 'd', 'D':
		u.askDelete()
		return true
	case 'j', 'J':
		v.move(1)
		return true
	case 'k', 'K':
		v.move(-1)
		return true
	case 'h', 'H':
		v.setPane(v.pane - 1)
		return true
	case 'l', 'L':
		v.setPane(v.pane + 1)
		return true
	}
	return false
}

func (u *mailUI) click(x, y int) bool {
	v := &u.v
	if u.pick.Open {
		if _, done := u.pick.HandleMouse(x, y, true); done {
			u.pickDone()
		}
		return true
	}
	if u.dlg != nil && u.dlg.Open {
		if _, done := u.dlg.HandleMouse(x, y, true); done {
			u.applyDialog()
		}
		return true
	}
	if len(u.drafts) != 0 {
		_, _, hdrs, _, _ := u.layout()
		list := u.draftList(hdrs)
		if i := list.ItemAt(x, y); i >= 0 {
			u.chooseDraft(i)
		}
		return true
	}
	if u.bar.HitTest(x, y) || u.bar.Active {
		u.bar.OnClick(x, y)
		return true
	}
	_, rail, hdrs, _, _ := u.layout()
	if rail.Contains(x, y) {
		l := widgets.List{R: rail, RowH: viewRowH, Items: v.boxes}
		if i := l.ItemAt(x, y); i >= 0 && i != v.boxSel {
			v.boxSel = i
			v.loadBox(true)
		}
		v.setPane(paneBoxes)
		return true
	}
	if hdrs.Contains(x, y) {
		l := widgets.List{R: hdrs, RowH: viewRowH, Items: hdrLabels(v.hdrs)}
		if i := l.ItemAt(x, y); i >= 0 && i != v.hdrSel {
			v.hdrSel = i
			v.loadBody()
		}
		v.setPane(paneHdrs)
		return true
	}
	return false
}

func (u *mailUI) handleEvent(ev vi.Event) {
	switch ev.Kind {
	case vi.EvKeyDown:
		if u.key(ev) {
			u.dirty = true
		}
	case vi.EvMouseDown:
		if ev.Flags&vi.BtnLeft != 0 && u.click(int(ev.Arg0), int(ev.Arg1)) {
			u.dirty = true
		}
	}
}

// hdrLabels renders the envelope list's rows — seq + sender + subject,
// the same shape the 'gomail: hdr' marker spells.
func hdrLabels(hdrs []cachedHdr) []string {
	out := make([]string, 0, len(hdrs))
	for _, h := range hdrs {
		out = append(out, itoa(int64(h.seq))+" "+h.from+": "+h.subject)
	}
	return out
}

func (u *mailUI) draw() {
	cv := u.ta.Canvas()
	tok := theme.Current
	head, rail, hdrsR, bodyR, statusR := u.layout()
	w, h := int(u.ta.W), int(u.ta.H)
	cv.FillRect(widgets.Rect{W: w, H: h}, uidraw.Opaque(tok.Bg))

	v := &u.v
	// Title strip: the app's name and the picked box.
	cv.FillRect(head, uidraw.Opaque(tok.ChromeBg))
	title := "Mail"
	if b := v.curBox(); b != "" {
		title += " — " + b
	}
	_ = title

	// The mailboxes rail.
	bl := widgets.List{
		R: rail, RowH: viewRowH, Items: v.boxes, Sel: v.boxSel,
		Focused: v.pane == paneBoxes,
		Fg:      tok.Ink, Bg: tok.ChromeBg, SelBg: tok.Selection,
	}
	bl.Draw(cv)
	if len(v.boxes) == 0 {
		widgets.DrawText(cv, rail.Inset(tok.PadXS+2), "(no mailboxes — f fetches)", uidraw.Opaque(tok.Muted))
	}

	// The header list.
	cv.FillRect(hdrsR, uidraw.Opaque(tok.Surface))
	hl := widgets.List{
		R: hdrsR, RowH: viewRowH, Items: hdrLabels(v.hdrs), Sel: v.hdrSel,
		Focused: v.pane == paneHdrs,
		Fg:      tok.Text, Bg: tok.Surface, SelBg: tok.Selection,
	}
	hl.Draw(cv)
	if len(v.hdrs) == 0 {
		hint := "(no cached headers"
		if v.curBox() != "" {
			hint += " — f fetches"
		}
		widgets.DrawText(cv, hdrsR.Inset(tok.PadXS+2), hint+")", uidraw.Opaque(tok.Muted))
	}

	// The message pane — or the compose face while it lives: it owns the
	// same two-strip area (headers + body), painted as field rows.
	cv.FillRect(bodyR, uidraw.Opaque(tok.Bg))
	if len(u.drafts) != 0 {
		list := u.draftList(hdrsR)
		list.Draw(cv)
	} else if v.comp.live {
		cv.FillRect(hdrsR, uidraw.Opaque(tok.Bg))
		lines := v.comp.composeLines()
		both := widgets.Rect{X: hdrsR.X, Y: hdrsR.Y, W: hdrsR.W, H: hdrsR.H + bodyR.H}
		for i, line := range lines {
			if i >= both.H/viewRowH {
				break
			}
			r := widgets.Rect{X: both.X, Y: both.Y + i*viewRowH, W: both.W, H: viewRowH}
			widgets.DrawText(cv, r.Inset(tok.PadXS+2), line, uidraw.Opaque(tok.Text))
		}
	} else {
		rows := bodyR.H / viewRowH
		for i := 0; i < rows && i+v.bodyAt < len(v.body); i++ {
			line := v.body[i+v.bodyAt]
			r := widgets.Rect{X: bodyR.X, Y: bodyR.Y + i*viewRowH, W: bodyR.W, H: viewRowH}
			widgets.DrawText(cv, r.Inset(tok.PadXS+2), line, uidraw.Opaque(tok.Text))
		}
		if len(v.body) == 0 {
			hint := "(no message)"
			if len(v.hdrs) > 0 {
				hint = "(no cached body — f fetches)"
			}
			widgets.DrawText(cv, bodyR.Inset(tok.PadXS+2), hint, uidraw.Opaque(tok.Muted))
		}
	}

	// The status strip — the last named line: a fetch marker or refusal,
	// a cache-miss, or the navigation hint when nothing has spoken yet.
	cv.FillRect(statusR, uidraw.Opaque(tok.ChromeBg))
	status := v.status
	if len(u.drafts) != 0 {
		status = "Resume Draft (newest first): Tab to select, Enter to open, Esc to cancel"
	} else if status == "" && v.comp.live {
		status = "Ctrl+R Resume Draft   Ctrl+N Fresh Draft   Esc Close"
	} else if status == "" {
		status = "f fetch · c compose · r/R reply · w fwd · m move · d delete · q quit"
	}
	widgets.DrawText(cv, statusR.Inset(tok.PadXS+2), status, uidraw.Opaque(tok.InkMuted))

	// Modal surfaces paint last, over the composed mail frame.
	u.bar.Draw(cv)
	if u.pick.Open {
		u.pick.Draw(cv)
	}
	if u.dlg != nil && u.dlg.Open {
		u.dlg.Draw(cv)
	}
}

// runView is the no-argument entry (M208a): window + cached corpus +
// the event loop. cfg is the resolved account Fetch dials with — the
// panes themselves never touch it.
func runView(cfg Config) {
	u := &mailUI{}
	u.v.cfg = cfg
	u.v.fetchFn = fetchRun
	u.v.sendFn = runSend
	u.v.moveFn = runMoveIdentity
	u.v.deleteFn = runDeleteIdentity
	u.v.prefillFn = prefillAction
	u.bar.Menus = []appkit.Menu{
		{Title: "&Message", Items: []appkit.MenuItem{
			{Label: "&Reply", Shortcut: "r", Action: func() bool { u.v.actionPrefill("reply"); return true }},
			{Label: "Reply &All", Shortcut: "R", Action: func() bool { u.v.actionPrefill("reply-all"); return true }},
			{Label: "&Forward", Shortcut: "W", Action: func() bool { u.v.actionPrefill("forward"); return true }},
			{Label: "&Move...", Shortcut: "M", Action: func() bool { u.askMove(); return true }},
			{Label: "&Delete", Shortcut: "D", Action: func() bool { u.askDelete(); return true }},
		}},
		{Title: "&Compose", Items: []appkit.MenuItem{
			{Label: "&New Draft", Shortcut: "C", Action: func() bool { u.v.composeStart(); return true }},
			{Label: "&Resume Draft...", Shortcut: "Ctrl+R", Action: u.resumeDraft},
			{Label: "Fresh Draft", Shortcut: "Ctrl+N", Action: func() bool { u.v.composeNew(); return true }},
			{Label: "Add Attachment", Shortcut: "Ctrl+O", Action: func() bool {
				if u.v.comp.live {
					u.openAttachPicker()
				}
				return true
			}},
			{Label: "&Send", Shortcut: "Ctrl+S", Action: func() bool {
				if u.v.comp.live {
					u.v.composeSend()
				}
				return true
			}},
			{Label: "Discard Draft", Shortcut: "Ctrl+D", Action: func() bool { u.askDiscardDraft(); return true }},
		}},
	}
	ta := tabapp.Init(tabapp.Config{
		Name: appName,
		// The declare title is the executable's own name — the seat's
		// reopen LIFO re-execs it bare, which is exactly this no-arg
		// path (the GOIRC/GOPAINT discipline).
		Title: appName,
		X:     64, Y: 48, W: viewNatW, H: viewNatH,
	})
	if ta == nil {
		vi.ConsoleLine("gomail: error open -1")
		vi.Exit(exitError)
	}
	u.ta = ta
	vi.ConsoleLine("gomail: open id=" + vi.Itoa64(int64(ta.Win)))
	if ta.TabAware {
		vi.ConsoleLine("gomail: declare accepted")
		if !ta.SetTabTitle("Mail") {
			_ = vi.WinSetTitle(ta.Win, "Mail")
		}
	} else {
		vi.ConsoleLine("gomail: declare refused")
	}
	u.v.load()
	draftRestored := u.v.restoreLatestDraft()
	u.draw()
	ta.Present()
	// Printed AFTER the first frame reached the scanout — the gate's
	// chord anchor proves the panes were painted, not queued.
	vi.ConsoleLine("gomail: window")
	if draftRestored {
		// Distinct post-frame anchor: input chords can target the restored
		// window itself rather than racing the exec/focus transition.
		vi.ConsoleLine("gomail: draft ready " + draftSlotName(u.v.comp.draftSlot))
	}

	for !u.quit {
		ev, r, ok := vi.PollEventRaw()
		if !ok {
			if r < 0 {
				break
			}
			vi.Sleep(1)
			continue
		}
		switch ta.Dispatch(ev) {
		case tabapp.ActionClosed:
			u.quit = true
		case tabapp.ActionResized:
			u.dirty = true
		case tabapp.ActionNone:
			u.handleEvent(ev)
		}
		if u.dirty {
			u.draw()
			ta.Present()
			u.dirty = false
		}
	}
	if u.v.comp.draftSlot != 0 {
		vi.ConsoleLine("gomail: closed draft " + draftSlotName(u.v.comp.draftSlot))
	}
	vi.ConsoleLine("gomail: closed")
	ta.CloseAndExit(0)
}
