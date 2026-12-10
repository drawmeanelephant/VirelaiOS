# live-session-ux.spec — M120f (#2563): the M120 acceptance journey. One
# minted .virelaivm profile carries the session-UX arc K=3: tab re-exec
# across reboot, a windowed GOSNAP save, Machine-menu snapshot + suspend
# dispatched down the HostCommand bus, --resume continuing the suspended
# machine, the postmortem drawer's forced-failure open, and a guest-staged
# signed update turned into a bus apply + rollback.
#
# Per iteration k (1..3), seven runs on $RUN_DIR/prof.virelaivm:
#   t<k>  — seat boot on the save-capable posture: NOTE.ELF opens a tab,
#           SESSION.TABS records it; the update verbs receipt `disabled`
#           (the nothing-staged, no-.prev baseline).
#   u<k>  — the next boot re-execs the saved row (session reexec n=1, live
#           window ids < 0x100); a BARE GOSNAP.ELF opens its tabapp window
#           and an argv `save UX-k` lands under SNAPSHOTS/ — both M120d
#           surfaces.
#   s<k>  — GOSH attaches, the bus `snapshot` verb parks
#           menu-<stamp>.vzsave while the session is live, then parks on
#           `sleep 30` with the post-restore probe queued in the serial
#           RX buffer, and the bus `suspend` verb freezes the machine
#           mid-sleep.
#   r<k>  — `--resume` restores the suspended machine: GOSH's sleep ends,
#           the queued probe executes (`clip` + `vf cat` read pre-suspend
#           bytes), `ux-r<k>-done` lands — or the M119e Code=12 bound.
#   f<k>  — the failure surface: `shutdown` powers the VM off mid-run; the
#           postmortem card opens the inspector drawer (open=1) and the
#           screenshot verb routes into <share>/CAPTURES/ (saved=1).
#   st<k> — a cvc boot stages the signed update (GOUPD.ELF writes UPDATE/
#           to the share), then the bus `apply-update` verb verifies it
#           and swaps the private base — its `performed` outcome is the
#           banner's stagedUpdate truth proven at dispatch.
#   g<k>  — boots the APPLIED base (sysinfo version=m120f-b is the swap's
#           end-to-end proof), then the bus `rollback-update` verb swaps
#           .prev back — iteration k+1's st sees version=dev again.
#
# FIXED LEG (was KNOWN-OPEN): the bus `apply-update` verb receipted
# `performed`/`applied version=m120f-b` yet the private base was never
# swapped — the harness prepends its own --overlay-base before the
# leg's (tools/lib/gate-run.sh GATE_RUNNER_ARGS), the runner's flag
# loop resolves repeats LAST-wins, and the model read the FIRST match,
# so the swap landed on the shared artifacts/disk.img instead of the
# leg's base. Fixed in HostMachineModel (#2560's files); the file-level
# and next-boot asserts below pin the honest behavior.
#
# The transport split mirrors live-persistence: save-capable legs ride
# --virtio-fs (a custom-virtio share cannot be saved), update legs ride
# --cvc-file because OWNERS.TXT only loads at the queue-5 arming point and
# GOUPD's `os-update` signing row is app-bound. THE NAMED BOUND (M119e):
# `restoreMachineStateFrom` saturates at VZErrorDomain Code=12 on some
# hosts — every r<k> accepts ONLY `SUSPEND-RESUME: restored` + the full
# transcript or `restore refused code=12`.
#
# HOST PREREQUISITES:
#   zig build                         -> zig-out/bin/* + artifacts/disk.img
#   (gate preamble; guest ELFs are ensure-check'd by the setup hook)
#
# exec-order: intentional -- s<k> launches the seat and GOSH, then ends
#             through the suspended-teardown path, never on a script
#             marker (same shape as live-host-ui run 07).

vgate_name live-session-ux "M120f #2563: the session-UX journey — tab re-exec, windowed GOSNAP, bus snapshot+suspend, --resume, postmortem drawer, staged-update apply+rollback; K=3 on one .virelaivm; M119e bound"
vgate_share none
vgate_runner_flags -Xswiftc -DSPIKE

# The profile is minted INSIDE the setup hook — the live-persistence
# shape: all five guest apps land on the bundle's own share,
# devices.share is flipped OFF in config.json so no transport auto-arms,
# and each leg passes its channel by flag (--virtio-fs on the
# save-capable legs, --cvc-file on the update legs). One SECRETS.TXT
# carries the single row this journey serves: `os-update` (slot-70 seed
# bound to GOUPD.ELF — the update signing key); OWNERS.TXT makes
# GOUPD.ELF uid_system-owned so the bound row is served to it. The
# bundle pins the update trust root itself via config.updatePubkey.
# SETTINGS.TXT pins wm=none — the seat is always an explicit exec, never
# the autostart path.
vgate_setup_python_archive tools/gate/spec-support/live-session-ux.pyar setup-01

# The minted bundle loads: manifest + members + the patched config read
# back cleanly before any boot leans on them.
vgate_run setup -- --profile '$RUN_DIR/prof.virelaivm' --profile-init --timeout 60
vgate_assert setup output-contains 'profile: loaded'

# --- Iteration 1 -------------------------------------------------------------

# t1: a fresh seat, one NOTE tab, SESSION.TABS records it. The update
# verbs' `disabled` receipts are the journey's nothing-staged baseline —
# the same posture read the banner's isHidden takes.
vgate_file script-t1.txt <<'EOF'
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF
vgate_file script-t1b.txt <<'EOF'
exec NOTE.ELF
EOF
vgate_file script-t1c.txt <<'EOF'
echo ux-t1-done
EOF

# The NOTE exec arms on 'gotabwm: serving' — the live loop's first
# serviceRPC — never on 'gotabwm: win focus': the focus probe sits inside
# runWindowPhase, ahead of the mailbox serving, so a declare launched there
# can out-wait its 8-tick ack budget while the seat is still mid-probe
# (observed t3 flake: 'not-tab-aware' + a late 'session write n=1'). The
# done-echo arms on 'note: ready' — the app's own post-declare marker —
# for the same reason: the write lands inside the SERVE, before the reply
# reaches NOTE, so an earlier arming could end the run while the ack-bound
# 'note: tab-aware' print was still tick-parked.
vgate_run t1 -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' --screen '$RUN_DIR/screen-t1' \
  --script '$RUN_DIR/script-t1.txt' \
  --script2 '$RUN_DIR/script-t1b.txt' --script2-after 'gotabwm: serving' \
  --script3 '$RUN_DIR/script-t1c.txt' --script3-after 'note: ready' \
  --host-cmd-after 'virelai> :apply-update' \
  --script-expect 'ux-t1-done' --timeout 180
vgate_assert t1 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert t1 serial-contains 'gotabwm: registered'
vgate_assert t1 serial-contains 'exec: loaded NOTE.ELF'
vgate_assert t1 serial-contains 'note: tab-aware (full-viewport)'
vgate_assert t1 serial-contains 'gotabwm: session write n=1'
vgate_assert t1 output-contains 'host-ui: cmd=apply-update vm=1 state=disabled staged=0'
vgate_assert t1 serial-absent '[EXC]'
vgate_assert t1 python-archive tools/gate/spec-support/live-session-ux.pyar assert-t1-python-01

# u1: the next boot re-execs the saved row — a live NOTE tab, not a
# corpse — then a BARE GOSNAP.ELF opens its windowed surface and an argv
# save parks UX-1 under SNAPSHOTS/.
vgate_file script-u1.txt <<'EOF'
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF
vgate_file script-u1b.txt <<'EOF'
exec GOSNAP.ELF
EOF
vgate_file script-u1c.txt <<'EOF'
exec GOSNAP.ELF save UX-1
EOF

vgate_run u1 -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' --vsock --vsock-ctl --screen '$RUN_DIR/screen-u1' \
  --script '$RUN_DIR/script-u1.txt' \
  --script2 '$RUN_DIR/script-u1b.txt' --script2-after 'gotabwm: session live n=1' \
  --script3 '$RUN_DIR/script-u1c.txt' --script3-after 'gosnap: ready n=' \
  --script-expect 'gosnap: save UX-1 ok' --script-expect-tail 6 --timeout 300
vgate_assert u1 serial-contains 'gotabwm: session load n=1 mode=restore'
vgate_assert u1 serial-contains 'gotabwm: session titles='
vgate_assert u1 serial-contains 'gotabwm: session reexec n=1'
vgate_assert u1 serial-contains 'gotabwm: session exec NOTE.ELF'
vgate_assert u1 serial-contains 'gotabwm: session live n=1'
vgate_assert u1 serial-contains 'note: tab-aware (full-viewport)'
vgate_assert u1 serial-contains 'gosnap: open id='
vgate_assert u1 serial-contains 'gosnap: declare accepted'
vgate_assert u1 serial-contains 'gosnap: present'
vgate_assert u1 serial-contains 'gosnap: ready n='
vgate_assert u1 serial-contains 'gosnap: save UX-1 ok'
vgate_assert u1 serial-contains 'gosnap: snap name=UX-1 bytes='
vgate_assert u1 serial-contains 'gosnap: ls n='
vgate_assert u1 serial-absent '[EXC]'
vgate_assert u1 python-archive tools/gate/spec-support/live-session-ux.pyar assert-u1-python-01

# s1: the seat restores both rows; the bus `snapshot` parks a menu save
# while the session is live; GOSH attaches and parks on `sleep 30` with
# the post-restore probe queued in the serial RX buffer; the bus
# `suspend` freezes the machine mid-sleep.
vgate_file script-s1.txt <<'EOF'
clip ux-clip-k1
write UX-PROOF.TXT ux-bytes-k1-0123456789abcdef
vf cat UX-PROOF.TXT
exec GOSH.ELF serial
EOF
vgate_file script-s1b.txt <<'EOF'
exec GOSH.ELF serial
EOF

vgate_run s1 -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' --screen '$RUN_DIR/screen-s1' \
  --script '$RUN_DIR/script-s1.txt' \
  --script3 '$RUN_DIR/gosh-q1.bin' --script3-after 'gosh: attached' --script3-delay 12 \
  --host-cmd-after 'gosh: attached:snapshot' \
  --host-cmd-after 'ux-s1-park:suspend' \
  --script-expect '__UX_S1_SUSPENDED__' --timeout 300
vgate_assert s1 serial-contains 'gosh: attached'
vgate_assert s1 output-contains 'host-ui: cmd=snapshot vm=1 state=performed'
vgate_assert s1 output-contains 'host-machine: snapshot saved menu-'
vgate_assert s1 output-contains 'host-ui: cmd=suspend vm=1 state=performed'
vgate_assert s1 output-contains 'host-machine: suspend saved; run stopping'
vgate_assert s1 output-contains 'VSOCK-CTL: suspend saved state.vzsave'
vgate_assert s1 serial-absent '[EXC]'
vgate_assert s1 python-archive tools/gate/spec-support/live-session-ux.pyar assert-s1-python-01

# r1: --resume continues the suspended machine. The probe queued in
# GOSH's RX buffer pre-freeze executes on the far side: clipboard and
# share bytes read back. The M119e bound accepts only the two honest
# shapes.
vgate_run r1 -- --resume '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' --screen '$RUN_DIR/screen-r1' \
  --script '$RUN_DIR/noop.txt' --script-after '__UX_R1_ARM__' \
  --script-expect 'ux-r1-done' --timeout 150
vgate_allow_rc r1 0 1
vgate_assert r1 output-contains 'SUSPEND-RESUME: armed state='
vgate_assert r1 python-archive tools/gate/spec-support/live-session-ux.pyar assert-r1-python-01

# f1: the failure surface — `shutdown` powers the VM off mid-run; the
# postmortem card opens the drawer model (open=1) and the screenshot
# verb's PNG routes into <share>/CAPTURES/ (saved=1, file=<name>).
vgate_file script-f1.txt <<'EOF'
shutdown
EOF

vgate_run f1 -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' --screen '$RUN_DIR/screen-f1' \
  --script '$RUN_DIR/script-f1.txt' \
  --host-cmd-after 'VirelaiOS kernel has seized control.:screenshot' \
  --script-expect '__UX_F1_NEVER__' --timeout 90
vgate_allow_rc f1 1
vgate_assert f1 serial-echo shutdown
vgate_assert f1 output-contains 'host-ui: cmd=screenshot vm=1 state=performed saved=1 file=screen-f1-hostui-1.png'
vgate_assert f1 output-contains 'host-cap: saved '
vgate_assert f1 output-contains 'host-inspector: postmortem ending=stopped'
vgate_assert f1 output-contains 'open=1'
vgate_assert f1 output-contains 'VM ended before the expected transcript'
vgate_assert f1 snapshot-archive 'prof.virelaivm/share/CAPTURES/screen-f1-hostui-*' tools/gate/spec-support/live-session-ux.pyar assert-f1-snapshot-01

# st1: a cvc boot stages the signed update; the bus `apply-update` verb —
# enabled because the banner's stagedUpdate truth just became real —
# verifies the set and swaps the private base mid-run.
vgate_file script-st1.txt <<'EOF'
sysinfo
exec GOUPD.ELF stage
EOF

vgate_run st1 -- --profile '$RUN_DIR/prof.virelaivm' --cvc-file '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' \
  --script '$RUN_DIR/script-st1.txt' \
  --host-cmd-after 'update: staged ok:apply-update' \
  --script-expect 'update: exit rc=' --timeout 600
vgate_assert st1 serial-contains 'vf: probe 32k ok'
vgate_assert st1 serial-contains 'owners: OWNERS.TXT loaded'
vgate_assert st1 serial-contains 'version=dev'
vgate_assert st1 serial-contains 'update: inputs KERNEL.BIN sha256='
vgate_assert st1 serial-contains 'update: staged ok version=m120f-b'
vgate_assert st1 serial-contains 'update: exit rc=0'
vgate_assert st1 output-contains 'host-ui: cmd=apply-update vm=1 state=performed'
vgate_assert st1 output-contains 'host-machine: applied version=m120f-b image=OS.IMG'
vgate_assert st1 python-archive tools/gate/spec-support/live-session-ux.pyar assert-st1-python-01

# g1: the next boot runs the APPLIED base — sysinfo's version=m120f-b is
# the swap's end-to-end proof — and the bus `rollback-update` verb swaps
# .prev back so the arc can repeat.
vgate_file script-g1.txt <<'EOF'
sysinfo
echo g1-go
EOF
vgate_file script-g1b.txt <<'EOF'
echo ux-g1-done
EOF

vgate_run g1 -- --profile '$RUN_DIR/prof.virelaivm' --cvc-file '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' \
  --script '$RUN_DIR/script-g1.txt' \
  --script2 '$RUN_DIR/script-g1b.txt' --script2-after 'g1-go' --script2-delay 4 \
  --host-cmd-after 'g1-go:rollback-update' \
  --script-expect 'ux-g1-done' --timeout 180
vgate_assert g1 serial-contains 'version=m120f-b'
vgate_assert g1 serial-absent 'version=dev'
vgate_assert g1 output-contains 'host-ui: cmd=rollback-update vm=1 state=performed'
vgate_assert g1 output-contains 'host-machine: rollback restored sha256='
vgate_assert g1 serial-absent '[EXC]'
vgate_assert g1 python-archive tools/gate/spec-support/live-session-ux.pyar assert-g1-python-01

# --- Iteration 2 -------------------------------------------------------------

vgate_file script-t2.txt <<'EOF'
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF
vgate_file script-t2b.txt <<'EOF'
exec NOTE.ELF
EOF
vgate_file script-t2c.txt <<'EOF'
echo ux-t2-done
EOF

vgate_run t2 -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' --screen '$RUN_DIR/screen-t2' \
  --script '$RUN_DIR/script-t2.txt' \
  --script2 '$RUN_DIR/script-t2b.txt' --script2-after 'gotabwm: serving' \
  --script3 '$RUN_DIR/script-t2c.txt' --script3-after 'note: ready' \
  --host-cmd-after 'virelai> :apply-update' \
  --script-expect 'ux-t2-done' --timeout 180
vgate_assert t2 serial-contains 'gotabwm: session write n=1'
vgate_assert t2 serial-contains 'note: tab-aware (full-viewport)'
vgate_assert t2 output-contains 'host-ui: cmd=apply-update vm=1 state=disabled staged=0'
vgate_assert t2 serial-absent '[EXC]'
vgate_assert t2 python-archive tools/gate/spec-support/live-session-ux.pyar assert-t2-python-01

vgate_file script-u2.txt <<'EOF'
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF
vgate_file script-u2b.txt <<'EOF'
exec GOSNAP.ELF
EOF
vgate_file script-u2c.txt <<'EOF'
exec GOSNAP.ELF save UX-2
EOF

vgate_run u2 -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' --vsock --vsock-ctl --screen '$RUN_DIR/screen-u2' \
  --script '$RUN_DIR/script-u2.txt' \
  --script2 '$RUN_DIR/script-u2b.txt' --script2-after 'gotabwm: session live n=1' \
  --script3 '$RUN_DIR/script-u2c.txt' --script3-after 'gosnap: ready n=' \
  --script-expect 'gosnap: save UX-2 ok' --script-expect-tail 6 --timeout 300
vgate_assert u2 serial-contains 'gotabwm: session load n=1 mode=restore'
vgate_assert u2 serial-contains 'gotabwm: session reexec n=1'
vgate_assert u2 serial-contains 'gotabwm: session exec NOTE.ELF'
vgate_assert u2 serial-contains 'gotabwm: session live n=1'
vgate_assert u2 serial-contains 'gosnap: open id='
vgate_assert u2 serial-contains 'gosnap: present'
vgate_assert u2 serial-contains 'gosnap: ready n='
vgate_assert u2 serial-contains 'gosnap: save UX-2 ok'
vgate_assert u2 serial-contains 'gosnap: snap name=UX-2 bytes='
vgate_assert u2 serial-absent '[EXC]'
vgate_assert u2 python-archive tools/gate/spec-support/live-session-ux.pyar assert-u2-python-01

vgate_file script-s2.txt <<'EOF'
clip ux-clip-k2
write UX-PROOF.TXT ux-bytes-k2-fedcba9876543210
vf cat UX-PROOF.TXT
exec GOSH.ELF serial
EOF
vgate_file script-s2b.txt <<'EOF'
exec GOSH.ELF serial
EOF

vgate_run s2 -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' --screen '$RUN_DIR/screen-s2' \
  --script '$RUN_DIR/script-s2.txt' \
  --script3 '$RUN_DIR/gosh-q2.bin' --script3-after 'gosh: attached' --script3-delay 12 \
  --host-cmd-after 'gosh: attached:snapshot' \
  --host-cmd-after 'ux-s2-park:suspend' \
  --script-expect '__UX_S2_SUSPENDED__' --timeout 300
vgate_assert s2 serial-contains 'gosh: attached'
vgate_assert s2 output-contains 'host-ui: cmd=snapshot vm=1 state=performed'
vgate_assert s2 output-contains 'host-machine: snapshot saved menu-'
vgate_assert s2 output-contains 'host-ui: cmd=suspend vm=1 state=performed'
vgate_assert s2 output-contains 'host-machine: suspend saved; run stopping'
vgate_assert s2 output-contains 'VSOCK-CTL: suspend saved state.vzsave'
vgate_assert s2 serial-absent '[EXC]'
vgate_assert s2 python-archive tools/gate/spec-support/live-session-ux.pyar assert-s2-python-01

vgate_run r2 -- --resume '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' --screen '$RUN_DIR/screen-r2' \
  --script '$RUN_DIR/noop.txt' --script-after '__UX_R2_ARM__' \
  --script-expect 'ux-r2-done' --timeout 150
vgate_allow_rc r2 0 1
vgate_assert r2 output-contains 'SUSPEND-RESUME: armed state='
vgate_assert r2 python-archive tools/gate/spec-support/live-session-ux.pyar assert-r2-python-01

vgate_file script-f2.txt <<'EOF'
shutdown
EOF

vgate_run f2 -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' --screen '$RUN_DIR/screen-f2' \
  --script '$RUN_DIR/script-f2.txt' \
  --host-cmd-after 'VirelaiOS kernel has seized control.:screenshot' \
  --script-expect '__UX_F2_NEVER__' --timeout 90
vgate_allow_rc f2 1
vgate_assert f2 serial-echo shutdown
vgate_assert f2 output-contains 'host-ui: cmd=screenshot vm=1 state=performed saved=1 file=screen-f2-hostui-1.png'
vgate_assert f2 output-contains 'host-cap: saved '
vgate_assert f2 output-contains 'host-inspector: postmortem ending=stopped'
vgate_assert f2 output-contains 'open=1'
vgate_assert f2 output-contains 'VM ended before the expected transcript'
vgate_assert f2 snapshot-archive 'prof.virelaivm/share/CAPTURES/screen-f2-hostui-*' tools/gate/spec-support/live-session-ux.pyar assert-f2-snapshot-01

vgate_file script-st2.txt <<'EOF'
sysinfo
exec GOUPD.ELF stage
EOF

vgate_run st2 -- --profile '$RUN_DIR/prof.virelaivm' --cvc-file '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' \
  --script '$RUN_DIR/script-st2.txt' \
  --host-cmd-after 'update: staged ok:apply-update' \
  --script-expect 'update: exit rc=' --timeout 600
vgate_assert st2 serial-contains 'vf: probe 32k ok'
vgate_assert st2 serial-contains 'owners: OWNERS.TXT loaded'
vgate_assert st2 serial-contains 'version=dev'
vgate_assert st2 serial-contains 'update: staged ok version=m120f-b'
vgate_assert st2 serial-contains 'update: exit rc=0'
vgate_assert st2 output-contains 'host-ui: cmd=apply-update vm=1 state=performed'
vgate_assert st2 output-contains 'host-machine: applied version=m120f-b image=OS.IMG'
vgate_assert st2 python-archive tools/gate/spec-support/live-session-ux.pyar assert-st2-python-01

vgate_file script-g2.txt <<'EOF'
sysinfo
echo g2-go
EOF
vgate_file script-g2b.txt <<'EOF'
echo ux-g2-done
EOF

vgate_run g2 -- --profile '$RUN_DIR/prof.virelaivm' --cvc-file '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' \
  --script '$RUN_DIR/script-g2.txt' \
  --script2 '$RUN_DIR/script-g2b.txt' --script2-after 'g2-go' --script2-delay 4 \
  --host-cmd-after 'g2-go:rollback-update' \
  --script-expect 'ux-g2-done' --timeout 180
vgate_assert g2 serial-contains 'version=m120f-b'
vgate_assert g2 serial-absent 'version=dev'
vgate_assert g2 output-contains 'host-ui: cmd=rollback-update vm=1 state=performed'
vgate_assert g2 output-contains 'host-machine: rollback restored sha256='
vgate_assert g2 serial-absent '[EXC]'
vgate_assert g2 python-archive tools/gate/spec-support/live-session-ux.pyar assert-g2-python-01

# --- Iteration 3 -------------------------------------------------------------

vgate_file script-t3.txt <<'EOF'
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF
vgate_file script-t3b.txt <<'EOF'
exec NOTE.ELF
EOF
vgate_file script-t3c.txt <<'EOF'
echo ux-t3-done
EOF

vgate_run t3 -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' --screen '$RUN_DIR/screen-t3' \
  --script '$RUN_DIR/script-t3.txt' \
  --script2 '$RUN_DIR/script-t3b.txt' --script2-after 'gotabwm: serving' \
  --script3 '$RUN_DIR/script-t3c.txt' --script3-after 'gotabwm: session write n=1' \
  --host-cmd-after 'virelai> :apply-update' \
  --script-expect 'ux-t3-done' --timeout 180
vgate_assert t3 serial-contains 'gotabwm: session write n=1'
vgate_assert t3 serial-contains 'note: tab-aware (full-viewport)'
vgate_assert t3 output-contains 'host-ui: cmd=apply-update vm=1 state=disabled staged=0'
vgate_assert t3 serial-absent '[EXC]'
vgate_assert t3 python-archive tools/gate/spec-support/live-session-ux.pyar assert-t3-python-01

vgate_file script-u3.txt <<'EOF'
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF
vgate_file script-u3b.txt <<'EOF'
exec GOSNAP.ELF
EOF
vgate_file script-u3c.txt <<'EOF'
exec GOSNAP.ELF save UX-3
EOF

vgate_run u3 -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' --vsock --vsock-ctl --screen '$RUN_DIR/screen-u3' \
  --script '$RUN_DIR/script-u3.txt' \
  --script2 '$RUN_DIR/script-u3b.txt' --script2-after 'gotabwm: session live n=1' \
  --script3 '$RUN_DIR/script-u3c.txt' --script3-after 'gosnap: ready n=' \
  --script-expect 'gosnap: save UX-3 ok' --script-expect-tail 6 --timeout 300
vgate_assert u3 serial-contains 'gotabwm: session load n=1 mode=restore'
vgate_assert u3 serial-contains 'gotabwm: session reexec n=1'
vgate_assert u3 serial-contains 'gotabwm: session exec NOTE.ELF'
vgate_assert u3 serial-contains 'gotabwm: session live n=1'
vgate_assert u3 serial-contains 'gosnap: open id='
vgate_assert u3 serial-contains 'gosnap: present'
vgate_assert u3 serial-contains 'gosnap: ready n='
vgate_assert u3 serial-contains 'gosnap: save UX-3 ok'
vgate_assert u3 serial-contains 'gosnap: snap name=UX-3 bytes='
vgate_assert u3 serial-absent '[EXC]'
vgate_assert u3 python-archive tools/gate/spec-support/live-session-ux.pyar assert-u3-python-01

vgate_file script-s3.txt <<'EOF'
clip ux-clip-k3
write UX-PROOF.TXT ux-bytes-k3-13579bdf02468ace
vf cat UX-PROOF.TXT
exec GOSH.ELF serial
EOF
vgate_file script-s3b.txt <<'EOF'
exec GOSH.ELF serial
EOF

vgate_run s3 -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' --screen '$RUN_DIR/screen-s3' \
  --script '$RUN_DIR/script-s3.txt' \
  --script3 '$RUN_DIR/gosh-q3.bin' --script3-after 'gosh: attached' --script3-delay 12 \
  --host-cmd-after 'gosh: attached:snapshot' \
  --host-cmd-after 'ux-s3-park:suspend' \
  --script-expect '__UX_S3_SUSPENDED__' --timeout 300
vgate_assert s3 serial-contains 'gosh: attached'
vgate_assert s3 output-contains 'host-ui: cmd=snapshot vm=1 state=performed'
vgate_assert s3 output-contains 'host-machine: snapshot saved menu-'
vgate_assert s3 output-contains 'host-ui: cmd=suspend vm=1 state=performed'
vgate_assert s3 output-contains 'host-machine: suspend saved; run stopping'
vgate_assert s3 output-contains 'VSOCK-CTL: suspend saved state.vzsave'
vgate_assert s3 serial-absent '[EXC]'
vgate_assert s3 python-archive tools/gate/spec-support/live-session-ux.pyar assert-s3-python-01

vgate_run r3 -- --resume '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' --screen '$RUN_DIR/screen-r3' \
  --script '$RUN_DIR/noop.txt' --script-after '__UX_R3_ARM__' \
  --script-expect 'ux-r3-done' --timeout 150
vgate_allow_rc r3 0 1
vgate_assert r3 output-contains 'SUSPEND-RESUME: armed state='
vgate_assert r3 python-archive tools/gate/spec-support/live-session-ux.pyar assert-r3-python-01

vgate_file script-f3.txt <<'EOF'
shutdown
EOF

vgate_run f3 -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' --screen '$RUN_DIR/screen-f3' \
  --script '$RUN_DIR/script-f3.txt' \
  --host-cmd-after 'VirelaiOS kernel has seized control.:screenshot' \
  --script-expect '__UX_F3_NEVER__' --timeout 90
vgate_allow_rc f3 1
vgate_assert f3 serial-echo shutdown
vgate_assert f3 output-contains 'host-ui: cmd=screenshot vm=1 state=performed saved=1 file=screen-f3-hostui-1.png'
vgate_assert f3 output-contains 'host-cap: saved '
vgate_assert f3 output-contains 'host-inspector: postmortem ending=stopped'
vgate_assert f3 output-contains 'open=1'
vgate_assert f3 output-contains 'VM ended before the expected transcript'
vgate_assert f3 snapshot-archive 'prof.virelaivm/share/CAPTURES/screen-f3-hostui-*' tools/gate/spec-support/live-session-ux.pyar assert-f3-snapshot-01

vgate_file script-st3.txt <<'EOF'
sysinfo
exec GOUPD.ELF stage
EOF

vgate_run st3 -- --profile '$RUN_DIR/prof.virelaivm' --cvc-file '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' \
  --script '$RUN_DIR/script-st3.txt' \
  --host-cmd-after 'update: staged ok:apply-update' \
  --script-expect 'update: exit rc=' --timeout 600
vgate_assert st3 serial-contains 'vf: probe 32k ok'
vgate_assert st3 serial-contains 'owners: OWNERS.TXT loaded'
vgate_assert st3 serial-contains 'version=dev'
vgate_assert st3 serial-contains 'update: staged ok version=m120f-b'
vgate_assert st3 serial-contains 'update: exit rc=0'
vgate_assert st3 output-contains 'host-ui: cmd=apply-update vm=1 state=performed'
vgate_assert st3 output-contains 'host-machine: applied version=m120f-b image=OS.IMG'
vgate_assert st3 python-archive tools/gate/spec-support/live-session-ux.pyar assert-st3-python-01

vgate_file script-g3.txt <<'EOF'
sysinfo
echo g3-go
EOF
vgate_file script-g3b.txt <<'EOF'
echo ux-g3-done
EOF

vgate_run g3 -- --profile '$RUN_DIR/prof.virelaivm' --cvc-file '$RUN_DIR/prof.virelaivm/share' \
  --overlay-base '$RUN_DIR/base.img' \
  --script '$RUN_DIR/script-g3.txt' \
  --script2 '$RUN_DIR/script-g3b.txt' --script2-after 'g3-go' --script2-delay 4 \
  --host-cmd-after 'g3-go:rollback-update' \
  --script-expect 'ux-g3-done' --timeout 180
vgate_assert g3 serial-contains 'version=m120f-b'
vgate_assert g3 serial-absent 'version=dev'
vgate_assert g3 output-contains 'host-ui: cmd=rollback-update vm=1 state=performed'
vgate_assert g3 output-contains 'host-machine: rollback restored sha256='
vgate_assert g3 serial-absent '[EXC]'
vgate_assert g3 python-archive tools/gate/spec-support/live-session-ux.pyar assert-g3-python-01
