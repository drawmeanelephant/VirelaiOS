package main

// The M190d (#3239) menubar for a tty-bound front-end: F10 (the kernel's
// ESC[21~ spelling) engages the appkit menubar on the alternate screen —
// the same overlay idiom the M121c hints face uses. Menu rows return the
// action the caller performs through the SAME code paths the chords take:
// the byte verbs feed the line editor (identical to the typed control
// codes), find and hints re-enter their overlay sessions, profile rows
// ride the term-profile command's resolution and crash-safe write, and
// close takes the window path.
//
// Issue #3997 makes the control surface discoverable: the Profile menu is
// rebuilt from GOTERM-PROFILES.TXT at every open (the active settings
// record carries the same '*' marker the line command prints), search /
// copy / paste / hints name their existing chords, and the restart policy
// toggle persists term_restart through SETTINGS.TXT. Copy is a disabled
// discoverability row: selection copy is kernel chrome (ctrl+shift+c is
// consumed before the tty byte stream), so a bound app has no honest verb
// to fire for it. Paste fires for a CAP_CLIPBOARD principal and otherwise
// stands down honestly.

import (
	"os"

	"virelai/appkit"
	"virelai/rss/keys"
	"virelai/shlib"
	"virelai/tabapp"
	"virelai/vi"
	"virelai/vsys"
)

// menuAct is the verb a fired row asks runSession to perform after the
// menu disengages — the session owns side effects so a row's Action stays
// the same "decide, don't act" discipline the file manager's model holds.
type menuAct int

const (
	actNone menuAct = iota
	actHints
	actFind
	actEOF
	actInterrupt
	actPaste
	actEditLine
	actProfile
	actProfileNext
	actProfilePrev
	actRestartToggle
	actClose
)

// menuRequest is the row's decision: the verb plus the payload it chose
// (a profile name, or the restart target). Nothing outside runSession
// performs the effect.
type menuRequest struct {
	act     menuAct
	profile string
	restart string
}

// termMenuModel is the dynamic half of the bar, re-read every time the
// menu opens: the profile file in file order, the settings store's active
// profile, and the current restart policy.
type termMenuModel struct {
	profiles      []termProfile
	activeProfile string
	restartPolicy string
	canPaste      bool
}

var menuF10 = []byte("\x1b[21~")

// loadTermMenuModel re-reads the two stores the menu mirrors. An absent
// or invalid profile file is an empty list (the rows then say so), never
// a stale copy from an earlier open; settings parse failures keep the
// same defaults loadRestartPolicy documents.
func loadTermMenuModel() termMenuModel {
	var ps []termProfile
	if body, r := vi.ReadFileAll(profilesPath, profilesMax); r >= 0 {
		ps = parseProfiles(string(body))
	}
	settings := settingsBody()
	_, caps, principalOK := vi.Principal()
	return termMenuModel{
		profiles:      ps,
		activeProfile: shlib.SettingFromSettings(settings, "term_profile", ""),
		restartPolicy: restartPolicyFromSettings(settings),
		canPaste:      principalOK && caps&capClipboard != 0,
	}
}

// capClipboard is bit 2 of the principal's spawn-time mask (ADR 0007's
// M97g amendment): the programmatic clipboard slots admit it or the seat.
const capClipboard uint32 = 1 << 2

// restartToggleTarget is the single row's other end. Unknown values mean
// the documented stay default, so they toggle to exit rather than
// preserving junk as if it were a real state.
func restartToggleTarget(policy string) string {
	if policy == restartExit {
		return restartStay
	}
	return restartExit
}

// restartMenuLabel names both halves of the toggle in the direction the
// row will write. ASCII arrows stay inside the terminal's bitmap font.
func restartMenuLabel(policy string) string {
	if policy == restartExit {
		return "&Restart policy: exit -> stay"
	}
	return "&Restart policy: stay -> exit"
}

// profileMenuItems lays out the dynamic Profile menu: one apply row per
// profile in file order, the active settings record starred exactly like
// the line command's bare list, then the next/previous cycle rows. The
// actions decide only — the payload is the same name/next/prev vocabulary
// handleProfileCmd already resolves.
func profileMenuItems(req *menuRequest, ps []termProfile, active string) []appkit.MenuItem {
	items := make([]appkit.MenuItem, 0, len(ps)+2)
	for i := range ps {
		name := ps[i].name
		label := name
		if name == active {
			label = "*" + name
		}
		items = append(items, appkit.MenuItem{
			Label: label,
			Action: func() bool {
				req.act = actProfile
				req.profile = name
				return true
			},
		})
	}
	empty := len(ps) == 0
	if empty {
		items = append(items, appkit.MenuItem{Label: "No profiles", Disabled: true})
	}
	items = append(items,
		appkit.MenuItem{Label: "&Next profile", Disabled: empty,
			Action: func() bool { req.act = actProfileNext; return true }},
		appkit.MenuItem{Label: "Pre&vious profile", Disabled: empty,
			Action: func() bool { req.act = actProfilePrev; return true }},
	)
	return items
}

// buildTermBar lays the menubar out: every row names the chord whose code
// path it fires. File owns the session verbs (edit-line is the shell's
// ctrl-x ctrl-e path, EOF the line editor's ctrl-d), Edit the line and
// clipboard verbs (interrupt is ctrl-c, paste the terminal's
// ctrl-shift-v), View the '?' overlay and the ctrl+shift+g capture-ring
// find bar, Profile the dynamic profile store, and Terminal the
// term_restart persistence row.
func buildTermBar(req *menuRequest, model termMenuModel) appkit.MenuBar {
	restartTarget := restartToggleTarget(model.restartPolicy)
	var bar appkit.MenuBar
	bar.Menus = []appkit.Menu{
		{Title: "&File", Items: []appkit.MenuItem{
			{Label: "&Edit line in GOEDIT", Shortcut: "ctrl+x ctrl+e",
				Action: func() bool { req.act = actEditLine; return true }},
			{Label: "Send E&OF", Shortcut: "ctrl+d",
				Action: func() bool { req.act = actEOF; return true }},
			{Label: "&Close window", Shortcut: "exit",
				Action: func() bool { req.act = actClose; return true }},
		}},
		{Title: "&Edit", Items: []appkit.MenuItem{
			{Label: "&Interrupt line", Shortcut: "ctrl+c",
				Action: func() bool { req.act = actInterrupt; return true }},
			// Copy is kernel chrome: the kernel-owned selection never
			// reaches this process. Paste does have an app-side verb, but
			// M97g admits it only to CAP_CLIPBOARD principals; for anyone
			// else the row is present for chord discovery and stands down.
			{Label: "&Copy selection", Shortcut: "ctrl+shift+c", Disabled: true},
			{Label: "&Paste", Shortcut: "ctrl+shift+v", Disabled: !model.canPaste,
				Action: func() bool { req.act = actPaste; return true }},
		}},
		{Title: "&View", Items: []appkit.MenuItem{
			{Label: "Chord &hints", Shortcut: "?",
				Action: func() bool { req.act = actHints; return true }},
			{Label: "&Find in scrollback", Shortcut: "ctrl+shift+g",
				Action: func() bool { req.act = actFind; return true }},
		}},
		{Title: "&Profile", Items: profileMenuItems(req, model.profiles, model.activeProfile)},
		{Title: "&Terminal", Items: []appkit.MenuItem{
			{Label: restartMenuLabel(model.restartPolicy), Shortcut: "term_restart",
				Action: func() bool {
					req.act = actRestartToggle
					req.restart = restartTarget
					return true
				}},
		}},
	}
	return bar
}

// menuSession owns the tty while the menubar stands: paints the bar and
// the open menu on the alternate screen, drives the appkit state machine
// with the decoded byte stream, and returns the row's decision when one
// fires. in0 is the read chunk's tail after the F10 sequence — the rest
// of the gesture must not be dropped. Esc/F10 disengage with actNone; a
// window close still shuts down inside the loop like the hints face.
func menuSession(ta *tabapp.TabApp, ts *termState, fd uint32, in0 []byte) menuRequest {
	var req menuRequest
	model := loadTermMenuModel()
	bar := buildTermBar(&req, model)
	bar.Activate(0)
	cw, chh := vi.TerminalCell()
	cols, rows := tabapp.CellGrid(ta.W, ta.H, cw, chh)

	paint := func() {
		var b []byte
		b = append(b, "\x1b[?1049h\x1b[?25l\x1b[2J\x1b[H"...)
		// Bar row: titles left-to-right; the engaged/open title inverts.
		pos := 0
		for i, t := range bar.CellTitles() {
			for pos < t.X {
				b = append(b, ' ')
				pos++
			}
			if bar.Active && i == bar.Bar {
				b = append(b, "\x1b[7m"...)
			}
			b = append(b, ' ')
			b = append(b, t.Text...)
			b = append(b, ' ')
			if bar.Active && i == bar.Bar {
				b = append(b, "\x1b[0m"...)
			}
			pos = t.X + t.W
		}
		// The open menu plates below its title, dim rows for disabled
		// verbs, the hover row inverted.
		if x, w, mrows, ok := bar.CellMenu(cols); ok {
			for i, r := range mrows {
				b = append(b, "\x1b["...)
				b = append(b, vi.Itoa64(int64(2+i))...)
				b = append(b, ';')
				b = append(b, vi.Itoa64(int64(x+1))...)
				b = append(b, 'H')
				pad := w - len(r.Text)
				if pad < 0 {
					pad = 0
				}
				switch {
				case r.Hover && !r.Disabled:
					b = append(b, "\x1b[7m"...)
				case r.Disabled:
					b = append(b, "\x1b[2m"...)
				}
				b = append(b, r.Text...)
				for j := 0; j < pad; j++ {
					b = append(b, ' ')
				}
				b = append(b, "\x1b[0m"...)
			}
		}
		// Footer on the last grid row.
		b = append(b, "\x1b["...)
		b = append(b, vi.Itoa64(int64(rows))...)
		b = append(b, ";1H"...)
		b = append(b, "f10/esc close · arrows move · enter fires"...)
		writeTTY(ts, fd, b)
	}

	paint()
	vi.ConsoleLine("goterm: menubar open")
	if len(model.profiles) == 0 {
		vi.ConsoleLine("goterm: menubar profiles none")
	} else {
		vi.ConsoleLine("goterm: menubar profiles " + profileNamesMarked(model.profiles, model.activeProfile))
	}
	vi.ConsoleLine("goterm: menubar restart=" + model.restartPolicy)
	// M197d: the bar owns the keys — its subtree carries the focus
	// verdict while the session stands.
	a11yPublish(ta, menuOutline(&bar))

	var in [64]byte
	n := copy(in[:], in0)
	for req.act == actNone && bar.Active {
		ta.PollStateAsk()
		if n == 0 {
			n, _ = ts.input.read(fd, in[:])
		}
		if n > 0 {
			for n > 0 && req.act == actNone && bar.Active {
				ev, used := keys.Decode(in[:n])
				if used <= 0 {
					break
				}
				copy(in[:], in[used:n])
				n -= used
				k := appkit.KeyFromTTY(ev)
				if k.Usage == 0 && k.Rune == 0 {
					continue
				}
				bar.OnKey(k)
				a11yPublish(ta, menuOutline(&bar))
			}
			if req.act == actNone {
				paint()
			}
			continue
		}
		if ev, r, ok := vi.PollEventRaw(); ok {
			if ta.Dispatch(ev) == tabapp.ActionClosed {
				shutdown(ta, fd, 0)
			}
		} else if r < 0 {
			shutdown(ta, fd, 1)
		} else if n <= 0 {
			vi.Sleep(1)
		}
	}

	// Bytes after the row-firing key were read but not decoded; hand them
	// back in order so fast typing survives the overlay handoff.
	ts.input.unreadFront(in[:n])
	// Pop the alternate screen; the caller's repaint (or the fired verb's
	// own output) restores the session frame — and the outline's focus
	// returns to the line editor with it.
	writeTTY(ts, fd, []byte("\x1b[?1049l"))
	a11yPublish(ta, sessionOutline())
	return req
}

// menuPastePayload is the app-side spelling of the kernel's ctrl+shift+v
// push: when the editor's DECSET-2004 mode is on the clipboard bytes ride
// inside the same paste wrap, so embedded newlines remain one pending edit
// instead of submitting line by line. BRACKETED_PASTE=0 is the editor's own
// opt-out channel, so the row degrades to the same raw bytes the kernel
// delivers in that world.
func menuPastePayload(cb []byte) []byte {
	if os.Getenv("BRACKETED_PASTE") == "0" {
		return append([]byte{}, cb...)
	}
	out := make([]byte, 0, len(cb)+12)
	out = append(out, "[200~"...)
	out = append(out, cb...)
	out = append(out, "[201~"...)
	return out
}

// menuPerform runs the fired row's verb through the identical code path
// its chord or line command takes: the byte verbs feed the line editor
// (the typed control-code's own path — EditLine on ^X^E, EOF on ^D,
// cancel on ^C), paste feeds the clipboard's bytes in the same bracketed
// wrap the kernel's ctrl-shift-v push delivers, find/hints re-enter their
// overlay sessions, profile decisions ride handleProfileCmd's existing
// name/next/prev resolution and crash-safe write, restart rewrites
// term_restart through the same settings publish path, and close takes
// the window path.
func menuPerform(req menuRequest, ta *tabapp.TabApp, ts *termState, fd uint32, editor *shlib.Editor, handle func([]byte, shlib.EditEvent), policy *string) {
	switch req.act {
	case actHints:
		hintsSession(ta, ts, fd, editor)
	case actFind:
		findSession(ta, ts, fd, editor)
	case actEditLine:
		handle(editor.Feed([]byte{0x18, 0x05}))
	case actEOF:
		handle(editor.Feed([]byte{0x04}))
	case actInterrupt:
		handle(editor.Feed([]byte{0x03}))
	case actPaste:
		var cb [512]byte
		if n, rc := vsys.ClipboardGetInto(cb[:]); rc >= 0 && n > 0 {
			vi.ConsoleLine(markerMenuPaste + vi.Itoa64(int64(n)) + " bytes")
			handle(editor.Feed(menuPastePayload(cb[:n])))
		} else {
			vi.ConsoleLine("goterm: menubar paste refused rc=" + vi.Itoa64(rc))
		}
	case actProfile:
		handleProfileCmd(ts, ta, fd, editor, req.profile, false)
	case actProfileNext:
		handleProfileCmd(ts, ta, fd, editor, "next", false)
	case actProfilePrev:
		handleProfileCmd(ts, ta, fd, editor, "prev", false)
	case actRestartToggle:
		if applyRestartPolicy(ta, req.restart, policy) {
			linkNotice(ts, fd, editor, "goterm: restart policy "+req.restart)
		} else {
			linkNotice(ts, fd, editor, "goterm: restart write failed term_restart="+req.restart)
		}
	case actClose:
		shutdown(ta, fd, 0)
	}
}
