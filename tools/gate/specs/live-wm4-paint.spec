# live-wm4-paint.spec -- WM rest policy pixels: unfocused windows alpha-blend
# at rest while the focused window remains pure.
# The clients paint theme.Current.Bg (0x182026). With a tab hosted the seat
# does not paint a desktop, so the surrounding 0x101418 is the kernel boot/text
# fill and is required as the control pixel; without it a blank desktop could
# masquerade as a window rect.
# The unfocused blend expectation is exact: 0x182026 over 0x101418 at rest
# alpha 240 lands on RGB (23,31,37).
# The focused-window expectations intentionally differ from the old local
# palette values; they were re-pinned to the token table by measurement.

vgate_name live-wm4-paint "M32 WM4: WM rest policy blends unfocused, focused pure"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

# M71g (#1566): the two openers are SPLIT so the window ids are deterministic.
# MEASURED on the retarget's first attempt (one burst, NOTE then GOTOP): the
# order `dui move 2` acts on follows whoever opens FIRST, and with both clients
# being Go runtimes that is a race — the old single burst only worked because
# TOP.BIN was Zig and always beat NOTE.ELF's Go runtime to win_open. Now GOTOP
# opens first (its own `top: ready` is the gate) and NOTE.ELF second, so window
# 2 is still GOTOP (moved, unfocused) and window 3 is still NOTE.ELF (newest,
# focused) — the roles the two pixel expectations below were measured in.
vgate_file script-A.txt <<'EOF'
wnd start
exec GOTOP.ELF
EOF

vgate_file s2-A.txt <<'EOF'
exec NOTE.ELF
EOF

vgate_file s3-A.txt <<'EOF'
dui move 2 700 200
dui
wm
echo wm4-a-go
EOF

vgate_file script-B.txt <<'EOF'
wnd start
exec NOTE.ELF
EOF

vgate_file s2-B.txt <<'EOF'
dui
wm
echo wm4-b-go
EOF

vgate_setup_python_archive tools/gate/spec-support/live-wm4-paint.pyar setup-01

# HOST PREREQUISITE (fails the gate honestly when missing):
#   bash tools/go/build-gotop.sh   ->  .build/go/GOTOP.ELF
vgate_setup_python_archive tools/gate/spec-support/live-wm4-paint.pyar setup-02

vgate_run A -- --screen '$RUN_DIR/screen' --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-A' --script '$RUN_DIR/script-A.txt' --script2 '$RUN_DIR/s2-A.txt' --script2-after 'top: ready' --script2-delay 20 --script3 '$RUN_DIR/s3-A.txt' --script3-after 'note: ready' --script3-delay 20 --snapshot-after 'wm4-a-go' --script-expect 'wm4-a-go' --timeout 260

vgate_assert A serial-contains 'wnd: rest-alpha=240'
vgate_assert A python-archive tools/gate/spec-support/live-wm4-paint.pyar assert-A-python-01
vgate_assert A snapshot-archive 'snap-A-*.raw' tools/gate/spec-support/live-wm4-paint.pyar assert-A-snapshot-01

vgate_run B -- --screen '$RUN_DIR/screen' --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-B' --script '$RUN_DIR/script-B.txt' --script2 '$RUN_DIR/s2-B.txt' --script2-after 'note: ready' --script2-delay 20 --snapshot-after 'wm4-b-go' --script-expect 'wm4-b-go' --timeout 260

vgate_assert B snapshot-archive 'snap-B-*.raw' tools/gate/spec-support/live-wm4-paint.pyar assert-B-snapshot-01
