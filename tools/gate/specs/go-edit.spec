# go-edit.spec -- class-B gate for the Go editor under TABWM: open/edit/save/close plus lease, undo, selection/clipboard, replace, bracket-match and format-on-save legs.
# The save proof is host-side: final assertions read the share bytes back, so a success marker without written bytes cannot pass.
# Lease negatives are exact: a foreign live record blocks open and Ctrl-S without writing; a foreign stale record is taken over and becomes GOEDIT's own after save.
# Clipboard legs need CAP_CLIPBOARD, hence `exec -u0`; plain exec is the deliberate -EACCES refusal, and the kernel `clip` buffer is evidence the app cannot fake.
# Runs are sequenced on app markers and script-only rx markers; a program that never ran cannot satisfy the close chain.

vgate_name go-edit "issue #1306 M58b: a Go editor opens, edits and saves a share file in Zig TABWM on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt --shared tabwm-init

vgate_file script2.txt --shared goedit-seed

# The close is driven from the harness after the app's own `goedit: saved ` (the stage gate), so
# the bytes are on the share before the window closes.
vgate_file script3.txt <<'EOF'
dui close 2
echo rx-goedit-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/go-edit.pyar setup-01

vgate_run 01 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --input-chords 'X,Y,Z,ctrl-s' \
    --input-chords-after 'goedit: present' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'goedit: saved ' \
    --script-expect 'rx-goedit-ok' --timeout 240

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'tabwm: starting TABWM.BIN'
vgate_assert 01 serial-contains 'tabwm: registered'
vgate_assert 01 serial-contains 'tabwm: sidebar-rendered'
vgate_assert 01 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 01 serial-contains 'goedit: open id='
vgate_assert 01 serial-contains 'goedit: declare accepted'

vgate_assert 01 serial-contains 'goedit: read /host/EDIT/SEED.TXT n=10'

vgate_assert 01 serial-contains 'goedit: present'

vgate_assert 01 serial-contains 'goedit: dirty'

vgate_assert 01 serial-contains 'goedit: saved /host/EDIT/SEED.TXT n=13'

vgate_assert 01 serial-contains 'goedit: lease acquired pid='
vgate_assert 01 serial-contains 'goedit: lease released'
vgate_assert 01 serial-contains 'goedit: close'
vgate_assert 01 serial-contains 'goedit OK'
vgate_assert 01 serial-contains 'rx-goedit-ok'

vgate_assert 01 python-archive tools/gate/spec-support/go-edit.pyar assert-01-python-01
vgate_assert 01 share-equals 'EDIT/SEED.TXT~' 'ordinary backup'

# --- run 02: the second writer is refused ---
# The open-time acquire refuses (`lease held rc=-11`), the typed Ctrl-S refuses with the
# save-error line carrying -11, and the host assert proves the typed bytes never reached the
# share — the silent-loss shape the lease exists to make visible.
# The fixture verb stamps a foreign LIVE record (ts=9999999999: no boot outlives it, so the run
# has no timing edge) on /host/EDIT/LEASE.TXT before the editor's own acquire.
vgate_file script2-02.txt <<'EOF'
exec GOEDIT.ELF /host/EDIT/LEASE.TXT --lease-fixture=live
EOF

vgate_file script3-02.txt <<'EOF'
dui close 2
echo rx-goedit-lease-ok
EOF

vgate_run 02 -- \
    --screen '$RUN_DIR/screen-02' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2-02.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --input-chords 'A,B,ctrl-s' \
    --input-chords-after 'goedit: present' \
    --script3 '$RUN_DIR/script3-02.txt' \
    --script3-after 'goedit: draft protection unavailable' \
    --script-expect 'rx-goedit-lease-ok' --timeout 240

vgate_assert 02 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 02 serial-contains 'goedit: lease fixture live'

vgate_assert 02 serial-contains 'goedit: read /host/EDIT/LEASE.TXT n=11'
vgate_assert 02 serial-contains 'goedit: lease held rc=-11'

vgate_assert 02 serial-contains 'goedit: dirty'
vgate_assert 02 serial-contains 'goedit: save error /host/EDIT/LEASE.TXT -11'
vgate_assert 02 serial-contains 'goedit: draft protection unavailable'
# The refused save must NOT have produced a save marker anywhere.
vgate_assert 02 serial-absent 'goedit: saved '
vgate_assert 02 serial-contains 'goedit: close'
vgate_assert 02 serial-contains 'rx-goedit-lease-ok'

vgate_assert 02 python-archive tools/gate/spec-support/go-edit.pyar assert-02-python-01

# --- run 03: a stale lease is taken over ---
# The open-time acquire takes the lease over (`lease acquired`), the save lands, and the record
# reads back as GOEDIT's own: pid=<n> present, the foreign token gone — proof the takeover
# rewrote it, not merely ignored it.
vgate_file script2-03.txt <<'EOF'
exec GOEDIT.ELF /host/EDIT/LEASE.TXT --lease-fixture=stale
EOF

vgate_run 03 -- \
    --screen '$RUN_DIR/screen-03' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2-03.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --input-chords 'X,Y,Z,ctrl-s' \
    --input-chords-after 'goedit: present' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'goedit: saved ' \
    --script-expect 'rx-goedit-ok' --timeout 240

vgate_assert 03 serial-contains 'goedit: lease fixture stale'

vgate_assert 03 serial-contains 'goedit: read /host/EDIT/LEASE.TXT n=11'
vgate_assert 03 serial-contains 'goedit: lease acquired pid='
vgate_assert 03 serial-contains 'goedit: saved /host/EDIT/LEASE.TXT n=14'

vgate_assert 03 serial-contains 'goedit: lease released'
vgate_assert 03 serial-absent 'goedit: lease released rc='
vgate_assert 03 serial-contains 'rx-goedit-ok'

vgate_assert 03 python-archive tools/gate/spec-support/go-edit.pyar assert-03-python-01

vgate_setup_python_archive tools/gate/spec-support/go-edit.pyar setup-02

vgate_file script2-heap.txt <<'EOF'
exec GOEDIT.ELF /host/EDIT/HEAP.TXT -heap
EOF
vgate_file script3-heap.txt <<'EOF'
exec HEAP.ELF -p GOEDIT.ELF --polls 120 --samples 5
EOF

vgate_run 04 -- \
    --screen '$RUN_DIR/screen-heap' --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2-heap.txt' --script2-after 'tabwm: sidebar-rendered' \
    --script3 '$RUN_DIR/script3-heap.txt' --script3-after 'goedit: present' \
    --input-chords 'A,ctrl-s,B,ctrl-s,C,ctrl-s,D,ctrl-s,E,ctrl-s' \
    --input-chords-after 'heap: sample app=GOEDIT.ELF' \
    --script-expect 'heap: done app=GOEDIT.ELF' --timeout 180

vgate_assert 04 serial-contains 'heap: memstats ok'
vgate_assert 04 serial-contains 'heap: sample app=GOEDIT.ELF'
vgate_assert 04 serial-contains 'heap: done app=GOEDIT.ELF'
vgate_assert 04 serial-count 'goedit: saved /host/EDIT/HEAP.TXT' 5
vgate_assert 04 serial-absent 'heap: leak suspected'
vgate_assert 04 serial-absent 'heap: publisher error'
vgate_assert 04 serial-absent 'fatal error:'
vgate_assert 04 share-contains 'EDIT/HEAP.TXT' 'ABCDE'
vgate_assert 04 share-contains 'HEAP/GOEDIT.ELF.TXT' 'H1 '

vgate_assert 04 python-archive tools/gate/spec-support/go-edit.pyar assert-04-python-01

# --- run 05: bounded undo/redo + the status line ---
vgate_file script2-05.txt <<'EOF'
exec GOEDIT.ELF /host/EDIT/UNDO.TXT
EOF

vgate_file script3-05.txt <<'EOF'
dui close 2
echo rx-goedit-undo-ok
EOF

vgate_run 05 -- \
    --screen '$RUN_DIR/screen-05' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2-05.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --input-chords 'ctrl-z,X,return,Y,backspace,ctrl-z,ctrl-z,ctrl-z,ctrl-shift-z,ctrl-s' \
    --input-chords-after 'goedit: present' \
    --script3 '$RUN_DIR/script3-05.txt' \
    --script3-after 'goedit: saved ' \
    --script-expect 'rx-goedit-undo-ok' --timeout 240

vgate_assert 05 serial-contains 'goedit: read /host/EDIT/UNDO.TXT n=3'

vgate_assert 05 serial-contains 'goedit: undo none'
vgate_assert 05 serial-count 'goedit: undo n=' 3
vgate_assert 05 serial-contains 'goedit: redo n='

vgate_assert 05 serial-contains 'goedit: status line=2/2 col=1'
vgate_assert 05 serial-contains 'goedit: status line=2/2 col=2 *'
vgate_assert 05 serial-contains 'goedit: status line=3/3 col=1 *'

vgate_assert 05 serial-contains 'goedit: saved /host/EDIT/UNDO.TXT n=5'
vgate_assert 05 serial-contains 'rx-goedit-undo-ok'

vgate_assert 05 python-archive tools/gate/spec-support/go-edit.pyar assert-05-python-01

# --- run 06: selection + the shared clipboard (CAP_CLIPBOARD) ---
vgate_file script2-06.txt <<'EOF'
clip gateext
exec -u0 GOEDIT.ELF /host/EDIT/CLIP.TXT
EOF

vgate_file script3-06.txt <<'EOF'
clip
dui close 2
echo rx-goedit-clip-ok
EOF

vgate_run 06 -- \
    --screen '$RUN_DIR/screen-06' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2-06.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --input-chords 'ctrl-v,ctrl-z,ctrl-a,ctrl-c,home,ctrl-shift-m,right,right,right,ctrl-x,ctrl-v,ctrl-s' \
    --input-chords-after 'goedit: present' \
    --script3 '$RUN_DIR/script3-06.txt' \
    --script3-after 'goedit: saved ' \
    --script-expect 'rx-goedit-clip-ok' --timeout 240

vgate_assert 06 serial-contains 'goedit: read /host/EDIT/CLIP.TXT n=8'

vgate_assert 06 serial-contains 'clip: stored 7 bytes'
vgate_assert 06 serial-contains 'goedit: paste n=7'

vgate_assert 06 serial-contains 'goedit: undo n=0 cur=8'
vgate_assert 06 serial-contains 'goedit: copy n=8'
vgate_assert 06 serial-contains 'goedit: mark set'
vgate_assert 06 serial-contains 'goedit: cut n=3'
vgate_assert 06 serial-contains 'goedit: paste n=3'

vgate_assert 06 serial-contains 'goedit: status line=1/1 col=9 sel=8 *'
vgate_assert 06 serial-contains 'goedit: status line=1/1 col=4 sel=3 *'
vgate_assert 06 serial-contains 'goedit: saved /host/EDIT/CLIP.TXT n=8'

vgate_assert 06 python-archive tools/gate/spec-support/go-edit.pyar assert-06-python-01
vgate_assert 06 serial-contains 'rx-goedit-clip-ok'

vgate_assert 06 python-archive tools/gate/spec-support/go-edit.pyar assert-06-python-02

# --- run 07: the -F4 refusal leg ---
# A plain `exec` GOEDIT has no CAP_CLIPBOARD: slots 38/39 answer -EACCES and the markers carry
# rc=-7 — the policy boundary is the receipt, and the cut must NOT have removed the bytes
# (serial-absent n=, file untouched: the run closes a clean buffer, no save marker anywhere).
vgate_file script2-07.txt <<'EOF'
clip sentinel
exec GOEDIT.ELF /host/EDIT/CLIP.TXT
EOF

vgate_file script3-07.txt <<'EOF'
dui close 2
echo rx-goedit-refuse-ok
EOF

# The expect is the app's own `goedit: close`, not the script's echo: the WM's close dispatch to
# a running app is asynchronous (observed ~1 s of serial between `dui close: closed=2` and the
# marker on healthy legs), so an expect on rx-goedit-refuse-ok tears the VM down ~1.5 s after
# the echo and the close marker can lose that race — the leg then fails on an assert the code
# satisfied.
vgate_run 07 -- \
    --screen '$RUN_DIR/screen-07' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2-07.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --input-chords 'ctrl-a,ctrl-x,ctrl-v' \
    --input-chords-after 'goedit: present' \
    --script3 '$RUN_DIR/script3-07.txt' \
    --script3-after 'goedit: paste rc=' \
    --script-expect 'goedit: close' --timeout 240

vgate_assert 07 serial-contains 'clip: stored 8 bytes'
vgate_assert 07 serial-contains 'goedit: cut rc=-7'
vgate_assert 07 serial-contains 'goedit: paste rc=-7'

vgate_assert 07 serial-absent 'goedit: cut n='
vgate_assert 07 serial-absent 'goedit: paste n='
vgate_assert 07 serial-absent 'goedit: saved '
vgate_assert 07 serial-contains 'goedit: close'
vgate_assert 07 serial-contains 'rx-goedit-refuse-ok'

# --- run 08: replace-current and replace-all ---
vgate_file script2-08.txt <<'EOF'
exec GOEDIT.ELF /host/EDIT/REPL.TXT
EOF

vgate_file script3-08.txt <<'EOF'
dui close 2
echo rx-goedit-repl-ok
EOF

vgate_run 08 -- \
    --screen '$RUN_DIR/screen-08' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2-08.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --input-chords 'ctrl-r,o,n,e,tab,X,return,ctrl-f,o,n,e,return,ctrl-r,o,n,e,tab,X,ctrl-a,ctrl-s' \
    --input-chords-after 'goedit: present' \
    --script3 '$RUN_DIR/script3-08.txt' \
    --script3-after 'goedit: saved ' \
    --script-expect 'rx-goedit-repl-ok' --timeout 240

vgate_assert 08 serial-contains 'goedit: read /host/EDIT/REPL.TXT n=20'
vgate_assert 08 serial-contains "goedit: replace 'one' -> 'X' hit=1/3"

vgate_assert 08 serial-contains "goedit: find 'one' hit=1/2"
vgate_assert 08 serial-contains "goedit: replace-all 'one' -> 'X' n=2"
vgate_assert 08 serial-contains 'goedit: saved /host/EDIT/REPL.TXT n=14'
vgate_assert 08 serial-contains 'rx-goedit-repl-ok'

vgate_assert 08 python-archive tools/gate/spec-support/go-edit.pyar assert-08-python-01

vgate_setup_python_archive tools/gate/spec-support/go-edit.pyar setup-03

vgate_file script2-09.txt <<'EOF'
exec GOEDIT.ELF /host/EDIT/PICK.TXT
EOF

vgate_file script3-09.txt <<'EOF'
dui close 2
echo rx-goedit-pick-ok
EOF

vgate_run 09 -- \
    --screen '$RUN_DIR/screen-09' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2-09.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --input-chords 'ctrl-o,P,I,C,K,2,.,T,X,T,return,ctrl-shift-s,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,P,I,C,K,S,A,V,E,.,T,X,T,return,ctrl-shift-o,P,I,C,K,.,T,X,T,return,ctrl-shift-pageup,X,ctrl-w,return' \
    --input-chords-after 'goedit: present' \
    --script3 '$RUN_DIR/script3-09.txt' \
    --script3-after 'goedit: dirty' \
    --script-expect 'rx-goedit-pick-ok' --timeout 240

vgate_assert 09 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 09 serial-contains 'goedit: read /host/EDIT/PICK.TXT n=9'
vgate_assert 09 serial-contains 'goedit: present'
vgate_assert 09 serial-contains 'goedit: pick open /host/EDIT/PICK2.TXT'
vgate_assert 09 serial-contains 'goedit: read /host/EDIT/PICK2.TXT n=9'
vgate_assert 09 serial-contains 'goedit: pick save /host/EDIT/PICKSAVE.TXT'
vgate_assert 09 serial-contains 'goedit: saved /host/EDIT/PICKSAVE.TXT n=9'
vgate_assert 09 serial-contains 'goedit: pick open /host/EDIT/PICK.TXT'
vgate_assert 09 serial-contains 'goedit: buffer switch i=2/2 path=/host/EDIT/PICK.TXT'
vgate_assert 09 serial-contains 'goedit: buffer switch i=1/2'
vgate_assert 09 serial-contains 'goedit: dirty'
vgate_assert 09 serial-contains 'rx-goedit-pick-ok'
vgate_assert 09 serial-absent 'goedit: pick cancel'

vgate_assert 09 python-archive tools/gate/spec-support/go-edit.pyar assert-09-python-01
vgate_assert 09 share-equals 'EDIT/PICKSAVE.TXT~' 'picker backup'
vgate_assert 09 share-equals EDIT/PICK2.TXT $'pick-two\n'

# Republish both documents from a fresh GOEDIT. Appending distinct bytes
# proves what the guest read, not just the lengths in its open receipts.
vgate_run reopen -- \
    --screen '$RUN_DIR/screen-reopen' --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2.txt' --script2-after 'tabwm: sidebar-rendered' \
    --input-chords 'A,ctrl-s,ctrl-o,P,I,C,K,S,A,V,E,.,T,X,T,return,B,ctrl-s' \
    --input-chords-after 'goedit: present' \
    --script3 '$RUN_DIR/script3.txt' --script3-after 'goedit: saved /host/EDIT/PICKSAVE.TXT n=10' \
    --script-expect 'rx-goedit-ok' --timeout 240
vgate_assert reopen serial-contains 'goedit: read /host/EDIT/SEED.TXT n=13'
vgate_assert reopen serial-contains 'goedit: read /host/EDIT/PICKSAVE.TXT n=9'
vgate_assert reopen serial-absent 'goedit: save error '
vgate_assert reopen share-equals EDIT/SEED.TXT $'seed-line\nXYZA'
vgate_assert reopen share-equals EDIT/PICKSAVE.TXT $'pick-two\nB'
vgate_assert reopen share-equals 'EDIT/SEED.TXT~' 'ordinary backup'
vgate_assert reopen share-equals 'EDIT/PICKSAVE.TXT~' 'picker backup'

# --- run 10: the empty buffer's shared empty state ---
vgate_setup_python_archive tools/gate/spec-support/go-edit.pyar setup-04

# The leg boots with NO seat: under the registered tabwm seat the kernel skips blitting migrated
# (surface-backed) windows and only a surface-composing seat (gotabwm) carries them to the
# scanout — the app's document area would composite black and the pixel assert could never pass.
vgate_file script-10.txt <<'EOS'
exec GOEDIT.ELF /host/EDIT/FRESH.TXT
EOS

vgate_file script3-10.txt <<'EOS'
echo rx-goedit-empty-ok
EOS

vgate_run 10 -- \
    --screen '$RUN_DIR/screen-10' \
    --via-virtio \
    --snapshot-out '$RUN_DIR/snap-10' \
    --script '$RUN_DIR/script-10.txt' \
    --snapshot-after 'rx-goedit-empty-ok' \
    --script3 '$RUN_DIR/script3-10.txt' \
    --script3-after 'goedit: empty /host/EDIT/FRESH.TXT' \
    --script3-delay 5 \
    --script-expect 'rx-goedit-empty-ok' --timeout 240

vgate_assert 10 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 10 serial-contains 'goedit: read /host/EDIT/FRESH.TXT n=0 rc='
vgate_assert 10 serial-contains 'goedit: empty /host/EDIT/FRESH.TXT'

vgate_assert 10 serial-contains 'goedit: empty art qoi 160x120'
vgate_assert 10 serial-contains 'goedit: present'
vgate_assert 10 serial-contains 'rx-goedit-empty-ok'
vgate_assert 10 serial-absent 'goedit: saved '
# a missing file is the create path — the banner must NOT raise here.
vgate_assert 10 serial-absent 'goedit: banner '

# The guest's own composite, streamed raw: --snapshot-after rides the kind-4 channel, so the
# probe reads the real 1280x720 BGRX scanout — no host screen-capture permission in the path.
vgate_assert 10 snapshot-archive 'snap-10-*.raw' tools/gate/spec-support/go-edit.pyar assert-10-snapshot-01

# --- run 11: the shared error banner ---
# No snapshot leg: under the shim-composited seat the app surface never reaches the framebuffer
# the --screen capture reads (run 10's plate assert has the same gap on this path) — the strip's
# paint is proven by the appkit widget's own coverage and go-fileman's pixel leg; here the raise
# marker is post-paint and the copy arm is verified through the kernel buffer.
# A refused directory open leaves no save target. Run 02 covers live leases.
# Copy the error, type into the untitled buffer, try Ctrl-S and dismiss the
# second banner. No lease or write should reach the directory.

vgate_file script2-11.txt <<'EOS'
exec -u0 GOEDIT.ELF /host/EDIT
EOS

vgate_file script3-11.txt <<'EOS'
clip
dui close 2
echo rx-goedit-banner-ok
EOS

vgate_run 11 -- \
    --screen '$RUN_DIR/screen-11' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2-11.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --input-chords 'c,X,ctrl-s,escape' \
    --input-chords-after 'goedit: banner open /host/EDIT' \
    --script3 '$RUN_DIR/script3-11.txt' \
    --script3-after 'goedit: banner act dismiss' \
    --script-expect 'rx-goedit-banner-ok' --timeout 240

vgate_assert 11 serial-contains 'exec: loaded GOEDIT.ELF'

vgate_assert 11 serial-contains 'goedit: read /host/EDIT n=0 rc=-1'

vgate_assert 11 serial-absent 'goedit: lease acquired'
vgate_assert 11 serial-absent 'goedit: lease held'

vgate_assert 11 serial-contains 'goedit: banner open /host/EDIT failed rc=-1'

vgate_assert 11 serial-contains 'goedit: banner act copy'
vgate_assert 11 serial-contains 'goedit: dirty'
vgate_assert 11 serial-contains 'goedit: banner No file open. Use Save As.'
vgate_assert 11 serial-contains 'goedit: banner act dismiss'
vgate_assert 11 serial-contains 'rx-goedit-banner-ok'
vgate_assert 11 serial-absent 'goedit: saved '

vgate_assert 11 python-archive tools/gate/spec-support/go-edit.pyar assert-11-python-01

# --- run 12: the '?' chord-hint overlay ---
# The markers are the serial-readable copy of the plate: n= is the row count (3 GOEDIT app rows
# + the seat's globals — the kernel terminal rows do not apply to a canvas window), and each
# `hints row` line is one registry row verbatim, so the content pin is the table, not a
# screenshot.
vgate_file script2-12.txt --shared goedit-seed

vgate_file script3-12.txt <<'EOFX'
dui close 2
echo rx-goedit-hints-ok
EOFX

vgate_run 12 -- \
    --screen '$RUN_DIR/screen-12' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2-12.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --input-chords '?,escape' \
    --input-chords-after 'goedit: present' \
    --script3 '$RUN_DIR/script3-12.txt' \
    --script3-after 'goedit: hints close' \
    --script-expect 'rx-goedit-hints-ok' --timeout 240

vgate_assert 12 serial-contains 'goedit: present'
# The app's five rows (ctrl+s/z/f/g + 's ctrl+p quick-open — the undo row is 's) + every seat
# row (46 since 's pin/sash/space chords) = 51; NO kernel-terminal rows — this window is not a
# tty front-end, so those chords do not answer here.
vgate_assert 12 serial-contains 'goedit: hints n=51'
vgate_assert 12 serial-contains 'goedit: hints row ctrl+s publish the buffer (save)'
vgate_assert 12 serial-contains 'goedit: hints row ctrl+f '
vgate_assert 12 serial-contains 'goedit: hints row ctrl+g '
vgate_assert 12 serial-contains 'goedit: hints row ctrl+p summon the quick-open palette'
vgate_assert 12 serial-contains 'goedit: hints row ctrl+shift+p summon the command palette'
vgate_assert 12 serial-absent 'goedit: hints row ctrl+shift+c '
vgate_assert 12 serial-contains 'goedit: hints close'
vgate_assert 12 serial-contains 'goedit: close'
vgate_assert 12 serial-contains 'rx-goedit-hints-ok'

# --- run 13: bracket match highlight + jump ---
# The leg boots with NO seat: under the registered tabwm seat the kernel skips blitting migrated
# (surface-backed) windows and only a surface-composing seat (gotabwm) carries them to the
# scanout — the document's pixels would never reach gpu_fb.
vgate_file script-13.txt <<'EOF'
exec GOEDIT.ELF /host/EDIT/BKT.TXT --prof=/host/EDIT/HEAT.FOLDED
EOF

vgate_file script3-13.txt <<'EOF'
echo rx-goedit-match-ok
EOF

vgate_run 13 -- \
    --screen '$RUN_DIR/screen-13' \
    --via-virtio \
    --snapshot-out '$RUN_DIR/snap-13' \
    --script '$RUN_DIR/script-13.txt' \
    --input-chords 'ctrl-shift-o,F,O,L,D,.,G,O,return,ctrl-g,3,return,ctrl-k,ctrl-g,5,return,ctrl-k,ctrl-g,7,return,ctrl-k,end,left,left,left,left,left,left,left,left,left,left,right,right,right,right,right,ctrl-w,home,ctrl-b,ctrl-b,right,ctrl-b,home' \
    --input-chords-after 'goedit: present' \
    --snapshot-after 'rx-goedit-match-ok' \
    --snapshot-after 'goedit: status line=5/15 col=11 fold=1' \
    --script3 '$RUN_DIR/script3-13.txt' \
    --script3-after 'goedit: match none' \
    --script3-delay 5 \
    --script-expect 'rx-goedit-match-ok' --timeout 240

vgate_assert 13 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 13 serial-contains 'goedit: read /host/EDIT/BKT.TXT n=8'
vgate_assert 13 serial-contains 'goedit: present'
vgate_assert 13 serial-contains 'goedit: match jump off=7'
vgate_assert 13 serial-contains 'goedit: status line=1/1 col=8'
vgate_assert 13 serial-contains 'goedit: match jump off=0'
vgate_assert 13 serial-contains 'goedit: match none'

vgate_assert 13 serial-contains 'goedit: pick open /host/EDIT/FOLD.GO'
vgate_assert 13 serial-contains 'goedit: read /host/EDIT/FOLD.GO n=240'
vgate_assert 13 serial-contains 'goedit: buffer switch i=2/2 path=/host/EDIT/FOLD.GO'
vgate_assert 13 serial-contains 'goedit: fold none'
vgate_assert 13 serial-count 'goedit: fold on line=5 hidden=4' 2
vgate_assert 13 serial-contains 'goedit: fold off line=5 reason=goto'
vgate_assert 13 serial-contains 'goedit: status line=5/15 col=10 fold=1'
vgate_assert 13 serial-contains 'goedit: buffer switch i=1/1 path=/host/EDIT/BKT.TXT'

vgate_assert 13 serial-contains 'goedit: heat fns=3 mapped=0 samples=100 top=main.f pct=80'
vgate_assert 13 serial-contains 'goedit: heat fns=3 mapped=2 samples=100 top=main.f pct=80'
vgate_assert 13 serial-contains 'rx-goedit-match-ok'

# The pixel probe reads the guest's own composite: --snapshot-after rides the kind-4 channel, so
# the evidence is the real 1280x720 BGRX scanout — no host screen-capture permission in the
# path.
vgate_assert 13 snapshot-archive 'snap-13-0.raw' tools/gate/spec-support/go-edit.pyar assert-13-snapshot-01

vgate_assert 13 snapshot-archive 'snap-13-1.raw' tools/gate/spec-support/go-edit.pyar assert-13-snapshot-02

# --- run 14: the -minimap column — pixels + press-to-jump ---
vgate_setup_python_archive tools/gate/spec-support/go-edit.pyar setup-05

vgate_file script-14.txt <<'EOF'
exec GOEDIT.ELF /host/EDIT/MINI.TXT -minimap
EOF

vgate_file script3-14.txt <<'EOF'
echo rx-goedit-mini-ok
EOF

vgate_run 14 -- \
    --screen '$RUN_DIR/screen-14' \
    --via-virtio \
    --snapshot-out '$RUN_DIR/snap-14' \
    --script '$RUN_DIR/script-14.txt' \
    --pointer-virtio '536,85,d;536,85,u' \
    --pointer-virtio-after 'goedit: minimap on' \
    --snapshot-after 'rx-goedit-mini-ok' \
    --script3 '$RUN_DIR/script3-14.txt' \
    --script3-after 'goedit: minimap line=30' \
    --script3-delay 5 \
    --script-expect 'rx-goedit-mini-ok' --timeout 240

vgate_assert 14 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 14 serial-contains 'goedit: read /host/EDIT/MINI.TXT n=1236'
vgate_assert 14 serial-contains 'goedit: present'
vgate_assert 14 serial-contains 'goedit: minimap on'

vgate_assert 14 serial-contains 'goedit: minimap line=30'
vgate_assert 14 serial-contains 'goedit: status line=30/61 col=1'
vgate_assert 14 serial-contains 'rx-goedit-mini-ok'

vgate_assert 14 snapshot-archive 'snap-14-*.raw' tools/gate/spec-support/go-edit.pyar assert-14-snapshot-01

# --- run 15: light/dark theme follows the settings bus ---
vgate_file script-15.txt --shared gotabwm

vgate_file script2-15.txt <<'EOF'
exec GOEDIT.ELF /host/EDIT/THEME.TXT
EOF

vgate_file script3-15.txt --shared goset

vgate_run 15 -- \
    --screen '$RUN_DIR/screen-15' \
    --via-virtio \
    --snapshot-out '$RUN_DIR/snap-15' \
    --script '$RUN_DIR/script-15.txt' \
    --script2 '$RUN_DIR/script2-15.txt' \
    --script2-after 'gotabwm: mode live' \
    --script3 '$RUN_DIR/script3-15.txt' \
    --script3-after 'gotabwm: ptr' \
    --pointer-virtio '400,300' \
    --pointer-virtio-after 'gotabwm: region id=' \
    --input-string $'theme=light\n' \
    --input-string-after 'goset: ready ' \
    --snapshot-after 'goedit: present' \
    --input-chords 'alt-tab' \
    --input-chords-after 'goedit: settings repaint key=theme value=light' \
    --input-key 12 \
    --input-key-after 'gotabwm: alt-tab id=' \
    --snapshot-after 'goedit: status line=2/2 col=4' \
    --script-expect 'goedit: status line=2/2 col=4' --timeout 300

vgate_assert 15 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 15 serial-contains 'gotabwm: mode live'
vgate_assert 15 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 15 serial-contains 'goedit: declare accepted'

vgate_assert 15 serial-contains 'goedit: settings subscribed key=theme'
vgate_assert 15 serial-contains 'gotabwm: settings subscribe pid='
vgate_assert 15 serial-contains 'goedit: present'
vgate_assert 15 serial-contains 'exec: loaded GOSET.ELF'
vgate_assert 15 serial-contains 'goset: set theme=light'
vgate_assert 15 serial-contains 'goset: saved '
vgate_assert 15 serial-contains 'goset: settings notified key=theme'

vgate_assert 15 serial-contains 'gotabwm: settings broadcast key=theme listeners=1'

vgate_assert 15 serial-contains 'goedit: settings repaint key=theme value=light'
# The move must land while GOEDIT is still the only hosted window, so GOSET's exec is gated on
# `gotabwm: ptr` — the seat's own receipt for the hover sample — rather than the earlier
# subscription line whose GOSET win_open could beat the sample to the mirror.
vgate_assert 15 serial-contains 'goedit: regions txt'
vgate_assert 15 serial-contains 'gotabwm: region id='
vgate_assert 15 serial-contains 'gotabwm: cursor shape txt'
vgate_assert 15 serial-contains 'gotabwm: alt-tab id='

vgate_assert 15 serial-contains 'goedit: status line=2/2 col=4 *'

vgate_assert 15 share-contains SETTINGS.TXT 'theme=light'

vgate_assert 15 snapshot-archive 'snap-15-0.raw' tools/gate/spec-support/go-edit.pyar assert-15-snapshot-01

vgate_assert 15 snapshot-archive 'snap-15-1.raw' tools/gate/spec-support/go-edit.pyar assert-15-snapshot-02

# --- run 16: a .pdf save-as name exports the buffer ---
vgate_setup_python_archive tools/gate/spec-support/go-edit.pyar setup-06

vgate_file script2-16.txt <<'EOF'
exec GOEDIT.ELF /host/EDIT/PDFSEED.TXT
EOF

vgate_file script3-16.txt <<'EOF'
dui close 2
echo rx-goedit-pdf-ok
EOF

vgate_run 16 -- \
    --screen '$RUN_DIR/screen-16' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2-16.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --input-chords 'ctrl-shift-s,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,E,X,P,O,R,T,.,P,D,F,return,ctrl-s' \
    --input-chords-after 'goedit: present' \
    --script3 '$RUN_DIR/script3-16.txt' \
    --script3-after 'goedit: saved ' \
    --script-expect 'rx-goedit-pdf-ok' --timeout 240

vgate_assert 16 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 16 serial-contains 'goedit: read /host/EDIT/PDFSEED.TXT n=21'
vgate_assert 16 serial-contains 'goedit: present'
vgate_assert 16 serial-contains 'goedit: pick save /host/EDIT/EXPORT.PDF'
vgate_assert 16 serial-contains 'edit: export pdf /host/EDIT/EXPORT.PDF pages=1 bytes='

vgate_assert 16 serial-contains 'goedit: saved /host/EDIT/PDFSEED.TXT n=21'
vgate_assert 16 serial-absent 'goedit: saved /host/EDIT/EXPORT.PDF'
vgate_assert 16 serial-absent 'edit: export refused'
vgate_assert 16 serial-contains 'rx-goedit-pdf-ok'

vgate_assert 16 python-archive tools/gate/spec-support/go-edit.pyar assert-16-python-01

# --- run 17: the four-buffer heap budget ---
# A fifth open is never attempted here — run 09 and the host tests own the refusals.
vgate_setup_python_archive tools/gate/spec-support/go-edit.pyar setup-07

vgate_file script2-17.txt <<'EOF'
exec GOEDIT.ELF /host/EDIT/RG1.TXT -heap
EOF

vgate_file script3-17.txt <<'EOF'
exec HEAP.ELF -p GOEDIT.ELF --polls 120 --samples 14
EOF

vgate_run 17 -- \
    --screen '$RUN_DIR/screen-17' --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2-17.txt' --script2-after 'tabwm: sidebar-rendered' \
    --input-chords 'ctrl-shift-o,R,G,2,.,T,X,T,return,ctrl-shift-o,R,G,3,.,T,X,T,return,ctrl-shift-o,R,G,4,.,T,X,T,return' \
    --input-chords-after 'goedit: present' \
    --script3 '$RUN_DIR/script3-17.txt' --script3-after 'goedit: present' \
    --script-expect 'heap: done app=GOEDIT.ELF' --timeout 240

vgate_assert 17 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 17 serial-contains 'goedit: read /host/EDIT/RG1.TXT n=262144'
vgate_assert 17 serial-contains 'goedit: read /host/EDIT/RG4.TXT n=262144'

vgate_assert 17 serial-contains 'goedit: buffer switch i=2/2 path=/host/EDIT/RG2.TXT'
vgate_assert 17 serial-contains 'goedit: buffer switch i=3/3 path=/host/EDIT/RG3.TXT'
vgate_assert 17 serial-contains 'goedit: buffer switch i=4/4 path=/host/EDIT/RG4.TXT'
vgate_assert 17 serial-contains 'heap: sample app=GOEDIT.ELF'
vgate_assert 17 serial-contains 'heap: done app=GOEDIT.ELF'
vgate_assert 17 serial-absent 'goedit: buffer full'
vgate_assert 17 serial-absent 'goedit: save error'

vgate_file script2-18.txt --shared goedit-seed

vgate_file script3-18.txt <<'EOFS'
dui close 2
echo rx-goedit-menu-ok
EOFS

vgate_run 18 -- \
    --screen '$RUN_DIR/screen-18' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2-18.txt' --script2-after 'tabwm: sidebar-rendered' \
    --input-chords 'f10,down,down,down,down,return' \
    --input-chords-after 'goedit: present' \
    --script3 '$RUN_DIR/script3-18.txt' --script3-after 'goedit: saved ' \
    --script-expect 'rx-goedit-menu-ok' --timeout 240

vgate_assert 18 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 18 serial-contains 'goedit: read /host/EDIT/SEED.TXT n='
vgate_assert 18 serial-contains 'goedit: menu open'
vgate_assert 18 serial-contains 'goedit: menu Save'
vgate_assert 18 serial-contains 'goedit: saved /host/EDIT/SEED.TXT n='
vgate_assert 18 serial-contains 'rx-goedit-menu-ok'

# --- run 19: the ctrl+p quick-open palette ---
vgate_setup_python_archive tools/gate/spec-support/go-edit.pyar setup-08

vgate_file script2-19.txt <<'EOF'
exec GOEDIT.ELF /host/EDIT/QO.TXT
EOF

vgate_file script3-19.txt <<'EOF'
dui close 2
echo rx-goedit-qopen-ok
EOF

vgate_run 19 -- \
    --screen '$RUN_DIR/screen-19' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2-19.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --input-chords 'ctrl-p,Q,O,2,return,ctrl-p,Q,O,3,return,ctrl-p,Z,Z,Z,escape' \
    --input-chords-after 'goedit: present' \
    --script3 '$RUN_DIR/script3-19.txt' \
    --script3-after 'goedit: qopen cancel' \
    --script-expect 'rx-goedit-qopen-ok' --timeout 240

vgate_assert 19 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 19 serial-contains 'goedit: read /host/EDIT/QO.TXT n='
vgate_assert 19 serial-contains 'goedit: present'

vgate_assert 19 serial-contains 'goedit: qopen open n='

vgate_assert 19 serial-contains "goedit: qopen 'QO2' n=1"
vgate_assert 19 serial-contains 'goedit: qopen pick /host/EDIT/QO2.TXT'
vgate_assert 19 serial-contains 'goedit: read /host/EDIT/QO2.TXT n='
vgate_assert 19 serial-contains 'goedit: buffer switch i=2/2 path=/host/EDIT/QO2.TXT'

vgate_assert 19 serial-contains "goedit: qopen 'QO3' n=1"
vgate_assert 19 serial-contains 'goedit: qopen pick /host/EDIT/QO3.TXT'
vgate_assert 19 serial-contains 'goedit: buffer switch i=3/3 path=/host/EDIT/QO3.TXT'

vgate_assert 19 serial-contains "goedit: qopen 'ZZZ' n=0"
vgate_assert 19 serial-contains 'goedit: qopen cancel'
vgate_assert 19 serial-contains 'rx-goedit-qopen-ok'

# --- runs 20-22: format-on-save is the shipped build ---
# Each leg opens its own 42-byte unformatted.go seed, Ctrl-S formats in place (one op ->
# `goedit: dirty`), the receipt pins the gofmt length (n=41), and the host assert byte-compares
# the canonical output.

vgate_setup_python_archive tools/gate/spec-support/go-edit.pyar setup-09

vgate_file script2-20.txt <<'EOF'
exec GOEDIT.ELF /host/EDIT/FMT1.GO
EOF

vgate_file script2-21.txt <<'EOF'
exec GOEDIT.ELF /host/EDIT/FMT2.GO
EOF

vgate_file script2-22.txt <<'EOF'
exec GOEDIT.ELF /host/EDIT/FMT3.GO
EOF

vgate_file script3-fmt.txt <<'EOF'
dui close 2
echo rx-goedit-fmt-ok
EOF

vgate_file formatted.go <<'EOF'
package main

func main() { println(1) }
EOF

for leg in 20 21 22; do
    n=$((leg - 19))
    vgate_run "$leg" -- \
        --screen "\$RUN_DIR/screen-$leg" \
        --via-virtio \
        --script '$RUN_DIR/script.txt' \
        --script2 "\$RUN_DIR/script2-$leg.txt" \
        --script2-after 'tabwm: sidebar-rendered' \
        --input-chords 'ctrl-s' \
        --input-chords-after 'goedit: present' \
        --script3 '$RUN_DIR/script3-fmt.txt' \
        --script3-after 'goedit: saved ' \
        --script-expect 'rx-goedit-fmt-ok' --timeout 240

    vgate_assert "$leg" serial-contains 'exec: loaded GOEDIT.ELF'
    vgate_assert "$leg" serial-contains "goedit: read /host/EDIT/FMT$n.GO n=42"
    vgate_assert "$leg" serial-contains 'goedit: present'
    vgate_assert "$leg" serial-contains 'goedit: format n=41'
    vgate_assert "$leg" serial-absent 'edit: format unavailable'
    vgate_assert "$leg" serial-contains 'goedit: dirty'
    vgate_assert "$leg" serial-contains "goedit: saved /host/EDIT/FMT$n.GO n=41"
    vgate_assert "$leg" serial-contains 'goedit: close'
    vgate_assert "$leg" serial-contains 'rx-goedit-fmt-ok'

    vgate_assert "$leg" share-equals "EDIT/FMT$n.GO" formatted.go
done

# --- run 23: document pointer editing + bounded Go syntax paint ---
# PTR.GO is long enough to wheel: w+2 scrolls the first two lines off, then a press/drag/release
# on the row now showing line 4 lands in buffer coordinates through the same row/cell geometry
# the painter uses.
# The leg boots seatless like runs 10/13/14 so the document's own pixels are really on gpu_fb.
vgate_setup_python_archive tools/gate/spec-support/go-edit.pyar setup-10

vgate_file script-23.txt <<'EOF'
exec GOEDIT.ELF /host/EDIT/PTR.GO
EOF

vgate_file script3-23.txt <<'EOF'
echo rx-goedit-pointer-ok
EOF

vgate_run 23 -- \
    --screen '$RUN_DIR/screen-23' \
    --via-virtio \
    --snapshot-out '$RUN_DIR/snap-23' \
    --script '$RUN_DIR/script-23.txt' \
    --pointer-virtio '400,300,w+2;39,70,d;69,70;69,70,u' \
    --pointer-virtio-after 'goedit: present' \
    --snapshot-after 'rx-goedit-pointer-ok' \
    --script3 '$RUN_DIR/script3-23.txt' \
    --script3-after 'goedit: pointer up off=46 sel=4' \
    --script3-delay 5 \
    --script-expect 'rx-goedit-pointer-ok' --timeout 240

vgate_assert 23 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 23 serial-contains 'goedit: read /host/EDIT/PTR.GO n='
vgate_assert 23 serial-contains 'goedit: present'

vgate_assert 23 serial-contains 'goedit: pointer down off=42'
vgate_assert 23 serial-contains 'goedit: pointer up off=46 sel=4'
vgate_assert 23 serial-contains 'goedit: status line=4/46 col=5 sel=4'
vgate_assert 23 serial-contains 'rx-goedit-pointer-ok'

vgate_assert 23 snapshot-archive 'snap-23-*.raw' tools/gate/spec-support/go-edit.pyar assert-23-snapshot-01

# Replace the last byte without growing the full document.
vgate_file script2-24.txt <<'EOF'
exec GOEDIT.ELF /host/EDIT/LIMIT.TXT
EOF
vgate_run 24 -- \
    --screen '$RUN_DIR/screen-24' --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2-24.txt' --script2-after 'tabwm: sidebar-rendered' \
    --input-chords 'backspace,Z,ctrl-s' --input-chords-after 'goedit: present' \
    --script3 '$RUN_DIR/script3.txt' --script3-after 'goedit: saved ' \
    --script-expect 'rx-goedit-ok' --timeout 240
vgate_assert 24 serial-contains 'goedit: read /host/EDIT/LIMIT.TXT n=262144'
vgate_assert 24 serial-contains 'goedit: dirty'
vgate_assert 24 serial-contains 'goedit: saved /host/EDIT/LIMIT.TXT n=262144'
vgate_assert 24 share-equals EDIT/LIMIT.TXT limit.saved

# Both boots use the same share without reseeding. Require a real edit and
# Ctrl-S refusal on each, then compare every byte after close.
vgate_file script2-over.txt <<'EOF'
exec GOEDIT.ELF /host/EDIT/OVER.TXT
EOF
vgate_run 25 -- \
    --screen '$RUN_DIR/screen-25' --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2-over.txt' --script2-after 'tabwm: sidebar-rendered' \
    --input-chords 'escape,X,ctrl-s' --input-chords-after 'goedit: banner File too large:' \
    --script3 '$RUN_DIR/script3.txt' --script3-after 'goedit: banner No file open.' \
    --script-expect 'goedit: close' --timeout 240
vgate_assert 25 serial-contains 'goedit: banner File too large: /host/EDIT/OVER.TXT'
vgate_assert 25 serial-contains 'goedit: dirty'
vgate_assert 25 serial-contains 'goedit: banner No file open. Use Save As.'
vgate_assert 25 serial-absent 'goedit: saved '
vgate_assert 25 serial-contains 'goedit: close'
vgate_assert 25 share-equals EDIT/OVER.TXT over.original

vgate_run 26 -- \
    --screen '$RUN_DIR/screen-26' --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2-over.txt' --script2-after 'tabwm: sidebar-rendered' \
    --input-chords 'escape,Y,ctrl-s' --input-chords-after 'goedit: banner File too large:' \
    --script3 '$RUN_DIR/script3.txt' --script3-after 'goedit: banner No file open.' \
    --script-expect 'goedit: close' --timeout 240
vgate_assert 26 serial-contains 'goedit: banner File too large: /host/EDIT/OVER.TXT'
vgate_assert 26 serial-contains 'goedit: dirty'
vgate_assert 26 serial-contains 'goedit: banner No file open. Use Save As.'
vgate_assert 26 serial-absent 'goedit: saved '
vgate_assert 26 serial-contains 'goedit: close'
vgate_assert 26 share-equals EDIT/OVER.TXT over.original
