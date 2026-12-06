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
caches do not cross the boundary. Through PATH and the ZIG variable, the
private bin's `zig` dispatches only to the repository's integrity-pinned
compiler archive/materialized standard library from tools/zig/lock.json.
This is a lookup boundary, not a sandbox: pinned source that deliberately
invokes an absolute host tool path can still do so, and the artifact evidence
does not claim otherwise. Its `python` and `python3` are a small launcher
compiled by fixed base-OS clang and linked against the fixed base-OS Python
framework whose configuration disables environment lookup, site import,
user-site, and bytecode caches before Py_RunMain. Because sys.executable is
that launcher, recursive Python invocation re-enters the same startup
closure; a shell wrapper could not provide that recursive identity. The
launcher pair must be non-symlink, owner-executable, unhardlinked regular
files whose bytes exactly match a fresh fixed-compiler reference compile, and
the oracle validates that boundary again after a build before accepting its
artifact. Python's stdlib and the fixed base-OS clang/shell/make tools remain
platform inputs rather than bit-pinned oracle objects, while site-packages
and sitecustomize are outside the boundary. Builds receive fresh empty
per-invocation HOME, TMPDIR, and Zig cache directories under the reserved
`.oracle-build-env` private-state root; a pinned tree exporting that name is
object-integrity blocked rather than allowed to collide with or pre-populate
private state. Run-state cache contents are build output, never input to a
later invocation. Missing or corrupt pinned toolchain input is a blocked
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
import re
import shlex
import shutil
import stat
import subprocess
import sys
import unicodedata
import tempfile
import uuid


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
        if pin.artifact.split("/", 1)[0].casefold() == PRIVATE_STATE_NAME.casefold():
            raise OracleTableError(
                "oracle pin table %s line %d artifact overlaps reserved oracle "
                "private state: %r" % (path, number, pin.artifact))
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
    and caller-selected toolchains cannot win through PATH or tool variables.
    This is not a sandbox against pinned source deliberately invoking an
    absolute host path. Git behavior the resolver needs is explicit; caller
    environment is otherwise irrelevant.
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
    try:
        result = subprocess.run(
            [str(python), "-c", _launcher_probe_source()],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=hostile,
            cwd=str(cwd),
        )
    except OSError as exc:
        raise OracleBlocked(
            "python boundary blocked-prereq: launcher validation could not execute %s: %s"
            % (python, exc))
    if result.returncode != 0:
        raise OracleBlocked(
            "python boundary blocked-prereq: launcher validation failed: %s"
            % result.stderr.strip())
    try:
        data = json.loads(result.stdout.strip())
    except json.JSONDecodeError as exc:
        raise OracleBlocked(
            "python boundary blocked-prereq: launcher validation output malformed: %s" % exc)
    if not isinstance(data, dict):
        raise OracleBlocked(
            "python boundary blocked-prereq: launcher validation output is not an object")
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


def _private_state_collision(path, detail):
    return OracleBlocked(
        "oracle private-state blocked-prereq at %s: object-integrity/private-state "
        "collision: %s; use a fresh exported pinned tree" % (path, detail))


def _lexists(path):
    return os.path.lexists(os.fspath(path))


def _lstat_private(path):
    try:
        return os.lstat(path)
    except FileNotFoundError:
        raise _private_state_collision(path, "expected oracle-owned path is missing")
    except OSError as exc:
        raise _private_state_collision(path, "cannot inspect oracle-owned path: %s" % exc)


def _require_private_directory(path):
    info = _lstat_private(path)
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
        raise _private_state_collision(path, "path is not an oracle-owned non-symlink directory")
    return info


def _require_private_regular_file(path, executable=False):
    info = _lstat_private(path)
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise _private_state_collision(path, "path is not an oracle-owned non-symlink regular file")
    if info.st_nlink != 1:
        raise _private_state_collision(path, "path is hardlinked outside oracle private state")
    if executable and not (info.st_mode & stat.S_IXUSR):
        raise _private_state_collision(path, "oracle-owned executable lost its owner executable bit")
    return info


def _write_private_regular_file(path, payload, mode):
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    except FileExistsError:
        raise _private_state_collision(path, "path appeared during atomic oracle-state installation")
    except OSError as exc:
        raise _private_state_collision(path, "cannot install oracle-owned file: %s" % exc)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
        os.chmod(path, mode, follow_symlinks=False)
    except OSError as exc:
        try:
            path.unlink()
        except OSError:
            pass
        raise _private_state_collision(path, "cannot finish oracle-owned file installation: %s" % exc)


def _private_marker_payload(root, state_info):
    return (json.dumps({
        "version": 1,
        "root": str(root),
        "state_dev": state_info.st_dev,
        "state_ino": state_info.st_ino,
    }, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


PRIVATE_INSTANCE_NAMES = ("home", "tmp", "zig-local-cache", "zig-global-cache")
PRIVATE_BIN_NAMES = ("python", "python3", "zig")
PRIVATE_INSTANCE_RE = re.compile(r"run-[0-9a-f]{32}\Z")


def _validate_private_instances(instances, active_instance=None):
    _require_private_directory(instances)
    try:
        names = sorted(entry.name for entry in instances.iterdir())
    except OSError as exc:
        raise _private_state_collision(instances, "cannot enumerate oracle run-state instances: %s" % exc)
    for name in names:
        instance = instances / name
        if PRIVATE_INSTANCE_RE.fullmatch(name) is None:
            raise _private_state_collision(instance, "foreign entry in oracle run-state inventory")
        _require_private_directory(instance)
        try:
            child_names = sorted(entry.name for entry in instance.iterdir())
        except OSError as exc:
            raise _private_state_collision(instance, "cannot enumerate oracle run-state instance: %s" % exc)
        if child_names != sorted(PRIVATE_INSTANCE_NAMES):
            raise _private_state_collision(instance, "run-state instance topology is not the oracle-owned four-directory shape")
        for child_name in child_names:
            _require_private_directory(instance / child_name)
        if active_instance is not None and name != active_instance.name:
            raise _private_state_collision(instance, "stale or foreign run-state instance in oracle inventory")
        if active_instance is None:
            raise _private_state_collision(instance, "run-state instance was not reaped after its single use")


def _validate_private_bin(bin_dir, complete):
    _require_private_directory(bin_dir)
    try:
        names = sorted(entry.name for entry in bin_dir.iterdir())
    except OSError as exc:
        raise _private_state_collision(bin_dir, "cannot enumerate oracle private bin: %s" % exc)
    allowed = sorted(PRIVATE_BIN_NAMES)
    if any(name not in allowed for name in names):
        raise _private_state_collision(bin_dir, "foreign executable in oracle private bin")
    if complete and names != allowed:
        raise _private_state_collision(bin_dir, "incomplete oracle private bin topology")
    for name in names:
        _require_private_regular_file(bin_dir / name, executable=True)


def _validate_private_state_tree(root, state, active_instance=None):
    state_info = _require_private_directory(state)
    try:
        names = sorted(entry.name for entry in state.iterdir())
    except OSError as exc:
        raise _private_state_collision(state, "cannot enumerate oracle private state: %s" % exc)
    allowed = {PRIVATE_STATE_MARKER, "bin", "instances"}
    foreign = [name for name in names if name not in allowed]
    if foreign:
        raise _private_state_collision(
            state / foreign[0], "foreign entry in oracle private-state topology")
    marker = state / PRIVATE_STATE_MARKER
    if PRIVATE_STATE_MARKER not in names:
        raise _private_state_collision(marker, "private-state ownership marker is missing")
    _require_private_regular_file(marker)
    try:
        marker_payload = marker.read_bytes()
    except OSError as exc:
        raise _private_state_collision(marker, "cannot read private-state ownership marker: %s" % exc)
    if marker_payload != _private_marker_payload(root, state_info):
        raise _private_state_collision(
            marker, "private-state ownership marker does not match this root, device, and inode")
    if "instances" not in names:
        raise _private_state_collision(state / "instances", "oracle run-state inventory is missing")
    _validate_private_instances(state / "instances", active_instance=active_instance)
    if "bin" in names:
        _validate_private_bin(state / "bin", complete=True)


def _create_private_state(root, state):
    try:
        state.mkdir()
    except FileExistsError:
        raise _private_state_collision(state, "private state appeared during creation")
    except OSError as exc:
        raise _private_state_collision(state, str(exc))
    state_info = _require_private_directory(state)
    _write_private_regular_file(
        state / PRIVATE_STATE_MARKER,
        _private_marker_payload(root, state_info),
        0o644,
    )
    try:
        (state / "instances").mkdir()
    except OSError as exc:
        raise _private_state_collision(state / "instances", "cannot create oracle run-state inventory: %s" % exc)


def _fresh_private_instance(state):
    instances = state / "instances"
    _validate_private_instances(instances, active_instance=None)
    for _ in range(16):
        instance = instances / ("run-" + uuid.uuid4().hex)
        try:
            instance.mkdir()
        except FileExistsError:
            continue
        except OSError as exc:
            raise _private_state_collision(instance, "cannot create fresh oracle run-state instance: %s" % exc)
        try:
            for name in PRIVATE_INSTANCE_NAMES:
                (instance / name).mkdir()
        except OSError as exc:
            raise _private_state_collision(instance, "cannot create fresh oracle run-state topology: %s" % exc)
        return instance
    raise _private_state_collision(instances, "could not allocate a fresh oracle run-state instance")


def _compile_python_launcher_reference(state, env):
    framework = _fixed_python_framework(env)
    work = state / "launcher-work"
    if _lexists(work):
        raise _private_state_collision(
            work, "stale or foreign launcher compile work directory in oracle private state")
    try:
        work.mkdir()
    except OSError as exc:
        raise _private_state_collision(work, "cannot create launcher compile work directory: %s" % exc)
    try:
        for name in ("home", "tmp", "zig-local-cache", "zig-global-cache", "lib"):
            try:
                (work / name).mkdir()
            except OSError as exc:
                raise _private_state_collision(work / name, "cannot create launcher compile topology: %s" % exc)
        source = work / "pylaunch.c"
        _write_private_regular_file(
            source, _PYTHON_LAUNCHER_SOURCE.encode("utf-8"), 0o644)
        lib_link = work / "lib" / "libPython3.dylib"
        try:
            lib_link.symlink_to(framework["runtime"])
        except OSError as exc:
            raise _private_state_collision(lib_link, "cannot create launcher compile library link: %s" % exc)
        output = work / "python3"
        compile_env = dict(env)
        compile_env.update({
            "HOME": str(work / "home"),
            "TMPDIR": str(work / "tmp"),
            "ZIG_LOCAL_CACHE_DIR": str(work / "zig-local-cache"),
            "ZIG_GLOBAL_CACHE_DIR": str(work / "zig-global-cache"),
        })
        command = [
            "/usr/bin/clang", str(source),
            "-I" + str(framework["headers"]),
            str(framework["runtime"]),
            "-Wl,-rpath," + str(framework["framework_root"]),
            "-o", str(output),
        ]
        try:
            result = subprocess.run(
                command,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=compile_env,
            )
        except OSError as exc:
            raise OracleBlocked(
                "python boundary blocked-prereq: base-clang launcher compile could not start: %s" % exc)
        if result.returncode != 0:
            raise OracleBlocked(
                "python boundary blocked-prereq: base-clang launcher compile failed rc=%d:\n%s%s"
                % (result.returncode, result.stdout, result.stderr))
        try:
            info = os.lstat(output)
            if not stat.S_ISREG(info.st_mode) or not (info.st_mode & stat.S_IXUSR):
                raise OracleBlocked(
                    "python boundary blocked-prereq: base-clang launcher compile did not produce an executable regular file")
            payload = output.read_bytes()
        except OSError as exc:
            raise OracleBlocked(
                "python boundary blocked-prereq: cannot read compiled launcher reference: %s" % exc)
        if not payload:
            raise OracleBlocked(
                "python boundary blocked-prereq: base-clang launcher compile produced empty output")
        _validate_python_launcher(output, compile_env, work)
    except Exception:
        shutil.rmtree(work, ignore_errors=True)
        raise
    try:
        shutil.rmtree(work)
    except OSError as exc:
        raise _private_state_collision(work, "cannot reap launcher compile work directory: %s" % exc)
    return payload

def _validate_python_launcher_file(path, expected_payload, env, state):
    _require_private_regular_file(path, executable=True)
    try:
        actual_payload = path.read_bytes()
    except OSError as exc:
        raise _private_state_collision(path, "cannot read oracle-owned launcher: %s" % exc)
    if actual_payload != expected_payload:
        raise _private_state_collision(
            path, "launcher bytes differ from the fixed-compiler reference compile")
    _validate_python_launcher(path, env, state)


def _validate_or_install_python_launcher(state, env, install_missing):
    expected_payload = _compile_python_launcher_reference(state, env)
    bin_dir = state / "bin"
    python = bin_dir / "python3"
    python_alias = bin_dir / "python"
    present = [_lexists(python), _lexists(python_alias)]
    if any(present) and not all(present):
        raise _private_state_collision(bin_dir, "partial python launcher pair in oracle private state")
    if all(present):
        for candidate in (python, python_alias):
            _validate_python_launcher_file(candidate, expected_payload, env, state)
        return python
    if not install_missing:
        raise _private_state_collision(bin_dir, "oracle-owned python launcher pair is missing")
    for candidate in (python, python_alias):
        _write_private_regular_file(candidate, expected_payload, 0o755)
    for candidate in (python, python_alias):
        _validate_python_launcher_file(candidate, expected_payload, env, state)
    return python


def _compile_python_launcher(state, env):
    """Install/fail-closed-validate the recursive-safe Python launcher."""
    bin_dir = state / "bin"
    if not _lexists(bin_dir):
        try:
            bin_dir.mkdir()
        except OSError as exc:
            raise _private_state_collision(bin_dir, "cannot create oracle private bin: %s" % exc)
    return _validate_or_install_python_launcher(state, env, install_missing=True)


def _zig_wrapper_payload(pinned_zig):
    return ("#!/bin/sh\nexec %s \"$@\"\n" % shlex.quote(str(pinned_zig))).encode("utf-8")


def _validate_zig_wrapper(zig_link, expected_payload):
    _require_private_regular_file(zig_link, executable=True)
    try:
        actual_payload = zig_link.read_bytes()
    except OSError as exc:
        raise _private_state_collision(zig_link, "cannot read oracle-owned zig wrapper: %s" % exc)
    if actual_payload != expected_payload:
        raise _private_state_collision(zig_link, "foreign or drifted zig executable in private bin")


def _prepare_tool_boundary(state, env, zig_preparer=None, active_instance=None):
    pinned = _prepare_pinned_zig() if zig_preparer is None else zig_preparer()
    bin_dir = state / "bin"
    if _lexists(bin_dir):
        _validate_private_bin(bin_dir, complete=True)
    else:
        try:
            bin_dir.mkdir()
        except OSError as exc:
            raise _private_state_collision(bin_dir, "cannot create oracle private bin: %s" % exc)
    zig_link = bin_dir / "zig"
    zig_payload = _zig_wrapper_payload(pinned["zig"])
    if _lexists(zig_link):
        _validate_zig_wrapper(zig_link, zig_payload)
    else:
        _write_private_regular_file(zig_link, zig_payload, 0o755)
        _validate_zig_wrapper(zig_link, zig_payload)
    python = _compile_python_launcher(state, env)

    def validate_after_build():
        repinned = _prepare_pinned_zig() if zig_preparer is None else zig_preparer()
        if (
            Path(repinned["zig"]).resolve() != Path(pinned["zig"]).resolve()
            or repinned["provenance"] != pinned["provenance"]
        ):
            raise _private_state_collision(
                zig_link, "pinned zig toolchain identity changed during the build")
        _validate_private_state_tree(state.parent, state, active_instance=active_instance)
        _validate_zig_wrapper(zig_link, zig_payload)
        _validate_or_install_python_launcher(
            state, env, install_missing=False)

    return {
        "bin": bin_dir,
        "zig": zig_link,
        "python": python,
        "zig_provenance": pinned["provenance"],
        "validate_after_build": validate_after_build,
    }


class OracleBuildEnvironment(dict):
    def __init__(self, values, validate_after_build=None, instance=None):
        super().__init__(values)
        self._validate_after_build = validate_after_build
        self._instance = instance

    def close(self):
        instance = self._instance
        self._instance = None
        if instance is None:
            return
        try:
            if (
                instance.parent.name == "instances"
                and instance.parent.parent.name == PRIVATE_STATE_NAME
                and PRIVATE_INSTANCE_RE.fullmatch(instance.name) is not None
                and instance.is_dir()
                and not instance.is_symlink()
            ):
                shutil.rmtree(instance)
        except OSError:
            pass

    def __del__(self):
        self.close()

    def validate_after_build(self):
        if self._validate_after_build is not None:
            self._validate_after_build()


def build_environment(build_root, toolchain=None):
    """Return a build environment with fresh oracle-owned per-run state.

    The build sees no ambient command/configuration channels: no caller
    CC/PYTHON/ZIG overrides, no Make include/flags channels, no compiler
    include/library injections, no Python import state, and no ambient PATH.
    PATH starts with the private boundary bin and then admits only fixed
    base-OS tool directories. HOME, TMPDIR, and Zig's caches are fresh empty
    directories in a unique per-invocation instance under the reserved
    `.oracle-build-env` private-state root. The exporter rejects that name in
    pinned input. Existing state must have the exact oracle-owned topology:
    no symlinks, no foreign top-level entries, a root/device/inode-bound
    ownership marker, an exact private-bin set, and no unreaped run-state
    instance. An instance is single-use input isolation: its cache contents
    are build output, never input to a later invocation, and the environment
    object reaps it when released.

    `toolchain` is an explicit test seam; production callers omit it, causing
    the pinned-Zig/base-Python boundary to be prepared and validated here.
    """
    root = Path(build_root).resolve()
    state = root / PRIVATE_STATE_NAME
    if _lexists(state):
        _validate_private_state_tree(root, state)
    else:
        _create_private_state(root, state)

    instance = _fresh_private_instance(state)
    home = instance / "home"
    tmp = instance / "tmp"
    zig_local = instance / "zig-local-cache"
    zig_global = instance / "zig-global-cache"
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
        toolchain = _prepare_tool_boundary(
            state, dict(env), active_instance=instance)
    validate_after_build = toolchain.get("validate_after_build")
    bin_dir = Path(toolchain["bin"])
    env.update({
        "PATH": str(bin_dir) + ":" + CONTROLLED_TOOL_PATH,
        "ZIG": str(toolchain["zig"]),
        "PYTHON": str(toolchain["python"]),
        "PYTHON3": str(toolchain["python"]),
    })
    return OracleBuildEnvironment(
        env, validate_after_build, instance=instance)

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


def _artifact_overlap_blocked(pin, root, artifact, detail, command):
    return OracleBlocked(_format_blocked(
        pin, root,
        "artifact overlaps pinned source content: %s (%s)" % (artifact, detail),
        ["cd %s && %s" % (_quote(root), command)],
    ))


def _directory_entries(directory):
    try:
        return set(os.listdir(directory))
    except (FileNotFoundError, NotADirectoryError):
        return None


def _canonical_caseless_key(value):
    """Unicode canonical caseless key for filename equality probes.

    Case folding can introduce a differently ordered or composed canonical
    sequence, so normalize after folding as well as before it.
    """
    decomposed = unicodedata.normalize("NFD", value)
    return unicodedata.normalize("NFD", decomposed.casefold())


def _artifact_lexical_alias(pin, build_root):
    """Return a case-alias description when the artifact spelling aliases input.

    Case-insensitive filesystems can make a differently cased pinned entry
    visible at the declared artifact path even though that exact lexical path
    was never exported. Removing or overwriting through that alias would mutate
    pinned input rather than clear a disjoint output channel.
    """
    parts = pin.artifact.split("/")
    cursor = build_root
    for part in parts[:-1]:
        entries = _directory_entries(cursor)
        if entries is None:
            return None
        if part in entries:
            cursor = cursor / part
            continue
        if _canonical_caseless_key(part) in {_canonical_caseless_key(entry) for entry in entries}:
            return "case-insensitive parent component %r aliases pinned input" % part
        return None
    entries = _directory_entries(cursor)
    if entries is None:
        return None
    leaf = parts[-1]
    if leaf in entries:
        return None
    if _canonical_caseless_key(leaf) in {_canonical_caseless_key(entry) for entry in entries}:
        return "case-insensitive artifact name %r aliases pinned input" % leaf
    return None


def _validate_artifact_parent(pin, root, build_root, command):
    artifact = build_root / pin.artifact
    cursor = build_root
    for part in pin.artifact.split("/")[:-1]:
        cursor = cursor / part
        if cursor.is_symlink():
            raise _artifact_overlap_blocked(
                pin, root, artifact,
                "parent component %s is a symlink, so the output channel is not disjoint from pinned input" % cursor,
                command,
            )
    alias = _artifact_lexical_alias(pin, build_root)
    if alias is not None:
        raise _artifact_overlap_blocked(pin, root, artifact, alias, command)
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


def _remove_exported_artifact(pin, root, build_root, command):
    """Remove pinned input occupying the artifact output channel.

    A tracked file at the artifact path would otherwise let a no-op build
    pass artifact-existence validation without proving that the pinned source
    still builds. Directory collisions are rejected: removing one would also
    remove source content beneath it rather than merely clearing the output
    channel.
    """
    artifact = build_root / pin.artifact
    if not artifact.exists() and not artifact.is_symlink():
        return
    if artifact.is_dir() and not artifact.is_symlink():
        raise OracleBlocked(_format_blocked(
            pin, root,
            "artifact path is a directory in the exported pinned tree: %s" % artifact,
            ["cd %s && %s" % (_quote(root), command)],
        ))
    try:
        artifact.unlink()
    except OSError as exc:
        raise OracleBlocked(_format_blocked(
            pin, root,
            "could not clear exported artifact input %s: %s" % (artifact, exc),
            ["cd %s && %s" % (_quote(root), command)],
        ))


def _validate_built_artifact(pin, root, build_root, command, input_identities):
    artifact = build_root / pin.artifact
    if (artifact.exists() or artifact.is_symlink()) and not _resolved_within(artifact, build_root):
        raise _artifact_escape_blocked(
            pin, root, artifact,
            "built path resolves to %s" % _resolved_display(artifact),
            command,
        )
    cursor = build_root
    for part in pin.artifact.split("/")[:-1]:
        cursor = cursor / part
        if cursor.is_symlink():
            raise _artifact_overlap_blocked(
                pin, root, artifact,
                "build created symlinked parent component %s" % cursor,
                command,
            )
    if artifact.is_symlink():
        raise _artifact_overlap_blocked(
            pin, root, artifact,
            "build produced a symlink rather than a disjoint regular artifact",
            command,
        )
    if not artifact.is_file():
        raise OracleBlocked(_format_blocked(
            pin, root,
            "artifact missing after build: %s" % artifact,
            ["cd %s && %s" % (_quote(root), command)],
        ))
    try:
        identity = (artifact.stat().st_dev, artifact.stat().st_ino)
    except OSError as exc:
        raise OracleBlocked(_format_blocked(
            pin, root,
            "could not inspect built artifact %s: %s" % (artifact, exc),
            ["cd %s && %s" % (_quote(root), command)],
        ))
    if identity in input_identities:
        raise _artifact_overlap_blocked(
            pin, root, artifact,
            "built artifact shares an inode with a pre-build input",
            command,
        )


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
    _remove_exported_artifact(pin, root, build_root, command)
    input_identities = set()
    for directory, directories, filenames in os.walk(build_root):
        for filename in filenames:
            candidate = Path(directory) / filename
            if candidate.is_symlink():
                continue
            try:
                stat = candidate.stat()
            except OSError:
                continue
            input_identities.add((stat.st_dev, stat.st_ino))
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
    validate_after_build = getattr(env, "validate_after_build", None)
    if callable(validate_after_build):
        validate_after_build()

    _validate_built_artifact(pin, root, build_root, command, input_identities)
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
