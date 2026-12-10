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

# vm-a stage 1: bind the hub lease, then advertise. The bare `net` after the
# pump pins the --mac override + bound counter line on this VM's serial.
# `net arp 10.0.0.99` is the watchdog arm, NOT a resolution the gate needs:
# the rxq stall-reset (kernel virtio_net #3863) only fires while an ARP
# solicitation is outstanding (`owed`), and a permanently-unanswered target
# keeps a pending slot valid for the whole run — the learn window counts
# heartbeat ticks, of which a run sees a handful — so ANY later pair->ring
# wedge is recoverable instead of fatal. Observed live: a run where the
# attachment stalled at sil=pk=25654 with owed=0 and delivered nothing for
# the whole 720 s; with this arm the reset fires inside 512 silent polls.
# A learned target cannot arm it (`net arp` prints 'is at' and re-sends
# nothing), and .17 resolves mid-run — .99 never does, by construction.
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

# vm-a stage 2 — forwarded only after 'httpd: request /healthz' (a marker
# only vm-b's fetch can produce, so vm-b is provably bound): the A->B half
# of the shared-LAN proof. Same pacing rule as vmb-legs.txt: bare `net`
# drains between requests give the hub round trip time to land replies —
# the ARP reply names B's --mac in the table dump, and the icmp counters
# after the pings show both directions (req= A's echoes, repl= echoes A
# answered from B, pong= replies A got back). The `net arp`/`net ping
# 10.0.0.2` alternation paces the async learn race: a reply only learns
# inside a live pending window (arp.pending_wait_ticks, 2 ticks), and
# the reply lands whenever the rx drain pulls it — observed late by
# minutes under gate load. Each arp re-opens the window; each .2 ping
# (forged-responded instantly, no ICMP answer — the bounded wait is the
# pacer) buys real seconds so SOMETHING's window is open whenever the
# late reply arrives.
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

# vm-a stage 3 (M206c): the publish lane — forwarded only after
# 'vma-legs-done' so card b's legs serialize first. JA.SH does the real
# work inside gosh (sequential children, like every J-script in
# live-dev-loop): init the publisher workspace, `store publish` drops
# release.go + HUBAPP.ELF under /host/DROP/main/ (which GOHTTPD already
# serves), then `flint push` ships the signed stream to the host flintd
# through run-a's own --net-tcp-respond relay. 'JA-DONE' is the receipt
# the script3 stage ends on; the client-2 --after marker is the earlier
# 'flint: push ' line, which proves the stream is on flintd AND the drop
# is served.
#
# The .17 verify legs live HERE, not in stage 2: a solicited ARP reply
# rides the same pair->ring delivery lag everything else does, and on
# the live gate it lands ~a minute after stage 2's paced loop ends —
# observed twice: entries=0 at the s2 dump, learn=2 by the first s3
# counter. The pending slot never lapses inside a run (the learn window
# counts heartbeat ticks, of which a run sees a handful), so the reply
# ALWAYS learns eventually — the only question is whether a `net ping`
# + `net arp` still run afterwards. Stage 2 stays the solicitation
# train that keeps re-asking; this block paces on .2 (forged-instant,
# the bounded-wait pacer) while re-trying .17, so the first reply that
# lands is followed by more .17 pings, the arp dump that pins the entry,
# and a late `net` for the icmp counters — all before JA.SH starts.
#
# Two passes, not one, for the cold-boot case: observed 2026-11-06, a
# first-iteration run ended with vm-a `icmp=req=10,repl=42,pong=0` and no
# .17 entry — the reply had not landed inside one pass of pacer waits,
# while iterations 2 and 3 (B already warm) resolved early. The original
# single pass is ~11 pacer waits, and the lag documented above is "~a
# minute". The second pass repeats the same solicitation train with the
# `net` drains, which is what actually pulls the late reply off the ring.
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

# The payload app vm-a publishes and vm-b installs + runs — GENERATED in
# the setup hook (below) as a minimal statically-linked AArch64 ELF the
# same shape tools/mkhello-elf.py emits (one PT_LOAD, direct syscalls —
# write(1, "hubapp: m206c-ok") + exit(0)). Deliberately TINY, and the
# size is load-bearing, not cosmetic: the store channel bounds one
# request/response exchange to a 5 s absolute recv deadline
# (user/go/store/channel.go httpTimeoutNs), and the guest TCP stack is
# stop-and-wait — one 1460-byte segment in flight per connection. A
# ~1.1 MiB Go ELF is ~780 segments; over the hub's measured per-segment
# latency under gate load that misses the bound EVERY time and installs
# refuse 'store: refuse channel_malformed body' instead of proving the
# card's elf_mismatch pin. ~150 bytes is ONE segment — the fetch lands
# whole inside any reachable window, so the tamper refusal names the
# sha gate, not the transport. The marker is still the whole contract
# (consent row, elf_mismatch, APPS.TXT/STORE.TXT all host-pinned).

# vm-b's leg file — typed over --console-tcp by the run-a client. The file
# is GENERATED in the setup hook (below) because its shape is load-bearing
# in two ways and needs loops:
#   * the browse runs FIRST: GOHTTPD's advertiser is announce-only (3
#     burst emits ~1 s apart then one per TTL/2=60 s), so the discover's
#     ~6 s window must open inside the burst — the client fires on A's
#     first 'dhcp bound ip=10.0.0.16', ~2-4 s before the burst.
#   * the ARP+ping legs REPEAT with drains between: on the first
#     iteration B's inbound pipeline warms up slowly (observed: hub
#     selfPort writes land in B's socketpair immediately but VZ-to-ring
#     delivery trickles for ~30-60 s; the ARP learn window is only ~0.5 s
#     per request), so arp/ping attempts cycle until one lands — once
#     resolved the table entry carries the ping and fetch legs. The bare
#     `net`/`net recv` lines are RX drains that give each request's reply
#     time to arrive.

# Setup: stage both shares, then boot VM B in the background — the
# first-runner-binds half of the card. B's runner owns the segment hub +
# the hub-side DHCP responder for the whole gate; it must be provably at
# the monitor prompt before run a is allowed to race it.
vgate_setup_python_archive tools/gate/spec-support/live-net-hub.pyar setup-01

# vm-a — the foreground run: --net capture + --net-hub attachment + the
# --mac override, stage 1 at the prompt, stage 2 gated on B's fetch,
# stage 3 (M206c) chained on 'vma-legs-done' doing init->publish->push.
# The --net-arp/--net-tcp responders give A's guest a path to the host
# flintd through THIS runner's own relay (same shape B's runner carries
# for its clone); --virtio-fs joins the armed cvc share because FLINT's
# streams/ listing is virtiofs-only (the v1 DirList truncation). The run
# CANNOT end on A's own last echo — GOHTTPD dies with the VM — so the
# expect is 'httpd: request /DROP/main/HUBAPP.ELF', a serial line only
# vm-b's install fetch can produce, and the 45 s tail holds A up through
# B's consent + app spawn.
#
# Budget: 720 s was measured too tight for this chain. Observed on the
# 2026-11-06 reference-host run — iterations 2 and 3 reached JA-DONE and
# had B's installs still in flight when the deadline fired (`FAILURE:
# expected transcript 'httpd: request /DROP/main/HUBAPP.ELF' not
# observed within 720s`), while iteration 1, whose only difference is a
# colder B, landed the same fetch inside the budget. The deadline is a
# chosen cap, not a property of the chain: every substantive leg before
# it printed green in all three iterations. 1200 s keeps the same
# ordering (it still bounds the run) with room for the clone + one
# 150-byte fetch under gate load.
vgate_run a -- --net '$RUN_DIR/a.cap' --net-hub '$RUN_DIR/nethub.sock' --mac 02:00:00:00:00:0a \
    --net-arp-respond 10.0.0.2 --net-tcp-respond 10.0.0.2:4853:relay --net-tcp-respond-relay 127.0.0.1:4853 \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/vma-s1.txt' \
    --script2 '$RUN_DIR/vma-s2.txt' --script2-after 'httpd: request /healthz' --script2-delay 10 \
    --script3 '$RUN_DIR/vma-s3.txt' --script3-after 'vma-legs-done' \
    --script-expect 'httpd: request /DROP/main/HUBAPP.ELF' --script-expect-tail 60 --timeout 1800

# The run-a client: waits for A's 'httpd: advertise burst done' — the
# post-burst boundary (M206b residual, #3814). Earlier cards browsed DURING
# the burst because GOHTTPD was announce-only; after the shared responder
# landed, a browse after the burst must be answered by a real query. The
# ordering is load-bearing: the browse and its resolution cannot be credited
# to the startup announcements. The legs type the ARP settle + train and
# then the GOSH; GOSH's own 'vmb-browse-fetch-done' echo is the only safe
# stop marker — 'fetch: done' also prints from the M206c keep-alive client,
# and a monitor-typed marker executes before the async GOSH finishes.
vgate_client a -- --addr '127.0.0.1:24720' --after 'httpd: advertise burst done' --after-timeout 240 \
    --connect-timeout 30 --send-file '$RUN_DIR/vmb-legs.txt' --expect 'vmb-browse-fetch-done' --timeout 600

# The B->A echo client: gated on A's 'httpd: request /healthz' — the fetch
# only prints that line after B resolved 10.0.0.16 and connected, so the
# echo cannot race the browse's own ARP resolution (the client's --after
# watches A's serial, not B's). --retry-busy queues it behind the browse
# client's session, which holds the console until the GOSH marker. Its
# capture is its own file (the browse capture is the one the client-contains
# asserts read), so the echo evidence is judged on B's serial in the python
# block below.
vgate_client a -- --addr '127.0.0.1:24720' --after 'httpd: request /healthz' --after-timeout 400 \
    --connect-timeout 60 --retry-busy --send-file '$RUN_DIR/vmb-ping-legs.txt' \
    --expect 'vmb-ping-done' --timeout 150 --out '$RUN_DIR/client-a-ping.out'

# M214c (#3920) — the direct guest-to-guest FLINT clients. Each waits on
# the FLINTD phase marker that only stage 3 (FA.SH) prints, connects, and
# types the phase input. Phase 1 is the monitor-owned build chain; later
# phases type one foreground GOSH. --retry-busy queues a phase's client
# behind the previous phase's session, so vm-b's console runs one sync
# script at a time. F1 is gated on 'flintd: advertise burst done' — the shared
# responder's post-burst boundary — so discovery can never be credited to
# the startup announcements.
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

# The M206c client: waits for A's VMA-FA-DONE — the marker stage 3 prints
# after the LAST FLINTD phase has exited, its own verify passed, and the
# GOHTTPD restart loop is about to bind :8080. That guarantees BOTH
# halves B needs are armed: hubd holds stream `main` (the trust plane,
# pushed after every publish) and /host/DROP/ is served by A's GOHTTPD
# (the untrusted payload, with dropwatch's DROPBAD beside it). It must
# NOT gate on 'flint: push ' any more: stage 3 pushes several times while
# the FLINTD phases still own :5353. Its one typed line starts the -u0
# gosh on JB.SH; 'JB-DONE' is the capture's last needed line.
vgate_client a -- --addr '127.0.0.1:24720' --after 'VMA-FA-DONE' --after-timeout 1750 \
    --connect-timeout 120 --retry-busy --send-file '$RUN_DIR/vmb-store-legs.txt' \
    --expect 'JB-DONE' --timeout 600 --out '$RUN_DIR/client-a-store.out'

# The consent client: the good install's ELF fetch is the A-serial
# marker that proves install is materially through (the remaining work
# is sha + local state writes); --retry-busy then queues this client
# behind client-2's session so the -u0 consent line only reaches the
# console after JB.SH's install legs have fully run. JB2-DONE is the
# capture's last needed line. Last-declared => its rc is enforced.
#
# Sizing: every client's --after clock starts at run launch, so the
# marker wait must cover the whole chain to the ELF GET — boot, card
# b's legs, A's paced arp stage, the s3 verify pace, JA.SH publish+push,
# then B's DROPBAD refusals + DROP clone before the fetch. That marker
# is also run-a's own --script-expect under --timeout 1200, so
# --after-timeout 1000 can never lap it inside a run that could still
# pass. The post-marker busy window ends when client-2's session does —
# bounded by ITS 600 s read deadline — so --connect-timeout 540 covers
# the worst queue.
vgate_client a -- --addr '127.0.0.1:24720' --after 'httpd: request /DROP/main/HUBAPP.ELF' --after-timeout 1780 \
    --connect-timeout 540 --retry-busy --send-file '$RUN_DIR/vmb-consent-legs.txt' \
    --expect 'JB2-DONE' --timeout 240 --out '$RUN_DIR/client-a-consent.out'

# --- vm-a asserts (the foreground run's serial + runner stdout) --------------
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
# --- M206c vm-a asserts: the publish lane + the guest-to-guest fetches --
# 'store: published' pins the signed drop's sha; 'flint: push ' covers
# iteration 1's 'push ok changes=1' and later iterations' 'up to date'.
# The 'httpd: request /DROP*' lines are the strongest hub evidence
# available: only vm-b's installs can produce them, so each one is a
# frame that crossed the segment into A's GOHTTPD.
vgate_assert a serial-contains 'store: published HUBAPP 1.0.0 sha256='
vgate_assert a serial-contains 'flint: push '
vgate_assert a serial-contains 'httpd: request /DROPBAD/main/HUBAPP.ELF'
vgate_assert a serial-contains 'httpd: request /DROP/main/HUBAPP.ELF'
vgate_assert a serial-contains 'JA-DONE'
# M214c (#3920): the staged FLINTD lifecycle — four bounded :5353
# owners, each advertising the SAME configured instance and answering
# vm-b's post-burst query; the server side of the two refusals; and the
# final verify before GOHTTPD retakes the port.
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

# --- vm-b asserts on the client capture (the B->A half) ----------------------
# One capture: the ARP settle/train precedes the browse, and the GOSH's
# post-chain marker stops it after the resolution and the fetch response.
# The B->A echo is not in this capture (the ping client has its own --out by
# construction); the python block below judges it on vm-b's serial. The capture
# pins the lease state from the bare `net` report: vm-b spans all three boots,
# so by iteration 3 its one-hour lease is past T1 and `net dhcp` is a renewal
# transition, not the young-lease `net: dhcp bound` print. The initial bind
# line itself remains a mandatory vm-b serial leg below.
vgate_assert a client-contains 'dhcp=bound,ip=10.0.0.17'
vgate_assert a client-contains 'fetch: connected'
vgate_assert a client-contains 'fetch: done'
vgate_assert a client-contains '"status":"ok"'
vgate_assert a client-contains 'netstat: discover service v206b._http._tcp.local host=v206b.local port=8080 addr=10.0.0.16'

# --- vm-b's serial, the counters, and the artifacts ---------------------------
# The browse window can outlive the client capture (it closes at 'fetch:
# done'), so the discover tail is judged on vm-b's serial — polled, because
# it can also outlive the run end. Both VMs' serials + B's runner stdout are
# lifted into artifacts/ here (the run dir is deleted at gate_end).
#
# mDNS truth after the M206b residual (#3814): the IPv4 dst gate now admits
# 224.0.0.251 for UDP :5353, and GOHTTPD's :5353 owner runs the shared
# bounded responder. B's browse therefore starts ONLY after A's burst has
# completed (the client above is gated on 'httpd: advertise burst done'),
# sends a real QU query, and must fold A's matching reply into the exact
# DNS-SD chain: service v206b._http._tcp.local, host v206b.local, port
# 8080, addr 10.0.0.16. A's serial pins its side of that exchange (query
# receipt + answer line). The ordering below is the point: a browse that
# overlapped the burst, or a resolved-looking fetch with no prior answer,
# cannot pass.
vgate_assert a python-archive tools/gate/spec-support/live-net-hub.pyar assert-a-python-01

# --- M214c (#3920): the direct guest-to-guest FLINT evidence --------------
# What must hold, read off the two guests' own logs and stores (never a
# host daemon or a file copy):
#   * B discovered `_flint._tcp` AFTER the announce burst and the answer
#     names the configured instance, vm-a's address and the ACTUAL port;
#   * B cloned/pulled vm-a's `main` and both sides verified the signed
#     raw history (verify --all prints sig: verified, never sig_invalid);
#   * B's accepted push (`e<N>`) has the SAME head and the SAME raw JSONL
#     bytes in vm-a's store and vm-b's;
#   * the stale leg left two sibling heads on `l<N>` — vm-a's log still
#     contains the raw Change B pushed, but its head moved on;
#   * the denied leg's signed Change is in vm-b's store and NOT in
#     vm-a's, while vm-a's serial names the wire refusals.
# Each of the four phases is judged by its own client capture as well.
vgate_assert a python-archive tools/gate/spec-support/live-net-hub.pyar assert-a-python-02

# --- M206c: vm-b's install chain, judged on its serial + host files ----
# B's serial accumulates ALL iterations (one peer_watch runner for the
# gate), so counts are pinned against JB-DONE completions: every pass
# must refuse the tampered drop exactly once by the live-dev-loop name
# and land exactly one successful install. The trust split is read off
# B's share: TRUSTED.TXT pins only vm-a's key, SECRETS.TXT has no
# agent-sign, GRANTS.TXT carries the hash-bound consent row, APPS.TXT
# the installed row, and the installed ELF hashes to A's published
# sha256= line.
vgate_assert a python-archive tools/gate/spec-support/live-net-hub.pyar assert-a-python-03

# --- M217 (#3921): the opt-in supervised boot, staged between the runs ------
# Run a left the shares in their M206c/M214c shape. Run b is the ordinary
# supervised boot: INIT autostarts from the SHIPPED manifest (seat only),
# then a marker-driven switch writes the SAME shipped manifest with the
# flintd row enabled — an ordinary reload of an ordinary row. No schema,
# restart-policy, admission or device change, and no test-only fault
# switch: the default boot itself is the disabled-by-default evidence.
#
# The switch also records the supervisor's own `svc: start name=flintd
# pid=` line, so the kill stage can only ever signal a pid INIT reported
# (never a name lookup, never another gate's process).
vgate_assert a python-archive tools/gate/spec-support/live-net-hub.pyar assert-a-python-04

# --- M217 run b: one ordinary supervised boot, one two-desk journey ---------
# Stage 1 pumps DHCP/ARP and prints the default-boot process table BEFORE
# any opt-in: `procs` shows the seat and no FLINTD. It then sources
# SUPSTART.SH (open the stream) and prints VMA-SUP-OPTOUT, which is the
# ONLY thing that enables the shipped row — the between-runs watcher writes
# it. Stage 2 runs after vm-b's first push created its stream (the daemon's
# own `op=create` receipt) and advances the journey through the supervised
# daemon, then prints the fault marker, waits its lead and kills the pid
# the supervisor reported (stage 2's tail — no third script).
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

# The host-flintd relay (10.0.0.2:4853 through THIS runner) is the same
# lane run a carried: A's `main` pull in stage 2 needs it, and the host
# daemon holds the stream run a pushed. The arp responder gives A the
# forged .2 peer the relay answers for.
vgate_run b -- --screen '$RUN_DIR/screen-sup' --net '$RUN_DIR/b.cap' --net-hub '$RUN_DIR/nethub.sock' \
    --mac 02:00:00:00:00:0a \
    --net-arp-respond 10.0.0.2 --net-tcp-respond 10.0.0.2:4853:relay --net-tcp-respond-relay 127.0.0.1:4853 \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/vma-sup-s1.txt' --script-after 'init: seated' \
    --script2 '$RUN_DIR/vma-sup-s2.txt' --script2-after 'op=create' \
    --script-expect 'VMA-SUP-RECOVERY-LANDED' --script-expect-tail 30 --timeout 660

# The two desks are gated only on markers the daemon's own guest prints to
# its serial, and each desk is one console session: a desk's own markers
# arrive on the console bridge's client capture, never in a serial file,
# so a marker printed by one desk cannot gate the next. (Two desks gated
# on markers that became true within a millisecond raced for the one
# bridge; the loser spent its whole connect budget on `console-tcp: busy`
# and wrote `<connect failed>`.)
vgate_client b -- --addr '127.0.0.1:24720' --after 'flintd: advertise burst done' --after-timeout 240 \
    --connect-timeout 120 --retry-busy --send-file '$RUN_DIR/vmb-sup1.txt' \
    --expect 'VMB-SUP-JOURNEY-DONE' --timeout 300 --out '$RUN_DIR/client-b-sup1.out'
vgate_client b -- --addr '127.0.0.1:24720' --after 'VMA-SUP-ADVANCED' --after-timeout 400 \
    --connect-timeout 120 --retry-busy --send-file '$RUN_DIR/vmb-sup2.txt' \
    --expect 'VMB-SUP-FAULT-DONE' --timeout 900 --out '$RUN_DIR/client-b-sup2.out'

# The default boot is the disabled-by-default evidence: INIT reports one
# enabled row (the seat), starts it, and the process table before the
# opt-in carries no FLINTD. The reload is the ordinary manifest wait.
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
# Persistent by default: the supervised daemon never takes the optional
# idle exit (only the staged run-a phases pass --idle-exit), never dies on
# the bounded AcceptConn timeout, and never gives up the port.
vgate_assert b serial-absent 'flintd: idle exit'
vgate_assert b serial-absent 'flintd: accept failed'
vgate_assert b serial-absent 'flintd: advertise bind failed'
vgate_assert b serial-absent 'httpd:'
vgate_assert b serial-absent '[EXC]'

vgate_assert b python-archive tools/gate/spec-support/live-net-hub.pyar assert-b-python-01
