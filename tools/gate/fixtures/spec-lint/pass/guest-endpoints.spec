vgate_name guest-endpoints

vgate_file empty.txt <<'EOS'
echo noop
EOS

# These are guest-network endpoints or client probes, never host listeners.
vgate_run 01 -- --net-tcp-respond 10.0.0.2:25002 --timeout 1
vgate_client 01 -- --addr '127.0.0.1:25002' --connect-timeout 1 --expect-fail
vgate_run 02 -- --net-tcp-respond '10.0.0.2:25003:packet' --timeout 1
