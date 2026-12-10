# live-strace.spec -- legacy monitor tracing and ADR 0043 ring observation.
# STRACE's importable arm-before-exec path traces a real GOSH file/pipe script.
# TRACEFIX proves exact wrap, redaction, pid exclusion and foreign-uid refusal.
# Overhead is an explicit opt-in on a quiet host, never a fabricated number.

vgate_name live-strace "M22 D5: per-syscall tracing"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script.txt <<'EOF'
strace exec HELLO.ELF
echo strace-mid
EOF

vgate_file script2.txt <<'EOF'
crash
sym
strace off
echo rx-strace-ok
EOF

vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-after 'tasks user-el0 exited status=7' --script2 '$RUN_DIR/script2.txt' --script2-after 'tasks user-exec exited status=42' --script-expect 'rx-strace-ok' --timeout 90

vgate_assert 01 serial-exact 'VirelaiOS kernel has seized control.' 1
vgate_assert 01 serial-exact 'strace: armed' 1
vgate_assert 01 serial-count '] sys_write(' 1
vgate_assert 01 serial-count '] sys_exit(' 1
vgate_assert 01 serial-exact 'elf: hello from HELLO.ELF' 1
vgate_assert 01 serial-exact 'tasks user-exec exited status=42' 1
vgate_assert 01 serial-exact 'strace: off' 1
vgate_assert 01 serial-exact 'rx-strace-ok' 1
vgate_assert 01 serial-absent '[EXC] parking:'

vgate_setup_python_archive tools/gate/spec-support/live-strace.pyar setup-01

vgate_file gosh.txt <<'EOF'
exec STRACE.ELF -e 23,24,25,26,56,57,3 exec GOSH.ELF -c 'cat /host/TRACE.IN; echo trace-output > /host/TRACE.OUT; echo alpha-beta | grep alpha'
EOF

vgate_file self.txt <<'EOF'
exec TRACEFIX.ELF self
EOF

vgate_file deny.txt <<'EOF'
set GOMAXPROCS=1
exec -u0 GOSH.ELF -c "sleep 30"
EOF

vgate_file deny2.txt <<'EOF'
exec TRACEFIX.ELF deny
EOF

vgate_run 02 -- --script '$RUN_DIR/gosh.txt' --script-expect 'strace: done' --timeout 120
vgate_assert 02 serial-contains 'sys_file_open(path="/host/TRACE.IN", len=14, flags=READ) = 0'
vgate_assert 02 serial-contains 'sys_file_read(fd='
vgate_assert 02 serial-contains 'sys_file_write(fd='
vgate_assert 02 serial-contains 'alpha-beta'
vgate_assert 02 serial-contains 'strace: done dropped=0'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 share-equals TRACE.OUT $'trace-output\n'
vgate_assert 02 python-archive tools/gate/spec-support/live-strace.pyar assert-02-python-01

vgate_run 03 -- --script '$RUN_DIR/self.txt' --script-expect 'trace: peer excluded' --timeout 120
vgate_assert 03 serial-contains 'trace: wrap records=256 dropped=44'
vgate_assert 03 serial-contains 'sys_secret_get(<redacted>)'
vgate_assert 03 serial-contains 'sys_tty_net_auth(<redacted>)'
vgate_assert 03 serial-contains 'trace: decoded/redacted done dropped=0'
vgate_assert 03 serial-contains 'trace: untraced peer done'
vgate_assert 03 serial-contains 'trace: peer excluded records=1 dropped=0'
vgate_assert 03 serial-absent 'trace: fixture failed'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 python-archive tools/gate/spec-support/live-strace.pyar assert-03-python-01

vgate_run 04 -- --script '$RUN_DIR/deny.txt' --script2 '$RUN_DIR/deny2.txt' --script2-after 'exec: loaded GOSH.ELF' --script-expect 'trace: cross-uid ARM' --timeout 120
vgate_assert 04 serial-contains 'trace: cross-uid ARM = -EACCES'
vgate_assert 04 serial-absent 'trace: fixture failed'
vgate_assert 04 serial-absent '[EXC] parking:'

# M97g #2086: the session binds to the arming PID, not the uid. Two uid_user
# processes: while TRACEFIX `hold` keeps its session live, TRACEFIX `grab`'s
# ARM must refuse EACCES — the legacy same-uid takeover is gone. (The token
# itself is a CSPRNG mint, so `grab` cannot guess it either.)
vgate_file hold.txt <<'EOF'
exec TRACEFIX.ELF hold
EOF

vgate_file grab.txt <<'EOF'
exec TRACEFIX.ELF grab
EOF

vgate_run 07 -- --script '$RUN_DIR/hold.txt' --script2 '$RUN_DIR/grab.txt' --script2-after 'trace: holding session' --script-expect 'trace: same-uid arm refused' --timeout 120
vgate_assert 07 serial-contains 'trace: holding session'
vgate_assert 07 serial-exact 'trace: same-uid arm refused' 1
vgate_assert 07 serial-absent 'trace: fixture failed'
vgate_assert 07 serial-absent '[EXC] parking:'

vgate_run 05 -- --script '$RUN_DIR/overhead.txt' --script-after 'tasks user-el0 exited status=7' --script-expect 'trace-overhead-done' --timeout 120
vgate_assert 05 python-archive tools/gate/spec-support/live-strace.pyar assert-05-python-01

vgate_setup_python_archive tools/gate/spec-support/live-strace.pyar setup-02

vgate_run 06 -- --script '$RUN_DIR/capture-overhead.txt' --script-after 'tasks user-el0 exited status=7' --script-expect 'trace-capture-overhead-done' --timeout 120
vgate_assert 06 serial-absent 'trace: fixture failed'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 python-archive tools/gate/spec-support/live-strace.pyar assert-06-python-01
