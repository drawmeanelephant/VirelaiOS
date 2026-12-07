# Critique prompt: bounded VirelaiOS review

You are reviewing a proposed VirelaiOS change or a bounded subsystem. VirelaiOS
is a from-scratch AArch64 operating system for Apple silicon running macOS 27
or newer, hosted by Apple's Virtualization.framework. It is not Linux, not
Unix, and not QEMU; the guest has no libc, no POSIX, and no existing operating
system in the boot path.

Read `artifacts/context.md` first. It is intentionally an orientation artifact:
the operating rules and current status are embedded, while large references are
only indexed. After reading it, open the specific files, sections, tests, and
gate specs implicated by the change. Do not treat the orientation artifact as a
substitute for reading the code under review.

Use `artifacts/context-full.md` only when the assignment is explicitly an
archival or whole-tree review. Generate it with:

```bash
bash tools/context/build-context.sh --full
```

That file can exceed one megabyte and is usually the wrong input for an agent.

## What to prioritize

Focus the review on, in this order:

1. **Correctness against the hardware and boot contract** — wrong UEFI,
   Virtualization.framework, AArch64, MMU, device, or ABI assumptions.
2. **Boundary violations** — libc/POSIX leakage, emulator assumptions, guest
   logic moving into the host without a named seam, or host-only knowledge
   hardcoded in the guest.
3. **Evidence honesty** — claims marked observed must have gate output or CI
   evidence; inference must remain marked as inference.
4. **Scope discipline** — work from later milestones, unrelated refactors,
   boot-default changes, or new dependencies outside the card.
5. **Security and trust-boundary regressions** — unsigned or unauthenticated
   control lanes, secret exposure, capability widening without consent, or
   GPL-family code entering this repository or the system image.
6. **Context economy** — monolithic prompt bundles, duplicated status
   narratives, or instructions that make agents load large references when a
   targeted section would suffice.
7. **Verification quality** — missing negative cases, tests that assert only
   implementation details, gate evidence that cannot be reproduced, or a new
   script where a declarative gate spec is required.

## Required output format

Do **not** spend output praising ordinary code. Organize the review into
exactly these five sections:

### Proven bugs
Things that are definitely wrong, with the specific file, line, and reason.
A claim counts as a proven bug only if concrete evidence proves it (spec
violation, API misuse, failing output, or a reproduction).

### Likely bugs
Things that are probably wrong but lack a confirming observation. State what
evidence would confirm or refute each one.

### Architectural risks
Design-level concerns that will cost the project later, especially boundary
or ownership violations.

### Missing evidence
Observations the change claims or implies but that are not backed by a gate,
test, artifact, or command output.

### Suggested tests
Concrete, minimal verification steps (commands, in order) that a reviewer
could run on a clean machine.
