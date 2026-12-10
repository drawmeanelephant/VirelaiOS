# Checked GOSH monitor escape, plus M87c quiet periodic reports while serial
# is owned. Run 02 leaves a partial command unsubmitted for >10 guest seconds
# (two 5-second heartbeat periods), measured by a guest CNTPCT receipt probe.
# The command then writes diagnostic-looking bytes unchanged to the share;
# monitor handback restores version and a newly generated heartbeat.
# Prerequisite: the GOOS=virelai fork and .build/go/GOSH.ELF.

vgate_name live-sh-monitor "#1128 SD1 + #1859 M87c: checked monitor escape and owned-serial routine-report sinks"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
EOF

vgate_setup_python_archive tools/gate/spec-support/live-sh-monitor.pyar setup-01

vgate_setup_python_archive tools/gate/spec-support/live-sh-monitor.pyar setup-02

vgate_run 01 -- --screen '$RUN_DIR/screen' --script '$RUN_DIR/script.txt' --script2 '$RUN_DIR/edit.bin' --script2-after 'gosh: attached' --script3 '$RUN_DIR/edit2.bin' --script3-after 'gosh: monitor' --script-expect 'virelai-kernel' --timeout 120

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
# The seed was ACCEPTED: a refused SETTINGS.TXT would keep shell=monitor and
# the login handoff could not run at all.
vgate_assert 01 serial-absent 'SETTINGS.TXT refused'
vgate_assert 01 serial-contains 'login: shell=sh -> GOSH.ELF serial'
vgate_assert 01 serial-contains 'gosh: ready'
vgate_assert 01 serial-contains 'gosh: attached'
vgate_assert 01 serial-contains 'gosh: monitor'
vgate_assert 01 serial-contains 'virelai-kernel'
# The detach is checked: the failure marker would mean the handover did not
# happen and `version` met a still-attached shell.
vgate_assert 01 serial-absent 'gosh: monitor failed'
vgate_assert 01 serial-absent '[EXC]'
vgate_assert 01 serial-absent '[EXC] parking:'

# The `version` type is sequenced on `gosh: monitor`, which GOSH prints only
# AFTER the checked detach returned: waiting on it waits for a COMPLETED
# handover. The python assert pins the other half — `version` must never reach
# GOSH, so the race names itself instead of only failing on a missing string.
vgate_assert 01 python-archive tools/gate/spec-support/live-sh-monitor.pyar assert-01-python-01

# The probe has no tty and emits only explicit gate receipts. It waits using
# the guest counter, not a host settle delay, while GOSH keeps editing.
vgate_file quiet.go <<'EOF'
package main

import "virelai/vi"

func receipt(tag string, ns int64) {
	vi.ConsoleLine("quiet: " + tag + " ns=" + vi.Itoa64(ns))
}

func main() {
	// Let GOSH finish painting the rest of the input burst before timing
	// the quiet interval. The serial assertion pins that order.
	warmup := vi.Nanos()
	for vi.Nanos()-warmup < 2_000_000_000 {
		vi.Sleep(1)
	}
	start := vi.Nanos()
	receipt("begin", start)
	for vi.Nanos()-start < 11_000_000_000 {
		vi.Sleep(1)
	}
	end := vi.Nanos()
	receipt("end", end)
	// This file is made only when the previously partial line is submitted.
	deadline := end + 30_000_000_000
	for {
		if b, rc := vi.ReadFileAll("/host/QUIET.TXT", 256); rc >= 0 && len(b) > 0 {
			break
		}
		if vi.Nanos() >= deadline {
			vi.ConsoleLine("quiet: receipt timeout")
			vi.Exit(1)
		}
		vi.Sleep(1)
	}
	submitted := vi.Nanos()
	receipt("submitted", submitted)
	// Leave room for a fresh normal heartbeat AFTER monitor handback. The
	// assertion below requires it, not just the passage of this interval.
	for vi.Nanos()-submitted < 7_000_000_000 {
		vi.Sleep(1)
	}
	receipt("finish", vi.Nanos())
	vi.Exit(0)
}
EOF

vgate_file quiet.expected <<'EOF'
timer heartbeat ticks=literal
tasks worker advances=literal
userspace: literal
fx: site=shot literal
EOF

vgate_setup_python_archive tools/gate/spec-support/live-sh-monitor.pyar setup-03

vgate_run 02 -- --screen '$RUN_DIR/quiet-screen' --script '$RUN_DIR/partial.bin' --script-after 'gosh: prompt' --script2 '$RUN_DIR/submit.bin' --script2-after 'quiet: end ns=' --script3 '$RUN_DIR/handback.bin' --script3-after 'gosh: monitor' --script-expect 'quiet: finish ns=' --timeout 120

vgate_assert 02 serial-absent 'SETTINGS.TXT refused'
vgate_assert 02 serial-contains 'login: shell=sh -> GOSH.ELF serial'
vgate_assert 02 serial-contains 'gosh: attached'
vgate_assert 02 serial-contains 'gosh: monitor'
vgate_assert 02 serial-contains 'virelai-kernel'
vgate_assert 02 serial-contains 'timer: armed=1'
vgate_assert 02 serial-absent 'gosh: monitor failed'
vgate_assert 02 serial-absent 'quiet: receipt timeout'
vgate_assert 02 serial-absent '[EXC]'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 share-equals QUIET.TXT quiet.expected

vgate_assert 02 python-archive tools/gate/spec-support/live-sh-monitor.pyar assert-02-python-01
