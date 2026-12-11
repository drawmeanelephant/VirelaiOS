# live-net-dhcp.spec -- the bounded RFC 2131 client: P1 runs the full
# DISCOVER/OFFER/REQUEST/ACK handshake against the host responder
# (byte-exact client messages in the capture); P2 rides --net-nat with
# the honest dual-branch (bound dynamic lease OR unbound, never faked)
# plus the static-fallback gateway ping.
# Mirrors tools/verify-live-net-dhcp.sh (claim 0351, card N8). The two
# host-side DISCOVER/ACK EREs ride split fixed-substring
# output-contains (only the variable xid hex falls out -- still pinned
# on the guest side + capture); no format extension needed.

vgate_name live-net-dhcp "RFC 2131 handshake + honest NAT observation on VZ"
vgate_fmt boot/src/*.zig kernel/src/*.zig build.zig

vgate_file script-1.txt <<'EOF'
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
net
echo net-dhcp-phase1-ready
EOF

vgate_file script-2.txt <<'EOF'
net dhcp
net dhcp
net dhcp
net dhcp
net dhcp
net
echo net-dhcp-ok
EOF

vgate_file script-nat-1.txt <<'EOF'
net dhcp
net dhcp
net dhcp
net dhcp
net dhcp
net dhcp
net dhcp
net dhcp
net
net ip 192.168.64.5
net arp 192.168.64.1
net arp 192.168.64.1
net ping 192.168.64.1
echo net-dhcp-nat-phase1-ready
EOF

vgate_file script-nat-2.txt <<'EOF'
net arp 192.168.64.1
net ping 192.168.64.1
net
net
echo net-dhcp-nat-ok
EOF

vgate_run P1 -- --net '$RUN_DIR/p1-cap.bin' --net-dhcp-respond 10.0.0.2 --script '$RUN_DIR/script-1.txt' --script2 '$RUN_DIR/script-2.txt' --script2-after 'net-dhcp-phase1-ready' --script-expect 'net-dhcp-ok' --timeout 40
vgate_run P2 -- --net-nat --script '$RUN_DIR/script-nat-1.txt' --script2 '$RUN_DIR/script-nat-2.txt' --script2-after 'net-dhcp-nat-phase1-ready' --script-expect 'net-dhcp-nat-ok' --timeout 40

vgate_assert P1 serial-contains 'net: dhcp bound ip=10.0.0.2 mask=255.255.255.0 gw=10.0.0.1 server=10.0.0.2 lease=3600'
vgate_assert P1 serial-contains 'dhcp=bound,ip=10.0.0.2,mask=255.255.255.0,gw=10.0.0.1,server=10.0.0.2,lease=3600,discover=1,offer=1,request=1,ack=1,nack=0,timeout=0,mal=0'
vgate_assert P1 serial-contains 'net-dhcp-ok'
vgate_assert P1 output-contains "NET-DHCP: answered the guest's DHCP DISCOVER"
vgate_assert P1 output-contains 'with a OFFER for 10.0.0.2 (lease 3600s)'
vgate_assert P1 output-contains "NET-DHCP: answered the guest's DHCP REQUEST"
vgate_assert P1 output-contains 'with a ACK for 10.0.0.2 (lease 3600s)'
vgate_assert P1 output-contains 'net-dhcp-respond: ENABLED (milestone five card N8, claim 0351)'
vgate_assert P1 python-archive tools/gate/spec-support/live-net-dhcp.pyar assert-P1-python-01

vgate_assert P2 serial-contains 'net-dhcp-nat-ok'
vgate_assert P2 output-contains 'net-nat: ENABLED (milestone five card N7, claim 4678)'
vgate_assert P2 python-archive tools/gate/spec-support/live-net-dhcp.pyar assert-P2-python-01
