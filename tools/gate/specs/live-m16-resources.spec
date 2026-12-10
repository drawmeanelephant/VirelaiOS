# live-m16-resources.spec -- milestone-sixteen card K3 (claim 2259)
# class-B gate: kernel resource bounds accounting + capacity refusal.
# M129b (#2611): the task pool is 64 slots and the process registry 64
# descriptors — the pool is no longer exec's wall. Each exec'd root
# consumes ~20 pages of the 512-page mmu table carve-out, so ~24 live
# COUNTER.BINs exhaust it: the refusal is `page-table carve-out
# exhausted` (table_full), observed while tasks stay ~28/64. The pool
# itself only saturates through sys_thread tasks (go-stress run 07).

vgate_name live-m16-resources "M16 K3 -- resource bounds accounting + table-carve-out refusal"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script.txt <<'EOF'
resources
ls
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
exec COUNTER.BIN
procs
resources
exec COUNTER.BIN
echo rx-resources-ok
EOF

vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-after "tasks user-el0 exited status=7" --timeout 90

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'resources: tasks='
vgate_assert 01 serial-absent 'exec: loaded USER.BIN size='
vgate_assert 01 serial-contains 'page-table carve-out exhausted'
vgate_assert 01 serial-absent 'error: no free scheduler pool slot'
vgate_assert 01 serial-contains 'resources: windows='
vgate_assert 01 serial-contains 'resources: tables='
vgate_assert 01 serial-contains 'resources: events=64 mbox=32 fds=8 timers=1 tcp=1'
vgate_assert 01 serial-contains 'rx-resources-ok'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/live-m16-resources.pyar assert-01-python-01
