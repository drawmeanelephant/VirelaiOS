# live-entropy.spec -- REAL virtio entropy (DID 0x1044) seeds the
# ChaCha20 CSPRNG: per-boot `random 32` shape + ASLR-band boot stack
# + nonzero exec stack, and the cross-boot non-determinism proof
# (two boots, different hex AND different stack VAs).
# Mirrors tools/verify-live-entropy.sh (claim 2665). Format decision
# (explicit): TWO vgate_run TAGs (E1, E2) with identical flags instead
# of vgate_repeat -- per-boot asserts are declared per TAG, and E2's
# python reads E1's persisted serial ($RUN_DIR/vm-serial-E1.log) for
# the cross-boot comparison. No harness change needed.

vgate_name live-entropy "virtio entropy seed + cross-boot non-determinism on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script.txt <<'EOF'
pci
random 32
exec USER.BIN
echo rx-entropy-ok
EOF

vgate_run E1 -- --script '$RUN_DIR/script.txt' --script-after 'tasks user-el0 exited status=7' --script-expect 'tasks user-exec reaped' --timeout 60
vgate_run E2 -- --script '$RUN_DIR/script.txt' --script-after 'tasks user-el0 exited status=7' --script-expect 'tasks user-exec reaped' --timeout 60

vgate_assert E1 serial-exact 'VirelaiOS kernel has seized control.' 1
vgate_assert E1 serial-exact 'entropy: seeded n=64' 1
vgate_assert E1 serial-count 'DID=0x0000000000001044' 1
vgate_assert E1 serial-count 'exec: loaded USER.BIN size=' 1
vgate_assert E1 serial-exact 'rx-entropy-ok' 1
vgate_assert E1 serial-absent '[EXC] parking:'
vgate_assert E1 python-archive tools/gate/spec-support/live-entropy.pyar assert-E1-python-01

vgate_assert E2 serial-exact 'VirelaiOS kernel has seized control.' 1
vgate_assert E2 serial-exact 'entropy: seeded n=64' 1
vgate_assert E2 serial-count 'DID=0x0000000000001044' 1
vgate_assert E2 serial-count 'exec: loaded USER.BIN size=' 1
vgate_assert E2 serial-exact 'rx-entropy-ok' 1
vgate_assert E2 serial-absent '[EXC] parking:'
vgate_assert E2 python-archive tools/gate/spec-support/live-entropy.pyar assert-E2-python-01
vgate_assert E2 python-archive tools/gate/spec-support/live-entropy.pyar assert-E2-python-02
