# ADR 0042 — Init and service manifests

- Date: 2026-10-05
- Status: Proposed; owner approval in design sitting 1 is pending.
- Cards: M92 index #1985; #1986–#1991.

## 1. Format

Choose JSON v1, syntax-checked by Go's standard `encoding/json.Valid`
(Go license: BSD-3-Clause), then read by a bounded schema reader we own.
No third-party parser or dependency is added. TOML would
require owning a parser, including its escaping, arrays and type rules;
there is no in-tree TOML parser (observed). JSON supplies the syntax rules
and lets GOSET emit indented, human-readable objects with a schema writer.
GOSET need not preserve comments, which JSON intentionally does not allow.

The existing settings `key=value` and app pipe-row formats are not chosen:
dependency and argv arrays need an additional escaping grammar, nested
restart policy needs new conventions, and unknown keys must fail closed,
not be ignored as app-manifest tails are. This is a configuration format,
not a shell command language.

Observed throwaway builds use the same pinned Go 1.27.1 Virelai fork,
`GOOS=virelai GOARCH=arm64 CGO_ENABLED=0`, `-ldflags '-s -w'` and the
2,097,152-byte app ceiling:

| Probe pair | Baseline ELF | JSON ELF | Added bytes | Ceiling |
|---|---:|---:|---:|---|
| `fmt` + typed `json.Decoder` | 1,441,952 | 2,359,456 | 917,504 | Refused, 262,304 over |
| `println` + `json.Valid` | 1,179,808 | 1,704,096 | 524,288 | Fits, 393,056 spare |
| SDK file-read + complete `svcmanifest` parse/format probe | 1,245,344 | 1,704,096 | 458,752 | Fits, 393,056 spare |

A minimal typed `json.Unmarshal` also produces 2,359,456 bytes, even
without explicit `fmt`. Therefore choose the scanner plus owned schema
reader, **not** the reflect-based decoder. The reader handles strings,
arrays and objects after syntax validation, caps nesting, and admits only
the v1 fields. GOSET must use the bounded schema writer, not pull in the
oversized decoder/encoder closure. We own 173 physical lines in `json.go`
(bounded JSON value/string reader), 78 in `format.go` (schema writer), and
319 in `manifest.go` (public types, named refusals and schema validation).
Counts include blanks/comments. Standard `json.Valid` syntax scanning is
not copied or counted as owned parser code. The complete probe ran under
VZ: all 21 fixtures were accepted/refused by their expected names and the
three valid documents survived format/parse round trips (observed).
That does not prove the eventual INIT.ELF plus graph and supervisor fits.
No TOML implementation is adopted, so TOML bytes and owned lines are
unmeasured, not zero.

## 2. Location

Choose one bounded document, `/host/INIT/SERVICES.JSON`. GOSET publishes the
whole document through `vi.WriteFileSafe`; init polls it once per tick,
validates a complete replacement before applying anything, and retains the
last valid running configuration on reload refusal. No per-service setting
keys, directory discovery or new syscall is needed.

| Option | Implementation cost | Runtime cost / reload |
|---|---|---|
| ESP | New bootloader read, length/bounds in ADR 0002 handoff, kernel exposure to EL0, image staging and tests; EL0 cannot currently read it (observed). | Boot-only immutable snapshot; GOSET would still need a `/host` overlay and two-source precedence. |
| `/host/INIT/` | Existing file ABI plus bounded read, whole-document validation and crash-safe write; configs already use `/host` (observed). | One read per second by a windowless init; mutable, no handoff or image changes. |

## 3. Input contracts (published before implementation)

M92b defines these locally in `svcgraph`; M92c defines its policy locally in
`supervise`. Neither imports `svcmanifest`. M92e explicitly adapts the
validated manifest into these types. Seconds are monotonic whole seconds,
not nanoseconds or wall-clock epochs.

```go
// package svcgraph
const MaxNodes = 16
const MaxEdges = 64 // total requires + wants references, before optional drops

type Node struct {
    Name     string
    Requires []string
    Wants    []string
}
type Plan struct {
    Order         []string
    Prerequisites map[string][]string
}
type Diagnostic struct {
    From, To string
    Reason   string // "missing-want" or "cyclic-want"
}
func Resolve(nodes []Node) (Plan, []Diagnostic, error)

// package supervise
type Policy struct {
    Restart      string // "never", "always", "on-failure"
    BackoffBaseS uint64
    BackoffCapS  uint64
    MaxRestarts  uint32
    Window       uint64 // whole seconds
}
```

Graph order uses lexical names for ties. Required edges must resolve; a
missing want is diagnostic only. Admit wants in lexical `(From, To)` order,
dropping an optional edge if it would close a cycle, and report the edge.
Prerequisites contain retained required and optional edges, sorted by name.
Counts include duplicate references: duplicates are invalid, not free
edges. A service cannot repeat a dependency across requires and wants.
Enabled services alone enter the graph; a required disabled service is
missing, not silently enabled. Required cycles refuse boot by name.
These are algorithm bounds, not resident-process admission: the v1 manifest
is stricter at three records and six references (§4). The graph's independent
16/64 bounds allow M92b's required four-node diamond test and headless graph
tests without falsely granting more desktop task capacity.

For `never`, all four numeric policy fields are zero. For `always` and
`on-failure`: `1 <= BackoffBaseS <= BackoffCapS <= 3600`,
`1 <= MaxRestarts <= 32`, and `BackoffCapS <= Window <= 86400`.
Restart attempt 1 uses exponent 0, so its delay is base plus integer jitter
in `[0, base)`. Saturate doubling at cap before adding jitter; never shift
or multiply unchecked. `MaxRestarts` counts restart attempts in the
rolling `Window`; the next failure after that allowance is exhausted enters
`failed` without another spawn. A stable run lasting `Window` resets the
backoff streak. Supervisor stops are not failures, external status 137 is.
The counter starts at zero at supervisor startup, not at manifest reload;
unchanged services keep their counters. A failed spawn is a failure, not a
successful restart; it consumes an attempt when retrying.

Readiness in v1 means a successful exec pid present as running in the
process table on the next poll, not an application-specific serial marker
or proof of a usable window. Before first start, hold dependents until all
resolved prerequisites are running. If a prerequisite dies after a
dependent starts, keep that dependent running; hold subsequent dependent
starts/restarts until the prerequisite returns. A completed `never`
one-shot with status 0 remains satisfied. Failed/disabled required
prerequisites do not become satisfied by disappearance.

## 4. Document and fields

Top-level JSON object: `{"version":1,"services":[...]}`. The document is
at most 8192 bytes, with 1–3 service records and at most 6 total dependency
references. Unknown keys, duplicate JSON object keys, null fields,
unsupported versions, trailing documents and malformed JSON refuse the
whole document. No partial parse or partial activation.
Reader nesting is at most eight levels; raw UTF-8 and escaped surrogate
pairs must encode Unicode scalar values. Non-scalar escapes refuse rather
than silently replacing bytes in configuration.

Each service requires `name`, `argv`, `restart` and `class`. `name` is the
receipt label: `[A-Za-z0-9._-]{1,28}`, excluding `.` and `..`, unique and
case-sensitive. `argv` is the complete argument vector: element 0 is the
share-root binary basename, ending in `.ELF` or `.BIN`. There are 1–8
elements, each at most 255 UTF-8 bytes with no NUL; init calls
`vi.Exec(argv[0], argv[1:]...)`. The kernel adds argv[0], so passing eight
extra arguments would overflow even though `vi.Exec` accepts eight
(observed source).

`requires`, `wants` and `caps` default to empty arrays. Dependency labels
obey the name grammar. `restart` is an object with `restart`,
`backoff_base_s`, `backoff_cap_s`, `max_restarts` and `window` matching §3;
the four numeric keys default to zero for `never` and are required positive
for restarting policies. `class` is `boot` or `on-demand`. `enabled`
defaults to true; GOSET persists it in this same document. Init starts
enabled services of either class; on-demand means live-toggleable, not
socket activation.

`caps` uses `file window audio timer memory process debug net term`, without
duplicates. It is declarative only: slot 28 preserves the creator's uid and
caps and cannot drop either (observed). It grants no authority. `env` is a
v1 non-goal and is refused as an unknown key. The existing monitor envp
path can seed init itself, but `vi.Exec` cannot pass child environments.

The host/guest API is `Parse([]byte) (Manifest, error)`,
`Validate(Manifest) error`, and `Format(Manifest) ([]byte, error)`.
`Format` writes explicit enabled state and stable indented field order,
preserves decoded argv bytes, and refuses an output over 8192 bytes.
Consumers use `*svcmanifest.Error.Code` for named refusal, not a
substring of its message. Errors expose field names, not config contents.
The 18 refusal classes each have a negative fixture; three valid fixtures
cover seat, completed one-shot, and restarting/missing-optional scenarios.
Missing required nodes and required cycles are `svcgraph` refusals after
schema validation, never an accidental second graph implementation here.

## 5. Task budget

The kernel limit remains 16. Source records primary + sysmon + template as
three tasks at `GOMAXPROCS=1`, and four at the default 2 (observed comments
and runtime setup; the M92 cold-boot footprint is still inferred).
M92e seeds **init only** with `GOMAXPROCS=1` before runtime startup via the
existing kernel `exec.set_envp` path. Calling `runtime.GOMAXPROCS(1)` later
does not prove an already-created M has disappeared. Child env propagation
is not assumed.

| Resident | Tasks |
|---|---:|
| Kernel monitor + worker + idle | 3 |
| Init, startup GOMAXPROCS=1 | 3 |
| GOTABWM, unchanged default GOMAXPROCS=2 | 4 |
| Its GOSH, unchanged default GOMAXPROCS=2 | 4 |
| N additional native, single-task services | N |
| Total | 14 + N ≤ 16 |

Thus **N ≤ 2 single-task native services; N = 0 additional default Go
services** on the seated desktop. The schema cap is 3 (seat + two services);
GOSH remains seat-owned, never duplicated by init. This is not a promise
that any arbitrary three binaries fit. Init must conservatively reserve
the seat's shell and admit `.ELF` at four tasks, `.BIN` at one only for
known single-task fixtures; refuse activation as `task-budget` before
spawn otherwise. Disabled services consume no tasks. A no-seat gate can
exercise Go supervisor/child fixtures within its separate budget. Dynamic
desktop clients share the same finite pool, so a spawn refusal is handled
honestly, never by raising `max_tasks`.

### Amendment (2026-10-25, card c of the gated-fleet arc, #3435): admission bound 16 -> 18

The 16 bound above derived from `max_processes = 16`; M129b (#2611) grew
the kernel task pool to 64. Init's conservative accounting is unchanged —
kernel 3, init 3, seat-owned GOSH 4, the seat's own 4 — and the bound now
admits **one** additional default-GOMAXPROCS `.ELF` service beside the
seat: total 18, leaving 46 pool tasks for dynamic desktop clients. The
shipped manifest's `httpd` row is the first such service (`enabled:
false`; opt-in boots admit it). A second added ELF, or a managed service
beside a serial login shell, still refuses `task-budget` before spawn.

### Amendment (2026-12-04, card #4109): measured costs replace the fixed bound

The fixed 18-task total is retired. Admission now prices three resources
for every enabled row before any spawn: scheduler tasks, resident memory
pages, and the page-table pages owned by one user root. Boot and reload use
the same solver; there is no separate reload arithmetic.

The machine bounds are the measured capacity table, not policy constants
invented for the manifest size: 64 scheduler tasks, 512 page-table pages,
and the pooled allocator page denominator from `sys_procs` v2
(`total_pages`). That denominator includes the pages excluded for the live
kernel image, boot stack, handoff, and captured memory map. INIT therefore
charges a named **kernel memory reserve of 8,192 pages (32 MiB)** before
any service arithmetic rather than spending excluded memory. The reserve
matches the architectural 32 MiB loader sanity ceiling, with margin for
the boot stack, handoff, captured memory map, and small fixed commitments;
live-supervise reads the real `pages` excluded count and fails if it grows
past the reserve. A v1-only `sys_procs` kernel exports no machine
denominator at all. There is no fallback memory size: memory capacity is
zero for admission on that path, so the refusal is numeric and safe on a
small guest rather than borrowing the compiled 512 MiB shape.

A default compiled `GOMAXPROCS=2` Go runtime costs `GOMAXPROCS + 2 = 4`
tasks; startup `GOMAXPROCS=1` costs 3. Memory arithmetic is physical, not
just the `sys_procs` row: the row includes the primary task's 48-page
(192 KiB) kernel stack, while every additional admitted task owns another
48-page kernel stack. The solver adds `(tasks - 1) × 48` pages to the
measured resident footprint. A default runtime is therefore 4 tasks,
1,606 memory pages (1,462 measured resident pages plus three extra kernel
stacks), and 32 page-table pages. The desktop reserve is named
**desktop9**: nine such dynamic default-Go desktop runtimes. It is derived
from the capacity table's roughly-15-runtime bound — about three runtime
equivalents are already committed to init, the seat and its shell, three
are the managed service lane, and nine remain the interactive desktop. The
reserve does not scale down on `--memory-mib`: when the machine cannot
hold it, that dimension's post-reserve budget is zero and admission
refuses rather than pretending the interactive desktop still has its
reserve.

Fixed commitments are the kernel's 3 tasks and 40 fixed page-table pages
(the rounded-up 38-table occupancy observed before user roots), init at
3 tasks, and the seat-owned shell reserve at one default runtime. Init is
priced at one conservative default-runtime memory/root measurement plus
its two extra task kernel stacks; the shell reserve is one full default
runtime. A serial login shell charges one additional default runtime. The
seat is charged from its actual `.ELF` image even when the fallback
native seat is in use, and a schema-v2 `mem.pages` declaration on the seat
is charged exactly like a service declaration. Unmeasured `.ELF` services
are likewise image-measured rather than charged the flat default. The
two known single-task native fixtures keep their measured one-task shape
but otherwise use the conservative memory default and the small-native root
cost.

A schema-v2 `mem.pages` ceiling is a maximum on charged dynamic pages. It
conservatively adds that whole dynamic envelope to the measured baseline,
plus two kinds of growth the ceiling itself does not report: the kernel's
overflow ownership-record pages after the inline 4,096-entry dynamic-page
record (one page per 509 overflow entries), and the post-spawn page-table
placement allowance the kernel arms with the ceiling. Admission does **not**
assume contiguous demand placement: a hinted or demand-faulted page may land
in any legal 2 MiB slot, where one sparse page can otherwise force one fresh
L3 table. Instead, the kernel makes the placement bound real.

When a nonzero memory ceiling is armed (at spawn before the first user-mode
instruction, or later through the memory rlimit), the process root receives a
dynamic table budget of

```
ceil(mem.pages / 512) + 16   table pages, saturated at the 512-page carve-out
```

Every persistent intermediate or leaf table allocated after exec for a user
leaf in that root — demand-zero populate, `MAP_POPULATE`, shared-anonymous
surface placement, or COW copy — counts once against that budget, regardless
of level. The count is retroactive in the same shape as dynamic `mem_usage`:
placement materialized while the process is unlimited remains counted when a
ceiling is later armed, and raising, lowering, removing, or restoring the
ceiling never resets it. Tables already built into the root at exec are not
in this budget; they are the separately measured root cost. A table
allocation over budget refuses the mapping; when pre-existing placement
already exceeds a later-armed budget, that existing memory is not revoked but
no further table growth is admitted. A demand/COW fault records the same
memory-ceiling refusal latch as a dynamic-page refusal, so the service still
reaps as status 140 rather than silently consuming desktop9's reserve.
Unmapping does not re-open budget units because empty intermediate tables
remain linked in the root until the whole root is torn down.

The packed term is the contiguous envelope: one L3 leaf table covers 512
user pages (2 MiB). The fixed **sixteen-table placement margin** is the bounded
fragmentation contract, not a worst-case sparse charge: as many extra leaf or intermediate
table allocations as the kernel's existing sixteen mmap-region slots. Placement
more fragmented than that is outside a memory-conforming service's declared
envelope and is refused at runtime. INIT charges exactly
this kernel-enforced budget in the `table-pages` dimension. Contiguous growth
is therefore not charged the one-table-per-data-page sparse worst case, while
the review probe's 384-page/2-MiB-stride shape can materialize at most the
seventeen charged table pages for a spawn-armed `mem.pages=384` ceiling rather
than 384 uncharged leaf tables. When the ceiling is armed later, the pre-arm
count is included before any further growth decision rather than restarting
the envelope.
`cpu.ticks` is a throughput limit, not a concurrency cost, and is not part
of admission.

Card #4109's live-supervise measurement boots started each shipped network
service alone after a quiet seat-only baseline. The measured inputs and
solver costs pinned in init are:

| Service image | Tasks | `sys_procs` resident pages | Solver memory pages | Page-table pages |
|---|---:|---:|---:|---:|
| `GOHTTPD.ELF` | 4 | 755 | 899 | 31 |
| `FLINTD.ELF --advertise=flint` | 4 | 995 | 1,139 | 32 |

The task figure is the process's primary task plus its service-named
thread rows in the kernel `tasks` output after the listener is ready,
corroborated by the quiet pool delta; the table figure is the
baseline-to-listening `resources` delta; the resident-page figure is the
service row in GOTOP's `sys_procs` v2 snapshot. Solver memory is the
resident figure plus the three extra 48-page thread kernel stacks.
FLINTD's table delta was observed at 31 and 32 pages across boots; the
solver pins the upper envelope, 32. Live-supervise re-checks these figures
against the pinned upper bounds (with a small lower tolerance for runtime
variation), checks the allocator exclusion reserve, and exercises a
numeric over-budget reload refusal before a kill or replacement spawn.

Unmeasured `.ELF` admission reads the same 16 KiB ELF header window the
streamed loader reads and applies the loader's own static contract: at most
three ordered PT_LOAD segments, W^X placement, initialized bytes bounded by
32 MiB, mapped bytes bounded by 64 MiB, and gap-segment placement below 256
MiB. A contiguous static image is charged for the page-rounded sum of its
segment `memsz` fields. A gap image's span also includes demand-zero tail
pages and the last segment's 4 KiB argv/env cover. The root-table charge
counts every distinct 2 MiB leaf-table slot touched by those spans; low image segments share the intermediate low-address
walk already present in the measured default Go root. A PT_INTERP image also
measures its interpreter and includes the fixed 128-page runtime-library
pool. INIT adds the measured image cost to the default Go runtime cost
without claiming any image credit inside that baseline, so even a small
image is priced conservatively and a legal tens-of-MiB image is charged for
its real span. When a schema-v2 memory ceiling is declared, only the
exec-resident file and argv runs are charged as image memory and only their
initial leaf slots as image root cost: the demand-zero tail is a charged
dynamic page when faulted, and its post-spawn table growth is already inside
the ceiling's declared dynamic memory/table envelope. Without a ceiling the
whole mapped span and every leaf slot it can materialize are charged up
front. An unreadable header, an invalid image, or an unmeasurable
interpreter uses the loader-envelope fallback of 32,902 image memory pages
and 128 leaf slots. This is deliberately conservative rather than an exact
idle-resident prediction: it prices the
memory and table capacity the legal image can materialize even when no
memory ceiling is armed.

Image policy uses the loader's canonical ASCII filename identity: the
host-share filesystem resolves names case-insensitively, so `gosh.ELF`
is the same seat-owned shell as `GOSH.ELF` and the measured network-service
rows match case variants too. Unknown native `.BIN` images remain
fail-closed: they are charged the whole scheduler pool as an upper bound,
so the numeric task check refuses them before spawn rather than inventing
a small measured cost. `GOSH.ELF` is not an admittable secondary service
either: the shell is seat-owned, so a duplicate row receives the same
fail-closed numeric refusal.

A budget refusal keeps the stable `task-budget` prefix and names the first
exhausted dimension with three numbers:

```
task-budget <dimension> used=<committed> needed=<candidate> available=<remaining>
```

`used` is the committed cost before the candidate row, `needed` is that
candidate row's incremental cost, and `available` is the remaining budget
after the kernel and desktop9 reserves. Dimensions are checked in the
order `tasks`, `memory-pages`, `table-pages`, and rows are committed in
manifest order. For example, when the live measurement fixture's seat
image measures 9,074 memory pages, its over-budget `GOHTTPD.ELF` row
declares `mem.pages=130000` and refuses as
`task-budget memory-pages used=13844 needed=131147 available=94261`.
Because unmeasured ELF cost is image-dependent, numeric examples must name
their measured fixture rather than using one flat image-independent row.
The committed figure is derived from the staged seat image, so it moves with
that image; `used` and `available` move one-for-one while `needed` remains
the candidate row's cost. The live-supervise gate checks the exact triple
against the staged image rather than pinning one historical seat measurement
as a constant. The numeric refusal is produced before any exec or kill, so
an over-budget boot or reload has no partial activation.

## 6. Enable key, fallback and reload

M92e alone adds the boolean `init` settings key, compiled default on at
that card's boot flip. `init=off` retains today's `wm` autostart unchanged.
Keep `wm=gotabwm|tabwm|none` as the reachable fallback, including the
explicit shim-only `none` used by gates. This ADR/card does not flip boot.

Missing, oversized, invalid, required-cyclic, budget-invalid or unstartable
boot configuration prints `init: refuse <named-reason>` and falls back to
the configured direct `wm` path. Init must relinquish tasks before the
monitor starts fallback; never start two seats. Failure of init itself
before a live seat also returns ownership to the monitor. M92e proves this
handshake, rather than inferring success from an exec pid.

On reload, refuse an invalid replacement and retain the last valid set.
Persist boot-class changes but name them as applying next boot; only
on-demand changes apply live. Stop dependents before prerequisites for
explicit disable; unchanged service identity/policy retains counters.
No reboot or settings pub/sub window is required.

## 7. Receipts

On each failure call `vi.WriteCrashReceipt(service.Name, outcome)` with
`restart=<k>/<max> status=<code> backoff_s=<d>`. `k` is the number of
restart attempts consumed in the current rolling window, not lifetime
process launches; the initial launch is 0. The fifth scheduled retry is
5, and exhaustion keeps that value without pretending a sixth was started.
`d` is the chosen jittered delay, or zero when no retry is scheduled.
`never` failures use `restart=0/0`. Record failure of the write on serial.

Retention is latest-only per service name, not a receipt per attempt.
Both logs and receipt discovery have a 16-entry directory window
(observed); at most three stable service labels consume it. Renaming
services must not generate unbounded labels: do not rotate names on
restart, do not prune other apps' files, and report directory/write errors
honestly. This does not reserve all 16 labels for init.

### Amendment (2026-12-01, #4006): schema v2 resource ceilings and output tails

Schema **v2** is additive. A v1 document remains exactly v1 and refuses the
new keys as unknown; a v2 service may omit every resource object and keeps
v1 behavior. The optional objects are:

```json
"mem": {"pages": 384},
"cpu": {"ticks": 900},
"log": {"bytes": 512}
```

Each object has exactly one unsigned integer key. Zero, fractional,
negative, wrongly typed, missing-scalar and overflowing values refuse the
whole document as `bad-resource`; unknown keys inside the object remain
`unknown-key`. Bounds are `pages <= 262144` (1 GiB in 4 KiB pages),
`ticks <= 8640000`, and `bytes <= 8192`. Resource fields are part of
service identity for reload: changing one replaces the supervised child
through the normal drain/restart path rather than mutating a live process.

The kernel's existing slot-54 `sys_setrlimit` is deliberately **self-only**:
init cannot arm an already-selected child after exec, and this amendment
does not add a kernel parent-arming syscall. Supervision therefore uses an
explicit delivery contract. When either ceiling is configured, it appends
one final argv element of the form
`__virelai_limit_v1:mem=<pages>,cpu=<ticks>` after the manifest argv. A
resource-limited service binary must parse that contract and call
`sys_setrlimit` for each nonzero value before performing workload
allocation. The contract reserves one of the kernel's eight argv slots.
A binary that does not implement the contract cannot honestly be called
limited; resource-aware fixtures implement it, and the schema/bounds are
still enforced fail-closed. Kernel enforcement is the existing memory and
CPU path: refused memory charges reap status 140 and exceeding CPU ticks
reaps status 141. Those statuses are ordinary child exits for restart
policy, so `always`/`on-failure` still consume budgeted restarts and write
the normal receipt.

#### M219a kernel substrate amendment (2026-12-02, #4041)

ADR 0007 now defines the kernel's atomic slot-28 v2 spawn-time ceiling
request. It is the mechanism a supervisor can use to arm schema v2
`mem.pages`/`cpu.ticks` before the child enters user mode, while preserving
self-only slot 54 and without adding a mutable arbitrary-pid syscall. The
schema meaning, bounds, restart identity rules, and refusal statuses above
are unchanged; adopting the kernel request in init's launcher is a separate
userland change, not retroactive evidence that the argv contract has already
disappeared.

#### M219b userland adoption amendment (2026-12-03, #4042)

INIT's supervisor now uses the slot-28 v2 request for managed spawns.
`mem.pages`/`cpu.ticks` become flag-selected ceiling overrides in the same
request that carries any stdout-capture stream binding, while the manifest
argv is passed exactly with no trailing control element. The
`__virelai_limit_v1` delivery contract is retired: service binaries are not
required to parse it or self-arm, and the argv slot it consumed is restored.
Schema-v2 grammar, bounds, document bytes, reload identity rules, refusal
statuses, and output-tail behavior are unchanged; the kernel request, not
service cooperation, arms the enforcement ceilings.

A nonzero `log.bytes` captures the child's stdout (stream 1). The pinned
Go runtime's fatal/pre-crash output also uses stream 1 on Virelai, so this
captures Go panic output even though stream 2 remains inherited. Because
an APPLOG label cannot be opened before the first child row exists, stdout
is first spooled to the transient scratch path
`/host/INIT/SVC-<service>.OUT`, recreated empty for each incarnation. That
scratch spool is not the bounded artifact and is deleted after successful
publication. On every observed exit, including an explicit stop, the
supervisor reads only the final `log.bytes` bytes and crash-safe-publishes
exactly those bytes to `/host/APPLOG/<binary-stem>.TAIL`. The file has no
header: the byte cap is the whole durable artifact's cap, while status and
restart accounting remain in the CRASH receipt. Tail publication failure is
reported on serial but never changes restart policy or converts a stop
into a failure. APPLOG/CRASH label authorization is unchanged; publication
happens only after the supervisor has spawned the row that proves the
label. The label namespace is the binary stem, so two services sharing one
binary also share one tail file; per-service separation would require a
kernel-side label widening and is out of scope here.

## 8. Card split and acceptance

Final coordination Touches, with no recursive globs:

| Card | Touches |
|---|---|
| M92a #1986 | `docs/decisions/0042-init-and-services.md, user/go/svcmanifest/*, tests/fixtures/init/manifests/*` |
| M92b #1987 | `user/go/svcgraph/*` |
| M92c #1988 | `user/go/supervise/*, user/go/svfixture/*, tools/go/build-svfixture.sh, tools/gate/specs/live-supervise.spec` |
| M92e #1989 | `user/go/init/*, tools/go/build-init.sh, kernel/src/shell.zig, kernel/src/settings.zig, kernel/tests/shell_test.zig, user/go/settings/*, tests/fixtures/init/boot/*, tools/gate/specs/live-boot-order.spec` |
| M92d #1990 | `user/go/goset/*, user/go/init/*, tools/gate/specs/live-supervise.spec` |
| M92f #1991 | `tools/gate/specs/live-boot-order.spec` |

M92a/b/c run concurrently with disjoint files. M92e waits for all three
merges. M92d waits for M92a/c/e; it does not use per-service settings keys.
M92f waits for M92c/e and #1978's merged scheduler repair. M92d and M92f
are disjoint. No shared staging-tool changes are hidden in these lists.

Acceptance belongs to the cards: manifest fixture refusals and host
regression (a); deterministic graph tests and five-minute fuzz (b);
policy tests plus `live-supervise` (c); GOSET live/deferred/corrupt reload
runs (d); declarative cold boot, fallback and seat regressions (e);
mid-boot kill/order/receipt runs on main (f). The owner approves design
here and acceptance on #1985; agents never infer a human verdict.

### Design sitting 1 prompts

**Format:** JSON, standard syntax scanner plus a bounded owned schema reader.
Approve JSON and its measured app-size cost, or state the objection?

**Location:** one crash-safe `/host/INIT/SERVICES.JSON`, polling reload.
Approve `/host` rather than an immutable ESP plus mutable overlay?

**Budget:** 14 baseline tasks, at most two single-task native services.
Approve this bounded v1, with no extra default Go daemon on the desktop?
