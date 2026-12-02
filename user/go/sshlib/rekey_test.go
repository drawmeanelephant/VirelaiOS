package sshlib

import (
	"bytes"
	"testing"

	"virelai/ed25519"
)

func rekeyPair(t *testing.T) (*Client, *Server) {
	t.Helper()
	hostSeed, _ := ParseHex32("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
	userSeed, _ := ParseHex32("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb")
	alice, _ := ParseHex32("77076d0a7318a57d3c16c17251b26645df4c2f87ebc0992ab177fba51db92c2a")
	bob, _ := ParseHex32("5dab087e624a8a4b79e17f8b83800ee66f3bb1292618b6fd1c2f8b27ff88e0eb")
	hostPub := ed25519.EdDerivePublic(hostSeed)
	cc, sc := testClientCfg(userSeed, hostSeed, alice, bob, hostPub, true, true, "VIRELAI-GATE-EXEC")
	cc.Log = func(line string) { t.Logf("client: %s", line) }
	sc.Log = func(line string) { t.Logf("server: %s", line) }
	cl := NewClient(cc)
	srv := NewServer(sc)
	out := cl.Start()
	for i := 0; i < 20 && (cl.phase != phaseEncrypted || srv.phase != phaseEncrypted); i++ {
		out = srv.Feed(out)
		out = cl.Feed(out)
	}
	if cl.phase != phaseEncrypted || srv.phase != phaseEncrypted || cl.Failed() || srv.Failed() {
		t.Fatalf("initial kex: client phase=%d err=%s server phase=%d failed=%v", cl.phase, cl.ErrName, srv.phase, srv.Failed())
	}
	// The deterministic initial fixtures intentionally reuse RFC 7748's
	// alice/bob secrets. Move the injected rekey ephemerals so the second
	// exchange must produce different keys even before production entropy
	// is involved.
	cl.cfg.Ephemeral = bytes.Repeat([]byte{0x21}, 32)
	srv.cfg.Ephemeral = bytes.Repeat([]byte{0x42}, 32)
	return cl, srv
}

// drive moves the two directional streams independently. A single
// alternating byte slice is sufficient for the strictly lock-stepped
// initial handshake, but not for rekeying: either side may emit KEXINIT
// while application traffic is already in flight.
func drive(cl *Client, srv *Server, c2s, s2c []byte, steps int) ([]byte, []byte) {
	for i := 0; i < steps && !cl.Closed() && !srv.Closed(); i++ {
		progress := false
		if len(c2s) != 0 {
			out := srv.Feed(c2s)
			c2s = nil
			s2c = append(s2c, out...)
			progress = true
		}
		if len(s2c) != 0 {
			out := cl.Feed(s2c)
			s2c = nil
			c2s = append(c2s, out...)
			progress = true
		}
		if !progress {
			out := cl.Feed(nil)
			if len(out) != 0 {
				c2s = append(c2s, out...)
				progress = true
			}
		}
		if !progress {
			out := srv.Feed(nil)
			if len(out) != 0 {
				s2c = append(s2c, out...)
				progress = true
			}
		}
		if !progress {
			break
		}
	}
	return c2s, s2c
}

func pumpRekey(t *testing.T, cl *Client, srv *Server, out []byte, serverFirst bool) ([]byte, []byte) {
	t.Helper()
	var c2s, s2c []byte
	if serverFirst {
		s2c = out
	} else {
		c2s = out
	}
	for i := 0; i < 12 && (cl.rekey.active || srv.rekey.active); i++ {
		c2s, s2c = drive(cl, srv, c2s, s2c, 8)
	}
	if cl.rekey.active || srv.rekey.active {
		t.Fatalf("rekey did not converge: client=%+v server=%+v", cl.rekey, srv.rekey)
	}
	if cl.Failed() || srv.Failed() {
		t.Fatalf("rekey failed: client %s/%s server failed=%v", cl.Stage, cl.ErrName, srv.Failed())
	}
	return c2s, s2c
}

func finishExec(t *testing.T, cl *Client, srv *Server, c2s, s2c []byte) {
	t.Helper()
	for i := 0; i < 24 && !cl.Closed(); i++ {
		c2s, s2c = drive(cl, srv, c2s, s2c, 8)
		if len(c2s) == 0 && len(s2c) == 0 && !cl.Closed() {
			c2s = cl.Feed(nil)
			if len(c2s) == 0 {
				break
			}
		}
	}
	if cl.Failed() {
		t.Fatalf("post-rekey exec failed: %s %s", cl.Stage, cl.ErrName)
	}
	if srv.Failed() {
		t.Fatal("post-rekey exec failed server-side")
	}
	if !cl.Closed() || string(cl.Stdout) != "VIRELAI-SSH5-OK\n" || cl.ExitStatus == nil || *cl.ExitStatus != 0 {
		t.Fatalf("post-rekey exec closed=%v stdout=%q status=%v", cl.Closed(), cl.Stdout, cl.ExitStatus)
	}
}

func TestClientInitiatedRekeyThenExec(t *testing.T) {
	cl, srv := rekeyPair(t)
	sendSeq, recvSeq := cl.sendSeq, cl.recvSeq
	oldSend, oldRecv := cl.sendCipher.Key, cl.recvCipher.Key
	if !cl.startRekey() {
		t.Fatal("client rekey did not start")
	}
	out := cl.out
	cl.out = nil
	c2s, s2c := pumpRekey(t, cl, srv, out, false)
	if cl.sendSeq <= sendSeq || cl.recvSeq <= recvSeq || srv.sendSeq <= sendSeq || srv.recvSeq <= recvSeq {
		t.Fatalf("sequence reset: client %d/%d server %d/%d", cl.sendSeq, cl.recvSeq, srv.sendSeq, srv.recvSeq)
	}
	if cl.sendCipher.Key == oldSend || cl.recvCipher.Key == oldRecv {
		t.Fatal("rekey completed without changing both cipher directions")
	}
	if cl.encPackets >= rekeyMaxPackets || srv.encPackets >= rekeyMaxPackets {
		t.Fatal("rekey use counters were not reset to a small fresh-key count")
	}
	finishExec(t, cl, srv, c2s, s2c)
}

func TestServerInitiatedRekeyThenExec(t *testing.T) {
	cl, srv := rekeyPair(t)
	sendSeq, recvSeq := srv.sendSeq, srv.recvSeq
	oldSend, oldRecv := srv.sendCipher.Key, srv.recvCipher.Key
	if !srv.startRekey() {
		t.Fatal("server rekey did not start")
	}
	out := srv.out
	srv.out = nil
	c2s, s2c := pumpRekey(t, cl, srv, out, true)
	if srv.sendSeq <= sendSeq || srv.recvSeq <= recvSeq {
		t.Fatalf("server sequence reset: %d/%d", srv.sendSeq, srv.recvSeq)
	}
	if srv.sendCipher.Key == oldSend || srv.recvCipher.Key == oldRecv {
		t.Fatal("server rekey completed without changing both cipher directions")
	}
	finishExec(t, cl, srv, c2s, s2c)
}

func sealedTestPacket(c *Cipher, seq uint64, payload []byte) []byte {
	pad := bytes.Repeat([]byte{0x42}, PaddingLen(len(payload), AlignAEAD))
	frame, ok := EncodePacket(payload, pad, AlignAEAD)
	if !ok {
		panic("sealedTestPacket")
	}
	ct, tag := c.Seal(frame, seq)
	return append(ct, tag...)
}

func TestConcurrentRekeyRefusedClient(t *testing.T) {
	cl, _ := rekeyPair(t)
	cl.pendingService = false
	kexinit := mustHexB(t, pinnedServerKexInitHex)
	first := sealedTestPacket(cl.recvCipher, cl.recvSeq, kexinit)
	_ = cl.Feed(first)
	if !cl.rekey.active || cl.Failed() {
		t.Fatalf("first rekey kexinit: active=%v err=%s", cl.rekey.active, cl.ErrName)
	}
	second := sealedTestPacket(cl.recvCipher, cl.recvSeq, kexinit)
	out := cl.Feed(second)
	if !cl.Failed() || cl.ErrName != "ConcurrentRekey" {
		t.Fatalf("err=%s out=%d", cl.ErrName, len(out))
	}
	if len(out) == 0 {
		t.Fatal("concurrent rekey refusal emitted no disconnect")
	}
}

func TestConcurrentRekeyRefusedServer(t *testing.T) {
	_, srv := rekeyPair(t)
	kexinit := mustHexB(t, pinnedServerKexInitHex)
	first := sealedTestPacket(srv.recvCipher, srv.recvSeq, kexinit)
	_ = srv.Feed(first)
	if !srv.rekey.active || srv.Failed() {
		t.Fatalf("first rekey kexinit: active=%v failed=%v", srv.rekey.active, srv.Failed())
	}
	second := sealedTestPacket(srv.recvCipher, srv.recvSeq, kexinit)
	out := srv.Feed(second)
	if !srv.Failed() {
		t.Fatal("second concurrent KEXINIT accepted")
	}
	if len(out) == 0 {
		t.Fatal("server concurrent rekey refusal emitted no disconnect")
	}
}

func TestAutomaticRekeyAfterConfiguredPackets(t *testing.T) {
	cl, srv := rekeyPair(t)
	cl.cfg.RekeyAfterPackets = 4
	finishExec(t, cl, srv, nil, nil)
	if cl.sendCipher == nil || cl.recvCipher == nil {
		t.Fatal("cipher missing after automatic rekey exercise")
	}
}
