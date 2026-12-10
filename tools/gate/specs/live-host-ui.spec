# live-host-ui.spec — headless acceptance of the HostCommand action bus. Marker-triggered
# dispatch uses the same bus as menu items; windows are never driven by synthesized clicks.
# Every receipt carries the target `vm=<n>` and, for toggles, post-action state. The legs cover
# screenshot/capture, viewport verbs, stop, serial injection, persistence verbs, failure surfaces,
# shortcuts, multi-VM isolation, close policy, and tracer inspection.
# Run 05 arms its own virtio-fs share because vgate_share is spec-global and --cvc-file would
# change earlier device shapes; capture artifacts are asserted from that share.
# Save-capable postures use virtio-fs rather than custom virtio because validateSaveRestoreSupport
# refuses the latter, and enablement is read at dispatch time rather than arm time.
# vgate_repeat is K=3. Per-iteration output files and profile state are overwritten, never accumulated.

vgate_name live-host-ui "M114a #2454 + M114b #2455 + M114d #2457 + M114e #2458 + M120e #2562 + M122d #2573 + M139a #2779 + M139e #2783: HostCommand bus — host-ui: receipts, one-chord capture, postmortem, multi-VM + agent ui.input journey K=3"
vgate_repeat 3 BOOTS

vgate_file script.txt <<'EOF'
echo host-ui-idle
EOF

vgate_file script-cap.txt <<'EOF'
echo cap-start
EOF

vgate_file script-cap2.txt <<'EOF'
echo cap-stop
EOF

# Run 05's share + CAPTURES dir must exist before the runner validates --virtio-fs and before
# the screenshot verb writes into it (the boot marker races ahead of record-start).
vgate_setup_python_archive tools/gate/spec-support/live-host-ui.pyar setup-01

vgate_run 01 -- --screen '$RUN_DIR/screen' --script '$RUN_DIR/script.txt' \
    --host-cmd-after 'VirelaiOS kernel has seized control.:screenshot' \
    --host-cmd-after 'VirelaiOS kernel has seized control.:fullscreen' \
    --host-cmd-after 'VirelaiOS kernel has seized control.:capture-keys' \
    --host-cmd-after 'VirelaiOS kernel has seized control.:capture-keys' \
    --host-cmd-after 'VirelaiOS kernel has seized control.:send-file' \
    --host-cmd-after 'VirelaiOS kernel has seized control.:suspend' \
    --host-cmd-after 'VirelaiOS kernel has seized control.:snapshot' \
    --host-cmd-after 'VirelaiOS kernel has seized control.:apply-update' \
    --host-cmd-after 'VirelaiOS kernel has seized control.:rollback-update' \
    --host-cmd-after 'VirelaiOS kernel has seized control.:reveal-share' \
    --host-cmd-after 'VirelaiOS kernel has seized control.:shortcuts' \
    --script-expect 'host-ui-idle' --timeout 90

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 output-contains 'host-ui: cmd=screenshot vm=1 state=performed'
vgate_assert 01 output-contains 'host-ui: cmd=fullscreen vm=1 state=performed'
vgate_assert 01 output-contains 'host-ui: cmd=capture-keys vm=1 state=performed capture=on'
vgate_assert 01 output-contains 'host-ui: cmd=capture-keys vm=1 state=performed capture=off'
vgate_assert 01 output-contains 'host-ui: cmd=send-file vm=1 state=unavailable'
vgate_assert 01 output-contains 'host-ui: cmd=suspend vm=1 state=disabled'
vgate_assert 01 output-contains 'host-ui: cmd=snapshot vm=1 state=disabled'
vgate_assert 01 output-contains 'host-ui: cmd=apply-update vm=1 state=disabled'
vgate_assert 01 output-contains 'host-ui: cmd=rollback-update vm=1 state=disabled'
vgate_assert 01 output-contains 'host-ui: cmd=reveal-share vm=1 state=disabled'
vgate_assert 01 output-contains 'host-ui: cmd=shortcuts vm=1 state=performed open=1 chords=8'
vgate_assert 01 output-contains 'framebuffer screenshot saved'
vgate_assert 01 snapshot-archive 'screen-hostui-*' tools/gate/spec-support/live-host-ui.pyar assert-01-snapshot-01

vgate_run 02 -- --script '$RUN_DIR/script.txt' \
    --host-cmd-after 'VirelaiOS kernel has seized control.:stop' \
    --script-expect 'host-ui-idle' --timeout 90
vgate_allow_rc 02 1

vgate_assert 02 output-contains 'host-ui: cmd=stop vm=1 state=performed'
vgate_assert 02 output-contains 'VM ended before the expected transcript'

vgate_run 03 -- --screen '$RUN_DIR/screen3' --script '$RUN_DIR/script.txt' \
    --host-capture-keys \
    --host-cmd-after 'VirelaiOS kernel has seized control.:capture-keys' \
    --script-expect 'host-ui-idle' --timeout 90

vgate_assert 03 output-contains 'host-capture-keys: ENABLED'
vgate_assert 03 output-contains 'host-ui: cmd=capture-keys vm=1 state=performed capture=on'
vgate_assert 03 output-contains 'host-ui: cmd=capture-keys vm=1 state=performed capture=off'

vgate_run 04 -- --script '$RUN_DIR/script.txt' \
    --host-serial-send 'echo inspector-ping' \
    --host-cmd-after 'VirelaiOS kernel has seized control.:send-serial' \
    --host-cmd-after 'inspector-ping:inspector' \
    --script-expect 'host-ui-idle' --timeout 90

vgate_assert 04 output-contains 'host-ui: cmd=send-serial vm=1 state=performed sent=1'
vgate_assert 04 serial-contains 'inspector-ping'
vgate_assert 04 output-contains 'host-ui: cmd=inspector vm=1 state=performed open=1'
vgate_assert 04 output-contains 'saw=1'

vgate_run 05 -- --screen '$RUN_DIR/capshare/CAPTURES/rec' \
    --virtio-fs '$RUN_DIR/capshare' \
    --script '$RUN_DIR/script-cap.txt' \
    --script2 '$RUN_DIR/script-cap2.txt' --script2-after 'cap-start' --script2-delay 2 \
    --host-cmd-after 'VirelaiOS kernel has seized control.:screenshot' \
    --host-cmd-after 'cap-start:record-start' \
    --host-cmd-after 'cap-stop:record-stop' \
    --script-expect 'cap-stop' --timeout 90

vgate_assert 05 output-contains 'host-ui: cmd=screenshot vm=1 state=performed'
vgate_assert 05 output-contains 'host-ui: cmd=record-start vm=1 state=performed recording=on'
vgate_assert 05 output-contains 'host-ui: cmd=record-stop vm=1 state=performed recording=off frames='
vgate_assert 05 python-archive tools/gate/spec-support/live-host-ui.pyar assert-05-python-01
vgate_assert 05 python-archive tools/gate/spec-support/live-host-ui.pyar assert-05-python-02
vgate_assert 05 snapshot-archive 'capshare/CAPTURES/rec-hostui-*' tools/gate/spec-support/live-host-ui.pyar assert-05-snapshot-01
vgate_assert 05 snapshot-archive 'capshare/CAPTURES/capture-*.mp4' tools/gate/spec-support/live-host-ui.pyar assert-05-snapshot-02

vgate_run 06 -- --profile '$RUN_DIR/m120c.virelaivm' \
    --overlay-base '$RUN_DIR/m120c-base.img' \
    --virtio-fs '$RUN_DIR/m120c.virelaivm/share' \
    --script '$RUN_DIR/script.txt' \
    --host-cmd-after 'virelai> :snapshot' \
    --host-cmd-after 'virelai> :apply-update' \
    --host-cmd-after 'virelai> :rollback-update' \
    --host-cmd-after 'virelai> :reveal-share' \
    --script-expect 'host-ui-idle' --timeout 120

vgate_assert 06 output-contains 'host-ui: cmd=snapshot vm=1 state=performed'
vgate_assert 06 output-contains 'host-ui: cmd=reveal-share vm=1 state=performed'
vgate_assert 06 output-contains 'host-ui: cmd=apply-update vm=1 state=disabled'
vgate_assert 06 output-contains 'host-ui: cmd=rollback-update vm=1 state=disabled'
vgate_assert 06 python-archive tools/gate/spec-support/live-host-ui.pyar assert-06-python-01

vgate_run 07 -- --profile '$RUN_DIR/m120c.virelaivm' \
    --overlay-base '$RUN_DIR/m120c-base.img' \
    --virtio-fs '$RUN_DIR/m120c.virelaivm/share' \
    --script '$RUN_DIR/script.txt' \
    --host-cmd-after 'virelai> :suspend' \
    --script-expect 'host-ui-idle' --timeout 120

vgate_assert 07 output-contains 'host-ui: cmd=suspend vm=1 state=performed'
vgate_assert 07 output-contains 'VSOCK-CTL: suspend saved state.vzsave'
vgate_assert 07 python-archive tools/gate/spec-support/live-host-ui.pyar assert-07-python-01

# The duplicate `new-window@ws2` fires on the SAME first-prompt marker, one trigger after the
# open: the minted session is registered before the second dispatch runs, so the refusal is
# deterministic — a later marker would race vm 2's own suspend (observed pre-fix: at cap-stop
# the sibling had already stopped, the dedup missed, and a third session tried to boot the
# still-held bundle → VZ start error AND a truncated serial.log).
vgate_file script9.txt <<'EOF'
echo cap-start
EOF

vgate_file script9b.txt <<'EOF'
echo cap-stop
echo vm1-done
EOF

vgate_run 09 -- --profile '$RUN_DIR/m120c.virelaivm' \
    --overlay-base '$RUN_DIR/m120c-base.img' \
    --virtio-fs '$RUN_DIR/m120c.virelaivm/share' \
    --screen '$RUN_DIR/screen9' \
    --script '$RUN_DIR/script9.txt' \
    --script2 '$RUN_DIR/script9b.txt' --script2-after 'cap-start' --script2-delay 20 \
    --host-cmd-after 'virelai> :new-window@$RUN_DIR/ws2.virelaivm' \
    --host-cmd-after 'virelai> :new-window@$RUN_DIR/ws2.virelaivm' \
    --host-cmd-after 'cap-start:record-start' \
    --host-cmd-after 'vm2:virelai> :suspend' \
    --host-cmd-after 'cap-stop:record-stop' \
    --script-expect 'vm1-done' --timeout 150

vgate_assert 09 output-contains 'host-ui: cmd=new-window vm=1 state=performed opened=2'
vgate_assert 09 output-contains 'host-ui: cmd=record-start vm=1 state=performed recording=on'
vgate_assert 09 output-contains 'host-ui: cmd=suspend vm=2 state=performed'
vgate_assert 09 output-contains 'host-ui: cmd=new-window vm=1 state=disabled reason=profile_in_use'
vgate_assert 09 output-contains 'host-ui: cmd=record-stop vm=1 state=performed recording=off'
vgate_assert 09 output-contains 'vm=2: stopped'
vgate_assert 09 python-archive tools/gate/spec-support/live-host-ui.pyar assert-09-python-01

# The screenshot trigger anchors on the boot banner so the capture provably lands BEFORE the
# shutdown lands; the expected marker never arrives, so the run ends on the VM's own death (rc
# 1). warm-cold: 08 (b) the leg exercises guest power-off semantics, not restore.

vgate_file script-fail.txt <<'EOF'
shutdown
EOF

vgate_run 08 -- --screen '$RUN_DIR/screen8' --virtio-fs '$RUN_DIR/capshare8' \
    --script '$RUN_DIR/script-fail.txt' \
    --host-cmd-after 'VirelaiOS kernel has seized control.:screenshot' \
    --script-expect '__M120E_NEVER__' --timeout 90
vgate_allow_rc 08 1

vgate_assert 08 serial-echo shutdown
vgate_assert 08 output-contains 'host-ui: cmd=screenshot vm=1 state=performed saved=1 file=screen8-hostui-1.png'
vgate_assert 08 output-contains 'host-cap: saved '
vgate_assert 08 output-contains 'host-inspector: postmortem ending=stopped'
vgate_assert 08 output-contains 'open=1'
vgate_assert 08 output-contains 'VM ended before the expected transcript'
vgate_assert 08 snapshot-archive 'capshare8/CAPTURES/screen8-hostui-*' tools/gate/spec-support/live-host-ui.pyar assert-08-snapshot-01
vgate_assert 08 python-archive tools/gate/spec-support/live-host-ui.pyar assert-08-python-01

# Run 10 acceptance journey: vm-local bus ownership is load-bearing — ws2 opens, suspends, and
# stops on its own bus; the vm1 session end stops vm1, with no cross-agent effect.
vgate_file script10.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOTABWM.ELF
EOF

vgate_file script10b.txt <<'EOF'
exec -u2000 AGENTD.ELF --allow-exec
EOF

vgate_file script10c.txt <<'EOF'
dui focus 0
exec GOEDIT.ELF
EOF

vgate_run 10 -- --profile '$RUN_DIR/j1.virelaivm' \
    --overlay-base '$RUN_DIR/j1-base.img' \
    --virtio-fs '$RUN_DIR/j1.virelaivm/share' \
    --screen '$RUN_DIR/screen10' \
    --net '$RUN_DIR/cap10.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:4747 \
    --net-tcp-connect-stream 'tools/agentctl/agentctl.py' \
    --net-tcp-connect-stream-arg harness \
    --net-tcp-connect-stream-arg '--journey=input' \
    --net-tcp-connect-stream-arg '--key-file=$RUN_DIR/devin.key' \
    --net-tcp-connect-after 'agentd: listen 4747' \
    --script '$RUN_DIR/script10.txt' \
    --script2 '$RUN_DIR/script10b.txt' --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script10c.txt' --script3-after 'verb=ui.windows' \
    --host-cmd-after 'virelai> :new-window@$RUN_DIR/ws2.virelaivm' \
    --host-cmd-after 'vm2:virelai> :suspend' \
    --host-cmd-after 'agentd: session end reason=client_close:stop' \
    --script-expect 'agentd: session end reason=client_close' --timeout 300

vgate_assert 10 serial-contains 'agentd: auth ok agent=devin'
vgate_assert 10 serial-contains 'verb=ui.windows ok'
vgate_assert 10 serial-contains 'verb=ui.input ok'
vgate_assert 10 serial-contains 'verb=ui.screenshot ok'
vgate_assert 10 serial-contains 'gotabwm: agent-input'
vgate_assert 10 serial-contains 'agentd: session end reason=client_close'
vgate_assert 10 output-contains 'AGENTCTL: PASS input'
vgate_assert 10 output-contains 'NET-TCP-STREAM: probe exited status=0'
vgate_assert 10 output-contains 'host-ui: cmd=new-window vm=1 state=performed opened=2'
vgate_assert 10 output-contains 'host-ui: cmd=suspend vm=2 state=performed'
vgate_assert 10 output-contains 'host-ui: cmd=stop vm=1 state=performed'
vgate_assert 10 output-contains 'vm-stop: state=0'
vgate_assert 10 output-contains 'vm=2: stopped'
vgate_assert 10 python-archive tools/gate/spec-support/live-host-ui.pyar assert-10-python-01

# WINDOWS.SAV records must describe live windows only and stay bounded by user slots; restored
# phantoms must never re-persist into ENOSPC.
vgate_assert 10 serial-absent 'win open failed'
vgate_assert 10 python-archive tools/gate/spec-support/live-host-ui.pyar assert-10-python-02

vgate_file script11.txt <<'INNER'
echo cv2-boot
INNER

vgate_file script11b.txt <<'INNER'
echo vm1-done
INNER

vgate_run 11 -- --profile '$RUN_DIR/m120c.virelaivm' \
    --overlay-base '$RUN_DIR/m120c-base.img' \
    --virtio-fs '$RUN_DIR/m120c.virelaivm/share' \
    --script '$RUN_DIR/script11.txt' \
    --script2 '$RUN_DIR/script11b.txt' --script2-after 'cv2-boot' --script2-delay 30 \
    --host-cmd-after 'virelai> :new-window@$RUN_DIR/cv2.virelaivm' \
    --host-cmd-after 'vm2:virelai> :close@vm=2' \
    --script-expect 'vm1-done' --timeout 150

vgate_assert 11 output-contains 'host-ui: cmd=new-window vm=1 state=performed opened=2'
vgate_assert 11 output-contains 'host-ui: cmd=close vm=2 state=performed target=2 action=suspend'
vgate_assert 11 output-contains 'vm=2: stopped'
vgate_assert 11 python-archive tools/gate/spec-support/live-host-ui.pyar assert-11-python-01

# Real NSWindow occlusion cannot be produced in a gate; idle-occlude/idle-focus are scripted
# policy-edge twins. Focus resume must be dispatched pre-pause because a paused guest prints no
# marker.
vgate_run 13 -- --script '$RUN_DIR/script.txt' \
    --host-cmd-after 'virelai> :idle-occlude@600' \
    --host-cmd-after 'virelai> :idle-focus' \
    --script-expect 'host-ui-idle' --timeout 120

vgate_assert 13 output-contains 'host-machine: idle-pause armed interval=300s'
vgate_assert 13 output-contains 'host-ui: cmd=idle-occlude vm=1 state=performed idle=paused'
vgate_assert 13 output-contains 'host-machine: idle-pause paused occluded=600s'
vgate_assert 13 output-contains 'host-ui: cmd=idle-focus vm=1 state=performed'
vgate_assert 13 output-contains 'host-machine: idle-pause resumed'

# On vm 1's first prompt two triggers fire in order — `new-window@tr2` boots the sibling, and
# `send-serial` writes the armed `strace exec HELLO.ELF` into the console pipe (run 04's
# injection seam; HELLO.ELF was staged on the primary's share in setup).
vgate_file script12.txt <<'INNER'
echo tr-boot
INNER

vgate_file script12b.txt <<'INNER'
echo vm1-done
INNER

vgate_run 12 -- --profile '$RUN_DIR/m120c.virelaivm' \
    --overlay-base '$RUN_DIR/m120c-base.img' \
    --virtio-fs '$RUN_DIR/m120c.virelaivm/share' \
    --host-serial-send 'strace exec HELLO.ELF' \
    --script '$RUN_DIR/script12.txt' \
    --script2 '$RUN_DIR/script12b.txt' --script2-after 'tr-boot' --script2-delay 30 \
    --host-cmd-after 'virelai> :new-window@$RUN_DIR/tr2.virelaivm' \
    --host-cmd-after 'virelai> :send-serial' \
    --host-cmd-after 'tasks user-exec exited status=42:inspector' \
    --host-cmd-after 'vm2:virelai> :close@vm=2' \
    --script-expect 'vm1-done' --timeout 150

vgate_assert 12 output-contains 'host-ui: cmd=new-window vm=1 state=performed opened=2'
vgate_assert 12 output-contains 'host-ui: cmd=send-serial vm=1 state=performed sent=1'
vgate_assert 12 output-contains 'host-ui: cmd=inspector vm=1 state=performed open=1'
vgate_assert 12 output-contains 'saw=1'
vgate_assert 12 output-contains 'host-ui: cmd=close vm=2 state=performed target=2 action=suspend'
vgate_assert 12 output-contains 'vm=2: stopped'
vgate_assert 12 serial-contains 'strace exec HELLO.ELF'
vgate_assert 12 serial-contains 'strace: armed'
vgate_assert 12 serial-contains '] sys_write('
vgate_assert 12 serial-contains '] sys_exit('
vgate_assert 12 serial-contains 'elf: hello from HELLO.ELF'
vgate_assert 12 serial-contains 'tasks user-exec exited status=42'
vgate_assert 12 python-archive tools/gate/spec-support/live-host-ui.pyar assert-12-python-01
