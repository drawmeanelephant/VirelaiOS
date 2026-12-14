# live-flint-loop.spec -- versioned dev loop on VZ: init/add/commit,
# in-guest edit and diff review, then pushes to empty and REMOTE-bound
# flintd stores with host byte-compare plus `flint verify --all`.
# Split the loop across boots because sequential exec reclamation drops execs
# after roughly six children; echo/cat are builtins and the single sleep is
# socket-session spacing. Not vgate_repeat-safe: share state carries forward.
# flintd uses exclusive lane 127.0.0.1:4751. port_guard reaps only orphans
# and refuses a live holder by name; do not share the lane with sibling gates.
# exec-order: assert-proven -- runs end on driver-visible commit/diff/push
# markers, then on the inventory-only commit and checkout results.
# Setup builds FLINT/GOSH and zig-builds the sibling flint-server/client
# checkouts (FLINT_SERVER_DIR/FLINT_CLIENT_DIR override the defaults).

vgate_name live-flint-loop "issue #2321 M107d: init->edit->add->diff->commit->push round-trip; host flint verify + byte-compare"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script-01.txt <<'EOF'
exec GOSH.ELF -c "echo base > /host/LOOPSRC/README.md; source /host/FLINTJ/01.SH"
EOF

vgate_file script-02.txt --shared gosh-flintj-02

vgate_file script-03.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOSH.ELF -c "source /host/FLINTJ/03.SH"
EOF

vgate_file script-04.txt <<'EOF'
vf rm LOOPSRC/README.md
exec GOSH.ELF -c "echo // reviewed >> /host/LOOPSRC/prog.go; echo notes > /host/LOOPSRC/notes.txt"
EOF

vgate_file script-04b.txt <<'EOF'
exec GOSH.ELF -c "FLINT.ELF status; FLINT.ELF diff; FLINT.ELF commit -m inventory"
EOF

vgate_file script-05.txt <<'EOF'
exec GOSH.ELF -c "FLINT.ELF status; FLINT.ELF diff; FLINT.ELF checkout --stream=main --dir=/host/OUT"
EOF

vgate_file script-05b.txt <<'EOF'
vf cat OUT/README.md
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
vgate_assert 03 python-archive tools/gate/spec-support/live-flint-loop.pyar assert-03-python-01

# Keep the remote round trip at two Changes. Review a local third revision.
vgate_run 04 -- \
    --cvc-file '$RUN_DIR/loop-share' \
    --virtio-fs '$RUN_DIR/loop-share' \
    --script '$RUN_DIR/script-04.txt' \
    --script2 '$RUN_DIR/script-04b.txt' --script2-after 'procs GOSH.ELF exited status=0' \
    --script-expect ' ops=0 parent=' \
    --script-expect-tail 3 --timeout 180

vgate_assert 04 serial-contains 'vf: rm LOOPSRC/README.md ok'
vgate_assert 04 serial-contains 'flint: status ws=loop stream=main atoms=3 staged=0'
vgate_assert 04 serial-contains 'flint: diff ws=loop stream=main files=0 staged=0'
vgate_assert 04 serial-count 'flint: inventory delete README.md' 2
vgate_assert 04 serial-count 'flint: inventory modify prog.go' 2
vgate_assert 04 serial-count 'flint: inventory add notes.txt' 2
vgate_assert 04 serial-contains ' ops=0 parent='
vgate_assert 04 serial-absent 'flint: refuse'

vgate_run 05 -- \
    --cvc-file '$RUN_DIR/loop-share' \
    --virtio-fs '$RUN_DIR/loop-share' \
    --script '$RUN_DIR/script-05.txt' \
    --script2 '$RUN_DIR/script-05b.txt' --script2-after 'procs GOSH.ELF exited status=0' \
    --script-expect 'vf cat: OUT/README.md: not found on the host share' \
    --script-expect-tail 3 --timeout 180

vgate_assert 05 serial-contains 'flint: status ws=loop stream=main atoms=3 staged=0'
vgate_assert 05 serial-contains 'flint: diff ws=loop stream=main files=0 staged=0'
vgate_assert 05 serial-absent 'flint: inventory '
vgate_assert 05 serial-absent 'flint: refuse'
vgate_assert 05 serial-contains 'flint: checkout ok stream=main files=2'
vgate_assert 05 capture-equals loop-share/OUT/prog.go loop-share/LOOPSRC/prog.go
vgate_assert 05 capture-equals loop-share/OUT/notes.txt loop-share/LOOPSRC/notes.txt
vgate_assert 05 serial-contains 'vf cat: OUT/README.md: not found on the host share'
