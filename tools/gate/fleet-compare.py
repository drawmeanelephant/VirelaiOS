#!/usr/bin/env python3
"""Compare two class-B fleet run reports.

The positional inputs may be report directories, report.json paths, or run ids
under the report root (default: artifacts/fleet-timings). The human output is
a Markdown table; --json prints the machine-readable comparison instead, and
--json-out writes that JSON while still printing the table.
"""

import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REPORT_ROOT = ROOT / "artifacts/fleet-timings"
REPORT_SCRIPT = Path(__file__).resolve().with_name("fleet-report.py")
REPORT_SPEC = importlib.util.spec_from_file_location("fleet_report", REPORT_SCRIPT)
fleet_report = importlib.util.module_from_spec(REPORT_SPEC)
REPORT_SPEC.loader.exec_module(fleet_report)

SCHEMA_VERSION = 1
NEW_FAILURE_RC = 1
COMPARER_ERROR_RC = 2
SUCCESS_VERDICTS = {"pass", "partial"}
FAILURE_VERDICTS = {"fail"}
BLOCKED_VERDICT = "blocked-prereq"
CLASSIFICATIONS = (
    "still-pass",
    "new-failure",
    "fixed",
    "blocked",
    "not-run",
    "still-fail",
)
HOST_FIELDS = ("system", "release", "machine", "hostname")
VALUE_PROVENANCE_FIELDS = (
    ("revision", "revision-mismatch"),
    ("boots", "boots-mismatch"),
    ("vgate_only", "vgate-only-mismatch"),
)


def outcome_state(member):
    if member is None or member["verdict"] is None:
        return "not-run"
    verdict = member["verdict"]
    if verdict in SUCCESS_VERDICTS:
        return "pass"
    if verdict in FAILURE_VERDICTS:
        return "failure"
    if verdict == BLOCKED_VERDICT:
        return "blocked"
    if verdict == "runner-error":
        return "not-run"
    raise ValueError(f"unknown member verdict: {verdict}")


def classify_member(baseline, candidate):
    baseline_state = outcome_state(baseline)
    candidate_state = outcome_state(candidate)
    if candidate_state == "blocked":
        return "blocked", None
    if baseline_state == "not-run" or candidate_state == "not-run":
        if baseline_state == "not-run" and candidate_state == "not-run":
            missing = "both"
        elif baseline_state == "not-run":
            missing = "baseline"
        else:
            missing = "candidate"
        return "not-run", missing
    if baseline_state == "blocked":
        return "not-run", "baseline"
    if baseline_state == "pass" and candidate_state == "pass":
        return "still-pass", None
    if baseline_state == "failure" and candidate_state == "pass":
        return "fixed", None
    if baseline_state == "pass" and candidate_state == "failure":
        return "new-failure", None
    return "still-fail", None


def host_mismatched_fields(baseline, candidate):
    extra_fields = sorted((set(baseline) | set(candidate)) - set(HOST_FIELDS))
    missing = object()
    return [
        field for field in (*HOST_FIELDS, *extra_fields)
        if baseline.get(field, missing) != candidate.get(field, missing)
    ]


def member_provenance_flags(baseline, candidate):
    if baseline is None or candidate is None:
        return []
    flags = []
    for field, flag in VALUE_PROVENANCE_FIELDS:
        if baseline[field] != candidate[field]:
            flags.append(flag)
    if host_mismatched_fields(baseline["host"], candidate["host"]):
        flags.append("host-mismatch")
    if baseline["dirty"] != candidate["dirty"]:
        flags.append("dirty-mismatch")
    if baseline["dirty"] or candidate["dirty"]:
        flags.append("dirty-input")
    return flags


def resolve_report_directory(value, report_root):
    if value == "":
        raise ValueError("report input must not be empty")
    path = Path(value)
    if path.exists():
        if path.is_file():
            if path.name != fleet_report.REPORT_NAME:
                raise ValueError(
                    f"report input file must be named {fleet_report.REPORT_NAME}: {value}"
                )
            path = path.parent
        if not path.is_dir():
            raise ValueError(f"report input is not a directory or report.json path: {value}")
        if not (path / fleet_report.REPORT_NAME).is_file():
            raise ValueError(f"report not found: {path / fleet_report.REPORT_NAME}")
        return path

    if path.is_absolute() or len(path.parts) != 1 or value in {".", ".."}:
        raise ValueError(f"report not found: {value}")
    run_path = Path(report_root) / value
    if not run_path.exists():
        raise ValueError(f"run id not found under {Path(report_root)}: {value}")
    if not run_path.is_dir():
        raise ValueError(f"run id is not a report directory: {value}")
    if not (run_path / fleet_report.REPORT_NAME).is_file():
        raise ValueError(f"report not found: {run_path / fleet_report.REPORT_NAME}")
    return run_path


def load_input(value, report_root):
    directory = resolve_report_directory(value, report_root)
    try:
        report = fleet_report.load(directory)
    except ValueError as error:
        raise ValueError(f"{value}: {error}") from None
    selected = report["selected"]
    if len(set(selected)) != len(selected):
        raise ValueError(f"{value}: selected member ids must be unique")
    return directory, report


def member_map(report):
    return {member["id"]: member for member in report["members"]}


def member_order(baseline, candidate):
    order = []
    seen = set()
    for report in (baseline, candidate):
        for member_id in report["selected"]:
            if member_id not in seen:
                seen.add(member_id)
                order.append(member_id)
    return order


def input_schema_version(report):
    return report.get("migrated_from_schema_version", report["schema_version"])


def run_metadata(value, directory, report):
    resolved = directory.resolve()
    return {
        "input": value,
        "run_id": resolved.name,
        "path": str(resolved),
        "input_schema_version": input_schema_version(report),
        "revision": report["revision"],
        "dirty": report["dirty"],
        "host": report["host"],
        "boots": report["boots"],
        "vgate_only": report["vgate_only"],
        "result": report["result"],
        "complete": report["complete"],
        "runner_error": report.get("runner_error"),
        "started_at": report["started_at"],
        "ended_at": report["ended_at"],
        "selected": report["selected"],
    }


def compare_provenance(baseline, candidate, comparisons):
    value_member_mismatches = {field: [] for field, _ in VALUE_PROVENANCE_FIELDS}
    host_member_mismatches = []
    dirty_member_mismatches = []
    for row in comparisons:
        flags = row["provenance_flags"]
        for field, flag in VALUE_PROVENANCE_FIELDS:
            if flag in flags:
                value_member_mismatches[field].append(row["id"])
        if "host-mismatch" in flags:
            host_member_mismatches.append(row["id"])
        if "dirty-mismatch" in flags:
            dirty_member_mismatches.append(row["id"])

    provenance = {}
    for field, _ in VALUE_PROVENANCE_FIELDS:
        report_match = baseline[field] == candidate[field]
        member_mismatches = value_member_mismatches[field]
        provenance[field] = {
            "match": report_match and not member_mismatches,
            "report_match": report_match,
            "member_mismatches": member_mismatches,
        }
    provenance["vgate_only"]["either_filtered"] = (
        baseline["vgate_only"] is not None or candidate["vgate_only"] is not None
    )

    host_report_fields = host_mismatched_fields(baseline["host"], candidate["host"])
    dirty_report_match = baseline["dirty"] == candidate["dirty"]
    either_dirty = bool(
        baseline["dirty"]
        or candidate["dirty"]
        or any(member["dirty"] for member in baseline["members"])
        or any(member["dirty"] for member in candidate["members"])
    )
    provenance["host"] = {
        "match": not host_report_fields and not host_member_mismatches,
        "report_match": not host_report_fields,
        "report_fields": host_report_fields,
        "member_mismatches": host_member_mismatches,
    }
    provenance["dirty"] = {
        "match": dirty_report_match and not dirty_member_mismatches,
        "report_match": dirty_report_match,
        "member_mismatches": dirty_member_mismatches,
        "either_dirty": either_dirty,
    }
    return provenance


def compare_reports(baseline, candidate):
    baseline_members = member_map(baseline)
    candidate_members = member_map(candidate)
    comparisons = []
    counts = {classification: 0 for classification in CLASSIFICATIONS}
    new_failures = []

    for member_id in member_order(baseline, candidate):
        baseline_member = baseline_members.get(member_id)
        candidate_member = candidate_members.get(member_id)
        classification, not_run_in = classify_member(baseline_member, candidate_member)
        row = {
            "id": member_id,
            "baseline_verdict": baseline_member["verdict"] if baseline_member is not None else None,
            "candidate_verdict": candidate_member["verdict"] if candidate_member is not None else None,
            "baseline_state": outcome_state(baseline_member),
            "candidate_state": outcome_state(candidate_member),
            "classification": classification,
            "provenance_flags": member_provenance_flags(baseline_member, candidate_member),
        }
        if not_run_in is not None:
            row["not_run_in"] = not_run_in
        comparisons.append(row)
        counts[classification] += 1
        if classification == "new-failure":
            new_failures.append(member_id)

    provenance = compare_provenance(baseline, candidate, comparisons)
    flags = []
    if not provenance["revision"]["match"]:
        flags.append("revision-mismatch")
    if not provenance["host"]["match"]:
        flags.append("host-mismatch")
    if not provenance["dirty"]["match"]:
        flags.append("dirty-mismatch")
    if not provenance["boots"]["match"]:
        flags.append("boots-mismatch")
    if not provenance["vgate_only"]["match"]:
        flags.append("vgate-only-mismatch")
    if provenance["vgate_only"]["either_filtered"]:
        flags.append("filtered-input")
    if provenance["dirty"]["either_dirty"]:
        flags.append("dirty-input")

    return {
        "counts": counts,
        "members": comparisons,
        "new_failures": new_failures,
        "regression": bool(new_failures),
        "flags": flags,
        "provenance": provenance,
    }


def compare_inputs(baseline_value, candidate_value, report_root=DEFAULT_REPORT_ROOT):
    if str(report_root) == "":
        raise ValueError("--report-root must not be empty")
    baseline_directory, baseline = load_input(baseline_value, report_root)
    candidate_directory, candidate = load_input(candidate_value, report_root)
    comparison = compare_reports(baseline, candidate)
    return {
        "schema_version": SCHEMA_VERSION,
        "baseline": run_metadata(baseline_value, baseline_directory, baseline),
        "candidate": run_metadata(candidate_value, candidate_directory, candidate),
        **comparison,
    }


def verdict_text(value):
    return "not-run" if value is None else value


def markdown_evidence(value):
    """Renderer-inert exact JSON text for an untrusted evidence string."""
    encoded = json.dumps(value, ensure_ascii=True, allow_nan=False)
    encoded = encoded.replace("|", "\\u007c").replace("`", "\\u0060")
    return "`" + encoded + "`"


def markdown_optional_evidence(value):
    if value is None:
        return "`null`"
    return markdown_evidence(value)


def host_text(host):
    system = markdown_evidence(host["system"])
    release = markdown_evidence(host["release"])
    machine = markdown_evidence(host["machine"])
    hostname = markdown_evidence(host["hostname"])
    return f"{system} {release} {machine} ({hostname})"


def run_text(metadata):
    dirty = "dirty" if metadata["dirty"] else "clean"
    boots = markdown_optional_evidence(metadata["boots"])
    vgate_only = markdown_optional_evidence(metadata["vgate_only"])
    input_schema = metadata["input_schema_version"]
    schema = ""
    if input_schema != fleet_report.SCHEMA_VERSION:
        schema = f", input schema v{input_schema}"
    return (
        f"{markdown_evidence(metadata['run_id'])} — result {markdown_evidence(metadata['result'])}{schema}, "
        f"revision {markdown_evidence(metadata['revision'])} ({dirty}), host {host_text(metadata['host'])}, "
        f"BOOTS {boots}, VGATE_ONLY {vgate_only}"
    )


def markdown_table(comparison):
    counts = comparison["counts"]
    lines = [
        "## Fleet comparison",
        "",
        f"Baseline: {run_text(comparison['baseline'])}",
        f"Candidate: {run_text(comparison['candidate'])}",
        "Flags: " + (", ".join(comparison["flags"]) if comparison["flags"] else "none"),
        "",
        "| Member | Baseline | Candidate | Classification |",
        "| --- | --- | --- | --- |",
    ]
    for row in comparison["members"]:
        member_id = markdown_evidence(row["id"])
        lines.append(
            f"| {member_id} | {verdict_text(row['baseline_verdict'])} | "
            f"{verdict_text(row['candidate_verdict'])} | {row['classification']} |"
        )
    lines += [
        "",
        "Counts: " + ", ".join(
            f"{classification} {counts[classification]}" for classification in CLASSIFICATIONS
        ),
    ]
    if comparison["regression"]:
        lines.append(
            "Result: NEW FAILURE: "
            + ", ".join(markdown_evidence(member_id) for member_id in comparison["new_failures"])
        )
    else:
        lines.append("Result: no new failures")
    lines.append("")
    return "\n".join(lines)


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", help="baseline report directory, report.json path, or run id")
    parser.add_argument("candidate", help="candidate report directory, report.json path, or run id")
    parser.add_argument(
        "--report-root",
        default=str(DEFAULT_REPORT_ROOT),
        help="directory containing run-id subdirectories (default: %(default)s)",
    )
    parser.add_argument("--json", action="store_true", help="print JSON instead of the table")
    parser.add_argument(
        "--json-out",
        help="write the machine-readable JSON comparison to this path while printing the table",
    )
    return parser


def same_file(left, right):
    try:
        return os.path.samefile(left, right)
    except OSError:
        return Path(left).resolve() == Path(right).resolve()


def overwritten_input_report(comparison, output):
    destination = Path(output)
    for side in ("baseline", "candidate"):
        report_path = Path(comparison[side]["path"]) / fleet_report.REPORT_NAME
        if same_file(destination, report_path):
            return side
    return None


def write_json(path, text):
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(text)


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.json and args.json_out is not None:
        parser.error("--json and --json-out are mutually exclusive")
    if args.json_out == "":
        parser.error("--json-out must not be empty")
    try:
        comparison = compare_inputs(args.baseline, args.candidate, args.report_root)
    except ValueError as error:
        print(f"fleet-compare: {error}", file=sys.stderr)
        return COMPARER_ERROR_RC

    machine = json.dumps(comparison, indent=2, allow_nan=False) + "\n"
    if args.json:
        print(machine, end="")
    else:
        if args.json_out is not None:
            overwritten = overwritten_input_report(comparison, args.json_out)
            if overwritten is not None:
                print(
                    f"fleet-compare: --json-out {args.json_out} would overwrite "
                    f"the {overwritten} input report",
                    file=sys.stderr,
                )
                return COMPARER_ERROR_RC
            try:
                write_json(args.json_out, machine)
            except OSError as error:
                print(f"fleet-compare: cannot write {args.json_out}: {error}", file=sys.stderr)
                return COMPARER_ERROR_RC
        print(markdown_table(comparison), end="")
    return NEW_FAILURE_RC if comparison["regression"] else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print(f"fleet-compare: {error}", file=sys.stderr)
        sys.exit(COMPARER_ERROR_RC)
