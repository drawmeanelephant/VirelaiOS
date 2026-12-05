vgate_name duplicate-a

vgate_setup_python <<'PY'
import os, subprocess, sys
subprocess.run([sys.executable,
                os.path.join("tools", "lib", "port_guard.py"),
                "25105"],
               check=True)
PY

vgate_run 01 -- --console-tcp '127.0.0.1:25105' --timeout 1
