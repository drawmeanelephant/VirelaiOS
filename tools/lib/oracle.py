"""Pinned host-oracle resolution for class-B gate setup hooks.

A host oracle is a sibling checkout the gate builds against but never owns:
flint-server, flint-client, or doom-engine. The pin table is
tools/lib/oracles.tsv. This module deliberately has no clone or fetch path:
a gate is evidence only when the host operator prepared the exact pinned,
clean checkout beforehand. Missing, drifted, or dirty input is a blocked
prerequisite with the recovery command printed for the operator to run
outside the gate.

The checkout is evidence of provenance, never build input. After validating
that the oracle path is the checkout's real worktree top level, that HEAD is
the pin, and that no index flag can hide tracked dirt, the resolver exports
`git archive <pin>` into a fresh per-resolution directory and builds there.
Gate runs place that directory under their private RUN_DIR; direct callers
get a TemporaryDirectory whose lifetime is owned by the returned object.
Ignored or stale build products in the source checkout therefore cannot
enter the artifact, and concurrent resolutions never share a build tree.
"""

import csv
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile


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
    def __init__(self, pin, root, revision, source_root, scratch=None):
        self.pin = pin
        self.root = root
        self.revision = revision
        self.source_root = source_root
        self.artifact = root / pin.artifact
        self._scratch = scratch

    def close(self):
        scratch = self._scratch
        self._scratch = None
        if scratch is not None:
            scratch.cleanup()

    def __del__(self):
        self.close()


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


def _require_worktree_top(pin, root):
    top = _git(root, "rev-parse", "--show-toplevel")
    if top.returncode != 0 or not top.stdout.strip():
        raise OracleBlocked(_format_blocked(
            pin, root,
            "git rev-parse --show-toplevel failed: %s" % top.stderr.strip(),
            ["git -C %s rev-parse --show-toplevel" % _quote(root)],
        ))
    actual = Path(top.stdout.strip()).resolve()
    if actual != root:
        raise _missing_or_not_git(
            pin, root,
            "not the worktree top-level (git top-level is %s)" % actual,
        )


def _reject_index_flags(pin, root):
    listed = _git(root, "ls-files", "-v")
    if listed.returncode != 0:
        raise OracleBlocked(_format_blocked(
            pin, root,
            "git ls-files -v failed: %s" % listed.stderr.strip(),
            ["git -C %s ls-files -v" % _quote(root)],
        ))
    flagged = []
    for line in listed.stdout.splitlines():
        if len(line) < 3:
            continue
        tag = line[0]
        if tag == "S" or tag.islower():
            flagged.append(line)
    if not flagged:
        return
    sample = "\n".join("  " + line for line in flagged[:8])
    if len(flagged) > 8:
        sample += "\n  … %d more" % (len(flagged) - 8)
    raise OracleBlocked(_format_blocked(
        pin, root,
        "checkout uses assume-unchanged/skip-worktree index flags "
        "(%d path%s); clean state cannot be verified\n%s"
        % (len(flagged), "" if len(flagged) == 1 else "s", sample),
        [
            "# preserve local work and clear the marked index bits outside the gate, then:",
            "git -C %s ls-files -v" % _quote(root),
            "git -C %s status --porcelain --untracked-files=all" % _quote(root),
        ],
    ))


def _fresh_build_root(pin, environ):
    run_dir = environ.get("RUN_DIR")
    if run_dir:
        base = Path(run_dir).expanduser().resolve() / "oracle-builds"
        base.mkdir(parents=True, exist_ok=True)
        return Path(tempfile.mkdtemp(prefix=pin.name + "-", dir=base)), None
    scratch = tempfile.TemporaryDirectory(
        prefix="virelai-oracle-%s-" % pin.name,
        ignore_cleanup_errors=True,
    )
    return Path(scratch.name).resolve(), scratch


def _export_pinned_tree(pin, root, build_root):
    archive = subprocess.run(
        ["git", "-C", str(root), "archive", pin.revision],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if archive.returncode != 0:
        detail = archive.stderr.decode(encoding="utf-8", errors="replace").strip()
        raise OracleBlocked(_format_blocked(
            pin, root,
            "git archive of the pinned revision failed: %s" % detail,
            [
                "git -C %s fetch origin" % _quote(root),
                "git -C %s rev-parse --verify %s" % (_quote(root), pin.revision),
            ],
        ))
    extracted = subprocess.run(
        ["tar", "-x", "-C", str(build_root)],
        input=archive.stdout,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if extracted.returncode != 0:
        detail = extracted.stderr.decode(encoding="utf-8", errors="replace").strip()
        raise OracleBlocked(_format_blocked(
            pin, root,
            "export of the pinned revision failed: tar exited %d: %s"
            % (extracted.returncode, detail),
            ["git -C %s archive %s" % (_quote(root), pin.revision)],
        ))


def _build_exported_oracle(pin, root, revision, build_root, scratch):
    command = " ".join(pin.build)
    try:
        built = subprocess.run(pin.build, cwd=build_root)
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

    artifact = build_root / pin.artifact
    if not artifact.is_file():
        raise OracleBlocked(_format_blocked(
            pin, root,
            "artifact missing after build: %s" % artifact,
            ["cd %s && %s" % (_quote(root), command)],
        ))
    return ResolvedOracle(pin, build_root, revision, root, scratch)


def resolve(name, repo_root=None, environ=None, pins_path=None):
    """Resolve, verify, build, and return the pinned oracle named `name`.

    Resolution order is the oracle's env var, then ../<name> relative to the
    repository root. The returned `root` is the fresh exported build tree;
    `source_root` is the operator's verified checkout. OracleBlocked carries
    the operator-visible remedy; it is the caller's choice to turn that into
    the setup hook's blocked-prereq rc.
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
    _require_worktree_top(pin, root)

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
    _reject_index_flags(pin, root)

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

    build_root, scratch = _fresh_build_root(pin, environ)
    try:
        _export_pinned_tree(pin, root, build_root)
        return _build_exported_oracle(pin, root, revision, build_root, scratch)
    except Exception:
        if scratch is not None:
            scratch.cleanup()
        raise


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
