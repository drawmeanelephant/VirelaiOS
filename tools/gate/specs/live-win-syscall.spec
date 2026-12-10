# live-win-syscall.spec -- claim 0487 (milestone six, card G6) class-B
#
# gate: the draw/window syscall seam + per-process ownership, live on real
# VZ.
#
# Two EL0 programs prove the seam end to end:
#   * WIN.BIN (open -> fill -> present -> exit 87) proves an EL0 program
#     can render a window, and — with per-process ownership — that the
#     window AUTO-CLOSES when its owner exits: the post-exit `win` report

vgate_name live-win-syscall "claim 0487 (milestone six, card G6) class-B"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
exec WIN.BIN
EOF

vgate_file script2.txt <<'EOF'
dui
syscalls
exec WINLOOP.BIN
EOF

vgate_file script3.txt <<'EOF'
dui
syscalls
dui list 2
dui list 0
echo win-syscall-settled
EOF

vgate_run 01 -- --display --screen '$RUN_DIR/screen' --via-virtio --cvc-snap --snapshot-after "win-syscall-settled" --snapshot-out '$RUN_DIR/snap' --script '$RUN_DIR/script.txt' --script2 '$RUN_DIR/script2.txt' --script2-after "procs WIN.BIN exited status=87" --script3 '$RUN_DIR/script3.txt' --script3-after "winloop: loop ok" --script-expect "timer heartbeat ticks=20 irq=20 poll=0" --timeout 60

vgate_assert 01 serial-contains 'win: fill ok'
vgate_assert 01 serial-contains 'win: present ok'
vgate_assert 01 serial-contains 'procs WIN.BIN exited status=87'
vgate_assert 01 serial-contains 'dui: windows=4'
vgate_assert 01 serial-contains 'winloop: loop ok'
vgate_assert 01 serial-contains 'dui: windows=5'
vgate_assert 01 serial-contains 'dui[4]: user user rect=64,64,512,384'
vgate_assert 01 serial-contains 'syscalls: slots=64 implemented=96'
vgate_assert 01 python-archive tools/gate/spec-support/live-win-syscall.pyar assert-01-python-01
vgate_assert 01 serial-contains 'dui list: pid=2 matches=1'
vgate_assert 01 serial-contains 'dui list: pid=0 matches=0'
vgate_assert 01 serial-contains '  12 sys_win_open calls=1'
vgate_assert 01 serial-contains '  15 sys_win_close calls=0'
vgate_assert 01 serial-contains '  12 sys_win_open calls=2'
vgate_assert 01 serial-contains '  13 sys_win_fill calls=8'
vgate_assert 01 serial-contains '  14 sys_win_present calls=2'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 snapshot-archive 'snap-*.raw' tools/gate/spec-support/live-win-syscall.pyar assert-01-snapshot-01
