# live-input.spec -- USB XHCI keyboard input on VZ (classic synthesized + custom-virtio)

vgate_name live-input "USB XHCI keyboard input on VZ (claim 6050 + 9588 + M221c vsock-input)"
vgate_share seed-virtiofs
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
echo i3-serial-ok
EOF

vgate_file script-virtio.txt <<'EOF'
echo i3-virtio-pre
EOF

vgate_setup_python_archive tools/gate/spec-support/live-input.pyar setup-01

vgate_file script-vsock-input.txt <<'EOF'
vsock input
vsock ctl frobnicate
echo vsock-input-ready
EOF

vgate_file script-vsock-nokey.txt <<'EOF'
vsock input
echo vsock-input-nokey-done
EOF

# --- Phase 1: synthesized NSEvent input ---
# Real pointer input is a human acceptance check: the untrusted NSEvent
# pointer route is not a USB delivery proof (see hardware-contract.md).
vgate_run A -- \
    --input --display \
    --script '$RUN_DIR/script.txt' \
    --input-string "input"$'\n' --input-string-after "userspace: el0=1" \
    --script-expect "input: armed=" \
    --timeout 70

vgate_assert A serial-contains "input: armed"
vgate_assert A serial-contains "events=6"
vgate_assert A serial-absent "[EXC] parking:"
vgate_assert A serial-count "input: usb consumed slot=0x0000000000000001 len=0x0000000000000008" 6
vgate_assert A serial-absent "cvspike: q3 armed"
vgate_assert A python-archive tools/gate/spec-support/live-input.pyar assert-A-python-01

# --- Phase 2: custom-virtio INPUT queue ---
vgate_run B -- \
    --via-virtio \
    --script '$RUN_DIR/script-virtio.txt' \
    --input-string "input"$'\n' --input-string-after "i3-virtio-pre" \
    --script-expect "input: armed=" \
    --timeout 90

vgate_assert B serial-contains "input: armed"
vgate_assert B serial-contains "events=6"
vgate_assert B serial-absent "[EXC] parking:"
vgate_assert B output-contains "KEY-SEQ"
vgate_assert B serial-absent "input: usb consumed"

# More than 15 native reports crosses the transfer-ring Link TRB boundary.
vgate_run C -- \
    --input --display \
    --script '$RUN_DIR/script.txt' \
    --input-string "echo m91-usb-wrap"$'\n'"input"$'\n' \
    --input-string-after "userspace: el0=1" \
    --script-expect "input: armed=" \
    --timeout 160

vgate_assert C serial-contains "m91-usb-wrap"
vgate_assert C serial-contains "events=24"
vgate_assert C serial-count "input: usb consumed slot=0x0000000000000001 len=0x0000000000000008" 24
vgate_assert C serial-absent "cvspike: q3 armed"
vgate_assert C serial-absent "[EXC] parking:"
vgate_assert C python-archive tools/gate/spec-support/live-input.pyar assert-C-python-01

# --- Phase D: authenticated saveable vsock input, parallel to custom queue 3 ---
# `input\n` first proves ordinary keyboard decode (the command runs; because
# scripted input is continuous, later key reports may already count by then);
# the rest of the same injected stream types `vsock input status`, so the guest's own
# fixed-frame counters are observable without any host backdoor. The ctl
# command in the boot script overlaps the long-lived input session and
# proves the two authenticated services coexist on one socket device.
vgate_run D -- \
    --vsock --vsock-ctl --vsock-input \
    --script '$RUN_DIR/script-vsock-input.txt' \
    --input-string "input"$'\n'"vsock input status"$'\n' --input-string-after "vsock-input: armed" \
    --script-expect "vsock-input: armed frames=" \
    --timeout 140

vgate_assert D output-contains "VSOCK-INPUT: host listener armed port=1210"
vgate_assert D output-contains "VSOCK-INPUT: authed"
vgate_assert D serial-contains "vsock-input: armed port=1210"
vgate_assert D serial-contains "vsock-input: authed"
vgate_assert D serial-contains "vsock-ctl: authed"
vgate_assert D serial-contains "code=unknown_verb"
vgate_assert D serial-contains "malformed=0 dropped=0"
vgate_assert D serial-absent "input: usb consumed"
vgate_assert D serial-absent "cvspike: q3 armed"
vgate_assert D serial-absent "[EXC] parking:"
vgate_assert D python-archive tools/gate/spec-support/live-input.pyar assert-D-python-01

# Fail-closed posture: a valid share without the vsock-input row arms no
# listener, and the guest refuses before connecting.
vgate_run nokey -- \
    --vsock --vsock-input --virtio-fs '$RUN_DIR/nokey-share' \
    --script '$RUN_DIR/script-vsock-nokey.txt' --script-expect 'vsock-input-nokey-done' \
    --timeout 90

vgate_assert nokey output-contains "VSOCK-INPUT: refuse no_credential"
vgate_assert nokey serial-contains "vsock-input: refuse no_credential"
vgate_assert nokey serial-absent "vsock-input: authed"
vgate_assert nokey serial-absent "[EXC] parking:"
