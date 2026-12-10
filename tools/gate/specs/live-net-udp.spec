# live-net-udp.spec -- UDP live on VZ. Mirrors
# tools/verify-live-net-udp.sh (milestone five, card N5): loopback (p1),
# host->guest delivery (p2), guest->host round trip (p3), closed-port
# drop (p4). Same arp-family shape: two-script phases, python fixtures,
# byte-exact captures.

vgate_name live-net-udp "UDP: loopback, delivery, round trip, closed-port drop"
vgate_note "p1: loopback send -> byte-exact recv, rx=1 tx=1 loop=1, capture empty"
vgate_note "p2: injected datagram -> byte-exact recv, len 58 observed"
vgate_note "p3: send to peer -> datagram byte-exact, host answer lands"
vgate_note "p4: closed port -> no delivery, drop=1, frame still observable"

vgate_file script-1.txt <<'EOF'
net ip 10.0.0.1
net udp listen 7000
echo udp-phase1-ready
EOF
vgate_file script-1b.txt <<'EOF'
net udp send 10.0.0.1 7000 4
net udp recv 7000
net udp
echo net-udp-ok
EOF
vgate_file script-2.txt <<'EOF'
net ip 10.0.0.1
net udp listen 7000
echo udp-phase1-ready
EOF
vgate_file script-2b.txt <<'EOF'
net udp recv 7000
net recv
net
echo net-udp-ok
EOF
vgate_file script-3.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
net udp listen 7000
echo udp-phase3-ready
EOF
vgate_file script-3b.txt <<'EOF'
net udp send 10.0.0.2 9999 4
net udp recv 7000
net udp recv 7000
net
echo net-udp-ok
EOF
vgate_file script-4.txt <<'EOF'
net ip 10.0.0.1
echo udp-phase1-ready
EOF
vgate_file script-4b.txt <<'EOF'
net udp recv 9998
net recv
net
echo net-udp-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/live-net-udp.pyar setup-01

vgate_run p1 -- --net '$RUN_DIR/live-net-udp-cap-1.bin' --script '$RUN_DIR/script-1.txt' --script2 '$RUN_DIR/script-1b.txt' --script2-after udp-phase1-ready --script-expect net-udp-ok --timeout 40
vgate_run p2 -- --net '$RUN_DIR/live-net-udp-cap-2.bin' --net-inject '$RUN_DIR/live-net-udp-fixture-2.bin' --net-inject-after 'net ip: ip=10.0.0.1' --script '$RUN_DIR/script-2.txt' --script2 '$RUN_DIR/script-2b.txt' --script2-after udp-phase1-ready --script-expect net-udp-ok --timeout 40
vgate_run p3 -- --net '$RUN_DIR/live-net-udp-cap-3.bin' --net-arp-respond 10.0.0.2 --net-udp-respond 10.0.0.2:9999 --script '$RUN_DIR/script-3.txt' --script2 '$RUN_DIR/script-3b.txt' --script2-after udp-phase3-ready --script-expect net-udp-ok --timeout 40
vgate_run p4 -- --net '$RUN_DIR/live-net-udp-cap-4.bin' --net-inject '$RUN_DIR/live-net-udp-fixture-4.bin' --net-inject-after 'net ip: ip=10.0.0.1' --script '$RUN_DIR/script-4.txt' --script2 '$RUN_DIR/script-4b.txt' --script2-after udp-phase1-ready --script-expect net-udp-ok --timeout 40

vgate_assert p1 serial-contains 'net ip: ip=10.0.0.1'
vgate_assert p1 serial-contains 'net udp recv: port=7000'
vgate_assert p1 serial-contains 'net udp recv: [0] len=12'
vgate_assert p1 serial-contains-file live-net-udp-recv-1.txt
vgate_assert p1 serial-contains 'net udp: rx=1,tx=1,loop=1,drop=0'
vgate_assert p1 serial-contains 'net-udp-ok'
vgate_assert p1 python-archive tools/gate/spec-support/live-net-udp.pyar assert-p1-python-01

vgate_assert p2 serial-contains 'net ip: ip=10.0.0.1'
vgate_assert p2 serial-contains 'net udp recv: port=7000'
vgate_assert p2 serial-contains 'net udp recv: [0] len=12'
vgate_assert p2 serial-contains-file live-net-udp-recv-2.txt
vgate_assert p2 serial-contains 'net recv: [0] len=58'
vgate_assert p2 serial-contains ' udp=rx=1,tx=0,loop=0,drop=0'
vgate_assert p2 serial-contains 'net-udp-ok'

vgate_assert p3 serial-contains 'net ip: ip=10.0.0.1'
vgate_assert p3 serial-contains 'net udp: sent 4 bytes to 10.0.0.2:9999 (46 bytes)'
vgate_assert p3 serial-contains 'net udp recv: port=7000'
vgate_assert p3 serial-contains 'net udp recv: [0] len=12'
vgate_assert p3 serial-contains-file live-net-udp-recv-2.txt
vgate_assert p3 serial-contains ' udp=rx=1,tx=1,loop=0,drop=0'
vgate_assert p3 serial-contains 'net-udp-ok'
vgate_assert p3 python-archive tools/gate/spec-support/live-net-udp.pyar assert-p3-python-01

vgate_assert p4 serial-contains 'net ip: ip=10.0.0.1'
vgate_assert p4 serial-contains 'net udp recv: no datagrams for port 9998'
vgate_assert p4 serial-contains 'net recv: [0] len=58'
vgate_assert p4 serial-contains ' udp=rx=0,tx=0,loop=0,drop=1'
vgate_assert p4 serial-contains 'net-udp-ok'
vgate_assert p4 python-archive tools/gate/spec-support/live-net-udp.pyar assert-p4-python-01
