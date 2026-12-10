# live-wm-pacing.spec -- M53 card 1 (#1247): what the desktop's frame cadence
# and input latency ACTUALLY are, measured rather than assumed.
#
# The question this gate exists to answer: in WM mode the kind-18
# COMPOSITE_TICK is 1 Hz (timer.zig `period_ns`), but `pointer_tick` returns
# early once a seat is registered and the present is the WM's own
# REQUEST_PRESENT — so 1 Hz is the HEARTBEAT, not necessarily the cadence.
# Nothing bounded either the rate or the latency before this card.
#
# The latency is measured in its two halves, because they have different
# owners: input sample -> REQUEST_PRESENT (the WM's loop turn) and
# REQUEST_PRESENT -> transfer+flush complete (the kernel + GPU cost). The
# `wm` monitor row reports both, plus the present and tick rates side by side.
#
# This gate proves the INSTRUMENT is live and sane on real hardware. The
# measured VALUES are the card's finding and are reported on the issue, not
# frozen here as a threshold nobody has justified.

vgate_name live-wm-pacing "M53 card 1: measured present cadence + input latency on VZ"
vgate_share seed
# The custom-virtio INPUT queue (the headless-safe pointer transport) is
# SPIKE-gated, exactly like live-wnd-server run 02.
vgate_runner_flags -Xswiftc -DSPIKE
vgate_setup_python_archive tools/gate/spec-support/live-wm-pacing.pyar setup-01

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
