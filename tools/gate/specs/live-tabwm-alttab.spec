# live-tabwm-alttab.spec — real HID Alt-Tab/Ctrl-Tab chords through TABWM on a GPU-armed boot.
# Alt-Tab uses the kernel ALT_TAB commit seam; evidence is TABWM's additive marker, the kernel
# alt_tab counter, and the `dui` focused row, not app-side prose.
# `top: resize relayout` is deliberately not asserted: inactive declarations defer the proposal
# and the Alt-Tab path skips activate_tab, so asserting it would encode a race.
# Boot 02 only proves the runner can type Ctrl+Tab and the guest consumes it; policy parity with
# Alt+Tab remains class-A.

vgate_name live-tabwm-alttab "M42 UX r2: TABWM Alt-Tab parity (WMS6 Gate A chord -> alt_tab_next -> kernel ALT_TAB commit)"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
tabwm start
exec GOTOP.ELF
exec NOTE.ELF
EOF

vgate_setup_python_archive tools/gate/spec-support/live-tabwm-alttab.pyar setup-01

vgate_file script3.txt <<'EOF'
dui
wm
echo alttab-ok
EOF

vgate_file script3-ctrl.txt <<'EOF'
dui
wm
echo ctrl-tab-ok
EOF

# HOST PREREQUISITE (fails the gate honestly when missing):
#   bash tools/go/build-gotop.sh   ->  .build/go/GOTOP.ELF
vgate_setup_python_archive tools/gate/spec-support/live-tabwm-alttab.pyar setup-02

vgate_run 01 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script.txt' \
    --input-chords "alt-tab" --input-chords-after "note: ready" --input-chords-delay 2 \
    --script3 '$RUN_DIR/script3.txt' --script3-after "tabwm: alt-tab id=2" --script3-delay 10 \
    --script-expect "alttab-ok" --timeout 260

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'tabwm: registered'
vgate_assert 01 serial-contains 'tabwm: sidebar-rendered'
# Two tabs: TOP first (id=2, tab-aware full viewport), NOTE.ELF second
# (id=3) - the last mirror activates.
vgate_assert 01 serial-contains 'top: tab-aware (full-viewport)'
# The kernel registered the second user window as id=3 and TABWM's
# mirror synced it into tab row 1.
vgate_assert 01 serial-contains 'open: id=3 owner=3'
vgate_assert 01 serial-contains 'tabwm: tab-switch idx=1 id=3'
vgate_assert 01 serial-contains 'note: ready'
# The chord: TABWM proposed TOP (the tab before the active NOTE.ELF row)
# and the kernel applied the commit.
vgate_assert 01 serial-contains 'tabwm: alt-tab id=2'
# The kernel ALT_TAB counter moved (the monitor prints ` alt_tab=` inside
# the wm: counter line - not `wm: alt_tab=`).
vgate_assert 01 serial-contains ' alt_tab='
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/live-tabwm-alttab.pyar assert-01-python-01

vgate_run 02 -- \
    --screen '$RUN_DIR/screen-02' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script.txt' \
    --input-chords "ctrl-tab" --input-chords-after "note: ready" --input-chords-delay 2 \
    --script3 '$RUN_DIR/script3-ctrl.txt' --script3-after "note: ready" --script3-delay 10 \
    --script-expect "ctrl-tab-ok" --timeout 260

vgate_assert 02 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 02 serial-contains 'tabwm: registered'
vgate_assert 02 serial-contains 'note: ready'
vgate_assert 02 output-contains 'CHORD-SEQ: typed "ctrl-tab"'
vgate_assert 02 serial-absent '[EXC] parking:'
