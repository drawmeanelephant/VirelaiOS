package main

// a11y_test.go — M197a (#3381): the seat outline producer's host-side
// pins. The grammar itself is appkit's; these tests pin the seat's
// state-to-node mapping — which surface produces which nodes, and who
// may carry 'f' — plus the publish dedup over the staged-file seam.
// M245b (#4275) extends the pins to the bottom chrome, startup controls,
// and every painted overlay in the seatOverlays registry.

import (
	"strings"
	"testing"

	"virelai/appkit"
	"virelai/onboarding"
	"virelai/vi"
)

// saveA11yState preserves the globals the outline reads that
// saveSeatState does not already cover.
func saveA11yState() func() {
	unlock := saveSeatState()
	lk, il := lockActive, idleState
	nq, np := notifyQueue, notifyReceipt
	rm, sa, cm := railMenuOpen, secretAskModal, clipMenuOpen
	last := seatA11yLast
	return func() {
		unlock()
		lockActive, idleState = lk, il
		notifyQueue, notifyReceipt = nq, np
		railMenuOpen, secretAskModal, clipMenuOpen = rm, sa, cm
		seatA11yLast = last
	}
}

func a11yNodeByName(nodes []appkit.Node, role appkit.Role, name string) (appkit.Node, bool) {
	for _, n := range nodes {
		if n.Role == role && n.Name == name {
			return n, true
		}
	}
	return appkit.Node{}, false
}

func a11yNodeNamePrefix(nodes []appkit.Node, role appkit.Role, prefix string) (appkit.Node, bool) {
	for _, n := range nodes {
		if n.Role == role && strings.HasPrefix(n.Name, prefix) {
			return n, true
		}
	}
	return appkit.Node{}, false
}

func a11yNodesByRole(nodes []appkit.Node, role appkit.Role) []appkit.Node {
	var out []appkit.Node
	for _, n := range nodes {
		if n.Role == role {
			out = append(out, n)
		}
	}
	return out
}

func a11yFocusedNodes(nodes []appkit.Node) []appkit.Node {
	var out []appkit.Node
	for _, n := range nodes {
		if n.State&appkit.StateFocused != 0 {
			out = append(out, n)
		}
	}
	return out
}

func TestSeatOutlineRailNamesLiveTabs(t *testing.T) {
	resetSeatForTest(t)
	defer saveA11yState()()
	tabs.OpenTab(3, "Calc")
	tabs.OpenTab(4, "Edit")
	out := seatA11yOutline()
	if len(out) != 8 {
		t.Fatalf("outline = %+v", out)
	}
	if out[0].Role != appkit.RoleSeat || out[0].Depth != 0 ||
		out[0].Name != "Desktop" {
		t.Fatalf("root = %+v", out[0])
	}
	if out[1].Role != appkit.RoleRail || out[1].Depth != 1 ||
		out[1].Name != "space 1" {
		t.Fatalf("rail = %+v", out[1])
	}
	if out[2].Role != appkit.RoleTab || out[2].Name != "Calc" ||
		out[2].State != appkit.StateFocused {
		t.Fatalf("focused cell = %+v", out[2])
	}
	if out[3].Role != appkit.RoleTab || out[3].Name != "Edit" ||
		out[3].State != 0 {
		t.Fatalf("idle cell = %+v", out[3])
	}
	// Focus moves name the cell, not a reorder.
	tabs.FocusTab(4)
	out = seatA11yOutline()
	if out[3].State != appkit.StateFocused || out[2].State != 0 {
		t.Fatalf("focus move = %+v %+v", out[2], out[3])
	}
}

func TestSeatOutlineChromeControls(t *testing.T) {
	resetSeatForTest(t)
	tabs.OpenTab(4, "Edit")
	out := seatA11yOutline()
	if n, ok := a11yNodeByName(out, appkit.RoleButton, "Apps"); !ok || n.Depth != 1 {
		t.Fatalf("Apps button = %+v ok=%v", n, ok)
	}
	if n, ok := a11yNodeByName(out, appkit.RoleButton, "PWR"); !ok || n.Depth != 1 {
		t.Fatalf("PWR button = %+v ok=%v", n, ok)
	}
	if n, ok := a11yNodeByName(out, appkit.RoleButton, "Clock"); !ok || n.Depth != 1 {
		t.Fatalf("clock panel = %+v ok=%v", n, ok)
	}
	if n, ok := a11yNodeByName(out, appkit.RoleTextField, "Focus: Edit [APP]"); !ok || n.Depth != 1 {
		t.Fatalf("focus badge = %+v ok=%v", n, ok)
	}
	// Pending history turns the same panel into the notifications control.
	notifyCenter = []centerNotification{{tabID: 4, id: 1, source: "Edit", text: "saved"}}
	out = seatA11yOutline()
	if _, ok := a11yNodeByName(out, appkit.RoleButton, "Notifications"); !ok {
		t.Fatalf("clock panel with history = %+v", out)
	}
	if _, ok := a11yNodeByName(out, appkit.RoleButton, "Clock"); ok {
		t.Fatal("clock panel still named Clock while history exists")
	}
	// Open overlays mark their opener expanded.
	launch = launcherState{
		open: true, catalog: []AppEntry{{Bin: "GOEDIT.ELF", Label: "Edit"}},
		filtered: []int{0},
	}
	out = seatA11yOutline()
	if n, ok := a11yNodeByName(out, appkit.RoleButton, "Apps"); !ok || n.State&appkit.StateExpanded == 0 {
		t.Fatalf("Apps expanded state = %+v ok=%v", n, ok)
	}
	launch = launcherState{}
	powerMenuOpen = true
	out = seatA11yOutline()
	if n, ok := a11yNodeByName(out, appkit.RoleButton, "PWR"); !ok || n.State&appkit.StateExpanded == 0 {
		t.Fatalf("PWR expanded state = %+v ok=%v", n, ok)
	}
}

func TestSeatOutlineStartupChrome(t *testing.T) {
	resetSeatForTest(t)
	startupTerminal.pid = 22
	startupTerminal.window = 4
	out := seatA11yOutline()
	for _, name := range []string{"Desktop", "PWR", "Take a tour", "Dismiss"} {
		if _, ok := a11yNodeByName(out, appkit.RoleButton, name); !ok {
			t.Fatalf("startup button %q missing from %+v", name, out)
		}
	}
	if _, ok := a11yNodeByName(out, appkit.RoleButton, "Clock"); ok {
		t.Fatal("startup chrome must omit the normal clock")
	}
	if _, ok := a11yNodeNamePrefix(out, appkit.RoleTextField, "Focus: "); ok {
		t.Fatal("startup chrome must omit the normal focus badge")
	}
	if len(a11yNodesByRole(out, appkit.RoleRail)) != 0 {
		t.Fatal("startup chrome must omit the normal rail")
	}

	startupTerminal.missingWelcome = true
	out = seatA11yOutline()
	if _, ok := a11yNodeByName(out, appkit.RoleButton, "Type orient"); !ok {
		t.Fatalf("missing-welcome invitation = %+v", out)
	}
	if _, ok := a11yNodeByName(out, appkit.RoleButton, "Take a tour"); ok {
		t.Fatal("missing-welcome startup still offers Take a tour")
	}
	if _, ok := a11yNodeByName(out, appkit.RoleButton, "Dismiss"); !ok {
		t.Fatal("missing-welcome startup lost Dismiss")
	}

	startupTerminal.missingWelcome = false
	startupTerminal.invitation.Remember(onboarding.Dismissed)
	if !startupTerminal.invitation.Suppressed() {
		t.Fatal("test setup: invitation not suppressed")
	}
	out = seatA11yOutline()
	for _, name := range []string{"Take a tour", "Type orient", "Dismiss"} {
		if _, ok := a11yNodeByName(out, appkit.RoleButton, name); ok {
			t.Fatalf("suppressed invitation still described %q", name)
		}
	}
}

func TestSeatOutlineLauncherOwnsTheKeys(t *testing.T) {
	resetSeatForTest(t)
	defer saveA11yState()()
	tabs.OpenTab(3, "Calc")
	launch = launcherState{
		open: true,
		catalog: []AppEntry{
			{Bin: "GOCALC.ELF", Label: "Calculator"},
			{Bin: "GOEDIT.ELF", Label: "Edit"},
		},
		filtered: []int{0, 1},
		reasons:  []string{"", "Binary not staged"},
		sel:      1,
	}
	out := seatA11yOutline()
	// While the strip's sink holds the keys the rail cell is the
	// selection, not the focus — 's', never 'f'.
	railCell, ok := a11yNodeByName(out, appkit.RoleTab, "Calc")
	if !ok || railCell.State != appkit.StateSelected {
		t.Fatalf("rail cell under modal = %+v ok=%v", railCell, ok)
	}
	if menu, ok := a11yNodeByName(out, appkit.RoleMenu, "Launcher"); !ok ||
		menu.State != appkit.StateExpanded {
		t.Fatalf("menu = %+v ok=%v", menu, ok)
	}
	if field, ok := a11yNodeByName(out, appkit.RoleTextField, "Filter"); !ok ||
		field.State != appkit.StateFocused {
		t.Fatalf("filter field = %+v ok=%v", field, ok)
	}
	if item, ok := a11yNodeByName(out, appkit.RoleMenuItem, "Calculator"); !ok ||
		item.State != 0 {
		t.Fatalf("item 0 = %+v ok=%v", item, ok)
	}
	if item, ok := a11yNodeByName(out, appkit.RoleMenuItem, "Edit"); !ok ||
		item.State != appkit.StateSelected|appkit.StateDisabled {
		t.Fatalf("selected refused row = %+v ok=%v", item, ok)
	}
	// Exactly one focused node, and it is the field.
	if focused := a11yFocusedNodes(out); len(focused) != 1 || focused[0].Name != "Filter" {
		t.Fatalf("focused nodes = %+v", focused)
	}
}

func TestSeatOutlinePaletteFace(t *testing.T) {
	resetSeatForTest(t)
	defer saveA11yState()()
	launch = launcherState{
		open:    true,
		palette: true,
		results: []paletteEntry{
			{kind: palPane, label: "Zoom pane"},
			{kind: palTab, label: "Edit"},
		},
		filtered: []int{0, 1},
	}
	out := seatA11yOutline()
	if menu, ok := a11yNodeByName(out, appkit.RoleMenu, "Palette"); !ok || menu.Depth != 1 {
		t.Fatalf("palette menu = %+v ok=%v", menu, ok)
	}
	if row, ok := a11yNodeByName(out, appkit.RoleMenuItem, "Zoom pane"); !ok ||
		row.State != appkit.StateSelected {
		t.Fatalf("palette row 0 = %+v ok=%v", row, ok)
	}
	if row, ok := a11yNodeByName(out, appkit.RoleMenuItem, "Edit"); !ok || row.State != 0 {
		t.Fatalf("palette row 1 = %+v ok=%v", row, ok)
	}
}

func TestSeatOutlineEmptyAndErrorRows(t *testing.T) {
	resetSeatForTest(t)
	defer saveA11yState()()
	launch = launcherState{open: true, filter: "zz"}
	out := seatA11yOutline()
	last := out[len(out)-1]
	if last.Role != appkit.RoleMenuItem ||
		last.State != appkit.StateDisabled ||
		last.Name != "No matching apps" {
		t.Fatalf("empty plate row = %+v", last)
	}
	launch.err = "APPS.TXT unavailable"
	out = seatA11yOutline()
	if out[len(out)-2].Name != "APPS.TXT unavailable" {
		t.Fatalf("err row = %+v", out[len(out)-2])
	}
}

func TestSeatOutlineToasts(t *testing.T) {
	resetSeatForTest(t)
	defer saveA11yState()()
	notifyQueue = []notifyToast{
		{tabID: 3, text: "older"},
		{tabID: 4, text: "newer"},
	}
	out := seatA11yOutline()
	toasts := a11yNodesByRole(out, appkit.RoleToast)
	if len(toasts) != 2 {
		t.Fatalf("toasts = %+v (outline %+v)", toasts, out)
	}
	if toasts[0].Name != "older" || toasts[1].Name != "newer" {
		t.Fatalf("toasts = %+v %+v", toasts[0], toasts[1])
	}
}

func TestSeatOutlineCurtainCoversEverything(t *testing.T) {
	resetSeatForTest(t)
	defer saveA11yState()()
	tabs.OpenTab(3, "Calc")
	notifyQueue = []notifyToast{{tabID: 3, text: "secret"}}
	launch = launcherState{open: true, filtered: []int{}}
	powerMenuOpen = true
	notifyCenterOpen = true
	lockActive = true
	out := seatA11yOutline()
	// The veil replaces the ambient description: no rail cell, chrome,
	// overlay or toast text may leak past it.
	if len(out) != 3 {
		t.Fatalf("locked outline = %+v", out)
	}
	if out[1].Role != appkit.RoleCurtain || out[1].Name != "Locked" {
		t.Fatalf("curtain = %+v", out[1])
	}
	if out[2].Role != appkit.RoleTextField ||
		out[2].State != appkit.StateFocused || out[2].Name != "passphrase" {
		t.Fatalf("passphrase field = %+v", out[2])
	}
	// The idle curtain is the same veil, minus the auth field.
	lockActive = false
	idleState = idleCurtain
	out = seatA11yOutline()
	if len(out) != 2 || out[1].Role != appkit.RoleCurtain {
		t.Fatalf("idle curtain outline = %+v", out)
	}
}

func TestSeatOutlineDescribesEveryOpenOverlay(t *testing.T) {
	// Painted overlays that intentionally contribute no node must be named
	// here with the reason. Every other painted overlay needs a fixture.
	exceptions := map[string]string{
		"drag-ghost": "transient drag gesture cursor; the move itself is the feedback, not a seat control or status surface",
	}
	type overlayCase struct {
		setup func()
		find  func([]appkit.Node) bool
	}
	cases := map[string]overlayCase{
		"lock": {
			func() { lockActive = true },
			func(n []appkit.Node) bool {
				_, ok := a11yNodeByName(n, appkit.RoleCurtain, "Locked")
				return ok
			},
		},
		"idle": {
			func() { idleState = idleCurtain },
			func(n []appkit.Node) bool {
				_, ok := a11yNodeByName(n, appkit.RoleCurtain, "Visual curtain")
				return ok
			},
		},
		"secret-ask": {
			func() { secretAskModal = secretAsk{open: true, id: 1, image: "GOMAIL.ELF", key: "k"} },
			func(n []appkit.Node) bool {
				m, ok := a11yNodeByName(n, appkit.RoleMenu, secretAskLabel())
				return ok && m.State&appkit.StateFocused != 0
			},
		},
		"notify-center": {
			func() {
				tabs.OpenTab(4, "Edit")
				notifyCenterOpen = true
				notifyCenter = []centerNotification{{tabID: 4, id: 1, source: "Edit", text: "saved"}}
			},
			func(n []appkit.Node) bool {
				m, menu := a11yNodeByName(n, appkit.RoleMenu, "Notifications")
				row, rowOK := a11yNodeByName(n, appkit.RoleRow, "Edit: saved")
				_, clear := a11yNodeByName(n, appkit.RoleButton, "Clear all")
				_, close := a11yNodeByName(n, appkit.RoleButton, "Close")
				return menu && m.State&appkit.StateFocused != 0 &&
					rowOK && row.State == appkit.StateSelected && clear && close
			},
		},
		"notify": {
			func() { notifyQueue = []notifyToast{{tabID: 4, text: "hello"}} },
			func(n []appkit.Node) bool {
				_, ok := a11yNodeByName(n, appkit.RoleToast, "hello")
				return ok
			},
		},
		"power-menu": {
			func() { powerMenuOpen, powerSel = true, 1 },
			func(n []appkit.Node) bool {
				m, menu := a11yNodeByName(n, appkit.RoleMenu, "Power")
				row, rowOK := a11yNodeByName(n, appkit.RoleMenuItem, powerRows[1])
				return menu && m.State&(appkit.StateExpanded|appkit.StateFocused) ==
					appkit.StateExpanded|appkit.StateFocused &&
					rowOK && row.State == appkit.StateSelected
			},
		},
		"clip-menu": {
			func() {
				clipMenuOpen, clipMenuRows, clipMenuSel = true, 1, 0
				clipMenuList[0] = clipEntry{mime: "text/plain", blob: []byte("alpha")}
			},
			func(n []appkit.Node) bool {
				m, menu := a11yNodeByName(n, appkit.RoleMenu, "Clipboard history")
				rows := a11yNodesByRole(n, appkit.RoleMenuItem)
				return menu && m.State&appkit.StateFocused != 0 &&
					len(rows) == 1 && strings.Contains(rows[0].Name, "text/plain") &&
					rows[0].State == appkit.StateSelected
			},
		},
		"rail-menu": {
			func() {
				tabs.OpenTab(4, "Edit")
				railMenuOpen, railMenuTab, railMenuSel = true, 4, 1
			},
			func(n []appkit.Node) bool {
				m, menu := a11yNodeByName(n, appkit.RoleMenu, "Tab actions")
				row, rowOK := a11yNodeByName(n, appkit.RoleMenuItem, railMenuLabel(1))
				return menu && m.State&appkit.StateFocused != 0 &&
					rowOK && row.State == appkit.StateSelected
			},
		},
		"launcher": {
			func() {
				launch = launcherState{open: true,
					catalog:  []AppEntry{{Bin: "GOEDIT.ELF", Label: "Edit"}},
					filtered: []int{0}, reasons: []string{""}}
			},
			func(n []appkit.Node) bool {
				_, menu := a11yNodeByName(n, appkit.RoleMenu, "Launcher")
				_, field := a11yNodeByName(n, appkit.RoleTextField, "Filter")
				return menu && field
			},
		},
		"watchdog": {
			func() {
				tabs.OpenTab(4, "Edit")
				wdWedged[4], wdKillOK = true, true
			},
			func(n []appkit.Node) bool {
				_, menu := a11yNodeByName(n, appkit.RoleMenu, "Edit is not responding")
				_, wait := a11yNodeByName(n, appkit.RoleButton, "Wait")
				_, close := a11yNodeByName(n, appkit.RoleButton, "Close")
				_, force := a11yNodeByName(n, appkit.RoleButton, "Force quit")
				return menu && wait && close && force
			},
		},
		"hover-preview": {
			func() {
				tabs.OpenTab(4, "Edit")
				hoverPreview.visible, hoverPreview.cell, hoverPreview.id = true, 0, 4
			},
			func(n []appkit.Node) bool {
				_, ok := a11yNodeNamePrefix(n, appkit.RoleMenu, "Preview: Edit")
				return ok
			},
		},
	}

	for i := range seatOverlays {
		o := &seatOverlays[i]
		if o.paint == nil {
			continue
		}
		if reason, ok := exceptions[o.name]; ok {
			if reason == "" {
				t.Errorf("overlay %q has an empty exception reason", o.name)
			}
			continue
		}
		tc, ok := cases[o.name]
		if !ok {
			t.Errorf("painted overlay %q has no outline fixture and no documented exception", o.name)
			continue
		}
		t.Run(o.name, func(t *testing.T) {
			resetSeatForTest(t)
			tc.setup()
			nodes := seatA11yOutline()
			if !tc.find(nodes) {
				t.Fatalf("outline for %s = %+v", o.name, nodes)
			}
			body := appkit.EncodeOutline(nodes)
			if _, ok := appkit.DecodeOutline(body); !ok {
				t.Fatalf("envelope for %s did not decode", o.name)
			}
			if len(nodes) <= appkit.A11yMaxNodes && len(body) > appkit.A11yMaxBytes {
				t.Fatalf("outline for %s is %d bytes, over the %d bound", o.name, len(body), appkit.A11yMaxBytes)
			}
		})
	}
}

func TestSeatOutlineWorstCaseFitsEncodeBounds(t *testing.T) {
	resetSeatForTest(t)
	defer saveA11yState()()
	for i := 0; i < MaxTabs; i++ {
		tabs.OpenTab(uint32(i+1), "Tab"+vi.Itoa64(int64(i+1)))
	}
	launch = launcherState{open: true, palette: true}
	launch.results = paletteSources()
	launch.refresh()
	if len(launch.filtered) <= launch.visibleRows() {
		t.Fatalf("palette has %d rows, want more than the %d visible",
			len(launch.filtered), launch.visibleRows())
	}
	for i := 0; i < NotifyMax; i++ {
		notifyQueue = append(notifyQueue, notifyToast{tabID: 1, text: "toast"})
	}
	hoverPreview.visible, hoverPreview.cell, hoverPreview.id = true, 0, 1
	wdWedged[1], wdWedged[2], wdKillOK = true, true, true

	nodes := seatA11yOutline()
	if len(nodes) > appkit.A11yMaxNodes {
		t.Fatalf("worst-case outline has %d nodes, over the %d bound", len(nodes), appkit.A11yMaxNodes)
	}
	body := appkit.EncodeOutline(nodes)
	if len(body) > appkit.A11yMaxBytes {
		t.Fatalf("worst-case outline is %d bytes, over the %d bound", len(body), appkit.A11yMaxBytes)
	}
	decoded, ok := appkit.DecodeOutline(body)
	if !ok {
		t.Fatal("worst-case outline did not decode")
	}
	if len(decoded) != len(nodes) {
		t.Fatalf("encoded %d of %d nodes: outline truncated", len(decoded), len(nodes))
	}
	// The palette describes its visible window only, never off-screen rows.
	items := a11yNodesByRole(nodes, appkit.RoleMenuItem)
	if len(items) != launch.visibleRows() {
		t.Fatalf("palette items = %d, want visible rows %d", len(items), launch.visibleRows())
	}
}

func TestSeatOutlineWatchdogForceOmittedWhenUnarmed(t *testing.T) {
	resetSeatForTest(t)
	tabs.OpenTab(4, "Edit")
	wdWedged[4], wdKillOK = true, false
	out := seatA11yOutline()
	if _, ok := a11yNodeByName(out, appkit.RoleMenu, "Edit is not responding"); !ok {
		t.Fatalf("watchdog banner missing from %+v", out)
	}
	for _, btn := range []string{"Wait", "Close"} {
		if _, ok := a11yNodeByName(out, appkit.RoleButton, btn); !ok {
			t.Fatalf("watchdog button %q missing", btn)
		}
	}
	if _, ok := a11yNodeByName(out, appkit.RoleButton, "Force quit"); ok {
		t.Fatal("Force quit described while the kill probe is unarmed")
	}
}

func TestSeatOutlineFocusUniqueAcrossStates(t *testing.T) {
	cases := []struct {
		name      string
		arm       func()
		wantFocus int
		modal     bool
		hidesRail bool
	}{
		{"ambient", func() {}, 1, false, false},
		{"launcher", func() {
			launch = launcherState{open: true,
				catalog:  []AppEntry{{Bin: "GOEDIT.ELF", Label: "Edit"}},
				filtered: []int{0}, reasons: []string{""}}
		}, 1, true, false},
		{"palette", func() {
			launch = launcherState{open: true, palette: true,
				results:  []paletteEntry{{kind: palTab, label: "Edit"}},
				filtered: []int{0}}
		}, 1, true, false},
		{"power-menu", func() { powerMenuOpen = true }, 1, true, false},
		{"clip-menu", func() {
			clipMenuOpen, clipMenuRows = true, 1
			clipMenuList[0] = clipEntry{mime: "text/plain", blob: []byte("alpha")}
		}, 1, true, false},
		{"rail-menu", func() { railMenuOpen, railMenuTab = true, 4 }, 1, true, false},
		{"secret-ask", func() {
			secretAskModal = secretAsk{open: true, id: 1, image: "GOMAIL.ELF", key: "k"}
		}, 1, true, false},
		{"lock", func() { lockActive = true }, 1, true, true},
		{"idle", func() { idleState = idleCurtain }, 0, false, true},
		{"notify-center", func() {
			notifyCenterOpen = true
			notifyCenter = []centerNotification{{tabID: 4, id: 1, source: "Edit", text: "saved"}}
		}, 1, true, false},
		{"watchdog", func() { wdWedged[4] = true }, 1, false, false},
		{"hover-preview", func() {
			hoverPreview.visible, hoverPreview.cell, hoverPreview.id = true, 0, 4
		}, 1, false, false},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			resetSeatForTest(t)
			tabs.OpenTab(4, "Edit")
			tc.arm()
			out := seatA11yOutline()
			focused := a11yFocusedNodes(out)
			if len(focused) != tc.wantFocus {
				t.Fatalf("focused nodes = %d (%+v), want %d", len(focused), focused, tc.wantFocus)
			}
			if tc.hidesRail {
				if cells := a11yNodesByRole(out, appkit.RoleTab); len(cells) != 0 {
					t.Fatalf("curtain did not replace the rail: %+v", cells)
				}
				return
			}
			cell, ok := a11yNodeByName(out, appkit.RoleTab, "Edit")
			if !ok {
				t.Fatalf("rail cell missing from %+v", out)
			}
			if tc.modal {
				if cell.State&appkit.StateFocused != 0 || cell.State&appkit.StateSelected == 0 {
					t.Fatalf("rail cell under modal = %+v, want selected only", cell)
				}
			} else if cell.State&appkit.StateFocused == 0 {
				t.Fatalf("rail cell without modal = %+v, want focused", cell)
			}
		})
	}
}

func TestSeatA11yPublishDedupAndSeam(t *testing.T) {
	resetSeatForTest(t)
	defer saveA11yState()()
	var gotPath string
	var gotBody []byte
	writes := 0
	old := seatA11yWrite
	seatA11yWrite = func(path string, data []byte) int64 {
		gotPath = path
		gotBody = append([]byte(nil), data...)
		writes++
		return 0
	}
	defer func() { seatA11yWrite = old }()

	tabs.OpenTab(3, "Calc")
	seatA11yPublish(false)
	if writes != 0 {
		t.Fatal("an unpresented frame must not publish")
	}
	seatA11yPublish(true)
	if writes != 1 || gotPath != appkit.A11ySeatPath {
		t.Fatalf("first publish: writes=%d path=%q", writes, gotPath)
	}
	seatA11yPublish(true)
	if writes != 1 {
		t.Fatal("identical chrome restaged the file")
	}
	nodes, ok := appkit.DecodeOutline(gotBody)
	if !ok {
		t.Fatal("published body is not the v1 grammar")
	}
	cell, ok := a11yNodeByName(nodes, appkit.RoleTab, "Calc")
	if !ok || cell.Depth != 2 {
		t.Fatalf("decoded = %+v", nodes)
	}
	// A focus move is a real change and restages.
	tabs.OpenTab(4, "Edit")
	tabs.FocusTab(4)
	seatA11yPublish(true)
	if writes != 2 {
		t.Fatal("a changed outline did not republish")
	}
	if seatA11yNodes(gotBody) != len(nodes)+1 {
		t.Fatalf("seatA11yNodes = %d, want %d", seatA11yNodes(gotBody), len(nodes)+1)
	}
}

// #4287 finding 5b: sixteen flagged tabs with Force armed used to emit 86
// nodes, of which only 64 decoded. The outline caps the watchdog banners
// at a11yWatchdogMax and keeps the armed/focused target.
func TestSeatOutlineSixteenFlaggedTabsFitsEncodeBounds(t *testing.T) {
	resetSeatForTest(t)
	defer saveA11yState()()
	stubOverlaySinks(t)
	for i := 0; i < MaxTabs; i++ {
		tabs.OpenTab(uint32(i+1), "Tab"+vi.Itoa64(int64(i+1)))
	}
	wdKillOK = true
	for i := 1; i <= MaxTabs; i++ {
		wdWedged[i] = true
	}
	if !tabs.FocusTab(MaxTabs) {
		t.Fatal("focus last tab")
	}
	if !watchdogKeyArm() {
		t.Fatal("watchdogKeyArm refused a visible banner")
	}
	if !wdKeyActive || wdKeyID != MaxTabs {
		t.Fatalf("armed = %v id=%d want %d", wdKeyActive, wdKeyID, MaxTabs)
	}
	handleWmKey(wmKey(0, 0x51)) // Down to Close
	handleWmKey(wmKey(0, 0x51)) // Down to Force quit
	if wdKeySel != 2 || watchdogKeyAction(wdKeySel) != wdActForce {
		t.Fatalf("selection = %d act=%d, want Force quit", wdKeySel, watchdogKeyAction(wdKeySel))
	}
	nodes := seatA11yOutline()
	if len(nodes) > appkit.A11yMaxNodes {
		t.Fatalf("outline has %d nodes, over %d", len(nodes), appkit.A11yMaxNodes)
	}
	body := appkit.EncodeOutline(nodes)
	if len(body) > appkit.A11yMaxBytes {
		t.Fatalf("outline is %d bytes, over %d", len(body), appkit.A11yMaxBytes)
	}
	decoded, ok := appkit.DecodeOutline(body)
	if !ok {
		t.Fatal("outline did not decode")
	}
	if len(decoded) != len(nodes) {
		t.Fatalf("encoded %d of %d nodes", len(decoded), len(nodes))
	}
	// The armed banner is described with its focused state and selection.
	menu, ok := a11yNodeByName(nodes, appkit.RoleMenu, "Tab16 is not responding")
	if !ok || menu.State != appkit.StateFocused {
		t.Fatalf("armed banner = %+v ok=%v", menu, ok)
	}
	selectedForce := 0
	for _, n := range nodes {
		if n.Role == appkit.RoleButton && n.Name == "Force quit" && n.State == appkit.StateSelected {
			selectedForce++
		}
	}
	if selectedForce != 1 {
		t.Fatalf("selected Force quit nodes = %d, want 1", selectedForce)
	}
	if focused := a11yFocusedNodes(nodes); len(focused) != 1 {
		t.Fatalf("focused nodes = %+v", focused)
	}
	banners := 0
	for _, n := range nodes {
		if n.Role == appkit.RoleMenu && strings.HasSuffix(n.Name, " is not responding") {
			banners++
		}
	}
	if banners != a11yWatchdogMax {
		t.Fatalf("watchdog banners = %d, want %d", banners, a11yWatchdogMax)
	}
}

// #4287 finding 5b: the watchdog cap must leave room for the highest-node
// overlay (the notification center with every row busy), the full toast
// stack and a hover preview.
func TestSeatOutlineWatchdogCapKeepsHigherPriorityOverlays(t *testing.T) {
	resetSeatForTest(t)
	defer saveA11yState()()
	for i := 0; i < MaxTabs; i++ {
		tabs.OpenTab(uint32(i+1), "Tab"+vi.Itoa64(int64(i+1)))
	}
	wdKillOK = true
	for i := 1; i <= MaxTabs; i++ {
		wdWedged[i] = true
	}
	notifyCenterOpen = true
	for i := 0; i < NotifyCenterMax; i++ {
		notifyCenter = append(notifyCenter, centerNotification{
			tabID: uint32(i + 1), id: uint32(i + 1),
			source: "Tab" + vi.Itoa64(int64(i+1)), text: "job",
			progress: true, op: uint8(i), pct: 50, pid: uint8(i + 1),
		})
	}
	for i := 0; i < NotifyMax; i++ {
		notifyQueue = append(notifyQueue, notifyToast{tabID: 1, text: "toast"})
	}
	hoverPreview.visible, hoverPreview.cell, hoverPreview.id = true, 0, 1
	nodes := seatA11yOutline()
	if len(nodes) > appkit.A11yMaxNodes {
		t.Fatalf("outline has %d nodes, over %d", len(nodes), appkit.A11yMaxNodes)
	}
	body := appkit.EncodeOutline(nodes)
	if len(body) > appkit.A11yMaxBytes {
		t.Fatalf("outline is %d bytes, over %d", len(body), appkit.A11yMaxBytes)
	}
	decoded, ok := appkit.DecodeOutline(body)
	if !ok {
		t.Fatal("outline did not decode")
	}
	if len(decoded) != len(nodes) {
		t.Fatalf("encoded %d of %d nodes", len(decoded), len(nodes))
	}
	for _, name := range []string{"Notifications", "Clear all", "Close"} {
		found := false
		for _, n := range nodes {
			if n.Name == name {
				found = true
				break
			}
		}
		if !found {
			t.Fatalf("higher-priority overlay node %q dropped from the outline", name)
		}
	}
	banners := 0
	for _, n := range nodes {
		if n.Role == appkit.RoleMenu && strings.HasSuffix(n.Name, " is not responding") {
			banners++
		}
	}
	if banners != a11yWatchdogMax {
		t.Fatalf("watchdog banners = %d, want %d", banners, a11yWatchdogMax)
	}
}
