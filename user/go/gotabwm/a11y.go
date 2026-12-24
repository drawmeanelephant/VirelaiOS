// a11y.go — M197a (#3381): the seat describes itself.
//
// The #a11y v1 outline seam (user/go/appkit/a11y.go, M177b) was an
// app-side protocol: an appkit window stages its control tree at
// /host/A11Y.<win> and a reader finds it through the kind-16 focused
// row. Seat chrome — rail cells, the launcher/palette strip, toasts,
// the lock curtain — paints inside the seat and is never a kind-16
// row, so the per-window path cannot carry it: this file is the
// seat-side producer the card calls for, staging one outline of the
// whole chrome at the fixed appkit.A11ySeatPath rendezvous.
//
// The tree is the presented frame read in stacking order: the rail
// (with one cell per live tab), the open launcher/palette strip, then
// the toast stack. A full-frame veil — the lock curtain, else the
// idle curtain — replaces the ambient description entirely: the
// outline names what the veil shows and leaks nothing it covers.
//
// Focus is the kernel truth, not the strip's last focus: while a
// modal seat surface owns the keys (the launcher/palette sink, the
// power or rail menu, the secret ask, the clipboard menu) its own
// node carries 'f' — the launcher field, the curtain's field — and
// the rail's focused cell reads 's' instead, because no app window
// holds the keyboard while the sink does.
package main

import (
	"virelai/appkit"
	"virelai/vi"
)

// MarkerA11ySeat is the per-publish line — printed only when the staged
// bytes actually changed (the markRail discipline: transitions, never a
// per-tick flood).
const MarkerA11ySeat = "gotabwm: a11y seat nodes="

// The file seams — vi.WriteFileSafe/FileDelete on the guest, stubs a
// host test captures through (the stateFileWrite pattern).
var (
	seatA11yWrite  = vi.WriteFileSafe
	seatA11yDelete = vi.FileDelete
)

// seatA11yLast is the last published body — the demo's lastOutline dedup:
// compositePaint calls in every presented frame, and an unchanged chrome
// description must not restage the file each tick.
var seatA11yLast string

// seatA11yOutline assembles the chrome's node list. The order follows the
// paint: rail, bottom chrome, then open overlays bottom -> top (the same
// order paintOverlays walks in reverse). A full-frame curtain replaces the
// ambient description entirely.
func seatA11yOutline() []appkit.Node {
	nodes := []appkit.Node{{Role: appkit.RoleSeat, Name: "Desktop"}}
	if lockActive {
		// The curtain owns the whole frame; the field's name is its
		// label, never the passphrase contents (D2 — lockPass is
		// bytes, not a label, and stays out of the outline entirely).
		return append(nodes,
			appkit.Node{Depth: 1, Role: appkit.RoleCurtain, Name: "Locked"},
			appkit.Node{Depth: 2, Role: appkit.RoleTextField,
				State: appkit.StateFocused, Name: "passphrase"})
	}
	if idleState == idleCurtain {
		return append(nodes, appkit.Node{Depth: 1, Role: appkit.RoleCurtain,
			Name: "Visual curtain"})
	}
	if startupTerminal.window != 0 {
		nodes = append(nodes, a11yStartupChromeNodes()...)
	} else {
		nodes = append(nodes, tabs.a11yRailNodes(1, !seatChromeModal())...)
		nodes = append(nodes, a11yDesktopChromeNodes()...)
	}
	nodes = append(nodes, a11yOverlayNodes()...)
	return nodes
}

// a11yDesktopChromeNodes describes the bottom chrome in paint order:
// Apps, PWR, focus badge, clock/notification panel. A control whose rect
// is hidden on this scanout is omitted rather than described as present.
func a11yDesktopChromeNodes() []appkit.Node {
	var out []appkit.Node
	w, h := vi.ScanoutWidth, vi.ScanoutHeight
	if _, _, gw, _ := godMenuRect(w, h); gw > 0 {
		n := appkit.Node{Depth: 1, Role: appkit.RoleButton, Name: "Apps"}
		if launch.open && !launch.palette {
			n.State |= appkit.StateExpanded
		}
		out = append(out, n)
	}
	if _, _, pw, _ := powerBtnRect(w, h); pw > 0 {
		n := appkit.Node{Depth: 1, Role: appkit.RoleButton, Name: "PWR"}
		if powerMenuOpen {
			n.State |= appkit.StateExpanded
		}
		out = append(out, n)
	}
	if _, _, fw, fh := focusRect(w, h); fw > 0 && fh > 0 {
		v := focusBadgeState()
		label := v.title
		if label == "" {
			label = statusText
		}
		out = append(out, appkit.Node{Depth: 1, Role: appkit.RoleTextField,
			Name: "Focus: " + label + " [" + focusChipText(v.scope) + "]"})
	}
	if _, _, cw, ch := chromeRect(w, h); cw > 0 && ch > 0 {
		name := "Clock"
		if len(notifyCenter) > 0 {
			name = "Notifications"
		}
		n := appkit.Node{Depth: 1, Role: appkit.RoleButton, Name: name}
		if notifyCenterOpen {
			n.State |= appkit.StateExpanded
		}
		out = append(out, n)
	}
	return out
}

// a11yStartupChromeNodes describes the startup terminal's chrome: the
// Desktop menu button, PWR, and (when visible) the onboarding invitation.
// The normal clock and focus badge are hidden in this mode and omitted.
func a11yStartupChromeNodes() []appkit.Node {
	out := []appkit.Node{{Depth: 1, Role: appkit.RoleButton, Name: "Desktop"}}
	w, h := vi.ScanoutWidth, vi.ScanoutHeight
	if _, _, pw, _ := powerBtnRect(w, h); pw > 0 {
		n := appkit.Node{Depth: 1, Role: appkit.RoleButton, Name: "PWR"}
		if powerMenuOpen {
			n.State |= appkit.StateExpanded
		}
		out = append(out, n)
	}
	if r := invitationRect(w, h); r.W > 0 {
		label := "Take a tour"
		if startupTerminal.missingWelcome {
			label = "Type orient"
		}
		out = append(out,
			appkit.Node{Depth: 1, Role: appkit.RoleButton, Name: label},
			appkit.Node{Depth: 1, Role: appkit.RoleButton, Name: "Dismiss"})
	}
	return out
}

// a11yWatchdogMax bounds the watchdog banners described in the outline.
// The encoder carries at most appkit.A11yMaxNodes (64) nodes; the rail
// (up to 17), desktop chrome (4), one dismissible modal (up to 20 for the
// notification center), toasts (4) and hover preview (1) leave room for
// four four-node banners (menu + Wait + Close + Force quit) — 63 total.
// The armed target and the focused tab's banner are kept first so the
// focused/selected state is never truncated.
const a11yWatchdogMax = 4

func a11yWatchdogNodes(w, h int) []appkit.Node {
	var ids []uint32
	for i := 0; i < tabs.Count(); i++ {
		id := tabs.tabs[i].ID
		if !watchdogBannerUp(id) {
			continue
		}
		strip, _, _, _ := watchdogLayout(id, w, h)
		if strip.W <= 0 {
			continue
		}
		ids = append(ids, id)
	}
	if len(ids) > a11yWatchdogMax {
		present := make(map[uint32]bool, len(ids))
		for _, id := range ids {
			present[id] = true
		}
		keep := make(map[uint32]bool, a11yWatchdogMax)
		add := func(id uint32) {
			if present[id] && len(keep) < a11yWatchdogMax {
				keep[id] = true
			}
		}
		if wdKeyActive {
			add(wdKeyID)
		}
		if fid, ok := tabs.Focused(); ok {
			add(fid)
		}
		for _, id := range ids {
			if len(keep) >= a11yWatchdogMax {
				break
			}
			keep[id] = true
		}
		kept := ids[:0]
		for _, id := range ids {
			if keep[id] {
				kept = append(kept, id)
			}
		}
		ids = kept
	}
	var out []appkit.Node
	for _, id := range ids {
		strip, _, _, force := watchdogLayout(id, w, h)
		if strip.W <= 0 {
			continue
		}
		active := wdKeyActive && id == wdKeyID
		menuState := appkit.State(0)
		if active {
			menuState = appkit.StateFocused
		}
		selState := func(act int) appkit.State {
			if active && watchdogKeyAction(wdKeySel) == act {
				return appkit.StateSelected
			}
			return 0
		}
		out = append(out, appkit.Node{Depth: 1, Role: appkit.RoleMenu, State: menuState,
			Name: watchdogAppName(id) + " is not responding"})
		out = append(out, appkit.Node{Depth: 2, Role: appkit.RoleButton, State: selState(wdActWait), Name: "Wait"})
		out = append(out, appkit.Node{Depth: 2, Role: appkit.RoleButton, State: selState(wdActClose), Name: "Close"})
		if force.W > 0 {
			out = append(out, appkit.Node{Depth: 2, Role: appkit.RoleButton, State: selState(wdActForce), Name: "Force quit"})
		}
	}
	return out
}

// a11yOverlayNodes describes every open registered overlay in paint order
// (bottom -> top). Drag-ghost is a transient gesture cursor, not a seat
// control or status surface, so it contributes no node; the lock and idle
// curtains were already handled by the replacement rule above.
func a11yOverlayNodes() []appkit.Node {
	var out []appkit.Node
	w, h := vi.ScanoutWidth, vi.ScanoutHeight
	if hoverPreview.visible {
		if _, ok := hoverPreviewRect(w, h); ok {
			out = append(out, appkit.Node{Depth: 1, Role: appkit.RoleMenu,
				Name: "Preview: " + hoverPreviewTitle() + " (" + hoverPreviewStatus(hoverPreview.id) + ")"})
		}
	}
	out = append(out, a11yWatchdogNodes(w, h)...)
	if launch.open {
		out = append(out, launch.a11yNodes(1)...)
	}
	if railMenuOpen {
		out = append(out, appkit.Node{Depth: 1, Role: appkit.RoleMenu, Name: "Tab actions",
			State: appkit.StateExpanded | appkit.StateFocused})
		for i := 0; i < railActN; i++ {
			n := appkit.Node{Depth: 2, Role: appkit.RoleMenuItem, Name: railMenuLabel(i)}
			if i == railMenuSel {
				n.State = appkit.StateSelected
			}
			out = append(out, n)
		}
	}
	if clipMenuOpen {
		out = append(out, appkit.Node{Depth: 1, Role: appkit.RoleMenu, Name: "Clipboard history",
			State: appkit.StateExpanded | appkit.StateFocused})
		fitW := clipMenuW - 2*clipMenuPad - 12
		for i := 0; i < clipMenuRows; i++ {
			n := appkit.Node{Depth: 2, Role: appkit.RoleMenuItem, Name: clipMenuRowText(i, fitW, seatTextPx)}
			if i == clipMenuSel {
				n.State = appkit.StateSelected
			}
			out = append(out, n)
		}
	}
	if powerMenuOpen {
		out = append(out, appkit.Node{Depth: 1, Role: appkit.RoleMenu, Name: "Power",
			State: appkit.StateExpanded | appkit.StateFocused})
		for i, label := range powerRows {
			n := appkit.Node{Depth: 2, Role: appkit.RoleMenuItem, Name: label}
			if i == powerSel {
				n.State = appkit.StateSelected
			}
			out = append(out, n)
		}
	}
	out = append(out, toastA11yNodes(1)...)
	if notifyCenterOpen {
		out = append(out, a11yNotifyCenterNodes()...)
	}
	// M216l (#3951): the consent plate describes itself like the
	// launcher's strip does — the prompt holds 'f' while its sink owns
	// the keys, and the tree carries both buttons (Grant 'd' until the
	// arm delay passes, matching the dimmed paint).
	if secretAskModal.open {
		out = append(out, secretAskA11yNodes(1)...)
	}
	return out
}

// a11yNotifyCenterNodes describes the open notification center: the header
// controls, its visible history rows, and the footer. The center does not
// own the keyboard sink, so the menu never carries 'f'; its selection is
// carried by the row states.
func a11yNotifyCenterNodes() []appkit.Node {
	clampNotifyCenterSel()
	out := []appkit.Node{{Depth: 1, Role: appkit.RoleMenu, Name: "Notifications",
		State: appkit.StateExpanded | appkit.StateFocused}}
	w, h := vi.ScanoutWidth, vi.ScanoutHeight
	if _, _, dw, _ := notifyCenterDNDRect(w, h); dw > 0 {
		out = append(out, appkit.Node{Depth: 2, Role: appkit.RoleButton,
			Name: notifyCenterDNDLabel()})
	}
	visible := notifyCenterVisibleRows(notifyCenterPanelHeight())
	clampNotifyCenterSel()
	if len(notifyCenter) == 0 {
		out = append(out, appkit.Node{Depth: 2, Role: appkit.RoleMenuItem,
			State: appkit.StateDisabled, Name: "No notifications"})
	}
	for i := 0; i < visible; i++ {
		idx := notifyCenterTop + i
		if idx >= len(notifyCenter) {
			break
		}
		e := notifyCenter[idx]
		name := e.source + ": " + e.text
		if e.sourceGone || tabs.index(e.tabID) < 0 {
			name += " [closed]"
		}
		rowState := appkit.State(0)
		if idx == notifyCenterSel {
			rowState = appkit.StateSelected
		}
		out = append(out, appkit.Node{Depth: 2, Role: appkit.RoleRow, State: rowState, Name: name})
		if e.progressBusy() {
			out = append(out, appkit.Node{Depth: 3, Role: appkit.RoleButton, Name: "Cancel"})
		}
	}
	out = append(out,
		appkit.Node{Depth: 2, Role: appkit.RoleButton, Name: "Clear all"},
		appkit.Node{Depth: 2, Role: appkit.RoleButton, Name: "Close"})
	return out
}

// seatChromeModal reports whether a seat-owned modal overlay holds
// exclusive seat input (derived from seatOverlays) — while one does, the
// rail's focused cell is the strip's selection ('s'), not the keys' owner ('f').
func seatChromeModal() bool {
	return overlayHasModal() || wdKeyActive
}

// seatA11yPublish stages the outline on a presented frame — like the
// seat's own paint markers, the file may only claim what actually
// flushed to the scanout. Identical bytes are not restaged.
func seatA11yPublish(presented bool) {
	if !presented {
		return
	}
	body := appkit.EncodeOutline(seatA11yOutline())
	if string(body) == seatA11yLast {
		return
	}
	if seatA11yWrite(appkit.A11ySeatPath, body) != 0 {
		return
	}
	seatA11yLast = string(body)
	vi.ConsoleLine(MarkerA11ySeat + vi.Itoa64(int64(seatA11yNodes(body))))
}

// seatA11yNodes counts the published body's node lines — every line but
// the header carries one node — so the marker reports what the file
// holds, encode truncation included, never the pre-encode count.
func seatA11yNodes(body []byte) int {
	n := 0
	for _, c := range body {
		if c == '\n' {
			n++
		}
	}
	if n > 0 {
		n--
	}
	return n
}

// seatA11yUnpublish drops the staged outline on a clean exit. A seat
// that is killed leaves the file behind — dead data either way, since
// no seat is up to read it against — but a graceful exit can still
// leave the share honest.
func seatA11yUnpublish() {
	_ = seatA11yDelete(appkit.A11ySeatPath)
	seatA11yLast = ""
}
