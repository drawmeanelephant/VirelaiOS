# live-m16-composition.spec -- milestone-sixteen composition class-B gate
# (claim 7289): M16 cards C1 (globals), C2 (fault reap), C3 (pool scale)
# together on real VZ.

vgate_name live-m16-composition "M16 composition -- globals + fault reap + pool scale"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script1.txt <<'EOF'
exec GLOBALS.BIN
EOF

vgate_file script2.txt <<'EOF'
exec COUNTER.BIN
exec GUARD.BIN
EOF

vgate_file script3.txt <<'EOF'
exec USER.BIN
exec USER.BIN
exec USER.BIN
exec USER.BIN
exec USER.BIN
exec USER.BIN
exec USER.BIN
resources
procs
echo m16-composition-live-ok
EOF

vgate_run 01 --no-default-asserts -- --script '$RUN_DIR/script1.txt' --script-after "tasks user-el0 exited status=7" --script2 '$RUN_DIR/script2.txt' --script2-after "tasks user-exec reaped" --script3 '$RUN_DIR/script3.txt' --script3-after "procs GUARD.BIN exited status=139" --script3-delay 2 --script-expect "m16-composition-live-ok" --timeout 120

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'exec: loaded GLOBALS.BIN size=0x0000000000007000'
vgate_assert 01 serial-contains 'data=0x0000000000001010 datapages=2'
vgate_assert 01 serial-contains 'globals: data bss ok'
vgate_assert 01 serial-contains 'guard: stepping off'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-contains 'counter: alive'
vgate_assert 01 serial-contains 'exec: loaded COUNTER.BIN size='
vgate_assert 01 serial-count 'exec: loaded USER.BIN size=' 7
vgate_assert 01 serial-contains 'resources: tasks=11/64'
vgate_assert 01 serial-contains 'resources: procs=11/64'
vgate_assert 01 serial-contains 'resources: tables='
vgate_assert 01 serial-contains 'procs: id='
vgate_assert 01 serial-contains 'm16-composition-live-ok'
vgate_assert 01 python-archive tools/gate/spec-support/live-m16-composition.pyar assert-01-python-01
