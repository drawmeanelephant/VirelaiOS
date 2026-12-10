# go-games.spec -- M145a (#2796): GOMINE.ELF, the Go minesweeper, class-B
# gate. The fleet's game lane starts here; sibling cards (GOSOL #2797,
# the boot legs in M145c) extend this spec, so legs are tagged per game.
#
# user/go/gomine is a tabapp client: init -> declare (kind-8 WM_RPC) ->
# present -> EvMouseDown hit-tests the seeded board -> reveal (explicit-
# stack flood fill), flag, chord -> win raises vi.Notify -> WIN_CLOSE.
# Mines are placed lazily on the first reveal from the exec'd seed, the
# clicked cell plus neighbours excluded, so a scripted first click is
# always safe.
#
# Both legs boot the bare shim (no `tabwm start`): with a WM registered
# the kernel fans the raw pointer stream to the seat and app windows
# never see MOUSE_* (see go-calc.spec run 04's header). `declare` is
# refused, the window keeps its declared 720x560 at (32,32), and Notify
# has no seat to ack -- `gomine: notify refused` is the honest marker
# that vi.Notify ran; `ok` is the seat-hosted form.
#
#   run 01  the WIN leg. `exec GOMINE.ELF 1 0` (seed 1, beginner 9x9/10)
#           drives the exact path engine_gate_test.go pins on the host:
#           reveal (4,4) floods 52; flags on mines (3,0) and (3,1);
#           reveal (4,0); `rc` on the satisfied number chords 14 more;
#           (8,4) (7,5) (8,6) (0,7) finish the board -> `gomine: win`.
#           A kind-4 snapshot on the settled rx echo probes the flag
#           glyphs, the number ink, the revealed plate, the auto-flagged
#           mines, the "M 0 W" counter and the kernel title band.
#   run 02  the LOSS leg. Same seed; after the flood, a click on the
#           mine at (2,5) -> `gomine: boom`.
#
# Pointer coordinates: window at (32,32); beginner cells are 28px on a
# grid at canvas (234,176); cell centre scanout = (280+28x, 222+28y).
# Taps are `d`+`u` pairs, not `c` — the press must stay held across two
# pointer ticks (go-calc run 04 ate a same-tick click). `rc` is atomic.
#
# M145b (#2797) run 03: the GOSOL leg, bare shim like the GOMINE pair.
# `exec GOSOL.ELF --seed=1` deals the pinned table; three stock clicks
# fan the waste and a scripted press/move/release drags tab0's lone JH
# onto tab5's QC — 'gosol: move tab0->tab5' resolves the legal drop.
# The leg once pinned the drop unreachable (#2878: kernel MOUSE_UP
# carried flags=0, so gosol's BtnLeft-gated up() never ran). The fix
# landed, yet the pin held (#3721): the choreography anchored the run's
# end on 'draw n=1' +35s and the VM stopped while the host still paced
# out the final release message — the release was never INJECTED, so
# the serial-absent pins could never have flipped either way. script3
# now anchors on the app's own drop-resolved marker, so the run cannot
# end mid-gesture; the probe reads the waste fan + the landed JH.
# Layout: stock (16,12,56,80), waste (88,12), tab p at (18+70p,108);
# canvas->scanout is +32,+32 exactly like run 01.
#
# M145c (#2798) runs 04+05: the K=3 acceptance (vgate_repeat 3). The
# seat owns the pointer stream but forwards it into the focused bound
# app (#2878), so "play" is keys routed to the focused tab plus the
# forwarded pointer batch. Run 04 seats GOTABWM (staged as SEATWM.ELF
# so the wm=gotabwm autostart cannot seat the shim legs) and execs
# GOMINE (rail cell 0) then GOSOL (cell 1, steals focus). Pointer clicks
# play GOMINE's beginner board to a win, '2' reseeds the 16x16
# intermediate board, and one chords batch on 'gosol: ready' plays
# GOSOL part way ('d' draw-mode 3, 'n' fresh deal) then 'alt-tab's
# focus back to GOMINE while both full-viewport surfaces still
# overlap — snap-04-0 pins the focused-last compose (#3940). A second
# chords batch splits V and arms the seat snapshot, whose own quiet
# window defers the ask until every repaint has composited; snap-04-1
# is the settled two-pane frame the run-05 python byte-compares
# against the restore boot. Run 05 boots the session restore — the
# share's GOTABWM.ELF autostarts the seat, which re-execs both rows
# from their blobs and rebuilds the saved pane tree — delayed echoes
# give the ~1 Hz composite tick a full window before the kind-4
# snapshot, and the python compares the restored tables byte-for-byte
# after proving each raw is fresh to its own iteration. The
# per-iteration GOMINE win completes in run 01's seeded win leg.
#
# exec-order: assert-proven -- runs 04/05 end on markers only the seat
# or apps print ('gotabwm: snapshot saved') or on script echoes anchored
# by stage gates on guest output ('gotabwm: alt-tab id=', 'session live
# n=2'), so a program that never ran cannot pass.
#
# HOST PREREQUISITES (fail the gate honestly when missing):
#   bash tools/go/build-gomine.sh   ->  .build/go/GOMINE.ELF
#   bash tools/go/build-gosol.sh    ->  .build/go/GOSOL.ELF
#   bash tools/go/build-gotabwm.sh  ->  .build/go/GOTABWM.ELF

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

# --- run 01: the seeded win leg ------------------------------------------
# Steps: reveal (4,4) floods 52 cells; the remaining 19 safe cells are
# each revealed with a left-click pair — every move is 'd;u', never an
# atomic 'rc', because a single queue-level drop on an 'rc' step eats
# the flag/chord (a toggle can't be retried, observed 3x on 01-03) while
# a dropped 'd' or 'u' never loses a reveal pair outright. The 19 cells
# are the seed-1 beginner safe list (verified against the engine:
# mines at (3,0)(3,1)(5,2)(7,4)(2,5)(8,5)(7,6)(1,7)(0,8)(1,8)). Each
# step rides behind a bare move so the guest input queue drains.
# Markers are asserted after-the-fact: the app's markers only print
# when the move landed, so the click path IS the evidence.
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

# Pixel probes on the raw BGRX scanout (1280x720). Window (32,32); cell
# (x,y) plate canvas (234+28x+1, 176+28y+1, 26,26); glyph boxes are the
# centred 8x8 inside it -> scanout offsets (+32,+32).
vgate_assert 01 snapshot-archive 'snap-01-*.raw' tools/gate/spec-support/go-games.pyar assert-01-snapshot-01

# --- run 02: the loss leg -------------------------------------------------
# First click is safe by construction (seed-1 centre exclusion), so the
# boom needs a second click: (2,5) is a pinned seed-1 mine.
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

# --- run 03 (M145b #2797): the GOSOL boot + stock-draw + drag leg, bare shim
# exec GOSOL.ELF --seed=1 under the bare shim. Three stock clicks fan the
# waste to its full three-card spread ('draw n=1' x3); the scripted
# press/move/release then drags tab0's lone JH onto tab5's QC — a legal
# tableau build (alternating colour, one rank down) that prints
# 'gosol: move tab0->tab5' and lands the card at tab5's top.
#
# script3 anchors on that drop-resolved marker, NOT a wall-clock delay:
# the pre-#3721 choreography waited 'draw n=1' +35s and the run's
# success/tail window stopped the VM while the host still paced out the
# last 'u' message (19 messages at ~2.5s each — observed in run-03's
# host log: 18 enqueued, no "sequence complete"). A release that was
# never injected can never resolve, and a leg ended mid-gesture pins
# nothing. Anchoring on the app's own marker makes the wait exact —
# the marker prints only after the kernel delivered the release with
# BtnLeft and up() ran, and if the raw-shim path ever regresses the leg
# times out honestly instead of re-pinning a dead drop.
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
# The drop resolves the legal move tab0->tab5 (JH onto QC); any other
# resolution — a refused drop or a mid-flight card — is the defect.
vgate_assert 03 serial-contains 'gosol: move tab0->tab5'
vgate_assert 03 serial-absent 'gosol: drop bad'
vgate_assert 03 serial-contains 'rx-gosol-03'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'

# Pixel probes, canvas->scanout +32,+32. Three waste cards fan right at
# canvas x=88/100/112 (face interiors at y 50..60). The landed JH is
# tab5's seventh card, its frame at canvas (368,166)-(424,246) -> scanout
# (400,198)-(456,278): face interior below the corner ink at scanout
# (407..447, 232..257), the red 'J' glyph at (404..412, 201..209), the
# heart pip at (404..411, 211..218). tab0's slot is bare again — its
# interior (scanout 60..96, 152..200) must show no card face.
vgate_assert 03 snapshot-archive 'snap-03-*.raw' tools/gate/spec-support/go-games.pyar assert-03-snapshot-01


# --- run 04 (M145c #2798): the play + snapshot boot, seat-hosted -------------
# Under GOTABWM the seat owns the pointer stream but #2878's content
# forward DOES deliver pointer into the focused bound app — the earlier
# note here predates that fix; the true model (pointer forwarded, keys
# routed to the focused tab) is what the choreography below rides.
#
# Visibility model (#3940): every undevided tab is proposed the full
# viewport, so live shared surfaces OVERLAP everywhere. composeSurfaces
# blits the focused tab's surface LAST — the same precedence
# regionWindowAt gives the pointer hit test — while non-overlapping
# tiled panes still each paint inside their own mirrored rect.
# 'ctrl-shift-v' (split cycle) proposes pane rects through
# wmctlSetWindowRect; the windows take them, the surfaces relayout to
# pane size, and composeSurfaces draws each at its mirrored rect — both
# tables in one scanout.
#
# Choreography: GOMINE execs first and is PLAYED TO A WIN while it's the
# only tab — the forwarded clicks drive the same seed-1 beginner cell
# list as run 01 (re-mapped to the full-viewport surface: canvas is the
# whole 1280x720 surface, cells 28px on a grid at (514,256) -> scanout
# (528+28x, 270+28y)). The win records beginner's best time;
# input-string '2' then reseeds the 16x16 intermediate board — the
# record stays in the process and the snapshot's blob carries it, which
# is what run 05's restore shows surviving.
# GOSOL execs second, steals focus on declare; ONE chords batch on
# 'gosol: ready' does 'd' -> draw-mode 3, 'n' -> a fresh deal, then
# 'alt-tab' returns focus to GOMINE — the FIRST-declared tab — while
# both surfaces still cover the whole viewport. The first
# --snapshot-after ('gotabwm: alt-tab id=') captures snap-04-0 THERE:
# with focus on the first-declared table, whose surface record sits
# earlier in the handoff pool than GOSOL's, only a focused-last compose
# puts GOMINE's CELL plates on the scanout — the red-then-green pin for
# #3940 (pre-fix the later record wins and GOSOL's felt covers the
# grid). A second chords batch then runs 'ctrl-shift-v' — splitting the
# now-focused Mines pane, Mines keeps its leaf, Solitaire fills the
# other — and 'ctrl-shift-s' arms the state ask. 'snapshot saved
# bytes=' anchors snap-04-1 on the split frame — the bundle write
# follows both state saves, deep enough past the split's WIN_RESIZE +
# repaint that the frame is settled (anchoring on 'state ask' raced the
# repaint once — a black band in the pane, observed). The save records
# focus on Mines; run 05's restore rebuilds the same pane tree from the
# SESSION.PANES sidecar regardless of which tab held focus.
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
# The seeded win under the seat: the content forward's clicks play the
# board out, the record line names beginner's best, the chime reports
# its verdict (no audio device in the gate VM -> silent no-device).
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
# alt-tab returned focus to the first-declared tab while both surfaces
# still covered the viewport — the frame snap-04-0 captured.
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

# snap-04-0: the focused-full-viewport frame — 'alt-tab' landed focus on
# GOMINE (the FIRST-declared tab) while GOSOL's surface still covered the
# same 1280x720 rect. composeSurfaces must blit the focused record last,
# so GOMINE's 16x16 intermediate board owns every overlapped pixel.
# Cell (8,8)'s face plate sits at canvas (641,383)-(666,408) -> scanout
# identical (full-viewport mirror at 0,0); its interior is CELL plates.
# GOSOL's palette — felt Bg, Accent backs, card faces — holds no CELL,
# so pre-fix (record order: GOSOL declared second and blits last) this
# block reads ~0 and the assert goes red; post-fix it is all CELL.
vgate_assert 04 snapshot-archive 'snap-04-0.raw' tools/gate/spec-support/go-games.pyar assert-04-snapshot-01

# snap-04-1: the split-V frame — the now-focused Mines pane divided
# left/right; one pane holds the dealt GOSOL table (Accent backs at
# (17,72)-(492,156) measured) and the other GOMINE's 16x16 board (CELL
# plates). The probe just proves both games painted somewhere in the
# interior rows; the byte-exact pairing lives in the run-05 compare.
vgate_assert 04 snapshot-archive 'snap-04-1.raw' tools/gate/spec-support/go-games.pyar assert-04-snapshot-02

# --- run 05 (M145c #2798): the restore boot ---------------------------------
# No rm's and no seat exec: run 04's mv left GOTABWM.ELF on the share, so
# this boot autostarts the seat ('wm: autostart gotabwm'), which loads
# SESSION.TABS itself — the restore IS the leg. Both rows re-exec with
# their blobs in the recorded order AND the saved pane tree — the
# restore rebuilds run 04's split-V itself, so both surfaces tile to
# the same pane rects (two full-viewport surfaces would overlap
# completely — the focused one wins the scanout — so without the saved
# split only one table would ever be visible). script3 echoes rx-sol-up 14 s after 'session
# live n=2' — past the reexec, relayout and repaint — and snap-05-0
# lands both restored tables in one frame. The boot script's `vf mv`
# puts SEATWM.ELF back unconditionally so the next iteration's
# bare-shim legs never seat.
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
# The exec names are the recorded bins — today the title-guessed
# "Mines"/"Solitaire" (resolved to the staged aliases), tomorrow the real
# ELF names once #2870 adds the guessBin rows; the count pins "both rows
# re-exec'd" without baking in which side of that fix the run saw.
vgate_assert 05 serial-count 'gotabwm: session exec ' 2
vgate_assert 05 serial-contains 'gomine: state restored size=intermediate'
# M152d: the run-04 win's beginner best rides the blob — the restore
# prints it back out of the record section.
vgate_assert 05 serial-contains 'gomine: best beginner='
vgate_assert 05 serial-contains 'gosol: restored moves='
vgate_assert 05 serial-contains 'gosol: ready'
vgate_assert 05 serial-contains 'gotabwm: session live n=2'
vgate_assert 05 serial-contains 'rx-sol-up'
vgate_assert 05 serial-contains 'rx-mine-up'
# The restore rebuilds the pane tree silently (no 'split v' chord marker),
# so the pane-sized re-share is the evidence: a 640x670 'surf live' can
# only come from a split-V pane rect.
vgate_assert 05 serial-contains '640x670'
vgate_assert 05 serial-absent 'gosol: deal seed='
vgate_assert 05 serial-absent 'gomine: boom'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'

# The exact-restore compare. The split-V frame holds one game per pane —
# the pane-sized rects are disjoint, so compose order cannot hide either
# table the way two full-viewport surfaces would. Each side is
# identified by signature (CELL plates = GOMINE, Accent backs = GOSOL),
# then its interior is byte-compared against the same side of the OTHER
# boot's frame — same pane rect, so byte-exact means a restored table
# repaints pixel-perfect.
vgate_assert 05 python-archive tools/gate/spec-support/go-games.pyar assert-05-python-01

# --- run 06 (M152d #2918): undo-in-blob + stats + chime -----------------------
# One boot, seat-hosted on an EMPTY strip (SESSION.TABS removed so the
# autostart does not replay run 04's session). GOSOL.ELF --seed=59 execs
# into the lone full-viewport pane; the 'a' key's auto-move — the
# keyboard path the card adds for exactly this reachability — plays the
# class-A-pinned deal to a real win (~126 presses; 150 sent, extra are
# no-ops on a won table). The win prints the stats line and the chime
# verdict (no audio device in the gate VM -> 'chime silent no-device').
# Then the seat's own close+reopen round trip stands in for snapshot +
# restore in one boot: 'ctrl-shift-w' issues the bounded save ask and
# drops the blob (which now carries the undo stack and the record) onto
# the reopen LIFO; 'ctrl-shift-t' re-execs "Solitaire" and the close-time
# blob comes back down restore_state — a won table whose undo history
# survived. '--input-key 32' sends 'u' only AFTER 'gosol: restored
# moves=', so 'gosol: undo depth=' can only print because history rode
# the blob.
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
# The stats line prints twice — once at the win, once off the restored
# blob — proving the record survived the close/reopen round trip.
vgate_assert 06 serial-count 'gosol: stats played=1 won=1 streak=1' 2
# 'u' fires only after the restore marker: the undo succeeds only
# because the undo stack rode the blob.
vgate_assert 06 serial-contains 'gosol: undo depth='
vgate_assert 06 serial-contains 'rx-games-06'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 serial-absent 'exited status=139'

# --- run 07 (#2940): the enforce leg — both games' saves under enforce ------
# A run-scoped share (`--cvc-file`, the go-agentd posture-leg pattern: a
# later --cvc-file in a run's own flags overrides the armed share for that
# boot only) carries a GRANTS.TXT of `#v1 mode=enforce` and NO user rows,
# so the compiled base rows decide — under #2939's table GOMINE.ELF and
# GOSOL.ELF rows both carry `file`, so the save_ask's staged
# /host/APPSTATE.<win> writes land from both apps. A row that still lacked
# `file` would fail BY NAME — `refused:file_denied name=<BIN> word=file`
# and the app's save marker simply never prints — never quietly; the
# asserts pin that refusal's absence AND the audit receipt's absence (the
# enforce posture), while the python hook proves the share's GRANTS.TXT
# really carried mode=enforce.
#
# Choreography (run 04's seat-hosted shape, minus the pointer win and the
# split): the setup's staged SEATWM.ELF lands renamed to GOTABWM.ELF on the
# enforce copy — a one-time rename, not a per-boot vf mv — and wm=none
# keeps autostart off so the boot script's `vf rm`s guarantee iteration-
# clean state. GOMINE execs first and '2' reseeds the 16x16 intermediate
# board (non-default); GOSOL execs second, steals focus, and 'd' + 'n'
# give it draw-mode 3 and a fresh deal (non-default). 'ctrl-shift-s' then
# asks every bound tab: both apps stage APPSTATE.<win> under their own
# rows and the seat stores both blobs before the bundle write.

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
# The '2' key reseeded the intermediate board — non-default state in the
# blob the save_ask collects.
vgate_assert 07 serial-contains 'size=intermediate'
vgate_assert 07 serial-contains 'exec: loaded GOSOL.ELF'
vgate_assert 07 serial-contains 'gosol: open id='
vgate_assert 07 serial-contains 'gosol: deal seed=1 draw=1'
vgate_assert 07 serial-contains 'gosol: ready'
vgate_assert 07 serial-contains 'gosol: draw-mode 3'
vgate_assert 07 serial-count 'gosol: deal seed=' 2
# The ask -> both apps' staged blobs -> stored -> bundle chain, end to
# end. `gomine: state saved len=`/`gosol: state save len=` print only on
# the acked handoff — under a missing `file` word the APPSTATE.<win>
# write is refused EACCES and the marker never prints.
vgate_assert 07 serial-count 'gotabwm: state ask id=' 2
vgate_assert 07 serial-contains 'gomine: state saved len='
vgate_assert 07 serial-contains 'gosol: state save len='
vgate_assert 07 serial-count 'gotabwm: state save id=' 2
vgate_assert 07 serial-contains 'gotabwm: snapshot saved bytes='
# The enforce posture's named failures, absent by name.
vgate_assert 07 serial-absent 'refused:file_denied name=GOMINE.ELF'
vgate_assert 07 serial-absent 'refused:file_denied name=GOSOL.ELF'
vgate_assert 07 serial-absent 'refused:file_denied name=GOTABWM.ELF'
vgate_assert 07 serial-absent 'refused:'
vgate_assert 07 serial-absent 'verdict=audit:'
vgate_assert 07 serial-absent 'gomine: boom'
vgate_assert 07 serial-absent 'gosol: drop bad'
vgate_assert 07 serial-absent '[EXC] parking:'
vgate_assert 07 serial-absent 'exited status=139'

# The share evidence (this run's share is enf-share, not the armed one —
# share-* asserts read the armed share, so the check is python): the
# GRANTS.TXT the boot read really was `#v1 mode=enforce` with no user
# rows; SESSION.TABS holds both rows with an AS trailer carrying BOTH
# apps' blobs (the envelope bytes ride no other channel than the staged
# APPSTATE.<win> write); SNAPSHOT.BUNDLE exists non-empty.
vgate_assert 07 python-archive tools/gate/spec-support/go-games.pyar assert-07-python-01
