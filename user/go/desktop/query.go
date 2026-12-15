// Package desktop reports what a guest client can observe without taking focus.
package desktop

import (
	"strings"

	"virelai/appcatalog"
	"virelai/chords"
	"virelai/vi"
)

type Manager string

const (
	Unknown Manager = "unknown"
	None    Manager = "none"
	Go      Manager = "GOTABWM"
	Zig     Manager = "TABWM"
	Wnd     Manager = "WND"
)

// Snapshot describes the current seat, not its startup history. Neither
// a live Terminal nor SESSION.TABS tells a client how this seat started.
type Snapshot struct {
	Manager  Manager
	Launcher string
	Switch   string
	Apps     []appcatalog.AppEntry
}

func Query() Snapshot {
	return query(vi.WmctlSeatPid, vi.Procs, vi.ReadFileAll, vi.FileExists)
}

func query(
	seat func() int64,
	procs func([]vi.ProcRow) (int, int64),
	read func(string, int) ([]byte, int64),
	exists func(string) bool,
) Snapshot {
	pid := seat()
	if pid == -vi.ErrENOENT {
		return Snapshot{Manager: None}
	}
	if pid <= 0 {
		return Snapshot{Manager: Unknown}
	}
	s := Snapshot{Manager: identify(pid, procs)}
	switch s.Manager {
	case Go:
		for _, row := range chords.Global.SeatRows() {
			if row.Action == "launcher" {
				s.Launcher = row.Chord.String()
				break
			}
		}
	case Zig, Wnd:
		s.Switch = "Alt+Tab"
	default:
		return s
	}
	if data, rc := read(appcatalog.Path, appcatalog.MaxBytes); rc >= 0 {
		for _, app := range appcatalog.Parse(string(data)) {
			// Only offer onboarding targets that can be opened by name
			// alone. A reserved catalogue row need not have a binary.
			switch app.Bin {
			case "GOFILES.ELF", "GOWELCOME.ELF", "GOTERM.ELF", "GOHELP.ELF", "GOSET.ELF", "GOSTORE.ELF":
				if len(app.Args) == 0 && exists("/host/"+app.Bin) {
					s.Apps = append(s.Apps, app)
				}
			}
		}
	}
	if seat() != pid {
		return Snapshot{Manager: Unknown}
	}
	return s
}

func identify(pid int64, procs func([]vi.ProcRow) (int, int64)) Manager {
	rows := make([]vi.ProcRow, 64)
	// Like vi.WmPeers, retry a snapshot with a missing or blank seat row.
	for attempt := 0; attempt < 2; attempt++ {
		n, rc := procs(rows)
		if rc < 0 {
			break
		}
		for _, row := range rows[:n] {
			if row.PID != uint64(pid) || row.State != vi.ProcRunning {
				continue
			}
			switch row.Name() {
			case "GOTABWM.ELF":
				return Go
			case "TABWM.BIN":
				return Zig
			case "WND.BIN":
				return Wnd
			}
		}
	}
	return Unknown
}

func (s Snapshot) Help() string {
	var b strings.Builder
	b.WriteString("Desktop: " + string(s.Manager) + "\n")
	if s.Launcher != "" {
		b.WriteString(s.Launcher + " opens the app launcher.\n")
	}
	if s.Switch != "" {
		b.WriteString(s.Switch + " switches windows.\n")
	}
	for _, app := range s.Apps {
		b.WriteString(app.Label + ": exec " + app.Bin + "\n")
	}
	b.WriteString("Type help for shell commands or pwd to see your directory.\n")
	return b.String()
}
