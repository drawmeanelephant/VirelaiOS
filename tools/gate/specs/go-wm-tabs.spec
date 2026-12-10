# go-wm-tabs.spec -- GOTABWM tab-strip/session/layout matrix: tabs, splits,
# pin/freeze, close/reorder, restore, app envelopes, and shipping Go ELFs
# as clients across many runs on one seeded share.
# Seed wm=none and exec GOTABWM.ELF explicitly; no HID or framebuffer golden
# belongs here. Session/layout writes are crash-safe temp+fsync+rename.
# Runs share persistent state by design; closing choreography persists too,
# so assertions must expect the exact strip/file state the prior boot left.
# Boot 03 uses GOMAXPROCS=1 to keep GOTABWM+GOEDIT+GOTERM inside the task
# budget; scheduler.max_tasks=64 is part of the current envelope.
# exec-order: assert-proven -- terminal script markers are gated by guest
# output. Setup checks the many client ELFs rather than duplicating them here.

vgate_name go-wm-tabs "issues #1400–#1405/#1426 + #1564 + #1707 + #1718 + #2559: GOTABWM tabs, session, LAYOUT.txt, frozen badge, start surface, live titles, and a session file that records what the user did on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script2.txt <<'EOF'
dui focus 0
exec GOCALC.ELF
exec NOTE.ELF
EOF

vgate_file script3.txt <<'EOF'
wm
dui
echo rx-gotabwm-tabs-ok
EOF

vgate_file script-02.txt <<'EOF'
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script2-02.txt <<'EOF'
dui focus 0
EOF

vgate_file script3-02.txt <<'EOF'
wm
echo rx-gotabwm-session-ok
EOF

vgate_file script-03.txt <<'EOF'
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script2-03.txt <<'EOF'
dui focus 0
exec GOEDIT.ELF
exec GOTERM.ELF
EOF

vgate_file script3-03.txt <<'EOF'
wm
dui
echo rx-gotabwm-apps-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/common.pyar seed-gotabwm-demo

vgate_setup_python_archive tools/gate/spec-support/go-wm-tabs.pyar setup-02

vgate_setup_python_archive tools/gate/spec-support/common.pyar stage-note-elf

vgate_setup_python_archive tools/gate/spec-support/go-wm-tabs.pyar setup-04

vgate_setup_python_archive tools/gate/spec-support/go-wm-tabs.pyar setup-05

vgate_setup_python_archive tools/gate/spec-support/common.pyar stage-gotabapp-elf

vgate_setup_python_archive tools/gate/spec-support/go-wm-tabs.pyar setup-07

vgate_setup_python_archive tools/gate/spec-support/go-wm-tabs.pyar setup-08

vgate_setup_python_archive tools/gate/spec-support/go-wm-tabs.pyar setup-09

vgate_run 01 -- \
    --screen '$RUN_DIR/screen' \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'wm: unregistered, shim resumed' \
    --script-expect 'rx-gotabwm-tabs-ok' --timeout 300

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 01 serial-contains 'gotabwm: registered'

vgate_assert 01 serial-contains 'gotabwm: settings wm=none'
vgate_assert 01 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 01 serial-contains 'exec: loaded NOTE.ELF'

vgate_assert 01 serial-contains 'gotabwm: fonts '

vgate_assert 01 serial-count 'gotabwm: tab open id=' 2
vgate_assert 01 serial-contains 'gotabwm: tab focus id='
vgate_assert 01 serial-contains 'gotabwm: rail n=2 focus='
vgate_assert 01 serial-contains 'gocalc: declare accepted'
vgate_assert 01 serial-contains 'note: tab-aware (full-viewport)'

vgate_assert 01 serial-contains 'note: tab title notes.txt'
vgate_assert 01 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-01-python-01

vgate_assert 01 serial-contains 'gotabwm: reorder 0->1'
vgate_assert 01 serial-contains 'gotabwm: pin id='
vgate_assert 01 serial-contains 'gotabwm: order ids='
vgate_assert 01 serial-contains 'pin=1,0'
vgate_assert 01 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-01-python-02

vgate_assert 01 serial-contains 'gotabwm: split v'
vgate_assert 01 serial-contains 'split=v'
vgate_assert 01 serial-contains 'x=640 y=22 w=640 h=670'
vgate_assert 01 serial-contains 'gotabwm: split h'
vgate_assert 01 serial-contains 'split=h'
vgate_assert 01 serial-contains 'y=357 w=1280 h=335'
vgate_assert 01 serial-count 'gotabwm: unsplit' 2
vgate_assert 01 serial-contains 'split=none'
vgate_assert 01 serial-contains 'x=0 y=22 w=1280 h=670'
vgate_assert 01 serial-contains 'gocalc: present'
vgate_assert 01 serial-contains 'note: resize relayout'

vgate_assert 01 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-01-python-03

vgate_assert 01 serial-count 'gotabwm: tab close id=' 2
vgate_assert 01 serial-contains 'gotabwm: rail n=1 focus='
vgate_assert 01 serial-contains 'gotabwm: tabs empty'
vgate_assert 01 serial-contains 'gocalc: close'
vgate_assert 01 serial-contains 'note: win_close'
vgate_assert 01 serial-contains 'gotabwm: host done'
vgate_assert 01 serial-contains 'gotabwm: close'
vgate_assert 01 serial-contains 'gotabwm OK'
vgate_assert 01 serial-contains 'wm: unregistered, shim resumed'
vgate_assert 01 serial-contains 'rx-gotabwm-tabs-ok'

vgate_assert 01 serial-contains 'dui: windows=4 focused='
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'
# pin-stay wrote `.tabs` v2 while both tabs still existed.: a close is a mutation too, so the
# file this boot leaves is the strip it ENDED with — one tab (the choreography closed Calc
# first, because pin-stay pinned it) — and closing the last tab still must not publish an empty
# session.
vgate_assert 01 serial-contains 'gotabwm: session write n=2'
vgate_assert 01 serial-contains 'gotabwm: session write n=1'
vgate_assert 01 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-01-python-04
# Last two-tab write is the unsplit content-viewport dump (closes do not rewrite).
vgate_assert 01 serial-contains 'gotabwm: layout file=/host/SELFTEST/LAYOUT.txt'
vgate_assert 01 share-contains SELFTEST/LAYOUT.txt 'split=none'
vgate_assert 01 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-01-python-05

vgate_run 02 -- \
    --screen '$RUN_DIR/screen-02' \
    --script '$RUN_DIR/script-02.txt' \
    --script2 '$RUN_DIR/script2-02.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-02.txt' \
    --script3-after 'wm: unregistered, shim resumed' \
    --script-expect 'rx-gotabwm-session-ok' --timeout 300

vgate_assert 02 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 02 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 02 serial-contains 'gotabwm: registered'
vgate_assert 02 serial-contains 'gotabwm: settings wm=none'

vgate_assert 02 serial-contains 'gotabwm: session load n=1 mode=restore'
vgate_assert 02 serial-contains 'gotabwm: session titles=notes.txt pin=0 active=0'
vgate_assert 02 serial-contains 'gotabwm: session freeze n=0'
vgate_assert 02 serial-contains 'gotabwm: session reexec n=1'
vgate_assert 02 serial-contains 'gotabwm: session exec NOTE.ELF'

vgate_assert 02 serial-contains 'gotabwm: rail spinner qoi 384x32'

vgate_assert 02 serial-contains 'note: tab-aware (full-viewport)'
vgate_assert 02 serial-count 'gotabwm: tab open id=' 1
vgate_assert 02 serial-contains 'gotabwm: session live n=1'
vgate_assert 02 serial-contains 'gotabwm: order ids='
vgate_assert 02 serial-contains 'pin=0'
vgate_assert 02 serial-contains 'gotabwm: rail n=1 focus='
vgate_assert 02 serial-contains 'gotabwm: layout file=/host/SELFTEST/LAYOUT.txt'

vgate_assert 02 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-02-python-01

vgate_assert 02 serial-absent 'gotabwm: split '
vgate_assert 02 serial-contains 'gotabwm: tab close id='
vgate_assert 02 serial-absent 'gotabwm: session bad'
vgate_assert 02 share-contains SELFTEST/LAYOUT.txt 'bin=NOTE.ELF'
vgate_assert 02 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-02-python-02
vgate_assert 02 serial-contains 'gotabwm: host done'
vgate_assert 02 serial-contains 'gotabwm: close'
vgate_assert 02 serial-contains 'gotabwm OK'
vgate_assert 02 serial-contains 'rx-gotabwm-session-ok'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'

vgate_run 03 -- \
    --screen '$RUN_DIR/screen-03' \
    --script '$RUN_DIR/script-03.txt' \
    --script2 '$RUN_DIR/script2-03.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-03.txt' \
    --script3-after 'wm: unregistered, shim resumed' \
    --script-expect 'rx-gotabwm-apps-ok' --timeout 300

vgate_assert 03 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 03 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 03 serial-contains 'gotabwm: registered'
vgate_assert 03 serial-contains 'gotabwm: settings wm=none'
vgate_assert 03 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 03 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 03 serial-contains 'goedit: open id='
vgate_assert 03 serial-contains 'goedit: declare accepted'
vgate_assert 03 serial-contains 'goedit: present'
vgate_assert 03 serial-contains 'goedit: read /host/EDIT/SEED.TXT n=10'
vgate_assert 03 serial-contains 'goterm: open id='
vgate_assert 03 serial-contains 'goterm: declare accepted'
vgate_assert 03 serial-contains 'goterm: attached'
vgate_assert 03 serial-count 'gotabwm: tab open id=' 2
vgate_assert 03 serial-contains 'gotabwm: rail n=2 focus='
vgate_assert 03 serial-contains 'gotabwm: tab focus id='
vgate_assert 03 serial-absent 'gotabwm: session load n='
vgate_assert 03 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-03-python-01
vgate_assert 03 serial-contains 'gotabwm: layout file=/host/SELFTEST/LAYOUT.txt'
vgate_assert 03 share-contains SELFTEST/LAYOUT.txt 'bin=GOEDIT.ELF'
vgate_assert 03 share-contains SELFTEST/LAYOUT.txt 'bin=GOTERM.ELF'
vgate_assert 03 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-03-python-02
vgate_assert 03 serial-count 'gotabwm: tab close id=' 2
vgate_assert 03 serial-contains 'gotabwm: rail n=1 focus='
vgate_assert 03 serial-contains 'gotabwm: tabs empty'
vgate_assert 03 serial-contains 'goedit: close'
vgate_assert 03 serial-contains 'goterm: close'
vgate_assert 03 serial-contains 'gotabwm: host done'
vgate_assert 03 serial-contains 'gotabwm: close'
vgate_assert 03 serial-contains 'gotabwm OK'
vgate_assert 03 serial-contains 'wm: unregistered, shim resumed'
vgate_assert 03 serial-contains 'rx-gotabwm-apps-ok'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'
vgate_assert 03 serial-absent 'newosproc: sys_thread create failed'

vgate_assert 03 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-03-python-03

# --- Run 04: the frozen badge, end to end. ---
# This is a BADGE, not a lock: the run also asserts the frozen tab is still closed by the
# ordinary choreography (the `tab close` count below), because Zig's close path checks `frozen`
# nowhere and GOTABWM must not start.
# `ctrl-shift-f` is Zig's BT6 binding; GOTABWM's only other ctrl-shift letter chords then were
# ctrl-shift-p (pin — the palette's chord now) and friends.: the chords are anchored on
# pin-stay's own marker — NOT on a client-side marker like `note: tab-aware`.
vgate_file script-04.txt <<'EOF'
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script2-04.txt <<'EOF'
dui focus 0
exec GOCALC.ELF
exec NOTE.ELF
EOF

vgate_file script3-04.txt <<'EOF'
wm
dui
echo rx-gotabwm-freeze-ok
EOF

vgate_run 04 -- \
    --screen '$RUN_DIR/screen-04' \
    --via-virtio \
    --script '$RUN_DIR/script-04.txt' \
    --script2 '$RUN_DIR/script2-04.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'alt-tab,ctrl-shift-f' \
    --input-chords-after 'gotabwm: pin id=' \
    --script3 '$RUN_DIR/script3-04.txt' \
    --script3-after 'wm: unregistered, shim resumed' \
    --script-expect 'rx-gotabwm-freeze-ok' --timeout 300

vgate_assert 04 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 04 serial-contains 'gotabwm: registered'
vgate_assert 04 serial-contains 'gotabwm: alt-tab id='
vgate_assert 04 serial-contains 'gotabwm: freeze id='
vgate_assert 04 serial-absent 'gotabwm: thaw id='
vgate_assert 04 serial-contains 'gotabwm: session write n=2'
vgate_assert 04 serial-count 'gotabwm: tab close id=' 2
vgate_assert 04 serial-contains 'gotabwm: tabs empty'
vgate_assert 04 serial-contains 'gotabwm OK'
vgate_assert 04 serial-contains 'wm: unregistered, shim resumed'
vgate_assert 04 serial-contains 'rx-gotabwm-freeze-ok'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'
vgate_assert 04 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-04-python-01

vgate_assert 04 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-04-python-02

# --- Run 05: the empty-strip start surface, as PIXELS. ---
vgate_file script-05.txt <<'EOF'
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script2-05.txt <<'EOF'
dui focus 0
EOF

vgate_file script3-05.txt <<'EOF'
wm
dui
echo rx-gotabwm-start-ok
EOF

vgate_run 05 -- \
    --screen '$RUN_DIR/screen-05' \
    --screenshot-after 'rx-gotabwm-start-ok' \
    --via-virtio \
    --script '$RUN_DIR/script-05.txt' \
    --script2 '$RUN_DIR/script2-05.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-05.txt' \
    --script3-after 'gotabwm: present' \
    --script-expect 'rx-gotabwm-start-ok' --timeout 300

vgate_assert 05 serial-contains 'gotabwm: registered'
vgate_assert 05 serial-contains 'gotabwm: start-surface'
vgate_assert 05 serial-absent 'gotabwm: session load n='
vgate_assert 05 serial-absent 'gotabwm: tab open id='

vgate_assert 05 serial-absent 'gotabwm: launcher open n='
vgate_assert 05 serial-absent 'gotabwm: ptr'
# This run ends at the rx marker (the seat never exits), so no `gotabwm OK` and no `wm:
# unregistered` here: run 06 owns both, because its script3 fires on the seat's exit rather than
# on `gotabwm: present`.
vgate_assert 05 serial-contains 'rx-gotabwm-start-ok'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'
vgate_assert 05 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-05-python-01

vgate_assert 05 snapshot-archive 'screen-05-after*' tools/gate/spec-support/go-wm-tabs.pyar assert-05-snapshot-01

# --- Run 06: the surface's affordance — the panel IS the click ---
# Serial only, so the present-race that forced run 05 onto an rx marker cannot bite here.
vgate_assert 05 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-05-python-02

vgate_file script-06.txt <<'EOF'
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script2-06.txt <<'EOF'
dui focus 0
EOF

vgate_file script3-06.txt <<'EOF'
wm
dui
echo rx-gotabwm-start-click-ok
EOF

vgate_run 06 -- \
    --screen '$RUN_DIR/screen-06' \
    --via-virtio \
    --script '$RUN_DIR/script-06.txt' \
    --script2 '$RUN_DIR/script2-06.txt' \
    --script2-after 'gotabwm: win focus' \
    --pointer-virtio '640,360,c' \
    --pointer-virtio-after 'gotabwm: present' \
    --script3 '$RUN_DIR/script3-06.txt' \
    --script3-after 'wm: unregistered, shim resumed' \
    --script-expect 'rx-gotabwm-start-click-ok' --timeout 300

vgate_assert 06 serial-contains 'gotabwm: registered'
vgate_assert 06 serial-contains 'gotabwm: start-surface'
vgate_assert 06 serial-absent 'gotabwm: session load n='
vgate_assert 06 serial-absent 'gotabwm: tab open id='
vgate_assert 06 serial-contains 'gotabwm: ptr'

vgate_assert 06 serial-contains 'gotabwm: launcher open n='
vgate_assert 06 serial-contains 'gotabwm OK'
vgate_assert 06 serial-contains 'wm: unregistered, shim resumed'
vgate_assert 06 serial-contains 'rx-gotabwm-start-click-ok'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 serial-absent 'exited status=139'
vgate_assert 06 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-06-python-01

# Run 07 needs the same empty strip as run 06 (no session is written by a seat-only run, but a
# reused share must not restore one either).
vgate_assert 06 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-06-python-02

# --- Run 07: the sash drag, end to end. ---
# The run ends at its own rx marker while the seat is still up (the run-05 shape), so the
# choreography never fires: no reorder, no unsplit, no session write, and LAYOUT.txt keeps the
# sash geometry.
# Anchor the drag after the split chord; anchoring on the choreography's own split cannot land.
vgate_file script-07.txt <<'EOF'
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script2-07.txt <<'EOF'
dui focus 0
exec GOCALC.ELF
exec NOTE.ELF
EOF

vgate_file script3-07.txt <<'EOF'
wm
dui
echo rx-gotabwm-sash-ok
EOF

vgate_run 07 -- \
    --screen '$RUN_DIR/screen-07' \
    --via-virtio \
    --script '$RUN_DIR/script-07.txt' \
    --script2 '$RUN_DIR/script2-07.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-shift-v' \
    --input-chords-after 'gotabwm: rail n=2' \
    --pointer-virtio '640,100,d;800,100,u' \
    --pointer-virtio-after 'gotabwm: split v' \
    --script3 '$RUN_DIR/script3-07.txt' \
    --script3-after 'gotabwm: sash v from=640 to=800' \
    --script-expect 'rx-gotabwm-sash-ok' --timeout 300

vgate_assert 07 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 07 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 07 serial-contains 'gotabwm: registered'
vgate_assert 07 serial-contains 'gotabwm: settings wm=none'
vgate_assert 07 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 07 serial-contains 'exec: loaded NOTE.ELF'
vgate_assert 07 serial-contains 'gotabwm: rail n=2 focus='
vgate_assert 07 serial-contains 'gocalc: declare accepted'
vgate_assert 07 serial-contains 'note: tab-aware (full-viewport)'

vgate_assert 07 serial-contains 'gotabwm: split v'
vgate_assert 07 serial-contains 'x=640 y=22 w=640 h=670'

vgate_assert 07 serial-contains 'gotabwm: sash v from=640 to=800'

vgate_assert 07 serial-contains 'gotabwm: cursor shape rsx'
vgate_assert 07 serial-contains 'x=0 y=22 w=797 h=670'
vgate_assert 07 serial-contains 'x=803 y=22 w=477 h=670'

vgate_assert 07 serial-contains 'note: resize relayout'
vgate_assert 07 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-07-python-01

vgate_assert 07 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-07-python-02

vgate_assert 07 serial-contains 'gotabwm: ptr'
vgate_assert 07 serial-absent 'gotabwm: rail-click id='
vgate_assert 07 serial-absent 'gotabwm: reorder '
vgate_assert 07 serial-absent 'gotabwm: unsplit'

vgate_assert 07 serial-contains 'gotabwm: session write n=2'
vgate_assert 07 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-07-python-03

vgate_assert 07 serial-contains 'gotabwm: layout file=/host/SELFTEST/LAYOUT.txt'
vgate_assert 07 share-contains SELFTEST/LAYOUT.txt 'split=v'
vgate_assert 07 share-contains SELFTEST/LAYOUT.txt 'x=803 y=22 w=477 h=670'
vgate_assert 07 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-07-python-04

vgate_assert 07 serial-contains 'rx-gotabwm-sash-ok'
vgate_assert 07 serial-absent '[EXC] parking:'
vgate_assert 07 serial-absent 'exited status=139'

vgate_assert 07 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-07-python-05

# --- the nav round trip, over the real wire ---
# Gating the chord on `gofiles: nav declare` is the same discipline the other runs use: the
# stage gate waits on guest output, never on the script's own echo. exec-order: assert-proven --
# the run ends on `rx-gotabwm-nav-ok`, which only script3 prints, and script3 is held behind
# `gofiles: nav back to`, a marker only the hosted app can print (so a broken round trip fails
# the run rather than being skipped).
# The two strokes are DELIBERATELY in two stages, each gated on a marker the app prints.
vgate_file script-08.txt <<'EOF'
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script2-08.txt <<'EOF'
dui focus 0
exec GOFILES.ELF /host/NAV
EOF

vgate_file script3-08.txt <<'EOF'
wm
dui
echo rx-gotabwm-nav-ok
EOF

vgate_run 08 -- \
    --screen '$RUN_DIR/screen-08' \
    --via-virtio \
    --script '$RUN_DIR/script-08.txt' \
    --script2 '$RUN_DIR/script2-08.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-string $'\n' \
    --input-string-after 'gofiles: ready' \
    --input-chords 'ctrl-shift-[' \
    --input-chords-after 'gofiles: nav declare /host/NAV/SUBDIR' \
    --script3 '$RUN_DIR/script3-08.txt' \
    --script3-after 'gofiles: nav back to /host/NAV' \
    --script-expect 'rx-gotabwm-nav-ok' --timeout 300

vgate_assert 08 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 08 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 08 serial-contains 'gotabwm: registered'
vgate_assert 08 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 08 serial-contains 'gofiles: declare accepted'

vgate_assert 08 serial-contains 'gofiles: nav declare /host/NAV'

vgate_assert 08 serial-contains 'gofiles: cd /host/NAV/SUBDIR'
vgate_assert 08 serial-contains 'gofiles: nav declare /host/NAV/SUBDIR'

vgate_assert 08 serial-contains 'gotabwm: nav declare id='
vgate_assert 08 serial-contains 'gotabwm: nav back id='
vgate_assert 08 serial-contains 'gotabwm: nav poll id='

vgate_assert 08 serial-contains 'gofiles: nav back to /host/NAV'
vgate_assert 08 serial-contains 'rx-gotabwm-nav-ok'
vgate_assert 08 serial-absent '\[EXC\]'
vgate_assert 08 serial-absent '[EXC] parking:'

# Also pinned: a deduped re-declare must not print, so exactly two seat-side nav declares exist.
vgate_assert 08 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-08-python-01

# --- SESSION.TABS records what the USER did ---
vgate_file script-09.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
wm
exec GOTABWM.ELF
EOF

vgate_file script2-09.txt <<'EOF'
dui focus 0
exec GOCALC.ELF
exec NOTE.ELF
EOF

vgate_file script3-09.txt <<'EOF'
wm
dui
echo rx-gotabwm-session-write-ok
EOF

vgate_run 09 -- \
    --screen '$RUN_DIR/screen-09' \
    --via-virtio \
    --script '$RUN_DIR/script-09.txt' \
    --script2 '$RUN_DIR/script2-09.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-1,ctrl-shift-n,ctrl-shift-f' \
    --input-chords-after 'note: tab title notes.txt' \
    --pointer-virtio '100,8,d;700,8,u' \
    --pointer-virtio-after 'gotabwm: freeze id=' \
    --script3 '$RUN_DIR/script3-09.txt' \
    --script3-after 'gotabwm: reorder 0->1' \
    --script-expect 'rx-gotabwm-session-write-ok' --timeout 300

vgate_assert 09 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 09 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 09 serial-contains 'gotabwm: registered'

vgate_assert 09 serial-contains 'gotabwm: mode live'
vgate_assert 09 serial-contains 'gotabwm: settings wm=none'
vgate_assert 09 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 09 serial-contains 'exec: loaded NOTE.ELF'
vgate_assert 09 serial-contains 'gotabwm: rail n=2 focus='
vgate_assert 09 serial-contains 'gocalc: declare accepted'
vgate_assert 09 serial-contains 'note: tab-aware (full-viewport)'

vgate_assert 09 serial-contains 'gotabwm: title id='
vgate_assert 09 serial-contains 'note: tab title notes.txt'

vgate_assert 09 serial-contains 'gotabwm: tab focus id='
vgate_assert 09 serial-contains 'gotabwm: pin id='
vgate_assert 09 serial-contains 'gotabwm: freeze id='
vgate_assert 09 serial-contains 'gotabwm: order ids='

vgate_assert 09 serial-contains 'gotabwm: cursor shape grg'
vgate_assert 09 serial-contains 'gotabwm: cursor shape grb'
vgate_assert 09 serial-contains 'pin=1,0'
vgate_assert 09 serial-contains 'pin=0,1'
vgate_assert 09 serial-contains 'gotabwm: reorder 0->1'

vgate_assert 09 serial-count 'gotabwm: session write n=' 6
vgate_assert 09 serial-contains 'gotabwm: session write n=2'

vgate_assert 09 serial-absent 'gotabwm: tab close id='
vgate_assert 09 serial-absent 'gotabwm: host close id='
vgate_assert 09 serial-contains 'rx-gotabwm-session-write-ok'
vgate_assert 09 serial-absent '[EXC] parking:'
vgate_assert 09 serial-absent 'exited status=139'

# The strip order is resolved from the seat's own markers, not assumed: script2's two execs are
# unordered (SPEC.md — `exec` returns at spawn), so whichever client binds first owns slot 0 and
# the rail drag moves THAT tab right.
vgate_assert 09 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-09-python-01

vgate_assert 09 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-09-python-02

# --- +: the second boot re-execs it ---
# The rx marker waits on `session live` so the serial and LAYOUT.txt both describe the settled
# strip.
vgate_file script-10.txt <<'EOF'
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script2-10.txt <<'EOF'
dui focus 0
EOF

vgate_file script3-10.txt <<'EOF'
wm
dui
echo rx-gotabwm-session-restore-ok
EOF

vgate_run 10 -- \
    --screen '$RUN_DIR/screen-10' \
    --via-virtio --cvc-snap \
    --snapshot-after 'gotabwm: rail paint n=2' \
    --snapshot-out '$RUN_DIR/snap-10' \
    --script '$RUN_DIR/script-10.txt' \
    --script2 '$RUN_DIR/script2-10.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-10.txt' \
    --script3-after 'gotabwm: session live n=2' \
    --script-expect 'rx-gotabwm-session-restore-ok' --timeout 300

vgate_assert 10 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 10 serial-contains 'gotabwm: registered'
vgate_assert 10 serial-contains 'gotabwm: mode live'
vgate_assert 10 serial-contains 'gotabwm: session load n=2 mode=restore'

vgate_assert 10 serial-contains 'gotabwm: session reexec n=2'
vgate_assert 10 serial-contains 'gotabwm: session live n=2'
vgate_assert 10 serial-contains 'gotabwm: session exec NOTE.ELF'
vgate_assert 10 serial-contains 'gotabwm: session exec GOCALC.ELF'
vgate_assert 10 serial-count 'gotabwm: rpc declare id=' 2
vgate_assert 10 serial-count 'gotabwm: tab open id=' 2

vgate_assert 10 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-10-python-01
vgate_assert 10 serial-contains 'gotabwm: session freeze n=1'
vgate_assert 10 serial-contains 'gotabwm: order ids='
vgate_assert 10 serial-contains 'pin=0,1'
vgate_assert 10 serial-contains 'gotabwm: rail n=2 focus='

vgate_assert 10 serial-contains 'gotabwm: rail paint n=2'
vgate_assert 10 serial-contains 'gotabwm: layout file=/host/SELFTEST/LAYOUT.txt'

vgate_assert 10 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-10-python-02
vgate_assert 10 serial-absent 'gotabwm: split '
vgate_assert 10 serial-absent 'gotabwm: tab close id='
vgate_assert 10 serial-absent 'gotabwm: session bad'
vgate_assert 10 serial-absent 'gotabwm: first-boot workspace'
vgate_assert 10 serial-contains 'rx-gotabwm-session-restore-ok'
vgate_assert 10 serial-absent '[EXC] parking:'
vgate_assert 10 serial-absent 'exited status=139'
vgate_assert 10 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-10-python-03

vgate_assert 10 snapshot-archive 'snap-10-*.raw' tools/gate/spec-support/go-wm-tabs.pyar assert-10-snapshot-01

# --- F2: WM_RPC sender authentication ---
# Ordering: the probe execs only after `note: tab-aware`, so NOTE's own bind has already landed
# and the spray hits at least one genuinely bound foreign window.
# WMRPCPROBE.ELF is the in-guest attacker: it binds its OWN window honestly (proving the owner
# path works end to end on the real wire), then sprays forged SetTitle frames at every other
# user window id — bare frames, guessed-token frames, and an echo of a challenge it was issued
# but cannot prove.
vgate_file script-11.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
wm
exec GOTABWM.ELF
EOF

vgate_file script2-11.txt <<'EOF'
dui focus 0
exec NOTE.ELF
EOF

vgate_file script3-11.txt <<'EOF'
exec WMRPCPROBE.ELF
EOF

vgate_run 11 -- \
    --screen '$RUN_DIR/screen-11' \
    --script '$RUN_DIR/script-11.txt' \
    --script2 '$RUN_DIR/script2-11.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-11.txt' \
    --script3-after 'note: tab-aware (full-viewport)' \
    --script-expect 'wmrpcprobe: auth probe ok' --timeout 300

vgate_assert 11 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 11 serial-contains 'gotabwm: registered'
vgate_assert 11 serial-contains 'exec: loaded NOTE.ELF'
vgate_assert 11 serial-contains 'note: tab-aware (full-viewport)'
vgate_assert 11 serial-contains 'exec: loaded WMRPCPROBE.ELF'

vgate_assert 11 serial-count 'gotabwm: rpc bind id=' 3

vgate_assert 11 serial-contains 'wmrpcprobe: bound id='
vgate_assert 11 serial-contains 'wmrpcprobe: title ok'

vgate_assert 11 serial-contains 'wmrpcprobe: foreign applied=0 refused='
vgate_assert 11 serial-contains 'wmrpcprobe: echo refused id='
vgate_assert 11 serial-contains 'wmrpcprobe: bad-token refused'

vgate_assert 11 serial-contains 'gotabwm: agent_input_denied'
vgate_assert 11 serial-contains 'wmrpcprobe: agent-input refused'

vgate_assert 11 serial-contains 'wmrpcprobe: forged-echo refused id='
vgate_assert 11 serial-contains 'wmrpcprobe: rebind ok'

vgate_assert 11 serial-contains 'gotabwm: rpc short n='
vgate_assert 11 serial-contains 'wmrpcprobe: short-frame drain ok'
vgate_assert 11 serial-contains 'wmrpcprobe: auth probe ok'
vgate_assert 11 serial-contains 'gotabwm: rpc refuse id='
vgate_assert 11 serial-absent 'wmrpcprobe: FAIL'
vgate_assert 11 serial-absent '[EXC] parking:'
vgate_assert 11 serial-absent 'exited status=139'

# --- Run 12: save_state on the snapshot chord — the app's blob ---

vgate_file script-12.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm SNAPSHOT.BUNDLE
wm
exec GOTABWM.ELF
EOF

vgate_file script2-12.txt <<'EOF'
dui focus 0
exec GOTABAPP.ELF
EOF

vgate_file script3-12.txt <<'EOF'
wm
dui
echo rx-gotabwm-state-save-ok
EOF

vgate_run 12 -- \
    --screen '$RUN_DIR/screen-12' \
    --via-virtio \
    --script '$RUN_DIR/script-12.txt' \
    --script2 '$RUN_DIR/script2-12.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-shift-s' \
    --input-chords-after 'gotabapp: present' \
    --script3 '$RUN_DIR/script3-12.txt' \
    --script3-after 'gotabwm: snapshot saved' \
    --script-expect 'rx-gotabwm-state-save-ok' --timeout 300

vgate_assert 12 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 12 serial-contains 'gotabwm: registered'
vgate_assert 12 serial-contains 'exec: loaded GOTABAPP.ELF'
vgate_assert 12 serial-contains 'gotabapp: declare accepted'

vgate_assert 12 serial-absent 'gotabapp: state restored'
vgate_assert 12 serial-absent 'gotabapp: state mismatch'

vgate_assert 12 serial-contains 'gotabwm: state ask id='
vgate_assert 12 serial-contains 'gotabwm: state save id='
vgate_assert 12 serial-contains 'len=30 ver=1'
vgate_assert 12 serial-contains 'gotabwm: snapshot saved '
vgate_assert 12 serial-absent 'gotabwm: state drop'

vgate_assert 12 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-12-python-01
vgate_assert 12 serial-contains 'rx-gotabwm-state-save-ok'
vgate_assert 12 serial-absent '[EXC] parking:'
vgate_assert 12 serial-absent 'exited status=139'

# --- Run 13: the restore half — a FRESH boot loads the file run ---
# 12 left, re-execs GOTABAPP.ELF, the app's restore_state request gets the blob back byte-intact
# and its own callback says so.

vgate_file script-13.txt <<'EOF'
set GOMAXPROCS=1
vf rm SNAPSHOT.BUNDLE
wm
exec GOTABWM.ELF
EOF

vgate_file script2-13.txt <<'EOF'
dui focus 0
EOF

vgate_file script3-13.txt <<'EOF'
wm
dui
echo rx-gotabwm-state-restore-ok
EOF

vgate_run 13 -- \
    --screen '$RUN_DIR/screen-13' \
    --via-virtio \
    --script '$RUN_DIR/script-13.txt' \
    --script2 '$RUN_DIR/script2-13.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-13.txt' \
    --script3-after 'gotabapp: state restored' \
    --script-expect 'rx-gotabwm-state-restore-ok' --timeout 300

vgate_assert 13 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 13 serial-contains 'gotabwm: registered'
vgate_assert 13 serial-contains 'gotabwm: session load n=1 mode=restore'
vgate_assert 13 serial-contains 'gotabwm: session reexec n=1'
vgate_assert 13 serial-contains 'gotabwm: session exec GOTABAPP.ELF'
vgate_assert 13 serial-contains 'gotabwm: session live n=1'

vgate_assert 13 serial-contains 'gotabwm: state restore id='
vgate_assert 13 serial-contains 'len=30 ver=1'
vgate_assert 13 serial-contains 'gotabapp: state restored len=30'
vgate_assert 13 serial-absent 'gotabapp: state mismatch'
vgate_assert 13 serial-absent 'gotabwm: state drop'
vgate_assert 13 serial-contains 'rx-gotabwm-state-restore-ok'
vgate_assert 13 serial-absent '[EXC] parking:'
vgate_assert 13 serial-absent 'exited status=139'

# --- Run 14: GOEDIT as the state client — a REAL session, not ---

vgate_setup_python_archive tools/gate/spec-support/go-wm-tabs.pyar setup-10

vgate_file script-14.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm SNAPSHOT.BUNDLE
wm
exec GOTABWM.ELF
EOF

vgate_file script2-14.txt <<'EOF'
dui focus 0
exec GOEDIT.ELF /host/EDIT/STATE.TXT
EOF

vgate_file script3-14.txt <<'EOF'
wm
dui
echo rx-goedit-state-save-ok
EOF

vgate_run 14 -- \
    --screen '$RUN_DIR/screen-14' \
    --via-virtio \
    --script '$RUN_DIR/script-14.txt' \
    --script2 '$RUN_DIR/script2-14.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-g,2,return,ctrl-f,m,m,a,return,X,ctrl-z,ctrl-shift-z,ctrl-shift-m,left,left,ctrl-s,ctrl-shift-s' \
    --input-chords-after 'goedit: present' \
    --script3 '$RUN_DIR/script3-14.txt' \
    --script3-after 'gotabwm: snapshot saved' \
    --script-expect 'rx-goedit-state-save-ok' --timeout 300

vgate_assert 14 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 14 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 14 serial-contains 'goedit: declare accepted'
vgate_assert 14 serial-contains 'goedit: read /host/EDIT/STATE.TXT n=17'

vgate_assert 14 serial-absent 'goedit: state restored'

vgate_assert 14 serial-contains 'goedit: goto line=2 offset=6'
vgate_assert 14 serial-contains "goedit: find 'mma' hit=1/1"
vgate_assert 14 serial-contains 'goedit: undo n=0 cur=16'
vgate_assert 14 serial-contains 'goedit: redo n=0 cur=14'
vgate_assert 14 serial-contains 'goedit: mark set'
vgate_assert 14 serial-contains 'goedit: status line=3/4 col=2 sel=2 *'
vgate_assert 14 serial-contains 'goedit: saved /host/EDIT/STATE.TXT n=15'

vgate_assert 14 serial-contains 'gotabwm: state ask id='
vgate_assert 14 serial-contains 'gotabwm: state save id='
vgate_assert 14 serial-contains ' ver=1'
vgate_assert 14 serial-contains 'gotabwm: snapshot saved '
vgate_assert 14 serial-absent 'gotabwm: state drop'

vgate_assert 14 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-14-python-01
vgate_assert 14 serial-contains 'rx-goedit-state-save-ok'
vgate_assert 14 serial-absent '[EXC] parking:'
vgate_assert 14 serial-absent 'exited status=139'

# --- Run 15: the restore half ---

vgate_file script-15.txt <<'EOF'
set GOMAXPROCS=1
vf rm SNAPSHOT.BUNDLE
wm
exec GOTABWM.ELF
EOF

vgate_file script2-15.txt <<'EOF'
dui focus 0
EOF

vgate_file script3-15.txt <<'EOF'
wm
dui
echo rx-goedit-state-restore-ok
EOF

vgate_run 15 -- \
    --screen '$RUN_DIR/screen-15' \
    --via-virtio \
    --script '$RUN_DIR/script-15.txt' \
    --script2 '$RUN_DIR/script2-15.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-z' \
    --input-chords-after 'goedit: status line=3/4 col=2 sel=2' \
    --script3 '$RUN_DIR/script3-15.txt' \
    --script3-after 'goedit: undo n=0' \
    --script-expect 'rx-goedit-state-restore-ok' --timeout 300

vgate_assert 15 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 15 serial-contains 'gotabwm: session load n=1 mode=restore'
vgate_assert 15 serial-contains 'gotabwm: session reexec n=1'
vgate_assert 15 serial-contains 'gotabwm: session exec GOEDIT.ELF'
vgate_assert 15 serial-contains 'gotabwm: session live n=1'

vgate_assert 15 serial-contains 'goedit: read /host/EDIT/STATE.TXT n=15'

vgate_assert 15 serial-contains 'gotabwm: state restore id='
vgate_assert 15 serial-contains ' ver=1'
vgate_assert 15 serial-contains 'goedit: state restored cur=12 sel=12..14 undo=1 redo=0 fh=1 gh=1'
vgate_assert 15 serial-absent 'goedit: state stale'
vgate_assert 15 serial-absent 'gotabwm: state drop'

vgate_assert 15 serial-contains 'goedit: status line=3/4 col=2 sel=2'

vgate_assert 15 serial-contains 'goedit: undo n=0 cur=16'
vgate_assert 15 serial-contains 'rx-goedit-state-restore-ok'
vgate_assert 15 serial-absent '[EXC] parking:'
vgate_assert 15 serial-absent 'exited status=139'

# --- Run 16: WEB as the state client — a real session, not the ---
# WEB.ELF opens /host/FORM.HTML (taller than the 720 CSS px viewport), pagedown leaves a real
# scroll offset, tab focuses the text input and five letters land in it, tab+space checks the
# checkbox, tab+down moves the select to "beta" — then ctrl-shift-s has the seat ask and the app
# stage its v1 blob: url + scroll + zoom + the field values.

vgate_file script-16.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm SNAPSHOT.BUNDLE
wm
exec GOTABWM.ELF
EOF

vgate_file script2-16.txt <<'EOF'
dui focus 0
exec WEB.ELF /host/FORM.HTML
EOF

vgate_file script3-16.txt <<'EOF'
wm
dui
echo rx-web-state-save-ok
EOF

vgate_run 16 -- \
    --screen '$RUN_DIR/screen-16' \
    --via-virtio \
    --script '$RUN_DIR/script-16.txt' \
    --script2 '$RUN_DIR/script2-16.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'pagedown,tab,h,e,l,l,o,tab,space,tab,down,ctrl-shift-s' \
    --input-chords-after 'web: ready' \
    --script3 '$RUN_DIR/script3-16.txt' \
    --script3-after 'gotabwm: snapshot saved' \
    --script-expect 'rx-web-state-save-ok' --timeout 300

vgate_assert 16 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 16 serial-contains 'gotabwm: registered'
vgate_assert 16 serial-contains 'exec: loaded WEB.ELF'
vgate_assert 16 serial-contains 'web: url /host/FORM.HTML'
vgate_assert 16 serial-contains 'web: ready'

vgate_assert 16 serial-absent 'web: state restored'
vgate_assert 16 serial-absent 'web: state refused'

vgate_assert 16 serial-contains 'gotabwm: state ask id='
vgate_assert 16 serial-contains 'gotabwm: state save id='
vgate_assert 16 serial-contains ' ver=1'
vgate_assert 16 serial-contains 'gotabwm: snapshot saved '
vgate_assert 16 serial-absent 'gotabwm: state drop'

vgate_assert 16 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-16-python-01
vgate_assert 16 serial-contains 'rx-web-state-save-ok'
vgate_assert 16 serial-absent '[EXC] parking:'
vgate_assert 16 serial-absent 'exited status=139'

# --- Run 17: the restore half ---

vgate_file script-17.txt <<'EOF'
set GOMAXPROCS=1
vf rm SNAPSHOT.BUNDLE
wm
exec GOTABWM.ELF
EOF

vgate_file script2-17.txt <<'EOF'
dui focus 0
EOF

vgate_file script3-17.txt <<'EOF'
wm
dui
echo rx-web-state-restore-ok
EOF

vgate_run 17 -- \
    --screen '$RUN_DIR/screen-17' \
    --via-virtio \
    --script '$RUN_DIR/script-17.txt' \
    --script2 '$RUN_DIR/script2-17.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-17.txt' \
    --script3-after 'web: state restored' \
    --script-expect 'rx-web-state-restore-ok' --timeout 300

vgate_assert 17 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 17 serial-contains 'gotabwm: session load n=1 mode=restore'
vgate_assert 17 serial-contains 'gotabwm: session reexec n=1'
vgate_assert 17 serial-contains 'gotabwm: session exec WEB.ELF'
vgate_assert 17 serial-contains 'gotabwm: session live n=1'

vgate_assert 17 serial-contains 'web: url /host/FORM.HTML'
vgate_assert 17 serial-contains 'gotabwm: state restore id='
vgate_assert 17 serial-contains ' ver=1'
vgate_assert 17 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-17-python-01
vgate_assert 17 serial-absent 'web: state refused'
vgate_assert 17 serial-absent 'gotabwm: state drop'
vgate_assert 17 serial-contains 'rx-web-state-restore-ok'
vgate_assert 17 serial-absent '[EXC] parking:'
vgate_assert 17 serial-absent 'exited status=139'

# --- Run 18: the session-fidelity acceptance — ONE live session ---
# GOTERM + WEB.ELF open first (one script2 — their strip order races but nothing below reads it:
# NEITHER takes typed input).
# The run's end IS the hard kill: the expect matches mid-session, VMRunner exits, and the
# machine stops existing — no suspend, no vzsave, nothing but the crash-safe SESSION.TABS
# publish crossing onto the share.

vgate_file script-18.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm SNAPSHOT.BUNDLE
wm
exec GOTABWM.ELF
EOF

vgate_file script2-18.txt <<'EOF'
dui focus 0
exec GOTERM.ELF
exec WEB.ELF /host/FORM.HTML
EOF

vgate_file script3-18.txt <<'EOF'
exec GOEDIT.ELF /host/EDIT/M125G.TXT
EOF

vgate_run 18 -- \
    --screen '$RUN_DIR/screen-18' \
    --via-virtio \
    --script '$RUN_DIR/script-18.txt' \
    --script2 '$RUN_DIR/script2-18.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-18.txt' \
    --script3-after 'gotabwm: session write n=2' \
    --input-chords 'z,z,z,ctrl-shift-s' \
    --input-chords-after 'goedit: present' \
    --script-expect 'gotabwm: snapshot saved' --timeout 300

vgate_assert 18 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 18 serial-contains 'gotabwm: registered'
vgate_assert 18 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 18 serial-contains 'goterm: declare accepted'
vgate_assert 18 serial-contains 'goterm: attached'
vgate_assert 18 serial-contains 'goterm: prompt'
vgate_assert 18 serial-contains 'exec: loaded WEB.ELF'
vgate_assert 18 serial-contains 'web: url /host/FORM.HTML'
vgate_assert 18 serial-contains 'web: ready'
vgate_assert 18 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 18 serial-contains 'goedit: declare accepted'
vgate_assert 18 serial-contains 'goedit: read /host/EDIT/M125G.TXT n=14'
vgate_assert 18 serial-contains 'goedit: present'

vgate_assert 18 serial-absent 'state restored'

vgate_assert 18 serial-contains 'goedit: status line=2/2 col=4 *'

vgate_assert 18 serial-count 'gotabwm: state ask id=' 3
vgate_assert 18 serial-count 'gotabwm: state save id=' 3
vgate_assert 18 serial-contains 'gotabwm: session write n=3'
vgate_assert 18 serial-contains 'gotabwm: snapshot saved '
vgate_assert 18 serial-absent 'gotabwm: state drop'

vgate_assert 18 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-18-python-01
vgate_assert 18 serial-absent '[EXC] parking:'
vgate_assert 18 serial-absent 'exited status=139'

# --- Run 19: the restart half ---

vgate_file script-19.txt <<'EOF'
set GOMAXPROCS=1
vf rm SNAPSHOT.BUNDLE
wm
exec GOTABWM.ELF
EOF

vgate_file script2-19.txt <<'EOF'
dui focus 0
EOF

vgate_file script3-19.txt <<'EOF'
wm
dui
echo rx-m125g-back-ok
EOF

vgate_run 19 -- \
    --screen '$RUN_DIR/screen-19' \
    --via-virtio \
    --script '$RUN_DIR/script-19.txt' \
    --script2 '$RUN_DIR/script2-19.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-19.txt' \
    --script3-after 'gotabwm: session live n=3' \
    --script-expect 'rx-m125g-back-ok' --script-expect-tail 15 --timeout 300

vgate_assert 19 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 19 serial-contains 'gotabwm: registered'
# The restart: the kill-surviving file decoded, all three rows re-exec'd (session exec names the
# BIN, never the loader's `exec: loaded` — the seat's own spawn path carries no argv).
vgate_assert 19 serial-contains 'gotabwm: session load n=3 mode=restore'
vgate_assert 19 serial-contains 'gotabwm: session reexec n=3'
vgate_assert 19 serial-contains 'gotabwm: session exec GOTERM.ELF'
vgate_assert 19 serial-contains 'gotabwm: session exec WEB.ELF'
vgate_assert 19 serial-contains 'gotabwm: session exec GOEDIT.ELF'
vgate_assert 19 serial-contains 'gotabwm: session live n=3'

vgate_assert 19 serial-count 'gotabwm: state restore id=' 3
vgate_assert 19 serial-absent 'gotabwm: session drop'
vgate_assert 19 serial-absent 'gotabwm: state drop'
vgate_assert 19 serial-absent 'state refused'
vgate_assert 19 serial-absent 'goedit: state stale'
vgate_assert 19 serial-absent 'state mismatch'

vgate_assert 19 serial-contains 'goterm: state restored cwd=/M125G'
vgate_assert 19 serial-contains 'web: state restored url=/host/FORM.HTML'
vgate_assert 19 serial-contains 'goedit: state restored cur=17'
vgate_assert 19 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-19-python-01
vgate_assert 19 serial-contains 'rx-m125g-back-ok'
vgate_assert 19 serial-absent '[EXC] parking:'
vgate_assert 19 serial-absent 'exited status=139'

# --- Run 20: the split is a tree ---

vgate_file script-20.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm SESSION.PANES
vf rm SNAPSHOT.BUNDLE
vf rm SNAPSHOT.RESTORE
wm
exec GOTABWM.ELF
EOF

vgate_file script2-20.txt <<'EOF'
dui focus 0
exec GOCALC.ELF
exec NOTE.ELF
exec GOEDIT.ELF
EOF

vgate_file script3-20.txt <<'EOF'
wm
dui
echo rx-gotabwm-tree-ok
EOF

vgate_run 20 -- \
    --screen '$RUN_DIR/screen-20' \
    --script '$RUN_DIR/script-20.txt' \
    --script2 '$RUN_DIR/script2-20.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-shift-v,ctrl-shift-v,ctrl-alt-right,ctrl-alt-left,ctrl-alt-down,ctrl-shift-s' \
    --input-chords-after 'gotabwm: rail n=3' \
    --script3 '$RUN_DIR/script3-20.txt' \
    --script3-after 'gotabwm: snapshot saved' \
    --script-expect 'rx-gotabwm-tree-ok' --timeout 300

vgate_assert 20 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 20 serial-contains 'gotabwm: registered'
vgate_assert 20 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 20 serial-contains 'gotabwm: rail n=3'

vgate_assert 20 serial-contains 'gotabwm: split v'
vgate_assert 20 serial-contains 'gotabwm: split h'
vgate_assert 20 serial-contains 'x=0 y=22 w=640 h=335'
vgate_assert 20 serial-contains 'x=0 y=357 w=640 h=335'
vgate_assert 20 serial-contains 'x=640 y=22 w=640 h=670'

vgate_assert 20 serial-contains 'gotabwm: tab focus id='

vgate_assert 20 serial-contains 'gotabwm: panes write n=3'
vgate_assert 20 serial-contains 'gotabwm: session write n=3'
vgate_assert 20 serial-contains 'gotabwm: snapshot saved'
vgate_assert 20 serial-contains 'rx-gotabwm-tree-ok'
vgate_assert 20 serial-absent 'gotabwm: panes bad'
vgate_assert 20 serial-absent '[EXC] parking:'
vgate_assert 20 serial-absent 'exited status=139'
vgate_assert 20 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-20-python-01

# --- Run 21: the snapshot restore round-trip ---

vgate_file script-21.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm SESSION.PANES
vf open SNAPSHOT.RESTORE
vf write 0 1
wm
exec GOTABWM.ELF
EOF

vgate_file script3-21.txt <<'EOF'
wm
dui
echo rx-gotabwm-tree-restore-ok
EOF

vgate_run 21 -- \
    --screen '$RUN_DIR/screen-21' \
    --script '$RUN_DIR/script-21.txt' \
    --script3 '$RUN_DIR/script3-21.txt' \
    --script3-after 'gotabwm: snapshot restore' \
    --script-expect 'rx-gotabwm-tree-restore-ok' --timeout 300

vgate_assert 21 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 21 serial-contains 'gotabwm: snapshot restore'
vgate_assert 21 serial-contains 'gotabwm: session load n=3 mode=restore'
vgate_assert 21 serial-contains 'gotabwm: panes load n=3'
vgate_assert 21 serial-contains 'gotabwm: session reexec n=3'
vgate_assert 21 serial-contains 'gotabwm: session live n=3'
vgate_assert 21 serial-contains 'rx-gotabwm-tree-restore-ok'
vgate_assert 21 serial-absent 'gotabwm: panes bad'
vgate_assert 21 serial-absent '[EXC] parking:'
vgate_assert 21 serial-absent 'exited status=139'
vgate_assert 21 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-21-python-01

# --- Run 22: spaces — named tab groups ---

vgate_file script-22.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm SESSION.PANES
vf rm SNAPSHOT.BUNDLE
vf rm SNAPSHOT.RESTORE
vf mv GOEMOJI.ELF GOEMOJI.TMP
wm
exec GOTABWM.ELF
EOF

vgate_file script2-22.txt <<'EOF'
dui focus 0
exec GOCALC.ELF
exec NOTE.ELF
EOF

vgate_file script3-22.txt <<'EOF'
wm
dui
echo rx-gotabwm-spaces-ok
EOF

vgate_run 22 -- \
    --screen '$RUN_DIR/screen-22' \
    --script '$RUN_DIR/script-22.txt' \
    --script2 '$RUN_DIR/script2-22.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-alt-pagedown,ctrl-space,e,d,i,t,return,ctrl-alt-pageup,ctrl-shift-p,m,o,v,e,space,t,o,return,ctrl-shift-e,ctrl-shift-s' \
    --input-chords-after 'gotabwm: rail n=2' \
    --script3 '$RUN_DIR/script3-22.txt' \
    --script3-after 'gotabwm: snapshot saved' \
    --script-expect 'rx-gotabwm-spaces-ok' --timeout 300

vgate_assert 22 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 22 serial-contains 'gotabwm: registered'

vgate_assert 22 serial-contains 'gotabwm: space new name=2'
vgate_assert 22 serial-contains 'gotabwm: space switch 1->2'
vgate_assert 22 serial-contains 'gotabwm: space switch 2->1'
vgate_assert 22 serial-contains ' space=1'

vgate_assert 22 serial-contains 'gotabwm: launcher exec GOEDIT.ELF'
vgate_assert 22 serial-contains 'gotabwm: palette run move-to-space 2'
vgate_assert 22 serial-contains 'gotabwm: space move id='

vgate_assert 22 serial-contains 'gotabwm: refusal ENOENT exec GOEMOJI.ELF'

vgate_assert 22 serial-contains 'gotabwm: session write n=3'
vgate_assert 22 serial-contains 'gotabwm: session spaces n=2'
vgate_assert 22 serial-contains 'gotabwm: panes write n=0 spaces=2'
vgate_assert 22 serial-contains 'gotabwm: snapshot saved'
vgate_assert 22 serial-contains 'rx-gotabwm-spaces-ok'
vgate_assert 22 serial-absent 'gotabwm: panes bad'
vgate_assert 22 serial-absent 'gotabwm: session bad'
vgate_assert 22 serial-absent '[EXC] parking:'
vgate_assert 22 serial-absent 'exited status=139'
vgate_assert 22 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-22-python-01

# --- Run 23: the snapshot restore ---

vgate_file script-23.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm SESSION.PANES
vf open SNAPSHOT.RESTORE
vf write 0 1
wm
exec GOTABWM.ELF
EOF

vgate_file script3-23.txt <<'EOF'
wm
dui
echo rx-gotabwm-spaces-restore-ok
EOF

vgate_run 23 -- \
    --screen '$RUN_DIR/screen-23' \
    --script '$RUN_DIR/script-23.txt' \
    --input-chords 'ctrl-alt-pagedown,ctrl-alt-pageup' \
    --input-chords-after 'gotabwm: session live n=3' \
    --script3 '$RUN_DIR/script3-23.txt' \
    --script3-after 'gotabwm: space switch 2->1' \
    --script-expect 'rx-gotabwm-spaces-restore-ok' --timeout 300

vgate_assert 23 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 23 serial-contains 'gotabwm: snapshot restore'
vgate_assert 23 serial-contains 'gotabwm: session load n=3 mode=restore'
vgate_assert 23 serial-contains 'gotabwm: session spaces n=2 cur=1'
vgate_assert 23 serial-contains 'gotabwm: panes load n=0 spaces=2'
vgate_assert 23 serial-contains 'gotabwm: session reexec n=3'
vgate_assert 23 serial-contains 'gotabwm: session live n=3'

vgate_assert 23 serial-contains 'gotabwm: rail n=2'
vgate_assert 23 serial-contains ' space=1'

vgate_assert 23 serial-contains 'gotabwm: space switch 1->2'
vgate_assert 23 serial-contains 'gotabwm: space switch 2->1'
vgate_assert 23 serial-contains 'rx-gotabwm-spaces-restore-ok'
vgate_assert 23 serial-absent 'gotabwm: panes bad'
vgate_assert 23 serial-absent 'gotabwm: session bad'
vgate_assert 23 serial-absent '[EXC] parking:'
vgate_assert 23 serial-absent 'exited status=139'

# --- Run 24: pane posture — zoom, rail drag into a pane, MRU ---
# Chord/pointer choreography (each stage waits on the previous leg's own marker): ctrl-shift-v
# split the focused pane (last declarer takes the left leaf, the other tab the right) palette
# "Zoom pane" the focused leaf goes full-viewport, the sibling parks hidden — the script3 `dui`
# dump lands INSIDE the zoom window (it fires on `zoom on` and the ~4 s of restore-palette
# keystrokes hold the posture open), so the kernel registry is the scanout probe: zoomed rect
# 0,22,1280,670 and the parked user window visible=0. palette "Restore panes" the tree re-lands
# (`zoom off`) two rail drags onto the right pane — cell1's tab drops (swap), then cell0's (now
# the left leaf after the first swap) drops back: exactly two `pane drop` markers, ending in the
# original placement click cell1's body re-focuses it (feeds the MRU ring) click cell1's close-x
# a focused close: `focus restore id= why=close` names the most recent survivor The run ends on
# the seat's `focus restore` marker — the last leg's own evidence, so no script-supplied tail
# can outrun it.
vgate_file script-24.txt <<'EOF2'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm SESSION.PANES
vf rm SNAPSHOT.BUNDLE
vf rm SNAPSHOT.RESTORE
wm
exec GOTABWM.ELF
EOF2

vgate_file script2-24.txt <<'EOF2'
dui focus 0
exec GOCALC.ELF
exec NOTE.ELF
EOF2

vgate_file script3-24.txt <<'EOF2'
dui
EOF2

vgate_run 24 -- \
    --screen '$RUN_DIR/screen-24' \
    --via-virtio \
    --script '$RUN_DIR/script-24.txt' \
    --script2 '$RUN_DIR/script2-24.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-shift-v,ctrl-shift-p,z,o,o,m,space,p,a,n,e,return,ctrl-shift-p,r,e,s,t,o,r,e,space,p,a,n,e,s,return' \
    --input-chords-after 'gotabwm: rail n=2' \
    --script3 '$RUN_DIR/script3-24.txt' \
    --script3-after 'gotabwm: zoom on id=' \
    --pointer-virtio '960,8,d;1000,400,u;100,8,d;1000,400,u;700,8,c;1270,8,c' \
    --pointer-virtio-after 'gotabwm: zoom off' \
    --script-expect 'gotabwm: focus restore' --timeout 300

vgate_assert 24 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 24 serial-contains 'gotabwm: registered'
vgate_assert 24 serial-contains 'gotabwm: mode live'
vgate_assert 24 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 24 serial-contains 'exec: loaded NOTE.ELF'
vgate_assert 24 serial-contains 'gotabwm: rail n=2'
vgate_assert 24 serial-contains 'gotabwm: split v'

vgate_assert 24 serial-contains 'gotabwm: palette run zoom-pane'
vgate_assert 24 serial-contains 'gotabwm: zoom on id='
vgate_assert 24 serial-contains 'gotabwm: palette run restore-panes'
vgate_assert 24 serial-contains 'gotabwm: zoom off'

vgate_assert 24 serial-contains 'gotabwm: pane drop id='
vgate_assert 24 serial-contains ' leaf='
vgate_assert 24 serial-contains 'gotabwm: tab close id='
vgate_assert 24 serial-contains 'gotabwm: focus restore id='
vgate_assert 24 serial-contains ' why=close'
vgate_assert 24 serial-absent 'gotabwm: panes bad'
vgate_assert 24 serial-absent '[EXC] parking:'
vgate_assert 24 serial-absent 'exited status=139'
# Zoom ordering + the zoomed LAYOUT dump: the layout lines between `zoom on` and `zoom off` show
# the zoomed tab at the full viewport with focus=1 (the dump names the applied rect, not the
# tree's).
vgate_assert 24 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-24-python-01

vgate_assert 24 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-24-python-02

vgate_assert 24 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-24-python-03

vgate_assert 24 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-24-python-04

# --- Run 25: the visible space switcher — rail pills and the ---
# The pointer leg waits on the palette's own switch marker, so the click lands on space 3's
# painted rail: pill "1" is the leftmost of the right-aligned strip (8px bitmap metrics on this
# share — no FONTS.TXT — so pills are 16 px wide ending 4 px short of the edge:
# [1220,1236)x[3,19)); the click at 1228,11 prints `space pick 1` then `space switch 3->1`.
# script3 rides the pick marker; its rx echo keys the screenshot — many ticks sit between the
# last switch and the grab (the run-05 idiom), so the frame is the settled space-1 rail with
# pill "1" on the Accent plate.
vgate_file script-25.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm SESSION.PANES
vf rm SNAPSHOT.BUNDLE
vf rm SNAPSHOT.RESTORE
wm
exec GOTABWM.ELF
EOF

vgate_file script2-25.txt <<'EOF'
dui focus 0
exec GOCALC.ELF
exec NOTE.ELF
EOF

vgate_file script3-25.txt <<'EOF'
wm
dui
echo rx-gotabwm-space-switcher-ok
EOF

vgate_run 25 -- \
    --screen '$RUN_DIR/screen-25' \
    --screenshot-after 'rx-gotabwm-space-switcher-ok' \
    --script '$RUN_DIR/script-25.txt' \
    --script2 '$RUN_DIR/script2-25.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-alt-pagedown,ctrl-alt-pagedown,ctrl-alt-pageup,ctrl-alt-pageup,ctrl-shift-p,m,o,v,e,space,3,return,ctrl-shift-p,s,w,i,t,c,h,space,t,o,space,3,return' \
    --input-chords-after 'gotabwm: rail n=2' \
    --pointer-virtio '1228,11,c' \
    --pointer-virtio-after 'gotabwm: space switch 1->3' \
    --script3 '$RUN_DIR/script3-25.txt' \
    --script3-after 'gotabwm: space pick 1' \
    --script-expect 'rx-gotabwm-space-switcher-ok' --timeout 300

vgate_assert 25 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 25 serial-contains 'gotabwm: registered'
vgate_assert 25 serial-contains 'gotabwm: mode live'
vgate_assert 25 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 25 serial-contains 'exec: loaded NOTE.ELF'
vgate_assert 25 serial-contains 'gotabwm: rail n=2'

vgate_assert 25 serial-contains 'gotabwm: space new name=2'
vgate_assert 25 serial-contains 'gotabwm: space new name=3'
vgate_assert 25 serial-contains 'gotabwm: space switch 1->2'
vgate_assert 25 serial-contains 'gotabwm: space switch 2->3'
vgate_assert 25 serial-contains 'gotabwm: space switch 2->1'

vgate_assert 25 serial-contains 'gotabwm: palette run move-to-space 3'
vgate_assert 25 serial-contains 'gotabwm: space move id='
vgate_assert 25 serial-contains 'gotabwm: palette run switch-to-space 3'
vgate_assert 25 serial-contains 'gotabwm: space switch 1->3'

vgate_assert 25 serial-contains ' space=3'
vgate_assert 25 serial-contains ' space=1'

vgate_assert 25 serial-contains 'gotabwm: space pick 1'
vgate_assert 25 serial-contains 'gotabwm: space switch 3->1'
vgate_assert 25 serial-contains 'gotabwm: session spaces n=3'
vgate_assert 25 serial-contains 'rx-gotabwm-space-switcher-ok'
vgate_assert 25 serial-absent 'gotabwm: panes bad'
vgate_assert 25 serial-absent 'gotabwm: session bad'
vgate_assert 25 serial-absent '[EXC] parking:'
vgate_assert 25 serial-absent 'exited status=139'

vgate_assert 25 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-25-python-01
# Scoped to the full-viewport tab rows (the seat's own small sink/chrome windows are user-kind
# too): Calc shown on space 1, the moved Note parked on space 3.
vgate_assert 25 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-25-python-02

vgate_assert 25 snapshot-archive 'screen-25-after*' tools/gate/spec-support/go-wm-tabs.pyar assert-25-snapshot-01

# --- Run 26: pair A save — GOPAINT + GOASSIST ---

vgate_file script-26.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm SESSION.PANES
vf rm SNAPSHOT.BUNDLE
vf rm SNAPSHOT.RESTORE
wm
exec GOTABWM.ELF
EOF

vgate_file script2-26.txt <<'EOF'
dui focus 0
exec GOPAINT.ELF /host/PAINT.QOI
EOF

vgate_file script3-26.txt <<'EOF'
exec GOASSIST.ELF
EOF

vgate_run 26 -- \
    --screen '$RUN_DIR/screen-26' \
    --via-virtio \
    --script '$RUN_DIR/script-26.txt' \
    --script2 '$RUN_DIR/script2-26.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-26.txt' \
    --script3-after 'gopaint: ready' \
    --input-chords 'h,i,return,ctrl-shift-s' \
    --input-chords-after 'goassist: present' \
    --script-expect 'gotabwm: snapshot saved' --timeout 420

vgate_assert 26 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 26 serial-contains 'gotabwm: registered'
vgate_assert 26 serial-contains 'exec: loaded GOPAINT.ELF'
vgate_assert 26 serial-contains 'gopaint: loaded /host/PAINT.QOI'
vgate_assert 26 serial-contains 'gopaint: ready'
vgate_assert 26 serial-contains 'exec: loaded GOASSIST.ELF'
vgate_assert 26 serial-contains 'goassist: declare accepted'
vgate_assert 26 serial-contains 'goassist: present'
vgate_assert 26 serial-contains 'goassist: committed conv='
vgate_assert 26 serial-count 'gotabwm: state ask id=' 2
vgate_assert 26 serial-count 'gotabwm: state save id=' 2
vgate_assert 26 serial-contains 'gotabwm: snapshot saved'
vgate_assert 26 serial-absent 'goassist: state refused'
vgate_assert 26 serial-absent 'gopaint: state stale'
vgate_assert 26 serial-absent 'gotabwm: state drop'
vgate_assert 26 serial-absent '[EXC] parking:'
vgate_assert 26 serial-absent 'exited status=139'

# --- Run 27: pair A restore — the seat re-execs both recorded bins ---
# (both declare their ELF names, so no alias is needed) and each app's own marker reports the
# blob back: Assist's conv name/turns, Paint's file.

vgate_file script-27.txt <<'EOF'
set GOMAXPROCS=1
vf rm SNAPSHOT.BUNDLE
wm
exec GOTABWM.ELF
EOF

vgate_file script2-27.txt <<'EOF'
dui focus 0
EOF

vgate_file script3-27.txt <<'EOF'
wm
dui
echo rx-audit-a-rest-ok
EOF

vgate_run 27 -- \
    --screen '$RUN_DIR/screen-27' \
    --via-virtio \
    --script '$RUN_DIR/script-27.txt' \
    --script2 '$RUN_DIR/script2-27.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-27.txt' \
    --script3-after 'gotabwm: session live n=2' --script3-delay 8 \
    --script-expect 'rx-audit-a-rest-ok' --timeout 300

vgate_assert 27 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 27 serial-contains 'gotabwm: session load n=2 mode=restore'
vgate_assert 27 serial-contains 'gotabwm: session reexec n=2'
vgate_assert 27 serial-contains 'gotabwm: session exec GOPAINT.ELF'
vgate_assert 27 serial-contains 'gotabwm: session exec GOASSIST.ELF'
vgate_assert 27 serial-contains 'gotabwm: session live n=2'
vgate_assert 27 serial-count 'gotabwm: state restore id=' 2
vgate_assert 27 serial-contains 'goassist: state restored conv='
vgate_assert 27 serial-contains ' turns='
vgate_assert 27 serial-contains 'gopaint: state restored file=/host/PAINT.QOI'
vgate_assert 27 serial-contains 'rx-audit-a-rest-ok'
vgate_assert 27 serial-absent 'goassist: state refused'
vgate_assert 27 serial-absent 'gopaint: state stale'
vgate_assert 27 serial-absent 'gotabwm: state drop'
vgate_assert 27 serial-absent '[EXC] parking:'
vgate_assert 27 serial-absent 'exited status=139'

# --- Run 28: pair B save — GOREADER + GOSHEET ---

vgate_file script-28.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm SESSION.PANES
vf rm SNAPSHOT.BUNDLE
vf rm SNAPSHOT.RESTORE
wm
exec GOTABWM.ELF
EOF

vgate_file script2-28.txt <<'EOF'
dui focus 0
exec GOREADER.ELF /host/AUDIT.PDF
EOF

vgate_file script3-28.txt <<'EOF'
exec GOSHEET.ELF
EOF

vgate_run 28 -- \
    --screen '$RUN_DIR/screen-28' \
    --via-virtio \
    --script '$RUN_DIR/script-28.txt' \
    --script2 '$RUN_DIR/script2-28.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-28.txt' \
    --script3-after 'goreader: ready' \
    --input-chords '5,return,down,=,a,1,+,a,1,return,ctrl-shift-s' \
    --input-chords-after 'gosheet: present' \
    --script-expect 'gotabwm: snapshot saved' --timeout 420

vgate_assert 28 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 28 serial-contains 'gotabwm: registered'
vgate_assert 28 serial-contains 'exec: loaded GOREADER.ELF'
vgate_assert 28 serial-contains 'goreader: loaded AUDIT.PDF pages=3'
vgate_assert 28 serial-contains 'goreader: ready'
vgate_assert 28 serial-contains 'exec: loaded GOSHEET.ELF'
vgate_assert 28 serial-contains 'gosheet: declare accepted'
vgate_assert 28 serial-contains 'gosheet: present'
vgate_assert 28 serial-contains "gosheet: set A1 := '5' -> 5"
vgate_assert 28 serial-contains "gosheet: set A2 := '=a1+a1' -> 10"
vgate_assert 28 serial-contains 'goreader: state saved n='
vgate_assert 28 serial-contains 'gosheet: state saved n='
vgate_assert 28 serial-count 'gotabwm: state ask id=' 2
vgate_assert 28 serial-count 'gotabwm: state save id=' 2
vgate_assert 28 serial-contains 'gotabwm: snapshot saved'
vgate_assert 28 serial-absent 'gosheet: state stale'
vgate_assert 28 serial-absent 'gosheet: state oversize'
vgate_assert 28 serial-absent 'goreader: refuse'
vgate_assert 28 serial-absent 'gotabwm: state drop'
vgate_assert 28 serial-absent '[EXC] parking:'
vgate_assert 28 serial-absent 'exited status=139'

# --- Run 29: pair B restore — the sheet row re-execs its ELF-named ---

vgate_file script-29.txt <<'EOF'
set GOMAXPROCS=1
vf rm SNAPSHOT.BUNDLE
wm
exec GOTABWM.ELF
EOF

vgate_file script2-29.txt <<'EOF'
dui focus 0
EOF

vgate_file script3-29.txt <<'EOF'
wm
dui
echo rx-audit-b-rest-ok
EOF

vgate_run 29 -- \
    --screen '$RUN_DIR/screen-29' \
    --via-virtio \
    --script '$RUN_DIR/script-29.txt' \
    --script2 '$RUN_DIR/script2-29.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-29.txt' \
    --script3-after 'gotabwm: session live n=2' --script3-delay 8 \
    --script-expect 'rx-audit-b-rest-ok' --timeout 300

vgate_assert 29 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 29 serial-contains 'gotabwm: session load n=2 mode=restore'
vgate_assert 29 serial-contains 'gotabwm: session reexec n=2'
vgate_assert 29 serial-contains 'gotabwm: session exec GOSHEET.ELF'
vgate_assert 29 serial-contains 'gotabwm: session exec GOREADER.ELF'
vgate_assert 29 serial-contains 'gotabwm: session live n=2'
vgate_assert 29 serial-count 'gotabwm: state restore id=' 2
vgate_assert 29 serial-contains 'goreader: loaded AUDIT.PDF'
vgate_assert 29 serial-contains 'goreader: restored page='
vgate_assert 29 serial-contains 'gosheet: state restored cells=2'
vgate_assert 29 serial-contains 'rx-audit-b-rest-ok'
vgate_assert 29 serial-absent 'gosheet: state stale'
vgate_assert 29 serial-absent 'goreader: state stale'
vgate_assert 29 serial-absent 'gotabwm: state drop'
vgate_assert 29 serial-absent '[EXC] parking:'
vgate_assert 29 serial-absent 'exited status=139'

# --- Run 30: pair C save — GOMINE + GOCLOCK ---

vgate_file script-30.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm SESSION.PANES
vf rm SNAPSHOT.BUNDLE
vf rm SNAPSHOT.RESTORE
wm
exec GOTABWM.ELF
EOF

vgate_file script2-30.txt <<'EOF'
dui focus 0
exec GOMINE.ELF 1 1
EOF

vgate_file script3-30.txt <<'EOF'
exec GOCLOCK.ELF
EOF

vgate_run 30 -- \
    --screen '$RUN_DIR/screen-30' \
    --via-virtio \
    --script '$RUN_DIR/script-30.txt' \
    --script2 '$RUN_DIR/script2-30.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-30.txt' \
    --script3-after 'gomine: present' \
    --input-chords 'right,right,right,2,3,5,9,return,ctrl-shift-s' \
    --input-chords-after 'goclock: painted epoch=' \
    --script-expect 'gotabwm: snapshot saved' --timeout 420

vgate_assert 30 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 30 serial-contains 'gotabwm: registered'
vgate_assert 30 serial-contains 'exec: loaded GOMINE.ELF'
vgate_assert 30 serial-contains 'gomine: seed 1 size=intermediate'
vgate_assert 30 serial-contains 'gomine: present'
vgate_assert 30 serial-contains 'exec: loaded GOCLOCK.ELF'
vgate_assert 30 serial-contains 'goclock: declare accepted'
vgate_assert 30 serial-contains 'goclock: tab alarm'
vgate_assert 30 serial-contains 'goclock: alarm armed 23:59'
vgate_assert 30 serial-contains 'goclock: alarm saved'
vgate_assert 30 serial-contains 'goclock: state posted'
vgate_assert 30 serial-contains 'gomine: state saved len='
vgate_assert 30 serial-count 'gotabwm: state ask id=' 2
vgate_assert 30 serial-count 'gotabwm: state save id=' 2
vgate_assert 30 serial-contains 'gotabwm: snapshot saved'
vgate_assert 30 serial-absent 'goclock: alarm save failed'
vgate_assert 30 serial-absent 'gomine: boom'
vgate_assert 30 serial-absent 'gotabwm: state drop'
vgate_assert 30 serial-absent '[EXC] parking:'
vgate_assert 30 serial-absent 'exited status=139'

# --- Run 31: pair C restore — `goclock: state restored` prints only ---

vgate_file script-31.txt <<'EOF'
set GOMAXPROCS=1
vf rm SNAPSHOT.BUNDLE
wm
exec GOTABWM.ELF
EOF

vgate_file script2-31.txt <<'EOF'
dui focus 0
EOF

vgate_file script3-31.txt <<'EOF'
wm
dui
echo rx-audit-c-rest-ok
EOF

vgate_run 31 -- \
    --screen '$RUN_DIR/screen-31' \
    --via-virtio \
    --script '$RUN_DIR/script-31.txt' \
    --script2 '$RUN_DIR/script2-31.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-31.txt' \
    --script3-after 'gotabwm: session live n=2' --script3-delay 8 \
    --script-expect 'rx-audit-c-rest-ok' --timeout 300

vgate_assert 31 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 31 serial-contains 'gotabwm: session load n=2 mode=restore'
vgate_assert 31 serial-contains 'gotabwm: session reexec n=2'
vgate_assert 31 serial-contains 'gotabwm: session exec GOMINE.ELF'
vgate_assert 31 serial-contains 'gotabwm: session exec GOCLOCK.ELF'
vgate_assert 31 serial-contains 'gotabwm: session live n=2'
vgate_assert 31 serial-count 'gotabwm: state restore id=' 2
vgate_assert 31 serial-contains 'goclock: state restored'
vgate_assert 31 serial-contains 'goclock: alarm restored 23:59'
vgate_assert 31 serial-contains 'gomine: state restored size=intermediate'
vgate_assert 31 serial-contains 'rx-audit-c-rest-ok'
vgate_assert 31 serial-absent 'gomine: state stale'
vgate_assert 31 serial-absent 'gotabwm: state drop'
vgate_assert 31 serial-absent '[EXC] parking:'
vgate_assert 31 serial-absent 'exited status=139'

# --- Run 32: pair D save — GOSOL + GOEMOJI ---

vgate_file script-32.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm SESSION.PANES
vf rm SNAPSHOT.BUNDLE
vf rm SNAPSHOT.RESTORE
vf mv GOEMOJI.TMP GOEMOJI.ELF
wm
exec GOTABWM.ELF
EOF

vgate_file script2-32.txt <<'EOF'
dui focus 0
exec GOSOL.ELF --seed=1 --draw=3
EOF

vgate_file script3-32.txt <<'EOF'
exec GOEMOJI.ELF
EOF

vgate_run 32 -- \
    --screen '$RUN_DIR/screen-32' \
    --via-virtio \
    --script '$RUN_DIR/script-32.txt' \
    --script2 '$RUN_DIR/script2-32.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-32.txt' \
    --script3-after 'gosol: ready' \
    --input-chords 'f,i,r,e,ctrl-shift-s' \
    --input-chords-after 'goemoji: present' \
    --script-expect 'gotabwm: snapshot saved' --timeout 420

vgate_assert 32 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 32 serial-contains 'gotabwm: registered'
vgate_assert 32 serial-contains 'exec: loaded GOSOL.ELF'
vgate_assert 32 serial-contains 'gosol: deal seed=1 draw=3'
vgate_assert 32 serial-contains 'gosol: ready'
vgate_assert 32 serial-contains 'exec: loaded GOEMOJI.ELF'
vgate_assert 32 serial-contains 'goemoji: declare accepted'

vgate_assert 32 serial-contains 'goemoji: fonts manifest=missing'
vgate_assert 32 serial-contains 'goemoji: present'
vgate_assert 32 serial-contains 'goemoji: filter q=fire n=1'
vgate_assert 32 serial-contains 'gosol: state save len='
vgate_assert 32 serial-count 'gotabwm: state ask id=' 2
vgate_assert 32 serial-count 'gotabwm: state save id=' 1
vgate_assert 32 serial-contains 'gotabwm: snapshot saved'
vgate_assert 32 serial-absent 'gosol: drop bad'
vgate_assert 32 serial-absent 'gotabwm: state drop'
vgate_assert 32 serial-absent '[EXC] parking:'
vgate_assert 32 serial-absent 'exited status=139'

# --- Run 33: pair D restore — the Solitaire row re-execs GOSOL.ELF ---

vgate_file script-33.txt <<'EOF'
set GOMAXPROCS=1
vf rm SNAPSHOT.BUNDLE
wm
exec GOTABWM.ELF
EOF

vgate_file script2-33.txt <<'EOF'
dui focus 0
EOF

vgate_file script3-33.txt <<'EOF'
wm
dui
echo rx-audit-d-rest-ok
EOF

vgate_run 33 -- \
    --screen '$RUN_DIR/screen-33' \
    --via-virtio \
    --script '$RUN_DIR/script-33.txt' \
    --script2 '$RUN_DIR/script2-33.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-33.txt' \
    --script3-after 'gotabwm: session live n=2' --script3-delay 8 \
    --script-expect 'rx-audit-d-rest-ok' --timeout 300

vgate_assert 33 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 33 serial-contains 'gotabwm: session load n=2 mode=restore'
vgate_assert 33 serial-contains 'gotabwm: session reexec n=2'
vgate_assert 33 serial-contains 'gotabwm: session exec GOSOL.ELF'
vgate_assert 33 serial-contains 'gotabwm: session exec GOEMOJI.ELF'
vgate_assert 33 serial-contains 'gotabwm: session live n=2'
vgate_assert 33 serial-count 'gotabwm: state restore id=' 1
vgate_assert 33 serial-contains 'gosol: restored moves='
vgate_assert 33 serial-contains 'goemoji: open id='
vgate_assert 33 serial-contains 'goemoji: filter q=fire'
vgate_assert 33 serial-contains 'rx-audit-d-rest-ok'
vgate_assert 33 serial-absent 'gosol: deal seed='
vgate_assert 33 serial-absent 'gotabwm: state drop'
vgate_assert 33 serial-absent '[EXC] parking:'
vgate_assert 33 serial-absent 'exited status=139'

# --- Run 34: pair E save — GOVAULT + GOIRC ---
# Vault remains at its create face because no hooks exist to answer the ask.

vgate_file script-34.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm SESSION.PANES
vf rm SNAPSHOT.BUNDLE
vf rm SNAPSHOT.RESTORE
vf rm GOVAULT/VAULT.BIN
wm
exec GOTABWM.ELF
EOF

vgate_file script2-34.txt <<'EOF'
dui focus 0
exec GOVAULT.ELF
EOF

vgate_file script3-34.txt <<'EOF'
exec GOIRC.ELF --ui --host=10.0.0.2 --nick=gate --join '#goirc'
EOF

vgate_run 34 -- \
    --screen '$RUN_DIR/screen-34' \
    --via-virtio \
    --script '$RUN_DIR/script-34.txt' \
    --script2 '$RUN_DIR/script2-34.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-34.txt' \
    --script3-after 'govault: new vault' \
    --input-chords 'tab,return,pageup,pageup,ctrl-shift-s' \
    --input-chords-after 'goirc: consent ask' \
    --script-expect 'gotabwm: snapshot saved' --timeout 420

vgate_assert 34 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 34 serial-contains 'gotabwm: registered'
vgate_assert 34 serial-contains 'exec: loaded GOVAULT.ELF'
vgate_assert 34 serial-contains 'govault: declare accepted'
vgate_assert 34 serial-contains 'govault: new vault'
vgate_assert 34 serial-contains 'exec: loaded GOIRC.ELF'
vgate_assert 34 serial-contains 'goirc: declare accepted'
vgate_assert 34 serial-contains 'goirc: consent ask'
vgate_assert 34 serial-contains 'goirc: consent yes'
vgate_assert 34 serial-contains 'goirc: state saved'
vgate_assert 34 serial-contains 'goirc: dial 10.0.0.2 6667 plain'
vgate_assert 34 serial-count 'gotabwm: state ask id=' 2
vgate_assert 34 serial-count 'gotabwm: state save id=' 1
vgate_assert 34 serial-contains 'gotabwm: snapshot saved'
vgate_assert 34 serial-absent 'goirc: refuse plaintext'
vgate_assert 34 serial-absent 'goirc: state refused'
vgate_assert 34 serial-absent 'gotabwm: state drop'
vgate_assert 34 serial-absent '[EXC] parking:'
vgate_assert 34 serial-absent 'exited status=139'

# --- Run 35: pair E restore + the report ---

vgate_file script-35.txt <<'EOF'
set GOMAXPROCS=1
vf rm SNAPSHOT.BUNDLE
wm
exec GOTABWM.ELF
EOF

vgate_file script2-35.txt <<'EOF'
dui focus 0
EOF

vgate_file script3-35.txt <<'EOF'
wm
dui
echo rx-audit-e-rest-ok
EOF

vgate_run 35 -- \
    --screen '$RUN_DIR/screen-35' \
    --via-virtio \
    --script '$RUN_DIR/script-35.txt' \
    --script2 '$RUN_DIR/script2-35.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-35.txt' \
    --script3-after 'gotabwm: session live n=2' --script3-delay 8 \
    --script-expect 'rx-audit-e-rest-ok' --timeout 300

vgate_assert 35 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 35 serial-contains 'gotabwm: session load n=2 mode=restore'
vgate_assert 35 serial-contains 'gotabwm: session reexec n=2'
vgate_assert 35 serial-contains 'gotabwm: session exec GOVAULT.ELF'
vgate_assert 35 serial-contains 'gotabwm: session exec GOIRC.ELF'
vgate_assert 35 serial-contains 'gotabwm: session live n=2'

vgate_assert 35 serial-count 'gotabwm: state restore id=' 1
vgate_assert 35 serial-contains 'goirc: state restored'
vgate_assert 35 serial-contains 'goirc: dial 10.0.0.2 6667 plain'
vgate_assert 35 serial-absent 'goirc: consent ask'
vgate_assert 35 serial-contains 'govault: new vault'
vgate_assert 35 serial-contains 'rx-audit-e-rest-ok'
vgate_assert 35 serial-absent 'goirc: state refused'
vgate_assert 35 serial-absent 'gotabwm: state drop'
vgate_assert 35 serial-absent '[EXC] parking:'
vgate_assert 35 serial-absent 'exited status=139'

vgate_assert 35 python-archive tools/gate/spec-support/go-wm-tabs.pyar assert-35-python-01
