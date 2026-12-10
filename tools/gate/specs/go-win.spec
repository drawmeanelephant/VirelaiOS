# go-win.spec — the raw window syscall journey from Go: open, shared-anonymous back-buffer,
# visible fill, present, close request, clean exit. No UI library or kernel change is involved.
# Serial markers are printed only after their syscalls succeed, and the close forward waits
# on the program's own `gowin: present`.
# The residual risk is a flaky fail from the program tail inside the expect window, never a false pass.

vgate_name go-win "issue #1245 M53 Card 1: a Go EL0 program owns a raw ADR 0007 window on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
exec GOWIN.ELF
EOF

# CloseRequested is WIN_CLOSE (kind 8), pushed to the window's owner by the
# release path itself (kernel/src/driving_award.zig `remove_user_at`, reached
# by the privileged `dui close <n>`). The first user window of a boot is id 2
# — the terminal and the clock are the fixed windows — and the run asserts the
# program's own `gowin: open id=` line, so a drift in that id shows up as a
# failed gate rather than a silent pass.
vgate_file script2.txt <<'EOF'
dui close 2
EOF

vgate_setup_python_archive tools/gate/spec-support/go-win.pyar setup-01

# script.txt is forwarded as soon as the boot self-test settles (the default
# --script-after marker); script2.txt is HELD until the program's own
# `gowin: present` line arrives, which is what orders the close after the
# frame is on the scanout.
# The scanout must be armed before a window can be opened at all: the kernel's
# driving_award.user_open refuses (`EINVAL`) while the manager is unarmed, and
# a run without the display never reaches a window id (observed: a first cut
# of this spec without --screen failed `gowin: error open -1`). The frame at
# `gowin: present` is captured for review; the card's proof is the markers.
vgate_run 01 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-01' \
    --snapshot-after "gowin: present" \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after "gowin: present" \
    --script-expect "gowin OK" --timeout 120

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'exec: loaded GOWIN.ELF'
vgate_assert 01 serial-contains 'gowin: open id='
vgate_assert 01 serial-contains 'gowin: fill'
vgate_assert 01 serial-contains 'gowin: present'
vgate_assert 01 serial-contains 'gowin: close'
vgate_assert 01 serial-contains 'gowin OK'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'
