vgate_name unleased-spawn

vgate_file tinyserver.py <<'EOS'
import socket, sys
port = int(sys.argv[1])
srv = socket.socket()
srv.bind(("127.0.0.1", port))
srv.listen(1)
EOS

vgate_setup_python <<'PY'
import os, subprocess, sys
subprocess.Popen([sys.executable, os.path.join(os.environ["RUN_DIR"], "tinyserver.py"), "25104"])
PY

vgate_run 01 -- --timeout 1
