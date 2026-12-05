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
`opaque-*` row at port 0 whose fingerprint pins both the opaque source unit
and the transitive execution closure it tolerates (spawned Python files,
their local imports, and literal repo-file payload references). It means
"the lint cannot prove the fixed-port surface here", not "there is no
listener". Malformed input that prevents even that classification remains a
loud ScanError.

A lease suppresses an exact lane only when the scanner proves that the real
`tools/lib/port_guard.py` CLI or in-process API is executed with failure
enforcement preserved (`check_call`/`check_output`, `run(..., check=true)`,
or `reap_or_refuse` raising out of the hook), and when that lease is
ordered before the listener starts. Lease-shaped data, unchecked spawns,
wrong paths/modules, dead branches, late leases, and shell spellings such as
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
import hashlib
import json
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
OPAQUE_PYTHON_KIND = "opaque-python-execution"
OPAQUE_SHELL_KIND = "opaque-shell-invocation"
OPAQUE_KINDS = {OPAQUE_PYTHON_KIND, OPAQUE_SHELL_KIND}
EXACT_BASELINE_KINDS = {
    *(UNLEASED_KIND_PREFIX + source for source in SOURCE_PRECEDENCE),
    DUPLICATE_KIND,
}
BASELINE_KINDS = EXACT_BASELINE_KINDS | OPAQUE_KINDS
NO_FINGERPRINT = "-"
OPAQUE_PORT = 0
SETUP_PHASE_END = 10**9
PEER_WATCH_SHA256 = "548c1f8dedd2136e6c840a7f7f91a3b72b6507b34f88ea15d2ea3cf4ab6d9343"

LISTENER_CUE_RE = re.compile(r"\.bind\s*\(|HTTPServer|TCPServer|create_server")
PORT_RE = re.compile(r"^[0-9]{1,5}$")
UNKNOWN = object()
PYTHON_AST_VERSION_DEFAULTS = {
    ("Import", "is_lazy"): 0,
    ("ImportFrom", "is_lazy"): 0,
}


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
    expands: bool = False
    prefix: str = ""
    payload_path: str = None
    prefix_opaque: str = None


@dataclass(frozen=True)
class ShellToken:
    text: str
    dynamic: bool = False
    operator: bool = False
    expansions: tuple = ()
    variables: tuple = ()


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
    order: int = SETUP_PHASE_END


@dataclass(frozen=True)
class Finding:
    spec: str
    port: int
    kind: str
    line: int
    detail: str
    fingerprint: str = NO_FINGERPRINT

    @property
    def key(self):
        return (self.spec, self.port, self.kind, self.fingerprint)


@dataclass(frozen=True)
class Opacity:
    spec: str
    kind: str
    line: int
    detail: str
    fingerprint: str
    closure: str = ""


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


@dataclass(frozen=True)
class ParsedArgsValue:
    values: dict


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
    opacities: list = None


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


def uint16_field(text):
    if not isinstance(text, str) or not PORT_RE.match(text):
        return None
    value = int(text)
    return value if 0 <= value <= 65535 else None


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
        # VMRunner parses a numeric first field as port:secret even when the
        # port is 0 (an ephemeral, non-fixed lane); only a non-numeric first
        # field makes the second field host:port.
        first = uint16_field(parts[0])
        if first is not None:
            return fixed_port(first)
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
    depth = 1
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
    return None


def shell_variable_names(text):
    names = []
    for match in re.finditer(r"\$(?:\{([^}]*)\}|([A-Za-z_][A-Za-z0-9_]*)|([0-9@*#?$!_-]))", text):
        name = match.group(1) or match.group(2) or match.group(3) or ""
        name = re.split(r"[:#%?+=/,-]", name, maxsplit=1)[0]
        if name and name not in names:
            names.append(name)
    return tuple(names)


def shell_tokenize(text, line_no, spec):
    tokens = []
    buf = []
    dynamic = False
    word_open = False
    expansions = []
    array_depth = 0

    def flush():
        nonlocal buf, dynamic, word_open, expansions, array_depth
        if word_open or buf:
            text_value = "".join(buf)
            tokens.append(ShellToken(
                text_value, dynamic, False, tuple(expansions), shell_variable_names(text_value)))
        buf = []
        dynamic = False
        word_open = False
        expansions = []
        array_depth = 0

    def operator(op):
        flush()
        tokens.append(ShellToken(op, False, True))

    def substitution_body(pos):
        end = consume_command_substitution(text, pos + 1)
        if end is None:
            raise ScanError("%s:%d: unterminated command substitution" % (spec, line_no))
        return text[pos + 2:end - 1], end

    def backtick_body(pos):
        content = []
        escaped = False
        i = pos + 1
        while i < len(text):
            ch = text[i]
            if escaped:
                content.append("\\" + ch)
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == "`":
                return "".join(content), i + 1
            else:
                content.append(ch)
            i += 1
        raise ScanError("%s:%d: unterminated backtick substitution" % (spec, line_no))

    def append_dollar_substitution(pos):
        nonlocal dynamic
        body, end = substitution_body(pos)
        arithmetic = body.startswith("(")
        if not arithmetic:
            expansions.append(body)
        dynamic = True
        buf.append("$(" + body + ")")
        return end

    def append_backtick_substitution(pos):
        nonlocal dynamic
        body, end = backtick_body(pos)
        expansions.append(body)
        dynamic = True
        buf.append("`" + body + "`")
        return end

    i = 0
    while i < len(text):
        c = text[i]
        if c.isspace():
            if array_depth:
                buf.append(c)
            else:
                flush()
            i += 1
            continue
        if c == "#" and not word_open and not buf:
            break
        if c in ";&|()<>":
            if c == "(" and array_depth == 0 and word_open and "".join(buf).endswith("="):
                array_depth = 1
                buf.append(c)
                i += 1
                continue
            if array_depth:
                if c == "(":
                    array_depth += 1
                elif c == ")":
                    array_depth -= 1
                buf.append(c)
                i += 1
                continue
            if c in "&|" and i + 1 < len(text) and text[i + 1] == c:
                operator(c + c)
                i += 2
            elif c in "<>":
                if i + 1 < len(text) and text[i + 1] in "<>&|":
                    operator(c + text[i + 1])
                    i += 2
                else:
                    operator(c)
                    i += 1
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
                if c == "$" and i + 1 < len(text) and text[i + 1] == "(":
                    i = append_dollar_substitution(i)
                    continue
                if c == "`":
                    i = append_backtick_substitution(i)
                    continue
                if c == "$":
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
            i = append_dollar_substitution(i)
            continue
        if c == "`":
            i = append_backtick_substitution(i)
            continue
        if c == "$":
            dynamic = True
        buf.append(c)
        i += 1
    if array_depth:
        raise ScanError("%s:%d: unterminated shell array assignment" % (spec, line_no))
    flush()
    return tokens

def shell_commands(logical, spec):
    commands = []
    separators = {";", "&", "&&", "|", "||", "(", ")"}
    redirections = {"<", ">", "<<", ">>", "<<<", "<&", ">&", ">|", "<>"}
    condition_starters = {"if", "elif", "while", "until"}
    compound_openers = {"for", "select", "case"}
    delimiters = {"then", "do", "else", "fi", "done", "esac"}
    control_stack = []
    last_line = 1

    def malformed(line_no, reason):
        token = ShellToken("__malformed_shell_control__" + reason, False, False)
        commands.append(ShellCommand((token,), line_no))

    for line_no, line in logical:
        last_line = line_no
        tokens = shell_tokenize(line, line_no, spec)
        current = []
        expect_command = True

        def emit():
            nonlocal current
            if current:
                commands.append(ShellCommand(tuple(current), line_no))
                current = []

        for token in tokens:
            if token.operator:
                if token.text in separators:
                    emit()
                    expect_command = True
                elif token.text in redirections:
                    current.append(token)
                else:
                    current.append(token)
                continue

            text = token.text
            if text in delimiters:
                emit()
                if text == "fi":
                    if control_stack and control_stack[-1] == "if":
                        control_stack.pop()
                    else:
                        malformed(line_no, "-fi")
                elif text == "done":
                    if control_stack and control_stack[-1] == "done":
                        control_stack.pop()
                    else:
                        malformed(line_no, "-done")
                elif text == "esac":
                    if control_stack and control_stack[-1] == "case":
                        control_stack.pop()
                    else:
                        malformed(line_no, "-esac")
                expect_command = True
                continue

            if expect_command and text in condition_starters:
                emit()
                if text in {"if", "elif"}:
                    if text == "if":
                        control_stack.append("if")
                else:
                    control_stack.append("done")
                expect_command = False
                continue

            if expect_command and text in compound_openers:
                emit()
                control_stack.append("case" if text == "case" else "done")
                current.append(ShellToken("__unsupported_shell_control__" + text, False, False))
                expect_command = False
                continue

            current.append(token)
            expect_command = False
        emit()
    if control_stack:
        malformed(last_line, "-unterminated")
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
                return (i, None, False, True, False)
            delimiter = match.group(2) or match.group(3) or match.group(4)
            bare = match.group(4) is not None
            return (i, delimiter, bool(match.group(1)), False, bare)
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


def classify_heredoc_prefix(prefix, line_no, spec):
    tokens = shell_tokenize(prefix, line_no, spec)
    words = [token for token in tokens if not token.operator]
    direct_index = shell_executable_index(words)
    if (direct_index is not None and words[direct_index].text in VGATE_DECLARATION_COMMANDS
            and not words[direct_index].dynamic
            and not any(token.operator for token in tokens)):
        if any(word.dynamic for word in words[:direct_index]):
            return ("vgate", words[direct_index].text, None,
                    "dynamic shell prefix can alter heredoc hook execution")
        return ("vgate", words[direct_index].text, None, None)
    vgate_index = canonical_vgate_index(words)
    indirect_vgate = None
    if vgate_index is None:
        for index, word in enumerate(words):
            if word.text in VGATE_DECLARATION_COMMANDS and not word.operator:
                indirect_vgate = index
                break
    if vgate_index is not None or indirect_vgate is not None:
        index = vgate_index if vgate_index is not None else indirect_vgate
        command = words[index].text
        opaque = None
        if vgate_index is None:
            opaque = "shell control flow or redirection before a heredoc hook is outside the positive prefix model"
        elif any(word.dynamic for word in words[:index]):
            opaque = "dynamic shell prefix can alter heredoc hook execution"
        return ("vgate", command, None, opaque)

    executable_index = shell_executable_index(words)
    if executable_index is not None and words[executable_index].text == "cat" and not words[executable_index].dynamic:
        target = None
        uncertain = None
        index = executable_index + 1
        while index < len(tokens):
            token = tokens[index]
            if token.operator and token.text in {">", ">>", ">|"}:
                following = [item for item in tokens[index + 1:] if not item.operator]
                if following:
                    target = following[0].text
                    if following[0].dynamic:
                        uncertain = "dynamic cat heredoc target makes the shell payload closure opaque"
                else:
                    uncertain = "cat heredoc redirection has no statically visible target"
                break
            index += 1
        if target is not None or uncertain is not None:
            if any(item.operator and item.text not in {">", ">>", ">|"} for item in tokens):
                uncertain = "cat heredoc redirection is outside the positive single-output model"
            return ("shell-payload", "cat", target, uncertain)

    opaque = "unrecognized heredoc command prefix is opaque executable shell"
    if not words:
        opaque = "empty heredoc command prefix is outside the positive shell model"
    return ("other", None, None, opaque)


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
            op_pos, delimiter, strip_tabs, malformed, bare_delimiter = op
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
            shape, command, payload_path, prefix_opaque = classify_heredoc_prefix(prefix, lineno, spec)
            words = [token for token in shell_tokenize(prefix, lineno, spec) if not token.operator]
            kind = "other"
            name = "other-%d" % len(heredocs)
            command_index = None
            if command is not None:
                for index, word in enumerate(words):
                    if word.text == command:
                        command_index = index
                        break
            if shape == "vgate" and command == "vgate_file":
                kind = "file"
                if command_index is not None and len(words) > command_index + 1:
                    name = words[command_index + 1].text
            elif shape == "vgate" and command == "vgate_setup_python":
                kind = "setup"
                name = "setup-%d" % len([h for h in heredocs if h.kind == "setup"])
            elif shape == "vgate" and command == "vgate_assert" and command_index is not None and len(words) > command_index + 2:
                kind = "assert"
                name = "assert-%s-%s" % (words[command_index + 1].text, words[command_index + 2].text)
            elif shape == "shell-payload":
                kind = "shell-payload"
                if payload_path:
                    name = os.path.basename(payload_path)
                else:
                    name = "shell-payload-%d" % len(heredocs)
            body_text = "\n".join(body) + "\n"
            expands = bare_delimiter and ("$" in body_text or "`" in body_text)
            heredocs.append(Heredoc(
                kind, name, body_text, lineno, expands,
                prefix=prefix, payload_path=payload_path, prefix_opaque=prefix_opaque,
            ))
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


def fingerprint_text(kind, text):
    return hashlib.sha256((kind + "\0" + text).encode("utf-8", "replace")).hexdigest()[:20]


def canonical_python_value(value):
    if isinstance(value, ast.AST):
        node_name = type(value).__name__
        fields = []
        for field in sorted(value._fields):
            if not hasattr(value, field):
                continue
            item = getattr(value, field)
            if item is None or (isinstance(item, (list, tuple)) and not item):
                continue
            neutral = PYTHON_AST_VERSION_DEFAULTS.get((node_name, field), UNKNOWN)
            if neutral is not UNKNOWN and item == neutral:
                continue
            fields.append([field, canonical_python_value(item)])
        return {"node": node_name, "fields": fields}
    if isinstance(value, list):
        return {"list": [canonical_python_value(item) for item in value]}
    if isinstance(value, tuple):
        return {"tuple": [canonical_python_value(item) for item in value]}
    if value is None:
        return {"none": None}
    if value is Ellipsis:
        return {"ellipsis": True}
    if isinstance(value, bool):
        return {"bool": value}
    if isinstance(value, int):
        return {"int": str(value)}
    if isinstance(value, float):
        return {"float": repr(value)}
    if isinstance(value, complex):
        return {"complex": [repr(value.real), repr(value.imag)]}
    if isinstance(value, str):
        return {"str": value}
    if isinstance(value, bytes):
        return {"bytes": value.hex()}
    raise TypeError("unsupported Python AST value %s" % type(value).__name__)


def python_fingerprint(source):
    try:
        tree = ast.parse(source)
        canonical = json.dumps(
            canonical_python_value(tree),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        )
    except SyntaxError:
        canonical = source
    return fingerprint_text("python", canonical)


_REPO_PYTHON_FILES = None
_FILE_HASHES = {}
REPO_PRUNE_DIRS = {
    ".git", ".build", ".zig-cache", "artifacts", "node_modules", "__pycache__",
}


def repo_python_files():
    """Return repo-relative Python paths once, for dependency pinning."""
    global _REPO_PYTHON_FILES
    if _REPO_PYTHON_FILES is not None:
        return _REPO_PYTHON_FILES
    found = []
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [item for item in dirs if item not in REPO_PRUNE_DIRS and not item.startswith(".")]
        for name in files:
            if not name.endswith(".py"):
                continue
            path = Path(base) / name
            try:
                found.append(path.relative_to(ROOT).as_posix())
            except ValueError:
                continue
    _REPO_PYTHON_FILES = tuple(sorted(found))
    return _REPO_PYTHON_FILES


def hash_file(path):
    key = str(path)
    if key in _FILE_HASHES:
        return _FILE_HASHES[key]
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    _FILE_HASHES[key] = digest.hexdigest()
    return _FILE_HASHES[key]


def resolve_repo_file(path_text):
    if not isinstance(path_text, str) or not path_text or "\x00" in path_text:
        return None
    candidate = Path(path_text)
    if not candidate.is_absolute():
        candidate = ROOT / candidate
    try:
        resolved = candidate.resolve()
        resolved.relative_to(ROOT.resolve())
    except (OSError, ValueError):
        return None
    if not resolved.is_file():
        return None
    return resolved


def repo_python_module_paths(module):
    """Over-resolving local module candidates is deliberate: pin all matches."""
    if not module:
        return []
    root = module.split(".", 1)[0]
    stdlib = getattr(sys, "stdlib_module_names", frozenset())
    if root in stdlib:
        return []
    dotted = module.replace(".", "/")
    suffixes = [dotted + ".py", dotted + "/__init__.py"]
    matches = []
    bare = root + ".py" if "." not in module else None
    for relative in repo_python_files():
        if any(relative == suffix or relative.endswith("/" + suffix) for suffix in suffixes):
            matches.append(relative)
        elif bare is not None and relative.endswith("/" + bare):
            matches.append(relative)
    return sorted(set(matches))


_PYTHON_CLOSURE_DIGESTS = {}


def python_closure_digest(refs, payload_files):
    payload_key = tuple(sorted(
        (name, hashlib.sha256(item.body.encode("utf-8", "replace")).hexdigest()[:20])
        for name, item in payload_files.items()
    ))
    cache_key = (tuple(sorted(refs)), payload_key)
    if cache_key in _PYTHON_CLOSURE_DIGESTS:
        return _PYTHON_CLOSURE_DIGESTS[cache_key]
    entries = []
    sources = {}
    pending = list(refs)
    seen = set(refs)

    def add_ref(ref):
        if ref in seen:
            return
        seen.add(ref)
        pending.append(ref)

    def source_for(ref):
        if ref.startswith("spec:"):
            item = payload_files.get(ref[5:])
            return item.body if item is not None else None
        if ref.startswith("repo:"):
            resolved = resolve_repo_file(ref[5:])
            if resolved is None:
                return None
            try:
                return resolved.read_text(encoding="utf-8", errors="replace")
            except OSError:
                return None
        return None

    def note_text(value):
        if not isinstance(value, str) or not value:
            return
        basename = os.path.basename(value)
        if basename in payload_files:
            add_ref("spec:" + basename)
        resolved = resolve_repo_file(value)
        if resolved is not None:
            try:
                add_ref("repo:" + resolved.relative_to(ROOT.resolve()).as_posix())
            except ValueError:
                pass

    while pending:
        ref = pending.pop(0)
        if ref in sources:
            continue
        source = source_for(ref)
        if source is None:
            entries.append([ref, "missing"])
            continue
        sources[ref] = source
        if ref.endswith(".py"):
            digest = python_fingerprint(source)
        else:
            digest = hashlib.sha256(source.encode("utf-8", "replace")).hexdigest()[:20]
        entries.append([ref, digest])
        if not ref.endswith(".py"):
            continue
        try:
            tree = ast.parse(source)
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root_name = alias.name.split(".", 1)[0] + ".py"
                    if root_name in payload_files:
                        add_ref("spec:" + root_name)
                    for relative in repo_python_module_paths(alias.name):
                        add_ref("repo:" + relative)
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                root_name = module.split(".", 1)[0] + ".py"
                if root_name in payload_files:
                    add_ref("spec:" + root_name)
                for relative in repo_python_module_paths(module):
                    add_ref("repo:" + relative)
            elif isinstance(node, ast.Constant):
                note_text(node.value)
    env_names = set()
    for source in sources.values():
        env_names.update(re.findall(r"os\.environ\[[\"']([^\"']+)[\"']\]", source))
        env_names.update(re.findall(r"os\.environ\.get\([\"']([^\"']+)[\"']", source))
    entries.extend(["env:" + name, "input"] for name in sorted(env_names))
    digest = fingerprint_text(
        "python-scoped-closure",
        json.dumps(sorted(entries), sort_keys=True, separators=(",", ":"), ensure_ascii=True),
    )
    _PYTHON_CLOSURE_DIGESTS[cache_key] = digest
    return digest


def shell_command_fingerprint(command, closure=""):
    parts = []
    for word in command.words:
        flavor = "op" if word.operator else "dyn" if word.dynamic else "lit"
        parts.append(flavor + ":" + word.text)
    return fingerprint_text("shell", closure + "\x1e" + "\x1f".join(parts))


ASSIGNMENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(?:\+)?=")
VGATE_LISTENER_COMMANDS = {"vgate_run", "vgate_checkpoint"}
VGATE_DECLARATION_COMMANDS = {
    "vgate_name", "vgate_share", "vgate_fmt", "vgate_runner_flags",
    "vgate_repeat", "vgate_note", "vgate_file", "vgate_setup_python",
    "vgate_client", "vgate_allow_rc", "vgate_assert",
}
SHELL_CONTROL_WORDS = {
    "if", "then", "elif", "else", "fi", "for", "in", "do", "done",
    "while", "until", "case", "esac", "select", "{", "}", "!",
}
# These builtins/core utilities have no execute-a-child or listener-capable
# mode in the shell grammar used by specs. Everything else at a command
# boundary is opaque unless it is a canonical vgate listener declaration.
SHELL_SAFE_EXECUTABLES = {
    ":", "[", "test", "echo", "printf", "true", "false", "pwd", "cd",
    "export", "readonly", "local", "declare", "typeset", "unset", "set",
    "shift", "return", "break", "continue", "getopts", "read", "mapfile",
    "readarray", "shopt", "umask", "ulimit", "hash", "type", "jobs",
    "wait", "cat", "rm", "mkdir", "cp", "seq", "tail", "head", "dirname",
    "basename", "sleep",
}
SHELL_DANGEROUS_BUILTINS = {
    "eval", "source", ".", "exec", "trap", "command", "builtin", "enable",
    "fc", "bind", "coproc",
}


def canonical_vgate_index(words):
    """Return the vgate command index after transparent shell prefixes."""
    index = 0
    while index < len(words) and ASSIGNMENT_RE.match(words[index].text):
        if words[index].dynamic:
            return None
        index += 1
    if index < len(words) and words[index].text == "time" and not words[index].dynamic:
        index += 1
        if index < len(words) and words[index].text == "-p" and not words[index].dynamic:
            index += 1
    if index < len(words) and words[index].text in VGATE_LISTENER_COMMANDS and not words[index].dynamic:
        return index
    return None


def shell_executable_index(words):
    index = 0
    while index < len(words) and ASSIGNMENT_RE.match(words[index].text):
        index += 1
    if index < len(words) and words[index].text == "time" and not words[index].dynamic:
        index += 1
        if index < len(words) and words[index].text == "-p" and not words[index].dynamic:
            index += 1
    return index if index < len(words) else None


def shell_scoped_closure(command, commands, spec, payload_files):
    assignments = {}
    for candidate in commands:
        if not candidate.words:
            continue
        first = candidate.words[0]
        match = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)(?:\+)?=", first.text)
        if match and not first.operator:
            assignments.setdefault(match.group(1), []).append(candidate)

    entries = []
    seen = set()

    def shape(item):
        return "\x1f".join(("op" if word.operator else "dyn" if word.dynamic else "lit") + ":" + word.text
                           for word in item.words)

    def note_file(text):
        if not text:
            return
        basename = os.path.basename(text)
        if basename in payload_files:
            body = payload_files[basename].body
            entries.append(["spec-payload", basename, hashlib.sha256(body.encode("utf-8", "replace")).hexdigest()[:20]])
        for match in re.finditer(r"[A-Za-z0-9_./+-]+", text):
            resolved = resolve_repo_file(match.group(0))
            if resolved is None:
                continue
            try:
                relative = resolved.relative_to(ROOT.resolve()).as_posix()
                entries.append(["repo-file", relative, hash_file(resolved)])
            except (OSError, ValueError):
                continue

    def collect(item, depth=0):
        if depth > 8:
            entries.append(["depth-boundary", shape(item)])
            return
        key = shape(item)
        if key in seen:
            return
        seen.add(key)
        for word in item.words:
            note_file(word.text)
            for variable in word.variables:
                entries.append(["shell-input", variable, "assignment-or-environment"])
                for assignment in assignments.get(variable, []):
                    collect(assignment, depth + 1)
            for body in word.expansions:
                entries.append(["command-substitution", body, hashlib.sha256(body.encode("utf-8", "replace")).hexdigest()[:20]])
                note_file(body)
                try:
                    nested = shell_commands([(item.line, body)], spec)
                except ScanError:
                    entries.append(["unparseable-substitution", body])
                    continue
                for nested_command in nested:
                    collect(nested_command, depth + 1)

    collect(command)
    return fingerprint_text(
        "shell-scoped-closure",
        json.dumps(entries, sort_keys=True, separators=(",", ":"), ensure_ascii=True),
    )


def scan_dsl(spec, commands, payload_files=None):
    usages = []
    opacities = []
    payload_files = payload_files if payload_files is not None else {}
    scanned_substitutions = set()

    def opaque(command, reason):
        if any(item.line == command.line and item.detail == reason for item in opacities):
            return
        opacities.append(Opacity(
            spec, OPAQUE_SHELL_KIND, command.line, reason,
            shell_command_fingerprint(command, shell_scoped_closure(command, commands, spec, payload_files)),
        ))

    def scan_nested_substitutions(command, depth):
        if depth >= 8:
            if any(word.expansions for word in command.words):
                opaque(command, "nested command substitution is deeper than the shell analysis boundary")
            return
        for word in command.words:
            for body in word.expansions:
                key = (command.line, body)
                if key in scanned_substitutions:
                    continue
                scanned_substitutions.add(key)
                nested_commands = shell_commands([(command.line, body)], spec)
                for nested in nested_commands:
                    scan_command(nested, depth + 1)

    def scan_command(command, depth=0):
        scan_nested_substitutions(command, depth)
        words = command.words
        if not words:
            return
        executable_index = shell_executable_index(words)
        if executable_index is None:
            return
        executable = words[executable_index]
        if executable.text in SHELL_CONTROL_WORDS and not executable.dynamic:
            opaque(command, "unrecognized shell control-flow syntax can hide listener execution")
            return

        vgate_index = canonical_vgate_index(words)
        if vgate_index is not None:
            vgate_words = words[vgate_index:]
            if any(word.dynamic for word in words[:vgate_index]):
                opaque(command, "dynamic shell prefix can alter a vgate listener invocation")
            if any(word.dynamic for word in vgate_words):
                opaque(command, "shell expansion in vgate argv can inject or alter listener flags")

            for index, word in enumerate(vgate_words):
                if word.text not in {"--console-tcp", "--net-tcp-respond-relay"} or word.dynamic:
                    continue
                if index + 1 >= len(vgate_words):
                    continue
                target = vgate_words[index + 1]
                if target.dynamic:
                    continue
                flag = word.text
                source = SOURCE_CONSOLE if flag == "--console-tcp" else SOURCE_RELAY
                port = host_token_port(target.text, source)
                if port is not None:
                    usages.append(Usage(spec, port, source, command.line,
                                        "%s %s" % (flag, target.text)))
            return

        if executable.dynamic:
            opaque(command, "dynamic shell command word can hide a listener invocation")
            return
        if executable.text in VGATE_DECLARATION_COMMANDS:
            return
        if executable.text in SHELL_DANGEROUS_BUILTINS:
            opaque(command, "shell indirection can hide listener execution")
            return
        if executable.text in SHELL_SAFE_EXECUTABLES:
            return
        opaque(command, "unsupported shell command execution can start a listener")

    for command in commands:
        scan_command(command)
    seen_shell_fingerprints = {}
    for index, opacity in enumerate(opacities):
        occurrence = seen_shell_fingerprints.get(opacity.fingerprint, 0) + 1
        seen_shell_fingerprints[opacity.fingerprint] = occurrence
        if occurrence > 1:
            opacities[index] = Opacity(
                opacity.spec, opacity.kind, opacity.line, opacity.detail,
                fingerprint_text("shell-occurrence", opacity.fingerprint + "#" + str(occurrence)),
            )
    return usages, opacities

def dotted_name(expr):
    parts = []
    while isinstance(expr, ast.Attribute):
        parts.append(expr.attr)
        expr = expr.value
    if isinstance(expr, ast.Name):
        parts.append(expr.id)
        return ".".join(reversed(parts))
    return ""


def canonical_dotted_name(expr, env):
    """Resolve import aliases to module-qualified names."""
    name = dotted_name(expr)
    if not name:
        return ""
    parts = name.split(".")
    aliases = env.get("__import_aliases__", {}) if isinstance(env, dict) else {}
    base = aliases.get(parts[0])
    if not base:
        return name
    return ".".join([base, *parts[1:]])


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
        base = eval_const(expr.value, env, depth + 1)
        if isinstance(base, ParsedArgsValue):
            return base.values.get(expr.attr, UNKNOWN)
        return UNKNOWN
    if isinstance(expr, ast.Subscript):
        container = eval_const(expr.value, env, depth + 1)
        if isinstance(expr.slice, ast.Slice):
            lower = eval_const(expr.slice.lower, env, depth + 1) if expr.slice.lower is not None else None
            upper = eval_const(expr.slice.upper, env, depth + 1) if expr.slice.upper is not None else None
            step = eval_const(expr.slice.step, env, depth + 1) if expr.slice.step is not None else None
            if any(item is UNKNOWN for item in (lower, upper, step)):
                return UNKNOWN
            if isinstance(container, (tuple, list)):
                try:
                    return tuple(container[slice(lower, upper, step)])
                except (TypeError, ValueError):
                    return UNKNOWN
            return UNKNOWN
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
        name = canonical_dotted_name(expr.func, env)
        if name in {"socket.socket", "socket"}:
            return socket_constructor_value(expr, env)
        if isinstance(expr.func, ast.Attribute) and expr.func.attr == "parse_args":
            parsed = env.get("__spec_lint_parsed_args__", UNKNOWN)
            if parsed is not UNKNOWN:
                return parsed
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
        name = canonical_dotted_name(expr.func, env)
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


LISTENER_ATTRS = {
    "bind", "listen", "create_server", "serve_forever", "system", "popen",
    "Popen", "run", "call", "check_call", "check_output", "exec", "eval",
}
SUBPROCESS_LEAVES = {"popen", "run", "call", "check_call", "check_output"}
MUTATING_LIST_METHODS = {"append", "extend", "insert"}
SERVER_CONSTRUCTOR_NAMES = {
    "http.server.HTTPServer", "http.server.ThreadingHTTPServer",
    "socketserver.TCPServer", "socketserver.ThreadingTCPServer",
    "HTTPServer", "ThreadingHTTPServer", "TCPServer", "ThreadingTCPServer",
    "socket.create_server", "create_server",
}
LISTENER_METHOD_ATTRIBUTES = {"bind", "listen", "serve_forever", "create_server"}

PYTHON_SAFE_EXACT_CALLS = {
    "abs", "all", "any", "ascii", "bin", "bool", "bytes", "bytearray", "chr",
    "dict", "divmod", "enumerate", "float", "format", "frozenset", "hash", "hex",
    "int", "isinstance", "issubclass", "len", "list", "max", "min", "next", "oct",
    "open", "io.open", "ord", "pow", "print", "range", "repr", "reversed", "round",
    "set", "slice", "sorted", "str", "sum", "tuple", "type", "zip",
    "sys.exit", "os._exit", "exit", "quit", "sys.path.insert",
    "os.getcwd", "os.getpid", "os.getppid", "os.listdir", "os.makedirs", "os.remove",
    "os.replace", "os.stat", "os.environ.get",
    "socket.socket", "socket", "socket.create_connection", "create_connection",
    "argparse.ArgumentParser", "pathlib.Path", "pathlib.PurePath", "Path",
    "time.sleep", "time.time", "time.monotonic",
}
PYTHON_SAFE_CALL_PREFIXES = (
    "os.path.", "posixpath.", "ntpath.", "re.", "json.", "struct.", "zlib.",
    "hashlib.", "hmac.", "base64.", "binascii.", "math.", "statistics.", "glob.",
    "ipaddress.", "html.", "filecmp.", "gzip.", "tarfile.",
)
PYTHON_UNSAFE_ENVIRONMENT_CALLS = {
    "os.environ.clear", "os.environ.pop", "os.environ.setdefault", "os.environ.update",
    "os.putenv", "os.unsetenv", "environ.clear", "environ.pop", "environ.setdefault", "environ.update",
}
PYTHON_SAFE_METHODS = {
    "add", "add_argument", "append", "bit_length", "capitalize", "center", "clear",
    "close", "copy", "count", "decode", "difference", "digest", "encode", "endswith",
    "extend", "find", "findall", "finditer", "flush", "format", "from_bytes", "fromhex",
    "get", "group", "groups", "hex", "hexdigest", "index", "insert", "isdigit", "isfile",
    "isdir", "islower", "isnumeric", "isspace", "issubset", "issuperset", "isupper", "items",
    "join", "keys", "lower", "lstrip", "match", "pack", "pack_into", "parse_args", "pop",
    "read", "readline", "readlines", "remove", "replace", "rfind", "rindex", "rsplit",
    "rstrip", "search", "seek", "setdefault", "split", "splitlines", "startswith", "strip",
    "tell", "title", "to_bytes", "union", "unpack", "unpack_from", "update", "upper", "values",
    "write", "writelines", "zfill",
}
PYTHON_SOCKET_METHODS = {
    "accept", "bind", "close", "listen", "recv", "send", "sendall", "serve_forever",
    "settimeout", "setsockopt",
}


def local_python_import(module, level=0):
    if level:
        return True
    root = (module or "").split(".", 1)[0]
    if not root or root == "port_guard":
        return False
    return root not in getattr(sys, "stdlib_module_names", frozenset())



def ast_involves_listener_capability(node):
    for item in ast.walk(node):
        if isinstance(item, ast.Attribute) and item.attr in LISTENER_ATTRS:
            return True
        if isinstance(item, ast.Name) and item.id in {
            "socket", "subprocess", "threading", "ctypes", "importlib",
            "HTTPServer", "ThreadingHTTPServer", "TCPServer",
        }:
            return True
        if isinstance(item, ast.Constant) and isinstance(item.value, str):
            text = item.value
            if any(cue in text for cue in (
                "--console-tcp", "--net-tcp-respond-relay", "--listen",
                "http.server", "socket", "VMRunner",
            )):
                return True
    return False


def shallow_ast_walk(node):
    """Yield an AST slice without entering function or class bodies."""
    yield node
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return
    for child in ast.iter_child_nodes(node):
        yield from shallow_ast_walk(child)


def shallow_nodes(nodes):
    for node in nodes:
        yield from shallow_ast_walk(node)


def names_in_static_slice(nodes):
    names = set()
    calls = []
    for node in nodes:
        for item in shallow_ast_walk(node):
            if isinstance(item, ast.Name):
                names.add(item.id)
            elif isinstance(item, ast.Call):
                calls.append(item)
    return names, calls


class PythonOpacityAnalyzer:
    """Classify unsupported listener-capable Python execution.

    This pass is deliberately conservative at operation boundaries rather
    than trying to be a Python interpreter. It tracks which user functions
    are referenced from module execution, then names the unsupported ways a
    listener or child argv can cross an indirect boundary. A negative here
    is meaningful only for the canonical subset; a positive is opacity.
    """

    def __init__(self, spec, line_base):
        self.spec = spec
        self.line_base = line_base
        self.reasons = []

    def analyze(self, source):
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return []
        functions = {}
        classes = {}
        aliases = {}
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name not in functions:
                functions[node.name] = node
            elif isinstance(node, ast.ClassDef) and node.name not in classes:
                classes[node.name] = node
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    aliases[alias.asname or alias.name.split(".", 1)[0]] = alias.name
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                for alias in node.names:
                    if alias.name != "*":
                        aliases[alias.asname or alias.name] = module + "." + alias.name if module else alias.name

        def canonical_name(name):
            parts = name.split(".")
            base = aliases.get(parts[0])
            if base:
                return ".".join([base, *parts[1:]])
            return name

        reachable = set()
        indirect = set()
        work = list(tree.body)
        scanned_bodies = set()

        def scan_reachable_body(body):
            key = tuple(id(item) for item in body)
            if key in scanned_bodies:
                return
            scanned_bodies.add(key)
            names, _calls = names_in_static_slice(shallow_nodes(list(body)))
            for name in sorted(names):
                if name in functions and name not in reachable:
                    reachable.add(name)
                    scan_reachable_body(functions[name].body)
                if name in classes:
                    indirect.add(name)

        scan_reachable_body(tree.body)
        # A function or class named anywhere in reachable execution is
        # conservatively reachable: it can be passed as a callable even when
        # the eventual call site is indirect.
        for name, node in functions.items():
            if name in reachable:
                continue
            root_names, _ = names_in_static_slice(shallow_nodes(list(tree.body)))
            if name in root_names:
                reachable.add(name)
                scan_reachable_body(node.body)

        units = list(tree.body)
        for name in sorted(reachable):
            units.extend(functions[name].body)
        for name in sorted(indirect):
            units.extend(classes[name].body)

        mutated = set()
        assignments = {}
        subprocess_calls = []
        subprocess_callable_aliases = set()
        for node in units:
            for item in ast.walk(node):
                if not isinstance(item, ast.Assign):
                    continue
                value_name = canonical_name(dotted_name(item.value))
                value_leaf = value_name.rsplit(".", 1)[-1].lower()
                if value_leaf in SUBPROCESS_LEAVES and value_name.startswith("subprocess."):
                    for target in item.targets:
                        if isinstance(target, ast.Name):
                            subprocess_callable_aliases.add(target.id)

        capable_functions = {
            name for name, node in functions.items()
            if name in reachable and ast_involves_listener_capability(node)
        }
        capable_classes = {
            name for name, node in classes.items()
            if name in indirect and ast_involves_listener_capability(node)
        }

        for name in sorted(capable_functions):
            node = functions[name]
            args = node.args
            if args.defaults or args.kw_defaults or args.vararg or args.kwarg:
                self._reason(node, "listener-capable helper uses unsupported parameter binding")
            for item in ast.walk(node):
                if (isinstance(item, ast.Return) and item.value is not None
                        and not (isinstance(item.value, ast.Constant) and item.value.value is None)):
                    if any(isinstance(child, ast.Attribute) and child.attr == "bind"
                           for child in ast.walk(node)):
                        self._reason(item, "listener-capable helper returns control flow or socket state")

        for node in units:
            for item in ast.walk(node):
                if isinstance(item, ast.Assign):
                    value_names = {child.id for child in ast.walk(item.value) if isinstance(child, ast.Name)}
                    if isinstance(item.value, ast.Attribute) and item.value.attr in LISTENER_METHOD_ATTRIBUTES:
                        self._reason(item, "listener method aliases are outside the canonical socket-flow model")
                    for target in item.targets:
                        if isinstance(target, ast.Name):
                            assignments[target.id] = value_names
                        if isinstance(target, ast.Subscript):
                            base = target.value
                            while isinstance(base, ast.Subscript):
                                base = base.value
                            if isinstance(base, ast.Name):
                                mutated.add(base.id)
                        for child in ast.walk(target):
                            if isinstance(child, ast.Attribute):
                                root = child.value
                                while isinstance(root, ast.Attribute):
                                    root = root.value
                                if isinstance(root, ast.Name) and root.id == "port_guard":
                                    self._reason(item, "monkeypatched port_guard is outside the canonical lease model")
                elif isinstance(item, ast.AugAssign) and isinstance(item.target, ast.Name):
                    mutated.add(item.target.id)
                elif isinstance(item, (ast.Import, ast.ImportFrom)):
                    if isinstance(item, ast.Import):
                        if any(local_python_import(alias.name) for alias in item.names):
                            self._reason(item, "plain local Python imports execute unanalyzed module code")
                    else:
                        if local_python_import(item.module or "", item.level):
                            self._reason(item, "plain local Python imports execute unanalyzed module code")
                elif isinstance(item, ast.Call):
                    leaf = dotted_name(item.func).rsplit(".", 1)[-1].lower()
                    if (isinstance(item.func, ast.Attribute)
                            and item.func.attr in MUTATING_LIST_METHODS
                            and isinstance(item.func.value, ast.Name)):
                        mutated.add(item.func.value.id)
                    raw_name = dotted_name(item.func)
                    if leaf in SUBPROCESS_LEAVES or raw_name in subprocess_callable_aliases:
                        subprocess_calls.append(item)
                    if raw_name in subprocess_callable_aliases:
                        self._reason(item, "indirect child-process callable is outside the canonical subprocess model")

                    full_name = canonical_name(raw_name)
                    if full_name in {"os.system", "system", "os.popen", "popen"}:
                        self._reason(item, "os shell execution is outside the canonical subprocess model")
                    leaf_lower = full_name.rsplit(".", 1)[-1].lower()
                    if (full_name in {"exec", "eval", "compile", "__import__", "importlib.import_module",
                                      "runpy.run_path", "runpy.run_module"}
                            or full_name.endswith(".exec")):
                        self._reason(item, "dynamic Python code execution is opaque")
                    if (full_name in {"multiprocessing.Process", "multiprocessing.process.Process"}
                            or (full_name.startswith(("os.", "posix."))
                                and leaf_lower.startswith(("fork", "spawn", "exec")))):
                        self._reason(item, "non-subprocess process execution crosses an opaque listener boundary")
                    if full_name in {"asyncio.start_server", "asyncio.loop.create_server", "socketserver.UDPServer"}:
                        self._reason(item, "listener constructor is outside the canonical exact server model")
                    if (full_name in SERVER_CONSTRUCTOR_NAMES
                            and (not item.args or item.keywords or any(isinstance(arg, ast.Starred) for arg in item.args))):
                        self._reason(item, "server constructor binding is outside the canonical positional-address model")
                    if full_name in {"ctypes.CDLL", "ctypes.cdll.LoadLibrary", "ctypes.CDLL.LoadLibrary"}:
                        self._reason(item, "native-code loading is outside Python listener analysis")
                    if full_name == "getattr" and len(item.args) >= 2:
                        attr = item.args[1].value if isinstance(item.args[1], ast.Constant) else None
                        if attr in SUBPROCESS_LEAVES or attr in {"system", "popen", "Thread", "HTTPServer", "TCPServer"}:
                            self._reason(item, "reflective listener or child-process lookup is opaque")
                    if full_name in {"threading.Thread", "Thread"}:
                        self._reason(item, "thread-target execution crosses an indirect listener boundary")
                    if item.args and any(isinstance(arg, ast.Starred) for arg in item.args):
                        target_name = full_name.rsplit(".", 1)[-1]
                        if target_name in capable_functions or capable_functions:
                            self._reason(item, "starred call arguments make listener helper binding opaque")
                    if any(keyword.arg is None for keyword in item.keywords):
                        self._reason(item, "** keyword expansion makes listener helper binding opaque")
                    callee = full_name.rsplit(".", 1)[-1]
                    if callee in capable_classes:
                        self._reason(item, "listener-capable constructor hides socket flow in object state")

                    if leaf in SUBPROCESS_LEAVES and item.args:
                        command_texts = [
                            child.value for child in ast.walk(item.args[0])
                            if isinstance(child, ast.Constant) and isinstance(child.value, str)
                        ]
                        if any(text in {"-c", "-m"} or "http.server" in text for text in command_texts):
                            self._reason(item, "python -c/-m child execution is opaque")

        def assignment_dependencies(name, seen=None):
            if seen is None:
                seen = set()
            if name in seen:
                return set()
            seen.add(name)
            deps = set(assignments.get(name, set()))
            for dep in list(deps):
                deps.update(assignment_dependencies(dep, seen))
            return deps

        for call in subprocess_calls:
            if not call.args:
                continue
            argv_names = {item.id for item in ast.walk(call.args[0]) if isinstance(item, ast.Name)}
            expanded = set(argv_names)
            for name in list(argv_names):
                expanded.update(assignment_dependencies(name))
            if expanded & mutated:
                self._reason(call, "mutated child argv is outside the canonical static argv model")

        if not self.reasons:
            return []
        fingerprint = python_fingerprint(source)
        line = min(line for line, _reason in self.reasons)
        detail = "; ".join(sorted({reason for _line, reason in self.reasons}))
        return [Opacity(self.spec, OPAQUE_PYTHON_KIND, line, detail, fingerprint)]

    def _reason(self, node, reason):
        self.reasons.append((self.line_base + getattr(node, "lineno", 0), reason))


class PythonScanner:
    """Small execution-oriented static scanner for host Python in one spec."""

    def __init__(self, spec, server_files=None, collect_leases=False, depth=0, event_order=None,
                 closure_blobs=None, payload_files=None, analysis_budget=None):
        self.spec = spec
        self.server_files = server_files if server_files is not None else {}
        self.closure_blobs = closure_blobs if closure_blobs is not None else {}
        self.payload_files = payload_files if payload_files is not None else {}
        self.closure_refs = set()
        self.analysis_budget = analysis_budget if analysis_budget is not None else [5000]
        self._budget_reported = False
        self.collect_leases = collect_leases
        self.depth = depth
        self.event_order = event_order if event_order is not None else [0]
        self.usages = []
        self.leases = {}
        self.socket_binds = []
        self.socket_listens = {}
        self._reported_socket_binds = set()
        self.opacities = []
        self.lease_taint = 0
        self.uncertain_events = []
        self.unit_source = ""

    def scan(self, source, line_base, argv_values=None):
        try:
            tree = ast.parse(source)
        except SyntaxError as error:
            raise ScanError("%s:%d: unsupported Python in vgate hook: %s"
                            % (self.spec, line_base, error))
        self.unit_source = source
        self.unit_fingerprint = python_fingerprint(source)
        env = {"__name__": "__main__", "__import_aliases__": {}}
        if argv_values is not None:
            argv = tuple(argv_values)
            env["__spec_lint_sys_argv__"] = argv
            parsed = {}
            for index, value in enumerate(argv):
                if value == "--port" and index + 1 < len(argv):
                    port = fixed_port(argv[index + 1])
                    if port is not None:
                        parsed["port"] = port
                elif isinstance(value, str) and value.startswith("--port="):
                    port = fixed_port(value.split("=", 1)[1])
                    if port is not None:
                        parsed["port"] = port
            env["__spec_lint_parsed_args__"] = ParsedArgsValue(parsed)
        self._exec_body(tree.body, env, line_base)
        self._finish_socket_listeners(line_base)
        closure = python_closure_digest(self.closure_refs, self.payload_files)
        finalized = []
        for opacity in self.opacities:
            if opacity.closure:
                finalized.append(opacity)
                continue
            finalized.append(Opacity(
                opacity.spec, opacity.kind, opacity.line, opacity.detail,
                fingerprint_text("python-scoped-unit", opacity.fingerprint + "\0" + closure),
                closure,
            ))
        self.opacities = finalized

    def _mark_opaque(self, node, line_base, reason):
        fingerprint = getattr(self, "unit_fingerprint", None) or python_fingerprint(self.unit_source)
        line = line_base + getattr(node, "lineno", 0)
        self.uncertain_events.append(self.event_order[0])
        if any(item.line == line and item.detail == reason and item.fingerprint == fingerprint
               for item in self.opacities):
            return
        self.opacities.append(Opacity(self.spec, OPAQUE_PYTHON_KIND, line, reason, fingerprint))

    def _add_lease(self, port):
        order = self.event_order[0]
        uncertain = any(event < order for event in self.uncertain_events)
        if self.collect_leases and self.lease_taint == 0 and not uncertain:
            if port not in self.leases or order < self.leases[port]:
                self.leases[port] = order

    def _merge_leases(self, leases):
        for port, order in leases.items():
            if port not in self.leases or order < self.leases[port]:
                self.leases[port] = order

    def _merge_uncertain_events(self, events):
        self.uncertain_events.extend(events)

    def _finish_socket_listeners(self, line_base):
        for key, port, node, evidence, bind_order in self.socket_binds:
            listen_order = self.socket_listens.get(key)
            if listen_order is None:
                continue
            marker = (key, port, getattr(node, "lineno", 0))
            if marker in self._reported_socket_binds:
                continue
            self._reported_socket_binds.add(marker)
            self._record_usage(port, SOURCE_SETUP, node, line_base, evidence,
                               max(bind_order, listen_order))

    def _exec_body(self, body, env, line_base):
        for node in body:
            if not self._exec_stmt(node, env, line_base):
                return False
        return True

    def _note_assignment_target(self, target, env):
        if isinstance(target, (ast.Tuple, ast.List)):
            for item in target.elts:
                self._note_assignment_target(item, env)
            return
        base = target
        while isinstance(base, ast.Subscript):
            base = base.value
        if isinstance(target, ast.Subscript) and isinstance(base, ast.Name):
            env.setdefault("__mutated_names__", set()).add(base.id)
        if isinstance(target, ast.Name) and target.id == "port_guard":
            env["__port_guard_import_valid__"] = False
        if isinstance(target, ast.Attribute):
            canonical = canonical_dotted_name(target, env)
            if canonical == "port_guard" or canonical.startswith("port_guard."):
                env["__port_guard_import_valid__"] = False

    def _environment_assignment(self, target, env):
        if isinstance(target, ast.Attribute):
            resolved = resolve_ast(target, env)
            if canonical_dotted_name(resolved, env) == "os.environ":
                return True, UNKNOWN
            return False, None
        if not isinstance(target, ast.Subscript):
            return False, None
        resolved = resolve_ast(target.value, env)
        if canonical_dotted_name(resolved, env) != "os.environ":
            return False, None
        return True, eval_const(target.slice, env)

    def _note_environment_assignments(self, node, targets, env, line_base):
        for target in targets:
            is_environment, key = self._environment_assignment(target, env)
            if not is_environment:
                continue
            self._mark_opaque(node, line_base,
                              "environment mutation is outside the positive execution model")
            if key == "PATH" or key is UNKNOWN:
                env["__path_redirection_uncertain__"] = True

    def _exec_stmt(self, node, env, line_base):
        if self.analysis_budget[0] <= 0:
            if not self._budget_reported:
                self._budget_reported = True
                self._mark_opaque(node, line_base,
                                  "Python execution exceeds the bounded positive analysis model")
            return False
        self.analysis_budget[0] -= 1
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
            self._note_environment_assignments(node, node.targets, env, line_base)
            for target in node.targets:
                self._note_assignment_target(target, env)
                bind_target(target, value, env)
            return True
        if isinstance(node, ast.AnnAssign):
            if node.value is not None:
                self._exec_expr(node.value, env, line_base)
                value = eval_const(node.value, env)
                self._note_environment_assignments(node, [node.target], env, line_base)
                self._note_assignment_target(node.target, env)
                bind_target(node.target, value if value is not UNKNOWN else node.value, env)
            return True
        if isinstance(node, ast.AugAssign):
            self._exec_expr(node.value, env, line_base)
            self._note_environment_assignments(node, [node.target], env, line_base)
            self._note_assignment_target(node.target, env)
            if isinstance(node.target, ast.Name):
                env.setdefault("__mutated_names__", set()).add(node.target.id)
            return True
        if isinstance(node, ast.For):
            self._exec_expr(node.iter, env, line_base)
            values = eval_const(node.iter, env)
            if isinstance(values, (tuple, list)) and len(values) <= 16:
                if not values:
                    return True
                for value in values:
                    loop_env = dict(env)
                    bind_target(node.target, value, loop_env)
                    self._exec_body(node.body, loop_env, line_base)
            else:
                loop_env = dict(env)
                bind_target(node.target, UNKNOWN, loop_env)
                self.lease_taint += 1
                try:
                    self._exec_body(node.body, loop_env, line_base)
                finally:
                    self.lease_taint -= 1
            self._exec_body(node.orelse, dict(env), line_base)
            invalidate_bindings(env, node.body)
            return True
        if isinstance(node, ast.While):
            test = eval_const(node.test, env)
            if test is not False:
                self.lease_taint += 1
                try:
                    self._exec_body(node.body, dict(env), line_base)
                finally:
                    self.lease_taint -= 1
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
            self.lease_taint += 1
            try:
                self._exec_body(node.body, body_env, line_base)
                self._exec_body(node.orelse, else_env, line_base)
            finally:
                self.lease_taint -= 1
            invalidate_bindings(env, node.body)
            invalidate_bindings(env, node.orelse)
            return True
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for expression in node.decorator_list:
                self._exec_expr(expression, env, line_base)
            if node.decorator_list or isinstance(node, ast.AsyncFunctionDef):
                self._mark_opaque(node, line_base,
                                  "decorated or asynchronous callables cross an indirect Python execution boundary")
            for expression in list(node.args.defaults) + [item for item in node.args.kw_defaults if item is not None]:
                self._exec_expr(expression, env, line_base)
            env[node.name] = FunctionValue(node, dict(env))
            return True
        if isinstance(node, ast.ClassDef):
            for expression in list(node.bases) + list(node.decorator_list):
                self._exec_expr(expression, env, line_base)
            if node.decorator_list or node.keywords:
                self._mark_opaque(node, line_base,
                                  "class construction through decorators or metaclass keywords is opaque")
            for keyword in node.keywords:
                self._exec_expr(keyword.value, env, line_base)
            self._exec_body(node.body, dict(env), line_base)
            return True
        if isinstance(node, ast.Try):
            self.lease_taint += 1
            try:
                self._exec_body(node.body, dict(env), line_base)
                for handler in node.handlers:
                    self._exec_body(handler.body, dict(env), line_base)
                self._exec_body(node.orelse, dict(env), line_base)
                self._exec_body(node.finalbody, dict(env), line_base)
            finally:
                self.lease_taint -= 1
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
            self.lease_taint += 1
            try:
                self._exec_body(node.body, env, line_base)
            finally:
                self.lease_taint -= 1
            return True
        if isinstance(node, ast.Import):
            aliases = env.setdefault("__import_aliases__", {})
            self._register_imports(node, env)
            for alias in node.names:
                key = alias.asname or alias.name.split(".", 1)[0]
                aliases[key] = alias.name
                if alias.name == "port_guard":
                    valid = (bool(env.get("__port_guard_path_ok__"))
                             and "port_guard.py" not in self.server_files
                             and alias.asname is None)
                    env["__port_guard_import_valid__"] = valid
                    if not valid:
                        self._mark_opaque(node, line_base,
                                          "in-process port_guard import is not a direct pinned trusted import")
                elif local_python_import(alias.name):
                    self._mark_opaque(node, line_base,
                                      "plain local Python imports execute outside the positive module model")
            return True
        if isinstance(node, ast.ImportFrom):
            aliases = env.setdefault("__import_aliases__", {})
            self._register_imports(node, env)
            module = node.module or ""
            if module == "port_guard":
                env["__port_guard_import_valid__"] = False
                self._mark_opaque(node, line_base,
                                  "from-imported port_guard is not a direct pinned trusted import")
            elif local_python_import(module, node.level):
                self._mark_opaque(node, line_base,
                                  "plain local Python imports execute outside the positive module model")
            for alias in node.names:
                if alias.name == "*":
                    env["__star_import__"] = True
                    self._mark_opaque(node, line_base,
                                      "star imports make the Python execution namespace opaque")
                    continue
                key = alias.asname or alias.name
                aliases[key] = module + "." + alias.name if module else alias.name
            return True
        if isinstance(node, (ast.Pass, ast.Break, ast.Continue, ast.Global, ast.Nonlocal)):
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

    def _pin_repo_file(self, resolved):
        try:
            relative = resolved.relative_to(ROOT.resolve()).as_posix()
        except ValueError:
            return None
        if relative not in self.closure_blobs:
            try:
                self.closure_blobs[relative] = hash_file(resolved)
            except OSError:
                return None
        self.closure_refs.add("repo:" + relative)
        return relative

    def _pin_spec_payload(self, basename):
        if basename in self.payload_files:
            self.closure_refs.add("spec:" + basename)
            return True
        return False

    def _register_module_closure(self, module):
        if module == "port_guard":
            resolved = resolve_repo_file("tools/lib/port_guard.py")
            if resolved is not None:
                self._pin_repo_file(resolved)
            return
        root_name = (module or "").split(".", 1)[0] + ".py"
        self._pin_spec_payload(root_name)
        for relative in repo_python_module_paths(module):
            resolved = resolve_repo_file(relative)
            if resolved is not None:
                self._pin_repo_file(resolved)

    def _register_imports(self, node, env):
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        else:
            modules = [node.module or ""]
        for module in modules:
            self._register_module_closure(module)

    def _record_usage(self, port, source, node, line_base, evidence, order=None):
        if port is None:
            return
        if order is None:
            order = self.event_order[0]
        self.usages.append(Usage(self.spec, port, source,
                                 line_base + getattr(node, "lineno", 0), evidence, order))

    def _positive_python_call(self, node, func, env):
        if func in PYTHON_UNSAFE_ENVIRONMENT_CALLS:
            return False
        if func in PYTHON_SAFE_EXACT_CALLS or func.startswith(PYTHON_SAFE_CALL_PREFIXES):
            return True
        if subprocess_name(func) or func in SERVER_CONSTRUCTOR_NAMES:
            return True
        if func == "port_guard.reap_or_refuse":
            return True
        if isinstance(node.func, ast.Attribute):
            method = node.func.attr
            if method in PYTHON_SAFE_METHODS or method in PYTHON_SOCKET_METHODS:
                return True
        return False

    def _execute_call(self, node, env, line_base):
        self.event_order[0] += 1
        func = canonical_dotted_name(node.func, env)
        function = eval_const(node.func, env)
        if func in {"shutil.copy", "shutil.copyfile", "copy", "copyfile"} and len(node.args) == 2 and not node.keywords:
            source_path = eval_const(node.args[0], env)
            destination = node.args[1]
            if (isinstance(source_path, str) and os.path.basename(source_path).startswith("VMRunner")
                    and isinstance(destination, ast.Name)):
                env.setdefault("__runner_copy_names__", set()).add(destination.id)
        if isinstance(function, FunctionValue):
            self._call_function(function, node, env, line_base)
            return

        if func == "sys.path.insert" and len(node.args) >= 2:
            index = eval_const(node.args[0], env)
            inserted = eval_const(node.args[1], env)
            if (index == 0 and isinstance(inserted, str)
                    and inserted.replace("./", "", 1).strip("/") == "tools/lib"):
                env["__port_guard_path_ok__"] = True

        self._register_generated_write(node, env)

        if (isinstance(node.func, ast.Attribute)
                and node.func.attr in {"append", "extend", "insert"}
                and isinstance(node.func.value, ast.Name)):
            env.setdefault("__mutated_names__", set()).add(node.func.value.id)

        if (self.collect_leases and func == "port_guard.reap_or_refuse"
                and env.get("__port_guard_import_valid__")):
            port = None
            if node.args:
                port = fixed_port(eval_const(node.args[0], env))
            for keyword in node.keywords:
                if keyword.arg == "port":
                    port = fixed_port(eval_const(keyword.value, env))
            if port is not None:
                self._add_lease(port)

        leaf = subprocess_name(func)
        if leaf and (func.startswith("subprocess.") or "." not in func):
            self._handle_subprocess(node, env, line_base)

        listener_call = func in {
            "http.server.HTTPServer", "http.server.ThreadingHTTPServer",
            "socketserver.TCPServer", "socketserver.ThreadingTCPServer",
            "socket.create_server", "create_server",
        }
        if listener_call:
            if (not node.args or node.keywords
                    or any(isinstance(arg, ast.Starred) for arg in node.args)):
                self._mark_opaque(node, line_base,
                                  "server constructor binding is outside the canonical positional-address model")
            else:
                raw_port = self._address_tuple_port_raw(node.args[0], env)
                port = fixed_port(raw_port)
                if raw_port is UNKNOWN:
                    self._mark_opaque(node, line_base,
                                      "server constructor listener port is not statically known")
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
                raw_port = self._address_tuple_port_raw(node.args[0], env)
                port = fixed_port(raw_port)
                if kind != "udp":
                    if raw_port is UNKNOWN or kind == "unknown":
                        self._mark_opaque(node, line_base,
                                          "socket bind port or socket type is not statically known")
                    self.socket_binds.append((key, port, node, "bind fixed host listener", self.event_order[0]))
            elif method == "listen":
                self.socket_listens[key] = self.event_order[0]

        if func == "exec" and node.args:
            source = eval_const(node.args[0], env)
            if isinstance(source, str) and LISTENER_CUE_RE.search(source):
                self._exec_embedded_source(source, env, line_base, node)

        if not self._positive_python_call(node, func, env):
            self._mark_opaque(node, line_base,
                              "unrecognized Python callable is outside the positive execution model")

    def _exec_embedded_source(self, source, env, line_base, node):
        if self.depth >= 3:
            self._mark_opaque(node, line_base,
                              "nested dynamic Python execution exceeds the analysis boundary")
            return
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return
        child = PythonScanner(self.spec, self.server_files,
                              collect_leases=self.collect_leases,
                              depth=self.depth + 1, event_order=self.event_order,
                              closure_blobs=self.closure_blobs, payload_files=self.payload_files,
                              analysis_budget=self.analysis_budget)
        child.scan(source, line_base, env.get("__spec_lint_sys_argv__"))
        self.usages.extend(child.usages)
        self._merge_leases(child.leases)
        self._merge_uncertain_events(child.uncertain_events)
        self.opacities.extend(child.opacities)

    def _call_function(self, function, node, env, line_base):
        if self.depth >= 6:
            self._mark_opaque(node, line_base,
                              "helper call depth exceeds the canonical Python analysis boundary")
            return
        definition = function.node
        params = list(definition.args.posonlyargs) + list(definition.args.args)
        unsupported_binding = bool(
            definition.args.vararg or definition.args.kwarg or definition.args.kwonlyargs
            or definition.args.defaults or any(item is not None for item in definition.args.kw_defaults)
            or any(isinstance(arg, ast.Starred) for arg in node.args)
            or any(keyword.arg is None for keyword in node.keywords)
        )
        parameter_names = {parameter.arg for parameter in params}
        supplied_names = set()
        for keyword in node.keywords:
            if keyword.arg in supplied_names or (keyword.arg and keyword.arg not in parameter_names):
                unsupported_binding = True
            if keyword.arg:
                supplied_names.add(keyword.arg)
        if len(node.args) > len(params) or len(node.args) + len(supplied_names) < len(params):
            unsupported_binding = True
        if unsupported_binding:
            self._mark_opaque(node, line_base,
                              "helper call binding is outside the positive Python execution model")
        if not hasattr(self, "_listener_capability_cache"):
            self._listener_capability_cache = {}
        capability_key = id(definition)
        if capability_key not in self._listener_capability_cache:
            self._listener_capability_cache[capability_key] = ast_involves_listener_capability(definition)
        if (self._listener_capability_cache[capability_key]
                and any(isinstance(item, ast.Return) and item.value is not None
                        for item in ast.walk(definition))):
            self._mark_opaque(node, line_base,
                              "listener-capable factory or object-returning helper is opaque")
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
                                depth=child_depth, event_order=self.event_order,
                                closure_blobs=self.closure_blobs, payload_files=self.payload_files,
                              analysis_budget=self.analysis_budget)
        scanner.socket_binds = self.socket_binds
        scanner.socket_listens = self.socket_listens
        scanner._reported_socket_binds = self._reported_socket_binds
        scanner.lease_taint = self.lease_taint
        scanner.unit_source = self.unit_source
        if isinstance(definition, ast.Lambda):
            scanner._exec_expr(definition.body, call_env, line_base)
        else:
            scanner._exec_body(definition.body, call_env, line_base)
        self.usages.extend(scanner.usages)
        self._merge_leases(scanner.leases)
        self._merge_uncertain_events(scanner.uncertain_events)
        self.opacities.extend(scanner.opacities)

    def _address_tuple_port_raw(self, expr, env):
        if isinstance(expr, (ast.Tuple, ast.List)) and len(expr.elts) >= 2:
            return eval_const(expr.elts[1], env)
        value = eval_const(expr, env)
        if isinstance(value, (tuple, list)) and len(value) >= 2:
            return value[1]
        return UNKNOWN

    def _address_tuple_port(self, expr, env):
        return fixed_port(self._address_tuple_port_raw(expr, env))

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
        if not isinstance(content, str):
            return
        signature = infer_server_signature(content) or ServerSignature((), False)
        self.server_files[basename] = ServerFile(content, signature)
        if basename == "port_guard.py":
            env["__port_guard_import_valid__"] = False

    def _handle_subprocess(self, node, env, line_base):
        boundary_reasons = []
        positional = list(node.args)
        keywords = {}
        if any(isinstance(arg, ast.Starred) for arg in positional):
            boundary_reasons.append("starred subprocess arguments are outside the canonical argv model")
        for keyword in node.keywords:
            if keyword.arg is None:
                boundary_reasons.append("** subprocess keywords are outside the canonical argv model")
            elif keyword.arg in keywords:
                boundary_reasons.append("duplicated subprocess keywords are outside the canonical argv model")
            else:
                keywords[keyword.arg] = keyword.value

        command_expr = None
        if len(positional) > 1:
            boundary_reasons.append("extra positional subprocess parameters are outside the canonical argv model")
        if positional and "args" in keywords:
            boundary_reasons.append("subprocess argv is bound both positionally and by keyword")
        elif positional:
            command_expr = positional[0]
        elif "args" in keywords:
            command_expr = keywords["args"]

        if command_expr is None:
            if "executable" in keywords or positional or "args" in keywords:
                self._mark_opaque(node, line_base,
                                  "subprocess argv binding is outside the canonical model")
            return

        self._register_python_references(command_expr, env)
        if "executable" in keywords:
            boundary_reasons.append("executable override is outside the canonical subprocess argv model")
        if "cwd" in keywords or "env" in keywords:
            boundary_reasons.append("cwd/env overrides make the subprocess execution closure opaque")

        shell = False
        if "shell" in keywords:
            shell_value = eval_const(keywords["shell"], env)
            if shell_value is UNKNOWN:
                boundary_reasons.append("subprocess shell mode is not statically known")
            else:
                shell = bool(shell_value)

        command_value = eval_shell_string(command_expr, env) if shell else eval_const(command_expr, env)
        parts = []
        if shell:
            if not isinstance(command_value, str):
                boundary_reasons.append("shell=True command text is not statically known")
            else:
                try:
                    shell_tokens = shell_tokenize(command_value, line_base + getattr(node, "lineno", 0), self.spec)
                except ScanError:
                    shell_tokens = []
                    boundary_reasons.append("shell=True command text is outside the parseable shell model")
                if any(token.operator for token in shell_tokens):
                    boundary_reasons.append("shell=True operators are outside the canonical single-command model")
                parts = [ArgvPart(token.text, None, token.dynamic or bool(token.variables))
                         for token in shell_tokens if not token.operator]
        else:
            parts = argv_parts(command_expr, env)

        mutated = False
        if isinstance(command_expr, ast.Name) and command_expr.id in env.get("__mutated_names__", set()):
            mutated = True
        if not mutated:
            resolved = resolve_ast(command_expr, env)
            argv_names = {item.id for item in ast.walk(resolved) if isinstance(item, ast.Name)} if isinstance(resolved, ast.AST) else set()
            mutated = bool(argv_names & env.get("__mutated_names__", set()))
        if mutated:
            boundary_reasons.append("mutated child argv is outside the canonical static argv model")

        if not parts:
            self._mark_opaque(node, line_base,
                              "child argv is not a statically known finite sequence")
            return
        for reason in dict.fromkeys(boundary_reasons):
            self._mark_opaque(node, line_base, reason)

        canonical_boundary = not boundary_reasons
        enforced = enforced_subprocess(canonical_dotted_name(node.func, env), node, env)
        if self.collect_leases and enforced and canonical_boundary:
            self._scan_port_guard_lease(parts, env)
        self._scan_executed_argv(parts, env, node, line_base)


    def _scan_port_guard_lease(self, parts, env):
        if env.get("__path_redirection_uncertain__") or len(parts) not in {3, 4}:
            return
        first_python = parts[0].value is SYS_EXECUTABLE or argv_text(parts[0]) == sys.executable
        if not first_python:
            return
        guard_path = "tools/lib/port_guard.py"
        guard_abs = str(ROOT / guard_path).replace("\\", "/")
        guard_text = argv_text(parts[1])
        if not isinstance(guard_text, str):
            return
        normalized = guard_text.replace("\\", "/")
        if normalized.startswith("./"):
            normalized = normalized[2:]
        if normalized not in {guard_path, guard_abs}:
            return
        port = fixed_port(parts[2].value)
        if port is not None:
            self._add_lease(port)

    def _target_port(self, target, source, flag, node, line_base):
        text = argv_text(target)
        if text is None or target.dynamic:
            self._mark_opaque(node, line_base,
                              "%s port is not statically known in executed argv" % flag)
            return None
        return host_token_port(text, source)


    def _register_external_server(self, path_text):
        """Pin a repo or spec file and, when it is Python, make it available for scanning."""
        if not isinstance(path_text, str) or not path_text:
            return False
        spec_pinned = self._pin_spec_payload(os.path.basename(path_text))
        resolved = resolve_repo_file(path_text)
        if resolved is None:
            return spec_pinned
        self._pin_repo_file(resolved)
        if not resolved.name.endswith(".py"):
            return True
        try:
            source = resolved.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return False
        signature = infer_server_signature(source) or ServerSignature((), False)
        self.server_files[resolved.name] = ServerFile(source, signature)
        return True

    def _register_python_references(self, expr, env):
        """Best-effort dependency pinning even when argv construction is opaque."""
        roots = [expr]
        resolved_expr = resolve_ast(expr, env)
        if resolved_expr is not expr:
            roots.append(resolved_expr)

        def note(value):
            if isinstance(value, str) and (value.endswith(".py") or value.endswith(".pyw")):
                self._register_external_server(value)
            elif isinstance(value, (tuple, list)):
                for item in value:
                    note(item)

        for root in roots:
            if isinstance(root, ast.AST):
                for item in ast.walk(root):
                    if isinstance(item, ast.Constant):
                        note(item.value)
        note(eval_const(expr, env))


    KNOWN_NONLISTENER_BASENAMES = {"echo", "printf", "cat", "true", "false"}

    def _scan_executed_argv(self, parts, env, node, line_base):
        values = [argv_text(part) for part in parts]
        all_python_entries = []
        for index, part in enumerate(parts):
            text = argv_text(part)
            if isinstance(text, str):
                self._register_external_server(text)
            basename = argv_basename(part, env)
            if basename is None and part.expr is not None:
                for candidate in self.server_files:
                    if expr_mentions_text(part.expr, candidate, env):
                        basename = candidate
                        break
            if basename is not None:
                self._pin_spec_payload(basename)
            if basename not in self.server_files:
                self._register_external_server(text)
            if basename in self.server_files:
                all_python_entries.append((index, basename, self.server_files[basename]))

        peer_watch = (
            len(parts) > 3 and is_python_argv(parts[0])
            and argv_basename(parts[1], env) == "peer_watch.py"
        )
        if peer_watch:
            resolved_watch = resolve_repo_file("user/go/browser/peer_watch.py")
            trusted_watch = False
            if resolved_watch is not None:
                self._pin_repo_file(resolved_watch)
                try:
                    trusted_watch = hash_file(resolved_watch) == PEER_WATCH_SHA256
                except OSError:
                    trusted_watch = False
            if not trusted_watch:
                self._mark_opaque(node, line_base,
                                  "peer_watch wrapper is not the pinned transparent argv-forwarding implementation")
                return
            if len(parts) <= 3:
                self._mark_opaque(node, line_base,
                                  "peer_watch child argv is outside the pinned argv-forwarding model")
                return
            self._scan_executed_argv(parts[3:], env, node, line_base)
            return
        executable_index = 0
        executable_base = argv_basename(parts[executable_index], env) if executable_index < len(parts) else None
        known_nonlistener = executable_base in self.KNOWN_NONLISTENER_BASENAMES
        runner_copy = bool(
            parts and isinstance(parts[0].expr, ast.Name)
            and parts[0].expr.id in env.get("__runner_copy_names__", set())
        )
        runner = peer_watch or runner_copy or any(
            (argv_basename(part, env) or "").startswith("VMRunner") for part in parts
        )

        normalized_values = []
        for value in values:
            if not isinstance(value, str):
                normalized_values.append("")
                continue
            normalized = value.replace("\\", "/")
            if normalized.startswith("./"):
                normalized = normalized[2:]
            normalized_values.append(normalized)
        guard_path = "tools/lib/port_guard.py"
        guard_abs = str(ROOT / guard_path).replace("\\", "/")
        port_guard_cli = (
            bool(parts) and is_python_argv(parts[0])
            and any(value in {guard_path, guard_abs} for value in normalized_values[1:])
        )

        python_script_indexes = []
        python_invocation = bool(parts) and is_python_argv(parts[0])
        python_boundary_bad = False
        if python_invocation:
            script_index = None
            harmless_options = {"-B", "-E", "-I", "-O", "-OO", "-s", "-S", "-u", "-q"}
            for index in range(1, len(parts)):
                text = values[index]
                basename = argv_basename(parts[index], env)
                if text in {"-c", "-m"}:
                    python_boundary_bad = True
                    break
                if isinstance(basename, str) and basename.endswith(".py"):
                    script_index = index
                    break
                if isinstance(text, str) and text in harmless_options:
                    continue
                break
            if python_boundary_bad:
                self._mark_opaque(node, line_base,
                                  "python -c/-m child execution is outside the canonical file-closure model")
            elif script_index is None:
                self._mark_opaque(node, line_base,
                                  "python child has no statically analyzable script file")
            else:
                python_script_indexes.append(script_index)
        elif isinstance(executable_base, str) and executable_base.endswith(".py"):
            python_script_indexes.append(executable_index)

        executable_entries = []
        for script_index in python_script_indexes:
            basename = argv_basename(parts[script_index], env)
            if basename not in self.server_files:
                self._register_external_server(argv_text(parts[script_index]))
            if basename in self.server_files:
                executable_entries.append((script_index, basename, self.server_files[basename]))
            else:
                self._mark_opaque(node, line_base,
                                  "python child file cannot be resolved inside the pinned repo/spec closure")

        script_index_set = set(python_script_indexes)
        if any(
            (argv_text(part) is None or part.dynamic)
            and not (index in script_index_set and argv_basename(part, env) in self.server_files)
            for index, part in enumerate(parts)
        ):
            self._mark_opaque(node, line_base,
                              "child argv contains values outside the constant model")

        if port_guard_cli:
            # port_guard is the lease primitive this lint trusts and validates
            # directly; scanning its implementation as an ordinary child would
            # recursively condemn the lease mechanism itself.
            executable_entries = []
        python_child = bool(executable_entries)
        flintd = isinstance(executable_base, str) and executable_base.startswith("flintd")
        recognized_executable = bool(
            known_nonlistener or runner or port_guard_cli or python_child or flintd
        )
        if not recognized_executable:
            self._mark_opaque(node, line_base,
                              "child executable is outside the canonical listener analysis model")

        runner_flag_seen = False
        for index, value in enumerate(values):
            if value not in {"--console-tcp", "--net-tcp-respond-relay"}:
                continue
            runner_flag_seen = True
            if not runner or known_nonlistener:
                continue
            if index + 1 >= len(values):
                continue
            source = SOURCE_CONSOLE if value == "--console-tcp" else SOURCE_RELAY
            port = self._target_port(parts[index + 1], source, value, node, line_base)
            self._record_usage(port, source, node, line_base,
                               "%s %s" % (value, values[index + 1]))
        if runner_flag_seen and not runner and not known_nonlistener:
            self._mark_opaque(node, line_base,
                              "runner-specific listener flags appear in an unsupported executable invocation")

        serverish = any(entry[2].signature.port_flag for entry in executable_entries)
        listen_serverish = serverish or flintd
        for index, value in enumerate(values):
            if value == "--listen":
                if index + 1 >= len(values):
                    continue
                if known_nonlistener:
                    continue
                if not listen_serverish:
                    self._mark_opaque(node, line_base,
                                      "--listen appears in argv whose executable is not a canonical server")
                    continue
                port = self._target_port(parts[index + 1], SOURCE_SETUP, value, node, line_base)
                self._record_usage(port, SOURCE_SETUP, node, line_base,
                                   "--listen %s" % values[index + 1])
            elif isinstance(value, str) and value.startswith("--listen="):
                if known_nonlistener:
                    continue
                if not listen_serverish:
                    self._mark_opaque(node, line_base,
                                      "--listen appears in argv whose executable is not a canonical server")
                    continue
                port = host_token_port(value.split("=", 1)[1], SOURCE_SETUP)
                self._record_usage(port, SOURCE_SETUP, node, line_base, value)
            elif serverish and value == "--port":
                if index + 1 >= len(values):
                    continue
                port_text = values[index + 1]
                if port_text is None or parts[index + 1].dynamic:
                    self._mark_opaque(node, line_base,
                                      "--port value is not statically known in executed server argv")
                    continue
                self._record_usage(fixed_port(port_text), SOURCE_SETUP, node, line_base,
                                   "--port %s" % port_text)
            elif serverish and isinstance(value, str) and value.startswith("--port="):
                self._record_usage(fixed_port(value.split("=", 1)[1]), SOURCE_SETUP,
                                   node, line_base, value)

        for script_index, basename, server in executable_entries:
            for position in server.signature.positions:
                arg_index = script_index + position
                if arg_index >= len(parts):
                    continue
                target = parts[arg_index]
                text = argv_text(target)
                if text is None or target.dynamic:
                    self._mark_opaque(node, line_base,
                                      "%s sys.argv[%d] listener port is not statically known" % (basename, position))
                    continue
                self._record_usage(fixed_port(text), SOURCE_SETUP, node, line_base,
                                   "%s sys.argv[%d] listener port" % (basename, position))
            self._scan_server_file(server, parts[script_index:], node, line_base)


    def _scan_server_file(self, server, parts, node, line_base):
        if self.depth >= 3:
            self._mark_opaque(node, line_base,
                              "transitive Python child depth exceeds the canonical analysis boundary")
            return
        argv_values = [part.value for part in parts]
        child = PythonScanner(self.spec, self.server_files,
                              collect_leases=self.collect_leases,
                              depth=self.depth + 1, event_order=self.event_order,
                              closure_blobs=self.closure_blobs, payload_files=self.payload_files,
                              analysis_budget=self.analysis_budget)
        child.scan(server.source, line_base, argv_values)
        self.usages.extend(child.usages)
        self._merge_leases(child.leases)
        self._merge_uncertain_events(child.uncertain_events)
        self.opacities.extend(child.opacities)


def scan_spec(path):
    path = Path(path)
    spec = path.name[:-5] if path.name.endswith(".spec") else path.stem
    commands, heredocs = parse_spec(path)
    leases = {}
    event_order = [0]

    server_files = {}
    closure_blobs = {}
    payload_files = {}
    for heredoc in heredocs:
        if heredoc.kind in {"file", "shell-payload"}:
            payload_files[os.path.basename(heredoc.name)] = heredoc
        if heredoc.kind != "file" or not heredoc.name.endswith(".py"):
            continue
        signature = infer_server_signature(heredoc.body) or ServerSignature((), False)
        server_files[os.path.basename(heredoc.name)] = ServerFile(heredoc.body, signature)

    usages, opacities = scan_dsl(spec, commands, payload_files=payload_files)

    for heredoc in heredocs:
        if heredoc.prefix_opaque:
            opacities.append(Opacity(
                spec, OPAQUE_SHELL_KIND, heredoc.opener_line, heredoc.prefix_opaque,
                fingerprint_text("shell-heredoc", heredoc.prefix + "\0" + heredoc.body),
            ))

    for heredoc in heredocs:
        if heredoc.kind == "file" and heredoc.name.endswith(".py") and heredoc.expands:
            opacities.append(Opacity(
                spec, OPAQUE_PYTHON_KIND, heredoc.opener_line,
                "unquoted vgate_file expansion makes Python execution text dynamic",
                fingerprint_text("python-file", heredoc.name + "\0" + python_fingerprint(heredoc.body)),
            ))

    for heredoc in heredocs:
        if heredoc.kind not in {"setup", "assert"}:
            continue
        if heredoc.expands:
            opacities.append(Opacity(
                spec, OPAQUE_PYTHON_KIND, heredoc.opener_line,
                "unquoted heredoc expansion makes Python execution text dynamic",
                fingerprint_text("python-unit", heredoc.name + "\0" + python_fingerprint(heredoc.body)),
            ))
            continue
        scanner = PythonScanner(
            spec,
            server_files=server_files,
            collect_leases=heredoc.kind == "setup", event_order=event_order,
            closure_blobs=closure_blobs, payload_files=payload_files,
        )
        scanner.scan(heredoc.body, heredoc.opener_line)
        usages.extend(scanner.usages)
        for port, order in scanner.leases.items():
            if port not in leases or order < leases[port]:
                leases[port] = order
        for opacity in scanner.opacities:
            opacities.append(Opacity(
                opacity.spec, opacity.kind, opacity.line, opacity.detail,
                fingerprint_text("python-unit", heredoc.name + "\0" + opacity.fingerprint),
            ))

    merged_opacities = {}
    for opacity in opacities:
        key = (opacity.kind, opacity.fingerprint)
        if key not in merged_opacities:
            merged_opacities[key] = opacity
            continue
        current = merged_opacities[key]
        details = sorted(set(current.detail.split("; ") + opacity.detail.split("; ")))
        merged_opacities[key] = Opacity(
            opacity.spec, opacity.kind, min(current.line, opacity.line),
            "; ".join(details), opacity.fingerprint,
        )
    opacities = list(merged_opacities.values())

    primary = {}
    for usage in usages:
        key = (usage.port, usage.source)
        if key not in primary or usage.line < primary[key].line:
            primary[key] = usage
    return SpecScan(list(primary.values()), leases, opacities)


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
            usage = primary[port]
            lease_order = scan.leases.get(port)
            if lease_order is not None and lease_order < usage.order:
                continue
            kind = UNLEASED_KIND_PREFIX + usage.source
            if lease_order is None:
                detail = "fixed host listener (%s) has no port_guard lease: %s"
            else:
                detail = "fixed host listener (%s) starts before its port_guard lease: %s"
            findings.append(Finding(
                spec, port, kind, usage.line,
                detail % (usage.source, usage.evidence),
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
    for spec in sorted(scans):
        for opacity in scans[spec].opacities or []:
            findings.append(Finding(
                spec, OPAQUE_PORT, opacity.kind, opacity.line,
                opacity.detail, opacity.fingerprint,
            ))
    unique = {finding.key: finding for finding in findings}
    return sorted(unique.values(), key=lambda item: item.key), scans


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
            if fields == ["spec", "port", "kind", "reason", "fingerprint"]:
                continue
            raise ValueError(
                "%s:%d: baseline must use schema v2 header spec/port/kind/reason/fingerprint"
                % (path, lineno))
        if len(fields) != 5:
            raise ValueError("%s:%d: baseline row must have exactly five schema-v2 fields" % (path, lineno))
        spec, port_text, kind, reason, fingerprint = fields
        if kind in OPAQUE_KINDS:
            if port_text != "0":
                raise ValueError("%s:%d: opaque baseline row must use port 0" % (path, lineno))
            port = 0
            if not re.fullmatch(r"[0-9a-f]{16,64}", fingerprint):
                raise ValueError("%s:%d: opaque baseline row has no content fingerprint" % (path, lineno))
        elif kind in EXACT_BASELINE_KINDS:
            port = fixed_port(port_text)
            if fingerprint != NO_FINGERPRINT:
                raise ValueError("%s:%d: exact baseline row fingerprint must be '-'" % (path, lineno))
        else:
            port = None
        if not spec or port is None:
            raise ValueError("%s:%d: malformed baseline key %r/%r/%r" % (path, lineno, spec, port_text, kind))
        if not reason.strip():
            raise ValueError("%s:%d: baseline row has no stated reason" % (path, lineno))
        key = (spec, port, kind, fingerprint)
        if key in rows:
            raise ValueError("%s:%d: duplicate baseline key %s/%d/%s" % (path, lineno, spec, port, kind))
        rows[key] = reason
    return rows


def baseline_rows(findings):
    rows = []
    for finding in sorted(findings, key=lambda item: item.key):
        if finding.kind in OPAQUE_KINDS:
            reason = "pre-M226d opaque listener-capable execution; rewrite canonically or lease and migrate exact lanes"
        else:
            reason = "pre-M226d fixed host listener; migrate this lane to port_guard"
        rows.append("%s\t%d\t%s\t%s\t%s" % (
            finding.spec, finding.port, finding.kind, reason, finding.fingerprint,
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
        print("spec\tport\tkind\treason\tfingerprint")
        for row in baseline_rows(findings):
            print(row)
        return 0

    try:
        baseline = read_baseline(args.baseline)
    except ValueError as error:
        sys.stderr.write("spec-lint: %s\n" % error)
        return 2

    baseline_keys = set(baseline)
    finding_keys = {finding.key for finding in findings}
    new = [finding for finding in findings if finding.key not in baseline_keys]
    stale = sorted(baseline_keys - finding_keys)
    spec_count = len(list(spec_dir.glob('*.spec')))
    print("spec-lint: %d spec(s); %d finding(s), %d baseline entries, %d new, %d stale"
          % (spec_count, len(findings), len(baseline), len(new), len(stale)))
    for finding in new:
        print("spec-lint: NEW %s %s port=%d line=%d fingerprint=%s — %s"
              % (finding.spec, finding.kind, finding.port,
                 finding.line, finding.fingerprint, finding.detail))
    for spec, port, kind, fingerprint in stale:
        print("spec-lint: STALE %s %s port=%d fingerprint=%s — baseline row no longer matches a finding"
              % (spec, kind, port, fingerprint))
    if not new and not stale:
        print("spec-lint: OK — no fixed host-listener or opacity finding outside the baseline")
        return 0
    print("spec-lint: FAIL — lease the lane through tools/lib/port_guard.py, "
          "choose a fresh port, rewrite opaque execution canonically, or extend "
          "spec-lint-baseline.tsv with a stated reason; remove stale rows")
    return 1


if __name__ == "__main__":
    sys.exit(main())
