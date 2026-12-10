# live-net-tcp.spec -- the bounded RFC 793 client: Run A the full
# lifecycle + reset against the host responder (9-frame byte-exact
# capture walk); Run B the black-hole connect timeout; Run C the
# real-NAT observation (gateway RSTs the SYN on this host); Run D
# (M99h, #2186) the same lifecycle against the :options responder --
# SYN-ACK at data offset 10 (MSS 1460 + SACK-permitted + WS + TS) and
# data/FIN at data offset 8 (NOP+NOP+TS), the real-peer wire shape the
# option parser must walk.
# Mirrors tools/verify-live-net-tcp.sh (claim 7026, card N10). The
# VIRELAI_NET_TCP_RUNS skip knob is not ported (default A,B,C always
# runs -- document if a host's NAT drops instead of RSTing).

vgate_name live-net-tcp "RFC 793 lifecycle + timeout + NAT observation on VZ"
# M135c (#2765): the share arms seed + SPIKE so runs E/F stage GOHTTPD.ELF
# (and GONETSTAT.ELF for the slot-drain evidence) — runs A-D are unchanged.
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_fmt boot/src/*.zig kernel/src/*.zig build.zig

vgate_setup_python_archive tools/gate/spec-support/live-net-tcp.pyar setup-01

vgate_file a1.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
net arp
net tcp connect 10.0.0.2 9999
net tcp
net tcp send 5
net tcp
net tcp recv
net tcp close
net tcp
net tcp connect 10.0.0.2 9999
net tcp
net tcp reset
echo n10a-done
net
EOF

vgate_file b1.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
net arp
net tcp connect 10.0.0.2 9999
net
echo n10b-phase1-ready
EOF

vgate_file b2.txt <<'EOF'
net tcp
net
echo n10b-done
EOF

vgate_file c1.txt <<'EOF'
net ip 192.168.64.5
net arp 192.168.64.1
echo n10c-phase1-ready
EOF

vgate_file c2.txt <<'EOF'
net arp 192.168.64.1
net arp
net tcp connect 192.168.64.1 9999
net
net tcp
net
echo n10c-done
EOF

vgate_file d1.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
net arp
net tcp connect 10.0.0.2 9999
net tcp
net tcp send 5
net tcp
net tcp recv
net tcp close
net tcp
net tcp connect 10.0.0.2 9999
net tcp
net tcp reset
echo n10d-done
net
EOF

vgate_run A -- --net '$RUN_DIR/a-cap.bin' --net-tcp-respond 10.0.0.2:9999 --net-arp-respond 10.0.0.2 --script '$RUN_DIR/a1.txt' --script-expect 'tcp=closed,peer=10.0.0.2:9999,syn=2,synack=2,ack=4' --timeout 120
vgate_run B -- --net '$RUN_DIR/b-cap.bin' --net-arp-respond 10.0.0.2 --script '$RUN_DIR/b1.txt' --script2 '$RUN_DIR/b2.txt' --script2-after 'n10b-phase1-ready' --script2-delay 31 --script-expect 'tcp=idle,peer=0.0.0.0:0,syn=1,synack=0' --timeout 140
vgate_run C -- --net-nat --script '$RUN_DIR/c1.txt' --script2 '$RUN_DIR/c2.txt' --script2-after 'n10c-phase1-ready' --script2-delay 2 --script-expect 'peer=192.168.64.1:9999,syn=1,synack=0' --timeout 120
vgate_run D -- --net '$RUN_DIR/d-cap.bin' --net-tcp-respond 10.0.0.2:9999:options --net-arp-respond 10.0.0.2 --script '$RUN_DIR/d1.txt' --script-expect 'tcp=closed,peer=10.0.0.2:9999,syn=2,synack=2,ack=4' --timeout 120

vgate_assert A serial-contains 'net tcp: ack sent (ack=0x12345679, 54 bytes)'
vgate_assert A serial-contains 'net tcp: established (peer=10.0.0.2:9999)'
vgate_assert A serial-contains 'net tcp: ack sent (ack=0x1234567e, 54 bytes)'
vgate_assert A serial-contains 'net tcp recv: 01 02 03 04 05'
vgate_assert A serial-contains 'net tcp: final ack sent (ack=0x1234567f, 54 bytes)'
vgate_assert A serial-contains 'net tcp: connection closed'
vgate_assert A serial-contains 'tcp=closed,peer=10.0.0.2:9999,syn=2,synack=2,ack=4,data_s=1,data_r=1,fin=1,finack=1,rst_s=1,rst_r=0,timedout=0,mal=0'
vgate_assert A serial-contains 'n10a-done'
vgate_assert A serial-count 'net tcp: syn sent' 2
vgate_assert A output-contains "NET-TCP: answered the guest's SYN (seq 0x"
vgate_assert A output-contains "NET-TCP: echoed the guest's 5-byte data"
vgate_assert A output-contains "NET-TCP: answered the guest's FIN"
vgate_assert A output-contains 'net-tcp-respond: ENABLED (milestone five card N10, claim 7026)'
vgate_assert A python-archive tools/gate/spec-support/live-net-tcp.pyar assert-A-python-01

vgate_assert B serial-contains 'tcp=syn_sent,peer=10.0.0.2:9999,syn=1,synack=0,ack=0,data_s=0,data_r=0,fin=0,finack=0,rst_s=0,rst_r=0,timedout=0,mal=0'
vgate_assert B serial-contains 'n10b-done'
vgate_assert B output-contains 'net-arp-respond: ENABLED'
vgate_assert B python-archive tools/gate/spec-support/live-net-tcp.pyar assert-B-python-01

vgate_assert C serial-contains 'tcp=closed,peer=192.168.64.1:9999,syn=1,synack=0,ack=0,data_s=0,data_r=0,fin=0,finack=0,rst_s=0,rst_r=1,timedout=0,mal=0'
vgate_assert C serial-contains 'net tcp: connection closed — idle again'
vgate_assert C serial-contains 'n10c-done'
vgate_assert C output-contains 'net-nat: ENABLED (milestone five card N7, claim 4678)'
vgate_assert C python-archive tools/gate/spec-support/live-net-tcp.pyar assert-C-python-01

# Run D (M99h, #2186): the :options responder. Every inbound segment
# carries an option area the pre-M99h stack would have dropped as
# malformed — an established echo + a clean close prove the parser
# walks the data offset, skips NOP/unknown kinds, and locates the
# payload. The guest's own wire bytes are unchanged, so the capture
# walk is Run A's nine frames exactly.
vgate_assert D serial-contains 'net tcp: established (peer=10.0.0.2:9999)'
vgate_assert D serial-contains 'net tcp recv: 01 02 03 04 05'
vgate_assert D serial-contains 'net tcp: connection closed'
vgate_assert D serial-contains 'tcp=closed,peer=10.0.0.2:9999,syn=2,synack=2,ack=4,data_s=1,data_r=1,fin=1,finack=1,rst_s=1,rst_r=0,timedout=0,mal=0'
vgate_assert D serial-contains 'n10d-done'
vgate_assert D output-contains 'options mss/sackp/ws/ts'
vgate_assert D output-contains 'net-tcp-respond mode: options (M99h, #2186)'
vgate_assert D python-archive tools/gate/spec-support/live-net-tcp.pyar assert-D-python-01

# ---- Runs E/F (M135c #2765): the named listen bound -------------------
# E: N+1=3 simultaneous host connects against GOHTTPD's handle listener —
# child_limit=2 admit two children, the third SYN gets the named RST
# refusal; the kernel prints the 'listen-saturated' marker and the
# sock-diag row carries lbound/lsat; GONETSTAT's sock diff shows the
# children draining back to listener-only after close.
# F: a stream client whose probe exits nonzero sends RST right after the
# handshake — mid-accept — and the unaccepted child frees its slot
# instead of charging a zombie (the conn-diag tombstone is the receipt).

vgate_file e1.txt <<'EOF'
net ip 10.0.0.1
exec GONETSTAT.ELF
exec GOHTTPD.ELF
EOF

vgate_file e2.txt <<'EOF'
procs
kill GOHTTPD.ELF
echo m135c-sat-done
EOF

vgate_file f1.txt <<'EOF'
net ip 10.0.0.1
exec GONETSTAT.ELF
exec GOHTTPD.ELF
EOF

vgate_file f2.txt <<'EOF'
procs
echo m135c-rst-done
EOF

vgate_file req-a.txt <<'EOF'
GET / HTTP/1.1
Connection: close

EOF

vgate_file req-b.txt <<'EOF'
GET /B HTTP/1.1
Connection: close

EOF

vgate_file req-c.txt <<'EOF'
GET /C HTTP/1.1
Connection: close

EOF

vgate_run E -- --net '$RUN_DIR/e-cap.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect '10.0.0.1:8080:$RUN_DIR/req-a.txt' \
    --net-tcp-connect '10.0.0.1:8080:$RUN_DIR/req-b.txt' \
    --net-tcp-connect '10.0.0.1:8080:$RUN_DIR/req-c.txt' \
    --net-tcp-connect-after 'httpd: listening on port 8080' \
    --script '$RUN_DIR/e1.txt' \
    --script2 '$RUN_DIR/e2.txt' --script2-after 'httpd: listening on port 8080' --script2-delay 25 \
    --script-expect 'm135c-sat-done' --timeout 150

vgate_assert E serial-contains 'httpd: listening on port 8080'
vgate_assert E serial-contains 'net: listen-saturated port=8080 bound=2'
vgate_assert E serial-contains 'lbound=2 lsat=1'
vgate_assert E serial-contains 'netstat: '
vgate_assert E serial-contains 'kill: GOHTTPD.ELF armed'
vgate_assert E output-contains 'NET-TCP-CONNECT: the guest refused the connection (RST)'
vgate_assert E serial-absent '[EXC] parking:'
vgate_assert E python-archive tools/gate/spec-support/live-net-tcp.pyar assert-E-python-01

vgate_run F -- --net '$RUN_DIR/f-cap.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect '10.0.0.1:8080' \
    --net-tcp-connect-stream /bin/false \
    --net-tcp-connect-after 'httpd: listening on port 8080' \
    --script '$RUN_DIR/f1.txt' \
    --script2 '$RUN_DIR/f2.txt' --script2-after 'httpd: bye' --script2-delay 2 \
    --script-expect 'm135c-rst-done' --timeout 150

vgate_assert F serial-contains 'httpd: listening on port 8080'
vgate_assert F output-contains 'NET-TCP-STREAM: the viewer died; sent RST'
vgate_assert F serial-contains 'net: conn-diag'
vgate_assert F serial-contains 'lport=8080'
vgate_assert F serial-contains 'httpd: bye'
vgate_assert F serial-absent '[EXC] parking:'
vgate_assert F python-archive tools/gate/spec-support/live-net-tcp.pyar assert-F-python-01
