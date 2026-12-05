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
    return {finding.key for finding in findings}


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
        self.assertEqual(keys(findings), {
            ("unenforced-lease", 25996, "unleased-console-tcp"),
            ("unenforced-lease", 25997, "unleased-console-tcp"),
        })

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
if true; then
    vgate_run 01 -- --console-tcp $'127.0.0.1:25994' --timeout 1
fi
vgate_run 02 -- --timeout 1 # --console-tcp 127.0.0.1:25995
""")
        self.assertEqual(keys(findings), {
            ("shell-spelling", 25994, "unleased-console-tcp"),
        })

    def test_keyword_and_shell_string_lease_forms_when_executed(self):
        findings = self.findings_for_text("""vgate_name lease-forms

vgate_setup_python <<'PY'
import os, subprocess, sys
sys.path.insert(0, os.path.join("tools", "lib"))
import port_guard
port_guard.reap_or_refuse(port=25006)
guard = os.path.join("tools", "lib", "port_guard.py")
subprocess.run(f"{sys.executable} {guard} 25007", shell=True, check=True)
PY

vgate_run 01 -- --console-tcp 127.0.0.1:25006 --timeout 1
vgate_run 02 -- --net-tcp-respond 10.0.0.2:80:relay --net-tcp-respond-relay 127.0.0.1:25007 --timeout 1
""")
        self.assertEqual(keys(findings), set())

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

    def test_dynamic_shell_listener_token_is_loudly_rejected(self):
        with self.assertRaises(spec_lint.ScanError) as raised:
            self.findings_for_text("""vgate_name dynamic-token
vgate_run 01 -- --console-tcp "$PORT" --timeout 1
""")
        self.assertIn("--console-tcp", str(raised.exception))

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
            ("duplicate-a", 25105, "duplicate-host-port"),
            ("duplicate-b", 25105, "duplicate-host-port"),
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
        self.assertIn("10 new", output)
        self.assertIn("unleased-console-tcp", output)
        self.assertIn("unleased-net-relay", output)
        self.assertIn("unleased-setup-listener", output)
        self.assertIn("duplicate-host-port", output)
        self.assertIn("port_guard.py", output)

    def test_baseline_suppresses_only_the_exact_key(self):
        findings, _ = spec_lint.scan_fleet(FAIL_SPECS)
        baseline = spec_lint.read_baseline(CONSOLE_BASELINE)
        self.assertEqual(set(baseline), {
            ("unleased-console", 25100, "unleased-console-tcp"),
        })
        new = [finding for finding in findings if finding.key not in baseline]
        self.assertNotIn(("unleased-console", 25100, "unleased-console-tcp"), keys(new))
        self.assertIn(("unleased-relay", 25101, "unleased-net-relay"), keys(new))
        self.assertEqual(len(new), len(findings) - 1)

    def test_baseline_without_a_stated_reason_is_rejected(self):
        with tempfile.TemporaryDirectory() as tempdir:
            bad = Path(tempdir) / "baseline.tsv"
            bad.write_text("unleased-console\t25100\tunleased-console-tcp\n")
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


if __name__ == "__main__":
    unittest.main()
