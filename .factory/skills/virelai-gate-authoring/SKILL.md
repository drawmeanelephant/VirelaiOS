---
name: virelai-gate-authoring
description: Author or extend VirelaiOS declarative class-B regression gates. Use when adding a tools/gate/specs/*.spec leg, choosing guest evidence, or diagnosing exec-order and false-PASS failures. Not a substitute for portable unit tests or human acceptance.
---

# VirelaiOS gate authoring

Playbook for turning a guest behavior into a reproducible, fail-closed VZ
gate. `AGENTS.md` and `tools/gate/SPEC.md` are canonical for policy and spec
language.

## 1. Find existing coverage

- Read `docs/status.md` for scope and `tools/gate/SPEC.md` before editing any
  spec.
- State the behavior, its observable output, and one defect that must make the
  gate fail. A build, command echo, or guest PASS line alone proves nothing.
- `just gate-list`, then search `tools/gate/specs/` for existing coverage.
  Extend the spec that owns the contract; add a new spec only for genuinely
  separate coverage. `tools/gate/specs/go-selftest.spec` is the working model.

## 2. Declare the smallest real experiment

- Use your own agent worktree; runtime data goes in disposable fixture shares,
  never owner documents or an existing session share. Run
  `source tools/env-check.sh` first; never silently replace a pinned toolchain.
- Use only the `vgate_*` surface. New spec headers: WHAT and WHY in at most 15
  lines. No `tools/verify-*.sh` scripts, no legacy fleet-list edits.
- `vgate_file` for literal fixtures, `vgate_setup_python` for generated inputs,
  an armed `vgate_share` for `share-*` assertions. A `$RUN_DIR` path is not a
  guest share path.
- Preserve boot defaults; carry device flags, fixture staging, and runner build
  flags from the relevant existing gate.
- Prefer a cold leg; before `--from-checkpoint` read the eligibility rules in
  `tools/gate/SPEC.md` — restore is not evidence of cold boot.

## 3. Make false passes impossible

- Guest `exec` returns before the program finishes: end the run on a marker the
  program produces and anchor later stages on guest output (`--script-after` and kin). The
  script's own echo is not completion.
- Never assume ordering between an async `exec` and a following file operation;
  split into separate boots or use the documented guest `fg N` pattern. If the
  ordering guard cannot prove the shape, use only a documented `# exec-order:`
  class with a real ordering argument.
- Assert independently: compare guest read-back bytes with host-seeded
  expectations, check externally visible state, or pin framebuffer output. Use
  `share-equals`/`share-contains` on armed shares so compared files are
  preserved as evidence.
- `share-equals` treats an existing `$RUN_DIR` fixture as a file, otherwise its
  operand is literal text — mind fixture spelling and the trailing newline.
- Ask: would this still pass if the program never ran, returned constant bytes,
  or failed to write its output? If yes, strengthen the assertion. Add a named
  refusal or negative case for the boundary.
- Keep the default runner exit-code check; `vgate_allow_rc` only for a
  deliberate contract with assertions proving why. Never increase
  retries/timeouts or weaken assertions to hide a failure.

## 4. Validate in layers

From the worktree root, in an env-checked shell:

```bash
bash tools/inventory-gates.sh --check
bash tools/gate/test-gate-run.sh
just verify-coordination
just gate "$GATE_ID"   # spec basename without .spec, Apple silicon macOS 27+
```

Also run unit tests affected by any code change. Use a normal build-enabled run
for acceptance; `VGATE_NO_BUILD=1` is iteration-only. Class A does not prove
class B; class B does not replace class-C human acceptance. If VZ is
unavailable, finish portable checks and name the exact blocked hardware step.

## 5. Report evidence

- Exact commands, revision, observed pass/fail counts, and the
  `artifacts/<gate>-report.txt`, serial, run, and receipt paths. Honor
  `VIRELAI_GATE_SUFFIX`; commit no generated logs.
- Name the assertion that catches the targeted defect; distinguish a negative
  case actually exercised from one justified only by reasoning.
- Do not commit a regenerated `docs/gate-fleet-inventory.md`; touch
  `docs/status.md` only when its state actually changed.
- After opening the PR, post the evidence and link, then stop — do not poll CI
  or cite it as proof of the class-B run.
