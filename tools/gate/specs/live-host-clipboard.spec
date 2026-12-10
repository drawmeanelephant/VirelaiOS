# live-host-clipboard.spec -- bidirectional host/guest clipboard lane over
# signed VHI1 share files.
# Ordering is load-bearing: marker-timed host pasteboard input is applied
# by the seat before a monitor `clip` write crosses outbound, so both
# host-marked and local badge transitions are observed rather than raced.
# Outbound data is mirrored only to the runner-named pasteboard, never
# .general. Planted MAC/epoch records are negative controls and must be
# refused. No marker or expect may carry clipboard payload bytes because the
# runner echoes marker flags verbatim and would self-trip the never-logged check.
# Setup checks GOTABWM.ELF.

vgate_name live-host-clipboard "M108b #2325: bidirectional clipboard lane over signed VHI1 share files (ADR 0051)"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script-seat.txt <<'EOF'
exec GOTABWM.ELF
EOF

vgate_file script-clip.txt <<'EOF'
clip
clip gate-guest-copy-77
EOF

# The post-emit read: proves the buffer holds the guest text when the CLIP_OUT is in flight (the
# runner's echo guard must NOT bounce it back).
vgate_file script-read.txt <<'EOF'
clip
EOF

vgate_setup_python_archive tools/gate/spec-support/live-host-clipboard.pyar setup-01

# 01: both directions + refusal proofs, one boot
vgate_run 01 -- \
    --screen '$RUN_DIR/screen' \
    --script '$RUN_DIR/script-seat.txt' \
    --script2 '$RUN_DIR/script-clip.txt' --script2-after 'gotabwm: hostint clip-in seq=1' \
    --script3 '$RUN_DIR/script-read.txt' --script3-after 'gotabwm: hostint clip-out seq=1' \
    --host-clipboard --host-pasteboard 'virelai-gate-clip' \
    --host-clip-in 'gate-host-copy-88' --host-clip-in-after 'gotabwm: hostint armed' \
    --script-expect 'clip: gate-guest-copy-77' --script-expect-tail 6 --timeout 240

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 01 serial-contains 'gotabwm: registered'

vgate_assert 01 output-contains 'host-int: armed lanes=clip epoch='
vgate_assert 01 serial-contains 'gotabwm: hostint armed epoch='
vgate_assert 01 serial-contains 'lanes=clip'

vgate_assert 01 serial-contains 'gotabwm: hostint refuse lane=clip reason=stale_epoch'
vgate_assert 01 serial-contains 'gotabwm: hostint refuse lane=clip reason=bad_mac'
vgate_assert 01 serial-absent 'stale-epoch-plant'
vgate_assert 01 serial-absent 'forged-plant'

vgate_assert 01 output-contains 'host-clip: inject len=17'
vgate_assert 01 output-contains 'host-clip: in seq=1 sha256=107ea696 len=17 truncated=0'
vgate_assert 01 serial-contains 'gotabwm: hostint clip-in seq=1 len=17 sha=107ea696 truncated=0'
vgate_assert 01 serial-contains 'gotabwm: hostint clip-ind host'
vgate_assert 01 serial-contains 'clip: gate-host-copy-88'

vgate_assert 01 serial-contains 'clip: stored 18 bytes'
vgate_assert 01 serial-contains 'gotabwm: hostint clip-out seq=1 len=18 sha=09a691a7'
vgate_assert 01 serial-contains 'gotabwm: hostint clip-ind local'
vgate_assert 01 output-contains 'host-clip: out seq=1 sha256=09a691a7 len=18'
vgate_assert 01 serial-contains 'clip: gate-guest-copy-77'
vgate_assert 01 serial-absent '[EXC] parking:'

vgate_assert 01 serial-absent 'clipkey0clipkey0'
vgate_assert 01 python-archive tools/gate/spec-support/live-host-clipboard.pyar assert-01-python-01

# 02: flags-off is byte-silent
# Same credential+seat posture on a CLEAN share (setup seeds off-share with GOTABWM.ELF + wm=none
# + the host-int row), no lane flag: the runner never creates HOSTINT/, never writes a record,
# never reads a pasteboard; the seat's once-per-tick listing sees a directory that never exists --
# one cheap ENOENT per tick, zero lane markers either end.
vgate_run 02 -- \
    --screen '$RUN_DIR/screen-02' \
    --cvc-file '$RUN_DIR/off-share' \
    --script '$RUN_DIR/script-seat.txt' \
    --script-expect 'gotabwm: mode live' --script-expect-tail 10 --timeout 180

vgate_assert 02 serial-contains 'gotabwm: registered'
vgate_assert 02 serial-contains 'gotabwm: mode live'
vgate_assert 02 serial-absent 'gotabwm: hostint'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 python-archive tools/gate/spec-support/live-host-clipboard.pyar assert-02-python-01

# 03: typed h->g + g->h image/png, GOVIEW copy -> GOEDIT paste
# The two fixture PNGs differ deliberately: an identical blob would hash-match the applied buffer
# and the seat's diff never fires.
vgate_file script-goview.txt <<'EOF'
exec -u0 GOVIEW.ELF /host/TINY.PNG
EOF

vgate_file script-goedit.txt <<'EOF'
exec -u0 GOEDIT.ELF
EOF

vgate_run 03 -- \
    --screen '$RUN_DIR/screen-03' \
    --script '$RUN_DIR/script-seat.txt' \
    --script2 '$RUN_DIR/script-goview.txt' --script2-after 'gotabwm: hostint clip-in-t seq=1' \
    --script3 '$RUN_DIR/script-goedit.txt' --script3-after 'gotabwm: hostint clip-out-t seq=1' \
    --host-clipboard --host-pasteboard 'virelai-gate-clip-t' \
    --host-clip-in-file '$RUN_DIR/tiny-a.png' --host-clip-in-mime 'image/png' \
    --host-clip-in-after 'gotabwm: hostint armed' \
    --input-string 'c' --input-string-after 'gview: ready' \
    --input-chords 'ctrl-v' --input-chords-after 'goedit: present' \
    --script-expect 'goedit: paste n=73' --script-expect-tail 6 --timeout 240

vgate_assert 03 serial-contains 'gotabwm: hostint armed epoch='

vgate_assert 03 output-contains 'host-clip: inject mime=image/png'
vgate_assert 03 output-contains 'host-clip: in seq=1 mime=image/png sha256=55f6adb9 len=83 truncated=0'
vgate_assert 03 serial-contains 'gotabwm: hostint clip-in-t seq=1 mime=image/png len=73 sha=3fd6e6be truncated=0'
vgate_assert 03 serial-contains 'gotabwm: hostint clip-ind host'

vgate_assert 03 serial-contains 'gview: copy mime=image/png n=73'
vgate_assert 03 serial-contains 'gotabwm: hostint clip-out-t seq=1 mime=image/png len=73 sha=70ca7dc8'
vgate_assert 03 serial-contains 'gotabwm: hostint clip-ind local'
vgate_assert 03 output-contains 'host-clip: out seq=1 mime=image/png'

vgate_assert 03 serial-contains 'goedit: paste n=73'
vgate_assert 03 serial-absent '[EXC] parking:'

# 04: GOFILES copy -> uri-list -> GOEDIT pastes the path
vgate_file script-gofiles.txt <<'EOF'
exec -u0 GOFILES.ELF /host/CLIPDIR
EOF

vgate_run 04 -- \
    --screen '$RUN_DIR/screen-04' \
    --script '$RUN_DIR/script-seat.txt' \
    --script2 '$RUN_DIR/script-gofiles.txt' --script2-after 'gotabwm: hostint armed' \
    --script3 '$RUN_DIR/script-goedit.txt' --script3-after 'gotabwm: hostint clip-out-t seq=1' \
    --host-clipboard --host-pasteboard 'virelai-gate-clip-t4' \
    --input-string 'c' --input-string-after 'gofiles: ready' \
    --input-chords 'ctrl-v' --input-chords-after 'goedit: present' \
    --script-expect 'goedit: paste n=30' --script-expect-tail 6 --timeout 240

vgate_assert 04 serial-contains 'gotabwm: hostint armed epoch='
vgate_assert 04 serial-contains 'gofiles: clip copy KNOWN.TXT'
vgate_assert 04 serial-contains 'gofiles: clip-sys n=30'
vgate_assert 04 serial-contains 'gotabwm: hostint clip-out-t seq=1 mime=text/uri-list len=30 sha=c5313fce'
vgate_assert 04 output-contains 'host-clip: out seq=1 mime=text/uri-list'
vgate_assert 04 serial-contains 'goedit: paste n=30'
vgate_assert 04 serial-absent '[EXC] parking:'
