# live-fleet-journey.spec -- the fleet arc's acceptance (issue #3460,
# index #3335): ONE opt-in boot runs the journey end to end -- the gated
# binaries stage honestly, GOHTTPD serves as the init-supervised service
# on the LAN, a discovered fetch lands, and the NAT boot names the
# refusal surface. The journey needs its own spec because the armed
# share is shared across every leg and every repeat: an INIT.ELF +
# enabled httpd manifest staged into a multi-leg spec's share would
# autostart the supervised service into legs that exec it by hand.
#
#   stage:          the share is provisioned by tools/session.sh
#                   --provision-only itself -- the same call a `just
#                   session` desk makes -- and the setup hook proves the
#                   registry against it: every "Seat and staged tools"
#                   row's binary is on the share (the GORELEASE.ELF row's
#                   move to the gate-fleet table is the drift this leg
#                   named and fixed), and every session-staged machine
#                   tool has a `tool` row. The in-guest half: the six
#                   `help`-advertised CLIs all resolve under `exec`.
#   supervised-run: INIT.ELF + the SHIPPED manifest with the httpd row
#                   enabled, argv carrying `--advertise v201ej1` and caps
#                   the net-mdns word the verb declares (the opt-in boot
#                   live-httpd 07 lands, plus the LAN service grant
#                   word). INIT owns every start, the pre-`net ip` ENXIO
#                   backoff churn, the relisten, and the exit receipts.
#   fetch:          the host's dns-sd -B records the Add and the
#                   peer-scoped j1_fetch.py GETs the share canary off the
#                   advertised service -- the browsed fetch, with the
#                   live-net-bridged h2 leg's observed bound on
#                   announced-name resolution (via=literal-ip is the
#                   honest record until a query-answering responder
#                   exists).
#   goodbye:        the bounded AcceptConn expiry unwinds adv.stop()'s
#                   TTL=0 -- the browse records Rmv and `svc: exit
#                   name=httpd status=0` receipts the designed clean
#                   exit the on-failure policy does NOT restart.
#
# j1 --net-vmnet 192.168.80.0/24 runs the four stages in wire order on
# the host-independent segment. The deterministic part of the
# supervised-run evidence is the guest carrying NO address until s2:
# every httpd start before `net ip` fails by name and the manifest's
# on-failure policy retries it in backoff -- observed on this host:
# the --advertise check runs before the listen, and the no-address
# signature reads as no-LAN, so the churn names `advertise needs
# bridged` (the refusal surface inside the success boot; the assert
# confines it to before the first listen). The retry after s2 is what
# binds, listens and advertises. j2 --net-nat is the named-refuse half:
# the same opt-in manifest's httpd row refuses `advertise needs
# bridged` before the listener binds on every supervised retry, and the
# discover verb refuses `needs bridged` before any socket opens.
#
# HOST PREREQUISITE: none beyond the shared build preamble -- the setup
# hook ensures every Go binary the session stages through
# ensure-guest-elf (hash-cached), builds QJS.BIN when its pin is stale,
# and dns-sd is macOS's own.
#
# exec-order: assert-proven -- j1 ends on `httpd: advertise goodbye
# sent`, guest output only the supervised service's clean-exit path can
# produce (the listen, the announce and the served fetch all precede
# it); j2 ends on `j2-ok` but the run reaches it only after `svc:
# backoff name=httpd k=2`, the supervisor's second owned refusal -- an
# echo the boot cannot fake.

vgate_name live-fleet-journey "fleet acceptance journey (#3460): session-staged share + init-supervised GOHTTPD --advertise + host browsed fetch + goodbye on vmnet; NAT named refusals"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 3 BOOTS
vgate_note "K=3 consecutive green spec runs is the acceptance record (BOOTS overrides the default 3)"
vgate_note "j1 --net-vmnet 192.168.80.0/24: stage -> supervised-run -> browsed fetch -> goodbye; registry session-table vs share proven in setup"
vgate_note "j2 --net-nat: supervised 'advertise needs bridged' + svc receipts, 'discover needs bridged', no socket opens"

# j1's browsed fetch -- one fetch window per observed announce
# generation, the live-net-bridged h2 shape: the shared dns-sd -B log is
# the trigger, each new Add for the v201ej1 instance opens a bounded
# window that resolves the advertised .local name through the OS
# resolver and GETs the share canary, falls back to the DNS-SD stack's
# own answer, and finally records via=literal-ip honestly. The window
# then CLOSES so the guest's sequential listener can idle out -- a
# polling fetcher would keep it busy past the run's end and the
# clean-exit goodbye would never come.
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

# s1 runs at the first prompt while the guest still carries NO address:
# every supervised httpd start is a named ENXIO exit until s2 lands the
# static vmnet IP. The six `help`-advertised CLIs prove the staged fleet
# resolves under `exec`. GOHTTPD.ELF is deliberately NOT exec'd -- init
# owns it.
vgate_file j1.s1 <<'EOF'
exec GOPING.ELF
exec GOFETCH.ELF
exec GONETSTAT.ELF
exec GODNS.ELF
exec GOTRACEROUTE.ELF
exec GOTGIT.ELF
echo j1-staged
EOF

# s2 is gated on s1's own marker so its burst can never interleave with
# the exec burst: the IP lands, the next supervised retry binds, and
# `procs` leaves the live process table on the serial.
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

# --- setup: provision the real session share, prove the registry, lay
# the opt-in supervised manifest on it, arm the LAN witnesses -----------
vgate_setup_python_archive tools/gate/spec-support/live-fleet-journey.pyar setup-01

# ---- j1: the journey -- stage -> supervised-run -> fetch -> goodbye ---
# s2 is gated on s1's own marker so the two bursts can never interleave;
# --screen seats GOTABWM the same way live-httpd 07's opt-in boot did.
vgate_run j1 -- --screen '$RUN_DIR/screen-j1' --net-vmnet --net-vmnet-subnet 192.168.80.0/24 \
    --script '$RUN_DIR/j1.s1' \
    --script2 '$RUN_DIR/j1.s2' --script2-after 'j1-staged' --script2-delay 1 \
    --script-expect 'httpd: advertise goodbye sent' --script-expect-tail 12 --timeout 150
vgate_allow_rc j1 0 1
vgate_assert j1 python-archive tools/gate/spec-support/live-fleet-journey.pyar assert-j1-python-01

# ---- j2: the refusal surface names itself ------------------------------
# The same opt-in boot on --net-nat: the supervised httpd refuses
# `advertise needs bridged` before the listener binds on every retry,
# and `discover` names the same wall before any socket opens. s2 is
# gated on the k=2 backoff so the run can only end after the
# supervisor's second owned refusal -- the receipts, not a timing guess,
# are the supervised-refusal evidence.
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
