# go-agentd.spec -- class-B gate for the agent control channel: live virelai-agent/2 journeys, auth/startup/capability/revocation negatives, and MCP.
# Every dispatch, auth outcome and session open/close leaves a MAC'd receipt in AGENT/AUDIT; every run asserts the never-logged secret sentinels.
# The pinned Ed25519 seeds reach harnesses only through files and private keys never enter the VM; AGENTS.TXT is public by design.
# The legacy agent-hmac row is the receipt key and no-credential probe, not the door key.
# Runs needing absent or malformed resources arm different shares; a later run-local --cvc-file overrides the armed share for that boot only.
# Run 01 stages GOCALC last because scheduler slots are tight: gosh.run legs land before ui.windows, and Calc execs when that marker prints.
# ui.windows uses the ownership-challenge bind: agentd opens an undeclared window and quotes the session token in bound kind-16 requests.
# ui.screenshot is the bounded read-only slot-88 scanout copy, refuses seat_absent before touching scanout, and scale=1 is rate-bounded.
# Later legs cover ui.input, ui.geometry and their cap refusals, plus the bounded MCP adapter over the unchanged agentd wire.
# exec-order is assert-proven: stage gates and final markers are program/seat output rather than script echoes.

vgate_name go-agentd "M109b #2398: AGENTD.ELF v2 - Ed25519 identity, declared caps, bounded verbs"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script-seat.txt <<'EOF'
vf rm SESSION.TABS
net ip 10.0.0.1
net arp 10.0.0.2
exec GOTABWM.ELF
EOF

vgate_file script-calc.txt <<'EOF'
dui focus 0
exec GOCALC.ELF
EOF

vgate_file script-edit.txt <<'EOF'
dui focus 0
exec GOEDIT.ELF
EOF

# Run 17 needs two apps to split: both exec on the same trigger.
vgate_file script-two.txt <<'EOF'
dui focus 0
exec GOCALC.ELF
exec GOEDIT.ELF
EOF

# Run 18's deny leg: GOCALC is the query target, WMRPCPROBE is the in-guest non-AGENTD sender
# whose bound kind-30 frame must hear win_geometry_denied.
vgate_file script-probe.txt <<'EOF'
dui focus 0
exec GOCALC.ELF
exec WMRPCPROBE.ELF
EOF

vgate_file script-agentd.txt <<'EOF'
exec -u2000 AGENTD.ELF --allow-exec
EOF

vgate_file script-daemon.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec -u2000 AGENTD.ELF
EOF

vgate_file script-u0.txt <<'EOF'
exec -u0 AGENTD.ELF
EOF

vgate_file script-posture.txt <<'EOF'
exec -u2000 AGENTD.ELF
EOF

vgate_setup_python_archive tools/gate/spec-support/go-agentd.pyar setup-01

vgate_file script-plant.txt <<'EOF'
exec GOSH.ELF -c "source /host/PLANT.SH"
EOF

vgate_file script-refuse.txt <<'EOF'
exec AGENTD.ELF
exec -u2000 AGENTD.ELF
EOF

# 01: the full journey on a live seat
vgate_run 01 -- \
    --screen '$RUN_DIR/screen' \
    --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:4747 \
    --net-tcp-connect-stream 'tools/agentctl/agentctl.py' \
    --net-tcp-connect-stream-arg harness \
    --net-tcp-connect-stream-arg '--journey=full' \
    --net-tcp-connect-stream-arg '--key-file=$RUN_DIR/devin.key' \
    --net-tcp-connect-intruder \
    --net-tcp-connect-after 'agentd: listen 4747' \
    --script '$RUN_DIR/script-seat.txt' \
    --script2 '$RUN_DIR/script-agentd.txt' --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script-calc.txt' --script3-after 'verb=ui.windows' \
    --script-expect 'agentd: session end reason=line_too_long' \
    --script-expect-tail 4 --timeout 300

vgate_assert 01 serial-contains 'agentd: start exec=on'
vgate_assert 01 serial-contains 'agentd: listen 4747'
vgate_assert 01 serial-contains 'agentd: accepted'
vgate_assert 01 serial-contains 'agentd: auth ok agent=devin'
vgate_assert 01 serial-contains 'agentd: req id='
vgate_assert 01 serial-contains 'verb=proc.list ok'
vgate_assert 01 serial-contains 'verb=ui.windows ok'
vgate_assert 01 serial-contains 'verb=ui.screenshot ok'
vgate_assert 01 serial-contains 'verb=gosh.spawn ok'
vgate_assert 01 serial-contains 'agentd: spawn pid='
vgate_assert 01 serial-contains 'agentd: reap pid='
vgate_assert 01 serial-contains 'code=path_rejected'
vgate_assert 01 serial-contains 'code=cmd_rejected'
vgate_assert 01 serial-contains 'code=unknown_verb'
vgate_assert 01 serial-contains 'code=timed_out'
vgate_assert 01 serial-contains 'agentd: session end reason=line_too_long'
vgate_assert 01 serial-contains 'gotabwm: wq start='
vgate_assert 01 serial-contains 'gotabwm: rpc bind id='
vgate_assert 01 output-contains 'NET-TCP-STREAM: ENABLED'
vgate_assert 01 output-contains 'NET-TCP-INTRUDER: sent a second SYN from port'
vgate_assert 01 output-contains 'AGENTCTL: ok fs-depth'
vgate_assert 01 output-contains 'AGENTCTL: ok gosh-stream'
vgate_assert 01 output-contains 'AGENTCTL: ok gosh-spawn'
vgate_assert 01 output-contains 'AGENTCTL: ok gosh-spawn-desk'
vgate_assert 01 output-contains 'AGENTCTL: ok ui.screenshot'
vgate_assert 01 output-contains 'AGENTCTL: PASS full'
vgate_assert 01 output-contains 'NET-TCP-STREAM: probe exited status=0'
vgate_assert 01 share-equals AGENT/HELLO.TXT hello-expect.txt
vgate_assert 01 share-equals AGENT/SUB/NEW.TXT nested-expect.txt
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5'
vgate_assert 01 serial-absent '0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a'
vgate_assert 01 serial-absent 'agentctl-payload-sentinel-44'
vgate_assert 01 serial-absent 'agentctl-stdout-sentinel-44'
vgate_assert 01 serial-absent 'agentd: auth fail'
vgate_assert 01 python-archive tools/gate/spec-support/go-agentd.pyar assert-01-python-01

# The lane caps at 64 files, so asserts are set-membership, not counts.
vgate_assert 01 python-archive tools/gate/spec-support/go-agentd.pyar assert-01-python-02

# 02: wrong signature -> auth_failed, damped relisten
# Probe status=1 is intentional: the runner answers the vanished peer with RST, releasing the guest socket back to listen before the tail check.
vgate_run 02 -- \
    --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:4747 \
    --net-tcp-connect-stream 'tools/agentctl/agentctl.py' \
    --net-tcp-connect-stream-arg harness \
    --net-tcp-connect-stream-arg '--journey=badsig' \
    --net-tcp-connect-stream-arg '--key-file=$RUN_DIR/devin.key' \
    --net-tcp-connect-after 'agentd: listen 4747' \
    --script '$RUN_DIR/script-daemon.txt' \
    --script-expect 'agentd: session end reason=auth_failed' \
    --script-expect-tail 8 --timeout 150

vgate_assert 02 serial-contains 'agentd: accepted'
vgate_assert 02 serial-contains 'agentd: auth fail reason=sig'
vgate_assert 02 serial-contains 'agentd: session end reason=auth_failed'
vgate_assert 02 serial-count 'agentd: listen 4747' 2
vgate_assert 02 serial-absent 'agentd: auth ok'
vgate_assert 02 serial-absent 'agentd: req id='
vgate_assert 02 output-contains 'AGENTCTL: PASS badsig'
vgate_assert 02 output-contains 'NET-TCP-STREAM: probe exited status=1'
vgate_assert 02 serial-absent '0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a'
vgate_assert 02 serial-absent '[EXC] parking:'

# 03: a verb first -> auth_required
vgate_run 03 -- \
    --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:4747 \
    --net-tcp-connect-stream 'tools/agentctl/agentctl.py' \
    --net-tcp-connect-stream-arg harness \
    --net-tcp-connect-stream-arg '--journey=preauth' \
    --net-tcp-connect-stream-arg '--key-file=$RUN_DIR/devin.key' \
    --net-tcp-connect-after 'agentd: listen 4747' \
    --script '$RUN_DIR/script-daemon.txt' \
    --script-expect 'agentd: session end reason=auth_required' \
    --script-expect-tail 3 --timeout 150

vgate_assert 03 serial-contains 'agentd: auth fail reason=preauth'
vgate_assert 03 serial-contains 'agentd: session end reason=auth_required'
vgate_assert 03 serial-absent 'agentd: auth ok'
vgate_assert 03 serial-absent 'agentd: req id='
vgate_assert 03 output-contains 'AGENTCTL: PASS preauth'
vgate_assert 03 output-contains 'NET-TCP-STREAM: probe exited status=1'
vgate_assert 03 serial-absent '0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a'
vgate_assert 03 serial-absent '[EXC] parking:'

# 04: a silent client -> auth_timeout inside 15 s
vgate_run 04 -- \
    --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:4747 \
    --net-tcp-connect-stream 'tools/agentctl/agentctl.py' \
    --net-tcp-connect-stream-arg harness \
    --net-tcp-connect-stream-arg '--journey=mute' \
    --net-tcp-connect-stream-arg '--key-file=$RUN_DIR/devin.key' \
    --net-tcp-connect-after 'agentd: listen 4747' \
    --script '$RUN_DIR/script-daemon.txt' \
    --script-expect 'agentd: session end reason=auth_timeout' \
    --script-expect-tail 3 --timeout 180

vgate_assert 04 serial-contains 'agentd: auth fail reason=timeout'
vgate_assert 04 serial-contains 'agentd: session end reason=auth_timeout'
vgate_assert 04 serial-absent 'agentd: auth ok'
vgate_assert 04 serial-absent 'agentd: req id='
vgate_assert 04 output-contains 'AGENTCTL: ok auth-timeout'
vgate_assert 04 output-contains 'AGENTCTL: PASS mute'
vgate_assert 04 output-contains 'NET-TCP-STREAM: probe exited status=0'
vgate_assert 04 serial-absent '0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a'
vgate_assert 04 serial-absent '[EXC] parking:'

# 05: no --allow-exec, no seat
vgate_run 05 -- \
    --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:4747 \
    --net-tcp-connect-stream 'tools/agentctl/agentctl.py' \
    --net-tcp-connect-stream-arg harness \
    --net-tcp-connect-stream-arg '--journey=noexec' \
    --net-tcp-connect-stream-arg '--key-file=$RUN_DIR/devin.key' \
    --net-tcp-connect-after 'agentd: listen 4747' \
    --script '$RUN_DIR/script-daemon.txt' \
    --script-expect 'agentd: session end reason=client_close' \
    --script-expect-tail 3 --timeout 150

vgate_assert 05 serial-contains 'agentd: start exec=off'
vgate_assert 05 serial-contains 'agentd: auth ok agent=devin'
vgate_assert 05 serial-contains 'verb=gosh.run code=verb_disabled'
vgate_assert 05 serial-contains 'verb=ui.screenshot code=seat_absent'
vgate_assert 05 serial-absent 'agentd: spawn pid='
vgate_assert 05 output-contains 'AGENTCTL: PASS noexec'
vgate_assert 05 output-contains 'NET-TCP-STREAM: probe exited status=0'
vgate_assert 05 serial-absent '0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a'
vgate_assert 05 serial-absent '[EXC] parking:'

# 06: exec -u0 refuses privileged before any Listen
vgate_run 06 -- \
    --script '$RUN_DIR/script-u0.txt' \
    --script-expect 'agentd: refuse privileged' \
    --script-expect-tail 2 --timeout 120

vgate_assert 06 serial-contains 'agentd: refuse privileged'
vgate_assert 06 serial-absent 'agentd: start exec='
vgate_assert 06 serial-absent 'agentd: listen 4747'
vgate_assert 06 serial-absent 'agentd: req id='
vgate_assert 06 serial-absent '0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a'
vgate_assert 06 serial-absent '[EXC] parking:'

# 07: no agent-hmac row refuses before any Listen
vgate_run 07 -- \
    --cvc-file '$RUN_DIR/nocred-share' \
    --script '$RUN_DIR/script-posture.txt' \
    --script-expect 'agentd: refuse no-credential' \
    --script-expect-tail 2 --timeout 120

vgate_assert 07 serial-contains 'agentd: refuse no-credential'
vgate_assert 07 serial-absent 'agentd: start exec='
vgate_assert 07 serial-absent 'agentd: listen 4747'
vgate_assert 07 serial-absent 'agentd: req id='
vgate_assert 07 serial-absent '0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a'
vgate_assert 07 serial-absent '[EXC] parking:'

# 08: no AGENT/ directory refuses before any Listen
vgate_run 08 -- \
    --cvc-file '$RUN_DIR/noroot-share' \
    --script '$RUN_DIR/script-posture.txt' \
    --script-expect 'agentd: refuse no-root' \
    --script-expect-tail 2 --timeout 120

vgate_assert 08 serial-contains 'agentd: refuse no-root'
vgate_assert 08 serial-absent 'agentd: start exec='
vgate_assert 08 serial-absent 'agentd: listen 4747'
vgate_assert 08 serial-absent 'agentd: req id='
vgate_assert 08 serial-absent '0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a'
vgate_assert 08 serial-absent '[EXC] parking:'

# 09: caps resolved per session — cap-absent negative per verb
vgate_run 09 -- \
    --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:4747 \
    --net-tcp-connect-stream 'tools/agentctl/agentctl.py' \
    --net-tcp-connect-stream-arg harness \
    --net-tcp-connect-stream-arg '--journey=capsneg' \
    --net-tcp-connect-stream-arg '--key-file=$RUN_DIR/viewer.key' \
    --net-tcp-connect-after 'agentd: listen 4747' \
    --script '$RUN_DIR/script-daemon.txt' \
    --script-expect 'agentd: session end reason=client_close' \
    --script-expect-tail 3 --timeout 150

vgate_assert 09 serial-contains 'agentd: auth ok agent=viewer'
vgate_assert 09 serial-contains 'verb=proc.list ok'
vgate_assert 09 serial-contains 'verb=fs.read code=cap_required'
vgate_assert 09 serial-contains 'verb=fs.write code=cap_required'
vgate_assert 09 serial-contains 'verb=ui.windows code=cap_required'
vgate_assert 09 serial-contains 'verb=ui.screenshot code=cap_required'
vgate_assert 09 serial-contains 'verb=ui.input code=cap_required'
vgate_assert 09 serial-contains 'verb=gosh.run code=cap_required'
vgate_assert 09 output-contains 'AGENTCTL: PASS capsneg'
vgate_assert 09 output-contains 'NET-TCP-STREAM: probe exited status=0'
vgate_assert 09 serial-absent '0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b'
vgate_assert 09 serial-absent '[EXC] parking:'

vgate_assert 09 python-archive tools/gate/spec-support/go-agentd.pyar assert-09-python-01

# 10: a revoked credential refuses by name
vgate_run 10 -- \
    --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:4747 \
    --net-tcp-connect-stream 'tools/agentctl/agentctl.py' \
    --net-tcp-connect-stream-arg harness \
    --net-tcp-connect-stream-arg '--journey=revoked' \
    --net-tcp-connect-stream-arg '--key-file=$RUN_DIR/bobby.key' \
    --net-tcp-connect-after 'agentd: listen 4747' \
    --script '$RUN_DIR/script-daemon.txt' \
    --script-expect 'agentd: session end reason=agent_revoked' \
    --script-expect-tail 8 --timeout 150

vgate_assert 10 serial-contains 'agentd: accepted'
vgate_assert 10 serial-contains 'agentd: auth fail reason=agent_revoked'
vgate_assert 10 serial-contains 'agentd: session end reason=agent_revoked'
vgate_assert 10 serial-count 'agentd: listen 4747' 2
vgate_assert 10 serial-absent 'agentd: auth ok'
vgate_assert 10 serial-absent 'agentd: req id='
vgate_assert 10 output-contains 'AGENTCTL: PASS revoked'
vgate_assert 10 output-contains 'NET-TCP-STREAM: probe exited status=1'
vgate_assert 10 serial-absent '0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c'
vgate_assert 10 serial-absent '[EXC] parking:'

vgate_assert 10 python-archive tools/gate/spec-support/go-agentd.pyar assert-10-python-01

# 11: an unlisted id refuses by name
vgate_run 11 -- \
    --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:4747 \
    --net-tcp-connect-stream 'tools/agentctl/agentctl.py' \
    --net-tcp-connect-stream-arg harness \
    --net-tcp-connect-stream-arg '--journey=unknown' \
    --net-tcp-connect-stream-arg '--key-file=$RUN_DIR/devin.key' \
    --net-tcp-connect-after 'agentd: listen 4747' \
    --script '$RUN_DIR/script-daemon.txt' \
    --script-expect 'agentd: session end reason=agent_unknown' \
    --script-expect-tail 8 --timeout 150

vgate_assert 11 serial-contains 'agentd: accepted'
vgate_assert 11 serial-contains 'agentd: auth fail reason=agent_unknown'
vgate_assert 11 serial-contains 'agentd: session end reason=agent_unknown'
vgate_assert 11 serial-count 'agentd: listen 4747' 2
vgate_assert 11 serial-absent 'agentd: auth ok'
vgate_assert 11 serial-absent 'agentd: req id='
vgate_assert 11 output-contains 'AGENTCTL: PASS unknown'
vgate_assert 11 output-contains 'NET-TCP-STREAM: probe exited status=1'
vgate_assert 11 serial-absent '0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a'
vgate_assert 11 serial-absent '[EXC] parking:'

vgate_assert 11 python-archive tools/gate/spec-support/go-agentd.pyar assert-11-python-01

# 12: no AGENTS.TXT refuses no-keyring before any Listen
vgate_run 12 -- \
    --cvc-file '$RUN_DIR/nokeyring-share' \
    --script '$RUN_DIR/script-posture.txt' \
    --script-expect 'agentd: refuse no-keyring' \
    --script-expect-tail 2 --timeout 120

vgate_assert 12 serial-contains 'agentd: refuse no-keyring'
vgate_assert 12 serial-absent 'agentd: start exec='
vgate_assert 12 serial-absent 'agentd: listen 4747'
vgate_assert 12 serial-absent 'agentd: req id='
vgate_assert 12 serial-absent '0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a'
vgate_assert 12 serial-absent '[EXC] parking:'

# 13: an unparseable keyring refuses keyring-malformed
vgate_run 13 -- \
    --cvc-file '$RUN_DIR/badkeyring-share' \
    --script '$RUN_DIR/script-posture.txt' \
    --script-expect 'agentd: refuse keyring-malformed' \
    --script-expect-tail 2 --timeout 120

vgate_assert 13 serial-contains 'agentd: refuse keyring-malformed'
vgate_assert 13 serial-absent 'agentd: start exec='
vgate_assert 13 serial-absent 'agentd: listen 4747'
vgate_assert 13 serial-absent 'agentd: req id='
vgate_assert 13 serial-absent '0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a'
vgate_assert 13 serial-absent '[EXC] parking:'

# 14: no AGENT/AUDIT lane refuses no-audit before any Listen
vgate_run 14 -- \
    --cvc-file '$RUN_DIR/noaudit-share' \
    --script '$RUN_DIR/script-posture.txt' \
    --script-expect 'agentd: refuse no-audit' \
    --script-expect-tail 2 --timeout 120

vgate_assert 14 serial-contains 'agentd: refuse no-audit'
vgate_assert 14 serial-absent 'agentd: start exec='
vgate_assert 14 serial-absent 'agentd: listen 4747'
vgate_assert 14 serial-absent 'agentd: req id='
vgate_assert 14 serial-absent '0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a'
vgate_assert 14 serial-absent '[EXC] parking:'

# 15: ui.input drives the focused pane
vgate_run 15 -- \
    --screen '$RUN_DIR/screen-15' \
    --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:4747 \
    --net-tcp-connect-stream 'tools/agentctl/agentctl.py' \
    --net-tcp-connect-stream-arg harness \
    --net-tcp-connect-stream-arg '--journey=input' \
    --net-tcp-connect-stream-arg '--key-file=$RUN_DIR/devin.key' \
    --net-tcp-connect-after 'agentd: listen 4747' \
    --script '$RUN_DIR/script-seat.txt' \
    --script2 '$RUN_DIR/script-agentd.txt' --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script-edit.txt' --script3-after 'verb=ui.windows' \
    --script-expect 'agentd: session end reason=client_close' \
    --script-expect-tail 4 --timeout 300

vgate_assert 15 serial-contains 'agentd: auth ok agent=devin'
vgate_assert 15 serial-contains 'verb=ui.windows ok'
vgate_assert 15 serial-contains 'verb=ui.input ok'
vgate_assert 15 serial-contains 'verb=ui.screenshot ok'
vgate_assert 15 serial-contains 'code=agent_input_no_focus'
vgate_assert 15 serial-contains 'code=too_large'
vgate_assert 15 serial-contains 'code=bad_request'
vgate_assert 15 serial-contains 'gotabwm: agent-input'
vgate_assert 15 serial-contains 'gotabwm: rpc bind id='
vgate_assert 15 serial-contains 'goedit: present'
vgate_assert 15 serial-contains 'goedit: dirty'
vgate_assert 15 output-contains 'AGENTCTL: PASS input'
vgate_assert 15 output-contains 'NET-TCP-STREAM: probe exited status=0'
vgate_assert 15 serial-absent '0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a'
vgate_assert 15 serial-absent '[EXC] parking:'

# the ui.input dispatches are receipted — the applied batch AND the named refusals — and the
# receipts carry win/events only, never the event bytes.
vgate_assert 15 python-archive tools/gate/spec-support/go-agentd.pyar assert-15-python-01

# 16: ui.screenshot scale=1 — the full-resolution read
vgate_run 16 -- \
    --screen '$RUN_DIR/screen-16' \
    --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:4747 \
    --net-tcp-connect-stream 'tools/agentctl/agentctl.py' \
    --net-tcp-connect-stream-arg harness \
    --net-tcp-connect-stream-arg '--journey=shot' \
    --net-tcp-connect-stream-arg '--key-file=$RUN_DIR/devin.key' \
    --net-tcp-connect-stream-arg '--shot-dir=$RUN_DIR' \
    --net-tcp-connect-after 'agentd: listen 4747' \
    --script '$RUN_DIR/script-seat.txt' \
    --script2 '$RUN_DIR/script-agentd.txt' --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script-calc.txt' --script3-after 'verb=ui.windows' \
    --script-expect 'agentd: session end reason=client_close' \
    --script-expect-tail 4 --timeout 300

vgate_assert 16 serial-contains 'agentd: auth ok agent=devin'
vgate_assert 16 serial-contains 'verb=ui.windows ok'
vgate_assert 16 serial-contains 'verb=ui.screenshot ok'
vgate_assert 16 serial-contains 'verb=ui.screenshot code=rate_limited'
vgate_assert 16 serial-contains 'verb=ui.screenshot code=bad_request'
vgate_assert 16 output-contains 'AGENTCTL: ok shot-full'
vgate_assert 16 output-contains 'AGENTCTL: ok shot-rate'
vgate_assert 16 output-contains 'AGENTCTL: PASS shot'
vgate_assert 16 output-contains 'NET-TCP-STREAM: probe exited status=0'
vgate_assert 16 serial-absent '0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a'
vgate_assert 16 serial-absent '[EXC] parking:'

# The full frame downsampled at the thumbnail's 8:1 grid must match the same run's scale=8
# capture — same source pixels, same conversion — to within a small per-channel tolerance (a
# repaint may land between the two reads).
vgate_assert 16 python-archive tools/gate/spec-support/go-agentd.pyar assert-16-python-01

# 17: ui.geometry query/sash/move over kind 30
vgate_run 17 -- \
    --screen '$RUN_DIR/screen-17' \
    --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:4747 \
    --net-tcp-connect-stream 'tools/agentctl/agentctl.py' \
    --net-tcp-connect-stream-arg harness \
    --net-tcp-connect-stream-arg '--journey=geom' \
    --net-tcp-connect-stream-arg '--key-file=$RUN_DIR/devin.key' \
    --net-tcp-connect-after 'agentd: listen 4747' \
    --script '$RUN_DIR/script-seat.txt' \
    --script2 '$RUN_DIR/script-agentd.txt' --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script-two.txt' --script3-after 'verb=ui.windows' \
    --script-expect 'agentd: session end reason=client_close' \
    --script-expect-tail 4 --timeout 300

vgate_assert 17 serial-contains 'agentd: auth ok agent=devin'
vgate_assert 17 serial-contains 'verb=ui.windows ok'
vgate_assert 17 serial-contains 'verb=ui.input ok'
vgate_assert 17 serial-contains 'verb=ui.geometry ok'
vgate_assert 17 serial-contains 'gotabwm: win_geometry op=0 id='
vgate_assert 17 serial-contains 'gotabwm: win_geometry op=2 id='
vgate_assert 17 serial-contains 'gotabwm: win_geometry op=1 id='
vgate_assert 17 serial-contains 'gotabwm: sash v from='
vgate_assert 17 serial-contains 'gotabwm: space new name=2'
vgate_assert 17 serial-contains 'gotabwm: space move '
vgate_assert 17 serial-contains 'code=win_geometry_bad_op'
vgate_assert 17 serial-contains 'code=win_geometry_no_window'
vgate_assert 17 serial-contains 'code=bad_request'
vgate_assert 17 output-contains 'AGENTCTL: PASS geom'
vgate_assert 17 output-contains 'NET-TCP-STREAM: probe exited status=0'
vgate_assert 17 serial-absent '0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a'
vgate_assert 17 serial-absent '[EXC] parking:'

# Every AGENTCTL geom line must name the rect the seat's own layout line reports for the same
# window id — the query is the seat's geometry, not a second opinion.
vgate_assert 17 python-archive tools/gate/spec-support/go-agentd.pyar assert-17-python-01

vgate_assert 17 python-archive tools/gate/spec-support/go-agentd.pyar assert-17-python-02

# 18: the cap split + the non-AGENTD sender
vgate_run 18 -- \
    --screen '$RUN_DIR/screen-18' \
    --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:4747 \
    --net-tcp-connect-stream 'tools/agentctl/agentctl.py' \
    --net-tcp-connect-stream-arg harness \
    --net-tcp-connect-stream-arg '--journey=geom-deny' \
    --net-tcp-connect-stream-arg '--key-file=$RUN_DIR/watcher.key' \
    --net-tcp-connect-after 'agentd: listen 4747' \
    --script '$RUN_DIR/script-seat.txt' \
    --script2 '$RUN_DIR/script-agentd.txt' --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script-probe.txt' --script3-after 'verb=ui.windows' \
    --script-expect 'agentd: session end reason=client_close' \
    --script-expect 'wmrpcprobe: auth probe ok' \
    --script-expect-tail 4 --timeout 300

vgate_assert 18 serial-contains 'agentd: auth ok agent=watcher'
vgate_assert 18 serial-contains 'verb=ui.windows ok'
vgate_assert 18 serial-contains 'verb=ui.geometry ok'
vgate_assert 18 serial-count 'verb=ui.geometry code=cap_required' 2
vgate_assert 18 serial-contains 'gotabwm: win_geometry op=0 id='
vgate_assert 18 serial-contains 'win_geometry_denied'
vgate_assert 18 serial-contains 'wmrpcprobe: win-geometry refused'
vgate_assert 18 serial-contains 'wmrpcprobe: auth probe ok'
vgate_assert 18 output-contains 'AGENTCTL: PASS geom-deny'
vgate_assert 18 output-contains 'NET-TCP-STREAM: probe exited status=0'
vgate_assert 18 serial-absent '0d0d0d0d0d0d0d0d0d0d0d0d0d0d0d0d0d0d0d0d0d0d0d0d0d0d0d0d0d0d0d0d'
vgate_assert 18 serial-absent '[EXC] parking:'

vgate_assert 18 python-archive tools/gate/spec-support/go-agentd.pyar assert-18-python-01

# 19: in-guest plant + exec must not bind the name
vgate_run 19 -- \
    --cvc-file '$RUN_DIR/unprov-share' \
    --script '$RUN_DIR/script-plant.txt' \
    --script2 '$RUN_DIR/script-refuse.txt' --script2-after 'gosh: AGENTD.ELF: not found' \
    --script-expect 'exec refused (name_unprovisioned' --script-expect-tail 2 --timeout 120

vgate_assert 19 serial-contains 'exec: loaded GOSH.ELF'
vgate_assert 19 serial-contains 'plant-done'
vgate_assert 19 serial-contains 'gosh: AGENTD.ELF: not found'
vgate_assert 19 serial-contains 'verdict=refused:name_unprovisioned name=AGENTD.ELF'
vgate_assert 19 serial-count 'exec refused (name_unprovisioned' 2
vgate_assert 19 serial-absent 'exec: loaded AGENTD.ELF'

# 20: a uid_user OWNERS row is not a provision
# The strongest squat shape: the image is present AND OWNERS.TXT names it — but owned by
# uid_user, not uid_system.
vgate_run 20 -- \
    --cvc-file '$RUN_DIR/userown-share' \
    --script '$RUN_DIR/script-refuse.txt' \
    --script-expect 'exec refused (name_unprovisioned' --script-expect-tail 2 --timeout 120

vgate_assert 20 serial-count 'exec refused (name_unprovisioned' 2
vgate_assert 20 serial-contains 'verdict=refused:name_unprovisioned name=AGENTD.ELF'
vgate_assert 20 serial-absent 'exec: loaded AGENTD.ELF'

# 21: a refused receipt write fails the lane closed
# auditro-share's AUDIT lane is staged read-only on the host: the session open receipt is the
# first write, its EACCES is the named-degraded mark (`agentd: audit full`), and every dispatch
# after refuses audit_full rather than run unreceipted — the trail goes silent only because the
# verbs stop, never silently.
vgate_setup_python_archive tools/gate/spec-support/go-agentd.pyar setup-02

vgate_run 21 -- \
    --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:4747 \
    --net-tcp-connect-stream 'tools/agentctl/agentctl.py' \
    --net-tcp-connect-stream-arg harness \
    --net-tcp-connect-stream-arg '--journey=noexec' \
    --net-tcp-connect-stream-arg '--key-file=$RUN_DIR/devin.key' \
    --net-tcp-connect-after 'agentd: listen 4747' \
    --cvc-file '$RUN_DIR/auditro-share' \
    --script '$RUN_DIR/script-daemon.txt' \
    --script-expect 'agentd: session end reason=client_close' \
    --script-expect-tail 4 --timeout 150

vgate_assert 21 serial-contains 'agentd: audit full errno='
vgate_assert 21 serial-exact 'agentd: audit full errno=EACCES' 1
vgate_assert 21 serial-contains 'agentd: auth ok agent=devin'
vgate_assert 21 serial-contains 'verb=gosh.run code=audit_full'
vgate_assert 21 serial-absent 'agentd: req id='
vgate_assert 21 output-contains 'audit_full'
vgate_assert 21 serial-absent '0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a'
vgate_assert 21 serial-absent '[EXC] parking:'

vgate_assert 21 python-archive tools/gate/spec-support/go-agentd.pyar assert-21-python-01

# 22: connect-spam cannot evict the lane's evidence
# Mid-boot, script3 clones foreign + lowercase junk into the lane: the per-emit re-list counts
# and rotates it ahead of evidence.
vgate_setup_python_archive tools/gate/spec-support/go-agentd.pyar setup-03

# The plants run while the spam sessions cycle: lowercase receipt-shaped names and plain junk,
# cloned into the lane mid-boot (F8's hole was that names snapshot at start never re-listed).
vgate_file script3-spam.txt <<'EOF'
vf clone AGENT/SEED.TXT AGENT/AUDIT/rcpt-zzzz0000-00000001
vf clone AGENT/SEED.TXT AGENT/AUDIT/rcpt-zzzz0000-00000002
vf clone AGENT/SEED.TXT AGENT/AUDIT/rcpt-zzzz0000-00000003
vf clone AGENT/SEED.TXT AGENT/AUDIT/rcpt-zzzz0000-00000004
vf clone AGENT/SEED.TXT AGENT/AUDIT/rcpt-zzzz0000-00000005
vf clone AGENT/SEED.TXT AGENT/AUDIT/rcpt-zzzz0000-00000006
vf clone AGENT/SEED.TXT AGENT/AUDIT/rcpt-zzzz0000-00000007
vf clone AGENT/SEED.TXT AGENT/AUDIT/rcpt-zzzz0000-00000008
vf clone AGENT/SEED.TXT AGENT/AUDIT/JUNK-01.TXT
vf clone AGENT/SEED.TXT AGENT/AUDIT/JUNK-02.TXT
vf clone AGENT/SEED.TXT AGENT/AUDIT/JUNK-03.TXT
vf clone AGENT/SEED.TXT AGENT/AUDIT/JUNK-04.TXT
vf clone AGENT/SEED.TXT AGENT/AUDIT/JUNK-05.TXT
vf clone AGENT/SEED.TXT AGENT/AUDIT/JUNK-06.TXT
vf clone AGENT/SEED.TXT AGENT/AUDIT/JUNK-07.TXT
vf clone AGENT/SEED.TXT AGENT/AUDIT/JUNK-08.TXT
vf clone AGENT/SEED.TXT AGENT/AUDIT/JUNK-09.TXT
vf clone AGENT/SEED.TXT AGENT/AUDIT/JUNK-10.TXT
vf clone AGENT/SEED.TXT AGENT/AUDIT/JUNK-11.TXT
vf clone AGENT/SEED.TXT AGENT/AUDIT/JUNK-12.TXT
echo rx-planted
EOF

vgate_run 22 -- \
    --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect '10.0.0.1:4747:$RUN_DIR/badauth.bin' \
    --net-tcp-connect '10.0.0.1:4747:$RUN_DIR/preauth.bin' \
    --net-tcp-connect-after-skip 40 \
    --net-tcp-connect-resyn 39 \
    --net-tcp-connect-after 'agentd: listen 4747' \
    --cvc-file '$RUN_DIR/spamaudit-share' \
    --script '$RUN_DIR/script-daemon.txt' \
    --script3 '$RUN_DIR/script3-spam.txt' --script3-after 'agentd: listen 4747' \
    --script-expect 'agentd: session end reason=auth_required' \
    --script-expect-tail 4 --timeout 300

vgate_assert 22 serial-count 'agentd: accepted' 40
vgate_assert 22 serial-count 'agentd: session end reason=auth_failed' 40
vgate_assert 22 serial-contains 'agentd: session end reason=auth_required'
vgate_assert 22 serial-contains 'agentd: audit drop JUNK-'
vgate_assert 22 serial-absent '[EXC] parking:'

vgate_assert 22 python-archive tools/gate/spec-support/go-agentd.pyar assert-22-python-01

vgate_run 23 -- \
    --screen '$RUN_DIR/screen-23' \
    --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:4747 \
    --net-tcp-connect-stream 'tools/agentctl/agentctl_mcp.py' \
    --net-tcp-connect-stream-arg stream-selftest \
    --net-tcp-connect-stream-arg '--key-file=$RUN_DIR/mcp.key' \
    --net-tcp-connect-after 'agentd: listen 4747' \
    --script '$RUN_DIR/script-seat.txt' \
    --script2 '$RUN_DIR/script-agentd.txt' --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script-calc.txt' --script3-after 'verb=ui.windows' \
    --script-expect 'agentd: session end reason=client_close' \
    --script-expect-tail 4 --timeout 300

vgate_assert 23 serial-contains 'agentd: auth ok agent=mcp'
vgate_assert 23 serial-contains 'verb=proc.list ok'
vgate_assert 23 serial-contains 'verb=fs.write ok'
vgate_assert 23 serial-contains 'verb=fs.read ok'
vgate_assert 23 serial-contains 'verb=gosh.run ok'
vgate_assert 23 serial-contains 'verb=ui.windows ok'
vgate_assert 23 serial-contains 'verb=ui.input code=cap_required'
vgate_assert 23 output-contains 'NET-TCP-STREAM: ENABLED'
vgate_assert 23 output-contains 'AGENTCTL-MCP: ok initialize'
vgate_assert 23 output-contains 'AGENTCTL-MCP: ok tools-list'
vgate_assert 23 output-contains 'AGENTCTL-MCP: ok proc-list'
vgate_assert 23 output-contains 'AGENTCTL-MCP: ok fs-write'
vgate_assert 23 output-contains 'AGENTCTL-MCP: ok fs-read'
vgate_assert 23 output-contains 'AGENTCTL-MCP: ok gosh-run'
vgate_assert 23 output-contains 'AGENTCTL-MCP: ok ui-windows'
vgate_assert 23 output-contains 'AGENTCTL-MCP: ok capability-denial'
vgate_assert 23 output-contains 'AGENTCTL-MCP: ok redaction'
vgate_assert 23 output-contains 'AGENTCTL-MCP: PASS selftest'
vgate_assert 23 output-contains 'NET-TCP-STREAM: probe exited status=0'
vgate_assert 23 share-equals AGENT/MCP.TXT hello-expect.txt
vgate_assert 23 serial-absent '0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e'
vgate_assert 23 serial-absent 'agentctl-payload-sentinel-44'
vgate_assert 23 serial-absent 'agentctl-stdout-sentinel-44'
vgate_assert 23 serial-absent '[EXC] parking:'

vgate_assert 23 python-archive tools/gate/spec-support/go-agentd.pyar assert-23-python-01
