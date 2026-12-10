# live-procs-syscall.spec -- the process table read FROM EL0 via
# sys_procs (slot 7): PEER.BIN's snapshot names the counter running,
# itself running, and the exited boot payload; the monitor agrees;
# the IPC flow stays live both ways (>= 2 each, echoes >= 90% of
# sends, no echo beyond the last send); both stay running, never
# exit. No --script-expect (the full window must elapse).
# Mirrors tools/verify-live-procs-syscall.sh (claim 5799).

vgate_name live-procs-syscall "EL0 process-table snapshot via sys_procs on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script.txt <<'EOF'
ls
exec PEER.BIN
exec COUNTER.BIN 1
procs
echo rx-procs-syscall-ok
EOF

vgate_file script2.txt <<'EOF'
procs
echo rx-procs-syscall-ok2
EOF

vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-after 'tasks user-el0 exited status=7' --script2 '$RUN_DIR/script2.txt' --script2-after 'peer: got ping 1' --timeout 60

vgate_assert 01 serial-exact 'VirelaiOS kernel has seized control.' 1
vgate_assert 01 serial-count 'PEER.BIN' 2
vgate_assert 01 serial-count 'exec: loaded PEER.BIN size=' 1
vgate_assert 01 serial-count 'exec: loaded COUNTER.BIN size=' 1
vgate_assert 01 serial-exact 'rx-procs-syscall-ok' 1
vgate_assert 01 serial-exact 'rx-procs-syscall-ok2' 1
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/live-procs-syscall.pyar assert-01-python-01
