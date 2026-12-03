# FLINT host server — implementation spec

A standalone, cross-platform (Linux + macOS) **server** for FLINT, the
agent-native SCM designed in VirelaiOS **ADR 0049** and implemented in Go as
`FLINT.ELF` (`user/go/flint/`). This document is the spec for `flintd`, the
host-side counterpart of the future `FLINTD.ELF` daemon (ADR 0049 "Future
arcs: FLINT M1"). Where it says "the ADR" it means ADR 0049; where it says
"the Go implementation" it means `user/go/flint/` in the VirelaiOS
repository; "the client" means the `flint` binary in
[drawmeanelephant/flint-client](https://github.com/drawmeanelephant/flint-client)
(spec: `docs/flint-client-spec.md` there and in VirelaiOS, PR #2282).

**Read this with the reference material.** Copy into this repo:

- `docs/decisions/0049-flint-scm.md` → `docs/adr-0049.md` (normative)
- `docs/decisions/0044-agent-control-channel.md` → `docs/adr-0044.md`
  (protocol precedent)
- `user/go/flint/testdata/sig/` → `testdata/sig/` (Ed25519 vectors,
  verbatim)

The Go implementation stays the reference oracle for store semantics. The
in-guest daemon now lives at `user/go/flintd/`; guest and host endpoints are
intended to be interchangeable, but only when they implement the same pinned
wire revision. M218a records that the shared remote-content target is
upstream `flint-server` spec revision 4 (§2.0); the earlier M215
`blob_read`/`blob_write` lane in §2.5 is a transitional VirelaiOS extension,
not the rev-4 upstream content wire.

## 0. Identity and hard rules

- Binary name: `flintd`. Single static executable, **Zig 0.17.0**, no
  dependencies outside the Zig standard library.
- Targets (must compile and pass the full suite on each):
  `x86_64-linux`, `aarch64-linux`, `aarch64-macos`, `x86_64-macos`.
- **The server holds ADR 0049 stores.** Interior layout is the contract,
  byte-for-byte: `streams/<id>.json`, `streams/<id>.jsonl`. A store copied
  off the server must load in the client and in the guest implementation,
  and `flint verify`/`FLINT.ELF verify` must pass on it. The server never
  writes `ws/` (workspaces are per-host) or `keys/` (the server holds no
  secrets — it verifies signatures, it does not sign). The M215a
  amendment adds `blobs/<hex64>` and its `blobs.count` sibling (Atom and
  file bodies keyed by the M215b name-aware identity digests in ADR 0049
  §Store, with the M215a hash-only keys retained as read compatibility).
  M215c makes the lane transportable through the transitional
  `blob_read`/`blob_write` verbs in §2.5. M218a adopts upstream rev-4
  manifests/content-addressed blobs as the target wire (§2.0) without
  rewriting the existing lane.
- **Changes cross the wire as raw JSONL line bytes, verbatim.** The server
  never re-serializes a Change for transport; a pulled `.jsonl` written
  from those bytes is byte-identical to the pushed original, so canonical
  bytes and signatures are trivially preserved.
- Refusal names are the ADR/Go vocabulary (`stream_missing`,
  `stream_exists`, `stale_head`, `change_malformed`, `sig_invalid`,
  `store_too_large`, `stream_malformed`, `stream_torn`,
  `message_invalid`, `usage`, …). Wire additions are listed in §2.5 and
  nowhere else.
- No GPL-family code anywhere (VirelaiOS rule; carries over).

## 1. `flintd` CLI surface

| Verb | Notes |
|---|---|
| `flintd init --store=<dir>` | Create an empty store root (`<dir>/streams/`). Refuses `stream_exists` if already initialized. Prints `flintd: init ok store=<dir>`. |
| `flintd serve --store=<dir> [--listen=<addr:port>] [--stdio] [--auth-key=<file>] [--allow-author=<file>]` | Serve the store. Default listen `127.0.0.1:4748`. Prints `flintd: listening <addr>` (TCP) or `flintd: ready` (stdio). |

Store root resolution: `--store` flag → `FLINT_STORE` env →
`store_not_found` naming where it looked. **No walk-up** — a daemon does
not infer state from cwd. `serve` refuses `store_missing` when `<root>/streams/`
is absent.

Exit codes: `0` success, `1` refusal/error, `2` usage error. CLI refusals
print `flintd: refuse <name>`.

`--stdio` runs one protocol session on stdin/stdout. It exists so the same
protocol can be hung behind any byte-stream transport — a TCP socket on a
POSIX host today, the runner's `--net-tcp-connect-stream` agent channel
(ADR 0044) when `FLINTD.ELF` lands in-guest, an `ssh` forced-command, or a
test harness pipe.

## 2. Wire protocol — `FLINT-SYNC/1`

Newline-delimited JSON over an ordered byte stream. Each line is one
complete JSON object — a request or a response. The framing matches the
agent-channel precedent (ADR 0044: NDJSON on a single stream), so the
protocol is transport-agnostic.

### 2.0 Protocol revision and content migration (M218a)

`hello` responses may carry the additive non-negative integer `spec_rev`.
It is evidence about which upstream protocol-visible revision an endpoint
implemented, not a negotiation result and not a feature bitmap. Absence, a
non-integer value, or an out-of-range value is tolerated as `unannounced`;
`proto:"FLINT-SYNC/1"` remains the hard compatibility gate.

VirelaiOS adopts upstream `flint-server` revision 4 as the remote content
model. The pinned oracle is upstream commit
`492ec039c81213f495d33af6eeeda8f39cd09e07` with `SPECREV` `4`; upstream's
naming convention calls this `spec-r4`, although no such git tag had been
published when observed on 2026-12-02. The oracle input is under the VirelaiOS
Proprietary Source-Available License 1.0 (not GPL-family). Do not chase
newer upstream `main` unless a later card re-pins a newer spec revision.

Revision meaning relevant to this migration:

| peer evidence | compatibility meaning |
|---|---|
| absent or non-integer `spec_rev` | `unannounced`; use the `proto` gate and explicit unknown-op evidence, never inference |
| `spec_rev` 1 or 2 | pre-content history wire (rev 2 adds the `store_io` refusal vocabulary) |
| `spec_rev` 3 | history-only for content migration; rev 3 adds `deposit` but no content transfer |
| `spec_rev` 4 | upstream signed-manifest/content-addressed wire: `put_manifest`, `get_manifest`, `blob_put`, `blob_get`; `manifests/<stream>.jsonl` plus sharded `blobs/<2hex>/<62hex>`; `manifest_torn`, `blob_missing`, `blob_malformed`, and `change_too_large` refusals |

The in-guest `FLINTD.ELF` still announces `spec_rev=1`. That is a
truthful lower revision, not a feature bitmap: the daemon has implemented
the rev-4 signed-manifest/content ops as a transition surface, but it has
not implemented rev-2 `store_io` or rev-3 `deposit`, so it must not claim
the maximum upstream revision. Its M215 `blob_read`/`blob_write` verbs are
a VirelaiOS-private transition extension outside upstream numbering, so
the integer cannot describe them either. Clients therefore probe content
verbs explicitly and use `spec_rev` only as visible drift evidence.

Migration is additive and dual-read. Existing signed Changes, stream logs,
Atom tables, and `blobs/` entries are never rewritten for protocol
migration. M218b establishes the rev-4-shaped local inventory lane: each
commit or merge revision receives a signed complete manifest; regular files
use exact-byte SHA-256 ids under sharded `blobs/<2hex>/<62hex>`, while
unsupported and oversized entries are explicit null-blob rows. The legacy
M215 lane remains valid for semantic merge and guest-to-guest transfers
while M218c implements the upstream rev-4 wire. During the transition:

- a rev-3-or-older peer that answers `usage` for a legacy blob verb is a
  history-only peer; history may transfer, but content is unavailable;
- a rev-4 peer answering `usage` for `blob_read`/`blob_write` is not an
  empty-content peer — it is evidence that the private legacy Atom-body
  lane is unavailable there. The degradation must print
  `content=upstream-manifest` rather than being silent; when rev-4
  manifests/content did transfer in the same session, the degradation is
  limited to the legacy Atom lane rather than claiming the replica is
  contentless;
- an unknown or unannounced peer's `usage` refusal is printed as unknown-op
  degradation. No client may treat the resulting history-only replica as
  materializable content until the required bodies or rev-4 manifests are
  later fetched and verified.

### 2.1 Envelope

Request:

```json
{"op":"read","seq":7,"stream":"<uuid>","after":"<uuid>","limit":256}
```

Response:

```json
{"seq":7,"ok":true,"head":"<uuid>","changes":["<raw line>","<raw line>"],"more":false}
```

Refusal:

```json
{"seq":7,"ok":false,"refuse":"stale_head","detail":""}
```

- `seq` is a client-chosen u32 correlator echoed in the response. One
  request in flight per connection in v1 (no pipelining).
- `ok:true` responses carry verb-specific fields; `ok:false` responses
  carry exactly `refuse` (the ADR name) and `detail` (optional detail
  string, may be empty).
- Any line that is not a well-formed request object refuses `usage`.
  Lines larger than 4 MiB refuse `store_too_large`.
- Wire JSON is emitted with Go `encoding/json`-compatible escaping
  (`<`, `>`, `&`, U+2028/2029) — same rule as store files (client spec
  errata #4).

### 2.2 Verbs

| `op` | Request fields | Response fields | Refusals |
|---|---|---|---|
| `hello` | `proto` | `proto:"FLINT-SYNC/1"`, `server:"flintd"`, optional `spec_rev:<non-negative int>` | `proto_version` on mismatch; `auth_required` when `--auth-key` is set and no `auth` has succeeded |
| `auth` | `nonce`, `hmac` | `ok:true` | `auth_failed`; only present with `--auth-key` (§3.2) |
| `list` | — | `streams:[<record>, …]` | — |
| `heads` | — | `heads:{<id>:<head|null>, …}` | — |
| `open` | `stream` (id or name) | `record:<Stream>` | `stream_missing` |
| `read` | `stream`, `after` (optional change id), `limit` (optional, default 256, max 1024) | `record`, `head`, `changes:[<raw line>,…]`, `more` | `stream_missing`, `change_missing` (unknown `after`) |
| `create` | `record:<Stream>` | `ok:true` | `stream_exists`, `stream_malformed`, `stream_missing`/`change_missing` (bad `forked_from`) |
| `append` | `stream` (id), `expected_head` (nullable), `changes:[<raw line>,…]` | `head:<new head>` | `stream_missing`, `stale_head`, `change_malformed`, `sig_invalid`, `message_invalid`, `store_too_large`, `author_not_allowed` |
| `blob_write` | `key`, `hex` | `ok:true` | `blob_malformed`, `blob_too_large`, `store_too_large` |
| `blob_read` | `key` | `hex:<lowercase hex>` | `blob_missing`, `blob_malformed`, `blob_too_large`, `store_too_large` |
| `blob_put` | `id`, `hex` | `ok:true` | `blob_malformed`, `change_too_large`, `store_too_large` |
| `blob_get` | `id` | `hex:<lowercase hex>` | `blob_missing`, `blob_malformed`, `store_too_large` |
| `put_manifest` | `stream` (id or name), `lines:[<raw signed manifest line>,…]` | `stored:<count>` | `stream_missing`, `change_missing`, `change_malformed`, `sig_invalid`, `manifest_torn`, `author_not_allowed`, `store_too_large` |
| `get_manifest` | `stream` (id), `after` (nullable change id) | `lines:[<raw signed manifest line>,…]` | `stream_missing`, `change_missing`, `manifest_torn` |

`stream`/`after` fields take canonical lowercase UUID strings; `open` also
accepts a stream **name**.

### 2.3 `append` semantics — the ADR commit order, verbatim

For each batch `{expected_head, changes[]}` on stream `S`:

1. Re-read `S`'s Stream record (with the ADR roll-forward). If
   `record.head != expected_head` → `stale_head`. An empty batch is
   `change_malformed`.
2. Validate **all** Changes before appending any:
   - `ParseChange` each raw line → `change_malformed` (this covers JSON
     shape, `ops` presence, `ts > 0`, lowercase-hex sig, and sig_msg
     computability).
   - `c.stream == S.id` → else `change_malformed`.
   - Message ≤ 512 bytes valid UTF-8 → `message_invalid`.
   - Parent chain: `changes[0].parent == expected_head`, and each
     subsequent `parent` equals the previous Change's `id` → else
     `change_malformed`.
   - `VerifyChange` each Change (Ed25519, `c.author` key, canonical
     `sig_msg`) → `sig_invalid`. The server's only trust decision is the
     signature — plus the optional `--allow-author` gate (`author_not_allowed`).
   - Total stream change count after append must stay ≤ `MaxChanges`
     (4096) → `store_too_large`.
3. Append the raw lines to `streams/<id>.jsonl` and fsync (the ADR's
   append step; a torn final line is `stream_torn` on next read — the
   same recovery rule).
4. Rewrite `streams/<id>.json` with the new head via the crash-safe write
   (§3.1).

Nothing is appended unless the entire batch validates. `merged` Changes
(the merge records) ride this path unchanged — the server does not
interpret them.

### 2.4 `create` semantics

- Validate the record shape: `id`/`name`/`created` present; `name` is
  `[a-z0-9-]{1,32}`; `id` parses as UUID → else `stream_malformed`.
- Refuse `stream_exists` when `id` or `name` collides with an existing
  stream.
- `forked_from`, when present, must resolve: `forked_from.stream` exists
  (else `stream_missing`) and `forked_from.change` is that stream's head
  or an id in its log or in the resolved fork chain — the guest rule is
  "fork of a non-empty stream at its head"; for transport, require the
  origin change to be reachable from the origin stream's history → else
  `change_missing`.
- `head` may be null (fresh stream) or equal `forked_from.change` (fork).
  Any other non-null head is `stream_malformed`.
- Write `streams/<id>.json` only. The `.jsonl` is created lazily by the
  first `append` — identical to the guest `fork`, which writes no log.

### 2.5 Transitional blob transport — M215 content bodies

`blob_write` and `blob_read` replicate the ADR 0049 M215a `blobs/` lane.
They are the transitional VirelaiOS extension described in §2.0, not the
upstream rev-4 `blob_put`/`blob_get` wire.
Their `key` is exactly the flat lane key (`blobs/<hex64>`): an Atom-body or
file-body identity digest derived from the signed Atom table. Unlike a
content hash, it is **not** a SHA-256 of the body bytes. Canonical-equivalent
source representations therefore share a key by design. A write for a key
already present is idempotently `ok:true` and leaves the first body in
place; materialization never trusts the key alone — the client reparses a
body against the signed Atom table before using it. Push therefore treats a
write acknowledgement only as a write attempt: before the first dependent
`append`, it reads the mandatory Atom lane back and proves those exact remote
bytes materialize every crash-publishable head. Pull/clone symmetrically
validate fetched required bodies before committing them to the local
first-write-wins lane.

`blob_write` fields:

- `key`: exactly 64 lowercase hex characters, else `blob_malformed`.
- `hex`: the body as even-length lowercase hex, else `blob_malformed`.
  Empty bodies are `blob_malformed`. The decoded body is at most **1,800,000 bytes**; larger bodies refuse
  `blob_too_large`. Hex doubling keeps the request inside the 4 MiB NDJSON
  line bound.
- Storing the body obeys the lane's usual bounds: one body at most 4 MiB
  and at most 4096 lane entries, both `store_too_large`. The wire cap is
  deliberately stricter than the store cap; an oversized lane entry that
  cannot cross the wire is named, never truncated.

`blob_read` fields:

- `key`: exactly 64 lowercase hex characters, else `blob_malformed`.
- A missing key refuses `blob_missing`. A stored body over the 1,800,000
  byte wire cap but within the 4 MiB store-file cap refuses `blob_too_large`;
  a still-larger corrupt lane entry remains `store_too_large`. Otherwise the response carries
  `hex`, the complete body as lowercase hex.

Missing or non-string `key`/`hex` fields are malformed requests (`usage`),
not blob-shape failures. Blob bodies carry no author field, so `--allow-author` has no additional
per-blob meaning. The connection-authentication posture is unchanged: when
`--auth-key` is configured, both blob verbs refuse `auth_required` until
`auth` succeeds. Integrity remains anchored in the signed Changes and the
client-side verify-before-materialize gate.

Client ordering is part of the contract:

- `push` writes the blob bodies needed by the stream head it is about to
  publish **before** the first `append` that can publish it. Atom bodies
  are required (they let later merges synthesize new file combinations);
  file bodies ride beside them when the local lane has them. During the
  host-server migration a rev-3-or-older remote that answers `usage` for
  the unknown blob verb remains a history-only remote: the push may
  continue without bodies, but no conforming pull/clone may treat that
  history as materializable until the bodies later become fetchable. A
  rev-4 remote answering `usage` means only the private legacy Atom lane is
  unavailable; the client must print the rev-4 signed-manifest evidence
  rather than mislabelling the peer as contentless. When the rev-4
  manifest/blob lane transferred content in the same session, that visible
  degradation is limited to the legacy Atom lane.
- `pull` and `clone` first verify every fetched Change (keyring plus
  Ed25519, exactly as before), then read the bodies missing locally, and
  only then publish the fetched history into the local store. If a
  required body is absent from a server that otherwise speaks the legacy
  blob verbs, the command refuses `blob_missing`. If the peer answers
  `usage` because those verbs are unknown, the command prints the same
  history-only degradation as `push` and may publish verified history
  without bodies; checkout/materialization still refuses that replica
  until the required bodies or rev-4 content later become fetchable and
  verifiable.

### 2.6 Upstream rev-4 signed manifests and content blobs

`blob_put`/`blob_get` transport exact file bytes under the upstream rev-4
content identity: `id` is exactly 64 lowercase hex characters naming
SHA-256(decoded `hex`). Empty files are valid content. A syntactically bad
id, bad hex, or id/content mismatch refuses `blob_malformed`; a decoded
body over **1,800,000 bytes** refuses `change_too_large` (hex doubling
still keeps one largest body inside the 4 MiB NDJSON line bound).
`blob_put` is idempotent for the same bytes and first-write-wins; a corrupt
occupied slot is `blob_malformed`, never silently replaced. `blob_get`
authenticates the stored bytes against the id on every read and returns
lowercase hex.

A manifest line is the raw JSONL encoding of the signed complete inventory
defined in ADR 0049/M218b: `stream`, `change`, `author`, sorted normalized
`files` rows, and `sig`. The signature preimage is
`flint-manifest-v1\n` plus canonical JSON in `stream`, `change`, `author`,
`files` order with `sig` excluded. `put_manifest` accepts 1-256 lines per
request, validates the whole batch before appending any line, requires the
manifest stream to match the addressed stream, requires the bound Change to
exist in that stream with the same author, verifies the manifest signature,
and applies `--allow-author` to the manifest author. A byte-identical
resend is idempotent and does not increment `stored`; the same Change id
under different bytes refuses `change_malformed` as an id conflict.
Accepted raw lines append verbatim to `manifests/<stream>.jsonl`.
`put_manifest` does not move the stream head and does not check blob
existence: transport ordering, not a server-side scan, is the contract.

`get_manifest` returns raw manifest lines verbatim. Its `after` cursor is
the same Change cursor rule as `read`: null selects the whole log, an id in
the stream selects lines bound after it, an unknown id refuses
`change_missing`. Fork-origin cursors follow the same reachability rule as
`read`. A torn or unauthentic local manifest log refuses `manifest_torn`.

Client ordering is mandatory:

1. `blob_put` every non-null content blob named by the manifests being
   published **before** the first `append` that can publish their bound
   Changes;
2. `append` the signed history;
3. `put_manifest` the raw signed lines for the appended batch.

Pull/clone is the mirror: verify fetched signed history first, fetch and
validate every fetched manifest and every content blob it names, commit
those objects locally, and only then append/publish the fetched history.
A signature, author/stream binding, blob hash/size, or path-shape failure
refuses before local history or stream records are written. Exact duplicate
manifest delivery is idempotent; conflicting bytes for the same Change are
`change_malformed`. If upstream's additive log arrives out of Change order,
the guest repairs its local manifest log into bound-Change order rather
than treating additive order as semantic order.

The M215 lane remains dual-written/dual-read during the transition because
semantic merge can synthesize declaration bodies that never existed as
exact whole-file bytes. The rev-4 lane carries complete exact-file
inventories; it is not a nested-atom, query, handoff, or unbounded
large-object surface.

### 2.7 Wire-only refusal names (additions to the vocabulary)

`proto_version`, `auth_required`, `auth_failed`, `author_not_allowed`,
`store_not_found`, `store_missing`, `blob_missing`, `blob_malformed`,
`blob_too_large`, `manifest_torn`, `change_too_large`. Everything else is the existing ADR/Go vocabulary — a
refusal arriving over the wire prints on the client as `flint: refuse
<name>` with no translation table.

## 3. Host deltas

### 3.1 Filesystem semantics (same rules as the client port)

- `vi.WriteFileSafe` → write `<path>.tmp-<pid>-<rand>`, fsync file, rename
  over destination, fsync the containing directory.
- Append + fsync for `streams/*.jsonl` (never rewritten).
- Store files are created `0644`; the server writes no key material.

### 3.2 Optional auth and author gating

FLINT's integrity model is per-Change Ed25519 signatures; `verify` proves
which key signed, not that the key is trusted. The server v1 mirrors that:

- **No auth by default.** Any well-signed, well-chained Change is
  accepted. Deployment is loopback/LAN or an authenticated tunnel
  (`--stdio` behind `ssh`, or the runner's hermetic `--net`).
- `--auth-key=<file>` enables a challenge round at `hello`: the server
  issues a 16-byte random `nonce`; the client answers
  `auth {nonce, hmac}` where `hmac = HMAC-SHA256(key, "FLINT-SYNC-AUTH/1\x00" || nonce)`.
  Same shape as ADR 0024/0044's `VIRELAIOS-AUTH/1`, new domain string.
  Key file = 64 lowercase hex chars + `\n` — the same format as a client
  signing-key file, though it is a shared secret, not an Ed25519 seed.
  Wrong answer → `auth_failed`, connection closes.
- `--allow-author=<file>` lists lowercase-hex author public keys, one per
  line. When set, `append` additionally refuses `author_not_allowed` for
  any Change whose `author` is not listed.
- The key file and allowlist live **outside** the store root
  (`--auth-key`/`--allow-author` paths are independent of `--store`), so
  the store stays byte-portable with nothing extraneous inside.

### 3.3 Concurrency

One process, one store, connections served serially in accept order; each
`append` takes a per-stream lock around the check+append+record sequence.
A loser of a head race sees `stale_head` — exactly the guest's
single-writer semantics, preserved. No leases, no locking protocol.

### 3.4 What the server does NOT do

- No scanning/parsing (Atoms arrive inside signed Ops; the server treats
  Op payloads as opaque beyond `change_malformed` field validation).
- No merge logic, no `MERGE.json`, no `ws/` — all host-local client state.
- No `keygen`, no signing, no `verify` verb of its own output — signature
  verification happens only as an `append` gate. (`verify` on a server
  store is the client's job: `flint verify --all --store <dir>`.)
- No UUIDv7 minting — stream IDs and Change IDs are client-generated.

### 3.5 In-guest daemon discovery (`FLINTD.ELF --advertise`)

The in-guest daemon serves the same FLINT-SYNC/1 protocol but takes the
guest CLI: `--store` (default `/host/FLINT`), `--port` (default 4748),
`--advertise=<NAME>`, `--auth-key=<file>`, `--allow-author=<file>` and
`--idle-exit=<seconds>`. It has no `init`/`serve` verb; the store must
already exist.

`FLINTD.ELF` is an ordinary supervised service. The kernel's bounded
accept wait expiring (`ETIMEDOUT`) is a routine idle interval: the
listener stays live and later connections are served normally. A
terminal listener error exits non-zero so INIT's `on-failure` policy owns
recovery; each session keeps its existing bounded recv/IO limits and the
one-request-in-flight rule. `--idle-exit=<seconds>` (1..3600) is the
optional bounded CLI-phase lifetime: only when it is set does the daemon
exit 0 after that many seconds without a served connection
(`flintd: idle exit seconds=<n>`). It defaults to zero — a persistent
service that never idle-exits. Staged CLI lifecycles (the hub's four
bounded phases) pass it explicitly; the shipped INIT row does not.

`--advertise NAME` publishes `NAME._flint._tcp.local` through the shared
bounded mDNS responder: PTR + SRV + TXT (`txtvers=1`,
`proto=FLINT-SYNC/1`) answers, the served port in SRV, the guest's hub
IPv4 as the A record and its link-local IPv6 as AAAA. The lifecycle is
the HTTPD one: a three-announce startup burst (~1 s apart), a bounded
post-burst query responder on the same :5353 bind, a TTL/2 re-announce
(TTL 120 s) and a TTL=0 goodbye on clean exit. HTTPD and FLINTD stage
their lifecycles, so a guest carries at most one :5353 owner at a time
and no service admission grows.

Discovery is the client's: `GONETSTAT discover _flint._tcp` issues a real
mDNS query and prints the resolved `host`, `port` and `addr`; the FLINT
client then dials that endpoint. A hardcoded dial is not discovery.

The daemon's exec must carry `file` (store, secret and allowlist reads),
`net` (:4748 listen/dial) and `net-mdns` (:5353) grants. Refusals name
themselves on the serial: `advertise bad name`, `advertise needs net`,
`advertise needs bridged`, `advertise needs net-mdns` and
`advertise bind failed` (a second :5353 owner).

## 4. Client deltas (defined here, landed in flint-client)

The client gains remote verbs under its own milestone (cards below).
Remote resolution order: `--remote=<url>` flag → `FLINT_REMOTE` env →
`ws/<name>/REMOTE.json` → `remote_missing` naming where it looked.
`<url>` is `tcp://<host>:<port>`.

| Verb | Notes |
|---|---|
| `clone <remote> --stream=<name\|id> --name=<ws> --src=<dir>` | Init a store, create the stream record(s) — following `forked_from` chains — replay `read` verbatim, then create the workspace. Prints `flint: clone ok stream=<name> changes=<n>`. |
| `push [--remote] [--stream=<s>]` | `blob_put` every rev-4 content blob named by the signed manifests being published, `blob_write` the legacy bodies needed by every crash-publishable head, read back and validate the mandatory Atom lane, `create` any streams the server lacks, `append` the client's unsent suffix, then `put_manifest` each appended batch. Prints `flint: push ok stream=<s> changes=<n>`; `flint: push up to date`. |
| `pull [--remote] [--stream=<s>]` | `heads`/`read after=<head>`; verifies returned lines, `get_manifest`/`blob_get` and validate rev-4 content before local commit, then dual-read `blob_read` missing legacy bodies into staging, validates the complete mandatory Atom lane, commits those bodies locally, then appends the raw lines and rolls the local record head forward. Prints `flint: pull ok stream=<s> changes=<n>`; `flint: pull up to date`. Refuses `fork_needed` when the remote head diverges from the local head (neither is a prefix) — the client resolves divergence with `fork`/`merge`, never silent overwrite. |

Every pulled Change is re-verified client-side (`sig_invalid` aborts the
pull and writes nothing) — integrity must not depend on the transport.
Wire refusals print as `flint: refuse <name>`.

`REMOTE.json` shape: `{"remote":"tcp://<host>:<port>","stream":"<id>"}`
— additive fields in `ws/` are host-local and invisible to the guest.

## 5. Conformance suite

| Suite | Source | Pass condition |
|---|---|---|
| Signatures | `testdata/sig/{good,bad}.jsonl, preimage.hex, seed.hex` | `append` accepts every `good` line on a matching store and refuses `sig_invalid` on every `bad` line; recomputed sig_msg equals `preimage.hex`; Ed25519 verify matches the stdlib-independent vectors. |
| Store | ported from `flint_test.go` store legs | Stream record write/load, roll-forward on stale record, torn line → `stream_torn`, 4 MiB / 4096 bounds → `store_too_large`. |
| Protocol | golden NDJSON transcripts in `testdata/sync/` | Recorded request/response sessions replay byte-for-byte (field order, escaping, refusal envelopes). |
| Sync journey | driver script | `flint` A: init→commit→`push`; `flint` B: `clone`→edit→commit→`push` (`stale_head` until `pull`)→`pull`→merge→`push`; A `pull`s; both sides `verify --all` green; server store dir loads read-only in the guest layout. |
| Portability | fixture store | A store produced by `flintd` `create`/`append` is byte-loadable by the client, and vice versa — `streams/*.json` field order and `.jsonl` trailing newlines identical. |

## 6. Suggested card breakdown

Claimable in order (each is landable with its own tests):

| # | Card | Delivers | Suite legs |
|---|---|---|---|
| S1 | Skeleton + wire model + crypto | `build.zig` (0.17), arg parsing, Stream/Change/Op/Span types in Go field order, JSON emit/parse with Go escaping, Ed25519 verify, `ParseChange`/`sigMsg`/`VerifyChange`, torn-append JSONL reader, `flintd init` | Signatures |
| S2 | Store IO | `streams/` layout, `LoadStoreIndex` (streams only), `LoadStream` + roll-forward, crash-safe write + append+fsync, bounds | Store |
| S3 | `FLINT-SYNC/1` server | TCP listener + `--stdio`, NDJSON framing, `hello`/`list`/`heads`/`open`/`read`/`create`/`append` (§2.3 order), refusal envelope | Protocol |
| S4 | Auth + gating | `--auth-key` HMAC challenge, `--allow-author` gate, `auth_required`/`auth_failed`/`author_not_allowed` | Protocol (auth legs) |
| S5 | Client remote verbs | flint-client: `push`/`pull`/`clone`, remote resolution, `REMOTE.json`, wire→CLI refusal mapping | Sync journey (client half) |
| S6 | Interop conformance | `testdata/sync/` goldens, portability checks, end-to-end two-client journey | Sync journey, Portability |

S5 lives in flint-client and depends on M105f plus S3; everything else
lands in this repo in order.

## 7. Explicitly out of scope (v1)

- TLS / transport encryption (loopback, LAN, or `--stdio` under an
  authenticated channel; TLS can layer on later without changing the
  protocol).
- Checkout/materialization policy beyond the client ordering in §2.5 —
  the emitter itself stays in the guest/workspace implementation.
- `ws/`, `MERGE.json`, `ATOMS.jsonl`/`STAGE.jsonl` sync — workspace state
  stays per-host; only `streams/` replicates.
- Multi-store serving, per-stream ACLs, quotas, rate limits, discovery.
- Trust roots/policy for `author` beyond the optional allowlist — same
  non-goal as the ADR.
- Concurrent-writer semantics beyond serialization (leases stay FLINT M1).
- Any guest change. When `FLINTD.ELF` lands, it adopts §2 — the spec here
  is written to be that protocol.
