# go-settings.spec -- M122e (issue #2574): the clickable GOSET leg — a
# --pointer-virtio press toggles a settings row, a press on a tab header
# opens that pane, Esc backs out to Settings before quitting, and the
# toggled row persists into the share's SETTINGS.TXT.
#
# No seat is staged on purpose: this leg pins the kernel's own no-seat
# pointer path — the shim's pointer_tick hit-tests and pushes
# window-local MOUSE_DOWN/UP, the same path go-calc run 04 pins. (Under
# gotabwm the seat's content forward, wmctl cmd 15, delivers the same
# window MOUSE_* to the hit user window since #2878 — pointer reach is
# no longer why the leg is shim-only.) `goset: declare refused` is
# load-bearing evidence for it.
#
# HOST PREREQUISITE:
#   bash tools/go/build-goset.sh  ->  .build/go/GOSET.ELF
vgate_name go-settings "issue #2574 M122e: GOSET's click surface — toggle row, tab headers, Esc back-out — under the shim's own pointer delivery"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
exec GOSET.ELF
EOF

vgate_file script3.txt <<'EOF'
echo rx-goset-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/common.pyar stage-goset-elf

# `shadow` (an on|off toggle) is display row 4 on a fresh share: row local y 122..140 — the
# press lands on the row BODY local (200,131) -> screen (248,179), the new gesture (not the
# toggle plate, which rowControlClick already owned).
vgate_run 01 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --pointer-virtio '248,179,d;248,179,u;184,66,d;184,66,u' \
    --pointer-virtio-after 'goset: ready ' \
    --input-chords 'escape,return,escape' \
    --input-chords-after 'goset: tab services' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'goset: close' \
    --script-expect 'rx-goset-ok' --timeout 300

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
# Shim-mode proof: the seat never registered, so the kernel's own pointer path delivered every
# press — the only route MOUSE_DOWN reaches GOSET.
vgate_assert 01 serial-contains 'exec: loaded GOSET.ELF'
vgate_assert 01 serial-contains 'goset: declare refused'
vgate_assert 01 serial-contains 'goset: ready keys='

vgate_assert 01 serial-contains 'goset: set shadow=on'
vgate_assert 01 serial-contains 'goset: tab services'
vgate_assert 01 serial-contains 'goset: services n='
vgate_assert 01 serial-exact 'goset: tab settings' 1
vgate_assert 01 serial-contains 'goset: saved keys='
vgate_assert 01 serial-contains 'goset: close'
vgate_assert 01 serial-contains 'goset OK'

vgate_assert 01 share-contains 'SETTINGS.TXT' 'shadow=on'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'
vgate_assert 01 serial-contains 'rx-goset-ok'

vgate_assert 01 python-archive tools/gate/spec-support/go-settings.pyar assert-01-python-01

# --- run 02: the a11y leg under the Go seat ---
# It is staged as GOTABWM.STAGE and renamed in-run (`vf mv`) — the file is literally GOTABWM.ELF
# again by the time `exec` loads it, so grants and markers are the autostart path's own.
# GOSET then opens under it, the typed `access` line opens the sixth tab, and two typed
# key=value lines set + save a11y.contrast=high and a11y.reduce_motion=on through the panel's
# crash-safe publish.

vgate_file script-02.txt <<'EOF'
vf mv GOTABWM.STAGE GOTABWM.ELF
exec GOTABWM.ELF
EOF

vgate_file script2-02.txt <<'EOF'
exec GOSET.ELF
EOF

vgate_file script3-02.txt <<'EOF'
exec GOCALC.ELF
exec GOCLOCK.ELF
EOF

vgate_setup_python_archive tools/gate/spec-support/go-settings.pyar setup-02

# script2 fires on `gosh: attached`, NOT `gotabwm: mode live`: the first-boot workspace's GOSH
# declares around the same marker, and the seat hands focus to the LAST declare — anchoring on
# the shell's own settle marker makes GOSET's declare the last one, so the typed lines land in
# the panel (observed 2026-10-22: GOSET exec'd on `mode live` lost the declare race; `access` et
# al. arrived as `gosh: line` input).
vgate_run 02 -- \
    --screen '$RUN_DIR/screen-02' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-02' \
    --script '$RUN_DIR/script-02.txt' \
    --script2 '$RUN_DIR/script2-02.txt' \
    --script2-after 'gosh: attached' \
    --input-string $'access\na11y.contrast=high\na11y.reduce_motion=on\n' \
    --input-string-after 'goset: ready ' \
    --script3 '$RUN_DIR/script3-02.txt' \
    --script3-after 'goset: saved keys=15' \
    --input-chords 'right,right,e,3,return' \
    --input-chords-after 'goclock: painted epoch=' \
    --snapshot-after 'goclock: timer armed 3' \
    --script-expect 'gotabwm: notify fade=off' --timeout 300

vgate_assert 02 serial-contains 'GOTABWM.ELF not on the share (shim compositing)'
vgate_assert 02 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 02 serial-contains 'gotabwm: mode live'
vgate_assert 02 serial-contains 'exec: loaded GOSET.ELF'

vgate_assert 02 serial-contains 'goset: declare accepted'
vgate_assert 02 serial-contains 'goset: ready keys='

vgate_assert 02 serial-contains 'goset: tab access'
vgate_assert 02 serial-contains 'goset: set a11y.contrast=high'
vgate_assert 02 serial-contains 'goset: set a11y.reduce_motion=on'
vgate_assert 02 serial-contains 'goset: saved keys='

vgate_assert 02 share-contains 'SETTINGS.TXT' 'a11y.contrast=high'
vgate_assert 02 share-contains 'SETTINGS.TXT' 'a11y.reduce_motion=on'

vgate_assert 02 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 02 serial-contains 'gocalc: declare accepted'
vgate_assert 02 serial-contains 'gocalc: present'

vgate_assert 02 serial-contains 'exec: loaded GOCLOCK.ELF'
vgate_assert 02 serial-contains 'goclock: timer armed 3'
vgate_assert 02 serial-contains 'gotabwm: notify id='
vgate_assert 02 serial-contains 'gotabwm: notify fade=off'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'

vgate_assert 02 snapshot-archive 'snap-02-*.raw' tools/gate/spec-support/go-settings.pyar assert-02-snapshot-01

# --- run 03: the three a11y keys WITH their consumers ---

vgate_setup_python_archive tools/gate/spec-support/go-settings.pyar setup-03

vgate_assert 02 python-archive tools/gate/spec-support/go-settings.pyar assert-02-python-01

vgate_file script-03.txt <<'EOF'
exec GOVIEW.ELF -play /host/PLAY.GIF
exec WEB.ELF
EOF

# The seat autostarts (run 02 left GOTABWM.ELF on the share); the script waits on its settled
# marker, then both clients declare at once.
vgate_run 03 -- \
    --screen '$RUN_DIR/screen-03' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-03' \
    --script '$RUN_DIR/script-03.txt' \
    --script-after 'gotabwm: mode live' \
    --snapshot-after 'web: repaint' \
    --script-expect 'web: ready' --timeout 300

vgate_assert 03 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 03 serial-contains 'gotabwm: mode live'

vgate_assert 03 serial-contains 'gotabwm: tokens theme=dark bg=0x000000 surface=0x0d1117 border=0x8b949e accent=0x58a6ff'

vgate_assert 03 serial-contains 'exec: loaded GOVIEW.ELF'
vgate_assert 03 serial-contains 'gview: loaded PLAY.GIF 160x120 GIF bytes=24121 frames=10'
vgate_assert 03 serial-contains 'gview: settings subscribed key=a11y.reduce_motion'
vgate_assert 03 serial-contains 'gview: motion reduced'
vgate_assert 03 serial-contains 'gview: ready'
vgate_assert 03 serial-absent 'gview: play '

vgate_assert 03 serial-contains 'exec: loaded WEB.ELF'
vgate_assert 03 serial-contains 'web: text_scale=150 base=20'
vgate_assert 03 serial-contains 'web: ready'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'

vgate_assert 03 snapshot-archive 'snap-03-*.raw' tools/gate/spec-support/common.pyar assert-darkhc-seat-rail-snapshot

# --- run 04: the table past 24 — the second bank ---

vgate_assert 03 python-archive tools/gate/spec-support/go-settings.pyar assert-03-python-01

vgate_file script-04.txt <<'EOF'
settings list
exec GOSET.ELF
EOF

# The bare Enter after `goset: ready keys=32` is the crash-safe publish; the run ends on the
# save marker (graded run — the program's own line).
vgate_run 04 -- \
    --screen '$RUN_DIR/screen-04' \
    --via-virtio \
    --script '$RUN_DIR/script-04.txt' \
    --script-after 'gosh: attached' \
    --input-chords 'return' \
    --input-chords-after 'goset: ready keys=32' \
    --script-expect 'goset: saved keys=32' --timeout 300

vgate_assert 04 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 04 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 04 serial-contains 'gotabwm: mode live'
vgate_assert 04 serial-contains 'gosh: attached'
vgate_assert 04 serial-contains 'exec: loaded GOSET.ELF'
vgate_assert 04 serial-contains 'goset: declare accepted'

vgate_assert 04 python-archive tools/gate/spec-support/go-settings.pyar assert-04-python-01

vgate_assert 04 serial-contains 'goset: ready keys=32 wm=gotabwm theme=dark'
vgate_assert 04 serial-contains 'goset: saved keys=32'
# And the overflow rows survived the panel's own crash-safe publish.
vgate_assert 04 share-contains 'SETTINGS.TXT' 'overflow7=zz7'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'

# --- run 05: a LIVE reduce_motion flip reaches the viewer ---
vgate_assert 04 python-archive tools/gate/spec-support/go-settings.pyar assert-04-python-02

vgate_file script-05.txt <<'EOF'
exec GOVIEW.ELF -play /host/PLAY.GIF
exec GOSET.ELF
EOF

# script fires on `gosh: attached`, not `mode live` — the run-02 lesson: the seat hands focus to
# the LAST declare, so GOVIEW and GOSET exec only after the first-boot workspace's shell
# settles, and GOSET (exec'd second) holds the focus the typed lines need.
vgate_run 05 -- \
    --screen '$RUN_DIR/screen-05' \
    --via-virtio \
    --script '$RUN_DIR/script-05.txt' \
    --script-after 'gosh: attached' \
    --input-string $'access\na11y.reduce_motion=on\n' \
    --input-string-after 'goset: ready ' \
    --script-expect 'gview: motion reduced' --timeout 300

vgate_assert 05 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 05 serial-contains 'gotabwm: mode live'
vgate_assert 05 serial-contains 'gosh: attached'
vgate_assert 05 serial-contains 'exec: loaded GOVIEW.ELF'
vgate_assert 05 serial-contains 'gview: loaded PLAY.GIF 160x120 GIF bytes=24121 frames=10'

vgate_assert 05 serial-contains 'gview: settings subscribed key=a11y.reduce_motion'

vgate_assert 05 serial-contains 'gview: play '
vgate_assert 05 serial-contains 'exec: loaded GOSET.ELF'
vgate_assert 05 serial-contains 'goset: declare accepted'
vgate_assert 05 serial-contains 'goset: tab access'
vgate_assert 05 serial-contains 'goset: set a11y.reduce_motion=on'
vgate_assert 05 serial-contains 'goset: saved keys='
vgate_assert 05 serial-contains 'goset: settings notified key=a11y.reduce_motion'

vgate_assert 05 serial-contains 'gotabwm: settings broadcast key=a11y.reduce_motion listeners=1'
vgate_assert 05 serial-contains 'gview: motion reduced'

vgate_assert 05 share-contains 'SETTINGS.TXT' 'a11y.reduce_motion=on'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'

vgate_assert 05 python-archive tools/gate/spec-support/go-settings.pyar assert-05-python-01
