# go-sheet.spec -- class-B gate for the Go spreadsheet: recalculation/errors, CSV projection, clipboard, seat state, v2 menus/undo/format and native workbooks.
# Cell evidence is decoded bit-exact from BGRX scanout glyphs; v2 probes use row origin 152+20r, not the pre-menu 124+20r.
# The runner chord table cannot spell parentheses; `[` and `]` are deliberate aliases, so `=sum[a1:a2]` is the gate spelling.
# vgate_repeat reuses the armed share, so legs must be iteration-safe and export legs remove stale targets before byte-compare.
# Clipboard legs need CAP_CLIPBOARD (`exec -u0`); clip-too-large is a named refusal, not a partial copy.
# Native workbook assertions preserve raw formulas and prove corrupt input refuses whole without half-replacing the open document.

vgate_name go-sheet "issues #2789/#2790/#2791/#4104 M142+M224b: a Go spreadsheet recalculates and refuses cycles, keeps CSV as explicit projection, round-trips native workbooks with raw formulas, and refuses corrupt workbooks whole"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 3

vgate_file script.txt <<'EOF'
exec GOSHEET.ELF
EOF

vgate_file script3.txt <<'EOF'
echo rx-gosheet-01
EOF

vgate_file script3-02.txt <<'EOF'
echo rx-gosheet-02
EOF

vgate_setup_python_archive tools/gate/spec-support/go-sheet.pyar setup-01

# run 01: values, a SUM, and the recalculation leg
vgate_run 01 -- \
    --screen '$RUN_DIR/screen-01' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-01' \
    --script '$RUN_DIR/script.txt' \
    --input-chords '2,return,down,3,return,up,right,=,s,u,m,[,a,1,:,a,2,],return,left,1,0,return,right,right' \
    --input-chords-after 'gosheet: present' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'gosheet: recalc B1 -> 13' \
    --script3-delay 20 \
    --snapshot-after 'rx-gosheet-01' \
    --script-expect 'rx-gosheet-01' --timeout 300

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'exec: loaded GOSHEET.ELF'
vgate_assert 01 serial-contains 'gosheet: open id='
vgate_assert 01 serial-contains 'gosheet: declare refused'
vgate_assert 01 serial-contains 'gosheet: present'
vgate_assert 01 serial-contains "gosheet: set A1 := '2' -> 2"
vgate_assert 01 serial-contains "gosheet: set A2 := '3' -> 3"
vgate_assert 01 serial-contains "gosheet: set B1 := '=sum[a1:a2]' -> 5"
vgate_assert 01 serial-contains "gosheet: set A1 := '10' -> 10"
vgate_assert 01 serial-contains 'gosheet: recalc B1 -> 13'
vgate_assert 01 serial-contains 'rx-gosheet-01'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'

vgate_assert 01 snapshot-archive 'snap-01-*.raw' tools/gate/spec-support/go-sheet.pyar assert-01-snapshot-01

# run 02: the cycle refusal + the other three error codes
vgate_run 02 -- \
    --screen '$RUN_DIR/screen-02' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-02' \
    --script '$RUN_DIR/script.txt' \
    --input-chords '=,b,1,return,right,=,a,1,return,right,=,1,/,0,return,right,=,z,z,1,return,right,=,f,o,o,return' \
    --input-chords-after 'gosheet: present' \
    --script3 '$RUN_DIR/script3-02.txt' \
    --script3-after "gosheet: set E1 := '=foo' -> #PARSE" \
    --script3-delay 20 \
    --snapshot-after 'rx-gosheet-02' \
    --script-expect 'rx-gosheet-02' --timeout 300

vgate_assert 02 serial-contains 'exec: loaded GOSHEET.ELF'
vgate_assert 02 serial-contains 'gosheet: open id='
vgate_assert 02 serial-contains 'gosheet: declare refused'
vgate_assert 02 serial-contains 'gosheet: present'
vgate_assert 02 serial-contains "gosheet: set A1 := '=b1' -> 0"
vgate_assert 02 serial-contains "gosheet: set B1 := '=a1' -> #CYCLE"
vgate_assert 02 serial-contains 'gosheet: recalc A1 -> #CYCLE'
vgate_assert 02 serial-contains 'gosheet: cycle A1,B1'
vgate_assert 02 serial-contains "gosheet: set C1 := '=1/0' -> #DIV/0"
vgate_assert 02 serial-contains "gosheet: set D1 := '=zz1' -> #REF"
vgate_assert 02 serial-contains "gosheet: set E1 := '=foo' -> #PARSE"
vgate_assert 02 serial-contains 'rx-gosheet-02'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'

vgate_assert 02 snapshot-archive 'snap-02-*.raw' tools/gate/spec-support/go-sheet.pyar assert-02-snapshot-01

vgate_file script-03.txt <<'EOF'
clip '7,"e,f",9'
exec -u0 GOSHEET.ELF
EOF

vgate_file script3-03.txt <<'EOF'
clip
echo rx-gosheet-03
EOF

vgate_run 03 -- \
    --screen '$RUN_DIR/screen-03' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-03' \
    --script '$RUN_DIR/script-03.txt' \
    --input-chords 'ctrl-v,escape,home,ctrl-shift-m,right,ctrl-c' \
    --input-chords-after 'gosheet: present' \
    --script3 '$RUN_DIR/script3-03.txt' \
    --script3-after 'gosheet: copy ' \
    --script3-delay 20 \
    --snapshot-after 'rx-gosheet-03' \
    --script-expect 'rx-gosheet-03' --timeout 300

vgate_assert 03 serial-contains 'clip: stored 9 bytes'
vgate_assert 03 serial-contains 'exec: loaded GOSHEET.ELF'
vgate_assert 03 serial-contains 'gosheet: declare refused'
vgate_assert 03 serial-contains 'gosheet: present'
vgate_assert 03 serial-contains 'gosheet: paste n=3'
vgate_assert 03 serial-contains 'gosheet: sel A1:C1'
vgate_assert 03 serial-contains 'gosheet: mark off'
vgate_assert 03 serial-contains 'gosheet: mark A1'
vgate_assert 03 serial-contains 'gosheet: copy A1:B1 n=9'

vgate_assert 03 serial-contains 'clip: 7,"e,f"'
vgate_assert 03 serial-contains 'rx-gosheet-03'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'

vgate_assert 03 snapshot-archive 'snap-03-*.raw' tools/gate/spec-support/go-sheet.pyar assert-03-snapshot-01

# run 04: FilePicker open -> CSV import
vgate_file script-04.txt <<'EOF'
exec GOSHEET.ELF
EOF

vgate_file script3-04.txt <<'EOF'
echo rx-gosheet-04
EOF

vgate_run 04 -- \
    --screen '$RUN_DIR/screen-04' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-04' \
    --script '$RUN_DIR/script-04.txt' \
    --input-chords 'ctrl-o' \
    --input-chords-after 'gosheet: present' \
    --input-string 'SMALL.CSV
' \
    --input-string-after 'gosheet: pick open' \
    --script3 '$RUN_DIR/script3-04.txt' \
    --script3-after 'gosheet: import ' \
    --script3-delay 20 \
    --snapshot-after 'rx-gosheet-04' \
    --script-expect 'rx-gosheet-04' --timeout 300

vgate_assert 04 serial-contains 'exec: loaded GOSHEET.ELF'
vgate_assert 04 serial-contains 'gosheet: present'
vgate_assert 04 serial-contains 'gosheet: pick open'
vgate_assert 04 serial-contains 'gosheet: pick open /host/SMALL.CSV'
vgate_assert 04 serial-contains 'gosheet: import /host/SMALL.CSV cells=3 rows=1'
vgate_assert 04 serial-contains 'rx-gosheet-04'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'

vgate_assert 04 snapshot-archive 'snap-04-*.raw' tools/gate/spec-support/go-sheet.pyar assert-04-snapshot-01

# run 05: oversized copy refusal + FilePicker export
vgate_file script-05.txt <<'EOF'
vf rm OUT.CSV
exec -u0 GOSHEET.ELF /host/BIG.CSV
EOF

vgate_file script3-05.txt <<'EOF'
echo rx-gosheet-05
EOF

vgate_run 05 -- \
    --screen '$RUN_DIR/screen-05' \
    --via-virtio \
    --script '$RUN_DIR/script-05.txt' \
    --input-chords 'ctrl-a,ctrl-c,ctrl-e' \
    --input-chords-after 'gosheet: present' \
    --input-string 'OUT.CSV
' \
    --input-string-after 'gosheet: pick save' \
    --script3 '$RUN_DIR/script3-05.txt' \
    --script3-after 'gosheet: export ' \
    --script-expect 'rx-gosheet-05' --timeout 300

vgate_assert 05 serial-contains 'exec: loaded GOSHEET.ELF'
vgate_assert 05 serial-contains 'gosheet: import /host/BIG.CSV cells=256 rows=32'
vgate_assert 05 serial-contains 'gosheet: sel A1:H32'
vgate_assert 05 serial-contains 'gosheet: copy clip-too-large'
vgate_assert 05 serial-contains 'gosheet: pick save /host/OUT.CSV'
vgate_assert 05 serial-contains 'gosheet: export /host/OUT.CSV n=1232'
vgate_assert 05 serial-contains 'rx-gosheet-05'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'

vgate_assert 05 python-archive tools/gate/spec-support/go-sheet.pyar assert-05-python-01

# run 06: save_state through close + reopen (the seat leg)
vgate_file script-06.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
wm
exec GOTABWM.ELF
EOF

vgate_file script2-06.txt <<'EOF'
dui focus 0
exec GOSHEET.ELF
EOF

vgate_file script3-06.txt <<'EOF'
echo rx-gosheet-06
EOF

vgate_run 06 -- \
    --screen '$RUN_DIR/screen-06' \
    --via-virtio \
    --script '$RUN_DIR/script-06.txt' \
    --script2 '$RUN_DIR/script2-06.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords '5,return,down,=,a,1,+,a,1,return,right,end,pagedown,ctrl-shift-w,ctrl-shift-t' \
    --input-chords-after 'gosheet: present' \
    --script3 '$RUN_DIR/script3-06.txt' \
    --script3-after 'gosheet: state restored ' \
    --script-expect 'rx-gosheet-06' --timeout 300

vgate_assert 06 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 06 serial-contains 'exec: loaded GOSHEET.ELF'
vgate_assert 06 serial-contains 'gosheet: declare accepted'
vgate_assert 06 serial-contains "gosheet: set A1 := '5' -> 5"
vgate_assert 06 serial-contains "gosheet: set A2 := '=a1+a1' -> 10"
vgate_assert 06 serial-contains 'gotabwm: state ask id='
vgate_assert 06 serial-contains 'gosheet: state saved n='
vgate_assert 06 serial-contains 'gotabwm: state save id='
vgate_assert 06 serial-contains 'gotabwm: tab close id='
vgate_assert 06 serial-contains 'gosheet: close'
vgate_assert 06 serial-contains 'gosheet OK'
vgate_assert 06 serial-contains 'gotabwm: reopen GOSHEET.ELF'
vgate_assert 06 serial-contains 'rx-gosheet-06'
vgate_assert 06 serial-absent 'gosheet: state stale'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 serial-absent 'exited status=139'

vgate_assert 06 python-archive tools/gate/spec-support/go-sheet.pyar assert-06-python-01

# run 07: the acceptance journey
# `vf rm ACC.CSV` prevents a leftover export masking a missing write. script2 waits for `gosheet:
# export ` because the temp+rename seals the file before that marker.
vgate_file script-07.txt <<'EOF'
vf rm ACC.CSV
exec GOSHEET.ELF
EOF

vgate_file script2-07.txt <<'EOF'
exec GOEDIT.ELF /host/ACC.CSV
EOF

vgate_file script3-07.txt <<'EOF'
echo rx-gosheet-07
EOF

vgate_run 07 -- \
    --screen '$RUN_DIR/screen-07' \
    --via-virtio \
    --script '$RUN_DIR/script-07.txt' \
    --input-chords '7,return,right,=,a,1,+,a,1,return,right,h,i,comma,t,h,e,r,e,return,left,left,down,d,o,n,e,return,ctrl-e' \
    --input-chords-after 'gosheet: present' \
    --input-string 'ACC.CSV
' \
    --input-string-after 'gosheet: pick save' \
    --script2 '$RUN_DIR/script2-07.txt' \
    --script2-after 'gosheet: export ' \
    --script3 '$RUN_DIR/script3-07.txt' \
    --script3-after 'goedit: read /host/ACC.CSV' \
    --script-expect 'rx-gosheet-07' --timeout 300

vgate_assert 07 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 07 serial-contains 'exec: loaded GOSHEET.ELF'
vgate_assert 07 serial-contains 'gosheet: declare refused'
vgate_assert 07 serial-contains 'gosheet: present'
vgate_assert 07 serial-contains "gosheet: set A1 := '7' -> 7"
vgate_assert 07 serial-contains "gosheet: set B1 := '=a1+a1' -> 14"
vgate_assert 07 serial-contains "gosheet: set C1 := 'hi,there' -> hi,there"
vgate_assert 07 serial-contains "gosheet: set A2 := 'done' -> done"
vgate_assert 07 serial-contains 'gosheet: pick save'
vgate_assert 07 serial-contains 'gosheet: pick save /host/ACC.CSV'
vgate_assert 07 serial-contains 'gosheet: export /host/ACC.CSV n=25'
vgate_assert 07 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 07 serial-contains 'goedit: declare refused'
vgate_assert 07 serial-contains 'goedit: read /host/ACC.CSV n=25'
vgate_assert 07 serial-contains 'goedit: present'
vgate_assert 07 serial-contains 'rx-gosheet-07'
vgate_assert 07 serial-absent '[EXC] parking:'
vgate_assert 07 serial-absent 'exited status=139'

vgate_assert 07 python-archive tools/gate/spec-support/go-sheet.pyar assert-07-python-01

# run 08: fill series, seat undo, column formats
vgate_file script-08.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm SNAPSHOT.BUNDLE
wm
exec GOTABWM.ELF
EOF

vgate_file script2-08.txt <<'EOF'
dui focus 0
exec GOSHEET.ELF
EOF

vgate_file script3-08.txt <<'EOF'
echo rx-gosheet-08
EOF

vgate_run 08 -- \
    --screen '$RUN_DIR/screen-08' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-08' \
    --script '$RUN_DIR/script-08.txt' \
    --script2 '$RUN_DIR/script2-08.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'right,.,5,return,left,1,return,down,2,return,up,ctrl-shift-m,down,down,down,down,down,down,down,down,down,f10,down,down,down,return,ctrl-z,escape,home,up,up,up,up,up,up,up,up,up,right,f10,right,down,down,down,down,return,ctrl-shift-s' \
    --input-chords-after 'gosheet: present' \
    --script3 '$RUN_DIR/script3-08.txt' \
    --script3-after 'gotabwm: snapshot saved ' \
    --script3-delay 20 \
    --snapshot-after 'rx-gosheet-08' \
    --script-expect 'rx-gosheet-08' --timeout 300

vgate_assert 08 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 08 serial-contains 'exec: loaded GOSHEET.ELF'
vgate_assert 08 serial-contains 'gosheet: declare accepted'
vgate_assert 08 serial-contains "gosheet: set B1 := '.5' -> 0.5"
vgate_assert 08 serial-contains "gosheet: set A1 := '1' -> 1"
vgate_assert 08 serial-contains "gosheet: set A2 := '2' -> 2"
vgate_assert 08 serial-contains 'gosheet: mark A1'

vgate_assert 08 serial-contains 'gosheet: fill series A1:A10 n=8'
vgate_assert 08 serial-contains "gosheet: set A10 := '10' -> 10"

vgate_assert 08 serial-contains 'gosheet: undo cells=8 fmts=0'
vgate_assert 08 serial-contains 'gosheet: clear A10'
vgate_assert 08 serial-contains 'gosheet: fmt percent cols=B'

vgate_assert 08 serial-contains 'gotabwm: state ask id='
vgate_assert 08 serial-contains 'gosheet: state saved n='
vgate_assert 08 serial-contains 'gotabwm: state save id='
vgate_assert 08 serial-contains 'gotabwm: snapshot saved '
vgate_assert 08 serial-contains 'rx-gosheet-08'
vgate_assert 08 serial-absent '[EXC] parking:'
vgate_assert 08 serial-absent 'exited status=139'

vgate_assert 08 snapshot-archive 'snap-08-*.raw' tools/gate/spec-support/go-sheet.pyar assert-08-snapshot-01

# run 09: the second boot restores values AND formats
# A fresh boot on the share run 08 left: the seat loads SESSION.TABS, re-execs GOSHEET.ELF, and
# the v2 blob restores the three cells (A1=1, A2=2, B1=0.5 — A3..A10 stayed undone) plus column
# B's percent format.
vgate_file script-09.txt <<'EOF'
set GOMAXPROCS=1
vf rm SNAPSHOT.BUNDLE
wm
exec GOTABWM.ELF
EOF

vgate_file script3-09.txt <<'EOF'
echo rx-gosheet-09
EOF

vgate_run 09 -- \
    --screen '$RUN_DIR/screen-09' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-09' \
    --script '$RUN_DIR/script-09.txt' \
    --script3 '$RUN_DIR/script3-09.txt' \
    --script3-after 'gosheet: state restored ' \
    --script3-delay 20 \
    --snapshot-after 'rx-gosheet-09' \
    --script-expect 'rx-gosheet-09' --timeout 300

vgate_assert 09 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 09 serial-contains 'gotabwm: registered'
vgate_assert 09 serial-contains 'gotabwm: session load n=1'
vgate_assert 09 serial-contains 'gotabwm: session exec GOSHEET.ELF'
vgate_assert 09 serial-contains 'gosheet: declare accepted'
vgate_assert 09 serial-contains 'gotabwm: state restore id='
vgate_assert 09 serial-contains 'gosheet: state restored cells=3 sel=B1'
vgate_assert 09 serial-contains 'fmts=1'
vgate_assert 09 serial-contains 'rx-gosheet-09'
vgate_assert 09 serial-absent 'gosheet: state stale'
vgate_assert 09 serial-absent '[EXC] parking:'
vgate_assert 09 serial-absent 'exited status=139'

# Same full-viewport geometry as run 08: values restored (A1='1', A2='2', A10 empty) and column B
# back at percent — '50%', not '0.5'.
vgate_assert 09 snapshot-archive 'snap-09-*.raw' tools/gate/spec-support/go-sheet.pyar assert-08-snapshot-01

# run 10: native workbook save/load
# The file is deleted before exec every iteration, so the picker cannot silently reuse a stale
# artifact. ctrl-s is the native document verb; CSV export remains ctrl-e in runs 05/07.
vgate_file script-10.txt <<'EOF'
vf rm RT.SHEET
exec GOSHEET.ELF
EOF

vgate_file script3-10.txt <<'EOF'
echo rx-gosheet-10
EOF

vgate_run 10 -- \
    --screen '$RUN_DIR/screen-10' \
    --via-virtio \
    --script '$RUN_DIR/script-10.txt' \
    --input-chords '2,return,right,=,a,1,+,a,1,return,right,=,b,1,+,a,1,return,ctrl-s' \
    --input-chords-after 'gosheet: present' \
    --input-string 'RT.SHEET
' \
    --input-string-after 'gosheet: pick save' \
    --script3 '$RUN_DIR/script3-10.txt' \
    --script3-after 'gosheet: workbook save /host/RT.SHEET' \
    --script-expect 'rx-gosheet-10' --timeout 300

vgate_assert 10 serial-contains 'exec: loaded GOSHEET.ELF'
vgate_assert 10 serial-contains 'gosheet: present'
vgate_assert 10 serial-contains "gosheet: set A1 := '2' -> 2"
vgate_assert 10 serial-contains "gosheet: set B1 := '=a1+a1' -> 4"
vgate_assert 10 serial-contains "gosheet: set C1 := '=b1+a1' -> 6"
vgate_assert 10 serial-contains 'gosheet: dirty'
vgate_assert 10 serial-contains 'gosheet: pick save /host/RT.SHEET'
vgate_assert 10 serial-contains 'gosheet: workbook save /host/RT.SHEET n='
vgate_assert 10 serial-contains 'gosheet: clean'
vgate_assert 10 serial-contains 'rx-gosheet-10'
vgate_assert 10 serial-absent '[EXC] parking:'
vgate_assert 10 serial-absent 'exited status=139'

vgate_assert 10 share-contains 'RT.SHEET' '=a1+a1'
vgate_assert 10 share-contains 'RT.SHEET' '=b1+a1'

# run 11: relaunch, open, same raw formulas + recalculated values
vgate_file script-11.txt <<'EOF'
exec GOSHEET.ELF
EOF

vgate_file script3-11.txt <<'EOF'
echo rx-gosheet-11
EOF

vgate_run 11 -- \
    --screen '$RUN_DIR/screen-11' \
    --via-virtio \
    --script '$RUN_DIR/script-11.txt' \
    --input-chords 'ctrl-o' \
    --input-chords-after 'gosheet: present' \
    --input-string 'RT.SHEET
' \
    --input-string-after 'gosheet: pick open' \
    --script3 '$RUN_DIR/script3-11.txt' \
    --script3-after 'gosheet: workbook formulas n=2' \
    --script-expect 'rx-gosheet-11' --timeout 300

vgate_assert 11 serial-contains 'exec: loaded GOSHEET.ELF'
vgate_assert 11 serial-contains 'gosheet: present'
vgate_assert 11 serial-contains 'gosheet: pick open /host/RT.SHEET'
vgate_assert 11 serial-contains 'gosheet: workbook open /host/RT.SHEET cells=3 fmts=0'
vgate_assert 11 serial-contains "gosheet: workbook formulas n=2 B1='=a1+a1'->4 C1='=b1+a1'->6"
vgate_assert 11 serial-contains 'rx-gosheet-11'
vgate_assert 11 serial-absent 'gosheet: workbook open refused'
vgate_assert 11 serial-absent '[EXC] parking:'
vgate_assert 11 serial-absent 'exited status=139'

# run 12: corrupt workbook refusal is whole-file atomic
vgate_file script-12.txt <<'EOF'
echo not-a-workbook > BAD.SHEET
exec GOSHEET.ELF /host/RT.SHEET
EOF

vgate_file script3-12.txt <<'EOF'
echo rx-gosheet-12
EOF

vgate_run 12 -- \
    --screen '$RUN_DIR/screen-12' \
    --via-virtio \
    --script '$RUN_DIR/script-12.txt' \
    --input-chords 'ctrl-o' \
    --input-chords-after 'gosheet: present' \
    --input-string 'BAD.SHEET
' \
    --input-string-after 'gosheet: pick open' \
    --input-chords2 'left,left,3,return' \
    --input-chords2-after 'gosheet: workbook open refused bad_magic' \
    --script3 '$RUN_DIR/script3-12.txt' \
    --script3-after 'gosheet: recalc C1 -> 9' \
    --script-expect 'rx-gosheet-12' --timeout 300

vgate_assert 12 serial-contains 'exec: loaded GOSHEET.ELF'
vgate_assert 12 serial-contains 'gosheet: workbook open /host/RT.SHEET cells=3 fmts=0'
vgate_assert 12 serial-contains "gosheet: workbook formulas n=2 B1='=a1+a1'->4 C1='=b1+a1'->6"
vgate_assert 12 serial-contains 'gosheet: pick open /host/BAD.SHEET'
vgate_assert 12 serial-contains 'gosheet: workbook open refused bad_magic'
vgate_assert 12 serial-contains "gosheet: set A1 := '3' -> 3"
vgate_assert 12 serial-contains 'gosheet: recalc B1 -> 6'
vgate_assert 12 serial-contains 'gosheet: recalc C1 -> 9'
vgate_assert 12 serial-contains 'rx-gosheet-12'
vgate_assert 12 serial-absent 'gosheet: workbook open /host/BAD.SHEET'
vgate_assert 12 serial-absent '[EXC] parking:'
vgate_assert 12 serial-absent 'exited status=139'
