# live-flint-loop.spec -- M107d (issue #2321) class-B: the versioned dev
# loop on VZ. Run 01: init -> add -> commit -> in-guest edit -> re-add.
# Run 02: `flint status` + the M107d `flint diff` review, second commit.
# Run 03: push to an EMPTY flintd store (create + one Change per append
# under maxBatchBytes) then a REMOTE.json-bound bare push; host asserts
# byte-compare the pushed log and run `flint verify --all`.
#
# Three boots because the sequential-exec reclamation race drops execs
# past ~6 (`gosh: FLINT.ELF: not found`, observed on exec 7 here);
# echo/cat are builtins and the one `sleep 1` is go-flint's
# socket-session spacing. NOT vgate_repeat-safe (share state carries).
#
# flintd lane: 127.0.0.1:4751 — its own lane since #3909. It used to share
# 4748 with live-dev-loop and live-godiff-loop, whose setup hooks killed the
# incumbent listener; the shared contract in tools/lib/port_guard.py now
# reaps only orphans and refuses a live holder by name.
#
# HOST PREREQ: bash tools/go/build-flint.sh + build-gosh.sh; sibling
# ../flint-server + ../flint-client checkouts (FLINT_SERVER_DIR /
# FLINT_CLIENT_DIR overrides) zig-built by the hook — drawmeanelephant
# repos under the VirelaiOS license, not GPL-family.
# exec-order: assert-proven -- run 01 ends on `new=1 modified=1`, run 02
# on the LOOP-COMMITTED echo, run 03 on `flint: push up to date`.

vgate_name live-flint-loop "issue #2321 M107d: init->edit->add->diff->commit->push round-trip; host flint verify + byte-compare"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script-01.txt <<'EOF'
exec GOSH.ELF -c "source /host/FLINTJ/01.SH"
EOF

vgate_file script-02.txt <<'EOF'
exec GOSH.ELF -c "source /host/FLINTJ/02.SH"
EOF

vgate_file script-03.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOSH.ELF -c "source /host/FLINTJ/03.SH"
EOF

vgate_setup_python_archive tools/gate/spec-support/live-flint-loop.pyar setup-01

# ---- 01: init, base commit, in-guest edit, re-add -------------------------
vgate_run 01 -- \
    --cvc-file '$RUN_DIR/loop-share' \
    --virtio-fs '$RUN_DIR/loop-share' \
    --script '$RUN_DIR/script-01.txt' \
    --script-expect 'flint: add files=1 new=1 modified=1 deleted=0 unchanged=1' \
    --script-expect-tail 3 --timeout 180

vgate_assert 01 serial-contains 'flint: init ok ws=loop stream=main'
vgate_assert 01 serial-contains 'flint: add files=1 new=2 modified=0 deleted=0 unchanged=0'
vgate_assert 01 serial-contains 'flint: commit ok id='
vgate_assert 01 serial-contains ' ops=2 parent=none'
vgate_assert 01 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 01 serial-absent '[EXC] parking:'

# ---- 02: review staged set with status+diff, land the edit commit --------
vgate_run 02 -- \
    --cvc-file '$RUN_DIR/loop-share' \
    --virtio-fs '$RUN_DIR/loop-share' \
    --script '$RUN_DIR/script-02.txt' \
    --script-expect 'LOOP-COMMITTED' \
    --script-expect-tail 3 --timeout 180

vgate_assert 02 serial-contains 'flint: status ws=loop stream=main atoms=3 staged=2 add=1 modify=1 delete=0 move=0 rename=0 duplicates=0'
vgate_assert 02 serial-contains 'flint: diff ws=loop stream=main files=1 staged=2 add=1 modify=1 delete=0 move=0 rename=0'
vgate_assert 02 serial-contains 'flint: diff modify prog.go loop.Answer'
vgate_assert 02 serial-contains 'flint: diff add prog.go loop.Sub'
vgate_assert 02 serial-contains 'flint: commit ok id='
vgate_assert 02 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 02 serial-absent '[EXC] parking:'

# ---- 03: push creates the remote stream, bare push binds REMOTE.json -----
vgate_run 03 -- \
    --cvc-file '$RUN_DIR/loop-share' \
    --virtio-fs '$RUN_DIR/loop-share' \
    --net '$RUN_DIR/cap03.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4751:relay --net-tcp-respond-relay 127.0.0.1:4751 \
    --script '$RUN_DIR/script-03.txt' \
    --script-expect 'flint: push up to date' \
    --script-expect-tail 3 --timeout 180

vgate_assert 03 serial-contains 'flint: push ok stream=main changes=2'
vgate_assert 03 serial-contains 'flint: push up to date'
vgate_assert 03 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 03 serial-absent 'abababababababababababababababababababababababababababababababab'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 python-archive tools/gate/spec-support/live-flint-loop.pyar assert-03-python-01
