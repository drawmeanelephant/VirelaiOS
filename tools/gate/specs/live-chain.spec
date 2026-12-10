# live-chain.spec — shell command chaining (`;`, `&&`, `||`)
# and `$?` propagation on the production image.
# The serial walk proves both sides of `&&`, sequencing after `;`, honest exec refusal,
# and success status.
# `chain-skip` is the negative control for `false &&`; `exec NOTEXIST.BIN` must refuse with
# exit=1, while `true` yields ok=0.
# exec-order: intentional — the only exec fails synchronously, so no program is alive at the
# closing marker and every assert reads shell/kernel output that predates it.

vgate_name live-chain "milestone-nineteen cards P3+P4 class-B gate"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script.txt <<'EOF'
echo chain-a && echo chain-b
false && echo chain-skip ; echo chain-seq
exec NOTEXIST.BIN ; echo exit=$?
true ; echo ok=$?
echo chain-done
EOF

vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-expect "chain-done" --timeout 30

vgate_assert 01 serial-contains 'VirelaiOS kernel'
vgate_assert 01 serial-exact 'chain-a' 1
vgate_assert 01 serial-exact 'chain-b' 1
vgate_assert 01 serial-exact 'chain-skip' 0
vgate_assert 01 serial-exact 'chain-seq' 1
vgate_assert 01 serial-contains 'not found on the host share'
vgate_assert 01 serial-contains 'exit=1'
vgate_assert 01 serial-contains 'ok=0'
vgate_assert 01 serial-contains 'chain-done'
vgate_assert 01 serial-absent '[EXC] parking:'
