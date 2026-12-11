# live-net-tcp-rto.spec -- the bounded retransmission + timer: Run A
# the black-hole SYN retransmitted autonomously (retx>=2, capture
# holds >=3 byte-identical SYNs); Run B the SYN-ACK clears pending
# (retx=0, exactly one SYN on the wire); Run C the data black hole
# (10 retransmissions, honest abort, eleven byte-identical frames).
# Mirrors tools/verify-live-net-tcp-rto.sh (claim 5357, card N11).

vgate_name live-net-tcp-rto "TCP retransmission timer + bound on VZ"
vgate_fmt boot/src/*.zig kernel/src/*.zig build.zig

vgate_file a1.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
net arp
net tcp connect 10.0.0.2 9999
net
echo n11a-phase1-ready
EOF

vgate_file a2.txt <<'EOF'
net tcp
net
echo n11a-done
EOF

vgate_file b1.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
net arp
net tcp connect 10.0.0.2 9999
net
echo n11b-phase1-ready
EOF

vgate_file b2.txt <<'EOF'
net tcp
net
echo n11b-done
EOF

vgate_file c1.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
net arp
net tcp connect 10.0.0.2 9999
net tcp
net tcp send 5
net
echo n11c-phase1-ready
EOF

vgate_file c2.txt <<'EOF'
net tcp
net
echo n11c-done
EOF

# warm-cold: A,B,C (d) --script2-delay arms the retransmission-timer
#   windows against host wall-clock — a timing budget formed across the
#   freeze is uninterpretable post-restore (ADR 0059 D7(d))
vgate_run A -- --net '$RUN_DIR/a-cap.bin' --net-arp-respond 10.0.0.2 --script '$RUN_DIR/a1.txt' --script2 '$RUN_DIR/a2.txt' --script2-after 'n11a-phase1-ready' --script2-delay 7 --script-expect 'n11a-done' --timeout 120
vgate_run B -- --net '$RUN_DIR/b-cap.bin' --net-tcp-respond 10.0.0.2:9999 --net-arp-respond 10.0.0.2 --script '$RUN_DIR/b1.txt' --script2 '$RUN_DIR/b2.txt' --script2-after 'n11b-phase1-ready' --script2-delay 7 --script-expect 'n11b-done' --timeout 120
# 34 wall-s no longer covers the 33 guest-tick abort at HEAD (guest
# ticks run ~10% slow under host load: 2/2 boots land 9 RTOs in 34 s
# on BOTH harnesses, still established retx=9; same slip explains the
# N10 Run-B retx=8). 48 s restores a solid margin (a 40 s attempt still
# raced the abort past script2's reads); every assertion below is
# byte-identical to legacy.
vgate_run C -- --net '$RUN_DIR/c-cap.bin' --net-tcp-respond 10.0.0.2:9999:handshake --net-arp-respond 10.0.0.2 --script '$RUN_DIR/c1.txt' --script2 '$RUN_DIR/c2.txt' --script2-after 'n11c-phase1-ready' --script2-delay 48 --script-expect 'n11c-done' --timeout 150

vgate_assert A serial-contains 'net tcp: syn retransmitted (1/10)'
vgate_assert A serial-contains 'net tcp: syn retransmitted (2/10)'
vgate_assert A serial-contains 'tcp=syn_sent,peer=10.0.0.2:9999,syn=1,synack=0,ack=0,data_s=0,data_r=0,fin=0,finack=0,rst_s=0,rst_r=0,timedout=0,mal=0,retx=0,abort=0'
vgate_assert A serial-contains 'n11a-done'
vgate_assert A output-contains 'net-arp-respond: ENABLED'
vgate_assert A python-archive tools/gate/spec-support/live-net-tcp-rto.pyar assert-A-python-01

vgate_assert B serial-contains 'net tcp: established (peer=10.0.0.2:9999)'
vgate_assert B serial-contains 'tcp=established,peer=10.0.0.2:9999,syn=1,synack=1,ack=0,data_s=0,data_r=0,fin=0,finack=0,rst_s=0,rst_r=0,timedout=0,mal=0,retx=0,abort=0'
vgate_assert B serial-contains 'tcp=established,peer=10.0.0.2:9999,syn=1,synack=1,ack=1,data_s=0,data_r=0,fin=0,finack=0,rst_s=0,rst_r=0,timedout=0,mal=0,retx=0,abort=0'
vgate_assert B serial-contains 'n11b-done'
vgate_assert B serial-absent 'retransmitted'
vgate_assert B output-contains 'net-tcp-respond: ENABLED (milestone five card N10, claim 7026) + card N11 (claim 5357)'
vgate_assert B python-archive tools/gate/spec-support/live-net-tcp-rto.pyar assert-B-python-01

vgate_assert C serial-contains 'net tcp: ack sent (ack=0x12345679, 54 bytes)'
vgate_assert C serial-contains 'tcp=established,peer=10.0.0.2:9999,syn=1,synack=1,ack=1,data_s=1,data_r=0,fin=0,finack=0,rst_s=0,rst_r=0,timedout=0,mal=0,retx=0,abort=0'
vgate_assert C serial-contains 'net tcp: data retransmitted (1/10)'
vgate_assert C serial-contains 'net tcp: data retransmitted (10/10)'
vgate_assert C serial-contains 'net tcp: retransmission limit reached (10) — connection aborted'
vgate_assert C serial-contains 'tcp=idle,peer=0.0.0.0:0,syn=1,synack=1,ack=1,data_s=1,data_r=0,fin=0,finack=0,rst_s=0,rst_r=0,timedout=0,mal=0,retx=10,abort=1'
vgate_assert C serial-contains 'net tcp: no connection (net tcp connect <addr> <port>)'
vgate_assert C serial-contains 'n11c-done'
vgate_assert C output-contains 'net-tcp-respond mode: handshake-only (card N11)'
vgate_assert C python-archive tools/gate/spec-support/live-net-tcp-rto.pyar assert-C-python-01
