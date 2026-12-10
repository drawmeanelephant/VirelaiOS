# go-selftest.spec — the guest-owned pass/fail gate. Serial is the heartbeat; host-share files are the proof.
# Intake is the anti-embedding control: canonical and one-character-altered fixtures must be copied from bytes actually read.
# File-ABI cases pair guest receipts with independent host checks and byte-exact `.copy` evidence; claims without landed bytes fail.
# The window receipt must match both kernel and TABWM ids; w/h is the tab-aware content viewport, not the requested 640x400, and no pixels are golden.
# MIME sniffing is magic-before-extension; README.TXT carrying PNG magic must report `image`.
# This is the live regression for the fresh-buffer kernel->user copy defect: read helpers do not pre-touch destinations, and zero-filled reads fail.
# Hardening cases pin append, chunked big writes, truncate clamping, fsync/errors, safe publish, snapshots, trash, leases, and absent-data-disk honesty.
# Snapshot verification is independent: the host rebuilds and reparses the bundle; `corrupt=refused` means a one-byte-short bundle must never parse.
# Lease foreign records are hand-rendered VLEASE1; stale/dead-holder takeover and foreign-release preservation are the safety invariants.
# The deterministic byte-exact report, share-contains count, and want_summary must be updated together when a case is added.
# clock-epoch is bounded before clock-set, which deliberately runs last and restores the boot clock.

vgate_name go-selftest "issues #1382-#1386 M61b-f: GOSELF.ELF runs the guest self-test cases over host-seeded intake fixtures, the file-ABI case pack and the window receipt; the host reads REPORT.txt and every OUT/ receipt on the share (share-assert pilot)"
# M221b (#4050) scan result: NOT evidence-transport-only. The file-ABI
# cases below make host-share writes/renames/fsync/delete/directory semantics
# the behavior under test, so this spec stays on the custom file channel.
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
tabwm
tabwm start
EOF

vgate_file script2.txt <<'EOF'
exec GOSELF.ELF
EOF

# M196a (#3351): the admin provisioning leg — the monitor's -u0 spawn is
# the only CAP_PROC_ADMIN caller in the run, so the slot-96 gestures land
# here and nowhere else (the plain run above names them EACCES).
vgate_file script3.txt <<'EOF'
exec -u0 GOSELF.ELF --secret-admin
EOF

vgate_file secret-set-admin.expected <<'EOF'
case secret-set-admin ask=1 listed=yes commit=0 readback=yes status=committed oversized=einval full=enospc drop=dropped
EOF

# The expected bytes for the two share-equals asserts. vgate_file bodies are
# newline-terminated by contract, which is exactly REPORT.txt's shape (the
# report ends on the summary line + one newline, ADR 0031), so the fixture and
# the share file are byte-comparable without any trailing-newline games.
vgate_file report.expected <<'EOF'
case intake pass
case intake-altered pass
case clock-monotonic pass
case file-write pass
case file-roundtrip pass
case file-truncate pass
case file-delete pass
case file-list pass
case file-append pass
case file-bigwrite pass
case file-clamp pass
case file-fsync pass
case file-errors pass
case file-write-safe pass
case trash pass
case file-write-publish pass
case mime pass
case file-snapshot pass
case app-logs pass
case file-lease pass
case secret-set pass
case window pass
case disk pass
case audio-capture pass
case clock-epoch pass
case clock-set pass
summary cases=26 failed=0
EOF
vgate_file clock-set.expected <<'EOF'
case clock-set refused=4 stepped=+100 restored=yes
EOF
vgate_file file-lease.expected <<'EOF'
case file-lease dir=LEASES clock=yes foreign-refused=-11 stale-takeover=ok dead-holder=ok foreign-release=-11 release=ok free=0
EOF
vgate_file app-log.expected <<'EOF'
line-04
line-05
line-06
line-07
line-08
line-09
line-10
line-11
line-12
line-13
line-14
line-15
line-16
line-17
line-18
line-19
line-20
line-21
line-22
line-23
line-24
line-25
line-26
line-27
line-28
line-29
line-30
line-31
line-32
line-33
line-34
line-35
EOF
vgate_file app-log-receipt.expected <<'EOF'
app=GOSELF.ELF
outcome=panic: fixture failure
last-log:
line-28
line-29
line-30
line-31
line-32
line-33
line-34
line-35
EOF
vgate_file trash.expected <<'EOF'
M81a trash fixture
EOF

# The canonical intake fixture as the spec seeds it (see the setup hook). The
# assert is that the GUEST left it alone: IN/ belongs to the host (ADR 0031 D2).
vgate_file intake-fixture.expected <<'EOF'
goself intake fixture v1
EOF

vgate_setup_python_archive tools/gate/spec-support/go-selftest.pyar setup-01

vgate_run 01 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'selftest: summary ' \
    --script-expect 'goself: secret-admin done' --timeout 240

# M94f: preserve run 01 and its pinned receipts above. Later boots use isolated
# A/B rings; only after run 01's original asserts do we stage the new apps and
# select wm=none. The producer stage waits for the viewer's first completed
# poll, and the run ends on its own completion marker.
vgate_file log-tail.txt <<'EOF'
exec -u0 LOGVIEW.ELF -text -polls 10 -follow export
EOF
vgate_file log-level.txt <<'EOF'
exec -u0 LOGVIEW.ELF -text -level W -polls 6 -follow export
EOF
vgate_file log-tag.txt <<'EOF'
exec -u0 LOGVIEW.ELF -text -tag net -polls 6 -follow export
EOF
vgate_file log-app.txt <<'EOF'
exec -u0 LOGVIEW.ELF -text -app A -polls 6 -follow export
EOF
vgate_file log-grep.txt <<'EOF'
exec -u0 LOGVIEW.ELF -text -grep line=000003 -polls 6 -follow export
EOF
vgate_file log-producers.txt <<'EOF'
exec -u0 LOGFIX.ELF A 1 12
exec -u0 LOGFIX.ELF B 1 12
EOF
vgate_file log-filter-producers.txt <<'EOF'
exec -u0 LOGFIX.ELF A 4 4
exec -u0 LOGFIX.ELF B 4 4
EOF
vgate_file log-reset.py <<'PY'
import os, shutil
share = os.environ["VG_SHARE"]
for name in ("APPLOG", "LOGEXPORT"):
    shutil.rmtree(os.path.join(share, name), ignore_errors=True)
os.mkdir(os.path.join(share, "APPLOG"))
PY
vgate_file log-tasks.txt <<'EOF'
tasks
EOF

vgate_run tail -- --script '$RUN_DIR/log-tail.txt' \
    --script2 '$RUN_DIR/log-producers.txt' --script2-after 'logview: ready text' \
    --script3 '$RUN_DIR/log-tasks.txt' --script3-after 'logfix: active app=B' \
    --script-expect 'logview: done' --timeout 45
vgate_assert tail serial-contains 'exec: loaded LOGVIEW.ELF'
vgate_assert tail serial-count 'exec: loaded LOGFIX.ELF' 2
vgate_assert tail serial-contains 'logview: A 1 D net line=000001'
vgate_assert tail serial-contains 'logview: B 1 D net line=000001'
vgate_assert tail serial-absent 'gap app='
vgate_assert tail serial-absent 'logview: error'
vgate_assert tail serial-absent 'logfix: error'
vgate_assert tail serial-absent '[EXC] parking:'
vgate_assert tail python-archive tools/gate/spec-support/go-selftest.pyar assert-tail-python-01

vgate_run level -- --script '$RUN_DIR/log-level.txt' \
    --script2 '$RUN_DIR/log-filter-producers.txt' --script2-after 'logview: ready text' \
    --script-expect 'logview: done' --timeout 45
vgate_assert level serial-contains 'logview: A 3 W net line=000003'
vgate_assert level serial-contains 'logview: B 4 E ui line=000004'
vgate_assert level serial-absent 'gap app='
vgate_assert level python-archive tools/gate/spec-support/go-selftest.pyar assert-level-python-01

vgate_run tag -- --script '$RUN_DIR/log-tag.txt' \
    --script2 '$RUN_DIR/log-filter-producers.txt' --script2-after 'logview: ready text' \
    --script-expect 'logview: done' --timeout 45
vgate_assert tag serial-contains 'logview: A 1 D net line=000001'
vgate_assert tag serial-contains 'logview: B 3 W net line=000003'
vgate_assert tag serial-absent 'gap app='
vgate_assert tag python-archive tools/gate/spec-support/go-selftest.pyar assert-tag-python-01

vgate_run app -- --script '$RUN_DIR/log-app.txt' \
    --script2 '$RUN_DIR/log-filter-producers.txt' --script2-after 'logview: ready text' \
    --script-expect 'logview: done' --timeout 45
vgate_assert app serial-contains 'logview: A 1 D net line=000001'
vgate_assert app serial-absent 'logview: B '
vgate_assert app serial-absent 'gap app='
vgate_assert app python-archive tools/gate/spec-support/go-selftest.pyar assert-app-python-01

vgate_run grep -- --script '$RUN_DIR/log-grep.txt' \
    --script2 '$RUN_DIR/log-filter-producers.txt' --script2-after 'logview: ready text' \
    --script-expect 'logview: done' --timeout 45
vgate_assert grep serial-contains 'logview: A 3 W net line=000003'
vgate_assert grep serial-contains 'logview: B 3 W net line=000003'
vgate_assert grep serial-absent 'gap app='
vgate_assert grep python-archive tools/gate/spec-support/go-selftest.pyar assert-grep-python-01

vgate_file log-gap.txt <<'EOF'
exec -u0 LOGVIEW.ELF -text -app A -polls 6 -follow export
EOF
vgate_file log-burst.txt <<'EOF'
exec -u0 LOGFIX.ELF A 64 64
EOF
vgate_run gap -- --script '$RUN_DIR/log-gap.txt' \
    --script2 '$RUN_DIR/log-burst.txt' --script2-after 'logview: ready text' \
    --script-expect 'logview: done' --timeout 45
vgate_assert gap serial-contains 'gap app=A lost=32'
vgate_assert gap serial-contains 'logview: A 100096 E ui line=000064'
vgate_assert gap serial-absent 'logview: error'
vgate_assert gap serial-absent 'logfix: error'
vgate_assert gap python-archive tools/gate/spec-support/go-selftest.pyar assert-gap-python-01

vgate_file log-window.txt <<'EOF'
exec -u0 LOGVIEW.ELF -app A
EOF
vgate_file log-window-producer.txt <<'EOF'
exec -u0 LOGFIX.ELF A 1 12
EOF
vgate_file log-window-close.txt <<'EOF'
tasks
EOF
vgate_run window -- --screen '$RUN_DIR/log-screen' --via-virtio \
    --script '$RUN_DIR/log-window.txt' --script-after 'gotabwm: present' \
    --script2 '$RUN_DIR/log-window-producer.txt' --script2-after 'logview: present' \
    --script3 '$RUN_DIR/log-window-close.txt' --script3-after 'logview: A 3 W net line=000003' \
    --input-chords 'escape' --input-chords-after 'logview: A 3 W net line=000003' \
    --script-expect 'logview: close' --timeout 60
vgate_assert window serial-contains 'logview: declare accepted'
vgate_assert window serial-count 'logview: present' 2
vgate_assert window serial-contains 'logview: A 3 W net line=000003'
vgate_assert window serial-absent 'logview: error'
vgate_assert window serial-absent '[EXC] parking:'

# M97g (#2085): the diagnostic-label binding, proven live. A privileged
# producer mints ring C; the unprivileged legs then fail closed — a
# foreign-label append is EACCES (no FORGED ring appears) and a foreign
# ring read is EACCES. The viewer's own render is covered by every leg
# above running the same -u0 path.
# The legs are serialized (one run per exec): three concurrent Go apps
# plus the desktop sit near the top of the global task table's usable
# occupancy (max_tasks=64 after M129b; it was 16 when this leg split —
# serialization is retained, not re-proven) and a crowded boot can still
# eat a late-starting runtime's Ms.
vgate_file log-bound-seed.txt <<'EOF'
exec -u0 LOGFIX.ELF C 1 2
EOF
vgate_run bound-seed -- --script '$RUN_DIR/log-bound-seed.txt' \
    --script-expect 'logfix: done app=C' --timeout 45
vgate_file log-bound-forge.txt <<'EOF'
exec LOGFIX.ELF FORGED 1 1
EOF
vgate_run bound-forge -- --script '$RUN_DIR/log-bound-forge.txt' \
    --script-expect 'logfix: error app=FORGED rc=-7' --timeout 45
vgate_file log-bound-view.txt <<'EOF'
exec LOGVIEW.ELF -text -polls 2
EOF
vgate_run bound-view -- --script '$RUN_DIR/log-bound-view.txt' \
    --script-expect 'logview: error rc=-7' --timeout 45
vgate_assert bound-seed serial-contains 'logfix: done app=C'
vgate_assert bound-forge serial-contains 'logfix: error app=FORGED rc=-7'
vgate_assert bound-forge serial-absent 'logfix: done app=FORGED'
vgate_assert bound-view serial-contains 'logview: error rc=-7'
vgate_assert bound-view python-archive tools/gate/spec-support/go-selftest.pyar assert-bound-view-python-01

# Keep boot preparation independent of the preceding verdict. A red test must
# not turn all later boots into stale-ring failures.
vgate_assert tail python-archive tools/gate/spec-support/go-selftest.pyar assert-tail-python-02
vgate_assert level python-archive tools/gate/spec-support/go-selftest.pyar assert-tail-python-02
vgate_assert tag python-archive tools/gate/spec-support/go-selftest.pyar assert-tail-python-02
vgate_assert app python-archive tools/gate/spec-support/go-selftest.pyar assert-tail-python-02
vgate_assert grep python-archive tools/gate/spec-support/go-selftest.pyar assert-grep-python-02
vgate_assert gap python-archive tools/gate/spec-support/go-selftest.pyar assert-gap-python-02

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'tabwm: starting TABWM.BIN'
vgate_assert 01 serial-contains 'tabwm: registered'
vgate_assert 01 serial-contains 'tabwm: sidebar-rendered'
vgate_assert 01 serial-contains 'exec: loaded GOSELF.ELF'
vgate_assert 01 serial-contains 'goself: open id='
vgate_assert 01 serial-contains 'goself: declare accepted'
# Per-case heartbeat lines, printed only after the case's syscalls returned.
vgate_assert 01 serial-contains 'selftest: case intake pass'
vgate_assert 01 serial-contains 'selftest: case intake-altered pass'
vgate_assert 01 serial-contains 'selftest: case clock-monotonic pass'
vgate_assert 01 serial-contains 'selftest: case clock-epoch pass'
vgate_assert 01 serial-contains 'selftest: case clock-set pass'
vgate_assert 01 serial-contains 'selftest: case file-write pass'
vgate_assert 01 serial-contains 'selftest: case file-roundtrip pass'
vgate_assert 01 serial-contains 'selftest: case file-truncate pass'
vgate_assert 01 serial-contains 'selftest: case file-delete pass'
vgate_assert 01 serial-contains 'selftest: case file-list pass'
vgate_assert 01 serial-contains 'selftest: case file-append pass'
vgate_assert 01 serial-contains 'selftest: case file-bigwrite pass'
vgate_assert 01 serial-contains 'selftest: case file-clamp pass'
vgate_assert 01 serial-contains 'selftest: case file-fsync pass'
vgate_assert 01 serial-contains 'selftest: case file-errors pass'
vgate_assert 01 serial-contains 'selftest: case trash pass'
vgate_assert 01 serial-contains 'selftest: case file-snapshot pass'
vgate_assert 01 serial-contains 'selftest: case app-logs pass'
vgate_assert 01 serial-contains 'selftest: case file-lease pass'
vgate_assert 01 serial-contains 'selftest: case window pass'
vgate_assert 01 serial-contains 'selftest: case audio-capture pass'
# The files were written BEFORE the summary (ADR 0031 ordering).
vgate_assert 01 serial-contains 'selftest: report /host/SELFTEST/REPORT.txt n='
vgate_assert 01 serial-contains 'selftest: summary /host/SELFTEST/OUT/summary.txt n='
vgate_assert 01 serial-contains 'goself: present'
# The contract line: n=0 means every case passed (the spec stops on this line).
vgate_assert 01 serial-contains 'selftest: FAIL n=0'
vgate_assert 01 serial-contains 'selftest OK'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'
# The window the kernel opened is named by the kernel and by the WM — the two
# reporters the receipt's `win=` is held to below. The id is a runtime value,
# so these are the fixed substrings; the python assert extracts and compares it.
vgate_assert 01 serial-contains 'owner='
vgate_assert 01 serial-contains 'rect=32,32 640x400 ws='
# --- the share asserts (the M61f #1386 pilot) --------------------------------
# REPORT.txt is byte-exact against a vgate_file fixture, and IN/fixture.txt must
# still hold the bytes the setup hook seeded (the guest writes only to OUT/).
# Both also lift the share file they compared into artifacts/ automatically,
# which is what the python block below still does by hand for its own files.
vgate_assert 01 share-equals SELFTEST/REPORT.txt report.expected
vgate_assert 01 share-equals SELFTEST/IN/fixture.txt intake-fixture.expected
# share-contains is the substring kind: the guest's own summary count. Weaker
# than the python's byte-exact summary.txt compare below, and kept deliberately
# as the kind's pilot in a real gate.
vgate_assert 01 share-equals SELFTEST/OUT/trash.copy trash.expected
vgate_assert 01 share-equals SELFTEST/OUT/app-log.copy app-log.expected
vgate_assert 01 share-equals SELFTEST/OUT/file-lease.ok file-lease.expected
# M83b (#1775): the setter drilled on the real kernel -- four out-of-range
# epochs refused, +100 s stepped and read back, then stepped exactly back.
vgate_assert 01 share-equals SELFTEST/OUT/clock-set.ok clock-set.expected
# M196a (#3351): the two provisioning lanes. The plain run's secret-set
# case names every refusal a uid_user caller gets (the consent gestures
# are EACCES, staging is legal but stays pending — no consent given);
# the -u0 probe is the run's ONLY CAP_PROC_ADMIN caller, so ask -> list
# -> commit -> slot-70 read-back lands exactly there.
vgate_assert 01 serial-contains 'selftest: case secret-set pass'
vgate_assert 01 serial-contains 'selftest: case secret-set-admin pass'
vgate_assert 01 serial-count 'exec: loaded GOSELF.ELF' 2
vgate_assert 01 share-equals SELFTEST/OUT/secret-set-admin.txt secret-set-admin.expected
# The takeover evidence: the record as the FOREIGN writer left it (stamped
# past the expiry), not GOSELF's own — the copy is of the pre-takeover text.
vgate_assert 01 share-contains SELFTEST/OUT/file-lease.copy 'token=0123456789abcdef'
vgate_assert 01 share-contains SELFTEST/OUT/file-lease.copy 'path=/host/SELFTEST/LEASE/TARGET.TXT'
vgate_assert 01 share-equals CRASH/GOSELF.ELF.TXT app-log-receipt.expected
vgate_assert 01 share-contains SELFTEST/OUT/summary.txt 'summary cases=26 failed=0'

# The load-bearing assert: the copies and the receipts on the host's own
# filesystem must be byte-exact, the share's directory state must agree with
# what the cases claim they did, and the window receipt must agree with the
# kernel's and the WM's own record of that window. A marker that reported
# success without writing the bytes cannot pass this. The share is a per-run
# temp dir deleted at gate_end, so the files this spec relied on are copied
# into artifacts/ as evidence (ADR 0031 D4) — the two share-* asserts above do
# that for their own files, this block still does it by hand.
#
# NEVER copy a share file to `artifacts/NAME-report.txt`: the harness already
# owns that name (SPEC.md's per-gate report) and a copy there clobbers it.
# This block uses `go-selftest-share-*`, and the share kinds use
# `go-selftest-share-<RELPATH with / and space to _>`.
vgate_assert 01 python-archive tools/gate/spec-support/go-selftest.pyar assert-01-python-01

# M118c (#2481): the EL0 capture leg. SoundInProbe --sound-in --share puts
# the input stream at index 0 and arms the VirtioFS share (the kernel's
# virtio_fs backend — exec's only app source), so the monitor can run
# `GOSELF.ELF --capture-probe`: the headless form of the audio-capture
# case, which prints the verdict to serial and files the receipt on the
# share. Whether frames actually arrive is the HOST's mic-consent answer
# (M118b observed: an unentitled launcher is denied without a prompt and
# the device completes nothing), so BOTH outcomes are pinned — a consented
# host prints the 8192-byte receipt, a denied host the bounded
# `refused=ETIMEDOUT`. Never a hang, never silence.
vgate_assert 01 python-archive tools/gate/spec-support/go-selftest.pyar assert-01-python-02

vgate_assert 01 python-archive tools/gate/spec-support/go-selftest.pyar assert-01-python-03
