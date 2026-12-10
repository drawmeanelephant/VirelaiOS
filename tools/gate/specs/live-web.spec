# WEB.ELF bounded HTML/CSS/GET browser, plus GOFETCH TLS regression. One
# exec per boot, ended by program markers or an anchored kernel receipt.
# 01-11 retain render/link/fetch/error/cancel/store/offline/hostile behaviors.
# 12 proves in-process GOFETCH TLS; 13-14 retain shim console-ink + the
# pinned corpus. 15-17 type real hostnames against hermetic stand-ins;
# 18-20 prove wrong-host/expired/production-unknown-root refusal before GET.
# 21 measures the largest reference with actual kernel ownership counters.
# 22-38 (M93g #1999): each frozen reference renders in-guest; the marker-
# geometry crop SHA-256-matches its approved M93e golden (web-proof/compare.py,
# ADR 0028 D9 exact RGB8, zero tolerance; the comparator self-test runs in setup).
# 39 (M126a #2593): the address-bar/nav leg — a typed URL loads, the chips
# drive back/forward/reload, and the history dropdown lists + revisits entries.
# 40-41 (M126b #2594): the bookmark leg — Ctrl+D stores two pages as FLINT
# ws/bookmarks atoms on the armed share, Ctrl+Shift+B's sidebar lists and
# picks one, and boot 41 (a fresh VM on the SAME share) loads the surviving
# atom off disk and navigates to it.
# 42 (M126c #2595): the find-in-page leg — Ctrl+F's bar searches the laid-out
# text, the match set paints amber and the current match orange on the
# scanout, Enter steps next (wrapping), Esc closes.
# 43 (M126d #2596): per-tab zoom Ctrl+=/-/0 with reflow + font_size setting.
# 44 (M126e #2597): .QOI link click -> staged download -> completion plate ->
# 'o' mime-opens GOVIEW.
# 45-47 (M126f #2598): the K=3 acceptance journey — one boot per iteration of
# browse -> bookmark -> find -> zoom -> download -> open in viewer, three
# independent VMs on the shared armed share.
# 57 (M153e #2925): the picker save with a .pdf name writes the laid-out
# page as a raster PDF (pdfwrite Letter slices); host parses the file and
# compares cgrender's page 1 with the scanout's page crop.
# 54-56 (M135d #2766): the K=3 net acceptance journey — one boot per
# iteration: GOHTTPD --tls serves a page to a host TLS 1.3 client over the
# byte relay, WEB pulls a gzip page plus two linked stylesheets off the host
# packet responder on ONE keep-alive connection, and a third simultaneous
# SYN past the plain listener's child bound draws the named refusal.
# 65-66 (M212b #3873): the negotiated-h2 leg — ALPN picks h2, the page and
# two stylesheets ride streams 1/3/5 on ONE connection, a >64 KiB body
# forces WINDOW_UPDATE credit — and the ALPN-less fallback paints the same
# routes over HTTP/1.1.
# 62-73 (M211a-c): the dom-rpc seam, read ops, refusals and budgets, the
# write ops + timer pair. 74-81 (M211d #3870): the scripted corpus rows
# end to end — every landed op on committed fixtures, the refused row
# reaching the page itself, and the negatives (oversize pre-exec refusal,
# mid-op kill, op-storm budget).
# 82-87 (M211d #3913): bounded input listeners — a real typed edit reaches
# the corpus row's callback and repaints with live values, repeated edits
# keep focus, every admission refusal is named in the page, an over-budget
# dispatch refuses by name and the next edit runs, a page parked past the
# 120 s active-work deadline still dispatches, and navigation reaps the
# old worker before the spools are reused.
# v6 (M117f #2478, ADR 0057): vi.Dial v6 connect+GET to the hermetic
# responder; WEB.ELF's named v6-literal URL refusal beside it — no v6 URL
# grammar or TLS-over-v6 responder exists yet. No public-internet access,
# scripts or POST; owner authorized the fixed three-pixel shim-border
# composition; font markers are live-web-ttf's. Prereqs: build-web.sh
# browser WEB and browser WEB --gate, fetch GOFETCH --gate,
# build-goview.sh, build-files.sh, build-gohttpd.sh.

vgate_name live-web "WEB: bounded CSS browser, exact M93 presentation, DNS/SNI/GET navigation and fail-closed TLS"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 3 BOOTS

vgate_file script-local.txt <<'EOF'
exec WEB.ELF /host/PAGE.HTML
EOF

# M211a (#3867): vgate_repeat iteration hygiene — the armed share persists
# across iterations, so the bookmark chain's head (leg 40) drops the atoms
# file before exec; legs 41 and 46-48 deliberately keep the residue — the
# chain's expected state IS leg 40's surviving atom plus each leg's own
# adds, exactly as at K=1.
vgate_file script-local40.txt <<'EOF'
vf rm FLINT/ws/bookmarks/ATOMS.jsonl
exec WEB.ELF /host/PAGE.HTML
EOF

# M211d (#3913): hold the sidebar-open frame before the pick/remove chords.
# The capture request rides the cv-input queue with the chords, and queued
# chords are serviced first — OBSERVED snap-40 streamed AFTER the pick had
# closed the panel (plate pixels 0). Chord 2 is therefore gated on the
# guest's own stream-completion receipt (`cvspike: snap n=1`, the same
# anchor live-term-depth/go-wm-seat use), so nothing is queued ahead of
# the frame. The host's CVC-SNAPSHOT lines are not guest serial and the
# chord watcher cannot see them.
vgate_file script-bm-shot.txt <<'EOF'
echo snap40-go
EOF

vgate_file script-nav.txt <<'EOF'
exec WEB.ELF /host/PAGE.HTML
EOF

# M211d (#3913): the pointer transport's second step (park the OS cursor
# outside the 512x288 graded crop) lands 2.5 s after the click. Arm the one
# graded capture on this script marker, 4 s after the navigation, so the
# frame cannot carry the click-point cursor overlay.
vgate_file script-navshot.txt <<'EOF'
echo snap-go
EOF

vgate_file script-fetch.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec WEB.ELF http://10.0.0.2/
EOF

vgate_file script-missing.txt <<'EOF'
exec WEB.ELF /host/NOPE.HTML
EOF

vgate_file script-https.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec WEB.ELF https://10.0.0.2:80/
EOF

vgate_file script-dns.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec WEB.ELF http://example.com/
EOF

vgate_file script-badurl.txt <<'EOF'
exec WEB.ELF http://
EOF

vgate_file script-hostile.txt <<'EOF'
exec WEB.ELF /host/HOSTILE.HTML
EOF

vgate_file script-store.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec WEB.ELF http://10.0.0.2/
EOF

vgate_file script-offline.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec WEB.ELF http://10.0.0.2/
EOF

vgate_file script-slow.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec WEB.ELF http://10.0.0.2/
EOF

vgate_file script-gofetch.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOFETCH.ELF https://10.0.0.2:24533/
EOF

vgate_file script-corpus.txt <<'EOF'
exec WEB.ELF /host/CORPUS.HTML
EOF

vgate_file script-m93-start.txt <<'EOF'
net ip 10.0.0.1
net arp 93.184.216.34
exec WEB.ELF --dns=93.184.216.34
EOF
# DNS/ARP sync (boots 18, 65, 66): `net arp <ip>` only TRANSMITS a request.
# The host's reply (--net-arp-respond, answered from the capture thread) is
# learned by a later guest RX drain, which the monitor performs on its next
# `net arp` poll -- an `exec WEB.ELF` in the same burst can outrun it and the
# app's first DNS send is refused (observed 2026-11-18 on boot 65: "web:
# dns-error dns: send refused", while the runner logged NET-ARP: answered).
# The request therefore ends phase 1; phase 2 polls the existing ARP table
# (each poll drains, and a miss re-sends) and the exact learned-neighbour
# line arms the exec through the runner's existing send-serial console lane.
# A neighbour that never learns leaves the exec unforwarded, so the leg's
# expected outcome marker times out -- an honest FAIL, not a guessed pass.
# No new net-stack API, app retry or connection bound is added.
vgate_file script-arp-probe.txt <<'EOF'
net arp 93.184.216.34
net arp 93.184.216.34
net arp 93.184.216.34
net arp 93.184.216.34
net arp 93.184.216.34
net arp 93.184.216.34
net arp 93.184.216.34
net arp 93.184.216.34
EOF

vgate_file script-m93-name.txt <<'EOF'
net ip 10.0.0.1
net arp 93.184.216.34
EOF
vgate_file script-m93-expired.txt <<'EOF'
net ip 10.0.0.1
net arp 93.184.216.34
EOF
vgate_file script-m93-production.txt <<'EOF'
net ip 10.0.0.1
net arp 93.184.216.34
EOF
vgate_file script-m93-largest.txt <<'EOF'
exec WEB.ELF /host/M93-LARGEST.HTML
EOF
vgate_file script-m93-receipt.txt <<'EOF'
procs receipt WEB.ELF
EOF

# M93g #1999: one boot per frozen reference page (boots 22-38). The script
# bodies differ only in the share name, kept literal so the exec-order guard
# can read every one of them.
vgate_file script-ref-borders.txt <<'EOF'
exec WEB.ELF /host/BORDERS.HTML
EOF
vgate_file script-ref-box-model.txt <<'EOF'
exec WEB.ELF /host/BOX-MODEL.HTML
EOF
vgate_file script-ref-boxes-block.txt <<'EOF'
exec WEB.ELF /host/BOXES-BLOCK.HTML
EOF
vgate_file script-ref-boxes-collapse.txt <<'EOF'
exec WEB.ELF /host/BOXES-COLLAPSE.HTML
EOF
vgate_file script-ref-boxes-flex.txt <<'EOF'
exec WEB.ELF /host/BOXES-FLEX.HTML
EOF
vgate_file script-ref-colors.txt <<'EOF'
exec WEB.ELF /host/COLORS.HTML
EOF
vgate_file script-ref-degradation.txt <<'EOF'
exec WEB.ELF /host/DEGRADATION.HTML
EOF
vgate_file script-ref-display-tables.txt <<'EOF'
exec WEB.ELF /host/DISPLAY-TABLES.HTML
EOF
vgate_file script-ref-flex.txt <<'EOF'
exec WEB.ELF /host/FLEX.HTML
EOF
vgate_file script-ref-fonts.txt <<'EOF'
exec WEB.ELF /host/FONTS.HTML
EOF

vgate_file script-ref-fonts-family.txt <<'EOF'
exec WEB.ELF /host/FONTS-FAMILY.HTML
EOF

vgate_file script-ref-fonts-size.txt <<'EOF'
exec WEB.ELF /host/FONTS-SIZE.HTML
EOF

vgate_file script-ref-forms.txt <<'EOF'
exec WEB.ELF /host/FORMS.HTML
EOF
vgate_file script-ref-github.txt <<'EOF'
exec WEB.ELF /host/GITHUB.HTML
EOF
vgate_file script-ref-mdn.txt <<'EOF'
exec WEB.ELF /host/MDN.HTML
EOF
vgate_file script-ref-selectors.txt <<'EOF'
exec WEB.ELF /host/SELECTORS.HTML
EOF
vgate_file script-ref-wikipedia.txt <<'EOF'
exec WEB.ELF /host/WIKIPEDIA.HTML
EOF

vgate_setup_python_archive tools/gate/spec-support/live-web.pyar setup-01

vgate_setup_python_archive tools/gate/spec-support/live-web.pyar setup-02

vgate_setup_python_archive tools/gate/spec-support/live-web.pyar setup-03

vgate_setup_python_archive tools/gate/spec-support/live-web.pyar setup-04

vgate_setup_python_archive tools/gate/spec-support/live-web.pyar setup-05

# --- boot 01: a local page renders (markers + pixels) --------------------
vgate_run 01 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-01' \
    --script '$RUN_DIR/script-local.txt' \
    --snapshot-after "web: settled" \
    --snapshot-after "web: repaint" \
    --script-expect "web: ready" --timeout 120

vgate_assert 01 serial-contains 'web: open id='
vgate_assert 01 serial-contains 'web: parse nodes='
vgate_assert 01 serial-contains 'web: layout blocks='
vgate_assert 01 serial-contains 'web: url /host/PAGE.HTML'
vgate_assert 01 serial-contains 'web: paint items='
vgate_assert 01 serial-contains 'web: budget startup-ms='
vgate_assert 01 serial-contains ' wait-ms='
vgate_assert 01 serial-contains ' render-ms='
vgate_assert 01 serial-contains ' settle-ms='
vgate_assert 01 serial-absent 'web: budget over'
vgate_assert 01 serial-contains 'web: settled'
vgate_assert 01 serial-contains 'web: repaint items='
vgate_assert 01 serial-contains 'web: ready'
vgate_assert 01 serial-absent 'web: error'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 snapshot-archive 'snap-01-*.raw' tools/gate/spec-support/live-web.pyar assert-01-snapshot-01

# --- boot 02: a pointer click on the in-page link replaces the page ------
# The click lands on the link at the page's top-left; the second step parks
# the OS cursor at (700,650), outside the 512x288 viewport the exact
# presentation comparator grades, so the shim's cursor overlay cannot ride
# into the reference frame. The click itself is unchanged.
# #3913: exactly ONE capture, armed on the post-navigation marker. Arming a
# second one on the pre-click `web: settled` made the graded raw depend on a
# race: the causal settle wait holds a request while the scene is dirty (up
# to 1 s), the click lands inside that window, and the "initial" capture then
# streamed the NEXT page with the cursor still on the click point — a frame
# that was neither of the two states the leg names, and the cursor overlay
# then cost 135 pixels against `next`. The initial-capture duty is run 01's
# (page.png exact presentation); this leg grades the replaced page.
vgate_run 02 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-02' \
    --script '$RUN_DIR/script-nav.txt' \
    --script2 '$RUN_DIR/script-navshot.txt' --script2-after 'web: navigated' --script2-delay 4 \
    --pointer-virtio "42,95,c ; 700,650" --pointer-virtio-after "web: settled" \
    --snapshot-after 'snap-go' \
    --script-expect "web: nav-ready" --script-expect-tail 6 --timeout 120

# #1586: EVERY boot that launches WEB asserts the absence, not just the old
# 01/03/11. The guest printed `web: budget over startup ...` in all thirteen
# WEB boots for months while only three looked, which is why the red set
# looked load-driven. Measured then: startup=10048ms (7013ms of it vi.WmPeers
# retrying for a WM seat that does not exist on the shim path, 3022ms the four
# faces). After the fix: startup=3029-3054ms, so the absence is true everywhere
# and a real regression trips it in whichever boot it happens. Boot 12 is
# deliberately NOT asserted: it launches GOFETCH, not WEB, and prints no
# `web:` line at all (an absence there could only ever be vacuous).
vgate_assert 02 serial-absent 'web: budget over'
vgate_assert 02 serial-contains 'web: settled'
vgate_assert 02 serial-contains 'web: ev kind=3'
vgate_assert 02 serial-contains 'web: nav /host/NEXT.HTML'
vgate_assert 02 serial-contains 'web: navigated'
vgate_assert 02 serial-contains 'web: nav-ready'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 snapshot-archive 'snap-02-*.raw' tools/gate/spec-support/live-web.pyar assert-02-snapshot-01

# --- boot 03: HTTP fetch over the host TCP responder --------------------
vgate_run 03 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-03' \
    --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 --net-tcp-respond 10.0.0.2:80 \
    --script '$RUN_DIR/script-fetch.txt' \
    --snapshot-after "web: settled" \
    --snapshot-after "web: repaint" \
    --script-expect "web: ready" --timeout 120

vgate_assert 03 serial-contains 'web: url http://10.0.0.2/'
vgate_assert 03 serial-contains 'web: parse nodes='
vgate_assert 03 serial-contains 'web: paint items='
vgate_assert 03 serial-contains 'web: settled'
vgate_assert 03 serial-contains 'web: repaint items='
vgate_assert 03 serial-contains 'web: ready'
vgate_assert 03 serial-contains 'web: budget startup-ms='
vgate_assert 03 serial-absent 'web: budget over'
vgate_assert 03 serial-absent 'web: error'
vgate_assert 03 serial-absent 'web: poll err='
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 output-contains "NET-TCP: answered the guest's HTTP request with 200 OK"
vgate_assert 03 snapshot-archive 'snap-03-*.raw' tools/gate/spec-support/live-web.pyar assert-03-snapshot-01

# --- boot 04: a missing target renders an error page, still settles -----
vgate_run 04 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-04' \
    --script '$RUN_DIR/script-missing.txt' \
    --snapshot-after "web: settled" \
    --snapshot-after "web: repaint" \
    --script-expect "web: ready" --timeout 120

vgate_assert 04 serial-absent 'web: budget over'
vgate_assert 04 serial-contains 'web: open id='
vgate_assert 04 serial-contains 'web: error file'
vgate_assert 04 serial-contains 'web: settled'
vgate_assert 04 serial-contains 'web: repaint items='
vgate_assert 04 serial-contains 'web: ready'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 snapshot-archive 'snap-04-*.raw' tools/gate/spec-support/live-web.pyar assert-04-snapshot-01

# --- boot 05: https is TLS, never a cleartext GET -------------------------
# The host TCP responder IS armed for 10.0.0.2:80, so a silent downgrade to
# plain http would print web: fetch and a NET-TCP 200. WEB.ELF instead
# tls.Dials :80; the handshake fails closed on the HTTP peer (not a hang),
# and the GET is never armed.
vgate_run 05 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-05' \
    --net '$RUN_DIR/cap5.bin' --net-arp-respond 10.0.0.2 --net-tcp-respond 10.0.0.2:80 \
    --script '$RUN_DIR/script-https.txt' \
    --snapshot-after "web: settled" \
    --snapshot-after "web: repaint" \
    --script-expect "web: ready" --timeout 120

vgate_assert 05 serial-absent 'web: budget over'
vgate_assert 05 serial-contains 'web: url https://10.0.0.2:80/'
vgate_assert 05 serial-contains 'web: error tls'
vgate_assert 05 serial-contains 'web: ready'
vgate_assert 05 serial-absent 'web: fetch '
vgate_assert 05 serial-absent 'FETCHS.BIN'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 python-archive tools/gate/spec-support/live-web.pyar assert-05-python-01

# --- boot 06: a hostname is refused (no resolver), not attempted ---------
vgate_run 06 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-06' \
    --script '$RUN_DIR/script-dns.txt' \
    --snapshot-after "web: settled" \
    --snapshot-after "web: repaint" \
    --script-expect "web: ready" --timeout 120

vgate_assert 06 serial-absent 'web: budget over'
vgate_assert 06 serial-contains 'web: error dns'
vgate_assert 06 serial-contains 'web: ready'
vgate_assert 06 serial-absent 'web: fetch '
vgate_assert 06 serial-absent '[EXC] parking:'

# --- boot 07: a malformed URL is a defined error, not a hang -------------
vgate_run 07 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-07' \
    --script '$RUN_DIR/script-badurl.txt' \
    --snapshot-after "web: settled" \
    --snapshot-after "web: repaint" \
    --script-expect "web: ready" --timeout 120

vgate_assert 07 serial-absent 'web: budget over'
vgate_assert 07 serial-contains 'web: error url'
vgate_assert 07 serial-contains 'web: ready'
vgate_assert 07 serial-absent 'web: fetch '
vgate_assert 07 serial-absent '[EXC] parking:'

# --- boot 08: a load in flight can be stopped (cancel) -------------------
# The guest's request is relayed to the silent host peer (see the first setup
# hook), so the browser is genuinely waiting when the injected `x` arrives:
# the assert requires the cancel, not a fast connection failure.
vgate_run 08 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-08' \
    --net '$RUN_DIR/cap8.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:80:relay --net-tcp-respond-relay 127.0.0.1:45871 \
    --script '$RUN_DIR/script-slow.txt' \
    --input-chords x --input-chords-after "web: fetch " \
    --snapshot-after "web: settled" \
    --snapshot-after "web: repaint" \
    --script-expect "web: ready" --timeout 180

vgate_assert 08 serial-absent 'web: budget over'
vgate_assert 08 serial-absent '[EXC] parking:'
vgate_assert 08 serial-contains 'web: fetch 10.0.0.2/'
vgate_assert 08 python-archive tools/gate/spec-support/live-web.pyar assert-08-python-01

# --- boot 09: the stores are written, and they land on the host share ----
# Fetch with the responder armed, then save the page. The python assert reads
# the share itself, so this is evidence of a persistent store, not of a
# marker the app printed about itself.
vgate_run 09 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-09' \
    --net '$RUN_DIR/cap9.bin' --net-arp-respond 10.0.0.2 --net-tcp-respond 10.0.0.2:80 \
    --script '$RUN_DIR/script-store.txt' \
    --input-chords s --input-chords-after "web: ready" \
    --snapshot-after "web: repaint" \
    --script-expect "web: download " --timeout 180

vgate_assert 09 serial-absent 'web: budget over'
vgate_assert 09 serial-contains 'web: stores '
vgate_assert 09 serial-contains 'web: cache store '
vgate_assert 09 serial-contains 'web: download '
vgate_assert 09 serial-absent '[EXC] parking:'
vgate_assert 09 python-archive tools/gate/spec-support/live-web.pyar assert-09-python-01

# --- boot 10: the store survives a restart, and serves an offline copy ---
# A second, independent boot with NO responder: the connection cannot be
# answered, so the browser must fall back to what it stored in boot 09 and
# say so. The boot-time inventory is what proves the rows were read back
# from disk.
vgate_run 10 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-10' \
    --net '$RUN_DIR/cap10.bin' --net-arp-respond 10.0.0.2 \
    --script '$RUN_DIR/script-offline.txt' \
    --snapshot-after "web: settled" \
    --snapshot-after "web: repaint" \
    --script-expect "web: ready" --timeout 180

vgate_assert 10 serial-absent 'web: budget over'
vgate_assert 10 serial-contains 'web: offline http://10.0.0.2/'
vgate_assert 10 serial-contains 'web: settled'
vgate_assert 10 serial-absent 'web: error tcp'
vgate_assert 10 serial-absent '[EXC] parking:'
vgate_assert 10 python-archive tools/gate/spec-support/live-web.pyar assert-10-python-01
vgate_assert 10 snapshot-archive 'snap-10-*.raw' tools/gate/spec-support/live-web.pyar assert-10-snapshot-01

# --- boot 11: a hostile page is inert ------------------------------------
# The fixture carries a script whose body would fetch a URL and read a local
# file, an iframe/object/img pointing at the browser's own store files, and
# javascript:/file: links. This browser has no JavaScript and no way for an
# element to act on an attribute, so the page must render as text with no
# request armed, no file read, and no extra syscall path.
vgate_run 11 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-11' \
    --script '$RUN_DIR/script-hostile.txt' \
    --snapshot-after "web: settled" \
    --snapshot-after "web: repaint" \
    --script-expect "web: ready" --timeout 120

vgate_assert 11 serial-contains 'web: parse nodes='
vgate_assert 11 serial-contains 'web: settled'
vgate_assert 11 serial-contains 'web: budget startup-ms='
vgate_assert 11 serial-contains ' wait-ms='
vgate_assert 11 serial-contains ' render-ms='
vgate_assert 11 serial-contains ' settle-ms='
vgate_assert 11 serial-absent 'web: fetch'
vgate_assert 11 serial-absent 'web: error'
vgate_assert 11 serial-absent 'web: download'
vgate_assert 11 serial-absent 'web: budget over'
vgate_assert 11 serial-absent '[EXC] parking:'
vgate_assert 11 snapshot-archive 'snap-11-*.raw' tools/gate/spec-support/live-web.pyar assert-11-snapshot-01

# --- boot 12: GOFETCH.ELF https in-process (issue #1447) ------------------
# The host TLS 1.3 fixture peer (setup hook) is relayed at 10.0.0.2:24533.
# GOFETCH dials in-process via tls.Dial; FETCHS.BIN is not exec'd. The
# handshake and GET complete in this process (single goroutine).
# M71k (#1570): FETCHS.BIN no longer exists, so the serial-absent probe
# below can no longer be proven "by a binary that is not built" -- it is
# the identity the retired live-tls13 spec named.
vgate_run 12 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-12' \
    --net '$RUN_DIR/cap12.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:24533:relay --net-tcp-respond-relay 127.0.0.1:24533 \
    --script '$RUN_DIR/script-gofetch.txt' \
    --script-expect "gofetch: ready" --timeout 180

vgate_assert 12 serial-contains 'gofetch: open id='
vgate_assert 12 serial-contains 'gofetch: url https://10.0.0.2:24533/'
vgate_assert 12 serial-contains 'gofetch: dial 10.0.0.2 24533 leaf.example.com'
vgate_assert 12 serial-contains 'gofetch: handshake ok'
vgate_assert 12 serial-contains 'gofetch: request sent'
vgate_assert 12 serial-contains 'live-web-https-ok'
vgate_assert 12 serial-contains 'gofetch: body complete'
vgate_assert 12 serial-contains 'gofetch: ready'
vgate_assert 12 serial-absent 'FETCHS.BIN'
vgate_assert 12 serial-absent 'gofetch: helper'
vgate_assert 12 serial-absent 'gofetch: tcp'
vgate_assert 12 serial-absent 'gofetch: error'
vgate_assert 12 serial-absent 'web: fetch '
vgate_assert 12 serial-absent 'GET / HTTP'
vgate_assert 12 serial-absent 'fatal error: runtime: cannot allocate memory'
vgate_assert 12 serial-absent '[EXC] parking:'
vgate_assert 12 python-archive tools/gate/spec-support/live-web.pyar assert-12-python-01

# --- boot 13: M69b console-ink re-measure in the web boot (#1592) ----------
# live-web 01-12 are shim-compositing (GOTABWM.ELF is not on the share;
# serial: "wm: autostart gotabwm: GOTABWM.ELF not on the share"). The
# M69b numbers came from this shape. Observed 2026-09-21 on this spec's
# first boot-13 run (macOS 27.2 / arm64, VZ): after web: settled, the
# band below WEB.ELF's 40,28 512x384 window held console-green
# 4747/82792 (5.734%) at +3 s and 4646/82792 (5.612%) at +20 s -- the
# M69b ~5.8% 20 s figure, already at plateau. Kernel fg_rgb = 0x00ff00.
# There is no seat, so paint_scene still blits the full-screen terminal
# and this probe pins that ink. A seated boot is go-wm-console-ink
# (#1561): paint_scene skips the terminal blit while the seat owns the
# layer (M71c) but the present must still flush. Skipping the drain
# outright leaves the pre-seat console frame (measured 1789 green pixels).
#
# The +3 s sample is a console-retention re-measure, not a console-speed
# product gate. WEB owns the foreground and prints its one-line pump, so
# at +3 s the uncovered band still holds too few rows to reach the pinned
# M69b band (observed 2026-11-18: 0 green at +3 s, 7.7 % at +20 s). The
# burst below is an explicit bounded workload -- 48 echo lines of 32 green
# glyphs -- emitted BEFORE the existing capture marker, so the +3 s frame
# samples the same retained console rows the +20 s frame does. The 3 s /
# 17 s delays, the window geometry, the WEB window-paint precondition and
# the 2-12 % console-green bounds are unchanged.
vgate_file script-ink-3s.txt <<'EOF'
echo console-burst-00-pumps=0123456789
echo console-burst-01-pumps=0123456789
echo console-burst-02-pumps=0123456789
echo console-burst-03-pumps=0123456789
echo console-burst-04-pumps=0123456789
echo console-burst-05-pumps=0123456789
echo console-burst-06-pumps=0123456789
echo console-burst-07-pumps=0123456789
echo console-burst-08-pumps=0123456789
echo console-burst-09-pumps=0123456789
echo console-burst-10-pumps=0123456789
echo console-burst-11-pumps=0123456789
echo console-burst-12-pumps=0123456789
echo console-burst-13-pumps=0123456789
echo console-burst-14-pumps=0123456789
echo console-burst-15-pumps=0123456789
echo console-burst-16-pumps=0123456789
echo console-burst-17-pumps=0123456789
echo console-burst-18-pumps=0123456789
echo console-burst-19-pumps=0123456789
echo console-burst-20-pumps=0123456789
echo console-burst-21-pumps=0123456789
echo console-burst-22-pumps=0123456789
echo console-burst-23-pumps=0123456789
echo console-burst-24-pumps=0123456789
echo console-burst-25-pumps=0123456789
echo console-burst-26-pumps=0123456789
echo console-burst-27-pumps=0123456789
echo console-burst-28-pumps=0123456789
echo console-burst-29-pumps=0123456789
echo console-burst-30-pumps=0123456789
echo console-burst-31-pumps=0123456789
echo console-burst-32-pumps=0123456789
echo console-burst-33-pumps=0123456789
echo console-burst-34-pumps=0123456789
echo console-burst-35-pumps=0123456789
echo console-burst-36-pumps=0123456789
echo console-burst-37-pumps=0123456789
echo console-burst-38-pumps=0123456789
echo console-burst-39-pumps=0123456789
echo console-burst-40-pumps=0123456789
echo console-burst-41-pumps=0123456789
echo console-burst-42-pumps=0123456789
echo console-burst-43-pumps=0123456789
echo console-burst-44-pumps=0123456789
echo console-burst-45-pumps=0123456789
echo console-burst-46-pumps=0123456789
echo console-burst-47-pumps=0123456789
echo web-ink-3s
EOF

vgate_file script-ink-20s.txt <<'EOF'
echo web-ink-20s
echo web-ink-done
EOF

vgate_run 13 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/ink' \
    --script '$RUN_DIR/script-local.txt' \
    --script2 '$RUN_DIR/script-ink-3s.txt' --script2-after "web: settled" --script2-delay 3 \
    --snapshot-after "web-ink-3s" \
    --script3 '$RUN_DIR/script-ink-20s.txt' --script3-after "web-ink-3s" --script3-delay 17 \
    --snapshot-after "web-ink-20s" \
    --script-expect "web-ink-done" --timeout 180

vgate_assert 13 serial-absent 'web: budget over'
vgate_assert 13 serial-contains 'web: settled'
# The bounded burst really ran before the capture marker (its last line
# precedes web-ink-3s); the pixel hook below proves those rows painted.
vgate_assert 13 serial-contains 'console-burst-47-pumps=0123456789'
vgate_assert 13 serial-contains 'web-ink-3s'
vgate_assert 13 serial-contains 'web-ink-20s'
vgate_assert 13 serial-contains 'web-ink-done'
vgate_assert 13 serial-absent '[EXC] parking:'
vgate_assert 13 snapshot-archive 'ink-0.raw' tools/gate/spec-support/live-web.pyar assert-13-snapshot-01
vgate_assert 13 snapshot-archive 'ink-1.raw' tools/gate/spec-support/live-web.pyar assert-13-snapshot-02
vgate_assert 13 python-archive tools/gate/spec-support/live-web.pyar assert-13-python-01

# --- boot 14: M70d shard 1 corpus page, on the surviving consumer --------
# M71i (#1568): inherited from the retired live-doc-web boot 05. The fixture
# (CERN's first-website hub) is the corpus's own pinned bytes, and the page is
# readable from the compiled-in UA table alone -- no cascade, no script (ADR
# 0028 D2). The probe asserts a multi-paragraph real page, not a marker: the
# retired boot pinned 16 px of h1 ink, this one pins ink bands and text ink
# inside the client box so a page that failed to lay out cannot pass on its
# own `settled`.
vgate_run 14 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-14' \
    --script '$RUN_DIR/script-corpus.txt' \
    --snapshot-after "web: settled" \
    --snapshot-after "web: repaint" \
    --script-expect "web: ready" --timeout 180

vgate_assert 14 serial-absent 'web: budget over'
vgate_assert 14 serial-contains 'web: url /host/CORPUS.HTML'
vgate_assert 14 serial-contains 'web: parse nodes='
vgate_assert 14 serial-contains 'web: layout blocks='
vgate_assert 14 serial-contains 'web: paint items='
vgate_assert 14 serial-contains 'web: settled'
vgate_assert 14 serial-contains 'web: ready'
vgate_assert 14 serial-absent 'web: error'
vgate_assert 14 serial-absent '[EXC] parking:'
vgate_assert 14 snapshot-archive 'snap-14-*.raw' tools/gate/spec-support/live-web.pyar assert-14-snapshot-01

# 15: type Wikipedia, click its internal link, back/forward/back, then GET.
# The fixed 2.5 s pointer transport pacing includes inert toolbar moves while
# the translated URL strokes arrive; every transition is independently pinned
# by program nav markers, real peer GET lines and final pixels.
vgate_run 15 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-15' \
    --net '$RUN_DIR/cap15.bin' --net-arp-respond 93.184.216.34 \
    --net-dns-respond 93.184.216.34 \
    --net-tcp-respond 93.184.216.34:24560:relay --net-tcp-respond-relay 127.0.0.1:24560 \
    --script '$RUN_DIR/script-m93-start.txt' \
    --input-string $'https://en.wikipedia.org:24560/wiki/Harbor\n' --input-string-after 'web: url-focus' \
    --pointer-virtio '100,68,c;100,68;100,68;100,68;100,68;100,68;100,68;100,68;100,68;100,68;100,68;100,68;100,68;100,68;100,68;100,68;100,68;100,68;100,68;100,68;42,95,c;50,67,c;66,67,c;50,67,c;515,123,c' \
    --pointer-virtio-after 'web: ready' \
    --snapshot-after 'web: nav https://en.wikipedia.org:24560/wiki/Harbor' \
    --snapshot-after 'web: nav https://en.wikipedia.org:24560/w/index.php?search=Zig' \
    --script-expect 'web: nav-ready n=6' --timeout 240

vgate_assert 15 serial-contains 'web: url-focus'
vgate_assert 15 serial-contains 'web: dns en.wikipedia.org 93.184.216.34'
vgate_assert 15 serial-contains 'web: tls en.wikipedia.org virelai-gate-roots-2026-09-14'
vgate_assert 15 serial-contains 'web: nav https://en.wikipedia.org:24560/m93-next'
vgate_assert 15 serial-contains 'web: history back'
vgate_assert 15 serial-contains 'web: history forward'
vgate_assert 15 serial-contains 'web: form-get'
vgate_assert 15 serial-contains 'web: nav https://en.wikipedia.org:24560/w/index.php?search=Zig'
vgate_assert 15 serial-contains 'web: nav-ready n=6'
vgate_assert 15 serial-absent 'web: error'
vgate_assert 15 serial-absent 'web: budget over'
vgate_assert 15 serial-absent '[EXC] parking:'
vgate_assert 15 python-archive tools/gate/spec-support/live-web.pyar assert-15-python-01
vgate_assert 15 snapshot-archive 'snap-15-*.raw' tools/gate/spec-support/live-web.pyar assert-15-snapshot-01

# 16/17: independently type GitHub/MDN and follow one original internal link.
vgate_run 16 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-16' \
    --net '$RUN_DIR/cap16.bin' --net-arp-respond 93.184.216.34 --net-dns-respond 93.184.216.34 \
    --net-tcp-respond 93.184.216.34:24560:relay --net-tcp-respond-relay 127.0.0.1:24560 \
    --script '$RUN_DIR/script-m93-start.txt' \
    --input-chords ctrl-l --input-chords-after 'web: ready' \
    --input-string $'https://github.com:24560/mattn/go-runewidth\n' --input-string-after 'web: url-focus' \
    --pointer-virtio '42,95,c' --pointer-virtio-after 'web: nav https://github.com:24560/mattn/go-runewidth' \
    --snapshot-after 'web: nav https://github.com:24560/m93-next' \
    --script-expect 'web: nav-ready n=2' --timeout 240

vgate_assert 16 serial-contains 'web: dns github.com 93.184.216.34'
vgate_assert 16 serial-contains 'web: tls github.com virelai-gate-roots-2026-09-14'
vgate_assert 16 serial-contains 'web: nav https://github.com:24560/m93-next'
vgate_assert 16 serial-contains 'web: nav-ready n=2'
vgate_assert 16 serial-absent 'web: error'
vgate_assert 16 serial-absent 'web: budget over'
vgate_assert 16 serial-absent '[EXC] parking:'
vgate_assert 16 python-archive tools/gate/spec-support/live-web.pyar assert-16-python-01
vgate_assert 16 snapshot-archive 'snap-16-*.raw' tools/gate/spec-support/live-web.pyar assert-16-snapshot-01

vgate_run 17 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-17' \
    --net '$RUN_DIR/cap17.bin' --net-arp-respond 93.184.216.34 --net-dns-respond 93.184.216.34 \
    --net-tcp-respond 93.184.216.34:24560:relay --net-tcp-respond-relay 127.0.0.1:24560 \
    --script '$RUN_DIR/script-m93-start.txt' \
    --input-chords ctrl-l --input-chords-after 'web: ready' \
    --input-string $'https://developer.mozilla.org:24560/en-US/docs/Web/CSS/display\n' --input-string-after 'web: url-focus' \
    --pointer-virtio '42,95,c' --pointer-virtio-after 'web: nav https://developer.mozilla.org:24560/en-US/docs/Web/CSS/display' \
    --snapshot-after 'web: nav https://developer.mozilla.org:24560/m93-next' \
    --script-expect 'web: nav-ready n=2' --timeout 240

vgate_assert 17 serial-contains 'web: dns developer.mozilla.org 93.184.216.34'
vgate_assert 17 serial-contains 'web: tls developer.mozilla.org virelai-gate-roots-2026-09-14'
vgate_assert 17 serial-contains 'web: nav https://developer.mozilla.org:24560/m93-next'
vgate_assert 17 serial-contains 'web: nav-ready n=2'
vgate_assert 17 serial-absent 'web: error'
vgate_assert 17 serial-absent 'web: budget over'
vgate_assert 17 serial-absent '[EXC] parking:'
vgate_assert 17 python-archive tools/gate/spec-support/live-web.pyar assert-17-python-01
vgate_assert 17 snapshot-archive 'snap-17-*.raw' tools/gate/spec-support/live-web.pyar assert-17-snapshot-01

# 18: name mismatch. Reverting the browser verification/SNI name to the old
# leaf.example.com incorrectly passes this peer and makes this negative red.
vgate_run 18 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --net '$RUN_DIR/cap18.bin' --net-arp-respond 93.184.216.34 --net-dns-respond 93.184.216.34 \
    --net-tcp-respond 93.184.216.34:24561:relay --net-tcp-respond-relay 127.0.0.1:24561 \
    --script '$RUN_DIR/script-m93-name.txt' \
    --script2 '$RUN_DIR/script-arp-probe.txt' --script2-after 'net arp: request for 93.184.216.34 sent' --script2-delay 1 \
    --host-cmd-after 'net arp: 93.184.216.34 is at 02:00:00:00:00:02:send-serial' \
    --host-serial-send 'exec WEB.ELF --dns=93.184.216.34 https://wrong.example.com:24561/' \
    --script-expect 'web: error tls-hostname-mismatch' --timeout 180

vgate_assert 18 serial-contains 'net arp: 93.184.216.34 is at 02:00:00:00:00:02'
vgate_assert 18 serial-contains 'web: error tls-hostname-mismatch'
vgate_assert 18 serial-contains 'web: ready'
vgate_assert 18 serial-absent 'web: fetch '
vgate_assert 18 serial-absent 'web: tls '
vgate_assert 18 serial-absent 'web: budget over'
vgate_assert 18 serial-absent '[EXC] parking:'
vgate_assert 18 python-archive tools/gate/spec-support/live-web.pyar assert-18-python-01

vgate_run 19 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --net '$RUN_DIR/cap19.bin' --net-arp-respond 93.184.216.34 --net-dns-respond 93.184.216.34 \
    --net-tcp-respond 93.184.216.34:24562:relay --net-tcp-respond-relay 127.0.0.1:24562 \
    --script '$RUN_DIR/script-m93-expired.txt' \
    --script2 '$RUN_DIR/script-arp-probe.txt' --script2-after 'net arp: request for 93.184.216.34 sent' --script2-delay 1 \
    --host-cmd-after 'net arp: 93.184.216.34 is at 02:00:00:00:00:02:send-serial' \
    --host-serial-send 'exec WEB.ELF --dns=93.184.216.34 https://en.wikipedia.org:24562/' \
    --script-expect 'web: error tls-expired' --timeout 180

vgate_assert 19 serial-contains 'net arp: 93.184.216.34 is at 02:00:00:00:00:02'
vgate_assert 19 serial-contains 'web: error tls-expired'
vgate_assert 19 serial-absent 'web: fetch '
vgate_assert 19 serial-absent 'web: tls '
vgate_assert 19 serial-absent 'web: budget over'
vgate_assert 19 serial-absent '[EXC] parking:'

# 20: the real production build must reject the very CA that gate builds trust.
vgate_run 20 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --net '$RUN_DIR/cap20.bin' --net-arp-respond 93.184.216.34 --net-dns-respond 93.184.216.34 \
    --net-tcp-respond 93.184.216.34:24560:relay --net-tcp-respond-relay 127.0.0.1:24560 \
    --script '$RUN_DIR/script-m93-production.txt' \
    --script2 '$RUN_DIR/script-arp-probe.txt' --script2-after 'net arp: request for 93.184.216.34 sent' --script2-delay 1 \
    --host-cmd-after 'net arp: 93.184.216.34 is at 02:00:00:00:00:02:send-serial' \
    --host-serial-send 'exec WEB-PROD.ELF --dns=93.184.216.34 https://en.wikipedia.org:24560/' \
    --script-expect 'web: error tls-unknown-root' --timeout 180

vgate_assert 20 serial-contains 'tls: roots virelai-nss-15-940706e6f856'
vgate_assert 20 serial-contains 'net arp: 93.184.216.34 is at 02:00:00:00:00:02'
vgate_assert 20 serial-contains 'web: error tls-unknown-root'
vgate_assert 20 serial-absent 'web: fetch '
vgate_assert 20 serial-absent 'web: tls '
vgate_assert 20 serial-absent 'web: budget over'
vgate_assert 20 serial-absent '[EXC] parking:'

# 21: cold largest retained-work reference and actual kernel ownership receipt.
# Receipt sampling is anchored after the program's published frame, not an
# estimated heap counter. The script's receipt text is independently asserted.
vgate_run 21 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-m93-largest.txt' \
    --script2 '$RUN_DIR/script-m93-receipt.txt' --script2-after 'web: ready' \
    --script-expect 'record_failures=0 unrecorded_pages=0 reaped=0' --timeout 180

vgate_assert 21 serial-contains 'web: url /host/M93-LARGEST.HTML'
vgate_assert 21 serial-contains 'web: settled'
vgate_assert 21 serial-contains 'web: ready'
vgate_assert 21 serial-contains 'runtime-receipt: pid='
vgate_assert 21 serial-absent 'web: budget over'
vgate_assert 21 serial-absent 'web: error'
vgate_assert 21 serial-absent '[EXC] parking:'
vgate_assert 21 python-archive tools/gate/spec-support/live-web.pyar assert-21-python-01

# --- boot 22: M93g reference 'borders' -- in-guest render vs approved golden --
# One page, one boot, one exec. The boot ends on `web: ready`, printed after
# the repaint's present; the snapshot assert runs the ADR 0028 D9 comparator,
# which crops by WEB's own viewport marker and requires the exact manifest hash.
vgate_run 22 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-22' \
    --script '$RUN_DIR/script-ref-borders.txt' \
    --snapshot-after 'web: repaint' \
    --script-expect 'web: ready' --timeout 120

vgate_assert 22 serial-contains 'web: url /host/BORDERS.HTML'
vgate_assert 22 serial-contains 'web: parse nodes='
vgate_assert 22 serial-contains 'web: layout blocks='
vgate_assert 22 serial-contains 'web: paint items='
vgate_assert 22 serial-contains 'web: fonts truetype(inter+firacode) ui=truetype mono=truetype'
vgate_assert 22 serial-contains 'web: viewport css=1280x720 x=0 y=64 w=512 h=288 s=0'
vgate_assert 22 serial-contains 'web: settled'
vgate_assert 22 serial-contains 'web: repaint items='
vgate_assert 22 serial-contains 'web: ready'
vgate_assert 22 serial-absent 'web: error'
vgate_assert 22 serial-absent 'web: budget over'
vgate_assert 22 serial-absent '[EXC] parking:'
vgate_assert 22 snapshot-archive 'snap-22-*.raw' tools/gate/spec-support/live-web.pyar assert-22-snapshot-01

# --- boot 23: M93g reference 'box-model' -- in-guest render vs approved golden --
# One page, one boot, one exec. The boot ends on `web: ready`, printed after
# the repaint's present; the snapshot assert runs the ADR 0028 D9 comparator,
# which crops by WEB's own viewport marker and requires the exact manifest hash.
vgate_run 23 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-23' \
    --script '$RUN_DIR/script-ref-box-model.txt' \
    --snapshot-after 'web: repaint' \
    --script-expect 'web: ready' --timeout 120

vgate_assert 23 serial-contains 'web: url /host/BOX-MODEL.HTML'
vgate_assert 23 serial-contains 'web: parse nodes='
vgate_assert 23 serial-contains 'web: layout blocks='
vgate_assert 23 serial-contains 'web: paint items='
vgate_assert 23 serial-contains 'web: fonts truetype(inter+firacode) ui=truetype mono=truetype'
vgate_assert 23 serial-contains 'web: viewport css=1280x720 x=0 y=64 w=512 h=288 s=0'
vgate_assert 23 serial-contains 'web: settled'
vgate_assert 23 serial-contains 'web: repaint items='
vgate_assert 23 serial-contains 'web: ready'
vgate_assert 23 serial-absent 'web: error'
vgate_assert 23 serial-absent 'web: budget over'
vgate_assert 23 serial-absent '[EXC] parking:'
vgate_assert 23 snapshot-archive 'snap-23-*.raw' tools/gate/spec-support/live-web.pyar assert-23-snapshot-01

# --- boot 24: M93g reference 'boxes-block' -- in-guest render vs approved golden --
# One page, one boot, one exec. The boot ends on `web: ready`, printed after
# the repaint's present; the snapshot assert runs the ADR 0028 D9 comparator,
# which crops by WEB's own viewport marker and requires the exact manifest hash.
vgate_run 24 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-24' \
    --script '$RUN_DIR/script-ref-boxes-block.txt' \
    --snapshot-after 'web: repaint' \
    --script-expect 'web: ready' --timeout 120

vgate_assert 24 serial-contains 'web: url /host/BOXES-BLOCK.HTML'
vgate_assert 24 serial-contains 'web: parse nodes='
vgate_assert 24 serial-contains 'web: layout blocks='
vgate_assert 24 serial-contains 'web: paint items='
vgate_assert 24 serial-contains 'web: fonts truetype(inter+firacode) ui=truetype mono=truetype'
vgate_assert 24 serial-contains 'web: viewport css=1280x720 x=0 y=64 w=512 h=288 s=0'
vgate_assert 24 serial-contains 'web: settled'
vgate_assert 24 serial-contains 'web: repaint items='
vgate_assert 24 serial-contains 'web: ready'
vgate_assert 24 serial-absent 'web: error'
vgate_assert 24 serial-absent 'web: budget over'
vgate_assert 24 serial-absent '[EXC] parking:'
vgate_assert 24 snapshot-archive 'snap-24-*.raw' tools/gate/spec-support/live-web.pyar assert-24-snapshot-01

# --- boot 25: M93g reference 'boxes-collapse' -- in-guest render vs approved golden --
# One page, one boot, one exec. The boot ends on `web: ready`, printed after
# the repaint's present; the snapshot assert runs the ADR 0028 D9 comparator,
# which crops by WEB's own viewport marker and requires the exact manifest hash.
vgate_run 25 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-25' \
    --script '$RUN_DIR/script-ref-boxes-collapse.txt' \
    --snapshot-after 'web: repaint' \
    --script-expect 'web: ready' --timeout 120

vgate_assert 25 serial-contains 'web: url /host/BOXES-COLLAPSE.HTML'
vgate_assert 25 serial-contains 'web: parse nodes='
vgate_assert 25 serial-contains 'web: layout blocks='
vgate_assert 25 serial-contains 'web: paint items='
vgate_assert 25 serial-contains 'web: fonts truetype(inter+firacode) ui=truetype mono=truetype'
vgate_assert 25 serial-contains 'web: viewport css=1280x720 x=0 y=64 w=512 h=288 s=0'
vgate_assert 25 serial-contains 'web: settled'
vgate_assert 25 serial-contains 'web: repaint items='
vgate_assert 25 serial-contains 'web: ready'
vgate_assert 25 serial-absent 'web: error'
vgate_assert 25 serial-absent 'web: budget over'
vgate_assert 25 serial-absent '[EXC] parking:'
vgate_assert 25 snapshot-archive 'snap-25-*.raw' tools/gate/spec-support/live-web.pyar assert-25-snapshot-01

# --- boot 26: M93g reference 'boxes-flex' -- in-guest render vs approved golden --
# One page, one boot, one exec. The boot ends on `web: ready`, printed after
# the repaint's present; the snapshot assert runs the ADR 0028 D9 comparator,
# which crops by WEB's own viewport marker and requires the exact manifest hash.
vgate_run 26 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-26' \
    --script '$RUN_DIR/script-ref-boxes-flex.txt' \
    --snapshot-after 'web: repaint' \
    --script-expect 'web: ready' --timeout 120

vgate_assert 26 serial-contains 'web: url /host/BOXES-FLEX.HTML'
vgate_assert 26 serial-contains 'web: parse nodes='
vgate_assert 26 serial-contains 'web: layout blocks='
vgate_assert 26 serial-contains 'web: paint items='
vgate_assert 26 serial-contains 'web: fonts truetype(inter+firacode) ui=truetype mono=truetype'
vgate_assert 26 serial-contains 'web: viewport css=1280x720 x=0 y=64 w=512 h=288 s=0'
vgate_assert 26 serial-contains 'web: settled'
vgate_assert 26 serial-contains 'web: repaint items='
vgate_assert 26 serial-contains 'web: ready'
vgate_assert 26 serial-absent 'web: error'
vgate_assert 26 serial-absent 'web: budget over'
vgate_assert 26 serial-absent '[EXC] parking:'
vgate_assert 26 snapshot-archive 'snap-26-*.raw' tools/gate/spec-support/live-web.pyar assert-26-snapshot-01

# --- boot 27: M93g reference 'colors' -- in-guest render vs approved golden --
# One page, one boot, one exec. The boot ends on `web: ready`, printed after
# the repaint's present; the snapshot assert runs the ADR 0028 D9 comparator,
# which crops by WEB's own viewport marker and requires the exact manifest hash.
vgate_run 27 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-27' \
    --script '$RUN_DIR/script-ref-colors.txt' \
    --snapshot-after 'web: repaint' \
    --script-expect 'web: ready' --timeout 120

vgate_assert 27 serial-contains 'web: url /host/COLORS.HTML'
vgate_assert 27 serial-contains 'web: parse nodes='
vgate_assert 27 serial-contains 'web: layout blocks='
vgate_assert 27 serial-contains 'web: paint items='
vgate_assert 27 serial-contains 'web: fonts truetype(inter+firacode) ui=truetype mono=truetype'
vgate_assert 27 serial-contains 'web: viewport css=1280x720 x=0 y=64 w=512 h=288 s=0'
vgate_assert 27 serial-contains 'web: settled'
vgate_assert 27 serial-contains 'web: repaint items='
vgate_assert 27 serial-contains 'web: ready'
vgate_assert 27 serial-absent 'web: error'
vgate_assert 27 serial-absent 'web: budget over'
vgate_assert 27 serial-absent '[EXC] parking:'
vgate_assert 27 snapshot-archive 'snap-27-*.raw' tools/gate/spec-support/live-web.pyar assert-27-snapshot-01

# --- boot 28: M93g reference 'degradation' -- in-guest render vs approved golden --
# One page, one boot, one exec. The boot ends on `web: ready`, printed after
# the repaint's present; the snapshot assert runs the ADR 0028 D9 comparator,
# which crops by WEB's own viewport marker and requires the exact manifest hash.
vgate_run 28 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-28' \
    --script '$RUN_DIR/script-ref-degradation.txt' \
    --snapshot-after 'web: repaint' \
    --script-expect 'web: ready' --timeout 120

vgate_assert 28 serial-contains 'web: url /host/DEGRADATION.HTML'
vgate_assert 28 serial-contains 'web: parse nodes='
vgate_assert 28 serial-contains 'web: layout blocks='
vgate_assert 28 serial-contains 'web: paint items='
vgate_assert 28 serial-contains 'web: fonts truetype(inter+firacode) ui=truetype mono=truetype'
vgate_assert 28 serial-contains 'web: viewport css=1280x720 x=0 y=64 w=512 h=288 s=0'
vgate_assert 28 serial-contains 'web: settled'
vgate_assert 28 serial-contains 'web: repaint items='
vgate_assert 28 serial-contains 'web: ready'
vgate_assert 28 serial-absent 'web: error'
vgate_assert 28 serial-absent 'web: budget over'
vgate_assert 28 serial-absent '[EXC] parking:'
vgate_assert 28 snapshot-archive 'snap-28-*.raw' tools/gate/spec-support/live-web.pyar assert-28-snapshot-01

# --- boot 29: M93g reference 'display-tables' -- in-guest render vs approved golden --
# One page, one boot, one exec. The boot ends on `web: ready`, printed after
# the repaint's present; the snapshot assert runs the ADR 0028 D9 comparator,
# which crops by WEB's own viewport marker and requires the exact manifest hash.
vgate_run 29 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-29' \
    --script '$RUN_DIR/script-ref-display-tables.txt' \
    --snapshot-after 'web: repaint' \
    --script-expect 'web: ready' --timeout 120

vgate_assert 29 serial-contains 'web: url /host/DISPLAY-TABLES.HTML'
vgate_assert 29 serial-contains 'web: parse nodes='
vgate_assert 29 serial-contains 'web: layout blocks='
vgate_assert 29 serial-contains 'web: paint items='
vgate_assert 29 serial-contains 'web: fonts truetype(inter+firacode) ui=truetype mono=truetype'
vgate_assert 29 serial-contains 'web: viewport css=1280x720 x=0 y=64 w=512 h=288 s=0'
vgate_assert 29 serial-contains 'web: settled'
vgate_assert 29 serial-contains 'web: repaint items='
vgate_assert 29 serial-contains 'web: ready'
vgate_assert 29 serial-absent 'web: error'
vgate_assert 29 serial-absent 'web: budget over'
vgate_assert 29 serial-absent '[EXC] parking:'
vgate_assert 29 snapshot-archive 'snap-29-*.raw' tools/gate/spec-support/live-web.pyar assert-29-snapshot-01

# --- boot 30: M93g reference 'flex' -- in-guest render vs approved golden --
# One page, one boot, one exec. The boot ends on `web: ready`, printed after
# the repaint's present; the snapshot assert runs the ADR 0028 D9 comparator,
# which crops by WEB's own viewport marker and requires the exact manifest hash.
vgate_run 30 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-30' \
    --script '$RUN_DIR/script-ref-flex.txt' \
    --snapshot-after 'web: repaint' \
    --script-expect 'web: ready' --timeout 120

vgate_assert 30 serial-contains 'web: url /host/FLEX.HTML'
vgate_assert 30 serial-contains 'web: parse nodes='
vgate_assert 30 serial-contains 'web: layout blocks='
vgate_assert 30 serial-contains 'web: paint items='
vgate_assert 30 serial-contains 'web: fonts truetype(inter+firacode) ui=truetype mono=truetype'
vgate_assert 30 serial-contains 'web: viewport css=1280x720 x=0 y=64 w=512 h=288 s=0'
vgate_assert 30 serial-contains 'web: settled'
vgate_assert 30 serial-contains 'web: repaint items='
vgate_assert 30 serial-contains 'web: ready'
vgate_assert 30 serial-absent 'web: error'
vgate_assert 30 serial-absent 'web: budget over'
vgate_assert 30 serial-absent '[EXC] parking:'
vgate_assert 30 snapshot-archive 'snap-30-*.raw' tools/gate/spec-support/live-web.pyar assert-30-snapshot-01

# --- boot 31: M93g reference 'fonts' -- in-guest render vs approved golden --
# One page, one boot, one exec. The boot ends on `web: ready`, printed after
# the repaint's present; the snapshot assert runs the ADR 0028 D9 comparator,
# which crops by WEB's own viewport marker and requires the exact manifest hash.
vgate_run 31 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-31' \
    --script '$RUN_DIR/script-ref-fonts.txt' \
    --snapshot-after 'web: repaint' \
    --script-expect 'web: ready' --timeout 120

vgate_assert 31 serial-contains 'web: url /host/FONTS.HTML'
vgate_assert 31 serial-contains 'web: parse nodes='
vgate_assert 31 serial-contains 'web: layout blocks='
vgate_assert 31 serial-contains 'web: paint items='
vgate_assert 31 serial-contains 'web: fonts truetype(inter+firacode) ui=truetype mono=truetype'
vgate_assert 31 serial-contains 'web: viewport css=1280x720 x=0 y=64 w=512 h=288 s=0'
vgate_assert 31 serial-contains 'web: settled'
vgate_assert 31 serial-contains 'web: repaint items='
vgate_assert 31 serial-contains 'web: ready'
vgate_assert 31 serial-absent 'web: error'
vgate_assert 31 serial-absent 'web: budget over'
vgate_assert 31 serial-absent '[EXC] parking:'
vgate_assert 31 snapshot-archive 'snap-31-*.raw' tools/gate/spec-support/live-web.pyar assert-31-snapshot-01

# --- boot 32: M93g reference 'forms' -- in-guest render vs pinned guest hash --
# One page, one boot, one exec. The boot ends on `web: ready`, printed after
# the repaint's present. Owner-authorized exception (#1999): the approved M93e
# golden predates M93f's intentional `[x]` checkbox overlay
# (TestInitialCheckedStateIsPaintedBeforeEditing), so no guest render can equal
# it. The comparator still enforces manifest, fonts, geometry and exact crop
# pixels -- but against the deterministic guest hash re-observed on 2026-11-15
# after M99m's coverage faces and M99o's linear-light blending moved glyph edge
# pixels (the guest's delta vs the approved golden is still exactly the 15-px
# checkbox-overlay region; original pin 3ba79ded... was observed 2026-10-08).
# Any drift in EITHER direction goes red.
vgate_run 32 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-32' \
    --script '$RUN_DIR/script-ref-forms.txt' \
    --snapshot-after 'web: repaint' \
    --script-expect 'web: ready' --timeout 120

vgate_assert 32 serial-contains 'web: url /host/FORMS.HTML'
vgate_assert 32 serial-contains 'web: parse nodes='
vgate_assert 32 serial-contains 'web: layout blocks='
vgate_assert 32 serial-contains 'web: paint items='
vgate_assert 32 serial-contains 'web: fonts truetype(inter+firacode) ui=truetype mono=truetype'
vgate_assert 32 serial-contains 'web: viewport css=1280x720 x=0 y=64 w=512 h=288 s=0'
vgate_assert 32 serial-contains 'web: settled'
vgate_assert 32 serial-contains 'web: repaint items='
vgate_assert 32 serial-contains 'web: ready'
vgate_assert 32 serial-absent 'web: error'
vgate_assert 32 serial-absent 'web: budget over'
vgate_assert 32 serial-absent '[EXC] parking:'
vgate_assert 32 snapshot-archive 'snap-32-*.raw' tools/gate/spec-support/live-web.pyar assert-32-snapshot-01

# --- boot 33: M93g reference 'github' -- in-guest render vs approved golden --
# One page, one boot, one exec. The boot ends on `web: ready`, printed after
# the repaint's present; the snapshot assert runs the ADR 0028 D9 comparator,
# which crops by WEB's own viewport marker and requires the exact manifest hash.
vgate_run 33 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-33' \
    --script '$RUN_DIR/script-ref-github.txt' \
    --snapshot-after 'web: repaint' \
    --script-expect 'web: ready' --timeout 120

vgate_assert 33 serial-contains 'web: url /host/GITHUB.HTML'
vgate_assert 33 serial-contains 'web: parse nodes='
vgate_assert 33 serial-contains 'web: layout blocks='
vgate_assert 33 serial-contains 'web: paint items='
vgate_assert 33 serial-contains 'web: fonts truetype(inter+firacode) ui=truetype mono=truetype'
vgate_assert 33 serial-contains 'web: viewport css=1280x720 x=0 y=64 w=512 h=288 s=0'
vgate_assert 33 serial-contains 'web: settled'
vgate_assert 33 serial-contains 'web: repaint items='
vgate_assert 33 serial-contains 'web: ready'
vgate_assert 33 serial-absent 'web: error'
vgate_assert 33 serial-absent 'web: budget over'
vgate_assert 33 serial-absent '[EXC] parking:'
vgate_assert 33 snapshot-archive 'snap-33-*.raw' tools/gate/spec-support/live-web.pyar assert-33-snapshot-01

# --- boot 34: M93g reference 'mdn' -- in-guest render vs approved golden --
# One page, one boot, one exec. The boot ends on `web: ready`, printed after
# the repaint's present; the snapshot assert runs the ADR 0028 D9 comparator,
# which crops by WEB's own viewport marker and requires the exact manifest hash.
vgate_run 34 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-34' \
    --script '$RUN_DIR/script-ref-mdn.txt' \
    --snapshot-after 'web: repaint' \
    --script-expect 'web: ready' --timeout 120

vgate_assert 34 serial-contains 'web: url /host/MDN.HTML'
vgate_assert 34 serial-contains 'web: parse nodes='
vgate_assert 34 serial-contains 'web: layout blocks='
vgate_assert 34 serial-contains 'web: paint items='
vgate_assert 34 serial-contains 'web: fonts truetype(inter+firacode) ui=truetype mono=truetype'
vgate_assert 34 serial-contains 'web: viewport css=1280x720 x=0 y=64 w=512 h=288 s=0'
vgate_assert 34 serial-contains 'web: settled'
vgate_assert 34 serial-contains 'web: repaint items='
vgate_assert 34 serial-contains 'web: ready'
vgate_assert 34 serial-absent 'web: error'
vgate_assert 34 serial-absent 'web: budget over'
vgate_assert 34 serial-absent '[EXC] parking:'
vgate_assert 34 snapshot-archive 'snap-34-*.raw' tools/gate/spec-support/live-web.pyar assert-34-snapshot-01

# --- boot 35: M93g reference 'selectors' -- in-guest render vs approved golden --
# One page, one boot, one exec. The boot ends on `web: ready`, printed after
# the repaint's present; the snapshot assert runs the ADR 0028 D9 comparator,
# which crops by WEB's own viewport marker and requires the exact manifest hash.
vgate_run 35 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-35' \
    --script '$RUN_DIR/script-ref-selectors.txt' \
    --snapshot-after 'web: repaint' \
    --script-expect 'web: ready' --timeout 120

vgate_assert 35 serial-contains 'web: url /host/SELECTORS.HTML'
vgate_assert 35 serial-contains 'web: parse nodes='
vgate_assert 35 serial-contains 'web: layout blocks='
vgate_assert 35 serial-contains 'web: paint items='
vgate_assert 35 serial-contains 'web: fonts truetype(inter+firacode) ui=truetype mono=truetype'
vgate_assert 35 serial-contains 'web: viewport css=1280x720 x=0 y=64 w=512 h=288 s=0'
vgate_assert 35 serial-contains 'web: settled'
vgate_assert 35 serial-contains 'web: repaint items='
vgate_assert 35 serial-contains 'web: ready'
vgate_assert 35 serial-absent 'web: error'
vgate_assert 35 serial-absent 'web: budget over'
vgate_assert 35 serial-absent '[EXC] parking:'
vgate_assert 35 snapshot-archive 'snap-35-*.raw' tools/gate/spec-support/live-web.pyar assert-35-snapshot-01

# --- boot 36: M93g reference 'wikipedia' -- in-guest render vs approved golden --
# One page, one boot, one exec. The boot ends on `web: ready`, printed after
# the repaint's present; the snapshot assert runs the ADR 0028 D9 comparator,
# which crops by WEB's own viewport marker and requires the exact manifest hash.
vgate_run 36 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-36' \
    --script '$RUN_DIR/script-ref-wikipedia.txt' \
    --snapshot-after 'web: repaint' \
    --script-expect 'web: ready' --timeout 120

vgate_assert 36 serial-contains 'web: url /host/WIKIPEDIA.HTML'
vgate_assert 36 serial-contains 'web: parse nodes='
vgate_assert 36 serial-contains 'web: layout blocks='
vgate_assert 36 serial-contains 'web: paint items='
vgate_assert 36 serial-contains 'web: fonts truetype(inter+firacode) ui=truetype mono=truetype'
vgate_assert 36 serial-contains 'web: viewport css=1280x720 x=0 y=64 w=512 h=288 s=0'
vgate_assert 36 serial-contains 'web: settled'
vgate_assert 36 serial-contains 'web: repaint items='
vgate_assert 36 serial-contains 'web: ready'
vgate_assert 36 serial-absent 'web: error'
vgate_assert 36 serial-absent 'web: budget over'
vgate_assert 36 serial-absent '[EXC] parking:'
vgate_assert 36 snapshot-archive 'snap-36-*.raw' tools/gate/spec-support/live-web.pyar assert-36-snapshot-01

# --- boot 37: M99p reference 'fonts-family' -- serif role end to end ------
# One page, one boot, one exec. font-family:serif must reach the registry's
# serif role (Noto Serif) in the guest, not alias to Inter: the probe's
# serif-face/serif-resolve markers prove the role loaded and the comparator
# grades the pixels against the approved golden.
vgate_run 37 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-37' \
    --script '$RUN_DIR/script-ref-fonts-family.txt' \
    --snapshot-after 'web: repaint' \
    --script-expect 'web: ready' --timeout 120

vgate_assert 37 serial-contains 'web: url /host/FONTS-FAMILY.HTML'
vgate_assert 37 serial-contains 'web: fonts truetype(inter+firacode) ui=truetype mono=truetype serif=truetype'
vgate_assert 37 serial-contains 'serif-face=yes'
vgate_assert 37 serial-contains 'serif-resolve=serif'
vgate_assert 37 serial-contains 'web: paint items='
vgate_assert 37 serial-contains 'web: viewport css=1280x720 x=0 y=64 w=512 h=288 s=0'
vgate_assert 37 serial-contains 'web: settled'
vgate_assert 37 serial-contains 'web: repaint items='
vgate_assert 37 serial-contains 'web: ready'
vgate_assert 37 serial-absent 'web: error'
vgate_assert 37 serial-absent 'web: budget over'
vgate_assert 37 serial-absent '[EXC] parking:'
vgate_assert 37 snapshot-archive 'snap-37-*.raw' tools/gate/spec-support/live-web.pyar assert-37-snapshot-01

# --- boot 38: M99p reference 'fonts-size' -- relative sizes + weights ------
# One page, one boot, one exec. em/rem/smaller/larger and the absolute-size
# keywords resolve to px in the cascade; numeric weights 100-900 map to the
# two-weight engine (>=600 -> the real bold face). The comparator grades the
# rendered result against the approved golden, so a wrong resolved size is a
# wrong pixel, not a silent pass.
vgate_run 38 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-38' \
    --script '$RUN_DIR/script-ref-fonts-size.txt' \
    --snapshot-after 'web: repaint' \
    --script-expect 'web: ready' --timeout 120

vgate_assert 38 serial-contains 'web: url /host/FONTS-SIZE.HTML'
vgate_assert 38 serial-contains 'web: fonts truetype(inter+firacode) ui=truetype mono=truetype serif=truetype'
vgate_assert 38 serial-contains 'web: paint items='
vgate_assert 38 serial-contains 'web: viewport css=1280x720 x=0 y=64 w=512 h=288 s=0'
vgate_assert 38 serial-contains 'web: settled'
vgate_assert 38 serial-contains 'web: repaint items='
vgate_assert 38 serial-contains 'web: ready'
vgate_assert 38 serial-absent 'web: error'
vgate_assert 38 serial-absent 'web: budget over'
vgate_assert 38 serial-absent '[EXC] parking:'
vgate_assert 38 snapshot-archive 'snap-38-*.raw' tools/gate/spec-support/live-web.pyar assert-38-snapshot-01

# --- boot 39 (M126a #2593): the address bar + navigation leg --------------
# One boot, all file-channel loads so every transition is instant. The chord
# channel types ctrl-l + the path (its marker wait is keyed to the run
# deadline, unlike --input-string's fixed 40 s, which expired before
# url-focus on this boot — observed 2026-10-18); the pointer channel then
# clicks the back/forward/reload chips, the history chip, a dropdown row,
# and reopens the dropdown LAST so the kind-4 snapshot cannot drain after
# the pick closed it (observed: the capture outran an open menu while queued
# pointer steps were still draining). Inert hovers pace the fixed 2.5 s
# pointer transport around the typed navigation and each reload. Snapshots
# grade PAGE after the repaint and after back, NEXT after the typed URL, and
# the open dropdown's pixels (plate, selected row, cursor bar) so "history
# list shown" is proven on the scanout, not only on serial.
vgate_run 39 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-39' \
    --script '$RUN_DIR/script-local.txt' \
    --input-chords 'ctrl-l,/,h,o,s,t,/,N,E,X,T,.,H,T,M,L,return' --input-chords-after 'web: ready' \
    --pointer-virtio '100,68;100,68;100,68;100,68;100,68;50,67,c;100,68;100,68;100,68;66,67,c;100,68;100,68;100,68;85,69,c;100,68;100,68;100,68;537,69,c;100,68;100,68;300,100,c;100,68;100,68;537,69,c' \
    --pointer-virtio-after 'web: ready' \
    --snapshot-after 'web: repaint' \
    --snapshot-after 'web: nav /host/NEXT.HTML' \
    --snapshot-after 'web: history n=3' \
    --script-expect 'web: history n=3' --timeout 240

vgate_assert 39 serial-absent 'web: budget over'
vgate_assert 39 serial-contains 'web: url /host/PAGE.HTML'
vgate_assert 39 serial-contains 'web: url-focus'
vgate_assert 39 serial-count 'web: url /host/NEXT.HTML' 3
vgate_assert 39 serial-count 'web: nav /host/NEXT.HTML' 2
vgate_assert 39 serial-contains 'web: history back'
vgate_assert 39 serial-contains 'web: history forward'
vgate_assert 39 serial-contains 'web: reload /host/NEXT.HTML'
vgate_assert 39 serial-contains 'web: history n=2'
vgate_assert 39 serial-contains 'web: history 0 /host/NEXT.HTML'
vgate_assert 39 serial-contains 'web: history 1 /host/PAGE.HTML'
vgate_assert 39 serial-contains 'web: history pick /host/PAGE.HTML'
vgate_assert 39 serial-contains 'web: nav-ready n=4'
vgate_assert 39 serial-contains 'web: history n=3'
vgate_assert 39 serial-absent 'web: error'
vgate_assert 39 serial-absent '[EXC] parking:'
vgate_assert 39 python-archive tools/gate/spec-support/live-web.pyar assert-39-python-01
vgate_assert 39 snapshot-archive 'snap-39-0.raw' tools/gate/spec-support/live-web.pyar assert-39-snapshot-01
vgate_assert 39 snapshot-archive 'snap-39-1.raw' tools/gate/spec-support/live-web.pyar assert-39-snapshot-02
vgate_assert 39 snapshot-archive 'snap-39-2.raw' tools/gate/spec-support/live-web.pyar assert-39-snapshot-03

# --- run v6: M117f (#2478, ADR 0057) — the v6 leg -------------------------
# The card's thesis is "WEB.ELF fetches https over a v6 literal"; the honest
# landable leg inside spec Touches is one step narrower, and this run pins
# both halves of that bound:
#   * WEB.ELF on https://[v6]:80/ names its refusal — 'web: error url'.
#     user/go/browser/url.go's validHost accepts DNS labels only ("No
#     userinfo, IPv6 ... is accepted"); webrender.URL stores a [4]byte
#     IPv4. A v6 literal never reaches a dial.
#   * The fetch itself is proven one layer down: GOWEB6.ELF (built in
#     setup, the go-net connect6 shape) vi.Dials the BRACKETED v6 literal
#     and does GET / -> 'HTTP/1.0 200 OK' against --net-tcp6-respond's
#     answer table — the same hermetic responder the v4 fetch legs use.
# A full https-over-v6 fetch needs a v6 URL grammar in the browser AND a
# TLS-capable v6 responder (the TCP6 responder speaks the HTTP answer
# table only — no :relay mode exists for v6): both are follow-on code
# outside this card's Touches. SLAAC gates script2 exactly like the
# go-net v6 run: a connect before 'net: v6 g6=... valid' refuses no_src6.

vgate_file web6.go <<'EOF'
package main

import (
    "time"
    "virelai/vi"
    "virelai/vsys"
)

func fail(s string) {
    vsys.Println("web6: FAIL " + s)
    vsys.Exit(1)
}

func main() {
    // M117f (#2478): the bracketed v6 literal — the tagged op-10 marshal.
    vsys.Println("web6: dialing [2001:db8:64::ff:fe00:2]:80")
    c, err := vi.DialTimeout("[2001:db8:64::ff:fe00:2]", 80, 5*time.Second)
    if err != nil { fail("dial " + err.Error()) }
    if !c.IsV6() { fail("conn not family v6") }
    vsys.Println("web6: connected")
    if _, err = c.Send([]byte("GET / HTTP/1.0\r\nHost: v6\r\n\r\n")); err != nil { fail("send") }
    c.SetRecvDeadline(5_000_000_000)
    buf := make([]byte, vi.TCPPayloadMax)
    n, err := c.Recv(buf)
    if err != nil || n < 15 || string(buf[:15]) != "HTTP/1.0 200 OK" { fail("GET response") }
    vsys.Println("web6: HTTP 200 over v6")
    if err = c.Close(); err != nil { fail("close") }
    vsys.Println("web6: done")
    vsys.Exit(0)
}
EOF

vgate_file script-v6-ready.txt <<'EOF'
echo v6-ready
EOF

# exec spawns asynchronously, so the two programs are sequenced by stage
# gates on their own markers: script2's WEB.ELF exec waits for SLAAC, and
# script3's GOWEB6 exec waits for WEB.ELF's own 'web: ready'. The run ends
# on 'web6: done' — a program marker, not a script echo — so the VM cannot
# stop before the fetch completed.
vgate_file script-v6.txt <<'EOF'
net ndp 2001:db8:64::ff:fe00:2
net ndp 2001:db8:64::ff:fe00:2
net ip6
exec WEB.ELF https://[2001:db8:64::ff:fe00:2]:80/
EOF

vgate_file script-v6-fetch.txt <<'EOF'
exec GOWEB6.ELF
EOF

vgate_setup_python_archive tools/gate/spec-support/live-web.pyar setup-06

vgate_run v6 -- \
    --screen '$RUN_DIR/screen-v6' --via-virtio --cvc-snap \
    --net '$RUN_DIR/v6.cap' \
    --net-ra-respond '2001:db8:64::/64' \
    --net-ndp-respond '2001:db8:64::ff:fe00:2' \
    --net-tcp6-respond '[2001:db8:64::ff:fe00:2]:80' \
    --script '$RUN_DIR/script-v6-ready.txt' \
    --script2 '$RUN_DIR/script-v6.txt' --script2-after 'net: v6 g6=2001:db8:64::ff:fe00:1 valid' \
    --script3 '$RUN_DIR/script-v6-fetch.txt' --script3-after 'web: ready' \
    --script-expect 'web6: done' --timeout 180

vgate_assert v6 output-contains 'net-ra-respond: ENABLED'
vgate_assert v6 output-contains 'net-ndp-respond: ENABLED'
vgate_assert v6 output-contains 'net-tcp6-respond: ENABLED'
vgate_assert v6 serial-contains 'net: v6 g6=2001:db8:64::ff:fe00:1 valid'
vgate_assert v6 serial-contains 'net ndp: 2001:db8:64::ff:fe00:2 is at 02:00:00:00:00:02'
vgate_assert v6 serial-contains 'web: error url'
vgate_assert v6 serial-contains 'web: ready'
vgate_assert v6 serial-absent 'web: fetch '
vgate_assert v6 serial-contains 'web6: connected'
vgate_assert v6 serial-contains 'web6: HTTP 200 over v6'
vgate_assert v6 serial-contains 'web6: done'
vgate_assert v6 serial-absent 'web6: FAIL'
vgate_assert v6 serial-absent '[EXC] parking:'
vgate_assert v6 output-contains 'NET-TCP6: answered'

# --- boots 40-41 (M126b #2594): the bookmark leg --------------------------
# Boot 40 adds two pages (Ctrl+D), opens the sidebar (Ctrl+Shift+B), picks
# row 0, and deletes it — all over the chord channel, all file-channel
# loads. The store is the FLINT workspace shape on the armed share:
# streams/<uuid>.json + ws/bookmarks/{WORKSPACE.json,ATOMS.jsonl}, which the
# share-* asserts and a python glob read back after the run.
# Boot 41 is the SAME armed share on a fresh VM: the boot-time store
# inventory must report one surviving atom (the deleted row must stay
# deleted), the sidebar lists it, and Enter navigates there.
# Boot 40 opens the panel with bare Ctrl+B — Firefox's sidebar key, the
# same toggle as the card's Ctrl+Shift+B — so the scanout snapshot sees a
# raised window. Under shim compositing the kernel ALSO lowers the focused
# window on Ctrl+Shift+B (input.zig, Arc4 #238, kept with no WM coverage —
# OBSERVED: 'dui: lower-back id=2' precedes the app's own markers and the
# panel hides behind the terminal), so the mandated chord is exercised
# LAST, after the visible pick/remove — its marker evidence is binding.
vgate_run 40 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-40' \
    --script '$RUN_DIR/script-local40.txt' \
    --script2 '$RUN_DIR/script-bm-shot.txt' --script2-after 'web: bookmarks n=2' --script2-delay 2 \
    --input-chords 'ctrl-d,ctrl-l,/,h,o,s,t,/,N,E,X,T,.,H,T,M,L,return,ctrl-d,ctrl-b' --input-chords-after 'web: ready' \
    --input-chords2 'return,delete,escape,ctrl-shift-b' --input-chords2-after 'cvspike: snap n=1' \
    --snapshot-after 'snap40-go' \
    --script-expect 'web: bookmarks n=1' --timeout 240

vgate_assert 40 serial-absent 'web: budget over'
vgate_assert 40 serial-contains 'web: url /host/PAGE.HTML'
vgate_assert 40 serial-contains 'web: bookmark-store ws=bookmarks atoms=0 migrated=0 error=-'
vgate_assert 40 serial-count 'web: bookmark added' 2
vgate_assert 40 serial-contains 'web: nav /host/NEXT.HTML'
vgate_assert 40 serial-contains 'web: bookmarks n=2'
vgate_assert 40 serial-contains 'web: bookmarks 0 /host/PAGE.HTML'
vgate_assert 40 serial-contains 'web: bookmarks 1 /host/NEXT.HTML'
vgate_assert 40 serial-contains 'web: bookmark pick /host/PAGE.HTML'
vgate_assert 40 serial-contains 'web: nav /host/PAGE.HTML'
vgate_assert 40 serial-contains 'web: bookmark removed'
vgate_assert 40 serial-contains 'web: bookmarks n=1'
vgate_assert 40 serial-contains 'web: bookmarks 0 /host/NEXT.HTML'
vgate_assert 40 serial-absent 'web: bookmark error'
vgate_assert 40 serial-absent 'web: error'
vgate_assert 40 serial-absent '[EXC] parking:'
vgate_assert 40 share-contains 'FLINT/ws/bookmarks/ATOMS.jsonl' '/host/NEXT.HTML'
vgate_assert 40 share-contains 'FLINT/ws/bookmarks/WORKSPACE.json' '"name":"bookmarks"'
vgate_assert 40 python-archive tools/gate/spec-support/live-web.pyar assert-40-python-01
vgate_assert 40 python-archive tools/gate/spec-support/live-web.pyar assert-40-python-02
vgate_assert 40 snapshot-archive 'snap-40-*.raw' tools/gate/spec-support/live-web.pyar assert-40-snapshot-01

vgate_run 41 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-41' \
    --script '$RUN_DIR/script-local.txt' \
    --input-chords 'ctrl-shift-b,return' --input-chords-after 'web: ready' \
    --script-expect 'web: nav-ready n=1' --timeout 180

vgate_assert 41 serial-absent 'web: budget over'
vgate_assert 41 serial-contains ' bookmarks=1 '
vgate_assert 41 serial-contains 'web: bookmark-store ws=bookmarks atoms=1 migrated=0 error=-'
vgate_assert 41 serial-contains 'web: bookmarks n=1'
vgate_assert 41 serial-contains 'web: bookmarks 0 /host/NEXT.HTML'
vgate_assert 41 serial-contains 'web: bookmark pick /host/NEXT.HTML'
vgate_assert 41 serial-contains 'web: nav /host/NEXT.HTML'
vgate_assert 41 serial-contains 'web: nav-ready n=1'
vgate_assert 41 serial-absent 'web: bookmark error'
vgate_assert 41 serial-absent 'web: error'
vgate_assert 41 serial-absent '[EXC] parking:'
vgate_assert 41 python-archive tools/gate/spec-support/live-web.pyar assert-41-python-01

# --- boot 42 (M126c #2595): the find-in-page leg -----------------------------
# One boot, a file-channel load, all chords. 'the' has exactly two matches
# on PAGE.HTML ("the greedy", "the browser" — "The end." is a capital-T
# miss, the matcher is case-sensitive). Each keystroke recomputes and
# re-lands on match 1; the two Enters step forward and wrap; Escape closes.
# The f1 pads are no-ops the open bar consumes — ~8 s of dwell so the
# kind-4 snapshot request lands while the highlights are still on the
# scanout. The capture anchors on script3's 'find-shot' echo (3 s after
# hit=2/2, mid-dwell) instead of the hit marker itself: observed 2026-10-19
# under fleet load, a marker-anchored request was serviced after Escape's
# clean repaint (the same race boots 45-47's comment describes).
vgate_run 42 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-42' \
    --script '$RUN_DIR/script-local.txt' \
    --input-chords 'ctrl-f,t,h,e,return,return,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,escape' --input-chords-after 'web: ready' \
    --script3 '$RUN_DIR/script-find-shot.txt' --script3-after 'web: find hit=2/2' --script3-delay 3 \
    --snapshot-after 'find-shot' \
    --script-expect 'web: find close' --timeout 180

vgate_assert 42 serial-absent 'web: budget over'
vgate_assert 42 serial-contains 'web: url /host/PAGE.HTML'
vgate_assert 42 serial-contains 'web: find open'
vgate_assert 42 serial-contains "web: find 'the' n=2"
vgate_assert 42 serial-contains 'web: find hit=1/2'
vgate_assert 42 serial-contains 'web: find hit=2/2'
vgate_assert 42 serial-contains 'web: find close'
vgate_assert 42 serial-absent 'web: error'
vgate_assert 42 serial-absent '[EXC] parking:'
vgate_assert 42 python-archive tools/gate/spec-support/live-web.pyar assert-42-python-01
vgate_assert 42 snapshot-archive 'snap-42-*.raw' tools/gate/spec-support/live-web.pyar assert-42-snapshot-01

# --- boot 43 (M126d #2596): per-tab zoom + the font_size setting ----------
# One boot, all file-channel. `settings set font_size large` publishes the
# row on the armed share BEFORE the exec, so WEB's startup read already
# resolves base=17 (the kernel's rasterized text ladder: 11/13/17 px). The
# chords then step the per-tab zoom ladder — Ctrl+= thrice (110/125/150),
# Ctrl+- once (125), Ctrl+0 (100), and four more Ctrl+= back up to 175 — and
# each step re-runs the cascade + layout: `web: layout` reprints with
# different lines/height — reflow, not bitmap scaling. `web: zoom <pct>`
# prints only AFTER the reflowed frame is on the wire (the
# announceNavigation rule). A kind-4 snapshot request rides queue 3 and is
# serviced at the guest's own pace — under load that is seconds — and the
# runner's pendingSnapPath is a single slot a later trigger overwrites (the
# boot-42 collision). So the two snapshots hang on frames that stay current:
# `web: repaint` is followed by the settle sleeps and the ready wait, and
# `web: zoom 175` is the run's last marker — its frame cannot go stale while
# the drain window holds the VM. This boot runs LAST so the persisted row
# cannot reach the exact-match golden legs.
vgate_file script-zoom.txt <<'EOF'
settings set font_size large
exec WEB.ELF /host/PAGE.HTML
EOF

vgate_run 43 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-43' \
    --script '$RUN_DIR/script-zoom.txt' \
    --input-chords 'ctrl-=,ctrl-=,ctrl-=,ctrl--,ctrl-0,ctrl-=,ctrl-=,ctrl-=,ctrl-=' --input-chords-after 'web: ready' \
    --snapshot-after 'web: repaint' \
    --snapshot-after 'web: zoom 175' \
    --script-expect 'web: zoom 175' --timeout 180

vgate_assert 43 serial-absent 'web: budget over'
vgate_assert 43 serial-contains 'settings: font_size=large'
vgate_assert 43 serial-contains 'web: font-size large base=17'
vgate_assert 43 serial-contains 'web: url /host/PAGE.HTML'
vgate_assert 43 serial-contains 'web: zoom 110'
vgate_assert 43 serial-contains 'web: zoom 125'
vgate_assert 43 serial-contains 'web: zoom 150'
vgate_assert 43 serial-contains 'web: zoom 100'
vgate_assert 43 serial-contains 'web: zoom 175'
vgate_assert 43 serial-count 'web: layout blocks=' 10
vgate_assert 43 serial-absent 'web: error'
vgate_assert 43 serial-absent '[EXC] parking:'
vgate_assert 43 share-contains 'SETTINGS.TXT' 'font_size=large'
vgate_assert 43 python-archive tools/gate/spec-support/live-web.pyar assert-43-python-01
vgate_assert 43 python-archive tools/gate/spec-support/live-web.pyar assert-43-python-02
vgate_assert 43 snapshot-archive 'snap-43-0.raw' tools/gate/spec-support/live-web.pyar assert-43-snapshot-01
vgate_assert 43 snapshot-archive 'snap-43-1.raw' tools/gate/spec-support/live-web.pyar assert-43-snapshot-02
vgate_assert 43 python-archive tools/gate/spec-support/live-web.pyar assert-43-python-03
# --- boot 44 (M126e #2597): the download leg --------------------------------
# The M126e PR carried this run without its staging (observed 2026-10-19:
# the trimmed spec that produced its evidence lived in artifacts/ and the
# vgate_file/setup lines never reached main). M126f restores them here.
# `settings set font_size medium` pins base=13 — the geometry the leg's
# evidence was produced at — so the 42,95 click does not depend on the
# settings row an earlier boot happened to leave (boot 43 sets large).
vgate_file script-dl.txt <<'EOF'
vf rm WEB-DOWNLOADS.TXT
settings set font_size medium
exec WEB.ELF /host/DLPAGE.HTML
EOF

vgate_setup_python_archive tools/gate/spec-support/live-web.pyar setup-07

# DLPAGE.HTML's first link targets DLPIC.QOI — an image extension the
# mime table already knows, so the click downloads instead of navigating.
# The staged write steps over event-loop passes: `web: download start`,
# `web: download progress` on each tenth, the boot-09-shaped
# `web: download <path> <bytes>` at commit, then `web: download done` and
# the completion plate. 'o' is the plate's Open: mime dispatch execs
# GOVIEW.ELF on the saved file, and GOVIEW's own `gview:` markers prove the
# decode landed. Under the shim there is no Go seat — the kind-22 reports
# and the kind-12 toast refuse fast, and `seat=`/`web: download toast`
# say so instead of pretending.
vgate_run 44 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-44' \
    --script '$RUN_DIR/script-dl.txt' \
    --pointer-virtio '42,95,c' --pointer-virtio-after 'web: ready' \
    --input-chords 'o' --input-chords-after 'web: download done ' \
    --snapshot-after 'web: download done ' \
    --script-expect 'gview: ready' --timeout 180

vgate_assert 44 serial-absent 'web: budget over'
vgate_assert 44 serial-contains 'web: url /host/DLPAGE.HTML'
vgate_assert 44 serial-contains 'web: ev kind=3'
vgate_assert 44 serial-contains 'web: download start DLPIC.QOI bytes='
vgate_assert 44 serial-contains 'web: download progress '
vgate_assert 44 serial-contains 'web: download /host/WEB-DL-DLPIC.QOI '
vgate_assert 44 serial-contains 'web: download done DLPIC.QOI type=image'
vgate_assert 44 serial-contains 'web: download toast '
vgate_assert 44 serial-contains 'web: download open GOVIEW.ELF /host/WEB-DL-DLPIC.QOI'
vgate_assert 44 serial-contains 'web: download open launched pid='
vgate_assert 44 serial-contains 'gview: open id='
vgate_assert 44 serial-contains 'gview: loaded WEB-DL-DLPIC.QOI 4x4'
vgate_assert 44 serial-contains 'gview: ready'
vgate_assert 44 serial-absent 'web: error'
vgate_assert 44 serial-absent 'web: download failed'
vgate_assert 44 serial-absent '[EXC] parking:'
vgate_assert 44 python-archive tools/gate/spec-support/live-web.pyar assert-44-python-01

# --- boot 45: M124b (#2581) save-as through appkit.FilePicker -------------
# Ctrl-Shift-S raises the shared picker seeded with the download name
# (PAGE.HTML — nine runes, nine backspaces to clear); a fresh name resolves
# against the picker's cwd (/host) and the picked path runs the same
# write+ledger leg as the fixed download, printing both markers. The host
# assert compares WEBSAVE.HTML to the PAGE.HTML fixture byte-for-byte.
vgate_run 45 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-45' \
    --script '$RUN_DIR/script-local.txt' \
    --input-chords 'ctrl-shift-s,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,W,E,B,S,A,V,E,.,H,T,M,L,return' --input-chords-after 'web: ready' \
    --snapshot-after 'web: save /host/WEBSAVE.HTML' \
    --script-expect 'web: save /host/WEBSAVE.HTML' --timeout 240

vgate_assert 45 serial-absent 'web: budget over'
vgate_assert 45 serial-contains 'web: url /host/PAGE.HTML'
vgate_assert 45 serial-contains 'web: download /host/WEBSAVE.HTML '
vgate_assert 45 serial-contains 'web: save /host/WEBSAVE.HTML'
vgate_assert 45 serial-absent 'web: save cancel'
vgate_assert 45 serial-absent 'web: error'
vgate_assert 45 serial-absent '[EXC] parking:'
vgate_assert 45 python-archive tools/gate/spec-support/live-web.pyar assert-45-python-01

# --- boots 46-48 (M126f #2598): the acceptance journey, K=3 -----------------
# One boot per leg of the daily-browser arc, three independent VMs: a file-
# channel load of PAGE.HTML (browse), Ctrl+D (bookmark),
# Ctrl+F on 'the' with step+wrap (find), Ctrl+=/Ctrl+-/Ctrl+0 with a real
# reflow (zoom), a typed-URL nav to DLPAGE.HTML and a click on its .QOI link
# (download), then the completion plate's 'o' -> mime.Open -> GOVIEW (open in
# viewer). The armed share is shared, so the boot-40 NEXT bookmark rides in:
# 46 adds PAGE (atoms 1->2), 47 toggles it off (2->1), 48 adds it again
# (1->2) — each boot's startup inventory proves the previous boot's store
# write persisted, and the ' downloads=' count climbs one per leg.
#
# Channel choreography: everything keyboard-side is one --input-chords burst
# after 'web: ready' (the chord watcher's marker wait is keyed to the run
# deadline, unlike --input-string's fixed 40 s). The two six-second dwells
# are pads the open find bar / the idle page swallow (f1 is consumed by the
# bar — outside it f1 toggles the diagnostics overlay, which would pollute
# the zoom-100 crop; 'g' binds to nothing in the page keymap).
#
# The kind-4 captures are marker-raced (the request copies the CURRENT
# scanout), so the snapshots anchor on markers that postdate their frames:
# snap-N-0 on 'find-shot' — script3's echo 4 s into the f1 dwell, well after
# the hit=2/2 highlight paint; snap-N-1 on 'web: url-focus' — the page crop
# (letterbox region) is untouched by the chrome url bar, and the zoom-100
# reflow+repaint settled during the 'g' dwell; snap-N-2 on 'web: download
# done ' — script2's 8 s delay keeps the plate up until its echo 'web-dl-open'
# releases --input-key's 'o' (macOS keycode 0x1f). The gview end state is
# serial-evidenced (open/loaded/ready markers); a fourth capture on 'gview:
# ready' never lands — the run ends on that marker before queue 3 is serviced.
# 'settings set font_size medium' pins base=13 so the zoom-100 crop is the
# approved golden whatever settings row boot 43 left.

vgate_file script-journey.txt <<'EOF'
settings set font_size medium
exec WEB.ELF /host/PAGE.HTML
EOF

vgate_file script-dl-open.txt <<'EOF'
echo web-dl-open
EOF

vgate_file script-find-shot.txt <<'EOF'
echo find-shot
EOF

vgate_run 46 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-46' \
    --script '$RUN_DIR/script-journey.txt' \
    --input-chords 'ctrl-d,ctrl-f,t,h,e,return,return,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,escape,ctrl-=,ctrl-=,ctrl-0,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,ctrl-l,/,h,o,s,t,/,D,L,P,A,G,E,.,H,T,M,L,return' --input-chords-after 'web: ready' \
    --pointer-virtio '42,95,c' --pointer-virtio-after 'web: nav-ready n=1' \
    --snapshot-after 'find-shot' \
    --snapshot-after 'web: url-focus' \
    --snapshot-after 'web-dl-open' \
    --script2 '$RUN_DIR/script-dl-open.txt' --script2-after 'web: download done ' --script2-delay 8 \
    --script3 '$RUN_DIR/script-find-shot.txt' --script3-after 'web: find hit=2/2' --script3-delay 4 \
    --input-key 31 --input-key-after 'web-dl-open' \
    --script-expect 'gview: ready' --timeout 240

vgate_assert 46 serial-absent 'web: budget over'
vgate_assert 46 serial-contains 'settings: font_size=medium'
vgate_assert 46 serial-contains 'web: font-size medium base=13'
vgate_assert 46 serial-contains ' bookmarks=1 '
vgate_assert 46 serial-contains ' downloads=2'
vgate_assert 46 serial-contains 'web: bookmark-store ws=bookmarks atoms=1 migrated=0'
vgate_assert 46 serial-contains 'web: url /host/PAGE.HTML'
vgate_assert 46 serial-contains 'web: settled'
vgate_assert 46 serial-contains 'web: ready'
vgate_assert 46 serial-contains 'web: bookmark added'
vgate_assert 46 serial-contains 'web: find open'
vgate_assert 46 serial-contains "web: find 'the' n=2"
vgate_assert 46 serial-contains 'web: find hit=1/2'
vgate_assert 46 serial-contains 'web: find hit=2/2'
vgate_assert 46 serial-contains 'web: find close'
vgate_assert 46 serial-contains 'web: zoom 110'
vgate_assert 46 serial-contains 'web: zoom 125'
vgate_assert 46 serial-contains 'web: zoom 100'
vgate_assert 46 serial-count 'web: layout blocks=' 5
vgate_assert 46 serial-contains 'web: url-focus'
vgate_assert 46 serial-contains 'web: url /host/DLPAGE.HTML'
vgate_assert 46 serial-contains 'web: nav /host/DLPAGE.HTML'
vgate_assert 46 serial-contains 'web: navigated'
vgate_assert 46 serial-contains 'web: nav-ready n=1'
vgate_assert 46 serial-contains 'web: download start DLPIC.QOI bytes=86'
vgate_assert 46 serial-contains 'web: download progress '
vgate_assert 46 serial-contains 'web: download /host/WEB-DL-DLPIC.QOI '
vgate_assert 46 serial-contains 'web: download done DLPIC.QOI type=image'
vgate_assert 46 serial-contains 'web: download toast '
vgate_assert 46 serial-contains 'web-dl-open'
vgate_assert 46 serial-contains 'web: download open GOVIEW.ELF /host/WEB-DL-DLPIC.QOI'
vgate_assert 46 serial-contains 'web: download open launched pid='
vgate_assert 46 serial-contains 'gview: open id='
vgate_assert 46 serial-contains 'gview: loaded WEB-DL-DLPIC.QOI 4x4'
vgate_assert 46 serial-contains 'gview: ready'
vgate_assert 46 serial-absent 'web: error'
vgate_assert 46 serial-absent 'web: offline '
vgate_assert 46 serial-absent 'web: download failed'
vgate_assert 46 serial-absent 'web: bookmark error'
vgate_assert 46 serial-absent '[EXC] parking:'
vgate_assert 46 share-contains 'WEB-DOWNLOADS.TXT' 'WEB-DL-DLPIC.QOI'
vgate_assert 46 share-contains 'FLINT/ws/bookmarks/ATOMS.jsonl' '/host/NEXT.HTML'
vgate_assert 46 python-archive tools/gate/spec-support/live-web.pyar assert-46-python-01
vgate_assert 46 snapshot-archive 'snap-46-0.raw' tools/gate/spec-support/live-web.pyar assert-46-snapshot-01
vgate_assert 46 snapshot-archive 'snap-46-1.raw' tools/gate/spec-support/live-web.pyar assert-46-snapshot-02
vgate_assert 46 snapshot-archive 'snap-46-2.raw' tools/gate/spec-support/live-web.pyar assert-46-snapshot-03
vgate_assert 46 python-archive tools/gate/spec-support/live-web.pyar assert-46-python-02
vgate_run 47 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-47' \
    --script '$RUN_DIR/script-journey.txt' \
    --input-chords 'ctrl-d,ctrl-f,t,h,e,return,return,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,escape,ctrl-=,ctrl-=,ctrl-0,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,ctrl-l,/,h,o,s,t,/,D,L,P,A,G,E,.,H,T,M,L,return' --input-chords-after 'web: ready' \
    --pointer-virtio '42,95,c' --pointer-virtio-after 'web: nav-ready n=1' \
    --snapshot-after 'find-shot' \
    --snapshot-after 'web: url-focus' \
    --snapshot-after 'web-dl-open' \
    --script2 '$RUN_DIR/script-dl-open.txt' --script2-after 'web: download done ' --script2-delay 8 \
    --script3 '$RUN_DIR/script-find-shot.txt' --script3-after 'web: find hit=2/2' --script3-delay 4 \
    --input-key 31 --input-key-after 'web-dl-open' \
    --script-expect 'gview: ready' --timeout 240

vgate_assert 47 serial-absent 'web: budget over'
vgate_assert 47 serial-contains 'settings: font_size=medium'
vgate_assert 47 serial-contains 'web: font-size medium base=13'
vgate_assert 47 serial-contains ' bookmarks=2 '
vgate_assert 47 serial-contains ' downloads=3'
vgate_assert 47 serial-contains 'web: bookmark-store ws=bookmarks atoms=2 migrated=0'
vgate_assert 47 serial-contains 'web: url /host/PAGE.HTML'
vgate_assert 47 serial-contains 'web: settled'
vgate_assert 47 serial-contains 'web: ready'
vgate_assert 47 serial-contains 'web: bookmark removed'
vgate_assert 47 serial-contains 'web: find open'
vgate_assert 47 serial-contains "web: find 'the' n=2"
vgate_assert 47 serial-contains 'web: find hit=1/2'
vgate_assert 47 serial-contains 'web: find hit=2/2'
vgate_assert 47 serial-contains 'web: find close'
vgate_assert 47 serial-contains 'web: zoom 110'
vgate_assert 47 serial-contains 'web: zoom 125'
vgate_assert 47 serial-contains 'web: zoom 100'
vgate_assert 47 serial-count 'web: layout blocks=' 5
vgate_assert 47 serial-contains 'web: url-focus'
vgate_assert 47 serial-contains 'web: url /host/DLPAGE.HTML'
vgate_assert 47 serial-contains 'web: nav /host/DLPAGE.HTML'
vgate_assert 47 serial-contains 'web: navigated'
vgate_assert 47 serial-contains 'web: nav-ready n=1'
vgate_assert 47 serial-contains 'web: download start DLPIC.QOI bytes=86'
vgate_assert 47 serial-contains 'web: download progress '
vgate_assert 47 serial-contains 'web: download /host/WEB-DL-DLPIC.QOI '
vgate_assert 47 serial-contains 'web: download done DLPIC.QOI type=image'
vgate_assert 47 serial-contains 'web: download toast '
vgate_assert 47 serial-contains 'web-dl-open'
vgate_assert 47 serial-contains 'web: download open GOVIEW.ELF /host/WEB-DL-DLPIC.QOI'
vgate_assert 47 serial-contains 'web: download open launched pid='
vgate_assert 47 serial-contains 'gview: open id='
vgate_assert 47 serial-contains 'gview: loaded WEB-DL-DLPIC.QOI 4x4'
vgate_assert 47 serial-contains 'gview: ready'
vgate_assert 47 serial-absent 'web: error'
vgate_assert 47 serial-absent 'web: offline '
vgate_assert 47 serial-absent 'web: download failed'
vgate_assert 47 serial-absent 'web: bookmark error'
vgate_assert 47 serial-absent '[EXC] parking:'
vgate_assert 47 share-contains 'WEB-DOWNLOADS.TXT' 'WEB-DL-DLPIC.QOI'
vgate_assert 47 share-contains 'FLINT/ws/bookmarks/ATOMS.jsonl' '/host/NEXT.HTML'
vgate_assert 47 python-archive tools/gate/spec-support/live-web.pyar assert-47-python-01
vgate_assert 47 snapshot-archive 'snap-47-0.raw' tools/gate/spec-support/live-web.pyar assert-47-snapshot-01
vgate_assert 47 snapshot-archive 'snap-47-1.raw' tools/gate/spec-support/live-web.pyar assert-47-snapshot-02
vgate_assert 47 snapshot-archive 'snap-47-2.raw' tools/gate/spec-support/live-web.pyar assert-47-snapshot-03
vgate_assert 47 python-archive tools/gate/spec-support/live-web.pyar assert-47-python-02
vgate_run 48 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-48' \
    --script '$RUN_DIR/script-journey.txt' \
    --input-chords 'ctrl-d,ctrl-f,t,h,e,return,return,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,f1,escape,ctrl-=,ctrl-=,ctrl-0,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,g,ctrl-l,/,h,o,s,t,/,D,L,P,A,G,E,.,H,T,M,L,return' --input-chords-after 'web: ready' \
    --pointer-virtio '42,95,c' --pointer-virtio-after 'web: nav-ready n=1' \
    --snapshot-after 'find-shot' \
    --snapshot-after 'web: url-focus' \
    --snapshot-after 'web-dl-open' \
    --script2 '$RUN_DIR/script-dl-open.txt' --script2-after 'web: download done ' --script2-delay 8 \
    --script3 '$RUN_DIR/script-find-shot.txt' --script3-after 'web: find hit=2/2' --script3-delay 4 \
    --input-key 31 --input-key-after 'web-dl-open' \
    --script-expect 'gview: ready' --timeout 240

vgate_assert 48 serial-absent 'web: budget over'
vgate_assert 48 serial-contains 'settings: font_size=medium'
vgate_assert 48 serial-contains 'web: font-size medium base=13'
vgate_assert 48 serial-contains ' bookmarks=1 '
vgate_assert 48 serial-contains ' downloads=4'
vgate_assert 48 serial-contains 'web: bookmark-store ws=bookmarks atoms=1 migrated=0'
vgate_assert 48 serial-contains 'web: url /host/PAGE.HTML'
vgate_assert 48 serial-contains 'web: settled'
vgate_assert 48 serial-contains 'web: ready'
vgate_assert 48 serial-contains 'web: bookmark added'
vgate_assert 48 serial-contains 'web: find open'
vgate_assert 48 serial-contains "web: find 'the' n=2"
vgate_assert 48 serial-contains 'web: find hit=1/2'
vgate_assert 48 serial-contains 'web: find hit=2/2'
vgate_assert 48 serial-contains 'web: find close'
vgate_assert 48 serial-contains 'web: zoom 110'
vgate_assert 48 serial-contains 'web: zoom 125'
vgate_assert 48 serial-contains 'web: zoom 100'
vgate_assert 48 serial-count 'web: layout blocks=' 5
vgate_assert 48 serial-contains 'web: url-focus'
vgate_assert 48 serial-contains 'web: url /host/DLPAGE.HTML'
vgate_assert 48 serial-contains 'web: nav /host/DLPAGE.HTML'
vgate_assert 48 serial-contains 'web: navigated'
vgate_assert 48 serial-contains 'web: nav-ready n=1'
vgate_assert 48 serial-contains 'web: download start DLPIC.QOI bytes=86'
vgate_assert 48 serial-contains 'web: download progress '
vgate_assert 48 serial-contains 'web: download /host/WEB-DL-DLPIC.QOI '
vgate_assert 48 serial-contains 'web: download done DLPIC.QOI type=image'
vgate_assert 48 serial-contains 'web: download toast '
vgate_assert 48 serial-contains 'web-dl-open'
vgate_assert 48 serial-contains 'web: download open GOVIEW.ELF /host/WEB-DL-DLPIC.QOI'
vgate_assert 48 serial-contains 'web: download open launched pid='
vgate_assert 48 serial-contains 'gview: open id='
vgate_assert 48 serial-contains 'gview: loaded WEB-DL-DLPIC.QOI 4x4'
vgate_assert 48 serial-contains 'gview: ready'
vgate_assert 48 serial-absent 'web: error'
vgate_assert 48 serial-absent 'web: offline '
vgate_assert 48 serial-absent 'web: download failed'
vgate_assert 48 serial-absent 'web: bookmark error'
vgate_assert 48 serial-absent '[EXC] parking:'
vgate_assert 48 share-contains 'WEB-DOWNLOADS.TXT' 'WEB-DL-DLPIC.QOI'
vgate_assert 48 share-contains 'FLINT/ws/bookmarks/ATOMS.jsonl' '/host/NEXT.HTML'
vgate_assert 48 python-archive tools/gate/spec-support/live-web.pyar assert-48-python-01
vgate_assert 48 snapshot-archive 'snap-48-0.raw' tools/gate/spec-support/live-web.pyar assert-48-snapshot-01
vgate_assert 48 snapshot-archive 'snap-48-1.raw' tools/gate/spec-support/live-web.pyar assert-48-snapshot-02
vgate_assert 48 snapshot-archive 'snap-48-2.raw' tools/gate/spec-support/live-web.pyar assert-48-snapshot-03
vgate_assert 48 python-archive tools/gate/spec-support/live-web.pyar assert-48-python-02

# --- M121c (#2566) run 49: the '?' chord-hint overlay ----------------------
# '?' in browsing mode raises the appkit overlay fed by the chord registry;
# Esc closes it. n= is the row count: no WEB app rows registered + the
# seat's globals — no kernel-terminal section, WEB's window is not a tty
# front-end. The `hints row` lines are the serial copy of the plate.
vgate_file script-hints.txt <<'EOFX'
exec WEB.ELF /host/PAGE.HTML
EOFX

vgate_run 49 -- \
    --screen '$RUN_DIR/screen-49' \
    --via-virtio \
    --script '$RUN_DIR/script-hints.txt' \
    --input-chords '?,escape,q' \
    --input-chords-after 'web: ready' \
    --script-expect 'web: quit' --timeout 240

vgate_assert 49 serial-contains 'web: ready'
vgate_assert 49 serial-contains 'web: hints n=40'
vgate_assert 49 serial-contains 'web: hints row ctrl+shift+p summon the command palette'
vgate_assert 49 serial-absent 'web: hints row ctrl+shift+c '
vgate_assert 49 serial-contains 'web: hints close'
vgate_assert 49 serial-contains 'web: quit'
vgate_assert 49 serial-absent '[EXC] parking:'

# --- boots 50-53 (M135b #2764): HTTP/1.1 wire honesty ---------------------
# The :packet responder streams canned responses, paced one segment per
# guest ACK: a chunked page, a gzip page, a corrupt gzip body (refused by
# name). Boot 53's keep-alive pair needs a REQUEST-DRIVEN responder instead:
# :packet streams its blob once per connection and never answers a second
# request on it, so it cannot prove one connection carried the page and its
# stylesheets. Boot 53 uses the responder boots 54-56 also use (started by
# their setup hook, which runs before every run): gzip page + two linked
# stylesheets, three requests down ONE connection.
vgate_setup_python_archive tools/gate/spec-support/live-web.pyar setup-08

# --- boot 50: a chunked page decodes and renders --------------------------
vgate_run 50 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-50' \
    --net '$RUN_DIR/cap50.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond '10.0.0.2:80:packet' --net-tcp-respond-payload '$RUN_DIR/page-chunked.bin' \
    --script '$RUN_DIR/script-fetch.txt' \
    --snapshot-after "web: settled" --snapshot-after "web: repaint" \
    --script-expect "web: ready" --timeout 120

vgate_assert 50 serial-contains 'web: url http://10.0.0.2/'
vgate_assert 50 serial-contains 'web: fetch 10.0.0.2/'
vgate_assert 50 serial-contains 'web: parse nodes='
vgate_assert 50 serial-contains 'web: settled'
vgate_assert 50 serial-contains 'web: repaint items='
vgate_assert 50 serial-contains 'web: ready'
vgate_assert 50 serial-absent 'web: error'
vgate_assert 50 serial-absent '[EXC] parking:'
vgate_assert 50 snapshot-archive 'snap-50-*.raw' tools/gate/spec-support/live-web.pyar assert-50-snapshot-01

# --- boot 51: a gzip page inflates and renders ----------------------------
vgate_run 51 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-51' \
    --net '$RUN_DIR/cap51.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond '10.0.0.2:80:packet' --net-tcp-respond-payload '$RUN_DIR/page-gzip.bin' \
    --script '$RUN_DIR/script-fetch.txt' \
    --snapshot-after "web: settled" --snapshot-after "web: repaint" \
    --script-expect "web: ready" --timeout 120

vgate_assert 51 serial-contains 'web: url http://10.0.0.2/'
vgate_assert 51 serial-contains 'web: fetch 10.0.0.2/'
vgate_assert 51 serial-contains 'web: parse nodes='
vgate_assert 51 serial-contains 'web: settled'
vgate_assert 51 serial-contains 'web: repaint items='
vgate_assert 51 serial-contains 'web: ready'
vgate_assert 51 serial-absent 'web: error'
vgate_assert 51 serial-absent '[EXC] parking:'
vgate_assert 51 snapshot-archive 'snap-51-*.raw' tools/gate/spec-support/live-web.pyar assert-51-snapshot-01

# --- boot 52: a corrupt gzip body refuses by name --------------------------
vgate_run 52 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-52' \
    --net '$RUN_DIR/cap52.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond '10.0.0.2:80:packet' --net-tcp-respond-payload '$RUN_DIR/page-gzip-bad.bin' \
    --script '$RUN_DIR/script-fetch.txt' \
    --script-expect "web: ready" --timeout 120

vgate_assert 52 serial-contains 'web: url http://10.0.0.2/'
vgate_assert 52 serial-contains 'web: fetch 10.0.0.2/'
vgate_assert 52 serial-contains 'web: error gzip-crc'
vgate_assert 52 serial-contains 'web: ready'
vgate_assert 52 serial-absent '[EXC] parking:'

# --- boot 53: keep-alive — page + linked CSS, exactly one connection ------
vgate_run 53 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-53' \
    --snapshot-after 'web: repaint' \
    --net '$RUN_DIR/cap53.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond '10.0.0.2:80:relay' --net-tcp-respond-relay 127.0.0.1:24601 \
    --script '$RUN_DIR/script-fetch.txt' \
    --script-expect "web: ready" --timeout 120

vgate_assert 53 serial-contains 'web: fetch 10.0.0.2/'
vgate_assert 53 serial-contains 'web: fetch 10.0.0.2/ka-a.css'
vgate_assert 53 serial-contains 'web: fetch 10.0.0.2/ka-b.css'
vgate_assert 53 serial-contains 'web: settled'
vgate_assert 53 serial-contains 'web: ready'
vgate_assert 53 serial-absent 'web: error'
vgate_assert 53 serial-absent '[EXC] parking:'
vgate_assert 53 python-archive tools/gate/spec-support/live-web.pyar assert-53-python-01
vgate_assert 53 snapshot-archive 'snap-53-*.raw' tools/gate/spec-support/live-web.pyar assert-53-snapshot-01

# --- boots 54-56 (M135d #2766): the net acceptance journey, K=3 ---------
# One boot per iteration — three independent VMs running the same journey:
#
#   1. GOHTTPD --tls /host/TLS.CRT /host/TLS.SEED 8443 answers a host TLS
#      1.3 client driven over the runner's byte relay (the live-httpd run
#      05 shape): handshake completes, the peer DER equals the staged
#      fixture, and the index page body comes back.
#   2. WEB fetches a GZIP page plus its two linked stylesheets off a real
#      keep-alive responder behind :relay — three requests down ONE
#      connection (the responder's receipt log counts one accept, three
#      requests; the runner prints 'answered the guest's SYN' once), both
#      stylesheets reaching the scanout.
#   3. Three more host SYNs land on the PLAIN listener (8080) at the same
#      marker; child_limit=2 admits two children and the third draws the
#      named refusal 'net: listen-saturated port=8080 bound=2' + RST —
#      the M135c (#2765) surface, run E's shape. The two rewarded children
#      send no Connection: close (HTTP/1.1 keep-alive) and the runner holds
#      its FIN behind a sentinel no reply contains, so they stay ESTABLISHED
#      while the third SYN meets the bound instead of closing first.
#
# The leg-2 responder is a real request-driven HTTP/1.1 server, not the
# :packet blob: packet mode streams its payload once per connection and
# never answers a second request on it, which cannot prove keep-alive.
#
# Two listeners keep the journey deterministic: --net-tcp-connect-after is
# one marker for every declared client, so the saturation trio shares its
# dispatch with the TLS client — aimed at 8443 the TLS SYN could lose the
# bound race and flake leg 1; separate ports cannot starve each other.
#
# The TLS listener execs FIRST for a subtler reason: the kernel's slot-0
# listener is the ipv4 fast path's `sockets.listener`, and that path feeds
# `sockets.receive` directly — past `claimTcpFrame`'s `noteSaturated`, so a
# saturated slot-0 port counts lsat but never prints the named marker
# (observed 2026-10-20: 'lbound=2 lsat=1' rows with no 'net:
# listen-saturated' line). The plain 8080 listener sits in
# extra_listeners, where every saturating SYN is named.
# script2 forwards only once 'httpd: listening on port 8443' prints, so
# both legs' targets exist before any client can fire; the runs end on
# script3's echo gated on 'web: ready', which postdates every handshake
# and refusal marker by seconds. GOHTTPD.ELF, TLS.CRT and TLS.SEED are
# staged by the setup hook below (the same env-gated fixture generator
# live-httpd uses).

vgate_file m135d-a.txt <<'EOF'
settings set font_size medium
net ip 10.0.0.1
net arp 10.0.0.2
exec GOHTTPD.ELF --tls /host/TLS.CRT /host/TLS.SEED 8443
EOF

vgate_file m135d-b.txt <<'EOF'
exec GOHTTPD.ELF
exec WEB.ELF http://10.0.0.2/
EOF

vgate_file m135d-c.txt <<'EOF'
echo m135d-accept-done
EOF

# Saturation trio payloads: one GET each, no Connection: close. HTTP/1.1
# defaults to keep-alive, so the two children the bound admits stay
# ESTABLISHED (the runner holds its FIN until the sentinel below appears in
# a reply, which never happens) and the third SYN meets a full listener —
# the genuine bound race, not three sessions that close before it fires.
vgate_file m135d-req-a.txt <<'EOF'
GET /A HTTP/1.1

EOF

vgate_file m135d-req-b.txt <<'EOF'
GET /B HTTP/1.1

EOF

vgate_file m135d-req-c.txt <<'EOF'
GET /C HTTP/1.1

EOF

# The TLS-over-stdio client, verbatim from live-httpd: ssl.MemoryBIO drives
# TLS 1.3 over the runner's byte relay; stderr is the evidence channel
# (into the run log). argv: CERT_DER_PATH [tls12]
vgate_file tlscli.py <<'EOF'
#!/usr/bin/env python3
import os, ssl, sys

cert_path = sys.argv[1]
tls12 = len(sys.argv) > 2 and sys.argv[2] == "tls12"

ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE
if tls12:
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.maximum_version = ssl.TLSVersion.TLSv1_2
else:
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.maximum_version = ssl.TLSVersion.TLSv1_3

inbio = ssl.MemoryBIO()
outbio = ssl.MemoryBIO()
so = ctx.wrap_bio(inbio, outbio, server_side=False)

def flush():
    while True:
        b = outbio.read()
        if not b:
            return
        os.write(1, b)

# Handshake loop: flush outgoing BIO, feed incoming stdin. An SSLError means
# the peer's alert arrived — print it for the log and stop.
ok = False
while True:
    try:
        so.do_handshake()
        ok = True
        break
    except ssl.SSLWantReadError:
        flush()
        block = os.read(0, 65536)
        if not block:
            break
        inbio.write(block)
    except ssl.SSLWantWriteError:
        flush()
    except ssl.SSLError as e:
        sys.stderr.write("TLSCLI: handshake ssl error %r\n" % (e,))
        break
    flush()

if not ok:
    sys.exit(0 if tls12 else 2)

peer = so.getpeercert(binary_form=True)
want = open(cert_path, "rb").read()
sys.stderr.write("TLSCLI: handshake ok, peer cert %d bytes, fixture match=%s\n"
                 % (len(peer or b""), peer == want))
so.write(b"GET / HTTP/1.1\r\nConnection: close\r\n\r\n")
flush()
body = b""
while True:
    try:
        d = so.read(4096)
        if not d:
            break
        body += d
    except ssl.SSLWantReadError:
        pass
    except ssl.SSLError as e:
        sys.stderr.write("TLSCLI: read err %r\n" % (e,))
        break
    block = os.read(0, 65536)
    if not block:
        break
    inbio.write(block)
sys.stderr.write("TLSCLI: body=%r\n" % body)
if b"VirelaiOS" not in body:
    sys.exit(3)
sys.exit(0)
EOF

# Leg 2's responder: a minimal keep-alive HTTP/1.1 server the runner
# reaches through :relay. It never parses beyond the request line and
# never closes on its own; every accept and request appends a receipt
# line the gate counts afterward (one accept, three requests = the whole
# page load rode one connection).
vgate_file m135d_httpd.py <<'EOF'
#!/usr/bin/env python3
import gzip, os, socket, sys, threading

out_path, port = sys.argv[1], int(sys.argv[2])
out = open(out_path, "a", buffering=1)

page = (b'<html><head><link rel="stylesheet" href="/ka-a.css">'
        b'<link rel="stylesheet" href="/ka-b.css"></head>'
        b'<body><h1>gzip keep-alive journey</h1>'
        b'<p>three fetches, one connection</p></body></html>')
routes = {
    "/": (b"Content-Encoding: gzip\r\n", gzip.compress(page, mtime=0)),
    "/ka-a.css": (b"", b"body { background-color: #7fdbff; }"),
    "/ka-b.css": (b"", b"h1 { background-color: #b58900; }"),
}

srv = socket.socket()
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("127.0.0.1", port))
srv.listen(4)
out.write("m135d-httpd ready\n")

next_id = [0]
def serve(c, cid):
    buf = b""
    while True:
        try:
            data = c.recv(65536)
        except OSError:
            return
        if not data:
            return
        buf += data
        while b"\r\n\r\n" in buf:
            head, buf = buf.split(b"\r\n\r\n", 1)
            reqline = head.split(b"\r\n", 1)[0].decode("latin1")
            path = reqline.split(" ")[1] if " " in reqline else "/"
            extra, body = routes.get(path, (b"", b"not found"))
            status = b"200 OK" if path in routes else b"404 Not Found"
            c.sendall(b"HTTP/1.1 " + status + b"\r\n" + extra +
                      b"Content-Length: " + str(len(body)).encode() +
                      b"\r\n\r\n" + body)
            out.write("conn=%d req=%s\n" % (cid, reqline))
            if b"connection: close" in head.lower():
                return

while True:
    try:
        c, _ = srv.accept()
    except OSError:
        break
    cid = next_id[0]; next_id[0] += 1
    out.write("accept conn=%d\n" % cid)
    threading.Thread(target=serve, args=(c, cid), daemon=True).start()
EOF

vgate_setup_python_archive tools/gate/spec-support/live-web.pyar setup-09

vgate_run 54 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-54' \
    --net '$RUN_DIR/cap54.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond '10.0.0.2:80:relay' --net-tcp-respond-relay 127.0.0.1:24601 \
    --net-tcp-connect '10.0.0.1:8443' \
    --net-tcp-connect-stream '$RUN_DIR/tlscli.py' \
    --net-tcp-connect-stream-arg '$RUN_DIR/TLS.CRT' \
    --net-tcp-connect '10.0.0.1:8080:$RUN_DIR/m135d-req-a.txt' \
    --net-tcp-connect '10.0.0.1:8080:$RUN_DIR/m135d-req-b.txt' \
    --net-tcp-connect '10.0.0.1:8080:$RUN_DIR/m135d-req-c.txt' \
    --net-tcp-connect-close-after 'M135D-HOLD' \
    --net-tcp-connect-after 'httpd: listening on port 8080' \
    --script '$RUN_DIR/m135d-a.txt' \
    --script2 '$RUN_DIR/m135d-b.txt' --script2-after 'httpd: listening on port 8443' \
    --script3 '$RUN_DIR/m135d-c.txt' --script3-after 'web: ready' --script3-delay 3 \
    --snapshot-after 'web: repaint' \
    --script-expect 'm135d-accept-done' --timeout 180

vgate_assert 54 serial-contains 'net ip: ip=10.0.0.1'
vgate_assert 54 serial-contains 'settings: font_size=medium'
vgate_assert 54 serial-contains 'httpd: listening on port 8443'
vgate_assert 54 serial-contains 'httpd: listening on port 8080'
vgate_assert 54 serial-contains 'net: listen-saturated port=8080 bound=2'
vgate_assert 54 serial-contains 'lbound=2 lsat=1'
vgate_assert 54 serial-contains 'web: url http://10.0.0.2/'
vgate_assert 54 serial-contains 'web: fetch 10.0.0.2/'
vgate_assert 54 serial-contains 'web: fetch 10.0.0.2/ka-a.css'
vgate_assert 54 serial-contains 'web: fetch 10.0.0.2/ka-b.css'
vgate_assert 54 serial-contains 'web: settled'
vgate_assert 54 serial-contains 'web: ready'
vgate_assert 54 serial-contains 'm135d-accept-done'
vgate_assert 54 serial-absent 'web: error'
vgate_assert 54 serial-absent 'web: offline '
vgate_assert 54 serial-absent 'web: read-timeout'
vgate_assert 54 serial-absent 'web: diagnostic '
vgate_assert 54 serial-absent 'httpd: tls alert'
vgate_assert 54 serial-absent 'httpd: tls error'
vgate_assert 54 serial-absent 'httpd: error'
vgate_assert 54 serial-absent '[EXC] parking:'
vgate_assert 54 output-contains 'NET-TCP-CONNECT: the guest refused the connection (RST)'
vgate_assert 54 python-archive tools/gate/spec-support/live-web.pyar assert-54-python-01
vgate_assert 54 python-archive tools/gate/spec-support/live-web.pyar assert-54-python-02
vgate_assert 54 snapshot-archive 'snap-54-*.raw' tools/gate/spec-support/live-web.pyar assert-54-snapshot-01

vgate_run 55 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-55' \
    --net '$RUN_DIR/cap55.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond '10.0.0.2:80:relay' --net-tcp-respond-relay 127.0.0.1:24601 \
    --net-tcp-connect '10.0.0.1:8443' \
    --net-tcp-connect-stream '$RUN_DIR/tlscli.py' \
    --net-tcp-connect-stream-arg '$RUN_DIR/TLS.CRT' \
    --net-tcp-connect '10.0.0.1:8080:$RUN_DIR/m135d-req-a.txt' \
    --net-tcp-connect '10.0.0.1:8080:$RUN_DIR/m135d-req-b.txt' \
    --net-tcp-connect '10.0.0.1:8080:$RUN_DIR/m135d-req-c.txt' \
    --net-tcp-connect-close-after 'M135D-HOLD' \
    --net-tcp-connect-after 'httpd: listening on port 8080' \
    --script '$RUN_DIR/m135d-a.txt' \
    --script2 '$RUN_DIR/m135d-b.txt' --script2-after 'httpd: listening on port 8443' \
    --script3 '$RUN_DIR/m135d-c.txt' --script3-after 'web: ready' --script3-delay 3 \
    --snapshot-after 'web: repaint' \
    --script-expect 'm135d-accept-done' --timeout 180

vgate_assert 55 serial-contains 'net ip: ip=10.0.0.1'
vgate_assert 55 serial-contains 'settings: font_size=medium'
vgate_assert 55 serial-contains 'httpd: listening on port 8443'
vgate_assert 55 serial-contains 'httpd: listening on port 8080'
vgate_assert 55 serial-contains 'net: listen-saturated port=8080 bound=2'
vgate_assert 55 serial-contains 'lbound=2 lsat=1'
vgate_assert 55 serial-contains 'web: url http://10.0.0.2/'
vgate_assert 55 serial-contains 'web: fetch 10.0.0.2/'
vgate_assert 55 serial-contains 'web: fetch 10.0.0.2/ka-a.css'
vgate_assert 55 serial-contains 'web: fetch 10.0.0.2/ka-b.css'
vgate_assert 55 serial-contains 'web: settled'
vgate_assert 55 serial-contains 'web: ready'
vgate_assert 55 serial-contains 'm135d-accept-done'
vgate_assert 55 serial-absent 'web: error'
vgate_assert 55 serial-absent 'web: offline '
vgate_assert 55 serial-absent 'web: read-timeout'
vgate_assert 55 serial-absent 'web: diagnostic '
vgate_assert 55 serial-absent 'httpd: tls alert'
vgate_assert 55 serial-absent 'httpd: tls error'
vgate_assert 55 serial-absent 'httpd: error'
vgate_assert 55 serial-absent '[EXC] parking:'
vgate_assert 55 output-contains 'NET-TCP-CONNECT: the guest refused the connection (RST)'
vgate_assert 55 python-archive tools/gate/spec-support/live-web.pyar assert-55-python-01
vgate_assert 55 python-archive tools/gate/spec-support/live-web.pyar assert-55-python-02
vgate_assert 55 snapshot-archive 'snap-55-*.raw' tools/gate/spec-support/live-web.pyar assert-55-snapshot-01

vgate_run 56 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-56' \
    --net '$RUN_DIR/cap56.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond '10.0.0.2:80:relay' --net-tcp-respond-relay 127.0.0.1:24601 \
    --net-tcp-connect '10.0.0.1:8443' \
    --net-tcp-connect-stream '$RUN_DIR/tlscli.py' \
    --net-tcp-connect-stream-arg '$RUN_DIR/TLS.CRT' \
    --net-tcp-connect '10.0.0.1:8080:$RUN_DIR/m135d-req-a.txt' \
    --net-tcp-connect '10.0.0.1:8080:$RUN_DIR/m135d-req-b.txt' \
    --net-tcp-connect '10.0.0.1:8080:$RUN_DIR/m135d-req-c.txt' \
    --net-tcp-connect-close-after 'M135D-HOLD' \
    --net-tcp-connect-after 'httpd: listening on port 8080' \
    --script '$RUN_DIR/m135d-a.txt' \
    --script2 '$RUN_DIR/m135d-b.txt' --script2-after 'httpd: listening on port 8443' \
    --script3 '$RUN_DIR/m135d-c.txt' --script3-after 'web: ready' --script3-delay 3 \
    --snapshot-after 'web: repaint' \
    --script-expect 'm135d-accept-done' --timeout 180

vgate_assert 56 serial-contains 'net ip: ip=10.0.0.1'
vgate_assert 56 serial-contains 'settings: font_size=medium'
vgate_assert 56 serial-contains 'httpd: listening on port 8443'
vgate_assert 56 serial-contains 'httpd: listening on port 8080'
vgate_assert 56 serial-contains 'net: listen-saturated port=8080 bound=2'
vgate_assert 56 serial-contains 'lbound=2 lsat=1'
vgate_assert 56 serial-contains 'web: url http://10.0.0.2/'
vgate_assert 56 serial-contains 'web: fetch 10.0.0.2/'
vgate_assert 56 serial-contains 'web: fetch 10.0.0.2/ka-a.css'
vgate_assert 56 serial-contains 'web: fetch 10.0.0.2/ka-b.css'
vgate_assert 56 serial-contains 'web: settled'
vgate_assert 56 serial-contains 'web: ready'
vgate_assert 56 serial-contains 'm135d-accept-done'
vgate_assert 56 serial-absent 'web: error'
vgate_assert 56 serial-absent 'web: offline '
vgate_assert 56 serial-absent 'web: read-timeout'
vgate_assert 56 serial-absent 'web: diagnostic '
vgate_assert 56 serial-absent 'httpd: tls alert'
vgate_assert 56 serial-absent 'httpd: tls error'
vgate_assert 56 serial-absent 'httpd: error'
vgate_assert 56 serial-absent '[EXC] parking:'
vgate_assert 56 output-contains 'NET-TCP-CONNECT: the guest refused the connection (RST)'
vgate_assert 56 python-archive tools/gate/spec-support/live-web.pyar assert-56-python-01
vgate_assert 56 python-archive tools/gate/spec-support/live-web.pyar assert-56-python-02
vgate_assert 56 snapshot-archive 'snap-56-*.raw' tools/gate/spec-support/live-web.pyar assert-56-snapshot-01
# --- boot 57 (M153e #2925): save-as .pdf — the raster leg -------------------
# The M124b picker again, but the picked name ends .pdf: the laid-out
# document is repainted full-height off-screen, center-sampled 1280->1024,
# sliced to Letter pages and written through pdfwrite. '?' and Esc ride the
# same chord burst after Return so the 'web: hints close' receipt postdates
# the restored frame; a 3 s script2 echo ('web-pdf-shot') then anchors the
# scanout snapshot — the kind-4 capture copies the CURRENT scanout, so it
# needs a marker behind the composite, like run 46's plate capture.
# Host-side, a python leg parses the file and cross-checks the
# marker's page/byte counts against it; a second renders page 1 through
# CoreGraphics (cgrender, the ADR 0040 outside reference) and compares it
# with the scanout's page crop inside the pinned tolerance.
vgate_file script-pdf-shot.txt <<'EOF'
echo web-pdf-shot
EOF

vgate_run 57 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-57' \
    --script '$RUN_DIR/script-local.txt' \
    --input-chords 'ctrl-shift-s,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,W,E,B,S,A,V,E,.,P,D,F,return,?,escape' --input-chords-after 'web: ready' \
    --script2 '$RUN_DIR/script-pdf-shot.txt' --script2-after 'web: hints close' --script2-delay 3 \
    --snapshot-after 'web-pdf-shot' \
    --script-expect 'web-pdf-shot' --timeout 240

vgate_assert 57 serial-absent 'web: budget over'
vgate_assert 57 serial-contains 'web: url /host/PAGE.HTML'
vgate_assert 57 serial-contains 'web: saveas pdf /host/WEBSAVE.PDF pages='
vgate_assert 57 serial-contains 'web: save /host/WEBSAVE.PDF'
vgate_assert 57 serial-contains 'web: hints close'
vgate_assert 57 serial-absent 'web: saveas pdf refused'
vgate_assert 57 serial-absent 'web: save cancel'
vgate_assert 57 serial-absent 'web: download failed'
vgate_assert 57 serial-absent 'web: error'
vgate_assert 57 serial-absent '[EXC] parking:'
vgate_assert 57 python-archive tools/gate/spec-support/live-web.pyar assert-57-python-01
vgate_assert 57 snapshot-archive 'snap-57-0.raw' tools/gate/spec-support/live-web.pyar assert-57-snapshot-01
vgate_assert 57 python-archive tools/gate/spec-support/live-web.pyar assert-57-python-02

# --- boot 58 (#2940): the enforce leg — WEB's writes land under enforce -----
# A run-scoped share (`--cvc-file`, the go-agentd posture-leg pattern: a
# later --cvc-file in a run's own flags overrides the armed share for that
# boot only) carries a GRANTS.TXT of `#v1 mode=enforce` and NO user rows,
# so the compiled base rows decide — under #2939's table WEB.ELF's row
# carries `file`, so the picker's save-as lands WEBSAVE.HTML and the
# bare-'s' download lands WEB-DL-PAGE.HTML (plus the ledger row). A row
# that still lacked `file` would fail BY NAME — `refused:file_denied
# name=WEB.ELF word=file` and `web: download failed file` — never quietly;
# the asserts pin that refusal's absence AND the audit receipt's absence
# (the enforce posture), while the python hook proves the share's
# GRANTS.TXT really carried mode=enforce and both payloads are byte-exact.
#
# Run 45's picker choreography verbatim — ctrl-shift-s, nine backspaces
# clearing the seeded PAGE.HTML name, the fresh name, Return — then one
# `--input-key 1` (macOS kVK_S) fires the bare-s save only AFTER the
# save-as marker, so the 's' can never land inside the picker's name
# field. Run ends on the download's done marker.

vgate_setup_python_archive tools/gate/spec-support/live-web.pyar setup-10

vgate_run 58 -- \
    --screen '$RUN_DIR/screen' --via-virtio \
    --cvc-file '$RUN_DIR/enf-share' \
    --script '$RUN_DIR/script-local.txt' \
    --input-chords 'ctrl-shift-s,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,W,E,B,S,A,V,E,.,H,T,M,L,return' --input-chords-after 'web: ready' \
    --input-key 1 --input-key-after 'web: save /host/WEBSAVE.HTML' \
    --script-expect 'web: download done PAGE.HTML' --timeout 240

vgate_assert 58 serial-absent 'web: budget over'
vgate_assert 58 serial-contains 'web: url /host/PAGE.HTML'
# The save-as leg: the picker returned /host/WEBSAVE.HTML, the staged
# write committed it and the ledger path marked it — under a missing
# `file` word the FileOpen is refused EACCES and `web: save` never
# prints.
vgate_assert 58 serial-contains 'web: download /host/WEBSAVE.HTML '
vgate_assert 58 serial-contains 'web: save /host/WEBSAVE.HTML'
# The bare-s download leg: the same staged-write path under the fixed
# WEB-DL- name.
vgate_assert 58 serial-contains 'web: download start PAGE.HTML bytes='
vgate_assert 58 serial-contains 'web: download /host/WEB-DL-PAGE.HTML '
vgate_assert 58 serial-contains 'web: download done PAGE.HTML'
# The enforce posture's named failures, absent by name.
vgate_assert 58 serial-absent 'refused:file_denied name=WEB.ELF'
vgate_assert 58 serial-absent 'refused:'
vgate_assert 58 serial-absent 'verdict=audit:'
vgate_assert 58 serial-absent 'web: save cancel'
vgate_assert 58 serial-absent 'web: download failed'
vgate_assert 58 serial-absent 'web: error'
vgate_assert 58 serial-absent '[EXC] parking:'
vgate_assert 58 serial-absent 'exited status=139'

# The share evidence (this run's share is enf-share, not the armed one —
# share-* asserts read the armed share, so the check is python): the
# GRANTS.TXT the boot read really was `#v1 mode=enforce` with no user
# rows; WEBSAVE.HTML is byte-exact PAGE.HTML (the run-45 compare);
# WEB-DL-PAGE.HTML holds the same body; the downloads ledger rows both.
vgate_assert 58 python-archive tools/gate/spec-support/live-web.pyar assert-58-python-01

# --- M190d (#3239): the menubar — F10 engages the bar on the title row,
# right right right lands on Tools, down opens it, and the Chord hints row
# fires the identical '?' overlay path (registry receipts included). The
# start surface needs no page.
vgate_file script-menu.txt <<'EOFS'
tabwm
tabwm start
EOFS

vgate_file script2-menu.txt <<'EOFS'
exec WEB.ELF
EOFS

vgate_file script3-menu.txt <<'EOFS'
dui close 2
echo rx-web-menu-ok
EOFS

vgate_run 61 -- \
    --screen '$RUN_DIR/screen-menu' \
    --via-virtio \
    --script '$RUN_DIR/script-menu.txt' \
    --script2 '$RUN_DIR/script2-menu.txt' --script2-after 'tabwm: sidebar-rendered' \
    --input-chords 'f10,right,right,right,down,down,down,down,return,escape' \
    --input-chords-after 'web: ready' \
    --script3 '$RUN_DIR/script3-menu.txt' --script3-after 'web: hints n=40' \
    --script-expect 'rx-web-menu-ok' --timeout 240

vgate_assert 61 serial-contains 'exec: loaded WEB.ELF'
vgate_assert 61 serial-contains 'web: menu open'
vgate_assert 61 serial-contains 'web: menu Chord hints'
vgate_assert 61 serial-contains 'web: hints n=40'
vgate_assert 61 serial-contains 'rx-web-menu-ok'
vgate_assert 61 serial-absent '[EXC] parking:'
vgate_assert 61 serial-absent 'exited status=139'

# --- M211a (#3867): the DOM-RPC worker seam. Leg 62's scripted page execs
# QJS.BIN --dom-rpc over the inherited-fd wire after the frame is painted;
# 63 direct-drives the worker over an argv ops spool for the protocol's
# named refusals; 64 removes the binary so the refused exec lands
# 'web: script worker gone' while the page still paints. K=3 rides the
# spec-level vgate_repeat.
vgate_file script-domrpc.txt <<'EOFS'
vf mv QJSHELD.BIN QJS.BIN
exec WEB.ELF /host/SCRIPTED.HTML
EOFS

vgate_file script-rpcops.txt <<'EOFS'
vf mv QJSHELD.BIN QJS.BIN
exec QJS.BIN --dom-rpc /host/RPCOPS.BAD
EOFS

vgate_file script-rpcdead.txt <<'EOFS'
vf mv QJS.BIN QJSHELD.BIN
exec WEB.ELF /host/SCRIPTED.HTML
EOFS

vgate_setup_python_archive tools/gate/spec-support/live-web.pyar setup-11

# --- boot 62: the eval round-trip — page paints, worker runs to done ----
vgate_run 62 -- \
    --screen '$RUN_DIR/screen-rpc' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-domrpc.txt' \
    --script-expect 'web: script done' --timeout 120

vgate_assert 62 serial-contains 'web: ready'
vgate_assert 62 serial-contains 'web: script n='
vgate_assert 62 serial-contains 'web: script worker pid='
vgate_assert 62 serial-contains 'web: script hello version=4'
vgate_assert 62 serial-count 'web: script rc=0' 2
vgate_assert 62 serial-contains 'web: script done'
vgate_assert 62 serial-absent 'web: script worker gone'
vgate_assert 62 serial-absent 'web: script stage-fail'
vgate_assert 62 serial-absent 'web: error'
vgate_assert 62 serial-absent '[EXC] parking:'
vgate_assert 62 share-contains 'WEBRPC.OUT~' '"out":"3'
vgate_assert 62 share-contains 'WEBRPC.OUT~' '"out":"20'

# --- boot 63: the protocol's named refusals, direct-drive ---------------
vgate_run 63 -- \
    --script '$RUN_DIR/script-rpcops.txt' \
    --script-expect 'qjs: clean' --timeout 120

vgate_assert 63 serial-contains 'dom_rpc_hello'
vgate_assert 63 serial-contains '"op":"hello","ok":true,"version":4'
vgate_assert 63 serial-contains '"out":"3'
vgate_assert 63 serial-contains 'dom_rpc_op'
vgate_assert 63 serial-contains 'dom_rpc_version'
vgate_assert 63 serial-contains 'dom_rpc_parse'
vgate_assert 63 serial-contains 'qjs: clean'
vgate_assert 63 serial-absent '[EXC] parking:'

# --- boot 64: worker-death — no binary, page still paints ---------------
vgate_run 64 -- \
    --screen '$RUN_DIR/screen-dead' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-rpcdead.txt' \
    --script-expect 'web: script worker gone' --timeout 120

vgate_assert 64 serial-contains 'web: ready'
vgate_assert 64 serial-contains 'web: script n='
vgate_assert 64 serial-contains 'web: script worker gone'
vgate_assert 64 serial-absent 'web: script done'
vgate_assert 64 serial-absent '[EXC] parking:'

# --- boots 65-66 (M212b #3873): negotiated h2 and the h1 fallback ------
# 65: WEB dials leaf.example.com over the runner relay to an ALPN-h2 peer.
# The whole keep-alive journey rides ONE connection — page on stream 1,
# ka-a.css on 3, ka-b.css on 5 — and ka-b.css is padded past the 65535-
# byte receive window so the peer cannot finish it until the guest
# returns WINDOW_UPDATE credit (the flow-control leg). 66: the same
# routes on a TLS peer with no ALPN configured — the negotiated pick is
# "none", the wire speaks HTTP/1.1, and the same page paints.

vgate_file script-h2page.txt <<'EOF'
net ip 10.0.0.1
net arp 93.184.216.34
EOF

vgate_file script-h2page-h1.txt <<'EOF'
net ip 10.0.0.1
net arp 93.184.216.34
EOF

# The snapshot's deterministic present window (see boot 65 note): echo a
# marker 3 s after 'web: ready', and arm the snapshot on THAT marker.
vgate_file h2-done.txt <<'EOF'
echo h2-page-done
EOF

vgate_file h2page.py <<'EOF'
#!/usr/bin/env python3
"""M212b (#3873) hermetic h2 page server for the live-web legs.

One script, two wire shapes on the same three routes:

- --proto h2: TLS 1.3 + ALPN "h2". Requests arrive as HEADERS on odd
  stream ids; the page and its two stylesheets answer on ONE connection
  (streams 1, 3, 5). ka-b.css is padded past the guest's 65535-byte
  receive window, so the server literally cannot finish the body until
  the guest returns WINDOW_UPDATE credit — the block-and-wait in
  send_body is the leg's flow-control evidence.
- --proto h1: the same TLS listener with NO ALPN configured, so the
  negotiated pick is "none" and the same routes answer over HTTP/1.1
  keep-alive — the clean fallback leg.

The wire is hand-rolled on purpose (the h2responder.py discipline): the
codec's whole test surface is the frame grammar, and an h2 library
would be a second implementation of the thing under test. Every accept,
stream, and window update writes a receipt line the gate counts.
"""
import argparse
import gzip
import socket
import ssl
import sys
import time

# #3913: the gate reads this peer's receipts WHILE the guest connection is
# still open (leg 66 asserts the last conn's three requests at the
# h2-page-done marker). Block-buffered stdout hid the request lines until a
# later flush and the leg read one line out of three: line buffer here.
try:
    sys.stdout.reconfigure(line_buffering=True)
except AttributeError:  # pragma: no cover - pre-3.7 only
    pass

FRAME_DATA, FRAME_HEADERS, FRAME_RST = 0x0, 0x1, 0x3
FRAME_SETTINGS, FRAME_PING, FRAME_GOAWAY = 0x4, 0x6, 0x7
FRAME_WINDOW = 0x8
FLAG_ACK, FLAG_END_STREAM, FLAG_END_HEADERS = 0x1, 0x1, 0x4

PAGE = (b'<html><head><link rel="stylesheet" href="/ka-a.css">'
        b'<link rel="stylesheet" href="/ka-b.css"></head>'
        b'<body><h1>h2 keep-alive journey</h1>'
        b'<p>three fetches, one connection, negotiated h2</p></body></html>')
# ~78 KiB — past the 65535-byte client receive window, so the body can
# only complete once the guest returns credit.
CSS_B = (b"h1 { background-color: #b58900; }\n/*" + b"x" * 80000 + b"*/")

ROUTES = {
    "/": (gzip.compress(PAGE, mtime=0), True),
    "/ka-a.css": (b"body { background-color: #7fdbff; }", False),
    "/ka-b.css": (CSS_B, False),
}


def frame(typ, flags, sid, payload):
    return len(payload).to_bytes(3, "big") + bytes([typ, flags]) + \
        sid.to_bytes(4, "big") + payload


def read_exact(s, n):
    b = b""
    while len(b) < n:
        chunk = s.recv(n - len(b))
        if not chunk:
            raise EOFError("short read at %d/%d" % (len(b), n))
        b += chunk
    return b


def read_frame(s):
    hdr = read_exact(s, 9)
    ln = int.from_bytes(hdr[:3], "big")
    return hdr[3], hdr[4], \
        int.from_bytes(hdr[5:9], "big") & 0x7FFFFFFF, read_exact(s, ln)


def rstr(block, i):
    n = block[i] & 0x7f
    huff = block[i] & 0x80
    i += 1
    if n == 0x7f:
        n, shift = 0, 0
        while True:
            c = block[i]
            i += 1
            n |= (c & 0x7f) << shift
            shift += 7
            if not c & 0x80:
                break
    raw = block[i:i + n]
    i += n
    if huff:
        raise ValueError("huffman-coded request field")
    return raw.decode("utf-8", "replace"), i


def hpack_fields(block):
    """The minimal decode of THIS client's request block: indexed static
    entries, plus literal fields with 4- or 6-bit name prefixes."""
    static = {1: ":authority", 2: ":method", 4: ":path", 7: ":scheme"}
    fields = {}
    i = 0
    while i < len(block):
        b = block[i]
        i += 1
        if b & 0x80:
            continue  # indexed static (":method GET", ":scheme https")
        if b & 0x40:
            nidx = b & 0x3f
            if nidx == 0x3f:
                v, shift = 0, 0
                while True:
                    c = block[i]
                    i += 1
                    v |= (c & 0x7f) << shift
                    shift += 7
                    if not c & 0x80:
                        break
                nidx = 63 + v
        else:
            nidx = b & 0x0f
            if nidx == 0x0f:
                v, shift = 0, 0
                while True:
                    c = block[i]
                    i += 1
                    v |= (c & 0x7f) << shift
                    shift += 7
                    if not c & 0x80:
                        break
                nidx = 15 + v
        if nidx == 0:
            name, i = rstr(block, i)
        else:
            name = static.get(nidx, "idx%d" % nidx)
        value, i = rstr(block, i)
        fields[name] = value
    return fields


def hstr(s):
    raw = s.encode()
    return bytes([len(raw)]) + raw


def serve_h2(s, cid, out):
    preface = read_exact(s, 24)
    if preface != b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n":
        raise ValueError("bad client preface: %r" % preface)
    typ, flags, sid, payload = read_frame(s)
    if typ != FRAME_SETTINGS or sid != 0:
        raise ValueError("first client frame not SETTINGS: %d" % typ)
    s.sendall(frame(FRAME_SETTINGS, 0, 0, b""))
    s.sendall(frame(FRAME_SETTINGS, FLAG_ACK, 0, b""))
    conn_win = 65535
    stream_win = {}

    def apply_window(fsid, payload):
        nonlocal conn_win
        inc = int.from_bytes(payload, "big") & 0x7FFFFFFF
        if fsid == 0:
            conn_win += inc
        else:
            stream_win[fsid] = stream_win.get(fsid, 65535) + inc
        out.write("h2page: conn=%d window-update sid=%d inc=%d\n"
                  % (cid, fsid, inc))

    def await_credit(sid):
        nonlocal conn_win
        while stream_win.get(sid, 65535) <= 0 or conn_win <= 0:
            out.write("h2page: conn=%d blocked sid=%d conn_win=%d "
                      "stream_win=%d\n"
                      % (cid, sid, conn_win, stream_win.get(sid, -1)))
            typ, flags, fsid, payload = read_frame(s)
            if typ == FRAME_WINDOW:
                apply_window(fsid, payload)
            elif typ == FRAME_PING:
                s.sendall(frame(FRAME_PING, FLAG_ACK, 0, payload))
            else:
                out.write("h2page: conn=%d ignored type=%d sid=%d "
                          "while blocked\n" % (cid, typ, fsid))

    def send_body(sid, body):
        nonlocal conn_win
        off = 0
        while off < len(body):
            n = min(16384, len(body) - off, conn_win, stream_win[sid])
            if n <= 0:
                await_credit(sid)
                continue
            flags = FLAG_END_STREAM if off + n == len(body) else 0
            s.sendall(frame(FRAME_DATA, flags, sid, body[off:off + n]))
            off += n
            conn_win -= n
            stream_win[sid] -= n

    while True:
        typ, flags, sid, payload = read_frame(s)
        if typ == FRAME_HEADERS:
            fields = hpack_fields(payload)
            path = fields.get(":path", "/")
            stream_win[sid] = 65535
            out.write("h2page: conn=%d stream=%d path=%s\n" % (cid, sid, path))
            body, gz = ROUTES.get(path, (b"not found", False))
            head = bytes([0x88 if path in ROUTES else 0x8d])
            head += b"\x0f\x0d" + hstr(str(len(body)))  # content-length (28)
            if gz:
                head += b"\x0f\x0b" + hstr("gzip")     # content-encoding (26)
            s.sendall(frame(FRAME_HEADERS, FLAG_END_HEADERS, sid, head))
            send_body(sid, body)
        elif typ == FRAME_WINDOW:
            apply_window(sid, payload)
        elif typ == FRAME_PING:
            s.sendall(frame(FRAME_PING, FLAG_ACK, 0, payload))
        elif typ == FRAME_SETTINGS:
            continue  # an unexpected re-SETTINGS is dropped, not fatal
        elif typ == FRAME_RST:
            stream_win.pop(sid, None)
            out.write("h2page: conn=%d rst sid=%d\n" % (cid, sid))
        elif typ == FRAME_GOAWAY:
            out.write("h2page: conn=%d goaway\n" % cid)
            return
        else:
            out.write("h2page: conn=%d ignored type=%d sid=%d\n"
                      % (cid, typ, sid))


def serve_h1(s, cid, out):
    buf = b""
    while True:
        while b"\r\n\r\n" not in buf:
            chunk = s.recv(65536)
            if not chunk:
                return
            buf += chunk
            if len(buf) > 16384:
                raise ValueError("request head over bound")
        head, buf = buf.split(b"\r\n\r\n", 1)
        line = head.split(b"\r\n")[0].decode("ascii", "replace")
        out.write("h2page: conn=%d req=%s\n" % (cid, line))
        parts = line.split()
        path = parts[1] if len(parts) == 3 else ""
        body, gz = ROUTES.get(path, (b"not found", False))
        status = b"200 OK" if path in ROUTES else b"404 Not Found"
        resp = (b"HTTP/1.1 " + status + b"\r\nContent-Length: " +
                str(len(body)).encode() +
                (b"\r\nContent-Encoding: gzip" if gz else b"") +
                b"\r\nConnection: keep-alive\r\n\r\n" + body)
        s.sendall(resp)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--cert", required=True, help="PEM chain, leaf first")
    ap.add_argument("--key", required=True)
    ap.add_argument("--proto", choices=("h2", "h1"), required=True)
    ap.add_argument("--accept", type=int, default=1)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--timeout", type=float, default=30.0)
    a = ap.parse_args()

    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.maximum_version = ssl.TLSVersion.TLSv1_3
    if a.proto == "h2":
        ctx.set_alpn_protocols(["h2"])
    # h1 mode configures NO ALPN at all: the negotiated pick is "none",
    # the clean-fallback shape the leg pins.
    try:
        ctx.load_cert_chain(a.cert, a.key)
    except Exception as e:
        sys.stderr.write("h2page: cannot load %s: %s\n" % (a.cert, e))
        return 2

    ls = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    ls.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    ls.bind((a.host, a.port))
    ls.listen(8)
    sys.stdout.write("h2page: listening on %s:%d proto=%s\n"
                     % (a.host, a.port, a.proto))
    sys.stdout.flush()

    conn_id = 0
    deadline = time.monotonic() + a.timeout
    while conn_id < a.accept:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        ls.settimeout(remaining)
        try:
            raw, _ = ls.accept()
        except socket.timeout:
            break
        conn_id += 1
        try:
            # The handshake read must be bounded BEFORE wrap: an accepted
            # conn whose handshake never lands would otherwise park the
            # whole accept loop behind it and every later leg's dial
            # would stall at 'web: error tls'.
            raw.settimeout(30)
            with ctx.wrap_socket(raw, server_side=True) as s:
                s.settimeout(60)
                alpn = s.selected_alpn_protocol() or "none"
                sys.stdout.write("h2page: conn=%d alpn=%s\n" % (conn_id, alpn))
                sys.stdout.flush()
                if a.proto == "h2":
                    serve_h2(s, conn_id, sys.stdout)
                else:
                    serve_h1(s, conn_id, sys.stdout)
                sys.stdout.write("h2page: conn=%d done\n" % conn_id)
                sys.stdout.flush()
        except (ssl.SSLError, OSError, EOFError, ValueError) as e:
            sys.stdout.write("h2page: conn=%d refused: %s\n" % (conn_id, e))
            sys.stdout.flush()
        finally:
            try:
                raw.close()
            except OSError:
                pass
    ls.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
EOF

vgate_setup_python_archive tools/gate/spec-support/live-web.pyar setup-12

vgate_run 65 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-65' \
    --net '$RUN_DIR/cap65.bin' --net-arp-respond 93.184.216.34 \
    --net-dns-respond 93.184.216.34 \
    --net-tcp-respond 93.184.216.34:24570:relay --net-tcp-respond-relay 127.0.0.1:24570 \
    --script '$RUN_DIR/script-h2page.txt' \
    --script2 '$RUN_DIR/script-arp-probe.txt' --script2-after 'net arp: request for 93.184.216.34 sent' --script2-delay 1 \
    --host-cmd-after 'net arp: 93.184.216.34 is at 02:00:00:00:00:02:send-serial' \
    --host-serial-send 'exec WEB.ELF --dns=93.184.216.34 https://leaf.example.com:24570/' \
    --script3 '$RUN_DIR/h2-done.txt' --script3-after 'web: ready' --script3-delay 3 \
    --snapshot-after 'h2-page-done' \
    --script-expect 'h2-page-done' --timeout 180

vgate_assert 65 serial-contains 'net ip: ip=10.0.0.1'
vgate_assert 65 serial-contains 'net arp: 93.184.216.34 is at 02:00:00:00:00:02'
vgate_assert 65 serial-contains 'web: dns leaf.example.com 93.184.216.34'
vgate_assert 65 serial-contains 'web: tls leaf.example.com virelai-gate-roots-2026-09-14'
vgate_assert 65 serial-contains 'web: alpn h2'
vgate_assert 65 serial-contains 'web: fetch leaf.example.com/ proto=h2 stream=1'
vgate_assert 65 serial-contains 'web: fetch leaf.example.com/ka-a.css proto=h2 stream=3'
vgate_assert 65 serial-contains 'web: fetch leaf.example.com/ka-b.css proto=h2 stream=5'
vgate_assert 65 serial-contains 'web: settled'
vgate_assert 65 serial-contains 'web: ready'
vgate_assert 65 serial-contains 'h2-page-done'
vgate_assert 65 serial-absent 'web: error'
vgate_assert 65 serial-absent 'web: h2-refuse'
vgate_assert 65 serial-absent 'GET / HTTP'
vgate_assert 65 serial-absent '[EXC] parking:'
vgate_assert 65 python-archive tools/gate/spec-support/live-web.pyar assert-65-python-01
vgate_assert 65 snapshot-archive 'snap-65-*.raw' tools/gate/spec-support/live-web.pyar assert-65-snapshot-01

# --- boot 66: ALPN-less peer — the same routes over HTTP/1.1 ----------
vgate_run 66 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-66' \
    --net '$RUN_DIR/cap66.bin' --net-arp-respond 93.184.216.34 \
    --net-dns-respond 93.184.216.34 \
    --net-tcp-respond 93.184.216.34:24571:relay --net-tcp-respond-relay 127.0.0.1:24571 \
    --script '$RUN_DIR/script-h2page-h1.txt' \
    --script2 '$RUN_DIR/script-arp-probe.txt' --script2-after 'net arp: request for 93.184.216.34 sent' --script2-delay 1 \
    --host-cmd-after 'net arp: 93.184.216.34 is at 02:00:00:00:00:02:send-serial' \
    --host-serial-send 'exec WEB.ELF --dns=93.184.216.34 https://leaf.example.com:24571/' \
    --script3 '$RUN_DIR/h2-done.txt' --script3-after 'web: ready' --script3-delay 3 \
    --snapshot-after 'h2-page-done' \
    --script-expect 'h2-page-done' --timeout 180

vgate_assert 66 serial-contains 'net arp: 93.184.216.34 is at 02:00:00:00:00:02'
vgate_assert 66 serial-contains 'web: dns leaf.example.com 93.184.216.34'
vgate_assert 66 serial-contains 'web: tls leaf.example.com virelai-gate-roots-2026-09-14'
vgate_assert 66 serial-contains 'web: alpn none'
vgate_assert 66 serial-contains 'web: fetch leaf.example.com/ proto=http/1.1'
vgate_assert 66 serial-contains 'web: fetch leaf.example.com/ka-a.css proto=http/1.1'
vgate_assert 66 serial-contains 'web: fetch leaf.example.com/ka-b.css proto=http/1.1'
vgate_assert 66 serial-contains 'web: settled'
vgate_assert 66 serial-contains 'web: ready'
vgate_assert 66 serial-contains 'h2-page-done'
vgate_assert 66 serial-absent 'proto=h2'
vgate_assert 66 serial-absent 'web: error'
vgate_assert 66 serial-absent 'web: h2-refuse'
vgate_assert 66 serial-absent '[EXC] parking:'
vgate_assert 66 python-archive tools/gate/spec-support/live-web.pyar assert-66-python-01
vgate_assert 66 snapshot-archive 'snap-66-*.raw' tools/gate/spec-support/live-web.pyar assert-66-snapshot-01
# --- boots 67-70 (M211b #3868): bounded DOM read ops over the wire -----
# 67: a real script reads the page it rode in on — <title>, an id'd
# node's textContent, an attribute, a missing id's null — and logs the
# values to serial through console.log's own wire op. 68: an op outside
# the v3 set is refused by name — node.query/doc.write get
# dom_op_refused, an unknown name dom_op_unknown, each reaching JS as a
# catchable exception. 69: a console.log storm hits the 64-op per-script
# budget — the refusal lands on serial from the worker's exception
# diagnostic and every served op's marker precedes it. 70: a pure-JS
# spin dies at the script's wall budget — the eval reply names
# script_budget_time. Each restocks QJS.BIN the way leg 62 does.
vgate_file script-domread.txt <<'EOFS'
vf mv QJSHELD.BIN QJS.BIN
exec WEB.ELF /host/DOMREAD.HTML
EOFS

vgate_file script-domref.txt <<'EOFS'
vf mv QJSHELD.BIN QJS.BIN
exec WEB.ELF /host/DOMREF.HTML
EOFS

vgate_file script-domstorm.txt <<'EOFS'
vf mv QJSHELD.BIN QJS.BIN
exec WEB.ELF /host/DOMSTORM.HTML
EOFS

vgate_file script-domspin.txt <<'EOFS'
vf mv QJSHELD.BIN QJS.BIN
exec WEB.ELF /host/DOMSPIN.HTML
EOFS

# --- boot 67: title + id-addressed reads, console.log -> serial -------
vgate_run 67 -- \
    --screen '$RUN_DIR/screen-domread' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-domread.txt' \
    --script-expect 'web: script done' --timeout 120

vgate_assert 67 serial-contains 'web: ready'
vgate_assert 67 serial-contains 'web: script hello version=4'
vgate_assert 67 serial-contains 'web: dom doc.title ok'
vgate_assert 67 serial-count 'web: dom node.text ok' 2
vgate_assert 67 serial-contains 'web: dom node.attr ok'
vgate_assert 67 serial-contains 'web: console title=Dom Reads Page'
vgate_assert 67 serial-contains 'web: console text=alpha lead text'
vgate_assert 67 serial-contains 'web: console attr=pinned'
vgate_assert 67 serial-contains 'web: console missing=null'
vgate_assert 67 serial-contains 'web: script rc=0 ops=8'
vgate_assert 67 serial-contains 'web: script done ops=8'
vgate_assert 67 serial-absent 'web: script worker gone'
vgate_assert 67 serial-absent 'dom_op_'
vgate_assert 67 serial-absent '[EXC] parking:'

# --- boot 68: refusals name their op, on the wire and in JS -----------
vgate_run 68 -- \
    --screen '$RUN_DIR/screen-domref' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-domref.txt' \
    --script-expect 'web: script done' --timeout 120

vgate_assert 68 serial-contains 'web: ready'
vgate_assert 68 serial-contains 'web: dom node.query dom_op_refused'
vgate_assert 68 serial-contains 'web: dom doc.write dom_op_refused'
vgate_assert 68 serial-contains 'web: dom bogus.op dom_op_unknown'
vgate_assert 68 serial-contains 'web: console refused=dom_op_refused'
vgate_assert 68 serial-contains 'web: console set=dom_op_refused'
vgate_assert 68 serial-contains 'web: console unknown=dom_op_unknown'
vgate_assert 68 serial-contains 'web: script rc=0 ops=6'
vgate_assert 68 serial-contains 'web: script done ops=6'
vgate_assert 68 serial-absent 'web: script worker gone'
vgate_assert 68 serial-absent '[EXC] parking:'

# --- boot 69: the 64-op per-script budget refuses script_budget_ops ---
vgate_run 69 -- \
    --screen '$RUN_DIR/screen-domstorm' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-domstorm.txt' \
    --script-expect 'web: script done' --timeout 120

vgate_assert 69 serial-contains 'web: ready'
vgate_assert 69 serial-contains 'web: console x'
vgate_assert 69 serial-contains 'script_budget_ops'
vgate_assert 69 serial-contains 'web: script rc=70 error=JSException'
vgate_assert 69 serial-contains 'web: script done ops=32'
vgate_assert 69 serial-absent 'web: script worker gone'
vgate_assert 69 serial-absent '[EXC] parking:'

# --- boot 70: a pure-JS spin dies at the wall budget ------------------
vgate_run 70 -- \
    --screen '$RUN_DIR/screen-domspin' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-domspin.txt' \
    --script-expect 'web: script done' --timeout 120

vgate_assert 70 serial-contains 'web: ready'
vgate_assert 70 serial-contains 'web: script rc=70 error=script_budget_time'
vgate_assert 70 serial-contains 'web: script done'
vgate_assert 70 serial-absent 'web: script worker gone'
vgate_assert 70 serial-absent '[EXC] parking:'
# --- boots 71-73 (M211c #3869): DOM write ops + reflow, bounded timers --
# 71: a real script's writes land on the scanout — the page's targets
# start EMPTY, so text pixels after `web: dom reflow` can only be the
# writes; the field's scripted value rides the value attribute through
# the same re-layout a typed value takes. 72: a setText storm hits the
# 16-mutation per-script budget — worker-side the refusal never crosses
# the wire, JS catches the named exception and the script finishes.
# 73: setTimeout arms through the app's one kernel timer, `timer.next`
# parks, EvTimer answers it, and the callback's own write paints;
# setInterval names its refusal. Each restocks QJS.BIN the way 62 does.
vgate_file script-domwrite.txt <<'EOFI'
vf mv QJSHELD.BIN QJS.BIN
exec WEB.ELF /host/DOMWRITE.HTML
EOFI

vgate_file script-dommut.txt <<'EOFI'
vf mv QJSHELD.BIN QJS.BIN
exec WEB.ELF /host/DOMMUT.HTML
EOFI

vgate_file script-domtimer.txt <<'EOFI'
vf mv QJSHELD.BIN QJS.BIN
exec WEB.ELF /host/DOMTIMER.HTML
EOFI

# --- boot 71: text + field writes reflow and paint on the scanout -----
vgate_run 71 -- \
    --screen '$RUN_DIR/screen-domwrite' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap71' \
    --snapshot-after 'web: dom reflow' \
    --script '$RUN_DIR/script-domwrite.txt' \
    --script-expect 'web: script done' --timeout 120

vgate_assert 71 serial-contains 'web: ready'
vgate_assert 71 serial-contains 'web: script hello version=4'
vgate_assert 71 serial-contains 'web: dom node.setText ok'
vgate_assert 71 serial-contains 'web: dom field.setValue ok'
vgate_assert 71 serial-contains 'web: console wrote=2'
vgate_assert 71 serial-contains 'web: dom reflow'
vgate_assert 71 serial-contains 'web: script rc=0 ops=3'
vgate_assert 71 serial-contains 'web: script done ops=3'
vgate_assert 71 serial-absent 'web: script worker gone'
vgate_assert 71 serial-absent 'dom_op_'
vgate_assert 71 serial-absent '[EXC] parking:'
vgate_assert 71 snapshot-archive 'snap71-*.raw' tools/gate/spec-support/live-web.pyar assert-71-snapshot-01

# --- boot 72: the 16-mutation budget refuses script_budget_mut ---------
vgate_run 72 -- \
    --screen '$RUN_DIR/screen-dommut' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-dommut.txt' \
    --script-expect 'web: script done' --timeout 120

vgate_assert 72 serial-contains 'web: ready'
vgate_assert 72 serial-count 'web: dom node.setText ok' 16
vgate_assert 72 serial-contains 'web: console mut=script_budget_mut'
vgate_assert 72 serial-contains 'web: console muts=done'
vgate_assert 72 serial-contains 'web: script rc=0 ops=18'
vgate_assert 72 serial-contains 'web: script done ops=18'
vgate_assert 72 serial-absent 'web: script worker gone'
vgate_assert 72 serial-absent '[EXC] parking:'

# --- boot 73: setTimeout fires through the app timer; its write paints -
vgate_run 73 -- \
    --screen '$RUN_DIR/screen-domtimer' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap73' \
    --snapshot-after 'web: dom reflow' \
    --script '$RUN_DIR/script-domtimer.txt' \
    --script-expect 'web: script done' --timeout 120

vgate_assert 73 serial-contains 'web: ready'
vgate_assert 73 serial-contains 'web: dom timer.set ok'
vgate_assert 73 serial-contains 'web: console armed=1'
vgate_assert 73 serial-contains 'web: dom timer.interval dom_op_refused'
vgate_assert 73 serial-contains 'web: console iv=dom_op_refused'
vgate_assert 73 serial-contains 'web: dom timer.next wait'
vgate_assert 73 serial-contains 'web: dom timer.next ok'
vgate_assert 73 serial-contains 'web: script fire id=1 rc=0 ops=2'
vgate_assert 73 serial-contains 'web: console cb=ran'
vgate_assert 73 serial-contains 'web: dom node.setText ok'
vgate_assert 73 serial-contains 'web: dom reflow'
vgate_assert 73 serial-contains 'web: script rc=0 ops=4'
vgate_assert 73 serial-contains 'web: script done ops=7'
vgate_assert 73 serial-absent 'web: script worker gone'
vgate_assert 73 serial-absent '[EXC] parking:'
vgate_assert 73 snapshot-archive 'snap73-*.raw' tools/gate/spec-support/live-web.pyar assert-73-snapshot-01

# --- boots 74-81 (M211d #3870): the scripted corpus, end to end --------
# The corpus rows are COMMITTED fixtures (webrender/testdata/corpus,
# staged verbatim in setup) — the acceptance verdict on whether the v3
# op set moves pages. 74-77 exercise every landed op: reads (title,
# text, attr, missing-id null, console.log), computed content written
# into an empty node and read back over the same wire, a two-field form
# fill, and a setTimeout whose parked timer.next the app timer answers.
# 78 is the refused row: query/fetch/setAttr name dom_op_refused, an
# unknown name dom_op_unknown — and the caught words are written INTO
# the page, so the refusal reaches the user as page text, not a gap.
# 79 is the oversize negative: an inline script over the per-eval source
# bound and a src= fetch over the same cap refuse before exec with the
# admission policy's own words — no worker ever spawns. 80 kills the
# worker mid-op: the script's timer.next ask parks unanswered on the
# wire, the monitor's kill lands inside the eval, and the page stays
# responsive after `web: script worker gone`. 81 is the op-storm: the
# 32-op per-script budget refuses script_budget_ops. Each restocks
# QJS.BIN the way leg 62 does.
vgate_file script-sreads.txt <<'EOFS'
vf mv QJSHELD.BIN QJS.BIN
exec WEB.ELF /host/SCRIPTED-READS.HTML
EOFS

vgate_file script-scompute.txt <<'EOFS'
vf mv QJSHELD.BIN QJS.BIN
exec WEB.ELF /host/SCRIPTED-COMPUTE.HTML
EOFS

vgate_file script-sform.txt <<'EOFS'
vf mv QJSHELD.BIN QJS.BIN
exec WEB.ELF /host/SCRIPTED-FORM.HTML
EOFS

vgate_file script-stimer.txt <<'EOFS'
vf mv QJSHELD.BIN QJS.BIN
exec WEB.ELF /host/SCRIPTED-TIMER.HTML
EOFS

vgate_file script-srefused.txt <<'EOFS'
vf mv QJSHELD.BIN QJS.BIN
exec WEB.ELF /host/SCRIPTED-REFUSED.HTML
EOFS

vgate_file script-sovr.txt <<'EOFS'
vf mv QJSHELD.BIN QJS.BIN
exec WEB.ELF /host/SCRIPTOVR.HTML
EOFS

vgate_file script-skill.txt <<'EOFS'
vf mv QJSHELD.BIN QJS.BIN
exec WEB.ELF /host/SCRIPTED-KILL.HTML
EOFS

vgate_file script-skillkill.txt <<'EOFS'
kill QJS.BIN
EOFS

vgate_file script-sstorm.txt <<'EOFS'
vf mv QJSHELD.BIN QJS.BIN
exec WEB.ELF /host/SCRIPTED-STORM.HTML
EOFS

# --- boot 74: reads row — title/text/attr/null + console.log ----------
vgate_run 74 -- \
    --screen '$RUN_DIR/screen-sreads' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-sreads.txt' \
    --script-expect 'web: script done' --timeout 120

vgate_assert 74 serial-contains 'web: ready'
vgate_assert 74 serial-contains 'web: script hello version=4'
vgate_assert 74 serial-contains 'web: dom doc.title ok'
vgate_assert 74 serial-count 'web: dom node.text ok' 2
vgate_assert 74 serial-contains 'web: dom node.attr ok'
vgate_assert 74 serial-contains 'web: console title=Scripted Reads Corpus Row'
vgate_assert 74 serial-contains 'web: console text=corpus lead paragraph'
vgate_assert 74 serial-contains 'web: console attr=pinned-7'
vgate_assert 74 serial-contains 'web: console missing=null'
vgate_assert 74 serial-contains 'web: script rc=0 ops=8'
vgate_assert 74 serial-contains 'web: script done ops=8'
vgate_assert 74 serial-absent 'web: script worker gone'
vgate_assert 74 serial-absent 'dom_op_'
vgate_assert 74 serial-absent '[EXC] parking:'

# --- boot 75: compute row — computed content written + read back ------
vgate_run 75 -- \
    --screen '$RUN_DIR/screen-scompute' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-scompute.txt' \
    --script-expect 'web: script done' --timeout 120

vgate_assert 75 serial-contains 'web: ready'
vgate_assert 75 serial-contains 'web: script hello version=4'
vgate_assert 75 serial-contains 'web: dom node.setText ok'
vgate_assert 75 serial-contains 'web: dom node.text ok'
vgate_assert 75 serial-contains 'web: console readback=fib(25)=75025'
vgate_assert 75 serial-contains 'web: dom reflow'
vgate_assert 75 serial-contains 'web: script rc=0 ops=3'
vgate_assert 75 serial-contains 'web: script done ops=3'
vgate_assert 75 serial-absent 'web: script worker gone'
vgate_assert 75 serial-absent 'dom_op_'
vgate_assert 75 serial-absent '[EXC] parking:'

# --- boot 76: form row — two field fills + a status write -------------
vgate_run 76 -- \
    --screen '$RUN_DIR/screen-sform' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-sform.txt' \
    --script-expect 'web: script done' --timeout 120

vgate_assert 76 serial-contains 'web: ready'
vgate_assert 76 serial-contains 'web: script hello version=4'
vgate_assert 76 serial-count 'web: dom field.setValue ok' 2
vgate_assert 76 serial-contains 'web: dom node.setText ok'
vgate_assert 76 serial-contains 'web: console who=page-user'
vgate_assert 76 serial-contains 'web: console status=filled'
vgate_assert 76 serial-contains 'web: dom reflow'
vgate_assert 76 serial-contains 'web: script rc=0 ops=7'
vgate_assert 76 serial-contains 'web: script done ops=7'
vgate_assert 76 serial-absent 'web: script worker gone'
vgate_assert 76 serial-absent 'dom_op_'
vgate_assert 76 serial-absent '[EXC] parking:'

# --- boot 77: timer row — the parked drain answers, the write paints --
vgate_run 77 -- \
    --screen '$RUN_DIR/screen-stimer' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-stimer.txt' \
    --script-expect 'web: script done' --timeout 120

vgate_assert 77 serial-contains 'web: ready'
vgate_assert 77 serial-contains 'web: dom timer.set ok'
vgate_assert 77 serial-contains 'web: console armed title=Scripted Timer Corpus Row'
vgate_assert 77 serial-contains 'web: dom timer.next wait'
vgate_assert 77 serial-contains 'web: dom timer.next ok'
vgate_assert 77 serial-contains 'web: script fire id=1 rc=0 ops=2'
vgate_assert 77 serial-contains 'web: console cb=fired'
vgate_assert 77 serial-contains 'web: dom node.setText ok'
vgate_assert 77 serial-contains 'web: dom reflow'
vgate_assert 77 serial-contains 'web: script rc=0 ops=3'
vgate_assert 77 serial-contains 'web: script done ops=6'
vgate_assert 77 serial-absent 'web: script worker gone'
vgate_assert 77 serial-absent '[EXC] parking:'

# --- boot 78: refused row — named refusals reach the page itself ------
vgate_run 78 -- \
    --screen '$RUN_DIR/screen-srefused' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-srefused.txt' \
    --script-expect 'web: script done' --timeout 120

vgate_assert 78 serial-contains 'web: ready'
vgate_assert 78 serial-contains 'web: dom node.query dom_op_refused'
vgate_assert 78 serial-contains 'web: dom net.fetch dom_op_refused'
vgate_assert 78 serial-contains 'web: dom node.setAttr dom_op_refused'
vgate_assert 78 serial-contains 'web: dom bogus.op dom_op_unknown'
vgate_assert 78 serial-contains 'web: dom node.setText ok'
vgate_assert 78 serial-contains 'web: dom node.text ok'
vgate_assert 78 serial-contains 'web: console page=refused:dom_op_refused,dom_op_refused,dom_op_refused,dom_op_unknown'
vgate_assert 78 serial-contains 'web: script rc=0 ops=7'
vgate_assert 78 serial-contains 'web: script done ops=7'
vgate_assert 78 serial-absent 'web: script worker gone'
vgate_assert 78 serial-absent '[EXC] parking:'

# --- boot 79: oversize negative — refused before exec, page paints ----
vgate_run 79 -- \
    --screen '$RUN_DIR/screen-sovr' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-sovr.txt' \
    --script-expect 'web: script skip http-body-limit' --timeout 120

vgate_assert 79 serial-contains 'web: ready'
vgate_assert 79 serial-contains 'web: script skip src-limit'
vgate_assert 79 serial-contains 'web: script skip http-body-limit'
vgate_assert 79 serial-absent 'web: script n='
vgate_assert 79 serial-absent 'web: script worker'
vgate_assert 79 serial-absent 'web: script done'
vgate_assert 79 serial-absent 'dom_op_'
vgate_assert 79 serial-absent '[EXC] parking:'

# --- boot 80: mid-op kill — worker dies parked, page stays live -------
vgate_run 80 -- \
    --screen '$RUN_DIR/screen-skill' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-skill.txt' \
    --script2 '$RUN_DIR/script-skillkill.txt' --script2-after 'web: dom timer.next wait' \
    --input-chords 'ctrl-l' --input-chords-after 'web: script worker gone' \
    --script-expect 'web: url-focus' --timeout 120

vgate_assert 80 serial-contains 'web: ready'
vgate_assert 80 serial-contains 'web: script hello version=4'
vgate_assert 80 serial-contains 'web: console armed=kill'
vgate_assert 80 serial-contains 'web: dom timer.set ok'
vgate_assert 80 serial-contains 'web: dom timer.next wait'
vgate_assert 80 serial-contains 'kill: QJS.BIN armed'
vgate_assert 80 serial-contains 'procs QJS.BIN exited status=137'
vgate_assert 80 serial-contains 'web: script worker gone'
vgate_assert 80 serial-contains 'web: url-focus'
vgate_assert 80 serial-absent 'web: script rc=0'
vgate_assert 80 serial-absent 'web: script done'
vgate_assert 80 serial-absent '[EXC] parking:'

# --- boot 81: storm row — the 32-op budget refuses script_budget_ops --
vgate_run 81 -- \
    --screen '$RUN_DIR/screen-sstorm' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-sstorm.txt' \
    --script-expect 'web: script done' --timeout 120

vgate_assert 81 serial-contains 'web: ready'
vgate_assert 81 serial-contains 'web: console drop'
vgate_assert 81 serial-contains 'script_budget_ops'
vgate_assert 81 serial-contains 'web: script rc=70 error=JSException'
vgate_assert 81 serial-contains 'web: script done ops=32'
vgate_assert 81 serial-absent 'web: script worker gone'
vgate_assert 81 serial-absent '[EXC] parking:'

# --- boots 82-87 (M211d #3913): bounded input listeners, end to end ----
# The worker registers ONE `input` listener on an enabled id-addressed
# text/search control and parks on `event.next`; real seat keystrokes edit
# the focused control, the browser mirrors the live value into the value
# attribute and answers the parked ask, the worker calls JS with that
# value, the callback writes the DOM, and the same reflow repaints while
# focus rides through. 82 is the committed corpus row's typed edit (live
# value, echo write, reflow, pixel growth); 83 repeats edits after
# reflows with no compensating refocus; 84 names every admission refusal
# in the page itself; 85 refuses one over-budget dispatch and then runs
# the next edit; 86 parks past the 120 s active-work deadline with only
# parent-owned idle markers and still dispatches; 87 navigates from a
# scripted page, reaps page 1's worker before the spool is reused, and
# drives the new page's own listener.
vgate_file script-input.txt <<'EOFS'
vf mv QJSHELD.BIN QJS.BIN
exec WEB.ELF /host/SCRIPTED-INPUT.HTML
EOFS

vgate_file script-input-refuse.txt <<'EOFS'
vf mv QJSHELD.BIN QJS.BIN
exec WEB.ELF /host/DOMLISTEN.HTML
EOFS

vgate_file script-input-budget.txt <<'EOFS'
vf mv QJSHELD.BIN QJS.BIN
exec WEB.ELF /host/DOMBUDGET.HTML
EOFS

vgate_file script-input-idle.txt <<'EOFS'
vf mv QJSHELD.BIN QJS.BIN
exec WEB.ELF /host/SCRIPTED-INPUT.HTML
EOFS

vgate_file script-input-idle2.txt <<'EOFS'
echo idle-crossed
EOFS

vgate_file script-input-nav.txt <<'EOFS'
vf mv QJSHELD.BIN QJS.BIN
exec WEB.ELF /host/DOMNAV1.HTML
EOFS

vgate_setup_python_archive tools/gate/spec-support/live-web.pyar setup-13

# The frame comparator every listener leg shares: count dark (ink) pixels in
# the presented page band of one 1280x720 BGRX raw and require the later
# frame to carry strictly more ink than the earlier one.
vgate_file ink.py <<'EOFP'
import glob, os, sys

def frames(tag):
    found = []
    for p in glob.glob(os.path.join(os.environ["RUN_DIR"], "snap%s-*.raw" % tag)):
        n = int(os.path.basename(p).rsplit("-", 1)[1].split(".")[0])
        found.append((n, p))
    return [p for _, p in sorted(found)]

# The page paints light text on the dark page band the presentation maps to
# the scanout (x 0..512, y 64..352). "Ink" is the bright text pixels there.
def ink(path):
    data = open(path, "rb").read()
    assert len(data) == 1280 * 720 * 4, (path, len(data))
    n = 0
    for y in range(64, 352):
        base = y * 1280
        for x in range(0, 512):
            i = (base + x) * 4
            if data[i] > 150 and data[i + 1] > 150 and data[i + 2] > 150:
                n += 1
    return n

tag = sys.argv[1]
paths = frames(tag)
assert len(paths) == 2, "want two listener frames for snap%s, got %r" % (tag, paths)
first, second = ink(paths[0]), ink(paths[1])
assert first > 20 and second > 20, "blank listener frame (ink %d -> %d)" % (first, second)
assert second > first + 8, "typed edit did not add ink (%d -> %d)" % (first, second)
print("listener leg %s: ink %d -> %d across the typed edit" % (tag, first, second))
EOFP

# --- boot 82: a real typed edit reaches the corpus row's listener -----
vgate_run 82 -- \
    --screen '$RUN_DIR/screen-input' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap82' \
    --snapshot-after 'web: console listener=ready' \
    --snapshot-after 'web: dom reflow' \
    --script '$RUN_DIR/script-input.txt' \
    --input-chords 'tab,w' --input-chords-after 'web: dom event.next wait' \
    --script-expect 'web: script input id=q rc=0 ops=3' --timeout 180

vgate_assert 82 serial-contains 'web: ready'
vgate_assert 82 serial-contains 'web: script hello version=4'
vgate_assert 82 serial-contains 'web: dom listener.add ok'
vgate_assert 82 serial-contains 'web: console listener=ready'
vgate_assert 82 serial-contains 'web: dom event.next wait'
vgate_assert 82 serial-contains 'web: dom event.next ok target=q'
vgate_assert 82 serial-exact 'web: console live=w' 1
vgate_assert 82 serial-contains 'web: console live=w'
vgate_assert 82 serial-contains 'web: dom node.setText ok'
vgate_assert 82 serial-count 'web: script input id=q rc=0 ops=3' 1
vgate_assert 82 serial-count 'web: dom reflow' 1
vgate_assert 82 serial-absent 'web: script worker gone'
vgate_assert 82 serial-absent 'dom_op_wire'
vgate_assert 82 serial-absent '[EXC] parking:'
vgate_assert 82 python-archive tools/gate/spec-support/live-web.pyar assert-82-python-01

# --- boot 83: repeated edits ride the same focus across reflows -------
vgate_run 83 -- \
    --screen '$RUN_DIR/screen-input2' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap83' \
    --snapshot-after 'web: console live=your' \
    --script '$RUN_DIR/script-input.txt' \
    --input-chords 'tab,y' --input-chords-after 'web: dom event.next wait' \
    --input-chords2 'o,u,r' --input-chords2-after 'web: script input id=q rc=0 ops=3' \
    --script-expect 'web: console live=your' --timeout 180

vgate_assert 83 serial-contains 'web: ready'
vgate_assert 83 serial-contains 'web: dom listener.add ok'
vgate_assert 83 serial-contains 'web: dom event.next ok target=q'
vgate_assert 83 serial-exact 'web: console live=y' 1
vgate_assert 83 serial-contains 'web: console live=your'
vgate_assert 83 serial-count 'web: script input id=q rc=0 ops=3' 2
vgate_assert 83 serial-count 'web: dom reflow' 2
vgate_assert 83 serial-absent 'web: script worker gone'
vgate_assert 83 serial-absent 'dom_op_wire'
vgate_assert 83 serial-absent '[EXC] parking:'
# The typed values only grow: each dispatch's current live value extends the
# previous one, and the last one is the fully typed string — repeated edits
# after the earlier reflows, with no refocus between the two bursts.
vgate_assert 83 python-archive tools/gate/spec-support/live-web.pyar assert-83-python-01
vgate_assert 83 snapshot-archive 'snap83-*.raw' tools/gate/spec-support/live-web.pyar assert-83-snapshot-01

# --- boot 84: every admission refusal is named into the page ----------
vgate_run 84 -- \
    --screen '$RUN_DIR/screen-listen' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-input-refuse.txt' \
    --input-chords 'tab,x' --input-chords-after 'web: dom event.next wait' \
    --script-expect 'web: console live=x' --timeout 180

vgate_assert 84 serial-contains 'web: ready'
vgate_assert 84 serial-contains 'web: script hello version=4'
vgate_assert 84 serial-contains 'web: console ok=ok'
vgate_assert 84 serial-count 'web: dom listener.add ok' 8
vgate_assert 84 serial-contains 'web: console dup=event_duplicate'
vgate_assert 84 serial-contains 'web: dom listener.add event_kind_click'
vgate_assert 84 serial-contains 'web: console click=event_kind_click'
vgate_assert 84 serial-contains 'web: dom listener.add event_control'
vgate_assert 84 serial-contains 'web: console control=event_control'
vgate_assert 84 serial-contains 'web: console div=event_control'
vgate_assert 84 serial-contains 'web: dom listener.add event_disabled'
vgate_assert 84 serial-contains 'web: console disabled=event_disabled'
vgate_assert 84 serial-contains 'web: dom listener.add event_target'
vgate_assert 84 serial-contains 'web: console missing=event_target'
vgate_assert 84 serial-contains 'web: dom listener.add event_budget_regs'
vgate_assert 84 serial-contains 'web: console budget=event_budget_regs'
vgate_assert 84 serial-contains 'web: console listener=ready'
vgate_assert 84 serial-contains 'web: dom event.next wait'
vgate_assert 84 serial-contains 'web: console live=x'
vgate_assert 84 serial-contains 'web: script input id=q rc=0 ops=2'
vgate_assert 84 serial-absent 'web: script worker gone'
vgate_assert 84 serial-absent '[EXC] parking:'

# --- boot 85: an over-budget dispatch refuses, the next edit runs -----
vgate_run 85 -- \
    --screen '$RUN_DIR/screen-lbudget' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-input-budget.txt' \
    --input-chords 'tab,z' --input-chords-after 'web: dom event.next wait' \
    --input-chords2 'y' --input-chords2-after 'web: script input id=q error=JSException' \
    --script-expect 'web: console live=zy' --timeout 180

vgate_assert 85 serial-contains 'web: ready'
vgate_assert 85 serial-contains 'web: dom listener.add ok'
vgate_assert 85 serial-contains 'web: console listener=ready'
vgate_assert 85 serial-contains 'web: dom event.next wait'
vgate_assert 85 serial-contains 'web: console storm30'
vgate_assert 85 serial-contains 'script_budget_ops'
vgate_assert 85 serial-contains 'web: script input id=q error=JSException'
vgate_assert 85 serial-contains 'web: script input id=q rc=0 ops=3'
vgate_assert 85 serial-contains 'web: console live=zy'
vgate_assert 85 serial-contains 'web: dom node.setText ok'
vgate_assert 85 serial-contains 'web: dom reflow'
vgate_assert 85 serial-count 'web: console live=' 1
vgate_assert 85 serial-absent 'web: script worker gone'
vgate_assert 85 serial-absent '[EXC] parking:'

# --- boot 86: parked past 120 s, the page still takes a real edit -----
# The idle markers are the parent's bounded receipts from the acknowledged
# waitParked/event.next state; the worker writes nothing while parked, so
# the reply stream cannot grow its way to a truncated prefix. The marker
# is not worker progress: the deadline exemption is the parked state.
vgate_run 86 -- \
    --screen '$RUN_DIR/screen-lidle' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap86' \
    --snapshot-after 'web: dom reflow' \
    --script '$RUN_DIR/script-input-idle.txt' \
    --script2 '$RUN_DIR/script-input-idle2.txt' --script2-after 'web: dom event.next wait' --script2-delay 125 \
    --input-chords 'tab,t' --input-chords-after 'idle-crossed' \
    --script-expect 'web: script input id=q rc=0 ops=3' --timeout 260

vgate_assert 86 serial-contains 'web: ready'
vgate_assert 86 serial-contains 'web: script hello version=4'
vgate_assert 86 serial-contains 'web: dom listener.add ok'
vgate_assert 86 serial-contains 'web: dom event.next wait'
vgate_assert 86 serial-count 'web: script idle parked' 20
vgate_assert 86 serial-contains 'idle-crossed'
vgate_assert 86 serial-contains 'web: console live=t'
vgate_assert 86 serial-contains 'web: script input id=q rc=0 ops=3'
vgate_assert 86 serial-contains 'web: dom reflow'
vgate_assert 86 serial-absent 'web: script worker gone'
vgate_assert 86 serial-absent 'dom_op_wire'
vgate_assert 86 serial-absent 'web: script spool-limit'
vgate_assert 86 serial-absent '[EXC] parking:'
vgate_assert 86 snapshot-archive 'snap86-*.raw' tools/gate/spec-support/live-web.pyar assert-86-snapshot-01

# --- boot 87: navigation reaps page 1 before the spools are reused ----
vgate_run 87 -- \
    --screen '$RUN_DIR/screen-lnav' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap87' \
    --snapshot-after 'web: console old=a' \
    --snapshot-after 'web: console fresh=b' \
    --script '$RUN_DIR/script-input-nav.txt' \
    --input-chords 'tab,a' --input-chords-after 'web: dom event.next wait' \
    --pointer-virtio '42,95,c;700,650' --pointer-virtio-after 'web: console old=a' \
    --input-chords2 'tab,b' --input-chords2-after 'web: console nav2=ready' \
    --script-expect 'web: console fresh=b' --timeout 300

vgate_assert 87 serial-contains 'web: ready'
vgate_assert 87 serial-contains 'web: console nav1=ready'
vgate_assert 87 serial-contains 'web: dom event.next wait'
vgate_assert 87 serial-contains 'web: console old=a'
vgate_assert 87 serial-contains 'web: script input id=q rc=0 ops=3'
vgate_assert 87 serial-contains 'web: script teardown page=1'
vgate_assert 87 serial-contains 'regs=1 events=0 timers=0'
vgate_assert 87 serial-contains 'web: script worker gone'
vgate_assert 87 serial-contains 'web: script page=2'
vgate_assert 87 serial-count 'web: script worker pid=' 2
vgate_assert 87 serial-contains 'web: console nav2=ready'
vgate_assert 87 serial-contains 'web: console fresh=b'
vgate_assert 87 serial-count 'web: script input id=q rc=0 ops=3' 2
vgate_assert 87 serial-absent 'web: console old=b'
vgate_assert 87 serial-absent 'web: console fresh=a'
vgate_assert 87 serial-absent 'web: script done'
vgate_assert 87 serial-absent '[EXC] parking:'
vgate_assert 87 python-archive tools/gate/spec-support/live-web.pyar assert-87-python-01
vgate_assert 87 python-archive tools/gate/spec-support/live-web.pyar assert-87-python-02
