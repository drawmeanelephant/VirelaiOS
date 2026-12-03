// Command goa11y is GOA11Y.ELF — the M177b (issue #3143) accessibility
// outline reader. It opens a tab and asks the seat's WINDOWS_QUERY (kind 16)
// every 500 ms. The mirror's target is the last focused window other than
// the reader: focusing GOA11Y itself does not retarget the mirror, so the
// user can inspect another app's outline, focus or point at the reader, and
// scroll that same outline. The target is read at /host/A11Y.<win> and
// painted as an indented list. Every change prints
// `goa11y: focus win=<id> nodes=<n>` plus one
// `goa11y: node <i> <role> <state> <name>` line per node; a focused
// window with no published outline prints `goa11y: no outline win=<id>`,
// and a file that is not the v1 grammar prints `goa11y: bad outline
// win=<id>` — a missing or malformed file is a named state, never a
// crash. A reader focused before any non-reader target exists prints
// `goa11y: no target`.
//
// The M197b (issue #3382) narration verbs layer the reader's voice on
// that focus-follow loop: -announce prints the report's utterance as
// `goa11y: announce <text>` (the text-first form — a focus move or a
// live-region row update announces the new name), and -say stages the
// same utterance on the M186d speech lane.
package main

import (
	"virelai/appkit"
	"virelai/speech"
	"virelai/tabapp"
	"virelai/theme"
	"virelai/vi"
	"virelai/vsys"
	"virelai/widgets"
)

const (
	appName  = "GOA11Y.ELF"
	appTitle = "A11y"
	natW     = 512
	natH     = 384

	// pollNs is the card's focus cadence: kind 16 is a request/response,
	// not a subscription, so the reader re-asks on a timer rather than
	// learning focus changes for free.
	pollNs = 500_000_000

	markerOpen      = "goa11y: open id="
	markerDeclare   = "goa11y: declare accepted"
	markerRefused   = "goa11y: declare refused"
	markerPresent   = "goa11y: present"
	markerFocus     = "goa11y: focus win="
	markerNode      = "goa11y: node "
	markerNoOutline = "goa11y: no outline win="
	markerBadFile   = "goa11y: bad outline win="
	markerNoFocus   = "goa11y: no focus"
	markerNoTarget  = "goa11y: no target"
	markerQueryFail = "goa11y: query "
	markerScroll    = "goa11y: scroll top="
	markerClose     = "goa11y: done"
	// M186d (#3181): the -say hook's receipts — the staged utterance's
	// byte length, or the lane's refusal word.
	markerSayQueued  = "goa11y: say queued len="
	markerSayRefused = "goa11y: say refused reason="
	// M197b (#3382): the -announce verb's receipt — the utterance in
	// text on the console, the same line -say voices on the lane.
	markerAnnounce = "goa11y: announce "
)

// The syscall seams a host test swaps out — the wmstate.go / playArm
// pattern: the guest hits the real slots, the host watches the calls.
var (
	wmWindows  = vi.WmWindows
	readFile   = vi.ReadFileAll
	armTimerNs = vsys.TimerSetNs
	console    = vi.ConsoleLine
	// sayStage is the M186d speech seam — production binds the shared
	// virelai/speech gesture (a SAY intent marker the seat signs into a
	// SPEAK record); tests pin the call without a share.
	sayStage = func(text string) string { return speech.Guest.Say(text) }
)

// view is the reader's reportable state — the named outcomes a poll can
// land on, in the order the paint and the markers share.
type view int

const (
	viewIdle       = iota // nothing reported yet
	viewQueryFail         // kind 16 refused or went silent
	viewNoFocus           // query answered, no focused row
	viewNoOutline         // focused window, no A11Y file
	viewBadOutline        // file present, not the v1 grammar
	viewOutline           // decoded outline
	viewNoTarget          // reader focused before any live non-reader target
)

type app struct {
	ta   *tabapp.TabApp
	self uint32 // own window id — the bound-window kind 16 needs
	// say is the -say flag: a changed outline also stages a SAY intent
	// marker, so the reader has a voice on the host's speech lane.
	say bool
	// announce is the -announce flag (M197b): the same utterance prints
	// as `goa11y: announce <text>` — the text-first narration voice.
	announce bool

	state  view
	win    uint32
	nodes  []appkit.Node
	scroll int

	// target is the mirror's explicit selection: the last focused window
	// other than this reader. Focus on the reader is transparent for target
	// selection — it leaves target alone — so keyboard and wheel input can
	// scroll the outline the user was already inspecting.
	target    uint32
	targetSet bool

	// Dedup: the last reported outcome's identity — focused window plus
	// the file bytes it was read from — so the 500 ms poll stays silent
	// until the outline actually moves.
	lastWin  uint32
	lastBody []byte
	reported bool

	// Narration dedup: the last utterance's identity — the window it
	// described plus the text — so announce-on-change fires when the
	// narration moves (a focus switch, a live-region rename) and an
	// outline churn that leaves the utterance alone stays silent.
	annSet  bool
	annWin  uint32
	annText string
}

// selectTarget applies the mirror's target rule to one answered seat query.
// A focused non-reader window becomes the target outright. Focus on the
// reader is transparent: while that target still has a row on the strip, the
// reader keeps mirroring it instead of retargeting at itself. A target whose
// row vanished is dropped; a reader focused before any target exists is the
// named no-target state.
func (a *app) selectTarget(rows []vi.WmWindowRow) (uint32, view, bool) {
	focused := uint32(0)
	hasFocus := false
	targetLive := false
	for _, r := range rows {
		if a.targetSet && r.ID == a.target {
			targetLive = true
		}
		if r.Focused {
			focused = r.ID
			hasFocus = true
		}
	}
	if a.targetSet && !targetLive {
		a.target = 0
		a.targetSet = false
	}
	if !hasFocus {
		return 0, viewNoFocus, false
	}
	if focused != a.self {
		a.target = focused
		a.targetSet = true
		return focused, viewIdle, true
	}
	if a.targetSet {
		return a.target, viewIdle, true
	}
	return 0, viewNoTarget, false
}

// poll runs one query/read cycle and reports only on change. It returns
// whether the painted state moved.
func (a *app) poll() bool {
	rows, err := wmWindows(a.self, appName)
	if err != nil {
		return a.report(viewQueryFail, 0, nil)
	}
	win, st, ok := a.selectTarget(rows)
	if !ok {
		return a.report(st, 0, nil)
	}
	body, r := readFile(appkit.A11yPath(win), appkit.A11yMaxBytes)
	if r < 0 {
		return a.report(viewNoOutline, win, nil)
	}
	nodes, dok := appkit.DecodeOutline(body)
	if !dok {
		return a.report(viewBadOutline, win, body)
	}
	return a.report(viewOutline, win, body, nodes...)
}

// report applies the dedup rule: identical outcome — same window, same
// body bytes, same state — is not reported twice. The node list is part
// of the identity through the body bytes.
func (a *app) report(st view, win uint32, body []byte, nodes ...appkit.Node) bool {
	same := a.reported && a.state == st && a.lastWin == win &&
		bytesEq(a.lastBody, body)
	if same {
		return false
	}
	a.reported = true
	a.state, a.win = st, win
	if st != viewOutline {
		// A non-outline report ends the narration context: leaving a
		// window and returning is a new announcement, not a repeat.
		a.annSet = false
	}
	a.lastWin = win
	a.lastBody = append(a.lastBody[:0], body...)
	a.nodes = append(a.nodes[:0], nodes...)
	a.clampScroll()
	a.print()
	return true
}

// print emits the marker set for the current state. Markers go out only
// after the state is committed, so a gate reading serial sees the truth.
func (a *app) print() {
	switch a.state {
	case viewOutline:
		console(markerFocus + vi.Itoa64(int64(a.win)) +
			" nodes=" + vi.Itoa64(int64(len(a.nodes))))
		for i, n := range a.nodes {
			console(nodeLine(i, n))
		}
		if a.announce || a.say {
			a.narrate()
		}
	case viewNoOutline:
		console(markerNoOutline + vi.Itoa64(int64(a.win)))
	case viewBadOutline:
		console(markerBadFile + vi.Itoa64(int64(a.win)))
	case viewNoFocus:
		console(markerNoFocus)
	case viewNoTarget:
		console(markerNoTarget)
	case viewQueryFail:
		console(markerQueryFail + "refused")
	}
}

// nodeLine is the per-node marker grammar: index, role, state, name —
// the fields a journey audit reads back in order.
func nodeLine(i int, n appkit.Node) string {
	return markerNode + vi.Itoa64(int64(i)) + " " + n.Role.String() +
		" " + n.State.String() + " " + n.Name
}

// utterance is the report's narration text — the focused node's name
// when one exists (what a screen reader announces), else the window's
// name and the node count; speech.Clamp keeps it inside the lane's
// 512-byte grammar. "" means there is nothing to narrate.
func (a *app) utterance() string {
	text := ""
	for _, n := range a.nodes {
		if n.State&appkit.StateFocused != 0 && n.Name != "" {
			text = n.Name
			break
		}
	}
	if text == "" && len(a.nodes) > 0 {
		text = a.nodes[0].Name + ", " + vi.Itoa64(int64(len(a.nodes))) + " nodes"
	}
	return speech.Clamp(text)
}

// narrate is the announce-on-change verb pair (M197b): -announce prints
// the utterance on the console, -say stages it as a SAY intent marker
// the seat signs into a SPEAK record (M186d, ADR 0051 V2-D8). Both verbs
// share the (win, utterance) dedup: a focus move re-announces even a
// repeated utterance — the context changed — a live-region row update
// announces the new name, and an outline churn that leaves the
// utterance alone is silence on both verbs.
func (a *app) narrate() {
	text := a.utterance()
	if text == "" {
		return
	}
	if a.annSet && a.annWin == a.win && a.annText == text {
		return
	}
	a.annSet, a.annWin, a.annText = true, a.win, text
	if a.announce {
		console(markerAnnounce + text)
	}
	if a.say {
		if r := sayStage(text); r != "" {
			console(markerSayRefused + r)
			return
		}
		console(markerSayQueued + vi.Itoa64(int64(len(text))))
	}
}

func bytesEq(a, b []byte) bool {
	if len(a) != len(b) {
		return false
	}
	for i := range a {
		if a[i] != b[i] {
			return false
		}
	}
	return true
}

// statusLine is the painted one-line state for the non-outline outcomes —
// the same named states the serial markers carry.
func (a *app) statusLine() string {
	switch a.state {
	case viewIdle:
		return "waiting for the first poll"
	case viewQueryFail:
		return "windows_query refused — no Go seat answers"
	case viewNoFocus:
		return "no focused window"
	case viewNoTarget:
		return "focus another window to inspect it"
	case viewNoOutline:
		return "focused window publishes no outline"
	case viewBadOutline:
		return "outline file is malformed"
	}
	return ""
}

const (
	rowH    = 14
	indentW = 14
	listY   = 28
)

func (a *app) visibleRows() int {
	h := natH
	if a.ta != nil && a.ta.H > 0 {
		h = int(a.ta.H)
	}
	rows := (h - listY) / rowH
	if rows < 0 {
		return 0
	}
	return rows
}

func (a *app) maxScrollTop() int {
	rows := a.visibleRows()
	if rows == 0 || len(a.nodes) <= rows {
		return 0
	}
	return len(a.nodes) - rows
}

func (a *app) clampScroll() {
	if top := a.maxScrollTop(); a.scroll > top {
		a.scroll = top
	}
	if a.scroll < 0 {
		a.scroll = 0
	}
}

func (a *app) scrollTo(top int) bool {
	if max := a.maxScrollTop(); top > max {
		top = max
	}
	if top < 0 {
		top = 0
	}
	if top == a.scroll {
		return false
	}
	a.scroll = top
	console(markerScroll + vi.Itoa64(int64(a.scroll)) +
		" of=" + vi.Itoa64(int64(len(a.nodes))))
	return true
}

func (a *app) scrollBy(delta int) bool {
	return a.scrollTo(a.scroll + delta)
}

func (a *app) positionLabel() string {
	total := len(a.nodes)
	rows := a.visibleRows()
	if total == 0 || rows == 0 {
		return "nodes 0-0/" + vi.Itoa64(int64(total))
	}
	top := a.scroll
	if max := a.maxScrollTop(); top > max {
		top = max
	}
	if top < 0 {
		top = 0
	}
	last := top + rows
	if last > total {
		last = total
	}
	return "nodes " + vi.Itoa64(int64(top+1)) + "-" +
		vi.Itoa64(int64(last)) + "/" + vi.Itoa64(int64(total))
}

// draw paints the header, the status line for the named states, or the
// outline as an indented list — role in muted ink, the name beside it.
func (a *app) draw() {
	c := a.ta.Canvas()
	th := theme.Current
	c.FillRect(widgets.Rect{W: int(a.ta.W), H: int(a.ta.H)}, th.Bg)
	widgets.DrawText(c, widgets.Rect{X: 8, Y: 6, W: int(a.ta.W) - 16, H: rowH},
		"goa11y — focused window outline", th.Accent)
	if a.state != viewOutline {
		widgets.DrawText(c, widgets.Rect{X: 8, Y: 28, W: int(a.ta.W) - 16, H: rowH},
			a.statusLine(), th.Muted)
		return
	}
	a.clampScroll()
	pos := a.positionLabel()
	posW := len(pos)*8 + 4
	posX := int(a.ta.W) - 8 - posW
	if posX < 8 {
		posX = 8
	}
	widgets.DrawText(c, widgets.Rect{X: posX, Y: 6, W: posW, H: rowH}, pos, th.Muted)
	y := listY
	for i := a.scroll; i < len(a.nodes); i++ {
		if y+rowH > int(a.ta.H) {
			break
		}
		n := a.nodes[i]
		x := 8 + n.Depth*indentW
		label := n.Role.String() + " " + n.State.String() + " " + n.Name
		widgets.DrawText(c,
			widgets.Rect{X: x, Y: y, W: int(a.ta.W) - x - 8, H: rowH},
			label, th.Text)
		y += rowH
	}
}

// handle answers the poll timer (re-armed every fire — the kernel timer is
// one-shot) and the reader's viewport keys; driving the focused window stays
// out of contract — the reader is a mirror, not a driver.
func (a *app) handle(ev vi.Event) bool {
	if ev.Kind == vi.EvTimer {
		dirty := a.poll()
		_ = armTimerNs(pollNs)
		return dirty
	}
	switch ev.Kind {
	case vi.EvKeyDown:
		// The advertised contract is exact plain nav keys. Reject the raw
		// event's modifier bits — not just appkit.Key's Ctrl/Shift/Alt view,
		// which cannot represent Cmd. Shift+Home/End are rejected too: the
		// reader has no selection extension contract for those chords.
		if ev.Flags&(vi.ModShift|vi.ModCtrl|vi.ModAlt|vi.ModCmd) != 0 {
			return false
		}
		k, ok := appkit.NormalizeKey(ev)
		if !ok {
			return false
		}
		switch k.Named() {
		case appkit.NamedPageUp:
			return a.scrollBy(-a.visibleRows())
		case appkit.NamedPageDown:
			return a.scrollBy(a.visibleRows())
		case appkit.NamedHome:
			return a.scrollTo(0)
		case appkit.NamedEnd:
			return a.scrollTo(a.maxScrollTop())
		}
	case vi.EvMouseScroll:
		s := vi.DecodeScroll(ev)
		if !s.Wheel || s.Axis != vi.ScrollVertical || s.Delta == 0 {
			return false
		}
		return a.scrollBy(s.Delta)
	}
	return false
}

func main() {
	ta := tabapp.Init(tabapp.Config{
		Name: appName, Title: appTitle, X: 96, Y: 72, W: natW, H: natH,
	})
	if ta == nil {
		vi.ConsoleLine("goa11y: open failed")
		vi.Exit(1)
	}
	vi.ConsoleLine(markerOpen + vi.Itoa64(int64(ta.Win)))
	if ta.TabAware {
		vi.ConsoleLine(markerDeclare)
	} else {
		vi.ConsoleLine(markerRefused)
	}
	// The narration verbs (M197b): -announce prints each new utterance
	// as `goa11y: announce <text>`; -say also stages it as a SAY intent
	// marker — the reader's voice on the host speech lane (M186d).
	say := false
	announce := false
	for _, arg := range vi.Args()[1:] {
		switch arg {
		case "-say":
			say = true
		case "-announce":
			announce = true
		}
	}
	a := &app{ta: ta, self: uint32(ta.Win), say: say, announce: announce}
	// The first poll runs before the first frame so the initial paint is
	// a real state, then the 500 ms timer owns the cadence.
	_ = a.poll()
	_ = armTimerNs(pollNs)

	loop := appkit.NewLoop(ta, a.draw, a.handle)
	loop.OnInitialPresent = func() { vi.ConsoleLine(markerPresent) }
	loop.OnExit = func(status int) {
		vi.ConsoleLine(markerClose)
		ta.CloseAndExit(status)
	}
	// A whole-tick idle sleep would stretch the 500 ms poll to ~1 s on
	// VZ; 50 ms keeps the timer the cadence owner instead.
	_ = loop.RunWith(vi.PollEventRaw, func(uint64) { vi.SleepNs(50_000_000) })
}
