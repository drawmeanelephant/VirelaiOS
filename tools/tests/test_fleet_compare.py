"""Host fixture tests for the fleet run comparator."""

import copy
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools/gate/fleet-compare.py"
FIXTURES = ROOT / "tools/gate/fixtures/fleet-compare"
SPEC = importlib.util.spec_from_file_location("fleet_compare", SCRIPT)
fleet_compare = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fleet_compare)


class TestFleetCompare(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.tmp = Path(self.directory.name)

    def cli(self, *args, expected=0, cwd=None):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), *map(str, args)],
            text=True,
            capture_output=True,
            cwd=cwd,
        )
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result

    def fixture(self, case, side):
        return FIXTURES / case / side

    def compare_json(self, case, expected=0):
        result = self.cli(
            "--json", self.fixture(case, "baseline"), self.fixture(case, "candidate"),
            expected=expected,
        )
        return json.loads(result.stdout)

    def copy_report(self, source, name):
        destination = self.tmp / name
        shutil.copytree(source, destination)
        return destination

    def rewrite_report(self, directory, mutate):
        path = Path(directory) / "report.json"
        data = json.loads(path.read_text())
        mutate(data)
        path.write_text(json.dumps(data, indent=2) + "\n")
        return data

    def test_pass_fixture_classifies_every_member_still_pass(self):
        data = self.compare_json("pass")
        self.assertFalse(data["regression"])
        self.assertEqual(data["flags"], [])
        self.assertEqual(data["new_failures"], [])
        self.assertEqual(data["counts"], {
            "still-pass": 2,
            "new-failure": 0,
            "fixed": 0,
            "blocked": 0,
            "not-run": 0,
            "still-fail": 0,
        })
        self.assertEqual(
            [member["classification"] for member in data["members"]],
            ["still-pass", "still-pass"],
        )
        self.assertEqual(
            [member["id"] for member in data["members"]],
            ["alpha", "beta"],
        )

    def test_table_output_and_json_out_are_emitted_together(self):
        output = self.tmp / "nested/comparison.json"
        result = self.cli(
            "--json-out", output,
            self.fixture("pass", "baseline"), self.fixture("pass", "candidate"),
        )
        self.assertIn("| Member | Baseline | Candidate | Classification |", result.stdout)
        self.assertIn('| `"alpha"` | pass | pass | still-pass |', result.stdout)
        self.assertIn("Counts: still-pass 2", result.stdout)
        self.assertNotIn('"schema_version"', result.stdout)
        data = json.loads(output.read_text())
        self.assertEqual(data["counts"]["still-pass"], 2)
        self.assertFalse(data["regression"])

    def test_markdown_output_escapes_table_and_control_characters_in_member_ids(self):
        baseline = self.copy_report(self.fixture("regression", "baseline"), "base-markdown-member")
        candidate = self.copy_report(self.fixture("regression", "candidate"), "candidate-markdown-member")
        member_id = "beta|pipe\ncontrol\t\x1b\\slash"
        escaped = '`"beta\\u007cpipe\\ncontrol\\t\\u001b\\\\slash"`'

        def mutate(report):
            index = report["selected"].index("beta")
            report["selected"][index] = member_id
            row = next(member for member in report["members"] if member["id"] == "beta")
            row["id"] = member_id

        self.rewrite_report(baseline, mutate)
        self.rewrite_report(candidate, mutate)
        result = self.cli(baseline, candidate, expected=1)
        row = f"| {escaped} | pass | fail | new-failure |"
        self.assertIn(row, result.stdout)
        self.assertIn(f"Result: NEW FAILURE: {escaped}", result.stdout)
        self.assertEqual(result.stdout.count(escaped), 2)
        self.assertNotIn("\x1b", result.stdout)

    def test_markdown_member_ids_use_renderer_inert_exact_json_literals(self):
        cases = (
            ("[x](https://example.com)", '`"[x](https://example.com)"`'),
            ("alpha&NewLine;beta", '`"alpha&NewLine;beta"`'),
            ("alpha<br>beta", '`"alpha<br>beta"`'),
            ("  beta  ", '`"  beta  "`'),
            ("pipe|backtick`", '`"pipe\\u007cbacktick\\u0060"`'),
        )
        for index, (member_id, escaped) in enumerate(cases):
            with self.subTest(member_id=member_id):
                baseline = self.copy_report(
                    self.fixture("regression", "baseline"), f"base-renderer-{index}"
                )
                candidate = self.copy_report(
                    self.fixture("regression", "candidate"), f"candidate-renderer-{index}"
                )

                def mutate(report):
                    selected = report["selected"].index("beta")
                    report["selected"][selected] = member_id
                    row = next(member for member in report["members"] if member["id"] == "beta")
                    row["id"] = member_id

                self.rewrite_report(baseline, mutate)
                self.rewrite_report(candidate, mutate)
                result = self.cli(baseline, candidate, expected=1)
                row = f"| {escaped} | pass | fail | new-failure |"
                self.assertIn(row, result.stdout)
                self.assertIn(f"Result: NEW FAILURE: {escaped}", result.stdout)
                self.assertEqual(json.loads(escaped[1:-1]), member_id)

    def test_markdown_run_header_evidence_strings_are_exact_and_inert(self):
        baseline = self.copy_report(self.fixture("pass", "baseline"), "base\nrun-header")
        candidate = self.copy_report(self.fixture("pass", "candidate"), "candidate-run-header")

        def mutate(report):
            report["revision"] = "rev\nINJECTED-REVISION"
            report["vgate_only"] = "leg\nINJECTED-VGATE"
            report["result"] = "partial-pass"
            report["host"]["hostname"] = "fixture-host\x1b[31m"
            report["counts"]["pass"] = 0
            report["counts"]["partial"] = len(report["members"])
            for member in report["members"]:
                member["verdict"] = "partial"
                member["revision"] = report["revision"]
                member["vgate_only"] = report["vgate_only"]
                member["host"]["hostname"] = report["host"]["hostname"]

        self.rewrite_report(baseline, mutate)
        result = self.cli(baseline, candidate)
        self.assertIn('Baseline: `"base\\nrun-header"`', result.stdout)
        self.assertIn('revision `"rev\\nINJECTED-REVISION"`', result.stdout)
        self.assertIn('VGATE_ONLY `"leg\\nINJECTED-VGATE"`', result.stdout)
        self.assertIn('`"fixture-host\\u001b[31m"`', result.stdout)
        self.assertNotIn("\x1b", result.stdout)
        self.assertNotIn("\nINJECTED-REVISION", result.stdout)
        self.assertNotIn("\nINJECTED-VGATE", result.stdout)

    def test_markdown_simple_tokens_and_revision_strings_are_inline_json(self):
        baseline = self.copy_report(self.fixture("regression", "baseline"), "base-simple-renderer")
        candidate = self.copy_report(self.fixture("regression", "candidate"), "candidate-simple-renderer")
        member_id = "www.example.com"
        revision = "5d72d1661b80685bd5c94e2707df06be9ae159f3"

        def mutate(report):
            report["revision"] = revision
            selected = report["selected"].index("beta")
            report["selected"][selected] = member_id
            row = next(member for member in report["members"] if member["id"] == "beta")
            row["id"] = member_id
            row["revision"] = revision

        self.rewrite_report(baseline, mutate)
        self.rewrite_report(candidate, mutate)
        result = self.cli(baseline, candidate, expected=1)
        self.assertIn('revision `"5d72d1661b80685bd5c94e2707df06be9ae159f3"`', result.stdout)
        self.assertIn('| `"www.example.com"` | pass | fail | new-failure |', result.stdout)
        self.assertIn('Result: NEW FAILURE: `"www.example.com"`', result.stdout)
        self.assertNotIn('| www.example.com |', result.stdout)
        self.assertNotIn('revision 5d72d1661b80685bd5c94e2707df06be9ae159f3 ', result.stdout)

    def test_optional_environment_strings_distinguish_null_empty_and_literal(self):
        baseline = self.copy_report(self.fixture("pass", "baseline"), "base-empty-env")
        candidate = self.copy_report(self.fixture("pass", "candidate"), "candidate-empty-env")

        def mutate(report):
            report["boots"] = ""
            report["vgate_only"] = ""
            report["result"] = "partial-pass"
            report["counts"]["pass"] = 0
            report["counts"]["partial"] = len(report["members"])
            for member in report["members"]:
                member["verdict"] = "partial"
                member["boots"] = ""
                member["vgate_only"] = ""

        self.rewrite_report(baseline, mutate)
        self.rewrite_report(candidate, mutate)
        result = self.cli(baseline, candidate)
        self.assertIn('BOOTS `""`, VGATE_ONLY `""`', result.stdout)
        self.assertNotIn("BOOTS default", result.stdout)
        self.assertNotIn("VGATE_ONLY unfiltered", result.stdout)
        data = json.loads(self.cli("--json", baseline, candidate).stdout)
        self.assertEqual(data["baseline"]["boots"], "")
        self.assertEqual(data["baseline"]["vgate_only"], "")
        self.assertTrue(data["provenance"]["vgate_only"]["either_filtered"])

        def literal_unfiltered(report):
            report["boots"] = None
            report["vgate_only"] = "unfiltered"
            for member in report["members"]:
                member["boots"] = None
                member["vgate_only"] = "unfiltered"

        self.rewrite_report(candidate, literal_unfiltered)
        result = self.cli(baseline, candidate)
        self.assertIn('Baseline: `"base-empty-env"`', result.stdout)
        self.assertIn('BOOTS `""`, VGATE_ONLY `""`', result.stdout)
        self.assertIn('BOOTS `null`, VGATE_ONLY `"unfiltered"`', result.stdout)
        self.assertIn('Flags: boots-mismatch, vgate-only-mismatch, filtered-input', result.stdout)

    def test_empty_json_out_is_a_tool_error_and_still_mutually_exclusive(self):
        baseline = self.fixture("pass", "baseline")
        candidate = self.fixture("pass", "candidate")
        result = self.cli("--json-out", "", baseline, candidate, expected=2)
        self.assertIn("--json-out must not be empty", result.stderr)
        result = self.cli("--json", "--json-out", "", baseline, candidate, expected=2)
        self.assertIn("--json and --json-out are mutually exclusive", result.stderr)

    def test_json_output_is_machine_readable(self):
        result = self.cli(
            "--json", self.fixture("pass", "baseline"), self.fixture("pass", "candidate"),
        )
        data = json.loads(result.stdout)
        self.assertEqual(data["schema_version"], 1)
        self.assertEqual(data["baseline"]["run_id"], "baseline")
        self.assertEqual(data["candidate"]["run_id"], "candidate")

    def test_json_out_is_written_when_a_new_failure_exits_nonzero(self):
        output = self.tmp / "regression-comparison.json"
        result = self.cli(
            "--json-out", output,
            self.fixture("regression", "baseline"), self.fixture("regression", "candidate"),
            expected=1,
        )
        self.assertIn('Result: NEW FAILURE: `"beta"`', result.stdout)
        data = json.loads(output.read_text())
        self.assertTrue(data["regression"])
        self.assertEqual(data["new_failures"], ["beta"])

    def test_regression_fixture_exits_nonzero_only_for_the_new_failure(self):
        data = self.compare_json("regression", expected=1)
        self.assertTrue(data["regression"])
        self.assertEqual(data["new_failures"], ["beta"])
        self.assertEqual(data["counts"]["still-pass"], 1)
        self.assertEqual(data["counts"]["new-failure"], 1)
        beta = next(member for member in data["members"] if member["id"] == "beta")
        self.assertEqual(beta["baseline_verdict"], "pass")
        self.assertEqual(beta["candidate_verdict"], "fail")
        self.assertEqual(beta["classification"], "new-failure")

    def test_fixed_and_still_failing_members_do_not_exit_nonzero(self):
        data = self.compare_json("fixed")
        self.assertFalse(data["regression"])
        self.assertEqual(data["counts"]["fixed"], 1)
        self.assertEqual(data["counts"]["still-fail"], 1)
        self.assertEqual(data["counts"]["new-failure"], 0)
        self.assertEqual(
            [member["classification"] for member in data["members"]],
            ["fixed", "still-fail"],
        )

    def test_blocked_alone_never_exits_nonzero(self):
        data = self.compare_json("blocked")
        self.assertFalse(data["regression"])
        self.assertEqual(data["counts"]["blocked"], 1)
        self.assertEqual(data["counts"]["new-failure"], 0)
        self.assertEqual(data["members"][0]["classification"], "blocked")
        self.assertEqual(data["members"][0]["candidate_verdict"], "blocked-prereq")

    def test_candidate_blocked_is_blocked_even_without_a_baseline_row(self):
        self.assertEqual(
            fleet_compare.classify_member(None, {"verdict": "blocked-prereq"}),
            ("blocked", None),
        )

    def test_host_change_is_flagged_without_affecting_the_exit_status(self):
        data = self.compare_json("host-change")
        self.assertFalse(data["regression"])
        self.assertIn("host-mismatch", data["flags"])
        host = data["provenance"]["host"]
        self.assertFalse(host["match"])
        self.assertFalse(host["report_match"])
        self.assertEqual(host["report_fields"], ["release", "hostname"])
        self.assertEqual(host["member_mismatches"], ["alpha"])

    def test_dirty_change_is_flagged_without_affecting_the_exit_status(self):
        data = self.compare_json("dirty")
        self.assertFalse(data["regression"])
        self.assertIn("dirty-mismatch", data["flags"])
        self.assertIn("dirty-input", data["flags"])
        dirty = data["provenance"]["dirty"]
        self.assertFalse(dirty["match"])
        self.assertFalse(dirty["report_match"])
        self.assertTrue(dirty["either_dirty"])
        self.assertEqual(dirty["member_mismatches"], ["alpha"])

    def test_member_host_mismatch_is_flagged_even_when_report_hosts_match(self):
        baseline = self.copy_report(self.fixture("pass", "baseline"), "base-member-host")
        candidate = self.copy_report(self.fixture("pass", "candidate"), "candidate-member-host")

        def mutate(report):
            report["members"][0]["host"] = dict(report["members"][0]["host"], hostname="member-host")

        self.rewrite_report(candidate, mutate)
        result = self.cli("--json", baseline, candidate)
        data = json.loads(result.stdout)
        self.assertIn("host-mismatch", data["flags"])
        host = data["provenance"]["host"]
        self.assertFalse(host["match"])
        self.assertTrue(host["report_match"])
        self.assertEqual(host["report_fields"], [])
        self.assertEqual(host["member_mismatches"], ["alpha"])

    def test_extra_host_provenance_keys_participate_in_the_mismatch(self):
        baseline = self.copy_report(self.fixture("pass", "baseline"), "base-extra-host-key")
        candidate = self.copy_report(self.fixture("pass", "candidate"), "candidate-extra-host-key")

        def mutate(report):
            report["host"]["hypervisor"] = "test-vz"

        self.rewrite_report(candidate, mutate)
        result = self.cli("--json", baseline, candidate)
        data = json.loads(result.stdout)
        self.assertIn("host-mismatch", data["flags"])
        host = data["provenance"]["host"]
        self.assertFalse(host["match"])
        self.assertFalse(host["report_match"])
        self.assertEqual(host["report_fields"], ["hypervisor"])

    def test_member_dirty_mismatch_is_flagged_even_when_report_dirty_states_match(self):
        baseline = self.copy_report(self.fixture("pass", "baseline"), "base-member-dirty")
        candidate = self.copy_report(self.fixture("pass", "candidate"), "candidate-member-dirty")

        def mutate(report):
            report["members"][0]["dirty"] = True

        self.rewrite_report(candidate, mutate)
        result = self.cli("--json", baseline, candidate)
        data = json.loads(result.stdout)
        self.assertIn("dirty-mismatch", data["flags"])
        self.assertIn("dirty-input", data["flags"])
        dirty = data["provenance"]["dirty"]
        self.assertFalse(dirty["match"])
        self.assertTrue(dirty["report_match"])
        self.assertTrue(dirty["either_dirty"])
        self.assertEqual(dirty["member_mismatches"], ["alpha"])

    def test_two_dirty_inputs_are_flagged_without_a_dirty_state_mismatch(self):
        baseline = self.copy_report(self.fixture("pass", "baseline"), "base-dirty")
        candidate = self.copy_report(self.fixture("pass", "candidate"), "candidate-dirty")

        def mutate(report):
            report["dirty"] = True
            for row in report["members"]:
                row["dirty"] = True

        self.rewrite_report(baseline, mutate)
        self.rewrite_report(candidate, mutate)
        result = self.cli("--json", baseline, candidate)
        data = json.loads(result.stdout)
        self.assertIn("dirty-input", data["flags"])
        self.assertNotIn("dirty-mismatch", data["flags"])
        self.assertTrue(data["provenance"]["dirty"]["match"])
        self.assertTrue(data["provenance"]["dirty"]["either_dirty"])

    def test_missing_candidate_member_is_not_run_and_not_a_regression(self):
        data = self.compare_json("not-run")
        self.assertFalse(data["regression"])
        self.assertEqual(data["counts"]["still-pass"], 1)
        self.assertEqual(data["counts"]["not-run"], 1)
        beta = next(member for member in data["members"] if member["id"] == "beta")
        self.assertEqual(beta["baseline_verdict"], "pass")
        self.assertIsNone(beta["candidate_verdict"])
        self.assertEqual(beta["classification"], "not-run")
        self.assertEqual(beta["not_run_in"], "candidate")

    def test_run_ids_resolve_under_the_report_root_and_latest_resolves_to_the_real_run(self):
        root = self.tmp / "fleet-timings"
        root.mkdir()
        shutil.copytree(self.fixture("pass", "baseline"), root / "run-a")
        shutil.copytree(self.fixture("pass", "candidate"), root / "run-b")
        os.symlink("run-b", root / "latest")

        result = self.cli("--json", "--report-root", root, "run-a", "latest")
        data = json.loads(result.stdout)
        self.assertEqual(data["baseline"]["run_id"], "run-a")
        self.assertEqual(data["candidate"]["run_id"], "run-b")
        self.assertEqual(data["counts"]["still-pass"], 2)

    def test_report_json_file_paths_are_accepted(self):
        result = self.cli(
            "--json",
            self.fixture("pass", "baseline") / "report.json",
            self.fixture("pass", "candidate") / "report.json",
        )
        data = json.loads(result.stdout)
        self.assertEqual(data["counts"]["still-pass"], 2)

    def test_other_file_paths_are_not_silent_report_directory_aliases(self):
        baseline = self.copy_report(self.fixture("pass", "baseline"), "base-with-summary")
        summary = baseline / "summary.md"
        summary.write_text("not the machine-readable report\n")

        result = self.cli(summary, self.fixture("pass", "candidate"), expected=2)
        self.assertIn("report.json", result.stderr)
        self.assertIn("summary.md", result.stderr)

    def test_json_output_is_byte_for_byte_deterministic(self):
        args = (
            "--json",
            self.fixture("pass", "baseline"),
            self.fixture("pass", "candidate"),
        )
        first = self.cli(*args)
        second = self.cli(*args)
        self.assertEqual(first.stdout, second.stdout)
        self.assertEqual(first.stderr, second.stderr)

    def test_json_out_cannot_overwrite_an_input_report(self):
        baseline = self.copy_report(self.fixture("pass", "baseline"), "base-output-target")
        candidate = self.copy_report(self.fixture("pass", "candidate"), "candidate-output-target")

        for side, directory in (("baseline", baseline), ("candidate", candidate)):
            with self.subTest(side=side):
                report_path = directory / "report.json"
                before = report_path.read_bytes()

                result = self.cli("--json-out", report_path, baseline, candidate, expected=2)
                self.assertIn("would overwrite", result.stderr)
                self.assertIn(side, result.stderr)
                self.assertEqual(report_path.read_bytes(), before)

    def test_json_out_cannot_overwrite_an_input_report_through_file_aliases(self):
        for side in ("baseline", "candidate"):
            for alias_kind in ("hard-link", "case-insensitive"):
                with self.subTest(side=side, alias_kind=alias_kind):
                    baseline = self.copy_report(
                        self.fixture("pass", "baseline"), f"base-{side}-{alias_kind}-alias-target"
                    )
                    candidate = self.copy_report(
                        self.fixture("pass", "candidate"), f"candidate-{side}-{alias_kind}-alias-target"
                    )
                    directory = baseline if side == "baseline" else candidate
                    report_path = directory / "report.json"
                    if alias_kind == "hard-link":
                        output = self.tmp / f"{side}-report-hard-link.json"
                        if output.exists():
                            output.unlink()
                        os.link(report_path, output)
                    else:
                        output = directory / "REPORT.JSON"
                        if not output.exists():
                            continue
                    before = report_path.read_bytes()

                    result = self.cli("--json-out", output, baseline, candidate, expected=2)
                    self.assertIn("would overwrite", result.stderr)
                    self.assertIn(side, result.stderr)
                    self.assertEqual(report_path.read_bytes(), before)

    def test_boots_mismatch_is_flagged_without_affecting_the_exit_status(self):
        baseline = self.copy_report(self.fixture("pass", "baseline"), "base-boots")
        candidate = self.copy_report(self.fixture("pass", "candidate"), "candidate-boots")

        def mutate(report):
            report["boots"] = "3"
            for row in report["members"]:
                row["boots"] = "3"

        self.rewrite_report(candidate, mutate)
        result = self.cli("--json", baseline, candidate)
        data = json.loads(result.stdout)
        self.assertFalse(data["regression"])
        self.assertIn("boots-mismatch", data["flags"])
        boots = data["provenance"]["boots"]
        self.assertFalse(boots["match"])
        self.assertFalse(boots["report_match"])
        self.assertEqual(boots["member_mismatches"], ["alpha", "beta"])

    def test_member_boots_mismatch_is_flagged_even_when_report_boots_match(self):
        baseline = self.copy_report(self.fixture("pass", "baseline"), "base-member-boots")
        candidate = self.copy_report(self.fixture("pass", "candidate"), "candidate-member-boots")

        def mutate(report):
            report["members"][0]["boots"] = "3"

        self.rewrite_report(candidate, mutate)
        result = self.cli("--json", baseline, candidate)
        data = json.loads(result.stdout)
        self.assertIn("boots-mismatch", data["flags"])
        boots = data["provenance"]["boots"]
        self.assertFalse(boots["match"])
        self.assertTrue(boots["report_match"])
        self.assertEqual(boots["member_mismatches"], ["alpha"])

    def test_vgate_only_mismatch_is_flagged_and_exact_partial_verdicts_remain_visible(self):
        baseline = self.copy_report(self.fixture("pass", "baseline"), "base-unfiltered")
        candidate = self.copy_report(self.fixture("pass", "candidate"), "candidate-filtered")

        def mutate(report):
            report["vgate_only"] = "leg-a"
            report["result"] = "partial-pass"
            report["counts"]["pass"] = 0
            report["counts"]["partial"] = 2
            for row in report["members"]:
                row["vgate_only"] = "leg-a"
                row["verdict"] = "partial"

        self.rewrite_report(candidate, mutate)
        result = self.cli("--json", baseline, candidate)
        data = json.loads(result.stdout)
        self.assertFalse(data["regression"])
        self.assertIn("vgate-only-mismatch", data["flags"])
        self.assertIn("filtered-input", data["flags"])
        self.assertEqual(data["counts"]["still-pass"], 2)
        self.assertEqual(
            [member["candidate_verdict"] for member in data["members"]],
            ["partial", "partial"],
        )
        vgate_only = data["provenance"]["vgate_only"]
        self.assertFalse(vgate_only["match"])
        self.assertFalse(vgate_only["report_match"])
        self.assertEqual(vgate_only["member_mismatches"], ["alpha", "beta"])
        self.assertTrue(vgate_only["either_filtered"])

    def test_matching_filtered_inputs_are_flagged_without_a_mismatch(self):
        baseline = self.copy_report(self.fixture("pass", "baseline"), "base-filtered")
        candidate = self.copy_report(self.fixture("pass", "candidate"), "candidate-filtered-match")

        def mutate(report):
            report["vgate_only"] = "leg-a"
            report["result"] = "partial-pass"
            report["counts"]["pass"] = 0
            report["counts"]["partial"] = 2
            for row in report["members"]:
                row["vgate_only"] = "leg-a"
                row["verdict"] = "partial"

        self.rewrite_report(baseline, mutate)
        self.rewrite_report(candidate, mutate)
        result = self.cli("--json", baseline, candidate)
        data = json.loads(result.stdout)
        self.assertNotIn("vgate-only-mismatch", data["flags"])
        self.assertIn("filtered-input", data["flags"])
        vgate_only = data["provenance"]["vgate_only"]
        self.assertTrue(vgate_only["match"])
        self.assertTrue(vgate_only["either_filtered"])

    def test_invalid_or_missing_reports_are_tool_errors(self):
        result = self.cli("missing-a", "missing-b", "--report-root", self.tmp, expected=2)
        self.assertIn("fleet-compare:", result.stderr)
        self.assertIn("missing-a", result.stderr)

        invalid = self.tmp / "invalid"
        invalid.mkdir()
        (invalid / "report.json").write_text("{}\n")
        result = self.cli(invalid, self.fixture("pass", "candidate"), expected=2)
        self.assertIn("fleet-compare:", result.stderr)

    def test_empty_positional_inputs_are_tool_errors(self):
        baseline = self.fixture("pass", "baseline")
        candidate = self.fixture("pass", "candidate")
        for position, args, cwd in (
            ("baseline", ("", candidate), baseline),
            ("candidate", (baseline, ""), candidate),
        ):
            with self.subTest(position=position):
                result = self.cli(*args, expected=2, cwd=cwd)
                self.assertIn("report input must not be empty", result.stderr)

    def test_empty_report_root_is_a_tool_error(self):
        result = self.cli(
            "--report-root", "",
            self.fixture("pass", "baseline"), self.fixture("pass", "candidate"),
            expected=2,
        )
        self.assertIn("--report-root must not be empty", result.stderr)

    def test_duplicate_selected_member_ids_are_tool_errors(self):
        baseline = self.copy_report(self.fixture("pass", "baseline"), "base-duplicate-selected")

        def mutate(report):
            report["selected"][1] = "alpha"
            report["members"][1]["id"] = "alpha"

        self.rewrite_report(baseline, mutate)
        result = self.cli(baseline, self.fixture("pass", "candidate"), expected=2)
        self.assertIn("selected member ids must be unique", result.stderr)

    def test_runner_error_is_not_a_product_failure_or_a_new_failure(self):
        baseline = self.copy_report(self.fixture("regression", "baseline"), "base-runner-error")
        candidate = self.copy_report(self.fixture("regression", "candidate"), "candidate-runner-error")

        def mutate(report):
            row = report["members"][1]
            row["rc"] = 2
            row["verdict"] = "runner-error"
            report["result"] = "runner-error"
            report["counts"]["fail"] = 0
            report["counts"]["runner-error"] = 1

        self.rewrite_report(candidate, mutate)
        result = self.cli("--json", baseline, candidate)
        data = json.loads(result.stdout)
        self.assertFalse(data["regression"])
        self.assertEqual(data["counts"]["new-failure"], 0)
        beta = next(member for member in data["members"] if member["id"] == "beta")
        self.assertEqual(beta["candidate_verdict"], "runner-error")
        self.assertEqual(beta["candidate_state"], "not-run")
        self.assertEqual(beta["classification"], "not-run")

    def test_report_revision_mismatch_is_flagged(self):
        baseline = self.copy_report(self.fixture("pass", "baseline"), "base-report-revision")
        candidate = self.copy_report(self.fixture("pass", "candidate"), "candidate-report-revision")

        def mutate(report):
            report["revision"] = "def456"

        self.rewrite_report(candidate, mutate)
        result = self.cli("--json", baseline, candidate)
        data = json.loads(result.stdout)
        self.assertIn("revision-mismatch", data["flags"])
        revision = data["provenance"]["revision"]
        self.assertFalse(revision["match"])
        self.assertFalse(revision["report_match"])
        self.assertEqual(revision["member_mismatches"], [])

    def test_member_revision_mismatch_is_flagged_even_when_report_revisions_match(self):
        baseline = self.copy_report(self.fixture("pass", "baseline"), "base-member-revision")
        candidate = self.copy_report(self.fixture("pass", "candidate"), "candidate-member-revision")

        def mutate(report):
            report["members"][0]["revision"] = "memberrev"

        self.rewrite_report(candidate, mutate)
        result = self.cli("--json", baseline, candidate)
        data = json.loads(result.stdout)
        self.assertIn("revision-mismatch", data["flags"])
        revision = data["provenance"]["revision"]
        self.assertTrue(revision["report_match"])
        self.assertEqual(revision["member_mismatches"], ["alpha"])

    def test_legacy_schema_one_report_reads_as_comparable_evidence(self):
        baseline = self.copy_report(self.fixture("pass", "baseline"), "baseline-legacy")

        def mutate(report):
            report["schema_version"] = 1
            report["counts"] = {
                "selected": 2,
                "started": 2,
                "passed": 2,
                "failed": 0,
                "unfinished": 0,
            }
            for row in report["members"]:
                row["result"] = "pass"
                del row["verdict"]

        self.rewrite_report(baseline, mutate)
        result = self.cli("--json", baseline, self.fixture("pass", "candidate"))
        data = json.loads(result.stdout)
        self.assertEqual(data["counts"]["still-pass"], 2)
        self.assertFalse(data["regression"])
        self.assertEqual(data["baseline"]["input_schema_version"], 1)
        self.assertEqual(data["candidate"]["input_schema_version"], 2)

        table = self.cli(baseline, self.fixture("pass", "candidate"))
        self.assertIn("input schema v1", table.stdout)

    def test_incomplete_candidate_row_is_not_run_not_a_new_failure(self):
        baseline = self.copy_report(self.fixture("pass", "baseline"), "base-complete")
        candidate = self.copy_report(self.fixture("pass", "candidate"), "candidate-incomplete")

        def mutate(report):
            report["members"] = report["members"][:1]
            report["result"] = "runner-error"
            report["counts"]["started"] = 1
            report["counts"]["pass"] = 1

        self.rewrite_report(candidate, mutate)
        result = self.cli("--json", baseline, candidate)
        data = json.loads(result.stdout)
        self.assertFalse(data["regression"])
        beta = next(member for member in data["members"] if member["id"] == "beta")
        self.assertEqual(beta["classification"], "not-run")
        self.assertEqual(beta["not_run_in"], "candidate")

    def test_candidate_only_member_is_not_run_in_the_baseline(self):
        baseline = self.copy_report(self.fixture("pass", "baseline"), "base-two-members")
        candidate = self.copy_report(self.fixture("pass", "candidate"), "candidate-three-members")

        def mutate(report):
            row = copy.deepcopy(report["members"][-1])
            row["sequence"] = 3
            row["id"] = "gamma"
            report["selected"].append("gamma")
            report["members"].append(row)
            report["counts"]["selected"] = 3
            report["counts"]["started"] = 3
            report["counts"]["pass"] = 3

        self.rewrite_report(candidate, mutate)
        result = self.cli("--json", baseline, candidate)
        data = json.loads(result.stdout)
        self.assertEqual(data["counts"]["not-run"], 1)
        gamma = data["members"][-1]
        self.assertEqual(gamma["id"], "gamma")
        self.assertIsNone(gamma["baseline_verdict"])
        self.assertEqual(gamma["candidate_verdict"], "pass")
        self.assertEqual(gamma["classification"], "not-run")
        self.assertEqual(gamma["not_run_in"], "baseline")

    def test_blocked_baseline_does_not_make_a_later_failure_new(self):
        baseline = self.copy_report(self.fixture("blocked", "candidate"), "baseline-was-blocked")
        candidate = self.copy_report(self.fixture("blocked", "baseline"), "candidate-now-fails")

        def mutate(report):
            row = report["members"][0]
            row["rc"] = 1
            row["verdict"] = "fail"
            report["result"] = "fail"
            report["counts"]["pass"] = 0
            report["counts"]["fail"] = 1

        self.rewrite_report(candidate, mutate)
        result = self.cli("--json", baseline, candidate)
        data = json.loads(result.stdout)
        self.assertFalse(data["regression"])
        self.assertEqual(data["counts"]["new-failure"], 0)
        self.assertEqual(data["members"][0]["classification"], "not-run")
        self.assertEqual(data["members"][0]["not_run_in"], "baseline")


if __name__ == "__main__":
    unittest.main()
