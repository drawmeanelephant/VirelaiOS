# live-concurrent.spec -- two USER.BIN programs live at once: both
# load, both show running with distinct tasks/stacks, the boot
# payload stays exited, both run the EL0 flow twice each with a
# worker advance mid-flight, both exit/reap exactly twice.
# Mirrors tools/verify-live-concurrent.sh (claim 0826). M64a (#1438):
# --script-after forwards the script once the boot payload has exited
# (procs must see it gone); --script-expect ends on the script's own
# last line. The claim-4912 tail covers both USER.BIN lifetimes so the
# run no longer sits on --timeout 60 waiting for transcript '<none>'.

vgate_name live-concurrent "two concurrent user address spaces on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script.txt <<'EOF'
ls
exec USER.BIN
exec USER.BIN
procs
echo rx-concurrent-ok
EOF

vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-after 'tasks user-el0 exited status=7' --script-expect 'rx-concurrent-ok' --script-expect-tail 20 --timeout 60

vgate_assert 01 serial-exact 'VirelaiOS kernel has seized control.' 1
vgate_assert 01 serial-count 'USER.BIN' 2
vgate_assert 01 serial-exact 'rx-concurrent-ok' 1
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/live-concurrent.pyar assert-01-python-01
