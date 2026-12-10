# live-image-viewer.spec -- M136d (#2770): five formats in one viewer, K=3.
# Third retarget of the M36 IMG5 gate (M71h #1567 moved it onto GOVIEW.ELF,
# M93e/M136b/M136c added the PNG/JPEG/GIF legs): vgate_repeat is spec-global,
# and this card's iteration IS one boot, so the seven per-format boots close
# into a single journey boot replayed three times.
#
# Each boot first raises WND.BIN (`wnd start`) — under a registered WM the
# composite paces on the scheduler tick, so the scanout is fresh while the
# shell is busy (the shim composite only runs in the shell's idle loop —
# snaps taken on it captured the bare desktop, observed). Then PNG, JPEG,
# GIF, SVG and QOI fixtures open in GOVIEW in sequence — the five viewers
# coexist (the window cap is 8), each new exec's window landing on top of
# the last. Every `gview: loaded` receipt is followed by an `fg` dwell
# (paint + composite settle), then an `echo snap-<fmt>` marker that fires
# that leg's kind-4 BGRX scanout snap, then a SECOND `fg` dwell that
# keeps the next exec ~5s away while the 3.5 MiB stream runs — the
# marker-settle idiom from go-calc run 05. Firing on the dwell's own END
# line raced the next `open:`: the request is queued host-side while the
# guest keeps running, and the observed snap showed the NEW window's
# `dui3` title over its still-empty client — an unfaded frame occluding
# the painted leg beneath. The padding dwell removes the race entirely.
# JPROG is the JPEG fixture with its SOF0 byte flipped to SOF2 in setup;
# its named refusal `gview: unsupported JPEG` is where the one `q` chord
# lands, ending the boot on the viewer's own exit 43. The SVG comes by
# path (GOFILES mime dispatch is M132b's row, covered by M143b); GOVIEW
# sniffs no SVG header, so it opens the 320x240 default window and its
# receipt honestly tags `???` while the decoded 64x64 still proves the
# raster. Issue #2975 made the GIF leg animated: TEST.GIF is the
# three-frame anim3_160x120.gif, and `--input-string '..'` presses the
# frame stepper twice so the serial carries `gview: frame 1/3`, `2/3`,
# `3/3` with three distinct pixel sums; the two presses now ride
# `--input-chords '.,.'` because Issue #2986's save-as leg owns the
# input-string channel: `$'sOUT.QOI\n'` is anchored to `snap-png` — AFTER
# the PNG snapshot, inside the padding dwell while the PNG viewer is still
# topmost — `s` raises GOVIEW's save picker, the typed name resolves to
# /host/OUT.QOI, Enter writes it. The anchor matters: cv-input paces even
# string chars per keystroke, and anchoring the picker to the same
# `snap-png` marker let its plate straddle snap-0 (observed 0/3, and a
# repeat black-client failure under host load). `snap-png-shot` is echoed
# after one full padding dwell, so the scanout has drained before the
# picker opens and the remaining dwell still completes the save. Then a
# SIXTH exec reopens OUT.QOI so
# `gview: loaded` proves the bytes we wrote are the bytes we show. The `q`
# for JPROG moved onto `--input-key` (keycode 12) because the chords
# channel now carries the frame steps.
#
# Issue #3155 (M180a) adds run 02 — the MOV leg, one boot replayed the
# same K=3 times: CLIP.MOV is stepped (the `.,.` chords anchored to its
# own loaded receipt), `-play`'d (two dwells over several 1 s loops of
# ten 100 ms samples, receipt `gview: video frames=10 elapsed_ms=
# decode_us_max=`), and refused by name as AVC1.MOV (`unsupported MOV
# codec=avc1` anchors the q that ends the boot on exit 43).
#
# Issue #3350 (M202a) adds run 03 — the Adam7 leg. Run 01's window cap is
# full, so IPNG.PNG (the pinned 160x120 RGB interlaced vector) gets its
# own boot: exec, marker-settle snap, `q` on the snap marker, exit 43.
# The scanout probe anchors the window like the PNG/JPEG probes and
# samples the raster against the vector's integer expressions.
#
# Issue #3385 (M202b) adds run 04 — the soun-track leg, on a `--sound`
# boot. AUD.MOV is CLIP.MOV grown a PCM sound track in setup (ten 4410 B
# sowt s16-mono samples = 22050 frames at 22050 Hz, exactly the video
# loop's one second, a 440 Hz sine). `-play` opens a mixer seat, decodes
# the track through virelai/pcm and pumps it paced by the queue's own
# EAGAIN; the loop receipt carries the mixer's completed-frame count and
# the named drift bound against the video clock. MP4A.MOV is the same
# shape with its sound entry fourcc named mp4a — the coded-codec
# refusal, pinned as `audio=skipped codec=mp4a` on its loaded receipt.
#
# Issue #3039 (M170e) adds a SEVENTH exec — the playback leg. Every
# scripted input channel is spent above (chords on the frame steps, the
# string on save-as, the key on JPROG's q), so play starts by argv:
# `GOVIEW.ELF -play /host/PLAY.GIF &` opens the ten-frame 50 ms fixture
# already playing on slot 95. Two `fg 5` dwells then cover several loops
# before JPROG's exec ends the boot; each wrap prints `gview: play
# frames=10 elapsed_ms=<t>` and the window assert (400–1500 ms) admits
# one busy-core loop under D3's no-forced-preemption rule. The stepper
# receipts stay pinned because playback advances silently — the loop
# receipt is its evidence, not a `gview: frame` line per tick.
#
# Issue #3994 adds run 05 — the folder-browsing leg. BRWS/ holds the
# stable order 01.PNG, 02.QOI, 03.JPG and malformed 04BAD.PNG beside
# non-image NOTES.TXT. Opening 02.QOI, the scripted n,n,p,f,r burst proves
# next, malformed exclusion by name, explicit wrap in both directions,
# fit-to-window geometry distinct from the zoom table, and the GOFILES
# reveal handoff.
#
# HOST PREREQUISITES (fail the gate honestly when missing):
#   bash tools/go/build-goview.sh   ->  .build/go/GOVIEW.ELF
#   bash tools/go/build-files.sh    ->  .build/go/GOFILES.ELF
#
# exec-order: assert-proven -- runs 01-02 end on `user-exec exited
# status=43`, which only the last foreground viewer's `q`-driven quit
# produces. Runs 03-04 launch their viewers as background jobs, so their
# exit evidence is the kernel's `procs GOVIEW.ELF exited status=43` row;
# run 05 ends on its guest shell marker after bounded `fg` dwells. Every
# acceptance fact is a serial assertion on output only the guest produces.

vgate_name live-image-viewer "M136d (#2770): one boot decodes PNG+JPEG+GIF+SVG+QOI in GOVIEW in sequence — size markers, scanout pixel probes, JPROG named refusal — K=3; run 03 (M202a #3350) pixel-compares an Adam7 interlaced PNG"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 3 BOOTS

vgate_setup_python_archive tools/gate/spec-support/live-image-viewer.pyar setup-01

# The sequence per leg: `exec ... &`, a bounded ~5-tick `fg` dwell (the
# viewers only exit on input, so it always runs its full course — the
# open+decode+present+composite all land inside it), then a unique
# `echo snap-<fmt>` marker, then a SECOND `fg` dwell that holds the next
# exec ~5s away. The kind-4 request fires on the marker and streams the
# scanout inside that second dwell, so the leg's window is still topmost
# and fully painted — the marker-settle idiom from go-calc run 05, and
# the fix for the observed race where a snap taken at the dwell's END
# caught the NEXT window's unfaded frame occluding the leg's own (the
# PNG snap showed a fresh `dui3` title over a black client). Legs 1-4
# take job slots 1-4 (all stay alive); QOI's dwells ride job 1. JPROG
# rides no `&` — the `q` chord quits it.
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

# --- run 02's script (M180a #3155): step, play and refuse a MOV --------
# One boot, three viewers: the stepper leg opens CLIP.MOV and rides the
# `--input-chords '.,.'` presses anchored to ITS loaded receipt (they
# land inside `fg 1`, while it is still the only viewer), the playback
# leg opens the same file with -play and gets two `fg 2` dwells covering
# several 1 s loops, and the refusal leg opens AVC1.MOV in the
# foreground — `gview: unsupported MOV codec=avc1` anchors the
# `--input-key 12` q that ends the boot on exit 43.
vgate_file script-mov.txt <<'EOF'
exec GOVIEW.ELF /host/CLIP.MOV &
fg 1
exec GOVIEW.ELF -play /host/CLIP.MOV &
fg 2
fg 2
exec GOVIEW.ELF /host/AVC1.MOV
EOF

# --- The five-format journey, one boot -----------------------------------
# Five --snapshot-after triggers, one unique echo marker per leg; each
# fires during that leg's padding dwell (see above).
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
# The size markers — filename, decoded geometry, format tag, byte count.
vgate_assert 01 serial-contains "gview: loaded TEST.PNG 160x120 PNG bytes=420"
vgate_assert 01 serial-contains "gview: loaded TEST.JPG 160x120 JPEG bytes=1987"
vgate_assert 01 serial-contains "gview: loaded TEST.GIF 160x120 GIF bytes=23271 frames=3"
vgate_assert 01 serial-contains "gview: loaded TEST.SVG 64x64 ??? bytes=287"
vgate_assert 01 serial-contains "gview: loaded TEST.QOI 160x120 QOI bytes=340"
vgate_assert 01 serial-contains "gview: loaded PLAY.GIF 160x120 GIF bytes=24121 frames=10"
# Every snap marker echoed this boot — a snap file can then never be a
# stale sibling from an earlier iteration.
vgate_assert 01 serial-contains "snap-png"
vgate_assert 01 serial-contains "snap-png-shot"
vgate_assert 01 serial-contains "snap-jpg"
vgate_assert 01 serial-contains "snap-gif"
vgate_assert 01 serial-contains "snap-svg"
vgate_assert 01 serial-contains "snap-qoi"
# The frame stepper (issue #2975): `--input-string '..'` types two `.` key
# presses into the focused GIF viewer right after its loaded receipt — the
# second input channel, since --input-chords is spent on JPROG's `q`. Frame
# 1's receipt prints at load; the two presses walk it to 3/3. The GIF leg's
# pixel probe below still passes whichever frame the snap catches: all
# three are the same dense pattern family.
vgate_assert 01 serial-contains "gview: frame 1/3 delay=100 sum="
vgate_assert 01 serial-contains "gview: frame 2/3 delay=100 sum="
vgate_assert 01 serial-contains "gview: frame 3/3 delay=100 sum="
# The save-as leg (issue #2986): `s` raised the picker on the PNG window,
# the typed OUT.QOI resolved under /host, the write reported the QOI path
# and the pixel FNV, and the sixth exec reopened it — same window size,
# same geometry, honest QOI tag.
vgate_assert 01 serial-contains "gview: pick save"
vgate_assert 01 serial-contains "gview: pick save /host/OUT.QOI"
vgate_assert 01 serial-contains "gview: saved /host/OUT.QOI fmt=qoi"
vgate_assert 01 serial-contains "gview: loaded OUT.QOI 160x120 QOI"
# The playback leg (issue #3039): the `-play` exec armed slot 95 at load,
# so the first completed loop's receipt is already on the serial inside
# the two `fg 5` dwells — ten 50 ms frames, so ~500 ms is expected and
# 400–1500 admits a busy core under D3 (the exact value is the python
# assert's job below, like the frame sums).
vgate_assert 01 serial-contains "gview: play frames=10 elapsed_ms="
# The named refusal, then the viewer's own quit.
vgate_assert 01 serial-contains "gview: unsupported JPEG"
vgate_assert 01 serial-contains "gview: quit"
vgate_assert 01 serial-contains "user-exec exited status=43"
vgate_assert 01 serial-absent "[EXC] parking:"
vgate_assert 01 python-archive tools/gate/spec-support/live-image-viewer.pyar assert-01-python-01

# --- the save-as receipt, checked against the bytes on the share --------
# A short reference decoder for each side, no libraries: QOI's op loop
# (with the in-tree hash — the project's dialect omits the alpha term, and
# matching it is the point: this assert proves OUR stream round-trips OUR
# pixels) and PNG's inflate+unfilter (the fixture is RGB type 2 and uses
# every filter). OUT.QOI's decoded pixels must equal TEST.PNG's, and the
# marker's sum= must be the FNV-1a-64 of those pixels — byte order
# B,G,R,A, the same word order frameSum/feed order uses.
vgate_assert 01 python-archive tools/gate/spec-support/live-image-viewer.pyar assert-01-python-02

# --- the probes' anchor --------------------------------------------------
# WND places a window where the desktop wants it (rect varies run to
# run), so the probes never guess a position: the kernel logs
# `open: id=N owner=P rect=X,Y WxH` for every win_open and GOVIEW logs
# `gview: open id=N` immediately before each `gview: loaded` receipt, so
# each leg's on-scanout rect is recovered from the serial (it sits next
# to the snapshot in RUN_DIR as vm-serial-*.log). Inside the window the
# layout is the app's own contract: the canvas covers the whole rect,
# the kernel paints its 16px title band and 2px border over it, and the
# image centers in the viewport (title band 16 + status 12) at 100% —
# the checks below verify the fixture's structure at those computed
# pixels. The leg's window is focused-and-topmost at snap time (opaque
# client), but the probes still read hues rather than absolute colors —
# a rest-alpha change must not break the gate. The checkerboard behind
# the image is the viewer's own transparent-pixel backdrop.

# --- pixel probe 1: PNG — warm left half, gray right half ----------------
vgate_assert 01 snapshot-archive 'snap-0.raw' tools/gate/spec-support/live-image-viewer.pyar assert-01-snapshot-01

# --- pixel probe 2: JPEG — red left half, green/blue right half ----------
# (the fixture's center also carries a magenta/cyan checker; the quadrant
# reads are the load-bearing half — JPEG is lossy, so the hue margins are
# wide and the quorum is a half, not exact colors).
vgate_assert 01 snapshot-archive 'snap-1.raw' tools/gate/spec-support/live-image-viewer.pyar assert-01-snapshot-02

# --- pixel probe 3: GIF — a dense many-hue palette pattern ---------------
vgate_assert 01 snapshot-archive 'snap-2.raw' tools/gate/spec-support/live-image-viewer.pyar assert-01-snapshot-03

# --- pixel probe 4: SVG — rect.svg's four fills, inside the 64x64 --------
vgate_assert 01 snapshot-archive 'snap-3.raw' tools/gate/spec-support/live-image-viewer.pyar assert-01-snapshot-04

# --- pixel probe 5: QOI — warm top half, steel bottom half ----------------
vgate_assert 01 snapshot-archive 'snap-4.raw' tools/gate/spec-support/live-image-viewer.pyar assert-01-snapshot-05

# --- run 02: step, play and refuse a MOV (M180a #3155) -------------------
# Same one-boot shape, no snapshots: every scripted channel spends the
# same way (chords on the stepper presses, the key on AVC1's q). The
# clip's ten 100 ms samples decode through the same JPEG decoder the
# host tests run, so the stepper receipts pin the sums mov_test.go
# pins. The -play leg's loops print `gview: video frames=10
# elapsed_ms=<t> decode_us_max=<u>` — ~1000 ms per loop, the 800-3000 ms
# window admits D3's jitter like run 01's.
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
# M202b: a video-only MOV names the honest no-track case.
vgate_assert 02 serial-contains "audio=skipped"
# The stepper walked frame 1 -> 2 -> 3 on the pinned sums — the same
# decoder renders the samples host-side and guest-side.
vgate_assert 02 serial-contains "gview: frame 1/10 delay=100 sum=841b31cc2db2c534"
vgate_assert 02 serial-contains "gview: frame 2/10 delay=100 sum=f535f76c11a59fbc"
vgate_assert 02 serial-contains "gview: frame 3/10 delay=100 sum=ef521a8d3b1da9d4"
# The playback leg's loop receipt carries the decode meter.
vgate_assert 02 serial-contains "gview: video frames=10 elapsed_ms="
vgate_assert 02 serial-contains "decode_us_max="
vgate_assert 02 serial-contains "gview: unsupported MOV codec=avc1"
vgate_assert 02 serial-contains "gview: quit"
vgate_assert 02 serial-contains "user-exec exited status=43"
vgate_assert 02 serial-absent "[EXC] parking:"
vgate_assert 02 python-archive tools/gate/spec-support/live-image-viewer.pyar assert-02-python-01

# --- run 03: an Adam7 interlaced PNG through DecodeImage (M202a #3350) ----
# Before this card an Adam7 IHDR was a named `image-unsupported` refusal —
# a large share of the PNGs browsers meet. Run 01's boot is full (the
# 8-window cap), so the leg is its own boot on the same shape: one exec, a
# marker-settle snap, the viewer's own `q` via --input-key anchored to the
# ipng-done echo (the snap streams inside the two dwells first), exit 43. The pixel assert is the card's "interlaced fixture
# through DecodeImage pixel-compared": the image rect is anchored the same
# way as run 01's probes (serial open rect -> centered image), then the
# scanout is sampled against the vector's integer expressions — pixels only
# a working seven-pass walk can scatter into place. The viewer runs as the
# shell's background job, so its exit evidence is the kernel's GOVIEW
# status=43 process row rather than the foreground user-exec row.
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
# The pixel-compared fixture: IPNG.PNG is the pinned 160x120 RGB Adam7
# vector (webrender testdata, pngRawPixels: channel x*37+y*53+c*19, all
# opaque). The scanout samples the image rect's interior on a stride —
# every sampled pixel must be its vector value exactly (opaque, 1:1 blit).
vgate_assert 03 snapshot-archive 'snap-ipng-0.raw' tools/gate/spec-support/live-image-viewer.pyar assert-03-snapshot-01

# --- run 04: a MOV with a soun track, played through the mixer (M202b #3385)
# The same one-boot shape on a `--sound` device: MP4A.MOV execs first —
# its video loads (the codec refusal is audio-side, never the file's) and
# its receipt names `audio=skipped codec=mp4a` — then AUD.MOV opens
# `-play` on top: the demux receipt names `audio=sowt ch=1 rate=22050`,
# the decode+negotiate lands on `gview: audio sowt ... out=f32 rate=48000
# ch=2`, and the seat reports `gview: audio streaming gen=`. Three `fg 2`
# dwells cover several 1 s loops; each wrap's video receipt carries
# `audio_frames=` (the mixer's own completed output frames — 48000 a
# second at the negotiated f32/stereo/48 kHz), `drift_ms=` (the absolute
# drift between the audio clock and the video loop's cumulative playing
# time) and `underruns=`. The named drift bound is 250 ms: the seat's
# four-period queue is ~43 ms of drain, so anything inside the window is
# scheduling noise and anything outside is a broken feed. `q` on the
# aud-done marker quits the topmost (AUD) viewer for exit 43; because both
# viewers are background jobs the kernel's `procs GOVIEW.ELF exited
# status=43` row is the exit evidence here, not the foreground user-exec
# row runs 01/02 own. MP4A stays parked like run 01's legs.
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

# --- run 05: folder-aware browsing, fit and reveal (#3994) ---------------
# The chord burst is one input channel because every leg's events are
# ordered input to the same viewer: n walks 02 -> 03, the next n meets
# malformed 04BAD.PNG (named and excluded) before wrapping to 01, p wraps
# back to 03, f derives fit from the current viewport, and r execs GOFILES
# on the containing folder. This boot runs WND.BIN rather than the tabbed
# seat, so there is no fullscreen relayout to wait for: the burst anchors
# on `gview: ready`, with the fixture window at its deterministic 328x264
# open size. r is last because its handoff may take focus. The shell's
# bounded fg rows are the same dwell idiom run 01 uses, keeping the boot
# alive while the burst lands; no snapshot — the evidence is the ordered
# load/sibling/fit/reveal receipt sequence.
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
