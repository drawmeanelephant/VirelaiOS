# live-vm-depth.spec -- Milestone 29 (Issue #598, Claim 8247) Class-B gate:
#
# VM Depth: Demand Paging, Copy-on-Write (COW), and Anonymous mmap on real VZ hardware.
#
# Asserts:
#   1. System boots cleanly under VZ on Apple Silicon.
#   2. `exec VMTEST.BIN` loads and executes the M29 test payload at EL0.
#   3. Anonymous `mmap` registers valid user address space regions.
#   4. Translation faults at unmapped addresses trigger on-demand zero-fill page allocation.
#
# Run 02 is the M133d (#2758) acceptance journey: exhaustion + contention
# in ONE boot, K=3 via vgate_repeat — alloc pressure (M133a's EL0EXEC oom
# child), a CPU hog (M133b's SCHEDHOG/SCHEDINT pair on core 1) and a spawn
# storm at the M133c task-pool ceiling (12 x GOSTORM.ELF), all at once.
# Every refusal must be named and the seat still answers a probe.
vgate_name live-vm-depth "Milestone 29 (Issue #598, Claim 8247) Class-B gate:"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 3 BOOTS

vgate_file script.txt <<'EOF'
exec VMTEST.BIN
EOF

vgate_file script2.txt <<'EOF'
echo rx-vmtest-ok
EOF

vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-after "tasks user-el0 exited status=7" --script2 '$RUN_DIR/script2.txt' --script2-after "vmtest: all tests passed" --script-expect "rx-vmtest-ok" --timeout 60

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'vmtest: mmap ok'
vgate_assert 01 serial-contains 'vmtest: demand read ok'
vgate_assert 01 serial-contains 'vmtest: demand write ok'
vgate_assert 01 serial-contains 'vmtest: munmap ok'
vgate_assert 01 serial-contains 'vmtest: eager mmap ok'
vgate_assert 01 serial-contains 'vmtest: all tests passed'
vgate_assert 01 serial-contains 'rx-vmtest-ok'
vgate_assert 01 serial-absent '[EXC] parking:'

# --- run 02: exhaustion + contention journey ---
# Type the OOM pair last so exhaustion overlaps hog/storm seating; script2 fires on the first
# `gostorm: up` and waits out settles/retries, so every refusal precedes the seat probe.

vgate_setup_python_archive tools/gate/spec-support/live-vm-depth.pyar setup-01

vgate_file m133d.txt <<'EOF'
exec -c1 SCHEDHOG.BIN
exec -c1 SCHEDINT.BIN
exec -c1 SCHEDINT.BIN
exec GOSTORM.ELF 6 0
exec GOSTORM.ELF 6 1
exec GOSTORM.ELF 6 2
exec GOSTORM.ELF 6 3
exec GOSTORM.ELF 6 4
exec GOSTORM.ELF 6 5
exec GOSTORM.ELF 6 6
exec GOSTORM.ELF 6 7
exec GOSTORM.ELF 6 8
exec GOSTORM.ELF 6 9
exec GOSTORM.ELF 6 10
exec GOSTORM.ELF 6 11
exec EL0EXEC.BIN oom
exec EL0EXEC.BIN oom reap
EOF

vgate_file m133d-probe.txt <<'EOF'
resources
smp
exec COUNTER.BIN
wm
echo rx-depth-accept-ok
EOF

vgate_run 02 -- --cpus 2 --script '$RUN_DIR/m133d.txt' \
    --script-after 'tasks user-el0 exited status=7' \
    --script2 '$RUN_DIR/m133d-probe.txt' --script2-after 'gostorm: up spawned=' \
    --script2-delay 35 --script-expect 'rx-depth-accept-ok' --timeout 300

vgate_assert 02 serial-contains 'VirelaiOS kernel has seized control.'

vgate_assert 02 serial-exact 'schedhog: armed' 1
vgate_assert 02 serial-exact 'schedint: armed' 2
vgate_assert 02 serial-count 'schedint: hb=' 4

vgate_assert 02 serial-contains 'oom: enomem ok'
vgate_assert 02 serial-contains 'EL0EXEC.BIN exited status=140'
vgate_assert 02 serial-absent 'oom: setrlimit failed'
vgate_assert 02 serial-absent 'oom: mmap unexpected'
vgate_assert 02 serial-absent 'oom: reap-miss'

vgate_assert 02 serial-count 'exec: loaded GOSTORM.ELF' 12
vgate_assert 02 serial-count 'gostorm: up spawned=' 12
vgate_assert 02 serial-contains 'resources: tasks=64/64'
vgate_assert 02 serial-contains 'error: no free scheduler pool slot'

vgate_assert 02 serial-contains 'wm: none (shim compositing)'
vgate_assert 02 serial-contains 'rx-depth-accept-ok'

vgate_assert 02 serial-absent 'fatal error:'
vgate_assert 02 serial-absent 'exited status=139'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 python-archive tools/gate/spec-support/live-vm-depth.pyar assert-02-python-01
