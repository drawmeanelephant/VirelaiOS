"""spec-lint.py -- class-A host-listener lease ratchet for vgate specs.

The class-B fleet runs on one host in parallel worktrees, so a fixed host
TCP port is a lane. This lint scans the declarative spec fleet without
booting anything and reports two hazards:

  * a fixed host listener whose port is not leased through the declarative
    `vgate_lease` harness mechanism;
  * the same fixed host listener port in two different specs, leased or not.

Trust boundary (M226d root repair): the committed spec text is input, not
proof of execution. Two repair waves tested the premise that the scanner
could maintain a positive-safe execution subset of general shell/Python
"broad enough to be useful and small enough to enumerate soundly". The
premise is false for this harness: sourcing a spec executes shell in one
mutable harness context, and host Python runs with inherited environment,
shared RUN_DIR payload state, module-import precedence, callbacks, and the
host filesystem. Silent zero findings recurred across unrelated semantics.
This scanner therefore does not interpret general host Python as a safety
boundary at all.

The positive shell subset is deliberately minimal because it is the only
surface needed for exact listener/lease evidence: a direct literal
`vgate_run`/`vgate_checkpoint` command and a direct literal `vgate_lease
PORT` declaration, plus inert DSL declarations understood by the harness.
Every other shell surface — including bare scalar/array assignment or append,
harness-state mutation, control flow, external commands, expansion, command
substitution, redirection, and shell payload generation — is an opaque shell
invocation. Opaque shell fingerprints pin the spec's shell surface and the
literal/committed input closure visible to that surface.

Every inline or archive-referenced `vgate_setup_python` or Python `vgate_assert`
body is unconditionally `opaque-python-execution`. There is no positive-safe Python subset in this
boundary: imports can be shadowed by script-directory entries, higher-order
stdlib calls invert control into user code, and arbitrary filesystem/module
access cannot be enumerated from committed text. Python exact rows are only
additive migration evidence extracted from a tiny module-level literal shape
(direct socket bind+listen, direct server constructor, or direct literal
VMRunner argv). They never suppress, weaken, or replace the opaque row, and
no child Python execution is treated as transparent.

Opaque Python fingerprints pin the normalized unit and a conservative static
input closure: exact payload/repo path strings, constant-folded path text
(including join/pathlib/format forms), Python files reachable through those
references, and transitive imports resolved with per-script-directory
precedence before fallback module candidates. Import shadow inputs therefore
change the fingerprint even though the execution remains opaque. The closure
is deliberately dependency-oriented, not a claim that arbitrary Python was
executed soundly.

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
  python3 tools/gate/spec-lint.py --refresh-baseline [--reason TEXT]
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pyarchive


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
    """Hash a conservative static input closure for opaque Python units.

    `refs` are `spec:<payload>` or `repo:<tracked-file>` inputs. Python inputs
    are scanned recursively. Import resolution is deliberately precedence
    aware: candidates in the executed script's own directory are pinned before
    root/module fallback candidates, including when they shadow a stdlib root.
    This is closure discovery only; it never makes execution non-opaque.
    """
    entries = []
    entry_seen = set()
    sources = {}
    pending = [(ref, 0) for ref in sorted(refs)]
    queued = set(refs)
    depth_notes = set()

    def note_entry(entry):
        key = json.dumps(entry, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        if key not in entry_seen:
            entry_seen.add(key)
            entries.append(entry)

    def add_ref(ref, depth):
        if depth > 8:
            key = ("depth", ref)
            if key not in depth_notes:
                depth_notes.add(key)
                note_entry(["python-import-depth-boundary", ref])
            return
        if ref not in queued:
            queued.add(ref)
            pending.append((ref, depth))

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
        before = len(pending)
        del before  # pending length is intentionally irrelevant; note only refs
        note_python_input_text(queued, value, payload_files)
        # note_python_input_text mutates the set it is given. Anything it added
        # must receive a traversal depth.
        for ref in list(queued):
            if all(ref != item[0] for item in pending) and ref not in sources:
                pending.append((ref, 1))

    def ref_path_parts(ref):
        if ref.startswith("spec:"):
            return "spec", ref[5:]
        if ref.startswith("repo:"):
            return "repo", ref[5:]
        return "", ""

    def module_prefixes(module):
        parts = [part for part in (module or "").split(".") if part]
        return [".".join(parts[:index]) for index in range(1, len(parts) + 1)]

    def module_file_names(module):
        dotted = module.replace(".", "/")
        return (dotted + ".py", dotted + "/__init__.py")

    def add_module(module, current_ref, depth, from_names=()):
        if not module:
            return
        modules = module_prefixes(module)
        for name in from_names:
            if name != "*":
                modules.extend(module_prefixes(module + "." + name))
        namespace, current_path = ref_path_parts(current_ref)
        script_dir = posixpath.dirname(current_path)
        bases = []
        if script_dir:
            bases.append(script_dir)
        bases.append("")
        for item in sorted(set(modules)):
            for filename in module_file_names(item):
                for base in bases:
                    candidate = posixpath.join(base, filename) if base else filename
                    normalized = normalized_spec_payload_name(candidate)
                    if normalized is not None and normalized in payload_files:
                        add_ref("spec:" + normalized, depth + 1)
                    if candidate in tracked_repo_files():
                        add_ref("repo:" + candidate, depth + 1)
            root = item.split(".", 1)[0]
            if root not in getattr(sys, "stdlib_module_names", frozenset()):
                for relative in repo_python_module_paths(item):
                    add_ref("repo:" + relative, depth + 1)
                dotted = item.replace(".", "/")
                for candidate in (dotted + ".py", dotted + "/__init__.py"):
                    if candidate in payload_files:
                        add_ref("spec:" + candidate, depth + 1)

    while pending:
        ref, depth = pending.pop(0)
        if ref in sources:
            continue
        source = source_for(ref)
        if source is None:
            note_entry([ref, "missing"])
            sources[ref] = ""
            continue
        sources[ref] = source
        if ref.endswith(".py"):
            digest = python_fingerprint(source)
        else:
            digest = hashlib.sha256(source.encode("utf-8", "replace")).hexdigest()[:20]
        note_entry([ref, digest])
        if not ref.endswith(".py"):
            continue
        try:
            tree = ast.parse(source)
        except SyntaxError:
            note_entry([ref, "unparseable-python"])
            continue
        # Pin constant-folded repo/payload inputs in the nested unit as well.
        nested_refs = python_static_input_refs(source, payload_files)
        for nested in sorted(nested_refs):
            add_ref(nested, depth + 1)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    add_module(alias.name, ref, depth)
            elif isinstance(node, ast.ImportFrom):
                add_module(node.module or "", ref, depth,
                           [alias.name for alias in node.names])

    env_names = set()
    for source in sources.values():
        env_names.update(re.findall(r"os\.environ\[[\"']([^\"']+)[\"']\]", source))
        env_names.update(re.findall(r"os\.environ\.get\([\"']([^\"']+)[\"']", source))
    for name in sorted(env_names):
        note_entry(["env:" + name, "input"])
    return fingerprint_text(
        "python-scoped-closure-v2",
        json.dumps(sorted(entries), sort_keys=True, separators=(",", ":"), ensure_ascii=True),
    )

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


def shell_redirection_fingerprint_entries(entries):
    """Redirection shape without source positions, which are not behavior."""
    return [entry[:4] if len(entry) == 5 and isinstance(entry[4], int) else entry for entry in entries]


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
                "prefix-redirections": shell_redirection_fingerprint_entries(prefix_redirections),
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
    "vgate_setup_python_archive", "vgate_client", "vgate_allow_rc",
    "vgate_assert", "vgate_lease",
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
            opaque(command, "bare shell assignment or state mutation is outside the declarative vgate subset")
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
        if isinstance(expr.func, ast.Attribute) and expr.func.attr == "format":
            template = eval_const(expr.func.value, env, depth + 1)
            args = [eval_const(item, env, depth + 1) for item in expr.args]
            kwargs = {}
            keywords_ok = True
            for keyword in expr.keywords:
                if keyword.arg is None:
                    keywords_ok = False
                    break
                value = eval_const(keyword.value, env, depth + 1)
                if value is UNKNOWN:
                    keywords_ok = False
                    break
                kwargs[keyword.arg] = value
            if (isinstance(template, str) and keywords_ok
                    and all(item is not UNKNOWN for item in args)):
                try:
                    return template.format(*args, **kwargs)
                except (IndexError, KeyError, ValueError, TypeError):
                    return UNKNOWN
            return UNKNOWN
        if (isinstance(expr.func, ast.Attribute) and expr.func.attr == "join"
                and len(expr.args) == 1 and not expr.keywords):
            separator = eval_const(expr.func.value, env, depth + 1)
            pieces = eval_const(expr.args[0], env, depth + 1)
            if (isinstance(separator, str) and isinstance(pieces, (tuple, list))
                    and all(isinstance(item, str) for item in pieces)):
                return separator.join(pieces)
            return UNKNOWN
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
                try:
                    result = list(range(*values))
                except (OverflowError, ValueError):
                    return UNKNOWN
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
    if isinstance(value, HostPathRef):
        return value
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


def tracked_reference_text(value):
    relative = exact_tracked_reference(value)
    if relative is not None:
        return relative
    resolved = resolve_repo_file(value)
    if resolved is None:
        return None
    return repo_relative_for_resolved(resolved)


def note_python_input_text(refs, value, payload_files):
    if not isinstance(value, str) or not value or "\x00" in value or len(value) > 4096:
        return
    candidates = [value]
    candidates.extend(match.group(0) for match in re.finditer(r"[A-Za-z0-9_./+-]+", value))
    for candidate in candidates:
        normalized = normalized_spec_payload_name(candidate)
        if normalized is not None and normalized in payload_files:
            refs.add("spec:" + normalized)
        relative = tracked_reference_text(candidate)
        if relative is not None:
            refs.add("repo:" + relative)


def note_python_host_path(refs, path_ref, payload_files):
    if path_ref is None:
        return
    if path_ref.base == "run":
        normalized = normalized_spec_payload_name(path_ref.path)
        if normalized is not None and normalized in payload_files:
            refs.add("spec:" + normalized)
    elif path_ref.base == "repo":
        refs.add("repo:" + path_ref.path)
    elif path_ref.base == "root":
        relative = tracked_reference_text(path_ref.path)
        if relative is not None:
            refs.add("repo:" + relative)


def python_static_input_refs(source, payload_files):
    """Best-effort static input references for one opaque Python unit.

    This is dependency discovery, not execution. It deliberately uses only
    constant folding and path membership; no callable, callback, import, or
    object protocol is treated as safe.
    """
    refs = set()
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return refs
    env = {"__name__": "__main__", "__import_aliases__": {}}
    aliases = env["__import_aliases__"]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                aliases[alias.asname or alias.name.split(".", 1)[0]] = alias.name
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            for alias in node.names:
                if alias.name != "*":
                    aliases[alias.asname or alias.name] = module + "." + alias.name if module else alias.name

    # Simple assignments are dependency hints only. Overwriting them with a
    # later value is acceptable because opacity never depends on this model;
    # direct constants below still seed the closure independently.
    for node in ast.walk(tree):
        value_expr = None
        targets = []
        if isinstance(node, ast.Assign):
            value_expr = node.value
            targets = list(node.targets)
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            value_expr = node.value
            targets = [node.target]
        if value_expr is None:
            continue
        value = eval_const(value_expr, env)
        if value is UNKNOWN:
            path_value = host_path_expr(value_expr, env)
            if path_value is not None:
                for target in targets:
                    bind_target(target, path_value, env)
            continue
        for target in targets:
            bind_target(target, value, env)

    def note_value(value, depth=0):
        if depth > 6:
            return
        if isinstance(value, str):
            note_python_input_text(refs, value, payload_files)
        elif isinstance(value, (tuple, list)):
            for item in value:
                note_value(item, depth + 1)

    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            note_python_input_text(refs, node.value, payload_files)
        if not isinstance(node, ast.expr):
            continue
        value = eval_const(node, env)
        if value is not UNKNOWN:
            note_value(value)
        note_python_host_path(refs, host_path_expr(node, env), payload_files)
    return refs


def python_opaque_fingerprint(heredoc, payload_files):
    refs = python_static_input_refs(heredoc.body, payload_files)
    closure = python_closure_digest(refs, payload_files)
    try:
        unit = python_fingerprint(heredoc.body)
        parse_state = "ast"
    except (SyntaxError, TypeError):
        unit = hashlib.sha256(heredoc.body.encode("utf-8", "replace")).hexdigest()[:20]
        parse_state = "raw"
    return fingerprint_text(
        "python-opaque-unit-v2",
        json.dumps({
            "hook": heredoc.name,
            "kind": heredoc.kind,
            "unit": unit,
            "parse-state": parse_state,
            "expands": heredoc.expands,
            "closure": closure,
        }, sort_keys=True, separators=(",", ":"), ensure_ascii=True),
    )


def python_import_aliases(tree):
    aliases = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                aliases[alias.asname or alias.name.split(".", 1)[0]] = alias.name
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            for alias in node.names:
                if alias.name != "*":
                    aliases[alias.asname or alias.name] = module + "." + alias.name if module else alias.name
    return aliases


SERVER_CONSTRUCTOR_NAMES = {
    "http.server.HTTPServer", "http.server.ThreadingHTTPServer",
    "socketserver.TCPServer", "socketserver.ThreadingTCPServer",
    "HTTPServer", "ThreadingHTTPServer", "TCPServer", "ThreadingTCPServer",
    "socket.create_server", "create_server",
}


def scan_python_exact(spec, source, line_base):
    """Extract additive exact evidence from a tiny module-level literal shape.

    The caller always emits opacity for the same unit. This function is a
    migration-aid pattern matcher, not a proof that the Python is safe.
    It intentionally does not follow child processes, helpers, imports,
    callbacks, classes, or control flow.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    allowed = (ast.Import, ast.ImportFrom, ast.Assign, ast.AnnAssign, ast.Expr, ast.Pass)
    if any(not isinstance(stmt, allowed) for stmt in tree.body):
        return []
    env = {"__name__": "__main__", "__import_aliases__": python_import_aliases(tree)}
    usages = []
    sockets = {}
    socket_binds = {}
    socket_listens = set()

    def call_name(call):
        return canonical_dotted_name(call.func, env) or dotted_name(call.func)

    def port_from_address(expr):
        if isinstance(expr, (ast.Tuple, ast.List)) and len(expr.elts) >= 2:
            return fixed_port(eval_const(expr.elts[1], env))
        value = eval_const(expr, env)
        if isinstance(value, (tuple, list)) and len(value) >= 2:
            return fixed_port(value[1])
        return None

    def note_call(call):
        name = call_name(call)
        if isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name):
            receiver = call.func.value.id
            if receiver in sockets and call.func.attr == "bind" and call.args:
                port = port_from_address(call.args[0])
                if port is not None and sockets[receiver] != "udp":
                    socket_binds.setdefault(receiver, []).append((port, call))
            elif receiver in sockets and call.func.attr == "listen":
                socket_listens.add(receiver)
        if name in SERVER_CONSTRUCTOR_NAMES and call.args and not call.keywords:
            port = port_from_address(call.args[0])
            if port is not None:
                usages.append(Usage(spec, port, SOURCE_SETUP, line_base + call.lineno,
                                    name + " fixed host listener"))
        lexical_name = dotted_name(call.func)
        subprocess_names = {"subprocess.Popen", "subprocess.run", "subprocess.call",
                            "subprocess.check_call", "subprocess.check_output"}
        if lexical_name in subprocess_names and call.args:
            if any(keyword.arg == "shell" and eval_const(keyword.value, env) is not False
                   for keyword in call.keywords):
                return
            argv = eval_const(call.args[0], env)
            if not isinstance(argv, (tuple, list)):
                return
            values = []
            for item in argv:
                if item is SYS_EXECUTABLE:
                    values.append("python")
                elif isinstance(item, (str, int)) and not isinstance(item, bool):
                    values.append(str(item))
                else:
                    return
            if not values or not os.path.basename(values[0]).startswith("VMRunner"):
                return
            for index, value in enumerate(values[:-1]):
                if value not in {"--console-tcp", "--net-tcp-respond-relay"}:
                    continue
                source_kind = SOURCE_CONSOLE if value == "--console-tcp" else SOURCE_RELAY
                port = host_token_port(values[index + 1], source_kind)
                if port is not None:
                    usages.append(Usage(spec, port, source_kind, line_base + call.lineno,
                                        "%s %s" % (value, values[index + 1])))

    for stmt in tree.body:
        value_expr = None
        targets = []
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            value_expr = stmt.value
            targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
            if isinstance(value_expr, ast.Call):
                note_call(value_expr)
                name = call_name(value_expr)
                if name in {"socket.socket", "socket"}:
                    kind = "tcp"
                    type_expr = value_expr.args[1] if len(value_expr.args) >= 2 else None
                    for keyword in value_expr.keywords:
                        if keyword.arg == "type":
                            type_expr = keyword.value
                    if type_expr is not None:
                        type_name = dotted_name(type_expr)
                        type_value = eval_const(type_expr, env)
                        if type_name.endswith("SOCK_DGRAM") or type_value == 2:
                            kind = "udp"
                        elif not (type_name.endswith("SOCK_STREAM") or type_value in (1, UNKNOWN)):
                            kind = "unknown"
                    for target in targets:
                        if isinstance(target, ast.Name):
                            sockets[target.id] = kind
            value = eval_const(value_expr, env)
            if value is not UNKNOWN:
                for target in targets:
                    bind_target(target, value, env)
        elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
            note_call(stmt.value)

    for receiver, binds in socket_binds.items():
        if receiver not in socket_listens:
            continue
        for port, node in binds:
            usages.append(Usage(spec, port, SOURCE_SETUP, line_base + node.lineno,
                                "bind fixed host listener"))
    return usages


def dsl_repo_file(spec, line, path_text):
    parts = path_text.split("/") if isinstance(path_text, str) else []
    if not path_text or path_text.startswith("/") or ".." in parts:
        raise ScanError("%s:%d: DSL repository path escapes the repo: %r" % (spec, line, path_text))
    normalized = normalize_posix_path_text(path_text)
    candidate = (ROOT / normalized).resolve()
    try:
        candidate.relative_to(ROOT.resolve())
    except (OSError, ValueError):
        raise ScanError("%s:%d: DSL repository path escapes the repo: %r" % (spec, line, path_text))
    if not candidate.is_file():
        raise ScanError("%s:%d: DSL repository file does not exist: %s" % (spec, line, normalized))
    return candidate, normalized


def external_reference_heredocs(spec, commands):
    """Materialize archive DSL references as their exact runtime bodies.

    vgate extracts these bodies while loading the spec, before execution. For
    analysis they are therefore the same input surface as the older inline
    heredocs; only their storage location differs.
    """
    heredocs = []
    setup_count = 0

    def archive_body(line, path_text, unit):
        path, normalized = dsl_repo_file(spec, line, path_text)
        try:
            body = pyarchive.extract(path, unit)
        except pyarchive.ArchiveError as error:
            raise ScanError("%s:%d: %s" % (spec, line, error))
        if "\x00" in body:
            raise ScanError("%s:%d: archive unit %r contains NUL" % (spec, line, unit))
        return body, normalized

    for command in commands:
        words = list(command.words)
        executable_index = shell_executable_index(words)
        if executable_index is None or executable_index >= len(words):
            continue
        executable = words[executable_index].text
        args = words[executable_index + 1:]
        texts = [word.text for word in args]
        if executable == "vgate_setup_python_archive":
            if len(texts) != 2:
                raise ScanError("%s:%d: vgate_setup_python_archive requires PATH UNIT" % (spec, command.line))
            body, normalized = archive_body(command.line, texts[0], texts[1])
            heredocs.append(Heredoc(
                "setup", "setup-%d" % setup_count, body, command.line,
                delimiter="archive:%s" % normalized,
            ))
            setup_count += 1
        elif executable == "vgate_assert" and len(texts) >= 2 and texts[1] == "python-archive":
            if len(texts) != 4:
                raise ScanError("%s:%d: vgate_assert python-archive requires TAG python-archive PATH UNIT" % (spec, command.line))
            body, normalized = archive_body(command.line, texts[2], texts[3])
            heredocs.append(Heredoc(
                "assert", "assert-%s-python" % texts[0], body, command.line,
                delimiter="archive:%s" % normalized,
            ))
        elif executable == "vgate_assert" and len(texts) >= 2 and texts[1] == "snapshot-archive":
            if len(texts) != 5:
                raise ScanError("%s:%d: vgate_assert snapshot-archive requires TAG snapshot-archive GLOB PATH UNIT" % (spec, command.line))
            body, normalized = archive_body(command.line, texts[3], texts[4])
            heredocs.append(Heredoc(
                "assert", "assert-%s-snapshot" % texts[0], body, command.line,
                delimiter="archive:%s" % normalized,
            ))
    return heredocs


def scan_spec(path):
    path = Path(path)
    spec = path.name[:-5] if path.name.endswith(".spec") else path.stem
    commands, heredocs = parse_spec(path)
    heredocs.extend(external_reference_heredocs(spec, commands))
    leases = {}
    event_order = [0]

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
                        "prefix-redirections": shell_redirection_fingerprint_entries(prefix_redirections),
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
                        "prefix-redirections": shell_redirection_fingerprint_entries(prefix_redirections),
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
        if heredoc.kind not in {"setup", "assert"}:
            continue
        # Exact rows are additive migration evidence only. The opaque row is
        # unconditional because no committed-text Python subset is a sound
        # execution boundary in this harness.
        usages.extend(scan_python_exact(spec, heredoc.body, heredoc.opener_line))
        opacities.append(Opacity(
            spec, OPAQUE_PYTHON_KIND, heredoc.opener_line,
            "host Python execution is unconditionally outside the declarative lease boundary",
            python_opaque_fingerprint(heredoc, payload_files),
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


def refresh_baseline(findings, old, reason=None):
    """Rewrite `old` so it matches `findings` without widening the ratchet.

    Rows whose key still matches keep their reason. An opaque finding that
    replaces a stale opaque row of the same (spec, kind) is a fingerprint
    refresh and inherits that row's reason. Stale rows with no replacement are
    dropped, which only tightens the ratchet. A genuinely new opaque unit
    needs `reason`. A new exact fixed-port finding is never admitted: lease
    the lane or pick a fresh port instead.

    Returns (rows, counts, refused), where refused lists the findings that
    stopped the refresh. Rows are empty when refused is not empty.
    """
    finding_keys = {finding.key for finding in findings}
    stale = {}
    for key in sorted(set(old) - finding_keys):
        stale.setdefault((key[0], key[2]), []).append(old[key])
    counts = {"kept": 0, "refreshed": 0, "added": 0, "dropped": 0}
    rows, refused = [], []
    for finding in sorted(findings, key=lambda item: item.key):
        if finding.key in old:
            counts["kept"] += 1
            row_reason = old[finding.key]
        elif finding.kind not in OPAQUE_KINDS:
            refused.append(finding)
            continue
        elif stale.get((finding.spec, finding.kind)):
            counts["refreshed"] += 1
            row_reason = stale[(finding.spec, finding.kind)].pop(0)
        elif reason:
            counts["added"] += 1
            row_reason = reason
        else:
            refused.append(finding)
            continue
        rows.append("%s\t%d\t%s\t%s\t%s" % (
            finding.spec, finding.port, finding.kind, row_reason, finding.fingerprint,
        ))
    counts["dropped"] = sum(len(left) for left in stale.values())
    return ([] if refused else rows), counts, refused


def build_arg_parser():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--spec-dir", default=str(DEFAULT_SPEC_DIR),
                        help="directory of .spec files (default: the real fleet)")
    parser.add_argument("--baseline", default=str(DEFAULT_BASELINE),
                        help="ratchet baseline TSV")
    parser.add_argument("--print-baseline", action="store_true",
                        help="print the current findings as baseline rows and exit")
    parser.add_argument("--refresh-baseline", action="store_true",
                        help="rewrite the baseline in place: keep matching rows, re-pin "
                             "moved opaque fingerprints with their old reason, drop stale "
                             "rows; refuses new exact listeners and unexplained new opaque units")
    parser.add_argument("--reason",
                        help="with --refresh-baseline: the stated reason for new opaque units")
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

    if args.refresh_baseline:
        if args.reason is not None and (not args.reason.strip() or re.search(r"[\t\r\n]", args.reason)):
            sys.stderr.write("spec-lint: --reason must be non-empty text without tabs or newlines\n")
            return 2
        rows, counts, refused = refresh_baseline(findings, baseline, args.reason)
        for finding in refused:
            hint = ("lease it with vgate_lease or choose a fresh port"
                    if finding.kind not in OPAQUE_KINDS
                    else "new opaque unit; rerun with --reason 'why declarative vgate cannot express it'")
            print("spec-lint: REFUSED %s %s port=%d line=%d — %s"
                  % (finding.spec, finding.kind, finding.port, finding.line, hint))
        if refused:
            print("spec-lint: refresh refused; baseline unchanged")
            return 1
        Path(args.baseline).write_text(
            "spec\tport\tkind\treason\tfingerprint\n" + "".join(row + "\n" for row in rows),
            encoding="utf-8")
        print("spec-lint: refreshed %s — %d kept, %d re-pinned, %d added, %d dropped"
              % (args.baseline, counts["kept"], counts["refreshed"], counts["added"], counts["dropped"]))
        return 0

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
          "choose a fresh port, or rewrite opaque execution canonically; if only "
          "opaque fingerprints moved or new opaque units are intended, run "
          "`python3 tools/gate/spec-lint.py --refresh-baseline [--reason TEXT]`")
    return 1


if __name__ == "__main__":
    sys.exit(main())
