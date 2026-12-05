vgate_name embedded-runner

vgate_setup_python <<'PY'
port = 25106
argv = ["VMRunner", f"--console-tcp=127.0.0.1:{port}", "--timeout", "0"]
PY

vgate_run 01 -- --timeout 1
