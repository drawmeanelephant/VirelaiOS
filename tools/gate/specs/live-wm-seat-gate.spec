# live-wm-seat-gate.spec — provenance gating of the WM seat on VZ.
# REGISTER is limited to kernel-context spawns, configured seat-program launcher children, or
# cap_proc_admin because the seat receives raw input fan-out plus writable scanout.
# The positive control is monitor-exec'd WNDSTUB.BIN registering and unregistering cleanly. The negative
# control is the same binary launched as a non-seat child of GOSH, which must refuse EACCES.
# `wndstub: registered` must appear exactly once; a second occurrence means the unfixed keylogger shape is back.

vgate_name live-wm-seat-gate "M97g #2079: WM seat REGISTER is provenance-gated on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

# Phase 1: the monitor registers WNDSTUB itself (kernel-spawned seat);
# the stub ticks, presents, exits, and the shim resumes -- all before the
# shell takes the console.
vgate_file script.txt <<'EOF'
wm
exec WNDSTUB.BIN
EOF

# Phase 2: after the seat released, hand the console to GOSH serial.
vgate_file script2.txt <<'EOF'
exec GOSH.ELF serial
EOF

vgate_setup_python_archive tools/gate/spec-support/live-wm-seat-gate.pyar setup-01

vgate_run 01 -- \
    --screen '$RUN_DIR/screen' \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2.txt' --script2-after 'wm: unregistered, shim resumed' \
    --script3 '$RUN_DIR/typed-wm.bin' --script3-after 'gosh: attached' \
    --script-expect 'wndstub: register refused' --timeout 120

# The kernel-spawned registration (monitor exec) is unchanged end to end.
vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'wndstub: registered'
vgate_assert 01 serial-contains 'wndstub: tick'
vgate_assert 01 serial-contains 'wndstub: present ok'
vgate_assert 01 serial-contains 'wm: unregistered, shim resumed'
# The GOSH child tried: its submit record is the proof the exec ran in EL0
# (an EL0 `sys_exec` never prints the monitor's `exec: loaded` line).
vgate_assert 01 serial-contains 'gosh: attached'
vgate_assert 01 serial-contains 'gosh: line exec WNDSTUB.BIN'
# ...and was refused: the refusal marker landed and the seat stayed free
# (one registered marker total -- the kernel-spawned run only).
vgate_assert 01 serial-contains 'wndstub: register refused'
vgate_assert 01 serial-count 'wndstub: registered' 1
vgate_assert 01 serial-absent '[EXC] parking:'
