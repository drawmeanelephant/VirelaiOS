# live-win-move.spec -- claim 0487 (milestone six, card G6 move/raise
#
# follow-on) class-B gate: the window manager's MOVE/RESTACK surface, live
# on real VZ.
#
# WINMOVE.BIN (`user/src/winmove.zig`, the NINTH ESP user program) drives
# the ADR 0007 slots 16/17/18/19/20 (`sys_win_move` / `sys_win_raise` /
# `sys_win_get` / `sys_win_query` / `sys_win_set_visible`) entirely from EL0:
# open -> fill -> present -> move to (800,400) -> move to (1200,700) (the

vgate_name live-win-move "claim 0487 (milestone six, card G6 move/raise"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
exec WINMOVE.BIN
EOF

vgate_file script2.txt <<'EOF'
dui
syscalls
dui move 2 768 336
dui raise 2
EOF

# Issue #1024: the expect marker is the kernel's 1 Hz heartbeat tick 20 —
# GUEST virtual time — against a wall-clock --timeout. Under host load VZ
# virtual time dilates and tick 20 can arrive late; 60 s raced that dilation
# and failed fully-green runs (rc=1, every assert green). 120 s leaves 2x
# headroom; the marker itself gates the verdict, so the tail is bounded.
vgate_run 01 -- --display --screen '$RUN_DIR/gpu-screen' --screenshot-after "winmove: hide ok" --script '$RUN_DIR/script.txt' --script2 '$RUN_DIR/script2.txt' --script2-after "winmove: loop ok" --script-expect "timer heartbeat ticks=20 irq=20 poll=0" --timeout 120

vgate_assert 01 serial-contains 'winmove: open id=2'
vgate_assert 01 serial-contains 'winmove: fill ok'
vgate_assert 01 serial-contains 'winmove: present ok'
vgate_assert 01 serial-contains 'winmove: move ok'
vgate_assert 01 serial-contains 'winmove: raise ok'
vgate_assert 01 serial-contains 'winmove: loop ok'
vgate_assert 01 serial-contains 'winmove: get 768,336,512,384'
vgate_assert 01 serial-contains 'winmove: query 768,336,512,384 z=4 focused=1 visible=1 dirty=1'
vgate_assert 01 serial-contains 'winmove: hide ok'
vgate_assert 01 serial-contains 'winmove: show ok'
vgate_assert 01 serial-contains 'dui: windows=5'
vgate_assert 01 serial-contains 'dui[4]: user user rect=768,336,512,384'
vgate_assert 01 python-archive tools/gate/spec-support/live-win-move.pyar assert-01-python-01
vgate_assert 01 serial-contains 'syscalls: slots=64 implemented=96'
vgate_assert 01 serial-contains '  16 sys_win_move calls=2'
vgate_assert 01 serial-contains '  17 sys_win_raise calls=1'
vgate_assert 01 serial-contains '  18 sys_win_get calls=1'
vgate_assert 01 serial-contains '  19 sys_win_query calls=1'
vgate_assert 01 serial-contains '  20 sys_win_set_visible calls=2'
vgate_assert 01 serial-contains '  14 sys_win_present calls=3'
vgate_assert 01 serial-contains '  15 sys_win_close calls=0'
vgate_assert 01 serial-contains 'dui move: moved=2 to 768,336'
vgate_assert 01 serial-contains 'dui raise: raised=2'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 snapshot-archive 'gpu-screen-after' tools/gate/spec-support/live-win-move.pyar assert-01-snapshot-01
vgate_assert 01 snapshot-archive 'gpu-screen-*' tools/gate/spec-support/live-win-move.pyar assert-01-snapshot-02
