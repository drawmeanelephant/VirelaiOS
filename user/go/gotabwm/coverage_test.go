package main

// coverage_test.go — M245e (#4278): host tests for seat lifecycle helpers and
// overlay adapters that had no direct coverage. Each test asserts observable
// state, markers or the staged outline.

import (
	"testing"

	"virelai/theme"
	"virelai/vi"
)

func covScan() []byte {
	return make([]byte, vi.ScanoutWidth*vi.ScanoutHeight*4)
}

func TestOverlayAdaptersPointersKeysAndPaint(t *testing.T) {
	resetSeatForTest(t)
	defer saveSeatState()()
	stubOverlaySinks(t)
	theme.Current = theme.Dark
	tabs.OpenTab(4, "Edit")

	seatTick, lastInputTick = 100, 0
	if !handleLockOverlayPointer(ptrSample{down: true, px: 10, py: 10}) {
		t.Fatal("lock pointer must swallow")
	}
	if lastInputTick != 100 {
		t.Fatalf("lock pointer lastInputTick = %d, want 100", lastInputTick)
	}
	lastInputTick = 0
	if !handleLockOverlayKey(vi.Event{Kind: vi.EvWmKey, Arg0: 0x29}) {
		t.Fatal("lock key must swallow")
	}
	if lastInputTick != 100 {
		t.Fatalf("lock key lastInputTick = %d, want 100", lastInputTick)
	}

	// Idle adapters wake on the first input and pass the wake through.
	idleState = idleCurtain
	idleWakePending = false
	seatTick = 101
	if !handleIdleOverlayPointer(ptrSample{down: true}) {
		t.Fatal("idle pointer on curtain must be consumed as wake")
	}
	if idleState != idleActive || !idleWakePending {
		t.Fatalf("idle after pointer: state=%v pending=%v", idleState, idleWakePending)
	}
	seatTick = 102
	idleState = idleCurtain
	idleWakePending = false
	if !handleIdleOverlayKey(vi.Event{Kind: vi.EvWmKey, Arg0: 0x29}) {
		t.Fatal("idle key on curtain must be consumed as wake")
	}
	// The wake frame is consumed once; after that the state is plain active.
	idleWakePending = false
	if handleIdleOverlayPointer(ptrSample{down: true}) {
		t.Fatal("active idle pointer must not swallow")
	}
	if handleIdleOverlayKey(vi.Event{Kind: vi.EvWmKey, Arg0: 0x29}) {
		t.Fatal("active idle key must not swallow")
	}

	scan := covScan()
	lockActive = true
	if paintIdleOverlay(scan, vi.ScanoutWidth, vi.ScanoutHeight) != 0 {
		t.Fatal("lock must suppress the idle overlay")
	}
	lockActive = false
	idleState = idleActive
	if paintIdleOverlay(scan, vi.ScanoutWidth, vi.ScanoutHeight) != 0 {
		t.Fatal("active idle paints nothing")
	}
	idleState = idleDim
	if paintIdleOverlay(scan, vi.ScanoutWidth, vi.ScanoutHeight) == 0 {
		t.Fatal("dim idle overlay painted nothing")
	}
	idleState = idleCurtain
	if paintIdleOverlay(scan, vi.ScanoutWidth, vi.ScanoutHeight) == 0 {
		t.Fatal("curtain idle overlay painted nothing")
	}
	idleState = idleActive

	// Drag ghost: secret-ask suppresses it; armed drag paints all three
	// hover colours and clamps at the right/bottom edges.
	secretAskModal = secretAsk{open: true}
	drag = dragSession{armed: true, mime: "text/plain", x: 1279, y: 719, hover: 1, accept: true}
	if paintDragGhostOverlay(scan, vi.ScanoutWidth, vi.ScanoutHeight) != 0 {
		t.Fatal("secret-ask must suppress the drag ghost")
	}
	secretAskModal = secretAsk{}
	if paintDragGhostOverlay(scan, vi.ScanoutWidth, vi.ScanoutHeight) == 0 {
		t.Fatal("armed drag ghost painted nothing")
	}
	drag.hover, drag.accept = 7, false
	if paintDragGhostOverlay(scan, vi.ScanoutWidth, vi.ScanoutHeight) == 0 {
		t.Fatal("refused drag ghost painted nothing")
	}
	drag.x, drag.y, drag.hover = 0, 0, 0
	if paintDragGhostOverlay(scan, vi.ScanoutWidth, vi.ScanoutHeight) == 0 {
		t.Fatal("drag ghost at the origin painted nothing")
	}
	drag = dragSession{}

	// Drag pointer adapter clears the pointer state on release.
	contentDown, railDragFrom, sashDragging = true, 2, true
	if !handleDragOverlayPointer(ptrSample{up: true, px: 20, py: 20}) {
		t.Fatal("drag pointer must swallow")
	}
	if contentDown || railDragFrom != -1 || sashDragging {
		t.Fatalf("drag release left state: down=%v from=%d sash=%v", contentDown, railDragFrom, sashDragging)
	}
	if !handleDragOverlayPointer(ptrSample{px: 20, py: 20}) {
		t.Fatal("drag move pointer must swallow")
	}
}

func TestLockCurtainPaintAndEditing(t *testing.T) {
	resetSeatForTest(t)
	lockReset(t)
	theme.Current = theme.Dark
	lockPass = []byte("ab")
	lockMascotShown = false
	scan := covScan()
	if n := paintLockCurtain(scan, vi.ScanoutWidth, vi.ScanoutHeight); n == 0 {
		t.Fatal("lock curtain painted nothing")
	}
	// A second paint is still drawn, with or without the optional mascot.
	if n := paintLockCurtain(scan, vi.ScanoutWidth, vi.ScanoutHeight); n == 0 {
		t.Fatal("second curtain paint painted nothing")
	}
	if paintLockCurtain(scan, 0, 10) != 0 || paintLockCurtain([]byte{1, 2}, 10, 10) != 0 {
		t.Fatal("degenerate curtain inputs must return zero")
	}
	// Narrow/short scanout clamps the plate size.
	small := make([]byte, 40*40*4)
	_ = paintLockCurtain(small, 40, 40)

	// Editing: printable append, backspace, escape clear, and the 64-byte cap.
	lockPass = lockPass[:0]
	for i := 0; i < lockPassMax+5; i++ {
		lockKeyDown(vi.Event{Kind: vi.EvKeyDown, Arg1: uint32('a')})
	}
	if len(lockPass) != lockPassMax {
		t.Fatalf("lock pass length = %d, want cap %d", len(lockPass), lockPassMax)
	}
	lockKeyDown(vi.Event{Kind: vi.EvKeyDown, Arg0: 0x2A})
	if len(lockPass) != lockPassMax-1 {
		t.Fatalf("backspace left %d bytes", len(lockPass))
	}
	lockKeyDown(vi.Event{Kind: vi.EvKeyDown, Arg0: 0x29})
	if len(lockPass) != 0 {
		t.Fatalf("escape left %d bytes", len(lockPass))
	}
	// Backspace and Enter on an empty field are no-ops.
	lockKeyDown(vi.Event{Kind: vi.EvKeyDown, Arg0: 0x2A})
	lockKeyDown(vi.Event{Kind: vi.EvKeyDown, Arg0: 0x28})
	lockKeyDown(vi.Event{Kind: vi.EvKeyDown, Arg0: 0x20, Arg1: 0x10}) // below printable
	if len(lockPass) != 0 {
		t.Fatalf("non-attempt keys left %d bytes", len(lockPass))
	}
}

func TestPersistNotifyDNDDirectSeam(t *testing.T) {
	resetSeatForTest(t)
	// Off the guest the settings file seams degrade to ENOSYS: persist must
	// report failure honestly for both values, without panicking.
	if persistNotifyDND(true) {
		t.Fatal("persistNotifyDND(true) claimed success with no share")
	}
	if persistNotifyDND(false) {
		t.Fatal("persistNotifyDND(false) claimed success with no share")
	}
}

func TestPinHelpersAndPostureAppliers(t *testing.T) {
	resetSeatForTest(t)
	defer saveSeatState()()
	tabs = TabStrip{}

	// applySwapUnpinned requires exactly two tabs and swaps 0→1.
	if applySwapUnpinned() {
		t.Fatal("swap on an empty strip must refuse")
	}
	tabs.OpenTab(4, "Edit")
	tabs.OpenTab(5, "Calc")
	if !applySwapUnpinned() {
		t.Fatal("applySwapUnpinned refused two tabs")
	}
	if tabs.At(0).ID != 5 || tabs.At(1).ID != 4 {
		t.Fatalf("order after swap = %d,%d want 5,4", tabs.At(0).ID, tabs.At(1).ID)
	}

	// applyPinStay pins Calc; the host taskbar seam is ENOSYS, so it stops
	// after the pin with the strip state already honest.
	if applyPinStay() {
		t.Fatal("applyPinStay claimed success without taskbar focus")
	}
	if !tabs.At(0).Pinned || tabs.At(0).Title != "Calc" {
		t.Fatalf("applyPinStay did not pin Calc left: %+v", tabs.At(0))
	}

	// closePinnedFirst focuses and closes the pinned tab.
	closed := uint32(0)
	oldClose := closeWin
	closeWin = func(id uint32) int64 { closed = id; return 0 }
	t.Cleanup(func() { closeWin = oldClose })
	_ = closePinnedFirst()
	if closed != 5 {
		t.Fatalf("closePinnedFirst closed %d, want pinned 5", closed)
	}
	tabs = TabStrip{}
	tabs.OpenTab(4, "Edit")
	closed = 0
	_ = closePinnedFirst()
	if closed != 4 {
		t.Fatalf("closePinnedFirst with no pin closed %d, want focused 4", closed)
	}

	// Posture appliers over the kernel rect/visibility seams.
	tabs = TabStrip{}
	openNTabs(&tabs, 3)
	if !tabs.SplitPane(SplitVert, scanoutW, scanoutH) {
		t.Fatal("split")
	}
	if !tabs.FocusTab(4) {
		t.Fatal("focus 4")
	}
	oldRect, oldVis := wmctlSetRect, wmctlSetVisible
	rects := map[uint32]int{}
	var visible []string
	wmctlSetRect = func(id, x, y, w, h uint32) int64 { rects[id]++; return 0 }
	wmctlSetVisible = func(id uint32, v bool) int64 {
		if v {
			visible = append(visible, "on")
		} else {
			visible = append(visible, "off")
		}
		return 0
	}
	t.Cleanup(func() { wmctlSetRect, wmctlSetVisible = oldRect, oldVis })

	if !applyPaneZoom() {
		t.Fatal("applyPaneZoom refused a two-pane tree")
	}
	if tabs.zoomTab != 4 {
		t.Fatalf("zoomTab = %d, want 4", tabs.zoomTab)
	}
	if len(visible) != 1 || visible[0] != "off" {
		t.Fatalf("zoom visibility calls = %v, want one off", visible)
	}
	if applyPaneZoom() {
		t.Fatal("double zoom must refuse")
	}
	if !applyPaneUnzoom() {
		t.Fatal("applyPaneUnzoom did not restore")
	}
	if tabs.zoomTab != 0 || len(visible) != 2 || visible[1] != "on" {
		t.Fatalf("unzoom: zoomTab=%d visible=%v", tabs.zoomTab, visible)
	}
	if applyPaneUnzoom() {
		t.Fatal("unzoom with no zoom must refuse")
	}

	// Drop: unplaced tab 6 takes tab 5's leaf and the displaced host gets a
	// real full-viewport rect; same-leaf and bad indexes refuse.
	tabs = TabStrip{}
	openNTabs(&tabs, 3)
	if !tabs.SplitPane(SplitVert, scanoutW, scanoutH) {
		t.Fatal("split")
	}
	li := tabs.leafOf(5)
	if li < 0 {
		t.Fatal("tab 5 has no leaf")
	}
	if applyPaneDrop(4, -1) || applyPaneDrop(4, li+100) || applyPaneDrop(4, tabs.leafOf(4)) {
		t.Fatal("invalid drop must refuse")
	}
	if !applyPaneDrop(6, li) {
		t.Fatal("drop of unplaced tab 6 refused")
	}
	if got := tabs.tree[li].tab; got != 6 {
		t.Fatalf("leaf %d tab = %d, want 6", li, got)
	}
	if rects[5] == 0 {
		t.Fatal("displaced tab 5 got no full-viewport rect")
	}
	if applyPaneDrop(6, tabs.leafOf(6)) {
		t.Fatal("same-leaf drop must refuse")
	}

	// nodeRect walks the tree from the root; root is the full content rect.
	if got := tabs.nodeRect(0, scanoutW, scanoutH); got != ContentRect(scanoutW, scanoutH) {
		t.Fatalf("nodeRect(root) = %+v, want %+v", got, ContentRect(scanoutW, scanoutH))
	}
	if got := tabs.nodeRect(tabs.leafOf(6), scanoutW, scanoutH); got.W <= 0 || got.H <= 0 {
		t.Fatalf("leaf nodeRect = %+v", got)
	}
}

func TestA11yUnpublishAndChordPrologue(t *testing.T) {
	resetSeatForTest(t)
	deleted := ""
	oldDel, oldWrite := seatA11yDelete, seatA11yWrite
	seatA11yDelete = func(path string) int64 { deleted = path; return 0 }
	seatA11yWrite = func(string, []byte) int64 { return 0 }
	t.Cleanup(func() { seatA11yDelete, seatA11yWrite = oldDel, oldWrite })
	seatA11yLast = "stale"
	seatA11yUnpublish()
	if deleted == "" || seatA11yLast != "" {
		t.Fatalf("unpublish: deleted=%q last=%q", deleted, seatA11yLast)
	}

	// Prologue without the fixture trigger prints the summary only.
	oldOpen := openFile
	openFile = func(string, uint32) (int64, int64) { return -1, -int64(vi.ErrENOENT) }
	t.Cleanup(func() { openFile = oldOpen })
	chordRegistryPrologue()

	// Prologue with the fixture trigger names the conflict and dumps the table.
	openFile = func(string, uint32) (int64, int64) { return 7, 0 }
	chordRegistryPrologue()
}

func TestSnapshotAskDeferral(t *testing.T) {
	resetSeatForTest(t)
	oldCPU := focusedCpuTicks
	t.Cleanup(func() { focusedCpuTicks = oldCPU })
	tabs = TabStrip{}
	tabs.OpenTab(4, "Edit")

	// No pending ask is a no-op.
	snapPending = false
	releaseSnapshotAsk(50)

	// First arm parks; a second arm is idempotent.
	if !armSnapshotAsk() || !snapPending {
		t.Fatal("armSnapshotAsk did not park")
	}
	if !armSnapshotAsk() {
		t.Fatal("second armSnapshotAsk refused")
	}

	// A flat CPU probe releases after the quiet window.
	focusedCpuTicks = func(uint32) (uint64, bool) { return 10, true }
	seatTick, lastInputTick = 50, 0
	snapPending, snapParkedTick = true, 50
	for ticks := uint64(50); ticks <= 54 && snapPending; ticks++ {
		releaseSnapshotAsk(ticks)
	}
	if snapPending {
		t.Fatal("ask did not release on input+app quiet")
	}

	// A busy app resets the quiet counter and is released by the bound.
	focusedCpuTicks = func(id uint32) (uint64, bool) { return uint64(seatTick) * 100, true }
	seatTick = 100
	snapPending, snapParkedTick, snapCpuInit, snapCpuQuiet = true, 100, false, 0
	lastInputTick = 1000    // input never quiet
	releaseSnapshotAsk(100) // seeds cpu
	for i := 1; i < focusCycleHoldMax-1; i++ {
		releaseSnapshotAsk(100 + uint64(i))
	}
	if !snapPending {
		t.Fatal("ask released before the hold bound")
	}
	releaseSnapshotAsk(100 + focusCycleHoldMax)
	if snapPending {
		t.Fatal("ask did not release at the hold bound")
	}

	// A demo strip chain re-arms the activity budget while it runs.
	demoMode, stripSawTwo, stripDone = true, true, false
	lastActivityTick = 0
	releaseSnapshotAsk(77)
	if lastActivityTick != 77 {
		t.Fatalf("demo chain did not re-arm activity: %d", lastActivityTick)
	}
	demoMode = false
}

func TestClipMenuPointerRowsAndWatchdogPointer(t *testing.T) {
	resetSeatForTest(t)
	defer saveSeatState()()
	clipMenuSave(t)
	stubMenuWindows(t)
	stubOverlaySinks(t)
	clipHistReset(t)
	var buf []byte
	stubClipGet(t, &buf)
	buf = []byte("alpha")
	cliphistPoll()
	applyClipMenu()
	if !clipMenuOpen {
		t.Fatal("menu did not open")
	}
	x, y, w, h := clipMenuRect(vi.ScanoutWidth, vi.ScanoutHeight)
	if x < 0 || w == 0 || h == 0 {
		t.Fatalf("clipMenuRect = %d,%d,%d,%d", x, y, w, h)
	}
	if got := clipMenuRowAt(uint32(x+w+1), uint32(y), vi.ScanoutWidth, vi.ScanoutHeight); got != -1 {
		t.Fatalf("row beyond menu = %d, want -1", got)
	}
	if got := clipMenuRowAt(uint32(x), uint32(y-1), vi.ScanoutWidth, vi.ScanoutHeight); got != -1 {
		t.Fatalf("row above menu = %d, want -1", got)
	}
	if got := clipMenuRowAt(uint32(x+1), uint32(y+clipMenuPad-1), vi.ScanoutWidth, vi.ScanoutHeight); got != -1 {
		t.Fatalf("row in padding = %d, want -1", got)
	}
	if got := clipMenuRowAt(uint32(x+1), uint32(y+clipMenuPad+1), vi.ScanoutWidth, vi.ScanoutHeight); got != 0 {
		t.Fatalf("row 0 = %d, want 0", got)
	}
	if got := clipMenuRowAt(uint32(x+1), uint32(y+clipMenuPad+clipMenuRowH*clipMenuRows+1), vi.ScanoutWidth, vi.ScanoutHeight); got != -1 {
		t.Fatalf("row past end = %d, want -1", got)
	}
	// Pointer on row 0 picks it through the overlay adapter.
	oldFwd := forwardContentKey
	forwardContentKey = func(uint8, uint16) int64 { return 0 }
	t.Cleanup(func() { forwardContentKey = oldFwd })
	if !handleClipMenuOverlayPointer(ptrSample{down: true, px: uint32(x + 1), py: uint32(y + clipMenuPad + 1)}) {
		t.Fatal("clip menu pointer must swallow")
	}
	if clipMenuOpen {
		t.Fatal("pick did not close the menu")
	}
	// Clicking outside a reopened menu dismisses it.
	buf = []byte("bravo")
	cliphistPoll()
	applyClipMenu()
	if !handleClipMenuOverlayPointer(ptrSample{down: true, px: 0, py: 0}) {
		t.Fatal("clip menu outside pointer must swallow")
	}
	if clipMenuOpen {
		t.Fatal("outside click did not dismiss")
	}
	// A non-down pointer is swallowed without action.
	clipMenuOpen = true
	if !handleClipMenuOverlayPointer(ptrSample{up: true, px: uint32(x + 1), py: uint32(y + clipMenuPad + 1)}) {
		t.Fatal("clip menu up pointer must swallow")
	}
	dismissClipMenu()

	// Watchdog pointer: Wait clears the banner; strip body is a no-op;
	// non-down and empty-strip pointers fall through.
	tabs = TabStrip{}
	tabs.OpenTab(4, "Edit")
	wdWedged[4] = true
	rpcBindings[4] = rpcBinding{pid: 5, token: 1}
	strip, wait, _, _ := watchdogLayout(4, vi.ScanoutWidth, vi.ScanoutHeight)
	if strip.W <= 0 || wait.W <= 0 {
		t.Fatalf("watchdog layout = %+v wait %+v", strip, wait)
	}
	if handleWatchdogOverlayPointer(ptrSample{up: true, px: uint32(wait.X + 1), py: uint32(wait.Y + 1)}) {
		t.Fatal("non-down pointer must fall through")
	}
	if !handleWatchdogOverlayPointer(ptrSample{down: true, px: uint32(wait.X + wait.W/2), py: uint32(wait.Y + wait.H/2)}) {
		t.Fatal("wait click not swallowed")
	}
	if wdWedged[4] {
		t.Fatal("Wait click did not clear the banner")
	}
	wdWedged[4] = true
	if !handleWatchdogOverlayPointer(ptrSample{down: true, px: uint32(strip.X + 1), py: uint32(strip.Y + strip.H/2)}) {
		t.Fatal("strip body click not swallowed")
	}
	if !wdWedged[4] {
		t.Fatal("strip body click must not change the banner")
	}
	if handleWatchdogOverlayPointer(ptrSample{down: true, px: 0, py: 0}) {
		t.Fatal("outside click must fall through")
	}
	wdWedged[4] = false
	if handleWatchdogOverlayPointer(ptrSample{down: true, px: uint32(wait.X + 1), py: uint32(wait.Y + 1)}) {
		t.Fatal("click with no banner must fall through")
	}
}
