# live-m21-tile-master.spec -- claim 8777: M21 W1 tiling + W2 master swap

vgate_name live-m21-tile-master "claim 8777: M21 W1 tiling + W2 master swap"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script1.txt <<'EOF'
exec M21DEMO.BIN
EOF

vgate_file script2a.txt <<'EOF'
dui tile 2
dui tile 3
dui
EOF

vgate_file script2b.txt <<'EOF'
dui tile 2
dui tile 3
dui
dui master
dui
EOF

# --- run A (W1): tile split ---
vgate_run A -- \
    --display --screen '$RUN_DIR/gpu-screen' \
    --screenshot-after "timer heartbeat ticks=20" \
    --script '$RUN_DIR/script1.txt' \
    --script2 '$RUN_DIR/script2a.txt' --script2-after "m21demo: loop ok" \
    --script-expect "timer heartbeat ticks=20 irq=20 poll=0" \
    --timeout 90

vgate_assert A serial-contains "m21demo: open-a id=2"
vgate_assert A serial-contains "m21demo: fill-a ok"
vgate_assert A serial-contains "m21demo: present-a ok"
vgate_assert A serial-contains "m21demo: open-b id=3"
vgate_assert A serial-contains "m21demo: fill-b ok"
vgate_assert A serial-contains "m21demo: present-b ok"
vgate_assert A serial-contains "m21demo: loop ok"
vgate_assert A serial-contains "dui tile: id=2 mode=on master=2"
vgate_assert A serial-contains "dui tile: id=3 mode=on master=2 stack=3"
vgate_assert A serial-contains "dui: tiling=on master=2 stack=3 side=left"
vgate_assert A serial-absent "[EXC] parking:"

vgate_assert A python-archive tools/gate/spec-support/live-m21-tile-master.pyar assert-A-python-01

vgate_assert A snapshot-archive 'gpu-screen-after*' tools/gate/spec-support/live-m21-tile-master.pyar assert-A-snapshot-01

# --- run B (W2): swapped ---
vgate_run B -- \
    --display --screen '$RUN_DIR/gpu-screen' \
    --screenshot-after "timer heartbeat ticks=20" \
    --script '$RUN_DIR/script1.txt' \
    --script2 '$RUN_DIR/script2b.txt' --script2-after "m21demo: loop ok" \
    --script-expect "timer heartbeat ticks=20 irq=20 poll=0" \
    --timeout 90

vgate_assert B serial-contains "dui master: side=right master=3 stack=2"
vgate_assert B serial-contains "dui: tiling=on master=3 stack=2 side=right"
vgate_assert B serial-absent "[EXC] parking:"

vgate_assert B python-archive tools/gate/spec-support/live-m21-tile-master.pyar assert-B-python-01

vgate_assert B snapshot-archive 'gpu-screen-after*' tools/gate/spec-support/live-m21-tile-master.pyar assert-B-snapshot-01
