# Offline harness fixture: two clients omit --out and therefore collide on the
# default capture; the harness must refuse before booting. Never a fleet member.
vgate_name vg-client-collision "client fan-in fixture: capture collision refuses"
vgate_run 01 -- --timeout 5
vgate_client 01 -- --addr '127.0.0.1:0' --connect-timeout 1 --expect-fail
vgate_client 01 -- --addr '127.0.0.1:0' --connect-timeout 1 --expect-fail
