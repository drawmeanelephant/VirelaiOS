# live-net-arp.spec -- vgate pilot (multi-phase net + generated fixtures):
# ARP observed end to end, byte-exact on the host. Mirrors
# tools/verify-live-net-arp.sh (milestone five, card N3): answer a request
# for our address (p1), resolve a peer (p2), drop a foreign request (p3).
# Proves setup-python fixtures, per-phase runs, capture-equals/empty, and
# serial-contains-file asserts.

vgate_name live-net-arp "ARP live on VZ: answer, resolve, scope check"
vgate_note "p1: inject who-has-10.0.0.1 -> reply byte-exact in capture, repl=1"
vgate_note "p2: guest resolves 10.0.0.2 -> request byte-exact, host answer learned"
vgate_note "p3: request for 10.0.0.99 -> no reply (capture empty), drop=1"

vgate_file script-1.txt <<'EOF'
net ip 10.0.0.1
echo arp-phase1-ready
EOF
vgate_file script-1b.txt <<'EOF'
net recv
net arp
echo net-arp-ok
EOF
vgate_file script-2.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
echo arp-phase2-ready
EOF
vgate_file script-2b.txt <<'EOF'
net arp
net arp
echo net-arp-ok
EOF
vgate_file script-3.txt <<'EOF'
net ip 10.0.0.1
echo arp-phase1-ready
EOF
vgate_file script-3b.txt <<'EOF'
net recv
net arp
echo net-arp-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/live-net-arp.pyar setup-01

vgate_run p1 -- --net '$RUN_DIR/live-net-arp-cap-1.bin' --net-inject '$RUN_DIR/live-net-arp-fixture-1.bin' --net-inject-after 'net ip: ip=10.0.0.1' --script '$RUN_DIR/script-1.txt' --script2 '$RUN_DIR/script-1b.txt' --script2-after arp-phase1-ready --script-expect net-arp-ok --timeout 40
vgate_run p2 -- --net '$RUN_DIR/live-net-arp-cap-2.bin' --net-arp-respond 10.0.0.2 --script '$RUN_DIR/script-2.txt' --script2 '$RUN_DIR/script-2b.txt' --script2-after arp-phase2-ready --script-expect net-arp-ok --timeout 40
vgate_run p3 -- --net '$RUN_DIR/live-net-arp-cap-3.bin' --net-inject '$RUN_DIR/live-net-arp-fixture-3.bin' --net-inject-after 'net ip: ip=10.0.0.1' --script '$RUN_DIR/script-3.txt' --script2 '$RUN_DIR/script-3b.txt' --script2-after arp-phase1-ready --script-expect net-arp-ok --timeout 40

vgate_assert p1 serial-contains 'net ip: ip=10.0.0.1'
vgate_assert p1 serial-contains 'net recv: frames=1'
vgate_assert p1 serial-contains 'net recv: [0] len=54'
vgate_assert p1 serial-contains-file live-net-arp-recv-1.txt
vgate_assert p1 serial-contains 'net arp: req=0,repl=1,learn=0,drop=0,fail=0'
vgate_assert p1 serial-contains 'net-arp-ok'
vgate_assert p1 python-archive tools/gate/spec-support/live-net-arp.pyar assert-p1-python-01

vgate_assert p2 serial-contains 'net ip: ip=10.0.0.1'
vgate_assert p2 serial-contains 'net arp: request for 10.0.0.2 sent (42 bytes)'
vgate_assert p2 serial-contains 'net arp: 10.0.0.2 -> 02:00:00:00:00:02'
vgate_assert p2 serial-contains 'net arp: req=1,repl=0,learn=1,drop=0,fail=0'
vgate_assert p2 serial-contains 'net-arp-ok'
vgate_assert p2 python-archive tools/gate/spec-support/live-net-arp.pyar assert-p2-python-01

vgate_assert p3 serial-contains 'net ip: ip=10.0.0.1'
vgate_assert p3 serial-contains 'net recv: frames=1'
vgate_assert p3 serial-contains 'net recv: [0] len=54'
vgate_assert p3 serial-contains-file live-net-arp-recv-3.txt
vgate_assert p3 serial-contains 'net arp: req=0,repl=0,learn=0,drop=1,fail=0'
vgate_assert p3 serial-contains 'net-arp-ok'
vgate_assert p3 python-archive tools/gate/spec-support/live-net-arp.pyar assert-p3-python-01
