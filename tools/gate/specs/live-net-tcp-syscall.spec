# live-net-tcp-syscall.spec -- TCP.BIN (exec'd) drives the TCP
# syscall seam from EL0: connect, echo round trip, exit 18; the
# observation phase re-reads slots 30-33 with real call counts.
# The separate B6 fixture replays injected frames/time at EL0, not live
# socket routing. It uses only existing file/console/exit calls.
# exec-order: assert-proven -- the core observation script waits for reap;
# byte assertions require the fixture's own intake and computed packets.

vgate_name live-net-tcp-syscall "TCP.BIN drives slots 30-33 from EL0 on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_note "B6 injected-core execution is not native socket integration or Boris preview"
vgate_note "B6 native boots separately exercise slot 80, std.Io preview clients, and owned DNS"

vgate_setup_python_archive tools/gate/spec-support/live-net-tcp-syscall.pyar setup-01

vgate_file script-1.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec TCP.BIN
echo tcp-syscall-ready
EOF

vgate_file script-2.txt <<'EOF'
syscalls
tasks
net
echo net-tcp-ok
EOF

vgate_run 01 -- --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 --net-tcp-respond 10.0.0.2:9999 --script '$RUN_DIR/script-1.txt' --script2 '$RUN_DIR/script-2.txt' --script2-after 'tcp: got echo hello' --script-expect 'tasks user-exec reaped' --timeout 90

vgate_assert 01 serial-contains 'net ip: ip=10.0.0.1'
vgate_assert 01 serial-contains 'tcp: connected'
vgate_assert 01 serial-contains 'tcp: got echo hello'
vgate_assert 01 serial-contains 'procs TCP.BIN exited status=18'
vgate_assert 01 serial-contains 'tasks user-exec exited status=18'
vgate_assert 01 serial-contains 'tasks user-exec reaped'
vgate_assert 01 serial-contains 'echo net-tcp-ok'
vgate_assert 01 output-contains "NET-TCP: answered the guest's SYN"
vgate_assert 01 output-contains "NET-TCP: echoed the guest's 5-byte data"
vgate_assert 01 output-contains "NET-TCP: answered the guest's FIN"
vgate_assert 01 output-contains 'net-tcp-respond: ENABLED'
vgate_assert 01 python-archive tools/gate/spec-support/live-net-tcp-syscall.pyar assert-01-python-01

vgate_file core.txt <<'EOF'
exec SOCKCORE.BIN
EOF

vgate_file core-after.txt <<'EOF'
syscalls
procs
echo socket-core-observed
EOF

# No --net on this boot: injected frames must not be confused with live wire I/O.
vgate_run core -- --script '$RUN_DIR/core.txt' --script2 '$RUN_DIR/core-after.txt' \
    --script2-after 'tasks user-exec reaped' --script-expect 'socket-core-observed' --timeout 90

vgate_assert core serial-exact 'socket-core: injected-only done' 1
vgate_assert core serial-contains 'procs SOCKCORE.BIN exited status=0'
vgate_assert core serial-contains 'socket-core: ownership capacity refusal cleanup ok'
vgate_assert core serial-contains 'socket-core: owner bound refusal ok'
vgate_assert core serial-contains 'socket-core: partial reads FIN reset terminal charging ok'
vgate_assert core serial-contains 'socket-core: retry ceiling unexpected SYN-ACK guards ok'
vgate_assert core serial-contains 'socket-core: four deadline boundaries ok'
vgate_assert core serial-contains 'socket-core: five death states unsupported DNS connect ok'
vgate_assert core serial-absent 'socket-core: FAIL'
vgate_assert core serial-absent '[EXC] parking:'
vgate_assert core python-archive tools/gate/spec-support/live-net-tcp-syscall.pyar assert-core-python-01

vgate_file native-reset.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec ZNET.BIN preview
EOF

vgate_file native-timeout.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec ZNET.BIN timeout
EOF

vgate_file native-dns.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec ZNET.BIN dns
EOF

vgate_file native-dns-timeout.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec ZNET.BIN dns-timeout
EOF

vgate_file native-death.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec ZNET.BIN death
EOF

vgate_file native-death-after.txt <<'EOF'
exec ZNET.BIN preview
EOF

vgate_run native-reset -- --net '$RUN_DIR/native-reset.bin' --net-arp-respond 10.0.0.2 \
    --net-native-preview reset --script '$RUN_DIR/native-reset.txt' \
    --script-expect 'tasks user-exec reaped' --timeout 90
vgate_run native-timeout -- --net '$RUN_DIR/native-timeout.bin' --net-arp-respond 10.0.0.2 \
    --net-native-preview timeout --script '$RUN_DIR/native-timeout.txt' \
    --script-expect 'tasks user-exec reaped' --timeout 120
vgate_run native-dns -- --net '$RUN_DIR/native-dns.bin' --net-arp-respond 10.0.0.2 \
    --net-dns-respond 10.0.0.2:53 --script '$RUN_DIR/native-dns.txt' \
    --script-expect 'tasks user-exec reaped' --timeout 90
vgate_run native-dns-timeout -- --net '$RUN_DIR/native-dns-timeout.bin' --net-arp-respond 10.0.0.2 \
    --script '$RUN_DIR/native-dns-timeout.txt' --script-expect 'tasks user-exec reaped' --timeout 120
vgate_run native-death -- --net '$RUN_DIR/native-death.bin' --net-arp-respond 10.0.0.2 \
    --net-native-preview reset --script '$RUN_DIR/native-death.txt' \
    --script2 '$RUN_DIR/native-death-after.txt' --script2-after 'tasks user-exec reaped' \
    --script-expect 'native-socket: disconnect capacity cleanup ok' --timeout 120

vgate_assert native-reset serial-contains 'native-socket: two clients accepted'
vgate_assert native-reset serial-contains 'native-socket: peer reset reported'
vgate_assert native-reset serial-contains 'native-socket: disconnect capacity cleanup ok'
vgate_assert native-reset serial-contains 'procs ZNET.BIN exited status=0'
vgate_assert native-reset output-contains 'NATIVE-PROBE: third client refused at its own IP'
vgate_assert native-reset output-contains 'NATIVE-PROBE: exact preview response port=5001'
vgate_assert native-reset output-contains 'NATIVE-PROBE: exact preview response port=5002'
vgate_assert native-reset python-archive tools/gate/spec-support/live-net-tcp-syscall.pyar assert-native-reset-python-01
vgate_assert native-reset serial-absent '[EXC] parking:'
vgate_assert native-timeout serial-contains 'native-socket: two clients accepted'
vgate_assert native-timeout serial-contains 'native-socket: peer timeout reported'
vgate_assert native-timeout serial-contains 'native-socket: disconnect capacity cleanup ok'
vgate_assert native-timeout serial-contains 'procs ZNET.BIN exited status=0'
vgate_assert native-timeout output-contains 'NATIVE-PROBE: third client refused at its own IP'
vgate_assert native-timeout output-contains 'NATIVE-PROBE: second peer silent after ACK'
vgate_assert native-timeout serial-absent '[EXC] parking:'
vgate_assert native-timeout python-archive tools/gate/spec-support/live-net-tcp-syscall.pyar assert-native-timeout-python-01
vgate_assert native-dns serial-contains 'native-socket: DNS std.Io lookup cleanup ok'
vgate_assert native-dns serial-contains 'procs ZNET.BIN exited status=0'
vgate_assert native-dns output-contains "NET-DNS: answered the guest's DNS query for 'myhost.local'"
# M97e-F5 (#2104): the client port is a fresh ephemeral draw per query —
# assert the RANGE, not the retired fixed 7001.
vgate_assert native-dns python-archive tools/gate/spec-support/live-net-tcp-syscall.pyar assert-native-dns-python-01
vgate_assert native-dns-timeout serial-contains 'native-socket: DNS timeout cleanup ok'
vgate_assert native-dns-timeout serial-contains 'procs ZNET.BIN exited status=0'
vgate_assert native-death serial-contains 'native-socket: death listener owned'
vgate_assert native-death serial-contains 'native-socket: disconnect capacity cleanup ok'
vgate_assert native-death serial-absent 'NativeSocketAcceptance'
