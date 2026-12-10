# live-wm4-paint.spec -- M32 WM4 (Lane 1, #707): WM rest policy blends unfocused, focused pure
#
# The two clients are Go apps now (NOTE.ELF since M66c, GOTOP.ELF since M71g
# #1566), and both paint their page with `theme.Current.Bg` — 0x182026, the
# value M69c pinned onto the Zig table. The background behind them is NOT a
# seat desktop: with a tab hosted the seat paints no desktop (seat.go keeps the
# blank desktop for the empty strip), so 0x101418 shows through — the kernel's
# own boot/text fill (kernel/src/text.zig bg_rgb).
#
# RE-PINNED BY MEASUREMENT in M71g. This spec's two focused-window
# expectations still read 0x101418 "NOTE.ELF's own palette" as M66c (#1445,
# d60c340a) pinned them — but M69c/c2 (a8b9aca7) moved NOTE off its local
# palette onto the token table, so the focused client has read 0x182026 ever
# since while nobody re-ran this spec. Both runs below failed on that stale
# byte when M71g touched them; the values now asserted are the ones the
# captures carry, plus a background control pixel that the old form lacked
# (0x182026 is also what the seat would paint for an empty strip, so "the rect
# is a window, not a blank desktop" needs the 0x101418 control to be an
# assertion at all).
#
# The MOVE side was unchanged and still holds: the kernel blits the unfocused
# window's OWN content at rest-alpha 240 (driving_award.zig client_alpha +
# blit_rect_alpha), so 0x182026 over 0x101418 lands on (23,31,37).
#
# HOST PREREQUISITE: bash tools/go/build-note.sh -> .build/go/NOTE.ELF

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
