# live-scale.spec -- pool scale at the 64-slot budget (M129b / #2611;
# was 16 under M65d): counter + up
# to nine USER.BINs live at once (>= 6 running rows, all-distinct
# tasks/stacks), every load runs the EL0 flow, the worker advances
# mid-span, and EITHER a later exec is refused OR every exec fit
# (both prove the substance; both occur across runs). The tables
# carve-out is exec's first wall at 64 (live-m16-resources owns that
# refusal's exact count). No --script-expect (full window).
# Mirrors tools/verify-live-scale.sh (claim 5795 + C3 claim 0339 + #1426).
# M133c (#2757): the leg closes on `resources` so the same boot reports
# every bounded pool the capacity table audits — tasks/procs/windows/
# tables occupancy plus the per-process events/mbox/fds/timers/tcp
# bounds — and the assert pins the line the doc cites.

vgate_name live-scale "ten live programs at the pool budget on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script.txt <<'EOF'
ls
exec COUNTER.BIN
exec USER.BIN
exec USER.BIN
exec USER.BIN
exec USER.BIN
exec USER.BIN
exec USER.BIN
exec USER.BIN
exec USER.BIN
procs
addrspaces
exec USER.BIN
exec USER.BIN
resources
echo rx-scale-ok
EOF

vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-after 'tasks user-el0 exited status=7' --timeout 60

vgate_assert 01 serial-exact 'VirelaiOS kernel has seized control.' 1
vgate_assert 01 serial-exact 'rx-scale-ok' 1
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/live-scale.pyar assert-01-python-01
