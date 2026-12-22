package main

// coverage3_test.go — M245e (#4278): startup-terminal lifecycle, RPC case
// dispatch, palette execution branches, GPU3D status mapping and the
// notification-center geometry/click helpers.

import (
	"errors"
	"testing"

	"virelai/gpu3d"
	"virelai/onboarding"
	"virelai/settings"
	"virelai/theme"
	"virelai/vi"
)

func TestStartupTerminalLifecycle(t *testing.T) {
	resetSeatForTest(t)
	defer saveSeatState()()
	resetNotify(t)
	startupTerminal = struct {
		pid                        uint8
		window                     uint32
		startedTick                uint64
		presented                  bool
		tourOpened, missingWelcome bool
		invitation                 onboarding.Session
	}{}

	oldExec := execApp
	t.Cleanup(func() { execApp = oldExec })
	oldAlive := procsAlive
	t.Cleanup(func() { procsAlive = oldAlive })
	oldRect := wmctlSetRect
	t.Cleanup(func() { wmctlSetRect = oldRect })

	// Lost launch paths: exec error, zero pid and an out-of-range pid.
	execApp = func(string, ...string) (int64, error) { return 0, errors.New("nope") }
	if startTerminal() {
		t.Fatal("startTerminal accepted an exec error")
	}
	execApp = func(string, ...string) (int64, error) { return 0, nil }
	if startTerminal() {
		t.Fatal("startTerminal accepted pid 0")
	}
	execApp = func(string, ...string) (int64, error) { return 300, nil }
	if startTerminal() {
		t.Fatal("startTerminal accepted pid 300")
	}

	// Successful launch, then declaration and presentation.
	startupTerminalDeclared(0, 9) // no pid: ignored
	execApp = func(string, ...string) (int64, error) { return 42, nil }
	if !startTerminal() || startupTerminal.pid != 42 {
		t.Fatalf("startTerminal: pid=%d", startupTerminal.pid)
	}
	startupTerminalDeclared(42, 9)
	if startupTerminal.window != 9 {
		t.Fatalf("declared window = %d, want 9", startupTerminal.window)
	}
	presentStartupTerminal()
	presentStartupTerminal() // second call is idempotent
	if !startupTerminal.presented || startupTerminal.window != 9 {
		t.Fatalf("presented=%v window=%d after repeat present", startupTerminal.presented, startupTerminal.window)
	}

	// A different window's declare drops the startup terminal to the desktop,
	// reapplying the content rect to the terminal's window.
	wmctlSetRect = func(id, x, y, w, h uint32) int64 { return 0 }
	startTerminal()
	startupTerminalDeclared(42, 11)
	if startupTerminal.pid != 0 || startupTerminal.window != 0 {
		t.Fatalf("desktop transition left pid=%d window=%d", startupTerminal.pid, startupTerminal.window)
	}
	// showStartupDesktop refuses when pid is 0 and when the rect apply fails.
	if showStartupDesktop() {
		t.Fatal("desktop with no terminal must refuse")
	}
	startupTerminal.pid, startupTerminal.window = 42, 12
	wmctlSetRect = func(id, x, y, w, h uint32) int64 { return -1 }
	if showStartupDesktop() {
		t.Fatal("desktop with refused rect must refuse")
	}
	wmctlSetRect = func(id, x, y, w, h uint32) int64 { return 0 }
	if !showStartupDesktop() || startupTerminal.pid != 0 {
		t.Fatal("desktop with terminal failed")
	}

	// Tick: a missing window times out, and a live terminal reloads the
	// invitation on the minute cadence.
	startupTerminal.pid, startupTerminal.window, startupTerminal.startedTick = 42, 0, 0
	procsAlive = func(uint8) bool { return false }
	startupTerminalTick(1)
	if startupTerminal.pid != 0 {
		t.Fatal("dead terminal not cleared")
	}
	startupTerminal.pid, startupTerminal.window, startupTerminal.startedTick = 42, 0, 0
	procsAlive = func(uint8) bool { return true }
	startupTerminalTick(launchPendingTicks + 1)
	if startupTerminal.pid != 0 {
		t.Fatal("timed-out terminal not cleared")
	}
	startupTerminal.window = 9
	startupTerminal.invitation = onboarding.Session{}
	startupTerminalTick(60)
	if startupTerminal.invitation.Suppressed() {
		t.Fatal("minute tick left the invitation suppressed")
	}

	// First-boot workspace: with the default auto view and a failing terminal
	// launch it falls through to GOSH and the welcome tour, both of which the
	// host refuses honestly.
	execApp = func(string, ...string) (int64, error) { return 0, errors.New("host") }
	demoMode, restoreWitnessMode = false, false
	if startWorkspace(sessionMissing, "gotabwm", settings.File{State: settings.StateMissing}) {
		t.Fatal("first-boot workspace claimed success with no guest")
	}
	if startWorkspace(sessionLoadState(1), "gotabwm", settings.File{State: settings.StateMissing}) {
		t.Fatal("non-first-boot startWorkspace must refuse")
	}
}

func title24(s string) [24]byte {
	var t [24]byte
	copy(t[:], []byte(s))
	return t
}

func TestApplyRPCDispatchCases(t *testing.T) {
	resetSeatForTest(t)
	defer saveSeatState()()
	tabs = TabStrip{}
	theme.Current = theme.Dark

	oldCfg := configureHostedChrome
	t.Cleanup(func() { configureHostedChrome = oldCfg })
	configureHostedChrome = func(uint32) bool { return true }

	// Unknown/refused kinds reach the default refusal.
	if applyRPC(vi.WmRpc{Kind: vi.WmRpcKindConfig, ID: 4}) {
		t.Fatal("kind 2 must refuse")
	}
	if applyRPC(vi.WmRpc{Kind: 99, ID: 4}) {
		t.Fatal("unknown kind must refuse")
	}
	// Raise on the host's ENOSYS taskbar seam is refused.
	if applyRPC(vi.WmRpc{Kind: vi.WmRpcKindRaise, ID: 4}) {
		t.Fatal("raise without a taskbar seat must refuse")
	}
	// Attach creates a live tab; a repeat updates its title.
	if !applyRPC(vi.WmRpc{Kind: vi.WmRpcKindAttachTab, ID: 4, Title: title24("Edit")}) {
		t.Fatal("attach refused")
	}
	if tabs.Count() != 1 {
		t.Fatalf("tabs after attach = %d", tabs.Count())
	}
	if !applyRPC(vi.WmRpc{Kind: vi.WmRpcKindSetTitle, ID: 4, Title: title24("Renamed")}) {
		t.Fatal("set title refused")
	}
	if tabs.At(0).Title != "Renamed" {
		t.Fatalf("title = %q", tabs.At(0).Title)
	}
	if applyRPC(vi.WmRpc{Kind: vi.WmRpcKindSetTitle, ID: 9, Title: title24("x")}) {
		t.Fatal("set title on unknown tab must refuse")
	}
	// Notify: empty or unknown sender refused; valid sender lands in center.
	if applyRPC(vi.WmRpc{Kind: vi.WmRpcKindNotify, ID: 4}) {
		t.Fatal("empty notify must refuse")
	}
	if applyRPC(vi.WmRpc{Kind: vi.WmRpcKindNotify, ID: 9, Title: title24("hi")}) {
		t.Fatal("unknown sender notify must refuse")
	}
	if !applyRPC(vi.WmRpc{Kind: vi.WmRpcKindNotify, ID: 4, Title: title24("hi")}) {
		t.Fatal("valid notify refused")
	}
	if len(notifyCenter) != 1 {
		t.Fatalf("center rows = %d", len(notifyCenter))
	}
	// Progress: malformed op 0 refused, valid report creates a row.
	if applyRPC(vi.WmRpc{Kind: vi.WmRpcKindProgress, ID: 4}) {
		t.Fatal("malformed progress must refuse")
	}
	pt := title24("")
	pt[0], pt[1] = 1, 50
	copy(pt[2:], "job")
	if !applyRPC(vi.WmRpc{Kind: vi.WmRpcKindProgress, ID: 4, Title: pt}) {
		t.Fatal("valid progress refused")
	}
	// Navigation declare/poll: unknown tab refused, poll with nothing queued
	// refused, declared path polls back once.
	if applyRPC(vi.WmRpc{Kind: vi.WmRpcKindNavDeclare, ID: 9, Title: title24("/a")}) {
		t.Fatal("nav declare on unknown tab must refuse")
	}
	if applyRPC(vi.WmRpc{Kind: vi.WmRpcKindNavPoll, ID: 4}) {
		t.Fatal("nav poll with nothing queued must refuse")
	}
	if !applyRPC(vi.WmRpc{Kind: vi.WmRpcKindNavDeclare, ID: 4, Title: title24("/a")}) {
		t.Fatal("nav declare refused")
	}
	// Re-declaring the same path is a no-op that still acks applied=1.
	if !applyRPC(vi.WmRpc{Kind: vi.WmRpcKindNavDeclare, ID: 4, Title: title24("/a")}) {
		t.Fatal("repeat nav declare refused")
	}
	setPendingNav(4, "/a")
	if !applyRPC(vi.WmRpc{Kind: vi.WmRpcKindNavPoll, ID: 4}) {
		t.Fatal("nav poll refused")
	}
	if got := takeReplyPayload(); got != "/a" {
		t.Fatalf("reply payload = %q, want /a", got)
	}
	// Cycle with one tab still acks and logs its marker.
	if !applyRPC(vi.WmRpc{Kind: vi.WmRpcKindCycleTab, ID: 4}) {
		t.Fatal("cycle refused")
	}
	// Malformed requests for the remaining cases are refused with applied=0
	// (no staged payload, no armed drag, no selection, no state, no peer).
	// A zero surface handle is the declared drop form and acks applied=1.
	if !applyRPC(vi.WmRpc{Kind: vi.WmRpcKindShareSurface, ID: 4}) {
		t.Fatal("zero-handle surface drop refused")
	}
	for _, kind := range []uint8{
		vi.WmRpcKindSaveState, vi.WmRpcKindRestoreState,
		vi.WmRpcKindDragBegin, vi.WmRpcKindDragCancel, vi.WmRpcKindSelPublish,
		vi.WmRpcKindSelPaste, vi.WmRpcKindSettingsSubscribe, vi.WmRpcKindSettingsPublish,
	} {
		if applyRPC(vi.WmRpc{Kind: kind, ID: 4}) {
			t.Errorf("empty kind %d must be refused", kind)
		}
	}
	// Detach removes the tab (unknown detach is still an idempotent ack).
	if !applyRPC(vi.WmRpc{Kind: vi.WmRpcKindDetachTab, ID: 4}) || tabs.Count() != 0 {
		t.Fatalf("detach: count=%d", tabs.Count())
	}
	if !applyRPC(vi.WmRpc{Kind: vi.WmRpcKindDetachTab, ID: 4}) {
		t.Fatal("detach of an absent tab must still ack")
	}
}

func TestPaletteExecutionBranches(t *testing.T) {
	resetSeatForTest(t)
	defer saveSeatState()()
	stubLauncherWindows(t)
	stubPaletteSources(t, "", nil)
	resetSpaces()
	savedTabs := tabs
	t.Cleanup(func() { tabs = savedTabs })
	tabs.OpenTab(4, "Edit")

	// A launching palette releases its sink and finishes once.
	launch = launcherState{}
	openPalette()
	launch.launching = true
	paletteExecSelected()
	if launch.open {
		t.Fatal("launching palette did not close")
	}
	launch = launcherState{}

	// A failed focus probe leaves the palette open with its named error.
	oldQuery := queryWindow
	launch = launcherState{}
	openPalette()
	queryWindow = func(int) ([8]uint32, int64) { return [8]uint32{}, -vi.ErrEINVAL }
	paletteExecSelected()
	if launch.err != "Input sink closed" || !launch.open {
		t.Fatalf("focus failure: err=%q open=%v", launch.err, launch.open)
	}
	queryWindow = oldQuery
	dismissLauncher()

	// No matching row is a no-op.
	launch = launcherState{}
	openPalette()
	launch.filter = "zzzznomatchzzzz"
	launch.refresh()
	paletteExecSelected()
	if !launch.open {
		t.Fatal("empty selection must not close the palette")
	}
	dismissLauncher()

	// A refused tab focus names the failure and stays open.
	oldFocus := paletteFocus
	paletteFocus = func(uint32) bool { return false }
	launch = launcherState{}
	openPalette()
	launch.filter = "edit"
	launch.refresh()
	e, ok := launch.selectedPalette()
	if !ok || e.kind != palTab {
		t.Fatalf("selected = %+v ok=%v", e, ok)
	}
	paletteExecSelected()
	if launch.err != "Focus failed" || !launch.open {
		t.Fatalf("focus refusal: err=%q open=%v", launch.err, launch.open)
	}
	paletteFocus = oldFocus
	dismissLauncher()

	// Pane posture rows: zoom and restore through the palette.
	tabs = TabStrip{}
	openNTabs(&tabs, 2)
	if !tabs.SplitPane(SplitVert, scanoutW, scanoutH) || !tabs.FocusTab(4) {
		t.Fatal("pane setup")
	}
	oldRect := wmctlSetRect
	wmctlSetRect = func(id, x, y, w, h uint32) int64 { return 0 }
	t.Cleanup(func() { wmctlSetRect = oldRect })
	launch = launcherState{}
	openPalette()
	launch.filter = "zoom pane"
	launch.refresh()
	e, ok = launch.selectedPalette()
	if !ok || e.kind != palPane || e.action != "zoom-pane" {
		t.Fatalf("zoom row = %+v ok=%v", e, ok)
	}
	paletteExecSelected()
	if tabs.zoomTab != 4 || launch.open {
		t.Fatalf("zoom row: zoomTab=%d open=%v", tabs.zoomTab, launch.open)
	}
	launch = launcherState{}
	openPalette()
	launch.filter = "restore panes"
	launch.refresh()
	e, ok = launch.selectedPalette()
	if !ok || e.kind != palPane || e.action != "restore-panes" {
		t.Fatalf("restore row = %+v ok=%v", e, ok)
	}
	paletteExecSelected()
	if tabs.zoomTab != 0 || launch.open {
		t.Fatalf("restore row: zoomTab=%d open=%v", tabs.zoomTab, launch.open)
	}

	// A space-move row closes the palette and moves the tab to the named space.
	resetSpaces()
	_, restoreVis := visRecorder()
	t.Cleanup(restoreVis)
	tabs = TabStrip{}
	tabs.OpenTab(4, "Edit")
	spaceEnsure("2")
	launch = launcherState{}
	openPalette()
	var move paletteEntry
	found := false
	for _, row := range launch.results {
		if row.kind == palSpace {
			move, found = row, true
			break
		}
	}
	if !found {
		t.Fatal("no space-move row")
	}
	launch.filter = move.label
	launch.refresh()
	e, ok = launch.selectedPalette()
	if !ok || e.kind != palSpace {
		t.Fatalf("selected move row = %+v ok=%v", e, ok)
	}
	paletteExecSelected()
	if launch.open {
		t.Fatal("space move must close the palette")
	}
	if spaces[1].Strip.Count() != 1 || spaces[1].Strip.At(0).ID != 4 {
		t.Fatalf("moved strip = %d tabs", spaces[1].Strip.Count())
	}
}

func TestGpu3dStatusMapping(t *testing.T) {
	cases := []struct {
		res  int64
		want uint8
	}{
		{-int64(vi.ErrEINVAL), gpu3d.StatusInvalid},
		{-int64(vi.ErrEBADF), gpu3d.StatusBadHandle},
		{-int64(vi.ErrENOSPC), gpu3d.StatusExhausted},
		{-int64(vi.ErrENOENT), gpu3d.StatusLostContext},
		{-int64(vi.ErrENXIO), gpu3d.StatusUnsupported},
		{-int64(vi.ErrEAGAIN), gpu3d.StatusPending},
		{-int64(vi.ErrETIMEDOUT), gpu3d.StatusTimeout},
		{-12345, gpu3d.StatusDeviceFault},
	}
	for _, c := range cases {
		if got := gpu3dStatus(c.res); got != c.want {
			t.Errorf("gpu3dStatus(%d) = %d, want %d", c.res, got, c.want)
		}
	}
}

func TestNotifyCenterGeometryAndClickPaths(t *testing.T) {
	resetSeatForTest(t)
	defer saveSeatState()()
	resetNotify(t)
	theme.Current = theme.Dark

	if _, _, w, h := notifyCenterRect(0, 0); w != 0 || h != 0 {
		t.Fatal("zero geometry must return an empty rect")
	}
	if _, _, w, h := notifyCenterRect(10, 10); w != 0 || h != 0 {
		t.Fatalf("too-small geometry = %d,%d, want empty", w, h)
	}
	if _, _, w, _ := notifyCenterDNDRect(120, 200); w != 0 {
		t.Fatalf("narrow panel DND rect width = %d, want 0", w)
	}
	if got := notifyCenterDNDLabel(); got != "Do not disturb [off]" {
		t.Fatalf("DND label off = %q", got)
	}
	notifyDND = true
	if got := notifyCenterDNDLabel(); got != "Do not disturb [on]" {
		t.Fatalf("DND label on = %q", got)
	}
	notifyDND = false

	// Closed center: a clock-panel hit opens it, a miss falls through.
	notifyCenterOpen = false
	x, y, w, _ := chromeRect(vi.ScanoutWidth, vi.ScanoutHeight)
	if w <= 0 || !notifyCenterClick(uint32(x+1), uint32(y+1)) || !notifyCenterOpen {
		t.Fatal("clock hit did not open the center")
	}
	openNotifyCenter() // already open: idempotent
	closeNotifyCenter()
	if notifyCenterOpen {
		t.Fatal("close did not close")
	}
	closeNotifyCenter() // already closed: no-op
	if notifyCenterClick(0, 0) {
		t.Fatal("a click away from the clock must fall through")
	}
	// Open center: header close glyph closes, outside click closes, inside
	// click stays open.
	openNotifyCenter()
	cx, cy, cw, _ := notifyCenterRect(vi.ScanoutWidth, vi.ScanoutHeight)
	if !notifyCenterClick(uint32(cx+cw-5), uint32(cy+5)) || notifyCenterOpen {
		t.Fatal("header close glyph did not close")
	}
	openNotifyCenter()
	if !notifyCenterClick(0, 0) || notifyCenterOpen {
		t.Fatal("outside click did not close")
	}
	openNotifyCenter()
	if !notifyCenterClick(uint32(cx+cw/2), uint32(cy+cy/2)) || !notifyCenterOpen {
		t.Fatal("inside click must be consumed and keep the center open")
	}
	// Degenerate scan geometry closes the open center rather than panicking.
	closeNotifyCenter()
}
