# live-lifecycle.spec -- user task lifecycle on VZ hardware: EL0 exit to
# zombie, idle-task reap, runtime spawn-demo scheduling, explicit task
# states + pool/zombie counts, shell surviving every switch.
# Mirrors tools/verify-live-lifecycle.sh (claim 6729).

vgate_name live-lifecycle "user task spawn/exit/reap lifecycle with idle task on VZ"
vgate_repeat 1 BOOTS
vgate_fmt boot/src/*.zig kernel/src/*.zig build.zig

vgate_file script.txt <<'EOF'
spawn
tasks
echo rx-lifecycle-ok
EOF

vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-expect 'tasks user-el0 reaped' --timeout 60

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'tasks user-el0 exited status=7'
vgate_assert 01 serial-contains 'tasks user-el0 reaped'
vgate_assert 01 serial-contains 'rx-lifecycle-ok'
vgate_assert 01 python-archive tools/gate/spec-support/live-lifecycle.pyar assert-01-python-01
