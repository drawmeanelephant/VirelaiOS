# live-net-udp-syscall.spec -- the UDP syscall seam from EL0: UDP.BIN
# (exec'd) listens, loopbacks, round-trips via the host responder,
# observes EINVAL from EL0, exits 17; observation phase re-reads the
# syscall rows + counters; the capture is byte-exact behind the ARP.
# Mirrors tools/verify-live-net-udp-syscall.sh (claim 1384, card N6).
# capture-equals retries 5x0.5s (legacy 10x0.5s -- same settle idea).

vgate_name live-net-udp-syscall "UDP.BIN drives slots 9/10/11 from EL0 on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script-1.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec UDP.BIN
echo udp-syscall-ready
EOF

vgate_file script-2.txt <<'EOF'
syscalls
tasks
net udp
net
echo net-udp-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/live-net-udp-syscall.pyar setup-01

vgate_run 01 -- --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 --net-udp-respond 10.0.0.2:9999 --script '$RUN_DIR/script-1.txt' --script2 '$RUN_DIR/script-2.txt' --script2-after 'udp: send err' --script-expect 'tasks user-exec reaped' --timeout 90

vgate_assert 01 serial-contains 'net ip: ip=10.0.0.1'
vgate_assert 01 serial-contains 'udp: listen ok'
vgate_assert 01 serial-contains 'udp: loop ping'
vgate_assert 01 serial-contains 'udp: got ping'
vgate_assert 01 serial-contains 'udp: recv err -1'
vgate_assert 01 serial-contains 'udp: send err -1'
vgate_assert 01 serial-contains 'procs UDP.BIN exited status=17'
vgate_assert 01 serial-contains 'tasks user-exec exited status=17'
vgate_assert 01 serial-contains 'tasks user-exec reaped'
# Keep the live census in step with the append-only slot-80 family.
# Repinned 81 -> 84 on VZ serial after the M97b/M97c/M97d slots landed.
vgate_assert 01 serial-contains 'syscalls: slots=64 implemented=96'
vgate_assert 01 serial-contains 'net udp: rx=2,tx=2,loop=1,drop=0'
vgate_assert 01 serial-contains ' udp=rx=2,tx=2,loop=1,drop=0'
vgate_assert 01 serial-contains 'net-udp-ok'
vgate_assert 01 python-archive tools/gate/spec-support/live-net-udp-syscall.pyar assert-01-python-01
vgate_assert 01 python-archive tools/gate/spec-support/live-net-udp-syscall.pyar assert-01-python-02
