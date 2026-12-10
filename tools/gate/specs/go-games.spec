# go-games.spec — GOMINE/GOSOL acceptance: bare-window play, seat-hosted play, snapshot, restore, repeats.
# Runs 01-03 boot the bare shim (no WM seat): apps keep declared geometry and see raw pointer input; declare/notify refusals are honest no-seat markers.
# Mines are lazily placed after first click with its neighborhood excluded, so the scripted first click is safe by design.
# Pointer taps are `d`+`u` pairs held across ticks, not `c`; fixed window/canvas geometry makes every coordinate load-bearing.
# The GOSOL drop leg anchors on the app's drop-resolved marker: ending mid-gesture means release was never injected.
# Runs 04/05 byte-compare settled snapshot/restore pixels; delayed echoes give the ~1 Hz composite tick time before capture.
# HOST PREREQUISITES: setup checks GOMINE/GOSOL/GOTABWM ELFs.
# exec-order: assert-proven — end markers are guest/seat output or echoes gated on it.

vgate_name go-games "M145a+b+c #2796/#2797/#2798: GOMINE.ELF seeded win/loss legs + GOSOL.ELF stock-draw + in-surface drag leg + K=3 acceptance — both games played part way under the seat, mid-game session snapshot, exact-restore pixel compare (drag resolves tab0->tab5 on the shim path, #3721)"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 3 BOOTS

vgate_file script.txt <<'EOF'
exec GOMINE.ELF 1 0
EOF

vgate_file script3-win.txt <<'EOF'
echo rx-gomine-win
EOF

vgate_file script3-boom.txt <<'EOF'
echo rx-gomine-boom
EOF

vgate_setup_python_archive tools/gate/spec-support/go-games.pyar setup-01

# run 01: the seeded win leg
# Steps: reveal (4,4) floods 52 cells; the remaining 19 safe cells are each revealed with a
# left-click pair — every move is 'd;u', never an atomic 'rc', because a single queue-level drop
# on an 'rc' step eats the flag/chord (a toggle can't be retried, observed 3x on 01-03) while a
# dropped 'd' or 'u' never loses a reveal pair outright.
vgate_run 01 -- \
    --screen '$RUN_DIR/screen-01' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-01' \
    --script '$RUN_DIR/script.txt' \
    --pointer-virtio '392,334;392,334,d;392,334,u;392,222;392,222,d;392,222,u;420,222;420,222,d;420,222,u;448,222;448,222,d;448,222,u;476,222;476,222,d;476,222,u;504,222;504,222,d;504,222,u;392,250;392,250,d;392,250,u;420,250;420,250,d;420,250,u;448,250;448,250,d;448,250,u;476,250;476,250,d;476,250,u;504,250;504,250,d;504,250,u;448,278;448,278,d;448,278,u;476,278;476,278,d;476,278,u;504,278;504,278,d;504,278,u;476,306;476,306,d;476,306,u;504,306;504,306,d;504,306,u;504,334;504,334,d;504,334,u;476,362;476,362,d;476,362,u;504,390;504,390,d;504,390,u;280,418;280,418,d;280,418,u' \
    --pointer-virtio-after 'gomine: present' \
    --script3 '$RUN_DIR/script3-win.txt' \
    --script3-after 'gomine: win t=' \
    --script3-delay 10 \
    --snapshot-after 'rx-gomine-win' \
    --script-expect 'rx-gomine-win' --timeout 300

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'exec: loaded GOMINE.ELF'
vgate_assert 01 serial-contains 'gomine: open id='
vgate_assert 01 serial-contains 'gomine: declare refused'
vgate_assert 01 serial-contains 'gomine: seed 1 size=beginner'
vgate_assert 01 serial-contains 'gomine: present'
vgate_assert 01 serial-contains 'gomine: reveal 4,4 n=52'
vgate_assert 01 serial-contains 'gomine: reveal 4,0 n=1'
vgate_assert 01 serial-contains 'gomine: reveal 8,4 n=1'
vgate_assert 01 serial-contains 'gomine: reveal 7,5 n=1'
vgate_assert 01 serial-contains 'gomine: reveal 8,6 n=1'
vgate_assert 01 serial-contains 'gomine: reveal 0,7 n=1'
vgate_assert 01 serial-contains 'gomine: win t='
vgate_assert 01 serial-contains 'gomine: notify refused'
vgate_assert 01 serial-contains 'rx-gomine-win'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'

vgate_assert 01 snapshot-archive 'snap-01-*.raw' tools/gate/spec-support/go-games.pyar assert-01-snapshot-01

# run 02: the loss leg
vgate_run 02 -- \
    --screen '$RUN_DIR/screen-02' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --pointer-virtio '392,334,d;392,334,u;336,362,d;336,362,u' \
    --pointer-virtio-after 'gomine: present' \
    --script3 '$RUN_DIR/script3-boom.txt' \
    --script3-after 'gomine: boom 2,5' \
    --script-expect 'rx-gomine-boom' --timeout 240

vgate_assert 02 serial-contains 'exec: loaded GOMINE.ELF'
vgate_assert 02 serial-contains 'gomine: open id='
vgate_assert 02 serial-contains 'gomine: declare refused'
vgate_assert 02 serial-contains 'gomine: seed 1 size=beginner'
vgate_assert 02 serial-contains 'gomine: present'
vgate_assert 02 serial-contains 'gomine: reveal 4,4 n=52'
vgate_assert 02 serial-contains 'gomine: reveal 2,5 n=1'
vgate_assert 02 serial-contains 'gomine: boom 2,5'
vgate_assert 02 serial-contains 'rx-gomine-boom'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'

# run 03: the GOSOL boot + stock-draw + drag leg, bare shim
# A release that was never injected can never resolve, and a leg ended mid-gesture pins nothing.
# exec GOSOL.ELF --seed=1 under the bare shim.
vgate_file script-gosol.txt <<'EOF'
exec GOSOL.ELF --seed=1
EOF

vgate_file script3-gosol.txt <<'EOF'
echo rx-gosol-03
EOF

vgate_run 03 -- \
    --screen '$RUN_DIR/screen-03' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-03' \
    --script '$RUN_DIR/script-gosol.txt' \
    --pointer-virtio '76,84,d;76,84,u;76,84,d;76,84,u;76,84,d;76,84,u;78,180,d;90,190;200,200;300,215;428,232,u' \
    --pointer-virtio-after 'gosol: ready' \
    --snapshot-after 'rx-gosol-03' \
    --script3 '$RUN_DIR/script3-gosol.txt' \
    --script3-after 'gosol: move tab0->tab5' --script3-delay 10 \
    --script-expect 'rx-gosol-03' --timeout 240

vgate_assert 03 serial-contains 'exec: loaded GOSOL.ELF'
vgate_assert 03 serial-contains 'gosol: open id='
vgate_assert 03 serial-contains 'gosol: not-tab-aware (shim or WND desktop)'
vgate_assert 03 serial-contains 'gosol: deal seed=1 draw=1'
vgate_assert 03 serial-contains 'gosol: ready'
vgate_assert 03 serial-count 'gosol: draw n=1' 3
vgate_assert 03 serial-contains 'gosol: move tab0->tab5'
vgate_assert 03 serial-absent 'gosol: drop bad'
vgate_assert 03 serial-contains 'rx-gosol-03'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'

# The landed JH is tab5's seventh card, its frame at canvas (368,166)-(424,246) -> scanout
# (400,198)-(456,278): face interior below the corner ink at scanout (407..447, 232..257), the
# red 'J' glyph at (404..412, 201..209), the heart pip at (404..411, 211..218). tab0's slot is
# bare again — its interior (scanout 60..96, 152..200) must show no card face.
vgate_assert 03 snapshot-archive 'snap-03-*.raw' tools/gate/spec-support/go-games.pyar assert-03-snapshot-01

# run 04: the play + snapshot boot, seat-hosted
# 'snapshot saved bytes=' anchors snap-04-1 on the split frame — the bundle write follows both
# state saves, deep enough past the split's WIN_RESIZE + repaint that the frame is settled
# (anchoring on 'state ask' raced the repaint once — a black band in the pane, observed).
vgate_file script-04.txt <<'EOF'
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm SNAPSHOT.BUNDLE
vf rm NOTIFY.HIST
vf rm GOTABWM.ELF
vf mv SEATWM.ELF GOTABWM.ELF
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script2-04.txt <<'EOF'
exec GOMINE.ELF 1 0
EOF

vgate_file script3-04.txt <<'EOF'
exec GOSOL.ELF --seed=1
EOF

vgate_run 04 -- \
    --screen '$RUN_DIR/screen-04' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-04' \
    --script '$RUN_DIR/script-04.txt' \
    --script2 '$RUN_DIR/script2-04.txt' --script2-after 'gotabwm: win focus' \
    --pointer-virtio '640,382,d;640,382,u;640,270,d;640,270,u;668,270,d;668,270,u;696,270,d;696,270,u;724,270,d;724,270,u;752,270,d;752,270,u;640,298,d;640,298,u;668,298,d;668,298,u;696,298,d;696,298,u;724,298,d;724,298,u;752,298,d;752,298,u;696,326,d;696,326,u;724,326,d;724,326,u;752,326,d;752,326,u;724,354,d;724,354,u;752,354,d;752,354,u;752,382,d;752,382,u;724,410,d;724,410,u;752,438,d;752,438,u;528,466,d;528,466,u' \
    --pointer-virtio-after 'gomine: present' \
    --input-string '2' \
    --input-string-after 'gomine: chime' \
    --script3 '$RUN_DIR/script3-04.txt' --script3-after 'size=intermediate' \
    --script3-delay 3 \
    --input-chords 'd,n,alt-tab' \
    --input-chords-after 'gosol: ready' \
    --input-chords2 'ctrl-shift-v,ctrl-shift-s' \
    --input-chords2-after 'gotabwm: alt-tab id=' \
    --snapshot-after 'gotabwm: alt-tab id=' \
    --snapshot-after 'gotabwm: snapshot saved bytes=' \
    --script-expect 'gotabwm: snapshot saved bytes=' --timeout 420

vgate_assert 04 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 04 serial-contains 'gotabwm: mode live'
vgate_assert 04 serial-contains 'exec: loaded GOMINE.ELF'
vgate_assert 04 serial-contains 'gomine: open id='
vgate_assert 04 serial-contains 'gomine: declare accepted'
vgate_assert 04 serial-contains 'gomine: seed 1 size=beginner'
vgate_assert 04 serial-contains 'gomine: present'
vgate_assert 04 serial-contains 'gomine: win t='
vgate_assert 04 serial-contains 'gomine: best beginner='
vgate_assert 04 serial-contains 'gomine: chime'
vgate_assert 04 serial-contains 'exec: loaded GOSOL.ELF'
vgate_assert 04 serial-contains 'gosol: open id='
vgate_assert 04 serial-contains 'gosol: tab-aware (full-viewport)'
vgate_assert 04 serial-contains 'gosol: deal seed=1 draw=1'
vgate_assert 04 serial-contains 'gosol: ready'
vgate_assert 04 serial-contains 'size=intermediate'
vgate_assert 04 serial-contains 'gosol: draw-mode 3'
vgate_assert 04 serial-count 'gosol: deal seed=' 2
vgate_assert 04 serial-contains 'gotabwm: alt-tab id='
vgate_assert 04 serial-contains 'gotabwm: split v'
vgate_assert 04 serial-count 'gotabwm: state ask id=' 2
vgate_assert 04 serial-contains 'gomine: state saved len='
vgate_assert 04 serial-contains 'gosol: state save len='
vgate_assert 04 serial-count 'gotabwm: state save id=' 2
vgate_assert 04 serial-contains 'gotabwm: snapshot saved bytes='
vgate_assert 04 serial-absent 'gosol: drop bad'
vgate_assert 04 serial-absent 'gomine: boom'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'

# snap-04-0: the focused-full-viewport frame — 'alt-tab' landed focus on GOMINE (the
# FIRST-declared tab) while GOSOL's surface still covered the same 1280x720 rect.
# composeSurfaces must blit the focused record last, so GOMINE's 16x16 intermediate board owns
# every overlapped pixel.
vgate_assert 04 snapshot-archive 'snap-04-0.raw' tools/gate/spec-support/go-games.pyar assert-04-snapshot-01

vgate_assert 04 snapshot-archive 'snap-04-1.raw' tools/gate/spec-support/go-games.pyar assert-04-snapshot-02

# run 05: the restore boot
# The boot script's `vf mv` puts SEATWM.ELF back unconditionally so the next iteration's
# bare-shim legs never seat.
# No rm's and no seat exec: run 04's mv left GOTABWM.ELF on the share, so this boot autostarts
# the seat ('wm: autostart gotabwm'), which loads SESSION.TABS itself — the restore IS the leg.
vgate_file script-05.txt <<'EOF'
set GOMAXPROCS=1
wm
vf mv GOTABWM.ELF SEATWM.ELF
EOF

vgate_file script3-05.txt <<'EOF'
echo rx-sol-up
EOF

vgate_file script2-05.txt <<'EOF'
echo rx-mine-up
EOF

vgate_run 05 -- \
    --screen '$RUN_DIR/screen-05' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-05' \
    --script '$RUN_DIR/script-05.txt' \
    --script3 '$RUN_DIR/script3-05.txt' \
    --script3-after 'gotabwm: session live n=2' --script3-delay 14 \
    --script2 '$RUN_DIR/script2-05.txt' \
    --script2-after 'rx-sol-up' --script2-delay 1 \
    --snapshot-after 'rx-sol-up' \
    --script-expect 'rx-mine-up' --timeout 300

vgate_assert 05 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 05 serial-contains 'gotabwm: mode live'
vgate_assert 05 serial-contains 'gotabwm: session load n=2 mode=restore'
vgate_assert 05 serial-contains 'gotabwm: session reexec n=2'
vgate_assert 05 serial-count 'gotabwm: session exec ' 2
vgate_assert 05 serial-contains 'gomine: state restored size=intermediate'
vgate_assert 05 serial-contains 'gomine: best beginner='
vgate_assert 05 serial-contains 'gosol: restored moves='
vgate_assert 05 serial-contains 'gosol: ready'
vgate_assert 05 serial-contains 'gotabwm: session live n=2'
vgate_assert 05 serial-contains 'rx-sol-up'
vgate_assert 05 serial-contains 'rx-mine-up'
vgate_assert 05 serial-contains '640x670'
vgate_assert 05 serial-absent 'gosol: deal seed='
vgate_assert 05 serial-absent 'gomine: boom'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'

# The split-V frame holds one game per pane — the pane-sized rects are disjoint, so compose
# order cannot hide either table the way two full-viewport surfaces would.
vgate_assert 05 python-archive tools/gate/spec-support/go-games.pyar assert-05-python-01

# run 06: undo-in-blob + stats + chime
vgate_file script-06.txt <<'EOF'
vf rm SESSION.TABS
vf rm SNAPSHOT.BUNDLE
vf rm NOTIFY.HIST
vf rm GOTABWM.ELF
vf mv SEATWM.ELF GOTABWM.ELF
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
vf mv GOTABWM.ELF SEATWM.ELF
EOF

vgate_file script2-06.txt <<'EOF'
exec GOSOL.ELF --seed=59
EOF

vgate_file script3-06.txt <<'EOF'
echo rx-games-06
EOF

vgate_run 06 -- \
    --screen '$RUN_DIR/screen-06' \
    --via-virtio \
    --script '$RUN_DIR/script-06.txt' \
    --script2 '$RUN_DIR/script2-06.txt' --script2-after 'gotabwm: mode live' \
    --input-string 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' \
    --input-string-after 'gosol: ready' \
    --input-chords 'ctrl-shift-w,ctrl-shift-t' \
    --input-chords-after 'gosol: chime' \
    --input-key 32 \
    --input-key-after 'gosol: restored moves=' \
    --script3 '$RUN_DIR/script3-06.txt' \
    --script3-after 'gosol: undo depth=' --script3-delay 3 \
    --script-expect 'rx-games-06' --timeout 300

vgate_assert 06 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 06 serial-contains 'gotabwm: mode live'
vgate_assert 06 serial-contains 'exec: loaded GOSOL.ELF'
vgate_assert 06 serial-contains 'gosol: tab-aware (full-viewport)'
vgate_assert 06 serial-contains 'gosol: deal seed=59 draw=1'
vgate_assert 06 serial-contains 'gosol: ready'
vgate_assert 06 serial-contains 'gosol: win moves='
vgate_assert 06 serial-contains 'gosol: stats played=1 won=1 streak=1 best='
vgate_assert 06 serial-contains 'gosol: chime'
vgate_assert 06 serial-contains 'gotabwm: reopen '
vgate_assert 06 serial-contains 'gosol: restored moves='
vgate_assert 06 serial-count 'gosol: stats played=1 won=1 streak=1' 2
vgate_assert 06 serial-contains 'gosol: undo depth='
vgate_assert 06 serial-contains 'rx-games-06'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 serial-absent 'exited status=139'

# run 07: the enforce leg — both games' saves under enforce
# A row that still lacked `file` would fail BY NAME — `refused:file_denied name=<BIN> word=file`
# and the app's save marker simply never prints — never quietly; the asserts pin that refusal's
# absence AND the audit receipt's absence (the enforce posture), while the python hook proves
# the share's GRANTS.TXT really carried mode=enforce.

vgate_setup_python_archive tools/gate/spec-support/go-games.pyar setup-02

vgate_file script-07.txt <<'EOF'
vf rm SESSION.TABS
vf rm SESSION.PANES
vf rm SNAPSHOT.BUNDLE
vf rm NOTIFY.HIST
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script2-07.txt <<'EOF'
exec GOMINE.ELF 1 0
EOF

vgate_file script3-07.txt <<'EOF'
exec GOSOL.ELF --seed=1
EOF

vgate_run 07 -- \
    --screen '$RUN_DIR/screen-07' \
    --via-virtio \
    --cvc-file '$RUN_DIR/enf-share' \
    --script '$RUN_DIR/script-07.txt' \
    --script2 '$RUN_DIR/script2-07.txt' --script2-after 'gotabwm: mode live' \
    --input-string '2' --input-string-after 'gomine: present' \
    --script3 '$RUN_DIR/script3-07.txt' --script3-after 'size=intermediate' --script3-delay 3 \
    --input-chords 'd,n,ctrl-shift-s' --input-chords-after 'gosol: ready' \
    --script-expect 'gotabwm: snapshot saved bytes=' --timeout 300

vgate_assert 07 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 07 serial-contains 'gotabwm: mode live'
vgate_assert 07 serial-contains 'exec: loaded GOMINE.ELF'
vgate_assert 07 serial-contains 'gomine: declare accepted'
vgate_assert 07 serial-contains 'gomine: seed 1 size=beginner'
vgate_assert 07 serial-contains 'gomine: present'
vgate_assert 07 serial-contains 'size=intermediate'
vgate_assert 07 serial-contains 'exec: loaded GOSOL.ELF'
vgate_assert 07 serial-contains 'gosol: open id='
vgate_assert 07 serial-contains 'gosol: deal seed=1 draw=1'
vgate_assert 07 serial-contains 'gosol: ready'
vgate_assert 07 serial-contains 'gosol: draw-mode 3'
vgate_assert 07 serial-count 'gosol: deal seed=' 2
# `gomine: state saved len=`/`gosol: state save len=` print only on the acked handoff — under a
# missing `file` word the APPSTATE.<win> write is refused EACCES and the marker never prints.
vgate_assert 07 serial-count 'gotabwm: state ask id=' 2
vgate_assert 07 serial-contains 'gomine: state saved len='
vgate_assert 07 serial-contains 'gosol: state save len='
vgate_assert 07 serial-count 'gotabwm: state save id=' 2
vgate_assert 07 serial-contains 'gotabwm: snapshot saved bytes='
vgate_assert 07 serial-absent 'refused:file_denied name=GOMINE.ELF'
vgate_assert 07 serial-absent 'refused:file_denied name=GOSOL.ELF'
vgate_assert 07 serial-absent 'refused:file_denied name=GOTABWM.ELF'
vgate_assert 07 serial-absent 'refused:'
vgate_assert 07 serial-absent 'verdict=audit:'
vgate_assert 07 serial-absent 'gomine: boom'
vgate_assert 07 serial-absent 'gosol: drop bad'
vgate_assert 07 serial-absent '[EXC] parking:'
vgate_assert 07 serial-absent 'exited status=139'

vgate_assert 07 python-archive tools/gate/spec-support/go-games.pyar assert-07-python-01
