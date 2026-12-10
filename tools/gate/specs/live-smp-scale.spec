# live-smp-scale.spec — multicore Go scheduler placement and accounted work at cpus 1/2/4.
# Workers use bounded pure-userspace bursts with no syscalls: a yield rotates the whole ring and can destroy measurement under the ~1 Hz tick.
# Busy-window `smp` is placement evidence; pre-exec `smp` exists only for exact core counts and remains sole source of that line.
# The reporting core always says task=shell because cmd_smp runs in shell context; do not expect GOSCALE there.
# Placement asserts a spread, not best case, because wake heuristic is intentionally racy; remote wakes are targeting evidence (0 at one cpu, >=1 at 2/4).
# `ticks=` is observed elapsed-time data asserted present, never a thresholded benchmark.
# HOST PREREQUISITE: setup expects GOSCALE.ELF.
# exec-order: assert-proven — busy/released/worker/done/ticks markers are program output; late tails can fail but cannot false-pass.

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
