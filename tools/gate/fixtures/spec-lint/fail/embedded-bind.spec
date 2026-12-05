vgate_name embedded-bind

vgate_setup_python <<'PY'
import os, subprocess, sys
server = r'''
import socket
host, port = "127.0.0.1", 25107
srv = socket.socket()
srv.bind((host, port))
srv.listen(1)
'''
path = os.path.join(os.environ["RUN_DIR"], "embedded_bind_server.py")
open(path, "w").write(server)
subprocess.Popen([sys.executable, path])
PY

vgate_run 01 -- --timeout 1
