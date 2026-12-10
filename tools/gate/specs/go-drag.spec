# go-drag.spec — real-pointer drag-and-drop from GOFILES into accepting apps on a live seat.
# Shape follows the go-wm-tabs sash-drag boot: wm=none plus explicit GOTABWM, two clients,
# split panes, then a virtio `d/move/u` gesture; never synthetic app input.
# Geometry is load-bearing: SplitVert has no sash gutter, windows start below RailHeight=22,
# and the row/pane coordinates in the run scripts assume that mapping.
# Extra held moves between arming motion and release give the synchronous BeginDrag RPC time;
# do not optimize them away.
# Once BeginDrag acks, the seat owns subsequent samples; pre-arm samples remain ?1002 reports
# to the pressed window.
# exec-order: assert-proven — each run ends on guest `gofiles: drag end delivered`.

vgate_name go-drag "M124a-2 #2677: GOFILES drags a file onto GOEDIT (text/plain splice) and GOVIEW (image/png decode) through the seat's drag session; #3706: NOTE takes a text/plain drop through its opens=text row"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script-01.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
wm
exec GOTABWM.ELF
EOF

# The second app's exec is sequenced after `gofiles: ready` so GOFILES deterministically owns tab
# 0. Focus GOFILES before the split: the focused tab takes child A (left/top) and the next
# unplaced tab takes B.
vgate_file script2-01.txt <<'EOF'
dui focus 0
exec GOFILES.ELF /host/DRAG
EOF

vgate_file script3-01.txt <<'EOF'
exec GOEDIT.ELF
EOF

vgate_file script-02.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
wm
exec GOTABWM.ELF
EOF

vgate_file script2-02.txt <<'EOF'
dui focus 0
exec GOFILES.ELF /host/DRAG
EOF

vgate_file script3-02.txt <<'EOF'
exec GOVIEW.ELF
EOF

vgate_setup_python_archive tools/gate/spec-support/go-drag.pyar setup-01

# run 01: text/plain onto GOEDIT
vgate_run 01 -- \
    --screen '$RUN_DIR/drag-edit-screen' \
    --via-virtio \
    --script '$RUN_DIR/script-01.txt' \
    --script2 '$RUN_DIR/script2-01.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-1,ctrl-shift-v' \
    --input-chords-after 'gotabwm: rail n=2' \
    --pointer-virtio '40,84,d;200,222;320,262;480,302;900,382,u' \
    --pointer-virtio-after 'gotabwm: split v' \
    --script3 '$RUN_DIR/script3-01.txt' \
    --script3-after 'gofiles: ready' \
    --script-expect 'gofiles: drag end delivered' --timeout 300

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 01 serial-contains 'gotabwm: registered'
vgate_assert 01 serial-contains 'gotabwm: settings wm=none'
vgate_assert 01 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 01 serial-contains 'gofiles: declare accepted'
vgate_assert 01 serial-contains 'gofiles: list /host/DRAG n=2'
vgate_assert 01 serial-contains 'gofiles: entry NOTE.TXT file'
vgate_assert 01 serial-contains 'gofiles: entry PIC.PNG file'
vgate_assert 01 serial-contains 'gofiles: ready'
vgate_assert 01 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 01 serial-contains 'goedit: present'

vgate_assert 01 serial-contains 'gotabwm: split v'
vgate_assert 01 serial-contains 'x=640 y=22 w=640 h=670'

vgate_assert 01 serial-contains 'gofiles: drag arm NOTE.TXT text/plain len=8'
vgate_assert 01 serial-contains 'gotabwm: drag arm id='
vgate_assert 01 serial-contains ' mime=text/plain len=8'

vgate_assert 01 serial-contains 'gotabwm: drag over id='
vgate_assert 01 serial-contains 'accept=1'

vgate_assert 01 serial-contains 'gotabwm: cursor shape no'
vgate_assert 01 serial-contains 'gotabwm: drag drop id='
vgate_assert 01 serial-contains ' mime=text/plain'

vgate_assert 01 serial-contains 'goedit: drop text/plain n=8'
vgate_assert 01 serial-contains 'gofiles: drag end delivered win='

# The refusals that must NOT happen: no arm refusal, no cancel, no app-side refusal marker, no
# pended open firing as a second click (the gesture stole it — `open file` would mean releaseClick
# ran openSel).
vgate_assert 01 serial-absent 'gotabwm: drag refuse'
vgate_assert 01 serial-absent 'gotabwm: drag cancel'
vgate_assert 01 serial-absent 'gofiles: drag refused'
vgate_assert 01 serial-absent 'gofiles: open file NOTE.TXT'
vgate_assert 01 serial-absent 'goedit: drop no-payload'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'

# Ordering contract: seat markers order arm -> drop; the target Seq=0 notice precedes the drop
# and the source Seq=1 receipt follows it. Splice vs receipt ordering is not a contract because
# each app drains its own queue independently.
vgate_assert 01 python-archive tools/gate/spec-support/go-drag.pyar assert-01-python-01

# run 02: image/png onto GOVIEW
vgate_run 02 -- \
    --screen '$RUN_DIR/drag-view-screen' \
    --via-virtio \
    --script '$RUN_DIR/script-02.txt' \
    --script2 '$RUN_DIR/script2-02.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-1,ctrl-shift-v' \
    --input-chords-after 'gotabwm: rail n=2' \
    --pointer-virtio '40,100,d;200,222;320,262;480,302;900,382,u' \
    --pointer-virtio-after 'gotabwm: split v' \
    --script3 '$RUN_DIR/script3-02.txt' \
    --script3-after 'gofiles: ready' \
    --script-expect 'gofiles: drag end delivered' --timeout 300

vgate_assert 02 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 02 serial-contains 'gotabwm: registered'
vgate_assert 02 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 02 serial-contains 'gofiles: list /host/DRAG n=2'
vgate_assert 02 serial-contains 'exec: loaded GOVIEW.ELF'
vgate_assert 02 serial-contains 'gview: empty (no args)'
vgate_assert 02 serial-contains 'gotabwm: split v'
vgate_assert 02 serial-contains 'gofiles: drag arm PIC.PNG image/png'
vgate_assert 02 serial-contains 'gotabwm: drag arm id='
vgate_assert 02 serial-contains ' mime=image/png'
vgate_assert 02 serial-contains 'gotabwm: drag over id='
vgate_assert 02 serial-contains 'accept=1'
vgate_assert 02 serial-contains 'gotabwm: drag drop id='
vgate_assert 02 serial-contains ' mime=image/png'
vgate_assert 02 serial-contains 'gview: drop image/png 160x120 bytes='
vgate_assert 02 serial-contains 'gofiles: drag end delivered win='
vgate_assert 02 serial-absent 'gotabwm: drag refuse'
vgate_assert 02 serial-absent 'gotabwm: drag cancel'
vgate_assert 02 serial-absent 'gofiles: drag refused'
vgate_assert 02 serial-absent 'gview: drop unsupported'
vgate_assert 02 serial-absent 'gview: drop decode'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'

# runs 03-04: the seat-owned primary selection
# Publish and paste both require manifest `selection=primary`: GOTERM accepts the middle-click
# paste; GOFILES lacks the cap, so GOEDIT's publish lands but paste is refused by name and no
# notice posts. No split is needed because GOTERM proposes the content viewport and (640,422)
# sits inside it; `mc` is buttons bit2 in the runner grammar.

vgate_file script-03.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
wm
exec GOTABWM.ELF
EOF

vgate_file script2-03.txt <<'EOF'
dui focus 0
exec GOEDIT.ELF /host/SEL.TXT
EOF

vgate_file script3-03.txt <<'EOF'
exec GOTERM.ELF
EOF

vgate_file script-04.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
wm
exec GOTABWM.ELF
EOF

vgate_file script2-04.txt <<'EOF'
dui focus 0
exec GOEDIT.ELF /host/SEL.TXT
EOF

vgate_file script3-04.txt <<'EOF'
exec GOFILES.ELF /host/DRAG
EOF

vgate_file script-05.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
wm
exec GOTABWM.ELF
EOF

vgate_file script2-05.txt <<'EOF'
dui focus 0
exec GOFILES.ELF /host/DRAG
EOF

vgate_file script3-05.txt <<'EOF'
exec NOTE.ELF
EOF

vgate_setup_python_archive tools/gate/spec-support/go-drag.pyar setup-02

# run 03: select in GOEDIT -> middle-click in GOTERM pastes
# The chords fire after `goedit: present` (its event loop is live), the term opens after the
# publish marker (ordering, not a race), and the middle click waits on GOTERM's ready so its
# binding exists before the seat delivers.
vgate_run 03 -- \
    --screen '$RUN_DIR/sel-screen' \
    --via-virtio \
    --script '$RUN_DIR/script-03.txt' \
    --script2 '$RUN_DIR/script2-03.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-a' \
    --input-chords-after 'goedit: present' \
    --script3 '$RUN_DIR/script3-03.txt' \
    --script3-after 'goedit: selpub n=17' \
    --pointer-virtio '640,422,mc' \
    --pointer-virtio-after 'goterm: ready' \
    --script-expect 'goterm: done status=0' --timeout 300

vgate_assert 03 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 03 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 03 serial-contains 'goedit: selpub n=17'
vgate_assert 03 serial-contains 'gotabwm: sel pub id='
vgate_assert 03 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 03 serial-contains 'goterm: ready'
vgate_assert 03 serial-contains 'gotabwm: sel paste id='
vgate_assert 03 serial-contains ' len=17'
vgate_assert 03 serial-contains 'goterm: sel-paste n=17'
vgate_assert 03 serial-contains 'goterm: line echo sel-live-ok'
vgate_assert 03 serial-contains 'goterm: done status=0'
vgate_assert 03 serial-absent 'gotabwm: sel refuse'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'

# Ordering proof: publish -> delivery notice -> app consume -> line submit.
vgate_assert 03 python-archive tools/gate/spec-support/go-drag.pyar assert-03-python-01

# run 04: the cap is the gate
# Same boot shape, but the target is GOFILES — its manifest row has no selection= cap.
vgate_run 04 -- \
    --screen '$RUN_DIR/sel-nocap-screen' \
    --via-virtio \
    --script '$RUN_DIR/script-04.txt' \
    --script2 '$RUN_DIR/script2-04.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-a' \
    --input-chords-after 'goedit: present' \
    --script3 '$RUN_DIR/script3-04.txt' \
    --script3-after 'goedit: selpub n=17' \
    --pointer-virtio '640,422,mc' \
    --pointer-virtio-after 'gofiles: ready' \
    --script-expect 'gotabwm: sel refuse' --timeout 300

vgate_assert 04 serial-contains 'goedit: present'
vgate_assert 04 serial-contains 'goedit: selpub n=17'
vgate_assert 04 serial-contains 'gotabwm: sel pub id='
vgate_assert 04 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 04 serial-contains 'gofiles: ready'
vgate_assert 04 serial-contains 'gotabwm: sel refuse'
vgate_assert 04 serial-contains ' paste cap'
vgate_assert 04 serial-absent 'gotabwm: sel paste id='
vgate_assert 04 serial-absent 'gofiles: sel-paste'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'

# run 05: text/plain onto NOTE
vgate_run 05 -- \
    --screen '$RUN_DIR/drag-note-screen' \
    --via-virtio \
    --script '$RUN_DIR/script-05.txt' \
    --script2 '$RUN_DIR/script2-05.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'ctrl-1,ctrl-shift-v' \
    --input-chords-after 'gotabwm: rail n=2' \
    --pointer-virtio '40,84,d;200,222;320,262;480,302;900,382,u' \
    --pointer-virtio-after 'gotabwm: split v' \
    --script3 '$RUN_DIR/script3-05.txt' \
    --script3-after 'gofiles: ready' \
    --script-expect 'gofiles: drag end delivered' --timeout 300

vgate_assert 05 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 05 serial-contains 'gotabwm: registered'
vgate_assert 05 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 05 serial-contains 'gofiles: list /host/DRAG n=2'
vgate_assert 05 serial-contains 'exec: loaded NOTE.ELF'
vgate_assert 05 serial-contains 'note: ready'
vgate_assert 05 serial-contains 'gotabwm: split v'
vgate_assert 05 serial-contains 'gofiles: drag arm NOTE.TXT text/plain len=8'
vgate_assert 05 serial-contains 'gotabwm: drag arm id='
vgate_assert 05 serial-contains ' mime=text/plain len=8'
vgate_assert 05 serial-contains 'gotabwm: drag over id='
vgate_assert 05 serial-contains 'accept=1'
vgate_assert 05 serial-contains 'gotabwm: drag drop id='
vgate_assert 05 serial-contains ' mime=text/plain'
vgate_assert 05 serial-contains 'note: drop text/plain n=8'
vgate_assert 05 serial-contains 'gofiles: drag end delivered win='
vgate_assert 05 serial-absent 'gotabwm: drag refuse'
vgate_assert 05 serial-absent 'gotabwm: drag cancel'
vgate_assert 05 serial-absent 'gofiles: drag refused'
vgate_assert 05 serial-absent 'gofiles: open file NOTE.TXT'
vgate_assert 05 serial-absent 'note: drop no-payload'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'
