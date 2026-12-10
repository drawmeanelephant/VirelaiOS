# vgate-warm-smoke.spec -- warm-checkpoint primitive smoke: one quiescent
# base boot checkpoints, strict warm legs restore it, and no state crosses.
# w1 writes nonces to guest RAM and the share; w2 must find both absent.
# That isolation control proves w2 restored the pristine checkpoint rather
# than w1 residue. Warm legs must also never print the base-boot-only banner.
# f1 restores a deliberately truncated state.vzsave clone: refusal must be
# machine-distinguishable (rc 75 plus `VZ-RESTORE: refused code=N`), degrade
# to exactly one cold boot, and record `warm=fallback(<code>)`.
# Saveable devices only: `vgate_share arm-virtiofs`, never custom-virtio.
# exec-order: assert-proven -- scripts end on echo markers, but asserts read
# guest output rather than trusting those echoes.

vgate_name vgate-warm-smoke "M131b warm-checkpoint legs: per-leg clones, epoch, strict restore, refusal fallback"
vgate_share arm-virtiofs
vgate_repeat 1

vgate_file w1.txt <<'EOF'
clip W1NONCE
clip
write W1.NONCE w1-was-here
cat W1.NONCE
echo w1-done
EOF
vgate_file w2.txt <<'EOF'
clip
cat W1.NONCE
echo w2-done
EOF
vgate_file f1.txt <<'EOF'
echo f1-alive
EOF

vgate_checkpoint ck -- --timeout 240

vgate_run w1 --from-checkpoint ck --warm-strict -- --script '$RUN_DIR/w1.txt' --script-after 'tasks user-el0 reaped' --script-expect w1-done --timeout 120
vgate_assert w1 serial-contains 'clip: stored'
vgate_assert w1 serial-contains 'clip: W1NONCE'
vgate_assert w1 serial-contains 'w1-done'
vgate_assert w1 serial-absent 'VirelaiOS kernel has seized control.'
vgate_assert w1 output-contains 'warm leg'
vgate_assert w1 output-contains 're-based onto the post-restore handshake'
vgate_assert w1 python-archive tools/gate/spec-support/vgate-warm-smoke.pyar assert-w1-python-01

vgate_run w2 --from-checkpoint ck --warm-strict -- --script '$RUN_DIR/w2.txt' --script-after 'tasks user-el0 reaped' --script-expect w2-done --timeout 120
vgate_assert w2 serial-contains 'clip: empty'
vgate_assert w2 serial-contains 'W1.NONCE: not found'
vgate_assert w2 serial-contains 'w2-done'
vgate_assert w2 serial-absent 'VirelaiOS kernel has seized control.'
vgate_assert w2 python-archive tools/gate/spec-support/vgate-warm-smoke.pyar assert-w2-python-01

# f1: the fallback leg — provable on a host where every restore refuses too.
vgate_run f1 --from-checkpoint ck --warm-corrupt truncate-state -- --script '$RUN_DIR/f1.txt' --script-after 'tasks user-el0 reaped' --script-expect f1-alive --timeout 120
vgate_assert f1 serial-contains 'f1-alive'
vgate_assert f1 python-archive tools/gate/spec-support/vgate-warm-smoke.pyar assert-f1-python-01
