#!/usr/bin/env python3
"""spec-lint.py -- class-A host-listener lease ratchet for vgate specs.

The class-B fleet runs on one host in parallel worktrees, so a fixed host
TCP port is a lane. This lint scans the declarative spec fleet without
booting anything and reports two hazards:

  * a fixed host listener whose port is not leased through
    tools/lib/port_guard.py in a vgate_setup_python hook;
  * the same fixed host listener port in two different specs, leased or not.

The scanner is deliberately semantic about the fleet's networking flags:
`--net-tcp-respond 10.0.0.2:80` is a guest-network endpoint and is not a
host listener; `--net-tcp-respond-relay 127.0.0.1:PORT` names the fixed
host upstream and is one. A `vgate_client --addr` is a client, not a
listener. `--console-tcp` is the runner's host listener. Fixed ports bound
by host Python fixtures (directly, through HTTPServer/TCPServer, or through
a spawned fixture whose port is a sys.argv/--port argument) are setup
listeners. Port 0 and non-constant ports are not fixed lanes.

The ratchet compares findings with spec-lint-baseline.tsv, keyed only on
(spec, port, kind) so unrelated line edits do not churn it. A finding in
the baseline is tolerated; anything outside it fails. Existing entries are
the migration worklist, not an endorsement.

Usage:
  python3 tools/gate/spec-lint.py
  python3 tools/gate/spec-lint.py --spec-dir DIR --baseline FILE
  python3 tools/gate/spec-lint.py --print-baseline [--spec-dir DIR]
"""

import argparse
import ast
import os
from pathlib import Path
import re
import sys
from dataclasses import dataclass


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_DIR = ROOT / "tools/gate/specs"
DEFAULT_BASELINE = ROOT / "tools/gate/spec-lint-baseline.tsv"

SOURCE_CONSOLE = "console-tcp"
SOURCE_RELAY = "net-relay"
SOURCE_SETUP = "setup-listener"
SOURCE_PRECEDENCE = {
    SOURCE_CONSOLE: 0,
    SOURCE_RELAY: 1,
    SOURCE_SETUP: 2,
}
UNLEASED_KIND_PREFIX = "unleased-"
DUPLICATE_KIND = "duplicate-host-port"
BASELINE_KINDS = {
    *(UNLEASED_KIND_PREFIX + source for source in SOURCE_PRECEDENCE),
    DUPLICATE_KIND,
}

FILE_HDOC_RE = re.compile(r"^vgate_file\s+(\S+)\s+<<'([^']+)'\s*$")
SETUP_HDOC_RE = re.compile(r"^vgate_setup_python\s+<<'([^']+)'\s*$")
ASSERT_HDOC_RE = re.compile(r"^vgate_assert\s+(\S+)\s+(python|snapshot)\b.*<<'([^']+)'\s*$")
HOST_FLAG_RE = re.compile(
    r"(?<!\S)(--console-tcp|--net-tcp-respond-relay)(?:\s+|=)"
    r"(?:'([^']*)'|\"([^\"]*)\"|(\S+))"
)
LISTENER_CUE_RE = re.compile(r"\.bind\s*\(|HTTPServer|TCPServer|create_server")
ARGV_SYS_RE = re.compile(r"sys\.argv")
PORT_RE = re.compile(r"^[0-9]{1,5}$")
UNKNOWN = object()


@dataclass(frozen=True)
class Heredoc:
    kind: str
    name: str
    body: str
    opener_line: int


@dataclass(frozen=True)
class Usage:
    spec: str
    port: int
    source: str
    line: int
    evidence: str


@dataclass(frozen=True)
class Finding:
    spec: str
    port: int
    kind: str
    line: int
    detail: str

    @property
    def key(self):
        return (self.spec, self.port, self.kind)


@dataclass(frozen=True)
class ServerSignature:
    positions: tuple
    port_flag: bool


@dataclass
class SpecScan:
    usages: list
    leases: set


def parse_spec(path):
    """Split one spec into logical DSL lines and heredoc bodies."""
    raw = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    logical = []
    heredocs = []
    pending = ""
    pending_line = None
    i = 0
    while i < len(raw):
        line = raw[i]
        lineno = i + 1
        file_match = FILE_HDOC_RE.match(line)
        setup_match = SETUP_HDOC_RE.match(line)
        assert_match = ASSERT_HDOC_RE.match(line)
        if file_match or setup_match or assert_match:
            if file_match:
                kind = "file"
                name = file_match.group(1)
                term = file_match.group(2)
            elif setup_match:
                kind = "setup"
                name = "setup-%d" % len([h for h in heredocs if h.kind == "setup"])
                term = setup_match.group(1)
            else:
                kind = "assert"
                name = "assert-%s-%s" % (assert_match.group(1), assert_match.group(2))
                term = assert_match.group(3)
            body = []
            i += 1
            while i < len(raw) and raw[i].strip() != term:
                body.append(raw[i])
                i += 1
            heredocs.append(Heredoc(kind, name, "\n".join(body) + "\n", lineno))
            i += 1
            continue
        if line.rstrip().endswith("\\"):
            if pending_line is None:
                pending_line = lineno
            pending += line.rstrip()[:-1] + " "
        else:
            logical.append((pending_line if pending_line is not None else lineno,
                            pending + line))
            pending = ""
            pending_line = None
        i += 1
    if pending:
        logical.append((pending_line or len(raw), pending))
    return logical, heredocs


def fixed_port(value):
    """A numeric TCP port in 1..65535, or None. Port 0 is deliberately dynamic."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        port = value
    elif isinstance(value, str) and PORT_RE.match(value):
        port = int(value)
    else:
        return None
    return port if 1 <= port <= 65535 else None


def host_token_port(token, source):
    """Parse the numeric port from a console or relay host token."""
    if not isinstance(token, str):
        return None
    parts = token.strip().split(":")
    if source == SOURCE_RELAY:
        if len(parts) < 2:
            return None
        return fixed_port(parts[1])
    if len(parts) == 1:
        return fixed_port(parts[0])
    if len(parts) == 2:
        # [host:]port[:secret] makes host:port and port:secret both legal.
        # If the first half is numeric and the second is not, this is the
        # bare-port-plus-secret spelling; otherwise it is host:port.
        if fixed_port(parts[0]) is not None and fixed_port(parts[1]) is None:
            return fixed_port(parts[0])
        return fixed_port(parts[1])
    return fixed_port(parts[1])


def scan_dsl(spec, logical):
    usages = []
    for line_no, line in logical:
        if not (line.startswith("vgate_run ") or line.startswith("vgate_checkpoint ")):
            continue
        for match in HOST_FLAG_RE.finditer(line):
            flag = match.group(1)
            token = next(group for group in match.groups()[1:] if group is not None)
            source = SOURCE_CONSOLE if flag == "--console-tcp" else SOURCE_RELAY
            port = host_token_port(token, source)
            if port is not None:
                usages.append(Usage(spec, port, source, line_no,
                                    "%s %s" % (flag, token)))
    return usages


def eval_const(expr, env, depth=0):
    """Evaluate the small constant subset used by fleet setup hooks."""
    if depth > 12:
        return UNKNOWN
    if not isinstance(expr, ast.AST):
        return expr
    if isinstance(expr, ast.Constant):
        return expr.value
    if isinstance(expr, ast.Name):
        if expr.id in env:
            return eval_const(env[expr.id], env, depth + 1)
        return UNKNOWN
    if isinstance(expr, (ast.Tuple, ast.List)):
        values = [eval_const(item, env, depth + 1) for item in expr.elts]
        if any(value is UNKNOWN for value in values):
            return UNKNOWN
        return tuple(values)
    if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, (ast.USub, ast.UAdd)):
        value = eval_const(expr.operand, env, depth + 1)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return -value if isinstance(expr.op, ast.USub) else value
        return UNKNOWN
    if isinstance(expr, ast.JoinedStr):
        parts = []
        for item in expr.values:
            if isinstance(item, ast.Constant) and isinstance(item.value, str):
                parts.append(item.value)
                continue
            if not isinstance(item, ast.FormattedValue) or item.format_spec is not None:
                return UNKNOWN
            value = eval_const(item.value, env, depth + 1)
            if value is UNKNOWN or item.conversion not in (-1, 97, 114, 115):
                return UNKNOWN
            if item.conversion in (-1, 115):
                parts.append(str(value))
            elif item.conversion == 114:
                parts.append(repr(value))
            else:
                parts.append(ascii(value))
        return "".join(parts)
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Add):
        left = eval_const(expr.left, env, depth + 1)
        right = eval_const(expr.right, env, depth + 1)
        if left is not UNKNOWN and right is not UNKNOWN and type(left) is type(right):
            try:
                return left + right
            except (TypeError, ValueError):
                return UNKNOWN
        return UNKNOWN
    if (isinstance(expr, ast.Call) and dotted_name(expr.func) == "range"
            and not expr.keywords and 1 <= len(expr.args) <= 3):
        values = [eval_const(item, env, depth + 1) for item in expr.args]
        if all(isinstance(value, int) and not isinstance(value, bool) for value in values):
            result = list(range(*values))
            if len(result) <= 512:
                return tuple(result)
        return UNKNOWN
    if isinstance(expr, ast.Call) and len(expr.args) == 1 and not expr.keywords:
        name = dotted_name(expr.func)
        value = eval_const(expr.args[0], env, depth + 1)
        if value is UNKNOWN:
            return UNKNOWN
        if name == "str":
            return str(value)
        if name == "int":
            try:
                return int(value)
            except (TypeError, ValueError):
                return UNKNOWN
    return UNKNOWN


def bind_target(target, value, env):
    if isinstance(target, ast.Name):
        env[target.id] = value
    elif isinstance(target, (ast.Tuple, ast.List)):
        if isinstance(value, (tuple, list)) and len(value) == len(target.elts):
            for item_target, item_value in zip(target.elts, value):
                bind_target(item_target, item_value, env)


def assignment_pairs(target, value):
    if isinstance(target, ast.Name):
        yield target, value
    elif (isinstance(target, (ast.Tuple, ast.List))
          and isinstance(value, (ast.Tuple, ast.List))
          and len(target.elts) == len(value.elts)):
        for item_target, item_value in zip(target.elts, value.elts):
            yield from assignment_pairs(item_target, item_value)


def dotted_name(expr):
    parts = []
    while isinstance(expr, ast.Attribute):
        parts.append(expr.attr)
        expr = expr.value
    if isinstance(expr, ast.Name):
        parts.append(expr.id)
        return ".".join(reversed(parts))
    return ""


def expr_mentions_text(expr, text, env, depth=0, seen=None):
    """True when a constant string containing text is reachable in expr."""
    if depth > 14:
        return False
    if seen is None:
        seen = set()
    marker = id(expr)
    if marker in seen:
        return False
    seen.add(marker)
    if not isinstance(expr, ast.AST):
        return isinstance(expr, str) and text in expr
    if isinstance(expr, ast.Constant):
        return isinstance(expr.value, str) and text in expr.value
    if isinstance(expr, ast.Name) and expr.id in env:
        return expr_mentions_text(env[expr.id], text, env, depth + 1, seen)
    return any(expr_mentions_text(child, text, env, depth + 1, seen)
               for child in ast.iter_child_nodes(expr)
               if isinstance(child, ast.AST))


def sysargv_index(expr):
    if (isinstance(expr, ast.Call) and dotted_name(expr.func) == "int"
            and len(expr.args) == 1):
        return sysargv_index(expr.args[0])
    if not isinstance(expr, ast.Subscript):
        return None
    if dotted_name(expr.value) != "sys.argv":
        return None
    slice_expr = expr.slice
    if isinstance(slice_expr, ast.Constant) and isinstance(slice_expr.value, int):
        return slice_expr.value
    return None


def infer_server_signature(source):
    """Infer how a Python fixture receives its listener port.

    The fleet's fixtures are intentionally simple: either a variable whose
    name contains `port` is assigned sys.argv[N], or argparse declares
    `--port`. Anything cleverer is outside this lint's grammar and will be
    caught only when the runner relay or a direct bind names the fixed port.
    """
    if not LISTENER_CUE_RE.search(source):
        return None
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    positions = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        for target in targets:
            for name_target, value in assignment_pairs(target, node.value):
                index = sysargv_index(value)
                if index is not None and "port" in name_target.id.lower():
                    positions.add(index)
    port_flag = bool(re.search(r"add_argument\(\s*['\"]--port['\"]", source))
    if positions or port_flag:
        return ServerSignature(tuple(sorted(positions)), port_flag)
    return None


class PythonScanner:
    """Small static scanner for the host Python embedded in one spec."""

    def __init__(self, spec, server_files=None, collect_leases=False, scan_spawns=False):
        self.spec = spec
        self.server_files = server_files or {}
        self.collect_leases = collect_leases
        self.scan_spawns = scan_spawns
        self.usages = []
        self.leases = set()

    def scan(self, source, line_base, depth=0):
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return
        self._scan_tree(tree, line_base, depth)

    def _scan_tree(self, tree, line_base, depth):
        env = {}
        self._visit_body(tree.body, env, line_base, depth)
        if depth >= 3:
            return
        # Many setup hooks write their server as a raw string and spawn that
        # generated file. Scan only string constants that both look like a
        # listener and parse as Python; guest scripts and prose never parse.
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
                continue
            embedded = node.value
            if not LISTENER_CUE_RE.search(embedded):
                continue
            try:
                embedded_tree = ast.parse(embedded)
            except SyntaxError:
                continue
            self._scan_tree(embedded_tree, line_base + node.lineno, depth + 1)

    def _visit_body(self, body, env, line_base, depth):
        for node in body:
            self._visit(node, env, line_base, depth)

    def _visit(self, node, env, line_base, depth):
        if isinstance(node, ast.Assign):
            self._visit(node.value, env, line_base, depth)
            value = eval_const(node.value, env)
            if value is UNKNOWN:
                value = node.value
            for target in node.targets:
                bind_target(target, value, env)
            return
        if isinstance(node, ast.AnnAssign) and node.value is not None:
            self._visit(node.value, env, line_base, depth)
            value = eval_const(node.value, env)
            bind_target(node.target, value if value is not UNKNOWN else node.value, env)
            return
        if isinstance(node, ast.For):
            values = eval_const(node.iter, env)
            if (isinstance(values, (tuple, list)) and values
                    and len(values) <= 200):
                for value in values:
                    loop_env = dict(env)
                    bind_target(node.target, value, loop_env)
                    self._visit_body(node.body, loop_env, line_base, depth)
            else:
                loop_env = dict(env)
                self._visit_body(node.body, loop_env, line_base, depth)
            self._visit_body(node.orelse, dict(env), line_base, depth)
            return
        if isinstance(node, ast.If):
            self._visit(node.test, env, line_base, depth)
            self._visit_body(node.body, dict(env), line_base, depth)
            self._visit_body(node.orelse, dict(env), line_base, depth)
            return
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            # Host fixtures commonly bind inside main(). Function arguments
            # stay unknown, but module constants remain visible.
            self._visit_body(node.body, dict(env), line_base, depth)
            return
        if isinstance(node, ast.Call):
            self._inspect_call(node, env, line_base)
        elif isinstance(node, (ast.List, ast.Tuple)):
            self._inspect_list(node, env, line_base)
        for child in ast.iter_child_nodes(node):
            self._visit(child, env, line_base, depth)

    def _record_usage(self, port, source, node, line_base, evidence):
        if port is None:
            return
        self.usages.append(Usage(self.spec, port, source,
                                 line_base + getattr(node, "lineno", 0), evidence))

    def _inspect_call(self, node, env, line_base):
        func = dotted_name(node.func)
        listener_call = (
            func.endswith(".bind") or func == "bind"
            or func.endswith(".create_server") or func == "create_server"
            or func.endswith("HTTPServer") or func.endswith("TCPServer")
        )
        if listener_call and node.args:
            port = self._address_tuple_port(node.args[0], env)
            self._record_usage(port, SOURCE_SETUP, node, line_base,
                               "%s fixed host listener" % func)
        if self.collect_leases and func.endswith("reap_or_refuse") and node.args:
            port = fixed_port(eval_const(node.args[0], env))
            if port is not None:
                self.leases.add(port)

    def _address_tuple_port(self, expr, env):
        if isinstance(expr, (ast.Tuple, ast.List)) and len(expr.elts) >= 2:
            return fixed_port(eval_const(expr.elts[1], env))
        value = eval_const(expr, env)
        if isinstance(value, (tuple, list)) and len(value) >= 2:
            return fixed_port(value[1])
        return None

    def _inspect_list(self, node, env, line_base):
        values = [eval_const(element, env) for element in node.elts]

        if self.collect_leases:
            for index, element in enumerate(node.elts):
                if not expr_mentions_text(element, "port_guard.py", env):
                    continue
                for following in node.elts[index + 1:]:
                    port = fixed_port(eval_const(following, env))
                    if port is not None:
                        self.leases.add(port)
                        break

        for index, element in enumerate(node.elts):
            value = values[index]
            following = values[index + 1] if index + 1 < len(values) else UNKNOWN
            if value == "--console-tcp":
                port = host_token_port(following, SOURCE_CONSOLE)
                self._record_usage(port, SOURCE_CONSOLE, node, line_base,
                                   "--console-tcp %s" % following)
            elif isinstance(value, str) and value.startswith("--console-tcp="):
                token = value.split("=", 1)[1]
                port = host_token_port(token, SOURCE_CONSOLE)
                self._record_usage(port, SOURCE_CONSOLE, node, line_base, value)
            elif value == "--net-tcp-respond-relay":
                port = host_token_port(following, SOURCE_RELAY)
                self._record_usage(port, SOURCE_RELAY, node, line_base,
                                   "--net-tcp-respond-relay %s" % following)
            elif isinstance(value, str) and value.startswith("--net-tcp-respond-relay="):
                token = value.split("=", 1)[1]
                port = host_token_port(token, SOURCE_RELAY)
                self._record_usage(port, SOURCE_RELAY, node, line_base, value)
            elif value == "--listen":
                port = host_token_port(following, SOURCE_SETUP)
                self._record_usage(port, SOURCE_SETUP, node, line_base,
                                   "--listen %s" % following)
            elif isinstance(value, str) and value.startswith("--listen="):
                port = host_token_port(value.split("=", 1)[1], SOURCE_SETUP)
                self._record_usage(port, SOURCE_SETUP, node, line_base, value)
            elif value == "--port" and self._argv_looks_like_server(node, env):
                port = fixed_port(following)
                self._record_usage(port, SOURCE_SETUP, node, line_base,
                                   "--port %s" % following)
            elif (isinstance(value, str) and value.startswith("--port=")
                  and self._argv_looks_like_server(node, env)):
                port = fixed_port(value.split("=", 1)[1])
                self._record_usage(port, SOURCE_SETUP, node, line_base, value)

        if not self.scan_spawns:
            return
        for basename, signature in self.server_files.items():
            script_index = None
            for index, element in enumerate(node.elts):
                if expr_mentions_text(element, basename, env):
                    script_index = index
                    break
            if script_index is None:
                continue
            for position in signature.positions:
                arg_index = script_index + position
                if arg_index >= len(values):
                    continue
                port = fixed_port(values[arg_index])
                self._record_usage(port, SOURCE_SETUP, node, line_base,
                                   "%s sys.argv[%d] listener port" % (basename, position))

    def _argv_looks_like_server(self, node, env):
        values = [eval_const(element, env) for element in node.elts]
        if "--host" in values:
            return True
        return any(expr_mentions_text(element, ".py", env) for element in node.elts)


def scan_spec(path):
    path = Path(path)
    spec = path.name[:-5] if path.name.endswith(".spec") else path.stem
    logical, heredocs = parse_spec(path)
    usages = scan_dsl(spec, logical)
    leases = set()

    server_files = {}
    for heredoc in heredocs:
        if heredoc.kind != "file" or not heredoc.name.endswith(".py"):
            continue
        signature = infer_server_signature(heredoc.body)
        if signature is not None:
            server_files[os.path.basename(heredoc.name)] = signature

    for heredoc in heredocs:
        is_setup = heredoc.kind == "setup"
        scanner = PythonScanner(
            spec,
            server_files=server_files if is_setup else {},
            collect_leases=is_setup,
            scan_spawns=is_setup,
        )
        scanner.scan(heredoc.body, heredoc.opener_line)
        usages.extend(scanner.usages)
        leases.update(scanner.leases)

    primary = {}
    for usage in usages:
        key = (usage.port, usage.source)
        if key not in primary or usage.line < primary[key].line:
            primary[key] = usage
    return SpecScan(list(primary.values()), leases)


def primary_usages(scan):
    by_port = {}
    for usage in scan.usages:
        current = by_port.get(usage.port)
        if current is None or SOURCE_PRECEDENCE[usage.source] < SOURCE_PRECEDENCE[current.source]:
            by_port[usage.port] = usage
    return by_port


def scan_fleet(spec_dir):
    spec_dir = Path(spec_dir)
    scans = {}
    for path in sorted(spec_dir.glob("*.spec"), key=lambda item: item.name):
        scans[path.name[:-5]] = scan_spec(path)

    findings = []
    for spec in sorted(scans):
        scan = scans[spec]
        primary = primary_usages(scan)
        for port in sorted(primary):
            if port in scan.leases:
                continue
            usage = primary[port]
            kind = UNLEASED_KIND_PREFIX + usage.source
            findings.append(Finding(
                spec, port, kind, usage.line,
                "fixed host listener (%s) has no port_guard lease: %s"
                % (usage.source, usage.evidence),
            ))

    ports = {}
    for spec in sorted(scans):
        for port, usage in primary_usages(scans[spec]).items():
            ports.setdefault(port, {})[spec] = usage
    for port in sorted(ports):
        specs = sorted(ports[port])
        if len(specs) < 2:
            continue
        for spec in specs:
            others = [other for other in specs if other != spec]
            usage = ports[port][spec]
            findings.append(Finding(
                spec, port, DUPLICATE_KIND, usage.line,
                "fixed host listener port also used by %s" % ", ".join(others),
            ))
    return sorted(findings, key=lambda item: item.key), scans


def read_baseline(path):
    path = Path(path)
    rows = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as error:
        raise ValueError("cannot read baseline %s: %s" % (path, error))
    saw_header = False
    for lineno, line in enumerate(lines, 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        fields = line.split("\t")
        if not saw_header:
            saw_header = True
            if fields[:3] == ["spec", "port", "kind"]:
                continue
        if len(fields) < 3:
            raise ValueError("%s:%d: baseline row has fewer than spec/port/kind fields" % (path, lineno))
        spec, port_text, kind = fields[:3]
        port = fixed_port(port_text)
        if not spec or port is None or kind not in BASELINE_KINDS:
            raise ValueError("%s:%d: malformed baseline key %r/%r/%r" % (path, lineno, spec, port_text, kind))
        if len(fields) < 4 or not fields[3].strip():
            raise ValueError("%s:%d: baseline row has no stated reason" % (path, lineno))
        key = (spec, port, kind)
        if key in rows:
            raise ValueError("%s:%d: duplicate baseline key %s/%d/%s" % (path, lineno, spec, port, kind))
        rows[key] = fields[3] if len(fields) > 3 else ""
    return rows


def baseline_rows(findings):
    rows = []
    for finding in sorted(findings, key=lambda item: item.key):
        rows.append("%s\t%d\t%s\t%s" % (
            finding.spec, finding.port, finding.kind,
            "pre-M226d fixed host listener; migrate this lane to port_guard",
        ))
    return rows


def build_arg_parser():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--spec-dir", default=str(DEFAULT_SPEC_DIR),
                        help="directory of .spec files (default: the real fleet)")
    parser.add_argument("--baseline", default=str(DEFAULT_BASELINE),
                        help="ratchet baseline TSV")
    parser.add_argument("--print-baseline", action="store_true",
                        help="print the current findings as baseline rows and exit")
    return parser


def main(argv=None):
    args = build_arg_parser().parse_args(argv)
    spec_dir = Path(args.spec_dir)
    if not spec_dir.is_dir():
        sys.stderr.write("spec-lint: no spec dir %s\n" % spec_dir)
        return 2
    try:
        findings, _ = scan_fleet(spec_dir)
    except OSError as error:
        sys.stderr.write("spec-lint: scan failed: %s\n" % error)
        return 2

    if args.print_baseline:
        print("spec\tport\tkind\treason")
        for row in baseline_rows(findings):
            print(row)
        return 0

    try:
        baseline = read_baseline(args.baseline)
    except ValueError as error:
        sys.stderr.write("spec-lint: %s\n" % error)
        return 2

    baseline_keys = set(baseline)
    new = [finding for finding in findings if finding.key not in baseline_keys]
    spec_count = len(list(spec_dir.glob('*.spec')))
    print("spec-lint: %d spec(s); %d finding(s), %d baseline entries, %d new"
          % (spec_count, len(findings), len(baseline), len(new)))
    for finding in new:
        print("spec-lint: NEW %s %s port=%d line=%d — %s"
              % (finding.spec, finding.kind, finding.port,
                 finding.line, finding.detail))
    if not new:
        print("spec-lint: OK — no fixed host-listener finding outside the baseline")
        return 0
    print("spec-lint: FAIL — lease the lane through tools/lib/port_guard.py, "
          "choose a fresh port, or extend spec-lint-baseline.tsv with a stated reason")
    return 1


if __name__ == "__main__":
    sys.exit(main())
