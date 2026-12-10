# live-remote.spec -- a guest shell hosts the network front-end and a host-
# initiated TCP connection drives it through the kernel terminal rings.
# The guest TCP stack has no loopback and VZ NAT blocks guest-visible inbound
# initiation, so the runner's --net-tcp-connect seam is the required transport:
# SYN, handshake, payload/reply, FIN and auto-detach.
# `open` is the explicit insecure mode because this share has no credential;
# the default posture must refuse to listen.
# Boot default remains unchanged: nothing attaches until GOSH is exec'd with
# the `net` argument.

vgate_name live-remote "#1083 SH7 remote front-end: host->guest inbound TCP drives the shell (selector 3)"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
net ip 10.0.0.1
exec GOSH.ELF net 2323 open
EOF

vgate_setup_python_archive tools/gate/spec-support/common.pyar stage-gosh-elf

vgate_file payload.txt <<'EOF'
help
EOF

vgate_run 01 -- --net '$RUN_DIR/cap.bin' \
    --script '$RUN_DIR/script.txt' \
    --net-tcp-connect '10.0.0.1:2323:$RUN_DIR/payload.txt' \
    --net-tcp-connect-after 'gosh: remote' \
    --net-tcp-connect-close-after 'builtins:' \
    --script-expect 'tty net: detached' \
    --timeout 120

vgate_assert 01 serial-contains 'net ip: ip=10.0.0.1'
vgate_assert 01 serial-contains 'gosh: ready'
vgate_assert 01 serial-contains 'gosh: remote on 2323'
vgate_assert 01 serial-contains 'gosh: remote auth=open'
vgate_assert 01 serial-contains 'tty net: detached'
vgate_assert 01 output-contains 'NET-TCP-CONNECT: sent SYN'
vgate_assert 01 output-contains 'NET-TCP-CONNECT: handshake complete'
vgate_assert 01 output-contains 'builtins:'
vgate_assert 01 output-contains 'NET-TCP-CONNECT: sent FIN'
vgate_assert 01 serial-absent '\[EXC\]'
vgate_assert 01 serial-absent '[EXC] parking:'
