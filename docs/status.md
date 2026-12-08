# VirelaiOS — status

> **Host identity:** Apple silicon running macOS 27 or newer only, hosted by
> Apple's Virtualization.framework; **not Linux, not Unix, not QEMU**
> (`AGENTS.md`). The runner enforces the macOS 27+ floor at runtime.

> This is the compact orientation file every agent can afford to read. The
> GitHub tracker is authoritative for cards and claims; ADRs are authoritative
> for cross-cutting decisions; gates are the evidence. Closed-card narrative
> does not live here. The verbose M52–M221 ledger replaced by this compaction
> is preserved in git history at `ddd00578`; the earlier M17–M51 narrative is
> at `e5480c9`, and the M0–M51 era digest is
> [`docs/archive/era-m0-m51.md`](archive/era-m0-m51.md).

## Current position

- **Latest closed product arc:** M221 — saveable host lanes, bounded input
  injection over vsock, scanout evidence, and restore acceptance (index
  #4048; cards #4049–#4052).
- **Boot shape:** terminal-first landed in #4143. A fresh Go-seat session
  opens Terminal; Desktop and Apps remain discoverable from it.
- **Active wave:** M222–M227. Card state changes quickly; use the linked
  index issues rather than copying card detail into this file.
- **Held/skipped exceptions:** M150 was skipped; M174 became M211, M175
  became M212; M176 remains owner-held because CI runner hardware is an
  owner decision (#3021).

## Active arcs

Snapshot at the 2026-12-07 compaction. The tracker is authoritative after
that; `gh issue list --state open` is the live view.

| Arc | Index | Open cards | Claimed now | Next unblocked unclaimed work |
|-----|-------|------------|-------------|-------------------------------|
| **M222 — journal object evidence** | #4092 | #4096 | — | #4096: reader completeness, self-cost re-measure, ADR 0062 acceptance |
| **M223 — keychain v2** | #4097 | #4101 | — | #4101: full-census keychain acceptance |
| **M224 — document round trips** | #4102 | #4107 | — | #4107: round-trip journey acceptance |
| **M225 — concurrent services** | #4108 | #4111 | — | #4111: SSH plus an outbound client in one boot |
| **M226 — reproducible gate evidence** | #4112 | — | — | all cards landed; index ready to close |
| **M227 — actionable mail, recurring calendar** | #4117 | #4121 | — | #4121: comms journey acceptance |

Every remaining card is a dependency-free acceptance leg: its prerequisites
have merged. Each card body has a "Start here" block with current anchors.

## Milestone ledger

Compact ranges are deliberate. When an agent needs the proof, it should open
the linked index, ADR, gate spec, or the pinned historical ledger — not load
every closed card into context.

| Milestones | State | One line | Detail |
|------------|-------|----------|--------|
| M0–M52 | Closed | Boot, kernel, userspace, networking, graphics, input, desktop, SSH, and client-death hardening | [era digest](archive/era-m0-m51.md); narrative at `e5480c9` |
| M53–M91 | Era closed | TLS/Go userland, seat honesty, terminal depth, app/files platforms, SVG/PDF, and local desktop readiness | verbose ledger at `ddd00578` |
| M92–M149 | Era closed | Services, VLFS, signed software, GPU/compute, in-guest dev loop, host integration, trust, performance, and the first app wave | verbose ledger at `ddd00578` |
| M150 | Skipped | No index was filed under the number | — |
| M151–M173 | Era closed | Platform adoption, terminal/files depth, trust observability, wave contracts, time, memory, sealed storage, and principal separation | verbose ledger at `ddd00578` |
| M174 | Superseded | Unheld into M211 bounded JavaScript in WEB | #3021 → #3866 |
| M175 | Superseded | Unheld into M212 HTTP/2 and WebSocket | #3021 → #3871 |
| M176 | Held | CI runner needs spare-Mac owner hardware decision | #3021 |
| M177–M204 | Era closed | Accessibility, text, network/media, publishing, truth mop-up, app refresh, store/trust/devloop depth, artifacts, and product versions | verbose ledger at `ddd00578`; M210 backfill index #3827 |
| M205–M216 | Era closed | Agent action, guest-to-guest LAN, in-guest app builds, mail/browser/service surfaces, status truth, bounded JS, modern wire, FLINT serving/checkout, and seat honesty | verbose ledger at `ddd00578` |
| M217–M221 | Era closed | Action journal, FLINT content wire, service enforcement, authenticated RFB over SSH, and warm save/restore lanes | indexes #4030, #4035, #4040, #4044, #4048 |
| M222–M227 | Active | Journal objects, keychain v2, document round trips, concurrent services, reproducible gate evidence, and actionable comms | active arcs table above |

## Gate status

> Gate classes are defined in [`docs/gate-inventory.md`](gate-inventory.md).
> The class-B fleet is discovered from `tools/gate/specs/`; the generated
> inventory is [`gate-fleet-inventory.md`](gate-fleet-inventory.md). Per-gate
> evidence lives in CI and local `artifacts/`; do not commit logs.

| Gate | Command | Result |
|------|---------|--------|
| Format | `zig fmt --check boot/src/*.zig kernel/src/*.zig build.zig` | ✅ |
| Guest build | `zig build` | ✅ |
| Disk image | `zig build image` | ✅ |
| Binary + image inspect | `zig build inspect` | ✅ |
| Swift runner build | `swift build --package-path host/vm-runner` | ✅ |
| Context snapshot | `zig build context` | ✅ |
| Unit tests | `zig build test` | ✅ |
| Class-A portable set | `just verify-portable` | ✅ |
| Class-B VZ fleet | `just verify-vz` | ✅ on the reference host; ⛔ 0 gates run in CI |
| Bench corpus | `just gate live-bench` | ✅ 18/18 at `615229ed` on the dev host (#2490); ⛔ 0 gates run in CI |
| Coordination gate | `just verify-coordination` + `just test-coordination` | ✅ |

Manual-only legacy scripts and per-gate historical notes live in
[`docs/testing.md`](testing.md), [`docs/gate-inventory.md`](gate-inventory.md),
and git history. Do not copy that narrative back into this file.

## Hardware and platform assumptions

[`docs/hardware-contract.md`](hardware-contract.md) is the canonical hardware
contract. Keep `[observed]` versus `[inferred]` distinctions there; this file
deliberately does not duplicate device, memory, firmware, or capacity tables.

## Multiagent coordination

The binding rules are in [`AGENTS.md`](../AGENTS.md). The short version:

1. Claims are open GitHub issues labeled `claim`; claim an existing card in
   place with `just claim-card <issue>`.
2. Declare every edited path in the machine-read `Touches` bullet; one active
   editor per file.
3. Progress and evidence live in appended issue comments, not committed logs.
4. Run `just verify-coordination` before opening a PR.

## Housekeeping conventions

- Keep this file compact. Rows are pointers and current state, not a changelog.
- Per-card detail goes on the issue; closed-arc detail goes in an ADR, the
  archive, or git history.
- Evidence belongs in CI output or the gitignored `artifacts/` directory.
- New verification gates are declarative specs under `tools/gate/specs/`;
  extend an existing spec when it already covers the change.
- `docs/status.md` is edited by the maintainer/index filer for arc rows.
  Card owners should not spend their card's coordination scope updating it.

## Related docs

- [`AGENTS.md`](../AGENTS.md) — binding project and coordination rules.
- [`testing.md`](testing.md) — verification sequence and evidence policy.
- [`hardware-contract.md`](hardware-contract.md) — hardware facts and assumptions.
- [`architecture.md`](architecture.md) — components and data flow.
- [`gate-inventory.md`](gate-inventory.md) · [`gate-fleet-inventory.md`](gate-fleet-inventory.md) — gate classes and generated fleet inventory.
- [`archive/`](archive/) — era digest, evidence bundles, frozen designs, lore.
- Live claims: `gh issue list --label claim --state open`.
