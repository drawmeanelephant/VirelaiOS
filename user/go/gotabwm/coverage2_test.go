package main

// coverage2_test.go — M245e (#4278): sidecar restore, paint, split-cycle and
// chime lifecycle coverage. Assertions are on state, markers and returns.

import (
	"testing"

	"virelai/theme"
	"virelai/vi"
)

func TestPanesSidecarSpacesAndLoad(t *testing.T) {
	resetSeatForTest(t)
	defer saveSeatState()()
	resetSpaces()
	tabs = TabStrip{}

	// A valid empty v2 sidecar decodes for the live space.
	valid := encodePanesSpaces()
	resetSpaces()
	if !decodePanesSpaces(valid) {
		t.Fatal("valid empty v2 sidecar refused")
	}
	if spaceN != 1 {
		t.Fatalf("spaceN after valid decode = %d, want 1", spaceN)
	}

	bad := [][]byte{
		make([]byte, 4),                                  // too short
		{panesMagic0, 0, panesVerSpaces, 1, 1},           // bad magic
		{panesMagic0, panesMagic1, panesVer, 1, 1},       // wrong version
		{panesMagic0, panesMagic1, panesVerSpaces, 0, 1}, // zero spaces
		{panesMagic0, panesMagic1, panesVerSpaces, MaxSpaces + 1, 1},
		{panesMagic0, panesMagic1, panesVerSpaces, 1, 0},    // cur 0
		{panesMagic0, panesMagic1, panesVerSpaces, 1, 2},    // cur past ns
		{panesMagic0, panesMagic1, panesVerSpaces, 1, 1},    // no entries
		{panesMagic0, panesMagic1, panesVerSpaces, 1, 1, 1}, // name truncated
		{panesMagic0, panesMagic1, panesVerSpaces, 1, 1, tabsV2GroupMax + 1},
		{panesMagic0, panesMagic1, panesVerSpaces, 1, 1, 1, '1', 0xff, 0xff},
		{panesMagic0, panesMagic1, panesVerSpaces, 1, 1, 0, 0, 0}, // empty name
		append(append([]byte{}, valid...), 0),                     // trailing byte
	}
	for i, b := range bad {
		resetSpaces()
		tabs = TabStrip{}
		if decodePanesSpaces(b) {
			t.Errorf("malformed sidecar %d accepted: %v", i, b)
		}
	}

	// An unknown space name opens a new slot; the cap refuses another.
	resetSpaces()
	extra := []byte{panesMagic0, panesMagic1, panesVerSpaces, 1, 1,
		1, 'Z', 0, 0}
	if !decodePanesSpaces(extra) || spaceN != 2 || spaces[1].Name != "Z" {
		t.Fatalf("unknown space name: n=%d name=%q", spaceN, spaces[1].Name)
	}
	resetSpaces()
	spaceN = MaxSpaces
	if decodePanesSpaces(extra) {
		t.Fatal("new space past MaxSpaces must refuse")
	}

	// loadPanesFile over the read seam: missing, corrupt, v2 and v1.
	oldRead := readSessionFile
	t.Cleanup(func() { readSessionFile = oldRead })
	var data []byte
	var rc int64
	readSessionFile = func(string, int) ([]byte, int64) { return data, rc }

	resetSpaces()
	tabs = TabStrip{}
	data, rc = nil, 0
	loadPanesFile() // absent/nil is silent
	if spaceN != 1 || tabs.Count() != 0 {
		t.Fatalf("nil load changed state: spaces=%d tabs=%d", spaceN, tabs.Count())
	}
	data, rc = nil, -int64(vi.ErrENOENT)
	loadPanesFile()
	if spaceN != 1 || tabs.Count() != 0 {
		t.Fatalf("ENOENT load changed state: spaces=%d tabs=%d", spaceN, tabs.Count())
	}
	data, rc = []byte("bad"), 0
	loadPanesFile() // bad magic
	if spaceN != 1 || tabs.Count() != 0 {
		t.Fatalf("bad-magic load changed state: spaces=%d tabs=%d", spaceN, tabs.Count())
	}
	data, rc = extra, 0
	loadPanesFile() // v2 with an unknown space name opens a new slot
	if spaceN != 2 || spaces[1].Name != "Z" || tabs.Count() != 0 {
		t.Fatalf("unknown-space v2 load: spaces=%d name=%q tabs=%d", spaceN, spaces[1].Name, tabs.Count())
	}
	resetSpaces()
	data, rc = valid, 0
	loadPanesFile() // valid v2
	if spaceN != 1 || tabs.Count() != 0 {
		t.Fatalf("valid v2 load: spaces=%d tabs=%d", spaceN, tabs.Count())
	}
	data, rc = []byte{panesMagic0, panesMagic1, panesVerSpaces}, 0
	loadPanesFile() // v2 too short
	if spaceN != 1 || tabs.Count() != 0 {
		t.Fatalf("short v2 load changed state: spaces=%d tabs=%d", spaceN, tabs.Count())
	}

	// Valid v1 blob round-trips onto the live strip.
	tabs = TabStrip{}
	openNTabs(&tabs, 2)
	if !tabs.SplitPane(SplitVert, scanoutW, scanoutH) {
		t.Fatal("split")
	}
	v1, ok := tabs.encodePanes()
	if !ok {
		t.Fatal("encodePanes")
	}
	data, rc = v1, 0
	loadPanesFile()
	if tabs.leafCount() != 2 {
		t.Fatalf("v1 load leaves = %d, want 2", tabs.leafCount())
	}
	// Wrong version and an oversized v1 blob are refused.
	data, rc = []byte{panesMagic0, panesMagic1, 9, 0, 0, 0}, 0
	loadPanesFile()
	if tabs.leafCount() != 2 {
		t.Fatalf("wrong-version load changed leaves to %d", tabs.leafCount())
	}
	big := make([]byte, panesMaxBytes+1)
	copy(big, []byte{panesMagic0, panesMagic1, panesVer})
	data, rc = big, 0
	loadPanesFile()
	if tabs.leafCount() != 2 {
		t.Fatalf("oversized v1 load changed leaves to %d", tabs.leafCount())
	}
}

func TestSplitCycleAndRotateRefusal(t *testing.T) {
	resetSeatForTest(t)
	defer saveSeatState()()
	oldRect, oldVis := wmctlSetRect, wmctlSetVisible
	wmctlSetRect = func(id, x, y, w, h uint32) int64 { return 0 }
	wmctlSetVisible = func(uint32, bool) int64 { return 0 }
	t.Cleanup(func() { wmctlSetRect, wmctlSetVisible = oldRect, oldVis })

	tabs = TabStrip{}
	openNTabs(&tabs, 3)
	// none -> V.
	if !applySplitCycle() || tabs.FocusedPaneKind() != SplitVert {
		t.Fatalf("first cycle: kind=%v", tabs.FocusedPaneKind())
	}
	// V on a focused pane with an unplaced tab -> nested H.
	if !applySplitCycle() || tabs.FocusedPaneKind() != SplitHoriz {
		t.Fatalf("second cycle: kind=%v", tabs.FocusedPaneKind())
	}
	// H -> collapse the nested split: the depth-1 root V remains.
	if !applySplitCycle() || tabs.FocusedPaneKind() != SplitVert {
		t.Fatalf("third cycle: kind=%v", tabs.FocusedPaneKind())
	}

	// A V split with no unplaced tab rotates instead.
	tabs = TabStrip{}
	openNTabs(&tabs, 2)
	if !applySplitCycle() || tabs.FocusedPaneKind() != SplitVert {
		t.Fatalf("two-tab split: kind=%v", tabs.FocusedPaneKind())
	}
	if paneRotateRefusal(scanoutW, scanoutH) != "" {
		t.Fatalf("rotate refusal with room = %q", paneRotateRefusal(scanoutW, scanoutH))
	}
	if paneRotateRefusal(20, 20) == "" {
		t.Fatal("tiny rect rotate must be refused")
	}
	if !applySplitCycle() || tabs.FocusedPaneKind() != SplitHoriz {
		t.Fatalf("two-tab V press: kind=%v", tabs.FocusedPaneKind())
	}
	if !applySplitCycle() || tabs.FocusedPaneKind() != SplitNone {
		t.Fatalf("two-tab H press: kind=%v", tabs.FocusedPaneKind())
	}
	// No focused tab is an honest refusal with no notice.
	tabs = TabStrip{}
	if applySplitCycle() {
		t.Fatal("empty strip split must refuse")
	}
	if paneRotateRefusal(scanoutW, scanoutH) != "" {
		t.Fatal("no focused tab rotate refusal must be empty")
	}
}

func TestRailMenuNotifyCenterPaintAndTokens(t *testing.T) {
	resetSeatForTest(t)
	defer saveSeatState()()
	theme.Current = theme.Dark
	scan := covScan()

	// Closed rail menu paints nothing.
	if paintRailMenu(scan, vi.ScanoutWidth, vi.ScanoutHeight) != 0 {
		t.Fatal("closed rail menu painted")
	}
	tabs.OpenTab(4, "Edit")
	openRailMenu(0)
	railMenuSel = railActPin
	if paintRailMenu(scan, vi.ScanoutWidth, vi.ScanoutHeight) == 0 {
		t.Fatal("open rail menu painted nothing")
	}

	// Notification center: closed, empty, rows, DND on, and a progress row
	// with both a known and an indeterminate total.
	if paintNotifyCenter(scan, vi.ScanoutWidth, vi.ScanoutHeight) != 0 {
		t.Fatal("closed notify center painted")
	}
	notifyCenterOpen = true
	if paintNotifyCenter(scan, vi.ScanoutWidth, vi.ScanoutHeight) == 0 {
		t.Fatal("empty notify center painted nothing")
	}
	notifyDND = true
	if paintNotifyCenter(scan, vi.ScanoutWidth, vi.ScanoutHeight) == 0 {
		t.Fatal("notify center with DND painted nothing")
	}
	notifyDND = false
	notifyCenterPush(4, "hello")
	if paintNotifyCenter(scan, vi.ScanoutWidth, vi.ScanoutHeight) == 0 {
		t.Fatal("notify center with row painted nothing")
	}
	notifyCenter = append(notifyCenter, centerNotification{
		tabID: 4, id: 99, source: "Edit", text: "job", progress: true, pct: 50,
	})
	if paintNotifyCenter(scan, vi.ScanoutWidth, vi.ScanoutHeight) == 0 {
		t.Fatal("notify center with progress row painted nothing")
	}
	notifyCenter[len(notifyCenter)-1].pct = -1
	compositeClock = 3
	if paintNotifyCenter(scan, vi.ScanoutWidth, vi.ScanoutHeight) == 0 {
		t.Fatal("notify center with indeterminate progress painted nothing")
	}
	notifyCenterOpen = false

	// Token probe prints one line and does not panic.
	emitTokens()
}

func TestChimePlayWithPendingStream(t *testing.T) {
	resetSeatForTest(t)
	resetNotify(t)
	notifySoundChime = make([]byte, 8)
	notifySoundBytes = 8
	notifySoundPending = &vi.AudioStream{}
	notifySoundSkipped = 0
	// The pending stream's status fails on the host, which retires it with a
	// skip; the subsequent open also fails, counting a second skip.
	playNotifyChime()
	if notifySoundPending != nil || notifySoundSkipped != 2 {
		t.Fatalf("chime: pending=%v skipped=%d, want nil/2", notifySoundPending != nil, notifySoundSkipped)
	}
}
