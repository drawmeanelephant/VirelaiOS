# go-net-clis.spec -- Go network CLIs invoked by typing exec lines at a
# GOSH serial prompt on live network fixtures: ping, HTTPS fetch, time sync,
# DNS/netstat and their no-network/refusal paths.
# The serial shell is deliberate: a windowed shell would add a third Go
# runtime, while `GOSH.ELF serial` uses the same parser/RunExternal with only
# the monitor as parent.
# Proof that GOSH spawned each child is negative plus positive: the monitor's
# `exec: loaded <NAME>` line must be absent, GOSH's own line-submit record
# present, and the child's output ordered after it.
# exec-order: assert-proven -- scripts do not type child markers themselves;
# a boot where the CLI never ran cannot pass. Setup checks the CLI and gate
# fetch binaries, including the pinned AutoClaw root build.

vgate_name go-net-clis "issue #1573 M71n: GOSH execs GOPING.ELF (ICMP) and GOFETCH.ELF (TLS) on a live VZ net; M198c #3383: GONETSTAT.ELF discover"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

# Boot 01 phase 1 must bring the interface up before GOSH attaches; afterward the serial console
# input is shell-owned.
vgate_file net.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
EOF

vgate_file sh.txt <<'EOF'
exec GOSH.ELF serial
EOF

vgate_setup_python_archive tools/gate/spec-support/go-net-clis.pyar setup-01

vgate_setup_python_archive tools/gate/spec-support/go-net-clis.pyar setup-02

# The frame is the QU-answer shape: unicast to the guest's own IP:5353 (the only reply form this
# stack delivers to EL0 — the IPv4 dst gate drops multicast-addressed UDP), TTL 255, ports
# 5353->5353, carrying PTR -> SRV/TXT -> A for a service the LAN does not have.
vgate_setup_python_archive tools/gate/spec-support/go-net-clis.pyar setup-03

vgate_file net-nat.txt <<'EOF'
net ip 192.168.64.2
EOF

vgate_setup_python_archive tools/gate/spec-support/go-net-clis.pyar setup-04

# boot 01: GOSH execs GOPING.ELF over the ICMP responder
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
# The monitor did NOT run it (`exec: loaded` is the monitor's own line, see the header): this run
# cannot be satisfied by a monitor-script exec.
vgate_assert 01 serial-absent 'exec: loaded GOPING.ELF'

vgate_assert 01 serial-contains 'PING 10.0.0.2 (10.0.0.2): 56 data bytes'
vgate_assert 01 serial-contains '64 bytes from 10.0.0.2: icmp_seq=1'
vgate_assert 01 serial-contains '64 bytes from 10.0.0.2: icmp_seq=2'
vgate_assert 01 serial-contains '64 bytes from 10.0.0.2: icmp_seq=3'
vgate_assert 01 serial-contains '--- 10.0.0.2 ping statistics ---'
vgate_assert 01 serial-contains '3 packets transmitted, 3 packets received, 0% packet loss'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'fatal error: runtime:'

vgate_assert 01 python-archive tools/gate/spec-support/go-net-clis.pyar assert-01-python-01

# boot 02: GOSH execs GOFETCH.ELF against the TLS fixture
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

# boot 03: `time sync` steps the clock from the SNTP responder
# Three lines are typed at once: the sync, its exit status, and `date` -- the read-back through
# the ordinary slot-66 path, a different code path from the client's own after-set read.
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

# boot 04: no reply leaves the clock alone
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

# boot 05: offline says offline
# Bare `time sync` names the default server, which needs DNS -- and the client must say "offline"
# (the live-net-offline sentence) before it tries a resolver it cannot reach, not surface the
# resolver's ARP-flavoured send refusal.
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

# boot 06: GOSH execs GODNS.ELF through the DNS responder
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

# The browse must print the deduped PTR -> SRV/TXT -> A chain, and the wire must show exactly the
# bounded window's two 5353->5353 QU queries.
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

# boot 08: the NAT signature names "needs bridged"
# Same verb, own IP inside the VZ NAT subnet — the refusal must precede the bind, so the wire
# carries no mDNS at all.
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

# boot 09: no network names "offline"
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
