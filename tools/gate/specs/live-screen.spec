# live-screen.spec -- claim 6053 (milestone six, card G1) class-B
#
# gate: the virtio-gpu TRANSPORT + FRAMEBUFFER observed end to end on real
# VZ — the FIRST NON-BLANK framebuffer the host `--screenshot` channel
# catches.
#
# Mechanism: the runner's `--display`/`--screenshot` flag (OFF by default —
# the default VM is untouched) attaches ONE VZVirtioGraphicsDeviceConfiguration
# with a 1280x720 scanout. The guest's virtio_gpu.zig transport (modern

vgate_name live-screen "claim 6053 (milestone six, card G1) class-B"

vgate_file script.txt <<'EOF'
screen
screen fill 00ff00
screen peek
screen
EOF

vgate_run 01 -- --screen '$RUN_DIR/gpu-screen' --script '$RUN_DIR/script.txt' --expect "gpu: screen filled" --timeout 30

vgate_assert 01 output-contains 'gpu: pre-rearm st=00'
vgate_assert 01 output-contains 'gpu: setup ok scanout=0x0000000000000500x0x00000000000002d0'
vgate_assert 01 output-contains 'screen: did=0x0000000000001050'
vgate_assert 01 output-contains 'screen: feat=0x0000000000000000/0x0000000000000001'
vgate_assert 01 output-contains 'screen: scanout=0x0000000000000500x0x00000000000002d0 enabled=0x0000000000000001'
vgate_assert 01 output-contains 'screen: status=0x000000000000000f rearm=1 setup=1'
vgate_assert 01 output-contains 'screen: status=0x000000000000000f rearm=1 setup=1'
vgate_assert 01 output-contains 'screen fill: fill=0x000000000000ff00 transfer=ok flush=ok'
vgate_assert 01 output-contains 'screen peek: fb=0x00000000'
vgate_assert 01 output-contains 'p1=0x00000000000000ff'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 snapshot-archive 'gpu-screen-*' tools/gate/spec-support/live-screen.pyar assert-01-snapshot-01

