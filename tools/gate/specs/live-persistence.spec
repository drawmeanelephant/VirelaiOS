# live-persistence.spec — M115g (#2466): the M115 acceptance journey. One
# minted .virelaivm profile carries the whole arc K=3: a profile'd session
# snapshots itself, suspends itself, resumes, stages a signed OS update,
# applies it, rolls it back — every leg on the SAME bundle. This is the
# receipt M91's persistence exception never had ("the machine keeps
# itself", index #2448).
#
# M221d (#4052) seats iteration 1 for real: the share carries SETTINGS +
# SESSION.TABS + VZRESTORE.WITNESS, the script explicitly seats GOTABWM
# on virtio-gpu after arming input, and the authenticated vsock-input wire
# drives ctrl-shift-3. The seat publishes
# /host/SHOTS/SHOT-<unix>.png before suspend and again after
# --resume, so scanout evidence and vsock-after-restore are both guest-observed
# facts, not host-side inference.
#
# Per iteration k (1..3), five runs on $RUN_DIR/prof.virelaivm:
#   j<k>  — virtio-fs share + vsock ctl. The monitor writes byte-fixtures
#           to BOTH surfaces (/host share + journaled /disk VLFS), loads
#           the clipboard, then `gosnap save J-k` parks a named snapshot
#           on share/SNAPSHOTS/ (pause, save, reply-while-frozen, resume)
#           and GOSH's `suspend` builtin quiesces (VLFS fsync, settings,
#           SUSPEND.MARK seq=k) and asks the host to save — the machine
#           freezes mid-syscall, state lands in saved-state/state.vzsave,
#           the host stops. The snapshot leg rides INSIDE this run: a
#           suspended machine has already stopped (nothing left to ask),
#           and on a Code=12 host a post-resume guest leg never runs —
#           the only honest place to park a checkpoint is while the
#           machine is live.
#   r<k>  — `--resume` restores the saved machine; GOSH records exactly
#           one ctl outcome (the old positive reply contract or the
#           measured cross-process `reply timeout` / `suspend: io_error`
#           boundary), $JRN survives, and the clipboard plus both fixture
#           surfaces read back byte-identical.
#   st<k> — a fresh profile boot stages the signed update: `sysinfo`
#           shows version=dev, GOUPD.ELF writes UPDATE/ to the share.
#   a<k>  — `--apply-update` verifies Ed25519 + manifest, swaps
#           base.img (.prev retained), discards the stale overlay, boots
#           the NEW kernel: sysinfo version=m115g-b.
#   rb<k> — `--rollback-update` swaps .prev back: sysinfo version=dev.
#
# The transport split is the M115 thesis made mechanical: the save legs
# ride --virtio-fs because a custom-virtio share cannot be saved
# (validateSaveRestoreSupport refuses it — M115a); the update legs ride
# --cvc-file because OWNERS.TXT only loads at the queue-5 arming point,
# and GOUPD's `os-update` signing row is app-bound (M97g) — on a
# virtio-fs-only boot the bound credential is unservable by design.
#
# THE NAMED BOUND (M119e): `restoreMachineStateFrom` saturates at
# VZErrorDomain Code=12 on some hosts — the bound live-vz-restore,
# live-vsock-restore, live-suspend-resume and go-snap all pin. Every r<k>
# accepts ONLY the two honest shapes: `SUSPEND-RESUME: restored` + the
# full state transcript (including exactly one named ctl outcome), or
# `restore refused code=12`. A silent boot, any
# other error, or a missing marker fails. Save legs, staging, apply and
# rollback are unaffected by the bound — they run for real everywhere.
#
# HOST PREREQUISITES:
#   bash tools/go/build-gosh.sh    -> .build/go/GOSH.ELF   (ensure-guest-elf)
#   bash tools/go/build-gosnap.sh  -> .build/go/GOSNAP.ELF (hook check)
#   bash tools/go/build-goupd.sh   -> .build/go/GOUPD.ELF  (ensure-guest-elf)
#   zig build                      -> zig-out/bin/* + artifacts/disk.img
#                                   (the "old" payload, gate preamble)

vgate_name live-persistence "M115g #2466: the machine keeps itself — snapshot -> suspend -> resume -> stage -> apply -> rollback, K=3 on one .virelaivm profile; M119e Code=12 bound"
vgate_share none
vgate_runner_flags -Xswiftc -DSPIKE

# The profile is minted INSIDE the setup hook — same shape as
# live-suspend-resume: credentials + all three guest apps land on the
# bundle's own share, devices.share is flipped OFF in config.json so no
# transport auto-arms, and each leg passes its channel by flag —
# --virtio-fs on the save legs, --cvc-file on the update legs (see the
# header note). One share, one SECRETS.TXT carrying both rows: `vsock-ctl`
# (uid_system, app-unbound — the ctl channel credential) and `os-update`
# (slot-70 seed bound to GOUPD.ELF — the update signing key); OWNERS.TXT
# makes GOUPD.ELF uid_system-owned so the bound row is served to it.
# The bundle pins the update trust root itself via config.updatePubkey —
# no --update-key flag anywhere in the journey.
vgate_setup_python_archive tools/gate/spec-support/live-persistence.pyar setup-01

# The minted bundle loads: manifest + members + the patched config read
# back cleanly before any boot leans on them.
vgate_run setup -- --profile '$RUN_DIR/prof.virelaivm' --profile-init --timeout 60
vgate_assert setup output-contains 'profile: loaded'

# --- Iteration 1 -------------------------------------------------------------
vgate_file script-j1.txt <<'EOF'
clip jp-clip-1
write JP-HOST.TXT host-bytes-j1-0123456789abcdef
write /disk/JP-DISK.TXT disk-bytes-j1-0123456789abcdef
vf cat /disk/JP-DISK.TXT
vf cat JP-HOST.TXT
set GOMAXPROCS=1
vsock input
wm
exec GOTABWM.ELF
EOF

vgate_file gosh-exec.txt <<'EOF'
exec GOSH.ELF serial
EOF

vgate_file gosnap-j1.txt <<'EOF'
exec GOSNAP.ELF save J-1
EOF

vgate_run j1 -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' --vsock --vsock-ctl --vsock-input \
  --screen '$RUN_DIR/screen-j1' \
  --input-chords 'ctrl-shift-3' --input-chords-after 'gotabwm: present' \
  --script '$RUN_DIR/script-j1.txt' \
  --script2 '$RUN_DIR/gosnap-j1.txt' --script2-after 'gotabwm: shot saved ' \
  --script3 '$RUN_DIR/gosh-exec.txt' --script3-after 'gosnap: save J-1 ok' \
  --script4 '$RUN_DIR/gosh-sv1.bin' --script4-after 'gosh: attached' \
  --timeout 300
vgate_assert j1 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert j1 serial-contains 'vsock: ready did=0x1053'
vgate_assert j1 output-contains 'VSOCK-CTL: host listener armed port=1209 suspend=armed'
vgate_assert j1 output-contains 'VSOCK-CTL: snapshot=armed restore=armed'
vgate_assert j1 output-contains 'VSOCK-INPUT: host listener armed port=1210'
vgate_assert j1 output-contains 'VSOCK-INPUT: authed'
vgate_assert j1 output-contains 'transport=vsock-input'
vgate_assert j1 serial-contains 'vsock-input: armed port=1210'
vgate_assert j1 serial-contains 'vsock-input: authed'
vgate_assert j1 serial-contains 'gotabwm: restore witness mode'
vgate_assert j1 serial-contains 'gotabwm: settings wm=none'
vgate_assert j1 serial-contains 'gotabwm: session titles=Notes,Calc pin=1,0 active=1'
vgate_assert j1 serial-contains 'gotabwm: present'
vgate_assert j1 serial-contains 'gotabwm: shot saved /host/SHOTS/SHOT-'
vgate_assert j1 serial-contains ' mode=full w=1280 h=720 bytes='
vgate_assert j1 serial-count 'gotabwm: shot saved ' 1
vgate_assert j1 serial-absent 'gotabwm: shot refused'
vgate_assert j1 serial-contains 'vsock-ctl: authed'
vgate_assert j1 serial-count 'vsock-ctl: authed' 2
vgate_assert j1 output-contains 'VSOCK-CTL: snapshot saved J-1.vzsave'
vgate_assert j1 output-contains 'VSOCK-CTL: reply ok=true verb=snapshot'
vgate_assert j1 output-contains 'VSOCK-CTL: snapshot resumed'
vgate_assert j1 serial-contains 'gosnap: save J-1 ok'
vgate_assert j1 serial-contains 'gosh: attached'
vgate_assert j1 serial-contains 'pre-n=11'
vgate_assert j1 serial-contains 'vsock-ctl: suspend quiesce vlfs=synced settings=synced marker=seq=1'
vgate_assert j1 output-contains 'VSOCK-CTL: suspend paused; saving'
vgate_assert j1 output-contains 'VSOCK-CTL: suspend saved state.vzsave'
vgate_assert j1 output-contains 'VSOCK-CTL: reply ok=true verb=suspend'
vgate_assert j1 output-contains 'VSOCK-CTL: suspend stopping'
# Exactly ONE ctl reply is delivered in-guest before the freeze: the
# snapshot's. On the measured macOS 27.3 host the suspend reply is written
# to the host endpoint while the VM is paused, but never reaches the
# frozen guest's posted buffers. Even on a host whose virtio-vsock write
# path is synchronous, the paused guest cannot print it in j1; r1 names
# whichever exact outcome the restore transcript carries.
vgate_assert j1 serial-exact 'vsock-ctl: reply id=1 ok=true' 1
vgate_assert j1 serial-absent 'suspend: ok'
vgate_assert j1 serial-absent '[EXC]'
vgate_assert j1 python-archive tools/gate/spec-support/live-persistence.pyar assert-j1-python-01

vgate_run r1 -- --resume '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' --vsock --vsock-ctl --vsock-input \
  --screen '$RUN_DIR/screen-r1' \
  --input-chords 'ctrl-shift-3' --input-chords-after 'vsock-input: authed' \
  --script-after 'vsock-ctl: closed' --script '$RUN_DIR/gosh-ld1.bin' \
  --script-expect 'gotabwm: shot saved ' --timeout 120
vgate_allow_rc r1 0 1
vgate_assert r1 output-contains 'SUSPEND-RESUME: armed state='
vgate_assert r1 python-archive tools/gate/spec-support/live-persistence.pyar assert-r1-python-01

vgate_file script-stage.txt <<'EOF'
sysinfo
exec GOUPD.ELF stage
EOF

vgate_file script-sysinfo.txt <<'EOF'
sysinfo
EOF

vgate_run st1 -- --profile '$RUN_DIR/prof.virelaivm' --cvc-file '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' \
  --script '$RUN_DIR/script-stage.txt' --script-expect 'update: exit rc=' --timeout 600
vgate_assert st1 serial-contains 'vf: probe 32k ok'
vgate_assert st1 serial-contains 'owners: OWNERS.TXT loaded'
vgate_assert st1 serial-contains 'version=dev'
vgate_assert st1 serial-contains 'update: inputs KERNEL.BIN sha256='
vgate_assert st1 serial-contains 'update: staged ok version=m115g-b'
vgate_assert st1 serial-contains 'update: exit rc=0'
vgate_assert st1 python-archive tools/gate/spec-support/live-persistence.pyar assert-st1-python-01

vgate_run a1 -- --profile '$RUN_DIR/prof.virelaivm' --cvc-file '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' --apply-update \
  --script '$RUN_DIR/script-sysinfo.txt' --script-expect 'uptime:' --timeout 300
vgate_assert a1 output-contains 'apply-update: applied version=m115g-b'
vgate_assert a1 output-contains 'apply-update: overlay reset'
vgate_assert a1 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert a1 serial-contains 'version=m115g-b'
vgate_assert a1 serial-absent 'version=dev'
vgate_assert a1 python-archive tools/gate/spec-support/live-persistence.pyar assert-a1-python-01

vgate_run rb1 -- --profile '$RUN_DIR/prof.virelaivm' --cvc-file '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' --rollback-update \
  --script '$RUN_DIR/script-sysinfo.txt' --script-expect 'uptime:' --timeout 300
vgate_assert rb1 output-contains 'apply-update: rollback restored'
vgate_assert rb1 serial-contains 'version=dev'
vgate_assert rb1 serial-absent 'version=m115g-b'
vgate_assert rb1 python-archive tools/gate/spec-support/live-persistence.pyar assert-rb1-python-01

# --- Iteration 2 -------------------------------------------------------------
vgate_file script-j2.txt <<'EOF'
clip jp-clip-2
write JP-HOST.TXT host-bytes-j2-fedcba9876543210
write /disk/JP-DISK.TXT disk-bytes-j2-fedcba9876543210
vf cat /disk/JP-DISK.TXT
vf cat JP-HOST.TXT
exec GOSNAP.ELF save J-2
EOF

vgate_run j2 -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' --vsock --vsock-ctl \
  --script '$RUN_DIR/script-j2.txt' \
  --script2 '$RUN_DIR/gosh-exec.txt' --script2-after 'gosnap: save J-2 ok' \
  --script3 '$RUN_DIR/gosh-sv2.bin' --script3-after 'gosh: attached' \
  --timeout 300
vgate_assert j2 serial-contains 'vsock: ready did=0x1053'
vgate_assert j2 output-contains 'VSOCK-CTL: host listener armed port=1209 suspend=armed'
vgate_assert j2 output-contains 'VSOCK-CTL: snapshot=armed restore=armed'
vgate_assert j2 serial-count 'vsock-ctl: authed' 2
vgate_assert j2 output-contains 'VSOCK-CTL: snapshot saved J-2.vzsave'
vgate_assert j2 output-contains 'VSOCK-CTL: reply ok=true verb=snapshot'
vgate_assert j2 output-contains 'VSOCK-CTL: snapshot resumed'
vgate_assert j2 serial-contains 'gosnap: save J-2 ok'
vgate_assert j2 serial-contains 'pre-n=12'
vgate_assert j2 serial-contains 'vsock-ctl: suspend quiesce vlfs=synced settings=synced marker=seq=2'
vgate_assert j2 output-contains 'VSOCK-CTL: suspend saved state.vzsave'
vgate_assert j2 output-contains 'VSOCK-CTL: reply ok=true verb=suspend'
vgate_assert j2 serial-exact 'vsock-ctl: reply id=1 ok=true' 1
vgate_assert j2 serial-absent 'suspend: ok'
vgate_assert j2 serial-absent '[EXC]'
vgate_assert j2 python-archive tools/gate/spec-support/live-persistence.pyar assert-j2-python-01

vgate_run r2 -- --resume '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' --vsock --vsock-ctl \
  --script-after 'vsock-ctl: closed' --script '$RUN_DIR/gosh-ld2.bin' \
  --script-expect 'resumed-k2' --timeout 120
vgate_allow_rc r2 0 1
vgate_assert r2 output-contains 'SUSPEND-RESUME: armed state='
vgate_assert r2 python-archive tools/gate/spec-support/live-persistence.pyar assert-r2-python-01

vgate_run st2 -- --profile '$RUN_DIR/prof.virelaivm' --cvc-file '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' \
  --script '$RUN_DIR/script-stage.txt' --script-expect 'update: exit rc=' --timeout 600
vgate_assert st2 serial-contains 'vf: probe 32k ok'
vgate_assert st2 serial-contains 'owners: OWNERS.TXT loaded'
vgate_assert st2 serial-contains 'version=dev'
vgate_assert st2 serial-contains 'update: staged ok version=m115g-b'
vgate_assert st2 serial-contains 'update: exit rc=0'
vgate_assert st2 python-archive tools/gate/spec-support/live-persistence.pyar assert-st2-python-01

vgate_run a2 -- --profile '$RUN_DIR/prof.virelaivm' --cvc-file '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' --apply-update \
  --script '$RUN_DIR/script-sysinfo.txt' --script-expect 'uptime:' --timeout 300
vgate_assert a2 output-contains 'apply-update: applied version=m115g-b'
vgate_assert a2 serial-contains 'version=m115g-b'
vgate_assert a2 serial-absent 'version=dev'
vgate_assert a2 python-archive tools/gate/spec-support/live-persistence.pyar assert-a2-python-01

vgate_run rb2 -- --profile '$RUN_DIR/prof.virelaivm' --cvc-file '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' --rollback-update \
  --script '$RUN_DIR/script-sysinfo.txt' --script-expect 'uptime:' --timeout 300
vgate_assert rb2 output-contains 'apply-update: rollback restored'
vgate_assert rb2 serial-contains 'version=dev'
vgate_assert rb2 serial-absent 'version=m115g-b'
vgate_assert rb2 python-archive tools/gate/spec-support/live-persistence.pyar assert-rb2-python-01

# --- Iteration 3 -------------------------------------------------------------
vgate_file script-j3.txt <<'EOF'
clip jp-clip-3
write JP-HOST.TXT host-bytes-j3-13579bdf02468ace
write /disk/JP-DISK.TXT disk-bytes-j3-13579bdf02468ace
vf cat /disk/JP-DISK.TXT
vf cat JP-HOST.TXT
exec GOSNAP.ELF save J-3
EOF

vgate_run j3 -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' --vsock --vsock-ctl \
  --script '$RUN_DIR/script-j3.txt' \
  --script2 '$RUN_DIR/gosh-exec.txt' --script2-after 'gosnap: save J-3 ok' \
  --script3 '$RUN_DIR/gosh-sv3.bin' --script3-after 'gosh: attached' \
  --timeout 300
vgate_assert j3 serial-contains 'vsock: ready did=0x1053'
vgate_assert j3 output-contains 'VSOCK-CTL: host listener armed port=1209 suspend=armed'
vgate_assert j3 output-contains 'VSOCK-CTL: snapshot=armed restore=armed'
vgate_assert j3 serial-count 'vsock-ctl: authed' 2
vgate_assert j3 output-contains 'VSOCK-CTL: snapshot saved J-3.vzsave'
vgate_assert j3 output-contains 'VSOCK-CTL: reply ok=true verb=snapshot'
vgate_assert j3 output-contains 'VSOCK-CTL: snapshot resumed'
vgate_assert j3 serial-contains 'gosnap: save J-3 ok'
vgate_assert j3 serial-contains 'pre-n=13'
vgate_assert j3 serial-contains 'vsock-ctl: suspend quiesce vlfs=synced settings=synced marker=seq=3'
vgate_assert j3 output-contains 'VSOCK-CTL: suspend saved state.vzsave'
vgate_assert j3 output-contains 'VSOCK-CTL: reply ok=true verb=suspend'
vgate_assert j3 serial-exact 'vsock-ctl: reply id=1 ok=true' 1
vgate_assert j3 serial-absent 'suspend: ok'
vgate_assert j3 serial-absent '[EXC]'
vgate_assert j3 python-archive tools/gate/spec-support/live-persistence.pyar assert-j3-python-01

vgate_run r3 -- --resume '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' --vsock --vsock-ctl \
  --script-after 'vsock-ctl: closed' --script '$RUN_DIR/gosh-ld3.bin' \
  --script-expect 'resumed-k3' --timeout 120
vgate_allow_rc r3 0 1
vgate_assert r3 output-contains 'SUSPEND-RESUME: armed state='
vgate_assert r3 python-archive tools/gate/spec-support/live-persistence.pyar assert-r3-python-01

vgate_run st3 -- --profile '$RUN_DIR/prof.virelaivm' --cvc-file '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' \
  --script '$RUN_DIR/script-stage.txt' --script-expect 'update: exit rc=' --timeout 600
vgate_assert st3 serial-contains 'vf: probe 32k ok'
vgate_assert st3 serial-contains 'owners: OWNERS.TXT loaded'
vgate_assert st3 serial-contains 'version=dev'
vgate_assert st3 serial-contains 'update: staged ok version=m115g-b'
vgate_assert st3 serial-contains 'update: exit rc=0'

vgate_run a3 -- --profile '$RUN_DIR/prof.virelaivm' --cvc-file '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' --apply-update \
  --script '$RUN_DIR/script-sysinfo.txt' --script-expect 'uptime:' --timeout 300
vgate_assert a3 output-contains 'apply-update: applied version=m115g-b'
vgate_assert a3 serial-contains 'version=m115g-b'
vgate_assert a3 serial-absent 'version=dev'
vgate_assert a3 python-archive tools/gate/spec-support/live-persistence.pyar assert-a3-python-01

vgate_run rb3 -- --profile '$RUN_DIR/prof.virelaivm' --cvc-file '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' --rollback-update \
  --script '$RUN_DIR/script-sysinfo.txt' --script-expect 'uptime:' --timeout 300
vgate_assert rb3 output-contains 'apply-update: rollback restored'
vgate_assert rb3 serial-contains 'version=dev'
vgate_assert rb3 serial-absent 'version=m115g-b'
vgate_assert rb3 python-archive tools/gate/spec-support/live-persistence.pyar assert-rb3-python-01
