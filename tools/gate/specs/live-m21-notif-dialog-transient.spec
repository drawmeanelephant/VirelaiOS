# live-m21-notif-dialog-transient.spec -- M21 W5 notif + W13 dialog + W15 modal + W16 transient

vgate_name live-m21-notif-dialog-transient "M21 W5 notif + W13 dialog + W15 modal + W16 transient"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script1.txt <<'EOF'
exec M21DEMO.BIN
EOF

vgate_file script2.txt <<'EOF'
dui notif HelloNotification
dui notif-center
dui
dui notif-dismiss 0
dui
dui notif-clear
dui notif-center
dui unsaved 2 1
dui dialog-show 2
dui
dui dialog-click cancel
dui
dui modal 2 1
dui
dui modal 2 0
dui
dui transient 2 5
dui
EOF

vgate_run 01 -- \
    --display --screen '$RUN_DIR/gpu-screen' \
    --screenshot-after "dui transient: id=2 timeout=5" \
    --script '$RUN_DIR/script1.txt' \
    --script2 '$RUN_DIR/script2.txt' --script2-after "m21demo: loop ok" \
    --script-expect "timer heartbeat ticks=20 irq=20 poll=0" \
    --timeout 90

vgate_assert 01 serial-contains "m21demo: open-a id=2"
vgate_assert 01 serial-contains "m21demo: open-b id=3"
vgate_assert 01 serial-contains "dui notif: pushed=HelloNotification"
vgate_assert 01 serial-contains "dui notif-center: open=yes"
vgate_assert 01 serial-contains "dui notif-dismiss: idx=0 ok=1"
vgate_assert 01 serial-contains "dui notif-clear: cleared"
vgate_assert 01 serial-contains "dui notif-center: open=no"
vgate_assert 01 serial-contains "dui unsaved: id=2 flag=1"
vgate_assert 01 serial-contains "dui dialog-show: target=2 open=yes"
vgate_assert 01 serial-contains "dui dialog-click: result=cancel open=no"
vgate_assert 01 serial-contains "dui modal: id=2 flag=1"
vgate_assert 01 serial-contains "dui modal: id=2 flag=0"
vgate_assert 01 serial-contains "dui transient: id=2 timeout=5"
vgate_assert 01 serial-absent "[EXC] parking:"

vgate_assert 01 python-archive tools/gate/spec-support/live-m21-notif-dialog-transient.pyar assert-01-python-01

vgate_assert 01 snapshot-archive 'gpu-screen-after' tools/gate/spec-support/live-m21-notif-dialog-transient.pyar assert-01-snapshot-01
