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


def member(sequence, member_id, wall, code, kind="spec", vgate_only=None):
    return {
        "sequence": sequence,
        "id": member_id,
        "kind": kind,
        "verdict": fleet_report.verdict_for_rc(code, vgate_only),
        "rc": code,
        "started_at": "2026-01-01T00:00:00+00:00",
        "ended_at": "2026-01-01T00:00:01+00:00",
        "wall_seconds": wall,
        "boots": None,
        "vgate_only": vgate_only,
        "revision": "abc123",
        "dirty": False,
        "host": host(),
    }


def report(members, vgate_only=None):
    bad = any(row["verdict"] in {"fail", "blocked-prereq", "runner-error"} for row in members)
    result = "fail" if bad else "pass"
    if vgate_only is not None:
        result = f"partial-{result}"
    result = {
        "schema_version": fleet_report.SCHEMA_VERSION,
        "started_at": "2026-01-01T00:00:00+00:00",
        "ended_at": "2026-01-01T00:00:02+00:00",
        "complete": True,
        "result": result,
        "selected": [row["id"] for row in members],
        "revision": "abc123",
        "dirty": False,
        "host": host(),
        "boots": None,
        "vgate_only": vgate_only,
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

    def test_schema_validation_accepts_each_verdict_fixture_and_rejects_bad_rows(self):
        rows = [
            member(1, "passing", 0.1, 0),
            member(2, "failing", 0.2, 1),
            member(3, "blocked", 0.3, 3),
            member(4, "runner-error", 0.4, 2),
            member(5, "partial", 0.5, 0, vgate_only="leg-a"),
        ]
        fixture = report(rows, vgate_only="leg-a")
        fleet_report.validate_report(fixture)
        self.assertEqual(
            [row["verdict"] for row in fixture["members"]],
            ["pass", "fail", "blocked-prereq", "runner-error", "partial"],
        )
        self.assertEqual(fixture["counts"], {
            "selected": 5,
            "started": 5,
            "pass": 1,
            "fail": 1,
            "blocked-prereq": 1,
            "runner-error": 1,
            "partial": 1,
            "unfinished": 0,
        })

        bad = copy.deepcopy(fixture)
        bad["members"][0]["wall_seconds"] = -0.1
        with self.assertRaisesRegex(ValueError, "wall_seconds"):
            fleet_report.validate_report(bad)
        bad = copy.deepcopy(fixture)
        del bad["members"][0]["host"]
        with self.assertRaisesRegex(ValueError, "host"):
            fleet_report.validate_report(bad)
        bad = copy.deepcopy(fixture)
        bad["counts"]["fail"] = 99
        with self.assertRaisesRegex(ValueError, "counts"):
            fleet_report.validate_report(bad)
        bad = copy.deepcopy(fixture)
        bad["members"][0]["verdict"] = "fail"
        fleet_report.refresh_counts(bad)
        with self.assertRaisesRegex(ValueError, "verdict"):
            fleet_report.validate_report(bad)
        bad = copy.deepcopy(fixture)
        bad["members"][2]["verdict"] = "fail"
        fleet_report.refresh_counts(bad)
        with self.assertRaisesRegex(ValueError, "verdict"):
            fleet_report.validate_report(bad)

    def test_schema_round_trip(self):
        fixture = report([
            member(1, "alpha", 0.25, 0),
            member(2, "beta", 0.5, 1),
        ])
        fleet_report.save(fixture, self.report_dir)
        loaded = fleet_report.load(self.report_dir)
        self.assertEqual(loaded, fixture)
        self.assertEqual(loaded["schema_version"], fleet_report.SCHEMA_VERSION)
        self.assertEqual((self.report_dir / "summary.md").read_text(), fleet_report.markdown_summary(loaded))

    def test_legacy_schema_one_report_still_reads(self):
        legacy_member = member(1, "legacy-fail", 1.0, 1)
        legacy_member["result"] = "fail"
        del legacy_member["verdict"]
        legacy = {
            "schema_version": 1,
            "started_at": "2026-01-01T00:00:00+00:00",
            "ended_at": "2026-01-01T00:00:02+00:00",
            "complete": True,
            "result": "fail",
            "selected": ["legacy-fail"],
            "revision": "abc123",
            "dirty": False,
            "host": host(),
            "boots": None,
            "vgate_only": None,
            "counts": {
                "selected": 1,
                "started": 1,
                "passed": 0,
                "failed": 1,
                "unfinished": 0,
            },
            "members": [legacy_member],
        }
        self.report_dir.mkdir(parents=True)
        (self.report_dir / "report.json").write_text(json.dumps(legacy) + "\n")

        fleet_report.validate_report(legacy)
        loaded = fleet_report.load(self.report_dir)
        self.assertEqual(loaded["schema_version"], fleet_report.SCHEMA_VERSION)
        self.assertEqual(loaded["members"][0]["verdict"], "fail")
        self.assertEqual(loaded["counts"]["fail"], 1)
        self.assertEqual(loaded["counts"]["runner-error"], 0)
        self.cli("validate", self.report_dir)
        self.assertIn("| legacy-fail | 1 | spec |", self.cli("summary", self.report_dir).stdout)
        self.assertEqual(json.loads((self.report_dir / "report.json").read_text())["schema_version"], 1)

    def test_legacy_nonzero_exit_codes_remain_fail(self):
        rows = []
        for index, rc in enumerate((1, 2, 3), 1):
            row = member(index, f"legacy-rc-{rc}", float(index), rc)
            row["result"] = "fail"
            del row["verdict"]
            rows.append(row)
        legacy = {
            "schema_version": 1,
            "started_at": "2026-01-01T00:00:00+00:00",
            "ended_at": "2026-01-01T00:00:02+00:00",
            "complete": True,
            "result": "fail",
            "selected": [row["id"] for row in rows],
            "revision": "abc123",
            "dirty": False,
            "host": host(),
            "boots": None,
            "vgate_only": None,
            "counts": {
                "selected": 3,
                "started": 3,
                "passed": 0,
                "failed": 3,
                "unfinished": 0,
            },
            "members": rows,
        }
        self.report_dir.mkdir(parents=True)
        (self.report_dir / "report.json").write_text(json.dumps(legacy) + "\n")

        loaded = fleet_report.load(self.report_dir)
        self.assertEqual([row["verdict"] for row in loaded["members"]], ["fail", "fail", "fail"])
        self.assertEqual(loaded["counts"]["fail"], 3)
        self.assertEqual(loaded["counts"]["blocked-prereq"], 0)
        self.assertEqual(loaded["counts"]["runner-error"], 0)

    def test_markdown_summary_is_slowest_first_with_nonpass_table(self):
        rows = [
            member(1, "fast-pass", 0.25, 0),
            member(2, "slow-pass", 4.5, 0),
            member(3, "failed-middle", 2.0, 1, kind="script"),
            member(4, "blocked-fast", 1.0, 3),
        ]
        summary = fleet_report.markdown_summary(report(rows))
        self.assertLess(summary.index("| slow-pass |"), summary.index("| failed-middle |"))
        self.assertLess(summary.index("| failed-middle |"), summary.index("| fast-pass |"))
        nonpass_section = summary.split("### Non-pass members", 1)[1]
        self.assertIn("| failed-middle | 3 | script | 2.000 | 1 | fail |", nonpass_section)
        self.assertIn("| blocked-fast | 4 | spec | 1.000 | 3 | blocked-prereq |", nonpass_section)
        self.assertNotIn("| slow-pass |", nonpass_section)
        self.assertIn("pass 2, fail 1, blocked-prereq 1, runner-error 0, partial 0, unfinished 0", summary)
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
        self.assertEqual(data["schema_version"], fleet_report.SCHEMA_VERSION)
        self.assertEqual(data["result"], "fail")
        self.assertTrue(data["complete"])
        self.assertEqual(data["selected"], ["alpha", "beta"])
        self.assertEqual(data["counts"], {
            "selected": 2,
            "started": 2,
            "pass": 1,
            "fail": 0,
            "blocked-prereq": 0,
            "runner-error": 1,
            "partial": 0,
            "unfinished": 0,
        })
        self.assertEqual([row["id"] for row in data["members"]], ["alpha", "beta"])
        self.assertEqual([row["kind"] for row in data["members"]], ["spec", "script"])
        self.assertEqual([row["rc"] for row in data["members"]], [0, 7])
        self.assertEqual([row["verdict"] for row in data["members"]], ["pass", "runner-error"])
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
        self.assertIn("### Non-pass members", summary)
        self.assertEqual(summary, self.cli("summary", self.report_dir).stdout)

    def test_fleet_run_multi_member_fixture_continues_aggregates_and_keeps_runs(self):
        fake_root = Path(self.directory.name) / "fake-root"
        spec_dir = fake_root / "tools/gate/specs"
        spec_dir.mkdir(parents=True)
        for name in ("live-help", "live-quote", "live-block", "live-error"):
            (spec_dir / f"{name}.spec").write_text("# fixture\n")
        (fake_root / "tools/gate/vgate.sh").write_text(
            "#!/usr/bin/env bash\n"
            "case \"$1\" in\n"
            "  *live-help.spec) exit 0 ;;\n"
            "  *live-quote.spec) exit 1 ;;\n"
            "  *live-block.spec) exit 3 ;;\n"
            "  *live-error.spec) exit 2 ;;\n"
            "esac\n"
            "exit 2\n"
        )
        harness = (
            "set -euo pipefail\n"
            "source \"$1/tools/gate/fleet.sh\"\n"
            "ROOT=\"$2\"\n"
            "SPEC_DIR=\"$ROOT/tools/gate/specs\"\n"
            "fleet_ensure_guest_elfs() { return 0; }\n"
            "fleet_run live-help live-quote live-block live-error\n"
        )

        def run_fleet():
            env = os.environ.copy()
            env.pop("BOOTS", None)
            env.pop("VGATE_ONLY", None)
            return subprocess.run(
                ["bash", "-c", harness, "fixture", str(ROOT), str(fake_root)],
                env=env,
                text=True,
                capture_output=True,
            )

        result = run_fleet()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("PASS live-help", result.stdout)
        self.assertIn("FAIL live-quote rc=1", result.stdout)
        self.assertIn("BLOCKED-PREREQ live-block rc=3", result.stdout)
        self.assertIn("RUNNER-ERROR live-error rc=2", result.stdout)
        self.assertIn("FLEET RESULT: 1/4 PASS", result.stdout)
        self.assertIn("failed: live-quote", result.stdout)
        self.assertIn("blocked-prereq: live-block", result.stdout)
        self.assertIn("runner-error: live-error", result.stdout)

        report_root = fake_root / "artifacts/fleet-timings"
        latest = report_root / "latest"
        self.assertTrue(latest.is_symlink())
        run_dirs = [path for path in report_root.iterdir() if path.is_dir() and not path.is_symlink()]
        self.assertEqual(len(run_dirs), 1)
        first_run = run_dirs[0]
        self.assertEqual(latest.readlink(), Path(first_run.name))
        self.assertFalse((report_root / "report.json").exists())

        data = json.loads((latest / "report.json").read_text())
        fleet_report.validate_report(data)
        self.assertEqual(data["selected"], ["live-help", "live-quote", "live-block", "live-error"])
        self.assertEqual([row["id"] for row in data["members"]], data["selected"])
        self.assertEqual([row["rc"] for row in data["members"]], [0, 1, 3, 2])
        self.assertEqual(
            [row["verdict"] for row in data["members"]],
            ["pass", "fail", "blocked-prereq", "runner-error"],
        )
        self.assertEqual(data["counts"], {
            "selected": 4,
            "started": 4,
            "pass": 1,
            "fail": 1,
            "blocked-prereq": 1,
            "runner-error": 1,
            "partial": 0,
            "unfinished": 0,
        })
        summary = (latest / "summary.md").read_text()
        self.assertIn("| live-quote | 2 | spec |", summary)
        self.assertIn("blocked-prereq 1", summary)

        second = run_fleet()
        self.assertEqual(second.returncode, 1, second.stdout + second.stderr)
        run_dirs_after = [path for path in report_root.iterdir() if path.is_dir() and not path.is_symlink()]
        self.assertEqual(len(run_dirs_after), 2)
        self.assertTrue((first_run / "report.json").exists())
        self.assertNotEqual(latest.readlink(), Path(first_run.name))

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
        self.assertEqual(row["verdict"], "partial")
        self.assertEqual(data["counts"]["partial"], 1)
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
        self.assertIsNone(observed["verdict"])
        self.assertIsNone(observed["rc"])
        self.assertIsNone(observed["wall_seconds"])
        self.assertEqual(self.read_report()["members"][0]["verdict"], "pass")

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
        self.assertEqual(row["verdict"], "runner-error")


if __name__ == "__main__":
    unittest.main()
