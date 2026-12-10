# live-snap-guides.spec -- M37 DQ5 window snap guides (issue #837)
# M66c (#1445 retarget, #1485 retirement): the client is NOTE.ELF, the Go
# successor to the Zig notepad, and the Zig binary itself is now GONE. The
# lifecycle vocabulary is shared by design (`note:` mirrors `notepad:`), so the
# assertions below moved by prefix alone. The coverage that app alone had moved
# to GOEDIT.ELF (find/goto, the unsaved-decline contract) or GOCOMP.ELF (its
# clipboard+timer composition); the theme-token boots were retired with it.
#
# HOST PREREQUISITE: bash tools/go/build-note.sh -> .build/go/NOTE.ELF

vgate_name live-snap-guides "M37 DQ5 window snap guides"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_allow_rc A 0 1
vgate_allow_rc B 0 1
vgate_allow_rc C 0 1

vgate_file script-base.txt <<'EOF'
wnd start
exec NOTE.ELF
EOF

vgate_file s2-A.txt <<'EOF'
dui
echo done-a
EOF

vgate_file s2-B.txt <<'EOF'
dui
echo done-b
EOF

vgate_file s2-C.txt <<'EOF'
echo done-c
EOF

# --- boot A: near-edge hold -> snap preview outline ---
vgate_setup_python_archive tools/gate/spec-support/live-snap-guides.pyar setup-01

vgate_run A -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-A' \
    --script '$RUN_DIR/script-base.txt' \
    --script2 '$RUN_DIR/s2-A.txt' --script2-after "wnd: snap-settled" --script2-delay 30 \
    --pointer-virtio "60,64,d;10,300" --pointer-virtio-after "note: ready" \
    --snapshot-after "wnd: snap-settled" \
    --script-expect "done-a" --timeout 240

vgate_assert A serial-contains "wnd: snap-preview zone=left x=0 y=0 w=640 h=700"
vgate_assert A serial-absent "[EXC] parking:"

vgate_assert A snapshot-archive 'snap-A-*.raw' tools/gate/spec-support/live-snap-guides.pyar assert-A-snapshot-01

vgate_assert A python-archive tools/gate/spec-support/live-snap-guides.pyar assert-A-python-01

# --- boot B: release at edge -> snap commits ---
vgate_run B -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-base.txt' \
    --script2 '$RUN_DIR/s2-B.txt' --script2-after "wnd: drop" --script2-delay 8 \
    --pointer-virtio "60,64,d;10,300,u" --pointer-virtio-after "note: ready" \
    --script-expect "done-b" --timeout 240

vgate_assert B serial-contains "wnd: snap"
vgate_assert B serial-absent "[EXC] parking:"

vgate_assert B python-archive tools/gate/spec-support/live-snap-guides.pyar assert-B-python-01

# --- boot C: center hold -> no preview ---
vgate_run C -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-C' \
    --script '$RUN_DIR/script-base.txt' \
    --script2 '$RUN_DIR/s2-C.txt' --script2-after "wnd: drag" --script2-delay 20 \
    --pointer-virtio "60,64,d;500,300" --pointer-virtio-after "note: ready" \
    --snapshot-after "wnd: drag" \
    --script-expect "done-c" --timeout 240

vgate_assert C serial-absent "wnd: snap-preview"
vgate_assert C serial-absent "[EXC] parking:"

vgate_assert C snapshot-archive 'snap-C-*.raw' tools/gate/spec-support/live-snap-guides.pyar assert-C-snapshot-01
