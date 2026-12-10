# live-glyphs.spec -- the MIRROR-REGRESSION TRIPWIRE (follow-on to the
#
# ScreenCaptureKit switch, 2026-08-12): the captured framebuffer is decoded
# against the kernel's OWN font8x8.zig glyph table (kernel/src/font8x8.zig),
# normalized from its documented LSB-left source rows, and the text must read
# FORWARD.
#
# Why: the milestone-six pixel gates (live-screen/live-text/live-roadpops)
# assert the evidence shows green-family glyphs over the dark background —

vgate_name live-glyphs "the MIRROR-REGRESSION TRIPWIRE (follow-on to the"

vgate_file script.txt <<'EOF'
echo ROADPOPS
uname
roadpops
EOF

vgate_run 01 -- --screen '$RUN_DIR/gpu-screen' --script '$RUN_DIR/script.txt' --expect "roadpops: armed target=fbtext" --script-expect "roadpops: armed=1" --script-expect-tail 5.0 --timeout 30

# The capture path is host-permission dependent: SCK when Screen Recording
# is granted, the runner's documented cacheDisplay fallback otherwise (the
# view's actual content area — still the gate's pixel evidence). The python
# below notes which path ran; the glyph/tripwire asserts are the contract.
vgate_assert 01 python-archive tools/gate/spec-support/live-glyphs.pyar assert-01-python-01
vgate_assert 01 serial-contains 'roadpops: armed target=fbtext'
# The presents counter is a liveness signal (>=1 since arm); both it and the
# transient dirty flag race with the idle loop's drain cadence — banner +
# prompt batches may drain separately (observed presents=2) or coalesce.
vgate_assert 01 python-archive tools/gate/spec-support/live-glyphs.pyar assert-01-python-02
vgate_assert 01 serial-contains 'text: boot banner presented'
vgate_assert 01 serial-contains 'VirelaiOS - AArch64 firmware-assisted kernel monitor'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/live-glyphs.pyar assert-01-python-03
