# live-suspend-resume.spec — guest-initiated suspend into a .virelaivm profile and --resume continuation.
# The profile keeps devices.share off because custom-virtio shares cannot be saved; the share rides
# virtio-fs, which is the restore-safe host channel for both credential and data.
# Each save boot writes/checksums both persistence surfaces, loads clipboard state, authenticates
# over vsock, quiesces, then suspends. The host writes the reply while the guest is frozen, so the
# save serial must show authed but never the reply line.
# Each restore must continue the same GOSH syscall mid-flight and prove state by `SUSPEND-RESUME:
# restored`, absent kernel banner, $SRN, clipboard, and matching size/checksums.
# restoreMachineStateFrom may hit the named host bound VZErrorDomain Code=12. Only full restore or
# that exact honest refusal is acceptable; silent reboots, other errors, and missing markers fail.

vgate_name live-suspend-resume "M115d #2463: guest-initiated suspend via virelai-ctl/1 -> profile saved-state; --resume restore; K=3; M119e Code=12 bound"
vgate_share none

# The profile is minted INSIDE the setup hook (hooks precede every run —
# a `--profile-init` gate run would seed nothing). The credential (the
# ADR 0056 pinned vector — ASCII 'a5' x 32) and the guest app land on the
# bundle's own share; devices.share is flipped OFF in config.json so the
# profile boots WITHOUT the cvc-file attachment a save cannot survive —
# the boot runs pass --virtio-fs instead.
vgate_setup_python_archive tools/gate/spec-support/live-suspend-resume.pyar setup-01

# The minted bundle loads: manifest + members + the patched config read
# back cleanly before any boot leans on them.
vgate_run setup -- --profile '$RUN_DIR/prof.virelaivm' --profile-init --timeout 60
vgate_assert setup output-contains 'profile: loaded'

# --- Cycle 1 -----------------------------------------------------------------
vgate_file script-sv1.txt <<'EOF'
clip sr-clip-k1
write SR-HOST.TXT host-bytes-k1-0123456789abcdef
write /disk/SR-DISK.TXT disk-bytes-k1-0123456789abcdef
vf cat /disk/SR-DISK.TXT
vf cat SR-HOST.TXT
exec GOSH.ELF serial
EOF

vgate_run sv1 -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --vsock --vsock-ctl \
  --script '$RUN_DIR/script-sv1.txt' --script2 '$RUN_DIR/gosh-sv1.bin' --script2-after 'gosh: attached' \
  --timeout 120
vgate_assert sv1 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert sv1 serial-contains 'vsock: ready did=0x1053'
vgate_assert sv1 output-contains 'VSOCK-CTL: host listener armed port=1209 suspend=armed'
vgate_assert sv1 serial-contains 'gosh: attached'
vgate_assert sv1 serial-contains 'pre-n=11'
vgate_assert sv1 serial-contains 'vsock-ctl: authed'
vgate_assert sv1 serial-contains 'vsock-ctl: suspend quiesce vlfs=synced settings=synced marker=seq=1'
vgate_assert sv1 output-contains 'VSOCK-CTL: suspend paused; saving'
vgate_assert sv1 output-contains 'VSOCK-CTL: suspend saved state.vzsave'
vgate_assert sv1 output-contains 'VSOCK-CTL: reply ok=true verb=suspend'
vgate_assert sv1 output-contains 'VSOCK-CTL: suspend stopping'
# The guest is frozen inside the syscall: it can NEVER print the reply in
# this run — its first post-restore read is the answer.
vgate_assert sv1 serial-absent 'vsock-ctl: reply'
vgate_assert sv1 serial-absent '[EXC]'
vgate_assert sv1 python-archive tools/gate/spec-support/live-suspend-resume.pyar assert-sv1-python-01

vgate_run ld1 -- --resume '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --vsock --vsock-ctl \
  --script-after 'vsock-ctl: closed' --script '$RUN_DIR/gosh-ld1.bin' \
  --script-expect 'resumed-k1' --timeout 90
vgate_allow_rc ld1 0 1
vgate_assert ld1 output-contains 'SUSPEND-RESUME: armed state='
vgate_assert ld1 python-archive tools/gate/spec-support/live-suspend-resume.pyar assert-ld1-python-01

# --- Cycle 2 -----------------------------------------------------------------
vgate_file script-sv2.txt <<'EOF'
clip sr-clip-k2
write SR-HOST.TXT host-bytes-k2-fedcba9876543210
write /disk/SR-DISK.TXT disk-bytes-k2-fedcba9876543210
vf cat /disk/SR-DISK.TXT
vf cat SR-HOST.TXT
exec GOSH.ELF serial
EOF

vgate_run sv2 -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --vsock --vsock-ctl \
  --script '$RUN_DIR/script-sv2.txt' --script2 '$RUN_DIR/gosh-sv2.bin' --script2-after 'gosh: attached' \
  --timeout 120
vgate_assert sv2 serial-contains 'vsock: ready did=0x1053'
vgate_assert sv2 output-contains 'VSOCK-CTL: host listener armed port=1209 suspend=armed'
vgate_assert sv2 serial-contains 'pre-n=12'
vgate_assert sv2 serial-contains 'vsock-ctl: suspend quiesce vlfs=synced settings=synced marker=seq=2'
vgate_assert sv2 output-contains 'VSOCK-CTL: suspend saved state.vzsave'
vgate_assert sv2 output-contains 'VSOCK-CTL: reply ok=true verb=suspend'
vgate_assert sv2 serial-absent 'vsock-ctl: reply'
vgate_assert sv2 serial-absent '[EXC]'
vgate_assert sv2 python-archive tools/gate/spec-support/live-suspend-resume.pyar assert-sv2-python-01

vgate_run ld2 -- --resume '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --vsock --vsock-ctl \
  --script-after 'vsock-ctl: closed' --script '$RUN_DIR/gosh-ld2.bin' \
  --script-expect 'resumed-k2' --timeout 90
vgate_allow_rc ld2 0 1
vgate_assert ld2 output-contains 'SUSPEND-RESUME: armed state='
vgate_assert ld2 python-archive tools/gate/spec-support/live-suspend-resume.pyar assert-ld2-python-01

# --- Cycle 3 -----------------------------------------------------------------
vgate_file script-sv3.txt <<'EOF'
clip sr-clip-k3
write SR-HOST.TXT host-bytes-k3-13579bdf02468ace
write /disk/SR-DISK.TXT disk-bytes-k3-13579bdf02468ace
vf cat /disk/SR-DISK.TXT
vf cat SR-HOST.TXT
exec GOSH.ELF serial
EOF

vgate_run sv3 -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --vsock --vsock-ctl \
  --script '$RUN_DIR/script-sv3.txt' --script2 '$RUN_DIR/gosh-sv3.bin' --script2-after 'gosh: attached' \
  --timeout 120
vgate_assert sv3 serial-contains 'vsock: ready did=0x1053'
vgate_assert sv3 output-contains 'VSOCK-CTL: host listener armed port=1209 suspend=armed'
vgate_assert sv3 serial-contains 'pre-n=13'
vgate_assert sv3 serial-contains 'vsock-ctl: suspend quiesce vlfs=synced settings=synced marker=seq=3'
vgate_assert sv3 output-contains 'VSOCK-CTL: suspend saved state.vzsave'
vgate_assert sv3 output-contains 'VSOCK-CTL: reply ok=true verb=suspend'
vgate_assert sv3 serial-absent 'vsock-ctl: reply'
vgate_assert sv3 serial-absent '[EXC]'
vgate_assert sv3 python-archive tools/gate/spec-support/live-suspend-resume.pyar assert-sv3-python-01

vgate_run ld3 -- --resume '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --vsock --vsock-ctl \
  --script-after 'vsock-ctl: closed' --script '$RUN_DIR/gosh-ld3.bin' \
  --script-expect 'resumed-k3' --timeout 90
vgate_allow_rc ld3 0 1
vgate_assert ld3 output-contains 'SUSPEND-RESUME: armed state='
vgate_assert ld3 python-archive tools/gate/spec-support/live-suspend-resume.pyar assert-ld3-python-01
