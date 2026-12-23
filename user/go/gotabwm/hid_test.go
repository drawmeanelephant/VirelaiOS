package main

import (
	"errors"
	"fmt"
	"strings"
	"testing"

	"virelai/chords"
	"virelai/vi"
)

func TestHidUsagesMatchRunner(t *testing.T) {
	resetSeatForTest(t)
	if hidUsageP != 0x13 {
		t.Fatalf("hidUsageP = %#x want 0x13 (USB HID 'p')", hidUsageP)
	}
	if hidUsageN != 0x11 {
		t.Fatalf("hidUsageN = %#x want 0x11 (USB HID 'n')", hidUsageN)
	}
	if hidUsageT != 0x17 {
		t.Fatalf("hidUsageT = %#x want 0x17 (USB HID 't')", hidUsageT)
	}
	if hidUsageD != 0x07 {
		t.Fatalf("hidUsageD = %#x want 0x07 (USB HID 'd')", hidUsageD)
	}
	if hidUsageF != 0x09 {
		t.Fatalf("hidUsageF = %#x want 0x09 (USB HID 'f')", hidUsageF)
	}
	if hidUsageTab != 0x2B {
		t.Fatalf("hidUsageTab = %#x want 0x2B (USB HID Tab)", hidUsageTab)
	}
	if hidUsageW != 0x1A {
		t.Fatalf("hidUsageW = %#x want 0x1A (USB HID 'w')", hidUsageW)
	}
	if hidUsagePageUp != 0x4B || hidUsagePageDown != 0x4E {
		t.Fatalf("page usages = %#x/%#x want 0x4B/0x4E", hidUsagePageUp, hidUsagePageDown)
	}
	if hidUsageSpace != 0x2C {
		t.Fatalf("hidUsageSpace = %#x want 0x2C (USB HID Space)", hidUsageSpace)
	}
	if hidUsageEnter != 0x28 || hidUsageEscape != 0x29 || hidUsageBksp != 0x2A {
		t.Fatal("enter/esc/bksp HID usages drifted")
	}
}

// M71e (#1564): ctrl-shift-f flips the frozen badge on the focused tab, and
// only on the focused tab. It is a badge — the tab stays closable, which the
// second half pins so nobody quietly turns this into a lock.
func TestHandleWmKeyFreezeToggle(t *testing.T) {
	resetSeatForTest(t)
	saved := tabs
	defer func() { tabs = saved }()
	if !tabs.OpenTab(3, "Calc") || !tabs.OpenTab(4, "Edit") {
		t.Fatal("OpenTab")
	}
	if !tabs.FocusTab(4) {
		t.Fatal("FocusTab")
	}
	chord := func() {
		handleWmKey(vi.Event{Kind: vi.EvWmKey, Flags: vi.ModCtrl | vi.ModShift, Arg0: uint32(hidUsageF)})
	}
	chord()
	if !tabs.At(1).Frozen || tabs.At(0).Frozen {
		t.Fatalf("first ctrl-shift-f froze the wrong tab: %+v %+v", tabs.At(0), tabs.At(1))
	}
	if n := tabs.FrozenCount(); n != 1 {
		t.Fatalf("FrozenCount = %d want 1", n)
	}
	chord()
	if tabs.At(1).Frozen {
		t.Fatal("second ctrl-shift-f must thaw the focused tab")
	}
	if n := tabs.FrozenCount(); n != 0 {
		t.Fatalf("FrozenCount = %d want 0 after thaw", n)
	}
	// The badge is not a lock: a frozen tab still closes (Zig has no frozen
	// check in its close path, and neither may this seat).
	chord()
	if !tabs.At(1).Frozen {
		t.Fatal("third chord should freeze again")
	}
	if !tabs.CloseTab(4) {
		t.Fatal("a frozen tab must still close — freeze is a badge, not a lock")
	}
	if tabs.Count() != 1 {
		t.Fatalf("count = %d want 1", tabs.Count())
	}
}

// execRecorder swaps the chord exec seam for one that records every exec's
// full command line and acks it, so the chord -> re-exec path (and the
// manifest's `argv=`) is observable off the guest. A no-argument exec records
// the bare binary, which is what the chord tests compare.
func execRecorder() (*[]string, func()) {
	execs := &[]string{}
	prev := execApp
	execApp = func(name string, args ...string) (int64, error) {
		*execs = append(*execs, strings.TrimSpace(name+" "+joinSpace(args)))
		return 42, nil
	}
	return execs, func() { execApp = prev }
}

func TestHandleWmKeyReopenChordReexecsLastClosed(t *testing.T) {
	resetSeatForTest(t)
	defer saveSeatState()()
	resetNotify(t)
	resetRefusal(t)
	saved := tabs
	defer func() { tabs = saved }()
	if !tabs.openTab(3, "Calc", "GOCALC.ELF") || !tabs.openTab(4, "Edit", "GOEDIT.ELF") {
		t.Fatal("OpenTab")
	}
	if !tabs.CloseTab(3) {
		t.Fatal("CloseTab Calc")
	}
	execs, restore := execRecorder()
	defer restore()

	handleWmKey(vi.Event{Kind: vi.EvWmKey, Flags: vi.ModCtrl | vi.ModShift, Arg0: uint32(hidUsageT)})
	if len(*execs) != 1 || (*execs)[0] != "GOCALC.ELF" {
		t.Fatalf("ctrl-shift-t execs = %v want [GOCALC.ELF]", *execs)
	}
	// The LIFO is drained by the reopen: a second press is an honest no-op,
	// not a second exec — the M216c notice names the empty ring.
	handleWmKey(vi.Event{Kind: vi.EvWmKey, Flags: vi.ModCtrl | vi.ModShift, Arg0: uint32(hidUsageT)})
	if len(*execs) != 1 {
		t.Fatalf("second ctrl-shift-t must not exec again: %v", *execs)
	}
	if n := notifyCount(); n != 1 || notifyQueue[0].text != noticeReopenEmpty ||
		notifyQueue[0].action != notifyActionNone {
		t.Fatalf("empty-reopen notice: %+v", notifyQueue)
	}
	// Ctrl+Shift+T must not have re-opened the tab on the strip by itself:
	// the reopened app declares and joins as a fresh tab (D1, a re-exec).
	if _, ok := tabs.Focused(); !ok {
		t.Fatal("Edit should still be focused")
	}
}

func TestHandleWmKeyDuplicateChordReexecsFocused(t *testing.T) {
	resetSeatForTest(t)
	saved := tabs
	defer func() { tabs = saved }()
	// Focus a tab with a recorded bin, then a tab with none: duplicate must
	// follow the focus, and an honest no-op is a no-op with no exec at all.
	if !tabs.openTab(4, "Edit", "GOEDIT.ELF") {
		t.Fatal("OpenTab Edit")
	}
	execs, restore := execRecorder()
	defer restore()

	handleWmKey(vi.Event{Kind: vi.EvWmKey, Flags: vi.ModCtrl | vi.ModShift, Arg0: uint32(hidUsageD)})
	if len(*execs) != 1 || (*execs)[0] != "GOEDIT.ELF" {
		t.Fatalf("ctrl-shift-d execs = %v want [GOEDIT.ELF]", *execs)
	}
	// Duplicate does not add a tab itself (the new window declares over RPC).
	if tabs.Count() != 1 {
		t.Fatalf("count = %d want 1", tabs.Count())
	}
}

func TestHandleWmKeyIgnoresUnboundCtrlShiftKeys(t *testing.T) {
	resetSeatForTest(t)
	saved := tabs
	defer func() { tabs = saved }()
	if !tabs.OpenTab(4, "Edit") {
		t.Fatal("OpenTab")
	}
	execs, restore := execRecorder()
	defer restore()
	// ctrl-shift-x is not a GOTABWM chord and must not reach the ring or the
	// duplicate path.
	handleWmKey(vi.Event{Kind: vi.EvWmKey, Flags: vi.ModCtrl | vi.ModShift, Arg0: 0x1B})
	if len(*execs) != 0 {
		t.Fatalf("ctrl-shift-x exec'd: %v", *execs)
	}
}

func TestCtrlIndexMapsHIDNumberRow(t *testing.T) {
	resetSeatForTest(t)
	for usage, want := range map[uint8]int{0x1e: 1, 0x1f: 2, 0x26: 9} {
		got, ok := ctrlIndex(usage)
		if !ok || got != want {
			t.Fatalf("ctrlIndex(%#x) = %d ok=%v want %d", usage, got, ok, want)
		}
	}
	for _, usage := range []uint8{0x04, 0x27, 0x2b} { // a, 0, Tab
		if got, ok := ctrlIndex(usage); ok {
			t.Fatalf("ctrlIndex(%#x) = %d ok=true want false", usage, got)
		}
	}
}

func TestAltTabNextPolicy(t *testing.T) {
	resetSeatForTest(t)
	if _, ok := altTabNext(0, 0, false); ok {
		t.Fatal("zero tabs must no-op")
	}
	if _, ok := altTabNext(1, 0, false); ok {
		t.Fatal("one tab must no-op")
	}
	if i, ok := altTabNext(3, 0, false); !ok || i != 1 {
		t.Fatalf("forward 0 -> %d ok=%v want 1", i, ok)
	}
	if i, ok := altTabNext(3, 1, false); !ok || i != 2 {
		t.Fatalf("forward 1 -> %d ok=%v want 2", i, ok)
	}
	if i, ok := altTabNext(3, 2, false); !ok || i != 0 {
		t.Fatalf("forward wrap 2 -> %d ok=%v want 0", i, ok)
	}
	if i, ok := altTabNext(3, 0, true); !ok || i != 2 {
		t.Fatalf("shift wrap 0 -> %d ok=%v want 2", i, ok)
	}
	if i, ok := altTabNext(3, 2, true); !ok || i != 1 {
		t.Fatalf("shift 2 -> %d ok=%v want 1", i, ok)
	}
	if i, ok := altTabNext(3, -1, false); !ok || i != 1 {
		t.Fatalf("out-of-range focus starts at 0: got %d ok=%v", i, ok)
	}
}

func TestHandleWmKeyPinFocused(t *testing.T) {
	resetSeatForTest(t)
	saved := tabs
	defer func() { tabs = saved }()
	if !tabs.OpenTab(3, "Calc") || !tabs.OpenTab(4, "Edit") {
		t.Fatal("OpenTab")
	}
	if !tabs.FocusTab(4) {
		t.Fatal("FocusTab")
	}
	// M121a: pin is ctrl-shift-n; ctrl-shift-p is the palette's chord now.
	handleWmKey(vi.Event{
		Kind:  vi.EvWmKey,
		Flags: vi.ModCtrl | vi.ModShift,
		Arg0:  uint32(hidUsageN),
	})
	if !tabs.At(0).Pinned || tabs.At(0).ID != 4 {
		t.Fatalf("pin did not jump left: %+v pinned=%v", tabs.At(0), tabs.At(0).Pinned)
	}
	id, ok := tabs.Focused()
	if !ok || id != 4 {
		t.Fatalf("focus after pin = %d ok=%v want 4", id, ok)
	}
	// M216d (#3943): the chord is a TOGGLE through the rail menu's path —
	// the second press unpins. Unpin clears the bit and re-partitions;
	// it does not restore the pre-pin position, so the order stays
	// [4,3] with every pin bit down.
	handleWmKey(vi.Event{
		Kind:  vi.EvWmKey,
		Flags: vi.ModCtrl | vi.ModShift,
		Arg0:  uint32(hidUsageN),
	})
	if tabs.At(0).Pinned || tabs.At(0).ID != 4 {
		t.Fatalf("unpin left the tab pinned or moved: %+v", tabs.At(0))
	}
	if tabs.At(1).Pinned || tabs.At(1).ID != 3 {
		t.Fatalf("unpin moved the other tab: %+v", tabs.At(1))
	}
	if id, ok := tabs.Focused(); !ok || id != 4 {
		t.Fatalf("focus after unpin = %d ok=%v want 4", id, ok)
	}
}

// M121b (#2565): the move pair shifts the focused tab one rail cell through
// the drag's Reorder path (focus follows by id, edges are honest no-ops),
// and ctrl+shift+w closes the focused tab through closeTabByID — the same
// `host close` / `tab close` / focus-handoff shape as every other close.
// Plain ctrl+w stays the editor's (unbound here — no close, no move).
func TestHandleWmKeyMoveAndCloseChords(t *testing.T) {
	resetSeatForTest(t)
	saved := tabs
	savedHosted := hostedApp
	closed := []uint32{}
	raises := []uint32{}
	prevClose, prevRaise := closeWin, focusRaise
	closeWin = func(id uint32) int64 {
		closed = append(closed, id)
		return 0
	}
	focusRaise = func(id uint32) int64 {
		raises = append(raises, id)
		return 0
	}
	defer func() {
		tabs = saved
		hostedApp = savedHosted
		closeWin, focusRaise = prevClose, prevRaise
	}()
	tabs = TabStrip{}
	hostedApp = 0
	if !tabs.openTab(3, "A", "A.ELF") || !tabs.OpenTab(4, "B") || !tabs.OpenTab(5, "C") {
		t.Fatal("OpenTab")
	}
	if !tabs.FocusTab(5) {
		t.Fatal("FocusTab")
	}
	key := func(usage uint8) {
		handleWmKey(vi.Event{Kind: vi.EvWmKey, Flags: vi.ModCtrl | vi.ModShift, Arg0: uint32(usage)})
	}
	key(hidUsagePageUp) // 2 -> 1
	if tabs.At(1).ID != 5 || tabs.At(2).ID != 4 {
		t.Fatalf("move-left left ids=%d,%d,%d want 3,5,4",
			tabs.At(0).ID, tabs.At(1).ID, tabs.At(2).ID)
	}
	if id, _ := tabs.Focused(); id != 5 {
		t.Fatalf("focus did not follow the move: %d", id)
	}
	key(hidUsagePageDown) // 1 -> 2
	if tabs.At(2).ID != 5 || tabs.At(1).ID != 4 {
		t.Fatalf("move-right left ids=%d,%d,%d want 3,4,5",
			tabs.At(0).ID, tabs.At(1).ID, tabs.At(2).ID)
	}
	if len(closed) != 0 {
		t.Fatalf("the move pair closed %v", closed)
	}
	// The left edge is an honest no-op: focus tab 3 at index 0, move-left
	// must change nothing.
	if !tabs.FocusTab(3) {
		t.Fatal("FocusTab 3")
	}
	key(hidUsagePageUp)
	if tabs.At(0).ID != 3 || tabs.Count() != 3 {
		t.Fatalf("move-left at the left edge mutated the strip: %+v", tabs.At(0))
	}
	// Plain ctrl+w is GOSH.ELF's kill-word — the seat must not close on it.
	handleWmKey(vi.Event{Kind: vi.EvWmKey, Flags: vi.ModCtrl, Arg0: uint32(hidUsageW)})
	if len(closed) != 0 {
		t.Fatalf("plain ctrl+w closed %v — it is the editor's chord", closed)
	}
	// ctrl+shift+w closes the focused tab: the WM close fires once with id 3,
	// the strip drops to two tabs, and focus hands off to the most recent
	// SURVIVING tab on the MRU ring (M151a) — the focus order here is
	// 3,5,...,3 so 5 is the survivor (the rail neighbour would say 4),
	// so exactly one raise runs.
	key(hidUsageW)
	if len(closed) != 1 || closed[0] != 3 {
		t.Fatalf("close chord closed %v want [3]", closed)
	}
	if tabs.Count() != 2 || tabs.At(0).ID != 4 || tabs.At(1).ID != 5 {
		t.Fatalf("strip after close: ids=%d,%d want 4,5", tabs.At(0).ID, tabs.At(1).ID)
	}
	if id, _ := tabs.Focused(); id != 5 {
		t.Fatalf("focus after the focused close = %d want 5 (MRU survivor)", id)
	}
	if len(raises) != 1 || raises[0] != 5 {
		t.Fatalf("focused close raised %v want [5]", raises)
	}
	// The closed tab landed on the reopen LIFO — ctrl+shift+t's source.
	if c, ok := tabs.RecentlyClosed(0); !ok || c.Bin != "A.ELF" {
		t.Fatalf("reopen stack top = %+v ok=%v want Bin A.ELF", c, ok)
	}
}

// focusIndexRecorder replaces the guest-only focus seam so dispatch tests can
// observe the selected rail index without slot 65 or marker output.
func focusIndexRecorder() (*[]int, func()) {
	indices := &[]int{}
	prev := focusByIndex
	focusByIndex = func(i int) bool {
		*indices = append(*indices, i)
		return true
	}
	return indices, func() { focusByIndex = prev }
}

func TestHandleWmKeyCtrlTabAndDigitDispatch(t *testing.T) {
	resetSeatForTest(t)
	saved := tabs
	defer func() { tabs = saved }()
	for i, id := range []uint32{3, 4, 5} {
		if !tabs.OpenTab(id, string(rune('A'+i))) {
			t.Fatal("OpenTab")
		}
	}
	if !tabs.FocusTab(5) {
		t.Fatal("FocusTab")
	}
	indices, restore := focusIndexRecorder()
	defer restore()
	key := func(flags uint16, usage uint8) {
		handleWmKey(vi.Event{Kind: vi.EvWmKey, Flags: flags, Arg0: uint32(usage)})
	}

	key(vi.ModCtrl, hidUsageTab)             // wrap 2 -> 0
	key(vi.ModCtrl|vi.ModShift, hidUsageTab) // reverse 2 -> 1
	key(vi.ModCtrl, 0x1f)                    // Ctrl+2 -> index 1
	key(vi.ModCtrl, 0x23)                    // Ctrl+4 is past a 3-tab strip
	key(vi.ModCtrl, 0x1a)                    // Ctrl+W remains app-owned
	key(vi.ModCtrl|vi.ModAlt, hidUsageTab)   // Ctrl+Alt+Tab remains unbound
	want := []int{0, 1, 1}
	if len(*indices) != len(want) {
		t.Fatalf("focus indexes = %v want %v", *indices, want)
	}
	for i := range want {
		if (*indices)[i] != want[i] {
			t.Fatalf("focus indexes = %v want %v", *indices, want)
		}
	}
}

func TestHandleWmKeyLauncherPrecedesCtrlChords(t *testing.T) {
	resetSeatForTest(t)
	stubLauncherWindows(t)
	savedTabs := tabs
	savedLaunch := launch
	defer func() {
		tabs = savedTabs
		launch = savedLaunch
	}()
	tabs.OpenTab(3, "A")
	tabs.OpenTab(4, "B")
	launch = launcherState{open: true, sink: 9}
	indices, restore := focusIndexRecorder()
	defer restore()

	handleWmKey(vi.Event{Kind: vi.EvWmKey, Flags: vi.ModCtrl, Arg0: uint32(hidUsageTab)})
	handleWmKey(vi.Event{Kind: vi.EvWmKey, Flags: vi.ModCtrl, Arg0: 0x1f})
	if len(*indices) != 0 {
		t.Fatalf("launcher-open ctrl chords focused rail indexes %v", *indices)
	}
	if launch.filter != "2" {
		t.Fatalf("launcher filter = %q want %q", launch.filter, "2")
	}
}

func TestHandleWmKeyLeavesPlainKeysToApp(t *testing.T) {
	resetSeatForTest(t)
	saved := tabs
	defer func() { tabs = saved }()
	tabs.OpenTab(3, "A")
	tabs.OpenTab(4, "B")
	indices, restore := focusIndexRecorder()
	defer restore()

	handleWmKey(vi.Event{Kind: vi.EvWmKey, Arg0: 0x1B}) // HID 'x'
	if len(*indices) != 0 {
		t.Fatalf("plain x focused rail indexes %v", *indices)
	}
}

func TestHandleWmKeyAltTabNeedsKernel(t *testing.T) {
	resetSeatForTest(t)
	saved := tabs
	savedHosted := hostedApp
	defer func() {
		tabs = saved
		hostedApp = savedHosted
	}()
	hostedApp = 0
	if !tabs.OpenTab(3, "A") || !tabs.OpenTab(4, "B") {
		t.Fatal("OpenTab")
	}
	_ = tabs.FocusTab(3)
	// Host WmctlTaskbarClick is ENOSYS: the strip must not change, so a
	// live miss is a guest-only failure rather than a silent host pass.
	if applyAltTab(false) {
		t.Fatal("host applyAltTab must fail closed (no slot 65)")
	}
	id, _ := tabs.Focused()
	if id != 3 {
		t.Fatalf("failed alt-tab mutated focus to %d", id)
	}
}

func TestPointerDownEdge(t *testing.T) {
	resetSeatForTest(t)
	if pointerDownEdge(0, 0) || pointerDownEdge(0, hidBtnLeft) {
		t.Fatal("hover/up must not be a down edge")
	}
	if !pointerDownEdge(hidBtnLeft, 0) {
		t.Fatal("press must be a down edge")
	}
	if pointerDownEdge(hidBtnLeft, hidBtnLeft) {
		t.Fatal("held must not re-fire")
	}
}

func TestPointerUpEdge(t *testing.T) {
	resetSeatForTest(t)
	if pointerUpEdge(0, 0) || pointerUpEdge(hidBtnLeft, 0) {
		t.Fatal("hover/press must not be an up edge")
	}
	if !pointerUpEdge(0, hidBtnLeft) {
		t.Fatal("release must be an up edge")
	}
	if pointerUpEdge(hidBtnLeft, hidBtnLeft) {
		t.Fatal("held must not look like an up")
	}
}

func TestRailCellAtTwoTabs(t *testing.T) {
	resetSeatForTest(t)
	const w, n, h = 1280, 2, 22
	if i, ok := railCellAt(320, 10, w, n, h); !ok || i != 0 {
		t.Fatalf("tab 0 center (320,10) = %d ok=%v want 0", i, ok)
	}
	if i, ok := railCellAt(960, 10, w, n, h); !ok || i != 1 {
		t.Fatalf("tab 1 center (960,10) = %d ok=%v want 1", i, ok)
	}
	if i, ok := railCellAt(639, 0, w, n, h); !ok || i != 0 {
		t.Fatalf("left cell edge = %d ok=%v want 0", i, ok)
	}
	if i, ok := railCellAt(640, 21, w, n, h); !ok || i != 1 {
		t.Fatalf("right cell start = %d ok=%v want 1", i, ok)
	}
	if _, ok := railCellAt(320, 22, w, n, h); ok {
		t.Fatal("py == RailHeight is the pane, not the rail")
	}
	if _, ok := railCellAt(640, 360, w, n, h); ok {
		t.Fatal("client-area click must miss the rail")
	}
	if _, ok := railCellAt(320, 10, w, 0, h); ok {
		t.Fatal("empty strip has no cell")
	}
	// Remainder pixels past n*cellW still hit the last cell.
	if i, ok := railCellAt(1279, 10, 1280, 3, h); !ok || i != 2 {
		t.Fatalf("right remainder = %d ok=%v want 2", i, ok)
	}
}

func TestApplyRailClickMissesAndHostFailsClosed(t *testing.T) {
	resetSeatForTest(t)
	saved := tabs
	savedHosted := hostedApp
	savedBtn := prevPtrButtons
	defer func() {
		tabs = saved
		hostedApp = savedHosted
		prevPtrButtons = savedBtn
	}()
	hostedApp = 0
	prevPtrButtons = 0
	if applyRailClick(320, 10) {
		t.Fatal("empty strip must miss")
	}
	if !tabs.OpenTab(3, "A") || !tabs.OpenTab(4, "B") {
		t.Fatal("OpenTab")
	}
	_ = tabs.FocusTab(4)
	if applyRailClick(640, 360) {
		t.Fatal("client-area must not focus")
	}
	id, _ := tabs.Focused()
	if id != 4 {
		t.Fatalf("client-area mutated focus to %d", id)
	}
	if applyRailClick(960, 10) {
		t.Fatal("already-focused cell must not re-fire")
	}
	if applyRailClick(320, 10) {
		t.Fatal("host rail click must fail closed (no slot 65)")
	}
	id, _ = tabs.Focused()
	if id != 4 {
		t.Fatalf("failed rail click mutated focus to %d", id)
	}
}

func TestHandleWmPointerDownEdgeOnly(t *testing.T) {
	resetSeatForTest(t)
	saved := tabs
	savedHosted := hostedApp
	savedBtn := prevPtrButtons
	savedDrag := railDragFrom
	defer func() {
		tabs = saved
		hostedApp = savedHosted
		prevPtrButtons = savedBtn
		railDragFrom = savedDrag
	}()
	hostedApp = 0
	prevPtrButtons = 0
	railDragFrom = -1
	if !tabs.OpenTab(3, "A") || !tabs.OpenTab(4, "B") {
		t.Fatal("OpenTab")
	}
	_ = tabs.FocusTab(4)
	arg := uint32(320) | uint32(10)<<16
	handleWmPointer(vi.Event{Kind: vi.EvWmPointer, Arg0: arg, Flags: 0})
	handleWmPointer(vi.Event{Kind: vi.EvWmPointer, Arg0: arg, Flags: uint16(hidBtnLeft)})
	handleWmPointer(vi.Event{Kind: vi.EvWmPointer, Arg0: arg, Flags: 0})
	id, _ := tabs.Focused()
	if id != 4 {
		t.Fatalf("host pointer sequence mutated focus to %d", id)
	}
	if prevPtrButtons != 0 {
		t.Fatalf("up must clear prevPtrButtons, got %#x", prevPtrButtons)
	}
	if railDragFrom != -1 {
		t.Fatalf("same-cell release must clear railDragFrom, got %d", railDragFrom)
	}
	if tabs.At(0).ID != 3 || tabs.At(1).ID != 4 {
		t.Fatal("same-cell click must not reorder")
	}
}

func TestRailDragReordersTwoTabs(t *testing.T) {
	resetSeatForTest(t)
	saved := tabs
	savedHosted := hostedApp
	savedBtn := prevPtrButtons
	savedDrag := railDragFrom
	defer func() {
		tabs = saved
		hostedApp = savedHosted
		prevPtrButtons = savedBtn
		railDragFrom = savedDrag
	}()
	hostedApp = 0
	prevPtrButtons = 0
	railDragFrom = -1
	if !tabs.OpenTab(3, "A") || !tabs.OpenTab(4, "B") {
		t.Fatal("OpenTab")
	}
	_ = tabs.FocusTab(4)
	down := uint32(320) | uint32(10)<<16
	up := uint32(960) | uint32(10)<<16
	handleWmPointer(vi.Event{Kind: vi.EvWmPointer, Arg0: down, Flags: uint16(hidBtnLeft)})
	handleWmPointer(vi.Event{Kind: vi.EvWmPointer, Arg0: up, Flags: uint16(hidBtnLeft)})
	handleWmPointer(vi.Event{Kind: vi.EvWmPointer, Arg0: up, Flags: 0})
	if tabs.At(0).ID != 4 || tabs.At(1).ID != 3 {
		t.Fatalf("drag 0→1 left ids=%d,%d want 4,3", tabs.At(0).ID, tabs.At(1).ID)
	}
	id, _ := tabs.Focused()
	if id != 4 {
		t.Fatalf("focus follows by id: got %d want 4", id)
	}
	if railDragFrom != -1 {
		t.Fatalf("release must clear railDragFrom, got %d", railDragFrom)
	}
}

func TestRailDragMissesClientAreaAndSameCell(t *testing.T) {
	resetSeatForTest(t)
	saved := tabs
	savedHosted := hostedApp
	savedDrag := railDragFrom
	defer func() {
		tabs = saved
		hostedApp = savedHosted
		railDragFrom = savedDrag
	}()
	hostedApp = 0
	railDragFrom = -1
	if !tabs.OpenTab(3, "A") || !tabs.OpenTab(4, "B") {
		t.Fatal("OpenTab")
	}
	_ = tabs.FocusTab(4)
	beginRailDrag(640, 360)
	if railDragFrom != -1 {
		t.Fatal("client-area press must not arm a drag")
	}
	if endRailDrag(960, 10) {
		t.Fatal("unarmed release must not reorder")
	}
	beginRailDrag(320, 10)
	if railDragFrom != 0 {
		t.Fatalf("rail press armed %d want 0", railDragFrom)
	}
	if endRailDrag(320, 10) {
		t.Fatal("same-cell release must not reorder")
	}
	if tabs.At(0).ID != 3 || tabs.At(1).ID != 4 {
		t.Fatal("same-cell mutated order")
	}
	beginRailDrag(320, 10)
	if endRailDrag(640, 360) {
		t.Fatal("release off the rail must not reorder")
	}
	if tabs.At(0).ID != 3 {
		t.Fatal("off-rail release mutated order")
	}
}

// M79b (#1705): the close-x hit zone is the cell's rightmost railCloseW px —
// pinned geometry including the min-48px cell (the zone is exactly a third of
// the cell) and the honest non-targets: cell body, rail edge rows, the last
// cell's remainder pixels, an empty strip.
func TestRailCloseZoneAtGeometry(t *testing.T) {
	resetSeatForTest(t)
	if MarkerRailHover != "gotabwm: rail-hover id=" {
		t.Fatalf("MarkerRailHover = %q (gate grep target)", MarkerRailHover)
	}
	const w, h = 1280, 22
	// Two tabs: cellW = 640; zones are [624,640) and [1264,1280).
	if i, ok := railCloseZoneAt(632, 10, w, 2, h); !ok || i != 0 {
		t.Fatalf("cell 0 close-x = %d ok=%v want 0", i, ok)
	}
	if _, ok := railCloseZoneAt(623, 10, w, 2, h); ok {
		t.Fatal("the cell body (x=623) must not be a close-x target")
	}
	if _, ok := railCloseZoneAt(320, 10, w, 2, h); ok {
		t.Fatal("the cell centre must not be a close-x target")
	}
	if i, ok := railCloseZoneAt(1272, 10, w, 2, h); !ok || i != 1 {
		t.Fatalf("cell 1 close-x = %d ok=%v want 1", i, ok)
	}
	if _, ok := railCloseZoneAt(1263, 10, w, 2, h); ok {
		t.Fatal("x=1263 is cell 1 body, not its close-x")
	}
	if _, ok := railCloseZoneAt(632, 22, w, 2, h); ok {
		t.Fatal("py == RailHeight is the pane, not the close-x")
	}
	if _, ok := railCloseZoneAt(632, 360, w, 2, h); ok {
		t.Fatal("client area is never a close-x target")
	}
	if _, ok := railCloseZoneAt(632, 10, w, 0, h); ok {
		t.Fatal("empty strip has no close-x")
	}
	// Min-48px cells (n*48 > width clamps cellW to 48): the zone is the
	// rightmost third — [32,48) of cell 0, [80,96) of cell 1.
	if i, ok := railCloseZoneAt(40, 10, w, 30, h); !ok || i != 0 {
		t.Fatalf("min-cell close-x = %d ok=%v want 0", i, ok)
	}
	if _, ok := railCloseZoneAt(31, 10, w, 30, h); ok {
		t.Fatal("x=31 is min-cell body")
	}
	if i, ok := railCloseZoneAt(88, 10, w, 30, h); !ok || i != 1 {
		t.Fatalf("min-cell 1 close-x = %d ok=%v want 1", i, ok)
	}
	// The last cell's remainder pixels past n*cellW resolve to the last
	// cell (railCellAt's rule) but sit outside its paint, so they stay
	// click/drag territory and are never a close-x target.
	if i, ok := railCloseZoneAt(1277, 10, w, 3, h); !ok || i != 2 {
		t.Fatalf("cell 2 close-x = %d ok=%v want 2", i, ok)
	}
	if _, ok := railCloseZoneAt(1278, 10, w, 3, h); ok {
		t.Fatal("the remainder pixel (x=1278) must not be a close-x target")
	}
	if _, ok := railCloseZoneAt(1279, 10, w, 3, h); ok {
		t.Fatal("the remainder pixel (x=1279) must not be a close-x target")
	}
}

// M79b (#1705): hover tracks the rail cell under the pointer and clears off
// the rail. State only — the entry marker is motion-only (updateRailHover).
func TestRailHoverTracksCells(t *testing.T) {
	resetSeatForTest(t)
	saved := tabs
	savedHover := railHover
	defer func() {
		tabs = saved
		railHover = savedHover
	}()
	railHover = -1
	if !tabs.OpenTab(3, "A") || !tabs.OpenTab(4, "B") {
		t.Fatal("OpenTab")
	}
	_ = tabs.FocusTab(4)
	motion := func(px uint32) {
		handleWmPointer(vi.Event{Kind: vi.EvWmPointer, Arg0: px | uint32(10)<<16, Flags: 0})
	}
	motion(320) // cell 0
	if railHover != 0 {
		t.Fatalf("hover over cell 0 tracked %d", railHover)
	}
	motion(321) // same cell: state holds
	if railHover != 0 {
		t.Fatalf("same-cell motion lost hover: %d", railHover)
	}
	motion(960) // cell 1
	if railHover != 1 {
		t.Fatalf("hover over cell 1 tracked %d", railHover)
	}
	// Below the rail: hover clears.
	handleWmPointer(vi.Event{Kind: vi.EvWmPointer, Arg0: 320 | uint32(360)<<16, Flags: 0})
	if railHover != -1 {
		t.Fatalf("client-area motion must clear hover, got %d", railHover)
	}
}

// M79b (#1705): the close-x click closes the CELL's tab through the WM seam
// and nothing else — no focus change (the close tail never raises), no drag
// armed. A press on the cell body keeps today's click/drag behaviour byte for
// byte. The stubs are interop.go's closeWin / focusRaise seams (vi.Wmctl*
// bypasses the host syscall hook — the raw gateway is hardwired -ENOSYS).
func TestHandleWmPointerCloseXClosesWithoutFocusOrDrag(t *testing.T) {
	resetSeatForTest(t)
	saved := tabs
	savedHosted := hostedApp
	savedBtn := prevPtrButtons
	savedDrag := railDragFrom
	savedHover := railHover
	closed := []uint32{}
	raises := 0
	prevClose, prevRaise := closeWin, focusRaise
	closeWin = func(id uint32) int64 {
		closed = append(closed, id)
		return 0
	}
	focusRaise = func(id uint32) int64 {
		raises++
		return 0
	}
	defer func() {
		tabs = saved
		hostedApp = savedHosted
		prevPtrButtons = savedBtn
		railDragFrom = savedDrag
		railHover = savedHover
		closeWin, focusRaise = prevClose, prevRaise
	}()
	tabs = TabStrip{}
	hostedApp = 0
	prevPtrButtons = 0
	railDragFrom = -1
	railHover = -1
	if !tabs.OpenTab(3, "A") || !tabs.OpenTab(4, "B") {
		t.Fatal("OpenTab")
	}
	_ = tabs.FocusTab(4)
	body := uint32(320) | uint32(10)<<16
	zone := uint32(632) | uint32(10)<<16
	// Cell body: the press still arms the drag (today's behaviour) and
	// still tries the click — the close-x is not a target there.
	handleWmPointer(vi.Event{Kind: vi.EvWmPointer, Arg0: body, Flags: uint16(hidBtnLeft)})
	if railDragFrom != 0 {
		t.Fatalf("body press armed drag %d want 0", railDragFrom)
	}
	if len(closed) != 0 {
		t.Fatalf("a body press closed %v", closed)
	}
	handleWmPointer(vi.Event{Kind: vi.EvWmPointer, Arg0: body, Flags: 0})
	if railDragFrom != -1 || tabs.At(0).ID != 3 || tabs.At(1).ID != 4 {
		t.Fatal("same-cell release must not reorder")
	}
	// The close-x: press + release closes cell 0's tab and NOTHING else.
	handleWmPointer(vi.Event{Kind: vi.EvWmPointer, Arg0: zone, Flags: uint16(hidBtnLeft)})
	handleWmPointer(vi.Event{Kind: vi.EvWmPointer, Arg0: zone, Flags: 0})
	if len(closed) != 1 || closed[0] != 3 {
		t.Fatalf("close-x closed %v want [3]", closed)
	}
	if raises != 0 {
		t.Fatalf("close-x must not focus: the close tail raised %d time(s)", raises)
	}
	if tabs.Count() != 1 || tabs.At(0).ID != 4 {
		t.Fatalf("strip after close-x holds %+v, want only id 4", tabs.At(0))
	}
	if id, _ := tabs.Focused(); id != 4 {
		t.Fatalf("focus moved to %d; close-x must not change focus", id)
	}
	if railDragFrom != -1 {
		t.Fatalf("close-x armed a drag: %d", railDragFrom)
	}
}

// M216d (#3943): a middle press on a rail cell closes that tab through
// applyRailClose — the close-x's own seam, so the same `host close` /
// `tab close` markers and the same no-focus-change rule. The whole cell
// is the target (not just the 16 px zone), a middle press on the client
// area keeps its M124e primary-paste fate, and no drag arms.
func TestHandleWmPointerMiddleClickClosesRailCell(t *testing.T) {
	resetSeatForTest(t)
	saved := tabs
	savedHosted := hostedApp
	savedBtn := prevPtrButtons
	savedDrag := railDragFrom
	savedHover := railHover
	savedSash := sashDragging
	savedContent := contentDown
	closed := []uint32{}
	raises := 0
	prevClose, prevRaise := closeWin, focusRaise
	closeWin = func(id uint32) int64 {
		closed = append(closed, id)
		return 0
	}
	focusRaise = func(id uint32) int64 {
		raises++
		return 0
	}
	defer func() {
		tabs = saved
		hostedApp = savedHosted
		prevPtrButtons = savedBtn
		railDragFrom = savedDrag
		railHover = savedHover
		sashDragging = savedSash
		contentDown = savedContent
		closeWin, focusRaise = prevClose, prevRaise
	}()
	tabs = TabStrip{}
	hostedApp = 0
	prevPtrButtons = 0
	railDragFrom = -1
	railHover = -1
	sashDragging = false
	contentDown = false
	if !tabs.OpenTab(3, "A") || !tabs.OpenTab(4, "B") {
		t.Fatal("OpenTab")
	}
	_ = tabs.FocusTab(4)
	// The cell BODY — x=320 is nowhere near the close-x zone — still
	// closes: middle-click's target is the cell, not the glyph.
	handleWmPointer(ptrEvent(320, 10, hidBtnMiddle))
	if len(closed) != 1 || closed[0] != 3 {
		t.Fatalf("middle-click on cell 0 closed %v want [3]", closed)
	}
	if raises != 0 {
		t.Fatalf("middle-click close must not focus: raised %d time(s)", raises)
	}
	if tabs.Count() != 1 || tabs.At(0).ID != 4 {
		t.Fatalf("strip after middle-click holds %+v, want only id 4", tabs.At(0))
	}
	if id, _ := tabs.Focused(); id != 4 {
		t.Fatalf("focus moved to %d; middle-click close must not change focus", id)
	}
	if railDragFrom != -1 || sashDragging {
		t.Fatal("middle-click must not arm a rail drag or a sash")
	}
	// Client area: the middle press keeps its content fate — no close,
	// no rail state.
	handleWmPointer(ptrEvent(320, 360, hidBtnMiddle))
	handleWmPointer(ptrEvent(320, 360, 0))
	if len(closed) != 1 {
		t.Fatalf("client-area middle press closed %v", closed)
	}
	if tabs.Count() != 1 {
		t.Fatal("client-area middle press mutated the strip")
	}
}

// M216d (#3943): the sash drag's keyboard half. ctrl+alt+shift+arrows
// step the focused pane's NEAREST ancestor sash of that orientation by
// 32 px through applySashDrag — the same clamp/marker/commit the pointer
// release takes. A split-free strip and a missing orientation are honest
// no-ops.
func TestSashNudgeChord(t *testing.T) {
	resetSeatForTest(t)
	defer saveSeatState()()
	openTwoTabs(t)
	launch.open = false
	prevPtrButtons = 0
	chord := func(usage uint8) {
		handleWmKey(vi.Event{
			Kind:  vi.EvWmKey,
			Flags: vi.ModCtrl | vi.ModShift | vi.ModAlt,
			Arg0:  uint32(usage),
		})
	}
	// No tree: every nudge is a silent no-op.
	chord(hidUsageLeft)
	chord(hidUsageUp)
	if tabs.treeN != 0 {
		t.Fatal("a split-free strip must not grow a tree on a nudge")
	}
	_, restore := rectRecorder()
	defer restore()
	if !applySplit(SplitVert) {
		t.Fatal("applySplit v")
	}
	// Vertical sash: midpoint x=640 -> 608 on sash-left, back on right.
	chord(hidUsageLeft)
	if tabs.tree[0].sash != 608 {
		t.Fatalf("sash-left: sash = %d want 608", tabs.tree[0].sash)
	}
	chord(hidUsageRight)
	if tabs.tree[0].sash != 640 {
		t.Fatalf("sash-right: sash = %d want 640", tabs.tree[0].sash)
	}
	// No horizontal ancestor: up/down stay silent.
	chord(hidUsageUp)
	chord(hidUsageDown)
	if tabs.tree[0].sash != 640 {
		t.Fatalf("h nudges moved the vertical sash: %d", tabs.tree[0].sash)
	}
	// Rotate the root to horizontal: midpoint y=357 -> 325 on sash-up.
	if !tabs.RotatePane(uint32(vi.ScanoutWidth), uint32(vi.ScanoutHeight)) {
		t.Fatal("RotatePane")
	}
	chord(hidUsageUp)
	if tabs.tree[0].sash != 325 {
		t.Fatalf("sash-up: sash = %d want 325", tabs.tree[0].sash)
	}
	chord(hidUsageDown)
	if tabs.tree[0].sash != 357 {
		t.Fatalf("sash-down: sash = %d want 357", tabs.tree[0].sash)
	}
}

func TestHidUsageCharLetters(t *testing.T) {
	resetSeatForTest(t)
	if c, ok := hidUsageChar(0x06); !ok || c != 'c' {
		t.Fatalf("HID c = %q ok=%v", c, ok)
	}
	if c, ok := hidUsageChar(0x04); !ok || c != 'a' {
		t.Fatalf("HID a = %q ok=%v", c, ok)
	}
	if c, ok := hidUsageChar(0x0f); !ok || c != 'l' {
		t.Fatalf("HID l = %q ok=%v", c, ok)
	}
	if _, ok := hidUsageChar(hidUsageEnter); ok {
		t.Fatal("enter is not a filter char")
	}
}

func TestLauncherCtrlSpaceToggleAndFilter(t *testing.T) {
	resetSeatForTest(t)
	stubLauncherWindows(t)
	saved := launch
	defer func() { launch = saved }()
	launch = launcherState{}
	handleWmKey(vi.Event{Kind: vi.EvWmKey, Flags: vi.ModCtrl, Arg0: uint32(hidUsageSpace)})
	if !launch.open {
		t.Fatal("ctrl-space must open the launcher")
	}
	launch.catalog = []AppEntry{
		{Bin: "GOCALC.ELF", Label: "64-bit Calc"},
		{Bin: "NOTE.ELF", Label: "Text Editor"},
	}
	launch.refresh()
	handleWmKey(vi.Event{Kind: vi.EvWmKey, Arg0: 0x06}) // c
	handleWmKey(vi.Event{Kind: vi.EvWmKey, Arg0: 0x04}) // a
	handleWmKey(vi.Event{Kind: vi.EvWmKey, Arg0: 0x0f}) // l
	handleWmKey(vi.Event{Kind: vi.EvWmKey, Arg0: 0x06}) // c
	if launch.filter != "calc" {
		t.Fatalf("filter = %q want calc", launch.filter)
	}
	// M191b: the manifest hit ranks first; the M165f hand-off row is the
	// one synthetic row a non-empty filter always carries last.
	if len(launch.filtered) != 2 || launch.catalog[launch.filtered[0]].Bin != "GOCALC.ELF" ||
		launch.filtered[1] != paletteSearchIdx {
		t.Fatalf("filtered = %v", launch.filtered)
	}
	// #2054 AC-C4: Esc is two-step — clear the typed query, then dismiss.
	handleWmKey(vi.Event{Kind: vi.EvWmKey, Arg0: uint32(hidUsageEscape)})
	if !launch.open || launch.filter != "" {
		t.Fatal("the first escape must clear the filter, not dismiss")
	}
	handleWmKey(vi.Event{Kind: vi.EvWmKey, Arg0: uint32(hidUsageEscape)})
	if launch.open {
		t.Fatal("escape must dismiss")
	}
}

func TestLauncherFilterIgnoresStickyCtrl(t *testing.T) {
	resetSeatForTest(t)
	stubLauncherWindows(t)
	saved := launch
	defer func() { launch = saved }()
	launch = launcherState{
		open:     true,
		sink:     9,
		catalog:  []AppEntry{{Bin: "GOCALC.ELF", Label: "64-bit Calc"}},
		filtered: []int{0},
	}
	handleWmKey(vi.Event{Kind: vi.EvWmKey, Flags: vi.ModCtrl, Arg0: 0x06}) // c, ctrl still down
	handleWmKey(vi.Event{Kind: vi.EvWmKey, Arg0: 0x04})                    // a
	if launch.filter != "ca" {
		t.Fatalf("sticky-ctrl filter = %q want ca", launch.filter)
	}
}

func TestLaunchRowAtHitsFirstRow(t *testing.T) {
	resetSeatForTest(t)
	saved := launch
	defer func() { launch = saved }()
	launch = launcherState{
		open:     true,
		catalog:  []AppEntry{{Bin: "GOCALC.ELF", Label: "64-bit Calc"}},
		filtered: []int{0},
	}
	cx := uint32(launchX + 20)
	cy := uint32(launchY + launchHdr + 2)
	paintLauncher(launcherScan(), vi.ScanoutWidth, vi.ScanoutHeight)
	i, ok := launchRowAt(cx, cy)
	if !ok || i != 0 {
		t.Fatalf("row at (%d,%d) = %d ok=%v", cx, cy, i, ok)
	}
	if _, ok := launchRowAt(10, 10); ok {
		t.Fatal("outside panel must miss")
	}
}

// M82a (#1768): the row the manifest describes is the row that launches. A
// row with `argv=` carries those arguments into the exec; a row without one
// launches exactly as it did before the field existed.
func TestLauncherExecCarriesTheManifestArgv(t *testing.T) {
	resetSeatForTest(t)
	defer saveSeatState()()
	stubLauncherWindows(t)
	saved := launch
	defer func() { launch = saved }()
	launch = launcherState{}
	execs, restore := execRecorder()
	defer restore()

	catalog := parseAppsTXT("PLAIN.ELF | Plain | p | dock=true\n" +
		"WITHARG.ELF | With Arg | w | dock=true | v=2 | argv=--mode fast\n")
	openLauncher()
	launch.catalog, launch.sel = catalog, 1
	launch.refresh()
	if launch.catalog[launch.filtered[1]].Bin != "WITHARG.ELF" {
		t.Fatalf("catalog order changed: %+v", launch.filtered)
	}
	execSelected()
	if len(*execs) != 1 || (*execs)[0] != "WITHARG.ELF --mode fast" {
		t.Fatalf("argv row exec = %v", *execs)
	}

	// The same path with a v1 row: the binary alone, no empty argument and
	// no marker change. This is the half of the additive claim the user sees.
	openLauncher()
	launch.catalog, launch.sel = catalog, 0
	launch.refresh()
	execSelected()
	if len(*execs) != 2 || (*execs)[1] != "PLAIN.ELF" {
		t.Fatalf("v1 row exec = %v", *execs)
	}
}

// M79c (#1706): the split-cycle chord is USB HID 'v' (0x19), like every
// other ctrl-shift chord in the frozen table.
func TestHidUsageVMatchesRunner(t *testing.T) {
	resetSeatForTest(t)
	if hidUsageV != 0x19 {
		t.Fatalf("hidUsageV = %#x want 0x19 (USB HID 'v')", hidUsageV)
	}
}

// rectCall is one wmctlSetRect proposal the seat made.
type rectCall struct {
	id, x, y, w, h uint32
}

// rectRecorder swaps the slot-65 rect seam for a recorder (success), so the
// split/sash -> relayout path is observable off the guest. Same shape as
// hid_test.go's execRecorder.
func rectRecorder() (*[]rectCall, func()) {
	calls := &[]rectCall{}
	prev := wmctlSetRect
	wmctlSetRect = func(id, x, y, w, h uint32) int64 {
		*calls = append(*calls, rectCall{id, x, y, w, h})
		return 0
	}
	return calls, func() { wmctlSetRect = prev }
}

// saveSeatState snapshots the globals a pointer/chord test can disturb.
// tabs rides by value (fixed arrays); launch rides whole-struct, the
// existing hid_test.go pattern.
func saveSeatState() func() {
	ts, pl := tabs, launch
	sp, sn, sc := spaces, spaceN, spaceCur
	pb, cd, rd, rh, sd := prevPtrButtons, contentDown, railDragFrom, railHover, sashDragging
	rc, gh := railCloseHover, godButtonHover
	mg := menuGesture
	bp, mp := buttonPixels, menuPixels
	pp := powerPixels
	pm, ps, ph := powerMenuOpen, powerSink, powerBtnHover
	sf := seatFonts
	kf := kernelFocusID
	return func() {
		tabs, launch = ts, pl
		spaces, spaceN, spaceCur = sp, sn, sc
		prevPtrButtons, contentDown, railDragFrom, railHover, sashDragging = pb, cd, rd, rh, sd
		railCloseHover, godButtonHover = rc, gh
		menuGesture = mg
		buttonPixels, menuPixels = bp, mp
		powerPixels = pp
		powerMenuOpen, powerSink, powerBtnHover = pm, ps, ph
		seatFonts = sf
		kernelFocusID = kf
	}
}

func ptrEvent(x, y uint32, buttons uint8) vi.Event {
	return vi.Event{Kind: vi.EvWmPointer, Arg0: x | y<<16, Flags: uint16(buttons)}
}

func openTwoTabs(t *testing.T) {
	t.Helper()
	tabs = TabStrip{}
	if !tabs.OpenTab(3, "Calc") || !tabs.OpenTab(4, "Edit") {
		t.Fatal("OpenTab")
	}
}

// M79c (#1706): ctrl-shift-v cycles none -> V -> H -> none through the same
// apply* paths the choreography uses, so the markers and dumps are shapes
// the gates already pin. Fewer than two tabs proposes no rects — the M216c
// notice toast is the refusal's face, not a layout change.
func TestSplitCycleChord(t *testing.T) {
	resetSeatForTest(t)
	defer saveSeatState()()
	resetNotify(t)
	resetRefusal(t)
	if !tabs.OpenTab(3, "Calc") {
		t.Fatal("OpenTab")
	}
	calls, restore := rectRecorder()
	defer restore()
	chord := func() {
		handleWmKey(vi.Event{Kind: vi.EvWmKey, Flags: vi.ModCtrl | vi.ModShift, Arg0: uint32(hidUsageV)})
	}
	launch.open = false
	chord()
	if tabs.Split() != SplitNone || len(*calls) != 0 {
		t.Fatalf("one tab: split=%s rects=%d (must propose nothing)", tabs.Split(), len(*calls))
	}
	if n := notifyCount(); n != 1 || notifyQueue[0].text != noticeSplitOneTab {
		t.Fatalf("one-tab refusal notice: %+v", notifyQueue)
	}
	if !tabs.OpenTab(4, "Edit") {
		t.Fatal("OpenTab")
	}
	chord()
	if tabs.Split() != SplitVert {
		t.Fatalf("first chord: split=%s want v", tabs.Split())
	}
	// The right pane moves off-origin, so applyRect's two-step
	// (shrink-at-origin, then move) proposes 4 rects, not 2.
	if len(*calls) != 4 {
		t.Fatalf("split v must propose 4 rects, got %d: %+v", len(*calls), *calls)
	}
	if (*calls)[0] != (rectCall{3, 0, 0, 640, 670}) ||
		(*calls)[1] != (rectCall{3, 0, 22, 640, 670}) ||
		(*calls)[2] != (rectCall{4, 0, 0, 640, 670}) ||
		(*calls)[3] != (rectCall{4, 640, 22, 640, 670}) {
		t.Fatalf("split v rects = %+v", *calls)
	}
	chord()
	if tabs.Split() != SplitHoriz {
		t.Fatalf("second chord: split=%s want h", tabs.Split())
	}
	if len(*calls) != 8 {
		t.Fatalf("split h must propose 4 more rects, got %d: %+v", len(*calls), *calls)
	}
	if (*calls)[4] != (rectCall{3, 0, 0, 1280, 335}) ||
		(*calls)[5] != (rectCall{3, 0, 22, 1280, 335}) ||
		(*calls)[6] != (rectCall{4, 0, 0, 1280, 335}) ||
		(*calls)[7] != (rectCall{4, 0, 357, 1280, 335}) {
		t.Fatalf("split h rects = %+v", *calls)
	}
	chord()
	if tabs.Split() != SplitNone {
		t.Fatalf("third chord: split=%s want none", tabs.Split())
	}
}

// M79c (#1706): the pointer path end to end on the host — a down on the
// divider arms the sash (no rail drag, no focus change, no content), motion
// while armed stays swallowed, and the release commits the clamped divider
// through the rect seam.
func TestSashDragPointerPath(t *testing.T) {
	resetSeatForTest(t)
	defer saveSeatState()()
	openTwoTabs(t)
	launch.open = false
	prevPtrButtons = 0
	calls, restore := rectRecorder()
	defer restore()
	if !applySplit(SplitVert) {
		t.Fatal("applySplit v")
	}
	*calls = (*calls)[:0]
	// Down on the divider (midpoint x=640, y=100: below the rail, clear of
	// the bottom chrome) arms the sash and consumes the press.
	handleWmPointer(ptrEvent(640, 100, hidBtnLeft))
	if !sashDragging {
		t.Fatal("divider down must arm sashDragging")
	}
	if contentDown {
		t.Fatal("sash down must not forward content")
	}
	if railDragFrom != -1 {
		t.Fatal("sash down must not arm a rail drag")
	}
	// Held-button motion is an in-progress resize, not content: swallowed,
	// and the divider does not move before the release edge.
	handleWmPointer(ptrEvent(700, 100, hidBtnLeft))
	if !sashDragging || contentDown {
		t.Fatal("armed motion must stay armed and content-free")
	}
	if tabs.tree[0].sash != 0 {
		t.Fatal("motion must not move the divider (release-edge commit only)")
	}
	// Release at x=800 commits: the gutter pair goes out and the sash sticks.
	handleWmPointer(ptrEvent(800, 100, 0))
	if sashDragging {
		t.Fatal("release must disarm")
	}
	if tabs.tree[0].sash != 800 {
		t.Fatalf("sash = %d want 800", tabs.tree[0].sash)
	}
	// Left pane at the origin: 1 call. Right pane off-origin: the
	// two-step shrink-then-move, 2 calls.
	if len(*calls) != 4 {
		t.Fatalf("sash commit must propose 4 rects, got %d: %+v", len(*calls), *calls)
	}
	if (*calls)[0] != (rectCall{3, 0, 0, 797, 670}) ||
		(*calls)[1] != (rectCall{3, 0, 22, 797, 670}) ||
		(*calls)[2] != (rectCall{4, 0, 0, 477, 670}) ||
		(*calls)[3] != (rectCall{4, 803, 22, 477, 670}) {
		t.Fatalf("sash rects = %+v", *calls)
	}
	if contentDown {
		t.Fatal("sash release must not leave a content latch")
	}
}

// M79c (#1706): a release on the armed position is the press-on-the-divider
// release — an honest no-op: no syscalls, no state change.
func TestSashReleaseOnArmedPositionIsNoop(t *testing.T) {
	resetSeatForTest(t)
	defer saveSeatState()()
	openTwoTabs(t)
	launch.open = false
	prevPtrButtons = 0
	calls, restore := rectRecorder()
	defer restore()
	if !applySplit(SplitVert) {
		t.Fatal("applySplit v")
	}
	*calls = (*calls)[:0]
	handleWmPointer(ptrEvent(640, 100, hidBtnLeft))
	if !sashDragging {
		t.Fatal("divider down must arm")
	}
	handleWmPointer(ptrEvent(640, 100, 0))
	if sashDragging || tabs.tree[0].sash != 0 {
		t.Fatal("same-position release must disarm without storing")
	}
	if len(*calls) != 0 {
		t.Fatalf("no-op release proposed %d rects", len(*calls))
	}
}

// M79c (#1706): a reorder while split re-proposes both pane rects, so the
// panes follow the tabs instead of silently swapping which app is left.
// Unsplit reorders propose nothing.
func TestRailReorderReappliesWhileSplit(t *testing.T) {
	resetSeatForTest(t)
	defer saveSeatState()()
	openTwoTabs(t)
	calls, restore := rectRecorder()
	defer restore()
	if !applySplit(SplitVert) {
		t.Fatal("applySplit v")
	}
	*calls = (*calls)[:0]
	if !applyRailReorder(0, 1) {
		t.Fatal("applyRailReorder")
	}
	if tabs.At(0).ID != 4 || tabs.At(1).ID != 3 {
		t.Fatalf("order = %d,%d want 4,3", tabs.At(0).ID, tabs.At(1).ID)
	}
	// Reordered panes follow the tabs (4 left, 3 right); the right pane's
	// off-origin move is the two-step, so 3 proposals.
	if len(*calls) != 4 {
		t.Fatalf("split reorder must re-propose 4 rects, got %d: %+v", len(*calls), *calls)
	}
	if (*calls)[0] != (rectCall{4, 0, 0, 640, 670}) ||
		(*calls)[1] != (rectCall{4, 0, 22, 640, 670}) ||
		(*calls)[2] != (rectCall{3, 0, 0, 640, 670}) ||
		(*calls)[3] != (rectCall{3, 640, 22, 640, 670}) {
		t.Fatalf("reordered pane rects = %+v", *calls)
	}
	if !tabs.Unsplit() {
		t.Fatal("Unsplit")
	}
	*calls = (*calls)[:0]
	if !applyRailReorder(0, 1) {
		t.Fatal("applyRailReorder unsplit")
	}
	if len(*calls) != 0 {
		t.Fatalf("unsplit reorder proposed %d rects", len(*calls))
	}
}

// M79k (#1720): a press on a toast is CHROME. It dismisses the toast and
// focuses its sender, and it is consumed there — no rail drag armed, no
// start-surface summon, and no content forward on the press or the release
// (a stray content drag inside a hosted pane would outlive the toast).
//
// The focus leg needs the kernel's taskbar seam, which is hardwired -ENOSYS
// on the host, so the two halves are asserted separately and honestly: the
// DISMISS is unconditional and observable here, and the focus leg is the
// focusHosted helper every other focus path (alt-tab, rail click) already
// runs. The class-B gate proves the focus lands on the guest.
func TestHandleWmPointerPressOnToastIsChrome(t *testing.T) {
	resetSeatForTest(t)
	defer saveSeatState()()
	resetNotify(t)
	saved := tabs
	savedHosted := hostedApp
	savedBtn := prevPtrButtons
	savedDrag := railDragFrom
	savedHover := railHover
	savedSash := sashDragging
	savedContent := contentDown
	savedLaunch := launch
	defer func() {
		tabs = saved
		hostedApp = savedHosted
		prevPtrButtons = savedBtn
		railDragFrom = savedDrag
		railHover = savedHover
		sashDragging = savedSash
		contentDown = savedContent
		launch = savedLaunch
	}()
	hostedApp = 0
	prevPtrButtons = 0
	railDragFrom = -1
	railHover = -1
	sashDragging = false
	contentDown = false
	launch = launcherState{}
	if !tabs.OpenTab(4, "files") {
		t.Fatal("OpenTab")
	}
	if _, ok, _ := notifyPush(4, "copied KNOWN.TXT", 0); !ok {
		t.Fatal("push refused")
	}

	x, y, pw, ph := notifyRect(vi.ScanoutWidth, vi.ScanoutHeight, 0, 1)
	at := uint32(x+pw/2) | uint32(y+ph/2)<<16
	handleWmPointer(vi.Event{Kind: vi.EvWmPointer, Arg0: at, Flags: uint16(hidBtnLeft)})
	if notifyCount() != 0 {
		t.Fatalf("a press on a toast left %d in the strip", notifyCount())
	}
	if railDragFrom != -1 {
		t.Fatalf("a toast press armed the rail drag (from=%d)", railDragFrom)
	}
	if contentDown {
		t.Fatal("a toast press set contentDown: the release would forward to the kernel as terminal content")
	}
	if launch.open {
		t.Fatal("a toast press opened the launcher")
	}
	if sashDragging {
		t.Fatal("a toast press armed the sash")
	}
	// The matching release forwards nothing: the press never set
	// contentDown, so the release is a no-op.
	handleWmPointer(vi.Event{Kind: vi.EvWmPointer, Arg0: at, Flags: 0})
	if contentDown {
		t.Fatal("the release after a toast press set contentDown")
	}
	if prevPtrButtons != 0 {
		t.Fatalf("up must clear prevPtrButtons, got %#x", prevPtrButtons)
	}

	// A press ONE PIXEL outside the toast is not chrome: it falls through
	// to the content path, which is what the boundary test in
	// notify_test.go pins from the other side.
	notifyPush(4, "copied KNOWN.TXT", 0)
	_, y, _, _ = notifyRect(vi.ScanoutWidth, vi.ScanoutHeight, 0, 1)
	below := uint32(x+pw/2) | uint32(y+ph+2)<<16
	contentDown = false
	handleWmPointer(vi.Event{Kind: vi.EvWmPointer, Arg0: below, Flags: uint16(hidBtnLeft)})
	if !contentDown {
		t.Fatal("a press just below the toast was swallowed as chrome")
	}
	if notifyCount() != 1 {
		t.Fatal("a press below the toast dismissed it")
	}
	contentDown = false
}

// TestToastHitPrecedesTheLauncher is the paint-order/hit-order agreement: the
// strip is painted LAST, so a press on a toast has to be found FIRST. The
// launcher's own block returns early for every button, which meant a press on
// a toast that fired while the launcher was open never reached the toast at
// all — it closed the launcher under a toast the user could plainly see. With
// the #2054 left-edge strip the rects genuinely overlap (toast x<216 is inside
// the strip's x<launchW), so the press below is not just order-pinned, it is a
// real overlapping rect the order decides.
func TestToastHitPrecedesTheLauncher(t *testing.T) {
	resetSeatForTest(t)
	defer saveSeatState()()
	resetNotify(t)
	saved := tabs
	savedLaunch := launch
	savedBtn := prevPtrButtons
	defer func() {
		tabs = saved
		launch = savedLaunch
		prevPtrButtons = savedBtn
	}()
	prevPtrButtons = 0
	launch = launcherState{}
	launch.open = true
	launch.filtered = []int{0, 1}
	if !tabs.OpenTab(4, "files") {
		t.Fatal("OpenTab")
	}
	if _, ok, _ := notifyPush(4, "copied KNOWN.TXT", 0); !ok {
		t.Fatal("push refused")
	}

	x, y, pw, ph := notifyRect(vi.ScanoutWidth, vi.ScanoutHeight, 0, 1)
	handleWmPointer(vi.Event{Kind: vi.EvWmPointer,
		Arg0:  uint32(x+pw/2) | uint32(y+ph/2)<<16,
		Flags: uint16(hidBtnLeft)})
	if notifyCount() != 0 {
		t.Fatalf("a press on a toast left %d in the strip while the launcher was open", notifyCount())
	}
	if !launch.open {
		t.Fatal("a press on a toast closed the launcher: the launcher's early return shadowed the strip")
	}

	// A press that is NOT on a toast still belongs to the launcher, exactly
	// as before: on the empty desktop past the strip's right edge it
	// dismisses it. The point is past launchW — inside the strip it would
	// be panel chrome, not an outside click.
	handleWmPointer(vi.Event{Kind: vi.EvWmPointer, Arg0: uint32(x+pw/2) | uint32(y+ph/2)<<16, Flags: 0})
	handleWmPointer(vi.Event{Kind: vi.EvWmPointer,
		Arg0:  uint32(launchW+136) | uint32(y+ph+2)<<16,
		Flags: uint16(hidBtnLeft)})
	if launch.open {
		t.Fatal("a press on the desktop past the strip no longer reaches the launcher")
	}
}

// M82c (#1770): the local usage constants and the registry cannot drift.
// Every named chord's row must carry the number the runner and the kernel
// assume, and the launcher's modal keys must match the registry's usages.
func TestHidUsagesMatchRegistry(t *testing.T) {
	resetSeatForTest(t)
	rowUsage := func(action string) uint8 {
		for _, r := range chords.Global.SeatRows() {
			if r.Action == action {
				return r.Chord.Usage
			}
		}
		t.Fatalf("no seat row for action %q", action)
		return 0
	}
	for action, usage := range map[string]uint8{
		"pin": hidUsageN, "palette": hidUsageP,
		"reopen": hidUsageT, "duplicate": hidUsageD,
		"snapshot-bundle": hidUsageS,
		"freeze-badge":    hidUsageF, "split-cycle": hidUsageV,
		"nav-back": hidUsageLeftBracket, "nav-forward": hidUsageRightBracket,
		"undo": hidUsageZ, "clip-menu": hidUsageI,
	} {
		if rowUsage(action) != usage {
			t.Errorf("registry action %q usage drifted from the local constant %#x", action, usage)
		}
	}
	if chords.UsageSpace != hidUsageSpace || chords.UsageEnter != hidUsageEnter ||
		chords.UsageEscape != hidUsageEscape || chords.UsageBksp != hidUsageBksp {
		t.Fatal("launcher modal usages drifted from the registry")
	}
}

// M82c (#1770): the dispatch IS the registry walk, so a chord the table
// carries must reach its action through handleWmKey — ctrl-space (closed
// launcher) opens the launcher from the table's "launcher" row.
func TestLauncherSummonDispatchesFromRegistry(t *testing.T) {
	resetSeatForTest(t)
	defer saveSeatState()()
	stubLauncherWindows(t)
	savedLaunch := launch
	defer func() { launch = savedLaunch }()
	launch = launcherState{}
	handleWmKey(vi.Event{Kind: vi.EvWmKey, Flags: vi.ModCtrl, Arg0: uint32(hidUsageSpace)})
	if !launch.open {
		t.Fatal("ctrl-space (registry row 'launcher') did not open the launcher")
	}
	// Plain Enter on a POPULATED strip is not the start surface row's
	// business: the row matches, the action honestly no-ops.
	launch = launcherState{}
	savedTabs := tabs
	defer func() { tabs = savedTabs }()
	tabs = TabStrip{}
	if !tabs.OpenTab(7, "Calc") {
		t.Fatal("OpenTab")
	}
	handleWmKey(vi.Event{Kind: vi.EvWmKey, Flags: 0, Arg0: uint32(hidUsageEnter)})
	if launch.open {
		t.Fatal("enter with a populated strip must not open the launcher")
	}
	// ...and on an EMPTY strip it is the start surface.
	tabs = TabStrip{}
	handleWmKey(vi.Event{Kind: vi.EvWmKey, Flags: 0, Arg0: uint32(hidUsageEnter)})
	if !launch.open {
		t.Fatal("enter on an empty strip (registry row 'start-surface') did not open the launcher")
	}
}

// M82c (#1770): the fixture attempt's verdict. With the trigger file
// present, the checker is fed the deliberately conflicting fixture and
// refuses it with the full named error; without the trigger, nothing is
// attempted. The prologue's printed lines are run 08's serial asserts —
// the host test owns the verdict, the gate owns the guest evidence.
func TestChordFixtureAttempt(t *testing.T) {
	resetSeatForTest(t)
	if err := chords.Global.Validate(); err != nil {
		t.Fatalf("shipped table must validate (the prologue is fail-closed): %v", err)
	}
	savedOpen := openFile
	defer func() { openFile = savedOpen }()

	// No trigger file: nothing attempted, nothing refused.
	openFile = func(path string, flags uint32) (int64, int64) { return -1, -1 }
	attempted, err := chordFixtureAttempt()
	if attempted || err != nil {
		t.Fatalf("without the trigger nothing must be attempted, got (%v, %v)", attempted, err)
	}

	// Trigger present: the refusal is the checker's named sentence.
	openFile = func(path string, flags uint32) (int64, int64) { return 4, 4 }
	attempted, err = chordFixtureAttempt()
	if !attempted {
		t.Fatal("the trigger file must arm the fixture attempt")
	}
	if !errors.Is(err, chords.ErrChordConflict) {
		t.Fatalf("fixture must be refused with ErrChordConflict, got: %v", err)
	}
	want := "chord conflict: ctrl+shift+p at seat owned by seat and FIXTURE.ELF"
	if err == nil || err.Error() != want {
		t.Fatalf("refusal:\n got: %v\nwant: %s", err, want)
	}
}

// M82c (#1770): the summary line's counts are internally consistent —
// every row lands in exactly one owner class and the seat class matches
// the dispatch surface the tests pin.
func TestChordSummaryCounts(t *testing.T) {
	resetSeatForTest(t)
	var kernel, seat, app int
	for _, r := range chords.Global {
		switch {
		case r.Scope == chords.ScopeKernelTerminal:
			kernel++
		case r.Scope == chords.ScopeSeat:
			seat++
		default:
			app++
		}
	}
	got := chordSummary(len(chords.Global), seat, kernel, app)
	// M132a (#2752): n=59→66, seat=29→36 — the wave's seven reserved seat
	// rows (R4–R6) landed ahead of their handlers.
	// M190a (#3236): n=66→67, seat=36→37 — the clip-menu summon row.
	// M190b (#3237): n=67→69, seat=37→39 — the shot-full/shot-window pair.
	// M190e (#3240): n=69→70, seat=39→40 — the lock chord.
	// M191a (#3242): n=70→71, app=18→19 — GOTERM's scrollback-find row.
	// #3701: n=72→76, app=20→24 — GOCALC's four radix-row chords.
	// M216d (#3943): n=76→82, seat=40→46 — the sash-nudge quartet and
	// the move-to-space pair.
	// M245c (#4276): n=82→85, seat=46→49 — the notify-center, power-menu
	// and watchdog keyboard entries.
	want := "gotabwm: chords n=85 seat=49 kernel=12 app=24"
	if got != want {
		t.Fatalf("chordSummary = %q want %q", got, want)
	}
}

// M132a (#2752): the card's swallow check, answered. OBSERVED: the seat's
// dispatch is the registry walk into runSeatAction, and an action with no
// case is an honest no-op — no exec, no focus move, no strip mutation.
// Kind-21 WM_KEY is a fan-out to the seat, never the delivery path: the
// focused app's kind-1 KEY_DOWN arrives per ADR 0009 whatever the seat
// does. A reserved chord therefore FORWARDS — the row claims the spelling
// without eating the keystroke — so R4–R6 land in the table now and
// M137a/M137c landed their handlers: the pane-focus rows stay no-ops on
// a split-free strip, space-prev clamps at the first space, space-next
// creates + switches to space "2" (seat-local — never an exec), and
// summon-emoji execs GOEMOJI.ELF by name. The registry pins stay; the
// state assertions now name the implemented behavior.
func TestReservedChordsForwardAsNoOps(t *testing.T) {
	resetSeatForTest(t)
	defer saveSeatState()()
	stubLauncherWindows(t)
	savedTabs := tabs
	defer func() { tabs = savedTabs }()
	resetSpaces()
	if !tabs.OpenTab(3, "A") || !tabs.OpenTab(4, "B") {
		t.Fatal("OpenTab")
	}
	if !tabs.FocusTab(4) {
		t.Fatal("FocusTab")
	}
	execs, restoreExec := execRecorder()
	defer restoreExec()
	indices, restoreFocus := focusIndexRecorder()
	defer restoreFocus()

	reserved := []struct {
		flags  uint16
		usage  uint8
		action string
	}{
		{vi.ModCtrl | vi.ModAlt, chords.UsageLeft, "pane-focus-left"},
		{vi.ModCtrl | vi.ModAlt, chords.UsageRight, "pane-focus-right"},
		{vi.ModCtrl | vi.ModAlt, chords.UsageUp, "pane-focus-up"},
		{vi.ModCtrl | vi.ModAlt, chords.UsageDown, "pane-focus-down"},
		{vi.ModCtrl | vi.ModAlt, chords.UsagePageUp, "space-prev"},
		{vi.ModCtrl | vi.ModAlt, chords.UsagePageDown, "space-next"},
		{vi.ModCtrl | vi.ModShift, chords.UsageE, "summon-emoji"},
	}
	for _, r := range reserved {
		e := vi.Event{Kind: vi.EvWmKey, Flags: r.flags, Arg0: uint32(r.usage)}
		if c := chordEvent(e); seatChords[c] != r.action {
			t.Fatalf("seatChords[%s] = %q want %q — the row IS the reservation", c, seatChords[c], r.action)
		}
		handleWmKey(e)
	}
	// The only chord that may reach exec is summon-emoji — by name,
	// exactly once.
	if len(*execs) != 1 || (*execs)[0] != "GOEMOJI.ELF" {
		t.Fatalf("summon-emoji must exec GOEMOJI.ELF once: %v", *execs)
	}
	if len(*indices) != 0 {
		t.Fatalf("reserved chords moved rail focus: %v", *indices)
	}
	if launch.open {
		t.Fatal("a reserved chord opened the launcher")
	}
	// space-next created + switched: the two seeded tabs sit dormant on
	// space "1"; the live strip is the new empty space "2".
	if spaceN != 2 || spaceCur != 1 || spaces[1].Name != "2" {
		t.Fatalf("space-next: spaceN=%d spaceCur=%d name=%q", spaceN, spaceCur, spaces[1].Name)
	}
	if tabs.Count() != 0 {
		t.Fatalf("space-next must land on an empty strip: %d tabs", tabs.Count())
	}
	if spaces[0].Strip.Count() != 2 {
		t.Fatalf("the parked strip lost tabs: %d", spaces[0].Strip.Count())
	}
}

func TestGodMenuGestureNeverForwardsContent(t *testing.T) {
	resetSeatForTest(t)
	defer saveSeatState()()
	stubLauncherWindows(t)
	resetNotify(t)
	oldPtr, oldExec := forwardContentPointer, execApp
	defer func() { forwardContentPointer, execApp = oldPtr, oldExec }()
	forwards := 0
	forwardContentPointer = func(uint32, uint32, uint8, uint8) int64 {
		forwards++
		return 0
	}
	execApp = func(string, ...string) (int64, error) { return 42, nil }
	tabs = TabStrip{}
	tabs.OpenTab(3, "Edit")
	tabs.OpenTab(4, "Terminal")
	for _, action := range []string{"launch", "dismiss", "header"} {
		launch = launcherState{}
		prevPtrButtons, menuGesture = 0, false
		railDragFrom, contentDown, sashDragging = -1, false, false
		x, y, w, h := godMenuRect(vi.ScanoutWidth, vi.ScanoutHeight)
		handleWmPointer(ptrEvent(uint32(x+w/2), uint32(y+h/2), hidBtnLeft))
		handleWmPointer(ptrEvent(800, 400, hidBtnLeft))
		handleWmPointer(ptrEvent(800, 400, 0))
		if !launch.open {
			t.Fatal("button must open with tabs")
		}
		paintLauncher(launcherScan(), vi.ScanoutWidth, vi.ScanoutHeight)
		px, py := uint32(launchX+20), uint32(launchY+launchHdr+2)
		switch action {
		case "dismiss":
			px, py = 800, 650
		case "header":
			py = launchY + launchHdr - 1
		}
		handleWmPointer(ptrEvent(px, py, hidBtnLeft))
		handleWmPointer(ptrEvent(960, 10, hidBtnLeft)) // not a rail drag
		handleWmPointer(ptrEvent(800, 400, hidBtnLeft))
		handleWmPointer(ptrEvent(800, 400, 0))
		if forwards != 0 || contentDown || railDragFrom != -1 || menuGesture {
			t.Fatalf("%s gesture escaped: forwards=%d content=%v drag=%d latch=%v",
				action, forwards, contentDown, railDragFrom, menuGesture)
		}
		if tabs.At(0).ID != 3 || tabs.At(1).ID != 4 {
			t.Fatal("menu gesture reordered the rail")
		}
		if (action == "header") != launch.open {
			t.Fatalf("%s open=%v", action, launch.open)
		}
	}
}

// #2896: the kernel stamps each kind-19 sample with the modifier byte held
// at ITS decode (arg1); the seat's whole job on the content forward is to
// echo it back uninterpreted so the kernel judges the press on capture-time
// — not drain-time — modifiers.
func TestContentForwardEchoesModifierStamp(t *testing.T) {
	resetSeatForTest(t)
	defer saveSeatState()()
	resetNotify(t)
	oldPtr := forwardContentPointer
	defer func() { forwardContentPointer = oldPtr }()
	type sample struct {
		x, y uint32
		b, m uint8
	}
	var got []sample
	forwardContentPointer = func(x, y uint32, b, m uint8) int64 {
		got = append(got, sample{x, y, b, m})
		return 0
	}
	tabs = TabStrip{}
	if !tabs.OpenTab(4, "Edit") {
		t.Fatal("OpenTab")
	}
	prevPtrButtons, contentDown, railDragFrom = 0, false, -1
	launch = launcherState{}

	// A press captured with Shift held (arg1 = 0x22 — the HID L/R-shift
	// bits the kernel stamps) forwards the stamp untouched, and the
	// unmodified release forwards zero.
	press := ptrEvent(400, 300, hidBtnLeft)
	press.Arg1 = 0x22
	handleWmPointer(press)
	handleWmPointer(ptrEvent(400, 300, 0))

	want := []sample{{400, 300, hidBtnLeft, 0x22}, {400, 300, 0, 0}}
	if fmt.Sprint(got) != fmt.Sprint(want) {
		t.Fatalf("forwarded samples %v want %v", got, want)
	}
}

// M121e (#2568): the undo chord's seat-side routing — a strip-focused
// press is the seat's own undo (the reopen LIFO, one exec), a focused
// live tab's press ROUTES to the tab's own binding (no exec, no pop —
// the revert is the app's business), and a session placeholder is an
// honest no-op. The route marker is gate-pinned; the host test owns the
// state consequences.
func TestHandleWmKeyUndoChordDispatches(t *testing.T) {
	resetSeatForTest(t)
	defer saveSeatState()()
	resetNotify(t)
	resetRefusal(t)
	saved := tabs
	defer func() { tabs = saved }()

	// Strip focus: the seat's own undo pops the reopen LIFO.
	if !tabs.openTab(3, "Calc", "GOCALC.ELF") || !tabs.CloseTab(3) {
		t.Fatal("seed the reopen ring")
	}
	execs, restore := execRecorder()
	defer restore()
	handleWmKey(vi.Event{Kind: vi.EvWmKey, Flags: vi.ModCtrl, Arg0: uint32(hidUsageZ)})
	if len(*execs) != 1 || (*execs)[0] != "GOCALC.ELF" {
		t.Fatalf("strip-focused ctrl-z must reopen the last closed tab, got %v", *execs)
	}
	// Drained ring: an honest no-op, not a second exec.
	handleWmKey(vi.Event{Kind: vi.EvWmKey, Flags: vi.ModCtrl, Arg0: uint32(hidUsageZ)})
	if len(*execs) != 1 {
		t.Fatalf("empty ring must not exec again: %v", *execs)
	}

	// Focused live tab: the chord routes — nothing execs, nothing pops.
	tabs = TabStrip{}
	if !tabs.OpenTab(4, "Edit") || !tabs.FocusTab(4) {
		t.Fatal("OpenTab/FocusTab")
	}
	handleWmKey(vi.Event{Kind: vi.EvWmKey, Flags: vi.ModCtrl, Arg0: uint32(hidUsageZ)})
	if len(*execs) != 1 {
		t.Fatalf("a focused tab's ctrl-z must not exec: %v", *execs)
	}

	// A focused session placeholder is not a live client: silent no-op.
	tabs = TabStrip{}
	if !tabs.OpenTab(sessionIDBase+1, "Ghost") || !tabs.FocusTab(sessionIDBase+1) {
		t.Fatal("placeholder OpenTab/FocusTab")
	}
	handleWmKey(vi.Event{Kind: vi.EvWmKey, Flags: vi.ModCtrl, Arg0: uint32(hidUsageZ)})
	if len(*execs) != 1 {
		t.Fatalf("a placeholder's ctrl-z must not exec: %v", *execs)
	}
}

// #3126: the routed undo must repair a desynced delivery route. The kernel
// pushes an app's KEY_DOWN to ITS focused owner — a `dui focus` steal or a
// chrome open that outran the seat's raise leaves kernel focus off the tab
// the seat routes to, and the decode-side press lands nowhere. The kind-20
// mirror is the seat's only truth for kernel focus; on desync the route
// re-raises the tab and echoes the press through the content-key seam, so
// `undo id=` stays the route the app actually answers.
func TestApplyUndoRepairsKernelFocusDesync(t *testing.T) {
	resetSeatForTest(t)
	defer saveSeatState()()
	saved := tabs
	defer func() { tabs = saved }()
	prevRaise, prevKey := focusRaise, forwardContentKey
	defer func() { focusRaise, forwardContentKey = prevRaise, prevKey }()

	var raises []uint32
	var keys [][2]uint16
	focusRaise = func(id uint32) int64 {
		raises = append(raises, id)
		return 0
	}
	forwardContentKey = func(usage uint8, flags uint16) int64 {
		keys = append(keys, [2]uint16{uint16(usage), flags})
		return 0
	}

	tabs = TabStrip{}
	if !tabs.OpenTab(3, "Edit") || !tabs.FocusTab(3) {
		t.Fatal("OpenTab/FocusTab")
	}

	// The synced route: mirror says kernel focus is already the tab — no
	// raise, no echo (the decode-side delivery did its half).
	kernelFocusID = 3
	handleWmKey(vi.Event{Kind: vi.EvWmKey, Flags: vi.ModCtrl, Arg0: uint32(hidUsageZ)})
	if len(raises) != 0 || len(keys) != 0 {
		t.Fatalf("synced route must not repair: raises=%v keys=%v", raises, keys)
	}

	// The desync: focus() stole kernel focus to a non-user window — the
	// blur mirror cleared the tracked id, no user window claims it.
	noteKernelFocus(vi.Event{Kind: vi.EvWmWindow, Flags: 3 | (0 << 9)})
	if kernelFocusID != 0 {
		t.Fatalf("blur mirror must clear the tracked focus, got %d", kernelFocusID)
	}
	handleWmKey(vi.Event{Kind: vi.EvWmKey, Flags: vi.ModCtrl, Arg0: uint32(hidUsageZ)})
	if len(raises) != 1 || raises[0] != 3 {
		t.Fatalf("desynced route must re-raise the tab: %v", raises)
	}
	if len(keys) != 1 || keys[0][0] != uint16(hidUsageZ) || keys[0][1] != vi.ModCtrl {
		t.Fatalf("desynced route must echo ctrl-z: %v", keys)
	}
	if kernelFocusID != 3 {
		t.Fatalf("repaired focus must track the raise, got %d", kernelFocusID)
	}

	// A foreign user window holding kernel focus is the same desync —
	// mirror(focused) names the holder, the route still repairs to the tab.
	kernelFocusID = 9
	handleWmKey(vi.Event{Kind: vi.EvWmKey, Flags: vi.ModCtrl, Arg0: uint32(hidUsageZ)})
	if len(raises) != 2 || raises[1] != 3 || len(keys) != 2 {
		t.Fatalf("foreign-held focus must repair too: raises=%v keys=%v", raises, keys)
	}
}

// #2703: the demo-mode cycle-focus chord parks on decode and applies only
// after the focused app goes quiet on both legs the seat can measure —
// the input window (lastInputTick) and the app's scheduler work
// (cpu_ticks flat). Live mode and a sub-two-tab strip never park.
func TestFocusCycleParkAndRelease(t *testing.T) {
	resetSeatForTest(t)
	savedTabs, savedDemo := tabs, demoMode
	savedInput, savedSeat := lastInputTick, seatTick
	savedPending := cyclePending
	defer func() {
		tabs, demoMode = savedTabs, savedDemo
		lastInputTick, seatTick = savedInput, savedSeat
		cyclePending = savedPending
	}()
	indices, restore := focusIndexRecorder()
	defer restore()
	cpu := uint64(100)
	var haveProbe bool
	savedProbe := focusedCpuTicks
	focusedCpuTicks = func(uint32) (uint64, bool) { return cpu, haveProbe }
	defer func() { focusedCpuTicks = savedProbe }()

	open2 := func() {
		tabs = TabStrip{}
		if !tabs.OpenTab(3, "A") || !tabs.OpenTab(4, "B") || !tabs.FocusTab(3) {
			t.Fatal("two-tab strip")
		}
	}

	// Live mode: the chord applies on decode, never parks.
	demoMode, cyclePending = false, false
	open2()
	if armFocusCycle(false) || cyclePending {
		t.Fatal("live mode must not park the cycle")
	}

	// Demo mode under two tabs: the chord is a no-op press, not a park.
	demoMode = true
	tabs = TabStrip{}
	if !tabs.OpenTab(3, "A") {
		t.Fatal("OpenTab")
	}
	if armFocusCycle(false) || cyclePending {
		t.Fatal("a single-tab strip must not park the cycle")
	}

	// Demo mode with a real cycle: parked, not applied, until BOTH quiet
	// legs hold for the window.
	seatTick = 10
	open2()
	if !armFocusCycle(false) || !cyclePending {
		t.Fatal("demo mode must park the cycle")
	}
	if len(*indices) != 0 {
		t.Fatalf("parked cycle applied early: %v", *indices)
	}
	// Input still churning (a sibling chord landed this tick): no release
	// even though the app probe is flat.
	haveProbe = true
	lastInputTick = 10
	releaseFocusCycle(11)
	if len(*indices) != 0 {
		t.Fatalf("cycle released inside the input window: %v", *indices)
	}
	// Input quiet but the app is still accruing ticks — each advance
	// restarts the flat streak.
	lastInputTick = 0
	for i, c := range []uint64{101, 102, 103} {
		cpu = c
		releaseFocusCycle(uint64(20 + i))
		if len(*indices) != 0 {
			t.Fatalf("cycle released while the app was busy: %v", *indices)
		}
	}
	// Flat streak + quiet input: the window counts flat samples, so the
	// release lands on the Kth flat read.
	for i := 0; i < focusCycleQuietTicks; i++ {
		releaseFocusCycle(uint64(30 + i))
	}
	if len(*indices) != 1 {
		t.Fatalf("quiet legs held for the window but no cycle applied: %v", *indices)
	}
	if cyclePending {
		t.Fatal("applied cycle must clear the park")
	}

	// A kernel with no v2 probe leaves the input window as the only leg.
	cyclePending, cycleCpuInit, cycleCpuQuiet = false, false, 0
	haveProbe = false
	open2()
	if !armFocusCycle(true) || !cyclePending {
		t.Fatal("demo mode must park the reverse cycle")
	}
	lastInputTick = 0
	for i := 0; i < focusCycleQuietTicks; i++ {
		releaseFocusCycle(uint64(40 + i))
	}
	if len(*indices) != 2 {
		t.Fatalf("no probe must degrade to the input window alone: %v", *indices)
	}

	// A persistently busy app cannot wedge the chord: the hold bound
	// applies the cycle anyway.
	cyclePending, cycleCpuInit, cycleCpuQuiet = false, false, 0
	haveProbe = true
	open2()
	seatTick = 50
	if !armFocusCycle(false) {
		t.Fatal("park for the bound")
	}
	lastInputTick = seatTick // input never quiets either
	for i := uint64(0); i < focusCycleHoldMax; i++ {
		cpu += 9
		releaseFocusCycle(seatTick + 1 + i)
	}
	if len(*indices) != 3 {
		t.Fatalf("the hold bound must still apply the cycle: %v", *indices)
	}
}

// TestFocusCycleQueuedActions is the go-wm-tabs run-04 regression: an
// action decoded while a cycle is parked must see the POST-cycle strip,
// so it queues behind the release — `alt-tab,ctrl-shift-f` freezes the
// tab the cycle moves to, never the one it left.
func TestFocusCycleQueuedActions(t *testing.T) {
	resetSeatForTest(t)
	savedTabs, savedDemo := tabs, demoMode
	savedInput, savedSeat := lastInputTick, seatTick
	savedPending, savedN := cyclePending, cycleQueueN
	defer func() {
		tabs, demoMode = savedTabs, savedDemo
		lastInputTick, seatTick = savedInput, savedSeat
		cyclePending, cycleQueueN = savedPending, savedN
	}()

	// focusByIndex's real body needs the wmctl seam, which has no host
	// return here — the stub records the apply and moves focus itself.
	prevFocus := focusByIndex
	focusByIndex = func(i int) bool {
		if i < 0 || i >= tabs.Count() {
			return false
		}
		return tabs.FocusTab(tabs.At(i).ID)
	}
	defer func() { focusByIndex = prevFocus }()

	demoMode = true
	seatTick = 10
	lastInputTick = 0
	tabs = TabStrip{}
	if !tabs.OpenTab(3, "A") || !tabs.OpenTab(4, "B") || !tabs.FocusTab(3) {
		t.Fatal("two-tab strip")
	}
	// Dispatch the burst exactly as the event drain does: the cycle parks,
	// the freeze queues behind it.
	runSeatAction("cycle-focus", chords.Chord{})
	if !cyclePending {
		t.Fatal("demo cycle must park")
	}
	runSeatAction("freeze-badge", chords.Chord{})
	if tabs.tabs[1].Frozen || tabs.tabs[0].Frozen {
		t.Fatal("queued action must not apply mid-park")
	}
	// The cycle releases at the bound (no probe in this fixture), applies,
	// then the queued freeze lands on the post-cycle focus.
	for i := uint64(0); i < focusCycleHoldMax && cyclePending; i++ {
		releaseFocusCycle(seatTick + 1 + i)
	}
	if cyclePending {
		t.Fatal("bound release")
	}
	if cycleQueueN != 0 {
		t.Fatalf("queue must drain at release: n=%d", cycleQueueN)
	}
	if !tabs.tabs[1].Frozen || tabs.tabs[0].Frozen {
		t.Fatalf("freeze must land on the post-cycle tab: %+v", tabs.tabs)
	}
}

// M216e (#3944): the kind-20 mirror's unsaved bit (flags bit 12) lands on
// the tab row through noteUnsavedMirror — set, replayed, released-mirror
// ignored, cleared — and the marker transition is SetUnsaved's own edge.
func TestNoteUnsavedMirror(t *testing.T) {
	resetSeatForTest(t)
	saved := tabs
	defer func() { tabs = saved }()
	if !tabs.OpenTab(3, "Edit") {
		t.Fatal("OpenTab")
	}
	mirror := func(flags uint16) {
		noteUnsavedMirror(vi.Event{Kind: vi.EvWmWindow, Flags: flags})
	}
	// A non-window event is ignored outright.
	noteUnsavedMirror(vi.Event{Kind: vi.EvCompositeTick, Flags: 3 | 1<<12})
	if tabs.At(0).Unsaved {
		t.Fatal("a tick set the unsaved bit")
	}
	mirror(3 | 1<<12)
	if !tabs.At(0).Unsaved {
		t.Fatal("bit-12 mirror did not mark the tab unsaved")
	}
	mirror(3 | 1<<12) // replay: same state, still set
	if !tabs.At(0).Unsaved {
		t.Fatal("replayed on-mirror cleared the bit")
	}
	// The released mirror belongs to the dying row — it must not clear
	// the bit the close path still has to read for its Reopen toast.
	mirror(3 | 1<<12 | 1<<13)
	if !tabs.At(0).Unsaved {
		t.Fatal("released mirror cleared the bit before the close read it")
	}
	mirror(3)
	if tabs.At(0).Unsaved {
		t.Fatal("bit-12 clear mirror did not clear the tab")
	}
	// An id with no row is a silent no-op, not a panic.
	mirror(9 | 1<<12)
}

func TestWheelForwardClientAreaAndSwallowChromeOverlays(t *testing.T) {
	resetSeatForTest(t)
	defer saveSeatState()()
	resetNotify(t)

	oldPtr, oldScroll := forwardContentPointer, forwardContentScroll
	defer func() {
		forwardContentPointer = oldPtr
		forwardContentScroll = oldScroll
	}()

	type scrollCall struct {
		x, y   uint32
		scroll uint16
		mods   uint8
	}
	var scrolls []scrollCall
	ptrCalls := 0
	forwardContentPointer = func(uint32, uint32, uint8, uint8) int64 {
		ptrCalls++
		return 0
	}
	forwardContentScroll = func(x, y uint32, scroll uint16, mods uint8) int64 {
		scrolls = append(scrolls, scrollCall{x, y, scroll, mods})
		return 0
	}

	wheelEvent := func(x, y uint32, scroll uint16, mods uint8) vi.Event {
		return vi.Event{
			Kind: vi.EvWmPointer,
			Arg0: x | (y << 16),
			Arg1: uint32(mods) | (uint32(scroll) << 16),
		}
	}

	// Empty strip (start surface): wheel is swallowed.
	handleWmPointer(wheelEvent(640, 360, 0x8001, 0))
	if len(scrolls) != 0 {
		t.Fatalf("empty strip forwarded wheel: %+v", scrolls)
	}

	if !tabs.OpenTab(4, "Reader") {
		t.Fatal("OpenTab")
	}

	// Client area: wheel forwards coords, packed scroll word, and capture-time
	// modifiers without invoking forwardContentPointer or altering button state.
	prevPtrButtons = hidBtnLeft
	railHover = -1
	handleWmPointer(wheelEvent(640, 360, 0x8003, 0x02))
	if len(scrolls) != 1 || scrolls[0] != (scrollCall{640, 360, 0x8003, 0x02}) {
		t.Fatalf("client wheel = %+v want [{640 360 0x8003 0x02}]", scrolls)
	}
	if ptrCalls != 0 {
		t.Fatalf("wheel invoked forwardContentPointer %d times", ptrCalls)
	}
	if prevPtrButtons != hidBtnLeft {
		t.Fatalf("wheel mutated prevPtrButtons to %#x", prevPtrButtons)
	}
	if railHover != -1 {
		t.Fatalf("wheel mutated railHover to %d", railHover)
	}

	// Top rail band: swallowed, railHover untouched.
	scrolls = nil
	handleWmPointer(wheelEvent(320, 10, 0x8001, 0))
	if len(scrolls) != 0 || railHover != -1 {
		t.Fatalf("rail wheel leaked: scrolls=%+v railHover=%d", scrolls, railHover)
	}

	// Bottom chrome buttons (god menu + power button): swallowed.
	gx, gy, gw, gh := godMenuRect(vi.ScanoutWidth, vi.ScanoutHeight)
	handleWmPointer(wheelEvent(uint32(gx+gw/2), uint32(gy+gh/2), 0x8001, 0))
	px, py, pw, ph := powerBtnRect(vi.ScanoutWidth, vi.ScanoutHeight)
	handleWmPointer(wheelEvent(uint32(px+pw/2), uint32(py+ph/2), 0x8001, 0))
	if len(scrolls) != 0 {
		t.Fatalf("chrome button wheel leaked: %+v", scrolls)
	}

	// Seat modal overlays and active gestures: every one swallows the wheel.
	modals := []struct {
		name  string
		arm   func()
		clear func()
	}{
		{"launcher", func() { launch.open = true }, func() { launch.open = false }},
		{"powerMenu", func() { powerMenuOpen = true }, func() { powerMenuOpen = false }},
		{"clipMenu", func() { clipMenuOpen = true }, func() { clipMenuOpen = false }},
		{"railMenu", func() { railMenuOpen = true }, func() { railMenuOpen = false }},
		{"secretAsk", func() { secretAskModal.open = true }, func() { secretAskModal.open = false }},
		{"drag", func() { drag.armed = true }, func() { drag.armed = false }},
		{"menuGesture", func() { menuGesture = true }, func() { menuGesture = false }},
		{"sashDrag", func() { sashDragging = true }, func() { sashDragging = false }},
	}
	for _, m := range modals {
		m.arm()
		handleWmPointer(wheelEvent(640, 360, 0x8001, 0))
		m.clear()
		if len(scrolls) != 0 {
			t.Fatalf("overlay %s leaked wheel: %+v", m.name, scrolls)
		}
	}

	// After overlays clear, client area forwards again.
	handleWmPointer(wheelEvent(640, 360, 0x4002, 0))
	if len(scrolls) != 1 || scrolls[0] != (scrollCall{640, 360, 0x4002, 0}) {
		t.Fatalf("post-overlay horizontal wheel = %+v", scrolls)
	}
}
