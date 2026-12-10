# live-net-bridged.spec -- opt-in real-LAN networking: bridged/vmnet attach, named refusals, DHCP/ping, LAN HTTP, multicast, mDNS advertise/browse/fetch and goodbye.
# Success is dual-branch by signature because restricted networking entitlements cannot ride an ad-hoc signature: either the full journey or the named entitlement refusal is valid.
# The vmnet leg pins a static /24 because the daemon otherwise rotates; its lease deliberately records zero mask/gateway when the wire omits those options.
# LAN HTTP is conditional on en0 having IPv4, and entitlement/interface refusals must short-circuit dependent legs rather than fail as network noise.
# The multicast probe's canary makes frames provably host-originated; arrived-v4, arrived-v6, both or absent are all legitimate observations.
# Do not rewrite the multicast leg into a false success requirement: it asserts end-to-end mechanics, counters and a verdict, not LAN delivery.
# NAT advertise/browse legs are negative controls: verbs must name `needs bridged` before opening sockets rather than silently disappearing.
# The acceptance journey's order matters: browse the host registration, advertise through the grant, observe Add, resolve/fetch the canary, then stop and observe Rmv.
# vgate_repeat here is the acceptance K mechanism: three consecutive green spec runs.

vgate_name live-net-bridged "M117d #2476 ADR 0057 D11 — --net-bridged/--net-vmnet named refusals + dual-branch lease/LAN-ping; M117f h1 LAN-httpd; M198a m1 multicast-delivery probe; M198b a0-a3 advertise; M198e h2 journey + h3 refusals"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 3 BOOTS
vgate_note "K=3 consecutive green spec runs is the M117f (#2478) acceptance record (BOOTS overrides the default 3)"
vgate_note "r1-r5 named refusals (host-independent): bogus iface, exclusivity x2, subnet requires+base"
vgate_note "b1 --net-bridged en0: dev-signed -> dhcp bound + gw ping; ad-hoc -> com.apple.vm.networking refusal"
vgate_note "v1 --net-vmnet --net-vmnet-subnet: bound 192.168.77.2 + ping host 192.168.77.1, or named vmnet_return_t refusal"
vgate_note "h1 --net-bridged en0: dev-signed -> dhcp bound + tcp connect/GET to the host's LAN httpd on en0:8077, or the same named refusals"
vgate_note "m1 --net-bridged en0: host mDNS emitter (canary + _http._tcp) vs guest mcast/mdns/mcast-filt counters + offered-bits record; verdict printed, every named outcome passes"
vgate_note "a0 --net: announce+goodbye frames decoded byte-exact from the capture (group MAC, TTL 255, PTR/SRV/TXT/A/AAAA)"
vgate_note "a1 --net-vmnet 192.168.78.0/24 static: host dns-sd -B sees v198ba1 Add then Rmv on idle expiry; vmnet named refusals short-circuit"
vgate_note "a2 --net-bridged en0: dual-branch like b1 — dev-signed runs dhcp bound + dns-sd Add/Rmv, ad-hoc passes on the named refusal"
vgate_note "a3 --net-nat: --advertise refuses by name (advertise needs bridged), no listener binds"
vgate_note "h2 --net-vmnet 192.168.79.0/24: the journey — guest browses host's dns-sd -R service, advertises, host resolves .local + fetches share, idle expiry -> goodbye Rmv"
vgate_note "h3 --net-nat: both LAN verbs refuse by name (advertise/discover needs bridged), no socket opens"

vgate_run r1 -- --net-bridged vz-bogus-iface-0 --timeout 20
vgate_allow_rc r1 1
vgate_assert r1 output-contains "--net-bridged: interface 'vz-bogus-iface-0' is not in VZBridgedNetworkInterface.networkInterfaces"
vgate_assert r1 output-contains "bridgeable here:"

vgate_run r2 -- --net-nat --net-bridged en0 --timeout 20
vgate_allow_rc r2 1
vgate_assert r2 output-contains "--net-bridged is mutually exclusive with --net-nat"

vgate_run r3 -- --net '$RUN_DIR/r3.cap' --net-vmnet --timeout 20
vgate_allow_rc r3 1
vgate_assert r3 output-contains "--net-vmnet is mutually exclusive with --net"

vgate_run r4 -- --net-vmnet-subnet 192.168.77.0/24 --timeout 20
vgate_allow_rc r4 1
vgate_assert r4 output-contains "--net-vmnet-subnet requires --net-vmnet"

vgate_run r5 -- --net-vmnet --net-vmnet-subnet 192.168.77.1/24 --timeout 20
vgate_allow_rc r5 1
vgate_assert r5 output-contains "--net-vmnet-subnet: '192.168.77.1/24' is not the network base"

# b1: --net-bridged en0
# The bounded DHCP client never retransmits a lost DISCOVER, so s1 stays neutral while the bridged attachment settles; s2 waits for the guest heartbeat before pumping DHCP.
vgate_file b1.s1 <<'EOF'
net
echo b1-pumped
EOF

vgate_setup_python_archive tools/gate/spec-support/live-net-bridged.pyar setup-01

vgate_run b1 -- --net-bridged en0 --script '$RUN_DIR/b1.s1' --script2 '$RUN_DIR/b1.s2' --script2-after 'timer heartbeat ticks=45' --script-expect 'b1-ok' --timeout 90
vgate_allow_rc b1 0 1
vgate_assert b1 python-archive tools/gate/spec-support/live-net-bridged.pyar assert-b1-python-01

# v1: --net-vmnet on the pinned 192.168.77.0/24 network
# No guest-side DHCP retry exists and vmnet bootpd is intermittent: DISCOVER is the attempt, OFFER is conditional, and an answered offer must reach bound.
vgate_file v1.s1 <<'EOF'
net ip 192.168.77.5
net arp 192.168.77.1
net arp 192.168.77.1
net dhcp
net dhcp
net dhcp
net dhcp
net dhcp
net dhcp
net dhcp
net dhcp
net dhcp
net dhcp
net
net ip6
echo v1-s1
EOF
vgate_file v1.s2 <<'EOF'
net arp 192.168.77.1
net arp 192.168.77.1
net ping 192.168.77.1
net dhcp
net dhcp
net arp
net arp
net
echo v1-ok
EOF

vgate_run v1 -- --net-vmnet --net-vmnet-subnet 192.168.77.0/24 --script '$RUN_DIR/v1.s1' --script2 '$RUN_DIR/v1.s2' --script2-after 'timer heartbeat ticks=60' --script-expect 'v1-ok' --timeout 120
vgate_allow_rc v1 0 1
vgate_assert v1 python-archive tools/gate/spec-support/live-net-bridged.pyar assert-v1-python-01

# h1: bridged boot reaches a real LAN httpd
# Setup binds the HTTP/1.0 responder on the host en0 IPv4 port 8077; the responder holds the connection open so the bounded guest client reads the reply while still ESTABLISHED.
vgate_file h1_httpd.py <<'EOF'
# h1's LAN httpd: one canned HTTP/1.0 200 per connection, replied on any
# received bytes and then held open (the guest's `net tcp recv` must find
# the peer ESTABLISHED when it reads). peer_watch scopes this process to
# the gate's own lifetime.
import socket, sys, time
host, port = sys.argv[1], int(sys.argv[2])
srv = socket.socket()
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind((host, port))
srv.listen(8)
srv.settimeout(1.0)
RESP = b"HTTP/1.0 200 OK\r\nContent-Length: 13\r\n\r\nlan-httpd-ok\n"
conns = []
deadline = time.time() + 3600
while time.time() < deadline:
    try:
        conn, _ = srv.accept()
    except OSError:
        continue
    conn.settimeout(5.0)
    try:
        conn.recv(65536)
        conn.sendall(RESP)
    except OSError:
        pass
    conns.append(conn)
EOF

vgate_file h1.s1 <<'EOF'
net
echo h1-pumped
EOF

vgate_file h1.s3 <<'EOF'
net tcp
net tcp recv
net tcp close
net tcp
net tcp
echo h1-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/live-net-bridged.pyar setup-02

vgate_run h1 -- --net-bridged en0 --script '$RUN_DIR/h1.s1' --script2 '$RUN_DIR/h1.s2' --script2-after 'timer heartbeat ticks=45' --script3 '$RUN_DIR/h1.s3' --script3-after 'h1-sent' --script3-delay 2 --script-expect 'h1-ok' --timeout 120
vgate_allow_rc h1 0 1
vgate_assert h1 python-archive tools/gate/spec-support/live-net-bridged.pyar assert-h1-python-01

vgate_file mcast_emit.py <<'EOF'
import re, socket, subprocess, sys, time

bind4 = sys.argv[1] if len(sys.argv) > 1 else ""
ifname6 = sys.argv[2] if len(sys.argv) > 2 else ""
waitaddr = sys.argv[3] if len(sys.argv) > 3 else ""

def qname(name):
    out = b""
    for label in name.split("."):
        out += bytes([len(label)]) + label.encode()
    return out + b"\x00"

# Two plain-IN PTR queries (id=0, flags=0, qd=1): the canary only this
# emitter sends, and _http._tcp whose replies real responders multicast.
QUERIES = [
    b"\x00\x00\x00\x00\x00\x01\x00\x00\x00\x00\x00\x00" + qname("_m198a-probe._tcp.local") + b"\x00\x0c\x00\x01",
    b"\x00\x00\x00\x00\x00\x01\x00\x00\x00\x00\x00\x00" + qname("_http._tcp.local") + b"\x00\x0c\x00\x01",
]

def iface_holding(addr):
    # The interface whose configured IPv4 IS addr — for the vmnet leg
    # that is the bridge the daemon lights when the VM's network exists.
    # `ipconfig getifaddr` does not service bridge interfaces (observed:
    # rc=1 on bridge100 while ifconfig shows the inet), so parse
    # `ifconfig` instead.
    try:
        out = subprocess.run(["ifconfig"], capture_output=True,
                             text=True, timeout=10).stdout
    except Exception:
        return None
    cur = None
    for line in out.splitlines():
        m = re.match(r"^(\S+):", line)
        if m:
            cur = m.group(1)
        elif cur and re.search(r"\binet %s\b" % re.escape(addr), line):
            return cur
    return None

def open4(ip):
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF,
                     socket.inet_aton(ip))
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
        return s
    except OSError:
        return None

def open6(ifname):
    try:
        ifi = socket.if_nametoindex(ifname)
        s = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
        s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_MULTICAST_IF, ifi)
        s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_MULTICAST_HOPS, 255)
        return s, ifi
    except OSError:
        return None, 0

deadline = time.time() + 3600
if waitaddr:
    # Poll until an iface carrying waitaddr appears (the VM's network is
    # created mid-run), then bind on it.
    while time.time() < deadline:
        name = iface_holding(waitaddr)
        if name:
            bind4 = waitaddr
            ifname6 = name
            sys.stderr.write("mcast_emit: %s resolved on %s\n" % (waitaddr, name))
            sys.stderr.flush()
            break
        time.sleep(1.0)

socks = []
if bind4:
    s4 = open4(bind4)
    if s4:
        socks.append((s4, ("224.0.0.251", 5353)))
if ifname6:
    s6, ifi = open6(ifname6)
    if s6:
        socks.append((s6, ("ff02::fb", 5353, 0, ifi)))

sys.stderr.write("mcast_emit: %d socket(s) live (v4=%s v6if=%s)\n"
                 % (len(socks), bind4 or "none", ifname6 or "none"))
sys.stderr.flush()
while time.time() < deadline and socks:
    for s, dst in socks:
        for q in QUERIES:
            try:
                s.sendto(q, dst)
            except OSError:
                pass
    time.sleep(1.0)
EOF

vgate_file m1.s1 <<'EOF'
net
echo m1-pumped
EOF

vgate_file m1.s2 <<'EOF'
net
net recv
echo m1-listen
EOF

vgate_file m1.s3 <<'EOF'
net
net recv
net
net recv
net
echo m1-ok
EOF

vgate_file m2.s1 <<'EOF'
net
echo m2-pumped
EOF

vgate_file m2.s2 <<'EOF'
net
net recv
echo m2-listen
EOF

vgate_file m2.s3 <<'EOF'
net
net recv
net
net recv
net
echo m2-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/live-net-bridged.pyar setup-03

vgate_file mcast_verdict.py <<'EOF'
import os, re, sys
rd = os.environ["RUN_DIR"]
tag = os.environ["VG_TAG"]
ser = open(os.environ["VG_SER"], errors="replace").read()

# net: offered= — the device's raw feature bits (the "is CTRL_RX
# programming even possible" half: CTRL_VQ bit 17, CTRL_MAC_ADDR bit 23,
# CTRL_RX bit 16).
offered = re.search(r"net: offered=0x([0-9a-f]+)/0x([0-9a-f]+)", ser)
feats = (int(offered.group(1), 16) | (int(offered.group(2), 16) << 32)) if offered else 0

# The cumulative counters from the LAST `net` report — they survive the
# FIFO drains, so they are the durable evidence.
rxlines = re.findall(
    r"net: rx=frames=(\d+),bytes=(\d+),filtered=(\d+),overflow=(\d+),fifo=(\d+),mcast=(\d+),mdns=(\d+),mcast-filt=(\d+)",
    ser)
if not rxlines:
    sys.exit("FAIL: no M198a rx counter line — the report extension is missing")
frames, _, filtered, _, _, mcast, mdns, mcast_filt = (int(v) for v in rxlines[-1])

v4_hit = v6_hit = canary = False
canary_hex = "5f 6d 31 39 38 61 2d 70 72 6f 62 65"  # "_m198a-probe"
for line in ser.splitlines():
    if not line.startswith("net recv: "):
        continue
    toks = line[len("net recv: "):].split()
    if len(toks) < 18 or not all(re.fullmatch(r"[0-9a-f]{2}", t) for t in toks[:18]):
        continue
    if canary_hex in line:
        canary = True
    dst = toks[12:18]
    if dst == ["01", "00", "5e", "00", "00", "fb"]:
        v4_hit = True
    elif dst == ["33", "33", "00", "00", "00", "fb"]:
        v6_hit = True

# Strongest evidence first: a dumped canary frame proves host-originated
# multicast reached the guest; a group-MAC frame or a nonzero mdns=
# counter proves mDNS-group delivery; other multicast still answers the
# general delivery question; nothing at all is the honest "absent" the
# arc narrows on.
if v4_hit and v6_hit:
    verdict = "arrived-both"
elif v4_hit:
    verdict = "arrived-v4"
elif v6_hit:
    verdict = "arrived-v6"
elif mdns > 0:
    verdict = "arrived-mdns-counter"  # a group frame landed between dumps
elif mcast > 0 or mcast_filt > 0:
    verdict = "arrived-other-mcast"   # multicast delivered, mDNS group unseen
else:
    verdict = "absent"
report = ("%s mcast-probe: verdict=%s canary=%s frames=%d filtered=%d "
          "mcast=%d mdns=%d mcast-filt=%d ctrlvq=%d ctrlmac=%d ctrlrx=%d"
          % (tag, verdict, canary, frames, filtered, mcast, mdns,
             mcast_filt, int(bool(feats & (1 << 17))),
             int(bool(feats & (1 << 23))), int(bool(feats & (1 << 16)))))
print(report)
open(os.path.join(rd, tag + "-verdict.txt"), "w").write(report + "\n")
EOF

vgate_run m1 -- --net-bridged en0 --script '$RUN_DIR/m1.s1' --script2 '$RUN_DIR/m1.s2' --script2-after 'timer heartbeat ticks=45' --script3 '$RUN_DIR/m1.s3' --script3-after 'm1-listen' --script3-delay 8 --script-expect 'm1-ok' --timeout 120
vgate_allow_rc m1 0 1
vgate_assert m1 python-archive tools/gate/spec-support/live-net-bridged.pyar assert-m1-python-01

vgate_run m2 -- --net-vmnet --net-vmnet-subnet 192.168.78.0/24 --script '$RUN_DIR/m2.s1' --script2 '$RUN_DIR/m2.s2' --script2-after 'timer heartbeat ticks=60' --script3 '$RUN_DIR/m2.s3' --script3-after 'm2-listen' --script3-delay 8 --script-expect 'm2-ok' --timeout 120
vgate_allow_rc m2 0 1
vgate_assert m2 python-archive tools/gate/spec-support/live-net-bridged.pyar assert-m2-python-01

# GOHTTPD --advertise legs

vgate_file adv_decode.py <<'EOF'
# Decode raw-Ethernet captures for M198b announce/goodbye frames:
# dst 01:00:5e:00:00:fb, IPv4 TTL 255, UDP 5353->5353, then walk the
# mDNS answer/additional records (uncompressed names — the guest codec
# never compresses; backward pointers are followed anyway).
import sys

def name(buf, off, depth=0):
    out, hops = [], 0
    while True:
        if off >= len(buf) or depth > 8:
            return None, off
        b = buf[off]
        if b == 0:
            return ".".join(out), off + 1
        if b & 0xC0 == 0xC0:
            if off + 2 > len(buf):
                return None, off
            nxt = off + 2
            tgt, _ = name(buf, (b & 0x3F) << 8 | buf[off + 1], depth + 1)
            if tgt is None:
                return None, off
            out.append(tgt)
            return ".".join(out), nxt
        if off + 1 + b > len(buf):
            return None, off
        out.append(buf[off + 1:off + 1 + b].decode("ascii", "replace"))
        off += 1 + b

def records(pkt, off, n):
    out = []
    for _ in range(n):
        nm, off = name(pkt, off)
        if nm is None or off + 10 > len(pkt):
            return out
        typ, _, ttl, rdl = (pkt[off] << 8 | pkt[off + 1],
                            pkt[off + 2] << 8 | pkt[off + 3],
                            int.from_bytes(pkt[off + 4:off + 8], "big"),
                            pkt[off + 8] << 8 | pkt[off + 9])
        off += 10
        rd = pkt[off:off + rdl]
        body = rd
        if typ in (12, 33):
            tgt, _ = name(pkt, off)
            body = rd[:6] + tgt.encode() if typ == 33 else tgt
        out.append((nm, typ, ttl, body))
        off += rdl
    return out

cap = open(sys.argv[1], "rb").read()
frames = []
i = 0
while i + 42 <= len(cap):
    et = cap[i + 12] << 8 | cap[i + 13]
    if et == 0x0806:
        i += 42
        continue
    if et == 0x86DD:
        # IPv6 (the guest's NDP/link-local noise): fixed 40-byte header +
        # payload length — the go-net-clis walk's shape. Skipping, not
        # breaking: mDNS frames interleave with it.
        i += 14 + 40 + ((cap[i + 18] << 8) | cap[i + 19])
        continue
    if et != 0x0800 or cap[i + 14] >> 4 != 4:
        break
    tot = cap[i + 16] << 8 | cap[i + 17]
    if tot < 20 or i + 14 + tot > len(cap):
        break
    frames.append(cap[i:i + 14 + tot])
    i += 14 + tot

announces, goodbyes = 0, 0
detail = ""
for f in frames:
    if f[0:6] != b"\x01\x00\x5e\x00\x00\xfb" or f[23] != 17:
        continue
    ihl = (f[14] & 0x0F) * 4
    uoff = 14 + ihl
    if f[uoff:uoff + 4] != b"\x14\xe9\x14\xe9":  # src 5353, dst 5353
        continue
    if f[22] != 255:
        continue  # mDNS wire TTL (RFC 6762 section 11)
    pkt = f[uoff + 8:]
    if len(pkt) < 12:
        continue
    qd, an, ns, ar = (pkt[j] << 8 | pkt[j + 1] for j in (4, 6, 8, 10))
    off = 12
    skip = True
    for _ in range(qd):
        _, off = name(pkt, off)
        off += 4
    recs = records(pkt, off, an + ns + ar)
    names = [r for r in recs if r[0] == "_http._tcp.local" and r[1] == 12]
    if not names:
        continue
    if any(r[2] == 0 for r in recs):
        goodbyes += 1
    else:
        announces += 1
    detail = " ".join("%s t=%d ttl=%d" % (r[0], r[1], r[2]) for r in recs)
    detail += " | " + pkt.hex()

print("frames=%d announces=%d goodbyes=%d" % (len(frames), announces, goodbyes))
print("last-mdns:", detail)
want_name = sys.argv[2]
if announces == 0:
    sys.exit("FAIL: no mDNS announce frame in capture")
if goodbyes == 0:
    sys.exit("FAIL: no TTL=0 goodbye frame in capture")
if not any(want_name.encode() in pkt for pkt in [f[uoff + 8:] for f in frames if f[0:6] == b"\x01\x00\x5e\x00\x00\xfb"]):
    sys.exit("FAIL: instance name %r absent from announce frames" % want_name)
sys.exit(0)
EOF

vgate_file a0.s1 <<'EOF'
net ip 10.0.0.1
exec GOHTTPD.ELF --advertise v198ba0
echo a0-execd
EOF

vgate_file a0.s2 <<'EOF'
procs
echo a0-ok
EOF

vgate_file a1.s1 <<'EOF'
net ip 192.168.78.5
exec GOHTTPD.ELF --advertise v198ba1
echo a1-execd
EOF

vgate_file a1.s2 <<'EOF'
procs
echo a1-ok
EOF

vgate_file a2.s1 <<'EOF'
net dhcp
net dhcp
net dhcp
net dhcp
net dhcp
net dhcp
net dhcp
net dhcp
net dhcp
net dhcp
net
echo a2-pumped
EOF

vgate_file a2.s2 <<'EOF'
exec GOHTTPD.ELF --advertise v198ba2
echo a2-execd
EOF

vgate_file a2.s3 <<'EOF'
procs
echo a2-ok
EOF

vgate_file a3.s1 <<'EOF'
net ip 192.168.64.5
exec GOHTTPD.ELF --advertise v198ba3
echo a3-execd
EOF

vgate_file a3.s2 <<'EOF'
procs
echo a3-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/live-net-bridged.pyar setup-04

vgate_run a0 -- --net '$RUN_DIR/a0.cap' --script '$RUN_DIR/a0.s1' --script2 '$RUN_DIR/a0.s2' --script2-after 'httpd: advertise sent' --script2-delay 2 --script-expect 'httpd: advertise goodbye sent' --timeout 90
vgate_assert a0 python-archive tools/gate/spec-support/live-net-bridged.pyar assert-a0-python-01

vgate_run a1 -- --net-vmnet --net-vmnet-subnet 192.168.78.0/24 --script '$RUN_DIR/a1.s1' --script2 '$RUN_DIR/a1.s2' --script2-after 'httpd: advertise sent' --script2-delay 4 --script-expect 'httpd: advertise goodbye sent' --timeout 120
vgate_allow_rc a1 0 1
vgate_assert a1 python-archive tools/gate/spec-support/live-net-bridged.pyar assert-a1-python-01

vgate_run a2 -- --net-bridged en0 --script '$RUN_DIR/a2.s1' --script2 '$RUN_DIR/a2.s2' --script2-after 'timer heartbeat ticks=45' --script3 '$RUN_DIR/a2.s3' --script3-after 'httpd: advertise sent' --script3-delay 4 --script-expect 'httpd: advertise goodbye sent' --timeout 120
vgate_allow_rc a2 0 1
vgate_assert a2 python-archive tools/gate/spec-support/live-net-bridged.pyar assert-a2-python-01

vgate_run a3 -- --net-nat --script '$RUN_DIR/a3.s1' --script2 '$RUN_DIR/a3.s2' --script2-after 'httpd: advertise needs bridged' --script-expect 'a3-ok' --timeout 60
vgate_assert a3 serial-contains 'net ip: ip=192.168.64.5'
vgate_assert a3 serial-contains 'httpd: advertise needs bridged'
vgate_assert a3 serial-absent 'httpd: listening'
vgate_assert a3 serial-absent 'httpd: advertise sent'

# the LAN acceptance journey
# Port ownership is strict: one UDP bind per family, so the discover verb must exit before the GOHTTPD advertiser can bind :5353.
# mDNSResponder may browse an announce-only responder without serving its A record; via=literal-ip is the honest bounded fallback, never a mocked success.

vgate_file h2_fetch.py <<'EOF'
# h2's browsed fetch — one fetch window per observed announce generation.
# The a-legs' dns-sd -B log is the trigger: each new Add line for the
# v198eh2 instance opens a bounded window that (1) resolves the advertised
# .local name through the OS resolver — mDNSResponder serves the records
# it cached off the guest's announce — and GETs the share canary by name;
# (2) if getaddrinfo never answers, asks the DNS-SD stack directly
# (`dns-sd -Q <name> A`) and GETs the address it returns — still the
# browsed path, via=name-dnssd; (3) failing any name answer, one literal
# probe records via=literal-ip honestly. The window then CLOSES and the
# guest idles out — a fetcher that kept polling would keep the
# sequential listener busy forever and the clean-exit goodbye would
# never come. Result lines append to h2-fetch.out.
import http.client, os, re, socket, subprocess, sys, time

rd = sys.argv[1]
dnssd = os.path.join(rd, "dnssd.log")
out = os.path.join(rd, "h2-fetch.out")
NAME = "v198eh2"
HOST = NAME + ".local"
CANARY = "VIRELAI-LAN-JOURNEY-H2-01"
GUEST_IP = "192.168.79.5"
t0 = time.time()


def note(msg):
    print("h2_fetch +%ds: %s" % (int(time.time() - t0), msg), flush=True)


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
    # Connection: close + an explicit close — the server is sequential, so
    # a held keep-alive stalls the idle-expiry unwind past the run's end.
    try:
        conn = http.client.HTTPConnection(host, 8080, timeout=5)
        conn.request("GET", "/H2LAN.TXT", headers={"Connection": "close"})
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
    # The browsed path first: getaddrinfo on the announced name.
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
    # The DNS-SD stack's own answer to the same question.
    if via is None:
        ip = q_a(HOST)
        if ip:
            b = get(ip)
            if canary(b):
                via, body = "name-dnssd", b
    # The honest bound: the serve path worked but no name answer came.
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

vgate_file h2.s1 <<'EOF'
net ip 192.168.79.5
exec GONETSTAT.ELF discover _http._tcp
echo h2-browsed
EOF

vgate_file h2.s2 <<'EOF'
exec GOHTTPD.ELF --advertise v198eh2
echo h2-advertised
EOF

vgate_file h2.s3 <<'EOF'
procs
echo h2-ok
EOF

vgate_file h3.s1 <<'EOF'
net ip 192.168.64.5
exec GOHTTPD.ELF --advertise v198eh3
exec GONETSTAT.ELF discover _http._tcp
echo h3-execd
EOF

vgate_file h3.s2 <<'EOF'
procs
echo h3-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/live-net-bridged.pyar setup-05

vgate_run h2 -- --net-vmnet --net-vmnet-subnet 192.168.79.0/24 --script '$RUN_DIR/h2.s1' --script2 '$RUN_DIR/h2.s2' --script2-after 'netstat: discover done' --script2-delay 3 --script3 '$RUN_DIR/h2.s3' --script3-after 'h2-advertised' --script3-delay 12 --script-expect 'httpd: advertise goodbye sent' --timeout 120
vgate_allow_rc h2 0 1
vgate_assert h2 python-archive tools/gate/spec-support/live-net-bridged.pyar assert-h2-python-01

vgate_run h3 -- --net-nat --script '$RUN_DIR/h3.s1' --script2 '$RUN_DIR/h3.s2' --script2-after 'netstat: discover needs bridged' --script2-delay 2 --script-expect 'h3-ok' --timeout 60
vgate_assert h3 serial-contains 'net ip: ip=192.168.64.5'
vgate_assert h3 serial-contains 'httpd: advertise needs bridged'
vgate_assert h3 serial-contains 'netstat: discover needs bridged'
vgate_assert h3 serial-absent 'httpd: listening'
vgate_assert h3 serial-absent 'httpd: advertise sent'
vgate_assert h3 serial-absent 'netstat: discover query'
vgate_assert h3 serial-contains 'h3-ok'
