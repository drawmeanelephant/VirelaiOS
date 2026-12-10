# live-args.spec -- exec arguments reach EL0: the same USER.BIN exec'd
# four times with distinct argv prints its own marker per invocation,
# all four run concurrently to completion with distinct tasks/stacks.
# Mirrors tools/verify-live-args.sh (claim 4636, card 3e).

vgate_name live-args "exec argv to EL0: same USER.BIN, distinct args, all four complete"
vgate_share seed
vgate_repeat 1 BOOTS
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
ls
exec USER.BIN alpha
exec USER.BIN beta
exec USER.BIN gamma
exec USER.BIN delta
procs
echo rx-args-ok
EOF

vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-after 'tasks user-el0 exited status=7' --timeout 60

vgate_assert 01 serial-exact 'VirelaiOS kernel has seized control.' 1
vgate_assert 01 serial-count 'USER.BIN' 3
vgate_assert 01 serial-exact 'rx-args-ok' 1
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/live-args.pyar assert-01-python-01
vgate_assert 01 python-archive tools/gate/spec-support/live-args.pyar assert-01-python-02
