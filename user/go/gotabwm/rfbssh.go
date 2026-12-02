package main

import (
	"errors"
	"io"
	"strings"
	"sync/atomic"

	"virelai/rfb"
	"virelai/sshlib"
	"virelai/theme"
	"virelai/vi"
)

// The authenticated lane of ADR 0045: SSH terminates inside the seat on a
// distinct port, and the only direct-tcpip target is the logical RFB name.
// The RFB codec still speaks its ordinary None profile inside the channel;
// the SSH transport is the authentication boundary, never a second RFB
// security type.
const (
	rfbSSHPort       = 2223
	rfbSSHHostSecret = "seat-rfb-host-ed25519"
	rfbSSHTargetHost = "virelai-rfb"
	rfbSSHTargetPort = 5900
)

const (
	markerRFBSSHListen      = "gotabwm: rfb-ssh listen 2223"
	markerRFBSSHRefuse      = "gotabwm: rfb-ssh refused "
	markerRFBSSHAuthed      = "gotabwm: rfb authed carrier=ssh user="
	markerRFBViewOnlyRefuse = "gotabwm: rfb input refused view-only"
)

var (
	errRFBSSHTransport = errors.New("rfb-ssh transport")
	remoteSeatLive     atomic.Bool
	remoteSeatArmed    atomic.Bool

	// Host tests replace these boundary seams. Production resolves them once
	// before the listener bind, so a posture failure can never momentarily
	// expose the authenticated endpoint.
	rfbSSHPrincipal  = vi.Principal
	rfbSSHSecretList = vi.SecretList
	rfbSSHReadFile   = vi.ReadFileAll
)

type rfbSSHPosture struct {
	seed [32]byte
	keys []sshlib.AuthKey
}

// seatRFBTargetAllowed is the whole admission policy: exact host spelling,
// exact logical port, originator ignored as provenance.
func seatRFBTargetAllowed(t sshlib.DirectTarget) bool {
	return t.Host == rfbSSHTargetHost && t.Port == rfbSSHTargetPort
}

func loadRFBSSHPosture() (rfbSSHPosture, bool) {
	var out rfbSSHPosture
	uid, caps, ok := rfbSSHPrincipal()
	if !ok || uid != vi.UidUser || caps != 0 {
		vi.ConsoleLine(markerRFBSSHRefuse + "posture")
		return out, false
	}
	var recs [vi.SecretEntriesMax]vi.SecretRecord
	n, rc := rfbSSHSecretList(recs[:])
	seedOK := false
	if rc >= 0 {
		for i := 0; i < n; i++ {
			if recs[i].KeyString() != rfbSSHHostSecret {
				continue
			}
			seed, parsed := sshlib.ParseHex32(recs[i].ValString())
			if parsed {
				out.seed = seed
				seedOK = true
			}
		}
	}
	for i := range recs {
		sshlib.Wipe(recs[i].Val[:])
	}
	if !seedOK {
		vi.ConsoleLine(markerRFBSSHRefuse + "host-key")
		return out, false
	}
	body, rc := rfbSSHReadFile("SSH/AUTHORIZED_KEYS", 4096)
	if rc < 0 {
		vi.ConsoleLine(markerRFBSSHRefuse + "authorized-keys")
		return out, false
	}
	keys, ok := sshlib.ParseAuthorizedKeys(string(body))
	if !ok {
		vi.ConsoleLine(markerRFBSSHRefuse + "authorized-keys")
		return out, false
	}
	out.keys = keys
	return out, true
}

func startRFBSSH(cfg *rfbConfig, scan []byte) *rfbServer {
	posture, ok := loadRFBSSHPosture()
	if !ok {
		return nil
	}
	conn, err := vi.SocketListen(rfbSSHPort)
	if err != nil {
		vi.ConsoleLine(markerRFBSSHRefuse + "listen " + err.Error())
		return nil
	}
	s := &rfbServer{
		scan: scan, input: make(chan remoteInput, rfbInputLimit),
		inputArmed: cfg.inputArm,
	}
	vi.ConsoleLine(markerRFBSSHListen)
	go s.serveSSH(conn, posture)
	return s
}

func fillRFBSSHRandom(b []byte) error {
	for off := 0; off < len(b); {
		n, err := vi.Random(b[off:])
		if err != nil {
			return err
		}
		if n <= 0 {
			return errRFBSSHTransport
		}
		off += n
	}
	return nil
}

// serveSSH is the one accepted viewer. The listener closes with it: remote
// access is an explicit invocation, not a daemon that quietly reopens.
func (s *rfbServer) serveSSH(listener *vi.Conn, posture rfbSSHPosture) {
	reason := rfbDropIO
	defer func() {
		_ = listener.Close()
		remoteSeatLive.Store(false)
		remoteSeatArmed.Store(false)
		vi.ConsoleLine(markerRFBDrop + reason)
		vi.ConsoleLine(markerRFBDone)
		s.closed.Store(true)
		sshlib.Wipe(posture.seed[:])
	}()
	defer func() {
		if recover() != nil {
			reason = rfbDropPanic
		}
	}()
	child, err := listener.AcceptConn()
	if err != nil {
		vi.ConsoleLine("gotabwm: rfb-ssh accept refused " + err.Error())
		reason = "accept"
		return
	}
	defer func() { _ = child.Close() }()
	authedUser := ""
	logLine := func(line string) {
		const p = "publickey accepted user="
		if strings.HasPrefix(line, p) {
			rest := strings.TrimPrefix(line, p)
			if i := strings.IndexByte(rest, ' '); i >= 0 {
				authedUser = rest[:i]
			}
		}
		vi.ConsoleLine("gotabwm: rfb-ssh " + line)
	}
	srv := sshlib.NewServer(sshlib.ServerConfig{
		HostSeed:         posture.seed,
		Keys:             posture.keys,
		Log:              logLine,
		Entropy:          fillRFBSSHRandom,
		AllowDirectTCPIP: seatRFBTargetAllowed,
		DisableSession:   true,
	})
	stream := newRFBSSHStream(child, srv)
	deadline := vi.Nanos() + vi.DefaultRecvBudgetNs
	for {
		if _, ok := srv.DirectTCPIP(); ok {
			break
		}
		if srv.Closed() {
			reason = rfbDropPeer
			return
		}
		if vi.Nanos() >= deadline {
			reason = rfbDropTimeout
			return
		}
		if err := stream.pump(); err != nil {
			reason = rfbDropReason(err)
			return
		}
		_ = vi.SleepNs(1_000_000)
	}
	if authedUser == "" {
		authedUser = "-"
	}
	armed := "off"
	if s.inputArmed {
		armed = "on"
	}
	vi.ConsoleLine(markerRFBSSHAuthed + authedUser + " input=" + armed)
	remoteSeatArmed.Store(s.inputArmed)
	remoteSeatLive.Store(true)
	session, err := rfb.NewSession(stream, stream, vi.ScanoutWidth, vi.ScanoutHeight, "VirelaiOS")
	if err != nil {
		return
	}
	if _, err = session.Handshake(); err != nil {
		reason = "handshake " + rfbDropReason(err)
		vi.ConsoleLine("gotabwm: rfb handshake refused")
		return
	}
	vi.ConsoleLine(markerRFBReady)
	reason = s.run(session, stream.ready, stream.idle)
	if out := srv.CloseChannel(); len(out) != 0 {
		stream.enqueueWire(out)
		_ = stream.flushWire()
	}
}

// rfbSSHStream adapts the socket's bounded byte stream to sshlib's pure
// state machine. Input and output stay in this one goroutine; readiness is
// a probe, never a blocking Recv, so a long-lived viewer does not consume a
// 30-second receive budget while the screen is unchanged.
type rfbSSHStream struct {
	conn seatConn
	srv  *sshlib.Server
	in   []byte
	tx   []byte
	eof  bool
}

type seatConn interface {
	Send([]byte) (int, error)
	Recv([]byte) (int, error)
	ReadyMask() (int64, error)
	SetRecvDeadline(int64)
	Close() error
}

func newRFBSSHStream(conn seatConn, srv *sshlib.Server) *rfbSSHStream {
	return &rfbSSHStream{conn: conn, srv: srv}
}

func (t *rfbSSHStream) enqueueWire(p []byte) {
	t.tx = append(t.tx, p...)
}

func (t *rfbSSHStream) flushWire() error {
	for len(t.tx) != 0 {
		n, err := t.conn.Send(t.tx)
		if n > 0 {
			copy(t.tx, t.tx[n:])
			t.tx = t.tx[:len(t.tx)-n]
		}
		if err != nil {
			return err
		}
		if n == 0 {
			return errRFBSSHTransport
		}
	}
	return nil
}

func (t *rfbSSHStream) drainChannel() {
	for _, ev := range t.srv.Drain() {
		switch ev.Kind {
		case sshlib.InData:
			t.in = append(t.in, ev.Data...)
		case sshlib.InEOF:
			t.eof = true
		}
	}
	t.enqueueWire(t.srv.Take())
}

// drainSocket advances the kernel TCP machine before a write. Pure ACKs do
// not necessarily surface as readable data, but draining the RX ring is
// what frees the one-pending-segment TX state on this socket ABI. The 1 ns
// deadline makes this a probe, not a blocking receive.
func (t *rfbSSHStream) drainSocket() error {
	var buf [vi.TCPPayloadMax]byte
	t.conn.SetRecvDeadline(1)
	n, err := t.conn.Recv(buf[:])
	t.conn.SetRecvDeadline(0)
	if err != nil {
		if err.Error() == "ETIMEDOUT" {
			return nil
		}
		return err
	}
	if n == 0 {
		return vi.ErrPeerGone
	}
	t.enqueueWire(t.srv.Feed(buf[:n]))
	return nil
}

// pump drains the kernel TCP machine, writes pending ciphertext, then takes
// at most one readable segment. The drain is what pulls the peer ACK/early
// data out of the kernel RX ring, which the one-segment TCP machine requires.
func (t *rfbSSHStream) pump() error {
	if err := t.drainSocket(); err != nil {
		return err
	}
	if err := t.flushWire(); err != nil {
		return err
	}
	mask, err := t.conn.ReadyMask()
	if err != nil {
		return err
	}
	if mask&1 != 0 {
		var buf [vi.TCPPayloadMax]byte
		n, err := t.conn.Recv(buf[:])
		if err != nil {
			return err
		}
		if n == 0 {
			return vi.ErrPeerGone
		}
		t.enqueueWire(t.srv.Feed(buf[:n]))
	}
	// Only the read side pops the application queue: while RFB is writing a
	// frame, sshlib's advertised window itself is the inbound bound. Popping
	// it into a second userland buffer would merely move the same bytes and,
	// worse, return window credit early enough for a flood to grow without a
	// frame-sized bound.
	t.drainChannel()
	return t.flushWire()
}

func (t *rfbSSHStream) ready() (int64, int64) {
	if len(t.in) != 0 || t.eof {
		return 1, 0
	}
	if err := t.pump(); err != nil {
		return 0, -1
	}
	if len(t.in) != 0 || t.eof {
		return 1, 0
	}
	return 0, 0
}

func (t *rfbSSHStream) idle() {
	_ = t.pump()
	_ = vi.SleepNs(1_000_000)
}

func (t *rfbSSHStream) Read(p []byte) (int, error) {
	deadline := vi.Nanos() + vi.DefaultRecvBudgetNs
	for len(t.in) == 0 {
		if t.eof {
			return 0, io.EOF
		}
		if err := t.pump(); err != nil {
			return 0, err
		}
		if len(t.in) == 0 {
			if t.eof {
				return 0, io.EOF
			}
			if vi.Nanos() >= deadline {
				return 0, errors.New("ETIMEDOUT")
			}
			_ = vi.SleepNs(1_000_000)
		}
	}
	n := copy(p, t.in)
	copy(t.in, t.in[n:])
	t.in = t.in[:len(t.in)-n]
	return n, nil
}

// Write accepts the complete RFB packet into sshlib's windowed queue. Wire
// emission is bounded by the client-advertised SSH window; anything not yet
// admitted remains inside sshlib and is emitted when WINDOW_ADJUST arrives.
func (t *rfbSSHStream) Write(p []byte) (int, error) {
	if len(p) == 0 {
		return 0, nil
	}
	if _, ok := t.srv.DirectTCPIP(); !ok || t.srv.Closed() {
		return 0, errRFBSSHTransport
	}
	t.enqueueWire(t.srv.Write(p))
	if err := t.drainSocket(); err != nil {
		return 0, err
	}
	if err := t.flushWire(); err != nil {
		return 0, err
	}
	return len(p), nil
}

// remoteSeatBadge is the seat's always-visible remote-access state. A
// view-only viewer is Accent like the other live badges; input authority is
// Danger because a held remote press can move the local operator's seat.
func remoteSeatBadge() (string, uint32, bool) {
	if !remoteSeatLive.Load() {
		return "", 0, false
	}
	if remoteSeatArmed.Load() {
		return "REMOTE+", theme.Current.Danger, true
	}
	return "REMOTE", theme.Current.Accent, true
}
