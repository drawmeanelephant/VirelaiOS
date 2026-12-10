# go-net.spec -- live File/Conn, DNS, loopback and fail-closed TCP waits.
# Runs 01/02 prove GET/read refusal with a surviving goroutine heartbeat.
# Runs 03/04/05 prove vi DNS+TCP, UDP loopback and legacy connect refusal.
# The two connect rows measure guest physical-counter-derived nanoseconds:
# explicit 5 s ETIMEDOUT and legacy 30 s EINVAL, followed by a successful
# connect/GET/close in the SAME process, proving lock and slot cleanup.
# --net is an isolated datagram attachment, NOT NAT or a host TCP socket.
# Only port 8080 has a responder; SYN to 8081 cannot receive any reply.
# Captured guest TX proves SYN/retransmit bytes reached that fixture.
# GOVINET's heartbeat is counter-paced here, not scheduler-tick sleeping:
# connect masks its core's IRQs, but must not stop a runnable peer goroutine.
# Prerequisite binaries: just go-gonet + just go-govinet.
# exec-order: assert-proven -- observation waits for the fixture's done marker.

vgate_name go-net "Live File/Conn, vi DNS/loopback, fail-closed reads, and bounded outbound connect with legacy 30 s regression"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GONET.ELF
EOF

vgate_file script-vidns.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOVIDNS.ELF
EOF

vgate_file script-viloop.txt <<'EOF'
net ip 10.0.0.1
exec GOVINET.ELF viloop
EOF

vgate_file script-viclosed.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOVINET.ELF viclosed
EOF

vgate_file script-connect.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOCONNECT.ELF
EOF

vgate_file script-connect-legacy.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOCONNECT.ELF legacy
EOF

vgate_file script-connect-after.txt <<'EOF'
syscalls
net
echo netconnect-observed
EOF

vgate_file connect.go <<'EOF'
package main

import (
    "time"
    "virelai/vi"
    "virelai/vsys"
)

func fail(s string) {
    vsys.Println("netconnect: FAIL " + s)
    vsys.Exit(1)
}

func main() {
    legacy := false
    for _, arg := range vi.Args() {
        if arg == "legacy" { legacy = true }
    }
    mode := "bounded"
    if legacy { mode = "legacy" }
    vsys.Println("netconnect: dialing " + mode)
    begin := vi.Nanos()
    var c *vi.Conn
    var err error
    if legacy {
        c, err = vi.Dial("10.0.0.2", 8081)
    } else {
        c, err = vi.DialTimeout("10.0.0.2", 8081, 5*time.Second)
    }
    end := vi.Nanos()
    if c != nil || err == nil { fail("silent peer connected") }
    vsys.Println("netconnect: elapsed mode=" + mode + " begin_ns=" + vsys.Itoa64(begin) + " end_ns=" + vsys.Itoa64(end) + " err=" + err.Error())
    _, rc := vi.TCPReady()
    if rc != -vi.ErrEAGAIN { fail("socket owner remains") }
    vsys.Println("netconnect: no owner")
    if rc = vi.TCPClose(); rc != 0 { fail("close after timeout") }
    if legacy {
        c, err = vi.Dial("10.0.0.2", 8080)
    } else {
        c, err = vi.DialTimeout("10.0.0.2", 8080, 5*time.Second)
    }
    if err != nil { fail("reconnect " + err.Error()) }
    vsys.Println("netconnect: reconnected")
    if _, err = c.Send([]byte("GET / HTTP/1.0\r\n\r\n")); err != nil { fail("send") }
    c.SetRecvDeadline(5_000_000_000)
    buf := make([]byte, vi.TCPPayloadMax)
    n, err := c.Recv(buf)
    if err != nil || n < 15 || string(buf[:15]) != "HTTP/1.0 200 OK" { fail("GET response") }
    if err = c.Close(); err != nil { fail("close reconnect") }
    vsys.Println("netconnect: GET and close ok")
    vsys.Println("netconnect: done")
    vsys.Exit(0)
}
EOF

vgate_setup_python_archive tools/gate/spec-support/go-net.pyar setup-01

vgate_setup_python_archive tools/gate/spec-support/go-net.pyar setup-02

vgate_setup_python_archive tools/gate/spec-support/go-net.pyar setup-03

# Run 01 -- the peer answers: the full N10 responder on 8080.
vgate_run 01 -- --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:8080 \
    --script '$RUN_DIR/script.txt' --script-expect 'gonet OK' --timeout 120

# Run 02 -- the peer goes dark: SYN-ACK, then silence on data.
vgate_run 02 -- --net '$RUN_DIR/cap2.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:8080:handshake \
    --script '$RUN_DIR/script.txt' --script-expect 'gonet OK' --timeout 120

vgate_assert 01 serial-contains 'exec: loaded GONET.ELF'
vgate_assert 01 serial-contains 'gonet: start'
vgate_assert 01 serial-contains 'gonet: readfile n='
vgate_assert 01 serial-contains 'gonet: connected'
vgate_assert 01 serial-contains 'gonet: wrote GET n='
vgate_assert 01 serial-contains 'gonet: hb='
vgate_assert 01 serial-contains 'gonet: body total='
vgate_assert 01 serial-contains 'gonet: heartbeat survived load'
vgate_assert 01 serial-contains 'gonet OK'
vgate_assert 01 output-contains "NET-TCP: answered the guest's HTTP request with 200 OK"
vgate_assert 01 serial-absent '[EXC] parking:'
# Phase 2.1: the EL0 clock is live on target (a 0/dead clock fails here).
vgate_assert 01 serial-contains 'gonet: clock ok'
vgate_assert 01 serial-absent 'gonet: clock DEAD'
vgate_assert 01 serial-contains 'gonet: failclosed ms='

vgate_assert 02 serial-contains 'gonet: connected'
vgate_assert 02 serial-contains 'gonet: hb='
vgate_assert 02 serial-contains 'gonet: read failed closed err='
# Phase 2.1: the same clock proof on the peer-goes-dark run.
vgate_assert 02 serial-contains 'gonet: clock ok'
vgate_assert 02 serial-absent 'gonet: clock DEAD'
vgate_assert 02 serial-contains 'gonet: failclosed ms='
vgate_assert 02 serial-contains 'gonet: heartbeat survived load'
vgate_assert 02 serial-contains 'gonet OK'
vgate_assert 02 output-contains "NET-TCP: answered the guest's SYN"
# The ORDER proof: a heartbeat line must appear AFTER the fail-closed line,
# i.e. the second goroutine kept running while the read was failing.
vgate_assert 02 python-archive tools/gate/spec-support/go-net.pyar assert-02-python-01

# --- M67a (#1446): the vi socket surface, the N5 bar -----------------------

# Run 03 -- the host round trip through vi: DNS-resolve a NAME (the host
# responder answers myhost.local -> 10.0.0.2), then Dial/Send/Recv the GET.
vgate_run 03 -- --net '$RUN_DIR/cap3.bin' --net-arp-respond 10.0.0.2 \
    --net-dns-respond 10.0.0.2:53 --net-tcp-respond 10.0.0.2:8080 \
    --script '$RUN_DIR/script-vidns.txt' --script-expect 'gonet OK' --timeout 120

vgate_assert 03 serial-contains 'govinet: vidns start'
vgate_assert 03 serial-contains 'govinet: vidns resolved myhost.local -> 10.0.0.2'
vgate_assert 03 serial-contains 'govinet: vidns connected'
vgate_assert 03 serial-contains 'govinet: vidns sent n='
vgate_assert 03 serial-contains 'govinet: vidns body total='
vgate_assert 03 serial-contains 'gonet OK'
vgate_assert 03 output-contains "NET-DNS: answered the guest's DNS query for 'myhost.local'"
vgate_assert 03 output-contains "NET-TCP: answered the guest's HTTP request with 200 OK"
vgate_assert 03 serial-absent 'govinet: FAIL'
vgate_assert 03 serial-absent '[EXC] parking:'

# Run 04 -- the loopback bar: the vi UDP seam's own-IP datagram comes back
# to the guest's own listen ring. No --net is armed: there is no device to
# leak onto, so a pass IS the loopback proof.
vgate_run 04 -- --script '$RUN_DIR/script-viloop.txt' --script-expect 'gonet OK' --timeout 120

vgate_assert 04 serial-contains 'govinet: viloop start'
vgate_assert 04 serial-contains 'govinet: viloop bound'
vgate_assert 04 serial-contains 'govinet: viloop sent n=4'
vgate_assert 04 serial-contains 'govinet: viloop echoed n=12'
vgate_assert 04 serial-contains 'gonet OK'
vgate_assert 04 serial-absent 'govinet: viloop no echo'
vgate_assert 04 serial-absent 'govinet: FAIL'

# Run 05 -- the closed-port drop: 8081 has no responder, so the connect
# waits in the kernel for its 30 s window and then refuses (rc = -1, the
# kernel's einval on connect timeout) while the heartbeat keeps printing.
vgate_run 05 -- --net '$RUN_DIR/cap5.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:8080 \
    --script '$RUN_DIR/script-viclosed.txt' --script-expect 'gonet OK' --timeout 120

vgate_assert 05 serial-contains 'govinet: viclosed start'
vgate_assert 05 serial-contains 'govinet: viclosed dialing 10.0.0.2:8081'
vgate_assert 05 serial-contains 'govinet: viclosed refused rc=-1'
vgate_assert 05 serial-contains 'govinet: heartbeat survived load'
vgate_assert 05 serial-contains 'gonet OK'
vgate_assert 05 serial-absent 'govinet: FAIL'
vgate_assert 05 serial-absent '[EXC] parking:'
# The ORDER proof for a BLOCKING Dial: the heartbeat ran before the dial
# started, and — the point — it kept running across the 30 s refused dial.
vgate_assert 05 python-archive tools/gate/spec-support/go-net.pyar assert-05-python-01

# No injection, NAT, relay, or other TCP responder is armed. Port 8081
# goes unanswered by construction; the responder matches ONLY port 8080.
vgate_run connect -- --net '$RUN_DIR/connect.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:8080 --script '$RUN_DIR/script-connect.txt' \
    --script2 '$RUN_DIR/script-connect-after.txt' --script2-after 'netconnect: done' \
    --script-expect 'netconnect-observed' --timeout 120

vgate_run connect-legacy -- --net '$RUN_DIR/connect-legacy.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:8080 --script '$RUN_DIR/script-connect-legacy.txt' \
    --script2 '$RUN_DIR/script-connect-after.txt' --script2-after 'netconnect: done' \
    --script-expect 'netconnect-observed' --timeout 120

vgate_assert connect serial-contains 'netconnect: no owner'
vgate_assert connect serial-contains 'netconnect: reconnected'
vgate_assert connect serial-contains 'netconnect: GET and close ok'
vgate_assert connect serial-absent 'netconnect: FAIL'
vgate_assert connect serial-absent '[EXC] parking:'
vgate_assert connect output-contains "NET-TCP: answered the guest's HTTP request with 200 OK"
vgate_assert connect python-archive tools/gate/spec-support/go-net.pyar assert-connect-python-01

vgate_assert connect-legacy serial-contains 'netconnect: no owner'
vgate_assert connect-legacy serial-contains 'netconnect: GET and close ok'
vgate_assert connect-legacy serial-absent 'netconnect: FAIL'
vgate_assert connect-legacy serial-absent '[EXC] parking:'
vgate_assert connect-legacy output-contains "NET-TCP: answered the guest's HTTP request with 200 OK"
vgate_assert connect-legacy python-archive tools/gate/spec-support/go-net.pyar assert-connect-legacy-python-01

# --- M99f (#2184): socket multiplicity ------------------------------------
# The sshd+agentd+rfb shape: three processes each hold a vi.Listen slot-30
# listener — three coexisting table listeners, distinct owners — while the
# host dials two of them at once: two live connections, distinct 5-tuples,
# in one capture. The listener-only 6003 proves the table holds more than
# the two sockets a connection pair needs. Each accepted process exits
# after the peer's FIN, so owner death also reclaims the sockets.

vgate_file listener.go <<'EOF'
package main

import (
    "strconv"
    "virelai/vi"
    "virelai/vsys"
)

func fail(s string) {
    vsys.Println("listener: FAIL " + s)
    vsys.Exit(1)
}

func main() {
    args := vi.Args()
    if len(args) < 2 {
        fail("no port")
    }
    p, err := strconv.ParseUint(args[1], 10, 16)
    if err != nil {
        fail("bad port " + args[1])
    }
    tag := strconv.Itoa(int(p))
    ln, err := vi.Listen(uint16(p))
    if err != nil {
        fail("listen " + tag + " " + err.Error())
    }
    vsys.Println("listener: listen " + tag)
    if err := ln.Accept(); err != nil {
        fail("accept " + tag + " " + err.Error())
    }
    vsys.Println("listener: accepted " + tag)
    if _, err := ln.Send([]byte("hello from " + tag)); err != nil {
        fail("send " + tag + " " + err.Error())
    }
    buf := make([]byte, vi.TCPPayloadMax)
    _, _ = ln.Recv(buf) // drains the peer's FIN (readable-but-empty = gone)
    vsys.Println("listener: done " + tag)
    vsys.Exit(0)
}
EOF

vgate_file script-multi.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOLISTEN.ELF 6001
exec GOLISTEN.ELF 6002
exec GOLISTEN.ELF 6003
EOF

vgate_file script-multi-end.txt <<'EOF'
echo multi-finished
EOF

vgate_setup_python_archive tools/gate/spec-support/go-net.pyar setup-04

# The two 'done' markers are unordered across the two connections, so the
# run ends on a script2 echo fired by a bounded delay after the SECOND
# connection's listener reports — the same script2-delay mechanism the
# live-net-tcp black-hole run uses.
vgate_run multi -- --net '$RUN_DIR/multi.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:6001 --net-tcp-connect 10.0.0.1:6002 \
    --net-tcp-connect-after 'listener: listen 6003' \
    --script '$RUN_DIR/script-multi.txt' \
    --script2 '$RUN_DIR/script-multi-end.txt' --script2-after 'listener: done 6002' --script2-delay 8 \
    --script-expect 'multi-finished' --timeout 120

vgate_assert multi serial-contains 'listener: listen 6001'
vgate_assert multi serial-contains 'listener: listen 6002'
vgate_assert multi serial-contains 'listener: listen 6003'
vgate_assert multi serial-contains 'listener: accepted 6001'
vgate_assert multi serial-contains 'listener: accepted 6002'
vgate_assert multi serial-contains 'listener: done 6001'
vgate_assert multi serial-contains 'listener: done 6002'
vgate_assert multi serial-absent 'listener: FAIL'
vgate_assert multi serial-absent '[EXC] parking:'
vgate_assert multi output-contains 'NET-TCP-CONNECT: sent SYN to 10.0.0.1:6001'
vgate_assert multi output-contains 'NET-TCP-CONNECT: sent SYN to 10.0.0.1:6002'
vgate_assert multi output-contains 'NET-TCP-CONNECT: handshake complete'
vgate_assert multi python-archive tools/gate/spec-support/go-net.pyar assert-multi-python-01

# --- M99g (#2185): per-handle outbound conns -----------------------------
# One process now holds several outbound vi.Dial connections: op-10 of
# the slot-80 socket ABI mints a table handle per Dial, priced against
# the kernel's own owner_limit (4 per process). The fifth Dial is the
# bound's own ENOSPC, surfaced as ErrConnBusy BY NAME — there is no
# userland copy of the bound. Two of the held conns carry data so the
# capture shows two distinct guest source ports with interleaved
# lifecycles; GONETSTAT.ELF runs alongside and its `netstat: sock`
# diff-log must list the live conns with the owner's pid.

vgate_file dialpair.go <<'EOF'
package main

import (
	"errors"
	"time"

	"virelai/vi"
	"virelai/vsys"
)

func fail(s string) {
	vsys.Println("dialpair: FAIL " + s)
	vsys.Exit(1)
}

func main() {
	// Four concurrent outbound connections from ONE process. The kernel
	// table's per-owner bound is 4, so these must all succeed — and each
	// answer is a distinct per-connection handle. (Channels, not the sync
	// package: the fixture must stay inside the kernel's text gap.)
	conns := make([]*vi.Conn, 4)
	errs := make([]error, 4)
	done := make(chan int, len(conns))
	for i := range conns {
		go func(i int) {
			conns[i], errs[i] = vi.DialTimeout("10.0.0.2", 8080, 15*time.Second)
			done <- i
		}(i)
	}
	for range conns {
		<-done
	}
	seen := make(map[uint64]bool)
	for i, c := range conns {
		if errs[i] != nil {
			fail("dial refused " + errs[i].Error())
		}
		if c == nil {
			fail("dial returned no conn")
		}
		if seen[c.Handle()] {
			fail("two dials share a handle")
		}
		seen[c.Handle()] = true
		vsys.Println("dialpair: open h=" + vsys.Itoa64(int64(c.Handle())))
	}

	// The fifth Dial meets the kernel's ENOSPC — named ErrConnBusy, not
	// a userland singleton guard (there is none any more).
	c5, err := vi.DialTimeout("10.0.0.2", 8080, 5*time.Second)
	if c5 != nil || err == nil {
		fail("fifth dial succeeded")
	}
	if !errors.Is(err, vi.ErrConnBusy) {
		fail("fifth dial = " + err.Error())
	}
	vsys.Println("dialpair: fifth refused busy")

	// Hold the pair long enough for GONETSTAT's ~1 Hz refresh to log the
	// live rows, then carry data on both — two live connections, two
	// distinct source ports on the wire.
	holdUntil := vi.Nanos() + 3_000_000_000
	for vi.Nanos() < holdUntil {
		vi.Yield()
	}
	_ = conns[2].Close()
	_ = conns[3].Close()
	dataDone := make(chan int, 2)
	for i := 0; i < 2; i++ {
		go func(i int, c *vi.Conn) {
			tag := "one"
			if i == 1 {
				tag = "two"
			}
			if _, err := c.Send([]byte("GET /" + tag + " HTTP/1.0\r\n\r\n")); err != nil {
				fail("send " + tag + " " + err.Error())
			}
			c.SetRecvDeadline(15_000_000_000)
			buf := make([]byte, vi.TCPPayloadMax)
			n, err := c.Recv(buf)
			if err != nil || n < 15 || string(buf[:15]) != "HTTP/1.0 200 OK" {
				fail("recv " + tag)
			}
			vsys.Println("dialpair: data " + tag)
			dataDone <- i
		}(i, conns[i])
	}
	<-dataDone
	<-dataDone
	_ = conns[0].Close()
	_ = conns[1].Close()
	vsys.Println("dialpair: done")
	vsys.Exit(0)
}
EOF

vgate_file script-dialpair.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GONETSTAT.ELF
exec GO2DIAL.ELF
EOF

vgate_file script-dialpair-end.txt <<'EOF'
echo dialpair-finished
EOF

vgate_setup_python_archive tools/gate/spec-support/go-net.pyar setup-05

# script2 ends the run a beat after the pair finishes: the markers are all
# emitted by then, and netstat's diff-log has already printed the rows.
vgate_run dialpair -- --net '$RUN_DIR/dialpair.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:8080 \
    --script '$RUN_DIR/script-dialpair.txt' \
    --script2 '$RUN_DIR/script-dialpair-end.txt' --script2-after 'dialpair: done' --script2-delay 8 \
    --script-expect 'dialpair-finished' --timeout 120

vgate_assert dialpair serial-contains 'netstat: ready'
vgate_assert dialpair serial-contains 'dialpair: fifth refused busy'
vgate_assert dialpair serial-contains 'dialpair: data one'
vgate_assert dialpair serial-contains 'dialpair: data two'
vgate_assert dialpair serial-contains 'dialpair: done'
vgate_assert dialpair serial-absent 'dialpair: FAIL'
vgate_assert dialpair serial-absent '[EXC] parking:'
vgate_assert dialpair python-archive tools/gate/spec-support/go-net.pyar assert-dialpair-python-01

# --- M95 prerequisite #2029: stdlib `net` on GOOS=virelai ---------------
# The package compiles for in-process IPC only: net.Pipe is a real Conn
# pair (channel plumbing, no netFD), while every path that would need a
# kernel socket — dial, listen, DNS, interface enumeration — refuses with
# a named error. GOPIPE.ELF is pure stdlib: no `virelai/vi` socket seam,
# so a pass proves the std `net` port itself, not the SDK. The run arms
# no network attachment on purpose: in-process IPC needs no peer.

vgate_file gonetpipe.go <<'EOF'
package main

import (
	"errors"
	"fmt"
	"io"
	"net"
	"os"
	"strings"
	"time"
)

var failed bool

func fail(s string) {
	fmt.Println("gonetpipe: FAIL " + s)
	failed = true
}

// expectRefusal pins the contract this port sells: every path that would
// need a kernel socket refuses with a named error (ENOSYS renders as
// "function not implemented"), never a silent success and never a lie.
func expectRefusal(what string, err error) {
	switch {
	case err == nil:
		fail(what + " succeeded")
	case !strings.Contains(err.Error(), "not implemented"):
		fail(what + " refused with an unnamed error: " + err.Error())
	default:
		fmt.Println("gonetpipe: refused " + what + ": " + err.Error())
	}
}

func main() {
	fmt.Println("gonetpipe: start")

	// The in-process proof: net.Pipe is a synchronous Conn pair over
	// channels — no netFD, no socket — so it is the one std transport
	// this port can run.
	c1, c2 := net.Pipe()
	go func() {
		buf := make([]byte, 64)
		for {
			n, err := c1.Read(buf)
			if err != nil {
				return
			}
			if _, err := c1.Write(buf[:n]); err != nil {
				return
			}
		}
	}()

	msg := []byte("net29-pipe-echo")
	if n, err := c2.Write(msg); err != nil || n != len(msg) {
		fail(fmt.Sprintf("pipe write n=%d err=%v", n, err))
	}
	buf := make([]byte, 64)
	c2.SetReadDeadline(time.Now().Add(5 * time.Second))
	if n, err := c2.Read(buf); err != nil || string(buf[:n]) != string(msg) {
		fail(fmt.Sprintf("pipe echo n=%d err=%v got=%q", n, err, buf[:n]))
	} else {
		fmt.Println("gonetpipe: pipe roundtrip ok")
	}

	// Deadline honesty: a read with nothing to read must expire, and the
	// error must report Timeout() — not a socket refusal.
	c2.SetReadDeadline(time.Now().Add(50 * time.Millisecond))
	if _, err := c2.Read(buf); err == nil {
		fail("pipe deadline read succeeded")
	} else if te, ok := err.(net.Error); !ok || !te.Timeout() {
		fail("pipe deadline error is not a timeout: " + err.Error())
	} else {
		fmt.Println("gonetpipe: deadline ok")
	}
	c2.SetReadDeadline(time.Time{})

	// Close honesty: after c1.Close the peer sees ErrClosedPipe on write
	// and io.EOF on read — the stock pipe semantics, unmodified.
	if err := c1.Close(); err != nil {
		fail("pipe close: " + err.Error())
	}
	if _, err := c2.Write([]byte("x")); !errors.Is(err, io.ErrClosedPipe) {
		fail(fmt.Sprintf("pipe write after peer close err=%v", err))
	} else {
		fmt.Println("gonetpipe: close ok")
	}
	c2.Close()

	// The refusal half of the port: external operations refuse with a
	// named error. Nothing below touches a device — there is none armed.
	_, err := net.Dial("tcp", "127.0.0.1:1")
	expectRefusal("dial-tcp", err)
	_, err = net.Listen("tcp", "127.0.0.1:0")
	expectRefusal("listen-tcp", err)
	_, err = net.Listen("unix", "/tmp/gonetpipe.sock")
	expectRefusal("listen-unix", err)
	_, err = net.ListenPacket("udp", "127.0.0.1:0")
	expectRefusal("listen-udp", err)
	_, err = net.Dial("unix", "/tmp/gonetpipe.sock")
	expectRefusal("dial-unix", err)
	_, err = net.LookupHost("gonetpipe.invalid")
	expectRefusal("lookup", err)
	_, err = net.Interfaces()
	expectRefusal("interfaces", err)
	_, err = net.InterfaceAddrs()
	expectRefusal("interface-addrs", err)

	if failed {
		fmt.Println("gonetpipe: FAILED")
		os.Exit(1)
	}
	fmt.Println("gonetpipe: done")
	os.Exit(0)
}
EOF

vgate_file script-pipe.txt <<'EOF'
exec GOPIPE.ELF
EOF

vgate_setup_python_archive tools/gate/spec-support/go-net.pyar setup-06

vgate_run pipe -- --script '$RUN_DIR/script-pipe.txt' --script-expect 'gonetpipe: done' --timeout 120

vgate_assert pipe serial-contains 'gonetpipe: start'
vgate_assert pipe serial-contains 'gonetpipe: pipe roundtrip ok'
vgate_assert pipe serial-contains 'gonetpipe: deadline ok'
vgate_assert pipe serial-contains 'gonetpipe: close ok'
vgate_assert pipe serial-contains 'gonetpipe: refused dial-tcp'
vgate_assert pipe serial-contains 'gonetpipe: refused listen-tcp'
vgate_assert pipe serial-contains 'gonetpipe: refused listen-unix'
vgate_assert pipe serial-contains 'gonetpipe: refused listen-udp'
vgate_assert pipe serial-contains 'gonetpipe: refused dial-unix'
vgate_assert pipe serial-contains 'gonetpipe: refused lookup'
vgate_assert pipe serial-contains 'gonetpipe: refused interfaces'
vgate_assert pipe serial-contains 'gonetpipe: refused interface-addrs'
vgate_assert pipe serial-absent 'gonetpipe: FAIL'
vgate_assert pipe serial-absent '[EXC] parking:'

# --- M117c (#2475, ADR 0057): the v6 transport legs -----------------------
# UDP/IPv6 echo + TCP/IPv6 connect through the hermetic peer. The guest's
# global forms from the RA's PIO + the EUI-64 IID ('net: v6 g6=... valid'
# gates script2 — a connect before SLAAC settles would refuse no_src6),
# the peer resolves through --net-ndp-respond, and the legs are:
#   * `net udp6 listen/send/recv` — the monitor's own v6 datagram drive;
#   * GOCONNECT6.ELF — `vi.Dial` on the BRACKETED v6 literal, then
#     GET/200/close on the TCP6 responder;
#   * GOPING.ELF on a bare v6 literal — the ping6 marshal (slots 59/60
#     with the family tag).
# HOST PREREQUISITE beyond the listed ones:
#   bash tools/go/build-goping.sh -> .build/go/GOPING.ELF

vgate_file connect6.go <<'EOF'
package main

import (
    "time"
    "virelai/vi"
    "virelai/vsys"
)

func fail(s string) {
    vsys.Println("net6connect: FAIL " + s)
    vsys.Exit(1)
}

func main() {
    // M117c (#2475): the bracketed v6 literal — the tagged op-10 marshal.
    vsys.Println("net6connect: dialing [2001:db8:64::ff:fe00:2]:8080")
    c, err := vi.DialTimeout("[2001:db8:64::ff:fe00:2]", 8080, 5*time.Second)
    if err != nil { fail("dial " + err.Error()) }
    if !c.IsV6() { fail("conn not family v6") }
    vsys.Println("net6connect: connected")
    if _, err = c.Send([]byte("GET / HTTP/1.0\r\n\r\n")); err != nil { fail("send") }
    c.SetRecvDeadline(5_000_000_000)
    buf := make([]byte, vi.TCPPayloadMax)
    n, err := c.Recv(buf)
    if err != nil || n < 15 || string(buf[:15]) != "HTTP/1.0 200 OK" { fail("GET response") }
    if err = c.Close(); err != nil { fail("close") }
    vsys.Println("net6connect: GET and close ok")
    vsys.Println("net6connect: done")
    vsys.Exit(0)
}
EOF

vgate_file script-v6-ready.txt <<'EOF'
echo v6-ready
EOF

vgate_file script-v6.txt <<'EOF'
net ndp 2001:db8:64::ff:fe00:2
net ip6
net ndp 2001:db8:64::ff:fe00:2
net udp6 listen 7000
net udp6 send 2001:db8:64::ff:fe00:2 5555 4
net udp6 recv 7000
exec GOCONNECT6.ELF
exec GOPING.ELF -c 2 2001:db8:64::ff:fe00:2
echo v6-transport-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/go-net.pyar setup-07

vgate_setup_python_archive tools/gate/spec-support/go-net.pyar setup-08

# Run v6 -- the hermetic v6 fleet: the RA arms SLAAC, the NDP responder
# resolves the peer, then the UDP echo, the TCP6 connect and the ping6
# legs all land on the same peer.
vgate_run v6 -- --net '$RUN_DIR/v6.bin' \
    --net-ra-respond '2001:db8:64::/64' \
    --net-ndp-respond '2001:db8:64::ff:fe00:2' \
    --net-icmp6-respond '2001:db8:64::ff:fe00:2' \
    --net-udp6-respond '[2001:db8:64::ff:fe00:2]:5555' \
    --net-tcp6-respond '[2001:db8:64::ff:fe00:2]:8080' \
    --script '$RUN_DIR/script-v6-ready.txt' \
    --script2 '$RUN_DIR/script-v6.txt' --script2-after 'net: v6 g6=2001:db8:64::ff:fe00:1 valid' \
    --script-expect 'v6-transport-ok' --timeout 120

vgate_assert v6 output-contains 'net-ra-respond: ENABLED'
vgate_assert v6 output-contains 'net-udp6-respond: ENABLED'
vgate_assert v6 output-contains 'net-tcp6-respond: ENABLED'
vgate_assert v6 serial-contains 'net: v6 g6=2001:db8:64::ff:fe00:1 valid'
vgate_assert v6 serial-contains 'net ndp: 2001:db8:64::ff:fe00:2 is at 02:00:00:00:00:02'
vgate_assert v6 serial-contains 'net udp6: listening on 7000'
vgate_assert v6 serial-contains 'net udp6: sent 4 bytes to 2001:db8:64::ff:fe00:2:5555'
vgate_assert v6 serial-contains 'net udp6 recv: [0] len=4'
vgate_assert v6 serial-contains 'net udp6 recv: 01 02 03 04'
vgate_assert v6 serial-contains 'net6connect: connected'
vgate_assert v6 serial-contains 'net6connect: GET and close ok'
vgate_assert v6 serial-contains 'net6connect: done'
vgate_assert v6 serial-contains 'PING6 2001:db8:64::ff:fe00:2'
vgate_assert v6 serial-contains '2 packets received, 0% packet loss'
vgate_assert v6 serial-contains 'v6-transport-ok'
vgate_assert v6 serial-absent 'net6connect: FAIL'
vgate_assert v6 serial-absent '[EXC] parking:'
vgate_assert v6 output-contains 'NET-UDP6: answered'
vgate_assert v6 output-contains 'NET-TCP6: answered'
vgate_assert v6 output-contains 'NET-ICMP6: answered'
# The wire walk: the capture carries the guest's frames only — every
# 0x86dd frame either the autonomous SLAAC/NDP traffic or the legs'
# UDP/TCP/echo frames. The UDP datagram's pseudo-header checksum and the
# SYN's are recomputed here — a corrupt one could not have been answered.
vgate_assert v6 python-archive tools/gate/spec-support/go-net.pyar assert-v6-python-01

# --- M179c (#3152): relay loss recovery — loss-rx, loss-tx, stall ----------
# The `:relay` responder now keeps guest-bound bytes until the guest ACKs
# them and retransmits on RTO + three duplicate ACKs. The legs inject loss
# through VIRELAI_NET_DROP's gate channel: the DSL forwards no per-run
# environment, so each leg stages `net-drop-<tag>` (the relay resolves its
# tag from the harness-owned `--serial vm-serial-<tag>.log` argv). GONETLOSS
# moves a multi-segment request AND a multi-segment reply so `every 5th`
# fires in both directions; the reply's tail is the N10 responder's pinned
# body, byte-checked by the fixture. The stall leg drops every guest-bound
# segment — the bounded retransmission budget exhausts and the relay's
# named RST lands (~160 s at the 200 ms doubling schedule).

vgate_file net-drop-loss-rx <<'EOF'
rx:5
EOF

vgate_file net-drop-loss-tx <<'EOF'
tx:5
EOF

vgate_file net-drop-stall <<'EOF'
rx:1
EOF

vgate_file script-loss.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GONETLOSS.ELF
EOF

vgate_file gonetloss.go <<'EOF'
// GONETLOSS.ELF — the M179c (#3152) relay-loss fixture: a multi-segment
// request upstream and a multi-segment reply down, so an every-5th drop
// fires in each direction. The reply's tail is the N10 responder's
// pinned body; the fixture prints `gonetloss: done` when the byte stream
// is intact and `gonetloss: reset` when the peer RSTs (the stall leg's
// bounded retransmission exhaustion).
package main

import (
	"virelai/vsys"
)

func main() {
	vsys.Println("gonetloss: start")
	conn, err := vsys.Dial("10.0.0.2", 8080)
	if err != nil {
		vsys.Println("gonetloss: dial failed err=" + err.Error())
		vsys.Exit(1)
		return
	}
	// ~8 KiB of patterned request ending in END\n — six-plus segments,
	// so tx:5 drops at least one.
	req := make([]byte, 8192)
	for i := range req {
		req[i] = byte('A' + i%23)
	}
	copy(req[8192-4:], "END\n")
	// Conn.Write emits at most one segment per call (TCPPayloadMax) and
	// reports the unsent tail as ErrShortWrite — the io.Writer contract
	// net_test.go pins. Loop until the whole request is on the wire.
	sent := 0
	for sent < len(req) {
		n, err := conn.Write(req[sent:])
		sent += n
		if err != nil && err != vsys.ErrShortWrite {
			vsys.Println("gonetloss: write failed err=" + err.Error())
			vsys.Exit(1)
			return
		}
		if n == 0 {
			vsys.Println("gonetloss: write failed err=zero progress")
			vsys.Exit(1)
			return
		}
	}
	vsys.Println("gonetloss: wrote request n=8192")
	// The stall leg's relay RST lands after the ~160 s bounded-resend
	// schedule; the read deadline must outwait it.
	conn.SetReadDeadline(240_000_000_000)
	marker := "Hello from VirelaiOS Host!\n"
	resp := make([]byte, 0, 16384)
	saw := false
	for i := 0; i < 64; i++ {
		buf := make([]byte, vsys.TCPPayloadMax)
		n, err := conn.Read(buf)
		if err != nil {
			vsys.Println("gonetloss: read err=" + err.Error())
			if len(resp) == 0 || !saw {
				vsys.Println("gonetloss: reset")
				vsys.Exit(0)
			}
			break
		}
		resp = append(resp, buf[:n]...)
		// The 27-byte marker can straddle two reads — Read boundaries
		// follow the relay's emit schedule, not the stream's — so scan
		// the accumulated body, not one buffer.
		for j := 0; j+len(marker) <= len(resp); j++ {
			if string(resp[j:j+len(marker)]) == marker {
				saw = true
				break
			}
		}
		if n < vsys.TCPPayloadMax {
			break
		}
	}
	if !saw || len(resp) < 6000 {
		vsys.Println("gonetloss: FAIL body total=" + vsys.Itoa64(int64(len(resp))))
		vsys.Exit(1)
		return
	}
	vsys.Println("gonetloss: body intact total=" + vsys.Itoa64(int64(len(resp))))
	vsys.Println("gonetloss: done")
	vsys.Exit(0)
}
EOF

vgate_file gonetloss-srv.py <<'EOF'
import socket, sys

# M179c (#3152): the upstream behind --net-tcp-respond-relay. Reads the
# fixture's request to its END\n terminator (byte-checked into a receipt
# the gate asserts), answers a >8-segment body whose tail is the N10
# responder's pinned "Hello from VirelaiOS Host!\n", closes.
port, logpath = int(sys.argv[1]), sys.argv[2]
log = open(logpath, "w")
ls = socket.socket()
ls.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
ls.bind(("127.0.0.1", port))
ls.listen(4)
log.write("GONETLOSS-SRV: listening on 127.0.0.1:%d\n" % port)
log.flush()
body_tail = b"Hello from VirelaiOS Host!\n"
body = bytes((66 + i % 57) for i in range(10000 - len(body_tail))) + body_tail
reply = b"HTTP/1.0 200 OK\r\nContent-Length: %d\r\n\r\n" % len(body) + body
while True:
    conn, _ = ls.accept()
    try:
        req = b""
        while not req.endswith(b"END\n") and len(req) < 65536:
            chunk = conn.recv(4096)
            if not chunk:
                break
            req += chunk
        ok = req.endswith(b"END\n") and len(req) == 8192
        log.write("GONETLOSS-SRV: request %s bytes=%d\n" % ("intact" if ok else "CORRUPT", len(req)))
        log.flush()
        conn.sendall(reply)
        log.write("GONETLOSS-SRV: served %d-byte reply\n" % len(reply))
        log.flush()
    finally:
        conn.close()
EOF

vgate_setup_python_archive tools/gate/spec-support/go-net.pyar setup-09

vgate_setup_python_archive tools/gate/spec-support/go-net.pyar setup-10

# loss-rx -- every 5th guest-bound segment is discarded: the relay's own
# retransmission (RTO + dup-ACK) repairs it; the pinned body lands intact.
vgate_run loss-rx -- --net '$RUN_DIR/loss-rx.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:8080:relay --net-tcp-respond-relay 127.0.0.1:24080 \
    --script '$RUN_DIR/script-loss.txt' --script-expect 'gonetloss: done' --timeout 180

vgate_assert loss-rx serial-contains 'gonetloss: wrote request n=8192'
vgate_assert loss-rx serial-contains 'gonetloss: body intact total='
vgate_assert loss-rx serial-contains 'gonetloss: done'
vgate_assert loss-rx serial-absent 'gonetloss: FAIL'
vgate_assert loss-rx serial-absent '[EXC] parking:'
vgate_assert loss-rx output-contains 'VIRELAI_NET_DROP armed (rx:5)'
vgate_assert loss-rx output-contains 'dropped guest-bound segment #5'
vgate_assert loss-rx output-contains 'retransmitted'
vgate_assert loss-rx python-archive tools/gate/spec-support/go-net.pyar assert-loss-rx-python-01

# loss-tx -- every 5th guest->host segment is discarded: the guest's own
# retransmission (existing kernel path) lands the request intact.
vgate_run loss-tx -- --net '$RUN_DIR/loss-tx.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:8080:relay --net-tcp-respond-relay 127.0.0.1:24080 \
    --script '$RUN_DIR/script-loss.txt' --script-expect 'gonetloss: done' --timeout 180

vgate_assert loss-tx serial-contains 'gonetloss: wrote request n=8192'
vgate_assert loss-tx serial-contains 'gonetloss: body intact total='
vgate_assert loss-tx serial-contains 'gonetloss: done'
vgate_assert loss-tx serial-absent 'gonetloss: FAIL'
vgate_assert loss-tx serial-absent '[EXC] parking:'
vgate_assert loss-tx output-contains 'VIRELAI_NET_DROP armed (tx:5)'
vgate_assert loss-tx output-contains 'dropped guest->host segment #5'
vgate_assert loss-tx python-archive tools/gate/spec-support/go-net.pyar assert-loss-tx-python-01

# stall -- every guest-bound segment is discarded: the bounded
# retransmission budget exhausts and the relay's named RST lands — the
# same observable reset the old stallLimit emitted.
vgate_run stall -- --net '$RUN_DIR/stall.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:8080:relay --net-tcp-respond-relay 127.0.0.1:24080 \
    --script '$RUN_DIR/script-loss.txt' --script-expect 'gonetloss: reset' --timeout 300

vgate_assert stall serial-contains 'gonetloss: wrote request n=8192'
vgate_assert stall serial-contains 'gonetloss: reset'
vgate_assert stall serial-absent 'gonetloss: FAIL'
vgate_assert stall serial-absent '[EXC] parking:'
vgate_assert stall output-contains 'VIRELAI_NET_DROP armed (rx:1)'
vgate_assert stall output-contains 'retransmission attempts'
