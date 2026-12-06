package main

import (
	"virelai/settings"
	"virelai/vi"
)

const startupTerminalBin = "GOTERM.ELF"

var startupTerminal struct {
	pid         uint8
	window      uint32
	startedTick uint64
	presented   bool
}

func startWorkspace(state sessionLoadState, wm string, file settings.File) bool {
	if !firstBootWorkspace(state, wm) || anotherGuestProgram() {
		return false
	}
	if !demoMode && !restoreWitnessMode && file.StartupView() == settings.StartupAuto && startTerminal() {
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
	startupTerminal.startedTick = seatTick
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
	viewport := ContentRect(uint32(vi.ScanoutWidth), uint32(vi.ScanoutHeight))
	if startupTerminal.window != 0 && !applyRect(startupTerminal.window, viewport) {
		return false
	}
	vi.ConsoleLine("gotabwm: startup terminal rect x=" + vi.Itoa64(int64(viewport.X)) +
		" y=" + vi.Itoa64(int64(viewport.Y)) +
		" w=" + vi.Itoa64(int64(viewport.W)) +
		" h=" + vi.Itoa64(int64(viewport.H)))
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
	startupTerminal.startedTick = 0
	startupTerminal.presented = false
}

func startupTerminalTick(ticks uint64) {
	if startupTerminal.pid != 0 && startupTerminal.window == 0 &&
		(ticks-startupTerminal.startedTick >= launchPendingTicks || !procsAlive(startupTerminal.pid)) {
		startupTerminalLost("no window")
	}
}

func presentStartupTerminal() {
	if startupTerminal.window != 0 && !startupTerminal.presented {
		startupTerminal.presented = true
		vi.ConsoleLine("gotabwm: startup terminal presented")
	}
}
