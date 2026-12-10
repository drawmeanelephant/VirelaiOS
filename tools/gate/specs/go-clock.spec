# go-clock.spec -- GOCLOCK.ELF (M144a #2794 + M144b #2795 + M152b #2916
# + M187d #3185 + M193b #3254 + #4026 + M227c #4120)
# class-B gate: the four-tab clock app (World / Stopwatch / Timer / Alarm)
# hosted by the live Go seat, with every app deadline multiplexed onto the
# process's ONE kernel app timer (sys_timer_set / EvTimer kind 9,
# kernel/src/app_timers.zig), and the alarm list persisting through the
# seat's save_state blob and its own crash-safe share file.
#
# user/go/goclock is a tabapp client: init -> declare (kind-8 WM_RPC) ->
# present -> accept injected keystrokes. Its scheduler (sched.go) arms the
# kernel timer for the earliest pending deadline and fans each TIMER event
# out to every due entry; a fired user deadline raises a seat toast
# (vi.Notify, WM_RPC kind 12) and prints `goclock: fired <id>` (alarm
# deadline ids are the row index: alarm0..alarm31).
#
# Legs:
#   run 01  the World tab as PIXELS. The seat hosts the app in the desktop
#           content viewport — its surface origin is scanout (0,22) under
#           the 22px rail, so scanout y is canvas y+22 (x is unchanged).
#           The app prints
#           `goclock: painted epoch=<n>` once per presented frame; the
#           probe takes the last marker's epoch, computes each row's
#           string on the HOST (python's own gmtime for epoch+offset, the
#           label re-canonicalized from the app-claimed zone), and
#           glyph-decodes the scanout's 8x8 cells against the same
#           font8x8 table the widget kit paints with — two zones must
#           render the same instant at their own offsets.
#   run 02  the countdown -> toast -> click-through chain. Chords switch
#           to the Timer tab and arm a 3-second timer; `dui cycle` blurs
#           the app so the focus change is real; the seat paints the
#           toast (slot 0 of notifyRect(1280,720,0,1) = (8,692,208,20),
#           centre 112,702); the pointer press on it dismisses the toast
#           and focuses GOCLOCK's tab — dismiss/focus markers bound to
#           the sender id the `notify id=` line named.
#   run 03  the stopwatch + alarm surface: the watch ticks via the same
#           multiplexed timer (start plus keyboard and pointer Lap markers),
#           and a 4-digit
#           HHMM entry arms the daily alarm (`goclock: alarm armed
#           HH:MM`), then cancels.
#   run 04  M144b save half: chords arm 23:59 — the app publishes
#           `gocal3 <n> <at> <hhmm> <flags> <sum>` crash-safe to
#           /host/GOCLOCK.ALARM
#           (`goclock: alarm saved`) and pushes the same record through
#           save_state (`state posted`); the ctrl-shift-s chord then asks
#           every bound tab, stores the blob in SESSION.TABS's AS trailer
#           and publishes SNAPSHOT.BUNDLE (`gotabwm: snapshot saved`).
#   run 05  M144b restore half: a fresh boot's session load mode=restore
#           re-execs GOCLOCK — restore_state hands the blob back
#           (`state restored`, `alarm restored 23:59`); then a `time sync`
#           inside serial-attached GOSH steps the wall clock +90000 s
#           (--net-sntp-skew) and the armed deadline, now long due, fires
#           exactly once on the next face tick — "came due while the
#           machine was suspended", observed live. The typed sync waits
#           --script2-delay 10 past `gosh: attached`: the `net arp` reply
#           is learned asynchronously by the RX drain, and under vgate_repeat
#           contention the request occasionally lands before the learn —
#           `time sync` then reports `no route` and the leg times out.
#   run 06  M144b reboot leg: a hand-staged stale record (`write
#           GOCLOCK.ALARM gocal1 1 2359`, the monitor's own share write)
#           re-arms from the file at exec and the overdue deadline fires
#           once at start, marked late (`goclock: fired alarm0 late`) —
#           also the gocal1-still-reads leg.
#   run 07  M152b arm leg: chords add a daily 06:45 and a once 19:20 row
#           on the Alarm tab, preset key '1' arms the 60 s countdown on
#           the Timer tab (`goclock: timer armed 60` -> `goclock: fired
#           timer`), and ctrl-shift-s snapshots the gocal3 list into
#           SESSION.TABS + the share file.
#   run 08  M152b restore leg: a fresh boot's session restore re-execs
#           GOCLOCK — both rows come back (`goclock: alarm restored
#           HH:MM daily|once`), the daily one armed to ring again. Tail
#           cleanup leaves the share empty for the next iteration.
#   run 11  M187d (#3185) import leg: `exec GOCLOCK.ELF import
#           /host/MEET.ICS` runs the headless verb — two VEVENTs land as
#           gocal3 rows (a once 14:30 and a FREQ=DAILY 09:00, summaries
#           aboard since M193b), an all-day and a FREQ=WEEKLY event name
#           their refusals, then a plain `exec GOCLOCK.ELF` reopens the
#           app and the `alarm restored` markers prove the rows survived
#           reopen.
#   run 12  M193b (#3254) edit+export leg: a staged gocal3 row (summary
#           aboard) restores into the app; 'e' edits its HHMM in place
#           (`alarm edited 07:00 daily`), the app quits, and the
#           headless `export` verb writes the persisted list as a
#           VCALENDAR through WriteFileSafe — EDITOUT.ICS on the share,
#           `export done n=1 bound=8` naming MaxAlarms ≤ ical.MaxEvents.
#   run 13  M193b re-parse + fire leg: a fresh boot re-imports the app's
#           own export — the `import 07:00 daily Reveille` verdict is the
#           independent-reader proof the emitted file round-trips,
#           summary and RRULE alike. The run-06 idiom then stages an
#           overdue gocal3 record and the reopened app restores it and
#           fires once, marked late — the persisted row re-armed and
#           fired, closing edit -> export -> re-parse -> restore -> fire.
#   run 14  M193d (#3256) comms-chain leg: the same edit -> export ->
#           re-parse chain compressed into one boot — the staged gocal3
#           row edits 0900 -> 0700 in place, `export` publishes
#           EDITOUT.ICS through WriteFileSafe, the store is then cleared
#           and `import` re-parses the app's own export into a fresh
#           list, the verdict naming the round-tripped instant.
#   run 15  #3782 alarm labels: a staged overdue two-row record (labels
#           aboard) restores and late-fires — each row's toast names its
#           label; then 'l' opens the appkit prompt on the picked row,
#           the preloaded label is backspaced and 'Med pack' retyped +
#           Return commits the rename ('alarm saved'/'state posted' are
#           the republish evidence). The leg then DELETES both rows so
#           the app's last posted blob is empty — a session row that
#           survives the tail's rm carries 'no state' and nothing
#           restores into the next iteration (observed leaks: 04-03's
#           blob check found the 3-row union, 05-03 double-fired).
#
# HOST PREREQUISITES (the gate fails honestly when missing):
#   bash tools/go/build-goclock.sh  ->  .build/go/GOCLOCK.ELF
#   bash tools/go/build-gotabwm.sh  ->  .build/go/GOTABWM.ELF
#   bash tools/go/build-gosh.sh     ->  .build/go/GOSH.ELF (run 05)
#
# exec-order: assert-proven -- each run ends on a marker only its own
# stage chain can produce.

vgate_name go-clock "issue #2794 M144a + #2795 M144b + #2916 M152b + #3185 M187d + #3254 M193b + #3256 M193d + #3782 + #4026 + #4120: GOCLOCK.ELF — world clock, stopwatch with laps, timer, alarm->toast over one multiplexed kernel timer; the v2 calendar store (up to 32 events, all-day/TZID/weekly/monthly recurrence, toggled, summary'd) persists through save_state + its own share file, gocal1/gocal2/gocal3 still read, late-fire on start; the .ics import verb lands VEVENTs into the same store and the export verb writes it back — alarms edit in place and re-import their own export, the chain leg proving edit -> export -> re-parse inside one boot; #4026's Lap control records and rows stopwatch splits; 'l' labels a row through the appkit prompt and the label rides the row and the fired toast"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 3 BOOTS

vgate_setup_python_archive tools/gate/spec-support/go-clock.pyar setup-01

# --- run 01: the World face, as pixels ------------------------------------
# Boot, seat autostarts (wm=gotabwm default), exec the app, let it paint a
# few seconds of frames, snapshot, then end on the marker script3 prints.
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

# The pixel probe. Geometry (pinned by user/go/goclock/main.go's layout
# and widgets.drawGlyphRun): row i's plate is (16, 56+i*20, 608, 18) in
# canvas coords; the bitmap run lives in plate.Inset(2). The seat places
# the canvas at scanout (0,22), so glyph cell j occupies
#   x = 18+j*8 .. 26+j*8,  y = 83+i*20 .. 91+i*20   (scanout px).
# Each row's string is clockfmt.Format: 'YYYY-MM-DD HH:MM:SS UTC±HH:MM'
# (29 chars). The host recomputes the string from the app's epoch marker
# (plus a small lag window — the seat composites on its own ~1s tick, so
# the snapshotted frame can trail the marker) and requires a glyph-exact
# match on at least TWO rows: the settings row (UTC on a default share)
# and a fixed-offset row.
#
# #2795: the kind-4 snap request reads a live scanout while the seat's
# composite tick runs on its own cadence — under vgate_repeat an iteration
# occasionally captures a pre-surface frame (observed: seat chrome present,
# the shared-surface region still background). The spec therefore fires two
# spaced triggers — the first painted marker and the terminal marker — and
# the probe accepts ANY captured frame that reads back a world face, while
# still failing closed when no capture carries the app's pixels.
vgate_assert 01 snapshot-archive 'snap-01-*.raw' tools/gate/spec-support/go-clock.pyar assert-01-snapshot-01

# --- run 02: countdown -> seat toast -> click-through ---------------------
# Arm a 3-second timer on the Timer tab ('e' opens the custom-seconds
# entry — a bare '3' would arm the 3-minute preset), blur the app with
# dui cycle so the click's focus change is a real transition, then press
# the painted toast.
# The click gates on `timer done` — the app's own `notify id=` line: it is
# printed after the toast is already queued (hit-test scans the queue, not
# the pixels), and unlike `notify paint id=` it can never match a seat-side
# toast that predates the app. Run 01's `vf rm SESSION.TABS` keeps the
# session-restore refusal toast out of runs 02/03 entirely.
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
# The blur: focus left the app before the deadline fired.
vgate_assert 02 serial-contains 'dui: cycle focused='
# The fire chain, in order: deadline fired -> marker + notify request ->
# seat queued -> toast painted -> click dismissed -> sender focused.
vgate_assert 02 serial-contains 'goclock: fired timer'
# A one-shot deadline fires exactly once — the multiplexer must not
# re-arm it.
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

# The chain as an ordering + identity check: the fire precedes the queue,
# the queue precedes the paint, the paint precedes the dismiss, and the
# dismiss + focus markers name the same window id the queue line carried —
# the toast belonged to GOCLOCK and the click focused exactly it.
#
# The adoption pair is the trap: a fresh declare's taskbar-click prints
# `gotabwm: host focus id=` AND `gotabwm: tab focus id=` at exec time —
# long before the timer fires — so the focus legs of this chain are the
# FIRST occurrences AFTER the dismiss, not the first occurrences overall.
# (The same reason `--script-expect` ends on the dismiss marker, never on
# a focus one: a focus marker at adoption would stop the VM while the
# armed timer was still counting.)
vgate_assert 02 python-archive tools/gate/spec-support/go-clock.pyar assert-02-python-01

# --- run 03: stopwatch + alarm surface ------------------------------------
# The same multiplexed timer drives the watch's 1 Hz face; the alarm arm
# is the sched.Add that takes HHMM -> next civil occurrence, daily repeat.
vgate_file script-03.txt <<'EOF'
echo rx-goclock-03-boot
EOF

vgate_file script2-03.txt <<'EOF'
exec GOCLOCK.ELF
EOF

# The rm runs after 'x'/'q' have settled: run 02's tab row survives its
# unclosed VM stop, and the cancelled app leaves its own rows empty — the
# rm makes run 04's boot a n=0 session so its arm is the only instance.
vgate_file script3-03.txt <<'EOF'
vf rm SESSION.TABS
echo rx-goclock-ok
EOF

# 'q' is the app's own quit key (Escape is not a gate chord); the run ends
# on the rx marker after goclock's clean-exit pair prints. 'x' deletes the
# picked alarm row first — with M144b persistence an armed-at-exit alarm
# would leak a GOCLOCK.ALARM file and an armed state blob into run 04's
# boot. The first lap is the 'l' key, the second a pointer press inside
# the Lap plate: btnR2's canvas centre is (402,178), which the content
# viewport's scanout origin (0,22) places at (402,200). input-chords2
# waits for lap 2, so the alarm half cannot jump tabs before the click
# wiring has fired.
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

# --- run 04 (M144b): arm -> file + blob -> snapshot chord ------------------
# Chords switch to the Alarm tab and arm 23:59: the app publishes
# `gocal3 1 <at> 2359 d+ \_` crash-safe to /host/GOCLOCK.ALARM and pushes
# the same record through save_state. ctrl-shift-s then asks every bound
# tab and captures the bundle — SESSION.TABS's AS trailer carries the
# blob.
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
# The record landed crash-safe on the share...
vgate_assert 04 serial-contains 'goclock: alarm saved'
vgate_assert 04 share-contains 'GOCLOCK.ALARM' 'BEGIN:VCALENDAR'
vgate_assert 04 share-contains 'GOCLOCK.ALARM' 'X-VIRELAI-HHMM:2359'
# ...and the unsolicited push kept the seat's stored blob current.
vgate_assert 04 serial-contains 'goclock: state posted'
# The snapshot chord asked the bound tab, stored its answer on the tab's
# session record, republished the session, and captured the bundle.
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

# Byte-level on the share (the go-wm-tabs run-12 idiom): the .tabs v2
# trailer framing and the record — exactly one row's blob IS the gocal3
# line, byte identity being the card's claim. The row count is not pinned:
# an earlier leg's unclosed tab can leave a sibling row in the session.
vgate_assert 04 python-archive tools/gate/spec-support/go-clock.pyar assert-04-python-01

# --- run 05 (M144b): reboot -> session restore -> armed -> fires -----------
# A fresh boot's session load re-execs GOCLOCK; restore_state hands the
# blob back and the alarm re-arms (`alarm restored`). Then `time sync`
# inside serial-attached GOSH steps the wall clock 25 hours forward — the
# armed instant is long past — and the next face tick fires it ONCE: the
# daily repeater catches up to the next future occurrence rather than
# re-firing. `fired alarm` late-spellings count too (a sub-minute boundary
# arm is still an honest single fire).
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
# n is unpinned — the first-boot workspace's GOSH tab is a second row.
vgate_assert 05 serial-contains 'gotabwm: session load n='
vgate_assert 05 serial-contains ' mode=restore'
vgate_assert 05 serial-contains 'gotabwm: session reexec n='
vgate_assert 05 serial-contains 'gotabwm: session exec GOCLOCK.ELF'
vgate_assert 05 serial-contains 'goclock: declare accepted'
# The stored blob came back through restore_state...
vgate_assert 05 serial-contains 'goclock: state restored'
# ...and the persisted record re-armed the daily alarm.
vgate_assert 05 serial-contains 'goclock: alarm restored 23:59'
vgate_assert 05 serial-contains 'gosh: attached'
vgate_assert 05 serial-contains 'time sync: synced server=10.0.0.2'
vgate_assert 05 serial-contains 'rx-goclock-restored'
vgate_assert 05 serial-absent 'goclock: state refused'
vgate_assert 05 serial-absent 'goclock: alarm file bad'
vgate_assert 05 serial-absent 'goclock: deadline full'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'
# Armed AND fires — exactly once: the restored daily alarm fires its
# overdue occurrence and re-arms; it never repeats inside the leg.
vgate_assert 05 python-archive tools/gate/spec-support/go-clock.pyar assert-05-python-01

# --- run 06 (M144b): reboot late-fire --------------------------------------
# The monitor's own share write stages the record the app itself writes —
# `gocal1 1 2359`, due at epoch 1 — so the exec is a reboot landing after
# the armed instant: the file re-arms the alarm and the overdue deadline
# fires once at start, marked late. Run 05's residue may add a second
# session-restored goclock beside the exec'd one. They share one store,
# not one alarm per window: the first late fire advances the row's
# persisted next-fire cursor and republishes it, so a viewer that opens
# after that save restores the row but is not due. The leg holds cleanup
# long enough for the exec'd instance to restore; the assert requires
# exactly one late fire across every instance and no plain fire. Tail
# cleanup (monitor context — run 06 attaches no gosh) leaves the share
# empty of clock state so the next iteration boots clean.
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
# Re-armed from the file, then fired once on start — marked late.
vgate_assert 06 serial-contains 'goclock: alarm restored 23:59'
vgate_assert 06 serial-contains 'goclock: fired alarm0 late'
vgate_assert 06 python-archive tools/gate/spec-support/go-clock.pyar assert-06-python-01
vgate_assert 06 serial-contains 'rx-goclock-late-ok'
vgate_assert 06 serial-absent 'goclock: alarm file bad'
vgate_assert 06 serial-absent 'goclock: deadline full'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 serial-absent 'exited status=139'

# --- run 07 (M152b): two alarms + preset timer -> gocal3 -> snapshot -----
# Chords switch to the Alarm tab and add two rows — 06:45 daily via
# Return, 19:20 once via 'o' — then 'left' reaches the Timer tab and '1'
# arms the 1-minute preset, so `goclock: fired timer` lands inside the
# leg. ctrl-shift-s (same batch — the state ask is answered while the
# countdown runs) snapshots the gocal3 list for run 08's restore boot.
# The alarm times are fixed HHMM fields: an armed row whose instant fell
# inside the leg's own ~4-minute window would fire early, so the asserts
# below only pin the arm markers, never the absence of a fire.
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
# Two rows side by side: the daily wake-up and the one-off reminder.
vgate_assert 07 serial-contains 'goclock: alarm armed 06:45 daily'
vgate_assert 07 serial-contains 'goclock: alarm armed 19:20 once'
# Every mutation republished the gocal3 list through both carriers.
vgate_assert 07 serial-contains 'goclock: alarm saved'
vgate_assert 07 serial-contains 'goclock: state posted'
vgate_assert 07 share-contains 'GOCLOCK.ALARM' 'BEGIN:VCALENDAR'
vgate_assert 07 share-contains 'GOCLOCK.ALARM' 'X-VIRELAI-HHMM:645'
vgate_assert 07 share-contains 'GOCLOCK.ALARM' 'X-VIRELAI-HHMM:1920'
# One key armed the 1-minute preset and it fired its marker, exactly once.
vgate_assert 07 serial-contains 'goclock: tab timer'
vgate_assert 07 serial-contains 'goclock: timer armed 60'
vgate_assert 07 serial-exact 'goclock: fired timer' 1
# The snapshot chord captured the session with the blob aboard.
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

# Byte-level on the share, same idiom as run 04: exactly one SESSION.TABS
# app_state blob IS the two-row gocal3 line — the daily row flags 'd+',
# the once row 'o+', both summary-less ('\_').
vgate_assert 07 python-archive tools/gate/spec-support/go-clock.pyar assert-07-python-01

# --- run 08 (M152b): restore boot — both rows armed, the daily re-armed ---
# A fresh boot's session load mode=restore re-execs GOCLOCK; restore_state
# hands the gocal3 blob back (the share file agrees — file wins on a tie)
# and each row re-arms under its index id: `alarm restored HH:MM daily`
# for the repeater, `alarm restored HH:MM once` for the one-shot. No
# timer comes back — a countdown is a deadline, not a record. Tail
# cleanup leaves the share empty of clock state for the next iteration.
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
# The stored blob came back through restore_state...
vgate_assert 08 serial-contains 'goclock: state restored'
# ...and both rows re-armed: the daily one armed to ring again tomorrow.
vgate_assert 08 serial-contains 'goclock: alarm restored 06:45 daily'
vgate_assert 08 serial-contains 'goclock: alarm restored 19:20 once'
vgate_assert 08 serial-contains 'rx-goclock-v2-restored'
vgate_assert 08 serial-absent 'goclock: state refused'
vgate_assert 08 serial-absent 'goclock: alarm file bad'
vgate_assert 08 serial-absent 'goclock: deadline full'
vgate_assert 08 serial-absent '[EXC] parking:'
vgate_assert 08 serial-absent 'exited status=139'

# --- run 09 (#2940): the enforce leg — the clock's writes land under --------
# mode=enforce, not only under the audit default. A run-scoped share
# (`--cvc-file`, the go-agentd posture-leg pattern: a later --cvc-file in a
# run's own flags overrides the armed share for that boot only) carries a
# GRANTS.TXT of `#v1 mode=enforce` and NO user rows, so the compiled base
# rows decide — under #2939's table GOCLOCK.ELF's row carries `file`, so the
# arm's crash-safe /host/GOCLOCK.ALARM write and the save_ask's staged
# /host/APPSTATE.<win> write both land. A row that still lacked `file`
# would fail BY NAME — `refused:file_denied name=GOCLOCK.ELF word=file`
# plus the app's own `goclock: alarm save failed rc=` — never quietly; the
# asserts pin that refusal's absence AND the audit receipt's absence (the
# enforce posture), while the python hook proves the share's GRANTS.TXT
# really carried mode=enforce.
#
# The seat execs from the monitor on a wm=none copy (no autostart) so a
# prior iteration's SESSION.TABS cannot pre-restore a second clock before
# the leading `vf rm`s; the boot script cleans the share first, which is
# what makes the leg vgate_repeat-safe.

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
# The arm's durable write landed: under enforce a missing `file` word
# would refuse it BY NAME, so `alarm saved` can only print because the
# row carried file and the write went through.
vgate_assert 09 serial-contains 'goclock: alarm saved'
# The unsolicited save_state push: the app staged /host/APPSTATE.<win>
# itself (same `file` word, same receipt surface).
vgate_assert 09 serial-contains 'goclock: state posted'
# The snapshot chord's exchange, seat side: ask -> the app's staged
# blob -> stored -> bundle.
vgate_assert 09 serial-contains 'gotabwm: state ask id='
vgate_assert 09 serial-contains 'gotabwm: state save id='
vgate_assert 09 serial-contains 'gotabwm: snapshot saved '
vgate_assert 09 serial-contains 'rx-goclock-enf'
# The enforce legs' named failures, absent by name — a write refused
# under enforce names its binary and its word, never silently.
vgate_assert 09 serial-absent 'refused:file_denied name=GOCLOCK.ELF'
vgate_assert 09 serial-absent 'refused:file_denied name=GOTABWM.ELF'
vgate_assert 09 serial-absent 'refused:'
# Posture: nothing audit-receipted — audit only receipts denied calls,
# so this line also proves the boot really ran under enforce's shape.
vgate_assert 09 serial-absent 'verdict=audit:'
vgate_assert 09 serial-absent 'goclock: alarm save failed'
vgate_assert 09 serial-absent 'goclock: deadline full'
vgate_assert 09 serial-absent '[EXC] parking:'
vgate_assert 09 serial-absent 'exited status=139'

# The share evidence (this run's share is enf-share, not the armed one —
# share-* asserts read the armed share, so the check is python): the
# GRANTS.TXT the boot read really was `#v1 mode=enforce` with no user
# rows, GOCLOCK.ALARM carries the armed row, and SESSION.TABS's AS
# trailer carries the app's blob — proof the APPSTATE.<win> staging
# write happened (the envelope's bytes ride no other channel).
vgate_assert 09 python-archive tools/gate/spec-support/go-clock.pyar assert-09-python-01

# --- run 10 (M178c #3146): the named-zone row — World row + seat face -------
# A run-scoped share (`--cvc-file`, the run-09 pattern) carries SETTINGS.TXT
# with `timezone=Europe/Berlin`, so the seat reads the row at boot — before
# its first chromeTick — and GOCLOCK's own settings.Load picks it up at
# exec. Two independent witnesses make the leg: the serial zone markers
# (`goclock: zones local=Europe/Berlin`, `goclock: zone 0 Europe/Berlin`)
# plus row 0's pixels glyph-decoded against python's zoneinfo at the
# painted epoch (the run-01 probe, scoped to the named row — its string is
# 33-34 chars: `YYYY-MM-DD HH:MM:SS CEST UTC+02:00`), and the seat clock's
# `gotabwm: clock HH:MM:SS` checked against the Berlin faces the host's own
# epoch window allows. The check is DST-boundary correct by construction —
# it computes the rule's answer, it does not pin CEST.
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

# The seat clock's local face: the one-shot `gotabwm: clock HH:MM:SS` marker
# is the kernel epoch under the row. The host computes every Berlin face
# the epoch window could show (the marker prints seconds after boot; the
# window brackets boot with the go-sh legs' 60 s slack) and requires the
# marker to be one of them — a face that read UTC would be two hours off.
vgate_assert 10 python-archive tools/gate/spec-support/go-clock.pyar assert-10-python-01

# The named world row, as pixels: row 0 is the settings row — decode its
# glyph cells at scanout y=83 (canvas y=61 plus the content viewport's
# 22 px origin) and require the exact clockfmt string python computes for
# the painted epoch (or a second either side of it, the run-01 lag window).
vgate_assert 10 snapshot-archive 'snap-10-*.raw' tools/gate/spec-support/go-clock.pyar assert-10-snapshot-01

# --- run 11 (M187d #3185): the .ics import verb + reopen ---------------------
# The headless half of opens=text/calendar: `exec GOCLOCK.ELF import
# <path>` merges a VCALENDAR into the persisted calendar store and exits
# before a window exists — the markers ARE the face. MEET.ICS is staged
# at setup across the bound: UTC, daily, all-day and weekly events land;
# two further events deliberately overlap in time and both land because
# their event content differs; non-cancelling STATUS and ATTACH ride in as
# descriptive metadata, while RECURRENCE-ID, EXRULE and STATUS:CANCELLED
# name refusals rather than being silently dropped. A second exec opens
# the app windowed: the `alarm restored` markers prove the merged rows
# survived reopen — the file is the always-current half, so a fresh
# process reads exactly what the verb wrote. The boot script cleans
# GOCLOCK.ALARM + SESSION.TABS first, which is what makes the leg
# vgate_repeat-safe.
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
# The verb's verdicts, in file order: the honoured rows land (including
# both overlapping distinct events) and the semantic shapes name refusals.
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
# The reopened app restored both imported rows from the share file —
# the "survives reopen" half of the card's leg.
vgate_assert 11 serial-contains 'goclock: alarm restored 14:30 once'
vgate_assert 11 serial-exact 'goclock: alarm restored 09:00 daily' 2
vgate_assert 11 serial-contains 'goclock: alarm restored --:-- all-day'
vgate_assert 11 serial-contains 'goclock: alarm restored 10:00 weekly'
vgate_assert 11 serial-contains 'goclock: alarm restored 09:00 once'
# Byte-level on the share: the VCALENDAR store carries the imported
# events, their recurrence rules, and their SUMMARYs.
vgate_assert 11 share-contains 'GOCLOCK.ALARM' 'BEGIN:VCALENDAR'
vgate_assert 11 share-contains 'GOCLOCK.ALARM' 'SUMMARY:Quarterly sync'
vgate_assert 11 share-contains 'GOCLOCK.ALARM' 'SUMMARY:All-day thing'
vgate_assert 11 share-contains 'GOCLOCK.ALARM' 'RRULE:FREQ=WEEKLY'
# No imported deadline fires inside the leg — both instants are 2027.
vgate_assert 11 serial-absent 'goclock: fired alarm'
vgate_assert 11 serial-absent 'goclock: alarm file bad'
vgate_assert 11 serial-absent '[EXC] parking:'
vgate_assert 11 serial-absent 'exited status=139'

# --- run 12 (M193b #3254): edit in place -> export verb --------------------
# The monitor's own share write stages a gocal3 row with a summary aboard
# (at=1813136400 is the 09:00 UTC instant, matching the typed 0900 field)
# so the store begins with the shape an M187d import would have left —
# the summary is what the export must carry back out. The app execs,
# restores the row, and the chords drive the Alarm tab: 'e' opens the
# edit on the picked row (the entry preloads 0900), four backspaces and
# a re-typed 0700 commit it in place (`alarm edited 07:00 daily` —
# mode, flags and summary are the row's own), 'q' quits, and the
# headless `export` verb publishes the persisted list as a VCALENDAR to
# /host/EDITOUT.ICS through WriteFileSafe (`export done n=1 bound=8`
# names the MaxAlarms ≤ ical.MaxEvents bound). The emitted file is
# checked byte-level: the VEVENT carries DTSTART for the re-anchored
# 07:00 floating local time, the SUMMARY, and RRULE:FREQ=DAILY — nothing else.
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
# The staged gocal3 record (summary aboard) restored into the app...
vgate_assert 12 serial-contains 'goclock: alarm restored 09:00 daily'
vgate_assert 12 serial-contains 'goclock: tab alarm'
# ...its HHMM was edited in place — the row's mode, flags and summary
# are its own — and the mutation republished the record.
vgate_assert 12 serial-contains 'goclock: alarm edited 07:00 daily'
vgate_assert 12 serial-contains 'goclock: alarm saved'
vgate_assert 12 serial-contains 'goclock: close'
vgate_assert 12 serial-contains 'goclock OK'
# The export verb wrote the whole list through WriteFileSafe, naming
# the reader's bound the list always fits.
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

# Byte-level on the export: the whole document is exactly the reader's
# accepted field set — DTSTART for the re-anchored 07:00 floating local time,
# the carried SUMMARY, RRULE:FREQ=DAILY — and no property the parser
# would skip or refuse.
vgate_assert 12 python-archive tools/gate/spec-support/go-clock.pyar assert-12-python-01

# --- run 13 (M193b #3254): the export re-parses -> restore -> the alarm fires -
# A fresh boot re-imports the app's OWN export: the `import HH:MM mode
# summary` verdict is the independent-reader proof that the emitted file
# round-trips — the 07:00 daily instant, the RRULE and the SUMMARY all
# land. Then the run-06 idiom stages an overdue gocal3 record (at=1 —
# the leg's own row with its instant already past) and the reopened app
# restores it and fires once, marked late: the persisted row re-armed
# and fired, closing the card's chain.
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
# The emitted file re-parsed through the independent reader — the
# verdict names the round-tripped instant, mode and summary.
vgate_assert 13 serial-contains 'goclock: import 07:00 daily Reveille'
vgate_assert 13 serial-contains 'goclock: import done added=1 refused=0'
vgate_assert 13 serial-contains 'goclock: alarm saved'
# The staged overdue record restored and fired once, marked late —
# restore -> the alarm fires.
vgate_assert 13 serial-contains 'write: ok (persisted '
vgate_assert 13 serial-contains 'goclock: alarm restored 07:00 daily'
vgate_assert 13 serial-exact 'goclock: fired alarm0 late' 1
vgate_assert 13 serial-absent 'goclock: import refused'
vgate_assert 13 serial-absent 'goclock: alarm file bad'
vgate_assert 13 serial-absent 'goclock: deadline full'
vgate_assert 13 serial-absent 'exited status=139'

# --- run 14 (M193d #3256): the comms-chain clock leg ---------------------
# Runs 12/13 split the round trip across two boots; the acceptance leg
# compresses edit -> export -> re-parse into one. The monitor stages the
# pre-edit gocal3 row (0900 Reveille), the windowed app edits its HHMM to
# 0700 in place and quits, then a serial-detached GOSH runs the last two
# hops through `source /host/GOCHAIN.SH` — GOSH's foreground exec waits
# on each child, so `export` fully publishes EDITOUT.ICS and the store is
# cleared (`echo gocal3 0 >`, the same WriteFileSafe-adjacent seam) BEFORE
# `import` re-parses the app's own export into an empty list: 'import
# 07:00 daily Reveille' + 'added=1 refused=0' is the independent-reader
# verdict — ordering a same-burst console script could never guarantee.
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
# The staged row restored, edited in place, and republished.
vgate_assert 14 serial-contains 'goclock: alarm restored 09:00 daily'
vgate_assert 14 serial-contains 'goclock: alarm edited 07:00 daily'
vgate_assert 14 serial-contains 'goclock: alarm saved'
vgate_assert 14 serial-contains 'goclock OK'
# The export verb wrote the list out through WriteFileSafe inside the
# GOSH-sequenced tail.
vgate_assert 14 serial-contains 'exec: loaded GOSH.ELF'
vgate_assert 14 serial-contains 'goclock: export done n=1 bound=32'
vgate_assert 14 share-contains 'EDITOUT.ICS' 'BEGIN:VCALENDAR'
vgate_assert 14 share-contains 'EDITOUT.ICS' 'SUMMARY:Reveille'
vgate_assert 14 share-contains 'EDITOUT.ICS' 'RRULE:FREQ=DAILY'
# The same boot's import re-parsed the app's own export into a fresh
# list — the round trip closing inside the leg.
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

# Byte-level on the emitted file — the same reader's-field-set proof
# run 12 carries: DTSTART for the re-anchored 07:00 floating local time, the
# carried SUMMARY, RRULE:FREQ=DAILY, nothing else.
vgate_assert 14 python-archive tools/gate/spec-support/go-clock.pyar assert-14-python-01

# --- run 15 (#3782): alarm labels — prompt-set, toast-carried --------------
# The monitor stages a two-row gocal3 record with both instants already
# past (at=1): the daily 06:45 labelled Wakesup, the once 23:59 labelled
# Old — single-token labels only, because the monitor's `write` path
# cannot carry the record's backslash escapes (observed 15-01: `\_` and
# `\s` arrive stripped). The exec'd app restores both rows and each
# overdue deadline fires once, marked late: every toast names its row's
# label ('notify id=<n> alarm0 Wakesup done' / 'alarm1 Old done') — the
# seat's queue line IS the fire-with-label evidence. The chords then
# reach the Alarm tab and 'l' opens the appkit prompt on the picked row
# (alarm1, the last-restored row, switched off by its own late fire),
# preloaded with 'Old'; three backspaces clear it and the typed
# 'Med pack' + Return commits the rename — 'goclock: alarm label 23:59
# Med pack' — republishing the record whose escaped `Med\spack` token
# proves the label rode the write (the space survives through the APP's
# own encoder, which is the direction this card adds).
#
# Iteration safety is the leg's hard half: a non-empty blob in the seat's
# session table can be re-published by ANY later `session write` — the
# watchdog's periodic state asks included — AFTER the tail's SESSION.TABS
# rm (observed twice: a two-row labelled blob surfacing inside the next
# iteration's run-04 snapshot, and its late-fire toasts stealing the
# pointer click in run-02's chain). rm'ing earlier or later only narrows
# the race. Deleting both rows first makes the residue harmless instead:
# the app's last posted blob is the empty answer — 'no state' — so a
# resurrected row restores nothing. 'q' then quits, and the settle +
# rm cover the file side the same way the other legs do.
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
# Both staged rows restored — the daily and the once.
vgate_assert 15 serial-contains 'goclock: alarm restored 06:45 daily'
vgate_assert 15 serial-contains 'goclock: alarm restored 23:59 once'
# Each overdue deadline fired exactly once, marked late.
vgate_assert 15 serial-exact 'goclock: fired alarm0 late' 1
vgate_assert 15 serial-exact 'goclock: fired alarm1 late' 1
# Both fired toasts carry their row's label.
vgate_assert 15 serial-contains 'alarm0 Wakesup done'
vgate_assert 15 serial-contains 'alarm1 Old done'
# 'l' opened the prompt preloaded with the row's label; the backspaced
# + retyped answer committed as the rename.
vgate_assert 15 serial-contains 'goclock: alarm label 23:59 Med pack'
# The commit republished through both carriers — the record's escaped
# token (Med\spack) is byte-pinned by the host test, since the leg's own
# teardown (below) empties the store before the share assert could read it.
vgate_assert 15 serial-contains 'goclock: alarm saved'
vgate_assert 15 serial-contains 'goclock: state posted'
# The teardown: both rows deleted — 'x' on the picked row (the renamed
# 23:59), then the 06:45 — so the app's last posted blob is the empty
# 'no state' answer and nothing can leak into the next iteration.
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


# --- run 16 (M227c #4120): TZID weekly recurrence --------------------------
# Import a TZID-anchored weekly event with EXDATEs (one UTC alias of the
# second zoned exception), observe civil occurrences across the US
# spring-forward boundary, prove the reordered exception set reimports as a
# duplicate, refuse METHOD/CALSCALE/VERSION wrapper semantics by name, prove
# nonexistent spring-gap wall times use RFC 5545's pre-transition offset
# without aliasing real EXDATE instants, refuse unsupported VALUE domains,
# bare DATE/second-60 stamps, and malformed structure by name, edit in the
# UI, export, clear, re-import, and byte-compare a second export.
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
