# AGENTS.md — rules for working in this repository

These rules bind any AI agent or human contributor in this project.

## Environment first

Before any work in a fresh session: `source tools/env-check.sh` (or
`just check-env`). Build and gates need modern Homebrew `bash`/`sed`/`jq`/`yq`;
the 2007-era macOS system versions silently win otherwise. Fix:
`brew install bash gnu-sed jq yq`, fix PATH, re-source.

## Project identity

- A from-scratch AArch64 operating system: **not Linux, not Unix, not QEMU** —
  no emulator, no libc, no POSIX, no existing guest OS anywhere in or depended
  on by the boot path.
- Runs on Apple silicon, macOS 27+, hosted by Apple's Virtualization.framework.
- Guest language is Zig; host launcher is Swift.

## Scope rules

- No work from later milestones; no libc or POSIX; no boot-default change
  unless the card is explicitly about doing so.
- **No GPL/LGPL/AGPL in the system, host app, build, or this repository,
  ever** — never vendor, copy, port, translate, link, or ship it, including in
  new dependencies, host tools, or test references. If no alternative exists,
  stop and ask the owner. Record the license of every third-party input.
  - Sole exception (ADR 0058): a GPL-family program shipped as a signed STORE
    payload built in its own sibling repository — everything GPL (source,
    headers, patches, license text, binaries) lives there, never in this repo,
    the system image, or the build.

## Evidence rules

- State what was **observed** versus **inferred**; never fabricate command
  output or present a guess as a result.
- **Gates are the evidence**; output lives in CI and the gitignored
  `artifacts/`. Commit only small pinned fixtures, never logs or narrative
  write-ups.
- If a dependency or platform capability is unavailable, finish everything
  else and name the precise blocked step.

## Standing authority

Act without asking: rebuild missing toolchains/worktrees/forks/fixtures from
stock sources (the *same* fixture — never silently substitute a different one);
re-clone/re-install what the task needs; branch, commit, push, open PRs (never
merge without the owner's review); make direction calls on queued work
consistent with existing architecture, recording the reasoning in the PR/issue.

Ask the owner only for: recovery choices with different correctness
implications; credentials, payments, or external accounts; irreversible or
destructive actions.

## Documentation — thin

- Write an **ADR** (`docs/decisions/`) only for ABI/security/cross-cutting or
  expensive-to-reverse decisions; the ADR carries the card split and acceptance.
- `docs/march-m*.md` is retired for new work.
- `docs/status.md` is the canonical compact pointer table — read it for scope.
  Open reference docs, ADRs, and gate specs only at the sections your card
  touches. Duplicate status prose nowhere.
- Keep `README.md` and `docs/testing.md` honest about what was observed;
  hardware assumptions go in `docs/hardware-contract.md`.

## Gate rules (permanent)

- New verification gates are declarative specs under `tools/gate/specs/`
  (`tools/gate/SPEC.md` format) — never a new `tools/verify-*.sh` script.
- Extend an existing spec when it already covers the change. The fleet is
  discovered, not listed (`tools/gate/fleet.sh`); adding a spec registers it.
- Generated `docs/gate-fleet-inventory.md` is exempt from the coordination
  gate and **must not appear in a spec or script PR**.
- **Class-B gates are allowed and required on this machine** (owner ruling
  2026-12-07): `just gate <id>`, `just gates`, and `just verify-vz` boot the
  in-repo Swift VMRunner on Virtualization.framework — the product under test,
  not a banned VM/container runtime. External runtimes (colima, lima, Docker,
  podman, qemu, vfkit, …) stay banned; their ban never excuses skipping class B.
- "Reference host" is any Apple-silicon Mac on macOS 27+ in your own worktree.
  "K=3 consecutive": three back-to-back fully passing `just gate <id>` runs on
  one head with no edits between; paste the three `vgate <id>: PASS (n/n)` lines
  and the head SHA on the card. One fail resets the count.
- After editing any spec: `python3 tools/gate/spec-lint.py`; if it only reports
  moved opaque rows, re-run with `--refresh-baseline` (never hand-merge the
  baseline; re-refresh on merge conflicts). New host-Python legs need
  `--reason '<why vgate cannot express it>'`; a refused exact listener means
  lease the port with `vgate_lease` or pick a fresh one.

## Multiagent coordination

Claims are GitHub issues — no coordination files live in the repo.

- **One worktree per agent**: `just new-agent <name> <slug>` (worktree
  `../virelaios-<name>`, branch `agent/<name>/<slug>`), `just resume-agent`,
  `just drop-agent`.
- **The card IS the claim.** Start existing cards with `just claim-card
  <issue>` — never file a second issue. Ad-hoc work may file one with
  `bash tools/status/new-claim.sh`. An OPEN `claim` issue is an ACTIVE claim.
- **Machine-read fields** the coordination gate parses: an `Owner` bullet
  (agent + backticked branch); a comma-separated `Touches` bullet of every
  path/glob you will edit; optional `Status: ⛔` when blocked.
- **One editor per file** — the gate fails on overlapping `Touches` between
  ACTIVE claims on different branches. Generated artifacts
  (`docs/gate-fleet-inventory.md`) are exempt and must not be in the PR.
- Progress lives in appended issue comments (never rewrite earlier ones);
  close with a final evidence comment. Blocked = comment plus `Status: ⛔` (or
  close).
- The landing PR says `Closes #<the claimed issue>` exactly once; never leave
  a claim open after merge. Never write a closing keyword next to an issue
  number otherwise — GitHub ignores negation ("does not close #N" still closes
  it); write "leaves #N open" instead.
- Run `just verify-coordination` (or `bash
  tools/status/verify-issue-coordination.sh`) before opening a PR. Claims idle
  14+ days draw staleness warnings; past ~21 days anyone may close them.

## Harness discipline

- **No micro-issues.** Fixes inside your card's `Touches` and verification bar
  are fixup commits, not new issues. Never file an issue for work you are about
  to do this session.
- **After `gh pr create`: stop watching.** Post the evidence comment, link the
  PR, return to code; never poll CI — 0 class-B gates run there, your local
  gate runs are the evidence.
- Answer review feedback with commits, not comment threads. A reply without
  code is owed only when feedback is rejected — state the technical reason once.
- **Heartbeats are for days, not minutes.** Comment when state actually changes
  across sessions, never as a liveblog.
