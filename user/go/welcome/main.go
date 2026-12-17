// Command welcome is GOWELCOME.ELF: the M122b (issue #2571) first-boot
// welcome tour — five core gestures and one-click launchers on a tabapp
// canvas. main.go owns the shell: tabapp lifecycle, the exec seam the
// launcher buttons ride, the event loop and the serial markers. tour.go
// holds the pure model the host tests pin — including the M195b (#3307)
// appver-1 state envelope, so a seat save/restore mid-tour resumes on the
// same gesture step instead of restarting the tour.
package main

import (
	"strings"
	"unicode"

	"virelai/appkit"
	"virelai/art"
	"virelai/desktop"
	"virelai/draw"
	"virelai/onboarding"
	"virelai/tabapp"
	"virelai/theme"
	"virelai/vi"
	"virelai/widgets"
)

const (
	appName  = "GOWELCOME.ELF"
	appTitle = "Welcome"
	natW     = 512
	natH     = 384

	markerOpen       = "gowelcome: open id="
	markerDeclare    = "gowelcome: declare accepted"
	markerRefused    = "gowelcome: declare refused"
	markerPresent    = "gowelcome: present"
	markerReady      = "gowelcome: ready"
	markerStep       = "gowelcome: step "
	markerLaunch     = "gowelcome: launch "
	markerLaunchFail = "gowelcome: launch fail "
	markerResized    = "gowelcome: resized "
	markerClose      = "gowelcome: close"
	markerOK         = "gowelcome OK"
	markerOpenErr    = "gowelcome: error open "
	markerMascot     = "gowelcome: mascot qoi "
	// The #3769 try-tour vocabulary: the mode this run is in, the armed /
	// self-report / skip line per row, the completion line with this
	// run's observed counts, and the end pose's decode receipt.
	markerMode       = "gowelcome: mode "
	markerTry        = "gowelcome: try "
	markerDone       = "gowelcome: done"
	markerDoneMascot = "gowelcome: done mascot qoi "
	// markerState prefixes the M195b envelope report: "saved step=" /
	// "restored step=" / "refused <why>" — same vocabulary NOTE and
	// GOCALC print for theirs.
	markerState = "gowelcome: state "
	markerFocus = "gowelcome: focus "

	keyEscape = 0x29

	// ADR 0009 row 1: arg0 carries the HID usage, arg1 the decoded
	// symbol — the tour's arrow keys are read from arg0 (as NOTE reads
	// its arrows).
	hidRight  = 0x4f
	hidLeft   = 0x50
	hidTab    = 0x2b
	hidReturn = 0x28
	hidSpace  = 0x2c
	hidUp     = 0x52
	hidDown   = 0x51
)

// execBin is the launch seam — vi.Exec in the guest, a stub in host tests
// (the execApp pattern in gotabwm's hid.go: bypassing vi's syscall hook
// keeps the click -> pid route observable). consoleLine is the marker
// seam the same tests read back.
var (
	queryDesktop = desktop.Query
	copyNote     = vi.SelPublish
	execBin      = vi.Exec
	consoleLine  = vi.ConsoleLine
)

type action int

const (
	skipStep action = iota
	skipAll
	closeTour
	retry
	stuck
	report
	discard
	copyFeedback
	exploreDesktop
	useTerminal
	findFiles
	backToIntro
	nextStep
	actionCount
)

var actionNames = [actionCount]string{
	skipStep: "skip-step", skipAll: "skip-all", closeTour: "close",
	retry: "retry", stuck: "stuck", report: "i-tried", discard: "discard",
	copyFeedback: "copy", exploreDesktop: "desktop", useTerminal: "terminal",
	findFiles: "find-files", backToIntro: "back", nextStep: "next",
}

type focusTarget struct {
	act    action
	launch int
}

func (f focusTarget) name() string {
	if f.launch >= 0 {
		return "launch-" + vi.Itoa64(int64(f.launch+1))
	}
	return actionNames[f.act]
}

// Feedback is ephemeral: restoring a tour never reopens or publishes a note.
type feedbackState uint8

const (
	noteIdle feedbackState = iota
	notePreview
	noteRefused
	noteCopied
)

func (s feedbackState) open() bool { return s != noteIdle }

type app struct {
	seat           availability
	feedback       feedbackState
	lines          [5]widgets.Text
	ta             *tabapp.TabApp
	m              tour
	session        onboarding.Session
	controls       [actionCount]widgets.Button
	title          widgets.Text
	sub            widgets.Text
	cur            widgets.Text
	chips          []widgets.Text
	descs          []widgets.Text
	head           widgets.Text
	buttons        []widgets.Button
	foot           widgets.Text
	mascot         widgets.Rect
	dTitle         widgets.Text
	dSub           widgets.Text
	dMascot        widgets.Rect
	focus          focusTarget
	focusSet       bool
	focusList      []focusTarget
	paintW, paintH uint32
}

var doneMascotShown bool

func parseMode(args []string) (mode tourMode, bad string) {
	mode = introMode
	for i, a := range args {
		if i == 0 && a == appName {
			continue
		}
		switch a {
		case "--try":
			mode = tryMode
		case "--read":
			mode = readMode
		default:
			return mode, a
		}
	}
	return mode, ""
}

func loadGuestTheme() {
	b, r := vi.ReadFileAll("/host/SETTINGS.TXT", 2048)
	if r < 0 || b == nil {
		return
	}
	_ = theme.ApplySettings(b)
}

func main() {
	loadGuestTheme()

	mode, bad := parseMode(vi.Args())
	if bad != "" {
		vi.ConsoleLine("gowelcome: refuse argv " + bad)
		vi.Exit(1)
	}

	// The M195b state hooks, the GOTOP shape: SaveState reads the live
	// app (the closure captures the variable, so an ask always serializes
	// the current step); RestoreState fires inside tabapp.Init before the
	// app exists, so it only decodes — the apply lands on first present,
	// after the fresh frame has already painted once.
	var a *app
	var restored tour
	var restoredOK bool
	ta := tabapp.Init(tabapp.Config{
		Name: appName, Title: appTitle, X: 32, Y: 32, W: natW, H: natH,
		StateVersion: stateAppVer,
		SaveState: func() []byte {
			if a == nil {
				return nil
			}
			return a.m.encode()
		},
		RestoreState: func(b []byte) { restored, restoredOK = decodeTourState(b) },
	})
	if ta == nil {
		consoleLine(markerOpenErr + "-1")
		vi.Exit(1)
	}
	consoleLine(markerOpen + vi.Itoa64(int64(ta.Win)))
	if ta.TabAware {
		consoleLine(markerDeclare)
	} else {
		consoleLine(markerRefused)
	}

	a = &app{ta: ta, m: newTour(mode), session: onboarding.Load()}
	a.check()
	loop := appkit.NewLoop(a.ta, a.draw, a.handle)
	loop.SubscribeSetting("theme", func(value string) bool {
		return theme.Set(value)
	})
	loop.ShouldQuit = func() (int, bool) { return 0, a.m.quit }
	loop.OnInitialPresent = func() {
		consoleLine(markerPresent)
		// M203 (#3338): the f-artcraft #1250 wave pose, decoded by the
		// first paint — its marker reports what the share carried.
		if m := art.Load(art.MascotWave); m != nil {
			consoleLine(markerMascot +
				vi.Itoa64(int64(m.W)) + "x" + vi.Itoa64(int64(m.H)))
		}
		// The envelope applies AFTER the first paint: a reopened tour
		// shows its fresh frame once, then the restored step repaints
		// and the marker reports what the blob decided.
		if line := a.applyRestored(restored, restoredOK); line != "" {
			a.draw()
			a.ta.Present()
			consoleLine(line)
		}
		a.showMode()
		consoleLine(markerReady)
		if a.session.Suppressed() {
			consoleLine("gowelcome: replay ready")
		}
	}
	loop.OnExit = func(status int) {
		if !a.m.quit && !a.m.done {
			a.act(closeTour) // seat window close
		}
		consoleLine(markerClose)
		consoleLine(markerOK)
		a.ta.CloseAndExit(status)
	}
	// The seat's save ask is mailbox traffic, not an input event: answer
	// it once per pass before polling, the same discipline the other
	// hooked apps keep. The saved marker prints only on an acked
	// handoff — never on silence or a refused post.
	loop.RunWith(func() (vi.Event, int64, bool) {
		if a.ta.PollStateAsk() {
			consoleLine(markerState + "saved step=" + vi.Itoa64(int64(a.m.step)))
		}
		return vi.PollEventRaw()
	}, vi.Sleep)
}

func (a *app) handle(ev vi.Event) bool {
	// Keyboard resizing can reflow the backing buffer without a WIN_RESIZE.
	// Refresh both stride and hit regions before accepting the next action.
	if a.ta != nil && a.ta.Win > 0 && (ev.Kind == vi.EvKeyDown || ev.Kind == vi.EvMouseDown) {
		if q, rc := vi.WinQuery(int(a.ta.Win)); rc >= 0 && (q[2] != a.ta.W || q[3] != a.ta.H) {
			a.ta.Dispatch(vi.Event{Kind: vi.EvWinResize, Arg0: q[2], Arg1: q[3]})
			a.layout()
			a.input(ev)
			return true
		}
	}
	return a.input(ev)
}

func (a *app) input(ev vi.Event) bool {
	switch ev.Kind {
	case vi.EvKeyDown:
		return a.key(ev)
	case vi.EvMouseMove, vi.EvMouseUp, vi.EvMouseDown:
		return a.pointer(ev)
	case vi.EvWinFocus:
		// Focus returned — repaint so the frame the modal covered
		// re-presents fresh (and an armed row shows it is still waiting).
		return true
	}
	return false
}

// armMarker reports the landing after a resolve: the next row's armed
// line, or the done line with the tour's saved and new counts when nothing
// waits anymore.
func (a *app) armMarker() {
	if i := a.m.armed(); i >= 0 {
		consoleLine(markerTry + vi.Itoa64(int64(i)) + " armed")
		return
	}
	if a.m.done {
		a.finish()
		consoleLine(markerDone +
			" tried=" + vi.Itoa64(int64(a.m.tried)) +
			" skipped=" + vi.Itoa64(int64(a.m.skipped)))
	}
}

func (a *app) finish() {
	if a.m.readSkipped || (a.m.mode == tryMode && a.m.tried != len(a.m.states)) {
		a.session.Remember(onboarding.FinishedWithSkips)
	} else {
		a.session.Remember(onboarding.Completed)
	}
}

func (a *app) walk() bool {
	wasDone := a.m.done
	if !a.m.next() {
		return false
	}
	if !wasDone && a.m.done {
		a.finish()
	}
	consoleLine(a.stepMarker())
	return true
}

func (a *app) checkGuide() {
	if a.m.mode == terminalMode && a.seat.labels[terminalIndex] == "" {
		a.m = newTour(introMode)
	}
}

func (a *app) check() {
	a.seat = available(queryDesktop())
	a.checkGuide()
	if a.m.mode == tryMode {
		consoleLine("gowelcome: check " + a.result())
	}
}

func (a *app) showMode() {
	consoleLine(markerMode + string(a.m.mode))
	if !a.m.done {
		a.armMarker()
	}
}

type topic struct {
	id     action
	key    rune
	label  string
	target tourMode
}

func (a *app) topics() []topic {
	if a.m.mode == terminalMode {
		return []topic{{backToIntro, 'B', "Back", introMode}}
	}
	if a.m.mode != introMode {
		return nil
	}
	var choices []topic
	if a.seat.launcher != "" {
		choices = append(choices, topic{exploreDesktop, 'D', "Desktop", readMode})
	}
	if a.seat.labels[terminalIndex] != "" {
		choices = append(choices, topic{useTerminal, 'T', "Terminal", terminalMode})
	}
	if a.seat.problem() == "" {
		choices = append(choices, topic{findFiles, 'F', "Find files", tryMode})
	}
	return choices
}

// Only fixed descriptions reach the note. Do not include catalogue text,
// window titles, clipboard contents or raw errors.
func (a *app) result() string {
	if a.m.failed != "" {
		return "The app could not open."
	}
	if problem := a.seat.problem(); problem != "" {
		return problem
	}
	return "Files listed; task not verified."
}

func (a *app) note() []string {
	return []string{"Step: Apps / Files / return", "Manager: " + string(a.seat.manager), "Result: " + a.result()}
}

func (a *app) canCopy() bool { return a.ta != nil && a.ta.TabAware && a.seat.primary }

func (a *app) instructions() [5]string {
	var lines [5]string
	switch a.m.mode {
	case introMode:
		lines[0] = "VirelaiOS runs as a guest on your computer."
		lines[1] = "Terminal lets you type commands."
		lines[2] = "Open and switch apps on the desktop."
		if a.seat.launcher != "" {
			lines[3] = "Press " + a.seat.launcher + " for Apps."
			lines[4] = "Click a tab at the top to switch apps."
		}
		if len(a.topics()) == 0 {
			lines[4] = "No guides available. Refresh or close."
		}
		return lines
	case terminalMode:
		return [5]string{
			"In Terminal, type pwd and press Enter.",
			"It shows the folder you are working in.",
			"Type help to list commands.",
			"Type orient to see which apps are available.",
			"Close Welcome to leave this guide.",
		}
	}
	if a.feedback.open() {
		copy(lines[:], a.note())
		switch {
		case a.feedback == notePreview && a.canCopy():
			lines[3] = "Copy to selection. Paste: Shift+Insert."
		case a.feedback == notePreview:
			lines[3] = "Selection unavailable. Discard to return."
		case a.feedback == noteRefused:
			lines[4] = "Copy failed. Discard to return."
		default: // copied: the panel holds the paste hint until discarded
			lines[3] = "Copied to primary selection."
			lines[4] = "Paste: Shift+Insert. Discard to return."
		}
		return lines
	}
	if a.m.failed != "" || a.seat.problem() != "" {
		lines[0] = a.result()
		lines[1] = "Retry, skip this step or close."
		return lines
	}
	return [5]string{
		"Open Apps with " + a.seat.launcher + ".",
		"Type " + a.seat.labels[filesIndex] + ", then press Enter.",
		"W previews a wave. Space returns to list.",
		gestures()[4].keys + ": pick Welcome to return.",
		"No preview? Return and retry or skip.",
	}
}

func (a *app) act(which action) bool {
	if a.m.quit {
		return false
	}
	for _, choice := range a.topics() {
		if choice.id != which {
			continue
		}
		a.focusSet = false
		a.m = newTour(choice.target)
		if choice.target == tryMode {
			consoleLine("gowelcome: check " + a.result())
		}
		a.showMode()
		return true
	}
	if which >= stuck && which <= copyFeedback && a.m.armed() < 0 {
		return false
	}
	switch which {
	case retry:
		if a.feedback.open() || a.m.done {
			return false
		}
		a.feedback = noteIdle
		a.m.failed, a.m.launched = "", ""
		a.check()
		return true
	case stuck:
		if a.feedback.open() {
			return false
		}
		a.focusSet = false
		a.feedback = notePreview
		consoleLine("gowelcome: note preview")
		return true
	case discard:
		if !a.feedback.open() {
			return false
		}
		a.feedback = noteIdle
		consoleLine("gowelcome: note discarded")
		return true
	case copyFeedback:
		// A copied note is final for the panel's lifetime: re-copying the
		// same bytes buys nothing and the button is gone — the keyboard
		// spelling must refuse too.
		if !a.canCopy() || !a.feedback.open() || a.feedback == noteCopied {
			return false
		}
		body := []byte(strings.Join(a.note(), "\n"))
		if !copyNote(uint32(a.ta.Win), body, appName) {
			a.feedback = noteRefused
		} else {
			a.feedback = noteCopied
			consoleLine("gowelcome: note copied")
		}
		return true
	case report:
		if a.feedback.open() || a.seat.problem() != "" || a.m.failed != "" {
			return false
		}
		consoleLine(markerTry + vi.Itoa64(int64(a.m.step)) + " self-reported")
		a.m.report()
		a.feedback = noteIdle
		a.m.launched = ""
		a.armMarker()
		return true
	case nextStep:
		// The read walk's primary action: the click spelling of Right.
		if a.m.mode != readMode || a.m.atDone() {
			return false
		}
		return a.walk()
	case closeTour:
		a.m.quit = true
		if !a.m.done && !a.session.Suppressed() {
			a.session.Remember(onboarding.Dismissed)
		}
	case skipAll:
		a.m.quit = true
		if !a.m.done {
			a.session.Remember(onboarding.SkippedAll)
			consoleLine("gowelcome: skip all")
		}
	case skipStep:
		if a.m.done || a.m.mode.guide() {
			return false
		}
		if a.m.mode == readMode {
			a.m.readSkipped = true
			return a.walk()
		}
		if i, ok := a.m.skip(); ok {
			a.feedback = noteIdle
			a.m.failed, a.m.launched = "", ""
			consoleLine(markerTry + vi.Itoa64(int64(i)) + " skip")
			a.armMarker()
			return true
		}
	}
	return false
}

// pointer runs the launcher row and the gesture strips: hover tracking on
// every motion, a left press lights the button and fires the one-click
// launch — there is no separate confirm step. A press on a gesture row
// jumps the tour to that step, the click spelling of the arrow keys.
func (a *app) pointer(ev vi.Event) bool {
	x, y := int(ev.Arg0), int(ev.Arg1)
	down := ev.Kind == vi.EvMouseDown && ev.Flags&vi.BtnLeft != 0
	changed := false
	for i := range a.controls {
		b := &a.controls[i]
		hit := !b.Disabled && b.HitTest(x, y)
		if hit && down {
			a.focus, a.focusSet = focusTarget{action(i), -1}, true
			return a.act(action(i))
		}
		if hit != b.Hovered {
			b.Hovered, changed = hit, true
		}
	}
	if a.m.atDone() || a.feedback.open() {
		return changed
	}
	hit := a.m.launcherAt(a.launchRects(), x, y)
	for i := range a.buttons {
		if a.buttons[i].Disabled {
			continue
		}
		if a.buttons[i].Hovered != (i == hit) {
			a.buttons[i].Hovered = i == hit
			changed = true
		}
		p := down && i == hit
		if a.buttons[i].Pressed != p {
			a.buttons[i].Pressed = p
			changed = true
		}
	}
	if down && hit >= 0 {
		a.focus, a.focusSet = focusTarget{launch: hit}, true
		a.launch(hit)
		return true
	}
	// The click-to-step jump is the read walk's spelling of the arrows —
	// the try tour's cursor belongs to reports and skips, so its rows
	// are display-only.
	if down && a.m.mode == readMode {
		if g := a.m.gestureAt(a.gestureRects(), x, y); g >= 0 && g != a.m.step {
			if !a.m.done && g > a.m.step+1 {
				a.m.readSkipped = true
			}
			a.m.step = g
			consoleLine(a.stepMarker())
			return true
		}
	}
	return changed
}

func (a *app) targetButton(f focusTarget) *widgets.Button {
	if f.launch >= 0 {
		return &a.buttons[f.launch]
	}
	return &a.controls[f.act]
}

func (a *app) resolveFocus() {
	a.focusList = a.focusList[:0]
	for _, id := range [...]action{exploreDesktop, useTerminal, findFiles, backToIntro, nextStep, retry, stuck, report, discard, copyFeedback, skipStep, skipAll, closeTour} {
		b := &a.controls[id]
		b.Focused = false
		if !b.Disabled {
			a.focusList = append(a.focusList, focusTarget{id, -1})
		}
	}
	if !a.feedback.open() && !a.m.atDone() {
		for i, b := range a.buttons {
			if !b.Disabled {
				a.focusList = append(a.focusList, focusTarget{launch: i})
			}
		}
	}
	if !a.focusSet || a.targetButton(a.focus).Disabled || (a.focus.launch >= 0 && (a.feedback.open() || a.m.atDone())) {
		a.focus = a.focusList[0]
		a.focusSet = true
	}
	a.targetButton(a.focus).Focused = true
}

func (a *app) navigate(ev vi.Event) bool {
	// Several key events can arrive before the next repaint.
	a.layout()
	if ev.Arg0 == hidReturn || ev.Arg0 == hidSpace {
		if a.focus.launch >= 0 {
			return a.launch(a.focus.launch)
		}
		return a.act(a.focus.act)
	}
	delta := 1
	if ev.Arg0 == hidUp || (ev.Arg0 == hidTab && ev.Flags&vi.ModShift != 0) {
		delta = -1
	}
	for i, f := range a.focusList {
		if f == a.focus {
			n := len(a.focusList)
			a.focus = a.focusList[(i+n+delta)%n]
			consoleLine(markerFocus + a.focus.name())
			return true
		}
	}
	return false
}

func (a *app) key(ev vi.Event) bool {
	if ev.Kind != vi.EvKeyDown {
		return false
	}
	if ev.Flags&(vi.ModCtrl|vi.ModAlt) != 0 {
		return false
	}
	switch ev.Arg0 {
	case hidTab, hidUp, hidDown, hidSpace, hidReturn:
		return a.navigate(ev)
	case hidRight:
		if a.m.mode == tryMode {
			return a.act(skipStep)
		}
		return a.walk()
	case hidLeft:
		if a.m.prev() {
			consoleLine(a.stepMarker())
			return true
		}
		return false
	case keyEscape:
		return a.act(closeTour)
	}
	if i := digitLaunch(ev.Arg1); i >= 0 && !a.m.atDone() && !a.feedback.open() {
		return a.launch(i)
	}
	for _, choice := range a.topics() {
		if unicode.ToUpper(rune(ev.Arg1)) == choice.key {
			return a.act(choice.id)
		}
	}
	switch ev.Arg1 {
	case 'r', 'R':
		return a.act(retry)
	case 't', 'T':
		return a.act(report)
	case 'i', 'I':
		return a.act(stuck)
	case 'd', 'D':
		return a.act(discard)
	case 'c', 'C':
		return a.act(copyFeedback)
	case 's', 'S':
		return a.act(skipStep)
	case 'a', 'A':
		return a.act(skipAll)
	case 'q', 'Q':
		return a.act(closeTour)
	}
	return false
}

// stepMarker reports the step the tour is on — or the done latch when the
// last advance ran the tour to its end.
func (a *app) stepMarker() string {
	if a.m.done {
		return markerStep + "done"
	}
	return markerStep + vi.Itoa64(int64(a.m.step))
}

func (a *app) launch(i int) bool {
	if i < 0 || i >= len(launchers) {
		return false
	}
	l := launchers[i]
	label := a.seat.labels[i]
	if label == "" {
		consoleLine("gowelcome: unavailable " + l.bin)
		return false
	}
	if i == filesIndex && a.m.mode == tryMode {
		return false
	}
	a.feedback = noteIdle
	pid, err := execBin(l.bin)
	if err != nil || pid <= 0 {
		a.m.failed = label
		a.m.launched = ""
		consoleLine(markerLaunchFail + l.bin)
		return true
	}
	a.m.launched = label
	a.m.failed = ""
	consoleLine(markerLaunch + l.bin)
	return true
}

// launchRects is the launchers' live-canvas geometry — the click path's
// copy of what layout() last painted.
func (a *app) launchRects() []rect {
	out := make([]rect, len(a.buttons))
	for i := range a.buttons {
		r := a.buttons[i].R
		out[i] = rect{X: r.X, Y: r.Y, W: r.W, H: r.H}
	}
	return out
}

// gestureRects is the gesture rows' live-canvas geometry — chip through
// description as one strip, the click-to-step hit test's copy of what
// layout() last painted.
func (a *app) gestureRects() []rect {
	out := make([]rect, len(a.chips))
	for i := range a.chips {
		c, d := a.chips[i].R, a.descs[i].R
		out[i] = rect{X: c.X, Y: c.Y, W: d.X + d.W - c.X, H: c.H}
	}
	return out
}

func (a *app) layout() {
	ta := a.ta
	tok := theme.Current
	sc := func(r widgets.Rect) widgets.Rect {
		s := ta.Layout(tabapp.Rect{X: r.X, Y: r.Y, W: r.W, H: r.H}, natW, natH)
		return widgets.Rect{X: s.X, Y: s.Y, W: s.W, H: s.H}
	}

	pad := 12
	if ta.W < natW {
		pad = 16
	}
	full := natW - 2*pad
	sub := "Desktop: " + vi.Itoa64(int64(a.m.step+1)) + " of 5  |  Left / Right"
	switch a.m.mode {
	case introMode:
		sub = "Choose an optional guide"
	case terminalMode:
		sub = "Use Terminal"
	case tryMode:
		if i := a.m.armed(); i >= 0 {
			sub = "Files 1 of 1: preview without editing"
			if a.feedback.open() {
				sub = "Feedback preview - nothing sent"
			}
		}
	}
	a.title = widgets.Text{
		R:     sc(widgets.Rect{X: pad, Y: 10, W: full - 52, H: 24}),
		Label: "Welcome to VirelaiOS",
		Fg:    tok.Text, Bg: tok.Surface,
	}
	a.sub = widgets.Text{
		R:     sc(widgets.Rect{X: pad, Y: 38, W: full - 52, H: 16}),
		Label: sub,
		Fg:    tok.Muted, Bg: tok.Surface,
	}

	rows := gestures()
	if a.seat.manager != desktop.Go {
		rows = make([]gesture, len(rows))
		rows[0] = gesture{"Desktop", "Desktop keys unavailable"}
	} else if a.seat.launcher == "" {
		rows[1] = gesture{"Apps", "Shortcut unavailable"}
	} else {
		rows[1].keys = a.seat.launcher
	}
	if len(a.chips) != len(rows) {
		a.chips = make([]widgets.Text, len(rows))
		a.descs = make([]widgets.Text, len(rows))
	}
	chipW := max(118, (108*natW)/max(1, int(ta.W))+1)
	for i, g := range rows {
		y := 60 + i*29
		chipFg, chipBg, descFg := tok.OnAccent, tok.Accent, tok.Text
		a.chips[i] = widgets.Text{
			R:     sc(widgets.Rect{X: pad, Y: y, W: chipW, H: 26}),
			Label: g.keys,
			Fg:    chipFg, Bg: chipBg,
		}
		a.descs[i] = widgets.Text{
			R:     sc(widgets.Rect{X: pad + chipW + 8, Y: y, W: full - chipW - 8, H: 26}),
			Label: g.text,
			Fg:    descFg, Bg: tok.Surface,
		}
	}
	// The tour's position marker rides the left margin against the row it
	// is on; its plate is the backdrop colour, so only the glyph shows.
	curY := 60 + a.m.step*29
	a.cur = widgets.Text{
		R:     sc(widgets.Rect{X: 0, Y: curY, W: pad, H: 26}),
		Label: ">",
		Fg:    tok.Accent, Bg: tok.Bg,
	}

	// The wave pose (f-artcraft #1250) greets from the header's right
	// edge — the title run never reaches that corner.
	a.mascot = sc(widgets.Rect{X: natW - pad - 48, Y: 4, W: 48, H: 48})

	a.head = widgets.Text{
		R:     sc(widgets.Rect{X: pad, Y: 288, W: full, H: 16}),
		Label: "Optional apps   |   N/A: unavailable",
		Fg:    tok.Muted, Bg: tok.Surface,
	}

	if len(a.buttons) != len(launchers) {
		a.buttons = make([]widgets.Button, len(launchers))
	}
	const gap = 6
	controlW := (full - 2*gap) / 3
	for i := range a.controls {
		a.controls[i].Disabled = true
	}
	set := func(id action, col, y int, label string) {
		b := &a.controls[id]
		b.R = sc(widgets.Rect{X: pad + col*(controlW+gap), Y: y, W: controlW, H: 34})
		b.Label, b.Disabled = label, false
	}
	set(closeTour, 2, 248, "Close (Esc)")
	if !a.m.done {
		set(skipAll, 1, 248, "Skip all (A)")
		if !a.m.mode.guide() {
			set(skipStep, 0, 248, "Skip step (S)")
		}
	}
	if a.m.mode == readMode && !a.m.atDone() {
		set(nextStep, 0, 206, "Next")
		if a.m.step == len(rows)-1 {
			a.controls[nextStep].Label = "Finish"
		}
	}
	if a.m.mode.guide() || a.m.armed() >= 0 {
		textY := 60
		switch {
		case a.m.mode.guide():
			y := 206
			if a.m.mode == introMode {
				y, textY = 60, 102
			}
			set(retry, 0, 248, "Refresh (R)")
			for col, choice := range a.topics() {
				label := choice.label
				if ta.W < natW && choice.id == findFiles {
					label = "Files"
				}
				set(choice.id, col, y, label+" ("+string(choice.key)+")")
			}
		case a.feedback.open():
			set(discard, 0, 206, "Discard (D)")
			if a.canCopy() && a.feedback != noteCopied {
				set(copyFeedback, 2, 206, "Copy (C)")
			}
		default:
			set(retry, 0, 206, "Retry (R)")
			set(stuck, 1, 206, "Stuck? (I)")
			if a.seat.problem() == "" && a.m.failed == "" {
				set(report, 2, 206, "I tried (T)")
			}
		}
		for i, line := range a.instructions() {
			a.lines[i] = widgets.Text{R: sc(widgets.Rect{X: pad, Y: textY + 28*i, W: full, H: 26}), Label: line, Fg: tok.Text, Bg: tok.Surface}
		}
		if a.m.mode == tryMode && !a.feedback.open() {
			a.lines[0].Bg, a.lines[0].Fg = tok.Accent, tok.OnAccent
		}
	}
	btnW := (full - (len(launchers)-1)*gap) / len(launchers)
	for i, label := range a.seat.labels {
		disabled := label == "" || (i == filesIndex && a.m.mode == tryMode)
		if disabled {
			label = "N/A"
		}
		if ta.W < natW && label == "Settings" {
			label = "Prefs"
		}
		if ta.W < natW && label == "Terminal" {
			label = "Term"
		}
		maxChars := (sc(widgets.Rect{W: btnW}).W-6)/8 - 2
		if maxChars > 1 && len([]rune(label)) > maxChars {
			label = string([]rune(label)[:maxChars-1]) + "."
		}
		a.buttons[i] = widgets.Button{
			R:     sc(widgets.Rect{X: pad + i*(btnW+gap), Y: 308, W: btnW, H: 48}),
			Label: vi.Itoa64(int64(i+1)) + " " + label, Disabled: disabled,
			Hovered: a.buttons[i].Hovered,
			Pressed: a.buttons[i].Pressed,
		}
	}

	a.foot = widgets.Text{
		R:     sc(widgets.Rect{X: pad, Y: 362, W: full, H: 16}),
		Label: a.m.footText(),
		Fg:    tok.Muted, Bg: tok.Surface,
	}
	if a.m.failed == "" && a.m.launched == "" && !a.m.atDone() {
		a.foot.Label = "Tab moves focus. Enter or Space selects."
	}
	a.resolveFocus()

	// The done screen's plates — only painted when atDone flips the
	// surface. The mascot stands centre-top with the verdict
	// under it. A v1 cursor alone cannot tell us what happened.
	a.dTitle = widgets.Text{
		R:     sc(widgets.Rect{X: pad, Y: 196, W: full, H: 24}),
		Label: "End of tour",
		Fg:    tok.Text, Bg: tok.Surface,
	}
	dSub := "Left reviews the gestures"
	if a.m.readSkipped {
		dSub = "Steps skipped. Left to review."
	}
	if a.m.mode == tryMode {
		dSub = vi.Itoa64(int64(a.m.tried)) + " tried | " +
			vi.Itoa64(int64(a.m.skipped)) + " skipped of " +
			vi.Itoa64(int64(len(a.m.states)))
		if unknown := len(a.m.states) - a.m.tried - a.m.skipped; unknown > 0 && a.m.done {
			dSub += " | " + vi.Itoa64(int64(unknown)) + " unknown"
		}
	}
	a.dSub = widgets.Text{
		R:     sc(widgets.Rect{X: pad, Y: 224, W: full, H: 16}),
		Label: dSub,
		Fg:    tok.Muted, Bg: tok.Surface,
	}
	a.dMascot = sc(widgets.Rect{X: natW/2 - 48, Y: 84, W: 96, H: 96})
}

func (a *app) draw() {
	a.paintCanvas(a.ta.Canvas())
	if a.paintW != a.ta.W || a.paintH != a.ta.H {
		a.paintW, a.paintH = a.ta.W, a.ta.H
		consoleLine(markerResized + vi.Itoa64(int64(a.paintW)) + "x" + vi.Itoa64(int64(a.paintH)))
	}
}

// paintCanvas renders the laid-out tour onto cv — split from draw so the
// host tests can pin the painted surface on a BufferCanvas without a bound
// window (the calc golden's pattern: Canvas() on the host is the
// FillerCanvas degrade, not the chrome this app paints in the guest).
func (a *app) paintCanvas(cv widgets.Canvas) {
	if cv == nil {
		return
	}
	a.layout()
	cv.FillRect(widgets.Rect{W: int(a.ta.W), H: int(a.ta.H)}, draw.Opaque(tabapp.FillRGB()))
	for i := range a.controls {
		if !a.controls[i].Disabled {
			a.controls[i].Draw(cv)
		}
	}
	if a.m.atDone() {
		a.paintDone(cv)
		return
	}
	a.title.Draw(cv)
	a.sub.Draw(cv)
	// M203 (#3338): the delivered mascot wave — an upgrade on the header,
	// never a dependency: a share without MSC_WAVE keeps the text-only
	// layout (Load's nil is the degrade signal).
	if bc, ok := cv.(*draw.BufferCanvas); ok {
		if m := art.Load(art.MascotWave); m != nil {
			draw.BlitScaled(bc, m, a.mascot)
		}
	}
	if a.m.mode != readMode {
		for i := range a.lines {
			if a.lines[i].Label != "" {
				a.lines[i].Draw(cv)
			}
		}
		if a.feedback.open() {
			return
		}
	} else {
		for i := range a.chips {
			a.chips[i].Draw(cv)
			a.descs[i].Draw(cv)
		}
		a.cur.Draw(cv)
	}
	a.head.Draw(cv)
	for i := range a.buttons {
		a.buttons[i].Draw(cv)
	}
	a.foot.Draw(cv)
}

func (a *app) paintDone(cv widgets.Canvas) {
	a.dTitle.Draw(cv)
	a.dSub.Draw(cv)
	if bc, ok := cv.(*draw.BufferCanvas); ok {
		pose := art.MascotCelebrate
		if a.m.readSkipped || (a.m.mode == tryMode && a.m.tried != len(a.m.states)) {
			pose = art.MascotThink
		}
		if m := art.Load(pose); m != nil {
			draw.BlitScaled(bc, m, a.dMascot)
			if !doneMascotShown {
				doneMascotShown = true
				consoleLine(markerDoneMascot +
					vi.Itoa64(int64(m.W)) + "x" + vi.Itoa64(int64(m.H)))
			}
		}
	}
	a.foot.Draw(cv)
}

// applyRestored lands a decoded envelope on the live tour and returns the
// marker to print — "" when the seat handed nothing over. It runs from
// OnInitialPresent so the blob applies AFTER the first paint, the card's
// ordering. The envelope's appver is the app's own stale check: a foreign
// version or a torn blob is refused by name, never silently misread, and
// a done-flag restore keeps the tour finished rather than re-running it.
func (a *app) applyRestored(st tour, ok bool) string {
	if a.ta == nil || !a.ta.Restored {
		return ""
	}
	if a.ta.RestoredVersion != stateAppVer {
		return markerState + "refused ver=" + vi.Itoa64(int64(a.ta.RestoredVersion))
	}
	if !ok {
		return markerState + "refused bad"
	}
	a.m = st
	a.checkGuide()
	line := markerState + "restored step=" + vi.Itoa64(int64(a.m.step))
	if a.m.done {
		line += " done"
	}
	return line
}
