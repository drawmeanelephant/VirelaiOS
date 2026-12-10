# live-httpd.spec -- GOHTTPD.ELF (exec'd) serves HTTP/1.1 on port 8080.
#
# M71l (#1571) proved the passive open only -- the monitor showed
# tcp=listen while the one-shot responder lived. Second pass (#2200):
# GOHTTPD is a persistent server on the slot-80 handle listener
# (vi.SocketListen), so the gate now drives real exchanges with the
# runner's --net-tcp-connect host clients:
#
#   01 passive listen (kept leg)
#   02 two clients on one listener without a restart
#   03 keep-alive: three requests on ONE connection (GET, GET 404, HEAD)
#   04 refusal surface: traversal 404, POST 405, garbage 400
#   05 HTTPS: --tls on 8443, host TLS 1.3 client over the
#      --net-tcp-connect-stream relay, cert DER + body checked (M135a)
#   06 negative: a TLS 1.2-only client gets the protocol_version alert
#      in the serial log
#   07 M201c: the shipped manifest's httpd row enabled — INIT.ELF owns
#      the lifecycle (order-1 start, kill 137 -> backoff -> supervisor
#      relisten -> a second client served)
#   08 opt-out: the shipped manifest as-is (httpd enabled=false) boots
#      to the seat with no svc: start for it
#   09 M209a: --admin over TLS with NO httpd-admin store row -> the
#      section does not exist (404); the run then stages SECRETS.TXT
#   10 M209a: --admin over TLS with the row: one connection carries the
#      whole suite — procs 200 (GOHTTPD.ELF in the table), grants 200
#      (rows or the named unknown), wrong creds 401, GET /SECRETS.TXT
#      404 while the file is armed (the card's first check, pinned),
#      unknown admin path 404, index 200
#   11 M209a: --admin over plaintext -> 403 'admin requires tls'
#   12 M209b: /admin/screen.png on an ARMED framebuffer (--screen boots
#      the virtio-gpu) — the authed GET answers image/png whose IHDR is
#      the fixed 1280x720 frame; the unauthed GET on the same boot is 401
#   13 M209b: same TLS+row shape with NO graphics device — scanout_read's
#      ENXIO answers 503 by name
#   14 M225c: httpd+flintd test manifest, overlapping HTTPS/SSH/FLINT/
#      outbound sessions, ninth-connection refusal, supervised restart
#
# The kernel's child_limit=2 bounds simultaneous children and every
# --net-tcp-connect client fires on its own dispatch queue at the same
# marker, so a literal third SEQUENTIAL connect in one boot is not
# expressible: run 02 instead proves the accept loop iterates -- one
# client's session completes and the pending child is served after it.
# Runs 02/03/04 re-accept five sessions total on one listener, and the
# payload clients FIN on the response so client-initiated close is
# covered too. GOHTTPD.ELF is staged into the share by the setup hook
# along with the HTTPD.TXT fixture the file route serves.
#
# HOST PREREQUISITE (fails honestly when missing):
#   bash tools/go/build-gohttpd.sh  ->  .build/go/GOHTTPD.ELF

vgate_name live-httpd "GOHTTPD.ELF persistent HTTP/1.1 on 8080 (sequential, keep-alive, refusals)"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_fmt kernel/src/tcp.zig kernel/src/syscall.zig kernel/src/monitor.zig user/src/lib/ui.zig build.zig
vgate_lease 24557
vgate_lease 24558
vgate_lease 24559

vgate_file script-1.txt <<'EOF'
net ip 10.0.0.1
exec GOHTTPD.ELF
echo httpd-launched
EOF

vgate_file script-2.txt <<'EOF'
procs
net
echo httpd-ok
EOF

vgate_file script-3.txt <<'EOF'
procs
kill GOHTTPD.ELF
echo httpd-killed
EOF

# run 02 payloads: one request each, explicit Connection: close.
vgate_file req-index.txt <<'EOF'
GET / HTTP/1.1
Connection: close

EOF

vgate_file req-file.txt <<'EOF'
GET /HTTPD.TXT HTTP/1.1
Connection: close

EOF

# run 03 payload: three pipelined requests on one keep-alive connection.
vgate_file req-keepalive.txt <<'EOF'
GET / HTTP/1.1

GET /NOPE.TXT HTTP/1.1

HEAD /healthz HTTP/1.1
Connection: close

EOF

# run 04 payloads: a traversal probe (404, keep-alive survives it) then
# POST (405, closes), and a second client whose bytes are not HTTP (400).
vgate_file req-errors.txt <<'EOF'
GET /../SECRETS.TXT HTTP/1.1

POST / HTTP/1.1

EOF

vgate_file req-garbage.txt <<'EOF'
HELLO WORLD

EOF

# run 05/06: the TLS-over-stdio client. ssl.MemoryBIO drives TLS 1.3 over the
# runner's byte relay; stderr is the evidence channel (into the run log).
# argv: CERT_DER_PATH [tls12]
vgate_file tlscli.py <<'EOF'
#!/usr/bin/env python3
import os, ssl, sys

cert_path = sys.argv[1]
tls12 = len(sys.argv) > 2 and sys.argv[2] == "tls12"

ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE
if tls12:
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.maximum_version = ssl.TLSVersion.TLSv1_2
else:
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.maximum_version = ssl.TLSVersion.TLSv1_3

inbio = ssl.MemoryBIO()
outbio = ssl.MemoryBIO()
so = ctx.wrap_bio(inbio, outbio, server_side=False)

def flush():
    while True:
        b = outbio.read()
        if not b:
            return
        os.write(1, b)

# Handshake loop: flush outgoing BIO, feed incoming stdin. An SSLError means
# the peer's alert arrived — print it for the log and stop.
ok = False
while True:
    try:
        so.do_handshake()
        ok = True
        break
    except ssl.SSLWantReadError:
        flush()
        block = os.read(0, 65536)
        if not block:
            break
        inbio.write(block)
    except ssl.SSLWantWriteError:
        flush()
    except ssl.SSLError as e:
        sys.stderr.write("TLSCLI: handshake ssl error %r\n" % (e,))
        break
    flush()

if not ok:
    sys.exit(0 if tls12 else 2)

peer = so.getpeercert(binary_form=True)
want = open(cert_path, "rb").read()
sys.stderr.write("TLSCLI: handshake ok, peer cert %d bytes, fixture match=%s\n"
                 % (len(peer or b""), peer == want))
so.write(b"GET / HTTP/1.1\r\nConnection: close\r\n\r\n")
flush()
body = b""
while True:
    try:
        d = so.read(4096)
        if not d:
            break
        body += d
    except ssl.SSLWantReadError:
        pass
    except ssl.SSLError as e:
        sys.stderr.write("TLSCLI: read err %r\n" % (e,))
        break
    block = os.read(0, 65536)
    if not block:
        break
    inbio.write(block)
sys.stderr.write("TLSCLI: body=%r\n" % body)
if b"VirelaiOS" not in body:
    sys.exit(3)
sys.exit(0)
EOF

# script-1.txt's `net ip` matters here too: SocketListen refuses ENXIO
# until the guest carries an IP (leg 07's comment names the rule), and
# without this line the legs raced autonomous DHCP — observed failing as
# 'httpd: listen failed' under a loaded host (2026-10-27).
vgate_file script-tls.txt <<'EOF'
net ip 10.0.0.1
exec GOHTTPD.ELF --tls /host/TLS.CRT /host/TLS.SEED 8443
echo tls-launched
EOF

vgate_file script-tls-kill.txt <<'EOF'
procs
kill GOHTTPD.ELF
echo tls-killed
EOF

vgate_setup_python_archive tools/gate/spec-support/live-httpd.pyar setup-01

# ---- 01: passive open (the kept M71l leg) --------------------------------
vgate_run 01 -- --net '$RUN_DIR/cap.bin' --script '$RUN_DIR/script-1.txt' --script2 '$RUN_DIR/script-2.txt' --script2-after 'httpd: listening on port 8080' --script-expect 'httpd-ok' --timeout 60

vgate_assert 01 serial-contains 'net ip: ip=10.0.0.1'
vgate_assert 01 serial-contains 'httpd: starting'
vgate_assert 01 serial-contains 'httpd: listening on port 8080'
vgate_assert 01 serial-contains 'echo httpd-launched'
vgate_assert 01 serial-contains 'GOHTTPD.ELF'
vgate_assert 01 serial-contains 'echo httpd-ok'

# ---- 02: two sequential clients, then kill mid-listen --------------------
vgate_run 02 -- --net '$RUN_DIR/cap2.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect '10.0.0.1:8080:$RUN_DIR/req-index.txt' \
    --net-tcp-connect '10.0.0.1:8080:$RUN_DIR/req-file.txt' \
    --net-tcp-connect-after 'httpd: listening on port 8080' \
    --script '$RUN_DIR/script-1.txt' \
    --script2 '$RUN_DIR/script-3.txt' --script2-after 'httpd: closed' --script2-delay 4 \
    --script-expect 'httpd-killed' --timeout 90

vgate_assert 02 serial-contains 'httpd: listening on port 8080'
vgate_assert 02 serial-contains 'kill: GOHTTPD.ELF armed'
vgate_assert 02 serial-contains 'httpd: request /'
vgate_assert 02 serial-contains 'httpd: request /HTTPD.TXT'
vgate_assert 02 output-contains 'HTTP/1.1 200 OK'
vgate_assert 02 output-contains 'VIRELAI-HTTPD-FIXTURE-01'
vgate_assert 02 output-contains 'Content-Type: text/plain; charset=utf-8'
vgate_assert 02 output-contains 'Connection: close'
vgate_assert 02 serial-absent 'httpd: error'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 python-archive tools/gate/spec-support/live-httpd.pyar assert-02-python-01

# ---- 03: keep-alive -- three requests on ONE connection -------------------
vgate_run 03 -- --net '$RUN_DIR/cap3.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect '10.0.0.1:8080:$RUN_DIR/req-keepalive.txt' \
    --net-tcp-connect-after 'httpd: listening on port 8080' \
    --net-tcp-connect-close-after 'Connection: close' \
    --script '$RUN_DIR/script-1.txt' \
    --script2 '$RUN_DIR/script-3.txt' --script2-after 'httpd: closed' --script2-delay 2 \
    --script-expect 'httpd-killed' --timeout 90

vgate_assert 03 serial-contains 'kill: GOHTTPD.ELF armed'
vgate_assert 03 serial-contains 'httpd: request /'
vgate_assert 03 serial-contains 'httpd: request /NOPE.TXT'
vgate_assert 03 serial-contains 'httpd: request /healthz'
vgate_assert 03 output-contains 'HTTP/1.1 200 OK'
vgate_assert 03 output-contains 'HTTP/1.1 404 Not Found'
vgate_assert 03 output-contains 'Connection: keep-alive'
vgate_assert 03 output-contains 'Connection: close'
vgate_assert 03 serial-absent 'httpd: error'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 python-archive tools/gate/spec-support/live-httpd.pyar assert-03-python-01

# ---- 04: refusal surface -- traversal 404, POST 405, garbage 400 ----------
vgate_run 04 -- --net '$RUN_DIR/cap4.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect '10.0.0.1:8080:$RUN_DIR/req-errors.txt' \
    --net-tcp-connect '10.0.0.1:8080:$RUN_DIR/req-garbage.txt' \
    --net-tcp-connect-after 'httpd: listening on port 8080' \
    --net-tcp-connect-close-after 'Connection: close' \
    --script '$RUN_DIR/script-1.txt' \
    --script2 '$RUN_DIR/script-3.txt' --script2-after 'httpd: closed' --script2-delay 4 \
    --script-expect 'httpd-killed' --timeout 90

vgate_assert 04 serial-contains 'kill: GOHTTPD.ELF armed'
vgate_assert 04 serial-contains 'httpd: request /../SECRETS.TXT'
vgate_assert 04 output-contains 'HTTP/1.1 404 Not Found'
vgate_assert 04 output-contains 'HTTP/1.1 405 Method Not Allowed'
vgate_assert 04 output-contains 'HTTP/1.1 400 Bad Request'
vgate_assert 04 serial-absent 'httpd: error'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 python-archive tools/gate/spec-support/live-httpd.pyar assert-04-python-01

# ---- 05: HTTPS -- GOHTTPD --tls on 8443, host TLS 1.3 client (M135a) ------
vgate_run 05 -- --net '$RUN_DIR/cap5.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect '10.0.0.1:8443' \
    --net-tcp-connect-stream '$RUN_DIR/tlscli.py' \
    --net-tcp-connect-stream-arg '$RUN_DIR/TLS.CRT' \
    --net-tcp-connect-after 'httpd: listening on port 8443' \
    --script '$RUN_DIR/script-tls.txt' \
    --script2 '$RUN_DIR/script-tls-kill.txt' --script2-after 'httpd: closed' --script2-delay 3 \
    --script-expect 'tls-killed' --timeout 90

vgate_assert 05 serial-contains 'httpd: listening on port 8443'
vgate_assert 05 serial-contains 'httpd: accepted'
vgate_assert 05 serial-contains 'httpd: request /'
vgate_assert 05 serial-contains 'httpd: served'
vgate_assert 05 serial-absent 'httpd: tls alert'
vgate_assert 05 serial-absent 'httpd: tls error'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 python-archive tools/gate/spec-support/live-httpd.pyar assert-05-python-01

# ---- 06: TLS 1.2-only client -> protocol_version alert --------------------
vgate_run 06 -- --net '$RUN_DIR/cap6.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect '10.0.0.1:8443' \
    --net-tcp-connect-stream '$RUN_DIR/tlscli.py' \
    --net-tcp-connect-stream-arg '$RUN_DIR/TLS.CRT' \
    --net-tcp-connect-stream-arg 'tls12' \
    --net-tcp-connect-after 'httpd: listening on port 8443' \
    --script '$RUN_DIR/script-tls.txt' \
    --script2 '$RUN_DIR/script-tls-kill.txt' --script2-after 'httpd: closed' --script2-delay 3 \
    --script-expect 'tls-killed' --timeout 90

vgate_assert 06 serial-contains 'httpd: listening on port 8443'
vgate_assert 06 serial-contains 'httpd: accepted'
vgate_assert 06 serial-contains 'httpd: tls alert protocol_version'
vgate_assert 06 serial-contains 'httpd: closed'
vgate_assert 06 serial-absent 'httpd: served'
vgate_assert 06 serial-absent '[EXC] parking:'

vgate_assert 06 python-archive tools/gate/spec-support/live-httpd.pyar assert-06-python-01

# ---- 07: M201c -- init owns the server lifecycle on an opt-in boot -------
# The enabled httpd row makes init start GOHTTPD.ELF in plan order (httpd
# sorts before seat). The kernel's SocketListen refuses ENXIO until the
# guest carries an IP (syscall.zig op 0), so the pre-`net ip` start fails
# by name -- 'httpd: listen failed' / 'svc: exit status=1' -- and the
# manifest's on-failure policy retries in backoff until the scripted IP
# lands. That churn IS the lifecycle evidence: the manifest, not a manual
# exec, owns every start, backoff and receipt. (An external `kill NAME`
# would only ever reach the exited first incarnation -- live-supervise
# documents the lowest-id name rule -- so the natural ENXIO failure is
# what exercises the restart policy.)
vgate_file script-7.txt <<'EOF'
net ip 10.0.0.1
procs
echo init-seated-observed
EOF

vgate_run 07 -- --screen '$RUN_DIR/screen-init' --net '$RUN_DIR/cap7.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect '10.0.0.1:8080:$RUN_DIR/req-index.txt' \
    --net-tcp-connect-after 'httpd: listening on port 8080' \
    --net-tcp-connect-close-after 'Connection: close' \
    --script '$RUN_DIR/script-7.txt' --script-after 'init: seated' \
    --script-expect 'httpd: served' --script-expect-tail 4 --timeout 150

vgate_assert 07 serial-contains 'init: autostart INIT.ELF (settings init=on)'
vgate_assert 07 serial-contains 'init: manifest ok n=2'
vgate_assert 07 serial-contains 'init: start name=httpd order=1'
vgate_assert 07 serial-contains 'init: start name=seat order=2'
vgate_assert 07 serial-contains 'init: seated'
vgate_assert 07 serial-contains 'httpd: starting'
vgate_assert 07 serial-contains 'httpd: listen failed'
vgate_assert 07 serial-contains 'svc: backoff name=httpd k=1'
vgate_assert 07 serial-contains 'httpd: listening on port 8080'
vgate_assert 07 serial-contains 'init: ready name=httpd'
vgate_assert 07 serial-contains 'httpd: accepted'
vgate_assert 07 serial-contains 'httpd: request /'
vgate_assert 07 serial-contains 'httpd: served'
vgate_assert 07 output-contains 'HTTP/1.1 200 OK'
vgate_assert 07 output-contains 'VirelaiOS'
vgate_assert 07 serial-absent 'init: refuse'
vgate_assert 07 serial-absent 'init: fallback'
vgate_assert 07 serial-absent 'svc: failed name=httpd'
vgate_assert 07 serial-absent '[EXC] parking:'
vgate_assert 07 share-contains CRASH/GOHTTPD.TXT 'status=1'
vgate_assert 07 python-archive tools/gate/spec-support/live-httpd.pyar assert-07-python-01
vgate_assert 07 python-archive tools/gate/spec-support/live-httpd.pyar assert-07-python-02
# ---- 08: opt-out is honest -- the shipped manifest boots without it ------
vgate_file script-8.txt <<'EOF'
procs
echo optout-observed
EOF

vgate_run 08 -- --screen '$RUN_DIR/screen-optout' \
    --script '$RUN_DIR/script-8.txt' --script-after 'init: seated' \
    --script-expect 'optout-observed' --script-expect-tail 2 --timeout 90

vgate_assert 08 serial-contains 'init: manifest ok n=1'
vgate_assert 08 serial-contains 'init: start name=seat order=1'
vgate_assert 08 serial-contains 'init: seated'
vgate_assert 08 serial-absent 'svc: start name=httpd'
vgate_assert 08 serial-absent 'httpd: starting'
vgate_assert 08 serial-absent 'httpd: listening'
vgate_assert 08 serial-absent 'init: refuse'
vgate_assert 08 serial-absent '[EXC] parking:'
vgate_assert 08 python-archive tools/gate/spec-support/live-httpd.pyar assert-08-python-01

# ---- M209a (#3825): the opt-in /admin/ section -------------------------
# Legs 09-11 cover the card's auth lattice end to end. Leg 09 boots with
# NO SECRETS.TXT on the share (leg 08's tail cleanup enforces it, which
# also keeps the shape under vgate_repeat), so StoreGet finds no
# httpd-admin row and even correct credentials answer 404 — locked by
# default means the section does not exist. That run's tail assert then
# stages the uid_user row legs 10/11 authenticate against; the token is
# asserted serial-absent everywhere — creds never reach a marker or the
# log (only request targets are logged, never headers).

vgate_file script-admin-tls.txt <<'EOF'
net ip 10.0.0.1
exec GOHTTPD.ELF --tls /host/TLS.CRT /host/TLS.SEED --admin 8443
echo admin-tls-launched
EOF

vgate_file script-admin-plain.txt <<'EOF'
net ip 10.0.0.1
exec GOHTTPD.ELF --admin
echo admin-plain-launched
EOF

# Leg 11's payload: correct credentials on a PLAINTEXT request — the 403
# named refusal fires before the credential is ever looked at.
vgate_file req-admin-plain.txt <<'EOF'
GET /admin/procs HTTP/1.1
Authorization: Basic YWRtaW46bTIwOWEtZ2F0ZS10b2tlbg==
Connection: close

EOF

# Legs 09/10's client: TLS 1.3 over the runner's byte relay (tlscli.py's
# shape), then the /admin/ suite on ONE keep-alive connection.
# argv: CERT_DER GOOD_B64 BAD_B64 [mode] — the *_B64 args are base64'd
# Basic user:pass pairs; "norow" runs only the procs request (leg 09),
# "screen" runs the M209b authed+unauthed /admin/screen.png pair
# (legs 12/13). stderr carries "ADMINCLI <tag> <status>" plus
# ADMINCLI-BODY blocks; a PNG body is elided to its IHDR shape.
vgate_file admincli.py <<'EOF'
#!/usr/bin/env python3
import os, ssl, sys

cert_path, good, bad = sys.argv[1], sys.argv[2], sys.argv[3]
mode = sys.argv[4] if len(sys.argv) > 4 else "full"

ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE
ctx.minimum_version = ssl.TLSVersion.TLSv1_3
ctx.maximum_version = ssl.TLSVersion.TLSv1_3

inbio = ssl.MemoryBIO()
outbio = ssl.MemoryBIO()
so = ctx.wrap_bio(inbio, outbio, server_side=False)

def flush():
    while True:
        b = outbio.read()
        if not b:
            return
        os.write(1, b)

ok = False
while True:
    try:
        so.do_handshake()
        ok = True
        break
    except ssl.SSLWantReadError:
        flush()
        block = os.read(0, 65536)
        if not block:
            break
        inbio.write(block)
    except ssl.SSLWantWriteError:
        flush()
    except ssl.SSLError as e:
        sys.stderr.write("ADMINCLI: handshake ssl error %r\n" % (e,))
        break
    flush()

if not ok:
    sys.exit(2)

def pump_read():
    # Feed stdin ciphertext until the TLS layer takes it or the relay ends.
    block = os.read(0, 65536)
    if not block:
        return False
    inbio.write(block)
    return True

def send_all(data):
    # A post-handshake write can want a read (KeyUpdate and friends): feed
    # stdin on WantRead, flush pending records on WantWrite, else send.
    while data:
        try:
            so.write(data)
            data = b""
        except ssl.SSLWantWriteError:
            flush()
        except ssl.SSLWantReadError:
            if not pump_read():
                raise
    flush()

def complete(buf):
    head, sep, body = buf.partition(b"\r\n\r\n")
    if not sep:
        return False
    for line in head.split(b"\r\n")[1:]:
        if line.lower().startswith(b"content-length:"):
            want = int(line.split(b":", 1)[1].strip())
            return len(body) >= want
    return True  # every response here carries Content-Length

def http_get(path, cred, last):
    req = "GET %s HTTP/1.1\r\n" % path
    if cred:
        req += "Authorization: Basic %s\r\n" % cred
    req += "Connection: %s\r\n\r\n" % ("close" if last else "keep-alive")
    send_all(req.encode())
    buf = b""
    while not complete(buf):
        try:
            d = so.read(4096)
            if not d:
                break
            buf += d
        except ssl.SSLWantReadError:
            # Read stdin ONLY when the TLS layer wants ciphertext —
            # blocking on stdin with a complete buffered response was the
            # run-10 deadlock.
            if not pump_read():
                break
        except ssl.SSLWantWriteError:
            flush()
        except ssl.SSLError as e:
            sys.stderr.write("ADMINCLI: read err %r\n" % (e,))
            break
    return buf

# M209b "screen" mode: the authed PNG GET and the unauthed refusal ride
# one connection on both the armed boot (leg 12) and the unarmed one
# (leg 13).
if mode == "screen":
    seq = [("screen", "/admin/screen.png", good),
           ("screenbad", "/admin/screen.png", "")]
else:
    seq = [("procs", "/admin/procs", good)]
    if mode != "norow":
        seq += [
            ("grants", "/admin/grants", good),
            ("badcred", "/admin/procs", bad),
            # The card's first check, observed: SECRETS.TXT is armed on the
            # share this boot and the share fallback still cannot serve it
            # (secret-class by construction, ADR 0024 D8 -> FileOpen EACCES).
            ("secrets", "/SECRETS.TXT", good),
            ("noadmin", "/admin/nope", good),
            ("index", "/admin/", good),
        ]
for i, (tag, path, cred) in enumerate(seq):
    try:
        r = http_get(path, cred, i == len(seq) - 1)
    except Exception as e:
        sys.stderr.write("ADMINCLI %s client error %r\n" % (tag, e))
        r = b""
    status = r.split(b"\r\n", 1)[0].decode(errors="replace") if r else "NO-RESPONSE"
    extra = ""
    head, sep, pbody = r.partition(b"\r\n\r\n")
    if sep and pbody[:8] == b"\x89PNG\r\n\x1a\n" and len(pbody) >= 24:
        # A binary body stays off the log: the evidence is the status, the
        # headers (Content-Type: image/png) and the decoded IHDR shape.
        extra = " ihdr=%dx%d png_bytes=%d" % (
            int.from_bytes(pbody[16:20], "big"),
            int.from_bytes(pbody[20:24], "big"), len(pbody))
        r = head + sep + b"<png body elided>"
    sys.stderr.write("ADMINCLI %s %s%s\n" % (tag, status, extra))
    sys.stderr.write("ADMINCLI-BODY %s\n%s\nADMINCLI-END %s\n"
                     % (tag, r.decode(errors="replace"), tag))
sys.exit(0)
EOF

# Leg 09's no-row boot precondition, owned by the run before it so the
# order is honest under vgate_repeat too.
vgate_assert 08 python-archive tools/gate/spec-support/live-httpd.pyar assert-08-python-02

# ---- 09: --admin over TLS, no httpd-admin row -> the section is 404 ----
vgate_run 09 -- --net '$RUN_DIR/cap9.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect '10.0.0.1:8443' \
    --net-tcp-connect-stream '$RUN_DIR/admincli.py' \
    --net-tcp-connect-stream-arg '$RUN_DIR/TLS.CRT' \
    --net-tcp-connect-stream-arg 'YWRtaW46bTIwOWEtZ2F0ZS10b2tlbg==' \
    --net-tcp-connect-stream-arg 'YWRtaW46d3JvbmctdG9rZW4=' \
    --net-tcp-connect-stream-arg 'norow' \
    --net-tcp-connect-after 'httpd: listening on port 8443' \
    --script '$RUN_DIR/script-admin-tls.txt' \
    --script2 '$RUN_DIR/script-tls-kill.txt' --script2-after 'httpd: closed' --script2-delay 3 \
    --script-expect 'tls-killed' --timeout 90

vgate_assert 09 serial-contains 'httpd: listening on port 8443'
vgate_assert 09 serial-contains 'httpd: request /admin/procs'
vgate_assert 09 output-contains 'ADMINCLI procs HTTP/1.1 404'
vgate_assert 09 serial-absent 'm209a-gate-token'
vgate_assert 09 serial-absent 'YWRtaW46bTIwOWEtZ2F0ZS10b2tlbg=='
vgate_assert 09 serial-absent 'httpd: tls alert'
vgate_assert 09 serial-absent '[EXC] parking:'
vgate_assert 09 python-archive tools/gate/spec-support/live-httpd.pyar assert-09-python-01

# ---- 10: --admin over TLS with the row -> the whole suite --------------
vgate_run 10 -- --net '$RUN_DIR/cap10.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect '10.0.0.1:8443' \
    --net-tcp-connect-stream '$RUN_DIR/admincli.py' \
    --net-tcp-connect-stream-arg '$RUN_DIR/TLS.CRT' \
    --net-tcp-connect-stream-arg 'YWRtaW46bTIwOWEtZ2F0ZS10b2tlbg==' \
    --net-tcp-connect-stream-arg 'YWRtaW46d3JvbmctdG9rZW4=' \
    --net-tcp-connect-after 'httpd: listening on port 8443' \
    --script '$RUN_DIR/script-admin-tls.txt' \
    --script2 '$RUN_DIR/script-tls-kill.txt' --script2-after 'httpd: closed' --script2-delay 3 \
    --script-expect 'tls-killed' --timeout 90

vgate_assert 10 serial-contains 'httpd: listening on port 8443'
vgate_assert 10 serial-contains 'httpd: request /admin/procs'
vgate_assert 10 serial-contains 'httpd: request /admin/grants'
vgate_assert 10 serial-contains 'httpd: request /SECRETS.TXT'
vgate_assert 10 output-contains 'ADMINCLI procs HTTP/1.1 200'
vgate_assert 10 output-contains 'ADMINCLI grants HTTP/1.1 200'
vgate_assert 10 output-contains 'ADMINCLI badcred HTTP/1.1 401'
vgate_assert 10 output-contains 'ADMINCLI secrets HTTP/1.1 404'
vgate_assert 10 output-contains 'ADMINCLI noadmin HTTP/1.1 404'
vgate_assert 10 output-contains 'ADMINCLI index HTTP/1.1 200'
vgate_assert 10 output-contains 'WWW-Authenticate: Basic'
# The first-check pin: the armed share carries SECRETS.TXT this boot AND
# the fallback still answered 404 for it — it can never be served.
vgate_assert 10 share-contains SECRETS.TXT 'httpd-admin'
vgate_assert 10 serial-absent 'm209a-gate-token'
vgate_assert 10 serial-absent 'YWRtaW46bTIwOWEtZ2F0ZS10b2tlbg=='
vgate_assert 10 serial-absent 'httpd: tls alert'
vgate_assert 10 serial-absent 'httpd: tls error'
vgate_assert 10 serial-absent '[EXC] parking:'
vgate_assert 10 python-archive tools/gate/spec-support/live-httpd.pyar assert-10-python-01

# ---- 11: --admin over plaintext -> 403 'admin requires tls' ------------
vgate_run 11 -- --net '$RUN_DIR/cap11.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect '10.0.0.1:8080:$RUN_DIR/req-admin-plain.txt' \
    --net-tcp-connect-after 'httpd: listening on port 8080' \
    --net-tcp-connect-close-after 'Connection: close' \
    --script '$RUN_DIR/script-admin-plain.txt' \
    --script2 '$RUN_DIR/script-3.txt' --script2-after 'httpd: closed' --script2-delay 3 \
    --script-expect 'httpd-killed' --timeout 90

vgate_assert 11 serial-contains 'httpd: listening on port 8080'
vgate_assert 11 serial-contains 'httpd: request /admin/procs'
vgate_assert 11 output-contains 'HTTP/1.1 403'
vgate_assert 11 output-contains 'admin requires tls'
vgate_assert 11 serial-absent 'm209a-gate-token'
vgate_assert 11 serial-absent 'YWRtaW46bTIwOWEtZ2F0ZS10b2tlbg=='
vgate_assert 11 serial-absent '[EXC] parking:'
vgate_assert 11 python-archive tools/gate/spec-support/live-httpd.pyar assert-11-python-01

# ---- M209b (#3826): /admin/screen.png ------------------------------------
# Leg 12 boots with --screen, which attaches the virtio-gpu device, so the
# kernel arms the scanout (virtio_gpu.gpu_ready set at transport init) and
# slot 88 serves real pixels. Leg 13 boots with no graphics device at all:
# gpu_ready stays false and the same authenticated GET reads back ENXIO,
# which the handler names in a 503.

# ---- 12: armed framebuffer -> authed PNG, unauthed 401 -------------------
vgate_run 12 -- --screen '$RUN_DIR/screen-png' --net '$RUN_DIR/cap12.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect '10.0.0.1:8443' \
    --net-tcp-connect-stream '$RUN_DIR/admincli.py' \
    --net-tcp-connect-stream-arg '$RUN_DIR/TLS.CRT' \
    --net-tcp-connect-stream-arg 'YWRtaW46bTIwOWEtZ2F0ZS10b2tlbg==' \
    --net-tcp-connect-stream-arg 'YWRtaW46d3JvbmctdG9rZW4=' \
    --net-tcp-connect-stream-arg 'screen' \
    --net-tcp-connect-after 'httpd: listening on port 8443' \
    --script '$RUN_DIR/script-admin-tls.txt' \
    --script2 '$RUN_DIR/script-tls-kill.txt' --script2-after 'httpd: closed' --script2-delay 3 \
    --script-expect 'tls-killed' --timeout 90

vgate_assert 12 serial-contains 'httpd: listening on port 8443'
vgate_assert 12 output-contains 'ADMINCLI screen HTTP/1.1 200'
vgate_assert 12 output-contains 'ihdr=1280x720'
vgate_assert 12 output-contains 'Content-Type: image/png'
vgate_assert 12 output-contains 'ADMINCLI screenbad HTTP/1.1 401'
vgate_assert 12 serial-absent 'm209a-gate-token'
vgate_assert 12 serial-absent 'YWRtaW46bTIwOWEtZ2F0ZS10b2tlbg=='
vgate_assert 12 serial-absent 'httpd: tls alert'
vgate_assert 12 serial-absent 'httpd: tls error'
vgate_assert 12 serial-absent '[EXC] parking:'
vgate_assert 12 python-archive tools/gate/spec-support/live-httpd.pyar assert-12-python-01

# ---- 13: no graphics device -> 503 'screen unavailable (ENXIO)' ----------
vgate_run 13 -- --net '$RUN_DIR/cap13.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect '10.0.0.1:8443' \
    --net-tcp-connect-stream '$RUN_DIR/admincli.py' \
    --net-tcp-connect-stream-arg '$RUN_DIR/TLS.CRT' \
    --net-tcp-connect-stream-arg 'YWRtaW46bTIwOWEtZ2F0ZS10b2tlbg==' \
    --net-tcp-connect-stream-arg 'YWRtaW46d3JvbmctdG9rZW4=' \
    --net-tcp-connect-stream-arg 'screen' \
    --net-tcp-connect-after 'httpd: listening on port 8443' \
    --script '$RUN_DIR/script-admin-tls.txt' \
    --script2 '$RUN_DIR/script-tls-kill.txt' --script2-after 'httpd: closed' --script2-delay 3 \
    --script-expect 'tls-killed' --timeout 90

vgate_assert 13 serial-contains 'httpd: listening on port 8443'
vgate_assert 13 output-contains 'ADMINCLI screen HTTP/1.1 503'
vgate_assert 13 output-contains 'screen unavailable (ENXIO)'
vgate_assert 13 serial-absent 'm209a-gate-token'
vgate_assert 13 serial-absent 'httpd: tls alert'
vgate_assert 13 serial-absent 'httpd: tls error'
vgate_assert 13 serial-absent '[EXC] parking:'

# ---- M225c (#4111): service matrix -----------------------------------------
# exec-order: intentional -- console `exec` lines launch concurrent services
# and clients; serial markers and wire receipts order every leg.

vgate_file matrixtls.py <<'EOF'
#!/usr/bin/env python3
import os, ssl, sys, time
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
ctx.minimum_version = ssl.TLSVersion.TLSv1_3; ctx.maximum_version = ssl.TLSVersion.TLSv1_3
inb = ssl.MemoryBIO(); outb = ssl.MemoryBIO(); so = ctx.wrap_bio(inb, outb, server_side=False)
def flush():
    while True:
        b = outb.read()
        if not b: return
        os.write(1, b)
while True:
    try:
        so.do_handshake(); break
    except ssl.SSLWantReadError:
        flush(); d = os.read(0, 65536)
        if not d: sys.exit(2)
        inb.write(d)
    except ssl.SSLWantWriteError: flush()
    flush()
if so.getpeercert(binary_form=True) != open(sys.argv[1], "rb").read():
    sys.stderr.write("MATRIXTLS: peer cert mismatch\n"); sys.exit(3)
so.write(b"GET / HTTP/1.1\r\nConnection: keep-alive\r\n\r\n"); flush()
buf = b""
def done(b):
    h, sep, body = b.partition(b"\r\n\r\n")
    if not sep: return False
    for line in h.split(b"\r\n")[1:]:
        if line.lower().startswith(b"content-length:"):
            return len(body) >= int(line.split(b":", 1)[1].strip())
    return True
while not done(buf):
    try:
        d = so.read(4096)
        if d: buf += d; continue
        break
    except ssl.SSLWantReadError: pass
    d = os.read(0, 65536)
    if not d: break
    inb.write(d)
status = buf.split(b"\r\n", 1)[0].decode(errors="replace") if buf else "NO-RESPONSE"
if not status.startswith("HTTP/1.1 200") or b"VirelaiOS" not in buf:
    sys.stderr.write("MATRIXTLS: bad response %r\n" % (buf[:160],)); sys.exit(4)
sys.stderr.write("MATRIXTLS: response %s cert=pin hold=240\n" % status); sys.stderr.flush()
time.sleep(240)
EOF

vgate_file matrix-flintd.py <<'EOF'
#!/usr/bin/env python3
import json, socket, sys, threading, time
raw = open(sys.argv[1], encoding="utf-8").read().strip(); port = int(sys.argv[2]); hold = int(sys.argv[3])
ch = json.loads(raw); sid = ch["stream"]; head = ch["id"]
rec = {"id": sid, "name": "main", "head": head, "created": ch["ts"], "forked_from": None}
def enc(x): return (json.dumps(x, separators=(",", ":")) + "\n").encode()
def answer(o):
    seq = o.get("seq", 0); op = o.get("op")
    if op == "hello": return enc({"seq": seq, "ok": True, "proto": "FLINT-SYNC/1", "server": "flintd", "spec_rev": 4})
    if op == "list": return enc({"seq": seq, "ok": True, "streams": [rec]})
    if op == "heads": return enc({"seq": seq, "ok": True, "heads": {sid: head}})
    if op == "open":
        if o.get("stream") not in ("main", sid): return enc({"seq": seq, "ok": False, "refuse": "stream_missing"})
        return enc({"seq": seq, "ok": True, "record": rec})
    if op == "read":
        if o.get("stream") != sid: return enc({"seq": seq, "ok": False, "refuse": "stream_missing"})
        time.sleep(4)
        return enc({"seq": seq, "ok": True, "record": rec, "head": head, "changes": [raw], "more": False})
    return enc({"seq": seq, "ok": False, "refuse": "usage"})
def sess(c):
    with c:
        f = c.makefile("rb")
        while True:
            got = f.readline(65536)
            if not got: return
            try: c.sendall(answer(json.loads(got)))
            except (ValueError, OSError): return
def serve(port, hold_mode):
    ls = socket.socket(); ls.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    ls.bind(("127.0.0.1", port)); ls.listen(16)
    print("matrix-flintd: listening %d" % port, flush=True)
    while True:
        c, _ = ls.accept()
        if hold_mode: threading.Thread(target=lambda x: time.sleep(240) or x.close(), args=(c,), daemon=True).start()
        else: threading.Thread(target=sess, args=(c,), daemon=True).start()
threading.Thread(target=serve, args=(hold, True), daemon=True).start()
serve(port, False)
EOF

vgate_file flint-hello.txt <<'EOF'
{"op":"hello","seq":1,"proto":"FLINT-SYNC/1"}
EOF

# Incomplete on purpose: the filler listener holds these children open.
vgate_file http-hold.txt <<'EOF'
GET / HTTP/1.1
EOF

vgate_file script-14-boot.txt <<'EOF'
exec GOSSHD.ELF
exec GOHTTPD.ELF 8081
EOF
vgate_file matrix-start.txt <<'EOF'
exec GOSH.ELF -c "source /host/MATRIXCTL.SH"
EOF
vgate_file matrix-fill.txt <<'EOF'
exec GOSH.ELF -c "source /host/MATRIXFILL.SH"
EOF
vgate_file matrix-sat.txt <<'EOF'
exec GOSH.ELF -c "source /host/MATRIXSAT.SH"
EOF


vgate_setup_python_archive tools/gate/spec-support/live-httpd.pyar setup-02

# Stage the matrix boot after leg 13. `.virelairc` sets the static IP before
# the shell's first idle autostarts INIT, so neither service burns an exited
# pre-IP incarnation and `kill 2` unambiguously hits the live first flintd row.
vgate_assert 13 python-archive tools/gate/spec-support/live-httpd.pyar assert-13-python-01

# 14: the first marker starts one held HTTPS session, two SSH sessions, two
# held FLINTD sessions, the guest clone and the outbound fetch. The second
# marker adds one idle HTTPS child and one plaintext filler after the clone;
# the blackhole outbound fetch then allocates the eighth connection. The
# third marker sends a ninth to the plaintext listener (one existing child,
# so the table bound rather than the listener bound is what refuses it).
# The fourth marker is the post-restart FLINTD probe.
vgate_run 14 -- --screen '$RUN_DIR/screen-matrix' \
    --net '$RUN_DIR/cap14.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:24557:relay --net-tcp-respond-relay 127.0.0.1:24557 \
    --net-tcp-respond 10.0.0.2:24558:relay --net-tcp-respond-relay 127.0.0.1:24558 \
    --net-tcp-respond 10.0.0.2:24559:relay --net-tcp-respond-relay 127.0.0.1:24559 \
    --net-tcp-connect '10.0.0.1:8443' \
    --net-tcp-connect-stream '$RUN_DIR/matrixtls.py' \
    --net-tcp-connect-stream-arg '$RUN_DIR/TLS.CRT' \
    --net-tcp-connect '10.0.0.1:2222:ssh' \
    --net-tcp-connect '10.0.0.1:2222:ssh' \
    --net-tcp-connect '10.0.0.1:4748:$RUN_DIR/flint-hello.txt' \
    --net-tcp-connect '10.0.0.1:4748:$RUN_DIR/flint-hello.txt' \
    --net-tcp-connect '10.0.0.1:8443' \
    --net-tcp-connect-after-skip 1 \
    --net-tcp-connect '10.0.0.1:8081:$RUN_DIR/http-hold.txt' \
    --net-tcp-connect-after-skip 1 \
    --net-tcp-connect '10.0.0.1:8081:$RUN_DIR/http-hold.txt' \
    --net-tcp-connect-after-skip 2 \
    --net-tcp-connect '10.0.0.1:4748:$RUN_DIR/flint-hello.txt' \
    --net-tcp-connect-after-skip 3 \
    --net-tcp-connect-after 'matrix-overlap-begin' \
    --net-tcp-connect-close-after 'matrix-never-close' \
    --net-tcp-connect-ssh-exec 'source /host/MATRIXSSH.SH' \
    --script '$RUN_DIR/script-14-boot.txt' --script-after 'init: seated' \
    --script2 '$RUN_DIR/matrix-start.txt' --script2-after 'httpd: listening on port 8081' \
    --script3 '$RUN_DIR/matrix-fill.txt' --script3-after 'flint: clone ok stream=main changes=1' \
    --script4 '$RUN_DIR/matrix-sat.txt' --script4-after 'gofetch: dial 10.0.0.2 24559' \
    --script-expect 'matrix-done' --script-expect-tail 4 --timeout 90


vgate_assert 14 serial-contains 'init: manifest ok n=3'
vgate_assert 14 serial-contains 'init: start name=flintd order=1'
vgate_assert 14 serial-contains 'init: start name=httpd order=2'
vgate_assert 14 serial-contains 'httpd: listening on port 8443'
vgate_assert 14 serial-contains 'flintd: listening port=4748'
vgate_assert 14 serial-contains 'sshd: listen 2222'
vgate_assert 14 serial-contains 'sshd: auth-ok user=alice key=ssh-ed25519'
vgate_assert 14 serial-count 'sshd: gosh rc=0' 2
vgate_assert 14 serial-contains 'flintd: accepted'
vgate_assert 14 serial-contains 'flint: remote spec_rev=4'
vgate_assert 14 serial-contains 'flint: stream main id=0199de2d-dc00-7000-8000-00000000a010'
vgate_assert 14 serial-contains 'flint: clone ok stream=main changes=1'
vgate_assert 14 serial-contains 'gofetch: handshake ok'
vgate_assert 14 serial-contains 'matrix-outbound-https-ok'
vgate_assert 14 serial-contains 'gofetch: body complete'
vgate_assert 14 serial-contains 'net: sock-diag'
vgate_assert 14 serial-contains 'svc: backoff name=flintd k=1'
vgate_assert 14 serial-absent 'init: refuse'
vgate_assert 14 serial-absent 'svc: failed name=httpd'
vgate_assert 14 serial-absent 'svc: failed name=flintd'
vgate_assert 14 serial-absent '[EXC] parking:'
vgate_assert 14 output-contains 'MATRIXTLS: response HTTP/1.1 200'
vgate_assert 14 output-contains 'SSH-CLI: exit-status=0'
vgate_assert 14 output-contains 'NET-TCP-CONNECT: the guest refused the connection (RST)'
vgate_assert 14 share-contains INIT/SERVICES.JSON '"name":"flintd"'
vgate_assert 14 python-archive tools/gate/spec-support/live-httpd.pyar assert-14-python-01
vgate_assert 14 python-archive tools/gate/spec-support/live-httpd.pyar assert-14-python-02
