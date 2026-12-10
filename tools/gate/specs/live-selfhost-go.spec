# live-selfhost-go.spec — the in-guest compile/link loop using the guest's own cmd/compile and
# cmd/link, sequenced by spawn-and-wait. GOTOOLCHAIN=local is literal; every input byte is staged.
# The two-boot shape is conservative, not evidence that a third child currently fails: the build
# stays in-guest and the product is monitor-exec'd because that shape is proven green. Do not
# reintroduce the old third-child assumption without fresh measurements.
# The fleet leg builds every pinned FLEET.TXT row and smoke-execs each product. GOSTALGIA's
# `external:` row must remain a named refusal because its source is not share-stageable.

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

vgate_assert 01 python-archive tools/gate/spec-support/live-selfhost-go.pyar assert-01-python-01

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

# One boot, one driver run: the pinned fleet list, per-ELF named refusals (never a silently
# widened allowlist), the FLEET.MF manifest on the share, and a bounded smoke exec per product.
# wm=none keeps every EL0 task slot free for toolchain children.

vgate_file script3.txt <<'EOF'
exec GOBUILD.ELF fleet
EOF

vgate_setup_python_archive tools/gate/spec-support/live-selfhost-go.pyar setup-02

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
vgate_assert 03 python-archive tools/gate/spec-support/live-selfhost-go.pyar assert-03-python-01
vgate_assert 03 serial-absent 'fleet: fleet INCOMPLETE'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'cannot allocate memory'
vgate_assert 03 serial-absent 'exited status=139'

# Refusals are named, never silent.
vgate_assert 03 python-archive tools/gate/spec-support/live-selfhost-go.pyar assert-03-python-02

# Diagnostic, never-fail: child crashes write kernel tombstones to crash/<pid>-<name>.txt on the
# share — surface them in the report so a mid-fleet fault is legible evidence, not an invisible
# stack.
vgate_assert 03 python-archive tools/gate/spec-support/live-selfhost-go.pyar assert-03-python-03

vgate_file script4.txt <<'EOF'
exec GOBUILD.ELF test
EOF

vgate_setup_python_archive tools/gate/spec-support/live-selfhost-go.pyar setup-03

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

vgate_assert 04 python-archive tools/gate/spec-support/live-selfhost-go.pyar assert-04-python-01

# Diagnostic, never-fail: child crashes leave kernel tombstones — surface them so a mid-test
# fault is legible evidence, not an invisible stack.
vgate_assert 04 python-archive tools/gate/spec-support/live-selfhost-go.pyar assert-03-python-03
