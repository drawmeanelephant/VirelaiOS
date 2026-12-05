vgate_name leased-console

vgate_setup_python <<'PY'
import os, subprocess, sys
subprocess.run([sys.executable,
                os.path.join("tools", "lib", "port_guard.py"),
                "25001"],
               check=True)
PY

vgate_run 01 -- --console-tcp '127.0.0.1:25001' --timeout 1
vgate_run 02 -- --console-tcp '127.0.0.1:25001' --timeout 1
