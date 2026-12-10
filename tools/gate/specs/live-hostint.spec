# live-hostint.spec -- M108e (#2329, ADR 0051) class-B: the STANDING
# host-integration acceptance gate. Where the per-lane specs prove one
# lane each, this spec proves the arc: every lane exercised on ONE armed
# session AND the negatives the index's consent story rests on.
#
# Run 01 is the whole story on one boot: ARMED names clip,drop,notify on
# one shared epoch; the clipboard crosses both directions (host inject ->
# slot-38 apply -> named-pasteboard mirror of the guest write back); an
# 18-path drop gesture lands four files AND proves all three refusal
# caps in one shot (items 17-18 refused by the >16 gesture bound BEFORE
# per-item evaluation -- two regular files that would otherwise land --
# plus the 64 MiB size cap and the non-regular kind refusal); the four
# DROP toasts cross back out as NOTIFY_OUT records the bare runner
# drains as named no_bundle drops at the lane's 1/tick emit bound.
# The negatives ride the same boot:
#   - stale_epoch + bad_mac plants on BOTH inbound tags (signed under
#     the real key with a foreign epoch; forged under a wrong key) --
#     deleted, never applied, never toasted.
#   - anti-spoof: the guest plants a file in INBOX/ itself (vf, the
#     monitor's own share write) -> no DROP record, no `host drop:`
#     toast, the file just sits there; plus a guest-planted garbage
#     lane file in HOSTINT/ -> bad_record, deleted.
#   - consent: an unprivileged EL0 exec (GOCOMP -- no CAP_CLIPBOARD,
#     not the seat) hits the M97g wall on slot 39 with EACCES (-7), so
#     its bytes never reach the buffer and the runner shows exactly ONE
#     `host-clip: out` line -- the consented monitor write. (The
#     same-epoch re-ARMED mask revocation that produces consent_denied
#     cannot be planted in class B -- the epoch is minted per boot; it
#     is pinned host-side by gotabwm/hostint_test.go and
#     hostnotify_test.go's re-ARMED case.)
#
# Run 02 is the flags-off posture: the same credentialed share shape on
# a clean dir, ZERO lane flags -- no HOSTINT/, no INBOX/, no lane marker
# either end. Byte-silence for the arc, not per lane.
#
# Run 03 is no_credential on ALL THREE lanes at once: the share has the
# seat but no `host-int` row -- one arm, three named refusals, boot
# continues with every lane dead and no directories created.
#
# Run 04 is M114c (#2456): runtime lane suspend/resume over the HostCommand
# bus (`--host-cmd-after` fires the same verbs the Integration menu's
# toggles dispatch). Clip + drop are suspended right at arm (the bus
# republishes ARMED under the same epoch with the bits cleared; the seat
# re-adopts `lanes=notify`); while suspended the --host-clip-in inject and
# the --host-drop-after gesture are both refused lane_disabled and
# send-file receipts `disabled`; clip + drop resume on the stored marker
# (the seat re-adopts `lanes=clip,drop,notify` a second time) and the
# suspended-era write crosses as clip-out seq=1 — the lane held its diff,
# not lost it; send-file then performs and SENDME.QOI lands in INBOX/ ->
# seat DROP notice -> toast -> NOTIFY_OUT -> the bare runner's named
# no_bundle drop. Guest-side emit under a revoked mask prints
# lane_disabled ONLY when a toast is already staged for the lane
# (staging and emit pair inside one seat tick, so it cannot be planted
# in class B — the path is pinned by gotabwm/hostnotify_test.go's
# re-ARMED case); the class-B legs observe the runner-side lane_disabled
# refusals + the seat's mask re-adoption lines + the deferred emit.
#
# Run 05 is the M127f (#2604) acceptance journey — the through-the-glass
# 2.0 round trip on ONE armed session (lanes=drop,notify,outbox): the
# host drop lands TRIP.QOI -> seat toast -> a pointer press on the OLDER
# strip slot dispatches the drop-open action (M127b) while a GOFILES
# paste toast stays newest; GOSH `export` rides the OUTBOX lane to
# --host-outbox-dir (M127d); a `notify-click` bus verb answers the last
# consumed NOTIFY_OUT — the sender-bound GOFILES toast — as a signed
# NFOCUS the seat turns into focusHosted (M127c); and an AGENTD session
# under agentctl's `full` journey feeds AGENT/AUDIT receipts the host
# companion surfaces (`host-agent: watch`/`session open`/`close`) while
# `lane-agent` SIGSTOP/SIGCONTs the stream child mid-session (M127e).
# Ordering that makes it deterministic: the drop gesture waits for
# `gofiles: ready` so the paste input lands on a focused GOFILES; the
# paste input waits for the drop-toast marker so the GOFILES toast is
# seq=2 (the sender the click-through answers); the drop-open rides the
# center ROW (a persistent surface — no toast-expiry race): the pointer
# train opens the clock panel once `agent verb ui.windows` prints, then
# sweeps rows bottom-up so a dismissal can't shift the drop row out from
# under a later press (run 01's D.QOI click gets the same fallback); the
# lane-agent pause fires on
# `agentd: auth ok` (the stream child provably exists, and — because the
# connect itself waits on the paste toast — strictly after the burst) and
# resume fires on the export emit, which script3 only stages post-auth.
#
# Run 08 is M202c (#3386): the print lane. --host-print arms lane_print;
# GOREADER's `p` verb stages its open document (/host/PRINTSRC.PDF — the
# PDF bytes themselves, a reader never re-renders) plus a PREQ intent
# marker under PRINT/; the seat signs the PRINT record; the BARE runner
# verifies and takes the consent-free degrade: the payload moves to
# --host-print-dir, receipt `saved` (NSPrintPanel needs an app bundle the
# headless run does not have — the panel path is pinned by
# HostPrintTests.swift's bundled-leg case). The negatives ride the same
# boot: forged + foreign-epoch PRINT records (bad_mac / stale_epoch,
# deleted), seat-side PREQ plants naming an absent payload (gone), a
# directory (unsupported_kind) and an over-4-MiB file (payload_too_large),
# and an UNMARKED payload that must never earn a record. A byte-equal
# check on the landed file proves the PDF bytes crossed the glass.
#
# Run 09 is the lane's flags-off posture on the credentialed off-share:
# same seat + same print verb, zero lane flags — the app names
# lane_disabled, no PRINT/ or HOSTINT/ is created, no lane marker either
# end.
#
# The credential rides the share's SECRETS.TXT, bound to GOTABWM.ELF (the
# ADR 0024 D8 app binding). --screen arms the virtio-gpu the seat's
# WmctlRegister requires AND the display path the drop lane needs.
# exec-order: intentional -- run 05's later scripts exec several programs
# (and run 08/09 exec GOREADER post-seat, the verb gated on its `ready`)
# (AGENTD/GOCALC/GOFILES at arm, then GOSH post-auth); each consumer is
# gated on that program's own marker and the run ends on `hostint
# notify-focus`, which no script prints.
#
# HOST PREREQ:
#   bash tools/go/build-gotabwm.sh   ->  .build/go/GOTABWM.ELF
#   bash tools/go/build-goview.sh    ->  .build/go/GOVIEW.ELF
#   bash tools/go/build-files.sh     ->  .build/go/GOFILES.ELF
#   bash tools/go/build-gosh.sh      ->  .build/go/GOSH.ELF
#   bash tools/go/build-agentd.sh    ->  .build/go/AGENTD.ELF
#   bash tools/go/build-gocalc.sh    ->  .build/go/GOCALC.ELF
#   bash tools/go/build-goedit.sh    ->  .build/go/GOEDIT.ELF
#   bash tools/go/build-goreader.sh  ->  .build/go/GOREADER.ELF
#   GO_BUILD_NAME=GOCOMP bash tools/go/build-go.sh user/go/compose/main.go

vgate_name live-hostint "M108e #2329: standing host-integration acceptance -- all lanes + negatives (ADR 0051)"
# M221b (#4050): the lanes are signed files in the armed share, not clients
# of the custom-virtio file queue. This acceptance gate therefore arms the
# standard VirtioFS transport; the per-lane custom-virtio specs keep the
# legacy transport pinned.
vgate_share seed-virtiofs
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script-seat.txt <<'EOF'
exec GOTABWM.ELF
EOF

# The post-apply burst, gated on the real CLIP_IN landing: `clip` reads
# the host text back (h->g proven), `clip m108e-guest-copy-02` stores the
# local write the next seat diff carries out as CLIP_OUT (g->h). Then the
# two guest-side plants -- an INBOX file (anti-spoof: no notice, no
# toast) and a garbage HOSTINT record (bad_record) -- and the unprivileged
# clipboard probe (the consent wall).
vgate_file script-clip.txt <<'EOF'
clip
clip m108e-guest-copy-02
write INBOX/PLANTED.BIN xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
write HOSTINT/DROP-00000042 xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
exec GOCOMP.ELF
EOF

# The post-emit read: the buffer holds the guest text while CLIP_OUT is
# in flight (the runner's echo guard must NOT bounce it back).
vgate_file script-read.txt <<'EOF'
clip
EOF

# M114c run 04: the suspended-era clipboard write — `clip` stores while
# the clip lane is suspended; the emit is deferred until resume (the
# seat's own deferral evidence: stored under the revoked mask, crossing
# after re-adoption).
vgate_file script-susp.txt <<'EOF'
clip m114c-deferred
EOF

# ---- run 05 (M127f): the through-the-glass 2.0 journey ----------------------
vgate_file script-v2-seat.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOTABWM.ELF
EOF

# Armed: AGENTD (the M127e companion leg's endpoint) and GOFILES (the
# M127c sender toast) come up together; GOFILES is exec'd last so its
# declare takes focus — the paste input's target.
vgate_file script-v2-apps.txt <<'EOF'
exec -u2000 AGENTD.ELF --allow-exec
exec GOCALC.ELF
exec GOFILES.ELF /host/NFY
EOF

# Post-paste, post-auth: the runner's TCP connect waits for the paste
# toast, so `agentd: auth ok` can only print once GOFILES's burst is
# done — the GOCALC declare this script makes can never steal the
# paste's focus. The export REQ then stages while the agent stream
# child sits SIGSTOP'd — the seat drains it under a frozen agent and
# the emit marker is what resumes the child.
vgate_file script-v2-late.txt <<'EOF'
exec GOSH.ELF -c "export DOCS/HELLO.TXT"
EOF


vgate_setup_python_archive tools/gate/spec-support/live-hostint.pyar setup-01

vgate_setup_python_archive tools/gate/spec-support/live-hostint.pyar setup-02

# ---- 01: every lane + every negative, one boot -------------------------------
# --screen arms the virtio-gpu (WmctlRegister) AND the drop lane's
# display precondition. The chain is strictly marker-ordered: both
# injects fire on the seat's armed marker; the clip burst + plants +
# consent probe ride the clip-in apply; the final read rides clip-out.
# The 12 s tail drains the four DROP toasts' NOTIFY_OUT emits (1/tick)
# and the runner's 250 ms consume of them. M127b (V2-D4): after the last
# DROP consumes, a pointer press on the newest toast (bottom of the
# strip, always 692<=y<712) runs its open-drop action — mime.Open sniffs
# /host/INBOX/D.QOI and the registry execs GOVIEW on it.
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
# ONE shared session, all three lane bits named at both ends.
vgate_assert 01 output-contains 'host-int: armed lanes=clip,drop,notify epoch='
vgate_assert 01 serial-contains 'gotabwm: hostint armed epoch='
vgate_assert 01 serial-contains 'lanes=clip,drop,notify'
# The planted refusals on BOTH inbound tags: foreign-epoch signed
# records and the forgeries -- named, deleted, never applied.
vgate_assert 01 serial-contains 'gotabwm: hostint refuse lane=clip reason=stale_epoch'
vgate_assert 01 serial-contains 'gotabwm: hostint refuse lane=clip reason=bad_mac'
vgate_assert 01 serial-contains 'gotabwm: hostint refuse lane=drop reason=stale_epoch'
vgate_assert 01 serial-contains 'gotabwm: hostint refuse lane=drop reason=bad_mac'
vgate_assert 01 serial-absent 'stale-epoch-plant'
vgate_assert 01 serial-absent 'forged-plant'
vgate_assert 01 serial-absent 'host drop: STALE.QOI'
vgate_assert 01 serial-absent 'host drop: FORGED.QOI'
# The guest-planted garbage lane file: bad_record, deleted, no toast.
vgate_assert 01 serial-contains 'gotabwm: hostint refuse lane=drop reason=bad_record'
# Clipboard h->g: the inject fired on armed, the seat applied CLIP_IN
# through slot 38, the badge flipped host-marked, `clip` reads it back.
vgate_assert 01 output-contains 'host-clip: inject len=19'
vgate_assert 01 output-contains 'host-clip: in seq=1 sha256=132b3de9 len=19 truncated=0'
vgate_assert 01 serial-contains 'gotabwm: hostint clip-in seq=1 len=19 sha=132b3de9 truncated=0'
vgate_assert 01 serial-contains 'gotabwm: hostint clip-ind host'
vgate_assert 01 serial-contains 'clip: m108e-host-paste-01'
# Clipboard g->h: the monitor `clip` write was observed on the seat's
# slot-39 poll, emitted as CLIP_OUT, mirrored to the named pasteboard;
# the post-emit read shows the buffer holding the guest text.
vgate_assert 01 serial-contains 'clip: stored 19 bytes'
vgate_assert 01 serial-contains 'gotabwm: hostint clip-out seq=1 len=19 sha=49c72bc0'
vgate_assert 01 serial-contains 'gotabwm: hostint clip-ind local'
vgate_assert 01 output-contains 'host-clip: out seq=1 sha256=49c72bc0 len=19'
vgate_assert 01 serial-contains 'clip: m108e-guest-copy-02'
# The consent wall: the unprivileged EL0 exec is refused on slot 39
# (EACCES = -7, the M97g gate) and never reaches slot 38 -- its bytes
# cannot cross a lane it was never consented into.
vgate_assert 01 serial-contains 'compose: paste refused rc=-7'
vgate_assert 01 serial-contains 'tasks user-exec exited status=2'
# The drop gesture: 18 paths -> four landings in seq order, the two
# count-cap refusals (items 17-18, regular files never evaluated), the
# size cap, and eleven kind refusals.
vgate_assert 01 output-contains 'host-drop: inject files=18'
vgate_assert 01 output-contains 'host-drop: file seq=1 name=A.QOI'
vgate_assert 01 output-contains 'host-drop: file seq=2 name=B.QOI'
vgate_assert 01 output-contains 'host-drop: file seq=3 name=C.QOI'
vgate_assert 01 output-contains 'host-drop: file seq=4 name=D.QOI'
# The seat side: verified notices became the drop receipt and the
# kind-12 toast (sender id 0 -- the open-drop action, not a focus).
vgate_assert 01 serial-contains 'gotabwm: hostint drop seq=1 name=A.QOI'
vgate_assert 01 serial-contains 'gotabwm: hostint drop seq=4 name=D.QOI'
vgate_assert 01 serial-contains 'gotabwm: notify id=0 host drop: A.QOI'
# M127b (V2-D4): the press on the newest toast dispatched D.QOI through
# the opens= table -- image magic named GOVIEW, the INBOX path rode argv.
vgate_assert 01 serial-contains 'gotabwm: hostint drop-open name=D.QOI app=GOVIEW.ELF'
vgate_assert 01 serial-contains 'gview: open id='
# Notify-out: the drop toasts crossed back as NOTIFY_OUT records the
# bare runner consumed as named no_bundle drops, never a claimed post.
vgate_assert 01 serial-contains 'gotabwm: hostint notify-out seq=1'
vgate_assert 01 output-contains 'host-notify: dropped reason=no_bundle seq=1 n=1'
# The credential and payload text never reach serial or runner stdout.
vgate_assert 01 serial-absent 'm108ekeym108ekey'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/live-hostint.pyar assert-01-python-01

# ---- 02: flags-off is byte-silent across the whole arc -----------------------
# Same credential + seat + wm=none posture on a CLEAN share, ZERO lane
# flags: the runner never creates HOSTINT/ or INBOX/, never writes a
# record, never reads a pasteboard or the notification center; the
# seat's once-per-tick listing sees a directory that never exists --
# zero lane markers either end. The credential is present on purpose:
# the flags are the consent switch, not the row.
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

# ---- 03: no_credential refuses every lane at arm -----------------------------
# The share has the seat but NO `host-int` row: all three flags request
# lanes, the one credential load fails, and each requested lane logs its
# own no_credential -- the boot continues with every lane dead (fail
# closed per lane, never a boot failure) and nothing is created.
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

# ---- 04: M114c runtime lane suspend/resume + send-file over the bus -----
# The marker chain is strictly ordered by the seat's own armed lines:
# arm (lanes=clip,drop,notify) -> both suspends fire -> seat adopts
# lanes=notify -> the suspended-lane workload runs -> the stored clip
# write's marker resumes clip (lanes=clip,notify) -> the deferred write's
# clip-out seq=1 resumes drop (lanes=clip,drop,notify a second time) AND
# fires send-file on the same scan, argv-ordered resume-then-send.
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

# The arm + the seat's re-adoptions narrate the suspension arc: suspended
# lanes leave the published mask, resumed lanes return.
vgate_assert 04 output-contains 'host-int: armed lanes=clip,drop,notify epoch='
vgate_assert 04 output-contains 'host-int: armed lanes=notify epoch='
vgate_assert 04 serial-contains 'lanes=notify'
vgate_assert 04 serial-contains 'lanes=clip,notify'
vgate_assert 04 serial-count 'lanes=clip,drop,notify' 2
# The bus receipts: two toggles each (suspend + resume) performing, the
# send-file refused while the drop lane was suspended and performed after
# resume.
vgate_assert 04 output-contains 'host-ui: cmd=lane-clipboard vm=1 state=performed'
vgate_assert 04 output-contains 'host-ui: cmd=lane-drop vm=1 state=performed'
vgate_assert 04 output-contains 'host-ui: cmd=send-file vm=1 state=disabled'
vgate_assert 04 output-contains 'host-ui: cmd=send-file vm=1 state=performed'
# Suspended lanes refuse lane_disabled (the ADR 0051 vocabulary, both
# directions): the marker-fired clip-in inject refused at the lane's
# entry; the marker-fired drop gesture refused the same way.
vgate_assert 04 output-contains 'host-int: refuse lane=clip reason=lane_disabled'
vgate_assert 04 output-contains 'host-int: refuse lane=drop reason=lane_disabled'
# Resume recovery: the write made WHILE clip was suspended crosses as the
# lane's first emit after resume — the diff survived the suspension.
vgate_assert 04 serial-contains 'clip: stored 14 bytes'
vgate_assert 04 serial-contains 'gotabwm: hostint clip-out seq=1 len=14'
# send-file: the staged list lands SENDME.QOI in INBOX/, the seat's DROP
# apply toasts it, and the toast crosses the notify lane back out.
vgate_assert 04 output-contains 'host-drop: send files=1'
vgate_assert 04 output-contains 'host-drop: file seq=1 name=SENDME.QOI'
vgate_assert 04 serial-contains 'gotabwm: hostint drop seq=1 name=SENDME.QOI'
vgate_assert 04 serial-contains 'gotabwm: notify id=0 host drop: SENDME.QOI'
vgate_assert 04 serial-contains 'gotabwm: hostint notify-out seq=1'
vgate_assert 04 output-contains 'host-notify: dropped reason=no_bundle seq=1 n=1'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 python-archive tools/gate/spec-support/live-hostint.pyar assert-04-python-01

# ---- 05: M127f (#2604) — the through-the-glass 2.0 journey, one boot --------
# The ordering spine (each edge is causal, none is a sleep): armed ->
# GOFILES declares focused -> the drop gesture lands TRIP.QOI and its
# action toast stages for the notify lane AND the center -> the paste
# input types into the still-focused GOFILES and `copied SRC.TXT` is the
# NEWEST notify-out (seq=2, sender=tab) -> the first press opens the
# center on the clock chrome, the second clicks history row 0 — the
# drop's persistent row carries the same drop-open action the toast did,
# with NO expiry window to race (M127b) -> GOVIEW opens -> the runner's
# TCP connect, held on the paste toast, only now reaches agentd ->
# `agentd: auth ok` pauses the agentctl stream child (lane-agent
# SIGSTOP) and releases script3's GOCALC+export -> the seat drains the
# REQ under a frozen agent and `hostint outbox seq=1` resumes the child
# (SIGCONT) -> the `full` journey completes -> session end fires
# `notify-click`: the last consumed record is the GOFILES toast, so the
# bare runner emits a signed NFOCUS{sender} and the seat focuses the tab
# (M127c). The AGENT/AUDIT receipts feed both mirrors — the seat's
# agentwatch markers and the host companion's `host-agent:` lines.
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
# ONE session, three lane bits named at both ends.
vgate_assert 05 output-contains 'host-int: armed lanes=drop,notify,outbox epoch='
vgate_assert 05 serial-contains 'gotabwm: hostint armed epoch='
vgate_assert 05 serial-contains 'lanes=drop,notify,outbox'
# The drop leg + the M127b click-open: the slot-0 press dispatched the
# action toast, mime sniffed QOI -> GOVIEW, the INBOX path rode argv.
vgate_assert 05 output-contains 'host-drop: inject files=1'
vgate_assert 05 output-contains 'host-drop: file seq=1 name=TRIP.QOI'
vgate_assert 05 serial-contains 'gotabwm: hostint drop seq=1 name=TRIP.QOI'
vgate_assert 05 serial-contains 'gotabwm: notify id=0 host drop: TRIP.QOI'
vgate_assert 05 serial-contains 'gotabwm: hostint drop-open name=TRIP.QOI app=GOVIEW.ELF'
vgate_assert 05 serial-contains 'gview: open id='
# The GOFILES sender toast: the last consumed NOTIFY_OUT record — the
# correlation the notify-click answers.
vgate_assert 05 serial-contains 'gofiles: notify sent copied SRC.TXT'
vgate_assert 05 serial-contains 'gotabwm: hostint notify-out seq=1'
vgate_assert 05 serial-contains 'gotabwm: hostint notify-out seq=2'
vgate_assert 05 output-contains 'host-notify: dropped reason=no_bundle seq=1 n=1'
vgate_assert 05 output-contains 'host-notify: dropped reason=no_bundle seq=2 n=2'
# M127c click-through: the bus verb emitted NFOCUS-00000001 against the
# sender, the seat verified it and ran focusHosted — the same seam the
# bundled banner's didReceive takes.
vgate_assert 05 output-contains 'host-ui: cmd=notify-click vm=1 state=performed'
vgate_assert 05 output-contains 'host-notify: click-focus id='
vgate_assert 05 serial-contains 'gotabwm: hostint notify-focus seq=1 id='
vgate_assert 05 serial-contains 'gotabwm: tab focus id='
vgate_assert 05 serial-contains 'gotabwm: host focus id='
# The M127d export leg: GOSH staged the REQ, the seat signed the record,
# the runner moved the payload to dest05.
vgate_assert 05 serial-contains 'gosh: export staged name=HELLO.TXT'
vgate_assert 05 serial-contains 'gotabwm: hostint outbox seq=1 name=HELLO.TXT'
vgate_assert 05 output-contains 'host-outbox: file seq=1 name=HELLO.TXT'
# The M127e agent leg: the Ed25519 session ran the full journey while
# the companion watched AGENT/AUDIT and lane-agent froze/thawed the
# stream child mid-session. F3 (#3391): the open receipt exists only
# after the auth verdict, so both watchers name agent=devin at open.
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
# The seat's own agentwatch mirror read the same lane.
vgate_assert 05 serial-contains 'gotabwm: agent watch'
vgate_assert 05 serial-contains 'gotabwm: agent session open agent=devin'
vgate_assert 05 serial-contains 'gotabwm: agent session close agent=devin'
# Never-logged: lane key, receipt key, agent seed stay off serial/stdout.
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'agentd: auth fail'
vgate_assert 05 serial-absent 'm108ekeym108ekey'
vgate_assert 05 serial-absent 'a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5'
vgate_assert 05 serial-absent '0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a'
vgate_assert 05 python-archive tools/gate/spec-support/live-hostint.pyar assert-05-python-01

# ---- 06: M184b (#3175) — drag a file out of a guest window -----------------
# GOFILES on /host/DRAGX arms a drag on EDGE.TXT (the held-move ?1002 arm —
# go-drag.spec's gesture); the pointer stays held to the right scanout edge,
# where the seat runs the drag-out handoff: the blob stages into OUTBOX/
# under the minted name, a signed DRAGOUT record (lane_outbox, sender=win)
# crosses on the same poll cadence, and the runner moves the payload to
# DRAGOUT/ staging — the host-visible artifact a live session's next
# leftMouseDragged would feed beginDraggingSession. Byte-equality is the
# leg: the staged file carries the source's exact bytes.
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
# The handoff: seat staged + signed, host consumed + moved to staging.
vgate_assert 06 serial-contains 'gotabwm: hostint dragout seq=1 name=GuestDrag.txt'
vgate_assert 06 serial-contains 'gofiles: drag end delivered'
vgate_assert 06 output-contains 'host-dragout: staged seq=1 name=GuestDrag.txt'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 python-archive tools/gate/spec-support/live-hostint.pyar assert-06-python-01

# ---- 07: M186d (#3181) — the seat speaks: say -> SPEAK -> synth -------
# --host-speech arms the lane (lanes=speech, a bit no earlier run has
# exercised); the runner's arm creates SAY/; GOSH `say hello` stages a
# SAY-<hex> intent marker; the seat signs it into a SPEAK record on its
# next tick; the runner verifies and hands the utterance to
# NSSpeechSynthesizer — queued, never blocking the VM. The receipts are
# the whole round-trip: seat emit (seq+len+sha) and the runner's speak
# hand-off (seq+sha+len). The bare runner still runs the real synth —
# NSSpeechSynthesizer needs no bundle — so the leg proves decode ->
# synth, not a stub.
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
# ONE session, the speech bit named at both ends.
vgate_assert 07 output-contains 'host-int: armed lanes=speech epoch='
vgate_assert 07 serial-contains 'gotabwm: hostint armed epoch='
vgate_assert 07 serial-contains 'lanes=speech'
# The staging receipt, the seat's signed emit, and the runner's
# consume -> synth hand-off — sha256("hello")[:8] on both receipts.
vgate_assert 07 serial-contains 'gosh: say queued len=5'
vgate_assert 07 serial-contains 'gotabwm: hostint speak seq=1 len=5 sha=2cf24dba'
vgate_assert 07 output-contains 'host-speech: speak seq=1 sha256=2cf24dba len=5'
vgate_assert 07 serial-absent '[EXC] parking:'
vgate_assert 07 python-archive tools/gate/spec-support/live-hostint.pyar assert-07-python-01

# ---- 08: M202c (#3386) — print through the glass ----------------------
# --host-print arms lane_print; the arm holds PRINT/ (pre-seeded with the
# refusal plants — the runner's mkdir is idempotent, the Swift unit test
# pins dir creation). GOREADER opens the fixture, the scripted `p` fires
# the verb post-`ready`, printq stages payload+PREQ, the seat signs seq=1,
# and the BARE runner takes the consent-free degrade: the payload moves
# to --host-print-dir as `saved` (a bare runner has no panel — the
# bundled NSPrintPanel leg is pinned by HostPrintTests, never claimed
# here). Negatives on the same boot: forged + stale-epoch PRINT records
# host-side; absent/dir/oversize PREQ payloads seat-side; the unmarked
# payload that earns no record at all.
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
# ONE session, the print bit named at both ends.
vgate_assert 08 output-contains 'host-int: armed lanes=print epoch='
vgate_assert 08 serial-contains 'gotabwm: hostint armed epoch='
vgate_assert 08 serial-contains 'lanes=print'
# The verb fired, the seat signed it, the runner's degrade landed it.
vgate_assert 08 serial-contains 'goreader: print PRINTSRC.PDF bytes=1184'
vgate_assert 08 serial-contains 'gotabwm: hostint print seq=1 name=PRINTSRC.PDF'
vgate_assert 08 output-contains 'host-print: saved seq=1 name=PRINTSRC.PDF'
# Seat-side PREQ plants: every refusal named. (Host-side bad_mac/
# stale_epoch on tag 11 are pinned class-A by HostPrintTests — a planted
# outbound record would race the seat's own MAC/epoch sweep, so class B
# plants refuse on the PREQ side where the seat alone answers.)
vgate_assert 08 serial-contains 'gotabwm: hostint refuse lane=print reason=gone'
vgate_assert 08 serial-contains 'gotabwm: hostint refuse lane=print reason=unsupported_kind'
vgate_assert 08 serial-contains 'gotabwm: hostint refuse lane=print reason=payload_too_large'
# Anti-spoof: the unmarked payload was never attributed.
vgate_assert 08 serial-absent 'UNMARKED'
vgate_assert 08 serial-absent '[EXC] parking:'
vgate_assert 08 python-archive tools/gate/spec-support/live-hostint.pyar assert-08-python-01

# ---- 09: M202c flags-off — the print verb names lane_disabled ---------
# The credentialed off-share with ZERO lane flags: GOREADER opens, `p`
# fires, and printq's staging sees no PRINT/ — the lane's byte-silence
# means the dir's absence IS the consent answer. Nothing is created,
# nothing is emitted, and the refusal is named on serial.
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

# ---- 10: #3387 (audit R5 F1) — lane-dir interference bounds -----------
# One armed session on a dedicated share: a >31-byte bad-charset poison
# name sits in HOSTINT (the old st_path_limit whole-listing kill), 20
# illegal-name files crowd OUTBOX beside one real REQ, and SAY/ carries
# 300 lawful-name files (the >256 snapshot bound). The seat now rides
# the paged v2 snapshot: the poison is a foreign row evicted by name,
# the REQ signs normally while the sweep drains, and the SAY flood is a
# bounded once-named io_error that takes down NO other lane.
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
# The poison never killed the listing: ARMED adopted, CLIP_IN applied,
# the foreign names refused by name (never printed — attacker text).
vgate_assert 10 serial-contains 'gotabwm: hostint refuse lane=dirlist reason=name_rejected'
vgate_assert 10 serial-contains 'gotabwm: hostint clip-in seq=1'
vgate_assert 10 serial-contains 'clip: r10-paste'
# The OUTBOX sweep names its sweep once while the REQ still signs.
vgate_assert 10 serial-contains 'gotabwm: hostint refuse lane=outbox reason=name_rejected'
vgate_assert 10 serial-contains 'gotabwm: hostint outbox seq=1 name=PAYLOAD.TXT'
vgate_assert 10 output-contains 'host-outbox: file seq=1 name=PAYLOAD.TXT'
# The >256 SAY flood: one named io_error (serial-exact = latched, not
# spammed) and the OTHER lanes prove the refusal stayed scoped.
vgate_assert 10 serial-exact 'gotabwm: hostint refuse lane=speech reason=io_error' 1
vgate_assert 10 serial-absent 'POISON'
vgate_assert 10 serial-absent 'BAD;NAME'
vgate_assert 10 serial-absent '[EXC] parking:'
vgate_assert 10 python-archive tools/gate/spec-support/live-hostint.pyar assert-10-python-01
