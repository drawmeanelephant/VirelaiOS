vgate_name embedded-bind

vgate_setup_python <<'PY'
server = r'''
import socket
host, port = "127.0.0.1", 25107
srv = socket.socket()
srv.bind((host, port))
srv.listen(1)
'''
PY

vgate_run 01 -- --timeout 1
