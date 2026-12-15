package shlib

import (
	"strings"
	"testing"

	"virelai/appcatalog"
	"virelai/desktop"
)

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
