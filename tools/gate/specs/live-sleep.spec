# live-sleep.spec -- blocking syscalls: USER.BIN yields, sleeps 2
# ticks (woken by the timer, worker advances mid-sleep), wakes, and
# exits; the sys_sleep slot row is frozen in the dispatch table.
# Mirrors tools/verify-live-sleep.sh (claim 0635).

vgate_name live-sleep "yield/sleep/wakeup blocking syscalls on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script.txt <<'EOF'
ls
exec USER.BIN
syscalls
echo rx-sleep-ok
EOF

vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-after 'tasks user-el0 exited status=7' --script-expect 'tasks user-exec reaped' --timeout 60

vgate_assert 01 serial-exact 'VirelaiOS kernel has seized control.' 1
vgate_assert 01 serial-count 'USER.BIN' 2
vgate_assert 01 serial-exact 'tasks user-exec reaped' 1
vgate_assert 01 serial-exact 'rx-sleep-ok' 1
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/live-sleep.pyar assert-01-python-01
