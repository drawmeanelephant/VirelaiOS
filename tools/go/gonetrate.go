// GONETRATE.ELF — the M179a (#3147) network throughput fixture: the first
// bench rows for the guest stack plus the host relay (index item b).
//
// It dials the runner's `--net-tcp-respond :relay` endpoint, which forwards
// the byte stream to a real host-side source/sink (netrate.py on
// 127.0.0.1), then moves a FIXED 4 MiB stream in one direction:
//
//	rx — reads the stream to completion, FNV-1a's every byte, and compares
//	     each byte against the deterministic pattern it expects (the
//	     card's guest-side checksum check);
//	tx — writes the same deterministic pattern (the host sink checks the
//	     upload's byte count and checksum).
//
// Why vi.Conn and not vsys.Conn: the guest net stack has NO interrupts —
// virtio_net.net_rx_drain() runs inside net syscalls and the shell idle
// loop, and the advertised receive window is ONE segment (1460 B), so the
// stream advances one segment per guest drain. vsys.Conn's probe is the
// slot-76 readiness query, which deliberately drains nothing — a read
// that misses parks a full ~1 s scheduler tick while the relay sits
// idle, which measured ~560 B/s (ETIMEDOUT after 134,320 B on card run).
// On vi's handle conn every slot-80 op drains RX + polls the socket, so
// this fixture drives the drain itself: ReadyMask probes at ~1 ms
// cadence until the segment is staged, then Recv takes it.
//
// The measurement is vi.Nanos around the transfer loop alone — dial and
// close sit outside the number — and the receipt is
// `gonetrate: rate dir=<rx|tx> bytes=<n> us=<t> kib_s=<r>`, the line
// live-bench's net-rx/net-tx rows read.
//
// Issue #4002 extends the same fixture with the protocol-matrix modes:
// TCPv6 connect cost, UDPv4 echo cost, sequential h2 stream reuse, TLS
// handshake cost, and WebSocket echo/bulk rows. Each mode prints a
// distinct `gonetrate: rate proto=...` receipt; `proto` runs the whole
// deterministic matrix in one boot and ends with `proto matrix done`.
package main

import (
	_ "runtime" // the linkname target below (see tools/go/goargs.go)
	_ "unsafe"

	"virelai/h2"
	"virelai/tls"
	"virelai/vi"
	"virelai/ws"
)

//go:linkname args runtime.VirelaiArgs
func args() []string

const (
	// transferSize is the pinned stream both directions move: the host
	// source serves exactly this many bytes and the host sink counts to
	// exactly this many. 4 MiB is large enough that segment cadence —
	// not syscall overhead — dominates the measured rate.
	transferSize = 4 * 1024 * 1024

	// patternSeed feeds the xorshift64* payload stream netrate.py
	// reproduces on the host byte-for-byte, so the checksum is a real
	// comparison and not a constant both sides could drift away from.
	patternSeed = uint64(0x9e3779b97f4a7c15)

	fnvOffset = uint64(0xcbf29ce484222325)
	fnvPrime  = uint64(0x100000001b3)

	// pollNs is the drain cadence between idle probes — slot-80 ops drain
	// the device on every call, so 1 ms polls keep the ACK engine hot
	// without busy-spinning a whole core at syscall rate.
	pollNs = uint64(1_000_000)
)

// pattern is the deterministic payload stream, emitted one byte at a time
// from a xorshift64* word generator (8 bytes little-endian per step).
// netrate.py implements the identical generator; tx streams what it makes,
// rx checks every received byte against what it should have been.
type pattern struct {
	s    uint64
	word uint64
	have int
}

func (p *pattern) next() byte {
	if p.have == 0 {
		p.s ^= p.s >> 12
		p.s ^= p.s << 25
		p.s ^= p.s >> 27
		p.word = p.s * 2685821657736338717
		p.have = 8
	}
	b := byte(p.word)
	p.word >>= 8
	p.have--
	return b
}

func main() {
	a := args()
	if len(a) < 3 {
		fail("usage: exec GONETRATE.ELF <rx|tx|txb|tcp6|udp4|h2|tls|ws-echo|ws-bulk|proto> <port>")
	}
	mode := a[1]
	port := atoi(a[2])
	if port <= 0 || port > 65535 {
		fail("bad port " + a[2])
	}

	switch mode {
	case "rx", "tx", "txb":
		conn, err := vi.Dial(relayIPv4, uint16(port))
		if err != nil {
			fail("dial " + err.Error())
		}
		println("gonetrate: connected dir=" + mode)
		if mode == "rx" {
			runRx(conn)
		} else if mode == "tx" {
			runTx(conn)
		} else {
			runTxb(conn)
		}
	case "tcp6":
		runTCP6(uint16(port))
	case "udp4":
		runUDP4(uint16(port))
	case "h2":
		runH2(uint16(port))
	case "tls":
		runTLSHandshake(uint16(port))
	case "ws-echo":
		runWSEcho(uint16(port))
	case "ws-bulk":
		runWSBulk(uint16(port))
	case "proto":
		runTCP6(protoTCP6Port)
		runUDP4(protoUDPPort)
		runH2(protoTLSPort)
		runTLSHandshake(protoTLSPort)
		runWSEcho(protoWSPort)
		runWSBulk(protoWSPort)
		println("gonetrate: proto matrix done")
	default:
		fail("bad mode " + mode + " (want rx, tx, txb, tcp6, udp4, h2, tls, ws-echo or ws-bulk)")
	}
}

// runRx reads the fixed stream end to end, hashing and pattern-checking
// every byte. One absolute deadline bounds the whole download — a source
// that goes dark mid-stream fails closed, never parks the bench.
func runRx(conn *vi.Conn) {
	conn.SetRecvDeadline(240_000_000_000) // 240 s covers a stalled stream
	buf := make([]byte, vi.TCPPayloadMax)
	pat := pattern{s: patternSeed}
	var bytes int64
	hash := fnvOffset
	mismatch := false
	t0 := vi.Nanos()
	for bytes < transferSize {
		n, err := recvOnce(conn, buf)
		if err != nil {
			conn.Close()
			fail("read " + err.Error() + " after " + vi.Itoa64(bytes))
		}
		for i := 0; i < n; i++ {
			b := buf[i]
			hash ^= uint64(b)
			hash *= fnvPrime
			if b != pat.next() {
				mismatch = true
			}
		}
		bytes += int64(n)
	}
	nanos := vi.Nanos() - t0
	conn.Close()

	println("gonetrate: fnv 0x" + hex64(hash))
	if bytes != transferSize {
		fail("short stream " + vi.Itoa64(bytes))
	}
	if mismatch {
		fail("cksum mismatch — received bytes diverged from the pattern")
	}
	println("gonetrate: cksum ok")
	report("rx", bytes, nanos)
}

// recvOnce is the drain-driven read: ReadyMask is a slot-80 probe that
// drains the device on every call, so polling it keeps segments (and the
// guest's ACKs) moving at syscall cadence instead of the ~1 s scheduler-
// tick park a raw Conn.Recv pays on every empty probe.
func recvOnce(conn *vi.Conn, buf []byte) (int, error) {
	for {
		mask, err := conn.ReadyMask()
		if err != nil {
			return 0, err
		}
		if mask&1 != 0 { // readyRead
			return conn.Recv(buf)
		}
		vi.SleepNs(pollNs)
	}
}

// runTx writes the fixed stream end to end in payload_max segments,
// hashing the bytes as they are produced so the host sink's checksum is a
// comparison of what was ACTUALLY put on the wire, not of a constant.
// Between sends a probe + short sleep lets the relay's ACK land and free
// the kernel's one-in-flight TX slot, so Send almost never pays its
// internal 1-tick park.
//
// runTxb (M213b #3877, the net-tx-bulk row) drops the pacing entirely:
// Conn.Send's own EAGAIN park is the whole cadence — back-to-back sends
// queue into the send window until the bound refuses, so the row
// measures the windowed path (several segments in flight), not the
// ~1 ms syscall cadence runTx's explicit sleep pins.
func runTx(conn *vi.Conn) {
	buf := make([]byte, vi.TCPPayloadMax)
	pat := pattern{s: patternSeed}
	var bytes int64
	hash := fnvOffset
	t0 := vi.Nanos()
	for bytes < transferSize {
		want := int64(transferSize) - bytes
		if want > vi.TCPPayloadMax {
			want = vi.TCPPayloadMax
		}
		for i := int64(0); i < want; i++ {
			b := pat.next()
			buf[i] = b
			hash ^= uint64(b)
			hash *= fnvPrime
		}
		_, _ = conn.ReadyMask() // drain: pulls the previous segment's ACK
		vi.SleepNs(pollNs)
		n, err := conn.Send(buf[:want])
		if err != nil {
			conn.Close()
			fail("write " + err.Error() + " after " + vi.Itoa64(bytes))
		}
		bytes += int64(n)
	}
	nanos := vi.Nanos() - t0
	conn.Close()

	println("gonetrate: fnv 0x" + hex64(hash))
	report("tx", bytes, nanos)
}

// runTxb streams the same pattern without the pacing sleep: the window
// fills, Conn.Send parks on EAGAIN for its own 1 ms budget and the drain
// admits the ACKs that free it — the consumer shape (GOHTTPD serving a
// channel, FLINT push, store publish) exactly.
func runTxb(conn *vi.Conn) {
	buf := make([]byte, vi.TCPPayloadMax)
	pat := pattern{s: patternSeed}
	var bytes int64
	hash := fnvOffset
	t0 := vi.Nanos()
	for bytes < transferSize {
		want := int64(transferSize) - bytes
		if want > vi.TCPPayloadMax {
			want = vi.TCPPayloadMax
		}
		for i := int64(0); i < want; i++ {
			b := pat.next()
			buf[i] = b
			hash ^= uint64(b)
			hash *= fnvPrime
		}
		n, err := conn.Send(buf[:want])
		if err != nil {
			conn.Close()
			fail("write " + err.Error() + " after " + vi.Itoa64(bytes))
		}
		bytes += int64(n)
	}
	nanos := vi.Nanos() - t0
	conn.Close()

	println("gonetrate: fnv 0x" + hex64(hash))
	report("tx", bytes, nanos)
}

const (
	// relayIPv4 is the deterministic host endpoint behind the runner's
	// virtio-net relay. tlsName is the pinned chain's DNSName; validation
	// uses the name even though the transport dials the literal relay.
	relayIPv4 = "10.0.0.2"
	tcp6Addr  = "2001:db8:64::ff:fe00:2"
	tlsName   = "leaf.example.com"

	udpEchoPort = uint16(42000)

	protoTCP6Port = uint16(24663)
	protoUDPPort  = uint16(24664)
	protoTLSPort  = uint16(24665)
	protoWSPort   = uint16(24666)
)

// runTCP6 measures eight complete TCPv6 connect handshakes against the
// runner's deterministic responder. NDP resolution sits outside the
// number (the script performs it before exec); close is outside it too.
// The runner's echo responder deliberately is not a reassembly-capable
// TCP endpoint, so the deterministic v6 row is the shipped bounded-client
// handshake cost rather than a bulk stream pretending otherwise.
func runTCP6(port uint16) {
	const conns = 8
	var elapsed int64
	for i := 0; i < conns; i++ {
		t0 := vi.Nanos()
		conn, err := vi.Dial(tcp6Addr, port)
		elapsed += vi.Nanos() - t0
		if err != nil {
			fail("tcp6 dial " + err.Error())
		}
		conn.Close()
	}
	line := "gonetrate: rate proto=tcp6 connects=" + vi.Itoa64(conns) +
		" us=" + vi.Itoa64(elapsed/1000) +
		" avg_us=" + vi.Itoa64(elapsed/1000/conns)
	println(line)
	println(line)
	println("gonetrate: GONETRATE OK")
}

// runUDP4 measures synchronous echo round trips over the owned UDP seam:
// a fixed 512-byte datagram is sent only after the previous echo returns,
// and every echo is checked against the sender tuple and payload.
func runUDP4(port uint16) {
	if rc := vi.UDPListen(udpEchoPort); rc < 0 {
		fail("udp bind rc=" + vi.Itoa64(rc))
	}
	defer vi.UDPClose(udpEchoPort)
	dst := [4]byte{10, 0, 0, 2}
	const rounds = 64
	payload := make([]byte, 512)
	pat := pattern{s: patternSeed}
	for i := range payload {
		payload[i] = pat.next()
	}
	buf := make([]byte, 4+8+512)
	deadline := vi.Nanos() + 60_000_000_000
	t0 := vi.Nanos()
	for r := 0; r < rounds; r++ {
		if rc := vi.UDPSendFrom(dst, port, udpEchoPort, payload); rc != int64(len(payload)) {
			fail("udp send rc=" + vi.Itoa64(rc))
		}
		for {
			n := vi.UDPRecvFrom(udpEchoPort, buf)
			if n < 0 {
				fail("udp recv rc=" + vi.Itoa64(n))
			}
			if n > 0 {
				if n != int64(len(buf)) {
					fail("udp echo length " + vi.Itoa64(n))
				}
				if buf[0] != dst[0] || buf[1] != dst[1] || buf[2] != dst[2] || buf[3] != dst[3] {
					fail("udp echo source mismatch")
				}
				sport := uint16(buf[4])<<8 | uint16(buf[5])
				dport := uint16(buf[6])<<8 | uint16(buf[7])
				if sport != port || dport != udpEchoPort {
					fail("udp echo ports mismatch")
				}
				for i := range payload {
					if buf[12+i] != payload[i] {
						fail("udp echo payload mismatch")
					}
				}
				break
			}
			if vi.Nanos() >= deadline {
				fail("udp echo timeout")
			}
			vi.SleepNs(pollNs)
		}
	}
	nanos := vi.Nanos() - t0
	line := "gonetrate: rate proto=udp4 datagrams=" + vi.Itoa64(rounds) +
		" payload=" + vi.Itoa64(int64(len(payload))) +
		" us=" + vi.Itoa64(nanos/1000) +
		" avg_us=" + vi.Itoa64(nanos/1000/rounds)
	println(line)
	println(line)
	println("gonetrate: GONETRATE OK")
}

// runH2 measures sixteen sequential GETs on one already-established h2
// connection. Dial, TLS handshake, and the server settings exchange sit
// outside the timed region; the stream-id interval proves one connection
// carried every request.
func runH2(port uint16) {
	tc, err := tls.DialALPN(relayIPv4, port, tlsName, []string{"h2"})
	if err != nil {
		fail("h2 tls dial " + err.Error())
	}
	if tc.ALPN() != "h2" {
		fail("h2 alpn " + tc.ALPN())
	}
	tc.SetDeadline(vi.Nanos() + 60_000_000_000)
	hc := h2.NewConn(tc)
	const requests = 16
	first := hc.NextStreamID()
	t0 := vi.Nanos()
	for i := 0; i < requests; i++ {
		resp, err := hc.Get(tlsName, "/bench")
		if err != nil {
			tc.Close()
			fail("h2 get " + err.Error())
		}
		if resp.Status != 200 || string(resp.Body) != "h2-bench-ok\n" {
			tc.Close()
			fail("h2 response mismatch")
		}
	}
	nanos := vi.Nanos() - t0
	last := hc.NextStreamID() - 2
	tc.Close()
	line := "gonetrate: rate proto=h2 requests=" + vi.Itoa64(requests) +
		" streams=" + vi.Itoa64(int64(first)) + "-" + vi.Itoa64(int64(last)) +
		" us=" + vi.Itoa64(nanos/1000) +
		" avg_us=" + vi.Itoa64(nanos/1000/requests)
	println(line)
	println(line)
	println("gonetrate: GONETRATE OK")
}

// runTLSHandshake measures eight complete TLS 1.3 handshakes on fresh TCP
// connections. The TCP connect is outside the number; certificate chain
// validation and key establishment are inside it.
func runTLSHandshake(port uint16) {
	const handshakes = 8
	var elapsed int64
	for i := 0; i < handshakes; i++ {
		conn, err := vi.Dial(relayIPv4, port)
		if err != nil {
			fail("tls tcp dial " + err.Error())
		}
		t0 := vi.Nanos()
		c, err := tls.Handshake(conn, tlsName, vi.Nanos()+30_000_000_000)
		elapsed += vi.Nanos() - t0
		if err != nil {
			fail("tls handshake " + err.Error())
		}
		c.Close()
	}
	line := "gonetrate: rate proto=tls handshakes=" + vi.Itoa64(handshakes) +
		" us=" + vi.Itoa64(elapsed/1000) +
		" avg_us=" + vi.Itoa64(elapsed/1000/handshakes)
	println(line)
	println(line)
	println("gonetrate: GONETRATE OK")
}

type wsPipe struct{ conn *vi.Conn }

func (p wsPipe) Read(b []byte) (int, error)  { return p.conn.Recv(b) }
func (p wsPipe) Write(b []byte) (int, error) { return p.conn.Send(b) }

func dialWS(port uint16) (*vi.Conn, *ws.Conn) {
	conn, err := vi.Dial(relayIPv4, port)
	if err != nil {
		fail("ws dial " + err.Error())
	}
	conn.SetRecvDeadline(60_000_000_000)
	c, err := ws.Dial(wsPipe{conn: conn}, ws.Options{Host: relayIPv4, Rand: vi.Random})
	if err != nil {
		conn.Close()
		fail("ws handshake " + err.Error())
	}
	return conn, c
}

// runWSEcho measures 64 synchronous small echo frames on one WebSocket.
func runWSEcho(port uint16) {
	conn, c := dialWS(port)
	const frames = 64
	payload := []byte("ws-echo")
	t0 := vi.Nanos()
	for i := 0; i < frames; i++ {
		if err := c.Send(ws.OpText, payload); err != nil {
			conn.Close()
			fail("ws send " + err.Error())
		}
		op, echo, err := c.ReadMessage()
		if err != nil {
			conn.Close()
			fail("ws read " + err.Error())
		}
		if op != ws.OpText || string(echo) != string(payload) {
			conn.Close()
			fail("ws echo mismatch")
		}
	}
	nanos := vi.Nanos() - t0
	c.Close(1000)
	conn.Close()
	line := "gonetrate: rate proto=ws echo_frames=" + vi.Itoa64(frames) +
		" us=" + vi.Itoa64(nanos/1000) +
		" avg_us=" + vi.Itoa64(nanos/1000/frames)
	println(line)
	println(line)
	println("gonetrate: GONETRATE OK")
}

// runWSBulk streams 64 binary frames of 4 KiB through the echo fixture
// with a four-frame sliding window. Unlike the small echo row, reads lag
// sends deliberately: up to four frames are in flight, so the number is
// sustained round-trip throughput rather than a synchronous ping cost.
// The bounded window is the honest shape for this relay/guest pair — an
// unbounded 512 KiB blast can fill the guest's small receive window while
// the client is still sending, which is a deadlock measurement, not a
// throughput measurement. Every frame carries its index and the same
// deterministic xorshift tail; echoes are validated byte-exact.
func runWSBulk(port uint16) {
	conn, c := dialWS(port)
	const frames = 64
	const frameBytes = 4 * 1024
	const window = 4
	payload := make([]byte, frameBytes)
	pat := pattern{s: patternSeed}
	for i := range payload {
		payload[i] = pat.next()
	}
	prepare := func(seq int) {
		payload[0] = byte(seq)
		payload[1] = byte(seq >> 8)
		payload[2] = byte(seq >> 16)
		payload[3] = byte(seq >> 24)
	}
	t0 := vi.Nanos()
	for i := 0; i < window; i++ {
		prepare(i)
		if err := c.Send(ws.OpBinary, payload); err != nil {
			conn.Close()
			fail("ws bulk send " + err.Error())
		}
	}
	sent := window
	received := 0
	var total int64
	for received < frames {
		op, echo, err := c.ReadMessage()
		if err != nil {
			conn.Close()
			fail("ws bulk read " + err.Error())
		}
		if op != ws.OpBinary || len(echo) != len(payload) {
			conn.Close()
			fail("ws bulk echo shape mismatch")
		}
		prepare(received)
		for j := range echo {
			if echo[j] != payload[j] {
				conn.Close()
				fail("ws bulk echo mismatch")
			}
		}
		received++
		total += int64(len(echo))
		if sent < frames {
			prepare(sent)
			if err := c.Send(ws.OpBinary, payload); err != nil {
				conn.Close()
				fail("ws bulk send " + err.Error())
			}
			sent++
		}
	}
	nanos := vi.Nanos() - t0
	c.Close(1000)
	conn.Close()
	line := "gonetrate: rate proto=wsbulk bytes=" + vi.Itoa64(total) +
		" us=" + vi.Itoa64(nanos/1000) +
		" kib_s=" + vi.Itoa64(total*1_000_000_000/1024/nanos)
	println(line)
	println(line)
	println("gonetrate: GONETRATE OK")
}

// report prints the corpus row's metric line and the run's done marker.
// The rate line is ONE string printed TWICE: the kernel's own chatter can
// interleave mid-line on the serial log (observed on-card: a torn
// `gonetrate: rate dir=rx` with no numbers), and the bench's last-match
// regex needs at least one intact copy.
func report(dir string, bytes, nanos int64) {
	kib := bytes * 1_000_000_000 / 1024 / nanos
	line := "gonetrate: rate dir=" + dir +
		" bytes=" + vi.Itoa64(bytes) +
		" us=" + vi.Itoa64(nanos/1000) +
		" kib_s=" + vi.Itoa64(kib)
	println(line)
	println(line)
	println("gonetrate: GONETRATE OK")
}

// fail prints one honest reason and exits non-zero, so a broken
// measurement is a failed run rather than a green one with no numbers.
func fail(reason string) {
	println("gonetrate: FAIL " + reason)
	vi.Exit(1)
}

// atoi parses a decimal port (hand-rolled — strconv is not reachable from
// a GOOS=virelai build).
func atoi(s string) int {
	v := 0
	if len(s) == 0 {
		return -1
	}
	for i := 0; i < len(s); i++ {
		c := s[i]
		if c < '0' || c > '9' {
			return -1
		}
		v = v*10 + int(c-'0')
	}
	return v
}

// hex64 formats v as 16 lowercase hex digits (the hash's wire form).
func hex64(v uint64) string {
	const digits = "0123456789abcdef"
	var buf [16]byte
	for i := 15; i >= 0; i-- {
		buf[i] = digits[v&0xf]
		v >>= 4
	}
	return string(buf[:])
}
