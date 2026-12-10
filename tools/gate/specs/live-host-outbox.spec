# live-host-outbox.spec -- signed OUTBOX export: guest REQ intent, seat emission, runner verification/move, suspend/resume, quota, flags-off and no-credential legs.
# An unmarked payload in OUTBOX/ is the mirror of an unannounced INBOX plant: it must remain inert forever.
# REQ negatives are exact: the marker is deleted, the payload stays, and nothing emits for missing/traversal/invalid names, directories or over-cap payloads.
# Collision refusal is host move-side and cannot be known by the seat.
# The quota is per epoch and hostile-guest facing: 64 records pass and the 65th refuses quota_exceeded after draining at one REQ/tick.
# With flags off even the staging directory is absent, so GOSH export's io_error is intended; no_credential similarly creates nothing.

vgate_name live-host-outbox "M127d #2602: OUTBOX export lane -- REQ intent -> signed TagOutbox -> host Downloads (ADR 0051 V2-D5)"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script-seat.txt <<'EOF'
exec GOTABWM.ELF
EOF

# Once the seat has adopted lanes=outbox, GOSH -c runs the real `export` builtin against a share
# file -- REQ + payload staged under OUTBOX/.
vgate_file script-export.txt <<'EOF'
exec GOSH.ELF -c "export DOCS/HELLO.TXT"
EOF

# During the suspended window the same gesture stages a REQ that sits unsigned until resume -- the
# REQ is inert intent, so the suspension holds it, the resume drains it.
vgate_file script-susp.txt <<'EOF'
exec GOSH.ELF -c "export DOCS/SUSP.TXT"
echo rx-outbox-done
EOF

vgate_setup_python_archive tools/gate/spec-support/live-host-outbox.pyar setup-01

# 01: the arc on one boot
vgate_run 01 -- \
    --screen '$RUN_DIR/screen' \
    --script '$RUN_DIR/script-seat.txt' \
    --script2 '$RUN_DIR/script-export.txt' --script2-after 'lanes=outbox' \
    --script3 '$RUN_DIR/script-susp.txt' --script3-after 'lanes=-' \
    --host-outbox --host-outbox-dir '$RUN_DIR/dest' \
    --host-cmd-after 'gotabwm: hostint armed:reveal-export' \
    --host-cmd-after 'gosh: export staged name=HELLO.TXT:lane-outbox' \
    --host-cmd-after 'gosh: export staged name=SUSP.TXT:lane-outbox' \
    --script-expect 'rx-outbox-done' --script-expect-tail 15 --timeout 240

vgate_assert 01 serial-contains 'gotabwm: registered'

vgate_assert 01 output-contains 'host-int: armed lanes=outbox epoch='
vgate_assert 01 serial-count 'lanes=outbox' 2
vgate_assert 01 serial-contains 'lanes=-'

vgate_assert 01 output-contains 'host-ui: cmd=reveal-export vm=1 state=disabled'
vgate_assert 01 output-contains 'host-ui: cmd=lane-outbox vm=1 state=performed'

vgate_assert 01 serial-contains 'gosh: export staged name=HELLO.TXT'
vgate_assert 01 serial-contains 'gosh: export staged name=SUSP.TXT'
vgate_assert 01 serial-contains 'gotabwm: hostint outbox seq='

vgate_assert 01 serial-contains 'gotabwm: hostint refuse lane=outbox reason=gone'
vgate_assert 01 serial-contains 'gotabwm: hostint refuse lane=outbox reason=name_rejected'
vgate_assert 01 serial-contains 'gotabwm: hostint refuse lane=outbox reason=unsupported_kind'
vgate_assert 01 serial-contains 'gotabwm: hostint refuse lane=outbox reason=payload_too_large'

vgate_assert 01 output-contains 'host-int: refuse lane=outbox reason=name_rejected'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/live-host-outbox.pyar assert-01-python-01

# 02: the per-epoch quota
vgate_run 02 -- \
    --screen '$RUN_DIR/screen-02' \
    --cvc-file '$RUN_DIR/quota-share' \
    --script '$RUN_DIR/script-seat.txt' \
    --host-outbox --host-outbox-dir '$RUN_DIR/dest-quota' \
    --script-expect 'gotabwm: hostint outbox seq=65' --script-expect-tail 12 --timeout 300

vgate_assert 02 output-contains 'host-int: armed lanes=outbox epoch='
vgate_assert 02 output-contains 'host-int: refuse lane=outbox reason=quota_exceeded'
vgate_assert 02 python-archive tools/gate/spec-support/live-host-outbox.pyar assert-02-python-01

# 03: flags-off is byte-silent for the lane
vgate_run 03 -- \
    --screen '$RUN_DIR/screen-03' \
    --cvc-file '$RUN_DIR/off-share' \
    --script '$RUN_DIR/script-seat.txt' \
    --script2 '$RUN_DIR/script-export.txt' --script2-after 'gotabwm: mode live' \
    --script-expect 'gosh: export refused target=DOCS/HELLO.TXT reason=io_error' \
    --script-expect-tail 6 --timeout 180

vgate_assert 03 serial-contains 'gotabwm: registered'
vgate_assert 03 serial-contains 'gotabwm: mode live'
vgate_assert 03 serial-contains 'gosh: export refused target=DOCS/HELLO.TXT reason=io_error'
vgate_assert 03 serial-absent 'gotabwm: hostint'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 python-archive tools/gate/spec-support/live-host-outbox.pyar assert-03-python-01

# 04: no_credential refuses the lane at arm
vgate_run 04 -- \
    --screen '$RUN_DIR/screen-04' \
    --cvc-file '$RUN_DIR/nocred-share' \
    --host-outbox --host-outbox-dir '$RUN_DIR/dest-nocred' \
    --script '$RUN_DIR/script-seat.txt' \
    --script-expect 'gotabwm: mode live' --script-expect-tail 6 --timeout 180

vgate_assert 04 output-contains 'host-int: refuse lane=outbox reason=no_credential'
vgate_assert 04 serial-contains 'gotabwm: mode live'
vgate_assert 04 serial-absent 'gotabwm: hostint'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 python-archive tools/gate/spec-support/live-host-outbox.pyar assert-04-python-01
