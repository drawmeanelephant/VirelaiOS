package main

import (
	"testing"

	"virelai/settings"
	"virelai/vi"
)

func TestWelcomeReturnAfterVisitingAnotherTab(t *testing.T) {
	for _, reused := range []bool{false, true} {
		resetSeatForTest(t)
		tabs.OpenTab(4, "Term")
		rpcBindings[4] = rpcBinding{pid: 22, token: 1}
		tabs.openTab(5, "Welcome", welcomeBin)
		tabs.FocusTab(5)
		tabs.OpenTab(6, "Help")
		tabs.FocusTab(6)
		tabs.FocusTab(5)
		want := uint32(4)
		if reused {
			tabs.CloseTab(4)
			tabs.OpenTab(4, "Replacement")
			rpcBindings[4] = rpcBinding{pid: 23, token: 2}
			want = 6
		}
		tabs.CloseTab(5)
		if got, ok := tabs.Focused(); !ok || got != want {
			t.Fatalf("focus after tour = %d, want %d (reused=%v)", got, want, reused)
		}
	}
}

func TestInvitationTargets(t *testing.T) {
	resetSeatForTest(t)
	startupTerminal.pid = 22
	startupTerminalDeclared(22, 4)
	old := execApp
	defer func() { execApp = old }()
	calls := 0
	execApp = func(bin string, _ ...string) (int64, error) {
		if bin != welcomeBin {
			t.Fatal(bin)
		}
		calls++
		return 23, nil
	}
	r := invitationRect(1280, 720)
	tour, dismiss := invitationTargets(r)
	press := func(x int) { handleRailSashPanePointer(ptrSample{px: uint32(x), py: uint32(r.Y), down: true}) }
	startupTerminal.missingWelcome = true
	press(tour.X)
	startupTerminal.missingWelcome = false
	press(tour.X + tour.W)
	press(dismiss.X - 1)
	if calls != 0 || startupTerminal.invitation.Suppressed() {
		t.Fatal("inactive target activated")
	}
	press(tour.X + tour.W - 1)
	press(tour.X)
	if calls != 1 || startupTerminal.invitation.Suppressed() {
		t.Fatal("tour did not open exactly once without dismissal")
	}
}

func TestInvitationOnlyForDeclaredStarter(t *testing.T) {
	resetSeatForTest(t)
	startupTerminal.pid = 22
	if invitationRect(1280, 720).W != 0 {
		t.Fatal("offered on launch alone")
	}
	startupTerminalDeclared(22, 4)
	r := invitationRect(1280, 720)
	if r.W == 0 || !handleRailSashPanePointer(ptrSample{px: uint32(r.X + r.W - 1), py: uint32(r.Y + 2), down: true}) {
		t.Fatal("missing or unclickable hint")
	}
	if invitationRect(1280, 720).W != 0 || startupTerminal.window != 4 {
		t.Fatal("dismissal did not leave a quiet startup Terminal")
	}
}

func TestStartupTerminalWritesSessionOnlyWhenEnteringDesktop(t *testing.T) {
	resetSeatForTest(t)
	_, restoreRects := rectRecorder()
	defer restoreRects()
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

func TestFailedRestorePreservesSessionUnderEitherStartupPreference(t *testing.T) {
	for _, view := range []string{settings.StartupAuto, settings.StartupDesktop} {
		t.Run(view, func(t *testing.T) {
			resetSeatForTest(t)
			raw := seedSessionFile(t, 0, Tab{Title: "Missing", Bin: "MISSING.ELF"})
			execed, _ := reexecEnv(t, raw, map[string]bool{"MISSING.ELF": true})
			var log sessionWriteLog
			log.install(t)
			file := settings.File{Rows: []settings.Setting{{Key: settings.StartupViewKey, Val: view}}}
			startWorkspace(loadSession(), "gotabwm", file)
			if len(*execed) != 0 || len(log.writes) != 0 {
				t.Fatalf("failed restore launched a starter or rewrote the session: execs=%v, writes=%d", *execed, len(log.writes))
			}
		})
	}
}

func TestStartupTerminalCrashReportsReceiptAndLeavesRecoveryToUser(t *testing.T) {
	resetSeatForTest(t)
	lines := crashMarkerLog(t)
	fakeExitStatus(t, 139, true)
	readWindowName = func(uint8) (string, bool) { return "", false }
	var snapshots []string
	fakeCtl(t, &snapshots, 0, "")
	var launches []string
	execApp = func(bin string, _ ...string) (int64, error) {
		launches = append(launches, bin)
		return 22, nil
	}
	if !startTerminal() || !tabs.OpenTab(4, "Term") {
		t.Fatal("open startup Terminal")
	}
	startupTerminalDeclared(22, 4)
	rpcBindings[4] = rpcBinding{pid: 22, token: 1}
	launcherWindowEvent(vi.Event{Kind: vi.EvWmWindow, Flags: 4 | 1<<13})
	crashRestartTick()

	if !hasLine(*lines, MarkerCrash+"id=4 pid=22 status=139") {
		t.Fatalf("missing crash receipt: %v", *lines)
	}
	if tabs.Count() != 0 || startupTerminal.window != 0 || len(snapshots) != 0 || len(launches) != 1 {
		t.Fatalf("crash recovery changed the saved workspace or relaunched the app: snapshots=%v, launches=%v", snapshots, launches)
	}
}

func TestStartupTerminalGetsFullDeclareBudgetFromLaunch(t *testing.T) {
	resetSeatForTest(t)
	execApp = func(string, ...string) (int64, error) { return 22, nil }
	procsAlive = func(uint8) bool { return true }
	seatTick = 100
	if !startTerminal() {
		t.Fatal("launch startup Terminal")
	}
	startupTerminalTick(100 + launchPendingTicks - 1)
	if startupTerminal.pid != 22 {
		t.Fatal("terminal launch expired before its declaration budget elapsed")
	}
	startupTerminalTick(100 + launchPendingTicks)
	if startupTerminal.pid != 0 {
		t.Fatal("terminal launch stayed pending after its declaration budget elapsed")
	}
}
