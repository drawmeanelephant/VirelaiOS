# live-sh-complete.spec -- M45 card SH3 class-B gate (issue #1079, ADR 0021 D6),
# retargeted to GOSH by M68b (#1450).
#
# The shell's line editor handles Tab completion and Ctrl+R
# reverse-i-search. The script runs status43 once (history entry),
# Tab-completes `hel` -> `help` (builtin) and runs it (`builtins:`), then
# Ctrl+R types `status`, recalls the status43 history entry, accepts and
# re-runs it (status43: alive twice). Markers are single writes. Boot default
# unchanged: nothing attaches until the shell does.
#
# HOST PREREQ: bash tools/go/build-gosh.sh -> .build/go/GOSH.ELF

vgate_name live-sh-complete "#1079 SH3 Tab completion + Ctrl+R reverse-i-search on the userland shell"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
exec GOSH.ELF serial
EOF

vgate_setup_python_archive tools/gate/spec-support/live-sh-complete.pyar setup-01

vgate_setup_python_archive tools/gate/spec-support/live-sh-complete.pyar setup-02

vgate_run 01 -- --screen '$RUN_DIR/screen' --script '$RUN_DIR/script.txt' --script2 '$RUN_DIR/edit.bin' --script2-after 'gosh: attached' --script-expect 'status43: exiting' --script-expect-tail 20 --timeout 100

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'gosh: ready'
vgate_assert 01 serial-contains 'gosh: attached'
vgate_assert 01 serial-contains 'builtins:'
vgate_assert 01 serial-contains 'reverse-i-search'
vgate_assert 01 serial-contains 'status43: alive'
vgate_assert 01 serial-count 'status43: alive' 2
vgate_assert 01 serial-absent '\[EXC\]'
vgate_assert 01 serial-absent '[EXC] parking:'
