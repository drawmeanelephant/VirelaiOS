# M85c: the pinned 16x32 QOI becomes four sixel-colour tiles on a REAL
# window-bound tty. The shim gives IMGCAT a stable 64,48,640,400 rect.
# Run 01 checks the 2x2 cells at row 2, col 4. Run 02 scrolls one row,
# checks both rows at row 1/2, then clears and checks the empty scanout.
# Serial markers only order captures; none is image or placement evidence.
# HOST PREREQUISITE: bash tools/go/build-imgcat.sh -> .build/go/IMGCAT.ELF
# exec-order: assert-proven -- image/scrolled/cleared come only from
# IMGCAT after the tty write, and the second run ends on its clear marker.

vgate_name live-term-graphics "M85c: imgcat sixel image, scroll and clear are real scanout pixels"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_setup_python_archive tools/gate/spec-support/live-term-graphics.pyar setup-01

vgate_file boot.txt <<'EOF'
exec IMGCAT.ELF /host/QUADS.QOI
EOF

vgate_file scroll-settled.txt <<'EOF'
echo scroll-settled
EOF

vgate_file image-settled.txt <<'EOF'
echo image-settled
EOF

vgate_file clear-settled.txt <<'EOF'
echo clear-settled
EOF

vgate_run 01 -- --screen '$RUN_DIR/screen-01' --via-virtio \
    --cvc-snap --snapshot-out '$RUN_DIR/image' \
    --snapshot-after 'image-settled' \
    --script '$RUN_DIR/boot.txt' \
    --script2 '$RUN_DIR/image-settled.txt' \
    --script2-after 'imgcat: image 16x32' --script2-delay 4 \
    --script-expect 'image-settled' --script-expect-tail 3 \
    --timeout 90

vgate_assert 01 serial-contains 'exec: loaded IMGCAT.ELF'
vgate_assert 01 serial-contains 'imgcat: image 16x32'
vgate_assert 01 serial-contains 'image-settled'
vgate_assert 01 serial-absent 'imgcat: tty write refused'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 snapshot-archive 'image-0.raw' tools/gate/spec-support/live-term-graphics.pyar assert-01-snapshot-01

# One kind-4 capture per boot: the snapshot channel coalesces closely spaced
# requests. Run 02's scroll frame is a raw capture after a monitor settle
# marker; the clear frame is a separate host screenshot PNG after a later
# image-owning marker. The 5 s second phase gives the scroll frame time to
# complete before the clear key arrives.
vgate_run 02 -- --screen '$RUN_DIR/screen-02' --via-virtio \
    --cvc-snap --snapshot-out '$RUN_DIR/scroll' \
    --snapshot-after 'scroll-settled' \
    --screenshot-after 'clear-settled' \
    --script '$RUN_DIR/boot.txt' \
    --input-chords 's' --input-chords-after 'imgcat: image 16x32' \
    --script2 '$RUN_DIR/scroll-settled.txt' \
    --script2-after 'imgcat: scrolled' --script2-delay 4 \
    --input-string 'c' --input-string-after 'scroll-settled' \
    --script3 '$RUN_DIR/clear-settled.txt' \
    --script3-after 'imgcat: cleared' --script3-delay 4 \
    --script-expect 'clear-settled' --script-expect-tail 3 \
    --timeout 120

vgate_assert 02 serial-contains 'imgcat: image 16x32'
vgate_assert 02 serial-contains 'imgcat: scrolled'
vgate_assert 02 serial-contains 'scroll-settled'
vgate_assert 02 serial-contains 'imgcat: cleared'
vgate_assert 02 serial-contains 'clear-settled'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 snapshot-archive 'scroll-0.raw' tools/gate/spec-support/live-term-graphics.pyar assert-02-snapshot-01

vgate_assert 02 snapshot-archive 'screen-02-after' tools/gate/spec-support/live-term-graphics.pyar assert-02-snapshot-02
