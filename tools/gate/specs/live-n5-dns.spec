# live-n5-dns.spec -- GODNS.ELF RFC 1035/UDP resolver depth: A/AAAA and
# multi-answer decoding, hostile-wire filtering, truncation refusal, TTL
# cache/expiry, and concurrent transactions.
# Negative controls matter: forged-source and corrupted-question replies are
# ignored before the real answer, and TC=1 fails explicitly with no fallback.
# Cache behavior is wire-counted: a per-process hit emits exactly one query,
# expiry re-queries, and concurrent resolvers use distinct ephemeral ports.
# Setup checks GODNS.ELF.

vgate_name live-n5-dns "GODNS.ELF resolution from EL0 on VZ (M99i depth)"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script-1.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
net arp 10.0.0.2
exec GODNS.ELF example.com 10.0.0.2
echo dns-launched
EOF

vgate_file script-2.txt <<'EOF'
procs
echo dns-ok
EOF

vgate_file script-aaaa.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
net arp 10.0.0.2
exec GODNS.ELF -6 example.com 10.0.0.2
exec GODNS.ELF multi.example 10.0.0.2
EOF

vgate_file script-cache.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
net arp 10.0.0.2
exec GODNS.ELF --twice example.com 10.0.0.2
EOF

vgate_file script-expire.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
net arp 10.0.0.2
exec GODNS.ELF --twice --gap 8 expire.example 10.0.0.2
exec GODNS.ELF shared.example 10.0.0.2 &
exec GODNS.ELF shared.example 10.0.0.2 &
fg 1
fg 2
EOF

vgate_setup_python_archive tools/gate/spec-support/live-n5-dns.pyar setup-01

# --- boot 01: basic A resolve ---
vgate_run 01 -- --net '$RUN_DIR/cap-01.bin' --net-arp-respond 10.0.0.2 --net-dns-respond 10.0.0.2 --script '$RUN_DIR/script-1.txt' --script2 '$RUN_DIR/script-2.txt' --script2-after 'dns: status=ok' --script-expect 'tasks user-exec reaped' --timeout 60

vgate_assert 01 serial-contains 'net ip: ip=10.0.0.1'
vgate_assert 01 serial-contains 'DNS query for example.com (A) via 10.0.0.2:53'
vgate_assert 01 serial-contains 'Answer: example.com -> 93.184.216.34 (ttl=300s answers=1 ignored=0)'
vgate_assert 01 serial-contains 'dns: status=ok'
vgate_assert 01 serial-contains 'echo dns-ok'
vgate_assert 01 python-archive tools/gate/spec-support/live-n5-dns.pyar assert-01-python-01

# --- boot 02: AAAA + multi-answer ---
vgate_run 02 -- --net '$RUN_DIR/cap-02.bin' --net-arp-respond 10.0.0.2 \
    --net-dns-respond 10.0.0.2 \
    --net-dns-answer 93.184.216.34 --net-dns-answer 93.184.216.35 --net-dns-answer 93.184.216.36 \
    --net-dns-ttl 120 \
    --script '$RUN_DIR/script-aaaa.txt' --script-expect 'dns: status=ok' --script-expect-tail 8 --timeout 90

vgate_assert 02 serial-contains 'DNS query for example.com (AAAA) via 10.0.0.2:53'
vgate_assert 02 serial-contains 'Answer: example.com -> 2001:0db8:0000:0000:0000:0000:0000:0053 (ttl=120s answers=1 ignored=0)'
vgate_assert 02 serial-contains 'DNS query for multi.example (A) via 10.0.0.2:53'
vgate_assert 02 serial-contains 'Answer: multi.example -> 93.184.216.34 (ttl=120s answers=3 ignored=0)'
vgate_assert 02 serial-contains 'Answer: multi.example -> 93.184.216.35'
vgate_assert 02 serial-contains 'Answer: multi.example -> 93.184.216.36'
vgate_assert 02 serial-contains 'dns: status=ok'
vgate_assert 02 output-contains "NET-DNS: answered the guest's DNS query for 'example.com' qtype=28 ancount=1 ttl=120"
vgate_assert 02 output-contains "NET-DNS: answered the guest's DNS query for 'multi.example' qtype=1 ancount=3 ttl=120"

# --- boot 03: spoofed source + corrupted question are dropped ---
vgate_run 03 -- --net '$RUN_DIR/cap-03.bin' --net-arp-respond 10.0.0.2 \
    --net-dns-respond 10.0.0.2 --net-dns-spoof --net-dns-wrong-question \
    --script '$RUN_DIR/script-1.txt' --script-expect 'dns: status=ok' --timeout 60

vgate_assert 03 serial-contains 'Answer: example.com -> 93.184.216.34 (ttl=300s answers=1 ignored=2)'
vgate_assert 03 serial-contains 'dns: status=ok'
vgate_assert 03 output-contains "NET-DNS: injected a reply forged from 10.0.0.9 for 'example.com'"
vgate_assert 03 output-contains "NET-DNS: injected a corrupted-question reply for 'example.com'"

# --- boot 04: TC=1 is refused, no fallback ---
vgate_run 04 -- --net '$RUN_DIR/cap-04.bin' --net-arp-respond 10.0.0.2 \
    --net-dns-respond 10.0.0.2 --net-dns-truncate \
    --script '$RUN_DIR/script-1.txt' --script-expect 'dns: status=err' --timeout 60

vgate_assert 04 serial-contains 'dns: error: dns: reply truncated (TC=1) — no TCP fallback'
vgate_assert 04 serial-contains 'dns: status=err'
vgate_assert 04 serial-absent 'Answer: example.com'
vgate_assert 04 output-contains "NET-DNS: answered the guest's DNS query for 'example.com' qtype=1 with TC=1 ANCOUNT=0"

# --- boot 05: the TTL cache answers the second resolve ---
vgate_run 05 -- --net '$RUN_DIR/cap-05.bin' --net-arp-respond 10.0.0.2 \
    --net-dns-respond 10.0.0.2 \
    --script '$RUN_DIR/script-cache.txt' --script-expect 'dns: status=ok' --timeout 60

vgate_assert 05 serial-contains 'Answer: example.com -> 93.184.216.34 (ttl=300s answers=1 ignored=0)'
vgate_assert 05 serial-contains 'cached'
vgate_assert 05 serial-contains 'dns: status=ok'
vgate_assert 05 python-archive tools/gate/spec-support/live-n5-dns.pyar assert-05-python-01

# The SECOND `net arp` is not redundancy: exec spawns asynchronously and the script races to its
# end, so the request's reply must be drained into the table synchronously before any child can
# send (the monitor's own `net arp` drains first, then lookups — 'is at' proves the entry).
vgate_run 06 -- --net '$RUN_DIR/cap-06.bin' --net-arp-respond 10.0.0.2 \
    --net-dns-respond 10.0.0.2 --net-dns-ttl 1 \
    --script '$RUN_DIR/script-expire.txt' --script-expect 'Done: GODNS.ELF' --script-expect-tail 16 --timeout 120

vgate_assert 06 serial-contains 'DNS query for expire.example (A) via 10.0.0.2:53'
vgate_assert 06 serial-contains 'dns: status=ok'
vgate_assert 06 python-archive tools/gate/spec-support/live-n5-dns.pyar assert-06-python-01
