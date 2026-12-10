# live-agent-loop.spec -- M109d (issue #2400, ADR 0052) class-B: the agent
# loop end to end — one agent, one chain, six boots of the same truth.
# A host-side driver (tools/gate/fixtures/agent-app/agentloop.py, an
# agentctl Session over --net-tcp-connect-stream) acts ONLY through
# AGENTD verbs. Run 01's session authors the app (fs.write main.go) and
# does `flint init/add/commit` for the sources (gosh.run), then leaves
# its build-dispatch artifact (fs.write BUILD.REQ). The build CANNOT run
# in-session: agentd+gobuild+compile exceeds the 13-slot user task pool
# (observed live: `newosproc: sys_thread create failed` inside the
# compile child — the same wall live-dev-loop's header pins), so run 02
# is a monitor-only build boot that `vf cat`s the agent's request and
# execs GOBUILD on the armed share — the agent's dispatch, consumed
# on serial. Runs 03/04's sessions resume: they check the product exists
# via fs.read (the ELF outgrows the 4 KiB read cap, so `too_large` is the
# yes answer), compute its sha256 host-side over --share — named gap: no
# in-guest hasher exists (crypto/sha256 is outside the staged package
# surface) — write release.go in THREE fs.write halves so every pushed
# Change fits one wire segment (a multi-segment append request risks
# the documented retransmit-dedup corruption), commit thrice more,
# check the stream has all four commits, leave the second dispatch
# artifact (fs.write PUSH.REQ), and read the manifest back byte-for-byte.
# The release work is split across TWO sessions because each gosh.run
# burns task slots the reaper returns only lazily — ~10 sequential
# flint children in one boot starves the pool (live: `agentd: spawn
# pid=0 status=-1` then a timed_out refusal, #2430's own ENOSPC corner)
# and a fresh boot is a fresh pool. Run 05 is the SECOND monitor-dispatch
# boot — vf cat consumes PUSH.REQ, GOSH execs the push detached —
# because the ~2-4 min wire round trip always outlives an in-session
# verb: agentd sends the answer and it is never delivered (the same
# class of transport death as #2436, with the slow op as the trigger;
# observed live on every attempt).
#
# M173d (#3045, ADR 0052 amendment) two-principal posture: AGENTD runs
# under `exec -u2000` and every child it spawns inherits uid_agent
# (index D15), so everything the loop writes must live under an
# agent-owned root. AGENT/ and AGENT/AUDIT/ are kernel-minted
# (`trust.ensure_agent_roots`); the FLINT store subtree is granted to
# the agent by the seeded OWNERS.TXT row `FLINT 755 2000`, and the
# agent-sign/flint-remote SECRETS.TXT rows are scoped to uid 2000 —
# every FLINT consumer on this share is an agent principal. The two
# monitor-dispatch boots exec their consumers as uid_agent too: they
# are the agent's own build/push requests landing inside agent-owned
# workspace (a uid_user GOBUILD cannot write AGENT/APP/.BUILD, and a
# uid_user push cannot write FLINT/REMOTE.json). Runs 06/07 stay
# uid_user by design — the fresh share is the USER's machine pulling
# what the agent pushed. The hermetic flintd rides this spec's
# own lane, 127.0.0.1:4750 (a shared port means a sibling gate's claim
# refuses this run at setup; go-flint pins 4749 for the same
# reason). Run 05's post-run assert verifies the stream landed
# byte-verbatim + every Change signed by the guest's agent-sign key,
# then materializes only the untrusted drop — the fresh share's
# streams/ stays EMPTY, so the install leg must clone the stream over
# the wire itself (the ELF can never ride a wire read: go-flint's
# documented bound).
# Runs 06/07 boot a FRESH --cvc-file share: `store ls` clones the
# stream over the wire and folds the catalog (one boot — the consumer
# chain is GOSH→STORE→FLINT per command and ~8 nested children starves
# the same pool), then `store install main` verifies keyring + signature
# + manifest + ELF sha end to end and the guest-built app prints its own
# marker on the final boot. Every hop leaves an AGENT/AUDIT receipt (the
# lane persists across the three agentd boots on the one armed share);
# vgate_repeat 5 is the card's K=5, and the last run's assert resets the
# workspaces, drops, receipts, and the flintd store so each pass is a
# fresh loop rather than a replay.
#
# Every run rides --cpus 1: the chain's evidence is the agent's verbs and
# the install, not core count — and the KNOWN OPEN FLAKE #2436 can starve
# the guest's TCP TX under the smp serial flood (observed here: the guest
# ACKed the full fs.write request, then its session died and the daemon
# reported client_close while the runner still held the socket open).
# Single-core removes the flood the flake rides on; when #2436 lands this
# spec can drop the flag.
#
# HOST PREREQS:
#   bash tools/go/build-gosh.sh    -> .build/go/GOSH.ELF
#   bash tools/go/build-agentd.sh  -> .build/go/AGENTD.ELF
#   bash tools/go/build-flint.sh   -> .build/go/FLINT.ELF
#   bash tools/go/build-gobuild.sh -> .build/go/GOBUILD.ELF
#   bash tools/go/build-gotool.sh  -> .build/go/GOCMD{COMPILE,LINK}.ELF
#   bash tools/go/build-store.sh   -> .build/go/STORE.ELF
#   bash tools/go/stage-selfhost.sh -> .build/go/selfhost/{GOIMPORT.CFG,
#                                      GOPKGS.TXT,GPKG_*.a}
#   ../flint-server + ../flint-client checkouts (see live-dev-loop.spec)
# exec-order: intentional -- runs 01/03/04 exec AGENTD (the session
#   daemon, never awaited) and end on 'agentd: session end', which only
#   the session lifecycle prints. Runs 02/05 `vf cat` precede the exec
#   and end on the build's/push's own markers; runs 06/07 are one
#   sourced chain each, ending on ls' and the app's own markers.

vgate_name live-agent-loop "issue #2400 M109d: the agent loop end to end — agent-authored app, GOBUILD, flint push, fresh-share install + run"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 5 BOOTS

# ---- boot scripts -----------------------------------------------------------
# Runs 01/03 ride the session daemon under --allow-exec (the gosh.run
# verb); run 02 is the agentd-free build boot (the four-runtime wall is
# the header's subject); run 04 is the fresh-share consumer.
vgate_file script-01.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec -u2000 AGENTD.ELF --allow-exec
EOF

vgate_file script-02.txt <<'EOF'
vf cat AGENT/BUILD.REQ
exec -u2000 GOBUILD.ELF /host/AGENT/APP -o /host/AGENT/APP.ELF
EOF

vgate_file script-03.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec -u2000 AGENTD.ELF --allow-exec
EOF

vgate_file script-04.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec -u2000 AGENTD.ELF --allow-exec
EOF

vgate_file script-05.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
vf cat AGENT/PUSH.REQ
exec -u2000 GOSH.ELF -c "FLINT.ELF push --remote=10.0.0.2:4750 --stream=main"
EOF

vgate_file script-06.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOSH.ELF -c "source /host/FLINTJ/LS.SH"
EOF

vgate_file script-07.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOSH.ELF -c "source /host/FLINTJ/I.SH"
EOF

# ---- setup --------------------------------------------------------------------
vgate_setup_python_archive tools/gate/spec-support/live-agent-loop.pyar setup-01

# ---- 01: the agent authors the app and commits the sources ----------------------
vgate_run 01 -- \
    --cpus 1 \
    --net '$RUN_DIR/cap01.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:4747 \
    --net-tcp-connect-stream 'tools/gate/fixtures/agent-app/agentloop.py' \
    --net-tcp-connect-stream-arg harness \
    --net-tcp-connect-stream-arg '--share=$RUN_DIR/share' \
    --net-tcp-connect-stream-arg '--key-file=$RUN_DIR/devin.key' \
    --net-tcp-connect-stream-arg '--phase=author' \
    --net-tcp-connect-after 'agentd: listen 4747' \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-01.txt' \
    --script-expect 'agentd: session end reason=client_close' \
    --script-expect-tail 4 --timeout 300

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'agentd: start exec=on'
vgate_assert 01 serial-contains 'agentd: listen 4747'
vgate_assert 01 serial-contains 'agentd: accepted'
vgate_assert 01 serial-contains 'agentd: auth ok agent=devin'
vgate_assert 01 serial-contains 'verb=fs.write ok'
vgate_assert 01 serial-contains 'verb=gosh.run ok'
vgate_assert 01 serial-contains 'agentd: spawn pid='
vgate_assert 01 serial-contains 'agentd: reap pid='
vgate_assert 01 serial-contains 'name=FLINT.ELF uid=2000'
vgate_assert 01 serial-contains 'flint: init ok ws=agentapp stream=main'
vgate_assert 01 serial-contains 'flint: add files=1 new=2 modified=0 deleted=0 unchanged=0'
vgate_assert 01 serial-contains 'flint: commit ok id='
vgate_assert 01 serial-contains 'agentd: session end reason=client_close'
vgate_assert 01 output-contains 'NET-TCP-STREAM: ENABLED'
vgate_assert 01 output-contains 'ALOOP: t='
vgate_assert 01 output-contains 'ok handshake'
vgate_assert 01 output-contains 'ok author'
vgate_assert 01 output-contains 'ok init'
vgate_assert 01 output-contains 'ok add-src'
vgate_assert 01 output-contains 'ok commit-src'
vgate_assert 01 output-contains 'ok build-request'
vgate_assert 01 output-contains 'PASS agentloop'
vgate_assert 01 output-contains 'NET-TCP-STREAM: probe exited status=0'
vgate_assert 01 share-contains 'AGENT/APP/main.go' 'agentapp: shipped by an agent'
vgate_assert 01 share-contains 'AGENT/BUILD.REQ' 'ALOOP-BUILD-REQUEST'
vgate_assert 01 serial-absent 'agentd: auth fail'
vgate_assert 01 serial-absent 'flint: refuse'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'
vgate_assert 01 serial-absent 'cannot allocate memory'
vgate_assert 01 serial-absent 'newosproc: sys_thread create failed'
vgate_assert 01 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 01 serial-absent 'abababababababababababababababababababababababababababababababab'
vgate_assert 01 serial-absent 'a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5'
vgate_assert 01 serial-absent '0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a'

# ---- 02: the agentd-free build boot consumes the dispatch -----------------------
vgate_run 02 -- \
    --cpus 1 \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-02.txt' \
    --script-expect 'gobuild: build OK -> /host/AGENT/APP.ELF' \
    --script-expect-tail 3 --timeout 240

# `vf cat` is a stat op — it prints path+size+cksum, not the body — so the
# dispatch's serial marker is the cat of the agent-written request file
# itself (its content is run 01's share-contains + the AUDIT receipt).
vgate_assert 02 serial-contains 'vf: cat AGENT/BUILD.REQ size='
vgate_assert 02 serial-contains 'vf: cat ok'
vgate_assert 02 serial-contains 'gobuild: order main'
vgate_assert 02 serial-contains 'gobuild: compile main GOCMDCOMPILE.ELF status=0'
vgate_assert 02 serial-contains 'gobuild: link GOCMDLINK.ELF status=0'
vgate_assert 02 serial-contains 'gobuild: build OK -> /host/AGENT/APP.ELF'
vgate_assert 02 serial-contains 'name=GOBUILD.ELF uid=2000'
vgate_assert 02 serial-absent 'gobuild: FAIL'
vgate_assert 02 serial-absent 'newosproc: sys_thread create failed'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'
vgate_assert 02 python-archive tools/gate/spec-support/live-agent-loop.pyar assert-02-python-01

# ---- 03: the agent resumes — manifest, release commits, push --------------------
vgate_run 03 -- \
    --cpus 1 \
    --net '$RUN_DIR/cap03.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:4747 \
    --net-tcp-connect-stream 'tools/gate/fixtures/agent-app/agentloop.py' \
    --net-tcp-connect-stream-arg harness \
    --net-tcp-connect-stream-arg '--share=$RUN_DIR/share' \
    --net-tcp-connect-stream-arg '--key-file=$RUN_DIR/devin.key' \
    --net-tcp-connect-stream-arg '--phase=release-a' \
    --net-tcp-connect-after 'agentd: listen 4747' \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-03.txt' \
    --script-expect 'agentd: session end reason=client_close' \
    --script-expect-tail 4 --timeout 300

vgate_assert 03 serial-contains 'agentd: auth ok agent=devin'
vgate_assert 03 serial-contains 'verb=fs.write ok'
vgate_assert 03 serial-contains 'verb=gosh.run ok'
vgate_assert 03 serial-contains 'flint: add files=2 new=2 modified=0 deleted=0 unchanged=2'
vgate_assert 03 serial-contains 'flint: add files=2 new=1 modified=0 deleted=0 unchanged=4'
vgate_assert 03 serial-count 'flint: commit ok id=' 2
vgate_assert 03 serial-contains 'agentd: session end reason=client_close'
vgate_assert 03 output-contains 'ok built'
vgate_assert 03 output-contains 'ok manifest-a'
vgate_assert 03 output-contains 'ok commit-rel-a'
vgate_assert 03 output-contains 'ok manifest-b'
vgate_assert 03 output-contains 'ok commit-rel-b'
vgate_assert 03 output-contains 'PASS agentloop'
vgate_assert 03 output-contains 'NET-TCP-STREAM: probe exited status=0'
vgate_assert 03 share-contains 'AGENT/APP/release.go' 'ReleaseELFSHA256'
vgate_assert 03 serial-absent 'flint: refuse'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'
vgate_assert 03 serial-absent 'newosproc: sys_thread create failed'
vgate_assert 03 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 03 serial-absent 'abababababababababababababababababababababababababababababababab'
vgate_assert 03 serial-absent 'a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5'
vgate_assert 03 serial-absent '0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a'

# ---- 04: the agent's THIRD session — last manifest half, dispatch, roundtrip ----
# Two release sessions instead of one: each gosh.run burns task slots the
# reaper returns only lazily, and ~10 sequential flint children in one
# boot starves the pool — the live evidence is `agentd: spawn pid=0
# status=-1` then a timed_out refusal, #2430's own ENOSPC corner. A
# fresh boot is a fresh pool.
vgate_run 04 -- \
    --cpus 1 \
    --net '$RUN_DIR/cap04.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:4747 \
    --net-tcp-connect-stream 'tools/gate/fixtures/agent-app/agentloop.py' \
    --net-tcp-connect-stream-arg harness \
    --net-tcp-connect-stream-arg '--share=$RUN_DIR/share' \
    --net-tcp-connect-stream-arg '--key-file=$RUN_DIR/devin.key' \
    --net-tcp-connect-stream-arg '--phase=release-b' \
    --net-tcp-connect-after 'agentd: listen 4747' \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-04.txt' \
    --script-expect 'agentd: session end reason=client_close' \
    --script-expect-tail 4 --timeout 300

vgate_assert 04 serial-contains 'agentd: auth ok agent=devin'
vgate_assert 04 serial-contains 'verb=fs.write ok'
vgate_assert 04 serial-contains 'verb=gosh.run ok'
vgate_assert 04 serial-contains 'flint: add files=2 new=1 modified=0 deleted=0 unchanged=5'
vgate_assert 04 serial-contains 'flint: commit ok id='
vgate_assert 04 serial-contains 'agentd: session end reason=client_close'
vgate_assert 04 output-contains 'ok manifest-c'
vgate_assert 04 output-contains 'ok add-rel-c'
vgate_assert 04 output-contains 'ok commit-rel-c'
vgate_assert 04 output-contains 'ok commits-ready'
vgate_assert 04 output-contains 'ok push-request'
vgate_assert 04 output-contains 'ok roundtrip'
vgate_assert 04 output-contains 'PASS agentloop'
vgate_assert 04 output-contains 'NET-TCP-STREAM: probe exited status=0'
vgate_assert 04 share-contains 'AGENT/APP/release.go' 'ReleaseManifestRow'
vgate_assert 04 share-contains 'AGENT/PUSH.REQ' 'ALOOP-PUSH-REQUEST'
vgate_assert 04 serial-absent 'flint: refuse'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'
vgate_assert 04 serial-absent 'newosproc: sys_thread create failed'
vgate_assert 04 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 04 serial-absent 'abababababababababababababababababababababababababababababababab'
vgate_assert 04 serial-absent 'a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5'
vgate_assert 04 serial-absent '0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a'

# ---- 05: the agentd-free publish boot consumes PUSH.REQ ---------------------------
# The ~2-4 min wire round trip always outlives an in-session verb — the
# response is sent by agentd and never delivered (the same class of
# transport death as #2436, just the slow-drip trigger; observed live on
# every attempt). So the push rides the SAME monitor-dispatch seam as the
# build: vf cat consumes the agent's fs.write'd request, GOSH execs the
# push detached, and 'flint: push ok' is the marker. No session exists to
# kill.
vgate_run 05 -- \
    --cpus 1 \
    --net '$RUN_DIR/cap05.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4750:relay --net-tcp-respond-relay 127.0.0.1:4750 \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-05.txt' \
    --script-expect 'flint: push ok stream=main changes=4' \
    --script-expect-tail 4 --timeout 300

vgate_assert 05 serial-contains 'vf: cat AGENT/PUSH.REQ size='
vgate_assert 05 serial-contains 'vf: cat ok'
vgate_assert 05 serial-contains 'flint: push ok stream=main changes=4'
vgate_assert 05 serial-contains 'name=FLINT.ELF uid=2000'
vgate_assert 05 serial-absent 'flint: refuse'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'
vgate_assert 05 serial-absent 'newosproc: sys_thread create failed'
vgate_assert 05 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 05 serial-absent 'abababababababababababababababababababababababababababababababab'
vgate_assert 05 serial-absent 'a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5'
vgate_assert 05 serial-absent '0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a'

# M109c receipts: every dispatch — fs.write, every gosh.run (each with its
# pre-exec intent pair), and the session frames — lands in AGENT/AUDIT as
# a MAC'd RCPT- file across ALL agentd boots (the lane persists on the
# armed share); verified against the pinned agent-hmac row.
vgate_assert 05 python-archive tools/gate/spec-support/live-agent-loop.pyar assert-05-python-01

# The pushed stream: byte-verbatim against the local log, every Change
# authored by the guest's agent-sign key, and each Change line under the
# relay fill bound the two-half manifest was designed around. Then the
# fresh share's untrusted drop materializes — the only bytes that can
# never ride the wire.
vgate_assert 05 python-archive tools/gate/spec-support/live-agent-loop.pyar assert-05-python-02

# ---- 06: the fresh VM's catalog leg — ls folds the wire clone --------------------
vgate_run 06 -- \
    --cpus 1 \
    --cvc-file '$RUN_DIR/install-share' \
    --virtio-fs '$RUN_DIR/install-share' \
    --net '$RUN_DIR/cap06.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4750:relay --net-tcp-respond-relay 127.0.0.1:4750 \
    --script '$RUN_DIR/script-06.txt' \
    --script-expect 'store: ls ok entries=1' \
    --script-expect-tail 4 --timeout 300

vgate_assert 06 serial-contains 'store: ls'
vgate_assert 06 serial-contains 'flint: clone ok stream=main changes=4'
vgate_assert 06 serial-contains 'store: stream main release name=AGENTAPP version=1.0.0'
vgate_assert 06 serial-contains 'publisher_name=agentapp publisher_state=trusted'
vgate_assert 06 serial-contains 'store: ls ok entries=1'
vgate_assert 06 serial-absent 'store: refuse'
vgate_assert 06 serial-absent 'flint: refuse'
vgate_assert 06 serial-absent 'sig_invalid'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 serial-absent 'exited status=139'
vgate_assert 06 serial-absent 'abababababababababababababababababababababababababababababababab'
# ---- 07: the fresh VM installs and runs what the agent shipped ------------------
# Install+run gets its own boot apart from ls: the consumer chain is
# GOSH→STORE→FLINT per command and the task pool starves past ~8 nested
# children (live: `store: refuse sync_failed exec` with the fourth spawn
# refusing outright — the same pool wall, at the leaf of the journey).
vgate_run 07 -- \
    --cpus 1 \
    --cvc-file '$RUN_DIR/install-share' \
    --net '$RUN_DIR/cap07.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4750:relay --net-tcp-respond-relay 127.0.0.1:4750 \
    --virtio-fs '$RUN_DIR/install-share' \
    --script '$RUN_DIR/script-07.txt' \
    --script-expect 'agentapp OK' --script-expect-tail 3 --timeout 300

vgate_assert 07 serial-contains 'store: install main'
vgate_assert 07 serial-contains 'store: verify main'
vgate_assert 07 serial-contains 'sig: verified'
vgate_assert 07 serial-contains 'store: verified main'
vgate_assert 07 serial-contains 'store: install ok AGENTAPP.ELF version=1.0.0'
vgate_assert 07 serial-contains 'agentapp: shipped by an agent through the loop'
vgate_assert 07 serial-contains 'agentapp OK'
vgate_assert 07 serial-contains 'procs AGENTAPP.ELF exited status=0'
vgate_assert 07 serial-absent 'flint: refuse'
vgate_assert 07 serial-absent 'sig_invalid'
vgate_assert 07 serial-absent 'elf_mismatch'
vgate_assert 07 serial-absent '[EXC] parking:'
vgate_assert 07 serial-absent 'exited status=139'
vgate_assert 07 serial-absent 'abababababababababababababababababababababababababababababababab'

vgate_assert 07 python-archive tools/gate/spec-support/live-agent-loop.pyar assert-07-python-01

# Per-iteration reset (K consecutive runs): wipe every artifact of the
# loop so the next pass is a fresh journey — the sandbox workspace, the
# flint store, the receipts, the dispatch artifact, the fresh share's
# replica/drop/install — and restart flintd on an empty store (the push
# must `create` again).
vgate_assert 07 python-archive tools/gate/spec-support/live-agent-loop.pyar assert-07-python-02
