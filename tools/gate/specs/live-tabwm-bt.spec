# live-tabwm-bt.spec -- M48 BT1-BT6 (umbrella #1120) class-B gate: the
# browser-style tab depth behaviours end to end on real VZ hardware.
#
# TWO headless boots sharing the seeded host share (`vgate_share seed`):
#
#   01  `tabwm start` + `exec NOTE.ELF` + HID chords. Pins M48 markers and
#       the TWM quick-jump (`tabwm: go-summon` + `tabwm: go-scan-us=N`).
#       Ctrl+Shift+P / F persist pin+freeze into `.tabs` v2.
#   02  A second boot of TABWM + CALC against the same share. Proves the
#       v2 record's *content* (pin, freeze, title) actually restores —
#       boot 01 writing v2 without fault is not enough; the temp share used
#       to be discarded at run end.
#
# Chord sequence on 01 (after `note: open id=2`; via-virtio paces 0.25 s):
#   ctrl-shift-p, ctrl-shift-f, ctrl-shift-a, escape,
#   ctrl-shift-g, escape, ctrl-t, escape
#
# The class-A suite covers chords the runner cannot type. A v2 file is
# refused by a v1 parser (loud version mismatch → no saved state).
# M66c (#1445 retarget, #1485 retirement): the client is NOTE.ELF, the Go
# successor to the Zig notepad, and the Zig binary itself is now GONE. The
# lifecycle vocabulary is shared by design (`note:` mirrors `notepad:`), so the
# assertions below moved by prefix alone. The coverage that app alone had moved
# to GOEDIT.ELF (find/goto, the unsaved-decline contract) or GOCOMP.ELF (its
# clipboard+timer composition); the theme-token boots were retired with it.
#
# HOST PREREQUISITE: bash tools/go/build-note.sh -> .build/go/NOTE.ELF

vgate_name live-tabwm-bt "M48 BT1-BT6: rail-native pin, freeze, start surface, tab search"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
tabwm start
EOF

vgate_file script2.txt <<'EOF'
exec NOTE.ELF
EOF

vgate_file script3.txt <<'EOF'
echo rx-m48-ok
EOF

vgate_file script-02.txt <<'EOF'
tabwm start
EOF

vgate_file script2-02.txt <<'EOF'
exec NOTE.ELF
EOF

vgate_file script3-02.txt <<'EOF'
echo rx-m48-v2-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/live-tabwm-bt.pyar setup-01

vgate_run 01 -- --screen '$RUN_DIR/screen' --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2.txt' --script2-after 'tabwm: sidebar-rendered' \
    --input-chords 'ctrl-shift-p,ctrl-shift-f,ctrl-shift-a,escape,ctrl-shift-g,escape,ctrl-t,escape' \
    --input-chords-after 'note: open id=2' \
    --script3 '$RUN_DIR/script3.txt' --script3-after 'tabwm: start-surface' \
    --script-expect 'rx-m48-ok' --timeout 200

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'tabwm: starting TABWM.BIN'
vgate_assert 01 serial-contains 'tabwm: registered'
vgate_assert 01 serial-contains 'tabwm: sidebar-rendered'
vgate_assert 01 serial-contains 'note: open id=2'
# M48 markers + the TWM Go quick-jump.
vgate_assert 01 serial-contains 'tabwm: tab-pin 2 on'
vgate_assert 01 serial-contains 'tabwm: tab-freeze 2 on'
vgate_assert 01 serial-contains 'tabwm: tab-search'
# TWM: the Go quick-jump (Ctrl+Shift+G) opens on real hardware.
vgate_assert 01 serial-contains 'tabwm: go-summon'
vgate_assert 01 serial-contains 'tabwm: go-scan-us='
vgate_assert 01 serial-contains 'tabwm: start-surface'
vgate_assert 01 serial-contains 'tabwm: new-tab'
vgate_assert 01 serial-absent '\[EXC\]'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/live-tabwm-bt.pyar assert-01-python-01

vgate_run 02 -- --screen '$RUN_DIR/screen' --via-virtio \
    --script '$RUN_DIR/script-02.txt' \
    --script2 '$RUN_DIR/script2-02.txt' --script2-after 'tabwm: sidebar-rendered' \
    --script3 '$RUN_DIR/script3-02.txt' --script3-after 'tabwm: tabs-applied' \
    --script-expect 'rx-m48-v2-ok' --timeout 180

vgate_assert 02 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 02 serial-contains 'tabwm: starting TABWM.BIN'
vgate_assert 02 serial-contains 'tabwm: registered'
vgate_assert 02 serial-contains 'tabwm: tabs-restored v2'
vgate_assert 02 serial-contains 'note: open id=2'
vgate_assert 02 serial-contains 'tabwm: tabs-applied v2'
vgate_assert 02 serial-contains 'pin=1'
vgate_assert 02 serial-contains 'freeze=1'
vgate_assert 02 serial-absent '\[EXC\]'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 python-archive tools/gate/spec-support/live-tabwm-bt.pyar assert-02-python-01
