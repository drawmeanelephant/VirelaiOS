# live-desktop-typing.spec — keys reach a Go GUI app launched by GOSH.
#
# M78c retires the old Zig launcher. The Go shell's headless `exec` path is the
# minimal existing launcher seam for this input gate: it starts NOTE.ELF via
# sys_exec, and the focused window receives real HID strings. The manifest
# launcher and hosted-client lifecycle remain covered by live-desktop.

vgate_name live-desktop-typing "keys reach a Go GUI app launched by GOSH on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
set GOMAXPROCS=1
exec GOSH.ELF -c "exec NOTE.ELF"
EOF

vgate_file script3.txt <<'EOF'
input
dui
tasks
echo desktop-typing-sweep-done
EOF

vgate_setup_python_archive tools/gate/spec-support/live-desktop-typing.pyar setup-01

vgate_run A -- \
    --display --input --screen '$RUN_DIR/gpu-screen' \
    --script '$RUN_DIR/script.txt' \
    --input-chords 'a,b,c,d,e,ctrl-s,ctrl-f,b,return,escape' \
    --input-chords-after 'note: ready' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'note: saved ok n=5' \
    --screenshot-after 'note: saved ok n=5' \
    --script-expect 'desktop-typing-sweep-done' \
    --timeout 180

vgate_assert A serial-contains 'exec: loaded GOSH.ELF'
vgate_assert A serial-contains 'note: open id=2'
vgate_assert A serial-contains 'note: not-tab-aware (shim or WND desktop)'
vgate_assert A serial-contains 'note: ready'
# M191c (#3244): the shared appkit find overlay adopts NOTE — after the
# save (caret still at col 5 for the cursor assert below), ctrl-f docks
# the bar, 'b' scans the typed "abcde" incrementally, Return lands the
# caret on the hit, Escape closes.
vgate_assert A serial-contains 'note: find bar'
vgate_assert A serial-contains "note: find 'b' hit=1/1"
vgate_assert A serial-contains 'note: saved ok n=5'
vgate_assert A serial-contains 'note: cursor line=1 col=5 n=5'
vgate_assert A serial-contains 'input: armed=1 fifo=0/64 dropped=0 events=6'
vgate_assert A serial-contains 'dui: windows=5 focused=2'
vgate_assert A serial-absent '[EXC] parking:'

vgate_assert A snapshot-archive 'gpu-screen-after' tools/gate/spec-support/live-desktop-typing.pyar assert-A-snapshot-01
