"""Pinned host-oracle resolution for class-B gate setup hooks.

A host oracle is a sibling checkout the gate builds against but never owns:
flint-server, flint-client, or doom-engine. The pin table is
tools/lib/oracles.tsv. This module deliberately has no clone or fetch path:
a gate is evidence only when the host operator prepared the exact pinned,
clean checkout beforehand. Missing, drifted, or dirty input is a blocked
prerequisite with the recovery command printed for the operator to run
outside the gate.
"""

import csv
import os
from pathlib import Path
import shlex
import subprocess
import sys


BLOCKED_RC = 3
REQUIRED_COLUMNS = (
    "name",
    "env_var",
    "url",
    "revision",
    "license",
    "build",
    "artifact",
    "consuming_specs",
)


class OracleBlocked(Exception):
    """The host prerequisite is absent or not the pinned clean oracle."""


class OracleTableError(ValueError):
    """tools/lib/oracles.tsv is malformed."""


class OraclePin:
    def __init__(self, row):
        self.name = row["name"]
        self.env_var = row["env_var"]
        self.url = row["url"]
        self.revision = row["revision"]
        self.license = row["license"]
        self.build = tuple(shlex.split(row["build"]))
        self.artifact = row["artifact"]
        self.consuming_specs = tuple(
            spec.strip()
            for spec in row["consuming_specs"].split(",")
            if spec.strip()
        )


class ResolvedOracle:
    def __init__(self, pin, root, revision):
        self.pin = pin
        self.root = root
        self.revision = revision
        self.artifact = root / pin.artifact


def default_table_path():
    return Path(__file__).resolve().with_name("oracles.tsv")


def default_repo_root():
    return Path(__file__).resolve().parents[2]


def load_pins(path=None):
    """Read the pin table. Comment lines start with '#'; the first
    non-comment line is the header, as in the other tools/gate TSVs."""
    path = Path(path) if path is not None else default_table_path()
    rows = []
    try:
        with path.open(newline="", encoding="utf-8") as handle:
            for row in csv.reader(handle, delimiter="\t"):
                if not row or row[0].startswith("#"):
                    continue
                rows.append(row)
    except OSError as exc:
        raise OracleTableError("cannot read oracle pin table %s: %s" % (path, exc))
    if not rows:
        raise OracleTableError("oracle pin table %s has no header" % path)
    header = rows[0]
    missing = [column for column in REQUIRED_COLUMNS if column not in header]
    if missing:
        raise OracleTableError(
            "oracle pin table %s missing columns: %s" % (path, ",".join(missing)))
    pins = {}
    for number, row in enumerate(rows[1:], start=2):
        if len(row) != len(header):
            raise OracleTableError(
                "oracle pin table %s line %d has %d fields, want %d"
                % (path, number, len(row), len(header)))
        pin = OraclePin(dict(zip(header, row)))
        if pin.name in pins:
            raise OracleTableError("oracle pin table %s duplicates %s" % (path, pin.name))
        if len(pin.revision) != 40 or any(c not in "0123456789abcdef" for c in pin.revision):
            raise OracleTableError(
                "oracle pin table %s line %d revision is not a full lowercase git sha"
                % (path, number))
        if not pin.build:
            raise OracleTableError(
                "oracle pin table %s line %d has an empty build command" % (path, number))
        pins[pin.name] = pin
    return pins


def _quote(value):
    return shlex.quote(str(value))


def _clone_remedy(pin, root):
    return [
        "git clone %s %s" % (_quote(pin.url), _quote(root)),
        "git -C %s checkout %s" % (_quote(root), pin.revision),
    ]


def _format_blocked(pin, root, problem, remedy_lines):
    lines = [
        "%s oracle blocked-prereq at %s: %s" % (pin.name, root, problem),
        "a gate never clones or fetches; prepare the pinned oracle outside the gate:",
    ]
    lines.extend("  " + line for line in remedy_lines)
    return "\n".join(lines)


def _git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def _missing_or_not_git(pin, root, detail):
    remedy = _clone_remedy(pin, root)
    if root.exists():
        remedy.insert(
            0,
            "# move the non-oracle path aside first, or point %s at a clean checkout"
            % pin.env_var,
        )
    return OracleBlocked(_format_blocked(pin, root, detail, remedy))


def resolve(name, repo_root=None, environ=None, pins_path=None):
    """Resolve, verify, build, and return the pinned oracle named `name`.

    Resolution order is the oracle's env var, then ../<name> relative to the
    repository root. OracleBlocked carries the operator-visible remedy; it is
    the caller's choice to turn that into the setup hook's blocked-prereq rc.
    """
    repo_root = Path(repo_root).resolve() if repo_root is not None else default_repo_root()
    environ = os.environ if environ is None else environ
    pins = load_pins(pins_path)
    try:
        pin = pins[name]
    except KeyError:
        raise OracleTableError("oracle pin table names no oracle %r" % name)

    override = environ.get(pin.env_var)
    root = Path(override).expanduser() if override else repo_root.parent / pin.name
    root = root.resolve()

    if not root.is_dir():
        raise _missing_or_not_git(pin, root, "checkout missing")

    inside = _git(root, "rev-parse", "--is-inside-work-tree")
    if inside.returncode != 0 or inside.stdout.strip() != "true":
        detail = "not a git checkout"
        if inside.stderr.strip():
            detail += " (%s)" % inside.stderr.strip().splitlines()[0]
        raise _missing_or_not_git(pin, root, detail)

    head = _git(root, "rev-parse", "HEAD")
    if head.returncode != 0:
        raise OracleBlocked(_format_blocked(
            pin, root,
            "git rev-parse HEAD failed: %s" % head.stderr.strip(),
            ["git -C %s status" % _quote(root)],
        ))
    revision = head.stdout.strip()
    if revision != pin.revision:
        raise OracleBlocked(_format_blocked(
            pin, root,
            "revision drift: HEAD=%s pinned=%s" % (revision, pin.revision),
            [
                "git -C %s fetch origin" % _quote(root),
                "git -C %s checkout %s" % (_quote(root), pin.revision),
            ],
        ))

    status = _git(root, "status", "--porcelain", "--untracked-files=all")
    if status.returncode != 0:
        raise OracleBlocked(_format_blocked(
            pin, root,
            "git status failed: %s" % status.stderr.strip(),
            ["git -C %s status --porcelain --untracked-files=all" % _quote(root)],
        ))
    dirty = status.stdout.splitlines()
    if dirty:
        sample = "\n".join("  " + line for line in dirty[:8])
        if len(dirty) > 8:
            sample += "\n  … %d more" % (len(dirty) - 8)
        raise OracleBlocked(_format_blocked(
            pin, root,
            "checkout is dirty (%d path%s); the pinned oracle must be clean\n%s"
            % (len(dirty), "" if len(dirty) == 1 else "s", sample),
            [
                "# preserve or discard those changes outside the gate, then:",
                "git -C %s checkout %s" % (_quote(root), pin.revision),
                "git -C %s status --porcelain --untracked-files=all" % _quote(root),
            ],
        ))

    command = " ".join(pin.build)
    try:
        built = subprocess.run(pin.build, cwd=root)
    except OSError as exc:
        raise OracleBlocked(_format_blocked(
            pin, root,
            "build could not start: %s: %s" % (command, exc),
            ["cd %s && %s" % (_quote(root), command)],
        ))
    if built.returncode != 0:
        raise OracleBlocked(_format_blocked(
            pin, root,
            "build failed rc=%d: %s" % (built.returncode, command),
            ["cd %s && %s" % (_quote(root), command)],
        ))

    resolved = ResolvedOracle(pin, root, revision)
    if not resolved.artifact.is_file():
        raise OracleBlocked(_format_blocked(
            pin, root,
            "artifact missing after build: %s" % resolved.artifact,
            ["cd %s && %s" % (_quote(root), command)],
        ))
    return resolved


def blocked_rc(environ=None):
    environ = os.environ if environ is None else environ
    try:
        return int(environ.get("VGATE_RC_BLOCKED_PREREQ", BLOCKED_RC))
    except (TypeError, ValueError):
        return BLOCKED_RC


def resolve_or_exit(name, repo_root=None, environ=None, pins_path=None):
    """Setup-hook boundary: resolve or print the remedy and exit blocked."""
    try:
        return resolve(name, repo_root=repo_root, environ=environ, pins_path=pins_path)
    except OracleBlocked as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(blocked_rc(environ)) from None
