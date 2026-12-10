# live-kill.spec -- the kernel owns process lifetime: the
# never-exiting COUNTER.BIN is force-terminated (status 137), its
# markers stop at the kill line, 97 pages return (1 text + 48 user-stack
# + 48 kernel-stack at the 192 KiB task_stack_size from #1336), and a
# re-exec lands in the freed slot. No --script-expect (the full window
# must elapse).
# Mirrors tools/verify-live-kill.sh (claim 7786, card 3c).

vgate_name live-kill "kill COUNTER.BIN: status 137, page recovery, slot reuse on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script1.txt <<'EOF'
ls
exec COUNTER.BIN
procs
pages
echo rx-kill-phase1
EOF

vgate_file script2.txt <<'EOF'
kill COUNTER.BIN
echo rx-kill-killed
EOF

vgate_file script3.txt <<'EOF'
procs
pages
exec USER.BIN
procs
echo rx-kill-ok
EOF

vgate_run 01 -- --script '$RUN_DIR/script1.txt' --script-after 'tasks user-el0 exited status=7' --script2 '$RUN_DIR/script2.txt' --script2-after 'counter: alive' --script3 '$RUN_DIR/script3.txt' --script3-after 'tasks user-exec reaped' --timeout 75

vgate_assert 01 serial-exact 'VirelaiOS kernel has seized control.' 1
vgate_assert 01 serial-count 'tasks user-exec exited status=137' 1
vgate_assert 01 serial-count 'procs COUNTER.BIN exited status=137' 1
vgate_assert 01 serial-count 'tasks user-exec reaped' 1
vgate_assert 01 serial-count 'exec: loaded USER.BIN size=' 1
vgate_assert 01 serial-exact 'rx-kill-phase1' 1
vgate_assert 01 serial-exact 'rx-kill-killed' 1
vgate_assert 01 serial-exact 'rx-kill-ok' 1
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/live-kill.pyar assert-01-python-01
