# live-exec.spec — EL0 exec lifecycle plus the spawn-shape matrix and named-OOM behavior.
# Runs 02-04 sweep sequential/tree/concurrent child shapes and the exact compile+link+product
# third-child case; verdict lines are evidence even when K<M or SPAWN-FAIL occurs.
# Never treat a bounded spawn verdict as silent success: the per-leg assert reads the same
# driver-emitted verdict line that gates the stage.
# Run 05 distinguishes MAP_POPULATE ENOMEM from demand-fault death (status 140), then uses
# USER.BIN completion as proof the scheduler is not wedged.
# HOST PREREQUISITES: setup checks the Go selfhost/toolchain fixtures it stages.
# exec-order: assert-proven — each boot ends on the last leg driver marker.

vgate_name live-exec "load + exec USER.BIN at EL0; M119d spawn-shape matrix (depth x breadth x seq/par)"
vgate_share seed
vgate_repeat 1 BOOTS
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
ls
exec USER.BIN
echo rx-exec-ok
EOF

# matrix legs

vgate_file m02a.txt <<'EOF'
exec GOSELFHOST.ELF --spawn STATUS43.BIN 5 43
EOF

vgate_file m02b.txt <<'EOF'
exec GOSELFHOST.ELF --spawn GOHELLO.ELF 5 0
EOF

vgate_file m02c.txt <<'EOF'
exec GOSELFHOST.ELF --spawn GOSELFHOST.ELF 1 -- --spawn STATUS43.BIN 2
EOF

vgate_file m03a.txt <<'EOF'
exec GOSELFHOST.ELF --spawn-par STATUS43.BIN 8 43
EOF

# Run 03, leg B: seventy concurrent Zig children — deliberately past the capacity bounds: the
# excess spawns must come back as named SPAWN-FAIL refusals, never as deaths or wedges.
vgate_file m03b.txt <<'EOF'
exec GOSELFHOST.ELF --spawn-par STATUS43.BIN 70 43
EOF

vgate_file m03c.txt <<'EOF'
exec GOSELFHOST.ELF --spawn-par GOHELLO.ELF 16 0
EOF

vgate_file m04a.txt <<'EOF'
exec GOSELFHOST.ELF --after-loop --spawn HELLO2.ELF 1 0
EOF

vgate_file m04b.txt <<'EOF'
exec GOSELFHOST.ELF --after-loop --spawn GOHELLO.ELF 3 0
EOF

vgate_file m04c.txt <<'EOF'
exec GOSELFHOST.ELF --after-loop --spawn-par GOHELLO.ELF 2 0
EOF

vgate_setup_python_archive tools/gate/spec-support/live-exec.pyar setup-01

vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-after 'tasks user-el0 exited status=7' --script-expect 'tasks user-exec reaped' --timeout 60

vgate_assert 01 serial-exact 'VirelaiOS kernel has seized control.' 1
vgate_assert 01 serial-count 'USER.BIN' 2
vgate_assert 01 serial-exact 'tasks user-exec reaped' 1
vgate_assert 01 serial-exact 'rx-exec-ok' 1
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/live-exec.pyar assert-01-python-01

vgate_run 02 -- --script '$RUN_DIR/m02a.txt' \
    --script2 '$RUN_DIR/m02b.txt' --script2-after 'of-5-survived STATUS43.BIN' \
    --script3 '$RUN_DIR/m02c.txt' --script3-after 'of-5-survived GOHELLO.ELF' \
    --script-expect 'of-1-survived GOSELFHOST.ELF' --timeout 240

vgate_assert 02 serial-contains 'selfhost: spawn verdict=5-of-5-survived STATUS43.BIN'
vgate_assert 02 serial-contains 'selfhost: spawn verdict=5-of-5-survived GOHELLO.ELF'
vgate_assert 02 serial-contains 'selfhost: spawn verdict=2-of-2-survived STATUS43.BIN'
vgate_assert 02 serial-contains 'selfhost: spawn verdict=1-of-1-survived GOSELFHOST.ELF'
vgate_assert 02 serial-count 'STATUS43.BIN status=43' 7
vgate_assert 02 serial-absent 'exited status=139'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'cannot allocate memory'
vgate_assert 02 serial-absent 'NO-STATUS'
vgate_assert 02 serial-absent 'SPAWN-FAIL'
vgate_assert 02 serial-absent 'newosproc'
vgate_assert 02 serial-absent 'unexpected status'

vgate_run 03 -- --script '$RUN_DIR/m03a.txt' \
    --script2 '$RUN_DIR/m03b.txt' --script2-after 'of-8-survived STATUS43.BIN' \
    --script3 '$RUN_DIR/m03c.txt' --script3-after 'of-70-survived STATUS43.BIN' \
    --script-expect 'of-16-survived GOHELLO.ELF' --timeout 300

vgate_assert 03 serial-contains 'selfhost: spawn-par verdict=8-of-8-survived STATUS43.BIN'
vgate_assert 03 serial-count 'SPAWN-FAIL' 1
vgate_assert 03 serial-contains 'of-70-survived STATUS43.BIN'
# The tombstones that make a bound a BUG are what must be absent.
vgate_assert 03 serial-contains 'of-16-survived GOHELLO.ELF'
vgate_assert 03 serial-absent 'exited status=139'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'cannot allocate memory'
vgate_assert 03 serial-absent 'NO-STATUS'
vgate_assert 03 python-archive tools/gate/spec-support/live-exec.pyar assert-03-python-01

vgate_run 04 -- --script '$RUN_DIR/m04a.txt' \
    --script2 '$RUN_DIR/m04b.txt' --script2-after 'of-1-survived HELLO2.ELF' \
    --script3 '$RUN_DIR/m04c.txt' --script3-after 'of-3-survived GOHELLO.ELF' \
    --script-expect 'of-2-survived GOHELLO.ELF' --timeout 900

# At least one loop must complete end-to-end (a loop that never links is a regression, not the
# pool bound).
vgate_assert 04 serial-count 'selfhost: compile GOCMDCOMPILE.ELF status=' 1
vgate_assert 04 serial-count 'selfhost: link GOCMDLINK.ELF status=' 1
vgate_assert 04 serial-count 'selfhost: build loop OK' 1
vgate_assert 04 serial-contains 'of-1-survived HELLO2.ELF'
vgate_assert 04 serial-contains 'of-3-survived GOHELLO.ELF'
vgate_assert 04 serial-contains 'of-2-survived GOHELLO.ELF'
vgate_assert 04 serial-absent 'exited status=139'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'cannot allocate memory'
vgate_assert 04 serial-absent 'NO-STATUS'
vgate_assert 04 python-archive tools/gate/spec-support/live-exec.pyar assert-04-python-01

vgate_file m05a.txt <<'EOF'
exec EL0EXEC.BIN oom
EOF

vgate_file m05b.txt <<'EOF'
exec EL0EXEC.BIN oom reap
EOF

vgate_file m05c.txt <<'EOF'
exec USER.BIN
EOF

vgate_run 05 -- --script '$RUN_DIR/m05a.txt' \
    --script2 '$RUN_DIR/m05b.txt' --script2-after 'oom: enomem ok' \
    --script3 '$RUN_DIR/m05c.txt' --script3-after 'EL0EXEC.BIN exited status=140' \
    --script-expect 'exited status=43' --timeout 120

vgate_assert 05 serial-contains 'oom: enomem ok'
vgate_assert 05 serial-contains 'EL0EXEC.BIN exited status=140'
vgate_assert 05 serial-contains 'user: hello from the ESP'
vgate_assert 05 serial-contains 'exited status=43'
vgate_assert 05 serial-absent 'oom: setrlimit failed'
vgate_assert 05 serial-absent 'oom: mmap unexpected'
vgate_assert 05 serial-absent 'oom: reap-miss'
vgate_assert 05 serial-absent '[EXC] parking:'
