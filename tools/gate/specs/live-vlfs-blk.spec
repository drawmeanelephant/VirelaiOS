# live-vlfs-blk.spec -- M100b (issue #2307, ADR 0050) class-B
#
# gate: the virtio-blk data-disk path on real VZ hardware. The runner's
# --data-disk attaches a second DID-0x1042 function named "virelai-vlfs"
# (blockDeviceIdentifier); the guest collects every blk function pre-exit,
# re-arms post-MMU, names each by VIRTIO_BLK_T_GET_ID, and the boot probe
# writes one sector, FLUSHes, reads it back, and restores. Two legs
# (issue #2381: the probe targets a scratch block, never live data):
#   01 — a VLFS image (golden 16 MiB regions + a seeded journal-tail
#     sector): the probe must pick the last sector of the journal region
#     (LBA 0x100f — journal blocks 2..513, tail sector (2+512)*8-1), the
#     volume must still mount, and the post-run image must be byte-exact:
#     restore lands and a clean mount writes nothing.
#   02 — a raw 64 MiB scratch image (last sector seeded): no valid
#     superblock, so the probe keeps the last-sector target (LBA 0x1ffff)
#     and the mount names its not_vlfs refusal.
# Asserts: both functions identified by name, the vlfs capacity line, and
# the probe marker with a negotiated flush (flush=1 — a device that cannot
# flush fails this gate honestly, since ADR 0050's ordering contract needs
# the barrier, not a hint). What this proves: attach + identity + RW +
# completed-FLUSH on the wire — NOT the journal's crash ordering (M100e
# owns that; a clean run leaves the image byte-untouched by restore).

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
