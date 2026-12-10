# live-dev-loop.spec — the standing in-guest dev-loop acceptance gate, K=3 by vgate_repeat.
# Each pass edits, diagnoses, builds, runs, reviews, commits, blames, and pushes real flint
# history, then publishes the guest-built product and installs it in a stranger VM. No host-
# minted release is anywhere in the chain.
# VM B can verify and install but cannot sign: its share carries only flint-remote secrets,
# app-bound rows, and VM A's public key. BADDROP differs by one ELF byte and must refuse elf_mismatch.
# Repeats intentionally keep one workspace on one stream. The base restore makes each iteration
# a real revert-to-base change; init may therefore answer ws_exists after iteration 1, and pushes append.
# The python stream-count/head/blame checks are what distinguish real replayed history from a fresh-store model.
# virtio-fs is required for the link-heavy and flint push legs: push-time stream listing does
# not survive the cv DirList fallback. cv writes remain synchronous, so earlier cv edits are visible.
# wm=none preserves EL0 child slots for the toolchain; run 05 retargets both share channels to vmb-share.

vgate_name live-dev-loop "issue #2323 M107f + #2778 M138d + #3157 M181b: standing dev-loop gate — init, heredoc scaffold, GOEDIT diag-jump/bracket/save, fix, build, run, commit, blame, push, host-verified; then publish + a stranger VM's verify/install/run — K=3"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 3 BOOTS

# --- monitor scripts ---
# GOBUILD is always exec'd BY THE MONITOR (script2/script3 legs gated on the prior stage's
# marker) — never as a gosh child.
vgate_file script-01.txt <<'EOF'
exec GOSH.ELF -c "source /host/J1.SH"
EOF

vgate_file script-01b.txt <<'EOF'
exec GOBUILD.ELF /host/LOOP -o /host/LOOPAPP.ELF
EOF

vgate_file script-01c.txt <<'EOF'
exec GOEDIT.ELF /host/LOOP/main.go
EOF

vgate_file script-02.txt <<'EOF'
exec GOSH.ELF -c "source /host/J2A.SH"
EOF

vgate_file script-02b.txt <<'EOF'
exec GOBUILD.ELF /host/LOOP -o /host/LOOPAPP.ELF
EOF

vgate_file script-02c.txt <<'EOF'
exec GOSH.ELF -c "source /host/J2B.SH"
EOF

vgate_file script-03.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOSH.ELF -c "source /host/J3.SH"
EOF

vgate_file script-04.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOSH.ELF -c "source /host/J4.SH"
EOF

# Run 05 boots the STRANGER's share (vmb-share, rebuilt by run 04's python every iteration) —
# same relay shape, its own J-script.
vgate_file script-05.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOSH.ELF -c "source /host/J5.SH"
EOF

# --- setup ---
vgate_setup_python_archive tools/gate/spec-support/live-dev-loop.pyar setup-01

# --- 01: init -> base commit -> heredoc scaffold -> build fails -> GOEDIT ---
vgate_run 01 -- \
    --screen '$RUN_DIR/screen-01' \
    --via-virtio \
    --script '$RUN_DIR/script-01.txt' \
    --script2 '$RUN_DIR/script-01b.txt' --script2-after 'procs GOSH.ELF exited status=0' \
    --script3 '$RUN_DIR/script-01c.txt' --script3-after 'gobuild: FAIL' \
    --input-chords 'ctrl-n,end,left,ctrl-b,ctrl-b,home,ctrl-b,ctrl-s' \
    --input-chords-after 'goedit: present' \
    --script-expect 'goedit: saved ' --script-expect-tail 4 --timeout 300

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'

vgate_assert 01 serial-contains 'DEVLOOP-INIT'

vgate_assert 01 serial-contains 'flint: add files='
vgate_assert 01 serial-contains 'flint: commit ok id='
vgate_assert 01 serial-contains ' ops=2 parent='
vgate_assert 01 serial-contains 'DEVLOOP-EDIT'

vgate_assert 01 serial-contains 'gobuild: compile helper GOCMDCOMPILE.ELF status=0'
vgate_assert 01 serial-contains 'gobuild: compile main GOCMDCOMPILE.ELF status=2'
vgate_assert 01 serial-contains 'gobuild: diag /host/LOOP/main.go:5:'
vgate_assert 01 serial-contains 'undefined: helper.AnswerPlusOne'
vgate_assert 01 serial-contains 'gobuild: diag gobuild:0:0: compile main: GOCMDCOMPILE.ELF exited status 2'
vgate_assert 01 serial-contains 'gobuild: FAIL'
vgate_assert 01 serial-absent 'gobuild: build OK'

vgate_assert 01 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 01 serial-contains 'goedit: read /host/LOOP/main.go n='
vgate_assert 01 serial-contains 'goedit: present'
vgate_assert 01 serial-contains 'goedit: errors n='
vgate_assert 01 serial-contains 'goedit: errors jump line=5 col='
vgate_assert 01 serial-contains 'goedit: status line=5/'
vgate_assert 01 serial-contains ' err=1/'
vgate_assert 01 serial-count 'goedit: match jump off=' 2
vgate_assert 01 serial-contains 'goedit: match none'
vgate_assert 01 serial-contains 'goedit: format n='
vgate_assert 01 serial-contains 'goedit: saved /host/LOOP/main.go'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'
vgate_assert 01 serial-absent 'cannot allocate memory'
vgate_assert 01 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'

vgate_assert 01 share-contains 'LOOP/.BUILD/ERRORS.TXT' 'main.go:5:'
vgate_assert 01 share-contains 'LOOP/.BUILD/ERRORS.TXT' 'undefined: helper.AnswerPlusOne'

vgate_assert 01 python-archive tools/gate/spec-support/live-dev-loop.pyar assert-01-python-01

# --- 02: fix -> rebuild -> run -> staged-set review ---
vgate_run 02 -- \
    --script '$RUN_DIR/script-02.txt' \
    --script2 '$RUN_DIR/script-02b.txt' --script2-after 'procs GOSH.ELF exited status=0' \
    --script3 '$RUN_DIR/script-02c.txt' --script3-after 'gobuild: build OK' \
    --virtio-fs '$RUN_DIR/share' \
    --script-expect 'J2-DONE' --script-expect-tail 4 --timeout 900

vgate_assert 02 serial-contains 'DEVLOOP-FIXED'
vgate_assert 02 serial-contains 'gobuild: compile helper GOCMDCOMPILE.ELF status=0'
vgate_assert 02 serial-contains 'gobuild: compile main GOCMDCOMPILE.ELF status=0'
vgate_assert 02 serial-contains 'gobuild: link GOCMDLINK.ELF status=0'
vgate_assert 02 serial-contains 'gobuild: build OK -> /host/LOOPAPP.ELF'

vgate_assert 02 serial-contains 'exec: load-rate bytes='
vgate_assert 02 serial-contains 'devloop: answer=43'
vgate_assert 02 serial-contains 'procs LOOPAPP.ELF exited status=0'

vgate_assert 02 serial-contains 'flint: status ws=devloop stream='

vgate_assert 02 serial-contains ' staged=2'
vgate_assert 02 serial-contains 'flint: diff modify main.go main.main'
vgate_assert 02 serial-contains 'flint: diff add helper/helper.go helper.AnswerPlusOne'
vgate_assert 02 serial-contains 'flint: add files='
vgate_assert 02 serial-contains 'new=1 modified=1 deleted=0'
vgate_assert 02 serial-absent 'gobuild: FAIL'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'
vgate_assert 02 serial-absent 'cannot allocate memory'
vgate_assert 02 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'

vgate_assert 02 python-archive tools/gate/spec-support/live-dev-loop.pyar assert-02-python-01

# --- 03: second commit + push over the hermetic relay; host verifies ---
vgate_run 03 -- \
    --net '$RUN_DIR/cap03.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4748:relay --net-tcp-respond-relay 127.0.0.1:4748 \
    --script '$RUN_DIR/script-03.txt' \
    --virtio-fs '$RUN_DIR/share' \
    --script-expect 'flint: push up to date' --script-expect-tail 3 --timeout 480

vgate_assert 03 serial-contains 'flint: commit ok id='
vgate_assert 03 serial-contains ' ops=2 parent='
vgate_assert 03 serial-absent ' ops=2 parent=none'

vgate_assert 03 serial-contains 'flint: blame '
vgate_assert 03 serial-contains ' d75a9801 func AnswerPlusOne() int { return Answer() + 1 }'
vgate_assert 03 serial-contains 'flint: push ok stream=main changes=2'
vgate_assert 03 serial-contains 'flint: push up to date'
vgate_assert 03 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 03 serial-absent 'abababababababababababababababababababababababababababababababab'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'
vgate_assert 03 python-archive tools/gate/spec-support/live-dev-loop.pyar assert-03-python-01

# --- 04: publish the guest-built product + push the release to flintd ---
# Iteration 1 lands `changes=1`; an identical manifest commits nothing, so later iterations
# print `push up to date` only (the python owns that either/or — there is no OR assert kind).
vgate_run 04 -- \
    --net '$RUN_DIR/cap04.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4748:relay --net-tcp-respond-relay 127.0.0.1:4748 \
    --script '$RUN_DIR/script-04.txt' \
    --virtio-fs '$RUN_DIR/share' \
    --script-expect 'J4-DONE' --script-expect-tail 4 --timeout 480

vgate_assert 04 serial-contains 'store: publish LOOPAPP'
vgate_assert 04 serial-contains 'store: published LOOPAPP 1.0.0 sha256='
vgate_assert 04 serial-contains 'flint: push'
vgate_assert 04 serial-absent 'store: refuse'
vgate_assert 04 serial-absent 'flint: refuse'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'
vgate_assert 04 serial-absent 'cannot allocate memory'
vgate_assert 04 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 04 serial-absent 'abababababababababababababababababababababababababababababababab'

vgate_assert 04 python-archive tools/gate/spec-support/live-dev-loop.pyar assert-04-python-01

# --- 05: the stranger's VM verifies, installs, and runs the release ---
vgate_run 05 -- \
    --net '$RUN_DIR/cap05.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4748:relay --net-tcp-respond-relay 127.0.0.1:4748 \
    --cvc-file '$RUN_DIR/vmb-share' --virtio-fs '$RUN_DIR/vmb-share' \
    --script '$RUN_DIR/script-05.txt' \
    --script-expect 'devloop: answer=' --script-expect-tail 4 --timeout 600

vgate_assert 05 serial-contains 'store: verified main'
vgate_assert 05 serial-contains 'store: install ok LOOPAPP.ELF version=1.0.0'
vgate_assert 05 serial-exact 'store: refuse elf_mismatch LOOPAPP.ELF' 1
vgate_assert 05 serial-absent 'store: refuse key_unknown'

vgate_assert 05 serial-absent 'flint: refuse key_unknown'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'
vgate_assert 05 serial-absent 'cannot allocate memory'
vgate_assert 05 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert 05 serial-absent 'abababababababababababababababababababababababababababababababab'

vgate_assert 05 python-archive tools/gate/spec-support/live-dev-loop.pyar assert-05-python-01
