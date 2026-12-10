# live-verified-boot -- M113b (#2418, ADR 0054 Part I): verified + measured
# boot on the new opt-in runner flag family.
#
# exec-order: assert-proven -- all runs boot independent VMs with private
# --vars stores; tamper legs halt before any script runs (their serial is
# empty by definition, asserted), so nothing orders on another run.
#
# Four legs:
#   ok              -- the canonical image boots under Secure Boot with its
#                      Authenticode digest enrolled in db; the host
#                      recomputes BOTH receipt digests independently
#                      (Authenticode of the extracted BOOTAA64.EFI, raw
#                      SHA-256 of KERNEL.BIN) and pins the serial lines +
#                      the RCPT.TXT share file to them.
#   tampered-loader -- one flipped byte in BOOTAA64.EFI, digest NOT in db:
#                      the firmware refuses the image — VM halts with zero
#                      serial bytes and no receipt (the M113a probe's
#                      observed refusal shape, now gated under the flag).
#   tampered-kernel -- canonical BOOTAA64.EFI, one flipped byte in
#                      KERNEL.BIN: the loader's pin check fires — the named
#                      refusal `kernel_hash_mismatch` lands in the per-run
#                      variable store (the ESP \REFUSED.TXT receipt is
#                      written too, but ESP writes die in the discarded
#                      ASIF overlay, so the NVRAM copy is the assertion).
#   off             -- NO --secure-boot flags: the byte-identical path —
#                      the same store-open code as every spec, the boot
#                      reaches userspace, and the measured chain receipt
#                      still publishes (measurement is always on; the
#                      firmware anchor is the opt-in part).

vgate_name live-verified-boot "verified+measured boot: db-pinned loader, pinned KERNEL.BIN, chain receipt"
vgate_share arm
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file boot.txt <<'EOF'
echo vboot-rcpt-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/live-verified-boot.pyar setup-01

# --- leg ok: enrolled digest boots, receipt cross-checked -------------------
vgate_run ok -- --secure-boot --secure-boot-pk '$RUN_DIR/pk.der' \
    --secure-boot-db-efi '$RUN_DIR/BOOTAA64.EFI' \
    --script '$RUN_DIR/boot.txt' --script-after 'tasks user-el0 exited status=7' \
    --script-expect 'vboot-rcpt-ok' --timeout 90

vgate_assert ok serial-contains 'RCPT stage=loader sha256='
vgate_assert ok serial-contains 'RCPT stage=kernel sha256='
vgate_assert ok serial-count 'verdict=measured' 2
vgate_assert ok serial-contains 'vboot-rcpt-ok'
vgate_assert ok share-contains RCPT.TXT 'RCPT stage=loader sha256='
vgate_assert ok share-contains RCPT.TXT 'RCPT stage=kernel sha256='
vgate_assert ok output-contains 'secure-boot: enabled'
vgate_assert ok output-contains 'authenticode('
# The host is the verifier (ADR 0054 D4): recompute both digests from the
# bytes the image carried and pin every published copy to them. The serial
# lines and RCPT.TXT must carry the same two lines byte-for-byte.
vgate_assert ok python-archive tools/gate/spec-support/live-verified-boot.pyar assert-ok-python-01

# --- leg tampered-loader: firmware refusal, nothing runs --------------------
vgate_run tampered-loader -- --overlay-base '$RUN_DIR/tampered-loader.img' \
    --secure-boot --secure-boot-pk '$RUN_DIR/pk.der' \
    --secure-boot-db-efi '$RUN_DIR/BOOTAA64.EFI' \
    --script '$RUN_DIR/boot.txt' --script-after 'tasks user-el0 exited status=7' \
    --script-expect 'vboot-rcpt-ok' --timeout 60
vgate_allow_rc tampered-loader 1

# Zero serial, zero receipt — the firmware never lets a byte of guest code
# run (the probe's observed refusal shape).
vgate_assert tampered-loader capture-empty vm-serial-tampered-loader.log
vgate_assert tampered-loader output-contains 'secure-boot: enabled'
vgate_assert tampered-loader python-archive tools/gate/spec-support/live-verified-boot.pyar assert-tampered-loader-python-01

# --- leg tampered-kernel: the loader refuses by name ------------------------
vgate_run tampered-kernel -- --overlay-base '$RUN_DIR/tampered-kernel.img' \
    --secure-boot --secure-boot-pk '$RUN_DIR/pk.der' \
    --secure-boot-db-efi '$RUN_DIR/BOOTAA64.EFI' \
    --script '$RUN_DIR/boot.txt' --script-after 'tasks user-el0 exited status=7' \
    --script-expect 'vboot-rcpt-ok' --timeout 60
vgate_allow_rc tampered-kernel 1

# The loader passed Secure Boot (its digest is in db), read KERNEL.BIN,
# found the hash mismatch, and refused BY NAME. The refusal lands in the
# NVRAM variable `VirelaiBoot` = `refused=kernel_hash_mismatch` inside the
# per-run variable store — byte-scan the store, UTF-16 name and all.
vgate_assert tampered-kernel python-archive tools/gate/spec-support/live-verified-boot.pyar assert-tampered-kernel-python-01

# --- leg off: no flags, the byte-identical path ----------------------------
vgate_run off -- --script '$RUN_DIR/boot.txt' \
    --script-after 'tasks user-el0 exited status=7' \
    --script-expect 'vboot-rcpt-ok' --timeout 90

# Boot unchanged: userspace reached, the script ran to its marker. The
# measured chain receipt still publishes — measurement is always on.
vgate_assert off serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert off serial-contains 'tasks user-el0 exited status=7'
vgate_assert off serial-contains 'vboot-rcpt-ok'
vgate_assert off serial-contains 'RCPT stage=loader sha256='
vgate_assert off serial-contains 'RCPT stage=kernel sha256='
vgate_assert off serial-count 'verdict=measured' 2
vgate_assert off share-contains RCPT.TXT 'verdict=measured'
vgate_assert off python-archive tools/gate/spec-support/live-verified-boot.pyar assert-off-python-01
