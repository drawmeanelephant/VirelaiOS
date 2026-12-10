# live-ssh-nocred.spec -- M51 SSH5 (#1172, ADR 0025 D8) class-B negative:
# missing credential fails closed. Retargeted onto GOSSH.ELF by M71j (#1569).
#
# The host share has a TS5 store with NO `ssh-user-ed25519` entry. The guest
# completes KEX and the host-key pin, the responder offers `publickey`, and
# the client fails closed with its distinct `MissingCredential` status and
# exit 5 — no secret to read, no session. Serial-absent '[EXC] parking:'.
#
# HOST PREREQ:
#   bash tools/go/build-ssh.sh -> .build/go/GOSSH.ELF

vgate_name live-ssh-nocred "M71j: GOSSH.ELF with no ssh-user-ed25519 credential fails closed (MissingCredential, rc=5)"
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
echo ssh-nocred-done
EOF

vgate_setup_python_archive tools/gate/spec-support/live-ssh-nocred.pyar setup-01

vgate_run 01 -- --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:2222:ssh \
    --script '$RUN_DIR/script-1.txt' \
    --script2 '$RUN_DIR/script-2.txt' \
    --script2-after 'ssh: fail stage=auth rc=5' \
    --script-expect 'tasks user-exec reaped' \
    --timeout 120

vgate_assert 01 serial-contains 'ssh: kex-ok'
vgate_assert 01 output-contains 'SSH-SRV: service-accept ssh-userauth'
vgate_assert 01 output-contains 'SSH-SRV: userauth none requested; offering publickey'
vgate_assert 01 serial-contains 'ssh: auth-error MissingCredential'
vgate_assert 01 serial-contains 'ssh: fail stage=auth rc=5'
vgate_assert 01 serial-absent 'ssh: auth-ok'
vgate_assert 01 serial-absent '[EXC] parking:'
