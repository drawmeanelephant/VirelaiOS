# live-vlfs-dataroot.spec -- opt-in `/disk` data root: default unchanged, mounted opt-in, remount persistence/cross-volume copy and set-but-absent fallback.
# `data_root=disk` moves only GOSH history, notify history and the fetch download default; SETTINGS.TXT remains on the share as the pointer file.
# The vlfs image is intentionally shared across runs, making the remount leg prove persistence rather than a fresh format.
# Absent-disk fallback is named and falls back to /host without boot failure or silent redirection; history bytes landing on the share are the receipt.
# Host python byte checks include negative evidence: no GOSH-HISTORY.TXT may appear on the share in the mounted leg.

vgate_name live-vlfs-dataroot "M100f (#2311) class-B: opt-in /disk data root on VZ — default, mounted opt-in, remount copy, absent fallback"

vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

# ---------------------------------------------------------------------------
# fixtures and staging

vgate_file script-A1.txt <<'EOF'
exec GOFILES.ELF /host/FM
EOF

vgate_file script-A2.txt <<'EOF'
echo rx-dataroot-default-ok
EOF

vgate_file script-B1.txt <<'EOF'
tabwm
tabwm start
EOF

vgate_file script-B2.txt <<'EOF'
settings set data_root disk
exec GOSELF.ELF
EOF

vgate_file script-B3.txt <<'EOF'
exec GOSH.ELF
EOF

# Run C's first script does double duty: re-set the opt-in (fresh armed
# share), then the remount read-back of run B's persisted history — the
# proof that the write survived a detach/attach boundary.
vgate_file script-C1.txt <<'EOF'
settings set data_root disk
vf cat /disk/GOSH-HISTORY.TXT
exec GOFILES.ELF /host/FM
EOF

vgate_file script-C2.txt <<'EOF'
vf cat /disk/KNOWN.TXT
vf ls /disk
echo rx-dataroot-copy-ok
EOF

vgate_file script-D1.txt <<'EOF'
settings set data_root disk
exec GOSH.ELF
EOF

vgate_file script-D2.txt <<'EOF'
echo rx-dataroot-absent-ok
EOF

vgate_file disk-receipt.expected <<'EOF'
case disk mounted=yes path=SELFTEST/DISK.TXT wrote=441 fsync=0 read=441 match=yes
EOF

vgate_file host-history.expected <<'EOF'
echo hosthist
exit
EOF

vgate_setup_python_archive tools/gate/spec-support/live-vlfs-dataroot.pyar setup-01

# ---------------------------------------------------------------------------
# A: the default boot — no data disk, no data_root row. The volumes view
# still exists, still names /disk, and refuses the absent mount BY NAME.

vgate_run A -- --screen '$RUN_DIR/screen-a' --input --via-virtio \
    --script '$RUN_DIR/script-A1.txt' \
    --input-chords 'v,j,return,q' --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script-A2.txt' --script2-after 'gofiles: close' \
    --script-expect 'rx-dataroot-default-ok' --timeout 120

# 'data-disk: ENABLED' is runner stdout, not guest serial — the in-guest
# evidence for the absent disk is the missing mount marker.
vgate_assert A serial-absent 'vlfs: mounted /disk'
vgate_assert A serial-absent 'data_root'
# M134b (#2760): the volumes root enumerates the kernel mount table — all
# seven rows, each naming its live state; absent rows say not_mounted.
vgate_assert A serial-contains 'gofiles: list / n=7'
vgate_assert A serial-contains 'gofiles: entry host dir'
vgate_assert A serial-contains 'gofiles: entry disk dir'
vgate_assert A serial-contains 'gofiles: entry usb file'
vgate_assert A serial-contains 'gofiles: entry usb4 dir'
vgate_assert A serial-contains 'gofiles: volume host mounted rw'
vgate_assert A serial-contains 'gofiles: volume usb not_mounted'
vgate_assert A serial-contains 'gofiles: volume usb1 not_mounted'
vgate_assert A serial-contains 'gofiles: volume disk not_mounted'
vgate_assert A serial-contains 'gofiles: volume refused disk not_mounted'
vgate_assert A serial-contains 'gofiles: close'
vgate_assert A serial-contains 'gofiles OK'
vgate_assert A serial-absent '[EXC] parking:'

# ---------------------------------------------------------------------------
# B: opt-in + mounted. The seat goes first because GOSELF's window case
# needs one; then the settings row persists, GOSELF drills the volume
# (write/fsync/readback with the receipts on /host), and GOSH's history
# follows the row onto /disk.

vgate_run B -- --screen '$RUN_DIR/screen-b' --via-virtio --input \
    --data-disk '$RUN_DIR/vlfs.img' \
    --script '$RUN_DIR/script-B1.txt' \
    --script2 '$RUN_DIR/script-B2.txt' --script2-after 'tabwm: sidebar-rendered' \
    --script3 '$RUN_DIR/script-B3.txt' --script3-after 'selftest: FAIL n=0' \
    --input-chords 'e,c,h,o,space,d,i,s,k,h,i,s,t,return,e,x,i,t,return' \
    --input-chords-after 'gosh: prompt' \
    --script-expect 'gosh OK' --timeout 300

vgate_assert B output-contains 'data-disk: ENABLED'
vgate_assert B serial-contains 'vlfs: mounted /disk'
vgate_assert B serial-contains 'settings: data_root=disk (persisted)'
vgate_assert B serial-contains 'selftest: case disk pass'
vgate_assert B serial-contains 'selftest: FAIL n=0'
# The movable set moved: GOSH's latched resolve names the volume, and the
# typed line landed there.
vgate_assert B serial-contains 'gosh: data_root=/disk'
vgate_assert B serial-contains 'gosh: line echo diskhist'
vgate_assert B serial-contains 'gosh: line exit'
vgate_assert B serial-absent 'gosh: data_root=disk but /disk not_mounted'
vgate_assert B serial-absent '[EXC] parking:'
# The receipts are the host-readable evidence: byte-exact, on the share.
vgate_assert B share-equals SELFTEST/OUT/file-disk.ok disk-receipt.expected
vgate_assert B share-contains SETTINGS.TXT 'data_root=disk'
vgate_assert B python-archive tools/gate/spec-support/live-vlfs-dataroot.pyar assert-B-python-01

# ---------------------------------------------------------------------------
# C: same image, second boot — the remount proof — then GOFILES copies a
# /host file onto /disk through the volumes view.

vgate_run C -- --screen '$RUN_DIR/screen-c' --via-virtio --input \
    --data-disk '$RUN_DIR/vlfs.img' \
    --script '$RUN_DIR/script-C1.txt' \
    --input-chords 'c,v,j,return,p,q' --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script-C2.txt' --script2-after 'gofiles OK' \
    --script-expect 'rx-dataroot-copy-ok' --timeout 240

vgate_assert C output-contains 'data-disk: ENABLED'
vgate_assert C serial-contains 'vlfs: mounted /disk'
# The remount leg: run B's GOSH-HISTORY.TXT is still the exact body.
vgate_assert C serial-contains 'vf: cat ok bytes=19'
# The volumes view on a mounted boot, and the copy landing. M134b (#2760):
# the row names `mounted rw` — the table's live state and flag bytes.
vgate_assert C serial-contains 'gofiles: list / n=7'
vgate_assert C serial-contains 'gofiles: volume disk mounted rw'
vgate_assert C serial-contains 'gofiles: volume host mounted rw'
vgate_assert C serial-contains 'gofiles: volume usb not_mounted'
vgate_assert C serial-contains 'gofiles: cd /disk'
vgate_assert C serial-contains 'gofiles: list /disk'
vgate_assert C serial-contains 'gofiles: entry SELFTEST dir'
vgate_assert C serial-contains 'gofiles: pasted KNOWN.TXT'
# The copied bytes on the volume, read back by the monitor afterwards.
vgate_assert C serial-contains 'vf: cat ok bytes=56'
vgate_assert C serial-absent '[EXC] parking:'
vgate_assert C python-archive tools/gate/spec-support/live-vlfs-dataroot.pyar assert-C-python-01

# ---------------------------------------------------------------------------
# D: the row is set but the disk is not there — the named fallback runs and
# the payload lands on the share. Boot never fails.

vgate_run D -- --screen '$RUN_DIR/screen-d' --via-virtio --input \
    --script '$RUN_DIR/script-D1.txt' \
    --input-chords 'e,c,h,o,space,h,o,s,t,h,i,s,t,return,e,x,i,t,return' \
    --input-chords-after 'gosh: prompt' \
    --script2 '$RUN_DIR/script-D2.txt' --script2-after 'gosh: close' \
    --script-expect 'rx-dataroot-absent-ok' --timeout 180

vgate_assert D serial-absent 'vlfs: mounted /disk'
vgate_assert D serial-contains 'settings: data_root=disk (persisted)'
vgate_assert D serial-contains 'gosh: data_root=disk but /disk not_mounted; using /host'
vgate_assert D serial-absent 'gosh: data_root=/disk'
vgate_assert D serial-contains 'gosh: line echo hosthist'
vgate_assert D serial-contains 'gosh: close'
# The fallback is to the share: the history file is HERE, byte-exact.
vgate_assert D share-equals GOSH-HISTORY.TXT host-history.expected
vgate_assert D serial-absent '[EXC] parking:'
