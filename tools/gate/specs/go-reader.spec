# go-reader.spec — GOREADER acceptance: navigation/find/copy/night, unsupported-stroke/JPEG rendering, persistence, open chains, export/reopen, K=3.
# Run 01 is deliberately bare (no seat): 1:1 geometry, kernel title band, and scanout crops are load-bearing.
# STROKE.PDF is the negative control: UnsupportedStroke must reach console and window; delayed snapshot timing makes the Danger-ink probe meaningful.
# The armed share persists across repeats: run 04 must delete GOREADER.POS and PAGES-COPY.PDF after proof.
# Open-chain focus is last-opened-wins; script2/script3 wait on prior reader markers before typing onward.
# Run 05 uses a run-scoped share because run 04 mutates the armed share; its seeded POS row keys export path/size/head-sha8 and is restored after verification.
# cgrender is the outside reference for exported PDF page 2; pixel comparison uses the established tolerance.
# HOST PREREQUISITES: setup checks the reader/edit/files/view/browser/seat ELFs.
# exec-order: assert-proven — final markers are guest output or script echoes gated on it.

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

# run 01: the journey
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
vgate_assert 01 serial-contains 'goreader: page 2/3'
vgate_assert 01 serial-contains 'goreader: zoom z=150%'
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

vgate_assert 01 snapshot-archive 'snap-01-0.raw' tools/gate/spec-support/go-reader.pyar assert-01-snapshot-01

vgate_assert 01 python-archive tools/gate/spec-support/go-reader.pyar assert-01-python-01

# run 02: the DCT page, then the named refusal
vgate_file script-dct.txt <<'EOF'
exec GOREADER.ELF /host/READER/DCT.PDF
EOF

vgate_file script2-rx.txt <<'EOF'
echo rx-reader-refuse-ok
EOF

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

vgate_assert 02 snapshot-archive 'snap-02-0.raw' tools/gate/spec-support/go-reader.pyar assert-02-snapshot-01

vgate_assert 02 python-archive tools/gate/spec-support/go-reader.pyar assert-02-python-01

# run 03: the K=3 open-chain journey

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

# leg 1: WEB download -> completion plate -> GOREADER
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

# leg 2: GOFILES .pdf -> mime Document -> GOREADER
vgate_assert 03 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 03 serial-contains 'gofiles: ready'
vgate_assert 03 serial-contains 'gofiles: list /host/RD n=2'
vgate_assert 03 serial-contains 'gofiles: entry DOC.PDF file'
vgate_assert 03 serial-contains 'gofiles: open file DOC.PDF type=document handler=GOREADER.ELF'
vgate_assert 03 serial-contains 'gofiles: open launched DOC.PDF handler=GOREADER.ELF pid='
vgate_assert 03 serial-contains 'goreader: loaded DOC.PDF pages=1 '

# leg 3: GOFILES .svg -> mime Image -> GOVIEW
vgate_assert 03 serial-contains 'gofiles: list /host/RDS n=2'
vgate_assert 03 serial-contains 'gofiles: entry PIC.SVG file'
vgate_assert 03 serial-contains 'gofiles: open file PIC.SVG type=image handler=GOVIEW.ELF'
vgate_assert 03 serial-contains 'gofiles: open launched PIC.SVG handler=GOVIEW.ELF pid='
vgate_assert 03 serial-contains 'gview: loaded PIC.SVG 48x32 '
vgate_assert 03 serial-contains 'gview: ready'

# the chain's refusals that must NOT happen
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

# The share persists across the K iterations, so the file must exist and match — the count of
# ledger rows is intentionally not pinned.
vgate_assert 03 python-archive tools/gate/spec-support/go-reader.pyar assert-03-python-01

# run 04: bookmarks, position memory, save a copy
vgate_file script-v2.txt <<'EOF'
exec GOREADER.ELF /host/READER/PAGES.PDF
EOF

vgate_file script-v2-reopen.txt <<'EOF'
exec GOREADER.ELF /host/READER/PAGES.PDF
EOF

vgate_file script2-v2.txt <<'EOF'
echo rx-reader-v2-ok
EOF

# One chord batch drives the whole first lifetime: end -> page 3 (absolute landing, so a
# position row left by run 01 cannot skew it), b -> bookmark, s -> picker with the seeded
# PAGES-COPY.PDF name, return -> the picker's save verb, q -> quit (the close-write publishes
# GOREADER.POS). script2 re-execs the same document once the quit marker lands; its 'pos page=3'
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
vgate_assert 04 serial-contains 'goreader: pos page=3'
vgate_assert 04 serial-contains ' bm=3'
vgate_assert 04 serial-contains 'rx-reader-v2-ok'
vgate_assert 04 serial-absent 'goreader: refuse'
vgate_assert 04 serial-absent 'goreader: save rc='
vgate_assert 04 serial-absent 'goreader: pos rc='
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'

vgate_assert 04 python-archive tools/gate/spec-support/go-reader.pyar assert-04-python-01

# run 05: author -> export -> read -> host verify
# Script files: one exec per phase. script2's `dui close 2` releases GOEDIT's window (first user
# window on a bare boot) before GOREADER#1 execs — the seat envelope never sees more than two
# user Go runtimes.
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

vgate_setup_python_archive tools/gate/spec-support/go-reader.pyar setup-03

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

vgate_assert 05 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 05 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 05 serial-contains 'goedit: open id=2'
vgate_assert 05 serial-contains 'goedit: read /host/ACCSEED.TXT n='
vgate_assert 05 serial-contains 'goedit: present'
vgate_assert 05 serial-contains 'goedit: pick save /host/EXPORT.PDF'
vgate_assert 05 serial-contains 'edit: export pdf /host/EXPORT.PDF pages=3 bytes='
vgate_assert 05 serial-contains 'goedit: close'
vgate_assert 05 serial-contains 'goedit OK'
# The export moved neither the session path nor the dirty flag: the picker name is never a saved
# document.
vgate_assert 05 serial-absent 'goedit: saved /host/EXPORT.PDF'
vgate_assert 05 serial-absent 'edit: export refused'

vgate_assert 05 serial-contains 'exec: loaded GOREADER.ELF'
vgate_assert 05 serial-contains 'goreader: open id='
vgate_assert 05 serial-contains 'goreader: not-tab-aware'
vgate_assert 05 serial-contains 'goreader: loaded EXPORT.PDF pages=3 816x1056 bytes='
vgate_assert 05 serial-contains 'goreader: pos page=2 z=100 bm=-'
vgate_assert 05 serial-contains 'goreader: page 2/3'
vgate_assert 05 serial-contains 'goreader: bookmark on page=2 n=1'
vgate_assert 05 serial-contains 'goreader: quit'
vgate_assert 05 serial-contains 'goreader: pos saved n=1'
vgate_assert 05 serial-contains 'goreader: pos page=2 z=100 bm=2'
vgate_assert 05 serial-count 'goreader: page 2/3' 2
vgate_assert 05 serial-count 'goreader: ready' 2
vgate_assert 05 serial-absent 'goreader: refuse'
vgate_assert 05 serial-absent 'goreader: pos rc='
vgate_assert 05 serial-absent 'goreader: read err'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'

vgate_assert 05 snapshot-archive 'snap-05-*.raw' tools/gate/spec-support/go-reader.pyar assert-05-snapshot-01

vgate_assert 05 python-archive tools/gate/spec-support/go-reader.pyar assert-05-python-01

# run 06: wheel-on-the-wire under GOTABWM
# After `goreader: ready`, --pointer-virtio injects wheel-down (+1 line) over GOREADER's client
# area (640,360) -- advancing from page 1 to page 2/3 -- followed by wheel-down (+1 line) over
# the top rail (320,10), which the seat must swallow so GOREADER stays on page 2/3 and never
# reaches page 3/3.
# The same sequence then drags across ZOOKEEPER at the full-viewport 100% geometry (page x
# 576..703, viewport top y=16): GOREADER publishes the selection through the seat primary, `c`
# names the primary copy lane, and 'q' flushes GOREADER.POS, proving the changed page position
# on disk as well as in the serial marker.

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
vgate_assert 06 serial-contains 'goreader: page 2/3'
vgate_assert 06 serial-absent 'goreader: page 3/3'
# The drag crossed exactly ZOOKEEPER; the manifest's selection=primary row admits the publish,
# and the unprivileged copy verb honestly uses that lane.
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

# run 07: GOEDIT Unicode export -> GOREADER copy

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
