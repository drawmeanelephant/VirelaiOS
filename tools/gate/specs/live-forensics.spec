# live-forensics.spec -- #1278 class-B gate: the last-words recorder.
#
# What this gate is for: #1261 could not be closed because a dying boot reported
# NOTHING -- no `[EXC]`, no tombstone, just `VZVirtualMachine.State.error` with
# no reason. The recorder's whole claim is that a record reaches serial BEFORE
# the death, so this gate proves the two halves of that claim on real VZ:
#
#   1. OFF BY DEFAULT. The first `forensics status` must report enabled=0, on a
#      boot nothing armed. A recorder that is always on would be paying for
#      itself on every boot, and byte-identical default output is the property
#      that lets it exist at all.
#   2. IT REACHES SERIAL. After `forensics on`, records must appear in the
#      serial log as `fx: site=...` lines -- the IRQ probe (every interrupt the
#      guest services) and the rotation probe (every switch, with the task it
#      switched away from) both have to be there, because those are the two
#      sites a silent death lands between.
#
# The `dump` subcommand is asserted too: it is the path a gate or a human uses
# to force the tail out without waiting for the next ordinary console line.
#
#   3. THE HOST HALF IS WIRED. The runner now reports a stop verdict on every
#      run (`vm-stop: state=… reason=…`). A healthy boot must say VZ reported no
#      reason, which is the one line that disappears if the VZVirtualMachine
#      delegate stops being installed.
#
#   4. THE #1261 PROBES ARE WIRED. `entry` (exception entry, before GIC
#      consumption), `rearm` (comparator programmed, arg = the delta) and
#      `shot` (the console-free idle-loop sample) must all be present: each
#      one is a call site whose silent deletion would zero exactly the
#      reading a dying boot is read for. `spur` is deliberately NOT required
#      here -- a healthy boot legitimately acks zero spurious interrupts --
#      but it is still reported in the site census.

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
