package main

import (
	"strings"
	"testing"

	"virelai/appcatalog"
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

func TestUnrelatedActivityDoesNotAdvance(t *testing.T) {
	old := execBin
	defer func() { execBin = old }()
	for _, pid := range []int64{-1, 17} {
		execBin = func(string, ...string) (int64, error) { return pid, nil }
		a := app{m: newTour(tryMode), seat: testSeat()}
		a.key(vi.Event{Kind: vi.EvKeyDown, Arg1: '5'})
		a.handle(vi.Event{Kind: vi.EvWinBlur})
		a.handle(vi.Event{Kind: vi.EvWinFocus})
		if a.m.armed() != 0 || a.m.tried != 0 {
			t.Fatalf("exec %d and focus changes advanced practice: %+v", pid, a.m)
		}
	}
}

// The card's bar: exactly five gestures and the five named launchers.
func TestTourTables(t *testing.T) {
	gs := gestures()
	if len(gs) != 5 {
		t.Fatalf("gestures = %d, want 5", len(gs))
	}
	for i, g := range gs {
		if g.keys == "" || g.text == "" {
			t.Fatalf("gesture %d has an empty side: %+v", i, g)
		}
	}
	// The chord chips are spelled from the seat's own registry — pin the
	// spellings the tour teaches so a re-homed chord is a deliberate edit,
	// not drift.
	wantKeys := []string{"CLICK", "CTRL+SPACE", "CTRL+TAB", "DRAG", "CTRL+SHIFT+P"}
	for i, want := range wantKeys {
		if gs[i].keys != want {
			t.Fatalf("gesture %d chip = %q, want %q", i, gs[i].keys, want)
		}
	}
	// And the spellings still resolve against the live registry: a seat row
	// losing its binding would empty the chip rather than lie.
	for _, want := range []struct {
		action string
		chord  chords.Chord
	}{
		{"launcher", chords.Chord{Mods: chords.ModCtrl, Usage: chords.UsageSpace}},
		{"cycle-focus", chords.Chord{Mods: chords.ModCtrl, Usage: chords.UsageTab}},
		{"palette", chords.Chord{Mods: chords.ModCtrl | chords.ModShift, Usage: chords.UsageP}},
	} {
		if seatChord(want.action, want.chord) == "" {
			t.Fatalf("seatChord(%q) resolved empty — the registry lost the row", want.action)
		}
	}

	if len(launchers) != 5 {
		t.Fatalf("launchers = %d, want 5", len(launchers))
	}
	wantBins := []string{"GOSET.ELF", "GOFILES.ELF", "GOSTORE.ELF", "GOTERM.ELF", "GOHELP.ELF"}
	wantLabels := []string{"Settings", "Files", "Store", "Terminal", "Help"}
	for i := range launchers {
		if launchers[i].bin != wantBins[i] || launchers[i].label != wantLabels[i] {
			t.Fatalf("launcher %d = %+v, want %s %s", i, launchers[i], wantLabels[i], wantBins[i])
		}
	}
}

func TestDigitLaunch(t *testing.T) {
	for ch := uint32('1'); ch <= '5'; ch++ {
		if got := digitLaunch(ch); got != int(ch-'1') {
			t.Fatalf("digitLaunch(%c) = %d", ch, got)
		}
	}
	for _, ch := range []uint32{'0', '6', 'a', ' '} {
		if digitLaunch(ch) != -1 {
			t.Fatalf("digitLaunch(%c) did not refuse", ch)
		}
	}
}

func TestFootText(t *testing.T) {
	m := newTour(readMode)
	if got := m.footText(); got != "step 1 of 5 · arrows walk · 1-5 launch · esc closes" {
		t.Fatalf("idle foot = %q", got)
	}
	m.step = 2
	if got := m.footText(); got != "step 3 of 5 · arrows walk · 1-5 launch · esc closes" {
		t.Fatalf("stepped foot = %q", got)
	}
	m.launched = "GOTERM.ELF"
	if got := m.footText(); got != "Launch requested: GOTERM.ELF" {
		t.Fatalf("launched foot = %q", got)
	}
	m.launched, m.failed = "", "GOSET.ELF"
	if got := m.footText(); got != "could not start GOSET.ELF" {
		t.Fatalf("failed foot = %q", got)
	}
	m.failed = ""
	m.done = true
	if got := m.footText(); got != "Esc closes Welcome and returns to your work." {
		t.Fatalf("done foot = %q", got)
	}
}

// Click routes: a point inside button i fires launcher i; outside fires
// nothing. The rects come from the same layout the paint used — no
// duplicated geometry.
func TestLauncherHitTest(t *testing.T) {
	a := &app{ta: &tabapp.TabApp{W: natW, H: natH}, m: newTour(readMode), seat: testSeat()}
	a.layout()
	rects := a.launchRects()
	if len(rects) != 5 {
		t.Fatalf("launchRects = %d", len(rects))
	}
	for i, r := range rects {
		if got := a.m.launcherAt(rects, r.X+r.W/2, r.Y+r.H/2); got != i {
			t.Fatalf("centre of button %d hit %d", i, got)
		}
	}
	if got := a.m.launcherAt(rects, 4, 4); got != -1 {
		t.Fatalf("outside point hit launcher %d", got)
	}
	// The gap between two adjacent buttons is dead space.
	mid := rects[0]
	if got := a.m.launcherAt(rects, mid.X+mid.W+1, mid.Y+mid.H/2); got != -1 {
		t.Fatalf("gap point hit launcher %d", got)
	}
}

// The click path end to end: a left-down inside a button execs its bin via
// the seam; hover alone fires nothing.
func TestPointerLaunchesThroughExecSeam(t *testing.T) {
	var execs []string
	old := execBin
	execBin = func(name string, args ...string) (int64, error) {
		execs = append(execs, name)
		return 42, nil
	}
	defer func() { execBin = old }()

	a := &app{ta: &tabapp.TabApp{W: natW, H: natH}, m: newTour(readMode), seat: testSeat()}
	a.layout()
	r := a.launchRects()[3] // Terminal
	// Hover first: no exec, but the hover state repaints.
	if !a.pointer(vi.Event{Kind: vi.EvMouseMove, Arg0: uint32(r.X + r.W/2), Arg1: uint32(r.Y + r.H/2)}) {
		t.Fatal("hover over a launcher did not repaint")
	}
	if len(execs) != 0 {
		t.Fatalf("hover exec'd %v", execs)
	}
	a.pointer(vi.Event{Kind: vi.EvMouseDown, Flags: vi.BtnLeft, Arg0: uint32(r.X + r.W/2), Arg1: uint32(r.Y + r.H/2)})
	if len(execs) != 1 || execs[0] != "GOTERM.ELF" {
		t.Fatalf("click exec'd %v, want GOTERM.ELF", execs)
	}
	if a.m.launched != "Terminal" {
		t.Fatalf("launched = %q", a.m.launched)
	}
	// A click in the dead zone launches nothing.
	a.pointer(vi.Event{Kind: vi.EvMouseDown, Flags: vi.BtnLeft, Arg0: 4, Arg1: 4})
	if len(execs) != 1 {
		t.Fatalf("dead-zone click exec'd %v", execs)
	}
	// The designed Help button (apps-V1R00 `btn/Help`, #3790) execs
	// GOHELP.ELF — the same bare launch the palette's help row takes.
	r = a.launchRects()[4]
	a.pointer(vi.Event{Kind: vi.EvMouseDown, Flags: vi.BtnLeft, Arg0: uint32(r.X + r.W/2), Arg1: uint32(r.Y + r.H/2)})
	if len(execs) != 2 || execs[1] != "GOHELP.ELF" {
		t.Fatalf("Help click exec'd %v, want GOHELP.ELF", execs)
	}
}

func TestKeyLaunchAndQuit(t *testing.T) {
	var execs []string
	old := execBin
	execBin = func(name string, args ...string) (int64, error) {
		execs = append(execs, name)
		return 7, nil
	}
	defer func() { execBin = old }()

	a := &app{ta: &tabapp.TabApp{W: natW, H: natH}, m: newTour(readMode), seat: testSeat()}
	a.key(vi.Event{Kind: vi.EvKeyDown, Arg1: '2'})
	if len(execs) != 1 || execs[0] != "GOFILES.ELF" {
		t.Fatalf("'2' exec'd %v, want GOFILES.ELF", execs)
	}
	// A ctrl-modified digit is the seat's chord space, not the tour's.
	a.key(vi.Event{Kind: vi.EvKeyDown, Flags: vi.ModCtrl, Arg1: '3'})
	if len(execs) != 1 {
		t.Fatalf("ctrl+digit leaked a launch: %v", execs)
	}
	a.key(vi.Event{Kind: vi.EvKeyDown, Arg0: keyEscape})
	if !a.m.quit {
		t.Fatal("escape did not latch quit")
	}
}

// The render leg: the frame's plates land where layout put them, in the
// theme's own colours, and glyph runs paint ink inside them.
func TestWelcomeFramePaints(t *testing.T) {
	a := &app{ta: &tabapp.TabApp{W: natW, H: natH}, m: newTour(readMode), seat: testSeat()}
	c := &draw.BufferCanvas{Pix: make([]uint32, natW*natH), W: natW, H: natH}
	a.paintCanvas(c)

	px := func(x, y int) uint32 { return c.Pix[y*c.W+x] }

	if got := px(1, natH-2); got != op(theme.Current.Bg) {
		t.Fatalf("backdrop = %#x, want opaque Bg %#x", got, op(theme.Current.Bg))
	}
	// A gesture chip carries the accent plate.
	chip := a.chips[0].R
	if got := px(chip.X+chip.W/2, chip.Y+chip.H/2); got != op(theme.Current.Accent) {
		t.Fatalf("gesture chip = %#x, want accent %#x", got, op(theme.Current.Accent))
	}
	// A description row carries the surface plate.
	desc := a.descs[0].R
	if got := px(desc.X+desc.W-4, desc.Y+4); got != op(theme.Current.Surface) {
		t.Fatalf("desc plate = %#x, want surface %#x", got, op(theme.Current.Surface))
	}
	// A launcher button: border around an idle face.
	btn := a.buttons[0].R
	if got := px(btn.X+4, btn.Y+4); got != op(theme.Current.BtnIdle) {
		t.Fatalf("button face = %#x, want idle %#x", got, op(theme.Current.BtnIdle))
	}
	// Text ran: something inside the canvas is the label ink.
	ink := 0
	for _, p := range c.Pix {
		if p == op(theme.Current.Text) || p == op(theme.Current.OnAccent) || p == op(theme.Current.Muted) {
			ink++
		}
	}
	if ink < 200 {
		t.Fatalf("only %d label-ink pixels — the tour's text did not paint", ink)
	}
}

// Hover repaints the button face — the pointer feedback a one-click
// launcher owes the user.
func TestHoverRepaintsButton(t *testing.T) {
	a := &app{ta: &tabapp.TabApp{W: natW, H: natH}, m: newTour(readMode), seat: testSeat()}
	c := &draw.BufferCanvas{Pix: make([]uint32, natW*natH), W: natW, H: natH}
	a.paintCanvas(c)

	r := a.launchRects()[0]
	a.pointer(vi.Event{Kind: vi.EvMouseMove, Arg0: uint32(r.X + r.W/2), Arg1: uint32(r.Y + r.H/2)})
	a.paintCanvas(c)
	if got := c.Pix[(r.Y+4)*c.W+r.X+4]; got != op(theme.Current.BtnHover) {
		t.Fatalf("hovered face = %#x, want hover %#x", got, op(theme.Current.BtnHover))
	}
}

func op(rgb uint32) uint32 { return rgb | 0xff000000 }

// --- M195b (#3307): the tour step + the appver-1 envelope ------------------

// The step walk: Right advances to the last row then latches done, Left
// steps back without clearing the latch, both ends are bounded.
func TestStepWalk(t *testing.T) {
	m := newTour(readMode)
	if m.step != 0 || m.done {
		t.Fatalf("fresh tour = step %d done %v", m.step, m.done)
	}
	// Already at the first row: back is a no-op, not a wrap.
	if m.prev() {
		t.Fatal("prev at step 0 moved")
	}
	for want := 1; want <= 4; want++ {
		if !m.next() || m.step != want {
			t.Fatalf("next %d = step %d", want, m.step)
		}
	}
	if !m.next() || !m.done {
		t.Fatal("advancing past the last row did not latch done")
	}
	if m.next() {
		t.Fatal("a finished tour advanced again")
	}
	// The latch is sticky: reviewing an earlier row keeps the tour done.
	if !m.prev() || m.step != 3 || !m.done {
		t.Fatalf("prev after done = step %d done %v", m.step, m.done)
	}
}

// Click-to-step: a point inside gesture row i jumps the tour to step i —
// the pointer spelling of the arrow keys, over the same laid-out strips
// the paint produced.
func TestGestureHitTest(t *testing.T) {
	a := &app{ta: &tabapp.TabApp{W: natW, H: natH}, m: newTour(readMode), seat: testSeat()}
	a.layout()
	rects := a.gestureRects()
	if len(rects) != 5 {
		t.Fatalf("gestureRects = %d", len(rects))
	}
	for i, r := range rects {
		if got := a.m.gestureAt(rects, r.X+r.W/2, r.Y+r.H/2); got != i {
			t.Fatalf("centre of row %d hit %d", i, got)
		}
	}
	if got := a.m.gestureAt(rects, 4, 4); got != -1 {
		t.Fatalf("outside point hit row %d", got)
	}
	// A real click on row 2 moves the tour there.
	a.pointer(vi.Event{Kind: vi.EvMouseDown, Flags: vi.BtnLeft,
		Arg0: uint32(rects[2].X + rects[2].W/2), Arg1: uint32(rects[2].Y + rects[2].H/2)})
	if a.m.step != 2 {
		t.Fatalf("row click left step = %d", a.m.step)
	}
}

// Arrow keys walk the tour; a ctrl-modified arrow stays the seat's chord
// space. Esc and q dismiss without claiming completion.
func TestKeyStepsAndDismiss(t *testing.T) {
	a := &app{ta: &tabapp.TabApp{W: natW, H: natH}, m: newTour(readMode), seat: testSeat()}
	if !a.key(vi.Event{Kind: vi.EvKeyDown, Arg0: hidRight}) || a.m.step != 1 {
		t.Fatalf("right = step %d", a.m.step)
	}
	if !a.key(vi.Event{Kind: vi.EvKeyDown, Arg0: hidLeft}) || a.m.step != 0 {
		t.Fatalf("left = step %d", a.m.step)
	}
	if a.key(vi.Event{Kind: vi.EvKeyDown, Flags: vi.ModCtrl, Arg0: hidRight}) {
		t.Fatal("ctrl+right leaked a step")
	}
	if a.m.step != 0 {
		t.Fatalf("ctrl+right moved step = %d", a.m.step)
	}
	a.key(vi.Event{Kind: vi.EvKeyDown, Arg0: keyEscape})
	if !a.m.quit || a.m.done || a.session.Outcome() != onboarding.Dismissed {
		t.Fatalf("escape = quit %v done %v", a.m.quit, a.m.done)
	}
}

// The envelope round-trips the two durable fields and refuses the foreign
// cases by name: wrong length, wrong fmtver, unknown flag bits, nonzero
// reserved. A step byte past the live table clamps, never refuses.
func TestTourEnvelope(t *testing.T) {
	m := newTour(readMode)
	m.step = 3
	m.done = true
	st, ok := decodeTourState(m.encode())
	if !ok || st.step != 3 || !st.done {
		t.Fatalf("round-trip = %+v ok=%v", st, ok)
	}
	m2 := newTour(readMode)
	st, ok = decodeTourState(m2.encode())
	if !ok || st.step != 0 || st.done {
		t.Fatalf("fresh round-trip = %+v ok=%v", st, ok)
	}
	for i, b := range [][]byte{
		{},                         // short
		{1, 0, 0},                  // truncated
		{1, 0, 0, 0, 0},            // trailing byte
		{4, 0, 0, 0},               // foreign fmtver
		{1, flagDone | 0x80, 0, 0}, // unknown flag bit
		{1, 0, 0, 1},               // nonzero reserved
	} {
		if _, ok := decodeTourState(b); ok {
			t.Fatalf("blob %d decoded: %x", i, b)
		}
	}
	// A step byte beyond the table clamps to the last row — the blob is
	// well-formed, so it degrades rather than refusing.
	st, ok = decodeTourState([]byte{1, 0, 250, 0})
	if !ok || st.step != len(gestures())-1 {
		t.Fatalf("clamp = %+v ok=%v", st, ok)
	}
}

// The apply side: a restored blob lands step+done on the live tour, a
// done-flag restore keeps the tour finished, and refusals name
// themselves. No blob waiting is a silent fresh start.
func TestApplyRestored(t *testing.T) {
	// No stored envelope: nothing to report, nothing applied.
	a := &app{ta: &tabapp.TabApp{W: natW, H: natH}, m: newTour(readMode), seat: testSeat()}
	if line := a.applyRestored(tour{}, false); line != "" {
		t.Fatalf("no-restore marker = %q", line)
	}
	// A mid-tour blob restores the step the seat saved.
	a.ta.Restored, a.ta.RestoredVersion = true, stateAppVer
	st, _ := decodeTourState([]byte{stateFmtVer, 0, 2, 0})
	line := a.applyRestored(st, true)
	if a.m.step != 2 || a.m.done {
		t.Fatalf("applied = step %d done %v", a.m.step, a.m.done)
	}
	if line != "gowelcome: state restored step=2" {
		t.Fatalf("restored marker = %q", line)
	}
	// A completed tour restores complete — the latch does not re-run it.
	a2 := &app{ta: &tabapp.TabApp{W: natW, H: natH}, m: newTour(readMode)}
	a2.ta.Restored, a2.ta.RestoredVersion = true, stateAppVer
	st, _ = decodeTourState([]byte{stateFmtVer, flagDone, 4, 0})
	line = a2.applyRestored(st, true)
	if !a2.m.done || a2.m.step != 4 {
		t.Fatalf("done restore = step %d done %v", a2.m.step, a2.m.done)
	}
	if line != "gowelcome: state restored step=4 done" {
		t.Fatalf("done marker = %q", line)
	}
	// The refusals, each named: foreign appver, torn blob.
	a3 := &app{ta: &tabapp.TabApp{W: natW, H: natH}, m: newTour(readMode)}
	a3.ta.Restored, a3.ta.RestoredVersion = true, 9
	if line := a3.applyRestored(tour{}, true); line != "gowelcome: state refused ver=9" {
		t.Fatalf("ver refusal = %q", line)
	}
	a3.ta.RestoredVersion = stateAppVer
	if line := a3.applyRestored(tour{}, false); line != "gowelcome: state refused bad" {
		t.Fatalf("bad refusal = %q", line)
	}
	if a3.m.step != 0 || a3.m.done {
		t.Fatalf("a refused blob still applied: step %d done %v", a3.m.step, a3.m.done)
	}
}

func TestVisibleTargets(t *testing.T) {
	for _, size := range [][2]uint32{{384, 288}, {512, 384}, {1280, 670}} {
		for _, mode := range []tourMode{introMode, terminalMode, readMode, tryMode} {
			a := app{ta: &tabapp.TabApp{W: size[0], H: size[1], TabAware: true}, seat: testSeat(), m: newTour(mode)}
			check := func() {
				t.Helper()
				a.layout()
				var plates []widgets.Rect
				add := func(r widgets.Rect, label string, pad int) {
					t.Helper()
					if r.X < 0 || r.Y < 0 || r.X+r.W > int(size[0]) || r.Y+r.H > int(size[1]) || r.W < 8*len([]rune(label))+pad || r.H < 8+pad {
						t.Fatalf("%v %s: %q clipped in %+v", size, mode, label, r)
					}
					for _, p := range plates {
						if r.X < p.X+p.W && p.X < r.X+r.W && r.Y < p.Y+p.H && p.Y < r.Y+r.H {
							t.Fatalf("%q overlaps %+v", label, p)
						}
					}
					plates = append(plates, r)
				}
				focused := 0
				button := func(b widgets.Button) {
					if !b.Disabled {
						add(b.R, b.Label, 6)
						if b.Focused {
							focused++
						}
					}
				}
				for _, b := range a.controls {
					button(b)
				}
				labels := []widgets.Text{a.title, a.sub}
				if a.m.atDone() {
					labels = []widgets.Text{a.dTitle, a.dSub, a.foot}
				} else {
					if mode == readMode {
						labels = append(labels, a.chips...)
						labels = append(labels, a.descs...)
					} else {
						labels = append(labels, a.lines[:]...)
					}
					if !a.feedback.open() {
						for _, b := range a.buttons {
							button(b)
						}
						labels = append(labels, a.head, a.foot)
					}
				}
				if focused != 1 {
					t.Fatalf("focused buttons: %d", focused)
				}
				for _, l := range labels {
					if l.Label != "" {
						add(l.R, l.Label, 4)
					}
				}
			}
			check()
			if mode == tryMode {
				a.m.failed = "Settings"
				check()
				a.act(stuck)
				check()
				a.act(skipStep)
				check()
			}
		}
	}
}

func TestKeyboardRoute(t *testing.T) {
	a := app{ta: &tabapp.TabApp{W: 384, H: 288, TabAware: true}, seat: testSeat(), m: newTour(introMode)}
	a.layout()
	press := func(k uint32) { a.handle(vi.Event{Kind: vi.EvKeyDown, Arg0: k}); a.layout() }
	want := func(id action) {
		t.Helper()
		if !a.controls[id].Focused || a.controls[id].Disabled {
			t.Fatalf("expected focus on %s", actionNames[id])
		}
	}
	want(exploreDesktop)
	press(hidTab)
	want(useTerminal)
	press(hidDown)
	want(findFiles)
	a.handle(vi.Event{Kind: vi.EvKeyDown, Arg0: hidTab, Flags: vi.ModShift})
	a.layout()
	want(useTerminal)
	press(hidTab)
	press(hidReturn)
	want(retry)
	press(hidTab)
	want(stuck)
	press(hidSpace)
	want(discard)
	press(hidTab)
	want(copyFeedback)
	press(hidUp)
	press(hidReturn)
	want(retry)
	press(hidUp)
	if !a.buttons[4].Focused {
		t.Fatal("reverse wrap missed Help")
	}
	press(hidDown)
	press(hidDown)
	press(hidDown)
	want(report)
	press(hidReturn)
	want(closeTour)
	if a.session.Outcome() != onboarding.Completed {
		t.Fatal("report did not finish")
	}
}

func TestPractice(t *testing.T) {
	oldQuery, oldExec, oldCopy := queryDesktop, execBin, copyNote
	defer func() { queryDesktop, execBin, copyNote = oldQuery, oldExec, oldCopy }()
	seat := desktop.Snapshot{Manager: desktop.Go, Launcher: "ctrl+space"}
	queryDesktop = func() desktop.Snapshot { return seat }
	execBin = func(string, ...string) (int64, error) { t.Fatal("unexpected launch"); return 0, nil }
	clipboard := "sentinel"
	copyNote = func(_ uint32, p []byte, _ string) bool { clipboard = string(p); return true }
	a := app{m: newTour(tryMode), ta: &tabapp.TabApp{TabAware: true}}
	key := func(k uint32) { a.handle(vi.Event{Kind: vi.EvKeyDown, Arg1: k}) }
	key('r')
	key('t')
	if a.m.armed() != 0 || !strings.Contains(a.instructions()[0], "Files unavailable") {
		t.Fatal(a.instructions())
	}
	key('i')
	key('2')
	key('d')
	if a.feedback.open() || clipboard != "sentinel" || a.m.armed() != 0 || a.session.Suppressed() {
		t.Fatal("discard changed state")
	}
	seat.Apps = []appcatalog.AppEntry{{Bin: "GOFILES.ELF", Label: "Files"}, {Label: "private"}, {Bin: "GOWELCOME.ELF", Selection: "primary"}}
	key('r')
	key('r')
	if !strings.Contains(a.instructions()[0], "ctrl+space") || !strings.Contains(a.instructions()[2], "return") {
		t.Fatal(a.instructions())
	}
	key('i')
	key('c')
	if clipboard != "Step: Apps / Files / return\nManager: GOTABWM\nResult: Files listed; task not verified." {
		t.Fatal(clipboard)
	}
	key('2')
	key('t')
	if !a.feedback.open() || a.m.atDone() || !strings.Contains(a.instructions()[3], "Copied") {
		t.Fatal("copy exposed report")
	}
	key('d')
	key('t')
	if !a.m.atDone() || a.m.tried != 1 || a.session.Outcome() != onboarding.Completed {
		t.Fatal(a.m)
	}
}

func TestPreviewPointerAndClipboardRefusal(t *testing.T) {
	old := copyNote
	defer func() { copyNote = old }()
	writes := 0
	copyNote = func(uint32, []byte, string) bool { writes++; return false }
	a := app{ta: &tabapp.TabApp{W: 1280, H: 720, TabAware: true}, m: newTour(tryMode), seat: testSeat()}
	a.layout()
	click := func(which action) {
		r := a.controls[which].R
		a.handle(vi.Event{Kind: vi.EvMouseDown, Flags: vi.BtnLeft,
			Arg0: uint32(r.X + r.W/2), Arg1: uint32(r.Y + r.H/2)})
		a.layout()
	}
	click(stuck)
	click(stuck)
	if !a.feedback.open() || writes != 0 {
		t.Fatal("double-click copied or dismissed the preview")
	}
	click(copyFeedback)
	if !a.feedback.open() || writes != 1 || !strings.Contains(a.lines[4].Label, "failed") {
		t.Fatal("clipboard refusal lost the note or gave no explanation")
	}
	click(discard)
	if a.feedback.open() || writes != 1 || a.m.armed() != 0 {
		t.Fatal("discard changed the clipboard or task")
	}
}

func TestPracticeUnsupported(t *testing.T) {
	for _, manager := range []desktop.Manager{desktop.Unknown, desktop.Zig, desktop.Wnd, "private"} {
		a := app{m: newTour(tryMode), seat: available(desktop.Snapshot{Manager: manager})}
		if a.act(report) || strings.Contains(strings.Join(a.note(), ""), "private") {
			t.Fatal(a.note())
		}
		a.act(skipStep)
		a.act(closeTour)
		if !a.m.quit || a.m.tried != 0 || a.m.skipped != 1 {
			t.Fatal(a.m)
		}
	}
}

func TestOldTryReceiptsAreNotReports(t *testing.T) {
	st, ok := decodeTourState([]byte{2, flagTry, 3, 0, 1, 2, 1, 0, 0, 0})
	if !ok || st.armed() != 3 || st.tried != 0 || st.skipped != 1 || st.states[0] != stepUnknown {
		t.Fatal(st)
	}
}

func TestTourControls(t *testing.T) {
	for _, mode := range []tourMode{tryMode, readMode} {
		model := newTour(mode)
		for _, pointer := range []bool{true, false} {
			for _, exit := range []action{closeTour, skipAll} {
				for step := range model.stepsLen() {
					a := &app{ta: &tabapp.TabApp{W: 1280, H: 720}, m: newTour(mode)}
					press := func(which action) {
						a.layout()
						if pointer {
							r := a.controls[which].R
							a.handle(vi.Event{Kind: vi.EvMouseDown, Flags: vi.BtnLeft,
								Arg0: uint32(r.X + r.W/2), Arg1: uint32(r.Y + r.H/2)})
						} else {
							a.handle(vi.Event{Kind: vi.EvKeyDown, Arg1: [actionCount]uint32{'s', 'a', 'q'}[which]})
						}
					}
					for range step {
						press(skipStep)
					}
					if a.m.step != step || a.m.quit || a.session.Suppressed() || (mode == tryMode && a.m.skipped != step) {
						t.Fatalf("skip to %d (pointer=%v): %+v", step, pointer, a.m)
					}
					press(exit)
					want := onboarding.Dismissed
					if exit == skipAll {
						want = onboarding.SkippedAll
					}
					if !a.m.quit || a.m.done || a.m.tried != 0 || a.session.Outcome() != want {
						t.Fatalf("exit %s (pointer=%v): %+v outcome=%s", want, pointer, a.m, a.session.Outcome())
					}
				}
			}
		}
	}
}

func TestReplayKeepsSuppression(t *testing.T) {
	a := &app{m: newTour(readMode)}
	for range len(gestures()) {
		a.handle(vi.Event{Kind: vi.EvKeyDown, Arg0: hidRight})
	}
	if !a.m.atDone() || a.session.Outcome() != onboarding.Completed {
		t.Fatal("read walk did not finish")
	}
	replay := &app{m: newTour(tryMode), session: a.session}
	replay.handle(vi.Event{Kind: vi.EvKeyDown, Arg0: hidRight})
	if !replay.m.atDone() || !replay.session.Suppressed() {
		t.Fatal("replay blocked or invitation rearmed")
	}
	replay.act(closeTour)
	if replay.session.Outcome() != onboarding.FinishedWithSkips {
		t.Fatal("closing replay erased prior completion")
	}
	for _, mode := range []tourMode{tryMode, readMode} {
		a := &app{m: newTour(mode)}
		for range a.m.stepsLen() {
			a.act(skipStep)
		}
		a.act(closeTour)
		if !a.m.quit || a.session.Outcome() != onboarding.FinishedWithSkips {
			t.Fatal("skipped steps counted as completion")
		}
	}
}

func TestParseMode(t *testing.T) {
	for _, tc := range []struct {
		args []string
		mode tourMode
		bad  string
	}{
		{nil, introMode, ""},
		{[]string{appName}, introMode, ""},
		{[]string{appName, "--try"}, tryMode, ""},
		{[]string{appName, "--read"}, readMode, ""},
		{[]string{appName, "--bogus"}, introMode, "--bogus"},
		{[]string{appName, "--read", "extra"}, readMode, "extra"},
	} {
		mode, bad := parseMode(tc.args)
		if mode != tc.mode || bad != tc.bad {
			t.Fatalf("parseMode(%v) = %v %q, want %v %q", tc.args, mode, bad, tc.mode, tc.bad)
		}
	}
}

func TestStartingPoints(t *testing.T) {
	old := execBin
	defer func() { execBin = old }()
	execBin = func(string, ...string) (int64, error) { t.Fatal("topic opened another tab"); return 0, nil }
	for _, files := range []bool{true, false} {
		for _, pointer := range []bool{true, false} {
			for _, tc := range []struct {
				button action
				key    uint32
			}{{exploreDesktop, 'd'}, {useTerminal, 't'}, {findFiles, 'f'}} {
				seat := desktop.Snapshot{Manager: desktop.Go, Launcher: "ctrl+space",
					Apps: []appcatalog.AppEntry{{Bin: "GOTERM.ELF", Label: "Terminal"}}}
				if files {
					seat.Apps = append(seat.Apps, appcatalog.AppEntry{Bin: "GOFILES.ELF", Label: "Folders"})
				}
				mode, _ := parseMode([]string{appName})
				a := app{m: newTour(mode), seat: available(seat), ta: &tabapp.TabApp{W: natW, H: natH}}
				a.layout()
				if a.controls[findFiles].Disabled == files || a.controls[exploreDesktop].Disabled ||
					a.controls[useTerminal].Disabled || !strings.Contains(a.lines[3].Label, seat.Launcher) {
					t.Fatalf("wrong topics for %+v", seat)
				}
				if !files && tc.button == findFiles && pointer {
					continue
				}
				if pointer {
					r := a.controls[tc.button].R
					a.handle(vi.Event{Kind: vi.EvMouseDown, Flags: vi.BtnLeft,
						Arg0: uint32(r.X + r.W/2), Arg1: uint32(r.Y + r.H/2)})
				} else {
					a.handle(vi.Event{Kind: vi.EvKeyDown, Arg1: tc.key})
				}
				a.layout()
				switch tc.button {
				case exploreDesktop:
					if a.chips[1].Label != seat.Launcher || !a.handle(vi.Event{Kind: vi.EvKeyDown, Arg0: hidRight}) || a.m.step != 1 {
						t.Fatal("Desktop did not open the gesture walk")
					}
				case useTerminal:
					if !strings.Contains(a.lines[0].Label, "pwd") || a.controls[backToIntro].Disabled {
						t.Fatal("missing Terminal instructions or way back")
					}
					a.handle(vi.Event{Kind: vi.EvKeyDown, Arg1: 'b'})
					if a.m.mode != introMode {
						t.Fatal("Back lost the starting points")
					}
				case findFiles:
					if files && (a.m.armed() != 0 || !strings.Contains(a.lines[1].Label, "Folders")) {
						t.Fatal("Files did not open the local practice task")
					}
					if !files && a.m.mode != introMode {
						t.Fatal("missing Files was keyboard accessible")
					}
				}
				if a.m.done || a.m.quit || a.m.tried != 0 || a.m.skipped != 0 || a.session.Suppressed() {
					t.Fatalf("topic changed progress: %+v", a.m)
				}
			}
		}
	}
}

func TestIntroductionRefreshAndExit(t *testing.T) {
	old := queryDesktop
	defer func() { queryDesktop = old }()
	seat := desktop.Snapshot{Manager: desktop.Unknown}
	queryDesktop = func() desktop.Snapshot { return seat }
	a := app{m: newTour(introMode), ta: &tabapp.TabApp{W: natW, H: natH}}
	a.check()
	a.layout()
	for _, k := range "dtf" {
		a.handle(vi.Event{Kind: vi.EvKeyDown, Arg1: uint32(k)})
	}
	if a.m.mode != introMode || a.lines[3].Label != "" || !a.controls[exploreDesktop].Disabled ||
		!a.controls[useTerminal].Disabled || !a.controls[findFiles].Disabled {
		t.Fatal("unknown desktop offered unsupported actions")
	}
	seat = desktop.Snapshot{Manager: desktop.Go, Launcher: "ctrl+space",
		Apps: []appcatalog.AppEntry{{Bin: "GOFILES.ELF", Label: "Files"}}}
	a.handle(vi.Event{Kind: vi.EvKeyDown, Arg1: 'r'})
	a.layout()
	if a.controls[findFiles].Disabled || !a.controls[useTerminal].Disabled {
		t.Fatal("refresh did not update starting points")
	}
	a.handle(vi.Event{Kind: vi.EvKeyDown, Arg0: keyEscape})
	if !a.m.quit || a.session.Outcome() != onboarding.Dismissed {
		t.Fatal("immediate close counted as progress")
	}
}

func TestDoubleClickFindFilesDoesNotReport(t *testing.T) {
	a := app{m: newTour(introMode), seat: testSeat(), ta: &tabapp.TabApp{W: natW, H: natH}}
	a.layout()
	r := a.controls[findFiles].R
	for range 2 {
		a.handle(vi.Event{Kind: vi.EvMouseDown, Flags: vi.BtnLeft,
			Arg0: uint32(r.X + r.W/2), Arg1: uint32(r.Y + r.H/2)})
		a.layout()
	}
	if a.m.armed() != 0 || a.m.tried != 0 {
		t.Fatal("double click reported unattempted Files practice")
	}
}

func TestGuideRestore(t *testing.T) {
	for _, mode := range []tourMode{introMode, terminalMode} {
		m := newTour(mode)
		saved := m.encode()
		st, ok := decodeTourState(saved)
		if !ok || st.mode != mode || st.armed() >= 0 || st.done {
			t.Fatalf("restored %s as %+v", mode, st)
		}
		saved[2] = 1
		if _, ok := decodeTourState(saved); ok {
			t.Fatal("guide accepted a progress cursor")
		}
		a := app{m: st}
		a.handle(vi.Event{Kind: vi.EvKeyDown, Arg1: 'a'})
		if !a.m.quit || a.session.Outcome() != onboarding.SkippedAll {
			t.Fatal("skip all lost on restore")
		}
	}
}

func TestRestoredGuideUsesCurrentDesktop(t *testing.T) {
	a := app{ta: &tabapp.TabApp{W: natW, H: natH, Restored: true, RestoredVersion: stateAppVer}, seat: testSeat()}
	guide := newTour(terminalMode)
	cv := &draw.BufferCanvas{Pix: make([]uint32, natW*natH), W: natW, H: natH}
	a.applyRestored(guide, true)
	a.paintCanvas(cv)
	if a.sub.Label != "Use Terminal" || a.controls[backToIntro].Disabled {
		t.Fatal("restored session lost the selected guide")
	}
	a.seat = available(desktop.Snapshot{Manager: desktop.Go, Launcher: "ctrl+space"})
	a.applyRestored(guide, true)
	a.paintCanvas(cv)
	if !a.controls[useTerminal].Disabled || a.controls[exploreDesktop].Disabled {
		t.Fatal("restore offered a missing Terminal")
	}
	button := a.controls[exploreDesktop].R
	if cv.Pix[(button.Y+4)*natW+button.X+4] != op(theme.Current.BtnIdle) {
		t.Fatal("Desktop topic was not painted")
	}
}

// The flagTry bit round-trips the mode through the envelope; an old
// read blob stays read, foreign flag bits still refuse whole.
func TestTryEnvelope(t *testing.T) {
	m, ok := decodeTourState([]byte{3, flagTry, 4, 0, 1, 2, 1, 2, 0, 0})
	if !ok {
		t.Fatal("old save refused")
	}
	mid, ok := decodeTourState(m.encode())
	if !ok || mid.armed() != 4 || mid.tried != 2 || mid.skipped != 2 ||
		mid.states[0] != stepReported || mid.states[1] != stepSkipped || mid.states[2] != stepReported || mid.states[3] != stepSkipped {
		t.Fatalf("mixed restore = %+v", mid)
	}
	m = mid
	m.report()
	st, ok := decodeTourState(m.encode())
	if !ok || st.step != 4 || !st.done || st.mode != tryMode || st.tried != 3 || st.skipped != 2 {
		t.Fatalf("try round-trip = %+v ok=%v", st, ok)
	}
	st, ok = decodeTourState([]byte{stateFmtVer, 0, 3, 0})
	if !ok || st.mode == tryMode {
		t.Fatalf("read blob decoded try: %+v", st)
	}
	if _, ok = decodeTourState([]byte{stateFmtVer, flagDone | flagTry | 0x80, 0, 0}); ok {
		t.Fatal("an unknown flag bit decoded")
	}
	// The try clamp bound is the six-row try table, not the five rows.
	st, ok = decodeTourState([]byte{1, flagTry, 250, 0})
	if !ok || st.step != legacySteps-1 {
		t.Fatalf("try clamp = %+v ok=%v", st, ok)
	}
}

func TestRefuseInconsistentTryProgress(t *testing.T) {
	m, ok := decodeTourState([]byte{3, flagTry, 4, 0, 1, 2, 2, 2, 0, 0})
	if !ok {
		t.Fatal("old save refused")
	}
	for _, corrupt := range []func([]byte) []byte{
		func(b []byte) []byte { return b[:len(b)-1] },
		func(b []byte) []byte { b[4] = 0xff; return b },
		func(b []byte) []byte { b[4] = byte(stepPending); return b },
		func(b []byte) []byte { b[7] = byte(stepPending); return b },
		func(b []byte) []byte { b[8] = byte(stepSkipped); return b },
	} {
		b := corrupt(m.encode())
		if _, ok := decodeTourState(b); ok {
			t.Fatalf("accepted inconsistent progress %x", b)
		}
	}
}

// A restored try blob resumes interactive: the mode lands, rows before
// the cursor settle without inventing evidence, and a done blob stays
// finished on the done screen.
func TestApplyRestoredTry(t *testing.T) {
	a := &app{ta: &tabapp.TabApp{W: natW, H: natH}, m: newTour(tryMode)}
	a.ta.Restored, a.ta.RestoredVersion = true, stateAppVer
	st, _ := decodeTourState([]byte{1, flagTry, 4, 0})
	a.applyRestored(st, true)
	if a.m.mode != tryMode || a.m.step != 4 || a.m.armed() != 4 {
		t.Fatalf("restored try = mode %v step %d armed %d", a.m.mode, a.m.step, a.m.armed())
	}
	for i := 0; i < 4; i++ {
		if a.m.states[i] != stepUnknown {
			t.Fatalf("legacy row %d invented an outcome: %v", i, a.m.states[i])
		}
	}
	a.m.skip()
	resumed, ok := decodeTourState(a.m.encode())
	if !ok || !resumed.atDone() || resumed.states[0] != stepUnknown || resumed.skipped != 1 || resumed.tried != 0 {
		t.Fatalf("legacy migration lost progress: %+v", resumed)
	}
	// A read blob over a try exec downgrades the live tour too.
	a2 := &app{ta: &tabapp.TabApp{W: natW, H: natH}, m: newTour(tryMode)}
	a2.ta.Restored, a2.ta.RestoredVersion = true, stateAppVer
	st2, _ := decodeTourState([]byte{stateFmtVer, 0, 2, 0})
	a2.applyRestored(st2, true)
	if a2.m.mode != readMode || a2.m.states != nil || a2.m.step != 2 {
		t.Fatalf("read restore = mode %v states %v step %d", a2.m.mode, a2.m.states, a2.m.step)
	}
	// A finished blob keeps the done screen up on the reopen.
	a3 := &app{ta: &tabapp.TabApp{W: natW, H: natH}, m: newTour(tryMode)}
	a3.ta.Restored, a3.ta.RestoredVersion = true, stateAppVer
	st3, _ := decodeTourState([]byte{1, flagDone | flagTry, 5, 0})
	a3.applyRestored(st3, true)
	a3.layout()
	if !a3.m.atDone() || a3.m.tried != 0 || a3.m.skipped != 0 || a3.dSub.Label != "0 tried | 0 skipped of 6 | 6 unknown" {
		t.Fatalf("restored done = done %v step %d", a3.m.done, a3.m.step)
	}
}

// The completion surface: the celebrate pose blits through the same
// degrade contract as the wave, the receipt prints once, and the
// counts line names this run's observed record.
func TestDoneScreenPaints(t *testing.T) {
	art.Reset()
	defer art.Reset()
	art.Stage(art.MascotThink, &draw.BufferCanvas{
		Pix: []uint32{0xffff0000}, W: 1, H: 1,
	})
	var lines []string
	old := consoleLine
	consoleLine = func(s string) { lines = append(lines, s) }
	defer func() { consoleLine = old }()
	oldShown := doneMascotShown
	doneMascotShown = false
	defer func() { doneMascotShown = oldShown }()

	a := &app{ta: &tabapp.TabApp{W: natW, H: natH}, m: newTour(tryMode)}
	a.m, _ = decodeTourState([]byte{3, flagTry | flagDone, 5, 0, 1, 2, 1, 1, 2, 1})
	c := &draw.BufferCanvas{Pix: make([]uint32, natW*natH), W: natW, H: natH}
	a.paintCanvas(c)
	// The staged pose painted inside its rect.
	m := a.dMascot
	if got := c.Pix[(m.Y+m.H/2)*c.W+m.X+m.W/2]; got != 0xffff0000 {
		t.Fatalf("done mascot pixel = %#x", got)
	}
	if len(lines) != 1 || lines[0] != "gowelcome: done mascot qoi 1x1" {
		t.Fatalf("receipt lines = %v", lines)
	}
	// The receipt is one-shot across repaints.
	a.paintCanvas(c)
	if len(lines) != 1 {
		t.Fatalf("receipt repeated: %v", lines)
	}
	if a.dSub.Label != "4 tried | 2 skipped of 6" {
		t.Fatalf("counts line = %q", a.dSub.Label)
	}
}

func testSeat() availability {
	s := desktop.Snapshot{Manager: desktop.Go, Launcher: "ctrl+space"}
	s.Apps = []appcatalog.AppEntry{{Bin: "GOWELCOME.ELF", Selection: "primary"}}
	for _, l := range launchers {
		s.Apps = append(s.Apps, appcatalog.AppEntry{Bin: l.bin, Label: l.label})
	}
	return available(s)
}
func TestShortcutRefresh(t *testing.T) {
	old, query := execBin, queryDesktop
	defer func() { execBin, queryDesktop = old, query }()
	var calls []string
	execBin = func(bin string, _ ...string) (int64, error) { calls = append(calls, bin); return 7, nil }
	seat := desktop.Snapshot{Manager: desktop.Unknown}
	queryDesktop = func() desktop.Snapshot { return seat }
	a := app{ta: &tabapp.TabApp{W: natW, H: natH}, m: newTour(readMode)}
	key := func(k uint32) { a.key(vi.Event{Kind: vi.EvKeyDown, Arg1: k}) }
	key('r')
	a.layout()
	key('2')
	r := a.launchRects()[1]
	a.pointer(vi.Event{Kind: vi.EvMouseDown, Flags: vi.BtnLeft, Arg0: uint32(r.X + 2), Arg1: uint32(r.Y + 2)})
	if !a.buttons[1].Disabled || a.chips[1].Label != "" || a.canCopy() {
		t.Fatal("unsupported actions offered")
	}
	seat = desktop.Snapshot{Manager: desktop.Go, Launcher: "ctrl+space", Apps: []appcatalog.AppEntry{{Bin: "GOFILES.ELF", Label: "Folders"}}}
	key('r')
	a.layout()
	if len(calls) != 0 || a.buttons[1].Label != "2 Folders" || a.canCopy() {
		t.Fatal(calls, a.buttons[1])
	}
	key('1')
	key('2')
	if len(calls) != 1 || calls[0] != "GOFILES.ELF" {
		t.Fatal(calls)
	}
}
