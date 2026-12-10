# go-charmhello.spec -- M72c: an actual Bubble Tea v2 Model consumes HID keys
# from a bound /dev/tty and writes its ANSI View into the kernel-painted grid.
# The capture is the default GOTABWM scanout (not reconstructed ANSI): the
# post-HID frame must be 2560x1440 and carry both the Tea title and PAUSED
# colour. Charm modules stay in the host module cache; no vendor tree exists.
#
# exec-order: assert-proven -- input waits for the app's ready marker, capture
# waits for its post-key repaint marker, and the close waits for `dui`.

vgate_name go-charmhello "M72c: Bubble Tea v2 Model on a bound tty, real HID input and default-seat scanout pixels"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
exec CHARMHELLO.ELF
EOF

vgate_file script2.txt <<'EOF'
dui
EOF

vgate_file script3.txt <<'EOF'
dui close 2
EOF

vgate_setup_python_archive tools/gate/spec-support/go-charmhello.pyar setup-01

vgate_run 01 -- \
    --screen '$RUN_DIR/charmhello-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --input-chords 'space' \
    --input-chords-after 'charmhello: ready' \
    --screenshot-after 'charmhello: repainted' \
    --pointer-virtio '60,76,c' \
    --pointer-virtio-after 'charmhello: key space' \
    --input-string 'r' \
    --input-string-after 'charmhello: mouse b=32' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'charmhello: size 64x23' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'dui: windows=' \
    --script-expect 'charmhello: close' --timeout 240

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'exec: loaded CHARMHELLO.ELF'
vgate_assert 01 serial-contains 'charmhello: open id='
vgate_assert 01 serial-contains 'charmhello: attached'
vgate_assert 01 serial-contains 'charmhello: program'
vgate_assert 01 serial-contains 'charmhello: painted'
vgate_assert 01 serial-contains 'charmhello: ready'
vgate_assert 01 serial-contains 'charmhello: size 80x24'
vgate_assert 01 serial-contains 'charmhello: key space'
vgate_assert 01 serial-contains 'charmhello: repainted'

# Mouse geometry: rect=32,32,640,400 has a 16 px title, so client origin is (32,48) and click pixel (60,76) maps to 1-based SGR cell x=4,y=2.
# The click fires after the space chord and `dui` runs only after the release marker; `term sel` must stay absent because Shift keeps local selection.
vgate_assert 01 serial-contains 'charmhello: mouse b=0 x=4 y=2'
vgate_assert 01 serial-contains 'charmhello: mouse b=32 x=4 y=2'
vgate_assert 01 serial-absent 'dui: term sel begin'
vgate_assert 01 serial-absent 'dui: term sel end'
vgate_assert 01 serial-contains 'charmhello: size 64x23'
vgate_assert 01 serial-contains 'dui[4]: user user rect='
vgate_assert 01 serial-contains 'charmhello: close'
vgate_assert 01 serial-contains 'charmhello OK'
vgate_assert 01 serial-absent 'SESSION.TXT.FRAMES'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'

vgate_assert 01 snapshot-archive 'charmhello-screen-after' tools/gate/spec-support/go-charmhello.pyar assert-01-snapshot-01

vgate_file pulsescript.txt <<'EOF'
exec PULSE.ELF
EOF

vgate_file pulsescript2.txt <<'EOF'
dui
EOF

vgate_file pulsescript3.txt <<'EOF'
dui close 2
EOF

vgate_run 02 -- \
    --screen '$RUN_DIR/pulse-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/pulsescript.txt' \
    --input-chords '2' \
    --input-chords-after 'pulse: ready' \
    --screenshot-after 'pulse: key 2' \
    --script2 '$RUN_DIR/pulsescript2.txt' \
    --script2-after 'pulse: key 2' \
    --script3 '$RUN_DIR/pulsescript3.txt' \
    --script3-after 'dui: windows=' \
    --script-expect 'pulse: close' --timeout 240

vgate_assert 02 serial-contains 'exec: loaded PULSE.ELF'
vgate_assert 02 serial-contains 'pulse: open id='
vgate_assert 02 serial-contains 'pulse: attached'
vgate_assert 02 serial-contains 'pulse: painted'
vgate_assert 02 serial-contains 'pulse: ready'
vgate_assert 02 serial-contains 'pulse: procs '
vgate_assert 02 serial-contains 'pulse: key 2'
vgate_assert 02 serial-contains 'pulse: repainted'
vgate_assert 02 serial-contains 'pulse: close'
vgate_assert 02 serial-contains 'pulse OK'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'

# Waiting on `pulse: repainted` would race the 1 Hz timer, which emits the same marker on every
# tick.
vgate_assert 02 snapshot-archive 'pulse-screen-after' tools/gate/spec-support/go-charmhello.pyar assert-02-snapshot-01
