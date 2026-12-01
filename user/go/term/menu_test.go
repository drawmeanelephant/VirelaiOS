package main

import (
	"strings"
	"testing"

	"virelai/appkit"
)

// The Profile menu is a live projection of GOTERM-PROFILES.TXT: file
// order, the active settings record starred, and apply/next/previous rows
// that only decide — their payloads are the line command's existing
// vocabulary.
func TestProfileMenuItemsDynamicActiveAndActions(t *testing.T) {
	req := new(menuRequest)
	ps := []termProfile{{name: "dusk"}, {name: "day"}}
	items := profileMenuItems(req, ps, "day")
	if len(items) != 4 {
		t.Fatalf("profile rows = %d want 4: %+v", len(items), items)
	}
	labels := []string{items[0].Label, items[1].Label, items[2].Label, items[3].Label}
	want := []string{"dusk", "*day", "&Next profile", "Pre&vious profile"}
	for i := range want {
		if labels[i] != want[i] {
			t.Fatalf("label %d = %q want %q (%v)", i, labels[i], want[i], labels)
		}
	}

	items[0].Action()
	if req.act != actProfile || req.profile != "dusk" {
		t.Fatalf("apply decision = %+v want actProfile dusk", req)
	}
	*req = menuRequest{}
	items[1].Action()
	if req.act != actProfile || req.profile != "day" {
		t.Fatalf("second apply decision = %+v want actProfile day", req)
	}
	*req = menuRequest{}
	items[2].Action()
	if req.act != actProfileNext {
		t.Fatalf("next decision = %+v", req)
	}
	*req = menuRequest{}
	items[3].Action()
	if req.act != actProfilePrev {
		t.Fatalf("previous decision = %+v", req)
	}
}

// An empty profile store is honest: the menu says so and the cycle rows
// stand down rather than firing a command that can only refuse.
func TestProfileMenuItemsEmpty(t *testing.T) {
	items := profileMenuItems(new(menuRequest), nil, "")
	if len(items) != 3 || items[0].Label != "No profiles" {
		t.Fatalf("empty rows = %+v", items)
	}
	for i, it := range items {
		if !it.Disabled {
			t.Fatalf("empty row %d enabled: %+v", i, items)
		}
	}
}

// The control surface names the existing behaviors. Copy is a disabled
// discoverability row because the kernel owns terminal selection copy;
// paste fires when the principal holds CAP_CLIPBOARD and otherwise stands
// down. The other rows decide verbs the session can perform through
// existing paths.
func TestBuildTermBarControlSurface(t *testing.T) {
	req := new(menuRequest)
	bar := buildTermBar(req, termMenuModel{
		profiles:      []termProfile{{name: "dusk"}, {name: "day"}},
		activeProfile: "day",
		restartPolicy: restartStay,
		canPaste:      true,
	})
	titles := make([]string, 0, len(bar.Menus))
	for _, m := range bar.Menus {
		titles = append(titles, m.Title)
	}
	if got := strings.Join(titles, ","); got != "&File,&Edit,&View,&Profile,&Terminal" {
		t.Fatalf("menu titles = %q", got)
	}

	edit := bar.Menus[1].Items
	if len(edit) != 3 || edit[1].Label != "&Copy selection" ||
		edit[1].Shortcut != "ctrl+shift+c" || !edit[1].Disabled {
		t.Fatalf("copy row = %+v in %+v", edit[1], edit)
	}
	if edit[2].Label != "&Paste" || edit[2].Shortcut != "ctrl+shift+v" || edit[2].Disabled {
		t.Fatalf("paste row = %+v", edit[2])
	}
	edit[2].Action()
	if req.act != actPaste {
		t.Fatalf("paste decision = %+v", req)
	}
	*req = menuRequest{}
	noCap := buildTermBar(req, termMenuModel{restartPolicy: restartStay})
	if !noCap.Menus[1].Items[2].Disabled {
		t.Fatalf("paste row enabled without CAP_CLIPBOARD: %+v", noCap.Menus[1].Items[2])
	}

	view := bar.Menus[2].Items
	if len(view) != 2 || view[0].Label != "Chord &hints" ||
		view[1].Label != "&Find in scrollback" || view[1].Shortcut != "ctrl+shift+g" {
		t.Fatalf("view rows = %+v", view)
	}
	view[1].Action()
	if req.act != actFind {
		t.Fatalf("find decision = %+v", req)
	}

	profile := bar.Menus[3].Items
	if len(profile) != 4 || profile[0].Label != "dusk" || profile[1].Label != "*day" {
		t.Fatalf("dynamic profile rows = %+v", profile)
	}

	term := bar.Menus[4].Items
	if len(term) != 1 || term[0].Label != "&Restart policy: stay -> exit" ||
		term[0].Shortcut != "term_restart" {
		t.Fatalf("restart row = %+v", term)
	}
	*req = menuRequest{}
	term[0].Action()
	if req.act != actRestartToggle || req.restart != restartExit {
		t.Fatalf("restart decision = %+v want toggle to exit", req)
	}
}

func TestRestartToggleLabelsAndTargets(t *testing.T) {
	if got := restartToggleTarget(restartStay); got != restartExit {
		t.Fatalf("stay target = %q", got)
	}
	if got := restartToggleTarget(restartExit); got != restartStay {
		t.Fatalf("exit target = %q", got)
	}
	if got := restartMenuLabel(restartStay); got != "&Restart policy: stay -> exit" {
		t.Fatalf("stay label = %q", got)
	}
	if got := restartMenuLabel(restartExit); got != "&Restart policy: exit -> stay" {
		t.Fatalf("exit label = %q", got)
	}
}

// The restart merge is a canonical one-key edit: unrelated rows survive,
// duplicate term_restart rows cannot outvote the toggle, and an empty
// store still gets a valid row.
func TestApplyRestartPolicyBody(t *testing.T) {
	body := "#v2\nwm=none\nterm_restart=exit\nprompt=term> \nterm_restart=stay\n"
	got := applyRestartPolicyBody(body, restartStay)
	want := "#v2\nwm=none\nprompt=term> \nterm_restart=stay\n"
	if got != want {
		t.Fatalf("merged body = %q want %q", got, want)
	}
	if strings.Count(got, "term_restart=") != 1 {
		t.Fatalf("duplicate restart rows in %q", got)
	}
	if got := applyRestartPolicyBody("", restartExit); got != "term_restart=exit\n" {
		t.Fatalf("empty merged body = %q", got)
	}
}

// The menu's paste row spells the clipboard exactly like the kernel's
// ctrl+shift+v delivery: the payload is one DECSET-2004 region while
// bracketed paste is on, and raw bytes only under the editor's documented
// opt-out.
func TestMenuPastePayloadBracketed(t *testing.T) {
	t.Setenv("BRACKETED_PASTE", "")
	if got, want := string(menuPastePayload([]byte("echo a\necho b"))),
		"\x1b[200~echo a\necho b\x1b[201~"; got != want {
		t.Fatalf("bracketed payload = %q want %q", got, want)
	}
	t.Setenv("BRACKETED_PASTE", "0")
	if got, want := string(menuPastePayload([]byte("echo a"))), "echo a"; got != want {
		t.Fatalf("opt-out payload = %q want %q", got, want)
	}
}

// The VM gate drives the rows by mnemonic, not by row index. Pin that exact
// keyboard path here: title mnemonic opens the menu, row mnemonic or Enter
// fires the decision, and the bar disengages for runSession to perform it.
func TestMenuBarMnemonicChoreography(t *testing.T) {
	req := new(menuRequest)
	bar := buildTermBar(req, termMenuModel{
		profiles:      []termProfile{{name: "dusk"}, {name: "day"}},
		activeProfile: "day",
		restartPolicy: restartStay,
		canPaste:      true,
	})
	rkey := func(r rune) appkit.Key { return appkit.Key{Rune: r} }
	enter := appkit.Key{Usage: 0x28}

	bar.Activate(0)
	bar.OnKey(rkey('e'))
	if !bar.Open || bar.Bar != 1 {
		t.Fatalf("e did not open Edit: %+v", bar)
	}
	bar.OnKey(rkey('p'))
	if req.act != actPaste || bar.Active || bar.Open {
		t.Fatalf("paste mnemonic = req %+v bar %+v", req, bar)
	}

	*req = menuRequest{}
	bar.Activate(0)
	bar.OnKey(rkey('e'))
	bar.OnKey(rkey('i'))
	if req.act != actInterrupt || bar.Active || bar.Open {
		t.Fatalf("interrupt mnemonic = req %+v bar %+v", req, bar)
	}

	*req = menuRequest{}
	bar.Activate(0)
	bar.OnKey(rkey('v'))
	bar.OnKey(rkey('f'))
	if req.act != actFind || bar.Active || bar.Open {
		t.Fatalf("find mnemonic = req %+v bar %+v", req, bar)
	}

	*req = menuRequest{}
	bar.Activate(0)
	bar.OnKey(rkey('p'))
	bar.OnKey(enter)
	if req.act != actProfile || req.profile != "dusk" || bar.Active || bar.Open {
		t.Fatalf("profile enter = req %+v bar %+v", req, bar)
	}

	*req = menuRequest{}
	bar.Activate(0)
	bar.OnKey(rkey('p'))
	bar.OnKey(rkey('n'))
	if req.act != actProfileNext || bar.Active || bar.Open {
		t.Fatalf("next mnemonic = req %+v bar %+v", req, bar)
	}

	*req = menuRequest{}
	bar.Activate(0)
	bar.OnKey(rkey('p'))
	bar.OnKey(rkey('v'))
	if req.act != actProfilePrev || bar.Active || bar.Open {
		t.Fatalf("previous mnemonic = req %+v bar %+v", req, bar)
	}

	*req = menuRequest{}
	bar.Activate(0)
	bar.OnKey(rkey('t'))
	bar.OnKey(rkey('r'))
	if req.act != actRestartToggle || req.restart != restartExit || bar.Active || bar.Open {
		t.Fatalf("restart mnemonic = req %+v bar %+v", req, bar)
	}
}

// The input handoff is ordered across overlay boundaries: unread bytes
// from the older chunk go ahead of backlog that was never decoded.
func TestTTYInputUnreadFrontPreservesOrder(t *testing.T) {
	var in ttyInput
	in.unreadFront([]byte("abcdef"))
	buf := make([]byte, 2)
	n, _ := in.read(0, buf)
	if n != 2 || string(buf) != "ab" {
		t.Fatalf("first read = %d %q", n, buf)
	}
	in.unreadFront(buf[1:n])
	got := make([]byte, 5)
	n, _ = in.read(0, got)
	if n != 5 || string(got) != "bcdef" {
		t.Fatalf("ordered reread = %d %q want bcdef", n, got)
	}
}
