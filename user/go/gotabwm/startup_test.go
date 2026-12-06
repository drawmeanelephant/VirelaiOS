package main

import (
	"testing"

	"virelai/settings"
	"virelai/vi"
)

func TestTerminalFirstRequiresAFreshLiveGoSeat(t *testing.T) {
	desktop := settings.File{Rows: []settings.Setting{
		{Key: settings.StartupViewKey, Val: settings.StartupDesktop},
	}}
	for _, tt := range []struct {
		name  string
		state sessionLoadState
		wm    string
		pref  settings.File
		demo  bool
		want  bool
	}{
		{"fresh", sessionMissing, "gotabwm", settings.File{}, false, true},
		{"explicit desktop", sessionMissing, "gotabwm", desktop, false, false},
		{"saved session", sessionRestored, "gotabwm", settings.File{}, false, false},
		{"bad session", sessionCorrupt, "gotabwm", settings.File{}, false, false},
		{"failed restore", sessionEmpty, "gotabwm", settings.File{}, false, false},
		{"shim", sessionMissing, "none", settings.File{}, false, false},
		{"Zig seat", sessionMissing, "tabwm", settings.File{}, false, false},
		{"demo", sessionMissing, "gotabwm", settings.File{}, true, false},
	} {
		t.Run(tt.name, func(t *testing.T) {
			if got := terminalFirst(tt.state, tt.wm, tt.pref, tt.demo); got != tt.want {
				t.Fatalf("terminal-first = %v, want %v", got, tt.want)
			}
		})
	}

	var strip TabStrip
	_, state := restoreSessionBytes(&strip, nil, -vi.ErrEACCES)
	if state != sessionCorrupt {
		t.Fatalf("unreadable session classified as %v", state)
	}
}

func TestStartupTerminalWritesSessionOnlyWhenEnteringDesktop(t *testing.T) {
	resetSeatForTest(t)
	var log sessionWriteLog
	log.install(t)
	startupTerminal.pid = 22
	if !tabs.OpenTab(4, "Term") {
		t.Fatal("open Terminal")
	}
	startupTerminalDeclared(22, 4)
	noteSessionMutation()
	if len(log.writes) != 0 {
		t.Fatal("startup Terminal created a desktop session")
	}
	if !showStartupDesktop() || startupTerminal.window != 0 || len(log.writes) != 1 {
		t.Fatalf("Desktop did not persist the open Terminal: %+v", log.writes)
	}
	if showStartupDesktop() || len(log.writes) != 1 {
		t.Fatal("a repeated Desktop action rewrote the session")
	}
}
