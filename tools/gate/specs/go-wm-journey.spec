# go-wm-journey.spec — keyboard-only seat acceptance, K=3: tabs, splits, menu/table drive,
# spaces, snapshot bundle, seat/client kill, restore, pixel and byte-level verification.
# This is a dedicated spec because vgate_repeat is spec-global; folding it into another seat
# spec would repeat every unrelated leg and hit non-repeat-safe demo triggers.
# Restore evidence must come after the first seat is killed: `session live n=3` can only be
# printed by the post-kill seat after rehydrating SESSION.TABS/SESSION.PANES.
# Accessibility runs reuse the same drive under high contrast; GOA11Y must read named nodes
# in key order, including seat chrome and adopted GOEDIT outlines.
# HOST PREREQUISITES: setup checks GOTABWM plus the hosted GOCALC/NOTE/GODEMO/GOA11Y ELFs.
# exec-order: assert-proven — every stage gate waits on guest output.

vgate_name go-wm-journey "M137d (#2774): K=3 keyboard-only seat journey — three-pane split, appkit menu bar + table, second space, snapshot -> seat restart -> restore, pixel probes on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 3 BOOTS

vgate_file script.txt <<'EOF'
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm SESSION.PANES
vf rm SNAPSHOT.BUNDLE
vf rm SNAPSHOT.RESTORE
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

# GODEMO execs last, but its strip position is NOT load-bearing: it binds a scanout-sized
# surface (reflow never refuses its rect) and the journey focuses it by TITLE through the
# launcher, so the choreography is the same whatever index it opens at.
vgate_file script2.txt <<'EOF'
dui focus 0
exec GOCALC.ELF
exec NOTE.ELF
exec GOEDIT.ELF
exec GODEMO.ELF
EOF

# It does NOT ride --input-string: those keys travel the cv-input queue routed by kernel focus,
# and the post-kill focus re-arm races `shim resumed` — observed whole-string loss on 02-02
# (keys typed, zero guest echo, restore never ran, 420 s timeout).
# The restore drill inside the same boot: the bundle is already published (script3 rides on
# `snapshot saved`), and the clients die first so no stale window outlives the seat that hosted
# it.
vgate_file script3.txt <<'EOF'
dui focus 0
kill GOCALC.ELF
kill NOTE.ELF
kill GODEMO.ELF
kill GOTABWM.ELF
EOF

vgate_setup_python_archive tools/gate/spec-support/go-wm-journey.pyar setup-01

vgate_run 01 -- \
    --screen '$RUN_DIR/screen-01' \
    --via-virtio --cvc-snap \
    --snapshot-after 'gotabwm: session live n=4' \
    --snapshot-out '$RUN_DIR/snap-01' \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'escape,f10,down,right,right,e,tab,down,down,right,return,ctrl-shift-v,ctrl-shift-v,ctrl-shift-p,m,o,v,e,space,t,o,return,ctrl-alt-pagedown,down,down,down,down,down,down,down,down,down,down,down,down,ctrl-alt-pageup,ctrl-shift-s' \
    --input-chords-after 'godialog: painted' \
    --screenshot-after 'gotabwm: space switch 1->2' \
    --screenshot-after-delay 2 \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'gotabwm: snapshot saved' \
    --host-serial-send 'vf open SNAPSHOT.RESTORE && vf write 0 1 && exec GOTABWM.ELF' \
    --host-cmd-after 'wm: unregistered, shim resumed:send-serial' \
    --script-expect 'gotabwm: session live n=4' --script-expect-tail 20 --timeout 420

# the opt-in seat, live mode
vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-count 'exec: loaded GOTABWM.ELF' 2
vgate_assert 01 serial-count 'gotabwm: registered' 2
vgate_assert 01 serial-contains 'gotabwm: mode live'
# step 1: four tabs, three panes
vgate_assert 01 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 01 serial-contains 'exec: loaded NOTE.ELF'
vgate_assert 01 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 01 serial-contains 'exec: loaded GODEMO.ELF'
vgate_assert 01 serial-contains 'gotabwm: rail n=4'
vgate_assert 01 serial-contains 'gotabwm: split v'
vgate_assert 01 serial-contains 'gotabwm: split h'
vgate_assert 01 serial-contains 'x=0 y=22 w=640 h=335'
vgate_assert 01 serial-contains 'x=0 y=357 w=640 h=335'
vgate_assert 01 serial-contains 'x=640 y=22 w=640 h=670'
vgate_assert 01 serial-contains 'gotabwm: panes write n=2'
# step 2: the appkit demo driven by keys alone
vgate_assert 01 serial-contains 'godialog: painted'
vgate_assert 01 serial-contains 'godemo: menu expand-all'
vgate_assert 01 serial-contains 'godemo: table activate r=2 c=1'
# step 3: a second space exists, holds GODEMO, and was visited
vgate_assert 01 serial-contains 'gotabwm: space new name=2'
vgate_assert 01 serial-contains 'gotabwm: space move id='
vgate_assert 01 serial-contains ' to=2'
vgate_assert 01 serial-contains 'gotabwm: space switch 1->2'
vgate_assert 01 serial-contains 'gotabwm: space switch 2->1'
# step 4: snapshot, then the in-boot restore
vgate_assert 01 serial-contains 'gotabwm: session write n=4'
vgate_assert 01 serial-contains 'gotabwm: session spaces n=2'
vgate_assert 01 serial-contains 'gotabwm: snapshot saved'
vgate_assert 01 serial-contains 'wm: unregistered, shim resumed'
vgate_assert 01 output-contains 'host-ui: cmd=send-serial vm=1 state=performed sent=1'
vgate_assert 01 serial-contains 'gotabwm: snapshot restore'
vgate_assert 01 serial-contains 'gotabwm: session load n=4 mode=restore'
vgate_assert 01 serial-contains 'gotabwm: panes load n=2'
vgate_assert 01 serial-contains 'gotabwm: session spaces n=2'
vgate_assert 01 serial-contains 'gotabwm: session reexec n=4'
vgate_assert 01 serial-contains 'gotabwm: session exec GOCALC.ELF'
vgate_assert 01 serial-contains 'gotabwm: session exec NOTE.ELF'
vgate_assert 01 serial-contains 'gotabwm: session exec GOEDIT.ELF'
vgate_assert 01 serial-contains 'gotabwm: session exec GODIALOG.ELF'
vgate_assert 01 serial-contains 'gotabwm: session live n=4'
vgate_assert 01 serial-count 'gotabwm: tab open id=' 7
vgate_assert 01 serial-absent 'gotabwm: panes bad'
vgate_assert 01 serial-absent 'gotabwm: session bad'
vgate_assert 01 serial-absent 'gotabwm: snapshot bad'
vgate_assert 01 serial-absent 'gotabwm: snapshot missing'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'
# the persisted truth on the share
vgate_assert 01 python-archive tools/gate/spec-support/go-wm-journey.pyar assert-01-python-01

# pixel probe 1: space 2 is real
vgate_assert 01 snapshot-archive 'screen-01-after*' tools/gate/spec-support/go-wm-journey.pyar assert-01-snapshot-01

# pixel probe 2: the restored panes, on the composed scanout
# The rail proves the three restored cells (the focused one carries the 3px Accent marker); each
# pane rect must hold a real window surface — counted as non-Bg pixels, never an app↔rect guess
# (declare order is unsequenced by design).
vgate_assert 01 snapshot-archive 'snap-01-*.raw' tools/gate/spec-support/go-wm-journey.pyar assert-01-snapshot-02

# Exec order is load-bearing: NOTE declares last and is focused for the split; leaf A takes
# NOTE, nextUnplaced wraps GOEDIT to leaf B, and GOCALC stays unplaced.
# Gate the pointer burst on 'snapshot saved' so the restore bundle is the deterministic pre-drag
# state; clients die before their seat.
# Rail-close x=1232 depends on railLayout truncating cells before the pill lane (1240); do not
# reuse the old full-width 1278 coordinate.
vgate_file script-02.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm SESSION.PANES
vf rm SNAPSHOT.BUNDLE
vf rm SNAPSHOT.RESTORE
wm
exec GOTABWM.ELF
EOF

vgate_file script2-02.txt <<'EOF'
dui focus 0
exec GOEDIT.ELF
exec GOCALC.ELF
exec NOTE.ELF
EOF

vgate_file script3-02.txt <<'EOF'
dui focus 0
kill GOCALC.ELF
kill GOEDIT.ELF
kill GOTABWM.ELF
EOF

vgate_run 02 -- \
    --screen '$RUN_DIR/screen-02' \
    --via-virtio --cvc-snap \
    --snapshot-after 'gotabwm: session live n=3' \
    --snapshot-out '$RUN_DIR/snap-02' \
    --script '$RUN_DIR/script-02.txt' \
    --script2 '$RUN_DIR/script2-02.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-shift-v,ctrl-shift-p,z,o,o,m,space,p,a,n,e,return,ctrl-shift-p,r,e,s,t,o,r,e,space,p,a,n,e,s,return,ctrl-alt-pagedown,ctrl-alt-pageup,ctrl-2,ctrl-shift-p,m,o,v,e,space,t,o,space,2,return,ctrl-shift-s' \
    --input-chords-after 'gotabwm: rail n=3' \
    --pointer-virtio '960,8,d;1000,400,u;1268,11,c;1248,11,c;1232,8,c' \
    --pointer-virtio-after 'gotabwm: snapshot saved' \
    --screenshot-after 'gotabwm: space pick 2' \
    --screenshot-after-delay 2 \
    --script3 '$RUN_DIR/script3-02.txt' \
    --script3-after 'gotabwm: focus restore' \
    --host-serial-send 'vf open SNAPSHOT.RESTORE && vf write 0 1 && exec GOTABWM.ELF' \
    --host-cmd-after 'wm: unregistered, shim resumed:send-serial' \
    --script-expect 'gotabwm: session live n=3' --script-expect-tail 20 --timeout 420

# the opt-in seat, live mode
vgate_assert 02 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 02 serial-count 'exec: loaded GOTABWM.ELF' 2
vgate_assert 02 serial-count 'gotabwm: registered' 2
vgate_assert 02 serial-contains 'gotabwm: mode live'
# three tabs, the split, and the palette posture legs
vgate_assert 02 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 02 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 02 serial-contains 'exec: loaded NOTE.ELF'
vgate_assert 02 serial-contains 'gotabwm: rail n=3'
vgate_assert 02 serial-contains 'gotabwm: split v'
vgate_assert 02 serial-contains 'gotabwm: palette run zoom-pane'
vgate_assert 02 serial-contains 'gotabwm: zoom on id='
vgate_assert 02 serial-contains 'gotabwm: palette run restore-panes'
vgate_assert 02 serial-contains 'gotabwm: zoom off'
# the space legs: chord create, palette move, pill round-trip
vgate_assert 02 serial-contains 'gotabwm: space new name=2'
vgate_assert 02 serial-contains 'gotabwm: palette run move-to-space 2'
vgate_assert 02 serial-contains 'gotabwm: space move id='
vgate_assert 02 serial-contains ' to=2'
vgate_assert 02 serial-count 'gotabwm: space switch 1->2' 2
vgate_assert 02 serial-count 'gotabwm: space switch 2->1' 2
vgate_assert 02 serial-contains 'gotabwm: space pick 2'
vgate_assert 02 serial-contains 'gotabwm: space pick 1'
# the drag and the MRU close
vgate_assert 02 serial-contains 'gotabwm: pane drop id='
vgate_assert 02 serial-contains ' leaf='
vgate_assert 02 serial-contains 'gotabwm: tab close id='
vgate_assert 02 serial-contains 'gotabwm: focus restore id='
vgate_assert 02 serial-contains ' why=close'
# snapshot, kill, restore
vgate_assert 02 serial-contains 'gotabwm: snapshot saved'
vgate_assert 02 serial-contains 'wm: unregistered, shim resumed'
vgate_assert 02 output-contains 'host-ui: cmd=send-serial vm=1 state=performed sent=1'
vgate_assert 02 serial-contains 'gotabwm: snapshot restore'
vgate_assert 02 serial-contains 'gotabwm: session load n=3 mode=restore'
vgate_assert 02 serial-contains 'gotabwm: session spaces n=2'
vgate_assert 02 serial-contains 'gotabwm: panes load n=2 spaces=2'
vgate_assert 02 serial-contains 'gotabwm: session reexec n=3'
vgate_assert 02 serial-contains 'gotabwm: session exec GOEDIT.ELF'
vgate_assert 02 serial-contains 'gotabwm: session exec GOCALC.ELF'
vgate_assert 02 serial-contains 'gotabwm: session exec NOTE.ELF'
vgate_assert 02 serial-contains 'gotabwm: session live n=3'
vgate_assert 02 serial-count 'gotabwm: tab open id=' 6
vgate_assert 02 serial-absent 'gotabwm: panes bad'
vgate_assert 02 serial-absent 'gotabwm: session bad'
vgate_assert 02 serial-absent 'gotabwm: snapshot bad'
vgate_assert 02 serial-absent 'gotabwm: snapshot missing'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'
vgate_assert 02 python-archive tools/gate/spec-support/go-wm-journey.pyar assert-02-python-01
# the persisted truth, by bytes: the bundle IS the pre-kill state
# Restored SESSION.TABS/SESSION.PANES must equal the captured bundle except the .tabs seq field
# (bytes 3:5), which may legitimately advance.
vgate_assert 02 python-archive tools/gate/spec-support/go-wm-journey.pyar assert-02-python-02
# pixel probe 1: the pill click really visited GOCALC's space
# The window body must hold real content (the moved GOCALC repaints on the visit), never a bare
# Bg desktop.
vgate_assert 02 snapshot-archive 'screen-02-after*' tools/gate/spec-support/go-wm-journey.pyar assert-02-snapshot-01
# pixel probe 2: the restored panes on the composed scanout
vgate_assert 02 snapshot-archive 'snap-02-*.raw' tools/gate/spec-support/go-wm-journey.pyar assert-02-snapshot-02

# Declare order, not exec order, is required: GODEMO declares last, and ctrl-2/ctrl-3 address
# rail cells positionally, so the rail order must be [A11y, Edit, Dialog].

vgate_file script-03.txt <<'EOF'
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm SESSION.PANES
vf rm SNAPSHOT.BUNDLE
vf rm SNAPSHOT.RESTORE
vf rm SETTINGS.TXT
vf mv SETTINGS.HC SETTINGS.TXT
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script2-03.txt <<'EOF'
dui focus 0
exec GOA11Y.ELF
EOF

vgate_file script3-03.txt <<'EOF'
exec GOEDIT.ELF
EOF

vgate_setup_python_archive tools/gate/spec-support/go-wm-journey.pyar setup-02

vgate_run 03 -- \
    --screen '$RUN_DIR/screen-03' \
    --via-virtio --cvc-snap \
    --snapshot-after 'godemo: table activate r=2 c=1' \
    --snapshot-out '$RUN_DIR/snap-03' \
    --script '$RUN_DIR/script-03.txt' \
    --script2 '$RUN_DIR/script2-03.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-03.txt' \
    --script3-after 'goa11y: declare accepted' \
    --host-serial-send 'exec GODEMO.ELF' \
    --host-cmd-after 'goedit: declare accepted:send-serial' \
    --input-chords 'escape,f10,down,right,right,e,tab,down,down,right,return,ctrl-2,down,down,down,down,down,down,ctrl-3' \
    --input-chords-after 'godialog: painted' \
    --script-expect 'row 3 of 64' --script-expect-tail 20 --timeout 300

# the opt-in seat under the swapped-in high-contrast settings
vgate_assert 03 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 03 serial-contains 'vf: mv SETTINGS.HC -> SETTINGS.TXT ok'
vgate_assert 03 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 03 serial-contains 'gotabwm: registered'
vgate_assert 03 serial-contains 'gotabwm: mode live'
vgate_assert 03 serial-contains 'gotabwm: tokens theme=dark bg=0x000000 surface=0x0d1117 border=0x8b949e accent=0x58a6ff'
# the three-runtime envelope
vgate_assert 03 serial-contains 'exec: loaded GOA11Y.ELF'
vgate_assert 03 serial-contains 'goa11y: open id='
vgate_assert 03 serial-contains 'goa11y: declare accepted'
vgate_assert 03 serial-contains 'goa11y: present'
vgate_assert 03 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 03 serial-contains 'exec: loaded GODEMO.ELF'
vgate_assert 03 serial-contains 'goedit: declare accepted'
vgate_assert 03 output-contains 'host-ui: cmd=send-serial vm=1 state=performed sent=1'
vgate_assert 03 serial-contains 'goa11y: focus win='
vgate_assert 03 serial-contains 'gotabwm: rail n=3'
# the same key drive run 01 makes
vgate_assert 03 serial-contains 'godialog: painted'
vgate_assert 03 serial-contains 'godemo: menu expand-all'
vgate_assert 03 serial-contains 'godemo: table activate r=2 c=1'
# The reader's named states stay honest: the kind-16 answer never came back refused and no
# focused window read as a malformed file.
vgate_assert 03 serial-absent 'goa11y: query '
vgate_assert 03 serial-absent 'goa11y: bad outline win='
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'

# the audit: every focus step is a named node, in key order
# Focus chain order is control tree -> File/Edit/View menus -> table rows/cells; samples must
# appear in order, with the end marker proving the final link.
vgate_assert 03 python-archive tools/gate/spec-support/go-wm-journey.pyar assert-03-python-01

# the seat describes itself
# The rail subtree must name the run's two live tabs by their declared titles, with exactly the
# focused cell carrying 'f'.
vgate_assert 03 serial-contains 'gotabwm: a11y seat nodes='
vgate_assert 03 python-archive tools/gate/spec-support/go-wm-journey.pyar assert-03-python-02

# seat chrome is the high-contrast table
vgate_assert 03 snapshot-archive 'snap-03-*.raw' tools/gate/spec-support/common.pyar assert-darkhc-seat-rail-snapshot

# iteration hygiene
# Also drop every A11Y.<win> outline — the VM stops mid-run, so UnpublishOutline never ran, and
# a stale ` row 3 of 64` body could fire the next boot's --script-expect before its drive even
# started.
vgate_assert 03 python-archive tools/gate/spec-support/go-wm-journey.pyar assert-03-python-03

# The leg mutates nothing the other runs assert: it never splits, never moves a tab, and its
# spaces die with the boot.
# Each repeat inside the dedupe window prints the counted 'refusal dedupe' line instead of a
# second toast — the notice lane's absorption, pinned on serial.
vgate_file script-04.txt <<'EOF'
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm SESSION.PANES
vf rm SNAPSHOT.BUNDLE
vf rm SNAPSHOT.RESTORE
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script2-04.txt <<'EOF'
dui focus 0
exec GOCALC.ELF
EOF

vgate_run 04 -- \
    --screen '$RUN_DIR/screen-04' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-04.txt' \
    --script2 '$RUN_DIR/script2-04.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-shift-v,ctrl-shift-v,ctrl-alt-pagedown,ctrl-alt-pagedown,ctrl-alt-pagedown,ctrl-alt-pagedown,ctrl-alt-pagedown' \
    --input-chords-after 'gotabwm: rail n=1' \
    --script-expect 'gotabwm: refusal dedupe spaces: limit 4' --script-expect-tail 20 --timeout 300

# the opt-in seat, live mode
vgate_assert 04 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 04 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 04 serial-contains 'gotabwm: registered'
vgate_assert 04 serial-contains 'gotabwm: mode live'
vgate_assert 04 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 04 serial-contains 'gotabwm: rail n=1'
# the refused split names its reason; the repeat dedupes
vgate_assert 04 serial-contains 'gotabwm: notice split: one tab'
vgate_assert 04 serial-contains 'gotabwm: refusal dedupe split: one tab'
# the space cap: three PageDowns mint "2"-"4", the fourth refuses
vgate_assert 04 serial-contains 'gotabwm: space new name=2'
vgate_assert 04 serial-contains 'gotabwm: space new name=3'
vgate_assert 04 serial-contains 'gotabwm: space new name=4'
vgate_assert 04 serial-contains 'gotabwm: space switch 3->4'
vgate_assert 04 serial-contains 'gotabwm: notice spaces: limit 4'
vgate_assert 04 serial-contains 'gotabwm: refusal dedupe spaces: limit 4'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'
vgate_assert 04 python-archive tools/gate/spec-support/go-wm-journey.pyar assert-04-python-01

vgate_file script-05.txt <<'EOF'
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm SESSION.PANES
vf rm SNAPSHOT.BUNDLE
vf rm SNAPSHOT.RESTORE
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script2-05.txt <<'EOF'
dui focus 0
exec GOCALC.ELF
exec NOTE.ELF
EOF

vgate_file script3-05.txt <<'EOF'
wm
dui
echo rx-gotabwm-m216d-ok
EOF

vgate_run 05 -- \
    --screen '$RUN_DIR/screen-05' \
    --via-virtio \
    --script '$RUN_DIR/script-05.txt' \
    --script2 '$RUN_DIR/script2-05.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-shift-v,ctrl-shift-alt-left,ctrl-shift-alt-right,ctrl-shift-v,ctrl-shift-alt-up,ctrl-shift-alt-down,ctrl-shift-alt-pagedown,ctrl-alt-pagedown,ctrl-shift-alt-pageup,ctrl-alt-pageup' \
    --input-chords-after 'gotabwm: rail n=2' \
    --script3 '$RUN_DIR/script3-05.txt' \
    --script3-after 'gotabwm: space switch 2->1' \
    --script-expect 'rx-gotabwm-m216d-ok' --timeout 300

vgate_assert 05 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 05 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 05 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 05 serial-contains 'exec: loaded NOTE.ELF'
vgate_assert 05 serial-contains 'gotabwm: registered'
vgate_assert 05 serial-contains 'gotabwm: mode live'
vgate_assert 05 serial-contains 'gotabwm: rail n=2'
# the split, the rotate, and the four 32 px sash nudges
vgate_assert 05 serial-contains 'gotabwm: split v'
vgate_assert 05 serial-contains 'gotabwm: sash v from=640 to=608'
vgate_assert 05 serial-contains 'gotabwm: sash v from=608 to=640'
vgate_assert 05 serial-contains 'gotabwm: split h'
vgate_assert 05 serial-contains 'gotabwm: sash h from=357 to=325'
vgate_assert 05 serial-contains 'gotabwm: sash h from=325 to=357'
# the move-to-space chords: create-dormant, visit, carry home
vgate_assert 05 serial-contains 'gotabwm: space new name=2'
vgate_assert 05 serial-contains 'gotabwm: space move id='
vgate_assert 05 serial-contains ' to=2'
vgate_assert 05 serial-contains 'gotabwm: space switch 1->2'
vgate_assert 05 serial-contains ' to=1'
vgate_assert 05 serial-contains 'gotabwm: space switch 2->1'
vgate_assert 05 serial-contains 'rx-gotabwm-m216d-ok'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'
vgate_assert 05 python-archive tools/gate/spec-support/go-wm-journey.pyar assert-05-python-01
