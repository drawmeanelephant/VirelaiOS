# live-el0-exec.spec -- EL0 sys_exec returns to the caller (issue #1333).
# EL0EXEC.BIN execs a missing name (ENOENT, caller untouched), then
# USER.BIN with argv alpha, uses the stack after spawn, waits, and both
# complete. A kstack overflow on create_as used to kill the caller.
# A2 also checks the pinned native SDK's gap ELF, exact startup bounds,
# one retained reusable arena, failure/panic exits and page recovery.
# A3 exercises the native std backend, explicit-file byte comparison and a
# no-error-return API that must terminate rather than invent a clock.
# B5 adds sixteen explicit TLS contexts (the M129b per-process bound),
# join/reap/capacity, measured mutex contention, lost-wake refusal and a
# counter-bounded coarse timeout.
# exec-order: assert-proven -- SDK stages wait for reap or the launcher exit;
# independent assertions require all guest output and final page recovery.

vgate_name live-el0-exec "EL0 sys_exec: caller survives spawn + ENOENT"
vgate_share seed
vgate_repeat 1 BOOTS
vgate_runner_flags -Xswiftc -DSPIKE

vgate_setup_python_archive tools/gate/spec-support/live-el0-exec.pyar setup-01

vgate_file script.txt <<'EOF'
ls
exec EL0EXEC.BIN
EOF

vgate_file script2.txt <<'EOF'
syscalls
echo rx-el0-exec-ok
EOF

vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-after 'tasks user-el0 exited status=7' --script2 '$RUN_DIR/script2.txt' --script2-after 'el0-exec: child done' --script-expect 'rx-el0-exec-ok' --timeout 60

vgate_assert 01 serial-exact 'VirelaiOS kernel has seized control.' 1
vgate_assert 01 serial-exact 'rx-el0-exec-ok' 1
vgate_assert 01 serial-contains '28 sys_exec calls=2'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'virfaulthandler'
vgate_assert 01 serial-absent 'unexpected signal'
vgate_assert 01 serial-absent 'el0-exec: exec failed'
vgate_assert 01 serial-absent 'el0-exec: enoent unexpected'
vgate_assert 01 python-archive tools/gate/spec-support/live-el0-exec.pyar assert-01-python-01

vgate_file sdk-after.txt <<'EOF'
pages
procs
syscalls
echo rx-zig-guest-ok
EOF

vgate_file sdk-launch.txt <<'EOF'
pages
exec ZLAUNCH.BIN launch
EOF

vgate_file sdk-oom.txt <<'EOF'
pages
exec ZGUEST.BIN oom
EOF

vgate_file sdk-reserve.txt <<'EOF'
pages
exec ZGUEST.BIN reserve-fail
EOF

vgate_file sdk-panic.txt <<'EOF'
pages
exec ZGUEST.BIN panic
EOF

vgate_file sdk-io.txt <<'EOF'
pages
exec ZGUEST.BIN io
EOF

vgate_file sdk-unsupported.txt <<'EOF'
pages
exec ZGUEST.BIN unsupported
EOF

vgate_run sdk-env -- --script '$RUN_DIR/sdk-env.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/sdk-after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'rx-zig-guest-ok' --timeout 90
# The two tasks share a reap marker. Anchor on the parent's unique exit,
# allow the idle reaper to run, then REQUIRE both reaps before the snapshot.
vgate_run sdk-launch -- --script '$RUN_DIR/sdk-launch.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/sdk-after.txt' --script2-after 'procs ZLAUNCH.BIN exited status=0' --script2-delay 1 --script-expect 'rx-zig-guest-ok' --timeout 90
vgate_run sdk-oom -- --script '$RUN_DIR/sdk-oom.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/sdk-after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'rx-zig-guest-ok' --timeout 90
vgate_run sdk-reserve -- --script '$RUN_DIR/sdk-reserve.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/sdk-after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'rx-zig-guest-ok' --timeout 90
vgate_run sdk-panic -- --script '$RUN_DIR/sdk-panic.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/sdk-after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'rx-zig-guest-ok' --timeout 90
vgate_run sdk-io -- --script '$RUN_DIR/sdk-io.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/sdk-after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'rx-zig-guest-ok' --timeout 90
vgate_run sdk-unsupported -- --script '$RUN_DIR/sdk-unsupported.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/sdk-after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'rx-zig-guest-ok' --timeout 90

vgate_assert sdk-env serial-exact 'zig-guest: done' 1
vgate_assert sdk-env serial-exact 'tasks user-exec exited status=0' 1
vgate_assert sdk-env serial-contains '63 sys_mmap calls=1'
vgate_assert sdk-env python-archive tools/gate/spec-support/live-el0-exec.pyar assert-sdk-env-python-01

vgate_assert sdk-launch serial-exact 'zig-guest: ArgumentLimit (256-byte argument)' 1
vgate_assert sdk-launch serial-exact 'zig-guest: ArgumentLimit (eight user arguments)' 1
vgate_assert sdk-launch serial-exact 'zig-guest: launcher done' 1
vgate_assert sdk-launch serial-exact 'tasks user-exec exited status=0' 2
vgate_assert sdk-launch serial-contains '28 sys_exec calls=1'
vgate_assert sdk-launch python-archive tools/gate/spec-support/live-el0-exec.pyar assert-sdk-launch-python-01

vgate_assert sdk-oom serial-exact 'zig-guest: bounded allocation refused' 1
vgate_assert sdk-oom serial-exact 'OutOfMemory' 1
vgate_assert sdk-oom serial-exact 'tasks user-exec exited status=70' 1
vgate_assert sdk-reserve serial-exact 'zig-guest: native reservation refused' 1
vgate_assert sdk-reserve serial-exact 'OutOfMemory' 1
vgate_assert sdk-reserve serial-exact 'tasks user-exec exited status=70' 1
vgate_assert sdk-reserve serial-contains '63 sys_mmap calls=17'
vgate_assert sdk-panic serial-exact 'zig-guest: panic: requested fixture panic' 1
vgate_assert sdk-panic serial-exact 'tasks user-exec exited status=71' 1
vgate_assert sdk-io serial-exact 'zig-io: debug 1867' 1
vgate_assert sdk-io serial-exact 'zig-io: done' 1
vgate_assert sdk-io serial-exact 'Unsupported:FdMetadataUnavailable' 1
vgate_assert sdk-io serial-exact 'Unsupported:UnboundOrClosedOutput' 1
vgate_assert sdk-io serial-absent 'must not reach console'
vgate_assert sdk-io serial-exact 'tasks user-exec exited status=0' 1
vgate_assert sdk-io serial-contains '72 sys_getrandom calls=3'
vgate_assert sdk-io serial-contains '77 sys_file_sync calls=2'
vgate_assert sdk-io serial-contains '36 sys_file_truncate calls=1'
vgate_assert sdk-io python-archive tools/gate/spec-support/live-el0-exec.pyar assert-sdk-io-python-01
vgate_assert sdk-unsupported serial-contains 'Unsupported:now'
vgate_assert sdk-unsupported serial-exact 'tasks user-exec exited status=70' 1
vgate_assert sdk-unsupported serial-absent 'UnsupportedReturned'

# Check *independent kernel* page observations after the reap, not merely
# the fixture's success marker. The same assertion runs for every exit path.
vgate_file sdk-cleanup.py <<'PY'
import os, pathlib, re
tag = os.environ["VG_TAG"]
ser = pathlib.Path(os.environ["VG_SER"]).read_text()
pages = re.findall(r"^pages: armed=1 total=(0x[0-9a-f]+) free=(0x[0-9a-f]+)", ser, re.M)
assert len(pages) == 2 and pages[0] == pages[1], (tag, pages)
reaps = 2 if tag.startswith("sdk-launch") else 1
assert ser.splitlines().count("tasks user-exec reaped") == reaps and "[EXC]" not in ser, tag
assert ser.rfind("tasks user-exec reaped") < ser.rfind("pages: armed=1"), tag
if any(tag.startswith(kind) for kind in ("sdk-oom", "sdk-reserve", "sdk-panic")):
    assert "zig-guest: done" not in ser, tag
print(tag + ": exact post-reap page recovery")
PY
vgate_assert sdk-env python-archive tools/gate/spec-support/live-el0-exec.pyar assert-sdk-env-python-02
vgate_assert sdk-launch python-archive tools/gate/spec-support/live-el0-exec.pyar assert-sdk-launch-python-02
vgate_assert sdk-oom python-archive tools/gate/spec-support/live-el0-exec.pyar assert-sdk-oom-python-01
vgate_assert sdk-reserve python-archive tools/gate/spec-support/live-el0-exec.pyar assert-sdk-reserve-python-01
vgate_assert sdk-panic python-archive tools/gate/spec-support/live-el0-exec.pyar assert-sdk-panic-python-01
vgate_assert sdk-io python-archive tools/gate/spec-support/live-el0-exec.pyar assert-sdk-io-python-02
vgate_assert sdk-unsupported python-archive tools/gate/spec-support/live-el0-exec.pyar assert-sdk-unsupported-python-01

vgate_file threads.txt <<'EOF'
pages
exec ZTHREAD.BIN
EOF
vgate_file threads-after.txt <<'EOF'
pages
syscalls
echo rx-zig-threads-ok
EOF
vgate_run threads -- --script '$RUN_DIR/threads.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/threads-after.txt' --script2-after 'procs ZTHREAD.BIN exited status=0' --script2-delay 1 --script-expect 'rx-zig-threads-ok' --timeout 180
vgate_assert threads serial-exact 'zig-threads: independent=16 joined=16 count=64 capacity=refused' 1
vgate_assert threads serial-exact 'zig-threads: lost-wake=changed raw-fine=timed-out wrapper-fine=refused coarse=not-early' 1
vgate_assert threads serial-exact 'zig-threads: done' 1
vgate_assert threads serial-absent '[EXC]'
vgate_assert threads serial-absent 'zig-threads: FAIL'
vgate_assert threads python-archive tools/gate/spec-support/live-el0-exec.pyar assert-threads-python-01
