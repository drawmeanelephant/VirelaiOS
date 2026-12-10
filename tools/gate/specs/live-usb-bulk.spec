# live-usb-bulk.spec -- M43 U1+U6: XHCI bulk engine + runner --usb-msd flag
#
# The first consumer of the bulk transfer engine is the raw probe itself:
# `usb bulk probe <bytes>` sends one bulk OUT with the given payload and one
# bulk IN, printing completion codes + the bytes received. The evidence is
# the wire's honest behavior — what the emulated mass-storage device does
# with arbitrary bulk bytes is recorded verbatim (the [observed] rows for
# docs/hardware-contract.md). Run 01 boots with ONLY the MSD attached (no
# --input): the bulk-only boot proves the engine end to end and the HID-only
# input arm. Run 02 boots MSD + keyboard + pointer: the HID paths report
# their usual enumeration/armed lines (the zero-regression proof — the MSD
# lives on a second controller the guest's single-controller driver doesn't
# probe; [observed]).

vgate_name live-usb-bulk "M43 U1+U6: XHCI bulk engine probe over --usb-msd"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script1.txt <<'EOF'
usb bulk
echo rx-usb-state
usb bulk probe 55 41 41 42 43
echo rx-usb-probe
usb devices
echo rx-usb-bulk
EOF

vgate_file script2.txt <<'EOF'
usb devices
usb bulk
echo rx-usb-bulk-input
EOF

vgate_setup_python_archive tools/gate/spec-support/common.pyar usb-fat32-disk-setup

# Run 01: bulk-only boot (no --input). The probe boot for the bulk engine.
vgate_run 01 -- --display --screen '$RUN_DIR/gpu-screen' --script '$RUN_DIR/script1.txt' --script-after "virelai>" --usb-msd '$RUN_DIR/msd.img' --timeout 90

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
# The MSD enumerated as a third XHCI device with a bulk pair (the [observed]
# rows: the exact vid/pid/class + maxpkt the VZ emulation presents land in
# docs/hardware-contract.md from this gate's evidence).
vgate_assert 01 serial-contains 'usb bulk: devices='
vgate_assert 01 serial-contains 'bulk=yes'
vgate_assert 01 serial-contains 'xhci: bulk cfg out ep='
# The raw probe: the OUT/IN completion codes + received bytes, verbatim
# from the wire (no protocol above the engine in U1).
vgate_assert 01 serial-contains 'usb bulk probe: OUT cc='
vgate_assert 01 serial-contains 'usb bulk probe: IN cc='
vgate_assert 01 serial-contains 'rx-usb-probe'
# No HID device attached: the input arm must be skipped honestly (the
# bulk-only boot) — and the HID enumeration absent.
vgate_assert 01 serial-absent 'input: armed'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-contains 'rx-usb-bulk'

# Run 02: MSD + keyboard + pointer. [observed, U1 run-02]: VZ gives the MSD
# its OWN XHCI controller (the HID configs don't conform to
# VZUSBDeviceConfiguration, so they can't join usbDevices) — the guest's
# single-controller driver probes the HID controller (ports 9/10) and never
# sees the MSD. Run 02 is therefore the HID zero-regression proof: the
# usual enumeration/armed lines with the second controller present.
vgate_run 02 -- --display --screen '$RUN_DIR/gpu-screen-2' --script '$RUN_DIR/script2.txt' --script-after "virelai>" --input --usb-msd '$RUN_DIR/msd.img' --timeout 90

vgate_assert 02 serial-contains 'usb: enumerated='
vgate_assert 02 serial-contains 'input: armed'
vgate_assert 02 serial-absent 'bulk=yes'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-contains 'rx-usb-bulk-input'
