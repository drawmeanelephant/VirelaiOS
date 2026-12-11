# live-net-dhcp-autonomous.spec -- the lease lifecycle advances from
# the shell idle loop with NOBODY typing `net dhcp` after phase 1:
# phase 2 is a marker + report only, yet the T1 renew (refused) and
# T2 rebind (ACKed) still fire. Same wire shape as the N9 renew gate.
# Mirrors tools/verify-live-net-dhcp-autonomous.sh (issue #119).

vgate_name live-net-dhcp-autonomous "idle-loop DHCP renewal with no typed commands on VZ"
vgate_fmt boot/src/*.zig kernel/src/*.zig build.zig

vgate_file p1.txt <<'EOF'
net dhcp
net dhcp
net dhcp
net dhcp
net dhcp
net dhcp
net dhcp
net dhcp
net dhcp
net dhcp
net dhcp
net dhcp
net arp 10.0.0.2
echo dhcp-auto-phase1-ready
EOF

vgate_file p2.txt <<'EOF'
echo dhcp-auto-p2
net
echo dhcp-auto-done
EOF

vgate_run 01 -- --net '$RUN_DIR/cap.bin' --net-dhcp-respond 10.0.0.2:100 --net-arp-respond 10.0.0.2 --net-dhcp-respond-norenew --script '$RUN_DIR/p1.txt' --script2 '$RUN_DIR/p2.txt' --script2-after 'dhcp-auto-phase1-ready' --script2-delay 92 --script-expect 'dhcp-auto-done' --timeout 220

vgate_assert 01 serial-contains 'net: dhcp bound ip=10.0.0.2 mask=255.255.255.0 gw=10.0.0.1 server=10.0.0.2 lease=100'
vgate_assert 01 serial-contains 'renew=1,rebind=1,renewed=1,expired=0'
vgate_assert 01 serial-contains 'dhcp-auto-done'
vgate_assert 01 output-contains 'net-dhcp-respond: ENABLED (milestone five card N8, claim 0351) + card N9 (claim 9489)'
vgate_assert 01 output-contains 'net-arp-respond: ENABLED'
vgate_assert 01 output-contains 'net-dhcp-respond-norenew: ENABLED'
vgate_assert 01 output-contains "NET-DHCP: refused the guest's unicast RENEWING REQUEST"
vgate_assert 01 python-archive tools/gate/spec-support/live-net-dhcp-autonomous.pyar assert-01-python-01
