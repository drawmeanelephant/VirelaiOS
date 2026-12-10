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

# the splash-to-seat handoff
# Headless boots (no gpu) and a seat that binds inside the bound (seed-share runs: go-dogfood)
# never print the timeout line — the handoff there is silent by design.
# This run is share mode `none` — the seat program is not on the share — so no seat can register
# and the timeout MUST fire.

vgate_file script.txt <<'EOF'
echo ROADPOPS
uname
roadpops
EOF

vgate_run 01 -- --screen '$RUN_DIR/gpu-screen' --script '$RUN_DIR/script.txt' --expect "roadpops: armed target=fbtext" --timeout 30

vgate_assert 01 output-contains 'roadpops: armed target=fbtext'
vgate_assert 01 output-contains 'capture path:'
# Every capture must be the composited SCK window, never the offscreen cacheDisplay render.
vgate_assert 01 python-archive tools/gate/spec-support/common.pyar report-capture-compositor-path
vgate_assert 01 output-contains 'roadpops: armed target=fbtext'
vgate_assert 01 output-contains 'text: boot banner presented'
vgate_assert 01 output-contains 'roadpops: armed='
vgate_assert 01 output-contains 'VirelaiOS - AArch64 firmware-assisted kernel monitor'
vgate_assert 01 output-contains 'ROADPOPS'
vgate_assert 01 output-contains 'VirelaiOS aarch64'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 snapshot-archive 'gpu-screen-*' tools/gate/spec-support/live-roadpops.pyar assert-01-snapshot-01

vgate_assert 01 serial-contains 'wm: autostart gotabwm'
vgate_assert 01 serial-contains 'not on the share (shim compositing)'
vgate_assert 01 serial-contains 'splash: seat present not observed within 3s, continuing with Road Pops'
vgate_assert 01 python-archive tools/gate/spec-support/live-roadpops.pyar assert-01-python-02
