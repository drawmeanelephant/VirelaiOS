# live-sched-ring.spec -- M28 SMP card 10 (claim 1163) class-B gate:
# ring-buffer scheduler wakeups, dual-core task stealing, and the procs
# snapshot on real VZ.

vgate_name live-sched-ring "M28 SMP card 10 -- scheduler ring wakeups and task stealing"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script.txt <<'EOF'
ls
exec -c1 SCHEDRING.BIN
exec SCHEDRING.BIN
procs
echo rx-schedring-ok
EOF

vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-after "tasks user-el0 exited status=7" --timeout 90

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'SCHEDRING.BIN'
vgate_assert 01 serial-exact 'schedring: slept=4' 2
vgate_assert 01 serial-exact 'schedring: yielded=32' 2
vgate_assert 01 serial-exact 'schedring: done' 2
vgate_assert 01 serial-exact 'tasks user-exec exited status=0' 2
vgate_assert 01 serial-exact 'procs SCHEDRING.BIN exited status=0' 2
vgate_assert 01 serial-exact 'tasks user-exec reaped' 2
vgate_assert 01 serial-contains 'smp: secondary runs='
vgate_assert 01 serial-contains 'smp: steal runs='
vgate_assert 01 serial-contains 'rx-schedring-ok'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/live-sched-ring.pyar assert-01-python-01

# ---------------------------------------------------------------------------
# Run 02 — M133b (#2756) scheduler aging: a CPU hog's measured share decays
# on its own core. One SCHEDHOG.BIN (pure spin — burns every slice, decays
# to age_max) and two SCHEDINT.BIN interactives (burn + sys_sleep — each
# committed block resets its decay) all pinned to core 1, so the only
# contenders on that ring are the three test tasks. Two `smp` snapshots
# bracket a heartbeat-paced window; the `smp: run` rows carry per-task
# tick attribution, and the python assert computes the hog's windowed
# share and requires it below the bound.
# exec-order: assert-proven -- the hb markers and smp: run rows are
# program/kernel output; a program that never ran still fails the share
# assert (a flaky FAIL, never a false pass).
# ---------------------------------------------------------------------------

vgate_file script_hog.txt <<'EOF'
exec -c1 SCHEDHOG.BIN
exec -c1 SCHEDINT.BIN
exec -c1 SCHEDINT.BIN
EOF

vgate_file snapshot_a.txt <<'EOF'
smp
EOF

vgate_file snapshot_b.txt <<'EOF'
smp
echo rx-schedaging-ok
EOF

vgate_run 02 -- --cpus 2 --script '$RUN_DIR/script_hog.txt' --script-after "tasks user-el0 exited status=7" --script2 '$RUN_DIR/snapshot_a.txt' --script2-after "schedint: hb=3" --script3 '$RUN_DIR/snapshot_b.txt' --script3-after "schedint: hb=11" --script-expect "rx-schedaging-ok" --timeout 140

vgate_assert 02 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 02 serial-contains 'exec: loaded SCHEDHOG.BIN size='
vgate_assert 02 serial-exact 'schedhog: armed' 1
vgate_assert 02 serial-exact 'schedint: armed' 2
vgate_assert 02 serial-contains 'schedint: hb=11'
vgate_assert 02 serial-contains 'smp: run task='
vgate_assert 02 serial-contains 'rx-schedaging-ok'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 python-archive tools/gate/spec-support/live-sched-ring.pyar assert-02-python-01
