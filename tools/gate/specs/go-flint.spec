# go-flint.spec -- M103 (#2253, ADR 0049) class-B: FLINT agent-native source
# control for VirelaiOS.
#
# Run 01 (M103a #2253): proves go/parser + FLINT's Go-native Zig declaration
# scanner run in-guest over the 100-file corpus (50 .go + 50 .zig) staged at
# /host/FLINTC, producing the exact canonical Atom hashes and spans into
# /host/FLINTC.OUT (compared byte-for-byte against an independent host Python
# renderer of MANIFEST.json).
#
# Run 02 (M103b #2251): initializes workspace w over /host/FLINTW, stages the
# 245-Atom corpus, verifies idempotent re-add, applies a body edit + const
# removal in go/sample.go and a whitespace/comment edit in zig/sample.zig,
# re-adds (folding add+modify->add and add+delete->nothing), and checks status
# plus ATOMS.jsonl UUIDv7 invariants.
#
# Run 03 (M103c #2252): continuing workspace w on the primary share, commits
# the 244 staged adds as an Ed25519-signed Change using the app-bound
# `agent-sign` secret, lists the log, verifies the store (--all), and verifies
# the pinned good and bad vectors (--file=/host/FLINTV/{good,bad}.jsonl).
#
# Run 04 (M103c #2252): on an alternate share (`--cvc-file $RUN_DIR/nosign-share`)
# whose SECRETS.TXT has `#v1\n` only, runs init -> add -> commit and proves
# `flint: refuse secret_not_found` with no `streams/*.jsonl` written and
# `STAGE.jsonl` left intact.
#
# Runs 05-07 (M103d #2254, M215a #3922): on `--cvc-file $RUN_DIR/clean-share`,
# proves two-VM fork + attach/replay (`init --stream=feature`) + disjoint edits
# on X and Y + semantic merge on Ops (`flint: merge ok conflicts=0`, `merge
# materialized files=1` — the merged calc.go lands on disk, re-merge `flint:
# merge up to date`, `verify --all` 4x `sig: verified`) plus the M215a
# `flint checkout --stream main --dir` leg emitting the merged tree.
#
# Runs 08-10 (M103d #2254): on `--cvc-file $RUN_DIR/conflict-share`, proves two
# machines editing X differently produce `flint: merge conflict atom=calc.X
# type=concurrent_modify` and `flint: merge conflicts=1` with `MERGE.json`
# written and main's stream log and head unchanged.
#
# Run 30 (M215a #3922): on `--cvc-file $RUN_DIR/noblob-share`, a stream whose
# history predates the blobs/ lane refuses `flint: refuse body_missing` on
# checkout rather than emitting empty files.
#
# Run 31 (M215b #3923): on rename-share, the explicit rename/mv verbs stage
# identity Ops after the user edits source, commit them, render them in
# status/diff/log, and checkout round-trips the renamed/moved file bodies.
#
# Runs 11-13 (M101a #2313): FLINT-SYNC/1 remote verbs over hermetic --net.
# The setup hook locates a sibling ../flint-server checkout (FLINT_SERVER_DIR
# override, Zig 0.17 — same recovery pattern as GO_FORK_DIR), `zig build`s
# flintd, seeds its store with the pinned sync-seed stream, and serves it on
# 127.0.0.1:4749 with --auth-key. The runner relays guest dials of
# 10.0.0.2:4749 to it (--net-tcp-respond/-relay). The port is 4749, NOT
# the fleet's 4748: these setup hooks used to sweep the incumbent with
# `lsof -ti tcp:<port> | xargs kill -9`, so a shared port meant
# sibling-worktree gates murdered each other's flintd mid-run — observed:
# run 15's `store ls` answered by a foreign gate's loopd-store (empty
# stream list). Since #3909 the sweep is gone: every hook calls
# tools/lib/port_guard.py, which reaps only an ORPHANED holder and
# refuses naming a live one. 4749 is go-flint's own lane; a shared lane
# now fails loudly at setup instead of killing a sibling. Run 11 proves
# `flint
# ls-remote` + `clone <addr> <stream>` writing raw-JSONL verbatim into
# sync-share; run 12 re-boots on the SAME share (the conflict-share pattern)
# for `verify --all` + M101b `verify --remote` + a REMOTE.json-bound bare
# `pull`; run 13 proves a wrong `flint-remote` secret refuses `auth_failed`
# and writes nothing. M101b (#2314): sync-share carries a TRUSTED.TXT
# keyring pinning the seed stream's author — without it clone/pull refuse
# keyring_missing. Splitting
# clone and verify/pull across boots also keeps the sequential-exec path off
# the task-slot/file-channel reclamation race the M103 gate relies on
# vi.Sleep(1) to absorb (observed: `gosh: FLINT.ELF: not found` +
# stream_missing on the immediately-next invocation after a socket session).
# M218a (#4036) pins that upstream oracle at rev=492ec039/SPECREV=4, asserts
# `flint: remote spec_rev=4` in run 11, uses runs 28/29 to prove the guest
# daemon's transitional `spec_rev=1` plus named unknown-op refusal, and runs
# a real pinned rev-3 upstream flintd on lane 4753 in run 32 so the guest
# prints its rev-3/history-only unknown-blob-op degradation. Run 36 pushes
# the same content-bearing replica to the pinned rev-4 oracle and verifies
# the upstream sharded blob plus signed manifest landed server-side.
#
# Runs 14-15 (M101c #2315): the install seam. The publisher artifact is
# the SIGNED release Change — a stream `rel` whose head covers
# `release.go` carrying ReleaseName/ReleaseVersion/ReleaseELFSHA256/
# ReleaseManifestRow (the flint-client#48 convention). The hook mints it
# with the pinned test key through store's env-gated generator
# (fixture_gen_test.go — parser atoms + FLINT canonical bytes + Ed25519
# against the CURRENT GOHELLO.ELF) and stages it verbatim onto flintd's
# `rel` AND the consumer's local replica: `flint push`/`clone` cannot
# carry a release-sized Change — the ~2 KiB append request outruns the
# kernel's 1460-byte TCPSend payload bound and the relay's verbatim
# retransmission mangles multi-segment requests (observed: flintd logs
# seq:null/op:unknown, client hangs to ETIMEDOUT); the matching `read`
# reply crosses the guest's ~1460 B recv-fill boundary and deadlocks the
# ACK-gated pump (observed — relay log ends at a 2114-byte buffer with
# the guest ACK frozen at exactly 1460). Wire verbs whose requests AND
# replies stay under the bound (hello/auth/list/heads) still run for
# real; every verification leg (keyring, Ed25519, atom hash, ELF sha256)
# is intact — only the transport of the signed bytes differs.
# Run 14 plays the CONSUMER on store-share: `store ls` sees
# `rel release`/`main no-release`, `store install rel` verifies the
# local chain against the remote head (keyring-gated, no pull needed on
# match), re-parses the untrusted /host/DROP release.go against the
# signed head's new_hash, sha256s the fetched ELF against
# ReleaseELFSHA256, and only then WriteFileSafes /host/GOHELLO.ELF + the
# APPS.TXT row — `GOHELLO.ELF` then execs. STORE speaks the wire itself
# ONLY for `ls`+head checks (a minimal hello/auth/list client; the
# shared secret is bound to STORE.ELF via the apps allowlist):
# pull/verify are direct FLINT.ELF execs — an inner GOSH.ELF -c capture
# would put FOUR Go runtimes on the task pool at once (outer gosh +
# store + gosh + flint = 16 > 13 user slots) and the child dies
# `newosproc: sys_thread create failed`. The child's `flint: refuse
# <name>` still reaches serial verbatim; STORE reports store: refuse
# sync_failed alongside it.
#
# Runs 15-17 (M101e #2317): the acceptance legs — update, rollback, and
# the standing negatives, all on store-share (state carries boot to
# boot). The v2 fixture is GOHELLO.ELF with its marker literal patched
# ("virelai-go OK" -> "virelai-go V2"): distinct bytes, distinct sha256,
# a distinct serial marker — no second build. Its release Change is
# parented on v1's with modify ops for the two moved atoms
# (ReleaseVersion + ReleaseELFSHA256), minted by the same env-gated
# generator. The wire still cannot carry a release-sized Change, so run
# 15's script advances the local `rel` replica to v2 by file copy (the
# same seam M101c staged v1 with) — `flint pull` then answers "up to
# date" because the remote head is already inside local history — and
# `store update` runs the full verify + fetch + WriteFileSafe publish
# for real. `store rollback` re-materializes the retained .prev bytes.
# Run 16 is the update negatives: a bad v2 ELF drop refuses elf_mismatch
# BEFORE any publish (old state untouched), then `echo >>` appends stage
# the torn-publish shapes — a diverged .prev refuses rollback with
# prev_mismatch, a diverged live ELF (STORE.TXT still records v1) makes
# update AND rollback refuse state_mismatch — and the post-run python
# pins every tracked file byte-exact. (`cat >` cannot move a >4 KiB file
# in-guest — readBounded — so the tears are appends.) Run 17 removes the app
# (remove needs no hash match — the recovery path), then refuses
# installs on the tampered drops plus the two publisher negatives:
# badkey/revkey are ~400 B empty-ops Changes served ONLY by flintd —
# small enough to clone over the wire for real, so the keyring gate
# fires: badkey's author is simply absent (key_unknown) and revkey's is
# a revoked= row in TRUSTED.TXT (key_revoked). Both also refuse inside
# run 14's `store ls` — the honest negatives print in the same boot as
# the happy path.
#
# Runs 18-19 (M110b #2404): the signed catalog. The `rel` fixture now
# carries ADR 0055's optional consts (summary/description/category); a
# SECOND publisher key (pinned `name=acme` in TRUSTED.TXT) signs stream
# `rel2` whose release carries every catalog field including a pinned
# icon blob; and stream `legacy` ships a bare four-const manifest. Run
# 18 renders the catalog — `store ls` folds each release stream's consts
# + derived publisher fingerprint, --category/--search filter it, and
# `store info rel2` renders the detail card. Run 19 is the refusal leg —
# `store info rel` against a tampered-description drop refuses
# release_mismatch — plus the legacy release installing + execing. They
# split across boots because a socket-heavy catalog pass depletes the
# task pool for the reaper's schedule (the same race that split the
# M101a sync runs — observed: `newosproc`/`wait failed` ate the install
# execs when one boot ran six store verbs).
#
# Runs 20-21 (M110d #2406): the third-party publisher drill on a FRESH
# share (tp-share, the runs 05-07 --cvc-file pattern). The acme key
# signs a THIRD release stream `acme` whose ELF is the fixture app
# (tools/gate/fixtures/third-party-app/acmeapp.go — an in-repo stand-in
# for a foreign publisher's program, built per run by the setup hook so
# its sha256 always matches the signed manifest). `acme` is served on
# the same flintd as every other release stream — one remote, one lane:
# a second listener on its own port is only a second process to argue
# with over a port (observed: a foreign gate's flintd answered for this
# spec's second listener the first time these runs were attempted). Its
# replica is staged on store-share too
# (run 14's catalog now lists the acme publisher's second app, so the
# 4-entry count is the honest one). tp-share is the fresh consumer —
# its own APPS.TXT/STORE.TXT, every release replica staged verbatim (the
# staged-bytes seam; without them `store ls` would try to clone a
# release-sized Change), the drops, and a TRUSTED.TXT that pins
# sync-seed + acme and revokes revkey's author, plus a staged variant
# with acme moved to a revoked= row. Run 20 is the run-14 shape on the
# fresh share: the catalog lists the acme entry, `store install acme`
# verifies + publishes ACMEAPP.ELF, and the app runs (`acme-app OK` —
# asserted on run 21's fresh boot: the exec right after a socket-heavy
# install is the shape the task-pool race eats, observed `gosh:
# ACMEAPP.ELF: not found` on a green install). Run 21 is the
# install-time negatives by name: `store install badkey`/`revkey`
# clone over the wire and refuse key_unknown/key_revoked inside
# FLINT.ELF; then the in-guest keyring swap revokes the acme publisher
# AFTER its app was published AND installed — `store install acme` now
# refuses key_revoked at the verify --all --trusted gate, the strongest
# form of "revoked after publish" (an already-synced release refused at
# materialization; the installed bytes stay, revocation gates only new
# installs). The legs split across boots for the same task-pool reason
# as runs 18-19.
#
# Runs 22-24 (M113d #2420, ADR 0054 D10): ReleaseCaps declare + consent
# on a fresh `caps-share` under the bare shim (wm=none — the go-calc
# drive shape: GOSET.ELF is typed via --input-string). `caprel` is
# a signed release stream whose manifests carry ReleaseCaps: v1 asks
# file,net, v2 narrows to file, v3 widens to file,debug,net. Run 22
# installs it unprivileged (STORE can only `grant propose` — the admin
# slot refuses it EACCES), execs GOHELLO at the ambient baseline, then
# GOSET -u0 (the monitor's admin spawn — CAP_PROC_ADMIN, the
# cap half of the seat-or-cap gate) opens the grants pane: `refuse`
# declines without a write, `grant` lands (bin, sha, words) through slot
# 89. Run 23's non-widening update re-pins the row to the new image with
# the consented words verbatim (`store: grant keep`, no fresh ask). Run
# 24's widening update leaves the row stale — the unconsented v3 image
# refuses `grant_stale` at exec — until the pane's re-consent binds the
# widened set.
#
# Runs 26-27 (M138c #2777): history surface on a dedicated `hist-share` —
# the clean-share two-workspace shape (base on main, fork feature, X:=10 on
# feature, Y:=20 on main, merge back). Run 26 builds the DAG and exercises
# `flint blame` (per-line change-id + author attribution through the atom
# table), `flint log --graph` (ASCII lanes over parent+merged edges), and
# `flint tag` create/list. Run 27 re-boots the SAME share so `tag -l`
# proves TAGS.jsonl persisted, then `tag -d` empties it.
#
# Run 25 (M113f #2422): the acceptance chain — ONE app taken end to end
# in ONE boot on a pristine copy of the caps-share staging (runs 22-24
# mutate that share). The guest script installs caprel (the signed
# ReleaseCaps — `store: grant propose`), runs GOSET in the -u0 gosh so
# the seat-cap consent lands the hash-bound row, execs GOHELLO under
# the row (verdict=measured + audit:<word>_denied receipts for the
# words its image actually touches outside file,net), and renders
# GOTOP's trust tab — declare -> consent -> measured exec -> audit
# receipt -> viewer, the #2422 chain verbatim. GOSET is inside the
# .SH (not a monitor spawn) so the confined exec and the viewer come
# after it in guest-script order; the typed consent goes over
# --input-chords (the burst ends on `escape` to hand the console back)
# and GOTOP's tab switch is the --input-string slot.
#
# This spec is grown across M103a-d/M101a-e + M110b/d + M113d + M113f
# and is NOT vgate_repeat-safe (runs 01-03, 05-07, 08-10, 14-21, and
# 22-25 share /host state across boots).
#
# HOST PREREQ:
#   bash tools/go/build-flint.sh -> .build/go/FLINT.ELF
#   bash tools/go/build-gosh.sh  -> .build/go/GOSH.ELF
#   bash tools/go/build-store.sh -> .build/go/STORE.ELF
#   bash tools/go/build-go.sh    -> .build/go/GOHELLO.ELF
#   bash tools/go/build-goset.sh -> .build/go/GOSET.ELF       (runs 22/24)
#   bash tools/go/build-gotop.sh -> .build/go/GOTOP.ELF       (run 25)
#   bash tools/go/build-flintd.sh -> .build/go/FLINTD.ELF     (runs 28/29)
#   (no seat: wm=none keeps every EL0 slot for the Go legs)
#   ../flint-server checkout (or FLINT_SERVER_DIR=...) for runs 11-17 only;
#   the hook zig-builds flintd. flint-server is drawmeanelephant's repo under
#   the VirelaiOS proprietary source-available license (not GPL-family).
#   The setup hook builds the M110d fixture app itself
#   (tools/gate/fixtures/third-party-app/acmeapp.go ->
#   .build/go/ACMEAPP.ELF via build-go.sh + the fork toolchain).
#
# exec-order: assert-proven -- run 01 ends on `flint: parse files=`, run 02
# ends on `flint: status `, run 03 ends on `sig_invalid`, run 04 ends on
# `flint: refuse secret_not_found`, runs 05/08 end on `flint: fork ok`, runs
# 06/09 end on `flint: commit ok`, run 07 ends on `flint: status ws=a`, run
# 10 ends on `flint: merge conflicts=1`, run 11 ends on `flint: clone ok`,
# run 12 ends on `flint: pull up to date`, run 13 ends on `flint: refuse
# auth_failed`, runs 14/15 end on `virelai-go OK` (the v1 install, then the
# rollback restoring it), run 16 ends on `m101e: torn-state legs done`, run
# 17 ends on `m101e: negatives done`, run 18 ends on `m110b: catalog ls
# done`, run 19 ends on `m110b: catalog legs done`, run 20 ends on `m110d:
# install done`, and run 21 ends on `m110d: negatives done`. Runs 28/29 end on
# `flintd: session close`; run 30 ends on `flint: refuse body_missing`. Runs 22/24
# end on `goset: grant written name=GOHELLO.ELF`; run 23 ends on `m113d:
# keep done`; run 25 ends on GOTOP's rendered trust-app marker for the
# confined GOHELLO.ELF — the last program output in the chain (every
# asserted line is program output).

vgate_name go-flint "M103 #2253/#2251/#2252/#2254 (ADR 0049): FLINT.ELF parser corpus, flat-file store, signed commit, fork, and semantic merge on Ops"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script-01.txt <<'EOF'
exec FLINT.ELF parse-corpus /host/FLINTC
EOF

vgate_file script-02.txt <<'EOF'
exec GOSH.ELF -c "source /host/FLINTJ/02.SH"
EOF

vgate_file script-03.txt <<'EOF'
exec GOSH.ELF -c "source /host/FLINTJ/03.SH"
EOF

vgate_file script-04.txt <<'EOF'
exec GOSH.ELF -c "source /host/FLINTJ/04.SH"
EOF

vgate_file script-05.txt <<'EOF'
exec GOSH.ELF -c "source /host/FLINTJ/05.SH"
EOF

vgate_file script-06.txt <<'EOF'
exec GOSH.ELF -c "source /host/FLINTJ/06.SH"
EOF

vgate_file script-07.txt <<'EOF'
exec GOSH.ELF -c "source /host/FLINTJ/07.SH"
EOF

vgate_file script-08.txt <<'EOF'
exec GOSH.ELF -c "source /host/FLINTJ/08.SH"
EOF

vgate_file script-09.txt <<'EOF'
exec GOSH.ELF -c "source /host/FLINTJ/09.SH"
EOF

vgate_file script-10.txt <<'EOF'
exec GOSH.ELF -c "source /host/FLINTJ/10.SH"
EOF

vgate_file script-11.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOSH.ELF -c "source /host/FLINTJ/11.SH"
EOF

vgate_file script-12.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOSH.ELF -c "source /host/FLINTJ/12.SH"
EOF

vgate_file script-13.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOSH.ELF -c "source /host/FLINTJ/13.SH"
EOF

vgate_file script-32.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOSH.ELF -c "source /host/FLINTJ/32.SH"
EOF

vgate_file script-36.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOSH.ELF -c "source /host/FLINTJ/36.SH"
EOF

vgate_file script-37.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOSH.ELF -c "source /host/FLINTJ/37.SH"
EOF

vgate_file script-38.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOSH.ELF -c "source /host/FLINTJ/38.SH"
EOF

vgate_file script-39.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOSH.ELF -c "source /host/FLINTJ/39.SH"
EOF

vgate_file script-40.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOSH.ELF -c "source /host/FLINTJ/40.SH"
EOF

vgate_file script-41.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec FLINTD.ELF --store=/host/FLINT --port=4748
EOF

vgate_file script-42.txt <<'EOF'
exec GOSH.ELF -c "source /host/FLINTJ/42.SH"
EOF

vgate_file script-43.txt <<'EOF'
exec GOSH.ELF -c "source /host/FLINTJ/43.SH"
EOF

# One GOSH.ELF -c pipeline: monitor `exec` lines all feed at boot —
# they do NOT sequence (observed `exec GOHELLO.ELF` racing ahead of the
# install that had not run yet). gosh's `;` chain sequences in-process,
# and the reclaim-safe depth is outer-gosh -> store -> flint = 3 Go
# runtimes (~12 slots, under the 13-user cap).
vgate_file script-14.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOSH.ELF -c "STORE.ELF ls --remote=10.0.0.2:4749 --channel=/host/DROP;STORE.ELF install rel --remote=10.0.0.2:4749 --channel=/host/DROP;GOHELLO.ELF"
EOF

# Runs 15-17 drive the multi-line install legs through staged .SH files —
# the replica advance and the torn-publish leg need `cat >` redirection,
# and a sourced script keeps the sequencing in-guest like runs 02-13.
vgate_file script-15.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOSH.ELF -c "source /host/FLINTJ/15.SH"
EOF

vgate_file script-16.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOSH.ELF -c "source /host/FLINTJ/16.SH"
EOF

vgate_file script-17.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOSH.ELF -c "source /host/FLINTJ/17.SH"
EOF

vgate_file script-18.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOSH.ELF -c "source /host/FLINTJ/18.SH"
EOF

vgate_file script-19.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOSH.ELF -c "source /host/FLINTJ/19.SH"
EOF

vgate_file script-20.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOSH.ELF -c "source /host/FLINTJ/20.SH"
EOF

vgate_file script-21.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOSH.ELF -c "source /host/FLINTJ/21.SH"
EOF

vgate_setup_python_archive tools/gate/spec-support/go-flint.pyar setup-01

# ---- 01: M103a in-guest parse-corpus over /host/FLINTC -----------------------
vgate_run 01 -- \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-01.txt' \
    --script-expect 'flint: parse files=' \
    --script-expect-tail 2 --timeout 180

vgate_assert 01 serial-contains 'exec: loaded FLINT.ELF'
vgate_assert 01 serial-contains 'flint: parse files=100 atoms=245 parse_errors=0'
vgate_assert 01 share-equals FLINTC.OUT expect-corpus.txt
vgate_assert 01 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/go-flint.pyar assert-01-python-01

# ---- 02: M103b workspace init, idempotent add, body/delete/ws edit, status ---
vgate_run 02 -- \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-02.txt' \
    --script-expect 'flint: status ' \
    --script-expect-tail 3 --timeout 180

vgate_assert 02 serial-contains 'flint: init ok ws=w stream=main'
vgate_assert 02 serial-contains 'flint: add files=100 new=245 modified=0 deleted=0 unchanged=0'
vgate_assert 02 serial-contains 'flint: add files=100 new=0 modified=0 deleted=0 unchanged=245'
vgate_assert 02 serial-contains 'flint: add files=100 new=0 modified=1 deleted=1 unchanged=243'
vgate_assert 02 serial-contains 'flint: status ws=w stream=main atoms=244 staged=244 add=244 modify=0 delete=0 move=0 rename=0 duplicates=0'
vgate_assert 02 share-contains FLINT/ws/w/WORKSPACE.json '"name":"w"'
vgate_assert 02 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 python-archive tools/gate/spec-support/go-flint.pyar assert-02-python-01

# ---- 03: M103c signed commit, log, verify --all, verify --file vectors -------
vgate_run 03 -- \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-03.txt' \
    --script-expect 'sig_invalid' \
    --script-expect-tail 3 --timeout 180

vgate_assert 03 serial-contains 'flint: commit ok id='
vgate_assert 03 serial-contains ' ops=244 parent=none'
vgate_assert 03 serial-contains 'flint: change '
vgate_assert 03 serial-contains ' ops=244 author=d75a9801 msg=initial corpus'
vgate_assert 03 serial-count 'sig: verified' 2
vgate_assert 03 serial-exact 'flint: verify 0199de2d-dc00-7000-8000-000000000100 sig_invalid' 1
vgate_assert 03 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 python-archive tools/gate/spec-support/go-flint.pyar assert-03-python-01

# ---- 04: M103c secret_not_found refusal on nosign-share ----------------------
vgate_run 04 -- \
    --cvc-file '$RUN_DIR/nosign-share' \
    --virtio-fs '$RUN_DIR/nosign-share' \
    --script '$RUN_DIR/script-04.txt' \
    --script-expect 'flint: refuse secret_not_found' \
    --script-expect-tail 3 --timeout 180

vgate_assert 04 serial-contains 'flint: init ok ws=w stream=main'
vgate_assert 04 serial-contains 'flint: add files=2 new=10 modified=0 deleted=0 unchanged=0'
vgate_assert 04 serial-contains 'flint: refuse secret_not_found'
vgate_assert 04 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 python-archive tools/gate/spec-support/go-flint.pyar assert-04-python-01

# ---- 05: M103d clean-share machine A base commit + fork main -> feature ------
vgate_run 05 -- \
    --cvc-file '$RUN_DIR/clean-share' \
    --virtio-fs '$RUN_DIR/clean-share' \
    --script '$RUN_DIR/script-05.txt' \
    --script-expect 'flint: fork ok stream=feature head=' \
    --script-expect-tail 3 --timeout 180

vgate_assert 05 serial-contains 'flint: init ok ws=a stream=main'
vgate_assert 05 serial-contains 'flint: add files=1 new=2 modified=0 deleted=0 unchanged=0'
vgate_assert 05 serial-contains 'flint: commit ok id='
vgate_assert 05 serial-contains 'flint: fork ok stream=feature head='
vgate_assert 05 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 python-archive tools/gate/spec-support/go-flint.pyar assert-05-python-01

# ---- 06: M103d clean-share machine B init --stream=feature, edit X, commit ---
vgate_run 06 -- \
    --cvc-file '$RUN_DIR/clean-share' \
    --virtio-fs '$RUN_DIR/clean-share' \
    --script '$RUN_DIR/script-06.txt' \
    --script-expect 'flint: commit ok id=' \
    --script-expect-tail 3 --timeout 180

vgate_assert 06 serial-contains 'flint: init ok ws=b stream=feature atoms=2 replayed=1'
vgate_assert 06 serial-contains 'flint: add files=1 new=0 modified=1 deleted=0 unchanged=1'
vgate_assert 06 serial-contains 'flint: commit ok id='
vgate_assert 06 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 python-archive tools/gate/spec-support/go-flint.pyar assert-06-python-01

# ---- 07: M103d clean-share machine A edit Y, commit, merge, re-merge, verify -
vgate_run 07 -- \
    --cvc-file '$RUN_DIR/clean-share' \
    --virtio-fs '$RUN_DIR/clean-share' \
    --script '$RUN_DIR/script-07.txt' \
    --script-expect 'flint: status ws=a' \
    --script-expect-tail 3 --timeout 180

vgate_assert 07 serial-contains 'flint: merge ok conflicts=0 ops=1 id='
vgate_assert 07 serial-contains 'flint: merge materialized files=1'
vgate_assert 07 serial-contains 'flint: merge up to date'
vgate_assert 07 serial-contains 'flint: checkout ok stream=main files=1'
vgate_assert 07 serial-count 'sig: verified' 4
vgate_assert 07 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 07 serial-absent '[EXC] parking:'
vgate_assert 07 python-archive tools/gate/spec-support/go-flint.pyar assert-07-python-01

# ---- 08: M103d conflict-share machine A base commit + fork main -> feature ---
vgate_run 08 -- \
    --cvc-file '$RUN_DIR/conflict-share' \
    --virtio-fs '$RUN_DIR/conflict-share' \
    --script '$RUN_DIR/script-08.txt' \
    --script-expect 'flint: fork ok stream=feature head=' \
    --script-expect-tail 3 --timeout 180

vgate_assert 08 serial-contains 'flint: init ok ws=a stream=main'
vgate_assert 08 serial-contains 'flint: add files=1 new=2 modified=0 deleted=0 unchanged=0'
vgate_assert 08 serial-contains 'flint: commit ok id='
vgate_assert 08 serial-contains 'flint: fork ok stream=feature head='
vgate_assert 08 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 08 serial-absent '[EXC] parking:'
vgate_assert 08 python-archive tools/gate/spec-support/go-flint.pyar assert-08-python-01

# ---- 09: M103d conflict-share machine B init --stream=feature, edit X --------
vgate_run 09 -- \
    --cvc-file '$RUN_DIR/conflict-share' \
    --virtio-fs '$RUN_DIR/conflict-share' \
    --script '$RUN_DIR/script-09.txt' \
    --script-expect 'flint: commit ok id=' \
    --script-expect-tail 3 --timeout 180

vgate_assert 09 serial-contains 'flint: init ok ws=b stream=feature atoms=2 replayed=1'
vgate_assert 09 serial-contains 'flint: add files=1 new=0 modified=1 deleted=0 unchanged=1'
vgate_assert 09 serial-contains 'flint: commit ok id='
vgate_assert 09 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 09 serial-absent '[EXC] parking:'
vgate_assert 09 python-archive tools/gate/spec-support/go-flint.pyar assert-09-python-01

# ---- 10: M103d conflict-share machine A edit X differently, merge -> conflict
vgate_run 10 -- \
    --cvc-file '$RUN_DIR/conflict-share' \
    --virtio-fs '$RUN_DIR/conflict-share' \
    --script '$RUN_DIR/script-10.txt' \
    --script-expect 'flint: merge conflicts=1' \
    --script-expect-tail 3 --timeout 180

vgate_assert 10 serial-contains 'flint: merge conflict atom=calc.X type=concurrent_modify'
vgate_assert 10 serial-contains 'flint: merge conflicts=1'
vgate_assert 10 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 10 serial-absent '[EXC] parking:'
vgate_assert 10 python-archive tools/gate/spec-support/go-flint.pyar assert-10-python-01

# ---- 11: M101a hermetic sync — ls-remote + clone land the stream ------------
vgate_run 11 -- \
    --cvc-file '$RUN_DIR/sync-share' \
    --virtio-fs '$RUN_DIR/sync-share' \
    --net '$RUN_DIR/cap11.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4749:relay --net-tcp-respond-relay 127.0.0.1:4749 \
    --script '$RUN_DIR/script-11.txt' \
    --script-expect 'flint: clone ok stream=main changes=1' \
    --script-expect-tail 3 --timeout 180

vgate_assert 11 serial-contains 'flint: remote spec_rev=4'
vgate_assert 11 serial-contains 'flint: stream main id=0199de2d-dc00-7000-8000-00000000a010 head=0199de2d-dc00-7000-8000-00000000a001'
vgate_assert 11 serial-contains 'flint: clone ok stream=main changes=1'
vgate_assert 11 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 11 serial-absent 'abababababababababababababababababababababababababababababababab'
vgate_assert 11 serial-absent '[EXC] parking:'
vgate_assert 11 python-archive tools/gate/spec-support/go-flint.pyar assert-11-python-01

# ---- 12: M101a — same share, fresh boot: verify --all + REMOTE.json pull -----
vgate_run 12 -- \
    --cvc-file '$RUN_DIR/sync-share' \
    --virtio-fs '$RUN_DIR/sync-share' \
    --net '$RUN_DIR/cap12.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4749:relay --net-tcp-respond-relay 127.0.0.1:4749 \
    --script '$RUN_DIR/script-12.txt' \
    --script-expect 'flint: pull up to date' \
    --script-expect-tail 3 --timeout 180

vgate_assert 12 serial-count 'sig: verified' 2
vgate_assert 12 serial-contains 'flint: pull up to date'
vgate_assert 12 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 12 serial-absent 'abababababababababababababababababababababababababababababababab'
vgate_assert 12 serial-absent '[EXC] parking:'

# ---- 13: M101a refusal leg — wrong flint-remote secret → auth_failed ---------
vgate_run 13 -- \
    --cvc-file '$RUN_DIR/badauth-share' \
    --virtio-fs '$RUN_DIR/badauth-share' \
    --net '$RUN_DIR/cap13.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4749:relay --net-tcp-respond-relay 127.0.0.1:4749 \
    --script '$RUN_DIR/script-13.txt' \
    --script-expect 'flint: refuse auth_failed' \
    --script-expect-tail 3 --timeout 180

vgate_assert 13 serial-contains 'flint: refuse auth_failed'
vgate_assert 13 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 13 serial-absent 'abababababababababababababababababababababababababababababababab'
vgate_assert 13 serial-absent 'cdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcd'
vgate_assert 13 serial-absent '[EXC] parking:'
vgate_assert 13 python-archive tools/gate/spec-support/go-flint.pyar assert-13-python-01

# ---- 14: M101c consumer — ls, verify-then-install, launch ------------------
vgate_run 14 -- \
    --cvc-file '$RUN_DIR/store-share' \
    --virtio-fs '$RUN_DIR/store-share' \
    --net '$RUN_DIR/cap14.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4749:relay --net-tcp-respond-relay 127.0.0.1:4749 \
    --script '$RUN_DIR/script-14.txt' \
    --script-expect 'virelai-go OK' \
    --script-expect-tail 3 --timeout 300

vgate_assert 14 serial-contains 'store: stream main no-release'
vgate_assert 14 serial-contains 'store: stream badkey sync-failed'
vgate_assert 14 serial-contains 'store: stream revkey sync-failed'
# M110b: `store ls` renders the signed catalog — every release stream's
# manifest consts plus the derived publisher fingerprint (the head
# Change's author key, labeled from TRUSTED.TXT). Two pinned publishers
# and one legacy four-const stream. M110d: the acme publisher's second
# app joins the fold — the 4-entry count is the honest one.
vgate_assert 14 serial-contains 'store: stream rel release name=GOHELLO version=1.0.0 category=demo'
vgate_assert 14 serial-contains 'store: stream rel2 release name=BOUNCE version=1.4.0 category=game'
vgate_assert 14 serial-contains 'store: stream legacy release name=LEGACY version=0.9.0 category=-'
vgate_assert 14 serial-contains 'store: stream acme release name=ACMEAPP version=1.0.0 category=app'
vgate_assert 14 serial-contains 'publisher_state=trusted summary=-'
vgate_assert 14 serial-contains 'publisher_name=sync-seed publisher_state=trusted'
vgate_assert 14 serial-contains 'publisher_name=acme publisher_state=trusted'
vgate_assert 14 serial-contains 'summary=Go Hello greets VirelaiOS'
vgate_assert 14 serial-contains 'summary=Acme'"'"'s first VirelaiOS app'
vgate_assert 14 serial-contains 'store: ls ok entries=4'
vgate_assert 14 serial-contains 'sig: verified'
vgate_assert 14 serial-contains 'store: install ok GOHELLO.ELF version=1.0.0'
vgate_assert 14 serial-contains 'virelai-go OK'
# M101e: the untrusted-publisher streams are refused by the keyring inside
# the same boot as the happy path — `store ls` tolerates them per-stream.
vgate_assert 14 serial-count 'flint: refuse key_unknown' 1
vgate_assert 14 serial-count 'flint: refuse key_revoked' 1
vgate_assert 14 serial-absent 'store: refuse'
vgate_assert 14 serial-absent 'sig_invalid'
vgate_assert 14 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 14 serial-absent 'abababababababababababababababababababababababababababababababab'
vgate_assert 14 serial-absent '[EXC] parking:'
vgate_assert 14 python-archive tools/gate/spec-support/go-flint.pyar assert-14-python-01

# ---- 15: M101e update — advance the replica, publish v2, roll back to v1 -
vgate_run 15 -- \
    --cvc-file '$RUN_DIR/store-share' \
    --virtio-fs '$RUN_DIR/store-share' \
    --net '$RUN_DIR/cap15.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4749:relay --net-tcp-respond-relay 127.0.0.1:4749 \
    --script '$RUN_DIR/script-15.txt' \
    --script-expect 'virelai-go OK' \
    --script-expect-tail 3 --timeout 300

vgate_assert 15 serial-contains 'flint: pull up to date'
vgate_assert 15 serial-count 'sig: verified' 3
vgate_assert 15 serial-contains 'store: update ok GOHELLO.ELF version=2.0.0'
vgate_assert 15 serial-contains 'virelai-go V2'
vgate_assert 15 serial-contains 'store: rollback ok GOHELLO.ELF head=0199de2d-dc00-7000-8000-00000000c001'
vgate_assert 15 serial-absent 'store: refuse'
vgate_assert 15 serial-absent 'flint: refuse'
vgate_assert 15 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 15 serial-absent 'abababababababababababababababababababababababababababababababab'
vgate_assert 15 serial-absent '[EXC] parking:'
vgate_assert 15 python-archive tools/gate/spec-support/go-flint.pyar assert-15-python-01

# ---- 16: M101e update negatives — refused update touches nothing, torn ---
# ---- publish makes update AND rollback refuse state_mismatch ------------
vgate_run 16 -- \
    --cvc-file '$RUN_DIR/store-share' \
    --virtio-fs '$RUN_DIR/store-share' \
    --net '$RUN_DIR/cap16.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4749:relay --net-tcp-respond-relay 127.0.0.1:4749 \
    --script '$RUN_DIR/script-16.txt' \
    --script-expect 'm101e: torn-state legs done' \
    --script-expect-tail 3 --timeout 300

vgate_assert 16 serial-contains 'store: refuse elf_mismatch GOHELLO.ELF'
vgate_assert 16 serial-contains 'store: refuse prev_mismatch GOHELLO.ELF'
vgate_assert 16 serial-exact 'store: refuse state_mismatch GOHELLO.ELF' 2
vgate_assert 16 serial-absent 'store: update ok'
vgate_assert 16 serial-absent 'store: rollback ok'
vgate_assert 16 serial-absent 'flint: refuse'
vgate_assert 16 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 16 serial-absent 'abababababababababababababababababababababababababababababababab'
vgate_assert 16 serial-absent '[EXC] parking:'
vgate_assert 16 python-archive tools/gate/spec-support/go-flint.pyar assert-16-python-01

# ---- 17: M101e remove + install negatives — tampered ELF/release, --------
# ---- unknown + revoked publisher keys, zero partial state ---------------
vgate_run 17 -- \
    --cvc-file '$RUN_DIR/store-share' \
    --virtio-fs '$RUN_DIR/store-share' \
    --net '$RUN_DIR/cap17.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4749:relay --net-tcp-respond-relay 127.0.0.1:4749 \
    --script '$RUN_DIR/script-17.txt' \
    --script-expect 'm101e: negatives done' \
    --script-expect-tail 3 --timeout 300

vgate_assert 17 serial-contains 'store: remove ok GOHELLO.ELF'
vgate_assert 17 serial-contains 'store: refuse elf_mismatch GOHELLO.ELF'
vgate_assert 17 serial-contains 'store: refuse release_mismatch'
vgate_assert 17 serial-count 'flint: refuse key_unknown' 1
vgate_assert 17 serial-count 'flint: refuse key_revoked' 1
vgate_assert 17 serial-count 'store: refuse sync_failed' 2
vgate_assert 17 serial-absent 'store: install ok'
vgate_assert 17 serial-absent 'store: update ok'
vgate_assert 17 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 17 serial-absent 'abababababababababababababababababababababababababababababababab'
vgate_assert 17 serial-absent '[EXC] parking:'
vgate_assert 17 python-archive tools/gate/spec-support/go-flint.pyar assert-17-python-01

# ---- 18: M110b (#2404) signed catalog — filtered listings + the ------
# ---- two-publisher detail card --------------------------------------
vgate_run 18 -- \
    --cvc-file '$RUN_DIR/store-share' \
    --virtio-fs '$RUN_DIR/store-share' \
    --net '$RUN_DIR/cap18.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4749:relay --net-tcp-respond-relay 127.0.0.1:4749 \
    --script '$RUN_DIR/script-18.txt' \
    --script-expect 'm110b: catalog ls done' \
    --script-expect-tail 3 --timeout 300

# The filtered listing renders exactly the one matching entry; the
# filtered-out release lines pin the behavior.
vgate_assert 18 serial-count 'store: ls ok entries=1' 1
vgate_assert 18 serial-count 'store: stream rel2 release name=BOUNCE version=1.4.0 category=game' 1
# `rel` filters out cleanly — whether its catalog-invalid marker prints
# here depends on which head the replica's record read back (the share
# has dropped that write once); run 19 asserts the marker deterministically
# against the tampered drop.
vgate_assert 18 serial-absent 'store: stream rel release'
vgate_assert 18 serial-absent 'store: stream legacy release'
vgate_assert 18 serial-contains 'store: stream main no-release'
vgate_assert 18 serial-count 'store: stream badkey sync-failed' 1
vgate_assert 18 serial-count 'store: stream revkey sync-failed' 1
vgate_assert 18 serial-contains 'store: name BOUNCE'
vgate_assert 18 serial-contains 'store: category game'
vgate_assert 18 serial-contains 'store: summary A bouncing ball demo'
vgate_assert 18 serial-contains 'publisher_name=acme publisher_state=trusted'
vgate_assert 18 serial-contains 'store: head 0199de2d-dc00-7000-8000-00000000c010'
vgate_assert 18 serial-contains 'store: installed no'
vgate_assert 18 serial-contains 'store: row BOUNCE.ELF | Bounce | g | dock=false'
vgate_assert 18 serial-contains 'store:   Bounce renders a ball on the desktop.'
vgate_assert 18 serial-contains 'store:   Shipped by a second publisher.'
vgate_assert 18 serial-contains 'store: info ok'
vgate_assert 18 serial-absent 'store: refuse'
vgate_assert 18 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 18 serial-absent 'abababababababababababababababababababababababababababababababab'
vgate_assert 18 serial-absent '[EXC] parking:'
vgate_assert 18 python-archive tools/gate/spec-support/go-flint.pyar assert-18-python-01

# ---- 19: M110b (#2404) — tampered-description refusal + legacy -------
# ---- four-const install ---------------------------------------------
vgate_run 19 -- \
    --cvc-file '$RUN_DIR/store-share' \
    --virtio-fs '$RUN_DIR/store-share' \
    --net '$RUN_DIR/cap19.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4749:relay --net-tcp-respond-relay 127.0.0.1:4749 \
    --script '$RUN_DIR/script-19.txt' \
    --script-expect 'm110b: catalog legs done' \
    --script-expect-tail 3 --timeout 300

# The --search leg repeats the filtered-catalog behavior: exactly one
# match, same invalid/absent markers for the rest.
vgate_assert 19 serial-count 'store: ls ok entries=1' 1
vgate_assert 19 serial-count 'store: stream rel2 release name=BOUNCE version=1.4.0 category=game' 1
vgate_assert 19 serial-absent 'store: stream rel release'
vgate_assert 19 serial-absent 'store: stream legacy release'
vgate_assert 19 serial-count 'store: stream rel catalog-invalid release_mismatch' 1
vgate_assert 19 serial-count 'store: stream badkey sync-failed' 1
vgate_assert 19 serial-count 'store: stream revkey sync-failed' 1
vgate_assert 19 serial-count 'store: refuse release_mismatch' 1
vgate_assert 19 serial-contains 'store: install ok LEGACY.ELF version=0.9.0'
vgate_assert 19 serial-contains 'virelai-go OK'
vgate_assert 19 serial-absent 'store: refuse summary_invalid'
vgate_assert 19 serial-absent 'store: refuse description_invalid'
vgate_assert 19 serial-absent 'store: refuse category_unknown'
vgate_assert 19 serial-absent 'store: refuse sync_failed'
vgate_assert 19 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 19 serial-absent 'abababababababababababababababababababababababababababababababab'
vgate_assert 19 serial-absent '[EXC] parking:'
vgate_assert 19 python-archive tools/gate/spec-support/go-flint.pyar assert-19-python-01

# ---- 20: M110d (#2406) fresh share — catalog lists the acme app, ------
# ---- install verifies + publishes it, the app runs -------------------
vgate_run 20 -- \
    --cvc-file '$RUN_DIR/tp-share' \
    --virtio-fs '$RUN_DIR/tp-share' \
    --net '$RUN_DIR/cap20.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4749:relay --net-tcp-respond-relay 127.0.0.1:4749 \
    --script '$RUN_DIR/script-20.txt' \
    --script-expect 'm110d: install done' \
    --script-expect-tail 3 --timeout 300

# The catalog fold over the fresh share: the acme entry renders with its
# signed consts + the derived acme fingerprint beside the other three
# release streams, and the remote-only negative-key streams refuse
# their clones inside the same boot.
vgate_assert 20 serial-contains 'store: stream acme release name=ACMEAPP version=1.0.0 category=app'
vgate_assert 20 serial-contains 'store: stream rel2 release name=BOUNCE version=1.4.0 category=game'
vgate_assert 20 serial-contains 'publisher_name=acme publisher_state=trusted'
vgate_assert 20 serial-contains 'summary=Acme'"'"'s first VirelaiOS app'
vgate_assert 20 serial-contains 'store: stream main no-release'
vgate_assert 20 serial-contains 'store: stream badkey sync-failed'
vgate_assert 20 serial-contains 'store: stream revkey sync-failed'
vgate_assert 20 serial-contains 'store: ls ok entries=4'
vgate_assert 20 serial-count 'flint: refuse key_unknown' 1
vgate_assert 20 serial-count 'flint: refuse key_revoked' 1
vgate_assert 20 serial-contains 'sig: verified'
vgate_assert 20 serial-contains 'store: install ok ACMEAPP.ELF version=1.0.0'
vgate_assert 20 serial-absent 'store: refuse'
vgate_assert 20 serial-absent 'sig_invalid'
vgate_assert 20 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 20 serial-absent 'abababababababababababababababababababababababababababababababab'
vgate_assert 20 serial-absent '[EXC] parking:'
vgate_assert 20 python-archive tools/gate/spec-support/go-flint.pyar assert-20-python-01

# ---- 21: M110d (#2406) install-time negatives by name + the ----------
# ---- revoked-after-publish leg --------------------------------------
vgate_run 21 -- \
    --cvc-file '$RUN_DIR/tp-share' \
    --virtio-fs '$RUN_DIR/tp-share' \
    --net '$RUN_DIR/cap21.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4749:relay --net-tcp-respond-relay 127.0.0.1:4749 \
    --script '$RUN_DIR/script-21.txt' \
    --script-expect 'm110d: negatives done' \
    --script-expect-tail 3 --timeout 300

vgate_assert 21 serial-contains 'acme-app OK'
vgate_assert 21 serial-count 'flint: refuse key_unknown' 1
vgate_assert 21 serial-count 'flint: refuse key_revoked' 2
vgate_assert 21 serial-count 'store: refuse sync_failed' 3
vgate_assert 21 serial-absent 'store: install ok'
vgate_assert 21 serial-absent 'sig_invalid'
vgate_assert 21 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 21 serial-absent 'abababababababababababababababababababababababababababababababab'
vgate_assert 21 serial-absent '[EXC] parking:'
vgate_assert 21 python-archive tools/gate/spec-support/go-flint.pyar assert-21-python-01
# ---- 22: M113d (#2420) declare + consent -------------------------------
# The seat boots (go-gostore's shape), STORE.ELF installs caprel
# unprivileged — the admin slot refuses it EACCES, so the install can
# only PROPOSE the row the manifest asked for. GOHELLO.ELF then execs at
# the ambient baseline (no row, every word ambient — the refused-consent
# posture is the default). GOSET.ELF -u0 (the monitor's admin spawn —
# the CAP_PROC_ADMIN half of the seat-or-cap gate) opens the grants
# pane: one row marker per install shows declared-vs-granted, `refuse`
# declines without a write, `grant` lands (bin, sha, words) through slot
# 89.
vgate_file script-22.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
EOF

vgate_file script2-22.txt <<'EOF'
exec GOSH.ELF -c "source /host/FLINTJ/22.SH"
EOF

vgate_file script3-22.txt <<'EOF'
exec -u0 GOSET.ELF
EOF

vgate_run 22 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-22' \
    --cvc-file '$RUN_DIR/caps-share' \
    --virtio-fs '$RUN_DIR/caps-share' \
    --net '$RUN_DIR/cap22.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4749:relay --net-tcp-respond-relay 127.0.0.1:4749 \
    --script '$RUN_DIR/script-22.txt' \
    --script2 '$RUN_DIR/script2-22.txt' \
    --script2-after 'VirelaiOS kernel has seized control.' \
    --script3 '$RUN_DIR/script3-22.txt' \
    --script3-after 'm113d: install done' \
    --input-string $'grants\nrefuse GOHELLO.ELF\ngrant GOHELLO.ELF\n' \
    --input-string-after 'goset: ready ' \
    --script-expect 'goset: grant written name=GOHELLO.ELF' --timeout 300

vgate_assert 22 serial-contains 'store: install ok GOHELLO.ELF version=1.0.0'
vgate_assert 22 serial-contains 'store: grant propose GOHELLO.ELF words=file,net'
vgate_assert 22 serial-contains 'goset: grants n='
vgate_assert 22 serial-contains 'goset: grant row name=GOHELLO.ELF declared=file,net granted=- state=pending'
vgate_assert 22 serial-contains 'goset: grant declined name=GOHELLO.ELF'
vgate_assert 22 serial-contains 'goset: grant written name=GOHELLO.ELF words=file,net'
# The pre-consent exec ran at the ambient baseline — no row, every word
# ambient, and no refused verdict anywhere in the boot.
vgate_assert 22 serial-contains 'virelai-go OK'
vgate_assert 22 serial-absent 'verdict=refused'
vgate_assert 22 serial-absent 'goset: grant refuse name=GOHELLO.ELF'
vgate_assert 22 serial-absent '[EXC] parking:'
vgate_assert 22 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 22 serial-absent 'abababababababababababababababababababababababababababababababab'
vgate_assert 22 python-archive tools/gate/spec-support/go-flint.pyar assert-22-python-01

# ---- 23: M113d (#2420) non-widening update keeps the grant -------------
# caprel v2 asks file — a subset of the consented file,net. The update
# under -u0 reads the row, re-pins its sha binding to the new image with
# the consented words verbatim (the keep — no fresh ask), and the v2
# bytes exec.
vgate_file script-23.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
EOF

vgate_file script2-23.txt <<'EOF'
exec -u0 GOSH.ELF -c "source /host/FLINTJ/23.SH"
EOF

vgate_run 23 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-23' \
    --cvc-file '$RUN_DIR/caps-share' \
    --virtio-fs '$RUN_DIR/caps-share' \
    --net '$RUN_DIR/cap23.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4749:relay --net-tcp-respond-relay 127.0.0.1:4749 \
    --script '$RUN_DIR/script-23.txt' \
    --script2 '$RUN_DIR/script2-23.txt' \
    --script2-after 'VirelaiOS kernel has seized control.' \
    --script-expect 'm113d: keep done' --timeout 300

vgate_assert 23 serial-contains 'store: update ok GOHELLO.ELF version=2.0.0'
vgate_assert 23 serial-contains 'store: grant keep GOHELLO.ELF words=file,net'
vgate_assert 23 serial-contains 'virelai-go V2'
vgate_assert 23 serial-absent 'store: grant propose'
vgate_assert 23 serial-absent 'verdict=refused'
vgate_assert 23 serial-absent '[EXC] parking:'
vgate_assert 23 serial-absent 'abababababababababababababababababababababababababababababababab'
vgate_assert 23 python-archive tools/gate/spec-support/go-flint.pyar assert-23-python-01

# ---- 24: M113d (#2420) widening update re-asks; consent re-pins --------
# caprel v3 asks file,debug,net — debug is NOT inside the consented
# file,net, so this is a distinct consent event: the update leaves the
# row bound to v2's image (the unconsented image refuses grant_stale at
# exec — the widening never silently lands), re-proposes, and the
# pane's `grant` writes the widened set bound to v3.
vgate_file script-24.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
EOF

vgate_file script2-24.txt <<'EOF'
exec -u0 GOSH.ELF -c "source /host/FLINTJ/24.SH"
EOF

vgate_file script3-24.txt <<'EOF'
exec -u0 GOSET.ELF
EOF

vgate_run 24 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-24' \
    --cvc-file '$RUN_DIR/caps-share' \
    --virtio-fs '$RUN_DIR/caps-share' \
    --net '$RUN_DIR/cap24.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4749:relay --net-tcp-respond-relay 127.0.0.1:4749 \
    --script '$RUN_DIR/script-24.txt' \
    --script2 '$RUN_DIR/script2-24.txt' \
    --script2-after 'VirelaiOS kernel has seized control.' \
    --script3 '$RUN_DIR/script3-24.txt' \
    --script3-after 'm113d: widening done' \
    --input-string $'grants\ngrant GOHELLO.ELF\n' \
    --input-string-after 'goset: ready ' \
    --script-expect 'goset: grant written name=GOHELLO.ELF' --timeout 300

vgate_assert 24 serial-contains 'store: update ok GOHELLO.ELF version=3.0.0'
vgate_assert 24 serial-contains 'store: grant propose GOHELLO.ELF words=file,debug,net'
# The unconsented v3 image is refused at exec — the widening did not
# silently ride the old consent.
vgate_assert 24 serial-contains 'verdict=refused:grant_stale'
vgate_assert 24 serial-contains 'goset: grant row name=GOHELLO.ELF declared=file,debug,net granted=file,net state=stale'
vgate_assert 24 serial-contains 'goset: grant written name=GOHELLO.ELF words=file,debug,net'
vgate_assert 24 serial-absent 'store: grant keep GOHELLO.ELF'
vgate_assert 24 serial-absent '[EXC] parking:'
vgate_assert 24 serial-absent 'abababababababababababababababababababababababababababababababab'
vgate_assert 24 python-archive tools/gate/spec-support/go-flint.pyar assert-24-python-01

# ---- 25: M113f (#2422) — ONE app through the whole chain, ONE boot --------
# caprel-v1's signed ReleaseCaps declares file,net; the pane's consent
# lands the hash-bound row through slot 89; the confined exec measures in
# (verdict=measured) and receipts audit:<word>_denied for every word the
# image touches outside the row — audit mode records, it never refuses;
# GOTOP's trust tab renders the same posture back. --input-chords types
# the consent conversation (grants pane -> grant -> two padding returns
# so the slot-89 persist has landed before `escape` hands the console
# back); the chord tail then carries ~15 s of harmless down/up padding
# (row navigation in whatever window is up) so the `t` reaches GOTOP's
# window only after the .SH has run the confined GOHELLO and opened the
# viewer — the `t` parks it on the trust tab and ONE post-consent
# render prints the markers this leg asserts. The script-expect is the
# trust-app marker itself: under the deferred `smp: secondary runs=`
# drain, the post-kill `chain done` echo in the .SH can sit in queue
# past the timeout even though every step ran (observed).
vgate_file script-25.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
EOF

vgate_file script2-25.txt <<'EOF'
exec -u0 GOSH.ELF -c "source /host/FLINTJ/M113F.SH"
EOF

vgate_run 25 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-25' \
    --cvc-file '$RUN_DIR/m113f-share' \
    --virtio-fs '$RUN_DIR/m113f-share' \
    --net '$RUN_DIR/cap25.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4749:relay --net-tcp-respond-relay 127.0.0.1:4749 \
    --script '$RUN_DIR/script-25.txt' \
    --script2 '$RUN_DIR/script2-25.txt' \
    --script2-after 'VirelaiOS kernel has seized control.' \
    --input-chords 'g,r,a,n,t,s,return,g,r,a,n,t,space,G,O,H,E,L,L,O,.,E,L,F,return,return,return,escape,down,up,down,up,down,up,down,up,down,up,down,up,down,up,down,up,down,up,down,up,down,up,down,up,down,up,down,up,down,up,down,up,down,up,down,up,down,up,down,up,down,up,down,up,down,up,down,up,down,up,down,up,down,up,down,up,down,up,down,up,down,up,down,up,down,up,down,up,t' \
    --input-chords-after 'goset: ready ' \
    --input --input-string 't' --input-string-after 'top: ready' \
    --script-expect 'top: trust app name=GOHELLO.ELF' --timeout 300

# declared: the signed ReleaseCaps survived verify + publish, and the ask
# is surfaced — nothing consented yet.
vgate_assert 25 serial-contains 'store: install ok GOHELLO.ELF version=1.0.0'
vgate_assert 25 serial-contains 'store: grant propose GOHELLO.ELF words=file,net'
vgate_assert 25 serial-contains 'm113f: declared'
# consent: the grants pane landed the hash-bound row through slot 89.
vgate_assert 25 serial-contains 'goset: grants n='
vgate_assert 25 serial-contains 'goset: grant written name=GOHELLO.ELF words=file,net'
# measured exec + the denied word receipted in audit — and the call still
# landed (audit records, never refuses: 'virelai-go OK' printed).
vgate_assert 25 serial-contains 'verdict=measured name=GOHELLO.ELF'
vgate_assert 25 serial-contains 'audit:debug_denied name=GOHELLO.ELF word=debug'
vgate_assert 25 serial-contains 'virelai-go OK'
# viewer: GOTOP renders the confined posture of the same app.
vgate_assert 25 serial-contains 'top: tab=trust'
vgate_assert 25 serial-contains 'top: trust app name=GOHELLO.ELF'
vgate_assert 25 serial-absent 'verdict=refused'
vgate_assert 25 serial-absent '[EXC] parking:'
vgate_assert 25 serial-absent 'abababababababababababababababababababababababababababababababab'
# The share's own record + the rendered-vs-kernel cross-proof: the row
# the consent wrote is hash-bound to the installed bytes with exactly
# the declared words; GOTOP's rendered denied set names every word the
# kernel receipted a denial for on the same boot; the rendered sha pin
# and publisher come from the share's own stream replica, not constants.
vgate_assert 25 python-archive tools/gate/spec-support/go-flint.pyar assert-25-python-01

# ---- 26-27: M138c (#2777) — blame, log --graph, tags -----------------------
# A self-contained fork+merge history on its own share: base on main,
# feature fork (X:=10), main edit (Y:=20), merge back. Run 26 builds the
# DAG and exercises the new verbs end to end; run 27 re-boots the SAME
# share so `tag -l` proves TAGS.jsonl persisted and the history verbs
# re-render over the store bytes alone.
vgate_file script-26.txt <<'EOF'
exec GOSH.ELF -c "source /host/FLINTJ/26.SH"
EOF

vgate_file script-27.txt <<'EOF'
exec GOSH.ELF -c "source /host/FLINTJ/27.SH"
EOF

vgate_file script-30.txt <<'EOF'
exec GOSH.ELF -c "source /host/FLINTJ/30.SH"
EOF

vgate_file script-31.txt <<'EOF'
exec GOSH.ELF -c "source /host/FLINTJ/31.SH"
EOF

vgate_file script-33.txt <<'EOF'
exec GOSH.ELF -c "source /host/FLINTJ/33.SH"
EOF

vgate_file script-34.txt <<'EOF'
exec GOSH.ELF -c "source /host/FLINTJ/34.SH"
EOF

vgate_file script-35.txt <<'EOF'
exec GOSH.ELF -c "source /host/FLINTJ/35.SH"
EOF

vgate_run 26 -- \
    --cvc-file '$RUN_DIR/hist-share' \
    --virtio-fs '$RUN_DIR/hist-share' \
    --script '$RUN_DIR/script-26.txt' \
    --script-expect 'M138C-1-DONE' --script-expect-tail 3 --timeout 240

vgate_assert 26 serial-contains 'flint: commit ok id='
vgate_assert 26 serial-contains 'flint: fork ok stream=feature head='
vgate_assert 26 serial-contains 'flint: merge ok conflicts=0'
# tag: create prints ok, list resolves the stream name.
vgate_assert 26 serial-contains 'flint: tag ok v1 '
vgate_assert 26 serial-contains 'flint: tag v1 '
vgate_assert 26 serial-contains ' main'
vgate_assert 26 serial-contains 'flint: tags 1'
# graph: the merge node opens the feature lane (`|\`), the fold lands on
# base (`|/`), and the tagged head annotates.
vgate_assert 26 serial-contains 'flint: graph * '
vgate_assert 26 serial-contains 'flint: graph |\'
vgate_assert 26 serial-contains 'flint: graph |/'
vgate_assert 26 serial-contains '(tag: v1)'
vgate_assert 26 serial-contains 'flint: graph *'
# blame: per-line `flint: blame <id> <author8> <text>` — the merge change
# touched atom X and the main commit touched atom Y.
vgate_assert 26 serial-contains 'flint: blame '
vgate_assert 26 serial-contains ' d75a9801 func X() int {'
vgate_assert 26 serial-contains ' d75a9801 func Y() int {'
vgate_assert 26 serial-contains 'flint: blame - - package calc'
vgate_assert 26 serial-absent 'flint: refuse'
vgate_assert 26 serial-absent '[EXC] parking:'
vgate_assert 26 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'

vgate_run 27 -- \
    --cvc-file '$RUN_DIR/hist-share' \
    --virtio-fs '$RUN_DIR/hist-share' \
    --script '$RUN_DIR/script-27.txt' \
    --script-expect 'M138C-2-DONE' --script-expect-tail 3 --timeout 240

# The reboot leg: v1 survived the restart on the same share, graph and
# blame re-render identically, and -d removes it for real.
vgate_assert 27 serial-contains 'flint: tag v1 '
vgate_assert 27 serial-contains 'flint: tags 1'
vgate_assert 27 serial-contains 'flint: graph |\'
vgate_assert 27 serial-contains 'flint: graph |/'
vgate_assert 27 serial-contains ' d75a9801 func X() int {'
vgate_assert 27 serial-contains 'flint: tag rm v1'
vgate_assert 27 serial-contains 'flint: tags 0'
vgate_assert 27 serial-absent 'flint: refuse'
vgate_assert 27 serial-absent '[EXC] parking:'
vgate_assert 27 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 27 python-archive tools/gate/spec-support/go-flint.pyar assert-27-python-01

# ---- 28: M214a/b (#3918/#3919) — FLINTD.ELF serves read + write to a host ----
# The daemon runs on the guest's slot-80 listener (port 4748) over a private
# share; the host probe rides the runner's --net-tcp-connect-stream path and
# speaks FLINT-SYNC/1: hello/list/heads/open/read, 256/1024 pagination,
# coalesced and >1460-byte fragmented requests, a ~100 KiB reply, client-side
# Ed25519 verification of every served raw Change line, named refusals, real
# create/append with stale_head/sig_invalid/message_invalid negatives and
# single-batch atomicity, upstream rev-4 blob_put/blob_get/put_manifest/
# get_manifest success plus refusal envelopes, full-suffix head recovery after a simulated crash,
# torn-log refusal, and the 4 MiB store-file bound. This share configures no
# auth; run 29 drives the authenticated/author-gated half. The received raw
# JSONL is byte-compared with the host-seeded log.
vgate_file script-28.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec FLINTD.ELF --store=/host/FLINT --port=4748
EOF

vgate_setup_python_archive tools/gate/spec-support/go-flint.pyar setup-02

vgate_run 28 -- \
    --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 \
    --cvc-file '$RUN_DIR/flintd-share' \
    --virtio-fs '$RUN_DIR/flintd-share' \
    --net-tcp-connect 10.0.0.1:4748 \
    --net-tcp-connect-stream 'tools/flint/flintd-probe.py' \
    --net-tcp-connect-stream-arg '--store=$RUN_DIR/flintd-share/FLINT' \
    --net-tcp-connect-stream-arg '--seed=$RUN_DIR/flintd-seed.jsonl' \
    --net-tcp-connect-stream-arg '--seed-file=$RUN_DIR/flintd-seed.hex' \
    --net-tcp-connect-stream-arg '--stream-id=0199de2d-dc00-7000-8000-00000000a010' \
    --net-tcp-connect-stream-arg '--stream-name=seed' \
    --net-tcp-connect-stream-arg '--torn-stream=0199de2d-dc00-7000-8000-00000000b010' \
    --net-tcp-connect-stream-arg '--big-stream=0199de2d-dc00-7000-8000-00000000c010' \
    --net-tcp-connect-stream-arg '--transcript=$RUN_DIR/flintd-transcript.txt' \
    --net-tcp-connect-stream-arg '--received=$RUN_DIR/flintd-received.jsonl' \
    --net-tcp-connect-stream-arg '--wire-received=$RUN_DIR/flintd-wire.jsonl' \
    --net-tcp-connect-after 'flintd: listening port=4748' \
    --script '$RUN_DIR/script-28.txt' \
    --script-expect 'flintd: session close' --script-expect-tail 0 --timeout 300

vgate_assert 28 serial-contains 'flintd: starting store=/host/FLINT port=4748'
vgate_assert 28 serial-contains 'flintd: listening port=4748'
vgate_assert 28 serial-contains 'flintd: accepted'
vgate_assert 28 serial-contains 'flintd: request seq=1 op=hello'
vgate_assert 28 serial-contains 'flintd: reply seq=1 ok'
vgate_assert 28 serial-contains 'flintd: refuse seq='
vgate_assert 28 serial-contains ' name=proto_version'
vgate_assert 28 serial-contains ' name=change_missing'
vgate_assert 28 serial-contains ' name=stream_missing'
vgate_assert 28 serial-contains ' name=stream_torn'
vgate_assert 28 serial-contains ' name=store_too_large'
vgate_assert 28 serial-contains ' name=stream_exists'
vgate_assert 28 serial-contains ' name=stale_head'
vgate_assert 28 serial-contains ' name=sig_invalid'
vgate_assert 28 serial-contains ' name=message_invalid'
vgate_assert 28 serial-contains 'flintd: session close'
vgate_assert 28 serial-absent '[EXC] parking:'
vgate_assert 28 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 28 output-contains 'NET-TCP-STREAM: ENABLED'
vgate_assert 28 output-contains 'FLINTD-PROBE: ok hello proto=FLINT-SYNC/1 server=flintd spec_rev=1'
vgate_assert 28 output-contains 'FLINTD-PROBE: ok list streams=3'
vgate_assert 28 output-contains 'FLINTD-PROBE: ok open name=seed head='
vgate_assert 28 output-contains 'FLINTD-PROBE: ok heads matches open'
vgate_assert 28 output-contains 'FLINTD-PROBE: ok read default changes=256 more=true'
vgate_assert 28 output-contains 'FLINTD-PROBE: ok read paged raw=300 verified=300'
vgate_assert 28 output-contains 'FLINTD-PROBE: ok coalesced two requests one write'
vgate_assert 28 output-contains 'FLINTD-PROBE: ok fragmented request bytes='
vgate_assert 28 output-contains 'FLINTD-PROBE: ok unknown op refused usage detail=unknown op'
vgate_assert 28 output-contains 'FLINTD-PROBE: ok recovered contiguous suffix and record head='
vgate_assert 28 output-contains 'FLINTD-PROBE: ok create/append stale_head sig_invalid message_invalid atomic batch'
vgate_assert 28 output-contains 'FLINTD-PROBE: ok blob_put/blob_get exact bytes idempotent'
vgate_assert 28 output-contains 'FLINTD-PROBE: ok blob_malformed and blob_missing named'
vgate_assert 28 output-contains 'FLINTD-PROBE: ok put_manifest/get_manifest raw line cursor stored=1/0'
vgate_assert 28 output-contains 'FLINTD-PROBE: ok manifest conflict sig_invalid manifest_torn change_missing named'
vgate_assert 28 output-contains 'FLINTD-PROBE: ok auth not enabled refuses usage'
vgate_assert 28 output-contains 'FLINTD-PROBE: ok 4 MiB store file bound refused store_too_large'
vgate_assert 28 output-contains 'FLINTD-PROBE: ok torn history refused stream_torn'
vgate_assert 28 output-contains 'FLINTD-PROBE: ok session alive after refusals'
vgate_assert 28 output-contains 'FLINTD-PROBE: PASS read/framing/recovery legs'
vgate_assert 28 output-contains 'NET-TCP-STREAM: probe exited status=0'
# The daemon's read reply, unescaped by the host client, is the seeded log.
vgate_assert 28 capture-equals flintd-received.jsonl flintd-seed.jsonl
vgate_assert 28 python-archive tools/gate/spec-support/go-flint.pyar assert-28-python-01

# ---- 29: M214b (#3919) — FLINTD.ELF authenticates a real write session ----
# The daemon runs with --auth-key and --allow-author (both outside the store
# root). A successful nonce hello is followed by auth_required on protected
# verbs, the HMAC challenge admits the session, a real create/append lands and
# reads back byte-identically, a second author refuses author_not_allowed, a
# stale expected head refuses stale_head, and a fresh hello plus a wrong HMAC
# refuses auth_failed and closes the session. No key or workspace state is
# written under the store.
vgate_file script-29.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec FLINTD.ELF --store=/host/FLINT --port=4748 --auth-key=/host/flint-auth.key --allow-author=/host/flint-authors.txt
EOF

vgate_setup_python_archive tools/gate/spec-support/go-flint.pyar setup-03

vgate_run 29 -- \
    --net '$RUN_DIR/cap-auth.bin' --net-arp-respond 10.0.0.2 \
    --cvc-file '$RUN_DIR/flintd-auth-share' \
    --virtio-fs '$RUN_DIR/flintd-auth-share' \
    --net-tcp-connect 10.0.0.1:4748 \
    --net-tcp-connect-stream 'tools/flint/flintd-probe.py' \
    --net-tcp-connect-stream-arg '--mode=auth' \
    --net-tcp-connect-stream-arg '--store=$RUN_DIR/flintd-auth-share/FLINT' \
    --net-tcp-connect-stream-arg '--seed-file=$RUN_DIR/flintd-auth-seed.hex' \
    --net-tcp-connect-stream-arg '--auth-key=abababababababababababababababababababababababababababababababab' \
    --net-tcp-connect-stream-arg '--stream-id=0199de2d-dc00-7000-8000-00000000f010' \
    --net-tcp-connect-stream-arg '--transcript=$RUN_DIR/flintd-auth-transcript.txt' \
    --net-tcp-connect-after 'flintd: listening port=4748' \
    --script '$RUN_DIR/script-29.txt' \
    --script-expect 'flintd: session close' --script-expect-tail 0 --timeout 300

vgate_assert 29 serial-contains 'flintd: starting store=/host/FLINT port=4748'
vgate_assert 29 serial-contains 'flintd: listening port=4748'
vgate_assert 29 serial-contains 'flintd: accepted'
vgate_assert 29 serial-contains ' name=auth_required'
vgate_assert 29 serial-contains ' name=auth_failed'
vgate_assert 29 serial-contains ' name=author_not_allowed'
vgate_assert 29 serial-contains ' name=stale_head'
vgate_assert 29 serial-contains ' name=stream_exists'
vgate_assert 29 serial-contains 'flintd: session close'
vgate_assert 29 serial-absent '[EXC] parking:'
vgate_assert 29 output-contains 'NET-TCP-STREAM: ENABLED'
vgate_assert 29 output-contains 'FLINTD-PROBE: ok hello challenge nonce=16 bytes spec_rev=1'
vgate_assert 29 output-contains 'FLINTD-PROBE: ok protected verb refused auth_required'
vgate_assert 29 output-contains 'FLINTD-PROBE: ok authenticated'
vgate_assert 29 output-contains 'FLINTD-PROBE: ok author_not_allowed left the log unchanged'
vgate_assert 29 output-contains 'FLINTD-PROBE: ok authenticated raw lines verified=2'
vgate_assert 29 output-contains 'FLINTD-PROBE: ok auth_failed closed the session'
vgate_assert 29 output-contains 'FLINTD-PROBE: PASS auth/author/write gates'
vgate_assert 29 output-contains 'NET-TCP-STREAM: probe exited status=0'
vgate_assert 29 python-archive tools/gate/spec-support/go-flint.pyar assert-29-python-01

# ---- 30: M215a checkout on a pre-content-store stream refuses body_missing --
vgate_run 30 -- \
    --cvc-file '$RUN_DIR/noblob-share' \
    --virtio-fs '$RUN_DIR/noblob-share' \
    --script '$RUN_DIR/script-30.txt' \
    --script-expect 'flint: refuse body_missing' \
    --script-expect-tail 3 --timeout 180

vgate_assert 30 serial-contains 'flint: refuse body_missing m.go m.F'
vgate_assert 30 serial-absent 'flint: checkout ok'
vgate_assert 30 serial-absent '[EXC] parking:'
vgate_assert 30 python-archive tools/gate/spec-support/go-flint.pyar assert-30-python-01

# ---- 31: M215b explicit rename/mv verbs and checkout round-trip ------------
vgate_run 31 -- \
    --cvc-file '$RUN_DIR/rename-share' \
    --virtio-fs '$RUN_DIR/rename-share' \
    --script '$RUN_DIR/script-31.txt' \
    --script-expect 'M215B-DONE' \
    --script-expect-tail 3 --timeout 180

vgate_assert 31 serial-contains 'flint: rename ok calc.X calc.Z'
vgate_assert 31 serial-contains 'staged=1 add=0 modify=0 delete=0 move=0 rename=1'
vgate_assert 31 serial-contains 'flint: diff rename calc.go calc.Z'
vgate_assert 31 serial-contains 'flint: mv ok calc.Y util.go'
vgate_assert 31 serial-contains 'staged=1 add=0 modify=0 delete=0 move=1 rename=0'
vgate_assert 31 serial-contains 'flint: change-op rename calc.go calc.Z'
vgate_assert 31 serial-contains 'flint: change-op move util.go calc.Y'
vgate_assert 31 serial-contains 'flint: checkout ok stream=main files=2'
vgate_assert 31 serial-absent '[EXC] parking:'
vgate_assert 31 python-archive tools/gate/spec-support/go-flint.pyar assert-31-python-01

# ---- 32: M218a rev-3 upstream peer degrades content transfer visibly ------
vgate_run 32 -- \
    --cvc-file '$RUN_DIR/specrev-share' \
    --virtio-fs '$RUN_DIR/specrev-share' \
    --net '$RUN_DIR/cap32.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4753:relay --net-tcp-respond-relay 127.0.0.1:4753 \
    --script '$RUN_DIR/script-32.txt' \
    --script-expect 'flint: push ok stream=main changes=1' \
    --script-expect-tail 3 --timeout 180

vgate_assert 32 serial-contains 'flint: remote spec_rev=3 content=none degraded=history-only unknown-op=blob_read'
vgate_assert 32 serial-contains 'flint: push ok stream=main changes=1'
vgate_assert 32 serial-absent '[EXC] parking:'
vgate_assert 32 python-archive tools/gate/spec-support/go-flint.pyar assert-32-python-01

# ---- 33: M218b complete mixed-tree inventory commits and checks out bytes --
vgate_run 33 -- \
    --cvc-file '$RUN_DIR/mixed-share' \
    --virtio-fs '$RUN_DIR/mixed-share' \
    --script '$RUN_DIR/script-33.txt' \
    --script-expect 'MIXED-BASE-DONE' \
    --script-expect-tail 3 --timeout 180

vgate_assert 33 serial-contains 'flint: commit ok id='
vgate_assert 33 serial-contains 'flint: checkout ok stream=main files=5'
vgate_assert 33 serial-absent '[EXC] parking:'
vgate_assert 33 python-archive tools/gate/spec-support/go-flint.pyar assert-33-python-01

# ---- 34: M218b deletion plus comment-only edit is an empty-Ops content commit
vgate_run 34 -- \
    --cvc-file '$RUN_DIR/mixed-share' \
    --virtio-fs '$RUN_DIR/mixed-share' \
    --script '$RUN_DIR/script-34.txt' \
    --script-expect 'MIXED-CONTENT-DONE' \
    --script-expect-tail 3 --timeout 180

vgate_assert 34 serial-contains 'flint: add files=2 new=0 modified=0 deleted=0 unchanged=2'
vgate_assert 34 serial-contains ' ops=0 parent='
vgate_assert 34 serial-contains 'flint: checkout ok stream=main files=4'
vgate_assert 34 serial-absent '[EXC] parking:'
vgate_assert 34 python-archive tools/gate/spec-support/go-flint.pyar assert-34-python-01

# ---- 35: M218b corrupt content fails before checkout writes -----------------
vgate_run 35 -- \
    --cvc-file '$RUN_DIR/mixed-share' \
    --virtio-fs '$RUN_DIR/mixed-share' \
    --script '$RUN_DIR/script-35.txt' \
    --script-expect 'flint: refuse blob_malformed asset.bin' \
    --script-expect-tail 3 --timeout 180

vgate_assert 35 serial-contains 'flint: refuse blob_malformed asset.bin'
vgate_assert 35 serial-absent 'flint: checkout ok'
vgate_assert 35 serial-absent '[EXC] parking:'
vgate_assert 35 python-archive tools/gate/spec-support/go-flint.pyar assert-35-python-01

# ---- 36: M218c upstream rev-4 content wire reaches the real oracle --------
# The same content-bearing replica created in run 32 pushes to the pinned
# upstream SPECREV=4 flintd on empty-store lane 4754. The rev-4 blob/manifest lane lands;
# the private M215 Atom lane still refuses as unknown upstream, so the serial
# must say the degradation is legacy-atom-only rather than history-only.
vgate_run 36 -- \
    --cvc-file '$RUN_DIR/specrev-share' \
    --virtio-fs '$RUN_DIR/specrev-share' \
    --net '$RUN_DIR/cap36.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4754:relay --net-tcp-respond-relay 127.0.0.1:4754 \
    --script '$RUN_DIR/script-36.txt' \
    --script-expect 'flint: push ok stream=main changes=1' \
    --script-expect-tail 3 --timeout 180

vgate_assert 36 serial-contains 'flint: remote spec_rev=4 content=upstream-manifest degraded=legacy-atom-only unknown-op=blob_read'
vgate_assert 36 serial-contains 'flint: push ok stream=main changes=1'
vgate_assert 36 serial-absent '[EXC] parking:'
vgate_assert 36 python-archive tools/gate/spec-support/go-flint.pyar assert-36-python-01

# ---- 37: M218d publish the complete mixed acceptance tree upstream ----
vgate_run 37 -- \
    --cvc-file '$RUN_DIR/accept-share' \
    --virtio-fs '$RUN_DIR/accept-share' \
    --net '$RUN_DIR/cap37.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4755:relay --net-tcp-respond-relay 127.0.0.1:4755 \
    --script '$RUN_DIR/script-37.txt' \
    --script-expect 'ACCEPT-BASE-PUSH-DONE' \
    --script-expect-tail 3 --timeout 420

vgate_assert 37 serial-contains 'flint: commit ok id='
vgate_assert 37 serial-contains 'flint: remote spec_rev=4 content=upstream-manifest degraded=legacy-atom-only unknown-op=blob_read'
vgate_assert 37 serial-contains 'flint: push ok stream=main changes=1'
vgate_assert 37 serial-absent '[EXC] parking:'
vgate_assert 37 python-archive tools/gate/spec-support/go-flint.pyar assert-37-python-01

# ---- 38: M218d clone that upstream revision and byte-compare checkout ----
vgate_run 38 -- \
    --cvc-file '$RUN_DIR/accept-clone-share' \
    --virtio-fs '$RUN_DIR/accept-clone-share' \
    --net '$RUN_DIR/cap38.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4755:relay --net-tcp-respond-relay 127.0.0.1:4755 \
    --script '$RUN_DIR/script-38.txt' \
    --script-expect 'ACCEPT-BASE-CLONE-DONE' \
    --script-expect-tail 3 --timeout 420

vgate_assert 38 serial-contains 'flint: clone ok stream=main changes=1'
vgate_assert 38 serial-contains 'flint: checkout ok stream=main files=6'
vgate_assert 38 serial-absent '[EXC] parking:'
vgate_assert 38 python-archive tools/gate/spec-support/go-flint.pyar assert-38-python-01

# ---- 39: M218d publish a content-only second revision upstream ----
vgate_run 39 -- \
    --cvc-file '$RUN_DIR/accept-share' \
    --virtio-fs '$RUN_DIR/accept-share' \
    --net '$RUN_DIR/cap39.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4755:relay --net-tcp-respond-relay 127.0.0.1:4755 \
    --script '$RUN_DIR/script-39.txt' \
    --script-expect 'ACCEPT-REV2-PUSH-DONE' \
    --script-expect-tail 3 --timeout 420

vgate_assert 39 serial-contains ' ops=0 parent='
vgate_assert 39 serial-contains 'flint: remote spec_rev=4 content=upstream-manifest degraded=legacy-atom-only unknown-op=blob_read'
vgate_assert 39 serial-contains 'flint: push ok stream=main changes=1'
vgate_assert 39 serial-absent '[EXC] parking:'
vgate_assert 39 python-archive tools/gate/spec-support/go-flint.pyar assert-39-python-01

# ---- 40: M218d pull the second revision and byte-compare checkout ----
vgate_run 40 -- \
    --cvc-file '$RUN_DIR/accept-clone-share' \
    --virtio-fs '$RUN_DIR/accept-clone-share' \
    --net '$RUN_DIR/cap40.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4755:relay --net-tcp-respond-relay 127.0.0.1:4755 \
    --script '$RUN_DIR/script-40.txt' \
    --script-expect 'ACCEPT-PULL-DONE' \
    --script-expect-tail 3 --timeout 420

vgate_assert 40 serial-contains 'flint: pull ok stream=main changes=1'
vgate_assert 40 serial-contains 'flint: checkout ok stream=main files=6'
vgate_assert 40 serial-absent '[EXC] parking:'
vgate_assert 40 python-archive tools/gate/spec-support/go-flint.pyar assert-40-python-01

# ---- 41: M218d the pulled guest store serves the same revision to a host probe
vgate_run 41 -- \
    --net '$RUN_DIR/cap41.bin' --net-arp-respond 10.0.0.2 \
    --cvc-file '$RUN_DIR/accept-clone-share' \
    --virtio-fs '$RUN_DIR/accept-clone-share' \
    --net-tcp-connect 10.0.0.1:4748 \
    --net-tcp-connect-stream '$RUN_DIR/accept-probe.py' \
    --net-tcp-connect-stream-arg '--meta=$RUN_DIR/acceptance-meta.json' \
    --net-tcp-connect-after 'flintd: listening port=4748' \
    --script '$RUN_DIR/script-41.txt' \
    --script-expect 'flintd: session close' --script-expect-tail 0 --timeout 420

vgate_assert 41 serial-contains 'flintd: listening port=4748'
vgate_assert 41 serial-contains ' op=blob_get'
vgate_assert 41 serial-contains 'flintd: session close'
vgate_assert 41 serial-absent '[EXC] parking:'
vgate_assert 41 output-contains 'ACCEPT-PROBE: ok hello server=flintd'
vgate_assert 41 output-contains 'ACCEPT-PROBE: ok revision head='
vgate_assert 41 output-contains 'changes=2 manifests=2'
vgate_assert 41 output-contains 'ACCEPT-PROBE: ok blobs=6 largest_blob_bytes=1800000 largest_hex_bytes=3600000'
vgate_assert 41 output-contains 'ACCEPT-PROBE: PASS cross-implementation serve'
vgate_assert 41 output-contains 'NET-TCP-STREAM: probe exited status=0'
vgate_assert 41 python-archive tools/gate/spec-support/go-flint.pyar assert-41-python-01

# ---- 42: M218d a missing pulled blob refuses before checkout writes ----
vgate_run 42 -- \
    --cvc-file '$RUN_DIR/accept-missing-share' \
    --virtio-fs '$RUN_DIR/accept-missing-share' \
    --script '$RUN_DIR/script-42.txt' \
    --script-expect 'flint: refuse blob_missing README.md' \
    --script-expect-tail 3 --timeout 180

vgate_assert 42 serial-contains 'flint: refuse blob_missing README.md'
vgate_assert 42 serial-absent 'flint: checkout ok'
vgate_assert 42 serial-absent '[EXC] parking:'
vgate_assert 42 python-archive tools/gate/spec-support/go-flint.pyar assert-42-python-01

# ---- 43: M218d a corrupt pulled blob refuses before checkout writes ----
vgate_run 43 -- \
    --cvc-file '$RUN_DIR/accept-corrupt-share' \
    --virtio-fs '$RUN_DIR/accept-corrupt-share' \
    --script '$RUN_DIR/script-43.txt' \
    --script-expect 'flint: refuse blob_malformed README.md' \
    --script-expect-tail 3 --timeout 180

vgate_assert 43 serial-contains 'flint: refuse blob_malformed README.md'
vgate_assert 43 serial-absent 'flint: checkout ok'
vgate_assert 43 serial-absent '[EXC] parking:'
vgate_assert 43 python-archive tools/gate/spec-support/go-flint.pyar assert-43-python-01
