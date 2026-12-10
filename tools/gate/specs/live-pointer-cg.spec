# live-pointer-cg.spec -- milestone eight card U4 (claim 4993) CG
#
# follow-on (claim 3692) class-B gate: the CGEventPost pointer route drives
# pointer reports + click-to-focus, GATED on Accessibility trust.

vgate_name live-pointer-cg "milestone eight card U4 (claim 4993) CG"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

cat > /tmp/virelaios-trust-probe.swift <<'EOF'
import ApplicationServices
import CoreGraphics
print(CGPreflightPostEventAccess() && AXIsProcessTrusted() ? "1" : "0")
EOF
TRUST="$(swift /tmp/virelaios-trust-probe.swift 2>/dev/null | tail -1 || echo 0)"
rm -f /tmp/virelaios-trust-probe.swift

if [ "$TRUST" != "1" ]; then
    vgate_note "SKIP: no Accessibility trust -- the CG pointer route needs it"
    vgate_run 01 -- --timeout 1
    vgate_allow_rc 01 0 1
    vgate_assert 01 serial-absent '[EXC] parking:'
else
    vgate_file pointer-cg-script.txt <<'EOF'
dui
exec WINLOOP.BIN
dui
echo pointer-cg-ready
EOF

    PTR_SEQ="960,100;960,100,c;200,150;200,150,c;640,600;640,600,c"

    vgate_run 01 -- \
        --input --display \
        --script '$RUN_DIR/pointer-cg-script.txt' \
        --screen '$RUN_DIR/pointer-cg-screen' --screenshot-after "pointer-cg-ready" \
        --pointer "$PTR_SEQ" --pointer-after "winloop: present ok" --pointer-route cg \
        --timeout 240

    vgate_assert 01 serial-contains 'pointer-cg-ready'
    vgate_assert 01 serial-contains 'dui: pointer focus='
    vgate_assert 01 serial-contains 'ptr-reports='
    vgate_assert 01 serial-absent '[EXC] parking:'
    vgate_assert 01 snapshot-archive 'pointer-cg-screen-after.png' tools/gate/spec-support/live-pointer-cg.pyar assert-01-snapshot-01
fi
