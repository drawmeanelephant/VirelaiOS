# live-secrets.spec -- M50 TS5 class-B gate (issue #1139, ADR 0024 D8/D10),
# retargeted to GOSH by M68b (#1450).
#
# The secret store live on one share: the monitor and GOSH list key NAMEs
# only, SECRETS.TXT is denied at both file seams, and values never reach
# serial. M223d (#4101) extends the same share to the measured census at
# the 24-row bound: GOSH's filtered list crosses the paged slot-70 read,
# the rows load again on a second boot, a 25th direct provision refuses
# ENOSPC without eviction, and a stale generation refuses rotation by name.

vgate_name live-secrets "#1139 TS5 + #4101 M223d: secrets store — census, paging, reboot persistence, cap/stale-generation refusals, values never logged"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
secrets
vf cat SECRETS.TXT
exec GOSH.ELF serial
EOF

vgate_file script-probe.txt <<'EOF'
secrets
exec -u0 GOKEY.ELF bound-probe
EOF

vgate_setup_python_archive tools/gate/spec-support/common.pyar stage-gosh-elf

# Seeded row values are generated independently below and never enter the probe at all.
vgate_setup_python_archive tools/gate/spec-support/live-secrets.pyar setup-02

vgate_setup_python_archive tools/gate/spec-support/live-secrets.pyar setup-03

vgate_run 01 -- --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/edit.bin' \
    --script2-after 'gosh: attached' \
    --script-expect 'ts5-done' \
    --script-expect-tail 16 \
    --timeout 90

vgate_assert 01 serial-contains 'secrets:'
vgate_assert 01 serial-count '  netkey' 2
vgate_assert 01 serial-count '  goshkey' 2
vgate_assert 01 serial-count '  hostkey' 1
vgate_assert 01 serial-contains 'vf cat: SECRETS.TXT: permission denied'
vgate_assert 01 serial-contains 'gosh: cannot open SECRETS.TXT: EACCES'
vgate_assert 01 serial-contains 'ts5-done'
# Never-logged contract: the known VALUE never reaches the serial transcript, while its NAME
# (above) does.
vgate_assert 01 serial-absent 'TS5-TOPSECRET-VALUE'
vgate_assert 01 serial-absent 'GOSH-BOUND-SECRET'
vgate_assert 01 serial-absent 'HOST-BOUND-SECRET'
vgate_assert 01 serial-absent '\[EXC\]'
vgate_assert 01 serial-absent '[EXC] parking:'

# The value scan reads the host share and never prints a value, even in a failure message.
vgate_assert 01 python-archive tools/gate/spec-support/live-secrets.pyar assert-01-python-01

vgate_assert 01 python-archive tools/gate/spec-support/live-secrets.pyar assert-01-python-02

# Both must be named refusals.
vgate_run 02 -- --script '$RUN_DIR/script-probe.txt' \
    --script-expect 'keyprobe: done' \
    --timeout 90

vgate_assert 02 serial-contains 'secrets:'
vgate_assert 02 serial-contains 'keyprobe: cap rc=ENOSPC:'
vgate_assert 02 serial-contains 'keyprobe: rotate rc=EAGAIN:'
vgate_assert 02 serial-contains 'keyprobe: done'
vgate_assert 02 serial-absent 'keyprobe: bad-mode'
vgate_assert 02 serial-absent '\[EXC\]'
vgate_assert 02 serial-absent '[EXC] parking:'

vgate_assert 02 python-archive tools/gate/spec-support/live-secrets.pyar assert-02-python-01
