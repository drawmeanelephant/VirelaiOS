vgate_name leased-import

vgate_setup_python <<'PY'
import os, sys
sys.path.insert(0, os.path.join("tools", "lib"))
import port_guard
port_guard.reap_or_refuse(25006)
PY

vgate_run 01 -- --console-tcp '127.0.0.1:25006' --timeout 1
