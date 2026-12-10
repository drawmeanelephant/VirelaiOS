# live-crypto.spec -- M47 CP5 (issue #1119): the guest-class-B proof that
# the freestanding crypto library produces the SAME bytes on the guest as
# the host. The EL0 app CRYPTOD.BIN streams a pinned share file through
# SHA-256 + HMAC-SHA256 (fixed demo key) and prints one line in ONE write;
# the harness recomputes both on the host and asserts the guest line is
# byte-exact. Fixed vectors first — no randomness, no protocol, no net.

vgate_name live-crypto "M47 CP5: guest CRYPTOD digest/HMAC == host KAT"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script.txt <<'EOF'
exec CRYPTOD.BIN CRYPTO.TXT
echo rx-crypto-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/live-crypto.pyar setup-01

vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-after "virelai>" --timeout 120

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'exec: loaded CRYPTOD.BIN size='
# The proof: the host-recomputed line occurs verbatim in the guest serial.
vgate_assert 01 serial-contains-file expected.txt
vgate_assert 01 serial-contains 'rx-crypto-ok'
vgate_assert 01 serial-absent 'cryptod: cannot open file'
vgate_assert 01 serial-absent 'cryptod: read error'
vgate_assert 01 serial-absent 'cryptod: usage'
vgate_assert 01 serial-absent '[EXC] parking:'

# Independent host self-check: recompute the KAT from the pinned fixture and
# compare against the literals committed in this spec, and against the
# generated expected.txt. A stale literal or a drifted fixture fails here.
vgate_assert 01 python-archive tools/gate/spec-support/live-crypto.pyar assert-01-python-01
