# Offline harness fixture: declaration c01 fails while last declaration c02
# succeeds; fan-in must still fail the run. Never a fleet member;
# test-gate-run.sh drives it with the stub runner.
vgate_name vg-client-first-fails "client fan-in fixture: first-client failure fails the run"
vgate_run 01 -- --timeout 5
vgate_client 01 -- --addr '127.0.0.1:0' --after 'never-emitted' --after-timeout 0.2 \
    --timeout 1 --out '$RUN_DIR/client-first.out'
vgate_client 01 -- --addr '127.0.0.1:0' --connect-timeout 1 --expect-fail
vgate_assert 01 serial-contains 'tasks user-el0 reaped'
vgate_assert 01 client-contains 'refused as expected'
