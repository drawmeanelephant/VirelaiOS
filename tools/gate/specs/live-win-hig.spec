# live-win-hig.spec -- milestone eight card U5: window chrome visible and moves with focus

vgate_name live-win-hig "milestone eight card U5: window chrome visible and moves with focus"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
exec WINLOOP.BIN
EOF

vgate_file script2.txt <<'EOF'
dui cycle
dui cycle
echo hig-serial-ok
EOF

vgate_run 01 -- --input --display --screen '$RUN_DIR/screen' --via-virtio --cvc-snap --snapshot-after "hig-serial-ok" --snapshot-out '$RUN_DIR/snap' --script '$RUN_DIR/script.txt' --script2 '$RUN_DIR/script2.txt' --script2-after "winloop: loop ok" --script-expect "hig-serial-ok" --timeout 60

vgate_assert 01 serial-contains 'dui: cycle focused=0'
vgate_assert 01 serial-contains 'dui: cycle focused=2'
vgate_assert 01 serial-contains 'winloop: present ok'
vgate_assert 01 serial-contains 'hig-serial-ok'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 snapshot-archive 'snap-*.raw' tools/gate/spec-support/live-win-hig.pyar assert-01-snapshot-01

