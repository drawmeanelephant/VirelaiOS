# live-input-depth.spec -- audit follow-up (issue #117) class-B gate:
#
# the multi-TRB interrupt-IN depth re-test. The keyboard must deliver a typed
# command byte-exact with dropped=0 on the depth-8 arming.
#
# Background (issue #117 / claim 6050): I3 concluded "single-TRB arming is
# the correct shape" because a multi-TRB depth (8) experiment "wrapped the
# transfer ring at the 8th report and dropped everything after". That
# experiment ran against the PRE-U2 xhci_arm_intr, which computed the

vgate_name live-input-depth "audit follow-up (issue #117) class-B gate + M221c vsock-input depth:"
vgate_share seed-virtiofs
# SPIKE compiles the shared fixed-record injector used by both input wires;
# no custom-virtio device is armed unless a run asks for one.
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
echo depth-serial-ok
EOF

vgate_setup_python <<'PY'
import os
share = os.environ.get("VG_SHARE") or os.path.join(os.environ["RUN_DIR"], "share")
open(os.path.join(share, "SECRETS.TXT"), "w").write(
    "#v1\nvsock-input\t0\t" + "5a" * 32 + "\n"
)
print("staged vsock-input credential")
PY

vgate_file script-vsock.txt <<'EOF'
vsock input
echo vsock-depth-ready
EOF

vgate_run 01 -- --input --display --script '$RUN_DIR/script.txt' --input-chords "e,c,h,o,space,f,a,s,t,o,k,return,i,n,p,u,t,return" --input-chords-after "userspace: el0=1" --input-chords-delay 2.0 --script-expect "input: armed=1 fifo=0/64 dropped=0 events=18" --timeout 130

vgate_assert 01 serial-contains 'input: armed'
vgate_assert 01 serial-contains 'fastok'
vgate_assert 01 serial-contains 'dropped=0'
vgate_assert 01 serial-contains 'events=18'
vgate_assert 01 serial-contains 'kb-usage=0x28 kb-byte=0xa'
vgate_assert 01 serial-contains 'depth-serial-ok'
vgate_assert 01 serial-absent '[EXC] parking:'

# Parallel depth leg: the same multi-report typed command rides the bounded
# authenticated vsock-input stream rather than the USB interrupt-IN path.
# Twenty-four chord characters are forty-eight fixed keyboard frames, exercising
# FIFO ordering/backpressure without dropping bytes.
vgate_run vsock -- \
    --vsock --vsock-input \
    --script '$RUN_DIR/script-vsock.txt' \
    --input-chords "e,c,h,o,space,v,s,o,c,k,d,e,p,t,h,o,k,return,i,n,p,u,t,return" \
    --input-chords-after "vsock-input: armed" --input-chords-delay 2.0 \
    --script-expect "input: armed=0 fifo=0/64 dropped=0 events=24" --timeout 150

vgate_assert vsock output-contains "VSOCK-INPUT: authed"
vgate_assert vsock serial-contains "vsock-input: authed"
vgate_assert vsock serial-contains "vsockdepthok"
vgate_assert vsock serial-contains "input: armed"
vgate_assert vsock serial-contains "dropped=0"
vgate_assert vsock serial-contains "events=24"
vgate_assert vsock serial-absent "input: usb consumed"
vgate_assert vsock serial-absent "[EXC] parking:"
