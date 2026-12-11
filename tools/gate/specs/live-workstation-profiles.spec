# live-workstation-profiles.spec — workstation profile acceptance K=3: real session mint, settings persistence, clone, overlay reset, next-boot shape, share/VLFS survival.
# The mint must be tools/session.sh --provision-only itself; no gate-local reconstruction.
# Menu/settings actions ride the HostCommand bus; headless runs do not wire vmRunning/confirm, so destructive verbs pass confirm as on a stopped session.
# Settings edits are written in HostSettingsModel.save()'s config.json shape and reloaded through VMProfile.load — the panel's own path.
# Platform envelope is load-bearing: RAM above 256 MiB produced zero serial bytes and SMP tops at 4 cores; edits stay inside it and the ceiling is a kernel card.
# overlay reset intentionally deletes a file the running VM holds open; writes go to the dead inode and next boot remints overlay.
# Clone verification proves fresh sibling identity while share/ and vlfs.img survive reset, reboot, shape change byte-for-byte.
# HOST PREREQUISITES: none beyond gate preamble; Go seat deliberately skipped.
# exec-order: intentional — scripts use monitor verbs/echoes only and launch no programs.

vgate_name live-workstation-profiles "M128e #2609: workstation journey -- mint -> settings -> clone -> reset overlay -> share/ survives -> new CPU/RAM live, K=3"
vgate_share none
vgate_runner_flags -Xswiftc -DSPIKE

# Mint all three workstations through the session's own provisioning --
# each "profile: created" receipt is the mint leg's observed evidence.
vgate_setup_python_archive tools/gate/spec-support/live-workstation-profiles.pyar setup-01

# === Iteration 1 =====================================================

vgate_file script-v1.txt <<'EOF'
write WS-KEEP.TXT ws-keep-bytes-k1
echo ws-settings-k1
vf cat WS-KEEP.TXT
write /disk/WS-DISK.TXT ws-disk-bytes-k1
vf cat /disk/WS-DISK.TXT
smp
sysinfo
echo ws-reset-k1
echo ws-done-k1
EOF

vgate_run m1 -- --profile '$RUN_DIR/ws1.virelaivm' --profile-init --timeout 60
vgate_assert m1 output-contains 'profile: loaded'
vgate_assert m1 output-contains 'profile: identity=org.virelaios.vm.ws1 cpus=2 memoryMiB=256'

vgate_run v1 -- --profile '$RUN_DIR/ws1.virelaivm' \
    --script '$RUN_DIR/script-v1.txt' \
    --host-cmd-after 'ws-settings-k1:settings' \
    --host-cmd-after 'vf: cat WS-KEEP.TXT:profile-clone' \
    --host-cmd-after 'ws-reset-k1:profile-reset-overlay' \
    --script-expect 'ws-done-k1' --timeout 240
vgate_assert v1 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert v1 serial-contains 'vlfs: mounted /disk'
vgate_assert v1 serial-contains 'write: ok (persisted '
vgate_assert v1 serial-contains 'vf: cat WS-KEEP.TXT size='
vgate_assert v1 serial-contains 'vf: cat ok bytes='
vgate_assert v1 serial-contains 'write: ok (journaled '
vgate_assert v1 serial-contains 'vf: cat disk:WS-DISK.TXT size='
vgate_assert v1 serial-contains 'smp: cores=2 online=2'
vgate_assert v1 output-contains 'host-ui: cmd=settings vm=1 state=performed open=1'
vgate_assert v1 output-contains 'host-ui: cmd=profile-clone vm=1 state=performed armed=ws1 clone=ws1-copy'
vgate_assert v1 output-contains 'host-profiles: cloned'
vgate_assert v1 output-contains 'host-ui: cmd=profile-reset-overlay vm=1 state=performed armed=ws1 overlay=reset'
vgate_assert v1 output-contains 'host-profiles: overlay reset'
vgate_assert v1 serial-absent '[EXC]'
vgate_assert v1 python-archive tools/gate/spec-support/live-workstation-profiles.pyar assert-v1-python-01

vgate_run c1 -- --profile '$RUN_DIR/ws1.virelaivm' --profile-init --timeout 60
vgate_assert c1 output-contains 'profile: loaded'
vgate_assert c1 output-contains 'cpus=4 memoryMiB=192'

vgate_file script-n1.txt <<'EOF'
smp
sysinfo
vf cat WS-KEEP.TXT
vf cat /disk/WS-DISK.TXT
echo ws-live-k1
EOF

vgate_run n1 -- --profile '$RUN_DIR/ws1.virelaivm' \
    --script '$RUN_DIR/script-n1.txt' \
    --script-expect 'ws-live-k1' --timeout 240
vgate_assert n1 output-contains '  memory: 192 MiB, cpus: 4'
vgate_assert n1 output-contains 'persistent ASIF overlay'
vgate_assert n1 serial-contains 'smp: cores=4 online=4'
vgate_assert n1 serial-contains 'vlfs: mounted /disk'
vgate_assert n1 serial-contains 'vf: cat WS-KEEP.TXT size='
vgate_assert n1 serial-contains 'vf: cat disk:WS-DISK.TXT size='
vgate_assert n1 serial-absent '[EXC]'
vgate_assert n1 python-archive tools/gate/spec-support/live-workstation-profiles.pyar assert-n1-python-01

# === Iteration 2 =====================================================

vgate_file script-v2.txt <<'EOF'
write WS-KEEP.TXT ws-keep-bytes-k2
echo ws-settings-k2
vf cat WS-KEEP.TXT
write /disk/WS-DISK.TXT ws-disk-bytes-k2
vf cat /disk/WS-DISK.TXT
smp
sysinfo
echo ws-reset-k2
echo ws-done-k2
EOF

vgate_run m2 -- --profile '$RUN_DIR/ws2.virelaivm' --profile-init --timeout 60
vgate_assert m2 output-contains 'profile: loaded'
vgate_assert m2 output-contains 'profile: identity=org.virelaios.vm.ws2 cpus=2 memoryMiB=256'

vgate_run v2 -- --profile '$RUN_DIR/ws2.virelaivm' \
    --script '$RUN_DIR/script-v2.txt' \
    --host-cmd-after 'ws-settings-k2:settings' \
    --host-cmd-after 'vf: cat WS-KEEP.TXT:profile-clone' \
    --host-cmd-after 'ws-reset-k2:profile-reset-overlay' \
    --script-expect 'ws-done-k2' --timeout 240
vgate_assert v2 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert v2 serial-contains 'vlfs: mounted /disk'
vgate_assert v2 serial-contains 'write: ok (persisted '
vgate_assert v2 serial-contains 'vf: cat WS-KEEP.TXT size='
vgate_assert v2 serial-contains 'vf: cat ok bytes='
vgate_assert v2 serial-contains 'write: ok (journaled '
vgate_assert v2 serial-contains 'vf: cat disk:WS-DISK.TXT size='
vgate_assert v2 serial-contains 'smp: cores=2 online=2'
vgate_assert v2 output-contains 'host-ui: cmd=settings vm=1 state=performed open=1'
vgate_assert v2 output-contains 'host-ui: cmd=profile-clone vm=1 state=performed armed=ws2 clone=ws2-copy'
vgate_assert v2 output-contains 'host-profiles: cloned'
vgate_assert v2 output-contains 'host-ui: cmd=profile-reset-overlay vm=1 state=performed armed=ws2 overlay=reset'
vgate_assert v2 output-contains 'host-profiles: overlay reset'
vgate_assert v2 serial-absent '[EXC]'
vgate_assert v2 python-archive tools/gate/spec-support/live-workstation-profiles.pyar assert-v2-python-01

vgate_run c2 -- --profile '$RUN_DIR/ws2.virelaivm' --profile-init --timeout 60
vgate_assert c2 output-contains 'profile: loaded'
vgate_assert c2 output-contains 'cpus=3 memoryMiB=224'

vgate_file script-n2.txt <<'EOF'
smp
sysinfo
vf cat WS-KEEP.TXT
vf cat /disk/WS-DISK.TXT
echo ws-live-k2
EOF

vgate_run n2 -- --profile '$RUN_DIR/ws2.virelaivm' \
    --script '$RUN_DIR/script-n2.txt' \
    --script-expect 'ws-live-k2' --timeout 240
vgate_assert n2 output-contains '  memory: 224 MiB, cpus: 3'
vgate_assert n2 output-contains 'persistent ASIF overlay'
vgate_assert n2 serial-contains 'smp: cores=3 online=3'
vgate_assert n2 serial-contains 'vlfs: mounted /disk'
vgate_assert n2 serial-contains 'vf: cat WS-KEEP.TXT size='
vgate_assert n2 serial-contains 'vf: cat disk:WS-DISK.TXT size='
vgate_assert n2 serial-absent '[EXC]'
vgate_assert n2 python-archive tools/gate/spec-support/live-workstation-profiles.pyar assert-n2-python-01

# === Iteration 3 =====================================================

vgate_file script-v3.txt <<'EOF'
write WS-KEEP.TXT ws-keep-bytes-k3
echo ws-settings-k3
vf cat WS-KEEP.TXT
write /disk/WS-DISK.TXT ws-disk-bytes-k3
vf cat /disk/WS-DISK.TXT
smp
sysinfo
echo ws-reset-k3
echo ws-done-k3
EOF

vgate_run m3 -- --profile '$RUN_DIR/ws3.virelaivm' --profile-init --timeout 60
vgate_assert m3 output-contains 'profile: loaded'
vgate_assert m3 output-contains 'profile: identity=org.virelaios.vm.ws3 cpus=2 memoryMiB=256'

vgate_run v3 -- --profile '$RUN_DIR/ws3.virelaivm' \
    --script '$RUN_DIR/script-v3.txt' \
    --host-cmd-after 'ws-settings-k3:settings' \
    --host-cmd-after 'vf: cat WS-KEEP.TXT:profile-clone' \
    --host-cmd-after 'ws-reset-k3:profile-reset-overlay' \
    --script-expect 'ws-done-k3' --timeout 240
vgate_assert v3 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert v3 serial-contains 'vlfs: mounted /disk'
vgate_assert v3 serial-contains 'write: ok (persisted '
vgate_assert v3 serial-contains 'vf: cat WS-KEEP.TXT size='
vgate_assert v3 serial-contains 'vf: cat ok bytes='
vgate_assert v3 serial-contains 'write: ok (journaled '
vgate_assert v3 serial-contains 'vf: cat disk:WS-DISK.TXT size='
vgate_assert v3 serial-contains 'smp: cores=2 online=2'
vgate_assert v3 output-contains 'host-ui: cmd=settings vm=1 state=performed open=1'
vgate_assert v3 output-contains 'host-ui: cmd=profile-clone vm=1 state=performed armed=ws3 clone=ws3-copy'
vgate_assert v3 output-contains 'host-profiles: cloned'
vgate_assert v3 output-contains 'host-ui: cmd=profile-reset-overlay vm=1 state=performed armed=ws3 overlay=reset'
vgate_assert v3 output-contains 'host-profiles: overlay reset'
vgate_assert v3 serial-absent '[EXC]'
vgate_assert v3 python-archive tools/gate/spec-support/live-workstation-profiles.pyar assert-v3-python-01

vgate_run c3 -- --profile '$RUN_DIR/ws3.virelaivm' --profile-init --timeout 60
vgate_assert c3 output-contains 'profile: loaded'
vgate_assert c3 output-contains 'cpus=4 memoryMiB=160'

vgate_file script-n3.txt <<'EOF'
smp
sysinfo
vf cat WS-KEEP.TXT
vf cat /disk/WS-DISK.TXT
echo ws-live-k3
EOF

vgate_run n3 -- --profile '$RUN_DIR/ws3.virelaivm' \
    --script '$RUN_DIR/script-n3.txt' \
    --script-expect 'ws-live-k3' --timeout 240
vgate_assert n3 output-contains '  memory: 160 MiB, cpus: 4'
vgate_assert n3 output-contains 'persistent ASIF overlay'
vgate_assert n3 serial-contains 'smp: cores=4 online=4'
vgate_assert n3 serial-contains 'vlfs: mounted /disk'
vgate_assert n3 serial-contains 'vf: cat WS-KEEP.TXT size='
vgate_assert n3 serial-contains 'vf: cat disk:WS-DISK.TXT size='
vgate_assert n3 serial-absent '[EXC]'
vgate_assert n3 python-archive tools/gate/spec-support/live-workstation-profiles.pyar assert-n3-python-01
