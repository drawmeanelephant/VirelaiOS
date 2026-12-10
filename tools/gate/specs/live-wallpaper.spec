# live-wallpaper.spec -- M33 IMG4: WND.BIN desktop wallpaper (issue #825)

vgate_name live-wallpaper "M33 IMG4: WND.BIN desktop wallpaper"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script-wp.txt <<'EOF'
wnd start
EOF

vgate_file s2-wp.txt <<'EOF'
echo done-wp
EOF

vgate_run wp -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-wp' \
    --script '$RUN_DIR/script-wp.txt' \
    --snapshot-after "wnd: wallpaper present" \
    --script2 '$RUN_DIR/s2-wp.txt' --script2-after "wnd: wallpaper present" --script2-delay 1 \
    --script-expect "done-wp" --timeout 60

vgate_assert wp serial-contains "wnd: wallpaper loaded"
vgate_assert wp serial-contains "wnd: wallpaper present"
vgate_assert wp serial-absent "[EXC] parking:"

vgate_assert wp snapshot-archive 'snap-wp-*.raw' tools/gate/spec-support/live-wallpaper.pyar assert-wp-snapshot-01
