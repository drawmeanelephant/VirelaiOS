# go-wm-hid.spec -- GOTABWM HID capstone: rail focus/reorder, launcher, tab chords, shortcut registry, dead keys, launcher verbs, chord dispatch and undo routing.
# The seat is exec'd explicitly on a wm=none share; several legs are seat-only or use fewer clients because three or more Go runtimes hit the task-pool wall.
# Reopen and duplicate are separate boots because cv-input chords use fixed pacing and ignore --input-chords-delay; in one batch duplicate lands before the re-exec'd clone declares and honestly no-ops.
# Undo surfaces are one boot each because the seat's WM_KEY mirror lags app KEY_DOWN delivery; a focus switch inside a chord batch can send the tail to the old focus.
# Rail coordinates are cell centers on a 1280-wide two-cell strip: tab 0 is (320,10), tab 1 is (960,10); Zig's left-rail coordinate is the wrong target.
# Input waits must anchor on the seat event being exercised (`rail-click`, focus, dirty or close), not an earlier app-ready marker.
# Run 02's SESSION.TABS is cleared before the auto-close boots because a restore sets stripDone and skips the choreography under test.
# Launcher catalog negatives are controls against resurrecting retired Zig binaries through APPS.TXT; the Go replacements must be offered instead.
# The chord-conflict fixture is a refusal exercise only: the seat must print the named conflict and continue with the untouched shipped table.
# exec-order is assert-proven: each boot ends on a script-only marker gated by guest output from the seat or hosted app.

vgate_name go-wm-hid "issues #1419–#1423 M63a-e + #1563 M71d + #1717 M79f: GOTABWM type-in, HID drag, BT1, ctrl-tab/ctrl-digit on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_setup_python_archive tools/gate/spec-support/go-wm-hid.pyar setup-01

vgate_file script.txt <<'EOF'
set GOMAXPROCS=1
vf rm SESSION.TABS
# Runs 11-15 are live-seat boots and remove the fixture; the demo legs
# below them (17/20/22) restore the trigger their scripts were written for.
vf open GOTABWM.DEMO
wm
exec GOTABWM.ELF
EOF

vgate_file script2.txt <<'EOF'
dui focus 0
echo m87-seat-flush-before
dui
# The rail orders cells by tab-open (declare) order and the clicks below
# hit cell 0, so GOEDIT must declare before GOTERM execs. `fg` after a
# backgrounded exec is the bounded-wait idiom (live-jobs.spec): it parks
# ~5 timer ticks while GOEDIT boots and declares, then reports the job
# still running — serializing the two execs without a sleep builtin.
exec GOEDIT.ELF &
fg
exec GOTERM.ELF
echo m87-seat-flush-after
dui
EOF

vgate_file script3.txt <<'EOF'
wm
dui
echo rx-gotabwm-hid-ok
EOF

vgate_file script3-drag.txt <<'EOF'
wm
dui
echo rx-gotabwm-hid-drag-ok
EOF

vgate_file script-vsock.txt <<'EOF'
set GOMAXPROCS=1
vf rm SESSION.TABS
vf open GOTABWM.DEMO
vsock input
wm
exec GOTABWM.ELF
EOF

# This spec's runs drive it -- run 04's reopen chord fires ON the single-tab auto-close, run
# 05's duplicate chord on the tab-open marker -- so the trigger is seeded like any other share
# fixture; a daily session never stages it and gets the live seat (go-wm-seat run 05 proves that
# path end to end).
vgate_setup_python_archive tools/gate/spec-support/common.pyar seed-gotabwm-demo

vgate_setup_python_archive tools/gate/spec-support/go-wm-hid.pyar setup-03

vgate_run 01 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'gotabwm: win focus' \
    --pointer-virtio '320,10,c' \
    --pointer-virtio-after 'gotabwm: rail n=2' \
    --input-string 'XYZ' \
    --input-string-after 'gotabwm: rail-click id=' \
    --input-chords 'ctrl-s,ctrl-shift-n,alt-tab' \
    --input-chords-after 'goedit: dirty' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'wm: unregistered, shim resumed' \
    --script-expect 'rx-gotabwm-hid-ok' --timeout 300

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 01 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 01 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 01 serial-contains 'gotabwm: registered'
vgate_assert 01 serial-contains 'gotabwm: rail'
vgate_assert 01 serial-contains 'gotabwm: rail n=2'
vgate_assert 01 serial-contains 'gotabwm: ptr'
vgate_assert 01 serial-contains 'gotabwm: rail-click id='
vgate_assert 01 serial-contains 'goedit: present'
vgate_assert 01 serial-contains 'goterm: attached'
vgate_assert 01 serial-contains 'gotabwm: key'
vgate_assert 01 serial-contains 'goedit: dirty'
vgate_assert 01 serial-contains 'goedit: saved /host/EDIT/SEED.TXT n=13'
vgate_assert 01 serial-contains 'gotabwm: pin id='
vgate_assert 01 serial-contains 'gotabwm: alt-tab id='
vgate_assert 01 serial-contains 'gotabwm: close'
vgate_assert 01 serial-contains 'gotabwm OK'
vgate_assert 01 serial-contains 'wm: unregistered, shim resumed'
vgate_assert 01 serial-contains 'rx-gotabwm-hid-ok'
vgate_assert 01 serial-absent 'goterm: line '
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'
vgate_assert 01 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-01-python-01
vgate_assert 01 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-01-python-02

vgate_run 02 -- \
    --screen '$RUN_DIR/screen-02' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'gotabwm: win focus' \
    --pointer-virtio '320,10,d;960,10,u' \
    --pointer-virtio-after 'gotabwm: rail n=2' \
    --script3 '$RUN_DIR/script3-drag.txt' \
    --script3-after 'wm: unregistered, shim resumed' \
    --script-expect 'rx-gotabwm-hid-drag-ok' --timeout 300

vgate_assert 02 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 02 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 02 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 02 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 02 serial-contains 'gotabwm: registered'
vgate_assert 02 serial-contains 'gotabwm: rail n=2'
vgate_assert 02 serial-contains 'gotabwm: ptr'
vgate_assert 02 serial-contains 'gotabwm: rail-click id='
vgate_assert 02 serial-contains 'gotabwm: reorder 0->1'
vgate_assert 02 serial-contains 'gotabwm: close'
vgate_assert 02 serial-contains 'gotabwm OK'
vgate_assert 02 serial-contains 'wm: unregistered, shim resumed'
vgate_assert 02 serial-contains 'rx-gotabwm-hid-drag-ok'
vgate_assert 02 serial-absent 'goterm: line '
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'
vgate_assert 02 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-02-python-01

vgate_file script2-launch.txt <<'EOF'
dui focus 0
EOF

vgate_file script3-launch.txt <<'EOF'
wm
dui
echo rx-gotabwm-launch-ok
EOF

vgate_run 03 -- \
    --screen '$RUN_DIR/screen-03' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2-launch.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-space,c,a,l,c,return' \
    --input-chords-after 'gotabwm: present' \
    --script3 '$RUN_DIR/script3-launch.txt' \
    --script3-after 'wm: unregistered, shim resumed' \
    --script-expect 'rx-gotabwm-launch-ok' --timeout 300

vgate_assert 03 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 03 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 03 serial-contains 'gotabwm: registered'
vgate_assert 03 serial-contains 'gotabwm: tokens theme=dark bg=0x182026 surface=0x222d35 border=0x334155 accent=0x3b82f6'
vgate_assert 03 serial-contains 'gotabwm: present'
vgate_assert 03 serial-contains 'gotabwm: launcher emblem qoi 256x256'
vgate_assert 03 serial-contains 'gotabwm: launcher open n='
vgate_assert 03 serial-contains ' icons=31'
vgate_assert 03 serial-contains 'gotabwm: launcher icons n='
vgate_assert 03 serial-contains 'gotabwm: launcher filter q=calc n='
vgate_assert 03 serial-contains 'gotabwm: launcher exec GOCALC.ELF'
vgate_assert 03 serial-contains 'gotabwm: launcher dismiss'
vgate_assert 03 serial-contains 'gocalc: declare accepted'
vgate_assert 03 serial-contains 'gotabwm: rail icons n='
vgate_assert 03 serial-contains 'gotabwm: close'
vgate_assert 03 serial-contains 'gotabwm OK'
vgate_assert 03 serial-contains 'wm: unregistered, shim resumed'
vgate_assert 03 serial-contains 'rx-gotabwm-launch-ok'
vgate_assert 03 serial-absent 'NOTEPAD.ELF'
vgate_assert 03 serial-absent 'CALC.BIN'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'
vgate_assert 03 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-03-python-01

vgate_file script-bt1.txt <<'EOF'
set GOMAXPROCS=1
vf rm SESSION.TABS
vf open GOTABWM.DEMO
wm
exec GOTABWM.ELF
EOF

vgate_file script2-bt1.txt <<'EOF'
dui focus 0
exec GOCALC.ELF
EOF

vgate_file script3-bt1.txt <<'EOF'
wm
dui
echo rx-gotabwm-bt1-ok
EOF

vgate_run 04 -- \
    --screen '$RUN_DIR/screen-04' \
    --via-virtio \
    --script '$RUN_DIR/script-bt1.txt' \
    --script2 '$RUN_DIR/script2-bt1.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-shift-t' \
    --input-chords-after 'gotabwm: tab close id=' \
    --script3 '$RUN_DIR/script3-bt1.txt' \
    --script3-after 'wm: unregistered, shim resumed' \
    --script-expect 'rx-gotabwm-bt1-ok' --timeout 300

vgate_assert 04 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 04 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 04 serial-contains 'gotabwm: registered'
vgate_assert 04 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 04 serial-contains 'gotabwm: tab open id='
vgate_assert 04 serial-contains 'gotabwm: reopen GOCALC.ELF'
vgate_assert 04 serial-absent 'gotabwm: reopen missing '
vgate_assert 04 serial-contains 'gotabwm: close'
vgate_assert 04 serial-contains 'gotabwm OK'
vgate_assert 04 serial-contains 'wm: unregistered, shim resumed'
vgate_assert 04 serial-contains 'rx-gotabwm-bt1-ok'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'
vgate_assert 04 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-04-python-01

# Same boot shape, one client.
vgate_file script3-bt1-dup.txt <<'EOF'
wm
dui
echo rx-gotabwm-bt1-dup-ok
EOF

vgate_run 05 -- \
    --screen '$RUN_DIR/screen-05' \
    --via-virtio \
    --script '$RUN_DIR/script-bt1.txt' \
    --script2 '$RUN_DIR/script2-bt1.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-shift-d' \
    --input-chords-after 'gotabwm: tab open id=' \
    --script3 '$RUN_DIR/script3-bt1-dup.txt' \
    --script3-after 'wm: unregistered, shim resumed' \
    --script-expect 'rx-gotabwm-bt1-dup-ok' --timeout 300

vgate_assert 05 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 05 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 05 serial-contains 'gotabwm: registered'
vgate_assert 05 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 05 serial-contains 'gotabwm: tab open id='
vgate_assert 05 serial-contains 'gotabwm: duplicate GOCALC.ELF'
vgate_assert 05 serial-absent 'gotabwm: duplicate missing '
vgate_assert 05 serial-contains 'gotabwm: rail n=2 focus='
vgate_assert 05 serial-contains 'gotabwm: close'
vgate_assert 05 serial-contains 'gotabwm OK'
vgate_assert 05 serial-contains 'wm: unregistered, shim resumed'
vgate_assert 05 serial-contains 'rx-gotabwm-bt1-dup-ok'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'
vgate_assert 05 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-05-python-01

# Same boot shape as run 01 (two clients: GOEDIT + GOTERM).
vgate_file script-m79b.txt <<'EOF'
set GOMAXPROCS=1
vf rm SESSION.TABS
wm
exec GOTABWM.ELF
EOF

vgate_run 06 -- \
    --screen '$RUN_DIR/screen-06' \
    --via-virtio \
    --script '$RUN_DIR/script-m79b.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'gotabwm: win focus' \
    --pointer-virtio '320,10;632,10,d;632,10,u' \
    --pointer-virtio-after 'gotabwm: rail n=2' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'wm: unregistered, shim resumed' \
    --script-expect 'rx-gotabwm-hid-ok' --timeout 300

vgate_assert 06 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 06 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 06 serial-contains 'gotabwm: registered'
vgate_assert 06 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 06 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 06 serial-contains 'gotabwm: rail n=2'
vgate_assert 06 serial-contains 'gotabwm: rail-hover id='
vgate_assert 06 serial-contains 'gotabwm: tab close id='
vgate_assert 06 serial-contains 'gotabwm: rail n=1'
vgate_assert 06 serial-absent 'gotabwm: rail-click id='
vgate_assert 06 serial-contains 'gotabwm: close'
vgate_assert 06 serial-contains 'gotabwm OK'
vgate_assert 06 serial-contains 'wm: unregistered, shim resumed'
vgate_assert 06 serial-contains 'rx-gotabwm-hid-ok'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 serial-absent 'exited status=139'
vgate_assert 06 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-06-python-01

# The last declared client (GOCALC) owns focus on arrival, so Ctrl+Tab must wrap to rail cell 1
# (GOEDIT) and Ctrl+2 must then focus cell 2 (GOTERM).
vgate_file script-m79f.txt <<'EOF'
set GOMAXPROCS=1
vf rm SESSION.TABS
vf open GOTABWM.DEMO
wm
exec GOTABWM.ELF
EOF

vgate_file script2-m79f.txt <<'EOF'
dui focus 0
exec GOEDIT.ELF
exec GOTERM.ELF
exec GOCALC.ELF
EOF

vgate_run 07 -- \
    --screen '$RUN_DIR/screen-07' \
    --via-virtio \
    --script '$RUN_DIR/script-m79f.txt' \
    --script2 '$RUN_DIR/script2-m79f.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-tab,ctrl-2' \
    --input-chords-after 'gotabwm: rail n=3' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'wm: unregistered, shim resumed' \
    --script-expect 'rx-gotabwm-hid-ok' --timeout 420

vgate_assert 07 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 07 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 07 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 07 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 07 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 07 serial-contains 'gotabwm: registered'
vgate_assert 07 serial-contains 'gotabwm: rail n=3'
vgate_assert 07 serial-contains 'gotabwm: alt-tab id='
vgate_assert 07 serial-contains 'gotabwm: close'
vgate_assert 07 serial-contains 'gotabwm OK'
vgate_assert 07 serial-contains 'wm: unregistered, shim resumed'
vgate_assert 07 serial-contains 'rx-gotabwm-hid-ok'
vgate_assert 07 serial-absent '[EXC] parking:'
vgate_assert 07 serial-absent 'exited status=139'
vgate_assert 07 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-07-python-01

vgate_file script-m82c.txt <<'EOF'
set GOMAXPROCS=1
write GOTABWM.CHORDCONFLICT conflict
wm
exec GOTABWM.ELF
EOF

vgate_file script2-m82c.txt <<'EOF'
dui focus 0
exec GOSET.ELF
EOF

vgate_file script3-m82c.txt <<'EOF'
wm
dui
echo rx-gotabwm-chords-ok
EOF

vgate_run 08 -- \
    --screen '$RUN_DIR/screen-08' \
    --via-virtio \
    --script '$RUN_DIR/script-m82c.txt' \
    --script2 '$RUN_DIR/script2-m82c.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-shift-h' \
    --input-chords-after 'goset: ready ' \
    --script3 '$RUN_DIR/script3-m82c.txt' \
    --script3-after 'wm: unregistered, shim resumed' \
    --script-expect 'rx-gotabwm-chords-ok' --timeout 300

vgate_assert 08 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 08 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 08 serial-contains 'gotabwm: registered'
vgate_assert 08 serial-contains 'gotabwm: chords refused chord conflict: ctrl+shift+p at seat owned by seat and FIXTURE.ELF'
# The loud failure (the checker accepting the fixture) must never print.
vgate_assert 08 serial-absent 'gotabwm: chords fixture accepted'
vgate_assert 08 serial-contains 'gotabwm: chord ctrl+shift+k owner=kernel scope=kernel-terminal'
vgate_assert 08 serial-contains 'gotabwm: chord ctrl+shift+p owner=seat scope=seat'
vgate_assert 08 serial-contains 'gotabwm: chord ctrl+s owner=GOEDIT.ELF scope=app/GOEDIT.ELF'
vgate_assert 08 serial-contains 'gotabwm: chord ctrl+shift+s owner=seat scope=seat'
vgate_assert 08 serial-contains 'gotabwm: chord ctrl+shift+h owner=GOSET.ELF scope=app/GOSET.ELF'
vgate_assert 08 serial-contains 'gotabwm: chord ctrl+shift+alt+left owner=seat scope=seat'
vgate_assert 08 serial-contains 'gotabwm: chord ctrl+shift+alt+right owner=seat scope=seat'
vgate_assert 08 serial-contains 'gotabwm: chord ctrl+shift+alt+up owner=seat scope=seat'
vgate_assert 08 serial-contains 'gotabwm: chord ctrl+shift+alt+down owner=seat scope=seat'
vgate_assert 08 serial-contains 'gotabwm: chord ctrl+shift+alt+pageup owner=seat scope=seat'
vgate_assert 08 serial-contains 'gotabwm: chord ctrl+shift+alt+pagedown owner=seat scope=seat'
vgate_assert 08 serial-contains 'gotabwm: seat-taken'
vgate_assert 08 serial-contains 'dogfood: seat'
vgate_assert 08 serial-contains 'exec: loaded GOSET.ELF'
vgate_assert 08 serial-contains 'goset: open id='
vgate_assert 08 serial-contains 'goset: shortcuts n='
vgate_assert 08 serial-contains 'gotabwm: close'
vgate_assert 08 serial-contains 'gotabwm OK'
vgate_assert 08 serial-contains 'wm: unregistered, shim resumed'
vgate_assert 08 serial-contains 'rx-gotabwm-chords-ok'
vgate_assert 08 serial-absent '[EXC] parking:'
vgate_assert 08 serial-absent 'exited status=139'
vgate_assert 08 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-08-python-01

vgate_file script-m83d2.txt <<'EOF'
set GOMAXPROCS=1
vf rm SESSION.TABS
settings set keyboard_layout de
wm
exec GOTABWM.ELF
EOF

vgate_run 09 -- \
    --screen '$RUN_DIR/screen-09' \
    --via-virtio \
    --script '$RUN_DIR/script-m83d2.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'gotabwm: win focus' \
    --pointer-virtio '320,10,c' \
    --pointer-virtio-after 'gotabwm: rail n=2' \
    --input-chords 'y,z,Y,;,ctrl-s' \
    --input-chords-after 'gotabwm: rail-click id=' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'wm: unregistered, shim resumed' \
    --script-expect 'rx-gotabwm-hid-ok' --timeout 300

vgate_assert 09 serial-contains 'settings: keyboard_layout=de (persisted)'
vgate_assert 09 serial-contains 'gotabwm: rail n=2'
vgate_assert 09 serial-contains 'gotabwm: rail-click id='
vgate_assert 09 serial-contains 'goedit: dirty'
vgate_assert 09 serial-contains 'goedit: saved /host/EDIT/SEED.TXT'
vgate_assert 09 serial-contains 'rx-gotabwm-hid-ok'
vgate_assert 09 serial-absent '[EXC] parking:'
vgate_assert 09 serial-absent 'exited status=139'
vgate_assert 09 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-09-python-01

# Same boot as run 09.
vgate_run 10 -- \
    --screen '$RUN_DIR/screen-10' \
    --via-virtio \
    --script '$RUN_DIR/script-m83d2.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'gotabwm: win focus' \
    --pointer-virtio '320,10,c' \
    --pointer-virtio-after 'gotabwm: rail n=2' \
    --input-chords '=,e,`,o,=,x,=,space,ctrl-s' \
    --input-chords-after 'gotabwm: rail-click id=' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'wm: unregistered, shim resumed' \
    --script-expect 'rx-gotabwm-hid-ok' --timeout 300

vgate_assert 10 serial-contains 'settings: keyboard_layout=de (persisted)'
vgate_assert 10 serial-contains 'goedit: layout de'
vgate_assert 10 serial-contains 'gotabwm: rail-click id='
vgate_assert 10 serial-count 'goedit: stage acute' 3
vgate_assert 10 serial-contains 'goedit: stage circumflex'
vgate_assert 10 serial-contains 'goedit: dirty'
vgate_assert 10 serial-contains 'goedit: saved /host/EDIT/SEED.TXT'
vgate_assert 10 serial-contains 'rx-gotabwm-hid-ok'
vgate_assert 10 serial-absent '[EXC] parking:'
vgate_assert 10 serial-absent 'exited status=139'
vgate_assert 10 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-10-python-01

vgate_file script-m87.txt <<'EOF'
set GOMAXPROCS=1
vf rm SESSION.TABS
vf rm GOTABWM.DEMO
vf rm GOTABWM.CHORDCONFLICT
settings set keyboard_layout us
wm
exec GOTABWM.ELF
EOF

vgate_file script2-m87-edit.txt <<'EOF'
dui focus 0
exec GOEDIT.ELF /host/EDIT/M87.TXT
EOF

vgate_file script2-m87-shell.txt <<'EOF'
dui focus 0
exec GOSH.ELF
EOF

vgate_file script3-m87.txt <<'EOF'
dui
echo rx-gotabwm-menu-ok
EOF

vgate_file menu-glyphs.py <<'PY'
import os, pathlib, struct, sys, zlib
raw = open(sys.argv[1], "rb").read()
W, H = 1280, 720
if len(raw) != W * H * 4:
    sys.exit("missing full guest scanout")
glyphs = [
    ("prompt W", 8, 88, [0x63, 0x63, 0x63, 0x6b, 0x7f, 0x77, 0x63, 0]),
    ("64-bit Calc 6", 32, 146, [0x1c, 0x06, 3, 0x1f, 0x33, 0x33, 0x1e, 0]),
    ("Terminal T", 32, 242, [0x3f, 0x2d, 0x0c, 0x0c, 0x0c, 0x0c, 0x1e, 0]),
]
for name, x, y, rows in glyphs:
    def pixel(dx, dy):
        p = ((y + dy) * W + x + dx) * 4
        return raw[p:p+3]
    # Ordinary windows have the existing kernel fade-in. The first
    # presented frame may be dimmed, but must contain the SAME exact
    # foreground/background glyph mask, with visible contrast.
    background = pixel(7, 7)
    first = next((dx, dy) for dy, bits in enumerate(rows)
                 for dx in range(8) if bits & (1 << dx))
    ink = pixel(*first)
    if min(abs(a-b) for a, b in zip(ink, background)) < 32:
        sys.exit("%s glyph has no readable contrast" % name)
    for dy, bits in enumerate(rows):
        for dx in range(8):
            want = ink if bits & (1 << dx) else background
            if pixel(dx, dy) != want:
                sys.exit("%s glyph mismatch at %d,%d" % (name, dx, dy))
# The emblem slot (centred in the strip's header) must hold the mascot
# raster, not the bordered "SB" fallback: a flat box has a handful of
# colours, the real raster has dozens. Fade-in dimming shifts every colour
# together, so distinctness survives it.
seen = set()
for dy in range(16, 80):
    for dx in range(99, 163):
        seen.add(raw[(dy * W + dx) * 4: (dy * W + dx) * 4 + 3])
if len(seen) < 12:
    sys.exit("emblem slot holds %d colours, not the mascot raster" % len(seen))
def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
rows = bytearray()
for y in range(H):
    rows.append(0)
    for x in range(W):
        p = (y * W + x) * 4
        rows.extend((raw[p+2], raw[p+1], raw[p]))
png = b"\x89PNG\r\n\x1a\n"
png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
png += chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")
out = "artifacts/go-wm-hid-menu-%s%s.png" % (
    pathlib.Path(sys.argv[1]).name.split("-")[1], os.environ.get("VIRELAI_GATE_SUFFIX", ""))
open(out, "wb").write(png)
print("guest strip glyph masks + emblem raster match; saved " + out)
PY

vgate_run 11 -- \
    --screen '$RUN_DIR/screen-11' --via-virtio --cvc-snap \
    --snapshot-after 'gotabwm: launcher presented' \
    --snapshot-out '$RUN_DIR/menu-11' \
    --script '$RUN_DIR/script-m87.txt' \
    --script2 '$RUN_DIR/script2-m87-edit.txt' \
    --script2-after 'gotabwm: win focus' \
    --pointer-virtio '272,702,d;272,702,u;132,50,d;800,650;800,650,u;20,150,d;960,10;800,400,u' \
    --pointer-virtio-after 'goedit: present' \
    --script3 '$RUN_DIR/script3-m87.txt' \
    --script3-after 'gocalc: declare accepted' --script3-delay 8 \
    --script-expect 'rx-gotabwm-menu-ok' --timeout 300
vgate_assert 11 serial-contains 'gotabwm: mode live'
vgate_assert 11 serial-contains 'goedit: declare accepted'
vgate_assert 11 serial-contains 'gotabwm: launcher focus sink='
vgate_assert 11 serial-contains 'gotabwm: launcher presented'
vgate_assert 11 serial-exact 'gotabwm: launcher exec GOCALC.ELF' 1
vgate_assert 11 serial-contains 'gocalc: declare accepted'
vgate_assert 11 serial-absent 'gotabwm: launcher missing '
vgate_assert 11 serial-absent 'gotabwm: reorder '
vgate_assert 11 serial-absent 'dui: term sel '
vgate_assert 11 serial-absent '[EXC] parking:'
vgate_assert 11 serial-absent 'exited status=139'
vgate_assert 11 snapshot-archive 'menu-11-*.raw' tools/gate/spec-support/go-wm-hid.pyar assert-11-snapshot-01
vgate_assert 11 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-11-python-01

# The launched app must attach a tty, present its prompt, and run a command with an actual
# successful shell status.
vgate_run 12 -- \
    --screen '$RUN_DIR/screen-12' --via-virtio --cvc-snap \
    --snapshot-after 'gotabwm: launcher presented' \
    --snapshot-out '$RUN_DIR/menu-12' \
    --script '$RUN_DIR/script-m87.txt' \
    --script2 '$RUN_DIR/script2-m87-shell.txt' \
    --script2-after 'gotabwm: win focus' \
    --pointer-virtio '272,702,d;272,702,u;20,246,d;960,10;800,400,u' \
    --pointer-virtio-after 'gosh: declare accepted' \
    --input-string $'echo m87-terminal\n' \
    --input-string-after 'goterm: prompt' \
    --script3 '$RUN_DIR/script3-m87.txt' \
    --script3-after 'goterm: done status=0' --script3-delay 8 \
    --script-expect 'rx-gotabwm-menu-ok' --timeout 300
vgate_assert 12 serial-contains 'gotabwm: mode live'
vgate_assert 12 serial-contains 'gotabwm: launcher focus sink='
vgate_assert 12 serial-contains 'gotabwm: launcher presented'
vgate_assert 12 serial-exact 'gotabwm: launcher exec GOTERM.ELF' 1
vgate_assert 12 serial-contains 'goterm: declare accepted'
vgate_assert 12 serial-contains 'goterm: attached'
vgate_assert 12 serial-contains 'goterm: prompt'
vgate_assert 12 serial-contains 'goterm: line echo m87-terminal'
vgate_assert 12 serial-contains 'goterm: done status=0'
vgate_assert 12 serial-absent 'dui: term sel '
vgate_assert 12 serial-absent 'gotabwm: reorder '
vgate_assert 12 serial-absent '[EXC] parking:'
vgate_assert 12 serial-absent 'exited status=139'
vgate_assert 12 snapshot-archive 'menu-12-*.raw' tools/gate/spec-support/go-wm-hid.pyar assert-11-snapshot-01
vgate_assert 12 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-12-python-01

# The dual-path negative: pointer-open while GOEDIT owns focus, filter with ordinary HID keys,
# header press (no exec), outside press (no underlying click), restore the old editor and SAVE
# it.
vgate_run 13 -- \
    --screen '$RUN_DIR/screen-13' --via-virtio \
    --script '$RUN_DIR/script-m87.txt' \
    --script2 '$RUN_DIR/script2-m87-edit.txt' \
    --script2-after 'gotabwm: win focus' \
    --pointer-virtio '272,702,d;272,702,u;132,50,d;132,50,u;800,650,d;960,10;800,400,u' \
    --pointer-virtio-after 'goedit: present' \
    --input-string 'calc' --input-string-after 'gotabwm: launcher open n=' \
    --input-chords 'ctrl-s' --input-chords-after 'gotabwm: launcher restore id=' \
    --script3 '$RUN_DIR/script3-m87.txt' \
    --script3-after 'goedit: saved /host/EDIT/M87.TXT n=10' --script3-delay 8 \
    --script-expect 'rx-gotabwm-menu-ok' --timeout 300
vgate_assert 13 serial-contains 'gotabwm: launcher focus sink='
vgate_assert 13 serial-contains 'gotabwm: launcher filter q=calc n=3'
vgate_assert 13 serial-contains 'gotabwm: launcher restore id='
vgate_assert 13 serial-contains 'goedit: saved /host/EDIT/M87.TXT n=10'
vgate_assert 13 share-equals EDIT/M87.TXT $'seed-line\n'
vgate_assert 13 serial-absent 'goedit: dirty'
vgate_assert 13 serial-absent 'gotabwm: launcher exec '
vgate_assert 13 serial-absent 'gotabwm: rail-click id='
vgate_assert 13 serial-absent 'gotabwm: reorder '
vgate_assert 13 serial-absent 'dui: term sel '
vgate_assert 13 serial-absent '[EXC] parking:'
vgate_assert 13 serial-absent 'exited status=139'
vgate_assert 13 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-13-python-01

vgate_run 14 -- \
    --screen '$RUN_DIR/screen-14' --via-virtio \
    --script '$RUN_DIR/script-m87.txt' \
    --script2 '$RUN_DIR/script2-m87-edit.txt' \
    --script2-after 'gotabwm: win focus' \
    --pointer-virtio '272,702,d;272,702,u' \
    --pointer-virtio-after 'goedit: present' \
    --input-string 'calc' --input-string-after 'gotabwm: launcher open n=' \
    --input-chords 'escape,escape' \
    --input-chords-after 'gotabwm: launcher filter q=calc n=3' \
    --script-expect 'gotabwm: launcher restore id=' --script-expect-tail 4 --timeout 120
vgate_assert 14 serial-contains 'gotabwm: launcher filter q= n='
vgate_assert 14 serial-contains 'gotabwm: launcher restore id='
vgate_assert 14 serial-contains 'gotabwm: launcher dismiss'
vgate_assert 14 share-equals EDIT/M87.TXT $'seed-line\n'
vgate_assert 14 serial-absent 'goedit: dirty'
vgate_assert 14 serial-absent 'gotabwm: launcher exec '
vgate_assert 14 serial-absent 'dui: term sel '
vgate_assert 14 serial-absent '[EXC] parking:'
vgate_assert 14 serial-absent 'exited status=139'
vgate_assert 14 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-14-python-01

# Both it and the non-app fallback seat must remain visible and refuse clicks; padding is not a
# row.
vgate_file script-m91-unavailable.txt <<'EOF'
dui
echo rx-m91-unavailable-ok
EOF
vgate_run 15 -- \
    --screen '$RUN_DIR/screen-15' --via-virtio --cvc-snap \
    --snapshot-after 'gotabwm: launcher presented' \
    --snapshot-out '$RUN_DIR/menu-15' \
    --script '$RUN_DIR/script-m87.txt' \
    --script2 '$RUN_DIR/script2-m87-edit.txt' \
    --script2-after 'gotabwm: win focus' \
    --pointer-virtio '272,702,d;272,702,u;2,150,d;2,150,u;20,175,d;20,175,u;20,460,d;20,460,u;800,650,d;800,650,u' \
    --pointer-virtio-after 'goedit: present' \
    --script3 '$RUN_DIR/script-m91-unavailable.txt' \
    --script3-after 'gotabwm: launcher restore id=' \
    --script-expect 'rx-m91-unavailable-ok' --timeout 150
vgate_assert 15 serial-absent 'gotabwm: launcher exec '
vgate_assert 15 serial-absent 'goedit: dirty'
vgate_assert 15 share-equals EDIT/M87.TXT $'seed-line\n'
vgate_assert 15 serial-absent 'dui: term sel '
vgate_assert 15 serial-absent 'gotabwm: reorder '
vgate_assert 15 serial-absent '[EXC] parking:'
vgate_assert 15 serial-absent 'exited status=139'
vgate_assert 15 snapshot-archive 'menu-15-*.raw' tools/gate/spec-support/go-wm-hid.pyar assert-15-snapshot-01

# Run 16: tab chords move/pin/close
# Reopen and duplicate stay on separate boots because cv-input pacing can make a same-batch re-exec chord land before the first clone declares; close uses ctrl+shift+w because plain ctrl+w is GOSH kill-word and must never be seat-bound.
vgate_run 16 -- \
    --screen '$RUN_DIR/screen-16' \
    --via-virtio \
    --script '$RUN_DIR/script-m79f.txt' \
    --script2 '$RUN_DIR/script2-m79f.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-shift-pageup,ctrl-shift-pagedown,ctrl-shift-n,ctrl-shift-w' \
    --input-chords-after 'gotabwm: rail n=3' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'wm: unregistered, shim resumed' \
    --script-expect 'rx-gotabwm-hid-ok' --timeout 420

vgate_assert 16 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 16 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 16 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 16 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 16 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 16 serial-contains 'gotabwm: registered'
vgate_assert 16 serial-contains 'gotabwm: rail n=3'
vgate_assert 16 serial-contains 'gotabwm: reorder '
vgate_assert 16 serial-contains 'gotabwm: pin id='
vgate_assert 16 serial-contains 'gotabwm: host close id='
vgate_assert 16 serial-contains 'gotabwm: tab close id='
vgate_assert 16 serial-contains 'gotabwm: rail n=2'
vgate_assert 16 serial-contains 'gotabwm: close'
vgate_assert 16 serial-contains 'gotabwm OK'
vgate_assert 16 serial-contains 'wm: unregistered, shim resumed'
vgate_assert 16 serial-contains 'rx-gotabwm-hid-ok'
vgate_assert 16 serial-absent '[EXC] parking:'
vgate_assert 16 serial-absent 'exited status=139'
vgate_assert 16 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-16-python-01

# GOSH/child-tty keeps the bare keystroke's meaning: the seat never swallows it.
vgate_file script2-m121e.txt <<'EOF'
dui focus 0
exec GOFILES.ELF /host/FMUNDO
EOF

vgate_file script-m121e.txt <<'EOF'
set GOMAXPROCS=1
vf rm SESSION.TABS
vf rm GOTABWM.DEMO
vf rm EDIT/SEED.TXT
vf mv SEED10.TXT EDIT/SEED.TXT
wm
exec GOTABWM.ELF
EOF

# The chord waits on GOEDIT's OWN post-type status line (the 10-byte seed ends in a newline, so
# the typed run lands at line 2 col 4): the 0.25 s-per-stroke virtio injector outruns the seat's
# first key mirrors, and an earlier wait point lost the ctrl-z entirely (observed: no `gotabwm:
# key` line at all, save n=13).
vgate_run 17 -- \
    --screen '$RUN_DIR/screen-17' \
    --via-virtio \
    --script '$RUN_DIR/script-m121e.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'gotabwm: win focus' \
    --pointer-virtio '320,10,c' \
    --pointer-virtio-after 'gotabwm: rail n=2' \
    --input-string 'XYZ' \
    --input-string-after 'gotabwm: rail-click id=' \
    --input-chords 'ctrl-z,ctrl-s' \
    --input-chords-after 'goedit: status line=2/2 col=4 *' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'goedit: saved /host/EDIT/SEED.TXT' \
    --script-expect 'rx-gotabwm-hid-ok' --timeout 300

vgate_assert 17 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 17 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 17 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 17 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 17 serial-contains 'gotabwm: registered'
vgate_assert 17 serial-contains 'gotabwm: rail n=2'
vgate_assert 17 serial-contains 'gotabwm: rail-click id='
vgate_assert 17 serial-contains 'goedit: present'
vgate_assert 17 serial-contains 'gotabwm: key'
vgate_assert 17 serial-contains 'goedit: dirty'
vgate_assert 17 serial-contains 'gotabwm: undo id='
vgate_assert 17 serial-contains 'goedit: undo n=0'
vgate_assert 17 serial-contains 'goedit: saved /host/EDIT/SEED.TXT n=10'
vgate_assert 17 serial-contains 'rx-gotabwm-hid-ok'
vgate_assert 17 serial-absent 'goterm: line '
vgate_assert 17 serial-absent 'goedit: undo none'
vgate_assert 17 serial-absent '[EXC] parking:'
vgate_assert 17 serial-absent 'exited status=139'
vgate_assert 17 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-17-python-01

vgate_run 18 -- \
    --screen '$RUN_DIR/screen-18' \
    --via-virtio \
    --script '$RUN_DIR/script-bt1.txt' \
    --script2 '$RUN_DIR/script2-bt1.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-z' \
    --input-chords-after 'gotabwm: tab close id=' \
    --script3 '$RUN_DIR/script3-bt1.txt' \
    --script3-after 'wm: unregistered, shim resumed' \
    --script-expect 'rx-gotabwm-bt1-ok' --timeout 300

vgate_assert 18 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 18 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 18 serial-contains 'gotabwm: registered'
vgate_assert 18 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 18 serial-contains 'gotabwm: tab open id='
vgate_assert 18 serial-contains 'gotabwm: tab close id='
vgate_assert 18 serial-contains 'gotabwm: undo seat'
vgate_assert 18 serial-contains 'gotabwm: reopen GOCALC.ELF'
vgate_assert 18 serial-absent 'gotabwm: reopen missing '
vgate_assert 18 serial-contains 'gotabwm: close'
vgate_assert 18 serial-contains 'gotabwm OK'
vgate_assert 18 serial-contains 'wm: unregistered, shim resumed'
vgate_assert 18 serial-contains 'rx-gotabwm-bt1-ok'
vgate_assert 18 serial-absent '[EXC] parking:'
vgate_assert 18 serial-absent 'exited status=139'
vgate_assert 18 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-18-python-01

# One hosted GOFILES on a one-file share: 'd,y' trashes NOTE.TXT, then ctrl-z reaches the tab as
# the 0x1a control byte (kernel/src/input.zig's ctrl+letter path — a bound front-end never sees
# a window KEY_DOWN) and lands on the model's own restore path, the `u` key's twin.
vgate_file fmundo.expected <<'EOF'
m121e trash-restore
EOF

vgate_run 19 -- \
    --screen '$RUN_DIR/screen-19' \
    --via-virtio \
    --script '$RUN_DIR/script-bt1.txt' \
    --script2 '$RUN_DIR/script2-m121e.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'd,y,ctrl-z' \
    --input-chords-after 'gofiles: ready' \
    --script3 '$RUN_DIR/script3-bt1.txt' \
    --script3-after 'wm: unregistered, shim resumed' \
    --script-expect 'rx-gotabwm-bt1-ok' --timeout 300

vgate_assert 19 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 19 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 19 serial-contains 'gotabwm: registered'
vgate_assert 19 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 19 serial-contains 'gofiles: ready'
vgate_assert 19 serial-contains 'gofiles: deleted NOTE.TXT trash='
vgate_assert 19 serial-contains 'gotabwm: undo id='
vgate_assert 19 serial-contains 'gofiles: restored NOTE.TXT trash='
vgate_assert 19 share-equals FMUNDO/NOTE.TXT fmundo.expected
vgate_assert 19 share-contains RECENT/LOG.TXT '|delete|'
vgate_assert 19 share-contains RECENT/LOG.TXT '|restore|'
vgate_assert 19 serial-absent 'gofiles: delete refused NOTE.TXT rc='
vgate_assert 19 serial-absent 'gofiles: restore refused rc='
vgate_assert 19 serial-contains 'rx-gotabwm-bt1-ok'
vgate_assert 19 serial-absent '[EXC] parking:'
vgate_assert 19 serial-absent 'exited status=139'
vgate_assert 19 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-19-python-01

# Both copies are marker-ordered ahead of the chord batch — an in-batch app copy races the
# summon (the seat cannot observe a write the app has not completed yet), so the second distinct
# string is the monitor's own `clip` write rather than a GOEDIT ctrl-c.

vgate_file script2-m190a.txt <<'SCRIPT'
dui focus 0
exec -u0 GOEDIT.ELF /host/EDIT/SEED.TXT &
fg
exec -u0 GOFILES.ELF /host/FMUNDO
clip alpha
SCRIPT

vgate_file script3-m190a.txt <<'SCRIPT'
clip
wm
dui
echo rx-gotabwm-hid-ok
SCRIPT

vgate_run 20 -- \
    --screen '$RUN_DIR/screen-20' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2-m190a.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-string 'c' \
    --input-string-after 'gofiles: ready' \
    --pointer-virtio '320,10,c' \
    --pointer-virtio-after 'gofiles: clip-sys ' \
    --input-chords 'ctrl-shift-i,down,return' \
    --input-chords-after 'gotabwm: rail-click id=' \
    --script3 '$RUN_DIR/script3-m190a.txt' \
    --script3-after 'wm: unregistered, shim resumed' \
    --script-expect 'rx-gotabwm-hid-ok' --timeout 300

vgate_assert 20 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 20 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 20 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 20 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 20 serial-contains 'gotabwm: registered'
vgate_assert 20 serial-contains 'gofiles: ready'
vgate_assert 20 serial-contains 'clip: stored 5 bytes'
vgate_assert 20 serial-contains 'gofiles: clip-sys n='
vgate_assert 20 serial-contains 'gotabwm: cliphist push mime=text/plain len=5 '
vgate_assert 20 serial-contains 'gotabwm: cliphist push mime=text/uri-list len=28 '
vgate_assert 20 serial-contains 'gotabwm: clipmenu open n=2'
vgate_assert 20 serial-contains 'gotabwm: clipmenu pick i=1 mime=text/plain '
vgate_assert 20 serial-contains 'gotabwm: clipmenu dismiss'
vgate_assert 20 serial-contains 'gotabwm: clipmenu paste id='
vgate_assert 20 serial-contains 'goedit: paste n=5'
vgate_assert 20 serial-contains 'clip: alpha'
vgate_assert 20 serial-contains 'gotabwm OK'
vgate_assert 20 serial-contains 'wm: unregistered, shim resumed'
vgate_assert 20 serial-contains 'rx-gotabwm-hid-ok'
vgate_assert 20 serial-absent 'gotabwm: clipmenu empty'
vgate_assert 20 serial-absent 'gotabwm: clipmenu paste refuse'
vgate_assert 20 serial-absent '[EXC] parking:'
vgate_assert 20 serial-absent 'exited status=139'
vgate_assert 20 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-20-python-01

# A second summon types a query with no name match anywhere: the hand-off row is the only offer
# left, and Enter on it execs `GOFILES.ELF --search <q>` — the content-intent answer stays the
# hand-off, never an inline snippet.
vgate_file script3-m191b.txt <<'SCRIPT'
wm
dui
echo rx-gotabwm-verbs-ok
SCRIPT

vgate_run 21 -- \
    --screen '$RUN_DIR/screen-21' \
    --via-virtio \
    --script '$RUN_DIR/script-bt1.txt' \
    --script2 '$RUN_DIR/script2-launch.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-space,v,e,r,b,tab,return' \
    --input-chords-after 'gotabwm: present' \
    --input-chords2 'ctrl-space,z,z,z,q,q,return' \
    --input-chords2-after 'gofiles: ready' \
    --script3 '$RUN_DIR/script3-m191b.txt' \
    --script3-after 'wm: unregistered, shim resumed' \
    --script-expect 'rx-gotabwm-verbs-ok' --timeout 300

vgate_assert 21 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 21 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 21 serial-contains 'gotabwm: registered'
vgate_assert 21 serial-contains 'gotabwm: launcher files q=verb n=1'
vgate_assert 21 serial-contains 'gotabwm: launcher filter q=verb n=2'
vgate_assert 21 serial-contains 'gotabwm: launcher verb reveal'
vgate_assert 21 serial-contains 'gotabwm: launcher exec GOFILES.ELF argv=/host/AALV'
vgate_assert 21 serial-contains 'gofiles: list /host/AALV n=1'
vgate_assert 21 serial-contains 'gofiles: entry VERB.TXT file'
vgate_assert 21 serial-contains 'gotabwm: launcher files q=zzzqq n=0'
vgate_assert 21 serial-contains 'gotabwm: launcher filter q=zzzqq n=1'
vgate_assert 21 serial-contains 'gotabwm: launcher search q=zzzqq'
vgate_assert 21 serial-contains 'gofiles: search arg q=zzzqq'
# The seat's shim exec never prints the kernel's `exec: loaded` line for a hosted client (run
# 12's GOTERM is the same shape), so the app's own open marker is the load evidence; the python
# below pins the count at 2.
vgate_assert 21 serial-count 'gofiles: open id=' 2
vgate_assert 21 serial-contains 'gotabwm OK'
vgate_assert 21 serial-contains 'wm: unregistered, shim resumed'
vgate_assert 21 serial-contains 'rx-gotabwm-verbs-ok'
vgate_assert 21 serial-absent 'gotabwm: launcher missing '
vgate_assert 21 serial-absent '[EXC] parking:'
vgate_assert 21 serial-absent 'exited status=139'
vgate_assert 21 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-21-python-01

# run 22: the rail-depth leg
# Menu geometry for n=2: cell 1 anchors the panel at x=640, Quit is row 3 of the 4x20px list at
# y=RailHeight+2 => the click lands (700,97).
vgate_file script2-m190c.txt <<'SCRIPT'
exec GOEDIT.ELF &
fg
exec GOCLOCK.ELF
SCRIPT

vgate_file script3-m190c.txt <<'SCRIPT'
wm
dui
echo rx-gotabwm-hid-menu-ok
SCRIPT

vgate_run 22 -- \
    --screen '$RUN_DIR/screen-22' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2-m190c.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'right,right,e,3,return' \
    --input-chords-after 'goclock: painted epoch=' \
    --pointer-virtio '320,10,c;960,10,c;960,10,rc;700,97,c' \
    --pointer-virtio-after 'goclock: timer armed 3' \
    --script3 '$RUN_DIR/script3-m190c.txt' \
    --script3-after 'wm: unregistered, shim resumed' \
    --script-expect 'rx-gotabwm-hid-menu-ok' --timeout 300

vgate_assert 22 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 22 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 22 serial-contains 'exec: loaded GOCLOCK.ELF'
vgate_assert 22 serial-contains 'gotabwm: rail n=2'
vgate_assert 22 serial-contains 'goclock: timer armed 3'
vgate_assert 22 serial-contains 'goclock: fired timer'
vgate_assert 22 serial-contains 'gotabwm: notify id='
vgate_assert 22 serial-contains 'timer done'
vgate_assert 22 serial-contains 'gotabwm: rail badge id='
vgate_assert 22 serial-contains 'gotabwm: rail menu open id='
vgate_assert 22 serial-contains 'gotabwm: rail menu pick quit id='
vgate_assert 22 serial-contains 'gotabwm: close'
vgate_assert 22 serial-contains 'gotabwm OK'
vgate_assert 22 serial-contains 'rx-gotabwm-hid-menu-ok'
vgate_assert 22 serial-absent '[EXC] parking:'
vgate_assert 22 serial-absent 'exited status=139'
vgate_assert 22 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-22-python-01

# The composition card's empty-seat half — go-term run 06 pins the other half (a focused GOTERM
# answers ctrl-shift-g with ITS find bar and no seat row fires).
vgate_file script-m191d.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
wm
exec GOTABWM.ELF
EOF

vgate_file script3-m191d.txt <<'EOF'
wm
dui
echo rx-gotabwm-dispatch-ok
EOF

vgate_run 23 -- \
    --screen '$RUN_DIR/screen-23' \
    --via-virtio \
    --script '$RUN_DIR/script-m191d.txt' \
    --script2 '$RUN_DIR/script2-launch.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-shift-g,ctrl-shift-f,ctrl-space,c,a,l,c,return' \
    --input-chords-after 'gotabwm: present' \
    --input-chords2 'ctrl-shift-f' \
    --input-chords2-after 'gocalc: present' \
    --script3 '$RUN_DIR/script3-m191d.txt' \
    --script3-after 'gotabwm: freeze id=' \
    --script-expect 'rx-gotabwm-dispatch-ok' --timeout 300

vgate_assert 23 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 23 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 23 serial-contains 'gotabwm: registered'
vgate_assert 23 serial-contains 'gotabwm: mode live'
vgate_assert 23 serial-contains 'gotabwm: present'
vgate_assert 23 serial-contains 'dui focus: focused=0'
vgate_assert 23 serial-contains 'gotabwm: launcher open n='
vgate_assert 23 serial-contains 'gotabwm: launcher filter q=calc n='
vgate_assert 23 serial-contains 'gotabwm: launcher exec GOCALC.ELF'
vgate_assert 23 serial-contains 'gotabwm: launcher dismiss'
vgate_assert 23 serial-contains 'gocalc: declare accepted'
vgate_assert 23 serial-contains 'gocalc: present'
vgate_assert 23 serial-contains 'gotabwm: tab open id='
vgate_assert 23 serial-contains 'gotabwm: freeze id='
vgate_assert 23 serial-contains 'rx-gotabwm-dispatch-ok'
vgate_assert 23 serial-absent 'gotabwm: thaw id='
vgate_assert 23 serial-absent 'gotabwm: undo '
vgate_assert 23 serial-absent 'gotabwm: reopen '
vgate_assert 23 serial-absent 'gotabwm: duplicate '
vgate_assert 23 serial-absent 'gotabwm: tab close id='
vgate_assert 23 serial-absent 'goterm: find open'
vgate_assert 23 serial-absent '[EXC] parking:'
vgate_assert 23 serial-absent 'exited status=139'
vgate_assert 23 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-23-python-01

vgate_file script-m3914.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
wm
exec GOTABWM.ELF
EOF

vgate_run 24 -- \
    --screen '$RUN_DIR/screen-24' \
    --via-virtio --cvc-snap \
    --snapshot-after 'gotabwm: rail paint n=' \
    --snapshot-after 'gotabwm: preview id=' \
    --snapshot-after 'gotabwm: preview dismiss id=' \
    --snapshot-out '$RUN_DIR/hover-24' \
    --script '$RUN_DIR/script-m3914.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'gotabwm: win focus' \
    --pointer-virtio '960,10' \
    --pointer-virtio-after 'gotabwm: rail n=2' \
    --input-chords 'ctrl-tab' \
    --input-chords-after 'cvspike: snap n=2' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'gotabwm: preview dismiss id=' \
    --script-expect 'rx-gotabwm-hid-ok' --timeout 300

vgate_assert 24 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 24 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 24 serial-contains 'gotabwm: registered'
vgate_assert 24 serial-contains 'gotabwm: mode live'
vgate_assert 24 serial-contains 'gotabwm: rail n=2'
vgate_assert 24 serial-contains 'gotabwm: rail-hover id='
vgate_assert 24 serial-contains 'gotabwm: preview id='
vgate_assert 24 serial-contains 'gotabwm: preview dismiss id='
vgate_assert 24 serial-contains 'rx-gotabwm-hid-ok'
vgate_assert 24 serial-absent '[EXC] parking:'
vgate_assert 24 serial-absent 'exited status=139'
vgate_assert 24 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-24-python-01
vgate_assert 24 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-24-python-02
vgate_assert 24 snapshot-archive 'hover-24-0.raw' tools/gate/spec-support/go-wm-hid.pyar assert-24-snapshot-01
vgate_assert 24 snapshot-archive 'hover-24-0.raw' tools/gate/spec-support/go-wm-hid.pyar assert-24-snapshot-02
vgate_assert 24 snapshot-archive 'hover-24-1.raw' tools/gate/spec-support/go-wm-hid.pyar assert-24-snapshot-03
vgate_assert 24 snapshot-archive 'hover-24-2.raw' tools/gate/spec-support/go-wm-hid.pyar assert-24-snapshot-04

vgate_run 25 -- \
    --screen '$RUN_DIR/screen-25' \
    --via-virtio \
    --script '$RUN_DIR/script-m79f.txt' \
    --script2 '$RUN_DIR/script2-m79f.txt' \
    --script2-after 'gotabwm: win focus' \
    --pointer-virtio '100,10,mc' \
    --pointer-virtio-after 'gotabwm: rail n=3' \
    --input-chords 'ctrl-shift-n,ctrl-shift-n' \
    --input-chords-after 'gotabwm: tab close id=' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'wm: unregistered, shim resumed' \
    --script-expect 'rx-gotabwm-hid-ok' --timeout 420

vgate_assert 25 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 25 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 25 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 25 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 25 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 25 serial-contains 'gotabwm: registered'
vgate_assert 25 serial-contains 'gotabwm: rail n=3'
# the middle press closes through the shared close pair — and a middle press is never a
# rail-click (that marker is left-button only).
vgate_assert 25 serial-contains 'gotabwm: host close id='
vgate_assert 25 serial-contains 'gotabwm: tab close id='
vgate_assert 25 serial-contains 'gotabwm: rail n=2'
vgate_assert 25 serial-contains 'gotabwm: pin id='
vgate_assert 25 serial-contains ' on'
vgate_assert 25 serial-contains ' off'
vgate_assert 25 serial-contains 'gotabwm: close'
vgate_assert 25 serial-contains 'gotabwm OK'
vgate_assert 25 serial-contains 'wm: unregistered, shim resumed'
vgate_assert 25 serial-contains 'rx-gotabwm-hid-ok'
vgate_assert 25 serial-absent 'gotabwm: rail-click id='
vgate_assert 25 serial-absent '[EXC] parking:'
vgate_assert 25 serial-absent 'exited status=139'
vgate_assert 25 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-25-python-01

vgate_run 26 -- \
    --screen '$RUN_DIR/screen-26' \
    --via-virtio \
    --script '$RUN_DIR/script-m87.txt' \
    --script2 '$RUN_DIR/script2-m87-edit.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-string 'XY' \
    --input-string-after 'goedit: present' \
    --input-chords 'ctrl-shift-w' \
    --input-chords-after 'gotabwm: unsaved id=' \
    --pointer-virtio '112,702,c' \
    --pointer-virtio-after 'gotabwm: notify paint id=' \
    --input-chords2 'ctrl-s' \
    --input-chords2-after 'goedit: state restored' \
    --script3 '$RUN_DIR/script3-m87.txt' \
    --script3-after 'goedit: saved /host/EDIT/M87.TXT n=12' \
    --script-expect 'rx-gotabwm-menu-ok' --timeout 300

vgate_assert 26 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 26 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 26 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 26 serial-contains 'gotabwm: registered'
vgate_assert 26 serial-contains 'gotabwm: mode live'
vgate_assert 26 serial-contains 'gotabwm: rail n=1'
vgate_assert 26 serial-contains 'goedit: present'
vgate_assert 26 serial-contains 'goedit: dirty'
vgate_assert 26 serial-contains 'gotabwm: unsaved id='
vgate_assert 26 serial-contains ' on'
vgate_assert 26 serial-contains 'gotabwm: host close id='
vgate_assert 26 serial-contains 'gotabwm: tab close id='
vgate_assert 26 serial-contains 'gotabwm: unsaved close id='
vgate_assert 26 serial-contains 'gotabwm: notify paint id='
vgate_assert 26 serial-contains 'gotabwm: notify dismiss id='
vgate_assert 26 serial-contains 'gotabwm: reopen GOEDIT.ELF'
vgate_assert 26 serial-contains 'gotabwm: tab open id='
vgate_assert 26 serial-contains 'goedit: state restored'
vgate_assert 26 serial-contains 'goedit: saved /host/EDIT/M87.TXT n=12'
vgate_assert 26 serial-contains 'rx-gotabwm-menu-ok'
vgate_assert 26 serial-absent '[EXC] parking:'
vgate_assert 26 serial-absent 'exited status=139'
vgate_assert 26 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-26-python-01

vgate_run vsockdrag -- \
    --screen '$RUN_DIR/screen-vsockdrag' \
    --vsock --vsock-input \
    --script '$RUN_DIR/script-vsock.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'gotabwm: win focus' \
    --pointer-virtio '320,10,d;960,10,u' \
    --pointer-virtio-after 'gotabwm: rail n=2' \
    --script3 '$RUN_DIR/script3-drag.txt' \
    --script3-after 'wm: unregistered, shim resumed' \
    --script-expect 'rx-gotabwm-hid-drag-ok' --timeout 300

vgate_assert vsockdrag output-contains 'VSOCK-INPUT: authed'
vgate_assert vsockdrag serial-contains 'vsock-input: authed'
vgate_assert vsockdrag serial-contains 'gotabwm: rail n=2'
vgate_assert vsockdrag serial-contains 'gotabwm: ptr'
vgate_assert vsockdrag serial-contains 'gotabwm: rail-click id='
vgate_assert vsockdrag serial-contains 'gotabwm: reorder 0->1'
vgate_assert vsockdrag serial-contains 'rx-gotabwm-hid-drag-ok'
vgate_assert vsockdrag serial-absent '[EXC] parking:'
vgate_assert vsockdrag serial-absent 'exited status=139'
