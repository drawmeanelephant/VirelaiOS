#!/usr/bin/env bash
#
# ensure-guest-elf.sh -- freshness guard for hand-built guest Go ELFs
# (issue #1503). Class-B GOSH/GOSSHD specs used to copy .build/go/*.ELF
# iff the file existed, so a binary left over from another branch could
# false-red (wrong behaviour) or false-green (foreign binary satisfies
# the gate). This tool records a source+elf hash in a stamp next to the
# ELF and either rebuilds (ensure) or refuses (check).
#
# Usage:
#   bash tools/go/ensure-guest-elf.sh check     <APP>
#   bash tools/go/ensure-guest-elf.sh ensure    <APP>
#   bash tools/go/ensure-guest-elf.sh stamp     <APP> [elf-path]
#   bash tools/go/ensure-guest-elf.sh plan      <APP>...
#   bash tools/go/ensure-guest-elf.sh builder   <APP>
#   bash tools/go/ensure-guest-elf.sh needed-by <spec>
#   bash tools/go/ensure-guest-elf.sh hash      <APP>
#
# <APP> is an upper-case ELF base name (GOSH, GOSSHD, GOSSH, GOTABWM, ...).
# The builder resolves to tools/go/build-<lower>.sh with the historical
# exceptions GOSSHD->sshd, GOSSH->ssh, GOFILES->files, GOHELP->help, plus
# the M201b (#3417) named-tool set whose products share one multi-target
# script or a production-named wrapper: GONETSTAT/GODNS/GOTRACEROUTE->netdiag,
# GOTGIT->git. (GOFETCH needs a target argument build-<lower>.sh cannot
# express, so it resolves conventionally to the build-gofetch.sh shim.)
#
# check:   fail closed with a named ensure-guest-elf error if missing/stale
#          (no rebuild — that is what vgate.sh calls before zig build / boot).
# ensure:  rebuild via the app's tools/go/build-*.sh when the stamp does
#          not match, then stamp. Hash-cached: a matching stamp is a no-op.
#          fleet.sh calls this once per invocation.
# stamp:   write the stamp for an ELF that was just built (build-*.sh).
# plan:    one "APP status builder-path" line per app — the bulk query
#          session.sh uses so a warm `just session` costs ONE hash pass,
#          not one process spawn per app. status is fresh|stale|missing,
#          or nobuilder when no builder script (or override) exists.
# builder: print the resolved builder path (convention, no existence check).
#
# Environment:
#   ENSURE_GUEST_ELF_ROOT         repo root (default: discovered)
#   ENSURE_GUEST_ELF_OUTDIR       ELF directory (default: $ROOT/.build/go)
#   ENSURE_GUEST_ELF_TOOLCHAIN    override the toolchain id mixed into the hash
#   ENSURE_GUEST_ELF_BUILD_<APP>  override the app's builder (tests)
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="${ENSURE_GUEST_ELF_ROOT:-$(cd "$SCRIPT_DIR/../.." && pwd)}"
OUTDIR="${ENSURE_GUEST_ELF_OUTDIR:-$ROOT/.build/go}"

usage() {
    sed -n 's/^#   bash tools\/go\/ensure-guest-elf.sh //p' "$0" | head -7 >&2
    echo "ensure-guest-elf: usage: $1" >&2
    exit 2
}

python_helper() {
    python3 - "$ROOT" "$OUTDIR" "$@" <<'PY'
import ast, hashlib, os, re, sys
from collections import defaultdict

ROOT, OUTDIR = sys.argv[1], sys.argv[2]
cmd = sys.argv[3]
args = sys.argv[4:]

# The tools/go/build-<name>.sh convention. The historical exceptions are
# named explicitly; everything else is the lower-cased app name.
SPECIAL_BUILDERS = {
    "GOSSHD": "sshd",
    "GOSSH": "ssh",
    "GOFILES": "files",
    "GOHELP": "help",
    # M201b (#3417): three products share build-netdiag.sh; the production
    # GOTGIT builder is the build-git.sh wrapper (the audit's "stage as
    # named tool" set needs every staged name to resolve a real script).
    "GONETSTAT": "netdiag",
    "GODNS": "netdiag",
    "GOTRACEROUTE": "netdiag",
    "GOTGIT": "git",
}

APP_CHARS = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")


def die(msg, rc=1):
    sys.stderr.write(msg if msg.endswith("\n") else msg + "\n")
    sys.exit(rc)


def elf_name(app):
    return app + ".ELF"


def elf_path(app):
    return os.path.join(OUTDIR, elf_name(app))


def stamp_path(app):
    return os.path.join(OUTDIR, elf_name(app) + ".stamp")


def norm_app(app):
    # Callers speak either form: the manifest/ELF name (GOTABWM.ELF) or the
    # base name (GOTABWM). Everything below uses the base.
    return app[:-4] if app.endswith(".ELF") else app


def builder_rel(app):
    app = norm_app(app)
    if not app or any(c not in APP_CHARS for c in app):
        die("ensure-guest-elf: bad app name %r (want an upper-case ELF "
            "base name, e.g. GOSH)" % app, 2)
    return "tools/go/build-%s.sh" % SPECIAL_BUILDERS.get(app, app.lower())


_TOOLCHAIN = {"done": False, "id": ""}


def toolchain_id():
    # One `go version` probe per helper invocation: `plan` hashes every
    # session app in a single pass and must not spawn the fork 19 times.
    if _TOOLCHAIN["done"]:
        return _TOOLCHAIN["id"]
    _TOOLCHAIN["done"] = True
    env = os.environ.get("ENSURE_GUEST_ELF_TOOLCHAIN")
    if env is not None:
        _TOOLCHAIN["id"] = env
        return env
    fork = os.environ.get("GO_FORK_DIR") or os.path.join(os.path.dirname(ROOT), "go-virelai")
    go = os.path.join(fork, "bin", "go")
    if os.path.isfile(go) and os.access(go, os.X_OK):
        import subprocess
        try:
            out = subprocess.check_output([go, "version"], stderr=subprocess.DEVNULL, timeout=8)
            _TOOLCHAIN["id"] = out.decode("utf-8", "replace").strip()
        except (subprocess.SubprocessError, OSError):
            pass
    return _TOOLCHAIN["id"]


def iter_source_rels(app):
    rels = []
    base = os.path.join(ROOT, "user", "go")
    if os.path.isdir(base):
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if d not in (".git", "__pycache__"))
            for name in sorted(filenames):
                if name in (".DS_Store",):
                    continue
                path = os.path.join(dirpath, name)
                rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
                rels.append(rel)
    extra = builder_rel(app)
    extra_path = os.path.join(ROOT, extra)
    if os.path.isfile(extra_path):
        rels.append(extra.replace(os.sep, "/"))
    # Stable unique order (the builder may also live under a walk we
    # do not currently perform).
    seen = set()
    ordered = []
    for rel in sorted(rels):
        if rel in seen:
            continue
        seen.add(rel)
        ordered.append(rel)
    return ordered


_DIGESTS = {}


def file_digest(path):
    # Every app's source set is the same user/go walk plus its builder, so
    # a multi-app `plan` re-reads the same files without this cache.
    if path in _DIGESTS:
        return _DIGESTS[path]
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    _DIGESTS[path] = h.hexdigest()
    return _DIGESTS[path]


def source_hash(app):
    h = hashlib.sha256()
    h.update(b"ensure-guest-elf-v1\n")
    h.update(("app=" + app + "\n").encode("utf-8"))
    h.update(("toolchain=" + toolchain_id() + "\n").encode("utf-8"))
    for rel in iter_source_rels(app):
        path = os.path.join(ROOT, rel.replace("/", os.sep))
        h.update(rel.encode("utf-8"))
        h.update(b"\0")
        if not os.path.isfile(path):
            h.update(b"missing")
        else:
            h.update(file_digest(path).encode("ascii"))
        h.update(b"\n")
    return h.hexdigest()


def read_stamp(app):
    path = stamp_path(app)
    if not os.path.isfile(path):
        return None
    data = open(path, "r", encoding="utf-8", errors="replace").read().splitlines()
    if not data or data[0].strip() != "v1":
        return {"source": "", "elf": ""}
    out = {"source": "", "elf": ""}
    for line in data[1:]:
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k in out:
            out[k] = v.strip()
    return out


def write_stamp(app, path=None):
    elf = path or elf_path(app)
    if not os.path.isfile(elf):
        die("ensure-guest-elf: cannot stamp %s: %s is missing" % (elf_name(app), elf))
    os.makedirs(os.path.dirname(stamp_path(app)) or ".", exist_ok=True)
    body = "v1\nsource=%s\nelf=%s\n" % (source_hash(app), file_digest(elf))
    with open(stamp_path(app), "w", encoding="utf-8") as f:
        f.write(body)


def inspect(app):
    want_src = source_hash(app)
    elf = elf_path(app)
    have_elf = os.path.isfile(elf)
    stamp = read_stamp(app)
    want_elf = file_digest(elf) if have_elf else ""
    have_src = stamp["source"] if stamp else ""
    have_elf_hash = stamp["elf"] if stamp else ""
    if not have_elf:
        status = "missing"
    elif stamp is None or have_src != want_src or have_elf_hash != want_elf:
        status = "stale"
    else:
        status = "fresh"
    return {
        "status": status,
        "app": app,
        "elf": elf,
        "want_src": want_src,
        "have_src": have_src or "(none)",
        "want_elf": want_elf or "(none)",
        "have_elf": have_elf_hash or "(none)",
        "builder": builder_rel(app),
    }


def named_error(info):
    app = info["app"]
    name = elf_name(app)
    if info["status"] == "missing":
        head = "ensure-guest-elf: %s missing" % name
    else:
        head = "ensure-guest-elf: %s stale" % name
    return (
        "%s\n"
        "  path: %s\n"
        "  want source-hash: %s\n"
        "  have source-hash: %s\n"
        "  want elf-sha256:  %s\n"
        "  have elf-sha256:  %s\n"
        "  this gate refuses to boot a binary the current tree did not produce\n"
        "  rebuild: bash %s\n"
        % (head, info["elf"], info["want_src"], info["have_src"],
           info["want_elf"], info["have_elf"], info["builder"])
    )


def pyarchive_unit(path, unit):
    archive = path if os.path.isabs(path) else os.path.join(ROOT, path)
    try:
        lines = open(archive, "r", encoding="utf-8").readlines()
    except OSError as e:
        raise ValueError("cannot read Python archive %s: %s" % (path, e))
    if not lines or lines[0].rstrip("\n") != "# vgate-python-archive v1":
        raise ValueError("Python archive %s is missing its v1 header" % path)
    i = 1
    while i < len(lines):
        match = re.match(r"^# unit ([A-Za-z0-9_.-]+) lines=([0-9]+)$", lines[i].rstrip("\n"))
        if not match:
            raise ValueError("Python archive %s:%d is not a unit header" % (path, i + 1))
        name, count_text = match.groups()
        count = int(count_text)
        i += 1
        body = lines[i:i + count]
        i += count
        if i >= len(lines) or lines[i].rstrip("\n") != "# end " + name:
            raise ValueError("Python archive %s unit %s is truncated" % (path, name))
        i += 1
        if name == unit:
            return "".join(body)
    raise ValueError("Python archive %s has no unit %s" % (path, unit))


def setup_python_blocks(text):
    lines = text.splitlines()
    blocks = []
    i = 0
    while i < len(lines):
        archive = re.match(r"^vgate_setup_python_archive\s+(\S+)\s+(\S+)\s*$", lines[i])
        if archive:
            blocks.append(pyarchive_unit(archive.group(1), archive.group(2)))
            i += 1
            continue
        match = re.match(r"^vgate_setup_python\s+<<'([^']+)'\s*$", lines[i])
        if not match:
            i += 1
            continue
        tag = match.group(1)
        i += 1
        body = []
        while i < len(lines) and lines[i] != tag:
            body.append(lines[i])
            i += 1
        blocks.append("\n".join(body) + "\n")
        i += 1
    return blocks


def is_os_path_join(func):
    return (
        isinstance(func, ast.Attribute)
        and func.attr == "join"
        and isinstance(func.value, ast.Attribute)
        and func.value.attr == "path"
        and isinstance(func.value.value, ast.Name)
        and func.value.value.id == "os"
    )


def literal_value(node):
    try:
        return ast.literal_eval(node), True
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return None, False


def target_paths(target, name, path=()):
    if isinstance(target, ast.Name):
        return [path] if target.id == name else []
    if isinstance(target, (ast.Tuple, ast.List)):
        return [
            found
            for index, element in enumerate(target.elts)
            for found in target_paths(element, name, path + (index,))
        ]
    return []


def element_at(value, path):
    for index in path:
        if not isinstance(value, (tuple, list)) or len(value) <= index:
            return None
        value = value[index]
    return value if isinstance(value, str) else None


def scan_setup_python(source):
    tree = ast.parse(source)
    parents = {}
    assignments = defaultdict(list)
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[child] = node
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    assignments[target.id].append(node.value)
        elif (isinstance(node, ast.AnnAssign) and node.value is not None
              and isinstance(node.target, ast.Name)):
            assignments[node.target.id].append(node.value)

    def expression_strings(node, depth=0):
        if depth > 5:
            return set()
        value, ok = literal_value(node)
        if ok and isinstance(value, str):
            return {value}
        if isinstance(node, ast.Name):
            out = set()
            for assigned in assignments.get(node.id, ()):
                out.update(expression_strings(assigned, depth + 1))
            return out
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            return {
                a + b
                for a in expression_strings(node.left, depth + 1)
                for b in expression_strings(node.right, depth + 1)
            }
        return set()

    def iterable_values(node, depth=0):
        if depth > 5:
            return []
        if isinstance(node, ast.Name):
            out = []
            for assigned in assignments.get(node.id, ()):
                out.extend(iterable_values(assigned, depth + 1))
            return out
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "items":
            sources = [node.func.value]
            if isinstance(node.func.value, ast.Name):
                sources = assignments.get(node.func.value.id, sources)
            out = []
            for source in sources:
                value, ok = literal_value(source)
                if ok and isinstance(value, dict):
                    out.extend(value.items())
            return out
        value, ok = literal_value(node)
        if not ok:
            return []
        if isinstance(value, dict):
            return list(value)
        if isinstance(value, (tuple, list, set)):
            return list(value)
        return []

    def binding_loop(name, node):
        cursor = node
        while cursor in parents:
            cursor = parents[cursor]
            if isinstance(cursor, (ast.For, ast.comprehension)) and target_paths(cursor.target, name):
                return cursor
        return None

    def loop_values(loop, name):
        values = set()
        for path in target_paths(loop.target, name):
            for element in iterable_values(loop.iter):
                value = element_at(element, path)
                if value is not None:
                    values.add(value)
        return values

    def join_strings(node):
        value, ok = literal_value(node)
        if ok and isinstance(value, str):
            return {value}
        if isinstance(node, ast.Name):
            loop = binding_loop(node.id, node)
            if loop is not None:
                return loop_values(loop, node.id)
            return expression_strings(node)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            return {
                a + b
                for a in join_strings(node.left)
                for b in join_strings(node.right)
            }
        return set()

    reads_image_apps = any(
        isinstance(node, ast.Constant) and node.value == "image/apps.txt"
        for node in ast.walk(tree)
    )
    found = set()
    unresolved_manifest_read = False
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            for match in re.finditer(r"\.build/go/([A-Z0-9_]+\.ELF)", node.value):
                found.add(match.group(1))
        if not isinstance(node, ast.Call) or not is_os_path_join(node.func) or len(node.args) < 3:
            continue
        first, first_ok = literal_value(node.args[0])
        second, second_ok = literal_value(node.args[1])
        if not (first_ok and second_ok and first == ".build" and second == "go"):
            continue
        values = join_strings(node.args[2])
        if not values and not isinstance(node.args[2], ast.Constant) and reads_image_apps:
            unresolved_manifest_read = True
        for value in values:
            if re.fullmatch(r"[A-Z0-9_]+\.ELF", value):
                found.add(value)
    return found, unresolved_manifest_read


def image_apps_elf_names():
    path = os.path.join(ROOT, "image", "apps.txt")
    try:
        lines = open(path, "r", encoding="utf-8", errors="replace").read().splitlines()
    except OSError:
        return set()
    found = set()
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "|" not in line:
            continue
        name = line.split("|", 1)[0].strip()
        if re.fullmatch(r"[A-Z0-9_]+\.ELF", name):
            found.add(name)
    return found


def spec_needed_apps(text):
    found = set()
    image_apps = None
    for source in setup_python_blocks(text):
        try:
            direct, unresolved_manifest_read = scan_setup_python(source)
        except (SyntaxError, ValueError):
            continue
        found.update(direct)
        if unresolved_manifest_read:
            if image_apps is None:
                image_apps = image_apps_elf_names()
            found.update(image_apps)
    return {name[:-4] for name in found}

if cmd == "hash":
    app = norm_app(args[0]) if args else ""
    builder_rel(app)
    sys.stdout.write(source_hash(app) + "\n")
    sys.exit(0)

if cmd == "needed-by":
    if not args:
        die("ensure-guest-elf: needed-by <spec>", 2)
    path = args[0]
    try:
        text = open(path, "r", encoding="utf-8", errors="replace").read()
    except OSError as e:
        die("ensure-guest-elf: cannot read spec %s: %s" % (path, e), 2)
    try:
        needed = spec_needed_apps(text)
    except ValueError as e:
        die("ensure-guest-elf: cannot scan spec %s: %s" % (path, e), 2)
    for app in ("GOSH", "GOSSHD", "GOSSH", "GOUPD"):
        if app in needed:
            sys.stdout.write(app + "\n")
    sys.exit(0)

if cmd == "builder":
    app = norm_app(args[0]) if args else ""
    sys.stdout.write(builder_rel(app) + "\n")
    sys.exit(0)

if cmd == "plan":
    if not args:
        die("ensure-guest-elf: plan <APP>...", 2)
    for app in (norm_app(a) for a in args):
        rel = builder_rel(app)
        has_builder = os.path.isfile(os.path.join(ROOT, rel)) or \
            bool(os.environ.get("ENSURE_GUEST_ELF_BUILD_" + app))
        status = inspect(app)["status"] if has_builder else "nobuilder"
        sys.stdout.write("%s %s %s\n" % (app, status, rel))
    sys.exit(0)

if cmd in ("inspect", "check", "stamp"):
    app = norm_app(args[0]) if args else ""
    builder_rel(app)
    if cmd == "stamp":
        write_stamp(app, args[1] if len(args) > 1 else None)
        sys.exit(0)
    info = inspect(app)
    if cmd == "inspect":
        sys.stdout.write("%(status)s %(app)s %(want_src)s\n" % info)
        if info["status"] != "fresh":
            sys.stderr.write(named_error(info))
            sys.exit(1)
        sys.exit(0)
    # check
    if info["status"] == "fresh":
        sys.stdout.write("ensure-guest-elf: %s.ELF fresh (source-hash %s)\n"
                         % (info["app"], info["want_src"]))
        sys.exit(0)
    sys.stderr.write(named_error(info))
    sys.exit(1)

die("ensure-guest-elf: unknown helper command %s" % cmd, 2)
PY
}

require_app() {
    # The .ELF suffix is accepted and stripped — callers speak either form.
    case "${1%.ELF}" in
        ""|*[!A-Z0-9_]*|*.*) usage "check|ensure|stamp|builder <APP> — an upper-case ELF base name (GOSH, GOSSHD, GOTABWM, ...)" ;;
    esac
}

run_builder() {
    local app="$1" var="ENSURE_GUEST_ELF_BUILD_$1" script
    if [ -n "${!var:-}" ]; then
        bash -c "${!var}"
        return
    fi
    script="$(python_helper builder "$app")"
    if [ ! -f "$ROOT/$script" ]; then
        echo "ensure-guest-elf: no builder for $app — $script is missing" >&2
        return 1
    fi
    bash "$ROOT/$script"
}

[ $# -ge 1 ] || usage "check|ensure|stamp|plan|builder|needed-by|hash ..."
cmd="$1"; shift

case "$cmd" in
    needed-by)
        [ $# -eq 1 ] || usage "needed-by <spec>"
        python_helper needed-by "$1"
        ;;
    hash)
        require_app "${1:-}"
        python_helper hash "$1"
        ;;
    check)
        require_app "${1:-}"
        python_helper check "$1"
        ;;
    stamp)
        require_app "${1:-}"
        python_helper stamp "$1" "${2:-}"
        ;;
    plan)
        [ $# -ge 1 ] || usage "plan <APP>..."
        python_helper plan "$@"
        ;;
    builder)
        require_app "${1:-}"
        python_helper builder "$1"
        ;;
    ensure)
        require_app "${1:-}"
        # Fresh: check prints the cache-hit line and we are done. Stale or
        # missing: check prints the named ensure-guest-elf error, then we
        # rebuild, stamp, and re-check (a builder that writes the wrong
        # bytes still fails closed).
        if python_helper check "$1"; then
            exit 0
        fi
        echo "ensure-guest-elf: rebuilding $1.ELF"
        run_builder "$1"
        python_helper stamp "$1"
        python_helper check "$1"
        ;;
    *) usage "check|ensure|stamp|builder <APP> | plan <APP>... | needed-by <spec> | hash <APP>" ;;
esac
