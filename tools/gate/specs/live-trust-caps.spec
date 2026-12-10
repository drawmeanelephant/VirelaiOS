# live-trust-caps.spec -- M50 TS3 class-B gate (issue #1137, ADR 0024 D5/D10).
#
# The process-privilege gate live, in two boots on one seeded share:
# (1) the EL1h monitor ADMIN-SPAWNS a uid_system probe (`exec -u0
# COUNTER.BIN`; `procs` reads uid=0 caps=3), a uid_user GOTOP.ELF tries to
# kill it cross-principal and gets EACCES (-7) from slot 29's gate — and
# the probe keeps running after the denial, so nothing was armed;
# (2) the boot default unchanged: a uid_user GOTOP.ELF kills a uid_user
# COUNTER.BIN (same-uid) exactly as before — success, status 137, markers
# stop. The admin spawn is monitor-only: EL0 has no principal argument.

vgate_name live-trust-caps "#1137 TS3: kill gate — uid_user cross-principal EACCES, uid_system probe survives, same-uid kill unchanged"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

# Boot 01: the uid_system probe, then the uid_user killer (TOP's 'k').
vgate_file script1.txt <<'EOF'
exec -u0 COUNTER.BIN
procs
exec GOTOP.ELF
EOF

vgate_file script2.txt <<'EOF'
procs
syscalls
echo trust-caps-denied
EOF

vgate_setup_python_archive tools/gate/spec-support/live-trust-caps.pyar setup-01

vgate_run 01 -- --display --input \
    --script '$RUN_DIR/script1.txt' \
    --script-after 'tasks user-el0 exited status=7' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'top: kill pid=1 err=-7' \
    --input-string 'k' \
    --input-string-after 'top: ready' \
    --script-expect 'trust-caps-denied' \
    --timeout 75

vgate_assert 01 serial-contains 'procs: id=1 name=COUNTER.BIN uid=0 caps=3'
vgate_assert 01 serial-contains 'top: kill pid=1 err=-7'
vgate_assert 01 serial-contains '29 sys_kill calls=1'
vgate_assert 01 serial-contains 'trust-caps-denied'
vgate_assert 01 serial-absent '\[EXC\]'
vgate_assert 01 serial-absent '[EXC] parking:'

vgate_assert 01 python-archive tools/gate/spec-support/live-trust-caps.pyar assert-01-python-01

# Boot 02: the boot-default control — same-uid kill still works.
vgate_file script3.txt <<'EOF'
exec COUNTER.BIN
exec GOTOP.ELF
EOF

vgate_file script4.txt <<'EOF'
procs
syscalls
echo trust-caps-same-uid-ok
EOF

vgate_run 02 -- --display --input \
    --script '$RUN_DIR/script3.txt' \
    --script-after 'tasks user-el0 exited status=7' \
    --script2 '$RUN_DIR/script4.txt' \
    --script2-after 'tasks user-exec exited status=137' \
    --input-string 'k' \
    --input-string-after 'top: ready' \
    --script-expect 'trust-caps-same-uid-ok' \
    --timeout 75

vgate_assert 02 serial-contains 'top: ready'
vgate_assert 02 serial-exact 'top: kill pid=1' 1
vgate_assert 02 serial-contains 'tasks user-exec exited status=137'
vgate_assert 02 serial-contains '29 sys_kill calls=1'
vgate_assert 02 serial-contains 'trust-caps-same-uid-ok'
vgate_assert 02 serial-absent '[EXC] parking:'

vgate_assert 02 python-archive tools/gate/spec-support/live-trust-caps.pyar assert-02-python-01

# Boot 03 — a uid_agent caller cannot signal uid_user (EACCES, probe lives).

# Boot 03: agent -> user is EACCES.
vgate_file script-a3.txt <<'EOF'
exec COUNTER.BIN
exec -u2000 GOTOP.ELF
EOF

vgate_file script-a3b.txt <<'EOF'
procs
syscalls
echo caps-agent-denied
EOF

vgate_run 03 -- --display --input \
    --script '$RUN_DIR/script-a3.txt' \
    --script-after 'tasks user-el0 exited status=7' \
    --script2 '$RUN_DIR/script-a3b.txt' \
    --script2-after 'top: kill pid=1 err=-7' \
    --input-string 'k' \
    --input-string-after 'top: ready' \
    --script-expect 'caps-agent-denied' \
    --timeout 75

vgate_assert 03 serial-contains 'procs: id=2 name=GOTOP.ELF uid=2000 caps=0'
vgate_assert 03 serial-contains 'top: kill pid=1 err=-7'
vgate_assert 03 serial-contains '29 sys_kill calls=1'
vgate_assert 03 serial-contains 'caps-agent-denied'
vgate_assert 03 serial-absent '\[EXC\]'
vgate_assert 03 serial-absent '[EXC] parking:'

vgate_assert 03 python-archive tools/gate/spec-support/live-trust-caps.pyar assert-03-python-01

vgate_file script-a4.txt <<'EOF'
exec -u2000 COUNTER.BIN
exec GOTOP.ELF
EOF

vgate_file script-a4b.txt <<'EOF'
procs
syscalls
echo caps-user-stops-agent
EOF

vgate_run 04 -- --display --input \
    --script '$RUN_DIR/script-a4.txt' \
    --script-after 'tasks user-el0 exited status=7' \
    --script2 '$RUN_DIR/script-a4b.txt' \
    --script2-after 'tasks user-exec exited status=137' \
    --input-string 'k' \
    --input-string-after 'top: ready' \
    --script-expect 'caps-user-stops-agent' \
    --timeout 75

vgate_assert 04 serial-contains 'procs: id=1 name=COUNTER.BIN uid=2000 caps=0'
vgate_assert 04 serial-contains 'procs: id=2 name=GOTOP.ELF uid=1000 caps=0'
vgate_assert 04 serial-exact 'top: kill pid=1' 1
vgate_assert 04 serial-absent 'top: kill pid=1 err='
vgate_assert 04 serial-contains 'tasks user-exec exited status=137'
vgate_assert 04 serial-contains '29 sys_kill calls=1'
vgate_assert 04 serial-contains 'caps-user-stops-agent'
vgate_assert 04 serial-absent '[EXC] parking:'

# Boot 05: agent -> own agent child allowed (same-uid rule).
vgate_file script-a5.txt <<'EOF'
exec -u2000 COUNTER.BIN
exec -u2000 GOTOP.ELF
EOF

vgate_file script-a5b.txt <<'EOF'
procs
syscalls
echo caps-agent-self-ok
EOF

vgate_run 05 -- --display --input \
    --script '$RUN_DIR/script-a5.txt' \
    --script-after 'tasks user-el0 exited status=7' \
    --script2 '$RUN_DIR/script-a5b.txt' \
    --script2-after 'tasks user-exec exited status=137' \
    --input-string 'k' \
    --input-string-after 'top: ready' \
    --script-expect 'caps-agent-self-ok' \
    --timeout 75

vgate_assert 05 serial-contains 'procs: id=1 name=COUNTER.BIN uid=2000 caps=0'
vgate_assert 05 serial-contains 'procs: id=2 name=GOTOP.ELF uid=2000 caps=0'
vgate_assert 05 serial-exact 'top: kill pid=1' 1
vgate_assert 05 serial-absent 'top: kill pid=1 err='
vgate_assert 05 serial-contains 'tasks user-exec exited status=137'
vgate_assert 05 serial-contains 'caps-agent-self-ok'
vgate_assert 05 serial-absent '[EXC] parking:'
