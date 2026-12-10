# live-sys-kill.spec -- claim 7604 (slot 29 sys_kill): EL0 process termination.
# GOTOP.ELF terminates COUNTER.BIN via 'k' key; verifies exit status 137,
# no counter execution after kill, and sys_kill calls=1.

vgate_name live-sys-kill "claim 7604: EL0 process termination on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script1.txt <<'EOF'
exec COUNTER.BIN
exec GOTOP.ELF
EOF

vgate_file script2.txt <<'EOF'
procs
syscalls
echo done-sys-kill
EOF

# HOST PREREQUISITE (fails the gate honestly when missing):
#   bash tools/go/build-gotop.sh   ->  .build/go/GOTOP.ELF
vgate_setup_python_archive tools/gate/spec-support/common.pyar stage-gotop-elf

vgate_run 01 -- --display --input --script '$RUN_DIR/script1.txt' --script-after 'tasks user-el0 exited status=7' --input-string 'k' --input-string-after 'top: ready' --script2 '$RUN_DIR/script2.txt' --script2-after 'tasks user-exec exited status=137' --script-expect 'done-sys-kill' --timeout 75

vgate_assert 01 serial-contains 'top: ready'
vgate_assert 01 serial-contains 'tasks user-exec exited status=137'
vgate_assert 01 serial-contains '29 sys_kill calls=1'
vgate_assert 01 serial-contains 'done-sys-kill'
vgate_assert 01 serial-absent '[EXC] parking:'

vgate_assert 01 python-archive tools/gate/spec-support/live-sys-kill.pyar assert-01-python-01
