# live-m21-minimize-ws.spec -- M21 W3 minimize/restore + W4 workspace switching

vgate_name live-m21-minimize-ws "M21 W3 minimize/restore + W4 workspace switching"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script1.txt <<'EOF'
exec M21DEMO.BIN
EOF

vgate_file script2.txt <<'EOF'
dui minimize 2
dui
dui restore 2
dui
dui ws 1
dui
dui ws-cycle
dui
dui ws-cycle
dui
EOF

vgate_run 01 -- \
    --display --screen '$RUN_DIR/gpu-screen' \
    --screenshot-after "dui restore: restored id=2" \
    --script '$RUN_DIR/script1.txt' \
    --script2 '$RUN_DIR/script2.txt' --script2-after "m21demo: loop ok" \
    --script-expect "timer heartbeat ticks=20 irq=20 poll=0" \
    --timeout 90

vgate_assert 01 serial-contains "m21demo: open-a id=2"
vgate_assert 01 serial-contains "m21demo: open-b id=3"
vgate_assert 01 serial-contains "dui minimize: minimized id=2"
vgate_assert 01 serial-contains "dui restore: restored id=2"
vgate_assert 01 serial-contains "dui ws: workspace=1"
vgate_assert 01 serial-contains "dui ws-cycle: workspace=2"
vgate_assert 01 serial-contains "dui ws-cycle: workspace=0"
vgate_assert 01 serial-absent "[EXC] parking:"

vgate_assert 01 python-archive tools/gate/spec-support/live-m21-minimize-ws.pyar assert-01-python-01

vgate_assert 01 snapshot-archive 'gpu-screen-after' tools/gate/spec-support/live-m21-minimize-ws.pyar assert-01-snapshot-01
