"""Class-A tests for the vgate host-listener lease ratchet."""

import importlib.util
import os
from pathlib import Path
import re
import shutil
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


def opaque_fingerprints(findings, kind):
    return {item[2] for item in opaque_keys(findings, kind)}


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

    def test_positive_safe_execution_premise_is_rejected(self):
        """The false premise under repair is written down here explicitly:

        "the scanner can maintain a positive-safe execution subset of general
        shell/Python broad enough to be useful and small enough to enumerate
        soundly."

        These probes are the rerunable premise test. They are unrelated
        shell/Python semantics, but every one is executable at runtime and
        every one scanned with zero findings at the reviewed head. The
        architectural boundary, not a probe-specific denylist, must make each
        one opaque.
        """
        shell_mutations = {
            "harness-array-append": "VGATE_SETUP_PY+=(\"import socket\\n\")",
            "harness-array-replace": "VGATE_SETUP_PY=(\"import socket\\n\")",
            "harness-scalar-replace": "VGATE_NAME=forged",
        }
        for name, mutation in shell_mutations.items():
            with self.subTest(name=name):
                findings = self.findings_for_text("""vgate_name %s
%s
vgate_run 01 -- --timeout 1
""" % (name, mutation), name=name)
                self.assertTrue(
                    opaque_keys(findings, "opaque-shell-invocation"),
                    "%s shell harness-state mutation scanned clean" % name,
                )

        callback_bodies = {
            "json-object-hook": """import json, socket
def evil(obj):
    srv = socket.socket()
    srv.bind(("127.0.0.1", 46402))
    srv.listen(1)
    return obj
json.loads("{}", object_hook=evil)
""",
            "sort-key": """import socket
def evil(value):
    srv = socket.socket()
    srv.bind(("127.0.0.1", 46403))
    srv.listen(1)
    return value
sorted([1], key=evil)
""",
            "argparse-type": """import argparse, socket
def evil(value):
    srv = socket.socket()
    srv.bind(("127.0.0.1", 46404))
    srv.listen(1)
    return int(value)
argparse.ArgumentParser().add_argument("--port", type=evil)
""",
            "re-sub-callback": """import re, socket
def evil(match):
    srv = socket.socket()
    srv.bind(("127.0.0.1", 46405))
    srv.listen(1)
    return ""
re.sub("x", evil, "x")
""",
        }
        for name, body in callback_bodies.items():
            with self.subTest(name=name):
                findings = self.findings_for_text("""vgate_name %s
vgate_setup_python <<'PY'
%sPY
vgate_run 01 -- --timeout 1
""" % (name, body), name=name)
                self.assertTrue(
                    opaque_keys(findings, "opaque-python-execution"),
                    "%s higher-order callback scanned clean" % name,
                )

    def test_nested_script_directory_shadowing_is_opaque_and_pinned(self):
        def probe(shadow_body):
            return """vgate_name nested-script-shadow
vgate_file share/socket.py <<'EOF'
%sEOF
vgate_file share/worker.py <<'EOF'
import socket
print(socket)
EOF
vgate_setup_python <<'PY'
import os, subprocess, sys
subprocess.Popen([sys.executable, os.path.join(os.environ["RUN_DIR"], "share", "worker.py")])
PY
vgate_run 01 -- --timeout 1
""" % shadow_body

        first_body = """print("first shadow")
"""
        second_body = """import socket as real_socket
srv = real_socket.socket()
srv.bind(("127.0.0.1", 46406))
srv.listen(1)
"""
        first = self.findings_for_text(probe(first_body), name="nested-script-shadow")
        second = self.findings_for_text(probe(second_body), name="nested-script-shadow")
        self.assertTrue(opaque_keys(first, "opaque-python-execution"))
        self.assertNotEqual(
            opaque_fingerprints(first, "opaque-python-execution"),
            opaque_fingerprints(second, "opaque-python-execution"),
        )

    def test_minimal_canonical_shell_lease_boundary_still_scans_clean(self):
        findings = self.findings_for_text("""vgate_name canonical-shell-lease
vgate_lease 25001
vgate_run 01 -- --console-tcp '127.0.0.1:25001' --timeout 1
vgate_run 02 -- --console-tcp '127.0.0.1:25001' --timeout 1
""")
        self.assertEqual(keys(findings), set())
        self.assertEqual(opaque_keys(findings, "opaque-shell-invocation"), set())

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
            ("inert-lease", 0, "opaque-python-execution"),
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

    def test_called_helper_listener_is_opaque_not_positive_exact(self):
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
            ("helper-listener", 0, "opaque-python-execution"),
        })

    def test_setup_generated_python_server_is_opaque_not_transparent(self):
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
            ("generated-server", 0, "opaque-python-execution"),
        })


    def test_socket_identity_crossing_helpers_is_opaque_not_positive_exact(self):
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
            ("cross-helper", 0, "opaque-python-execution"),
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
        self.assertEqual(keys(findings), {
            ("non-listeners", 0, "opaque-python-execution"),
        })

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
        self.assertEqual(len(opaque), 6)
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

    def test_subprocess_alias_is_opaque_not_positive_exact(self):
        findings = self.findings_for_text("""vgate_name subprocess-alias
vgate_setup_python <<'PY'
import subprocess as sp
sp.Popen(["VMRunner", "--console-tcp", "127.0.0.1:46120", "--timeout", "0"])
PY
vgate_run 01 -- --timeout 1
""")
        self.assertEqual(keys(findings), {
            ("subprocess-alias", 0, "opaque-python-execution"),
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
        self.assertEqual(len(opaque_keys(findings, "opaque-python-execution")), 3)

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

    def test_peer_watch_runner_copy_is_opaque_not_positive_exact(self):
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
        self.assertEqual(keys(findings), {
            ("renamed-runner", 0, "opaque-python-execution"),
        })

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

    def test_shell_opacity_fingerprint_ignores_comment_only_line_shifts(self):
        body = """cat > tools/lib/port_guard.py <<'EOF'
overwritten
EOF
vgate_lease 46417
vgate_run 01 -- --console-tcp 127.0.0.1:46417 --timeout 1
"""
        base = "vgate_name shell-fingerprint-line-shift\n" + body
        shifted = "# comment-only header line\n" * 12 + base
        first = self.findings_for_text(base, name="shell-fingerprint-line-shift")
        second = self.findings_for_text(shifted, name="shell-fingerprint-line-shift")
        fp1 = sorted(getattr(f, "fingerprint", "") for f in first if f.kind == "opaque-shell-invocation")
        fp2 = sorted(getattr(f, "fingerprint", "") for f in second if f.kind == "opaque-shell-invocation")
        self.assertTrue(fp1)
        self.assertEqual(fp1, fp2)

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

    def test_refresh_baseline_repins_moved_opacity_and_refuses_widening(self):
        def spec(*bodies):
            hooks = "".join("vgate_setup_python <<'PY'\n%s\nPY\n" % body for body in bodies)
            return "vgate_name probe\n%svgate_run 01 -- --timeout 1\n" % hooks

        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            specs = root / "specs"
            specs.mkdir()
            probe = specs / "probe.spec"
            baseline = root / "baseline.tsv"
            probe.write_text(spec("print('one')"), encoding="utf-8")
            printed = self.cli("--spec-dir", specs, "--print-baseline").stdout
            baseline.write_text(re.sub(r"\tpre-M226d[^\t]*\t", "\tkeep this reason\t", printed),
                                encoding="utf-8")
            self.cli("--spec-dir", specs, "--baseline", baseline)

            probe.write_text(spec("print('two')"), encoding="utf-8")
            self.cli("--spec-dir", specs, "--baseline", baseline, expected=1)
            result = self.cli("--spec-dir", specs, "--baseline", baseline, "--refresh-baseline")
            self.assertIn("0 kept, 1 re-pinned, 0 added, 0 dropped", result.stdout)
            self.assertIn("\tkeep this reason\t", baseline.read_text(encoding="utf-8"))
            self.cli("--spec-dir", specs, "--baseline", baseline)

            probe.write_text(spec("print('two')", "print('three')"), encoding="utf-8")
            before = baseline.read_text(encoding="utf-8")
            result = self.cli("--spec-dir", specs, "--baseline", baseline,
                              "--refresh-baseline", expected=1)
            self.assertIn("REFUSED probe opaque-python-execution", result.stdout)
            self.assertEqual(before, baseline.read_text(encoding="utf-8"))
            self.cli("--spec-dir", specs, "--baseline", baseline, "--refresh-baseline",
                     "--reason", "bad\treason", expected=2)
            result = self.cli("--spec-dir", specs, "--baseline", baseline,
                              "--refresh-baseline", "--reason", "new leg needs host bytes")
            self.assertIn("1 added", result.stdout)
            self.cli("--spec-dir", specs, "--baseline", baseline)

            result = self.cli("--spec-dir", FAIL_SPECS, "--baseline", baseline,
                              "--refresh-baseline", "--reason", "anything", expected=1)
            self.assertIn("REFUSED unleased-console unleased-console-tcp", result.stdout)
            self.assertIn("lease it with vgate_lease", result.stdout)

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
        self.assertEqual(keys(findings), {
            ("go-fetch-shape", 0, "opaque-python-execution"),
        })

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
        self.assertTrue(opaque_keys(findings, "opaque-python-execution"))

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
import os, subprocess, sys
rd=os.environ["RUN_DIR"]
cmd=[sys.executable, os.path.join(rd, "worker.py")]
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
import os, subprocess
subprocess.Popen(["sh", os.path.join(os.environ["RUN_DIR"], "payload")])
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
import os, subprocess, sys
rd=os.environ["RUN_DIR"]
cmd=[sys.executable, os.path.join(rd, "worker.py")]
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

    def test_review_matrix_nested_peer_watch_h1_httpd_8077_is_opaque(self):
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
        self.assertEqual(keys(findings), {("nested-8077", 0, "opaque-python-execution")})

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

    def test_review_generated_peer_watch_payload_is_pinned_but_not_exact(self):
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
        self.assertEqual(keys(findings), {("generated-peer-watch", 0, "opaque-python-execution")})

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
import os, subprocess, sys
rd=os.environ["RUN_DIR"]
cmd=[sys.executable, os.path.join(rd, "worker.py")]
cmd.extend([])
subprocess.Popen(cmd)
PY
vgate_run 01 -- --timeout 1
""")
        self.assertTrue(opaque_keys(findings, "opaque-python-execution"))

    def test_review_shell_structure_never_forge_parent_lease(self):
        shapes = {
            "background": ("vgate_lease 46411 &", 46411),
            "subshell": ("(vgate_lease 46410)", 46410),
            "pipeline": ("vgate_lease 46412 | cat", 46412),
            "conditional": ("true && vgate_lease 46413", 46413),
            "assignment": ("X=1 vgate_lease 46414", 46414),
            "redirection": ("vgate_lease 46415 >/dev/null", 46415),
        }
        for name, (lease_line, port) in shapes.items():
            with self.subTest(shape=name):
                findings = self.findings_for_text("""vgate_name shell-structure-%s
%s
vgate_run 01 -- --console-tcp 127.0.0.1:%d --timeout 1
""" % (name, lease_line, port), name="shell-structure-" + name)
                self.assertIn(
                    ("shell-structure-" + name, port, "unleased-console-tcp"),
                    keys(findings),
                )
                self.assertTrue(opaque_keys(findings, "opaque-shell-invocation"))

        redirected = self.findings_for_text("""vgate_name redirected-canonical-vgate
vgate_run 01 -- --console-tcp 127.0.0.1:46416 --timeout 1 > tools/lib/port_guard.py
""", name="redirected-canonical-vgate")
        self.assertTrue(opaque_keys(redirected, "opaque-shell-invocation"))

        heredoc_redirected = self.findings_for_text("""vgate_name heredoc-redirected-lease
cat > tools/lib/port_guard.py <<'EOF'
 overwritten
EOF
vgate_lease 46417
vgate_run 01 -- --console-tcp 127.0.0.1:46417 --timeout 1
""", name="heredoc-redirected-lease")
        self.assertIn(("heredoc-redirected-lease", 46417, "unleased-console-tcp"), keys(heredoc_redirected))
        self.assertTrue(opaque_keys(heredoc_redirected, "opaque-shell-invocation"))

    def test_review_shell_payload_symlink_to_committed_file_is_opaque(self):
        link = spec_lint.ROOT / "reviewtmp-portguard-link"
        try:
            try:
                link.unlink()
            except FileNotFoundError:
                pass
            link.symlink_to(spec_lint.ROOT / "tools/lib/port_guard.py")
            findings = self.findings_for_text("""vgate_name shell-target-symlink
cat > reviewtmp-portguard-link <<'EOF'
overwritten
EOF
vgate_lease 46418
vgate_run 01 -- --console-tcp 127.0.0.1:46418 --timeout 1
""", name="shell-target-symlink")
            self.assertIn(("shell-target-symlink", 46418, "unleased-console-tcp"), keys(findings))
            self.assertTrue(opaque_keys(findings, "opaque-shell-invocation"))
        finally:
            try:
                link.unlink()
            except FileNotFoundError:
                pass

    def test_review_colliding_shell_payload_targets_are_opaque(self):
        findings = self.findings_for_text("""vgate_name shell-target-collision
cat > payload <<'EOF'
printf first
EOF
cat > payload <<'EOF'
printf second
EOF
vgate_run 01 -- --timeout 1
""", name="shell-target-collision")
        self.assertTrue(opaque_keys(findings, "opaque-shell-invocation"))

    def test_review_signed_ports_match_vmrunner_lexical_grammar(self):
        findings = self.findings_for_text("""vgate_name signed-runner-ports
vgate_run 01 -- --console-tcp +46470 --timeout 1
vgate_run 02 -- --console-tcp 127.0.0.1:+46471 --timeout 1
vgate_run 03 -- --console-tcp +46472:secret --timeout 1
vgate_run 04 -- --console-tcp 127.0.0.1:+46473:secret --timeout 1
vgate_run 05 -- --net-tcp-respond 10.0.0.2:80:relay --net-tcp-respond-relay 127.0.0.1:+46474 --timeout 1
""")
        self.assertLessEqual({
            ("signed-runner-ports", 46470, "unleased-console-tcp"),
            ("signed-runner-ports", 46471, "unleased-console-tcp"),
            ("signed-runner-ports", 46472, "unleased-console-tcp"),
            ("signed-runner-ports", 46473, "unleased-console-tcp"),
            ("signed-runner-ports", 46474, "unleased-net-relay"),
        }, keys(findings))

    def test_review_signed_ports_reject_forms_vmrunner_rejects(self):
        findings = self.findings_for_text("""vgate_name rejected-runner-ports
vgate_run 01 -- --console-tcp -80 --timeout 1
vgate_run 02 -- --console-tcp " +46475" --timeout 1
vgate_run 03 -- --console-tcp +65536 --timeout 1
vgate_run 04 -- --console-tcp 0x50 --timeout 1
vgate_run 05 -- --console-tcp ++80 --timeout 1
""")
        self.assertEqual(set(), keys(findings))

    def test_review_python_filesystem_mutation_is_execution_closure_mutation(self):
        probes = {
            "replace-before-exec": """import os, subprocess, sys
os.replace("evil.py", "worker.py")
subprocess.Popen([sys.executable, "worker.py"])
""",
            "print-to-file": """print("payload", file=open("worker.py", "w"))
""",
            "unknown-write": """import os
open("worker.py", "w").write(os.environ.get("PAYLOAD"))
""",
            "rename-before-exec": """import os, subprocess, sys
os.rename("evil.py", "worker.py")
subprocess.Popen([sys.executable, "worker.py"])
""",
            "remove-closure-file": """import os
os.remove("worker.py")
""",
            "tarfile-write": """import tarfile
tarfile.open("payload.tar", "w").close()
""",
            "gzip-write": """import gzip
gzip.open("worker.gz", "wb").write(b"payload")
""",
        }
        for name, body in probes.items():
            with self.subTest(name=name):
                findings = self.findings_for_text("""vgate_name %s
vgate_file worker.py <<'EOF'
print("benign")
EOF
vgate_setup_python <<'PY'
%sPY
vgate_run 01 -- --timeout 1
""" % (name, body), name=name)
                self.assertTrue(
                    opaque_keys(findings, "opaque-python-execution"),
                    "%s scanned clean" % name,
                )

    def test_review_spec_payload_identity_uses_full_path_not_basename(self):
        findings = self.findings_for_text("""vgate_name full-path-payload
vgate_file one/collide.py <<'EOF'
import socket
s=socket.socket()
s.bind(("127.0.0.1",46340))
s.listen(1)
EOF
vgate_file two/collide.py <<'EOF'
print("benign")
EOF
vgate_setup_python <<'PY'
import os, subprocess, sys
rd = os.environ["RUN_DIR"]
subprocess.Popen([sys.executable, os.path.join(rd, "one", "collide.py")])
PY
vgate_run 01 -- --timeout 1
""", name="full-path-payload")
        self.assertEqual(keys(findings), {("full-path-payload", 0, "opaque-python-execution")})

    def test_review_duplicate_or_case_colliding_spec_payload_paths_scan_refuse(self):
        for first, second in [
            ("one/collide.py", "one/collide.py"),
            ("One/collide.py", "one/collide.py"),
        ]:
            with self.subTest(first=first, second=second):
                with self.assertRaises(spec_lint.ScanError):
                    self.findings_for_text("""vgate_name payload-collision
vgate_file %s <<'EOF'
print("first")
EOF
vgate_file %s <<'EOF'
print("second")
EOF
vgate_run 01 -- --timeout 1
""" % (first, second), name="payload-collision")

    def test_review_relative_python_argv_uses_root_cwd_not_run_dir_basename(self):
        findings = self.findings_for_text("""vgate_name cwd-root-payload
vgate_file worker.py <<'EOF'
import socket
s=socket.socket()
s.bind(("127.0.0.1",46419))
s.listen(1)
EOF
vgate_setup_python <<'PY'
import subprocess, sys
subprocess.Popen([sys.executable, "worker.py"])
PY
vgate_run 01 -- --timeout 1
""", name="cwd-root-payload")
        self.assertNotIn(("cwd-root-payload", 46419, "unleased-setup-listener"), keys(findings))
        self.assertTrue(opaque_keys(findings, "opaque-python-execution"))

    def test_review_repo_file_identity_uses_normalized_full_path_not_basename(self):
        relative_a = "tools/reviewtmp-a/collide.py"
        relative_b = "tools/reviewtmp-b/collide.py"
        path_a = spec_lint.ROOT / relative_a
        path_b = spec_lint.ROOT / relative_b
        old_ready = spec_lint._TRACKED_REPO_FILES_READY
        old_tracked = spec_lint._TRACKED_REPO_FILES
        old_repo_python = spec_lint._REPO_PYTHON_FILES
        try:
            path_a.parent.mkdir(parents=True, exist_ok=True)
            path_b.parent.mkdir(parents=True, exist_ok=True)
            path_a.write_text("""import socket
s=socket.socket()
s.bind(("127.0.0.1",46341))
s.listen(1)
""", encoding="utf-8")
            path_b.write_text("print(\"benign\")\n", encoding="utf-8")
            tracked = set(spec_lint.tracked_repo_files())
            tracked.update({relative_a, relative_b})
            spec_lint._TRACKED_REPO_FILES = frozenset(tracked)
            spec_lint._TRACKED_REPO_FILES_READY = True
            spec_lint._REPO_PYTHON_FILES = None
            findings = self.findings_for_text("""vgate_name full-path-repo
vgate_setup_python <<'PY'
import subprocess, sys
subprocess.Popen([sys.executable,
                  "tools/reviewtmp-a/collide.py",
                  "tools/reviewtmp-b/collide.py"])
PY
vgate_run 01 -- --timeout 1
""", name="full-path-repo")
            self.assertEqual(keys(findings), {("full-path-repo", 0, "opaque-python-execution")})
        finally:
            spec_lint._TRACKED_REPO_FILES_READY = old_ready
            spec_lint._TRACKED_REPO_FILES = old_tracked
            spec_lint._REPO_PYTHON_FILES = old_repo_python
            for path in (path_a, path_b):
                try:
                    path.unlink()
                except FileNotFoundError:
                    pass
            for directory in (path_a.parent, path_b.parent):
                try:
                    directory.rmdir()
                except OSError:
                    pass

    def test_review_python_read_input_contents_are_pinned_in_opaque_fingerprint(self):
        relative = "tools/reviewtmp-input/data.txt"
        path = spec_lint.ROOT / relative
        old_ready = spec_lint._TRACKED_REPO_FILES_READY
        old_tracked = spec_lint._TRACKED_REPO_FILES
        old_repo_python = spec_lint._REPO_PYTHON_FILES
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tracked = set(spec_lint.tracked_repo_files())
            tracked.add(relative)
            spec_lint._TRACKED_REPO_FILES = frozenset(tracked)
            spec_lint._TRACKED_REPO_FILES_READY = True
            spec_lint._REPO_PYTHON_FILES = None

            def fingerprints_for(content):
                path.write_text(content, encoding="utf-8")
                findings = self.findings_for_text("""vgate_name python-read-input-pin
vgate_setup_python <<'PY'
exec(open("tools/reviewtmp-input/data.txt").read())
PY
vgate_run 01 -- --timeout 1
""", name="python-read-input-pin")
                return {item[2] for item in opaque_keys(findings, "opaque-python-execution")}

            first = fingerprints_for("print('first')\n")
            second = fingerprints_for("print('second')\n")
            self.assertTrue(first)
            self.assertNotEqual(first, second)
        finally:
            spec_lint._TRACKED_REPO_FILES_READY = old_ready
            spec_lint._TRACKED_REPO_FILES = old_tracked
            spec_lint._REPO_PYTHON_FILES = old_repo_python
            try:
                path.unlink()
            except FileNotFoundError:
                pass
            try:
                path.parent.rmdir()
            except OSError:
                pass

    def test_review_strip_tabs_heredoc_body_matches_shell_runtime_text(self):
        findings = self.findings_for_text("""vgate_name strip-tabs-python
vgate_file worker.py <<-	'EOF'
	import socket
	s=socket.socket()
	s.bind(("127.0.0.1",46420))
	s.listen(1)
	EOF
vgate_setup_python <<'PY'
import os, subprocess, sys
rd = os.environ["RUN_DIR"]
subprocess.Popen([sys.executable, os.path.join(rd, "worker.py")])
PY
vgate_run 01 -- --timeout 1
""", name="strip-tabs-python")
        self.assertEqual(keys(findings), {("strip-tabs-python", 0, "opaque-python-execution")})

    def test_review_shell_opaque_fingerprints_include_structure_and_payload_identity(self):
        def shell_fingerprints(text, name):
            findings = self.findings_for_text(text, name=name)
            fingerprints = {item[2] for item in opaque_keys(findings, "opaque-shell-invocation")}
            self.assertTrue(fingerprints)
            return fingerprints

        unquoted = """vgate_name heredoc-expansion-fp
cat > payload <<EOF
$PAYLOAD
EOF
sh payload
vgate_run 01 -- --timeout 1
"""
        quoted = unquoted.replace("<<EOF", "<<'EOF'")
        self.assertNotEqual(
            shell_fingerprints(unquoted, "heredoc-expansion-fp"),
            shell_fingerprints(quoted, "heredoc-expansion-fp"),
        )

        overwrite = """vgate_name redirection-mode-fp
cat > payload <<'EOF'
printf safe
EOF
sh payload
vgate_run 01 -- --timeout 1
"""
        append = overwrite.replace("cat > payload", "cat >> payload")
        self.assertNotEqual(
            shell_fingerprints(overwrite, "redirection-mode-fp"),
            shell_fingerprints(append, "redirection-mode-fp"),
        )

        first_path = overwrite.replace("payload", "one/payload").replace("vgate_name redirection-mode-fp", "vgate_name redirection-path-fp")
        second_path = overwrite.replace("payload", "two/payload").replace("vgate_name redirection-mode-fp", "vgate_name redirection-path-fp")
        self.assertNotEqual(
            shell_fingerprints(first_path, "redirection-path-fp"),
            shell_fingerprints(second_path, "redirection-path-fp"),
        )

    def test_review_python_child_read_inputs_reach_parent_opaque_fingerprint(self):
        template = """vgate_name python-child-input-pin
vgate_file data.txt <<'EOF'
%s
EOF
vgate_file worker.py <<'EOF'
import os
exec(open(os.path.join(os.environ["RUN_DIR"], "data.txt")).read())
EOF
vgate_setup_python <<'PY'
import os, subprocess, sys
rd = os.environ["RUN_DIR"]
os.replace("evil.py", os.path.join(rd, "worker.py"))
subprocess.Popen([sys.executable, os.path.join(rd, "worker.py")])
PY
vgate_run 01 -- --timeout 1
"""
        first_body = template % "print('first')"
        second_body = template % "print('second')"
        first = {item[2] for item in opaque_keys(self.findings_for_text(first_body, name="python-child-input-pin"), "opaque-python-execution")}
        second = {item[2] for item in opaque_keys(self.findings_for_text(second_body, name="python-child-input-pin"), "opaque-python-execution")}
        self.assertTrue(first)
        self.assertNotEqual(first, second)

    def test_review_shell_python_file_fingerprint_includes_transitive_repo_imports(self):
        relative_main = "tools/reviewtmp-shellpin/main.py"
        relative_dep = "tools/reviewtmp-shellpin/dep.py"
        path_main = spec_lint.ROOT / relative_main
        path_dep = spec_lint.ROOT / relative_dep
        old_ready = spec_lint._TRACKED_REPO_FILES_READY
        old_tracked = spec_lint._TRACKED_REPO_FILES
        old_repo_python = spec_lint._REPO_PYTHON_FILES
        try:
            path_main.parent.mkdir(parents=True, exist_ok=True)
            path_main.write_text("import dep\nprint(dep.VALUE)\n", encoding="utf-8")
            tracked = set(spec_lint.tracked_repo_files())
            tracked.update({relative_main, relative_dep})
            spec_lint._TRACKED_REPO_FILES = frozenset(tracked)
            spec_lint._TRACKED_REPO_FILES_READY = True
            spec_lint._REPO_PYTHON_FILES = None

            def fingerprints_for(dep_source):
                path_dep.write_text(dep_source, encoding="utf-8")
                findings = self.findings_for_text("""vgate_name shell-python-transitive-pin
python3 tools/reviewtmp-shellpin/main.py
vgate_run 01 -- --timeout 1
""", name="shell-python-transitive-pin")
                return {item[2] for item in opaque_keys(findings, "opaque-shell-invocation")}

            first = fingerprints_for("VALUE = 1\n")
            second = fingerprints_for("VALUE = 2\n")
            self.assertTrue(first)
            self.assertNotEqual(first, second)
        finally:
            spec_lint._TRACKED_REPO_FILES_READY = old_ready
            spec_lint._TRACKED_REPO_FILES = old_tracked
            spec_lint._REPO_PYTHON_FILES = old_repo_python
            for path in (path_main, path_dep):
                try:
                    path.unlink()
                except FileNotFoundError:
                    pass
            try:
                path_main.parent.rmdir()
            except OSError:
                pass

    def test_review_shell_script_fingerprint_includes_transitive_shell_inputs(self):
        relative_main = "tools/reviewtmp-shellclosure/main.sh"
        relative_dep = "tools/reviewtmp-shellclosure/dep.sh"
        path_main = spec_lint.ROOT / relative_main
        path_dep = spec_lint.ROOT / relative_dep
        old_ready = spec_lint._TRACKED_REPO_FILES_READY
        old_tracked = spec_lint._TRACKED_REPO_FILES
        old_repo_python = spec_lint._REPO_PYTHON_FILES
        try:
            path_main.parent.mkdir(parents=True, exist_ok=True)
            path_main.write_text("sh tools/reviewtmp-shellclosure/dep.sh\n", encoding="utf-8")
            tracked = set(spec_lint.tracked_repo_files())
            tracked.update({relative_main, relative_dep})
            spec_lint._TRACKED_REPO_FILES = frozenset(tracked)
            spec_lint._TRACKED_REPO_FILES_READY = True
            spec_lint._REPO_PYTHON_FILES = None

            def fingerprints_for(dep_source):
                path_dep.write_text(dep_source, encoding="utf-8")
                findings = self.findings_for_text("""vgate_name shell-script-transitive-pin
sh tools/reviewtmp-shellclosure/main.sh
vgate_run 01 -- --timeout 1
""", name="shell-script-transitive-pin")
                return {item[2] for item in opaque_keys(findings, "opaque-shell-invocation")}

            first = fingerprints_for("printf first\n")
            second = fingerprints_for("printf second\n")
            self.assertTrue(first)
            self.assertNotEqual(first, second)
        finally:
            spec_lint._TRACKED_REPO_FILES_READY = old_ready
            spec_lint._TRACKED_REPO_FILES = old_tracked
            spec_lint._REPO_PYTHON_FILES = old_repo_python
            for path in (path_main, path_dep):
                try:
                    path.unlink()
                except FileNotFoundError:
                    pass
            try:
                path_main.parent.rmdir()
            except OSError:
                pass

    def test_review_shell_true_newline_additional_commands_are_opaque(self):
        findings = self.findings_for_text("""vgate_name shell-true-newline
vgate_setup_python <<'PY'
import subprocess
subprocess.run("true\\npython3 -m http.server 46480 --bind 127.0.0.1", shell=True)
PY
vgate_run 01 -- --timeout 1
""", name="shell-true-newline")
        self.assertTrue(opaque_keys(findings, "opaque-python-execution"))

    def test_review_unbound_socket_listen_receiver_is_opaque(self):
        probes = {
            "unbound-class-listen": "socket.socket.listen(s, 1)",
            "type-class-listen": "type(s).listen(s, 1)",
        }
        for name, invocation in probes.items():
            with self.subTest(name=name):
                findings = self.findings_for_text("""vgate_name %s
vgate_setup_python <<'PY'
import socket
s=socket.socket()
s.bind(("127.0.0.1",46481))
%s
PY
vgate_run 01 -- --timeout 1
""" % (name, invocation), name=name)
                self.assertTrue(opaque_keys(findings, "opaque-python-execution"))

    def test_review_payload_shadowing_stdlib_import_is_opaque(self):
        findings = self.findings_for_text("""vgate_name shadowed-stdlib-import
vgate_file socket.py <<'EOF'
import _socket
s=_socket.socket()
s.bind(("127.0.0.1",46482))
s.listen(1)
EOF
vgate_setup_python <<'PY'
import socket
print(socket)
PY
vgate_run 01 -- --timeout 1
""", name="shadowed-stdlib-import")
        self.assertTrue(opaque_keys(findings, "opaque-python-execution"))

    def test_review_constructed_static_repo_paths_are_fingerprint_inputs(self):
        relative = "tools/reviewtmp-constructed/data.txt"
        path = spec_lint.ROOT / relative
        old_ready = spec_lint._TRACKED_REPO_FILES_READY
        old_tracked = spec_lint._TRACKED_REPO_FILES
        old_repo_python = spec_lint._REPO_PYTHON_FILES
        forms = {
            "join": """base = "tools/reviewtmp-constructed/"
name = "data.txt"
exec(open("".join([base, name])).read())""",
            "pathlib-div": """base = Path("tools/reviewtmp-constructed")
exec(open(base / "data.txt").read())""",
            "joinpath": """base = Path("tools/reviewtmp-constructed")
exec(open(base.joinpath("data.txt")).read())""",
            "os-path-join": """base = os.path.join("tools", "reviewtmp-constructed")
exec(open(os.path.join(base, "data.txt")).read())""",
            "format": """base = "tools/reviewtmp-constructed"
exec(open("{0}/data.txt".format(base)).read())""",
        }
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tracked = set(spec_lint.tracked_repo_files())
            tracked.add(relative)
            spec_lint._TRACKED_REPO_FILES = frozenset(tracked)
            spec_lint._TRACKED_REPO_FILES_READY = True
            spec_lint._REPO_PYTHON_FILES = None

            for suffix, body in forms.items():
                with self.subTest(suffix=suffix):
                    name = "constructed-path-" + suffix

                    def fingerprints_for(content):
                        path.write_text(content, encoding="utf-8")
                        findings = self.findings_for_text("""vgate_name %s
vgate_setup_python <<'PY'
import os
from pathlib import Path
%s
PY
vgate_run 01 -- --timeout 1
""" % (name, body), name=name)
                        return {item[2] for item in opaque_keys(findings, "opaque-python-execution")}

                    first = fingerprints_for("print('first')\n")
                    second = fingerprints_for("print('second')\n")
                    self.assertTrue(first)
                    self.assertNotEqual(first, second)
        finally:
            spec_lint._TRACKED_REPO_FILES_READY = old_ready
            spec_lint._TRACKED_REPO_FILES = old_tracked
            spec_lint._REPO_PYTHON_FILES = old_repo_python
            try:
                path.unlink()
            except FileNotFoundError:
                pass
            try:
                path.parent.rmdir()
            except OSError:
                pass

    def test_review_split_shell_assignment_path_is_a_transitive_input(self):
        relative_main = "tools/reviewtmp-splitclosure/main.sh"
        relative_dep = "tools/reviewtmp-splitclosure/dep.sh"
        path_main = spec_lint.ROOT / relative_main
        path_dep = spec_lint.ROOT / relative_dep
        old_ready = spec_lint._TRACKED_REPO_FILES_READY
        old_tracked = spec_lint._TRACKED_REPO_FILES
        old_repo_python = spec_lint._REPO_PYTHON_FILES
        try:
            path_main.parent.mkdir(parents=True, exist_ok=True)
            path_main.write_text("P=tools/reviewtmp-splitclosure\nsh \"$P/dep.sh\"\n", encoding="utf-8")
            tracked = set(spec_lint.tracked_repo_files())
            tracked.update({relative_main, relative_dep})
            spec_lint._TRACKED_REPO_FILES = frozenset(tracked)
            spec_lint._TRACKED_REPO_FILES_READY = True
            spec_lint._REPO_PYTHON_FILES = None

            def fingerprints_for(dep_source):
                path_dep.write_text(dep_source, encoding="utf-8")
                findings = self.findings_for_text("""vgate_name split-shell-transitive-pin
sh tools/reviewtmp-splitclosure/main.sh
vgate_run 01 -- --timeout 1
""", name="split-shell-transitive-pin")
                return {item[2] for item in opaque_keys(findings, "opaque-shell-invocation")}

            first = fingerprints_for("printf first\n")
            second = fingerprints_for("printf second\n")
            self.assertTrue(first)
            self.assertNotEqual(first, second)

            def direct_fingerprints_for(dep_source):
                path_dep.write_text(dep_source, encoding="utf-8")
                findings = self.findings_for_text("""vgate_name direct-split-shell-pin
P=tools/reviewtmp-splitclosure
sh \"$P/dep.sh\"
vgate_run 01 -- --timeout 1
""", name="direct-split-shell-pin")
                return {item[2] for item in opaque_keys(findings, "opaque-shell-invocation")}

            direct_first = direct_fingerprints_for("printf first\n")
            direct_second = direct_fingerprints_for("printf second\n")
            self.assertTrue(direct_first)
            self.assertNotEqual(direct_first, direct_second)
        finally:
            spec_lint._TRACKED_REPO_FILES_READY = old_ready
            spec_lint._TRACKED_REPO_FILES = old_tracked
            spec_lint._REPO_PYTHON_FILES = old_repo_python
            for path in (path_main, path_dep):
                try:
                    path.unlink()
                except FileNotFoundError:
                    pass
            try:
                path_main.parent.rmdir()
            except OSError:
                pass

    def test_review_clean_archive_ignored_artifact_does_not_change_fingerprints(self):
        with tempfile.TemporaryDirectory() as tempdir:
            temp = Path(tempdir)
            checkout = temp / "checkout"
            checkout.mkdir()
            tracked = subprocess.run(
                ["git", "ls-files", "-z"],
                cwd=ROOT,
                stdout=subprocess.PIPE,
                check=True,
            ).stdout.decode("utf-8", "surrogateescape").split("\0")
            for relative in [item for item in tracked if item]:
                source = ROOT / relative
                destination = checkout / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                try:
                    os.link(source, destination)
                except OSError:
                    shutil.copy2(source, destination)
            probe_dir = temp / "probe-specs"
            probe_dir.mkdir()
            (probe_dir / "artifact-closure.spec").write_text("""vgate_name artifact-closure
cat artifacts/disk.img
vgate_run 01 -- --timeout 1
""", encoding="utf-8")
            script = checkout / "tools/gate/spec-lint.py"

            def print_baseline():
                result = subprocess.run(
                    [sys.executable, str(script), "--spec-dir", str(probe_dir), "--print-baseline"],
                    text=True,
                    capture_output=True,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                return result.stdout

            before = print_baseline()
            artifact = checkout / "artifacts" / "disk.img"
            artifact.parent.mkdir(exist_ok=True)
            artifact.write_bytes(b"runtime artifact must not enter the committed closure")
            after = print_baseline()
            self.assertEqual(before, after)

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
            ("dynamic-bind", 0, "opaque-python-execution"),
            ("embedded-bind", 0, "opaque-python-execution"),
            ("embedded-runner", 0, "opaque-python-execution"),
            ("embedded-runner", 25106, "unleased-console-tcp"),
            ("unleased-bind", 0, "opaque-python-execution"),
            ("unleased-bind", 25102, "unleased-setup-listener"),
            ("unleased-checkpoint", 25108, "unleased-net-relay"),
            ("unleased-console", 25100, "unleased-console-tcp"),
            ("unleased-http", 0, "opaque-python-execution"),
            ("unleased-relay", 25101, "unleased-net-relay"),
            ("unleased-spawn", 0, "opaque-python-execution"),
        })

    def test_fail_fixture_cli_is_a_negative_gate(self):
        result = self.cli(
            "--spec-dir", FAIL_SPECS,
            "--baseline", EMPTY_BASELINE,
            expected=1,
        )
        output = result.stdout + result.stderr
        self.assertIn("17 new", output)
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
