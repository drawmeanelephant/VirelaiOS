# WEB TrueType/depth/image regressions at the frozen M93 presentation.
# Owner authorized the physical-pixel re-pin and approved all ten host-generated
# expectations. Exact RGB SHA-256 replaces impossible old near-native counts.
# Native font metrics, font-removal falsification and every behavior boot remain.
# No guest capture is a golden. Gate-only root artifacts retain guest WEB.ELF identity.
# Prerequisite: bash tools/go/build-web.sh browser WEB --gate
#
# M99m (#2190): the share now also stages FONTS.TXT, CHROME.TTF and the two
# coverage faces, so runs enter the M99l manifest path. Runs 03/04 are the
# coverage boots — they must precede 05, whose `vf rm` deletions persist on
# the share for the rest of the gate.
# M99o (#2192): INTERBI.TTF stages beside the other faces, the manifest pins
# faces=9, and run 03's COVER.HTML carries a font-weight:700;font-style:italic
# line so the gate watches it resolve to the dedicated face (bi-resolve).
# M178a (#3144): NOTOHEB.TTF joins the manifest (faces=11) and run 10 proves
# the bidi path on hardware. Runs 04/05 delete fonts through vf rm, so run 10
# restores what it needs by vf clone of the BAK-* copies staged at setup.
# M186b (#3179): NOTOARAB.TTF joins the manifest (faces=11); run 10 also
# proves the presentation-form shaper — shaped Arabic must paint the same
# pixels as the literal FExx code points it shapes to.

vgate_name live-web-ttf "WEB: native font metrics and exact M93 typography/table/image/fallback presentation"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script-oliver.txt <<'EOF'
exec WEB.ELF /host/OLIVER.HTML
EOF
vgate_file script-depth.txt <<'EOF'
exec WEB.ELF /host/DEPTH.HTML
EOF
vgate_file script-cover.txt <<'EOF'
exec WEB.ELF /host/COVER.HTML
EOF
vgate_file script-cover-noface.txt <<'EOF'
vf rm NOTOSERF.TTF
vf rm NOTOCJK.TTF
vf ls
exec WEB.ELF /host/COVER.HTML
EOF
vgate_file script-nofont.txt <<'EOF'
vf rm INTER.TTF
vf rm INTERB.TTF
vf rm INTERI.TTF
vf rm INTERBI.TTF
vf rm FIRACODE.TTF
vf rm CHROME.TTF
vf rm FONTS.TXT
vf ls
exec WEB.ELF /host/OLIVER.HTML
EOF
vgate_file script-lists.txt <<'EOF'
exec WEB.ELF /host/LISTS.HTML
EOF
vgate_file script-png.txt <<'EOF'
exec WEB.ELF /host/PNG.HTML
EOF

vgate_setup_python_archive tools/gate/spec-support/live-web-ttf.pyar setup-01

# 01: real faces. The metric markers remain native CSS/legacy font facts;
# the exact presentation hash proves actual text, not a chrome rectangle.
vgate_run 01 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-01' \
    --script '$RUN_DIR/script-oliver.txt' \
    --snapshot-after 'web: ready' \
    --script-expect 'web: ready' --timeout 120

vgate_assert 01 serial-contains 'web: open id='
vgate_assert 01 serial-contains 'web: parse nodes='
vgate_assert 01 serial-contains 'web: layout blocks='
vgate_assert 01 serial-contains 'web: url /host/OLIVER.HTML'
vgate_assert 01 serial-contains 'web: paint items='
vgate_assert 01 serial-contains 'web: settled'
vgate_assert 01 serial-contains 'web: repaint items='
vgate_assert 01 serial-contains 'web: ready'
vgate_assert 01 serial-contains 'web: budget startup-ms='
vgate_assert 01 serial-absent 'web: budget over'
vgate_assert 01 serial-absent 'web: error'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-contains 'tls: roots virelai-gate-roots-2026-09-14'
vgate_assert 01 serial-contains 'web: fonts truetype(inter+firacode) ui=truetype mono=truetype'
vgate_assert 01 serial-absent 'web: fonts bitmap8x8'
vgate_assert 01 serial-contains 'web: text face=truetype(inter+firacode) proportional=yes'
vgate_assert 01 serial-contains ' body-lineh=18'
vgate_assert 01 serial-contains ' h1-lineh=33'
vgate_assert 01 serial-contains ' mono-lineh=17'
vgate_assert 01 serial-contains ' adv-i=3'
vgate_assert 01 serial-contains ' adv-W=13'
vgate_assert 01 serial-contains ' adv-space=4'
vgate_assert 01 serial-contains ' bold-face=yes'
vgate_assert 01 serial-contains ' bold-heavier=yes'
vgate_assert 01 serial-contains ' italic-face=yes'
vgate_assert 01 serial-contains ' bi-face=yes'
vgate_assert 01 serial-contains ' bi-resolve=bolditalic'
vgate_assert 01 serial-absent 'proportional=no'
vgate_assert 01 serial-absent 'adv-i=8'
vgate_assert 01 snapshot-archive 'snap-01-*.raw' tools/gate/spec-support/live-web-ttf.pyar assert-01-snapshot-01

# 02: Regular/Bold text, table, decoded QOI quadrants, and link.
vgate_run 02 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-02' --script '$RUN_DIR/script-depth.txt' \
    --snapshot-after 'web: ready' \
    --script-expect 'web: ready' --timeout 120

vgate_assert 02 serial-absent 'web: budget over'
vgate_assert 02 serial-contains 'web: url /host/DEPTH.HTML'
vgate_assert 02 serial-contains 'web: parse nodes='
vgate_assert 02 serial-contains 'web: layout blocks='
vgate_assert 02 serial-contains 'web: settled'
vgate_assert 02 serial-contains 'web: repaint items='
vgate_assert 02 serial-contains 'web: ready'
vgate_assert 02 serial-contains 'web: fonts truetype(inter+firacode)'
vgate_assert 02 serial-contains ' bold-face=yes'
vgate_assert 02 serial-contains ' bold-heavier=yes'
vgate_assert 02 serial-absent 'web: error'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 snapshot-archive 'snap-02-*.raw' tools/gate/spec-support/live-web-ttf.pyar assert-02-snapshot-01

# 03: M99m coverage faces, and M99o's bold-italic. The manifest is honored
# (faces=11), the CJK line reaches NOTOCJK, the serif-only runes in the
# font-family:serif block reach NOTOSERF through the ui cascade, and the
# font-weight:700;font-style:italic line resolves the dedicated face — the
# engine's own bi-resolve marker says so. No rune exhausts its chain, so
# `fonts: notdef` never speaks, and the page paints real ink (the probe
# counts non-background pixels in the page viewport; .notdef cannot satisfy
# the no-notdef marker).
vgate_run 03 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-03' --script '$RUN_DIR/script-cover.txt' \
    --snapshot-after 'web: ready' \
    --script-expect 'web: ready' --timeout 120

vgate_assert 03 serial-absent 'web: budget over'
vgate_assert 03 serial-contains 'web: url /host/COVER.HTML'
vgate_assert 03 serial-contains 'web: parse nodes='
vgate_assert 03 serial-contains 'web: layout blocks='
vgate_assert 03 serial-contains 'web: settled'
vgate_assert 03 serial-contains 'web: repaint items='
vgate_assert 03 serial-contains 'web: ready'
vgate_assert 03 serial-contains 'fonts: manifest=ok faces=11'
# M99z (#2194): the probe's serif fields pin the M99p end-to-end — the serif
# role is loaded (serif=truetype), the face resolved (serif-face=yes), and a
# {serif} style resolves by name to the serif face, not Inter
# (serif-resolve=serif). COVER.HTML's `font-family:serif` block and its CJK
# line are the in-page half of that evidence; `fonts: notdef` staying silent
# is what proves neither rune set painted tofu.
vgate_assert 03 serial-contains 'web: fonts truetype(inter+firacode) ui=truetype mono=truetype serif=truetype'
vgate_assert 03 serial-contains ' serif-face=yes'
vgate_assert 03 serial-contains ' serif-resolve=serif'
vgate_assert 03 serial-contains ' bi-face=yes'
vgate_assert 03 serial-contains ' bi-resolve=bolditalic'
vgate_assert 03 serial-absent 'fonts: notdef='
vgate_assert 03 serial-absent 'web: error'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 python-archive tools/gate/spec-support/live-web-ttf.pyar assert-03-python-01

# 04: fail-first mirror. The coverage faces are deleted through the real host
# file channel and the same page re-run: every CJK and serif-only rune
# exhausts its chain, so `fonts: notdef` counts them and the painted band
# differs from run 03's (tofu is not the real glyphs).
vgate_run 04 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-04' --script '$RUN_DIR/script-cover-noface.txt' \
    --snapshot-after 'web: ready' \
    --script-expect 'web: ready' --timeout 120

vgate_assert 04 serial-absent 'web: budget over'
vgate_assert 04 serial-contains 'web: url /host/COVER.HTML'
vgate_assert 04 serial-contains 'fonts: manifest=ok faces=11'
vgate_assert 04 serial-contains 'fonts: notdef='
vgate_assert 04 serial-contains 'web: ready'
vgate_assert 04 serial-absent 'web: error'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 python-archive tools/gate/spec-support/live-web-ttf.pyar assert-04-python-01

# 05: remove every face through the actual host file channel. Distinct grid
# hash is the falsification: a grid cannot pass the real-face expectation.
vgate_run 05 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-05' --script '$RUN_DIR/script-nofont.txt' \
    --snapshot-after 'web: ready' \
    --script-expect 'web: ready' --timeout 120

vgate_assert 05 serial-absent 'web: budget over'
vgate_assert 05 serial-contains 'web: fonts bitmap8x8 ui=missing mono=missing serif=missing'
vgate_assert 05 serial-contains 'web: text face=bitmap8x8 proportional=no'
vgate_assert 05 serial-contains ' bold-face=no'
vgate_assert 05 serial-contains ' italic-face=no'
vgate_assert 05 serial-contains ' bi-face=no'
vgate_assert 05 serial-contains ' bi-resolve=none'
vgate_assert 05 serial-contains ' serif-face=no'
vgate_assert 05 serial-contains ' serif-resolve=none'
vgate_assert 05 serial-contains ' adv-i=8'
vgate_assert 05 serial-contains ' adv-W=8'
vgate_assert 05 serial-contains ' h1-lineh=18'
vgate_assert 05 serial-absent 'proportional=yes'
vgate_assert 05 serial-contains 'web: parse nodes='
vgate_assert 05 serial-contains 'web: settled'
vgate_assert 05 serial-contains 'web: repaint items='
vgate_assert 05 serial-contains 'web: ready'
vgate_assert 05 serial-absent 'web: error'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 snapshot-archive 'snap-05-*.raw' tools/gate/spec-support/live-web-ttf.pyar assert-05-snapshot-01

# 06: definition-list indentation and visible missing-image alt box.
vgate_run 06 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-06' --script '$RUN_DIR/script-lists.txt' \
    --snapshot-after 'web: ready' \
    --script-expect 'web: ready' --timeout 120

vgate_assert 06 serial-absent 'web: budget over'
vgate_assert 06 serial-contains 'web: url /host/LISTS.HTML'
vgate_assert 06 serial-contains 'web: parse nodes='
vgate_assert 06 serial-contains 'web: layout blocks='
vgate_assert 06 serial-contains 'web: settled'
vgate_assert 06 serial-absent 'web: error'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 snapshot-archive 'snap-06-0.raw' tools/gate/spec-support/live-web-ttf.pyar assert-06-snapshot-01

# 07: real guest PNG decode; no face is needed. A placeholder cannot satisfy
# the exact host swatch hash or its four unique decoded colors.
vgate_run 07 -- \
    --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-07' --script '$RUN_DIR/script-png.txt' \
    --snapshot-after 'web: ready' \
    --script-expect 'web: ready' --timeout 120

vgate_assert 07 serial-contains 'web: url /host/PNG.HTML'
vgate_assert 07 serial-contains 'web: parse nodes='
vgate_assert 07 serial-contains 'web: layout blocks='
vgate_assert 07 serial-contains 'web: paint items='
vgate_assert 07 serial-contains 'web: repaint items='
vgate_assert 07 serial-contains 'web: ready'
vgate_assert 07 serial-absent 'web: error'
vgate_assert 07 serial-absent 'web: budget over'
vgate_assert 07 serial-absent '[EXC] parking:'
vgate_assert 07 snapshot-archive 'snap-07-*.raw' tools/gate/spec-support/live-web-ttf.pyar assert-07-snapshot-01

# --- M123b (#2576) run 08: the blank viewport's shared empty state ---------
# `exec WEB.ELF` with NO target paints the start surface — since M123b that
# is the shared widgets.EmptyState plate through the fill-only virender
# (icon, headline, chord hints), not a fetched page, so `web: empty start`
# prints and the settle arc still lands (`repaint items=0` is the honest
# count for a surface that owns no layout). Unlike a fetched page, the start
# surface intentionally skips the post-composite settle sleeps, so `ready`
# is not a scanout-safe capture beat. The harmless c/k/d cache/history key
# sequence below supplies input-driven repaints after ready; the scanout is
# requested on the middle marker, after the first forced repaint, while the
# final marker keeps the VM up until the framebuffer stream finishes.
vgate_file script-empty.txt <<'EOS'
exec WEB.ELF
EOS

vgate_run 08 -- \
    --screen '$RUN_DIR/screen-08' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-08' \
    --script '$RUN_DIR/script-empty.txt' \
    --input-chords 'c,k,d' \
    --input-chords-after 'web: ready' \
    --snapshot-after 'web: cleared cache' \
    --script-expect 'web: cleared history-entry' --timeout 120

vgate_assert 08 serial-contains 'exec: loaded WEB.ELF'
vgate_assert 08 serial-contains 'web: open id='
vgate_assert 08 serial-contains 'web: empty start'
vgate_assert 08 serial-contains 'web: settled'
vgate_assert 08 serial-contains 'web: repaint items=0'
vgate_assert 08 serial-contains 'web: ready'
vgate_assert 08 serial-contains 'web: cleared cookies'
vgate_assert 08 serial-contains 'web: cleared cache'
vgate_assert 08 serial-contains 'web: cleared history-entry'
vgate_assert 08 serial-contains 'web: budget startup-ms='
vgate_assert 08 serial-absent 'web: error'
vgate_assert 08 serial-absent 'web: budget over'
vgate_assert 08 serial-absent '[EXC] parking:'

# The scanout (1280x720 BGRX): the 512x384 raw-shim window at (40,28) puts
# the presented viewport at x=40..552, y=92..380 — the empty-state plate is
# the Surface fill (34,45,53) covering it minus a 24px inset margin, with
# centred text rows inside (anything non-Surface/Border in the middle band).
vgate_assert 08 snapshot-archive 'snap-08-*.raw' tools/gate/spec-support/live-web-ttf.pyar assert-08-snapshot-01

# --- M123d (#2578) run 09: load failure -> shared error banner ------------
# WEB pointed at a file that does not exist lands on the error page AND the
# in-app banner: `web: banner load failed: file` is the raise marker the
# app prints when the strip stands. Escape dismisses it — `web: banner act
# dismiss` is the resolution. A permanent kind ("file") carries no Retry.
vgate_file script-banner.txt <<'EOS'
exec WEB.ELF /host/NOFILE.TXT
EOS

vgate_run 09 -- \
    --screen '$RUN_DIR/screen-09' --via-virtio \
    --script '$RUN_DIR/script-banner.txt' \
    --input-chords 'escape' \
    --input-chords-after 'web: banner load failed: file' \
    --script-expect 'web: banner act dismiss' --timeout 120

vgate_assert 09 serial-contains 'exec: loaded WEB.ELF'
vgate_assert 09 serial-contains 'web: error file'
vgate_assert 09 serial-contains 'web: banner load failed: file'
vgate_assert 09 serial-contains 'web: banner act dismiss'
vgate_assert 09 serial-absent 'web: banner act retry'
vgate_assert 09 serial-absent '[EXC] parking:'

# --- M178a (#3144) run 10: Hebrew + bidi after the deletion runs ----------
# The share is fontless after runs 04/05, so the script vf-clones the BAK-*
# copies back into place first: the manifest plus just the faces the page
# needs (INTER for Latin, NOTOHEB for Hebrew). `fonts: manifest=ok faces=11`
# counts manifest ROWS not loads — the four absent faces simply stay
# unloaded. `fonts: notdef` staying silent proves every painted rune —
# Hebrew included — resolved to real coverage. The python probe pins visual
# order with filtered-output measurements: continuous alef-template positions,
# a correlated mirrored bracket shape, and Arabic reversed-column-mass
# correlation rather than nearest-neighbor pixel masks.
vgate_file script-bidi.txt <<'EOS'
vf clone BAK-FONTS.TXT FONTS.TXT
vf clone BAK-INTER.TTF INTER.TTF
vf rm NOTOHEB.TTF
vf clone BAK-NOTOHEB.TTF NOTOHEB.TTF
vf rm NOTOARAB.TTF
vf clone BAK-NOTOARAB.TTF NOTOARAB.TTF
exec WEB.ELF /host/BIDI.HTML
EOS

vgate_run 10 -- \
    --screen '$RUN_DIR/screen-10' --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-10' --script '$RUN_DIR/script-bidi.txt' \
    --snapshot-after 'web: ready' \
    --script-expect 'web: ready' --timeout 120

vgate_assert 10 serial-absent 'web: budget over'
vgate_assert 10 serial-contains 'web: url /host/BIDI.HTML'
vgate_assert 10 serial-contains 'fonts: manifest=ok faces=11'
vgate_assert 10 serial-contains 'web: fonts truetype(inter) ui=truetype mono=missing serif=missing'
vgate_assert 10 serial-contains 'web: text face=truetype(inter) proportional=yes'
vgate_assert 10 serial-absent 'fonts: notdef='
vgate_assert 10 serial-contains 'web: ready'
vgate_assert 10 serial-absent 'web: error'
vgate_assert 10 serial-absent '[EXC] parking:'
vgate_assert 10 python-archive tools/gate/spec-support/live-web-ttf.pyar assert-10-python-01
