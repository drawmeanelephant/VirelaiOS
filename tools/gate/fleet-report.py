#!/usr/bin/env python3
"""Machine-readable class-B fleet timing and result reports."""

import argparse
import copy
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
import time


SCHEMA_VERSION = 2
LEGACY_SCHEMA_VERSION = 1
ROOT = Path(__file__).resolve().parents[2]
REPORT_NAME = "report.json"
SUMMARY_NAME = "summary.md"
MEMBER_KINDS = {"spec", "script"}
MEMBER_VERDICTS = {"pass", "fail", "blocked-prereq", "runner-error", "partial"}
VERDICT_COUNT_KEYS = ("pass", "fail", "blocked-prereq", "runner-error", "partial")
BASE_REPORT_RESULTS = {"pass", "fail", "blocked-prereq", "runner-error"}
REPORT_RESULTS = {"running", *BASE_REPORT_RESULTS, *(f"partial-{result}" for result in BASE_REPORT_RESULTS)}
FAIL_RC = 1
RUNNER_ERROR_RC = 2
BLOCKED_PREREQ_RC = 3
REPORTER_ERROR_RC = 70


def verdict_for_rc(rc, vgate_only=None, kind="spec"):
    """Map one member's exit status to the verdict contract for its kind."""
    if rc == 0:
        return "partial" if vgate_only is not None else "pass"
    if rc == REPORTER_ERROR_RC:
        return "runner-error"
    if kind == "script":
        return "fail"
    if rc == FAIL_RC:
        return "fail"
    if rc == BLOCKED_PREREQ_RC:
        return "blocked-prereq"
    return "runner-error"


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def host_info():
    return {
        "system": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "hostname": platform.node(),
    }


def git_state(root=ROOT):
    def git(*args):
        return subprocess.run(
            ["git", "-C", str(root), *args],
            text=True,
            capture_output=True,
            check=False,
        )

    try:
        revision = git("rev-parse", "--verify", "HEAD")
        status = git("status", "--porcelain")
    except OSError:
        return {"revision": "unknown", "dirty": True}
    return {
        "revision": revision.stdout.strip() if revision.returncode == 0 else "unknown",
        "dirty": status.returncode != 0 or bool(status.stdout.strip()),
    }


def run_environment():
    return {
        "boots": os.environ.get("BOOTS") or None,
        "vgate_only": os.environ.get("VGATE_ONLY") or None,
    }


def count_members(selected, members):
    counts = {
        "selected": len(selected),
        "started": len(members),
    }
    for verdict in VERDICT_COUNT_KEYS:
        counts[verdict] = sum(1 for member in members if member["verdict"] == verdict)
    counts["unfinished"] = sum(1 for member in members if member["verdict"] is None)
    return counts


def refresh_counts(report):
    report["counts"] = count_members(report["selected"], report["members"])


def validate_host(host, where):
    if not isinstance(host, dict):
        raise ValueError(f"{where}: host must be an object")
    for key in ("system", "release", "machine", "hostname"):
        if not isinstance(host.get(key), str):
            raise ValueError(f"{where}: host.{key} must be a string")


def validate_optional_string(value, where):
    if value is not None and not isinstance(value, str):
        raise ValueError(f"{where} must be a string or null")


def validate_timestamp(value, where, optional=False):
    if value is None and optional:
        return
    if not isinstance(value, str) or not value:
        raise ValueError(f"{where} must be a non-empty timestamp string")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as error:
        raise ValueError(f"{where} must be an ISO timestamp") from error
    if parsed.tzinfo is None:
        raise ValueError(f"{where} must carry a timezone")


CURRENT_REPORT_KEYS = (
    "schema_version", "started_at", "ended_at", "complete", "result",
    "selected", "revision", "dirty", "host", "boots", "vgate_only",
    "counts", "members",
)
CURRENT_MEMBER_KEYS = (
    "sequence", "id", "kind", "verdict", "rc", "started_at",
    "ended_at", "wall_seconds", "boots", "vgate_only", "revision",
    "dirty", "host",
)
LEGACY_MEMBER_KEYS = tuple("result" if key == "verdict" else key for key in CURRENT_MEMBER_KEYS)
LEGACY_MEMBER_RESULTS = {"running", "pass", "fail", "partial"}
LEGACY_COUNT_KEYS = ("selected", "started", "passed", "failed", "unfinished")


def validate_keys(value, required, where, optional=()):
    missing = [key for key in required if key not in value]
    if missing:
        raise ValueError(f"{where} missing required keys: {', '.join(missing)}")
    allowed = set(required) | set(optional)
    extra = [key for key in value if key not in allowed]
    if extra:
        raise ValueError(f"{where} has unknown keys: {', '.join(sorted(extra))}")


def validate_report_envelope(report, results):
    validate_timestamp(report.get("started_at"), "started_at")
    if not isinstance(report.get("revision"), str) or not report["revision"]:
        raise ValueError("revision must be a non-empty string")
    validate_timestamp(report.get("ended_at"), "ended_at", optional=True)
    validate_optional_string(report.get("boots"), "boots")
    validate_optional_string(report.get("vgate_only"), "vgate_only")
    if not isinstance(report.get("complete"), bool):
        raise ValueError("complete must be a boolean")
    if not isinstance(report.get("dirty"), bool):
        raise ValueError("dirty must be a boolean")
    if report.get("result") not in results:
        raise ValueError("result is not a known fleet report result")
    validate_host(report.get("host"), "report")
    if not isinstance(report.get("selected"), list):
        raise ValueError("selected must be a list")
    if not report["selected"]:
        raise ValueError("selected must not be empty")
    if any(not isinstance(member, str) or not member for member in report["selected"]):
        raise ValueError("selected entries must be non-empty strings")


def validate_member_shape(member, where, legacy=False):
    if not isinstance(member, dict):
        raise ValueError(f"{where} must be an object")
    validate_keys(member, LEGACY_MEMBER_KEYS if legacy else CURRENT_MEMBER_KEYS, where)
    if not isinstance(member.get("sequence"), int) or isinstance(member["sequence"], bool) or member["sequence"] < 1:
        raise ValueError(f"{where}.sequence must be a positive integer")
    if not isinstance(member.get("id"), str) or not member["id"]:
        raise ValueError(f"{where}.id must be a non-empty string")
    if member.get("kind") not in MEMBER_KINDS:
        raise ValueError(f"{where}.kind must be spec or script")
    if legacy:
        if member.get("result") not in LEGACY_MEMBER_RESULTS:
            raise ValueError(f"{where}.result is not known")
    else:
        verdict = member.get("verdict")
        if verdict is not None and verdict not in MEMBER_VERDICTS:
            raise ValueError(f"{where}.verdict is not known")
    code = member.get("rc")
    if code is not None and (not isinstance(code, int) or isinstance(code, bool) or not 0 <= code <= 255):
        raise ValueError(f"{where}.rc must be null or an integer in 0..255")
    validate_timestamp(member.get("started_at"), f"{where}.started_at")
    if not isinstance(member.get("revision"), str) or not member["revision"]:
        raise ValueError(f"{where}.revision must be a non-empty string")
    validate_timestamp(member.get("ended_at"), f"{where}.ended_at", optional=True)
    validate_optional_string(member.get("boots"), f"{where}.boots")
    validate_optional_string(member.get("vgate_only"), f"{where}.vgate_only")
    wall = member.get("wall_seconds")
    if wall is not None and (
        not isinstance(wall, (int, float))
        or isinstance(wall, bool)
        or not math.isfinite(wall)
        or wall < 0
    ):
        raise ValueError(f"{where}.wall_seconds must be null or a finite non-negative number")
    if not isinstance(member.get("dirty"), bool):
        raise ValueError(f"{where}.dirty must be a boolean")
    validate_host(member.get("host"), where)
    if member["rc"] is None:
        unfinished_bad = (
            member["result"] != "running" if legacy else member["verdict"] is not None
        )
        if unfinished_bad or member["ended_at"] is not None or member["wall_seconds"] is not None:
            raise ValueError(f"{where} is unfinished but carries finished fields")
    else:
        finished_bad = (
            member["result"] == "running" if legacy else member["verdict"] is None
        )
        if finished_bad or member["ended_at"] is None or member["wall_seconds"] is None:
            raise ValueError(f"{where} is finished but missing finished fields")


def validate_member_order(report, legacy=False):
    selected = report["selected"]
    members = report["members"]
    if len(members) > len(selected):
        raise ValueError("members cannot exceed the selected member rows")
    for index, member in enumerate(members):
        where = f"members[{index + 1}]"
        if member["sequence"] != index + 1 or member["id"] != selected[index]:
            raise ValueError(f"{where} does not match the selected member order")
        unfinished = member["result"] == "running" if legacy else member["verdict"] is None
        if unfinished and index != len(members) - 1:
            raise ValueError(f"{where} is unfinished but later member rows exist")


def validate_vgate_only_provenance(report):
    expected = report["vgate_only"]
    for index, member in enumerate(report["members"], 1):
        if member["vgate_only"] != expected:
            raise ValueError(f"members[{index}].vgate_only must exactly match report vgate_only")


def validate_runner_error(value):
    if value is None:
        return
    if not isinstance(value, dict):
        raise ValueError("runner_error must be an object or null")
    validate_keys(value, ("step", "rc"), "runner_error")
    if not isinstance(value.get("step"), str) or not value["step"]:
        raise ValueError("runner_error.step must be a non-empty string")
    if not isinstance(value.get("rc"), int) or isinstance(value["rc"], bool) or not 1 <= value["rc"] <= 255:
        raise ValueError("runner_error.rc must be an integer in 1..255")


def legacy_base_result(report):
    members = report["members"]
    complete_rows = len(members) == len(report["selected"])
    successful = all(member.get("verdict", member.get("result")) in {"pass", "partial"} for member in members)
    return "pass" if complete_rows and successful else "fail"


def current_base_result(report, legacy_provenance=False):
    if legacy_provenance:
        return legacy_base_result(report)
    members = report["members"]
    verdicts = [member["verdict"] for member in members]
    if "fail" in verdicts:
        return "fail"
    if (
        report.get("runner_error") is not None
        or "runner-error" in verdicts
        or len(members) < len(report["selected"])
        or any(verdict is None for verdict in verdicts)
    ):
        return "runner-error"
    if "blocked-prereq" in verdicts:
        return "blocked-prereq"
    if len(members) == len(report["selected"]) and all(
        verdict in {"pass", "partial"} for verdict in verdicts
    ):
        return "pass"
    return "runner-error"


def expected_report_result(report, legacy_provenance=False):
    if not report["complete"]:
        return "running"
    base = current_base_result(report, legacy_provenance)
    return f"partial-{base}" if report["vgate_only"] is not None else base


def validate_lifecycle(report, legacy_provenance=False):
    expected = expected_report_result(report, legacy_provenance)
    if report["result"] != expected:
        raise ValueError(f"result must be {expected} for the member evidence")
    if report["complete"] and report["ended_at"] is None:
        raise ValueError("a complete report must carry ended_at")
    if not report["complete"] and report["ended_at"] is not None:
        raise ValueError("a running report cannot carry ended_at")
    if not report["complete"] and report.get("runner_error") is not None:
        raise ValueError("a running report cannot carry a terminal runner_error")


def validate_current_report(report, legacy_provenance=False):
    if not isinstance(report, dict):
        raise ValueError("report must be an object")
    optional = {"runner_error"}
    if legacy_provenance:
        optional.add("migrated_from_schema_version")
    validate_keys(report, CURRENT_REPORT_KEYS, "report", optional)
    if "migrated_from_schema_version" in report and not legacy_provenance:
        raise ValueError("schema-v2 reports cannot claim legacy migration provenance")
    if (
        not isinstance(report.get("schema_version"), int)
        or isinstance(report["schema_version"], bool)
        or report["schema_version"] != SCHEMA_VERSION
    ):
        raise ValueError(f"schema_version must be {SCHEMA_VERSION}")
    validate_report_envelope(report, REPORT_RESULTS)
    validate_runner_error(report.get("runner_error"))
    counts = report.get("counts")
    if not isinstance(counts, dict):
        raise ValueError("counts must be an object")
    count_keys = ("selected", "started", *VERDICT_COUNT_KEYS, "unfinished")
    validate_keys(counts, count_keys, "counts")
    for key in count_keys:
        value = counts.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError(f"counts.{key} must be a non-negative integer")
    members = report.get("members")
    if not isinstance(members, list):
        raise ValueError("members must be a list")
    for index, member in enumerate(members, 1):
        where = f"members[{index}]"
        validate_member_shape(member, where)
        if member["rc"] is not None:
            if legacy_provenance and member["rc"] != 0:
                expected = "fail"
            else:
                expected = verdict_for_rc(member["rc"], member["vgate_only"], member["kind"])
            if member["verdict"] != expected:
                raise ValueError(f"{where} has rc {member['rc']} but verdict is not {expected}")
    validate_member_order(report)
    validate_vgate_only_provenance(report)
    expected_counts = count_members(report["selected"], members)
    if counts != expected_counts:
        raise ValueError("counts do not match the member rows")
    validate_lifecycle(report, legacy_provenance)


def validate_legacy_report(report):
    if not isinstance(report, dict):
        raise ValueError("report must be an object")
    validate_keys(report, CURRENT_REPORT_KEYS, "report")
    if (
        not isinstance(report.get("schema_version"), int)
        or isinstance(report["schema_version"], bool)
        or report["schema_version"] != LEGACY_SCHEMA_VERSION
    ):
        raise ValueError(f"schema_version must be {LEGACY_SCHEMA_VERSION} for a legacy report")
    validate_report_envelope(report, {"running", "pass", "fail", "partial-pass", "partial-fail"})
    counts = report.get("counts")
    if not isinstance(counts, dict):
        raise ValueError("counts must be an object")
    validate_keys(counts, LEGACY_COUNT_KEYS, "counts")
    for key in LEGACY_COUNT_KEYS:
        value = counts.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError(f"counts.{key} must be a non-negative integer")
    members = report.get("members")
    if not isinstance(members, list):
        raise ValueError("members must be a list")
    for index, member in enumerate(members, 1):
        where = f"members[{index}]"
        validate_member_shape(member, where, legacy=True)
        if member["rc"] == 0:
            expected = "partial" if member["vgate_only"] is not None else "pass"
            if member["result"] != expected:
                raise ValueError(f"{where} has rc 0 but result is not {expected}")
        elif member["rc"] is not None and member["result"] != "fail":
            raise ValueError(f"{where} has a nonzero rc but is not fail")
    validate_member_order(report, legacy=True)
    validate_vgate_only_provenance(report)
    expected_counts = {
        "selected": len(report["selected"]),
        "started": len(members),
        "passed": sum(1 for member in members if member["rc"] == 0),
        "failed": sum(1 for member in members if member["rc"] is not None and member["rc"] != 0),
        "unfinished": sum(1 for member in members if member["rc"] is None),
    }
    if counts != expected_counts:
        raise ValueError("counts do not match the member rows")
    validate_lifecycle(report, legacy_provenance=True)


def migrate_legacy_report(report):
    """Validate a schema-v1 report, then normalize its historical taxonomy."""
    validate_legacy_report(report)
    migrated = copy.deepcopy(report)
    for member in migrated["members"]:
        legacy_result = member.pop("result")
        if member["rc"] is None:
            member["verdict"] = None
        elif member["rc"] == 0:
            member["verdict"] = "partial" if member.get("vgate_only") is not None else "pass"
        else:
            member["verdict"] = "fail"
        if legacy_result == "running" and member["verdict"] is not None:
            raise ValueError("legacy running member migrated to a terminal verdict")
    migrated["schema_version"] = SCHEMA_VERSION
    migrated["migrated_from_schema_version"] = LEGACY_SCHEMA_VERSION
    refresh_counts(migrated)
    validate_current_report(migrated, legacy_provenance=True)
    return migrated


def coerce_report(report):
    if not isinstance(report, dict):
        raise ValueError("report must be an object")
    version = report.get("schema_version")
    if not isinstance(version, int) or isinstance(version, bool):
        raise ValueError(f"schema_version must be {SCHEMA_VERSION} (or {LEGACY_SCHEMA_VERSION} for a legacy report)")
    if version == SCHEMA_VERSION:
        if "migrated_from_schema_version" in report:
            raise ValueError("schema-v2 reports cannot claim legacy migration provenance")
        return report
    if version == LEGACY_SCHEMA_VERSION:
        return migrate_legacy_report(report)
    raise ValueError(f"schema_version must be {SCHEMA_VERSION} (or {LEGACY_SCHEMA_VERSION} for a legacy report)")


def normalize_report(report):
    report = coerce_report(report)
    if report.get("migrated_from_schema_version") != LEGACY_SCHEMA_VERSION:
        validate_current_report(report)
    return report


def validate_report(report):
    normalize_report(report)

def seconds_text(value):
    return "—" if value is None else f"{value:.3f}"


def code_text(value):
    return "—" if value is None else str(value)


def env_text(value, empty):
    return empty if value is None else f"`{value}`"


def verdict_text(value):
    return "running" if value is None else value


def markdown_summary(report):
    if isinstance(report, dict) and report.get("schema_version") == LEGACY_SCHEMA_VERSION:
        report = normalize_report(report)
    members = sorted(
        report["members"],
        key=lambda member: member["wall_seconds"] if member["wall_seconds"] is not None else -1,
        reverse=True,
    )
    nonpass = [
        member for member in members
        if member["verdict"] in {"fail", "blocked-prereq", "runner-error"}
    ]
    counts = report["counts"]
    host = report["host"]
    lines = [
        "## Class-B fleet member results",
        "",
        f"Revision: `{report['revision']}` ({'dirty' if report['dirty'] else 'clean'})",
        f"Host: `{host['system']} {host['release']} {host['machine']}` (`{host['hostname']}`)",
        f"Started: `{report['started_at']}`",
        f"Ended: {env_text(report['ended_at'], '—')}",
        f"BOOTS: {env_text(report['boots'], 'default')}; "
        f"VGATE_ONLY: {env_text(report['vgate_only'], 'unfiltered')}",
        "",
    ]
    if not report["complete"]:
        lines += [
            "**Partial report:** the fleet did not reach its final summary; "
            "unfinished members are not passes.",
            "",
        ]
    lines += [
        f"Result: `{report['result']}`; selected {counts['selected']}, "
        f"pass {counts['pass']}, fail {counts['fail']}, "
        f"blocked-prereq {counts['blocked-prereq']}, "
        f"runner-error {counts['runner-error']}, partial {counts['partial']}, "
        f"unfinished {counts['unfinished']}.",
        "",
        "| Member (slowest first) | Seq | Kind | Wall seconds | rc | Verdict | BOOTS | VGATE_ONLY | Started | Ended |",
        "| --- | ---: | --- | ---: | ---: | --- | --- | --- | --- | --- |",
    ]
    for member in members:
        lines.append(
            f"| {member['id']} | {member['sequence']} | {member['kind']} | "
            f"{seconds_text(member['wall_seconds'])} | {code_text(member['rc'])} | "
            f"{verdict_text(member['verdict'])} | {member['boots'] or 'default'} | "
            f"{member['vgate_only'] or '—'} | {member['started_at']} | "
            f"{member['ended_at'] or '—'} |"
        )
    lines += [
        "",
        "### Non-pass members",
        "",
        "| Member | Seq | Kind | Wall seconds | rc | Verdict | Started | Ended |",
        "| --- | ---: | --- | ---: | ---: | --- | --- | --- |",
    ]
    for member in nonpass:
        lines.append(
            f"| {member['id']} | {member['sequence']} | {member['kind']} | "
            f"{seconds_text(member['wall_seconds'])} | {code_text(member['rc'])} | "
            f"{member['verdict']} | {member['started_at']} | {member['ended_at'] or '—'} |"
        )
    if not nonpass:
        lines.append("| — | — | — | — | — | — | — | — |")
    lines.append("")
    return "\n".join(lines)

def report_path(directory):
    return Path(directory) / REPORT_NAME


def save(report, directory):
    report = coerce_report(report)
    refresh_counts(report)
    validate_current_report(report)
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    report_temporary = directory / "report.json.tmp"
    summary_temporary = directory / "summary.md.tmp"
    report_temporary.write_text(json.dumps(report, indent=2) + "\n")
    summary_temporary.write_text(markdown_summary(report))
    report_temporary.replace(report_path(directory))
    summary_temporary.replace(directory / SUMMARY_NAME)


def load(directory):
    try:
        report = json.loads(report_path(directory).read_text())
    except FileNotFoundError as error:
        raise ValueError(f"report not found: {error.filename}") from None
    return normalize_report(report)


def publish_latest(directory, run_id):
    if not run_id or run_id in {".", ".."} or "/" in run_id:
        raise ValueError("run id must be a single relative path component")
    directory = Path(directory)
    temporary = directory / f".latest.{os.getpid()}"
    try:
        temporary.unlink(missing_ok=True)
        os.symlink(run_id, temporary)
        os.replace(temporary, directory / "latest")
    finally:
        temporary.unlink(missing_ok=True)


def initialize(directory, selected):
    if report_path(directory).exists():
        raise ValueError(f"report already exists: {report_path(directory)}")
    metadata = git_state()
    environment = run_environment()
    report = {
        "schema_version": SCHEMA_VERSION,
        "started_at": utc_now(),
        "ended_at": None,
        "complete": False,
        "result": "running",
        "selected": list(selected),
        "revision": metadata["revision"],
        "dirty": metadata["dirty"],
        "host": host_info(),
        "boots": environment["boots"],
        "vgate_only": environment["vgate_only"],
        "counts": {},
        "members": [],
    }
    save(report, directory)


def shell_status(returncode):
    return 128 + (-returncode) if returncode < 0 else returncode


def run_member(directory, sequence, member_id, kind, command):
    report = load(directory)
    if sequence != len(report["members"]) + 1:
        raise ValueError(
            f"member sequence {sequence} does not follow {len(report['members'])} recorded member(s)"
        )
    if sequence > len(report["selected"]) or member_id != report["selected"][sequence - 1]:
        raise ValueError(
            f"member {member_id} does not match selected member {sequence}: "
            f"{report['selected'][sequence - 1] if sequence <= len(report['selected']) else '<none>'}"
        )
    metadata = git_state()
    environment = run_environment()
    member = {
        "sequence": sequence,
        "id": member_id,
        "kind": kind,
        "verdict": None,
        "rc": None,
        "started_at": utc_now(),
        "ended_at": None,
        "wall_seconds": None,
        "boots": environment["boots"],
        "vgate_only": environment["vgate_only"],
        "revision": metadata["revision"],
        "dirty": metadata["dirty"],
        "host": host_info(),
    }
    report["members"].append(member)
    save(report, directory)
    start = time.monotonic()
    try:
        completed = subprocess.run(command, check=False)
        returncode = completed.returncode
    except FileNotFoundError as error:
        print(f"fleet-report: {error}", file=sys.stderr)
        returncode = 127
    except OSError as error:
        print(f"fleet-report: {error}", file=sys.stderr)
        returncode = 126
    except KeyboardInterrupt:
        returncode = 130
    wall = time.monotonic() - start
    rc = shell_status(returncode)
    member["rc"] = rc
    member["verdict"] = verdict_for_rc(rc, member["vgate_only"], kind)
    member["ended_at"] = utc_now()
    member["wall_seconds"] = wall
    save(report, directory)
    return rc


def finish(directory):
    report = load(directory)
    report["ended_at"] = utc_now()
    report["complete"] = True
    report["result"] = expected_report_result(report)
    save(report, directory)


def fail_run(directory, step, rc):
    if not isinstance(rc, int) or not 1 <= rc <= 255:
        raise ValueError("fleet runner-error rc must be an integer in 1..255")
    report = load(directory)
    report["ended_at"] = utc_now()
    report["complete"] = True
    report["runner_error"] = {"step": step, "rc": rc}
    report["result"] = expected_report_result(report)
    save(report, directory)


class ReporterArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(REPORTER_ERROR_RC, f"{self.prog}: error: {message}\n")


def main():
    parser = ReporterArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    init = actions.add_parser("init", help="start a fresh fleet report")
    init.add_argument("directory")
    init.add_argument("selected", nargs="+")
    run = actions.add_parser("run-member", help="run one member and record its result")
    run.add_argument("directory")
    run.add_argument("sequence", type=int)
    run.add_argument("member_id")
    run.add_argument("kind", choices=sorted(MEMBER_KINDS))
    run.add_argument("command", nargs=argparse.REMAINDER)
    latest = actions.add_parser("publish-latest", help="atomically point latest at a run id")
    latest.add_argument("directory")
    latest.add_argument("run_id")
    fail = actions.add_parser("fail-run", help="record a terminal fleet-level runner error")
    fail.add_argument("directory")
    fail.add_argument("step")
    fail.add_argument("rc", type=int)
    for name in ("finish", "summary", "validate"):
        action = actions.add_parser(name)
        action.add_argument("directory")
    args = parser.parse_args()

    if args.action == "init":
        initialize(args.directory, args.selected)
        return 0
    if args.action == "run-member":
        if args.sequence < 1:
            parser.error("sequence must be positive")
        command = list(args.command)
        if command[:1] == ["--"]:
            command = command[1:]
        if not command:
            parser.error("a member command is required")
        return run_member(args.directory, args.sequence, args.member_id, args.kind, command)
    if args.action == "finish":
        finish(args.directory)
        return 0
    if args.action == "publish-latest":
        publish_latest(args.directory, args.run_id)
        return 0
    if args.action == "fail-run":
        fail_run(args.directory, args.step, args.rc)
        return 0
    report = load(args.directory)
    if args.action == "summary":
        print(markdown_summary(report), end="")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print(f"fleet-report: {error}", file=sys.stderr)
        sys.exit(REPORTER_ERROR_RC)
