# live-usb-block.spec -- M43 U3 (issue #1034) + M70f F1 (issue #1458): the
# block-device userland seam and its read-only FAT32 volume surface.
#
# M43 U3: the EL0 app BLKD.BIN opens the file-table `.usb` read-only volume
# (slots 23/24/26), reads 1024 bytes (LBA 0 + LBA 1) through the U2 BOT/SCSI
# driver, and prints the host-staged LBA-1 marker.
#
# M70f F1: the same disk now carries real volumes. The spec proves, in one
# boot, that the guest can (a) walk the MBR and report each slot's FAT32
# geometry, (b) list a volume directory and a subdirectory, (c) read a file
# BYTE-EXACT from EL0 through the `usb1/<path>` file-table handle, and (d)
# refuse honestly when the partition is not a FAT32 volume, the partition does
# not exist, or the name is absent. Two reads carry a whole-file FNV-1a 32:
# `PROBE.TXT` (120 B, one cluster) and `DOCS/NOTE.TXT` (5000 B, three clusters
# 5 -> 6 -> 7), so a multi-cluster chain walk is verified over EVERY byte
# without dumping 5 KB of serial. The pinned checksums are recomputed by the
# setup python below, which fails the run if the staged content ever changes.
#
# The disk image is a 12 MiB MBR-partitioned disk because VZ's sniffer refuses
# a bare/zeroed image; the marker bytes and the file bytes are the byte-exact
# composition proofs. Partition 2 is deliberately a non-FAT32 type (0x83) so
# the "honest refusal" half of the card is observed, not asserted in prose.

vgate_name live-usb-block "M43 U3 + M70f F1: EL0 reads the USB disk raw and through a read-only FAT32 volume"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script.txt <<'EOF'
usb vol
echo rx-usb-vol
usb ls usb1
echo rx-usb-ls
usb ls usb1/DOCS
echo rx-usb-ls-docs
usb cat usb1/PROBE.TXT
echo rx-usb-cat-probe
usb cat usb1/DOCS/NOTE.TXT
echo rx-usb-cat-note
usb cat usb2/PROBE.TXT
echo rx-usb-cat-p2
usb ls usb3
echo rx-usb-ls-p3
usb cat usb1/NOPE.TXT
echo rx-usb-cat-missing
usb cat usb1/DOCS
echo rx-usb-cat-dir
usb ls usb1/PROBE.TXT
echo rx-usb-ls-file
exec BLKD.BIN
echo rx-usb-block
EOF

vgate_setup_python_archive tools/gate/spec-support/live-usb-block.pyar setup-01

# Boot with only the MSD attached; the shell drives the volume surface and then
# exec's the EL0 consumer from the host share. No HID device, so `input: armed`
# must be absent, and the MSD lives on its own controller (M43 U6, [observed]).
vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-after "virelai>" --usb-msd '$RUN_DIR/msd.img' --timeout 240

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'

# --- M70f F1: MBR walk. Three distinct answers, one per line shape. --------
vgate_assert 01 serial-contains 'usb vol: partitions=2'
# The FAT32 volume: geometry straight from the BPB, clamped to the partition.
vgate_assert 01 serial-contains 'usb vol: part=1 boot=1 type=0x0c start_lba=2048 sectors=14336 fat=1 label=USBPROBE cluster_bytes=2048 clusters=3562 root_cluster=2'
# A present partition that is not FAT32 is refused by TYPE, not by a parse error.
vgate_assert 01 serial-contains 'usb vol: part=2 boot=0 type=0x83 start_lba=16384 sectors=4096 fat=0 reason=type'
vgate_assert 01 serial-contains 'usb vol: part=3 absent'
vgate_assert 01 serial-contains 'usb vol: part=4 absent'
vgate_assert 01 serial-contains 'rx-usb-vol'

# --- M70f F1: directory listing (root + subdirectory). ---------------------
vgate_assert 01 serial-contains 'usb ls: vol=1 path=/ label=USBPROBE'
vgate_assert 01 serial-contains 'usb ls: PROBE.TXT size=120 dir=0 cluster=3 attr=0x20'
vgate_assert 01 serial-contains 'usb ls: DOCS size=0 dir=1 cluster=4 attr=0x10'
# The volume-label entry is metadata, not a file: exactly two root entries.
vgate_assert 01 serial-contains 'usb ls: entries=2 broken=0'
vgate_assert 01 serial-contains 'rx-usb-ls'
vgate_assert 01 serial-contains 'usb ls: vol=1 path=DOCS label=USBPROBE'
vgate_assert 01 serial-contains 'usb ls: NOTE.TXT size=5000 dir=0 cluster=5 attr=0x20'
# `.` and `..` are skipped, so the subdirectory lists exactly one entry.
vgate_assert 01 serial-contains 'usb ls: entries=1 broken=0'
vgate_assert 01 serial-contains 'rx-usb-ls-docs'

# --- M70f F1: byte-exact reads, whole-file checksums. ----------------------
vgate_assert 01 serial-contains 'usb cat: vol=1 path=PROBE.TXT size=120'
vgate_assert 01 serial-contains 'usb-bulk-probe'
vgate_assert 01 serial-contains 'usb cat: read=120 sum=0x00000000133d22a5 printed=120 of 120 broken=0 capped=0'
vgate_assert 01 serial-contains 'rx-usb-cat-probe'
# 5000 bytes across clusters 5 -> 6 -> 7: the checksum covers every byte, so a
# bounded print still proves the whole chain was walked correctly.
vgate_assert 01 serial-contains 'usb cat: vol=1 path=DOCS/NOTE.TXT size=5000'
vgate_assert 01 serial-contains 'fatchain-0000'
vgate_assert 01 serial-contains 'fatchain-0017'
vgate_assert 01 serial-contains 'usb cat: read=5000 sum=0x0000000052e785f5 printed=256 of 5000 broken=0 capped=0'
vgate_assert 01 serial-contains 'rx-usb-cat-note'

# --- M70f F1: the honest refusals (observed, not asserted in prose). -------
vgate_assert 01 serial-contains 'usb: partition 2 is not a readable FAT32 volume (not-fat32)'
vgate_assert 01 serial-contains 'rx-usb-cat-p2'
vgate_assert 01 serial-contains 'usb: no such MBR partition'
vgate_assert 01 serial-contains 'rx-usb-ls-p3'
vgate_assert 01 serial-contains 'usb cat: not found'
vgate_assert 01 serial-contains 'rx-usb-cat-missing'
vgate_assert 01 serial-contains 'usb cat: is a directory (use `usb ls`)'
vgate_assert 01 serial-contains 'rx-usb-cat-dir'
vgate_assert 01 serial-contains 'usb ls: is a file (use `usb cat`)'
vgate_assert 01 serial-contains 'rx-usb-ls-file'
# A refusal is never a trap, and no volume path may fall through to the share.
vgate_assert 01 serial-absent '[EXC] parking:'

# --- M43 U3: the raw `.usb` device, unchanged (the regression proof). ------
vgate_assert 01 serial-contains 'exec: loaded BLKD.BIN size='
vgate_assert 01 serial-contains 'blkd: pattern=M43USBMSDPROBE'
vgate_assert 01 serial-contains 'blkd: done'
# --- M70f F1: the same app reading the volume through the file table. ------
vgate_assert 01 serial-contains 'blkd: fat=usb-bulk-probe'
vgate_assert 01 serial-contains 'blkd: fat-eof=1'
vgate_assert 01 serial-contains 'rx-usb-block'
vgate_assert 01 serial-absent 'blkd: open failed'
vgate_assert 01 serial-absent 'blkd: vol open failed'
vgate_assert 01 serial-absent 'blkd: fat short read'
vgate_assert 01 serial-absent 'blkd: fat not eof'
vgate_assert 01 serial-absent 'input: armed'
vgate_assert 01 serial-absent '[EXC] parking:'
