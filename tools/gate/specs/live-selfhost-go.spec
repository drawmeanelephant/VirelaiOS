# live-selfhost-go.spec -- M70c-S2 (issue #1544) class-B gate: the in-guest
# build loop. GOSELFHOST.ELF (tools/go/selfhost.go) compiles the pinned fixture
# with the guest's own cmd/compile and links it with the guest's own cmd/link,
# sequencing the two steps by spawn-and-wait (ADR 0007 slot 28 + the wait
# slots) instead of by two boots' worth of monitor `exec` — the shape the #1544
# spike chose and recorded (ADR 0035 amendment 6). Nothing fetches a toolchain:
# GOTOOLCHAIN=local is literal for a guest with no `go` command, and every byte
# the loop reads is staged in the share.
#
# TWO boots, and the shape is conservative rather than forced. The product as a
# third child died ONCE (run 01: `fault: HELLO2.ELF far=0x47c29000 ec=0x24
# esr=0x9200004f`, status 139) — the wall go-sh.spec documents for Go children
# ("A THIRD sequential exec from one EL0 parent currently dies in the Go
# runtime's own schedinit ... follow-up owed to the runtime/kernel owners",
# issue #1449) with a different symptom. It does NOT reproduce at this head:
# the driver's argv-gated measurement (tools/go/selfhost.go `--spawn`, off by
# default) ran three children of EITHER kind 3/3, and the exact failing
# configuration — loop, then the product as the third child — came back
# status=0 (four boots; the matrix is ADR 0035 amendment 8). So the BUILD stays
# the guest's own two-child loop and the RUN stays one monitor `exec` of what it
# produced (the same execution go-hello run 08 performs) because this shape is
# PROVEN green, not because a third child is known to fail. A one-boot
# three-child loop is feasible and is the first thing to try once #1449 is
# characterised.
#
# HOST PREREQUISITE (fails the gate honestly when missing):
#   bash tools/go/build-go.sh tools/go/selfhost.go   -> .build/go/GOSELFHOST.ELF
#   bash tools/go/build-gotool.sh                    -> .build/go/GOCMD*.ELF
#   bash tools/go/stage-selfhost.sh                  -> .build/go/selfhost/
#   bash tools/go/build-gobuild.sh                   -> .build/go/GOBUILD.ELF
#   bash tools/go/build-<app>.sh per fleet ELF       -> .build/go/<NAME>.ELF
#     (gocalc note goedit files goterm web pulse gosh help gotop goset
#      godiff goview gosound flint store agentd — REF/ names them)
# exec-order: assert-proven -- run 01 ends on a marker only the driver prints,
# and its asserts read the driver's own steps; run 02 ends on the executed
# program's own pinned line. A loop that never ran cannot go green. See
# tools/gate/SPEC.md.
#
# M112a (#2413) run 03 — the fleet leg. GOBUILD.ELF's `fleet` verb builds
# every row of the pinned list (user/go/gobuild/fleet.txt, staged as
# /host/FLEET.TXT) from the staged source tree (/host/SRC) with the real
# M107b policy table, writes the source->ELF manifest to /host/FLEET.MF, and
# smoke-execs each product once. GOSTALGIA's `external:` row earns the named
# refusal by design — its source is a pinned host-side checkout plus overlay
# trees, not share-stageable source.

vgate_name live-selfhost-go "issue #1544 M70c-S2: the guest's own toolchain builds the pinned hello in one loop, and the product runs"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script.txt <<'EOF'
exec GOSELFHOST.ELF
EOF

vgate_file script2.txt <<'EOF'
exec HELLO2.ELF
EOF

vgate_setup_python_archive tools/gate/spec-support/live-selfhost-go.pyar setup-01

# Run 01: the build loop. One program, two children, sequenced by the guest's
# own waits. A linker that reads ~15 MiB of archives off the share at the
# 2048-byte EL0 read cap is the slow step, hence the wide timeout.
vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-expect 'selfhost: build loop OK' --timeout 900

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'exec: loaded GOSELFHOST.ELF'
vgate_assert 01 serial-contains 'selfhost: compile GOCMDCOMPILE.ELF status=0'
vgate_assert 01 serial-contains 'selfhost: link GOCMDLINK.ELF status=0'
vgate_assert 01 serial-contains 'selfhost: build loop OK'
vgate_assert 01 serial-absent 'selfhost: FAIL'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'cannot allocate memory'
vgate_assert 01 serial-absent 'exited status=139'

# The loop's products, checked from macOS: the object really is a virelai
# object (its ar header names the target it was compiled for) and the ELF
# really is loadable — every rule the kernel enforces, plus the argv+envp slack
# the second boot's exec depends on. The step times are extracted and reported
# (a build time is a property of the machine, so it is not asserted, the same
# way go-hello run 04 reports its transfer rate).
vgate_assert 01 python-archive tools/gate/spec-support/live-selfhost-go.pyar assert-01-python-01

# Run 02: the product the guest built, executed by the kernel — the RUN half of
# the build loop, one monitor exec (see this spec's header for why it is not a
# third child in run 01). Its pinned lines are the fixture's own vocabulary
# (phase 0a's runtime surface: console, sbrk heap growth, a GC cycle).
#
# No `procs HELLO2.ELF exited status=0` assert: the run stops ON the program's
# last pinned line, which is printed before the process is reaped, so the exit
# line races the stop rather than reporting on the program. The
# absent-exception asserts are what rule out a crash.
vgate_run 02 -- --script '$RUN_DIR/script2.txt' --script-expect 'virelai-go OK' --timeout 300

vgate_assert 02 serial-contains 'exec: loaded HELLO2.ELF'
vgate_assert 02 serial-contains 'hello from virelai'
vgate_assert 02 serial-contains 'GOOS=virelai GOARCH=arm64 gc runtime alive'
vgate_assert 02 serial-contains 'heap: wrote 1048576 bytes'
vgate_assert 02 serial-contains 'gc: cycle completed'
vgate_assert 02 serial-contains 'virelai-go OK'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'
vgate_assert 02 serial-absent 'cannot allocate memory'

# ---------------------------------------------------------------------------
# M112a (#2413) run 03 — the fleet leg. One boot, one driver run: the pinned
# fleet list, per-ELF named refusals (never a silently widened allowlist),
# the FLEET.MF manifest on the share, and a bounded smoke exec per product.
# wm=none keeps every EL0 task slot free for toolchain children.

vgate_file script3.txt <<'EOF'
exec GOBUILD.ELF fleet
EOF

vgate_setup_python_archive tools/gate/spec-support/live-selfhost-go.pyar setup-02

# Run 03: one driver, ~250 sequential spawn-and-wait children, 18 smoke
# execs. The timeout is wide for the same reason run 01's is — a link child
# reading tens of MiB of archives off the 2048-byte share channel is slow,
# and there are eighteen of them. A premature kill would fake failure, not
# evidence.
vgate_run 03 -- --script '$RUN_DIR/script3.txt' --script-expect 'fleet: fleet ' --timeout 5400

vgate_assert 03 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 03 serial-contains 'exec: loaded GOBUILD.ELF'
vgate_assert 03 serial-contains 'fleet: GOCALC.ELF built sha256='
vgate_assert 03 serial-contains 'fleet: NOTE.ELF built sha256='
vgate_assert 03 serial-contains 'fleet: GOEDIT.ELF built sha256='
vgate_assert 03 serial-contains 'fleet: GOTERM.ELF built sha256='
vgate_assert 03 serial-contains 'fleet: WEB.ELF built sha256='
vgate_assert 03 serial-contains 'fleet: GOSH.ELF built sha256='
vgate_assert 03 serial-contains 'fleet: GOTOP.ELF built sha256='
vgate_assert 03 serial-contains 'fleet: GOSET.ELF built sha256='
vgate_assert 03 serial-contains 'fleet: GODIFF.ELF built sha256='
vgate_assert 03 serial-contains 'fleet: GOVIEW.ELF built sha256='
vgate_assert 03 serial-contains 'fleet: GOSOUND.ELF built sha256='
vgate_assert 03 serial-contains 'fleet: FLINT.ELF built sha256='
vgate_assert 03 serial-contains 'fleet: STORE.ELF built sha256='
vgate_assert 03 serial-contains 'fleet: AGENTD.ELF built sha256='
vgate_assert 03 serial-contains 'fleet: GOBUILD.ELF built sha256='
vgate_assert 03 serial-contains 'fleet: GOFILES.ELF refused dep_unsupported'
vgate_assert 03 serial-contains 'fleet: PULSE.ELF refused dep_unsupported'
vgate_assert 03 serial-contains 'fleet: GOHELP.ELF refused dep_unsupported'
vgate_assert 03 serial-contains 'fleet: GOSTALGIA.ELF refused external_tree'
vgate_assert 03 serial-contains 'fleet: smoke GOCALC.ELF'
vgate_assert 03 serial-contains 'fleet: smoke GOBUILD.ELF'
vgate_assert 03 serial-contains 'fleet: manifest -> /host/FLEET.MF'
# The OK line's counts are derived (M207a): built = fleet.txt rows minus
# the pinned refusal table. serial-contains takes fixed strings only, so
# the expected line is computed here instead.
vgate_assert 03 python-archive tools/gate/spec-support/live-selfhost-go.pyar assert-03-python-01
vgate_assert 03 serial-absent 'fleet: fleet INCOMPLETE'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'cannot allocate memory'
vgate_assert 03 serial-absent 'exited status=139'

# The manifest is the card's deliverable: every pinned row carries the
# source hash, the toolchain stamp, and both sha256 columns; every built
# ELF passes the kernel's own loader rules (the same elf_rules the other
# runs share). Refusals are named, never silent.
vgate_assert 03 python-archive tools/gate/spec-support/live-selfhost-go.pyar assert-03-python-02

# Diagnostic, never-fail: child crashes write kernel tombstones to
# crash/<pid>-<name>.txt on the share — surface them in the report so a
# mid-fleet fault is legible evidence, not an invisible stack.
vgate_assert 03 python-archive tools/gate/spec-support/live-selfhost-go.pyar assert-03-python-03

# ---------------------------------------------------------------------------
# M112b (#2414) run 04 — the package-test leg. GOBUILD.ELF's `test` verb runs
# the pinned package list (user/go/gobuild/testpkgs.txt, staged as
# /host/TESTPKGS.TXT): for every run row the guest's own cmd/compile builds a
# test ELF — package test variant + external test package + a generated
# testmain driving testing.MainStart — and the guest's own cmd/link links it,
# then the driver execs it under -test.v with its stream bound to a capture
# file and reduces it to a named verdict. GOSELF-style receipts land per leg
# on the share: /host/TESTOUT/<TAG>.ok|.fail plus the aggregate TESTS.MF
# manifest and TESTOUT/summary.txt. `excluded` rows are pinned
# non-participants — every user/go package with test files that is not run
# in-guest is named in the list AND in the manifest with its reason
# (needs_asm / dep_unsupported / host_fixture / module_closure).

vgate_file script4.txt <<'EOF'
exec GOBUILD.ELF test
EOF

vgate_setup_python_archive tools/gate/spec-support/live-selfhost-go.pyar setup-03

# Run 04: one driver run over the pinned list — ~4-6 spawn-and-wait children
# per leg (variant + external + testmain compiles, the link, the -test.v
# exec), so the timeout matches the fleet leg's reasoning exactly: a share-
# channel link is the slow step and there are fifty of them.
vgate_run 04 -- --script '$RUN_DIR/script4.txt' --script-expect 'test: tests ' --timeout 5400

vgate_assert 04 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 04 serial-contains 'exec: loaded GOBUILD.ELF'
vgate_assert 04 serial-contains 'test: virelai/clockfmt pass'
vgate_assert 04 serial-contains 'test: virelai/vi excluded needs_asm'
vgate_assert 04 serial-contains 'test: virelai/css excluded host_fixture'
vgate_assert 04 serial-contains 'test: manifest -> /host/TESTS.MF'
vgate_assert 04 serial-contains 'test: receipts -> /host/TESTOUT'
vgate_assert 04 serial-contains 'test: tests OK'
vgate_assert 04 serial-absent 'test: tests INCOMPLETE'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'
vgate_assert 04 serial-absent 'cannot allocate memory'

# TESTS.MF is the deliverable: every pinned run row passed with a real test
# count and a sha256'd ELF on the share, every excluded row is named with
# its reason, and a GOSELF-style receipt file exists per leg — the share
# holds the evidence, not just the serial log.
vgate_assert 04 python-archive tools/gate/spec-support/live-selfhost-go.pyar assert-04-python-01

# Diagnostic, never-fail: child crashes leave kernel tombstones — surface
# them so a mid-test fault is legible evidence, not an invisible stack.
vgate_assert 04 python-archive tools/gate/spec-support/live-selfhost-go.pyar assert-04-python-02
