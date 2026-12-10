# live-zc.spec -- M32 Lane 2: on-machine Zig subset compiler produces ELF loader runs

vgate_name live-zc "M32 Lane 2 -- compile ON the machine, run the output"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_setup_python_archive tools/gate/spec-support/live-zc.pyar setup-01

vgate_file script.txt <<'EOF'
ls
strace exec ZC.BIN APP.Z LABELS.Z FMT.Z BUILDER.Z RING.Z MAIN.ELF
EOF

vgate_file script2.txt <<'EOF'
ls
exec MAIN.ELF
echo rx-zc-ok
EOF

# M70c S3 (issue #1455): the dialect lift's in-guest leg. Same compile+exec
# shape as run 01, on tests/zc-corpus/s3-break.z — the compiler is asked to
# lower `break`/`continue` and the RUN is what proves the jumps land where the
# fixture's self-checks say they must. The two spin guards are asserted ABSENT
# by name: if `continue` in a `for` skipped the step, the program reports
# itself rather than hanging the gate on a timeout.
vgate_file script3.txt <<'EOF'
ls
strace exec ZC.BIN S3.Z S3.ELF
EOF

vgate_file script4.txt <<'EOF'
ls
exec S3.ELF
echo rx-s3-ok
EOF

vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-after "tasks user-el0 exited status=7" --script2 '$RUN_DIR/script2.txt' --script2-after "zc: successfully compiled in-guest" --script-expect "tasks user-exec exited status=72" --timeout 90

vgate_run 02 -- --script '$RUN_DIR/script3.txt' --script-after "tasks user-el0 exited status=7" --script2 '$RUN_DIR/script4.txt' --script2-after "zc: successfully compiled in-guest" --script-expect "tasks user-exec exited status=72" --timeout 90

vgate_assert 01 serial-contains "VirelaiOS kernel has seized control."
vgate_assert 01 serial-contains "APP.Z"
vgate_assert 01 serial-contains "RING.Z"
vgate_assert 01 serial-contains "zc: successfully compiled in-guest"
vgate_assert 01 serial-contains "exec: loaded MAIN.ELF size="
vgate_assert 01 serial-contains "z3b-start"
vgate_assert 01 serial-contains "z3b-ok"
vgate_assert 01 serial-contains "tasks user-exec exited status=72"
vgate_assert 01 serial-contains "tasks user-exec reaped"
vgate_assert 01 serial-contains "rx-zc-ok"
vgate_assert 01 serial-contains "smp: secondary runs="
vgate_assert 01 serial-absent "[EXC] parking:"
vgate_assert 02 serial-contains "S3.Z"
vgate_assert 02 serial-contains "zc: successfully compiled in-guest"
vgate_assert 02 serial-contains "exec: loaded S3.ELF size="
vgate_assert 02 serial-contains "tasks user-exec exited status=72"
vgate_assert 02 serial-contains "s3-start"
vgate_assert 02 serial-contains "s3-while-break"
vgate_assert 02 serial-contains "s3-while-continue"
vgate_assert 02 serial-contains "s3-range-break"
vgate_assert 02 serial-contains "s3-range-continue"
vgate_assert 02 serial-contains "s3-array-continue"
vgate_assert 02 serial-contains "s3-nested-break"
vgate_assert 02 serial-contains "s3-defer-break"
vgate_assert 02 serial-contains "s3-loop-exit"
vgate_assert 02 serial-contains "s3-all-ok"
vgate_assert 02 serial-absent "s3-range-continue-spin"
vgate_assert 02 serial-absent "s3-array-continue-spin"
vgate_assert 02 serial-absent "[EXC] parking:"
vgate_assert 02 python-archive tools/gate/spec-support/live-zc.pyar assert-02-python-01

vgate_assert 01 python-archive tools/gate/spec-support/live-zc.pyar assert-01-python-01
