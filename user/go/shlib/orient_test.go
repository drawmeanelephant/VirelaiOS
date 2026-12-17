package shlib

import (
	"strings"
	"testing"

	"virelai/appcatalog"
	"virelai/desktop"
)

func TestOrientHelp(t *testing.T) {
	h := newFakeHost()
	run, sh := session(h)
	if run("orient help") != 0 || !strings.Contains(h.outString(), "Help unavailable") ||
		!strings.Contains(h.outString(), "Lost window") || run("echo still-here") != 0 ||
		!strings.Contains(h.outString(), "still-here") {
		t.Fatal(h.outString())
	}
	seat := desktop.Snapshot{Manager: desktop.Go, Launcher: "AppsKey", Apps: []appcatalog.AppEntry{
		{Bin: "GOHELP.ELF", Label: "Help"}, {Bin: "GOSET.ELF", Label: "Preferences"},
		{Bin: "GOTERM.ELF", Label: "Console"}, {Bin: "GOWELCOME.ELF", Label: "Welcome"},
	}}
	c := &cmdCtx{sh: sh, args: []string{"help"}, out: h.Out}
	h.out = nil
	if orient(c, seat) != 0 || len(h.externArgs) != 1 || h.externArgs[0][0] != "GOHELP.ELF" || h.waitCalls != 0 {
		t.Fatal("expected one nonblocking Help launch", h.externArgs)
	}
	h.missing = map[string]bool{"GOHELP.ELF": true}
	if orient(c, seat) != 0 {
		t.Fatal("failed launch should fall back to shell guides")
	}
	for _, want := range []string{"Help unavailable", "AppsKey", "type Console", "type Preferences", "orient start", "switch windows"} {
		if !strings.Contains(h.outString(), want) {
			t.Errorf("missing %q in %s", want, h.outString())
		}
	}
}

func TestRecoveryUnavailableActions(t *testing.T) {
	for _, seat := range []desktop.Snapshot{
		{Manager: desktop.None}, {Manager: desktop.Unknown}, {Manager: desktop.Go},
		{Manager: desktop.Zig, Switch: "SwitchKey"}, {Manager: desktop.Wnd, Switch: "SwitchKey"},
	} {
		var body string
		for _, row := range RecoveryGuides(seat) {
			body += row.Blurb + row.Notes
		}
		for _, unavailable := range []string{"open Apps", "orient start", "exec ", "click the theme", "Ctrl+Space"} {
			if strings.Contains(body, unavailable) {
				t.Errorf("%s offered %q", seat.Manager, unavailable)
			}
		}
		if seat.Switch != "" && !strings.Contains(body, seat.Switch) {
			t.Errorf("missing observed switch key for %s", seat.Manager)
		}
	}
}

func TestOrient(t *testing.T) {
	h := newFakeHost()
	run, sh := session(h)
	if run("help orient") != 0 || !strings.Contains(h.outString(), "orient [start]") || run("orient typo") != 2 {
		t.Fatal(h.outString())
	}
	h.out = nil
	c := &cmdCtx{sh: sh, out: h.Out}
	seat := desktop.Snapshot{Manager: desktop.Go, Launcher: "Ctrl+Space", Apps: []appcatalog.AppEntry{{Bin: "GOWELCOME.ELF", Label: "Welcome"}}}
	if orient(c, seat) != 0 || !strings.Contains(h.outString(), "orient start") || len(h.externArgs) != 0 {
		t.Fatal("expected a read-only offer", h.outString(), h.externArgs)
	}
	c.args = []string{"start"}
	if orient(c, seat) != 0 || len(h.externArgs) != 1 || h.externArgs[0][0] != "GOWELCOME.ELF" || h.waitCalls != 0 {
		t.Fatal("expected one nonblocking launch", h.externArgs)
	}
	for _, unavailable := range []desktop.Snapshot{{Manager: desktop.Go, Launcher: "Ctrl+Space"}, {Manager: desktop.Wnd, Switch: "Alt+Tab"}} {
		h.out = nil
		if orient(c, unavailable) == 0 || !strings.Contains(h.outString(), "help") || len(h.externArgs) != 1 {
			t.Fatal("missing fallback", h.outString())
		}
	}
}
