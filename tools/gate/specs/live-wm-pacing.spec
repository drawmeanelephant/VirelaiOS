# live-wm-pacing.spec — live measurement of desktop frame cadence and input latency.
# In WM mode the 1 Hz COMPOSITE_TICK is only the heartbeat; presents are driven by the WM's
# REQUEST_PRESENT once a seat is registered.
# Latency is split into input->REQUEST_PRESENT and REQUEST_PRESENT->transfer/flush because the
# halves have different owners. This gate proves the instrument is live and sane; it does not freeze
# unmeasured performance values as thresholds.

vgate_name live-wm-pacing "M53 card 1: measured present cadence + input latency on VZ"
vgate_share seed
# The custom-virtio INPUT queue (the headless-safe pointer transport) is
# SPIKE-gated, exactly like live-wnd-server run 02.
vgate_runner_flags -Xswiftc -DSPIKE
vgate_setup_python_archive tools/gate/spec-support/common.pyar seed-m91-presentation-trace

vgate_file script.txt <<'EOF'
wm
wnd start
EOF

# Dumped after the burst has had time to land: the `wm` row carries the
# rate window and both latency aggregates, and the `timer` row carries the
# heartbeat counters the deadline overlay shares a comparator with
# (M170f #3040).
vgate_file script2.txt <<'EOF'
wm
timer
echo pacing-done
EOF

# ONE headless boot with WND.BIN registered, then a pointer burst.
#
# `--pointer-virtio` injects one HID report per step over the cv-input queue;
# each report becomes one kind-19 pointer sample fanned to the WM
# (`fan_pointer`), which is the LEFT edge of the latency sample. The WM
# answering with REQUEST_PRESENT is the right edge. Steps pace at 2.5 s, so
# 8 steps is a 20 s burst; script2 fires 30 s after `wnd: registered`, i.e.
# comfortably after the burst. The distinct positions matter: a repeated
# coordinate is a sample the WM may coalesce away, which would under-count
# the samples this gate is counting.
vgate_run 01 -- --screen '$RUN_DIR/screen' --via-virtio --cvc-snap \
    --script '$RUN_DIR/script.txt' \
    --pointer-virtio '180,180;340,180;500,180;660,180;820,180;180,360;340,360;500,360' \
    --pointer-virtio-after 'wnd: registered' \
    --script2 '$RUN_DIR/script2.txt' --script2-after 'wnd: registered' --script2-delay 30 \
    --script-expect 'pacing-done' --timeout 260

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'wnd: registered'
vgate_assert 01 serial-contains 'wm: registered pid='
vgate_assert 01 serial-contains 'wm: rate window_ms='
vgate_assert 01 serial-contains 'pacing-done'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'owner=shim seat=1'
vgate_assert 01 serial-absent 'captured=0'
vgate_assert 01 serial-absent 'm91: trace ERROR'

# The instrument is live, tied to a real input burst, and physically sane.
# Deliberately loose: the observed VALUES are the finding (reported on #1247),
# and a tightened bound belongs in the follow-up card that fixes the cadence.
vgate_assert 01 python-archive tools/gate/spec-support/live-wm-pacing.pyar assert-01-python-01
