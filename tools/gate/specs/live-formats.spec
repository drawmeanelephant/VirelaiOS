# live-formats.spec — one K=3 boot joining the formats arc: interlaced PNG in GOVIEW,
# MOV sowt audio through the mixer, PDF print-lane degrade, and image copy/paste across apps.
# Focus order is the choreography: each keyed app must be the newest/focused declare when input lands.
# lane_clip is deliberately not armed, so host clipboard sync cannot clobber the pinned payload mid-leg.
# Pixel-level interlace proof stays in live-image-viewer; here `gview: loaded IPNG.PNG` is the
# interlace-path claim. Every stage is gated on the app's own receipt, not timing alone.

vgate_name live-formats "M202e (#3453): the formats acceptance journey -- Adam7 open + MOV audio + VHI1 print + cross-app typed clipboard, one boot, K=3"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 3 BOOTS

vgate_setup_python_archive tools/gate/spec-support/live-formats.pyar setup-01

# the journey's three console bursts
# GOREADER must ride script2 alone because `p` races any sibling window opening. script3 execs
# AUD, GOFILES, IPNG in declare order so IPNG has focus for `c` and alt-shift-tab reaches
# GOFILES.
vgate_file script-seat.txt <<'EOF'
vf rm SESSION.TABS
vf rm SESSION.PANES
exec GOTABWM.ELF
EOF

vgate_file script-apps.txt <<'EOF'
exec GOREADER.ELF /host/JNEY/PRINTSRC.PDF
EOF

vgate_file script-fm.txt <<'EOF'
exec GOVIEW.ELF -play /host/JNEY/AUD.MOV
exec -u0 GOFILES.ELF /host/JNEY/INBOX
exec -u0 GOVIEW.ELF /host/JNEY/IPNG.PNG
EOF

# journey: the one boot, replayed vgate_repeat times
vgate_run journey -- \
    --screen '$RUN_DIR/screen' --sound --via-virtio \
    --host-print --host-print-dir '$RUN_DIR/printdest' \
    --script '$RUN_DIR/script-seat.txt' \
    --script2 '$RUN_DIR/script-apps.txt' --script2-after 'gotabwm: hostint armed' \
    --input-chords 'p' --input-chords-after 'goreader: ready' \
    --script3 '$RUN_DIR/script-fm.txt' --script3-after 'gotabwm: hostint print seq=1' \
    --input-key 8 --input-key-after 'gview: loaded IPNG.PNG' \
    --input-chords2 'alt-shift-tab,p' --input-chords2-after 'gview: copy mime=image/png' \
    --script-expect 'gofiles: pasted PASTE' --script-expect-tail 40 --timeout 300

vgate_assert journey output-contains 'SOUND: virtio-snd attached'
vgate_assert journey output-contains 'host-int: armed lanes=print epoch='
vgate_assert journey serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert journey serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert journey serial-contains 'gotabwm: registered'
vgate_assert journey serial-contains 'gotabwm: hostint armed epoch='
vgate_assert journey serial-contains 'lanes=print'
# The mixer's single-tenant posture: with the chime off the seat never takes a stream seat, so
# gen=1 is GOVIEW's.
vgate_assert journey serial-contains 'gotabwm: notify-sound off'
vgate_assert journey serial-contains 'gview: audio streaming gen=1'
# The print leg : the verb, the seat's signed record, the bare runner's honest `saved` degrade
# (a bundled panel is never claimed here).
vgate_assert journey serial-contains 'exec: loaded GOREADER.ELF'
vgate_assert journey serial-contains 'goreader: ready'
vgate_assert journey serial-contains 'goreader: print PRINTSRC.PDF bytes=1184'
vgate_assert journey serial-contains 'gotabwm: hostint print seq=1 name=PRINTSRC.PDF'
vgate_assert journey output-contains 'host-print: saved seq=1'
vgate_assert journey serial-contains 'gview: loaded AUD.MOV 160x120 MOV bytes=95861 frames=10 audio=sowt ch=1 rate=22050'
vgate_assert journey serial-contains 'gview: audio sowt ch=1 rate=22050 out=f32 rate=48000 ch=2'
vgate_assert journey serial-contains 'gview: audio streaming gen='
vgate_assert journey serial-contains 'audio_frames='
vgate_assert journey serial-contains 'drift_ms='
vgate_assert journey serial-contains 'gview: tab-aware (full-viewport)'
vgate_assert journey serial-contains 'gview: loaded IPNG.PNG 7x5 PNG bytes=153'
vgate_assert journey serial-contains 'gview: copy mime=image/png n=153'
vgate_assert journey serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert journey serial-contains 'gofiles: nav declare /host/JNEY/INBOX'
vgate_assert journey serial-contains 'gotabwm: alt-tab id='
vgate_assert journey serial-contains 'gofiles: clip-sys adopt image/png'
vgate_assert journey serial-contains 'gofiles: pasted PASTE'
vgate_assert journey serial-absent '[EXC] parking:'
vgate_assert journey serial-absent 'gview: unsupported'
vgate_assert journey serial-absent 'gview: image-'
vgate_assert journey serial-absent 'gview: copy refused'
vgate_assert journey serial-absent 'gview: audio refused'
vgate_assert journey serial-absent 'gview: audio stream err'
vgate_assert journey serial-absent 'gofiles: paste refused'
vgate_assert journey serial-absent 'goreader: print refused'
# The landed files: the clipboard payload byte-identical on the share (the file IS the clipboard
# body, never a re-encode) and the printed PDF byte-identical host-side (the bytes that crossed
# the glass ARE the fixture -- live-hostint run 08's check).
vgate_assert journey share-equals 'JNEY/INBOX/PASTE.PNG' 'ipng-ref.png'
vgate_assert journey python-archive tools/gate/spec-support/live-formats.pyar assert-journey-python-01
