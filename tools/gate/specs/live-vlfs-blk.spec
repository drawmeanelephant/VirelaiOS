# live-vlfs-blk.spec -- virtio-blk data-disk attach, identity, read/write and
# completed FLUSH on real VZ.
# The probe writes only scratch sectors, never live data: the VLFS leg targets
# the journal tail sector and restores it, while the raw-image leg targets the
# final sector. Post-run byte equality proves restore landed and a clean mount
# wrote nothing.
# flush=1 is mandatory because the ordering contract needs a real barrier; a
# device that cannot flush must fail honestly.
# This gate proves attach/identity/RW/completed-FLUSH only. Crash-ordered
# journal replay belongs to the separate kill gate.

vgate_name live-vlfs-blk "M100b (#2307) class-B: virtio-blk RW + --data-disk attach"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_setup_python_archive tools/gate/spec-support/live-vlfs-blk.pyar setup-01

vgate_run 01 -- --data-disk '$RUN_DIR/vlfs.img' --expect 'vlfs-probe: write+readback ok' --timeout 60

vgate_assert 01 output-contains 'data-disk: ENABLED'
vgate_assert 01 serial-contains "id='virelai-vlfs' vlfs"
vgate_assert 01 serial-contains 'not_vlfs_disk'
vgate_assert 01 serial-contains 'disk: 0x0000000000008000 sectors id=virelai-vlfs'
vgate_assert 01 serial-contains 'vlfs-probe: write+readback ok lba=0x000000000000100f flush=1 restored'
vgate_assert 01 serial-contains 'vlfs: mounted /disk'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/live-vlfs-blk.pyar assert-01-python-01

vgate_run 02 -- --data-disk '$RUN_DIR/d.img' --expect 'vlfs-probe: write+readback ok' --timeout 60

vgate_assert 02 output-contains 'data-disk: ENABLED'
vgate_assert 02 serial-contains "id='virelai-vlfs' vlfs"
vgate_assert 02 serial-contains 'not_vlfs_disk'
vgate_assert 02 serial-contains 'disk: 0x0000000000020000 sectors id=virelai-vlfs'
vgate_assert 02 serial-contains 'vlfs-probe: write+readback ok lba=0x000000000001ffff flush=1 restored'
vgate_assert 02 serial-contains 'vlfs: mount refused not_vlfs'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 python-archive tools/gate/spec-support/live-vlfs-blk.pyar assert-02-python-01

# --- M172d (#3037, ADR 0061): the sealed v2 mount -------------------------
#
#   03 — a sealed 16 MiB image (mkfs.vlfs --seal): the runner types the
#     passphrase at the prompt; the volume unseals, mounts, and a write +
#     readback cross the AEAD block layer. serial-absent 'swordfish' is
#     the echo-suppression evidence — the passphrase never hits serial.
#   04 — the same image, five wrong answers: the named wrong-passphrase
#     lines count down, the fifth locks out, the mount refuses sealed,
#     and the boot continues share-only (a shell prompt still arrives).
#   05 — the same image, no input: the 120 s idle budget ends unsealing
#     with the named no-passphrase line — /disk is not mounted and the
#     boot continues share-only.
# What this proves: the prompt's budget/timeout, DEK unwrap, per-block
# AEAD on the live mount path, and share-only continuation — NOT the
# crash/canary surface (M172e owns that) or the v1 journal ordering
# (M100e). Passphrases never appear in any serial output.

vgate_setup_python_archive tools/gate/spec-support/live-vlfs-blk.pyar setup-02

vgate_run 03 -- --data-disk '$RUN_DIR/sealed.img' \
    --script '$RUN_DIR/script-pass.txt' --script-after 'vlfs: sealed — passphrase: ' \
    --script2 '$RUN_DIR/script-sealed.txt' --script2-after 'virelai> ' \
    --script-expect 'sealed-mount-done' --timeout 120

vgate_assert 03 output-contains 'data-disk: ENABLED'
vgate_assert 03 serial-contains 'vlfs: sealed — unsealed'
vgate_assert 03 serial-contains 'vlfs: mounted /disk'
vgate_assert 03 serial-contains 'write: ok (journaled 33 bytes to disk:SEAL.TXT)'
vgate_assert 03 serial-contains 'vf: cat ok bytes=33'
vgate_assert 03 serial-contains 'SEAL.TXT'
vgate_assert 03 serial-absent 'swordfish'
vgate_assert 03 serial-absent 'vlfs: mount refused'
vgate_assert 03 serial-absent '[EXC] parking:'

vgate_run 04 -- --data-disk '$RUN_DIR/sealed2.img' \
    --script '$RUN_DIR/script-wrong.txt' --script-after 'vlfs: sealed — passphrase: ' \
    --script2 '$RUN_DIR/script-lockout.txt' --script2-after 'virelai> ' \
    --script-expect 'sealed-lockout-done' --timeout 120

vgate_assert 04 serial-contains 'vlfs: sealed — wrong passphrase (4 left)'
vgate_assert 04 serial-contains 'vlfs: sealed — wrong passphrase (3 left)'
vgate_assert 04 serial-contains 'vlfs: sealed — wrong passphrase (2 left)'
vgate_assert 04 serial-contains 'vlfs: sealed — wrong passphrase (1 left)'
vgate_assert 04 serial-contains 'vlfs: sealed — locked out, /disk not mounted'
vgate_assert 04 serial-contains 'vlfs: mount refused sealed'
vgate_assert 04 serial-absent 'vlfs: mounted /disk'
vgate_assert 04 serial-absent 'bad-pass-1'
vgate_assert 04 serial-absent '[EXC] parking:'

vgate_run 05 -- --data-disk '$RUN_DIR/sealed3.img' --expect 'virelai> ' --timeout 240

vgate_assert 05 serial-contains 'vlfs: sealed — no passphrase, /disk not mounted'
vgate_assert 05 serial-contains 'vlfs: mount refused sealed'
vgate_assert 05 serial-contains 'virelai> '
vgate_assert 05 serial-absent 'vlfs: mounted /disk'
vgate_assert 05 serial-absent 'vlfs: sealed — unsealed'
vgate_assert 05 serial-absent '[EXC] parking:'

# --- M223b (#4099, ADR 0061 D8): sealed-class secret rows -------------------
# 06 provisions one sealed-class row after unseal; 07 reboots the mutated
# image and proves persistence; 08 boots a bit-copy without unseal and proves
# absence. The plaintext share and ciphertext image are both inspected.
vgate_setup_python_archive tools/gate/spec-support/live-vlfs-blk.pyar setup-03

vgate_setup_python_archive tools/gate/spec-support/live-vlfs-blk.pyar setup-04

vgate_run 06 -- --data-disk '$RUN_DIR/sealed-keychain.img' \
    --script '$RUN_DIR/script-pass.txt' --script-after 'vlfs: sealed — passphrase: ' \
    --script2 '$RUN_DIR/script-provision.txt' --script2-after 'virelai> ' \
    --script-expect 'sealprov: provision rc=' --timeout 120

vgate_assert 06 serial-contains 'vlfs: sealed — unsealed'
vgate_assert 06 serial-contains 'sealprov: provision rc=:0'
vgate_assert 06 serial-absent 'SEALED-CLASS-VALUE'
vgate_assert 06 serial-absent 'swordfish'
vgate_assert 06 python-archive tools/gate/spec-support/live-vlfs-blk.pyar assert-06-python-01

vgate_run 07 -- --data-disk '$RUN_DIR/sealed-keychain-attack.img' \
    --script '$RUN_DIR/script-pass.txt' --script-after 'vlfs: sealed — passphrase: ' \
    --script2 '$RUN_DIR/script-attack.txt' --script2-after 'virelai> ' \
    --script-expect 'sealprov:' --timeout 120

vgate_assert 07 serial-contains 'vlfs: sealed — unsealed'
vgate_assert 07 serial-contains 'sealprov: served'
vgate_assert 07 serial-contains 'sealprov: keychain-read-boundary'
vgate_assert 07 serial-contains 'sealprov: replace-rc=:0'
vgate_assert 07 serial-contains 'sealprov: replacement-bytes-landed'
vgate_assert 07 serial-absent 'sealprov: keychain-plaintext'
vgate_assert 07 serial-absent 'SEALED-CLASS-VALUE'
vgate_assert 07 python-archive tools/gate/spec-support/live-vlfs-blk.pyar assert-07-python-01

vgate_run 08 -- --data-disk '$RUN_DIR/sealed-keychain-attack.img' \
    --script '$RUN_DIR/script-pass.txt' --script-after 'vlfs: sealed — passphrase: ' \
    --script2 '$RUN_DIR/script-probe.txt' --script2-after 'virelai> ' \
    --script-expect 'sealprov:' --timeout 120

vgate_assert 08 serial-contains 'vlfs: sealed — unsealed'
vgate_assert 08 serial-contains 'sealprov: unavailable'
vgate_assert 08 serial-absent 'sealprov: served'
vgate_assert 08 serial-absent 'ATTACKER-VALUE'
vgate_assert 08 serial-absent 'SEALED-CLASS-VALUE'

vgate_run 09 -- --data-disk '$RUN_DIR/sealed-keychain-locked.img' \
    --script '$RUN_DIR/script-wrong.txt' --script-after 'vlfs: sealed — passphrase: ' \
    --script2 '$RUN_DIR/script-lockboot.txt' --script2-after 'virelai> ' \
    --script-expect 'locked-boot-twin-done' --timeout 120

vgate_assert 09 serial-contains 'vlfs: mount refused sealed'
vgate_assert 09 serial-absent 'vlfs: sealed — unsealed'
vgate_assert 09 serial-contains 'sealprov: unavailable'
vgate_assert 09 serial-contains 'sealprov: boot-provision rc=:0'
vgate_assert 09 serial-absent 'sealprov: served'
vgate_assert 09 serial-absent 'SEALED-CLASS-VALUE'
vgate_assert 09 serial-absent 'bad-pass-1'

vgate_run 10 -- --data-disk '$RUN_DIR/sealed-keychain.img' \
    --script '$RUN_DIR/script-pass.txt' --script-after 'vlfs: sealed — passphrase: ' \
    --script2 '$RUN_DIR/script-probe.txt' --script2-after 'virelai> ' \
    --script-expect 'sealprov:' --timeout 120

vgate_assert 10 serial-contains 'vlfs: sealed — unsealed'
vgate_assert 10 serial-contains 'sealprov: unavailable'
vgate_assert 10 serial-absent 'sealprov: served'
vgate_assert 10 serial-absent 'sealprov: wrong-row'
vgate_assert 10 serial-absent 'SEALED-CLASS-VALUE'
