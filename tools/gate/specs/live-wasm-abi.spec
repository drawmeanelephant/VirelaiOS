# live-wasm-abi.spec -- M70e (#1457) contract v2: capability + delivery
# admission, live on Apple Virtualization.framework.
#
# docs/wasm-import-contract.md §9 is the authority. One boot proves the whole
# refusal surface, plus the two paths that must KEEP WORKING:
#
#   * a v2 module with a matching manifest row runs        (TRIO, TICKER)
#   * a v1 module (no `virelai.abi` section) still runs with NO row at all
#     (WC — the additivity promise, the thing every M35 module depends on)
#
# and each §9 refusal is a NAMED error with its own exit status, never a trap:
#
#   HIABI.WASM   virelai.abi=9            -> unsupported revision   exit 14
#   UNDECL.WASM  imports timers, declares  -> undeclared capability  exit 16
#                `debug` only
#   NOROW.WASM   v2, absent from WASM.TXT -> no row                  exit 17
#   TAMPER.WASM  same length and still    -> digest mismatch         exit 19
#                valid, different bytes
#   SIZE.WASM    one benign custom        -> size mismatch           exit 18
#                section appended
#   ESCAL.WASM   row grants `debug`, the  -> capability not granted  exit 21
#                module uses `timer`
#
# Every variant is produced at gate time from the pinned corpus module by
# tools/wasm-manifest.py, so the rows are generated from the exact delivered
# bytes rather than hand-written into this spec.
#
# Host prerequisite: `zig` on PATH (the setup borrows the §7 compile line for
# nothing here — the modules are the checked-in corpus — but `gen`/`stamp` run
# with the same interpreter the project uses).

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
