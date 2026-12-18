# go-wm-default.spec -- the boot-default flip and persistence stories: default Go seat, GOSET writes, Zig fallback, corrupt healing, notify/timezone rows and snapshot restore.
# Boot 02 is the control that the flip is a setting rather than a hardcode: the same share must still reach the Zig TABWM fallback.
# Corrupt settings or snapshot bundles are refused whole with no partial write; healing occurs only through the crash-safe temp/fsync/delete/rename publish path.
# The snapshot drill deliberately reuses ordinary loadSettings/loadSession on the next boot, so byte-exact share equality is the acceptance evidence.
# GOSET is typed before the two-tab close choreography completes; GOCALC starts only after both tabs close so it cannot be captured into SESSION.TABS.
# Run 01 ends on the panel publish line and carries an extended tail so the seat's clean exit/unregister evidence is not cut off near the seat budget.

vgate_name go-wm-default "issue #1298 M59 / M71f #1565: a DEFAULT boot seats the Go desktop (GOTABWM.ELF hosting GOCALC.ELF), and the GO PANEL (GOSET.ELF) writing wm=tabwm keeps the Zig fallback reachable across a reboot"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_setup_python_archive tools/gate/spec-support/go-wm-default.pyar setup-01

# No `wm` key anywhere: the autostart is what put this seat on the scanout.
vgate_file script.txt --shared focus-0

# Boot 01, stage 2: after the first-boot GOSH prompt has had six seconds to reach scanout,
# capture it and launch the settings panel.
vgate_file script2.txt <<'EOF'
sleep 5
set GOMAXPROCS=1
wm
exec GOSH.ELF -c "help desktop"
exec GOSET.ELF
EOF

vgate_file script3.txt <<'EOF'
exec GOCALC.ELF
wm
EOF

vgate_setup_python_archive tools/gate/spec-support/common.pyar seed-gotabwm-demo

vgate_setup_python_archive tools/gate/spec-support/go-wm-default.pyar setup-03

# They are staged from the host rather than through the monitor's `vf` verbs because the seat
# only READS this directory here — the restore writes through the EL0 file ABI, and vf's own
# trust gate is not part of what this card is testing.
vgate_setup_python_archive tools/gate/spec-support/go-wm-default.pyar setup-04

vgate_file settings-healed.expected <<'EOF'
#v2
hostname=virelai
prompt=virelai> 
theme=dark
scrollback=1000
shadow=off
focus_follows_mouse=off
shell=monitor
wm=tabwm
init=on
keyboard_layout=de
EOF

vgate_setup_python_archive tools/gate/spec-support/go-wm-default.pyar setup-05

vgate_file settings-snapshot.expected <<'EOF'
#v2
hostname=virelai
prompt=virelai>
theme=light
scrollback=1000
shadow=off
focus_follows_mouse=off
shell=monitor
wm=gotabwm
init=on
keyboard_layout=de
EOF

vgate_run 01 -- \
    --screen '$RUN_DIR/screen' \
    --screenshot-after 'gosh: prompt' --screenshot-after-delay 4 \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script-after 'gotabwm: win focus' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'gosh: prompt' --script2-delay 6 \
    --input-string $'wm=tabwm\n' \
    --input-string-after 'goset: ready ' \
    --input-chords 'space,space,space,space,space,space,space,space,space,space,space,space,k,e,y,b,o,a,r,d,_,l,a,y,o,u,t,=,d,e,return' \
    --input-chords-after 'goset: saved ' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'gotabwm: host close id=' \
    --script-expect 'gotabwm: tabs empty' --script-expect-tail 60 --timeout 300

# --- the flip: an untouched boot lands in the Go desktop ---
vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'

vgate_assert 01 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'

vgate_assert 01 serial-contains 'gotabwm: registered'
vgate_assert 01 serial-contains 'gotabwm: seat-taken'
vgate_assert 01 serial-contains 'gotabwm: scanout'
vgate_assert 01 serial-contains 'gotabwm: draw'
vgate_assert 01 serial-contains 'gotabwm: holding seat'

vgate_assert 01 serial-contains 'gotabwm: boot plate qoi 800x450'
vgate_assert 01 serial-contains 'gotabwm: tick'
vgate_assert 01 serial-contains 'gotabwm: present'

vgate_assert 01 serial-contains 'gotabwm: first-boot workspace'
# the welcome tour is LIVE-mode only — this demo boot's choreography owns the strip and must
# never see it.
vgate_assert 01 serial-absent 'gotabwm: welcome tour'
vgate_assert 01 serial-absent 'gowelcome: open id='
vgate_assert 01 serial-contains 'gosh: declare accepted'
vgate_assert 01 serial-contains 'gotabwm: tab open id='
vgate_assert 01 serial-contains 'gosh: prompt'

vgate_assert 01 serial-contains 'wm: registered pid='
vgate_assert 01 serial-contains 'Desktop: GOTABWM'
vgate_assert 01 serial-contains 'ctrl+space opens the app launcher.'
vgate_assert 01 serial-contains 'wm: present_seq='
# The seat's own window lifecycle, with the kernel-clamped rect (4000,3000 clamped to the
# 1280x720 scanout: x=1024, y=528).
vgate_assert 01 serial-contains 'gotabwm: win open id='
vgate_assert 01 serial-contains 'gotabwm: win rect x=1024 y=528 w=256 h=192'
vgate_assert 01 serial-contains 'gotabwm: win focus'
vgate_assert 01 serial-contains 'gotabwm: win blur'
vgate_assert 01 serial-contains 'gotabwm: win close'
vgate_assert 01 serial-contains 'gotabwm: win gone'

# --- the DEFAULT seat's Go panel writes the setting ---
vgate_assert 01 serial-contains 'exec: loaded GOSET.ELF'
vgate_assert 01 serial-contains 'goset: open id='
vgate_assert 01 serial-contains 'goset: ready keys=13 wm=gotabwm theme=dark mode=rw'
vgate_assert 01 serial-contains 'goset: set keyboard_layout=de'
vgate_assert 01 serial-contains 'goset: set wm=tabwm'
vgate_assert 01 serial-contains 'goset: saved keys=13 wm=tabwm theme=dark'
vgate_assert 01 serial-contains 'goset OK'

vgate_assert 01 share-equals SETTINGS.TXT settings-panel.expected

vgate_assert 01 serial-contains 'gotabwm: tabs empty'

# --- and still hosts GOCALC.ELF ---
vgate_assert 01 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 01 serial-contains 'gotabwm: rpc declare id='
vgate_assert 01 serial-contains 'gocalc: declare accepted'
vgate_assert 01 serial-contains 'gotabwm: host focus id='
vgate_assert 01 serial-contains 'gotabwm: host view id='
vgate_assert 01 serial-contains 'gocalc: present'
vgate_assert 01 serial-contains 'gotabwm: host close id='
vgate_assert 01 serial-contains 'gocalc: close'
vgate_assert 01 serial-contains 'gotabwm: host done'

vgate_assert 01 serial-contains 'gotabwm: close'
vgate_assert 01 serial-contains 'gotabwm OK'
vgate_assert 01 serial-contains 'wm: unregistered, shim resumed'

# --- the manifest on the share is the versioned schema ---
vgate_assert 01 python-archive tools/gate/spec-support/go-wm-default.pyar assert-01-python-01

vgate_assert 01 python-archive tools/gate/spec-support/go-wm-default.pyar assert-01-python-02

vgate_assert 01 snapshot-archive 'screen-after' tools/gate/spec-support/go-wm-default.pyar assert-01-snapshot-01

# --- boot 02: the PANEL's `wm=tabwm` from boot 01 -> the Zig fallback seat ---
vgate_file script-02.txt <<'EOF'
vf rm SESSION.TABS
settings get keyboard_layout
settings get idle_minutes
tabwm
exec GOSH.ELF -c "help desktop"
echo rx-m59-fallback-ok
EOF

vgate_run 02 -- \
    --screen '$RUN_DIR/screen-02' \
    --script '$RUN_DIR/script-02.txt' \
    --script-after 'tabwm: registered' \
    --script-expect 'rx-m59-fallback-ok' --script-expect-tail 5 --timeout 300

vgate_assert 02 serial-contains 'wm: autostart tabwm (settings wm=tabwm)'
vgate_assert 02 serial-contains 'settings: keyboard_layout=de'
vgate_assert 02 serial-contains 'settings: idle_minutes=5'
vgate_assert 02 serial-contains 'tabwm: registered'
vgate_assert 02 serial-contains 'tabwm: sidebar-rendered'
vgate_assert 02 serial-contains 'tabwm: registered pid='
vgate_assert 02 serial-contains 'Desktop: TABWM'
vgate_assert 02 serial-absent 'ctrl+space opens the app launcher.'
vgate_assert 02 serial-contains 'rx-m59-fallback-ok'

# --- corrupt settings fail closed, then heal ---
vgate_file script-03.txt <<'EOF'
vf open SETTINGS.TXT
vf truncate 0 0
vf write 0 64
vf close 0
echo rx-m66b-corrupt-staged
EOF

vgate_run 03 -- \
    --screen '$RUN_DIR/screen-03' \
    --script '$RUN_DIR/script-03.txt' \
    --script-expect 'rx-m66b-corrupt-staged' --timeout 300

vgate_assert 03 serial-contains 'wm: autostart tabwm (settings wm=tabwm)'
vgate_assert 03 serial-contains 'vf: open SETTINGS.TXT h=0'
vgate_assert 03 serial-contains 'vf: truncate 0 size=0 ok'
vgate_assert 03 serial-contains 'vf: write 0 n=64 wrote=64 chunks=1'
vgate_assert 03 serial-contains 'vf: close 0 ok'
vgate_assert 03 serial-contains 'rx-m66b-corrupt-staged'

# The closing `settings set` then heals the file through the crash-safe save (temp + fsync +
# delete/rename, never an in-place truncate), and the share assert below byte-compares the
# healed bytes.
vgate_file script-04.txt <<'EOF'
settings set wm tabwm
settings set keyboard_layout de
echo rx-m66b-corrupt-ok
EOF

vgate_run 04 -- \
    --screen '$RUN_DIR/screen-04' \
    --script '$RUN_DIR/script-04.txt' \
    --script-after 'gotabwm: settings bad' \
    --script-expect 'rx-m66b-corrupt-ok' --timeout 300

vgate_assert 04 serial-contains 'settings: SETTINGS.TXT refused (defaults in force)'
vgate_assert 04 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 04 serial-contains 'gotabwm: registered'
vgate_assert 04 serial-contains 'gotabwm: settings bad'
vgate_assert 04 serial-contains 'settings: wm=tabwm (persisted)'
vgate_assert 04 serial-contains 'settings: keyboard_layout=de (persisted)'
vgate_assert 04 serial-contains 'rx-m66b-corrupt-ok'

vgate_assert 04 share-equals SETTINGS.TXT settings-healed.expected

vgate_assert 04 python-archive tools/gate/spec-support/go-wm-default.pyar assert-04-python-01

# --- the snapshot bundle, and the restore DRILL ---

vgate_file script-05.txt <<'EOF'
settings set wm gotabwm
settings set theme light
echo rx-m81g-prep-ok
EOF

vgate_run 05 -- \
    --screen '$RUN_DIR/screen-05' \
    --script '$RUN_DIR/script-05.txt' \
    --script-expect 'rx-m81g-prep-ok' --timeout 300

vgate_assert 05 serial-contains 'settings: wm=gotabwm (persisted)'
vgate_assert 05 serial-contains 'settings: theme=light (persisted)'

vgate_assert 05 share-equals SETTINGS.TXT settings-snapshot.expected

# Without it the seat sits in `win blur timeout` and never reaches the loop that handles keys —
# the first run stalled there for the full 300 s and no chord was ever read.
vgate_file script-06-focus.txt --shared focus-0

vgate_file script-06.txt <<'EOF'
settings set theme dark
write SNAPSHOT.RESTORE 1
echo rx-m81g-snapshot-staged
EOF

vgate_run 06 -- \
    --screen '$RUN_DIR/screen-06' \
    --via-virtio \
    --script '$RUN_DIR/script-06-focus.txt' \
    --script-after 'gotabwm: win focus' \
    --input-chords 'ctrl-shift-s' \
    --input-chords-after 'gotabwm: win gone' \
    --script2 '$RUN_DIR/script-06.txt' \
    --script2-after 'gotabwm: snapshot saved' \
    --script-expect 'rx-m81g-snapshot-staged' --timeout 300

vgate_assert 06 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 06 serial-contains 'gotabwm: registered'
# The capture marker, printed only after the crash-safe publish returned.
vgate_assert 06 serial-contains 'gotabwm: snapshot saved bytes='

vgate_assert 06 serial-contains 'settings: theme=dark (persisted)'
vgate_assert 06 share-equals SNAPSHOT.RESTORE '1'
vgate_assert 06 serial-contains 'rx-m81g-snapshot-staged'

vgate_assert 06 python-archive tools/gate/spec-support/go-wm-default.pyar assert-06-python-01

vgate_assert 06 python-archive tools/gate/spec-support/go-wm-default.pyar assert-06-python-02

vgate_file script-07.txt <<'EOF'
write SNAPSHOT.BUNDLE corrupted
write SNAPSHOT.RESTORE 1
echo rx-m81g-corrupt-staged
EOF

vgate_run 07 -- \
    --screen '$RUN_DIR/screen-07' \
    --script '$RUN_DIR/script-07.txt' \
    --script-after 'gotabwm: tokens theme=' \
    --script-expect 'rx-m81g-corrupt-staged' --timeout 300

vgate_assert 07 serial-contains 'gotabwm: snapshot restore bytes='

vgate_assert 07 serial-contains 'gotabwm: tokens theme=light'
vgate_assert 07 serial-contains 'gotabwm: settings wm=gotabwm'

vgate_assert 07 share-equals SETTINGS.TXT settings-snapshot.expected

vgate_assert 07 python-archive tools/gate/spec-support/go-wm-default.pyar assert-07-python-01

vgate_assert 07 share-equals SNAPSHOT.BUNDLE 'corrupted'
vgate_assert 07 share-equals SNAPSHOT.RESTORE '1'
vgate_assert 07 serial-contains 'rx-m81g-corrupt-staged'

vgate_file script-08.txt <<'EOF'
vf rm SNAPSHOT.BUNDLE
write SNAPSHOT.RESTORE 1
echo rx-m81g-absent-staged
EOF

vgate_run 08 -- \
    --screen '$RUN_DIR/screen-08' \
    --script '$RUN_DIR/script-08.txt' \
    --script-after 'gotabwm: tokens theme=' \
    --script-expect 'rx-m81g-absent-staged' --timeout 300

vgate_assert 08 serial-contains 'gotabwm: snapshot bad header'

vgate_assert 08 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 08 serial-contains 'gotabwm: registered'
vgate_assert 08 serial-contains 'gotabwm: tokens theme=light'

vgate_assert 08 share-equals SETTINGS.TXT settings-snapshot.expected

vgate_assert 08 python-archive tools/gate/spec-support/go-wm-default.pyar assert-08-python-01
vgate_assert 08 serial-absent 'gotabwm: snapshot restore'
vgate_assert 08 share-equals SNAPSHOT.RESTORE '1'
vgate_assert 08 serial-contains 'rx-m81g-absent-staged'

vgate_file script-09.txt <<'EOF'
echo rx-m81g-absent-ok
EOF

vgate_run 09 -- \
    --screen '$RUN_DIR/screen-09' \
    --script '$RUN_DIR/script-09.txt' \
    --script-after 'gotabwm: snapshot missing' \
    --script-expect 'rx-m81g-absent-ok' --timeout 300

vgate_assert 09 serial-contains 'gotabwm: snapshot missing'
# A missing bundle is NOT a corrupt one: the two lines must not be confused.
vgate_assert 09 serial-absent 'gotabwm: snapshot bad'
vgate_assert 09 serial-absent 'gotabwm: snapshot restore'
vgate_assert 09 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 09 share-equals SETTINGS.TXT settings-snapshot.expected
vgate_assert 09 serial-contains 'rx-m81g-absent-ok'

vgate_assert 09 python-archive tools/gate/spec-support/go-wm-default.pyar assert-09-python-01

vgate_assert 09 python-archive tools/gate/spec-support/go-wm-default.pyar assert-09-python-02

# --- settings broadcast reaches a live second app ---
# A persisted session means the rebooted default seat does not auto-open the first-boot GOSH
# workspace — and under the restore's own re-exec is what puts GOCALC on the strip, subscribed
# to theme.
vgate_file script-10.txt <<'EOF'
settings set wm gotabwm
settings set keyboard_layout us
settings set theme dark
reboot
EOF

vgate_file script-10-seat.txt --shared focus-0

vgate_file script-10-publish.txt --shared goset

vgate_run 10 -- \
    --screen '$RUN_DIR/screen-10' \
    --via-virtio \
    --script '$RUN_DIR/script-10.txt' \
    --script2 '$RUN_DIR/script-10-seat.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-string $'theme=light\n' \
    --input-string-after 'goset: ready ' \
    --script3 '$RUN_DIR/script-10-publish.txt' \
    --script3-after 'gocalc: settings subscribed key=theme' \
    --script-expect 'gocalc: settings repaint key=theme value=light' \
    --script-expect-tail 30 --timeout 420

vgate_assert 10 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 10 serial-contains 'gotabwm: settings wm=gotabwm'
vgate_assert 10 serial-contains 'gotabwm: session load n='
vgate_assert 10 serial-absent 'gotabwm: first-boot workspace'

vgate_assert 10 serial-absent 'gotabwm: welcome tour'
vgate_assert 10 serial-absent 'gowelcome: open id='

vgate_assert 10 serial-contains 'gotabwm: session exec GOCALC.ELF'
vgate_assert 10 serial-contains 'gocalc: settings subscribed key=theme'
vgate_assert 10 serial-contains 'exec: loaded GOSET.ELF'
vgate_assert 10 serial-contains 'goset: set theme=light'
vgate_assert 10 serial-contains 'goset: saved '
vgate_assert 10 serial-contains 'gotabwm: settings subscribe pid='
vgate_assert 10 serial-contains 'gotabwm: settings broadcast key=theme listeners=1'
vgate_assert 10 serial-contains 'gocalc: settings repaint key=theme value=light'
vgate_assert 10 serial-absent 'gocalc: close'
vgate_assert 10 serial-absent 'gocalc OK'
vgate_assert 10 python-archive tools/gate/spec-support/go-wm-default.pyar assert-10-python-01

vgate_assert 10 python-archive tools/gate/spec-support/go-wm-default.pyar assert-10-python-02

# This separate boot avoids confusing a transport race with settings persistence.
vgate_file script-11-focus.txt --shared focus-0

vgate_file script-11-panel.txt <<'EOF'
set GOMAXPROCS=1
exec GOSET.ELF
EOF

# The panel exec waits on `session live`, not `win gone`: the restore fan-out runs BETWEEN those
# markers, so an exec gated on win gone lands mid-restore — ahead of the settle's focus raise,
# beside any restored row.
vgate_run 11 -- \
    --screen '$RUN_DIR/screen-11' \
    --via-virtio \
    --script '$RUN_DIR/script-11-focus.txt' \
    --script-after 'gotabwm: win focus' \
    --script2 '$RUN_DIR/script-11-panel.txt' \
    --script2-after 'gotabwm: session live n=' \
    --input-string $'idle_minutes=7\n' \
    --input-string-after 'goset: ready ' \
    --script-expect 'goset: saved keys=13 wm=gotabwm theme=light' \
    --script-expect-tail 10 --timeout 300

vgate_assert 11 serial-contains 'gotabwm: session live n='
vgate_assert 11 serial-contains 'goset: ready keys=13 wm=gotabwm theme=light mode=rw'
vgate_assert 11 serial-contains 'goset: set idle_minutes=7'
vgate_assert 11 serial-contains 'goset: saved keys=13 wm=gotabwm theme=light'
vgate_assert 11 share-contains SETTINGS.TXT 'idle_minutes=7'

vgate_file script-12.txt <<'EOF'
settings get idle_minutes
echo rx-m83f-persisted
EOF

vgate_run 12 -- \
    --screen '$RUN_DIR/screen-12' \
    --script '$RUN_DIR/script-12.txt' \
    --script-expect 'rx-m83f-persisted' --timeout 300

vgate_assert 12 serial-contains 'settings: idle_minutes=7'
vgate_assert 12 share-contains SETTINGS.TXT 'idle_minutes=7'
vgate_assert 12 serial-contains 'rx-m83f-persisted'

vgate_assert 12 python-archive tools/gate/spec-support/go-wm-default.pyar assert-12-python-01

# --- notifications policy, the persisted halves ---
# Boots 13-16 prove what a restart must not lose or resurrect wrongly.
# The seat's history file is /host/NOTIFY.HIST, written through the same crash-safe publish as
# SETTINGS.TXT (temp + fsync + delete/rename); a stale NOTIFY.HIST~ on the share after a publish
# would mean the rename never ran.

vgate_setup_python_archive tools/gate/spec-support/go-wm-default.pyar setup-06

vgate_file script-13-focus.txt --shared focus-0

vgate_file script-13-panel.txt <<'EOF'
set GOMAXPROCS=1
exec GOSET.ELF
EOF

vgate_run 13 -- \
    --screen '$RUN_DIR/screen-13' \
    --via-virtio \
    --script '$RUN_DIR/script-13-focus.txt' \
    --script-after 'gotabwm: win focus' \
    --script2 '$RUN_DIR/script-13-panel.txt' \
    --script2-after 'gotabwm: session live n=' \
    --input-string $'notify_dnd=on\n' \
    --input-string-after 'goset: ready ' \
    --script-expect 'gotabwm: notify dnd=on via=settings' \
    --script-expect-tail 10 --timeout 300

vgate_assert 13 serial-contains 'gotabwm: session live n='
vgate_assert 13 serial-contains 'goset: ready keys=13 wm=gotabwm theme=light mode=rw'
vgate_assert 13 serial-contains 'goset: set notify_dnd=on'
vgate_assert 13 serial-contains 'goset: saved keys=13 wm=gotabwm theme=light'
vgate_assert 13 share-contains SETTINGS.TXT 'notify_dnd=on'

vgate_assert 13 serial-contains 'gotabwm: notify dnd=on via=settings'
vgate_assert 13 serial-contains 'gotabwm: settings broadcast key=notify_dnd listeners=0'

vgate_assert 13 serial-absent 'gotabwm: notify dnd=on via=boot'
vgate_assert 13 serial-absent 'gotabwm: notify history'
vgate_assert 13 python-archive tools/gate/spec-support/go-wm-default.pyar assert-13-python-01

vgate_file script-14.txt <<'EOF'
settings get notify_dnd
vf open NOTIFY.HIST
vf write 0 64
vf close 0
echo rx-m82d2-history-staged
EOF

vgate_run 14 -- \
    --screen '$RUN_DIR/screen-14' \
    --script '$RUN_DIR/script-14.txt' \
    --script-after 'gotabwm: mode ' \
    --script-expect 'rx-m82d2-history-staged' --timeout 300

vgate_assert 14 serial-contains 'settings: notify_dnd=on'
vgate_assert 14 serial-contains 'gotabwm: notify dnd=on via=boot'
vgate_assert 14 serial-contains 'vf: open NOTIFY.HIST h=0'
vgate_assert 14 serial-contains 'vf: write 0 n=64 wrote=64 chunks=1'
vgate_assert 14 serial-contains 'vf: close 0 ok'
vgate_assert 14 serial-contains 'rx-m82d2-history-staged'

vgate_assert 14 serial-absent 'gotabwm: notify history'
vgate_assert 14 python-archive tools/gate/spec-support/go-wm-default.pyar assert-14-python-01

# The run must reach the seat's first PRESENT before it ends, or the "healed before the first
# paint" order below has nothing to compare: the run ends on its own marker, and a seat still
# holding its startup probe never ticks (boot 01's `dui focus 0`, phase one, is what lets the
# composite loop start).
vgate_file script-15-focus.txt --shared focus-0

vgate_file script-15.txt <<'EOF'
echo rx-m82d2-heal-ok
EOF

vgate_run 15 -- \
    --screen '$RUN_DIR/screen-15' \
    --script '$RUN_DIR/script-15-focus.txt' \
    --script-after 'gotabwm: win focus' \
    --script2 '$RUN_DIR/script-15.txt' \
    --script2-after 'gotabwm: present' \
    --script-expect 'rx-m82d2-heal-ok' --timeout 300

vgate_assert 15 serial-contains 'gotabwm: notify history bad'
vgate_assert 15 serial-contains 'gotabwm: notify history healed'
vgate_assert 15 serial-contains 'gotabwm: notify history write n=0'
vgate_assert 15 serial-absent 'gotabwm: notify history restore'
vgate_assert 15 serial-absent 'gotabwm: notify history write fail'

vgate_assert 15 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 15 serial-contains 'gotabwm: notify dnd=on via=boot'
vgate_assert 15 serial-contains 'rx-m82d2-heal-ok'

vgate_assert 15 share-equals NOTIFY.HIST notify-empty.expected
vgate_assert 15 python-archive tools/gate/spec-support/go-wm-default.pyar assert-15-python-01

vgate_file script-16.txt <<'EOF'
echo rx-m82d2-healed-ok
EOF

vgate_run 16 -- \
    --screen '$RUN_DIR/screen-16' \
    --script '$RUN_DIR/script-16.txt' \
    --script-after 'gotabwm: mode ' \
    --script-expect 'rx-m82d2-healed-ok' --timeout 300

vgate_assert 16 serial-contains 'gotabwm: notify history restore n=0'
vgate_assert 16 serial-absent 'gotabwm: notify history bad'
vgate_assert 16 serial-absent 'gotabwm: notify history healed'
vgate_assert 16 serial-absent 'gotabwm: notify history write'
vgate_assert 16 serial-contains 'gotabwm: notify dnd=on via=boot'
vgate_assert 16 serial-contains 'rx-m82d2-healed-ok'
vgate_assert 16 share-equals NOTIFY.HIST notify-empty.expected

vgate_assert 16 python-archive tools/gate/spec-support/go-wm-default.pyar assert-16-python-01

# --- the timezone row persists ---
vgate_file script-17-focus.txt --shared focus-0

vgate_file script-17-panel.txt <<'EOF'
set GOMAXPROCS=1
exec GOSET.ELF
EOF

vgate_run 17 -- \
    --screen '$RUN_DIR/screen-17' \
    --via-virtio \
    --script '$RUN_DIR/script-17-focus.txt' \
    --script-after 'gotabwm: win focus' \
    --script2 '$RUN_DIR/script-17-panel.txt' \
    --script2-after 'gotabwm: session live n=' \
    --input-string $'timezone=UTC+05:30\n' \
    --input-string-after 'goset: ready ' \
    --script-expect 'goset: saved keys=13 wm=gotabwm theme=light' \
    --script-expect-tail 10 --timeout 300

vgate_assert 17 serial-contains 'gotabwm: session live n='
vgate_assert 17 serial-contains 'goset: ready keys=13 wm=gotabwm theme=light mode=rw'
vgate_assert 17 serial-contains 'goset: set timezone=UTC+05:30'
vgate_assert 17 serial-contains 'goset: saved keys=13 wm=gotabwm theme=light'
vgate_assert 17 share-contains SETTINGS.TXT 'timezone=UTC+05:30'

vgate_file script-18.txt <<'EOF'
settings get timezone
echo rx-m83c-tz-persisted
EOF

vgate_run 18 -- \
    --screen '$RUN_DIR/screen-18' \
    --script '$RUN_DIR/script-18.txt' \
    --script-expect 'rx-m83c-tz-persisted' --timeout 300

vgate_assert 18 serial-contains 'settings: timezone=UTC+05:30'
vgate_assert 18 share-contains SETTINGS.TXT 'timezone=UTC+05:30'
vgate_assert 18 serial-contains 'rx-m83c-tz-persisted'

vgate_assert 18 python-archive tools/gate/spec-support/go-wm-default.pyar assert-18-python-01

vgate_file script-m91-observe.txt <<'EOF'
echo m91-fixture-ready
EOF
vgate_run 19 -- \
    --screen '$RUN_DIR/screen-19' --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-m91-observe.txt' --script-after 'gosh: prompt' \
    --snapshot-after 'gotabwm: launcher presented' \
    --snapshot-out '$RUN_DIR/menu-19' \
    --pointer-virtio '272,702,c' \
    --pointer-virtio-after 'gosh: prompt' \
    --input-chords 'g,o,t,e,r,m,return' \
    --input-chords-after 'gotabwm: launcher presented' \
    --input-string $'source /host/M91-WORKFLOW.SH\n' \
    --input-string-after 'goterm: prompt' \
    --script-expect 'goterm: done status=0' --script-expect-tail 4 --timeout 180
vgate_assert 19 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 19 serial-contains 'gotabwm: mode live'
vgate_assert 19 serial-contains 'gotabwm: first-boot workspace'

vgate_assert 19 serial-contains 'gotabwm: welcome tour'
vgate_assert 19 serial-contains 'gowelcome: open id='
vgate_assert 19 serial-contains 'gowelcome: declare accepted'
vgate_assert 19 serial-contains 'gowelcome: present'
vgate_assert 19 serial-contains 'gosh: declare accepted'
vgate_assert 19 serial-contains 'gosh: prompt'
vgate_assert 19 serial-exact 'gotabwm: launcher exec GOTERM.ELF' 1
vgate_assert 19 serial-contains 'goterm: declare accepted'
vgate_assert 19 serial-contains 'goterm: attached'
vgate_assert 19 serial-contains 'goterm: line source /host/M91-WORKFLOW.SH'
vgate_assert 19 serial-contains 'goterm: done status=0'
vgate_assert 19 serial-absent 'gotabwm: launcher exec GOEDIT.ELF'
vgate_assert 19 serial-absent 'gotabwm: reorder '
vgate_assert 19 serial-absent 'dui: term sel '
vgate_assert 19 python-archive tools/gate/spec-support/go-wm-default.pyar assert-19-python-01
vgate_assert 19 snapshot-archive 'menu-19-*.raw' tools/gate/spec-support/go-wm-default.pyar assert-19-snapshot-01

vgate_file script-m91-relaunch.txt <<'EOF'
set GOMAXPROCS=1
EOF

vgate_run 20 -- \
    --screen '$RUN_DIR/screen-20' --via-virtio \
    --script '$RUN_DIR/script-m91-relaunch.txt' \
    --script-after 'gotabwm: present' \
    --input-string $'cat /host/M91-1925.RECEIPT\n' \
    --input-string-after 'goterm: prompt' \
    --pointer-virtio '272,702,d;272,702,u;120,199,d;120,199,u' \
    --pointer-virtio-after 'goterm: done status=0' \
    --input-chords 'w,o,r,k,e,d,return,ctrl-s' \
    --input-chords-after 'goedit: present' \
    --input-chords2 'ctrl-2' \
    --input-chords2-after 'goedit: saved' \
    --script-expect 'gotabwm: alt-tab id=' --script-expect-tail 4 --timeout 180
vgate_assert 20 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 20 serial-contains 'gotabwm: mode live'
vgate_assert 20 serial-contains 'gotabwm: session load n=2 mode=restore'
vgate_assert 20 serial-contains 'goterm: line cat /host/M91-1925.RECEIPT'
vgate_assert 20 serial-contains 'goterm: done status=0'
vgate_assert 20 serial-exact 'gotabwm: launcher exec GOEDIT.ELF' 1
vgate_assert 20 serial-contains 'goedit: dirty'
vgate_assert 20 serial-contains 'goedit: saved /host/EDIT/SEED.TXT n=23'
vgate_assert 20 python-archive tools/gate/spec-support/go-wm-default.pyar assert-20-python-01

vgate_assert 20 python-archive tools/gate/spec-support/go-wm-default.pyar assert-20-python-02

vgate_file script-21.txt <<'EOF'
echo rx-m132b-ready
EOF

vgate_file script2-21.txt <<'EOF'
vf rm GOCLOCK.ELF
EOF

vgate_run 21 -- \
    --screen '$RUN_DIR/screen-21' --via-virtio \
    --script '$RUN_DIR/script-21.txt' \
    --script-after 'gotabwm: mode live' \
    --input-chords 'ctrl-space,g,o,c,l,o,c,k,return' \
    --input-chords-after 'gotabwm: present' \
    --script2 '$RUN_DIR/script2-21.txt' \
    --script2-after 'gotabwm: launcher open n=' \
    --script-expect 'gotabwm: launcher missing GOCLOCK.ELF' --timeout 300

vgate_assert 21 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 21 serial-contains 'gotabwm: mode live'

vgate_assert 21 serial-contains 'gotabwm: apps decode n=32 v=2 schema=2'
vgate_assert 21 serial-contains 'gotabwm: launcher open n=32'

vgate_assert 21 serial-contains 'gotabwm: launcher filter q=goclock n=2'

vgate_assert 21 serial-contains 'gotabwm: launcher missing GOCLOCK.ELF'
vgate_assert 21 serial-contains 'gotabwm: refusal ENOENT exec GOCLOCK.ELF act=retry'
vgate_assert 21 serial-absent 'exec: loaded GOCLOCK.ELF'
vgate_assert 21 serial-absent 'gotabwm: launcher exec GOCLOCK.ELF'

# --- run 22: GOWELCOME's thin owning leg ---
# The face chain (open/declare/present/ready) replays under a monitor exec, then two tour
# buttons answer through digit keys — the tour's documented keyboard spelling of the launcher
# row (tour.go digitLaunch rides the same a.launch path a click takes, so no canvas-geometry
# click is needed).
# Boot 19 already proves the seat's first-boot exec reaches the tour's face; this is the app's
# OWN leg — the registry row's pin.
vgate_file script-22.txt <<'EOF'
set GOMAXPROCS=1
exec GOWELCOME.ELF
EOF

vgate_run 22 -- \
    --screen '$RUN_DIR/screen-22' --via-virtio \
    --script '$RUN_DIR/script-22.txt' \
    --script-after 'gotabwm: mode live' \
    --input-chords '2' \
    --input-chords-after 'gowelcome: ready' \
    --input-chords2 '4' \
    --input-chords2-after 'gowelcome: unavailable GOFILES.ELF' \
    --script-expect 'gowelcome: launch GOTERM.ELF' --script-expect-tail 5 \
    --timeout 300

vgate_assert 22 serial-absent 'gowelcome: launch fail GOFILES.ELF'
vgate_assert 22 serial-absent 'gowelcome: launch GOFILES.ELF'
vgate_assert 22 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 22 serial-contains 'gotabwm: mode live'
vgate_assert 22 serial-contains 'exec: loaded GOWELCOME.ELF'
vgate_assert 22 serial-contains 'gowelcome: open id='
vgate_assert 22 serial-contains 'gowelcome: declare accepted'
vgate_assert 22 serial-contains 'gowelcome: present'
vgate_assert 22 serial-contains 'gowelcome: ready'
vgate_assert 22 serial-contains 'gowelcome: unavailable GOFILES.ELF'
vgate_assert 22 serial-contains 'gowelcome: launch GOTERM.ELF'

vgate_assert 22 serial-contains 'goterm: open id='
vgate_assert 22 serial-contains 'goterm: declare accepted'

vgate_setup_python_archive tools/gate/spec-support/go-wm-default.pyar setup-07

vgate_file terminal-observe.txt <<'EOF_OBSERVE'
echo rx-terminal-first-observing
EOF_OBSERVE

# The second raw scanout must include the repainted prompt after the terminal-first relayout,
# not merely the state at the command receipt.
vgate_file terminal-first-shot.txt <<'EOF_SHOT'
timer probe 5000
EOF_SHOT

vgate_run 23 -- \
    --screen '$RUN_DIR/screen-23' --cvc-file '$RUN_DIR/terminal-first' \
    --script '$RUN_DIR/terminal-observe.txt' --script-after 'goterm: prompt' \
    --input-chords 's,o,u,r,c,e,space,/,h,o,s,t,/,Q,Z,X,Q,1,.,S,H,return,e,x,i,t,return' \
    --input-chords-after 'goterm: prompt' \
    --snapshot-after 'goterm: done status=1' --snapshot-after 'timer probe ms=5000 late_us=' --snapshot-out '$RUN_DIR/terminal-first' \
    --script2 '$RUN_DIR/terminal-first-shot.txt' \
    --script2-after 'goterm: done status=127' \
    --pointer-virtio '272,702,d;272,702,u;272,702,d;272,702,u;120,151,d;120,151,u' \
    --pointer-virtio-after 'goterm: restart' \
    --input-chords2 'ctrl-1,ctrl-u,ctrl-u,s,o,u,r,c,e,space,/,h,o,s,t,/,Q,Z,X,Q,2,.,S,H,return,e,c,h,o,space,b,a,c,k,return' \
    --input-chords2-after 'gocalc: present' \
    --script-expect 'goterm: line echo back' --script-expect-tail 4 --timeout 135

vgate_assert 23 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 23 serial-exact 'gotabwm: startup terminal presented' 1
vgate_assert 23 serial-exact 'gotabwm: orient hint' 1
vgate_assert 23 serial-contains 'goterm: line source /host/QZXQ1.SH'
vgate_assert 23 serial-contains 'goterm: line source /host/QZXQ2.SH'
vgate_assert 23 serial-contains 'goterm: restart'
vgate_assert 23 serial-contains 'gotabwm: startup desktop'
vgate_assert 23 serial-exact 'gotabwm: launcher exec GOCALC.ELF' 1
vgate_assert 23 serial-contains 'goterm: line echo back'
vgate_assert 23 serial-absent 'gotabwm: startup terminal lost'
vgate_assert 23 serial-absent 'gotabwm: welcome tour'

vgate_assert 23 python-archive tools/gate/spec-support/go-wm-default.pyar assert-23-python-01

vgate_assert 23 snapshot-archive 'terminal-first-0.raw' tools/gate/spec-support/go-wm-default.pyar assert-23-snapshot-01

vgate_assert 23 snapshot-archive 'terminal-first-1.raw' tools/gate/spec-support/go-wm-default.pyar assert-23-snapshot-02

vgate_run 24 -- \
    --screen '$RUN_DIR/screen-24' --cvc-file '$RUN_DIR/terminal-first' \
    --script '$RUN_DIR/terminal-observe.txt' --script-after 'goterm: prompt' \
    --script-expect 'rx-terminal-first-observing' --script-expect-tail 4 --timeout 120
vgate_assert 24 serial-contains 'gotabwm: session load n=2 mode=restore'
vgate_assert 24 serial-contains 'gotabwm: session exec GOTERM.ELF'
vgate_assert 24 serial-contains 'gotabwm: session exec GOCALC.ELF'
vgate_assert 24 serial-absent 'gotabwm: startup terminal presented'
vgate_assert 24 serial-absent 'gotabwm: orient hint'
vgate_assert 24 serial-absent 'gowelcome: open id='

vgate_run 25 -- \
    --screen '$RUN_DIR/screen-25' --cvc-file '$RUN_DIR/terminal-close' \
    --script '$RUN_DIR/terminal-observe.txt' --script-after 'goterm: prompt' \
    --input-chords 'e,x,i,t,return' --input-chords-after 'goterm: prompt' \
    --input-chords2 'ctrl-space,g,o,t,e,r,m,return' \
    --input-chords2-after 'gotabwm: startup terminal lost released' \
    --script-expect 'gotabwm: launcher exec GOTERM.ELF' --script-expect-tail 6 --timeout 120
vgate_assert 25 serial-exact 'gotabwm: startup terminal presented' 1
vgate_assert 25 serial-contains 'goterm: line exit'
vgate_assert 25 serial-contains 'gotabwm: startup terminal lost released'
vgate_assert 25 serial-exact 'goterm: prompt' 2
vgate_assert 25 serial-absent 'goterm: restart'

vgate_run 26 -- \
    --screen '$RUN_DIR/screen-26' --cvc-file '$RUN_DIR/terminal-setting' \
    --script '$RUN_DIR/terminal-observe.txt' --script-after 'goterm: prompt' \
    --input-chords 'ctrl-space,g,o,s,e,t,return' --input-chords-after 'goterm: prompt' \
    --input-string $'startup_view=desktop\n' --input-string-after 'goset: ready' \
    --script-expect 'goset: saved ' --timeout 120
vgate_assert 26 serial-contains 'gotabwm: startup desktop'
vgate_assert 26 serial-contains 'gotabwm: launcher exec GOSET.ELF'
vgate_assert 26 serial-contains 'goset: saved '
vgate_assert 26 python-archive tools/gate/spec-support/go-wm-default.pyar assert-26-python-01

vgate_run 27 -- \
    --screen '$RUN_DIR/screen-27' --cvc-file '$RUN_DIR/terminal-setting' \
    --script '$RUN_DIR/terminal-observe.txt' --script-after 'gosh: prompt' \
    --script-expect 'rx-terminal-first-observing' --script-expect-tail 4 --timeout 120
vgate_assert 27 serial-contains 'gotabwm: first-boot workspace'
vgate_assert 27 serial-contains 'gosh: prompt'
vgate_assert 27 serial-absent 'gotabwm: startup terminal presented'

vgate_run 28 -- \
    --screen '$RUN_DIR/screen-28' --cvc-file '$RUN_DIR/terminal-missing' \
    --script '$RUN_DIR/terminal-observe.txt' --script-after 'gosh: prompt' \
    --input-chords 'ctrl-space' --input-chords-after 'gosh: prompt' \
    --script-expect 'gotabwm: launcher presented' --timeout 120
vgate_assert 28 serial-exact 'gotabwm: startup terminal lost launch' 1
vgate_assert 28 serial-contains 'gotabwm: launcher presented'
vgate_assert 28 serial-absent 'gotabwm: startup terminal presented'

# Fresh profile: no onboarding key before the command. Dismiss in chrome,
# restart the shell, then cold boot the same share without a saved desktop.
vgate_run 29 -- \
    --screen '$RUN_DIR/screen-29' --cvc-file '$RUN_DIR/terminal-tour' \
    --script '$RUN_DIR/terminal-observe.txt' --script-after 'goterm: prompt' \
    --input-chords 'e,c,h,o,space,f,i,r,s,t,return' --input-chords-after 'goterm: prompt' \
    --pointer-virtio '570,702,d;570,702,u' --pointer-virtio-after 'goterm: done status=0' \
    --input-chords2 'e,x,i,t,return' --input-chords2-after 'gotabwm: orient dismissed' \
    --script-expect 'goterm: restart' --script-expect-tail 3 --timeout 90
vgate_assert 29 serial-exact 'gotabwm: orient hint' 1
vgate_assert 29 serial-exact 'goterm: line echo first' 1
vgate_assert 29 serial-exact 'gotabwm: orient dismissed' 1
vgate_assert 29 serial-absent 'gowelcome: open id='

vgate_run 30 -- \
    --screen '$RUN_DIR/screen-30' --cvc-file '$RUN_DIR/terminal-tour' \
    --script '$RUN_DIR/terminal-observe.txt' --script-after 'goterm: prompt' \
    --input-chords 'o,r,i,e,n,t,space,s,t,a,r,t,return' --input-chords-after 'goterm: prompt' \
    --input-chords2 'a' --input-chords2-after 'gowelcome: ready' \
    --input-string $'echo returned\n' --input-string-after 'gotabwm: welcome return id=' \
    --script-expect 'goterm: line echo returned' --script-expect-tail 3 --timeout 90
vgate_assert 30 serial-contains 'gotabwm: startup terminal presented'
vgate_assert 30 serial-absent 'gotabwm: orient hint'
vgate_assert 30 serial-absent 'gotabwm: welcome tour'
vgate_assert 30 serial-exact 'goterm: line orient start' 1
vgate_assert 30 serial-exact 'gowelcome: ready' 1
vgate_assert 30 serial-contains 'gowelcome: skip all'
vgate_assert 30 serial-absent 'gowelcome: done'
vgate_assert 30 serial-exact 'goterm: line echo returned' 1

vgate_run 31 -- \
    --screen '$RUN_DIR/screen-31' --cvc-file '$RUN_DIR/terminal-tour' \
    --script '$RUN_DIR/terminal-observe.txt' --script-after 'goterm: prompt' \
    --script-expect 'rx-terminal-first-observing' --script-expect-tail 4 --timeout 90
vgate_assert 31 serial-contains 'gotabwm: session load n=1 mode=restore'
vgate_assert 31 serial-contains 'gotabwm: session exec GOTERM.ELF'
vgate_assert 31 serial-absent 'gotabwm: orient hint'
vgate_assert 31 serial-absent 'gowelcome: open id='

# A deliberate click opens one tour; closing returns input to Terminal.
vgate_run 32 -- \
    --screen '$RUN_DIR/screen-32' --cvc-file '$RUN_DIR/terminal-open' \
    --script '$RUN_DIR/terminal-observe.txt' --script-after 'goterm: prompt' \
    --pointer-virtio '410,702,d;410,702,u' --pointer-virtio-after 'goterm: prompt' \
    --input-chords 'escape' --input-chords-after 'gowelcome: ready' \
    --input-string $'echo returned\n' --input-string-after 'gotabwm: welcome return id=' \
    --script-expect 'goterm: line echo returned' --script-expect-tail 3 --timeout 90
vgate_assert 32 serial-exact 'gowelcome: ready' 1
vgate_assert 32 serial-absent 'gotabwm: orient dismissed'
vgate_assert 32 serial-exact 'goterm: line echo returned' 1

# Reuse the skipped profile from 30–31. Closing one guide must leave
# "skipped-all" (11 bytes, Internet checksum 8124), not "dismissed".
vgate_file decision.txt <<'EOF_DECISION'
vf cat GOWELCOME.STATE
EOF_DECISION
vgate_run 33 -- \
    --screen '$RUN_DIR/screen-33' --cvc-file '$RUN_DIR/terminal-tour' \
    --input-chords 'o,r,i,e,n,t,space,s,t,a,r,t,return' --input-chords-after 'goterm: prompt' \
    --input-chords2 't,escape' --input-chords2-after 'gowelcome: ready' \
    --input-string $'echo resumed\n' --input-string-after 'gotabwm: welcome return id=' \
    --script '$RUN_DIR/decision.txt' --script-after 'goterm: line echo resumed' \
    --script-expect 'vf: cat ok bytes=' --timeout 90
vgate_assert 33 serial-contains 'gotabwm: session load n=1 mode=restore'
vgate_assert 33 serial-absent 'gotabwm: orient hint'
vgate_assert 33 serial-absent 'gotabwm: welcome tour'
vgate_assert 33 serial-exact 'goterm: line orient start' 1
vgate_assert 33 serial-exact 'gowelcome: ready' 1
vgate_assert 33 serial-exact 'gowelcome: mode terminal' 1
vgate_assert 33 serial-absent 'gowelcome: done'
vgate_assert 33 serial-exact 'gowelcome: close' 1
vgate_assert 33 serial-exact 'goterm: line echo resumed' 1
vgate_assert 33 serial-exact 'vf: cat GOWELCOME.STATE size=11' 1
vgate_assert 33 serial-exact 'vf: cat ok bytes=11 rts=1 cksum=0x8124' 1
