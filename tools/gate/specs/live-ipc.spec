# live-ipc.spec -- the 8-slot kernel mailbox: PEER.BIN echoes
# COUNTER.BIN's bursty sends byte-exact (echoes track sends, all but
# the last in-flight burst echoed, ring peak 5..8, zero ENOSPC, send
# before echo); the mbox invariant holds; both stay running, never
# exit. The pool-full ninth-exec refusal is DIAGNOSTIC in legacy
# (scheduler race) -- recorded nowhere, not asserted here either.
# Mirrors tools/verify-live-ipc.sh (claims 5965/3179). M64a (#1438):
# --script-after forwards script 1 once the boot payload has exited
# (start-forward, not the 60s end wait). --script2-after still waits
# on the first peer echo. --script-expect ends on script 2's own last
# line so the run does not sit on --timeout 60 waiting for transcript
# '<none>'. The tail is the IPC burst window (peak 5..8) after the echo.

vgate_name live-ipc "mailbox ping/echo flow between live processes on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script1.txt <<'EOF'
ls
exec PEER.BIN
exec COUNTER.BIN 1
procs
echo rx-ipc-phase1
EOF

vgate_file script2.txt <<'EOF'
mbox
procs
exec USER.BIN
exec USER.BIN
exec USER.BIN
exec USER.BIN
exec USER.BIN
exec USER.BIN
exec USER.BIN
echo rx-ipc-ok
EOF

vgate_run 01 -- --cpus 1 --script '$RUN_DIR/script1.txt' --script-after 'tasks user-el0 exited status=7' --script2 '$RUN_DIR/script2.txt' --script2-after 'peer: got ping 1' --script-expect 'rx-ipc-ok' --script-expect-tail 25 --timeout 60

vgate_assert 01 serial-exact 'VirelaiOS kernel has seized control.' 1
vgate_assert 01 serial-count 'PEER.BIN' 2
vgate_assert 01 serial-count 'exec: loaded PEER.BIN size=' 1
vgate_assert 01 serial-count 'exec: loaded COUNTER.BIN size=' 1
vgate_assert 01 serial-exact 'rx-ipc-phase1' 1
vgate_assert 01 serial-exact 'rx-ipc-ok' 1
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/live-ipc.pyar assert-01-python-01
