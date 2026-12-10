# live-ssh-packet.spec -- M51 SSH1 (#1168): the guest stream adapter
# reassembles ONE SSH binary packet that the deterministic host responder
# sends split across many ≤192-byte TCP segments, paced one segment per
# guest ACK (the kernel's RX is one bounded slot with no reassembly). The
# guest echoes a SHA-256 over the reassembled payload; the python hook
# re-parses the SAME bytes it handed the responder and checks the digest,
# so framing + reassembly are proven, not just "some bytes arrived".
# Hermetic via --net. Class B (Apple silicon VZ).

vgate_name live-ssh-packet "SSH1 stream adapter reassembles a split SSH packet on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_fmt user/src/lib/ssh/wire.zig user/src/lib/ssh/packet.zig user/src/lib/ssh/stream.zig user/src/sshpacket.zig build.zig

vgate_file script-1.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec SSHPACKET.BIN
echo sshpacket-launched
EOF

vgate_file script-2.txt <<'EOF'
procs
echo sshpacket-ok
EOF

# The known packet: a 1500-byte payload framed exactly as packet.zig expects
# (4-byte length, >=4 padding to an 8-byte block), 1512 bytes total -> 8
# paced 192-byte segments. The expected digest line is written for the
# serial-contains-file assert.
vgate_setup_python_archive tools/gate/spec-support/live-ssh-packet.pyar setup-01

vgate_run 01 -- --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 --net-tcp-respond 10.0.0.2:2222:packet --net-tcp-respond-payload '$RUN_DIR/ssh-packet.bin' --script '$RUN_DIR/script-1.txt' --script2 '$RUN_DIR/script-2.txt' --script2-after 'sshpacket: len=' --script-expect 'tasks user-exec reaped' --timeout 60

vgate_assert 01 output-contains 'net-tcp-respond: ENABLED'
vgate_assert 01 output-contains 'net-tcp-respond mode: packet'
vgate_assert 01 output-contains 'NET-TCP: packet mode sent chunk 8/8'
vgate_assert 01 serial-contains 'sshpacket: starting'
vgate_assert 01 serial-contains 'sshpacket: connected'
vgate_assert 01 serial-contains-file ssh-packet-expected.txt
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/live-ssh-packet.pyar assert-01-python-01
