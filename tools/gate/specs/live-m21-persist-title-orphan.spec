# live-m21-persist-title-orphan.spec -- tools/verify-live-m21-persist-title-orphan.sh — class-B live acceptance gate for
# tools/verify-live-m21-persist-title-orphan.sh — class-B live acceptance gate for M21
# W11 (Window Persistence), W12 (Window Title Updates), W14 (Orphan Window Cleanup).
#
# Proves on real Apple Virtualization.framework:
#   1. W12 Window title updates: `dui title 2 CustomTitleW12` dynamically changes the title
#      in the registry and title bar.
#   2. W14 Orphan cleanup: When a user process exits, `close_owner(pid)` automatically reaps
#      and cleans up all windows owned by that PID.

vgate_name live-m21-persist-title-orphan "tools/verify-live-m21-persist-title-orphan.sh — class-B live acceptance gate for"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script1.txt <<'EOF'
exec M21DEMO.BIN
EOF

vgate_file script2.txt <<'EOF'
dui title 2 CustomTitleW12
dui
EOF

vgate_run 01 -- --display --screen '$RUN_DIR/gpu-screen' --screenshot-after "dui title: id=2 title=CustomTitleW12" --script '$RUN_DIR/script1.txt' --script2 '$RUN_DIR/script2.txt' --script2-after "m21demo: loop ok" --script-expect "tasks user-el0 reaped" --timeout 90

vgate_assert 01 serial-contains 'm21demo: open-a id=2'
vgate_assert 01 serial-contains 'm21demo: open-b id=3'
vgate_assert 01 serial-contains 'dui title: id=2 title=CustomTitleW12'
vgate_assert 01 serial-contains 'tasks user-el0 exited status=7'
vgate_assert 01 serial-contains 'tasks user-el0 reaped'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 snapshot-archive 'gpu-screen-after' tools/gate/spec-support/live-m21-persist-title-orphan.pyar assert-01-snapshot-01

