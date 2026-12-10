# go-gostalgia-proc.spec -- M95e (#2013): the pinned Gostalgia child-process
# model over real kernel EL0 processes — gsport/child + supervise under the
# overlaid internal/process, driven by cmd/gsproc (GSPROC.ELF) inside the
# guest. Proven in one boot: spawn + bounded APPLOG capture (the only
# output channel an EL0 child has), clean exit 0, an EXTERNAL monitor kill
# -> status 137 + latest-only receipt, a BRK fault -> status 139 +
# receipt, and an on-failure crash loop that spends its 5-retry budget
# (6 starts, give-up, refused restart) with the registry's live rows back
# at baseline — no slot leak, no ENOSPC.
#
# wm=none keeps supervisor + fixture children inside the task budget.
# The fixture ELF is staged under four names (GSCHK/GSKILL/GSFAULT/GSLOOP)
# because the monitor's `kill <name>` reaches only the lowest-id row of a
# name — the kill child needs a name no other phase uses. The kill is a
# scripted second phase: --script2 fires once `gsproc: running name=GSKILL`
# appears in serial, the same claim-4613 sequencing live-kill uses.
#
# exec-order: assert-proven -- the run ends on `gsproc: complete`, a marker
# emitted only after every phase's state/code/restart accounting checked.

vgate_name go-gostalgia-proc "M95e: Gostalgia children as EL0 processes — bounded capture, receipts, M92c supervision"
vgate_share arm
vgate_runner_flags -Xswiftc -DSPIKE

vgate_setup_python_archive tools/gate/spec-support/go-gostalgia-proc.pyar setup-01

vgate_file launch.txt <<'EOF'
exec GSPROC.ELF
EOF
vgate_file kill.txt <<'EOF'
kill GSKILL.ELF
EOF

vgate_file kill-receipt.expected <<'EOF'
app=GSKILL
outcome=restart=0/0 status=137 backoff_s=0
last-log:
EOF
vgate_file fault-receipt.expected <<'EOF'
app=GSFAULT
outcome=restart=0/0 status=139 backoff_s=0
last-log:
childfix GSFAULT line 0
childfix GSFAULT line 1
EOF
vgate_file loop-receipt.expected <<'EOF'
app=GSLOOP
outcome=restart=5/5 status=3 backoff_s=0
last-log:
EOF

vgate_run 01 -- \
    --script '$RUN_DIR/launch.txt' \
    --script2 '$RUN_DIR/kill.txt' --script2-after 'gsproc: running name=GSKILL' \
    --script-expect 'gsproc: complete' --timeout 300

vgate_assert 01 serial-contains 'gsproc: ready baseline='
vgate_assert 01 serial-contains 'gsproc: exit name=GSCHK state=stopped code=0'
vgate_assert 01 serial-contains 'gsproc: applog GSCHK childfix GSCHK line 0'
vgate_assert 01 serial-contains 'gsproc: applog GSCHK childfix GSCHK line 3'
vgate_assert 01 serial-contains 'gsproc: capture name=GSCHK lines=4 truncated=false'
vgate_assert 01 serial-contains 'gsproc: running name=GSKILL pid='
vgate_assert 01 serial-contains 'kill: GSKILL.ELF armed'
vgate_assert 01 serial-contains 'gsproc: exit name=GSKILL state=failed code=137'
vgate_assert 01 serial-contains 'gsproc: exit name=GSFAULT state=failed code=139'
vgate_assert 01 serial-contains 'gsproc: loop name=GSLOOP state=failed starts=6 restarts=5 code=3'
vgate_assert 01 serial-contains 'gsproc: refused name=GSLOOP'
vgate_assert 01 serial-contains 'gsproc: procs baseline='
vgate_assert 01 serial-contains 'gsproc: complete'
vgate_assert 01 serial-absent 'gsproc: FAIL'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'ENOSPC'
vgate_assert 01 serial-absent 'fatal error:'
vgate_assert 01 share-equals CRASH/GSKILL.TXT kill-receipt.expected
vgate_assert 01 share-equals CRASH/GSFAULT.TXT fault-receipt.expected
vgate_assert 01 share-equals CRASH/GSLOOP.TXT loop-receipt.expected

vgate_assert 01 python-archive tools/gate/spec-support/go-gostalgia-proc.pyar assert-01-python-01
