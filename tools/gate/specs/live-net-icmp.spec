# live-net-icmp.spec -- IPv4/ICMP live on VZ. Mirrors
# tools/verify-live-net-icmp.sh (milestone five, card N4): answer an echo
# for our address (p1), ping a peer (p2), drop a foreign echo (p3).
# Same arp-family shape: two-script phases, python fixtures, byte-exact
# captures. The recv-exact needles use the full byte-exact line (the
# strongest of the legacy OR alternatives; all hold together at HEAD).

vgate_name live-net-icmp "IPv4/ICMP: answer echo, ping peer, scope check"
vgate_note "p1: injected echo -> reply byte-exact in capture, repl=1"
vgate_note "p2: resolve + ping -> ARP + echo byte-exact, pong=1 seq=1"
vgate_note "p3: foreign echo -> no reply (capture empty), drop=1"

vgate_file script-1.txt <<'EOF'
net ip 10.0.0.1
echo icmp-phase1-ready
EOF
vgate_file script-1b.txt <<'EOF'
net recv
net
echo net-icmp-ok
EOF
vgate_file script-2.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
echo icmp-phase2-ready
EOF
vgate_file script-2b.txt <<'EOF'
net ping 10.0.0.2
net arp
net
echo net-icmp-ok
EOF
vgate_file script-3.txt <<'EOF'
net ip 10.0.0.1
echo icmp-phase1-ready
EOF
vgate_file script-3b.txt <<'EOF'
net recv
net
echo net-icmp-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/live-net-icmp.pyar setup-01

vgate_run p1 -- --net '$RUN_DIR/live-net-icmp-cap-1.bin' --net-inject '$RUN_DIR/live-net-icmp-fixture-1.bin' --net-inject-after 'net ip: ip=10.0.0.1' --script '$RUN_DIR/script-1.txt' --script2 '$RUN_DIR/script-1b.txt' --script2-after icmp-phase1-ready --script-expect net-icmp-ok --timeout 40
vgate_run p2 -- --net '$RUN_DIR/live-net-icmp-cap-2.bin' --net-arp-respond 10.0.0.2 --net-icmp-respond 10.0.0.2 --script '$RUN_DIR/script-2.txt' --script2 '$RUN_DIR/script-2b.txt' --script2-after icmp-phase2-ready --script-expect net-icmp-ok --timeout 40
vgate_run p3 -- --net '$RUN_DIR/live-net-icmp-cap-3.bin' --net-inject '$RUN_DIR/live-net-icmp-fixture-3.bin' --net-inject-after 'net ip: ip=10.0.0.1' --script '$RUN_DIR/script-3.txt' --script2 '$RUN_DIR/script-3b.txt' --script2-after icmp-phase1-ready --script-expect net-icmp-ok --timeout 40

vgate_assert p1 serial-contains 'net ip: ip=10.0.0.1'
vgate_assert p1 serial-contains 'net recv: frames=1'
vgate_assert p1 serial-contains-file live-net-icmp-recv-1.txt
vgate_assert p1 serial-contains ' icmp=req=0,repl=1,pong=0,drop=0,fail=0,seq=0'
vgate_assert p1 serial-contains 'net-icmp-ok'
vgate_assert p1 python-archive tools/gate/spec-support/live-net-icmp.pyar assert-p1-python-01

vgate_assert p2 serial-contains 'net ip: ip=10.0.0.1'
vgate_assert p2 serial-contains 'net ping: echo request to 10.0.0.2 sent (46 bytes)'
vgate_assert p2 serial-contains ' icmp=req=1,repl=0,pong=1,drop=0,fail=0,seq=1'
vgate_assert p2 serial-contains 'net arp: 10.0.0.2 -> 02:00:00:00:00:02'
vgate_assert p2 serial-contains 'net arp: req=1,repl=0,learn=1,drop=0,fail=0'
vgate_assert p2 serial-contains 'net-icmp-ok'
vgate_assert p2 python-archive tools/gate/spec-support/live-net-icmp.pyar assert-p2-python-01

vgate_assert p3 serial-contains 'net ip: ip=10.0.0.1'
vgate_assert p3 serial-contains 'net recv: frames=1'
vgate_assert p3 serial-contains-file live-net-icmp-recv-3.txt
vgate_assert p3 serial-contains ' icmp=req=0,repl=0,pong=0,drop=1,fail=0,seq=0'
vgate_assert p3 serial-contains 'net-icmp-ok'
vgate_assert p3 python-archive tools/gate/spec-support/live-net-icmp.pyar assert-p3-python-01
