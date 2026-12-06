vgate_name dynamic-bind

vgate_setup_python <<'PY'
import socket
srv = socket.socket()
srv.bind(("127.0.0.1", 0))
srv.close()
PY

vgate_run 01 -- --timeout 1
