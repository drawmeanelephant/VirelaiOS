# live-tabwm-close.spec — TABWM's tab-close seam end to end on a GPU-armed, virtio-input boot.
# The pointer click at scanout (158,70) targets the active tab pill close box; TABWM routes it
# to close_tab(0), then slot-65 WIN_CLOSE makes the kernel perform user_close.
# Parse the window id from this boot's `note: open id=`; it is intentionally not a literal.
# The load-bearing assertion is `tabwm: win-close id=<n> closed=1`: closed=1 proves kernel close,
# not the old hide-only fallback. `dui: windows=4` proves the registry row is gone.

vgate_name live-tabwm-close "M42 UX: TABWM tab close seam end to end (WM decision -> kernel release -> app exit)"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
tabwm start
EOF

vgate_file script2.txt <<'EOF'
exec NOTE.ELF
EOF

vgate_file script3.txt <<'EOF'
dui
procs
echo rx-close-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/live-tabwm-close.pyar setup-01

vgate_run 01 -- --screen '$RUN_DIR/screen' --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2.txt' --script2-after 'tabwm: sidebar-rendered' \
    --pointer-virtio '158,70,c' --pointer-virtio-after 'note: ready' \
    --script3 '$RUN_DIR/script3.txt' --script3-after 'note: exiting 0' \
    --script-expect 'rx-close-ok' --timeout 180

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'tabwm: starting TABWM.BIN'
vgate_assert 01 serial-contains 'tabwm: registered'
vgate_assert 01 serial-contains 'tabwm: sidebar-rendered'
vgate_assert 01 serial-contains 'note: open id='
vgate_assert 01 serial-contains 'note: tab-aware (full-viewport)'
vgate_assert 01 serial-contains 'note: resize relayout'
vgate_assert 01 serial-contains 'note: ready'
vgate_assert 01 serial-contains 'tabwm: tab-switch'
# The app received the kernel's real WIN_CLOSE event and exited cleanly.
vgate_assert 01 serial-contains 'note: win_close'
vgate_assert 01 serial-contains 'note: exiting 0'
# The kernel registry released the window: only the FOUR fixed layers
# remain (terminal + wallpaper + taskbar + dock) and no user-kind row.
vgate_assert 01 serial-contains 'dui: windows=4 focused='
vgate_assert 01 serial-absent 'dui: windows=5'
vgate_assert 01 serial-absent ' user rect='
vgate_assert 01 serial-absent '[EXC] parking:'

# The new close seam, against the id THIS boot's app reported: the WM decision
# (closed=1) has to name the same window the app opened, and a literal id would
# stop testing that as soon as the Go app's window census changed.
vgate_assert 01 python-archive tools/gate/spec-support/live-tabwm-close.pyar assert-01-python-01
