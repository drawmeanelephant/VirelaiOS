# live-m14-composition.spec -- one EL0 process uses both shared user services
# in one session: clipboard paste/copy and the per-process app timer.
# The timer call count is load-bearing because the client arms once, blocks in
# poll/sleep, and re-arms on every TIMER event; it is not an arbitrary repeat
# count.
# GOCOMP deliberately takes no argv: argc==0 avoids packing an argv/envp block
# and keeps the probe below the Go data-budget wall that prevented rehoming
# this composition in GOEDIT.

vgate_name live-m14-composition "claim 3289 (Milestone 14, Card S3)"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
clip hello world
exec GOCOMP.ELF
exec -u0 GOCOMP.ELF
EOF

vgate_file script2.txt <<'EOF'
syscalls
echo composition-live-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/live-m14-composition.pyar setup-01

vgate_run 01 -- --display --script '$RUN_DIR/script.txt' --script-after "tasks user-el0 exited status=7" --script2 '$RUN_DIR/script2.txt' --script2-after "compose: done" --script-expect "procs GOCOMP.ELF exited status=43" --timeout 90

# M97g (#2082): the first exec runs uid_user + no caps, so slot 39 refuses
# with EACCES (-7) even though `clip` loaded the buffer — the unprivileged
# app cannot read the clipboard. The `-u0` re-exec then proves the capable
# path still performs the full paste/copy/blink composition.
vgate_assert 01 serial-contains 'compose: paste refused rc=-7'
vgate_assert 01 serial-contains 'tasks user-exec exited status=2'
vgate_assert 01 serial-contains 'compose: pasted n=11'
vgate_assert 01 serial-contains 'compose: copied n=11'
vgate_assert 01 serial-contains 'compose: armed blink'
vgate_assert 01 serial-contains 'compose: blink'
vgate_assert 01 serial-contains 'compose: done'
vgate_assert 01 serial-contains 'compose: exiting 43'
vgate_assert 01 serial-contains 'tasks user-exec exited status=43'
vgate_assert 01 serial-contains 'syscalls: slots=64 implemented='
# M97g (#2082): the slot-39 counter counts both probes — the refused
# unprivileged call and the admin one — while slot 38 fires only in the
# capable run (the refused run exits before copy).
vgate_assert 01 serial-contains '38 sys_clipboard_set calls=1'
vgate_assert 01 serial-contains '39 sys_clipboard_get calls=2'
vgate_assert 01 serial-contains '40 sys_timer_set calls=7'
vgate_assert 01 serial-contains 'composition-live-ok'
vgate_assert 01 serial-absent '[EXC] parking:'

# The cadence, not just its presence: six toggles is six TIMER events serviced
# between the arm and the completion, which is what makes the re-arm loop (the
# whole point of S2 over a spin) observable rather than incidental.
vgate_assert 01 python-archive tools/gate/spec-support/live-m14-composition.pyar assert-01-python-01
