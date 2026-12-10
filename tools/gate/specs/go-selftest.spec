# go-selftest.spec -- M61b/M61c/M61d/M61e (issues #1382/#1383/#1384/#1385)
# class-B gate: the first guest-owned pass/fail in the fleet. GOSELF.ELF runs a
# built-in case list on the fixtures the host seeded under IN/, writes
# /host/SELFTEST/REPORT.txt + OUT/ receipts on the share, then prints the
# serial contract of ADR 0031 (`selftest: FAIL n=<N>`, `selftest OK`).
#
# Serial is the heartbeat; the files are the proof. The load-bearing asserts
# read $VG_SHARE on the HOST, so an app that printed `selftest: FAIL n=0`
# without writing the report cannot pass. The run ends on the program's own
# summary marker (SPEC.md idiom 1): a run whose summary never appears fails on
# the expect deadline.
#
# The intake cases (M61c) are the anti-embedding test. The host seeds two
# fixtures with DIFFERENT bodies (IN/fixture.txt = the canonical bytes,
# IN/altered.txt = the same bytes with one character changed) and the guest
# copies the bytes it actually READ into OUT/. An app that answered from a
# constant compiled into the binary cannot pass this: the copies would not
# match the files macOS holds in the share, and `intake-altered` — which must
# find the altered body, not the canonical one — would report the wrong bytes.
#
# The END-TO-END mutation form of ADR 0031 D2 (rewrite IN/fixture.txt itself,
# watch `intake` FAIL) was run once during M61c and is recorded on issue #1383:
# seed IN/fixture.txt with the altered bytes in the setup hook below and the run
# must end on `case intake fail fixture mismatch: got=25 want=25` +
# `selftest: FAIL n=1`. It is deliberately not a second boot in this spec — the
# mismatch path is regression-tested off-guest (`go test ./selftest`,
# TestIntakeFailsOnAMutatedSeed) and the anti-embedding property is what the
# asserts here cover continuously.
#
# M61d (#1384) adds the file-ABI pack, all of it on the share under per-case
# paths: create/write/close/reopen/read-back, truncate-then-read,
# delete-then-reopen-fails, and a directory listing that sees a file and then
# does not. Each case leaves TWO pieces of host-readable evidence — a one-line
# `case <id> …` receipt and, where bytes came back, a `.copy` of the bytes it
# READ (never the bytes it intended) — and the asserts below byte-compare all of
# it. A case that printed a verdict without landing the bytes cannot pass.
#
# The M61d cases are checked twice, on purpose. The receipts are the guest's
# claim about itself; the block below ALSO reads the share's own directory state
# on macOS (OUT/deleted.txt absent, OUT/LIST empty, roundtrip.txt 525 B,
# truncate.txt holding exactly the reconstructed 105-byte prefix). Those are
# facts about the filesystem the guest's syscalls left behind, which no receipt
# can fake — and the reconstructed bodies come from the same one-expression
# units the app writes (`b"goself file abi line\n" * n`), not from a fixture
# file. A `.copy` that does not equal the reconstruction fails the gate.
#
# M61e (#1385) adds the window receipt. Its evidence file is the only one whose
# bytes depend on a RUNTIME value (the id the kernel assigned), so it is matched
# rather than fixed — and then held to the two reporters of that same window
# that are NOT this process:
#
#   * the KERNEL's own open record, `open: id=<N> owner=<pid> rect=<x>,<y>
#     <W>x<H> ws=<k>` (driving_award.zig, the open-attribution marker of issue
#     #990), which also gives the rect as REQUESTED — 32,32 640x400, the app's
#     tabapp.Config;
#   * TABWM's `tabwm: tab-switch idx=<i> id=<N>` line, the WM naming the tab it
#     made active.
#
# The receipt's `win=` must equal both ids, and its `w=`/`h=` must be the
# tab-aware CONTENT VIEWPORT the WM proposed (1100x720 at x=180 — tabwm's
# compute_tab_viewport) rather than the 640x400 the kernel logged at open. That
# last point is what makes the window case worth a boot: a case that restated
# its own request would report 640x400, a number the kernel's open line
# contains, and fail here. The geometry in the receipt therefore comes from
# sys_win_query's read-back of the kernel's window record — a kernel->user copy
# into a fresh buffer, the same path issue #1391 broke and ADR 0032 fixed.
#
# This is NOT a framebuffer golden (the card's non-goal): no pixels are read
# anywhere, no PNG is compared, and nothing in the case knows what the window
# looks like.
#
# M81b (#1762) adds the `mime` case: the file-type table, proved on the share.
# The case WRITES seven fixtures under OUT/MIME/ and READS each one back
# through the file ABI before sniffing it, so the receipt describes bytes that
# came back over the share rather than a constant in the binary. The row that
# carries the card is README.TXT — PNG magic under a .TXT name, reported as
# `image`: magic decides before the extension ever does. The assert below
# byte-compares the receipt AND reads OUT/MIME/ from the host, so a case that
# printed a plausible table without landing the bytes cannot pass.
#
# REGRESSION TEST for #1391 (fixed in the kernel, ADR 0032): the first
# kernel->user copy into a user buffer whose pages EL0 has never written used to
# be silently lost on VZ — the syscall reported the right byte count and the app
# read zeros, because the destination page still resolved for EL1 into the
# kernel's EL1-only identity overlay. The guest's read helper does not touch its
# buffer first (that workaround is deleted), and `intake` reads a host-seeded
# fixture into a fresh buffer; the asserts below require the fixture bytes
# back — in the report, in the OUT/ copies and in the receipts. With the defect
# live, this run ended on `case intake fail read returned 25B of zeros (issue
# #1391)` + `selftest: FAIL n=1` (recorded on #1391). The host's file channel
# was never involved (its stdout shows the bytes served). The M61d read-backs
# and M61e's win_query land in fresh buffers on the same path.
#
# This spec is also the PILOT for the two share-assert kinds added by M61f
# (#1386), the only amendment to tools/gate/SPEC.md since M40 GF2: REPORT.txt
# and the host-seeded IN/fixture.txt are checked with `share-equals` (a
# byte-exact compare against a vgate_file fixture, with the compared share file
# lifted into evidence automatically) and the guest's own summary with
# `share-contains`. The two were proven both ways on VZ before landing — a
# deliberately truncated `report.expected` reddens the run naming share-equals,
# and an unarmed share FAILs rather than skipping (recorded on #1386).
#
# M66a (#1443) extends the file-ABI pack with the hardening semantics, each
# one the ADR 0031 way (guest writes receipts + the bytes it READ, the host
# byte-compares them here on macOS):
#
#   * file-append    — write a base body, REOPEN with MODE_APPEND (no
#                      create), write more: the append write must land at
#                      EOF, so append.txt is base+more (105 B). A dropped
#                      append flag replaces the file and the read-back is
#                      the delta alone.
#   * file-bigwrite  — a 73,500-byte body, far beyond the kernel's
#                      2048-byte sys_file_write stage cap: it only lands
#                      through the confirmed-count chunk loop, and
#                      bigwrite.txt + bigwrite.copy must be byte-exact.
#   * file-clamp     — write 840 B, shrink the SAME handle to 105 B, write
#                      63 B more through the still-open handle: the host's
#                      truncate clamps its cursor, so clamp.txt is kept+extra
#                      (168 B). Without the clamp the write resumes past EOF
#                      and the read-back is neither the length nor the bytes.
#   * file-fsync     — the durability verb (slot 77, ADR 0007 amendment):
#                      fsync=0 on the open handle, closed=-2 (the honest
#                      EBADF) on the closed one; fsync.txt is byte-compared.
#   * file-errors    — the honest error rows, each observed on the share:
#                      missing=-6 (ENOENT), exists=-9 (the file-domain
#                      EEXIST row), isdir=-1 (a WRITE open of a directory),
#                      ninth=-5 (the 8-handle table full).
#
#   * file-write-safe — the publish primitive the M81e (#1765) app
#                      conversions stand on: a long body replaced by a
#                      short one. The read-back is exactly the short
#                      body (a whole-file publish, no tail) and the
#                      sacrificial temp does not survive, so the share
#                      holds one file and no orphan.
#
#   * file-snapshot — the M81g (#1767) snapshot bundle, the DRILL the
#                      card is about. The host seeds four inputs under
#                      IN/ (a settings table, a BINARY session strip, two
#                      documents); the guest carries them into one bundle,
#                      publishes it through the safe write, reads it back,
#                      parses it and republishes every entry under
#                      OUT/RESTORED/. The host then rebuilds the bundle
#                      FROM ITS OWN SEEDED BODIES and byte-compares, so
#                      what is verified is a round trip through the
#                      container rather than the guest agreeing with
#                      itself — and it re-parses the published bundle with
#                      an INDEPENDENT reader, which is what makes the
#                      format self-describing instead of guest-private.
#                      The binary session body is the load-bearing part: a
#                      text-only container could not carry a real strip.
#                      The receipt's `corrupt=refused` is the refusal half,
#                      and a one-byte-short bundle must never parse.
#   * file-write-publish — the seam BOTH shell hooks now call (M81e2
#                      #1787): vi.WriteFilePublish's two contracts. The
#                      REPLACE half is the GOSH history ring save and `>
#                      file` (a long body replaced by a short one, no
#                      tail, no orphan temp). The APPEND half is the
#                      history one-line append and `>>`, and it must ADD
#                      to the file rather than rewrite it — so the
#                      read-back is the whole base-plus-lines body
#                      byte-compared, not a "the new line is present"
#                      contains, which a rewrite-per-line
#                      implementation would also pass.
#
#   * trash — the M81a (#1761) recoverable-delete flow. The guest reads the
#             trashed bytes, restores them to the original path, records both
#             actions in RECENT, and expires an old item at the retention
#             boundary. The host checks the bytes, receipt, trash directory
#             state and recent action order.
#
#   * file-lease — the M81d (#1764) advisory write lease drill: acquire,
#             the foreign refusal (-11), the read-only check agreeing, the
#             STALE takeover (a foreign record stamped past the expiry),
#             the DEAD-HOLDER takeover (a fresh stamp on a pid the procs
#             scan proves gone — the crash shape), the release rules (a
#             foreign record is never deleted; an absent one is a no-op),
#             and the free check. The foreign records are hand-rendered
#             VLEASE1 text (the on-share convention), and the stale one is
#             lifted to OUT/file-lease.copy as the takeover's evidence.
#             `clock=yes` in the receipt is the boot's EFI epoch present;
#             the same drill would prove the pid rules in a no-epoch boot.
#
#   * disk — the M100f (#2311) VLFS leg. This run attaches no --data-disk,
#             so the case records `mounted=no` on /host and passes (a data
#             disk is an enhancement, never a requirement — ADR 0050 D6).
#             The mounted write/fsync/readback drill and its receipts are
#             pinned by live-vlfs-dataroot.spec.
#
# The report fixture below is byte-exact on purpose — the report is
# deterministic (ADR 0031). Adding a case updates the fixture, the
# share-contains case count, and want_summary in the python block.
# M83a (#1774): clock-epoch is a dynamic OUT/ receipt, not a golden report
# value. The host bounds its numeric epoch against its OWN pre/post run
# samples with 60 seconds of slack; -ENOSYS has a named fallback in unit
# tests rather than a made-up calendar value.
# M83b (#1775): clock-set drives the slot-78 setter on the live kernel (the
# refusals, a +100 s step with read-back, the exact restore) and is the LAST
# case, so the clock-epoch bound above still sees the untouched boot clock.
#
# HOST PREREQUISITE (fails the gate honestly when missing):
#   bash tools/go/build-goself.sh   ->  .build/go/GOSELF.ELF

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
vgate_assert level python-archive tools/gate/spec-support/go-selftest.pyar assert-level-python-02
vgate_assert tag python-archive tools/gate/spec-support/go-selftest.pyar assert-tag-python-02
vgate_assert app python-archive tools/gate/spec-support/go-selftest.pyar assert-app-python-02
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
