# ADR 0062: Action audit as ownership accounting, not a logging firehose

- Date: 2026-11-25; amended 2026-11-26 after independent review of #3978;
  amended 2026-11-30 by card #4005 to freeze the envelope taxonomy;
  amended 2026-12-02 by card #4034 with measured self-cost evidence;
  amended 2026-12-03 by card #4093 with the #4092 per-object identity lanes,
  revised 2026-12-04 after independent review of #4125;
  accepted in part 2026-12-07 by card #4096 for the wired object types
- Status: **Accepted for the wired object types** — process create/exit;
  VirtioFS/FUSE file `create` where the mutation reply proves a nonzero
  generation; kernel `settings_key` `commit`; socket
  `bind`/`listen`/`connect`/`accept`/`close`; grant-row `grant`/`revoke`
  writes on the machine singleton; measured-exec image `measure`/`execute`
  on content identity; and the wired denial-plane machine,
  network-namespace, socket, and content outcomes. Still proposed or
  unwired: window, surface, session, snapshot, seat, and service object
  lanes; input/window routing and focus-seat routing; clipboard/drag
  payload publication; machine lifecycle; host-integration requests;
  richer endpoint metadata; DNS query audit; file `destroy`/`rename` and
  every VLFS or custom-virtio host-channel file mutation; arbitrary
  authority `authorize` records beyond the wired denial decisions;
  persistent export and any bug-report bundle.
- Related: ADR 0024 (trust and isolation), ADR 0043 (observability),
  ADR 0047 (`sys_procs` v2 accounting), ADR 0051 (host integration),
  ADR 0052 (agent identity and the existing agent/assist receipt lanes),
  ADR 0054 (measurement and grants), `docs/diagnostics.md` (the
  diagnostics-surface census), and `docs/app-authoring.md` §8/§9/§11
  (settings, chord ownership, and bounded app receipts).

> Ownership means every object has exactly one authority responsible for
> its lifecycle and mutations. Accounting means actions and costs are
> charged to that owner. Auditing is the evidence trail proving those two
> claims — not a universal record of everything that happened.

## Grounding

The tree already owns several fragments of this model, but not the unified
kernel-anchored action journal:

- **Apps own bounded diagnostic rings and crash receipts.** `vi.Log`
  appends to `/host/APPLOG/<APP>.LOG` (32 lines of at most 256 bytes), and
  failure paths publish `/host/CRASH/<APP>.TXT` with a frozen log tail
  (`docs/app-authoring.md` §11). These are deliberately small diagnostic
  records, not authorization or audit state.
- **AGENTD and GOASSIST already have receipt lanes.** ADR 0052 D4 requires
  MAC'd file receipts for every agent-channel dispatch/session, allowed or
  refused; its 2026-10-28 amendment requires a parallel lane for every
  resolved GOASSIST act. GOTOP reads both lanes. ADR 0052 also names the
  residual: those receipts are tamper-evident files on the share, not a
  kernel-anchored audit lane.
- **The kernel already distinguishes point-in-time accounting from an
  armed trace.** GOTOP reads process, grant, denial, mount, network, and
  measurement snapshots; OBSERVE/STRACE/PROF arm bounded sessions for one
  workload. `docs/diagnostics.md` keeps those planes split because their
  audiences and costs differ.
- **Security decisions already have a bounded refusal surface.** The
  grant table and denial ring answer “what posture does this process have”
  and “what was refused”; they do not answer the broader action question
  “which owner changed which object, under what authority, with what
  result”.
- **Some ownership rules are already explicit.** The chord registry names
  one owner and dispatch point per chord (`docs/app-authoring.md` §9).
  That is evidence for one-owner-per-object as a design rule, not proof
  that ordinary input routing already has such a registry.
- **Some object identities are already fixed-size.** Settings keys are at
  most 32 bytes (`kernel/src/settings.zig`, `user/go/settings`). Kernel
  file metadata already has binary filesystem/inode identity, and the FUSE
  lookup wire format exposes u64 generation, but that generation is not yet
  carried through the adopted metadata object model; file lifecycle cannot
  be wired until it is. Socket handles already carry generation bits. Path
  names are not object identity: they can be long, nested, case-folded,
  and changed by rename. Fixed-size object evidence is therefore possible
  without a variable-length journal or interner, but only when each object
  kind uses its binary instance identity.

The missing abstraction is not “more logging”. It is a bounded,
structured, kernel-anchored record of meaningful ownership transitions and
security-relevant decisions, with cost accounting of its own.

## Decision

### D1. The kernel journal is parallel to, not a replacement for, existing receipt lanes

The AGENTD `/host/AGENT/AUDIT/` lane and the store-dependent GOASSIST
`/host/ASSIST/AUDIT/` or `/disk/ASSIST/AUDIT/` lane remain authoritative for their control-plane acts. They carry channel- and
act-specific metadata, payload digests, and HMAC verification that the
kernel journal deliberately does not duplicate. They are neither superseded
nor migrated by this ADR.

The new journal is the **only mandatory kernel write path for kernel-audited
events**. That phrase does not mean it is the only audit lane in the system:
kernel event writers must not substitute ad-hoc serial text or self-reported
app prose for a covered kernel transition, but channel-specific receipt lanes
continue in parallel. GOTOP or a bug-report bundle may correlate lanes at
read time; correlation is a reader concern, not journal ownership.

### D2. Audit ownership boundaries, not activity

The audit stream records transitions and decisions that change authority,
object ownership, durable state, or socket ownership:

- process creation/exit and image identity transitions;
- capability, grant, measurement, credential, and denial decisions;
- window/surface ownership transfer, capture, focus-seat routing, and
  clipboard or drag payload publication;
- socket ownership transitions: bind, listen, connect, accept, close, and
  the permission decision attached to them. Once created, the audited
  object is the socket instance. A pre-creation permission denial instead
  uses the fixed network-namespace object; there is no honest socket
  instance to name before the operation would have minted one. Peer
  address tuples are connection metadata, not a substitute for either
  identity;
- kernel-visible file-object mutations: create, delete, and rename. The
  journal records the kernel mutation that occurred. It does not infer
  that a rename is the logical completion of a userland helper such as
  `WriteFileSafe`; a future publication ABI or explicit convention would
  be required before claiming that higher-level meaning;
- settings mutation commits and their publication to subscribers;
- session restore, snapshot, resume, and machine-state lifecycle;
- privileged seat/service operations and host-integration requests.

A file write byte stream is activity; the audited file event is the
object-mutation boundary, not every write. Network payload
flow is activity; no send, receive, packet, or byte-counting path is in the
mandatory journal. Ordinary rendering, syscall frequency, memory traffic,
scheduling, input micro-events, and packet flow likewise remain in tracing,
profiling, counters, or bounded workload sessions.

Dedicated diagnostic/audit lanes are excluded from file-mutation auditing
when auditing them would recurse or duplicate an existing contract:
`/host/APPLOG`, `/host/CRASH`, `/host/AGENT/AUDIT`, the GOASSIST receipt
lane under either `/host/ASSIST/AUDIT` or `/disk/ASSIST/AUDIT`, and the
future journal export lane. Their own bounded receipt/log rules remain the
evidence contract for those writes.

Journal export is accounted by export watermarks and counters, not by
auditing the export file mutation as another journal event; otherwise
every batch would create the event the next batch had to export.

### D3. The record is a fixed-size ownership fact

The initial journal record is budgeted at **104 bytes**, encoded as packed
bytes rather than as a native struct layout:

- 8 bytes: global sequence;
- 8 bytes: timestamp in the kernel monotonic nanoseconds-since-boot clock;
- 8 bytes: actor principal token;
- 8 bytes: owner principal token;
- 8 bytes: packed authority kind + authority/capability id;
- 8 bytes: object generation;
- 8 bytes: signed two's-complement charge delta;
- 8 bytes: coalesced-input count, or 1 for an uncoalesced record;
- 8 bytes: packed plane, object kind, verb, result, charge kind, key
  length, and flags;
- 32 bytes: canonical object key.

The fields sum to 104 bytes. This is an encoding budget, not a syscall ABI
commitment. The envelope card may choose a tighter layout inside the same
cap, but it may not become variable-length.

Principal tokens are compact typed identities. Their high bits name the
principal kind and their low bits carry the kind-specific id or instance
bits. Actor and owner tokens may name a process instance, uid, kernel,
seat, service, or boot/system principal. That distinction matters because
file ownership is uid-shaped, window and session ownership is often
process-shaped, and boot, monitor, reaper, host-integration, and kernel
work may have no responsible EL0 process. The exact bit split belongs to
the envelope card.

The fields mean:

1. **Actor** — the kernel-attributed principal performing the action. For
   a process act this is a process-instance token. A process-instance token
   must be reuse-resistant; if the current pid namespace lacks a generation
   or instance sequence, the wiring card must add or derive one before
   claiming process identity evidence. Kernel, service, boot/system, uid, and
   seat acts must use their own typed principal rather than being
   falsely attributed to whatever process happened to be nearby.
2. **Owner** — the lifecycle/charging principal derived from the
   kernel/service object graph. For a successful ownership transfer this is
   the post-transition owner; for a denied or failed transfer it is the
   pre-transition owner; for destruction it is the last owner. Costs are
   charged to this owner. The owner is never self-reported text.
3. **Authority** — the compact decision basis that made the action
   legitimate, or the missing authority for a denial: a permission word,
   capability bit, seat role, or kernel invariant. This is not a stable
   grant-row identity; the current grant model has no compact reuse-safe row
   id or revision. Grant-row provenance/revision is a future extension, not
   part of the initial authority acceptance contract.
   Raw object handles are object identity, not authority; when a handle is
   the relevant object it appears in the object identity fields rather than
   needing a second full-width copy plus a kind discriminant in this packed
   field. No raw 64-bit object handle is an authority value; an authority
   type that cannot fit this compact representation is not wired until the
   encoding is explicitly amended.
4. **Object** — `(object kind, object generation, canonical object key)`.
   The key is binary or canonical bounded identity bytes, not a formatted
   diagnostic string:
   - settings keys use their exact key bytes, already ≤ 32 bytes;
   - file objects use the binary `(filesystem, inode)` identity in the
     key, with the object generation field carried separately. Path names
     are not object identity. A filesystem that cannot prove stable binary
     identity plus reuse-resistant generation is not wired;
   - socket objects use their generation-tagged binary socket handle.
     Local and peer address tuples are connection metadata, not socket
     instance identity. Pre-creation network permission denials use the
     fixed singleton network-namespace object for the current boot, whose
     generation is 0 because it is not a reusable instance;
   - process, window, surface, session, and snapshot objects use their
     binary instance/id bytes when those namespaces provide reuse-safe
     instances;
   - content-addressed objects use their digest bytes.
5. **Action/result** — small enums for plane, verb, and outcome.
6. **Charge** — `(charge kind, charge delta)`, charged to the owner. The
   delta is zero when no meaningful cost unit exists.
7. **Coalescing** — the count of input events represented by this record.
   The count is 1 for a normal record and greater than 1 for a coalesced
   summary. Events may coalesce only when actor, owner, authority, plane,
   object, verb, result, and charge kind are identical. The charge delta is
   then the aggregate sum across the represented events and is updated with
   the count. If that sum would overflow, the events do not coalesce.
8. **Ordering** — one global journal sequence plus one named monotonic
   clock domain.

Object types whose identities can be deleted and reused must provide a
reuse-resistant generation representable in u64 before they are wired.
Reuse resistance is scoped to one boot/journal epoch unless the object
type provides a wider epoch; persistent export batch metadata must carry
the boot/journal epoch so exported records are not compared across boots
as if object keys were globally unique. A type that cannot provide
generation is not audited yet; guessing identity from a reused integer,
path, or name is worse than omitting that type.

Creation and open-time denials use the containing namespace or authority
object, never the nonexistent child object. A successfully created child
object appears only in the success record. This is the general form of the
socket pre-creation rule.

A non-replacing rename is one mutation of the same file-object identity. A
replacing rename involves a second object whose deletion/replacement must
also be identified. If the filesystem cannot prove both object identities
atomically with the mutation, replacing rename is not wired for that
backend. If a later object type genuinely involves multiple audited
objects, it emits one fixed-size record per object; readers use the global
sequence and shared actor/authority to correlate them.

#### D3b. Per-object identity lanes (card #4093 amendment)

This section pins the identities the #4092 writer cards may use. It does not
wire any decision site itself. "Wired" below means the backend/type has enough
identity evidence for cards #4094 or #4095 to wire it; "refused" means the audit lane
must omit that backend until a future amendment supplies the missing identity.
The plane column names where an allowed outcome lands. Denied outcomes follow
the routing rule below, never this column.

| Type or backend | Plane | Canonical object key | Generation | Verbs and status |
|---|---|---|---|---|
| VirtioFS/FUSE file | durable | 16 bytes: filesystem id u64 LE, then inode u64 LE | the generation in the `fuse_entry_out` of the CREATE reply, or of the MKNOD fallback reply, for the node that request created | `create` only, and only where the decision site consumes that reply and its generation is nonzero; `destroy`, non-replacing `rename`, and replacing `rename` are refused as explained below |
| VLFS file | durable | — | — | refused: inode numbers are u32 table indices freed for reuse and VLFS has no per-inode generation; the write transaction sequence is not object identity |
| custom-virtio host-channel file | durable | — | — | refused: STAT v3 carries timestamps and allocated bytes but no object id or generation, and the metadata adapter honestly reports inode 0 as absent identity |
| kernel settings key | durable | exact key bytes, 1–32 bytes, zero-padded in the fixed key field | the boot-local u64 kernel-settings commit counter value assigned to the accepted commit | `commit` |
| socket | lifecycle | full 8-byte handle exactly as `socket_core` minted it, little-endian | the handle's bits above `socket_core.slot_bits`; the core never mints generation 0 | `bind` and `listen` on a listener slot, `connect` and `accept` on a connection slot, `close` on either; the DNS transaction seat and unmintable slots are refused |
| grant-row write | authority | machine singleton: empty object key | 0 because this is the machine grant-policy singleton, not a reusable object instance | `grant`, `revoke` |
| measured-exec image | authority | content object key: the 32-byte SHA-256 digest of the measured raw image | 0 because the digest is content-addressed identity | `measure` and `execute`, only with a present measurement |

Outcome routing (D4/D5):

| Lane | allowed | failed | denied |
|---|---|---|---|
| file create, settings commit | durable | no record | no record: creation and open-time denials name the containing namespace under the creation-denial rule |
| socket | lifecycle | no record: no socket-core failure names a minted socket | `close` of a live handle goes to the denial plane with the same verb and handle; refused `bind`, `listen`, `connect`, and `accept` mint nothing and are not socket records |
| grant-row write | authority | authority: an authorized write the table refused | denial plane, same `grant`/`revoke` verb, machine singleton |
| measured-exec image | authority | no record: a load failure after the decision is not an authority decision | `execute` goes to the denial plane with the same verb and digest; `measure` is never denied |

A denied outcome never enters the authority, lifecycle, or durable planes. That
is D4/D5's containment rule, and the journal core enforces it for every writer,
not only the typed helpers: a denied input addressed to any other plane is
refused as an invalid envelope before it takes a sequence. The typed helpers
route a denial to the denial plane with the lane's own verb and the object the
decision proved. D3a lets the denial plane carry any object kind and verb, so no
identity is dropped or invented: a refused grant write names the machine
singleton, a refused execute names its image digest, and a refused close names
the live handle. D5's coalescing identity includes the object, so an identical
denial flood collapses into one summary up to the series budget and is then
suppressed. Denials against distinct objects are distinct series, and they can
overwrite only other denials. Card #4095's "authority-plane grant/revoke records
… (allowed and refused)" is read through this rule: a refused row write is a
denial-plane record, not an authority-plane one.

File details:

- The filesystem id in a file key is the mount/backend discriminator already
  carried by `fs_metadata.Identity`; it is not a stable cross-boot or cross-host
  identity. FUSE generation is therefore required only to be reuse-resistant
  within the boot/journal epoch named by the generation rule above.
- Create is the only file verb a current backend can bind to object identity.
  The CREATE request is exclusive (`O_CREAT|O_EXCL`), and its reply carries the
  created node's id and generation as the result of that same request. The MKNOD
  fallback is the server's exclusive primitive and returns the same entry. That
  reply, as `virtio_fs.zig` `pin_create` decodes it, is the only acceptable
  identity source for a create record; a generation from any LOOKUP is not. A
  zero generation is absent identity evidence: the create is then unrecorded,
  not recorded with a default. Whether Apple's Virtualization.framework server
  returns a nonzero generation has not been observed. Card #4094 observes it,
  and if the generation is zero, VirtioFS has no file lane at all.
- Delete and non-replacing rename are refused on VirtioFS. `pin_remove`
  classifies the entry with an advisory LOOKUP that it immediately FORGETs
  (`probe_locked`), then sends UNLINK or RMDIR by parent and name. `pin_rename`
  sends RENAME or RENAME2 by parent and name pairs. No request carries an
  expected child identity, and no reply returns the affected child's identity.
  The guest `fs_lock` serializes only guest requests: the share is a read-write
  `VZSingleDirectoryShare` over a host directory
  (`host/vm-runner/Sources/VMRunner/main.swift`) that host processes can change
  directly. Between the probe and the mutation, the name can come to denote a
  different inode, and `RENAME_NOREPLACE` protects only the destination name,
  not the source's identity. A LOOKUP generation therefore names what the name
  meant at probe time, not the object the server unlinked or renamed. The
  earlier wording of this amendment, which allowed these verbs inside "the same
  serialized backend mutation critical section", is withdrawn: the guest
  critical section does not exclude host-side writers. Wiring either verb needs
  a host-side guarantee that binds the affected object to the mutation: an
  identity-conditioned unlink or rename, a reply that returns the affected node
  id and generation, or a pinned host contract that nothing outside the guest
  mutates the share. None exists today.
- Replacing rename is refused for the same reason, and FUSE rename also has no
  identity-conditioned or victim-identity-returning primitive, so it cannot
  prove the surviving object or the object it replaces. If a future backend can
  prove both atomically, it emits one `rename` record for the surviving object
  and one `destroy` record for the replaced object, correlated by sequence
  adjacency and shared actor/authority. VLFS and the custom-virtio host channel
  are refused for all file-object verbs until they gain per-object generation;
  transaction numbers, paths, timestamps, and synthesized inode 0 are not
  substitutes.
- Consequences for the dependent cards: the typed seam offers file `create`
  only, and the coverage predicate does not cover durable `(file, destroy)` or
  `(file, rename)`. Card #4094's live-fs audit leg asserts a create record with
  its generation, and asserts that rename and delete on `/host` write no durable
  record; that card does not re-decide this row. Every app save is a replacing
  rename, so no current backend audits saves, and card #4096's acceptance names
  that gap.

Settings details:

- The settings commit counter is one kernel-owned boot-local u64 counter,
  starting at zero and incremented once before every accepted kernel settings
  commit, so the first commit's generation is 1. The counter never wraps; in
  the unreachable exhaustion case the commit is refused instead. It need not be
  per-key and need not persist across boots because reuse resistance is scoped
  by the boot/journal epoch.
- EL0 settings changes are writes to `SETTINGS.TXT` and are audited, if at all,
  as file-object mutations. They are not `settings_key` commits: no kernel
  settings object with the commit counter made the mutation.
- `/host/APPLOG`, `/host/CRASH`, `/host/AGENT/AUDIT`, and the ASSIST/AUDIT
  diagnostic lanes remain excluded from file-mutation audit under D1; card #4094's
  filters do not make them settings objects either.

Socket details:

- The object key is the whole handle exactly as minted, while the generation
  field repeats the handle's generation bits. The repetition is deliberate:
  readers can compare generations without knowing the current slot-bit layout.
  The writer derives both from `socket_core` (`slot_bits`, `slot_mask`, and the
  slot map) rather than restating them. A handle with generation 0 is malformed
  input because the core never mints one.
- The verb must name a slot the core mints for it. `bind` and `listen` name a
  listener slot (`0..listener_limit`). `connect` names an active-open
  connection. `accept` names the child connection that a successful
  `Core.accept` returned, never the listener. `close` names the listener or
  connection being destroyed, including an owner-death close. Connection slots
  are `conn_slot_base..conn_slot_base + conn_limit`; every other slot is either
  unmintable by the core or socket_native's DNS transaction seat. The DNS seat
  is not a socket object in this lane, because card #4095 excludes DNS query
  audit.
- Only a successful transition is a lifecycle record. A socket-core failure on
  these transitions either mints nothing (argument, capacity, clock,
  would-block, or unsupported errors) or rejects a handle that names no live
  socket, so `failed` has no record. A refused accept mints no
  child for the caller, and refused bind, listen, and connect precede any socket
  object, so under the creation-denial rule they are not socket records; if a
  decision site records them, they name the network namespace. The one denial
  that names a minted socket is a refused `close`: `Core.close` checks that the
  handle names a live listener or connection before the owner check refuses, so
  that record carries the handle on the denial plane.

Grant-row and measured-exec details:

- The frozen taxonomy has no grant-row object kind, and the grant model has no
  compact reuse-safe row id or revision. A row name, line number, or SHA binding
  is policy content/provenance, not object identity. The audited object for a
  slot-89 row write is therefore the machine-scoped grant-policy singleton; the
  compact authority field still names the permission/seat/invariant basis for
  the decision. This choice does not claim stable row provenance, which remains
  the future extension named in D3. For this amendment the verb is deliberately coarse:
  `grant` is a row write whose resulting word set is nonzero, `revoke` is a row
  write whose resulting word set is empty. The fixed record does not encode the
  row's name, digest, scope, or word diff; those remain policy content rather
  than identity or charge.
- The writer input carries measurement presence explicitly. An absent or failed
  measurement is a missing digest, not a digest value, and the writer refuses it
  before anything is written, for `measure` and for allowed or denied `execute`.
  The writer also refuses the exec path's all-zero missing-measurement sentinel
  (`exec.zig` `pending_digest`), so the sentinel can never be serialized as
  content identity. An unmeasured execute decision therefore has no record in
  this lane. `measure` records only a successful measurement and is never
  denied. `execute` records the allowed decision on the authority plane or the
  denied one on the denial plane. The image is a
  `content` object rather than the process because the digest exists before a
  child process exists — and also on a denial path where no child ever exists.
  Actor and owner principal tokens carry which process/system principal
  requested or owns the execution decision; they are not part of the image
  object's identity.

Window, clipboard/drag, and machine lifecycle lanes stay unwired in this arc. The
machine singleton may still be the object of authority or denial decisions, but
that is not a machine-lifecycle lane.

The coverage predicate is exact for this amendment, including the result:
durable `(file, create)` and `(settings_key, commit)` when allowed; lifecycle
socket `(bind, listen, connect, accept, close)` when allowed, in addition to
process create/exit; authority `(machine, grant)` and `(machine, revoke)` when
allowed or failed, and `(content, measure)` and `(content, execute)` when
allowed; plus the outcome-shaped denial plane, where every denied outcome is an
event. No denied outcome is covered on any other plane. It does not cover file
`destroy` or `rename`, arbitrary authority `authorize` records, window/input
routing, clipboard, or machine lifecycle triples.

#### D3a. Frozen envelope taxonomy (card #4005 amendment)

The 104-byte encoding is exactly the field order above. Every integer is
little-endian. The charge delta is a signed two's-complement `i64`; the
other scalar fields are unsigned. The record has no version negotiation,
string payload, length-prefixed tail, or owner-controlled formatting. A
decoder accepts exactly 104 bytes and rejects reserved values rather than
guessing at a future taxonomy.

| Byte range | Field |
|---|---|
| 0–7 | global sequence |
| 8–15 | kernel monotonic nanoseconds-since-boot timestamp |
| 16–23 | actor principal token |
| 24–31 | owner principal token |
| 32–39 | authority token |
| 40–47 | object generation |
| 48–55 | signed charge delta |
| 56–63 | coalesced-input count |
| 64–71 | packed taxonomy word |
| 72–103 | canonical object key bytes |

Principal and authority tokens both use bits 63–56 as the kind byte and
bits 55–0 as the kind-specific unsigned id/instance bits. Kind zero is
invalid in both token spaces. Principal kinds are `1` kernel, `2`
boot/system, `3` process, `4` uid, `5` seat, and `6` service. Authority
kinds are `1` kernel invariant, `2` permission-word index, `3`
capability-bit index, and `4` seat-role number. Values outside those
assignments are reserved and invalid. The permission-word index is the
grant vocabulary bit index, not a variable-width bitmask copy; the compact
id never carries a raw object handle.

The packed taxonomy word uses this bit split:

| Bits | Field |
|---|---|
| 0–2 | plane |
| 3–8 | object kind |
| 9–14 | verb |
| 15–16 | result |
| 17–20 | charge kind |
| 21–26 | canonical object-key length |
| 27–34 | flags |
| 35–63 | reserved, must be zero |

No flag bits are assigned in this freeze; flags and all higher reserved
bits must encode as zero and decode as invalid when nonzero. Plane values
are `0` authority/grant, `1` denial, `2` object lifecycle, `3` durable
effect, and `4` input/window routing. Result values are `0` allowed, `1`
denied, and `2` failed. Charge-kind values are `0` none, `1` bytes, `2`
CPU nanoseconds, `3` objects, and `4` events; charge kind `none` requires
a zero delta.

Object-kind zero is invalid. The assigned object kinds and canonical key
shapes are:

| Value | Object kind | Canonical key |
|---:|---|---|
| 1 | process | 8 bytes: little-endian namespace-local process id |
| 2 | window | 8 bytes: little-endian window id |
| 3 | surface | 8 bytes: little-endian surface id |
| 4 | session | 8 bytes: little-endian session id |
| 5 | snapshot | 8 bytes: little-endian snapshot id |
| 6 | file | 16 bytes: little-endian filesystem id followed by little-endian inode |
| 7 | socket | 8 bytes: little-endian generation-tagged socket handle |
| 8 | network namespace | empty key; generation must be zero |
| 9 | settings key | exact key bytes, length 1–32 |
| 10 | content | exactly 32 digest bytes; generation must be zero |
| 11 | machine | empty key; generation must be zero |
| 12 | seat | 8 bytes: little-endian seat id |
| 13 | service | 8 bytes: little-endian service id |

The object generation field remains separate even when a handle or
instance namespace also carries generation bits. Object kinds 14–63 are
reserved. Verb zero is invalid; assigned verb values are `1` create, `2`
destroy, `3` transfer, `4` authorize, `5` bind, `6` listen, `7` connect,
`8` accept, `9` close, `10` rename, `11` commit, `12` publish, `13`
capture, `14` route, `15` snapshot, `16` restore, `17` resume, `18`
execute, `19` exit, `20` request, `21` grant, `22` revoke, `23` measure,
`24` authenticate, `25` open, `26` start, `27` stop, and `28` suspend.
Verbs 29–63 are reserved.

The object-key length is the significant prefix length of the 32-byte key
slot. Bytes after that prefix must be zero, so a key ending in a zero byte
does not alias the shorter key with the same visible prefix. Global
sequence zero and coalesce count zero are invalid; the first sequence in a
journal epoch is 1, and an uncoalesced record has count 1. When a writer
coalesces into an already accepted summary, the summary keeps the first
represented input's sequence and timestamp; later represented inputs are
visible only in the aggregate count and charge delta. Charge-delta or
count addition overflow refuses the coalesce rather than wrapping.

### D4. Kernel-owned bounded rings are the mandatory kernel write path

The kernel writes fixed-size records into per-plane rings — sharded per
core where concurrency requires it — without allocation, blocking,
formatting, or host I/O. Each ring has:

- a per-ring write sequence and overwrite counter;
- a coalesced-event counter;
- a suppressed/rate-limited-event counter when a writer is in overload;
- a bounded snapshot/export operation.

The first plane split is authority/grant decisions, denial decisions,
object lifecycle, durable effects, and input/window routing. Denial noise
therefore cannot overwrite grant/authority changes, and noise in one plane
cannot evict evidence from another plane. Export is batch/read-watermark
based, never one host write per event. Ring capacities in D7 are aggregate
across any per-core shards, not per core.

Every accepted record receives a global sequence from one atomic journal
counter. That sequence is the total order of **journal acceptance**, not a
claim of causal ordering between concurrent cores. Cross-plane readers order
records by global sequence; the clock is ancillary evidence and must name a
single kernel monotonic domain rather than mixing tick, wall-clock, and
raw-counter units.

### D5. Loss policy is explicit, containment-based, and mathematically honest

No bounded journal can preserve all important evidence under unbounded
adversarial noise. This design does not claim that impossible property. It
requires containment, preferential retention, and visible loss:

- denial noise is confined to the denial plane; it cannot overwrite
  authority/grant, lifecycle, or durable-effect evidence;
- repeated identical success events are the first candidates for
  coalescing;
- repeated denial events are coalesced or rate-limited per actor/verb/result
  so a denial storm cannot write one record per protest indefinitely, and
  denials live outside the authority/grant plane;
- ownership transfers, grant/authority changes, restore/snapshot lifecycle,
  and file-object mutations are never intentionally sampled for
  convenience;
- every overwrite, coalescing action, suppression, and rate-limit decision
  increments an explicit counter;
- because records carry a global sequence, readers can detect and size
  missing sequence ranges. Once the only copy of a record has been evicted,
  its contents are unknowable; the journal must say that honestly rather
  than claiming it can identify the lost action.

The detailed coalescing/rate-limit algorithm is implementation scope, but
its acceptance test must include a denial flood and must prove that the
flood is confined, counters account for it, and other planes retain their
records.

High-frequency detail is obtained by arming a tracer or observer session,
not by widening the always-on audit ring until it becomes a performance or
memory tax.

### D6. Audit, logs, traces, channel receipts, and crash receipts remain separate planes

The existing split is retained:

- **Kernel audit journal:** structured evidence of covered ownership and
  security transitions.
- **Agent/assist receipt lanes:** channel-specific, MAC'd file receipts
  under ADR 0052.
- **Diagnostic logs:** bounded human prose owned by each app.
- **Tracing/profiling:** high-frequency optional instrumentation, armed
  against one workload.
- **Crash receipts:** frozen post-mortem tails and tombstones.
- **Counters/snapshots:** point-in-time accounting such as `sys_procs` v2.

The existing 32-entry textual denial ring remains a compatibility and
live-diagnostics surface for GOTOP until readers migrate. It is not the
authoritative ownership journal and does not satisfy the structured audit
acceptance contract; duplication during migration is intentional and
bounded.

A crash receipt may embed the relevant audit tail, but the receipt is not
the journal. GOTOP/OBSERVE may read the journal, but they do not own its
write path. This prevents the unified model from collapsing the audiences
`docs/diagnostics.md` deliberately separated.

### D7. The audit system is itself accounted, with numeric first budgets

The journal publishes events written, coalesced, overwritten, suppressed,
exported, bytes retained, and writer-cost measurements. Reader access
requires a new audit-reader grant/capability added through the ADR 0054
grant-model amendment path; this ADR does not pretend that capability
already exists. Audit-reader denials are denial-plane events, subject to
D5's anti-flood coalescing.

These are initial acceptance ceilings, **not measured results**:

| Path | Budget and method |
|---|---|
| journal record encoding | ≤ **104 bytes/record** |
| default ring payload | ≤ **5 planes × 192 records × 104 bytes** = **99,840 bytes** (97.5 KiB), aggregate across per-core shards, plus bounded control state; total resident audit state ≤ **128 KiB** |
| recorded write | added mean ≤ **500 ns/event**, p95 ≤ **2 µs/event**, measured with CNTPCT/CNTFRQ on the reference host |
| non-event guard on an uncovered hot path | added mean ≤ **100 ns/call**, same measurement method |
| sustained 1,000 audited events/s during fixed work | median CPU-time overhead **<1%**, 5 off + 5 on runs; the cost gate must name the fixed workload before claiming this budget |
| full 192-record drain from one plane | ≤ **1 ms** per drain on the reference host, measured separately from guest workload cost |

A slice that cannot measure against the relevant budget has not satisfied
the design. Budgets may be revised only by explicit amendment with measured
evidence, not silently missed.

#### D7a. Measured self-cost evidence (card #4034 amendment, 2026-12-02)

The measurement clock is explicitly amended for hot audit accounting: an
instrumented reference-host build observed back-to-back CNTPCT reads costing
about **1.2 µs each**, while the same CNTVCT read loop completed below one
24 MHz counter tick of resolution. Because CNTVCT is the architected
guest-visible monotonic counter and shares CNTFRQ, the journal's hot
timestamp/cost path and the benchmark now measure **CNTVCT/CNTFRQ**. This is
a measurement-clock correction, not a weakening of the numeric ceilings.

Final-shape K=3 observations on the reference host were:

| Measurement | K=3 samples (best used for the corpus baseline) | D7 ceiling |
|---|---:|---:|
| recorded-write mean | 106 / 99 / 124 ns (**99 ns**) | ≤ 500 ns/event |
| recorded-write p95 | 125 / 125 / 208 ns (**125 ns**) | ≤ 2 µs/event |
| non-event guard mean | 1 / 1 / 0 integer ns (**resolution floor 1 ns**) | ≤ 100 ns/call |
| sustained overhead at ~1000 events/s | 2289 / 130 / 23513 ppm (**130 ppm**) | < 10000 ppm (1%) |
| full 192-record drain, worst | 7 / 8 / 6 µs (**6 µs**) | ≤ 1 ms |

Observed verdict: write, guard, and drain costs satisfy their first ceilings
by wide margins. The sustained row's best median is **130 ppm** (about
0.013%), consistent with the independently measured write cost at the paced
rate, but its positive spread is dominated by virtual-host scheduler noise;
the corpus therefore carries a 2000 ppm regression budget and records the
spread rather than claiming that every wall-clock sample is noise-free. The
benchmark uses a transient in-memory fixture and never writes the live
evidence planes.

Card #4096's re-measurement with the M222b/c writers live exposed the fixed
work comparison's remaining validity hazard: the monitor thread originally
measured wall time while guest IRQs and scheduler preemption could interpose,
so single boots produced both clamped zero samples and samples above 11,000
ppm while the independently measured write cost remained about 120 ns/event
(about 120 ppm at 1,000 events/s). Masking local IRQs removed that guest-side
preemption but did not by itself make the comparison valid on a busy host: a
subsequent full `live-bench` diagnostic still observed sustained medians of
3634/11328/9343 ppm while write means were 119/119/113 ns. The benchmark
therefore now treats host and residual interrupt noise as additive positive
noise in 15 alternating IRQ-masked off/on measurements and compares the
cleanest minimum-duration slices. That row is a regression tripwire for large
fixed-work overhead; because the expected signal is only about 120 ppm, host
frequency variation can still clamp it to zero. The direct write-cost rows are
the quantitative D7 evidence, while the sustained row bounds larger overhead.
The first final-shape three-boot diagnostic observed write mean 122/121/122
ns, write p95 125/125/125 ns, guard mean 1/1/1 ns, sustained overhead 0/0/0
ppm at 948/1022/1013 events/s, and drain max 20/6/6 µs. Those observations
are measured evidence against the existing ceilings, not a basis for changing
the budgets: the high unmasked and IRQ-masked median samples were measurement
artifacts, not a writer-cost regression.

## Rejected alternatives

- **Audit every syscall.** That confuses activity with authority, imposes
  cost on all software regardless of risk, and produces mostly noise. The
  syscall tracer already exists for scoped investigation.
- **Audit every network send or file write.** Those are byte/packet-flow
  activity. The journal covers socket ownership and file-object mutation
  boundaries instead.
- **Replace ADR 0052 receipts.** The agent/assist lanes carry authenticated
  channel-specific evidence and are already accepted. The kernel journal is
  a parallel trust-depth lane, not a migration or repeal.
- **Serial logging as the audit journal.** Serial is invaluable evidence
  for gates, but it is a debug transport: interleaved, textual, lossy under
  volume, and expensive in hot paths.
- **Unbounded persistence to `/host`.** Host writes are boundary-crossing
  effects themselves; making every audited action synchronously cross that
  boundary recurses the cost and amplification problem. Persistence is a
  batch export decision.
- **Application self-certification.** An app can annotate why it acted,
  but authority and ownership are established by the kernel/service object
  graph. Self-reported text cannot prove either.
- **A variable-length string journal or silent interner.** Variable payloads
  make writer cost and retention unbounded; an interner whose entries can
  be evicted separately makes historical object identity ambiguous. The
  fixed canonical-key rule avoids both for the first object classes.
- **One merged diagnostics mega-surface.** The diagnostics census already
  rejected that shape: post-mortem, live-follow, channel-receipt, and
  scoped-workload readers ask different questions at different costs.

## Card split

1. **#3979 — bounded ring mechanics only.** Generic fixed-size record
   storage, per-ring sequence/read watermarks, overwrite/drop counters,
   retained-byte accounting, and host/unit tests. No event taxonomy, object
   identity model, owner/charging model, coalescing policy, syscall ABI,
   reader UI, persistent export, or live writer. Touches:
   `kernel/src/audit_ring.zig`, `build.zig`, and directly related tests.
2. **Event envelope and taxonomy.** Define the ≤104-byte packed encoding,
   principal/object/authority tokens, plane/object/verb/result/charge enums,
   global sequence/clock insertion, coalesced-count semantics, and encoding
   tests. Depends on #3979. Touches the audit envelope module and its tests.
3. **Object identity and first live writers.** Add any missing
   process/object generation needed by D3, then wire exactly one or two
   low-frequency kernel lifecycle or authority/denial decisions whose object
   identity already fits D3. Depends on card 2. Touches the audit scaffold
   plus the specific decision sites only.
4. **Loss policy and denial-flood proof.** Implement coalescing/rate-limit
   policy and tests proving a denial flood is confined to the denial plane,
   counted, and unable to evict authority/lifecycle/durable evidence.
   Depends on card 3. Touches the audit writer/policy module and tests.
5. **Batch reader surface.** Add the audit-reader grant amendment and a
   bounded batch read into GOTOP or a small audit CLI. Depends on card 3.
   Touches the grant model, syscall ABI if required, and the chosen reader.
6. **Durable-effect planes.** Wire settings publication and selected file
   object lifecycle events only after their binary identity and generation
   semantics are proven. Depends on card 3. Touches settings/file mutation
   sites.
7. **Cost gate.** Add the synthetic writer/overhead benchmark and a
   declarative gate proving the D7 budgets. May start after card 2 but
   cannot close until the first live writer exists.
8. **Later lanes.** Socket ownership, clipboard/drag, snapshot/restore,
   input/window routing, host integration, richer endpoint metadata, and any
   bug-report bundle are separate cards only after the earlier reader
   evidence exists.

## Acceptance

This decision is accepted when, for each object type explicitly wired at
that point, every retained or exported journal record provides structured
evidence rather than prose inference:

- which typed actor principal acted;
- which owner was charged;
- which compact authority basis permitted or refused the action;
- which typed object key and generation was acted on;
- whether the record represents one action or a coalesced aggregate;
- whether the represented decision was allowed or refused;
- what cost/unit delta the record charged;
- where the record sits in the global journal-acceptance order.

For suppressed, coalesced-away, or overwritten input, the journal must
instead expose counters, coalesced counts, watermarks, and sequence gaps
that bound the loss. It must not claim to recover per-action actor, object,
authority, or charge facts that were never retained or were evicted before
export. The implementation must also show what the audit machinery itself
cost against D7's numeric budgets.

The journal must also answer whether its visible tail is complete. When it
is incomplete, counters and global-sequence gaps must bound and expose that
incompleteness; the design does not claim to recover the contents of
evicted records.
