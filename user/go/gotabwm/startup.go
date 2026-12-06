package main

import (
	"virelai/settings"
	"virelai/vi"
)

const startupTerminalBin = "GOTERM.ELF"

var startupTerminal struct {
	pid       uint8
	window    uint32
	presented bool
}

func terminalFirst(state sessionLoadState, wm string, file settings.File, testSeat bool) bool {
	return state == sessionMissing && wm == "gotabwm" && !testSeat && file.StartupView() == settings.StartupAuto
}

func startWorkspace(state sessionLoadState, wm string, file settings.File) bool {
	if !firstBootWorkspace(state, wm) || anotherGuestProgram() {
		return false
	}
	desktopFixture := demoMode || restoreWitnessMode
	if state == sessionEmpty && !desktopFixture && file.StartupView() == settings.StartupAuto {
		// A failed re-exec still has a saved session. Leave the desktop
		// usable without overwriting the file with automatic starter tabs.
		return false
	}
	if terminalFirst(state, wm, file, desktopFixture) && startTerminal() {
		return false
	}

	_, err := vi.Exec("GOSH.ELF")
	if err == nil {
		vi.ConsoleLine(MarkerFirstBootWorkspace)
	} else {
		vi.ConsoleLine("gotabwm: first-boot workspace failed " + err.Error())
	}
	if !demoMode {
		if _, err := execApp(welcomeBin); err == nil {
			vi.ConsoleLine(MarkerWelcomeTour)
		} else {
			vi.ConsoleLine("gotabwm: welcome tour failed " + err.Error())
		}
	}
	return err == nil
}

func startTerminal() bool {
	pid, err := execApp(startupTerminalBin)
	if err != nil || pid <= 0 || pid > 255 {
		startupTerminalLost("launch")
		return false
	}
	startupTerminal.pid = uint8(pid)
	return true
}

func startupTerminalDeclared(pid uint8, window uint32) {
	if startupTerminal.pid == 0 {
		return
	}
	if pid == startupTerminal.pid && startupTerminal.window == 0 {
		startupTerminal.window = window
		return
	}
	if window != startupTerminal.window {
		showStartupDesktop()
	}
}

func showStartupDesktop() bool {
	if startupTerminal.pid == 0 {
		return false
	}
	clearStartupTerminal()
	vi.ConsoleLine("gotabwm: startup desktop")
	noteSessionMutation()
	return true
}

func startupTerminalLost(reason string) {
	clearStartupTerminal()
	vi.ConsoleLine("gotabwm: startup terminal lost " + reason)
	// The desktop's Apps button remains available even with notifications off.
	notifyPush(0, "Terminal: open from Apps", compositeClock)
}

func clearStartupTerminal() {
	startupTerminal.pid = 0
	startupTerminal.window = 0
	startupTerminal.presented = false
}

func startupTerminalTick(ticks uint64) {
	if startupTerminal.pid != 0 && startupTerminal.window == 0 &&
		(ticks >= launchPendingTicks || !procsAlive(startupTerminal.pid)) {
		startupTerminalLost("no window")
	}
}

func presentStartupTerminal() {
	if startupTerminal.window != 0 && !startupTerminal.presented {
		startupTerminal.presented = true
		vi.ConsoleLine("gotabwm: startup terminal presented")
	}
}
