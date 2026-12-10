# live-formats.spec -- M202e (#3453): the formats acceptance journey, K=3.
#
# One boot where the whole arc holds at once: an Adam7 interlaced PNG
# opens in GOVIEW (the corpus's 153-byte vector doubles as the clipboard
# payload -- the only interlaced fixture under the kernel buffer's 512
# bound), a MOV plays its sowt track through the mixer (the receipt's
# audio_frames rate is the play evidence -- the strict drift bound stays
# run 04 of live-image-viewer under WND), GOREADER's `p` stages a PDF
# onto the VHI1 print lane and the bare runner's consent-free degrade
# lands it byte-equal,
# and the decoded image crosses two apps through the typed seam (GOVIEW
# `c` -> GOFILES `p` -> PASTE.PNG byte-identical on the share).
#
# The focus choreography is the design: new declares take focus under
# the seat, so each keyed app is provably the focused window when its
# input lands. GOREADER rides script2's tail -- its `p` cannot land on
# anyone else; the IPNG viewer is script3's last declare for `c`; the
# GOFILES paste is the single hop one alt-shift-tab takes from the
# newest tab (the strip is declare order: ..., GOFILES, IPNG-viewer).
# lane_clip is never armed, so the seat's host clipboard sync cannot
# clobber the pinned payload mid-leg (the flake M202d's wm=none shape
# kept off this boot too). The pixel-level interlace proof stays in
# live-image-viewer run 03; here `gview: loaded IPNG.PNG` IS the
# interlace-path-landed claim (pre-M202a it was the named refusal).
#
# HOST PREREQUISITES (fail the gate honestly when missing):
#   bash tools/go/build-gotabwm.sh  ->  .build/go/GOTABWM.ELF
#   bash tools/go/build-goview.sh   ->  .build/go/GOVIEW.ELF
#   bash tools/go/build-files.sh    ->  .build/go/GOFILES.ELF
#   bash tools/go/build-goreader.sh ->  .build/go/GOREADER.ELF
#
# exec-order: assert-proven -- every stage is gated on that app's own
# receipt (armed -> ready -> print seq=1 -> loaded -> copy -> pasted);
# a program that never ran cannot reach its anchor.

vgate_name live-formats "M202e (#3453): the formats acceptance journey -- Adam7 open + MOV audio + VHI1 print + cross-app typed clipboard, one boot, K=3"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 3 BOOTS

vgate_setup_python_archive tools/gate/spec-support/live-formats.pyar setup-01

# --- the journey's three console bursts ------------------------------------
# GOREADER rides script2 ALONE: focus goes to the newest declare and its
# `p` must not race a sibling window opening (observed iter-01 of the
# first shape: AUD.MOV still loading when `p` fired, the keystroke went
# to its viewer and the print never happened). script3 then execs AUD,
# GOFILES, IPNG in that order -- the strip is declare order, so the
# IPNG viewer holds focus for `c` and a single alt-shift-tab from it
# lands on GOFILES.
# The share persists across vgate_repeat iterations (the harness clears
# only WINDOWS.SAV): the seat's M62e session files must go before the
# exec or iteration 2+ restores last boot's strip -- extra declares,
# extra execs, a different strip order. `vf rm` on the absent iter-01
# files just prints a not-found receipt; the delete is what matters.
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

# --- journey: the one boot, replayed vgate_repeat times --------------------
# --screen arms the virtio-gpu the seat's WmctlRegister requires (the
# live-hostint shape); --sound the mixer AUD plays through; --host-print
# arms lane_print (PRINT/ appears at arm) and names the degrade's landing
# dir. The alt-shift-tab hop is sized by the strip's declare order: with
# tabs AUD, GOREADER, GOFILES, IPNG the one backwards step from the
# focused IPNG viewer is GOFILES -- the `p` three seconds later is the
# paste. exec-order chain: armed -> apps -> ready -> print seq=1 ->
# loaded -> copy -> pasted; nothing unanchored.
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
# The mixer's single-tenant posture: with the chime off the seat never
# takes a stream seat, so gen=1 is GOVIEW's.
vgate_assert journey serial-contains 'gotabwm: notify-sound off'
vgate_assert journey serial-contains 'gview: audio streaming gen=1'
# The print leg (M202c): the verb, the seat's signed record, the bare
# runner's honest `saved` degrade (a bundled panel is never claimed here).
vgate_assert journey serial-contains 'exec: loaded GOREADER.ELF'
vgate_assert journey serial-contains 'goreader: ready'
vgate_assert journey serial-contains 'goreader: print PRINTSRC.PDF bytes=1184'
vgate_assert journey serial-contains 'gotabwm: hostint print seq=1 name=PRINTSRC.PDF'
# The host dedups the landing name across iterations (PRINTSRC.PDF,
# PRINTSRC-2.PDF, ...) -- the seq + saved shape is what pins.
vgate_assert journey output-contains 'host-print: saved seq=1'
# The MOV audio leg (M202b): the soun track demuxed beside the video,
# decoded through virelai/pcm onto a mixer seat, receipts carrying the
# mixer's own frame count and the drift meter.
vgate_assert journey serial-contains 'gview: loaded AUD.MOV 160x120 MOV bytes=95861 frames=10 audio=sowt ch=1 rate=22050'
vgate_assert journey serial-contains 'gview: audio sowt ch=1 rate=22050 out=f32 rate=48000 ch=2'
vgate_assert journey serial-contains 'gview: audio streaming gen='
vgate_assert journey serial-contains 'audio_frames='
vgate_assert journey serial-contains 'drift_ms='
# The Adam7 leg (M202a): the interlaced load itself is the claim -- an
# image-unsupported refusal before the card. The viewer is tab-aware: a
# registered WM hosts this boot, not the shim.
vgate_assert journey serial-contains 'gview: tab-aware (full-viewport)'
vgate_assert journey serial-contains 'gview: loaded IPNG.PNG 7x5 PNG bytes=153'
# The clipboard leg (M202d): the typed write in GOVIEW, the one-hop focus
# switch, the adopt + paste-as-file in GOFILES.
vgate_assert journey serial-contains 'gview: copy mime=image/png n=153'
vgate_assert journey serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert journey serial-contains 'gofiles: nav declare /host/JNEY/INBOX'
vgate_assert journey serial-contains 'gotabwm: alt-tab id='
# PASTE.PNG dedups to PASTE1..9 across iterations (the share persists) --
# the honest name is a prefix assert, the bytes are the share-equals.
vgate_assert journey serial-contains 'gofiles: clip-sys adopt image/png'
vgate_assert journey serial-contains 'gofiles: pasted PASTE'
# The honest absences: no format refusal, no clipboard refusal, no print
# refusal, no audio refusal, no crash.
vgate_assert journey serial-absent '[EXC] parking:'
vgate_assert journey serial-absent 'gview: unsupported'
vgate_assert journey serial-absent 'gview: image-'
vgate_assert journey serial-absent 'gview: copy refused'
vgate_assert journey serial-absent 'gview: audio refused'
vgate_assert journey serial-absent 'gview: audio stream err'
vgate_assert journey serial-absent 'gofiles: paste refused'
vgate_assert journey serial-absent 'goreader: print refused'
# The landed files: the clipboard payload byte-identical on the share
# (the file IS the clipboard body, never a re-encode) and the printed PDF
# byte-identical host-side (the bytes that crossed the glass ARE the
# fixture -- live-hostint run 08's check).
vgate_assert journey share-equals 'JNEY/INBOX/PASTE.PNG' 'ipng-ref.png'
vgate_assert journey python-archive tools/gate/spec-support/live-formats.pyar assert-journey-python-01
