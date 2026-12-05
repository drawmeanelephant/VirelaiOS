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
tool search path is a private per-export bin directory followed only by fixed
base-OS tool directories, Git behavior is set explicitly, and
command/configuration channels such as compiler variables, Make
includes/flags, Python import state, dynamic-loader injection, and ambient
caches do not cross the boundary. The private bin's `zig` dispatches only to
the repository's integrity-pinned compiler archive/materialized standard
library from tools/zig/lock.json; no Homebrew or caller-selected Zig can win.
Its `python` and `python3` are a small launcher linked against the fixed
base-OS Python framework whose configuration disables environment lookup,
site import, user-site, and bytecode caches before Py_RunMain. Because
sys.executable is that launcher, recursive Python invocation re-enters the
same startup closure; a shell wrapper could not provide that recursive
identity. Python's stdlib and the fixed base-OS shell/make tools remain
platform inputs rather than bit-pinned oracle objects, while site-packages
and sitecustomize are outside the boundary. Builds receive fresh per-export
HOME, TMPDIR, and Zig cache directories under the reserved
`.oracle-build-env` private-state root; a pinned tree exporting that name is
object-integrity blocked rather than allowed to collide with or pre-populate
private state. Missing or corrupt pinned toolchain input is a blocked
prerequisite with an operator remedy; the gate never fetches it. The exporter
does not use mutable worktree metadata, replacement refs, gitattributes, git
archive, or tar. It reads
objects through a temporary bare git directory whose only data input is the
verified object database, re-hashes every commit/tree/blob payload before
use, and writes the tree itself. Replaced or corrupt objects therefore cannot
silently alter the exported bytes, and ignored/stale products in the source
checkout cannot enter the artifact.
"""

import csv
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shlex
import shutil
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


CONTROLLED_TOOL_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
PRIVATE_STATE_NAME = ".oracle-build-env"
PRIVATE_STATE_MARKER = ".virelai-oracle-private-state-v1"


def controlled_environment():
    """Return the fixed environment allowed across the oracle boundary.

    This is deliberately an allowlist, not a scrubbed copy of the caller's
    environment. Git configuration/object overrides, extraction variables,
    build-tool command variables, compiler flags, Python import/config state,
    Make configuration, and even the tool search path are all control inputs
    that could make pinned source bytes produce foreign artifact bytes. Only
    fixed base-OS tool directories are in PATH here; user-writable Homebrew
    and caller-selected toolchains are outside the boundary. Git behavior the
    resolver needs is explicit; caller environment is otherwise irrelevant.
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


def _load_zig_sdk():
    path = default_repo_root() / "tools/zig/sdk.py"
    spec = importlib.util.spec_from_file_location("virelai_zig_sdk", path)
    if spec is None or spec.loader is None:
        raise OracleBlocked(
            "pinned zig toolchain blocked-prereq: cannot load %s" % path)
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as exc:
        raise OracleBlocked(
            "pinned zig toolchain blocked-prereq: cannot load %s: %s" % (path, exc))
    return module


def _prepare_pinned_zig(cache=None, sdk_prepare=None):
    """Validate and return the repository-pinned Zig materialization.

    This function is offline by construction. sdk.prepare revalidates the
    pinned archive digest and every materialized compiler/stdlib byte before
    the path is admitted. If that prerequisite is absent or drifted, the
    oracle is blocked and the printed fetch command is for the operator to run
    outside the gate.
    """
    cache = Path(cache) if cache is not None else default_repo_root() / ".build/zig-guest"
    if sdk_prepare is None:
        sdk_prepare = _load_zig_sdk().prepare
    try:
        compiler, provenance = sdk_prepare(cache.resolve())
    except Exception as exc:
        raise OracleBlocked(
            "pinned zig toolchain blocked-prereq: object-integrity validation failed: %s\n"
            "a gate never fetches the compiler; prepare the pinned archive outside the gate:\n"
            "  # if a mismatched archive is present, move it aside for operator audit first\n"
            "  python3 tools/zig/sdk.py fetch --cache %s" % (exc, cache.resolve()))
    compiler = Path(compiler).resolve()
    zig = compiler / "zig"
    lib = compiler / "lib"
    if not zig.is_file() or not os.access(zig, os.X_OK) or not lib.is_dir():
        raise OracleBlocked(
            "pinned zig toolchain blocked-prereq: object-integrity validation returned "
            "an incomplete materialization at %s" % compiler)
    return {
        "cache": cache.resolve(),
        "compiler": compiler,
        "zig": zig,
        "lib": lib,
        "provenance": provenance,
    }


def _fixed_python_framework(env):
    """Probe the fixed base-OS Python framework without importing site.

    The probe itself runs `/usr/bin/python3 -I -S`, so a hostile PYTHONPATH,
    user-site, sitecustomize, or site-packages cannot influence even discovery.
    The returned framework layout is validated before the launcher is linked.
    """
    probe = (
        "import json,sys;print(json.dumps({"
        "'base_prefix':sys.base_prefix,"
        "'version':list(sys.version_info[:2])}))"
    )
    try:
        result = subprocess.run(
            ["/usr/bin/python3", "-I", "-S", "-c", probe],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
    except OSError as exc:
        raise OracleBlocked(
            "fixed base-python blocked-prereq: /usr/bin/python3 could not start: %s" % exc)
    if result.returncode != 0:
        raise OracleBlocked(
            "fixed base-python blocked-prereq: isolated probe failed: %s"
            % result.stderr.strip())
    try:
        data = json.loads(result.stdout.strip())
        major, minor = data["version"]
        prefix = Path(data["base_prefix"]).resolve()
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise OracleBlocked(
            "fixed base-python blocked-prereq: malformed isolated probe output: %s" % exc)

    version = "%d.%d" % (major, minor)
    parts = prefix.parts
    if (
        major != 3
        or len(parts) < 3
        or parts[-3] != "Python3.framework"
        or parts[-2] != "Versions"
        or parts[-1] != version
    ):
        raise OracleBlocked(
            "fixed base-python blocked-prereq: unsupported framework layout %s "
            "for Python %s; install/repair the macOS Xcode or Command Line Tools "
            "Python outside the gate" % (prefix, version))
    runtime = prefix / "Python3"
    headers = prefix / "Headers"
    stdlib_os = prefix / "lib" / ("python" + version) / "os.py"
    if not runtime.is_file() or not (headers / "Python.h").is_file() or not stdlib_os.is_file():
        raise OracleBlocked(
            "fixed base-python blocked-prereq: incomplete Python framework at %s; "
            "install/repair the macOS Xcode or Command Line Tools Python outside the gate"
            % prefix)
    return {
        "prefix": prefix,
        "framework_root": prefix.parent.parent.parent,
        "runtime": runtime,
        "headers": headers,
        "version": version,
    }


_PYTHON_LAUNCHER_SOURCE = r'''
#include <Python.h>

/* Keep this program tiny and explicit: every recursive sys.executable use
 * re-enters this same configuration because sys.executable is this launcher.
 * Environment/configuration vectors are off before Py_RunMain parses args. */
int main(int argc, char **argv) {
    PyConfig config;
    PyConfig_InitPythonConfig(&config);
    config.use_environment = 0;
    config.site_import = 0;
    config.user_site_directory = 0;
    config.write_bytecode = 0;
    PyStatus status = PyConfig_SetBytesArgv(&config, argc, argv);
    if (PyStatus_Exception(status)) {
        PyConfig_Clear(&config);
        Py_ExitStatusException(status);
    }
    status = Py_InitializeFromConfig(&config);
    PyConfig_Clear(&config);
    if (PyStatus_Exception(status)) {
        Py_ExitStatusException(status);
    }
    return Py_RunMain();
}
'''


def _launcher_probe_source():
    return (
        "import importlib.util,json,sys;"
        "print(json.dumps({"
        "'executable':sys.executable,"
        "'dont_write_bytecode':bool(sys.flags.dont_write_bytecode),"
        "'no_user_site':bool(sys.flags.no_user_site),"
        "'no_site':bool(sys.flags.no_site),"
        "'ignore_environment':bool(sys.flags.ignore_environment),"
        "'sitecustomize':importlib.util.find_spec('sitecustomize') is not None,"
        "'path':list(sys.path)}))"
    )


def _validate_python_launcher(python, env, cwd):
    hostile = dict(env)
    hostile.update({
        "PYTHONPATH": "/opt/homebrew/lib/python/site-packages",
        "PYTHONHOME": "/opt/homebrew",
        "PYTHONNOUSERSITE": "0",
    })
    result = subprocess.run(
        [str(python), "-c", _launcher_probe_source()],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=hostile,
        cwd=str(cwd),
    )
    if result.returncode != 0:
        raise OracleBlocked(
            "python boundary blocked-prereq: launcher validation failed: %s"
            % result.stderr.strip())
    try:
        data = json.loads(result.stdout.strip())
    except json.JSONDecodeError as exc:
        raise OracleBlocked(
            "python boundary blocked-prereq: launcher validation output malformed: %s" % exc)
    executable = Path(data.get("executable", ""))
    try:
        same_executable = executable.resolve() == Path(python).resolve()
    except (OSError, RuntimeError):
        same_executable = False
    paths = data.get("path", [])
    if not (
        same_executable
        and data.get("dont_write_bytecode") is True
        and data.get("no_user_site") is True
        and data.get("no_site") is True
        and data.get("ignore_environment") is True
        and data.get("sitecustomize") is False
        and isinstance(paths, list)
        and not any("site-packages" in str(part) for part in paths)
    ):
        raise OracleBlocked(
            "python boundary blocked-prereq: launcher startup closure validation failed: %s"
            % result.stdout.strip())


def _compile_python_launcher(zig, state, env):
    """Build and validate the recursive-safe Python launcher with pinned Zig."""
    framework = _fixed_python_framework(env)
    work = state / "python-launcher"
    bin_dir = state / "bin"
    work.mkdir(parents=True, exist_ok=True)
    bin_dir.mkdir(parents=True, exist_ok=True)
    python = bin_dir / "python3"
    python_alias = bin_dir / "python"
    source = work / "pylaunch.c"
    stamp = work / "launcher-inputs.json"
    wanted_stamp = {
        "source_sha256": hashlib.sha256(_PYTHON_LAUNCHER_SOURCE.encode()).hexdigest(),
        "runtime": str(framework["runtime"]),
        "headers": str(framework["headers"]),
        "version": framework["version"],
    }
    if python.exists() and stamp.is_file():
        try:
            fresh = json.loads(stamp.read_text(encoding="utf-8")) == wanted_stamp
        except (OSError, json.JSONDecodeError):
            fresh = False
        if fresh and python_alias.exists():
            for candidate in (python, python_alias):
                if candidate.is_symlink() or not candidate.is_file():
                    raise _private_state_collision(
                        candidate, "launcher path is not an oracle-owned regular file")
            _validate_python_launcher(python, env, state)
            _validate_python_launcher(python_alias, env, state)
            return python

    for candidate in (python, python_alias, source, stamp):
        if candidate.exists() or candidate.is_symlink():
            raise _private_state_collision(
                candidate, "unexpected launcher path in oracle private state")
    source.write_text(_PYTHON_LAUNCHER_SOURCE, encoding="utf-8")
    link_dir = work / "lib"
    link_dir.mkdir(exist_ok=True)
    lib_link = link_dir / "libPython3.dylib"
    if lib_link.exists() or lib_link.is_symlink():
        raise _private_state_collision(
            lib_link, "unexpected launcher library path in oracle private state")
    lib_link.symlink_to(framework["runtime"])
    command = [
        str(zig), "cc", str(source),
        "-I" + str(framework["headers"]),
        "-L" + str(link_dir),
        "-lPython3",
        "-Wl,-rpath," + str(framework["framework_root"]),
        "-o", str(python),
    ]
    result = subprocess.run(
        command,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
    )
    if result.returncode != 0:
        raise OracleBlocked(
            "python boundary blocked-prereq: pinned-zig launcher compile failed rc=%d:\n%s%s"
            % (result.returncode, result.stdout, result.stderr))
    shutil.copyfile(python, python_alias)
    python_alias.chmod(0o755)
    stamp.write_text(json.dumps(wanted_stamp, sort_keys=True) + "\n", encoding="utf-8")
    _validate_python_launcher(python, env, state)
    _validate_python_launcher(python_alias, env, state)
    return python


def _private_state_collision(path, detail):
    return OracleBlocked(
        "oracle private-state blocked-prereq at %s: object-integrity/private-state "
        "collision: %s; use a fresh exported pinned tree" % (path, detail))


def _prepare_tool_boundary(state, env, zig_preparer=None):
    pinned = _prepare_pinned_zig() if zig_preparer is None else zig_preparer()
    bin_dir = state / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    zig_link = bin_dir / "zig"
    zig_wrapper = "#!/bin/sh\nexec %s \"$@\"\n" % shlex.quote(str(pinned["zig"]))
    if zig_link.exists() or zig_link.is_symlink():
        try:
            same_zig = zig_link.read_text(encoding="utf-8") == zig_wrapper
        except (OSError, UnicodeDecodeError):
            same_zig = False
        if zig_link.is_symlink() or not same_zig:
            raise _private_state_collision(zig_link, "foreign zig executable in private bin")
    else:
        zig_link.write_text(zig_wrapper, encoding="utf-8")
        zig_link.chmod(0o755)
    python = _compile_python_launcher(pinned["zig"], state, env)
    return {
        "bin": bin_dir,
        "zig": zig_link,
        "python": python,
        "zig_provenance": pinned["provenance"],
    }


def build_environment(build_root, toolchain=None):
    """Return a fresh per-export build environment.

    The build sees no ambient command/configuration channels: no caller
    CC/PYTHON/ZIG overrides, no Make include/flags channels, no compiler
    include/library injections, no Python import state, and no ambient PATH.
    PATH starts with the private boundary bin and then admits only fixed
    base-OS tool directories. HOME, TMPDIR, and Zig's caches are private to
    the exported tree. `.oracle-build-env` is reserved private state: the
    exporter rejects that name in pinned input, and this function rejects any
    foreign pre-existing state rather than reusing it.

    `toolchain` is an explicit test seam; production callers omit it, causing
    the pinned-Zig/base-Python boundary to be prepared and validated here.
    """
    root = Path(build_root).resolve()
    state = root / PRIVATE_STATE_NAME
    marker = state / PRIVATE_STATE_MARKER
    if state.exists() or state.is_symlink():
        if not state.is_dir() or not marker.is_file():
            raise _private_state_collision(
                state, "pre-existing path is not oracle-owned private state")
        try:
            valid_marker = marker.read_text(encoding="utf-8") == "v1\n"
        except OSError:
            valid_marker = False
        if not valid_marker:
            raise _private_state_collision(state, "invalid private-state ownership marker")
    else:
        try:
            state.mkdir()
            marker.write_text("v1\n", encoding="utf-8")
        except FileExistsError:
            raise _private_state_collision(state, "private state appeared during creation")
        except OSError as exc:
            raise _private_state_collision(state, str(exc))

    home = state / "home"
    tmp = state / "tmp"
    zig_local = state / "zig-local-cache"
    zig_global = state / "zig-global-cache"
    for directory in (home, tmp, zig_local, zig_global):
        if (directory.exists() or directory.is_symlink()) and not directory.is_dir():
            raise _private_state_collision(directory, "private cache path is not a directory")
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
    if toolchain is None:
        toolchain = _prepare_tool_boundary(state, env)
    bin_dir = Path(toolchain["bin"])
    env.update({
        "PATH": str(bin_dir) + ":" + CONTROLLED_TOOL_PATH,
        "ZIG": str(toolchain["zig"]),
        "PYTHON": str(toolchain["python"]),
        "PYTHON3": str(toolchain["python"]),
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
    temporary_args = {"prefix": "virelai-oracle-%s-" % pin.name}
    if sys.version_info >= (3, 10):
        temporary_args["ignore_cleanup_errors"] = True
    scratch = tempfile.TemporaryDirectory(**temporary_args)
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


def _write_tree(reader, tree_id, directory, export_root=None):
    payload = _read_expected(reader, tree_id, "tree")
    for mode, name, object_id in _parse_tree_entries(tree_id, payload):
        if (
            export_root is not None
            and directory == export_root
            and name.casefold() == PRIVATE_STATE_NAME.casefold()
        ):
            raise _OracleExportError(
                "object integrity reserved path %s: pinned trees may not export "
                "oracle private state" % (directory / name))
        target = directory / name
        if mode == 0o40000:
            _mkdir_exported(target)
            _write_tree(reader, object_id, target, export_root)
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
                _write_tree(reader, tree, build_root, build_root)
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


def resolve(name, repo_root=None, environ=None, pins_path=None, toolchain=None):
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
            pin, root, revision, build_root, scratch,
            build_environment(build_root, toolchain=toolchain))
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


def resolve_or_exit(name, repo_root=None, environ=None, pins_path=None, toolchain=None):
    """Setup-hook boundary: resolve or print the remedy and exit blocked."""
    try:
        return resolve(
            name, repo_root=repo_root, environ=environ, pins_path=pins_path,
            toolchain=toolchain)
    except OracleBlocked as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(blocked_rc(environ)) from None
