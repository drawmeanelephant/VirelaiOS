# live-verified-boot.spec — verified plus measured boot on the opt-in Secure Boot flags.
# The ok leg independently recomputes both receipt digests and pins serial plus RCPT.TXT to them.
# A tampered loader not enrolled in db must halt before scripts with zero serial bytes; absence is
# the expected evidence. A tampered kernel must produce the named kernel_hash_mismatch in NVRAM.
# ESP write receipts do not survive the discarded ASIF overlay, so the variable-store copy is authoritative.
# The off leg must remain byte-identical userspace behavior with measurement still published;
# measurement is always on and only the firmware anchor is opt-in.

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
