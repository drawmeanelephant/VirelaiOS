vgate_name leased-loop

vgate_setup_python <<'PY'
import os, subprocess, sys
for port in range(25004, 25006):
    subprocess.run([sys.executable,
                    os.path.join("tools", "lib", "port_guard.py"),
                    str(port)],
                   check=True)
PY

vgate_run 01 -- --net-tcp-respond 10.0.0.2:8080:relay --net-tcp-respond-relay 127.0.0.1:25004 --timeout 1
vgate_run 02 -- --net-tcp-respond 10.0.0.2:8081:relay --net-tcp-respond-relay 127.0.0.1:25005 --timeout 1
