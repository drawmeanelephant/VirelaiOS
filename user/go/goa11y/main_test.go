package main

import (
	"errors"
	"testing"

	"virelai/appkit"
	"virelai/tabapp"
	"virelai/vi"
)

// stub seams — the guest syscalls are replaced wholesale, the same way
// wmquery's own host tests drive the mailbox.
type stubs struct {
	rows    []vi.WmWindowRow
	err     error
	files   map[string][]byte
	console []string
	says    []string
	sayErr  string
}

func (s *stubs) install(t *testing.T) {
	t.Helper()
	savedW, savedR, savedC, savedSay := wmWindows, readFile, console, sayStage
	wmWindows = func(uint32, string) ([]vi.WmWindowRow, error) {
		return s.rows, s.err
	}
	readFile = func(path string, _ int) ([]byte, int64) {
		if b, ok := s.files[path]; ok {
			return b, int64(len(b))
		}
		return nil, -vi.ErrENOENT
	}
	console = func(line string) { s.console = append(s.console, line) }
	sayStage = func(text string) string {
		s.says = append(s.says, text)
		return s.sayErr
	}
	t.Cleanup(func() {
		wmWindows, readFile, console, sayStage = savedW, savedR, savedC, savedSay
	})
}

func TestNodeLineGrammar(t *testing.T) {
	line := nodeLine(3, appkit.Node{
		Role:  appkit.RoleMenuItem,
		State: appkit.StateFocused | appkit.StateSelected,
		Name:  "Open…",
	})
	if line != "goa11y: node 3 menuitem fs Open…" {
		t.Fatalf("node line = %q", line)
	}
}

func TestPollStatesAndDedup(t *testing.T) {
	var s stubs
	s.install(t)
	a := &app{self: 9}

	// Query failure is a named state.
	s.err = errors.New("seat silent")
	if !a.poll() || a.state != viewQueryFail {
		t.Fatalf("query-fail poll state=%d", a.state)
	}
	if s.console[len(s.console)-1] != "goa11y: query refused" {
		t.Fatalf("console = %v", s.console)
	}

	// Answered query with no focused row.
	s.err = nil
	s.rows = []vi.WmWindowRow{{ID: 4}, {ID: 5}}
	if !a.poll() || a.state != viewNoFocus {
		t.Fatalf("no-focus poll state=%d", a.state)
	}

	// Focused window, no published outline.
	s.rows[1].Focused = true
	if !a.poll() || a.state != viewNoOutline || a.win != 5 {
		t.Fatalf("no-outline poll state=%d win=%d", a.state, a.win)
	}
	if s.console[len(s.console)-1] != "goa11y: no outline win=5" {
		t.Fatalf("console = %v", s.console)
	}
	// Same state again: the poll must stay silent.
	if a.poll() {
		t.Fatal("identical no-outline reported twice")
	}

	// A malformed file is a named state, not a decode.
	s.files = map[string][]byte{"/host/A11Y.5": []byte("junk\n")}
	if !a.poll() || a.state != viewBadOutline {
		t.Fatalf("bad-outline poll state=%d", a.state)
	}
	if s.console[len(s.console)-1] != "goa11y: bad outline win=5" {
		t.Fatalf("console = %v", s.console)
	}

	// The real outline: markers carry the node set.
	body := appkit.EncodeOutline([]appkit.Node{
		{Depth: 0, Role: appkit.RoleWindow, Name: "Dialog"},
		{Depth: 1, Role: appkit.RoleTree, Name: "Tree"},
		{Depth: 2, Role: appkit.RoleTreeItem,
			State: appkit.StateFocused | appkit.StateSelected, Name: "kernel"},
	})
	s.files["/host/A11Y.5"] = body
	if !a.poll() || a.state != viewOutline || len(a.nodes) != 3 {
		t.Fatalf("outline poll state=%d nodes=%d", a.state, len(a.nodes))
	}
	want := "goa11y: focus win=5 nodes=3"
	if s.console[len(s.console)-4] != want {
		t.Fatalf("console tail = %v", s.console[len(s.console)-4:])
	}
	if s.console[len(s.console)-1] != "goa11y: node 2 treeitem fs kernel" {
		t.Fatalf("last node line = %q", s.console[len(s.console)-1])
	}
	// Identical body again: silent.
	n := len(s.console)
	if a.poll() || len(s.console) != n {
		t.Fatal("identical outline re-reported")
	}
	// Same window, changed bytes: reported again.
	body2 := appkit.EncodeOutline([]appkit.Node{
		{Depth: 0, Role: appkit.RoleWindow, Name: "Dialog"},
		{Depth: 1, Role: appkit.RoleTable, Name: "Table"},
		{Depth: 2, Role: appkit.RoleRow,
			State: appkit.StateFocused | appkit.StateSelected, Name: "row 3 of 64"},
	})
	s.files["/host/A11Y.5"] = body2
	if !a.poll() || len(s.console) != n+4 {
		t.Fatalf("changed outline re-report failed: %v", s.console[n:])
	}
}

// The -say hook: a changed outline stages one utterance — the focused
// node's name, or the window's name plus count — and a lane refusal is
// a named marker, never silent.
func TestSayHookSpeaksFocusedNode(t *testing.T) {
	var s stubs
	s.install(t)
	a := &app{self: 9, say: true}
	s.rows = []vi.WmWindowRow{{ID: 5, Focused: true}}
	s.files = map[string][]byte{"/host/A11Y.5": appkit.EncodeOutline([]appkit.Node{
		{Depth: 0, Role: appkit.RoleWindow, Name: "Dialog"},
		{Depth: 1, Role: appkit.RoleTreeItem,
			State: appkit.StateFocused, Name: "kernel"},
	})}
	if !a.poll() || a.state != viewOutline {
		t.Fatalf("poll state=%d", a.state)
	}
	if len(s.says) != 1 || s.says[0] != "kernel" {
		t.Fatalf("says = %v", s.says)
	}
	if s.console[len(s.console)-1] != "goa11y: say queued len=6" {
		t.Fatalf("console tail = %v", s.console[len(s.console)-1:])
	}
	// An identical poll stays silent — the dedup rule owns the voice too.
	if a.poll() || len(s.says) != 1 {
		t.Fatal("identical outline re-spoke")
	}
}

func TestSayHookFallbackAndRefusal(t *testing.T) {
	var s stubs
	s.install(t)
	a := &app{self: 9, say: true}
	s.rows = []vi.WmWindowRow{{ID: 5, Focused: true}}
	s.files = map[string][]byte{"/host/A11Y.5": appkit.EncodeOutline([]appkit.Node{
		{Depth: 0, Role: appkit.RoleWindow, Name: "Panel"},
		{Depth: 1, Role: appkit.RoleTree, Name: "Tree"},
	})}
	s.sayErr = "lane_disabled"
	if !a.poll() {
		t.Fatal("outline poll did not report")
	}
	if len(s.says) != 1 || s.says[0] != "Panel, 2 nodes" {
		t.Fatalf("says = %v", s.says)
	}
	if s.console[len(s.console)-1] != "goa11y: say refused reason=lane_disabled" {
		t.Fatalf("console tail = %v", s.console[len(s.console)-1:])
	}
}

// The -announce verb: the utterance lands on the console in text, and
// the (win, utterance) dedup is announce-on-change — a live-region
// rename re-announces while an outline churn that leaves the utterance
// alone stays silent.
func TestAnnounceVerb(t *testing.T) {
	var s stubs
	s.install(t)
	a := &app{self: 9, announce: true}
	s.rows = []vi.WmWindowRow{{ID: 5, Focused: true}}
	s.files = map[string][]byte{"/host/A11Y.5": appkit.EncodeOutline([]appkit.Node{
		{Depth: 0, Role: appkit.RoleWindow, Name: "Dialog"},
		{Depth: 1, Role: appkit.RoleTreeItem,
			State: appkit.StateFocused, Name: "kernel"},
	})}
	if !a.poll() {
		t.Fatal("outline poll did not report")
	}
	if s.console[len(s.console)-1] != "goa11y: announce kernel" {
		t.Fatalf("console tail = %v", s.console[len(s.console)-1:])
	}
	// Identical poll: nothing re-announces.
	n := len(s.console)
	if a.poll() || len(s.console) != n {
		t.Fatal("identical outline re-announced")
	}
	// Outline churn under an unchanged utterance: the node dump still
	// reports, but the narration does not repeat.
	s.files["/host/A11Y.5"] = appkit.EncodeOutline([]appkit.Node{
		{Depth: 0, Role: appkit.RoleWindow, Name: "Dialog"},
		{Depth: 1, Role: appkit.RoleTree, Name: "Tree"},
		{Depth: 2, Role: appkit.RoleTreeItem,
			State: appkit.StateFocused, Name: "kernel"},
	})
	if !a.poll() {
		t.Fatal("churned outline did not report")
	}
	if s.console[len(s.console)-1] == "goa11y: announce kernel" {
		t.Fatal("unchanged utterance re-announced")
	}
	// A live-region rename: the focused row's new name announces.
	s.files["/host/A11Y.5"] = appkit.EncodeOutline([]appkit.Node{
		{Depth: 0, Role: appkit.RoleWindow, Name: "Dialog"},
		{Depth: 1, Role: appkit.RoleTree, Name: "Tree"},
		{Depth: 2, Role: appkit.RoleTreeItem,
			State: appkit.StateFocused, Name: "initrd"},
	})
	if !a.poll() || s.console[len(s.console)-1] != "goa11y: announce initrd" {
		t.Fatalf("renamed row did not announce: %v", s.console[len(s.console)-2:])
	}
}

// Focus-follow is part of the dedup identity: the same utterance on a
// different window is a new context and announces again.
func TestAnnounceFollowsWindowMove(t *testing.T) {
	var s stubs
	s.install(t)
	a := &app{self: 9, announce: true}
	outline := appkit.EncodeOutline([]appkit.Node{
		{Depth: 0, Role: appkit.RoleWindow, Name: "Dialog"},
		{Depth: 1, Role: appkit.RoleButton,
			State: appkit.StateFocused, Name: "OK"},
	})
	s.files = map[string][]byte{"/host/A11Y.5": outline, "/host/A11Y.7": outline}
	s.rows = []vi.WmWindowRow{{ID: 5, Focused: true}, {ID: 7}}
	a.poll()
	s.rows = []vi.WmWindowRow{{ID: 5}, {ID: 7, Focused: true}}
	if !a.poll() || s.console[len(s.console)-1] != "goa11y: announce OK" {
		t.Fatalf("focus move did not re-announce: %v", s.console[len(s.console)-3:])
	}
	// Leaving the outlined windows ends the narration context: coming
	// back to win 5's unchanged outline announces again.
	s.rows = []vi.WmWindowRow{{ID: 5}, {ID: 7}}
	if !a.poll() || a.state != viewNoFocus {
		t.Fatalf("unfocused poll state=%d", a.state)
	}
	s.rows = []vi.WmWindowRow{{ID: 5, Focused: true}, {ID: 7}}
	if !a.poll() || s.console[len(s.console)-1] != "goa11y: announce OK" {
		t.Fatalf("return to win 5 did not re-announce: %v",
			s.console[len(s.console)-3:])
	}
}

// The voice obeys announce-on-change too: an outline churn that leaves
// the utterance alone does not re-stage a SAY marker.
func TestSayDedupOnUtterance(t *testing.T) {
	var s stubs
	s.install(t)
	a := &app{self: 9, say: true}
	s.rows = []vi.WmWindowRow{{ID: 5, Focused: true}}
	s.files = map[string][]byte{"/host/A11Y.5": appkit.EncodeOutline([]appkit.Node{
		{Depth: 0, Role: appkit.RoleWindow, Name: "Dialog"},
		{Depth: 1, Role: appkit.RoleTreeItem,
			State: appkit.StateFocused, Name: "kernel"},
	})}
	a.poll()
	s.files["/host/A11Y.5"] = appkit.EncodeOutline([]appkit.Node{
		{Depth: 0, Role: appkit.RoleWindow, Name: "Dialog"},
		{Depth: 1, Role: appkit.RoleTree, Name: "Tree"},
		{Depth: 2, Role: appkit.RoleTreeItem,
			State: appkit.StateFocused, Name: "kernel"},
	})
	if !a.poll() {
		t.Fatal("churned outline did not report")
	}
	if len(s.says) != 1 {
		t.Fatalf("unchanged utterance re-staged: %v", s.says)
	}
}

func deepOutline(n int) []appkit.Node {
	nodes := make([]appkit.Node, 0, n)
	for i := 0; i < n; i++ {
		role := appkit.RoleTreeItem
		depth := 1 + i%3
		if i == 0 {
			role = appkit.RoleWindow
			depth = 0
		}
		nodes = append(nodes, appkit.Node{
			Depth: depth, Role: role,
			Name: "node " + vi.Itoa64(int64(i)),
		})
	}
	return nodes
}

func TestScrollKeysWheelAndMarkers(t *testing.T) {
	var s stubs
	s.install(t)
	a := &app{ta: &tabapp.TabApp{W: natW, H: natH}, self: 9}
	s.rows = []vi.WmWindowRow{{ID: 5, Focused: true}}
	s.files = map[string][]byte{"/host/A11Y.5": appkit.EncodeOutline(deepOutline(64))}
	if !a.poll() || len(a.nodes) != 64 {
		t.Fatalf("deep outline poll state=%d nodes=%d", a.state, len(a.nodes))
	}
	if got := a.positionLabel(); got != "nodes 1-25/64" {
		t.Fatalf("initial position = %q", got)
	}

	if !a.handle(vi.Event{Kind: vi.EvKeyDown, Arg0: 0x4e}) || a.scroll != 25 {
		t.Fatalf("PageDown scroll=%d", a.scroll)
	}
	if s.console[len(s.console)-1] != "goa11y: scroll top=25 of=64" {
		t.Fatalf("PageDown marker = %q", s.console[len(s.console)-1])
	}
	if a.handle(vi.Event{Kind: vi.EvMouseScroll, Flags: 0, Arg0: 0x8001}) {
		t.Fatal("synthesized PageDown scroll double-scrolled")
	}
	if a.scroll != 25 {
		t.Fatalf("synthesized scroll moved top to %d", a.scroll)
	}
	if !a.handle(vi.Event{Kind: vi.EvKeyDown, Arg0: 0x4b}) || a.scroll != 0 {
		t.Fatalf("PageUp scroll=%d", a.scroll)
	}
	if !a.handle(vi.Event{Kind: vi.EvMouseScroll, Flags: vi.ScrollWheel, Arg0: 0x8003}) || a.scroll != 3 {
		t.Fatalf("wheel down scroll=%d", a.scroll)
	}
	if !a.handle(vi.Event{Kind: vi.EvMouseScroll, Flags: vi.ScrollWheel, Arg0: 0x0002}) || a.scroll != 1 {
		t.Fatalf("wheel up scroll=%d", a.scroll)
	}
	if a.handle(vi.Event{Kind: vi.EvMouseScroll, Flags: vi.ScrollWheel, Arg0: 0xc002}) || a.scroll != 1 {
		t.Fatalf("horizontal wheel scroll=%d", a.scroll)
	}
	if !a.handle(vi.Event{Kind: vi.EvKeyDown, Arg0: 0x4d}) || a.scroll != 39 {
		t.Fatalf("End scroll=%d", a.scroll)
	}
	if s.console[len(s.console)-1] != "goa11y: scroll top=39 of=64" {
		t.Fatalf("End marker = %q", s.console[len(s.console)-1])
	}
	if got := a.positionLabel(); got != "nodes 40-64/64" {
		t.Fatalf("end position = %q", got)
	}
	if !a.handle(vi.Event{Kind: vi.EvKeyDown, Arg0: 0x4a}) || a.scroll != 0 {
		t.Fatalf("Home scroll=%d", a.scroll)
	}
}

func TestScrollClampOnResizeAndNewOutline(t *testing.T) {
	var s stubs
	s.install(t)
	a := &app{ta: &tabapp.TabApp{W: natW, H: natH}, self: 9}
	s.rows = []vi.WmWindowRow{{ID: 5, Focused: true}}
	s.files = map[string][]byte{"/host/A11Y.5": appkit.EncodeOutline(deepOutline(64))}
	a.poll()
	if !a.handle(vi.Event{Kind: vi.EvKeyDown, Arg0: 0x4d}) || a.scroll != 39 {
		t.Fatalf("End scroll=%d", a.scroll)
	}

	a.ta.H = 700
	a.clampScroll()
	if a.scroll != 16 {
		t.Fatalf("resize-clamped scroll=%d want 16", a.scroll)
	}
	if got := a.positionLabel(); got != "nodes 17-64/64" {
		t.Fatalf("resized position = %q", got)
	}

	a.ta.H = natH
	s.files["/host/A11Y.5"] = appkit.EncodeOutline(deepOutline(30))
	if !a.poll() {
		t.Fatal("smaller outline did not report")
	}
	if a.scroll != 5 {
		t.Fatalf("new-outline clamped scroll=%d want 5", a.scroll)
	}
	if got := a.positionLabel(); got != "nodes 6-30/30" {
		t.Fatalf("smaller-outline position = %q", got)
	}
}

// Without -say the reader never touches the lane.
func TestSayOffStagesNothing(t *testing.T) {
	var s stubs
	s.install(t)
	a := &app{self: 9}
	s.rows = []vi.WmWindowRow{{ID: 5, Focused: true}}
	s.files = map[string][]byte{"/host/A11Y.5": appkit.EncodeOutline([]appkit.Node{
		{Depth: 0, Role: appkit.RoleWindow, Name: "Dialog"},
	})}
	a.poll()
	if len(s.says) != 0 {
		t.Fatalf("say-off poll staged %v", s.says)
	}
}

func TestFocusedWin(t *testing.T) {
	var s stubs
	s.install(t)
	s.err = errors.New("silent")
	if _, st, ok := focusedWin(1, appName); ok || st != viewQueryFail {
		t.Fatalf("silent query = %v %v", st, ok)
	}
	s.err = nil
	s.rows = []vi.WmWindowRow{{ID: 2}, {ID: 7, Focused: true}}
	if win, _, ok := focusedWin(1, appName); !ok || win != 7 {
		t.Fatalf("focused row = %d %v", win, ok)
	}
}
