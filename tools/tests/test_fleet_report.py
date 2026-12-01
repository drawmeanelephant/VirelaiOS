"""Host fixture tests for machine-readable class-B fleet reports."""

import copy
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools/gate/fleet-report.py"
SPEC = importlib.util.spec_from_file_location("fleet_report", SCRIPT)
fleet_report = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fleet_report)


def host():
    return {
        "system": "TestOS",
        "release": "1",
        "machine": "test64",
        "hostname": "fixture-host",
    }


def member(sequence, member_id, wall, code, kind="spec"):
    return {
        "sequence": sequence,
        "id": member_id,
        "kind": kind,
        "result": "pass" if code == 0 else "fail",
        "rc": code,
        "started_at": "2026-01-01T00:00:00+00:00",
        "ended_at": "2026-01-01T00:00:01+00:00",
        "wall_seconds": wall,
        "boots": None,
        "vgate_only": None,
        "revision": "abc123",
        "dirty": False,
        "host": host(),
    }


def report(members):
    result = {
        "schema_version": 1,
        "started_at": "2026-01-01T00:00:00+00:00",
        "ended_at": "2026-01-01T00:00:02+00:00",
        "complete": True,
        "result": "pass" if all(row["rc"] == 0 for row in members) else "fail",
        "selected": [row["id"] for row in members],
        "revision": "abc123",
        "dirty": False,
        "host": host(),
        "boots": None,
        "vgate_only": None,
        "counts": {},
        "members": members,
    }
    fleet_report.refresh_counts(result)
    return result


class TestFleetReport(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.report_dir = Path(self.directory.name) / "fleet-timings"

    def cli(self, *args, expected=0, environment=None):
        env = os.environ.copy()
        env.pop("BOOTS", None)
        env.pop("VGATE_ONLY", None)
        if environment:
            env.update(environment)
        result = subprocess.run(
            [sys.executable, str(SCRIPT), *map(str, args)],
            env=env,
            text=True,
            capture_output=True,
        )
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result

    def read_report(self):
        return json.loads((self.report_dir / "report.json").read_text())

    def test_schema_validation_accepts_fixture_and_rejects_bad_rows(self):
        fixture = report([member(1, "alpha", 1.0, 0)])
        fleet_report.validate_report(fixture)
        bad = copy.deepcopy(fixture)
        bad["members"][0]["wall_seconds"] = -0.1
        with self.assertRaisesRegex(ValueError, "wall_seconds"):
            fleet_report.validate_report(bad)
        bad = copy.deepcopy(fixture)
        del bad["members"][0]["host"]
        with self.assertRaisesRegex(ValueError, "host"):
            fleet_report.validate_report(bad)
        bad = copy.deepcopy(fixture)
        bad["counts"]["failed"] = 99
        with self.assertRaisesRegex(ValueError, "counts"):
            fleet_report.validate_report(bad)
        bad = copy.deepcopy(fixture)
        bad["members"][0]["rc"] = 7
        fleet_report.refresh_counts(bad)
        with self.assertRaisesRegex(ValueError, "nonzero rc"):
            fleet_report.validate_report(bad)

    def test_markdown_summary_is_slowest_first_with_failure_table(self):
        rows = [
            member(1, "fast-pass", 0.25, 0),
            member(2, "slow-pass", 4.5, 0),
            member(3, "failed-middle", 2.0, 7, kind="script"),
        ]
        summary = fleet_report.markdown_summary(report(rows))
        self.assertLess(summary.index("| slow-pass |"), summary.index("| failed-middle |"))
        self.assertLess(summary.index("| failed-middle |"), summary.index("| fast-pass |"))
        failed_section = summary.split("### Failed members", 1)[1]
        self.assertIn("| failed-middle | 3 | script | 2.000 | 7 |", failed_section)
        self.assertNotIn("| slow-pass |", failed_section)
        self.assertIn("Revision: `abc123` (clean)", summary)
        self.assertIn("Host: `TestOS 1 test64` (`fixture-host`)", summary)

    def test_cli_multi_member_aggregation_records_machine_fields(self):
        self.cli("init", self.report_dir, "alpha", "beta")
        self.cli(
            "run-member", self.report_dir, 1, "alpha", "spec", "--",
            sys.executable, "-c", "import time; time.sleep(0.02)",
        )
        self.cli(
            "run-member", self.report_dir, 2, "beta", "script", "--",
            sys.executable, "-c", "raise SystemExit(7)", expected=7,
        )
        self.cli("finish", self.report_dir)
        data = self.read_report()
        self.assertEqual(data["schema_version"], 1)
        self.assertEqual(data["result"], "fail")
        self.assertTrue(data["complete"])
        self.assertEqual(data["selected"], ["alpha", "beta"])
        self.assertEqual(data["counts"], {
            "selected": 2,
            "started": 2,
            "passed": 1,
            "failed": 1,
            "unfinished": 0,
        })
        self.assertEqual([row["id"] for row in data["members"]], ["alpha", "beta"])
        self.assertEqual([row["kind"] for row in data["members"]], ["spec", "script"])
        self.assertEqual([row["rc"] for row in data["members"]], [0, 7])
        for row in data["members"]:
            self.assertGreater(row["wall_seconds"], 0)
            self.assertTrue(row["started_at"])
            self.assertTrue(row["ended_at"])
            self.assertTrue(row["revision"])
            self.assertIsInstance(row["dirty"], bool)
            self.assertIsNone(row["boots"])
            self.assertIsNone(row["vgate_only"])
            for key in ("system", "release", "machine", "hostname"):
                self.assertIsInstance(row["host"][key], str)
        summary = (self.report_dir / "summary.md").read_text()
        self.assertIn("| beta | 2 | script |", summary)
        self.assertIn("### Failed members", summary)
        self.assertEqual(summary, self.cli("summary", self.report_dir).stdout)


    def test_fleet_run_multi_member_fixture_continues_and_aggregates(self):
        fake_root = Path(self.directory.name) / "fake-root"
        spec_dir = fake_root / "tools/gate/specs"
        spec_dir.mkdir(parents=True)
        (spec_dir / "live-help.spec").write_text("# fixture\n")
        (spec_dir / "live-quote.spec").write_text("# fixture\n")
        (fake_root / "tools/gate/vgate.sh").write_text(
            "#!/usr/bin/env bash\n"
            "case \"$1\" in\n"
            "  *live-help.spec) sleep 0.02; exit 0 ;;\n"
            "  *live-quote.spec) sleep 0.01; exit 7 ;;\n"
            "esac\n"
            "exit 2\n"
        )
        harness = (
            "set -euo pipefail\n"
            "source \"$1/tools/gate/fleet.sh\"\n"
            "ROOT=\"$2\"\n"
            "SPEC_DIR=\"$ROOT/tools/gate/specs\"\n"
            "fleet_ensure_guest_elfs() { return 0; }\n"
            "fleet_run live-help live-quote\n"
        )
        env = os.environ.copy()
        env.pop("BOOTS", None)
        env.pop("VGATE_ONLY", None)
        result = subprocess.run(
            ["bash", "-c", harness, "fixture", str(ROOT), str(fake_root)],
            env=env,
            text=True,
            capture_output=True,
        )
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FLEET RESULT: 1/2 PASS", result.stdout)
        self.assertIn("failed: live-quote", result.stdout)
        data = json.loads((fake_root / "artifacts/fleet-timings/report.json").read_text())
        fleet_report.validate_report(data)
        self.assertEqual(data["selected"], ["live-help", "live-quote"])
        self.assertEqual([row["id"] for row in data["members"]], ["live-help", "live-quote"])
        self.assertEqual([row["rc"] for row in data["members"]], [0, 7])
        self.assertEqual(data["counts"]["passed"], 1)
        self.assertEqual(data["counts"]["failed"], 1)
        summary = (fake_root / "artifacts/fleet-timings/summary.md").read_text()
        self.assertIn("| live-quote | 2 | spec |", summary)

    def test_boots_and_vgate_only_are_recorded_and_partialized(self):
        environment = {"BOOTS": "2", "VGATE_ONLY": "leg-a"}
        self.cli("init", self.report_dir, "alpha", environment=environment)
        self.cli(
            "run-member", self.report_dir, 1, "alpha", "spec", "--",
            sys.executable, "-c", "pass", environment=environment,
        )
        self.cli("finish", self.report_dir, environment=environment)
        data = self.read_report()
        self.assertEqual(data["boots"], "2")
        self.assertEqual(data["vgate_only"], "leg-a")
        self.assertEqual(data["result"], "partial-pass")
        row = data["members"][0]
        self.assertEqual(row["boots"], "2")
        self.assertEqual(row["vgate_only"], "leg-a")
        self.assertEqual(row["result"], "partial")
        summary = (self.report_dir / "summary.md").read_text()
        self.assertIn("BOOTS: `2`; VGATE_ONLY: `leg-a`", summary)

    def test_running_member_is_written_before_the_command_starts(self):
        self.cli("init", self.report_dir, "alpha")
        observed = {}

        def observe(*args, **kwargs):
            data = self.read_report()
            observed.update(data["members"][0])
            return subprocess.CompletedProcess(args[0], 0)

        with patch.object(fleet_report, "git_state", return_value={"revision": "abc123", "dirty": False}), \
                patch.object(fleet_report.subprocess, "run", side_effect=observe):
            self.assertEqual(
                fleet_report.run_member(self.report_dir, 1, "alpha", "spec", ["unused"]),
                0,
            )
        self.assertEqual(observed["result"], "running")
        self.assertIsNone(observed["rc"])
        self.assertIsNone(observed["wall_seconds"])
        self.assertEqual(self.read_report()["members"][0]["result"], "pass")

    def test_signal_exit_is_recorded_as_shell_rc(self):
        self.cli("init", self.report_dir, "alpha")
        with patch.object(fleet_report, "git_state", return_value={"revision": "abc123", "dirty": False}), \
                patch.object(
                    fleet_report.subprocess,
                    "run",
                    return_value=subprocess.CompletedProcess(["unused"], -15),
                ):
            self.assertEqual(
                fleet_report.run_member(self.report_dir, 1, "alpha", "spec", ["unused"]),
                143,
            )
        row = self.read_report()["members"][0]
        self.assertEqual(row["rc"], 143)
        self.assertEqual(row["result"], "fail")


if __name__ == "__main__":
    unittest.main()
