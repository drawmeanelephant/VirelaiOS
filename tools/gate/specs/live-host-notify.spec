# live-host-notify.spec -- seat toasts cross the glass as signed NOTIFY_OUT records drained by the runner, including click-through focus, flags-off and no-credential postures.
# The burst intentionally exceeds the one-record-per-tick/four-outstanding staging bound; `notify drop total=` accounting is the overflow evidence, not a failure.
# On the bare runner, verified records must drop with reason=no_bundle: the honest negative control for the bundle-owned banner path.
# The click trigger must use the same signed NOTIFY_FOCUS path as a macOS banner click; sender identity matters because seat drop notices drain before the GOFILES toast.
# --screen is required for the seat GPU path and drop-lane display path; --via-virtio carries input to GOFILES.
# The lane fails closed per lane: no credential means no arm and no seat lane, never a boot failure; flags-off must stay byte-silent.

vgate_name live-host-notify "M108d #2328: seat toasts -> NOTIFY_OUT records -> macOS banners, bundle-gated, rate-limited (ADR 0051 D5)"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script-seat.txt <<'EOF'
exec GOTABWM.ELF
EOF

vgate_file script-files.txt <<'EOF'
exec GOFILES.ELF /host/NFY
EOF

vgate_file script-nop.txt <<'EOF'
echo run03-booted
EOF

vgate_setup_python_archive tools/gate/spec-support/live-host-notify.pyar setup-01

# ---- 01: toasts cross the glass as signed NOTIFY_OUT records -----------------
# The drop gesture fires on the seat's armed marker; GOFILES execs after
# adoption so its paste burst lands mid-lane. The input is `G c` (yank the
# last entry, SRC.TXT) then `g`+j's to each dir, `l` in, `p` paste, `h` back
# — five pastes, five `copied SRC.TXT` toasts, one burst over the lane's
# staging bound. The tail gives the 1/tick emit drain time to finish.
vgate_run 01 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio \
    --script '$RUN_DIR/script-seat.txt' \
    --host-notify \
    --host-drop \
    --host-drop-file '$RUN_DIR/drop-src/A.QOI' \
    --host-drop-file '$RUN_DIR/drop-src/B.QOI' \
    --host-drop-file '$RUN_DIR/drop-src/C.QOI' \
    --host-drop-after 'gotabwm: hostint armed' \
    --host-cmd-after 'gotabwm: hostint notify-out seq=5:notify-click' \
    --script2 '$RUN_DIR/script-files.txt' --script2-after 'gotabwm: hostint armed' \
    --input-string $'Gcglphgjlphgjjlphgjjjlphgjjjjlp' \
    --input-string-after 'gofiles: ready' \
    --script-expect 'gofiles: notify sent' --script-expect-tail 15 --timeout 300

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 01 serial-contains 'gotabwm: registered'
# The shared session armed with BOTH lane bits named.
vgate_assert 01 output-contains 'host-int: armed lanes=drop,notify epoch='
vgate_assert 01 serial-contains 'gotabwm: hostint armed epoch='
vgate_assert 01 serial-contains 'lanes=drop,notify'
# The drop notices became seat toasts (sender id 0) AND app toasts landed.
vgate_assert 01 serial-contains 'gotabwm: notify id=0 host drop: A.QOI'
vgate_assert 01 serial-contains 'gofiles: notify sent copied SRC.TXT'
# The egress: seat-side emit receipts and the bare runner's honest drops —
# every seq the seat emitted, the runner consumed and named no_bundle with
# the running count (the ADR's `dropped reason=<code> n=<count>`).
vgate_assert 01 serial-contains 'gotabwm: hostint notify-out seq=1'
vgate_assert 01 output-contains 'host-notify: dropped reason=no_bundle seq=1 n=1'
# The staging-overflow drop itself is pinned host-side (GOFILES keypacing
# under three Go runtimes lands one toast per several ticks, so the lane's
# 4-deep staging never fills against a runner draining at 250 ms) —
# gotabwm TestHostNotifyOverflowDropsOldest proves the `notify drop
# total=` accounting reuse and TestHostNotifyBackpressuredHolds the
# 4-outstanding hold; class-B proves the 1/tick pacing below.
# The bare runner never claims a post it cannot make.
vgate_assert 01 python-archive tools/gate/spec-support/live-host-notify.pyar assert-01-python-01
vgate_assert 01 serial-absent '[EXC] parking:'

# M127c (#2601, ADR 0051 V2-D3): the click-through leg. The notify-click
# bus verb fires once the seat's fifth emit marker is on serial — by then
# the runner has consumed earlier NOTIFY_OUTs, so the verb has a
# "most recent" to answer. The bare runner's click path is the same one
# didReceive takes: emit a signed NOTIFY_FOCUS{sender} (NFOCUS-00000001)
# which the seat verifies and turns into a real focus.
vgate_assert 01 output-contains 'host-ui: cmd=notify-click vm=1 state=performed'
vgate_assert 01 output-contains 'host-notify: click-focus id='
vgate_assert 01 serial-contains 'gotabwm: hostint notify-focus seq=1 id='
vgate_assert 01 serial-contains 'gotabwm: tab focus id='
vgate_assert 01 serial-contains 'gotabwm: host focus id='
vgate_assert 01 python-archive tools/gate/spec-support/live-host-notify.pyar assert-01-python-02

# ---- 02: flags-off is byte-silent ---------------------------------------------
# Same credential+seat posture on a CLEAN share, no --host-notify: the
# runner never creates HOSTINT/, writes no record, never touches the
# center; the seat's once-per-tick listing sees a directory that never
# exists — zero lane markers either end.
vgate_run 02 -- \
    --screen '$RUN_DIR/screen-02' \
    --cvc-file '$RUN_DIR/off-share' \
    --script '$RUN_DIR/script-seat.txt' \
    --script-expect 'gotabwm: mode live' --script-expect-tail 8 --timeout 180

vgate_assert 02 serial-contains 'gotabwm: registered'
vgate_assert 02 serial-contains 'gotabwm: mode live'
vgate_assert 02 serial-absent 'gotabwm: hostint'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 python-archive tools/gate/spec-support/live-host-notify.pyar assert-02-python-01

# ---- 03: --host-notify without the credential refuses no_credential ----------
# The share has the seat but no `host-int` row: the runner refuses at arm,
# the boot continues with the lane dead, and the seat never arms (no row,
# no engine — D7). Nothing is created or polled.
vgate_run 03 -- \
    --screen '$RUN_DIR/screen-03' \
    --cvc-file '$RUN_DIR/nocred-share' \
    --host-notify \
    --script '$RUN_DIR/script-nop.txt' \
    --script-expect 'run03-booted' --script-expect-tail 5 --timeout 120

vgate_assert 03 output-contains 'host-int: refuse lane=notify reason=no_credential'
vgate_assert 03 serial-contains 'run03-booted'
vgate_assert 03 serial-absent 'gotabwm: hostint'
vgate_assert 03 python-archive tools/gate/spec-support/live-host-notify.pyar assert-03-python-01
