package desktop

import (
	"strings"
	"testing"

	"virelai/vi"
)

func TestDesktopHelp(t *testing.T) {
	files := map[string]string{
		"/host/SETTINGS.TXT": "#v2\nwm=gotabwm\n",
		"/host/APPS.TXT":     "GOFILES.ELF | Files\nGOWELCOME.ELF | Welcome\nGOHELP.ELF | Help | h | dock=false | v=bad\n",
		"/host/GOFILES.ELF":  "present",
		"/host/GOHELP.ELF":   "invalid catalogue row",
		"/host/GOTERM.ELF":   "not catalogued",
	}
	read := func(path string, max int) ([]byte, int64) {
		if path != "/host/APPS.TXT" {
			t.Fatalf("unexpected read of %s", path)
		}
		return []byte(files[path]), int64(len(files[path]))
	}
	exists := func(path string) bool { _, ok := files[path]; return ok }
	procs := func(dst []vi.ProcRow) (int, int64) {
		for i, name := range []string{"GOTABWM.ELF", "TABWM.BIN", "WND.BIN", "OTHER.BIN"} {
			dst[i] = vi.ProcRow{PID: uint64(i + 1), State: vi.ProcRunning}
			copy(dst[i].NameBuf[:], name)
		}
		return 4, 4
	}
	for _, tc := range []struct {
		pid  int64
		want Manager
	}{
		{1, Go}, {2, Zig}, {3, Wnd}, {4, Unknown}, {5, Unknown},
		{-vi.ErrENOENT, None}, {-vi.ErrENOSYS, Unknown}, {0, Unknown},
	} {
		got := query(func() int64 { return tc.pid }, procs, read, exists)
		text := got.Help()
		wantApps := 0
		if tc.want != Unknown && tc.want != None {
			wantApps = 1
		}
		if got.Manager != tc.want || strings.Contains(text, "ctrl+space") != (tc.want == Go) ||
			strings.Contains(text, "Alt+Tab") != (tc.want == Zig || tc.want == Wnd) ||
			strings.Contains(text, "Files: exec GOFILES.ELF") != (wantApps == 1) ||
			strings.Count(text, "exec ") != wantApps || !strings.Contains(text, "pwd") {
			t.Errorf("seat %d: want %s, got %s", tc.pid, tc.want, text)
		}
	}
	pid := int64(1)
	got := query(func() int64 { return pid }, procs, read, func(string) bool { pid = 2; return true })
	if got.Manager != Unknown || len(got.Apps) != 0 || got.Launcher != "" {
		t.Fatalf("seat changed during query: %+v", got)
	}
}
