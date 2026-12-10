# live-host-drop.spec -- M108c (#2326, ADR 0051 D4) class-B: the host->guest
# file-drop lane over the share.
#
# Run 01 is the full journey: the runner arms the lane (ARMED names the
# drop bit), a marker-timed --host-drop-file gesture feeds SIX host paths
# through the REAL drop handler the NSView calls -- a QOI, a name needing
# sanitizing, a collision pair, an over-cap file and a directory -- so the
# run proves INBOX landing (temp+rename, collision suffix), the four
# refusal names that are not landings, the seat's signed-notice consume
# (toast `host drop: <name>` on the kind-12 strip), and the M81b dispatch
# unchanged (GOSH `open` routes the landed file to GOVIEW). Two planted
# records prove the MAC/epoch refusals live on the DROP tag. A
# marker-timed --host-write then rewrites INBOX/DUP-2.QOI between its
# notice and the click: the #3388 attested-size binding refuses the
# open-drop `changed` instead of dispatching substituted bytes as a host
# drop; the untouched seq=3 toast still dispatches on the next press.
#
# Run 02 is the flags-off posture: same credentialed share shape, no
# --host-drop -- no INBOX/, no HOSTINT/, no lane marker either end.
#
# Run 03 is the headless refusal: --host-drop with no display path refuses
# lane_disabled at arm (the drop target is the display view) -- named, not
# silent, and no directories are created.
#
# The credential rides the share's SECRETS.TXT, bound to GOTABWM.ELF (the
# ADR 0024 D8 app binding: uid_system-owned in OWNERS.TXT, 644). The seat
# is exec'd explicitly (wm=none) so the choreography times off its
# markers, and --screen arms the virtio-gpu the seat's WmctlRegister
# requires -- AND is the display path the drop lane requires at arm.
#
# HOST PREREQ:
#   bash tools/go/build-gotabwm.sh  ->  .build/go/GOTABWM.ELF
#   bash tools/go/build-gosh.sh     ->  .build/go/GOSH.ELF
#   bash tools/go/build-goview.sh   ->  .build/go/GOVIEW.ELF

vgate_name live-host-drop "M108c #2326: host file drop -> /host/INBOX + seat toast + mime dispatch (ADR 0051 D4)"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script-seat.txt <<'EOF'
exec GOTABWM.ELF
EOF

# The dispatch proof: after the seat consumes DROP seq=1, GOSH's own
# `open` runs the M81b decision -- sniff head -> registry -> GOVIEW.ELF.
vgate_file script-open.txt <<'EOF'
exec GOSH.ELF -c "open /host/INBOX/PHOTO.QOI"
EOF

vgate_file script-nop.txt <<'EOF'
echo run03-booted
EOF

vgate_setup_python_archive tools/gate/spec-support/live-host-drop.pyar setup-01

# ---- 01: the full drop journey, one boot -------------------------------------
# --screen arms the virtio-gpu AND is the display path the drop lane needs
# at arm. The chain is marker-ordered: the gesture injects on the seat's
# armed marker (6 paths -> 4 DROP records + 2 refusals), the seat consumes
# one record per tick, and the open burst rides the seq=1 consume -- the
# file is in INBOX the moment the runner's `host-drop: file` printed, so
# the open is never racing delivery. The 10 s tail covers the remaining
# seat consumes. M127b (V2-D4) + #3388: after seq=3's consume, a
# macOS-side --host-write substitutes INBOX/DUP-2.QOI (same name, new
# bytes+size) before seq=4's toast arrives. The pointer train then rides
# the notify CENTER -- rows persist past toast expiry, so the whole
# sequence is expiry-immune: the clock chrome opens it, a press on the
# newest row (index 3, DUP-2.QOI) runs the substituted binding and earns
# the changed refusal, and the next press on index 2 (the untouched
# DUP.QOI) dispatches through the opens= table -- image magic names
# GOVIEW, argv the path.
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
# The planted refusals on the DROP tag: foreign-epoch signed record and
# the forgery -- named, deleted, never toasted.
vgate_assert 01 serial-contains 'gotabwm: hostint refuse lane=drop reason=stale_epoch'
vgate_assert 01 serial-contains 'gotabwm: hostint refuse lane=drop reason=bad_mac'
vgate_assert 01 serial-absent 'host drop: STALE.QOI'
vgate_assert 01 serial-absent 'host drop: FORGED.QOI'
# The gesture: six paths through the real handler -> four landings in
# seq order, two named refusals, no record for either refusal.
vgate_assert 01 output-contains 'host-drop: inject files=6'
vgate_assert 01 output-contains 'host-drop: file seq=1 name=PHOTO.QOI'
vgate_assert 01 output-contains 'host-drop: file seq=2 name=odd_name_.qoi'
vgate_assert 01 output-contains 'host-drop: file seq=3 name=DUP.QOI'
vgate_assert 01 output-contains 'host-drop: file seq=4 name=DUP-2.QOI'
vgate_assert 01 output-contains 'host-int: refuse lane=drop reason=payload_too_large'
vgate_assert 01 output-contains 'host-int: refuse lane=drop reason=unsupported_kind'
# The seat side: verified notices became the drop receipt and the
# kind-12 toast (sender id 0 -- the open-drop action, not a focus).
vgate_assert 01 serial-contains 'gotabwm: hostint drop seq=1 name=PHOTO.QOI'
vgate_assert 01 serial-contains 'gotabwm: hostint drop seq=4 name=DUP-2.QOI'
vgate_assert 01 serial-contains 'gotabwm: notify id=0 host drop: PHOTO.QOI'
# MIME dispatch unchanged: the landed file routes to the image handler.
vgate_assert 01 serial-contains 'gosh: open launched scheme=file target=/host/INBOX/PHOTO.QOI handler=GOVIEW.ELF'
vgate_assert 01 serial-contains 'gview: open id='
# M127b (V2-D4) + #3388: the INBOX/DUP-2.QOI substitution landed before
# the click, so its center row's press earned the changed refusal -- no
# drop-open for it -- and the untouched DUP.QOI row dispatched through
# the opens= table (image magic named GOVIEW, argv the path).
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

# ---- 02: flags-off is byte-silent ---------------------------------------------
# Same credential+seat posture on a CLEAN share (off-share), no --host-drop:
# the runner never creates INBOX//HOSTINT/, writes no record, registers no
# drag type; the seat's once-per-tick listing sees a directory that never
# exists -- zero lane markers either end.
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

# ---- 03: headless --host-drop refuses lane_disabled ---------------------------
# The drop target is the display view; a boot with no --screen/--display
# has none. The refusal is named at arm -- lane dead, boot continues, and
# no HOSTINT//INBOX/ is ever created (off-share2 stays clean).
vgate_run 03 -- \
    --cvc-file '$RUN_DIR/off-share2' \
    --host-drop \
    --script '$RUN_DIR/script-nop.txt' \
    --script-expect 'run03-booted' --script-expect-tail 3 --timeout 120

vgate_assert 03 output-contains 'host-int: refuse lane=drop reason=lane_disabled'
vgate_assert 03 serial-contains 'run03-booted'
vgate_assert 03 python-archive tools/gate/spec-support/live-host-drop.pyar assert-03-python-01
