# go-paint.spec -- M141a (issue #2787): GOPAINT.ELF on the draw-v2 canvas.
#
# Three legs, two boot shapes — driven by the kernel's own input rules:
#
#   01  SHIM (no seat): the kernel hit-tests every pointer sample and pushes
#       MOUSE_* to the window in LOCAL coords (the go-calc pad-leg shape —
#       the kernel's own no-seat pointer path; under GOTABWM the seat's
#       content forward delivers the same window MOUSE_* since #2878).
#       A scripted gesture set exercises all five
#       tools; ctrl-z twice reverts the newest two ops; ctrl-s raises the
#       save picker, a typed name lands /host/PAINT1.QOI, 'x' then exports
#       /host/PAINT1.PNG (issue #2976 — one keyDown through --input-key),
#       and a second exec reopens the QOI — every hop pinned by the app's
#       own sum= digests, the pixel probe, the file's host-verified
#       SHA-256, and a python inflate+unfilter of the PNG matching its
#       pixels to the QOI save's sum=.
#   02  SEAT (GOTABWM): the M124a drag — GOFILES arms PIC.QOI, the release
#       lands on GOPAINT's split pane, the in-app confirm answers the
#       staged payload, and the canvas becomes the image. Since #3455 the
#       repo manifest itself carries the GOPAINT row, so the opens=
#       admission under test reads the desk's own APPS.TXT entry — the
#       setup hook fails honestly if it ever goes missing again.
#   03  SEAT: M125a state — tool rect, ctrl-shift-w closes (the seat
#       collects the blob), ctrl-shift-t reopens the recorded bin, and the
#       restored app reloads the file and the tool selection.
#
# M141b (#2788) adds two store legs on a second share (paint-store-share),
# shim-mode like run 01, driven by STORE.ELF .SH journeys inside gosh:
#
#   04  An APPS.TXT with the GOPAINT row stripped (the repo manifest
#       carries it since #3455; the release's signed ReleaseManifestRow
#       still has to prove it self-registers at install), a host flintd
#       serving the `gopaint` stream on this gate's own lane (4859), then:
#       ls folds the signed catalog card, a tampered-ELF install refuses
#       by name (elf_mismatch GOPAINT.ELF), the real install verifies and
#       publishes, and scripted pointer work draws + ctrl-s saves
#       PSTORE.QOI.
#   05  The round trip — store remove, reinstall, reopen the saved file,
#       a fill edits it, ctrl-s saves the same name. The leftover install
#       is deleted at the START of run 04's .SH (iteration 1's remove
#       honestly refuses not_installed), so every repeat installs for
#       real. Both legs end on the app's own `gopaint: quit` marker —
#       never a script echo: a `gosh: GOPAINT.ELF: wait failed` spawn
#       race (observed under host load) lets the .SH run ahead while the
#       app is still drawing, and a script-supplied expect would stop the
#       VM mid-chords.
#
# vgate_repeat 3 (BOOTS overridable) is the card's K=3: every iteration
# runs install -> launch -> draw -> save -> remove -> reinstall -> open ->
# edit -> save, with the tamper refusal inside each iteration's run 04.
#
# Geometry (run 01): the window opens at (24,24), 832x600. The document's
# window-local origin is (64,32); everything interactive sits at local
# y >= 28, clear of the kernel's 16px title band (a press inside it drags
# the WINDOW, it does not deliver). Pointer digits below are SCANOUT coords
# (local + 24,24). Palette cell i sits at (8 + (i%4)*13, 200 + (i/4)*13) with
# an 11px tile.
#
#   palette 9   (orange)    local (26,231)   -> scanout (50,255)
#   brush L                  doc (40,40)->(120,40)->(120,100)
#                            -> scanout (128,96)->(208,96)->(208,156)
#   line button              local (28,65)   -> scanout (52,89)
#   line drag                doc (240,40)->(300,140)
#                            -> scanout (328,96)->(388,196)
#   rect button              local (28,91)   -> scanout (52,115)
#   rect drag                doc (100,80)->(220,180)
#                            -> scanout (188,136)->(308,236)
#   palette 11  (green)      local (52,231)  -> scanout (76,255)
#   fill button              local (28,117)  -> scanout (52,141)
#   fill click (rect inside) doc (160,120)   -> scanout (248,176)
#   erase button             local (28,143)  -> scanout (52,167)
#   erase drag               doc (220,90)->(320,90)  (cuts the line)
#                            -> scanout (308,146)->(408,146)
#
# Every sum=/probe value below is pinned in class-A too: gatevec_test.go's
# gateGesture replays this exact sequence and asserts the same digests, so
# the spec's literals cannot drift from the implementation.
#
# HOST PREREQUISITE (the setup hook fails honestly when missing):
#   bash tools/go/build-gopaint.sh   ->  .build/go/GOPAINT.ELF
#   bash tools/go/build-gotabwm.sh   ->  .build/go/GOTABWM.ELF  (runs 02-03)
#   bash tools/go/build-files.sh     ->  .build/go/GOFILES.ELF  (run 02)
#   bash tools/go/build-gosh.sh      ->  .build/go/GOSH.ELF     (runs 04-05)
#   bash tools/go/build-store.sh     ->  .build/go/STORE.ELF    (runs 04-05)
#   bash tools/go/build-flint.sh     ->  .build/go/FLINT.ELF    (runs 04-05)
#   ../flint-server checkout (or FLINT_SERVER_DIR=...) — the hook zig-builds
#   flintd and serves the signed gopaint stream on 127.0.0.1:4859.

vgate_name go-paint "M141a #2787 + M141b #2788 + #2976 + M201d #3455: GOPAINT.ELF — tools/undo/QOI, PNG export, drop-in, save_state, signed STORE install + round-trip K=3, upstream manifest row"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 3 BOOTS

# --- run 01: shim-mode draw / undo / save / reopen --------------------------

vgate_file script-01.txt <<'EOF'
exec GOPAINT.ELF
EOF

vgate_file script2-01.txt <<'EOF'
exec GOPAINT.ELF /host/PAINT1.QOI
EOF

vgate_file script3-01.txt <<'EOF'
echo rx-go-paint-ok
EOF

# --- run 02: the seat-mediated drop -----------------------------------------

vgate_file script-02.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
wm
exec GOTABWM.ELF
EOF

vgate_file script2-02.txt <<'EOF'
dui focus 0
exec GOFILES.ELF /host/DROP
EOF

vgate_file script3-02.txt <<'EOF'
exec GOPAINT.ELF
EOF

# --- run 03: close -> reopen -> restored state -------------------------------

vgate_file script-03.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
wm
exec GOTABWM.ELF
EOF

vgate_file script2-03.txt <<'EOF'
dui focus 0
exec GOPAINT.ELF /host/DROP/SEED.QOI
EOF

vgate_file script3-03.txt <<'EOF'
echo rx-go-paint-state-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/go-paint.pyar setup-01

vgate_run 01 -- \
    --screen '$RUN_DIR/paint-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script-01.txt' \
    --pointer-virtio '50,255,d;50,255,u;128,96,d;208,96;208,156;208,156,u;52,89,d;52,89,u;328,96,d;388,196;388,196,u;52,115,d;52,115,u;188,136,d;308,236;308,236,u;76,255,d;76,255,u;52,141,d;52,141,u;248,176,d;248,176,u;52,167,d;52,167,u;308,146,d;408,146;408,146,u' \
    --pointer-virtio-after 'gopaint: ready' \
    --input-chords 'ctrl-z,ctrl-z,ctrl-s' \
    --input-chords-after 'gopaint: commit erase' \
    --input-string $'PAINT1.QOI\n' \
    --input-string-after 'gopaint: pick save' \
    --input-key 7 \
    --input-key-after 'gopaint: saved ' \
    --script2 '$RUN_DIR/script2-01.txt' \
    --script2-after 'gopaint: exported ' \
    --script3 '$RUN_DIR/script3-01.txt' \
    --script3-after 'gopaint: loaded ' \
    --script-expect 'rx-go-paint-ok' --timeout 420

vgate_assert 01 serial-contains 'exec: loaded GOPAINT.ELF'
vgate_assert 01 serial-contains 'gopaint: open id='
vgate_assert 01 serial-contains 'gopaint: not-tab-aware'
vgate_assert 01 serial-contains 'gopaint: canvas 640x480'
vgate_assert 01 serial-contains 'gopaint: ready'

# The gesture set — every commit carries its touched count and canvas digest.
vgate_assert 01 serial-contains 'gopaint: color 9'
vgate_assert 01 serial-contains 'gopaint: commit brush n=710 sum=5c81f313b5e994e1'
vgate_assert 01 serial-contains 'gopaint: tool line'
vgate_assert 01 serial-contains 'gopaint: commit line n=513 sum=7b8f7c510a15d763'
vgate_assert 01 serial-contains 'gopaint: commit rect n=440 sum=84b28dfa95fb6f29'
vgate_assert 01 serial-contains 'gopaint: color 11'
vgate_assert 01 serial-contains 'gopaint: commit fill n=11677 sum=5b5a7eeede3e7cdb'
vgate_assert 01 serial-contains 'gopaint: commit erase n=513 sum=1736b82007e7fe87'

# Undo twice: the erase reverts (line restored), then the fill — the probe
# pixel returns to paper and the digest to the post-rect value.
vgate_assert 01 serial-contains 'gopaint: undo depth=4 sum=5b5a7eeede3e7cdb probe=0xff00e436'
vgate_assert 01 serial-contains 'gopaint: undo depth=3 sum=84b28dfa95fb6f29 probe=0xfffff1e8'

# Save through the picker, then 'x' exports the PNG twin next to it (the
# key rides --input-key because the runner's stage budget has one free
# plain-key slot, and the export needs no picker of its own), then a
# second exec reopens the QOI: the reopened canvas digest equals the
# post-undo one — "reopen gets the same pixels back".
vgate_assert 01 serial-contains 'gopaint: pick save /host/PAINT1.QOI'
vgate_assert 01 serial-contains 'gopaint: saved /host/PAINT1.QOI n=6042 sum=84b28dfa95fb6f29'
vgate_assert 01 serial-contains 'gopaint: exported /host/PAINT1.PNG fmt=png n=7996 sum=84b28dfa95fb6f29'
vgate_assert 01 serial-contains 'gopaint: loaded /host/PAINT1.QOI 640x480 sum=84b28dfa95fb6f29'
vgate_assert 01 serial-contains 'rx-go-paint-ok'

vgate_assert 01 serial-absent 'gopaint: open refused'
vgate_assert 01 serial-absent 'gopaint: save refused'
vgate_assert 01 serial-absent 'gopaint: export refused'
vgate_assert 01 serial-absent 'gopaint: undo empty'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'

# The file on the share: SHA-256 of the actual saved bytes plus a QOI decode
# probing two pixels — the filled rect interior is green (palette 11) and the
# probe point the undo restored is paper. Then the PNG twin: IHDR/IDAT/IEND
# framing with real CRCs, the IDAT inflated with zlib, every row un-Subbed,
# and the reconstructed pixels' FNV-1a compared against the sum= the QOI
# save itself printed — the export is the same canvas, byte for byte.
vgate_assert 01 python-archive tools/gate/spec-support/go-paint.pyar assert-01-python-01

# --- run 02: the seat drop ----------------------------------------------------
# go-drag run 02's shape with GOPAINT as the target: press PIC.QOI's row,
# a held move through the split, release mid-right-pane; the seat's opens=
# admission reads the staged APPS.TXT row, the target's confirm dialog
# answers, and the canvas becomes the image.
vgate_run 02 -- \
    --screen '$RUN_DIR/paint-drop-screen' \
    --via-virtio \
    --script '$RUN_DIR/script-02.txt' \
    --script2 '$RUN_DIR/script2-02.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-shift-v' \
    --input-chords-after 'gotabwm: rail n=2' \
    --pointer-virtio '40,62,d;200,200;320,240;480,280;900,360,u' \
    --pointer-virtio-after 'gotabwm: split v' \
    --script3 '$RUN_DIR/script3-02.txt' \
    --script3-after 'gofiles: ready' \
    --input-string $'\t\n' \
    --input-string-after 'gopaint: drop-confirm' \
    --script-expect 'gopaint: drop image/qoi 160x120' --timeout 300

vgate_assert 02 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 02 serial-contains 'gotabwm: registered'
vgate_assert 02 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 02 serial-contains 'gofiles: ready'
vgate_assert 02 serial-contains 'exec: loaded GOPAINT.ELF'
vgate_assert 02 serial-contains 'gopaint: ready'

vgate_assert 02 serial-contains 'gotabwm: split v'
vgate_assert 02 serial-contains 'gofiles: drag arm PIC.QOI image/qoi'
vgate_assert 02 serial-contains 'gotabwm: drag over id='
vgate_assert 02 serial-contains 'accept=1'
vgate_assert 02 serial-contains 'gotabwm: drag drop id='

# The confirm gated the replace: dialog raised, the typed Tab+Return chose
# Yes, and the canvas is the dropped raster.
vgate_assert 02 serial-contains 'gopaint: drop-confirm'
vgate_assert 02 serial-contains 'gopaint: drop image/qoi 160x120 sum=9ea88033bfdfe325'

vgate_assert 02 serial-absent 'gopaint: drop refused'
vgate_assert 02 serial-absent 'gopaint: drop cancel'
vgate_assert 02 serial-absent 'gotabwm: drag refuse'
vgate_assert 02 serial-absent 'gotabwm: drag cancel'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'

# --- run 03: save_state through close + reopen -------------------------------
# 'r' selects the rect tool (keys reach the focused app under the seat even
# though the pointer never does), ctrl-shift-w closes the tab — the seat
# collects the blob first — and ctrl-shift-t re-execs the recorded bin.
vgate_run 03 -- \
    --screen '$RUN_DIR/paint-state-screen' \
    --via-virtio \
    --script '$RUN_DIR/script-03.txt' \
    --script2 '$RUN_DIR/script2-03.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'r,ctrl-shift-w,ctrl-shift-t' \
    --input-chords-after 'gopaint: ready' \
    --script3 '$RUN_DIR/script3-03.txt' \
    --script3-after 'gopaint: state restored' \
    --script-expect 'rx-go-paint-state-ok' --timeout 300

vgate_assert 03 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 03 serial-contains 'exec: loaded GOPAINT.ELF'
vgate_assert 03 serial-contains 'gopaint: loaded /host/DROP/SEED.QOI 160x120'
vgate_assert 03 serial-contains 'gopaint: tool rect'
vgate_assert 03 serial-contains 'gotabwm: tab close id='
vgate_assert 03 serial-contains 'gotabwm: reopen GOPAINT.ELF'
vgate_assert 03 serial-contains 'gopaint: state restored file=/host/DROP/SEED.QOI tool=rect'
vgate_assert 03 serial-contains 'rx-go-paint-state-ok'
vgate_assert 03 serial-absent 'gopaint: state stale'
vgate_assert 03 serial-absent 'gopaint: open refused'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'

# --- runs 04/05: M141b — GOPAINT through the STORE bundle path -------------

vgate_file script-04.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
EOF

vgate_file script2-04.txt <<'EOF'
exec GOSH.ELF -c "source /host/FLINTJ/P4.SH"
EOF

vgate_file script-05.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
EOF

vgate_file script2-05.txt <<'EOF'
exec GOSH.ELF -c "source /host/FLINTJ/P5.SH"
EOF

vgate_setup_python_archive tools/gate/spec-support/go-paint.pyar setup-02

# ---- run 04: install through STORE, tamper refused by name, draw + save ----
# exec-order: assert-proven -- the journey lives inside the gosh .SH; every
# assert reads program output (store/gopaint markers), and the run ends on
# the script's own rx echo only after the app exited.
vgate_run 04 -- \
    --screen '$RUN_DIR/paint-store-screen' \
    --input --via-virtio \
    --cvc-file '$RUN_DIR/paint-store-share' \
    --virtio-fs '$RUN_DIR/paint-store-share' \
    --net '$RUN_DIR/cap04.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4859:relay --net-tcp-respond-relay 127.0.0.1:4859 \
    --script '$RUN_DIR/script-04.txt' \
    --script2 '$RUN_DIR/script2-04.txt' \
    --script2-after 'VirelaiOS kernel has seized control.' \
    --pointer-virtio '50,255,d;50,255,u;128,96,d;248,96;248,196;248,196,u;52,89,d;52,89,u;328,96,d;408,176;408,176,u;52,115,d;52,115,u;388,256,d;548,376;548,376,u' \
    --pointer-virtio-after 'gopaint: ready' \
    --input-chords 'ctrl-s,P,S,T,O,R,E,.,Q,O,I,return,escape' \
    --input-chords-after 'gopaint: commit rect' \
    --script-expect 'gopaint: quit' --timeout 420

vgate_assert 04 serial-contains 'exec: loaded GOSH.ELF'
vgate_assert 04 serial-contains 'store: stream gopaint release name=GOPAINT version=1.0.0 category=app'
vgate_assert 04 serial-contains 'publisher_name=virelai publisher_state=trusted'
vgate_assert 04 serial-contains 'store: ls ok entries=1'
# The tampered payload refuses by name before any publish; the real
# install then runs every signed-pipeline leg.
vgate_assert 04 serial-contains 'store: refuse elf_mismatch GOPAINT.ELF'
vgate_assert 04 serial-contains 'm141b: tamper refused'
vgate_assert 04 serial-contains 'store: verified gopaint'
vgate_assert 04 serial-contains 'store: install ok GOPAINT.ELF version=1.0.0'
vgate_assert 04 serial-contains 'm141b: installed'
vgate_assert 04 serial-contains 'gopaint: open id='
vgate_assert 04 serial-contains 'gopaint: not-tab-aware'
vgate_assert 04 serial-contains 'gopaint: canvas 640x480'
vgate_assert 04 serial-contains 'gopaint: ready'
vgate_assert 04 serial-contains 'gopaint: color 9'
vgate_assert 04 serial-contains 'gopaint: commit brush n=1110 sum=2403da426d2b6a71'
vgate_assert 04 serial-contains 'gopaint: tool line'
vgate_assert 04 serial-contains 'gopaint: commit line n=413 sum=a6b92d65c02c3d9b'
vgate_assert 04 serial-contains 'gopaint: commit rect n=560 sum=e9449dcb31e7c11b'
vgate_assert 04 serial-contains 'gopaint: pick save /host/PSTORE.QOI'
vgate_assert 04 serial-contains 'gopaint: saved /host/PSTORE.QOI n=6190 sum=e9449dcb31e7c11b'
vgate_assert 04 serial-contains 'gopaint: quit'
vgate_assert 04 serial-absent 'gopaint: save refused'
vgate_assert 04 serial-absent 'gopaint: open refused'
vgate_assert 04 serial-absent 'store: refuse elf_exists'
vgate_assert 04 serial-absent 'store: refuse already_installed'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'
vgate_assert 04 python-archive tools/gate/spec-support/go-paint.pyar assert-04-python-01

# ---- run 05: remove -> reinstall -> reopen -> edit -> save -> remove -----
# exec-order: assert-proven -- same .SH shape as run 04; asserts read only
# program output, and the run ends on the script's own rx echo.
vgate_run 05 -- \
    --screen '$RUN_DIR/paint-store2-screen' \
    --input --via-virtio \
    --cvc-file '$RUN_DIR/paint-store-share' \
    --virtio-fs '$RUN_DIR/paint-store-share' \
    --net '$RUN_DIR/cap05.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4859:relay --net-tcp-respond-relay 127.0.0.1:4859 \
    --script '$RUN_DIR/script-05.txt' \
    --script2 '$RUN_DIR/script2-05.txt' \
    --script2-after 'VirelaiOS kernel has seized control.' \
    --pointer-virtio '76,255,d;76,255,u;52,141,d;52,141,u;444,272,d;444,272,u' \
    --pointer-virtio-after 'gopaint: ready' \
    --input-chords 'ctrl-s,return,escape' \
    --input-chords-after 'gopaint: commit fill' \
    --script-expect 'gopaint: quit' --timeout 420

vgate_assert 05 serial-contains 'exec: loaded GOSH.ELF'
vgate_assert 05 serial-contains 'store: remove GOPAINT.ELF'
vgate_assert 05 serial-contains 'store: remove ok GOPAINT.ELF'
vgate_assert 05 serial-contains 'm141b: removed'
vgate_assert 05 serial-contains 'store: verified gopaint'
vgate_assert 05 serial-contains 'store: install ok GOPAINT.ELF version=1.0.0'
vgate_assert 05 serial-contains 'm141b: reinstalled'
vgate_assert 05 serial-contains 'gopaint: loaded /host/PSTORE.QOI 640x480 sum=e9449dcb31e7c11b'
vgate_assert 05 serial-contains 'gopaint: color 11'
vgate_assert 05 serial-contains 'gopaint: tool fill'
vgate_assert 05 serial-contains 'gopaint: commit fill n=18921 sum=c80c07f96fb2d329'
vgate_assert 05 serial-contains 'gopaint: pick save /host/PSTORE.QOI'
vgate_assert 05 serial-contains 'gopaint: saved /host/PSTORE.QOI n=6193 sum=c80c07f96fb2d329'
vgate_assert 05 serial-contains 'gopaint: quit'
vgate_assert 05 serial-absent 'store: refuse'
vgate_assert 05 serial-absent 'gopaint: save refused'
vgate_assert 05 serial-absent 'gopaint: open refused'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'
vgate_assert 05 python-archive tools/gate/spec-support/go-paint.pyar assert-05-python-01
