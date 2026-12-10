# go-irc.spec -- M147a #2801 + M147b #2802 + M147c #2803: GOIRC.ELF
# protocol core vs a host Python fixture IRCd over the --net-tcp-respond
# relay; runs 04-08 drive the --ui tabapp front-end under a live GOTABWM
# seat. M152e #2919 adds run 09: /hl highlight rules firing the mention
# toast + the bounded per-channel log file's 32-line flush on the share.
#
# Run 01 is the M147a card leg: register (NICK/USER -> 001), JOIN #goirc,
# receive a PRIVMSG, hard-drop, watch the client back off, re-register
# and REJOIN (the 'goirc: rejoin #goirc' marker + the fixture's
# post-rejoin REJOIN-MARKER message). Run 02 refuses plaintext without
# the session consent bit -- 'goirc: refuse plaintext' before any dial.
# Run 03 exercises 433 nick-in-use retry (gate -> gate_ -> gate__).
#
# M147b (#2802):
#   run 04 -- the mention chain end to end: GOIRC --ui joins #goirc +
#     #other under the seat, the fixture sends alice's "ping gate"
#     on #other, the app posts vi.Notify ('goirc: toast #other' +
#     'gotabwm: notify paint id='), a seat alt-tab blurs GOIRC to
#     GOTABAPP, and the toast click refocuses it -- the pending mention
#     lands the user on #other ('goirc: focus #other').
#   run 05 -- plaintext without a stored consent asks the dialog and
#     No is the safe default: 'return' on the focused No refuses by
#     name before any dial.
#   run 06 -- the same dialog with 'tab,return' (focus Yes): the answer
#     is stored ('goirc: state saved' from the seat's kind-20 ack) and
#     the session dials + joins.
#
# M196c (#3380) adds runs 10+11. Run 10 is the stored-SASL leg: the
# 'irc-gate' row rides the share's SECRETS.TXT (app-bound to the
# uid_system-owned GOIRC.ELF), '--sasl=gate' resolves it through slot 70,
# the fixture only 903s when the AUTHENTICATE payload decodes to the
# row's value, and a 'procs' read gated on 'goirc: sasl ok' plus a
# serial-absent pin the password out of every line the boot printed --
# the card's "no password substring in argv". Run 11 is the argv
# refusal: '--sasl acct:pass' prints 'goirc: refuse sasl-argv' and never
# dials.
#
# #3779 adds runs 12+13, the first-run connect face: run 12 rm's
# GOIRC.TXT and bare-execs GOIRC.ELF under the seat -- the server+nick
# prompts take --input-string's two lines, the consent ask answers, and
# 'goirc: config saved' proves the register-time persist; run 13 boots
# the very next share state (the file run 12 wrote stays put), re-execs
# bare, and the picker's stored row connects with no prompt and no
# consent re-ask.
#
# M212c (#3874) adds runs 14-16, the WebSocket wave: run 14 is the
# codec's echo leg (WSECHO.ELF vs wsd.py's echo mode -- text, binary,
# ping/pong, fragmented text, close); run 15 is the consumer leg
# (GOIRC's --ws gateway transport, ircv3 line-per-message framing);
# run 16 dials five conn-indexed poisons for the named refusals.
#
# M147c (#2803) is the K=3 acceptance: vgate_repeat 3 replays every leg.
# Run 07 is the scripted conversation the card names -- TLS first,
# plaintext only after the stored consent, a mention toast with a real
# click-through inside its TTL, then the seat's ctrl-shift-s
# SNAPSHOT.BUNDLE as the terminal marker; run 08 is the restore boot
# (SESSION.TABS re-execs both rows bare -- no consent re-ask -- and the
# fixture's 'restored-tail' proves the scrollback/channels round-trip,
# corroborated by a byte-level decode of the bundle's session trailer).
# The armed share persists across iterations, so run 07's script re-rm's
# GOTABWM.DEMO/SESSION.TABS/NOTIFY.HIST/SNAPSHOT.BUNDLE and the fixture
# conn budget counts per-iteration legs.
#
# exec-order: assert-proven -- run 07's stage gates anchor on markers
# only the seat or the app prints ('goirc: join #other', 'goirc:
# consent ask', 'gotabwm: notify paint id='); run 07 ends on the
# snapshot marker the seat prints after publishing, run 08 on a
# fixture-answered PRIVMSG, so a program that never ran cannot pass.
#
# HOST PREREQUISITES:
#   bash tools/go/build-web.sh goirc GOIRC --gate -> .build/go/GOIRC-GATE.ELF
#   bash tools/go/build-gotabwm.sh                 -> .build/go/GOTABWM.ELF
#   bash tools/go/build-tabapp.sh                  -> .build/go/GOTABAPP.ELF
# GOIRC-GATE is the virelai_gate_roots build (the GOFETCH-GATE pattern):
# run 07's TLS leg anchors on the pinned fixture root, so the gate
# binary is what every run execs under the GOIRC.ELF name.
# Fixture transcripts land in $RUN_DIR/ircd-<port>.log for the python
# asserts. Run 07's TLS leg wraps the same pinned leaf.example.com
# chain go-fetch-https serves (user/src/lib/tls/vectors/fx).

vgate_name go-irc "M147a+b+c #2801/#2802/#2803: GOIRC.ELF core (register/join/recv/drop/reconnect, consent refusal, 433) + UI legs (mention toast click-through, consent dialog) + K=3 journey (TLS first, consent-stored plaintext, toast, snapshot, restore) + M152e #2919 run 09 (/hl toast, /log share file tail) + M196c #3380 runs 10-11 (slot-70 stored SASL + procs no-secret-on-argv, sasl-argv refusal) + #3779 runs 12-13 (first-run connect face: server+nick prompts + GOIRC.TXT persist, saved-server picker) + M212c #3874 runs 14-16 (WSECHO echo leg, GOIRC --ws consumer leg, five named ws refusals)"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 3 BOOTS

# The monitor's exec verb packs at most 8 argv slots and the program
# name takes one (max_exec_args); the --flag=value spellings keep each
# leg inside the bound. script-01 relies on --script-expect/--timeout to
# end the leg, so no --max-ms.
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

# Run 01 -- the card leg: register, join, receive, hard drop, reconnect,
# rejoin. The fixture closes conn 1 after first-hello; the client backs
# off (--backoff-ms 300), re-registers and re-sends JOIN -- 'goirc: rejoin
# #goirc' -- and the fixture's conn-2 answer carries REJOIN-MARKER.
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

# Run 02 -- plaintext without the consent bit refuses before any dial:
# the named refusal marker, never a socket. (The TLS dial path itself is
# class-A covered; this leg is the consent rule's gate.)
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

# Run 03 -- 433 nick-in-use: the fixture refuses 'gate' and 'gate_',
# accepts 'gate__'. The registered marker carries the retry nick.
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

# --- M147b (#2802) run 04: mention -> toast -> click-through ---------------
#
# GOIRC --ui runs under a LIVE seat (GOTABWM.DEMO removed): the tabapp
# declare makes it a rail tab, and vi.Notify is a real kind-12 frame the
# seat queues + paints. The chain, each link its own marker:
#
#   goirc: join #other               own JOIN confirmed (rail seeded it
#                                    earlier; the confirm re-adds noop)
#   goirc: msg #other alice ping ... the mention entry
#   goirc: toast #other              the app's ack -- the seat answered,
#                                    so the toast is not a void request
#   gotabwm: notify paint id=<n>     toast ON THE SCANOUT (pointer anchor)
#   goirc: blur                      the seat's alt-tab moved focus to
#                                    GOTABAPP (the rail cell script2 put
#                                    first)
#   gotabwm: notify dismiss id=<n>   the toast click dismissed it AND
#                                    refocused the sender (focusHosted)
#   goirc: focus #other              the pending mention lands the user
#                                    on the buffer that called
#
# The pointer batch is ONE batch anchored on 'notify paint' (toast provably
# on screen): press+release at the toast's centre (112,702) = middle of
# notifyRect(1280,720,0) = (8,692,208,20). The BLUR rides a different
# transport deliberately: pointer messages pace at 2.5 s each, so a
# blur-click + toast-click in one batch lands the toast press ~9 s after
# the push -- past NotifyTicks=8 (observed on the first attempt: the
# dismiss marker was expiry, and the press found an empty strip). A seat
# 'alt-tab' chord strokes at 0.25 s, so it blurs GOIRC to GOTABAPP the
# moment the toast paints, and the solo pointer press refocuses it while
# the toast is still alive.
#
# The blur is load-bearing either way: kernel focus() pushes WIN_FOCUS
# only when focused_id changes, so a toast click on an already-focused
# sender would never reach GOIRC's event loop for the pending-mention
# landing.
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
# Ordering: the toast must be painted before the click dismisses it, and
# the blur delivered before the refocus can land the mention. The
# chord and the pointer batch are BOTH armed on 'notify paint', so which
# input reaches the kernel FIFO first is a race (#3708): the seat-side
# truth is unchanged (the click's refocus can only deliver WIN_FOCUS
# after the chord's blur took focus away), but the app's 'goirc: blur'
# prints from its own event loop and can interleave after the seat's
# dismiss/tab-focus markers on the shared serial line. The assert
# therefore pins two sub-chains that ARE causal: paint -> dismiss ->
# tab focus -> focus #other (the click-through itself), and blur ->
# focus #other (same-producer ordering inside the app's event queue --
# the landing still proves a real blur->refocus transition happened).
# 'tab focus id=' also prints at tab-setup, so each link is searched
# AFTER the previous one, not globally.
vgate_assert 04 python-archive tools/gate/spec-support/go-irc.pyar assert-04-python-01

# --- M147b (#2802) run 05: plaintext consent refuses by name ----------------
#
# --ui without --plain and with no stored consent raises appkit's Confirm
# BEFORE any dial; No is the default focus, so a bare 'return' chooses it:
# 'goirc: consent no' + the same named refusal the console driver prints.
# Nothing reaches the wire -- no dial marker, no registered, no fixture
# transcript at all.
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

# --- M147b (#2802) run 06: consent yes is stored + dials ---------------------
#
# 'tab' moves the dialog focus from No (default) to Yes; 'return' chooses
# it: 'goirc: consent yes' -> SaveStateNow posts the blob ('goirc: state
# saved' prints on the seat's kind-20 ack, so the answer is PROVABLY
# stored) -> the session dials, registers and joins.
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

# --- M147c (#2803) runs 07+08: the K=3 acceptance conversation ---------
#
# The card's journey splits across TWO boots — the seat's snapshot arm
# is focus-quiet gated (ctrl-shift-s parks until input AND app settle,
# ~4 ticks) so a snapshot and any later input choreography can never be
# sequenced inside one --input-chords batch; a fresh boot's session
# restore is also the stronger reading of the card's "a snapshot and a
# restore". vgate_repeat 3 replays both runs; each iteration is
# self-cleaning (run 07's script re-rms the session files and the
# journey fixture serves BOTH runs' conns on its shared port).
#
# Run 07 — the conversation boot:
#   TLS first           script2 execs GOIRC --ui --tls --sni
#                       leaf.example.com with the positional shorthand
#                       -- 'goirc: dial 10.0.0.2 6667 tls' lands before
#                       any consent ask.
#   plaintext after     script3 (gated on 'goirc: join #other') execs a
#   consent             second GOIRC --ui on the SAME responder port
#                       with no --plain: 'consent ask' -> chords
#                       'tab,return' -> 'consent yes' -> 'state saved'
#                       (the seat's kind-20 ack) -> 'dial 6667 plain'.
#                       (One VM arms ONE --net-tcp-respond, so the
#                       fixture's first-byte peek splits TLS from
#                       plaintext on the shared port.)
#   conversation        'o,k,return' submits 'ok' on the plain
#                       session's #goirc (still focused pre-click);
#                       the fixture echoes 'thanks' (no nick -- a
#                       nick-bearing echo would paint a second toast
#                       and the 'notify paint' gate could land on it) --
#                       both directions on the wire.
#   mention toast       the consent conn's first client PRIVMSG (the
#                       'ok') is what makes the fixture ping the nick
#                       on the TLS session's #other — the toast can
#                       only paint once the dialog is answered AND the
#                       typed line is on the wire, so the click's
#                       ordering is a fact, not a race. Greetings carry
#                       no nick: 'notify paint' is this ping's alone.
#   blur +              the SECOND declare stole focus earlier
#   click-through       ('goirc: blur' — a real window steal, not a
#                       seat chord); the pointer batch, gated on
#                       'notify paint', presses the toast centre
#                       (112,702) inside its TTL: 'notify dismiss' ->
#                       refocus -> the pending mention lands
#                       'goirc: focus #other'.
#   snapshot            the post-click pageups scroll the flooded
#                       #other (real scroll state), then ctrl-shift-s
#                       parks: at quiet 'state ask id=' -> 'state
#                       save id=' -> 'snapshot saved' — SESSION.TABS +
#                       the app_state trailer land inside
#                       SNAPSHOT.BUNDLE (the python decode below).
#                       The TLS row's blob also carries the --sni
#                       verify name (ircState v2): the re-exec has no
#                       argv, so without it the restored dial would
#                       validate the pinned chain against the raw IP
#                       and fail hostname_mismatch.
#
# Run 08 — the restore boot:
#   session restore     SESSION.TABS (written by run 07's snapshot —
#                       the script does NOT rm it) makes the seat
#                       re-exec both rows bare: 'session load n=2
#                       mode=restore' -> 2x 'state restored' -> each
#                       blob supplies host/port/sni/nick/channels/
#                       consent argv never carried. The TLS row re-dials
#                       tls,
#                       the consent row dials plain WITHOUT a second
#                       ask ('consent ask' is ABSENT this run) ->
#                       rejoin #goirc -> the fixture's second
#                       registered plaintext conn answers
#                       'restored-tail' (terminal).
#   scrollback/channels live: 'focus #goirc' post-restore + the
#    intact             fixture transcript roles. Byte-level: run 07's
#                       bundle trailer decodes to two ircState blobs —
#                       TLS carries {#goirc,#other}, focus #other and a
#                       nonzero scroll; plain carries the consent bit.
#
# The restore path is what the GOIRC declare-title change is for: the
# seat re-execs the bin with no argv, so the app declares 'GOIRC.ELF'
# (guessBin's default arm), repaints its rail label via SetTabTitle,
# and a zero-arg launch falls into runUI where the staged blob supplies
# every field argv would have carried.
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

# The monitor's exec verb packs at most 8 argv slots: the TLS leg rides
# the positional shorthand (<host> <nick> #chan ...) + the default 6667,
# so the only flags it needs are --ui/--tls/--sni.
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
# Order: TLS must dial BEFORE the consent ask, the plain dial only after
# consent yes; the typed 'ok' precedes the toast (the fixture sends the
# ping in answer to it); the toast chain runs paint -> dismiss ->
# refocus -> land; the snapshot arm fires only after input goes quiet.
vgate_assert 07 python-archive tools/gate/spec-support/go-irc.pyar assert-07-python-01

# The snapshot's session trailer IS the scrollback/channels evidence:
# decode SNAPSHOT.BUNDLE -> 'session' entry -> .tabs v2 + the app_state
# trailer -> two ircState v1 blobs. The TLS blob carries {#goirc,#other},
# focus #other and a real scroll offset; the plain blob carries the
# consent bit + #goirc. This is the byte-level half of 'intact'.
vgate_assert 07 python-archive tools/gate/spec-support/go-irc.pyar assert-07-python-02

# --- run 08: the restore boot ------------------------------------------
#
# No session-file rm's here: SESSION.TABS from run 07's snapshot IS the
# leg. The seat restores the strip and re-execs both rows bare; each
# app's staged blob supplies host/port/transport/nick/channels/consent
# that argv never carried, so the consent row dials plain WITHOUT
# re-asking — 'consent ask' must stay absent the whole run.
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
# Order: the restore precedes every dial, and the plain session's join
# earns the fixture's 'restored-tail' (the role-2 conn).
vgate_assert 08 python-archive tools/gate/spec-support/go-irc.pyar assert-08-python-01

# --- M152e (#2919) run 09: /hl toast + the /log file's share tail --------
#
# One boot: the seat, then GOIRC --ui --plain joins #goirc. The single
# --input-string batch types the leg's three lines — the rule
# ('/hl add virelai'), the arm ('/log on' on the focused #goirc), and a
# channel 'hi' that is the fixture's go signal (the slash verbs emit no
# wire traffic, so the flood can't arrive before the rule is armed).
# The fixture answers 'hi' with a virelai line — carrying NO 'gate'
# word, so 'goirc: toast #goirc' can only be the rule's — and a 40-line
# flood: 42 backlog lines against the 32-line flush cadence, so
# /host/GOIRC/10-0-0-2-GOIRC.LOG holds lines 1-32 and the python assert
# finds flood-30 as the tail.
#
# exec-order: assert-proven -- the run ends on 'flood-40', a marker the
# fixture's wire traffic makes only GOIRC print; every assert reads
# output a non-running program cannot produce (the toast chain, the
# fixture transcript, the share file).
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
# Order: the verbs must land before the wire 'hi' (the flood's trigger),
# the toast before the flood's tail, the publish before the run ends.
vgate_assert 09 python-archive tools/gate/spec-support/go-irc.pyar assert-09-python-01
# Fixture transcript: registration, the JOIN, the typed 'hi' that
# triggered the flood, and both halves of the answer on the wire.
vgate_assert 09 python-archive tools/gate/spec-support/go-irc.pyar assert-09-python-02
# The share file: the whole-file rewrite holds the first 32 logged
# lines — '<gate> hi', the virelai ping, flood-01..flood-30 — under the
# 64 KiB cap, flood-30 the tail the card names.
vgate_assert 09 python-archive tools/gate/spec-support/go-irc.pyar assert-09-python-03

# --- M196c (#3380) runs 10+11: the keychain legs ------------------------
#
# Run 10 — stored SASL + the procs no-secret read. '--sasl=gate' carries
# the ACCOUNT only; the password resolves out of the 'irc-gate' row the
# setup seeded (app-bound to the uid_system-owned GOIRC.ELF). The fixture
# 903s only when AUTHENTICATE decodes to the row's value, so 'goirc: sasl
# ok' IS the slot-70 round-trip. script2's 'procs' lands while the
# authenticated session is live: its rows name the image, never argv —
# and the serial-absent pins 'sasl-secret-7' out of the whole transcript
# (exec echo, procs output, marker stream alike; nothing the script
# typed ever spelled it).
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
# Order + wire proof: the procs read comes after 'sasl ok' (the script2
# gate), and the fixture transcript shows the whole CAP/AUTHENTICATE
# exchange ending in a payload-verified 903 and the post-join greeting.
vgate_assert 10 python-archive tools/gate/spec-support/go-irc.pyar assert-10-python-01

# Run 11 — the argv credential is refused outright: '--sasl
# gate:sasl-decoy-9' prints the named marker and exits 2 before any
# dial. No --net legs: nothing may reach a socket.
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

# --- #3779 runs 12+13: the first-run connect face -------------------------
#
# Run 12 — no saved server. GOIRC.TXT is rm'd (it may exist from a prior
# iteration's run 12/13 — the share persists), the seat boots, and a BARE
# 'exec GOIRC.ELF' opens the window with no argv and no staged blob. The
# face is the prompt chain: --input-string's first line answers 'server'
# (10.0.0.2 → default port 6667, plain), the second answers 'nick'; the
# plaintext consent ask still gates the dial ('tab,return' = Yes), and the
# first 001 persists the resolved config — 'goirc: config saved' is the
# terminal marker and the file-on-share half is checked byte-level below.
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
# Order: the face precedes the consent ask, the dial waits on consent yes,
# and the register precedes the publish — a prompt that never ran cannot
# produce any of these.
vgate_assert 12 python-archive tools/gate/spec-support/go-irc.pyar assert-12-python-01

# --- run 13: the saved-server picker --------------------------------------
#
# The very next boot over the same share: run 12's register-time publish
# left GOIRC.TXT in place, so the bare exec opens the picker — the stored
# row focused — and a bare 'return' connects it. The stored plain=on
# consent means 'consent ask' stays ABSENT the whole run; the register
# re-publishes the file.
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

# ===========================================================================
# M212c (#3874) runs 14-16: the WebSocket legs. The consumer is GOIRC's
# --ws gateway transport (ircv3's line-per-message convention); wsd.py is
# the ws-speaking fixture — an echo peer for the codec's hermetic leg, an
# IRC-over-ws endpoint for the consumer leg, and a conn-indexed poisoner
# for the refusal leg. WSECHO.ELF is the codec's own driver (gate-only
# binary; the codec's unit tests live in user/go/ws).
#
#   run 14 -- echo leg: WSECHO round-trips text + binary + ping/pong,
#             reassembles the fixture's fragmented text, answers the
#             fixture's ping, and runs the close handshake.
#   run 15 -- consumer leg: GOIRC --ws --plain registers + joins +
#             receives over ws text messages; 'goirc: dial ... ws' is the
#             frame-path marker and the fixture log proves the frame
#             traffic carried the IRC lines.
#   run 16 -- refusal leg: WSECHO --refuse dials five poisoned conns and
#             names ws_opcode_bad / ws_server_masked / ws_frame_too_large
#             / ws_accept_bad / ws_extension_unnegotiated.
#
# HOST PREREQUISITE: bash tools/go/build-wsecho.sh -> .build/go/WSECHO.ELF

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

# Run 14 -- the echo leg: text + binary + ping/pong + fragmentation +
# close in one session against the ws fixture over :relay.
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

# Run 15 -- the consumer leg: GOIRC's --ws transport carries register +
# join + a received PRIVMSG; 'goirc: dial ... ws' names the frame path.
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
