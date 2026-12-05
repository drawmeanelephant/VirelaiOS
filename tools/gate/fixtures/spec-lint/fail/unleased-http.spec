vgate_name unleased-http

vgate_setup_python <<'PY'
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
class Handler(BaseHTTPRequestHandler):
    pass
ThreadingHTTPServer(("127.0.0.1", 25103), Handler).serve_forever()
PY

vgate_run 01 -- --timeout 1
