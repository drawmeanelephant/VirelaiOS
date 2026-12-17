// Command welcome offers a self-guided practice tour and a read-only walk.
package main

import (
	"strings"

	"virelai/chords"
	"virelai/desktop"
)

// gesture is one taught row: the spelling painted on the key chip and a
// one-line description of what the move does.
type gesture struct {
	keys string
	text string
}

// seatChord pulls the seat's OWN spelling of a bound action out of the
// global registry (virelai/chords is the normative table hid.go dispatches
// from), matched on the full chord — an action with several spellings
// (cycle-focus rides alt+tab AND ctrl+tab) names the one the tour teaches.
// A re-homed chord then updates the tour for free instead of stranding it
// on a dead spelling — and a missing row yields "", which the tests
// refuse, so a registry edit can never silently empty a chip.
func seatChord(action string, want chords.Chord) string {
	for _, r := range chords.Global {
		if r.Scope == chords.ScopeSeat && r.Action == action && r.Chord == want {
			return strings.ToUpper(r.Chord.String())
		}
	}
	return ""
}

// gestures is the first hour's five moves. The two pointer moves have no
// chord to borrow; the three bound rows spell theirs from the registry.
func gestures() []gesture {
	return []gesture{
		{"CLICK", "focus a tab — the rail up top lists open windows"},
		{seatChord("launcher", chords.Chord{Mods: chords.ModCtrl, Usage: chords.UsageSpace}), "summon the launcher — the whole app catalogue"},
		{seatChord("cycle-focus", chords.Chord{Mods: chords.ModCtrl, Usage: chords.UsageTab}), "cycle the open tabs · +shift steps back"},
		{"DRAG", "drag a rail tab to reorder it"},
		{seatChord("palette", chords.Chord{Mods: chords.ModCtrl | chords.ModShift, Usage: chords.UsageP}), "command palette — find anything"},
	}
}

// launcher is a one-click app start: the button label and the ELF it
// execs. These are the five daily apps the tour hands a newcomer —
// Settings, Files, Store and Terminal are all dock-side catalogue rows,
// and Help is the designed row the apps sheet adds (apps-V1R00's
// `btn/Help`): the same bare GOHELP.ELF the palette's help row execs,
// opening the browser's index.
type launcher struct {
	label string
	bin   string
}

const (
	filesIndex    = 1
	terminalIndex = 3
)

var launchers = [...]launcher{
	{"Settings", "GOSET.ELF"},
	{"Files", "GOFILES.ELF"},
	{"Store", "GOSTORE.ELF"},
	{"Terminal", "GOTERM.ELF"},
	{"Help", "GOHELP.ELF"},
}

// Keep the six cursor positions from #3769. The first now teaches the
// entire Files round trip: Welcome is behind Apps and Files during it.
var practice = [...]struct {
	name string
	row  int // corresponding gesture, or -1 for the Files walkthrough
}{
	{"Apps / Files / return", -1},
	{"Apps", 1},
	{"Focus", 0},
	{"Reorder", 3},
	{"Palette", 4},
	{"Cycle", 2},
}

type stepState uint8

const (
	stepPending  stepState = iota
	stepReported           // explicitly marked by the user, not verified by the seat
	stepSkipped
	stepUnknown
)

type availability struct {
	primary  bool
	manager  desktop.Manager
	launcher string
	labels   [len(launchers)]string
}

func available(s desktop.Snapshot) availability {
	v := availability{manager: s.Manager}
	switch s.Manager {
	case desktop.Go:
		v.launcher = s.Launcher
	case desktop.Zig, desktop.Wnd, desktop.None:
	default:
		v.manager = desktop.Unknown
	}
	for _, app := range s.Apps {
		if app.Bin == "GOWELCOME.ELF" && app.Selection == "primary" && v.manager == desktop.Go {
			v.primary = true
		}
		for i, l := range launchers {
			if app.Bin == l.bin && len(app.Args) == 0 && v.manager != desktop.Unknown && v.manager != desktop.None {
				v.labels[i] = app.Label
			}

		}
	}
	return v
}

func (v availability) problem(step int) string {
	if v.manager != desktop.Go {
		return "This task needs the GOTABWM desktop."
	}
	if step <= 1 && v.launcher == "" {
		return "Apps shortcut unavailable."
	}
	if step == 0 && v.labels[filesIndex] == "" {
		return "Files unavailable in Apps."
	}
	return ""
}

type tourMode string

const (
	introMode    tourMode = "intro"
	terminalMode tourMode = "terminal"
	readMode     tourMode = "read"
	tryMode      tourMode = "try"
)

func (m tourMode) guide() bool { return m == introMode || m == terminalMode }

// Reaching the end, leaving the window and trying a step are independent.
type tour struct {
	step        int  // cursor: gesture row in read mode, armed try-step in try mode
	done        bool // reached the end, possibly with skips
	mode        tourMode
	states      []stepState // per try-step outcome; nil in read mode
	tried       int
	skipped     int
	readSkipped bool
	hover       int    // launcher index under the pointer; -1 when none
	pressed     int    // launcher index held on a left press; -1 when none
	launched    string // last bin the tour successfully started
	failed      string // last bin the exec refused
	quit        bool
}

func newTour(mode tourMode) tour {
	t := tour{hover: -1, pressed: -1, mode: mode}
	if mode == tryMode {
		t.states = make([]stepState, len(practice))
	}
	return t
}

// stepsLen is the cursor's bound — the try table in try mode, the
// gesture rows on the read-only walk.
func (t *tour) stepsLen() int {
	if t.mode == tryMode {
		return len(practice)
	}
	return len(gestures())
}

// atDone reports that the painted surface flips to the completion
// screen: the tour is finished AND the cursor sits at its end — the
// read walk's look-back keeps the rows up for review while the latch
// itself stays set.
func (t *tour) atDone() bool {
	return t.done && t.step >= t.stepsLen()-1
}

// armed is the try-step awaiting a response: the cursor row while it
// is pending. -1 in read mode, on a finished tour, or off-table.
func (t *tour) armed() int {
	if t.mode != tryMode || t.done || t.step < 0 || t.step >= len(t.states) {
		return -1
	}
	if t.states[t.step] != stepPending {
		return -1
	}
	return t.step
}

// advance moves the cursor to the next pending row after i; none left
// latches the tour done. It only looks forward — rows resolve in order,
// so a pending row is never behind the cursor.
func (t *tour) advance() int {
	for j := t.step + 1; j < len(t.states); j++ {
		if t.states[j] == stepPending {
			t.step = j
			return j
		}
	}
	t.done = true
	return -1
}

func (t *tour) report() {
	t.states[t.step] = stepReported
	t.tried++
	t.advance()
}

func (t *tour) skip() (i int, ok bool) {
	i = t.armed()
	if i < 0 {
		return -1, false
	}
	t.states[i] = stepSkipped
	t.skipped++
	t.advance()
	return i, true
}

// next steps the tour one gesture forward; stepping past the last row
// latches done — the tour ran to its end. The latch is sticky: stepping
// back to review an earlier row does not un-complete a finished tour.
// The try tour advances only on an explicit response or a skip.
func (t *tour) next() bool {
	if t.mode != readMode {
		return false
	}
	if t.step < len(gestures())-1 {
		t.step++
		return true
	}
	if !t.done {
		t.done = true
		return true
	}
	return false
}

// prev steps the tour one gesture back. The done latch survives — once
// the tour reached its end it stays complete. Try mode keeps the whole
// table painted with per-row outcomes instead of a walk-back cursor.
func (t *tour) prev() bool {
	if t.mode != readMode || t.step == 0 {
		return false
	}
	t.step--
	return true
}

// launcherAt maps a canvas point to a launcher index over the laid-out
// button rects, or -1. Kept on the model so the click path and the tests
// share one mapping — a rect drift cannot split the two.
func (t *tour) launcherAt(rects []rect, x, y int) int {
	for i := range launchers {
		if i < len(rects) && rects[i].contains(x, y) {
			return i
		}
	}
	return -1
}

// gestureAt maps a canvas point to a gesture row over the laid-out row
// strips, or -1 — a click on a row jumps the tour to that step. Kept on
// the model so the click path and the tests share one mapping, the same
// rule launcherAt keeps.
func (t *tour) gestureAt(rects []rect, x, y int) int {
	for i := range rects {
		if rects[i].contains(x, y) {
			return i
		}
	}
	return -1
}

// digitLaunch maps the keyboard spelling of a launch: '1'..'5' fire the
// same exec as a click on that button. Out-of-range is no launch.
func digitLaunch(ch uint32) int {
	if ch >= '1' && ch < '1'+uint32(len(launchers)) {
		return int(ch - '1')
	}
	return -1
}

// footText is the status line: the launch outcome when one ran, else the
// tour's progress — done names the finished state, the running tour names
// its step.
func (t *tour) footText() string {
	if t.failed != "" {
		return "could not start " + t.failed
	}
	if t.launched != "" {
		return "Launch requested: " + t.launched
	}
	if t.done {
		return "Reopen Welcome from the launcher to replay"
	}
	if t.mode.guide() {
		return "Guides stay in Welcome. Number keys open apps."
	}
	n := t.step
	if n < 0 {
		n = 0
	}
	if n >= t.stepsLen() {
		n = t.stepsLen() - 1
	}
	if t.mode == tryMode {
		return "Retry checks availability without opening a window."
	}
	return "step " + string(rune('1'+n)) + " of 5 · arrows walk · 1-5 launch · esc closes"
}

// rect is a canvas-space box; contains is the hit test the pointer path
// and the tests share.
type rect struct{ X, Y, W, H int }

func (r rect) contains(x, y int) bool {
	return x >= r.X && x < r.X+r.W && y >= r.Y && y < r.Y+r.H
}

// The guides have no progress. Keep v3 read and practice payloads intact
// so restoring an existing walk never sends it back to the introduction.
const (
	stateFmtVer = 3
	guideFmtVer = 4
	stateAppVer = 1

	flagDone        = 1 << 0
	flagTry         = 1 << 1
	flagReadSkipped = 1 << 2
)

func (t *tour) encode() []byte {
	switch t.mode {
	case introMode:
		return []byte{guideFmtVer, 'I', 0, 0}
	case terminalMode:
		return []byte{guideFmtVer, 'T', 0, 0}
	}
	var flags byte
	if t.done {
		flags |= flagDone
	}
	if t.mode == tryMode {
		flags |= flagTry
	}
	if t.readSkipped {
		flags |= flagReadSkipped
	}
	b := []byte{stateFmtVer, flags, byte(t.step), 0}
	for _, s := range t.states {
		b = append(b, byte(s))
	}
	return b
}

func decodeTourState(b []byte) (tour, bool) {
	if len(b) == 4 && b[0] == guideFmtVer && b[2] == 0 && b[3] == 0 {
		switch b[1] {
		case 'I':
			return newTour(introMode), true
		case 'T':
			return newTour(terminalMode), true
		}
	}
	if len(b) < 4 || (b[0] < 1 || b[0] > stateFmtVer) || b[3] != 0 {
		return tour{}, false
	}
	legacy := b[0] == 1
	mode := readMode
	if b[1]&flagTry != 0 {
		mode = tryMode
	}
	st := newTour(mode)
	flags, size := byte(flagDone|flagTry), 4
	if !legacy {
		size += len(st.states)
		if mode == readMode {
			flags |= flagReadSkipped
		}
	}
	if len(b) != size || b[1]&^flags != 0 {
		return tour{}, false
	}
	st.done = b[1]&flagDone != 0
	st.readSkipped = b[1]&flagReadSkipped != 0
	st.step = int(b[2])
	last := st.stepsLen() - 1
	if legacy {
		st.step = min(st.step, last)
		if mode == tryMode && st.done {
			st.step = last
		}
	} else if st.step > last || (mode == tryMode && st.done && st.step != last) {
		return tour{}, false
	}
	if mode == readMode {
		return st, true
	}
	for i := range practice {
		past := i < st.step || st.done
		if legacy {
			if past {
				st.states[i] = stepUnknown
			}
			continue
		}
		s := stepState(b[4+i])
		if (s != stepPending) != past || s > stepUnknown || (b[0] == 2 && s == stepReported && i == 3) {
			return tour{}, false
		}
		// Old press and blur receipts were not user reports.
		if b[0] == 2 && s == stepReported {
			s = stepUnknown
		}
		st.states[i] = s
		switch s {
		case stepReported:
			st.tried++
		case stepSkipped:
			st.skipped++
		}
	}
	return st, true
}
