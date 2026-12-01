# Offline harness fixture: two cooperating clients both succeed and both must
# be reaped before the run can pass. Never a fleet member; test-gate-run.sh
# drives it with the stub runner.
vgate_name vg-client-fan-pass "client fan-in fixture: every successful client is tracked"
vgate_run 01 -- --timeout 5
vgate_client 01 -- --addr '127.0.0.1:0' --connect-timeout 1 --expect-fail \
    --out '$RUN_DIR/client-first.out'
vgate_client 01 -- --addr '127.0.0.1:0' --connect-timeout 1 --expect-fail
vgate_assert 01 serial-contains 'tasks user-el0 reaped'
vgate_assert 01 client-contains 'refused as expected'
