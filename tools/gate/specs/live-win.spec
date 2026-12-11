# live-win.spec -- vgate pilot (SPIKE runner + snapshot pixel proof):
# Driving Award desktop chrome live on VZ. Mirrors
# tools/verify-live-win.sh (milestone six, card G5): scripted registry
# exercise, keyboard-typed uname into the focused terminal, headless
# virtio snapshot decoded for terminal/taskbar/tray pixels. Proves
# runner-flags, output-contains, and snapshot asserts.

vgate_name live-win "Driving Award 4-window chrome + typed uname + pixels"
vgate_runner_flags -Xswiftc -DSPIKE
vgate_note "scripted dui registry exercise + keyboard-typed uname; raw virtio snapshot decoded"

vgate_file script.txt <<'EOF'
dui
dui hit 1000 710
dui
dui hit 10 100
dui
dui hit 100 400
EOF

vgate_run 01 -- --display --input --screen '$RUN_DIR/screen' --via-virtio --cvc-snap --snapshot-after 'dui hit: 100,400 -> 0' --snapshot-out '$RUN_DIR/snap' --script '$RUN_DIR/script.txt' --input-string "uname"$'\n' --input-string-after 'dui hit: 100,400 -> 0' --script-expect 'VirelaiOS aarch64' --timeout 60

vgate_assert 01 serial-contains 'dui: windows=4 focused=0'
vgate_assert 01 serial-contains 'dui[0]: roadpops terminal rect=0,0,1280,720'
vgate_assert 01 serial-contains 'dui[1]: wallpaper wallpaper rect=0,0,1280,720'
vgate_assert 01 serial-contains 'dui[2]: taskbar taskbar rect=0,700,1280,20'
vgate_assert 01 serial-contains 'dui[3]: dock dock rect=0,0,24,700'
vgate_assert 01 serial-contains 'dui hit: 1000,710 -> 255'
vgate_assert 01 serial-contains 'dui hit: 10,100 -> 253'
vgate_assert 01 serial-contains 'dui hit: 100,400 -> 0'
vgate_assert 01 serial-contains 'VirelaiOS aarch64'
vgate_assert 01 output-contains 'input-string: ENABLED'
vgate_assert 01 snapshot-archive 'snap-*.raw' tools/gate/spec-support/live-win.pyar assert-01-snapshot-01
