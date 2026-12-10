# live-hostint.spec — standing host-integration acceptance: all lanes, consent/anti-spoof negatives, suspend/resume, journey, print.
# Credential is the share SECRETS.TXT row bound to GOTABWM; --screen is required for WmctlRegister and the drop display path.
# Run 01's 18-item drop is deliberate: entries 17-18 hit the gesture cap before per-item evaluation, alongside size/kind refusals.
# stale_epoch/bad_mac inbound plants are deleted without apply/toast; guest-planted INBOX files earn no DROP/toast and garbage HOSTINT records are bad_record/deleted.
# Unprivileged clipboard exec is the consent negative: exactly one host-clip out line may appear — the consented monitor write.
# Some revocation paths cannot be planted in class B (per-boot epochs or inaccessible seat-tick pairing); named host tests pin them.
# Run 04 suspend/resume must preserve the clipboard diff and show runner lane_disabled refusals plus seat mask re-adoption.
# Run 05 ordering is load-bearing: wait for GOFILES ready before drop and drop toast before paste; use persistent center-row targets swept bottom-up, with lane-agent pause/resume anchored on auth/export.
# Print degrade is consent-free `saved` because the bare runner has no app bundle; bundled NSPrintPanel path is host-test coverage.
# Print negatives include forged/stale records, absent/directory/oversize payloads, and no record for an unmarked payload; bytes must match.
# Flags-off/no_credential boots are byte-silence controls: no lane directories or markers may be created.
# HOST PREREQUISITES: setup checks the seat and staged guest tools, including GOCOMP.
# exec-order: intentional — consumers exec only after their own markers; terminal notify-focus output is never script-printed.

vgate_name live-hostint "M108e #2329: standing host-integration acceptance -- all lanes + negatives (ADR 0051)"

vgate_share seed-virtiofs
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script-seat.txt <<'EOF'
exec GOTABWM.ELF
EOF

# The post-apply burst, gated on the real CLIP_IN landing: `clip` reads the host text back (h->g
# proven), `clip m108e-guest-copy-02` stores the local write the next seat diff carries out as
# CLIP_OUT (g->h).
vgate_file script-clip.txt <<'EOF'
clip
clip m108e-guest-copy-02
write INBOX/PLANTED.BIN xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
write HOSTINT/DROP-00000042 xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
exec GOCOMP.ELF
EOF

# The post-emit read: the buffer holds the guest text while CLIP_OUT is in flight (the runner's
# echo guard must NOT bounce it back).
vgate_file script-read.txt <<'EOF'
clip
EOF

# run 04: the suspended-era clipboard write — `clip` stores while the clip lane is suspended;
# the emit is deferred until resume (the seat's own deferral evidence: stored under the revoked
# mask, crossing after re-adoption).
vgate_file script-susp.txt <<'EOF'
clip m114c-deferred
EOF

# --- run 05: the through-the-glass 2.0 journey ---
vgate_file script-v2-seat.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOTABWM.ELF
EOF

vgate_file script-v2-apps.txt <<'EOF'
exec -u2000 AGENTD.ELF --allow-exec
exec GOCALC.ELF
exec GOFILES.ELF /host/NFY
EOF

vgate_file script-v2-late.txt <<'EOF'
exec GOSH.ELF -c "export DOCS/HELLO.TXT"
EOF

vgate_setup_python_archive tools/gate/spec-support/live-hostint.pyar setup-01

vgate_setup_python_archive tools/gate/spec-support/live-hostint.pyar setup-02

# --- 01: every lane + every negative, one boot ---
vgate_run 01 -- \
    --screen '$RUN_DIR/screen' \
    --script '$RUN_DIR/script-seat.txt' \
    --script2 '$RUN_DIR/script-clip.txt' --script2-after 'gotabwm: hostint clip-in seq=1' \
    --script3 '$RUN_DIR/script-read.txt' --script3-after 'gotabwm: hostint clip-out seq=1' \
    --host-clipboard --host-pasteboard 'virelai-m108e-clip' \
    --host-clip-in 'm108e-host-paste-01' --host-clip-in-after 'gotabwm: hostint armed' \
    --host-drop \
    --host-drop-file '$RUN_DIR/drop-src/A.QOI' \
    --host-drop-file '$RUN_DIR/drop-src/B.QOI' \
    --host-drop-file '$RUN_DIR/drop-src/C.QOI' \
    --host-drop-file '$RUN_DIR/drop-src/D.QOI' \
    --host-drop-file '$RUN_DIR/drop-src/BIG.BIN' \
    --host-drop-file '$RUN_DIR/drop-src/somedir' \
    --host-drop-file '$RUN_DIR/drop-src/d01' \
    --host-drop-file '$RUN_DIR/drop-src/d02' \
    --host-drop-file '$RUN_DIR/drop-src/d03' \
    --host-drop-file '$RUN_DIR/drop-src/d04' \
    --host-drop-file '$RUN_DIR/drop-src/d05' \
    --host-drop-file '$RUN_DIR/drop-src/d06' \
    --host-drop-file '$RUN_DIR/drop-src/d07' \
    --host-drop-file '$RUN_DIR/drop-src/d08' \
    --host-drop-file '$RUN_DIR/drop-src/d09' \
    --host-drop-file '$RUN_DIR/drop-src/d10' \
    --host-drop-file '$RUN_DIR/drop-src/TAIL1.QOI' \
    --host-drop-file '$RUN_DIR/drop-src/TAIL2.QOI' \
    --host-drop-after 'gotabwm: hostint armed' \
    --host-notify \
    --pointer-virtio '112,702,c;1250,702,c;640,465,c;640,431,c;640,397,c;640,363,c;640,329,c;640,295,c;640,261,c;640,227,c' \
    --pointer-virtio-after 'gotabwm: hostint drop seq=4 name=D.QOI' \
    --script-expect 'clip: m108e-guest-copy-02' --script-expect-tail 130 --timeout 300

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 01 serial-contains 'gotabwm: registered'

vgate_assert 01 output-contains 'host-int: armed lanes=clip,drop,notify epoch='
vgate_assert 01 serial-contains 'gotabwm: hostint armed epoch='
vgate_assert 01 serial-contains 'lanes=clip,drop,notify'

vgate_assert 01 serial-contains 'gotabwm: hostint refuse lane=clip reason=stale_epoch'
vgate_assert 01 serial-contains 'gotabwm: hostint refuse lane=clip reason=bad_mac'
vgate_assert 01 serial-contains 'gotabwm: hostint refuse lane=drop reason=stale_epoch'
vgate_assert 01 serial-contains 'gotabwm: hostint refuse lane=drop reason=bad_mac'
vgate_assert 01 serial-absent 'stale-epoch-plant'
vgate_assert 01 serial-absent 'forged-plant'
vgate_assert 01 serial-absent 'host drop: STALE.QOI'
vgate_assert 01 serial-absent 'host drop: FORGED.QOI'

vgate_assert 01 serial-contains 'gotabwm: hostint refuse lane=drop reason=bad_record'

vgate_assert 01 output-contains 'host-clip: inject len=19'
vgate_assert 01 output-contains 'host-clip: in seq=1 sha256=132b3de9 len=19 truncated=0'
vgate_assert 01 serial-contains 'gotabwm: hostint clip-in seq=1 len=19 sha=132b3de9 truncated=0'
vgate_assert 01 serial-contains 'gotabwm: hostint clip-ind host'
vgate_assert 01 serial-contains 'clip: m108e-host-paste-01'

vgate_assert 01 serial-contains 'clip: stored 19 bytes'
vgate_assert 01 serial-contains 'gotabwm: hostint clip-out seq=1 len=19 sha=49c72bc0'
vgate_assert 01 serial-contains 'gotabwm: hostint clip-ind local'
vgate_assert 01 output-contains 'host-clip: out seq=1 sha256=49c72bc0 len=19'
vgate_assert 01 serial-contains 'clip: m108e-guest-copy-02'
# The consent wall: the unprivileged EL0 exec is refused on slot 39 (EACCES = -7, the gate) and
# never reaches slot 38 -- its bytes cannot cross a lane it was never consented into.
vgate_assert 01 serial-contains 'compose: paste refused rc=-7'
vgate_assert 01 serial-contains 'tasks user-exec exited status=2'

vgate_assert 01 output-contains 'host-drop: inject files=18'
vgate_assert 01 output-contains 'host-drop: file seq=1 name=A.QOI'
vgate_assert 01 output-contains 'host-drop: file seq=2 name=B.QOI'
vgate_assert 01 output-contains 'host-drop: file seq=3 name=C.QOI'
vgate_assert 01 output-contains 'host-drop: file seq=4 name=D.QOI'

vgate_assert 01 serial-contains 'gotabwm: hostint drop seq=1 name=A.QOI'
vgate_assert 01 serial-contains 'gotabwm: hostint drop seq=4 name=D.QOI'
vgate_assert 01 serial-contains 'gotabwm: notify id=0 host drop: A.QOI'

vgate_assert 01 serial-contains 'gotabwm: hostint drop-open name=D.QOI app=GOVIEW.ELF'
vgate_assert 01 serial-contains 'gview: open id='

vgate_assert 01 serial-contains 'gotabwm: hostint notify-out seq=1'
vgate_assert 01 output-contains 'host-notify: dropped reason=no_bundle seq=1 n=1'
# The credential and payload text never reach serial or runner stdout.
vgate_assert 01 serial-absent 'm108ekeym108ekey'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/live-hostint.pyar assert-01-python-01

# --- 02: flags-off is byte-silent across the whole arc ---
vgate_run 02 -- \
    --screen '$RUN_DIR/screen-02' \
    --virtio-fs '$RUN_DIR/off-share' \
    --script '$RUN_DIR/script-seat.txt' \
    --script-expect 'gotabwm: mode live' --script-expect-tail 10 --timeout 180

vgate_assert 02 serial-contains 'gotabwm: registered'
vgate_assert 02 serial-contains 'gotabwm: mode live'
vgate_assert 02 serial-absent 'gotabwm: hostint'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 python-archive tools/gate/spec-support/live-hostint.pyar assert-02-python-01

# --- 03: no_credential refuses every lane at arm ---
# The share has the seat but NO `host-int` row: all three flags request lanes, the one
# credential load fails, and each requested lane logs its own no_credential -- the boot
# continues with every lane dead (fail closed per lane, never a boot failure) and nothing is
# created.
vgate_run 03 -- \
    --screen '$RUN_DIR/screen-03' \
    --virtio-fs '$RUN_DIR/nocred-share' \
    --host-clipboard --host-drop --host-notify \
    --script '$RUN_DIR/script-seat.txt' \
    --script-expect 'gotabwm: mode live' --script-expect-tail 8 --timeout 180

vgate_assert 03 output-contains 'host-int: refuse lane=clip reason=no_credential'
vgate_assert 03 output-contains 'host-int: refuse lane=drop reason=no_credential'
vgate_assert 03 output-contains 'host-int: refuse lane=notify reason=no_credential'
vgate_assert 03 serial-contains 'gotabwm: registered'
vgate_assert 03 serial-contains 'gotabwm: mode live'
vgate_assert 03 serial-absent 'gotabwm: hostint'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 python-archive tools/gate/spec-support/live-hostint.pyar assert-03-python-01

# --- 04: runtime lane suspend/resume + send-file over the bus ---
vgate_run 04 -- \
    --screen '$RUN_DIR/screen-04' \
    --script '$RUN_DIR/script-seat.txt' \
    --script2 '$RUN_DIR/script-susp.txt' --script2-after 'lanes=notify' \
    --host-clipboard --host-pasteboard 'virelai-m114c-clip' \
    --host-clip-in 'm114c-suspended-paste' --host-clip-in-after 'lanes=notify' \
    --host-drop \
    --host-drop-file '$RUN_DIR/send-src/SENDME.QOI' \
    --host-drop-after 'lanes=notify' \
    --host-notify \
    --host-cmd-after 'gotabwm: hostint armed:lane-clipboard' \
    --host-cmd-after 'gotabwm: hostint armed:lane-drop' \
    --host-cmd-after 'lanes=notify:send-file' \
    --host-cmd-after 'clip: stored 14 bytes:lane-clipboard' \
    --host-cmd-after 'clip: stored 14 bytes:lane-drop' \
    --host-cmd-after 'gotabwm: hostint clip-out seq=1:send-file' \
    --script-expect 'gotabwm: notify id=0 host drop: SENDME.QOI' --script-expect-tail 10 --timeout 300

vgate_assert 04 output-contains 'host-int: armed lanes=clip,drop,notify epoch='
vgate_assert 04 output-contains 'host-int: armed lanes=notify epoch='
vgate_assert 04 serial-contains 'lanes=notify'
vgate_assert 04 serial-contains 'lanes=clip,notify'
vgate_assert 04 serial-count 'lanes=clip,drop,notify' 2

vgate_assert 04 output-contains 'host-ui: cmd=lane-clipboard vm=1 state=performed'
vgate_assert 04 output-contains 'host-ui: cmd=lane-drop vm=1 state=performed'
vgate_assert 04 output-contains 'host-ui: cmd=send-file vm=1 state=disabled'
vgate_assert 04 output-contains 'host-ui: cmd=send-file vm=1 state=performed'

vgate_assert 04 output-contains 'host-int: refuse lane=clip reason=lane_disabled'
vgate_assert 04 output-contains 'host-int: refuse lane=drop reason=lane_disabled'

vgate_assert 04 serial-contains 'clip: stored 14 bytes'
vgate_assert 04 serial-contains 'gotabwm: hostint clip-out seq=1 len=14'

vgate_assert 04 output-contains 'host-drop: send files=1'
vgate_assert 04 output-contains 'host-drop: file seq=1 name=SENDME.QOI'
vgate_assert 04 serial-contains 'gotabwm: hostint drop seq=1 name=SENDME.QOI'
vgate_assert 04 serial-contains 'gotabwm: notify id=0 host drop: SENDME.QOI'
vgate_assert 04 serial-contains 'gotabwm: hostint notify-out seq=1'
vgate_assert 04 output-contains 'host-notify: dropped reason=no_bundle seq=1 n=1'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 python-archive tools/gate/spec-support/live-hostint.pyar assert-04-python-01

# --- 05: the through-the-glass 2.0 journey, one boot ---
# The ordering spine (each edge is causal, none is a sleep): armed -> GOFILES declares focused
# -> the drop gesture lands TRIP.QOI and its action toast stages for the notify lane AND the
# center -> the paste input types into the still-focused GOFILES and `copied SRC.TXT` is the
# NEWEST notify-out (seq=2, sender=tab) -> the first press opens the center on the clock chrome,
# the second clicks history row 0 — the drop's persistent row carries the same drop-open action
# the toast did, with NO expiry window to race -> GOVIEW opens -> the runner's TCP connect, held
# on the paste toast, only now reaches agentd -> `agentd: auth ok` pauses the agentctl stream
# child (lane-agent SIGSTOP) and releases script3's GOCALC+export -> the seat drains the REQ
# under a frozen agent and `hostint outbox seq=1` resumes the child (SIGCONT) -> the `full`
# journey completes -> session end fires `notify-click`: the last consumed record is the GOFILES
# toast, so the bare runner emits a signed NFOCUS{sender} and the seat focuses the tab.
vgate_run 05 -- \
    --screen '$RUN_DIR/screen-05' \
    --via-virtio \
    --net '$RUN_DIR/cap05.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:4747 \
    --net-tcp-connect-stream 'tools/agentctl/agentctl.py' \
    --net-tcp-connect-stream-arg harness \
    --net-tcp-connect-stream-arg '--journey=full' \
    --net-tcp-connect-stream-arg '--key-file=$RUN_DIR/devin.key' \
    --net-tcp-connect-after 'gofiles: notify sent copied SRC.TXT' \
    --script '$RUN_DIR/script-v2-seat.txt' \
    --script2 '$RUN_DIR/script-v2-apps.txt' --script2-after 'gotabwm: hostint armed' \
    --script3 '$RUN_DIR/script-v2-late.txt' --script3-after 'agentd: auth ok agent=devin' \
    --host-drop \
    --host-drop-file '$RUN_DIR/drop-src/TRIP.QOI' \
    --host-drop-after 'gofiles: ready' \
    --host-notify \
    --host-outbox --host-outbox-dir '$RUN_DIR/dest05' \
    --input-string 'Gcglp' \
    --input-string-after 'gotabwm: notify id=0 host drop: TRIP.QOI' \
    --pointer-virtio '320,10,c;1250,702,c;640,465,c;640,431,c;640,397,c;640,363,c;640,329,c;640,295,c;640,261,c;640,227,c' \
    --pointer-virtio-after 'gotabwm: agent verb ui.windows' \
    --host-cmd-after 'agentd: auth ok agent=devin:lane-agent' \
    --host-cmd-after 'gotabwm: hostint outbox seq=1:lane-agent' \
    --host-cmd-after 'agentd: session end:notify-click' \
    --script-expect 'gotabwm: hostint notify-focus seq=1 id=' --script-expect-tail 95 --timeout 300

vgate_assert 05 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 05 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 05 serial-contains 'gotabwm: registered'

vgate_assert 05 output-contains 'host-int: armed lanes=drop,notify,outbox epoch='
vgate_assert 05 serial-contains 'gotabwm: hostint armed epoch='
vgate_assert 05 serial-contains 'lanes=drop,notify,outbox'

vgate_assert 05 output-contains 'host-drop: inject files=1'
vgate_assert 05 output-contains 'host-drop: file seq=1 name=TRIP.QOI'
vgate_assert 05 serial-contains 'gotabwm: hostint drop seq=1 name=TRIP.QOI'
vgate_assert 05 serial-contains 'gotabwm: notify id=0 host drop: TRIP.QOI'
vgate_assert 05 serial-contains 'gotabwm: hostint drop-open name=TRIP.QOI app=GOVIEW.ELF'
vgate_assert 05 serial-contains 'gview: open id='

vgate_assert 05 serial-contains 'gofiles: notify sent copied SRC.TXT'
vgate_assert 05 serial-contains 'gotabwm: hostint notify-out seq=1'
vgate_assert 05 serial-contains 'gotabwm: hostint notify-out seq=2'
vgate_assert 05 output-contains 'host-notify: dropped reason=no_bundle seq=1 n=1'
vgate_assert 05 output-contains 'host-notify: dropped reason=no_bundle seq=2 n=2'

vgate_assert 05 output-contains 'host-ui: cmd=notify-click vm=1 state=performed'
vgate_assert 05 output-contains 'host-notify: click-focus id='
vgate_assert 05 serial-contains 'gotabwm: hostint notify-focus seq=1 id='
vgate_assert 05 serial-contains 'gotabwm: tab focus id='
vgate_assert 05 serial-contains 'gotabwm: host focus id='

vgate_assert 05 serial-contains 'gosh: export staged name=HELLO.TXT'
vgate_assert 05 serial-contains 'gotabwm: hostint outbox seq=1 name=HELLO.TXT'
vgate_assert 05 output-contains 'host-outbox: file seq=1 name=HELLO.TXT'

vgate_assert 05 serial-contains 'agentd: start exec=on'
vgate_assert 05 serial-contains 'agentd: listen 4747'
vgate_assert 05 serial-contains 'agentd: auth ok agent=devin'
vgate_assert 05 serial-contains 'agentd: session end reason=line_too_long'
vgate_assert 05 output-contains 'NET-TCP-STREAM: ENABLED'
vgate_assert 05 output-contains 'AGENTCTL: PASS full'
vgate_assert 05 output-contains 'NET-TCP-STREAM: probe exited status=0'
vgate_assert 05 output-contains 'host-agent: watch'
vgate_assert 05 output-contains 'host-agent: session open agent=devin'
vgate_assert 05 output-contains 'host-agent: session close agent=devin'
vgate_assert 05 output-contains 'host-agent: lane paused pid='
vgate_assert 05 output-contains 'host-agent: lane resumed pid='
vgate_assert 05 output-contains 'host-ui: cmd=lane-agent vm=1 state=performed paused=1'
vgate_assert 05 output-contains 'host-ui: cmd=lane-agent vm=1 state=performed paused=0'

vgate_assert 05 serial-contains 'gotabwm: agent watch'
vgate_assert 05 serial-contains 'gotabwm: agent session open agent=devin'
vgate_assert 05 serial-contains 'gotabwm: agent session close agent=devin'

vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'agentd: auth fail'
vgate_assert 05 serial-absent 'm108ekeym108ekey'
vgate_assert 05 serial-absent 'a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5'
vgate_assert 05 serial-absent '0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a'
vgate_assert 05 python-archive tools/gate/spec-support/live-hostint.pyar assert-05-python-01

# --- 06: drag a file out of a guest window ---
vgate_file script2-06.txt <<'EOF2'
exec GOFILES.ELF /host/DRAGX
EOF2

vgate_run 06 -- \
    --screen '$RUN_DIR/screen-06' \
    --via-virtio \
    --script '$RUN_DIR/script-seat.txt' \
    --script2 '$RUN_DIR/script2-06.txt' --script2-after 'gotabwm: hostint armed' \
    --host-outbox --host-outbox-dir '$RUN_DIR/dest06' \
    --pointer-virtio '40,62,d;300,120;700,200;1279,300;1279,300,u' \
    --pointer-virtio-after 'gofiles: ready' \
    --script-expect 'gofiles: drag end delivered' --script-expect-tail 8 --timeout 300

vgate_assert 06 serial-contains 'gofiles: ready'
vgate_assert 06 serial-contains 'gofiles: list /host/DRAGX n=1'
vgate_assert 06 output-contains 'host-int: armed lanes=outbox epoch='
vgate_assert 06 serial-contains 'lanes=outbox'
vgate_assert 06 serial-contains 'gofiles: drag arm EDGE.TXT text/plain'
vgate_assert 06 serial-contains 'gotabwm: drag arm id='

vgate_assert 06 serial-contains 'gotabwm: hostint dragout seq=1 name=GuestDrag.txt'
vgate_assert 06 serial-contains 'gofiles: drag end delivered'
vgate_assert 06 output-contains 'host-dragout: staged seq=1 name=GuestDrag.txt'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 python-archive tools/gate/spec-support/live-hostint.pyar assert-06-python-01

# --- 07: the seat speaks: say -> SPEAK -> synth ---
vgate_file script2-07.txt <<'EOF2'
exec GOSH.ELF -c "say hello"
EOF2

vgate_run 07 -- \
    --screen '$RUN_DIR/screen-07' \
    --script '$RUN_DIR/script-seat.txt' \
    --script2 '$RUN_DIR/script2-07.txt' --script2-after 'gotabwm: hostint armed' \
    --host-speech \
    --script-expect 'gotabwm: hostint speak seq=1' --script-expect-tail 15 --timeout 300

vgate_assert 07 serial-contains 'gotabwm: registered'

vgate_assert 07 output-contains 'host-int: armed lanes=speech epoch='
vgate_assert 07 serial-contains 'gotabwm: hostint armed epoch='
vgate_assert 07 serial-contains 'lanes=speech'

vgate_assert 07 serial-contains 'gosh: say queued len=5'
vgate_assert 07 serial-contains 'gotabwm: hostint speak seq=1 len=5 sha=2cf24dba'
vgate_assert 07 output-contains 'host-speech: speak seq=1 sha256=2cf24dba len=5'
vgate_assert 07 serial-absent '[EXC] parking:'
vgate_assert 07 python-archive tools/gate/spec-support/live-hostint.pyar assert-07-python-01

# --- 08: print through the glass ---
# host-print arms lane_print; the arm holds PRINT/ (pre-seeded with the refusal plants — the
# runner's mkdir is idempotent, the Swift unit test pins dir creation).
vgate_file script2-08.txt <<'EOF2'
exec GOREADER.ELF /host/PRINTSRC.PDF
EOF2

vgate_run 08 -- \
    --screen '$RUN_DIR/screen-08' \
    --script '$RUN_DIR/script-seat.txt' \
    --script2 '$RUN_DIR/script2-08.txt' --script2-after 'gotabwm: hostint armed' \
    --host-print --host-print-dir '$RUN_DIR/printdest' \
    --via-virtio \
    --input-chords 'p' --input-chords-after 'goreader: ready' \
    --script-expect 'gotabwm: hostint print seq=1' --script-expect-tail 40 --timeout 300

vgate_assert 08 serial-contains 'gotabwm: registered'

vgate_assert 08 output-contains 'host-int: armed lanes=print epoch='
vgate_assert 08 serial-contains 'gotabwm: hostint armed epoch='
vgate_assert 08 serial-contains 'lanes=print'

vgate_assert 08 serial-contains 'goreader: print PRINTSRC.PDF bytes=1184'
vgate_assert 08 serial-contains 'gotabwm: hostint print seq=1 name=PRINTSRC.PDF'
vgate_assert 08 output-contains 'host-print: saved seq=1 name=PRINTSRC.PDF'
# Seat-side PREQ plants: every refusal named. (Host-side bad_mac/ stale_epoch on tag 11 are
# pinned class-A by HostPrintTests — a planted outbound record would race the seat's own
# MAC/epoch sweep, so class B plants refuse on the PREQ side where the seat alone answers.)
vgate_assert 08 serial-contains 'gotabwm: hostint refuse lane=print reason=gone'
vgate_assert 08 serial-contains 'gotabwm: hostint refuse lane=print reason=unsupported_kind'
vgate_assert 08 serial-contains 'gotabwm: hostint refuse lane=print reason=payload_too_large'

vgate_assert 08 serial-absent 'UNMARKED'
vgate_assert 08 serial-absent '[EXC] parking:'
vgate_assert 08 python-archive tools/gate/spec-support/live-hostint.pyar assert-08-python-01

# --- 09: flags-off — the print verb names lane_disabled ---
vgate_run 09 -- \
    --screen '$RUN_DIR/screen-09' \
    --virtio-fs '$RUN_DIR/off-share' \
    --script '$RUN_DIR/script-seat.txt' \
    --script2 '$RUN_DIR/script2-08.txt' --script2-after 'gotabwm: mode live' \
    --via-virtio \
    --input-chords 'p' --input-chords-after 'goreader: ready' \
    --script-expect 'goreader: print refused lane_disabled' \
    --script-expect-tail 10 --timeout 180

vgate_assert 09 serial-contains 'gotabwm: registered'
vgate_assert 09 serial-contains 'goreader: ready'
vgate_assert 09 serial-contains 'goreader: print refused lane_disabled'
vgate_assert 09 serial-absent 'gotabwm: hostint'
vgate_assert 09 serial-absent '[EXC] parking:'
vgate_assert 09 python-archive tools/gate/spec-support/live-hostint.pyar assert-09-python-01

# --- 10: (audit R5 F1) — lane-dir interference bounds ---
vgate_setup_python_archive tools/gate/spec-support/live-hostint.pyar setup-03

vgate_run 10 -- \
    --screen '$RUN_DIR/screen-10' \
    --virtio-fs '$RUN_DIR/flood-share' \
    --script '$RUN_DIR/script-seat.txt' \
    --script2 '$RUN_DIR/script-read.txt' --script2-after 'gotabwm: hostint clip-in seq=1' \
    --host-clipboard --host-pasteboard 'virelai-r10-clip' \
    --host-clip-in 'r10-paste' --host-clip-in-after 'gotabwm: hostint armed' \
    --host-outbox --host-outbox-dir '$RUN_DIR/dest10' \
    --host-speech \
    --script-expect 'gotabwm: hostint outbox seq=1' --script-expect-tail 40 --timeout 300

vgate_assert 10 serial-contains 'gotabwm: registered'
vgate_assert 10 output-contains 'host-int: armed lanes=clip,outbox,speech epoch='
vgate_assert 10 serial-contains 'gotabwm: hostint armed epoch='

vgate_assert 10 serial-contains 'gotabwm: hostint refuse lane=dirlist reason=name_rejected'
vgate_assert 10 serial-contains 'gotabwm: hostint clip-in seq=1'
vgate_assert 10 serial-contains 'clip: r10-paste'

vgate_assert 10 serial-contains 'gotabwm: hostint refuse lane=outbox reason=name_rejected'
vgate_assert 10 serial-contains 'gotabwm: hostint outbox seq=1 name=PAYLOAD.TXT'
vgate_assert 10 output-contains 'host-outbox: file seq=1 name=PAYLOAD.TXT'

vgate_assert 10 serial-exact 'gotabwm: hostint refuse lane=speech reason=io_error' 1
vgate_assert 10 serial-absent 'POISON'
vgate_assert 10 serial-absent 'BAD;NAME'
vgate_assert 10 serial-absent '[EXC] parking:'
vgate_assert 10 python-archive tools/gate/spec-support/live-hostint.pyar assert-10-python-01
