# live-net-rx.spec -- virtio-net RX: armed queue, injection, drain,
# MAC filter, round trip. Mirrors tools/verify-live-net-rx.sh (milestone
# five, card N2). The recv-exact disjunctions (full line OR len OR
# rx-obs) are verbatim ORs in the original, so they ride the python
# escape hatch (see SPEC.md).

vgate_name live-net-rx "virtio-net RX: inject, drain, filter, round trip"
vgate_note "p1: 60B broadcast -> byte-exact recv + re-send (capture == fixture)"
vgate_note "p2: own-MAC 46B -> received byte-exact"
vgate_note "p3: foreign-MAC 46B -> dropped, rx-obs still records delivery"

vgate_file script-1.txt <<'EOF'
net recv
net
netsend 46
echo net-rx-ok
EOF
vgate_file script-2.txt <<'EOF'
net recv
net
echo net-rx-ok
EOF
vgate_file script-3.txt <<'EOF'
net recv
net
echo net-rx-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/live-net-rx.pyar setup-01

vgate_run p1 -- --net '$RUN_DIR/live-net-rx-cap-1.bin' --net-inject '$RUN_DIR/live-net-rx-fixture-1.bin' --script '$RUN_DIR/script-1.txt' --script-expect net-rx-ok --timeout 40
vgate_run p2 -- --net '$RUN_DIR/live-net-rx-cap-2.bin' --net-inject '$RUN_DIR/live-net-rx-fixture-2.bin' --script '$RUN_DIR/script-2.txt' --script-expect net-rx-ok --timeout 40
vgate_run p3 -- --net '$RUN_DIR/live-net-rx-cap-3.bin' --net-inject '$RUN_DIR/live-net-rx-fixture-3.bin' --script '$RUN_DIR/script-3.txt' --script-expect net-rx-ok --timeout 40

vgate_assert p1 serial-contains 'net: rx-armed'
vgate_assert p1 serial-contains 'net: rx-obs len='
vgate_assert p1 serial-contains 'net recv: frames=1'
vgate_assert p1 python-archive tools/gate/spec-support/live-net-rx.pyar assert-p1-python-01
vgate_assert p1 serial-contains 'net: rx=frames=1,bytes=72,filtered=0,overflow=0,fifo=0'
vgate_assert p1 serial-contains 'netsend: tx ok'
vgate_assert p1 python-archive tools/gate/spec-support/live-net-rx.pyar assert-p1-python-02

vgate_assert p2 serial-contains 'net: rx-armed'
vgate_assert p2 serial-contains 'net: rx-obs len='
vgate_assert p2 serial-contains 'net recv: frames=1'
vgate_assert p2 python-archive tools/gate/spec-support/live-net-rx.pyar assert-p2-python-01
vgate_assert p2 serial-contains 'net: rx=frames=1,bytes=58,filtered=0,overflow=0,fifo=0'
vgate_assert p2 serial-contains 'net-rx-ok'

vgate_assert p3 serial-contains 'net: rx-armed'
vgate_assert p3 serial-contains 'net: rx-obs len='
vgate_assert p3 serial-contains 'net recv: no frames'
vgate_assert p3 serial-contains 'net: rx-obs len=58'
vgate_assert p3 serial-contains 'net: rx=frames=0,bytes=0,filtered=1,overflow=0,fifo=0'
