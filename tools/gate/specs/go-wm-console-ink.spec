# M71b/M91c: the default seat owns uncovered pixels AND every completed present.
# Run 01 retains the console-ink pixel probe. Run 02 records every transfer/
# flush boundary and lossless guest scanout during 60 seconds of pointer,
# typing, launcher and focus fixtures. Still screenshots are not flash evidence.
# The exact M91-PRESENTATION.TRACE fixture opts in to guest-only capture.
# No host desktop capture, native-input disabling, cadence changes or sleeps.
# Prerequisites: build-gotabwm.sh and build-gosh.sh (source-fresh GOSH).

vgate_name go-wm-console-ink "M71b (#1561): a seated scanout carries the seat's chrome, not kernel console ink"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_setup_python_archive tools/gate/spec-support/go-wm-console-ink.pyar setup-01

# Run 01 hosts only the default seat's own first-boot GOSH, with no extra exec.
# Wait for the first completed seat present, not GOSH's pre-paint
# prompt. Make the KERNEL print through the tee while scanout belongs to the
# seat. The script-owned marker ends the run and triggers the capture.
vgate_file script2.txt <<'EOF'
tasks
echo rx-console-ink-probe
EOF

vgate_run 01 -- \
    --screen '$RUN_DIR/screen' \
    --script '$RUN_DIR/script2.txt' \
    --script-after 'gosh: prompt' \
    --script-expect 'rx-console-ink-probe' \
    --screenshot-after 'rx-console-ink-probe' --timeout 240

# The precondition: the seat really is up and owning the scanout.
vgate_assert 01 serial-contains 'wm: autostart gotabwm'
vgate_assert 01 serial-contains 'gotabwm: registered'
vgate_assert 01 serial-contains 'gotabwm: scanout'
vgate_assert 01 serial-contains 'gotabwm: draw'
vgate_assert 01 serial-contains 'gotabwm: present'
# A tab is hosted, with the seat's rail and reserved bottom chrome.
vgate_assert 01 serial-contains 'gotabwm: first-boot workspace'
vgate_assert 01 serial-contains 'gotabwm: tab open id='
vgate_assert 01 serial-contains 'gosh: prompt'
vgate_assert 01 python-archive tools/gate/spec-support/go-wm-console-ink.pyar assert-01-python-01
# The kernel printed its OWN console output while the seat owned the scanout:
# the per-task advances report comes from the monitor, i.e. through the tee.
vgate_assert 01 serial-contains 'tasks '
vgate_assert 01 serial-contains 'advances='
vgate_assert 01 serial-contains 'rx-console-ink-probe'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'owner=shim seat=1'
vgate_assert 01 serial-absent 'captured=0'
vgate_assert 01 serial-absent 'm91: trace ERROR'

# The measurement, asserted.  The capture is a 2x-scaled window capture, so
# the scanout's own edge is not the window's edge: sample the interior only
# (a 12-pixel margin) and ignore the capture's own border.
vgate_assert 01 snapshot-archive 'screen-after' tools/gate/spec-support/go-wm-console-ink.pyar assert-01-snapshot-01

# Run 02 restores run 01's single-tab session and explicitly starts one GOSH.
vgate_file script.txt <<'EOF'
exec GOSH.ELF
EOF

vgate_file presentation-end.txt <<'EOF'
tasks
wm
echo m91-fixture-done
EOF

vgate_run 02 -- --screen '$RUN_DIR/presentation' --input --via-virtio \
    --script '$RUN_DIR/script.txt' --script-after 'gotabwm: holding seat' \
    --pointer-virtio '180,180;340,180;500,180;660,180;820,180;180,360;340,360;500,360;272,702,d;272,702,u;800,400;960,10;800,650;270,115;400,400;800,400;960,10;180,180;340,360;500,180;660,360;820,180;180,360;340,180;500,360' \
    --pointer-virtio-after 'gosh: prompt' \
    --input-chords 'm,9,1,ctrl-space,escape,alt-tab' --input-chords-after 'gosh: prompt' \
    --script2 '$RUN_DIR/presentation-end.txt' --script2-after 'gosh: prompt' --script2-delay 60 \
    --script-expect m91-fixture-done --timeout 240

vgate_assert 02 serial-contains 'gotabwm: present'
vgate_assert 02 serial-contains 'gotabwm: session load n=1 mode=restore'
vgate_assert 02 serial-contains 'gotabwm: launcher open n='
vgate_assert 02 serial-contains 'gotabwm: launcher restore id='
vgate_assert 02 serial-contains 'gotabwm: launcher dismiss'
vgate_assert 02 serial-contains 'm91-fixture-done'
vgate_assert 02 serial-absent 'owner=shim seat=1'
vgate_assert 02 serial-absent 'captured=0'
vgate_assert 02 serial-absent 'm91: trace ERROR'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 python-archive tools/gate/spec-support/go-wm-console-ink.pyar assert-02-python-01
