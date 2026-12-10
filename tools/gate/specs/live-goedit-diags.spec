# live-goedit-diags.spec -- GOEDIT reads build ERRORS.TXT and navigates file:line:col diagnostics across failure, fixed rebuild, clean, stale and seeded-format cases.
# Run 02 is seat-less on purpose: with tabwm up, a second sequential compile child can answer -ENOSPC because a just-exited child's slots are not reaped instantly.
# This is separate from go-edit because expensive toolchain staging must remain a prerequisite only for gates that need it.
# Previous-error is ctrl-comma because quick-open owns ctrl+p; do not restore the old chord in the leg.
# Each run ends on the program's own errors/build/saved marker, so exec-order is assert-proven.

vgate_name live-goedit-diags "issue #2320 M107c: GOEDIT navigates ERRORS.TXT file:line:col diagnostics on VZ"
vgate_share seed-virtiofs
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
tabwm
tabwm start
EOF

vgate_setup_python_archive tools/gate/spec-support/live-goedit-diags.pyar setup-01

# the jump+save workspace
# ERRORS.TXT is written AFTER main.go so the mtime order reads as a fresh build, never `stale`.
vgate_setup_python_archive tools/gate/spec-support/live-goedit-diags.pyar setup-02

# run 01: broken build -> populate -> jump -> step -> cross-file
# BFS loads a discovered package before finishing the parent imports, so ERRORS.TXT lists the
# helper row before main; the cross-file jump order depends on that.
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
vgate_assert 01 serial-contains 'goedit: errors n=2'
vgate_assert 01 serial-contains 'goedit: errors sel=2/2'
vgate_assert 01 serial-contains 'goedit: errors jump line=3 col=8'
vgate_assert 01 serial-contains 'goedit: status line=3/5 col=8'
vgate_assert 01 serial-contains 'goedit: read /host/EDBAD/helper/helper.go n='
vgate_assert 01 serial-contains 'goedit: errors jump line=1 col=9'
vgate_assert 01 serial-contains 'goedit: status line=1/3 col=9'
vgate_assert 01 serial-contains 'goedit: errors end'
vgate_assert 01 serial-absent 'goedit: errors stale'
vgate_assert 01 serial-absent 'goedit: errors dirty'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'
vgate_assert 01 share-contains 'EDBAD/.BUILD/ERRORS.TXT' 'main.go:3:8'
vgate_assert 01 share-contains 'EDBAD/.BUILD/ERRORS.TXT' 'helper.go:1:9'

# run 02: fix -> rebuild in a seat-less boot
# No tabwm here: the seat consumes the 13th EL0 slot and sequential compile children can hit
# ENOSPC before reap; live-gobuild proves seven children fit seatless.
vgate_file script-02.txt <<'EOF'
exec GOSH.ELF -c "cat /host/EDFIX/main.go > /host/EDBAD/main.go && cat /host/EDFIX/bad.go > /host/EDBAD/helper/bad.go && echo rx-edfix-ok"
EOF

vgate_file script2-02.txt <<'EOF'
exec GOBUILD.ELF /host/EDBAD
EOF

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

vgate_assert 02 python-archive tools/gate/spec-support/live-goedit-diags.pyar assert-02-python-01

# run 03: the clean build's empty list reads as `errors none`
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

# run 04: a save after the build is the `stale` refusal
# Escape must close diagnostics before editing (the panel eats document keys); save postdates
# the build, so the next Ctrl-E must answer `errors stale`.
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

# run 05: exact-column jump + format-or-refusal save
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
vgate_assert 05 serial-contains 'goedit: errors jump line=2 col=13'
vgate_assert 05 serial-contains 'goedit: status line=2/3 col=13 err=1/1'
vgate_assert 05 serial-contains 'goedit: format n=41'
vgate_assert 05 serial-contains 'goedit: saved /host/EDFMT/main.go n=41'
vgate_assert 05 serial-contains 'rx-edfmt-ok'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'

vgate_assert 05 python-archive tools/gate/spec-support/live-goedit-diags.pyar assert-05-python-01
