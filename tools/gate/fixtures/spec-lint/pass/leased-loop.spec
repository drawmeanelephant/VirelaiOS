vgate_name leased-loop

vgate_lease 25004
vgate_lease 25005

vgate_run 01 -- --net-tcp-respond 10.0.0.2:8080:relay --net-tcp-respond-relay 127.0.0.1:25004 --timeout 1
vgate_run 02 -- --net-tcp-respond 10.0.0.2:8081:relay --net-tcp-respond-relay 127.0.0.1:25005 --timeout 1
