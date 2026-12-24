# Testing milestones — archived verification narratives

> **History, not current procedure.** These sections were moved out of
> [`docs/testing.md`](../testing.md) because the live gate specs and
> [`docs/status.md`](../status.md) supersede them. For current verification
> classes, policy, runnable commands, and the live gate sequence, read
> [`docs/testing.md`](../testing.md). The milestone expectations below are
> historical and must not be treated as current state.

## Guest self-test (M61) — the split of labor

ADR 0031 ([`decisions/0031-guest-selftest.md`](../decisions/0031-guest-selftest.md))
moved part of the evidence into the guest. The rule, in one table:

| Lives | Who |
|---|---|
| Boot, VZ death, host-injected HID, framebuffer goldens, hypervisor restore | **Host** class-B spec (keep `just gate`) |
| Syscall ABI, files, windows, clocks, "did this app actually compute" | **Guest** `GOSELF.ELF` writes `/host/SELFTEST/…` |
| Pass/fail of the run | Host reads those files (and one serial summary line). Serial is the heartbeat, not the proof. |

- The share layout is `SELFTEST/IN/` (host-seeded fixtures),
  `SELFTEST/OUT/` (guest receipts) and `SELFTEST/REPORT.txt` (the guest's
  report) inside the per-run `--cvc-file` share — the host `cat`s them on
  macOS. Nothing for this arc is packed into `disk.img`, and the guest
  reads intake fixtures from the share rather than carrying them.
- **Intake (M61c, #1383) is the anti-embedding test.** The spec seeds TWO
  fixtures with different bodies (`IN/fixture.txt` = the canonical bytes,
  `IN/altered.txt` = the same bytes with one character changed) and the
  `intake` / `intake-altered` cases copy the bytes they actually **read**
  to `OUT/fixture.copy` and `OUT/altered.copy`. The host byte-compares
  those copies against the files it wrote, so an app that answered from a
  constant compiled into the binary cannot pass, and mutating the seeded
  file makes the case FAIL (`read returned <n>B of zeros (issue #1391)`
  when the channel itself is the problem). Writes stay out of `IN/`:
  the spec also asserts both fixtures are unchanged after the run.
- **The read path's defect is fixed (#1391, ADR 0032).** A kernel→user copy
  into a page EL0 had never written used to be silently lost — the syscall
  returned the right byte count and the app read zeros (M61b: an all-zeros
  `APPS.TXT` read and a zeros read-back of a file the guest had just
  written). It was never the host file channel (the runner's stdout shows
  the bytes served) nor the guest's write path; the destination page
  resolved for EL1 into the kernel's EL1-only identity overlay, so the
  store reached a physical address no EL0 access could see. The copy path
  now resolves each destination page in the process's own root before
  storing (`exceptions.populate_user_page`; `unbacked` in the monitor's
  `uaccess` line counts refusals and must stay 0). `user/go/selftest`'s
  workaround is **deleted** — the intake case reading a host-seeded fixture
  into a fresh buffer is the regression test, so do not add retries,
  warm-up writes or buffer reuse there, and M61d (create/write/read-back)
  can rely on fresh buffers.
- **The file-ABI pack (M61d, #1384) is the file channel's evidence.** Four
  cases on the share under `OUT/`: `file-roundtrip` (create, write, close,
  reopen, read back the exact bytes), `file-truncate` (write 840 B, shrink
  through the same write handle to 105, read the prefix), `file-delete`
  (delete, then a read-only open must fail) and `file-list` (a listing sees
  `OUT/LIST/listed.txt`, and does not once it is deleted). Each case leaves
  a one-line `OUT/file-<case>.ok` receipt **and** — where bytes came back —
  a `.copy` of the bytes it **read** (`roundtrip.copy` 525 B,
  `truncated.copy` 105 B). The spec byte-compares all of it, and then checks
  the share's own directory state independently of the receipts
  (`OUT/deleted.txt` absent, `OUT/LIST` empty, `OUT/truncate.txt` holding the
  reconstructed prefix). A run with right-length-but-wrong bytes keeps every
  receipt and both serial verdicts green and still fails: the reported
  verdict is never the proof, the bytes are. Watch the coupling — the
  payloads are reconstructed on the host from one expression
  (`b"goself file abi line\n" * n`), so changing that unit in
  `user/go/selftest` means changing the spec.
- `file-list` lists its own subdirectory (`OUT/LIST`), not `OUT/`:
  `sys_dir_list` clamps to 16 rows, and `OUT/` holds far more than that by
  the time the case runs, so listing it would make the verdict depend on the
  alphabet. That subdirectory is also what exercises the guest's own `mkdir`
  for real — the MODE_DIR row needs `MODE_WRITE|MODE_CREATE|MODE_DIR`
  together, and only the host-side `makedirs` had been keeping the app's
  bare-MODE_DIR call from being silently EINVAL.
- **The window receipt (M61e, #1385) is a read-back, not a restatement.** The
  `window` case fills and presents the app's own tabapp window (failing on
  either return) and writes `OUT/window.txt` — `case window win=<id> w=<W>
  h=<H> present=ok` — where `w=`/`h=` come from `sys_win_query`, the kernel's
  record of the window, read back into a fresh buffer (the same kernel->user
  path as the other read-backs). The spec matches the line (its id is a
  runtime value) and then holds it to the two reporters of that window which
  are not this process: the kernel's own open-attribution marker
  `open: id=<N> owner=<pid> rect=<x>,<y> <W>x<H> ws=<k>` (`driving_award.zig`,
  issue #990) and TABWM's `tabwm: tab-switch idx=<i> id=<N>`. All three ids
  must agree.
- The geometry carries a second assertion worth understanding before changing
  anything: GOSELF opens at 32,32 640x400 and the kernel logs exactly that,
  but TABWM then proposes the tab-aware content viewport (180,0 1100x720 —
  tabwm's `compute_tab_viewport`), so the receipt must report **1100x720**. The
  spec fails on a receipt that repeats the open rect, which is what a case
  restating its own request would do — a number the kernel's open line
  contains. Change the WM's viewport policy and the SPEC is what changes; the
  app stays a probe. This is emphatically **not** a framebuffer golden (the
  card's non-goal): no pixels are read, no PNG is compared, and the case knows
  nothing about what the window looks like. Framebuffer goldens stay host-side
  (`vgate_assert snapshot`) for r3d and friends.
- **`share-equals` / `share-contains` (M61f, #1386) read the armed share
  directly**, so a spec that only needs to compare share bytes needs no
  `python` assert at all — and the harness lifts the compared file into
  `artifacts/` itself (a hand-written python block has to do that copy, and
  that copy is what survives `gate_end`). `go-selftest.spec` is the pilot:
  `share-equals` owns `REPORT.txt` and the host-seeded `IN/fixture.txt`,
  `share-contains` owns the guest's summary count, and the `python` assert
  keeps only what the kinds cannot express (the share's directory state and
  the window cross-checks against the serial log). Both kinds **fail closed**:
  an unarmed share, a missing `RELPATH`, and a mismatch are FAILs, never
  skips — a share assert that silently passed is the false PASS the kinds exist
  to remove. See `tools/gate/SPEC.md` for the argument forms; note that
  `share-equals` resolves an existing `$RUN_DIR` file as the fixture and
  anything else as a literal.
- The serial contract is one summary line, `selftest: FAIL n=<N>` (N=0 on
  success), printed after `REPORT.txt` is closed; the report's
  `summary cases=<n> failed=<k>` must agree with it, and a run whose
  summary never appears is a failed run.
- One thin spec (`go-selftest`) boots the app. Do **not** add a
  `live-foo.spec` for a case that belongs in GOSELF, and do not retire a
  `live-*` spec until a later card shows the self-test case is strictly
  stronger. TLS/SSH/net responders stay host-side.
- The per-run share is deleted at `gate_end`; any file the host compares is
  copied into `artifacts/` first (`artifacts/go-selftest-report.txt`, …).

## Fuzz fleet (M70a, issue #1453)

Two seeded, host-only corpora — both class A, no VM, no device:

- **`kernel/tests/fuzz_test.zig`** (runs inside `bash tools/verify-unit-tests.sh`
  / `zig build test`): drives the ADR 0007 dispatch seam with hostile
  argument tuples over every slot in and just past the namespace — an
  out-of-namespace or reserved row must answer exactly `-ENOSYS`, most
  hostile tuples must produce a documented errno or the ABI's `0`, and no
  call may leave a service-domain lock held or move the caller. A separate
  live-EL0 sweep drives the 24 slot/argument positions the syscall suite
  already pins as buffer-carrying (`uaccess.diagnostic_unmapped`) and
  requires a non-positive answer. It also mutates the checked-in
  `tests/vf-*.bin` fixtures (embedded through a build option, so the corpus
  cannot drift from the files) through the HF decoders.
- **`host/vm-runner/Tests/VMRunnerTests/VFWireTests.swift`** (`swift test`):
  the same fixture mutation over the Swift `VFWire` decode, the share-root
  containment property of `resolveSubpath`, and the refusal properties of
  the pure payload builders.

**Determinism is the rule:** every generator takes a fixed seed; a failure
names the seed and the slot/iteration, so it replays byte-identically on any
machine. Do not introduce wall-clock time, `sys_getrandom`, or host entropy
into a gate-run corpus.

**Keep a green run silent.** An unconditional `std.debug.print` in a test
module makes the Zig build runner mark that run step `w` and echo
`failed command: … --listen=-` for a step whose tests all passed and whose
build exits 0 (observed 2026-09-18 with a five-line probe module). Print only
when there is a violation to report.

**Named gaps** (do not read a green host run as coverage of these): the host
runner's request parse in `main.swift`, which is not VZ-free. Reply-byte
mutations of `tests/vf-*.bin` stay host-side (the guest cannot rewrite a
reply the host generated).

**Live half (M70a-live #1466 / M70a3 #1470, gate `live-fuzz`):** the monitor
command `fuzz roster` (or `fuzz <seed>`) STAT-proves `virtio_file.stat`'s
inline `[size][type]` parse on queue 5, submits 32 mutated STAT requests
per seed, then execs `EL0EXEC.BIN fuzz …` so the `(slot, args)` sweep, the
buffer-contract split, and a successful `sys_exec` of `USER.BIN` all run
from EL0. The program prints `seed=0x… ok` per seed, `fuzz: caller-not-moved
ok`, and `fuzz: done`. Skip list (live-only): yield/exit/sleep/wait/
udp_recv/wait_event/kill/tcp_connect/tcp_recv/setrlimit/thread/futex/
sock_ready. Write is skipped so hostile buffers cannot spray the serial.

## Contract v2 — capabilities and delivery admission (M70e, issue #1457)

`docs/wasm-import-contract.md` **§9** is normative; this is how it is verified.

- **`user/src/wasm.zig` unit tests (class A, `zig build test`).** The module
  now registers as a host test root. Before M70e, nothing in the fleet ran its
  41 test blocks: the file was only ever built as `WASM.BIN`, and it was
  absent from `build.zig`'s test-source list, so `zig test user/src/wasm.zig`
  was a hand-run habit rather than a gate. The §9 cases cover a declared
  revision + capability set gating the imports actually used, an unsupported
  revision failing closed before start, every malformed-section shape, a v1
  module (no section) staying untouched, a module past `max_imports`, and a
  drift guard that every capability is reachable from the frozen list. The
  §9.2 cases parse manifest rows strictly and pin the admission order
  (`no_row` → `size` → `digest` → `revision` → `capability`), including a row
  granting more than the module uses (allowed) and one granting less (refused).
- **`live-wasm-abi.spec` (class B, one boot).** The refusal surface live, each
  a named serial line with its own exit status: unsupported revision `14`,
  undeclared capability `16`, no row `17`, size `18`, digest `19`, capability
  escalation `21` — plus the two paths that must keep working: a v2 module
  whose row was generated from the delivered bytes (`TRIO.WASM`), and a v1
  module that runs with no row at all (`WC.WASM`, the additivity promise).
- **`live-wasm.spec`** gained the positive v2 phase: the stamped corpus
  module, delivered with a manifest row, asserting its file/window/timer
  results and exit status 40 (its byte count).
- **`tools/wasm-manifest.py`** is the delivery tool — `stamp` (add/replace the
  §9.1 section), `gen` (write `WASM.TXT` from the modules present), `check`
  (re-verify every row against every file). It reads the name→capability
  mapping OUT of `user/src/wasm.zig`, so the tool and the loader cannot
  disagree about which capability owns an import.

**Observed while gating this:** nine `exec WASM.BIN …` commands injected in a
single script produce nine runs but **eight** `tasks user-exec exited status=`
reports — the monitor collapses a report when the next run reaps before the
previous is drained, and the dropped one is the first (trio's `status=40`).
The admission spec therefore asserts the refusal statuses, all of which
survive, and the staged `live-wasm.spec` asserts the app's own exit status.
Re-runs reproduced the same drop.
