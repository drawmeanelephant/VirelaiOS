#!/usr/bin/env python3
"""tools/agentctl/agentctl_mcp.py -- bounded MCP adapter for AGENTD.

The adapter is deliberately two host processes:

  * ``serve`` is the MCP stdio server an MCP client launches.  Its stdin and
    stdout carry only newline-delimited MCP JSON-RPC.
  * ``bridge`` is the runner's ``--net-tcp-connect-stream`` child.  Its stdin
    and stdout are already the guest TCP byte stream, so it cannot also be the
    MCP stdio server.  It is a dumb byte forwarder between that stream and a
    host-local Unix-domain rendezvous socket.

The rendezvous is not TCP and never listens on a network interface.  The
server creates a private bridge directory, writes a random token there, and
accepts one bridge connection.  The bridge quotes the token once; after that
the socket is the byte stream ``agentctl.Session`` expects.  The Ed25519 seed
stays in the server process and never enters the bridge command line.

Python stdlib only.  Operational logging is fixed text by construction: tool
arguments, file payloads, command text, command output, keys, seeds, tokens,
and agentd payload bytes are never written to stderr.
"""

import argparse
import base64
import json
import os
import re
import secrets
import select
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

import agentctl

PROTOCOL_VERSION = "2025-06-18"
SERVER_NAME = "virelaios-agentd"
SERVER_TITLE = "VirelaiOS AGENTD"
SERVER_VERSION = "1"
MAX_MCP_LINE = 32768  # inbound bytes including LF; fs.write is below 6 KiB
CONNECT_TIMEOUT = 30.0
BRIDGE_HELLO = b"VIRELAI-MCP-BRIDGE/1 "
BRIDGE_TOKEN_BYTES = 16
BRIDGE_DIR_MODE = 0o700
MCP_TRANSPORT_ERROR = -32044  # JSON-RPC server-defined error range

# D4's fixed refusal vocabulary (user/go/agentd/main.go).  Messages are
# static here as well: even a corrupted peer cannot use the MCP error channel
# to reflect request bytes into logs or model-visible diagnostics.
AGENTD_ERROR_MESSAGES = {
    "bad_json": "line is not a single JSON object",
    "bad_request": "request is missing, mistyped or out of range",
    "unknown_verb": "verb is not supported",
    "path_rejected": "path is not a sandbox NAME",
    "not_found": "object does not exist",
    "access_denied": "kernel denied access",
    "not_a_file": "name is a directory",
    "too_large": "size limit exceeded",
    "cmd_rejected": "command is outside the allowed grammar",
    "verb_disabled": "verb is not enabled on this daemon",
    "spawn_failed": "could not start the command",
    "timed_out": "command exceeded its time budget",
    "rate_limited": "request exceeds its per-session rate bound",
    "audit_full": "the audit lane cannot take receipts",
    "seat_unsupported": "the window seat cannot answer this query",
    "seat_absent": "no window seat is running",
    "seat_timeout": "the window seat did not answer in time",
    "agent_input_denied": "the window seat refused agent input",
    "agent_input_no_focus": "no focused window pane accepts input",
    "cap_required": "the agent's declared caps do not include this capability",
    "agent_unknown": "no keyring row names this agent",
    "agent_revoked": "the keyring revokes this credential",
    "io_error": "kernel call failed",
    "auth_required": "authenticate before sending requests",
    "auth_failed": "authentication failed",
    "auth_timeout": "authentication did not complete in time",
    "line_too_long": "line exceeds its byte limit",
    "idle_timeout": "session idle too long",
    "win_geometry_denied": "the window seat refused window geometry",
    "win_geometry_no_window": "the window is not on the seat strip",
    "win_geometry_bad_op": "the window geometry operation cannot apply",
}

_CODE_RE = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
_DETAIL_RE = re.compile(r"^[A-Za-z0-9_]{1,32}$")


class InvalidParams(Exception):
    """MCP tool arguments failed the bounded schema check."""


class SessionUnavailable(Exception):
    """The host bridge did not yield an authenticated AGENTD session."""

    def __init__(self, reason="unavailable"):
        super().__init__(reason)
        self.reason = reason


class DuplicateKey(ValueError):
    pass


def _object_no_duplicates(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise DuplicateKey(key)
        out[key] = value
    return out


def _json_loads_line(raw):
    return json.loads(raw, object_pairs_hook=_object_no_duplicates)


def _dump(obj):
    return json.dumps(obj, ensure_ascii=True, separators=(",", ":"))


def _dump_line(obj):
    return (_dump(obj) + "\n").encode("utf-8")


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _schema_object(args, required, optional=()):
    if not isinstance(args, dict):
        raise InvalidParams("arguments not object")
    allowed = set(required) | set(optional)
    if any(not isinstance(k, str) for k in args):
        raise InvalidParams("non-string key")
    missing = [k for k in required if k not in args]
    extra = [k for k in args if k not in allowed]
    if missing or extra:
        raise InvalidParams("argument keys")
    return args


def _need_str(value):
    if not isinstance(value, str):
        raise InvalidParams("string")
    return value


def _need_int(value):
    if not _is_int(value):
        raise InvalidParams("integer")
    return value


def _args_none(args):
    _schema_object(args, (), ())
    return {}


def _args_proc_get(args):
    _schema_object(args, ("pid",))
    pid = _need_int(args["pid"])
    if pid < 1:
        raise InvalidParams("pid range")
    return {"pid": pid}


def _args_fs_read(args):
    _schema_object(args, ("path",))
    return {"path": _need_str(args["path"])}


def _args_fs_write(args):
    _schema_object(args, ("path", "data_b64"))
    return {
        "path": _need_str(args["path"]),
        "data_b64": _need_str(args["data_b64"]),
    }


def _args_ui_screenshot(args):
    _schema_object(args, (), ("scale",))
    out = {}
    if "scale" in args:
        scale = _need_int(args["scale"])
        if scale not in (1, 8):
            raise InvalidParams("scale enum")
        out["scale"] = scale
    return out


def _valid_event(event):
    if not isinstance(event, dict):
        return False
    kind = event.get("type")
    keys = set(event)
    if kind == "key":
        if not {"type", "usage"} <= keys or not keys <= {"type", "usage", "mods"}:
            return False
        return _is_int(event.get("usage")) and (
            "mods" not in event or _is_int(event.get("mods"))
        )
    if kind == "ptr":
        if not {"type", "x", "y"} <= keys or not keys <= {"type", "x", "y", "buttons"}:
            return False
        return (
            _is_int(event.get("x"))
            and _is_int(event.get("y"))
            and ("buttons" not in event or _is_int(event.get("buttons")))
        )
    return False


def _args_ui_input(args):
    _schema_object(args, ("win", "events"))
    win = _need_int(args["win"])
    events = args["events"]
    if win < 0 or not isinstance(events, list) or len(events) > 64:
        raise InvalidParams("input shape")
    if not all(_valid_event(e) for e in events):
        raise InvalidParams("event shape")
    return {"win": win, "events": events}


def _args_ui_geometry(args):
    _schema_object(args, ("win", "op"), ("space", "percent"))
    win = _need_int(args["win"])
    op = _need_str(args["op"])
    if win < 0 or op not in ("query", "move", "sash"):
        raise InvalidParams("geometry op")
    out = {"win": win, "op": op}
    if op == "move":
        if "space" not in args or "percent" in args:
            raise InvalidParams("move operands")
        out["space"] = _need_int(args["space"])
    elif op == "sash":
        if "percent" not in args or "space" in args:
            raise InvalidParams("sash operands")
        out["percent"] = _need_int(args["percent"])
    elif "space" in args or "percent" in args:
        raise InvalidParams("query operands")
    return out


def _args_gosh_run(args):
    _schema_object(args, ("cmd",), ("timeout_ms",))
    out = {"cmd": _need_str(args["cmd"])}
    if "timeout_ms" in args:
        out["timeout_ms"] = _need_int(args["timeout_ms"])
    return out


def _args_gosh_spawn(args):
    _schema_object(args, ("cmd",))
    return {"cmd": _need_str(args["cmd"])}


AGENTD_ERROR_SCHEMA = {
    "type": "object",
    "properties": {
        "error": {
            "type": "object",
            "properties": {
                "source": {"const": "agentd"},
                "code": {"type": "string"},
                "message": {"type": "string"},
                "detail": {"type": "string"},
            },
            "required": ["source", "code", "message"],
            "additionalProperties": False,
        },
    },
    "required": ["error"],
    "additionalProperties": False,
}


def _tool(name, title, description, properties, required, output, readonly, destructive=False):
    return {
        "name": name,
        "title": title,
        "description": description,
        "inputSchema": {
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        },
        "outputSchema": {"anyOf": [output, AGENTD_ERROR_SCHEMA]},
        "annotations": {
            "title": title,
            "readOnlyHint": readonly,
            "destructiveHint": destructive,
            "idempotentHint": readonly,
            "openWorldHint": False,
        },
    }


_STR = {"type": "string"}
_INT = {"type": "integer"}
_BOOL = {"type": "boolean"}
_B64 = {"type": "string", "contentEncoding": "base64"}

TOOLS = [
    (
        "proc_list",
        "proc.list",
        _tool(
            "proc_list",
            "List guest processes",
            "List up to 64 guest processes through AGENTD proc.list.",
            {},
            [],
            {
                "type": "object",
                "properties": {"procs": {"type": "array", "items": {"type": "object"}}},
                "required": ["procs"],
            },
            True,
        ),
        _args_none,
    ),
    (
        "proc_get",
        "proc.get",
        _tool(
            "proc_get",
            "Get one guest process",
            "Read one process row by pid through AGENTD proc.get.",
            {"pid": dict(_INT, minimum=1)},
            ["pid"],
            {
                "type": "object",
                "properties": {
                    "pid": _INT,
                    "name": _STR,
                    "state": _STR,
                    "exit_status": {"type": ["integer", "null"]},
                },
                "required": ["pid", "name", "state"],
            },
            True,
        ),
        _args_proc_get,
    ),
    (
        "fs_read",
        "fs.read",
        _tool(
            "fs_read",
            "Read a sandbox file",
            "Read a bounded file inside the AGENTD /host/AGENT sandbox.",
            {"path": _STR},
            ["path"],
            {
                "type": "object",
                "properties": {"path": _STR, "size": _INT, "data_b64": _B64},
                "required": ["path", "size", "data_b64"],
            },
            True,
        ),
        _args_fs_read,
    ),
    (
        "fs_write",
        "fs.write",
        _tool(
            "fs_write",
            "Write a sandbox file",
            "Atomically create or replace a bounded file inside the AGENTD /host/AGENT sandbox.",
            {"path": _STR, "data_b64": _B64},
            ["path", "data_b64"],
            {
                "type": "object",
                "properties": {"path": _STR, "size": _INT},
                "required": ["path", "size"],
            },
            False,
            False,
        ),
        _args_fs_write,
    ),
    (
        "ui_windows",
        "ui.windows",
        _tool(
            "ui_windows",
            "List desktop windows",
            "Read the gotabwm strip through AGENTD ui.windows.",
            {},
            [],
            {
                "type": "object",
                "properties": {
                    "seat": _STR,
                    "focused": {"type": ["integer", "null"]},
                    "windows": {"type": "array", "items": {"type": "object"}},
                },
                "required": ["seat", "focused", "windows"],
            },
            True,
        ),
        _args_none,
    ),
    (
        "ui_input",
        "ui.input",
        _tool(
            "ui_input",
            "Inject focused-pane input",
            "Inject a bounded batch of key or pointer events into the focused pane. Requires the AGENTD input capability.",
            {
                "win": dict(_INT, minimum=0),
                "events": {
                    "type": "array",
                    "maxItems": 64,
                    "items": {"type": "object"},
                },
            },
            ["win", "events"],
            {
                "type": "object",
                "properties": {"sent": _INT},
                "required": ["sent"],
            },
            False,
            True,
        ),
        _args_ui_input,
    ),
    (
        "ui_screenshot",
        "ui.screenshot",
        _tool(
            "ui_screenshot",
            "Read the desktop framebuffer",
            "Read the scanout as RGB565 little-endian bytes. scale 8 is the default thumbnail; scale 1 is full resolution and rate-limited by AGENTD.",
            {"scale": {"type": "integer", "enum": [1, 8]}},
            [],
            {
                "type": "object",
                "properties": {
                    "w": _INT,
                    "h": _INT,
                    "format": _STR,
                    "bytes": _INT,
                    "data_b64": _B64,
                },
                "required": ["w", "h", "format", "bytes", "data_b64"],
            },
            True,
        ),
        _args_ui_screenshot,
    ),
    (
        "ui_geometry",
        "ui.geometry",
        _tool(
            "ui_geometry",
            "Query or arrange window geometry",
            "Run one ui.geometry operation. query observes; move and sash drive the desktop and require the AGENTD input capability.",
            {
                "win": dict(_INT, minimum=0),
                "op": {"type": "string", "enum": ["query", "move", "sash"]},
                "space": _INT,
                "percent": _INT,
            },
            ["win", "op"],
            {"type": "object"},
            False,
            True,
        ),
        _args_ui_geometry,
    ),
    (
        "gosh_run",
        "gosh.run",
        _tool(
            "gosh_run",
            "Run one bounded GOSH line",
            "Run one allow-listed GOSH line and return its bounded stdout as base64. Requires the AGENTD term capability.",
            {"cmd": _STR, "timeout_ms": _INT},
            ["cmd"],
            {
                "type": "object",
                "properties": {
                    "exit_status": {"type": ["integer", "null"]},
                    "stdout_bytes": _INT,
                    "truncated": _BOOL,
                    "stdout_b64": _B64,
                },
                "required": ["exit_status", "stdout_bytes", "truncated", "stdout_b64"],
            },
            False,
            True,
        ),
        _args_gosh_run,
    ),
    (
        "gosh_spawn",
        "gosh.spawn",
        _tool(
            "gosh_spawn",
            "Spawn one bounded GOSH line",
            "Spawn one allow-listed GOSH line without waiting for the child and return its pid. Requires the AGENTD term capability.",
            {"cmd": _STR},
            ["cmd"],
            {
                "type": "object",
                "properties": {"pid": _INT},
                "required": ["pid"],
            },
            False,
            True,
        ),
        _args_gosh_spawn,
    ),
]

TOOL_MAP = {name: (verb, spec, validator) for name, verb, spec, validator in TOOLS}
TOOL_SPECS = [spec for _, _, spec, _ in TOOLS]


def _jsonrpc_error(rid, code, message, data=None):
    err = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": rid, "error": err}


def _jsonrpc_result(rid, result):
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def _protocol_error_data(kind):
    return {"source": "agentctl-mcp", "error": kind}


def _safe_refusal(refused):
    code = refused.code if _CODE_RE.match(refused.code or "") else "request_refused"
    base = AGENTD_ERROR_MESSAGES.get(code, "request refused")
    detail = ""
    prefix = base + ": "
    message = refused.message or ""
    if message.startswith(prefix):
        candidate = message[len(prefix):]
        if _DETAIL_RE.match(candidate):
            detail = candidate
    err = {"source": "agentd", "code": code, "message": base}
    if detail:
        err["detail"] = detail
        err["message"] = base + ": " + detail
    return err


def _tool_error_result(refused):
    err = _safe_refusal(refused)
    text = _dump({"error": err})
    return {
        "content": [{"type": "text", "text": text}],
        "structuredContent": {"error": err},
        "isError": True,
    }


def _structured_success(verb, result):
    out = dict(result)
    chunks = out.pop("stream", []) or []
    payload = b"".join(chunks)
    if verb == "gosh.run":
        out["stdout_b64"] = agentctl.b64e(payload)
    elif payload or verb == "ui.screenshot":
        out["data_b64"] = agentctl.b64e(payload)
    elif chunks:
        out["stream_b64"] = agentctl.b64e(payload)
    text = _dump(out)
    # A full-resolution screenshot base64-encodes to about 2.5 MiB.  Do not
    # duplicate that payload into the compatibility text block; structured
    # content is the canonical channel and the text block stays bounded.
    if len(text) > 16384:
        summary = {
            "verb": verb,
            "bytes": out.get("bytes", out.get("stdout_bytes")),
            "structuredContent": True,
        }
        text = _dump(summary)
    return {
        "content": [{"type": "text", "text": text}],
        "structuredContent": out,
        "isError": False,
    }


class MCPHandler:
    """One bounded, sequential MCP JSON-RPC session."""

    def __init__(self, session_getter, trace=None):
        self.session_getter = session_getter
        self.trace = trace or (lambda event: None)
        self.initialized = False
        self.initialized_notification = False

    def _invalid_request(self, rid, message="invalid request"):
        return _jsonrpc_error(rid, -32600, message, _protocol_error_data("invalid_request"))

    def _invalid_params(self, rid, message="invalid params"):
        return _jsonrpc_error(rid, -32602, message, _protocol_error_data("invalid_params"))

    def handle_line(self, line):
        """One input line (bytes, with or without LF) -> one response dict or None."""
        if len(line) > MAX_MCP_LINE:
            return self._invalid_request(None, "message exceeds the adapter bound")
        line = line.rstrip(b"\r\n")
        try:
            obj = _json_loads_line(line)
        except DuplicateKey:
            return self._invalid_request(None, "duplicate object key")
        except (ValueError, UnicodeDecodeError, RecursionError):
            return _jsonrpc_error(
                None, -32700, "parse error", _protocol_error_data("parse_error")
            )
        if not isinstance(obj, dict):
            return self._invalid_request(None)
        rid = obj.get("id")
        has_id = "id" in obj
        if has_id and not (_is_int(rid) or isinstance(rid, str)):
            return self._invalid_request(None)
        if obj.get("jsonrpc") != "2.0" or not isinstance(obj.get("method"), str):
            return self._invalid_request(rid if has_id else None)
        method = obj["method"]
        params = obj.get("params", {})

        if not has_id:
            if method == "notifications/initialized" and self.initialized:
                self.initialized_notification = True
            return None

        if method == "initialize":
            return self._initialize(rid, params)
        if not self.initialized:
            return self._invalid_request(rid, "initialize must be the first request")
        if method == "ping":
            self.trace("ping")
            return _jsonrpc_result(rid, {})
        if method == "tools/list":
            return self._tools_list(rid, params)
        if method == "tools/call":
            return self._tools_call(rid, params)
        return _jsonrpc_error(
            rid,
            -32601,
            "method not found",
            _protocol_error_data("method_not_found"),
        )

    def _initialize(self, rid, params):
        if self.initialized:
            return self._invalid_request(rid, "initialize already completed")
        if not isinstance(params, dict):
            return self._invalid_params(rid)
        if not isinstance(params.get("protocolVersion"), str):
            return self._invalid_params(rid)
        if not isinstance(params.get("capabilities"), dict):
            return self._invalid_params(rid)
        client_info = params.get("clientInfo")
        if not isinstance(client_info, dict):
            return self._invalid_params(rid)
        if not isinstance(client_info.get("name"), str) or not isinstance(client_info.get("version"), str):
            return self._invalid_params(rid)
        self.initialized = True
        self.trace("initialize")
        return _jsonrpc_result(rid, {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {
                "name": SERVER_NAME,
                "title": SERVER_TITLE,
                "version": SERVER_VERSION,
            },
            "instructions": (
                "Bounded VirelaiOS AGENTD adapter. Tool names use underscores "
                "and map onto the same-named agentd verbs with dots. AGENTD "
                "capabilities and refusal codes remain authoritative."
            ),
        })

    def _tools_list(self, rid, params):
        if params is None:
            params = {}
        if not isinstance(params, dict):
            return self._invalid_params(rid)
        unknown = [k for k in params if k not in ("cursor", "_meta")]
        if unknown or "cursor" in params:
            return self._invalid_params(rid)
        self.trace("tools/list")
        return _jsonrpc_result(rid, {"tools": TOOL_SPECS})

    def _tools_call(self, rid, params):
        if not isinstance(params, dict):
            return self._invalid_params(rid)
        unknown = [k for k in params if k not in ("name", "arguments", "_meta")]
        name = params.get("name")
        arguments = params.get("arguments", {})
        if unknown or not isinstance(name, str) or not isinstance(arguments, dict):
            return self._invalid_params(rid)
        entry = TOOL_MAP.get(name)
        if entry is None:
            return self._invalid_params(rid, "unknown tool")
        verb, _spec, validator = entry
        try:
            wire_args = validator(arguments)
        except InvalidParams:
            return self._invalid_params(rid)
        self.trace("tools/call")
        try:
            session = self.session_getter(CONNECT_TIMEOUT)
        except SessionUnavailable as e:
            return _jsonrpc_error(
                rid,
                MCP_TRANSPORT_ERROR,
                "AGENTD session is unavailable",
                {"source": "agentctl-mcp", "error": "session_unavailable", "detail": e.reason},
            )
        try:
            result = session.call(verb, **wire_args)
        except agentctl.Refused as refused:
            return _jsonrpc_result(rid, _tool_error_result(refused))
        except (agentctl.ProtoError, agentctl.PeerGone, TimeoutError):
            return _jsonrpc_error(
                rid,
                MCP_TRANSPORT_ERROR,
                "AGENTD session failed",
                {"source": "agentctl-mcp", "error": "session_failed"},
            )
        return _jsonrpc_result(rid, _structured_success(verb, result))


def _trace_write(stderr, enabled, event):
    # EVENT is always one of the adapter's fixed literals.  In particular the
    # tool name and every argument/result value are deliberately absent.
    if enabled:
        print("agentctl-mcp: " + event, file=stderr, flush=True)


class SocketIO:
    """The small file-like surface agentctl.Session needs over a socket."""

    def __init__(self, sock):
        self.sock = sock

    def read(self, n):
        return self.sock.recv(n)

    def write(self, data):
        self.sock.sendall(data)
        return len(data)

    def flush(self):
        pass

    def fileno(self):
        return self.sock.fileno()

    def close(self):
        self.sock.close()


class BridgeSessionProvider:
    """Owns the Unix-domain rendezvous and the authenticated Session.

    The listener is AF_UNIX only, bound inside a caller-supplied 0700 bridge
    directory.  It is intentionally not a TCP listener: the runner remains
    the only network-adjacent half of the topology.
    """

    def __init__(self, bridge_dir, key_file, trace=None):
        self.bridge_dir = os.path.abspath(bridge_dir)
        self.key_file = key_file
        self.trace = trace or (lambda event: None)
        self.sock_path = os.path.join(self.bridge_dir, "bridge.sock")
        self.token_path = os.path.join(self.bridge_dir, "token")
        self.ready_path = os.path.join(self.bridge_dir, "ready")
        self.session = None
        self.error = None
        self.ready = threading.Event()
        self.stop = threading.Event()
        self.thread = None
        self.listener = None
        self.conn = None

    def start(self):
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _fail(self, reason):
        self.error = reason
        self.ready.set()
        self.trace("session-error")

    def _run(self):
        try:
            agent, seed = agentctl.read_cred(self.key_file)
        except agentctl.Fail:
            self._fail("keyfile")
            return
        try:
            if os.path.islink(self.bridge_dir):
                self._fail("bridge-dir")
                return
            os.makedirs(self.bridge_dir, mode=BRIDGE_DIR_MODE, exist_ok=True)
            os.chmod(self.bridge_dir, BRIDGE_DIR_MODE)
            if len(os.fsencode(self.sock_path)) > 100:
                self._fail("bridge-path")
                return
            if os.path.exists(self.ready_path):
                self._fail("bridge-busy")
                return
            if os.path.exists(self.sock_path):
                os.unlink(self.sock_path)
            token = secrets.token_hex(BRIDGE_TOKEN_BYTES)
            with open(self.token_path, "w", encoding="ascii") as f:
                f.write(token + "\n")
            os.chmod(self.token_path, 0o600)
            listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self.listener = listener
            listener.bind(self.sock_path)
            os.chmod(self.sock_path, 0o600)
            listener.listen(1)
            listener.settimeout(0.5)
            with open(self.ready_path, "w", encoding="ascii") as f:
                f.write("ready\n")
            conn = None
            while not self.stop.is_set():
                try:
                    conn, _ = listener.accept()
                    break
                except socket.timeout:
                    continue
                except OSError:
                    break
            if conn is None:
                self._fail("accept")
                return
            self.conn = conn
            conn.settimeout(None)
            if not self._check_bridge_hello(conn, token):
                self._fail("bridge-handshake")
                return
            io = SocketIO(conn)
            sess = agentctl.Session(io, io)
            sess.connect(agent, seed)
            self.session = sess
            self.trace("session-ready")
        except (agentctl.Refused, agentctl.ProtoError, agentctl.PeerGone,
                TimeoutError, OSError):
            self._fail("agentd-session")
        finally:
            # The accept/listen half is finished either way.  The accepted
            # connection stays open for the session until close().
            try:
                if self.listener is not None:
                    self.listener.close()
            except OSError:
                pass

    @staticmethod
    def _check_bridge_hello(conn, token):
        want = BRIDGE_HELLO + token.encode("ascii") + b"\n"
        got = bytearray()
        while len(got) < len(want) and len(got) < 128:
            b = conn.recv(1)
            if not b:
                return False
            got += b
            if b == b"\n":
                break
        return bytes(got) == want

    def get_session(self, timeout=CONNECT_TIMEOUT):
        if self.session is not None:
            return self.session
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.session is not None:
                return self.session
            if self.error is not None:
                raise SessionUnavailable(self.error)
            time.sleep(0.05)
        raise SessionUnavailable("timeout")

    def close(self):
        self.stop.set()
        try:
            if self.listener is not None:
                self.listener.close()
        except OSError:
            pass
        try:
            if self.conn is not None:
                self.conn.close()
        except OSError:
            pass
        for path in (self.ready_path, self.token_path, self.sock_path):
            try:
                os.unlink(path)
            except FileNotFoundError:
                pass
            except OSError:
                pass


def read_bridge_token(bridge_dir):
    with open(os.path.join(bridge_dir, "token"), "r", encoding="ascii") as f:
        return f.read().strip()


def connect_bridge(bridge_dir, timeout=15.0):
    """Connect the runner stream child to the server's rendezvous socket."""
    bridge_dir = os.path.abspath(bridge_dir)
    ready = os.path.join(bridge_dir, "ready")
    deadline = time.monotonic() + timeout
    while not os.path.exists(ready):
        if time.monotonic() >= deadline:
            raise SessionUnavailable("bridge-ready")
        time.sleep(0.05)
    token = read_bridge_token(bridge_dir)
    sock_path = os.path.join(bridge_dir, "bridge.sock")
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.connect(sock_path)
        sock.sendall(BRIDGE_HELLO + token.encode("ascii") + b"\n")
    except OSError:
        sock.close()
        raise SessionUnavailable("bridge-connect")
    return sock


def _write_all_fd(fd, data):
    view = memoryview(data)
    while view:
        n = os.write(fd, view)
        view = view[n:]


def proxy_stdio(sock, stdin_fd, stdout_fd):
    """Proxy runner-owned stdio <-> the bridge socket until either side closes."""
    def guest_to_host():
        try:
            while True:
                data = os.read(stdin_fd, 4096)
                if not data:
                    break
                sock.sendall(data)
        except OSError:
            pass
        try:
            sock.shutdown(socket.SHUT_WR)
        except OSError:
            pass

    def host_to_guest():
        try:
            while True:
                data = sock.recv(4096)
                if not data:
                    break
                _write_all_fd(stdout_fd, data)
        except OSError:
            pass

    inbound = threading.Thread(target=guest_to_host, daemon=True)
    outbound = threading.Thread(target=host_to_guest, daemon=True)
    inbound.start()
    outbound.start()
    while inbound.is_alive() and outbound.is_alive():
        time.sleep(0.1)
    if not inbound.is_alive():
        try:
            sock.shutdown(socket.SHUT_WR)
        except OSError:
            pass
        outbound.join(timeout=3.0)
    try:
        sock.close()
    except OSError:
        pass
    return 0


def serve_stdio(provider, stdin, stdout, stderr, trace_enabled=False):
    """The MCP stdio loop.  stdout carries only JSON-RPC messages."""
    provider.start()

    def trace(event):
        _trace_write(stderr, trace_enabled, event)

    handler = MCPHandler(provider.get_session, trace=trace)
    try:
        while True:
            line = stdin.readline(MAX_MCP_LINE + 1)
            if not line:
                break
            response = handler.handle_line(line)
            if response is not None:
                stdout.write(_dump_line(response))
                stdout.flush()
    except BrokenPipeError:
        pass
    finally:
        provider.close()
        trace("serve-exit")
    return 0


class SelftestFail(Exception):
    pass


def _selftest_note(msg):
    print("AGENTCTL-MCP: " + msg, file=sys.stderr, flush=True)


def _need(condition, code):
    if not condition:
        raise SelftestFail(code)


class MCPClient:
    """The tiny synchronous MCP client the class-B stream harness drives."""

    def __init__(self, stdin, stdout, timeout=20.0):
        self.stdin = stdin
        self.stdout = stdout
        self.timeout = timeout
        self.next_id = 0

    def notify(self, method):
        self.stdin.write(_dump_line({"jsonrpc": "2.0", "method": method}))
        self.stdin.flush()

    def request(self, method, params=None):
        self.next_id += 1
        rid = self.next_id
        msg = {"jsonrpc": "2.0", "id": rid, "method": method}
        if params is not None:
            msg["params"] = params
        self.stdin.write(_dump_line(msg))
        self.stdin.flush()
        deadline = time.monotonic() + self.timeout
        while True:
            remain = deadline - time.monotonic()
            if remain <= 0:
                raise SelftestFail("mcp-timeout")
            ready, _, _ = select.select([self.stdout], [], [], remain)
            if not ready:
                raise SelftestFail("mcp-timeout")
            line = self.stdout.readline()
            if not line:
                raise SelftestFail("mcp-eof")
            obj = json.loads(line)
            if obj.get("id") == rid:
                return obj

    def call_tool(self, name, arguments=None):
        response = self.request("tools/call", {
            "name": name,
            "arguments": arguments or {},
        })
        if "error" in response:
            raise SelftestFail("tool-protocol-error")
        return response.get("result") or {}


def run_mcp_selftest(client):
    init = client.request("initialize", {
        "protocolVersion": PROTOCOL_VERSION,
        "capabilities": {},
        "clientInfo": {"name": "vgate", "version": "1"},
    })
    result = init.get("result") or {}
    _need(result.get("protocolVersion") == PROTOCOL_VERSION, "initialize-version")
    _need("tools" in (result.get("capabilities") or {}), "initialize-tools")
    _selftest_note("ok initialize")
    client.notify("notifications/initialized")

    listed = client.request("tools/list", {})
    names = [t.get("name") for t in (listed.get("result") or {}).get("tools", [])]
    _need(sorted(names) == sorted(TOOL_MAP), "tools-list-shape")
    _selftest_note("ok tools-list")

    proc = client.call_tool("proc_list")
    rows = (proc.get("structuredContent") or {}).get("procs")
    _need(isinstance(rows, list) and any(
        r.get("name") == "AGENTD.ELF" and r.get("state") == "running" for r in rows
    ), "proc-list-shape")
    _selftest_note("ok proc-list")

    write = client.call_tool("fs_write", {
        "path": "MCP.TXT",
        "data_b64": agentctl.b64e(agentctl.PAYLOAD),
    })
    _need((write.get("structuredContent") or {}).get("size") == len(agentctl.PAYLOAD),
          "fs-write-shape")
    _selftest_note("ok fs-write")

    read = client.call_tool("fs_read", {"path": "MCP.TXT"})
    data = (read.get("structuredContent") or {}).get("data_b64", "")
    _need(agentctl.b64d(data) == agentctl.PAYLOAD, "fs-read-shape")
    _selftest_note("ok fs-read")

    gosh = client.call_tool("gosh_run", {
        "cmd": "echo " + agentctl.STDOUT_SENTINEL.decode("ascii"),
    })
    structured = gosh.get("structuredContent") or {}
    stdout = agentctl.b64d(structured.get("stdout_b64", ""))
    _need(structured.get("exit_status") == 0 and agentctl.STDOUT_SENTINEL in stdout,
          "gosh-run-shape")
    _selftest_note("ok gosh-run")

    deadline = time.monotonic() + agentctl.UI_WAIT
    while True:
        windows = client.call_tool("ui_windows")
        structured = windows.get("structuredContent") or {}
        rows = structured.get("windows") or []
        focused = [r for r in rows if r.get("focused") is True]
        if (structured.get("seat") == "gotabwm"
                and any(r.get("title") == "Calc" for r in rows)
                and len(focused) == 1):
            break
        if time.monotonic() >= deadline:
            raise SelftestFail("ui-windows-timeout")
        time.sleep(1)
    _selftest_note("ok ui-windows")

    denied = client.call_tool("ui_input", {
        "win": 0,
        "events": [{"type": "key", "usage": 4}],
    })
    error = (denied.get("structuredContent") or {}).get("error") or {}
    _need(denied.get("isError") is True, "capability-not-refused")
    _need(error.get("source") == "agentd" and error.get("code") == "cap_required",
          "capability-error-shape")
    _need(error.get("detail") == "input", "capability-detail-shape")
    _selftest_note("ok capability-denial")


def _validate_selftest_stderr(stderr_bytes, forbidden):
    for value in forbidden:
        if value and value in stderr_bytes:
            raise SelftestFail("redaction-secret")
    allowed = re.compile(
        rb"^agentctl-mcp: (initialize|ping|tools/list|tools/call|session-ready|session-error|serve-exit)$"
    )
    for line in stderr_bytes.splitlines():
        if not allowed.match(line):
            raise SelftestFail("redaction-log-shape")


def stream_selftest(key_file):
    """Runner-stream half plus a real MCP stdio server child.

    The class-B gate cannot independently launch the MCP client and then hand
    its stdin/stdout to a runner child.  This harness therefore performs the
    same topology in one runner child: it spawns ``serve`` with pipes (the
    exact stdio server shape), connects this process's runner-owned stdio to
    the server through the Unix-domain bridge, and drives initialize/list/call
    through the MCP pipe.
    """
    bridge_dir = tempfile.mkdtemp(prefix="vmcp-", dir="/tmp")
    server = None
    sock = None
    try:
        script = os.path.abspath(__file__)
        server = subprocess.Popen(
            [
                sys.executable,
                script,
                "serve",
                "--bridge-dir", bridge_dir,
                "--key-file", key_file,
                "--trace",
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        sock = connect_bridge(bridge_dir)
        try:
            bridge_token = read_bridge_token(bridge_dir).encode("ascii")
        except OSError:
            bridge_token = b""
        # Start the byte proxy.  Its daemon threads intentionally stay in the
        # background while the synchronous MCP client uses the server pipes.
        proxy_stdio_detached(sock, sys.stdin.fileno(), sys.stdout.fileno())
        client = MCPClient(server.stdin, server.stdout)
        run_mcp_selftest(client)
        try:
            server.stdin.close()
        except OSError:
            pass
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=5)
            raise SelftestFail("server-exit")
        server_stderr = server.stderr.read()
        forbidden = []
        try:
            agent, seed = agentctl.read_cred(key_file)
            forbidden.append(seed.hex().encode("ascii"))
        except agentctl.Fail:
            pass
        forbidden.extend([
            agentctl.PAYLOAD,
            agentctl.NESTED_PAYLOAD,
            agentctl.STDOUT_SENTINEL,
        ])
        forbidden.append(bridge_token)
        _validate_selftest_stderr(server_stderr, forbidden)
        _selftest_note("ok redaction")
        if server.returncode != 0:
            raise SelftestFail("server-status")
        _selftest_note("PASS selftest")
        return 0
    except SelftestFail as e:
        _selftest_note("FAIL " + str(e))
        return 1
    except Exception as e:
        _selftest_note("FAIL harness-" + type(e).__name__)
        return 1
    finally:
        if server is not None and server.poll() is None:
            server.kill()
            try:
                server.wait(timeout=2)
            except subprocess.TimeoutExpired:
                pass
        try:
            if sock is not None:
                sock.close()
        except OSError:
            pass
        shutil.rmtree(bridge_dir, ignore_errors=True)


def proxy_stdio_detached(sock, stdin_fd, stdout_fd):
    """Start proxy_stdio's pumps without waiting for stream shutdown."""
    def guest_to_host():
        try:
            while True:
                data = os.read(stdin_fd, 4096)
                if not data:
                    break
                sock.sendall(data)
        except OSError:
            pass

    def host_to_guest():
        try:
            while True:
                data = sock.recv(4096)
                if not data:
                    break
                _write_all_fd(stdout_fd, data)
        except OSError:
            pass

    threading.Thread(target=guest_to_host, daemon=True).start()
    threading.Thread(target=host_to_guest, daemon=True).start()


def cmd_serve(args):
    provider = BridgeSessionProvider(
        args.bridge_dir,
        args.key_file,
        trace=lambda event: _trace_write(sys.stderr, args.trace, event),
    )
    return serve_stdio(provider, sys.stdin.buffer, sys.stdout.buffer,
                       sys.stderr, trace_enabled=args.trace)


def cmd_bridge(args):
    try:
        sock = connect_bridge(args.bridge_dir)
    except (SessionUnavailable, OSError):
        print("agentctl-mcp: FAIL bridge-connect", file=sys.stderr, flush=True)
        return 1
    return proxy_stdio(sock, sys.stdin.fileno(), sys.stdout.fileno())


def cmd_stream_selftest(args):
    return stream_selftest(args.key_file)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="agentctl_mcp.py",
        description="bounded MCP adapter for the AGENTD verb surface",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    serve = sub.add_parser(
        "serve",
        help="run the MCP stdio server (stdin/stdout are MCP JSON-RPC)",
    )
    serve.add_argument("--bridge-dir", required=True,
                       help="private host-local rendezvous directory")
    serve.add_argument("--key-file", required=True,
                       help="'<agent> <64 lowercase hex seed>' file")
    serve.add_argument("--trace", action="store_true",
                       help="write fixed-shape operational trace lines to stderr")
    serve.set_defaults(fn=cmd_serve)

    bridge = sub.add_parser(
        "bridge",
        help="run as --net-tcp-connect-stream (stdin/stdout are the guest byte stream)",
    )
    bridge.add_argument("--bridge-dir", required=True,
                        help="the same private rendezvous directory serve uses")
    bridge.set_defaults(fn=cmd_bridge)

    selftest = sub.add_parser(
        "stream-selftest",
        help="class-B stream harness: bridge plus a piped MCP stdio server",
    )
    selftest.add_argument("--key-file", required=True)
    selftest.set_defaults(fn=cmd_stream_selftest)

    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
