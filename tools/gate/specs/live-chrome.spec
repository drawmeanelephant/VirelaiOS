# live-chrome.spec -- M20 U4 window chrome metrics + close click on VZ
#
# M66c (#1485): the Zig notepad is retired; the client is NOTE.ELF (Go). It
# declares the same 56,56 512x384 rect, so every chrome coordinate (including
# boot C's close-glyph click at 558,64) is unchanged. Only the app-painted
# client colour differs, and the `note:` prefix replaces `notepad:`.
#
# HOST PREREQUISITE: bash tools/go/build-note.sh -> .build/go/NOTE.ELF

vgate_name live-chrome "M20 U4 -- window chrome metrics + close click on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script-A.txt <<'EOF'
exec NOTE.ELF
EOF

vgate_file s2-A.txt <<'EOF'
echo chrome-a
EOF

vgate_file s3-A.txt <<'EOF'
echo done-a
EOF

vgate_file script-B.txt <<'EOF'
exec NOTE.ELF
EOF

vgate_file s2-B.txt <<'EOF'
dui focus 0
echo chrome-b
EOF

vgate_file s3-B.txt <<'EOF'
echo done-b
EOF

vgate_file script-C.txt <<'EOF'
exec NOTE.ELF
EOF

vgate_setup_python_archive tools/gate/spec-support/common.pyar stage-note-elf

# --- boot A: FOCUSED window chrome (ring + title + close glyph) ---
vgate_run A -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-A' \
    --script '$RUN_DIR/script-A.txt' \
    --script2 '$RUN_DIR/s2-A.txt' --script2-after "note: ready" --script2-delay 15 \
    --script3 '$RUN_DIR/s3-A.txt' --script3-after "chrome-a" --script3-delay 25 \
    --snapshot-after "chrome-a" \
    --script-expect "done-a" --timeout 150

vgate_assert A serial-absent "[EXC] parking:"
vgate_assert A snapshot-archive 'snap-A-*.raw' tools/gate/spec-support/live-chrome.pyar assert-A-snapshot-01

# --- boot B: UNFOCUSED chrome measured edge-to-edge ---
vgate_run B -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-B' \
    --script '$RUN_DIR/script-B.txt' \
    --script2 '$RUN_DIR/s2-B.txt' --script2-after "note: ready" --script2-delay 15 \
    --script3 '$RUN_DIR/s3-B.txt' --script3-after "chrome-b" --script3-delay 30 \
    --snapshot-after "chrome-b" \
    --script-expect "done-b" --timeout 150

vgate_assert B serial-absent "[EXC] parking:"
vgate_assert B snapshot-archive 'snap-B-*.raw' tools/gate/spec-support/live-chrome.pyar assert-B-snapshot-01

# --- boot C: behavioral close-click on the title-bar close glyph ---
vgate_run C -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-C.txt' \
    --pointer-virtio "320,360,c;558,64,c" --pointer-virtio-after "note: ready" \
    --script-expect "note: win_close" --timeout 150

vgate_assert C serial-contains "note: win_close"
vgate_assert C output-contains "PTR-CV-SEQ"
vgate_assert C serial-absent "[EXC] parking:"
