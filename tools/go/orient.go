// Host-only cold launch forecast. session.sh supplies the staging plan.
package main

import (
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"

	"virelai/settings"
)

// Never follow a startup file into a device, pipe or another credential file.
func read(path string, limit int) ([]byte, error) {
	info, err := os.Lstat(path)
	if err != nil {
		return nil, err
	}
	if !info.Mode().IsRegular() || info.Size() > int64(limit) {
		return nil, os.ErrInvalid
	}
	f, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer f.Close()
	return io.ReadAll(io.LimitReader(f, int64(limit)))
}

// Recognize only the launcher's single-command files, not shell programs.
func startup(rc string) string {
	mode := "default"
	for _, line := range strings.Split(strings.ReplaceAll(rc, "\r", "\n"), "\n") {
		line = strings.TrimSpace(line)
		if line == "" || strings.HasPrefix(line, "#") {
			continue
		}
		if mode != "default" {
			return "custom"
		}
		switch line {
		case "tabwm start":
			mode = "tabwm"
		case "wnd start":
			mode = "wnd"
		default:
			return "custom"
		}
	}
	return mode
}

func main() {
	root, share, mode, seat, terminal := os.Args[1], os.Args[2], os.Args[3], os.Args[4], os.Args[5]
	if !filepath.IsAbs(share) {
		share = filepath.Join(root, share)
	}
	reason := "new .virelairc"
	rc, err := read(filepath.Join(share, ".virelairc"), 2048)
	switch {
	case err == nil:
		mode = startup(string(rc))
		reason = "existing .virelairc takes precedence over staging"
	case !os.IsNotExist(err):
		mode = "custom"
	case mode == "wnd":
		reason += ", VIRELAI_SESSION_NO_TABWM=1"
	case mode == "tabwm":
		reason += ", Go seat staging disabled or incomplete"
	default:
		fmt.Println("New share startup: if GOTABWM or GOSH cannot be staged, expect Zig TABWM instead.")
	}
	switch mode {
	case "custom":
		fmt.Println("Manager and workspace unknown: inspect custom or unreadable .virelairc locally.")
		return
	case "wnd":
		fmt.Printf("Likely: classic WND floating desktop (%s).\n", reason)
		return
	case "tabwm":
		fmt.Printf("Likely: Zig TABWM tabbed desktop (%s).\n", reason)
		return
	}

	var file settings.File
	body, err := read(filepath.Join(share, filepath.Base(settings.Path)), settings.MaxBody)
	if err == nil {
		var ok bool
		file.Rows, ok = settings.Parse(body)
		if !ok {
			err = os.ErrInvalid
		}
	}
	if err != nil && !os.IsNotExist(err) {
		fmt.Println("Manager and workspace uncertain: check SETTINGS.TXT format and permissions.")
		return
	}
	source := "SETTINGS.TXT"
	if _, saved := settings.Get(file.Rows, "wm"); !saved {
		source = "compiled default"
	}
	wm, _ := file.Effective("wm")
	switch wm {
	case "tabwm":
		fmt.Printf("Likely: Zig TABWM tabbed desktop (%s wm=tabwm).\n", source)
	case "none":
		fmt.Println("No automatic manager: serial console (SETTINGS.TXT wm=none).")
	case "gotabwm":
		fmt.Printf("Likely: Go desktop (%s wm=gotabwm).\n", source)
		_, tabs := os.Lstat(filepath.Join(share, "SESSION.TABS"))
		switch {
		case seat == "missing":
			fmt.Println("Workspace uncertain: check GOTABWM.ELF availability before launch.")
		case tabs == nil:
			fmt.Println("Workspace: SESSION.TABS takes priority. Restore is not guaranteed.")
		case !os.IsNotExist(tabs):
			fmt.Println("Workspace uncertain: check SESSION.TABS permissions.")
		case file.StartupView() == settings.StartupDesktop:
			fmt.Println("Workspace: Desktop (startup_view=desktop).")
		case terminal == "missing":
			fmt.Println("Workspace: Desktop (GOTERM.ELF unavailable).")
		default:
			fmt.Println("Workspace: Terminal first (startup_view=auto), Desktop if Terminal cannot start.")
		}
	default:
		fmt.Println("No automatic manager: check the unrecognized wm in SETTINGS.TXT.")
	}
}
