# live-os-update.spec — signed OS self-update: stage, wrong-key refusal, apply, rollback, tamper, hash_mismatch negative on real boot media.
# --apply-update verifies Ed25519 signature and every manifest hash before swapping base; old base becomes .prev and stale overlay.asif is discarded.
# `none staged` is required safe outcome because the flag may be carried permanently.
# Signing reuses pinned RFC8032 test seed in os-update slot bound to GOUPD; no new key material.
# Payload is a real second kernel build with version m115f-b, exercising sysinfo labeling and loader kernel pin end to end.
# HOST PREREQUISITES: setup checks GOUPD.ELF and normal zig-out payload build.
# exec-order: stage legs end on driver sentinels printed on every path; sysinfo legs end on uptime tail.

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
