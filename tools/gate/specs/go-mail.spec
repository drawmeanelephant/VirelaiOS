# go-mail.spec -- M187c #3184 + M193a #3253: GOMAIL.ELF — the smallest
# honest mail client: IMAP4rev1 LIST/SELECT/FETCH (boxes, bounded
# headers, one readable body) + SMTP submit, over tls.Dial with the
# pinned fixture chain, encoded bodies decoded in bounds, plaintext only
# behind the consent bit, named
# refusals for everything else — and now a bounded local cache under
# /host/MAIL/ (folders + envelopes + last-N bodies, LRU) that `use`
# writes and `search`/offline legs read. Host Python fixture = the
# go-irc pattern: a scripted server on 127.0.0.1 behind
# --net-tcp-respond ...:relay; no live net.
#
# Run 01 is the card leg: the GOMAIL.TXT account file resolves host/
# creds/sni, --tls dials 993, and `fetch INBOX 1 2 3` walks the whole
# journey in one session — LIST, SELECT (3 EXISTS), the bounded
# ENVELOPE list, a base64 text/plain body decoded verbatim, a
# quoted-printable text/html body decoded then rendered stripped, and a
# multipart whose application/pdf attachment
# saves decoded under /host/MAIL — while the cache write-through
# lands on the share. Run 02 submits a multipart/mixed message over
# SMTP+TLS (AUTH PLAIN, dot-stuffed DATA) with a bounded base64 PDF
# attachment. Run 03 asks for plaintext
# without consent — 'gomail: refuse plaintext' before any dial. Run 04
# is the consent answer: --plain dials 143 and fetches. Runs 05/06 are
# the folder legs: `use Sent` LISTs, SELECTs and remembers; `use Lists`
# refuses a name the real LIST never carried even though the seeded
# cache remembers it. Runs 07/08 are the search legs: seeded-cache
# header and body hits with no dial at all. Run 09 is the cache-miss
# leg: a dead transport names itself offline, paints remembered rows,
# and refuses seq 9 by name; run 10 serves a remembered body offline.
# Runs c1-c3 (M193d #3256) are the comms-chain mail leg, K=3: `send
# --to grace@example.com` — the exact argv shape the M193c contact
# face's mail-them row execs (two-token --to, no subject/body flags) —
# submits over SMTP+TLS, the fixture transcript carrying the RCPT.
#
# M196b (#3379): the credential left the file — GOMAIL.TXT carries no
# pass= and the password resolves out of the kernel secret store as the
# `mail-gate` row (slot 70, seeded app-bound to GOMAIL.ELF), so every
# dial leg prints 'gomail: secret mail-gate' and the wire's own
# LOGIN/AUTH bytes carry what only the store could supply. Runs 11-13
# are the credential legs: a plaintext pass= file row refuses by name,
# --pass refuses on argv, and an unprovisioned mail-<acct> names
# secret_not_found before any socket opens.
#
# Runs w1-w3 (M208a #3822) are the window legs, K=3: a live GOTABWM seat,
# a bare `exec GOMAIL.ELF` (the dock/launcher argv shape), and one chord
# batch walks the panes with the letter keys — INBOX's cached headers +
# body (run 01 left them), then 'f' on Sent runs the existing fetch path
# against the IMAP+TLS fixture so its envelopes land in the pane and the
# cache. Each leg clones the seeded GOMAIL-TLS.TXT over GOMAIL.TXT first
# (the shared file must stay transport-less for run 03's plaintext
# refusal); the legs are LAST so the mutation can never reach a CLI leg.
#
# Runs m1-m3 (M208b #3823) are the compose + attachment legs, K=3: the
# window's 'c' compose pane types To/Subject/Body through real chords
# and Ctrl-S submits over SMTP+TLS to the fixture (RCPT TO:<Postmaster>), then
# `fetch Attach` saves the box's three fixture attachments under
# /host/MAIL/ and `open` routes them through APPS.TXT's opens= contract
# — invite.ics execs GOCLOCK.ELF (headless import, the merge markers),
# card.vcf execs GOFILES.ELF (the contact face), payload.bin refuses by
# type and is never executed.
#
# exec-order: assert-proven — runs end on markers only the app prints
# from fixture traffic ('gomail: saved /host/MAIL/report.pdf',
# 'gomail: sent bytes='), and the python halves read the fixture's own
# transcript of the wire bytes.
#
# HOST PREREQUISITES:
#   bash tools/go/build-gomail.sh --gate -> .build/go/GOMAIL-GATE.ELF
# GOMAIL-GATE is the virelai_gate_roots build (the GOIRC-GATE pattern):
# the TLS legs anchor on the pinned leaf.example.com chain, so the gate
# binary is what every run execs under the GOMAIL.ELF name. Fixture
# transcripts land in $RUN_DIR/maild-<port>.log for the python asserts.

vgate_name go-mail "M227b #4119 + M227a #4118 + M187c #3184 + M193a #3253 + M193d #3256 + M196b #3379 + M208a #3822 + M208b #3823 + MIME-v2 #3998: GOMAIL.ELF — IMAP4 fetch/list/read + SMTP submit over tls.Dial (pinned fixture chain), plaintext consent refusal + grant, attachment/html truth-in-bounds, + use-able folders, bounded /host/MAIL cache, offline search + cache-miss legs, + the chain's send --to leg in the contact face's own argv shape, K=3, + the keychain credential — mail-<user> out of the slot-70 store, pass= and --pass refused by name, secret_not_found named, + the no-arg window: boxes/headers/message panes over the cache with an explicit Fetch, K=3 under a live seat, + compose pane send + attachment save/open: .ics -> GOCLOCK merge, .vcf -> GOFILES contact face, .bin saved not run, K=3, + canonical bounded base64/quoted-printable body decode and multipart/mixed composition with a bounded base64 attachment, + reply/reply-all/forward threading, flags, copy/move/delete consent, UIDPLUS/MOVE probing, cache invalidation, and APPEND, + the acting window: reply prefill, FilePicker attachment, crash-safe local draft relaunch, and delete confirm, K=3"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

# The monitor's exec verb packs at most 8 argv slots and the program
# name takes one (max_exec_args); every leg stays inside the bound
# because the account file carries host/user/from/sni and the password
# arrives through the store — never argv.
vgate_file script-01.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOMAIL.ELF --tls fetch INBOX 1 2 3
EOF

vgate_file script-02.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOMAIL.ELF --tls send --to=alice@fixture.local --subject=gate-one --body=see-the-report --attach=/host/COMPOSE.PDF
EOF

vgate_file script-03.txt <<'EOF'
exec GOMAIL.ELF fetch INBOX
EOF

vgate_file script-04.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOMAIL.ELF --plain fetch INBOX 1
EOF

vgate_file script-05.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOMAIL.ELF --tls use Sent
EOF

vgate_file script-06.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOMAIL.ELF --tls use Lists
EOF

# Runs 07/08 carry no net lines at all: search is a cache read and must
# never dial.
vgate_file script-07.txt <<'EOF'
exec GOMAIL.ELF search weekly
EOF

vgate_file script-08.txt <<'EOF'
exec GOMAIL.ELF search orchid
EOF

# Runs 09/10 ask for TLS with no net configured: the dial fails and the
# verb answers from the cache — hit and miss both named.
vgate_file script-09.txt <<'EOF'
exec GOMAIL.ELF --tls fetch INBOX 9
EOF

vgate_file script-10.txt <<'EOF'
exec GOMAIL.ELF --tls read INBOX 1
EOF

vgate_setup_python_archive tools/gate/spec-support/go-mail.pyar setup-01

# --- Run 01: the card leg — IMAP4+TLS fetch/list/read journey ---------
#
# 'fetch INBOX 1 2 3' over the gate-roots TLS dial: account file ->
# LIST two boxes -> SELECT 3 EXISTS -> the bounded ENVELOPE list ->
# seq 1 text/plain verbatim, seq 2 text/html rendered stripped, seq 3
# multipart whose report.pdf attachment lists by name and refuses.
vgate_run 01 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio \
    --net '$RUN_DIR/cap01.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:993:relay --net-tcp-respond-relay 127.0.0.1:26993 \
    --script '$RUN_DIR/script-01.txt' --script-expect 'gomail: closed' --timeout 240

vgate_assert 01 serial-contains 'gomail: account /host/GOMAIL.TXT'
vgate_assert 01 serial-contains 'gomail: secret mail-gate'
vgate_assert 01 serial-contains 'gomail: dial 10.0.0.2 993 tls'
vgate_assert 01 serial-contains 'gomail: imap ready'
vgate_assert 01 serial-contains 'gomail: login gate'
vgate_assert 01 serial-contains 'gomail: box INBOX'
vgate_assert 01 serial-contains 'gomail: box Sent'
vgate_assert 01 serial-contains 'gomail: select INBOX exists=3'
vgate_assert 01 serial-contains 'gomail: hdr 1 Alice: gate hello'
vgate_assert 01 serial-contains 'gomail: hdr 2 bob@fixture.local: html issue'
vgate_assert 01 serial-contains 'gomail: hdr 3 Carol: report attached'
vgate_assert 01 serial-contains 'gomail: body 1 text/plain'
vgate_assert 01 serial-contains 'gomail: text line one of the gate body'
vgate_assert 01 serial-contains 'gomail: html-stripped 2'
vgate_assert 01 serial-contains 'gomail: text html hello fixture cost=now'
vgate_assert 01 serial-contains 'gomail: body 3 text/plain'
vgate_assert 01 serial-contains 'gomail: attach 3 report.pdf application/pdf'
vgate_assert 01 serial-contains 'gomail: saved /host/MAIL/report.pdf'
vgate_assert 01 serial-contains 'gomail: closed'
vgate_assert 01 serial-contains 'gomail: cache /host/MAIL/BOXES'
vgate_assert 01 serial-contains 'gomail: cache /host/MAIL/HDRS'
vgate_assert 01 serial-contains 'gomail: cache /host/MAIL/BODIES'
vgate_assert 01 serial-absent 'gomail: error'
vgate_assert 01 serial-absent 'gomail: refuse plaintext'
vgate_assert 01 serial-absent 'gomail: cache-fail'
# The credential itself never echoes — not from the file (there is no
# pass=), not from the store read, not from LOGIN.
vgate_assert 01 serial-absent 'gate-pass'
vgate_assert 01 serial-absent '[EXC] parking:'
# The cache really landed: the share holds the folders, the envelopes,
# and the bodies the wire just proved.
vgate_assert 01 share-contains MAIL/BOXES 'INBOX'
vgate_assert 01 share-contains MAIL/HDRS 'gate hello'
vgate_assert 01 share-contains MAIL/BODIES 'line one of the gate body'
# M208b: the attachment landed base64-decoded with an index row.
vgate_assert 01 share-contains MAIL/report.pdf '%PDF-1.4 gate report bytes'
vgate_assert 01 share-contains MAIL/ATTACH 'report.pdf'
# The wire half: the fixture transcript carries the exact tagged
# commands — a program that never ran cannot produce them.
vgate_assert 01 python-archive tools/gate/spec-support/go-mail.pyar assert-01-python-01

# --- Run 02: SMTP+TLS submit -------------------------------------------
#
# One multipart/mixed message: greeting -> EHLO -> AUTH PLAIN ->
# MAIL/RCPT -> dot-stuffed DATA carrying the plaintext part and the
# bounded COMPOSE.PDF attachment as canonical base64 -> 250 queued -> QUIT.
vgate_run 02 -- \
    --screen '$RUN_DIR/screen-02' \
    --via-virtio \
    --net '$RUN_DIR/cap02.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:465:relay --net-tcp-respond-relay 127.0.0.1:26465 \
    --script '$RUN_DIR/script-02.txt' --script-expect 'gomail: sent bytes=' --timeout 240

vgate_assert 02 serial-contains 'gomail: account /host/GOMAIL.TXT'
vgate_assert 02 serial-contains 'gomail: secret mail-gate'
vgate_assert 02 serial-contains 'gomail: dial 10.0.0.2 465 tls'
vgate_assert 02 serial-contains 'gomail: smtp ready'
vgate_assert 02 serial-contains 'gomail: mail gate@fixture.local'
vgate_assert 02 serial-contains 'gomail: rcpt alice@fixture.local'
vgate_assert 02 serial-contains 'gomail: sent bytes='
vgate_assert 02 serial-contains 'gomail: closed'
vgate_assert 02 serial-absent 'gomail: error'
vgate_assert 02 serial-absent 'gate-pass'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 python-archive tools/gate/spec-support/go-mail.pyar assert-02-python-01

# --- Run 03: plaintext without consent refuses by name -----------------
#
# GOMAIL.TXT carries no transport answer and the exec has no flag, so
# the request is plaintext and unconsented: the named refusal prints
# BEFORE any dial — no socket, no fixture traffic, no net config. The
# store read precedes the dial boundary, so 'gomail: secret mail-gate'
# lands first — the credential resolved even though the wire refused.
vgate_run 03 -- \
    --screen '$RUN_DIR/screen-03' \
    --via-virtio \
    --script '$RUN_DIR/script-03.txt' --script-expect 'gomail: refuse plaintext' --timeout 180

vgate_assert 03 serial-contains 'gomail: secret mail-gate'
vgate_assert 03 serial-contains 'gomail: refuse plaintext'
vgate_assert 03 serial-contains 'gomail: closed'
vgate_assert 03 serial-absent 'gomail: dial'
vgate_assert 03 serial-absent 'gomail: imap ready'
vgate_assert 03 serial-absent '[EXC] parking:'

# --- Run 04: the consent answer — --plain dials and fetches -------------
vgate_run 04 -- \
    --screen '$RUN_DIR/screen-04' \
    --via-virtio \
    --net '$RUN_DIR/cap04.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:143:relay --net-tcp-respond-relay 127.0.0.1:26143 \
    --script '$RUN_DIR/script-04.txt' --script-expect 'gomail: closed' --timeout 240

vgate_assert 04 serial-contains 'gomail: secret mail-gate'
vgate_assert 04 serial-contains 'gomail: dial 10.0.0.2 143 plain'
vgate_assert 04 serial-contains 'gomail: imap ready'
vgate_assert 04 serial-contains 'gomail: select INBOX exists=3'
vgate_assert 04 serial-contains 'gomail: text line one of the gate body'
vgate_assert 04 serial-contains 'gomail: closed'
vgate_assert 04 serial-absent 'gomail: refuse plaintext'
vgate_assert 04 serial-absent 'gomail: error'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 python-archive tools/gate/spec-support/go-mail.pyar assert-04-python-01

# --- Run 05: 'use Sent' — folder browsing over the real LIST ------------
#
# M193a: LIST paints the folders, `use` SELECTs the named one and writes
# the remembered selection + folder list into /host/MAIL/.
vgate_run 05 -- \
    --screen '$RUN_DIR/screen-05' \
    --via-virtio \
    --net '$RUN_DIR/cap05.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:993:relay --net-tcp-respond-relay 127.0.0.1:26993 \
    --script '$RUN_DIR/script-05.txt' --script-expect 'gomail: use Sent exists=3' --timeout 240

vgate_assert 05 serial-contains 'gomail: secret mail-gate'
vgate_assert 05 serial-contains 'gomail: dial 10.0.0.2 993 tls'
vgate_assert 05 serial-contains 'gomail: imap ready'
vgate_assert 05 serial-contains 'gomail: box INBOX'
vgate_assert 05 serial-contains 'gomail: box Sent'
vgate_assert 05 serial-contains 'gomail: use Sent exists=3'
vgate_assert 05 serial-contains 'gomail: cache /host/MAIL/BOXES'
vgate_assert 05 serial-contains 'gomail: cache /host/MAIL/USE'
vgate_assert 05 serial-contains 'gomail: closed'
vgate_assert 05 serial-absent 'gomail: error'
vgate_assert 05 serial-absent 'gomail: refuse'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 share-contains MAIL/USE 'Sent'
vgate_assert 05 share-contains MAIL/BOXES 'Sent'
vgate_assert 05 python-archive tools/gate/spec-support/go-mail.pyar assert-05-python-01

# --- Run 06: 'use Lists' — no fake folders ------------------------------
#
# The seeded BOXES remembers 'Lists' but the wire LIST does not: `use`
# validates over the REAL LIST, so the name refuses by name and no
# SELECT is ever sent.
vgate_run 06 -- \
    --screen '$RUN_DIR/screen-06' \
    --via-virtio \
    --net '$RUN_DIR/cap06.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:993:relay --net-tcp-respond-relay 127.0.0.1:26993 \
    --script '$RUN_DIR/script-06.txt' --script-expect 'gomail: refuse use Lists' --timeout 240

vgate_assert 06 serial-contains 'gomail: secret mail-gate'
vgate_assert 06 serial-contains 'gomail: box INBOX'
vgate_assert 06 serial-contains 'gomail: box Sent'
vgate_assert 06 serial-contains 'gomail: refuse use Lists'
vgate_assert 06 serial-contains 'gomail: closed'
vgate_assert 06 serial-absent 'gomail: use Lists'
vgate_assert 06 serial-absent 'gomail: error'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 python-archive tools/gate/spec-support/go-mail.pyar assert-06-python-01

# --- Run 07: 'search weekly' — seeded-cache header hit, no dial ----------
vgate_run 07 -- \
    --screen '$RUN_DIR/screen-07' \
    --via-virtio \
    --script '$RUN_DIR/script-07.txt' --script-expect 'gomail: search hits=1' --timeout 180

vgate_assert 07 serial-contains 'gomail: search weekly'
vgate_assert 07 serial-contains 'gomail: hit Lists 7 dana@fixture.local: weekly digest'
vgate_assert 07 serial-contains 'gomail: search hits=1'
vgate_assert 07 serial-contains 'gomail: closed'
vgate_assert 07 serial-absent 'gomail: dial'
vgate_assert 07 serial-absent 'gomail: error'
vgate_assert 07 serial-absent '[EXC] parking:'

# --- Run 08: 'search orchid' — seeded-cache body hit, no dial ------------
vgate_run 08 -- \
    --screen '$RUN_DIR/screen-08' \
    --via-virtio \
    --script '$RUN_DIR/script-08.txt' --script-expect 'gomail: search hits=1' --timeout 180

vgate_assert 08 serial-contains 'gomail: hit Lists 9 (body)'
vgate_assert 08 serial-contains 'gomail: search hits=1'
vgate_assert 08 serial-contains 'gomail: closed'
vgate_assert 08 serial-absent 'gomail: dial'
vgate_assert 08 serial-absent 'gomail: error'
vgate_assert 08 serial-absent '[EXC] parking:'

# --- Run 09: cache-miss fetch — offline names itself, never fabricates ---
#
# --tls asks for the wire with no net configured: the dial fails, the
# offline leg paints the remembered folders + INBOX envelopes, then
# 'gomail: cache-miss INBOX 9' names the miss — no 'gomail: body 9' is
# ever invented.
vgate_run 09 -- \
    --screen '$RUN_DIR/screen-09' \
    --via-virtio \
    --script '$RUN_DIR/script-09.txt' --script-expect 'gomail: cache-miss INBOX 9' --timeout 180

vgate_assert 09 serial-contains 'gomail: offline fetch INBOX'
vgate_assert 09 serial-contains 'gomail: box INBOX'
vgate_assert 09 serial-contains 'gomail: box Sent'
vgate_assert 09 serial-contains 'gomail: hdr 1 Alice: gate hello'
vgate_assert 09 serial-contains 'gomail: cache-miss INBOX 9'
vgate_assert 09 serial-contains 'gomail: closed'
vgate_assert 09 serial-absent 'gomail: dial'
vgate_assert 09 serial-absent 'gomail: body 9'
vgate_assert 09 serial-absent 'gomail: hdr 9'
vgate_assert 09 serial-absent 'gomail: error'
vgate_assert 09 serial-absent '[EXC] parking:'

# --- Run 10: offline read — a remembered body paints offline --------------
vgate_run 10 -- \
    --screen '$RUN_DIR/screen-10' \
    --via-virtio \
    --script '$RUN_DIR/script-10.txt' --script-expect 'gomail: closed' --timeout 180

vgate_assert 10 serial-contains 'gomail: offline read INBOX 1'
vgate_assert 10 serial-contains 'gomail: body 1 text/plain'
vgate_assert 10 serial-contains 'gomail: text line one of the gate body'
vgate_assert 10 serial-contains 'gomail: closed'

# --- Runs 11-13 (M196b #3379): the credential legs ---------------------
#
# Every dial above already proved the store row works ('gomail: secret
# mail-gate' + the wire's own LOGIN/AUTH bytes — the fixture account
# carries no pass=). These three legs name the three refusal shapes:
# run 11's GOMAIL-PLAIN.TXT still carries a plaintext pass= row and the
# file refuses by name before any dial; run 12's --pass argv refuses the
# same way (a password never rides the command line — the flag is
# recognized only so the refusal can name it); run 13 steers the lookup
# at mail-ghost via --user, which nothing provisioned, so the named
# secret_not_found refusal lands before any socket opens.
vgate_file script-11.txt <<'EOF'
exec GOMAIL.ELF --account /host/GOMAIL-PLAIN.TXT --tls fetch INBOX
EOF

vgate_run 11 -- \
    --screen '$RUN_DIR/screen-11' \
    --via-virtio \
    --script '$RUN_DIR/script-11.txt' --script-expect 'gomail: refuse pass /host/GOMAIL-PLAIN.TXT' --timeout 180

vgate_assert 11 serial-contains 'gomail: refuse pass /host/GOMAIL-PLAIN.TXT'
vgate_assert 11 serial-contains 'gomail: closed'
# No account line prints for a refused file, no socket opens, and the
# seeded value never echoes — the refusal names the row, not the secret.
vgate_assert 11 serial-absent 'gomail: account'
vgate_assert 11 serial-absent 'gomail: dial'
vgate_assert 11 serial-absent 'gomail: login'
vgate_assert 11 serial-absent 'gate-pass'
vgate_assert 11 serial-absent '[EXC] parking:'

vgate_file script-12.txt <<'EOF'
exec GOMAIL.ELF --pass argv-pass --tls fetch INBOX
EOF

vgate_run 12 -- \
    --screen '$RUN_DIR/screen-12' \
    --via-virtio \
    --script '$RUN_DIR/script-12.txt' --script-expect 'gomail: refuse pass argv' --timeout 180

vgate_assert 12 serial-contains 'gomail: refuse pass argv'
vgate_assert 12 serial-contains 'gomail: closed'
# The argv refusal lands before the file even loads.
vgate_assert 12 serial-absent 'gomail: account'
vgate_assert 12 serial-absent 'gomail: dial'
vgate_assert 12 serial-absent 'gomail: login'
vgate_assert 12 serial-absent 'gate-pass'
vgate_assert 12 serial-absent '[EXC] parking:'

vgate_file script-13.txt <<'EOF'
exec GOMAIL.ELF --tls --user ghost fetch INBOX
EOF

vgate_run 13 -- \
    --screen '$RUN_DIR/screen-13' \
    --via-virtio \
    --script '$RUN_DIR/script-13.txt' --script-expect 'gomail: refuse secret_not_found mail-ghost' --timeout 180

vgate_assert 13 serial-contains 'gomail: account /host/GOMAIL.TXT'
vgate_assert 13 serial-contains 'gomail: refuse secret_not_found mail-ghost'
vgate_assert 13 serial-contains 'gomail: closed'
vgate_assert 13 serial-absent 'gomail: dial'
vgate_assert 13 serial-absent 'gomail: login'
vgate_assert 13 serial-absent 'gate-pass'
vgate_assert 13 serial-absent '[EXC] parking:'

# --- Runs c1-c3 (M193d #3256): the chain's mail leg, K=3 ---------------
# The contact card's mail-them row execs `GOMAIL.ELF send --to
# grace@example.com` — the two-token --to form, no subject/body flags.
# Each leg drives that same verb shape at the SMTP+TLS fixture (the
# --tls flag stands in for the account file's transport row, which the
# spec's GOMAIL.TXT deliberately lacks): 'gomail: rcpt
# grace@example.com' is the argv's own echo and the transcript's
# RCPT TO:<grace@example.com> is the wire-level receipt. Three
# identical tagged runs is the K=3 acceptance — the same boot, three
# times, unchanged.
vgate_file script-c.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOMAIL.ELF --tls send --to grace@example.com
EOF

vgate_run c1 -- \
    --screen '$RUN_DIR/screen-c1' \
    --via-virtio \
    --net '$RUN_DIR/cap-c1.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:465:relay --net-tcp-respond-relay 127.0.0.1:26465 \
    --script '$RUN_DIR/script-c.txt' --script-expect 'gomail: sent bytes=' --timeout 240

vgate_assert c1 serial-contains 'gomail: account /host/GOMAIL.TXT'
vgate_assert c1 serial-contains 'gomail: dial 10.0.0.2 465 tls'
vgate_assert c1 serial-contains 'gomail: smtp ready'
vgate_assert c1 serial-contains 'gomail: mail gate@fixture.local'
vgate_assert c1 serial-contains 'gomail: rcpt grace@example.com'
vgate_assert c1 serial-contains 'gomail: sent bytes='
vgate_assert c1 serial-contains 'gomail: closed'
vgate_assert c1 serial-absent 'gomail: error'
vgate_assert c1 serial-absent 'gomail: refuse'
vgate_assert c1 serial-absent '[EXC] parking:'
vgate_assert c1 python-archive tools/gate/spec-support/go-mail.pyar assert-c1-python-01

vgate_run c2 -- \
    --screen '$RUN_DIR/screen-c2' \
    --via-virtio \
    --net '$RUN_DIR/cap-c2.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:465:relay --net-tcp-respond-relay 127.0.0.1:26465 \
    --script '$RUN_DIR/script-c.txt' --script-expect 'gomail: sent bytes=' --timeout 240

vgate_assert c2 serial-contains 'gomail: account /host/GOMAIL.TXT'
vgate_assert c2 serial-contains 'gomail: dial 10.0.0.2 465 tls'
vgate_assert c2 serial-contains 'gomail: smtp ready'
vgate_assert c2 serial-contains 'gomail: mail gate@fixture.local'
vgate_assert c2 serial-contains 'gomail: rcpt grace@example.com'
vgate_assert c2 serial-contains 'gomail: sent bytes='
vgate_assert c2 serial-contains 'gomail: closed'
vgate_assert c2 serial-absent 'gomail: error'
vgate_assert c2 serial-absent 'gomail: refuse'
vgate_assert c2 serial-absent '[EXC] parking:'
vgate_assert c2 python-archive tools/gate/spec-support/go-mail.pyar assert-c2-python-01

vgate_run c3 -- \
    --screen '$RUN_DIR/screen-c3' \
    --via-virtio \
    --net '$RUN_DIR/cap-c3.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:465:relay --net-tcp-respond-relay 127.0.0.1:26465 \
    --script '$RUN_DIR/script-c.txt' --script-expect 'gomail: sent bytes=' --timeout 240

vgate_assert c3 serial-contains 'gomail: account /host/GOMAIL.TXT'
vgate_assert c3 serial-contains 'gomail: dial 10.0.0.2 465 tls'
vgate_assert c3 serial-contains 'gomail: smtp ready'
vgate_assert c3 serial-contains 'gomail: mail gate@fixture.local'
vgate_assert c3 serial-contains 'gomail: rcpt grace@example.com'
vgate_assert c3 serial-contains 'gomail: sent bytes='
vgate_assert c3 serial-contains 'gomail: closed'
vgate_assert c3 serial-absent 'gomail: error'
vgate_assert c3 serial-absent 'gomail: refuse'
vgate_assert c3 serial-absent '[EXC] parking:'
vgate_assert c3 python-archive tools/gate/spec-support/go-mail.pyar assert-c3-python-01

# --- Runs w1-w3 (M208a #3822): the window legs, K=3 ---------------------
#
# A bare `exec GOMAIL.ELF` — the dock/launcher's argv shape — opens the
# tabapp window under a live GOTABWM seat. Each leg first clears the
# cache's remembered box + corpus so the open is deterministic: no USE
# means resolveBox's INBOX default, no HDRS/BODIES means the pane's
# evidence can only come from THIS leg's fetch. The chord batch is just
# 'f,f' — the pane nav letters/arrows stay app-side (the seat's chord
# palette claims some of them, so the leg proves the model through the
# keys that always reach): the first Fetch runs the existing fetch path
# and the fixture's envelopes land as the pane's new rows — "the new
# mail" the leg proves; the second reads seq 1's body through the same
# path and the message pane renders it on reload. GOMAIL-TLS.TXT is
# cloned over GOMAIL.TXT in each leg's own script (the shared file
# stays transport-less for run 03; the legs run LAST so the mutation
# reaches no CLI leg). SESSION.TABS is cleared so no stale session row
# re-execs a second GOMAIL tab mid-leg.
vgate_file script-w.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm GOMAIL.TXT
vf clone GOMAIL-TLS.TXT GOMAIL.TXT
vf rm MAIL/USE
vf rm MAIL/HDRS
vf rm MAIL/BODIES
wm
exec GOTABWM.ELF
EOF

vgate_file script2-w.txt <<'EOF'
dui focus 0
exec GOMAIL.ELF
EOF

vgate_run w1 -- \
    --screen '$RUN_DIR/screen-w1' \
    --via-virtio \
    --net '$RUN_DIR/cap-w1.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:993:relay --net-tcp-respond-relay 127.0.0.1:26993 \
    --script '$RUN_DIR/script-w.txt' \
    --script2 '$RUN_DIR/script2-w.txt' --script2-after 'gotabwm: mode live' \
    --input-chords 'f,f' \
    --input-chords-after 'gomail: window' --input-chords-delay 0.75 \
    --script-expect 'gomail: fetch done' --timeout 300

vgate_assert w1 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert w1 serial-contains 'gotabwm: mode live'
vgate_assert w1 serial-contains 'exec: loaded GOMAIL.ELF'
vgate_assert w1 serial-contains 'gomail: account /host/GOMAIL.TXT'
vgate_assert w1 serial-contains 'gomail: open id='
vgate_assert w1 serial-contains 'gomail: declare accepted'
vgate_assert w1 serial-contains 'gomail: box INBOX'
vgate_assert w1 serial-contains 'gomail: box Sent'
vgate_assert w1 serial-contains 'gomail: window'
vgate_assert w1 serial-contains 'gomail: fetch INBOX'
vgate_assert w1 serial-contains 'gomail: secret mail-gate'
vgate_assert w1 serial-contains 'gomail: dial 10.0.0.2 993 tls'
vgate_assert w1 serial-contains 'gomail: imap ready'
vgate_assert w1 serial-contains 'gomail: select INBOX exists=3'
vgate_assert w1 serial-contains 'gomail: hdr 1 Alice: gate hello'
vgate_assert w1 serial-contains 'gomail: hdr 3 Carol: report attached'
vgate_assert w1 serial-contains 'gomail: body 1 text/plain'
vgate_assert w1 serial-contains 'gomail: text line one of the gate body'
vgate_assert w1 serial-contains 'gomail: cache /host/MAIL/HDRS'
vgate_assert w1 serial-contains 'gomail: fetch done'
vgate_assert w1 serial-absent 'gomail: error'
vgate_assert w1 serial-absent 'gomail: refuse'
vgate_assert w1 serial-absent '[EXC] parking:'
# The fetched rows really landed on the share.
vgate_assert w1 share-contains MAIL/HDRS 'gate hello'
vgate_assert w1 python-archive tools/gate/spec-support/go-mail.pyar assert-w1-python-01

vgate_run w2 -- \
    --screen '$RUN_DIR/screen-w2' \
    --via-virtio \
    --net '$RUN_DIR/cap-w2.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:993:relay --net-tcp-respond-relay 127.0.0.1:26993 \
    --script '$RUN_DIR/script-w.txt' \
    --script2 '$RUN_DIR/script2-w.txt' --script2-after 'gotabwm: mode live' \
    --input-chords 'f,f' \
    --input-chords-after 'gomail: window' --input-chords-delay 0.75 \
    --script-expect 'gomail: fetch done' --timeout 300

vgate_assert w2 serial-contains 'gomail: open id='
vgate_assert w2 serial-contains 'gomail: window'
vgate_assert w2 serial-contains 'gomail: box INBOX'
vgate_assert w2 serial-contains 'gomail: fetch INBOX'
vgate_assert w2 serial-contains 'gomail: dial 10.0.0.2 993 tls'
vgate_assert w2 serial-contains 'gomail: select INBOX exists=3'
vgate_assert w2 serial-contains 'gomail: hdr 1 Alice: gate hello'
vgate_assert w2 serial-contains 'gomail: body 1 text/plain'
vgate_assert w2 serial-contains 'gomail: text line one of the gate body'
vgate_assert w2 serial-contains 'gomail: fetch done'
vgate_assert w2 serial-absent 'gomail: error'
vgate_assert w2 serial-absent 'gomail: refuse'
vgate_assert w2 serial-absent '[EXC] parking:'
vgate_assert w2 python-archive tools/gate/spec-support/go-mail.pyar assert-w2-python-01

vgate_run w3 -- \
    --screen '$RUN_DIR/screen-w3' \
    --via-virtio \
    --net '$RUN_DIR/cap-w3.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:993:relay --net-tcp-respond-relay 127.0.0.1:26993 \
    --script '$RUN_DIR/script-w.txt' \
    --script2 '$RUN_DIR/script2-w.txt' --script2-after 'gotabwm: mode live' \
    --input-chords 'f,f' \
    --input-chords-after 'gomail: window' --input-chords-delay 0.75 \
    --script-expect 'gomail: fetch done' --timeout 300

vgate_assert w3 serial-contains 'gomail: open id='
vgate_assert w3 serial-contains 'gomail: window'
vgate_assert w3 serial-contains 'gomail: box INBOX'
vgate_assert w3 serial-contains 'gomail: fetch INBOX'
vgate_assert w3 serial-contains 'gomail: dial 10.0.0.2 993 tls'
vgate_assert w3 serial-contains 'gomail: select INBOX exists=3'
vgate_assert w3 serial-contains 'gomail: hdr 1 Alice: gate hello'
vgate_assert w3 serial-contains 'gomail: body 1 text/plain'
vgate_assert w3 serial-contains 'gomail: text line one of the gate body'
vgate_assert w3 serial-contains 'gomail: fetch done'
vgate_assert w3 serial-absent 'gomail: error'
vgate_assert w3 serial-absent 'gomail: refuse'
vgate_assert w3 serial-absent '[EXC] parking:'
vgate_assert w3 python-archive tools/gate/spec-support/go-mail.pyar assert-w3-python-01

# --- Runs m1-m3 (M208b #3823): compose/send + attachment hand-off, K=3 --
#
# Each leg boots the seat, opens the window, and types a whole message
# through the compose pane: 'c' opens it, the To/Subject/Body fields
# fill in order (Tab walks the ring), Ctrl-S submits through the same
# runSend path the verb drives — the fixture's RCPT TO:<Postmaster> is the
# wire receipt. 'q' then quits the window so the console is free again.
# script3 runs the four attachment legs in order: fetch Attach saves
# the three fixture parts under /host/MAIL (base64-decoded), `open`
# routes invite.ics to GOCLOCK's headless merge and card.vcf to
# GOFILES' contact face, and payload.bin refuses by type — saved,
# never executed. The leg's own script clears ATTACH, the saved names,
# and GOCLOCK.ALARM first so all three runs are byte-identical.
# exec spawns async (the shell does not wait), so each leg runs under
# `&` and the following `fg` lines hold it: one fg waits up to ~5 ticks
# on the latest background job, so the run of fgs gives the fetch its
# whole window before the opens read MAIL/ATTACH — without the wait
# the opens race the fetch and refuse on the missing index. The opened
# handlers are grandchildren — fg waits only for the gomail job that
# spawned them — so the leg's --script-expect-tail holds the VM 30 s
# past the payload.bin refuse marker: GOFILES.ELF streams 3.5 MiB and
# Go-inits before its contact markers print, which the default 1.5 s
# tail cut off (#3858).
vgate_file script-m.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm GOMAIL.TXT
vf clone GOMAIL-TLS.TXT GOMAIL.TXT
vf rm MAIL/USE
vf rm MAIL/ATTACH
vf rm MAIL/invite.ics
vf rm MAIL/card.vcf
vf rm MAIL/payload.bin
vf rm GOCLOCK.ALARM
wm
exec GOTABWM.ELF
EOF

vgate_file script2-m.txt <<'EOF'
dui focus 0
exec GOMAIL.ELF
EOF

vgate_file script3-m.txt <<'EOF'
exec GOMAIL.ELF --tls fetch Attach 1 2 3 &
fg
fg
fg
fg
fg
fg
fg
fg
fg
fg
fg
fg
fg
fg
fg
fg
fg
fg
fg
fg
exec GOMAIL.ELF open invite.ics &
fg
fg
fg
fg
fg
fg
fg
fg
exec GOMAIL.ELF open card.vcf &
fg
fg
fg
fg
fg
fg
fg
fg
exec GOMAIL.ELF open payload.bin
EOF

vgate_run m1 -- \
    --screen '$RUN_DIR/screen-m1' \
    --via-virtio \
    --net '$RUN_DIR/cap-m1.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:993:relay --net-tcp-respond-relay 127.0.0.1:26993 \
    --net-tcp-respond 10.0.0.2:465:relay --net-tcp-respond-relay 127.0.0.1:26465 \
    --script '$RUN_DIR/script-m.txt' \
    --script2 '$RUN_DIR/script2-m.txt' --script2-after 'gotabwm: mode live' \
    --input-chords 'c,P,o,s,t,m,a,s,t,e,r,tab,g,a,t,e,space,s,y,n,c,tab,g,a,t,e,space,m,a,i,l,ctrl-s,q' \
    --input-chords-after 'gomail: window' \
    --script3 '$RUN_DIR/script3-m.txt' --script3-after 'gomail: closed' \
    --script-expect 'gomail: refuse open payload.bin application/octet-stream' --script-expect-tail 30 --timeout 300

vgate_assert m1 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert m1 serial-contains 'gotabwm: mode live'
vgate_assert m1 serial-contains 'gomail: open id='
vgate_assert m1 serial-contains 'gomail: window'
# The compose pane typed, submitted and named itself.
vgate_assert m1 serial-contains 'gomail: compose'
vgate_assert m1 serial-contains 'gomail: smtp ready'
vgate_assert m1 serial-contains 'gomail: mail gate@fixture.local'
vgate_assert m1 serial-contains 'gomail: rcpt Postmaster'
vgate_assert m1 serial-contains 'gomail: sent bytes='
vgate_assert m1 serial-contains 'gomail: compose sent'
# The fetch proved the Attach box and saved all three parts.
vgate_assert m1 serial-contains 'gomail: box Attach'
vgate_assert m1 serial-contains 'gomail: select Attach exists=3'
vgate_assert m1 serial-contains 'gomail: attach 1 invite.ics text/calendar'
vgate_assert m1 serial-contains 'gomail: attach 2 card.vcf text/vcard'
vgate_assert m1 serial-contains 'gomail: attach 3 payload.bin application/octet-stream'
vgate_assert m1 serial-contains 'gomail: saved /host/MAIL/invite.ics'
vgate_assert m1 serial-contains 'gomail: saved /host/MAIL/card.vcf'
vgate_assert m1 serial-contains 'gomail: saved /host/MAIL/payload.bin'
# The opens= route: .ics -> GOCLOCK's merge markers, .vcf -> GOFILES'
# contact face, .bin -> named refusal and no exec.
vgate_assert m1 serial-contains 'gomail: open invite.ics handler=GOCLOCK.ELF'
vgate_assert m1 serial-contains 'goclock: import 09:00 weekly Mail sync'
vgate_assert m1 serial-contains 'goclock: import done added=1 refused=0'
vgate_assert m1 serial-contains 'gomail: open card.vcf handler=GOFILES.ELF'
vgate_assert m1 serial-contains 'gofiles: quicklook card.vcf kind=contact'
vgate_assert m1 serial-contains 'gofiles: contact fn=Grace Hopper'
vgate_assert m1 serial-contains 'gofiles: contact done cards=1'
vgate_assert m1 serial-contains 'gomail: refuse open payload.bin application/octet-stream'
vgate_assert m1 serial-absent 'gomail: error'
vgate_assert m1 serial-absent 'gomail: attach-fail'
vgate_assert m1 serial-absent 'gofiles: contact refused'
vgate_assert m1 serial-absent '[EXC] parking:'
# The saved payloads really landed, decoded — never the wire's b64.
vgate_assert m1 share-contains MAIL/invite.ics 'BEGIN:VCALENDAR'
vgate_assert m1 share-contains MAIL/invite.ics 'SUMMARY:Mail sync'
vgate_assert m1 share-contains MAIL/invite.ics 'DTSTART;TZID=America/New_York:20300304T090000'
vgate_assert m1 share-contains MAIL/invite.ics 'RRULE:FREQ=WEEKLY;BYDAY=MO'
vgate_assert m1 share-contains MAIL/card.vcf 'FN:Grace Hopper'
vgate_assert m1 share-contains MAIL/payload.bin 'payload-not-a-program'
vgate_assert m1 share-contains MAIL/ATTACH 'invite.ics'
vgate_assert m1 python-archive tools/gate/spec-support/go-mail.pyar assert-m1-python-01

vgate_run m2 -- \
    --screen '$RUN_DIR/screen-m2' \
    --via-virtio \
    --net '$RUN_DIR/cap-m2.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:993:relay --net-tcp-respond-relay 127.0.0.1:26993 \
    --net-tcp-respond 10.0.0.2:465:relay --net-tcp-respond-relay 127.0.0.1:26465 \
    --script '$RUN_DIR/script-m.txt' \
    --script2 '$RUN_DIR/script2-m.txt' --script2-after 'gotabwm: mode live' \
    --input-chords 'c,P,o,s,t,m,a,s,t,e,r,tab,g,a,t,e,space,s,y,n,c,tab,g,a,t,e,space,m,a,i,l,ctrl-s,q' \
    --input-chords-after 'gomail: window' \
    --script3 '$RUN_DIR/script3-m.txt' --script3-after 'gomail: closed' \
    --script-expect 'gomail: refuse open payload.bin application/octet-stream' --script-expect-tail 30 --timeout 300

vgate_assert m2 serial-contains 'gomail: window'
vgate_assert m2 serial-contains 'gomail: compose'
vgate_assert m2 serial-contains 'gomail: rcpt Postmaster'
vgate_assert m2 serial-contains 'gomail: sent bytes='
vgate_assert m2 serial-contains 'gomail: select Attach exists=3'
vgate_assert m2 serial-contains 'gomail: saved /host/MAIL/invite.ics'
vgate_assert m2 serial-contains 'gomail: saved /host/MAIL/card.vcf'
vgate_assert m2 serial-contains 'gomail: saved /host/MAIL/payload.bin'
vgate_assert m2 serial-contains 'gomail: open invite.ics handler=GOCLOCK.ELF'
vgate_assert m2 serial-contains 'goclock: import 09:00 weekly Mail sync'
vgate_assert m2 serial-contains 'goclock: import done added=1 refused=0'
vgate_assert m2 serial-contains 'gomail: open card.vcf handler=GOFILES.ELF'
vgate_assert m2 serial-contains 'gofiles: contact fn=Grace Hopper'
vgate_assert m2 serial-contains 'gofiles: contact done cards=1'
vgate_assert m2 serial-contains 'gomail: refuse open payload.bin application/octet-stream'
vgate_assert m2 serial-absent 'gomail: error'
vgate_assert m2 serial-absent 'gomail: attach-fail'
vgate_assert m2 serial-absent '[EXC] parking:'
vgate_assert m2 python-archive tools/gate/spec-support/go-mail.pyar assert-m2-python-01

vgate_run m3 -- \
    --screen '$RUN_DIR/screen-m3' \
    --via-virtio \
    --net '$RUN_DIR/cap-m3.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:993:relay --net-tcp-respond-relay 127.0.0.1:26993 \
    --net-tcp-respond 10.0.0.2:465:relay --net-tcp-respond-relay 127.0.0.1:26465 \
    --script '$RUN_DIR/script-m.txt' \
    --script2 '$RUN_DIR/script2-m.txt' --script2-after 'gotabwm: mode live' \
    --input-chords 'c,P,o,s,t,m,a,s,t,e,r,tab,g,a,t,e,space,s,y,n,c,tab,g,a,t,e,space,m,a,i,l,ctrl-s,q' \
    --input-chords-after 'gomail: window' \
    --script3 '$RUN_DIR/script3-m.txt' --script3-after 'gomail: closed' \
    --script-expect 'gomail: refuse open payload.bin application/octet-stream' --script-expect-tail 30 --timeout 300

vgate_assert m3 serial-contains 'gomail: window'
vgate_assert m3 serial-contains 'gomail: compose'
vgate_assert m3 serial-contains 'gomail: rcpt Postmaster'
vgate_assert m3 serial-contains 'gomail: sent bytes='
vgate_assert m3 serial-contains 'gomail: select Attach exists=3'
vgate_assert m3 serial-contains 'gomail: saved /host/MAIL/invite.ics'
vgate_assert m3 serial-contains 'gomail: saved /host/MAIL/card.vcf'
vgate_assert m3 serial-contains 'gomail: saved /host/MAIL/payload.bin'
vgate_assert m3 serial-contains 'gomail: open invite.ics handler=GOCLOCK.ELF'
vgate_assert m3 serial-contains 'goclock: import 09:00 weekly Mail sync'
vgate_assert m3 serial-contains 'goclock: import done added=1 refused=0'
vgate_assert m3 serial-contains 'gomail: open card.vcf handler=GOFILES.ELF'
vgate_assert m3 serial-contains 'gofiles: contact fn=Grace Hopper'
vgate_assert m3 serial-contains 'gofiles: contact done cards=1'
vgate_assert m3 serial-contains 'gomail: refuse open payload.bin application/octet-stream'
vgate_assert m3 serial-absent 'gomail: error'
vgate_assert m3 serial-absent 'gomail: attach-fail'
vgate_assert m3 serial-absent '[EXC] parking:'
vgate_assert m3 python-archive tools/gate/spec-support/go-mail.pyar assert-m3-python-01

# --- Runs a1-a3 (M227a #4118): the mail actions engine -------------------
#
# a1 composes a reply and a forward from the fixture's real envelope and
# decoded body: In-Reply-To/References ride the SMTP wire and the quoted
# original is in DATA. a2 walks every mutation verb in fixture order:
# flag, copy, APPEND, MOVE-capable move, move-to-Trash delete, and a
# permanent UIDPLUS expunge behind --confirm. Cache-drop markers are the
# coherence contract after mutation. a3 uses the plaintext fixture (which
# advertises neither MOVE nor UIDPLUS): move and permanent delete refuse
# by capability after the probe and before any mutating UID command.
vgate_file script-a1.txt <<'EOS'
net ip 10.0.0.1
net arp 10.0.0.2
vf rm GOMAIL.TXT
vf clone GOMAIL-TLS.TXT GOMAIL.TXT
exec GOMAIL.ELF --tls reply-all INBOX 1 --body gate-reply &
fg
fg
fg
fg
fg
fg
fg
fg
fg
fg
exec GOMAIL.ELF --tls forward INBOX 1 --to=Postmaster --body gate-forward &
fg
fg
fg
fg
fg
fg
fg
fg
fg
fg
EOS

vgate_run a1 -- \
    --screen '$RUN_DIR/screen-a1' \
    --via-virtio \
    --net '$RUN_DIR/cap-a1.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:993:relay --net-tcp-respond-relay 127.0.0.1:26993 \
    --net-tcp-respond 10.0.0.2:465:relay --net-tcp-respond-relay 127.0.0.1:26465 \
    --script '$RUN_DIR/script-a1.txt' --script-expect 'gomail: forward 1 to=Postmaster' --timeout 300

vgate_assert a1 serial-contains 'gomail: select INBOX exists=3'
vgate_assert a1 serial-contains 'gomail: reply-all 1 to=alice@fixture.local,carol@fixture.local'
vgate_assert a1 serial-contains 'gomail: rcpt alice@fixture.local'
vgate_assert a1 serial-contains 'gomail: rcpt carol@fixture.local'
vgate_assert a1 serial-contains 'gomail: sent bytes='
vgate_assert a1 serial-contains 'gomail: forward 1 to=Postmaster'
vgate_assert a1 serial-contains 'gomail: rcpt Postmaster'
vgate_assert a1 serial-absent 'gomail: error'
vgate_assert a1 serial-absent 'gomail: refuse'
vgate_assert a1 serial-absent '[EXC] parking:'
vgate_assert a1 python-archive tools/gate/spec-support/go-mail.pyar assert-a1-python-01

vgate_file script-a2.txt <<'EOS'
net ip 10.0.0.1
net arp 10.0.0.2
vf rm GOMAIL.TXT
vf clone GOMAIL-TLS.TXT GOMAIL.TXT
exec GOMAIL.ELF --tls flag INBOX 1 +seen &
fg
fg
fg
fg
fg
fg
fg
fg
fg
fg
exec GOMAIL.ELF --tls copy INBOX 1 Sent &
fg
fg
fg
fg
fg
fg
fg
fg
fg
fg
exec GOMAIL.ELF --tls append Sent --to=carol@fixture.local --subject=gate-appended --body=appended-copy &
fg
fg
fg
fg
fg
fg
fg
fg
fg
fg
exec GOMAIL.ELF --tls move INBOX 1 Trash &
fg
fg
fg
fg
fg
fg
fg
fg
fg
fg
exec GOMAIL.ELF --tls delete INBOX 1 &
fg
fg
fg
fg
fg
fg
fg
fg
fg
fg
exec GOMAIL.ELF --tls --expunge --confirm delete INBOX 1 &
fg
fg
fg
fg
fg
fg
fg
fg
fg
fg
EOS

vgate_run a2 -- \
    --screen '$RUN_DIR/screen-a2' \
    --via-virtio \
    --net '$RUN_DIR/cap-a2.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:993:relay --net-tcp-respond-relay 127.0.0.1:26993 \
    --script '$RUN_DIR/script-a2.txt' --script-expect 'gomail: delete 1 expunge' --timeout 300

vgate_assert a2 serial-contains 'gomail: flag 1 +seen'
vgate_assert a2 serial-contains 'gomail: copy 1 Sent'
vgate_assert a2 serial-contains 'gomail: append Sent bytes='
vgate_assert a2 serial-contains 'gomail: move 1 Trash'
vgate_assert a2 serial-contains 'gomail: delete 1 trash'
vgate_assert a2 serial-contains 'gomail: delete 1 expunge'
# Mutation coherence is explicit: destination and source cache memory is
# dropped rather than trusted across copy/append/move/delete renumbering.
vgate_assert a2 serial-contains 'gomail: cache-drop Sent'
vgate_assert a2 serial-contains 'gomail: cache-drop INBOX'
vgate_assert a2 serial-contains 'gomail: cache-drop Trash'
vgate_assert a2 serial-absent 'gomail: error'
vgate_assert a2 serial-absent 'gomail: refuse'
vgate_assert a2 serial-absent '[EXC] parking:'
vgate_assert a2 python-archive tools/gate/spec-support/go-mail.pyar assert-a2-python-01

# --- Runs b1-b3 (M227b #4119): the window acts, K=3 ---------------------
#
# Each leg fetches Sent in the window, replies to its first row through the
# action engine's real IMAP composition path, picks COMPOSE.PDF through the
# shared FilePicker, closes the compose pane, and quits with the draft still
# local. script3 then execs GOMAIL.ELF again: the draft restore marker must
# come from the bounded MAIL/DRAFT-1 file, not session memory. The second
# chord batch closes the restored draft and proves delete's in-window
# confirm is real: Enter alone would be the safe default No, so the batch
# tabs to Yes before Enter. Each repetition deletes the first visible Sent
# row; because the prior repetition removed one, the three runs act on the
# first three distinct fixture messages without depending on pane navigation
# chords.
vgate_file script-b.txt <<'EOS'
net ip 10.0.0.1
net arp 10.0.0.2
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm GOMAIL.TXT
vf clone GOMAIL-TLS.TXT GOMAIL.TXT
vf rm MAIL/USE
vf rm MAIL/HDRS
vf rm MAIL/BODIES
vf rm MAIL/DRAFT-1
vf rm MAIL/DRAFT-2
vf rm MAIL/DRAFT-3
vf rm MAIL/DRAFT-4
exec GOMAIL.ELF --tls use Sent
wm
exec GOTABWM.ELF
EOS

vgate_file script2-b.txt <<'EOS'
dui focus 0
exec GOMAIL.ELF
EOS

vgate_file script3-b.txt <<'EOS'
exec GOMAIL.ELF
EOS

vgate_run b1 -- \
    --screen '$RUN_DIR/screen-b1' \
    --via-virtio \
    --net '$RUN_DIR/cap-b1.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:993:relay --net-tcp-respond-relay 127.0.0.1:26993 \
    --script '$RUN_DIR/script-b.txt' \
    --script2 '$RUN_DIR/script2-b.txt' --script2-after 'gotabwm: mode live' \
    --input-chords 'up,f,f,r,ctrl-o,C,O,M,P,O,S,E,.,P,D,F,return,escape,q' \
    --input-chords-after 'gomail: window' --input-chords-delay 0.5 \
    --script3 '$RUN_DIR/script3-b.txt' --script3-after 'gomail: closed draft DRAFT-1' \
    --input-chords2 'up,escape,escape,escape,d,tab,return' \
    --input-chords2-after 'gomail: draft ready DRAFT-1' \
    --script-expect 'gomail: delete 1 trash' --timeout 300

vgate_assert b1 serial-contains 'gomail: window'
vgate_assert b1 serial-contains 'gomail: select Sent exists='
vgate_assert b1 serial-contains 'gomail: prefill reply 1 to=alice@fixture.local'
vgate_assert b1 serial-contains 'gomail: pick attach /host/COMPOSE.PDF'
vgate_assert b1 serial-contains 'gomail: draft save DRAFT-1'
vgate_assert b1 serial-contains 'gomail: closed'
vgate_assert b1 serial-contains 'gomail: draft restore DRAFT-1'
vgate_assert b1 serial-contains 'gomail: draft ready DRAFT-1'
vgate_assert b1 serial-contains 'gomail: confirm delete 1'
vgate_assert b1 serial-contains 'gomail: delete 1 trash'
vgate_assert b1 serial-contains 'gomail: cache-drop Sent'
vgate_assert b1 serial-contains 'gomail: cache-drop Trash'
vgate_assert b1 serial-absent 'gomail: error'
vgate_assert b1 serial-absent 'gomail: refuse'
vgate_assert b1 serial-absent '[EXC] parking:'
vgate_assert b1 share-contains MAIL/DRAFT-1 'GOMAIL-DRAFT v2'
vgate_assert b1 share-contains MAIL/DRAFT-1 'Re: gate hello'
vgate_assert b1 share-contains MAIL/DRAFT-1 '/host/COMPOSE.PDF'
vgate_assert b1 python-archive tools/gate/spec-support/go-mail.pyar assert-b1-python-01

vgate_run b2 -- \
    --screen '$RUN_DIR/screen-b2' \
    --via-virtio \
    --net '$RUN_DIR/cap-b2.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:993:relay --net-tcp-respond-relay 127.0.0.1:26993 \
    --script '$RUN_DIR/script-b.txt' \
    --script2 '$RUN_DIR/script2-b.txt' --script2-after 'gotabwm: mode live' \
    --input-chords 'up,f,f,r,ctrl-o,C,O,M,P,O,S,E,.,P,D,F,return,escape,q' \
    --input-chords-after 'gomail: window' --input-chords-delay 0.5 \
    --script3 '$RUN_DIR/script3-b.txt' --script3-after 'gomail: closed draft DRAFT-1' \
    --input-chords2 'up,escape,escape,escape,d,tab,return' \
    --input-chords2-after 'gomail: draft ready DRAFT-1' \
    --script-expect 'gomail: delete 1 trash' --timeout 300

vgate_assert b2 serial-contains 'gomail: prefill reply 1 to=bob@fixture.local'
vgate_assert b2 serial-contains 'gomail: pick attach /host/COMPOSE.PDF'
vgate_assert b2 serial-contains 'gomail: draft restore DRAFT-1'
vgate_assert b2 serial-contains 'gomail: confirm delete 1'
vgate_assert b2 serial-contains 'gomail: delete 1 trash'
vgate_assert b2 serial-absent 'gomail: error'
vgate_assert b2 serial-absent 'gomail: refuse'
vgate_assert b2 serial-absent '[EXC] parking:'
vgate_assert b2 share-contains MAIL/DRAFT-1 'GOMAIL-DRAFT v2'
vgate_assert b2 python-archive tools/gate/spec-support/go-mail.pyar assert-b2-python-01

vgate_run b3 -- \
    --screen '$RUN_DIR/screen-b3' \
    --via-virtio \
    --net '$RUN_DIR/cap-b3.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:993:relay --net-tcp-respond-relay 127.0.0.1:26993 \
    --script '$RUN_DIR/script-b.txt' \
    --script2 '$RUN_DIR/script2-b.txt' --script2-after 'gotabwm: mode live' \
    --input-chords 'up,f,f,r,ctrl-o,C,O,M,P,O,S,E,.,P,D,F,return,escape,q' \
    --input-chords-after 'gomail: window' --input-chords-delay 0.5 \
    --script3 '$RUN_DIR/script3-b.txt' --script3-after 'gomail: closed draft DRAFT-1' \
    --input-chords2 'up,escape,escape,escape,d,tab,return' \
    --input-chords2-after 'gomail: draft ready DRAFT-1' \
    --script-expect 'gomail: delete 1 trash' --timeout 300

vgate_assert b3 serial-contains 'gomail: prefill reply 1 to=carol@fixture.local'
vgate_assert b3 serial-contains 'gomail: pick attach /host/COMPOSE.PDF'
vgate_assert b3 serial-contains 'gomail: draft restore DRAFT-1'
vgate_assert b3 serial-contains 'gomail: confirm delete 1'
vgate_assert b3 serial-contains 'gomail: delete 1 trash'
vgate_assert b3 serial-absent 'gomail: error'
vgate_assert b3 serial-absent 'gomail: refuse'
vgate_assert b3 serial-absent '[EXC] parking:'
vgate_assert b3 share-contains MAIL/DRAFT-1 'GOMAIL-DRAFT v2'
vgate_assert b3 python-archive tools/gate/spec-support/go-mail.pyar assert-b3-python-01

vgate_file script-a3.txt <<'EOS'
net ip 10.0.0.1
net arp 10.0.0.2
vf rm GOMAIL.TXT
vf clone GOMAIL-NOTRANS.TXT GOMAIL.TXT
exec GOMAIL.ELF --plain move Sent 1 Trash &
fg
fg
fg
fg
fg
fg
fg
fg
fg
fg
exec GOMAIL.ELF --plain --expunge --confirm delete Sent 1 &
fg
fg
fg
fg
fg
fg
fg
fg
fg
fg
EOS

vgate_run a3 -- \
    --screen '$RUN_DIR/screen-a3' \
    --via-virtio \
    --net '$RUN_DIR/cap-a3.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:143:relay --net-tcp-respond-relay 127.0.0.1:26143 \
    --script '$RUN_DIR/script-a3.txt' --script-expect 'gomail: refuse expunge capability uidplus' --timeout 240

vgate_assert a3 serial-contains 'gomail: refuse move capability'
vgate_assert a3 serial-contains 'gomail: refuse expunge capability uidplus'
vgate_assert a3 serial-absent 'gomail: move 1 Trash'
vgate_assert a3 serial-absent 'gomail: delete 1 expunge'
vgate_assert a3 serial-absent '[EXC] parking:'
vgate_assert a3 python-archive tools/gate/spec-support/go-mail.pyar assert-a3-python-01

# --- Runs j1-j3 (M227d #4121): the comms journey, K=3 -------------------
#
# One boot walks the arc end to end. The window starts on Trash (the
# corpus the action legs deliberately leave there), fetches the first row, replies
# through the wire-proven prefill, picks COMPOSE.PDF in
# the shared FilePicker, and closes with the draft local. A fresh GOMAIL
# relaunch restores that DRAFT-1 file, Ctrl-S submits the reply with its
# attachment, and the original is moved to INBOX only after the move
# prompt's typed destination is accepted. script4 then runs the emailed
# weekly-TZID invite through the opens= hand-off: fetch Attach saves
# invite.ics, GOCLOCK imports it, the first row edits 09:00 -> 08:30, and
# export -> clear -> re-import -> export must produce byte-equal output
# whose canonical VCALENDAR still carries TZID/RRULE/EXDATE. Each journey
# consumes the first Trash row, so the three repetitions re-enter the same
# shape on the fixture's next original.
vgate_file script-j.txt <<'EOS'
net ip 10.0.0.1
net arp 10.0.0.2
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm GOMAIL.TXT
vf clone GOMAIL-TLS.TXT GOMAIL.TXT
vf rm MAIL/USE
vf rm MAIL/HDRS
vf rm MAIL/BODIES
vf rm MAIL/DRAFT-1
vf rm MAIL/DRAFT-2
vf rm MAIL/DRAFT-3
vf rm MAIL/DRAFT-4
vf rm MAIL/ATTACH
vf rm MAIL/invite.ics
vf rm GOCLOCK.ALARM
vf rm JOUT.ICS
vf rm JRT.ICS
exec GOMAIL.ELF --tls use Trash
wm
exec GOTABWM.ELF
EOS

vgate_file script2-j.txt <<'EOS'
dui focus 0
exec GOMAIL.ELF
EOS

vgate_file script3-j.txt <<'EOS'
sleep 2
exec GOMAIL.ELF
EOS

vgate_file script4-j.txt <<'EOS'
exec GOSH.ELF -c "source /host/JCHAIN.SH"
EOS

vgate_run j1 -- \
    --screen '$RUN_DIR/screen-j1' \
    --via-virtio \
    --net '$RUN_DIR/cap-j1.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:993:relay --net-tcp-respond-relay 127.0.0.1:26993 \
    --net-tcp-respond 10.0.0.2:465:relay --net-tcp-respond-relay 127.0.0.1:26465 \
    --script '$RUN_DIR/script-j.txt' \
    --script2 '$RUN_DIR/script2-j.txt' --script2-after 'gotabwm: mode live' \
    --input-chords 'up,f,f,r,tab,tab,j,o,u,r,n,e,y,ctrl-o,C,O,M,P,O,S,E,.,P,D,F,return,escape,q' \
    --input-chords-after 'gomail: window' --input-chords-delay 0.5 \
    --script3 '$RUN_DIR/script3-j.txt' --script3-after 'gomail: closed draft DRAFT-1' \
    --input-chords2 'ctrl-s,m' \
    --input-chords2-after 'gomail: draft ready DRAFT-1' \
    --input-string $'INBOX\n' --input-string-after 'gomail: move prompt 1' \
    --script4 '$RUN_DIR/script4-j.txt' --script4-after 'gomail: move 1 INBOX' \
    --script-expect 'j-comms-done' --timeout 300

vgate_assert j1 serial-contains 'gomail: use Trash exists=5'
vgate_assert j1 serial-contains 'gomail: window'
vgate_assert j1 serial-contains 'gomail: fetch Trash'
vgate_assert j1 serial-contains 'gomail: select Trash exists=5'
vgate_assert j1 serial-contains 'gomail: hdr 1 Alice: gate hello'
vgate_assert j1 serial-contains 'gomail: prefill reply 1 to=alice@fixture.local'
vgate_assert j1 serial-contains 'gomail: pick attach /host/COMPOSE.PDF'
vgate_assert j1 serial-contains 'gomail: draft save DRAFT-1'
vgate_assert j1 serial-contains 'gomail: closed draft DRAFT-1'
vgate_assert j1 serial-contains 'gomail: draft restore DRAFT-1'
vgate_assert j1 serial-contains 'gomail: draft ready DRAFT-1'
vgate_assert j1 serial-contains 'gomail: sent bytes='
vgate_assert j1 serial-contains 'gomail: compose sent'
vgate_assert j1 serial-contains 'gomail: move prompt 1'
vgate_assert j1 serial-contains 'gomail: move 1 INBOX'
vgate_assert j1 serial-contains 'gomail: cache-drop Trash'
vgate_assert j1 serial-contains 'gomail: cache-drop INBOX'
vgate_assert j1 serial-contains 'gomail: select Attach exists=3'
vgate_assert j1 serial-contains 'gomail: saved /host/MAIL/invite.ics'
vgate_assert j1 serial-contains 'gomail: open invite.ics handler=GOCLOCK.ELF'
vgate_assert j1 serial-contains 'goclock: import 09:00 weekly Mail sync'
vgate_assert j1 serial-contains 'goclock: alarm edited 08:30 weekly'
vgate_assert j1 serial-exact 'goclock: export done n=1 bound=32' 2
vgate_assert j1 serial-contains 'goclock: import 08:30 weekly Mail sync'
vgate_assert j1 serial-contains 'j-comms-done'
vgate_assert j1 serial-absent 'gomail: error'
vgate_assert j1 serial-absent 'gomail: refuse'
vgate_assert j1 serial-absent 'goclock: import refused'
vgate_assert j1 serial-absent 'goclock: export refused'
vgate_assert j1 serial-absent '[EXC] parking:'
vgate_assert j1 share-contains JOUT.ICS 'DTSTART;TZID=America/New_York:20300304T083000'
vgate_assert j1 share-contains JOUT.ICS 'RRULE:FREQ=WEEKLY;BYDAY=MO'
vgate_assert j1 share-contains JOUT.ICS 'EXDATE;TZID=America/New_York:20300311T090000'
vgate_assert j1 python-archive tools/gate/spec-support/go-mail.pyar assert-j1-python-01

vgate_run j2 -- \
    --screen '$RUN_DIR/screen-j2' \
    --via-virtio \
    --net '$RUN_DIR/cap-j2.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:993:relay --net-tcp-respond-relay 127.0.0.1:26993 \
    --net-tcp-respond 10.0.0.2:465:relay --net-tcp-respond-relay 127.0.0.1:26465 \
    --script '$RUN_DIR/script-j.txt' \
    --script2 '$RUN_DIR/script2-j.txt' --script2-after 'gotabwm: mode live' \
    --input-chords 'up,f,f,r,tab,tab,j,o,u,r,n,e,y,ctrl-o,C,O,M,P,O,S,E,.,P,D,F,return,escape,q' \
    --input-chords-after 'gomail: window' --input-chords-delay 0.5 \
    --script3 '$RUN_DIR/script3-j.txt' --script3-after 'gomail: closed draft DRAFT-1' \
    --input-chords2 'ctrl-s,m' \
    --input-chords2-after 'gomail: draft ready DRAFT-1' \
    --input-string $'INBOX\n' --input-string-after 'gomail: move prompt 1' \
    --script4 '$RUN_DIR/script4-j.txt' --script4-after 'gomail: move 1 INBOX' \
    --script-expect 'j-comms-done' --timeout 300

vgate_assert j2 serial-contains 'gomail: use Trash exists=4'
vgate_assert j2 serial-contains 'gomail: window'
vgate_assert j2 serial-contains 'gomail: fetch Trash'
vgate_assert j2 serial-contains 'gomail: select Trash exists=4'
vgate_assert j2 serial-contains 'gomail: hdr 1 bob@fixture.local: html issue'
vgate_assert j2 serial-contains 'gomail: prefill reply 1 to=bob@fixture.local'
vgate_assert j2 serial-contains 'gomail: pick attach /host/COMPOSE.PDF'
vgate_assert j2 serial-contains 'gomail: draft save DRAFT-1'
vgate_assert j2 serial-contains 'gomail: closed draft DRAFT-1'
vgate_assert j2 serial-contains 'gomail: draft restore DRAFT-1'
vgate_assert j2 serial-contains 'gomail: draft ready DRAFT-1'
vgate_assert j2 serial-contains 'gomail: sent bytes='
vgate_assert j2 serial-contains 'gomail: compose sent'
vgate_assert j2 serial-contains 'gomail: move prompt 1'
vgate_assert j2 serial-contains 'gomail: move 1 INBOX'
vgate_assert j2 serial-contains 'gomail: cache-drop Trash'
vgate_assert j2 serial-contains 'gomail: cache-drop INBOX'
vgate_assert j2 serial-contains 'gomail: select Attach exists=3'
vgate_assert j2 serial-contains 'gomail: saved /host/MAIL/invite.ics'
vgate_assert j2 serial-contains 'gomail: open invite.ics handler=GOCLOCK.ELF'
vgate_assert j2 serial-contains 'goclock: import 09:00 weekly Mail sync'
vgate_assert j2 serial-contains 'goclock: alarm edited 08:30 weekly'
vgate_assert j2 serial-exact 'goclock: export done n=1 bound=32' 2
vgate_assert j2 serial-contains 'goclock: import 08:30 weekly Mail sync'
vgate_assert j2 serial-contains 'j-comms-done'
vgate_assert j2 serial-absent 'gomail: error'
vgate_assert j2 serial-absent 'gomail: refuse'
vgate_assert j2 serial-absent 'goclock: import refused'
vgate_assert j2 serial-absent 'goclock: export refused'
vgate_assert j2 serial-absent '[EXC] parking:'
vgate_assert j2 share-contains JOUT.ICS 'DTSTART;TZID=America/New_York:20300304T083000'
vgate_assert j2 share-contains JOUT.ICS 'RRULE:FREQ=WEEKLY;BYDAY=MO'
vgate_assert j2 share-contains JOUT.ICS 'EXDATE;TZID=America/New_York:20300311T090000'
vgate_assert j2 python-archive tools/gate/spec-support/go-mail.pyar assert-j2-python-01

vgate_run j3 -- \
    --screen '$RUN_DIR/screen-j3' \
    --via-virtio \
    --net '$RUN_DIR/cap-j3.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:993:relay --net-tcp-respond-relay 127.0.0.1:26993 \
    --net-tcp-respond 10.0.0.2:465:relay --net-tcp-respond-relay 127.0.0.1:26465 \
    --script '$RUN_DIR/script-j.txt' \
    --script2 '$RUN_DIR/script2-j.txt' --script2-after 'gotabwm: mode live' \
    --input-chords 'up,f,f,r,tab,tab,j,o,u,r,n,e,y,ctrl-o,C,O,M,P,O,S,E,.,P,D,F,return,escape,q' \
    --input-chords-after 'gomail: window' --input-chords-delay 0.5 \
    --script3 '$RUN_DIR/script3-j.txt' --script3-after 'gomail: closed draft DRAFT-1' \
    --input-chords2 'ctrl-s,m' \
    --input-chords2-after 'gomail: draft ready DRAFT-1' \
    --input-string $'INBOX\n' --input-string-after 'gomail: move prompt 1' \
    --script4 '$RUN_DIR/script4-j.txt' --script4-after 'gomail: move 1 INBOX' \
    --script-expect 'j-comms-done' --timeout 300

vgate_assert j3 serial-contains 'gomail: use Trash exists=3'
vgate_assert j3 serial-contains 'gomail: window'
vgate_assert j3 serial-contains 'gomail: fetch Trash'
vgate_assert j3 serial-contains 'gomail: select Trash exists=3'
vgate_assert j3 serial-contains 'gomail: hdr 1 Alice: gate hello'
vgate_assert j3 serial-contains 'gomail: prefill reply 1 to=alice@fixture.local'
vgate_assert j3 serial-contains 'gomail: pick attach /host/COMPOSE.PDF'
vgate_assert j3 serial-contains 'gomail: draft save DRAFT-1'
vgate_assert j3 serial-contains 'gomail: closed draft DRAFT-1'
vgate_assert j3 serial-contains 'gomail: draft restore DRAFT-1'
vgate_assert j3 serial-contains 'gomail: draft ready DRAFT-1'
vgate_assert j3 serial-contains 'gomail: sent bytes='
vgate_assert j3 serial-contains 'gomail: compose sent'
vgate_assert j3 serial-contains 'gomail: move prompt 1'
vgate_assert j3 serial-contains 'gomail: move 1 INBOX'
vgate_assert j3 serial-contains 'gomail: cache-drop Trash'
vgate_assert j3 serial-contains 'gomail: cache-drop INBOX'
vgate_assert j3 serial-contains 'gomail: select Attach exists=3'
vgate_assert j3 serial-contains 'gomail: saved /host/MAIL/invite.ics'
vgate_assert j3 serial-contains 'gomail: open invite.ics handler=GOCLOCK.ELF'
vgate_assert j3 serial-contains 'goclock: import 09:00 weekly Mail sync'
vgate_assert j3 serial-contains 'goclock: alarm edited 08:30 weekly'
vgate_assert j3 serial-exact 'goclock: export done n=1 bound=32' 2
vgate_assert j3 serial-contains 'goclock: import 08:30 weekly Mail sync'
vgate_assert j3 serial-contains 'j-comms-done'
vgate_assert j3 serial-absent 'gomail: error'
vgate_assert j3 serial-absent 'gomail: refuse'
vgate_assert j3 serial-absent 'goclock: import refused'
vgate_assert j3 serial-absent 'goclock: export refused'
vgate_assert j3 serial-absent '[EXC] parking:'
vgate_assert j3 share-contains JOUT.ICS 'DTSTART;TZID=America/New_York:20300304T083000'
vgate_assert j3 share-contains JOUT.ICS 'RRULE:FREQ=WEEKLY;BYDAY=MO'
vgate_assert j3 share-contains JOUT.ICS 'EXDATE;TZID=America/New_York:20300311T090000'
vgate_assert j3 python-archive tools/gate/spec-support/go-mail.pyar assert-j3-python-01
