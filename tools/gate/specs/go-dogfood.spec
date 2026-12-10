# go-dogfood.spec — daily-driver acceptance on the default Go seat; no wm override.
# Boots are phase-gated on guest markers so serial order is evidence, not scheduler order.
# The runner has only three command phases per boot; two client Go runtimes per boot stay inside the seat's proven envelope.
# App `dogfood:{gosh,note,calc}` markers mean only declare-ack; hosting truth is the seat's `gotabwm: tab open id=` count (two per boot) plus `dogfood: ok`.
# WEB must attach with WM_RPC kind 5; an undeclared browser is overpainted by the seat desktop.
# Boot 09 is intentionally keyboard-only: adding pointer input invalidates its proof and the pinned absence of pointer-produced markers.
# STARTUP.SH is shared because serial line-length/console staging constraints make it the only safe path for long terminal input.
# exec-order: assert-proven — terminal echoes are forwarded only after program/seat output.

vgate_name go-dogfood "issue #1528 M69a: the DEFAULT Go seat hosts the daily-driver beat (GOSH+NOTE, then GOCALC+WEB) with ordered guest-printed dogfood: markers"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

# The negative remains covered by live-roadpops boot 01: a share without GOTABWM completes under
# --timeout 30, prints the bounded splash timeout AND '(shim compositing)', and captures the
# returned Road Pops terminal.

# boot 01: the shell and the editor on the default seat
vgate_file script-01a.txt <<'EOF'
dui focus 0
EOF

vgate_file script-01b.txt <<'EOF'
exec NOTE.ELF
EOF

# Phase 3 waits on the seat's `dogfood: ok` (host-done), so the beat slice has finished before
# the run ends; the end marker itself is script-owned.
vgate_file script-01c.txt <<'EOF'
echo rx-dogfood-01-ok
EOF

# A daily session never stages this file and gets the live seat (go-wm-seat run 05 proves that
# path end to end).
vgate_setup_python_archive tools/gate/spec-support/common.pyar seed-gotabwm-demo

vgate_setup_python_archive tools/gate/spec-support/go-dogfood.pyar setup-02

# Two destinations because a paste never overwrites: the SECOND notice needs a copy that
# succeeds, and the same file cannot be pasted twice into one dir.
vgate_setup_python_archive tools/gate/spec-support/go-dogfood.pyar setup-03
# The named non-failure classes (pre-UI init, seat->app protocol acks, capability vocabulary,
# receipts) are documented in the helper -- listed, never silently swallowed.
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
vgate_assert 01 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 01 serial-contains 'gotabwm: registered'
vgate_assert 01 serial-contains 'gotabwm: seat-taken'
vgate_assert 01 serial-contains 'dogfood: seat'
vgate_assert 01 serial-contains 'text: boot banner presented'
vgate_assert 01 serial-contains 'gotabwm: first-boot workspace'
vgate_assert 01 serial-contains 'gosh: prompt'
vgate_assert 01 serial-absent 'splash: seat present not observed within 3s'

# GOSH, HOSTED as a GOTABWM tab (not Zig TABWM)
vgate_assert 01 serial-contains 'gosh: ready'
vgate_assert 01 serial-contains 'gotabwm: rpc declare id='
vgate_assert 01 serial-contains 'gosh: declare accepted'
vgate_assert 01 serial-contains 'dogfood: gosh'
vgate_assert 01 serial-contains 'gotabwm: tab open id='
vgate_assert 01 serial-contains 'gotabwm: host focus id='
vgate_assert 01 serial-contains 'gotabwm: host view id='

# NOTE, the same seat, the same strip
vgate_assert 01 serial-contains 'exec: loaded NOTE.ELF'
vgate_assert 01 serial-contains 'note: tab-aware (full-viewport)'
vgate_assert 01 serial-contains 'dogfood: note'

# the slice's own close, then the run's end marker
vgate_assert 01 serial-contains 'gotabwm: host done'
vgate_assert 01 serial-contains 'dogfood: ok'
vgate_assert 01 serial-contains 'rx-dogfood-01-ok'
vgate_assert 01 serial-count 'gotabwm: tab open id=' 2
# NOT `serial-absent 'tabwm: registered'`: that is a SUBSTRING match (grep -F) and `gotabwm:
# registered` contains it, so the assert could never pass.
vgate_assert 01 serial-absent 'wm: autostart tabwm'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'

# The order, at LINE START (a staged line that merely contains a marker cannot satisfy it -- the
# same reason go-sh.spec anchors its typed markers).
vgate_assert 01 python-archive tools/gate/spec-support/go-dogfood.pyar assert-01-python-01

vgate_assert 01 python-archive tools/gate/spec-support/go-dogfood.pyar assert-01-python-02

# Boot 01 must not have left a `wm` row behind: the moment it does, boot 02 tests the SETTING
# while every assert it makes still passes.
vgate_assert 01 python-archive tools/gate/spec-support/go-dogfood.pyar assert-01-python-03

vgate_assert 01 python-archive tools/gate/spec-support/go-dogfood.pyar assert-01-python-04

vgate_assert 01 python-archive tools/gate/spec-support/go-dogfood.pyar assert-01-python-05

# boot 02: the calculator and the browser on the same default seat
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

# GOCALC, hosted
vgate_assert 02 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 02 serial-contains 'gotabwm: rpc declare id='
vgate_assert 02 serial-contains 'gocalc: declare accepted'
vgate_assert 02 serial-contains 'dogfood: calc'

# WEB shows a page, on the seat's own strip
vgate_assert 02 serial-contains 'exec: loaded WEB.ELF'
vgate_assert 02 serial-contains 'web: url /host/DOGFOOD.HTML'
vgate_assert 02 serial-contains 'web: parse nodes='
vgate_assert 02 serial-contains 'web: layout blocks='
vgate_assert 02 serial-contains 'web: paint items='
vgate_assert 02 serial-contains 'dogfood: page'
vgate_assert 02 serial-contains 'web: ready'
vgate_assert 02 serial-contains 'gotabwm: rpc attach id='
vgate_assert 02 serial-contains 'gotabwm: tab open id='

vgate_assert 02 serial-contains 'gotabwm: host done'
vgate_assert 02 serial-contains 'dogfood: ok'
vgate_assert 02 serial-contains 'rx-dogfood-02-ok'
vgate_assert 02 serial-count 'gotabwm: tab open id=' 2
vgate_assert 02 serial-absent 'wm: autostart tabwm'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'

vgate_assert 02 python-archive tools/gate/spec-support/go-dogfood.pyar assert-02-python-01

# Same neutralization for boot 03: boot 02's [Calc, web] file would otherwise re-exec a real
# GOCALC.ELF into the GOSH pixel boot — an extra hosted tab the scanout assert was never written
# around.
vgate_assert 02 python-archive tools/gate/spec-support/go-dogfood.pyar assert-02-python-02

vgate_assert 02 python-archive tools/gate/spec-support/go-dogfood.pyar assert-01-python-05

# boot 03: the shell tab's PIXELS on the default seat
# What the marker asserts is the geometry, not just "it ran": GOSH declares full-viewport, so
# its window is the whole scanout, and the kernel draws a window-bound terminal's grid starting
# at its title-band height (16 device rows).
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

# Scale the capture (the window capture is 2x the 1280x720 scanout) instead of pinning counts to
# one backing scale, and count only GREEN-dominant pixels: the probe window's chrome that used
# to occupy this band is white-on-grey, so a chrome-green tint cannot pass this by accident.
vgate_assert 03 snapshot-archive 'screen-03-after' tools/gate/spec-support/go-dogfood.pyar assert-03-snapshot-01

# A restored row is re-execed on the next boot; between-run cleanup must leave an empty v2 SESSION.TABS so later boots do not spawn unplanned live apps.
vgate_assert 03 python-archive tools/gate/spec-support/go-dogfood.pyar assert-03-python-01

vgate_assert 03 python-archive tools/gate/spec-support/go-dogfood.pyar assert-01-python-05

# boot 04: THE ACCEPTANCE
# Geometry was NEVER the blocker: observed serial-04 had the press forwarded (`gotabwm: ptr` x7)
# with zero sel markers because CHARMHELLO's fullscreen face sat TOPMOST and its mouse capture
# (?1000/?1006) makes mouseOwnsAt true there — mouse reports, never selection (`tty: paste 0
# bytes`).
vgate_file STARTUP.SH <<'EOF'
echo echo aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
echo clear
echo echo ┌─┐你 ppppppppppppppppppppppppppppppppppppppppppppppppppppppp
echo echo bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
echo echo cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc
EOF

vgate_setup_python_archive tools/gate/spec-support/go-dogfood.pyar setup-05

vgate_file script-04a.txt <<'EOF'
set GOMAXPROCS=1
exec NOTE.ELF
echo m73z-stage1
EOF

# script-04b fires 2 s after `charmhello: size 64x23`: tty counters read after the clear+redraw
# burst (c), the registry dump (geometry evidence), then the lower for (e) — last, so the
# capture happens after it.
vgate_file script-04b.txt <<'EOF'
tty
dui
dui lower 4
EOF

# script-04c fires at `goterm: prompt`: CHARMHELLO must be ON the strip before the 16-tick
# single-tab countdown closes GOTERM (observed r7: `host close id=3` mid-drag).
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

# the manifest the launcher read, and what it read
# GOCALC's own row above is deliberately still v1 (four fields, no `v=`) — a row that declares
# no trailing field must be able to stay one, and this is that pin.
vgate_assert 04 share-contains APPS.TXT 'NOTE.ELF | Text Editor | n | dock=true | v=2 | opens=text'
vgate_assert 04 share-contains APPS.TXT 'WEB.ELF | Web | w | dock=true | v=2 | caps=file,window,net | opens=http,https'
vgate_assert 04 python-archive tools/gate/spec-support/go-dogfood.pyar assert-04-python-01

# (a) the docked Terminal entry opens through the launcher
vgate_assert 04 serial-contains 'gotabwm: tab close id='
vgate_assert 04 serial-contains 'launcher open n='
vgate_assert 04 serial-contains 'launcher filter q=term n=2'
vgate_assert 04 serial-contains 'launcher exec GOTERM.ELF'
vgate_assert 04 serial-contains 'goterm: open id='
vgate_assert 04 serial-contains 'goterm: attached'
vgate_assert 04 serial-contains 'goterm: ready'
vgate_assert 04 serial-contains 'goterm: prompt'

# (b) the staged rows selected, copied, pasted, and ran
vgate_assert 04 serial-contains 'dui: term sel begin'
vgate_assert 04 serial-contains 'dui: term sel end'
vgate_assert 04 serial-contains 'gotabwm: rail-click id=3'
# Strip = {3,4}: next = 4. --input-key 15 waits on THIS marker, so `r`'s kernel delivery sees
# focus=4 — the drain-race fix above.
vgate_assert 04 serial-contains 'gotabwm: alt-tab id=4'
vgate_assert 04 serial-contains 'tty: paste '
vgate_assert 04 serial-contains 'goterm: line echo aaa'
vgate_assert 04 serial-contains 'goterm: done status=0'

# (d) the resize seam: new cells + repaint
vgate_assert 04 serial-contains 'exec: loaded CHARMHELLO.ELF'
vgate_assert 04 serial-contains 'charmhello: open id='
vgate_assert 04 serial-contains 'charmhello: ready'
vgate_assert 04 serial-contains 'charmhello: size 80x40'
vgate_assert 04 serial-contains 'charmhello: size 64x23'
vgate_assert 04 serial-contains 'dui lower: lowered=4'
vgate_assert 04 serial-contains 'charmhello: repainted'
vgate_assert 04 serial-absent 'keyboard resize failed'

vgate_assert 04 serial-count 'gotabwm: tab open id=' 2
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'

# THE acceptance chain, in order, with the three cross-card pins: (b) the paste carries >256 B
# INCLUDING row2's 12 rune bytes (floor 270: the serial console cannot emit wide glyphs at all —
# observed serial-04: ZERO occurrences of the box rune in the whole log — so the glyph proof is
# (e)'s pixels, not a line-echo marker).
vgate_assert 04 python-archive tools/gate/spec-support/go-dogfood.pyar assert-04-python-02

# (e) THE pixel proof: the pasted line's cells at the END of the run
# GOTERM declares full-viewport (kind 8) and the kernel draws a window terminal's grid from its
# 16-row title band, so the row's first 80 cells sit at device y16..31, x from 0 (the geometry
# boot 03's prompt pin proved for the same seat shape).
vgate_assert 04 snapshot-archive 'screen-04-after' tools/gate/spec-support/go-dogfood.pyar assert-04-snapshot-01

vgate_assert 04 python-archive tools/gate/spec-support/go-dogfood.pyar assert-01-python-05

vgate_assert 04 python-archive tools/gate/spec-support/go-dogfood.pyar assert-04-python-04

# boot 05: notify -> do-not-disturb ON -> notify HELD -> history holds both
# Every stage is caused by a marker the guest printed, never by a delay: gotabwm: win focus
# script a: `dui focus 0` hands focus away from the seat's startup probe (boot 01's own first
# phase). gosh: prompt script b: GOFILES on the second slot, at the fixture tree, under `set
# GOMAXPROCS=1` like every app in boots 01-04.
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

vgate_assert 05 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 05 serial-contains 'gotabwm: mode live'
vgate_assert 05 serial-absent 'gotabwm: mode demo'
vgate_assert 05 serial-contains 'gotabwm: first-boot workspace'
vgate_assert 05 serial-contains 'gosh: prompt'
vgate_assert 05 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 05 serial-contains 'gofiles: declare accepted'
# The sender's half: both copies completed, and the notice sent under DND was ACKED (`notify
# sent`): the seat still answers, so the app cannot tell the user is away.
vgate_assert 05 serial-contains 'gofiles: cd /host/NOTIFY/DIR1'
vgate_assert 05 serial-contains 'gofiles: cd /host/NOTIFY/DIR2'
vgate_assert 05 serial-count 'gofiles: pasted SOURCE.TXT' 2
vgate_assert 05 serial-contains 'gofiles: notify sent copied SOURCE.TXT'
vgate_assert 05 serial-contains 'gotabwm: notify id='
vgate_assert 05 serial-contains 'gotabwm: notify paint id='
vgate_assert 05 serial-contains 'gotabwm: notify center open'
vgate_assert 05 serial-contains 'gotabwm: notify dnd=on via=seat persisted=1'
vgate_assert 05 serial-contains 'gotabwm: notify held id='
vgate_assert 05 serial-contains 'gotabwm: notify history write n=1'
vgate_assert 05 serial-contains 'gotabwm: notify history write n=2'
vgate_assert 05 serial-absent 'gotabwm: notify history write fail'
vgate_assert 05 serial-absent 'gotabwm: notify history bad'
vgate_assert 05 share-contains SETTINGS.TXT 'notify_dnd=on'
vgate_assert 05 serial-absent 'wm: autostart tabwm'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'
vgate_assert 05 serial-contains 'rx-dogfood-05-ok'

# The chain as an ORDERING check, and the "not shown" half: exactly ONE toast was ever queued
# and painted (the one before DND), the second notice reached the seat AFTER DND was on and was
# held, and the held line names the same sender the toast did.
vgate_assert 05 python-archive tools/gate/spec-support/go-dogfood.pyar assert-05-python-01

# The bytes are also kept for boot 06, which must leave them untouched.
vgate_assert 05 python-archive tools/gate/spec-support/go-dogfood.pyar assert-05-python-02

vgate_assert 05 python-archive tools/gate/spec-support/go-dogfood.pyar assert-01-python-05

# boot 06: restart -> DND still on, both notices still there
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
vgate_assert 06 serial-contains 'gotabwm: notify dnd=on via=boot'
vgate_assert 06 serial-contains 'gotabwm: notify history restore n=2'
vgate_assert 06 serial-absent 'gotabwm: notify history bad'
vgate_assert 06 serial-absent 'gotabwm: notify history healed'
vgate_assert 06 serial-contains 'gotabwm: notify center open'
vgate_assert 06 serial-contains 'gotabwm: notify center paint'
vgate_assert 06 serial-contains 'gotabwm: notify dnd=off via=seat persisted=1'
vgate_assert 06 share-contains SETTINGS.TXT 'notify_dnd=off'
vgate_assert 06 share-equals NOTIFY.HIST notify-hist-05.bin
vgate_assert 06 serial-absent 'gotabwm: notify history write'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 serial-absent 'exited status=139'
vgate_assert 06 serial-contains 'rx-dogfood-06-ok'

vgate_assert 06 python-archive tools/gate/spec-support/go-dogfood.pyar assert-06-python-01

# Geometry is notifyCenterRect(1280,720) = (380, 180, 520, 360); row i's source line is at y =
# 180+30+34i+2 and its text at +16; the control is at (682, 180, 176, 30).
vgate_assert 06 snapshot-archive 'snap-06-*.raw' tools/gate/spec-support/go-dogfood.pyar assert-06-snapshot-01

# SESSION.TABS left by any earlier seat close must not survive into it
vgate_assert 06 python-archive tools/gate/spec-support/go-dogfood.pyar assert-06-python-02

vgate_assert 06 python-archive tools/gate/spec-support/go-dogfood.pyar assert-01-python-05

# `rec done` is the mode's terminal marker -- it prints on EVERY path (wrote, refused, stopped),
# so a refusal can never stall the run.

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
vgate_assert 07 serial-contains 'gosound: rec secs=1 out=/host/GOSOUND/dogfood.wav'
vgate_assert 07 serial-contains 'gosound: open id='
# The honest outcome: slot 91 reports no usable capture source and slot 92 answers ENXIO -- zero
# frames is a refusal, never a short read.
vgate_assert 07 serial-contains 'gosound: cap ready=0'
vgate_assert 07 serial-contains 'gosound: rec refused ENXIO at=0 of=96000'
vgate_assert 07 serial-contains 'gosound: rec done'
vgate_assert 07 serial-absent 'gosound: rec wrote'
vgate_assert 07 serial-absent 'gosound: rec level='
vgate_assert 07 serial-contains 'rx-dogfood-07-ok'
vgate_assert 07 serial-absent '[EXC] parking'
vgate_assert 07 serial-absent 'exited status=139'

# A refused record leaves nothing behind on the share -- the guest's file channel is the second
# reporter and its silence must agree with serial.
vgate_assert 07 python-archive tools/gate/spec-support/go-dogfood.pyar assert-07-python-01

# A consented host lands a file the host re-verifies byte for byte; a denied host prints the
# bounded ETIMEDOUT and the share stays empty -- never a hang, never a truncated WAV.
vgate_assert 07 python-archive tools/gate/spec-support/go-dogfood.pyar assert-07-python-02

vgate_assert 07 python-archive tools/gate/spec-support/go-dogfood.pyar assert-07-python-03

# Row/cell geometry: same seat as go-drag — rail 22, hosted window starts y=22, cell 8x16.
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

vgate_assert 08 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 08 serial-contains 'gotabwm: mode live'
vgate_assert 08 serial-absent 'gotabwm: mode demo'
vgate_assert 08 serial-absent 'wm: autostart tabwm'
vgate_assert 08 serial-absent 'dogfood: gosh'

# the seeded clipboard (script a) and the two tabs
vgate_assert 08 serial-contains 'clip: stored 8 bytes'
vgate_assert 08 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 08 serial-contains 'gofiles: declare accepted'
vgate_assert 08 serial-contains 'gofiles: list /host/FLOW n=3'
vgate_assert 08 serial-contains 'gofiles: ready'
vgate_assert 08 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 08 serial-contains 'goedit: read /host/FLOW/SEL.TXT n=17'
vgate_assert 08 serial-contains 'goedit: present'

# the chords burst: split, publish, read, save-as
vgate_assert 08 serial-contains 'gotabwm: split v'
vgate_assert 08 serial-contains 'x=640 y=22 w=640 h=670'
vgate_assert 08 serial-contains 'goedit: selpub n=17'
vgate_assert 08 serial-contains 'gotabwm: sel pub id='
vgate_assert 08 serial-contains 'goedit: paste n=8'
vgate_assert 08 serial-contains 'goedit: pick save /host/FLOW/'
vgate_assert 08 serial-contains 'goedit: saved /host/FLOW/'
vgate_assert 08 serial-absent 'goedit: pick cancel'
vgate_assert 08 serial-contains 'gofiles: watch created '
vgate_assert 08 python-archive tools/gate/spec-support/go-dogfood.pyar assert-08-python-01

# the drag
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

# Open With -> GOVIEW.ELF (the 'o' handler list)
vgate_assert 08 serial-contains 'gofiles: open with PIC.PNG type=image candidates=3'
vgate_assert 08 serial-contains 'gofiles: open chose PIC.PNG type=image handler=GOVIEW.ELF'
vgate_assert 08 serial-contains 'gofiles: open launched PIC.PNG handler=GOVIEW.ELF pid='
vgate_assert 08 serial-absent 'gofiles: open launch refused'
vgate_assert 08 serial-contains 'gview: loaded PIC.PNG 160x120'
vgate_assert 08 serial-contains 'gview: ready'

# the typed write
vgate_assert 08 serial-contains 'gview: copy mime=image/png n=420'
vgate_assert 08 serial-absent 'gview: copy refuse'

# publish -> middle-click -> GOTERM consumes
vgate_assert 08 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 08 serial-contains 'goterm: ready'
vgate_assert 08 serial-contains 'gotabwm: sel paste id='
vgate_assert 08 serial-contains 'goterm: sel-paste n=17'
vgate_assert 08 serial-contains 'goterm: line echo sel-live-ok'
vgate_assert 08 serial-contains 'goterm: done status=0'
vgate_assert 08 serial-count 'gotabwm: tab open id=' 4
vgate_assert 08 serial-absent '[EXC] parking:'
vgate_assert 08 serial-absent 'exited status=139'

vgate_assert 08 python-archive tools/gate/spec-support/go-dogfood.pyar assert-08-python-02

# Same palette rule as boot 03's pin: count only GREEN-dominant pixels so a painted ghost or
# plate cannot pass by accident.
vgate_assert 08 snapshot-archive 'snap-08-*.raw' tools/gate/spec-support/go-dogfood.pyar assert-08-snapshot-01

vgate_assert 08 python-archive tools/gate/spec-support/go-dogfood.pyar assert-08-python-03

# The batch order is load-bearing; `gotabwm: rail n=3` is not a usable anchor because markRail dedupes and composite paints can starve behind the chord backlog.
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

# The three plate snaps arm on `launcher presented`, never the open/filter markers: those print
# BEFORE the palette's present (the markers are state, not pixels), and under the staged copy
# freezes the frame at service time — an armed-but-pre-paint request ships the desktop that was
# up when the marker printed ("not the plate", observed 2026-11-01).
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

vgate_assert 09 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 09 serial-contains 'gotabwm: mode live'
vgate_assert 09 serial-absent 'gotabwm: mode demo'
vgate_assert 09 serial-absent 'dogfood: gosh'

# the two exec'd tabs
vgate_assert 09 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 09 serial-contains 'goterm: declare accepted'
vgate_assert 09 serial-contains 'goterm: ready'
vgate_assert 09 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 09 serial-contains 'goedit: declare accepted'
vgate_assert 09 serial-contains 'goedit: present'
vgate_assert 09 serial-contains 'gotabwm: rail n=2'

# the typed run: the seat saw the keys, the buffer went dirty
vgate_assert 09 serial-contains 'gotabwm: key'
vgate_assert 09 serial-contains 'goedit: dirty'

# leg: '?' opens the registry-fed overlay; Esc closes it
vgate_assert 09 serial-contains 'goedit: hints n=44'
vgate_assert 09 serial-contains 'goedit: hints row ctrl+shift+p summon the command palette'
vgate_assert 09 serial-contains 'goedit: hints row ctrl+z dispatch undo'
vgate_assert 09 serial-contains 'goedit: hints close'

# leg: ctrl+z routed to the focused tab; the ring reverted
vgate_assert 09 serial-contains 'gotabwm: undo id='
vgate_assert 09 serial-contains 'goedit: undo n=0'
vgate_assert 09 serial-absent 'goedit: undo none'
vgate_assert 09 serial-contains 'goedit: empty '

# legs: move pair, pin, close, reopen
vgate_assert 09 serial-count 'gotabwm: reorder ' 2
vgate_assert 09 serial-contains 'gotabwm: pin id='
vgate_assert 09 serial-contains 'gotabwm: host close id='
vgate_assert 09 serial-contains 'gotabwm: tab close id='
# `gotabwm: close` is NOT pinnable here -- that marker is the seat's bounded-loop exit line, and
# this boot's seat is live mode (mode demo absent above), whose loop never ends before the
# runner's hard vm.stop.
vgate_assert 09 serial-contains 'goedit: close'
vgate_assert 09 serial-contains 'gotabwm: reopen GOEDIT.ELF'
vgate_assert 09 serial-absent 'gotabwm: reopen missing '

# leg: palette open -> subsequence filter -> exec
vgate_assert 09 serial-contains 'gotabwm: palette open n='
vgate_assert 09 serial-contains 'gotabwm: palette filter q=sett n='
vgate_assert 09 serial-contains 'gotabwm: palette exec GOSET.ELF'
vgate_assert 09 serial-contains 'gotabwm: palette dismiss'
# The plate's presented-frame receipt — the snapshot arm above keys on this line, never on the
# open marker: a frame carrying the plate exists on the scanout only after a composite actually
# presented it.
vgate_assert 09 serial-contains 'gotabwm: launcher presented'
vgate_assert 09 serial-absent 'gotabwm: palette missing '
vgate_assert 09 serial-absent 'gotabwm: palette empty'
vgate_assert 09 serial-contains 'verdict=measured name=GOSET.ELF'
vgate_assert 09 serial-contains 'goset: declare accepted'
vgate_assert 09 serial-contains 'goset: open id='

# the landing: both async declares made their own receipts
# GOSET's declare/ready/open lines are its hosted proof; the reopened GOEDIT's `state restored`
# is the reopen's -- it can only print on the LIFO's re-exec path, never on a fresh exec.
vgate_assert 09 serial-contains 'goset: ready '
vgate_assert 09 serial-contains 'goset: present'
vgate_assert 09 serial-contains 'goedit: state restored'
vgate_assert 09 serial-count 'goedit: declare accepted' 2
vgate_assert 09 serial-count 'gotabwm: tab open id=' 4
vgate_assert 09 serial-contains 'gotabwm: live steady tabs='
vgate_assert 09 serial-contains 'rx-m121f-ok'

# leg: the badge's transition lines
vgate_assert 09 serial-contains 'gotabwm: focus scope=seat'
vgate_assert 09 serial-contains 'gotabwm: focus scope=term title=Term'
vgate_assert 09 serial-contains 'gotabwm: focus scope=app title=Edit'

# zero-pointer proof
vgate_assert 09 serial-absent 'gotabwm: rail-click'
vgate_assert 09 serial-absent 'dui: term sel'
vgate_assert 09 serial-absent 'gotabwm: drag'

vgate_assert 09 serial-absent '[EXC] parking:'
vgate_assert 09 serial-absent 'exited status=139'

vgate_assert 09 python-archive tools/gate/spec-support/go-dogfood.pyar assert-01-python-05

vgate_assert 09 python-archive tools/gate/spec-support/go-dogfood.pyar assert-09-python-02

# The badge's serial order, as an ordered subsequence (extra lines are legal -- GOTERM's retitle
# can re-report, and the two trailing declares race): boot seat -> GOTERM's declare (term) ->
# GOEDIT's declare (app) -> the close landing on term (the only other tab).
vgate_assert 09 python-archive tools/gate/spec-support/go-dogfood.pyar assert-09-python-03

# Surface + 34.2% field = 81.7% palette fill across two runs
# The finished plate is TWO-TONE: the filter field and row cells fill #192127 inside the Surface
# plate, so a completed paint holds Surface under half the strip (observed 47.5% deterministic
# geometry, not a mid-paint capture; a mid-paint frame actually inflates Surface, which is what
# let the old single-fill bound pass once by accident).
vgate_assert 09 python-archive tools/gate/spec-support/go-dogfood.pyar assert-09-python-04

vgate_assert 09 python-archive tools/gate/spec-support/go-dogfood.pyar assert-09-python-05

# Rows 360 and 600 sit above the bottom chrome band (y 692..712) that the shot's own toast and
# the ticking clock can repaint between the read and the armed frame, so a match is a
# byte-equality claim, never a tolerance.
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

vgate_assert 10 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 10 serial-contains 'gotabwm: mode live'
vgate_assert 10 serial-contains 'dogfood: seat'
vgate_assert 10 serial-contains 'gosh: prompt'

vgate_assert 10 serial-contains 'gotabwm: shot saved /host/SHOTS/SHOT-'
vgate_assert 10 serial-contains ' mode=full w=1280 h=720 bytes='
vgate_assert 10 serial-contains 'gotabwm: notify id=0 shot SHOT-'
vgate_assert 10 serial-contains 'gotabwm: notify paint id=0'
vgate_assert 10 serial-count 'gotabwm: shot saved ' 1
vgate_assert 10 serial-absent 'gotabwm: shot refused'

vgate_assert 10 python-archive tools/gate/spec-support/go-dogfood.pyar assert-10-python-01

# Both boots pass --screen: it arms the virtio-gpu the seat's WmctlRegister requires — headless
# the register answers ENXIO and no 'gosh: prompt' ever arrives, so these legs could never run
# green as first authored.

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
# The refusal is a UI-surface marker itself (the power row's name + serial); the refusal-pair
# audit must not flag it as serial-only.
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

vgate_assert 12 serial-contains 'exec: loaded GOVAULT.ELF'
vgate_assert 12 serial-contains 'govault: new vault'
vgate_assert 12 serial-contains 'govault: saved'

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

vgate_assert 12 python-archive tools/gate/spec-support/go-dogfood.pyar assert-12-python-02

# The curtain is summoned by CLICK, not chord, for one reason: ordering.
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

vgate_assert 13 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 13 serial-contains 'gotabwm: mode live'
vgate_assert 13 serial-contains 'dogfood: seat'
vgate_assert 13 serial-absent 'gotabwm: mode demo'
vgate_assert 13 serial-absent 'dogfood: gosh'

# the two tabs
vgate_assert 13 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 13 serial-contains 'goedit: read /host/DESK.TXT n=5'
vgate_assert 13 serial-contains 'goedit: declare accepted'
vgate_assert 13 serial-contains 'goedit: present'
vgate_assert 13 serial-contains 'exec: loaded GOCLOCK.ELF'
vgate_assert 13 serial-contains 'goclock: open id='
vgate_assert 13 serial-contains 'goclock: painted epoch='
vgate_assert 13 serial-contains 'gotabwm: rail n=2'

# leg 1: copy A -> copy B -> paste menu -> A lands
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

# leg 2: the seat photographs the scanout
vgate_assert 13 serial-contains 'gotabwm: shot saved /host/SHOTS/SHOT-'
vgate_assert 13 serial-contains ' mode=full w=1280 h=720 bytes='
vgate_assert 13 serial-contains 'gotabwm: notify id=0 shot SHOT-'
vgate_assert 13 serial-count 'gotabwm: shot saved ' 1
vgate_assert 13 serial-absent 'gotabwm: shot refused'

# leg 3: the toast badges the unfocused rail cell
vgate_assert 13 serial-contains 'goclock: timer armed 5'
vgate_assert 13 serial-contains 'goclock: fired timer'
vgate_assert 13 serial-contains 'timer done'
vgate_assert 13 serial-contains 'gotabwm: rail badge id='

# leg 4: the menubar row fires its verb
vgate_assert 13 serial-contains 'goedit: menu open'
vgate_assert 13 serial-contains 'goedit: menu Save'
vgate_assert 13 serial-contains 'goedit: saved /host/DESK.TXT'

# leg 5: lock -> typed input swallowed -> unlock
vgate_assert 13 serial-contains 'gotabwm: power open'
vgate_assert 13 serial-contains 'gotabwm: power dismiss'
vgate_assert 13 serial-contains 'gotabwm: locked'
vgate_assert 13 serial-count 'gotabwm: unlock failed' 2
vgate_assert 13 serial-contains 'gotabwm: unlocked'
vgate_assert 13 serial-absent 'gotabwm: lock refused'
vgate_assert 13 serial-count 'goedit: dirty' 2
vgate_assert 13 serial-contains 'rx-m190f-ok'

# The pointer phase is exactly the two PWR clicks — none of the content-lane pointer paths ran:
# no rail-click (the badge was raised by a toast, not a focus click), no tty selection, no drag.
vgate_assert 13 serial-absent 'gotabwm: rail-click'
vgate_assert 13 serial-absent 'dui: term sel'
vgate_assert 13 serial-absent 'gotabwm: drag'
vgate_assert 13 serial-absent '[EXC] parking:'
vgate_assert 13 serial-absent 'exited status=139'

vgate_assert 13 python-archive tools/gate/spec-support/go-dogfood.pyar assert-01-python-05

# The badge -> PWR -> locked order is phase-anchored, not a race: the pointer batch fires only
# after the host sees `rail badge id=`.
vgate_assert 13 python-archive tools/gate/spec-support/go-dogfood.pyar assert-13-python-02

vgate_assert 13 python-archive tools/gate/spec-support/go-dogfood.pyar assert-13-python-03
