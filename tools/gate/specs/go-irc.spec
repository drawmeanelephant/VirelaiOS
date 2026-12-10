# go-irc.spec -- GOIRC.ELF protocol core and tabapp UI against hermetic
# IRC/WebSocket fixtures: rejoin, plaintext consent, mention toast/focus,
# session restore, stored config, SASL, TLS, and named transport refusals.
# Plaintext is refused before dialing unless consent is stored; No is the
# dialog default. `--sasl acct:pass` must refuse before dialing, and no SASL
# secret may appear in argv or serial output.
# Runs 07/08 are the K=3 acceptance pair. The armed share persists across
# iterations, so run 07 removes SESSION.TABS/NOTIFY.HIST/SNAPSHOT.BUNDLE
# and fixture connection budgets are counted per iteration.
# The pinned-root virelai_gate_roots binary is staged as GOIRC.ELF; fixture
# transcripts in $RUN_DIR/ircd-<port>.log are evidence.
# exec-order: assert-proven -- terminal markers come from app/seat/fixture
# output after stage gates. Setup checks GOIRC, GOTABWM, and GOTABAPP.

vgate_name go-irc "M147a+b+c #2801/#2802/#2803: GOIRC.ELF core (register/join/recv/drop/reconnect, consent refusal, 433) + UI legs (mention toast click-through, consent dialog) + K=3 journey (TLS first, consent-stored plaintext, toast, snapshot, restore) + M152e #2919 run 09 (/hl toast, /log share file tail) + M196c #3380 runs 10-11 (slot-70 stored SASL + procs no-secret-on-argv, sasl-argv refusal) + #3779 runs 12-13 (first-run connect face: server+nick prompts + GOIRC.TXT persist, saved-server picker) + M212c #3874 runs 14-16 (WSECHO echo leg, GOIRC --ws consumer leg, five named ws refusals)"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 3 BOOTS

vgate_file script-01.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm NOTIFY.HIST
exec GOIRC.ELF --host=10.0.0.2 --nick=gate --join '#goirc' --plain --retries=3 --backoff-ms=300
EOF

vgate_file script-02.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm NOTIFY.HIST
exec GOIRC.ELF --host=10.0.0.2 --nick=gate --join '#goirc' --max-ms=30000
EOF

vgate_file script-03.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm NOTIFY.HIST
exec GOIRC.ELF --host=10.0.0.2 --port=6668 --nick=gate --join '#goirc' --plain --max-ms=60000
EOF

vgate_setup_python_archive tools/gate/spec-support/go-irc.pyar setup-01

vgate_run 01 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio \
    --net '$RUN_DIR/cap01.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:6667:relay --net-tcp-respond-relay 127.0.0.1:26667 \
    --script '$RUN_DIR/script-01.txt' --script-expect 'goirc: msg #goirc alice REJOIN-MARKER' --timeout 300

vgate_assert 01 serial-contains 'goirc: dial 10.0.0.2 6667 plain'
vgate_assert 01 serial-count 'goirc: registered nick=gate' 2
vgate_assert 01 serial-count 'goirc: join #goirc' 2
vgate_assert 01 serial-contains 'goirc: msg #goirc alice first-hello'
vgate_assert 01 serial-contains 'goirc: drop '
vgate_assert 01 serial-contains 'goirc: backoff 300'
vgate_assert 01 serial-contains 'goirc: rejoin #goirc'
vgate_assert 01 serial-contains 'goirc: msg #goirc alice REJOIN-MARKER'
vgate_assert 01 serial-absent 'goirc: error'
vgate_assert 01 serial-absent 'goirc: refuse plaintext'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/go-irc.pyar assert-01-python-01

# Run 02 -- plaintext without the consent bit refuses before any dial: the named refusal marker,
# never a socket. (The TLS dial path itself is class-A covered; this leg is the consent rule's
# gate.)
vgate_run 02 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio \
    --net '$RUN_DIR/cap02.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:6667:relay --net-tcp-respond-relay 127.0.0.1:26667 \
    --script '$RUN_DIR/script-02.txt' --script-expect 'goirc: refuse plaintext' --timeout 180

vgate_assert 02 serial-contains 'goirc: refuse plaintext'
vgate_assert 02 serial-contains 'goirc: closed'
vgate_assert 02 serial-absent 'goirc: registered'
vgate_assert 02 serial-absent 'goirc: join #goirc'
vgate_assert 02 serial-absent '[EXC] parking:'

vgate_run 03 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio \
    --net '$RUN_DIR/cap03.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:6668:relay --net-tcp-respond-relay 127.0.0.1:26668 \
    --script '$RUN_DIR/script-03.txt' --script-expect 'goirc: registered nick=gate__' --timeout 240

vgate_assert 03 serial-contains 'goirc: registered nick=gate__'
vgate_assert 03 serial-contains 'nick in use'
vgate_assert 03 serial-absent 'goirc: error'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 python-archive tools/gate/spec-support/go-irc.pyar assert-03-python-01

# run 04: mention -> toast -> click-through
# The blur is load-bearing either way: kernel focus() pushes WIN_FOCUS only when focused_id
# changes, so a toast click on an already-focused sender would never reach GOIRC's event loop
# for the pending-mention landing.
vgate_file script-04.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm NOTIFY.HIST
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script2-04.txt <<'EOF'
dui focus 0
exec GOTABAPP.ELF &
fg
exec GOIRC.ELF --ui --host=10.0.0.2 --port=6669 --nick=gate --join '#goirc,#other' --plain
EOF

vgate_run 04 -- \
    --screen '$RUN_DIR/screen-04' \
    --via-virtio \
    --net '$RUN_DIR/cap04.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:6669:relay --net-tcp-respond-relay 127.0.0.1:26669 \
    --script '$RUN_DIR/script-04.txt' \
    --script2 '$RUN_DIR/script2-04.txt' --script2-after 'gotabwm: win focus' \
    --input-chords 'alt-tab' --input-chords-after 'gotabwm: notify paint id=' \
    --pointer-virtio '112,702,d;112,702,u' \
    --pointer-virtio-after 'gotabwm: notify paint id=' \
    --script-expect 'goirc: focus #other' --timeout 300

vgate_assert 04 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 04 serial-contains 'gotabwm: mode live'
vgate_assert 04 serial-absent 'gotabwm: mode demo'
vgate_assert 04 serial-contains 'exec: loaded GOTABAPP.ELF'
vgate_assert 04 serial-contains 'exec: loaded GOIRC.ELF'
vgate_assert 04 serial-contains 'goirc: open id='
vgate_assert 04 serial-contains 'goirc: declare accepted'
vgate_assert 04 serial-contains 'goirc: dial 10.0.0.2 6669 plain'
vgate_assert 04 serial-contains 'goirc: registered nick=gate'
vgate_assert 04 serial-contains 'goirc: join #goirc'
vgate_assert 04 serial-contains 'goirc: join #other'
vgate_assert 04 serial-contains 'goirc: msg #other alice ping gate you there?'
vgate_assert 04 serial-contains 'goirc: toast #other'
vgate_assert 04 serial-absent 'goirc: toast-refused'
vgate_assert 04 serial-contains 'gotabwm: notify id='
vgate_assert 04 serial-contains 'gotabwm: notify paint id='
vgate_assert 04 serial-contains 'goirc: blur'
vgate_assert 04 serial-contains 'gotabwm: notify dismiss id='
vgate_assert 04 serial-contains 'gotabwm: tab focus id='
vgate_assert 04 serial-contains 'goirc: focus #other'
vgate_assert 04 serial-absent 'goirc: error'
vgate_assert 04 serial-absent '[EXC] parking:'
# Toast ordering: paint -> click/dismiss -> blur -> tab refocus -> mention landing.
vgate_assert 04 python-archive tools/gate/spec-support/go-irc.pyar assert-04-python-01

# run 05: plaintext consent refuses by name
vgate_file script-05.txt <<'EOF'
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm NOTIFY.HIST
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script2-05.txt <<'EOF'
dui focus 0
exec GOIRC.ELF --ui --host=10.0.0.2 --port=6670 --nick=gate
EOF

vgate_run 05 -- \
    --screen '$RUN_DIR/screen-05' \
    --via-virtio \
    --script '$RUN_DIR/script-05.txt' \
    --script2 '$RUN_DIR/script2-05.txt' --script2-after 'gotabwm: win focus' \
    --input-chords 'return' --input-chords-after 'goirc: consent ask' \
    --script-expect 'goirc: refuse plaintext' --timeout 240

vgate_assert 05 serial-contains 'goirc: consent ask'
vgate_assert 05 serial-contains 'goirc: consent no'
vgate_assert 05 serial-contains 'goirc: refuse plaintext'
vgate_assert 05 serial-absent 'goirc: consent yes'
vgate_assert 05 serial-absent 'goirc: dial'
vgate_assert 05 serial-absent 'goirc: registered'
vgate_assert 05 serial-absent '[EXC] parking:'

# run 06: consent yes is stored + dials
vgate_file script-06.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm NOTIFY.HIST
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script2-06.txt <<'EOF'
dui focus 0
exec GOIRC.ELF --ui --host=10.0.0.2 --port=6670 --nick=gate --join '#goirc'
EOF

vgate_run 06 -- \
    --screen '$RUN_DIR/screen-06' \
    --via-virtio \
    --net '$RUN_DIR/cap06.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:6670:relay --net-tcp-respond-relay 127.0.0.1:26670 \
    --script '$RUN_DIR/script-06.txt' \
    --script2 '$RUN_DIR/script2-06.txt' --script2-after 'gotabwm: win focus' \
    --input-chords 'tab,return' --input-chords-after 'goirc: consent ask' \
    --script-expect 'goirc: join #goirc' --timeout 300

vgate_assert 06 serial-contains 'goirc: consent ask'
vgate_assert 06 serial-contains 'goirc: consent yes'
vgate_assert 06 serial-contains 'goirc: state saved'
vgate_assert 06 serial-contains 'goirc: dial 10.0.0.2 6670 plain'
vgate_assert 06 serial-contains 'goirc: registered nick=gate'
vgate_assert 06 serial-contains 'goirc: join #goirc'
vgate_assert 06 serial-absent 'goirc: refuse plaintext'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 python-archive tools/gate/spec-support/go-irc.pyar assert-06-python-01

# runs 07+08: the K=3 acceptance conversation
# Snapshot arm is focus-quiet gated, so snapshot and later input choreography cannot share one
# chord batch. Each iteration self-cleans session files; run 08 depends on run 07's SESSION.TABS
# and the shared fixture port serving both runs.
vgate_file script-07.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm NOTIFY.HIST
vf rm SNAPSHOT.BUNDLE
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script2-07.txt <<'EOF'
dui focus 0
exec GOIRC.ELF --ui --tls --sni=leaf.example.com 10.0.0.2 gate '#goirc' '#other'
EOF

vgate_file script3-07.txt <<'EOF'
exec GOIRC.ELF --ui --host=10.0.0.2 --nick=gate --join '#goirc'
EOF

vgate_run 07 -- \
    --screen '$RUN_DIR/screen-07' \
    --via-virtio \
    --net '$RUN_DIR/cap07.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:6667:relay --net-tcp-respond-relay 127.0.0.1:26671 \
    --script '$RUN_DIR/script-07.txt' \
    --script2 '$RUN_DIR/script2-07.txt' --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-07.txt' --script3-after 'goirc: join #other' \
    --input-chords 'tab,return,pageup,pageup,pageup,pageup,o,k,return,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,ctrl-shift-s' \
    --input-chords-after 'goirc: consent ask' \
    --pointer-virtio '112,702,d;112,702,u' \
    --pointer-virtio-after 'gotabwm: notify paint id=' \
    --script-expect 'gotabwm: snapshot saved bytes=' --timeout 300

vgate_assert 07 serial-contains 'gotabwm: mode live'
vgate_assert 07 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 07 serial-count 'goirc: open id=' 2
vgate_assert 07 serial-count 'goirc: declare accepted' 2
vgate_assert 07 serial-contains 'goirc: dial 10.0.0.2 6667 tls'
vgate_assert 07 serial-exact 'goirc: consent ask' 1
vgate_assert 07 serial-contains 'goirc: consent yes'
vgate_assert 07 serial-contains 'goirc: state saved'
vgate_assert 07 serial-contains 'goirc: dial 10.0.0.2 6667 plain'
vgate_assert 07 serial-count 'goirc: registered nick=gate' 2
vgate_assert 07 serial-count 'goirc: join #goirc' 2
vgate_assert 07 serial-contains 'goirc: join #other'
vgate_assert 07 serial-contains 'goirc: msg #other alice filler-00 backlog'
vgate_assert 07 serial-contains 'goirc: msg #other alice ping gate you there?'
vgate_assert 07 serial-contains 'goirc: toast #other'
vgate_assert 07 serial-absent 'goirc: toast-refused'
vgate_assert 07 serial-contains 'gotabwm: notify paint id='
vgate_assert 07 serial-count 'goirc: blur' 2
vgate_assert 07 serial-contains 'gotabwm: notify dismiss id='
vgate_assert 07 serial-contains 'gotabwm: tab focus id='
vgate_assert 07 serial-contains 'goirc: focus #other'
vgate_assert 07 serial-contains 'goirc: line ok'
vgate_assert 07 serial-contains 'alice thanks'
vgate_assert 07 serial-contains 'gotabwm: state ask id='
vgate_assert 07 serial-contains 'gotabwm: state save id='
vgate_assert 07 serial-contains 'gotabwm: snapshot saved bytes='
vgate_assert 07 serial-absent 'goirc: consent no'
vgate_assert 07 serial-absent 'goirc: refuse plaintext'
vgate_assert 07 serial-absent 'goirc: state refused'
vgate_assert 07 serial-absent 'goirc: error'
vgate_assert 07 serial-absent '[EXC] parking:'
# Order: TLS must dial BEFORE the consent ask, the plain dial only after consent yes; the typed
# 'ok' precedes the toast (the fixture sends the ping in answer to it); the toast chain runs
# paint -> dismiss -> refocus -> land; the snapshot arm fires only after input goes quiet.
vgate_assert 07 python-archive tools/gate/spec-support/go-irc.pyar assert-07-python-01

vgate_assert 07 python-archive tools/gate/spec-support/go-irc.pyar assert-07-python-02

# run 08: the restore boot
# The seat restores the strip and re-execs both rows bare; each app's staged blob supplies
# host/port/transport/nick/channels/consent that argv never carried, so the consent row dials
# plain WITHOUT re-asking — 'consent ask' must stay absent the whole run.
vgate_file script-08.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_run 08 -- \
    --screen '$RUN_DIR/screen-08' \
    --via-virtio \
    --net '$RUN_DIR/cap08.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:6667:relay --net-tcp-respond-relay 127.0.0.1:26671 \
    --script '$RUN_DIR/script-08.txt' \
    --script-expect 'goirc: msg #other alice filler-59 backlog' --timeout 300

vgate_assert 08 serial-contains 'gotabwm: mode live'
vgate_assert 08 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 08 serial-contains 'gotabwm: session load n=2 mode=restore'
vgate_assert 08 serial-contains 'gotabwm: session reexec n=2'
vgate_assert 08 serial-count 'gotabwm: session exec GOIRC.ELF' 2
vgate_assert 08 serial-count 'goirc: open id=' 2
vgate_assert 08 serial-count 'goirc: declare accepted' 2
vgate_assert 08 serial-count 'goirc: state restored' 2
vgate_assert 08 serial-contains 'goirc: dial 10.0.0.2 6667 tls'
vgate_assert 08 serial-contains 'goirc: dial 10.0.0.2 6667 plain'
vgate_assert 08 serial-absent 'goirc: consent ask'
vgate_assert 08 serial-count 'goirc: registered nick=gate' 2
vgate_assert 08 serial-count 'goirc: join #goirc' 2
vgate_assert 08 serial-contains 'goirc: join #other'
vgate_assert 08 serial-contains 'goirc: focus #goirc'
vgate_assert 08 serial-contains 'goirc: msg #goirc alice restored-tail'
vgate_assert 08 serial-absent 'goirc: refuse plaintext'
vgate_assert 08 serial-absent 'goirc: state refused'
vgate_assert 08 serial-absent 'goirc: error'
vgate_assert 08 serial-absent '[EXC] parking:'
vgate_assert 08 python-archive tools/gate/spec-support/go-irc.pyar assert-08-python-01

# run 09: /hl toast + the /log share tail
# Order is rule -> arm log -> typed 'hi' -> toast before flood tail -> publish. The fixture
# answer omits 'gate', so the toast can only come from the highlight rule.
vgate_file script-09.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm NOTIFY.HIST
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script2-09.txt <<'EOF'
dui focus 0
exec GOIRC.ELF --ui --host=10.0.0.2 --port=6672 --nick=gate --join '#goirc' --plain
EOF

vgate_run 09 -- \
    --screen '$RUN_DIR/screen-09' \
    --via-virtio \
    --net '$RUN_DIR/cap09.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:6672:relay --net-tcp-respond-relay 127.0.0.1:26672 \
    --script '$RUN_DIR/script-09.txt' \
    --script2 '$RUN_DIR/script2-09.txt' --script2-after 'gotabwm: win focus' \
    --input-string $'/hl add virelai\n/log on\nhi\n' \
    --input-string-after 'goirc: join #goirc' \
    --script-expect 'goirc: msg #goirc alice flood-40 line' --timeout 300

vgate_assert 09 serial-contains 'gotabwm: mode live'
vgate_assert 09 serial-contains 'exec: loaded GOIRC.ELF'
vgate_assert 09 serial-contains 'goirc: join #goirc'
vgate_assert 09 serial-contains 'goirc: line /hl add virelai'
vgate_assert 09 serial-contains 'goirc: hl add virelai'
vgate_assert 09 serial-contains 'goirc: line /log on'
vgate_assert 09 serial-contains 'goirc: log on #goirc'
vgate_assert 09 serial-contains 'goirc: line hi'
vgate_assert 09 serial-contains 'goirc: msg #goirc alice release virelai today'
vgate_assert 09 serial-contains 'goirc: toast #goirc'
vgate_assert 09 serial-absent 'goirc: toast-refused'
vgate_assert 09 serial-contains 'goirc: msg #goirc alice flood-40 line'
vgate_assert 09 serial-contains 'goirc: log write /host/GOIRC/10-0-0-2-GOIRC.LOG'
vgate_assert 09 serial-absent 'goirc: log write-fail'
vgate_assert 09 serial-absent 'goirc: error'
vgate_assert 09 serial-absent '[EXC] parking:'
# Order: the verbs must land before the wire 'hi' (the flood's trigger), the toast before the
# flood's tail, the publish before the run ends.
vgate_assert 09 python-archive tools/gate/spec-support/go-irc.pyar assert-09-python-01
vgate_assert 09 python-archive tools/gate/spec-support/go-irc.pyar assert-09-python-02
vgate_assert 09 python-archive tools/gate/spec-support/go-irc.pyar assert-09-python-03

# runs 10+11: the keychain legs
# --'sasl=gate' carries only the account; the password resolves from the seeded uid_system-owned
# 'irc-gate' row and must never appear in serial, procs, or transcript.
vgate_file script-10.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm NOTIFY.HIST
exec GOIRC.ELF --host=10.0.0.2 --port=6673 --nick=gate --join '#goirc' --plain --sasl=gate
EOF

vgate_file script2-10.txt <<'EOF'
procs
EOF

vgate_run 10 -- \
    --screen '$RUN_DIR/screen-10' \
    --via-virtio \
    --net '$RUN_DIR/cap10.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:6673:relay --net-tcp-respond-relay 127.0.0.1:26673 \
    --script '$RUN_DIR/script-10.txt' \
    --script2 '$RUN_DIR/script2-10.txt' --script2-after 'goirc: sasl ok' \
    --script-expect 'goirc: msg #goirc alice sasl-hello' --timeout 300

vgate_assert 10 serial-contains 'exec: loaded GOIRC.ELF'
vgate_assert 10 serial-contains 'goirc: dial 10.0.0.2 6673 plain'
vgate_assert 10 serial-contains 'goirc: sasl ok'
vgate_assert 10 serial-contains 'goirc: registered nick=gate'
vgate_assert 10 serial-contains 'goirc: join #goirc'
vgate_assert 10 serial-contains 'goirc: msg #goirc alice sasl-hello'
vgate_assert 10 serial-contains 'procs: count='
vgate_assert 10 serial-contains 'name=GOIRC.ELF'
vgate_assert 10 serial-absent 'sasl-secret-7'
vgate_assert 10 serial-absent 'goirc: refuse sasl-argv'
vgate_assert 10 serial-absent 'goirc: sasl fail'
vgate_assert 10 serial-absent 'secret_not_found'
vgate_assert 10 serial-absent 'goirc: error'
vgate_assert 10 serial-absent '[EXC] parking:'
vgate_assert 10 python-archive tools/gate/spec-support/go-irc.pyar assert-10-python-01

vgate_file script-11.txt <<'EOF'
exec GOIRC.ELF --host=10.0.0.2 --nick=gate --plain --sasl=gate:sasl-decoy-9
EOF

vgate_run 11 -- \
    --screen '$RUN_DIR/screen-11' \
    --via-virtio \
    --script '$RUN_DIR/script-11.txt' --script-expect 'procs GOIRC.ELF exited status=2' --timeout 180

vgate_assert 11 serial-contains 'goirc: refuse sasl-argv'
vgate_assert 11 serial-contains 'procs GOIRC.ELF exited status=2'
vgate_assert 11 serial-absent 'goirc: dial'
vgate_assert 11 serial-absent 'goirc: registered'
vgate_assert 11 serial-absent 'goirc: sasl ok'
vgate_assert 11 serial-absent '[EXC] parking:'

# runs 12+13: the first-run connect face
# Face precedes consent; the dial waits for yes; register precedes publish. Saved config is
# checked byte-level on the share.
vgate_file script-12.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm NOTIFY.HIST
vf rm GOIRC.TXT
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script2-12.txt <<'EOF'
dui focus 0
exec GOIRC.ELF
EOF

vgate_run 12 -- \
    --screen '$RUN_DIR/screen-12' \
    --via-virtio \
    --net '$RUN_DIR/cap12.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:6667:relay --net-tcp-respond-relay 127.0.0.1:26674 \
    --script '$RUN_DIR/script-12.txt' \
    --script2 '$RUN_DIR/script2-12.txt' --script2-after 'gotabwm: win focus' \
    --input-string $'10.0.0.2\ngate\n' --input-string-after 'goirc: connect ask' \
    --input-chords 'tab,return' --input-chords-after 'goirc: consent ask' \
    --script-expect 'goirc: config saved' --timeout 300

vgate_assert 12 serial-contains 'gotabwm: mode live'
vgate_assert 12 serial-contains 'exec: loaded GOIRC.ELF'
vgate_assert 12 serial-contains 'goirc: open id='
vgate_assert 12 serial-contains 'goirc: declare accepted'
vgate_assert 12 serial-contains 'goirc: connect ask'
vgate_assert 12 serial-absent 'goirc: connect saved'
vgate_assert 12 serial-contains 'goirc: consent ask'
vgate_assert 12 serial-contains 'goirc: consent yes'
vgate_assert 12 serial-contains 'goirc: dial 10.0.0.2 6667 plain'
vgate_assert 12 serial-contains 'goirc: registered nick=gate'
vgate_assert 12 serial-contains 'goirc: config saved'
vgate_assert 12 serial-absent 'goirc: connect cancel'
vgate_assert 12 serial-absent 'goirc: config write-fail'
vgate_assert 12 serial-absent 'goirc: error'
vgate_assert 12 serial-absent '[EXC] parking:'
# Order: the face precedes the consent ask, the dial waits on consent yes, and the register
# precedes the publish — a prompt that never ran cannot produce any of these.
vgate_assert 12 python-archive tools/gate/spec-support/go-irc.pyar assert-12-python-01

# run 13: the saved-server picker
vgate_file script-13.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm NOTIFY.HIST
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script2-13.txt <<'EOF'
dui focus 0
exec GOIRC.ELF
EOF

vgate_run 13 -- \
    --screen '$RUN_DIR/screen-13' \
    --via-virtio \
    --net '$RUN_DIR/cap13.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:6667:relay --net-tcp-respond-relay 127.0.0.1:26675 \
    --script '$RUN_DIR/script-13.txt' \
    --script2 '$RUN_DIR/script2-13.txt' --script2-after 'gotabwm: win focus' \
    --input-chords 'return' --input-chords-after 'goirc: connect ask' \
    --script-expect 'goirc: config saved' --timeout 300

vgate_assert 13 serial-contains 'gotabwm: mode live'
vgate_assert 13 serial-contains 'exec: loaded GOIRC.ELF'
vgate_assert 13 serial-contains 'goirc: config /host/GOIRC.TXT'
vgate_assert 13 serial-contains 'goirc: connect ask'
vgate_assert 13 serial-contains 'goirc: connect saved'
vgate_assert 13 serial-absent 'goirc: consent ask'
vgate_assert 13 serial-contains 'goirc: dial 10.0.0.2 6667 plain'
vgate_assert 13 serial-contains 'goirc: registered nick=gate'
vgate_assert 13 serial-contains 'goirc: config saved'
vgate_assert 13 serial-absent 'goirc: connect cancel'
vgate_assert 13 serial-absent 'goirc: error'
vgate_assert 13 serial-absent '[EXC] parking:'
vgate_assert 13 python-archive tools/gate/spec-support/go-irc.pyar assert-13-python-01

vgate_file script-14.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm NOTIFY.HIST
exec WSECHO.ELF 10.0.0.2 8081
EOF

vgate_file script-15.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm NOTIFY.HIST
exec GOIRC.ELF --host=10.0.0.2 --port=8080 --nick=gate --join '#goirc' --ws --plain
EOF

vgate_file script-16.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm NOTIFY.HIST
exec WSECHO.ELF 10.0.0.2 8082 --refuse
EOF

vgate_setup_python_archive tools/gate/spec-support/go-irc.pyar setup-02

vgate_run 14 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio \
    --net '$RUN_DIR/cap14.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:8081:relay --net-tcp-respond-relay 127.0.0.1:26676 \
    --script '$RUN_DIR/script-14.txt' --script-expect 'wsecho: done' --timeout 180

vgate_assert 14 serial-contains 'wsecho: dial 10.0.0.2 8081'
vgate_assert 14 serial-contains 'wsecho: handshake ok'
vgate_assert 14 serial-contains 'wsecho: text ok'
vgate_assert 14 serial-contains 'wsecho: binary ok'
vgate_assert 14 serial-contains 'wsecho: frag ok'
vgate_assert 14 serial-contains 'wsecho: ping srv'
vgate_assert 14 serial-contains 'wsecho: pong ok'
vgate_assert 14 serial-contains 'wsecho: close ok'
vgate_assert 14 serial-contains 'wsecho: done'
vgate_assert 14 serial-absent 'wsecho: error'
vgate_assert 14 serial-absent 'wsecho: refuse'
vgate_assert 14 serial-absent '[EXC] parking:'
vgate_assert 14 python-archive tools/gate/spec-support/go-irc.pyar assert-14-python-01

vgate_run 15 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio \
    --net '$RUN_DIR/cap15.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:8080:relay --net-tcp-respond-relay 127.0.0.1:26677 \
    --script '$RUN_DIR/script-15.txt' --script-expect 'goirc: msg #goirc alice ws-hello' --timeout 240

vgate_assert 15 serial-contains 'goirc: dial 10.0.0.2 8080 ws'
vgate_assert 15 serial-contains 'goirc: registered nick=gate'
vgate_assert 15 serial-contains 'goirc: join #goirc'
vgate_assert 15 serial-contains 'goirc: msg #goirc alice ws-hello'
vgate_assert 15 serial-absent 'goirc: refuse plaintext'
vgate_assert 15 serial-absent 'ws_'
vgate_assert 15 serial-absent '[EXC] parking:'
vgate_assert 15 python-archive tools/gate/spec-support/go-irc.pyar assert-15-python-01

# Run 16 -- the refusal leg: five poisoned conns, five named refusals.
vgate_run 16 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio \
    --net '$RUN_DIR/cap16.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:8082:relay --net-tcp-respond-relay 127.0.0.1:26678 \
    --script '$RUN_DIR/script-16.txt' --script-expect 'wsecho: refuse done' --timeout 240

vgate_assert 16 serial-contains 'wsecho: refuse ws_opcode_bad'
vgate_assert 16 serial-contains 'wsecho: refuse ws_server_masked'
vgate_assert 16 serial-contains 'wsecho: refuse ws_frame_too_large'
vgate_assert 16 serial-contains 'wsecho: refuse ws_accept_bad'
vgate_assert 16 serial-contains 'wsecho: refuse ws_extension_unnegotiated'
vgate_assert 16 serial-contains 'wsecho: refuse done'
vgate_assert 16 serial-absent 'wsecho: refuse-miss'
vgate_assert 16 serial-absent 'wsecho: error'
vgate_assert 16 serial-absent '[EXC] parking:'
vgate_assert 16 python-archive tools/gate/spec-support/go-irc.pyar assert-16-python-01
