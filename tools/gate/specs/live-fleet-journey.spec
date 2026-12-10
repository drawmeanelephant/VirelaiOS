# live-fleet-journey.spec — opt-in fleet acceptance: session-provisioned share, supervised GOHTTPD on LAN, browsed fetch, goodbye withdrawal, NAT refusals.
# Dedicated spec because the armed share persists across legs/repeats; an enabled INIT manifest elsewhere would autostart into unrelated legs.
# Provisioning must use tools/session.sh --provision-only itself; registry rows are checked against that real session shape.
# Bridged leg intentionally has no address before `net ip`: pre-listen `advertise needs bridged` failures/retries are required only before first listen.
# NAT leg is negative control: supervised retries refuse before binding; discovery refuses before opening a socket.
# Fetch uses observed literal-IP bound until query-answering responder exists; name resolution is not proven.
# HOST PREREQUISITES: setup hook builds/hash-caches guest artifacts; dns-sd is macOS-provided.
# exec-order: assert-proven — j1 ends on service goodbye output; j2 reaches echo only after supervisor-owned refusals.

vgate_name live-fleet-journey "fleet acceptance journey (#3460): session-staged share + init-supervised GOHTTPD --advertise + host browsed fetch + goodbye on vmnet; NAT named refusals"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 3 BOOTS
vgate_note "K=3 consecutive green spec runs is the acceptance record (BOOTS overrides the default 3)"
vgate_note "j1 --net-vmnet 192.168.80.0/24: stage -> supervised-run -> browsed fetch -> goodbye; registry session-table vs share proven in setup"
vgate_note "j2 --net-nat: supervised 'advertise needs bridged' + svc receipts, 'discover needs bridged', no socket opens"

vgate_file j1_fetch.py <<'EOF'
import http.client, os, re, socket, subprocess, sys, time

rd = sys.argv[1]
dnssd = os.path.join(rd, "dnssd.log")
out = os.path.join(rd, "j1-fetch.out")
NAME = "v201ej1"
HOST = NAME + ".local"
CANARY = "VIRELAI-FLEET-JOURNEY-J1-01"
GUEST_IP = "192.168.80.5"
t0 = time.time()


def note(msg):
    print("j1_fetch +%ds: %s" % (int(time.time() - t0), msg), flush=True)


def adds():
    try:
        n = 0
        for l in open(dnssd, errors="replace"):
            p = l.split()
            if p and p[-1] == NAME and "Add" in l:
                n += 1
        return n
    except OSError:
        return 0


def get(host):
    # Connection: close + an explicit close -- the server is sequential,
    # so a held keep-alive stalls the idle-expiry unwind past the run's
    # end.
    try:
        conn = http.client.HTTPConnection(host, 8080, timeout=5)
        conn.request("GET", "/J1LAN.TXT", headers={"Connection": "close"})
        r = conn.getresponse()
        body = r.read().decode("utf-8", "replace")
        conn.close()
        return body
    except Exception:
        return None


def q_a(name):
    try:
        r = subprocess.run(["dns-sd", "-Q", name, "A"],
                           capture_output=True, text=True, timeout=10)
        m = re.search(r"(\d+\.\d+\.\d+\.\d+)\s*$", r.stdout, re.M)
        return m.group(1) if m else None
    except Exception:
        return None


def canary(body):
    return body is not None and CANARY in body


handled = 0
while True:
    if adds() <= handled:
        time.sleep(0.5)
        continue
    deadline = time.time() + 10
    via, body = None, None
    while time.time() < deadline:
        try:
            socket.getaddrinfo(HOST, 8080, 0, socket.SOCK_STREAM)
        except OSError:
            time.sleep(0.5)
            continue
        b = get(HOST)
        if canary(b):
            via, body = "name", b
        break
    if via is None:
        ip = q_a(HOST)
        if ip:
            b = get(ip)
            if canary(b):
                via, body = "name-dnssd", b
    if via is None:
        b = get(GUEST_IP)
        if canary(b):
            via, body = "literal-ip", b
    if via is not None:
        with open(out, "a") as f:
            f.write("fetch-ok via=%s host=%s body=%s\n"
                    % (via, HOST if via != "literal-ip" else GUEST_IP,
                       body.splitlines()[0]))
        note("fetch-ok via=%s" % via)
    else:
        note("fetch-fail: no name answer and literal probe failed")
        with open(out, "a") as f:
            f.write("fetch-fail\n")
    handled += 1
EOF

# GOHTTPD.ELF is deliberately NOT exec'd -- init owns it.
vgate_file j1.s1 <<'EOF'
exec GOPING.ELF
exec GOFETCH.ELF
exec GONETSTAT.ELF
exec GODNS.ELF
exec GOTRACEROUTE.ELF
exec GOTGIT.ELF
echo j1-staged
EOF

# s2 is gated on s1's own marker so its burst can never interleave with the exec burst: the IP
# lands, the next supervised retry binds, and `procs` leaves the live process table on the
# serial.
vgate_file j1.s2 <<'EOF'
net ip 192.168.80.5
procs
echo j1-ok
EOF

vgate_file j2.s1 <<'EOF'
net ip 192.168.64.5
exec GONETSTAT.ELF discover _http._tcp
echo j2-execd
EOF

vgate_file j2.s2 <<'EOF'
procs
echo j2-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/live-fleet-journey.pyar setup-01

# --- j1: the journey -- stage -> supervised-run -> fetch -> goodbye ---
vgate_run j1 -- --screen '$RUN_DIR/screen-j1' --net-vmnet --net-vmnet-subnet 192.168.80.0/24 \
    --script '$RUN_DIR/j1.s1' \
    --script2 '$RUN_DIR/j1.s2' --script2-after 'j1-staged' --script2-delay 1 \
    --script-expect 'httpd: advertise goodbye sent' --script-expect-tail 12 --timeout 150
vgate_allow_rc j1 0 1
vgate_assert j1 python-archive tools/gate/spec-support/live-fleet-journey.pyar assert-j1-python-01

# --- j2: the refusal surface names itself ---
# NAT negative control: supervised advertise refuses before binding and discover before any socket;
# s2 waits for the k=2 backoff so supervisor-owned refusals, not timing, end the run.
vgate_run j2 -- --screen '$RUN_DIR/screen-j2' --net-nat \
    --script '$RUN_DIR/j2.s1' \
    --script2 '$RUN_DIR/j2.s2' --script2-after 'svc: backoff name=httpd k=2' --script2-delay 1 \
    --script-expect 'j2-ok' --timeout 120
vgate_assert j2 serial-contains 'init: autostart INIT.ELF (settings init=on)'
vgate_assert j2 serial-contains 'init: manifest ok n=2'
vgate_assert j2 serial-contains 'init: start name=httpd order=1'
vgate_assert j2 serial-contains 'init: seated'
vgate_assert j2 serial-contains 'httpd: starting'
vgate_assert j2 serial-contains 'httpd: advertise needs bridged'
vgate_assert j2 serial-contains 'svc: exit name=httpd status=1'
vgate_assert j2 serial-contains 'svc: backoff name=httpd'
vgate_assert j2 serial-contains 'netstat: discover needs bridged'
vgate_assert j2 serial-contains 'j2-execd'
vgate_assert j2 serial-contains 'j2-ok'
vgate_assert j2 serial-absent 'httpd: listening'
vgate_assert j2 serial-absent 'httpd: advertise sent'
vgate_assert j2 serial-absent 'netstat: discover query'
vgate_assert j2 serial-absent 'init: refuse'
vgate_assert j2 serial-absent '[EXC] parking:'
vgate_assert j2 python-archive tools/gate/spec-support/live-fleet-journey.pyar assert-j2-python-01
