package main

import (
	"strings"
	"testing"

	"virelai/vi"
)

func TestStorageLocations(t *testing.T) {
	host := vi.Mount{Name: "host", Kind: vi.MountKindShare, State: vi.MountMounted}
	disk := vi.Mount{Name: "disk", Kind: vi.MountKindVLFS, State: vi.MountMounted}
	locked := disk
	locked.State, locked.Sealed = vi.MountNotMounted, true
	ro := host
	ro.ReadOnly = true
	for _, tc := range []struct {
		name string
		rows []vi.Mount
		rc   int64
		want string
	}{
		{"profile", []vi.Mount{disk, host}, 0, "/host: Mac share; /disk: persistent guest disk"},
		{"locked", []vi.Mount{ro, locked}, 0, "/host: Mac share (read-only); /disk: not mounted"},
		{"missing", []vi.Mount{host}, 0, "/host: Mac share; /disk: persistence unknown"},
		{"failed", []vi.Mount{host, disk}, -1, "/host: persistence unknown; /disk: persistence unknown"},
		{"no share", []vi.Mount{{Name: "host", Kind: vi.MountKindShare}, disk}, 0, "/host: not mounted; /disk: persistent guest disk"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			if got := storageTopic(tc.rows, tc.rc).Blurb; got != tc.want {
				t.Fatalf("got %q, want %q", got, tc.want)
			}
		})
	}
}

func TestStorageGuide(t *testing.T) {
	m := testModel()
	key(&m, runeKey('/'))
	for _, r := range "storage" {
		key(&m, runeKey(r))
	}
	key(&m, kEnter)
	key(&m, kEnter)
	if m.mode != modeDetail {
		t.Fatal("storage search did not open a detail page")
	}
	page := strings.Join(m.renderDetail(), "\n")
	for _, want := range []string{"persistence unknown", "Save writes", "Workspace restore", "temporary", "Cmd-Q"} {
		if !strings.Contains(page, want) {
			t.Errorf("missing %q in native detail page:\n%s", want, page)
		}
	}
	key(&m, kEsc)
	if m.quit || m.mode != modeBrowse {
		t.Fatal("leaving storage should return to Help")
	}
}
