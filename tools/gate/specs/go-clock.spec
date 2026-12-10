# go-clock.spec -- GOCLOCK.ELF World/Stopwatch/Timer/Alarm under the Go
# seat. All app deadlines multiplex onto one kernel app timer; alarms
# persist both in the seat save_state blob and the crash-safe share file.
# World-pixel assertions must account for the 22 px rail: scanout y is
# canvas y+22. The restore-time `time sync` intentionally waits after
# GOSH attach because the ARP reply is learned asynchronously; sending it
# too early can legitimately report `no route` under repeat contention.
# Iteration hygiene is load-bearing: delete rows/state when a leg ends
# empty so stale session blobs cannot restore or double-fire next pass.
# exec-order: assert-proven -- every run ends on a marker only its stage
# chain can produce. Setup checks build GOCLOCK, GOTABWM, and GOSH.

vgate_name go-clock "issue #2794 M144a + #2795 M144b + #2916 M152b + #3185 M187d + #3254 M193b + #3256 M193d + #3782 + #4026 + #4120: GOCLOCK.ELF — world clock, stopwatch with laps, timer, alarm->toast over one multiplexed kernel timer; the v2 calendar store (up to 32 events, all-day/TZID/weekly/monthly recurrence, toggled, summary'd) persists through save_state + its own share file, gocal1/gocal2/gocal3 still read, late-fire on start; the .ics import verb lands VEVENTs into the same store and the export verb writes it back — alarms edit in place and re-import their own export, the chain leg proving edit -> export -> re-parse inside one boot; #4026's Lap control records and rows stopwatch splits; 'l' labels a row through the appkit prompt and the label rides the row and the fired toast"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 3 BOOTS

vgate_setup_python_archive tools/gate/spec-support/go-clock.pyar setup-01

# run 01: the World face, as pixels
vgate_file script-01.txt <<'EOF'
echo rx-goclock-01-boot
EOF

vgate_file script2-01.txt <<'EOF'
exec GOCLOCK.ELF
EOF

vgate_file script3-01.txt <<'EOF'
vf rm SESSION.TABS
echo rx-goclock-face
EOF

vgate_run 01 -- \
    --screen '$RUN_DIR/screen-01' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-01' \
    --script '$RUN_DIR/script-01.txt' \
    --script2 '$RUN_DIR/script2-01.txt' \
    --script2-after 'gotabwm: mode live' \
    --script3 '$RUN_DIR/script3-01.txt' \
    --script3-after 'goclock: painted epoch=' \
    --script3-delay 10 \
    --snapshot-after 'goclock: painted epoch=' \
    --snapshot-after 'rx-goclock-face' \
    --script-expect 'rx-goclock-face' --timeout 300

vgate_assert 01 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 01 serial-contains 'gotabwm: mode live'
vgate_assert 01 serial-contains 'exec: loaded GOCLOCK.ELF'
vgate_assert 01 serial-contains 'goclock: open id='
vgate_assert 01 serial-contains 'goclock: declare accepted'
vgate_assert 01 serial-contains 'goclock: zones local=UTC n='
vgate_assert 01 serial-contains 'goclock: present'
vgate_assert 01 serial-contains 'goclock: ktimer armed'
vgate_assert 01 serial-contains 'goclock: painted epoch='
vgate_assert 01 serial-contains 'rx-goclock-face'
vgate_assert 01 serial-absent 'goclock: ktimer arm failed'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'

# Pixel-probe geometry: canvas row i starts at y=56+i*20; scanout is canvas+(0,22), so glyph row
# i spans y=83+i*20..91+i*20 and column j spans x=18+j*8..26+j*8. The host allows a small lag
# because the seat composites on its own tick after the epoch marker.
vgate_assert 01 snapshot-archive 'snap-01-*.raw' tools/gate/spec-support/go-clock.pyar assert-01-snapshot-01

# run 02: countdown -> seat toast -> click-through
# The click gates on `timer done` — the app's own `notify id=` line: it is printed after the toast
# is already queued (hit-test scans the queue, not the pixels), and unlike `notify paint id=` it
# can never match a seat-side toast that predates the app.
vgate_file script-02.txt <<'EOF'
echo rx-goclock-02-boot
EOF

vgate_file script2-02.txt <<'EOF'
exec GOCLOCK.ELF
EOF

vgate_file script3-02.txt <<'EOF'
dui cycle
EOF

vgate_run 02 -- \
    --screen '$RUN_DIR/screen-02' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-02' \
    --script '$RUN_DIR/script-02.txt' \
    --script2 '$RUN_DIR/script2-02.txt' \
    --script2-after 'gotabwm: mode live' \
    --input-chords 'right,right,e,3,return' \
    --input-chords-after 'goclock: painted epoch=' \
    --script3 '$RUN_DIR/script3-02.txt' \
    --script3-after 'goclock: timer armed 3' \
    --pointer-virtio '112,702,d;112,702,u' \
    --pointer-virtio-after 'timer done' \
    --script-expect 'gotabwm: notify dismiss id=' --timeout 300

vgate_assert 02 serial-contains 'exec: loaded GOCLOCK.ELF'
vgate_assert 02 serial-contains 'goclock: declare accepted'
vgate_assert 02 serial-contains 'goclock: tab timer'
vgate_assert 02 serial-contains 'goclock: timer armed 3'

vgate_assert 02 serial-contains 'dui: cycle focused='

vgate_assert 02 serial-contains 'goclock: fired timer'
# A one-shot deadline fires exactly once — the multiplexer must not re-arm it.
vgate_assert 02 serial-exact 'goclock: fired timer' 1
vgate_assert 02 serial-absent 'goclock: notify refused timer'
vgate_assert 02 serial-contains 'gotabwm: notify id='
vgate_assert 02 serial-contains 'timer done'
vgate_assert 02 serial-contains 'gotabwm: notify paint id='
vgate_assert 02 serial-contains 'gotabwm: notify dismiss id='
vgate_assert 02 serial-contains 'gotabwm: tab focus id='
vgate_assert 02 serial-contains 'gotabwm: host focus id='
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'

# The chain as an ordering + identity check: fire precedes queue, queue precedes paint, paint
# precedes dismiss, and dismiss + focus markers name the same window id. Adoption prints focus
# markers at exec time, so the focus legs are first-after-dismiss, never overall-first;
# script-expect likewise ends on dismiss.
vgate_assert 02 python-archive tools/gate/spec-support/go-clock.pyar assert-02-python-01

# run 03: stopwatch + alarm surface
vgate_file script-03.txt <<'EOF'
echo rx-goclock-03-boot
EOF

vgate_file script2-03.txt <<'EOF'
exec GOCLOCK.ELF
EOF

# The rm runs after 'x'/'q' have settled: run 02's tab row survives its unclosed VM stop, and the
# cancelled app leaves its own rows empty — the rm makes run 04's boot a n=0 session so its arm is
# the only instance.
vgate_file script3-03.txt <<'EOF'
vf rm SESSION.TABS
echo rx-goclock-ok
EOF

# The first lap is the 'l' key, the second a pointer press inside the Lap plate: btnR2's canvas
# centre is (402,178), which the content viewport's scanout origin (0,22) places at (402,200).
# input-chords2 waits for lap 2, so the alarm half cannot jump tabs before the click wiring has
# fired.
vgate_run 03 -- \
    --screen '$RUN_DIR/screen-03' \
    --via-virtio \
    --script '$RUN_DIR/script-03.txt' \
    --script2 '$RUN_DIR/script2-03.txt' \
    --script2-after 'gotabwm: mode live' \
    --input-chords 'right,s,l' \
    --input-chords-after 'goclock: painted epoch=' \
    --pointer-virtio '402,200,d;402,200,u' \
    --pointer-virtio-after 'goclock: stopwatch lap 1 ' \
    --input-chords2 'right,right,2,3,5,9,return,x,q' \
    --input-chords2-after 'goclock: stopwatch lap 2 ' \
    --script3 '$RUN_DIR/script3-03.txt' \
    --script3-after 'goclock OK' \
    --script-expect 'rx-goclock-ok' --timeout 300

vgate_assert 03 serial-contains 'exec: loaded GOCLOCK.ELF'
vgate_assert 03 serial-contains 'goclock: tab stopwatch'
vgate_assert 03 serial-contains 'goclock: stopwatch start'
vgate_assert 03 serial-contains 'goclock: stopwatch lap 1 ns='
vgate_assert 03 serial-contains 'goclock: stopwatch lap 2 ns='
vgate_assert 03 serial-absent 'goclock: stopwatch lap refused'
vgate_assert 03 serial-contains 'goclock: tab timer'
vgate_assert 03 serial-contains 'goclock: tab alarm'
vgate_assert 03 serial-contains 'goclock: alarm armed 23:59 daily'
vgate_assert 03 serial-contains 'goclock: alarm deleted 23:59'
vgate_assert 03 serial-contains 'goclock: close'
vgate_assert 03 serial-contains 'goclock OK'
vgate_assert 03 serial-contains 'rx-goclock-ok'
vgate_assert 03 serial-absent 'goclock: deadline full'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'

# run 04: arm -> file + blob -> snapshot chord
vgate_file script-04.txt <<'EOF'
echo rx-goclock-04-boot
EOF

vgate_file script2-04.txt <<'EOF'
exec GOCLOCK.ELF
EOF

vgate_file script3-04.txt <<'EOF'
ps
smp
echo rx-goclock-saved
EOF

vgate_run 04 -- \
    --screen '$RUN_DIR/screen-04' \
    --via-virtio \
    --script '$RUN_DIR/script-04.txt' \
    --script2 '$RUN_DIR/script2-04.txt' \
    --script2-after 'gotabwm: mode live' \
    --input-chords 'right,right,right,2,3,5,9,return,ctrl-shift-s' \
    --input-chords-after 'goclock: painted epoch=' \
    --script3 '$RUN_DIR/script3-04.txt' \
    --script3-after 'gotabwm: snapshot saved ' \
    --script-expect 'rx-goclock-saved' --timeout 300

vgate_assert 04 serial-contains 'exec: loaded GOCLOCK.ELF'
vgate_assert 04 serial-contains 'goclock: declare accepted'
vgate_assert 04 serial-contains 'goclock: tab alarm'
vgate_assert 04 serial-contains 'goclock: alarm armed 23:59 daily'

vgate_assert 04 serial-contains 'goclock: alarm saved'
vgate_assert 04 share-contains 'GOCLOCK.ALARM' 'BEGIN:VCALENDAR'
vgate_assert 04 share-contains 'GOCLOCK.ALARM' 'X-VIRELAI-HHMM:2359'

vgate_assert 04 serial-contains 'goclock: state posted'

vgate_assert 04 serial-contains 'gotabwm: state ask id='
vgate_assert 04 serial-contains 'gotabwm: state save id='
vgate_assert 04 serial-contains ' ver=2'
vgate_assert 04 serial-contains 'gotabwm: snapshot saved '
vgate_assert 04 serial-contains 'rx-goclock-saved'
vgate_assert 04 serial-absent 'gotabwm: state drop'
vgate_assert 04 serial-absent 'goclock: alarm save failed'
vgate_assert 04 serial-absent 'goclock: deadline full'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'

# The row count is not pinned: an earlier leg's unclosed tab can leave a sibling row in the
# session.
vgate_assert 04 python-archive tools/gate/spec-support/go-clock.pyar assert-04-python-01

# run 05: reboot -> session restore -> armed -> fires
vgate_file script-05.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOSH.ELF serial
EOF

vgate_file script3-05.txt <<'EOF'
echo rx-goclock-restored
EOF

vgate_run 05 -- \
    --screen '$RUN_DIR/screen-05' \
    --net '$RUN_DIR/cap-05.bin' --net-arp-respond 10.0.0.2 \
    --net-sntp-respond 10.0.0.2 --net-sntp-skew 90000 \
    --script '$RUN_DIR/script-05.txt' \
    --script2 '$RUN_DIR/typed-sync-05.bin' --script2-after 'gosh: attached' \
    --script2-delay 10 \
    --script3 '$RUN_DIR/script3-05.txt' \
    --script3-after 'goclock: fired alarm' \
    --script-expect 'rx-goclock-restored' --timeout 300

vgate_assert 05 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 05 serial-contains 'gotabwm: mode live'

vgate_assert 05 serial-contains 'gotabwm: session load n='
vgate_assert 05 serial-contains ' mode=restore'
vgate_assert 05 serial-contains 'gotabwm: session reexec n='
vgate_assert 05 serial-contains 'gotabwm: session exec GOCLOCK.ELF'
vgate_assert 05 serial-contains 'goclock: declare accepted'

vgate_assert 05 serial-contains 'goclock: state restored'

vgate_assert 05 serial-contains 'goclock: alarm restored 23:59'
vgate_assert 05 serial-contains 'gosh: attached'
vgate_assert 05 serial-contains 'time sync: synced server=10.0.0.2'
vgate_assert 05 serial-contains 'rx-goclock-restored'
vgate_assert 05 serial-absent 'goclock: state refused'
vgate_assert 05 serial-absent 'goclock: alarm file bad'
vgate_assert 05 serial-absent 'goclock: deadline full'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'
# Armed AND fires — exactly once: the restored daily alarm fires its overdue occurrence and
# re-arms; it never repeats inside the leg.
vgate_assert 05 python-archive tools/gate/spec-support/go-clock.pyar assert-05-python-01

# run 06: reboot late-fire
# They share one store, not one alarm per window: the first late fire advances the row's persisted
# next-fire cursor and republishes it, so a viewer that opens after that save restores the row but
# is not due.
vgate_file script-06.txt <<'EOF'
write GOCLOCK.ALARM gocal1 1 2359
EOF

vgate_file script2-06.txt <<'EOF'
exec GOCLOCK.ELF
EOF

vgate_file script3-06.txt <<'EOF'
vf rm SESSION.TABS
vf rm SNAPSHOT.BUNDLE
vf rm SNAPSHOT.RESTORE
vf rm GOCLOCK.ALARM
echo rx-goclock-late-ok
EOF

vgate_run 06 -- \
    --screen '$RUN_DIR/screen-06' \
    --via-virtio \
    --script '$RUN_DIR/script-06.txt' \
    --script2 '$RUN_DIR/script2-06.txt' \
    --script2-after 'write: ok' \
    --script3 '$RUN_DIR/script3-06.txt' \
    --script3-after 'goclock: fired alarm' \
    --script3-delay 4 \
    --script-expect 'rx-goclock-late-ok' --timeout 300

vgate_assert 06 serial-contains 'write: ok (persisted '
vgate_assert 06 serial-contains 'exec: loaded GOCLOCK.ELF'
vgate_assert 06 serial-contains 'goclock: declare accepted'

vgate_assert 06 serial-contains 'goclock: alarm restored 23:59'
vgate_assert 06 serial-contains 'goclock: fired alarm0 late'
vgate_assert 06 python-archive tools/gate/spec-support/go-clock.pyar assert-06-python-01
vgate_assert 06 serial-contains 'rx-goclock-late-ok'
vgate_assert 06 serial-absent 'goclock: alarm file bad'
vgate_assert 06 serial-absent 'goclock: deadline full'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 serial-absent 'exited status=139'

# run 07: two alarms + preset timer -> gocal3 -> snapshot
# The alarm times are fixed HHMM fields: an armed row whose instant fell inside the leg's own
# ~4-minute window would fire early, so the asserts below only pin the arm markers, never the
# absence of a fire.
vgate_file script-07.txt <<'EOF'
echo rx-goclock-07-boot
EOF

vgate_file script2-07.txt <<'EOF'
exec GOCLOCK.ELF
EOF

vgate_file script3-07.txt <<'EOF'
echo rx-goclock-v2-armed
EOF

vgate_run 07 -- \
    --screen '$RUN_DIR/screen-07' \
    --via-virtio \
    --script '$RUN_DIR/script-07.txt' \
    --script2 '$RUN_DIR/script2-07.txt' \
    --script2-after 'gotabwm: mode live' \
    --input-chords 'right,right,right,0,6,4,5,return,1,9,2,0,o,left,1,ctrl-shift-s' \
    --input-chords-after 'goclock: painted epoch=' \
    --script3 '$RUN_DIR/script3-07.txt' \
    --script3-after 'goclock: fired timer' \
    --script-expect 'rx-goclock-v2-armed' --timeout 300

vgate_assert 07 serial-contains 'exec: loaded GOCLOCK.ELF'
vgate_assert 07 serial-contains 'goclock: declare accepted'
vgate_assert 07 serial-contains 'goclock: tab alarm'

vgate_assert 07 serial-contains 'goclock: alarm armed 06:45 daily'
vgate_assert 07 serial-contains 'goclock: alarm armed 19:20 once'

vgate_assert 07 serial-contains 'goclock: alarm saved'
vgate_assert 07 serial-contains 'goclock: state posted'
vgate_assert 07 share-contains 'GOCLOCK.ALARM' 'BEGIN:VCALENDAR'
vgate_assert 07 share-contains 'GOCLOCK.ALARM' 'X-VIRELAI-HHMM:645'
vgate_assert 07 share-contains 'GOCLOCK.ALARM' 'X-VIRELAI-HHMM:1920'

vgate_assert 07 serial-contains 'goclock: tab timer'
vgate_assert 07 serial-contains 'goclock: timer armed 60'
vgate_assert 07 serial-exact 'goclock: fired timer' 1

vgate_assert 07 serial-contains 'gotabwm: state ask id='
vgate_assert 07 serial-contains 'gotabwm: state save id='
vgate_assert 07 serial-contains 'gotabwm: snapshot saved '
vgate_assert 07 serial-contains 'rx-goclock-v2-armed'
vgate_assert 07 serial-absent 'goclock: alarm refused'
vgate_assert 07 serial-absent 'goclock: alarm full'
vgate_assert 07 serial-absent 'goclock: deadline full'
vgate_assert 07 serial-absent 'goclock: timer refused'
vgate_assert 07 serial-absent '[EXC] parking:'
vgate_assert 07 serial-absent 'exited status=139'

# Byte-level on the share, same idiom as run 04: exactly one SESSION.TABS app_state blob IS the
# two-row gocal3 line — the daily row flags 'd+', the once row 'o+', both summary-less ('\_').
vgate_assert 07 python-archive tools/gate/spec-support/go-clock.pyar assert-07-python-01

# run 08: restore boot — both rows armed, the daily re-armed
# A fresh boot's session load mode=restore re-execs GOCLOCK; restore_state hands the gocal3 blob
# back (the share file agrees — file wins on a tie) and each row re-arms under its index id:
# `alarm restored HH:MM daily` for the repeater, `alarm restored HH:MM once` for the one-shot.
vgate_file script-08.txt <<'EOF'
echo rx-goclock-08-boot
EOF

vgate_file script3-08.txt <<'EOF'
vf rm SESSION.TABS
vf rm SNAPSHOT.BUNDLE
vf rm SNAPSHOT.RESTORE
vf rm GOCLOCK.ALARM
echo rx-goclock-v2-restored
EOF

vgate_run 08 -- \
    --screen '$RUN_DIR/screen-08' \
    --via-virtio \
    --script '$RUN_DIR/script-08.txt' \
    --script3 '$RUN_DIR/script3-08.txt' \
    --script3-after 'goclock: alarm restored 19:20' \
    --script-expect 'rx-goclock-v2-restored' --timeout 300

vgate_assert 08 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 08 serial-contains 'gotabwm: mode live'
vgate_assert 08 serial-contains 'gotabwm: session load n='
vgate_assert 08 serial-contains ' mode=restore'
vgate_assert 08 serial-contains 'gotabwm: session reexec n='
vgate_assert 08 serial-contains 'gotabwm: session exec GOCLOCK.ELF'
vgate_assert 08 serial-contains 'goclock: declare accepted'

vgate_assert 08 serial-contains 'goclock: state restored'

vgate_assert 08 serial-contains 'goclock: alarm restored 06:45 daily'
vgate_assert 08 serial-contains 'goclock: alarm restored 19:20 once'
vgate_assert 08 serial-contains 'rx-goclock-v2-restored'
vgate_assert 08 serial-absent 'goclock: state refused'
vgate_assert 08 serial-absent 'goclock: alarm file bad'
vgate_assert 08 serial-absent 'goclock: deadline full'
vgate_assert 08 serial-absent '[EXC] parking:'
vgate_assert 08 serial-absent 'exited status=139'

# run 09: enforce-mode clock file writes
# A run-scoped `--cvc-file` overrides the armed share for that boot only; enforce mode uses no
# user rows, so the compiled base rows decide.

vgate_setup_python_archive tools/gate/spec-support/go-clock.pyar setup-02

vgate_file script-09.txt <<'EOF'
vf rm SESSION.TABS
vf rm SESSION.PANES
vf rm SNAPSHOT.BUNDLE
vf rm SNAPSHOT.RESTORE
vf rm NOTIFY.HIST
vf rm GOCLOCK.ALARM
wm
exec GOTABWM.ELF
EOF

vgate_file script2-09.txt <<'EOF'
exec GOCLOCK.ELF
EOF

vgate_file script3-09.txt <<'EOF'
echo rx-goclock-enf
EOF

vgate_run 09 -- \
    --screen '$RUN_DIR/screen-09' \
    --via-virtio \
    --cvc-file '$RUN_DIR/enf-share' \
    --script '$RUN_DIR/script-09.txt' \
    --script2 '$RUN_DIR/script2-09.txt' \
    --script2-after 'gotabwm: mode live' \
    --input-chords 'right,right,right,2,3,5,9,return,ctrl-shift-s' \
    --input-chords-after 'goclock: painted epoch=' \
    --script3 '$RUN_DIR/script3-09.txt' \
    --script3-after 'gotabwm: snapshot saved ' \
    --script-expect 'rx-goclock-enf' --timeout 300

vgate_assert 09 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 09 serial-contains 'gotabwm: mode live'
vgate_assert 09 serial-contains 'exec: loaded GOCLOCK.ELF'
vgate_assert 09 serial-contains 'goclock: declare accepted'
vgate_assert 09 serial-contains 'goclock: tab alarm'
vgate_assert 09 serial-contains 'goclock: alarm armed 23:59 daily'
# The arm's durable write landed: under enforce a missing `file` word would refuse it BY NAME, so
# `alarm saved` can only print because the row carried file and the write went through.
vgate_assert 09 serial-contains 'goclock: alarm saved'

vgate_assert 09 serial-contains 'goclock: state posted'

vgate_assert 09 serial-contains 'gotabwm: state ask id='
vgate_assert 09 serial-contains 'gotabwm: state save id='
vgate_assert 09 serial-contains 'gotabwm: snapshot saved '
vgate_assert 09 serial-contains 'rx-goclock-enf'
# The enforce legs' named failures, absent by name — a write refused under enforce names its
# binary and its word, never silently.
vgate_assert 09 serial-absent 'refused:file_denied name=GOCLOCK.ELF'
vgate_assert 09 serial-absent 'refused:file_denied name=GOTABWM.ELF'
vgate_assert 09 serial-absent 'refused:'

vgate_assert 09 serial-absent 'verdict=audit:'
vgate_assert 09 serial-absent 'goclock: alarm save failed'
vgate_assert 09 serial-absent 'goclock: deadline full'
vgate_assert 09 serial-absent '[EXC] parking:'
vgate_assert 09 serial-absent 'exited status=139'

vgate_assert 09 python-archive tools/gate/spec-support/go-clock.pyar assert-09-python-01

# run 10: the named-zone row — World row + seat face
# A run-scoped share (`--cvc-file`, the run-09 pattern) carries SETTINGS.TXT with
# `timezone=Europe/Berlin`, so the seat reads the row at boot — before its first chromeTick — and
# GOCLOCK's own settings.Load picks it up at exec.
vgate_setup_python_archive tools/gate/spec-support/go-clock.pyar setup-03

vgate_file script-10.txt <<'EOF'
vf rm SESSION.TABS
echo rx-goclock-10-boot
EOF

vgate_file script2-10.txt <<'EOF'
exec GOCLOCK.ELF
EOF

vgate_file script3-10.txt <<'EOF'
vf rm SESSION.TABS
echo rx-goclock-tz-ok
EOF

vgate_run 10 -- \
    --screen '$RUN_DIR/screen-10' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-10' \
    --cvc-file '$RUN_DIR/tz-share' \
    --script '$RUN_DIR/script-10.txt' \
    --script2 '$RUN_DIR/script2-10.txt' \
    --script2-after 'gotabwm: mode live' \
    --script3 '$RUN_DIR/script3-10.txt' \
    --script3-after 'goclock: painted epoch=' \
    --script3-delay 10 \
    --snapshot-after 'goclock: painted epoch=' \
    --snapshot-after 'rx-goclock-tz-ok' \
    --script-expect 'rx-goclock-tz-ok' --timeout 300

vgate_assert 10 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 10 serial-contains 'gotabwm: mode live'
vgate_assert 10 serial-contains 'gotabwm: clock-source kernel'
vgate_assert 10 serial-contains 'exec: loaded GOCLOCK.ELF'
vgate_assert 10 serial-contains 'goclock: declare accepted'
vgate_assert 10 serial-contains 'goclock: zones local=Europe/Berlin n=13'
vgate_assert 10 serial-contains 'goclock: zone 0 Europe/Berlin'
vgate_assert 10 serial-contains 'goclock: painted epoch='
vgate_assert 10 serial-contains 'rx-goclock-tz-ok'
vgate_assert 10 serial-absent '[EXC] parking:'
vgate_assert 10 serial-absent 'exited status=139'

vgate_assert 10 python-archive tools/gate/spec-support/go-clock.pyar assert-10-python-01

# The named world row, as pixels: row 0 is the settings row — decode its glyph cells at scanout
# y=83 (canvas y=61 plus the content viewport's 22 px origin) and require the exact clockfmt
# string python computes for the painted epoch (or a second either side of it, the run-01 lag
# window).
vgate_assert 10 snapshot-archive 'snap-10-*.raw' tools/gate/spec-support/go-clock.pyar assert-10-snapshot-01

# run 11: the .ics import verb + reopen
vgate_setup_python_archive tools/gate/spec-support/go-clock.pyar setup-04

vgate_file script-11.txt <<'EOF'
vf rm SESSION.TABS
vf rm GOCLOCK.ALARM
echo rx-goclock-11-boot
EOF

vgate_file script2-11.txt <<'EOF'
exec GOCLOCK.ELF import /host/MEET.ICS
EOF

vgate_file script3-11.txt <<'EOF'
exec GOCLOCK.ELF
EOF

vgate_run 11 -- \
    --screen '$RUN_DIR/screen-11' \
    --via-virtio \
    --script '$RUN_DIR/script-11.txt' \
    --script2 '$RUN_DIR/script2-11.txt' \
    --script2-after 'gotabwm: mode live' \
    --script3 '$RUN_DIR/script3-11.txt' \
    --script3-after 'goclock: import done' \
    --script-expect 'goclock: alarm restored 09:00 daily' --timeout 300

vgate_assert 11 serial-contains 'exec: loaded GOCLOCK.ELF'

vgate_assert 11 serial-contains 'goclock: import 14:30 once Quarterly sync'
vgate_assert 11 serial-contains 'goclock: import 09:00 daily Daily standup'
vgate_assert 11 serial-contains 'goclock: import --:-- all-day All-day thing'
vgate_assert 11 serial-contains 'goclock: import 10:00 weekly Weekly sync'
vgate_assert 11 serial-contains 'goclock: import 09:00 daily Overlap daily'
vgate_assert 11 serial-contains 'goclock: import 09:00 once Overlap once'
vgate_assert 11 serial-contains 'goclock: import refused recurrence-id'
vgate_assert 11 serial-contains 'goclock: import refused exrule'
vgate_assert 11 serial-contains 'goclock: import refused status'
vgate_assert 11 serial-contains 'goclock: alarm saved'
vgate_assert 11 serial-contains 'goclock: import done added=6 refused=3'

vgate_assert 11 serial-contains 'goclock: alarm restored 14:30 once'
vgate_assert 11 serial-exact 'goclock: alarm restored 09:00 daily' 2
vgate_assert 11 serial-contains 'goclock: alarm restored --:-- all-day'
vgate_assert 11 serial-contains 'goclock: alarm restored 10:00 weekly'
vgate_assert 11 serial-contains 'goclock: alarm restored 09:00 once'

vgate_assert 11 share-contains 'GOCLOCK.ALARM' 'BEGIN:VCALENDAR'
vgate_assert 11 share-contains 'GOCLOCK.ALARM' 'SUMMARY:Quarterly sync'
vgate_assert 11 share-contains 'GOCLOCK.ALARM' 'SUMMARY:All-day thing'
vgate_assert 11 share-contains 'GOCLOCK.ALARM' 'RRULE:FREQ=WEEKLY'

vgate_assert 11 serial-absent 'goclock: fired alarm'
vgate_assert 11 serial-absent 'goclock: alarm file bad'
vgate_assert 11 serial-absent '[EXC] parking:'
vgate_assert 11 serial-absent 'exited status=139'

# run 12: edit in place -> export verb
# The monitor stages a gocal3 row with a summary at the typed 0900 instant, so export must carry
# that summary back out.
vgate_file script-12.txt <<'EOF'
vf rm SESSION.TABS
vf rm GOCLOCK.ALARM
vf rm EDITOUT.ICS
write GOCLOCK.ALARM gocal3 1 1813136400 0900 d+ Reveille
EOF

vgate_file script2-12.txt <<'EOF'
exec GOCLOCK.ELF
EOF

vgate_file script3-12.txt <<'EOF'
exec GOCLOCK.ELF export /host/EDITOUT.ICS
EOF

vgate_run 12 -- \
    --screen '$RUN_DIR/screen-12' \
    --via-virtio \
    --script '$RUN_DIR/script-12.txt' \
    --script2 '$RUN_DIR/script2-12.txt' \
    --script2-after 'gotabwm: mode live' \
    --input-chords 'right,right,right,e,backspace,backspace,backspace,backspace,0,7,0,0,return,q' \
    --input-chords-after 'goclock: alarm restored 09:00 daily' \
    --script3 '$RUN_DIR/script3-12.txt' \
    --script3-after 'goclock OK' \
    --script-expect 'goclock: export done' --timeout 300

vgate_assert 12 serial-contains 'write: ok (persisted '
vgate_assert 12 serial-contains 'exec: loaded GOCLOCK.ELF'
vgate_assert 12 serial-contains 'goclock: declare accepted'

vgate_assert 12 serial-contains 'goclock: alarm restored 09:00 daily'
vgate_assert 12 serial-contains 'goclock: tab alarm'

vgate_assert 12 serial-contains 'goclock: alarm edited 07:00 daily'
vgate_assert 12 serial-contains 'goclock: alarm saved'
vgate_assert 12 serial-contains 'goclock: close'
vgate_assert 12 serial-contains 'goclock OK'

vgate_assert 12 serial-contains 'goclock: export done n=1 bound=32'
vgate_assert 12 share-contains 'EDITOUT.ICS' 'BEGIN:VCALENDAR'
vgate_assert 12 share-contains 'EDITOUT.ICS' 'SUMMARY:Reveille'
vgate_assert 12 share-contains 'EDITOUT.ICS' 'RRULE:FREQ=DAILY'
vgate_assert 12 serial-absent 'goclock: alarm refused'
vgate_assert 12 serial-absent 'goclock: alarm file bad'
vgate_assert 12 serial-absent 'goclock: export refused'
vgate_assert 12 serial-absent 'goclock: deadline full'
vgate_assert 12 serial-absent '[EXC] parking:'
vgate_assert 12 serial-absent 'exited status=139'

vgate_assert 12 python-archive tools/gate/spec-support/go-clock.pyar assert-12-python-01

# The monitor then stages an overdue gocal3 record (at=1); the reopened app restores it and fires
# once, marked late.
vgate_file script-13.txt <<'EOF'
vf rm SESSION.TABS
vf rm GOCLOCK.ALARM
EOF

vgate_file script2-13.txt <<'EOF'
exec GOCLOCK.ELF import /host/EDITOUT.ICS
EOF

vgate_file script3-13.txt <<'EOF'
write GOCLOCK.ALARM gocal3 1 1 0700 d+ Reveille
exec GOCLOCK.ELF
EOF

vgate_run 13 -- \
    --screen '$RUN_DIR/screen-13' \
    --via-virtio \
    --script '$RUN_DIR/script-13.txt' \
    --script2 '$RUN_DIR/script2-13.txt' \
    --script2-after 'gotabwm: mode live' \
    --script3 '$RUN_DIR/script3-13.txt' \
    --script3-after 'goclock: import done' \
    --script-expect 'goclock: fired alarm0 late' --timeout 300

vgate_assert 13 serial-contains 'exec: loaded GOCLOCK.ELF'

vgate_assert 13 serial-contains 'goclock: import 07:00 daily Reveille'
vgate_assert 13 serial-contains 'goclock: import done added=1 refused=0'
vgate_assert 13 serial-contains 'goclock: alarm saved'

vgate_assert 13 serial-contains 'write: ok (persisted '
vgate_assert 13 serial-contains 'goclock: alarm restored 07:00 daily'
vgate_assert 13 serial-exact 'goclock: fired alarm0 late' 1
vgate_assert 13 serial-absent 'goclock: import refused'
vgate_assert 13 serial-absent 'goclock: alarm file bad'
vgate_assert 13 serial-absent 'goclock: deadline full'
vgate_assert 13 serial-absent 'exited status=139'

# run 14: the comms-chain clock leg
vgate_setup_python_archive tools/gate/spec-support/go-clock.pyar setup-05

vgate_file script-14.txt <<'EOF'
vf rm SESSION.TABS
vf rm GOCLOCK.ALARM
vf rm EDITOUT.ICS
write GOCLOCK.ALARM gocal3 1 1813136400 0900 d+ Reveille
EOF

vgate_file script2-14.txt <<'EOF'
exec GOCLOCK.ELF
EOF

vgate_file script3-14.txt <<'EOF'
exec GOSH.ELF -c "source /host/GOCHAIN.SH"
EOF

vgate_run 14 -- \
    --screen '$RUN_DIR/screen-14' \
    --via-virtio \
    --script '$RUN_DIR/script-14.txt' \
    --script2 '$RUN_DIR/script2-14.txt' \
    --script2-after 'gotabwm: mode live' \
    --input-chords 'right,right,right,e,backspace,backspace,backspace,backspace,0,7,0,0,return,q' \
    --input-chords-after 'goclock: alarm restored 09:00 daily' \
    --script3 '$RUN_DIR/script3-14.txt' \
    --script3-after 'goclock OK' \
    --script-expect 'goclock: import done' --timeout 300

vgate_assert 14 serial-contains 'write: ok (persisted '
vgate_assert 14 serial-contains 'exec: loaded GOCLOCK.ELF'

vgate_assert 14 serial-contains 'goclock: alarm restored 09:00 daily'
vgate_assert 14 serial-contains 'goclock: alarm edited 07:00 daily'
vgate_assert 14 serial-contains 'goclock: alarm saved'
vgate_assert 14 serial-contains 'goclock OK'

vgate_assert 14 serial-contains 'exec: loaded GOSH.ELF'
vgate_assert 14 serial-contains 'goclock: export done n=1 bound=32'
vgate_assert 14 share-contains 'EDITOUT.ICS' 'BEGIN:VCALENDAR'
vgate_assert 14 share-contains 'EDITOUT.ICS' 'SUMMARY:Reveille'
vgate_assert 14 share-contains 'EDITOUT.ICS' 'RRULE:FREQ=DAILY'

vgate_assert 14 serial-contains 'goclock: import 07:00 daily Reveille'
vgate_assert 14 serial-contains 'goclock: import done added=1 refused=0'
vgate_assert 14 serial-absent 'goclock: alarm refused'
vgate_assert 14 serial-absent 'goclock: alarm file bad'
vgate_assert 14 serial-absent 'goclock: export refused'
vgate_assert 14 serial-absent 'goclock: import refused'
vgate_assert 14 serial-absent 'goclock: deadline full'
vgate_assert 14 serial-absent 'gosh: error'
vgate_assert 14 serial-absent '[EXC] parking:'
vgate_assert 14 serial-absent 'exited status=139'

vgate_assert 14 python-archive tools/gate/spec-support/go-clock.pyar assert-14-python-01

# run 15: alarm labels — prompt-set, toast-carried
# Iteration safety: delete both rows before quitting; any later `session write` can otherwise
# republish a non-empty blob after the SESSION.TABS rm. The last posted blob must be the empty
# state.
vgate_file script-15.txt <<'EOF'
vf rm SESSION.TABS
write GOCLOCK.ALARM gocal3 2 1 0645 d+ Wakesup 1 2359 o+ Old
echo rx-goclock-15-boot
EOF

vgate_file script2-15.txt <<'EOF'
exec GOCLOCK.ELF
EOF

vgate_file script3-15.txt <<'EOF'
vf rm SESSION.TABS
vf rm GOCLOCK.ALARM
echo rx-goclock-label-ok
EOF

vgate_run 15 -- \
    --screen '$RUN_DIR/screen-15' \
    --via-virtio \
    --script '$RUN_DIR/script-15.txt' \
    --script2 '$RUN_DIR/script2-15.txt' \
    --script2-after 'gotabwm: mode live' \
    --input-chords 'right,right,right,l,backspace,backspace,backspace,M,e,d,space,p,a,c,k,return,x,x,q' \
    --input-chords-after 'goclock: alarm restored 23:59' \
    --script3 '$RUN_DIR/script3-15.txt' \
    --script3-after 'goclock OK' \
    --script3-delay 10 \
    --script-expect 'rx-goclock-label-ok' --timeout 300

vgate_assert 15 serial-contains 'write: ok (persisted '
vgate_assert 15 serial-contains 'exec: loaded GOCLOCK.ELF'
vgate_assert 15 serial-contains 'goclock: declare accepted'

vgate_assert 15 serial-contains 'goclock: alarm restored 06:45 daily'
vgate_assert 15 serial-contains 'goclock: alarm restored 23:59 once'

vgate_assert 15 serial-exact 'goclock: fired alarm0 late' 1
vgate_assert 15 serial-exact 'goclock: fired alarm1 late' 1

vgate_assert 15 serial-contains 'alarm0 Wakesup done'
vgate_assert 15 serial-contains 'alarm1 Old done'

vgate_assert 15 serial-contains 'goclock: alarm label 23:59 Med pack'
# The commit republished through both carriers — the record's escaped token (Med\spack) is
# byte-pinned by the host test, since the leg's own teardown (below) empties the store before the
# share assert could read it.
vgate_assert 15 serial-contains 'goclock: alarm saved'
vgate_assert 15 serial-contains 'goclock: state posted'

vgate_assert 15 serial-contains 'goclock: alarm deleted 23:59'
vgate_assert 15 serial-contains 'goclock: alarm deleted 06:45'
vgate_assert 15 serial-contains 'goclock: close'
vgate_assert 15 serial-contains 'goclock OK'
vgate_assert 15 serial-contains 'rx-goclock-label-ok'
vgate_assert 15 serial-absent 'goclock: alarm refused'
vgate_assert 15 serial-absent 'goclock: alarm file bad'
vgate_assert 15 serial-absent 'goclock: deadline full'
vgate_assert 15 serial-absent '[EXC] parking:'
vgate_assert 15 serial-absent 'exited status=139'

# run 16: TZID weekly recurrence
vgate_setup_python_archive tools/gate/spec-support/go-clock.pyar setup-06

vgate_file script-16.txt <<'EOF'
vf rm SESSION.TABS
vf rm GOCLOCK.ALARM
vf rm WEEKOUT.ICS
vf rm WEEKRT.ICS
EOF

vgate_file script2-16.txt <<'EOF'
exec GOSH.ELF -c "source /host/WEEKBOOT.SH"
EOF

vgate_file script3-16.txt <<'EOF'
exec GOSH.ELF -c "source /host/WEEKCHAIN.SH"
EOF

vgate_run 16 -- \
    --screen '$RUN_DIR/screen-16' \
    --via-virtio \
    --script '$RUN_DIR/script-16.txt' \
    --script2 '$RUN_DIR/script2-16.txt' \
    --script2-after 'gotabwm: mode live' \
    --script3 '$RUN_DIR/script3-16.txt' \
    --script3-after 'week-edit-done' \
    --script-expect 'week-chain-done' --timeout 300

vgate_assert 16 serial-contains 'goclock: import 09:00 weekly TZ weekly'
vgate_assert 16 serial-contains '2030-03-04 09:00:00 EST UTC-05:00 weekly TZ weekly'
vgate_assert 16 serial-contains '2030-03-18 09:00:00 EDT UTC-04:00 weekly TZ weekly'
vgate_assert 16 serial-absent '2030-03-11 09:00:00'
vgate_assert 16 serial-exact 'goclock: import refused dup' 2
vgate_assert 16 serial-exact 'goclock: import done added=0 refused=2' 1
vgate_assert 16 serial-contains 'goclock: import refused method'
vgate_assert 16 serial-contains 'goclock: import refused calscale'
vgate_assert 16 serial-contains 'goclock: import refused version'
vgate_assert 16 serial-contains 'goclock: import done added=0 refused=3'
vgate_assert 16 serial-contains '2030-03-10 03:00:00 EDT UTC-04:00 daily gap survivor'
vgate_assert 16 serial-absent '2030-03-10 03:00:00 EDT UTC-04:00 daily gap candidate'
vgate_assert 16 serial-absent '2030-03-10 02:30:00 EDT UTC-04:00 daily gap candidate'
vgate_assert 16 serial-contains '2030-03-10 03:30:00 EDT UTC-04:00 daily gap candidate'
vgate_assert 16 serial-contains '2030-03-11 02:30:00 EDT UTC-04:00 daily gap candidate'
vgate_assert 16 serial-contains 'goclock: import refused dtstart'
vgate_assert 16 serial-exact 'goclock: import refused dtstart' 3
vgate_assert 16 serial-contains 'goclock: import refused dtend'
vgate_assert 16 serial-contains 'goclock: import refused exdate'
vgate_assert 16 serial-contains 'goclock: import refused rrule'
vgate_assert 16 serial-contains 'goclock: import refused property'
vgate_assert 16 serial-contains 'goclock: import refused structure'
vgate_assert 16 serial-exact 'goclock: import refused structure' 2
vgate_assert 16 serial-contains 'goclock: import done added=0 refused=9'
vgate_assert 16 serial-contains 'goclock: alarm edited 08:30 weekly'
vgate_assert 16 serial-contains 'goclock: alarm edited 09:00 once'
vgate_assert 16 serial-exact 'goclock: export done n=4 bound=32' 2
vgate_assert 16 serial-contains 'goclock: import 08:30 weekly TZ weekly'
vgate_assert 16 serial-contains 'goclock: import 09:00 once All-day edit'
vgate_assert 16 serial-exact 'goclock: import done added=2 refused=0' 2
vgate_assert 16 serial-exact 'goclock: import done added=4 refused=0' 1
vgate_assert 16 share-contains 'WEEKOUT.ICS' 'DTSTART;TZID=America/New_York:20300304T083000'
vgate_assert 16 share-contains 'WEEKOUT.ICS' 'RRULE:FREQ=WEEKLY;BYDAY=MO'
vgate_assert 16 share-contains 'WEEKOUT.ICS' 'EXDATE;TZID=America/New_York:20300311T090000'
vgate_assert 16 share-contains 'WEEKOUT.ICS' 'DTSTART:20300318T090000'
vgate_assert 16 share-contains 'WEEKOUT.ICS' 'DTEND:20300319T090000'
vgate_assert 16 python-archive tools/gate/spec-support/go-clock.pyar assert-16-python-01
vgate_assert 16 serial-absent 'goclock: alarm file bad'
vgate_assert 16 serial-absent '[EXC] parking:'
vgate_assert 16 serial-absent 'exited status=139'

vgate_assert 16 python-archive tools/gate/spec-support/go-clock.pyar assert-16-python-02
