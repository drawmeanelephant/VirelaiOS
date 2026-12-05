"""Class-A tests for the vgate host-listener lease ratchet."""

import importlib.util
import os
from pathlib import Path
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
