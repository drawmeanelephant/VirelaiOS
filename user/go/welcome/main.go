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

	"virelai/appkit"
	"virelai/art"
	"virelai/chords"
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
	// run's observed counts, and the celebrate pose's decode receipt.
	markerMode       = "gowelcome: mode "
	markerTry        = "gowelcome: try "
	markerDone       = "gowelcome: done"
	markerDoneMascot = "gowelcome: done mascot qoi "
	// markerState prefixes the M195b envelope report: "saved step=" /
	// "restored step=" / "refused <why>" — same vocabulary NOTE and
	// GOCALC print for theirs.
	markerState = "gowelcome: state "

	keyEscape = 0x29

	// ADR 0009 row 1: arg0 carries the HID usage, arg1 the decoded
	// symbol — the tour's arrow keys are read from arg0 (as NOTE reads
	// its arrows).
	hidRight = 0x4f
	hidLeft  = 0x50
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
	actionCount
)

// Feedback is ephemeral: restoring a tour never reopens or publishes a note.
type feedbackState uint8

const (
	noteIdle feedbackState = iota
	notePreview
	noteRefused
	noteCopied
)

func (s feedbackState) open() bool { return s == notePreview || s == noteRefused }

type app struct {
	seat     availability
	feedback feedbackState
	lines    [5]widgets.Text
	ta       *tabapp.TabApp
	m        tour
	session  onboarding.Session
	controls [actionCount]widgets.Button
	title    widgets.Text
	sub      widgets.Text
	cur      widgets.Text
	chips    []widgets.Text
	descs    []widgets.Text
	head     widgets.Text
	buttons  []widgets.Button
	foot     widgets.Text
	mascot   widgets.Rect
	dTitle   widgets.Text
	dSub     widgets.Text
	dMascot  widgets.Rect
}

// doneMascotShown latches the one-shot decode receipt for the staged
// celebrate pose (MSC_CELB) standing on the done screen — the same
// latch shape gosnap/gostore keep for theirs.
var doneMascotShown bool

// parseMode reads the tour-mode argv: the bare exec is the interactive
// tour, --read keeps the read-only walk. ok=false names the arg refused
// — argv[0] is the image name, not a flag (the agentd loop's rule).
func parseMode(args []string) (try bool, bad string) {
	try = true
	for i, a := range args {
		if i == 0 && a == appName {
			continue
		}
		switch a {
		case "--try":
			try = true
		case "--read":
			try = false
		default:
			return try, a
		}
	}
	return try, ""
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

	tryMode, bad := parseMode(vi.Args())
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

	a = &app{ta: ta, m: newTour(tryMode), session: onboarding.Load()}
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
		// The mode line reports the flow the blob's say produced — a
		// try envelope on a reopen resumes interactive whatever argv
		// asked for — then the armed marker names the step waiting on
		// a response (none on a restored done tour: its screen is up).
		if a.m.try {
			consoleLine(markerMode + "try")
		} else {
			consoleLine(markerMode + "read")
		}
		if i := a.m.armed(); i >= 0 {
			consoleLine(markerTry + vi.Itoa64(int64(i)) + " armed")
		}
		consoleLine(markerReady)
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
	if a.m.readSkipped || (a.m.try && a.m.tried != len(a.m.states)) {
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

func (a *app) check() {
	a.seat = available(queryDesktop())
	consoleLine("gowelcome: check " + a.result())
}

// Only fixed descriptions reach the note. Do not include catalogue text,
// window titles, clipboard contents or raw errors.
func (a *app) result() string {
	if a.m.failed != "" {
		return "The app could not open."
	}
	if problem := a.seat.problem(a.m.step); problem != "" {
		return problem
	}
	if a.m.step == 0 {
		return "Files listed; task not verified."
	}
	return "Desktop detected; task not verified."
}

func (a *app) note() []string {
	return []string{"Step: " + practice[a.m.step].name, "Manager: " + string(a.seat.manager), "Result: " + a.result()}
}

func (a *app) canCopy() bool { return a.ta != nil && a.ta.TabAware && a.seat.primary }

func (a *app) instructions() [5]string {
	var lines [5]string
	if a.feedback.open() {
		copy(lines[:], a.note())
		lines[3] = "Primary selection unavailable. Discard to return."
		if a.canCopy() {
			lines[3] = "Copy to primary selection. Paste: Shift+Insert."
		}
		if a.feedback == noteRefused {
			lines[4] = "Primary selection unavailable. Copy failed."
		}
		return lines
	}
	if a.m.failed != "" || a.seat.problem(a.m.step) != "" {
		lines[0] = a.result()
		lines[1] = "Retry to check again, skip this step or close."
		return lines
	}
	row := practice[a.m.step].row
	if row < 0 {
		closeKeys := seatChord("close", chords.Chord{Mods: chords.ModCtrl | chords.ModShift, Usage: chords.UsageW})
		return [5]string{
			"1. Press " + a.seat.launcher + " to see Apps.",
			"2. Type " + a.seat.labels[1] + ". Enter opens a folder list.",
			"3. " + closeKeys + " closes it and returns here.",
			"Already open? Switch tabs instead of closing it.",
			"Back here? Choose I tried to continue.",
		}
	}
	g := gestures()[row]
	lines[0], lines[1] = g.keys, g.text
	lines[3] = "Return to Welcome and choose I tried."
	return lines
}

func (a *app) act(which action) bool {
	if a.m.quit {
		return false
	}
	if which > retry && a.m.armed() < 0 {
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
		if !a.canCopy() || !a.feedback.open() {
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
		if a.feedback.open() || a.seat.problem(a.m.step) != "" || a.m.failed != "" {
			return false
		}
		consoleLine(markerTry + vi.Itoa64(int64(a.m.step)) + " self-reported")
		a.m.report()
		a.feedback = noteIdle
		a.m.launched = ""
		a.armMarker()
		return true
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
		if a.m.done {
			return false
		}
		if !a.m.try {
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
		return a.launch(hit) || true
	}
	// The click-to-step jump is the read walk's spelling of the arrows —
	// the try tour's cursor belongs to reports and skips, so its rows
	// are display-only.
	if down && !a.m.try {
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

// Right still advances the read walk and skips the armed try step.
func (a *app) key(ev vi.Event) bool {
	if ev.Kind != vi.EvKeyDown {
		return false
	}
	if ev.Flags&(vi.ModCtrl|vi.ModAlt) != 0 {
		return false
	}
	switch ev.Arg0 {
	case hidRight:
		if a.m.try {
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
	full := natW - 2*pad
	sub := "Five gestures for the first hour"
	if a.m.try {
		if i := a.m.armed(); i >= 0 {
			sub = "Self-guided: " + practice[i].name
			if a.feedback.open() {
				sub = "Note preview - nothing sent"
			}
		}
	}
	a.title = widgets.Text{
		R:     sc(widgets.Rect{X: pad, Y: 10, W: full, H: 24}),
		Label: "Welcome to VirelaiOS",
		Fg:    tok.Text, Bg: tok.Surface,
	}
	a.sub = widgets.Text{
		R:     sc(widgets.Rect{X: pad, Y: 38, W: full, H: 16}),
		Label: sub,
		Fg:    tok.Muted, Bg: tok.Surface,
	}

	rows := gestures()
	if a.seat.manager != desktop.Go {
		rows = make([]gesture, len(rows))
		rows[0] = gesture{"Desktop", "Go desktop gestures unavailable here."}
	} else if a.seat.launcher == "" {
		rows[1] = gesture{"Apps", "Shortcut unavailable"}
	} else {
		rows[1].keys = a.seat.launcher
	}
	if len(a.chips) != len(rows) {
		a.chips = make([]widgets.Text, len(rows))
		a.descs = make([]widgets.Text, len(rows))
	}
	const chipW = 118
	for i, g := range rows {
		y := 60 + i*37
		chipFg, chipBg, descFg := tok.OnAccent, tok.Accent, tok.Text
		a.chips[i] = widgets.Text{
			R:     sc(widgets.Rect{X: pad, Y: y, W: chipW, H: 32}),
			Label: g.keys,
			Fg:    chipFg, Bg: chipBg,
		}
		a.descs[i] = widgets.Text{
			R:     sc(widgets.Rect{X: pad + chipW + 8, Y: y, W: full - chipW - 8, H: 32}),
			Label: g.text,
			Fg:    descFg, Bg: tok.Surface,
		}
	}
	// The tour's position marker rides the left margin against the row it
	// is on; its plate is the backdrop colour, so only the glyph shows.
	curY := 60 + a.m.step*37 + 11
	a.cur = widgets.Text{
		R:     sc(widgets.Rect{X: 0, Y: curY, W: pad, H: 10}),
		Label: ">",
		Fg:    tok.Accent, Bg: tok.Bg,
	}

	// The wave pose (f-artcraft #1250) greets from the header's right
	// edge — the title run never reaches that corner.
	a.mascot = sc(widgets.Rect{X: natW - pad - 48, Y: 4, W: 48, H: 48})

	a.head = widgets.Text{
		R:     sc(widgets.Rect{X: pad, Y: 288, W: full, H: 16}),
		Label: "App shortcuts - N/A: unavailable. R checks again.",
		Fg:    tok.Muted, Bg: tok.Surface,
	}

	if len(a.buttons) != len(launchers) {
		a.buttons = make([]widgets.Button, len(launchers))
	}
	const gap = 8
	controlW := (full - 2*gap) / 3
	for i := range a.controls {
		a.controls[i].Disabled = true
	}
	for i, label := range [...]string{skipStep: "Skip step (S)", skipAll: "Skip all (A)", closeTour: "Close (Esc)"} {
		b := &a.controls[i]
		b.R = sc(widgets.Rect{X: pad + i*(controlW+gap), Y: 248, W: controlW, H: 34})
		b.Label = label
		b.Disabled = a.m.done && action(i) != closeTour
	}
	if a.m.armed() >= 0 {
		set := func(id action, col int, label string) {
			b := &a.controls[id]
			b.R = sc(widgets.Rect{X: pad + col*(controlW+gap), Y: 206, W: controlW, H: 34})
			b.Label, b.Disabled = label, false
		}
		if a.feedback.open() {
			// A double-click on I got stuck must not copy the note.
			set(discard, 0, "Discard (D)")
			if a.canCopy() {
				set(copyFeedback, 2, "Copy (C)")
			}
		} else {
			set(retry, 0, "Retry (R)")
			set(stuck, 1, "I got stuck (I)")
			if a.seat.problem(a.m.step) == "" && a.m.failed == "" {
				set(report, 2, "I tried (T)")
			}
		}
		for i, line := range a.instructions() {
			a.lines[i] = widgets.Text{R: sc(widgets.Rect{X: pad, Y: 60 + 28*i, W: full, H: 26}), Label: line, Fg: tok.Text, Bg: tok.Surface}
		}
	}
	btnW := (full - (len(launchers)-1)*gap) / len(launchers)
	for i, label := range a.seat.labels {
		disabled := label == ""
		if disabled {
			label = "N/A"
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
	if a.feedback == noteCopied {
		a.foot.Label = "Copied to primary selection. Paste: Shift+Insert."
	}

	// The done screen's plates — only painted when atDone flips the
	// surface. The celebrate pose stands centre-top with the verdict
	// under it. A v1 cursor alone cannot tell us what happened.
	a.dTitle = widgets.Text{
		R:     sc(widgets.Rect{X: pad, Y: 196, W: full, H: 24}),
		Label: "End of tour",
		Fg:    tok.Text, Bg: tok.Surface,
	}
	dSub := "Use Left to review the gestures"
	if a.m.try {
		dSub = vi.Itoa64(int64(a.m.tried)) + " tried · " +
			vi.Itoa64(int64(a.m.skipped)) + " skipped of " +
			vi.Itoa64(int64(len(practice)))
		if unknown := len(a.m.states) - a.m.tried - a.m.skipped; unknown > 0 && a.m.done {
			dSub += " · " + vi.Itoa64(int64(unknown)) + " unknown"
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
	if a.m.try {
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

// paintDone renders the #3769 completion surface — the celebrate pose
// (MSC_CELB) standing over the verdict line — and prints its one-shot
// decode receipt, the mascot convention from #3687: QOI decode ->
// paint -> `app: <pose> qoi` receipt -> class-B pin. The degrade
// contract is the fleet's: an absent or refused asset, or a canvas
// that is not a pixel buffer, keeps the text-only plate.
func (a *app) paintDone(cv widgets.Canvas) {
	a.dTitle.Draw(cv)
	a.dSub.Draw(cv)
	if bc, ok := cv.(*draw.BufferCanvas); ok {
		if m := art.Load(art.MascotCelebrate); m != nil {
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
	line := markerState + "restored step=" + vi.Itoa64(int64(a.m.step))
	if a.m.done {
		line += " done"
	}
	return line
}
