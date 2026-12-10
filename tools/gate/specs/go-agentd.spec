# go-agentd.spec -- M98 (#2145, ADR 0044) + M109b (#2398, ADR 0052)
# + M109c (#2399, ADR 0052 D4): the audit trail. Every dispatch — allowed
# and refused — plus each auth outcome and session open/close leaves a
# MAC'd RCPT-<epoch>-<seq> file in AGENT/AUDIT/, and the python legs below
# verify those receipts on the share against the pinned agent-hmac row
# (the M108 lane shape: one record per file, bounded, signed).
# class-B: the agent control channel. Run 01 is the full journey on a
# live seat under virelai-agent/2: the Ed25519 handshake names agent
# devin, all the verbs green (fs depth, streamed gosh.run, the
# ui.screenshot stream, the gosh.spawn non-blocking launch — a spawned
# `sleep 20` answering its pid at once and an `exec GOEDIT.ELF` desk-app
# launch landing the Edit row, card #3900), the whole in-session
# refusal matrix, the gosh.run kill path, and a second peer's SYN
# refused while the session stays intact. Runs 02-04 are the auth
# negatives (bad signature,
# pre-auth verb, mute client); run 05 is --allow-exec off with no seat
# (verb_disabled + seat_absent); runs 06-08 are the v1 startup postures
# (privileged, no credential, no sandbox root). Run 09 is the cap-absent
# negative: viewer declares process only, every other verb refuses
# cap_required:<cap>. Run 10 is the revoked-credential negative
# (agent_revoked), run 11 the unknown-id negative (agent_unknown).
# Runs 12-14 are the new ADR 0052 D1 postures: no AGENTS.TXT
# (no-keyring), an unparseable keyring (keyring-malformed), and no
# AGENT/AUDIT lane (no-audit). Every run asserts the never-logged
# sentinels. Run 15 is M139b (#2780): the `input` journey — ui.input
# types "hi" and clicks into the focused GOEDIT pane over WM_RPC
# kind 29, the next ui.screenshot sees the repaint, and the named
# refusals (agent_input_no_focus, too_large, bad_request) land. Run 16
# is #2977: ui.screenshot scale=1 streams the full 1280x720 RGB565 frame
# through slot-88 12-row bands under a per-session 2 s rate bound, and
# the spec's python diffs it downsampled against the scale=8 capture.
# Run 17 is #2985: the `geom` journey — ui.geometry query over a two-pane
# split (each answer diffed against the seat's `gotabwm: layout` lines),
# sash percent=30, and move to space 1 over WM_RPC kind 30. Run 18 is
# the `geom-deny` leg: watcher declares `window` only, so query serves
# while move/sash refuse cap_required:input, and WMRPCPROBE.ELF's bound
# kind-30 frame hears win_geometry_denied from the seat itself. Run 23
# is #4004: the bounded MCP adapter over the unchanged agentd wire —
# initialize/tools/list plus proc.list, fs write/read, ui.windows and a
# cap_required:input refusal all arrive through MCP JSON-RPC.
#
# The agent credentials are five pinned Ed25519 seeds; each reaches its
# harness through $RUN_DIR/<agent>.key (agent id + seed hex, never argv)
# and the PUBLIC halves reach the guest in AGENTS.TXT (world-readable by
# design — private keys never enter the VM, ADR 0052 D1). The legacy
# agent-hmac row stays app-bound to AGENTD.ELF: posture check 2 keeps it
# as the no-credential probe (it is the M109c receipt key, not the door
# key). AGENT/SEED.TXT, SUB/DEEP.TXT, WIDE.TXT and the HELLO/NEW
# expectations are imported from tools/agentctl/agentctl.py so the
# fixtures live in one place.
#
# Runs 07/08/12/13/14 need DIFFERENT shares (no agent-hmac row / no
# AGENT/ / no AGENTS.TXT / a malformed keyring / no AUDIT lane). A later
# --cvc-file in a run's own flags overrides the armed share for that
# boot only, which is how one spec covers every absent-resource posture.
#
# Run 01 stages GOCALC LAST for the task pool: scheduler.max_tasks was 16
# (64 after M129b / #2611) and a Go runtime holds ~4 slots (main + sysmon
# + startup Ms), so seat + Calc + agentd + a gosh.run child could not
# coexist. The journey's
# gosh.run calls all land before ui.windows, so Calc execs when the
# first 'verb=ui.windows' marker prints -- the harness then polls
# ui.windows until the Calc row registers, and ui.screenshot runs after
# the focused Calc is up.
#
# ui.windows rides the M97g-F2 bind (owner ruling 2026-10-13): agentd
# opens its own undeclared window on the first call, walks the ownership
# challenge, and its bound kind-16 page requests quote the session
# token. The 'gotabwm: rpc bind id=' marker is the serial proof.
#
# ui.screenshot rides slot 88 sys_scanout_read (ADR 0007 amendment,
# M109b): a bounded read-only scanout copy through uaccess; the verb
# refuses seat_absent when no seat is registered before touching it.
#
# HOST PREREQ:
#   bash tools/go/build-agentd.sh  -> .build/go/AGENTD.ELF
#   bash tools/go/build-gosh.sh    -> .build/go/GOSH.ELF
#   bash tools/go/build-gotabwm.sh -> .build/go/GOTABWM.ELF
#   bash tools/go/build-gocalc.sh  -> .build/go/GOCALC.ELF
#   bash tools/go/build-goedit.sh  -> .build/go/GOEDIT.ELF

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

# Run 18's deny leg: GOCALC is the query target, WMRPCPROBE is the
# in-guest non-AGENTD sender whose bound kind-30 frame must hear
# win_geometry_denied.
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

# Runs 19/20 (R4-F1 #3390): the plant runs inside the guest — GOSH
# (-c, headless) sources PLANT.SH, which creates /host/AGENTD.ELF as
# uid_user and then execs it; the monitor script then tries the name
# through both the plain and the -u2000 admin spawns.
vgate_file script-plant.txt <<'EOF'
exec GOSH.ELF -c "source /host/PLANT.SH"
EOF

vgate_file script-refuse.txt <<'EOF'
exec AGENTD.ELF
exec -u2000 AGENTD.ELF
EOF

# ---- 01: the full journey on a live seat -------------------------------------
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

# M109c: the journey's dispatch receipts land in AGENT/AUDIT/ — allowed
# and refused alike, every one MAC-verified under the agent-hmac row, and
# no payload bytes (size+sha256_8 only; the cmd text exception is the
# ADR's own). The lane caps at 64 files, so asserts are set-membership,
# not counts.
vgate_assert 01 python-archive tools/gate/spec-support/go-agentd.pyar assert-01-python-02

# ---- 02: wrong signature -> auth_failed, damped relisten ----------------------
# Runs 02-03 assert probe status=1 on purpose: the harness exits hard after
# a refused session (the peer-vanished shape), which the runner answers
# with RST -- the frame that releases the guest's socket machine back to
# .listen so the second 'agentd: listen 4747' lands inside the tail.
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

# ---- 03: a verb first -> auth_required ---------------------------------------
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

# ---- 04: a silent client -> auth_timeout inside 15 s --------------------------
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

# ---- 05: no --allow-exec, no seat ---------------------------------------------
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

# ---- 06: exec -u0 refuses privileged before any Listen ------------------------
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

# ---- 07: no agent-hmac row refuses before any Listen --------------------------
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

# ---- 08: no AGENT/ directory refuses before any Listen ------------------------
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

# ---- 09: caps resolved per session — cap-absent negative per verb -------------
# viewer declares `process` only: the ready line advertises just the proc
# verbs, each other verb refuses cap_required:<cap> by name, and the one
# held cap still serves.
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

# M109c: the cap-absent refusals are receipted too — viewer's session on a
# small share (no rotation) shows open, the allowed proc.list, the five
# named cap_required results, and the close, all MAC-verified.
vgate_assert 09 python-archive tools/gate/spec-support/go-agentd.pyar assert-09-python-01

# ---- 10: a revoked credential refuses by name --------------------------------
# bobby's row is listed AND revoked: the signature is valid under the
# listed key and still refused agent_revoked — revocation wins over
# listing (ADR 0052 D1/D2).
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

# M109c: a refused credential is receipted by name — the claimed agent id
# and its agent_revoked verdict are on the share, MAC-verified.
vgate_assert 10 python-archive tools/gate/spec-support/go-agentd.pyar assert-10-python-01

# ---- 11: an unlisted id refuses by name ---------------------------------------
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

# M109c: an unlisted id is receipted by the name it claimed.
vgate_assert 11 python-archive tools/gate/spec-support/go-agentd.pyar assert-11-python-01

# ---- 12: no AGENTS.TXT refuses no-keyring before any Listen -------------------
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

# ---- 13: an unparseable keyring refuses keyring-malformed ---------------------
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

# ---- 14: no AGENT/AUDIT lane refuses no-audit before any Listen ---------------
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

# ---- 15: M139b — ui.input drives the focused pane ------------------------------
# devin now declares `input` (AGENTS.TXT above). GOEDIT execs after the
# first ui.windows request — the task-pool staging run 01 uses — and the
# input journey types "hi" plus a click into the focused Edit pane over
# kind-29, then re-shoots the framebuffer: the repaint (the status row's
# dirty `*` and the inserted glyphs) IS the pixels-changed proof. The
# reds assert the seat's refusal name verbatim (agent_input_no_focus for
# a non-focused win), the 64-event bound (too_large), and the malformed
# shapes (bad_request).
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

# M139b: the ui.input dispatches are receipted — the applied batch AND
# the named refusals — and the receipts carry win/events only, never the
# event bytes.
vgate_assert 15 python-archive tools/gate/spec-support/go-agentd.pyar assert-15-python-01

# ---- 16: ui.screenshot scale=1 — the full-resolution read (#2977) --------------
# Card #2977 (ADR 0044 D3 amendment): ui.screenshot takes an optional
# `scale` — 8 is the 160x90 thumbnail (default, unbound), 1 is the whole
# 1280x720 frame read in 12-row slot-88 bands and streamed through the
# chunk path (1,843,200 bytes). A second scale=1 inside the per-session
# 2 s bound is rate_limited; every other scale is bad_request. The
# journey saves both frames into $RUN_DIR and the python leg downsamples
# the full frame at the thumbnail's own sampling grid and diffs it
# against the same run's scale=8 capture within a small per-channel
# tolerance. GOCALC stages on the first ui.windows marker, as in run 01.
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

# The full frame downsampled at the thumbnail's 8:1 grid must match the
# same run's scale=8 capture — same source pixels, same conversion — to
# within a small per-channel tolerance (a repaint may land between the
# two reads). At most 5% of thumbnail pixels may drift.
vgate_assert 16 python-archive tools/gate/spec-support/go-agentd.pyar assert-16-python-01

# ---- 17: card #2985 — ui.geometry query/sash/move over kind 30 -----------------
# devin holds window+input. GOCALC and GOEDIT exec together on the first
# ui.windows marker; the journey splits the focused pane through
# ui.input's ctrl+shift+v chord, queries both panes (each AGENTCTL geom
# line is diffed against the seat's own `gotabwm: layout` below), sets
# the sash to 30 %, and moves a window to space 1 — where ui.windows no
# longer lists it. The reds land bad_request, win_geometry_bad_op and
# win_geometry_no_window by name.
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

# Every AGENTCTL geom line must name the rect the seat's own layout line
# reports for the same window id — the query is the seat's geometry, not
# a second opinion.
vgate_assert 17 python-archive tools/gate/spec-support/go-agentd.pyar assert-17-python-01

# The ui.geometry dispatches are receipted — the applied ops AND the
# named refusals.
vgate_assert 17 python-archive tools/gate/spec-support/go-agentd.pyar assert-17-python-02

# ---- 18: card #2985 — the cap split + the non-AGENTD sender --------------------
# watcher declares `window` only: query serves (observation), move and
# sash refuse cap_required:input (the M139b drive grant) before any
# kind-30 frame. WMRPCPROBE.ELF is the in-guest non-AGENTD sender: its
# bound kind-30 frame hears win_geometry_denied from the seat itself.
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

# The watcher's dispatches are receipted too — query ok and both
# cap_required:input refusals.
vgate_assert 18 python-archive tools/gate/spec-support/go-agentd.pyar assert-18-python-01

# ---- 19: R4-F1 #3390 — in-guest plant + exec must not bind the name --------
# The issue's path verbatim: a boot with no provisioned AGENTD.ELF. GOSH
# (uid_user) plants /host/AGENTD.ELF and execs it through sys_exec; the
# kernel refuses the recorded name (no uid_system OWNERS row) before any
# spawn — no uid_agent, no fleet-row words, no kind-29/30 admission is
# ever possible. The monitor then retries the same planted file through
# the plain and -u2000 spawns: admin paths refuse identically.
vgate_run 19 -- \
    --cvc-file '$RUN_DIR/unprov-share' \
    --script '$RUN_DIR/script-plant.txt' \
    --script2 '$RUN_DIR/script-refuse.txt' --script2-after 'gosh: AGENTD.ELF: not found' \
    --script-expect 'exec refused (name_unprovisioned' --script-expect-tail 2 --timeout 120

vgate_assert 19 serial-contains 'exec: loaded GOSH.ELF'
vgate_assert 19 serial-contains 'plant-done'
# The EL0 exec refused: GOSH's seam folds the kernel's EACCES into its
# own not-found line, and the loader's receipt names the real verdict.
vgate_assert 19 serial-contains 'gosh: AGENTD.ELF: not found'
vgate_assert 19 serial-contains 'verdict=refused:name_unprovisioned name=AGENTD.ELF'
# Both monitor-side spawns refuse the planted file by name.
vgate_assert 19 serial-count 'exec refused (name_unprovisioned' 2
# Nothing ever spawned under the recorded name.
vgate_assert 19 serial-absent 'exec: loaded AGENTD.ELF'

# ---- 20: R4-F1 #3390 — a uid_user OWNERS row is not a provision ------------
# The strongest squat shape: the image is present AND OWNERS.TXT names
# it — but owned by uid_user, not uid_system. Exec must still refuse:
# the provision test is the owner, not the row's existence.
vgate_run 20 -- \
    --cvc-file '$RUN_DIR/userown-share' \
    --script '$RUN_DIR/script-refuse.txt' \
    --script-expect 'exec refused (name_unprovisioned' --script-expect-tail 2 --timeout 120

vgate_assert 20 serial-count 'exec refused (name_unprovisioned' 2
vgate_assert 20 serial-contains 'verdict=refused:name_unprovisioned name=AGENTD.ELF'
vgate_assert 20 serial-absent 'exec: loaded AGENTD.ELF'

# ---- 21: #3391 F2 — a refused receipt write fails the lane closed -----------
# auditro-share's AUDIT lane is staged read-only on the host: the session
# open receipt is the first write, its EACCES is the named-degraded mark
# (`agentd: audit full`), and every dispatch after refuses audit_full
# rather than run unreceipted — the trail goes silent only because the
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

# The dead lane writes nothing — the refused session leaves no receipts.
vgate_assert 21 python-archive tools/gate/spec-support/go-agentd.pyar assert-21-python-01

# ---- 22: #3391 F3/F8 — connect-spam cannot evict the lane's evidence --------
# spamaudit-share carries 30 real older-epoch receipts. The spam client
# re-SYNs on every 'agentd: listen 4747' sighting (the daemon's own
# relisten is the sequential-session clock): 40 refused sessions, each a
# bad-signature payload. The ender client skips 40 sightings and its
# pre-auth payload answers auth_required — the run's deterministic end
# marker. Mid-boot, script3 clones foreign + lowercase junk into the
# lane: the per-emit re-list counts and rotates it ahead of evidence.
vgate_setup_python_archive tools/gate/spec-support/go-agentd.pyar setup-03

# The plants run while the spam sessions cycle: lowercase receipt-shaped
# names and plain junk, cloned into the lane mid-boot (F8's hole was that
# names snapshot at start never re-listed).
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
# F8: planted foreign names rotate out ahead of the evidence (the drop
# marker prints them sanitized — JUNK sorts ahead of RCPT-).
vgate_assert 22 serial-contains 'agentd: audit drop JUNK-'
vgate_assert 22 serial-absent '[EXC] parking:'

# F3+F8: 41 refused sessions produced <= ~8 coalesced auth_fail receipts
# (one per auditRefuseBatch plus the boot's first), all 30 staged
# evidence receipts survive, and the lane never passed its 64 bound.
vgate_assert 22 python-archive tools/gate/spec-support/go-agentd.pyar assert-22-python-01

# ---- 23: #4004 — the bounded MCP adapter over the unchanged wire -------------
# `agentctl_mcp.py stream-selftest` is the runner stream child: it spawns
# the real MCP stdio server with pipes, bridges those pipes to the
# runner-owned guest byte stream over the private AF_UNIX rendezvous, then
# drives initialize/tools/list/tools/call as a synchronous MCP client.
# `mcp` declares file+process+window+term but not input, so the same MCP
# session proves the green proc/fs/ui legs and the structured
# cap_required:input tool error. No adapter process listens on TCP.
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

# The adapter's own redaction check runs inside the stream child; this
# python half proves the runner output the gate captures stayed clean of
# the seed, file payload and command stdout too.
vgate_assert 23 python-archive tools/gate/spec-support/go-agentd.pyar assert-23-python-01
