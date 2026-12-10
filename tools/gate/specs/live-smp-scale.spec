# live-smp-scale.spec -- M70b (#1454): multicore M placement + accounted
# work for GOOS=virelai at --cpus 1/2/4 (one boot each).
#
# The fixture (tools/go/smpscale.go) sets GOMAXPROCS(4) — the stock runtime
# knob, no GOOS delta — spins 4 workers that hold 4 Ms simultaneously
# runnable, and holds a >= ~6 s busy window (the kernel scheduler tick is
# ~1 Hz) so script2's single `smp` fires INSIDE the window and the
# per-core `task=` column (kernel/src/monitor.zig cmd_smp: slot-73 tasks
# carry the PROCESS name) proves the placement. Phase B is accounted work:
# 4 workers x 25000 units, one unit = a bounded pure-userspace arithmetic
# burst (NO syscalls — observed: a slot-2 sys_yield is a full ring
# rotation, and with the 1 Hz tick a non-yielding ready task sharing the
# ring takes the quantum for up to a second) plus one atomic add to the
# worker's own counter; the python blocks prove every unit accounted
# exactly once (per-worker lines sum to 100000 and the done line equals
# that sum). The `goscale: ticks=` line is the raw CNTPCT_EL0 delta around
# the SAME 100k units at --cpus 1/2/4 — a real parallelism measurement,
# OBSERVED DATA, asserted present, never a threshold.
#
# PLACEMENT ACCOUNTING (do not "fix" to all cores later): cmd_smp runs in
# shell context — task 0, name "shell" (monitor.zig cmd_smp reads
# scheduler.current_task_for_core; scheduler.zig init() names task 0) — so
# the core EXECUTING the report always prints task=shell. With 5 runnable
# GOSCALE tasks (4 spinning workers + main's Gosched loop) and
# GOMAXPROCS=4, every NON-zero online core shows task=GOSCALE.ELF:
# --cpus 4 -> at least 2 distinct non-zero core lines (the placement
# heuristic is racy BY DESIGN — a stale load read can strand one wake on
# the caller — so the gate asserts the SPREAD, not the best case);
# --cpus 2 -> exactly core 1 (the only online secondary). The
# discriminating targeting evidence is the `smp: wakes=` report line:
# remote=0 forced at --cpus 1, remote>=1 at 2/4.
#
# script1 runs `smp` BEFORE the exec on purpose: that boot report is the
# only source of the exact `smp: cores=N online=N` line (there is no
# boot-banner smp line), and pre-exec it cannot add task=GOSCALE.ELF
# lines — the busy-window report from script2 must stay the sole
# placement evidence. The exact per-core placement shape lives in the
# python blocks: a per-core line is `  core <c>: bsp|ap   mpidr=<hex>
# state=<st> ticks=<n> task=<NAME>` (mpidr/ticks vary, so serial-exact
# cannot match it; the `smp: secondary/steal runs=` drain lines also
# carry task= but name no core, which is why serial-count on the raw
# string is only a floor).
#
# HOST PREREQUISITE (not hermetic — see tools/go/README.md):
# .build/go/GOSCALE.ELF from
#   bash tools/go/build-go.sh tools/go/smpscale.go
#
# exec-order: assert-proven -- the run ends on the program's own final
# line, and every asserted marker (busy/released/w*/done/ticks) is
# program output, so a program that never ran still fails the run; the
# residual risk is a late tail (a flaky FAIL, never a false pass).

vgate_name live-smp-scale "M70b: multicore M placement + accounted work at --cpus 1/2/4"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
smp
exec GOSCALE.ELF
EOF

# Fires on the busy anchor, inside the held window: exactly one `smp`
# during the window, so the per-core task=GOSCALE.ELF lines below come
# from this one report.
vgate_file script2.txt <<'EOF'
smp
EOF

vgate_setup_python_archive tools/gate/spec-support/live-smp-scale.pyar setup-01

# script1 sends at the default boot marker (smp + exec); script2 fires on
# the program's busy anchor mid-window; the run ends on the program's own
# final ticks line, after phase B is fully printed.
vgate_run 01 -- --cpus 1 --script '$RUN_DIR/script.txt' --script2 '$RUN_DIR/script2.txt' --script2-after 'goscale: busy m=4' --script-expect 'goscale: ticks=' --timeout 240

vgate_assert 01 serial-contains 'smp: cores=1 online=1'
vgate_assert 01 serial-contains 'exec: loaded GOSCALE.ELF'
vgate_assert 01 serial-contains 'goscale: busy m=4'
vgate_assert 01 serial-contains 'goscale: released m=4'
vgate_assert 01 serial-contains 'goscale: w0 units=25000'
vgate_assert 01 serial-contains 'goscale: w1 units=25000'
vgate_assert 01 serial-contains 'goscale: w2 units=25000'
vgate_assert 01 serial-contains 'goscale: w3 units=25000'
vgate_assert 01 serial-contains 'goscale: done units=100000'
vgate_assert 01 serial-contains 'goscale: ticks='
# M70b review: the wakes line is the targeting evidence. With one online
# core every wake must be local — remote=0 is the invariant here.
vgate_assert 01 serial-contains 'smp: wakes='
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/live-smp-scale.pyar assert-01-python-01
vgate_assert 01 python-archive tools/gate/spec-support/live-smp-scale.pyar assert-01-python-02

vgate_run 02 -- --cpus 2 --script '$RUN_DIR/script.txt' --script2 '$RUN_DIR/script2.txt' --script2-after 'goscale: busy m=4' --script-expect 'goscale: ticks=' --timeout 240

vgate_assert 02 serial-contains 'smp: cores=2 online=2'
vgate_assert 02 serial-contains 'exec: loaded GOSCALE.ELF'
vgate_assert 02 serial-contains 'goscale: busy m=4'
vgate_assert 02 serial-contains 'goscale: released m=4'
vgate_assert 02 serial-contains 'goscale: w0 units=25000'
vgate_assert 02 serial-contains 'goscale: w1 units=25000'
vgate_assert 02 serial-contains 'goscale: w2 units=25000'
vgate_assert 02 serial-contains 'goscale: w3 units=25000'
vgate_assert 02 serial-contains 'goscale: done units=100000'
vgate_assert 02 serial-contains 'goscale: ticks='
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 python-archive tools/gate/spec-support/live-smp-scale.pyar assert-02-python-01

vgate_run 03 -- --cpus 4 --script '$RUN_DIR/script.txt' --script2 '$RUN_DIR/script2.txt' --script2-after 'goscale: busy m=4' --script-expect 'goscale: ticks=' --timeout 240

vgate_assert 03 serial-contains 'smp: cores=4 online=4'
vgate_assert 03 serial-contains 'exec: loaded GOSCALE.ELF'
vgate_assert 03 serial-contains 'goscale: busy m=4'
vgate_assert 03 serial-contains 'goscale: released m=4'
vgate_assert 03 serial-contains 'goscale: w0 units=25000'
vgate_assert 03 serial-contains 'goscale: w1 units=25000'
vgate_assert 03 serial-contains 'goscale: w2 units=25000'
vgate_assert 03 serial-contains 'goscale: w3 units=25000'
vgate_assert 03 serial-contains 'goscale: done units=100000'
vgate_assert 03 serial-contains 'goscale: ticks='
# Floor only: the drain lines (smp: secondary/steal runs=... task=GOSCALE.ELF)
# also carry the string, so the raw count exceeds the per-core report; the
# exact placement proof is the python block below.
vgate_assert 03 serial-count 'task=GOSCALE.ELF' 4
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 python-archive tools/gate/spec-support/live-smp-scale.pyar assert-03-python-01
