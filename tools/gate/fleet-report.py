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
REPORT_RESULTS = {"running", "pass", "fail", "partial-pass", "partial-fail"}
FAIL_RC = 1
RUNNER_ERROR_RC = 2
BLOCKED_PREREQ_RC = 3


def verdict_for_rc(rc, vgate_only=None):
    """Map a taxonomy-aware member exit status to its terminal verdict."""
    if rc == 0:
        return "partial" if vgate_only is not None else "pass"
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


def validate_current_report(report):
    if not isinstance(report, dict):
        raise ValueError("report must be an object")
    report_keys = (
        "schema_version", "started_at", "ended_at", "complete", "result",
        "selected", "revision", "dirty", "host", "boots", "vgate_only",
        "counts", "members",
    )
    missing = [key for key in report_keys if key not in report]
    if missing:
        raise ValueError(f"report missing required keys: {', '.join(missing)}")
    if (
        not isinstance(report.get("schema_version"), int)
        or isinstance(report["schema_version"], bool)
        or report["schema_version"] != SCHEMA_VERSION
    ):
        raise ValueError(f"schema_version must be {SCHEMA_VERSION}")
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
    if report.get("result") not in REPORT_RESULTS:
        raise ValueError("result is not a known fleet report result")
    validate_host(report.get("host"), "report")
    if not isinstance(report.get("selected"), list):
        raise ValueError("selected must be a list")
    if any(not isinstance(member, str) or not member for member in report["selected"]):
        raise ValueError("selected entries must be non-empty strings")
    counts = report.get("counts")
    if not isinstance(counts, dict):
        raise ValueError("counts must be an object")
    count_keys = ("selected", "started", *VERDICT_COUNT_KEYS, "unfinished")
    for key in count_keys:
        value = counts.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError(f"counts.{key} must be a non-negative integer")
    members = report.get("members")
    if not isinstance(members, list):
        raise ValueError("members must be a list")
    for index, member in enumerate(members, 1):
        where = f"members[{index}]"
        if not isinstance(member, dict):
            raise ValueError(f"{where} must be an object")
        member_keys = (
            "sequence", "id", "kind", "verdict", "rc", "started_at",
            "ended_at", "wall_seconds", "boots", "vgate_only", "revision",
            "dirty", "host",
        )
        missing = [key for key in member_keys if key not in member]
        if missing:
            raise ValueError(f"{where} missing required keys: {', '.join(missing)}")
        if not isinstance(member.get("sequence"), int) or isinstance(member["sequence"], bool) or member["sequence"] < 1:
            raise ValueError(f"{where}.sequence must be a positive integer")
        if not isinstance(member.get("id"), str) or not member["id"]:
            raise ValueError(f"{where}.id must be a non-empty string")
        if member.get("kind") not in MEMBER_KINDS:
            raise ValueError(f"{where}.kind must be spec or script")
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
            if member["verdict"] is not None or member["ended_at"] is not None or member["wall_seconds"] is not None:
                raise ValueError(f"{where} is unfinished but carries finished fields")
        elif member["verdict"] is None or member["ended_at"] is None or member["wall_seconds"] is None:
            raise ValueError(f"{where} is finished but missing finished fields")
        else:
            if report.get("migrated_from_schema_version") == LEGACY_SCHEMA_VERSION and member["rc"] != 0:
                expected = "fail"
            else:
                expected = verdict_for_rc(member["rc"], member["vgate_only"])
            if member["verdict"] != expected:
                raise ValueError(f"{where} has rc {member['rc']} but verdict is not {expected}")
    expected = count_members(report["selected"], members)
    if counts != expected:
        raise ValueError("counts do not match the member rows")


def migrate_legacy_report(report):
    """Normalize a schema-v1 report in memory; v1 used rc-derived pass/fail."""
    report_keys = (
        "schema_version", "started_at", "ended_at", "complete", "result",
        "selected", "revision", "dirty", "host", "boots", "vgate_only",
        "counts", "members",
    )
    missing = [key for key in report_keys if key not in report]
    if missing:
        raise ValueError(f"report missing required keys: {', '.join(missing)}")
    if not isinstance(report.get("members"), list):
        raise ValueError("members must be a list")
    migrated = copy.deepcopy(report)
    for index, member in enumerate(migrated["members"], 1):
        where = f"members[{index}]"
        if not isinstance(member, dict):
            raise ValueError(f"{where} must be an object")
        if "result" not in member:
            raise ValueError(f"{where} missing required keys: result")
        legacy_result = member.pop("result")
        if legacy_result not in {"running", "pass", "fail", "partial"}:
            raise ValueError(f"{where}.result is not known")
        rc = member.get("rc")
        if rc is None and legacy_result != "running":
            raise ValueError(f"{where} is unfinished but result is not running")
        if rc == 0:
            expected = "partial" if member.get("vgate_only") is not None else "pass"
            if legacy_result != expected:
                raise ValueError(f"{where} has rc 0 but result is not {expected}")
        if rc not in (None, 0) and legacy_result != "fail":
            raise ValueError(f"{where} has a nonzero rc but is not fail")
        if rc is None:
            member["verdict"] = None
        elif rc == 0:
            member["verdict"] = "partial" if member.get("vgate_only") is not None else "pass"
        else:
            member["verdict"] = "fail"
    migrated["schema_version"] = SCHEMA_VERSION
    migrated["migrated_from_schema_version"] = LEGACY_SCHEMA_VERSION
    refresh_counts(migrated)
    return migrated


def coerce_report(report):
    if not isinstance(report, dict):
        raise ValueError("report must be an object")
    version = report.get("schema_version")
    if version == SCHEMA_VERSION:
        return report
    if version == LEGACY_SCHEMA_VERSION:
        return migrate_legacy_report(report)
    raise ValueError(f"schema_version must be {SCHEMA_VERSION} (or {LEGACY_SCHEMA_VERSION} for a legacy report)")


def normalize_report(report):
    report = coerce_report(report)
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
    member["verdict"] = verdict_for_rc(rc, member["vgate_only"])
    member["ended_at"] = utc_now()
    member["wall_seconds"] = wall
    save(report, directory)
    return rc


def finish(directory):
    report = load(directory)
    report["ended_at"] = utc_now()
    report["complete"] = True
    refresh_counts(report)
    counts = report["counts"]
    passing = (
        counts["fail"] == 0
        and counts["blocked-prereq"] == 0
        and counts["runner-error"] == 0
        and counts["unfinished"] == 0
    )
    result = "pass" if passing else "fail"
    if report["vgate_only"] is not None:
        result = f"partial-{result}"
    report["result"] = result
    save(report, directory)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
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
    report = load(args.directory)
    if args.action == "summary":
        print(markdown_summary(report), end="")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ValueError as error:
        print(f"fleet-report: {error}", file=sys.stderr)
        sys.exit(1)
