# live-usb-block.spec — the USB/BOT/SCSI block seam and read-only FAT32 surface.
# The 12 MiB MBR image exists because VZ refuses bare/zeroed images. Partition 2 is deliberately
# non-FAT32 so honest refusal is observed rather than described.
# File reads are byte-exact through the `usb1/<path>` file-table handle; whole-file FNV-1a sums
# cover one-cluster and multi-cluster chains without dumping kilobytes to serial.
# Setup recomputes the pinned checksums and must fail if staged content changes.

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
