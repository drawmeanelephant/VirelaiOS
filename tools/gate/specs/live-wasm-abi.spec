# live-wasm-abi.spec -- WASM contract v2 admission: capability declarations,
# delivery rows, digest/size binding, and named refusal surface on VZ.
# docs/wasm-import-contract.md section 9 is authoritative. Every malformed or
# unauthorized variant must exit with its own named status, never trap; the
# two admitted paths must keep working beside those refusals.
# Test variants are generated at gate time from the pinned corpus module by
# tools/wasm-manifest.py, so WASM.TXT rows describe the exact delivered bytes
# rather than hand-maintained copies.
# Setup requires zig on PATH for the generator/stamper interpreter path.

vgate_name live-wasm-abi "M70e (#1457): contract v2 capability + manifest admission"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script.txt <<'EOF'
exec WASM.BIN TRIO.WASM
echo rx-abi-trio
exec WASM.BIN TICKER.WASM
echo rx-abi-ticker
exec WASM.BIN HIABI.WASM
echo rx-abi-hiabi
exec WASM.BIN UNDECL.WASM
echo rx-abi-undecl
exec WASM.BIN NOROW.WASM
echo rx-abi-norow
exec WASM.BIN TAMPER.WASM
echo rx-abi-tamper
exec WASM.BIN SIZE.WASM
echo rx-abi-size
exec WASM.BIN ESCAL.WASM
echo rx-abi-escal
exec WASM.BIN WC.WASM
echo rx-abi-v1
EOF

vgate_setup_python_archive tools/gate/spec-support/live-wasm-abi.pyar setup-01

# `--script-after` is a FORWARDING GATE (the guest must print it before the
# script is sent) and `--script-expect` ends the run when its marker appears.
# The gate is the boot's own user-el0 line (the marker live-wasm.spec gates on
# too, after the shell is up); the end marker is this script's last echo, so a
# script that never ran cannot pass.
vgate_run 01 -- --display --script '$RUN_DIR/script.txt' --script-after "tasks user-el0 exited status=7" --script-expect "rx-abi-v1" --timeout 180

# --- the v2 module with a row RUNS, and the timer/window/file results are the
#     kernel's answers, not the app's assumptions ---------------------------
vgate_assert 01 serial-contains 'trio: bytes=40'
vgate_assert 01 serial-contains 'trio: win rect=40,40,96,48'
vgate_assert 01 serial-contains 'trio: timers armed=1 canceled=1'
vgate_assert 01 serial-contains 'trio: ok'
vgate_assert 01 serial-contains 'rx-abi-trio'
# NOTE (observed, not a gap in the app): nine execs injected in one script
# produce nine runs but EIGHT `tasks user-exec exited status=` reports — the
# monitor collapses a report when the next run reaps before the previous one
# is drained, and the dropped one is trio's `status=40`. Every refusal's
# report survives, so those statuses are asserted below; trio's byte-count and
# exit-status proof lives in live-wasm.spec, where the runs are staged a phase
# apart and the app's exit line is not racing eight siblings.
vgate_assert 01 serial-contains 'ticker: ok'
vgate_assert 01 serial-contains 'rx-abi-ticker'

# --- §9.1 refusals: named, with their own exit status ---------------------
vgate_assert 01 serial-contains 'wasm: abi: unsupported revision'
vgate_assert 01 serial-contains 'tasks user-exec exited status=14'
vgate_assert 01 serial-contains 'rx-abi-hiabi'
vgate_assert 01 serial-contains 'wasm: abi: undeclared capability'
vgate_assert 01 serial-contains 'tasks user-exec exited status=16'
vgate_assert 01 serial-contains 'rx-abi-undecl'

# --- §9.2 refusals: the delivery is not vouched for ----------------------
vgate_assert 01 serial-contains 'wasm: manifest: no row'
vgate_assert 01 serial-contains 'tasks user-exec exited status=17'
vgate_assert 01 serial-contains 'rx-abi-norow'
vgate_assert 01 serial-contains 'wasm: manifest: digest mismatch'
vgate_assert 01 serial-contains 'tasks user-exec exited status=19'
vgate_assert 01 serial-contains 'rx-abi-tamper'
vgate_assert 01 serial-contains 'wasm: manifest: size mismatch'
vgate_assert 01 serial-contains 'tasks user-exec exited status=18'
vgate_assert 01 serial-contains 'rx-abi-size'
vgate_assert 01 serial-contains 'wasm: manifest: capability not granted'
vgate_assert 01 serial-contains 'tasks user-exec exited status=21'
vgate_assert 01 serial-contains 'rx-abi-escal'

# --- additivity: a v1 module runs with no row, unchanged -----------------
vgate_assert 01 serial-contains '  8  32 320 /host/WC.TXT'
vgate_assert 01 serial-contains 'tasks user-exec exited status=320'
vgate_assert 01 serial-contains 'rx-abi-v1'

# --- and none of this is a trap or a generic parse failure ----------------
vgate_assert 01 serial-absent 'wasm: parse error'
vgate_assert 01 serial-absent 'wasm: validate error'
vgate_assert 01 serial-absent 'wasm: trap'
vgate_assert 01 serial-absent '[EXC] parking:'
