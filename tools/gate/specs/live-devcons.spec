# live-devcons.spec — M22 D14: DEVCONS.BIN developer console on VZ.
# Proves the typed-input path: boot with GPU, exec DEVCONS.BIN, type
# `gofiles.elf`, run that child through sys_exec, then verify its directory
# listing, clean close, decoded input events, syscall accounting, and the
# rendered command echo in the scanout.

vgate_name live-devcons "M22 D14: DEVCONS.BIN developer console on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script.txt <<'EOF'
exec DEVCONS.BIN
EOF

vgate_file script2.txt <<'EOF'
dui close 3
EOF

vgate_file script3.txt <<'EOF'
input
procs
syscalls
echo devcons-typed-sweep-done
EOF

vgate_setup_python_archive tools/gate/spec-support/live-devcons.pyar setup-01

vgate_run 01 -- --display --screen '$RUN_DIR/gpu-screen' --via-virtio --script '$RUN_DIR/script.txt' --input-string $'gofiles.elf\n' --input-string-after 'devcons: settled' --script2 '$RUN_DIR/script2.txt' --script2-after 'gofiles: ready' --script3 '$RUN_DIR/script3.txt' --script3-after 'gofiles OK' --screenshot-after 'gofiles OK' --script-expect 'devcons-typed-sweep-done' --timeout 180

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'exec: loaded DEVCONS.BIN size='
vgate_assert 01 serial-contains 'devcons: open'
vgate_assert 01 serial-contains 'devcons: ready'
vgate_assert 01 serial-contains 'devcons: settled'
vgate_assert 01 serial-contains 'gofiles: open id=3'
vgate_assert 01 serial-contains 'gofiles: list /host'
vgate_assert 01 serial-contains 'gofiles: entry APPS.TXT file'
vgate_assert 01 serial-contains 'gofiles: ready'
vgate_assert 01 serial-contains 'gofiles: close'
vgate_assert 01 serial-contains 'gofiles OK'
vgate_assert 01 serial-contains 'input: armed=0 fifo=0/64 dropped=0 events=12'
vgate_assert 01 serial-contains '28 sys_exec calls=1'
vgate_assert 01 serial-absent '[EXC] parking'

vgate_assert 01 snapshot-archive 'gpu-screen*' tools/gate/spec-support/live-devcons.pyar assert-01-snapshot-01
