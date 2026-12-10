# go-calc.spec -- GOCALC.ELF fixed-point decimal/programmer calculator:
# keyboard radix entry, real pad hit-testing, seat state snapshot/restore,
# bounded tape, and clipboard copy.
# The pad-click leg must use the bare shim: once a WM is registered the
# kernel routes raw pointer input to the seat and user windows never see
# MOUSE_* events.
# Seat-launched uid_user lacks CAP_CLIPBOARD, so the refusal is asserted
# there; the successful copy leg uses exec -u0 and reads exact bytes back.
# exec-order: assert-proven -- close/echo stages wait on the app's own
# `gocalc: result ` line. Setup checks build GOCALC and GOTABWM.

vgate_name go-calc "issues #1378/#2201: a fixed-point decimal + programmer-mode calc evaluates keyboard and pad input on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
tabwm
tabwm start
EOF

vgate_file script2.txt <<'EOF'
exec GOCALC.ELF
EOF

vgate_file script3.txt <<'EOF'
dui close 2
echo rx-gocalc-ok
EOF

vgate_file script3-dec.txt <<'EOF'
dui close 2
echo rx-gocalc-dec-ok
EOF

vgate_file script3-prog.txt <<'EOF'
dui close 2
echo rx-gocalc-prog-ok
EOF

# Run 04 (pad leg) boots with NO seat so the kernel's own pointer path delivers MOUSE_* to the
# app window: the script is just the exec.
vgate_file script-pad.txt <<'EOF'
exec GOCALC.ELF
EOF

vgate_file script3-pad.txt <<'EOF'
echo rx-gocalc-pad-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/go-calc.pyar setup-01

vgate_run 01 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --input-chords '1,2,-,3,=' \
    --input-chords-after 'gocalc: present' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'gocalc: result 12-3=9' \
    --script-expect 'rx-gocalc-ok' --timeout 240

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'tabwm: starting TABWM.BIN'
vgate_assert 01 serial-contains 'tabwm: registered'
vgate_assert 01 serial-contains 'tabwm: sidebar-rendered'
vgate_assert 01 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 01 serial-contains 'gocalc: open id='
vgate_assert 01 serial-contains 'gocalc: declare accepted'
vgate_assert 01 serial-contains 'gocalc: present'
vgate_assert 01 serial-contains 'gocalc: result 12-3=9'
vgate_assert 01 serial-contains 'gocalc: close'
vgate_assert 01 serial-contains 'gocalc OK'
vgate_assert 01 serial-contains 'rx-gocalc-ok'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'

# A marker that reported success without writing the bytes cannot pass this.
# The load-bearing assert: the share file on the HOST must now hold exactly the typed expression
# plus the result.
vgate_assert 01 python-archive tools/gate/spec-support/go-calc.pyar assert-01-python-01

# run 02: the decimal leg
vgate_run 02 -- \
    --screen '$RUN_DIR/screen-02' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --input-chords '1,.,5,/,4,=,2,+,3,.,5,return' \
    --input-chords-after 'gocalc: present' \
    --script3 '$RUN_DIR/script3-dec.txt' \
    --script3-after 'gocalc: result 2+3.5=5.5' \
    --script-expect 'rx-gocalc-dec-ok' --timeout 240

vgate_assert 02 serial-contains 'tabwm: registered'
vgate_assert 02 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 02 serial-contains 'gocalc: declare accepted'
vgate_assert 02 serial-contains 'gocalc: present'
vgate_assert 02 serial-contains 'gocalc: result 1.5/4=0.375'
vgate_assert 02 serial-contains 'gocalc: result 2+3.5=5.5'
vgate_assert 02 serial-contains 'gocalc: close'
vgate_assert 02 serial-contains 'rx-gocalc-dec-ok'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'

vgate_assert 02 python-archive tools/gate/spec-support/go-calc.pyar assert-02-python-01

# run 03: the programmer keyboard leg
vgate_run 03 -- \
    --screen '$RUN_DIR/screen-03' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --input-chords 'p,f,f,-,1,return,ctrl-o,1,0,-,1,return,ctrl-b,1,0,-,1,return' \
    --input-chords-after 'gocalc: present' \
    --script3 '$RUN_DIR/script3-prog.txt' \
    --script3-after 'gocalc: result 10-1=1' \
    --script-expect 'rx-gocalc-prog-ok' --timeout 240

vgate_assert 03 serial-contains 'tabwm: registered'
vgate_assert 03 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 03 serial-contains 'gocalc: declare accepted'
vgate_assert 03 serial-contains 'gocalc: present'
vgate_assert 03 serial-contains 'gocalc: result FF-1=FE'
vgate_assert 03 serial-contains 'gocalc: result 10-1=7'
vgate_assert 03 serial-contains 'gocalc: result 10-1=1'
vgate_assert 03 serial-contains 'gocalc: close'
vgate_assert 03 serial-contains 'rx-gocalc-prog-ok'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'

vgate_assert 03 python-archive tools/gate/spec-support/go-calc.pyar assert-03-python-01

# run 04: the pad leg, under the shim
# Pad hit-testing uses window-local coordinates; add the (32,32) window origin for scanout. Each
# click must be separate d/u pairs across two pointer ticks — `c` can collapse inside one tick
# and be eaten.
vgate_run 04 -- \
    --screen '$RUN_DIR/screen-04' \
    --via-virtio \
    --script '$RUN_DIR/script-pad.txt' \
    --pointer-virtio '99,382,d;99,382,u;498,187,d;498,187,u;414,187,d;414,187,u;78,237,d;78,237,u;330,387,d;330,387,u;498,187,d;498,187,u;498,337,d;498,337,u' \
    --pointer-virtio-after 'gocalc: present' \
    --script3 '$RUN_DIR/script3-pad.txt' \
    --script3-after 'gocalc: result FE&0F=E' \
    --script-expect 'rx-gocalc-pad-ok' --timeout 300

vgate_assert 04 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 04 serial-contains 'gocalc: open id='
# `declare refused` is load-bearing: it pins the bare-shim path where the kernel itself delivers
# MOUSE_* — under a seat this run could never reach the pad.
vgate_assert 04 serial-contains 'gocalc: declare refused'
vgate_assert 04 serial-contains 'gocalc: present'
vgate_assert 04 serial-contains 'gocalc: result FE&0F=E'
vgate_assert 04 serial-contains 'rx-gocalc-pad-ok'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'

vgate_assert 04 python-archive tools/gate/spec-support/go-calc.pyar assert-04-python-01
# run 05: the migrated chrome, as PIXELS
vgate_file script3-pixels.txt <<'S3EOF'
echo rx-gocalc-pixels
S3EOF

vgate_run 05 -- \
    --screen '$RUN_DIR/screen-05' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-05' \
    --script '$RUN_DIR/script-pad.txt' \
    --input-chords '1,2,+,3,t' \
    --input-chords-after 'gocalc: present' \
    --script3 '$RUN_DIR/script3-pixels.txt' \
    --script3-after 'gocalc: present' \
    --script3-delay 20 \
    --snapshot-after 'rx-gocalc-pixels' \
    --script-expect 'rx-gocalc-pixels' --timeout 300

vgate_assert 05 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 05 serial-contains 'gocalc: open id='
vgate_assert 05 serial-contains 'gocalc: declare refused'
vgate_assert 05 serial-contains 'gocalc: present'
vgate_assert 05 serial-contains 'gocalc: tape copy empty'
vgate_assert 05 serial-contains 'rx-gocalc-pixels'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'

# Window-local coords are canvas coords: the app surface is blitted 1:1 at (32,32).
vgate_assert 05 snapshot-archive 'snap-05-*.raw' tools/gate/spec-support/go-calc.pyar assert-05-snapshot-01

# run 06: the state leg under GOTABWM
vgate_file script-06.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
wm
exec GOTABWM.ELF
EOF

vgate_file script2-06.txt <<'EOF'
dui focus 0
exec GOCALC.ELF
EOF

vgate_file script3-06.txt <<'EOF'
echo rx-gocalc-state-ok
EOF

vgate_run 06 -- \
    --screen '$RUN_DIR/screen-06' \
    --via-virtio \
    --script '$RUN_DIR/script-06.txt' \
    --script2 '$RUN_DIR/script2-06.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'p,f,f,-,1,return,t,ctrl-shift-w,ctrl-shift-t' \
    --input-chords-after 'gocalc: present' \
    --script3 '$RUN_DIR/script3-06.txt' \
    --script3-after 'gocalc: state restored ' \
    --script-expect 'rx-gocalc-state-ok' --timeout 300

vgate_assert 06 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 06 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 06 serial-contains 'gocalc: declare accepted'
vgate_assert 06 serial-contains 'gocalc: present'
vgate_assert 06 serial-contains 'gocalc: result FF-1=FE'
vgate_assert 06 serial-contains 'gocalc: tape copy refused rc='
vgate_assert 06 serial-contains 'gotabwm: state ask id='
vgate_assert 06 serial-contains 'gocalc: state saved n='
vgate_assert 06 serial-contains 'gotabwm: state save id='
vgate_assert 06 serial-contains 'gotabwm: tab close id='
vgate_assert 06 serial-contains 'gotabwm: reopen GOCALC.ELF'
vgate_assert 06 serial-contains 'gotabwm: state restore id='
vgate_assert 06 serial-contains 'gocalc: state restored mode=prog tape=1 last=HEX FF-1=FE'
vgate_assert 06 serial-contains 'rx-gocalc-state-ok'
vgate_assert 06 serial-absent 'gocalc: state refused'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 serial-absent 'exited status=139'

# run 07: the copy verb lands on the typed clipboard
vgate_file script-07.txt <<'EOF'
exec -u0 GOCALC.ELF
EOF

vgate_file script3-07.txt <<'EOF'
clip
echo rx-gocalc-copy-ok
EOF

vgate_run 07 -- \
    --screen '$RUN_DIR/screen-07' \
    --via-virtio \
    --script '$RUN_DIR/script-07.txt' \
    --input-chords 'p,f,f,-,1,return,t' \
    --input-chords-after 'gocalc: present' \
    --script3 '$RUN_DIR/script3-07.txt' \
    --script3-after 'gocalc: tape copy n=' \
    --script-expect 'rx-gocalc-copy-ok' --timeout 240

vgate_assert 07 serial-contains 'exec: loaded GOCALC.ELF'
vgate_assert 07 serial-contains 'gocalc: present'
vgate_assert 07 serial-contains 'gocalc: result FF-1=FE'
vgate_assert 07 serial-contains 'gocalc: tape copy n=11'
# The load-bearing assert: the kernel buffer reads back the tape bytes.
vgate_assert 07 serial-contains 'clip: HEX FF-1=FE'
vgate_assert 07 serial-contains 'rx-gocalc-copy-ok'
vgate_assert 07 serial-absent 'gocalc: tape copy refused'
vgate_assert 07 serial-absent '[EXC] parking:'
vgate_assert 07 serial-absent 'exited status=139'
