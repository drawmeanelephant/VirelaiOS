# go-tabapp.spec -- fleet gate for one Go tabapp client full-viewport inside
# Zig TABWM: init, declare, draw/present, resize dispatch, relayout/redraw, and
# close.
# Serial markers are printed only after their syscalls return; the close chain
# is gated on the app's own present marker and the script-only rx marker, so a
# program that never ran cannot pass.

vgate_name go-tabapp "issue #1315 M56d: a Go EL0 app full-viewport inside Zig TABWM on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
tabwm
tabwm start
EOF

vgate_file script2.txt <<'EOF'
exec GOTABAPP.ELF
EOF

# The close is driven from the harness after the app's own `gotabapp: present`
# (the stage gate), so the frame is on the scanout before the window closes.
vgate_file script3.txt <<'EOF'
dui close 2
echo rx-gotabapp-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/common.pyar stage-gotabapp-elf

vgate_run 01 -- \
    --screen '$RUN_DIR/screen' \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'gotabapp: present' \
    --script-expect 'rx-gotabapp-ok' --timeout 120

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'tabwm: starting TABWM.BIN'
vgate_assert 01 serial-contains 'tabwm: registered'
vgate_assert 01 serial-contains 'tabwm: sidebar-rendered'
vgate_assert 01 serial-contains 'exec: loaded GOTABAPP.ELF'
vgate_assert 01 serial-contains 'gotabapp: open id='
vgate_assert 01 serial-contains 'gotabapp: declare accepted'
vgate_assert 01 serial-contains 'gotabapp: draw'
vgate_assert 01 serial-contains 'gotabapp: present'
vgate_assert 01 serial-contains 'gotabapp: resize'
vgate_assert 01 serial-contains 'gotabapp: close'
vgate_assert 01 serial-contains 'gotabapp OK'
vgate_assert 01 serial-contains 'rx-gotabapp-ok'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'
