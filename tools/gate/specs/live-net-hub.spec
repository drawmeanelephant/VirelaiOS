# live-net-hub.spec — two concurrent VMs on one learning --net-hub segment, with no entitlements.
# VM B starts first in peer_watch and owns the hub switch/DHCP responder; VM A attaches as a client.
# Fixed MACs plus B's delayed DISCOVER make A take 10.0.0.16 and B 10.0.0.17; B's console is 127.0.0.1:24720 and its serial must be copied before run-dir deletion.
# The client waits for A's post-burst advertisement before driving B; mDNS browse must complete before GOFETCH, and A's /healthz request marker proves B generated it.
# The store lane crosses host flintd on 127.0.0.1:4853 plus A's HTTP drop; the one-byte-tampered drop must refuse elf_mismatch before the good install, consent, and run.
# Guest-to-guest FLINT phases are marker-gated so no sleep races the store; stale_head, author_not_allowed, and auth_required are wire-level negatives.
# FLINTD normally persists; only staged phases use --idle-exit so one :5353 owner exists at a time and GOHTTPD can retake the port for the store lane.
# The supervised leg enables flintd by ordinary manifest reload, then kills its supervised pid during B's push; the stream must verify as a suffix or explicit stream_torn.
# vm-b arms the same cvc share shape as vm-a so OWNERS.TXT and app-bound secrets bind; the uid_agent negative remains intentional.
# Cold K=3 means three BOOTS=1 invocations because vm-b's persistent store survives vgate_repeat iterations; the in-spec loop is not sufficient isolation evidence.

vgate_name live-net-hub "M206b #3814 + M206c #3815 + M214c #3920: two concurrent VMs on one --net-hub — ARP+ping both ways; vm-b browses vm-a's GOHTTPD _http._tcp over mDNS and fetches /healthz; vm-a advertises _flint._tcp and vm-b discovers, clones/pulls/pushes signed history directly guest-to-guest (literal stale_head/author_not_allowed/auth_required); then vm-a publishes+serves a signed release and vm-b installs it over the hub (tamper refuses elf_mismatch), consents, and runs it; M217 #3921: run b boots the shipped manifest, opts the FLINTD row in by reload, and INIT restarts a mid-sync kill on the two-desk journey; K=3"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 3 BOOTS
vgate_note "K=3 consecutive green runs is the M206b (#3814) acceptance record (BOOTS overrides the default 3)"
vgate_note "vm-a (run a): --mac 02:00:00:00:00:0a, hub CLIENT, dhcp-binds 10.0.0.16, serves GOHTTPD --advertise v206b on :8080"
vgate_note "vm-b (peer_watch-spawned runner, --console-tcp 127.0.0.1:24720): --mac 02:00:00:00:00:0b, hub OWNER, dhcp-binds 10.0.0.17, browses + fetches vm-a"
vgate_note "a->b arp/ping on vm-a serial; b->a arp/ping + mDNS browse + /healthz fetch on the client capture and vm-b serial"
vgate_note "run b: shipped manifest boots seat-only; a marker switch enables the flintd row by ordinary reload; the recorded supervised pid is killed mid-push and INIT restarts it"

# vm-a stage 1: bind the hub lease, then advertise.
vgate_file vma-s1.txt <<'EOF'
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
net arp 10.0.0.99
net
exec GOHTTPD.ELF --advertise v206b
echo vma-s1-done
EOF

# vm-a stage 2 — forwarded only after 'httpd: request /healthz' (a marker only vm-b's fetch can
# produce, so vm-b is provably bound): the A->B half of the shared-LAN proof.
vgate_file vma-s2.txt <<'EOF'
net arp 10.0.0.17
net ping 10.0.0.2
net ping 10.0.0.17
net arp 10.0.0.17
net ping 10.0.0.2
net ping 10.0.0.17
net arp 10.0.0.17
net ping 10.0.0.2
net ping 10.0.0.17
net arp 10.0.0.17
net ping 10.0.0.2
net ping 10.0.0.17
net arp 10.0.0.17
net ping 10.0.0.2
net ping 10.0.0.17
net arp 10.0.0.17
net ping 10.0.0.2
net ping 10.0.0.17
net arp 10.0.0.17
net ping 10.0.0.2
net ping 10.0.0.17
net arp 10.0.0.17
net ping 10.0.0.2
net ping 10.0.0.17
net arp 10.0.0.17
net ping 10.0.0.2
net ping 10.0.0.17
net arp 10.0.0.17
net ping 10.0.0.2
net ping 10.0.0.17
net arp 10.0.0.17
net ping 10.0.0.2
net ping 10.0.0.17
net arp 10.0.0.17
net ping 10.0.0.2
net ping 10.0.0.17
net arp 10.0.0.17
net ping 10.0.0.2
net ping 10.0.0.17
net arp 10.0.0.17
net ping 10.0.0.2
net ping 10.0.0.17
net arp 10.0.0.17
net ping 10.0.0.2
net ping 10.0.0.17
net arp
net
echo vma-legs-done
EOF

# vm-a stage 3: the publish lane — forwarded only after 'vma-legs-done' so card b's legs
# serialize first.
vgate_file vma-s3.txt <<'EOF'
net arp 10.0.0.2
net arp 10.0.0.17
net ping 10.0.0.17
net ping 10.0.0.2
net arp 10.0.0.17
net ping 10.0.0.17
net ping 10.0.0.2
net arp 10.0.0.17
net ping 10.0.0.17
net ping 10.0.0.2
net arp 10.0.0.17
net ping 10.0.0.17
net ping 10.0.0.2
net arp 10.0.0.17
net ping 10.0.0.17
net ping 10.0.0.2
net arp 10.0.0.17
net ping 10.0.0.17
net ping 10.0.0.2
net arp 10.0.0.17
net ping 10.0.0.17
net ping 10.0.0.2
net arp 10.0.0.17
net ping 10.0.0.17
net ping 10.0.0.2
net arp 10.0.0.17
net ping 10.0.0.17
net ping 10.0.0.2
net arp 10.0.0.17
net ping 10.0.0.17
net ping 10.0.0.2
net arp 10.0.0.17
net ping 10.0.0.17
net
exec GOPING.ELF -c 3 10.0.0.17
net
net arp 10.0.0.2
net arp 10.0.0.17
net ping 10.0.0.17
net ping 10.0.0.2
net arp 10.0.0.17
net ping 10.0.0.17
net ping 10.0.0.2
net arp 10.0.0.17
net ping 10.0.0.17
net ping 10.0.0.2
net arp 10.0.0.17
net ping 10.0.0.17
net ping 10.0.0.2
net arp 10.0.0.17
net ping 10.0.0.17
net ping 10.0.0.2
net arp 10.0.0.17
net ping 10.0.0.17
net ping 10.0.0.2
net arp 10.0.0.17
net ping 10.0.0.17
net ping 10.0.0.2
net arp 10.0.0.17
net ping 10.0.0.17
net ping 10.0.0.2
net arp 10.0.0.17
net ping 10.0.0.17
net ping 10.0.0.2
net arp 10.0.0.17
net ping 10.0.0.17
net
net arp
net
exec GOSH.ELF -c "source /host/JA.SH"
EOF

# Generated in setup because the browse must open inside GOHTTPD's startup announce burst, while
# repeated ARP/ping legs drain until B's slow first-iteration pipeline learns A.

# B's runner owns the segment hub + the hub-side DHCP responder for the whole gate; it must be
# provably at the monitor prompt before run a is allowed to race it.
vgate_setup_python_archive tools/gate/spec-support/live-net-hub.pyar setup-01

# The run CANNOT end on A's own last echo — GOHTTPD dies with the VM — so the expect is 'httpd:
# request /DROP/main/HUBAPP.ELF', a serial line only vm-b's install fetch can produce, and the
# 45 s tail holds A up through B's consent + app spawn.
vgate_run a -- --net '$RUN_DIR/a.cap' --net-hub '$RUN_DIR/nethub.sock' --mac 02:00:00:00:00:0a \
    --net-arp-respond 10.0.0.2 --net-tcp-respond 10.0.0.2:4853:relay --net-tcp-respond-relay 127.0.0.1:4853 \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/vma-s1.txt' \
    --script2 '$RUN_DIR/vma-s2.txt' --script2-after 'httpd: request /healthz' --script2-delay 10 \
    --script3 '$RUN_DIR/vma-s3.txt' --script3-after 'vma-legs-done' \
    --script-expect 'httpd: request /DROP/main/HUBAPP.ELF' --script-expect-tail 60 --timeout 1800

vgate_client a -- --addr '127.0.0.1:24720' --after 'httpd: advertise burst done' --after-timeout 240 \
    --connect-timeout 30 --send-file '$RUN_DIR/vmb-legs.txt' --expect 'vmb-browse-fetch-done' --timeout 600

# The B->A echo client: gated on A's 'httpd: request /healthz' — the fetch only prints that line
# after B resolved 10.0.0.16 and connected, so the echo cannot race the browse's own ARP
# resolution (the client's --after watches A's serial, not B's). --retry-busy queues it behind
# the browse client's session, which holds the console until the GOSH marker.
vgate_client a -- --addr '127.0.0.1:24720' --after 'httpd: request /healthz' --after-timeout 400 \
    --connect-timeout 60 --retry-busy --send-file '$RUN_DIR/vmb-ping-legs.txt' \
    --expect 'vmb-ping-done' --timeout 150 --out '$RUN_DIR/client-a-ping.out'

# F1 is gated on 'flintd: advertise burst done' — the shared responder's post-burst boundary —
# so discovery can never be credited to the startup announcements.
vgate_client a -- --addr '127.0.0.1:24720' --after 'flintd: advertise burst done' --after-timeout 1000 \
    --connect-timeout 180 --retry-busy --send-file '$RUN_DIR/vmb-f1a.txt' \
    --expect 'VMB-F1A-DONE' --timeout 500 --out '$RUN_DIR/client-a-flint1a.out'
vgate_client a -- --addr '127.0.0.1:24720' --after 'VMA-FLINTD2' --after-timeout 1300 \
    --connect-timeout 180 --retry-busy --send-file '$RUN_DIR/vmb-f2.txt' \
    --expect 'VMB-F2-DONE' --timeout 400 --out '$RUN_DIR/client-a-flint2.out'
vgate_client a -- --addr '127.0.0.1:24720' --after 'VMA-FLINTD3' --after-timeout 1500 \
    --connect-timeout 180 --retry-busy --send-file '$RUN_DIR/vmb-f3.txt' \
    --expect 'VMB-F3-DONE' --timeout 400 --out '$RUN_DIR/client-a-flint3.out'
vgate_client a -- --addr '127.0.0.1:24720' --after 'VMA-FLINTD4' --after-timeout 1700 \
    --connect-timeout 180 --retry-busy --send-file '$RUN_DIR/vmb-f4.txt' \
    --expect 'VMB-F4-DONE' --timeout 400 --out '$RUN_DIR/client-a-flint4.out'

# It must NOT gate on 'flint: push ' any more: stage 3 pushes several times while the FLINTD
# phases still own:5353.
vgate_client a -- --addr '127.0.0.1:24720' --after 'VMA-FA-DONE' --after-timeout 1750 \
    --connect-timeout 120 --retry-busy --send-file '$RUN_DIR/vmb-store-legs.txt' \
    --expect 'JB-DONE' --timeout 600 --out '$RUN_DIR/client-a-store.out'

# That marker is also run-a's own --script-expect under --timeout 1200, so --after-timeout 1000
# can never lap it inside a run that could still pass.
vgate_client a -- --addr '127.0.0.1:24720' --after 'httpd: request /DROP/main/HUBAPP.ELF' --after-timeout 1780 \
    --connect-timeout 540 --retry-busy --send-file '$RUN_DIR/vmb-consent-legs.txt' \
    --expect 'JB2-DONE' --timeout 240 --out '$RUN_DIR/client-a-consent.out'

# --- vm-a asserts (the foreground run's serial + runner stdout) ---
vgate_assert a output-contains 'NET-HUB: attached to hub'
vgate_assert a serial-contains 'net: mac=02:00:00:00:00:0a'
vgate_assert a serial-contains 'net: dhcp bound ip=10.0.0.16'
vgate_assert a serial-contains 'httpd: listening on port 8080'
vgate_assert a serial-contains 'httpd: advertise sent'
vgate_assert a serial-contains 'httpd: advertise burst done'
vgate_assert a serial-contains 'httpd: mdns query _http._tcp.local'
vgate_assert a serial-contains 'httpd: mdns answer v206b._http._tcp.local addr=10.0.0.16 port=8080'
vgate_assert a serial-contains 'httpd: request /healthz'
vgate_assert a serial-contains 'httpd: served'
vgate_assert a serial-contains 'net arp: 10.0.0.17 -> 02:00:00:00:00:0b'
vgate_assert a serial-contains 'net ping: echo request to 10.0.0.17 sent'
vgate_assert a serial-contains 'vma-legs-done'

vgate_assert a serial-contains 'store: published HUBAPP 1.0.0 sha256='
vgate_assert a serial-contains 'flint: push '
vgate_assert a serial-contains 'httpd: request /DROPBAD/main/HUBAPP.ELF'
vgate_assert a serial-contains 'httpd: request /DROP/main/HUBAPP.ELF'
vgate_assert a serial-contains 'JA-DONE'

vgate_assert a serial-contains 'flintd: listening port=4748'
vgate_assert a serial-contains 'flintd: advertising hubflint._flint._tcp.local port=4748'
vgate_assert a serial-contains 'flintd: advertise sent'
vgate_assert a serial-contains 'flintd: advertise burst done'
vgate_assert a serial-contains 'flintd: mdns query _flint._tcp.local'
vgate_assert a serial-contains 'flintd: mdns answer hubflint._flint._tcp.local addr=10.0.0.16 port=4748'
vgate_assert a serial-contains 'flintd: refuse seq='
vgate_assert a serial-contains 'name=stale_head'
vgate_assert a serial-contains 'name=author_not_allowed'
vgate_assert a serial-contains 'flint: verify '
vgate_assert a serial-contains 'VMA-FA-DONE'
vgate_assert a serial-absent 'flintd: advertise bind failed'
vgate_assert a serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
vgate_assert a serial-absent '4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb'
vgate_assert a serial-absent '[EXC]'

# --- vm-b asserts on the client capture (the B->A half) ---
vgate_assert a client-contains 'dhcp=bound,ip=10.0.0.17'
vgate_assert a client-contains 'fetch: connected'
vgate_assert a client-contains 'fetch: done'
vgate_assert a client-contains '"status":"ok"'
vgate_assert a client-contains 'netstat: discover service v206b._http._tcp.local host=v206b.local port=8080 addr=10.0.0.16'

# --- vm-b's serial, the counters, and the artifacts ---
# B's browse therefore starts ONLY after A's burst has completed (the client above is gated on
# 'httpd: advertise burst done'), sends a real QU query, and must fold A's matching reply into
# the exact DNS-SD chain: service v206b._http._tcp.local, host v206b.local, port 8080, addr
# 10.0.0.16.
# The ordering below is the point: a browse that overlapped the burst, or a resolved-looking
# fetch with no prior answer, cannot pass.
vgate_assert a python-archive tools/gate/spec-support/live-net-hub.pyar assert-a-python-01

# --- the direct guest-to-guest FLINT evidence ---
# Evidence must come from both guests' own logs/stores, never a host daemon or file copy.
# Negative controls: the stale push leaves sibling heads, and the denied Change is in B but not A.
vgate_assert a python-archive tools/gate/spec-support/live-net-hub.pyar assert-a-python-02

# --- vm-b's install chain, judged on its serial + host files ---
vgate_assert a python-archive tools/gate/spec-support/live-net-hub.pyar assert-a-python-03

# --- the opt-in supervised boot, staged between the runs ---
# The switch also records the supervisor's own `svc: start name=flintd pid=` line, so the kill
# stage can only ever signal a pid INIT reported (never a name lookup, never another gate's
# process).
vgate_assert a python-archive tools/gate/spec-support/live-net-hub.pyar assert-a-python-04

# --- run b: one ordinary supervised boot, one two-desk journey ---
# Stage 1 pumps DHCP/ARP and prints the default-boot process table BEFORE any opt-in: `procs`
# shows the seat and no FLINTD.
vgate_file vma-sup-s1.txt <<'EOF'
net dhcp
net dhcp
net dhcp
net dhcp
net dhcp
net arp 10.0.0.99
net
procs
exec GOSH.ELF -c "source /host/SUPSTART.SH"
EOF
vgate_file vma-sup-s2.txt <<'EOF'
exec GOSH.ELF -c "source /host/SUPADV.SH"
EOF

vgate_run b -- --screen '$RUN_DIR/screen-sup' --net '$RUN_DIR/b.cap' --net-hub '$RUN_DIR/nethub.sock' \
    --mac 02:00:00:00:00:0a \
    --net-arp-respond 10.0.0.2 --net-tcp-respond 10.0.0.2:4853:relay --net-tcp-respond-relay 127.0.0.1:4853 \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/vma-sup-s1.txt' --script-after 'init: seated' \
    --script2 '$RUN_DIR/vma-sup-s2.txt' --script2-after 'op=create' \
    --script-expect 'VMA-SUP-RECOVERY-LANDED' --script-expect-tail 30 --timeout 660

# The two desks are gated only on markers the daemon's own guest prints to its serial, and each
# desk is one console session: a desk's own markers arrive on the console bridge's client
# capture, never in a serial file, so a marker printed by one desk cannot gate the next. (Two
# desks gated on markers that became true within a millisecond raced for the one bridge; the
# loser spent its whole connect budget on `console-tcp: busy` and wrote `<connect failed>`.)
vgate_client b -- --addr '127.0.0.1:24720' --after 'flintd: advertise burst done' --after-timeout 240 \
    --connect-timeout 120 --retry-busy --send-file '$RUN_DIR/vmb-sup1.txt' \
    --expect 'VMB-SUP-JOURNEY-DONE' --timeout 300 --out '$RUN_DIR/client-b-sup1.out'
vgate_client b -- --addr '127.0.0.1:24720' --after 'VMA-SUP-ADVANCED' --after-timeout 400 \
    --connect-timeout 120 --retry-busy --send-file '$RUN_DIR/vmb-sup2.txt' \
    --expect 'VMB-SUP-FAULT-DONE' --timeout 900 --out '$RUN_DIR/client-b-sup2.out'

vgate_assert b serial-contains 'init: autostart INIT.ELF (settings init=on)'
vgate_assert b serial-contains 'init: manifest ok n=1'
vgate_assert b serial-contains 'init: start name=seat order=1'
vgate_assert b serial-contains 'init: seated'
vgate_assert b serial-contains 'VMA-SUP-OPTOUT'
vgate_assert b serial-contains 'init: reload applied'
vgate_assert b serial-contains 'init: start name=flintd'
vgate_assert b serial-contains 'svc: start name=flintd pid='
vgate_assert b serial-contains 'flintd: listening port=4748'
vgate_assert b serial-contains 'flintd: advertising flint._flint._tcp.local port=4748'
vgate_assert b serial-contains 'flintd: advertise burst done'
vgate_assert b serial-contains 'flintd: mdns query _flint._tcp.local'
vgate_assert b serial-contains 'flintd: mdns answer flint._flint._tcp.local addr=10.0.0.16 port=4748'
vgate_assert b serial-contains 'flintd: request seq='
vgate_assert b serial-contains 'op=create'
vgate_assert b serial-contains 'VMA-SUP-STREAM-READY'
vgate_assert b serial-contains 'VMA-SUP-ADVANCED'
vgate_assert b serial-contains 'VMA-SUP-JOURNEY-DONE'
vgate_assert b serial-contains 'VMA-SUP-FAULT-READY'
vgate_assert b serial-contains 'VMA-SUP-KILL-PID='
vgate_assert b serial-contains 'VMA-SUP-KILLED'
vgate_assert b serial-contains 'svc: exit name=flintd status=137'
vgate_assert b serial-contains 'svc: backoff name=flintd k='
# Persistent by default: the supervised daemon never takes the optional idle exit (only the
# staged run-a phases pass --idle-exit), never dies on the bounded AcceptConn timeout, and never
# gives up the port.
vgate_assert b serial-absent 'flintd: idle exit'
vgate_assert b serial-absent 'flintd: accept failed'
vgate_assert b serial-absent 'flintd: advertise bind failed'
vgate_assert b serial-absent 'httpd:'
vgate_assert b serial-absent '[EXC]'

vgate_assert b python-archive tools/gate/spec-support/live-net-hub.pyar assert-b-python-01
