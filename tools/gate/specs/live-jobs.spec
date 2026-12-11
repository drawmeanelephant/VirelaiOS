# live-jobs.spec -- foreground/background jobs: `exec ... &` launch
# lines, `jobs` listing, one Done line with the real registry status,
# and an honest bounded-wait timeout on the eternal child.
# Mirrors tools/verify-live-jobs.sh (M19 P7, issue #296).

# exec-order: self-sequenced -- `fg 2` reaps STATUS43.BIN before the closing
# `echo jobs-done` the run ends on, so the `Done: ... (exit=43)` line the python
# assert counts is already logged. `fg 1` returns early by design (bounded wait
# on the eternal child; nothing asserted after it needs COUNTER.BIN output).

vgate_name live-jobs "background jobs with real exit status on VZ"
vgate_share seed
vgate_repeat 1 BOOTS
vgate_fmt boot/src/*.zig kernel/src/*.zig build.zig
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
exec COUNTER.BIN &
jobs
exec STATUS43.BIN &
echo filler-1
echo filler-2
fg 1
echo drain-a
echo drain-b
fg 2
echo drain-c
echo jobs-done
EOF

vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-expect 'jobs-done' --timeout 60

vgate_assert 01 serial-contains 'VirelaiOS kernel'
vgate_assert 01 serial-contains 'jobs-done'
vgate_assert 01 python-archive tools/gate/spec-support/live-jobs.pyar assert-01-python-01
