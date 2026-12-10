# live-ssh-server.spec -- M70g G1 (#1491, ADR 0025) class-B positive.
#
# The in-guest GOSSHD.ELF listens on 2222 (slot 30 ip-0). The runner's
# `--net-tcp-connect …:ssh` client speaks the ADR 0025 D2 profile against
# it: curve25519-sha256 KEX, ssh-ed25519 host key from TS5
# `ssh-host-ed25519` (RFC 8032 TEST 1), publickey vs SSH/AUTHORIZED_KEYS
# (TEST 2), one session exec piped to GOSH.ELF -c. TX is paced one
# encrypted <=192-byte segment per guest ACK. Hermetic via --net.
# Class B (Apple silicon VZ).
#
# HOST PREREQ:
#   bash tools/go/build-sshd.sh -> .build/go/GOSSHD.ELF
#   bash tools/go/build-gosh.sh -> .build/go/GOSH.ELF

vgate_name live-ssh-server "M70g G1: GOSSHD.ELF KEX+publickey+GOSH exec against the runner's SSH-2 client"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script-1.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOSSHD.ELF
EOF

vgate_setup_python_archive tools/gate/spec-support/live-ssh-server.pyar setup-01

vgate_run 01 -- --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:2222:ssh \
    --net-tcp-connect-after 'sshd: listen' \
    --script '$RUN_DIR/script-1.txt' \
    --script-expect 'sshd: bye' \
    --timeout 120

vgate_assert 01 output-contains 'NET-TCP-CONNECT-SSH: cipher self-check ok'
vgate_assert 01 output-contains 'NET-TCP-CONNECT-SSH: ENABLED'
vgate_assert 01 output-contains 'SSH-CLI: version received: SSH-2.0-VirelaiOS_1.0'
vgate_assert 01 output-contains 'SSH-CLI: kexinit received (suite negotiated)'
vgate_assert 01 output-contains 'SSH-CLI: ecdh reply accepted; host key pinned'
vgate_assert 01 output-contains 'SSH-CLI: publickey accepted user=alice key=ssh-ed25519'
vgate_assert 01 output-contains 'SSH-CLI: exec echo VIRELAI-SSH-SERVER-OK-ARGV2'
vgate_assert 01 output-contains 'SSH-CLI: stdout VIRELAI-SSH-SERVER-OK-ARGV2'
vgate_assert 01 output-contains 'SSH-CLI: exit-status=0'
vgate_assert 01 output-contains 'NET-TCP-CONNECT-SSH: sent'
vgate_assert 01 serial-contains 'sshd: listen 2222'
vgate_assert 01 serial-contains 'sshd: accepted'
vgate_assert 01 serial-contains 'sshd: kex-ok'
vgate_assert 01 serial-contains 'sshd: auth-ok user=alice key=ssh-ed25519'
vgate_assert 01 serial-contains 'sshd: exec echo VIRELAI-SSH-SERVER-OK-ARGV2'
vgate_assert 01 serial-contains 'sshd: gosh rc=0'
vgate_assert 01 serial-contains 'sshd: bye'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 01 serial-absent '4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb'
vgate_assert 01 python-archive tools/gate/spec-support/live-ssh-server.pyar assert-01-python-01

# two concurrent sessions

vgate_file script-2.txt <<'EOF'
set GOMAXPROCS=1
net ip 10.0.0.1
net arp 10.0.0.2
exec -u2000 AGENTD.ELF
exec GOSSHD.ELF
EOF

vgate_setup_python_archive tools/gate/spec-support/live-ssh-server.pyar setup-02

# Two :ssh clients on ports 12345/12346 dial once 'sshd: listen' lands; both must complete
# KEX+auth+exec.
vgate_run 02 -- --net '$RUN_DIR/cap2.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:2222:ssh --net-tcp-connect 10.0.0.1:2222:ssh \
    --net-tcp-connect-after 'sshd: listen' \
    --script '$RUN_DIR/script-2.txt' \
    --script-expect 'sshd: bye' --timeout 150

vgate_assert 02 serial-contains 'agentd: listen 4747'
vgate_assert 02 serial-contains 'sshd: listen 2222'
vgate_assert 02 serial-contains 'sshd: bye'
vgate_assert 02 serial-absent 'sshd: error'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 python-archive tools/gate/spec-support/live-ssh-server.pyar assert-02-python-01

# run 03: the networking end-to-end
# The hermetic --net path below is unaffected: it never leaves the runner.

# Same GOMAXPROCS=1 pin, and it is load-bearing here: agentd + sshd + WEB + the session GOSH
# children are FIVE runtimes in one boot.
vgate_file script-3.txt <<'EOF'
set GOMAXPROCS=1
net ip 10.0.0.1
net arp 10.0.0.2
exec -u2000 AGENTD.ELF
exec GOSSHD.ELF
EOF

vgate_file script-3b.txt <<'EOF'
exec WEB.ELF http://10.0.0.2/
EOF

vgate_setup_python_archive tools/gate/spec-support/live-ssh-server.pyar setup-03

vgate_run 03 -- --net '$RUN_DIR/cap3.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:2222:ssh --net-tcp-connect 10.0.0.1:2222:ssh \
    --net-tcp-connect-after 'sshd: listen' \
    --net-tcp-respond 10.0.0.2:80 \
    --screen '$RUN_DIR/screen-03' \
    --script '$RUN_DIR/script-3.txt' \
    --script2 '$RUN_DIR/script-3b.txt' \
    --script2-after 'sshd: listen' --script2-delay 0 \
    --script-expect 'sshd: bye' --script-expect-tail 8 --timeout 240

vgate_assert 03 serial-contains 'agentd: listen 4747'
vgate_assert 03 serial-contains 'sshd: listen 2222'
vgate_assert 03 serial-contains 'sshd: bye'
vgate_assert 03 serial-contains 'web: url http://10.0.0.2/'
vgate_assert 03 serial-contains 'web: settled'
vgate_assert 03 serial-contains 'web: ready'
vgate_assert 03 serial-absent 'sshd: error'
vgate_assert 03 serial-absent 'web: error'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'
vgate_assert 03 output-contains "NET-TCP: answered the guest's HTTP request with 200 OK"
vgate_assert 03 python-archive tools/gate/spec-support/live-ssh-server.pyar assert-03-python-01

# runs 04-06: the scripted pty session, K=3
vgate_file keys-tui.txt <<'EOF'
after GOSSHD session
resize 100x30
after 100x30
send q
EOF

vgate_run 04 -- --net '$RUN_DIR/cap4.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:2222:ssh \
    --net-tcp-connect-ssh-pty 80x24 \
    --net-tcp-connect-ssh-keys '$RUN_DIR/keys-tui.txt' \
    --net-tcp-connect-ssh-session-file '$RUN_DIR/ssh-session-04.bin' \
    --net-tcp-connect-after 'sshd: listen' \
    --script '$RUN_DIR/script-1.txt' \
    --script-expect 'sshd: bye' --timeout 120

vgate_assert 04 output-contains 'NET-TCP-CONNECT-SSH: cipher self-check ok'
vgate_assert 04 output-contains 'NET-TCP-CONNECT-SSH: ENABLED'
vgate_assert 04 output-contains 'SSH-CLI: version received: SSH-2.0-VirelaiOS_1.0'
vgate_assert 04 output-contains 'SSH-CLI: publickey accepted user=alice key=ssh-ed25519'
vgate_assert 04 output-contains 'SSH-CLI: pty-req 80x24 term=xterm-256color'
vgate_assert 04 output-contains 'SSH-CLI: shell granted; pty session live'
vgate_assert 04 output-contains 'SSH-CLI: keys: resize 100x30'
vgate_assert 04 output-contains 'SSH-CLI: keys: sent 1 byte(s)'
vgate_assert 04 output-contains 'SSH-CLI: pty bytes='
vgate_assert 04 output-contains 'SSH-CLI: exit-status=0'
vgate_assert 04 output-contains 'NET-TCP-CONNECT-SSH: session done; sent FIN'
vgate_assert 04 serial-contains 'sshd: listen 2222'
vgate_assert 04 serial-contains 'sshd: kex-ok'
vgate_assert 04 serial-contains 'sshd: auth-ok user=alice key=ssh-ed25519'
vgate_assert 04 serial-contains 'sshd: tui start term=xterm-256color size=80x24'
vgate_assert 04 serial-contains 'sshd: tui size 100x30'
vgate_assert 04 serial-contains 'sshd: tui exit 0'
vgate_assert 04 serial-contains 'sshd: bye'
vgate_assert 04 serial-absent 'sshd: error'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 04 serial-absent '4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb'
vgate_assert 04 python-archive tools/gate/spec-support/live-ssh-server.pyar assert-04-python-01

vgate_run 05 -- --net '$RUN_DIR/cap5.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:2222:ssh \
    --net-tcp-connect-ssh-pty 80x24 \
    --net-tcp-connect-ssh-keys '$RUN_DIR/keys-tui.txt' \
    --net-tcp-connect-ssh-session-file '$RUN_DIR/ssh-session-05.bin' \
    --net-tcp-connect-after 'sshd: listen' \
    --script '$RUN_DIR/script-1.txt' \
    --script-expect 'sshd: bye' --timeout 120

vgate_assert 05 output-contains 'SSH-CLI: pty-req 80x24 term=xterm-256color'
vgate_assert 05 output-contains 'SSH-CLI: shell granted; pty session live'
vgate_assert 05 output-contains 'SSH-CLI: keys: resize 100x30'
vgate_assert 05 output-contains 'SSH-CLI: pty bytes='
vgate_assert 05 output-contains 'SSH-CLI: exit-status=0'
vgate_assert 05 serial-contains 'sshd: tui start term=xterm-256color size=80x24'
vgate_assert 05 serial-contains 'sshd: tui size 100x30'
vgate_assert 05 serial-contains 'sshd: tui exit 0'
vgate_assert 05 serial-contains 'sshd: bye'
vgate_assert 05 serial-absent 'sshd: error'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 05 serial-absent '4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb'
vgate_assert 05 python-archive tools/gate/spec-support/live-ssh-server.pyar assert-05-python-01

vgate_run 06 -- --net '$RUN_DIR/cap6.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:2222:ssh \
    --net-tcp-connect-ssh-pty 80x24 \
    --net-tcp-connect-ssh-keys '$RUN_DIR/keys-tui.txt' \
    --net-tcp-connect-ssh-session-file '$RUN_DIR/ssh-session-06.bin' \
    --net-tcp-connect-after 'sshd: listen' \
    --script '$RUN_DIR/script-1.txt' \
    --script-expect 'sshd: bye' --timeout 120

vgate_assert 06 output-contains 'SSH-CLI: pty-req 80x24 term=xterm-256color'
vgate_assert 06 output-contains 'SSH-CLI: shell granted; pty session live'
vgate_assert 06 output-contains 'SSH-CLI: keys: resize 100x30'
vgate_assert 06 output-contains 'SSH-CLI: pty bytes='
vgate_assert 06 output-contains 'SSH-CLI: exit-status=0'
vgate_assert 06 serial-contains 'sshd: tui start term=xterm-256color size=80x24'
vgate_assert 06 serial-contains 'sshd: tui size 100x30'
vgate_assert 06 serial-contains 'sshd: tui exit 0'
vgate_assert 06 serial-contains 'sshd: bye'
vgate_assert 06 serial-absent 'sshd: error'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 06 serial-absent '4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb'
vgate_assert 06 python-archive tools/gate/spec-support/live-ssh-server.pyar assert-06-python-01

# run 07: three RFC 4253 rekeys before channel open
vgate_run 07 -- --net '$RUN_DIR/cap7.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:2222:ssh \
    --net-tcp-connect-ssh-rekeys 3 \
    --net-tcp-connect-after 'sshd: listen' \
    --script '$RUN_DIR/script-1.txt' \
    --script-expect 'sshd: bye' \
    --timeout 150

vgate_assert 07 output-contains 'NET-TCP-CONNECT-SSH: ENABLED'
vgate_assert 07 output-contains 'rekeys=3'
vgate_assert 07 output-contains 'SSH-CLI: publickey accepted user=alice key=ssh-ed25519'
vgate_assert 07 output-contains 'SSH-CLI: rekey complete 1; cipher installed'
vgate_assert 07 output-contains 'SSH-CLI: rekey complete 2; cipher installed'
vgate_assert 07 output-contains 'SSH-CLI: rekey complete 3; cipher installed'
vgate_assert 07 output-contains 'SSH-CLI: exec echo VIRELAI-SSH-SERVER-OK-ARGV2'
vgate_assert 07 output-contains 'SSH-CLI: stdout VIRELAI-SSH-SERVER-OK-ARGV2'
vgate_assert 07 output-contains 'SSH-CLI: exit-status=0'
vgate_assert 07 serial-contains 'sshd: auth-ok user=alice key=ssh-ed25519'
vgate_assert 07 serial-contains 'sshd: exec echo VIRELAI-SSH-SERVER-OK-ARGV2'
vgate_assert 07 serial-contains 'sshd: gosh rc=0'
vgate_assert 07 serial-contains 'sshd: bye'
vgate_assert 07 serial-absent 'sshd: error'
vgate_assert 07 serial-absent '[EXC] parking:'
vgate_assert 07 python-archive tools/gate/spec-support/live-ssh-server.pyar assert-07-python-01

# run 08: OpenSSH authorized_keys line
vgate_file script-openssh-keys.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
echo ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAID1AF8PoQ4lakrcKp00bfrycmCzPLsSWjMDNVfEq9GYM > SSH/AUTHORIZED_KEYS
cat SSH/AUTHORIZED_KEYS
exec GOSSHD.ELF
EOF

vgate_run 08 -- --net '$RUN_DIR/cap8.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:2222:ssh \
    --net-tcp-connect-after 'sshd: listen' \
    --script '$RUN_DIR/script-openssh-keys.txt' \
    --script-expect 'sshd: bye' \
    --timeout 120

vgate_assert 08 output-contains 'SSH-CLI: publickey accepted user=alice key=ssh-ed25519'
vgate_assert 08 output-contains 'SSH-CLI: stdout VIRELAI-SSH-SERVER-OK-ARGV2'
vgate_assert 08 output-contains 'SSH-CLI: exit-status=0'
vgate_assert 08 serial-contains 'sshd: auth-ok user=alice key=ssh-ed25519'
vgate_assert 08 serial-contains 'sshd: exec echo VIRELAI-SSH-SERVER-OK-ARGV2'
vgate_assert 08 serial-contains 'sshd: gosh rc=0'
vgate_assert 08 serial-contains 'sshd: bye'
vgate_assert 08 serial-absent 'sshd: error'
vgate_assert 08 serial-absent '[EXC] parking:'
vgate_assert 08 python-archive tools/gate/spec-support/live-ssh-server.pyar assert-08-python-01
