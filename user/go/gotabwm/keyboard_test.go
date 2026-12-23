package main

// keyboard_test.go — M245c (#4276): host tests for the bottom-chrome and
// watchdog keyboard paths. Every entry chord comes from the registry,
// dispatches through runSeatAction, and lands in the existing overlay key
// handlers; modal priorities (lock, secret-ask) are checked alongside.

import (
	"testing"

	"virelai/appkit"
	"virelai/chords"
	"virelai/vi"
)

func wmKey(mods uint16, usage uint32) vi.Event {
	return vi.Event{Kind: vi.EvWmKey, Flags: mods, Arg0: usage}
}

func wmSeatChord(t *testing.T, usage uint8) vi.Event {
	t.Helper()
	return wmKey(vi.ModCtrl|vi.ModShift, uint32(usage))
}

func TestChromeChordsOpenAndCloseMenus(t *testing.T) {
	resetSeatForTest(t)
	stubOverlaySinks(t)
	tabs.OpenTab(4, "Edit")

	// ctrl+shift+q opens the power menu; Escape closes it.
	handleWmKey(wmSeatChord(t, chords.UsageQ))
	if !powerMenuOpen || powerSel != 0 {
		t.Fatalf("power chord: open=%v sel=%d", powerMenuOpen, powerSel)
	}
	if !seatChromeModal() {
		t.Fatal("open power menu must be modal")
	}
	handleWmKey(wmKey(0, 0x29))
	if powerMenuOpen {
		t.Fatal("Escape did not close the power menu")
	}

	// Arrow selection and Enter run the highlighted row.
	oldVsock := vsockCtlRequest
	vsockCtlRequest = func(string, string, []byte) int64 { return 0 }
	t.Cleanup(func() { vsockCtlRequest = oldVsock })
	handleWmKey(wmSeatChord(t, chords.UsageQ))
	handleWmKey(wmKey(0, 0x51)) // Down
	if powerSel != 1 {
		t.Fatalf("power sel after down = %d, want 1", powerSel)
	}
	handleWmKey(wmKey(0, 0x52)) // Up
	if powerSel != 0 {
		t.Fatalf("power sel after up = %d, want 0", powerSel)
	}
	handleWmKey(wmKey(0, 0x28)) // Enter on Suspend
	if powerMenuOpen {
		t.Fatal("Enter did not dismiss the power menu")
	}

	// ctrl+shift+j opens the notification center; Escape closes it.
	handleWmKey(wmSeatChord(t, chords.UsageJ))
	if !notifyCenterOpen {
		t.Fatal("notify chord did not open the notification center")
	}
	if !seatChromeModal() {
		t.Fatal("open notification center must be modal")
	}
	handleWmKey(wmKey(0, 0x29))
	if notifyCenterOpen {
		t.Fatal("Escape did not close the notification center")
	}
}

func TestNotifyCenterKeyboardSelectionAndActions(t *testing.T) {
	resetSeatForTest(t)
	tabs.OpenTab(4, "Edit")
	notifyCenterPush(4, "first")
	notifyCenterPush(4, "second")
	notifyCenterPush(4, "third")
	if len(notifyCenter) != 3 {
		t.Fatalf("history = %d, want 3", len(notifyCenter))
	}
	var focused []uint32
	focusNotifySource = func(id uint32) bool {
		focused = append(focused, id)
		return true
	}
	handleWmKey(wmSeatChord(t, chords.UsageJ))
	if !notifyCenterOpen || notifyCenterSel != 0 {
		t.Fatalf("open=%v sel=%d", notifyCenterOpen, notifyCenterSel)
	}
	handleWmKey(wmKey(0, 0x51)) // Down to "second"
	if notifyCenterSel != 1 {
		t.Fatalf("sel after down = %d, want 1", notifyCenterSel)
	}
	handleWmKey(wmKey(0, 0x28)) // Enter focuses the source, leaves the row
	if len(focused) != 1 || focused[0] != 4 {
		t.Fatalf("Enter focus = %v, want [4]", focused)
	}
	if len(notifyCenter) != 3 || !notifyCenterOpen {
		t.Fatalf("Enter changed history/open: %d open=%v", len(notifyCenter), notifyCenterOpen)
	}
	handleWmKey(wmKey(0, 0x2A)) // Backspace dismisses the selected row
	if len(notifyCenter) != 2 {
		t.Fatalf("history after dismiss = %d, want 2", len(notifyCenter))
	}
	if notifyCenterSel < 0 || notifyCenterSel >= len(notifyCenter) {
		t.Fatalf("selection %d invalid for %d rows", notifyCenterSel, len(notifyCenter))
	}
	handleWmKey(wmKey(0, 0x51)) // Down stays clamped at the last row
	if notifyCenterSel != 1 {
		t.Fatalf("clamped selection = %d, want 1", notifyCenterSel)
	}
	handleWmKey(wmKey(0, 0x06)) // c clears all
	if len(notifyCenter) != 0 || notifyCenterSel != 0 || !notifyCenterOpen {
		t.Fatalf("clear all: rows=%d sel=%d open=%v", len(notifyCenter), notifyCenterSel, notifyCenterOpen)
	}
	// Empty history: navigation, Enter, Backspace and clear stay safe.
	for _, usage := range []uint32{0x51, 0x52, 0x28, 0x2A, 0x4C, 0x06} {
		handleWmKey(wmKey(0, usage))
	}
	if !notifyCenterOpen || notifyCenterSel != 0 {
		t.Fatalf("empty navigation: open=%v sel=%d", notifyCenterOpen, notifyCenterSel)
	}
	handleWmKey(wmKey(0, 0x29))
	if notifyCenterOpen {
		t.Fatal("Escape did not close the empty center")
	}
}

func TestNotifyCenterKeyboardDNDActionAndCancel(t *testing.T) {
	resetSeatForTest(t)
	tabs.OpenTab(4, "Edit")
	var saved []bool
	saveNotifyDND = func(on bool) bool { saved = append(saved, on); return true }

	// d toggles do-not-disturb and persists through the existing seam.
	handleWmKey(wmSeatChord(t, chords.UsageJ))
	handleWmKey(wmKey(0, 0x07)) // d
	if !notifyDND || len(saved) != 1 || !saved[0] {
		t.Fatalf("DND on: dnd=%v saved=%v", notifyDND, saved)
	}
	if !notifyCenterOpen || len(notifyCenter) != 0 {
		t.Fatalf("DND toggle changed center: open=%v rows=%d", notifyCenterOpen, len(notifyCenter))
	}
	handleWmKey(wmKey(0, 0x07))
	if notifyDND || len(saved) != 2 || saved[1] {
		t.Fatalf("DND off: dnd=%v saved=%v", notifyDND, saved)
	}
	handleWmKey(wmKey(0, 0x29))

	// Enter on an action row runs the same gesture as a body click.
	notifyCenterPushAction(4, "retry job", notifyActionRetry, "MISSING.ELF", 0)
	var execs []string
	oldExec := execApp
	execApp = func(bin string, _ ...string) (int64, error) {
		execs = append(execs, bin)
		return 0, nil
	}
	t.Cleanup(func() { execApp = oldExec })
	handleWmKey(wmSeatChord(t, chords.UsageJ))
	handleWmKey(wmKey(0, 0x28))
	if len(execs) != 1 || execs[0] != "MISSING.ELF" {
		t.Fatalf("action row Enter execs = %v", execs)
	}
	if len(notifyCenter) != 0 {
		t.Fatalf("action row survived activation: %d rows", len(notifyCenter))
	}
	handleWmKey(wmKey(0, 0x29))

	// Backspace on a busy progress row cancels it, not dismisses it.
	notifyCenter = append(notifyCenter, centerNotification{
		tabID: 4, id: 99, source: "Edit", text: "job",
		progress: true, op: 1, pct: 50, pid: 5,
	})
	var sent int
	oldSend := sendProgressNotice
	sendProgressNotice = func(uint32, []byte) int64 { sent++; return 0 }
	t.Cleanup(func() { sendProgressNotice = oldSend })
	handleWmKey(wmSeatChord(t, chords.UsageJ))
	handleWmKey(wmKey(0, 0x2A)) // Backspace
	if sent != 1 || len(notifyCenter) != 0 {
		t.Fatalf("progress cancel: sent=%d rows=%d", sent, len(notifyCenter))
	}
	handleWmKey(wmKey(0, 0x29))
}

func TestWatchdogKeyboardEntryAndSafeDefault(t *testing.T) {
	resetSeatForTest(t)
	stubOverlaySinks(t)
	tabs.OpenTab(4, "Edit")
	tabs.OpenTab(5, "Calc")
	rpcBindings[4] = rpcBinding{pid: 5, token: 1}
	rpcBindings[5] = rpcBinding{pid: 6, token: 2}
	wdWedged[4] = true

	// Ordinary Enter/typing without the explicit chord does not touch the app.
	closes := 0
	closeWin = func(uint32) int64 { closes++; return 0 }
	tabs.FocusTab(5)
	handleWmKey(wmKey(0, 0x28)) // unrelated Enter
	handleWmKey(wmKey(0, 0x1B)) // ordinary typing 'x'
	if wdKeyActive || !wdWedged[4] || closes != 0 {
		t.Fatalf("ordinary input acted on banner: active=%v wedged=%v closes=%d", wdKeyActive, wdWedged[4], closes)
	}

	// ctrl+shift+y selects the flagged banner even when the focused tab is clean.
	handleWmKey(wmSeatChord(t, chords.UsageY))
	if !wdKeyActive || wdKeyID != 4 || wdKeySel != 0 {
		t.Fatalf("arm: active=%v id=%d sel=%d", wdKeyActive, wdKeyID, wdKeySel)
	}
	// Escape cancels without touching the app.
	handleWmKey(wmKey(0, 0x29))
	if wdKeyActive || !wdWedged[4] || closes != 0 {
		t.Fatalf("Escape: active=%v wedged=%v closes=%d", wdKeyActive, wdWedged[4], closes)
	}

	// Enter with the default selection runs Wait and clears the banner.
	handleWmKey(wmSeatChord(t, chords.UsageY))
	handleWmKey(wmKey(0, 0x28))
	if wdKeyActive || wdWedged[4] || closes != 0 {
		t.Fatalf("Wait: active=%v wedged=%v closes=%d", wdKeyActive, wdWedged[4], closes)
	}

	// The focused tab's banner wins when both are flagged.
	wdWedged[4], wdWedged[5] = true, true
	tabs.FocusTab(5)
	handleWmKey(wmSeatChord(t, chords.UsageY))
	if wdKeyID != 5 {
		t.Fatalf("focused banner target = %d, want 5", wdKeyID)
	}
	handleWmKey(wmKey(0, 0x29))
}

func TestWatchdogKeyboardForceGateAndCancel(t *testing.T) {
	resetSeatForTest(t)
	stubOverlaySinks(t)
	tabs.OpenTab(4, "Edit")
	rpcBindings[4] = rpcBinding{pid: 5, token: 1}
	wdWedged[4] = true

	// Unarmed probe: Force quit is not selectable, Escape leaves the banner.
	wdKillOK = false
	handleWmKey(wmSeatChord(t, chords.UsageY))
	for i := 0; i < 4; i++ {
		handleWmKey(wmKey(0, 0x51)) // Down
	}
	if wdKeySel != 1 {
		t.Fatalf("unarmed selection = %d, want 1 (Close; no Force quit)", wdKeySel)
	}
	if watchdogKeyActionCount() != 2 || watchdogKeyAction(wdKeySel) != wdActClose {
		t.Fatalf("unarmed actions: count=%d selAct=%d", watchdogKeyActionCount(), watchdogKeyAction(wdKeySel))
	}
	handleWmKey(wmKey(0, 0x29))
	if wdKeyActive || !wdWedged[4] || wdKilled[4] {
		t.Fatalf("cancel: active=%v wedged=%v killed=%v", wdKeyActive, wdWedged[4], wdKilled[4])
	}

	// Armed probe: select Force quit and run it through the kill seam.
	wdKillOK = true
	var killed uint64
	wdKill = func(pid uint64) int64 {
		killed = pid
		return 0
	}
	handleWmKey(wmSeatChord(t, chords.UsageY))
	handleWmKey(wmKey(0, 0x51)) // Down to Close
	handleWmKey(wmKey(0, 0x51)) // Down to Force quit
	if wdKeySel != 2 || watchdogKeyAction(wdKeySel) != wdActForce {
		t.Fatalf("armed selection = %d act=%d, want Force quit", wdKeySel, watchdogKeyAction(wdKeySel))
	}
	handleWmKey(wmKey(0, 0x28))
	if killed != 5 || !wdKilled[4] || wdKeyActive {
		t.Fatalf("force: killed=%d killedFlag=%v active=%v", killed, wdKilled[4], wdKeyActive)
	}
}

func TestChromeChordsRespectLockAndSecretAsk(t *testing.T) {
	resetSeatForTest(t)
	tabs.OpenTab(4, "Edit")
	wdWedged[4] = true

	// Lock consumes every key: none of the new chords may open a surface.
	lockSink = 0
	lockActive = true
	for _, usage := range []uint8{chords.UsageJ, chords.UsageQ, chords.UsageY} {
		handleWmKey(wmSeatChord(t, usage))
	}
	if powerMenuOpen || notifyCenterOpen || wdKeyActive {
		t.Fatalf("lock bypassed: power=%v center=%v wd=%v", powerMenuOpen, notifyCenterOpen, wdKeyActive)
	}
	lockActive = false

	// Secret-ask consumes the keys and blocks dismissible modals besides.
	secretAskModal = secretAsk{open: true, id: 1, image: "GOMAIL.ELF", key: "k"}
	for _, usage := range []uint8{chords.UsageJ, chords.UsageQ, chords.UsageY} {
		handleWmKey(wmSeatChord(t, usage))
	}
	if powerMenuOpen || notifyCenterOpen || wdKeyActive {
		t.Fatalf("secret-ask bypassed: power=%v center=%v wd=%v", powerMenuOpen, notifyCenterOpen, wdKeyActive)
	}
}

func TestNotifyCenterModalConsumesEveryKey(t *testing.T) {
	resetSeatForTest(t)
	stubOverlaySinks(t)
	tabs.OpenTab(4, "Edit")
	wdWedged[4] = true
	notifyCenterPush(4, "row")
	handleWmKey(wmSeatChord(t, chords.UsageJ))
	if !notifyCenterOpen {
		t.Fatal("notify chord did not open the center")
	}
	// While the center stands, the other seat chords and an unknown key are
	// consumed by the center and never reach chord dispatch.
	for _, usage := range []uint8{chords.UsageQ, chords.UsageY} {
		handleWmKey(wmSeatChord(t, usage))
	}
	handleWmKey(wmKey(0, 0x1B)) // ordinary 'x'
	if powerMenuOpen || wdKeyActive || !notifyCenterOpen {
		t.Fatalf("center leaked keys: power=%v wd=%v center=%v", powerMenuOpen, wdKeyActive, notifyCenterOpen)
	}
	if len(notifyCenter) != 1 {
		t.Fatalf("center rows = %d, want 1", len(notifyCenter))
	}
	// The center's own keys still work after the swallowed chords.
	handleWmKey(wmKey(0, 0x06)) // c clears all
	if len(notifyCenter) != 0 || !notifyCenterOpen {
		t.Fatalf("clear all after swallowed keys: rows=%d open=%v", len(notifyCenter), notifyCenterOpen)
	}
	handleWmKey(wmKey(0, 0x29))
	if notifyCenterOpen {
		t.Fatal("Escape did not close the center")
	}
}

func TestWatchdogKeyboardDisarmsWhenBannerDisappears(t *testing.T) {
	resetSeatForTest(t)
	stubOverlaySinks(t)
	tabs.OpenTab(4, "Edit")
	rpcBindings[4] = rpcBinding{pid: 5, token: 1}
	wdKillOK = true
	var killed uint64
	wdKill = func(pid uint64) int64 {
		killed = pid
		return 0
	}
	wdWedged[4] = true

	armForce := func() {
		t.Helper()
		handleWmKey(wmSeatChord(t, chords.UsageY))
		handleWmKey(wmKey(0, 0x51)) // Down to Close
		handleWmKey(wmKey(0, 0x51)) // Down to Force quit
		if !wdKeyActive || wdKeyID != 4 || wdKeySel != 2 {
			t.Fatalf("arm: active=%v id=%d sel=%d", wdKeyActive, wdKeyID, wdKeySel)
		}
	}
	assertDisarmed := func(what string) {
		t.Helper()
		if wdKeyActive || wdKeyID != 0 || wdKeySel != 0 {
			t.Fatalf("%s: active=%v id=%d sel=%d", what, wdKeyActive, wdKeyID, wdKeySel)
		}
		if seatChromeModal() {
			t.Fatalf("%s: stale watchdog kept the seat modal", what)
		}
	}
	assertEnterIsInert := func(what string) {
		t.Helper()
		wdWedged[4] = true
		handleWmKey(wmKey(0, 0x28)) // Enter without a fresh chord
		if killed != 0 || wdKilled[4] || !wdWedged[4] {
			t.Fatalf("%s: stale Enter acted: killed=%d killedFlag=%v wedged=%v",
				what, killed, wdKilled[4], wdWedged[4])
		}
		out := seatA11yOutline()
		cell, ok := a11yNodeByName(out, appkit.RoleTab, "Edit")
		if !ok || cell.State&appkit.StateFocused == 0 {
			t.Fatalf("%s: rail cell = %+v ok=%v, want focused", what, cell, ok)
		}
	}

	// Recovery clears the banner while Force quit is selected.
	armForce()
	watchdogNoteAnswer(4)
	assertDisarmed("recovery")
	assertEnterIsInert("recovery reappear")

	// Window drop clears the banner while Force quit is selected.
	armForce()
	watchdogDrop(4)
	assertDisarmed("drop")
	assertEnterIsInert("drop reappear")

	// The pointer Wait verb clears the banner while Force quit is selected.
	armForce()
	_, wait, _, _ := watchdogLayout(4, vi.ScanoutWidth, vi.ScanoutHeight)
	if !handleWatchdogOverlayPointer(ptrSample{down: true,
		px: uint32(wait.X + wait.W/2), py: uint32(wait.Y + wait.H/2)}) {
		t.Fatal("Wait click not swallowed")
	}
	if wdWedged[4] {
		t.Fatal("Wait click did not clear the banner")
	}
	assertDisarmed("wait")
	assertEnterIsInert("wait reappear")
}

func TestNotifyCenterKeyboardScrollsShortPanel(t *testing.T) {
	resetSeatForTest(t)
	tabs.OpenTab(4, "Edit")
	_, _, _, shortH := notifyCenterRect(vi.ScanoutWidth, 200)
	oldHeight := notifyCenterPanelHeight
	notifyCenterPanelHeight = func() int { return shortH }
	t.Cleanup(func() { notifyCenterPanelHeight = oldHeight })
	visible := notifyCenterVisibleRows(shortH)
	if visible < 1 || visible >= NotifyCenterMax {
		t.Fatalf("short panel visible rows = %d, want 1..%d", visible, NotifyCenterMax-1)
	}
	for i := 0; i < NotifyCenterMax; i++ {
		notifyCenterPush(4, "row"+vi.Itoa64(int64(i+1)))
	}
	var focused []uint32
	focusNotifySource = func(id uint32) bool {
		focused = append(focused, id)
		return true
	}

	handleWmKey(wmSeatChord(t, chords.UsageJ))
	if !notifyCenterOpen || notifyCenterSel != 0 || notifyCenterTop != 0 {
		t.Fatalf("open: open=%v sel=%d top=%d", notifyCenterOpen, notifyCenterSel, notifyCenterTop)
	}
	// Walk past the visible window: the selection scrolls into view.
	target := visible + 1
	for i := 0; i < target; i++ {
		handleWmKey(wmKey(0, 0x51)) // Down
	}
	wantTop := target - visible + 1
	if notifyCenterSel != target || notifyCenterTop != wantTop {
		t.Fatalf("after Down x%d: sel=%d top=%d, want sel=%d top=%d",
			target, notifyCenterSel, notifyCenterTop, target, wantTop)
	}
	// The outline describes the visible window and marks the selected row.
	out := seatA11yOutline()
	rows := a11yNodesByRole(out, appkit.RoleRow)
	if len(rows) != visible {
		t.Fatalf("outline rows = %d, want visible %d", len(rows), visible)
	}
	selected := 0
	for _, r := range rows {
		if r.State == appkit.StateSelected {
			selected++
		}
	}
	if selected != 1 {
		t.Fatalf("outline selected rows = %d, want 1", selected)
	}
	if rows[0].Name == "Edit: row1" {
		t.Fatal("outline still starts at the scrolled-off first row")
	}
	// Paint with the same short height draws the selected row's window.
	scan := covScan()
	if paintNotifyCenter(scan, vi.ScanoutWidth, 200) == 0 {
		t.Fatal("short notify center painted nothing")
	}
	// Enter acts on the visible selected row (row target+1), not row 0.
	handleWmKey(wmKey(0, 0x28))
	if len(focused) != 1 || focused[0] != 4 {
		t.Fatalf("Enter focus = %v, want [4]", focused)
	}
	if len(notifyCenter) != NotifyCenterMax {
		t.Fatalf("Enter changed history: %d rows", len(notifyCenter))
	}
	// Delete dismisses the selected row; the window and selection stay valid.
	handleWmKey(wmKey(0, 0x2A))
	if len(notifyCenter) != NotifyCenterMax-1 {
		t.Fatalf("Delete left %d rows, want %d", len(notifyCenter), NotifyCenterMax-1)
	}
	if notifyCenterSel < 0 || notifyCenterSel >= len(notifyCenter) ||
		notifyCenterTop < 0 || notifyCenterTop+visible > len(notifyCenter) {
		t.Fatalf("after Delete: sel=%d top=%d rows=%d visible=%d",
			notifyCenterSel, notifyCenterTop, len(notifyCenter), visible)
	}
	// Dismiss down below the window size: top clamps back to zero.
	for i := 0; i < NotifyCenterMax-1-visible; i++ {
		handleWmKey(wmKey(0, 0x2A))
	}
	if len(notifyCenter) != visible || notifyCenterTop != 0 || notifyCenterSel != visible-1 {
		t.Fatalf("after shrinking: rows=%d sel=%d top=%d, want rows=%d sel=%d top=0",
			len(notifyCenter), notifyCenterSel, notifyCenterTop, visible, visible-1)
	}
	handleWmKey(wmKey(0, 0x29))
	if notifyCenterOpen {
		t.Fatal("Escape did not close the center")
	}
}

func TestChromeKeyboardStateInOutline(t *testing.T) {
	resetSeatForTest(t)
	stubOverlaySinks(t)
	tabs.OpenTab(4, "Edit")
	wdWedged[4], wdKillOK = true, true

	// Armed watchdog banner: one focused node (the banner) and a selected Wait.
	handleWmKey(wmSeatChord(t, chords.UsageY))
	out := seatA11yOutline()
	menu, ok := a11yNodeByName(out, appkit.RoleMenu, "Edit is not responding")
	if !ok || menu.State != appkit.StateFocused {
		t.Fatalf("armed watchdog menu = %+v ok=%v", menu, ok)
	}
	wait, ok := a11yNodeByName(out, appkit.RoleButton, "Wait")
	if !ok || wait.State != appkit.StateSelected {
		t.Fatalf("armed watchdog Wait = %+v ok=%v", wait, ok)
	}
	cell, ok := a11yNodeByName(out, appkit.RoleTab, "Edit")
	if !ok || cell.State&appkit.StateFocused != 0 || cell.State&appkit.StateSelected == 0 {
		t.Fatalf("rail cell with armed watchdog = %+v ok=%v", cell, ok)
	}
	if focused := a11yFocusedNodes(out); len(focused) != 1 {
		t.Fatalf("focused nodes = %+v", focused)
	}
	handleWmKey(wmKey(0, 0x29)) // cancel

	// Notification center selection is reflected by the outline.
	notifyCenterPush(4, "alpha")
	notifyCenterPush(4, "beta")
	handleWmKey(wmSeatChord(t, chords.UsageJ))
	handleWmKey(wmKey(0, 0x51)) // Down to the second row
	out = seatA11yOutline()
	menu, ok = a11yNodeByName(out, appkit.RoleMenu, "Notifications")
	if !ok || menu.State&appkit.StateFocused == 0 {
		t.Fatalf("center menu = %+v ok=%v", menu, ok)
	}
	selRow, ok := a11yNodeByName(out, appkit.RoleRow, "Edit: beta")
	if !ok || selRow.State != appkit.StateSelected {
		t.Fatalf("selected center row = %+v ok=%v", selRow, ok)
	}
	unsel, ok := a11yNodeByName(out, appkit.RoleRow, "Edit: alpha")
	if !ok || unsel.State != 0 {
		t.Fatalf("unselected center row = %+v ok=%v", unsel, ok)
	}
	cell, ok = a11yNodeByName(out, appkit.RoleTab, "Edit")
	if !ok || cell.State&appkit.StateFocused != 0 || cell.State&appkit.StateSelected == 0 {
		t.Fatalf("rail cell under center = %+v ok=%v", cell, ok)
	}
	if focused := a11yFocusedNodes(out); len(focused) != 1 {
		t.Fatalf("center focused nodes = %+v", focused)
	}
}
