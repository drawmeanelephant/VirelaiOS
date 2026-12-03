package main

import (
	"encoding/hex"
	"strings"
	"testing"

	"virelai/ed25519"
	"virelai/sshlib"
	"virelai/theme"
	"virelai/vi"
)

func TestRFBSSHArgvIsExplicitAndInputArmIsSeparate(t *testing.T) {
	resetSeatForTest(t)
	cfg := rfbRequested([]string{"GOTABWM.ELF", "--rfb-ssh"})
	if cfg == nil || !cfg.ssh || cfg.inputArm {
		t.Fatalf("view-only ssh argv = %+v", cfg)
	}
	cfg = rfbRequested([]string{"GOTABWM.ELF", "--rfb-ssh", "--input"})
	if cfg == nil || !cfg.ssh || !cfg.inputArm {
		t.Fatalf("input-armed ssh argv = %+v", cfg)
	}
	for _, args := range [][]string{
		{"GOTABWM.ELF", "--input"},
		{"GOTABWM.ELF", "--rfb-ssh", "input"},
		{"GOTABWM.ELF", "--rfb-ssh", "--input", "extra"},
		{"GOTABWM.ELF", "--rfb-ssh", "--rfb-hermetic"},
	} {
		if rfbRequested(args) != nil {
			t.Fatalf("unexpected remote listener for argv %q", args)
		}
	}
}

func TestRFBSSHTargetAdmissionIsExact(t *testing.T) {
	resetSeatForTest(t)
	base := sshlib.DirectTarget{Host: "virelai-rfb", Port: 5900, OriginatorHost: "192.0.2.10", OriginatorPort: 5150}
	if !seatRFBTargetAllowed(base) {
		t.Fatal("exact virelai-rfb:5900 target refused")
	}
	// Originator fields are wire provenance, never admission authority.
	base.OriginatorHost = "evil.example"
	base.OriginatorPort = 1
	if !seatRFBTargetAllowed(base) {
		t.Fatal("originator provenance changed admission")
	}
	for _, target := range []sshlib.DirectTarget{
		{Host: "Virelai-rfb", Port: 5900},
		{Host: "virelai-rfb", Port: 5901},
		{Host: "virelai-rfb ", Port: 5900},
		{Host: "127.0.0.1", Port: 5900},
		{Host: "", Port: 5900},
		{Host: "virelai-rfb", Port: 0},
	} {
		if seatRFBTargetAllowed(target) {
			t.Fatalf("non-allowlisted target admitted: %+v", target)
		}
	}
}

func secretRecordForTest(name, value string) vi.SecretRecord {
	var rec vi.SecretRecord
	rec.KeyLen = uint32(len(name))
	rec.ValLen = uint32(len(value))
	copy(rec.Key[:], name)
	copy(rec.Val[:], value)
	return rec
}

func patchRFBSSHSeams(t *testing.T, uid, caps uint32, principalOK bool, recs []vi.SecretRecord, auth string, authRC int64) {
	t.Helper()
	savedP, savedS, savedR := rfbSSHPrincipal, rfbSSHSecretList, rfbSSHReadFile
	rfbSSHPrincipal = func() (uint32, uint32, bool) { return uid, caps, principalOK }
	rfbSSHSecretList = func(dst []vi.SecretRecord) (int, int64) {
		n := copy(dst, recs)
		return n, int64(n * vi.SecretEntryBytes)
	}
	rfbSSHReadFile = func(path string, max int) ([]byte, int64) {
		if path != "SSH/AUTHORIZED_KEYS" {
			t.Fatalf("unexpected secret-store-adjacent read %q", path)
		}
		return []byte(auth), authRC
	}
	t.Cleanup(func() { rfbSSHPrincipal, rfbSSHSecretList, rfbSSHReadFile = savedP, savedS, savedR })
}

func TestRFBSSHPostureLoadsPinnedKeyShape(t *testing.T) {
	resetSeatForTest(t)
	seedHex := strings.Repeat("02", 32)
	pub := ed25519.EdDerivePublic(mustRFBSSHHex32(t, strings.Repeat("03", 32)))
	auth := "#v1\nalice\tssh-ed25519\t" + hex.EncodeToString(pub[:]) + "\n"
	recs := []vi.SecretRecord{secretRecordForTest(rfbSSHHostSecret, seedHex)}
	patchRFBSSHSeams(t, vi.UidUser, 0, true, recs, auth, int64(len(auth)))
	posture, ok := loadRFBSSHPosture()
	if !ok {
		t.Fatal("valid uid_user/caps-0 posture refused")
	}
	if got := hex.EncodeToString(posture.seed[:]); got != seedHex {
		t.Fatalf("host seed = %s", got)
	}
	if len(posture.keys) != 1 || posture.keys[0].User != "alice" || posture.keys[0].Pub != pub {
		t.Fatalf("authorized keys = %+v", posture.keys)
	}
}

func TestRFBSSHPostureRefusesBeforeBinding(t *testing.T) {
	resetSeatForTest(t)
	seedHex := strings.Repeat("02", 32)
	pub := ed25519.EdDerivePublic(mustRFBSSHHex32(t, strings.Repeat("03", 32)))
	auth := "#v1\nalice\tssh-ed25519\t" + hex.EncodeToString(pub[:]) + "\n"
	goodRecs := []vi.SecretRecord{secretRecordForTest(rfbSSHHostSecret, seedHex)}
	for _, c := range []struct {
		name        string
		uid, caps   uint32
		principalOK bool
		recs        []vi.SecretRecord
		auth        string
		authRC      int64
	}{
		{"no principal", 0, 0, false, goodRecs, auth, int64(len(auth))},
		{"system principal", vi.UidSystem, 0, true, goodRecs, auth, int64(len(auth))},
		{"capability holder", vi.UidUser, 1, true, goodRecs, auth, int64(len(auth))},
		{"missing host key", vi.UidUser, 0, true, nil, auth, int64(len(auth))},
		{"bad host key", vi.UidUser, 0, true, []vi.SecretRecord{secretRecordForTest(rfbSSHHostSecret, "01")}, auth, int64(len(auth))},
		{"missing authorized keys", vi.UidUser, 0, true, goodRecs, "", -1},
		{"bad authorized keys", vi.UidUser, 0, true, goodRecs, "#v1\nbad\n", 8},
	} {
		t.Run(c.name, func(t *testing.T) {
			patchRFBSSHSeams(t, c.uid, c.caps, c.principalOK, c.recs, c.auth, c.authRC)
			if posture, ok := loadRFBSSHPosture(); ok {
				t.Fatalf("bad posture accepted: %+v", posture.keys)
			}
		})
	}
}

func mustRFBSSHHex32(t *testing.T, text string) [32]byte {
	t.Helper()
	v, ok := sshlib.ParseHex32(text)
	if !ok {
		t.Fatalf("bad test hex %q", text)
	}
	return v
}

func rfbSSHTestEntropy(b []byte) error {
	for i := range b {
		b[i] = byte(0x31 + i*17)
	}
	return nil
}

func rfbSSHTestPair(t *testing.T, userSeedHex string, logs *strings.Builder) (*sshlib.Client, *sshlib.Server) {
	t.Helper()
	hostSeed := mustRFBSSHHex32(t, "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
	userSeed := mustRFBSSHHex32(t, userSeedHex)
	hostPub := ed25519.EdDerivePublic(hostSeed)
	// The server's authorized key is fixed; userSeedHex chooses whether the
	// client owns it. These are sshlib's deterministic RFC test identities.
	authorized := mustRFBSSHHex32(t, "4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb")
	authorizedPub := ed25519.EdDerivePublic(authorized)
	alice := mustRFBSSHHex32(t, "77076d0a7318a57d3c16c17251b26645df4c2f87ebc0992ab177fba51db92c2a")
	bob := mustRFBSSHHex32(t, "5dab087e624a8a4b79e17f8b83800ee66f3bb1292618b6fd1c2f8b27ff88e0eb")
	cl := sshlib.NewClient(sshlib.ClientConfig{
		User: "alice", Cmd: "true", HostPin: hostPub, HasPin: true,
		UserSeed: userSeed, HasSeed: true, Entropy: rfbSSHTestEntropy,
		Cookie: []byte{1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1}, Ephemeral: alice[:],
	})
	srv := sshlib.NewServer(sshlib.ServerConfig{
		HostSeed: hostSeed, Keys: []sshlib.AuthKey{{User: "alice", Pub: authorizedPub}},
		Log: func(line string) { logs.WriteString(line + "\n") }, Entropy: rfbSSHTestEntropy,
		Cookie: []byte{2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2}, Ephemeral: bob[:],
		AllowDirectTCPIP: seatRFBTargetAllowed, DisableSession: true,
	})
	return cl, srv
}

func driveRFBSSHPair(cl *sshlib.Client, srv *sshlib.Server) {
	c2s := cl.Start()
	var s2c []byte
	for step := 0; step < 80 && !cl.Closed() && !srv.Closed(); step++ {
		progress := false
		if len(c2s) != 0 {
			s2c = append(s2c, srv.Feed(c2s)...)
			c2s = nil
			progress = true
		}
		if len(s2c) != 0 {
			c2s = append(c2s, cl.Feed(s2c)...)
			s2c = nil
			progress = true
		}
		if !progress {
			for pending := 0; pending < 4 && cl.Pending(); pending++ {
				if out := cl.Feed(nil); len(out) != 0 {
					c2s = append(c2s, out...)
					progress = true
				}
			}
			if !progress {
				if out := cl.Feed(nil); len(out) != 0 {
					c2s = append(c2s, out...)
					progress = true
				}
			}
		}
		if !progress {
			if out := srv.Feed(nil); len(out) != 0 {
				s2c = append(s2c, out...)
				progress = true
			}
		}
		if !progress {
			return
		}
	}
}

func TestRFBSSHPublickeyAuthAcceptsAndRejects(t *testing.T) {
	resetSeatForTest(t)
	goodSeed := "4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb"
	var goodLog strings.Builder
	cl, srv := rfbSSHTestPair(t, goodSeed, &goodLog)
	driveRFBSSHPair(cl, srv)
	if !strings.Contains(goodLog.String(), "publickey accepted user=alice key=ssh-ed25519") {
		t.Fatalf("authorized key not accepted; server log:\n%s", goodLog.String())
	}

	var badLog strings.Builder
	badSeed := strings.Repeat("07", 32)
	cl, srv = rfbSSHTestPair(t, badSeed, &badLog)
	driveRFBSSHPair(cl, srv)
	if strings.Contains(badLog.String(), "publickey accepted") {
		t.Fatalf("unauthorized key accepted; server log:\n%s", badLog.String())
	}
	if !strings.Contains(badLog.String(), "publickey rejected: key does not match AUTHORIZED_KEYS") {
		t.Fatalf("unauthorized key refusal missing; server log:\n%s", badLog.String())
	}
}

func rfbKeyPressA() []byte {
	return []byte{4, 1, 0, 0, 0, 0, 0, 0x61}
}

func TestRFBSSHViewOnlyDropsInputWithoutEndingSession(t *testing.T) {
	resetSeatForTest(t)
	wire := append(append([]byte{}, rfbKeyPressA()...), rfbPress(1, 100, 200)...)
	s := rfbTestServer()
	s.inputArmed = false
	reason := s.run(rfbTestSession(t, wire), rfbReadable, func() {})
	if reason != rfbDropPeer {
		t.Fatalf("view-only session ended as %q", reason)
	}
	if len(s.input) != 0 {
		t.Fatalf("view-only input reached the seat queue: %d", len(s.input))
	}
	if s.viewOnlyLog != 3 {
		t.Fatalf("view-only refusal bits = %d, want key+pointer", s.viewOnlyLog)
	}
}

func TestRFBSSHInputArmIsWhatAdmitsInput(t *testing.T) {
	resetSeatForTest(t)
	wire := append(append([]byte{}, rfbKeyPressA()...), rfbPress(1, 100, 200)...)
	s := rfbTestServer()
	s.inputArmed = true
	reason := s.run(rfbTestSession(t, wire), rfbReadable, func() {})
	if reason != rfbDropPeer {
		t.Fatalf("input-armed session ended as %q", reason)
	}
	if len(s.input) != 2 {
		t.Fatalf("input-armed queue holds %d events, want key+pointer", len(s.input))
	}
}

func TestRFBSSHRemoteSeatBadge(t *testing.T) {
	resetSeatForTest(t)
	remoteSeatLive.Store(false)
	remoteSeatArmed.Store(false)
	t.Cleanup(func() { remoteSeatLive.Store(false); remoteSeatArmed.Store(false) })
	if _, _, ok := remoteSeatBadge(); ok {
		t.Fatal("remote badge visible without a live viewer")
	}
	remoteSeatLive.Store(true)
	if text, rgb, ok := remoteSeatBadge(); !ok || text != "REMOTE" || rgb != theme.Current.Accent {
		t.Fatalf("view-only badge = %q %#06x %v", text, rgb, ok)
	}
	remoteSeatArmed.Store(true)
	if text, rgb, ok := remoteSeatBadge(); !ok || text != "REMOTE+" || rgb != theme.Current.Danger {
		t.Fatalf("input-armed badge = %q %#06x %v", text, rgb, ok)
	}
}
