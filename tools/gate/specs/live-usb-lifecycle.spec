# live-usb-lifecycle.spec -- M43 U4 (issue #1035): honest device lifecycle
#
# The runner attaches USB devices statically at boot (no host-side hotplug
# exists in the flag set), so lifecycle honesty is a guest-side contract
# proven by runner-sequenced serial commands: a bulk-only boot probes the
# MSD (usable), `usb detach` quiesces it (observed), a second probe fails
# on the clean error path (asserted, not inferred), `usb rescan` reattaches
# it (observed), and a third probe is byte-exact again (usable). A second
# HID-only boot proves the rescan leaves the keyboard/pointer paths alone.

vgate_name live-usb-lifecycle "M43 U4: honest device lifecycle (detach/rescan) over --usb-msd"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script1.txt <<'EOF'
usb msc probe
usb detach
usb msc probe
usb rescan
usb msc probe
usb devices
usb bulk
echo rx-usb-lifecycle
EOF

vgate_file script2.txt <<'EOF'
usb devices
usb rescan
usb devices
echo rx-usb-lifecycle-hid
EOF

vgate_setup_python_archive tools/gate/spec-support/live-usb-lifecycle.pyar setup-01

# Run 01: bulk-only boot (no --input). Detach -> clean error -> rescan ->
# usable again, all sequenced mid-run over serial.
vgate_run 01 -- --script '$RUN_DIR/script1.txt' --script-after "virelai>" --usb-msd '$RUN_DIR/msd.img' --timeout 120

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
# Usable before detach: TUR + INQUIRY + capacity + byte-exact write/read-back.
vgate_assert 01 serial-contains 'usb msc: dev slot=1 tur_status=0 tur_ok=1 tur_stage=none'
vgate_assert 01 serial-contains 'usb msc: capacity ok=1 last_lba=16383 block_len=512'
# Detach observed (administrative quiesce of the bulk device).
vgate_assert 01 serial-contains 'usb detach: slot=1 port=1 ok=1'
# The clean error path, asserted not inferred: the probe refuses honestly.
vgate_assert 01 serial-contains 'usb msc: no bulk-capable device'
# Rescan observed: the quiesced entry reattaches (port still connected).
vgate_assert 01 serial-contains 'usb rescan: added=0 removed=0 reattached=1 count=1 rescans=1'
# Usable after rescan: TWO byte-exact probes prove the reattached device
# serves I/O again (one before detach, one after).
vgate_assert 01 serial-count 'write_ok=1 read_ok=1 diff=0 ok=1' 2
vgate_assert 01 serial-contains 'rx-usb-lifecycle'
vgate_assert 01 serial-absent 'input: armed'
vgate_assert 01 serial-absent '[EXC] parking:'

# Run 02: HID-only boot (no --usb-msd). Rescan disturbs nothing: the two HID
# devices enumerate, the rescan reports no delta, the input FIFO stays armed.
vgate_run 02 -- --input --display --script '$RUN_DIR/script2.txt' --script-after "virelai>" \
    --input-chords "i,n,p,u,t,return" --input-chords-after "rx-usb-lifecycle-hid" --chords-view \
    --script-expect "input: armed=" --timeout 90

vgate_assert 02 serial-contains 'usb: enumerated='
vgate_assert 02 serial-contains 'input: armed'
vgate_assert 02 serial-contains 'usb rescan: added=0 removed=0 reattached=0 count=2 rescans=1'
vgate_assert 02 serial-contains 'rx-usb-lifecycle-hid'
vgate_assert 02 serial-absent 'bulk=yes'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-contains 'events=6'
vgate_assert 02 serial-count 'input: usb consumed slot=0x0000000000000001 len=0x0000000000000008' 6
# The seeded share attaches custom virtio too; --chords-view explicitly
# forces these keystrokes through USB rather than that available INPUT queue.
vgate_assert 02 output-contains '--chords-view forces the view path'
