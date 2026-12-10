# live-host-outbox.spec -- M127d (#2602, ADR 0051 V2-D5) class-B: the
# OUTBOX export lane end to end. Guest intent (GOSH `export`, planted
# REQ markers) -> the seat's signed OUTBOX record -> the runner's
# verify -> the move into --host-outbox-dir. It is the drop arc
# reversed: the REQ is unsigned intent, the record is provenance, and an
# unmarked payload in OUTBOX/ is the mirror of an unannounced INBOX
# plant -- inert forever.
#
# Run 01 is the arc on one boot: arm -> lane-adoption -> GOSH `export`
# staged REQ -> seat emit -> host move -> suspension mid-flight ->
# a second export held through the suspend and landing after resume ->
# every planted REQ refusal named -> the unsigned plant sitting inert.
# The REQ plants exercise the seat's refusal table live: a REQ naming
# nothing (gone), one carrying a traversal name and one carrying an
# invalid name (name_rejected), one naming a directory
# (unsupported_kind) and one naming an over-cap payload
# (payload_too_large) -- the marker is deleted, the payload is left in
# place, and nothing is emitted. A REQ for COLL.TXT emits and moves all
# the way to the destination, where nine pre-filled collision slots force
# the runner's own name_rejected (the move-side refusal the seat cannot
# see coming).
#
# Run 02 is the per-epoch quota: 65 REQ+payload plants drain at the
# seat's 1-REQ/tick bound into 65 signed records; the runner accepts 64
# and refuses the 65th quota_exceeded -- the hostile-guest wall, counted
# per epoch.
#
# Run 03 is the flags-off posture (D7): the credentialed share, zero
# lane flags -- no OUTBOX/, no REQ watch, no lane markers, and a GOSH
# `export` refusing io_error because the dir it would stage into was
# never created.
#
# Run 04 is no_credential: the flag is up but the share has no host-int
# row -- the arm refuses lane=outbox no_credential and nothing is
# created.
#
# HOST PREREQ:
#   bash tools/go/build-gotabwm.sh   ->  .build/go/GOTABWM.ELF
#   bash tools/go/build-gosh.sh      ->  .build/go/GOSH.ELF

vgate_name live-host-outbox "M127d #2602: OUTBOX export lane -- REQ intent -> signed TagOutbox -> host Downloads (ADR 0051 V2-D5)"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script-seat.txt <<'EOF'
exec GOTABWM.ELF
EOF

# Once the seat has adopted lanes=outbox, GOSH -c runs the real `export`
# builtin against a share file -- REQ + payload staged under OUTBOX/.
vgate_file script-export.txt <<'EOF'
exec GOSH.ELF -c "export DOCS/HELLO.TXT"
EOF

# During the suspended window the same gesture stages a REQ that sits
# unsigned until resume -- the REQ is inert intent, so the suspension
# holds it, the resume drains it.
vgate_file script-susp.txt <<'EOF'
exec GOSH.ELF -c "export DOCS/SUSP.TXT"
echo rx-outbox-done
EOF

vgate_setup_python_archive tools/gate/spec-support/live-host-outbox.pyar setup-01

# ---- 01: the arc on one boot -----------------------------------------------
# Marker-ordered: armed -> reveal-export probe (disabled: nothing landed
# yet) -> the first GOSH export -> suspend on its staged marker -> the
# suspended-era export -> resume on ITS staged marker -> everything
# drains and lands.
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
# ONE session, the outbox bit named at both ends; the suspend/resume
# cycle re-adopts lanes=- then lanes=outbox a second time.
vgate_assert 01 output-contains 'host-int: armed lanes=outbox epoch='
vgate_assert 01 serial-count 'lanes=outbox' 2
vgate_assert 01 serial-contains 'lanes=-'
# The bus verbs the lane registered itself: reveal-export disabled with
# nothing landed, both lane toggles performed.
vgate_assert 01 output-contains 'host-ui: cmd=reveal-export vm=1 state=disabled'
vgate_assert 01 output-contains 'host-ui: cmd=lane-outbox vm=1 state=performed'
# Both exports staged; the suspended one waited for the resumed mask.
vgate_assert 01 serial-contains 'gosh: export staged name=HELLO.TXT'
vgate_assert 01 serial-contains 'gosh: export staged name=SUSP.TXT'
vgate_assert 01 serial-contains 'gotabwm: hostint outbox seq='
# The planted REQ refusal table, each named and its marker deleted.
vgate_assert 01 serial-contains 'gotabwm: hostint refuse lane=outbox reason=gone'
vgate_assert 01 serial-contains 'gotabwm: hostint refuse lane=outbox reason=name_rejected'
vgate_assert 01 serial-contains 'gotabwm: hostint refuse lane=outbox reason=unsupported_kind'
vgate_assert 01 serial-contains 'gotabwm: hostint refuse lane=outbox reason=payload_too_large'
# The move-side refusals: COLL.TXT's signed record moved all the way to
# the destination and was refused there -- the landing grammar is the
# host's to enforce.
vgate_assert 01 output-contains 'host-int: refuse lane=outbox reason=name_rejected'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/live-host-outbox.pyar assert-01-python-01

# ---- 02: the per-epoch quota -----------------------------------------------
# 65 REQ+payload plants drain at the seat's one-REQ-per-tick bound: the
# REQ names sort so emit seq == plant index, and the 65th signed record
# hits the runner's 64-export epoch wall -> quota_exceeded, record
# consumed, payload left in OUTBOX/.
vgate_run 02 -- \
    --screen '$RUN_DIR/screen-02' \
    --cvc-file '$RUN_DIR/quota-share' \
    --script '$RUN_DIR/script-seat.txt' \
    --host-outbox --host-outbox-dir '$RUN_DIR/dest-quota' \
    --script-expect 'gotabwm: hostint outbox seq=65' --script-expect-tail 12 --timeout 300

vgate_assert 02 output-contains 'host-int: armed lanes=outbox epoch='
vgate_assert 02 output-contains 'host-int: refuse lane=outbox reason=quota_exceeded'
vgate_assert 02 python-archive tools/gate/spec-support/live-host-outbox.pyar assert-02-python-01

# ---- 03: flags-off is byte-silent for the lane ------------------------------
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

# ---- 04: no_credential refuses the lane at arm ------------------------------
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
