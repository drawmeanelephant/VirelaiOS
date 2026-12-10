# live-fuzz.spec -- in-guest EL0 syscall sweep plus live host-frontend wire STAT/mutation coverage, distinct from live-hardening's window-isolation corpus.
# The named skip list is deliberate: those syscalls block, reap the caller or wait on the kernel's 30 s TCP clock; do not "complete" the roster by adding them back.
# Reply-byte mutation stays host-side; this spec mutates guest-to-host requests and proves the live STAT `[size][type]` parse.
# Ordering is assert-proven: wait for the boot USER.BIN reap before typing `fuzz roster`, then require the fixture's own seed/caller/done lines rather than echoes.

vgate_name live-fuzz "M70a-live #1466: in-guest EL0 sweep + live HF-wire corpus on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
fuzz roster
EOF

vgate_file script2.txt <<'EOF'
syscalls
echo live-fuzz-held
EOF

vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-after 'tasks user-el0 exited status=7' --script2 '$RUN_DIR/script2.txt' --script2-after 'fuzz: done' --script-expect 'live-fuzz-held' --timeout 90

vgate_assert 01 serial-contains 'fuzz: wire-stat USER.BIN ok=1'
vgate_assert 01 serial-contains 'fuzz: wire seed=0x5eed0001 decoded=32 violations=0'
vgate_assert 01 serial-contains 'fuzz: wire seed=0x13372026 decoded=32 violations=0'
vgate_assert 01 serial-contains 'fuzz: wire seed=0xdeadbeefcafe decoded=32 violations=0'
vgate_assert 01 serial-contains 'fuzz: wire seed=0xf0f12345678 decoded=32 violations=0'
vgate_assert 01 serial-contains 'fuzz: buffer EFAULT='
vgate_assert 01 serial-contains 'fuzz: caller-not-moved ok'
vgate_assert 01 serial-contains 'el0-exec: parent survived'
vgate_assert 01 serial-contains 'seed=0x5eed0001 ok'
vgate_assert 01 serial-contains 'seed=0x13372026 ok'
vgate_assert 01 serial-contains 'seed=0xdeadbeefcafe ok'
vgate_assert 01 serial-contains 'seed=0xf0f12345678 ok'
vgate_assert 01 serial-contains 'fuzz: done'
vgate_assert 01 serial-contains 'live-fuzz-held'
vgate_assert 01 serial-absent 'fuzz: VIOLATION'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'fuzz: bad seed'
vgate_assert 01 python-archive tools/gate/spec-support/live-fuzz.pyar assert-01-python-01
