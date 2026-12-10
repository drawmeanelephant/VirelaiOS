# go-args.spec -- proves the argv+envp chain for GOOS=virelai programs on
# real VZ: loader packing, rt0 conversion to the SysV vectors, runtime.argslice
# and runtime.envs, and the GOMAXPROCS env override.
# Scope is the GAP-layout Go linker path only. Contiguous ELFs still refuse
# args; native Zig tools use DSK1's own argv block.
# exec-order is assert-proven: the expected output is the program's own line,
# so a green run proves the exec'd program ran and cannot be a script-echo
# race. The fixture also asserts argv[0] is the exec'd file.

vgate_name go-args "issue #1163 B2 / #1226: raw-ELF exec argv+envp -> Go os.Args / GOMAXPROCS on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

# Wait on the program's own output line (same race fix as go-hello).
vgate_file script.txt <<'EOF'
set GOMAXPROCS=1
exec GOARGS.ELF alpha beta
EOF

vgate_setup_python_archive tools/gate/spec-support/go-args.pyar setup-01

vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-expect 'go-args n=3' --timeout 120

vgate_assert 01 serial-contains 'exec: loaded GOARGS.ELF'
vgate_assert 01 serial-contains 'go-args n=3'
vgate_assert 01 serial-contains '[GOARGS.ELF] [alpha] [beta]'
vgate_assert 01 serial-contains 'go-args env n=1'
vgate_assert 01 serial-contains '[GOMAXPROCS=1]'
vgate_assert 01 serial-contains 'go-args procs=1'
vgate_assert 01 serial-absent '[EXC] parking:'
