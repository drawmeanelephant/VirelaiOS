# go-wm-seat.spec -- GOTABWM seat registration/compositing, window lifecycle, hosted clients, notify/sound seams, live-vs-demo mode and the agent audit indicator.
# This spec seeds wm=none on purpose: it proves explicit opt-in registration, while go-wm-default owns the compiled-default path.
# Capture the empty-strip clock/panel on `gotabwm: present`; paint -> chrome tick -> present means the earlier clock marker can race the flush and read black.
# The product default is live/unbounded; GOTABWM.DEMO existing on the share is the trigger for the bounded legacy choreography.
# Removing that trigger is what makes run 05 prove the real default: ticks pass the demo ceiling and the run ends by killing the seat.
# Audible notifications use the mixer path, never the blocking slot-43 drain; run 08's strong end marker is printed only by the completed-drain check.
# Silence negatives are exact: DND, notify_sound=off and soundless boots keep toasts working while the kernel audio counter remains zero.
# Agent-watch runs depend on the agent-hmac allowlist and image ownership; valid signed receipts with no GOTABWM grant must stay byte-silent.
# A forged close receipt proves the MAC is the gate for clearing the agent badge.
# Runs are graded on program/seat/kernel markers, not script echoes.

vgate_name go-wm-seat "issues #1313/#1317/#1318 M57a+b+c: a Go WM registers the slot-65 seat and HOSTS GOCALC.ELF/NOTE.ELF/GOVIEW.ELF on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

# Phase 2: forwarded while the program holds its own window and is WAITING for the blur.
vgate_file script2.txt <<'EOF'
wm
dui
dui focus 0
exec GOCALC.ELF
EOF

vgate_file script3.txt <<'EOF'
wm
dui
echo rx-gotabwm-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/go-wm-seat.pyar setup-01

vgate_setup_python_archive tools/gate/spec-support/common.pyar stage-note-elf

# See run 06's input note for the exact strokes.
vgate_setup_python_archive tools/gate/spec-support/go-wm-seat.pyar setup-03

vgate_setup_python_archive tools/gate/spec-support/common.pyar stage-goset-elf

vgate_setup_python_archive tools/gate/spec-support/go-wm-seat.pyar setup-05

vgate_setup_python_archive tools/gate/spec-support/go-wm-seat.pyar setup-06

# Staged files publish atomically through `vf mv` (the lane's own publish shape), which is what
# makes a mid-run arrival a live receipt rather than boot backlog.
vgate_setup_python_archive tools/gate/spec-support/go-wm-seat.pyar setup-07

vgate_run 01 -- \
    --screen '$RUN_DIR/screen' \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'wm: unregistered, shim resumed' \
    --script-expect 'rx-gotabwm-ok' --timeout 300

# the seat and the blank desktop
vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'exec: loaded GOTABWM.ELF'

vgate_assert 01 serial-count 'wm: none (shim compositing)' 2

vgate_assert 01 serial-contains 'gotabwm: registered'
vgate_assert 01 serial-contains 'gotabwm: seat-taken'
vgate_assert 01 serial-contains 'gotabwm: scanout'
vgate_assert 01 serial-contains 'gotabwm: draw'
vgate_assert 01 serial-contains 'gotabwm: holding seat'
vgate_assert 01 serial-contains 'gotabwm: tick'
vgate_assert 01 serial-contains 'gotabwm: present'
vgate_assert 01 serial-contains 'gotabwm: close'
vgate_assert 01 serial-contains 'gotabwm OK'

vgate_assert 01 serial-contains 'wm: registered pid='
vgate_assert 01 serial-contains 'wm: present_seq='
vgate_assert 01 serial-contains 'wm: unregistered, shim resumed'
vgate_assert 01 serial-contains 'rx-gotabwm-ok'

# the seat's own Go window lifecycle
vgate_assert 01 serial-contains 'gotabwm: win open id='
vgate_assert 01 serial-contains 'gotabwm: win chrome'
vgate_assert 01 serial-contains 'gotabwm: win rect '
vgate_assert 01 serial-contains 'gotabwm: win focus'
vgate_assert 01 serial-contains 'gotabwm: win blur'
vgate_assert 01 serial-contains 'gotabwm: win close'
vgate_assert 01 serial-contains 'gotabwm: win gone'
vgate_assert 01 serial-contains 'gotabwm: win leak id='

vgate_assert 01 serial-contains 'gotabwm: win rect x=1024 y=528 w=256 h=192'

vgate_assert 01 serial-contains 'dui: windows=5 focused='

# GOCALC.ELF hosted by the Go seat
vgate_assert 01 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 01 serial-contains 'gotabwm: rpc declare id='
vgate_assert 01 serial-contains 'gocalc: declare accepted'
vgate_assert 01 serial-contains 'gocalc: present'
vgate_assert 01 serial-contains 'gotabwm: host focus id='
vgate_assert 01 serial-contains 'gotabwm: host view id='
vgate_assert 01 serial-contains 'gotabwm: host close id='
vgate_assert 01 serial-contains 'gocalc: close'
vgate_assert 01 serial-contains 'gotabwm: host done'
# The seat's own window sat at registry index 4 while it was live (one `dui[4]: user` row in the
# whole run) and there is no index-4 row after exit.
vgate_assert 01 serial-contains 'dui: windows=4 focused='
vgate_assert 01 serial-count 'dui[4]: user' 1

vgate_assert 01 serial-absent 'gotabwm: agent'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'

# run 02: the Go editor NOTE.ELF
vgate_file script-02.txt <<'EOF'
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script2-02.txt <<'EOF'
dui focus 0
exec NOTE.ELF
EOF

vgate_file script3-02.txt <<'EOF'
dui
echo rx-gotabwm-np-ok
EOF

vgate_run 02 -- \
    --screen '$RUN_DIR/screen-02' \
    --script '$RUN_DIR/script-02.txt' \
    --script2 '$RUN_DIR/script2-02.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-02.txt' \
    --script3-after 'wm: unregistered, shim resumed' \
    --script-expect 'rx-gotabwm-np-ok' --timeout 300

vgate_assert 02 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 02 serial-contains 'exec: loaded NOTE.ELF'

vgate_assert 02 serial-contains 'gotabwm: rpc declare id='
vgate_assert 02 serial-contains 'note: tab-aware (full-viewport)'
vgate_assert 02 serial-contains 'gotabwm: host focus id='
vgate_assert 02 serial-contains 'gotabwm: host view id='
vgate_assert 02 serial-contains 'note: resize relayout'
vgate_assert 02 serial-contains 'gotabwm: host close id='
vgate_assert 02 serial-contains 'note: win_close'
vgate_assert 02 serial-contains 'gotabwm: host done'
vgate_assert 02 serial-contains 'wm: unregistered, shim resumed'
vgate_assert 02 serial-contains 'dui: windows=4 focused='
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'

# run 03: the seat's own clock/status chrome
# `vf rm SESSION.TABS` first: earlier legs leave a hosted app's session row on this share, and a
# restored tab would print the `tab open id=` line this leg asserts absent.
vgate_file script-03.txt <<'EOF'
set GOMAXPROCS=1
vf rm SESSION.TABS
wm
exec GOTABWM.ELF
EOF

vgate_file script2-03.txt <<'EOF'
dui focus 0
EOF

vgate_file script3-03.txt <<'EOF'
echo rx-gotabwm-chrome-ok
EOF

vgate_run 03 -- \
    --screen '$RUN_DIR/screen-03' \
    --screenshot-after 'rx-gotabwm-chrome-ok' \
    --script '$RUN_DIR/script-03.txt' \
    --script2 '$RUN_DIR/script2-03.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-03.txt' \
    --script3-after 'gotabwm: present' \
    --script-expect 'rx-gotabwm-chrome-ok' --timeout 300

vgate_assert 03 serial-contains 'gotabwm: registered'
vgate_assert 03 serial-contains 'gotabwm: scanout'
vgate_assert 03 serial-contains 'gotabwm: holding seat'
vgate_assert 03 serial-absent 'gotabwm: tab open id='
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'

# run 04: the seat HOSTS GOVIEW.ELF
vgate_file script-04.txt <<'EOF'
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script2-04.txt <<'EOF'
dui focus 0
exec GOVIEW.ELF /host/TEST.QOI
EOF

vgate_file script3-04.txt <<'EOF'
dui
echo rx-gotabwm-view-ok
EOF

vgate_run 04 -- \
    --screen '$RUN_DIR/screen-04' \
    --script '$RUN_DIR/script-04.txt' \
    --script2 '$RUN_DIR/script2-04.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-04.txt' \
    --script3-after 'wm: unregistered, shim resumed' \
    --script-expect 'rx-gotabwm-view-ok' --timeout 300

vgate_assert 04 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 04 serial-contains 'exec: loaded GOVIEW.ELF'
vgate_assert 04 serial-contains 'gotabwm: rpc declare id='
vgate_assert 04 serial-contains 'gview: tab-aware (full-viewport)'
vgate_assert 04 serial-contains 'gview: loaded TEST.QOI 160x120 QOI bytes=340'
vgate_assert 04 serial-contains 'gotabwm: host focus id='
vgate_assert 04 serial-contains 'gotabwm: host view id='
vgate_assert 04 serial-contains 'gview: resize relayout 1280x670'
vgate_assert 04 serial-contains 'gotabwm: host close id='
vgate_assert 04 serial-contains 'gview: win_close'

vgate_assert 04 serial-contains 'tasks user-exec exited status=43'
vgate_assert 04 serial-contains 'wm: unregistered, shim resumed'
vgate_assert 04 serial-contains 'dui: windows='
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'
vgate_assert 04 python-archive tools/gate/spec-support/go-wm-seat.pyar assert-04-python-01

# No FONTS.TXT is staged on this share, so BOTH roles must name the documented degrade — ui=bitmap
# chrome=bitmap — and the seat still paints everything this run asserts (the never-blank
# contract).
vgate_assert 03 python-archive tools/gate/spec-support/go-wm-seat.pyar assert-03-python-01

vgate_assert 03 serial-contains 'gotabwm: clock-source '
vgate_assert 03 python-archive tools/gate/spec-support/go-wm-seat.pyar assert-03-python-02

vgate_assert 03 snapshot-archive 'screen-03-after' tools/gate/spec-support/go-wm-seat.pyar assert-03-snapshot-01

# run 05: LIVE mode persistence
vgate_file script-live.txt <<'EOF'
vf rm GOTABWM.DEMO
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script2-live.txt <<'EOF'
dui
dui focus 0
exec GOCALC.ELF
EOF

vgate_file script3-live.txt <<'EOF'
kill GOTABWM.ELF
wm
echo rx-gotabwm-live-ok
EOF

vgate_run 05 -- \
    --screen '$RUN_DIR/screen-live' \
    --script '$RUN_DIR/script-live.txt' \
    --script2 '$RUN_DIR/script2-live.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-live.txt' \
    --script3-after 'gotabwm: live steady ' \
    --script-expect 'rx-gotabwm-live-ok' --script-expect-tail 30 --timeout 420

vgate_assert 05 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 05 serial-contains 'gotabwm: mode live'
vgate_assert 05 serial-absent 'gotabwm: mode demo'
vgate_assert 05 serial-contains 'gotabwm: registered'
vgate_assert 05 serial-contains 'gotabwm: holding seat'
vgate_assert 05 serial-contains 'gotabwm: present'
vgate_assert 05 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 05 serial-contains 'gotabwm: rpc declare id='
vgate_assert 05 serial-contains 'gocalc: declare accepted'
vgate_assert 05 serial-contains 'gotabwm: host view id='
vgate_assert 05 serial-contains 'gotabwm: tab open id='

vgate_assert 05 serial-contains 'gotabwm: live steady tabs='
vgate_assert 05 serial-count 'gotabwm: tick' 91
vgate_assert 05 serial-absent 'gotabwm: host close id='
vgate_assert 05 serial-absent 'gotabwm: tab close id='
vgate_assert 05 serial-absent 'gotabwm: host done'
vgate_assert 05 serial-absent 'gocalc: close'
vgate_assert 05 serial-contains 'wm: unregistered, shim resumed'
vgate_assert 05 serial-contains 'rx-gotabwm-live-ok'

vgate_assert 05 serial-absent 'gotabwm: agent'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'

# run 06: the notify seam, end to end
# Use --input-string, not chords: arrows over cv-input arrive as non-atomic CSI bytes and
# keys.Decode treats ESC as KeyEsc. The toast click uses (112,702), the center of
# notifyRect(1280,720,0), and is scheduled on paint rather than request.
vgate_file script-06.txt <<'EOF'
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm NOTIFY.HIST
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script2-06.txt <<'EOF'
dui focus 0
exec GOFILES.ELF /host/NOTIFY
EOF

vgate_file script3-06.txt <<'EOF'
wm
dui
echo rx-gotabwm-notify-ok
EOF

# The dismiss click waits on stream completion (`cvspike: snap n=1`), never the paint marker:
# frames are frozen at service time, and a click riding the request drain can dismiss/repaint
# before the copy runs.
vgate_run 06 -- \
    --screen '$RUN_DIR/screen-06' \
    --via-virtio --cvc-snap \
    --snapshot-after 'gotabwm: notify paint id=' \
    --snapshot-out '$RUN_DIR/snap-06' \
    --script '$RUN_DIR/script-06.txt' \
    --script2 '$RUN_DIR/script2-06.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-string $'jck\np' \
    --input-string-after 'gofiles: ready' \
    --pointer-virtio '112,702,d;112,702,u;1198,702,d;1198,702,u;400,227,d;400,227,u;880,227,d;880,227,u' \
    --pointer-virtio-after 'cvspike: snap n=1' \
    --script3 '$RUN_DIR/script3-06.txt' \
    --script3-after 'gotabwm: notify center dismiss' \
    --script-expect 'rx-gotabwm-notify-ok' --timeout 360

vgate_assert 06 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 06 serial-contains 'gotabwm: mode live'
vgate_assert 06 serial-absent 'gotabwm: mode demo'

vgate_assert 06 serial-contains 'gotabwm: fonts '
vgate_assert 06 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 06 serial-contains 'gofiles: declare accepted'
# The refused marker is the control — a seat that never answered would print `notify refused` and
# the chain below would be absent.
vgate_assert 06 serial-contains 'gofiles: cd /host/NOTIFY/SUB'
vgate_assert 06 serial-contains 'gofiles: pasted SOURCE.TXT'
vgate_assert 06 serial-contains 'gofiles: notify sent copied SOURCE.TXT'
vgate_assert 06 serial-absent 'gofiles: notify refused'

vgate_assert 06 serial-contains 'gotabwm: notify id='
vgate_assert 06 serial-contains 'copied SOURCE.TXT'
vgate_assert 06 serial-contains 'gotabwm: notify paint id='
vgate_assert 06 serial-contains 'gotabwm: notify dismiss id='
vgate_assert 06 serial-contains 'gotabwm: notify center open'
vgate_assert 06 serial-contains 'gotabwm: notify center paint'
vgate_assert 06 serial-contains 'gotabwm: notify center focus id='
vgate_assert 06 serial-contains 'gotabwm: notify center dismiss'

vgate_assert 06 serial-contains 'gotabwm: tab focus id='
vgate_assert 06 serial-contains 'gotabwm: host focus id='
vgate_assert 06 serial-contains 'rx-gotabwm-notify-ok'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 serial-absent 'exited status=139'

# The chain as an ORDERING check, because each of these markers can appear without any of the
# others.
vgate_assert 06 python-archive tools/gate/spec-support/go-wm-seat.pyar assert-06-python-01

vgate_assert 06 snapshot-archive 'snap-06-*.raw' tools/gate/spec-support/go-wm-seat.pyar assert-06-snapshot-01

# run 07: seat-owned presence, never a waited-out minute
# The wake press waits on the stream's completion receipt (`cvspike: snap n=1`), never the lock
# marker: the snapshot's stage copy is frozen at service time, and a press riding the same drain
# can repaint the wake frame before the copy runs.
vgate_file script-07.txt <<'EOF'
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
settings set idle_minutes 1
write GOTABWM.IDLE.TEST 2
set GOMAXPROCS=1
exec GOTABWM.ELF
EOF

vgate_file script2-07.txt <<'EOF'
dui focus 0
EOF

vgate_file script3-07.txt <<'EOF'
kill GOTABWM.ELF
echo rx-gotabwm-idle-ok
EOF

vgate_run 07 -- \
    --screen '$RUN_DIR/screen-07' \
    --via-virtio --cvc-snap \
    --snapshot-after 'gotabwm: idle lock' \
    --snapshot-out '$RUN_DIR/snap-idle' \
    --script '$RUN_DIR/script-07.txt' \
    --script2 '$RUN_DIR/script2-07.txt' \
    --script2-after 'gotabwm: win focus' \
    --pointer-virtio '600,360,d;600,360,u' \
    --pointer-virtio-after 'cvspike: snap n=1' \
    --script3 '$RUN_DIR/script3-07.txt' \
    --script3-after 'gotabwm: idle wake' \
    --script-expect 'rx-gotabwm-idle-ok' --timeout 300

vgate_assert 07 serial-contains 'settings: idle_minutes=1 (persisted)'
vgate_assert 07 serial-contains 'gotabwm: idle thresholds dim=2 lock=4'
vgate_assert 07 serial-contains 'gotabwm: idle dim'
vgate_assert 07 serial-contains 'gotabwm: idle lock'
vgate_assert 07 serial-contains 'gotabwm: idle wake'
vgate_assert 07 serial-contains 'rx-gotabwm-idle-ok'
vgate_assert 07 serial-absent '[EXC] parking:'
vgate_assert 07 serial-absent 'exited status=139'
vgate_assert 07 python-archive tools/gate/spec-support/go-wm-seat.pyar assert-07-python-01

# The plate is rounded: its corner pixel is the curtain background outside the silhouette, the 2px
# accent rides the straight left edge, and Surface fills the interior from column x+2.
vgate_assert 07 snapshot-archive 'snap-idle-0.raw' tools/gate/spec-support/go-wm-seat.pyar assert-07-snapshot-01

# run 08: an audible toast + the GOSET volume row
vgate_file script-08.txt <<'EOF'
vf rm GOTABWM.DEMO
vf rm NOTIFY/SUB/SOURCE.TXT
set GOMAXPROCS=1
settings set notify_dnd off
settings set notify_sound on
settings set audio_volume 25
exec GOTABWM.ELF
EOF

vgate_file script2-08.txt <<'EOF'
dui focus 0
exec GOSET.ELF
EOF

vgate_file script3-08.txt <<'EOF'
sound
exec GOFILES.ELF /host/NOTIFY
EOF

vgate_run 08 -- \
    --screen '$RUN_DIR/screen-08' \
    --via-virtio \
    --sound \
    --script '$RUN_DIR/script-08.txt' \
    --script2 '$RUN_DIR/script2-08.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'a,u,d,i,o,_,v,o,l,u,m,e,=,4,0,return' \
    --input-chords-after 'goset: ready ' \
    --script3 '$RUN_DIR/script3-08.txt' \
    --script3-after 'goset: saved ' \
    --input-string $'jck\np' \
    --input-string-after 'gofiles: ready' \
    --script-expect 'gotabwm: notify-sound played' --timeout 300

vgate_assert 08 serial-contains 'settings: notify_dnd=off (persisted)'
vgate_assert 08 serial-contains 'settings: notify_sound=on (persisted)'
vgate_assert 08 serial-contains 'settings: audio_volume=25 (persisted)'
vgate_assert 08 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 08 serial-contains 'gotabwm: mode live'
# The seat's startup sound contract: the persisted row re-applied to slot 44, then the one probe
# and the one synthesis — in that order, once each.
vgate_assert 08 serial-contains 'gotabwm: notify-sound volume=25'
vgate_assert 08 serial-contains 'gotabwm: notify-sound ready bytes='
vgate_assert 08 serial-absent 'gotabwm: notify-sound off'
vgate_assert 08 serial-absent 'gotabwm: notify-sound unavailable'
# The panel's half of the volume control: the typed row set, saved, and the kernel's OWN report
# shows the gain the slot-44 call left behind.
vgate_assert 08 serial-contains 'exec: loaded GOSET.ELF'
vgate_assert 08 serial-contains 'goset: ready keys='
vgate_assert 08 serial-contains 'goset: set audio_volume=40'
vgate_assert 08 serial-contains 'goset: saved keys='
vgate_assert 08 serial-contains 'sound: vol=40'

vgate_assert 08 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 08 serial-contains 'gofiles: pasted SOURCE.TXT'
vgate_assert 08 serial-contains 'gofiles: notify sent copied SOURCE.TXT'
vgate_assert 08 serial-contains 'gotabwm: notify id='
vgate_assert 08 serial-contains 'gotabwm: notify paint id='
vgate_assert 08 serial-contains 'gotabwm: notify-sound played bytes='
vgate_assert 08 serial-absent 'gotabwm: notify-sound skipped'
vgate_assert 08 serial-absent 'gofiles: notify refused'
vgate_assert 08 serial-absent '[EXC] parking:'
vgate_assert 08 serial-absent 'exited status=139'

# `played bytes` must equal both the synthesized length from `ready` and the kernel's `completed`
# counter — a partial drain or a marker printed ahead of the truth fails here, and the causal
# order (row applied, chime built, toast queued, drain confirmed) is pinned because every one of
# these markers can appear without the others.
vgate_assert 08 python-archive tools/gate/spec-support/go-wm-seat.pyar assert-08-python-01

# run 09: DND holds the notice, so nothing ever plays
# `settings set notify_dnd on` is persisted before the exec, so the seat's boot applies it
# (`notify dnd=on via=boot`) and the notice lands in the center history with `notify held id=` —
# accepted, never toasted, never chimed.
vgate_file script-09.txt <<'EOF'
vf rm GOTABWM.DEMO
vf rm NOTIFY/SUB/SOURCE.TXT
set GOMAXPROCS=1
settings set notify_dnd on
settings set notify_sound on
exec GOTABWM.ELF
EOF

vgate_file script2-09.txt <<'EOF'
dui focus 0
exec GOFILES.ELF /host/NOTIFY
EOF

vgate_file script3-09.txt <<'EOF'
syscalls
echo rx-gotabwm-snd-dnd-ok
EOF

vgate_run 09 -- \
    --screen '$RUN_DIR/screen-09' \
    --via-virtio \
    --sound \
    --script '$RUN_DIR/script-09.txt' \
    --script2 '$RUN_DIR/script2-09.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-string $'jck\np' \
    --input-string-after 'gofiles: ready' \
    --script3 '$RUN_DIR/script3-09.txt' \
    --script3-after 'gofiles: notify sent copied SOURCE.TXT' \
    --script-expect 'rx-gotabwm-snd-dnd-ok' --script-expect-tail 4 --timeout 300

vgate_assert 09 serial-contains 'settings: notify_dnd=on (persisted)'
vgate_assert 09 serial-contains 'gotabwm: notify dnd=on via=boot'
vgate_assert 09 serial-contains 'gotabwm: notify-sound ready bytes='
vgate_assert 09 serial-contains 'gofiles: notify sent copied SOURCE.TXT'
vgate_assert 09 serial-absent 'gofiles: notify refused'

vgate_assert 09 serial-contains 'gotabwm: notify held id='
vgate_assert 09 serial-absent 'gotabwm: notify id='
vgate_assert 09 serial-absent 'gotabwm: notify paint id='
vgate_assert 09 serial-absent 'gotabwm: notify-sound played'
vgate_assert 09 serial-absent 'gotabwm: notify-sound skipped'

vgate_assert 09 serial-contains '42 sys_audio_info calls=1'
vgate_assert 09 serial-contains '43 sys_audio_play calls=0'
vgate_assert 09 serial-contains 'rx-gotabwm-snd-dnd-ok'
vgate_assert 09 serial-absent '[EXC] parking:'
vgate_assert 09 serial-absent 'exited status=139'

# run 10: notify_sound=off — the toast without the chime
# The policy row is persisted `off` before the exec, so the boot prints `notify-sound off` and
# never probes at all — `42 sys_audio_info calls=0` is that fact observed in the kernel's counter,
# not inferred from a missing marker.
vgate_file script-10.txt <<'EOF'
vf rm GOTABWM.DEMO
vf rm NOTIFY/SUB/SOURCE.TXT
set GOMAXPROCS=1
settings set notify_dnd off
settings set notify_sound off
exec GOTABWM.ELF
EOF

vgate_file script2-10.txt <<'EOF'
dui focus 0
exec GOFILES.ELF /host/NOTIFY
EOF

vgate_file script3-10.txt <<'EOF'
syscalls
echo rx-gotabwm-snd-off-ok
EOF

vgate_run 10 -- \
    --screen '$RUN_DIR/screen-10' \
    --via-virtio \
    --sound \
    --script '$RUN_DIR/script-10.txt' \
    --script2 '$RUN_DIR/script2-10.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-string $'jck\np' \
    --input-string-after 'gofiles: ready' \
    --script3 '$RUN_DIR/script3-10.txt' \
    --script3-after 'gotabwm: notify dismiss id=' \
    --script-expect 'rx-gotabwm-snd-off-ok' --timeout 300

vgate_assert 10 serial-contains 'settings: notify_sound=off (persisted)'
vgate_assert 10 serial-exact 'gotabwm: notify-sound off' 1
vgate_assert 10 serial-contains 'gofiles: notify sent copied SOURCE.TXT'
vgate_assert 10 serial-contains 'gotabwm: notify id='
vgate_assert 10 serial-contains 'gotabwm: notify paint id='
vgate_assert 10 serial-contains 'gotabwm: notify dismiss id='
vgate_assert 10 serial-absent 'gotabwm: notify-sound ready'
vgate_assert 10 serial-absent 'gotabwm: notify-sound played'
vgate_assert 10 serial-absent 'gotabwm: notify-sound skipped'
vgate_assert 10 serial-absent 'gotabwm: notify-sound unavailable'

vgate_assert 10 serial-contains '42 sys_audio_info calls=0'
vgate_assert 10 serial-contains '43 sys_audio_play calls=0'
vgate_assert 10 serial-contains 'rx-gotabwm-snd-off-ok'
vgate_assert 10 serial-absent '[EXC] parking:'
vgate_assert 10 serial-absent 'exited status=139'

# run 11: no sound device — the toast without the VM flag
vgate_file script-11.txt <<'EOF'
vf rm GOTABWM.DEMO
vf rm NOTIFY/SUB/SOURCE.TXT
set GOMAXPROCS=1
settings set notify_dnd off
settings set notify_sound on
exec GOTABWM.ELF
EOF

vgate_file script2-11.txt <<'EOF'
dui focus 0
exec GOFILES.ELF /host/NOTIFY
EOF

vgate_file script3-11.txt <<'EOF'
syscalls
echo rx-gotabwm-snd-nodev-ok
EOF

vgate_run 11 -- \
    --screen '$RUN_DIR/screen-11' \
    --via-virtio \
    --script '$RUN_DIR/script-11.txt' \
    --script2 '$RUN_DIR/script2-11.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-string $'jck\np' \
    --input-string-after 'gofiles: ready' \
    --script3 '$RUN_DIR/script3-11.txt' \
    --script3-after 'gotabwm: notify dismiss id=' \
    --script-expect 'rx-gotabwm-snd-nodev-ok' --timeout 300

vgate_assert 11 serial-exact 'gotabwm: notify-sound unavailable' 1
vgate_assert 11 serial-contains 'gofiles: notify sent copied SOURCE.TXT'
vgate_assert 11 serial-contains 'gotabwm: notify id='
vgate_assert 11 serial-contains 'gotabwm: notify paint id='
vgate_assert 11 serial-contains 'gotabwm: notify dismiss id='
vgate_assert 11 serial-absent 'gotabwm: notify-sound ready'
vgate_assert 11 serial-absent 'gotabwm: notify-sound played'
vgate_assert 11 serial-absent 'gotabwm: notify-sound skipped'

vgate_assert 11 serial-contains '42 sys_audio_info calls=1'
vgate_assert 11 serial-contains '43 sys_audio_play calls=0'
vgate_assert 11 serial-absent 'ENXIO'
vgate_assert 11 serial-contains 'rx-gotabwm-snd-nodev-ok'
vgate_assert 11 serial-absent 'gotabwm: agent'
vgate_assert 11 serial-absent '[EXC] parking:'
vgate_assert 11 serial-absent 'exited status=139'

# run 12: the agent indicator + milestone notify lanes
vgate_file script-12.txt <<'EOF'
set GOMAXPROCS=1
exec GOTABWM.ELF
EOF

vgate_file script2-12.txt <<'EOF'
dui focus 0
EOF

vgate_file script3-12.txt <<'EOF'
vf mv AGENT/STAGED/R1 AGENT/AUDIT/RCPT-b0000001-00000002
vf mv AGENT/STAGED/R2 AGENT/AUDIT/RCPT-b0000001-00000003
vf mv AGENT/STAGED/R3 AGENT/AUDIT/RCPT-b0000001-00000004
vf mv AGENT/STAGED/R4 AGENT/AUDIT/RCPT-b0000001-00000005
vf mv AGENT/STAGED/R5 AGENT/AUDIT/RCPT-b0000001-00000006
vf mv AGENT/STAGED/R6 AGENT/AUDIT/RCPT-b0000001-00000007
echo rx-gotabwm-agent-ok
EOF

vgate_run 12 -- \
    --cvc-file '$RUN_DIR/agent-share' \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --snapshot-after 'gotabwm: notify paint id=' \
    --snapshot-out '$RUN_DIR/snap-12' \
    --script '$RUN_DIR/script-12.txt' \
    --script2 '$RUN_DIR/script2-12.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-12.txt' \
    --script3-after 'gotabwm: agent caught ' \
    --script-expect 'gotabwm: notify paint id=' --timeout 300

vgate_assert 12 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 12 serial-contains 'gotabwm: mode live'

vgate_assert 12 serial-contains 'gotabwm: agent watch'
vgate_assert 12 serial-contains 'gotabwm: agent verb fs.read'
vgate_assert 12 serial-contains 'gotabwm: agent caught n=1 bad=0'

vgate_assert 12 serial-contains 'gotabwm: agent session open agent=devin'
vgate_assert 12 serial-contains 'gotabwm: agent milestone commit'
vgate_assert 12 serial-contains 'gotabwm: agent milestone push'
vgate_assert 12 serial-contains 'gotabwm: agent milestone install'
vgate_assert 12 serial-contains 'gotabwm: notify id=0 agent: commit ok'
vgate_assert 12 serial-contains 'gotabwm: notify id=0 agent: push ok'
vgate_assert 12 serial-contains 'gotabwm: notify id=0 agent: install ok'
vgate_assert 12 serial-contains 'gotabwm: notify paint id=0'
vgate_assert 12 serial-contains 'gotabwm: agent rcpt bad RCPT-b0000001-00000006'
# A replayed push receipt whose name does not recompute from its epoch+seq is refused and never
# re-toasts.
vgate_assert 12 serial-contains 'gotabwm: agent rcpt bad RCPT-b0000001-00000007'
vgate_assert 12 serial-exact 'gotabwm: agent milestone push' 1
vgate_assert 12 serial-exact 'gotabwm: notify id=0 agent: push ok' 1
vgate_assert 12 serial-absent 'gotabwm: agent session close'
vgate_assert 12 serial-contains 'rx-gotabwm-agent-ok'
vgate_assert 12 serial-absent '[EXC] parking:'
vgate_assert 12 serial-absent 'exited status=139'

vgate_assert 12 python-archive tools/gate/spec-support/go-wm-seat.pyar assert-12-python-01

# The causal order is the whole chain: armed -> caught-up -> live open -> milestones -> forged
# refusal -> the presented frame that carries them.
vgate_assert 12 python-archive tools/gate/spec-support/go-wm-seat.pyar assert-12-python-02

vgate_assert 12 snapshot-archive 'snap-12-*.raw' tools/gate/spec-support/go-wm-seat.pyar assert-12-snapshot-01

# run 13: the session close takes the badge back down
vgate_file script-13.txt <<'EOF'
set GOMAXPROCS=1
exec GOTABWM.ELF
EOF

vgate_file script2-13.txt <<'EOF'
dui focus 0
EOF

vgate_file script3-13.txt <<'EOF'
vf mv AGENT/STAGED/R2 AGENT/AUDIT/RCPT-b0000001-00000002
echo rx-gotabwm-close-ok
EOF

vgate_run 13 -- \
    --cvc-file '$RUN_DIR/agent-close-share' \
    --screen '$RUN_DIR/screen' \
    --script '$RUN_DIR/script-13.txt' \
    --script2 '$RUN_DIR/script2-13.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-13.txt' \
    --script3-after 'gotabwm: agent caught ' \
    --script-expect 'gotabwm: agent session close ' --timeout 300

vgate_assert 13 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 13 serial-contains 'gotabwm: agent watch'
vgate_assert 13 serial-contains 'gotabwm: agent session open agent=devin'
vgate_assert 13 serial-contains 'gotabwm: agent caught n=1 bad=0'
vgate_assert 13 serial-contains 'gotabwm: agent session close agent=devin'
vgate_assert 13 serial-contains 'rx-gotabwm-close-ok'
vgate_assert 13 serial-absent '[EXC] parking:'
vgate_assert 13 serial-absent 'exited status=139'

vgate_assert 13 python-archive tools/gate/spec-support/go-wm-seat.pyar assert-13-python-01

# run 14: flags-off is byte-silent
# The watch's probe comes back unserved, so the boot never prints a line: not the armed marker,
# not the catch-up, not a verb line, nothing.
vgate_file script-14.txt <<'EOF'
set GOMAXPROCS=1
exec GOTABWM.ELF
EOF

vgate_file script2-14.txt <<'EOF'
dui focus 0
EOF

vgate_file script3-14.txt <<'EOF'
echo rx-gotabwm-off-ok
EOF

vgate_run 14 -- \
    --cvc-file '$RUN_DIR/agent-off-share' \
    --screen '$RUN_DIR/screen' \
    --script '$RUN_DIR/script-14.txt' \
    --script2 '$RUN_DIR/script2-14.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-14.txt' \
    --script3-after 'gotabwm: tick' --script3-delay 12 \
    --script-expect 'rx-gotabwm-off-ok' --timeout 300

vgate_assert 14 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 14 serial-contains 'gotabwm: mode live'
vgate_assert 14 serial-count 'gotabwm: tick' 8
# The byte-silence contract: a dozen polls over real, verifiable receipts and not one agent line —
# the row was never served to the seat.
vgate_assert 14 serial-absent 'gotabwm: agent'
vgate_assert 14 serial-contains 'rx-gotabwm-off-ok'
vgate_assert 14 serial-absent '[EXC] parking:'
vgate_assert 14 serial-absent 'exited status=139'

# run 15: the seat-owned command palette
# Leg order is deliberate: the focus leg needs only the already-hosted Edit tab, and 'gofiles:
# declare accepted' — script3's anchor — can only land AFTER 'palette search q=invoice' (the exec
# precedes the declare), so the run's end gate can never outrun any leg.
vgate_file script-15.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm GOTABWM.IDLE.TEST
settings set idle_minutes 120
wm
exec GOTABWM.ELF
EOF

vgate_file script2-15.txt <<'EOF'
dui focus 0
exec GOEDIT.ELF
EOF

vgate_file script3-15.txt <<'EOF'
wm
dui
echo rx-gotabwm-palette-ok
EOF

palette15_downs=$(printf 'down,%.0s' $(seq 1 32))

vgate_run 15 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-15' \
    --script '$RUN_DIR/script-15.txt' \
    --script2 '$RUN_DIR/script2-15.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords "ctrl-shift-p,e,d,i,t,return,ctrl-shift-p,s,e,t,t,return,ctrl-shift-p,c,a,l,c,return,ctrl-shift-p,i,n,v,o,i,c,e,${palette15_downs}return" \
    --input-chords-after 'goedit: declare accepted' \
    --script3 '$RUN_DIR/script3-15.txt' \
    --script3-after 'gofiles: declare accepted' \
    --script-expect 'rx-gotabwm-palette-ok' --timeout 300

vgate_assert 15 serial-contains 'settings: idle_minutes=120 (persisted)'
vgate_assert 15 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 15 serial-contains 'gotabwm: mode live'
vgate_assert 15 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 15 serial-contains 'goedit: declare accepted'
vgate_assert 15 serial-contains 'gotabwm: rail n=1'

vgate_assert 15 serial-contains 'gotabwm: palette open n='
vgate_assert 15 serial-contains 'gotabwm: palette filter q=edit n='
vgate_assert 15 serial-contains 'gotabwm: palette focus id='
vgate_assert 15 serial-contains 'gotabwm: palette dismiss'
# Leg 2: 'sett' must rank the manifest Settings row first and Enter must launch GOSET through the
# launcher's exec path.
vgate_assert 15 serial-contains 'gotabwm: palette filter q=sett n='
vgate_assert 15 serial-contains 'gotabwm: palette launch GOSET.ELF'
vgate_assert 15 serial-contains 'verdict=measured name=GOSET.ELF'
vgate_assert 15 serial-contains 'goset: declare accepted'
vgate_assert 15 serial-contains 'gotabwm: rail n=2'
# Leg 3: 'calc' must rank the 64-bit Calc row first with no existing Calc tab; Enter launches
# GOCALC.ELF through the launcher, which then hosts and declares it.
vgate_assert 15 serial-contains 'gotabwm: palette filter q=calc n='
vgate_assert 15 serial-contains 'gotabwm: palette launch GOCALC.ELF'
vgate_assert 15 serial-contains 'verdict=measured name=GOCALC.ELF'
vgate_assert 15 serial-contains 'gocalc: declare accepted'
vgate_assert 15 serial-contains 'gotabwm: rail n=3'
# Leg 4: 'invoice' falls through to the Search files hand-off
# Enter hands the query to `GOFILES --search`; because a seat-spawned exec prints no `exec:
# loaded`, the measured-boot receipt and GOFILES declare are the proof.
vgate_assert 15 serial-contains 'gotabwm: palette filter q=invoice n='
vgate_assert 15 serial-contains 'gotabwm: palette search q=invoice'
vgate_assert 15 serial-contains 'verdict=measured name=GOFILES.ELF'
vgate_assert 15 serial-contains 'gofiles: declare accepted'
vgate_assert 15 serial-contains 'gotabwm: rail n=4'
vgate_assert 15 serial-contains 'rx-gotabwm-palette-ok'
vgate_assert 15 serial-absent '[EXC] parking:'
vgate_assert 15 serial-absent 'exited status=139'

# run 16: progress rows + cancel, end to end
vgate_setup_python_archive tools/gate/spec-support/go-wm-seat.pyar setup-08

# The rms are load-bearing: earlier SESSION.TABS rows reexec tabs that race the declare the
# pointer batch anchors on, and restored NOTIFY.HIST toasts can fill early rows so the scripted
# (876,227) click hits a stale row instead of the progress row's Cancel.
vgate_file script-16.txt <<'EOF'
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm NOTIFY.HIST
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script2-16.txt <<'EOF'
dui focus 0
exec GOPROGRESS.ELF
EOF

vgate_file script3-16.txt <<'EOF'
wm
dui
echo rx-gotabwm-progress-ok
EOF

vgate_run 16 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-16' \
    --script '$RUN_DIR/script-16.txt' \
    --script2 '$RUN_DIR/script2-16.txt' \
    --script2-after 'gotabwm: win focus' \
    --pointer-virtio '1198,702,d;1198,702,u;876,227,d;876,227,u' \
    --pointer-virtio-after 'gotabwm: notify progress id=' \
    --script3 '$RUN_DIR/script3-16.txt' \
    --script3-after 'goprogress: progress cancel' \
    --script-expect 'rx-gotabwm-progress-ok' --timeout 300

vgate_assert 16 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 16 serial-contains 'gotabwm: mode live'
vgate_assert 16 serial-absent 'gotabwm: mode demo'
vgate_assert 16 serial-contains 'exec: loaded GOPROGRESS.ELF'
vgate_assert 16 serial-contains 'goprogress: bound id='
vgate_assert 16 serial-contains 'goprogress: progress sent op=1'
vgate_assert 16 serial-absent 'goprogress: FAIL'
vgate_assert 16 serial-contains 'gotabwm: notify progress id='
vgate_assert 16 serial-contains 'gotabwm: notify center open'

vgate_assert 16 serial-contains 'gotabwm: busy mascot qoi 64x64'
vgate_assert 16 serial-contains 'gotabwm: notify progress cancel id='
vgate_assert 16 serial-contains ' op=1 sent=1'
vgate_assert 16 serial-contains 'goprogress: progress cancel op=1'
vgate_assert 16 serial-contains 'rx-gotabwm-progress-ok'
vgate_assert 16 serial-absent '[EXC] parking:'
vgate_assert 16 serial-absent 'exited status=139'

# The causal order, like run 06's: the seat's create line precedes the app's accepted ack (the ack
# is the ANSWER), and the seat's cancel line precedes the app's observed cancel (the app can only
# print after the kind-23 push lands).
vgate_assert 16 python-archive tools/gate/spec-support/go-wm-seat.pyar assert-16-python-01

# runs 17-18: kernel refusals become actionable toasts
# The `vf rm` pair is load-bearing like run 16's: an earlier SESSION.TABS row can reexec a tab
# whose title-keyed bin ENOENTs and posts a refusal toast this leg never choreographed.
vgate_setup_python_archive tools/gate/spec-support/go-wm-seat.pyar setup-09

vgate_file script-17.txt <<'EOF'
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm NOTIFY.HIST
vf mv APPS.TXT APPSREAL.TXT
vf mv GHOSTAPPS.TXT APPS.TXT
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script2-17.txt <<'EOF'
vf rm MISSING.ELF
echo rx-m123a-rm
EOF

vgate_run 17 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-17' \
    --script '$RUN_DIR/script-17.txt' \
    --input-chords 'ctrl-space' --input-chords-after 'gotabwm: mode live' \
    --script2 '$RUN_DIR/script2-17.txt' --script2-after 'gotabwm: launcher open n=' \
    --pointer-virtio '130,150,c;112,702,c' \
    --pointer-virtio-after 'gotabwm: launcher presented' \
    --script-expect 'gotabwm: refusal act retry MISSING.ELF ENOENT' --timeout 300

vgate_assert 17 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 17 serial-contains 'gotabwm: mode live'
vgate_assert 17 serial-contains 'gotabwm: launcher open n=1'
vgate_assert 17 serial-contains 'rx-m123a-rm'

vgate_assert 17 serial-contains 'gotabwm: launcher missing MISSING.ELF'
vgate_assert 17 serial-contains 'gotabwm: refusal ENOENT exec MISSING.ELF act=retry'
vgate_assert 17 serial-contains 'gotabwm: notify paint'
vgate_assert 17 serial-contains 'gotabwm: notify dismiss'

vgate_assert 17 serial-contains 'gotabwm: refusal act retry MISSING.ELF ENOENT'
vgate_assert 17 serial-absent '[EXC] parking:'
vgate_assert 17 serial-absent 'exited status=139'

# The refusal must come from the seat's own emit: after suspension the runner refuses
# `--host-clip-in` before anything reaches the guest.
vgate_setup_python_archive tools/gate/spec-support/go-wm-seat.pyar setup-10

vgate_file script-18.txt <<'EOF'
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF
vgate_file script2-18.txt <<'EOF'
clip m123a-denied
EOF
vgate_run 18 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-18' \
    --script '$RUN_DIR/script-18.txt' \
    --host-clipboard \
    --host-cmd-after 'gotabwm: hostint armed:lane-clipboard' \
    --script2 '$RUN_DIR/script2-18.txt' --script2-after 'lanes=-' \
    --pointer-virtio '112,702,c' \
    --pointer-virtio-after 'gotabwm: refusal EACCES lane-clip' \
    --script-expect 'goset: declare accepted' --timeout 300

vgate_assert 18 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 18 serial-contains 'gotabwm: mode live'
vgate_assert 18 serial-contains 'gotabwm: hostint armed'

vgate_assert 18 serial-contains 'lanes=-'
vgate_assert 18 serial-contains 'gotabwm: hostint refuse lane=clip reason=lane_disabled'
vgate_assert 18 serial-contains 'gotabwm: refusal EACCES lane-clip act=grant'
vgate_assert 18 serial-contains 'gotabwm: notify paint'
vgate_assert 18 serial-contains 'gotabwm: notify dismiss'

vgate_assert 18 serial-contains 'gotabwm: refusal act grant GOSET.ELF ok'
vgate_assert 18 serial-contains 'verdict=measured name=GOSET.ELF'
vgate_assert 18 serial-contains 'goset: declare accepted'
vgate_assert 18 serial-absent '[EXC] parking:'
vgate_assert 18 serial-absent 'exited status=139'

# run 19: the launcher's zero-match state
vgate_file script-19.txt <<'EOS'
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOS

# The triggers name the FULL query's marker: `z` and `zz` print their own n=1 lines, so only
# complete `q=zzz n=1` can satisfy them; partial input cannot race ahead of keystroke pacing.
vgate_run 19 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-19' \
    --script '$RUN_DIR/script-19.txt' \
    --input-chords 'ctrl-space' --input-chords-after 'gotabwm: mode live' \
    --input-string 'zzz' --input-string-after 'gotabwm: launcher open n=' \
    --screenshot-after 'gotabwm: launcher filter q=zzz n=1' \
    --script-expect 'gotabwm: launcher filter q=zzz n=1' --timeout 300

vgate_assert 19 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 19 serial-contains 'gotabwm: mode live'
vgate_assert 19 serial-contains 'gotabwm: launcher open n='
vgate_assert 19 serial-contains 'gotabwm: launcher filter q=zzz n=1'
# The dead marker: a non-empty query always owns the hand-off row, so the empty-state frame never
# draws and its marker stays silent.
vgate_assert 19 serial-absent 'gotabwm: launcher empty'
vgate_assert 19 serial-absent 'gotabwm: launcher exec'
vgate_assert 19 serial-absent '[EXC] parking:'
vgate_assert 19 serial-absent 'exited status=139'

# The row: results region x=8..254, the selected hand-off row at y=140..162 — the 3px Accent
# marker, then the Selection band carrying the label AND detail text lines (the two-line shape an
# app row never paints).
vgate_assert 19 snapshot-archive 'screen-19-after' tools/gate/spec-support/go-wm-seat.pyar assert-19-snapshot-01

# run 20: the chrome focus indicator
# Run 20 needs live mode, `idle_minutes=120`, and staged GOTERM/WEB; otherwise prior idle settings
# eat strokes or missing binaries starve `rail n=4`. The four script2 execs race, so rail order is
# not script order. `tab close id=` is the ordering anchor because it can print only after the
# alt-tab batch was processed.
vgate_setup_python_archive tools/gate/spec-support/go-wm-seat.pyar setup-11
vgate_file script-20.txt <<'EOS'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm GOTABWM.IDLE.TEST
settings set idle_minutes 120
wm
exec GOTABWM.ELF
EOS

vgate_file script2-20.txt <<'EOS'
dui focus 0
exec GOEDIT.ELF
exec GOFILES.ELF
exec GOTERM.ELF
exec WEB.ELF
EOS

vgate_file script3-20.txt <<'EOS'
wm
dui
echo rx-gotabwm-focus-ok
EOS

vgate_run 20 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-20' \
    --script '$RUN_DIR/script-20.txt' \
    --script2 '$RUN_DIR/script2-20.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'alt-tab,alt-tab,alt-tab,alt-tab,ctrl-shift-w' \
    --input-chords-after 'gotabwm: rail n=4' \
    --screenshot-after 'gotabwm: focus scope=term title=Term' \
    --script3 '$RUN_DIR/script3-20.txt' \
    --script3-after 'gotabwm: tab close id=' \
    --script-expect 'rx-gotabwm-focus-ok' --timeout 300

vgate_assert 20 serial-contains 'settings: idle_minutes=120 (persisted)'
vgate_assert 20 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 20 serial-contains 'gotabwm: mode live'
vgate_assert 20 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 20 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 20 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 20 serial-contains 'exec: loaded WEB.ELF'
vgate_assert 20 serial-contains 'goedit: declare accepted'
vgate_assert 20 serial-contains 'gofiles: declare accepted'
vgate_assert 20 serial-contains 'goterm: declare accepted'
vgate_assert 20 serial-contains 'gotabwm: rail n=4'

vgate_assert 20 serial-contains 'gotabwm: focus scope=seat'
vgate_assert 20 serial-contains 'gotabwm: focus scope=app title=Edit'
vgate_assert 20 serial-contains 'gotabwm: focus scope=term title=Files'
vgate_assert 20 serial-contains 'gotabwm: focus scope=term title=Term'
vgate_assert 20 serial-contains 'gotabwm: focus scope=app title=Web'
vgate_assert 20 serial-contains 'gotabwm: tab close id='
vgate_assert 20 serial-contains 'rx-gotabwm-focus-ok'
vgate_assert 20 serial-absent '[EXC] parking:'
vgate_assert 20 serial-absent 'exited status=139'

# The cycle, in order: the four titled focus lines after `rail n=4` are the alt-tab switches — one
# line per switch at decision time, so the batch draining inside one tick still names all four —
# and the titled line after `tab close id=` is the close's focus landing.
vgate_assert 20 python-archive tools/gate/spec-support/go-wm-seat.pyar assert-20-python-01

vgate_assert 20 snapshot-archive 'screen-20-after' tools/gate/spec-support/go-wm-seat.pyar assert-20-snapshot-01

# run 21: the user-window ceiling
# Only one reserve window exists: menu, power, and lock borrow it in sequence. A launcher row at
# the ceiling must be refused before exec, and the power menu must really hold key focus.
vgate_setup_python_archive tools/gate/spec-support/go-wm-seat.pyar setup-12

vgate_file script-21.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm NOTIFY.HIST
vf rm GOTABWM.IDLE.TEST
settings set idle_minutes 120
vf mv APPS.TXT GHOSTAPPS.TXT
vf mv CEILAPPS.TXT APPS.TXT
wm
exec GOTABWM.ELF
EOF

vgate_file script2-21.txt <<'EOF'
dui focus 0
exec GOCALC.ELF
exec NOTE.ELF
exec GOCALC.ELF
exec NOTE.ELF
exec GOCALC.ELF
exec NOTE.ELF
EOF

vgate_file script3-21.txt <<'EOF'
exec GOCALC.ELF
EOF

vgate_run 21 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-21' \
    --script '$RUN_DIR/script-21.txt' \
    --script2 '$RUN_DIR/script2-21.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-21.txt' \
    --script3-after 'gotabwm: rail n=6' --script3-delay 3 \
    --input-chords 'ctrl-space,return,escape' \
    --input-chords-after 'gotabwm: launch windowless' \
    --pointer-virtio '338,702,c' \
    --pointer-virtio-after 'gotabwm: sink reserve park' \
    --input-chords2 'down,down,return' \
    --input-chords2-after 'gotabwm: power open' \
    --input-string $'hunter2\n' \
    --input-string-after 'gotabwm: locked' \
    --script-expect 'gotabwm: unlocked' --timeout 300

vgate_assert 21 serial-contains 'gotabwm: mode live'
vgate_assert 21 serial-contains 'gotabwm: rail n=6'

vgate_assert 21 serial-contains 'gocalc: error open -1'
vgate_assert 21 serial-contains 'gotabwm: launch windowless GOCALC.ELF pid='

vgate_assert 21 serial-contains 'gotabwm: launcher open n=1'
vgate_assert 21 serial-contains 'gotabwm: launch refused GOCALC.ELF windows: limit 8'
vgate_assert 21 serial-contains 'gotabwm: notify paint id='
vgate_assert 21 serial-contains 'gotabwm: launcher dismiss'
vgate_assert 21 serial-absent 'gotabwm: launcher unavailable'
vgate_assert 21 serial-absent 'gotabwm: launcher missing'

vgate_assert 21 serial-exact 'gocalc: error open -1' 1

vgate_assert 21 serial-contains 'gotabwm: power open'
vgate_assert 21 serial-contains 'gotabwm: locked'
vgate_assert 21 serial-contains 'gotabwm: unlocked'
vgate_assert 21 serial-absent 'gotabwm: lock refused'
vgate_assert 21 serial-absent 'gotabwm: unlock failed'
vgate_assert 21 serial-absent '[EXC] parking:'
vgate_assert 21 serial-absent 'exited status=139'

vgate_assert 21 python-archive tools/gate/spec-support/go-wm-seat.pyar assert-21-python-01
