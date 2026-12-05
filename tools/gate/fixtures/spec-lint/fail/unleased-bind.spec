vgate_name unleased-bind

vgate_setup_python <<'PY'
import socket
srv = socket.socket()
srv.bind(("127.0.0.1", 25102))
srv.listen(1)
PY

vgate_run 01 -- --timeout 1
