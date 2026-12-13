package main

import (
	"testing"

	"virelai/vi"
)

// Drive the same challenge and authenticated dispatch as serviceRPC.
func identitySeat(t *testing.T, rows []vi.ProcRow) func(vi.WmRpc) {
	t.Helper()
	resetSeatForTest(t)
	resetSpaces()
	var proof string
	stubAuthSeams(t, func(uint8) (string, bool) { return proof, true })
	listProcs = func(dst []vi.ProcRow) (int, int64) {
		n := copy(dst, rows)
		return n, int64(n)
	}
	old := configureHostedChrome
	configureHostedChrome = func(uint32) bool { return true }
	t.Cleanup(func() { configureHostedChrome = old })
	return func(req vi.WmRpc) {
		t.Helper()
		vi.SetWmAuth(&req, rpcBindings[req.ID].token)
		pad, auth, apply := gateRPC(req)
		if pad == vi.WmRpcPadChallenge {
			proof = vi.WmBindChallengeTitle(auth, req.ReplyTo)
			vi.SetWmAuth(&req, auth)
			pad, auth, apply = gateRPC(req)
		}
		if !apply || pad != vi.WmRpcPadBound || !applyRPC(req) {
			t.Fatalf("refused kind %d on window %d", req.Kind, req.ID)
		}
	}
}

func TestLiveTabIdentity(t *testing.T) {
	rows := []vi.ProcRow{
		procRow(7, "GOEDIT.ELF", vi.ProcRunning, 0),
		procRow(9, "NOTE.ELF", vi.ProcRunning, 0),
	}
	send := identitySeat(t, rows)
	edit := vi.WmRpc{ID: 3, ReplyTo: 7, Kind: vi.WmRpcKindDeclareFullscreen}
	note := vi.WmRpc{ID: 4, ReplyTo: 9, Kind: vi.WmRpcKindAttachTab}
	edit.SetTitle("same.txt")
	note.SetTitle("same.txt")
	send(edit)
	send(note)
	if tabs.At(0).Bin != "GOEDIT.ELF" || tabs.At(1).Bin != "NOTE.ELF" {
		t.Fatalf("same title resolved to %q and %q", tabs.At(0).Bin, tabs.At(1).Bin)
	}
	note.Kind = vi.WmRpcKindSetTitle
	note.SetTitle("Edit")
	send(note)
	rows[1] = procRow(9, "GOEDIT.ELF", vi.ProcRunning, 0)
	note.Kind = vi.WmRpcKindDeclareFullscreen
	send(note)
	catalog := []AppEntry{{Bin: "GOEDIT.ELF", Selection: "primary"}}
	if !selCapFor(3, catalog) || selCapFor(4, catalog) {
		t.Fatal("selection followed the title or the recycled PID")
	}
	if !applySpaceMove(4, "2") {
		t.Fatal("move failed")
	}
	note.SetTitle("Calc")
	send(note)
	if tabs.Count() != 1 {
		t.Fatal("redeclaration duplicated a parked window")
	}
	if got := stripOf(1).At(0); got.Title != "Calc" || got.Bin != "NOTE.ELF" {
		t.Fatalf("moved tab = %q / %q", got.Title, got.Bin)
	}
}

func TestLiveTabUnresolvedOwner(t *testing.T) {
	for _, tc := range []struct {
		label, initial string
		row            vi.ProcRow
	}{
		{"missing", "NOTE.ELF", procRow(8, "NOTE.ELF", vi.ProcRunning, 0)},
		{"exited", "NOTE.ELF", procRow(7, "NOTE.ELF", vi.ProcExited, 0)},
		{"truncated", "ABCDEFGHIJKL.ELF.extra", procRow(7, "ABCDEFGHIJKL.ELF.extra", vi.ProcRunning, 0)},
		{"path", "sub/NOTE.ELF", procRow(7, "sub/NOTE.ELF", vi.ProcRunning, 0)},
		{"recycled", "NOTE.ELF", procRow(7, "GOEDIT.ELF", vi.ProcRunning, 0)},
	} {
		t.Run(tc.label, func(t *testing.T) {
			rows := []vi.ProcRow{procRow(7, tc.initial, vi.ProcRunning, 0)}
			send := identitySeat(t, rows)
			req := vi.WmRpc{ID: 3, ReplyTo: 7, Kind: vi.WmRpcKindAttachTab}
			req.SetTitle("Edit")
			// Bind before the first declaration, then change the PID slot.
			challenge := challengeFor(req.ID)
			readWindowName = func(uint8) (string, bool) {
				return vi.WmBindChallengeTitle(challenge, req.ReplyTo), true
			}
			vi.SetWmAuth(&req, challenge)
			if !completeBind(req) {
				t.Fatal("bind failed")
			}
			rows[0] = tc.row
			send(req)
			rows[0] = procRow(7, "GOEDIT.ELF", vi.ProcRunning, 0)
			req.Kind = vi.WmRpcKindDeclareFullscreen
			send(req)
			if got := tabs.At(0); got.Title != "Edit" || got.Bin != "" {
				t.Fatalf("unresolved tab = %q / %q", got.Title, got.Bin)
			}
			if !tabs.CloseTab(3) {
				t.Fatal("close failed")
			}
			if c, ok := tabs.ReopenLastClosed(); ok {
				t.Fatalf("unexpected reopen of %q", c.Bin)
			}
		})
	}
}
