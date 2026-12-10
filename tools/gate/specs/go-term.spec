# go-term.spec -- M58c (issue #1307) class-B gate: a Go terminal window opens
# over the existing /dev/tty seam, attaches selector 2, types a line, and
# closes, full-viewport inside Zig TABWM. M80j (#1726) also drives `exit`:
# the default `term_restart=stay` keeps the same window/fd, announces the
# shell status, and starts a second prompt before the harness closes it.
#
# user/go/term is a tabapp client: init -> declare (kind-8 WM_RPC) -> open
# /dev/tty -> sys_tty_attach(2, window_id) -> startup block through the tty
# (M73c #1627: startup contract banner, SETTINGS prompt load, history load,
# `goterm: ready`, first prompt painted by shlib's editor) -> injected
# keystrokes (ADR 0020 A5) feed editor.Feed, and each EvSubmit runs the line
# through shlib's Shell.RunLine -> a shell exit restarts the session (or
# closes it under term_restart=exit), and WIN_CLOSE detaches and exits.
# Zig TERM.BIN / SH.BIN are untouched; kernel untouched; no second renderer.
#
# M73c (#1627) execution proof: observed on the first reshaped run --
# WINDOWED tty bytes never reach serial (ADR 0020 selector 2 paints the
# window grid; only ConsoleLine lines are serial-observable), so output
# text (live-sh's `PWD=/data` shape) can never vouch for execution here.
# The proof is instead `goterm: done status=N`, printed by the app AFTER
# Shell.RunLine returned, carrying the engine's OWN status: the typed line
# `cd /data` yields status=0 only after host.Chdir verified the real
# directory (term's cd checks sys_dir_list, same as GOSH; `data/` is
# seeded in setup), and the negative control `cd /nosuchdir` yields a
# nonzero status -- so neither marker can come from a constant, an echo
# stub, or an unexecuted line. Chords are limited to characters both key
# tables map (`$`, `%`, `>` are unmapped in macKey/hidUsage -- observed in
# host/vm-runner main.swift), which is why the lines are cd forms typed
# over --input-chords.
#
# M149b (#2807) adds leg 02: OSC-8 hyperlinks — a sourced script paints an
# https and an ftp link, SGR mouse reports over ?1000/?1006 resolve the
# clicks against the app's own cell mirror, ftp refuses by name and https
# opens through mime.Open -> WEB.ELF; `term-profile` applies a seeded named
# profile into SETTINGS.TXT.
#
# Card #2927 adds legs 03/04: profiles cycle (`term-profile next`) and the
# save_state blob carries the active name — a seat snapshot under GOTABWM,
# then a restore boot that comes back in the same profile (serial markers
# and palette pixel probes on both halves).
#
# M154d (#2928) adds tagged legs d1/d2/d3: the daily loop, K=3 — an OSC 52
# "remote" copy read back by the monitor `clip`, a Ctrl+Shift+V bracketed
# paste (one edit, one Enter submit), a Ctrl+Shift+F kernel-search
# regression, then issue #3997's menubar-driven find/profile/restart
# control surface under the seat with leg 03's rail probe.
#
# Issue #3251 adds leg 05: notify-on-finish — a foreground command that ran
# past term_notify_seconds (default 5 s) while the tab was unfocused posts
# a vi.Notify toast naming it, its exit status and the duration; a focused
# tab or a fast command posts nothing.
#
# HOST PREREQUISITE (fails the gate honestly when missing):
#   bash tools/go/build-goterm.sh   ->  .build/go/GOTERM.ELF
#   bash tools/go/build-web.sh browser  ->  .build/go/WEB.ELF  (leg 02)
#   bash tools/go/build-gotabwm.sh  ->  .build/go/GOTABWM.ELF  (legs 03/04)
#
# exec-order: assert-proven -- the run ends on `rx-goterm-ok`, which only the
# script prints, and the stage gate that forwards the close waits on the app's
# own `goterm: restart` marker; a program that never ran, or one that echoed
# without executing, cannot pass (the two `goterm: done status=` markers
# carry engine-computed statuses 0 then nonzero, and the ordering python
# asserts the whole chain).

vgate_name go-term "issue #1307 M58c + #3251: a Go terminal attaches /dev/tty selector 2 in Zig TABWM on VZ; notify-on-finish toasts a >5s command that ended unfocused"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
tabwm
tabwm start
EOF

vgate_file script2.txt <<'EOF'
exec GOTERM.ELF
EOF

# The close is driven from the harness after the app's own `goterm: restart`
# marker, so the replacement session reached its prompt before teardown.
vgate_file script3.txt <<'EOF'
dui close 2
echo rx-goterm-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/go-term.pyar setup-01

vgate_run 01 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --input-chords 'c,d,space,/,d,a,t,a,return,c,d,space,/,n,o,s,u,c,h,d,i,r,return,e,x,i,t,return' \
    --input-chords-after 'goterm: prompt' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'goterm: restart' \
    --script-expect 'rx-goterm-ok' --timeout 240

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'tabwm: starting TABWM.BIN'
vgate_assert 01 serial-contains 'tabwm: registered'
vgate_assert 01 serial-contains 'tabwm: sidebar-rendered'
vgate_assert 01 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 01 serial-contains 'goterm: open id='
vgate_assert 01 serial-contains 'goterm: declare accepted'
vgate_assert 01 serial-contains 'goterm: tty'
vgate_assert 01 serial-contains 'goterm: attached'
# M73c: the shlib startup block announced itself before the first prompt.
vgate_assert 01 serial-contains 'goterm: ready'
# Prompt bytes went through /dev/tty so the kernel has something to paint.
vgate_assert 01 serial-contains 'goterm: prompt'
# The injected keystrokes reached the tty input queue and submitted two
# lines, each announced by the app AFTER the editor cut it, each finished
# with the engine-computed status AFTER RunLine returned.
vgate_assert 01 serial-contains 'goterm: line cd /data'
vgate_assert 01 serial-contains 'goterm: done status=0'
vgate_assert 01 serial-contains 'goterm: line cd /nosuchdir'
vgate_assert 01 serial-contains 'goterm: restart'
vgate_assert 01 serial-contains 'goterm: close'
vgate_assert 01 serial-contains 'goterm OK'
vgate_assert 01 serial-contains 'rx-goterm-ok'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'
# M81e2 (#1787): the history save, on the share. GOTERM calls
# shlib.SaveHistory on every submit through the SAME termHost.WriteFile the
# shell hook uses, so this is the second front-end's half of the card. The
# file must still carry the three seeded lines AND the typed ones (an append
# that replaced would drop the seeded body), and the sacrificial temp must
# not be beside it.
vgate_assert 01 python-archive tools/gate/spec-support/go-term.pyar assert-01-python-01
# THE execution proof + the whole chain in order: prompt, submit 1, its
# done marker with status=0 (host.Chdir verified /data -- `data/` is
# seeded), submit 2, its done marker with a NONZERO status (the negative
# control: the status is the engine's, not a constant), then the
# WIN_CLOSE teardown the harness only sends after the restart marker.
vgate_assert 01 python-archive tools/gate/spec-support/go-term.pyar assert-01-python-02

# --- M149b (#2807): OSC-8 link -> click -> WEB.ELF, and named profiles ----
# GOTERM owns OSC-8 inside its own write/read seams: the kernel emulator
# consumes `ESC]8;params;URI ST` whole, so the app mirrors link cells on the
# write path (injecting SGR 4/24 around the span) and extracts the kernel's
# SGR mouse reports (?1000/?1006 armed at session start) on the read path.
# The link text is painted by a SOURCED script (grid-only output, no klog)
# so its row is deterministic after `clear`: `webdoc` paints grid row 0
# cols 0-5, `ftplink` row 1 cols 0-6. Leg 02 seats NO WM: under zig TABWM
# every content-area pointer sample dies in handle_pointer's sidebar gate
# (it never calls wmctl_content_ptr), so terminal mouse reports are
# impossible there — the kernel shim's pointer_tick -> content_pointer_pass
# is the path that reports. Declare is then refused honestly and the plain
# user window paints at GOTERM's declared 64,48,640,400 (the same shape
# live-term-depth run 01 proves): client top_y = 64, 8x16 cells, so
# (92,88) hits ftplink's cell (x=4,y=2) and (84,72) hits webdoc's
# (x=3,y=1).
# Click order matters: the ftp refusal spawns nothing, so it clicks first;
# the https click spawns WEB.ELF over GOTERM's region, so it must be the
# LAST pointer step (the sequence is one burst). Each click REPEATS: the
# cv-input drain (poll_input) consumes the whole used ring in one pass, so
# a down+up pair decoded between two pointer_ticks collapses the release
# edge — observed as a lone press with no report pair. A collapsed attempt
# leaves the press latched at the same cell, so the next repetition's
# release pairs and resolves (self-healing); WEB isn't a bound terminal,
# so its over-window never shields GOTERM's cells from later attempts.
# `term-profile dusk` merges the seeded profile into SETTINGS.TXT through
# the crash-safe publish (share-checked) before the click burst.

vgate_file linkboot.txt <<'EOF'
set GOMAXPROCS=1
exec GOTERM.ELF
EOF

vgate_file linkclose.txt <<'EOF'
dui close 2
echo rx-goterm-link-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/go-term.pyar setup-02

vgate_run 02 -- --display --input \
    --screen '$RUN_DIR/screen-link' \
    --via-virtio \
    --script '$RUN_DIR/linkboot.txt' \
    --input-string $'source LINK.SH\nterm-profile dusk\necho LINKED\n' \
    --input-string-after 'goterm: prompt' \
    --pointer-virtio '92,88,c;92,88,c;92,88,c;84,72,c;84,72,c;84,72,c' \
    --pointer-virtio-after 'goterm: line echo LINKED' \
    --script3 '$RUN_DIR/linkclose.txt' \
    --script3-after 'web: ready' \
    --script-expect 'rx-goterm-link-ok' --timeout 300

vgate_assert 02 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 02 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 02 serial-contains 'goterm: attached'
vgate_assert 02 serial-contains 'goterm: ready'
vgate_assert 02 serial-contains 'goterm: prompt'
# The sourced line + the front-end profile command + the barrier echo all
# submitted through the editor; the click sequence fired only after the
# last one (pointer-virtio-after pins the choreography).
vgate_assert 02 serial-contains 'goterm: line source LINK.SH'
vgate_assert 02 serial-contains 'goterm: done status=0'
vgate_assert 02 serial-contains 'goterm: profile dusk'
vgate_assert 02 serial-contains 'goterm: line echo LINKED'
# The ftp scheme is refused BY NAME — the marker carries it, and no app
# spawned for it (the serial would carry a second WEB load otherwise).
vgate_assert 02 serial-contains 'goterm: link refused scheme=ftp target=ftp://example.com/'
# The https click opened the link through mime.Open -> WEB.ELF. mime.Open
# spawns the handler itself (no monitor `exec`, so no `exec: loaded` klog) —
# the serial proof is WEB's window open owned by GOTERM's pid, then WEB
# taking the argv target far enough to try (and name) DNS — the same
# observed refusal go-sh's `open` leg asserts.
vgate_assert 02 serial-contains 'goterm: link open scheme=https target=https://example.com/ handler=WEB.ELF pid='
vgate_assert 02 serial-contains 'open: id=3 owner=2 rect=40,28 512x384'
vgate_assert 02 serial-contains 'web: url https://example.com/'
vgate_assert 02 serial-contains 'web: error dns'
vgate_assert 02 serial-contains 'web: ready'
vgate_assert 02 serial-contains 'goterm: close'
vgate_assert 02 serial-contains 'goterm OK'
vgate_assert 02 serial-contains 'rx-goterm-link-ok'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'
# The profile merge landed on the share through the crash-safe publish:
# the chosen keys and the term_profile record, no orphan temp beside it.
vgate_assert 02 share-contains SETTINGS.TXT 'theme=custom'
vgate_assert 02 share-contains SETTINGS.TXT 'palette_bg=0b1020'
vgate_assert 02 share-contains SETTINGS.TXT 'term_profile=dusk'

# --- card #2927: profile cycle + remembered restore -------------------------
# Legs 03/04 seat GOTABWM (the snapshot chord and SESSION.TABS restore are
# seat features). Leg 03 seeds two profiles (dusk then day, day carrying
# theme=light), applies dusk by name then `term-profile next` wraps it to
# day — the publish re-themes the seat's rail, so the post-snapshot frame's
# rail band carries a light palette pixel where the dark default stood.
# ctrl-shift-s asks the app for its v2 blob (the profile name rides it),
# and leg 04 is the restore boot: the kernel loads the merged SETTINGS.TXT
# (theme=light paints the terminal grid), the seat session-loads GOTERM
# mode=restore, and the blob's profile re-applies — `goterm: profile day`
# lands before `goterm: state restored` (the apply runs inside applyEnv,
# ahead of the summary marker).
vgate_file script-seat3.txt <<'EOF'
vf rm SESSION.TABS
vf rm SESSION.PANES
vf rm SNAPSHOT.BUNDLE
vf rm SNAPSHOT.RESTORE
set GOMAXPROCS=1
wm
exec -u0 GOTABWM.ELF
EOF

vgate_file script2-03.txt <<'EOF'
exec -u0 GOTERM.ELF
EOF

vgate_file script3-03.txt <<'EOF'
echo rx-goterm-03-ok
EOF

vgate_run 03 -- --display --input \
    --screen '$RUN_DIR/screen-03' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-03' \
    --script '$RUN_DIR/script-seat3.txt' \
    --script2 '$RUN_DIR/script2-03.txt' \
    --script2-after 'gotabwm: present' \
    --input-string $'term-profile dusk\nterm-profile next\nterm-profile\n' \
    --input-string-after 'goterm: prompt' \
    --input-chords 'ctrl-shift-s' \
    --input-chords-after 'goterm: profile list n=' \
    --snapshot-after 'rx-goterm-03-ok' \
    --script3 '$RUN_DIR/script3-03.txt' \
    --script3-after 'gotabwm: snapshot saved bytes=' \
    --script-expect 'rx-goterm-03-ok' --timeout 300

vgate_assert 03 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 03 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 03 serial-contains 'gotabwm: present'
vgate_assert 03 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 03 serial-contains 'goterm: declare accepted'
vgate_assert 03 serial-contains 'goterm: attached'
vgate_assert 03 serial-contains 'goterm: prompt'
# The named apply, then next cycled dusk -> day (file order): both merges
# landed crash-safe, each marked only after its write returned.
vgate_assert 03 serial-contains 'goterm: profile dusk'
vgate_assert 03 serial-contains 'goterm: profile day'
# The bare list ran too: two names, the active one starred (serial copy
# carries the active= field; the tty notice carries the '*').
vgate_assert 03 serial-contains 'goterm: profile list n=2 active=day'
# The seat saw the theme publish and re-resolved it.
vgate_assert 03 serial-contains 'gotabwm: settings broadcast key=theme'
# The snapshot: the seat asked, the app's blob answered (profile inside),
# and the bundle landed on the share for leg 04.
vgate_assert 03 serial-contains 'gotabwm: state ask id='
vgate_assert 03 serial-contains 'gotabwm: state save id='
vgate_assert 03 serial-contains 'gotabwm: snapshot saved bytes='
vgate_assert 03 serial-contains 'rx-goterm-03-ok'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'
vgate_assert 03 share-contains SETTINGS.TXT 'term_profile=day'
vgate_assert 03 share-contains SETTINGS.TXT 'theme=light'
# The palette pixel probe: the rail band's modal pixel is the light theme's
# chrome — every dark default (bg 0x182026, chrome 0x11171c, surface
# 0x222d35) has all channels under 0x60; every light fill token is over
# 0xa0. The publish's live re-theme is the only way that flips mid-boot.
vgate_assert 03 snapshot-archive 'snap-03-*.raw' tools/gate/spec-support/go-term.pyar assert-03-snapshot-01

# Leg 04: the restore boot. No rm's — SESSION.TABS + SNAPSHOT.BUNDLE are
# inputs. The kernel loads the merged SETTINGS.TXT at arming (theme=light
# paints the terminal grid itself), the seat re-execs GOTERM under
# mode=restore, and the v2 blob hands back the profile name: applyEnv's
# applySavedProfile rewrites it and marks it before the restored summary.
vgate_file script-04.txt <<'EOF'
exec -u0 GOTABWM.ELF
EOF

vgate_file script2-04.txt <<'EOF'
echo rx-goterm-04-ok
EOF

vgate_run 04 -- --display --input \
    --screen '$RUN_DIR/screen-04' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-04' \
    --script '$RUN_DIR/script-04.txt' \
    --script2 '$RUN_DIR/script2-04.txt' \
    --script2-after 'goterm: prompt' \
    --snapshot-after 'rx-goterm-04-ok' \
    --script-expect 'rx-goterm-04-ok' --timeout 300

vgate_assert 04 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 04 serial-contains 'gotabwm: mode live'
vgate_assert 04 serial-contains 'gotabwm: session load n=1 mode=restore'
vgate_assert 04 serial-contains 'gotabwm: session reexec n=1'
vgate_assert 04 serial-contains 'gotabwm: session exec GOTERM.ELF'
vgate_assert 04 serial-contains 'gotabwm: state restore id='
# The seat decoded theme=light out of the merged file at its own boot —
# serial proof the restore boot IS in the applied profile, kernel-side.
vgate_assert 04 serial-contains 'gotabwm: tokens theme=light'
vgate_assert 04 serial-contains 'goterm: open id='
vgate_assert 04 serial-contains 'goterm: attached'
# The blob's name re-applied by name: the marker can only print after the
# merge's crash-safe write landed, and 'state restored' summarizes after.
vgate_assert 04 serial-contains 'goterm: profile day'
vgate_assert 04 serial-contains 'goterm: state restored'
vgate_assert 04 serial-absent 'goterm: state refused'
vgate_assert 04 serial-absent 'goterm: profile fallback'
vgate_assert 04 serial-contains 'goterm: prompt'
vgate_assert 04 serial-contains 'rx-goterm-04-ok'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'
# The pixel probe: GOTERM's declared 640x400 rect lands at the content
# origin under the rail — the terminal client region's modal pixel is the
# kernel's light theme bg (0xf5f6f8); the dark default (0x101418) is what
# a boot that ignored the merged SETTINGS.TXT would paint instead.
vgate_assert 04 snapshot-archive 'snap-04-*.raw' tools/gate/spec-support/go-term.pyar assert-04-snapshot-01

# --- M154d (#2928): the daily loop, K=3 --------------------------------------
# Three identical tagged boots, d1/d2/d3 — the terminal's daily loop end to
# end with M154a's bracketed paste at its default (on). Each boot seats
# GOTABWM (leg 03's recipe — the phase-3 rail probe needs a live seat) and
# execs GOTERM, then walks the same three phases:
#
#   phase 1  `source DCLIP.SH` emits OSC 52 `c;<b64>` — the "remote" copy.
#            The script's payload is three RUNNABLE lines (49 B), so the
#            clipboard never touches a selection or a drag. script3 rides
#            the source line's submit marker with a 1 s settle (the pump
#            bridges Screen.clip_data into the shared clipboard off the
#            parser path), and the monitor `clip` prints the decoded bytes
#            back on serial — the readback the chord burst keys off, so the
#            paste can never run ahead of the copy's landing.
#   phase 2  ctrl-shift-v pushes the clipboard through the bound tty
#            wrapped in DECSET 2004 — `tty: paste 61 bytes` = 49 + the 12 B
#            bracket, the M154a default proving itself with no opt-out
#            anywhere. ONE pending edit, ONE `goterm: line` submit on the
#            Enter chord carrying all three rows, one `goterm: done`.
#   phase 3  ctrl-shift-f opens the kernel search bar — read-only use: the
#            pattern chars feed the unified history+grid space, Esc closes
#            the bar (its keypress is captured, never queued). Each fed
#            char klogs its live count, so the last `tty: search:` line is
#            the full-pattern 'seek154d' count over the pasted block's
#            painted rows. Issue #3997 then drives the appkit menubar:
#            View -> Find opens the capture-ring find bar over the same
#            token. The second chord batch waits for `goterm: find close`
#            before Profile applies dusk by its dynamic row and cycles
#            next/previous/next back through day (the serial receipts pin
#            the active marker in both states), so the overlay-closing Esc
#            can never swallow the next F10 in one tty read. Edit -> Paste
#            then reads the same clipboard through the capability-gated slot
#            and submits it as a second bracketed one-edit paste; Terminal
#            toggles term_restart stay -> exit -> stay through SETTINGS.TXT.
#            The final day publish re-themes the seat's rail and leg 03's
#            modal-pixel probe proves the repaint on the scanout.
#
# The entering share state is always term_profile=day/theme=light (legs
# 03/04 leave it and every d-run ends having restored it), so the three
# boots are identical in choreography and result — K=3 repetition
# evidence, not three variants. The two trailing echoes are choreography:
# `echo dfin` is the snapshot trigger (the menu burst's fixed chord
# pacing leaves the final day publish long past the seat's repaint),
# `echo ddun` is the run's
# script-expect, giving the kind-4 frame its landing window.
vgate_file script-seatd.txt <<'EOF'
vf rm SESSION.TABS
vf rm SESSION.PANES
vf rm SNAPSHOT.BUNDLE
vf rm SNAPSHOT.RESTORE
set GOMAXPROCS=1
wm
exec -u0 GOTABWM.ELF
EOF

vgate_file script2-d.txt <<'EOF'
exec -u0 GOTERM.ELF
EOF

vgate_file script3-d.txt <<'EOF'
clip
echo rx-d-clip-seen
EOF

vgate_setup_python_archive tools/gate/spec-support/go-term.pyar setup-03

vgate_run d1 -- --display --input \
    --screen '$RUN_DIR/screen-d1' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-d1' \
    --script '$RUN_DIR/script-seatd.txt' \
    --script2 '$RUN_DIR/script2-d.txt' \
    --script2-after 'gotabwm: present' \
    --input-string 'source DCLIP.SH'$'\n' \
    --input-string-after 'goterm: prompt' \
    --script3 '$RUN_DIR/script3-d.txt' \
    --script3-after 'goterm: line source DCLIP.SH' --script3-delay 1 \
    --input-chords 'ctrl-shift-v,return,ctrl-shift-f,s,e,e,k,1,5,4,d,escape,f10,v,f,s,e,e,k,1,5,4,d,return,escape' \
    --input-chords-after 'clip: echo row-alpha' \
    --input-chords2 'f10,p,return,f10,p,n,f10,p,v,f10,p,n,f10,e,p,return,f10,t,r,f10,t,r,e,c,h,o,space,d,f,i,n,return,e,c,h,o,space,d,d,u,n,return' \
    --input-chords2-after 'goterm: find close' \
    --snapshot-after 'goterm: line echo dfin' \
    --script-expect 'goterm: line echo ddun' --timeout 300

vgate_assert d1 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert d1 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert d1 serial-contains 'gotabwm: mode live'
vgate_assert d1 serial-contains 'gotabwm: present'
vgate_assert d1 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert d1 serial-contains 'goterm: attached'
vgate_assert d1 serial-contains 'goterm: prompt'
# Phase 1: the sourced OSC 52 landed in the shared clipboard and the
# monitor read it back (`clip: ` + the payload's first line).
vgate_assert d1 serial-contains 'goterm: line source DCLIP.SH'
vgate_assert d1 serial-contains 'clip: echo row-alpha'
# Phase 2: the bracketed paste — payload + 12 B wrap in one push, one
# submit marker leading with the pasted block's first line.
vgate_assert d1 serial-contains 'tty: paste 61 bytes'
vgate_assert d1 serial-contains 'goterm: menubar paste 49 bytes'
vgate_assert d1 serial-contains 'goterm: line echo row-alpha'
# Phase 3: the kernel search fed its pattern (counts pinned in python
# below), then the menubar surface with the seat's re-theme broadcast.
vgate_assert d1 serial-contains 'tty: search: '
# Issue #3997: the SAME boot then drives the appkit menubar rather than
# line commands — the capture-ring find, the dynamic Profile menu (both
# active-marker directions appear across the cycle), and the restart
# policy's exit -> stay round trip.
vgate_assert d1 serial-contains 'goterm: menubar open'
vgate_assert d1 serial-contains 'goterm: menubar profiles *dusk day'
vgate_assert d1 serial-contains 'goterm: menubar profiles dusk *day'
vgate_assert d1 serial-contains 'goterm: menubar restart=stay'
vgate_assert d1 serial-contains 'goterm: menubar restart=exit'
vgate_assert d1 serial-contains 'goterm: find open'
vgate_assert d1 serial-contains 'goterm: find hit '
vgate_assert d1 serial-contains 'goterm: restart-policy exit'
vgate_assert d1 serial-contains 'goterm: restart-policy stay'
vgate_assert d1 serial-contains 'goterm: profile dusk'
vgate_assert d1 serial-contains 'goterm: profile day'
vgate_assert d1 serial-contains 'gotabwm: settings broadcast key=theme'
vgate_assert d1 serial-contains 'goterm: line echo dfin'
vgate_assert d1 serial-contains 'goterm: line echo ddun'
vgate_assert d1 serial-absent '[EXC] parking:'
vgate_assert d1 serial-absent 'exited status=139'
vgate_assert d1 share-contains SETTINGS.TXT 'term_profile=day'
vgate_assert d1 share-contains SETTINGS.TXT 'theme=light'
vgate_assert d1 share-contains SETTINGS.TXT 'term_restart=stay'
vgate_assert d1 python-archive tools/gate/spec-support/go-term.pyar assert-d1-python-01

# The rail band's modal pixel is the light theme's chrome — leg 03's probe
# verbatim. The publish's live re-theme is the only thing that lands it
# there after the dusk detour.
vgate_assert d1 snapshot-archive 'snap-d1-*.raw' tools/gate/spec-support/go-term.pyar assert-d1-snapshot-01

vgate_run d2 -- --display --input \
    --screen '$RUN_DIR/screen-d2' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-d2' \
    --script '$RUN_DIR/script-seatd.txt' \
    --script2 '$RUN_DIR/script2-d.txt' \
    --script2-after 'gotabwm: present' \
    --input-string 'source DCLIP.SH'$'\n' \
    --input-string-after 'goterm: prompt' \
    --script3 '$RUN_DIR/script3-d.txt' \
    --script3-after 'goterm: line source DCLIP.SH' --script3-delay 1 \
    --input-chords 'ctrl-shift-v,return,ctrl-shift-f,s,e,e,k,1,5,4,d,escape,f10,v,f,s,e,e,k,1,5,4,d,return,escape' \
    --input-chords-after 'clip: echo row-alpha' \
    --input-chords2 'f10,p,return,f10,p,n,f10,p,v,f10,p,n,f10,e,p,return,f10,t,r,f10,t,r,e,c,h,o,space,d,f,i,n,return,e,c,h,o,space,d,d,u,n,return' \
    --input-chords2-after 'goterm: find close' \
    --snapshot-after 'goterm: line echo dfin' \
    --script-expect 'goterm: line echo ddun' --timeout 300

vgate_assert d2 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert d2 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert d2 serial-contains 'gotabwm: mode live'
vgate_assert d2 serial-contains 'gotabwm: present'
vgate_assert d2 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert d2 serial-contains 'goterm: attached'
vgate_assert d2 serial-contains 'goterm: prompt'
vgate_assert d2 serial-contains 'goterm: line source DCLIP.SH'
vgate_assert d2 serial-contains 'clip: echo row-alpha'
vgate_assert d2 serial-contains 'tty: paste 61 bytes'
vgate_assert d2 serial-contains 'goterm: menubar paste 49 bytes'
vgate_assert d2 serial-contains 'goterm: line echo row-alpha'
vgate_assert d2 serial-contains 'tty: search: '
# Issue #3997: the SAME boot then drives the appkit menubar rather than
# line commands — the capture-ring find, the dynamic Profile menu (both
# active-marker directions appear across the cycle), and the restart
# policy's exit -> stay round trip.
vgate_assert d2 serial-contains 'goterm: menubar open'
vgate_assert d2 serial-contains 'goterm: menubar profiles *dusk day'
vgate_assert d2 serial-contains 'goterm: menubar profiles dusk *day'
vgate_assert d2 serial-contains 'goterm: menubar restart=stay'
vgate_assert d2 serial-contains 'goterm: menubar restart=exit'
vgate_assert d2 serial-contains 'goterm: find open'
vgate_assert d2 serial-contains 'goterm: find hit '
vgate_assert d2 serial-contains 'goterm: restart-policy exit'
vgate_assert d2 serial-contains 'goterm: restart-policy stay'
vgate_assert d2 serial-contains 'goterm: profile dusk'
vgate_assert d2 serial-contains 'goterm: profile day'
vgate_assert d2 serial-contains 'gotabwm: settings broadcast key=theme'
vgate_assert d2 serial-contains 'goterm: line echo dfin'
vgate_assert d2 serial-contains 'goterm: line echo ddun'
vgate_assert d2 serial-absent '[EXC] parking:'
vgate_assert d2 serial-absent 'exited status=139'
vgate_assert d2 share-contains SETTINGS.TXT 'term_profile=day'
vgate_assert d2 share-contains SETTINGS.TXT 'theme=light'
vgate_assert d2 share-contains SETTINGS.TXT 'term_restart=stay'
vgate_assert d2 python-archive tools/gate/spec-support/go-term.pyar assert-d2-python-01

vgate_assert d2 snapshot-archive 'snap-d2-*.raw' tools/gate/spec-support/go-term.pyar assert-d2-snapshot-01

vgate_run d3 -- --display --input \
    --screen '$RUN_DIR/screen-d3' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-d3' \
    --script '$RUN_DIR/script-seatd.txt' \
    --script2 '$RUN_DIR/script2-d.txt' \
    --script2-after 'gotabwm: present' \
    --input-string 'source DCLIP.SH'$'\n' \
    --input-string-after 'goterm: prompt' \
    --script3 '$RUN_DIR/script3-d.txt' \
    --script3-after 'goterm: line source DCLIP.SH' --script3-delay 1 \
    --input-chords 'ctrl-shift-v,return,ctrl-shift-f,s,e,e,k,1,5,4,d,escape,f10,v,f,s,e,e,k,1,5,4,d,return,escape' \
    --input-chords-after 'clip: echo row-alpha' \
    --input-chords2 'f10,p,return,f10,p,n,f10,p,v,f10,p,n,f10,e,p,return,f10,t,r,f10,t,r,e,c,h,o,space,d,f,i,n,return,e,c,h,o,space,d,d,u,n,return' \
    --input-chords2-after 'goterm: find close' \
    --snapshot-after 'goterm: line echo dfin' \
    --script-expect 'goterm: line echo ddun' --timeout 300

vgate_assert d3 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert d3 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert d3 serial-contains 'gotabwm: mode live'
vgate_assert d3 serial-contains 'gotabwm: present'
vgate_assert d3 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert d3 serial-contains 'goterm: attached'
vgate_assert d3 serial-contains 'goterm: prompt'
vgate_assert d3 serial-contains 'goterm: line source DCLIP.SH'
vgate_assert d3 serial-contains 'clip: echo row-alpha'
vgate_assert d3 serial-contains 'tty: paste 61 bytes'
vgate_assert d3 serial-contains 'goterm: menubar paste 49 bytes'
vgate_assert d3 serial-contains 'goterm: line echo row-alpha'
vgate_assert d3 serial-contains 'tty: search: '
# Issue #3997: the SAME boot then drives the appkit menubar rather than
# line commands — the capture-ring find, the dynamic Profile menu (both
# active-marker directions appear across the cycle), and the restart
# policy's exit -> stay round trip.
vgate_assert d3 serial-contains 'goterm: menubar open'
vgate_assert d3 serial-contains 'goterm: menubar profiles *dusk day'
vgate_assert d3 serial-contains 'goterm: menubar profiles dusk *day'
vgate_assert d3 serial-contains 'goterm: menubar restart=stay'
vgate_assert d3 serial-contains 'goterm: menubar restart=exit'
vgate_assert d3 serial-contains 'goterm: find open'
vgate_assert d3 serial-contains 'goterm: find hit '
vgate_assert d3 serial-contains 'goterm: restart-policy exit'
vgate_assert d3 serial-contains 'goterm: restart-policy stay'
vgate_assert d3 serial-contains 'goterm: profile dusk'
vgate_assert d3 serial-contains 'goterm: profile day'
vgate_assert d3 serial-contains 'gotabwm: settings broadcast key=theme'
vgate_assert d3 serial-contains 'goterm: line echo dfin'
vgate_assert d3 serial-contains 'goterm: line echo ddun'
vgate_assert d3 serial-absent '[EXC] parking:'
vgate_assert d3 serial-absent 'exited status=139'
vgate_assert d3 share-contains SETTINGS.TXT 'term_profile=day'
vgate_assert d3 share-contains SETTINGS.TXT 'theme=light'
vgate_assert d3 share-contains SETTINGS.TXT 'term_restart=stay'
vgate_assert d3 python-archive tools/gate/spec-support/go-term.pyar assert-d3-python-01

vgate_assert d3 snapshot-archive 'snap-d3-*.raw' tools/gate/spec-support/go-term.pyar assert-d3-snapshot-01

# --- issue #3251: notify-on-finish -----------------------------------------
# One input burst types three commands; the M98f interrupter's type-ahead
# stash parks the later lines while a foreground child runs, so they
# submit in order as each finishes — all three halves of the bet in one
# boot:
#
#   sleep 6   runs while the tab is FOCUSED -> silence (watching earns it)
#   sleep 7   runs while blurred -> the toast
#   cd /data  runs blurred but fast -> silence (under the 5 s threshold)
#
# `dui cycle` rides script3 off the `sleep 7` submit marker, so the blur
# lands inside its 7-second window — the kernel's focus id is what the
# app's WinQuery reads when the engine answers. --script3-delay 5 holds
# it back: the cv-input transport paces chords at a fixed 0.25 s/stroke,
# so the 50-stroke burst takes ~12.5 s and `cd /data`'s tail is still in
# flight when `goterm: line sleep 7` prints. A blur fired at the marker
# re-routes those in-flight strokes to the focused window — they never
# reach goterm's tty, and a partial `cd /d…` sits unsubmitted in the
# editor forever (observed on issue #3734's runs). 5 s clears the tail
# (~3 s worst case after sleep 6's 6 s run) while staying ~2 s inside
# sleep 7's own window for the toast. The toast click is
# go-clock run 02's recipe: slot-0's centre (112,702) on the painted
# toast dismisses it and click-through refocuses the sender. The boot
# recipe is leg 03's — SESSION.TABS/PANES are removed so the seat comes
# up live, never restore.

vgate_file script-seat5.txt <<'EOF'
vf rm SESSION.TABS
vf rm SESSION.PANES
set GOMAXPROCS=1
wm
exec -u0 GOTABWM.ELF
EOF

vgate_file script2-05.txt <<'EOF'
exec -u0 GOTERM.ELF
EOF

vgate_file script3-05.txt <<'EOF'
dui cycle
EOF

vgate_run 05 -- --display --input \
    --screen '$RUN_DIR/screen-05' \
    --via-virtio \
    --script '$RUN_DIR/script-seat5.txt' \
    --script2 '$RUN_DIR/script2-05.txt' \
    --script2-after 'gotabwm: present' \
    --input-chords 's,l,e,e,p,space,6,return,s,l,e,e,p,space,7,return,c,d,space,/,d,a,t,a,return' \
    --input-chords-after 'goterm: prompt' \
    --script3 '$RUN_DIR/script3-05.txt' \
    --script3-after 'goterm: line sleep 7' \
    --script3-delay 5 \
    --pointer-virtio '112,702,d;112,702,u' \
    --pointer-virtio-after 'gotabwm: notify paint id=' \
    --script-expect 'gotabwm: notify dismiss id=' --timeout 300

vgate_assert 05 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 05 serial-contains 'gotabwm: mode live'
vgate_assert 05 serial-contains 'gotabwm: present'
vgate_assert 05 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 05 serial-contains 'goterm: attached'
vgate_assert 05 serial-contains 'goterm: prompt'
vgate_assert 05 serial-contains 'goterm: line sleep 6'
vgate_assert 05 serial-contains 'goterm: line sleep 7'
vgate_assert 05 serial-contains 'goterm: line cd /data'
# The blur landed while sleep 7 still owned the foreground.
vgate_assert 05 serial-contains 'dui: cycle focused='
# The app's own receipt, printed AFTER the seat acked the request — the
# gofiles two-sided contract; its absence next to a refused marker would
# mean the toast died on the wire.
vgate_assert 05 serial-contains 'goterm: notify sent sleep exited st=0 in '
vgate_assert 05 serial-absent 'goterm: notify refused'
vgate_assert 05 serial-contains 'gotabwm: notify paint id='
vgate_assert 05 serial-contains 'gotabwm: notify dismiss id='
vgate_assert 05 serial-contains 'gotabwm: tab focus id='
vgate_assert 05 serial-contains 'gotabwm: host focus id='
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'

# The ordering + silence + identity proof in one pass: sleep 6 finished
# focused and posted nothing; the blur sat inside sleep 7's run; the toast
# that posted is sleep 7's — same window id queued, painted, dismissed and
# refocused — and cd /data's blurred-but-fast exit earned nothing either.
# The focus legs are the FIRST occurrences AFTER the dismiss (adoption
# prints both at exec time, the go-clock run-02 trap).
vgate_assert 05 python-archive tools/gate/spec-support/go-term.pyar assert-05-python-01

# --- M190d (#3239) run 09: the menubar over the bound tty — F10 reaches
# the app as ESC[21~, engages the alternate-screen bar, right right lands
# on View, down opens it, return fires Chord hints: the identical '?' face
# and its registry receipts the bare-'?' path prints.
vgate_file script2-09.txt <<'EOFS'
exec GOTERM.ELF
EOFS

vgate_file script3-09.txt <<'EOFS'
dui close 2
echo rx-goterm-menu-ok
EOFS

vgate_run 09 -- \
    --screen '$RUN_DIR/screen-09' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2-09.txt' --script2-after 'tabwm: sidebar-rendered' \
    --input-chords 'f10,right,right,down,return' \
    --input-chords-after 'goterm: prompt' \
    --script3 '$RUN_DIR/script3-09.txt' --script3-after 'goterm: hints n=' \
    --script-expect 'rx-goterm-menu-ok' --timeout 240

vgate_assert 09 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 09 serial-contains 'goterm: menubar open'
vgate_assert 09 serial-contains 'goterm: hints n=59'
vgate_assert 09 serial-contains 'goterm: close'
vgate_assert 09 serial-contains 'rx-goterm-menu-ok'
vgate_assert 09 serial-absent '[EXC] parking:'
vgate_assert 09 serial-absent 'exited status=139'

# --- M191a (#3242): GOTERM scrollback find ----------------------------------
# One seated boot drives the whole bet against the app's own serial
# markers — the alt-screen overlay paints grid cells, which serial never
# sees (ADR 0020 selector 2), so the receipts are the app's, printed
# after the fact they name:
#
#   phase 1  a sourced script seeds 60 KNOWN rows into the scrollback
#            (seed191a-N), well past the visible fold.
#   phase 2  ctrl-shift-g opens the bar — the kernel's tty encoder folds
#            shift out of ctrl-letters, so the chord rides the wire as
#            BEL and the app opens its find session (marker: find open).
#   phase 3  the pattern chars type in (s,e,e,d,1,9,1,a), each edit
#            klogging the live count (`find n=`), the last one the full
#            pattern's 60 hits.
#   phase 4  return steps to a hit (`find hit` cur=1/60, the row below
#            the fold — scrollback); n steps forward (cur=2), and N —
#            the batch's 'N' token IS shift+n to the cv-input vocabulary
#            (an uppercase single char carries the shift bit; there is
#            no 'shift-<letter>' spelling) — steps back (cur=1 again):
#            the n/N cycle.
#   phase 5  escape closes the bar (`find close`) and the editor
#            repaints — the run ends there.
#
# Two choreography constraints shape the batches:
#   - 'ctrl-shift-g' rides batch 1 ALONE, gated on 'goterm: done' (the
#     sourced script's last echo reaped — 'line source' is only the
#     submit, and bytes that land while a child owns the tty feed its
#     stream, not the prompt loop). The bar opens only on a SINGLE-byte
#     BEL read — strokes that coalesce into one FileRead stay editor
#     input, so the chord can share a batch with nothing.
#   - batch 2 ends on 'escape' for the same reason in reverse: the bar's
#     Esc closes it and the rest of that read buffer is dropped, so any
#     post-close echo bundled into the same read would die silently.
#
# The hit marker's row/top are corpus coordinates relative to the fold
# (negative = scrollback above the visible grid), so the python assert
# proves the hit sits BELOW the fold and INSIDE the window the bar
# scrolled to it — the card's scroll-to-hit, in the app's own copy of
# the surface. The kernel grid's view offset is not reachable from a
# bound app (no scroll seam exists); the PR says so plainly.

vgate_file script2-06.txt <<'EOF'
exec -u0 GOTERM.ELF
EOF

vgate_file script3-06.txt <<'EOF'
echo rx-goterm-find-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/go-term.pyar setup-04

vgate_run 06 -- --display --input \
    --screen '$RUN_DIR/screen-06' \
    --via-virtio \
    --script '$RUN_DIR/script-seat5.txt' \
    --script2 '$RUN_DIR/script2-06.txt' \
    --script2-after 'gotabwm: present' \
    --input-string $'source SEED191A.SH\n' \
    --input-string-after 'goterm: prompt' \
    --input-chords 'ctrl-shift-g' \
    --input-chords-after 'goterm: done status=0' \
    --input-chords2 's,e,e,d,1,9,1,a,return,n,N,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,escape' \
    --input-chords2-after 'goterm: find open' \
    --pointer-virtio '320,200;320,200,w+5' \
    --pointer-virtio-after 'goterm: find hit  cur=2/60' \
    --screenshot-after 'goterm: find hit  cur=2/60' \
    --screenshot-after-delay 5 \
    --script3 '$RUN_DIR/script3-06.txt' \
    --script3-after 'goterm: find close' \
    --script-expect 'rx-goterm-find-ok' --timeout 300

vgate_assert 06 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 06 serial-contains 'gotabwm: present'
vgate_assert 06 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 06 serial-contains 'goterm: attached'
vgate_assert 06 serial-contains 'goterm: prompt'
vgate_assert 06 serial-contains 'goterm: line source SEED191A.SH'
# The bar opened, narrowed live, and closed — the run ends on the close.
vgate_assert 06 serial-contains 'goterm: find open'
vgate_assert 06 serial-contains 'goterm: find n='
vgate_assert 06 serial-contains 'goterm: find hit '
vgate_assert 06 serial-contains 'goterm: find close'
vgate_assert 06 serial-contains 'rx-goterm-find-ok'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 serial-absent 'exited status=139'
# M191d (#3245): the focused half of the dispatch assert — the chord is
# GOTERM's own app-scope row, so no seat row may fire alongside it. The
# freeze/thaw pair is the collision the card's original ctrl-shift-f
# spelling would have caused and why #3242 landed ctrl-shift-g.
vgate_assert 06 serial-absent 'gotabwm: freeze id='
vgate_assert 06 serial-absent 'gotabwm: thaw id='
# The whole chain in order, with the counts and geometry proven:
#   open after the seed's done marker, the live count climbing to 60
#   (seeded rows only — the typed lines never contain the token), the
#   first Step landing on a hit BELOW the fold (row<0: scrollback), the
#   n/N cycle (cur 1 -> 2 -> 1), close, then the script's own receipt.
vgate_assert 06 python-archive tools/gate/spec-support/go-term.pyar assert-06-python-01
# M216j (#3949): wheel-down +5 over the scrollback find overlay scrolled row 0
# (seed191a-00, the only row carrying the SGR 7 reverse-video highlight) off the
# top of the viewport. Theme-invariant check (works under both dark and light
# profiles left by earlier legs): sample the reverse-video header bar's modal
# colour `bar_rgb` (grid row 0, logical y=20..32) and plain body row 2's modal
# colour `bg_rgb` (logical y=64..80); on an un-scrolled frame body row 0
# (logical y=32..48, x=0..64) is ~80% `bar_rgb` (SGR 7 highlight block), while
# after wheel-down +5 it is plain text (~10% `bar_rgb`).
vgate_assert 06 snapshot-archive 'screen-06-after' tools/gate/spec-support/go-term.pyar assert-06-snapshot-01
