# Offline harness fixture: one client keeps the historical capture, log,
# report, and client-contains shape. Never a fleet member; test-gate-run.sh
# drives it with the stub runner.
vgate_name vg-client-single "client fan-in fixture: single-client compatibility"
vgate_run 01 -- --timeout 5
vgate_client 01 -- --addr '127.0.0.1:0' --connect-timeout 1 --expect-fail
vgate_assert 01 serial-contains 'tasks user-el0 reaped'
vgate_assert 01 client-contains 'refused as expected'
