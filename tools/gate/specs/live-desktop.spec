# live-desktop.spec — desktop platform, launcher, hosted app, and input on VZ.
#
# M78c retires the old Zig launcher. GOTABWM.ELF is the shipping Go seat and
# APPS.TXT launcher; Ctrl+Space + a typed filter + Enter exercises its
# manifest read, sys_exec path, hosted-client declare, input routing, close,
# and teardown. The typed NOTE.ELF path lives in live-desktop-typing.

vgate_name live-desktop "desktop platform, Go launcher, hosted app, and input on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
set GOMAXPROCS=1
exec GOTABWM.ELF
EOF

vgate_file script2.txt <<'EOF'
dui focus 0
EOF

vgate_file script3.txt <<'EOF'
procs
syscalls
echo done-desktop-sweep
EOF

vgate_setup_python_archive tools/gate/spec-support/live-desktop.pyar setup-01

vgate_run A -- \
    --display --input --screen '$RUN_DIR/gpu-screen' --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script-after 'tasks user-el0 exited status=7' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-space,c,a,l,c,return' \
    --input-chords-after 'gotabwm: present' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'gotabwm: host done' \
    --script-expect 'done-desktop-sweep' \
    --timeout 300

vgate_assert A serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert A serial-contains 'gotabwm: registered'
vgate_assert A serial-contains 'gotabwm: present'
vgate_assert A serial-contains 'gotabwm: key'
vgate_assert A serial-contains 'gotabwm: launcher open n='
# M191b: `calc` ranks three rows — the manifest app, the GOCALC.ELF
# filename hit, and the "Search files" hand-off.
vgate_assert A serial-contains 'gotabwm: launcher filter q=calc n=3'
vgate_assert A serial-contains 'gotabwm: launcher exec GOCALC.ELF'
vgate_assert A serial-contains 'gocalc: declare accepted'
vgate_assert A serial-contains 'gocalc: present'
vgate_assert A serial-contains 'gotabwm: host close id='
vgate_assert A serial-contains 'gotabwm: host done'
vgate_assert A serial-contains '28 sys_exec calls=1'
vgate_assert A serial-contains 'done-desktop-sweep'
vgate_assert A serial-absent '[EXC] parking:'
