# live-tabwm-bt.spec — browser-style tab depth behaviors end to end on real VZ.
# Boot 01 drives NOTE.ELF through the pin/freeze/quick-jump chord sequence and writes .tabs v2.
# Boot 02 reopens the same share specifically to prove v2 content restores; writing without fault
# is not sufficient evidence.
# A v2 file must be refused loudly by a v1 parser; version mismatch means no saved state.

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
