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

# The EL1h monitor session: prove the direct-consumer seam first (`vf cat`
# is denied even for uid_system + CAP_FS_ANY), then the monitor `secrets`
# name listing, then hand the console to GOSH (serial front-end) for the EL0
# file-ABI + sys_secret_get session.
vgate_file script.txt <<'EOF'
secrets
vf cat SECRETS.TXT
exec GOSH.ELF serial
EOF

# Reboot persistence plus the mutation refusals. The probe is the only exec
# in this script and the run ends on output only that probe prints.
vgate_file script-probe.txt <<'EOF'
secrets
exec -u0 GOKEY.ELF bound-probe
EOF

vgate_setup_python_archive tools/gate/spec-support/live-secrets.pyar setup-01

# Build the tiny mutation probe. The two attempt values are reconstructed
# from XOR byte arrays at runtime: neither the spec nor the probe ELF carries
# them as plaintext, while the gate still proves the redacted syscall path
# never echoes them. Seeded row values are generated independently below and
# never enter the probe at all.
vgate_setup_python_archive tools/gate/spec-support/live-secrets.pyar setup-02

vgate_setup_python_archive tools/gate/spec-support/live-secrets.pyar setup-03

vgate_run 01 -- --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/edit.bin' \
    --script2-after 'gosh: attached' \
    --script-expect 'ts5-done' \
    --script-expect-tail 16 \
    --timeout 90

# The key NAME is listable at BOTH seams: the EL1h monitor `secrets` command
# and the EL0 shell `secrets` builtin (via sys_secret_get).
vgate_assert 01 serial-contains 'secrets:'
vgate_assert 01 serial-count '  netkey' 2
# M97g (#2083) app binding: `goshkey` (bound to GOSH.ELF, image pinned
# uid_system) lists at BOTH seams; `hostkey` (bound to GOSSHD.ELF) lists at
# the monitor but is refused to GOSH — a plain app gets only its own keys.
vgate_assert 01 serial-count '  goshkey' 2
vgate_assert 01 serial-count '  hostkey' 1
# Direct-consumer seam: the monitor's own secret read is denied (the class
# holds by construction, so even with no OWNERS.TXT entry the file is denied).
vgate_assert 01 serial-contains 'vf cat: SECRETS.TXT: permission denied'
# EL0 file ABI: the only in-guest reader is sys_secret_get; cat is denied.
vgate_assert 01 serial-contains 'gosh: cannot open SECRETS.TXT: EACCES'
vgate_assert 01 serial-contains 'ts5-done'
# Never-logged contract: the known VALUE never reaches the serial transcript,
# while its NAME (above) does. Names travel; values do not.
vgate_assert 01 serial-absent 'TS5-TOPSECRET-VALUE'
vgate_assert 01 serial-absent 'GOSH-BOUND-SECRET'
vgate_assert 01 serial-absent 'HOST-BOUND-SECRET'
vgate_assert 01 serial-absent '\[EXC\]'
vgate_assert 01 serial-absent '[EXC] parking:'

# Exact census evidence. The monitor list is the full 24-row file order; the
# GOSH list is exactly the twelve rows visible to uid_user through GOSH.ELF.
# Twelve visible rows cross the eight-record page boundary in SecretList, so
# order and filtering are pinned across the multi-call read rather than by a
# one-page smoke test. The value scan reads the host share and never prints a
# value, even in a failure message.
vgate_assert 01 python-archive tools/gate/spec-support/live-secrets.pyar assert-01-python-01

# The host share still holds the seeded value untouched after the read-only
# first boot (no guest write path has run yet).
vgate_assert 01 python-archive tools/gate/spec-support/live-secrets.pyar assert-01-python-02

# Second cold boot of the same armed share: the store is the share, so the
# monitor census reappearing is the reboot-persistence evidence. The uid-0
# probe then attempts bound-plus-one direct provisioning and a generation-1
# rotation against the generation-2 row. Both must be named refusals.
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

# The post-mutation host inspection is deliberately name/metadata-only in its
# output: the original 24 (key,uid) rows are intact, the 25th row is absent,
# and rotate-target still carries generation 2 with its seeded value. That is
# the no-eviction half of the ENOSPC contract and the no-write half of EAGAIN.
vgate_assert 02 python-archive tools/gate/spec-support/live-secrets.pyar assert-02-python-01
