# live-goedit-diags.spec -- GOEDIT reads build ERRORS.TXT and navigates file:line:col diagnostics across failure, fixed rebuild, clean, stale and seeded-format cases.
# Run 02 is seat-less on purpose: with tabwm up, a second sequential compile child can answer -ENOSPC because a just-exited child's slots are not reaped instantly.
# This is separate from go-edit because expensive toolchain staging must remain a prerequisite only for gates that need it.
# Previous-error is ctrl-comma because quick-open owns ctrl+p; do not restore the old chord in the leg.
# Each run ends on the program's own errors/build/saved marker, so exec-order is assert-proven.

vgate_name live-goedit-diags "issue #2320 M107c: GOEDIT navigates ERRORS.TXT file:line:col diagnostics on VZ"
# seed-virtiofs, not seed: the stale check stats through the slot-79
# metadata backend, which refuses the custom-virtio channel outright
# (observed: stat rc=-4 on the cv share — the go-shell-polish note).
vgate_share seed-virtiofs
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
tabwm
tabwm start
EOF

vgate_setup_python_archive tools/gate/spec-support/live-goedit-diags.pyar setup-01

# --- the M138b (#2776) jump+save workspace ----------------------------------
# Run 05's own package: an unformatted main.go plus a hand-written
# .BUILD/ERRORS.TXT — no build needed, the seeded list carries one
# positioned diag (line 2, col 13 = the ')' in the unformatted signature).
# ERRORS.TXT is written AFTER main.go so the mtime order reads as a fresh
# build, never `stale`.
vgate_setup_python_archive tools/gate/spec-support/live-goedit-diags.pyar setup-02

# --- run 01: broken build -> populate -> jump -> step -> cross-file ---------
# GOBUILD fails EDBAD at the graph stage; BFS loads a discovered package
# before finishing the parent's imports, so ERRORS.TXT lists the helper row
# FIRST:
#   /host/EDBAD/helper/helper.go:1:9: package helper in dir expecting wrong
#   /host/EDBAD/main.go:3:8: cannot find package "missing" ...
# GOEDIT opens main.go, Ctrl-E loads the list (n=2), down selects the
# main.go row, Return jumps 3:8; ctrl-comma steps to the helper row — the
# cross-file jump swaps the buffer to helper.go and lands 1:9; ctrl-n
# steps back to main.go and the second ctrl-n ends on the named refusal.
vgate_file script2.txt <<'EOF'
exec GOBUILD.ELF /host/EDBAD
EOF

vgate_file script3.txt <<'EOF'
exec GOEDIT.ELF /host/EDBAD/main.go
EOF

vgate_run 01 -- \
    --screen '$RUN_DIR/screen-01' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'gobuild: FAIL' \
    --input-chords 'ctrl-e,down,return,ctrl-comma,ctrl-n,ctrl-n' \
    --input-chords-after 'goedit: present' \
    --script-expect 'goedit: errors end' --timeout 300

vgate_assert 01 serial-contains 'exec: loaded GOBUILD.ELF'
vgate_assert 01 serial-contains 'gobuild: diag /host/EDBAD/main.go:3:8: cannot find package'
vgate_assert 01 serial-contains 'gobuild: FAIL'
vgate_assert 01 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 01 serial-contains 'goedit: read /host/EDBAD/main.go n='
# Ctrl-E populated the list: two positioned diagnostics.
vgate_assert 01 serial-contains 'goedit: errors n=2'
# Down selected the main.go row; Return jumped to its 3:8.
vgate_assert 01 serial-contains 'goedit: errors sel=2/2'
vgate_assert 01 serial-contains 'goedit: errors jump line=3 col=8'
vgate_assert 01 serial-contains 'goedit: status line=3/5 col=8'
# ctrl-comma stepped to the helper row — the buffer swapped files and landed 1:9.
vgate_assert 01 serial-contains 'goedit: read /host/EDBAD/helper/helper.go n='
vgate_assert 01 serial-contains 'goedit: errors jump line=1 col=9'
vgate_assert 01 serial-contains 'goedit: status line=1/3 col=9'
# The second ctrl-n walked off the end — the named refusal is the run's tail.
vgate_assert 01 serial-contains 'goedit: errors end'
vgate_assert 01 serial-absent 'goedit: errors stale'
vgate_assert 01 serial-absent 'goedit: errors dirty'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'
# The diagnostics file is the M107a artifact the gate cross-checks.
vgate_assert 01 share-contains 'EDBAD/.BUILD/ERRORS.TXT' 'main.go:3:8'
vgate_assert 01 share-contains 'EDBAD/.BUILD/ERRORS.TXT' 'helper.go:1:9'

# --- run 02: fix -> rebuild in a seat-less boot ------------------------------
# Two observed facts shape this run. First, GOSH -c is headless — the fix
# (two cats) needs no window. Second, the seat is what spends the 13th EL0
# slot: with tabwm up, the SECOND sequential compile child spawn answers
# -ENOSPC — the just-exited first child's slots are not reaped fast enough
# (twice observed: rc=-5 both nested and direct). live-gobuild proves seven
# sequential children fit when no seat is up, so the fix+rebuild run drops
# tabwm entirely and keeps the editor legs to the runs that need it.
vgate_file script-02.txt <<'EOF'
exec GOSH.ELF -c "cat /host/EDFIX/main.go > /host/EDBAD/main.go && cat /host/EDFIX/bad.go > /host/EDBAD/helper/bad.go && echo rx-edfix-ok"
EOF

vgate_file script2-02.txt <<'EOF'
exec GOBUILD.ELF /host/EDBAD
EOF

# warm-cold: 02 (f) run 03 reads the share fixes this leg publishes
#   ('the share persists across the spec's boots') — converting 02
#   would wall its writes inside a private clone and starve 03
#   (M131d #2641, ADR 0059 D7(f))
vgate_run 02 -- \
    --script '$RUN_DIR/script-02.txt' \
    --script2 '$RUN_DIR/script2-02.txt' \
    --script2-after 'rx-edfix-ok' \
    --script-expect 'gobuild: build OK' --timeout 600

vgate_assert 02 serial-contains 'exec: loaded GOSH.ELF'
vgate_assert 02 serial-contains 'exec: loaded GOBUILD.ELF'
vgate_assert 02 serial-contains 'gobuild: compile helper GOCMDCOMPILE.ELF status=0'
vgate_assert 02 serial-contains 'gobuild: compile main GOCMDCOMPILE.ELF status=0'
vgate_assert 02 serial-contains 'gobuild: link GOCMDLINK.ELF status=0'
vgate_assert 02 serial-contains 'gobuild: build OK -> /host/EDBAD/EDBAD.ELF'
vgate_assert 02 serial-absent 'gobuild: FAIL'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'

# The clean build's ERRORS.TXT: exists, zero bytes — and the fixed sources
# landed where the cats wrote them (host-side proof the fix published).
vgate_assert 02 python-archive tools/gate/spec-support/live-goedit-diags.pyar assert-02-python-01

# --- run 03: the clean build's empty list reads as `errors none` ------------
# The share persists across the spec's boots (the live-gobuild precedent:
# run 02 there executes run 01's product), so this boot's GOEDIT reads the
# ERRORS.TXT run 02's rebuild left — empty, so Ctrl-E answers `none`. That
# is the card's "errors clear on successful build".
vgate_file script2-03.txt <<'EOF'
exec GOEDIT.ELF /host/EDBAD/main.go
EOF

vgate_run 03 -- \
    --screen '$RUN_DIR/screen-03' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2-03.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --input-chords 'ctrl-e' \
    --input-chords-after 'goedit: present' \
    --script-expect 'goedit: errors none' --timeout 240

vgate_assert 03 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 03 serial-contains 'goedit: read /host/EDBAD/main.go n='
vgate_assert 03 serial-contains 'goedit: errors none'
vgate_assert 03 serial-absent 'goedit: errors n='
vgate_assert 03 serial-absent 'goedit: errors jump'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'

# --- run 04: a save after the build is the `stale` refusal ------------------
# EDSTALE fails with one positioned diag; GOEDIT lists it, Escape closes the
# panel back to the document (the panel eats document keys while open —
# observed: an unclosed panel swallowed the 'x'), 'x' + ctrl-s publishes the
# buffer — the file's mtime now postdates the build — and the next Ctrl-E
# answers `errors stale`: a stale error list never shows for a file saved
# since.
vgate_file script2-04.txt <<'EOF'
exec GOBUILD.ELF /host/EDSTALE
EOF

vgate_file script3-04.txt <<'EOF'
exec GOEDIT.ELF /host/EDSTALE/main.go
EOF

vgate_run 04 -- \
    --screen '$RUN_DIR/screen-04' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2-04.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --script3 '$RUN_DIR/script3-04.txt' \
    --script3-after 'gobuild: FAIL' \
    --input-chords 'ctrl-e,escape,x,ctrl-s,escape,ctrl-e' \
    --input-chords-after 'goedit: present' \
    --script-expect 'goedit: errors stale' --timeout 300

vgate_assert 04 serial-contains 'gobuild: FAIL'
vgate_assert 04 serial-contains 'goedit: errors n=1'
vgate_assert 04 serial-contains 'goedit: saved /host/EDSTALE/main.go'
vgate_assert 04 serial-contains 'goedit: errors stale'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'

# --- M138b (#2776) run 05: exact-column jump + format-or-refusal save ------
# The seeded EDFMT list carries one positioned diag; ctrl-n (the editor's
# own next-diagnostic chord — GOEDIT's keymap, not the registry's) loads
# and jumps straight to line 2 col 13 — the ')' in the unformatted
# signature — and the status line carries the new `err=1/1` count with the
# landing column. Ctrl-S then runs format-on-save: the probe-measured
# build has no go/format (the image would exceed exec_program_max), so
# the save prints the card's named refusal and publishes the buffer
# verbatim — the python assert checks the bytes against whichever path
# the binary actually took, so the leg stays honest if a future cap bump
# ships the `editfmt` build.
vgate_file script2-05.txt <<'EOF'
exec GOEDIT.ELF /host/EDFMT/main.go
EOF

vgate_file script3-05.txt <<'EOF'
dui close 2
echo rx-edfmt-ok
EOF

vgate_run 05 -- \
    --screen '$RUN_DIR/screen-05' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2-05.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --input-chords 'ctrl-n,ctrl-s' \
    --input-chords-after 'goedit: present' \
    --script3 '$RUN_DIR/script3-05.txt' \
    --script3-after 'goedit: saved ' \
    --script-expect 'rx-edfmt-ok' --timeout 300

vgate_assert 05 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 05 serial-contains 'goedit: read /host/EDFMT/main.go n=42'
vgate_assert 05 serial-contains 'goedit: errors n=1'
# The jump lands on the diagnostic's exact column: ')' at 2:13.
vgate_assert 05 serial-contains 'goedit: errors jump line=2 col=13'
# The buffer counts the trailing newline's empty tail as a third line, so
# the landing status reads 2/3, not 2/2.
vgate_assert 05 serial-contains 'goedit: status line=2/3 col=13 err=1/1'
# #3916: go/format ships in the default build (the probe's exec_program_max
# bound was stale — a gap-layout ELF streams), so Ctrl-S takes the format
# receipt and the published bytes are the gofmt output.
vgate_assert 05 serial-contains 'goedit: format n=41'
vgate_assert 05 serial-contains 'goedit: saved /host/EDFMT/main.go n=41'
vgate_assert 05 serial-contains 'rx-edfmt-ok'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'

# The bytes on the share decide which path the save took and require the
# matching one: the refusal leaves the seed verbatim, a real go/format
# leaves the gofmt output — anything else fails.
vgate_assert 05 python-archive tools/gate/spec-support/live-goedit-diags.pyar assert-05-python-01
