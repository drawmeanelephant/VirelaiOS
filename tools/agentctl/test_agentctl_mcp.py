#!/usr/bin/env python3
"""Class-A tests for the bounded MCP adapter (card #4004).

Run: python3 -m unittest tools/agentctl/test_agentctl_mcp.py
"""

import base64
import json
import os
import re
import select
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agentctl  # noqa: E402
import agentctl_mcp  # noqa: E402
import test_agentctl  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
TESTDATA = os.path.join(HERE, "testdata")
SERVER = os.path.join(HERE, "agentctl_mcp.py")


def connect_sim(cred=test_agentctl.DEVIN, **simkw):
    wire = test_agentctl.FakeWire()
    test_agentctl.SimDaemon(wire, **simkw)
    session = agentctl.Session(wire, wire)
    session.connect(*cred)
    handler = agentctl_mcp.MCPHandler(lambda timeout=0: session)
    return handler, wire, session


def handle_obj(handler, obj):
    raw = json.dumps(obj, separators=(",", ":")).encode("utf-8") + b"\n"
    response = handler.handle_line(raw)
    return None if response is None else response


def initialize(handler, rid=1):
    return handle_obj(handler, {
        "jsonrpc": "2.0",
        "id": rid,
        "method": "initialize",
        "params": {
            "protocolVersion": agentctl_mcp.PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "unit", "version": "1"},
        },
    })


def transcript_pair(name):
    with open(os.path.join(TESTDATA, name + ".in.jsonl"), "rb") as f:
        inputs = f.read().splitlines(keepends=True)
    with open(os.path.join(TESTDATA, name + ".out.jsonl"), "rb") as f:
        want = f.read().splitlines(keepends=True)
    return inputs, want


def run_transcript(handler, inputs):
    got = []
    for line in inputs:
        response = handler.handle_line(line)
        if response is not None:
            got.append(agentctl_mcp._dump_line(response))
    return got


class TestToolSurface(unittest.TestCase):
    def test_bounded_tool_names_and_verbs(self):
        want = {
            "proc_list": "proc.list",
            "proc_get": "proc.get",
            "fs_read": "fs.read",
            "fs_write": "fs.write",
            "ui_windows": "ui.windows",
            "ui_input": "ui.input",
            "ui_screenshot": "ui.screenshot",
            "ui_geometry": "ui.geometry",
            "gosh_run": "gosh.run",
            "gosh_spawn": "gosh.spawn",
        }
        self.assertEqual({name: verb for name, (verb, _spec, _v) in agentctl_mcp.TOOL_MAP.items()}, want)
        self.assertEqual(len(agentctl_mcp.TOOL_SPECS), len(want))
        for spec in agentctl_mcp.TOOL_SPECS:
            self.assertEqual(spec["inputSchema"]["type"], "object")
            self.assertFalse(spec["inputSchema"]["additionalProperties"])
            self.assertIn("outputSchema", spec)

    def test_initialize_shape(self):
        handler, _w, _s = connect_sim()
        response = initialize(handler)
        result = response["result"]
        self.assertEqual(result["protocolVersion"], agentctl_mcp.PROTOCOL_VERSION)
        self.assertEqual(result["capabilities"], {"tools": {"listChanged": False}})
        self.assertEqual(result["serverInfo"]["name"], "virelaios-agentd")


class TestGoldenTranscripts(unittest.TestCase):
    def test_main_transcript(self):
        handler, _w, _s = connect_sim()
        inputs, want = transcript_pair("mcp-main")
        self.assertEqual(run_transcript(handler, inputs), want)

    def test_error_transcript(self):
        handler, _w, _s = connect_sim(cred=test_agentctl.VIEWER)
        inputs, want = transcript_pair("mcp-errors")
        self.assertEqual(run_transcript(handler, inputs), want)


class TestMalformedRequests(unittest.TestCase):
    def setUp(self):
        self.handler, _w, _s = connect_sim()
        initialize(self.handler)

    def error_code(self, raw):
        response = self.handler.handle_line(raw)
        self.assertIsNotNone(response)
        self.assertIn("error", response)
        return response["error"]["code"]

    def test_malformed_json_is_parse_error(self):
        self.assertEqual(self.error_code(b"{\n"), -32700)
        self.assertEqual(self.error_code(b"not json\n"), -32700)

    def test_non_object_and_batch_are_invalid_request(self):
        self.assertEqual(self.error_code(b"null\n"), -32600)
        self.assertEqual(self.error_code(b"[]\n"), -32600)

    def test_wrong_jsonrpc_and_missing_method(self):
        self.assertEqual(self.error_code(b'{"jsonrpc":"1.0","id":1,"method":"ping"}\n'), -32600)
        self.assertEqual(self.error_code(b'{"jsonrpc":"2.0","id":1}\n'), -32600)

    def test_bad_id_and_duplicate_key(self):
        self.assertEqual(self.error_code(b'{"jsonrpc":"2.0","id":true,"method":"ping"}\n'), -32600)
        self.assertEqual(self.error_code(b'{"jsonrpc":"2.0","id":1,"id":2,"method":"ping"}\n'), -32600)

    def test_oversized_line(self):
        line = b'{"jsonrpc":"2.0","id":1,"method":"ping","params":"' + b"x" * agentctl_mcp.MAX_MCP_LINE + b'"}\n'
        self.assertEqual(self.error_code(line), -32600)

    def test_unknown_method(self):
        self.assertEqual(self.error_code(b'{"jsonrpc":"2.0","id":9,"method":"resources/list"}\n'), -32601)

    def test_notifications_have_no_response(self):
        self.assertIsNone(self.handler.handle_line(b'{"jsonrpc":"2.0","method":"notifications/initialized"}\n'))
        self.assertIsNone(self.handler.handle_line(b'{"jsonrpc":"2.0","method":"notifications/cancelled","params":{"requestId":1}}\n'))

    def test_tools_call_shape_errors(self):
        cases = [
            {"name": "not-a-tool", "arguments": {}},
            {"name": "proc_list", "arguments": {"x": 1}},
            {"name": "proc_get", "arguments": {"pid": "7"}},
            {"name": "proc_get", "arguments": {"pid": 0}},
            {"name": "fs_write", "arguments": {"path": "X", "data_b64": 4}},
            {"name": "ui_input", "arguments": {"win": 0, "events": [{"type": "wheel"}]}},
        ]
        for params in cases:
            response = handle_obj(self.handler, {
                "jsonrpc": "2.0", "id": 20, "method": "tools/call", "params": params,
            })
            self.assertEqual(response["error"]["code"], -32602, params)

    def test_request_before_initialize(self):
        handler, _w, _s = connect_sim()
        response = handle_obj(handler, {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
        self.assertEqual(response["error"]["code"], -32600)
        self.assertEqual(response["error"]["message"], "initialize must be the first request")

    def test_second_initialize_and_bad_client_info(self):
        response = initialize(self.handler, rid=77)
        self.assertEqual(response["error"]["code"], -32600)
        handler, _w, _s = connect_sim()
        response = handle_obj(handler, {
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": agentctl_mcp.PROTOCOL_VERSION,
                       "capabilities": {}, "clientInfo": {"name": "unit"}},
        })
        self.assertEqual(response["error"]["code"], -32602)


class TestAgentdMapping(unittest.TestCase):
    def test_gosh_stdout_is_base64_structured_content(self):
        handler, _w, _s = connect_sim()
        initialize(handler)
        response = handle_obj(handler, {
            "jsonrpc": "2.0", "id": 3, "method": "tools/call",
            "params": {"name": "gosh_run", "arguments": {"cmd": "echo hello"}},
        })
        structured = response["result"]["structuredContent"]
        self.assertFalse(response["result"]["isError"])
        self.assertEqual(agentctl.b64d(structured["stdout_b64"]), b"hello\n")
        self.assertNotIn("stream", structured)

    def test_path_refusal_is_structured_tool_error(self):
        handler, _w, _s = connect_sim()
        initialize(handler)
        response = handle_obj(handler, {
            "jsonrpc": "2.0", "id": 4, "method": "tools/call",
            "params": {"name": "fs_read", "arguments": {"path": "../SECRETS.TXT"}},
        })
        result = response["result"]
        err = result["structuredContent"]["error"]
        self.assertTrue(result["isError"])
        self.assertEqual(err["source"], "agentd")
        self.assertEqual(err["code"], "path_rejected")
        self.assertNotIn("../SECRETS.TXT", json.dumps(response))

    def test_capability_refusal_keeps_the_cap_detail(self):
        handler, _w, _s = connect_sim(cred=test_agentctl.VIEWER)
        initialize(handler)
        response = handle_obj(handler, {
            "jsonrpc": "2.0", "id": 5, "method": "tools/call",
            "params": {"name": "fs_read", "arguments": {"path": "SEED.TXT"}},
        })
        err = response["result"]["structuredContent"]["error"]
        self.assertEqual(err["code"], "cap_required")
        self.assertEqual(err["detail"], "file")
        self.assertEqual(
            err["message"],
            "the agent's declared caps do not include this capability: file",
        )

    def test_untrusted_refusal_text_is_not_reflected(self):
        handler, _w, _s = connect_sim()
        initialize(handler)
        forged = agentctl.Refused("path_rejected", "echoes agentctl-payload-sentinel-44")
        err = agentctl_mcp._safe_refusal(forged)
        self.assertEqual(err["message"], agentctl_mcp.AGENTD_ERROR_MESSAGES["path_rejected"])
        self.assertNotIn("payload-sentinel", json.dumps(err))


class SocketSimWire(test_agentctl.FakeWire):
    """SimDaemon replies written straight onto the bridge test socket."""

    def __init__(self, conn):
        super().__init__()
        self.conn = conn

    def push(self, obj_or_bytes):
        if isinstance(obj_or_bytes, (dict, list)):
            data = json.dumps(obj_or_bytes, separators=(",", ":")).encode()
        else:
            data = obj_or_bytes
        self.conn.sendall(data + b"\n")


def run_socket_sim(conn):
    wire = SocketSimWire(conn)
    test_agentctl.SimDaemon(wire)
    stream = conn.makefile("rb")
    while True:
        line = stream.readline()
        if not line:
            return
        wire.on_send(line.rstrip(b"\r\n"))


class StreamSelftestSim(test_agentctl.SimDaemon):
    """The stream-selftest fixture: real fs write/read state, mcp's caps."""

    def __init__(self, wire, **kw):
        self.files = {}
        super().__init__(wire, **kw)

    def v_fs_write(self, rid, obj):
        data = base64.b64decode(obj.get("data_b64", ""), validate=True)
        self.files[obj.get("path")] = data
        self.ok(rid, {"path": obj.get("path"), "size": len(data)})

    def v_fs_read(self, rid, obj):
        data = self.files.get(obj.get("path"))
        if data is None:
            self.err(rid, "not_found")
            return
        self.ok(rid, {
            "path": obj.get("path"),
            "size": len(data),
            "data_b64": agentctl.b64e(data),
        })


def run_stream_selftest_sim(conn):
    wire = SocketSimWire(conn)
    seed = bytes.fromhex("0e" * 32)
    keyring = {"mcp": (seed, ["file", "process", "window", "term"], False)}
    StreamSelftestSim(wire, keyring=keyring)
    stream = conn.makefile("rb")
    while True:
        line = stream.readline()
        if not line:
            return
        wire.on_send(line.rstrip(b"\r\n"))


def wait_ready(path, proc, timeout=5):
    deadline = time.monotonic() + timeout
    ready = os.path.join(path, "ready")
    while time.monotonic() < deadline:
        if os.path.exists(ready):
            return
        if proc.poll() is not None:
            raise AssertionError("server exited before ready")
        time.sleep(0.02)
    raise AssertionError("server never wrote ready")


def write_mcp(proc, obj):
    proc.stdin.write(json.dumps(obj, separators=(",", ":")).encode() + b"\n")
    proc.stdin.flush()


def read_mcp(proc, timeout=5):
    ready, _, _ = select.select([proc.stdout], [], [], timeout)
    if not ready:
        raise AssertionError("timed out waiting for an MCP response")
    line = proc.stdout.readline()
    if not line:
        raise AssertionError("MCP stdout closed")
    return json.loads(line)


class TestEndToEndRedaction(unittest.TestCase):
    def test_stdio_server_bridge_and_stderr_redaction(self):
        with tempfile.TemporaryDirectory(prefix="vmcp-test-", dir="/tmp") as bridge_dir:
            seed_hex = "0a" * 32
            key_path = os.path.join(bridge_dir, "devin.key")
            with open(key_path, "w", encoding="ascii") as f:
                f.write("devin " + seed_hex + "\n")
            proc = subprocess.Popen(
                [sys.executable, SERVER, "serve", "--bridge-dir", bridge_dir,
                 "--key-file", key_path, "--trace"],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            )
            parent = None
            bridge_proc = None
            try:
                wait_ready(bridge_dir, proc)
                with open(os.path.join(bridge_dir, "token"), "r", encoding="ascii") as f:
                    token = f.read().strip().encode("ascii")
                parent, child = socket.socketpair()
                bridge_proc = subprocess.Popen(
                    [sys.executable, SERVER, "bridge", "--bridge-dir", bridge_dir],
                    stdin=child, stdout=child, stderr=subprocess.PIPE,
                )
                child.close()
                thread = threading.Thread(target=run_socket_sim, args=(parent,), daemon=True)
                thread.start()

                write_mcp(proc, {
                    "jsonrpc": "2.0", "id": 1, "method": "initialize",
                    "params": {"protocolVersion": agentctl_mcp.PROTOCOL_VERSION,
                               "capabilities": {},
                               "clientInfo": {"name": "redaction", "version": "1"}},
                })
                self.assertIn("result", read_mcp(proc))
                write_mcp(proc, {"jsonrpc": "2.0", "method": "notifications/initialized"})
                calls = [
                    (2, "proc_list", {}),
                    (3, "fs_write", {"path": "HELLO.TXT",
                                      "data_b64": agentctl.b64e(agentctl.PAYLOAD)}),
                    (4, "fs_read", {"path": "HELLO.TXT"}),
                    (5, "gosh_run", {"cmd": "echo " + agentctl.STDOUT_SENTINEL.decode()}),
                ]
                for rid, name, arguments in calls:
                    write_mcp(proc, {
                        "jsonrpc": "2.0", "id": rid, "method": "tools/call",
                        "params": {"name": name, "arguments": arguments},
                    })
                    response = read_mcp(proc)
                    self.assertIn("result", response, response)
                proc.stdin.close()
                self.assertEqual(proc.wait(timeout=5), 0)
                self.assertEqual(bridge_proc.wait(timeout=5), 0)
                stderr = proc.stderr.read()
                bridge_stderr = bridge_proc.stderr.read()
                proc.stderr.close()
                bridge_proc.stderr.close()
                proc.stdout.close()
                forbidden = [
                    seed_hex.encode(),
                    token,
                    agentctl.PAYLOAD,
                    agentctl.NESTED_PAYLOAD,
                    agentctl.STDOUT_SENTINEL,
                ]
                for stream in (stderr, bridge_stderr):
                    for value in forbidden:
                        self.assertNotIn(value, stream)
                self.assertEqual(bridge_stderr, b"")
                allowed = re.compile(
                    rb"^agentctl-mcp: (initialize|ping|tools/list|tools/call|session-ready|session-error|serve-exit)$"
                )
                self.assertTrue(stderr)
                for line in stderr.splitlines():
                    self.assertRegex(line, allowed)
            finally:
                if parent is not None:
                    try:
                        parent.close()
                    except OSError:
                        pass
                if bridge_proc is not None and bridge_proc.poll() is None:
                    bridge_proc.kill()
                    bridge_proc.wait(timeout=2)
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=2)


class TestStreamSelftestHarness(unittest.TestCase):
    def test_stream_selftest_over_a_socketpair_guest_wire(self):
        parent, child = socket.socketpair()
        thread = threading.Thread(
            target=run_stream_selftest_sim, args=(parent,), daemon=True
        )
        thread.start()
        with tempfile.TemporaryDirectory(prefix="vmcp-key-", dir="/tmp") as key_dir:
            seed_hex = "0e" * 32
            key_path = os.path.join(key_dir, "mcp.key")
            with open(key_path, "w", encoding="ascii") as f:
                f.write("mcp " + seed_hex + "\n")
            proc = subprocess.Popen(
                [sys.executable, SERVER, "stream-selftest", "--key-file", key_path],
                stdin=child, stdout=child, stderr=subprocess.PIPE,
            )
            child.close()
            try:
                rc = proc.wait(timeout=20)
                stderr = proc.stderr.read()
                proc.stderr.close()
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=2)
            self.assertEqual(rc, 0, stderr.decode(errors="replace"))
            self.assertIn(b"AGENTCTL-MCP: PASS selftest", stderr)
            for secret in (seed_hex.encode(), agentctl.PAYLOAD,
                           agentctl.STDOUT_SENTINEL):
                self.assertNotIn(secret, stderr)
        parent.close()


if __name__ == "__main__":
    unittest.main()
