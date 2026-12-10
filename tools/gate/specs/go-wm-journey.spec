# go-wm-journey.spec -- M137d (issue #2774) class-B gate: the seat
# acceptance journey, keyboard-only, K=3. One vgate_run is one boot is one
# iteration; vgate_repeat 3 replays it so all three iterations must be
# green. The journey rides LIVE mode (no GOTABWM.DEMO trigger is seeded):
# GOCALC, NOTE and GODEMO (the M137b appkit-controls demo) open as tabs,
# two split-cycle presses lay them out as a three-pane tree, the demo's
# menu bar and table are driven by keys alone (F10 -> View -> Expand All;
# Tab -> arrows -> Return), ctrl-alt-pagedown creates + visits space "2"
# and pageup comes home, ctrl-shift-s takes the snapshot bundle, and the
# script then kills the seat AND its clients, stages the SNAPSHOT.RESTORE
# one-shot, and execs the seat again — the restore rehydrates SESSION.TABS
# + SESSION.PANES off the bundle and re-execs every recorded bin onto the
# rebuilt tree.
#
# Two pixel probes per boot: a --screenshot-after PNG of space 2's start
# surface the instant `space switch 1->2` lands, and a kind-4 BGRX scanout
# snap at `session live n=3` proving the restored three-pane composition —
# every pane and every space is checked as pixels across the boot, beside
# the byte-level SESSION.TABS/SESSION.PANES/LAYOUT.txt asserts.
#
# A dedicated spec, not more runs under go-wm-seat/go-wm-tabs: vgate_repeat
# is spec-global, so K=3 inside either host spec would re-run every leg
# (20 and 23 runs) and neither is repeat-safe (the GOTABWM.DEMO trigger is
# consumed in-boot); "each iteration, one boot" is only true when the spec
# IS the journey — the go-dogfood/live-agent-loop acceptance pattern.
#
# Run 03 (M177c / #3154) is the same journey audited as accessibility:
# a11y.contrast=high seeds the boot, GODEMO and GOA11Y (the M177b outline
# reader) are the hosted pair, run 01's key drive replays, and every
# focus step GOA11Y samples must read as a named node in key order on
# high-contrast seat chrome. M197a (#3381) adds the seat's own half: a
# leg decodes the staged /host/A11Y.SEAT outline the seat publishes and
# names the rail's live tab cells. M197d (#3416) adds the adoption leg:
# GOEDIT rides the boot between the pair, and the drive's ctrl-2/ctrl-3
# detour makes GOA11Y read its published outline mid-run.
#
# HOST PREREQUISITES (fail the gate honestly when missing):
#   bash tools/go/build-gotabwm.sh     ->  .build/go/GOTABWM.ELF
#   bash tools/go/build-gocalc.sh      ->  .build/go/GOCALC.ELF
#   bash tools/go/build-note.sh        ->  .build/go/NOTE.ELF
#   bash tools/go/build-appkitdemo.sh  ->  .build/go/GODEMO.ELF
#   bash tools/go/build-goa11y.sh      ->  .build/go/GOA11Y.ELF
#
# exec-order: assert-proven — the run ends on `gotabwm: session live n=3`,
# a marker only the post-kill restore can print (the first seat exec finds
# no session file), and every stage gate waits on guest output the seat and
# the hosted apps produce.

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

# GODEMO execs last, but its strip position is NOT load-bearing: it binds
# a scanout-sized surface (reflow never refuses its rect) and the journey
# focuses it by TITLE through the launcher, so the choreography is the
# same whatever index it opens at.
vgate_file script2.txt <<'EOF'
dui focus 0
exec GOCALC.ELF
exec NOTE.ELF
exec GOEDIT.ELF
exec GODEMO.ELF
EOF

# The restore drill inside the same boot: the bundle is already published
# (script3 rides on `snapshot saved`), and the clients die first so no
# stale window outlives the seat that hosted it. The staging + re-exec
# rides --host-serial-send gated on 'wm: unregistered' — kill arms
# asynchronously, and an exec that beats the teardown gets refused
# (observed: `register failed -7`). It does NOT ride --input-string:
# those keys travel the cv-input queue routed by kernel focus, and the
# post-kill focus re-arm races `shim resumed` — observed whole-string
# loss on 02-02 (keys typed, zero guest echo, restore never ran, 420 s
# timeout). `dui focus 0`'s park does not survive the seat's death.
# send-serial writes GOSH's serial stdin instead — the bytes wait in the
# pipe until the resumed shim reads them (#3972's seam: delivery ordered
# on evidence, not on focus luck). send-serial takes ONE line, so the
# three restore steps ride a `&&` chain — each gated on the last.
vgate_file script3.txt <<'EOF'
dui focus 0
kill GOCALC.ELF
kill NOTE.ELF
kill GODEMO.ELF
kill GOTABWM.ELF
EOF

vgate_setup_python_archive tools/gate/spec-support/go-wm-journey.pyar setup-01

# --input-chords rides the custom-virtio INPUT queue (armed by
# --via-virtio): the VZVirtualMachineView path is session-dependent — with
# no key window the synthesized NSEvents drop silently (the claim-4769
# activation wall, observed on this run: window key=false, zero chord
# effects) — while the INPUT queue delivers real HID reports with no view
# at all. The sequence, in journey order:
#   (GODEMO raises itself after declaring, so it is keyboard-focused when
#   the chords land whatever strip slot it opened at — no focus chord
#   needed and none could be deterministic by index anyway)
#   escape            -> the demo's prompt dialog cancels (d.Open=false)
#   f10, down         -> menu bar activates, then File opens
#   right, right      -> Edit, then View
#   e                 -> '&Expand All' mnemonic fires the tree's lazy loads
#   tab               -> focus ring hands the table control the keys
#   down,down,right   -> cell (2,1)
#   return            -> OnActivate -> 'godemo: table activate r=2 c=1'
#   ctrl-shift-v x2   -> split v on the focused (GODEMO) pane, then h
#                        nests — GODEMO's scanout-sized surface lets the
#                        seat's rect proposals land like every tabapp
#                        client, so it holds a real pane
#   ctrl-shift-p,     -> the palette's "move to" action carries the
#     m,o,v,e,            focused tab — GODEMO — to space "2" (created on
#     space,t,o,          demand). A moved window is the only thing that
#     return              reliably REPAINTS on a space switch (observed:
#                        an empty space keeps stale pixels everywhere —
#                        body and rail both — so no empty-space pixel
#                        check can be deterministic). With GODEMO living
#                        there, the space-2 frame has real content.
#   ctrl-alt-pagedown -> switch to space "2" (GODEMO unhides + repaints)
#   down x12          -> dwell keys on the space: the cv-input path paces
#                        chords at 0.25s/stroke, so twelve buys ~3s — the
#                        2s-delayed screenshot lands inside the visit
#                        even with serial-poll jitter (they fall to the
#                        seat as non-chords on the dormant space)
#   ctrl-alt-pageup   -> back to space "1" for the snapshot (so the
#                        restore lands on the panes, cur=1 — the v2
#                        sidecar's 1-based entry ordinal, #3106)
#   ctrl-shift-s      -> the snapshot bundle publishes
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

# --- the opt-in seat, live mode ------------------------------------------
vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-count 'exec: loaded GOTABWM.ELF' 2
vgate_assert 01 serial-count 'gotabwm: registered' 2
vgate_assert 01 serial-contains 'gotabwm: mode live'
# --- step 1: four tabs, three panes ---------------------------------------
vgate_assert 01 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 01 serial-contains 'exec: loaded NOTE.ELF'
vgate_assert 01 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 01 serial-contains 'exec: loaded GODEMO.ELF'
vgate_assert 01 serial-contains 'gotabwm: rail n=4'
vgate_assert 01 serial-contains 'gotabwm: split v'
vgate_assert 01 serial-contains 'gotabwm: split h'
# The three placed pane rects (the focused leaf keeps A): a left column
# split horizontally into two 640x335 panes and one full-height 640x670.
vgate_assert 01 serial-contains 'x=0 y=22 w=640 h=335'
vgate_assert 01 serial-contains 'x=0 y=357 w=640 h=335'
vgate_assert 01 serial-contains 'x=640 y=22 w=640 h=670'
vgate_assert 01 serial-contains 'gotabwm: panes write n=2'
# --- step 2: the appkit demo driven by keys alone -------------------------
vgate_assert 01 serial-contains 'godialog: painted'
vgate_assert 01 serial-contains 'godemo: menu expand-all'
vgate_assert 01 serial-contains 'godemo: table activate r=2 c=1'
# --- step 3: a second space exists, holds GODEMO, and was visited --------
vgate_assert 01 serial-contains 'gotabwm: space new name=2'
vgate_assert 01 serial-contains 'gotabwm: space move id='
vgate_assert 01 serial-contains ' to=2'
vgate_assert 01 serial-contains 'gotabwm: space switch 1->2'
vgate_assert 01 serial-contains 'gotabwm: space switch 2->1'
# --- step 4: snapshot, then the in-boot restore ----------------------------
vgate_assert 01 serial-contains 'gotabwm: session write n=4'
vgate_assert 01 serial-contains 'gotabwm: session spaces n=2'
vgate_assert 01 serial-contains 'gotabwm: snapshot saved'
# The seat died cleanly between the two execs.
vgate_assert 01 serial-contains 'wm: unregistered, shim resumed'
# The restore lines rode the serial pipe (send-serial), not the HID
# queue — receipt on stdout is the delivery pin (#3972).
vgate_assert 01 output-contains 'host-ui: cmd=send-serial vm=1 state=performed sent=1'
vgate_assert 01 serial-contains 'gotabwm: snapshot restore'
vgate_assert 01 serial-contains 'gotabwm: session load n=4 mode=restore'
vgate_assert 01 serial-contains 'gotabwm: panes load n=2'
vgate_assert 01 serial-contains 'gotabwm: session spaces n=2'
vgate_assert 01 serial-contains 'gotabwm: session reexec n=4'
vgate_assert 01 serial-contains 'gotabwm: session exec GOCALC.ELF'
vgate_assert 01 serial-contains 'gotabwm: session exec NOTE.ELF'
vgate_assert 01 serial-contains 'gotabwm: session exec GOEDIT.ELF'
# The demo's session record names GODIALOG.ELF — guessBin maps its
# declared "Dialog" title — so the restore spawns that file (setup staged
# it: the GODEMO bytes).
vgate_assert 01 serial-contains 'gotabwm: session exec GODIALOG.ELF'
vgate_assert 01 serial-contains 'gotabwm: session live n=4'
# Every restored row really re-hosted: four fresh declares and opens.
vgate_assert 01 serial-count 'gotabwm: tab open id=' 7
vgate_assert 01 serial-absent 'gotabwm: panes bad'
vgate_assert 01 serial-absent 'gotabwm: session bad'
vgate_assert 01 serial-absent 'gotabwm: snapshot bad'
vgate_assert 01 serial-absent 'gotabwm: snapshot missing'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'
# --- the persisted truth on the share ------------------------------------
vgate_assert 01 python-archive tools/gate/spec-support/go-wm-journey.pyar assert-01-python-01

# --- pixel probe 1: space 2 is real --------------------------------------
# The PNG the runner grabbed ~2s after `space switch 1->2` printed
# (--screenshot-after-delay). GODEMO was palette-moved to space 2, so its
# window unhides and repaints there — the one thing that reliably does
# (observed: an EMPTY space keeps stale pixels body and rail, so a bare-
# space pixel check flapped). The probe looks for GODEMO's painted
# window in the rect it kept from its pane ({0,0,640,360}): a real app
# surface — non-Bg content — where the dormant space-1 panes could not
# have painted anything new.
vgate_assert 01 snapshot-archive 'screen-01-after*' tools/gate/spec-support/go-wm-journey.pyar assert-01-snapshot-01

# --- pixel probe 2: the restored panes, on the composed scanout -----------
# The kind-4 BGRX frame at `session live n=4` — straight out of the guest,
# so tokens are exact. The rail proves the three restored cells (the
# focused one carries the 3px Accent marker); each pane rect must hold a
# real window surface — counted as non-Bg pixels, never an app↔rect guess
# (declare order is unsequenced by design).
vgate_assert 01 snapshot-archive 'snap-01-*.raw' tools/gate/spec-support/go-wm-journey.pyar assert-01-snapshot-02

# ===========================================================================
# Run 02 (M151d / #2914): the M151a/b gestures composed in one LIVE session
# and taken through the snapshot restore. GOCALC + NOTE + GOEDIT open as
# three tabs; the exec order is load-bearing: NOTE declares last so it is
# focused when the split lands — leaf A takes NOTE, nextUnplaced wraps to
# GOEDIT for leaf B, and GOCALC stays unplaced on the full-viewport stack.
# That placement is what lets the palette's move row carry GOCALC to space
# "2" WITHOUT collapsing the tree (detachTabAt removes no leaf for an
# unplaced tab), so the drag still has a pane to land in after the move.
#
# One chord burst and one pointer burst is all the harness schedules, so
# the run is two phases: every keyboard leg first, then every pointer leg.
# The burst boundary lands on 'snapshot saved' — the M81g deferral
# (armSnapshotAsk) holds the capture until input quiet, so gating the
# pointer burst on that marker also PROVES the bundle was published before
# a single pointer step fired: the bundle is the deterministic pre-drag
# state, and the restore asserts match it byte for byte.
#
#   chords (after 'rail n=3'):
#     ctrl-shift-v            split v -> leaves {NOTE, GOEDIT}
#     palette "Zoom pane"     'zoom on id=' names NOTE's leaf full-viewport
#     palette "Restore panes" 'zoom off'
#     ctrl-alt-pagedown       'space new name=2' + 'space switch 1->2'
#     ctrl-alt-pageup         'space switch 2->1' — home, tree intact
#     ctrl-2                  focus rail cell 2 = GOCALC (focus-index chord)
#     palette "Move to space 2"  'palette run move-to-space 2' +
#                             'space move id= to=2' — GOCALC's row only:
#                             an unplaced detach keeps the two-leaf tree
#     ctrl-shift-s            the deferred snapshot arm; 'snapshot saved'
#                             fires once input is quiet — the pointer gate
#   pointer (after 'snapshot saved'):
#     960,8,d ; 1000,400,u    rail-drag NOTE's cell into leaf B — the
#                             seat's pane drop swaps the leaf hosts
#     1268,11,c               pill "2" ([1260,1276) at 8px metrics): pick +
#                             'space switch 1->2', visiting GOCALC's space
#     1248,11,c               pill "1" ([1240,1256)): 'space pick 1' +
#                             'space switch 2->1' — the card's come-home
#     1232,8,c                M216b's railLayout truncates the cell lane at
#                             the pill lane's left edge (avail=1240), so
#                             cell-1's close zone is [1224,1240) — 1232
#                             closes the focused NOTE, 'focus restore'
#                             names GOEDIT off the MRU ring. (The old
#                             1278 targeted the pre-railLayout full-width
#                             zone; it now lands in the 4px right margin
#                             dead strip — OBSERVED red on main.)
#   script3 (after 'focus restore'): dui focus 0 parks the console for the
#     staged restore; clients die before their seat (run-01 discipline).
#   send-serial (after 'wm: unregistered'): SNAPSHOT.RESTORE one-shot,
#     then the seat re-execs -> 'session live n=3' ends the run. Serial,
#     not --input-string: HID keys ride the post-kill focus re-arm and can
#     land on a dead route (observed whole-string loss); the serial pipe
#     buffers until the resumed GOSH reads it.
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

# --- the opt-in seat, live mode ------------------------------------------
vgate_assert 02 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 02 serial-count 'exec: loaded GOTABWM.ELF' 2
vgate_assert 02 serial-count 'gotabwm: registered' 2
vgate_assert 02 serial-contains 'gotabwm: mode live'
# --- three tabs, the split, and the palette posture legs ------------------
vgate_assert 02 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 02 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 02 serial-contains 'exec: loaded NOTE.ELF'
vgate_assert 02 serial-contains 'gotabwm: rail n=3'
vgate_assert 02 serial-contains 'gotabwm: split v'
vgate_assert 02 serial-contains 'gotabwm: palette run zoom-pane'
vgate_assert 02 serial-contains 'gotabwm: zoom on id='
vgate_assert 02 serial-contains 'gotabwm: palette run restore-panes'
vgate_assert 02 serial-contains 'gotabwm: zoom off'
# --- the space legs: chord create, palette move, pill round-trip ----------
vgate_assert 02 serial-contains 'gotabwm: space new name=2'
vgate_assert 02 serial-contains 'gotabwm: palette run move-to-space 2'
vgate_assert 02 serial-contains 'gotabwm: space move id='
vgate_assert 02 serial-contains ' to=2'
vgate_assert 02 serial-count 'gotabwm: space switch 1->2' 2
vgate_assert 02 serial-count 'gotabwm: space switch 2->1' 2
vgate_assert 02 serial-contains 'gotabwm: space pick 2'
vgate_assert 02 serial-contains 'gotabwm: space pick 1'
# --- the drag and the MRU close -------------------------------------------
vgate_assert 02 serial-contains 'gotabwm: pane drop id='
vgate_assert 02 serial-contains ' leaf='
vgate_assert 02 serial-contains 'gotabwm: tab close id='
vgate_assert 02 serial-contains 'gotabwm: focus restore id='
vgate_assert 02 serial-contains ' why=close'
# --- snapshot, kill, restore ----------------------------------------------
vgate_assert 02 serial-contains 'gotabwm: snapshot saved'
vgate_assert 02 serial-contains 'wm: unregistered, shim resumed'
# The restore lines rode the serial pipe (send-serial), not the HID
# queue — receipt on stdout is the delivery pin (#3972).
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
# Every row really re-hosted: three declares pre-kill, three after.
vgate_assert 02 serial-count 'gotabwm: tab open id=' 6
vgate_assert 02 serial-absent 'gotabwm: panes bad'
vgate_assert 02 serial-absent 'gotabwm: session bad'
vgate_assert 02 serial-absent 'gotabwm: snapshot bad'
vgate_assert 02 serial-absent 'gotabwm: snapshot missing'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'
# Leg order: the move names a now-two-cell strip, the drop still has a leaf
# to hit, and the close's restore fires AFTER the pick-home landed us back
# on space 1 — all three proven by marker position, not assumption.
vgate_assert 02 python-archive tools/gate/spec-support/go-wm-journey.pyar assert-02-python-01
# --- the persisted truth, by bytes: the bundle IS the pre-kill state ------
# restoreSnapshot republishes the bundle's 'session'/'panes' entries over
# the live files, so post-restore SESSION.TABS/SESSION.PANES must equal
# those entries — except the .tabs seq field (bytes 3:5), which a
# post-restore session write legitimately bumps. Everything else — record
# bytes, groups, bins, the pane-tree blob, both space names — must match
# the capture byte for byte.
vgate_assert 02 python-archive tools/gate/spec-support/go-wm-journey.pyar assert-02-python-02
# --- pixel probe 1: the pill click really visited GOCALC's space ----------
# The PNG ~2s after 'space pick 2': space 2's rail carries its single tab
# and the pill strip flips — pill "2" now holds the Accent plate while the
# dormant "1" sits recessed. The window body must hold real content (the
# moved GOCALC repaints on the visit), never a bare Bg desktop.
vgate_assert 02 snapshot-archive 'screen-02-after*' tools/gate/spec-support/go-wm-journey.pyar assert-02-snapshot-01
# --- pixel probe 2: the restored panes on the composed scanout ------------
# The kind-4 BGRX frame at 'session live n=3': the restored strip is space
# "1" with its two-leaf tree — left and right half panes each holding a
# real window — under a two-cell rail with the pill strip at its right.
vgate_assert 02 snapshot-archive 'snap-02-*.raw' tools/gate/spec-support/go-wm-journey.pyar assert-02-snapshot-02

# ===========================================================================
# Run 03 (M177c / #3154): the keyboard journey as an accessibility audit.
# The seat + GODEMO + GOA11Y are the three-runtime envelope: the reader
# polls WINDOWS_QUERY (kind 16) every 500 ms and prints the focused
# window's published outline as `goa11y: focus win=<id> nodes=<n>` plus
# `goa11y: node <i> <role> <state> <name>` lines, one block per observed
# outline change.
#
# The a11y.contrast=high seed travels INSIDE the boot: the setup stages
# SETTINGS.HC beside the plain SETTINGS.TXT and the script's `vf rm` +
# `vf mv` swaps it in before the seat execs — `vf mv` refuses to replace
# an existing target, hence the rm. Runs 01/02 and later iterations keep
# reading the plain file because a trailing python assert re-stages both
# after the run (the armed share persists across vgate_repeat boots).
#
# Declare order, not exec order, is what the leg needs — and this run
# needs it twice over: GODEMO must declare last so its self-raise is the
# last focus event the seat sees, AND ctrl-2 / ctrl-3 address rail cells
# POSITIONALLY, so the rail must read [A11y, Edit, Dialog] exactly. exec
# order inside a script burst is NOT declare order (#3972: concurrent
# execs declare unsequenced — a reordered burst lands ctrl-2 on the
# wrong cell and the six `down` chords overshoot to `row 4/6/8 of 64`).
# So each exec waits on the previous app's own declare evidence:
# script2 runs `dui focus 0` + GOA11Y, script3 rides
# `goa11y: declare accepted` for GOEDIT, and
# `--host-cmd-after 'goedit: declare accepted:send-serial'` injects
# `exec GODEMO.ELF` — rail order pinned, GODEMO focused at the drive.
# M197d (#3416) seats GOEDIT between them: the adopted app's outline is
# staged from boot, the drive's ctrl-2 detour focuses its rail cell long
# enough for the 500 ms poll to read it, and ctrl-3 returns to GODEMO so
# the seat outline still ends on the demo's cell.
#
# The drive is run 01's key sequence verbatim through Return: escape
# (cancel the prompt), F10 (the bar's expanded state flips), down/right/
# right (File open -> Edit -> View), e (&Expand All mnemonic), tab (the
# focus ring hands the table the keys), down/down/right (cell r=2 c=1),
# return. The end marker is ` row 3 of 64` — a string only GOA11Y's node
# line for the final outline ever prints, so --script-expect landing on
# it means every focus block the reader observed is already in serial.
#
# EXTRA HOST PREREQUISITE (fails honestly when missing):
#   bash tools/go/build-goa11y.sh  ->  .build/go/GOA11Y.ELF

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

# --- the opt-in seat under the swapped-in high-contrast settings --------
vgate_assert 03 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 03 serial-contains 'vf: mv SETTINGS.HC -> SETTINGS.TXT ok'
vgate_assert 03 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 03 serial-contains 'gotabwm: registered'
vgate_assert 03 serial-contains 'gotabwm: mode live'
# The boot read applied a11y.contrast=high: the seat's own token probe is
# the DarkHC table (bg/surface/border/accent), the same line go-settings
# run 03 pins.
vgate_assert 03 serial-contains 'gotabwm: tokens theme=dark bg=0x000000 surface=0x0d1117 border=0x8b949e accent=0x58a6ff'
# --- the three-runtime envelope ------------------------------------------
vgate_assert 03 serial-contains 'exec: loaded GOA11Y.ELF'
vgate_assert 03 serial-contains 'goa11y: open id='
vgate_assert 03 serial-contains 'goa11y: declare accepted'
vgate_assert 03 serial-contains 'goa11y: present'
vgate_assert 03 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 03 serial-contains 'exec: loaded GODEMO.ELF'
# The serialized execs pinned declare order, not burst order: script3's
# GOEDIT rode GOA11Y's accepted declare, and the host serial-send fired
# GODEMO's exec on GOEDIT's (#3972). The rail is [A11y, Edit, Dialog] by
# construction — ctrl-2/ctrl-3 name their cells deterministically.
vgate_assert 03 serial-contains 'goedit: declare accepted'
vgate_assert 03 output-contains 'host-ui: cmd=send-serial vm=1 state=performed sent=1'
vgate_assert 03 serial-contains 'goa11y: focus win='
vgate_assert 03 serial-contains 'gotabwm: rail n=3'
# --- the same key drive run 01 makes --------------------------------------
vgate_assert 03 serial-contains 'godialog: painted'
vgate_assert 03 serial-contains 'godemo: menu expand-all'
vgate_assert 03 serial-contains 'godemo: table activate r=2 c=1'
# The reader's named states stay honest: the kind-16 answer never came
# back refused and no focused window read as a malformed file.
vgate_assert 03 serial-absent 'goa11y: query '
vgate_assert 03 serial-absent 'goa11y: bad outline win='
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'

# --- the audit: every focus step is a named node, in key order ------------
# GOA11Y dedups on (win, outline bytes), so serial carries one block per
# DISTINCT outline the 500 ms poll sampled — a subsequence of the states
# the key drive published, not necessarily all of them. The audit reads
# blocks only after 'godialog: painted': publish() precedes the first
# paint, so earlier polls could only have seen a stale share file.
#
# Canonical focused-node chain, in key order (role, name-prefix):
#   tree Tree              the initial ring focus — the CONTROL holds it:
#                          no key ever selects a tree row, so View.Sel
#                          stays -1 and no treeitem can carry 'f'
#   menu File              F10 activates the bar on title 0
#   menuitem Open          down drops File; first enabled item hovered
#   menu Edit              right lands the all-disabled menu's title
#   menuitem Expand All    right drops View on its first item
#   tree Tree              e fires &Expand All; the ring refocuses
#   row row 1 of 64        tab hands the table the keys (Row=0)
#   row row 2 of 64        down
#   row row 3 of 64        down,right land cell r=2 c=1
# Any sample the poll caught must sit on this chain, in order; the run's
# own end marker makes the last link guaranteed present.
vgate_assert 03 python-archive tools/gate/spec-support/go-wm-journey.pyar assert-03-python-01

# --- the seat describes itself ---------------------------------------------
# M197a (#3381): the seat stages its own #a11y v1 outline at A11Y.SEAT —
# the fixed rendezvous, since the seat is not a kind-16 row — and this leg
# decodes it whole. The rail subtree must name the run's two live tabs by
# their declared titles, with exactly the focused cell carrying 'f'.
vgate_assert 03 serial-contains 'gotabwm: a11y seat nodes='
vgate_assert 03 python-archive tools/gate/spec-support/go-wm-journey.pyar assert-03-python-02

# --- seat chrome is the high-contrast table -------------------------------
# The kind-4 BGRX frame at `table activate`: two rail cells (GODEMO
# focused, GOA11Y idle) over the 1280 band — the go-settings run-03 probe
# verbatim: every sampled pixel is a DarkHC chrome token, none of the
# plain-Dark ones.
vgate_assert 03 snapshot-archive 'snap-03-*.raw' tools/gate/spec-support/go-wm-journey.pyar assert-03-snapshot-01

# --- iteration hygiene -----------------------------------------------------
# The armed share persists across all three vgate_repeat boots: run 03's
# `vf rm` + `vf mv` consumed the staged pair, so re-stage SETTINGS.TXT
# and SETTINGS.HC byte-for-byte or the next iteration's runs 01/02 would
# boot the seat on high contrast (their probes pin the plain Dark
# table). Also drop every A11Y.<win> outline — the VM stops mid-run, so
# UnpublishOutline never ran, and a stale ` row 3 of 64` body could fire
# the next boot's --script-expect before its drive even started.
vgate_assert 03 python-archive tools/gate/spec-support/go-wm-journey.pyar assert-03-python-03


# ===========================================================================
# Run 04 (M216c / #3942): a refusal has a face. One tab open, the split
# chord refuses 'split: one tab'; four PageDowns mint spaces "2"-"4" and
# the press at the cap refuses 'spaces: limit 4'. Each repeat inside the
# dedupe window prints the counted 'refusal dedupe' line instead of a
# second toast — the notice lane's absorption, pinned on serial. The leg
# mutates nothing the other runs assert: it never splits, never moves a
# tab, and its spaces die with the boot.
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

# --- the opt-in seat, live mode ------------------------------------------
vgate_assert 04 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 04 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 04 serial-contains 'gotabwm: registered'
vgate_assert 04 serial-contains 'gotabwm: mode live'
vgate_assert 04 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 04 serial-contains 'gotabwm: rail n=1'
# --- the refused split names its reason; the repeat dedupes ---------------
vgate_assert 04 serial-contains 'gotabwm: notice split: one tab'
vgate_assert 04 serial-contains 'gotabwm: refusal dedupe split: one tab'
# --- the space cap: three PageDowns mint "2"-"4", the fourth refuses ------
vgate_assert 04 serial-contains 'gotabwm: space new name=2'
vgate_assert 04 serial-contains 'gotabwm: space new name=3'
vgate_assert 04 serial-contains 'gotabwm: space new name=4'
vgate_assert 04 serial-contains 'gotabwm: space switch 3->4'
vgate_assert 04 serial-contains 'gotabwm: notice spaces: limit 4'
vgate_assert 04 serial-contains 'gotabwm: refusal dedupe spaces: limit 4'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'
# Order, not just presence: the cap notice can only print after the
# fourth space exists, and each dedupe line follows its notice.
vgate_assert 04 python-archive tools/gate/spec-support/go-wm-journey.pyar assert-04-python-01

# ===========================================================================
# Run 05 (M216d / #3943): the pointer gestures' keyboard halves, live mode.
# GOCALC + NOTE open as two tabs (NOTE declares last, so it is focused);
# one chord burst drives every new seat row end to end:
#
#   ctrl-shift-v              split v — leaves {NOTE, GOCALC}, sash x=640
#   ctrl-shift-alt-left       sash-left  — 'sash v from=640 to=608'
#   ctrl-shift-alt-right      sash-right — 'sash v from=608 to=640'
#   ctrl-shift-v              the cycle's rotate step: root V -> H, sash y=360
#   ctrl-shift-alt-up         sash-up    — 'sash h from=357 to=325'
#   ctrl-shift-alt-down       sash-down  — 'sash h from=325 to=357'
#   ctrl-shift-alt-pagedown   space-move-next — creates dormant space "2"
#                             and carries the focused tab (NOTE) onto it:
#                             'space new name=2' + 'space move id= to=2',
#                             NO switch — the live strip keeps GOCALC
#   ctrl-alt-pagedown         space-next — 'space switch 1->2', visiting
#                             NOTE's new home (the R5 chord, unchanged)
#   ctrl-shift-alt-pageup     space-move-prev — carries NOTE back to "1":
#                             'space move id= to=1'
#   ctrl-alt-pageup           space-prev — 'space switch 2->1' home
#
# The sash markers pin the 32 px step and the from/to centres; the space
# markers pin create-dormant vs switch — the two halves the palette move
# and the switch chord already own, now reachable without the pointer.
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
# --- the split, the rotate, and the four 32 px sash nudges --------------
vgate_assert 05 serial-contains 'gotabwm: split v'
vgate_assert 05 serial-contains 'gotabwm: sash v from=640 to=608'
vgate_assert 05 serial-contains 'gotabwm: sash v from=608 to=640'
vgate_assert 05 serial-contains 'gotabwm: split h'
vgate_assert 05 serial-contains 'gotabwm: sash h from=357 to=325'
vgate_assert 05 serial-contains 'gotabwm: sash h from=325 to=357'
# --- the move-to-space chords: create-dormant, visit, carry home --------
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
