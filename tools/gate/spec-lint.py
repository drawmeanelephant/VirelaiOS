"""spec-lint.py -- class-A host-listener lease ratchet for vgate specs.

The class-B fleet runs on one host in parallel worktrees, so a fixed host
TCP port is a lane. This lint scans the declarative spec fleet without
booting anything and reports two hazards:

  * a fixed host listener whose port is not leased through the declarative
    `vgate_lease` harness mechanism;
  * the same fixed host listener port in two different specs, leased or not.

Trust boundary (M226d repair): the committed spec text is input, not proof of
execution. Shell expansion, globbing, control flow, redirection, cwd, the
filesystem, Python imports, module objects, `sys.executable`, object identity,
and child argv are all mutable unless the scanner recognizes a small literal
form exactly. Ignored build products are runtime inputs, never silent
fingerprint inputs. Only committed repository files and literal `vgate_file`
payloads are content-pinned.

The positive shell subset is deliberately small: a direct literal
`vgate_run`/`vgate_checkpoint` command and a direct literal `vgate_lease
PORT` declaration. Every other shell command, including ordinary shell
control flow and seemingly safe builtins, is opaque because sourcing a spec
executes shell in one shared mutable context. Shell opaque fingerprints pin
the spec's whole shell command surface plus its literal payload files: shell
state and redirection-generated files are shared, so narrower closures are
not sound.

Python exact rows are extraction rows, not safety proof. The scanner still
extracts fixed ports from immutable literal argv, direct socket bind/listen
flow, and pinned Python file children where those forms are visible. Python
lease-shaped execution never suppresses a lane: `vgate_lease` is the only
lease proof. Attribute/subscript/in-place mutation, reflection, dynamic code
or imports, cwd/environment mutation, and mutable-sequence operations make
the containing Python unit opaque. Any other listener-capable execution
outside the positive execution model is opaque as well. Opaque rows mean
"the lint cannot prove the fixed-port surface here", never "there is no
listener".

Opaque Python fingerprints pin the normalized execution unit plus the
statically identified closure it tolerates: literal spec payloads, spawned
or imported Python files, transitive local imports, and exact committed-repo
references. Path dependency inference is membership in the committed-file
set, not filesystem probing of arbitrary string constants. Missing or
unpinned execution closure is an opacity/scan error rather than clean.

The ratchet uses baseline schema v2: `(spec, port, kind, fingerprint)`, with
`-` as the fingerprint for exact fixed-port rows. Exact rows remain the
migration worklist. Opaque rows content-pin today's unavoidable opaque units
so editing one cannot invisibly expand the accepted surface. Every baseline
row must match a current finding; stale rows fail rather than pre-authorizing
a future violation.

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
import posixpath
import re
import subprocess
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
PORT_RE = re.compile(r"^[0-9]+$")
SIGNED_UINT16_RE = re.compile(r"^([+-]?)([0-9]+)$")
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
    delimiter: str = ""
    delimiter_bare: bool = False
    strip_tabs: bool = False


@dataclass(frozen=True)
class ShellToken:
    text: str
    dynamic: bool = False
    operator: bool = False
    expansions: tuple = ()
    variables: tuple = ()


@dataclass(frozen=True)
class ShellRedirection:
    operator: str
    target: str
    dynamic: bool
    line: int


@dataclass(frozen=True)
class ShellCommand:
    words: tuple
    line: int
    separators: tuple = ()
    redirections: tuple = ()
    background: bool = False
    subshell: bool = False
    pipeline: bool = False
    conditional: bool = False
    control: bool = False
    assignment_prefix: bool = False
    parent_simple: bool = False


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


@dataclass(frozen=True)
class HostPathRef:
    """Lexically normalized host path in the scanner's execution model.

    `root` is the harness cwd (the repository root), `run` is the symbolic
    per-gate RUN_DIR, and `repo` is a committed repository file resolved
    through the real filesystem (including symlink resolution). `abs` paths
    outside the repo are identities only; they are never trusted content.
    """
    base: str
    path: str

    @property
    def key(self):
        return self.base + ":" + self.path


@dataclass
class SpecScan:
    usages: list
    leases: set
    opacities: list = None


def swift_uint16_value(text):
    """Value accepted by Swift's UInt16(String) decimal initializer.

    Observed VMRunner behavior accepts ASCII digits with one optional leading
    plus (and accepts negative zero), rejects whitespace and non-ASCII digits,
    and range-checks the mathematical value after arbitrary leading zeroes.
    """
    if not isinstance(text, str):
        return None
    match = SIGNED_UINT16_RE.match(text)
    if not match:
        return None
    sign, digits = match.groups()
    value = int(digits)
    if sign == "-":
        value = -value
    return value if 0 <= value <= 65535 else None


def fixed_port(value):
    """A numeric TCP port in 1..65535, or None. Port 0 is deliberately dynamic."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        port = value
    elif isinstance(value, str):
        port = swift_uint16_value(value)
        if port is None:
            return None
    else:
        return None
    return port if 1 <= port <= 65535 else None


def lease_port(value):
    """The digits-only grammar enforced by vgate_lease in vgate.sh."""
    if not isinstance(value, str) or not PORT_RE.match(value):
        return None
    port = int(value)
    return port if 1 <= port <= 65535 else None


def uint16_field(text):
    return swift_uint16_value(text)


def host_token_port(token, source):
    """Parse the numeric port from a console or relay host token."""
    if not isinstance(token, str):
        return None
    parts = token.split(":")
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
        if c == "\n" and not array_depth:
            operator("\n")
            i += 1
            continue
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
        if c in "*?[]{}" or (c == "~" and not buf):
            dynamic = True
        buf.append(c)
        i += 1
    if array_depth:
        raise ScanError("%s:%d: unterminated shell array assignment" % (spec, line_no))
    flush()
    return tokens

def shell_commands(logical, spec):
    """Split shell into simple-command surface plus conservative structure.

    The positive DSL subset is a direct parent-shell simple command. Shell has
    the opposite default: separators, subshells, pipelines, conditionals,
    redirection, wrappers, and control flow all change whether a function call
    mutates the harness arrays or merely executes in a child/conditional
    context. This parser therefore keeps structural facts on every command and
    deliberately over-approximates within a logical line: if a line contains a
    shell control operator, no command on that line is positive-simple.
    """
    commands = []
    separator_names = {";", "&", "&&", "|", "||", "(", ")", "\n"}
    redirection_names = {"<", ">", "<<", ">>", "<<<", "<&", ">&", ">|", "<>"}
    control_openers = {"if", "while", "until", "for", "select", "case"}
    control_closers = {"fi", "done", "esac"}
    control_words = control_openers | control_closers | {
        "then", "do", "else", "elif", "in", "{", "}", "!",
    }
    control_depth = 0
    group_depth = 0
    mismatched_close = False
    last_line = 1

    def malformed(line_no, reason):
        token = ShellToken("__malformed_shell_control__" + reason, False, False)
        commands.append(ShellCommand((token,), line_no, control=True))

    for line_no, line in logical:
        last_line = line_no
        tokens = shell_tokenize(line, line_no, spec)
        segments = []
        current = []
        separators = []
        line_marks = []

        def emit():
            nonlocal current
            if current:
                segments.append(current)
                current = []

        for token in tokens:
            if token.operator and token.text in separator_names:
                separators.append(token.text)
                emit()
                continue
            current.append(token)
            if not token.operator and token.text in control_words:
                line_marks.append(token.text)
        emit()

        line_has_parens = "(" in separators or ")" in separators
        line_background = "&" in separators
        line_pipeline = "|" in separators
        line_conditional_operator = "&&" in separators or "||" in separators
        line_control = bool(line_marks)
        line_conditional = (
            control_depth > 0 or line_control or line_conditional_operator
        )
        line_subshell = group_depth > 0 or line_has_parens

        for segment in segments:
            redirections = []
            for index, token in enumerate(segment):
                if not token.operator or token.text not in redirection_names:
                    continue
                target = ""
                target_dynamic = True
                if index + 1 < len(segment) and not segment[index + 1].operator:
                    target = segment[index + 1].text
                    target_dynamic = segment[index + 1].dynamic
                redirections.append(ShellRedirection(
                    token.text, target, target_dynamic, line_no,
                ))

            words = tuple(segment)
            executable_index = shell_executable_index(words)
            assignment_prefix = executable_index not in (None, 0)
            control = bool(words and words[0].text in control_words)
            structured = bool(
                separators or redirections or line_background or line_subshell
                or line_pipeline or line_conditional or control or assignment_prefix
            )
            commands.append(ShellCommand(
                words,
                line_no,
                separators=tuple(separators),
                redirections=tuple(redirections),
                background=line_background,
                subshell=line_subshell,
                pipeline=line_pipeline,
                conditional=line_conditional,
                control=control,
                assignment_prefix=assignment_prefix,
                parent_simple=bool(words) and not structured,
            ))

        for mark in line_marks:
            if mark in control_openers:
                control_depth += 1
            elif mark in control_closers:
                if control_depth <= 0:
                    mismatched_close = True
                else:
                    control_depth -= 1
        for separator in separators:
            if separator == "(":
                group_depth += 1
            elif separator == ")" and group_depth > 0:
                group_depth -= 1

    if mismatched_close:
        malformed(last_line, "-unmatched-close")
    if control_depth or group_depth:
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
                body.append(candidate)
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
                    name = normalize_posix_path_text(payload_path)
                else:
                    name = "shell-payload-%d" % len(heredocs)
            body_text = "\n".join(body) + "\n"
            expands = bare_delimiter and ("$" in body_text or "`" in body_text)
            heredocs.append(Heredoc(
                kind, name, body_text, lineno, expands,
                prefix=prefix, payload_path=payload_path, prefix_opaque=prefix_opaque,
                delimiter=delimiter, delimiter_bare=bare_delimiter,
                strip_tabs=strip_tabs,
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


_TRACKED_REPO_FILES = None
_TRACKED_REPO_FILES_READY = False


def tracked_repo_files():
    global _TRACKED_REPO_FILES, _TRACKED_REPO_FILES_READY
    if _TRACKED_REPO_FILES_READY:
        return _TRACKED_REPO_FILES
    _TRACKED_REPO_FILES_READY = True
    if (ROOT / ".git").exists():
        try:
            result = subprocess.run(
                ["git", "-C", str(ROOT), "ls-files", "-z"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                timeout=20, check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise ScanError("cannot classify the committed repository closure: %s" % error)
        if result.returncode != 0:
            detail = result.stderr.decode("utf-8", "replace").strip()
            raise ScanError("cannot classify the committed repository closure: %s" % detail)
        _TRACKED_REPO_FILES = frozenset(
            item for item in result.stdout.decode("utf-8", "surrogateescape").split("\0") if item
        )
        return _TRACKED_REPO_FILES

    found = []
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = sorted(name for name in dirs if name not in REPO_PRUNE_DIRS)
        for name in sorted(files):
            path = Path(base) / name
            try:
                found.append(path.relative_to(ROOT).as_posix())
            except ValueError:
                continue
    _TRACKED_REPO_FILES = frozenset(found)
    return _TRACKED_REPO_FILES


def repo_python_files():
    """Return repo-relative Python paths once, for dependency pinning."""
    global _REPO_PYTHON_FILES
    if _REPO_PYTHON_FILES is not None:
        return _REPO_PYTHON_FILES
    _REPO_PYTHON_FILES = tuple(sorted(
        relative for relative in tracked_repo_files() if relative.endswith(".py")
    ))
    return _REPO_PYTHON_FILES


def hash_file(path):
    try:
        stat = os.stat(path)
        key = (str(path), stat.st_ino, stat.st_size, stat.st_mtime_ns)
    except OSError:
        key = (str(path), None, None, None)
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
    if len(path_text) > 1024 or any(len(part) > 255 for part in Path(path_text).parts):
        return None
    candidate = Path(path_text)
    if not candidate.is_absolute():
        candidate = ROOT / candidate
    try:
        resolved = candidate.resolve()
        relative = resolved.relative_to(ROOT.resolve()).as_posix()
    except (OSError, ValueError):
        return None
    if relative not in tracked_repo_files():
        return None
    try:
        if not resolved.is_file():
            return None
    except OSError:
        return None
    return resolved


def exact_tracked_reference(value):
    if not isinstance(value, str) or not value or "\x00" in value or len(value) > 1024:
        return None
    normalized = value.replace("\\", "/")
    root_prefix = str(ROOT).replace("\\", "/").rstrip("/") + "/"
    if normalized.startswith(root_prefix):
        normalized = normalized[len(root_prefix):]
    while normalized.startswith("./"):
        normalized = normalized[2:]
    if normalized in tracked_repo_files():
        return normalized
    return None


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


def python_closure_digest(refs, payload_files):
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
        normalized = normalized_spec_payload_name(value)
        if normalized is not None and normalized in payload_files:
            add_ref("spec:" + normalized)
        relative = exact_tracked_reference(value)
        if relative is not None:
            add_ref("repo:" + relative)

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
                    dotted = alias.name.replace(".", "/")
                    for candidate in (dotted + ".py", dotted + "/__init__.py"):
                        if candidate in payload_files:
                            add_ref("spec:" + candidate)
                    for relative in repo_python_module_paths(alias.name):
                        add_ref("repo:" + relative)
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                dotted = module.replace(".", "/")
                for candidate in (dotted + ".py", dotted + "/__init__.py"):
                    if candidate in payload_files:
                        add_ref("spec:" + candidate)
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
    return digest


def normalize_posix_path_text(text):
    if not isinstance(text, str) or not text:
        return ""
    normalized = posixpath.normpath(text)
    return "" if normalized == "." else normalized


def normalized_shell_target(path_text):
    normalized = normalize_posix_path_text(path_text)
    if not normalized:
        return ""
    if normalized.startswith("/"):
        return "abs:" + normalized
    return "root:" + normalized


def normalized_vgate_payload_name(name):
    return normalize_posix_path_text(name)


def payload_closure_identity(payload):
    if payload.kind == "file":
        return "run:" + normalized_vgate_payload_name(payload.name)
    if payload.kind == "shell-payload":
        return normalized_shell_target(payload.payload_path or payload.name)
    return payload.kind + ":" + normalize_posix_path_text(payload.name)


def shell_redirection_entries(tokens, line_no):
    redirection_names = {"<", ">", "<<", ">>", "<<<", "<&", ">&", ">|", "<>"}
    entries = []
    for index, token in enumerate(tokens):
        if not token.operator or token.text not in redirection_names:
            continue
        target = ""
        dynamic = True
        if index + 1 < len(tokens) and not tokens[index + 1].operator:
            target = tokens[index + 1].text
            dynamic = tokens[index + 1].dynamic
        entries.append([
            token.text,
            target,
            normalized_shell_target(target),
            dynamic,
            line_no,
        ])
    return entries


def shell_command_shape(command):
    return {
        "words": [
            {
                "flavor": "op" if word.operator else "dyn" if word.dynamic else "lit",
                "text": word.text,
                "variables": list(word.variables),
                "expansions": list(word.expansions),
            }
            for word in command.words
        ],
        "separators": list(command.separators),
        "redirections": [
            [item.operator, item.target, normalized_shell_target(item.target), item.dynamic]
            for item in command.redirections
        ],
        "background": command.background,
        "subshell": command.subshell,
        "pipeline": command.pipeline,
        "conditional": command.conditional,
        "control": command.control,
        "assignment_prefix": command.assignment_prefix,
        "parent_simple": command.parent_simple,
    }


def shell_shape_text(command):
    return json.dumps(
        shell_command_shape(command),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )


def shell_command_fingerprint(command, closure=""):
    return fingerprint_text("shell", closure + "\x1e" + shell_shape_text(command))


def replace_simple_shell_variable(text, name, value):
    braced = re.sub(r"\$\{" + re.escape(name) + r"\}", lambda _: value, text)
    return re.sub(r"\$" + re.escape(name) + r"(?![A-Za-z0-9_])", lambda _: value, braced)


def static_shell_scalar(text):
    if re.search(r"[$`*?\[\]{}]", text):
        return False
    return not text.startswith("~")


def expand_shell_static_text(text, values, limit=32):
    variants = [text]
    for name in shell_variable_names(text):
        replacements = values.get(name)
        if not replacements:
            return []
        expanded = []
        for variant in variants:
            for replacement in replacements:
                expanded.append(replace_simple_shell_variable(variant, name, replacement))
                if len(expanded) >= limit:
                    break
            if len(expanded) >= limit:
                break
        variants = expanded[:limit]
    result = []
    for variant in variants:
        if static_shell_scalar(variant) and variant not in result:
            result.append(variant)
    return result


def shell_assignment_values(commands):
    env = {}
    all_values = {}
    assignment_re = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)(\+)?=(.*)$")
    assignment_builtins = {"export", "local", "declare", "typeset"}

    def remember(name, values):
        stored = all_values.setdefault(name, [])
        for value in values:
            if value not in stored:
                stored.append(value)

    def candidate_tokens(command):
        words = list(command.words)
        if not words or words[0].operator:
            return []
        if words[0].text in assignment_builtins and not words[0].dynamic:
            return words[1:]
        index = 0
        while index < len(words) and assignment_re.match(words[index].text):
            index += 1
        return words[:index]

    for command in commands:
        for token in candidate_tokens(command):
            if token.operator or token.expansions:
                continue
            match = assignment_re.match(token.text)
            if not match:
                continue
            name, append, rhs = match.groups()
            if rhs.startswith("("):
                env.pop(name, None)
                continue
            expanded = expand_shell_static_text(rhs, env)
            if not expanded:
                env.pop(name, None)
                continue
            if append:
                bases = env.get(name) or [""]
                values = []
                for base in bases:
                    for item in expanded:
                        values.append(base + item)
            else:
                values = expanded
            env[name] = values
            remember(name, values)
    return all_values


def shell_logical_lines(source):
    logical = []
    pending = ""
    pending_line = None
    for lineno, line in enumerate(source.splitlines(), 1):
        candidate = (pending + "\n" + line) if pending else line
        if pending_line is None:
            pending_line = lineno
        if shell_open_quote(candidate) or candidate.rstrip().endswith("\\"):
            pending = candidate
        else:
            logical.append((pending_line, candidate))
            pending = ""
            pending_line = None
    if pending:
        logical.append((pending_line or len(source.splitlines()), pending))
    return logical


_SHELL_REFERENCE_CACHE = {}


def shell_reference_texts(source, spec, depth=0):
    if depth >= 4:
        return []
    cache_key = (
        depth,
        hashlib.sha256(source.encode("utf-8", "replace")).hexdigest(),
        len(source),
    )
    cached = _SHELL_REFERENCE_CACHE.get(cache_key)
    if cached is not None:
        return list(cached)
    try:
        commands = shell_commands(shell_logical_lines(source), spec)
    except ScanError:
        return []
    values = shell_assignment_values(commands)
    refs = []
    for command in commands:
        for word in command.words:
            for item in [word.text] + expand_shell_static_text(word.text, values):
                if item not in refs:
                    refs.append(item)
            for body in word.expansions:
                for item in shell_reference_texts(body, spec, depth + 1):
                    if item not in refs:
                        refs.append(item)
    if len(_SHELL_REFERENCE_CACHE) > 512:
        _SHELL_REFERENCE_CACHE.clear()
    _SHELL_REFERENCE_CACHE[cache_key] = tuple(refs)
    return refs


def shell_scoped_closure(command, commands, spec, payload_files):
    assignments = {}
    for candidate in commands:
        if not candidate.words:
            continue
        first = candidate.words[0]
        match = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)(?:\+)?=", first.text)
        if match and not first.operator:
            assignments.setdefault(match.group(1), []).append(candidate)
    static_values = shell_assignment_values(commands)

    entries = []
    seen = set()
    python_payload_closure = {}
    for payload in payload_files.values():
        if payload.kind == "file":
            normalized_name = normalized_spec_payload_name(payload.name)
            if normalized_name is not None:
                python_payload_closure[normalized_name] = payload
    repo_python_digests = {}
    repo_text_seen = set()

    def shape(item):
        return shell_shape_text(item)

    def add_repo_reference(resolved, depth=0):
        try:
            relative = resolved.relative_to(ROOT.resolve()).as_posix()
        except (OSError, ValueError):
            return
        if relative.endswith(".py"):
            if relative not in repo_python_digests:
                repo_python_digests[relative] = python_closure_digest(
                    {"repo:" + relative}, python_payload_closure,
                )
            entries.append(["repo-file", relative, repo_python_digests[relative]])
        else:
            try:
                digest = hash_file(resolved)
            except OSError:
                return
            entries.append(["repo-file", relative, digest])
        if relative in repo_text_seen:
            return
        repo_text_seen.add(relative)
        if depth >= 6:
            entries.append(["repo-reference-depth-boundary", relative])
            return
        try:
            if resolved.stat().st_size > 1024 * 1024:
                entries.append(["repo-reference-size-boundary", relative])
                return
            source = resolved.read_text(encoding="utf-8", errors="replace")
        except OSError:
            entries.append(["repo-reference-unreadable", relative])
            return
        reference_texts = [source]
        if "$" in source and re.search(r"(?m)^\s*[A-Za-z_][A-Za-z0-9_]*(?:\+)?=", source):
            reference_texts.extend(shell_reference_texts(source, spec))
        for reference_text in reference_texts:
            for nested_match in re.finditer(r"[A-Za-z0-9_./+-]+", reference_text):
                nested = resolve_repo_file(nested_match.group(0))
                if nested is not None and nested != resolved:
                    add_repo_reference(nested, depth + 1)

    for shell_command in commands:
        entries.append(["shell-context", shape(shell_command)])
    for payload_name, payload in sorted(payload_files.items()):
        try:
            prefix_tokens = shell_tokenize(payload.prefix, payload.opener_line, spec)
            prefix_redirections = shell_redirection_entries(prefix_tokens, payload.opener_line)
        except ScanError:
            prefix_redirections = [["unparseable-prefix", payload.prefix]]
        entries.append([
            "spec-payload-context",
            normalize_posix_path_text(payload_name),
            payload_closure_identity(payload),
            {
                "kind": payload.kind,
                "name": payload.name,
                "body-sha256": hashlib.sha256(payload.body.encode("utf-8", "replace")).hexdigest(),
                "expands": payload.expands,
                "delimiter": payload.delimiter,
                "delimiter-bare": payload.delimiter_bare,
                "strip-tabs": payload.strip_tabs,
                "prefix": payload.prefix,
                "payload-path": payload.payload_path,
                "normalized-payload-path": normalized_shell_target(payload.payload_path or ""),
                "prefix-redirections": prefix_redirections,
                "prefix-opaque": payload.prefix_opaque,
            },
        ])

    def note_file(text):
        if not text:
            return
        normalized = normalize_posix_path_text(text)
        if normalized in payload_files:
            body = payload_files[normalized].body
            entries.append([
                "spec-payload",
                normalized,
                payload_closure_identity(payload_files[normalized]),
                hashlib.sha256(body.encode("utf-8", "replace")).hexdigest(),
            ])
        for match in re.finditer(r"[A-Za-z0-9_./+-]+", text):
            resolved = resolve_repo_file(match.group(0))
            if resolved is None:
                continue
            add_repo_reference(resolved)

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
            for expanded in expand_shell_static_text(word.text, static_values):
                if expanded != word.text:
                    note_file(expanded)
            for variable in word.variables:
                entries.append(["shell-input", variable, "assignment-or-environment"])
                for assignment in assignments.get(variable, []):
                    collect(assignment, depth + 1)
            for body in word.expansions:
                entries.append(["command-substitution", body, hashlib.sha256(body.encode("utf-8", "replace")).hexdigest()])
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


ASSIGNMENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(?:\+)?=")
VGATE_LISTENER_COMMANDS = {"vgate_run", "vgate_checkpoint"}
VGATE_DECLARATION_COMMANDS = {
    "vgate_name", "vgate_share", "vgate_fmt", "vgate_runner_flags",
    "vgate_repeat", "vgate_note", "vgate_file", "vgate_setup_python",
    "vgate_client", "vgate_allow_rc", "vgate_assert", "vgate_lease",
}
SHELL_CONTROL_WORDS = {
    "if", "then", "elif", "else", "fi", "for", "in", "do", "done",
    "while", "until", "case", "esac", "select", "{", "}", "!",
}
def canonical_vgate_index(words):
    if words and words[0].text in VGATE_LISTENER_COMMANDS and not words[0].dynamic:
        return 0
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

        if executable.text in VGATE_LISTENER_COMMANDS and not executable.dynamic:
            vgate_words = words[executable_index:]
            if not command.parent_simple:
                opaque(command, "shell structure around a vgate listener declaration is outside the direct parent-simple model")
            if any(word.dynamic for word in words[:executable_index]):
                opaque(command, "dynamic shell prefix can alter a vgate listener invocation")
            if any(word.dynamic for word in vgate_words):
                opaque(command, "shell expansion in vgate argv can inject or alter listener flags")

            # Exact rows come only from the direct parent-simple canonical
            # command. Structurally wrapped vgate-looking lines are opaque;
            # treating their argv as proof would reintroduce the same confused
            # boundary this model exists to remove.
            if not command.parent_simple or executable_index != 0:
                return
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
            if not command.parent_simple:
                opaque(command, "shell structure around a vgate declaration is outside the direct parent-simple model")
            return
        opaque(command, "shell execution outside the declarative vgate subset is opaque")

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


def scan_declarative_leases(spec, commands, payload_files, surface_uncertain=False):
    leases = {}
    opacities = []
    positive_commands = VGATE_DECLARATION_COMMANDS | VGATE_LISTENER_COMMANDS

    def canonical_dsl_command(command):
        words = command.words
        if not words or not command.parent_simple:
            return False
        executable_index = shell_executable_index(words)
        return (
            executable_index == 0
            and words[0].text in positive_commands
            and not words[0].dynamic
            and not any(word.operator for word in words)
        )

    # A lease is not merely a line shape. It is proof that sourcing the spec
    # mutated VGATE_LEASES in the one parent shell and that nothing in the
    # same source-time shell surface could have redirected that call, replaced
    # the harness function, or rewritten the lease helper before vgate.sh uses
    # it. Any non-DSL shell execution therefore invalidates the lease class
    # for the whole spec, independent of where the opaque line appears.
    shell_surface_uncertain = surface_uncertain or any(
        not canonical_dsl_command(command) for command in commands
    )

    for command in commands:
        words = command.words
        if not words:
            continue
        executable_index = shell_executable_index(words)
        if (executable_index is None or executable_index >= len(words)
                or words[executable_index].text != "vgate_lease"):
            continue
        canonical = (
            command.parent_simple
            and executable_index == 0
            and len(words) == 2
            and not any(word.operator or word.dynamic for word in words)
        )
        port = lease_port(words[1].text) if canonical else None
        if port is not None and not shell_surface_uncertain:
            leases[port] = 0
            continue
        opacities.append(Opacity(
            spec, OPAQUE_SHELL_KIND, command.line,
            "vgate_lease is outside the literal declarative lease form",
            shell_command_fingerprint(command, shell_scoped_closure(command, commands, spec, payload_files)),
        ))
    return leases, opacities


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
    shadowed = env.get("__shadowed_module_roots__", set()) if isinstance(env, dict) else set()
    base_root = (base or parts[0]).split(".", 1)[0].casefold()
    if parts[0].casefold() in shadowed or base_root in shadowed:
        return "__shadowed_payload_module__." + name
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


def repo_relative_for_resolved(resolved):
    try:
        return resolved.relative_to(ROOT.resolve()).as_posix()
    except (ValueError, OSError):
        return None


def classify_host_path_text(path_text):
    if not isinstance(path_text, str) or not path_text or "\x00" in path_text:
        return None
    normalized = posixpath.normpath(path_text)
    if normalized == ".":
        normalized = ""
    resolved = resolve_repo_file(path_text)
    if resolved is not None:
        relative = repo_relative_for_resolved(resolved)
        if relative is not None:
            return HostPathRef("repo", relative)
    if posixpath.isabs(normalized):
        return HostPathRef("abs", normalized)
    return HostPathRef("root", normalized)


def join_host_path(parts):
    """Join string/HostPathRef parts with POSIX lexical normalization."""
    current = None
    for part in parts:
        if isinstance(part, HostPathRef):
            current = part
            continue
        if not isinstance(part, str) or part == "":
            return None
        normalized_part = posixpath.normpath(part)
        if posixpath.isabs(part):
            current = classify_host_path_text(part)
            continue
        if current is None:
            current = classify_host_path_text(normalized_part)
        elif current.base == "repo":
            # Joining underneath a repo path stays lexical; reclassify the
            # combination so ../, symlinks, and untracked files are honest.
            current = classify_host_path_text(posixpath.join(current.path, normalized_part))
        elif current.base in {"run", "root"}:
            current = HostPathRef(current.base, posixpath.normpath(posixpath.join(current.path, normalized_part)))
        else:
            current = HostPathRef("abs", posixpath.normpath(posixpath.join(current.path, normalized_part)))
    if current is not None and current.base in {"root", "repo"}:
        reclassified = classify_host_path_text(current.path)
        if reclassified is not None:
            current = reclassified
    return current


def host_path_expr(expr, env, depth=0):
    """Resolve a Python expression to a lexical host path when exactly known."""
    if depth > 12 or expr is None:
        return None
    expr = resolve_ast(expr, env)
    value = eval_const(expr, env)
    if isinstance(value, str):
        return classify_host_path_text(value)
    if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
        return classify_host_path_text(expr.value)
    if isinstance(expr, ast.Subscript):
        target = canonical_dotted_name(expr.value, env)
        key = eval_const(expr.slice, env)
        if target in {"os.environ", "environ"} and key == "RUN_DIR":
            return HostPathRef("run", "")
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Div):
        left = host_path_expr(expr.left, env, depth + 1)
        right = eval_const(expr.right, env)
        if left is not None and isinstance(right, str):
            return join_host_path([left, right])
    if isinstance(expr, ast.Call):
        name = canonical_dotted_name(expr.func, env)
        if isinstance(expr.func, ast.Attribute) and not expr.keywords:
            if expr.func.attr == "join" and len(expr.args) == 1:
                separator = eval_const(expr.func.value, env)
                pieces = eval_const(expr.args[0], env)
                if (isinstance(separator, str) and isinstance(pieces, (tuple, list))
                        and all(isinstance(item, str) for item in pieces)):
                    return classify_host_path_text(separator.join(pieces))
            if expr.func.attr == "joinpath" and expr.args:
                base = host_path_expr(expr.func.value, env, depth + 1)
                if base is None:
                    return None
                parts = [base]
                for arg in expr.args:
                    value = eval_const(arg, env)
                    if isinstance(value, str):
                        parts.append(value)
                        continue
                    part = host_path_expr(arg, env, depth + 1)
                    if part is None:
                        return None
                    parts.append(part)
                return join_host_path(parts)
        if name in {"os.path.join", "posixpath.join", "ntpath.join"} and expr.args:
            parts = []
            for arg in expr.args:
                # Prefer the raw string for a literal/non-absolute component:
                # classifying it first as a HostPathRef would make every later
                # component look like a fresh root path instead of a join part.
                value = eval_const(arg, env)
                if isinstance(value, str):
                    parts.append(value)
                    continue
                part = host_path_expr(arg, env, depth + 1)
                if part is None:
                    return None
                parts.append(part)
            return join_host_path(parts)
        if name in {"pathlib.Path", "pathlib.PurePath", "Path"} and expr.args and not expr.keywords:
            if len(expr.args) == 1:
                return host_path_expr(expr.args[0], env, depth + 1)
            parts = []
            for arg in expr.args:
                value = eval_const(arg, env)
                if isinstance(value, str):
                    parts.append(value)
                    continue
                part = host_path_expr(arg, env, depth + 1)
                if part is None:
                    return None
                parts.append(part)
            return join_host_path(parts)
        if name == "str" and len(expr.args) == 1 and not expr.keywords:
            return host_path_expr(expr.args[0], env, depth + 1)
    return None


def argv_host_path(part, env):
    if part.expr is not None:
        resolved = host_path_expr(part.expr, env)
        if resolved is not None:
            return resolved
    value = part.value
    if isinstance(value, str):
        return classify_host_path_text(value)
    return None


def normalized_spec_payload_name(name):
    normalized = normalize_posix_path_text(name)
    if not normalized or normalized.startswith("/") or normalized == ".." or normalized.startswith("../"):
        return None
    return normalized


def register_server_file(server_files, key, source):
    if not key:
        return "missing"
    folded = key.casefold()
    for existing in server_files:
        if existing != key and existing.casefold() == folded:
            return "case-collision"
    signature = infer_server_signature(source) or ServerSignature((), False)
    if key in server_files and server_files[key].source != source:
        return "overwrite-collision"
    server_files[key] = ServerFile(source, signature)
    return "ok"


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


def argv_repo_relative_text(part):
    text = argv_text(part)
    if not isinstance(text, str) or not text:
        return None
    normalized = text.replace("\\", "/")
    root_prefix = str(ROOT).replace("\\", "/").rstrip("/") + "/"
    if normalized.startswith(root_prefix):
        normalized = normalized[len(root_prefix):]
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized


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
    "ipaddress.", "html.", "filecmp.",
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
PYTHON_FILESYSTEM_MUTATION_CALLS = {
    "os.replace", "os.rename", "os.renames", "os.remove", "os.unlink", "os.rmdir",
    "os.removedirs", "os.mkdir", "os.makedirs", "os.truncate", "os.chmod", "os.utime",
    "os.symlink", "os.link", "os.makedirs", "replace", "rename", "remove", "unlink",
}
PYTHON_FILESYSTEM_MUTATION_PREFIXES = ("shutil.",)
PYTHON_FILESYSTEM_MUTATION_METHODS = {
    "write", "writelines", "write_text", "write_bytes", "mkdir", "touch", "unlink",
    "rename", "replace", "rmdir", "chmod", "symlink_to", "link_to", "hardlink_to",
}


def python_filesystem_mutation_reason(node, env):
    func = canonical_dotted_name(node.func, env)
    if func in PYTHON_FILESYSTEM_MUTATION_CALLS or func.startswith(PYTHON_FILESYSTEM_MUTATION_PREFIXES):
        return "Python filesystem mutation is execution-closure mutation"
    if func in {"open", "io.open"}:
        mode_expr = node.args[1] if len(node.args) > 1 else None
        for keyword in node.keywords:
            if keyword.arg == "mode":
                mode_expr = keyword.value
        mode = eval_const(mode_expr, env) if mode_expr is not None else "r"
        if mode is UNKNOWN:
            return "Python file open mode is not statically known"
        if isinstance(mode, str) and any(flag in mode for flag in "wax+"):
            return "Python filesystem mutation is execution-closure mutation"
    if func == "print":
        for keyword in node.keywords:
            if keyword.arg == "file":
                target_name = dotted_name(resolve_ast(keyword.value, env))
                if target_name not in {"sys.stdout", "sys.stderr"}:
                    return "print-to-file is Python execution-closure mutation"
    if isinstance(node.func, ast.Attribute) and node.func.attr in PYTHON_FILESYSTEM_MUTATION_METHODS:
        return "Python content write or filesystem mutation is execution-closure mutation"
    return None


def local_python_import(module, level=0):
    if level:
        return True
    root = (module or "").split(".", 1)[0]
    if not root:
        return False
    return root not in getattr(sys, "stdlib_module_names", frozenset())


def payload_python_module_collision(module, payload_files):
    root = (module or "").split(".", 1)[0].casefold()
    if not root:
        return None
    for normalized in payload_files:
        parts = normalized.split("/")
        if len(parts) == 1 and parts[0].endswith(".py") and parts[0][:-3].casefold() == root:
            return normalized
        if len(parts) == 2 and parts[0].casefold() == root and parts[1] == "__init__.py":
            return normalized
    return None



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


def python_execution_context_reasons(tree):
    reasons = set()
    mutating_methods = {"append", "extend", "insert", "pop", "remove", "clear", "sort", "reverse"}
    reflective_calls = {
        "setattr", "delattr", "exec", "eval", "compile", "__import__",
        "vars", "globals", "locals",
    }
    module_names = {"sys", "os", "subprocess", "socket", "port_guard"}

    def add(node, reason):
        reasons.add((getattr(node, "lineno", 1), reason))

    def targets_for(node):
        if isinstance(node, ast.Assign):
            return list(node.targets)
        if isinstance(node, (ast.AnnAssign, ast.AugAssign)):
            return [node.target]
        if isinstance(node, ast.Delete):
            return list(node.targets)
        return []

    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.Delete)):
            for target in targets_for(node):
                for item in ast.walk(target):
                    if isinstance(item, ast.Attribute):
                        add(node, "attribute mutation makes the Python execution context opaque")
                    elif isinstance(item, ast.Subscript):
                        add(node, "subscript mutation makes Python object contents opaque")
                    elif isinstance(item, ast.Name) and item.id in module_names:
                        add(node, "rebinding an execution module makes the Python context opaque")
            if isinstance(node, ast.AugAssign):
                add(node, "in-place mutation makes Python object contents opaque")
        elif isinstance(node, ast.Call):
            full_name = dotted_name(node.func)
            leaf = full_name.rsplit(".", 1)[-1]
            if leaf in reflective_calls:
                add(node, "reflective Python execution or mutation is opaque")
            if full_name.startswith(("importlib.", "ctypes.", "runpy.")):
                add(node, "dynamic module or native-code execution is opaque")
            if full_name in {"os.chdir", "chdir", "os.putenv", "putenv", "os.unsetenv", "unsetenv"}:
                add(node, "process cwd/environment mutation makes the Python execution context opaque")
            if isinstance(node.func, ast.Attribute) and node.func.attr in mutating_methods:
                add(node, "mutable sequence operations make Python argv contents opaque")
    return sorted(reasons)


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
        for context_line, reason in python_execution_context_reasons(tree):
            line = line_base + context_line
            if not any(item.line == line and item.detail == reason and item.fingerprint == self.unit_fingerprint
                       for item in self.opacities):
                self.opacities.append(Opacity(self.spec, OPAQUE_PYTHON_KIND, line, reason, self.unit_fingerprint))
                self.uncertain_events.append(self.event_order[0])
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
        # Pin statically visible read inputs as well as executed files. A
        # committed data file that is read into eval/exec or argv construction
        # is just as much execution closure as the Python file at the end of
        # that dataflow; leaving it out would let content drift keep a row.
        for item in ast.walk(tree):
            if isinstance(item, ast.Constant) and isinstance(item.value, str):
                normalized = normalized_spec_payload_name(item.value)
                if normalized is not None and normalized in self.payload_files:
                    self._pin_spec_payload(normalized)
                relative = exact_tracked_reference(item.value)
                if relative is not None:
                    resolved = resolve_repo_file(relative)
                    if resolved is not None:
                        self._pin_repo_file(resolved)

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
                shadowed = self._note_payload_import_shadow(alias.name, env, node, line_base)
                if alias.name == "port_guard":
                    valid = (bool(env.get("__port_guard_path_ok__"))
                             and "run:port_guard.py" not in self.server_files
                             and alias.asname is None)
                    env["__port_guard_import_valid__"] = valid
                    if not valid:
                        self._mark_opaque(node, line_base,
                                          "in-process port_guard import is not a direct pinned trusted import")
                elif shadowed:
                    pass
                elif local_python_import(alias.name):
                    self._mark_opaque(node, line_base,
                                      "plain local Python imports execute outside the positive module model")
            return True
        if isinstance(node, ast.ImportFrom):
            aliases = env.setdefault("__import_aliases__", {})
            self._register_imports(node, env)
            module = node.module or ""
            shadowed = self._note_payload_import_shadow(module, env, node, line_base)
            if module == "port_guard":
                env["__port_guard_import_valid__"] = False
                self._mark_opaque(node, line_base,
                                  "from-imported port_guard is not a direct pinned trusted import")
            elif shadowed:
                pass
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

    def _pin_spec_payload(self, normalized_name):
        normalized_name = normalized_spec_payload_name(normalized_name)
        if normalized_name is not None and normalized_name in self.payload_files:
            self.closure_refs.add("spec:" + normalized_name)
            return True
        return False

    def _note_payload_import_shadow(self, module, env, node, line_base):
        root = (module or "").split(".", 1)[0]
        if root not in getattr(sys, "stdlib_module_names", frozenset()):
            return False
        collision = payload_python_module_collision(module, self.payload_files)
        if collision is None:
            return False
        self._pin_spec_payload(collision)
        env.setdefault("__shadowed_module_roots__", set()).add(root.casefold())
        self._mark_opaque(node, line_base,
                          "spec payload shadows a stdlib module through script-directory import precedence")
        return True

    def _register_module_closure(self, module):
        if module == "port_guard":
            resolved = resolve_repo_file("tools/lib/port_guard.py")
            if resolved is not None:
                self._pin_repo_file(resolved)
            return
        dotted = (module or "").replace(".", "/")
        for candidate in (dotted + ".py", dotted + "/__init__.py"):
            self._pin_spec_payload(candidate)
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

        func_name = canonical_dotted_name(node.func, env)
        if func_name in {"open", "io.open"} and node.args:
            input_ref = host_path_expr(node.args[0], env)
            if input_ref is not None:
                self._register_external_server(input_ref)
        elif isinstance(node.func, ast.Attribute) and node.func.attr in {"read_text", "read_bytes", "open"}:
            input_ref = host_path_expr(node.func.value, env)
            if input_ref is not None:
                self._register_external_server(input_ref)

        self._register_generated_write(node, env)
        mutation_reason = python_filesystem_mutation_reason(node, env)
        if mutation_reason is not None:
            self._mark_opaque(node, line_base, mutation_reason)

        if (isinstance(node.func, ast.Attribute)
                and node.func.attr in {"append", "extend", "insert"}
                and isinstance(node.func.value, ast.Name)):
            env.setdefault("__mutated_names__", set()).add(node.func.value.id)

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
                if isinstance(sock, SocketValue):
                    self.socket_listens[key] = self.event_order[0]
                else:
                    self._mark_opaque(node, line_base,
                                      "socket listen receiver is not a statically proven socket object")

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
        self.closure_refs.update(child.closure_refs)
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
        self.closure_refs.update(scanner.closure_refs)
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
            return None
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
        elif node.func.attr in {"write_text", "write_bytes"}:
            path_expr = node.func.value
        if path_expr is None:
            return None
        path_ref = host_path_expr(path_expr, env)
        if path_ref is None or not path_ref.path.endswith(".py"):
            return None
        content = eval_const(content_expr, env)
        if not isinstance(content, str):
            return None
        status = register_server_file(self.server_files, path_ref.key, content)
        if path_ref.key in {"repo:tools/lib/port_guard.py", "run:port_guard.py"}:
            env["__port_guard_import_valid__"] = False
        return status if status == "ok" else None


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
        shell_structure_uncertain = False
        if shell:
            if not isinstance(command_value, str):
                boundary_reasons.append("shell=True command text is not statically known")
            else:
                shell_line = line_base + getattr(node, "lineno", 0)
                try:
                    shell_tokens = shell_tokenize(command_value, shell_line, self.spec)
                    shell_surface = shell_commands([(shell_line, command_value)], self.spec)
                except ScanError:
                    shell_tokens = []
                    shell_surface = []
                    boundary_reasons.append("shell=True command text is outside the parseable shell model")
                if any(token.operator for token in shell_tokens):
                    boundary_reasons.append("shell=True operators are outside the canonical single-command model")
                if len(shell_surface) != 1 or not shell_surface[0].parent_simple:
                    shell_structure_uncertain = True
                    boundary_reasons.append("shell=True command separators or additional commands are outside the canonical single-command model")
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

        for reason in dict.fromkeys(boundary_reasons):
            self._mark_opaque(node, line_base, reason)
        if shell_structure_uncertain:
            return
        if not parts:
            self._mark_opaque(node, line_base,
                              "child argv is not a statically known finite sequence")
            return

        self._scan_executed_argv(parts, env, node, line_base)


    def _target_port(self, target, source, flag, node, line_base):
        text = argv_text(target)
        if text is None or target.dynamic:
            self._mark_opaque(node, line_base,
                              "%s port is not statically known in executed argv" % flag)
            return None
        return host_token_port(text, source)


    def _register_external_server(self, path_input):
        """Pin a repo/spec file by normalized full path and expose Python source."""
        path_ref = path_input if isinstance(path_input, HostPathRef) else classify_host_path_text(path_input)
        if path_ref is None or not path_ref.path:
            return False
        if path_ref.base == "run":
            normalized = normalized_spec_payload_name(path_ref.path)
            if normalized is None or normalized not in self.payload_files:
                return False
            payload = self.payload_files[normalized]
            if payload.expands:
                return False
            self._pin_spec_payload(normalized)
            if not normalized.endswith(".py"):
                return True
            return register_server_file(self.server_files, path_ref.key, payload.body) == "ok"
        if path_ref.base != "repo":
            return path_ref.key in self.server_files
        resolved = resolve_repo_file(path_ref.path)
        if resolved is None:
            return False
        self._pin_repo_file(resolved)
        if not resolved.name.endswith(".py"):
            return True
        try:
            source = resolved.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return False
        return register_server_file(self.server_files, path_ref.key, source) == "ok"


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
        path_refs = [argv_host_path(part, env) for part in parts]
        path_keys = [ref.key if ref is not None else None for ref in path_refs]
        for ref in path_refs:
            if ref is not None:
                self._register_external_server(ref)

        peer_watch = (
            len(parts) > 3 and is_python_argv(parts[0])
            and argv_repo_relative_text(parts[1]) == "user/go/browser/peer_watch.py"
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

        if (bool(parts) and is_python_argv(parts[0])
                and any(argv_repo_relative_text(part) == "tools/lib/port_guard.py" for part in parts[1:])):
            resolved_guard = resolve_repo_file("tools/lib/port_guard.py")
            if resolved_guard is not None:
                self._pin_repo_file(resolved_guard)
            self._mark_opaque(node, line_base,
                              "Python port_guard execution is not a declarative vgate_lease")
            return

        python_script_indexes = []
        script_keys = {}
        python_invocation = bool(parts) and is_python_argv(parts[0])
        python_boundary_bad = False
        if python_invocation:
            script_index = None
            harmless_options = {"-B", "-E", "-I", "-O", "-OO", "-s", "-S", "-u", "-q"}
            for index in range(1, len(parts)):
                text = values[index]
                key = path_keys[index]
                if text in {"-c", "-m"}:
                    python_boundary_bad = True
                    break
                if key is not None and key.endswith(".py"):
                    script_index = index
                    break
                if isinstance(text, str) and text.endswith(".py"):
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
            key = path_keys[script_index]
            script_ref = path_refs[script_index]
            if key is None and isinstance(values[script_index], str):
                script_ref = classify_host_path_text(values[script_index])
                key = script_ref.key if script_ref is not None else None
            if script_ref is not None:
                self._register_external_server(script_ref)
            if key in self.server_files:
                script_keys[script_index] = key
                executable_entries.append((script_index, key, self.server_files[key]))
            else:
                self._mark_opaque(node, line_base,
                                  "python child file cannot be resolved inside the pinned repo/spec closure")

        script_index_set = set(python_script_indexes)
        if any(
            (argv_text(part) is None or part.dynamic)
            and not (index in script_index_set and index in script_keys)
            for index, part in enumerate(parts)
        ):
            self._mark_opaque(node, line_base,
                              "child argv contains values outside the constant model")

        python_child = bool(executable_entries)
        flintd = isinstance(executable_base, str) and executable_base.startswith("flintd")
        recognized_executable = bool(
            known_nonlistener or runner or python_child or flintd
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
                if index + 1 >= len(values) or known_nonlistener:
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

        for script_index, key, server in executable_entries:
            for position in server.signature.positions:
                arg_index = script_index + position
                if arg_index >= len(parts):
                    continue
                target = parts[arg_index]
                text = argv_text(target)
                if text is None or target.dynamic:
                    self._mark_opaque(node, line_base,
                                      "%s sys.argv[%d] listener port is not statically known" % (key, position))
                    continue
                self._record_usage(fixed_port(text), SOURCE_SETUP, node, line_base,
                                   "%s sys.argv[%d] listener port" % (key, position))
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
        self.closure_refs.update(child.closure_refs)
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
    shell_payload_files = {}
    payload_casefold = {}
    for heredoc in heredocs:
        if heredoc.kind in {"file", "shell-payload"}:
            shell_payload_files[payload_closure_identity(heredoc)] = heredoc
        if heredoc.kind != "file":
            continue
        normalized_name = normalized_spec_payload_name(heredoc.name)
        if normalized_name is None:
            raise ScanError("%s:%d: unsafe vgate_file payload path %r" % (spec, heredoc.opener_line, heredoc.name))
        folded = ("run:" + normalized_name).casefold()
        if normalized_name in payload_files or folded in payload_casefold:
            raise ScanError("%s:%d: colliding vgate_file payload path %r" % (spec, heredoc.opener_line, heredoc.name))
        payload_casefold[folded] = normalized_name
        payload_files[normalized_name] = heredoc
        if not normalized_name.endswith(".py") or heredoc.expands:
            continue
        register_server_file(server_files, "run:" + normalized_name, heredoc.body)

    shell_payload_surface_uncertain = False
    shell_payload_opacities = []
    seen_shell_targets = {}
    tracked_casefold = {item.casefold() for item in tracked_repo_files()}
    for heredoc in heredocs:
        if heredoc.prefix_opaque:
            shell_payload_surface_uncertain = True
        if heredoc.kind != "shell-payload":
            continue
        target = heredoc.payload_path or ""
        normalized = normalize_posix_path_text(target)
        reason = None
        if not normalized:
            reason = "cat heredoc redirection has no normalized target"
        elif normalized.startswith("/") or normalized == ".." or normalized.startswith("../"):
            reason = "cat heredoc redirection escapes the isolated payload closure"
        elif resolve_repo_file(normalized) is not None or normalized.casefold() in tracked_casefold:
            reason = "cat heredoc redirection can overwrite a committed closure file"
        else:
            folded = normalized.casefold()
            if folded in seen_shell_targets:
                reason = "colliding cat heredoc targets make payload identity opaque"
            seen_shell_targets.setdefault(folded, normalized)
        if reason is not None:
            shell_payload_surface_uncertain = True
            try:
                prefix_redirections = shell_redirection_entries(
                    shell_tokenize(heredoc.prefix, heredoc.opener_line, spec),
                    heredoc.opener_line,
                )
            except ScanError:
                prefix_redirections = [["unparseable-prefix", heredoc.prefix]]
            shell_payload_opacities.append(Opacity(
                spec, OPAQUE_SHELL_KIND, heredoc.opener_line, reason,
                fingerprint_text(
                    "shell-heredoc-redirection",
                    json.dumps({
                        "target": target,
                        "normalized-target": normalized_shell_target(target),
                        "body-sha256": hashlib.sha256(heredoc.body.encode("utf-8", "replace")).hexdigest(),
                        "delimiter": heredoc.delimiter,
                        "delimiter-bare": heredoc.delimiter_bare,
                        "strip-tabs": heredoc.strip_tabs,
                        "prefix": heredoc.prefix,
                        "prefix-redirections": prefix_redirections,
                    }, sort_keys=True, separators=(",", ":")),
                ),
            ))

    usages, opacities = scan_dsl(spec, commands, payload_files=shell_payload_files)
    declarative_leases, lease_opacities = scan_declarative_leases(
        spec, commands, shell_payload_files,
        surface_uncertain=shell_payload_surface_uncertain,
    )
    leases.update(declarative_leases)
    opacities.extend(lease_opacities)
    opacities.extend(shell_payload_opacities)

    for heredoc in heredocs:
        if heredoc.prefix_opaque:
            try:
                prefix_redirections = shell_redirection_entries(
                    shell_tokenize(heredoc.prefix, heredoc.opener_line, spec),
                    heredoc.opener_line,
                )
            except ScanError:
                prefix_redirections = [["unparseable-prefix", heredoc.prefix]]
            opacities.append(Opacity(
                spec, OPAQUE_SHELL_KIND, heredoc.opener_line, heredoc.prefix_opaque,
                fingerprint_text(
                    "shell-heredoc",
                    json.dumps({
                        "prefix": heredoc.prefix,
                        "prefix-redirections": prefix_redirections,
                        "body-sha256": hashlib.sha256(heredoc.body.encode("utf-8", "replace")).hexdigest(),
                        "kind": heredoc.kind,
                        "name": heredoc.name,
                        "payload-path": heredoc.payload_path,
                        "normalized-payload-path": normalized_shell_target(heredoc.payload_path or ""),
                        "delimiter": heredoc.delimiter,
                        "delimiter-bare": heredoc.delimiter_bare,
                        "strip-tabs": heredoc.strip_tabs,
                        "expands": heredoc.expands,
                    }, sort_keys=True, separators=(",", ":")),
                ),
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
            collect_leases=False, event_order=event_order,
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
    print("spec-lint: FAIL — lease the lane declaratively with vgate_lease, "
          "choose a fresh port, rewrite opaque execution canonically, or extend "
          "spec-lint-baseline.tsv with a stated reason; remove stale rows")
    return 1


if __name__ == "__main__":
    sys.exit(main())
