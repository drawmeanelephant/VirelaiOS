# go-dogfood.spec -- M69a (issue #1528) class-B gate: the daily-driver beat on
# the DEFAULT Go seat (no `wm` override anywhere in this spec).
#
# Two boots, one beat. Each boot stages a slice of the beat's apps on the same
# default seat, and each slice is phase-gated: the harness forwards the next
# `exec` only after the previous app's own marker says it was HOSTED, so the
# serial order is the beat order and not the scheduler's. The six markers are
# printed by guest programs -- the seat and the apps themselves -- so no staged
# line and no harness echo can produce one (D2).
#
#   boot 01   first-boot GOSH -> exec NOTE.ELF      seat, gosh, note, ok
#   boot 02   exec GOCALC.ELF -> exec WEB.ELF PAGE  seat, calc, page, ok
#
# WHY TWO BOOTS, not one (both limits observed in-tree, neither invented here):
#
#  1. The runner forwards at most THREE command phases per boot (`--script`,
#     `--script2`, `--script3`, each released by its own `-after` marker --
#     host/vm-runner/Sources/VMRunner/main.swift). Four phase-gated execs need
#     four phases. Putting two execs in one phase would leave their declare
#     order to the scheduler, and an ordered assert on a race is a flake, not
#     evidence.
#  2. The seat's PROVEN envelope is three Go runtimes: itself plus two clients
#     (M65d / #1442: 3 kernel + 3x4 Ms + 1 spare; see the maxTicks note in
#     user/go/gotabwm/seat.go). That is an envelope, not a documented failure --
#     four live Go runtimes have not been tried, and #1449 is the record of a
#     different shape entirely (a THIRD SEQUENTIAL exec from one EL0 parent,
#     which M70c-S2 then measured as unreproduced at its head). So each boot
#     stages two client apps, which is also the shape go-wm-default (one app)
#     and go-wm-tabs (two) already prove. Reason 1 alone is a hard limit; this
#     one is the conservative choice inside a proven envelope, and is labelled
#     as such rather than cited as a wall.
#
# The beat is therefore a tour of the default seat: shell+editor together,
# then calculator+browser together. All four apps, one seat, same share.
#
# What each marker actually proves -- stated precisely, because the obvious
# reading of the app markers is stronger than the wire supports:
#
#   dogfood: seat   the seat's own line, after registration AND the one-seat
#                   probe returned: the DEFAULT seat owns the desktop.
#   dogfood: gosh   the APP, on its accepted-declare path only. Read this for
#   dogfood: note   what it is: the seat ANSWERED the declare with the ack's
#   dogfood: calc   applied bit set, i.e. a WM seat is there and the app is on
#                   it -- NOT proof that a tab opened. gotabwm's applyRPC acks
#                   applied=1 on this path whether or not tabs.OpenTab took
#                   (interop.go), and the app cannot see the difference, so
#                   these three lines must not be asked to carry the hosting.
#   dogfood: page   WEB, once, on the first frame of a LAID-OUT page reaching
#                   the scanout -- the page rendered.
#   dogfood: ok     the seat's host-done line, printed only when this boot
#                   actually hosted a tab: the dogfoodHosted latch is set by a
#                   successful tabs.OpenTab alone (interop.go).
#
# HOSTING is therefore pinned where the kernel-side truth lives: the seat's own
# `gotabwm: tab open id=` counter, asserted at TWO per boot below -- the idiom
# go-wm-tabs.spec uses for the same two-tab property. Without that count the
# gate could regress to one hosted app per boot and still pass, since one tab
# sets the latch that `dogfood: ok` hangs on and every app marker above would
# still fire.
#
# The browser is attached with WM_RPC kind 5 (attach), not kind 8
# (declare_fullscreen), so the page keeps the 512x384 geometry the live-web
# gates pin. Attach is what makes the page VISIBLE here: the seat paints the
# blank desktop only while its strip is empty, and that compose-N fill sits
# ABOVE user windows -- an undeclared browser would be silently overpainted.
#
# HOST PREREQUISITE (fails the gate honestly when missing):
#   bash tools/go/build-gotabwm.sh        ->  .build/go/GOTABWM.ELF
#   bash tools/go/build-gosh.sh           ->  .build/go/GOSH.ELF
#   bash tools/go/build-note.sh           ->  .build/go/NOTE.ELF
#   bash tools/go/build-gocalc.sh         ->  .build/go/GOCALC.ELF
#   bash tools/go/build-web.sh browser    ->  .build/go/WEB.ELF (the name the
#                                             app claims to the WM; the script
#                                             defaults it now)
#   bash tools/go/build-goterm.sh         ->  .build/go/GOTERM.ELF    (boot 04)
#   bash tools/go/build-charmhello.sh     ->  .build/go/CHARMHELLO.ELF (boot 04)
#   bash tools/go/build-files.sh          ->  .build/go/GOFILES.ELF   (boots 05/06/08)
#   bash tools/go/build-gosound.sh        ->  .build/go/GOSOUND.ELF   (boot 07)
#   bash tools/go/build-goedit.sh         ->  .build/go/GOEDIT.ELF    (boots 08/09/13)
#   bash tools/go/build-goview.sh         ->  .build/go/GOVIEW.ELF    (boot 08)
#   bash tools/go/build-goset.sh          ->  .build/go/GOSET.ELF     (boot 09)
#   bash tools/go/build-goclock.sh        ->  .build/go/GOCLOCK.ELF   (boot 13)
#   bash tools/go/build-goterm.sh already covers boot 09's terminal tab.
#   (the page is the pinned fixture user/go/browser/testdata/gate-page.html,
#    staged as /host/DOGFOOD.HTML; no new fixture)
#
# M69b subscribes to the same six markers for its `--screenshot-after`; see
# docs/testing.md.
#
# M69g (#1558) adds a THIRD boot: GOSH ALONE on the same default Go seat,
# captured after a settle, with a PIXEL assert on its first terminal line.
# The two boots above are marker-only by design; a tab that renders nothing is
# invisible to every one of them, which is exactly how #1558 escaped. Boot 03
# is the falsifiable half — the seed, the seat and the shell are the same, and
# only GOSH is hosted, so the captured frame's tab region is the shell's own
# pixels and nothing else.
#
# M73z (#1638) adds a FOURTH boot: the M73 milestone acceptance, one boot in
# which the default seat drives the whole terminal promise as a user would:
# (a) Enter-summon + the docked Terminal entry (apps.txt:8, dock=true) through
# the launcher -> M73c's honest goterm: markers; (b) a staged share script's
# rows (box-drawing + wide rune, paste >256 B) drag-selected and pushed back
# through GOTERM's bound tty with Ctrl+Shift+C/V (M73e's exact chain) -> every
# line runs; (c) its clear+redraw burst followed by the monitor `tty` line
# reading 0/0 (M73f-1 polarity + M73f-2's line, after the burst settles);
# (d) a LIVE resize -> charmhello's own `charmhello: size` with the NEW
# cells + repaint (M73j — there is no window-edge drag seam under the
# seat: no kernel resize grip, no gotabwm gesture, and the monitor's
# `dui kresize` moves the rect WITHOUT notifying the owner
# (resize_window_keyboard emits no WIN_RESIZE; driving_award.zig:3078
# vs user_resize:1977 — observed serial-04: kresize marker, zero size
# markers after), so the card's "whichever the spec pick supports"
# picks M73j's OWN proven owner seam: one `r` keydown ->
# vi.WinResize(512x384 -> 64x23, go-charmhello's green path) — with
# `r` delivered by --input-key ANCHORED on the seat's own
# `gotabwm: alt-tab id=4` marker, because the seat drains WM_KEY one
# event per composite tick: an in-list `r` 0.25 s behind alt-tab
# reaches the kernel BEFORE focus moves (observed serial-04: the `r`
# fanned at 2002, the pin step forced focus 3 later, zero
# charmhello key markers));
# (e) the captured scanout pixel-asserts
# the rune row's box cells, the wide rune's cell pair, and no ink past col 79
# (M73a-2 + M73g's width wall) at the END of the sequence. Staging rides the
# STARTUP.SH contract (host-side file, silent run before GOTERM's first
# prompt — the serial line cap is 256 B, so a >256 B line cannot be staged
# through the console), and the phases mirror go-wm-hid's proven input set
# (`--via-virtio` alone). The pick of this spec over live-term-depth is
# evidence-made: live-term-depth boots WITHOUT GOTABWM by design (M73d
# geometry, header), so the launcher half cannot exist there; only this spec
# has the default seat + staging + snapshot shape. STARTUP.SH is shared by
# all four boots on purpose: boot 03's pixel pin counts terminal-green pixels
# in row 0 and the first staged row is a dense ASCII echo, so the assertion
# still measures green ink, not a prompt.
#
# M82d2 (#1785) adds boots 05 and 06: the notifications center's POLICY, on the
# LIVE default seat (the demo trigger is removed between boots 04 and 05 -- see
# the hook there). Boot 05 is a user's away-from-keyboard sequence: an app
# raises a toast (GOFILES, a completed copy), the user opens the center and
# turns do-not-disturb ON from its header, the same app raises a SECOND notice
# and it is HELD -- acked to the app, kept in the center's history, never
# painted as a toast. Boot 06 restarts the seat on the same share: the DND
# choice and both notices are still there, restored before the first paint,
# and the reopened center shows them. GOTABWM.DEMO's removal is what makes the
# seat live; nothing else about the default seat is overridden (still no `wm`
# row anywhere). The corrupt-history half of the card is go-wm-default's
# boots 13-16.
#
# M118e (#2483) adds boot 07: GOSOUND's RECORD mode on the default seat. The
# dogfood runner attaches no audio device at all, so the boot pins the
# mode's existence and the device-absent honest outcome (slot 91 ready=0,
# slot 92's ENXIO, no file on the share). The assert-time SoundInProbe
# --sound-in --share leg then repeats the record under a real input stream
# -- the consented shape lands a WAV the host re-verifies off the share
# (header, duration, sha256), the mic-denied shape is the bounded ETIMEDOUT
# refusal with no file: both pinned, exactly as live-sound-record does for
# GOREC.
#
# M124f (#2585) adds boot 08: the cross-app data-flow journey, one boot on
# the LIVE default seat (the demo trigger stayed removed since boot 05),
# exercising every M124 pipe end-to-end the way a user would hit them:
#
#   * an EMPTY SESSION.TABS is staged on boot 07's tag asserts, so the seat
#     restores an empty strip — no starter GOSH — and GOFILES + GOEDIT are
#     exactly the two tabs the ctrl-shift-v split needs (SplitV refuses
#     count!=2).
#   * script a seeds the kernel clipboard (`clip seeded77`) before exec —
#     GOEDIT's ctrl-v then proves the clipboard's READ direction (slots
#     38/39, so every app here is exec'd -u0 for CAP_CLIPBOARD), and
#     GOVIEW's 'c' later proves the typed WRITE direction
#     (`gview: copy mime=image/png` — the M124c receipt).
#   * ONE chords burst does the whole keyboard half while GOEDIT stays
#     focused: ctrl-shift-v splits {GOFILES|GOEDIT} (seat-scope, focus
#     keeps), ctrl-a selects SEL.TXT's 17 bytes (the M124e publish:
#     `goedit: selpub` + `gotabwm: sel pub`), ctrl-v pastes the seeded
#     clipboard over the selection, ctrl-shift-s raises the M124b shared
#     picker seeded "SEL.TXT" — six backspaces clear it (a seventh would
#     climb to /host), a fresh name resolves against the picker's cwd, and
#     the save lands SAVED.TXT on the share, which GOFILES' watch feed
#     reports (`gofiles: watch created SAVED.TXT` — the picker -> /disk ->
#     visible-in-GOFILES leg).
#   * ONE pointer sequence does the whole gesture half: a rail click on
#     GOEDIT's cell pins focus (the drop hit-test resolves an overlap to
#     the focused tab — GOFILES' live rect still spans the release point),
#     press+held move on NOTE.TXT's row arms the M124a drag, and the
#     release over GOEDIT's right pane drops it (`goedit: drop text/plain`
#     + `gofiles: drag end delivered`); a rail click on GOFILES' cell then
#     hands it the keys. NOTE: the seat's content forward does not deliver
#     a right-button press to an SGR app (observed: only b=0/b=32 reports
#     ever print — go-fileman's menu boot ran on the kernel desktop), so
#     M124d is exercised through GOFILES' 'o' handler list on PIC.PNG —
#     the same choose->launch pipe the submenu feeds — typed by
#     --input-string after the rail click; the pick launches GOVIEW.ELF,
#     which is also how the journey stages the image GOVIEW's 'c' then
#     copies (--input-key 8). A run of unpressed hovers gives the boots
#     wall-clock headroom, and the last step middle-clicks inside GOTERM's
#     fullscreen pane delivering the published buffer (`goterm: sel-paste`
#     -> the pasted line submits -> `goterm: line echo sel-live-ok` —
#     M124e cross-app).
#   * script c execs GOTERM only after `gview: copy` — an earlier declare
#     would paint its fullscreen window over the panes mid-gesture. The run
#     ends on `goterm: done status=0` and the cvc-snap pixel assert proves
#     the pasted line painted real ink.
# M123e (#2579) adds no boot: a per-run assert (refusal-pair.py, staged
# below) fails any refusal-shaped serial line -- `rc=-<n>` or a
# `refuse[d]` verb -- that no UI-surface marker answers. The journey's
# observed refusal set (boot 05's `gofiles: clip-sys rc=-7` receipt,
# boot 06's refusal toast, boot 07's `gosound: rec refused ENXIO`) and
# the named non-failure classes are documented in the helper.
#
# M121f (#2569) adds boot 09: the M121 arc's acceptance -- a keyboard-only
# daily-driver journey on the LIVE default seat (the demo trigger stayed
# removed since boot 04's between-run cleanup, and a tag-08 assert below
# empties SESSION.TABS so the strip starts restored-empty). NO pointer
# phase is armed at all: the run carries no --pointer-virtio, and the
# serial is pinned free of the pointer-produced markers (rail-click, the
# tty drag-select pair, the drag/drop family). One chord batch walks the
# surfaces the way a user drives them -- a typed run -> the '?' hint
# overlay -> ctrl+z undo -> the move pair -> pin -> palette exec ->
# close -> reopen -- and the M121d badge's transition lines plus its
# panel pixels pin the focus tracking. Choreography in the boot-09
# block at the end.
#
# exec-order: assert-proven -- every phase gate is anchored on guest output
# (the seat's, an app's, or the kernel's own marker: dogfood: seat ->
# user-el0 reaped -> gotabwm: present (the seat's own first present, reached
# only once NOTE's user window created render demand — boot 04's string
# phase fires here, go-wm-hid's chords fire on this same marker);
# goterm: prompt / dui: term sel end / goterm: done status=0 /
# charmhello: ready are all program markers), and the run ends on
# `charmhello: repainted` — a marker only charmhello prints after
# ActionResized, so a program that never ran still fails the run.
# Boot 09's shape is the same: script phases anchor on dogfood: seat /
# goterm: ready / gotabwm: rail n=3 (both async declares must have landed
# for the rail to reach three), the chord batch releases on
# `goedit: present`, and the script-owned rx echo ends the run only after
# every load-bearing assert has program output to read.

vgate_name go-dogfood "issue #1528 M69a: the DEFAULT Go seat hosts the daily-driver beat (GOSH+NOTE, then GOCALC+WEB) with ordered guest-printed dogfood: markers"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

# M76d (#1677): boot 01 also pins the boot-wide splash-to-shell chain. A
# successful seat bind releases the splash silently, so this boot asserts the
# observable kernel/banner/autostart/seat/first-boot/prompt order and that the
# bounded no-seat splash timeout did NOT fire. The negative remains covered by
# live-roadpops boot 01: a share without GOTABWM completes under --timeout 30,
# prints the bounded splash timeout AND '(shim compositing)', and captures the
# returned Road Pops terminal.

# --- boot 01: the shell and the editor on the default seat -----------------
# Phase 1 hands focus away from the seat's startup probe. The default seat
# then restores its missing SESSION.TABS branch and launches the starter GOSH;
# do not explicitly exec GOSH here or the first-boot path is suppressed as a
# duplicate client.
vgate_file script-01a.txt <<'EOF'
dui focus 0
EOF

# Phase 2 waits for the starter's prompt to reach the terminal, then launches
# NOTE as the second client on the same default seat.
vgate_file script-01b.txt <<'EOF'
exec NOTE.ELF
EOF

# Phase 3 waits on the seat's `dogfood: ok` (host-done), so the beat slice has
# finished before the run ends; the end marker itself is script-owned.
vgate_file script-01c.txt <<'EOF'
echo rx-dogfood-01-ok
EOF

# M79a (#1704): the seat's bounded demo choreography (auto-close, the
# reorder/pin/split chain, the run budget + exit sweep) is DEMO mode, opted
# in by the PRESENCE of /host/GOTABWM.DEMO. This spec's boots autostart the
# seat and its acceptance chains are written against that choreography (boot
# 04 ends on the budget + sweep), so the trigger is seeded here like any
# other share fixture. A daily session never stages this file and gets the
# live seat (go-wm-seat run 05 proves that path end to end).
vgate_setup_python_archive tools/gate/spec-support/go-dogfood.pyar setup-01

vgate_setup_python_archive tools/gate/spec-support/go-dogfood.pyar setup-02

# M82d2 (#1785): boot 05's notice sender is GOFILES.ELF (its completed copy
# raises a toast, go-wm-seat run 06's adopter), so stage the tree its copies
# need. Directories sort first: DIR1 is entry 0, DIR2 entry 1, SOURCE.TXT
# entry 2 -- which is what the key batches in boot 05 count on. Two
# destinations because a paste never overwrites: the SECOND notice needs a
# copy that succeeds, and the same file cannot be pasted twice into one dir.
vgate_setup_python_archive tools/gate/spec-support/go-dogfood.pyar setup-03
# M123e (#2579): the refusal-pairing audit. Every boot's serial is scanned by
# refusal-pair.py (written into $RUN_DIR here, asserted per run below): any
# `rc=-<n>` or `refuse[d]` line must pair with a UI-surface marker in the same
# boot -- the seat's M123a refusal toast, its notify surfaces, or the app's own
# M123b/M123d banner/empty markers. The named non-failure classes (pre-UI init,
# seat->app protocol acks, capability vocabulary, receipts) are documented in
# the helper -- listed, never silently swallowed.
vgate_file refusal-pair.py <<'EOF'
# M123e (#2579) -- no serial-only refusals in the dogfood journey.
#
# Scans the run's serial ($VG_SER; tag 07 also scans the SoundInProbe sub-leg's
# $RUN_DIR/gosound-rec-serial.log) for refusal-shaped lines and fails when one
# carries no UI-surface marker.
#
# Refusal-shaped: `rc=-<n>` (a guest marker reporting a negative kernel return)
# or a refuse/refused verb.
#
# PAIRED when a UI marker follows the line in the same serial:
#   - seat: `gotabwm: refusal` (the M123a toast, incl. act/dedupe lines),
#     `gotabwm: notify paint`, `gotabwm: notify held`
#   - same app prefix: `<app>: banner`, `<app>: banner act`, `<app>: empty`
#
# Self-paired (the line IS the UI marker's serial receipt):
#   - `gotabwm: refusal*` -- the toast's own marker
#   - `<app>: banner*` / `<app>: empty` -- the banner/empty-state markers
#   - `goedit: state restored` -- the re-exec'd editor's restored tab is
#     the visible surface its missing-file rc=-6 read reports on (boot 09:
#     the reopened GOEDIT restores its buffer instead of re-showing the
#     empty plate, so `empty` never pairs its second read)
#   - `gosound: * refused` / `gosound: rec write refused rc=` -- GOSOUND parks
#     its refused state in-window (stRefused; "Empty and refused park in the
#     window", user/go/sound/main.go), so the marker reports a visible state
#
# Named non-failures (listed, not swallowed):
#   init: refuse missing-init    pre-UI boot path; no seat exists yet, the
#                                marker IS the record
#   gotabwm: rpc refuse          seat->app RPC acks -- the kind's "not now";
#   gotabwm: sel refuse          the app re-polls. Flow control, not failures
#   cap: refuse                  the capability table's refusal-VOCABULARY
#                                line, not an event
#   gofiles: clip-sys rc=        M124c's best-effort file:// URI publish to the
#                                kernel clipboard: EACCES under a cap-less
#                                exec is the designed receipt (user/go/files/
#                                state.go); the copy the user asked for worked
#
# A `<app>: notify refused` line pairs the same way -- a following
# `gotabwm: notify` marker means the seat still queued/painted the notice.
import bisect, os, re, sys

REFUSAL = re.compile(r"rc=-\d|\brefus(?:e|ed|al)\b")
SELF = ("gotabwm: refusal", ": banner", ": empty",
        "gosound: rec refused", "gosound: meter refused", "gosound: refused",
        "gosound: rec write refused")
EXEMPT = ("init: refuse missing-init", "gotabwm: rpc refuse",
          "gotabwm: sel refuse", "cap: refuse",
          "gofiles: clip-sys rc=")
SEAT_UI = ("gotabwm: refusal", "gotabwm: notify paint", "gotabwm: notify held")
APP_UI = (": banner", ": empty", "goedit: state restored")
PREFIX = re.compile(r"^([a-z0-9]+):")


def scan(lines, label):
    seat_at = [i for i, l in enumerate(lines) if any(s in l for s in SEAT_UI)]
    app_at = {}
    for i, l in enumerate(lines):
        if any(s in l for s in APP_UI):
            m = PREFIX.match(l)
            if m:
                app_at.setdefault(m.group(1), []).append(i)
    paired = selfp = exempt = 0
    bad = []
    for i, line in enumerate(lines):
        if not REFUSAL.search(line):
            continue
        if any(x in line for x in EXEMPT):
            exempt += 1
            continue
        if any(x in line for x in SELF):
            selfp += 1
            continue
        ok = bisect.bisect_right(seat_at, i) < len(seat_at)
        if not ok:
            m = PREFIX.match(line)
            if m and m.group(1) in app_at:
                ok = bisect.bisect_right(app_at[m.group(1)], i) < len(
                    app_at[m.group(1)])
        if ok:
            paired += 1
        else:
            bad.append(line.strip()[:160])
    print("%s: refusal pairing -- %d paired, %d self-paired UI markers, "
          "%d named non-failures, %d UNPAIRED"
          % (label, paired, selfp, exempt, len(bad)))
    for b in bad:
        print("  UNPAIRED refusal: " + b)
    return bad


fail = 0
fail += len(scan(
    open(os.environ["VG_SER"], errors="replace").read().splitlines(),
    "serial " + os.environ["VG_TAG"]))
tag = os.environ["VG_TAG"]
if tag == "07":
    extra = os.path.join(os.environ["RUN_DIR"], "gosound-rec-serial.log")
    if not os.path.exists(extra):
        sys.exit("gosound-rec-serial.log missing (the SoundInProbe assert "
                 "produces it before this leg)")
    fail += len(scan(open(extra, errors="replace").read().splitlines(),
                     "gosound-rec"))
if fail:
    sys.exit("%d serial-only refusal line(s) -- every rc<0/refusal in the "
             "dogfood journey must carry a UI marker" % fail)
EOF

# M124f (#2585): boot 08's FLOW tree — exactly three name-sorted files so the
# rows the journey presses are deterministic: NOTE.TXT row 0 (the drag's
# payload: 8 bytes so `n=` pins the splice), PIC.PNG row 1 (the Open With
# target AND the image GOVIEW copies — the repo's 160x120 decoder fixture
# at 420 bytes, inside the kernel clipboard's 512 bound), SEL.TXT row 2
# (the file GOEDIT opens: its trailing newline means a primary-selection
# paste into GOTERM's line editor SUBMITS — `goterm: line echo sel-live-ok`
# is the end-to-end proof the bytes reached the shell).
vgate_setup_python_archive tools/gate/spec-support/go-dogfood.pyar setup-04

vgate_run 01 -- \
    --screen '$RUN_DIR/screen-01' \
    --script '$RUN_DIR/script-01a.txt' \
    --script-after 'gotabwm: win focus' \
    --script2 '$RUN_DIR/script-01b.txt' \
    --script2-after 'gosh: prompt' \
    --script3 '$RUN_DIR/script-01c.txt' \
    --script3-after 'dogfood: ok' \
    --script-expect 'rx-dogfood-01-ok' --timeout 300

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
# The DEFAULT seat, chosen by the compiled default and nothing else.
vgate_assert 01 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 01 serial-contains 'gotabwm: registered'
vgate_assert 01 serial-contains 'gotabwm: seat-taken'
# dogfood: seat -- the seat's own announcement, after both returned.
vgate_assert 01 serial-contains 'dogfood: seat'
vgate_assert 01 serial-contains 'text: boot banner presented'
vgate_assert 01 serial-contains 'gotabwm: first-boot workspace'
vgate_assert 01 serial-contains 'gosh: prompt'
vgate_assert 01 serial-absent 'splash: seat present not observed within 3s'

# --- GOSH, HOSTED as a GOTABWM tab (not Zig TABWM) --------------------------
vgate_assert 01 serial-contains 'gosh: ready'
vgate_assert 01 serial-contains 'gotabwm: rpc declare id='
vgate_assert 01 serial-contains 'gosh: declare accepted'
vgate_assert 01 serial-contains 'dogfood: gosh'
vgate_assert 01 serial-contains 'gotabwm: tab open id='
vgate_assert 01 serial-contains 'gotabwm: host focus id='
vgate_assert 01 serial-contains 'gotabwm: host view id='

# --- NOTE, the same seat, the same strip -----------------------------------
vgate_assert 01 serial-contains 'exec: loaded NOTE.ELF'
vgate_assert 01 serial-contains 'note: tab-aware (full-viewport)'
vgate_assert 01 serial-contains 'dogfood: note'

# --- the slice's own close, then the run's end marker ----------------------
vgate_assert 01 serial-contains 'gotabwm: host done'
vgate_assert 01 serial-contains 'dogfood: ok'
vgate_assert 01 serial-contains 'rx-dogfood-01-ok'
# THE central property of this gate, and the one no app marker can carry: TWO
# tabs opened on the one strip. Read `gotabwm: tab open id=` (printed only when
# tabs.OpenTab returned true) at least twice -- the idiom go-wm-tabs.spec uses
# (lines 185/446). Without it, a regression to one hosted app per boot would
# pass every assert above: one OpenTab sets the dogfoodHosted latch `dogfood:
# ok` hangs on, and each app's own marker fires off the ack alone.
vgate_assert 01 serial-count 'gotabwm: tab open id=' 2
# The Zig fallback seat's autostart line is what this rules out at runtime (the
# line-start check in the python block covers its own marker). It guards the
# compiled `wm_default` constant rather than the seat's behaviour, so read it as
# "the default was compiled in", not as "the fallback engine ran".
# NOT `serial-absent 'tabwm: registered'`: that is a SUBSTRING match (grep -F)
# and `gotabwm: registered` contains it, so the assert could never pass.
vgate_assert 01 serial-absent 'wm: autostart tabwm'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'

# The order, at LINE START (a staged line that merely contains a marker cannot
# satisfy it -- the same reason go-sh.spec anchors its typed markers). The
# second half of the beat must be ABSENT from this boot: without that, a run
# that printed every marker off one app could pass as an ordered beat.
vgate_assert 01 python-archive tools/gate/spec-support/go-dogfood.pyar assert-01-python-01

# M76d: the splash success path is intentionally silent. Pin the complete
# observable startup chain by line index, including the banner being presented
# while the splash holds scanout and the first-boot shell's prompt after the
# seat registers. The absent timeout above distinguishes the silent seat bind
# from live-roadpops' bounded no-seat fallback.
vgate_assert 01 python-archive tools/gate/spec-support/go-dogfood.pyar assert-01-python-02

# D1, re-checked between the boots (the staging guard only saw the pre-run
# share). Boot 01 must not have left a `wm` row behind: the moment it does, boot
# 02 tests the SETTING while every assert it makes still passes.
vgate_assert 01 python-archive tools/gate/spec-support/go-dogfood.pyar assert-01-python-03

# Boot 02 keeps the strip clean of boot 01's apps. M120b (#2559): a restored
# session is LIVE now — the seat re-execs every backed row — so boot 01's
# [Sh, notes.txt] file would spawn a real NOTE.ELF in the calc/browser boot,
# and its `dogfood: note` is asserted ABSENT below. A count=0 v2 file reads
# as restored (no first-boot starter, no `dogfood: gosh` either) with
# nothing to re-exec. The fix was a delete before M120b, when restored rows
# stayed dead placeholders; an empty file is the same intent one step over.
vgate_assert 01 python-archive tools/gate/spec-support/go-dogfood.pyar assert-01-python-04

# M123e (#2579): no serial-only refusals in this boot -- every `rc=-<n>` /
# `refuse[d]` line pairs with a UI-surface marker (rules in refusal-pair.py).
vgate_assert 01 python-archive tools/gate/spec-support/go-dogfood.pyar assert-01-python-05

# --- boot 02: the calculator and the browser on the same default seat -------
# Same share, same compiled default. D1 says the seat is the COMPILED default
# and not a setting, and boot 02 is the boot where that could silently stop
# being true: if anything ever began persisting a `wm` row, boot 01 would write
# it, boot 02 would boot from the setting, and every assert in this run would
# still pass. So the share is re-checked BETWEEN the two boots rather than
# trusting the staging guard, which only ever saw the pre-run share.
vgate_file script-02a.txt <<'EOF'
set GOMAXPROCS=1
exec GOCALC.ELF
EOF

vgate_file script-02b.txt <<'EOF'
exec WEB.ELF /host/DOGFOOD.HTML
EOF

vgate_file script-02c.txt <<'EOF'
echo rx-dogfood-02-ok
EOF

vgate_run 02 -- \
    --screen '$RUN_DIR/screen-02' \
    --script '$RUN_DIR/script-02a.txt' \
    --script-after 'dogfood: seat' \
    --script2 '$RUN_DIR/script-02b.txt' \
    --script2-after 'dogfood: calc' \
    --script3 '$RUN_DIR/script-02c.txt' \
    --script3-after 'dogfood: ok' \
    --script-expect 'rx-dogfood-02-ok' --timeout 300

vgate_assert 02 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 02 serial-contains 'gotabwm: registered'
vgate_assert 02 serial-contains 'dogfood: seat'

# --- GOCALC, hosted ---------------------------------------------------------
vgate_assert 02 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 02 serial-contains 'gotabwm: rpc declare id='
vgate_assert 02 serial-contains 'gocalc: declare accepted'
vgate_assert 02 serial-contains 'dogfood: calc'

# --- WEB shows a page, on the seat's own strip ------------------------------
vgate_assert 02 serial-contains 'exec: loaded WEB.ELF'
vgate_assert 02 serial-contains 'web: url /host/DOGFOOD.HTML'
vgate_assert 02 serial-contains 'web: parse nodes='
vgate_assert 02 serial-contains 'web: layout blocks='
vgate_assert 02 serial-contains 'web: paint items='
vgate_assert 02 serial-contains 'dogfood: page'
vgate_assert 02 serial-contains 'web: ready'
# The attach (kind 5) the browser sends, acknowledged by the seat: the page is
# on the strip -- the only arrangement in which the seat stops blanking over it.
vgate_assert 02 serial-contains 'gotabwm: rpc attach id='
vgate_assert 02 serial-contains 'gotabwm: tab open id='

vgate_assert 02 serial-contains 'gotabwm: host done'
vgate_assert 02 serial-contains 'dogfood: ok'
vgate_assert 02 serial-contains 'rx-dogfood-02-ok'
# Two tabs again -- the calculator's declare and the browser's attach. See boot
# 01 for why this count, and not the app markers, is the hosting proof.
vgate_assert 02 serial-count 'gotabwm: tab open id=' 2
# See boot 01: `tabwm: registered` is a substring of `gotabwm: registered`.
vgate_assert 02 serial-absent 'wm: autostart tabwm'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'

vgate_assert 02 python-archive tools/gate/spec-support/go-dogfood.pyar assert-02-python-01

# Same neutralization for boot 03 (M120b #2559): boot 02's [Calc, web] file
# would otherwise re-exec a real GOCALC.ELF into the GOSH pixel boot — an
# extra hosted tab the scanout assert was never written around. Empty file,
# same suppression.
vgate_assert 02 python-archive tools/gate/spec-support/go-dogfood.pyar assert-02-python-02

# M123e (#2579): no serial-only refusals in this boot -- every `rc=-<n>` /
# `refuse[d]` line pairs with a UI-surface marker (rules in refusal-pair.py).
vgate_assert 02 python-archive tools/gate/spec-support/go-dogfood.pyar assert-02-python-03

# --- boot 03: the shell tab's PIXELS on the default seat (M69g, #1558) ------
# Same compiled default seat, same share, GOSH alone. The capture is released
# by a MONITOR echo 4 s after `gosh: prompt` (the M69b recipe: the prompt is
# written to the tty, and the compositor paints it on the next composite), so
# the frame holds a settled tab rather than the boot frame.
#
# What the marker asserts is the geometry, not just "it ran": GOSH declares
# full-viewport, so its window is the whole scanout, and the kernel draws a
# window-bound terminal's grid starting at its title-band height (16 device
# rows). The shell's fresh prompt is therefore the ONLY text on the first
# grid line, at device y 16..31 (M73l #1661: cell_h=16 — was 16..23 at
# 8px cells). Before the #1558 fix GOTABWM's own 96x64
# client-death probe window (8,8,96,64) painted its chrome over that band and
# the region held no terminal-green pixels at all (measured: 55, all of it
# anti-aliasing from the probe's own white title text); with the fix it holds
# the prompt (measured: 578 across repeats).
vgate_file script-03a.txt <<'EOF'
set GOMAXPROCS=1
exec GOSH.ELF
EOF

vgate_file script-03b.txt <<'EOF'
echo shot-gosh-pixels
EOF

vgate_file script-03c.txt <<'EOF'
echo rx-dogfood-03-ok
EOF

vgate_run 03 -- \
    --screen '$RUN_DIR/screen-03' \
    --screenshot-after 'shot-gosh-pixels' \
    --script '$RUN_DIR/script-03a.txt' \
    --script-after 'dogfood: seat' \
    --script2 '$RUN_DIR/script-03b.txt' \
    --script2-after 'gosh: prompt' --script2-delay 4 \
    --script3 '$RUN_DIR/script-03c.txt' \
    --script3-after 'shot-gosh-pixels' \
    --script-expect 'rx-dogfood-03-ok' --timeout 300

vgate_assert 03 serial-contains 'dogfood: seat'
vgate_assert 03 serial-contains 'gotabwm: tab open id='
vgate_assert 03 serial-contains 'gosh: prompt'
vgate_assert 03 serial-contains 'rx-dogfood-03-ok'
vgate_assert 03 serial-absent 'wm: autostart tabwm'
vgate_assert 03 serial-absent '[EXC] parking:'

# THE pixel assert. Scale the capture (the window capture is 2x the 1280x720
# scanout) instead of pinning counts to one backing scale, and count only
# GREEN-dominant pixels: the probe window's chrome that used to occupy this
# band is white-on-grey, so a chrome-green tint cannot pass this by accident.
vgate_assert 03 snapshot-archive 'screen-03-after' tools/gate/spec-support/go-dogfood.pyar assert-03-snapshot-01

# Between-run cleanup for boot 04, on THIS tag's asserts: boots 01-03 share
# one RUN_DIR, and the seat's close writes SESSION.TABS (writeSession,
# once-only save-on-exit -- observed: boot 01 `session write n=2`). Under
# M120b (#2559) a restored row is RE-EXEC'd on the next boot — a live app
# boot 04 never asked for — so the tag-02 cleanup above already leaves boot
# 03 an EMPTY v2 file (no `session load` marker prints for count=0), and
# this delete keeps boot 04's Enter-summon on an empty strip. The setup
# hooks all run before boot 01 (vgate.sh's setup loop), so the delete has
# to live HERE: the run/assert loop evaluates tag-03 asserts after run 03
# and before run 04 (vgate.sh tag filter). The harness itself uses this
# between-run slot for WINDOWS.SAV (`rm -f "$SHARE/WINDOWS.SAV"` before
# each run); this is the boot-04-specific instance of that pattern.
vgate_assert 03 python-archive tools/gate/spec-support/go-dogfood.pyar assert-03-python-01

# M123e (#2579): no serial-only refusals in this boot -- every `rc=-<n>` /
# `refuse[d]` line pairs with a UI-surface marker (rules in refusal-pair.py).
vgate_assert 03 python-archive tools/gate/spec-support/go-dogfood.pyar assert-03-python-02

# --- boot 04: THE M73 ACCEPTANCE (M73z, #1638) ------------------------------
# One boot, the default seat, the user's actual sequence. Every phase chains
# off a guest-printed marker:
#   user-el0 reaped -> script-04a: GOMAXPROCS + exec NOTE.ELF + the stage
#                     marker. NOTE is the seat's wake-up call: its USER
#                     window (owner>1) creates render demand, so the kernel
#                     starts the composite-tick cadence and the seat reaches
#                     `gotabwm: present` (observed run 1: a boot with no
#                     user window ever — the kernel demo id2 is owner=1 —
#                     sits at tick=0/present=0 forever and no input phase
#                     can be trusted to land). NOTE declares as the rail's
#                     ONLY tab (boot 03's tag-03 assert above deletes
#                     SESSION.TABS between runs: restored ids are
#                     placeholders that are not kernel windows, so
#                     closeHosted would fail on them and the strip could
#                     never empty), arming the seat's own 16-tick hostTicks
#                     choreography: with n==1 it counts down, then
#                     closeHosted closes NOTE's real id and prints
#                     `gotabwm: host close id=` + `gotabwm: tab close id=`
#                     (tabs.go / interop.go). Only then is the strip empty
#                     for the Enter-summon below. `exec` returns to the prompt
#                     (go-wm-hid run 03: `virelai>` prints right after its
#                     `exec GOTABWM.ELF`), so the shell idle loop — which
#                     is what pumps the queue-3 completions into
#                     input.decode_keyboard_report (main.zig claim 9588) —
#                     is live again before any key is injected.
#   gotabwm: tab close id= -> --input-string Enter + `term` + Enter:
#                     Enter-summons the launcher (tabs.Count()==0, hid.go's
#                     M71e path), filters to the DOCKED Terminal entry
#                     (apps.txt:8) and execs it — the same handleWmKey
#                     handlers go-wm-hid proves live via chords after
#                     `gotabwm: present` (go-wm-hid.spec input-chords-after,
#                     green 4/4 in this worktree); string and chords are the
#                     same EvWmKey fan at the kernel. GOTERM reuses NOTE's
#                     freed slot (driving_award scans first-free ids), so
#                     with GOTERM holding it, charmhello opens as id=4
#   goterm: prompt  -> --pointer-virtio drag over the staged rows: STARTUP.SH
#                     ran its rows silently before this first prompt (M49
#                     SD5 kernel selection -> `dui: term sel end`). The
#                     window IS fullscreen: the serial pins BOTH
#                     `open: id=3 rect=64,48 640x400` (the exec) and then
#                     `gotabwm: host view id=3` — the seat's declare
#                     handler proposes the content viewport and
#                     SetWindowRect(0,22,1280,670) returned 0 (interop.go;
#                     asserted in the chain below from after launcher
#                     open, so it is GOTERM's proposal, not NOTE's). That
#                     is the same shape (e) already probes, and
#                     live-term-depth run 02 proved the client origin
#                     empirically (a 64,48-based drag landed row4/col8);
#                     this run's `dui` dump is the authority: `dui[6]:
#                     user rect=0,22,1280,670 owner=3` — origin 0,22.
#                     title_bar_h=16 (wnd_core.zig), cell 8x16
#                     (font_metrics): content top = 16, so the five
#                     staged rows occupy y16..95 and prompt row 5
#                     y96..111.
#                     press (4,50)=row0col0 — y50 clears BOTH the title
#                     band (y0..15) and the seat's 22px rail band
#                     (RailHeight=22, tabs.go) — release (636,106) =
#                     row4col79 selects lines 0..4 = 274 B > 256 and
#                     stops above the prompt row so no PS1 text joins
#                     the selection. Geometry was NEVER the blocker:
#                     observed serial-04 had the press forwarded
#                     (`gotabwm: ptr` x7) with zero sel markers because
#                     CHARMHELLO's fullscreen face sat TOPMOST and its
#                     M73i mouse capture (?1000/?1006) makes
#                     mouseOwnsAt true there — mouse reports, never
#                     selection (`tty: paste 0 bytes`). The pointer
#                     phase is therefore gated on `charmhello: ready`
#                     and opens with the rail click, which RAISES
#                     GOTERM above charmhello before the press.
#                     script3
#                     fires on this same marker: `exec CHARMHELLO.ELF`
#                     lands n==2 BEFORE the seat's 16-tick countdown
#                     would close GOTERM (observed r7: `host close id=3`
#                     between ptr 3 and 4 — the chords then found no
#                     focused terminal, so no copy and no paste).
#   dui: term sel end -> --input-chords ctrl-shift-c, ctrl-shift-v,
#                     return, alt-tab — then --input-key 15 (`r`),
#                     anchored on alt-tab's marker (see below). The
#                     first three fire with
#                     focus=3 (the pointer phase's rail click — see
#                     (b) — pulled focus off charmhello, whose declare
#                     steals it): applyRailClick -> focusHosted ->
#                     WmctlTaskbarClick refocuses AND RAISES GOTERM
#                     (id=3, marker `gotabwm: rail-click id=3`);
#                     focus changes never clear the kernel selection
#                     (sel_* clears only on reset/alt/resize/search,
#                     terminal.zig:539/724/1164/1379/1502), so the
#                     copy chord lands in the focused-terminal block,
#                     not seat-gated
#                     (input.zig:576/583), so they copy the >256 B
#                     selection off the terminal and paste it through GOTERM's
#                     bound tty (M154a/#2926: the editor requests DECSET
#                     2004 around every line read, so the paste lands
#                     bracketed \e[200~..\e[201~ and the chord's return
#                     submits the whole block ONCE — input.zig:583,
#                     live-term-depth.spec) — M73e's exact chain.
#                     WAS BLOCKED under the seat (finding on #1629, seam
#                     #1688): selection began only inside pointer_tick
#                     AFTER the wm_owns_input return, and handleWmPointer
#                     forwarded no content pointer events — observed r6:
#                     gotabwm: ptr x4, zero sel markers. The seam landed
#                     in PR #1694 (wm_content_pointer + the seat's content
#                     forward, slot-65 cmd 15): the drag relays into
#                     content_pointer_pass, proven green by
#                     live-term-depth run 02 (sel begin/end + copy 259 B
#                     through the forward). The first pasted row runs `clear` (the
#                     clear+redraw burst, (c)), the next re-prints the rune
#                     row at row 0 ((e)'s pixels). One more chord
#                     follows the return: alt-tab — under a LIVE seat
#                     input.zig only sets alt_tab_pending when
#                     !wm_owns_input, so this is the SEAT's own
#                     applyAltTab; the strip is {3,4}, next-from-3 = 4,
#                     marker `gotabwm: alt-tab id=4` (serial-04's
#                     `dui: alt-tab` was the SHIM, after maxTicks 48
#                     had already killed the seat and its committed
#                     charmhello received `tty: paste 277 bytes`) —
#                     which lands focus on charmhello. `r` is deliberately
#                     NOT the list's fifth chord: the seat drains WM_KEY
#                     ONE event per composite tick (observed serial-04 fan
#                     prints lagging HID receipt: copy 1729/1772, paste
#                     1747/1833, alt 1943, r 2002), so an in-list `r`
#                     0.25 s behind alt-tab hits the kernel while focus is
#                     still 3 and lands in GOSH's line editor — silent,
#                     no marker anywhere. --input-key 15 instead waits on
#                     alt-tab's OWN marker (printed only after
#                     focusHosted(4) -> WmctlTaskbarClick set focus=4),
#                     so the delivered keydown -> charmhello's key
#                     handler -> vi.WinResize(512,384) -> the M73j size
#                     marker (d).
#   charmhello: size 64x23 -> script-04b (2 s delay: the resize's
#                     size+repaint print back-to-back, and 2 s keeps
#                     the paste burst definitively behind it): the
#                     monitor `tty` line (0/0 — the card's (c)), the
#                     `dui` registry dump (geometry evidence), then
#                     `dui lower 4` so (e)'s capture reads GOTERM's
#                     row 0, not charmhello's resized face.
#                     (script3 already fired at prompt:
#                     its n==2 declare freezes the countdown that closed
#                     GOTERM mid-drag in r7 and arms the two-tab
#                     choreography's hidChordHold=32 grace window —
#                     raised 20 -> 32 for M73z so the first destructive
#                     step (n==2 + hold + 7 steps ~ tick 68) lands past
#                     this chain's expect; maxTicks likewise 48 -> 90 in
#                     seat.go.)
#   dui lower: lowered=4 -> script-04b's last line dropped charmhello
#                     behind GOTERM (its 512x384 face would cover the
#                     rune row), strictly after size+repaint (script2
#                     gates on that size marker) — so the harness
#                     captures the scanout HERE; this last marker is
#                     the run's expect and the screenshot barrier.
#
# STARTUP.SH is GENERATED into the share by the hook below (the serial line
# cap is 256 B — observed run 1: `error: input refused: line longer than 256
# bytes` — so a >256 B selection can never be staged through the console;
# the share file is bounded 2048 B/file by the startup contract instead).
# Its rows are DOUBLE-echoed so the screen shows runnable commands, and the
# selected rows together exceed 256 B (the M73e unit: live-term-depth's
# 259 B came from 20 screen rows the same way — a single on-screen row caps
# at ~240 B with the kernel's glyph widths).
vgate_file STARTUP.SH <<'EOF'
echo echo aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
echo clear
echo echo ┌─┐你 ppppppppppppppppppppppppppppppppppppppppppppppppppppppp
echo echo bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
echo echo cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc
EOF

# The hook computes the SELECTION host-side (the double-echo rows are what
# lands on screen) and refuses to stage anything the old queue could hold.
vgate_setup_python_archive tools/gate/spec-support/go-dogfood.pyar setup-05

vgate_file script-04a.txt <<'EOF'
set GOMAXPROCS=1
exec NOTE.ELF
echo m73z-stage1
EOF

# script-04b fires 2 s after `charmhello: size 64x23` (the `r`
# resize, M73j's owner seam): tty counters read after the
# clear+redraw burst (c), the registry dump (geometry evidence), then
# the lower for (e) — last, so the capture happens after it.
vgate_file script-04b.txt <<'EOF'
tty
dui
dui lower 4
EOF

# script-04c fires at `goterm: prompt`: CHARMHELLO must be ON the strip
# before the 16-tick single-tab countdown closes GOTERM (observed r7:
# `host close id=3` mid-drag). Its declare makes n==2 — the countdown
# only runs at n==1 — and arms the two-tab choreography whose
# hidChordHold=32 (raised from 20 for M73z) gives the chain grace past
# its expect: first destructive step = n==2 + hold + 7 steps ~ tick 68,
# with maxTicks 90 (seat.go) bounding the boot above both.
vgate_file script-04c.txt <<'EOF'
exec CHARMHELLO.ELF
EOF

vgate_run 04 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-04' \
    --screenshot-after 'dui lower: lowered=4' \
    --script '$RUN_DIR/script-04a.txt' \
    --script-after 'user-el0 reaped' \
    --input-string $'\nterm\n' \
    --input-string-after 'gotabwm: tab close id=' \
    --pointer-virtio '100,11,c;4,50,d;636,106;636,106,u' \
    --pointer-virtio-after 'charmhello: ready' \
    --input-chords 'ctrl-shift-c,ctrl-shift-v,return,alt-tab' \
    --input-chords-after 'dui: term sel end' \
    --input-key 15 \
    --input-key-after 'gotabwm: alt-tab id=4' \
    --script2 '$RUN_DIR/script-04b.txt' \
    --script2-after 'charmhello: size 64x23' --script2-delay 2 \
    --script3 '$RUN_DIR/script-04c.txt' \
    --script3-after 'goterm: prompt' \
    --script-expect 'dui lower: lowered=4' --timeout 300

vgate_assert 04 share-contains APPS.TXT 'GOCALC.ELF | 64-bit Calc | c | dock=true'
vgate_assert 04 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 04 serial-contains 'dogfood: seat'

# --- M82a (#1768): the manifest the launcher read, and what it read --------
# The share's APPS.TXT is the versioned schema, byte for byte: the four v1
# positional fields first, then the v2 tail. GOCALC's own row above is
# deliberately still v1 (four fields, no `v=`) — a row that declares no
# trailing field must be able to stay one, and this is that pin (GOTERM
# gained `v=2 | selection=primary` in M124e, ending its turn as the v1
# pin). NOTE's row is the v2 shape.
vgate_assert 04 share-contains APPS.TXT 'NOTE.ELF | Text Editor | n | dock=true | v=2 | opens=text'
vgate_assert 04 share-contains APPS.TXT 'WEB.ELF | Web | w | dock=true | v=2 | caps=file,window,net | opens=http,https'
# The seat's own decode receipt, printed by the launcher as it parses
# (apps.go SummarizeApps): every row of the share's manifest, the highest
# row version the file declares, this build's schema, and how many rows
# spoke each trailing key. A parser that skipped the tail would still print
# `launcher open n=` and would report v=0 here. The row count is derived
# from the staged APPS.TXT, not a literal -- a literal went stale the day
# image/apps.txt gained a row (observed: n=15 pinned while the file held 20).
vgate_assert 04 python-archive tools/gate/spec-support/go-dogfood.pyar assert-04-python-01

# --- (a) the docked Terminal entry opens through the launcher ---------------
# The seat's own 16-tick choreography emptied the strip first; without it
# Enter lands in the focused app's tty instead of summoning.
vgate_assert 04 serial-contains 'gotabwm: tab close id='
vgate_assert 04 serial-contains 'launcher open n='
# n=2, not n=1: M191b extended the palette's synthetic "Search files for
# '<q>'" hand-off row to the launcher's own face, so a non-empty filter
# counts the one app hit (GOTERM) plus that ranked-last sentinel row.
# The exec pin below still singles GOTERM out.
vgate_assert 04 serial-contains 'launcher filter q=term n=2'
vgate_assert 04 serial-contains 'launcher exec GOTERM.ELF'
# `exec: loaded GOTERM.ELF` is deliberately not asserted: that line is
# the SHELL exec builtin's (script-04a's NOTE prints it) and the launcher
# execs directly — GOTERM's own open/ready/prompt markers carry the load
# proof below. Observed r7: the line is absent on exactly this path.
vgate_assert 04 serial-contains 'goterm: open id='
vgate_assert 04 serial-contains 'goterm: attached'
vgate_assert 04 serial-contains 'goterm: ready'
vgate_assert 04 serial-contains 'goterm: prompt'

# --- (b) the staged rows selected, copied, pasted, and ran ------------------
# begin+end: both markers of the FORWARDED selection (#1688) — end alone
# could not distinguish a forward from a stray release.
vgate_assert 04 serial-contains 'dui: term sel begin'
vgate_assert 04 serial-contains 'dui: term sel end'
# the pointer phase's FIRST step (right after `charmhello: ready`) is a
# rail click: it pulls focus off charmhello (whose declare steals it)
# AND raises GOTERM above charmhello's fullscreen face — without the
# raise, terminalHitAt resolves the press to charmhello and M73i's
# ?1000 capture reports it instead of selecting (observed serial-04:
# press forwarded, zero sel markers, `tty: paste 0 bytes`). id=3 is
# GOTERM's reused slot.
vgate_assert 04 serial-contains 'gotabwm: rail-click id=3'
# the SEAT's alt-tab flipped focus 3 -> 4 (under a live seat
# input.zig never sets alt_tab_pending: serial-04's `dui:
# alt-tab` was the shim, post-seat-death). Strip = {3,4}: next = 4.
# --input-key 15 waits on THIS marker, so `r`'s kernel delivery
# sees focus=4 — the drain-race fix above.
vgate_assert 04 serial-contains 'gotabwm: alt-tab id=4'
vgate_assert 04 serial-contains 'tty: paste '
# startup lines run silently (no marker), so this submit can only have
# come from the PASTE — M154a's one-submit wrap: the marker's head is the
# first staged row, and the (b) block below proves every row rides inside
# the SAME marker.
vgate_assert 04 serial-contains 'goterm: line echo aaa'
vgate_assert 04 serial-contains 'goterm: done status=0'

# --- (d) the resize seam: new cells + repaint -------------------------------
# M73j's owner seam (`r` via --input-key -> vi.WinResize(512,384)):
# baseline is
# the seat's host-view fullscreen grid, post is the self-resized grid.
# `dui kresize` is deliberately NOT used: it moves the rect without
# notifying the owner (no WIN_RESIZE — observed serial-04), so no size
# marker can ever follow it.
vgate_assert 04 serial-contains 'exec: loaded CHARMHELLO.ELF'
vgate_assert 04 serial-contains 'charmhello: open id='
vgate_assert 04 serial-contains 'charmhello: ready'
vgate_assert 04 serial-contains 'charmhello: size 80x40'
vgate_assert 04 serial-contains 'charmhello: size 64x23'
vgate_assert 04 serial-contains 'dui lower: lowered=4'
vgate_assert 04 serial-contains 'charmhello: repainted'
vgate_assert 04 serial-absent 'keyboard resize failed'

# Two tabs on the one strip: the docked Terminal and charmhello (the hosting
# count idiom boot 01 uses; without it one hosted app could pass every marker
# above).
vgate_assert 04 serial-count 'gotabwm: tab open id=' 2
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'

# THE acceptance chain, in order, with the three cross-card pins:
#  (b) the paste carries >256 B INCLUDING row2's 12 rune bytes (floor
#      270: the serial console cannot emit wide glyphs at all —
#      observed serial-04: ZERO occurrences of the box rune in the
#      whole log — so the glyph proof is (e)'s pixels, not a
#      line-echo marker). M154a (#2926) repins the submit contract:
#      DECSET 2004 is on by default, so the region stages as ONE pending
#      edit and the chord's return submits it once — exactly ONE
#      `goterm: line` after the paste marker, holding every staged row
#      (startup lines are silent, so that marker can only be the paste);
#  (c) the tty line reads out_dropped=0 in_dropped=0 AFTER the burst
#      (M73f-1's polarity plus M73f-2's line plus a repaint that happened);
#  (d) charmhello's post-resize size marker is EXACTLY its M73j-pinned
#      grid for a 512x384 rect (512/8 = 64 cols, (384-16)/16 = 23 rows
#      — main_test.go pins the formula) after the 80x44 baseline, and
#      the repaint marker follows it.
vgate_assert 04 python-archive tools/gate/spec-support/go-dogfood.pyar assert-04-python-02

# --- (e) THE pixel proof: the pasted line's cells at the END of the run ------
# The pasted `clear` wiped the screen and the pasted rune row re-printed at
# row 0. Charmhello full-screen-declares like every rail app (boot 03's
# passing green pin at y17..29 is the z-order evidence: a focused
# fullscreen declare sits on top of the id2 demo window), so script2's
# `dui lower 4` — z-order only — drops it BEHIND GOTERM; script2 runs ON
# `charmhello: size 64x23` (the `r` resize, which prints size+repaint
# first), so `dui lower: lowered=4` is strictly AFTER both — the
# screenshot/expect barrier. Charmhello also repaints on its host-view
# resize at startup, so `repainted` alone (or a startup size marker)
# would end the run before the paste.
# GOTERM declares full-viewport (kind 8) and the kernel draws a window
# terminal's grid from its 16-row title band, so the row's first 80 cells
# sit at device y16..31, x from 0 (the geometry boot 03's prompt pin
# proved for the same seat shape). The row is
#   [box \u250c\u2500\u2510 cells 0..2][wide \u4f60 cells 3..4][space cell 5][p... cell 6+]
# so: ink in the box span, ink across BOTH cells of the wide rune's pair, a
# BLANK cell where the wide rune's continuation must leave off, ink resuming
# at the exact next cell boundary, and NOTHING at or past col 79 (x>=640) —
# the alignment that fails if the wide rune ever consumed 1 cell (the gap
# would land at [32..40) and p's would start at x40, tripping the blank-cell
# and the past-wall pins at once). script3's `dui` dump records every window
# rect as geometry evidence; if another window ever covered this band the
# pins would fail rather than pass on someone else's pixels.
vgate_assert 04 snapshot-archive 'screen-04-after' tools/gate/spec-support/go-dogfood.pyar assert-04-snapshot-01

# ---------------------------------------------------------------------------
# M123e (#2579): no serial-only refusals in this boot -- every `rc=-<n>` /
# `refuse[d]` line pairs with a UI-surface marker (rules in refusal-pair.py).
vgate_assert 04 python-archive tools/gate/spec-support/go-dogfood.pyar assert-04-python-03

# M82d2 (#1785): the notifications center's policy, on the LIVE default seat
# ---------------------------------------------------------------------------
# Boots 01-04 run the seat in DEMO mode (the seeded GOTABWM.DEMO): a bounded
# choreography that auto-closes a lone tab after 16 ticks, far shorter than the
# away-from-keyboard sequence below needs. The policy under test is the
# product's, so these two boots run the seat as a user does -- LIVE, no run
# budget, no auto-close -- by removing the trigger BETWEEN boots 04 and 05.
# That is the same between-run slot boot 03's tag-03 assert uses for
# SESSION.TABS (see above), and the SESSION.TABS goes here too: boot 04's close
# left a session the next boot would re-exec live (M120b), and boot 05 wants
# the first-boot workspace branch (a real GOSH tab), not spawned ghosts.
vgate_assert 04 python-archive tools/gate/spec-support/go-dogfood.pyar assert-04-python-04

# --- boot 05: notify -> do-not-disturb ON -> notify HELD -> history holds both
# Every stage is caused by a marker the guest printed, never by a delay:
#
#   gotabwm: win focus     script a: `dui focus 0` hands focus away from the
#                          seat's startup probe (boot 01's own first phase).
#   gosh: prompt           script b: GOFILES on the second slot, at the fixture
#                          tree, under `set GOMAXPROCS=1` like every app in boots
#                          01-04. The starter GOSH is tab one.
#   gofiles: ready         --input-string `jjckk\np`: down, down (SOURCE.TXT),
#                          c (copy), up, up (DIR1), Enter (cd DIR1), p (paste)
#                          -> the copy completes -> the app raises a toast.
#                          Printable bytes only (j/k), never arrows: an arrow's
#                          three-byte CSI is not delivered atomically over this
#                          transport (go-wm-seat run 06 measured it).
#   notify paint id=       --pointer-virtio: press the clock panel (the
#                          center's affordance) -> the center OPENS; then press
#                          its header's do-not-disturb control at (770, 195)
#                          = the middle of notifyCenterDNDRect(1280,720) =
#                          (682, 180, 176, 30). Anchored on the PAINT marker so
#                          the toast is provably on the scanout first.
#   notify dnd=on via=seat --input-chords `h,j,l,p`: up to /host/NOTIFY, down
#                          to DIR2, open it, paste -> the SECOND completed copy
#                          raises a SECOND notice. It arrives with DND ON.
#   history write n=2      script c: the tick after the held notice published
#                          the history with both entries. The run then KILLS
#                          the seat (go-wm-seat run 05's ending: a live seat
#                          has no budget), so boot 06 restarts from a seat
#                          that did not get a clean-exit flush -- the file must
#                          already be whole, which is the crash-safe claim.
#
# The chords' letters ride the same virtio keyboard as the string; only the
# anchors differ.
vgate_file script-05a.txt <<'EOF'
dui focus 0
EOF

vgate_file script-05b.txt <<'EOF'
set GOMAXPROCS=1
exec GOFILES.ELF /host/NOTIFY
EOF

vgate_file script-05c.txt <<'EOF'
kill GOTABWM.ELF
echo rx-dogfood-05-ok
EOF

vgate_run 05 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-05' \
    --script '$RUN_DIR/script-05a.txt' \
    --script-after 'gotabwm: win focus' \
    --script2 '$RUN_DIR/script-05b.txt' \
    --script2-after 'gosh: prompt' \
    --input-string $'jjckk\np' \
    --input-string-after 'gofiles: ready' \
    --pointer-virtio '1198,702,d;1198,702,u;770,195,d;770,195,u' \
    --pointer-virtio-after 'gotabwm: notify paint id=' \
    --input-chords 'h,j,l,p' \
    --input-chords-after 'gotabwm: notify dnd=on via=seat' \
    --script3 '$RUN_DIR/script-05c.txt' \
    --script3-after 'gotabwm: notify history write n=2' \
    --script-expect 'rx-dogfood-05-ok' --timeout 420

# The LIVE default seat: the demo trigger is gone and nothing named a seat.
vgate_assert 05 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 05 serial-contains 'gotabwm: mode live'
vgate_assert 05 serial-absent 'gotabwm: mode demo'
vgate_assert 05 serial-contains 'gotabwm: first-boot workspace'
vgate_assert 05 serial-contains 'gosh: prompt'
vgate_assert 05 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 05 serial-contains 'gofiles: declare accepted'
# The sender's half: both copies completed, and the notice sent under DND was
# ACKED (`notify sent`): the seat still answers, so the app cannot tell the
# user is away. The python below pins that ack to the second notice; the first
# notice's ack is not asserted here, because the seat is starved for ~10 s
# right after the first paste (three Go runtimes on two CPUs: no `gotabwm: tick`
# between the paste and the seat's answer, observed on both runs of this
# boot), so GOFILES's 8-tick ack wait can expire and print `notify refused`
# for a notice the seat then queues and paints. The seat's own `notify id=` /
# `notify paint id=` lines are what prove that first notice was accepted.
vgate_assert 05 serial-contains 'gofiles: cd /host/NOTIFY/DIR1'
vgate_assert 05 serial-contains 'gofiles: cd /host/NOTIFY/DIR2'
vgate_assert 05 serial-count 'gofiles: pasted SOURCE.TXT' 2
vgate_assert 05 serial-contains 'gofiles: notify sent copied SOURCE.TXT'
# The seat's half.
vgate_assert 05 serial-contains 'gotabwm: notify id='
vgate_assert 05 serial-contains 'gotabwm: notify paint id='
vgate_assert 05 serial-contains 'gotabwm: notify center open'
vgate_assert 05 serial-contains 'gotabwm: notify dnd=on via=seat persisted=1'
vgate_assert 05 serial-contains 'gotabwm: notify held id='
vgate_assert 05 serial-contains 'gotabwm: notify history write n=1'
vgate_assert 05 serial-contains 'gotabwm: notify history write n=2'
vgate_assert 05 serial-absent 'gotabwm: notify history write fail'
vgate_assert 05 serial-absent 'gotabwm: notify history bad'
# The toggle is the SEAT's, persisted through the settings file...
vgate_assert 05 share-contains SETTINGS.TXT 'notify_dnd=on'
# ...and it is not a `wm` override: the default seat is still the compiled one.
vgate_assert 05 serial-absent 'wm: autostart tabwm'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'
vgate_assert 05 serial-contains 'rx-dogfood-05-ok'

# The chain as an ORDERING check, and the "not shown" half: exactly ONE toast
# was ever queued and painted (the one before DND), the second notice reached
# the seat AFTER DND was on and was held, and the held line names the same
# sender the toast did.
vgate_assert 05 python-archive tools/gate/spec-support/go-dogfood.pyar assert-05-python-01

# What is on the share, decoded on the HOST by an independent reader of the
# documented layout ("VNH\x01", a count byte, length-framed (source, text)
# records, FNV-1a 32 trailer): a valid two-entry history whose entries are the
# two notices -- the held one included -- and no temp left behind. The bytes
# are also kept for boot 06, which must leave them untouched.
vgate_assert 05 python-archive tools/gate/spec-support/go-dogfood.pyar assert-05-python-02

# M123e (#2579): no serial-only refusals in this boot -- every `rc=-<n>` /
# `refuse[d]` line pairs with a UI-surface marker (rules in refusal-pair.py).
vgate_assert 05 python-archive tools/gate/spec-support/go-dogfood.pyar assert-05-python-03

# --- boot 06: restart -> DND still on, both notices still there ---------------
# A fresh VM on the same share. The seat that left was killed, not asked to
# exit, so everything below survived on the strength of the crash-safe publish.
#
#   gotabwm: win focus     script a: `dui focus 0`, as in every boot here.
#   gotabwm: win gone      --pointer-virtio: press the clock panel -> the center
#                          OPENS with the restored history; the snapshot fires
#                          when it is PRESENTED (`notify center paint`); a later
#                          press on the header control turns DND back OFF, so
#                          the toggle's persistence is proven both directions.
#   dnd=off via=seat       script b: kill the seat, then the run's end marker.
vgate_file script-06a.txt <<'EOF'
dui focus 0
EOF

vgate_file script-06b.txt <<'EOF'
kill GOTABWM.ELF
echo rx-dogfood-06-ok
EOF

vgate_run 06 -- \
    --via-virtio --cvc-snap \
    --screen '$RUN_DIR/screen-06' \
    --snapshot-after 'gotabwm: notify center paint' \
    --snapshot-out '$RUN_DIR/snap-06' \
    --script '$RUN_DIR/script-06a.txt' \
    --script-after 'gotabwm: win focus' \
    --pointer-virtio '1198,702,d;1198,702,u;770,195,d;770,195,u' \
    --pointer-virtio-after 'gotabwm: win gone' \
    --script2 '$RUN_DIR/script-06b.txt' \
    --script2-after 'gotabwm: notify dnd=off via=seat' \
    --script-expect 'rx-dogfood-06-ok' --timeout 420

vgate_assert 06 serial-contains 'gotabwm: mode live'
vgate_assert 06 serial-absent 'gotabwm: mode demo'
# The choice survived the restart: read from the persisted key before the loop.
vgate_assert 06 serial-contains 'gotabwm: notify dnd=on via=boot'
# And so did both notices: restored from the file boot 05 published.
vgate_assert 06 serial-contains 'gotabwm: notify history restore n=2'
vgate_assert 06 serial-absent 'gotabwm: notify history bad'
vgate_assert 06 serial-absent 'gotabwm: notify history healed'
# The center opened on the restored history, and the seat control turned DND
# off again, persisting it.
vgate_assert 06 serial-contains 'gotabwm: notify center open'
vgate_assert 06 serial-contains 'gotabwm: notify center paint'
vgate_assert 06 serial-contains 'gotabwm: notify dnd=off via=seat persisted=1'
vgate_assert 06 share-contains SETTINGS.TXT 'notify_dnd=off'
# Nothing in this boot changed the history, so the file is boot 05's, byte for
# byte (`notify-hist-05.bin` is the copy boot 05's assert took).
vgate_assert 06 share-equals NOTIFY.HIST notify-hist-05.bin
vgate_assert 06 serial-absent 'gotabwm: notify history write'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 serial-absent 'exited status=139'
vgate_assert 06 serial-contains 'rx-dogfood-06-ok'

# Restored BEFORE the first paint: the history load precedes the loop, so its
# line comes before the seat's first tick and first present -- there is no
# frame that showed an empty center which then filled in. DND is read before
# that too, so the first notice this seat ever receives already obeys it.
vgate_assert 06 python-archive tools/gate/spec-support/go-dogfood.pyar assert-06-python-01

# THE pixel proof, from the guest's own composed scanout at the moment the
# reopened center was PRESENTED: the panel holds the two restored entries (their
# text in the InkMuted token on rows 0 and 1, nothing on row 2), their sender
# rendered as closed (the Muted token), and the header's do-not-disturb label in
# the Accent -- the mode is readable at a glance. Geometry is
# notifyCenterRect(1280,720) = (380, 180, 520, 360); row i's source line is at
# y = 180+30+34i+2 and its text at +16; the control is at (682, 180, 176, 30).
# Dark palette: Accent 0x3b82f6, Muted 0x94a3b8, InkMuted 0x8b98a5.
vgate_assert 06 snapshot-archive 'snap-06-*.raw' tools/gate/spec-support/go-dogfood.pyar assert-06-snapshot-01

# Between-run cleanup for boot 07, on THIS tag's asserts: boot 07 wants the
# first-boot workspace branch (a real starter GOSH tab to exec from), so a
# SESSION.TABS left by any earlier seat close must not survive into it --
# the same between-run slot boots 03->04 and 04->05 already use.
vgate_assert 06 python-archive tools/gate/spec-support/go-dogfood.pyar assert-06-python-02

# ---------------------------------------------------------------------------
# M123e (#2579): no serial-only refusals in this boot -- every `rc=-<n>` /
# `refuse[d]` line pairs with a UI-surface marker (rules in refusal-pair.py).
vgate_assert 06 python-archive tools/gate/spec-support/go-dogfood.pyar assert-06-python-03

# M118e (#2483): boot 07 -- GOSOUND's record mode on the default seat
# ---------------------------------------------------------------------------
# `exec GOSOUND.ELF record N out.wav` is the M118e verb: the player becomes a
# recorder, bounded by construction (seconds <= 30, one WriteFileSafe
# publish, the kernel's 64 KiB ring bounding every slot-92 call) with the mic
# meter live in the window while frames land.
#
# This spec runs NO audio device -- no --sound and no --sound-in anywhere on
# the dogfood runner -- so boot 07 pins exactly the two truths the boot can
# prove honestly: the mode EXISTS on the default seat (the verb dispatches,
# the cap report prints) and the device-absent refusal is the named ENXIO
# with no file written -- the same receipt shape GOREC's live-sound-record
# pins on the flag-off side.
#
#   gotabwm: win focus    script a: `dui focus 0`, the phase-1 idiom every
#                         boot here shares.
#   gosh: prompt          script b: the record verb on the starter shell.
#   gosound: rec done     script c: the run's own end marker. `rec done` is
#                         the mode's terminal marker -- it prints on EVERY
#                         path (wrote, refused, stopped), so a refusal can
#                         never stall the run.

vgate_file script-07a.txt <<'EOF'
dui focus 0
EOF

vgate_file script-07b.txt <<'EOF'
set GOMAXPROCS=1
exec GOSOUND.ELF record 1 /host/GOSOUND/dogfood.wav
EOF

vgate_file script-07c.txt <<'EOF'
echo rx-dogfood-07-ok
EOF

vgate_run 07 -- \
    --screen '$RUN_DIR/screen-07' \
    --script '$RUN_DIR/script-07a.txt' \
    --script-after 'gotabwm: win focus' \
    --script2 '$RUN_DIR/script-07b.txt' \
    --script2-after 'gosh: prompt' \
    --script3 '$RUN_DIR/script-07c.txt' \
    --script3-after 'gosound: rec done' \
    --script-expect 'rx-dogfood-07-ok' --timeout 300

vgate_assert 07 serial-contains 'dogfood: seat'
vgate_assert 07 serial-contains 'gosh: prompt'
vgate_assert 07 serial-contains 'exec: loaded GOSOUND.ELF'
# The mode exists: the verb parsed, the mode marker printed, and a window
# opened on the seat (the meter's canvas -- no frames ever arrive on this
# boot, so the meter's level stays 0 and no `level=` line prints).
vgate_assert 07 serial-contains 'gosound: rec secs=1 out=/host/GOSOUND/dogfood.wav'
vgate_assert 07 serial-contains 'gosound: open id='
# The honest outcome: slot 91 reports no usable capture source and slot 92
# answers ENXIO -- zero frames is a refusal, never a short read.
vgate_assert 07 serial-contains 'gosound: cap ready=0'
vgate_assert 07 serial-contains 'gosound: rec refused ENXIO at=0 of=96000'
vgate_assert 07 serial-contains 'gosound: rec done'
vgate_assert 07 serial-absent 'gosound: rec wrote'
vgate_assert 07 serial-absent 'gosound: rec level='
vgate_assert 07 serial-contains 'rx-dogfood-07-ok'
vgate_assert 07 serial-absent '[EXC] parking'
vgate_assert 07 serial-absent 'exited status=139'

# A refused record leaves nothing behind on the share -- the guest's file
# channel is the second reporter and its silence must agree with serial.
vgate_assert 07 python-archive tools/gate/spec-support/go-dogfood.pyar assert-07-python-01

# The capture leg -- SoundInProbe --sound-in --share: the input stream at
# index 0, the VirtioFS share as exec's app source and the WAV's /host. The
# guest takes 2 s of the v1 tuple in 8192-byte chunks (the meter's tick);
# each landed chunk feeds the level marker and the window's meter. A
# consented host lands a file the host re-verifies byte for byte; a denied
# host prints the bounded ETIMEDOUT and the share stays empty -- never a
# hang, never a truncated WAV. Same two-outcome pin as live-sound-record.
vgate_assert 07 python-archive tools/gate/spec-support/go-dogfood.pyar assert-07-python-02

# Between-run cleanup for boot 08, on THIS tag's asserts: the journey wants
# a restored-EMPTY strip (no starter GOSH) so GOFILES + GOEDIT are the only
# two tabs the split needs — a count=0 v2 file is the same suppression
# boots 01/02 used against M120b's re-exec.
vgate_assert 07 python-archive tools/gate/spec-support/go-dogfood.pyar assert-07-python-03

# ---------------------------------------------------------------------------
# M124f (#2585): boot 08 -- the cross-app data-flow journey, one boot
# ---------------------------------------------------------------------------
# Phase anchors, in fire order (every anchor is a guest-printed marker):
#
#   dogfood: seat        script a: dui focus 0 + GOMAXPROCS + `clip seeded77`
#                        (seeds the kernel clipboard for GOEDIT's ctrl-v) +
#                        exec -u0 GOFILES.ELF /host/FLOW.
#   gofiles: ready       script b: exec -u0 GOEDIT.ELF /host/FLOW/SEL.TXT —
#                        second tab, takes focus on declare.
#   goedit: present      --input-chords: `ctrl-1,ctrl-shift-v,ctrl-2 xN,
#                        ctrl-a,ctrl-v,ctrl-shift-s,backspace x6,S,A,V,E,D,
#                        .,T,X,T,return,ctrl-2`. GOEDIT stays focused
#                        through the whole burst: split v (GOFILES left |
#                        GOEDIT right), select-all + selpub (the M124e
#                        publish), paste the seeded 8 B (M124c read),
#                        save-as SAVED.TXT (M124b).
#   gotabwm: split v     --input-chords leads with ctrl-1 because M137a
#                        (#2846) re-contracted pane assignment: the
#                        depth-1 tree gives the FOCUSED tab child A (the
#                        left/top pane) and the next unplaced tab B —
#                        the pre-M137a seam assigned panes in window-open
#                        order. Focusing GOFILES first puts it left
#                        under BOTH contracts (it is also strip index 0),
#                        so the (40,84) press hits its list whichever
#                        order the seat implements; ctrl-2 returns focus
#                        to GOEDIT for the chord lane and the drop pane.
#                        The repeated ctrl-2 run is load-bearing dwell,
#                        not redundancy: the kernel delivers each
#                        KEY_DOWN to the window focused AT DELIVERY, and
#                        the seat's `host focus id=5` only lands when it
#                        drains ctrl-2 off its own queue — which runs
#                        ~1 s behind the 0.25 s/stroke injection under a
#                        scripted burst on a loaded host (v5 run 1/2:
#                        ctrl-a/ctrl-v/ctrl-shift-s all delivered to the
#                        still-focused GOFILES, where they are unbound
#                        no-ops; the batch's tail reached GOEDIT after
#                        the focus landed). Every drained repeat
#                        re-asserts focus on the same target, so the
#                        app-bound chords that follow the dwell inject
#                        only once `host focus id=5` has posted.
#   gotabwm: split v     --pointer-virtio: the whole gesture half —
#                        drag NOTE.TXT onto GOEDIT's right pane (M124a);
#                        right-click PIC.PNG -> "Open With…" -> GOVIEW.ELF
#                        (M124d — the launched GOVIEW is the copy source);
#                        unpressed hovers cover GOVIEW's boot + 'c' copy +
#                        the GOTERM exec; the last step middle-clicks inside
#                        GOTERM's fullscreen pane (M124e delivery).
#   gview: ready         --input-string 'c' — GOVIEW just declared, so it is
#                        focused; `gview: copy mime=image/png` is the M124c
#                        typed write.
#   gview: copy          script c: exec -u0 GOTERM.ELF — a declare steals
#                        focus and paints fullscreen, so it must land only
#                        after the copy; its tab is the middle-click target.
#   goterm: done status=0  the run's expect AND the snapshot barrier: the
#                        pasted line's ink is on the scanout.
#
# Row/cell geometry: same seat as go-drag — rail 22, hosted window starts
# y=22, cell 8x16. GOFILES list rows 0/1 at y=84/100.
# The menu anchors at the right-clicked cell (col5,row3 for a (40,100) rc):
# plate rows 3-4, "Open With…" at row 4 (x in cols 5..17 -> 80,94), the
# submenu at cols 18..31 row 4 (GOVIEW.ELF is the only opens=image row ->
# 148,94).
vgate_file script-08a.txt <<'EOF'
dui focus 0
set GOMAXPROCS=1
clip seeded77
exec -u0 GOFILES.ELF /host/FLOW
EOF

vgate_file script-08b.txt <<'EOF'
exec -u0 GOEDIT.ELF /host/FLOW/SEL.TXT
EOF

vgate_file script-08c.txt <<'EOF'
exec -u0 GOTERM.ELF
EOF

vgate_run 08 -- \
    --via-virtio --cvc-snap \
    --screen '$RUN_DIR/screen-08' \
    --snapshot-out '$RUN_DIR/snap-08' \
    --snapshot-after 'goterm: done status=0' \
    --script '$RUN_DIR/script-08a.txt' \
    --script-after 'dogfood: seat' \
    --script2 '$RUN_DIR/script-08b.txt' \
    --script2-after 'gofiles: ready' \
    --input-chords 'ctrl-1,ctrl-shift-v,ctrl-2,ctrl-2,ctrl-2,ctrl-2,ctrl-2,ctrl-2,ctrl-2,ctrl-2,ctrl-2,ctrl-a,ctrl-v,ctrl-shift-s,backspace,backspace,backspace,backspace,backspace,backspace,S,A,V,E,D,.,T,X,T,return,ctrl-2' \
    --input-chords-after 'goedit: present' \
    --pointer-virtio '640,422;640,422;40,84,d;200,222;320,262;480,302;900,382,u;640,422;640,422;100,11,c;640,422;640,422;640,422;640,422;640,422;640,422;640,422;640,422,mc' \
    --pointer-virtio-after 'gotabwm: split v' \
    --input-string 'jo1' \
    --input-string-after 'gotabwm: rail-click' \
    --input-key 8 \
    --input-key-after 'gview: ready' \
    --script3 '$RUN_DIR/script-08c.txt' \
    --script3-after 'gview: copy mime=image/png' \
    --script-expect 'goterm: done status=0' --timeout 420

# The LIVE default seat, restored-empty: no starter, no wm override.
vgate_assert 08 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 08 serial-contains 'gotabwm: mode live'
vgate_assert 08 serial-absent 'gotabwm: mode demo'
vgate_assert 08 serial-absent 'wm: autostart tabwm'
vgate_assert 08 serial-absent 'dogfood: gosh'

# --- the seeded clipboard (script a) and the two tabs -----------------------
vgate_assert 08 serial-contains 'clip: stored 8 bytes'
vgate_assert 08 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 08 serial-contains 'gofiles: declare accepted'
vgate_assert 08 serial-contains 'gofiles: list /host/FLOW n=3'
vgate_assert 08 serial-contains 'gofiles: ready'
vgate_assert 08 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 08 serial-contains 'goedit: read /host/FLOW/SEL.TXT n=17'
vgate_assert 08 serial-contains 'goedit: present'

# --- the chords burst: split, M124e publish, M124c read, M124b save-as ------
vgate_assert 08 serial-contains 'gotabwm: split v'
vgate_assert 08 serial-contains 'x=640 y=22 w=640 h=670'
vgate_assert 08 serial-contains 'goedit: selpub n=17'
vgate_assert 08 serial-contains 'gotabwm: sel pub id='
vgate_assert 08 serial-contains 'goedit: paste n=8'
vgate_assert 08 serial-contains 'goedit: pick save /host/FLOW/'
vgate_assert 08 serial-contains 'goedit: saved /host/FLOW/'
vgate_assert 08 serial-absent 'goedit: pick cancel'
# The picker -> /disk -> visible-in-GOFILES leg: GOFILES' own watch feed
# reported the new entry, and the share holds a new .TXT whose bytes are
# the pasted buffer. The exact name is content-verified, not pinned — a
# single dropped backspace stroke legitimately spells it differently
# (observed SSAVED.TXT) and the pipe is the same.
vgate_assert 08 serial-contains 'gofiles: watch created '
vgate_assert 08 python-archive tools/gate/spec-support/go-dogfood.pyar assert-08-python-01

# --- M124a: the drag ---------------------------------------------------------
vgate_assert 08 serial-contains 'gofiles: drag arm NOTE.TXT text/plain len=8'
vgate_assert 08 serial-contains 'gotabwm: drag arm id='
vgate_assert 08 serial-contains 'gotabwm: drag over id='
vgate_assert 08 serial-contains 'accept=1'
vgate_assert 08 serial-contains 'gotabwm: drag drop id='
vgate_assert 08 serial-contains ' mime=text/plain'
vgate_assert 08 serial-contains 'goedit: drop text/plain n=8'
vgate_assert 08 serial-contains 'gofiles: drag end delivered win='
vgate_assert 08 serial-absent 'gotabwm: drag refuse'
vgate_assert 08 serial-absent 'gotabwm: drag cancel'
vgate_assert 08 serial-absent 'gofiles: drag refused'

# --- M124d: Open With -> GOVIEW.ELF (the 'o' handler list) -------------------
# candidates=3 is the registry's truth for type=image: mime.init registers
# GOVIEW first, GOEDIT second ("Code Editor (raw bytes)", the fallback for
# the formats GOVIEW has no decoder for), and GOPAINT third (M132b #2814
# reserved-handler row) — open_test.go pins the same count for PIC.QOI
# ("1 Image Viewer / 2 Code Editor / 3 Paint"). Candidates=1 and =2 pins
# were this spec's own bugs against the live registry.
vgate_assert 08 serial-contains 'gofiles: open with PIC.PNG type=image candidates=3'
vgate_assert 08 serial-contains 'gofiles: open chose PIC.PNG type=image handler=GOVIEW.ELF'
vgate_assert 08 serial-contains 'gofiles: open launched PIC.PNG handler=GOVIEW.ELF pid='
vgate_assert 08 serial-absent 'gofiles: open launch refused'
vgate_assert 08 serial-contains 'gview: loaded PIC.PNG 160x120'
vgate_assert 08 serial-contains 'gview: ready'

# --- M124c: the typed write --------------------------------------------------
vgate_assert 08 serial-contains 'gview: copy mime=image/png n=420'
vgate_assert 08 serial-absent 'gview: copy refuse'

# --- M124e: publish -> middle-click -> GOTERM consumes -----------------------
vgate_assert 08 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 08 serial-contains 'goterm: ready'
vgate_assert 08 serial-contains 'gotabwm: sel paste id='
vgate_assert 08 serial-contains 'goterm: sel-paste n=17'
vgate_assert 08 serial-contains 'goterm: line echo sel-live-ok'
vgate_assert 08 serial-contains 'goterm: done status=0'
# Four tabs on the one strip over the boot: GOFILES, GOEDIT, GOVIEW, GOTERM.
vgate_assert 08 serial-count 'gotabwm: tab open id=' 4
vgate_assert 08 serial-absent '[EXC] parking:'
vgate_assert 08 serial-absent 'exited status=139'

# The journey as ONE ordered chain — each marker located strictly after the
# one before it, so no leg can pass on a stale or reordered log.
vgate_assert 08 python-archive tools/gate/spec-support/go-dogfood.pyar assert-08-python-02

# THE pixel proof: GOTERM's own scanout at the moment the pasted command
# finished — the terminal's green text (the echoed line and its output)
# painted real ink in the window's first grid rows. Same palette rule as
# boot 03's pin: count only GREEN-dominant pixels so a painted ghost or
# plate cannot pass by accident. BGRX raw, 1280x720.
vgate_assert 08 snapshot-archive 'snap-08-*.raw' tools/gate/spec-support/go-dogfood.pyar assert-08-snapshot-01

# Boot 09 wants boot 08's own start state: a restored-empty strip. The
# M124f journey ends its boot with {GOFILES,GOEDIT,GOVIEW,GOTERM} written
# to SESSION.TABS, and an M120b restore of those rows would re-exec four
# clients before the first phase -- so the same tag-level cleanup boot 07
# ran for boot 08 runs here for boot 09.
vgate_assert 08 python-archive tools/gate/spec-support/go-dogfood.pyar assert-08-python-03

# ---------------------------------------------------------------------------
# M121f (#2569): boot 09 -- the keyboard-only daily-driver journey, one boot
# ---------------------------------------------------------------------------
# The arc's acceptance: every surface the M121 cards landed, driven the way a
# user drives it -- by keyboard alone. No pointer phase is armed at all
# (there is no --pointer-virtio on this run), and the serial is pinned free
# of the pointer-produced markers so a pointer path could not have leaked
# in to help a leg pass.
#
# Phase anchors, in fire order (every anchor is a guest-printed marker):
#
#   dogfood: seat        script a: `dui focus 0` hands focus off the seat's
#                        startup probe, GOMAXPROCS=1 like every app in this
#                        spec, exec GOTERM.ELF -- first tab, takes focus
#                        (badge -> term).
#   goterm: ready        script b: exec GOEDIT.ELF -- second tab, last
#                        declare, so the editor holds focus when the batch
#                        fires.
#   goedit: present      --input-chords: the whole journey in ONE batch on
#                        the documented keystroke-release marker (the
#                        editor's first frame is on the scanout, so it is
#                        already in its event loop). The order inside the
#                        batch is load-bearing, spelled out leg by leg:
#
#     x y z          a typed run into the scratch buffer -> `goedit: dirty`
#     ?              M121c: the app's own '?' opens the registry-fed hint
#                    overlay -> `goedit: hints n=44` + the `hints row` dump
#     down x6        nav strokes the modal consumes -- dwell so the kind-4
#                    snapshot armed on `hints n=` streams a frame while
#                    the plate is still up
#     escape         -> `goedit: hints close`
#     ctrl-z         M121e: `gotabwm: undo id=` routes to the focused tab
#                    and the buffer's ring answers `goedit: undo n=0`
#     ctrl-shift-pageup / pagedown
#                    M121b move pair on the 2-cell rail: GE steps left
#                    then back right -> `gotabwm: reorder <from>-><to>`
#     ctrl-shift-n   M121b pin: `gotabwm: pin id=<n> on`, the pinned cell
#                    jumps to the strip front
#     ctrl-shift-w   M121b close of the STILL-FOCUSED tab: no exec is in
#                    flight at this point in the batch, so the close
#                    provably hits GOEDIT -> `host close id=` +
#                    `tab close id=` + `close`, focus falls to GOTERM
#                    (badge -> term)
#     ctrl-shift-t   M121b reopen: `gotabwm: reopen GOEDIT.ELF` pops the
#                    LIFO the close just pushed; the re-exec declares
#                    asynchronously and steals focus whenever it lands
#     ctrl-shift-p down x8 s e t t return
#                    M121a palette: `palette open n=`, the seat modal's
#                    own sink (badge -> seat), subsequence filter `q=sett`
#                    narrows to a Settings row, return execs it ->
#                    `palette exec GOSET.ELF` + `palette dismiss` (the
#                    palette's catalog is tabs/recents/settings/help/
#                    chords -- a settings pick is the deterministic exec
#                    row, go-wm-seat run 15's exact leg). The down x8 is
#                    the hints overlay's own idiom: nav strokes the
#                    modal consumes, dwell that holds the plate open
#                    across seat-loop present passes so `launcher
#                    presented` and the armed snaps have a window to
#                    land in -- without it a caught-up seat can drain
#                    open->exec->dismiss inside one composite gap (v5f
#                    run 1: `launcher presented` never printed).
#
#   goedit: state restored  script c: the run's echo. The re-exec'd
#                        editor's own restore receipt is the journey's
#                        last link -- it can only print after the reopen
#                        round-tripped bin -> re-exec -> declare ->
#                        restore_answer. `gotabwm: rail n=3` was tried
#                        first and is NOT a usable anchor: markRail
#                        dedupes on (n,focus) and the seat's composite
#                        paints starve behind the chord backlog, so the
#                        three-tab state never earned a print (observed
#                        first run: n=3 unprinted while tabs=3 stood).
#
# Why close+reopen sits BEFORE the palette, and why nothing follows an
# exec chord: the seat resolves a seat-scope chord's target against the
# LIVE focus at drain time, and under a scripted burst the drain runs
# seconds behind the 0.25 s/stroke injection -- so a declare can always
# have landed (v5 runs 1+2: the post-palette ctrl-shift-w drained after
# GOSET's declare stole focus; the seat correctly closed `tab close
# id=6` and the LIFO answered `reopen GOSET.ELF` -- seat-correct
# behaviour, journey-breaking order). Firing the close while no exec is
# pending makes GOEDIT's focus unstealable; the palette legs that
# follow are seat-scope only (the modal's own sink eats s/e/t/t/return
# regardless of which hosted window holds kernel focus), and the batch
# ends on the exec so no later chord can land on the wrong side of a
# declare. The reopened GOEDIT's redeclare may still steal focus
# mid-palette -- harmless: the palette keeps its modal sink, and the
# only cost is unasserted stray inserts in the restored buffer.
vgate_file script-09a.txt <<'EOF'
dui focus 0
set GOMAXPROCS=1
exec GOTERM.ELF
EOF

vgate_file script-09b.txt <<'EOF'
exec GOEDIT.ELF
EOF

vgate_file script-09c.txt <<'EOF'
dui
echo rx-m121f-ok
EOF

# The three plate snaps arm on `launcher presented`, never the
# open/filter markers: those print BEFORE the palette's present (the
# markers are state, not pixels), and under #3899 the staged copy freezes
# the frame at service time — an armed-but-pre-paint request ships the
# desktop that was up when the marker printed ("not the plate", observed
# 2026-11-01). `launcher presented` is the seat's own post-present
# receipt, so the parked copies all land inside the dwell the down x8
# strokes hold open.
vgate_run 09 -- \
    --via-virtio --cvc-snap \
    --screen '$RUN_DIR/screen-09' \
    --snapshot-out '$RUN_DIR/snap-09' \
    --snapshot-after 'gotabwm: launcher presented' \
    --snapshot-after 'gotabwm: launcher presented' \
    --snapshot-after 'gotabwm: launcher presented' \
    --snapshot-after 'goedit: state restored' \
    --snapshot-after 'rx-m121f-ok' \
    --script '$RUN_DIR/script-09a.txt' \
    --script-after 'dogfood: seat' \
    --script2 '$RUN_DIR/script-09b.txt' \
    --script2-after 'goterm: ready' \
    --input-chords 'x,y,z,?,down,down,down,down,down,down,escape,ctrl-z,ctrl-shift-pageup,ctrl-shift-pagedown,ctrl-shift-n,ctrl-shift-w,ctrl-shift-t,ctrl-shift-p,down,down,down,down,down,down,down,down,s,e,t,t,return' \
    --input-chords-after 'goedit: present' \
    --script3 '$RUN_DIR/script-09c.txt' \
    --script3-after 'goedit: state restored' \
    --script-expect 'rx-m121f-ok' --script-expect-tail 90 --timeout 600

# The LIVE default seat, restored-empty: no starter GOSH, no demo
# choreography, no persisted wm row (the whole point of this spec).
vgate_assert 09 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 09 serial-contains 'gotabwm: mode live'
vgate_assert 09 serial-absent 'gotabwm: mode demo'
vgate_assert 09 serial-absent 'dogfood: gosh'

# --- the two exec'd tabs ---------------------------------------------------
vgate_assert 09 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 09 serial-contains 'goterm: declare accepted'
vgate_assert 09 serial-contains 'goterm: ready'
vgate_assert 09 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 09 serial-contains 'goedit: declare accepted'
vgate_assert 09 serial-contains 'goedit: present'
vgate_assert 09 serial-contains 'gotabwm: rail n=2'

# --- the typed run: the seat saw the keys, the buffer went dirty ----------
vgate_assert 09 serial-contains 'gotabwm: key'
vgate_assert 09 serial-contains 'goedit: dirty'

# --- M121c leg: '?' opens the registry-fed overlay; Esc closes it ---------
# n= is the live registry's own row count for GOEDIT (the app's 4 rows
# plus the seat's globals): 40 at M121d, 41 once M190a's clip-menu row
# landed, 43 with M190b's shot pair, 44 with M190e's lock row. The two
# rows below are the journey's own chords made visible — the palette's
# summon and the undo dispatch.
vgate_assert 09 serial-contains 'goedit: hints n=44'
vgate_assert 09 serial-contains 'goedit: hints row ctrl+shift+p summon the command palette'
vgate_assert 09 serial-contains 'goedit: hints row ctrl+z dispatch undo'
vgate_assert 09 serial-contains 'goedit: hints close'

# --- M121e leg: ctrl+z routed to the focused tab; the ring reverted -------
vgate_assert 09 serial-contains 'gotabwm: undo id='
vgate_assert 09 serial-contains 'goedit: undo n=0'
vgate_assert 09 serial-absent 'goedit: undo none'
# The revert's own paint: the buffer returned to the startup-empty state,
# so the M123b plate marker fired a second time.
vgate_assert 09 serial-contains 'goedit: empty '

# --- M121b legs: move pair, pin, close, reopen -----------------------------
vgate_assert 09 serial-count 'gotabwm: reorder ' 2
vgate_assert 09 serial-contains 'gotabwm: pin id='
vgate_assert 09 serial-contains 'gotabwm: host close id='
vgate_assert 09 serial-contains 'gotabwm: tab close id='
# The app-side half of the same close: the WIN_CLOSE the seam delivers is
# observed and the editor exits by its own receipt. `gotabwm: close` is
# NOT pinnable here -- that marker is the seat's bounded-loop exit line,
# and this boot's seat is live mode (mode demo absent above), whose loop
# never ends before the runner's hard vm.stop.
vgate_assert 09 serial-contains 'goedit: close'
vgate_assert 09 serial-contains 'gotabwm: reopen GOEDIT.ELF'
vgate_assert 09 serial-absent 'gotabwm: reopen missing '

# --- M121a leg: palette open -> subsequence filter -> exec ----------------
vgate_assert 09 serial-contains 'gotabwm: palette open n='
vgate_assert 09 serial-contains 'gotabwm: palette filter q=sett n='
vgate_assert 09 serial-contains 'gotabwm: palette exec GOSET.ELF'
vgate_assert 09 serial-contains 'gotabwm: palette dismiss'
# The plate's presented-frame receipt — the snapshot arm above keys on
# this line, never on the open marker: a frame carrying the plate exists
# on the scanout only after a composite actually presented it.
vgate_assert 09 serial-contains 'gotabwm: launcher presented'
vgate_assert 09 serial-absent 'gotabwm: palette missing '
vgate_assert 09 serial-absent 'gotabwm: palette empty'
# A seat-spawned exec prints no `exec: loaded` (that is the monitor
# command's line); the measured-boot receipt is the kernel-side record.
vgate_assert 09 serial-contains 'verdict=measured name=GOSET.ELF'
vgate_assert 09 serial-contains 'goset: declare accepted'
vgate_assert 09 serial-contains 'goset: open id='

# --- the landing: both async declares made their own receipts -------------
# GOSET's declare/ready/open lines are its hosted proof; the reopened
# GOEDIT's `state restored` is the reopen's -- it can only print on the
# LIFO's re-exec path, never on a fresh exec.
vgate_assert 09 serial-contains 'goset: ready '
vgate_assert 09 serial-contains 'goset: present'
vgate_assert 09 serial-contains 'goedit: state restored'
vgate_assert 09 serial-count 'goedit: declare accepted' 2
# Four tab opens over the boot: GOTERM, GOEDIT, the palette's GOSET, and
# the re-exec'd GOEDIT the reopen raised.
vgate_assert 09 serial-count 'gotabwm: tab open id=' 4
# The live-persistence proof needs >120 consumed heartbeats; a fast
# journey can reach rx-m121f-ok in ~70, so the 90 s expect tail holds the
# boot long enough to cross the demo bound deterministically. The 600 s
# timeout (was 420) buys that tail room on a starved host: v5f run 1
# reached rx at ~330 s and the 420 s bound killed the boot ~30 ticks
# short of the latch.
vgate_assert 09 serial-contains 'gotabwm: live steady tabs='
vgate_assert 09 serial-contains 'rx-m121f-ok'

# --- M121d leg: the badge's transition lines -------------------------------
vgate_assert 09 serial-contains 'gotabwm: focus scope=seat'
vgate_assert 09 serial-contains 'gotabwm: focus scope=term title=Term'
vgate_assert 09 serial-contains 'gotabwm: focus scope=app title=Edit'

# --- zero-pointer proof -----------------------------------------------------
# No pointer phase was armed, and none of the pointer-produced markers
# exist: the rail-click, the tty drag-select pair, and the drag/drop
# family are all pointer-only paths (boot 04 and boot 08 carry them).
vgate_assert 09 serial-absent 'gotabwm: rail-click'
vgate_assert 09 serial-absent 'dui: term sel'
vgate_assert 09 serial-absent 'gotabwm: drag'

vgate_assert 09 serial-absent '[EXC] parking:'
vgate_assert 09 serial-absent 'exited status=139'

# M123e (#2579): no serial-only refusals in this boot -- every `rc=-<n>` /
# `refuse[d]` line pairs with a UI-surface marker (rules in refusal-pair.py).
vgate_assert 09 python-archive tools/gate/spec-support/go-dogfood.pyar assert-09-python-01

# The journey as ONE ordered chain -- each marker located strictly after
# the one before it, so no leg can pass on a stale or reordered log.
vgate_assert 09 python-archive tools/gate/spec-support/go-dogfood.pyar assert-09-python-02

# The M121d badge's serial order, as an ordered subsequence (extra lines
# are legal -- GOTERM's retitle can re-report, and the two trailing
# declares race): boot seat -> GOTERM's declare (term) -> GOEDIT's
# declare (app) -> the close landing on term (the only other tab). The
# reopened Edit's declare badge and the palette's seat-modal sink land
# after their own markers in either order vs each other -- an async
# declare against a chord drain is a race both directions. GOSET's
# Settings badge is pinned only after the palette exec.
vgate_assert 09 python-archive tools/gate/spec-support/go-dogfood.pyar assert-09-python-03

# ---------------------------------------------------------------------------
# The pixel legs -- two kind-4 raws: the palette's plate and the badge's
# own rect. The '?' overlay's pixel leg was cut after two observed misses:
# the host's marker->capture latency outlives the overlay's ~1.75 s open
# window at this log size (the PNG lands post-Esc on the editor's own
# dark field, which is inside the Surface tolerance) -- and the overlay's
# `hints row` dump is BY DESIGN its painted content ("the serial-readable
# copy of the plate"), so the serial pins carry this leg's proof.
# ---------------------------------------------------------------------------

# snap-09-{0,1,2}.raw: the palette's plate -- the launcher's second face
# paints the left strip (x 0..264, full height): Surface fill, the Accent
# edge rule (observed at x~252 under the seat's padding, not a pinned
# column), and field/row ink. The finished plate is TWO-TONE: the filter
# field and row cells fill #192127 inside the Surface plate, so a
# completed paint holds Surface under half the strip (observed 47.5%
# Surface + 34.2% field = 81.7% palette fill across two runs --
# deterministic geometry, not a mid-paint capture; a mid-paint frame
# actually inflates Surface, which is what let the old single-fill bound
# pass once by accident). Coverage therefore counts BOTH palette fills.
#
# The plate proof is armed at THREE points across the open window
# (palette open -> filter -> launcher presented) because the host's
# marker->capture latency can outlive the palette's entire life: under a
# seat drain burst the whole open->exec->dismiss span is ~20 serial
# lines, so a single arm's frame can land post-dismiss and show only the
# desktop's dark field (v5 run 1: snap was all-black with
# `launcher presented` already printed -- the plate WAS on the scanout,
# the stream just missed the window). The property under test is "the
# plate painted during the open window", so ANY plate-positive raw
# satisfies it; a raw that caught a pre-paint or post-dismiss frame is a
# latency miss, not a verdict -- but a boot where NO armed frame ever
# carried the plate fails honestly.
vgate_assert 09 python-archive tools/gate/spec-support/go-dogfood.pyar assert-09-python-04

# snap-09-{3,4}.raw: the M121d badge's own rect -- the same tokens the
# go-wm-seat run-20 check pins: the ChromeBg panel, the Accent scope
# chip/rule and Ink title text, BGRX-decoded here. Armed twice -- on the
# reopen's `state restored` and on the run's `rx-m121f-ok` -- because the
# marker->capture latency can land the frame before the badge's own
# composite paints the panel (v5f run 3: `state restored` arm captured
# an all-black rect while every serial badge leg was green). The badge
# is persistent chrome: any painted frame proves the leg; a frame that
# predates the panel's paint is a latency miss, not a verdict.
vgate_assert 09 python-archive tools/gate/spec-support/go-dogfood.pyar assert-09-python-05

# ---------------------------------------------------------------------------
# M190b (#3237): the guest photographs itself. One ctrl-shift-3 makes the
# seat write the composed scanout to /host/SHOTS/SHOT-<unix>.png through
# the seat's own seams — vi.ScanoutRead in 12-row bands under
# ScanoutReadMax, webrender.EncodePNG, vi.WriteFileSafe — then a toast
# names the file. No host recorder is involved: the seat owns the only
# pixel-complete view of the guest (M33 seam B), so the guest IS the
# camera. The leg:
#
#   gosh: prompt           the first-boot starter tab is settled — the
#                          scene is static (the grid carries no blinking
#                          cursor; the only live repaints are the bottom
#                          chrome band, the clock bottom-right and
#                          toasts bottom-left)
#   ctrl-shift-3           the seat chord fires — banded read, encode,
#                          publish, toast
#   gotabwm: shot saved    arms the kind-4 snapshot: snap-10-0.raw is the
#                          same framebuffer's BGRX dump, and script a's
#                          echo ends the run
#
# The python leg decodes the share's SHOT-*.png with the spec's own
# decoder idiom (boot 04's — no library) and byte-compares two pinned
# pixel rows against snap-10-0.raw. Rows 360 and 600 sit above the
# bottom chrome band (y 692..712) that the shot's own toast and the
# ticking clock can repaint between the read and the armed frame, so a
# match is a byte-equality claim, never a tolerance.
#
# The between-run cleanup drops SESSION.TABS (boot 09's close+reopen
# journey would otherwise restore its tabs here) and any stale SHOTS/
# tree, so the boot lands on the first-boot workspace — a starter GOSH
# — and the glob below can only name this boot's shot.
# ---------------------------------------------------------------------------
vgate_assert 09 python-archive tools/gate/spec-support/go-dogfood.pyar assert-09-python-06

vgate_file script-10a.txt <<'EOF'
echo rx-m190b-ok
EOF

vgate_run 10 -- \
    --via-virtio --cvc-snap \
    --screen '$RUN_DIR/screen-10' \
    --snapshot-out '$RUN_DIR/snap-10' \
    --snapshot-after 'gotabwm: shot saved' \
    --input-chords 'ctrl-shift-3' \
    --input-chords-after 'gosh: prompt' \
    --script '$RUN_DIR/script-10a.txt' \
    --script-after 'gotabwm: notify paint' \
    --script-expect 'rx-m190b-ok' --timeout 300

# The LIVE default seat on a first-boot strip: the starter GOSH is the
# focused window the photograph includes.
vgate_assert 10 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 10 serial-contains 'gotabwm: mode live'
vgate_assert 10 serial-contains 'dogfood: seat'
vgate_assert 10 serial-contains 'gosh: prompt'

# The chord's own receipts: the publish marker carries path + mode +
# shape, the toast names the file, and the toast paints (the
# UI-surface half of every seat receipt).
vgate_assert 10 serial-contains 'gotabwm: shot saved /host/SHOTS/SHOT-'
vgate_assert 10 serial-contains ' mode=full w=1280 h=720 bytes='
vgate_assert 10 serial-contains 'gotabwm: notify id=0 shot SHOT-'
vgate_assert 10 serial-contains 'gotabwm: notify paint id=0'
vgate_assert 10 serial-count 'gotabwm: shot saved ' 1
vgate_assert 10 serial-absent 'gotabwm: shot refused'

# The pixel leg: the share's SHOT-*.png decodes to the scanout's shape,
# and two pinned rows byte-compare against the armed .raw snapshot.
vgate_assert 10 python-archive tools/gate/spec-support/go-dogfood.pyar assert-10-python-01

# ---------------------------------------------------------------------------
# M190e (#3240): the screen lock over the vault credential. Two boots.
#
#   boot 11  refusal leg: no VAULT.BIN on the share -> ctrl+shift+l names
#            'gotabwm: lock refused no_credential' and the screen stays live
#   boot 12  the leg: GOVAULT mints hunter2 -> the chord drops the curtain ->
#            typed keys reach nothing hosted -> wrong pass refuses -> right
#            pass unlocks -> the restored prompt answers an Enter
#
# The seat reads /host/GOVAULT/VAULT.BIN directly (uid_user reads its own
# 0600) and verifies through virelai/vaultlib — the same codec GOVAULT
# opens with. The swallow is the sink window holding kernel focus: ADR
# 0009's KEY_DOWN fan-out lands on the seat's own window, so `ls` + the
# passphrases typed while locked never reach GOSH — asserted as no
# 'gosh: line' row between 'gotabwm: locked' and 'gotabwm: unlocked'.
#
# Both boots pass --screen: it arms the virtio-gpu the seat's
# WmctlRegister requires — headless the register answers ENXIO and no
# 'gosh: prompt' ever arrives, so these legs could never run green as
# first authored (M194a observation; the go-wm-seat shape).
# ---------------------------------------------------------------------------

# The rm is insurance, not the leg's premise: the refusal leg WANTS no
# credential, so `vf: rm ... ok` only prints on the path where a stale
# VAULT.BIN existed to delete — absent, the monitor answers
# `error: vf rm: ...: not found on the host share` and a gate on the
# success receipt deadlocks the boot. The echo runs strictly after the
# rm resolves either way, so the chord releases on it instead.
vgate_file script-11a.txt <<'EOF'
vf rm GOVAULT/VAULT.BIN
echo rx-dogfood-11-clean
EOF

vgate_file script-11b.txt <<'EOF'
echo rx-dogfood-11-ok
EOF

vgate_run 11 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-11' \
    --script '$RUN_DIR/script-11a.txt' \
    --script-after 'gosh: prompt' \
    --input-chords 'ctrl-shift-l' \
    --input-chords-after 'rx-dogfood-11-clean' \
    --script2 '$RUN_DIR/script-11b.txt' \
    --script2-after 'gotabwm: lock refused no_credential' \
    --script-expect 'rx-dogfood-11-ok' --timeout 240

vgate_assert 11 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 11 serial-contains 'gotabwm: mode live'
vgate_assert 11 serial-contains 'gosh: prompt'
# The named refusal, and the honest never-locked: no curtain, no unlock.
vgate_assert 11 serial-contains 'gotabwm: lock refused no_credential'
vgate_assert 11 serial-absent 'gotabwm: locked'
vgate_assert 11 serial-absent 'gotabwm: unlock failed'
vgate_assert 11 serial-absent 'gotabwm: unlocked'
# The refusal is a UI-surface marker itself (the power row's name + serial);
# the refusal-pair audit must not flag it as serial-only.
vgate_assert 11 serial-contains 'rx-dogfood-11-ok'
vgate_assert 11 serial-absent '[EXC] parking:'
vgate_assert 11 serial-absent 'exited status=139'

vgate_file script-12a.txt <<'EOF'
exec GOVAULT.ELF
EOF

vgate_file script-12b.txt <<'EOF'
echo rx-dogfood-12-ok
EOF

vgate_run 12 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-12' \
    --script '$RUN_DIR/script-12a.txt' \
    --script-after 'gosh: prompt' \
    --input-chords 'h,u,n,t,e,r,2,return,h,u,n,t,e,r,2,return' \
    --input-chords-after 'govault: new vault' \
    --input-chords2 'ctrl-shift-l' \
    --input-chords2-after 'govault: saved' \
    --input-string $'ls\nbadpass\nhunter2\n' \
    --input-string-after 'gotabwm: locked' \
    --pointer-virtio '100,11,c' \
    --pointer-virtio-after 'gotabwm: unlocked' \
    --input-key 36 \
    --input-key-after 'gotabwm: rail-click' \
    --script2 '$RUN_DIR/script-12b.txt' \
    --script2-after 'gotabwm: unlocked' --script2-delay 4 \
    --script-expect 'rx-dogfood-12-ok' --timeout 300

vgate_assert 12 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 12 serial-contains 'gotabwm: mode live'
vgate_assert 12 serial-contains 'gosh: prompt'

# The credential leg: GOVAULT minted the vault the seat locks over.
vgate_assert 12 serial-contains 'exec: loaded GOVAULT.ELF'
vgate_assert 12 serial-contains 'govault: new vault'
vgate_assert 12 serial-contains 'govault: saved'

# The leg itself: chord locked, ls\n + badpass\n both refused, hunter2\n
# unlocked — and nothing typed under the curtain produced a shell line.
vgate_assert 12 serial-contains 'gotabwm: locked'
vgate_assert 12 serial-count 'gotabwm: unlock failed' 2
vgate_assert 12 serial-contains 'gotabwm: unlocked'
vgate_assert 12 serial-absent 'gosh: line ls'
vgate_assert 12 serial-absent 'gosh: line badpass'
vgate_assert 12 serial-absent 'gotabwm: lock refused'
vgate_assert 12 python-archive tools/gate/spec-support/go-dogfood.pyar assert-12-python-01
vgate_assert 12 serial-contains 'rx-dogfood-12-ok'
vgate_assert 12 serial-absent '[EXC] parking:'
vgate_assert 12 serial-absent 'exited status=139'

# Boot 13 wants a restored-empty strip (no starter GOSH — its two execs are
# the only tabs, so ctrl-1/ctrl-2 name them) and a SHOTS/ tree holding only
# this boot's PNG. GOVAULT/VAULT.BIN is deliberately KEPT: boot 12's minted
# hunter2 credential is the file this boot's lock curtain verifies.
vgate_assert 12 python-archive tools/gate/spec-support/go-dogfood.pyar assert-12-python-02

# ---------------------------------------------------------------------------
# M190f (#3241): the desk journey — the wave's five seat legs chained in ONE
# boot on the LIVE default seat, so the seams prove they compose: the paste
# menu opens while a toast badges another rail cell, the shot captures the
# real chrome, the menubar verb lands, and the curtain swallows input then
# releases it.
#
#   copy A -> copy B -> paste menu -> A lands -> screenshot -> PNG decodes
#   -> toast badge counts -> menu row fires its verb -> lock -> typed
#   input swallowed -> unlock -> input flows again
#
# Clients: GOEDIT (exec'd -u0 for CAP_CLIPBOARD — its ctrl-c write, the
# menu's forwarded ctrl-v, and the File>Save row all ride slots 38/39) and
# GOCLOCK (the toast poster — the same armed-countdown kind-12 path
# go-wm-hid run 22 badges on). The lock's credential is boot 12's own
# mint: GOVAULT wrote hunter2's VAULT.BIN onto this armed share and the
# seat reads the file itself (lockcurtain.go) — no GOVAULT client rides
# this boot, so the chain stays inside the proven envelope (seat + 2
# clients, GOMAXPROCS=1 like boot 09).
#
# Phase anchors, in fire order (every anchor is a guest-printed marker):
#
#   dogfood: seat            script a: `dui focus 0` + GOMAXPROCS +
#                            `clip alpha` — copy A, the OLDER ring entry —
#                            + exec -u0 GOEDIT.ELF /host/DESK.TXT (first
#                            tab, rail cell 0)
#   goedit: present          script b: exec GOCLOCK.ELF — second tab, its
#                            declare takes focus on landing
#   goclock: painted epoch=  chords 1: ctrl-1 x4 dwell re-asserting focus
#                            on cell 0 (the declare's steal beats a
#                            scripted burst — the boot-08 dwell rule),
#                            then b,e,t,a types, ctrl-a selects, and
#                            ctrl-c is copy B — the NEWER ring entry.
#                            Copy B lives in THIS batch, ahead of the
#                            summon: an in-batch app copy races the menu
#                            (the seat cannot observe a write the app
#                            has not completed — go-wm-hid run 20's own
#                            rule, and the v1 shape of this boot: the
#                            menu opened n=1 and the forwarded ctrl-v
#                            pasted B, not A), so the next phase anchors
#                            on the push, not on a sibling stroke.
#   cliphist push len=9      chords 2: ctrl-2 x4 dwell onto the clock,
#                            right,right walks world->stopwatch->timer,
#                            'e' opens the seconds entry, '5' + return
#                            arms the countdown (`goclock: timer armed
#                            5`), ctrl-1 x4 dwell hands focus back to
#                            GOEDIT, then the journey in one ordered
#                            burst — ctrl-shift-i opens the paste menu
#                            n=2, down picks the OLDER clip, return
#                            writes it through the typed slot-38 seam and
#                            the app's own ctrl-v lands A over the
#                            selection; ctrl-shift-3 photographs the
#                            composed scanout to /host/SHOTS; and
#                            f10,down,down,down,return fires File>Save
#                            (go-edit run 18's exact row). The 5 s timer
#                            fires INSIDE this batch: its toast posts to
#                            the unfocused GOCLOCK cell (`rail badge
#                            id=<clock> n=1`) while GOEDIT holds focus.
#   rail badge id=           pointer: PWR button -> Lock row. The curtain
#                            is summoned by CLICK, not chord, for one
#                            reason: ordering. The badge's n=1 and the
#                            lock chord would race — the toast's notify
#                            event and the queued keystrokes share the
#                            seat's one drain, so an armed pointer phase
#                            turns "the badge counts while the menu is
#                            up" into a proven `badge -> locked` order.
#                            The row and the chord call the same
#                            requestLock() (hid.go case "lock"), so the
#                            leg underneath is identical.
#   gotabwm: locked          input-string: two wrong passphrases and the
#                            right one, all typed at the curtain — the
#                            seat's sink holds kernel focus the whole
#                            time, so nothing hosted can print an input
#                            marker. GOEDIT's buffer is CLEAN post-save,
#                            which makes `goedit: dirty` the canary: any
#                            keystroke that leaked to the editor would
#                            re-print it under the curtain.
#   gotabwm: unlocked        input-key 'q' into the restored GOEDIT —
#                            the SECOND `goedit: dirty` is the
#                            input-flows-again proof; script c's echo is
#                            the run's end marker.
# ---------------------------------------------------------------------------
vgate_file script-13a.txt <<'EOF'
dui focus 0
set GOMAXPROCS=1
clip alpha
exec -u0 GOEDIT.ELF /host/DESK.TXT
EOF

vgate_file script-13b.txt <<'EOF'
exec GOCLOCK.ELF
EOF

vgate_file script-13c.txt <<'EOF'
echo rx-m190f-ok
EOF

# The file GOEDIT opens: five bytes so copy B's n= pins 9 (desk\n + beta)
# and the pasted A lands as n=5. The Save pin carries NO byte count:
# whether the forwarded ctrl-v splices over the still-live selection or
# inserts at the collapsed caret is app-scheduler timing, not contract —
# saved n=14 and saved n=5 are both observed honest outcomes (go-edit
# run 18 drops the count for the same reason). Share-root, not FLOW/ —
# boot 08 pins `gofiles: list /host/FLOW n=3`.
vgate_setup_python_archive tools/gate/spec-support/go-dogfood.pyar setup-06

vgate_run 13 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-13' \
    --script '$RUN_DIR/script-13a.txt' \
    --script-after 'dogfood: seat' \
    --script2 '$RUN_DIR/script-13b.txt' \
    --script2-after 'goedit: present' \
    --input-chords 'ctrl-1,ctrl-1,ctrl-1,ctrl-1,b,e,t,a,ctrl-a,ctrl-c' \
    --input-chords-after 'goclock: painted epoch=' \
    --input-chords2 'ctrl-2,ctrl-2,ctrl-2,ctrl-2,right,right,e,5,return,ctrl-1,ctrl-1,ctrl-1,ctrl-1,ctrl-shift-i,down,return,ctrl-shift-3,f10,down,down,down,return' \
    --input-chords2-after 'gotabwm: cliphist push mime=text/plain len=9 ' \
    --pointer-virtio '338,702,c;308,675,c' \
    --pointer-virtio-after 'gotabwm: rail badge id=' \
    --input-string $'nope\nbadpass\nhunter2\n' \
    --input-string-after 'gotabwm: locked' \
    --input-key 12 \
    --input-key-after 'gotabwm: unlocked' \
    --script3 '$RUN_DIR/script-13c.txt' \
    --script3-after 'gotabwm: unlocked' --script3-delay 5 \
    --script-expect 'rx-m190f-ok' --timeout 300

# The LIVE default seat, restored-empty: no starter GOSH, no demo
# choreography, no persisted wm row.
vgate_assert 13 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 13 serial-contains 'gotabwm: mode live'
vgate_assert 13 serial-contains 'dogfood: seat'
vgate_assert 13 serial-absent 'gotabwm: mode demo'
vgate_assert 13 serial-absent 'dogfood: gosh'

# --- the two tabs -----------------------------------------------------------
vgate_assert 13 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 13 serial-contains 'goedit: read /host/DESK.TXT n=5'
vgate_assert 13 serial-contains 'goedit: declare accepted'
vgate_assert 13 serial-contains 'goedit: present'
vgate_assert 13 serial-contains 'exec: loaded GOCLOCK.ELF'
vgate_assert 13 serial-contains 'goclock: open id='
vgate_assert 13 serial-contains 'goclock: painted epoch='
vgate_assert 13 serial-contains 'gotabwm: rail n=2'

# --- leg 1: copy A -> copy B -> paste menu -> A lands ------------------------
# The monitor's `clip alpha` is the older clip (observed through the
# seat's CLIP_IN/poll path); GOEDIT's ctrl-c of the selected 9 bytes is
# the newer. The menu opens n=2, down reaches i=1 = A, and Enter's
# slot-38 write + forwarded ctrl-v lands 'alpha' over the selection.
vgate_assert 13 serial-contains 'clip: stored 5 bytes'
vgate_assert 13 serial-contains 'gotabwm: cliphist push mime=text/plain len=5 '
vgate_assert 13 serial-contains 'goedit: copy n=9'
vgate_assert 13 serial-contains 'gotabwm: cliphist push mime=text/plain len=9 '
vgate_assert 13 serial-contains 'gotabwm: clipmenu open n=2'
vgate_assert 13 serial-contains 'gotabwm: clipmenu pick i=1 mime=text/plain '
vgate_assert 13 serial-contains 'gotabwm: clipmenu paste id='
vgate_assert 13 serial-contains 'gotabwm: clipmenu dismiss'
vgate_assert 13 serial-contains 'goedit: paste n=5'
vgate_assert 13 serial-absent 'gotabwm: clipmenu empty'
vgate_assert 13 serial-absent 'gotabwm: clipmenu paste refuse'

# --- leg 2: the seat photographs the scanout ---------------------------------
vgate_assert 13 serial-contains 'gotabwm: shot saved /host/SHOTS/SHOT-'
vgate_assert 13 serial-contains ' mode=full w=1280 h=720 bytes='
vgate_assert 13 serial-contains 'gotabwm: notify id=0 shot SHOT-'
vgate_assert 13 serial-count 'gotabwm: shot saved ' 1
vgate_assert 13 serial-absent 'gotabwm: shot refused'

# --- leg 3: the toast badges the unfocused rail cell --------------------------
vgate_assert 13 serial-contains 'goclock: timer armed 5'
vgate_assert 13 serial-contains 'goclock: fired timer'
vgate_assert 13 serial-contains 'timer done'
vgate_assert 13 serial-contains 'gotabwm: rail badge id='

# --- leg 4: the menubar row fires its verb ------------------------------------
vgate_assert 13 serial-contains 'goedit: menu open'
vgate_assert 13 serial-contains 'goedit: menu Save'
vgate_assert 13 serial-contains 'goedit: saved /host/DESK.TXT'

# --- leg 5: lock -> typed input swallowed -> unlock ----------------------------
# The PWR-row summon: open on the button's down edge, the row's click
# dismisses and calls the same requestLock the chord rides.
vgate_assert 13 serial-contains 'gotabwm: power open'
vgate_assert 13 serial-contains 'gotabwm: power dismiss'
vgate_assert 13 serial-contains 'gotabwm: locked'
vgate_assert 13 serial-count 'gotabwm: unlock failed' 2
vgate_assert 13 serial-contains 'gotabwm: unlocked'
vgate_assert 13 serial-absent 'gotabwm: lock refused'
# dirty prints once per clean->dirty transition: once typing 'beta', and
# once on the post-unlock 'q' — the buffer the menubar Save cleaned.
vgate_assert 13 serial-count 'goedit: dirty' 2
vgate_assert 13 serial-contains 'rx-m190f-ok'

# The pointer phase is exactly the two PWR clicks — none of the
# content-lane pointer paths ran: no rail-click (the badge was raised by
# a toast, not a focus click), no tty selection, no drag.
vgate_assert 13 serial-absent 'gotabwm: rail-click'
vgate_assert 13 serial-absent 'dui: term sel'
vgate_assert 13 serial-absent 'gotabwm: drag'
vgate_assert 13 serial-absent '[EXC] parking:'
vgate_assert 13 serial-absent 'exited status=139'

# M123e (#2579): no serial-only refusals in this boot either.
vgate_assert 13 python-archive tools/gate/spec-support/go-dogfood.pyar assert-13-python-01

# The journey as ONE ordered chain. The seat queue is the spine: the
# clipmenu's open->pick->paste, the shot's save and the PWR pair all print
# inside the seat's own drain, so they pin against each other in batch
# order. App-side markers pin only against their own causes — `goedit:
# paste` follows the menu's delivery, `goclock: fired timer` follows its
# arm, `goedit: saved` follows the row's fire — never against the seat's
# stream (the M121e rule: each side drains its own queue). The badge ->
# PWR -> locked order is phase-anchored, not a race: the pointer batch
# fires only after the host sees `rail badge id=`.
vgate_assert 13 python-archive tools/gate/spec-support/go-dogfood.pyar assert-13-python-02

# The PNG leg: the share's SHOT-*.png is a real decode — signature, IHDR
# at the scanout's shape, zlib inflate, the four filter kinds undone —
# and the decoded field is NOT one flat color (the rail, the menubar
# chrome and the hosted window are on it). Byte-equality against the
# framebuffer is boot 10's own leg and stays there.
vgate_assert 13 python-archive tools/gate/spec-support/go-dogfood.pyar assert-13-python-03
