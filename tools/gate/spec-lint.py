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

Soundness model (M226d re-review): bash and Python are not generally
analyzable, so this lint does not pretend that every legal spelling can be
understood. It recognizes a deliberately small execution subset precisely:
literal `vgate_run`/`vgate_checkpoint` argv after shell tokenization, and
straight-line/constant-control-flow Python in which listener construction,
child argv, and lease enforcement are statically bound. In that subset inert
data and provably uncalled code are not evidence, while reachable fixed TCP
listeners are exact findings.

Any listener-capable execution outside that subset is **opaque**, never
silently safe: examples include shell expansion in listener-carrying argv,
dynamic heredoc Python, indirect or mutated child argv, dynamic code
execution, unknown socket/constructor flow, indirect threading/constructors,
and listener ports drawn from the environment. An opaque finding is a stable
`opaque-*` row at port 0 whose fingerprint pins the opaque source unit. It
means "the lint cannot prove the fixed-port surface here", not "there is no
listener". Malformed input that prevents even that classification remains a
loud ScanError.

A lease suppresses an exact lane only when the scanner proves that the real
`tools/lib/port_guard.py` CLI or in-process API is executed with failure
enforcement preserved (`check_call`/`check_output`, `run(..., check=true)`,
or `reap_or_refuse` raising out of the hook). Lease-shaped data, unchecked
spawns, wrong paths/modules, dead branches, and shell spellings such as
`|| true` never suppress a lane.

The ratchet uses baseline schema v2: `(spec, port, kind, fingerprint)`, with
`-` as the fingerprint for exact fixed-port rows. Exact rows remain the
migration worklist. Opaque rows content-pin today's unavoidable opaque units
so that editing one cannot invisibly expand the accepted surface. Every
baseline row must match a current finding; stale rows fail rather than
pre-authorizing a future violation.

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
import shlex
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

LISTENER_CUE_RE = re.compile(r"\.bind\s*\(|HTTPServer|TCPServer|create_server")
PORT_RE = re.compile(r"^[0-9]{1,5}$")
UNKNOWN = object()


class SysExecutable:
    def __str__(self):
        return sys.executable


SYS_EXECUTABLE = SysExecutable()


class ScanError(Exception):
    pass


@dataclass(frozen=True)
class Heredoc:
    kind: str
    name: str
    body: str
    opener_line: int


@dataclass(frozen=True)
class ShellToken:
    text: str
    dynamic: bool = False
    operator: bool = False


@dataclass(frozen=True)
class ShellCommand:
    words: tuple
    line: int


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


@dataclass(frozen=True)
class ServerFile:
    source: str
    signature: ServerSignature


@dataclass(frozen=True)
class SocketValue:
    kind: str


@dataclass(frozen=True)
class OpenFileValue:
    path_expr: ast.AST


@dataclass
class FunctionValue:
    node: ast.AST
    env: dict


@dataclass(frozen=True)
class ArgvPart:
    value: object
    expr: ast.AST = None
    dynamic: bool = False


@dataclass
class SpecScan:
    usages: list
    leases: set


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
        # VMRunner parses a numeric first field as port:secret; only a
        # non-numeric first field makes the second field host:port.
        if fixed_port(parts[0]) is not None:
            return fixed_port(parts[0])
        return fixed_port(parts[1])
    return fixed_port(parts[1])


def ansi_c_unescape(text):
    out = []
    i = 0
    escapes = {
        "a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b",
        "f": "\f", "n": "\n", "r": "\r", "t": "\t",
        "v": "\v", "\\": "\\", "'": "'", '"': '"', "?": "?",
    }
    while i < len(text):
        if text[i] != "\\":
            out.append(text[i])
            i += 1
            continue
        i += 1
        if i >= len(text):
            out.append("\\")
            break
        c = text[i]
        i += 1
        if c in escapes:
            out.append(escapes[c])
        elif c == "x":
            digits = ""
            while i < len(text) and len(digits) < 2 and text[i] in "0123456789abcdefABCDEF":
                digits += text[i]
                i += 1
            out.append(chr(int(digits, 16)) if digits else "x")
        elif c in ("u", "U"):
            width = 4 if c == "u" else 8
            digits = text[i:i + width]
            if len(digits) == width and all(ch in "0123456789abcdefABCDEF" for ch in digits):
                out.append(chr(int(digits, 16)))
                i += width
            else:
                out.append(c)
        elif c in "01234567":
            digits = c
            while i < len(text) and len(digits) < 3 and text[i] in "01234567":
                digits += text[i]
                i += 1
            out.append(chr(int(digits, 8)))
        elif c == "c" and i < len(text):
            out.append(chr(ord(text[i].upper()) & 0x1f))
            i += 1
        else:
            out.append(c)
    return "".join(out)


def consume_command_substitution(text, start):
    depth = 0
    i = start + 1
    quote = None
    while i < len(text):
        c = text[i]
        if quote == "'":
            if c == "'":
                quote = None
        elif quote == '"':
            if c == "\\":
                i += 1
            elif c == '"':
                quote = None
        else:
            if c == "'":
                quote = c
            elif c == '"':
                quote = c
            elif c == "\\":
                i += 1
            elif c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    return i + 1
        i += 1
    return len(text)


def shell_tokenize(text, line_no, spec):
    tokens = []
    buf = []
    dynamic = False
    word_open = False

    def flush():
        nonlocal buf, dynamic, word_open
        if word_open or buf:
            tokens.append(ShellToken("".join(buf), dynamic, False))
        buf = []
        dynamic = False
        word_open = False

    def operator(op):
        flush()
        tokens.append(ShellToken(op, False, True))

    i = 0
    while i < len(text):
        c = text[i]
        if c.isspace():
            flush()
            i += 1
            continue
        if c == "#" and not word_open and not buf:
            break
        if c in ";&|()":
            if c in "&|" and i + 1 < len(text) and text[i + 1] == c:
                operator(c + c)
                i += 2
            else:
                operator(c)
                i += 1
            continue
        word_open = True
        if c == "\\":
            if i + 1 < len(text) and text[i + 1] == "\n":
                i += 2
            elif i + 1 < len(text):
                buf.append(text[i + 1])
                i += 2
            else:
                i += 1
            continue
        if c == "'":
            end = text.find("'", i + 1)
            if end < 0:
                raise ScanError("%s:%d: unterminated single quote" % (spec, line_no))
            buf.append(text[i + 1:end])
            i = end + 1
            continue
        if c == '"':
            i += 1
            closed = False
            while i < len(text):
                c = text[i]
                if c == '"':
                    closed = True
                    i += 1
                    break
                if c == "\\" and i + 1 < len(text) and text[i + 1] in '$`"\\\n':
                    buf.append(text[i + 1])
                    i += 2
                    continue
                if c in "$`":
                    dynamic = True
                buf.append(c)
                i += 1
            if not closed:
                raise ScanError("%s:%d: unterminated double quote" % (spec, line_no))
            continue
        if c == "$" and i + 1 < len(text) and text[i + 1] == "'":
            end = i + 2
            escaped = False
            content = []
            closed = False
            while end < len(text):
                ch = text[end]
                if escaped:
                    content.append("\\" + ch)
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == "'":
                    closed = True
                    break
                else:
                    content.append(ch)
                end += 1
            if not closed:
                raise ScanError("%s:%d: unterminated ANSI-C quote" % (spec, line_no))
            buf.append(ansi_c_unescape("".join(content)))
            i = end + 1
            continue
        if c == "$" and i + 1 < len(text) and text[i + 1] == "(":
            end = consume_command_substitution(text, i + 1)
            dynamic = True
            buf.append("$()")
            i = end
            continue
        if c in "$`":
            dynamic = True
        buf.append(c)
        i += 1
    flush()
    return tokens


def shell_commands(logical, spec):
    commands = []
    separators = {";", "&", "&&", "|", "||", "(", ")"}
    control_breaks = {"then", "do", "else", "elif"}
    for line_no, line in logical:
        tokens = shell_tokenize(line, line_no, spec)
        current = []
        for token in tokens:
            if token.operator and token.text in separators:
                if current:
                    commands.append(ShellCommand(tuple(current), line_no))
                    current = []
                continue
            if not token.operator and token.text in control_breaks:
                if current:
                    commands.append(ShellCommand(tuple(current), line_no))
                    current = []
                continue
            current.append(token)
        if current:
            commands.append(ShellCommand(tuple(current), line_no))
    for command in commands:
        if command.words and command.words[0].text in {"eval", "source", "."}:
            raise ScanError(
                "%s:%d: %s can hide vgate commands from the static shell scan"
                % (spec, command.line, command.words[0].text))
    return commands


def heredoc_operator(line):
    quote = None
    escaped = False
    i = 0
    while i < len(line) - 1:
        c = line[i]
        if escaped:
            escaped = False
        elif c == "\\" and quote != "'":
            escaped = True
        elif quote is not None:
            if c == quote:
                quote = None
        elif c in "'\"":
            quote = c
        elif c == "#" and (i == 0 or line[i - 1].isspace() or line[i - 1] in ";&|()"):
            break
        elif c == "<" and line[i + 1] == "<":
            match = re.match(r"<<(-?)\s*(?:'([^']+)'|\"([^\"]+)\"|([^\s;|&]+))(\s*(?:#.*)?)$", line[i:])
            if not match:
                return (i, None, False, True)
            delimiter = match.group(2) or match.group(3) or match.group(4)
            return (i, delimiter, bool(match.group(1)), False)
        i += 1
    return None


def shell_open_quote(text):
    quote = None
    escaped = False
    i = 0
    while i < len(text):
        c = text[i]
        if quote == "single":
            if c == "'":
                quote = None
        elif quote == "ansi":
            if escaped:
                escaped = False
            elif c == "\\":
                escaped = True
            elif c == "'":
                quote = None
        elif quote == "double":
            if escaped:
                escaped = False
            elif c == "\\":
                escaped = True
            elif c == '"':
                quote = None
        else:
            if c == "#" and (i == 0 or text[i - 1] == "\n" or text[i - 1].isspace()):
                end = text.find("\n", i)
                if end < 0:
                    break
                i = end
            elif c == "$" and i + 1 < len(text) and text[i + 1] == "'":
                quote = "ansi"
                i += 1
            elif c == "'":
                quote = "single"
            elif c == '"':
                quote = "double"
            elif c == "\\" and i + 1 < len(text) and text[i + 1] == "\n":
                i += 1
        i += 1
    return quote


def parse_spec(path):
    """Split one spec into shell commands and heredoc bodies."""
    spec = Path(path).name
    raw = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    logical = []
    heredocs = []
    pending = ""
    pending_line = None
    i = 0
    while i < len(raw):
        line = raw[i]
        lineno = i + 1
        op = heredoc_operator(line)
        if op is not None and not pending:
            op_pos, delimiter, strip_tabs, malformed = op
            if malformed or delimiter is None or "$" in delimiter or "`" in delimiter:
                raise ScanError("%s:%d: unsupported heredoc redirection" % (spec, lineno))
            body = []
            i += 1
            closed = False
            while i < len(raw):
                candidate = raw[i]
                if strip_tabs:
                    candidate = candidate.lstrip("\t")
                if candidate == delimiter:
                    closed = True
                    break
                body.append(raw[i])
                i += 1
            if not closed:
                raise ScanError("%s:%d: unterminated heredoc %s" % (spec, lineno, delimiter))
            i += 1
            prefix = line[:op_pos]
            try:
                words = [token for token in shell_tokenize(prefix, lineno, spec) if not token.operator]
            except ScanError:
                raise
            kind = "other"
            name = "other-%d" % len(heredocs)
            if words and words[0].text == "vgate_file":
                kind = "file"
                name = words[1].text if len(words) > 1 else name
            elif words and words[0].text == "vgate_setup_python":
                kind = "setup"
                name = "setup-%d" % len([h for h in heredocs if h.kind == "setup"])
            elif words and words[0].text == "vgate_assert" and len(words) > 2:
                kind = "assert"
                name = "assert-%s-%s" % (words[1].text, words[2].text)
            heredocs.append(Heredoc(kind, name, "\n".join(body) + "\n", lineno))
            continue
        candidate = (pending + "\n" + line) if pending else line
        if pending_line is None:
            pending_line = lineno
        if shell_open_quote(candidate) or candidate.rstrip().endswith("\\"):
            pending = candidate
        else:
            logical.append((pending_line, candidate))
            pending = ""
            pending_line = None
        i += 1
    if pending:
        logical.append((pending_line or len(raw), pending))
    return shell_commands(logical, spec), heredocs


def scan_dsl(spec, commands):
    usages = []
    for command in commands:
        words = command.words
        if not words or words[0].text not in {"vgate_run", "vgate_checkpoint"}:
            continue
        for index, word in enumerate(words):
            if word.text not in {"--console-tcp", "--net-tcp-respond-relay"}:
                continue
            if index + 1 >= len(words):
                continue
            target = words[index + 1]
            flag = word.text
            source = SOURCE_CONSOLE if flag == "--console-tcp" else SOURCE_RELAY
            if target.dynamic:
                raise ScanError(
                    "%s:%d: %s port comes from shell expansion; use a literal fixed port or port 0"
                    % (spec, command.line, flag))
            port = host_token_port(target.text, source)
            if port is not None:
                usages.append(Usage(spec, port, source, command.line,
                                    "%s %s" % (flag, target.text)))
    return usages


def dotted_name(expr):
    parts = []
    while isinstance(expr, ast.Attribute):
        parts.append(expr.attr)
        expr = expr.value
    if isinstance(expr, ast.Name):
        parts.append(expr.id)
        return ".".join(reversed(parts))
    return ""


def socket_constructor_value(node, env):
    kind = "tcp"
    type_expr = None
    if len(node.args) >= 2:
        type_expr = node.args[1]
    for keyword in node.keywords:
        if keyword.arg == "type":
            type_expr = keyword.value
    if type_expr is not None:
        name = dotted_name(type_expr)
        value = eval_const(type_expr, env)
        if name.endswith("SOCK_DGRAM") or value == 2:
            kind = "udp"
        elif not (name.endswith("SOCK_STREAM") or value == 1):
            kind = "unknown"
    return SocketValue(kind)


def eval_const(expr, env, depth=0):
    """Evaluate the small constant subset used by fleet setup hooks."""
    if depth > 16:
        return UNKNOWN
    if not isinstance(expr, ast.AST):
        return expr
    if isinstance(expr, ast.Constant):
        return expr.value
    if isinstance(expr, ast.Name):
        if expr.id in env:
            return eval_const(env[expr.id], env, depth + 1)
        return UNKNOWN
    if isinstance(expr, ast.Attribute):
        name = dotted_name(expr)
        if name == "sys.executable":
            return SYS_EXECUTABLE
        if name == "sys.argv":
            return env.get("__spec_lint_sys_argv__", UNKNOWN)
        if name in {"socket.SOCK_DGRAM", "SOCK_DGRAM"}:
            return 2
        if name in {"socket.SOCK_STREAM", "SOCK_STREAM"}:
            return 1
        return UNKNOWN
    if isinstance(expr, ast.Subscript):
        if dotted_name(expr.value) == "sys.argv":
            argv = env.get("__spec_lint_sys_argv__", UNKNOWN)
            index = eval_const(expr.slice, env, depth + 1)
            if isinstance(argv, (tuple, list)) and isinstance(index, int) and 0 <= index < len(argv):
                return argv[index]
        container = eval_const(expr.value, env, depth + 1)
        index = eval_const(expr.slice, env, depth + 1)
        if isinstance(container, (tuple, list)) and isinstance(index, int) and 0 <= index < len(container):
            return container[index]
        if isinstance(container, dict) and index is not UNKNOWN:
            return container.get(index, UNKNOWN)
        return UNKNOWN
    if isinstance(expr, (ast.Tuple, ast.List)):
        return tuple(eval_const(item, env, depth + 1) for item in expr.elts)
    if isinstance(expr, ast.Dict):
        keys = [eval_const(item, env, depth + 1) for item in expr.keys]
        values = [eval_const(item, env, depth + 1) for item in expr.values]
        if any(item is UNKNOWN for item in keys + values):
            return UNKNOWN
        return dict(zip(keys, values))
    if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, (ast.USub, ast.UAdd, ast.Not)):
        value = eval_const(expr.operand, env, depth + 1)
        if isinstance(expr.op, ast.Not) and value is not UNKNOWN:
            return not value
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return -value if isinstance(expr.op, ast.USub) else value
        return UNKNOWN
    if isinstance(expr, ast.Lambda):
        return FunctionValue(expr, dict(env))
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
        if left is not UNKNOWN and right is not UNKNOWN:
            if type(left) is type(right) or (isinstance(left, (tuple, list)) and isinstance(right, (tuple, list))):
                try:
                    return left + right
                except (TypeError, ValueError):
                    return UNKNOWN
        return UNKNOWN
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Mod):
        left = eval_const(expr.left, env, depth + 1)
        right = eval_const(expr.right, env, depth + 1)
        if isinstance(left, str) and right is not UNKNOWN:
            try:
                return left % right
            except (TypeError, ValueError):
                return UNKNOWN
        return UNKNOWN
    if isinstance(expr, ast.IfExp):
        test = eval_const(expr.test, env, depth + 1)
        if test is UNKNOWN:
            return UNKNOWN
        return eval_const(expr.body if test else expr.orelse, env, depth + 1)
    if isinstance(expr, ast.Compare) and len(expr.ops) == 1 and len(expr.comparators) == 1:
        left = eval_const(expr.left, env, depth + 1)
        right = eval_const(expr.comparators[0], env, depth + 1)
        if left is UNKNOWN or right is UNKNOWN:
            return UNKNOWN
        try:
            if isinstance(expr.ops[0], ast.Eq):
                return left == right
            if isinstance(expr.ops[0], ast.NotEq):
                return left != right
            if isinstance(expr.ops[0], ast.Lt):
                return left < right
            if isinstance(expr.ops[0], ast.LtE):
                return left <= right
            if isinstance(expr.ops[0], ast.Gt):
                return left > right
            if isinstance(expr.ops[0], ast.GtE):
                return left >= right
        except TypeError:
            return UNKNOWN
        return UNKNOWN
    if isinstance(expr, ast.Call):
        name = dotted_name(expr.func)
        if name in {"socket.socket", "socket"}:
            return socket_constructor_value(expr, env)
        if name in {"os.path.join", "posixpath.join", "ntpath.join"} and expr.args:
            parts = [eval_const(item, env, depth + 1) for item in expr.args]
            if all(isinstance(item, str) for item in parts):
                return os.path.join(*parts)
            return UNKNOWN
        if (name == "range" and not expr.keywords and 1 <= len(expr.args) <= 3):
            values = [eval_const(item, env, depth + 1) for item in expr.args]
            if all(isinstance(value, int) and not isinstance(value, bool) for value in values):
                result = list(range(*values))
                if len(result) <= 512:
                    return tuple(result)
            return UNKNOWN
        if len(expr.args) == 1 and not expr.keywords:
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
    elif isinstance(target, ast.Starred):
        bind_target(target.value, value, env)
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
    """Infer how a Python fixture receives its listener port."""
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
    return ServerSignature(tuple(sorted(positions)), port_flag)


def resolve_ast(expr, env, depth=0):
    if depth > 12:
        return expr
    if isinstance(expr, ast.Name) and expr.id in env and isinstance(env[expr.id], ast.AST):
        return resolve_ast(env[expr.id], env, depth + 1)
    return expr


def path_basename(expr, env, depth=0):
    if depth > 12 or expr is None:
        return None
    expr = resolve_ast(expr, env)
    if not isinstance(expr, ast.AST):
        if isinstance(expr, str):
            return os.path.basename(expr)
        return None
    if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
        return os.path.basename(expr.value)
    if isinstance(expr, ast.Name) and expr.id in env:
        return path_basename(env[expr.id], env, depth + 1)
    if isinstance(expr, ast.Call):
        name = dotted_name(expr.func)
        if name in {"os.path.join", "posixpath.join", "ntpath.join"} and expr.args:
            return path_basename(expr.args[-1], env, depth + 1)
        if name in {"pathlib.Path", "pathlib.PurePath", "Path", "str"} and expr.args:
            return path_basename(expr.args[0], env, depth + 1)
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Div):
        return path_basename(expr.right, env, depth + 1)
    value = eval_const(expr, env)
    if isinstance(value, str):
        return os.path.basename(value)
    return None


def eval_shell_string(expr, env, depth=0):
    if depth > 10:
        return None
    expr = resolve_ast(expr, env)
    value = eval_const(expr, env)
    if isinstance(value, str):
        return value
    if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
        return expr.value
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Add):
        left = eval_shell_string(expr.left, env, depth + 1)
        right = eval_shell_string(expr.right, env, depth + 1)
        if left is not None and right is not None:
            return left + right
        return None
    if isinstance(expr, ast.JoinedStr):
        pieces = []
        for item in expr.values:
            if isinstance(item, ast.Constant) and isinstance(item.value, str):
                pieces.append(item.value)
                continue
            if not isinstance(item, ast.FormattedValue) or item.format_spec is not None:
                return None
            item_value = eval_const(item.value, env)
            if item_value is SYS_EXECUTABLE:
                pieces.append(sys.executable)
            elif item_value is not UNKNOWN:
                pieces.append(str(item_value))
            else:
                basename = path_basename(item.value, env)
                if basename is None:
                    return None
                pieces.append(basename)
        return "".join(pieces)
    return None


def argv_parts(expr, env, depth=0):
    if depth > 12:
        return []
    resolved = resolve_ast(expr, env)
    if isinstance(resolved, (ast.List, ast.Tuple)):
        return [ArgvPart(eval_const(item, env), item, eval_const(item, env) is UNKNOWN)
                for item in resolved.elts]
    if isinstance(resolved, ast.BinOp) and isinstance(resolved.op, ast.Add):
        left = argv_parts(resolved.left, env, depth + 1)
        right = argv_parts(resolved.right, env, depth + 1)
        if left or right:
            return left + right
    if isinstance(resolved, ast.Name) and resolved.id in env:
        value = env[resolved.id]
        if isinstance(value, ast.AST) and value is not resolved:
            return argv_parts(value, env, depth + 1)
        if isinstance(value, (tuple, list)):
            return [ArgvPart(item, None, item is UNKNOWN) for item in value]
    value = eval_const(expr, env)
    if isinstance(value, (tuple, list)):
        return [ArgvPart(item, None, item is UNKNOWN) for item in value]
    return []


def argv_text(part):
    value = part.value
    if value is SYS_EXECUTABLE:
        return "python"
    if isinstance(value, str):
        return value
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    return None


def argv_basename(part, env):
    text = argv_text(part)
    if isinstance(text, str) and text:
        return os.path.basename(text)
    if part.expr is not None:
        return path_basename(part.expr, env)
    return None


def is_python_argv(part):
    text = argv_text(part)
    if part.value is SYS_EXECUTABLE:
        return True
    if part.expr is not None and dotted_name(resolve_ast(part.expr, {})) == "sys.executable":
        return True
    return isinstance(text, str) and os.path.basename(text).startswith("python")


def subprocess_name(func):
    leaf = func.rsplit(".", 1)[-1].lower()
    if leaf in {"popen", "run", "call", "check_call", "check_output"}:
        return leaf
    return ""


def enforced_subprocess(func, node, env):
    leaf = subprocess_name(func)
    if leaf in {"check_call", "check_output"}:
        return True
    if leaf != "run":
        return False
    for keyword in node.keywords:
        if keyword.arg == "check":
            value = eval_const(keyword.value, env)
            return value is not UNKNOWN and bool(value)
    return False


def keyword_truth(node, env, name):
    for keyword in node.keywords:
        if keyword.arg == name:
            return eval_const(keyword.value, env) is True
    return False


def bound_names(nodes):
    names = set()

    def target(target_node):
        if isinstance(target_node, ast.Name):
            names.add(target_node.id)
        elif isinstance(target_node, ast.Starred):
            target(target_node.value)
        elif isinstance(target_node, (ast.Tuple, ast.List)):
            for item in target_node.elts:
                target(item)

    def visit(node):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
            return
        if isinstance(node, ast.Assign):
            for item in node.targets:
                target(item)
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
            target(node.target)
        elif isinstance(node, (ast.For, ast.AsyncFor)):
            target(node.target)
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                if item.optional_vars is not None:
                    target(item.optional_vars)
        elif isinstance(node, ast.NamedExpr):
            target(node.target)
        for child in ast.iter_child_nodes(node):
            if child is not node:
                visit(child)

    for node in nodes:
        visit(node)
    return names


def invalidate_bindings(env, nodes):
    for name in bound_names(nodes):
        env[name] = UNKNOWN


class PythonScanner:
    """Small execution-oriented static scanner for host Python in one spec."""

    def __init__(self, spec, server_files=None, collect_leases=False, depth=0):
        self.spec = spec
        self.server_files = server_files if server_files is not None else {}
        self.collect_leases = collect_leases
        self.depth = depth
        self.usages = []
        self.leases = set()
        self.socket_binds = []
        self.socket_listens = set()
        self._reported_socket_binds = set()

    def scan(self, source, line_base, argv_values=None):
        try:
            tree = ast.parse(source)
        except SyntaxError as error:
            raise ScanError("%s:%d: unsupported Python in vgate hook: %s"
                            % (self.spec, line_base, error))
        env = {"__name__": "__main__"}
        if argv_values is not None:
            env["__spec_lint_sys_argv__"] = tuple(argv_values)
        self._exec_body(tree.body, env, line_base)
        self._finish_socket_listeners(line_base)

    def _finish_socket_listeners(self, line_base):
        for key, port, node, evidence in self.socket_binds:
            if key not in self.socket_listens:
                continue
            marker = (key, port, getattr(node, "lineno", 0))
            if marker in self._reported_socket_binds:
                continue
            self._reported_socket_binds.add(marker)
            self._record_usage(port, SOURCE_SETUP, node, line_base, evidence)

    def _exec_body(self, body, env, line_base):
        for node in body:
            if not self._exec_stmt(node, env, line_base):
                return False
        return True

    def _exec_stmt(self, node, env, line_base):
        if isinstance(node, ast.Expr):
            self._exec_expr(node.value, env, line_base)
            if isinstance(node.value, ast.Call) and dotted_name(node.value.func) in {"sys.exit", "os._exit", "exit", "quit"}:
                return False
            return True
        if isinstance(node, ast.Assign):
            self._exec_expr(node.value, env, line_base)
            destructuring = any(isinstance(target, (ast.Tuple, ast.List)) for target in node.targets)
            if isinstance(node.value, (ast.List, ast.Tuple, ast.BinOp)) and not destructuring:
                value = node.value
            else:
                value = eval_const(node.value, env)
                if value is UNKNOWN:
                    value = node.value
            for target in node.targets:
                bind_target(target, value, env)
            return True
        if isinstance(node, ast.AnnAssign):
            if node.value is not None:
                self._exec_expr(node.value, env, line_base)
                value = eval_const(node.value, env)
                bind_target(node.target, value if value is not UNKNOWN else node.value, env)
            return True
        if isinstance(node, ast.AugAssign):
            self._exec_expr(node.value, env, line_base)
            return True
        if isinstance(node, ast.For):
            self._exec_expr(node.iter, env, line_base)
            values = eval_const(node.iter, env)
            if isinstance(values, (tuple, list)) and len(values) <= 200:
                if not values:
                    return True
                for value in values:
                    loop_env = dict(env)
                    bind_target(node.target, value, loop_env)
                    self._exec_body(node.body, loop_env, line_base)
            else:
                loop_env = dict(env)
                bind_target(node.target, UNKNOWN, loop_env)
                self._exec_body(node.body, loop_env, line_base)
            self._exec_body(node.orelse, dict(env), line_base)
            invalidate_bindings(env, node.body)
            return True
        if isinstance(node, ast.While):
            test = eval_const(node.test, env)
            if test is not False:
                self._exec_body(node.body, dict(env), line_base)
            self._exec_body(node.orelse, dict(env), line_base)
            invalidate_bindings(env, node.body)
            return True
        if isinstance(node, ast.If):
            self._exec_expr(node.test, env, line_base)
            test = eval_const(node.test, env)
            if test is True:
                return self._exec_body(node.body, env, line_base)
            if test is False:
                return self._exec_body(node.orelse, env, line_base)
            body_env = dict(env)
            else_env = dict(env)
            self._exec_body(node.body, body_env, line_base)
            self._exec_body(node.orelse, else_env, line_base)
            invalidate_bindings(env, node.body)
            invalidate_bindings(env, node.orelse)
            return True
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            env[node.name] = FunctionValue(node, dict(env))
            return True
        if isinstance(node, ast.ClassDef):
            for expression in list(node.bases) + list(node.decorator_list):
                self._exec_expr(expression, env, line_base)
            for keyword in node.keywords:
                self._exec_expr(keyword.value, env, line_base)
            self._exec_body(node.body, dict(env), line_base)
            return True
        if isinstance(node, ast.Try):
            self._exec_body(node.body, dict(env), line_base)
            for handler in node.handlers:
                self._exec_body(handler.body, dict(env), line_base)
            self._exec_body(node.orelse, dict(env), line_base)
            self._exec_body(node.finalbody, dict(env), line_base)
            return True
        if isinstance(node, ast.With):
            for item in node.items:
                self._exec_expr(item.context_expr, env, line_base)
                if item.optional_vars is not None:
                    value = eval_const(item.context_expr, env)
                    if (value is UNKNOWN and isinstance(item.context_expr, ast.Call)
                            and dotted_name(item.context_expr.func) in {"open", "io.open"}
                            and item.context_expr.args):
                        value = OpenFileValue(item.context_expr.args[0])
                    bind_target(item.optional_vars, value, env)
            self._exec_body(node.body, env, line_base)
            return True
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.Pass, ast.Break, ast.Continue, ast.Global, ast.Nonlocal)):
            return True
        if isinstance(node, (ast.Return, ast.Raise)):
            if isinstance(node, ast.Return) and node.value is not None:
                self._exec_expr(node.value, env, line_base)
            if isinstance(node, ast.Raise) and node.exc is not None:
                self._exec_expr(node.exc, env, line_base)
            return False
        self._exec_expr(node, env, line_base)
        return True

    def _exec_expr(self, expr, env, line_base):
        if not isinstance(expr, ast.AST):
            return
        if isinstance(expr, ast.Lambda):
            return
        if isinstance(expr, ast.Call):
            for child in expr.args:
                self._exec_expr(child, env, line_base)
            for keyword in expr.keywords:
                self._exec_expr(keyword.value, env, line_base)
            self._exec_expr(expr.func, env, line_base)
            self._execute_call(expr, env, line_base)
            return
        for child in ast.iter_child_nodes(expr):
            self._exec_expr(child, env, line_base)

    def _record_usage(self, port, source, node, line_base, evidence):
        if port is None:
            return
        self.usages.append(Usage(self.spec, port, source,
                                 line_base + getattr(node, "lineno", 0), evidence))

    def _execute_call(self, node, env, line_base):
        func = dotted_name(node.func)
        function = eval_const(node.func, env)
        if isinstance(function, FunctionValue):
            self._call_function(function, node, env, line_base)
            return

        self._register_generated_write(node, env)

        if self.collect_leases and func.endswith("reap_or_refuse"):
            port = None
            if node.args:
                port = fixed_port(eval_const(node.args[0], env))
            for keyword in node.keywords:
                if keyword.arg == "port":
                    port = fixed_port(eval_const(keyword.value, env))
            if port is not None:
                self.leases.add(port)

        leaf = subprocess_name(func)
        if leaf and (func.startswith("subprocess.") or "." not in func):
            self._handle_subprocess(node, env, line_base)

        listener_call = (
            func.endswith("HTTPServer") or func.endswith("TCPServer")
            or func in {"socket.create_server", "create_server"}
        )
        if listener_call and node.args:
            port = self._address_tuple_port(node.args[0], env)
            self._record_usage(port, SOURCE_SETUP, node, line_base,
                               "%s fixed host listener" % func)

        if isinstance(node.func, ast.Attribute):
            method = node.func.attr
            sock = eval_const(node.func.value, env)
            if isinstance(sock, SocketValue):
                key = ("socket", id(sock))
            else:
                key = ("name", dotted_name(node.func.value) or ast.dump(node.func.value))
            if method == "bind" and node.args:
                kind = sock.kind if isinstance(sock, SocketValue) else "unknown"
                port = self._address_tuple_port(node.args[0], env)
                if kind != "udp":
                    self.socket_binds.append((key, port, node, "bind fixed host listener"))
            elif method == "listen":
                self.socket_listens.add(key)

        if func == "exec" and node.args:
            source = eval_const(node.args[0], env)
            if isinstance(source, str) and LISTENER_CUE_RE.search(source):
                self._exec_embedded_source(source, env, line_base)

    def _exec_embedded_source(self, source, env, line_base):
        if self.depth >= 3:
            return
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return
        child = PythonScanner(self.spec, self.server_files,
                              collect_leases=self.collect_leases,
                              depth=self.depth + 1)
        child.scan(source, line_base, env.get("__spec_lint_sys_argv__"))
        self.usages.extend(child.usages)
        self.leases.update(child.leases)

    def _call_function(self, function, node, env, line_base):
        if self.depth >= 6:
            return
        definition = function.node
        params = list(definition.args.posonlyargs) + list(definition.args.args)
        call_env = dict(function.env)
        call_env.update({name: value for name, value in env.items()
                         if name not in params})
        for index, parameter in enumerate(params):
            if index < len(node.args):
                call_env[parameter.arg] = eval_const(node.args[index], env)
        for keyword in node.keywords:
            if keyword.arg:
                call_env[keyword.arg] = eval_const(keyword.value, env)
        child_depth = self.depth + 1
        scanner = PythonScanner(self.spec, self.server_files,
                                collect_leases=self.collect_leases,
                                depth=child_depth)
        scanner.socket_binds = self.socket_binds
        scanner.socket_listens = self.socket_listens
        scanner._reported_socket_binds = self._reported_socket_binds
        if isinstance(definition, ast.Lambda):
            scanner._exec_expr(definition.body, call_env, line_base)
        else:
            scanner._exec_body(definition.body, call_env, line_base)
        self.usages.extend(scanner.usages)
        self.leases.update(scanner.leases)

    def _address_tuple_port(self, expr, env):
        if isinstance(expr, (ast.Tuple, ast.List)) and len(expr.elts) >= 2:
            return fixed_port(eval_const(expr.elts[1], env))
        value = eval_const(expr, env)
        if isinstance(value, (tuple, list)) and len(value) >= 2:
            return fixed_port(value[1])
        return None

    def _register_generated_write(self, node, env):
        if not isinstance(node.func, ast.Attribute) or not node.args:
            return
        path_expr = None
        content_expr = node.args[0]
        if node.func.attr in {"write", "writelines"}:
            target = node.func.value
            if isinstance(target, ast.Call) and dotted_name(target.func) in {"open", "io.open"} and target.args:
                path_expr = target.args[0]
            else:
                value = eval_const(target, env)
                if isinstance(value, OpenFileValue):
                    path_expr = value.path_expr
        elif node.func.attr == "write_text":
            path_expr = node.func.value
        if path_expr is None:
            return
        basename = path_basename(path_expr, env)
        if not basename or not basename.endswith(".py"):
            return
        content = eval_const(content_expr, env)
        if not isinstance(content, str) or not LISTENER_CUE_RE.search(content):
            return
        signature = infer_server_signature(content)
        if signature is not None:
            self.server_files[basename] = ServerFile(content, signature)

    def _handle_subprocess(self, node, env, line_base):
        if not node.args:
            return
        command_expr = node.args[0]
        shell = keyword_truth(node, env, "shell")
        command_value = eval_shell_string(command_expr, env) if shell else eval_const(command_expr, env)
        parts = []
        if shell and isinstance(command_value, str):
            try:
                words = shlex.split(command_value, posix=True)
            except ValueError as error:
                raise ScanError("%s:%d: unsupported shell-string command: %s"
                                % (self.spec, line_base + getattr(node, "lineno", 0), error))
            parts = [ArgvPart(word, None, "$" in word or "`" in word) for word in words]
        else:
            parts = argv_parts(command_expr, env)
        if not parts:
            return
        enforced = enforced_subprocess(dotted_name(node.func), node, env)
        if self.collect_leases and enforced:
            self._scan_port_guard_lease(parts, env)
        self._scan_executed_argv(parts, env, node, line_base)

    def _scan_port_guard_lease(self, parts, env):
        for index, part in enumerate(parts):
            basename = argv_basename(part, env)
            mentions_guard = basename == "port_guard.py"
            if not mentions_guard and part.expr is not None:
                mentions_guard = expr_mentions_text(part.expr, "port_guard.py", env)
            if not mentions_guard or index == 0 or not is_python_argv(parts[0]):
                continue
            if index + 1 >= len(parts):
                continue
            port = fixed_port(parts[index + 1].value)
            if port is not None:
                self.leases.add(port)
            return

    def _target_port(self, target, source, flag, node, line_base):
        text = argv_text(target)
        if text is None or target.dynamic:
            raise ScanError(
                "%s:%d: %s port is not statically known in executed argv"
                % (self.spec, line_base + getattr(node, "lineno", 0), flag))
        return host_token_port(text, source)


    def _register_external_server(self, path_text):
        if not isinstance(path_text, str) or not path_text.endswith(".py"):
            return
        candidate = Path(path_text)
        if not candidate.is_absolute():
            candidate = ROOT / candidate
        try:
            resolved = candidate.resolve()
            resolved.relative_to(ROOT.resolve())
            if not resolved.is_file():
                return
            source = resolved.read_text(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            return
        signature = infer_server_signature(source)
        if signature is not None:
            self.server_files[resolved.name] = ServerFile(source, signature)

    def _scan_executed_argv(self, parts, env, node, line_base):
        values = [argv_text(part) for part in parts]
        server_entries = []
        for index, part in enumerate(parts):
            basename = argv_basename(part, env)
            if basename is None and part.expr is not None:
                for candidate in self.server_files:
                    if expr_mentions_text(part.expr, candidate, env):
                        basename = candidate
                        break
            if basename not in self.server_files:
                self._register_external_server(argv_text(part))
            if basename in self.server_files:
                server_entries.append((index, basename, self.server_files[basename]))

        runner = any((argv_basename(part, env) or "").startswith("VMRunner") for part in parts)
        for index, value in enumerate(values):
            if not runner or value not in {"--console-tcp", "--net-tcp-respond-relay"}:
                continue
            if index + 1 >= len(values):
                continue
            source = SOURCE_CONSOLE if value == "--console-tcp" else SOURCE_RELAY
            port = self._target_port(parts[index + 1], source, value, node, line_base)
            self._record_usage(port, source, node, line_base,
                               "%s %s" % (value, values[index + 1]))

        serverish = any(entry[2].signature.port_flag for entry in server_entries)
        for index, value in enumerate(values):
            if value == "--listen":
                if index + 1 >= len(values):
                    continue
                port = self._target_port(parts[index + 1], SOURCE_SETUP, value, node, line_base)
                self._record_usage(port, SOURCE_SETUP, node, line_base,
                                   "--listen %s" % values[index + 1])
            elif isinstance(value, str) and value.startswith("--listen="):
                port = host_token_port(value.split("=", 1)[1], SOURCE_SETUP)
                self._record_usage(port, SOURCE_SETUP, node, line_base, value)
            elif serverish and value == "--port":
                if index + 1 >= len(values):
                    continue
                port_text = values[index + 1]
                if port_text is None or parts[index + 1].dynamic:
                    raise ScanError(
                        "%s:%d: --port value is not statically known in executed server argv"
                        % (self.spec, line_base + getattr(node, "lineno", 0)))
                self._record_usage(fixed_port(port_text), SOURCE_SETUP, node, line_base,
                                   "--port %s" % port_text)
            elif serverish and isinstance(value, str) and value.startswith("--port="):
                self._record_usage(fixed_port(value.split("=", 1)[1]), SOURCE_SETUP,
                                   node, line_base, value)

        for script_index, basename, server in server_entries:
            for position in server.signature.positions:
                arg_index = script_index + position
                if arg_index >= len(parts):
                    continue
                target = parts[arg_index]
                text = argv_text(target)
                if text is None or target.dynamic:
                    raise ScanError(
                        "%s:%d: %s sys.argv[%d] listener port is not statically known"
                        % (self.spec, line_base + getattr(node, "lineno", 0), basename, position))
                self._record_usage(fixed_port(text), SOURCE_SETUP, node, line_base,
                                   "%s sys.argv[%d] listener port" % (basename, position))
            self._scan_server_file(server, parts[script_index:], node, line_base)

    def _scan_server_file(self, server, parts, node, line_base):
        if self.depth >= 3:
            return
        argv_values = [part.value for part in parts]
        child = PythonScanner(self.spec, self.server_files,
                              collect_leases=self.collect_leases,
                              depth=self.depth + 1)
        child.scan(server.source, line_base, argv_values)
        self.usages.extend(child.usages)
        self.leases.update(child.leases)


def scan_spec(path):
    path = Path(path)
    spec = path.name[:-5] if path.name.endswith(".spec") else path.stem
    commands, heredocs = parse_spec(path)
    usages = scan_dsl(spec, commands)
    leases = set()

    server_files = {}
    for heredoc in heredocs:
        if heredoc.kind != "file" or not heredoc.name.endswith(".py"):
            continue
        signature = infer_server_signature(heredoc.body)
        if signature is not None:
            server_files[os.path.basename(heredoc.name)] = ServerFile(heredoc.body, signature)

    for heredoc in heredocs:
        if heredoc.kind not in {"setup", "assert"}:
            continue
        scanner = PythonScanner(
            spec,
            server_files=server_files,
            collect_leases=heredoc.kind == "setup",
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
    except ScanError as error:
        sys.stderr.write("spec-lint: scan refused: %s\n" % error)
        return 2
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
