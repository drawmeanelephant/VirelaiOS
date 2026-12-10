# live-addrspaces.spec -- per-task user address spaces on VZ hardware:
# EL0 payload runs at fixed text VA + ASLR stack, `addrspaces` shows
# TTBR1=0/T0SZ=16, EL1h tasks share the kernel root, user-el0 owns its
# root with only text+stack EL0 leaves and zero EL0 Device leaves.
# Mirrors tools/verify-live-addrspaces.sh (claim 5804).

vgate_name live-addrspaces "per-task TTBR0 roots, EL1-only kernel overlay, MMIO excluded from EL0"
vgate_repeat 1 BOOTS
vgate_fmt boot/src/*.zig kernel/src/*.zig build.zig

vgate_file script.txt <<'EOF'
syscalls
uaccess
addrspaces
echo rx-addrspaces-ok
EOF

vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-after 'tasks user-el0 exited status=7' --script-expect "rx-addrspaces-ok"$'\n' --timeout 45

vgate_assert 01 serial-exact 'VirelaiOS kernel has seized control.' 1
vgate_assert 01 serial-count 'syscall: write ok n=23' 1
vgate_assert 01 serial-exact 'uaccess: efault ok n=8' 1
vgate_assert 01 serial-exact '  1 sys_write calls=3' 1
vgate_assert 01 serial-exact 'uaccess: valid=0 fault=1 recovered=1 copies=3 validation_faults=1 unbacked=1' 1
vgate_assert 01 serial-exact 'userspace: el0=1 svc=2 roundtrips=1 arg=2 result=2 rejected=0' 1
vgate_assert 01 serial-exact 'rx-addrspaces-ok' 1
vgate_assert 01 serial-count 'addrspaces: user text=0x0000000000400000 stack=0x' 1
vgate_assert 01 serial-count ' el0_device=0' 1
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/live-addrspaces.pyar assert-01-python-01
