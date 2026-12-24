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

## USB volumes — a read-only FAT32 reader over the M43 block seam (M70f F1, issue #1458)

The frozen decision (on the card, D1) is **read-only FAT32**, not a
Virelai-private on-disk layout: the gate's own MSD corpus is a FAT32 volume
built by the *host*, so the reader has an independent oracle, while a private
format's only verifier would be our own writer. It is a new module, not a
`fat.zig` restoration — no writes, no format, no mount machinery, no DATA
partition, no boot/EFI volume, no allocator, and it never re-arms virtio-blk.

- **`kernel/src/fat32_ro.zig` unit tests (class A, `zig build test`).** The
  module imports only `std` and takes a `SectorSource` (function pointer +
  context), so every structural path is host-testable against an in-memory
  image built in the test: MBR signature/slot parsing, FAT32 BPB validation
  (a FAT16-shaped BPB, a conflicting type string, a non-power-of-two cluster
  size, an out-of-range root cluster, and a 1024-byte-sector volume are each
  refused by name), directory listing with the volume-label/deleted/`.`/`..`
  rows skipped, LFN assembly gated by the 8.3 checksum, a three-cluster chain
  read byte-exact in deliberately ragged chunks, the streaming/one-shot FNV
  identity, and the broken-chain cases (early EOC, out-of-range cluster, the
  reserved bad marker, a self-loop, a zero first cluster) which must stop at
  the last byte the disk held rather than fabricate or hang.
- **`kernel/src/file_table.zig` unit tests (class A).** `usb<N>/<path>` routes
  to the volume partition, `usb5`..`usb9` are refused instead of silently
  becoming host files, `usb1x.txt` still stays one, and with no device attached
  every volume open/listing is an honest `ENOENT`; mutating flags, `set_mode`,
  `delete` and `rename` are refused before any sector is read (the delete
  guard also closes a latent path where a device subpath could reach the host
  channel).
- **`live-usb-block.spec` (class B, one boot).** The staged disk is a
  12 MiB MBR image: partition 1 is a hand-built FAT32 volume (`PROBE.TXT`,
  120 B; `DOCS/NOTE.TXT`, 5000 B across clusters 5→6→7) and partition 2 is a
  deliberately non-FAT32 type (`0x83`). The boot proves the MBR walk
  (`usb vol` geometry, per-slot `absent`/`reason=type` answers), root and
  subdirectory listings, and two **whole-file** byte proofs: `PROBE.TXT`
  prints all 120 bytes with `sum=0x133d22a5`, and `NOTE.TXT` prints a bounded
  256 of 5000 with `sum=0x52e785f5` — the checksum is what makes the
  multi-cluster claim, and the spec's setup python recomputes both values so a
  content edit fails at staging instead of producing a mysterious mismatch.
  The honest refusals are observed live (`partition 2 is not a readable FAT32
  volume (not-fat32)`, `no such MBR partition`, `not found`, a directory read
  by `usb cat`, a file listed by `usb ls`), and `BLKD.BIN` proves the same
  bytes twice from EL0 — raw (`.usb`, phase 1, the M43 regression) and through
  the file-table `usb1/PROBE.TXT` handle (phase 2), asserting 120 bytes then
  EOF and exiting 2 with its own line on anything else.

**Observed limits, recorded rather than hidden:** VZ's `--usb-msd` is the only
attachment path, so "a real stick in a real port" is unprovable here; the
reader speaks 512-byte sectors and FAT32 only (no FAT12/16/exFAT/NTFS) and is
read-only; LFN code units are taken as their low byte, and a name longer than
31 bytes is truncated in the frozen 40-byte `DirEntry` row (`usb ls` prints it
whole); the volume label comes from the BPB only; `usb cat` prints at most 4096
bytes and scans at most 1 MiB, reporting `capped=1` when the bound rather than
the file ended the read. The `usb vol|ls|cat` verbs are in the monitor's `usb`
help catalog, and the three fixtures that pin that string —
`kernel/src/shell.zig`'s exact-transcript test, `tests/transcript-console.txt`,
`kernel/tests/monitor_test.zig` — were updated in the same change (that fixture
near-miss is documented below).

**Chain safety is a rule here, not a hope.** Three shapes are refused rather
than served: a chain that points at itself stops immediately; a cyclic table
(A → B → A) is caught because the chain must END where the file's size says it
does (one extra FAT read at EOF — without it a cycle serves real clusters until
the byte count runs out and looks like a clean read); and a directory walk is
bounded by the volume's own cluster count, so a terminator-less cyclic
directory ends as a broken chain instead of spinning `usb ls` on the
single-threaded shell path. Each case latches `broken` and keeps only the bytes
the disk actually held, asserted by unit cases for the self-loop, a two-cluster
cycle, a healthy control chain, and a cyclic directory (plus early EOC, the
reserved bad marker, and a zero first cluster).

## Go audio — volume/mute and the muted-drain identity (M70f2, issue #1476)

M70f2 is the Go half of the audio arc, and it exists because the card that
commissioned it was written on a stale premise: M58e/M58f had already shipped
`user/go/vi/audio.go` (slots 42/43) and `FART.ELF` three days earlier. What was
genuinely missing was slots **44/45** — `audio_volume`/`audio_mute`, which no Go
program could reach — and a Go consumer that asserts the properties
`user/src/chime.zig` proved from Zig. The card is corrected in place rather than
quietly re-scoped.

**What is verified, and how.**

- `AudioVolume`/`AudioMute` in `user/go/vi/audio.go` (host: `go test ./vi`,
  14/14 audio cases). The audio rows now go through the hookable gateway
  (`svc1`/`svc2`, the seam M66a opened for the file surface), so the host suite
  can inject a fake kernel and pin what the binding **sends**:
  `TestAudioVolumeNoClamp` asserts an out-of-range volume reaches the kernel
  unchanged, `TestAudioMuteMapping` pins the 1/0 wire, and
  `TestAudioVolumeNegativePassedThrough` pins the two's-complement pass-through.
  Before this the whole file called the raw assembly, so the only
  host-testable half was the chunker.
- `go-fart.spec` (2/2 runs, 38 s) grew three phases and cross-checks all four
  against the kernel's single counter: `43 sys_audio_play calls=196` =
  52 (blip) + 24 (unmuted) + 24 (muted) + 96 (sequence). The blip's markers and
  digest are byte-identical to M58f's; only the total moved, and the spec's
  python sums the phases instead of trusting one number.
- The **muted-drain identity** is an A/B: one 250 ms tone (96000 bytes)
  submitted unmuted, then muted, both confirming 96000. Asserting it as an
  equality between two identical submissions is the point — a mute that
  shortened the return would be indistinguishable from `ErrNoAudioDevice`,
  which is this seam's device-refusal signal.
- **The no-clamp rule is observed from EL0**: `fart: vol over=101 err=EINVAL`.
  The app prints `CLAMPED` instead if the kernel ever starts accepting an
  out-of-range gain, and both `go-fart.spec` and `live-sound-control.spec`
  assert that marker ABSENT — so a green run says the refusal happened, not that
  the check was skipped.
- `live-sound-control.spec` (2/2, 41 s) run 02 boots the Go app and then reads
  the kernel state back through the **monitor**: `sound: vol=40 mute=0`, where 40
  could only have come from the app (the kernel's default is 100 —
  `virtio_snd.zig:256 stream_volume`, observed as `sound: vol=100 mute=0` in
  `live-sound-device` on a boot that sets nothing). That is state observed
  through a path the app does not control, which its own markers cannot give.
- `live-sound-playback.spec` (1/1, 28 s) asserts the accounting identity as
  ARITHMETIC rather than as a verbatim line: `submitted == drained == frames * 8`
  with `frames == 300 ms × 48 kHz`, so a consistent-but-wrong pair cannot pass.
- `live-sound-app.spec` (1/1, 45 s) is behaviorally unchanged and carries the
  retirement decision as a comment.

**The M60 one-binary-per-card question, answered.** `JINGLE.BIN` and
`CHIME.BIN` were **not** retired, and the comparison is recorded assertion by
assertion in `live-sound-app.spec`. The Go successor covers the EL0 seam,
bounded chunking over the 64 KiB per-call bound, per-note accounting and the
syscall counters — from Go, in both the `--sound` and soundless arms. It does
not play JINGLE's 14-note melody, and that spec's python asserts the melody's
exact per-note byte counts (96000/192000), so retiring `JINGLE.BIN` would drop a
CONTENT fixture, not merely a binary. That is the policy ADR 0030 (`go-is-el0`)
fixes — "Deletions are one binary at a time, each independently revertible. No
flag day." — and a retirement that silently dropped coverage is not available
under it. CHIME's half *is* covered (slots 44/45 plus the muted-drain identity,
above), but a coverage answer is not a retirement, and nothing is deleted by
this card.

**Named limits, so a green run is not read as more than it is.**

- **The waveform is not observable.** Nothing here captures what the device
  receives (host-side capture is a non-goal of the card), so "muted" is
  evidenced as an accounting identity plus kernel state — never as measured
  silence. A device that drained the samples without zeroing them would pass
  every assertion above.
- The loudness a volume setting produces is not measured either: only the bound
  (0..100), the echo, and the kernel-state read-back are.
- `43 sys_audio_play calls=` counts the run's whole session, so the spec's
  python sums the phases deliberately; a future phase must be added to that sum
  rather than absorbed into a re-pin.
- These four specs are class B (VZ + `--sound`), so they run where the class-B
  fleet runs and not on every push.

**One pre-existing failure found and fixed here.** `live-sound-control.spec`
pinned `syscalls: slots=64 implemented=68` while `kernel/src/syscall.zig`
declares `implemented_count = 78`, so the assert had been RED ON MAIN, in a
class-B spec CI does not run, with no unit test pinning the census. It is now
asserted as the SHAPE the composition specs already use (`implemented=`), with
the exact number left to the kernel source. The exact-count siblings
(`live-wmctl-register`, `live-win-syscall`/`move`/`close`, `live-net-udp-syscall`)
pin `syscalls: slots=64 implemented=78` from the VZ serial.

## Daily-driver beat (M69a, issue #1528)

`go-dogfood` is the one fixed path that boots the **default** Go seat (no `wm`
override anywhere) and drives the apps a human would touch. Two boots, one
beat; every stage is released by the previous stage's own marker, so the serial
order is the beat order:

| boot | stages | markers, asserted in order |
|------|--------|----------------------------|
| 01 | `exec GOSH.ELF`, then `exec NOTE.ELF` | `dogfood: seat` < `dogfood: gosh` < `dogfood: note` < `dogfood: ok` |
| 02 | `exec GOCALC.ELF`, then `exec WEB.ELF /host/DOGFOOD.HTML` | `dogfood: seat` < `dogfood: calc` < `dogfood: page` < `dogfood: ok` |

- **The markers are guest-owned.** Each is printed by the program it is about
  — the seat (`seat` after registration *and* the one-seat probe; `ok` at
  host-done, and only when that boot actually hosted a tab), GOSH / NOTE /
  GOCALC on their **accepted-declare** path, WEB on the first frame of a
  laid-out page reaching the scanout. No staged line and no harness echo can
  produce one, and the spec asserts them at **line start and in order**, with
  the other half of the beat required to be absent from the run.
- **The beat remains two boots as a conservative envelope choice.** The seat's
  *proven* envelope is
  three Go runtimes — itself plus two clients (M65d / #1442) — so each boot
  stages two client apps, the shape `go-wm-default` (one) and `go-wm-tabs`
  (two) already prove. Four live Go runtimes have not been tried; that is an
  envelope, not a wall, and `#1449` is a different shape (a third *sequential*
  exec from one EL0 parent, which M70c-S2 measured as unreproduced).
- **Hosting is pinned by the seat's counter, not by the app markers.** Each
  app's `dogfood:` line rides the accept-declare ACK, and `gotabwm`'s
  `applyRPC` acks `applied=1` on that path whether or not a tab opened, so the
  app cannot tell — the spec therefore asserts `gotabwm: tab open id=` **twice**
  per boot (the `go-wm-tabs` idiom). `dogfood: ok` is the stronger one: its
  latch is set by a successful `tabs.OpenTab` alone.
- **The browser is attached, not declared.** WEB sends WM_RPC kind 5 (attach)
  rather than kind 8 (declare_fullscreen) so the page keeps the 512x384
  geometry the `live-web*` gates pin. Attach is also what makes the page
  visible on this seat: the seat paints the blank desktop only while its strip
  is empty, and that fill sits above user windows.
- **Host prerequisites** — build the five guest ELFs first; the spec refuses a
  missing one by name: `bash tools/go/build-gotabwm.sh`, `build-gosh.sh`,
  `build-note.sh`, `build-gocalc.sh`, `build-web.sh browser WEB`. The page is
  the pinned fixture `user/go/browser/testdata/gate-page.html`, staged as
  `/host/DOGFOOD.HTML` — no new fixture.

M69a's own header used to promise that M69b would hang `--screenshot-after`
*on* these markers. M69b measured that and it is wrong — see the next section.

## M221d seated scanout restore evidence

`live-persistence` iteration 1 is the canonical saveable-scanout journey.
Its profile seeds `SETTINGS.TXT`, `SESSION.TABS`, and `VZRESTORE.WITNESS`;
the boot explicitly arms `virelai-input/1`, seats GOTABWM on virtio-gpu,
and injects ctrl-shift-3 over the authenticated vsock-input wire. The seat
publishes `/host/SHOTS/SHOT-<unix>.png` before suspend and again after
cross-process `--resume`; the gate validates PNG magic, IHDR, the 1280×720
shape, the exact restored session witness, and unchanged `/host` + `/disk`
fixture checksums. The same leg pins the measured vsock boundary: a saved
stream is not a live post-restore peer (`vsock-ctl: reply timeout`,
`suspend: io_error`), so the probe explicitly disarms and re-arms input
before the second scanout chord. This is exact guest-observed evidence, not
a host-side screenshot inference or a fallback claim.

## Results log (as verified on the development host)

> Current pass/fail/blocked state lives in [`docs/status.md`](../status.md);
> this log is the dated historical record, kept because it is labeled.

- [x] `zig build` compiles `BOOTAA64.EFI` (PE32+ EFI application, AArch64)
- [x] `zig build inspect` reports a valid AArch64 PE/COFF EFI application
- [x] `zig build image` creates a GPT+FAT32 image with `EFI/BOOT/BOOTAA64.EFI`
- [x] Virtualization.framework boot executed the guest (observed via
      `\BOOTED.TXT` on the ESP)
- [x] Milestone one remains covered by the historical evidence in
      `artifacts/m1-fix-run{1,2,3}.txt`.
- [x] Milestone two VZ serial/MMU takeover gate: **PASS 2026-08-08 (claim
      1517)** — `zig build run` puts the banner, memory-map print, and
      `kernel terminal state` in `vm-serial.log` (post-MMU virtio TX
      fixed: T0SZ=16 + TLBI at the switch). Historical path (pre-fix):
      the gate was **not passed** and the blocker was isolated. Every
      directly observed Apple M4 / macOS 27
      run produced no banner, map print, probe log, or terminal
      marker in `vm-serial.log`; no `RC.TXT` is produced (good path,
      expected). The early-post-exit-crash hypothesis is **closed**: claim
      0009's NVRAM ladder showed the death was in the MMU-takeover window
      (`M2_MAPD!`), and claim 0010 (2026-08-07) root-caused and fixed it —
      the MMU takeover now **completes** on VZ (ladder reaches `M2_MMUP!`)
      and the serial probe runs to completion, selecting no device in the
      declared windows (`M2_SERIA`; claim 0013 later decoded those windows
      as Apple's efivars store + an internal debug UART and found the real
      console is a virtio-pci device outside them). The post-MMU access
      blocker (claims 0018/0020) was root-caused by claims 6460/7896
      (translation start-level mismatch + stale-TLB crutch) and fixed in
      production by claim 1517 (T0SZ=16 + TLBI at the switch); the serial
      gate now passes.
      Evidence: `artifacts/m2-mmu-takeover-gate.txt`, `artifacts/m2-firmware-regs.txt`,
      `artifacts/m2-table-walk.txt`, `artifacts/m2-mmu-bisect-tlbi.txt`.
      The console device itself is observed (claim 0013); its register
      layout stays `[inferred]` where RX is concerned until the RX path is
      driven.
- [x] Milestone two marker fallback gate (gate work item 3, claims
      0009/0010): **passing** (2026-08-07). Claim 0009's ladder
      discriminated the serial gate: every run ended at `M2_MAPD!` — the
      identity map was built but the post-install `M2_MMUP!` stage never
      appeared, so the kernel died in the MMU-takeover window and never
      reached the serial probe. Claim 0010 then **root-caused and fixed
      it**: the ladder now runs `M2_MAPD! → M2_MMUP! → M2_SERIA` — the MMU
      switch completes on VZ and the serial probe runs to completion,
      finding no device in the declared windows (later decoded as Apple's
      efivars store + an internal debug UART — claim 0013 — which also
      found the real console is a virtio-pci device outside them;
      evidence: `artifacts/m2-mmu-takeover-gate.txt`,
      `artifacts/m2-firmware-regs.txt`, `artifacts/m2-table-walk.txt`,
      `artifacts/m2-mmu-bisect-tlbi.txt`). The VZ serial gate's historical
      blocker (post-MMU access to the virtio-pci console transport) is
      resolved by claim 1517 (T0SZ=16 + TLBI at the switch); the gate now
      passes.
- [x] Milestone two bad-handoff failure gate: **passing** (fixed 2026-08-06,
      `agent/buffy/m2-badhandoff-fix`). Root cause was the naked `_start`
      shim's `bl kernel_main` overwriting the link register without
      saving/restoring the loader's `x30`, so the shim's final `ret` looped
      forever and the kernel never returned. After the two-instruction fix,
      `verify-bad-handoff.sh` exits 0 and `RC.TXT` shows
      `kernel_rc=0x0000000000000002`. Evidence:
      `artifacts/m2-badhandoff-fix-{before,after,gates,goodpath}.txt`.
- [x] M1.5 live RX / transcript gate (class B, claim 6684): **passing
      (2026-08-08)** — `bash tools/verify-live-transcript.sh` (now `just gate
      live-transcript`) boots the
      production image, forwards scripted keystrokes (`help`/`version`/
      `mem`/`echo rx-live-ok`) into the guest's polled virtio receive
      queue after the takeover terminal state, and asserts the live
      `virelai>` transcript in `vm-serial.log` — banner, echoed keystrokes,
      `available commands:`, `virelai-kernel` version output, `mem:` map
      summary, and the `rx-live-ok` echo reply. 3/3 boots, byte-identical
      4421-byte transcripts. Evidence: `artifacts/live-transcript-*`
      (`live-transcript-gate.txt`, `live-transcript-report.txt`,
      `live-transcript-run-<NN>.txt`, `live-transcript-serial-<NN>.log`).- [x] M1.5 live FAT32 storage gate (class B, claims 3475/6420): **passing
      (2026-08-09, upgraded to the real FAT driver by claim
      6420)** — `bash tools/verify-live-fs.sh` (the script and the writable
      FAT path were both retired with M34 HF6 — `live-fs` gates the host
      share today) boots two VMs against the
      SAME disk image: run A (fresh image) drives `write hello.txt hello
      world` + `ls` + `cat hello.txt` and asserts the write-ok reply
      ("persisted .. bytes to FAT on the ESP"), the live volume listing
      (`EFI/`, `KERNEL.BIN`, `BOOTED.TXT`, `MEMMAP.TXT`, `LOADER.TXT`),
      `hello.txt` listed `[esp]`, and the cat reply; run B (fresh boot,
      same image) still lists `HELLO.TXT [esp]` (the FAT 8.3 short name)
      and prints the content — the file persisted through reboot **on the
      disk itself** via the virtio-blk transport (claim 3475's NVRAM
      persistence medium is replaced). 1/1 pair. Evidence:
      `artifacts/live-fs-*` (`live-fs-gate.txt`, `live-fs-report.txt`,
      `live-fs-run-<A|B>-<NN>.txt`, `live-fs-serial-<A|B>-<NN>.log`).

- [x] Milestone-three live gates (class B, claims 9187/5275/8215/3594/6120/
      5804/6729/6783/3200): **passing 2026-08-09/10** — live timer IRQ
      (claim 9187, 3/3, real periodic CNTP PPI 30 into the claim-9746 EL1
      IRQ vector), live tasks (claim 5275, tick-driven round-robin across
      real context switches), live EL0/SVC boundary (claim 8215, 1/1 —
      two sequenced pings prove return to EL0), live syscall-table gate
      (claim 3594, 1/1, exact snapshot `ping=2 write=3 yield=1 exit=1`),
      live uaccess (claim 6120, 1/1 — `valid=1 fault=1 recovered=1`: a
      real EL1 data abort during copy-in is recovered to EFAULT without
      crashing EL1), live address spaces (claim 5804, per-task TTBR0 with
      EL1-only kernel overlay), live lifecycle (claim 6729, spawn/exit/
      reap + idle reaper), live ESP exec (claim 6783, `USER.BIN` runs at
      EL0 from the ESP), and live blocking syscalls (claim 3200,
      sleep/wakeup in the tick scheduler). Full gate table:
      `docs/status.md`.

**Post-tag reverify (claim 7873, 2026-08-09):** the complete class A set
(just verify-portable: fmt, 95 + 110 unit tests, transcript gate, build,
image, inspect, swift runner build, context, coordination, coordination
tooling, mmu-debt) and the complete class B set (serial takeover
`zig build run`, bad-handoff, marker, nvram-console, host-console,
live-transcript, live-fs, live-timer, live-reboot, live-exceptions) were
re-run at the **`m1.5-interactive-monitor` tag (`74a51f3`, clean tree)**
— **all green**. Summary evidence:
`artifacts/gates-reverify-20260809-m15-tag.txt`.

**Milestone-three close-out reverify (claim 0707, 2026-08-10):** the
complete class A set (just verify-portable: fmt, unit tests,
test-console, build, image, inspect, swift runner build, context,
coordination, coordination tooling, mmu-debt — 11/11) and the complete
class B VZ set (serial takeover `zig build run`, bad-handoff, marker,
nvram-console, host-console, live-transcript, live-fs, live-timer,
live-tasks, live-userspace, live-svc, live-uaccess, live-addrspaces,
live-lifecycle, live-exec, live-sleep, live-reboot — 17/17) were re-run
at the milestone-three candidate HEAD `0c119d8` — **all green**; the
milestone is tagged **`m3-userspace`**. Evidence:
`artifacts/gates-reverify-20260810-m3-closeout.txt` +
`artifacts/classB-chunk{1,2,3,4}-m3-closeout.log`.

**Milestone-four close-out reverify (claim 2839, 2026-08-11):** the
complete class A set (fmt, unit tests, test-console, build, image,
inspect, swift runner build, context, coordination, coordination tooling,
mmu-debt — 11/11) and the complete class B VZ set (the full 28-gate
`verify-vz` aggregate: serial takeover `zig build run`, bad-handoff,
marker, nvram-console, host-console, live-transcript, live-fs, live-gfs,
live-timer, live-tasks, live-userspace, live-svc, live-uaccess,
live-addrspaces, live-lifecycle, live-exec, live-args, live-procs,
live-concurrent, live-long-lived, live-kill, live-sleep, live-entropy,
live-reboot, live-ipc, live-procs-syscall, live-scale, live-wait —
28/28) were re-run at the milestone-four candidate HEAD `9d7e4d5` on a
clean tree — **all green**; the milestone is tagged **`m4-processes`**.
Evidence: `artifacts/gates-reverify-20260811-m4-closeout.txt` +
`artifacts/m4-closeout-classA-1.log` + the per-gate `vz-live-*` logs.
