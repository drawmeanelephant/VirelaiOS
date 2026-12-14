# live-term-depth.spec — deep terminal selection/copy/paste behavior through GOTERM.
# Selection and clipboard chords are kernel-side for any tty-bound window; the monitor `clip`
# output and pasted command execution are the observable proof.
# Geometry is load-bearing: at 64,48,640,400 and cell 8x16 the client fits 24 rows. BIG.SH is
# capped at 20 lines so no scroll occurs and the fixed drag endpoints select exactly those rows.
# The 259-byte paste is deliberately larger than the old 256-byte input queue.
# Scrollback and zoom need separate boots because the 20-line fixture never scrolls and the zoom
# ladder changes cell metrics. Run 02 is the seated case: kernel terminal selection is dormant,
# so only the slot-65 content-forward path can produce selection and large paste there.

vgate_name live-term-depth "#1132 SD5 + M73d #1628: GOTERM pointer selection + Ctrl+Shift+C copy through the kernel grid"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt --shared boot-goterm

vgate_file clip.txt <<'EOF'
tty
clip
EOF

vgate_setup_python_archive tools/gate/spec-support/live-term-depth.pyar setup-01

vgate_run 01 -- --display --input --via-virtio --screen '$RUN_DIR/screen' \
    --script '$RUN_DIR/script.txt' \
    --input-string 'source BIG.SH'$'\n' \
    --input-string-after 'goterm: attached' \
    --pointer-virtio "68,84;68,84,d;696,392;696,392,u" \
    --pointer-virtio-after 'goterm: line source BIG.SH' \
    --input-chords "ctrl-shift-c,ctrl-shift-v,return,e,c,h,o,space,a,f,t,e,r,return" \
    --input-chords-after 'dui: term sel end' \
    --script2 '$RUN_DIR/clip.txt' \
    --script2-after 'goterm: line echo after' \
    --script-expect 'clip: LINE-00' \
    --timeout 150

vgate_assert 01 serial-contains 'goterm: ready'
vgate_assert 01 serial-contains 'goterm: attached'
vgate_assert 01 serial-contains 'goterm: line source BIG.SH'
vgate_assert 01 serial-contains 'goterm: done status=0'
vgate_assert 01 serial-contains 'tty: copy 259 bytes'
vgate_assert 01 serial-contains 'clip: LINE-00'
vgate_assert 01 serial-absent '\[EXC\]'

vgate_assert 01 python-archive tools/gate/spec-support/live-term-depth.pyar assert-01-python-01

vgate_assert 01 python-archive tools/gate/spec-support/live-term-depth.pyar assert-01-python-02

# Reverse paste must exceed the old 256 B input queue. Bracketed paste is on by default: the
# region stages as one pending edit, Return submits exactly one `goterm: line` holding every
# pasted row, and `echo after` remains its own line.
vgate_assert 01 python-archive tools/gate/spec-support/live-term-depth.pyar assert-01-python-03

# Stage the seat binary between boots; run 01 must never see it, so its shim boot stays
# byte-identical.
vgate_assert 01 python-archive tools/gate/spec-support/live-term-depth.pyar assert-01-python-04

# Run 02: the identical chain with the seat registered
# Run 02 geometry: under the seat, the declare is ACCEPTED and the seat's host-view proposal
# (SetWindowRect full viewport) lands the window at 0,0 1280x720 — NOT run 01's refused-declare
# 64,48 640x400.
vgate_run 02 -- --display --input --via-virtio --screen '$RUN_DIR/screen' \
    --script '$RUN_DIR/script.txt' \
    --input-string 'source BIG.SH'$'\n' \
    --input-string-after 'goterm: attached' \
    --pointer-virtio "4,58;4,58,d;632,370;632,370,u" \
    --pointer-virtio-after 'goterm: line source BIG.SH' \
    --input-chords "ctrl-shift-c,ctrl-shift-v,return,e,c,h,o,space,a,f,t,e,r,return" \
    --input-chords-after 'dui: term sel end' \
    --script2 '$RUN_DIR/clip.txt' \
    --script2-after 'goterm: line echo after' \
    --script-expect 'clip: LINE-00' \
    --timeout 180

vgate_assert 02 serial-contains 'gotabwm: registered'
vgate_assert 02 serial-contains 'gotabwm: session load n=1'
vgate_assert 02 serial-contains 'goterm: ready'
vgate_assert 02 serial-contains 'goterm: attached'
vgate_assert 02 serial-contains 'goterm: line source BIG.SH'
vgate_assert 02 serial-contains 'goterm: done status=0'
vgate_assert 02 serial-contains 'dui: term sel begin'
vgate_assert 02 serial-contains 'dui: term sel end'
vgate_assert 02 serial-contains 'tty: copy 259 bytes'
vgate_assert 02 serial-contains 'clip: LINE-00'
vgate_assert 02 serial-absent '\[EXC\]'

# Ordering: seat registration precedes the drag, forward begin/end markers sit inside it, and
# copy/paste/readback follow in run 01's exact order.
vgate_assert 02 python-archive tools/gate/spec-support/live-term-depth.pyar assert-02-python-01
# Run 03 must boot as a shim again: unstage the seat between boots, or it inherits seat geometry
# and input routing and invalidates the run-01 chord choreography.
vgate_assert 02 python-archive tools/gate/spec-support/live-term-depth.pyar assert-02-python-02

# run 03: terminal hygiene chords
vgate_file fill.txt <<'EOF'
tty
echo fill-chords-done
EOF

vgate_file shot.txt <<'EOF'
echo shot-03-filled
EOF

vgate_run 03 -- --display --input --via-virtio --screen '$RUN_DIR/screen' \
    --cvc-snap --snapshot-out '$RUN_DIR/snap-03' \
    --script '$RUN_DIR/script.txt' \
    --input-string 'source FILL.SH'$'\n' \
    --input-string-after 'goterm: ready' \
    --input-chords 'ctrl-shift-k,ctrl-shift-r' \
    --input-chords-after 'cvspike: snap n=1' \
    --input-chords2 'ctrl-shift-alt-r' \
    --input-chords2-after 'cvspike: snap n=2' \
    --snapshot-after 'shot-03-filled' \
    --snapshot-after 'tty: clear' \
    --snapshot-after 'tty: reset full' \
    --script2 '$RUN_DIR/fill.txt' \
    --script2-after 'tty: reset full' \
    --script3 '$RUN_DIR/shot.txt' \
    --script3-after 'goterm: done status=0' --script3-delay 4 \
    --script-expect 'fill-chords-done' \
    --timeout 240

vgate_assert 03 serial-contains 'goterm: ready'
vgate_assert 03 serial-contains 'goterm: done status=0'
vgate_assert 03 serial-contains 'shot-03-filled'
vgate_assert 03 serial-contains 'tty: clear'
vgate_assert 03 serial-contains 'tty: reset soft'
vgate_assert 03 serial-contains 'tty: reset full'
vgate_assert 03 serial-contains 'fill-chords-done'

vgate_assert 03 serial-contains 'cvspike: snap n=1'
vgate_assert 03 serial-contains 'cvspike: snap n=2'
vgate_assert 03 serial-contains 'cvspike: snap n=3'
vgate_assert 03 serial-absent '\[EXC\]'

vgate_assert 03 python-archive tools/gate/spec-support/live-term-depth.pyar assert-03-python-01

vgate_assert 03 python-archive tools/gate/spec-support/live-term-depth.pyar assert-03-python-02

# the zoom ladder leaves 8x16
# Row 2 (the prompt) now paints through the same band — glyph bodies and the `g` descender down to
# y 126, the block cursor filling the cell — so the band MUST carry ink.
# Runs 06 and 07 launch the seat explicitly. Persist wm=none on this share
# before the next boot so terminal-first startup cannot add a second GOTERM.
vgate_file font.txt <<'EOF'
font
font large
font
tty
settings set wm none
echo font-zoom-done
EOF

# This boot never runs the gesture (asserted absent below), so the boot rung is the rung in force.
vgate_run 04 -- --display --input --via-virtio --screen '$RUN_DIR/screen' \
    --cvc-snap --snapshot-out '$RUN_DIR/snap-04' \
    --script '$RUN_DIR/script.txt' \
    --input-string 'echo pppp'$'\n' \
    --input-string-after 'goterm: attached' \
    --snapshot-after 'goterm: line echo pppp' \
    --script-expect 'goterm: line echo pppp' \
    --script-expect-tail 5 \
    --timeout 150

vgate_assert 04 serial-contains 'goterm: ready'
vgate_assert 04 serial-contains 'goterm: line echo pppp'
vgate_assert 04 serial-absent 'font: set (text + grid)'
vgate_assert 04 serial-absent '  grid=large (10x21)'
vgate_assert 04 serial-absent '\[EXC\]'

vgate_assert 04 python-archive tools/gate/spec-support/live-term-depth.pyar assert-04-python-01

# Run 05: the gesture and the post-zoom frame — same chain, same content. script2 is the monitor
# `font` workflow: report the boot look (both ladders), move to `large`, report again, then a
# plain command after the zoom (the exec-order anchor, same as run 03: the run ends on a marker
# only script2 prints).
vgate_run 05 -- --display --input --via-virtio --screen '$RUN_DIR/screen' \
    --cvc-snap --snapshot-out '$RUN_DIR/snap-05' \
    --script '$RUN_DIR/script.txt' \
    --input-string 'echo pppp'$'\n' \
    --input-string-after 'goterm: attached' \
    --snapshot-after 'font: set (text + grid)' \
    --script2 '$RUN_DIR/font.txt' \
    --script2-after 'goterm: line echo pppp' \
    --script-expect 'font-zoom-done' \
    --script-expect-tail 5 \
    --timeout 150

vgate_assert 05 serial-contains 'goterm: ready'
vgate_assert 05 serial-contains 'goterm: line echo pppp'
vgate_assert 05 serial-contains '  text=small (8x8)'
vgate_assert 05 serial-contains '  grid=medium (8x16)'
vgate_assert 05 serial-contains 'font: set (text + grid)'
vgate_assert 05 serial-contains '  text=large (24x24)'
vgate_assert 05 serial-contains '  grid=large (10x21)'
vgate_assert 05 serial-contains 'font-zoom-done'
vgate_assert 05 serial-absent '\[EXC\]'

vgate_assert 05 python-archive tools/gate/spec-support/live-term-depth.pyar assert-05-python-01

vgate_assert 05 python-archive tools/gate/spec-support/live-term-depth.pyar assert-05-python-02

# GOTERM session state
vgate_assert 05 python-archive tools/gate/spec-support/live-term-depth.pyar assert-05-python-03

vgate_file script-06.txt <<'EOF'
set GOMAXPROCS=1
vf rm SESSION.TABS
vf mkdir STATE
exec GOTABWM.ELF
EOF

vgate_file script2-06.txt --shared goterm

vgate_file script3-06.txt <<'EOF'
echo term-state-save-ok
EOF

# input-string is a single runner slot (a repeat overwrites): the three session lines go in ONE
# string, newline-submitted in order, and the chord waits on the last line's marker.
vgate_run 06 -- --display --input --via-virtio --screen '$RUN_DIR/screen' \
    --script '$RUN_DIR/script-06.txt' \
    --script2 '$RUN_DIR/script2-06.txt' \
    --script2-after 'gotabwm: registered' \
    --input-string 'cd STATE'$'\n''set GOTERM_STATE_X=alive-7'$'\n''echo SCROLL-PROOF-LINE'$'\n' \
    --input-string-after 'goterm: ready' \
    --input-chords 'ctrl-shift-s' \
    --input-chords-after 'goterm: line echo SCROLL-PROOF-LINE' \
    --script3 '$RUN_DIR/script3-06.txt' \
    --script3-after 'gotabwm: snapshot saved' \
    --script-expect 'term-state-save-ok' --timeout 300

vgate_assert 06 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 06 serial-contains 'gotabwm: registered'
vgate_assert 06 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 06 serial-contains 'goterm: declare accepted'
vgate_assert 06 serial-contains 'gotabwm: settings wm=none'
vgate_assert 06 serial-exact 'goterm: ready' 1
vgate_assert 06 serial-contains 'goterm: attached'
vgate_assert 06 serial-contains 'goterm: line cd STATE'
vgate_assert 06 serial-contains 'goterm: line set GOTERM_STATE_X=alive-7'
vgate_assert 06 serial-contains 'goterm: line echo SCROLL-PROOF-LINE'
# A fresh tab has no stored state — the restore request is the honest empty answer, never a
# fabricated blob.
vgate_assert 06 serial-absent 'goterm: state restored'
vgate_assert 06 serial-absent 'goterm: state refused'

vgate_assert 06 serial-contains 'gotabwm: state ask id='
vgate_assert 06 serial-contains 'gotabwm: state save id='
vgate_assert 06 serial-contains 'ver=2'
vgate_assert 06 serial-contains 'gotabwm: snapshot saved '
vgate_assert 06 serial-absent 'gotabwm: state drop'
vgate_assert 06 serial-contains 'term-state-save-ok'
vgate_assert 06 serial-absent '\[EXC\]'

# The decoded fields must be exactly what the session produced: cwd /STATE, three env pairs, a
# stream tail holding the proof line, and an empty profile (run 06 never applies one).
vgate_assert 06 python-archive tools/gate/spec-support/live-term-depth.pyar assert-06-python-01

# The engine check therefore lives in share scripts: `source /PENV.SH` / `source /PCWD.SH` are
# all-mappable, and each run's markerDone status IS the engine's own verdict on the restored
# env/cwd.
vgate_assert 06 python-archive tools/gate/spec-support/live-term-depth.pyar assert-06-python-02

vgate_file script-07.txt <<'EOF'
set GOMAXPROCS=1
vf rm SNAPSHOT.BUNDLE
exec GOTABWM.ELF
EOF

vgate_file script3-07.txt <<'EOF'
echo term-state-restore-ok
EOF

# Run 07 input waits on `goterm: prompt`, after focus, restore, and ready have all committed; do
# not use `dui focus` because it takes kernel window ids, not tab indices. script3 waits on the
# last probe's line marker because cv-input strokes can still be undelivered when `state restored`
# prints.
vgate_run 07 -- --display --input --via-virtio --screen '$RUN_DIR/screen' \
    --script '$RUN_DIR/script-07.txt' \
    --input-string 'source /PENV.SH'$'\n''source /PCWD.SH'$'\n' \
    --input-string-after 'goterm: prompt' \
    --script3 '$RUN_DIR/script3-07.txt' \
    --script3-after 'goterm: line source /PCWD.SH' \
    --script-expect 'term-state-restore-ok' --timeout 300

vgate_assert 07 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 07 serial-contains 'gotabwm: registered'
vgate_assert 07 serial-contains 'gotabwm: session load n=1 mode=restore'
vgate_assert 07 serial-contains 'gotabwm: session reexec n=1'
vgate_assert 07 serial-contains 'gotabwm: session exec GOTERM.ELF'
vgate_assert 07 serial-contains 'gotabwm: session live n=1'

vgate_assert 07 serial-absent 'exec: loaded GOTERM.ELF'

vgate_assert 07 serial-contains 'gotabwm: state restore id='
vgate_assert 07 serial-contains 'goterm: state restored cwd=/STATE'
vgate_assert 07 serial-contains 'env=3'
vgate_assert 07 serial-contains 'alt=0'
vgate_assert 07 serial-contains 'tail=SCROLL-PROOF-LINE'
vgate_assert 07 serial-contains 'goterm: ready'
vgate_assert 07 serial-contains 'goterm: attached'
vgate_assert 07 serial-contains 'goterm: line source /PENV.SH'
vgate_assert 07 serial-contains 'goterm: line source /PCWD.SH'
vgate_assert 07 serial-count 'goterm: done status=0' 2
vgate_assert 07 serial-absent 'goterm: state refused'
vgate_assert 07 serial-absent 'gotabwm: state drop'
vgate_assert 07 serial-contains 'term-state-restore-ok'
vgate_assert 07 serial-absent '\[EXC\]'

# Ordering: the restore marker lands BEFORE the first prompt, and both engine proofs run after it
# — a restored blob that never applied could not produce `done status=0` on either probe.
vgate_assert 07 python-archive tools/gate/spec-support/live-term-depth.pyar assert-07-python-01

# Runs 08/09 must be shim boots: unstage the seat/session and reset run 05's persisted font size
# first, or seat geometry, session reexec, and the 10x21 grid invalidate the run-01 drag
# coordinates and prompt choreography.
vgate_assert 07 python-archive tools/gate/spec-support/live-term-depth.pyar assert-07-python-02

# run 09: the '?' chord-hint overlay + child pass-through
# Send Escape only once the overlay opens, never on a timer racing the lone
# `--input-string '?'` after `goterm: done status=1`. A batched
# '?' can co-deliver as literal text. Backspaces are deliberate dead time around read/source
# boundaries where queued or trailing input is dropped. HINTSE.SH is sourced because `$`/`>` are
# outside the HID map.
vgate_file script-hints.txt --shared goterm

vgate_file hints-done.txt <<'EOFX'
echo rx-term-hints-ok
EOFX

vgate_run 09 -- --display --input --via-virtio --screen '$RUN_DIR/screen-09' \
    --script '$RUN_DIR/script-hints.txt' \
    --input-chords 'r,e,a,d,space,Q,return,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,?,return,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,s,o,u,r,c,e,space,/,H,I,N,T,S,E,.,S,H,return' \
    --input-chords-after 'goterm: prompt' \
    --input-string '?' --input-string-after 'goterm: done status=1' \
    --input-chords2 'escape' --input-chords2-after 'goterm: hints n=' \
    --script2 '$RUN_DIR/hints-done.txt' \
    --script2-after 'goterm: hints close' \
    --script-expect 'rx-term-hints-ok' \
    --timeout 240

vgate_assert 09 serial-contains 'goterm: ready'
vgate_assert 09 serial-contains 'goterm: line read Q'
# n= is a strict registry-count pin for GOTERM's scope, not a relaxed lower bound.
vgate_assert 09 serial-exact 'goterm: hints n=59' 1
vgate_assert 09 serial-contains 'goterm: hints row ctrl+shift+c copy the terminal selection'
vgate_assert 09 serial-contains 'goterm: hints row ctrl+shift+p summon the command palette'
vgate_assert 09 serial-contains 'goterm: hints close'
vgate_assert 09 serial-contains 'rx-term-hints-ok'
vgate_assert 09 share-contains 'HINTS-Q.OUT' '?'

# The pass-through pin: `read` was blocking on stdin when the first '?' was injected, so that byte
# had to go to the shell's stdin — the hints n= line may only appear after the HINTSE line, never
# inside the read window.
vgate_assert 09 python-archive tools/gate/spec-support/live-term-depth.pyar assert-09-python-01

# run 08: bracketed paste ON by default
# The drag copies about 499 B, over the old 256 B input queue. With bracketed paste on by default,
# no submit may occur before Enter; Enter produces one submit that runs all 20 pasted lines.
vgate_file paste-done.txt <<'EOFX'
cat PL.TXT
echo rx-bracketed-paste-ok
EOFX

vgate_run 08 -- --display --input --via-virtio --screen '$RUN_DIR/screen-08' \
    --script '$RUN_DIR/script.txt' \
    --input-string 'cat SCRIPT2.SH'$'\n' \
    --input-string-after 'goterm: attached' \
    --pointer-virtio "68,84;68,84,d;696,392;696,392,u" \
    --pointer-virtio-after 'goterm: done status=0' \
    --input-chords "ctrl-shift-c,ctrl-shift-v,return" \
    --input-chords-after 'dui: term sel end' \
    --script2 '$RUN_DIR/paste-done.txt' \
    --script2-after 'goterm: line echo L00' --script2-delay 2 \
    --script-expect 'rx-bracketed-paste-ok' \
    --timeout 150

vgate_assert 08 serial-contains 'goterm: ready'
vgate_assert 08 serial-contains 'goterm: attached'
vgate_assert 08 serial-contains 'goterm: line cat SCRIPT2.SH'
vgate_assert 08 serial-contains 'tty: copy '
vgate_assert 08 serial-contains 'tty: paste '
vgate_assert 08 serial-contains 'goterm: line echo L00'
vgate_assert 08 serial-contains 'goterm: done status=0'
vgate_assert 08 serial-contains 'rx-bracketed-paste-ok'
vgate_assert 08 serial-absent '\[EXC\]'

vgate_assert 08 python-archive tools/gate/spec-support/live-term-depth.pyar assert-08-python-01

# Reopen on the same share. Only Up and Enter reach GOTERM. The 20 appends
# must run again as one submission, in order, without retyping the script.
vgate_run 10 -- --display --input --via-virtio --screen '$RUN_DIR/screen-10' \
    --script '$RUN_DIR/script.txt' \
    --input-chords 'up,return' --input-chords-after 'goterm: attached' \
    --script-expect 'goterm: done status=0' --timeout 90
vgate_assert 10 serial-exact 'goterm: line echo L00 >> /host/PL.TXT' 1
vgate_assert 10 serial-exact 'echo L19 >> /host/PL.TXT' 1
vgate_assert 10 serial-exact 'goterm: done status=0' 1
vgate_assert 10 share-equals PL.TXT $'L00\nL01\nL02\nL03\nL04\nL05\nL06\nL07\nL08\nL09\nL10\nL11\nL12\nL13\nL14\nL15\nL16\nL17\nL18\nL19\nL00\nL01\nL02\nL03\nL04\nL05\nL06\nL07\nL08\nL09\nL10\nL11\nL12\nL13\nL14\nL15\nL16\nL17\nL18\nL19\n'
