"""Class-A tests for the vgate host-listener lease ratchet."""

import importlib.util
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools/gate/spec-lint.py"
SPEC = importlib.util.spec_from_file_location("spec_lint", SCRIPT)
spec_lint = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(spec_lint)

FIXTURES = ROOT / "tools/gate/fixtures/spec-lint"
PASS_SPECS = FIXTURES / "pass"
FAIL_SPECS = FIXTURES / "fail"
EMPTY_BASELINE = FIXTURES / "baseline-empty.tsv"
CONSOLE_BASELINE = FIXTURES / "baseline-console.tsv"
REAL_SPECS = ROOT / "tools/gate/specs"
REAL_BASELINE = ROOT / "tools/gate/spec-lint-baseline.tsv"


def keys(findings):
    return {(finding.spec, finding.port, finding.kind) for finding in findings}


def opaque_keys(findings, kind):
    return {
        (finding.spec, finding.line, getattr(finding, "fingerprint", ""))
        for finding in findings
        if finding.kind == kind and finding.port == 0
    }


class TestFleetSpecLint(unittest.TestCase):
    def cli(self, *args, expected=0):
        env = os.environ.copy()
        result = subprocess.run(
            [sys.executable, str(SCRIPT), *map(str, args)],
            cwd=ROOT,
            env=env,
            text=True,
            capture_output=True,
        )
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result

    def findings_for_text(self, text, name=None):
        if name is None:
            match = re.search(r"^vgate_name\s+(\S+)", text, re.MULTILINE)
            name = match.group(1) if match else "probe"
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            (root / (name + ".spec")).write_text(text, encoding="utf-8")
            findings, _ = spec_lint.scan_fleet(root)
            return findings

    def test_inert_and_unreachable_port_guard_data_does_not_lease(self):
        findings = self.findings_for_text("""vgate_name inert-lease

vgate_setup_python <<'PY'
import subprocess, sys
not_executed = ["port_guard.py", "25993"]
unused = lambda: subprocess.run(
    [sys.executable, "tools/lib/port_guard.py", "25993"], check=True)

def never_called():
    subprocess.run([sys.executable, "tools/lib/port_guard.py", "25993"],
                   check=True)
PY

vgate_run 01 -- --console-tcp 127.0.0.1:25993 --timeout 1
""")
        self.assertEqual(keys(findings), {
            ("inert-lease", 25993, "unleased-console-tcp"),
        })

    def test_unenforced_port_guard_exit_does_not_lease(self):
        findings = self.findings_for_text("""vgate_name unenforced-lease

vgate_setup_python <<'PY'
import subprocess, sys
subprocess.run([sys.executable, "tools/lib/port_guard.py", "25996"])
subprocess.run("python3 tools/lib/port_guard.py 25997", shell=True)
PY

vgate_run 01 -- --console-tcp 127.0.0.1:25996 --timeout 1
vgate_run 02 -- --console-tcp 127.0.0.1:25997 --timeout 1
""")
        self.assertLessEqual({
            ("unenforced-lease", 25996, "unleased-console-tcp"),
            ("unenforced-lease", 25997, "unleased-console-tcp"),
        }, keys(findings))
        self.assertIn(("unenforced-lease", 0, "opaque-python-execution"), keys(findings))

    def test_called_helper_listener_is_detected_with_argument(self):
        findings = self.findings_for_text("""vgate_name helper-listener

vgate_setup_python <<'PY'
import socket

def serve(port):
    srv = socket.socket()
    srv.bind(("127.0.0.1", port))
    srv.listen(1)

serve(46022)
PY

vgate_run 01 -- --timeout 1
""")
        self.assertEqual(keys(findings), {
            ("helper-listener", 46022, "unleased-setup-listener"),
        })

    def test_setup_generated_python_server_is_detected_when_spawned(self):
        findings = self.findings_for_text("""vgate_name generated-server

vgate_setup_python <<'PY'
import os, subprocess, sys
server_py = os.path.join(os.environ["RUN_DIR"], "generated_server.py")
open(server_py, "w").write(r'''
import socket, sys
port = int(sys.argv[1])
srv = socket.socket()
srv.bind(("127.0.0.1", port))
srv.listen(1)
''')
subprocess.Popen([sys.executable, server_py, "46023"])
PY

vgate_run 01 -- --timeout 1
""")
        self.assertEqual(keys(findings), {
            ("generated-server", 46023, "unleased-setup-listener"),
        })


    def test_socket_identity_crosses_helper_parameter_names(self):
        findings = self.findings_for_text("""vgate_name cross-helper

vgate_setup_python <<'PY'
import socket

def bindit(sock, port):
    sock.bind(("127.0.0.1", port))

def listenit(s):
    s.listen(1)

sock = socket.socket()
bindit(sock, 46083)
listenit(sock)
PY

vgate_run 01 -- --timeout 1
""")
        self.assertEqual(keys(findings), {
            ("cross-helper", 46083, "unleased-setup-listener"),
        })

    def test_numeric_console_port_secret_uses_runner_port_field(self):
        findings = self.findings_for_text("""vgate_name numeric-secret
vgate_run 01 -- --console-tcp 46041:46042 --timeout 1
""")
        self.assertEqual(keys(findings), {
            ("numeric-secret", 46041, "unleased-console-tcp"),
        })

    def test_shell_spelling_is_tokenized_and_comments_are_not_flags(self):
        findings = self.findings_for_text("""vgate_name shell-spelling
vgate_run 01 -- --console-tcp $'127.0.0.1:25994' --timeout 1
vgate_run 02 -- --timeout 1 # --console-tcp 127.0.0.1:25995
""")
        self.assertEqual(keys(findings), {
            ("shell-spelling", 25994, "unleased-console-tcp"),
        })

    def test_declarative_lease_is_the_only_positive_lease_form(self):
        findings = self.findings_for_text("""vgate_name lease-forms
vgate_lease 25006
vgate_lease '25007'

vgate_run 01 -- --console-tcp 127.0.0.1:25006 --timeout 1
vgate_run 02 -- --net-tcp-respond 10.0.0.2:80:relay --net-tcp-respond-relay 127.0.0.1:25007 --timeout 1
""")
        self.assertEqual(keys(findings), set())

        invalid = self.findings_for_text("""vgate_name lease-forms-invalid
vgate_lease "$PORT"
vgate_run 01 -- --console-tcp 127.0.0.1:25008 --timeout 1
""", name="lease-forms-invalid")
        self.assertIn(("lease-forms-invalid", 25008, "unleased-console-tcp"), keys(invalid))
        self.assertTrue(opaque_keys(invalid, "opaque-shell-invocation"))

    def test_udp_bind_dead_argv_and_equals_spellings_are_not_listeners(self):
        findings = self.findings_for_text("""vgate_name non-listeners

vgate_setup_python <<'PY'
import socket, subprocess
udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
udp.bind(("127.0.0.1", 25110))
udp_type = socket.SOCK_DGRAM
indirect_udp = socket.socket(socket.AF_INET, udp_type)
indirect_udp.bind(("127.0.0.1", 25114))
indirect_udp.listen(1)
bound_not_listening = socket.socket()
bound_not_listening.bind(("127.0.0.1", 25111))
argv = ["VMRunner", "--console-tcp=127.0.0.1:25112", "--timeout", "0"]
subprocess.Popen(["echo", "--console-tcp", "127.0.0.1:25115"])
PY

vgate_run 01 -- --console-tcp=127.0.0.1:25113 --timeout 1
""")
        self.assertEqual(keys(findings), set())

    def test_dynamic_shell_listener_token_is_explicit_opacity(self):
        findings = self.findings_for_text("""vgate_name dynamic-token
vgate_run 01 -- --console-tcp "$PORT" --timeout 1
""")
        self.assertEqual(len(opaque_keys(findings, "opaque-shell-invocation")), 1)
        self.assertNotIn(("dynamic-token", 0, "unleased-console-tcp"), keys(findings))

    def test_shell_assignment_and_time_prefixes_are_outside_the_positive_subset(self):
        findings = self.findings_for_text("""vgate_name shell-prefixes
VGATE_PREFIX=1 time vgate_run 01 -- --console-tcp 127.0.0.1:46100 --timeout 1
""")
        self.assertTrue(opaque_keys(findings, "opaque-shell-invocation"))
        self.assertNotIn(("shell-prefixes", 46100, "unleased-console-tcp"), keys(findings))

    def test_shell_expanded_vgate_invocations_are_opaque(self):
        findings = self.findings_for_text("""vgate_name shell-opaque
runner=vgate_run
"$runner" 01 -- --console-tcp 127.0.0.1:46101 --timeout 1
flags=(--console-tcp '127.0.0.1:46102')
vgate_run 02 -- "${flags[@]}" --timeout 1
console_flag=--console-tcp
vgate_run 03 -- "$console_flag" '127.0.0.1:46103' --timeout 1
""")
        opaque = opaque_keys(findings, "opaque-shell-invocation")
        self.assertEqual(len(opaque), 3)
        self.assertFalse(any(finding.kind == "unleased-console-tcp" for finding in findings))

    def test_unquoted_expanding_python_heredoc_is_opaque_not_scan_error(self):
        findings = self.findings_for_text("""vgate_name expanding-heredoc
vgate_setup_python <<PY
import socket
port = $PORT
srv = socket.socket()
srv.bind(("127.0.0.1", port))
srv.listen(1)
PY
vgate_run 01 -- --timeout 1
""")
        self.assertEqual(len(opaque_keys(findings, "opaque-python-execution")), 1)

    def test_python_default_varargs_and_starred_helper_calls_are_opaque(self):
        findings = self.findings_for_text("""vgate_name python-calls
vgate_setup_python <<'PY'
import socket
def serve(port=46110):
    srv = socket.socket()
    srv.bind(("127.0.0.1", port))
    srv.listen(1)
serve()
PY
vgate_setup_python <<'PY'
import socket
def serve(*ports):
    srv = socket.socket()
    srv.bind(("127.0.0.1", ports[0]))
    srv.listen(1)
serve(46111)
PY
vgate_setup_python <<'PY'
import socket
def serve(port):
    srv = socket.socket()
    srv.bind(("127.0.0.1", port))
    srv.listen(1)
args = (46112,)
serve(*args)
PY
vgate_run 01 -- --timeout 1
""")
        self.assertEqual(len(opaque_keys(findings, "opaque-python-execution")), 3)

    def test_python_constructor_thread_and_helper_return_flows_are_opaque(self):
        findings = self.findings_for_text("""vgate_name python-object-flows
vgate_setup_python <<'PY'
import socket
class Server:
    def __init__(self, port):
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", port))
        self.sock.listen(1)
Server(46113)
PY
vgate_setup_python <<'PY'
import socket, threading
def serve(port):
    srv = socket.socket()
    srv.bind(("127.0.0.1", port))
    srv.listen(1)
threading.Thread(target=serve, args=(46114,)).start()
PY
vgate_setup_python <<'PY'
import socket
def make():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 46115))
    return sock
sock = make()
sock.listen(1)
PY
vgate_run 01 -- --timeout 1
""")
        self.assertEqual(len(opaque_keys(findings, "opaque-python-execution")), 3)

    def test_subprocess_alias_is_canonical_and_exact(self):
        findings = self.findings_for_text("""vgate_name subprocess-alias
vgate_setup_python <<'PY'
import subprocess as sp
sp.Popen(["VMRunner", "--console-tcp", "127.0.0.1:46120", "--timeout", "0"])
PY
vgate_run 01 -- --timeout 1
""")
        self.assertEqual(keys(findings), {
            ("subprocess-alias", 46120, "unleased-console-tcp"),
        })

    def test_spawned_process_indirection_is_opaque(self):
        findings = self.findings_for_text("""vgate_name spawn-opaque
vgate_file argserver.py <<'EOF'
import argparse, socket
ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, required=True)
args = ap.parse_args()
srv = socket.socket()
srv.bind(("127.0.0.1", args.port))
srv.listen(1)
EOF
vgate_setup_python <<'PY'
import subprocess as sp, sys
cmd = [sys.executable, "argserver.py", "--port"]
cmd.extend(["46121"])
sp.Popen(cmd)
PY
vgate_setup_python <<'PY'
import os
os.system("python3 -m http.server 46122 --bind 127.0.0.1")
PY
vgate_setup_python <<'PY'
import subprocess, sys
subprocess.Popen([sys.executable, "-c",
    "import socket; s=socket.socket(); s.bind(('127.0.0.1', 46123)); s.listen(1)"])
PY
vgate_run 01 -- --timeout 1
""")
        self.assertEqual(len(opaque_keys(findings, "opaque-python-execution")), 4)

    def test_indirect_child_process_callable_is_opaque(self):
        findings = self.findings_for_text("""vgate_name indirect-subprocess
vgate_setup_python <<'PY'
import subprocess, sys
runner = subprocess.Popen
runner([sys.executable, "-m", "http.server", "46152"])
PY
vgate_run 01 -- --timeout 1
""")
        opaque = opaque_keys(findings, "opaque-python-execution")
        self.assertEqual(len(opaque), 1)

    def test_peer_watch_runner_console_is_exact_even_when_copy_is_renamed(self):
        findings = self.findings_for_text("""vgate_name renamed-runner
vgate_setup_python <<'PY'
import os, shutil, subprocess, sys
runner = os.path.join("host", "vm-runner", ".build", "release", "VMRunner")
bina = os.path.join(os.environ["RUN_DIR"], "runner-copy")
shutil.copy(runner, bina)
watch = os.path.join("user", "go", "browser", "peer_watch.py")
subprocess.Popen([sys.executable, watch, str(os.getppid()), bina,
                  "--console-tcp", "127.0.0.1:46124", "--timeout", "0"])
PY
vgate_run 01 -- --timeout 1
""")
        self.assertIn(("renamed-runner", 46124, "unleased-console-tcp"), keys(findings))
        self.assertTrue(opaque_keys(findings, "opaque-python-execution"))

    def test_non_execution_preserving_or_wrong_leases_never_suppress(self):
        findings = self.findings_for_text("""vgate_name lease-negative-space
vgate_setup_python <<'PY'
import os, subprocess, sys

def reap_or_refuse(port):
    pass
reap_or_refuse(46130)
if os.environ.get("LEASE") == "1":
    subprocess.run([sys.executable, os.path.join("tools", "lib", "port_guard.py"), "46131"], check=True)
subprocess.run([sys.executable, os.path.join("tmp", "port_guard.py"), "46132"], check=True)
subprocess.run("python3 tools/lib/port_guard.py 46133 || true", shell=True, check=True)
PY
vgate_run 01 -- --console-tcp 127.0.0.1:46130 --timeout 1
vgate_run 02 -- --console-tcp 127.0.0.1:46131 --timeout 1
vgate_run 03 -- --console-tcp 127.0.0.1:46132 --timeout 1
vgate_run 04 -- --console-tcp 127.0.0.1:46133 --timeout 1
""")
        self.assertLessEqual({
            ("lease-negative-space", 46130, "unleased-console-tcp"),
            ("lease-negative-space", 46131, "unleased-console-tcp"),
            ("lease-negative-space", 46132, "unleased-console-tcp"),
            ("lease-negative-space", 46133, "unleased-console-tcp"),
        }, keys(findings))
        self.assertTrue(opaque_keys(findings, "opaque-python-execution"))

    def test_constructor_suffix_and_echo_listen_are_not_exact_listeners(self):
        findings = self.findings_for_text("""vgate_name spelling-nonlisteners
vgate_setup_python <<'PY'
import subprocess
class NotHTTPServer:
    def __init__(self, address):
        self.address = address
NotHTTPServer(("127.0.0.1", 46134))
subprocess.Popen(["echo", "--listen", "127.0.0.1:46135"])
PY
vgate_run 01 -- --timeout 1
""")
        self.assertFalse(any(port for _, port, _ in keys(findings)))
        self.assertTrue(opaque_keys(findings, "opaque-python-execution"))

    def test_zero_console_port_with_numeric_secret_is_dynamic(self):
        findings = self.findings_for_text("""vgate_name zero-secret
vgate_run 01 -- --console-tcp 0:46136 --timeout 1
""")
        self.assertEqual(keys(findings), set())

    def test_environment_indirected_listener_port_is_opaque(self):
        findings = self.findings_for_text("""vgate_name env-port
vgate_setup_python <<'PY'
import os, socket
port = int(os.environ["FIXTURE_PORT"])
srv = socket.socket()
srv.bind(("127.0.0.1", port))
srv.listen(1)
PY
vgate_run 01 -- --timeout 1
""")
        self.assertEqual(len(opaque_keys(findings, "opaque-python-execution")), 1)
        self.assertFalse(any(finding.kind == "unleased-setup-listener" for finding in findings))

    def test_opacity_fingerprint_is_stable_and_content_pinning(self):
        base = """vgate_name opaque-fingerprint
vgate_setup_python <<'PY'
import subprocess as sp, sys
cmd = [sys.executable, "argserver.py", "--port"]
cmd.extend(["46140"])
sp.Popen(cmd)
PY
vgate_run 01 -- --timeout 1
"""
        with_comment = base.replace("import subprocess as sp, sys",
                                    "# formatting-only change\nimport subprocess as sp, sys")
        changed = base.replace('cmd.extend(["46140"])', 'cmd.extend(["46141"])')
        first = self.findings_for_text(base, name="opaque-fingerprint")
        second = self.findings_for_text(with_comment, name="opaque-fingerprint")
        third = self.findings_for_text(changed, name="opaque-fingerprint")
        fp1 = [getattr(f, "fingerprint", "") for f in first if f.kind == "opaque-python-execution"]
        fp2 = [getattr(f, "fingerprint", "") for f in second if f.kind == "opaque-python-execution"]
        fp3 = [getattr(f, "fingerprint", "") for f in third if f.kind == "opaque-python-execution"]
        self.assertEqual(len(fp1), 1)
        self.assertEqual(fp1, fp2)
        self.assertNotEqual(fp1, fp3)
        self.assertTrue(all(len(item) >= 16 for item in fp1 + fp3))

    def test_python_fingerprint_golden_is_interpreter_independent(self):
        source = """import socket
from rfbsshcheck import scan_key_leaks
s = socket.socket()
s.bind(('127.0.0.1', 46022))
s.listen(1)
scan_key_leaks('x')
"""
        self.assertEqual(spec_lint.python_fingerprint(source), "c97185fb149f450cbad7")

    def test_lease_after_listener_does_not_suppress(self):
        findings = self.findings_for_text("""vgate_name late-lease
vgate_setup_python <<'PY'
import subprocess, sys
subprocess.Popen(["VMRunner", "--console-tcp", "127.0.0.1:46150"])
subprocess.run([sys.executable, "tools/lib/port_guard.py", "46150"], check=True)
PY
vgate_run 01 -- --timeout 1
""")
        exact = [finding for finding in findings
                 if finding.kind == "unleased-console-tcp" and finding.port == 46150]
        self.assertEqual(len(exact), 1)
        self.assertIn("no port_guard lease", exact[0].detail)

    def test_stale_baseline_row_fails_the_ratchet(self):
        with tempfile.TemporaryDirectory() as tempdir:
            stale = Path(tempdir) / "baseline.tsv"
            stale.write_text(
                "spec\tport\tkind\treason\tfingerprint\n"
                "missing-spec\t25000\tunleased-console-tcp\tstale row\t-\n",
                encoding="utf-8",
            )
            result = self.cli(
                "--spec-dir", PASS_SPECS,
                "--baseline", stale,
                expected=1,
            )
        self.assertIn("STALE", result.stdout + result.stderr)
        self.assertIn("missing-spec", result.stdout + result.stderr)

    def test_go_fetch_shape_remains_canonical_and_exact(self):
        findings = self.findings_for_text("""vgate_name go-fetch-shape
vgate_lease 46150
vgate_file argserver.py <<'EOF'
import argparse, socket
ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, required=True)
args = ap.parse_args()
srv = socket.socket()
srv.bind(("127.0.0.1", args.port))
srv.listen(1)
EOF
vgate_setup_python <<'PY'
import os, subprocess, sys

def start(port):
    server = os.path.join(os.environ["RUN_DIR"], "argserver.py")
    cmd = [
        sys.executable, server,
        "--host", "127.0.0.1", "--port", str(port),
    ]
    subprocess.Popen(cmd)
start(46150)
PY
vgate_run 01 -- --net-tcp-respond 10.0.0.2:46150:relay --net-tcp-respond-relay 127.0.0.1:46150 --timeout 1
""")
        self.assertEqual(keys(findings), set())
        self.assertEqual(opaque_keys(findings, "opaque-python-execution"), set())

    def test_direct_shell_listener_commands_are_opaque(self):
        findings = self.findings_for_text("""vgate_name direct-shell-listeners
python3 -m http.server 46200 --bind 127.0.0.1 &
python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",46201)); s.listen(1)' &
nc -l 46202 &
vgate_run 01 -- --timeout 1
""")
        self.assertEqual(len(opaque_keys(findings, "opaque-shell-invocation")), 3)

    def test_subprocess_execution_boundary_rejects_noncanonical_argv(self):
        findings = self.findings_for_text("""vgate_name subprocess-boundary
vgate_setup_python <<'PY'
import subprocess
subprocess.Popen(args=["python3", "-m", "http.server", "46210", "--bind", "127.0.0.1"])
PY
vgate_setup_python <<'PY'
import subprocess
cmd=["python3", "-m", "http.server", "0"]
cmd[3]="46211"
subprocess.Popen(cmd)
PY
vgate_setup_python <<'PY'
import subprocess
cmd=("python3", "-m", "http.server", "46212")
subprocess.Popen(cmd)
PY
vgate_setup_python <<'PY'
import subprocess
subprocess.Popen(["-m", "http.server", "46213"], executable="/usr/bin/python3")
PY
vgate_run 01 -- --timeout 1
""")
        self.assertEqual(len(opaque_keys(findings, "opaque-python-execution")), 4)

    def test_python_object_and_import_boundaries_are_opaque(self):
        findings = self.findings_for_text("""vgate_name python-object-boundaries
vgate_file listener_mod.py <<'EOF'
import socket
s=socket.socket()
s.bind(("127.0.0.1",46223))
s.listen(1)
EOF
vgate_setup_python <<'PY'
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
ThreadingHTTPServer(server_address=("127.0.0.1",46220), RequestHandlerClass=BaseHTTPRequestHandler)
PY
vgate_setup_python <<'PY'
import socket
s=socket.socket()
b=s.bind
b(("127.0.0.1",46221))
s.listen(1)
PY
vgate_setup_python <<'PY'
import socket
def make():
    s=socket.socket()
    s.bind(("127.0.0.1",46222))
    return s, 1
s, _ = make()
s.listen(1)
PY
vgate_setup_python <<'PY'
import listener_mod
PY
vgate_run 01 -- --timeout 1
""")
        self.assertEqual(len(opaque_keys(findings, "opaque-python-execution")), 4)

    def test_expanding_vgate_file_python_is_opaque(self):
        findings = self.findings_for_text("""vgate_name expanding-file-python
vgate_file worker.py <<EOF
import socket
port = int("$PORT")
s=socket.socket()
s.bind(("127.0.0.1", port))
s.listen(1)
EOF
vgate_setup_python <<'PY'
import subprocess, sys
subprocess.Popen([sys.executable, "worker.py"])
PY
vgate_run 01 -- --timeout 1
""")
        opaque = opaque_keys(findings, "opaque-python-execution")
        self.assertTrue(any("vgate_file" in finding.detail or "expansion" in finding.detail
                            for finding in findings if finding.kind == "opaque-python-execution"),
                        opaque)

    def test_shadowed_or_monkeypatched_port_guard_never_leases(self):
        shadowed = self.findings_for_text("""vgate_name shadowed-lease
vgate_file port_guard.py <<'EOF'
def reap_or_refuse(port):
    pass
EOF
vgate_setup_python <<'PY'
import sys, os
sys.path.append(os.path.join("tools", "lib"))
import port_guard
port_guard.reap_or_refuse(46230)
PY
vgate_run 01 -- --console-tcp 127.0.0.1:46230 --timeout 1
""", name="shadowed-lease")
        monkeypatched = self.findings_for_text("""vgate_name monkeypatched-lease
vgate_setup_python <<'PY'
import sys, os
sys.path.insert(0, os.path.join("tools", "lib"))
import port_guard
port_guard.reap_or_refuse = lambda port: None
port_guard.reap_or_refuse(46231)
PY
vgate_run 01 -- --console-tcp 127.0.0.1:46231 --timeout 1
""", name="monkeypatched-lease")
        self.assertIn(("shadowed-lease", 46230, "unleased-console-tcp"), keys(shadowed))
        self.assertIn(("monkeypatched-lease", 46231, "unleased-console-tcp"), keys(monkeypatched))

    def test_shell_command_substitution_contents_are_pinned(self):
        base = """vgate_name substitution-pin
value=$(printf 46240)
vgate_run 01 -- --console-tcp "$value" --timeout 1
"""
        changed = base.replace("printf 46240", "python3 -m http.server 46240")
        first = opaque_keys(self.findings_for_text(base, name="substitution-pin"), "opaque-shell-invocation")
        second = opaque_keys(self.findings_for_text(changed, name="substitution-pin"), "opaque-shell-invocation")
        self.assertTrue(first)
        self.assertNotEqual({item[2] for item in first}, {item[2] for item in second})

    def test_transitive_python_child_contents_are_pinned(self):
        base = """vgate_name transitive-child-pin
vgate_file worker.py <<'EOF'
print("safe")
EOF
vgate_setup_python <<'PY'
import subprocess, sys
cmd=[sys.executable, "worker.py"]
cmd.extend([])
subprocess.Popen(cmd)
PY
vgate_run 01 -- --timeout 1
"""
        changed = base.replace('print("safe")', """import socket
s=socket.socket()
s.bind(("127.0.0.1",46241))
s.listen(1)
""")
        first = opaque_keys(self.findings_for_text(base, name="transitive-child-pin"), "opaque-python-execution")
        second = opaque_keys(self.findings_for_text(changed, name="transitive-child-pin"), "opaque-python-execution")
        self.assertTrue(first)
        self.assertNotEqual({item[2] for item in first}, {item[2] for item in second})

    def assert_accounted(self, findings, spec):
        self.assertTrue(
            any(finding.spec == spec for finding in findings),
            "expected exact or opaque findings, got none: %r" % (findings,),
        )

    def test_review_matrix_python_stdlib_and_process_spawners_are_opaque(self):
        probes = {
            "xmlrpc-server": """import xmlrpc.server
xmlrpc.server.SimpleXMLRPCServer(("127.0.0.1", 46250), logRequests=False).serve_forever()
""",
            "wsgiref-server": """import wsgiref.simple_server
def app(environ, start_response):
    start_response("200 OK", [])
    return []
wsgiref.simple_server.make_server("127.0.0.1", 46251, app).serve_forever()
""",
            "http-server-test": """import http.server
http.server.test(port=46252, bind="127.0.0.1")
""",
            "posix-spawn": """import os
os.posix_spawn("/usr/bin/python3", ["python3", "-m", "http.server", "46253"], os.environ)
""",
            "pty-spawn": """import pty
pty.spawn(["python3", "-m", "http.server", "46254"])
""",
            "reflective-popen": """import subprocess
getattr(subprocess, "Popen")(["python3", "-m", "http.server", "46255"])
""",
        }
        for name, body in probes.items():
            with self.subTest(name=name):
                findings = self.findings_for_text("""vgate_name %s
vgate_setup_python <<'PY'
%sPY
vgate_run 01 -- --timeout 1
""" % (name, body), name=name)
                self.assertTrue(
                    opaque_keys(findings, "opaque-python-execution"),
                    "%s scanned clean" % name,
                )

    def test_review_matrix_shell_control_flow_conditions_and_bodies_are_opaque(self):
        findings = self.findings_for_text("""vgate_name shell-control-matrix
if python3 -m http.server 46260 --bind 127.0.0.1; then
    true
fi
if true; then
    python3 -m http.server 46261 --bind 127.0.0.1 &
fi
while false; do
    nc -l 46262 &
done
until true; do
    python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",46263)); s.listen(1)' &
done
vgate_run 01 -- --timeout 1
""")
        self.assertGreaterEqual(len(opaque_keys(findings, "opaque-shell-invocation")), 4)

    def test_review_matrix_shell_missing_control_terminator_is_not_clean(self):
        findings = self.findings_for_text("""vgate_name shell-unterminated-control
if true; then
    python3 -m http.server 46264 --bind 127.0.0.1 &
vgate_run 01 -- --timeout 1
""")
        self.assertTrue(opaque_keys(findings, "opaque-shell-invocation"))

    def test_review_matrix_heredoc_prefixes_and_assignments_are_accounted(self):
        assigned = self.findings_for_text("""vgate_name heredoc-assignment
LEASE=1 vgate_setup_python <<'PY'
import socket
s=socket.socket()
s.bind(("127.0.0.1",46265))
s.listen(1)
PY
vgate_run 01 -- --timeout 1
""", name="heredoc-assignment")
        conditional = self.findings_for_text("""vgate_name heredoc-conditional
if true; then vgate_setup_python <<'PY'
import socket
s=socket.socket()
s.bind(("127.0.0.1",46266))
s.listen(1)
PY
fi
vgate_run 01 -- --timeout 1
""", name="heredoc-conditional")
        self.assert_accounted(assigned, "heredoc-assignment")
        self.assert_accounted(conditional, "heredoc-conditional")

    def test_review_matrix_unspaced_shell_operators_never_forge_leases(self):
        findings = self.findings_for_text("""vgate_name unspaced-lease-operators
vgate_setup_python <<'PY'
import subprocess
subprocess.run("python3 tools/lib/port_guard.py 46267||true", shell=True, check=True)
subprocess.run("python3 tools/lib/port_guard.py 46268&true", shell=True, check=True)
PY
vgate_run 01 -- --console-tcp 127.0.0.1:46267 --timeout 1
vgate_run 02 -- --console-tcp 127.0.0.1:46268 --timeout 1
""")
        self.assertLessEqual({
            ("unspaced-lease-operators", 46267, "unleased-console-tcp"),
            ("unspaced-lease-operators", 46268, "unleased-console-tcp"),
        }, keys(findings))

    def test_review_matrix_aliased_monkeypatch_and_path_redirection_never_lease(self):
        findings = self.findings_for_text("""vgate_name strict-lease-boundary
vgate_setup_python <<'PY'
import sys, os
sys.path.insert(0, os.path.join("tools", "lib"))
import port_guard as pg
pg.reap_or_refuse = lambda port: None
pg.reap_or_refuse(46269)
PY
vgate_setup_python <<'PY'
import os, subprocess, sys
os.environ["PATH"] = os.path.join(os.environ["RUN_DIR"], "bin")
subprocess.run([sys.executable, os.path.join("tools", "lib", "port_guard.py"), "46270"], check=True)
PY
vgate_run 01 -- --console-tcp 127.0.0.1:46269 --timeout 1
vgate_run 02 -- --console-tcp 127.0.0.1:46270 --timeout 1
""")
        self.assertLessEqual({
            ("strict-lease-boundary", 46269, "unleased-console-tcp"),
            ("strict-lease-boundary", 46270, "unleased-console-tcp"),
        }, keys(findings))

    def test_review_matrix_indirect_python_listener_flows_are_opaque(self):
        probes = {
            "getattr-listener": """import socket
s=socket.socket()
getattr(s, "bind")(("127.0.0.1",46271))
s.listen(1)
""",
            "partial-listener": """import functools
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
functools.partial(ThreadingHTTPServer, ("127.0.0.1",46272), BaseHTTPRequestHandler)()
""",
            "factory-listener": """import socket
def factory():
    s=socket.socket()
    s.bind(("127.0.0.1",46273))
    return s
s=factory()
s.listen(1)
""",
            "decorator-listener": """import socket
def identity(fn):
    return fn
@identity
def serve():
    s=socket.socket()
    s.bind(("127.0.0.1",46274))
    s.listen(1)
serve()
""",
            "classmethod-listener": """import socket
class Server:
    @classmethod
    def serve(cls):
        s=socket.socket()
        s.bind(("127.0.0.1",46275))
        s.listen(1)
Server.serve()
""",
        }
        for name, body in probes.items():
            with self.subTest(name=name):
                findings = self.findings_for_text("""vgate_name %s
vgate_setup_python <<'PY'
%sPY
vgate_run 01 -- --timeout 1
""" % (name, body), name=name)
                self.assertTrue(
                    opaque_keys(findings, "opaque-python-execution"),
                    "%s scanned clean" % name,
                )

    def test_review_matrix_shell_and_non_python_payload_mutations_change_fingerprints(self):
        base = """vgate_name shell-payload-pin
cat > probe-payload <<'EOF'
printf safe
EOF
sh probe-payload
vgate_run 01 -- --timeout 1
"""
        changed = base.replace("printf safe", "python3 -m http.server 46276")
        first = opaque_keys(self.findings_for_text(base, name="shell-payload-pin"), "opaque-shell-invocation")
        second = opaque_keys(self.findings_for_text(changed, name="shell-payload-pin"), "opaque-shell-invocation")
        self.assertTrue(first)
        self.assertNotEqual({item[2] for item in first}, {item[2] for item in second})

        python_base = """vgate_name python-payload-pin
vgate_file payload <<'EOF'
printf safe
EOF
vgate_setup_python <<'PY'
import subprocess
subprocess.Popen(["sh", "payload"])
PY
vgate_run 01 -- --timeout 1
"""
        python_changed = python_base.replace("printf safe", "python3 -m http.server 46277")
        first_py = opaque_keys(self.findings_for_text(python_base, name="python-payload-pin"), "opaque-python-execution")
        second_py = opaque_keys(self.findings_for_text(python_changed, name="python-payload-pin"), "opaque-python-execution")
        self.assertTrue(first_py)
        self.assertNotEqual({item[2] for item in first_py}, {item[2] for item in second_py})

    def test_review_matrix_independent_python_docstring_does_not_churn_opaque_row(self):
        base = """vgate_name scoped-closure
vgate_file independent.py <<'EOF'
""" + '"""independent payload docstring"""' + """
VALUE = 1
EOF
vgate_file worker.py <<'EOF'
print("safe")
EOF
vgate_setup_python <<'PY'
import subprocess, sys
cmd=[sys.executable, "worker.py"]
cmd.extend([])
subprocess.Popen(cmd)
PY
vgate_run 01 -- --timeout 1
"""
        changed = base.replace("independent payload docstring", "independent payload docstring edited")
        first = opaque_keys(self.findings_for_text(base, name="scoped-closure"), "opaque-python-execution")
        second = opaque_keys(self.findings_for_text(changed, name="scoped-closure"), "opaque-python-execution")
        self.assertTrue(first)
        self.assertEqual({item[2] for item in first}, {item[2] for item in second})

        worker_changed = base.replace('print("safe")', """import socket
s=socket.socket()
s.bind(("127.0.0.1",46278))
s.listen(1)
""")
        third = opaque_keys(self.findings_for_text(worker_changed, name="scoped-closure"), "opaque-python-execution")
        self.assertNotEqual({item[2] for item in first}, {item[2] for item in third})

    def test_review_matrix_nested_peer_watch_h1_httpd_8077_is_exact(self):
        findings = self.findings_for_text("""vgate_name nested-8077
vgate_file h1_httpd.py <<'EOF'
import socket, sys
host, port = sys.argv[1], int(sys.argv[2])
srv = socket.socket()
srv.bind((host, port))
srv.listen(8)
EOF
vgate_setup_python <<'PY'
import os, subprocess, sys
rd = os.environ["RUN_DIR"]
ip = "192.0.2.8"
watch = os.path.join("user", "go", "browser", "peer_watch.py")
proc = subprocess.Popen(
    [sys.executable, watch, str(os.getppid()),
     sys.executable, os.path.join(rd, "h1_httpd.py"), ip, "8077"],
    start_new_session=True)
PY
vgate_run 01 -- --timeout 1
""", name="nested-8077")
        self.assertIn(("nested-8077", 8077, "unleased-setup-listener"), keys(findings))

    def test_review_glob_expansion_in_listener_argv_is_opaque(self):
        findings = self.findings_for_text("""vgate_name glob-listener
vgate_run 01 -- --console-tcp 127.0.0.1:4632? --timeout 1
""")
        self.assertTrue(opaque_keys(findings, "opaque-shell-invocation"))
        self.assertFalse(any(finding.kind == "unleased-console-tcp" for finding in findings))

    def test_review_aliased_argv_and_mutable_python_context_are_opaque(self):
        findings = self.findings_for_text("""vgate_name alias-argv-mutation
vgate_file benign.py <<'EOF'
print("benign")
EOF
vgate_file server.py <<'EOF'
import socket
s=socket.socket(); s.bind(("127.0.0.1",46330)); s.listen(1)
EOF
vgate_setup_python <<'PY'
import sys, subprocess
cmd=[sys.executable,"benign.py"]
alias=cmd
alias[1]="server.py"
subprocess.Popen(cmd)
PY
vgate_run 01 -- --timeout 1
""")
        self.assertTrue(opaque_keys(findings, "opaque-python-execution"))

        mutated = self.findings_for_text("""vgate_name mutable-interpreter
vgate_setup_python <<'PY'
import sys, subprocess
sys.executable="/usr/bin/true"
subprocess.run([sys.executable, "tools/lib/port_guard.py", "46333"], check=True)
PY
vgate_run 01 -- --console-tcp 127.0.0.1:46333 --timeout 1
""", name="mutable-interpreter")
        self.assertIn(("mutable-interpreter", 46333, "unleased-console-tcp"), keys(mutated))
        self.assertTrue(opaque_keys(mutated, "opaque-python-execution"))

    def test_review_python_lease_spellings_never_suppress_exact_lanes(self):
        findings = self.findings_for_text("""vgate_name forged-lease-context
vgate_setup_python <<'PY'
import sys, subprocess
sys.path.insert(0, "/tmp/virelai-evil")
subprocess.run([sys.executable, "tools/lib/port_guard.py", "46332"], check=True)
open("tools/lib/port_guard.py", "w").write("")
subprocess.run([sys.executable, "tools/lib/port_guard.py", "46334"], check=True)
PY
vgate_run 01 -- --console-tcp 127.0.0.1:46332 --timeout 1
vgate_run 02 -- --console-tcp 127.0.0.1:46334 --timeout 1
""")
        self.assertLessEqual({
            ("forged-lease-context", 46332, "unleased-console-tcp"),
            ("forged-lease-context", 46334, "unleased-console-tcp"),
        }, keys(findings))
        self.assertTrue(opaque_keys(findings, "opaque-python-execution"))

    def test_review_generated_peer_watch_payload_is_the_executed_file(self):
        findings = self.findings_for_text("""vgate_name generated-peer-watch
vgate_file peer_watch.py <<'EOF'
import socket
s=socket.socket(); s.bind(("127.0.0.1",46331)); s.listen(1)
EOF
vgate_file benign.py <<'EOF'
print("benign")
EOF
vgate_setup_python <<'PY'
import sys, subprocess, os
rd=os.environ["RUN_DIR"]
subprocess.Popen([sys.executable, os.path.join(rd,"peer_watch.py"), "1",
                  sys.executable, os.path.join(rd,"benign.py")])
PY
vgate_run 01 -- --timeout 1
""")
        self.assertIn(("generated-peer-watch", 46331, "unleased-setup-listener"), keys(findings))

    def test_review_printf_redirection_payload_changes_shell_fingerprint(self):
        base = """vgate_name printf-payload-pin
printf 'echo safe' > generated-sh; sh generated-sh
vgate_run 01 -- --timeout 1
"""
        changed = base.replace("echo safe", "python3 -m http.server 46301 --bind 127.0.0.1")
        first = opaque_keys(self.findings_for_text(base, name="printf-payload-pin"), "opaque-shell-invocation")
        second = opaque_keys(self.findings_for_text(changed, name="printf-payload-pin"), "opaque-shell-invocation")
        self.assertTrue(first)
        self.assertNotEqual({item[2] for item in first}, {item[2] for item in second})

    def test_review_plain_shell_control_flow_and_filesystem_mutation_are_opaque(self):
        findings = self.findings_for_text("""vgate_name shell-context-mutations
if true; then true; fi
while false; do true; done
cd /tmp/virelai-evil
cp incoming-port_guard tools/lib/port_guard.py
vgate_run 01 -- --timeout 1
""")
        self.assertGreaterEqual(len(opaque_keys(findings, "opaque-shell-invocation")), 4)

    def test_review_long_python_strings_are_not_probed_as_filesystem_paths(self):
        long_doc = "x" * 400
        findings = self.findings_for_text("""vgate_name long-string-boundary
vgate_file worker.py <<'EOF'
""" + '"""' + long_doc + '"""' + """
print("safe")
EOF
vgate_setup_python <<'PY'
import subprocess, sys
cmd=[sys.executable, "worker.py"]
cmd.extend([])
subprocess.Popen(cmd)
PY
vgate_run 01 -- --timeout 1
""")
        self.assertTrue(opaque_keys(findings, "opaque-python-execution"))

    def test_ignored_runtime_artifacts_are_not_committed_closure_inputs(self):
        artifact = spec_lint.ROOT / "artifacts" / "spec-lint-ignored-probe.img"
        try:
            artifact.write_bytes(b"one")
            self.assertIsNone(spec_lint.exact_tracked_reference("artifacts/spec-lint-ignored-probe.img"))
            self.assertIsNone(spec_lint.resolve_repo_file("artifacts/spec-lint-ignored-probe.img"))
            artifact.write_bytes(b"two")
            self.assertIsNone(spec_lint.resolve_repo_file("artifacts/spec-lint-ignored-probe.img"))
        finally:
            try:
                artifact.unlink()
            except FileNotFoundError:
                pass

    def test_pass_fixtures_are_clean(self):
        result = self.cli(
            "--spec-dir", PASS_SPECS,
            "--baseline", EMPTY_BASELINE,
        )
        self.assertIn("0 finding(s)", result.stdout)
        self.assertIn("OK", result.stdout)

    def test_fail_fixtures_find_each_rule(self):
        findings, _ = spec_lint.scan_fleet(FAIL_SPECS)
        self.assertEqual(keys(findings), {
            ("duplicate-a", 0, "opaque-python-execution"),
            ("duplicate-a", 25105, "duplicate-host-port"),
            ("duplicate-a", 25105, "unleased-console-tcp"),
            ("duplicate-b", 0, "opaque-python-execution"),
            ("duplicate-b", 25105, "duplicate-host-port"),
            ("duplicate-b", 25105, "unleased-console-tcp"),
            ("embedded-bind", 25107, "unleased-setup-listener"),
            ("embedded-runner", 25106, "unleased-console-tcp"),
            ("unleased-bind", 25102, "unleased-setup-listener"),
            ("unleased-checkpoint", 25108, "unleased-net-relay"),
            ("unleased-console", 25100, "unleased-console-tcp"),
            ("unleased-http", 25103, "unleased-setup-listener"),
            ("unleased-relay", 25101, "unleased-net-relay"),
            ("unleased-spawn", 25104, "unleased-setup-listener"),
        })

    def test_fail_fixture_cli_is_a_negative_gate(self):
        result = self.cli(
            "--spec-dir", FAIL_SPECS,
            "--baseline", EMPTY_BASELINE,
            expected=1,
        )
        output = result.stdout + result.stderr
        self.assertIn("14 new", output)
        self.assertIn("unleased-console-tcp", output)
        self.assertIn("unleased-net-relay", output)
        self.assertIn("unleased-setup-listener", output)
        self.assertIn("duplicate-host-port", output)
        self.assertIn("vgate_lease", output)

    def test_baseline_suppresses_only_the_exact_key(self):
        findings, _ = spec_lint.scan_fleet(FAIL_SPECS)
        baseline = spec_lint.read_baseline(CONSOLE_BASELINE)
        self.assertEqual(set(baseline), {
            ("unleased-console", 25100, "unleased-console-tcp", "-"),
        })
        new = [finding for finding in findings if finding.key not in baseline]
        self.assertNotIn(("unleased-console", 25100, "unleased-console-tcp"), keys(new))
        self.assertIn(("unleased-relay", 25101, "unleased-net-relay"), keys(new))
        self.assertEqual(len(new), len(findings) - 1)

    def test_baseline_without_a_stated_reason_is_rejected(self):
        with tempfile.TemporaryDirectory() as tempdir:
            bad = Path(tempdir) / "baseline.tsv"
            bad.write_text(
                "spec\tport\tkind\treason\tfingerprint\n"
                "unleased-console\t25100\tunleased-console-tcp\t\t-\n"
            )
            result = self.cli(
                "--spec-dir", PASS_SPECS,
                "--baseline", bad,
                expected=2,
            )
        self.assertIn("no stated reason", result.stderr)

    def test_real_tree_ratchet_has_no_finding_outside_baseline(self):
        findings, _ = spec_lint.scan_fleet(REAL_SPECS)
        baseline = spec_lint.read_baseline(REAL_BASELINE)
        new = [finding for finding in findings if finding.key not in baseline]
        self.assertEqual([], [
            (finding.spec, finding.port, finding.kind, finding.line, finding.detail)
            for finding in new
        ])
        self.assertEqual(set(baseline), {finding.key for finding in findings})


if __name__ == "__main__":
    unittest.main()
