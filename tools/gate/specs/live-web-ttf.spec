# live-web-ttf.spec — WEB TrueType/depth/image regressions at the frozen M93 presentation.
# Exact RGB SHA-256 is the golden mechanism; no guest capture is a golden, and behavior boots remain.
# The font manifest/coverage faces are part of the fixture. Coverage runs 03/04 must precede run 05
# because run 05's `vf rm` deletions persist on the share.
# Later bold/italic, Hebrew bidi, and Arabic shaping legs restore deleted faces from the BAK copies;
# shaped Arabic must paint the same pixels as the literal presentation-form code points.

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

# 01: real faces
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

# 02: Regular/Bold text, table, decoded QOI quadrants, and link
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

# 03: coverage faces and bold-italic
# No rune exhausts its chain, so `fonts: notdef` never speaks, and the page paints real ink (the
# probe counts non-background pixels in the page viewport; .notdef cannot satisfy the no-notdef
# marker).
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

vgate_assert 03 serial-contains 'web: fonts truetype(inter+firacode) ui=truetype mono=truetype serif=truetype'
vgate_assert 03 serial-contains ' serif-face=yes'
vgate_assert 03 serial-contains ' serif-resolve=serif'
vgate_assert 03 serial-contains ' bi-face=yes'
vgate_assert 03 serial-contains ' bi-resolve=bolditalic'
vgate_assert 03 serial-absent 'fonts: notdef='
vgate_assert 03 serial-absent 'web: error'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 python-archive tools/gate/spec-support/live-web-ttf.pyar assert-03-python-01

# 04: fail-first mirror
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

# 05: remove every face through the actual host file channel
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

# 06: definition-list indentation and visible missing-image alt box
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

# 07: real guest PNG decode; no face is needed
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

# run 08: the blank viewport's shared empty state
# The start surface skips post-composite settle sleeps, so `ready` is not scanout-safe. The c/k/d
# keys force repaints; request scanout on the middle marker and use the final marker to keep the
# VM up until the framebuffer stream finishes.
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

vgate_assert 08 snapshot-archive 'snap-08-*.raw' tools/gate/spec-support/live-web-ttf.pyar assert-08-snapshot-01

# run 09: load failure -> shared error banner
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

# run 10: Hebrew + bidi after the deletion runs
# The python probe pins visual order with filtered-output measurements: continuous alef-template
# positions, a correlated mirrored bracket shape, and Arabic reversed-column-mass correlation
# rather than nearest-neighbor pixel masks.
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
