package main

import (
	"bytes"
	"maps"
	"strings"
	"testing"
	"unsafe"

	"virelai/vi"
)

func TestDownloadPublication(t *testing.T) {
	const live = "/host/WEB-DL-pic.qoi"
	body := bytes.Repeat([]byte("picture"), 1600)
	for _, fault := range []string{"success", "cancel", "collision", "write", "overcount", "sync", "replace", "lost reply"} {
		t.Run(fault, func(t *testing.T) {
			files := map[string]string{live: "old", live + "~": "neighbor"}
			var stage string
			var synced, ledger bool
			text := func(p, n uintptr) string {
				return string(unsafe.Slice((*byte)(unsafe.Pointer(p)), n))
			}
			defer vi.SetSyscallHookForTest(vi.SyscallHookForTest())
			vi.SetSyscallHookForTest(func(slot, x, y, z, w uintptr) int64 {
				switch slot {
				case vi.SlotFileOpen:
					path := text(x, y)
					if path == "/host/WEB-DOWNLOADS.TXT" {
						ledger = true
						return -vi.ErrEACCES
					}
					if z != 0x26 || path == live {
						t.Fatalf("unsafe open %q flags=%x", path, z)
					}
					if _, exists := files[path]; exists || fault == "collision" {
						return vi.ErrFileExists
					}
					stage, files[path] = path, ""
					return 7
				case vi.SlotFileWrite:
					if fault == "write" && len(files[stage]) > 0 {
						return -vi.ErrEIO
					}
					if fault == "overcount" {
						return int64(z + 1)
					}
					n := min(z, 1500) // short writes must resume at the confirmed byte
					files[stage] += text(y, n)
					return int64(n)
				case vi.SlotFileSync:
					if fault == "sync" {
						return -vi.ErrEIO
					}
					synced = true
					return 0
				case vi.SlotFileRename:
					if !synced || y&vi.FileRenameReplace == 0 || text(x, y&^vi.FileRenameReplace) != stage || text(z, w) != live {
						t.Fatal("expected synced atomic replacement")
					}
					if fault == "replace" {
						return -vi.ErrEACCES
					}
					files[live] = files[stage]
					delete(files, stage)
					if fault == "lost reply" {
						files[stage] = "reused"
						return -vi.ErrEINVAL
					}
					return 0
				case vi.SlotFileDelete:
					delete(files, text(x, y))
					return 0
				}
				return -vi.ErrENOSYS
			})
			a := app{dl: &download{done: true}}
			a.startDownload("pic.qoi", body)
			a.dlStep()
			if fault == "cancel" {
				if a.dl == nil || !a.dl.active || a.dl.written == 0 {
					t.Fatal("expected progress before cancel")
				}
				a.cancelDownload()
			}
			for i := 0; i < 3; i++ {
				a.dlStep()
			}
			success := fault == "success"
			if ledger != success || (a.dl != nil) != success || (success && !a.dl.done) {
				t.Fatalf("unexpected completion: ledger=%t plate=%t", ledger, a.dl != nil)
			}
			want := map[string]string{live: "old", live + "~": "neighbor"}
			if success || fault == "lost reply" {
				want[live] = string(body)
			}
			if fault == "lost reply" {
				want[stage] = "reused"
			}
			if !maps.Equal(files, want) {
				t.Fatalf("wrong download or siblings: live bytes=%d files=%d", len(files[live]), len(files))
			}
		})
	}
}

// M126e (#2597): the download decision is pure — the gate's click lands on
// a .qoi link, and "save instead of navigate" is decided by the mime
// table's extension stage before a byte is fetched.
func TestWantsDownload(t *testing.T) {
	for _, c := range []struct {
		target string
		want   bool
	}{
		{"/host/DLPIC.QOI", true},
		{"/host/RDRPDF.PDF", true},
		{"http://10.0.0.2/pic.png", true},
		{"https://example.com/pack.zip", true},
		{"/host/BUILD.ELF", true},
		{"http://10.0.0.2/song.WAV", true},
		{"/host/PAGE.HTML", false},
		{"/host/NOTES.TXT", false},
		{"http://10.0.0.2/", false},
		{"http://10.0.0.2/index.html", false},
		{"/host/NOEXT", false},
	} {
		if got := wantsDownload(c.target); got != c.want {
			t.Fatalf("wantsDownload(%q) = %v want %v", c.target, got, c.want)
		}
	}
}

// The kernel's path ceiling is 64 bytes; "/host/WEB-DL-" spends 13, so a
// hostile or just-long URL basename is bounded, never handed to FileOpen
// to be refused (or worse, silently wrong) at the syscall.
func TestDownloadNameBounded(t *testing.T) {
	long := "http://10.0.0.2/" + strings.Repeat("a", 200) + ".png"
	name := downloadName(long)
	if len(name) != dlNameMax {
		t.Fatalf("downloadName length = %d, cap %d", len(name), dlNameMax)
	}
	if len(downloadFmt+name) > 64 {
		t.Fatalf("path length = %d over the kernel's 64", len(downloadFmt+name))
	}
}

// The completion plate's chips are the Open/Folder actions — pin their
// hit zones against dlChips so paint and click can never disagree.
func TestDlChipHit(t *testing.T) {
	for i, c := range dlChips {
		mx, my := c.r.X+c.r.W/2, c.r.Y+c.r.H/2
		got, ok := dlChipHit(mx, my)
		if !ok || got != i {
			t.Fatalf("dlChipHit(center of %s) = %d,%v want %d,true", c.label, got, ok, i)
		}
	}
	if _, ok := dlChipHit(-1, -1); ok {
		t.Fatal("dlChipHit(-1,-1) hit")
	}
	if _, ok := dlChipHit(dlToastW/2, dlToastH/2); ok {
		t.Fatal("dlChipHit(plate middle) hit")
	}
}

func TestDlToastOrigin(t *testing.T) {
	x, y := dlToastOrigin(512, 384)
	if x != 512-dlToastW-8 || y != 384-statusH-dlToastH-8 {
		t.Fatalf("dlToastOrigin = %d,%d", x, y)
	}
}
