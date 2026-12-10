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

# --- 01: toasts cross the glass as signed NOTIFY_OUT records ---
# The drop gesture fires on the seat's armed marker; GOFILES execs after adoption so its paste
# burst lands mid-lane.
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

vgate_assert 01 output-contains 'host-int: armed lanes=drop,notify epoch='
vgate_assert 01 serial-contains 'gotabwm: hostint armed epoch='
vgate_assert 01 serial-contains 'lanes=drop,notify'

vgate_assert 01 serial-contains 'gotabwm: notify id=0 host drop: A.QOI'
vgate_assert 01 serial-contains 'gofiles: notify sent copied SRC.TXT'

vgate_assert 01 serial-contains 'gotabwm: hostint notify-out seq=1'
vgate_assert 01 output-contains 'host-notify: dropped reason=no_bundle seq=1 n=1'

vgate_assert 01 python-archive tools/gate/spec-support/live-host-notify.pyar assert-01-python-01
vgate_assert 01 serial-absent '[EXC] parking:'

vgate_assert 01 output-contains 'host-ui: cmd=notify-click vm=1 state=performed'
vgate_assert 01 output-contains 'host-notify: click-focus id='
vgate_assert 01 serial-contains 'gotabwm: hostint notify-focus seq=1 id='
vgate_assert 01 serial-contains 'gotabwm: tab focus id='
vgate_assert 01 serial-contains 'gotabwm: host focus id='
vgate_assert 01 python-archive tools/gate/spec-support/live-host-notify.pyar assert-01-python-02

# --- 02: flags-off is byte-silent ---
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

# --- 03: --host-notify without the credential refuses no_credential ---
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
