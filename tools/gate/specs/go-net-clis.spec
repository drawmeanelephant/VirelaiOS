# go-net-clis.spec -- M71n (issue #1573) class-B gate: the Go net CLIs are
# reached BY TYPING THEM AT A GOSH PROMPT on a live network.
#
# The card's daily bar is "type a net verb in GOSH and get a Go program". Two
# things could be true while that bar is still unmet: the binaries exist but
# nothing names them (deliverable 1's `help` half, pinned by the host tests in
# user/go/sh -- TestHelpNamesTheNetCLIs), or GOSH cannot actually launch them
# over a real device. This spec is the second half, and it is the only place
# that runs: the exec goes through GOSH's OWN parser and RunExternal seam, so
# the marker below is GOSH's child's output, not the monitor's.
#
#   boot 01   GOSH (serial console) types `exec GOPING.ELF -c 3 10.0.0.2`
#             against the runner's ICMP responder  -> 3 round trips, exit 0
#   boot 02   GOSH types `exec GOFETCH.ELF https://10.0.0.2:24533/`
#             against the pinned TLS 1.3 fixture relayed to the guest
#             ->  `gofetch: handshake ok` / `gofetch: body complete`
#   boot 03   M83b (#1775): GOSH types `time sync 10.0.0.2`, `echo rc=$?` and
#             `date` against the runner's SNTP responder serving host time
#             +3600 s -> the guest clock is STEPPED an hour forward, exit 0,
#             and the next `date` reads the new clock
#   boot 04   M83b: the same three lines with NO responder -> one query on the
#             wire, `no reply ... clock untouched`, exit 1, and `date` still
#             reads the boot clock
#   boot 05   M83b: bare `time sync` (the default NAME) with no network at all
#             -> the live-net-offline sentence, `clock untouched`, exit 1, and
#             no DNS query attempted
#   boot 06   M99i (#2187): GOSH types `exec GODNS.ELF example.com 10.0.0.2`
#             against the runner's DNS responder -> the deep resolver's
#             Answer, `dns: status=ok`, one ephemeral-port wire query
#   boot 07   M198c (#3383): GOSH types `exec GONETSTAT.ELF discover
#             _workstation._tcp`; --net-inject publishes a fake
#             _workstation._tcp response frame once the guest's query
#             marker prints -> the deduped service line names
#             gate-ws/gate-host/9999, exactly two QU queries ride the
#             wire (the bounded window), rc=0
#   boot 08   M198c: the same verb on the observed VZ NAT signature
#             (net ip 192.168.64.2) -> `discover needs bridged`, rc=1,
#             zero mDNS frames on the wire
#   boot 09   M198c: the same verb with no network at all ->
#             `discover offline`, rc=1
#
# WHY THE CONSOLE SHELL AND NOT THE WINDOW: a windowed GOSH would need
# GOTABWM.ELF staged and a third live Go runtime (seat + shell + CLI), and
# go-sh.spec records that a THIRD SEQUENTIAL exec from one EL0 parent dies in
# the Go runtime's own schedinit. `GOSH.ELF serial` (ADR 0020 selector 1) is
# the same engine, the same parser and the same RunExternal, with only the
# monitor (Zig) as its parent -- so the two-Go-runtime envelope every
# go-* spec already proves holds here.
#
# WHY A NEW SPEC rather than a run in live-sh.spec: live-sh.spec owns the
# shell CORE (builtins, history, help) on a share with no network at all, and
# the two boots below need `--net` plus a device responder. The split keeps
# that spec's share pristine.
#
# WHAT PROVES THE EXEC CAME FROM GOSH, precisely, because the obvious reading
# is stronger than the wire supports: `exec: loaded <NAME>` is the MONITOR's
# line (kernel/src/monitor.zig cmd_exec) and an EL0 `sys_exec` does not print
# it. So the proof is a negative plus a positive:
#   * `exec: loaded GOPING.ELF` is ABSENT -- the monitor never ran it; and
#   * GOSH's own `gosh: line exec GOPING.ELF ...` submit record is present,
#     which only its line editor and parser produce; and
#   * the child's OWN output follows, ordered after that record.
# The monitor-side script contains neither the typed line nor the child's
# markers, so a boot in which GOSH never spawned the CLI cannot pass.
#
# HOST PREREQUISITE (fails the gate honestly when missing):
#   bash tools/go/build-gosh.sh      ->  .build/go/GOSH.ELF
#   bash tools/go/build-goping.sh    ->  .build/go/GOPING.ELF
#   bash tools/go/build-netdiag.sh   ->  .build/go/{GODNS,GONETSTAT}.ELF
#   bash tools/go/build-web.sh fetch GOFETCH --gate -> .build/go/GOFETCH-GATE.ELF
#   (staged under the GOFETCH.ELF guest name; the gate build carries the
#   AutoClaw test root the boot-02 fixture chains to)

vgate_name go-net-clis "issue #1573 M71n: GOSH execs GOPING.ELF (ICMP) and GOFETCH.ELF (TLS) on a live VZ net; M198c #3383: GONETSTAT.ELF discover"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

# Boot 01, phase 1: the monitor brings the interface up BEFORE the shell takes
# the console (GOSH's serial front-end owns the input once it attaches, so
# these two lines cannot be typed after it).
vgate_file net.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
EOF

# Boot 01, phase 2: hand the console to the shell.
vgate_file sh.txt <<'EOF'
exec GOSH.ELF serial
EOF

vgate_setup_python_archive tools/gate/spec-support/go-net-clis.pyar setup-01

# M83b (#1775): boots 03 and 04 type three lines in one burst. `time sync` is a
# GOSH builtin (no ELF to stage); the host wall clock at setup is the
# reference the served and set epochs are bounded against.
vgate_setup_python_archive tools/gate/spec-support/go-net-clis.pyar setup-02

# M198c (#3383): the fake _workstation._tcp publisher for boot 07 — one
# raw Ethernet frame --net-inject writes once the guest's query marker
# prints. The frame is the QU-answer shape: unicast to the guest's own
# IP:5353 (the only reply form this stack delivers to EL0 — the IPv4 dst
# gate drops multicast-addressed UDP), TTL 255, ports 5353->5353,
# carrying PTR -> SRV/TXT -> A for a service the LAN does not have.
vgate_setup_python_archive tools/gate/spec-support/go-net-clis.pyar setup-03

# Boot 08's phase-1 script: the observed VZ NAT signature — the verb must
# name "needs bridged" before it binds (boot 07's query never fires).
vgate_file net-nat.txt <<'EOF'
net ip 192.168.64.2
EOF

# The TLS 1.3 responder the Go shelf's own fixtures use (leaf.example.com,
# AutoClaw test CA), reached through the runner's :relay -- the recipe
# live-web.spec boot 12 pins.
vgate_setup_python_archive tools/gate/spec-support/go-net-clis.pyar setup-04

# --- boot 01: GOSH execs GOPING.ELF over the ICMP responder ----------------
vgate_run 01 -- \
    --screen '$RUN_DIR/screen-01' \
    --net '$RUN_DIR/cap-01.bin' --net-arp-respond 10.0.0.2 --net-icmp-respond 10.0.0.2 \
    --script '$RUN_DIR/net.txt' \
    --script2 '$RUN_DIR/sh.txt' --script2-after 'net arp: ' \
    --script3 '$RUN_DIR/typed-ping.bin' --script3-after 'gosh: attached' \
    --script-expect 'ping statistics' --timeout 180

vgate_assert 01 serial-contains 'net ip: ip=10.0.0.1'
vgate_assert 01 serial-contains 'gosh: ready'
vgate_assert 01 serial-contains 'gosh: attached'
# The monitor did NOT run it (`exec: loaded` is the monitor's own line, see
# the header): this run cannot be satisfied by a monitor-script exec.
vgate_assert 01 serial-absent 'exec: loaded GOPING.ELF'
# ...and the child's own output. GOPING prints the header before the first
# send, so a header alone would prove only that it started; the statistics
# footer is printed after the last poll and cannot exist unless the ICMP
# round trip completed.
vgate_assert 01 serial-contains 'PING 10.0.0.2 (10.0.0.2): 56 data bytes'
vgate_assert 01 serial-contains '64 bytes from 10.0.0.2: icmp_seq=1'
vgate_assert 01 serial-contains '64 bytes from 10.0.0.2: icmp_seq=2'
vgate_assert 01 serial-contains '64 bytes from 10.0.0.2: icmp_seq=3'
vgate_assert 01 serial-contains '--- 10.0.0.2 ping statistics ---'
vgate_assert 01 serial-contains '3 packets transmitted, 3 packets received, 0% packet loss'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'fatal error: runtime:'
# The typed line is what the shell received: `exec ` is GOSH's own verb, and
# the printed markers are GOSH's `gosh: line ` submit record of it.
vgate_assert 01 python-archive tools/gate/spec-support/go-net-clis.pyar assert-01-python-01

# --- boot 02: GOSH execs GOFETCH.ELF against the TLS fixture ---------------
vgate_run 02 -- \
    --screen '$RUN_DIR/screen-02' \
    --net '$RUN_DIR/cap-02.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:24533:relay --net-tcp-respond-relay 127.0.0.1:24633 \
    --script '$RUN_DIR/net.txt' \
    --script2 '$RUN_DIR/sh.txt' --script2-after 'net arp: ' \
    --script3 '$RUN_DIR/typed-fetch.bin' --script3-after 'gosh: attached' \
    --script-expect 'gofetch: ready' --timeout 240

vgate_assert 02 serial-contains 'gosh: ready'
vgate_assert 02 serial-contains 'gosh: attached'
# See run 01: the monitor's own load line is ABSENT, so the spawn was GOSH's.
vgate_assert 02 serial-absent 'exec: loaded GOFETCH.ELF'
vgate_assert 02 serial-contains 'gofetch: url https://10.0.0.2:24533/'
vgate_assert 02 serial-contains 'gofetch: handshake ok'
vgate_assert 02 serial-contains 'go-net-clis-ok'
vgate_assert 02 serial-contains 'gofetch: body complete'
vgate_assert 02 serial-absent 'gofetch: error'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'fatal error: runtime:'
vgate_assert 02 python-archive tools/gate/spec-support/go-net-clis.pyar assert-02-python-01

# --- boot 03: `time sync` steps the clock from the SNTP responder ----------
# M83b (#1775). The runner answers the guest's UDP :123 query with the HOST
# wall clock + 3600 s, so a correct client must land an hour ahead of the
# boot clock. Three lines are typed at once: the sync, its exit status, and
# `date` -- the read-back through the ordinary slot-66 path, a different code
# path from the client's own after-set read.
vgate_run 03 -- \
    --screen '$RUN_DIR/screen-03' \
    --net '$RUN_DIR/cap-03.bin' --net-arp-respond 10.0.0.2 \
    --net-sntp-respond 10.0.0.2 --net-sntp-skew 3600 \
    --script '$RUN_DIR/net.txt' \
    --script2 '$RUN_DIR/sh.txt' --script2-after 'net arp: ' \
    --script3 '$RUN_DIR/typed-sync.bin' --script3-after 'gosh: attached' \
    --script-expect '(epoch=' --timeout 180

vgate_assert 03 serial-contains 'gosh: attached'
vgate_assert 03 serial-contains 'time sync: synced server=10.0.0.2 stratum=2 delay='
vgate_assert 03 serial-absent 'clock untouched'
vgate_assert 03 output-contains 'NET-SNTP: answered 10.0.0.1:7000 served_unix='
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'fatal error: runtime:'
vgate_assert 03 python-archive tools/gate/spec-support/go-net-clis.pyar assert-03-python-01

# --- boot 04: no reply leaves the clock alone -------------------------------
# M83b. The route is real (ARP resolves 10.0.0.2) but nothing answers UDP
# :123, so the client sends ONE query, waits its 5 s budget and gives up.
# Honest failure is the acceptance: the line names it, the status is 1, and
# the clock `date` then reads is still the boot clock, not a stepped one.
vgate_run 04 -- \
    --screen '$RUN_DIR/screen-04' \
    --net '$RUN_DIR/cap-04.bin' --net-arp-respond 10.0.0.2 \
    --script '$RUN_DIR/net.txt' \
    --script2 '$RUN_DIR/sh.txt' --script2-after 'net arp: ' \
    --script3 '$RUN_DIR/typed-sync.bin' --script3-after 'gosh: attached' \
    --script-expect '(epoch=' --timeout 180

vgate_assert 04 serial-contains 'gosh: attached'
vgate_assert 04 serial-contains 'time sync: no reply from 10.0.0.2 within 5s; clock untouched'
vgate_assert 04 serial-absent 'time sync: synced'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'fatal error: runtime:'
vgate_assert 04 python-archive tools/gate/spec-support/go-net-clis.pyar assert-04-python-01

# --- boot 05: offline says offline ------------------------------------------
# M83b. No --net at all, so the guest has no IP. Bare `time sync` names the
# default server, which needs DNS -- and the client must say "offline" (the
# live-net-offline sentence) before it tries a resolver it cannot reach, not
# surface the resolver's ARP-flavoured send refusal.
vgate_run 05 -- \
    --screen '$RUN_DIR/screen-05' \
    --script '$RUN_DIR/sh.txt' \
    --script3 '$RUN_DIR/typed-sync-default.bin' --script3-after 'gosh: attached' \
    --script-expect '(epoch=' --timeout 120

vgate_assert 05 serial-contains 'gosh: attached'
vgate_assert 05 serial-contains 'time sync: offline — no IP address (set one: net ip <a.b.c.d> or net dhcp)'
vgate_assert 05 serial-contains 'time sync: clock untouched'
vgate_assert 05 serial-absent 'time sync: synced'
vgate_assert 05 serial-absent 'cannot resolve'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'fatal error: runtime:'
vgate_assert 05 python-archive tools/gate/spec-support/go-net-clis.pyar assert-05-python-01

# --- boot 06: GOSH execs GODNS.ELF through the DNS responder -----------------
# M99i (#2187): the deep resolver holds up when the exec comes from GOSH's
# own parser — a third-process proof that the owned-port seam is per-process,
# not per-runtime. Same proof shape as boots 01/02: the monitor's load line
# is absent, GOSH's submit record is present, the child's Answer follows.
vgate_run 06 -- \
    --screen '$RUN_DIR/screen-06' \
    --net '$RUN_DIR/cap-06.bin' --net-arp-respond 10.0.0.2 --net-dns-respond 10.0.0.2 \
    --script '$RUN_DIR/net.txt' \
    --script2 '$RUN_DIR/sh.txt' --script2-after 'net arp: ' \
    --script3 '$RUN_DIR/typed-dns.bin' --script3-after 'gosh: attached' \
    --script-expect 'rc=0' --timeout 180

vgate_assert 06 serial-contains 'gosh: attached'
vgate_assert 06 serial-absent 'exec: loaded GODNS.ELF'
vgate_assert 06 serial-contains 'DNS query for example.com (A) via 10.0.0.2:53'
vgate_assert 06 serial-contains 'Answer: example.com -> 93.184.216.34 (ttl=300s answers=1 ignored=0)'
vgate_assert 06 serial-contains 'dns: status=ok'
vgate_assert 06 serial-contains 'rc=0'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 serial-absent 'fatal error: runtime:'
vgate_assert 06 python-archive tools/gate/spec-support/go-net-clis.pyar assert-06-python-01

# --- boot 07: GOSH execs GONETSTAT.ELF discover — the fake _workstation._tcp -
# M198c (#3383). The runner injects ONE raw response frame the moment the
# guest's `netstat: discover query` marker prints — the unicast QU-answer
# shape, the only reply this stack delivers to EL0. The browse must print
# the deduped PTR -> SRV/TXT -> A chain, and the wire must show exactly
# the bounded window's two 5353->5353 QU queries.
vgate_run 07 -- \
    --screen '$RUN_DIR/screen-07' \
    --net '$RUN_DIR/cap-07.bin' \
    --net-inject '$RUN_DIR/mdns-fixture-07.bin' --net-inject-after 'netstat: discover query' \
    --script '$RUN_DIR/net.txt' \
    --script2 '$RUN_DIR/sh.txt' --script2-after 'net arp: ' \
    --script3 '$RUN_DIR/typed-discover.bin' --script3-after 'gosh: attached' \
    --script-expect 'rc=0' --timeout 180

vgate_assert 07 serial-contains 'gosh: attached'
vgate_assert 07 serial-absent 'exec: loaded GONETSTAT.ELF'
vgate_assert 07 serial-contains 'netstat: discover _workstation._tcp.local'
vgate_assert 07 serial-contains 'netstat: discover query _workstation._tcp.local'
vgate_assert 07 serial-contains 'netstat: discover service gate-ws._workstation._tcp.local host=gate-host.local port=9999 addr=10.0.0.2 txt=txtvers=1;role=gate'
vgate_assert 07 serial-contains 'netstat: discover done types=0 services=1'
vgate_assert 07 serial-contains 'rc=0'
vgate_assert 07 output-contains 'NET-INJECT: sent'
vgate_assert 07 serial-absent '[EXC] parking:'
vgate_assert 07 serial-absent 'fatal error: runtime:'
vgate_assert 07 python-archive tools/gate/spec-support/go-net-clis.pyar assert-07-python-01

# --- boot 08: the NAT signature names "needs bridged" -------------------
# M198c. Same verb, own IP inside the observed VZ NAT subnet — the refusal
# must precede the bind, so the wire carries no mDNS at all.
vgate_run 08 -- \
    --screen '$RUN_DIR/screen-08' \
    --net '$RUN_DIR/cap-08.bin' \
    --script '$RUN_DIR/net-nat.txt' \
    --script2 '$RUN_DIR/sh.txt' --script2-after 'net ip: ip=192.168.64.2' \
    --script3 '$RUN_DIR/typed-discover.bin' --script3-after 'gosh: attached' \
    --script-expect 'rc=1' --timeout 180

vgate_assert 08 serial-contains 'gosh: attached'
vgate_assert 08 serial-absent 'exec: loaded GONETSTAT.ELF'
vgate_assert 08 serial-contains 'netstat: discover needs bridged'
vgate_assert 08 serial-absent 'netstat: discover query'
vgate_assert 08 serial-contains 'rc=1'
vgate_assert 08 serial-absent '[EXC] parking:'
vgate_assert 08 serial-absent 'fatal error: runtime:'
vgate_assert 08 python-archive tools/gate/spec-support/go-net-clis.pyar assert-08-python-01

# --- boot 09: no network names "offline" ----------------------------------
# M198c. No --net at all — the bare verb reads the snapshot, finds no own
# IP, and refuses by name. The bare (meta-browse) entry is exercised too.
vgate_run 09 -- \
    --screen '$RUN_DIR/screen-09' \
    --script '$RUN_DIR/sh.txt' \
    --script3 '$RUN_DIR/typed-discover-bare.bin' --script3-after 'gosh: attached' \
    --script-expect 'rc=1' --timeout 120

vgate_assert 09 serial-contains 'gosh: attached'
vgate_assert 09 serial-absent 'exec: loaded GONETSTAT.ELF'
vgate_assert 09 serial-contains 'netstat: discover offline'
vgate_assert 09 serial-absent 'netstat: discover query'
vgate_assert 09 serial-contains 'rc=1'
vgate_assert 09 serial-absent '[EXC] parking:'
vgate_assert 09 serial-absent 'fatal error: runtime:'
vgate_assert 09 python-archive tools/gate/spec-support/go-net-clis.pyar assert-09-python-01
