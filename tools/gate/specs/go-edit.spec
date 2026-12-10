# go-edit.spec -- M58b (issue #1306) class-B gate: a Go editor opens a share
# file, edits the buffer, saves it, and closes, full-viewport inside Zig TABWM.
#
# user/go/edit is a tabapp client: init -> declare (kind-8 WM_RPC) -> read the
# seeded /host/EDIT/SEED.TXT -> accept injected keystrokes into the buffer
# (Win_DOWN arg1 is the Unicode codepoint) -> Ctrl-S writes the buffer back ->
# WIN_CLOSE exits. Zig EDIT.BIN is gone (M60 / #1297) and so is the Zig notepad
# (M66c / #1485); this gate pins the Go editor that replaced EDIT.BIN. Kernel untouched.
#
# The load-bearing evidence is NOT only the app's own markers: the run's last
# assert reads the share file back ON THE HOST and requires it to equal the
# seed plus the typed characters, so a save that reported success without
# writing the bytes cannot pass.
#
# M81d (#1764) adds the advisory write lease. Run 01 takes the lease, saves
# under it, and releases it at close. Run 02 is the SECOND WRITER: a foreign
# live record (stamped so no run outlives it) is on the path, the open-time
# acquire refuses with `lease held rc=-11`, Ctrl-S refuses with the
# save-error line carrying -11, and the host assert proves the bytes were
# NOT written. Run 03 is the takeover: a foreign STALE record (ts=1) is
# taken over at the open-time acquire, the save lands, and the record reads
# back as GOEDIT's own (pid= present, the foreign token gone). Runs 02/03
# drive /host/EDIT/LEASE.TXT (its own seed) so run 01's saved bytes are
# never on their paths; `--lease-fixture=` is the app's named fixture verb
# (the GOSELF --panic-receipt-fixture precedent).
#
# #2199 (second pass) adds runs 05-08, one leg per landed feature:
#   05 undo/redo + status line -- a typed run, a newline, another run and a
#      backspace are undone three deep and redone once; `goedit: undo n=` /
#      `redo n=` count the stacks, `goedit: status line=L/T col=C [*]` tracks
#      each landing, and the saved bytes are the post-undo buffer exactly.
#   06 selection + clipboard, CAP_CLIPBOARD path -- `exec -u0`, the monitor's
#      `clip` preloads the shared buffer, paste splices it, ctrl-a selects
#      all (sel=8 in the status line), ctrl-shift-m + arrows extend a mark
#      selection (the runner cannot spell shift+arrow -- mark mode is the
#      same anchor+caret rule), ctrl-x cuts it and a second `clip` reads the
#      cut text back through the kernel buffer an app cannot fake.
#   07 the M97g-F4 (#2082) refusal leg -- a plain `exec` GOEDIT gets -EACCES
#      from slots 38/39; the markers carry rc=-7 and the share stays clean.
#   08 replace -- Ctrl-R's two-field bar: Return replaces the match find
#      lands on (hit=N/M), a find after it reports the remaining total, and
#      Ctrl-A replaces all in one op whose n= equals that total.
#   M138b (#2776) adds run 13: bracket matching — caret on `{`, the `}`
#      match under-painted teal (pixel probe on the captured frame), and
#      Ctrl-B jumping caret->match->caret->`match none` on a non-bracket.
#   #3916 runs 20-22: format-on-save is the shipped build — three tagged
#      legs, one unformatted .go seed each, asserting the gofmt receipt
#      (`format n=41`), the named refusal's absence, and the formatted
#      bytes on the share.
#
# HOST PREREQUISITE (fails the gate honestly when missing):
#   bash tools/go/build-goedit.sh   ->  .build/go/GOEDIT.ELF
#
# exec-order: assert-proven -- the runs end on `rx-goedit-*`, which only the
# scripts print, and the stage gates that forward the close wait on the app's
# own markers; a program that never ran cannot pass.

vgate_name go-edit "issue #1306 M58b: a Go editor opens, edits and saves a share file in Zig TABWM on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
tabwm
tabwm start
EOF

vgate_file script2.txt <<'EOF'
exec GOEDIT.ELF /host/EDIT/SEED.TXT
EOF

# The close is driven from the harness after the app's own `goedit: saved `
# (the stage gate), so the bytes are on the share before the window closes.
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
# The seeded fixture was read (10 bytes: "seed-line\n").
vgate_assert 01 serial-contains 'goedit: read /host/EDIT/SEED.TXT n=10'
# The first frame is on the scanout (this is also the chord-release stage).
vgate_assert 01 serial-contains 'goedit: present'
# The injected keystrokes reached the buffer.
vgate_assert 01 serial-contains 'goedit: dirty'
# Ctrl-S wrote the buffer back (13 bytes: the seed plus the three typed chars).
vgate_assert 01 serial-contains 'goedit: saved /host/EDIT/SEED.TXT n=13'
# M81d: the session lease was taken at open (the marker names the holder pid)
# and released at close — the release line with no rc suffix.
vgate_assert 01 serial-contains 'goedit: lease acquired pid='
vgate_assert 01 serial-contains 'goedit: lease released'
vgate_assert 01 serial-contains 'goedit: close'
vgate_assert 01 serial-contains 'goedit OK'
vgate_assert 01 serial-contains 'rx-goedit-ok'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'

# The load-bearing assert: the share file on the HOST must now hold exactly the
# seed plus the typed characters. A save that reported success without writing
# the bytes cannot pass this.
vgate_assert 01 python-archive tools/gate/spec-support/go-edit.pyar assert-01-python-01

# --- M81d (#1764) run 02: the second writer is refused ----------------------
# The fixture verb stamps a foreign LIVE record (ts=9999999999: no boot outlives
# it, so the run has no timing edge) on /host/EDIT/LEASE.TXT before the editor's
# own acquire. The open-time acquire refuses (`lease held rc=-11`), the typed
# Ctrl-S refuses with the save-error line carrying -11, and the host assert
# proves the typed bytes never reached the share — the silent-loss shape the
# lease exists to make visible.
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
    --script3-after 'goedit: save error ' \
    --script-expect 'rx-goedit-lease-ok' --timeout 240

vgate_assert 02 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 02 serial-contains 'goedit: lease fixture live'
# The open-time acquire read the foreign record and refused it.
vgate_assert 02 serial-contains 'goedit: read /host/EDIT/LEASE.TXT n=11'
vgate_assert 02 serial-contains 'goedit: lease held rc=-11'
# The typed keystrokes still reach the buffer — only the PUBLISH is refused.
vgate_assert 02 serial-contains 'goedit: dirty'
vgate_assert 02 serial-contains 'goedit: save error /host/EDIT/LEASE.TXT -11'
# The refused save must NOT have produced a save marker anywhere.
vgate_assert 02 serial-absent 'goedit: saved '
vgate_assert 02 serial-contains 'goedit: close'
vgate_assert 02 serial-contains 'rx-goedit-lease-ok'
vgate_assert 02 serial-absent '[EXC] parking:'

# The refused save must leave the foreign record standing — and its place
# and bytes are the host↔guest cross-check of the record NAME contract: the
# python re-implements fnv1a64 (big-endian 16 hex digits, the leaseHash rule)
# and requires the exact fixture text at that path. If the guest hashed to a
# different name or wrote a different shape, this fails.
vgate_assert 02 python-archive tools/gate/spec-support/go-edit.pyar assert-02-python-01

# --- M81d (#1764) run 03: a stale lease is taken over -----------------------
# The fixture stamps a foreign STALE record (ts=1: expired by any clock). The
# open-time acquire takes the lease over (`lease acquired`), the save lands,
# and the record reads back as GOEDIT's own: pid=<n> present, the foreign
# token gone — proof the takeover rewrote it, not merely ignored it.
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
# The stale record was taken over at the open-time acquire, and the marker
# names the holder pid the record now carries (run 01 pins the same shape).
vgate_assert 03 serial-contains 'goedit: read /host/EDIT/LEASE.TXT n=11'
vgate_assert 03 serial-contains 'goedit: lease acquired pid='
vgate_assert 03 serial-contains 'goedit: saved /host/EDIT/LEASE.TXT n=14'
# The close released the lease: the success line has NO rc suffix (a release
# that refused to delete a foreign record would carry one).
vgate_assert 03 serial-contains 'goedit: lease released'
vgate_assert 03 serial-absent 'goedit: lease released rc='
vgate_assert 03 serial-contains 'rx-goedit-ok'
vgate_assert 03 serial-absent '[EXC] parking:'

# The load-bearing asserts: the save landed on the share, and the release is
# itself the ownership receipt — Release refuses to delete a record whose
# token is not ours, so a deleted record is one the takeover made ours. The
# python proves the record is GONE at the contract path (fnv1a64 recomputed
# host-side, the same rule run 02 cross-checks against the fixture text).
vgate_assert 03 python-archive tools/gate/spec-support/go-edit.pyar assert-03-python-01

# M94d: opt-in publisher only. Original boots and default argv are unchanged.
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
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 share-contains 'EDIT/HEAP.TXT' 'ABCDE'
vgate_assert 04 share-contains 'HEAP/GOEDIT.ELF.TXT' 'H1 '

vgate_assert 04 python-archive tools/gate/spec-support/go-edit.pyar assert-04-python-01

# --- #2199 run 05: bounded undo/redo + the status line --------------------
# On "ab\n" (caret at end): a leading ctrl-z proves the empty-stack marker,
# then X, Return, Y build three ops (the newline breaks the typing run) and
# backspace a fourth. Three undos pop the delete, the Y and the newline in
# newest-first order; one ctrl-shift-z re-applies the newline. The saved
# file is exactly the post-redo buffer "ab\nX\n" — the ops, the markers and
# the bytes must all agree.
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
# Empty stack, then three reverted ops newest-first, then one redo.
vgate_assert 05 serial-contains 'goedit: undo none'
vgate_assert 05 serial-count 'goedit: undo n=' 3
vgate_assert 05 serial-contains 'goedit: redo n='
# The status line tracks the caret on every landing: the open frame, the
# typed X, the newline's line 3, and the post-save clean flag (no *).
vgate_assert 05 serial-contains 'goedit: status line=2/2 col=1'
vgate_assert 05 serial-contains 'goedit: status line=2/2 col=2 *'
vgate_assert 05 serial-contains 'goedit: status line=3/3 col=1 *'
# The post-redo buffer is "ab\nX\n" — five bytes.
vgate_assert 05 serial-contains 'goedit: saved /host/EDIT/UNDO.TXT n=5'
vgate_assert 05 serial-contains 'rx-goedit-undo-ok'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'

vgate_assert 05 python-archive tools/gate/spec-support/go-edit.pyar assert-05-python-01

# --- #2199 run 06: selection + the shared clipboard (CAP_CLIPBOARD) -------
# `exec -u0` is the M97g-F4 capable path (the live-m14-composition
# precedent); the monitor's `clip` preloads "gateext" so the paste reads
# bytes an app cannot fake. The drill: paste it, undo back to the seed,
# ctrl-a selects all (sel=8) and copies, then a ctrl-shift-m mark plus three
# rights selects "cli" — shift+arrow is not a runner token, so the mark is
# the same anchor+caret rule driven by a chord the gate can spell — ctrl-x
# cuts it, ctrl-v puts it back, and the harness-side `clip` prints the cut
# text from the KERNEL buffer after the save.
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
# The kernel buffer held the preloaded bytes before the app ever ran.
vgate_assert 06 serial-contains 'clip: stored 7 bytes'
vgate_assert 06 serial-contains 'goedit: paste n=7'
# The paste is one op — one undo restores the seed (n=0 ops left, caret 8).
vgate_assert 06 serial-contains 'goedit: undo n=0 cur=8'
vgate_assert 06 serial-contains 'goedit: copy n=8'
vgate_assert 06 serial-contains 'goedit: mark set'
vgate_assert 06 serial-contains 'goedit: cut n=3'
vgate_assert 06 serial-contains 'goedit: paste n=3'
# sel=N is in the status line while the mark selection is live.
vgate_assert 06 serial-contains 'goedit: status line=1/1 col=9 sel=8 *'
vgate_assert 06 serial-contains 'goedit: status line=1/1 col=4 sel=3 *'
vgate_assert 06 serial-contains 'goedit: saved /host/EDIT/CLIP.TXT n=8'
# The external read: the kernel clipboard holds exactly the cut text. Line-
# anchored because 'clip: cli' is a substring of 'clip: clipthis' — a serial-
# contains could be satisfied by the copy that ran earlier in the drill.
vgate_assert 06 python-archive tools/gate/spec-support/go-edit.pyar assert-06-python-01
vgate_assert 06 serial-contains 'rx-goedit-clip-ok'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 serial-absent 'exited status=139'

vgate_assert 06 python-archive tools/gate/spec-support/go-edit.pyar assert-06-python-02

# --- #2199 run 07: the M97g-F4 refusal leg ---------------------------------
# A plain `exec` GOEDIT has no CAP_CLIPBOARD: slots 38/39 answer -EACCES and
# the markers carry rc=-7 — the policy boundary is the receipt, and the cut
# must NOT have removed the bytes (serial-absent n=, file untouched: the run
# closes a clean buffer, no save marker anywhere). `clip sentinel` preloads
# the shared buffer so a refused paste cannot be mistaken for an empty one.
vgate_file script2-07.txt <<'EOF'
clip sentinel
exec GOEDIT.ELF /host/EDIT/CLIP.TXT
EOF

vgate_file script3-07.txt <<'EOF'
dui close 2
echo rx-goedit-refuse-ok
EOF

# The expect is the app's own `goedit: close`, not the script's echo: the
# WM's close dispatch to a running app is asynchronous (observed ~1 s of
# serial between `dui close: closed=2` and the marker on healthy legs), so
# an expect on rx-goedit-refuse-ok tears the VM down ~1.5 s after the echo
# and the close marker can lose that race — the leg then fails on an
# assert the code satisfied. Waiting on the marker itself bounds the wait
# by the run timeout instead of by delivery latency.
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
# No clipboard op may have reported a byte count or a save.
vgate_assert 07 serial-absent 'goedit: cut n='
vgate_assert 07 serial-absent 'goedit: paste n='
vgate_assert 07 serial-absent 'goedit: saved '
vgate_assert 07 serial-contains 'goedit: close'
vgate_assert 07 serial-contains 'rx-goedit-refuse-ok'
vgate_assert 07 serial-absent '[EXC] parking:'

# --- #2199 run 08: replace-current and replace-all ------------------------
# On "one two one\ntwo one\n" ('one' x3): Ctrl-R opens the two-field bar,
# `one`, Tab, `X`, Return replaces the match find would land on — hit=1/3 —
# a find then reports the remaining total (1/2), and a second bar's Ctrl-A
# replaces every match in one op whose n= equals that total. The saved file
# is the host-side proof: "X two X\ntwo X\n" (14 bytes).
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
# find's remaining total after the first replacement is 2 — the number
# replace-all then reports, so N and M are the same scan.
vgate_assert 08 serial-contains "goedit: find 'one' hit=1/2"
vgate_assert 08 serial-contains "goedit: replace-all 'one' -> 'X' n=2"
vgate_assert 08 serial-contains 'goedit: saved /host/EDIT/REPL.TXT n=14'
vgate_assert 08 serial-contains 'rx-goedit-repl-ok'
vgate_assert 08 serial-absent '[EXC] parking:'
vgate_assert 08 serial-absent 'exited status=139'

vgate_assert 08 python-archive tools/gate/spec-support/go-edit.pyar assert-08-python-01

# M124b (#2581) adds run 09: the shared appkit.FilePicker's open and save-as
# legs. Ctrl-O raises the modal (clean buffer, so no discard confirm); a
# typed name resolves against the current dir and picks PICK2.TXT
# (`goedit: pick open` + the read marker). Ctrl-Shift-S then raises the
# save-as face seeded with the open file's basename — nine backspaces clear
# it, a fresh name goes in, and `goedit: pick save` + the saved marker land.
# The host assert compares PICKSAVE.TXT's bytes to the PICK2.TXT seed
# exactly: a save that did not write the loaded buffer cannot pass.
#
# M166a (#2979) extends run 09 with the buffer ring's live legs, after the
# picker legs: Ctrl-Shift-O picks PICK.TXT into buffer 2 (`pick open` +
# `buffer switch i=2/2`), Ctrl-Shift-PageUp pages back to buffer 1
# (`buffer switch i=1/2` — the runner's HID table spells ctrl+page only as
# the shifted token; GOEDIT's chord is usage+ctrl, shift-insensitive, so
# the live binding is exactly what the card names), a typed X dirties
# buffer 1 (`goedit: dirty`), and Ctrl-W raises the close confirm whose
# default No keeps the buffer. script3's close trigger moved from `saved`
# to `dirty`: the saved marker fires mid-chord-stream now, while `dirty`
# lands after the last marker-bearing leg, so `dui close 2` can never
# arrive mid-dialog.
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
vgate_assert 09 serial-absent '[EXC] parking:'
vgate_assert 09 serial-absent 'exited status=139'

vgate_assert 09 python-archive tools/gate/spec-support/go-edit.pyar assert-09-python-01

# --- M123b (#2576) run 10: the empty buffer's shared empty state -----------
# Boot the editor on a path that does not exist: the create path opens an
# empty buffer, the shared widgets.EmptyState plate paints in the document
# area (icon, headline, chord hints), and `goedit: empty <path>` prints from
# the paint that drew it. The snapshot counts the Surface plate inside the
# window, which a bare document page cannot produce.
vgate_setup_python_archive tools/gate/spec-support/go-edit.pyar setup-04

# The leg boots with NO seat: under the registered tabwm seat the kernel
# skips blitting migrated (surface-backed) windows and only a
# surface-composing seat (gotabwm) carries them to the scanout — the app's
# document area would composite black and the pixel assert could never
# pass. Under the bare shim the kernel composites every window itself, so
# the streamed scanout really carries the painted plate.
vgate_file script-10.txt <<'EOS'
exec GOEDIT.ELF /host/EDIT/FRESH.TXT
EOS

# The echo IS the snapshot trigger and the run's expect — no close verb:
# the window must still be up (and its plate composited) when the kind-4
# stream reads gpu_fb. script3's 5 s settle gives the shim's composite the
# frame before the marker fires.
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
# M203 (#3338): the delivered blank-document spot decoded off the share.
vgate_assert 10 serial-contains 'goedit: empty art qoi 160x120'
vgate_assert 10 serial-contains 'goedit: present'
vgate_assert 10 serial-contains 'rx-goedit-empty-ok'
vgate_assert 10 serial-absent 'goedit: saved '
# M123d: a missing file is the create path — the banner must NOT raise here.
vgate_assert 10 serial-absent 'goedit: banner '
vgate_assert 10 serial-absent '[EXC] parking:'
vgate_assert 10 serial-absent 'exited status=139'

# The guest's own composite, streamed raw: --snapshot-after rides the
# kind-4 channel, so the probe reads the real 1280x720 BGRX scanout — no
# host screen-capture permission in the path. The empty-state plate is
# the dark Surface fill (34,45,53) the EmptyState widget paints over the
# page background (24,32,38) across the client area — hundreds of
# thousands of pixels in one wide, tall region when the plate paints,
# none when a blank document does not.
vgate_assert 10 snapshot-archive 'snap-10-*.raw' tools/gate/spec-support/go-edit.pyar assert-10-snapshot-01

# --- M123d (#2578) run 11: the shared error banner --------------------------
# The deferred GOEDIT leg (the file was held by #2584 until #2693 merged).
# `exec -u0` — the capable path, so CAP_CLIPBOARD lets Copy Error land —
# opens GOEDIT on a DIRECTORY: the read refuses EINVAL (rc=-1, not the
# ENOENT create path run 10 keeps banner-free), so the shared
# appkit.ErrorBanner stands over the document and `goedit: banner open
# /host/EDIT failed rc=-1` prints only after the strip's own frame. `c` is
# the Copy Error arm: `goedit: banner act copy`, and the monitor's `clip`
# reads the strip's text back out of the KERNEL buffer — bytes a fake
# marker cannot produce. A typed char plus Ctrl-S then hits the staged
# live lease (`--lease-fixture=live`): `goedit: save error /host/EDIT -11`
# and a second raise — `goedit: banner save /host/EDIT refused rc=-11` —
# that Escape dismisses (`goedit: banner act dismiss`). No snapshot leg:
# under the shim-composited seat the app surface never reaches the
# framebuffer the --screen capture reads (run 10's plate assert has the
# same gap on this path) — the strip's paint is proven by the appkit
# widget's own coverage and go-fileman's pixel leg; here the raise marker
# is post-paint and the copy arm is verified through the kernel buffer.
vgate_file script2-11.txt <<'EOS'
exec -u0 GOEDIT.ELF /host/EDIT --lease-fixture=live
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
vgate_assert 11 serial-contains 'goedit: lease fixture live'
# A directory is not a readable file: EINVAL, not the ENOENT create path.
vgate_assert 11 serial-contains 'goedit: read /host/EDIT n=0 rc=-1'
# The staged live lease refuses the open-time acquire too.
vgate_assert 11 serial-contains 'goedit: lease held rc=-11'
# The raise marker is post-paint: the strip is on scanout when it prints.
vgate_assert 11 serial-contains 'goedit: banner open /host/EDIT failed rc=-1'
# `c` was the Copy Error arm — the clipboard write succeeded (u0).
vgate_assert 11 serial-contains 'goedit: banner act copy'
vgate_assert 11 serial-contains 'goedit: dirty'
vgate_assert 11 serial-contains 'goedit: save error /host/EDIT -11'
vgate_assert 11 serial-contains 'goedit: banner save /host/EDIT refused rc=-11'
vgate_assert 11 serial-contains 'goedit: banner act dismiss'
vgate_assert 11 serial-contains 'rx-goedit-banner-ok'
vgate_assert 11 serial-absent 'goedit: saved '
vgate_assert 11 serial-absent '[EXC] parking:'
vgate_assert 11 serial-absent 'exited status=139'

# The external read: the kernel clipboard must hold the strip's own text —
# the banner is the only path that could have put it there.
vgate_assert 11 python-archive tools/gate/spec-support/go-edit.pyar assert-11-python-01

# --- M121c (#2566) run 12: the '?' chord-hint overlay ----------------------
# A bare '?' keystroke opens the appkit overlay fed by the chord registry;
# Esc closes it. The markers are the serial-readable copy of the plate:
# n= is the row count (3 GOEDIT app rows + the seat's globals — the kernel
# terminal rows do not apply to a canvas window), and each `hints row`
# line is one registry row verbatim, so the content pin is the table, not
# a screenshot.
vgate_file script2-12.txt <<'EOFX'
exec GOEDIT.ELF /host/EDIT/SEED.TXT
EOFX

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
# The app's five rows (ctrl+s/z/f/g + M192g's ctrl+p quick-open — the
# undo row is M121e's) + every seat row (46 since M216d's pin/sash/space
# chords) = 51;
# NO kernel-terminal rows — this window is not a tty front-end, so
# those chords do not answer here.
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
vgate_assert 12 serial-absent '[EXC] parking:'
vgate_assert 12 serial-absent 'exited status=139'

# --- M138b (#2776) run 13: bracket match highlight + jump ------------------
# On "{abcdef}": `home` parks the caret on the `{` at offset 0 — the frame
# that status line stamps carries the `}` at offset 7 under-painted teal
# (colMatch, the pixel probe below). Ctrl-B jumps to it (`match jump
# off=7`, status col=8), a second Ctrl-B jumps back (off=0), a caret parked
# on 'a' answers the `match none` refusal, and the trailing `home` restores
# the probe frame (caret on `{`, `}` teal) so it is the one resident on the
# scanout when the snapshot fires.
# The leg boots with NO seat: under the registered tabwm seat the kernel
# skips blitting migrated (surface-backed) windows and only a
# surface-composing seat (gotabwm) carries them to the scanout — the
# document's pixels would never reach gpu_fb. Under the bare shim the
# kernel composites every window itself, so the teal cell is really there
# to stream.
# M166c: --prof= arms the heat gutter from the staged capture. The boot
# buffer is BKT.TXT — not .go — so its mapping reports mapped=0; the
# FOLD.GO leg below maps f and g.
vgate_file script-13.txt <<'EOF'
exec GOEDIT.ELF /host/EDIT/BKT.TXT --prof=/host/EDIT/HEAT.FOLDED
EOF

# The echo IS the snapshot trigger and the run's expect — no close verb:
# the window must still be up showing the probe frame when the kind-4
# stream reads gpu_fb.
vgate_file script3-13.txt <<'EOF'
echo rx-goedit-match-ok
EOF

# M166b (#2987): the fold leg runs first, then Ctrl-W drops buffer 2 and
# the bracket leg replays on BKT.TXT so the run still ends on the probe
# frame. Chords: open FOLD.GO into buffer 2, `ctrl-g,3` + ctrl-k refuses
# the string-brace (`fold none`), `ctrl-g,5` + ctrl-k folds the function
# (`fold on line=5 hidden=4`) — snap-13-1 fires on that post-present
# status while the following goto digits only repaint the bottom bar —
# `ctrl-g,7` lands inside the fold and opens it (`fold off line=5
# reason=goto`), ctrl-k refolds (caret inside -> onto the `{`), ctrl-w
# closes the clean buffer back onto BKT.TXT, and the bracket leg replays.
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
# M166b: the fold leg — the pick opens FOLD.GO into the second buffer, the
# string-brace refuses, the function folds twice (on, off via goto, on
# again) and the status carries the live count.
vgate_assert 13 serial-contains 'goedit: pick open /host/EDIT/FOLD.GO'
vgate_assert 13 serial-contains 'goedit: read /host/EDIT/FOLD.GO n=240'
vgate_assert 13 serial-contains 'goedit: buffer switch i=2/2 path=/host/EDIT/FOLD.GO'
vgate_assert 13 serial-contains 'goedit: fold none'
vgate_assert 13 serial-count 'goedit: fold on line=5 hidden=4' 2
vgate_assert 13 serial-contains 'goedit: fold off line=5 reason=goto'
vgate_assert 13 serial-contains 'goedit: status line=5/15 col=10 fold=1'
vgate_assert 13 serial-contains 'goedit: buffer switch i=1/1 path=/host/EDIT/BKT.TXT'
# M166c: the heat receipts — the boot buffer's empty mapping first
# (BKT.TXT is not .go), then FOLD.GO's: 3 profile functions, f and g
# mapped, 100 samples, main.f hottest at 80%.
vgate_assert 13 serial-contains 'goedit: heat fns=3 mapped=0 samples=100 top=main.f pct=80'
vgate_assert 13 serial-contains 'goedit: heat fns=3 mapped=2 samples=100 top=main.f pct=80'
vgate_assert 13 serial-contains 'rx-goedit-match-ok'
vgate_assert 13 serial-absent '[EXC] parking:'
vgate_assert 13 serial-absent 'exited status=139'

# The pixel probe reads the guest's own composite: --snapshot-after rides
# the kind-4 channel, so the evidence is the real 1280x720 BGRX scanout —
# no host screen-capture permission in the path. The probe does not trust
# window geometry — the teal set must be one tight 8x8-ish cell, and the
# caret's amber block (2x8) must sit exactly 7 cells (56 px) to its left
# on the same row.
# M166b: snap-13-0 is the end-of-run bracket probe frame like before.
# snap-13-1 is the mid-run folded frame: the first fold is unfolded by
# the next goto (the leg proves reason=goto), so the anchor is `end`'s
# unique col=11 status after the second fold-on, and the caret moves
# that follow repaint without touching the fold — holding folded rows
# on screen across the kind-4 round trip plus the composite lag before
# the buffer switch drops FOLD.GO.
vgate_assert 13 snapshot-archive 'snap-13-0.raw' tools/gate/spec-support/go-edit.pyar assert-13-snapshot-01

# M166b: snap-13-1 is the run's last frame — FOLD.GO folded. The probe
# works the window's own rect (32,32,512,384 like run 14): the `{...}`
# tail is the only InkMuted text in the document band, so its row is the
# fold's row. The band 10 px under it must paint the close line — a lone
# `}` of ink in the first cells — while the four 38-wide hidden lines
# would ink that same band out past x=150.
vgate_assert 13 snapshot-archive 'snap-13-1.raw' tools/gate/spec-support/go-edit.pyar assert-13-snapshot-02

# --- M149c (#2808) run 14: the -minimap column — pixels + press-to-jump ---
# GOTABWM.ELF/GOSET.ELF stage here for run 15; MINI.TXT is 60 lines of
# stepped widths (line 30 the widest) so the column's silhouette is not a
# block, THEME.TXT the two-line theme leg fixture. The armed share is ONE
# share for every leg — wm=none keeps each boot seatless now that
# GOTABWM.ELF is staged (the go-fileman idiom): run 15 execs the seat from
# the monitor instead of letting wm=gotabwm autostart answer every boot.
vgate_setup_python_archive tools/gate/spec-support/go-edit.pyar setup-05

# The leg boots with NO seat (the run 10/13 rule: the kernel composites
# every window itself, so the strip's pixels really reach gpu_fb). The
# press is one --pointer-virtio click at the row for line 30 — the window
# sits at (32,32,512,384), so guest (536,85) is window-local (504,53): x is
# inside the 16 px column at the right edge, y = chromeH+29 maps to line
# 30. `minimap line=30` and the status line's landing are the serial half;
# the snapshot probe finds the gutter band, the scaled line rows and the
# caret line's amber row.
vgate_file script-14.txt <<'EOF'
exec GOEDIT.ELF /host/EDIT/MINI.TXT -minimap
EOF

# The echo IS the snapshot trigger and the run's expect — no close verb:
# the window must still be up showing the post-click frame when the kind-4
# stream reads gpu_fb (the run 10/13 shape).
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
# The press at local (504,53) mapped to line 30 and landed the caret there —
# the status line is the same string the chrome row paints.
vgate_assert 14 serial-contains 'goedit: minimap line=30'
vgate_assert 14 serial-contains 'goedit: status line=30/61 col=1'
vgate_assert 14 serial-contains 'rx-goedit-mini-ok'
vgate_assert 14 serial-absent '[EXC] parking:'
vgate_assert 14 serial-absent 'exited status=139'

# The probe reads the guest's own composite like run 13's. The window is
# declared at (32,32,512,384), so the column's guest rect is fixed —
# x in [528,544), y in [56,416) — and the probe reads exactly that: a
# colour-only hunt cannot work here, because the gutter tone sits inside
# the dark wallpaper gradient's tolerance and the whole bottom half of
# the desktop matches (observed: 655 k px, bbox 1256x700). Inside the
# window's own band the strip is unambiguous: thousands of gutter px
# spanning the full document height, hundreds of muted line-row px, and
# the caret line's amber row (the text-area caret block is outside the
# column's x-range by construction).
vgate_assert 14 snapshot-archive 'snap-14-*.raw' tools/gate/spec-support/go-edit.pyar assert-14-snapshot-01

# --- M149c (#2808) run 15: light/dark theme follows the settings bus -----
# Under the Go seat the editor subscribes to `theme` at declare; GOSET is
# the writer (the go-wm-default run 10 shape): `theme=light` typed into it
# saves the file and publishes, the seat broadcasts to the one subscriber,
# and GOEDIT repaints — `settings repaint key=theme value=light` prints
# after that frame is on the scanout. snap-15-0 (fired at `goedit:
# present`) pins the DARK frame the boot palette painted; the alt-tab puts
# focus back on GOEDIT (GOSET took it on exec) so the following `q` lands
# in the buffer — its dirty `*` status is the run's last marker and the
# second snapshot's anchor, a full focus-flip later than the repaint.
vgate_file script-15.txt <<'EOF'
exec GOTABWM.ELF
EOF

vgate_file script2-15.txt <<'EOF'
exec GOEDIT.ELF /host/EDIT/THEME.TXT
EOF

vgate_file script3-15.txt <<'EOF'
exec GOSET.ELF
EOF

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
# The subscription receipt is the script3 gate — the seat's own subscribe
# line names the subscriber pid.
vgate_assert 15 serial-contains 'goedit: settings subscribed key=theme'
vgate_assert 15 serial-contains 'gotabwm: settings subscribe pid='
vgate_assert 15 serial-contains 'goedit: present'
vgate_assert 15 serial-contains 'exec: loaded GOSET.ELF'
vgate_assert 15 serial-contains 'goset: set theme=light'
vgate_assert 15 serial-contains 'goset: saved '
vgate_assert 15 serial-contains 'goset: settings notified key=theme'
# GOEDIT is the only theme subscriber in this leg.
vgate_assert 15 serial-contains 'gotabwm: settings broadcast key=theme listeners=1'
# The repaint receipt prints after the light frame was presented.
vgate_assert 15 serial-contains 'goedit: settings repaint key=theme value=light'
# #3348 (the WM_RPC region declare, kind 31): GOEDIT names its document
# band a txt zone at init — `goedit: regions txt` is the app's receipt,
# `gotabwm: region id=` the seat's — and the bare hover at (400,300),
# anchored on the seat's apply, picks the staged i-beam. The receipt
# prints once, after the kernel accepts the pick (the go-wm-tabs run 07
# discipline). The move must land while GOEDIT is still the only hosted
# window, so GOSET's exec is gated on `gotabwm: ptr` — the seat's own
# receipt for the hover sample — rather than the earlier subscription
# line whose GOSET win_open could beat the sample to the mirror.
vgate_assert 15 serial-contains 'goedit: regions txt'
vgate_assert 15 serial-contains 'gotabwm: region id='
vgate_assert 15 serial-contains 'gotabwm: cursor shape txt'
vgate_assert 15 serial-contains 'gotabwm: alt-tab id='
# The typed q landed in the focused GOEDIT buffer — caret stays on line 2,
# column moves to 4, the dirty flag joins the status.
vgate_assert 15 serial-contains 'goedit: status line=2/2 col=4 *'
vgate_assert 15 serial-absent '[EXC] parking:'
vgate_assert 15 serial-absent 'exited status=139'
# The publish is the persisted half: the file on the host share says light.
vgate_assert 15 share-contains SETTINGS.TXT 'theme=light'

# snap-15-0 is the pre-switch frame: the dark page fill (24,32,38) covers
# the editor's document area and light-Bg pixels are essentially absent
# (only the light-ish ink of text rows). snap-15-1 is post-repaint plus a
# focus flip and a keystroke: the SAME probe then counts the light page
# (241,245,249) in the tens of thousands — the delta is the feature.
vgate_assert 15 snapshot-archive 'snap-15-0.raw' tools/gate/spec-support/go-edit.pyar assert-15-snapshot-01

vgate_assert 15 snapshot-archive 'snap-15-1.raw' tools/gate/spec-support/go-edit.pyar assert-15-snapshot-02

# --- M153b (#2922) run 16: a .pdf save-as name exports the buffer --------
# The seed is two short lines; Ctrl-Shift-S pretypes the basename, eleven
# backspaces clear it, EXPORT.PDF goes in, and the picker's save landing is
# an export — `edit: export pdf <path> pages=1 bytes=`, never a `saved`
# line at the PDF path. The follow-up Ctrl-S then publishes the buffer to
# the ORIGINAL path with the seed's exact byte count: the export moved
# neither the session path nor the dirty flag.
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
# The session stayed on the text file: path, buffer and dirty unmoved.
vgate_assert 16 serial-contains 'goedit: saved /host/EDIT/PDFSEED.TXT n=21'
vgate_assert 16 serial-absent 'goedit: saved /host/EDIT/EXPORT.PDF'
vgate_assert 16 serial-absent 'edit: export refused'
vgate_assert 16 serial-contains 'rx-goedit-pdf-ok'
vgate_assert 16 serial-absent '[EXC] parking:'
vgate_assert 16 serial-absent 'exited status=139'

# The load-bearing assert: the share's EXPORT.PDF is a real PDF — the
# %PDF-1. header, a classic xref whose in-use offsets each land on their
# "N 0 obj" header, and the page tree's /Count is the export's one page.
vgate_assert 16 python-archive tools/gate/spec-support/go-edit.pyar assert-16-python-01

# --- M166a (#2979) run 17: the four-buffer heap budget ---------------------
# The card's memory evidence: four 256 KiB files open at once — the boot
# buffer plus three Ctrl-Shift-O picks — while HEAP.ELF joins the published
# samples. The live=/peak_pages= columns of `heap: sample` are the measured
# answer to "does the ring fit"; the asserts pin the ring reaching 4/4 and
# every file loading whole. A fifth open is never attempted here — run 09
# and the host tests own the refusals.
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
# The marker's <n> is the ring's size AT the switch: 2/2, 3/3, then 4/4.
vgate_assert 17 serial-contains 'goedit: buffer switch i=2/2 path=/host/EDIT/RG2.TXT'
vgate_assert 17 serial-contains 'goedit: buffer switch i=3/3 path=/host/EDIT/RG3.TXT'
vgate_assert 17 serial-contains 'goedit: buffer switch i=4/4 path=/host/EDIT/RG4.TXT'
vgate_assert 17 serial-contains 'heap: sample app=GOEDIT.ELF'
vgate_assert 17 serial-contains 'heap: done app=GOEDIT.ELF'
vgate_assert 17 serial-absent 'goedit: buffer full'
vgate_assert 17 serial-absent 'goedit: save error'
vgate_assert 17 serial-absent '[EXC] parking:'
vgate_assert 17 serial-absent 'exited status=139'

# --- M190d (#3239) run 18: the menubar — F10 engages File, the menu opens
# on down, and the Save row fires the same save path ctrl-s takes: the row
# receipt, the menu-open receipt, and the byte-identical publish marker.
# M192g (#3252) inserted Quick Open at File index 2 — the walk to Save is
# one row deeper (four downs, not three).
vgate_file script2-18.txt <<'EOFS'
exec GOEDIT.ELF /host/EDIT/SEED.TXT
EOFS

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
vgate_assert 18 serial-absent '[EXC] parking:'
vgate_assert 18 serial-absent 'exited status=139'

# --- M192g (#3252) run 19: the ctrl+p quick-open palette -------------------
# QO.TXT boots the editor; QO2.TXT and QO3.TXT are subtree-only
# candidates (never opened, so the buffer/recent pools cannot satisfy
# their stems). The leg: ctrl+p summons (`qopen open n=` counts every
# candidate — the walk is the EDIT/ subtree's), 'QO2' narrows to one hit
# and Enter opens it in a buffer (`buffer switch i=2/2` + the read
# marker — opens in a tab, never replaces); a second summon's 'QO3'
# hits the same way for i=3/3; a third's 'ZZZ' is the no-hit state
# (`qopen 'ZZZ' n=0`) that Escape cancels. The M107c prev-diagnostic
# chord this displaced re-homed to ctrl+comma — the live-goedit-diags
# spec drives that spelling.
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
# The summon receipt counts every candidate the walk + ring produced.
vgate_assert 19 serial-contains 'goedit: qopen open n='
# 'QO2' narrows to the one subtree file; Enter opens it in a buffer.
vgate_assert 19 serial-contains "goedit: qopen 'QO2' n=1"
vgate_assert 19 serial-contains 'goedit: qopen pick /host/EDIT/QO2.TXT'
vgate_assert 19 serial-contains 'goedit: read /host/EDIT/QO2.TXT n='
vgate_assert 19 serial-contains 'goedit: buffer switch i=2/2 path=/host/EDIT/QO2.TXT'
# Second summon, same chain for QO3 — ring slot 3.
vgate_assert 19 serial-contains "goedit: qopen 'QO3' n=1"
vgate_assert 19 serial-contains 'goedit: qopen pick /host/EDIT/QO3.TXT'
vgate_assert 19 serial-contains 'goedit: buffer switch i=3/3 path=/host/EDIT/QO3.TXT'
# The no-hit state names zero results; Escape is the cancel receipt.
vgate_assert 19 serial-contains "goedit: qopen 'ZZZ' n=0"
vgate_assert 19 serial-contains 'goedit: qopen cancel'
vgate_assert 19 serial-contains 'rx-goedit-qopen-ok'
vgate_assert 19 serial-absent '[EXC] parking:'
vgate_assert 19 serial-absent 'exited status=139'

# --- #3916 runs 20-22: format-on-save is the shipped build ---------------
# The M138b probe refused the editfmt image against exec_program_max — the
# wrong bound: a gap-layout static ELF streams past the staging buffer,
# bounded by exec_image_max (32 MiB)/elf.map_max (64 MiB). The 2,556,064
# byte image fits and execs, so the default build carries go/format and
# the named refusal is gone from the binary AND the serial.
# The card's K=3 is three tagged legs (the live-ssh-server run-04 pattern —
# vgate_repeat would triple the whole 19-run spec and re-read mutated
# seeds). Each leg opens its own 42-byte unformatted .go seed, Ctrl-S
# formats in place (one op -> `goedit: dirty`), the receipt pins the gofmt
# length (n=41), and the host assert byte-compares the canonical output.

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
    vgate_assert "$leg" serial-absent '[EXC] parking:'
    vgate_assert "$leg" serial-absent 'exited status=139'

    vgate_assert "$leg" python-archive tools/gate/spec-support/go-edit.pyar assert-leg-python-01
done

# --- #3999 run 23: document pointer editing + bounded Go syntax paint ----
# The leg boots seatless like runs 10/13/14 so the document's own pixels are
# really on gpu_fb. PTR.GO is long enough to wheel: w+2 scrolls the first two
# lines off, then a press/drag/release on the row now showing line 4 lands in
# buffer coordinates through the same row/cell geometry the painter uses.
# `down off=42` is click-to-caret at line 4 column 1; `up off=46 sel=4` is
# the four-byte drag selection. The snapshot probe reads keyword, string and
# comment colors from the window's document band.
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
# After w+2, row 1 on glass is file line 4. Its byte start is 42: the press
# parks there, and the drag release leaves caret 46 with four bytes selected.
vgate_assert 23 serial-contains 'goedit: pointer down off=42'
vgate_assert 23 serial-contains 'goedit: pointer up off=46 sel=4'
vgate_assert 23 serial-contains 'goedit: status line=4/46 col=5 sel=4'
vgate_assert 23 serial-contains 'rx-goedit-pointer-ok'
vgate_assert 23 serial-absent '[EXC] parking:'
vgate_assert 23 serial-absent 'exited status=139'

# Pixel evidence, not just serial: with scrollTop=2 the `func` keyword is row
# 0, the `"func"` literal row 1 (right of the selection), and filler comments
# fill rows below. The window is declared at (32,32,512,384), so row 0's
# glyph band is guest y [60,68) and row 1's is [70,78).
vgate_assert 23 snapshot-archive 'snap-23-*.raw' tools/gate/spec-support/go-edit.pyar assert-23-snapshot-01
