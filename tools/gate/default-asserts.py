#!/usr/bin/env python3
"""Migrate and verify harness-owned default crash-absence assertions.

The capture step expands each executable spec with stubbed vgate_* DSL functions;
it boots nothing and runs none of the spec's payload Python. The two TRUST
branches in live-pointer-cg are captured separately because that spec's shell
surface is host-dependent.
"""

import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
import hashlib
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[2]
SPEC_DIR = ROOT / "tools/gate/specs"
DEFAULT_NEEDLES = ("[EXC] parking:", "exited status=139")
BODY_MARK = "\x01"

_spec_lint_spec = importlib.util.spec_from_file_location(
    "vgate_spec_lint", ROOT / "tools/gate/spec-lint.py")
spec_lint = importlib.util.module_from_spec(_spec_lint_spec)
_spec_lint_spec.loader.exec_module(spec_lint)


@dataclass(frozen=True)
class Call:
    function: str
    line: int
    args: tuple


class CaptureError(Exception):
    pass


CAPTURE_HARNESS = r'''set -euo pipefail
exec 3>"$VGATE_CAPTURE_OUT"
_vg_consume() {
    local _line
    while IFS= read -r _line; do :; done
}
_vg_record() {
    local fn="$1" line="${BASH_LINENO[1]}"; shift
    printf 'CALL\0%s\0%d\0%d\0' "$fn" "$line" "$#" >&3
    local a
    for a in "$@"; do printf '%s\0' "$a" >&3; done
}
vgate_name() { _vg_record vgate_name "$@"; }
vgate_share() { _vg_record vgate_share "$@"; }
vgate_fmt() { _vg_record vgate_fmt "$@"; }
vgate_runner_flags() { _vg_record vgate_runner_flags "$@"; }
vgate_repeat() { _vg_record vgate_repeat "$@"; }
vgate_note() { _vg_record vgate_note "$@"; }
vgate_file() { _vg_record vgate_file "$@"; _vg_consume; }
vgate_setup_python() { _vg_record vgate_setup_python "$@"; _vg_consume; }
vgate_setup_python_archive() { _vg_record vgate_setup_python_archive "$@"; }
vgate_lease() { _vg_record vgate_lease "$@"; }
vgate_checkpoint() { _vg_record vgate_checkpoint "$@"; }
vgate_run() { _vg_record vgate_run "$@"; }
vgate_allow_rc() { _vg_record vgate_allow_rc "$@"; }
vgate_assert() {
    local body=""
    case "${2:-}" in
        snapshot|python)
            body="$(cat; echo x)"; body="${body%x}" ;;
    esac
    case "${2:-}" in
        snapshot|python) _vg_record vgate_assert "$@" $'\x01' "$body" ;;
        *) _vg_record vgate_assert "$@" ;;
    esac
}
vgate_client() { _vg_record vgate_client "$@"; }
source "$VGATE_CAPTURE_SPEC"
'''


def parse_capture(data):
    parts = data.split(b"\0")
    if parts and parts[-1] == b"":
        parts.pop()
    calls = []
    i = 0
    while i < len(parts):
        if i + 3 >= len(parts) or parts[i] != b"CALL":
            raise CaptureError("malformed capture stream at token %d" % i)
        function = parts[i + 1].decode("utf-8", "surrogateescape")
        line = int(parts[i + 2])
        argc = int(parts[i + 3])
        start = i + 4
        end = start + argc
        if end > len(parts):
            raise CaptureError("truncated capture stream at token %d" % i)
        args = tuple(item.decode("utf-8", "surrogateescape") for item in parts[start:end])
        calls.append(Call(function, line, args))
        i = end
    return calls


def capture_spec_bytes(spec_bytes, trust=1):
    """Expand one spec's vgate_* invocation stream without booting anything."""
    bash = shutil.which("bash")
    if not bash:
        raise CaptureError("bash not found on PATH")
    with tempfile.TemporaryDirectory(prefix="vgate-default-asserts-") as tempdir:
        temp = Path(tempdir)
        capture_spec = temp / "spec.spec"
        # live-pointer-cg uses this fixed /tmp path as a scratch probe. Capture
        # redirects only that scratch path so parallel captures cannot race and
        # the verifier never writes outside its own temporary directory.
        probe = temp / "trust-probe.swift"
        spec_bytes = spec_bytes.replace(
            b"/tmp/virelaios-trust-probe.swift", str(probe).encode("utf-8"))
        capture_spec.write_bytes(spec_bytes)
        output = temp / "capture.bin"
        harness = temp / "capture.sh"
        harness.write_text(CAPTURE_HARNESS, encoding="utf-8")
        stub_bin = temp / "bin"
        stub_bin.mkdir()
        swift = stub_bin / "swift"
        swift.write_text(
            "#!/usr/bin/env bash\nprintf '%s\\n' \"${VGATE_CAPTURE_TRUST:-1}\"\n",
            encoding="utf-8")
        swift.chmod(0o755)
        env = {
            "PATH": str(stub_bin) + os.pathsep + os.environ.get("PATH", ""),
            "TMPDIR": tempfile.gettempdir(),
            "VGATE_CAPTURE_TRUST": str(trust),
            "VGATE_CAPTURE_OUT": str(output),
            "VGATE_CAPTURE_SPEC": str(capture_spec),
        }
        result = subprocess.run(
            [bash, str(harness)], env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
        if result.returncode != 0:
            raise CaptureError(
                "spec expansion exited %d: %s%s" % (
                    result.returncode,
                    result.stdout.decode("utf-8", "replace")[-400:],
                    result.stderr.decode("utf-8", "replace")[-800:]))
        return parse_capture(output.read_bytes())


def capture_variants(spec_bytes):
    if b"virelaios-trust-probe" in spec_bytes:
        return {
            "trust=0": capture_spec_bytes(spec_bytes, trust=0),
            "trust=1": capture_spec_bytes(spec_bytes, trust=1),
        }
    return {"default": capture_spec_bytes(spec_bytes, trust=1)}


def exact_default_line(line, spec_name, line_no):
    """Return the default needle when LINE is exactly one simple assert."""
    if line.rstrip().endswith("\\"):
        return None
    try:
        tokens = spec_lint.shell_tokenize(line, line_no, spec_name)
    except spec_lint.ScanError:
        return None
    if any(token.operator for token in tokens):
        return None
    words = [token.text for token in tokens]
    if len(words) != 4:
        return None
    if words[0] != "vgate_assert" or words[2] != "serial-absent":
        return None
    if words[3] in DEFAULT_NEEDLES:
        return words[3]
    return None


def run_defaults_enabled(args):
    try:
        separator = args.index("--")
        options = args[1:separator]
    except ValueError:
        options = args[1:]
    return "--no-default-asserts" not in options


def pasted_default_assert_rows(text, spec_name="spec.spec"):
    """Exact one-line pasted copies of a harness-owned default assertion."""
    rows = []
    for line_no, line in enumerate(text.splitlines(), 1):
        needle = exact_default_line(line, spec_name, line_no)
        if needle is None:
            continue
        try:
            tokens = spec_lint.shell_tokenize(line, line_no, spec_name)
        except spec_lint.ScanError:
            continue
        words = [token.text for token in tokens if not token.operator]
        rows.append((line_no, words[1], needle))
    return rows


def duplicate_assert_keys(captures):
    """(source line, needle) pairs backed by default-enabled runs in every variant."""
    duplicate = {}
    for calls in captures.values():
        enabled_tags = {
            call.args[0]
            for call in calls
            if call.function == "vgate_run" and call.args and run_defaults_enabled(call.args)
        }
        for call in calls:
            if call.function != "vgate_assert" or len(call.args) < 3:
                continue
            tag, kind, needle = call.args[:3]
            if kind != "serial-absent" or needle not in DEFAULT_NEEDLES:
                continue
            key = (call.line, needle)
            is_duplicate = tag in enabled_tags
            duplicate[key] = duplicate.get(key, is_duplicate) and is_duplicate
    return {key for key, is_duplicate in duplicate.items() if is_duplicate}


def migration_rows(path):
    spec_bytes = path.read_bytes()
    captures = capture_variants(spec_bytes)
    keys = duplicate_assert_keys(captures)
    lines = spec_bytes.decode("utf-8", "surrogateescape").splitlines(keepends=True)
    delete_lines = []
    skipped = []
    for index, line in enumerate(lines, 1):
        needle = exact_default_line(line.rstrip("\r\n"), path.name, index)
        if needle is None:
            continue
        if (index, needle) in keys:
            delete_lines.append(index)
        else:
            skipped.append((index, needle))
    return path, lines, delete_lines, skipped


def migrate_specs(spec_paths, check=False):
    deleted = 0
    skipped = []
    changed = []
    for path in sorted(spec_paths):
        path, lines, delete_lines, spec_skipped = migration_rows(path)
        skipped.extend((path.name,) + row for row in spec_skipped)
        if not delete_lines:
            continue
        changed.append((path.name, len(delete_lines)))
        deleted += len(delete_lines)
        if not check:
            delete_set = set(delete_lines)
            remaining = [line for index, line in enumerate(lines, 1) if index not in delete_set]
            path.write_text("".join(remaining), encoding="utf-8", errors="surrogateescape")
    return changed, deleted, skipped


def split_assert_args(args):
    """Return (tag, kind, operands, body-hash) for a captured vgate_assert."""
    tag = args[0] if len(args) > 0 else ""
    kind = args[1] if len(args) > 1 else ""
    operands = tuple(args[2:])
    body_hash = ""
    if len(operands) >= 2 and operands[-2] == BODY_MARK:
        body = operands[-1]
        operands = operands[:-2]
        body_hash = hashlib.sha256(body.encode("utf-8", "surrogateescape")).hexdigest()
    return tag, kind, operands, body_hash


def effective_model(calls, emit_defaults):
    """Canonical effective assert model for one expanded spec.

    Non-default assertions keep their exact per-tag order. The two default
    serial-absent predicates are order-independent and idempotent, so they are
    represented as the set of needles in force for the tag; duplicate pasted
    copies and their single harness-owned replacement are the same predicate.
    """
    run_order = []
    enabled = {}
    for call in calls:
        if call.function != "vgate_run" or not call.args:
            continue
        tag = call.args[0]
        if tag not in enabled:
            run_order.append(tag)
        enabled[tag] = run_defaults_enabled(call.args)
    nondefault = {tag: [] for tag in run_order}
    defaults = {tag: set() for tag in run_order}
    for call in calls:
        if call.function != "vgate_assert" or len(call.args) < 2:
            continue
        tag, kind, operands, body_hash = split_assert_args(call.args)
        if tag not in nondefault:
            continue
        if kind == "serial-absent" and len(operands) == 1 and operands[0] in DEFAULT_NEEDLES:
            defaults[tag].add(operands[0])
        else:
            nondefault[tag].append((kind, operands, body_hash))
    if emit_defaults:
        for tag in run_order:
            if enabled[tag]:
                defaults[tag].update(DEFAULT_NEEDLES)
    return {
        "runs": tuple(run_order),
        "enabled": enabled,
        "nondefault": nondefault,
        "defaults": defaults,
    }


def git_head_spec_bytes(relative):
    result = subprocess.run(
        ["git", "-C", str(ROOT), "show", "HEAD:" + relative],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode != 0:
        raise CaptureError(result.stderr.decode("utf-8", "replace"))
    return result.stdout


def compare_spec(path):
    relative = path.relative_to(ROOT).as_posix()
    old_bytes = git_head_spec_bytes(relative)
    new_bytes = path.read_bytes()
    old_captures = capture_variants(old_bytes)
    new_captures = capture_variants(new_bytes)
    errors = []
    strengthenings = []
    optouts = []
    variants = sorted(set(old_captures) | set(new_captures))
    for variant in variants:
        if variant not in old_captures or variant not in new_captures:
            errors.append((variant, "capture variant missing"))
            continue
        old = effective_model(old_captures[variant], emit_defaults=False)
        new = effective_model(new_captures[variant], emit_defaults=True)
        if old["runs"] != new["runs"]:
            errors.append((variant, "run sequence changed: %r -> %r" % (old["runs"], new["runs"])))
            continue
        for tag in old["runs"]:
            if old["nondefault"][tag] != new["nondefault"][tag]:
                errors.append((variant, "%s non-default assert stream changed" % tag))
            old_defaults = old["defaults"][tag]
            new_defaults = new["defaults"][tag]
            lost = sorted(old_defaults - new_defaults)
            gained = sorted(new_defaults - old_defaults)
            if lost:
                errors.append((variant, "%s lost default predicate(s): %s" % (tag, ", ".join(lost))))
            for needle in gained:
                strengthenings.append((variant, tag, needle))
            if not new["enabled"][tag]:
                optouts.append((variant, tag))
    return path.name, errors, strengthenings, optouts, new_captures


def positive_evidence(calls, tag):
    needles = (
        "exited status=139", "status=139", "code=139", "CRASH.ELF",
        "GUARD.BIN", "GSFAULT", "[EXC",
    )
    evidence = []
    for call in calls:
        if call.function == "vgate_run" and call.args and call.args[0] == tag:
            text = " ".join(call.args[1:])
            for needle in needles:
                if needle in text:
                    evidence.append("run flags contain " + repr(needle))
        if call.function != "vgate_assert" or len(call.args) < 3:
            continue
        atag, kind, operands, _ = split_assert_args(call.args)
        if atag != tag or kind not in ("serial-contains", "serial-count", "serial-exact"):
            continue
        text = " ".join(operands)
        for needle in needles:
            if needle in text:
                evidence.append(kind + " contains " + repr(needle))
    return sorted(set(evidence))


def evidence_relevant_to_needle(needle, evidence):
    """Whether crash-positive evidence bears on a strengthened default needle."""
    if needle == "exited status=139":
        return any(marker in evidence for marker in (
            "exited status=139", "status=139", "code=139",
            "CRASH.ELF", "GUARD.BIN", "GSFAULT"))
    if needle == "[EXC] parking:":
        return "[EXC" in evidence
    return True


def verify_specs(spec_paths, report_path=None):
    with ProcessPoolExecutor(max_workers=min(8, os.cpu_count() or 1)) as executor:
        results = list(executor.map(compare_spec, sorted(spec_paths)))
    errors = []
    strengthenings = []
    optouts = []
    suspicious = []
    total_runs = 0
    for spec_name, spec_errors, spec_strengthenings, spec_optouts, captures in results:
        errors.extend((spec_name,) + row for row in spec_errors)
        strengthenings.extend((spec_name,) + row for row in spec_strengthenings)
        for variant, tag in sorted(set(spec_optouts)):
            optouts.append((spec_name, variant, tag))
        capture_counts = {}
        for variant, calls in captures.items():
            tags = []
            for call in calls:
                if call.function == "vgate_run" and call.args and call.args[0] not in tags:
                    tags.append(call.args[0])
            capture_counts[variant] = len(tags)
        total_runs += max(capture_counts.values(), default=0)
        for variant, tag, needle in spec_strengthenings:
            evidence = [
                item for item in positive_evidence(captures[variant], tag)
                if evidence_relevant_to_needle(needle, item)
            ]
            if evidence:
                suspicious.append((spec_name, variant, tag, needle, tuple(evidence)))
    unique_strengthenings = sorted(set(strengthenings))
    unique_optouts = sorted(set(optouts))
    unique_suspicious = sorted(set(suspicious))
    ok = not errors
    lines = [
        "default-asserts verification",
        "specs: %d" % len(results),
        "runs: %d" % total_runs,
        "strengthened run-needle pairs: %d" % len(unique_strengthenings),
        "strengthened runs: %d" % len({(spec, variant, tag) for spec, variant, tag, _ in unique_strengthenings}),
        "opted-out runs: %d" % len(unique_optouts),
        "suspicious strengthened rows: %d" % len(unique_suspicious),
        "stream errors: %d" % len(errors),
        "canonicalization: non-default assert order is exact; default serial-absent predicates are order-independent/idempotent sets",
        "",
        "opt-outs:",
    ]
    lines.extend("  %s [%s] %s" % row for row in unique_optouts)
    lines.append("")
    lines.append("suspicious strengthening rows:")
    for spec, variant, tag, needle, evidence in unique_suspicious:
        lines.append("  %s [%s] %s gained %r — %s" % (spec, variant, tag, needle, "; ".join(evidence)))
    lines.append("")
    lines.append("strengthenings:")
    for spec, variant, tag, needle in unique_strengthenings:
        lines.append("  %s [%s] %s gained %r" % (spec, variant, tag, needle))
    lines.append("")
    lines.append("errors:")
    lines.extend("  %s [%s] %s" % row for row in errors)
    report = "\n".join(lines) + "\n"
    if report_path:
        Path(report_path).write_text(report, encoding="utf-8")
    print("\n".join(lines[:8]))
    if report_path:
        print("report: %s" % report_path)
    return ok, unique_strengthenings, unique_optouts, unique_suspicious, errors


def build_arg_parser():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--spec-dir", default=str(SPEC_DIR))
    subparsers = parser.add_subparsers(dest="command", required=True)
    migrate = subparsers.add_parser("migrate", help="delete exact duplicate pasted assertions")
    migrate.add_argument("--check", action="store_true")
    verify = subparsers.add_parser("verify", help="compare HEAD and working-tree effective assert streams")
    verify.add_argument("--report", help="write the full verification report here")
    return parser


def main(argv=None):
    args = build_arg_parser().parse_args(argv)
    spec_dir = Path(args.spec_dir)
    spec_paths = sorted(spec_dir.glob("*.spec"))
    if args.command == "migrate":
        changed, deleted, skipped = migration_rows_main(spec_paths, args.check)
        for name, count in changed:
            print("%s: deleted %d duplicate default assertion line(s)" % (name, count))
        print("deleted %d line(s) across %d spec(s); skipped %d exact-looking line(s)"
              % (deleted, len(changed), len(skipped)))
        for name, line, needle in skipped:
            print("skipped %s:%d %r (no default emission for that run)" % (name, line, needle))
        return 1 if args.check and deleted else 0
    if args.command == "verify":
        ok, _, _, _, _ = verify_specs(spec_paths, args.report)
        return 0 if ok else 1
    return 2


def migration_rows_main(spec_paths, check):
    return migrate_specs(spec_paths, check=check)


if __name__ == "__main__":
    sys.exit(main())
