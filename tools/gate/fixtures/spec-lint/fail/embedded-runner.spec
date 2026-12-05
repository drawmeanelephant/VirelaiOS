vgate_name embedded-runner

vgate_setup_python <<'PY'
import subprocess
port = 25106
argv = ["VMRunner", "--console-tcp", f"127.0.0.1:{port}", "--timeout", "0"]
subprocess.Popen(argv)
PY

vgate_run 01 -- --timeout 1
