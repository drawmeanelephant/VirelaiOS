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
the pin, and that no index flag can hide tracked dirt, the resolver extracts
the pinned commit into a fresh per-resolution directory and builds there.
Gate runs place that directory under their private RUN_DIR; direct callers
get a TemporaryDirectory whose lifetime is owned by the returned object.

Extraction and build are a provenance boundary. Subprocesses receive a fixed
allowlisted environment rather than a scrubbed copy of ambient state: the
tool search path is the host toolchain contract, Git behavior is set
explicitly, and command/configuration channels such as compiler variables,
Make includes/flags, Python import state, dynamic-loader injection, and
ambient caches do not cross the boundary. Builds receive fresh per-export
HOME/TMPDIR/Zig cache directories. The exporter does not use mutable worktree
metadata, replacement refs, gitattributes, git archive, or tar. It reads
objects through a temporary bare git directory whose only data input is the
verified object database, re-hashes every commit/tree/blob payload before
use, and writes the tree itself. Replaced or corrupt objects therefore cannot
silently alter the exported bytes, and ignored/stale products in the source
checkout cannot enter the artifact.
"""

import csv
import hashlib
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


class _OracleExportError(Exception):
    """The pinned object graph could not be read or extracted faithfully."""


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


def _is_normalized_relative_artifact(value):
    if not value or value.startswith("/") or value.endswith("/"):
        return False
    return all(
        part not in ("", ".", "..")
        for part in value.split("/")
    )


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
        if not _is_normalized_relative_artifact(pin.artifact):
            raise OracleTableError(
                "oracle pin table %s line %d artifact is not a normalized "
                "relative path confined to the exported tree: %r"
                % (path, number, pin.artifact))
        pins[pin.name] = pin
    return pins


CONTROLLED_TOOL_PATH = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"


def controlled_environment():
    """Return the fixed environment allowed across the oracle boundary.

    This is deliberately an allowlist, not a scrubbed copy of the caller's
    environment. Git configuration/object overrides, extraction variables,
    build-tool command variables, compiler flags, Python import/config state,
    Make configuration, and even the tool search path are all control inputs
    that could make pinned source bytes produce foreign artifact bytes. The
    only tool search path trusted here is the host toolchain contract's fixed
    system/Homebrew path list. Git behavior the resolver needs is explicit;
    caller environment is otherwise irrelevant at this boundary.
    """
    return {
        "PATH": CONTROLLED_TOOL_PATH,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_SYSTEM": os.devnull,
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_NO_REPLACE_OBJECTS": "1",
        "GIT_NO_LAZY_FETCH": "1",
        "GIT_TERMINAL_PROMPT": "0",
    }


def build_environment(build_root):
    """Return a fresh per-export build environment.

    The build sees no ambient command/configuration channels: no CC/PYTHON/ZIG
    overrides, no Make include/flags channels, no compiler include/library
    injections, no Python user-site import shadowing, and no ambient PATH.
    HOME, TMPDIR, and Zig's caches are private to the exported tree so cache
    or user state cannot become an unaccounted build input.
    """
    root = Path(build_root).resolve()
    state = root / ".oracle-build-env"
    home = state / "home"
    tmp = state / "tmp"
    zig_local = state / "zig-local-cache"
    zig_global = state / "zig-global-cache"
    for directory in (home, tmp, zig_local, zig_global):
        directory.mkdir(parents=True, exist_ok=True)
    env = controlled_environment()
    env.update({
        "HOME": str(home),
        "TMPDIR": str(tmp),
        "LC_ALL": "C",
        "TERM": "dumb",
        "PYTHONNOUSERSITE": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "ZIG_LOCAL_CACHE_DIR": str(zig_local),
        "ZIG_GLOBAL_CACHE_DIR": str(zig_global),
    })
    return env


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


def _git(root, env, *args):
    return subprocess.run(
        [
            "git",
            "--no-replace-objects",
            "-c", "core.fsmonitor=false",
            "-c", "core.untrackedCache=false",
            "-C", str(root),
            *args,
        ],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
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


def _require_worktree_top(pin, root, env):
    top = _git(root, env, "rev-parse", "--show-toplevel")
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


def _reject_index_flags(pin, root, env):
    listed = _git(root, env, "ls-files", "-v")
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


def _reject_replacement_refs(pin, root, env):
    listed = _git(
        root, env,
        "for-each-ref", "--format=%(refname)", "refs/replace/",
    )
    if listed.returncode != 0:
        raise OracleBlocked(_format_blocked(
            pin, root,
            "git replacement-ref scan failed: %s" % listed.stderr.strip(),
            ["git -C %s for-each-ref refs/replace/" % _quote(root)],
        ))
    refs = [line.strip() for line in listed.stdout.splitlines() if line.strip()]
    if not refs:
        return
    sample = "\n".join("  " + line for line in refs[:8])
    if len(refs) > 8:
        sample += "\n  … %d more" % (len(refs) - 8)
    raise OracleBlocked(_format_blocked(
        pin, root,
        "checkout uses replacement refs (%d ref%s); object substitution "
        "is forbidden at the oracle boundary\n%s"
        % (len(refs), "" if len(refs) == 1 else "s", sample),
        [
            "# audit why the replacement refs exist, then remove them outside the gate:",
            "git -C %s for-each-ref refs/replace/" % _quote(root),
        ],
    ))


def _is_executable_local_config(key):
    key = key.lower()
    if key.startswith("filter."):
        return True
    if key == "core.fsmonitor" or key == "diff.external":
        return True
    if key.startswith("diff.") and (
        key.endswith(".command") or key.endswith(".textconv")
    ):
        return True
    if key.startswith("merge.") and key.endswith(".driver"):
        return True
    return False


def _git_config_path(root, env, name):
    probe = _git(root, env, "rev-parse", "--git-path", name)
    if probe.returncode != 0 or not probe.stdout.strip():
        return None
    path = Path(probe.stdout.strip())
    if not path.is_absolute():
        path = root / path
    return path.resolve()


def _config_scope_keys(pin, root, env, scope):
    listed = _git(
        root, env,
        "config", scope, "--list", "--name-only", "--includes",
    )
    if listed.returncode != 0:
        raise OracleBlocked(_format_blocked(
            pin, root,
            "git %s-config scan failed: %s" % (scope[2:], listed.stderr.strip()),
            ["git -C %s config %s --list --includes" % (_quote(root), scope)],
        ))
    return [line.strip() for line in listed.stdout.splitlines() if line.strip()]


def _reject_executable_local_config(pin, root, env):
    probe = _git(
        root, env,
        "config", "--local", "--type=bool", "--get", "extensions.worktreeConfig",
    )
    use_worktree_config = (
        probe.returncode == 0 and probe.stdout.strip().lower() == "true"
    )
    lines = _config_scope_keys(pin, root, env, "--local")
    if use_worktree_config:
        worktree_config = _git_config_path(root, env, "config.worktree")
        if worktree_config is not None and worktree_config.exists():
            lines.extend(_config_scope_keys(pin, root, env, "--worktree"))
    keys = []
    seen = set()
    for key in lines:
        if key and key not in seen and _is_executable_local_config(key):
            seen.add(key)
            keys.append(key)
    if not keys:
        return
    sample = "\n".join("  " + key for key in keys[:8])
    if len(keys) > 8:
        sample += "\n  … %d more" % (len(keys) - 8)
    raise OracleBlocked(_format_blocked(
        pin, root,
        "checkout declares executable local git command configuration "
        "(%d key%s); refusing to run repository-controlled commands\n%s"
        % (len(keys), "" if len(keys) == 1 else "s", sample),
        [
            "# audit/remove those local/worktree config keys outside the gate:",
            "git -C %s config --local --list --includes" % _quote(root),
            "git -C %s config --worktree --list --includes" % _quote(root),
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


def _resolved_within(path, root):
    try:
        return path.resolve().is_relative_to(root.resolve())
    except (OSError, RuntimeError, ValueError):
        return False


def _resolved_display(path):
    try:
        return str(path.resolve())
    except (OSError, RuntimeError, ValueError) as exc:
        return "<unresolvable: %s>" % exc


def _artifact_escape_blocked(pin, root, artifact, detail, command):
    return OracleBlocked(_format_blocked(
        pin, root,
        "artifact escapes the exported build tree: %s (%s)" % (artifact, detail),
        ["cd %s && %s" % (_quote(root), command)],
    ))


def _validate_artifact_parent(pin, root, build_root, command):
    artifact = build_root / pin.artifact
    if not _resolved_within(artifact.parent, build_root):
        raise _artifact_escape_blocked(
            pin, root, artifact,
            "parent path resolves to %s" % _resolved_display(artifact.parent),
            command,
        )
    if (artifact.exists() or artifact.is_symlink()) and not _resolved_within(artifact, build_root):
        raise _artifact_escape_blocked(
            pin, root, artifact,
            "pre-build path resolves to %s" % _resolved_display(artifact),
            command,
        )


def _validate_built_artifact(pin, root, build_root, command):
    artifact = build_root / pin.artifact
    if (artifact.exists() or artifact.is_symlink()) and not _resolved_within(artifact, build_root):
        raise _artifact_escape_blocked(
            pin, root, artifact,
            "built path resolves to %s" % _resolved_display(artifact),
            command,
        )
    if not artifact.is_file():
        raise OracleBlocked(_format_blocked(
            pin, root,
            "artifact missing after build: %s" % artifact,
            ["cd %s && %s" % (_quote(root), command)],
        ))


class _ObjectReader:
    """Synchronous validated object reader over git cat-file --batch."""

    def __init__(self, env):
        try:
            self._process = subprocess.Popen(
                [
                    "git",
                    "--no-replace-objects",
                    "-c", "core.commitGraph=false",
                    "cat-file", "--batch",
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
            )
        except OSError as exc:
            raise _OracleExportError("git cat-file could not start: %s" % exc)

    def close(self):
        process = getattr(self, "_process", None)
        self._process = None
        if process is None:
            return
        try:
            if process.stdin is not None:
                process.stdin.close()
        except (BrokenPipeError, OSError):
            pass
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        for stream in (process.stdout, process.stderr):
            if stream is not None:
                stream.close()

    def __enter__(self):
        return self

    def __exit__(self, _exc_type, _exc, _tb):
        self.close()

    def read(self, object_id):
        process = self._process
        if process is None:
            raise _OracleExportError("object reader is closed")
        try:
            process.stdin.write((object_id + "\n").encode("ascii"))
            process.stdin.flush()
        except (BrokenPipeError, OSError, ValueError) as exc:
            raise _OracleExportError(
                "object access failed while requesting %s: %s" % (object_id, exc))

        header = process.stdout.readline()
        if not header:
            detail = ""
            if process.stderr is not None:
                detail = process.stderr.read().decode("utf-8", errors="replace").strip()
            raise _OracleExportError(
                "object access failed while reading %s: cat-file stopped%s"
                % (object_id, (": " + detail) if detail else ""))
        fields = header.rstrip(b"\n").split(b" ")
        if len(fields) == 2 and fields[1] == b"missing":
            raise _OracleExportError(
                "object integrity failure: pinned object %s is missing" % object_id)
        if len(fields) != 3:
            raise _OracleExportError(
                "object access failed for %s: malformed cat-file header %r"
                % (object_id, header.rstrip(b"\n")))
        try:
            object_type = fields[1].decode("ascii")
            size = int(fields[2])
        except (UnicodeDecodeError, ValueError):
            raise _OracleExportError(
                "object access failed for %s: malformed cat-file header %r"
                % (object_id, header.rstrip(b"\n")))
        if size < 0:
            raise _OracleExportError(
                "object access failed for %s: negative object size" % object_id)
        payload = process.stdout.read(size)
        if len(payload) != size:
            raise _OracleExportError(
                "object access failed for %s: short object payload" % object_id)
        terminator = process.stdout.read(1)
        if terminator != b"\n":
            raise _OracleExportError(
                "object access failed for %s: malformed payload terminator" % object_id)

        object_hash = hashlib.sha1(
            fields[1] + b" " + str(size).encode("ascii") + b"\0" + payload
        ).hexdigest()
        if object_hash != object_id:
            raise _OracleExportError(
                "object integrity mismatch for %s: object payload hashes to %s"
                % (object_id, object_hash))
        return object_type, payload


def _is_hex40(value):
    return len(value) == 40 and all(c in "0123456789abcdef" for c in value)


def _read_expected(reader, object_id, expected_type):
    object_type, payload = reader.read(object_id)
    if object_type != expected_type:
        raise _OracleExportError(
            "object integrity type mismatch for %s: got %s, want %s"
            % (object_id, object_type, expected_type))
    return payload


def _parse_commit_tree(commit_id, payload):
    first = payload.split(b"\n", 1)[0]
    if not first.startswith(b"tree "):
        raise _OracleExportError(
            "object integrity malformed commit %s: missing tree header" % commit_id)
    tree = first[5:].decode("ascii", errors="replace")
    if not _is_hex40(tree):
        raise _OracleExportError(
            "object integrity malformed commit %s: bad tree id %r" % (commit_id, tree))
    return tree


def _parse_tree_entries(tree_id, payload):
    entries = []
    seen = set()
    position = 0
    while position < len(payload):
        space = payload.find(b" ", position)
        if space <= position:
            raise _OracleExportError(
                "object integrity malformed tree %s: bad mode field" % tree_id)
        mode_bytes = payload[position:space]
        if not mode_bytes or any(c < ord("0") or c > ord("7") for c in mode_bytes):
            raise _OracleExportError(
                "object integrity malformed tree %s: non-octal mode" % tree_id)
        mode = int(mode_bytes, 8)
        nul = payload.find(b"\0", space + 1)
        if nul < 0:
            raise _OracleExportError(
                "object integrity malformed tree %s: unterminated name" % tree_id)
        end = nul + 1 + 20
        if end > len(payload):
            raise _OracleExportError(
                "object integrity malformed tree %s: truncated object id" % tree_id)
        name = os.fsdecode(payload[space + 1:nul])
        object_id = payload[nul + 1:end].hex()
        position = end
        if not name or name in (".", "..") or "/" in name:
            raise _OracleExportError(
                "object integrity malformed tree %s: unsafe path component %r"
                % (tree_id, name))
        if name in seen:
            raise _OracleExportError(
                "object integrity malformed tree %s: duplicate path component %r"
                % (tree_id, name))
        seen.add(name)
        entries.append((mode, name, object_id))
    return entries


def _mkdir_exported(path):
    try:
        path.mkdir()
    except FileExistsError:
        raise _OracleExportError("export path collision at %s" % path)
    except OSError as exc:
        raise _OracleExportError("cannot create export directory %s: %s" % (path, exc))


def _write_exported_file(path, payload, executable):
    try:
        with path.open("xb") as handle:
            handle.write(payload)
        path.chmod(0o755 if executable else 0o644)
    except FileExistsError:
        raise _OracleExportError("export path collision at %s" % path)
    except OSError as exc:
        raise _OracleExportError("cannot write exported file %s: %s" % (path, exc))


def _write_exported_symlink(path, payload):
    try:
        os.symlink(os.fsdecode(payload), path)
    except FileExistsError:
        raise _OracleExportError("export path collision at %s" % path)
    except ValueError as exc:
        raise _OracleExportError(
            "object integrity malformed symlink payload at %s: %s" % (path, exc))
    except OSError as exc:
        raise _OracleExportError("cannot write exported symlink %s: %s" % (path, exc))


def _write_tree(reader, tree_id, directory):
    payload = _read_expected(reader, tree_id, "tree")
    for mode, name, object_id in _parse_tree_entries(tree_id, payload):
        target = directory / name
        if mode == 0o40000:
            _mkdir_exported(target)
            _write_tree(reader, object_id, target)
        elif mode in (0o100644, 0o100755):
            blob = _read_expected(reader, object_id, "blob")
            _write_exported_file(target, blob, mode == 0o100755)
        elif mode == 0o120000:
            blob = _read_expected(reader, object_id, "blob")
            _write_exported_symlink(target, blob)
        elif mode == 0o160000:
            raise _OracleExportError(
                "object integrity unsupported tree %s: gitlink/submodule entry %s "
                "is not canonical exportable content" % (tree_id, target))
        else:
            raise _OracleExportError(
                "object integrity malformed tree %s: unsupported mode %o for %s"
                % (tree_id, mode, target))


def _validate_exported_symlinks(pin, source_root, build_root, revision):
    root = build_root.resolve()
    for current, directories, files in os.walk(build_root, followlinks=False):
        for name in tuple(directories) + tuple(files):
            path = Path(current) / name
            if not path.is_symlink():
                continue
            try:
                resolved = path.resolve()
            except (OSError, RuntimeError) as exc:
                raise OracleBlocked(_format_blocked(
                    pin, source_root,
                    "exported pinned tree has an unresolvable symlink %s: %s"
                    % (path, exc),
                    ["git -C %s ls-tree -r %s" % (_quote(source_root), revision)],
                ))
            if not resolved.is_relative_to(root):
                raise OracleBlocked(_format_blocked(
                    pin, source_root,
                    "exported pinned tree contains a symlink escape: %s resolves to %s"
                    % (path, resolved),
                    ["git -C %s ls-tree -r %s" % (_quote(source_root), revision)],
                ))


def _git_object_directory(pin, root, env):
    common = _git(root, env, "rev-parse", "--git-common-dir")
    if common.returncode != 0 or not common.stdout.strip():
        raise OracleBlocked(_format_blocked(
            pin, root,
            "git rev-parse --git-common-dir failed: %s" % common.stderr.strip(),
            ["git -C %s rev-parse --git-common-dir" % _quote(root)],
        ))
    text = common.stdout.strip()
    common_dir = Path(text)
    if not common_dir.is_absolute():
        common_dir = root / common_dir
    common_dir = common_dir.resolve()
    objects = common_dir / "objects"
    if not objects.is_dir():
        raise OracleBlocked(_format_blocked(
            pin, root,
            "object database missing at %s" % objects,
            ["git -C %s fsck --full" % _quote(root)],
        ))
    return objects


def _object_export_blocked(pin, root, revision, detail):
    return OracleBlocked(_format_blocked(
        pin, root,
        "pinned object export failed: %s" % detail,
        ["git -C %s fsck --full --no-dangling %s" % (_quote(root), revision)],
    ))


def _export_verified_tree(pin, root, revision, build_root, env):
    objects = _git_object_directory(pin, root, env)
    with tempfile.TemporaryDirectory(prefix="virelai-oracle-git-") as metadata:
        initialized = subprocess.run(
            ["git", "init", "--bare", "-q", "--object-format=sha1", metadata],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
        if initialized.returncode != 0:
            raise OracleBlocked(_format_blocked(
                pin, root,
                "isolated object-access setup failed: %s" % initialized.stderr.strip(),
                ["git --version"],
            ))
        object_env = dict(env)
        object_env["GIT_DIR"] = metadata
        object_env["GIT_OBJECT_DIRECTORY"] = str(objects)
        try:
            with _ObjectReader(object_env) as reader:
                commit = _read_expected(reader, revision, "commit")
                tree = _parse_commit_tree(revision, commit)
                _write_tree(reader, tree, build_root)
        except _OracleExportError as exc:
            raise _object_export_blocked(pin, root, revision, exc)
        except RecursionError:
            raise _object_export_blocked(
                pin, root, revision, "tree nesting exceeds the exporter recursion limit")
        _validate_exported_symlinks(pin, root, build_root, revision)


def _export_pinned_tree(pin, root, build_root, env):
    _export_verified_tree(pin, root, pin.revision, build_root, env)


def export_revision(resolved, revision, destination, environ=None):
    """Export another pinned-object revision from an already verified oracle.

    This is for history fixtures inside the same oracle object database. The
    destination must be absent or empty; the exported tree is derived from
    validated objects, not a tar/git-archive transformation.
    """
    if not _is_hex40(revision):
        raise ValueError("revision is not a full lowercase git sha: %r" % revision)
    env = controlled_environment()
    destination = Path(destination).expanduser()
    if destination.exists():
        if not destination.is_dir():
            raise OracleBlocked(_format_blocked(
                resolved.pin, resolved.source_root,
                "export destination is not a directory: %s" % destination,
                ["# move the non-directory destination aside outside the gate"],
            ))
        if any(destination.iterdir()):
            raise OracleBlocked(_format_blocked(
                resolved.pin, resolved.source_root,
                "export destination is not empty: %s" % destination,
                ["# use a fresh run-scoped empty export directory"],
            ))
    else:
        destination.mkdir(parents=True)
    _export_verified_tree(
        resolved.pin,
        resolved.source_root,
        revision,
        destination.resolve(),
        env,
    )


def export_revision_or_exit(resolved, revision, destination, environ=None):
    """Setup-hook boundary for a same-oracle history export."""
    try:
        return export_revision(
            resolved, revision, destination,
            environ=os.environ if environ is None else environ,
        )
    except OracleBlocked as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(blocked_rc(environ)) from None


def _build_exported_oracle(pin, root, revision, build_root, scratch, env):
    command = " ".join(pin.build)
    _validate_artifact_parent(pin, root, build_root, command)
    try:
        built = subprocess.run(pin.build, cwd=build_root, env=env)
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

    _validate_built_artifact(pin, root, build_root, command)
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
    subprocess_env = controlled_environment()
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

    inside = _git(root, subprocess_env, "rev-parse", "--is-inside-work-tree")
    if inside.returncode != 0 or inside.stdout.strip() != "true":
        detail = "not a git checkout"
        if inside.stderr.strip():
            detail += " (%s)" % inside.stderr.strip().splitlines()[0]
        raise _missing_or_not_git(pin, root, detail)
    _require_worktree_top(pin, root, subprocess_env)

    head = _git(root, subprocess_env, "rev-parse", "HEAD")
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
    _reject_executable_local_config(pin, root, subprocess_env)
    _reject_index_flags(pin, root, subprocess_env)
    _reject_replacement_refs(pin, root, subprocess_env)

    status = _git(
        root, subprocess_env,
        "status", "--porcelain", "--untracked-files=all",
    )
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
        _export_pinned_tree(pin, root, build_root, subprocess_env)
        return _build_exported_oracle(
            pin, root, revision, build_root, scratch, build_environment(build_root))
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
