# live-host-drop.spec -- host-to-guest file-drop lane over signed share
# records: landing, sanitizing, collision naming, over-cap/directory refusal,
# seat notice, and mime dispatch.
# The host gesture must pass through the real NSView drop handler after the
# lane is armed; planted MAC/epoch records are negative controls and must be
# refused. INBOX landings use temp+rename and collision suffixes.
# A marker-timed rewrite between notice and click must trip the attested-size
# binding and refuse open-drop as `changed` instead of dispatching stale bytes.
# Headless arming refuses `lane_disabled` by name and creates no directories.
# Setup checks GOTABWM, GOSH, and GOVIEW.

vgate_name live-host-drop "M108c #2326: host file drop -> /host/INBOX + seat toast + mime dispatch (ADR 0051 D4)"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script-seat.txt <<'EOF'
exec GOTABWM.ELF
EOF

vgate_file script-open.txt <<'EOF'
exec GOSH.ELF -c "open /host/INBOX/PHOTO.QOI"
EOF

vgate_file script-nop.txt <<'EOF'
echo run03-booted
EOF

vgate_setup_python_archive tools/gate/spec-support/live-host-drop.pyar setup-01

# 01: the full drop journey, one boot
# Marker ordering is required: inject after lane armed; the open burst rides the seq=1 consume,
# so open never races delivery.
vgate_run 01 -- \
    --screen '$RUN_DIR/screen' \
    --script '$RUN_DIR/script-seat.txt' \
    --host-drop \
    --host-drop-file '$RUN_DIR/drop-src/PHOTO.QOI' \
    --host-drop-file '$RUN_DIR/drop-src/odd name!.qoi' \
    --host-drop-file '$RUN_DIR/drop-src/a/DUP.QOI' \
    --host-drop-file '$RUN_DIR/drop-src/b/DUP.QOI' \
    --host-drop-file '$RUN_DIR/drop-src/big.bin' \
    --host-drop-file '$RUN_DIR/drop-src/somedir' \
    --host-drop-after 'gotabwm: hostint armed' \
    --host-write 'INBOX/DUP-2.QOI' --host-write-content 'substituted-payload' \
    --host-write-after 'gotabwm: hostint drop seq=3 name=DUP.QOI' \
    --script2 '$RUN_DIR/script-open.txt' --script2-after 'gotabwm: hostint drop seq=1 name=PHOTO.QOI' \
    --pointer-virtio '1250,702,c;640,329,c;640,295,c' \
    --pointer-virtio-after 'gotabwm: hostint drop seq=4 name=DUP-2.QOI' \
    --script-expect 'gotabwm: notify center drop-open DUP.QOI' --script-expect-tail 10 --timeout 300

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 01 serial-contains 'gotabwm: registered'
# The lane armed: ONE shared session, the mask naming drop.
vgate_assert 01 output-contains 'host-int: armed lanes=drop epoch='
vgate_assert 01 serial-contains 'gotabwm: hostint armed epoch='
vgate_assert 01 serial-contains 'lanes=drop'
# The planted refusals on the DROP tag: foreign-epoch signed record and the forgery -- named,
# deleted, never toasted.
vgate_assert 01 serial-contains 'gotabwm: hostint refuse lane=drop reason=stale_epoch'
vgate_assert 01 serial-contains 'gotabwm: hostint refuse lane=drop reason=bad_mac'
vgate_assert 01 serial-absent 'host drop: STALE.QOI'
vgate_assert 01 serial-absent 'host drop: FORGED.QOI'
vgate_assert 01 output-contains 'host-drop: inject files=6'
vgate_assert 01 output-contains 'host-drop: file seq=1 name=PHOTO.QOI'
vgate_assert 01 output-contains 'host-drop: file seq=2 name=odd_name_.qoi'
vgate_assert 01 output-contains 'host-drop: file seq=3 name=DUP.QOI'
vgate_assert 01 output-contains 'host-drop: file seq=4 name=DUP-2.QOI'
vgate_assert 01 output-contains 'host-int: refuse lane=drop reason=payload_too_large'
vgate_assert 01 output-contains 'host-int: refuse lane=drop reason=unsupported_kind'
vgate_assert 01 serial-contains 'gotabwm: hostint drop seq=1 name=PHOTO.QOI'
vgate_assert 01 serial-contains 'gotabwm: hostint drop seq=4 name=DUP-2.QOI'
vgate_assert 01 serial-contains 'gotabwm: notify id=0 host drop: PHOTO.QOI'
vgate_assert 01 serial-contains 'gosh: open launched scheme=file target=/host/INBOX/PHOTO.QOI handler=GOVIEW.ELF'
vgate_assert 01 serial-contains 'gview: open id='
vgate_assert 01 output-contains 'HOST-WRITE: wrote INBOX/DUP-2.QOI'
vgate_assert 01 serial-contains 'gotabwm: notify center open'
vgate_assert 01 serial-contains 'gotabwm: hostint refuse lane=drop reason=changed'
vgate_assert 01 serial-absent 'gotabwm: hostint drop-open name=DUP-2.QOI'
vgate_assert 01 serial-contains 'gotabwm: notify center drop-open DUP.QOI'
vgate_assert 01 serial-contains 'gotabwm: hostint drop-open name=DUP.QOI app=GOVIEW.ELF'
vgate_assert 01 serial-absent '[EXC] parking:'
# The credential never reaches serial or runner stdout.
vgate_assert 01 serial-absent 'dropkey0dropkey0'
vgate_assert 01 python-archive tools/gate/spec-support/live-host-drop.pyar assert-01-python-01

# 02: flags-off is byte-silent
# Same credential+seat posture on a CLEAN share (off-share), no --host-drop: the runner never
# creates INBOX//HOSTINT/, writes no record, registers no drag type; the seat's once-per-tick
# listing sees a directory that never exists -- zero lane markers either end.
vgate_run 02 -- \
    --screen '$RUN_DIR/screen-02' \
    --cvc-file '$RUN_DIR/off-share' \
    --script '$RUN_DIR/script-seat.txt' \
    --script-expect 'gotabwm: mode live' --script-expect-tail 10 --timeout 180

vgate_assert 02 serial-contains 'gotabwm: registered'
vgate_assert 02 serial-contains 'gotabwm: mode live'
vgate_assert 02 serial-absent 'gotabwm: hostint'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 python-archive tools/gate/spec-support/live-host-drop.pyar assert-02-python-01

# 03: headless --host-drop refuses lane_disabled
# The refusal is named at arm -- lane dead, boot continues, and no HOSTINT//INBOX/ is ever
# created (off-share2 stays clean).
vgate_run 03 -- \
    --cvc-file '$RUN_DIR/off-share2' \
    --host-drop \
    --script '$RUN_DIR/script-nop.txt' \
    --script-expect 'run03-booted' --script-expect-tail 3 --timeout 120

vgate_assert 03 output-contains 'host-int: refuse lane=drop reason=lane_disabled'
vgate_assert 03 serial-contains 'run03-booted'
vgate_assert 03 python-archive tools/gate/spec-support/live-host-drop.pyar assert-03-python-01
