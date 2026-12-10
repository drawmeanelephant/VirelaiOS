# go-goroutines.spec — compiled-default GOMAXPROCS proof for GOOS=virelai.
# There is no env pin: numCPUStartup=2, while eight cooperating goroutines run on real VZ.
# The proof spans slot 73 sys_thread task creation, slot 74 sys_futex parking/waking,
# two running Ps, and cross-core placement visible as task=GOROUT.ELF in `smp`.
# HOST PREREQUISITE: setup expects .build/go/GOROUT.ELF from the Go toolchain.
# exec-order: assert-proven — `--script-expect` is the program's own done line; the
# syscall dump then independently asserts slot-73/74 activity.

vgate_name go-goroutines "ADR 0027 D6: goroutines on kernel slot-73 tasks with the cross-core proof"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
exec GOROUT.ELF
EOF

vgate_file script2.txt <<'EOF'
syscalls
smp
echo gorout-held-window
EOF

vgate_setup_python_archive tools/gate/spec-support/go-goroutines.pyar setup-01

# script1 (exec only) sends at the default boot marker; script2 — the
# `syscalls` + `smp` dumps — fires on the program's own done line, so the
# counters reflect the completed run, and the held window keeps the VM
# alive through the cross-core smp report.
vgate_run 01 -- --script '$RUN_DIR/script.txt' --script2 '$RUN_DIR/script2.txt' --script2-after 'go-goroutines done n=8 counter=8' --script-expect 'gorout-held-window' --timeout 120

vgate_assert 01 serial-contains 'exec: loaded GOROUT.ELF'
vgate_assert 01 serial-contains 'go-goroutines procs=2'
vgate_assert 01 serial-contains 'go-goroutines done n=8 counter=8'
vgate_assert 01 serial-contains 'task=GOROUT.ELF'
vgate_assert 01 serial-contains 'smp: secondary runs='
# M70b (#1454): the held-window `smp` runs after the whole goroutine run,
# so its sched-lock line covers the futex/spawn wake storm — the heavier
# sched_lock probe alongside live-smp-stress. Presence is the invariant;
# the values are observed data.
vgate_assert 01 serial-contains 'smp: sched-lock acquires='
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'

# ADR 0027 D6: the strace signature of slot 73 — the `syscalls` report must
# name sys_thread with >= 2 create calls (sysmon + GC/steal Ms; the main M
# is the boot task and never calls it) and sys_futex present (lock_sema
# parked at least once across 8 goroutines + STW).
vgate_assert 01 python-archive tools/gate/spec-support/go-goroutines.pyar assert-01-python-01
