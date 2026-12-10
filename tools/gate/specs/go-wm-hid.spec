# go-wm-hid.spec -- M63a–e (issues #1419–#1423) class-B gate: GOTABWM HID
# capstone, plus M69c/c2 (#1530/#1535): token serial/pixel probe and the
# Ctrl+Space launcher from an honest APPS.TXT.
#
# Seed wm=none, exec GOTABWM.ELF (explicit seat, not the boot-default path).
# SPIKE + --via-virtio. Pairing is GOEDIT+GOTERM (#1405) on runs 01/02.
#
# Run 01: last declare is GOTERM (right cell, focused). After `rail n=2`,
# click `(320,10)` so TASKBAR focuses GOEDIT. `--input-string 'XYZ'` waits
# on `gotabwm: rail-click id=` (not early `goedit: present`). Chords after
# `goedit: dirty` still belong to the seat.
#
# Run 02: same pairing. `--pointer-virtio '320,10,d;960,10,u'` after
# `rail n=2` (press unfocused cell, release over the other → Reorder).
# Pin/Alt+Tab stay on run 01; this boot is the HID drag leg. go-wm-tabs
# `reorder 0->1` is M62d choreography, not this path.
#
# Run 03: seat only (no GOEDIT/GOTERM — three Go runtimes is the #1449 wall).
# `dui focus 0` after `gotabwm: win focus` supplies the M57b blur (same
# handshake as go-wm-seat). After `gotabwm: present`, Ctrl+Space opens the
# APPS.TXT launcher, type `calc` + Enter execs GOCALC.ELF as a hosted tab.
# Tokens marker pins the dark table (same shape as sysmon: tokens). A GPU
# pixel of compose-N is not what --cvc-snap returns on this seat-only boot
# (observed: 0x101418 boot fill / terminal bg). live-tokens owns window
# pixels. The catalog must not offer NOTEPAD.ELF / CALC.BIN.
#
# M71f (#1565): the same catalogue assert now covers the settings panel --
# GOSET.ELF must be offered and the retired SETTINGS.BIN must not, so the
# deletion cannot be quietly undone by an APPS.TXT row.
#
# M71g (#1566): and the process monitor -- GOTOP.ELF must be offered while
# TOP.BIN and SYSMON.BIN must not, so the same deletion of the two Zig
# programs cannot be silently undone by a manifest row either.
#
# M71h (#1567): and the image viewer -- GOVIEW.ELF must be offered while
# VIEW.BIN must not, for the same reason.
#
# Runs 04/05 (M71d / #1563, M48 BT1): seat-only. One client (GOCALC.ELF via
# script2), whose single-tab path auto-closes it after hostTicks, recording the
# bin in the reopen LIFO. Run 04's chord fires on that close marker
# (ctrl-shift-t reopens the closed bin); run 05's chord fires on the client's
# tab-open marker (ctrl-shift-d duplicates the focused tab). The two chords are
# proven in SEPARATE boots on purpose: the cv-input chord transport paces at a
# fixed 0.25 s/stroke and IGNORES --input-chords-delay (VMRunner main.swift,
# DELIVERY TRANSPORT), so in one batch the duplicate chord always lands before
# the re-exec'd clone has declared and DuplicateFocused() honest-no-ops --
# measured 2026-09-24 (and identically at baseline 8bcda39): `reopen` prints,
# `duplicate` does not. Seat-only because three Go runtimes is the #1449 wall.
# Run 02's M62e SESSION.TABS is cleared before this boot: a restore sets
# stripDone and skips the auto-close.
#
# Run 07 (M79f / #1717): four Go runtimes (seat + GOEDIT + GOTERM + GOCALC)
# at GOMAXPROCS=1 — that fit the M65 max_tasks=16 budget (64 after M129b).
# Once the rail
# reaches n=3, one chord batch proves Ctrl+Tab wrapping from the focused third
# cell to cell 1, then Ctrl+2 focusing cell 2. Both chords intentionally emit
# the established alt-tab marker chain because they share the same focus path.
#
# Run 08 (M82c / #1770): the global shortcuts registry. The monitor seeds
# GOTABWM.CHORDCONFLICT, so the seat's prologue feeds the checker the
# deliberately conflicting fixture (FIXTURE.ELF claiming the seat's palette
# chord — pin's home before M121a) and prints the full named
# refusal, then the whole table (one `gotabwm: chord` line per row) and the
# summary. The seat carries on with the UNTOUCHED shipped table: the
# fixture is a refusal exercise, not a reconfiguration. GOSET then opens
# its shortcuts view with the panel's own registered chord (ctrl+shift+h,
# a GOSET.ELF app row — re-bound from ctrl+shift+s when M81g #1767 landed
# the seat's snapshot arm on that chord first) — the registry is visible
# to a user, not just asserted. Two Go runtimes is inside the #1449 wall.
#
# Run 09/10 (M83d2 / #1786, M83e / #1778): the persisted DE layout. Run 10 is
# the dead keys: GOEDIT stages an accent, shows it, and resolves it to a
# composed letter or to literals, never dropping a key. Same two-runtime
# boot as run 09.
#
# Run 16 (M121b / #2565): run 07's three-client boot driving the tab chords —
# ctrl+shift+pageup/pagedown move the focused cell, ctrl+shift+n pins it to
# the front, ctrl+shift+w closes it. Reopen/duplicate keep runs 04/05.
#
# Run 21 (M191b / #3243): launcher verbs + filename hits — the filename
# hit as a second result kind, Tab arming the reveal verb, GOFILES
# opening the containing folder, and the M165f hand-off row as this
# face's answer to a content-intent query.
#
# Run 23 (M191d / #3245): the chord-dispatch leg — GOTERM's app-scope
# find chord and the seat's freeze-badge chord both silent on an empty
# strip, then the same freeze chord toggling once a tab holds focus.
#
# Runs 17–19 (M121e / #2568): the undo chord on every surface it routes.
# One boot per surface — a focus switch cannot ride inside a chord batch:
# the seat's WM_KEY mirror lags the app's own KEY_DOWN delivery (measured
# 2026-10-19: ~90k serial lines on this boot shape), so a batch that
# alt-tabs and keeps typing lands its tail on the OLD focus. Run 17 is
# run 01's GOEDIT+GOTERM pair: XYZ into the editor, ctrl-z routes
# `undo id=` to the focused tab and the op ring reverts (`goedit: undo`),
# and the follow-up save writes the seed bytes exactly — the revert, not
# a repaint fib. Run 18 is run 04's single-tab boot: after the auto-close
# leaves an empty strip the same chord is the seat's own undo —
# `gotabwm: undo seat` pops the reopen LIFO. Run 19 hosts GOFILES alone on
# a one-file share: d,y trashes NOTE.TXT, and ctrl-z reaches the tty-bound
# tab as the 0x1a byte — the model's own restore path answers
# (`gofiles: restored`).

# Two equal-width cells on a 1280 rail: tab 0 [0,640)=(320,10), tab 1
# [640,1280)=(960,10). Zig's left-rail (158,70) is the wrong target.
# Pane rects include y=0. No client-area mouse. No edit/term rewrite.

# HOST PREREQUISITE (fails the gate honestly when missing):
#   bash tools/go/build-gotabwm.sh   ->  .build/go/GOTABWM.ELF
#   bash tools/go/build-goedit.sh    ->  .build/go/GOEDIT.ELF
#   bash tools/go/build-goterm.sh    ->  .build/go/GOTERM.ELF
#   bash tools/go/build-gocalc.sh    ->  .build/go/GOCALC.ELF
#   bash tools/go/build-goset.sh     ->  .build/go/GOSET.ELF   (run 08)
#   bash tools/go/build-files.sh     ->  .build/go/GOFILES.ELF (runs 18-21)
#   bash tools/go/build-goclock.sh   ->  .build/go/GOCLOCK.ELF (run 22)
#
# exec-order: assert-proven -- each run ends on a script-only marker
# (`rx-gotabwm-hid-ok` / `rx-gotabwm-hid-drag-ok`), and every stage gate
# waits on guest output the program produces (`gotabwm: win focus`,
# `gotabwm: rail n=2`, `gotabwm: rail-click`, `goedit: dirty`,
# `wm: unregistered, shim resumed`).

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

# M79a (#1704): the seat's bounded demo choreography (auto-close, the
# reorder/pin/split chain, the run budget) is DEMO mode, opted in by the
# PRESENCE of /host/GOTABWM.DEMO. This spec's runs drive it -- run 04's
# reopen chord fires ON the single-tab auto-close, run 05's duplicate chord on
# the tab-open marker -- so the trigger is seeded like any other share fixture;
# a daily session never stages it and gets the live seat (go-wm-seat run 05
# proves that path end to end).
vgate_setup_python_archive tools/gate/spec-support/go-wm-hid.pyar setup-02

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
# #3357: the manifest's icon= tail decoded (all 31 rows name a staged
# raster) and at least one row's raster actually blitted — the decode
# half and the paint half of the icon= seam.
vgate_assert 03 serial-contains ' icons=31'
vgate_assert 03 serial-contains 'gotabwm: launcher icons n='
vgate_assert 03 serial-contains 'gotabwm: launcher filter q=calc n='
vgate_assert 03 serial-contains 'gotabwm: launcher exec GOCALC.ELF'
vgate_assert 03 serial-contains 'gotabwm: launcher dismiss'
vgate_assert 03 serial-contains 'gocalc: declare accepted'
# #3357: the exec'd app became a rail cell and its staged icon painted.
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

# ---------------------------------------------------------------------------
# Run 04 (M71d / #1563, M48 BT1): the reopen chord.
#
# Seat-only, one client. Boot 03 proves the launcher; these boots prove BT1.
# The seat hosts GOCALC.ELF, whose single-tab path closes it after hostTicks
# (~16) — that close is what populates the reopen LIFO. The chord fires on
# that close marker and re-execs the recorded bin; the clone declares and
# joins as a fresh tab. The duplicate chord is run 05's, in its own boot: a
# same-batch ctrl-shift-d lands 0.25 s after the reopen (cv-input pacing,
# --input-chords-delay ignored) and before the clone's declare, where
# DuplicateFocused() is an honest no-op (measured 2026-09-24). Three Go
# runtimes (seat + two clients) is the #1449 wall, which is why this is
# seat-only and not the GOEDIT+GOTERM pair.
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
# BT1: the chord outcome names the re-exec'd executable.
vgate_assert 04 serial-contains 'gotabwm: reopen GOCALC.ELF'
vgate_assert 04 serial-absent 'gotabwm: reopen missing '
vgate_assert 04 serial-contains 'gotabwm: close'
vgate_assert 04 serial-contains 'gotabwm OK'
vgate_assert 04 serial-contains 'wm: unregistered, shim resumed'
vgate_assert 04 serial-contains 'rx-gotabwm-bt1-ok'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'
vgate_assert 04 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-04-python-01

# ---------------------------------------------------------------------------
# Run 05 (M71d / #1563, M48 BT1): the duplicate chord.
#
# Same boot shape, one client. The chord fires on the client's own tab-open
# marker -- the focused tab exists and carries its bin -- and ctrl-shift-d
# re-execs it; the clone declares and the strip reads n=2 with the clone
# focused. (Run 04 carries the reopen chord; see the transport note above for
# why one batch cannot carry both.) The single-tab countdown window is
# hostTicks (~16 ticks) and the clone's declare lands ~5 ticks after the chord
# (measured 2026-09-24, by marker spacing), well inside it; seeing two tabs
# latches stripSawTwo so the countdown never fires (compositeTick).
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
# BT1: the chord outcome names the re-exec'd executable.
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

# ---------------------------------------------------------------------------
# Run 06 (M79b / #1705): the close-x button and hover highlight.
#
# Same boot shape as run 01 (two clients: GOEDIT + GOTERM). The pointer phase
# is two steps on the rail: a motion over cell 0 (the hover tint + entry
# marker) and a press/release on cell 0's close-x (the cell's rightmost 16 px
# at cellW=640: x in [624,640)). The close-x closes GOEDIT with NO focus
# change first -- no rail-click, no tab focus -- and the rail marker drops to
# n=1 with GOTERM keeping focus. The 2-step phase sits well inside the
# choreography hold (hidChordHold=32 ticks; run 01 fits a click, a type-in
# and a chord batch in the same window).
#
# The boot drops any stale SESSION.TABS first: vgate_setup_python runs ONCE
# per spec (vgate.sh runs every setup body before the run loop), so the M62e
# cleanup cannot protect a later boot. Run 05's two-tab chain writes the
# session (`session write n=2`), and without the drop this boot restored it
# (measured 2026-09-24: `session load n=2` titles=Calc,Calc -> the strip read
# n=4 with the restored placeholders, the `rail n=2` trigger never fired, and
# the pointer phase never ran). `vf rm` is the go-wm-seat run 05 pattern.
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
# M79b: hover names the cell and the close-x closes that same tab with no
# focus change first; the rail marker drops to n=1.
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

# ---------------------------------------------------------------------------
# Run 07 (M79f / #1717): Ctrl+Tab and Ctrl+2 across a three-tab strip.
#
# The last declared client (GOCALC) owns focus on arrival, so Ctrl+Tab must
# wrap to rail cell 1 (GOEDIT) and Ctrl+2 must then focus cell 2 (GOTERM).
# Four GOMAXPROCS=1 Go runtimes consume the M65 task budget exactly; the
# runner starts this phase at rail n=3 before the demo choreography can close.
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

# ---------------------------------------------------------------------------
# Run 08 (M82c / #1770): the global shortcuts registry and the conflict
# fixture.
#
# The monitor seeds GOTABWM.CHORDCONFLICT before the seat execs: the prologue
# validates the shipped table (fail-closed), feeds the checker the
# deliberately conflicting fixture — FIXTURE.ELF claiming the seat's
# palette chord (ctrl+shift+p; pin's home until M121a re-homed it to
# ctrl-shift-n) at the seat's own dispatch point — prints the full
# named refusal, then the whole table (one `gotabwm: chord` line per row)
# and the summary line. The seat carries on with the UNTOUCHED shipped
# table: the fixture is a refusal exercise, not a reconfiguration. GOSET
# then opens its shortcuts view with the panel's own registered chord
# (ctrl+shift+h, a GOSET.ELF app row — re-bound from ctrl+shift+s when
# M81g #1767 landed the seat's snapshot arm on that chord first) — the
# registry a user can actually look at. Two Go runtimes is inside the
# #1449 wall; GOMAXPROCS=1.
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
# M82c: the checker refused the conflicting fixture with the NAMED error —
# chord, dispatch point, both owners, one sentence.
vgate_assert 08 serial-contains 'gotabwm: chords refused chord conflict: ctrl+shift+p at seat owned by seat and FIXTURE.ELF'
# The loud failure (the checker accepting the fixture) must never print.
vgate_assert 08 serial-absent 'gotabwm: chords fixture accepted'
# The registry table itself, in the guest: a frozen kernel chrome row, the
# seat rows the fixture fought over and that M81g added (the snapshot
# arm), and two app rows (GOEDIT's save chord, and the GOSET chord that
# just drove this boot's shortcuts view).
vgate_assert 08 serial-contains 'gotabwm: chord ctrl+shift+k owner=kernel scope=kernel-terminal'
vgate_assert 08 serial-contains 'gotabwm: chord ctrl+shift+p owner=seat scope=seat'
vgate_assert 08 serial-contains 'gotabwm: chord ctrl+s owner=GOEDIT.ELF scope=app/GOEDIT.ELF'
vgate_assert 08 serial-contains 'gotabwm: chord ctrl+shift+s owner=seat scope=seat'
vgate_assert 08 serial-contains 'gotabwm: chord ctrl+shift+h owner=GOSET.ELF scope=app/GOSET.ELF'
# M216d (#3943): the six new seat rows dump with the table — the
# triple-modifier spellings the sash nudge and move-to-space chords own.
vgate_assert 08 serial-contains 'gotabwm: chord ctrl+shift+alt+left owner=seat scope=seat'
vgate_assert 08 serial-contains 'gotabwm: chord ctrl+shift+alt+right owner=seat scope=seat'
vgate_assert 08 serial-contains 'gotabwm: chord ctrl+shift+alt+up owner=seat scope=seat'
vgate_assert 08 serial-contains 'gotabwm: chord ctrl+shift+alt+down owner=seat scope=seat'
vgate_assert 08 serial-contains 'gotabwm: chord ctrl+shift+alt+pageup owner=seat scope=seat'
vgate_assert 08 serial-contains 'gotabwm: chord ctrl+shift+alt+pagedown owner=seat scope=seat'
# The one-seat probe still ran after the prologue; the seat still came up.
vgate_assert 08 serial-contains 'gotabwm: seat-taken'
vgate_assert 08 serial-contains 'dogfood: seat'
# The GO panel's shortcuts view, opened with its registered chord.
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

# ---------------------------------------------------------------------------
# Run 09 (M83d2 / #1786): the persisted DE table at the measured kernel path.
#
# The monitor persists keyboard_layout=de before GOTABWM starts; the standard
# kind-1 app-key path then translates HID Y/Z positions and the semicolon
# position to Unicode in the kernel, and GOEDIT saves the resulting UTF-8.
# Kind-21 remains raw usage+flags for the seat. GOSET and reboot persistence
# are covered by go-wm-default.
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

# ---------------------------------------------------------------------------
# Run 10 (M83e / #1778): dead keys under the persisted DE table.
#
# Same boot as run 09. The kernel delivers the DE acute key (usage 0x2e, the
# runner's `=`) with no symbol and the circumflex key (0x35, the runner's
# backtick) as a literal '^'; GOEDIT decides "dead" by (layout, usage) and
# composes in the app. The chords are one of each outcome:
#   =,e        acute + e            -> é      (composed)
#   `,o        circumflex + o       -> ô      (composed)
#   =,x        acute + x            -> ´x     (stray: both typed, none lost)
#   =,space    acute + space        -> ´      (the bare accent)
# `goedit: stage <accent>` is printed after the frame that shows the pending
# accent was presented, so it is the receipt the staging buffer was on
# screen. The grave (Shift+acute) has no runner token, so the layout and
# editor host tests carry it. The share persists from run 09, so the file is
# checked as a seed plus an exact appended tail.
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

# M87a: keep every prior rail/drag/close boot above. The live menu boots
# below have no demo choreography and no keyboard launch stand-ins.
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

# Raw kind-4 pixels are the presented GUEST scanout, not the host VM view.
# Three pinned glyph masks distinguish real prompt/row text from fills, and
# a colour-count probe names the emblem raster (the #2054 strip's header:
# 'W' of "Where do you want to go today?", row0 '6' of "64-bit Calc", row4
# 'T' of "Terminal". The #3357 app icon is painted ahead of each launcher
# label, so the row glyphs start at x=32; the header prompt keeps x=8. The
# masks are the same exact bitmap comparisons, only at the launcher's real
# label origin.) Save a PNG of those exact guest pixels as small local
# review evidence.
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

# Existing editor -> Apps button -> emblem press (no exec) -> row0 named
# Calculator. Held motion/release crosses the rail/content after exec and
# stays chrome. (#2054 strip coords: button at 272,702; the emblem is
# (99..163,16..80); row0 sits at y=140.)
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

# Existing GOSH -> pointer-open -> named Terminal row (manifest index 4).
# The launched app must attach a tty, present its prompt, and run a command
# with an actual successful shell status. The existing cv-input ASCII
# transport does not map '>'; do not replace typing with a monitor script.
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
vgate_assert 12 snapshot-archive 'menu-12-*.raw' tools/gate/spec-support/go-wm-hid.pyar assert-12-snapshot-01
vgate_assert 12 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-12-python-01

# The dual-path negative: pointer-open while GOEDIT owns focus, filter with
# ordinary HID keys, header press (no exec), outside press (no underlying
# click), restore the old editor and SAVE it. The bytes, not consumed=true,
# prove the old app did not receive the filter text.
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
# M191b: n=3 — the manifest row, the /host/GOCALC.ELF filename hit, and
# the M165f hand-off row this face now carries too.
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

# M91: Escape is independently exercised on the real dual-path input seam.
# #2054 AC-C4 makes it two-step on the live path: the first Escape clears
# the typed query (the `q= ` filter marker), the second dismisses.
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

# NOTE is deliberately unstaged in this spec. Both it and the non-app
# fallback seat must remain visible and refuse clicks; padding is not a row.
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

# ---------------------------------------------------------------------------
# Run 16 (M121b / #2565): the tab chords — move-left/right on
# ctrl+shift+pageup/pagedown, pin on ctrl+shift+n, close on ctrl+shift+w.
#
# Same three-client boot as run 07: the last-declared client owns rail
# cell 2 on arrival, so the move pair is a real two-step (2->1 then 1->2),
# pin jumps the focused cell to the front, and ctrl+shift+w closes it --
# pin is a partition, not a lock. Every chord lands inside the same
# hidChordHold window run 07's pair does. Reopen and duplicate keep their
# own boots (runs 04/05): cv-input paces one batch at 0.25 s/stroke and a
# same-batch second re-exec chord lands before the first clone declares
# (the run-04 transport note). The chord SPELLINGS are the card's picks
# made against the registry, not its first proposals: ctrl+shift+p is
# M121a's palette and plain ctrl+w is GOSH.ELF's kill-word (its app row
# calls it "the chord the seat must never bind"), so close rides
# ctrl+shift+w — free at every scope.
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
# M121b: the move pair emits the shared reorder marker, pin the pin marker,
# close the shared host/tab close pair.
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

# ---------------------------------------------------------------------------
# Runs 17–19 (M121e / #2568): the seat-owned ctrl+z undo chord.
#
# The seat row owns the chord's dispatch: a focused tab answers through its
# own app-scope binding — the seat routes, the KEY_DOWN (or the tty byte for
# a bound front-end) still reaches the app — and the strip-focused press is
# the seat's own undo, the reopen LIFO. GOSH/child-tty keeps the bare
# keystroke's meaning: the seat never swallows it.
#
# One boot per surface, never a focus switch inside a chord batch: the
# seat's WM_KEY mirror lags the app's own KEY_DOWN delivery (measured
# 2026-10-19 on the two-app variant: the alt-tab's mirror processed ~44k
# serial lines after the batch's tail strokes had all delivered to the
# still-focused first app — the trailing d,y,ctrl-z undid text in GOEDIT
# instead of touching GOFILES). The route marker is also emitted at
# seat-processing time, so it can print AFTER the app's own revert marker:
# the asserts pin the route's id, never its relative order.
#
# Run 17 (GOEDIT leg): run 01's pair boot. A rail click focuses GOEDIT
# (cell 0), XYZ types one merged run, ctrl-z pops it on the buffer's own
# op ring (the ActionUndo dispatch on the app's own KEY_DOWN), and the
# follow-up save must write the seed bytes exactly.
vgate_file script2-m121e.txt <<'EOF'
dui focus 0
exec GOFILES.ELF /host/FMUNDO
EOF

# Run 17 opens its OWN 9-byte seed. Runs 01/09/10 rewrite EDIT/SEED.TXT,
# so the shared file is not a stable undo fixture by this point in the
# spec; the undo assertion still compares the exact saved bytes.
#
# LIVE boot: with the demo choreography running, this injected ctrl-z
# batch did not reach the seat's chord dispatch (observed twice: save
# n=12, no undo route); the product-default live seat routes it. The
# leg's subject is the chord, not the choreography, and runs 11-15/23/24
# boot the same way.
vgate_file script-m121e.txt <<'EOF'
set GOMAXPROCS=1
vf rm SESSION.TABS
vf rm GOTABWM.DEMO
vf rm EDIT/SEED.TXT
vf mv SEED10.TXT EDIT/SEED.TXT
wm
exec GOTABWM.ELF
EOF

# The chord waits on GOEDIT's OWN post-type status line (the 10-byte seed
# ends in a newline, so the typed run lands at line 2 col 4): the 0.25
# s-per-stroke virtio injector outruns the seat's first key mirrors, and
# an earlier wait point lost the ctrl-z entirely (observed: no
# `gotabwm: key` line at all, save n=13).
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
# M121e: the chord routed (undo id= names GOEDIT's window) and the buffer's
# own op ring reverted the typed run — then the save writes the seed's 10
# bytes exactly. The route marker is seat-processed, so its serial position
# against the app's own markers is not pinned.
vgate_assert 17 serial-contains 'gotabwm: undo id='
vgate_assert 17 serial-contains 'goedit: undo n=0'
vgate_assert 17 serial-contains 'goedit: saved /host/EDIT/SEED.TXT n=10'
# The live seat exits without the demo choreography's `gotabwm OK` /
# kernel fallback report (run 11/23/24 shape); the shell's rx echo is the
# teardown proof.
vgate_assert 17 serial-contains 'rx-gotabwm-hid-ok'
vgate_assert 17 serial-absent 'goterm: line '
vgate_assert 17 serial-absent 'goedit: undo none'
vgate_assert 17 serial-absent '[EXC] parking:'
vgate_assert 17 serial-absent 'exited status=139'
vgate_assert 17 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-17-python-01

# Run 18 (M121e): the strip-focused press is the seat's own undo — the
# reopen LIFO. Run 04's exact boot shape (single GOCALC the demo
# choreography auto-closes), but the chord is ctrl-z: the strip owns undo
# with nothing focused, so the seat's answer is applyReopen — same LIFO,
# different chord.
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
# M121e: the strip-focused chord names the seat surface, then the LIFO
# supplies the tab — run 04's reopen outcome through the undo chord.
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

# Run 19 (M121e): the GOFILES leg — the chord's bound-tty spelling. One
# hosted GOFILES on a one-file share: 'd,y' trashes NOTE.TXT, then ctrl-z
# reaches the tab as the 0x1a control byte (kernel/src/input.zig's
# ctrl+letter path — a bound front-end never sees a window KEY_DOWN) and
# lands on the model's own restore path, the `u` key's twin. The seat
# prints its route marker; go-fileman run 04 owns the `u` key's own
# delete/restore round-trip, so this leg only has to prove the chord took
# the same road.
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
# M121e: the route marker names the focused tty-bound tab; the app's own
# marker names the revert. Serial order between them is not pinned (the
# seat's mirror is processed after delivery — see the run-17 note).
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

# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Run 20 (M190a / #3236): the clipboard-history paste menu. `clip alpha`
# seeds the older clip before the apps declare; GOFILES 'c' yanks NOTE.TXT
# — the M124c clip-sys publish lands a text/uri-list clip as the newer —
# the menu summons on ctrl-shift-i, down picks the OLDER clip, and Enter
# pastes through the existing deliver path: the typed write lands on the
# kernel buffer and the focused tab's own ctrl-v pulls it. `clip` readback
# proves the buffer holds the pick, `goedit: paste n=5` proves the app
# received it. Both copies are marker-ordered ahead of the chord batch —
# an in-batch app copy races the summon (the seat cannot observe a write
# the app has not completed yet), so the second distinct string is the
# monitor's own `clip` write rather than a GOEDIT ctrl-c.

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
# The two copies, typed honestly: the seeded text first (the older clip),
# the file yank's URI list second — the ring records each in copy order.
vgate_assert 20 serial-contains 'clip: stored 5 bytes'
vgate_assert 20 serial-contains 'gofiles: clip-sys n='
vgate_assert 20 serial-contains 'gotabwm: cliphist push mime=text/plain len=5 '
vgate_assert 20 serial-contains 'gotabwm: cliphist push mime=text/uri-list len=28 '
# The menu: two rows, down moves to the older clip, Enter delivers it.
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

# ---------------------------------------------------------------------------
# Run 21 (M191b / #3243): launcher verbs + filename hits. Seat-only; the
# filename hit is a real second result kind under a named bound. 'verb'
# names no app — the /host/LV/VERB.TXT hit is row 0 — so Tab arms the
# reveal verb and Enter execs GOFILES at the containing folder, whose
# one-file listing lands on VERB.TXT. A second summon types a query with
# no name match anywhere: the M165f hand-off row is the only offer left,
# and Enter on it execs `GOFILES.ELF --search <q>` — the content-intent
# answer stays the hand-off, never an inline snippet. Seat + two GOFILES
# clients is the #1449 wall the seat-only legs stay inside.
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
# A name match nothing makes still offers the hand-off row: the lone
# filtered row on 'zzzqq' is the M165f search hand-off, and Enter runs it.
vgate_assert 21 serial-contains 'gotabwm: launcher files q=zzzqq n=0'
vgate_assert 21 serial-contains 'gotabwm: launcher filter q=zzzqq n=1'
vgate_assert 21 serial-contains 'gotabwm: launcher search q=zzzqq'
vgate_assert 21 serial-contains 'gofiles: search arg q=zzzqq'
# Two independent GOFILES windows (reveal, then the hand-off search).
# The seat's shim exec never prints the kernel's `exec: loaded` line for a
# hosted client (run 12's GOTERM is the same shape), so the app's own
# open marker is the load evidence; the python below pins the count at 2.
vgate_assert 21 serial-count 'gofiles: open id=' 2
vgate_assert 21 serial-contains 'gotabwm OK'
vgate_assert 21 serial-contains 'wm: unregistered, shim resumed'
vgate_assert 21 serial-contains 'rx-gotabwm-verbs-ok'
vgate_assert 21 serial-absent 'gotabwm: launcher missing '
vgate_assert 21 serial-absent '[EXC] parking:'
vgate_assert 21 serial-absent 'exited status=139'
vgate_assert 21 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-21-python-01

# --- run 22 (M190c / #3238): the rail-depth leg -------------------------
# Seat + GOEDIT + GOCLOCK (three Go runtimes, inside the #1449 wall at
# GOMAXPROCS=1). GOEDIT declares first (cell 0), GOCLOCK second (cell 1,
# focused). Chords arm a 3s timer; its expiry posts a kind-12 toast, so
# the badge counts it on GOCLOCK's cell (`rail badge id=<clock> n=1`).
# The pointer script then: left-clicks cell 0 (seat focus moves to
# GOEDIT), left-clicks cell 1 (GOCLOCK takes focus -> `rail badge n=0`),
# right-clicks cell 1 (the button-2 menu opens, `rail menu open id=`),
# and left-clicks the Quit row (`rail menu pick quit` -> the close-x's
# closeTabByID seam -> `host close`/`tab close` and the window is gone).
# Menu geometry for n=2: cell 1 anchors the panel at x=640, Quit is row
# 3 of the 4x20px list at y=RailHeight+2 => the click lands (700,97).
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

# ---------------------------------------------------------------------------
# Run 23 (M191d / #3245): the chord-dispatch leg. The composition card's
# empty-seat half — go-term run 06 pins the other half (a focused GOTERM
# answers ctrl-shift-g with ITS find bar and no seat row fires).
#
# One batch lands three chords on the focused EMPTY strip:
#   ctrl-shift-g  GOTERM's app-scope find row (#3242). The registry gives
#                 the seat no row on it and no app is focused — it fires
#                 nothing: no freeze, no undo, no open.
#   ctrl-shift-f  the seat's OWN freeze-badge row — matched, but its
#                 action finds no focused tab and honestly no-ops. The
#                 "fires correctly by focus" negative.
#   ctrl-space    a row the strip does own — 'launcher open n=' is the
#                 batch's delivery witness: the chords arrived and the
#                 seat was dispatching the whole time.
# The launcher's 'calc' + return then execs GOCALC (run 03's pick), the
# new tab takes focus, and batch two's ctrl-shift-f — same chord that
# no-oped a moment ago — now toggles its badge: 'freeze id= on'.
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
# The delivery witness — the batch reached a seat that was dispatching.
vgate_assert 23 serial-contains 'gotabwm: launcher open n='
vgate_assert 23 serial-contains 'gotabwm: launcher filter q=calc n='
vgate_assert 23 serial-contains 'gotabwm: launcher exec GOCALC.ELF'
vgate_assert 23 serial-contains 'gotabwm: launcher dismiss'
vgate_assert 23 serial-contains 'gocalc: declare accepted'
vgate_assert 23 serial-contains 'gocalc: present'
vgate_assert 23 serial-contains 'gotabwm: tab open id='
# The same chord that printed nothing on the strip now toggles the badge.
vgate_assert 23 serial-contains 'gotabwm: freeze id='
vgate_assert 23 serial-contains 'rx-gotabwm-dispatch-ok'
# The strip half fired NOTHING: no freeze/thaw before a tab existed and
# no other seat row answered either chord.
vgate_assert 23 serial-absent 'gotabwm: thaw id='
vgate_assert 23 serial-absent 'gotabwm: undo '
vgate_assert 23 serial-absent 'gotabwm: reopen '
vgate_assert 23 serial-absent 'gotabwm: duplicate '
vgate_assert 23 serial-absent 'gotabwm: tab close id='
vgate_assert 23 serial-absent 'goterm: find open'
vgate_assert 23 serial-absent '[EXC] parking:'
vgate_assert 23 serial-absent 'exited status=139'
vgate_assert 23 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-23-python-01

# ---------------------------------------------------------------------------
# Run 24 (#3914): the rail hover-preview card. Run 23 removed GOTABWM.DEMO
# from the shared fixture, so this boot is the LIVE seat: two tabs stay open
# and only the pointer phase changes the rail.
#
# Three real scanouts: hover-pre-0 is the presented rail before the pointer
# moves (no card), hover-pre-1 follows the post-present `gotabwm: preview`
# receipt (the 240x60 card under cell 1), and hover-pre-2 follows the
# post-present dismiss receipt after ctrl-tab moves focus: the hovered
# tab's status line would go stale, so the seat dismisses the card rather
# than reword it under a stationary pointer. M216n (#3953): dwell rides
# a 500 ms ADR 0060 deadline on slot 95 through the seat's timer queue,
# not heartbeat counts, so at most one `gotabwm: tick` line can fall
# between the hover entry and the preview receipt.
#
# #3913 baseline repair: the ctrl-tab chord waits for the guest's own
# stream-completion receipt (`cvspike: snap n=2`, the second capture on
# this boot), not the preview marker. Armed on the marker, the chord's
# keystrokes are serviced ahead of the queued kind-4 capture request and
# the seat dismisses the card first — OBSERVED 24: `gotabwm: preview
# dismiss id=5` then `cvspike: snap n=2`, so hover-pre-1 held a frame with
# `card border rows = 0/0`. The dismiss receipt keeps its own arming.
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
# The live seat exits without the demo choreography's `gotabwm OK` /
# kernel fallback report (run 11/23 shape); the shell's own rx echo is
# the teardown proof.
vgate_assert 24 serial-contains 'rx-gotabwm-hid-ok'
vgate_assert 24 serial-absent '[EXC] parking:'
vgate_assert 24 serial-absent 'exited status=139'
vgate_assert 24 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-24-python-01
vgate_assert 24 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-24-python-02
vgate_assert 24 snapshot-archive 'hover-24-0.raw' tools/gate/spec-support/go-wm-hid.pyar assert-24-snapshot-01
# M216b (#3941): the rail cell carries its tab's title. Cell 0 is GOEDIT's
# "Edit" — the bitmap 'E' row 0 is 0x7f, seven lit px starting at the
# title origin x=27 (contentX 7 + icon slot 16 + gap 4), band y=7..14.
# The seat stages no FONTS.TXT, so this is the 8px degrade face; the ink
# is Ink focused / InkMuted idle, so either token's bytes count.
vgate_assert 24 snapshot-archive 'hover-24-0.raw' tools/gate/spec-support/go-wm-hid.pyar assert-24-snapshot-02
vgate_assert 24 snapshot-archive 'hover-24-1.raw' tools/gate/spec-support/go-wm-hid.pyar assert-24-snapshot-03
vgate_assert 24 snapshot-archive 'hover-24-2.raw' tools/gate/spec-support/go-wm-hid.pyar assert-24-snapshot-04

# ---------------------------------------------------------------------------
# Run 25 (M216d / #3943): the pointer-only gestures' keyboard/pointer
# halves that run 16 does not already pin.
#
# Same three-client boot as runs 07/16: the last-declared client owns rail
# cell 2 on arrival, so cell 0 is an UNFOCUSED tab — the honest target for
# a close that must not move focus.
#
#   pointer (after 'rail n=3'):  100,10,mc — a MIDDLE press on cell 0's
#     body (x=100 is nowhere near the 16px close-x zone, and middle is
#     not left: no rail-click, no drag arm, no focus change). The press
#     closes cell 0's tab through applyRailClose — the close-x's own
#     seam, so 'host close id=' / 'tab close id=' and 'rail n=2' follow.
#   chords  (after 'tab close id='):  ctrl-shift-n pins the focused tab
#     (the M216d toggle's first half), ctrl-shift-n again UNPINS it
#     through the rail menu's own path — 'pin id=<focus> on' then ' off',
#     and the order line's pin bits all read 0 afterwards. The trigger is
#     the close marker, NOT 'rail n=2': the three-client declare prints a
#     TRANSIENT n=2 while the third app is still landing, and a substring
#     watcher fires on its first hit — the chords then land before the
#     middle click, the pin fronts cell 0, and the click closes the wrong
#     tab (observed flaky on unmodified main, M216e fixup).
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
# M216d: the middle press closes through the shared close pair — and a
# middle press is never a rail-click (that marker is left-button only).
vgate_assert 25 serial-contains 'gotabwm: host close id='
vgate_assert 25 serial-contains 'gotabwm: tab close id='
vgate_assert 25 serial-contains 'gotabwm: rail n=2'
# The toggle: pin on, then the SAME chord unpins off.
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

# ---------------------------------------------------------------------------
# Run 26 (M216e / #3944): the dirty tab's dot and its Reopen toast.
#
# Live seat + ONE GOEDIT on /host/EDIT/M87.TXT — the two-runtime boot the
# #1449 wall allows (script-m87 is the live-seat script: no demo
# choreography to close the tab underneath the leg). 'XY' types into the
# buffer; GOEDIT's slot-53 bit fans the kind-20 mirror and the seat marks
# the row `gotabwm: unsaved id=<id> on` — the rail dot's own receipt.
# ctrl-shift-w then closes the dirty tab: the close-time state ask already
# fed the reopen LIFO, and the seat queues the `unsaved: <title>` action
# toast (`gotabwm: unsaved close id=`). The pointer click at the toast's
# centre IS the undo — applyReopen re-execs GOEDIT.ELF, the blob replays
# the undo ring, and the follow-up ctrl-s saves the restored bytes
# exactly: M87.TXT is 10 bytes, 'XY' makes 12.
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
# The kind-20 bit-12 mirror marked the row — the rail dot's receipt.
vgate_assert 26 serial-contains 'gotabwm: unsaved id='
vgate_assert 26 serial-contains ' on'
# The dirty close queued the Reopen toast and named itself.
vgate_assert 26 serial-contains 'gotabwm: host close id='
vgate_assert 26 serial-contains 'gotabwm: tab close id='
vgate_assert 26 serial-contains 'gotabwm: unsaved close id='
vgate_assert 26 serial-contains 'gotabwm: notify paint id='
vgate_assert 26 serial-contains 'gotabwm: notify dismiss id='
# The click ran applyReopen: the LIFO supplied the bin, the blob restored
# the typed bytes, and the save proves them (10 seed + 2 typed = 12).
vgate_assert 26 serial-contains 'gotabwm: reopen GOEDIT.ELF'
vgate_assert 26 serial-contains 'gotabwm: tab open id='
vgate_assert 26 serial-contains 'goedit: state restored'
vgate_assert 26 serial-contains 'goedit: saved /host/EDIT/M87.TXT n=12'
vgate_assert 26 serial-contains 'rx-gotabwm-menu-ok'
vgate_assert 26 serial-absent '[EXC] parking:'
vgate_assert 26 serial-absent 'exited status=139'
vgate_assert 26 python-archive tools/gate/spec-support/go-wm-hid.pyar assert-26-python-01

# M221c (#4051) parallel leg: run 02's rail drag rides the authenticated
# saveable vsock-input stream. This leg is intentionally additive — the
# custom-virtio fallback legs above remain unchanged.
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
