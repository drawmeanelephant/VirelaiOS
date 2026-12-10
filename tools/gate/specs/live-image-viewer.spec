# live-image-viewer.spec — GOVIEW format acceptance, with each multi-format journey replayed K=3.
# WND is raised first so composition is paced while the shell is busy; shim-idle composites can
# otherwise capture the bare desktop.
# Each loaded viewer gets an `fg` dwell, a snap marker, then a padding dwell. The padding is a
# race fix: firing on dwell end once queued the snap as the next window opened, producing an
# unfaded occluding frame.
# Scripted input channels are allocated deliberately: chords step frames, input-string performs
# save-as, and input-key supplies JPROG's q. Do not reassign one without reworking the anchors.
# The save-as string is anchored after snap-png inside the dwell; anchoring it to the same marker
# let the picker straddle the snapshot and caused empty/black-client failures.
# JPROG is the SOF0->SOF2 negative and drives the named unsupported-JPEG refusal plus exit 43.
# Later runs cover MOV, Adam7 in its own boot because run 01 fills the window cap, sowt audio,
# argv-started playback because all input channels are spent, and folder browsing/malformed exclusion.
# Exit evidence differs by run shape (foreground `user-exec` versus background `procs` row);
# acceptance facts remain guest-produced serial assertions.
vgate_name live-image-viewer "M136d (#2770): one boot decodes PNG+JPEG+GIF+SVG+QOI in GOVIEW in sequence — size markers, scanout pixel probes, JPROG named refusal — K=3; run 03 (M202a #3350) pixel-compares an Adam7 interlaced PNG"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 3 BOOTS

vgate_setup_python_archive tools/gate/spec-support/live-image-viewer.pyar setup-01

# The kind-4 request fires on the marker and streams the scanout inside that second dwell, so
# the leg's window is still topmost and fully painted — the marker-settle idiom from go-calc run
# 05, and the fix for the observed race where a snap taken at the dwell's END caught the NEXT
# window's unfaded frame occluding the leg's own (the PNG snap showed a fresh `dui3` title over
# a black client).
vgate_file script-wm.txt <<'EOF'
wnd start
EOF

vgate_file script.txt <<'EOF'
exec GOVIEW.ELF /host/TEST.PNG &
fg 1
echo snap-png
fg 1
echo snap-png-shot
fg 1
exec GOVIEW.ELF /host/TEST.JPG &
fg 2
echo snap-jpg
fg 2
exec GOVIEW.ELF /host/TEST.GIF &
fg 3
echo snap-gif
fg 3
exec GOVIEW.ELF /host/TEST.SVG &
fg 4
echo snap-svg
fg 4
exec GOVIEW.ELF /host/TEST.QOI
fg 1
echo snap-qoi
fg 1
exec GOVIEW.ELF /host/OUT.QOI
fg 1
fg 1
exec GOVIEW.ELF -play /host/PLAY.GIF &
fg 5
fg 5
exec GOVIEW.ELF /host/JPROG.JPG
EOF

# --- run 02's script: step, play and refuse a MOV ---
vgate_file script-mov.txt <<'EOF'
exec GOVIEW.ELF /host/CLIP.MOV &
fg 1
exec GOVIEW.ELF -play /host/CLIP.MOV &
fg 2
fg 2
exec GOVIEW.ELF /host/AVC1.MOV
EOF

# --- The five-format journey, one boot ---
vgate_run 01 -- \
    --display --screen '$RUN_DIR/gpu-screen' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap' \
    --snapshot-after 'snap-png' \
    --snapshot-after 'snap-jpg' \
    --snapshot-after 'snap-gif' \
    --snapshot-after 'snap-svg' \
    --snapshot-after 'snap-qoi' \
    --script '$RUN_DIR/script-wm.txt' --script-after "virelai> " \
    --script2 '$RUN_DIR/script.txt' --script2-after "wnd: registered" \
    --input-string $'sOUT.QOI\n' --input-string-after "snap-png-shot" \
    --input-chords ".,." --input-chords-after "gview: loaded TEST.GIF" \
    --input-key 12 --input-key-after "gview: unsupported JPEG" \
    --script-expect "user-exec exited status=43" --timeout 240

vgate_assert 01 serial-contains "VirelaiOS kernel has seized control."
vgate_assert 01 serial-contains "wnd: registered"
vgate_assert 01 serial-contains "gview: not-tab-aware (shim or WND desktop)"
vgate_assert 01 serial-count "exec: loaded GOVIEW.ELF" 8

vgate_assert 01 serial-contains "gview: loaded TEST.PNG 160x120 PNG bytes=420"
vgate_assert 01 serial-contains "gview: loaded TEST.JPG 160x120 JPEG bytes=1987"
vgate_assert 01 serial-contains "gview: loaded TEST.GIF 160x120 GIF bytes=23271 frames=3"
vgate_assert 01 serial-contains "gview: loaded TEST.SVG 64x64 ??? bytes=287"
vgate_assert 01 serial-contains "gview: loaded TEST.QOI 160x120 QOI bytes=340"
vgate_assert 01 serial-contains "gview: loaded PLAY.GIF 160x120 GIF bytes=24121 frames=10"

vgate_assert 01 serial-contains "snap-png"
vgate_assert 01 serial-contains "snap-png-shot"
vgate_assert 01 serial-contains "snap-jpg"
vgate_assert 01 serial-contains "snap-gif"
vgate_assert 01 serial-contains "snap-svg"
vgate_assert 01 serial-contains "snap-qoi"

vgate_assert 01 serial-contains "gview: frame 1/3 delay=100 sum="
vgate_assert 01 serial-contains "gview: frame 2/3 delay=100 sum="
vgate_assert 01 serial-contains "gview: frame 3/3 delay=100 sum="

vgate_assert 01 serial-contains "gview: pick save"
vgate_assert 01 serial-contains "gview: pick save /host/OUT.QOI"
vgate_assert 01 serial-contains "gview: saved /host/OUT.QOI fmt=qoi"
vgate_assert 01 serial-contains "gview: loaded OUT.QOI 160x120 QOI"

vgate_assert 01 serial-contains "gview: play frames=10 elapsed_ms="

vgate_assert 01 serial-contains "gview: unsupported JPEG"
vgate_assert 01 serial-contains "gview: quit"
vgate_assert 01 serial-contains "user-exec exited status=43"
vgate_assert 01 serial-absent "[EXC] parking:"
vgate_assert 01 python-archive tools/gate/spec-support/live-image-viewer.pyar assert-01-python-01

# --- the save-as receipt, checked against the bytes on the share ---
vgate_assert 01 python-archive tools/gate/spec-support/live-image-viewer.pyar assert-01-python-02

# --- the probes' anchor ---
# The leg's window is focused-and-topmost at snap time (opaque client), but the probes still
# read hues rather than absolute colors — a rest-alpha change must not break the gate.
# Inside the window the layout is the app's own contract: the canvas covers the whole rect, the
# kernel paints its 16px title band and 2px border over it, and the image centers in the
# viewport (title band 16 + status 12) at 100% — the checks below verify the fixture's structure
# at those computed pixels.

# --- pixel probe 1: PNG — warm left half, gray right half ---
vgate_assert 01 snapshot-archive 'snap-0.raw' tools/gate/spec-support/live-image-viewer.pyar assert-01-snapshot-01

# --- pixel probe 2: JPEG — red left half, green/blue right half ---
vgate_assert 01 snapshot-archive 'snap-1.raw' tools/gate/spec-support/live-image-viewer.pyar assert-01-snapshot-02

# --- pixel probe 3: GIF — a dense many-hue palette pattern ---
vgate_assert 01 snapshot-archive 'snap-2.raw' tools/gate/spec-support/live-image-viewer.pyar assert-01-snapshot-03

# --- pixel probe 4: SVG — rect.svg's four fills, inside the 64x64 ---
vgate_assert 01 snapshot-archive 'snap-3.raw' tools/gate/spec-support/live-image-viewer.pyar assert-01-snapshot-04

# --- pixel probe 5: QOI — warm top half, steel bottom half ---
vgate_assert 01 snapshot-archive 'snap-4.raw' tools/gate/spec-support/live-image-viewer.pyar assert-01-snapshot-05

# --- run 02: step, play and refuse a MOV ---
vgate_run 02 -- \
    --display --screen '$RUN_DIR/gpu-screen-mov' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-wm.txt' --script-after "virelai> " \
    --script2 '$RUN_DIR/script-mov.txt' --script2-after "wnd: registered" \
    --input-chords ".,." --input-chords-after "gview: loaded CLIP.MOV" \
    --input-key 12 --input-key-after "gview: unsupported MOV codec=avc1" \
    --script-expect "user-exec exited status=43" --timeout 240

vgate_assert 02 serial-contains "VirelaiOS kernel has seized control."
vgate_assert 02 serial-contains "wnd: registered"
vgate_assert 02 serial-contains "gview: not-tab-aware (shim or WND desktop)"
vgate_assert 02 serial-count "exec: loaded GOVIEW.ELF" 3
vgate_assert 02 serial-contains "gview: loaded CLIP.MOV 160x120 MOV bytes=51377 frames=10"

vgate_assert 02 serial-contains "audio=skipped"

vgate_assert 02 serial-contains "gview: frame 1/10 delay=100 sum=841b31cc2db2c534"
vgate_assert 02 serial-contains "gview: frame 2/10 delay=100 sum=f535f76c11a59fbc"
vgate_assert 02 serial-contains "gview: frame 3/10 delay=100 sum=ef521a8d3b1da9d4"

vgate_assert 02 serial-contains "gview: video frames=10 elapsed_ms="
vgate_assert 02 serial-contains "decode_us_max="
vgate_assert 02 serial-contains "gview: unsupported MOV codec=avc1"
vgate_assert 02 serial-contains "gview: quit"
vgate_assert 02 serial-contains "user-exec exited status=43"
vgate_assert 02 serial-absent "[EXC] parking:"
vgate_assert 02 python-archive tools/gate/spec-support/live-image-viewer.pyar assert-02-python-01

# --- run 03: an Adam7 interlaced PNG through DecodeImage ---
# Run 01's boot is full (the 8-window cap), so the leg is its own boot on the same shape: one
# exec, a marker-settle snap, the viewer's own `q` via --input-key anchored to the ipng-done
# echo (the snap streams inside the two dwells first), exit 43.
vgate_file script-ipng.txt <<'EOF'
exec GOVIEW.ELF /host/IPNG.PNG &
fg 1
echo snap-ipng
fg 1
fg 1
echo ipng-done
EOF

vgate_run 03 -- \
    --display --screen '$RUN_DIR/gpu-screen-ipng' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-ipng' \
    --snapshot-after 'snap-ipng' \
    --script '$RUN_DIR/script-wm.txt' --script-after "virelai> " \
    --script2 '$RUN_DIR/script-ipng.txt' --script2-after "wnd: registered" \
    --input-key 12 --input-key-after "ipng-done" \
    --script-expect "procs GOVIEW.ELF exited status=43" --timeout 240

vgate_assert 03 serial-contains "VirelaiOS kernel has seized control."
vgate_assert 03 serial-contains "wnd: registered"
vgate_assert 03 serial-contains "gview: not-tab-aware (shim or WND desktop)"
vgate_assert 03 serial-count "exec: loaded GOVIEW.ELF" 1
vgate_assert 03 serial-contains "gview: loaded IPNG.PNG 160x120 PNG bytes=1569"
vgate_assert 03 serial-contains "snap-ipng"
vgate_assert 03 serial-contains "gview: quit"
vgate_assert 03 serial-contains "procs GOVIEW.ELF exited status=43"
vgate_assert 03 serial-absent "gview: unsupported"
vgate_assert 03 serial-absent "gview: image-"
vgate_assert 03 serial-absent "[EXC] parking:"

vgate_assert 03 snapshot-archive 'snap-ipng-0.raw' tools/gate/spec-support/live-image-viewer.pyar assert-03-snapshot-01

# `q` on the aud-done marker quits the topmost (AUD) viewer for exit 43; because both viewers
# are background jobs the kernel's `procs GOVIEW.ELF exited status=43` row is the exit evidence
# here, not the foreground user-exec row runs 01/02 own.
vgate_file script-aud.txt <<'EOF'
exec GOVIEW.ELF /host/MP4A.MOV &
exec GOVIEW.ELF -play /host/AUD.MOV &
fg 2
fg 2
fg 2
echo aud-done
EOF

vgate_run 04 -- \
    --display --screen '$RUN_DIR/gpu-screen-aud' \
    --sound \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-wm.txt' --script-after "virelai> " \
    --script2 '$RUN_DIR/script-aud.txt' --script2-after "wnd: registered" \
    --input-key 12 --input-key-after "aud-done" \
    --script-expect "procs GOVIEW.ELF exited status=43" --timeout 240

vgate_assert 04 output-contains 'SOUND: virtio-snd attached'
vgate_assert 04 serial-contains "VirelaiOS kernel has seized control."
vgate_assert 04 serial-contains "wnd: registered"
vgate_assert 04 serial-count "exec: loaded GOVIEW.ELF" 2
vgate_assert 04 serial-contains "gview: loaded MP4A.MOV 160x120 MOV bytes=95861 frames=10 audio=skipped codec=mp4a"
vgate_assert 04 serial-contains "gview: loaded AUD.MOV 160x120 MOV bytes=95861 frames=10 audio=sowt ch=1 rate=22050"
vgate_assert 04 serial-contains "gview: audio sowt ch=1 rate=22050 out=f32 rate=48000 ch=2"
vgate_assert 04 serial-contains "gview: audio streaming gen="
vgate_assert 04 serial-contains "gview: video frames=10 elapsed_ms="
vgate_assert 04 serial-contains "audio_frames="
vgate_assert 04 serial-contains "drift_ms="
vgate_assert 04 serial-contains "gview: quit"
vgate_assert 04 serial-contains "procs GOVIEW.ELF exited status=43"
vgate_assert 04 serial-absent "gview: audio refused"
vgate_assert 04 serial-absent "gview: audio stream err"
vgate_assert 04 serial-absent "[EXC] parking:"
vgate_assert 04 python-archive tools/gate/spec-support/live-image-viewer.pyar assert-04-python-01

# --- run 05: folder-aware browsing, fit and reveal ---
# The chord burst is one input channel because every leg's events are ordered input to the same
# viewer: n walks 02 -> 03, the next n meets malformed 04BAD.PNG (named and excluded) before
# wrapping to 01, p wraps back to 03, f derives fit from the current viewport, and r execs
# GOFILES on the containing folder.
vgate_run 05 -- \
    --display --screen '$RUN_DIR/gpu-screen-browse' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-wm.txt' --script-after "virelai> " \
    --script2 '$RUN_DIR/script-browse.txt' --script2-after "wnd: registered" \
    --input-chords 'n,n,p,f,r' --input-chords-after "gview: ready" \
    --script-expect "browse-done" --timeout 240

vgate_file script-browse.txt <<'EOF'
exec GOVIEW.ELF /host/BRWS/02.QOI &
fg 1
fg 1
fg 1
echo browse-done
EOF

vgate_assert 05 serial-contains "VirelaiOS kernel has seized control."
vgate_assert 05 serial-contains "wnd: registered"
vgate_assert 05 serial-count "exec: loaded GOVIEW.ELF" 1
vgate_assert 05 serial-contains "verdict=measured name=GOFILES.ELF"
vgate_assert 05 serial-contains "gofiles: nav declare /host/BRWS"
vgate_assert 05 serial-contains "gofiles: ready"
vgate_assert 05 serial-contains "gview: siblings n=4 current=2/4 excluded=NOTES.TXT(non-image)"
vgate_assert 05 serial-contains "gview: loaded 02.QOI 160x120 QOI bytes=340"
vgate_assert 05 serial-contains "gview: loaded 03.JPG 160x120 JPEG bytes=1987"
vgate_assert 05 serial-contains "gview: sibling next 03.JPG 3/4"
vgate_assert 05 serial-contains "gview: sibling skip 04BAD.PNG malformed"
vgate_assert 05 serial-contains "gview: loaded 01.PNG 160x120 PNG bytes=420"
vgate_assert 05 serial-contains "gview: sibling next 01.PNG 1/3 wrap"
vgate_assert 05 serial-contains "gview: sibling previous 03.JPG 3/3 wrap"
vgate_assert 05 serial-contains "gview: fit 314x236"
vgate_assert 05 serial-contains "gview: reveal 03.JPG in /host/BRWS pid="
vgate_assert 05 serial-absent "gview: decode err"
vgate_assert 05 serial-absent "[EXC] parking:"
vgate_assert 05 python-archive tools/gate/spec-support/live-image-viewer.pyar assert-05-python-01
