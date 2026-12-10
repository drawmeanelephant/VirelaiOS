# go-btmath.spec — Bubble Tea itself running on VirelaiOS, not a reimplementation.
# Only input, output, and window-size seams are adapted; a VirelaiOS console is not a
# POSIX tty and cannot provide the size by ioctl.
# The load-bearing proof is /host/BTMATH/SESSION.TXT read back on the host with the
# exact session record. App-printed success without running the model cannot pass.
# `btmath: OK` is printed only after the session is saved.

vgate_name go-btmath "Bubble Tea (charm.land/bubbletea/v2) runs a TUI on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
exec -u0 BTMATH.ELF --selftest
EOF

vgate_setup_python_archive tools/gate/spec-support/go-btmath.pyar setup-01

vgate_run 01 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script-expect 'btmath: OK' --timeout 300

vgate_assert 01 serial-contains 'btmath: start'
vgate_assert 01 serial-contains 'Bubble Math'
vgate_assert 01 serial-contains '9 + 8 = ?'
vgate_assert 01 serial-contains 'btmath: key 1'
vgate_assert 01 serial-contains 'Correct. +10 points'
vgate_assert 01 serial-contains 'Not quite: 5, not 6.'
vgate_assert 01 serial-contains 'Skipped.'
vgate_assert 01 serial-contains 'Session over. Final score 65.'
vgate_assert 01 serial-contains 'btmath: saved '
vgate_assert 01 serial-contains 'btmath: round played=5 score=65 correct=3 wrong=2'
vgate_assert 01 serial-contains 'btmath: OK'
# The app checks its own results IN the guest and prints the verdict to the
# guest console. No shell, no Unix tool and no host-side script is involved:
# this line is produced by BTMATH.ELF running inside VirelaiOS.
# -u0: since M97g (#2082) the programmatic clipboard slots are CAP_CLIPBOARD
# gated and there is no EL0 elevation path, so the selftest's WriteAll/ReadAll
# round-trip only succeeds under a system-principal spawn.
vgate_assert 01 serial-contains 'btmath: selftest begin checks=13'
vgate_assert 01 serial-contains 'btmath: selftest score got=65 want=65 PASS'
vgate_assert 01 serial-contains 'btmath: selftest clipboard got=65 want=65 PASS'
vgate_assert 01 serial-contains 'btmath: selftest frame-wrong got=Not quite: 5, not 6. want=present PASS'
vgate_assert 01 serial-contains 'btmath: selftest record-written got=SESSION.TXT want=written PASS'
vgate_assert 01 serial-contains 'btmath: selftest RESULT PASS checks=13 failed=0'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'

vgate_assert 01 python-archive tools/gate/spec-support/go-btmath.pyar assert-01-python-01
