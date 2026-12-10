# go-reader.spec -- M143a (issue #2792) + M143b (issue #2793) + M153c
# (issue #2923) + M153d (issue #2924) class-B gate:
# GOREADER.ELF, the Document mime's registered handler, opens a corpus-
# authored PDF on VZ, and the three open chains that route documents to it
# and images to GOVIEW all land end to end.
#
# Run 01 is the product journey on a bare boot (no seat: the app's declared
# window blits 1:1 at (40,24), the kernel's 16px title band covers canvas
# rows 0..15, and the --cvc-snap scanout probes the hit band's blended
# pixels):
#   pagedown   -> the scroll-and-flip rule turns to page 2 (`page 2/3`)
#   =          -> one zoom-table step to 150% (`zoom z=150%`)
#   ctrl-f P A G E return return escape n N -> the shared appkit find
#     overlay (M191c): 'PAGE' hits on pages 1 and 3 cycle
#     (`find 'PAGE' hit=1/2 page=1`, `hit=2/2 page=3`), Escape closes the
#     bar, and n/N repeat the search out of it
#   ctrl-f backspace x4 Z O O return escape -> the bar reopens with the
#     surviving pattern, the backspaces clear it, and 'ZOO' lands on the
#     page-2 `ZOOKEEPER` hit (`find 'ZOO' hit=1/1 page=2`); Escape closes
#     the bar so copy/night reach the app, and the snapshot probe counts
#     the accent band. A pointer drag then selects exactly ZOOKEEPER, `c`
#     copies it into the kernel clipboard (`clip` prints the live bytes),
#     and `d` turns on display-only night mode, proven by the second
#     snapshot's inverted page-crop luminance.
#
# Run 02 is the refusal leg plus the M164a (#2988) DCT leg: STROKE.PDF
# is the M89 corpus's pinned unsupported-stroke negative; the engine's
# UnsupportedStroke must reach the console AND the window (Danger-ink
# probe on snap-02-0, fired by the rx- marker 15 s after the refusal —
# the run's original capture timing). 'q' then ends that lifetime and
# script3 execs GOREADER on DCT.PDF — the committed one-page fixture
# (user/go/goreader/testdata/dct.pdf, 1,184 B, license in the directory's
# SOURCES.txt) carrying one 32x32 baseline-JPEG DCTDecode image placed
# 1:1 at page pixels (48,32)-(80,64). 'c' names the image-only copy
# state, then 'b' produces the post-repaint
# bookmark marker that fires snap-02-1 (the prefix matches on/off so the
# persisted pos row's restored bookmark cannot flip the trigger across
# K iterations), and the python block compares the 128x96 page crop at
# scanout (356,40) — window (40,24) + centered page (316,16) — with the
# cgrender outside reference inside the spec's existing tolerance.
#
# Run 04 (M153c) is the v2 leg: one boot execs GOREADER on PAGES.PDF, 'end'
# lands page 3 (absolute — immune to a carried-over position row), 'b'
# bookmarks it, 's'+return saves a byte copy through the picker (the app's
# seeded PAGES-COPY.PDF name), and 'q' quits, which flush-writes
# /host/GOREADER.POS. script2 re-execs the same document: the row's
# page/zoom/bookmarks restore and the 'goreader: pos page=3 bm=3' marker is
# the reopen's proof. The python assert compares the copy's SHA-256 to the
# source's AND removes both GOREADER.POS and the copy, because the armed
# share persists across the vgate_repeat boots — position memory must not
# bleed into the next iteration's run 01.
#
# Run 03 (M143b) is the K=3 acceptance journey: one boot walks all three
# open chains, and vgate_repeat 3 replays the whole spec so every leg is
# green three times.
#   1. WEB file-loads RDLPAGE.HTML, a pointer click on its .pdf link stages
#      the download (mime Document now downloads, never navigates), and the
#      completion plate's 'o' --input-key dispatches mime.Open ->
#      GOREADER.ELF, which renders page 1.
#   2. script2 execs GOFILES.ELF on /host/RD (DOC.PDF + PIC.SVG, sorted
#      DOC.PDF first); the --input-chords Return opens it -> GOREADER.ELF
#      renders page 1.
#   3. script3 execs GOFILES.ELF on /host/RDS (identical rows); the
#      --input-string 'j\n' moves the cursor to PIC.SVG and opens it ->
#      GOVIEW.ELF decodes the SVG.
#
# Focus choreography (the launch-then-focus handoff this spec relies on):
# every injection lands on whichever window opened LAST, and each script
# phase is anchored so the previous chain member's window already exists.
# script2 waits on leg 1's `goreader: ready`; script3 waits on leg 2's
# `goreader: loaded DOC.PDF` -- GOREADER#2's window is already open when
# GOFILES-B execs, so GOFILES-B's window takes focus and the typed Enter
# hits its listing, not the reader.
#
# Run 05 (M153d) closes the M153 loop: the file the OS writes is a file
# the OS and the host both read. One boot on a RUN-SCOPED share
# (--cvc-file: run 04 deletes the armed share's GOREADER.POS every
# iteration, so this leg cannot live there):
#   phase 1: GOEDIT opens the staged ACCSEED.TXT, the M153b picker lands
#     a .pdf name -> `edit: export pdf /host/EXPORT.PDF pages=3`, then
#     `dui close 2` ends the author side.
#   phase 2: GOREADER opens EXPORT.PDF. The run's single --input-chords
#     burst belongs to the picker (only it can spell ctrl-shift-s), so
#     page 2 is reached through the app's own position memory: the share
#     seeds a GOREADER.POS row keyed to the export's (path,size,sha8) —
#     computed host-side through the same virelai/pdfwrite, whose only
#     nondeterminism is the tail CreationDate, outside the 4096-byte
#     head the row hashes. `pos page=2` is the landing; 'b'+'q' over
#     --input-string are the bookmark and the pos-writing close; the
#     `bookmark on page=2` anchors the scanout probe — post-repaint,
#     the window idles until 'q' lands, so the composite is settled.
#   phase 3: the reopen — `pos page=2 z=100 bm=2` proves the page and
#     the bookmark both survived the close.
# Host side, the built cgrender (ADR 0040 outside reference) renders
# EXPORT.PDF page 2 at 96 dpi and the python block compares it with the
# scanout crop inside the live-web-57 tolerance, verifies the PDF's
# structure, then restores the seeded row so the next iteration
# replays identically.
#
# HOST PREREQUISITES (fail the gate honestly when missing):
#   bash tools/go/build-gotabwm.sh              ->  .build/go/GOTABWM.ELF
#   bash tools/go/build-goreader.sh             ->  .build/go/GOREADER.ELF
#   bash tools/go/build-goedit.sh               ->  .build/go/GOEDIT.ELF
#   bash tools/go/build-files.sh                ->  .build/go/GOFILES.ELF
#   bash tools/go/build-goview.sh               ->  .build/go/GOVIEW.ELF
#   bash tools/go/build-web.sh browser WEB --gate -> .build/go/WEB-GATE.ELF
#
# exec-order: assert-proven -- runs 01/02 end on an rx- marker only the
# scripts print; run 03's three script phases are spent exec-ing the chain,
# so its terminal marker is the leg-3 app's own `gview: ready` (printed
# after the decoded frame paints) and every leg's decision/outcome/child
# marker set is asserted. A program that never ran cannot pass.

vgate_name go-reader "M143a (#2792) + M143b (#2793) + #3996: GOREADER opens a corpus PDF - nav, zoom, find, selectable/copyable text, night mode, named refusals; K=3 open chains"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 3 BOOTS

vgate_file script.txt <<'EOF'
exec -u0 GOREADER.ELF /host/READER/PAGES.PDF
EOF

vgate_file script2.txt <<'EOF'
clip
echo rx-reader-journey-ok
EOF

vgate_file script-r.txt <<'EOF'
exec GOREADER.ELF /host/READER/STROKE.PDF
EOF

vgate_setup_python_archive tools/gate/spec-support/go-reader.pyar setup-01

# --- run 01: the journey ---------------------------------------------------
vgate_run 01 -- \
    --screen '$RUN_DIR/screen-01' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-01' \
    --script '$RUN_DIR/script.txt' \
    --input-chords 'pagedown,=,ctrl-f,P,A,G,E,return,return,escape,n,N,ctrl-f,backspace,backspace,backspace,backspace,Z,O,O,return,escape' \
    --input-chords-after 'goreader: ready' \
    --pointer-virtio '378,60,d;410,60;452,60;490,60,u' \
    --pointer-virtio-after "goreader: find 'ZOO' hit=1/1 page=2" \
    --input-chords2 'c,d' --input-chords2-after 'goreader: select n=9' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'goreader: night on' \
    --snapshot-after "goreader: find 'ZOO' hit=1/1 page=2" \
    --snapshot-after 'goreader: night on' \
    --script-expect 'rx-reader-journey-ok' --timeout 240

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'exec: loaded GOREADER.ELF'
vgate_assert 01 serial-contains 'goreader: open id='
vgate_assert 01 serial-contains 'goreader: not-tab-aware'
vgate_assert 01 serial-contains 'goreader: loaded PAGES.PDF pages=3 128x96'
vgate_assert 01 serial-contains 'goreader: present'
vgate_assert 01 serial-contains 'goreader: ready'
# pagedown turned the page model, = stepped the zoom, the find hit landed.
vgate_assert 01 serial-contains 'goreader: page 2/3'
vgate_assert 01 serial-contains 'goreader: zoom z=150%'
# The M191c shared overlay: ctrl-f docks the appkit bar, two Returns cycle
# the two-page 'PAGE' hit set, Escape closes, n/N repeat the search out of
# the bar, and the reopened bar takes backspaces + a fresh pattern.
vgate_assert 01 serial-contains 'goreader: find bar'
vgate_assert 01 serial-contains "goreader: find 'PAGE' hit=1/2 page=1"
vgate_assert 01 serial-contains "goreader: find 'PAGE' hit=2/2 page=3"
vgate_assert 01 serial-contains "goreader: find 'ZOO' hit=1/1 page=2"
vgate_assert 01 serial-contains 'goreader: select n=9'
vgate_assert 01 serial-contains 'goreader: copy text/plain n=9'
vgate_assert 01 serial-contains 'clip: ZOOKEEPER'
vgate_assert 01 serial-contains 'goreader: night on'
vgate_assert 01 serial-contains 'rx-reader-journey-ok'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'

# The find hit is on screen: the accent band blends onto the ZOOKEEPER
# glyphs. Page 2 at 150% displays 192x144; centered in the 760px canvas it
# starts at canvas x=(760-192)/2=284, y=16. The band in page pixels is
# ~(37,8)-(109,18) -> displayed (55,12)-(164,27) -> canvas (339,28)-(448,43)
# -> scanout (+40,+24): x 379..488, y 52..67. The probe counts the blended
# accent over the white page (147,186,250) inside that box, tolerantly.
vgate_assert 01 snapshot-archive 'snap-01-0.raw' tools/gate/spec-support/go-reader.pyar assert-01-snapshot-01

# Night mode's visual evidence is the same page crop getting darker while
# the rest of the app's chrome stays outside the crop. snap-01-0 is the
# day-mode find frame and snap-01-1 is the display-copy inversion; compare
# mean luminance over the page interior rather than trusting a marker.
vgate_assert 01 python-archive tools/gate/spec-support/go-reader.pyar assert-01-python-01

# --- run 02: the DCT page, then the named refusal ----------------------------
vgate_file script-dct.txt <<'EOF'
exec GOREADER.ELF /host/READER/DCT.PDF
EOF

vgate_file script2-rx.txt <<'EOF'
echo rx-reader-refuse-ok
EOF

# Snapshots fire in registration order with the proven capture timing:
# the refusal window opens first, script2 echoes the rx- marker 15 s
# after the refusal lands — settling the composite for snap-02-0 — and
# 'q' after it ends that lifetime. script3 re-execs on DCT.PDF once the
# quit marker lands (late-boot composites are warm here, where the
# bookmark marker's post-repaint capture is reliable — on or off, the
# prefix is iteration-stable against the persisted pos row), producing
# snap-02-1 and the run's terminal marker.
vgate_run 02 -- \
    --screen '$RUN_DIR/screen-02' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-02' \
    --script '$RUN_DIR/script-r.txt' \
    --script2 '$RUN_DIR/script2-rx.txt' \
    --script2-after 'goreader: refuse UnsupportedStroke' \
    --script2-delay 15 \
    --snapshot-after 'rx-reader-refuse-ok' \
    --input-chords 'q' --input-chords-after 'rx-reader-refuse-ok' \
    --script3 '$RUN_DIR/script-dct.txt' \
    --script3-after 'goreader: quit' \
    --input-string 'cb' --input-string-after 'goreader: loaded DCT.PDF' \
    --snapshot-after 'goreader: bookmark ' \
    --script-expect 'goreader: bookmark ' --timeout 240

vgate_assert 02 serial-contains 'exec: loaded GOREADER.ELF'
vgate_assert 02 serial-contains 'goreader: refuse UnsupportedStroke'
vgate_assert 02 serial-absent 'goreader: loaded STROKE.PDF'
vgate_assert 02 serial-contains 'goreader: present'
vgate_assert 02 serial-contains 'rx-reader-refuse-ok'
vgate_assert 02 serial-contains 'goreader: quit'
vgate_assert 02 serial-contains 'goreader: loaded DCT.PDF pages=1 128x96'
vgate_assert 02 serial-contains 'goreader: copy image-only'
vgate_assert 02 serial-contains 'goreader: bookmark '
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'

# The refusal names itself in the window: "REFUSED: UNSUPPORTEDSTROKE" is
# drawn at 2x in theme.Danger (0xef4444) centered in the canvas. The probe
# counts Danger-ink pixels inside the window (canvas 40..760 x, 24..584 y).
vgate_assert 02 snapshot-archive 'snap-02-0.raw' tools/gate/spec-support/go-reader.pyar assert-02-snapshot-01

# The DCT leg's evidence: the committed fixture's page raster on the
# scanout matches the A2 outside reference. The 128x96 page centers at
# canvas (316,16) -> scanout (356,40); cgrender draws the same page at
# 96 dpi and the crop compares inside the spec's existing live-web-57
# bounds. Grayscale baseline JPEG at 1:1 has no chroma upsampling or
# scale slack — only IDCT rounding, far inside the tolerance.
vgate_assert 02 python-archive tools/gate/spec-support/go-reader.pyar assert-02-python-01

# --- run 03 (M143b #2793): the K=3 open-chain journey ------------------------
# One boot per iteration walks all three open chains. The armed share is
# shared across iterations, so iteration n's download rewrites
# WEB-DL-RDRPDF.PDF through the same staged `~` -> rename path and adds a
# ledger row; the asserts below pin markers, not the row count.

vgate_file script-chain.txt <<'EOF'
settings set font_size medium
exec WEB.ELF /host/RDLPAGE.HTML
EOF

vgate_file script-chain-rd.txt <<'EOF'
exec GOFILES.ELF /host/RD
EOF

vgate_file script-chain-rds.txt <<'EOF'
exec GOFILES.ELF /host/RDS
EOF

vgate_setup_python_archive tools/gate/spec-support/go-reader.pyar setup-02

# Leg 1 (WEB -> download -> plate 'o' -> GOREADER): pointer click after
# `web: ready` hits the link; `--input-key 31` is the plate's 'o' (keyDown
# over the cv-input queue, the live-web boot-46 delivery). Leg 2: script2
# execs GOFILES on RD once leg 1's reader is fully up (`goreader: ready` —
# its first occurrence is leg 1's); the chords Return opens DOC.PDF. Leg 3:
# script3 execs GOFILES on RDS only after `goreader: loaded DOC.PDF` —
# GOREADER#2's window is already open, so GOFILES-B's window takes focus
# and --input-string 'j\n' selects PIC.SVG (sorted second) into GOVIEW.
# The run's terminal marker is leg 3's own `gview: ready`.
vgate_run 03 -- \
    --screen '$RUN_DIR/screen-03' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-03' \
    --script '$RUN_DIR/script-chain.txt' \
    --pointer-virtio '42,95,c' --pointer-virtio-after 'web: ready' \
    --input-key 31 --input-key-after 'web: download done ' \
    --script2 '$RUN_DIR/script-chain-rd.txt' \
    --script2-after 'goreader: ready' \
    --input-chords 'return' \
    --input-chords-after 'gofiles: list /host/RD n=2' \
    --script3 '$RUN_DIR/script-chain-rds.txt' \
    --script3-after 'goreader: loaded DOC.PDF ' \
    --input-string $'j\n' \
    --input-string-after 'gofiles: list /host/RDS n=2' \
    --script-expect 'gview: ready' --timeout 300

# --- leg 1: WEB download -> completion plate -> GOREADER -------------------
vgate_assert 03 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 03 serial-contains 'exec: loaded WEB.ELF'
vgate_assert 03 serial-contains 'web: url /host/RDLPAGE.HTML'
vgate_assert 03 serial-contains 'web: ev kind=3'
vgate_assert 03 serial-contains 'web: download start RDRPDF.PDF bytes='
vgate_assert 03 serial-contains 'web: download /host/WEB-DL-RDRPDF.PDF '
vgate_assert 03 serial-contains 'web: download done RDRPDF.PDF type=document'
vgate_assert 03 serial-contains 'web: download open GOREADER.ELF /host/WEB-DL-RDRPDF.PDF'
vgate_assert 03 serial-contains 'web: download open launched pid='
vgate_assert 03 serial-contains 'goreader: loaded WEB-DL-RDRPDF.PDF pages=1 '
vgate_assert 03 serial-contains 'goreader: present'
vgate_assert 03 serial-contains 'goreader: ready'

# --- leg 2: GOFILES .pdf -> mime Document -> GOREADER -----------------------
vgate_assert 03 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 03 serial-contains 'gofiles: ready'
vgate_assert 03 serial-contains 'gofiles: list /host/RD n=2'
vgate_assert 03 serial-contains 'gofiles: entry DOC.PDF file'
vgate_assert 03 serial-contains 'gofiles: open file DOC.PDF type=document handler=GOREADER.ELF'
vgate_assert 03 serial-contains 'gofiles: open launched DOC.PDF handler=GOREADER.ELF pid='
vgate_assert 03 serial-contains 'goreader: loaded DOC.PDF pages=1 '

# --- leg 3: GOFILES .svg -> mime Image -> GOVIEW ----------------------------
vgate_assert 03 serial-contains 'gofiles: list /host/RDS n=2'
vgate_assert 03 serial-contains 'gofiles: entry PIC.SVG file'
vgate_assert 03 serial-contains 'gofiles: open file PIC.SVG type=image handler=GOVIEW.ELF'
vgate_assert 03 serial-contains 'gofiles: open launched PIC.SVG handler=GOVIEW.ELF pid='
vgate_assert 03 serial-contains 'gview: loaded PIC.SVG 48x32 '
vgate_assert 03 serial-contains 'gview: ready'

# --- the chain's refusals that must NOT happen ------------------------------
vgate_assert 03 serial-absent 'web: download failed'
vgate_assert 03 serial-absent 'web: download open refused'
vgate_assert 03 serial-absent 'web: download open exec-failed'
vgate_assert 03 serial-absent 'web: error'
vgate_assert 03 serial-absent 'gofiles: open refused'
vgate_assert 03 serial-absent 'gofiles: open launch refused'
vgate_assert 03 serial-absent 'gofiles: open cancelled'
vgate_assert 03 serial-absent 'gofiles: list error'
vgate_assert 03 serial-absent 'goreader: refuse'
vgate_assert 03 serial-absent 'gview: open err'
vgate_assert 03 serial-absent 'gview: read err'
vgate_assert 03 serial-absent 'gview: decode err'
vgate_assert 03 serial-absent 'gview: unsupported '
vgate_assert 03 serial-absent 'gview: too large'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'

# Chain order on the serial stream + the download's share-side evidence:
# the staged file matches the linked PDF byte-for-byte and the ledger row
# names it. The share persists across the K iterations, so the file must
# exist and match — the count of ledger rows is intentionally not pinned.
vgate_assert 03 python-archive tools/gate/spec-support/go-reader.pyar assert-03-python-01

# --- run 04 (M153c #2923): bookmarks, position memory, save a copy --------
# script files
vgate_file script-v2.txt <<'EOF'
exec GOREADER.ELF /host/READER/PAGES.PDF
EOF

vgate_file script-v2-reopen.txt <<'EOF'
exec GOREADER.ELF /host/READER/PAGES.PDF
EOF

vgate_file script2-v2.txt <<'EOF'
echo rx-reader-v2-ok
EOF

# One chord batch drives the whole first lifetime: end -> page 3 (absolute
# landing, so a position row left by run 01 cannot skew it), b -> bookmark,
# s -> picker with the seeded PAGES-COPY.PDF name, return -> the picker's
# save verb, q -> quit (the close-write publishes GOREADER.POS). script2
# re-execs the same document once the quit marker lands; its 'pos page=3'
# restore marker fires script3's rx- end marker.
vgate_run 04 -- \
    --screen '$RUN_DIR/screen-04' \
    --via-virtio \
    --script '$RUN_DIR/script-v2.txt' \
    --input-chords 'end,b,s,return,q' \
    --input-chords-after 'goreader: ready' \
    --script2 '$RUN_DIR/script-v2-reopen.txt' \
    --script2-after 'goreader: quit' \
    --script3 '$RUN_DIR/script2-v2.txt' \
    --script3-after 'goreader: pos page=3' \
    --script-expect 'rx-reader-v2-ok' --timeout 240

vgate_assert 04 serial-contains 'exec: loaded GOREADER.ELF'
vgate_assert 04 serial-contains 'goreader: loaded PAGES.PDF pages=3'
vgate_assert 04 serial-contains 'goreader: page 3/3'
vgate_assert 04 serial-contains 'goreader: bookmark on page=3 n=1'
vgate_assert 04 serial-contains 'goreader: save pick'
vgate_assert 04 serial-contains 'goreader: save /host/READER/PAGES-COPY.PDF bytes='
vgate_assert 04 serial-contains 'goreader: quit'
vgate_assert 04 serial-contains 'goreader: pos saved n='
# The reopen: position + the bookmark list ride back out of GOREADER.POS.
vgate_assert 04 serial-contains 'goreader: pos page=3'
vgate_assert 04 serial-contains ' bm=3'
vgate_assert 04 serial-contains 'rx-reader-v2-ok'
vgate_assert 04 serial-absent 'goreader: refuse'
vgate_assert 04 serial-absent 'goreader: save rc='
vgate_assert 04 serial-absent 'goreader: pos rc='
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'

# Share-side proof, then the reset that keeps vgate_repeat deterministic:
# the copy is byte-identical (SHA-256) and the POS row names page 2
# (0-based) with bookmark [2] under the document's path+size+sha8 key; then
# both artifacts are removed so iteration n+1's run 01 opens PAGES.PDF cold.
vgate_assert 04 python-archive tools/gate/spec-support/go-reader.pyar assert-04-python-01

# --- run 05 (M153d #2924): author -> export -> read -> host verify ----------
# Script files: one exec per phase. script2's `dui close 2` releases
# GOEDIT's window (first user window on a bare boot) before GOREADER#1
# execs — the seat envelope never sees more than two user Go runtimes.
vgate_file script-05.txt <<'EOF'
exec GOEDIT.ELF /host/ACCSEED.TXT
EOF

vgate_file script2-05.txt <<'EOF'
dui close 2
exec GOREADER.ELF /host/EXPORT.PDF
EOF

vgate_file script3-05.txt <<'EOF'
exec GOREADER.ELF /host/EXPORT.PDF
EOF

# The run-scoped share and the seeded position row. ACCSEED.TXT is
# 161 short ASCII lines: the export's 80-row grid paginates that
# into three pages with one text row on page 1, two on page 2, and
# a footer row on every page — the shown-glyph total stays inside
# both pdfwrite's normalized-command budget and the reader engine's
# per-page edge bound (a third short line on page 2 trips
# SegmentLimit); the CreationDate sits past byte 4096 so the pos
# row's head hash keys cleanly.
vgate_setup_python_archive tools/gate/spec-support/go-reader.pyar setup-03

# The single --input-chords burst drives the picker (ctrl-shift-s is
# unreachable any other way); GOREADER#1's landing is the seeded pos
# row, its bookmark is --input-string's 'b', and the snapshot anchors
# on `bookmark on page=2` — the post-repaint marker. The quit is
# --input-chords2's 'q' gated on `cvspike: snap n=1`, the kernel's own
# snap-stream receipt: a same-burst 'bq' lets the window die before
# the kind-4 request reaches the scanout, and the capture then reads
# the post-close frame. script3's exec is the reopen: `pos page=2 z=100 bm=2`
# is both the proof and the terminal marker (the 1.5 s tail still
# catches the second lifetime's present/ready/pos-saved lines).
vgate_run 05 -- \
    --screen '$RUN_DIR/screen-05' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-05' \
    --cvc-file '$RUN_DIR/accept-share' \
    --script '$RUN_DIR/script-05.txt' \
    --input-chords 'ctrl-shift-s,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,E,X,P,O,R,T,.,P,D,F,return' \
    --input-chords-after 'goedit: present' \
    --script2 '$RUN_DIR/script2-05.txt' \
    --script2-after 'edit: export pdf /host/EXPORT.PDF' \
    --snapshot-after 'goreader: bookmark on page=2 n=1' \
    --input-string 'b' --input-string-after 'goreader: ready' \
    --input-chords2 'q' --input-chords2-after 'cvspike: snap n=1' \
    --script3 '$RUN_DIR/script3-05.txt' \
    --script3-after 'goreader: quit' \
    --script-expect 'goreader: pos page=2 z=100 bm=2' --timeout 300

# The author side.
vgate_assert 05 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 05 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 05 serial-contains 'goedit: open id=2'
vgate_assert 05 serial-contains 'goedit: read /host/ACCSEED.TXT n='
vgate_assert 05 serial-contains 'goedit: present'
vgate_assert 05 serial-contains 'goedit: pick save /host/EXPORT.PDF'
vgate_assert 05 serial-contains 'edit: export pdf /host/EXPORT.PDF pages=3 bytes='
vgate_assert 05 serial-contains 'goedit: close'
vgate_assert 05 serial-contains 'goedit OK'
# The export moved neither the session path nor the dirty flag: the
# picker name is never a saved document.
vgate_assert 05 serial-absent 'goedit: saved /host/EXPORT.PDF'
vgate_assert 05 serial-absent 'edit: export refused'

# The read side: open, seeded landing, bookmark, pos-writing close.
vgate_assert 05 serial-contains 'exec: loaded GOREADER.ELF'
vgate_assert 05 serial-contains 'goreader: open id='
vgate_assert 05 serial-contains 'goreader: not-tab-aware'
vgate_assert 05 serial-contains 'goreader: loaded EXPORT.PDF pages=3 816x1056 bytes='
vgate_assert 05 serial-contains 'goreader: pos page=2 z=100 bm=-'
vgate_assert 05 serial-contains 'goreader: page 2/3'
vgate_assert 05 serial-contains 'goreader: bookmark on page=2 n=1'
vgate_assert 05 serial-contains 'goreader: quit'
vgate_assert 05 serial-contains 'goreader: pos saved n=1'
# The reopen: the row's page and bookmark come back — the OS reads the
# position memory the OS wrote, on the file the OS exported.
vgate_assert 05 serial-contains 'goreader: pos page=2 z=100 bm=2'
vgate_assert 05 serial-count 'goreader: page 2/3' 2
vgate_assert 05 serial-count 'goreader: ready' 2
vgate_assert 05 serial-absent 'goreader: refuse'
vgate_assert 05 serial-absent 'goreader: pos rc='
vgate_assert 05 serial-absent 'goreader: read err'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'

# The scanout probe: page 2's top-left 760x531 sits 1:1 at scanout
# (40,40) — the page is 816x1056 at the restored 100% inside the 760x531
# viewport, so the crop carries white page fill plus the three text
# rows' glyph ink.
vgate_assert 05 snapshot-archive 'snap-05-*.raw' tools/gate/spec-support/go-reader.pyar assert-05-snapshot-01

# The file the OS wrote is a file the host reads: structure, the pos
# row it earned, and the cgrender pixel compare against the scanout
# crop — then the seeded row is restored for the next iteration.
vgate_assert 05 python-archive tools/gate/spec-support/go-reader.pyar assert-05-python-01

# --- run 06 (M216k #3950): wheel-on-the-wire under GOTABWM -----------------
# Seated boot on a run-scoped share: GOTABWM hosts GOREADER on PAGES.PDF.
# After `goreader: ready`, --pointer-virtio injects wheel-down (+1 line) over
# GOREADER's client area (640,360) -- advancing from page 1 to page 2/3 --
# followed by wheel-down (+1 line) over the top rail (320,10), which the seat
# must swallow so GOREADER stays on page 2/3 and never reaches page 3/3.
# The same sequence then drags across ZOOKEEPER at the full-viewport 100%
# geometry (page x 576..703, viewport top y=16): GOREADER publishes the
# selection through the seat primary, `c` names the primary copy lane, and
# 'q' flushes GOREADER.POS, proving the changed page position on disk as
# well as in the serial marker.

vgate_file script-06.txt <<'EOF'
exec GOTABWM.ELF
EOF

vgate_file script2-06.txt <<'EOF'
exec GOREADER.ELF /host/READER/PAGES.PDF
EOF

vgate_file script3-06.txt <<'EOF'
echo rx-reader-wheel-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/go-reader.pyar setup-04

vgate_run 06 -- \
    --screen '$RUN_DIR/screen-06' \
    --via-virtio \
    --cvc-file '$RUN_DIR/wheel-share' \
    --script '$RUN_DIR/script-06.txt' \
    --script2 '$RUN_DIR/script2-06.txt' \
    --script2-after 'gotabwm: present' \
    --pointer-virtio '640,360,w+1;320,10,w+1;612,29,d;650,29;688,29,u' \
    --pointer-virtio-after 'goreader: ready' \
    --script3 '$RUN_DIR/script3-06.txt' \
    --script3-after 'goreader: select n=9' \
    --input-string 'cq' \
    --input-string-after 'rx-reader-wheel-ok' \
    --script-expect 'procs GOREADER.ELF exited status=0' --timeout 240

vgate_assert 06 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 06 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 06 serial-contains 'gotabwm: registered'
vgate_assert 06 serial-contains 'exec: loaded GOREADER.ELF'
vgate_assert 06 serial-contains 'goreader: tab-aware'
vgate_assert 06 serial-contains 'goreader: loaded PAGES.PDF pages=3 128x96'
vgate_assert 06 serial-contains 'goreader: ready'
# Wheel-down over GOREADER's client area flipped to page 2/3.
vgate_assert 06 serial-contains 'goreader: page 2/3'
# Wheel-down over the top rail was swallowed by the seat (no flip to page 3/3).
vgate_assert 06 serial-absent 'goreader: page 3/3'
# The drag crossed exactly ZOOKEEPER; the manifest's selection=primary row
# admits the publish, and the unprivileged copy verb honestly uses that lane.
vgate_assert 06 serial-contains 'goreader: select n=9'
vgate_assert 06 serial-contains 'goreader: sel publish primary n=9'
vgate_assert 06 serial-contains 'gotabwm: sel pub id='
vgate_assert 06 serial-contains 'goreader: copy primary n=9'
vgate_assert 06 serial-contains 'rx-reader-wheel-ok'
vgate_assert 06 serial-contains 'goreader: quit'
vgate_assert 06 serial-contains 'goreader: pos saved n=1'
vgate_assert 06 serial-contains 'procs GOREADER.ELF exited status=0'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 serial-absent 'exited status=139'

vgate_assert 06 python-archive tools/gate/spec-support/go-reader.pyar assert-06-python-01

# --- run 07 (M224d #4106): GOEDIT Unicode export -> GOREADER copy --------
# One bare boot on a run-scoped share. GOEDIT exports a one-line UTF-8
# seed; GOREADER opens the PDF, a pointer drag selects the whole line, and
# `c` publishes exactly those runes to the kernel clipboard. The bundled
# faces are staged under their frozen 8.3 share names because the generic
# gate seed carries only the older UI font subset.

vgate_file script-07.txt <<'EOF'
exec GOEDIT.ELF /host/UNISEED.TXT
EOF

vgate_file script2-07.txt <<'EOF'
exec -u0 GOREADER.ELF /host/UNICODE.PDF
EOF

vgate_file script3-07.txt <<'EOF'
clip
echo rx-unicode-copy-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/go-reader.pyar setup-05

vgate_run 07 -- \
    --screen '$RUN_DIR/screen-07' \
    --via-virtio \
    --cvc-file '$RUN_DIR/unicode-share' \
    --script '$RUN_DIR/script-07.txt' \
    --input-chords 'ctrl-shift-s,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,U,N,I,C,O,D,E,.,P,D,F,return' \
    --input-chords-after 'goedit: present' \
    --script2 '$RUN_DIR/script2-07.txt' \
    --script2-after 'edit: export pdf /host/UNICODE.PDF' \
    --pointer-virtio '80,95,d;120,95;185,95,u' \
    --pointer-virtio-after 'goreader: ready' \
    --input-string 'cq' \
    --input-string-after 'goreader: select n=17' \
    --script3 '$RUN_DIR/script3-07.txt' \
    --script3-after 'goreader: copy text/plain n=17' \
    --script-expect 'rx-unicode-copy-ok' --timeout 240

vgate_assert 07 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 07 serial-contains 'goedit: read /host/UNISEED.TXT n=18'
vgate_assert 07 serial-contains 'edit: export pdf /host/UNICODE.PDF pages=1 bytes='
vgate_assert 07 serial-contains ' subs=0'
vgate_assert 07 serial-absent 'edit: export refused'
vgate_assert 07 serial-contains 'exec: loaded GOREADER.ELF'
vgate_assert 07 serial-contains 'goreader: loaded UNICODE.PDF pages=1 816x1056 bytes='
vgate_assert 07 serial-contains 'goreader: ready'
vgate_assert 07 serial-contains 'goreader: select n=17'
vgate_assert 07 serial-contains 'goreader: copy text/plain n=17'
vgate_assert 07 serial-contains 'clip: U é Γ ש ح あ'
vgate_assert 07 serial-contains 'rx-unicode-copy-ok'
vgate_assert 07 serial-absent 'goreader: refuse'
vgate_assert 07 serial-absent '[EXC] parking:'
vgate_assert 07 serial-absent 'exited status=139'

vgate_assert 07 python-archive tools/gate/spec-support/go-reader.pyar assert-07-python-01
