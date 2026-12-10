# live-ssh-endpoint.spec -- M51 SSH5 (#1172, ADR 0025 D8) class-B positive,
# retargeted onto GOSSH.ELF by M71j (#1569).
#
# The guest client GOSSH.ELF dials the runner-hosted minimal SSH-2 responder
# (`--net-tcp-respond 10.0.0.2:2222:ssh`): curve25519-sha256 KEX against a
# pinned ssh-ed25519 host key (RFC 8032 TEST 1), publickey auth with the
# TS5 `ssh-user-ed25519` seed (RFC 8032 TEST 2), one session channel, one
# fixed exec. Asserts the guest serial markers AND the responder's own
# KEX/auth/exec log. TX is paced one encrypted <=192-byte segment per guest
# ACK (the guest kernel RX is a single 192-byte slot). Hermetic via --net.
# Class B (Apple silicon VZ).
#
# HOST PREREQ:
#   bash tools/go/build-ssh.sh -> .build/go/GOSSH.ELF

vgate_name live-ssh-endpoint "M71j: GOSSH.ELF KEX+publickey+exec against the runner's pinned SSH-2 responder"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script-1.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOSSH.ELF alice@10.0.0.2:2222 VIRELAI-GATE-EXEC
echo ssh-launched
EOF

vgate_file script-2.txt <<'EOF'
procs
echo ssh-endpoint-done
EOF

vgate_setup_python_archive tools/gate/spec-support/live-ssh-endpoint.pyar setup-01

vgate_run 01 -- --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:2222:ssh \
    --script '$RUN_DIR/script-1.txt' \
    --script2 '$RUN_DIR/script-2.txt' \
    --script2-after 'ssh: bye rc=0' \
    --script-expect 'tasks user-exec reaped' \
    --timeout 120

vgate_assert 01 output-contains 'NET-TCP-SSH: cipher self-check ok'
vgate_assert 01 output-contains 'NET-TCP-SSH: ENABLED'
vgate_assert 01 output-contains 'SSH-SRV: version received: SSH-2.0-VirelaiOS_1.0'
vgate_assert 01 output-contains 'SSH-SRV: kexinit received (suite negotiated)'
vgate_assert 01 output-contains 'SSH-SRV: newkeys received; cipher installed'
vgate_assert 01 output-contains 'SSH-SRV: publickey accepted user=alice key=ssh-ed25519'
vgate_assert 01 output-contains 'SSH-SRV: exec command=VIRELAI-GATE-EXEC'
vgate_assert 01 output-contains 'NET-TCP-SSH: sent'
vgate_assert 01 serial-contains 'ssh: target user=alice host=10.0.0.2 port=2222 mode=exec'
vgate_assert 01 serial-contains 'ssh: connected'
vgate_assert 01 serial-contains 'ssh: kex-ok'
vgate_assert 01 serial-contains 'ssh: pin-ok'
vgate_assert 01 serial-contains 'ssh: auth-ok method=publickey'
vgate_assert 01 serial-contains 'ssh: channel-open remote=42'
vgate_assert 01 serial-contains 'VIRELAI-SSH5-OK'
vgate_assert 01 serial-contains 'ssh: exit-status=0'
vgate_assert 01 serial-contains 'ssh: eof'
vgate_assert 01 serial-contains 'ssh: bye rc=0'
vgate_assert 01 serial-contains 'ssh-endpoint-done'
vgate_assert 01 serial-absent '[EXC] parking:'
# Never-logged: the client seed is read through sys_secret_get and never
# reaches the serial transcript or the runner's stdout.
vgate_assert 01 serial-absent '4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb'
vgate_assert 01 python-archive tools/gate/spec-support/live-ssh-endpoint.pyar assert-01-python-01
