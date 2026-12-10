# go-flint.spec -- class-B gate for FLINT and STORE: parser corpus, signed store, fork/merge, sync, install/update/rollback, catalogs, publishers, capabilities and history.
# Most runs deliberately carry /host state across boots; this spec is not vgate_repeat-safe.
# Sync uses dedicated listener lanes (4749 upstream, 4753 rev-3 oracle) because sibling gates once killed each other's flintd on a shared port.
# port_guard may reap only an orphaned port holder and must refuse a live one; never restore a sweep-kill.
# Release-sized Changes are staged into local replicas verbatim rather than cloned over the relay: multi-segment traffic crosses the guest's ~1460-byte TCP boundaries and deadlocks or corrupts the pump.
# Small wire verbs and all cryptographic verification still run for real; only transport of the signed release bytes uses the staged-bytes seam.
# STORE speaks only small hello/auth/list/head wire verbs itself; pull/verify are direct FLINT execs because nesting another GOSH capture puts too many Go runtimes on the task pool.
# Socket-heavy catalog/install legs are split across boots for the same task-pool/reclamation race; immediate follow-on execs have observed intermittent `not found` and stream-missing failures.
# Runs 22-25 use wm=none so every EL0 slot remains available to the Go legs; GOSET consent requires the monitor/admin `-u0` path where noted.
# TRUSTED.TXT keyrings are negative controls: unknown or revoked publishers fail verification/materialization, while already installed bytes are not retroactively removed.
# The upstream oracle is pinned at rev=492ec039/SPECREV=4; runs also pin transitional spec_rev=1 and rev-3 history-only degradation.
# Sync runs need the sibling ../flint-server checkout (or FLINT_SERVER_DIR); it is proprietary source-available, not GPL-family.
# exec-order is assert-proven: each run ends on the last program output in its chain, not a standalone script echo.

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
