# live-text.spec -- claim 3194 (milestone six, card G2) class-B gate:
#
# FRAMEBUFFER TEXT observed end to end on real VZ — the machine now boots
# to WORDS on the screen, painted by kernel/src/text.zig (the fixed BSS
# 8x8 bitmap font) on top of G1's virtio-gpu framebuffer.
#
# Mechanism: the runner's `--display`/`--screenshot` flag (OFF by default —
# the default VM is untouched) attaches ONE VZVirtioGraphicsDeviceConfiguration
# with a 1280x720 scanout. The guest boots, G1's virtio_gpu.zig sets up the

vgate_name live-text "claim 3194 (milestone six, card G2) class-B gate:"

vgate_file script.txt <<'EOF'
text
EOF

vgate_run 01 -- --screen '$RUN_DIR/gpu-screen' --script '$RUN_DIR/script.txt' --expect "text: boot banner presented" --timeout 30

vgate_assert 01 output-contains 'gpu: pre-rearm st=00'
# Screen Recording permission is host-local policy — on hosts without it
# the runner's cacheDisplay path still renders the view's real content
# area; the pixel asserts below are the actual contract.
vgate_assert 01 output-contains 'capture path:'
# Legacy: `if grep -q "capture path: cacheDisplay fallback" ...; then fail`
# — every capture must be the composited SCK window, never the offscreen
# render. No output-absent kind exists, so the absence rides the python
# hook over the run output (RUN_DIR/run-<tag>.out).
vgate_assert 01 python-archive tools/gate/spec-support/common.pyar report-capture-compositor-path
vgate_assert 01 output-contains 'gpu: pre-rearm st=00'
vgate_assert 01 output-contains 'text: boot banner presented'
vgate_assert 01 output-contains 'text: rows=90 cols=160 cell=8x8'
vgate_assert 01 output-contains 'VirelaiOS - AArch64 firmware-assisted kernel monitor'
vgate_assert 01 output-contains 'virelai> '
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 snapshot-archive 'gpu-screen-*' tools/gate/spec-support/live-text.pyar assert-01-snapshot-01

