# go-panic.spec — fault delivery and recovery for GOOS=virelai across main and worker
# goroutines, plus traceback identity through runtime.sigpanic.
# Fixtures force real data aborts through unmapped memory; recovery text alone is insufficient
# unless the phase markers prove each faulting context.
# Kernel contract: slot 75 sys_exnotify registers sigtramp, EL0 faults redirect with x0-x6,
# and virfaulthandler arms sigpanic on the faulting stack so recover() works.
# HOST PREREQUISITES: setup expects GOPANIC.ELF and GOSELF.ELF.
# exec-order: assert-proven — script2 waits for `go-panic done`; GOSELF's panic receipt is
# byte-compared on the share before the final echo may end the run.

vgate_name go-panic "issue #1228 + #1772: GOOS=virelai panic recovery and per-app crash receipt on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
exec GOPANIC.ELF
EOF

vgate_file script2.txt <<'EOF'
syscalls
exec GOSELF.ELF --panic-receipt-fixture
EOF

vgate_file script3.txt <<'EOF'
echo gopanic-held-window
EOF

vgate_file crash-receipt.expected <<'EOF'
app=GOSELF.ELF
outcome=panic: M82e fixture panic
last-log:
started
fixture: before panic
panic: M82e fixture panic
EOF

vgate_setup_python_archive tools/gate/spec-support/go-panic.pyar setup-01

vgate_run 01 -- --script '$RUN_DIR/script.txt' --script2 '$RUN_DIR/script2.txt' --script2-after 'go-panic done' --script3 '$RUN_DIR/script3.txt' --script3-after 'goself: crash receipt written' --script-expect 'gopanic-held-window' --timeout 120

vgate_assert 01 serial-contains 'exec: loaded GOPANIC.ELF'
vgate_assert 01 serial-contains 'exec: loaded GOSELF.ELF'
vgate_assert 01 serial-contains 'go-panic procs=2'
vgate_assert 01 serial-contains 'go-panic main recovered=runtime error: invalid memory address'
vgate_assert 01 serial-contains 'go-panic worker recovered=runtime error: invalid memory address'
vgate_assert 01 serial-contains 'go-panic frames sigpanic=1 probe=1'
vgate_assert 01 serial-contains 'go-panic done'
vgate_assert 01 serial-contains 'goself: crash receipt written'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'
vgate_assert 01 share-equals CRASH/GOSELF.ELF.TXT crash-receipt.expected

vgate_assert 01 python-archive tools/gate/spec-support/go-panic.pyar assert-01-python-01
