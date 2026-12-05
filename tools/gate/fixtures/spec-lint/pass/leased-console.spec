vgate_name leased-console

vgate_lease 25001

vgate_run 01 -- --console-tcp '127.0.0.1:25001' --timeout 1
vgate_run 02 -- --console-tcp '127.0.0.1:25001' --timeout 1
