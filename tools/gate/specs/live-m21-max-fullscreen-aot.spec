# live-m21-max-fullscreen-aot.spec -- M21 W6 max + W7 fullscreen + W8 always-on-top + W10 kmove

vgate_name live-m21-max-fullscreen-aot "M21 W6 max + W7 fullscreen + W8 always-on-top + W10 kmove"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script1.txt <<'EOF'
exec M21DEMO.BIN
EOF

vgate_file script2.txt <<'EOF'
dui maximize 2
dui
dui maximize 2
dui
dui fullscreen 2
dui
dui fullscreen 2
dui
dui aot 2
dui
dui kmove 2 16 32
dui
dui kresize 2 32 16
dui
EOF

vgate_run 01 -- \
    --display --screen '$RUN_DIR/gpu-screen' \
    --screenshot-after "dui kresize: id=2" \
    --script '$RUN_DIR/script1.txt' \
    --script2 '$RUN_DIR/script2.txt' --script2-after "m21demo: loop ok" \
    --script-expect "timer heartbeat ticks=20 irq=20 poll=0" \
    --timeout 90

vgate_assert 01 serial-contains "m21demo: open-a id=2"
vgate_assert 01 serial-contains "m21demo: open-b id=3"
vgate_assert 01 serial-contains "dui maximize: id=2 max=on"
vgate_assert 01 serial-contains "dui maximize: id=2 max=off"
vgate_assert 01 serial-contains "dui fullscreen: id=2 on=yes"
vgate_assert 01 serial-contains "dui fullscreen: id=2 on=no"
vgate_assert 01 serial-contains "dui always-on-top: id=2 flag=on"
vgate_assert 01 serial-contains "dui kmove: id=2"
vgate_assert 01 serial-contains "dui kresize: id=2"
vgate_assert 01 serial-absent "[EXC] parking:"

vgate_assert 01 python-archive tools/gate/spec-support/live-m21-max-fullscreen-aot.pyar assert-01-python-01

vgate_assert 01 snapshot-archive 'gpu-screen-after' tools/gate/spec-support/live-m21-max-fullscreen-aot.pyar assert-01-snapshot-01
