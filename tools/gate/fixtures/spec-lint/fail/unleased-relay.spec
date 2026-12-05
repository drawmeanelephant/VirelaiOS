vgate_name unleased-relay
vgate_run 01 -- --net-tcp-respond 10.0.0.2:8080:relay --net-tcp-respond-relay 127.0.0.1:25101 --timeout 1
