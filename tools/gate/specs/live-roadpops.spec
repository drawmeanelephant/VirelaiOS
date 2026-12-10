# live-roadpops.spec -- claim 1574 (milestone six, card G3) class-B
#
# gate: ROAD POPS live on real VZ — the boot TERMINAL renders on the
# screen. The evidence PNGs come from ScreenCaptureKit (the runner matches
# its own window by ID and captures the composited window — pixel-identical
# to `--display`, title bar cropped) with a cacheDisplay fallback when
# Screen Recording permission (TCC) is not granted; the runner's log
# prints which path produced each capture. The M1.5 console
# (line editor, tokenizer, command registry,

vgate_name live-roadpops "claim 1574 (milestone six, card G3) class-B"

# --- M76a (#1674): the splash-to-seat handoff --------------------------------
# The splash frame HOLDS the scanout from render_splash until either the seat
# binds the scanout (silent one-frame handoff — the go-dogfood chain carries
# that half: `wm: autostart gotabwm (settings wm=gotabwm)` ->
# `gotabwm: registered` -> `gotabwm: seat-taken`) or THE BOUND expires:
# splash_bound_ticks = 3 timer ticks (1 Hz) after driving_award.splash_eval's
# first idle evaluation (kernel/src/driving_award.zig — the bound is asserted
# here, not tuned by feel). This run is share mode `none` — the seat program
# is not on the share — so no seat can register and the timeout MUST fire.
# Marker chain, in order, all on serial:
#
#   roadpops: armed target=fbtext               boot: splash pushed, hold on
#   text: boot banner presented                 idle #1: the tee's first
#                                               present — composed, held OFF
#                                               the scanout (fbtext writes
#                                               land in the fb, not the screen)
#   wm: autostart gotabwm: ... not on the share idle #1: the seat question
#                                               resolves — no seat can come
#   splash: seat present not observed within    <= bound after idle #1: the
#           3s, continuing with Road Pops        hold releases, honestly
#
# The snapshot below then decodes the NEWEST gpu-screen-* (the run's
# --timeout 30 outlives the fixed 5/10/15 s captures, so that is -15s):
# the terminal must own the screen again — banner AND live session glyphs —
# proving no splash residue survived the bound. Headless boots (no gpu) and
# a seat that binds inside the bound (seed-share runs: go-dogfood) never
# print the timeout line — the handoff there is silent by design.

vgate_file script.txt <<'EOF'
echo ROADPOPS
uname
roadpops
EOF

vgate_run 01 -- --screen '$RUN_DIR/gpu-screen' --script '$RUN_DIR/script.txt' --expect "roadpops: armed target=fbtext" --timeout 30

vgate_assert 01 output-contains 'roadpops: armed target=fbtext'
# Screen Recording permission is host-local policy — on hosts without it
# the runner's cacheDisplay path still renders the view's real content
# area, and the pixel/frame asserts below are the actual contract.
vgate_assert 01 output-contains 'capture path:'
# Legacy: `if grep -q "capture path: cacheDisplay fallback" ...; then fail`
# — every capture must be the composited SCK window, never the offscreen
# render. No output-absent kind exists, so the absence rides the python
# hook over the run output (RUN_DIR/run-<tag>.out).
vgate_assert 01 python-archive tools/gate/spec-support/live-roadpops.pyar assert-01-python-01
vgate_assert 01 output-contains 'roadpops: armed target=fbtext'
vgate_assert 01 output-contains 'text: boot banner presented'
vgate_assert 01 output-contains 'roadpops: armed='
vgate_assert 01 output-contains 'VirelaiOS - AArch64 firmware-assisted kernel monitor'
vgate_assert 01 output-contains 'ROADPOPS'
vgate_assert 01 output-contains 'VirelaiOS aarch64'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 snapshot-archive 'gpu-screen-*' tools/gate/spec-support/live-roadpops.pyar assert-01-snapshot-01

# M76a (#1674): the seatless share printed the autostart miss AND the
# bounded-timeout line — the hold released honestly instead of hanging.
vgate_assert 01 serial-contains 'wm: autostart gotabwm'
vgate_assert 01 serial-contains 'not on the share (shim compositing)'
vgate_assert 01 serial-contains 'splash: seat present not observed within 3s, continuing with Road Pops'
# The handoff ORDER chain: armed -> banner-present -> autostart-miss ->
# timeout-line, each strictly after the last, straight from the serial log.
vgate_assert 01 python-archive tools/gate/spec-support/live-roadpops.pyar assert-01-python-02

