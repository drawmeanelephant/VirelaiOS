# live-os-update.spec — M115f (issue #2465) class-B gate: the OS upgrades
# itself. The guest stages a signed update set (OS.IMG + KERNEL.BIN +
# BOOTAA64.EFI + UPDATE.MF + UPDATE.SIG) to the profile share's UPDATE/
# via WriteFileSafe; the runner's opt-in --apply-update verifies the
# Ed25519 signature + every manifest hash, swaps the boot base (old ->
# <base>.prev), discards the persistent overlay.asif (stale sectors must
# not shadow the new image), and boots; --rollback-update swaps .prev
# back.
#
# Legs:
#   stage    — boot the ORIGINAL base on the machine's profile;
#              --apply-update reports "none staged" (the flag is safe to
#              carry permanently), `sysinfo` shows version=dev, then
#              GOUPD.ELF stages the signed set to /host/UPDATE.
#   badkey   — --apply-update with the WRONG Ed25519 public key refuses
#              sig_invalid before boot and leaves UPDATE/ in place.
#   apply    — --apply-update + the pinned key swaps the base and boots
#              the NEW kernel: sysinfo version=m115f-b.
#   rollback — --rollback-update restores .prev and boots the OLD kernel:
#              sysinfo version=dev.
#   tamper   — boot old, restage, then corrupt UPDATE/OS.IMG in-guest.
#   neg      — --apply-update on the torn set refuses hash_mismatch.
#
# Signing reuses the fleet's pinned test key (RFC 8032 TEST 1 — the same
# seed go-flint.spec stages as `agent-sign`, here the `os-update` slot-70
# entry bound to GOUPD.ELF); no new key material. The payload kernel pair
# is a real second build: zig build -Dos-version=m115f-b --prefix, so the
# update's KERNEL.BIN carries the version label sysinfo reports AND the
# loader's baked-in kernel pin (M113b) still verifies end to end.
#
# HOST PREREQUISITES:
#   bash tools/go/build-goupd.sh    -> .build/go/GOUPD.ELF   (staged + freshness-checked)
#   zig build                       -> zig-out/bin/*         (the "old" payload, gate preamble)
#
# exec-order: run 01 ends on the driver's `update: exit rc=` sentinel
# (printed on every path, so a failing stage ends promptly); sysinfo
# runs end on the 'uptime:' tail line; the tamper leg ends on `write: ok`.

vgate_name live-os-update "M115f #2465: guest-staged signed OS update — stage -> verify+swap -> sysinfo version changes -> rollback restores"
vgate_share none
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script-stage.txt <<'EOF'
sysinfo
exec GOUPD.ELF stage
EOF

vgate_file script-sysinfo.txt <<'EOF'
sysinfo
EOF

vgate_file script-tamper.txt <<'EOF'
exec GOUPD.ELF stage
EOF

vgate_file tamper-2.txt <<'EOF'
write UPDATE/OS.IMG tampered-bytes-not-an-image
EOF

vgate_setup_python_archive tools/gate/spec-support/live-os-update.pyar setup-01

# --- 01 stage: old kernel reports, then stages the signed update ------------
vgate_run 01 -- --profile '$RUN_DIR/prof.virelaivm' --overlay-base '$RUN_DIR/base.img' \
  --apply-update --update-key d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a \
  --script '$RUN_DIR/script-stage.txt' --script-expect 'update: exit rc=' --timeout 600
vgate_assert 01 output-contains 'apply-update: none staged'
vgate_assert 01 serial-contains 'version=dev'
vgate_assert 01 serial-contains 'update: inputs KERNEL.BIN sha256='
vgate_assert 01 serial-contains 'update: staged ok version=m115f-b'
vgate_assert 01 serial-contains 'update: exit rc=0'
vgate_assert 01 python-archive tools/gate/spec-support/live-os-update.pyar assert-01-python-01

# --- 02 badkey: a signature under the wrong key refuses by name -------------
vgate_run 02 -- --profile '$RUN_DIR/prof.virelaivm' --overlay-base '$RUN_DIR/base.img' \
  --apply-update --update-key 3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c \
  --timeout 60
vgate_allow_rc 02 1
vgate_assert 02 output-contains 'sig_invalid'
vgate_assert 02 python-archive tools/gate/spec-support/live-os-update.pyar assert-02-python-01

# --- 03 apply: verify + swap, then the new kernel boots ---------------------
vgate_run 03 -- --profile '$RUN_DIR/prof.virelaivm' --overlay-base '$RUN_DIR/base.img' \
  --apply-update --update-key d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a \
  --script '$RUN_DIR/script-sysinfo.txt' --script-expect 'uptime:' --timeout 300
vgate_assert 03 output-contains 'apply-update: applied version=m115f-b'
vgate_assert 03 output-contains 'apply-update: overlay reset'
vgate_assert 03 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 03 serial-contains 'RCPT stage=kernel sha256='
vgate_assert 03 serial-contains 'version=m115f-b'
vgate_assert 03 serial-absent 'version=dev'
vgate_assert 03 python-archive tools/gate/spec-support/live-os-update.pyar assert-03-python-01

# --- 04 rollback: .prev swaps back and the old kernel boots -----------------
vgate_run 04 -- --profile '$RUN_DIR/prof.virelaivm' --overlay-base '$RUN_DIR/base.img' \
  --rollback-update \
  --script '$RUN_DIR/script-sysinfo.txt' --script-expect 'uptime:' --timeout 300
vgate_assert 04 output-contains 'apply-update: rollback restored'
vgate_assert 04 serial-contains 'version=dev'
vgate_assert 04 serial-absent 'version=m115f-b'
vgate_assert 04 python-archive tools/gate/spec-support/live-os-update.pyar assert-04-python-01

# --- 05 tamper: restage, then corrupt the staged image in-guest -------------
vgate_run 05 -- --profile '$RUN_DIR/prof.virelaivm' --overlay-base '$RUN_DIR/base.img' \
  --script '$RUN_DIR/script-tamper.txt' \
  --script2 '$RUN_DIR/tamper-2.txt' --script2-after 'update: exit rc=0' \
  --script-expect 'write: ok' --timeout 600
vgate_assert 05 serial-contains 'update: staged ok version=m115f-b'
vgate_assert 05 serial-contains 'write: ok'
vgate_assert 05 python-archive tools/gate/spec-support/live-os-update.pyar assert-05-python-01

# --- 06 neg: the torn staged set refuses by name ----------------------------
vgate_run 06 -- --profile '$RUN_DIR/prof.virelaivm' --overlay-base '$RUN_DIR/base.img' \
  --apply-update --update-key d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a \
  --timeout 60
vgate_allow_rc 06 1
vgate_assert 06 output-contains 'hash_mismatch'
vgate_assert 06 python-archive tools/gate/spec-support/live-os-update.pyar assert-06-python-01
