# live-long-lived.spec -- a never-exiting COUNTER.BIN among live
# peers: its markers span the whole log (first before the first USER
# exit, last after the last), three USER.BINs load/exit/reap exactly
# three times each, and the pages delta is exactly one live USER.BIN
# (97 = 1 text + 48 user-stack + 48 kernel-stack pages at the 192 KiB
# task_stack_size from #1336). No --script-expect (the full window must elapse).
# Mirrors tools/verify-live-long-lived.sh (claim 4613). The stale
# "exactly TWO loads" comment is ignored -- the code requires 3.

vgate_name live-long-lived "permanent occupant among exiting peers on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script1.txt <<'EOF'
ls
exec COUNTER.BIN
exec USER.BIN
procs
pages
echo rx-long-lived-phase1
EOF

vgate_file script2.txt <<'EOF'
exec USER.BIN
procs
exec USER.BIN
pages
echo rx-long-lived-ok
EOF

vgate_run 01 -- --script '$RUN_DIR/script1.txt' --script-after 'tasks user-el0 exited status=7' --script2 '$RUN_DIR/script2.txt' --script2-after 'tasks user-exec reaped' --timeout 75

vgate_assert 01 serial-exact 'VirelaiOS kernel has seized control.' 1
vgate_assert 01 serial-exact 'rx-long-lived-phase1' 1
vgate_assert 01 serial-exact 'rx-long-lived-ok' 1
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/live-long-lived.pyar assert-01-python-01
