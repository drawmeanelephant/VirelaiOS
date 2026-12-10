# live-forensics.spec — the last-words recorder gate. The default boot must report enabled=0;
# a recorder that is always on would violate byte-identical default output.
# After `forensics on`, IRQ and rotation records must reach serial before death as `fx: site=...`;
# those are the sites a silent VZ death otherwise lands between. `dump` is the forced-tail path.
# The runner's `vm-stop` verdict is asserted because loss of the VZ delegate removes the reason line.
# entry/rearm/shot are required call-site probes. `spur` is reported in the census but not required:
# a healthy boot can legitimately ack zero spurious interrupts.

vgate_name live-forensics "#1278 -- last-words recorder: off by default, records reach serial"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script.txt <<'EOF'
forensics status
forensics on
tasks
forensics dump
forensics status
echo fx-ok
EOF

vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-after "expensive" --timeout 120

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
# (1) Off by default, on a boot nothing armed.
vgate_assert 01 serial-contains 'forensics: enabled=0 pending=0 emitted=0 truncated=0'
# (2) It reaches serial once armed.
vgate_assert 01 serial-contains 'fx: site=irq'
vgate_assert 01 serial-contains 'fx: site=rotate'
# (4) The #1261 probes reach serial too.
vgate_assert 01 serial-contains 'fx: site=entry'
vgate_assert 01 serial-contains 'fx: site=rearm'
vgate_assert 01 serial-contains 'fx: site=shot'
vgate_assert 01 serial-contains 'forensics: dump wrote='
vgate_assert 01 serial-contains 'fx-ok'
# (3) The HOST half is wired. The runner now reports a stop verdict on every
# run, and this boot ends with no error, so the verdict must be the explicit
# "none reported" -- the line the pre-#1278 runner never printed at all. It
# fails if the VZ delegate stops being installed (`runner.vm.delegate =`),
# which is precisely how #1261 lost a whole investigation to a bare state=3.
vgate_assert 01 output-contains 'vm-stop: state='
vgate_assert 01 output-contains 'reason=<none reported by VZ>'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/live-forensics.pyar assert-01-python-01
