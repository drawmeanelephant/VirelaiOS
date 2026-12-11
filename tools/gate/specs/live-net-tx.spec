# live-net-tx.spec -- virtio-net transport + TX byte-exact on the host.
# Mirrors tools/verify-live-net-tx.sh (milestone five, card N1): DID +
# feature negotiation + queues + re-arm on the serial side; the host
# capture holds the exact frames (p1: single 46B frame; p2: 46+46+1514
# ring reuse + truncation, checked by a python layout walk like the
# original). The legacy script copies captures to artifacts as
# convenience; the verdicts (serial lines + comparisons) are all here.

vgate_name live-net-tx "virtio-net TX: transport + byte-exact host capture"
vgate_repeat 3 BOOTS
vgate_note "p1: netsend 32 -> capture == 46-byte known frame"
vgate_note "p2: netsend 32/32/3000 -> 46+46+1514 layout, frames=3"
vgate_note "h1 (M206a #3813): --mac 02:00:00:00:00:0a + --net-hub owner, no peer -> capture carries the overridden src MAC; K=3 via vgate_repeat"
vgate_note "r1 (M206a): --net-hub + --net-vmnet refuses by name; r2: --mac multicast refuses by name"

vgate_file script-1.txt <<'EOF'
net
netsend 32
echo net-tx-ok
EOF
vgate_file script-2.txt <<'EOF'
net
netsend 32
netsend 32
netsend 3000
echo net-tx-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/live-net-tx.pyar setup-01

vgate_run p1 -- --net '$RUN_DIR/cap-1.bin' --script '$RUN_DIR/script-1.txt' --script-expect net-tx-ok --timeout 40
vgate_run p2 -- --net '$RUN_DIR/cap-2.bin' --script '$RUN_DIR/script-2.txt' --script-expect net-tx-ok --timeout 40
# M206a (#3813): one-VM hub leg — this runner binds the hub path (first
# runner owns the segment switch), no peer attaches, the overridden MAC
# must land on the wire byte-exact.
vgate_run h1 -- --net '$RUN_DIR/cap-hub.bin' --mac 02:00:00:00:00:0a --net-hub '$RUN_DIR/nethub.sock' --script '$RUN_DIR/script-1.txt' --script-expect net-tx-ok --timeout 40
# The named refusals: --net-hub alongside --net-vmnet (one network
# device), and --mac with a group address — both fail before any boot.
vgate_run r1 -- --net '$RUN_DIR/cap-r1.bin' --net-hub '$RUN_DIR/nethub-r1.sock' --net-vmnet --timeout 20
vgate_allow_rc r1 1
vgate_run r2 -- --net '$RUN_DIR/cap-r2.bin' --mac 01:00:5e:00:00:fb --timeout 20
vgate_allow_rc r2 1

vgate_assert p1 serial-contains 'net: did=0x0000000000001041 class=0x0000000000020000 dev=1'
vgate_assert p1 serial-contains 'net: mac=02:00:00:00:00:01 source=feature'
vgate_assert p1 serial-contains 'net: feat=0x0000000000000028/0x0000000000000001'
vgate_assert p1 serial-contains 'q0=rx:size=16 q1=tx:size=16'
vgate_assert p1 serial-contains 'net: status=0x000000000000000f rearm=1'
vgate_assert p1 serial-contains 'netsend: tx ok'
vgate_assert p1 serial-contains 'net-tx-ok'
vgate_assert p1 python-archive tools/gate/spec-support/live-net-tx.pyar assert-p1-python-01

vgate_assert p2 serial-contains 'net: did=0x0000000000001041 class=0x0000000000020000 dev=1'
vgate_assert p2 serial-contains 'net: mac=02:00:00:00:00:01 source=feature'
vgate_assert p2 serial-contains 'net: feat=0x0000000000000028/0x0000000000000001'
vgate_assert p2 serial-contains 'q0=rx:size=16 q1=tx:size=16'
vgate_assert p2 serial-contains 'net: status=0x000000000000000f rearm=1'
vgate_assert p2 serial-contains 'netsend: tx ok'
vgate_assert p2 serial-contains 'net-tx-ok'
vgate_assert p2 serial-contains 'netsend: tx ok frames=3'
vgate_assert p2 python-archive tools/gate/spec-support/live-net-tx.pyar assert-p2-python-01

# M206a (#3813): h1 — the overridden MAC on the wire, the hub owned,
# the capture byte-exact under --net-hub.
vgate_assert h1 serial-contains 'net: mac=02:00:00:00:00:0a source=feature'
vgate_assert h1 serial-contains 'netsend: tx ok'
vgate_assert h1 serial-contains 'net-tx-ok'
vgate_assert h1 output-contains 'NET-HUB: bound hub socket'
vgate_assert h1 python-archive tools/gate/spec-support/live-net-tx.pyar assert-h1-python-01

vgate_assert r1 output-contains "--net-hub is mutually exclusive with --net-vmnet"
vgate_assert r2 output-contains "--mac requires a unicast address"
