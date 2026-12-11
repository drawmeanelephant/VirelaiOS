"""Shared host flintd launch helpers for vgate archive probes."""

import os
import socket
import subprocess
import sys
import time


def oracle_module():
    lib = os.path.join(os.getcwd(), "tools", "lib")
    if lib not in sys.path:
        sys.path.insert(0, lib)
    import oracle
    return oracle


def resolve_server():
    oracle = oracle_module()
    server = oracle.resolve_or_exit("flint-server")
    flintd = os.path.join(str(server.root), "zig-out", "bin", "flintd")
    return server, flintd


def resolve_server_specrev(want):
    server, flintd = resolve_server()
    specrev_path = os.path.join(str(server.root), "SPECREV")
    specrev = open(specrev_path, encoding="utf-8").read().strip()
    if specrev != want:
        sys.exit("flint-server SPECREV=%s, pinned oracle wants %s" % (specrev, want))
    return server, flintd, specrev


def resolve_client():
    oracle = oracle_module()
    client = oracle.resolve_or_exit("flint-client")
    flint = os.path.join(str(client.root), "zig-out", "bin", "flint")
    return client, flint


def write_auth_key(run_dir, key_hex):
    path = os.path.join(run_dir, "flint-auth.key")
    open(path, "w", encoding="utf-8").write(key_hex + "\n")
    return path


def guard_port(port):
    subprocess.run([sys.executable,
                    os.path.join("tools", "lib", "port_guard.py"),
                    str(port)],
                   check=True)
    time.sleep(0.2)


def launch(flintd, store, port, log_path, auth_key_file=None, *,
           guard=True, log_mode="wb", up_error=None,
           exit_on_death=False, require_up=True):
    if guard:
        guard_port(port)
    if hasattr(log_path, "write"):
        log = log_path
    else:
        log = open(log_path, log_mode)
    argv = [flintd, "serve", "--store=" + store,
            "--listen=127.0.0.1:%d" % port]
    if auth_key_file is not None:
        argv.append("--auth-key=" + auth_key_file)
    proc = subprocess.Popen(
        argv, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    if up_error is None:
        log_name = log.name if hasattr(log, "name") else os.fspath(log_path)
        up_error = "flintd did not come up on 127.0.0.1:%d (see %s)" % (
            port, os.path.basename(log_name))
    up = False
    for _ in range(100):
        try:
            conn = socket.create_connection(("127.0.0.1", port), 0.2)
            conn.close()
            up = True
            break
        except OSError:
            if proc.poll() is not None:
                if exit_on_death:
                    sys.exit(up_error)
                break
            time.sleep(0.1)
    if require_up and not up:
        sys.exit(up_error)
    return proc, log
