# go-emoji.spec — class-B gate for the GOEMOJI picker, clipboard, and shelf state.
# Run 01 under the live seat is the policy negative: uid_user picks are refused and the
# clipboard stays empty. Runs 02/03 use `exec -u0`; the first probes real glyph art and
# tab picks on the kernel clipboard, the second pastes the typed clipboard into GOEDIT.
# Run 04 is the chord-summon acceptance path. Runs 05/06 collect and restore favorites
# and recents; close-on-pick dropping recents is the app's named limitation.
# The staged font manifest must resolve the coverage faces; `manifest=missing` degrades
# kaomoji chain paint to the bitmap face and is not a pass.
# The share persists across repeats. Seat-using legs remove SESSION.TABS/SESSION.PANES
# before use, except run 06, which is the restore consumer and must not remove them.

vgate_name go-emoji "issue #2799+#2800+#2917: GOEMOJI.ELF picks a covered glyph by fuzzy name; the pick lands text/plain on the typed clipboard; K=3 chord-summon/pick/paste acceptance journey; recents/favorites shelf survives the seat snapshot"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 3 BOOTS

# run 01: menu launch -> search -> pick -> refusal pin
vgate_file script-01.txt <<'EOF'
vf rm SESSION.TABS
vf rm SESSION.PANES
wm
exec GOTABWM.ELF
EOF

vgate_file script2-01.txt <<'EOF'
clip
EOF

vgate_file script3-01.txt <<'EOF'
echo rx-goemoji-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/go-emoji.pyar setup-01

vgate_run 01 -- \
    --screen '$RUN_DIR/screen-01' --via-virtio \
    --script '$RUN_DIR/script-01.txt' \
    --input-chords 'ctrl-space,g,o,e,m,o,j,i,return' \
    --input-chords-after 'gotabwm: mode live' \
    --input-string $'fire\n' \
    --input-string-after 'goemoji: present' \
    --script2 '$RUN_DIR/script2-01.txt' \
    --script2-after 'goemoji: clip refuse rc=-7' \
    --script3 '$RUN_DIR/script3-01.txt' \
    --script3-after 'clip: ' \
    --script-expect 'rx-goemoji-ok' --timeout 300

vgate_assert 01 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 01 serial-contains 'gotabwm: mode live'
vgate_assert 01 serial-contains 'gotabwm: present'
vgate_assert 01 serial-contains 'gotabwm: launcher open n='
# `goemoji` ranks the manifest row plus the "Search files" hand-off; the filename walk's visit
# bound keeps GOEMOJI.ELF itself out of this share's list.
vgate_assert 01 serial-contains 'gotabwm: launcher filter q=goemoji n=2'
vgate_assert 01 serial-contains 'gotabwm: launcher exec GOEMOJI.ELF'
vgate_assert 01 serial-contains 'goemoji: open id='
vgate_assert 01 serial-contains 'goemoji: declare accepted'
vgate_assert 01 serial-contains 'goemoji: fonts manifest=ok faces='
vgate_assert 01 serial-contains 'goemoji: present'
vgate_assert 01 serial-contains 'goemoji: filter q=fire n=1'

vgate_assert 01 serial-contains 'goemoji: clip refuse rc=-7'
vgate_assert 01 serial-contains 'clip: empty'
vgate_assert 01 serial-absent 'goemoji: clip text/plain'
vgate_assert 01 serial-contains 'rx-goemoji-ok'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'

# run 02: bare shim — pixel probes + stay + Compose/Kaomoji picks
vgate_file script-02.txt <<'EOF'
exec -u0 GOEMOJI.ELF
EOF

vgate_file script2-02.txt <<'EOF'
echo rx-goemoji-grid
EOF

# The readback AND the run's closing echo share one stage: `clip` prints the kernel clipboard (the
# python assert below reads its exact bytes), the echo is the script-expect.
vgate_file script3-02.txt <<'EOF'
clip
echo rx-goemoji-02
EOF

vgate_run 02 -- \
    --screen '$RUN_DIR/screen-02' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-02' \
    --script '$RUN_DIR/script-02.txt' \
    --script2 '$RUN_DIR/script2-02.txt' \
    --script2-after 'goemoji: present' --script2-delay 5 \
    --snapshot-after 'rx-goemoji-grid' \
    --pointer-virtio '496,56,d;496,56,u' \
    --pointer-virtio-after 'rx-goemoji-grid' \
    --input-chords 'tab,return,tab,return' \
    --input-chords-after 'goemoji: stay on' \
    --script3 '$RUN_DIR/script3-02.txt' \
    --script3-after 'goemoji: clip text/plain n=13' \
    --script-expect 'rx-goemoji-02' --timeout 300

vgate_assert 02 serial-contains 'exec: loaded GOEMOJI.ELF'
vgate_assert 02 serial-contains 'goemoji: open id='
vgate_assert 02 serial-contains 'goemoji: declare refused'
vgate_assert 02 serial-contains 'goemoji: present'
vgate_assert 02 serial-contains 'goemoji: stay on'
vgate_assert 02 serial-contains 'goemoji: tab Compose'
vgate_assert 02 serial-contains 'goemoji: pick compose U+00E1'
vgate_assert 02 serial-contains 'goemoji: clip text/plain n=2'
vgate_assert 02 serial-contains 'goemoji: tab Kaomoji'
vgate_assert 02 serial-contains 'goemoji: pick kaomoji shrug'
vgate_assert 02 serial-contains 'goemoji: clip text/plain n=13'
vgate_assert 02 serial-contains 'rx-goemoji-02'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'

vgate_assert 02 python-archive tools/gate/spec-support/go-emoji.pyar assert-02-python-01

vgate_assert 02 snapshot-archive 'snap-02-*.raw' tools/gate/spec-support/go-emoji.pyar assert-02-snapshot-01

# run 03: pick -> paste into GOEDIT
vgate_file script-03.txt <<'EOF'
exec -u0 GOEMOJI.ELF
EOF

vgate_file script2-03.txt <<'EOF'
exec -u0 GOEDIT.ELF
EOF

vgate_file script3-03.txt <<'EOF'
echo rx-goemoji-03
EOF

vgate_run 03 -- \
    --screen '$RUN_DIR/screen-03' --via-virtio \
    --script '$RUN_DIR/script-03.txt' \
    --input-string $'fire\n' \
    --input-string-after 'goemoji: present' \
    --script2 '$RUN_DIR/script2-03.txt' \
    --script2-after 'goemoji OK' \
    --input-chords 'ctrl-v' \
    --input-chords-after 'goedit: present' \
    --script3 '$RUN_DIR/script3-03.txt' \
    --script3-after 'goedit: paste n=4' \
    --script-expect 'rx-goemoji-03' --timeout 300

vgate_assert 03 serial-contains 'exec: loaded GOEMOJI.ELF'
vgate_assert 03 serial-contains 'goemoji: declare refused'
vgate_assert 03 serial-contains 'goemoji: present'
vgate_assert 03 serial-contains 'goemoji: filter q=fire n=1'
vgate_assert 03 serial-contains 'goemoji: pick U+1F525 fire'
vgate_assert 03 serial-contains 'goemoji: clip text/plain n=4'
vgate_assert 03 serial-contains 'goemoji OK'
vgate_assert 03 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 03 serial-contains 'goedit: present'
vgate_assert 03 serial-contains 'goedit: paste n=4'
vgate_assert 03 serial-contains 'rx-goemoji-03'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'

# run 04: the acceptance journey
# Run 04 needs uid_system `-u0` for the seat and GOEDIT so the summoned picker inherits clipboard
# capability; uid_user cannot use the clipboard slots. Anchor script2 on `gotabwm: present`, not
# `mode live`, because teardown churn can drop an early declare and leave no paste pane. The
# down-stroke dwell covers exec/declare/present at cv-input cadence. The middle-click paste
# resolves its GOEDIT target geometrically, avoiding focus-handoff timing.
vgate_file script-04.txt <<'EOF'
vf rm SESSION.TABS
vf rm SESSION.PANES
wm
exec -u0 GOTABWM.ELF
EOF

vgate_file script2-04.txt <<'EOF'
exec -u0 GOEDIT.ELF /host/G.TXT
EOF

vgate_file script3-04.txt <<'EOF'
clip
echo rx-goemoji-04
EOF

vgate_setup_python_archive tools/gate/spec-support/go-emoji.pyar setup-02

vgate_run 04 -- \
    --screen '$RUN_DIR/screen-04' --via-virtio \
    --cvc-snap --snapshot-out '$RUN_DIR/snap-04' \
    --script '$RUN_DIR/script-04.txt' \
    --script2 '$RUN_DIR/script2-04.txt' \
    --script2-after 'gotabwm: present' \
    --input-chords 'ctrl-a,ctrl-shift-e,down,down,down,down,down,down,down,down,down,down,down,down,down,down,down,down,down,down,down,down,down,down,down,down,f,i,r,e,return' \
    --input-chords-after 'goedit: present' \
    --pointer-virtio '640,400;640,400;640,400,mc' \
    --pointer-virtio-after 'goemoji OK' \
    --script3 '$RUN_DIR/script3-04.txt' \
    --script3-after 'goedit: sel-paste n=4' \
    --script3-delay 8 \
    --snapshot-after 'rx-goemoji-04' \
    --script-expect 'rx-goemoji-04' --timeout 300

vgate_assert 04 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 04 serial-contains 'gotabwm: mode live'
vgate_assert 04 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 04 serial-contains 'goedit: read /host/G.TXT n=4'
vgate_assert 04 serial-contains 'goedit: present'

vgate_assert 04 serial-contains 'goedit: selpub n=4'
vgate_assert 04 serial-contains 'gotabwm: sel pub id='

vgate_assert 04 serial-contains 'goemoji: open id='
vgate_assert 04 serial-contains 'goemoji: declare accepted'
vgate_assert 04 serial-contains 'goemoji: present'
vgate_assert 04 serial-contains 'goemoji: filter q=fire n=1'
vgate_assert 04 serial-contains 'goemoji: pick U+1F525 fire'
vgate_assert 04 serial-contains 'goemoji: clip text/plain n=4'
vgate_assert 04 serial-contains 'goemoji: close'
vgate_assert 04 serial-contains 'goemoji OK'

vgate_assert 04 serial-contains 'gotabwm: sel paste id='
vgate_assert 04 serial-contains 'goedit: sel-paste n=4'
vgate_assert 04 serial-contains 'rx-goemoji-04'
vgate_assert 04 serial-absent 'goemoji: clip refuse'
vgate_assert 04 serial-absent 'gotabwm: sel refuse'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'

vgate_assert 04 python-archive tools/gate/spec-support/go-emoji.pyar assert-04-python-01

# Lit cells must be ink and unlit cells page background, so a partial lookalike cannot pass.
vgate_assert 04 snapshot-archive 'snap-04-*.raw' tools/gate/spec-support/go-emoji.pyar assert-04-snapshot-01

# run 05: the shelf save leg
# `exec -u0` for both: the seat's own caps are inert here, but the picker's picks must be real
# kernel clipboard writes.
vgate_file script-05.txt <<'EOF'
vf rm SESSION.TABS
vf rm SESSION.PANES
vf rm SNAPSHOT.BUNDLE
wm
exec -u0 GOTABWM.ELF
EOF

vgate_file script2-05.txt <<'EOF'
exec -u0 GOEMOJI.ELF
EOF

vgate_file script3-05.txt <<'EOF'
echo rx-goemoji-05
EOF

vgate_run 05 -- \
    --screen '$RUN_DIR/screen-05' --via-virtio \
    --script '$RUN_DIR/script-05.txt' \
    --script2 '$RUN_DIR/script2-05.txt' \
    --script2-after 'gotabwm: present' \
    --pointer-virtio '1120,45,d;1120,45,u' \
    --pointer-virtio-after 'goemoji: present' \
    --input-string $'fire\nheart\n' \
    --input-string-after 'goemoji: stay on' \
    --input-chords 'right,f10,ctrl-shift-s' \
    --input-chords-after 'goemoji: recents U+2764 U+1F525' \
    --script3 '$RUN_DIR/script3-05.txt' \
    --script3-after 'gotabwm: snapshot saved bytes=' \
    --script-expect 'rx-goemoji-05' --timeout 300

vgate_assert 05 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 05 serial-contains 'gotabwm: mode live'
vgate_assert 05 serial-contains 'gotabwm: present'
vgate_assert 05 serial-contains 'exec: loaded GOEMOJI.ELF'
vgate_assert 05 serial-contains 'goemoji: open id='
vgate_assert 05 serial-contains 'goemoji: declare accepted'
vgate_assert 05 serial-contains 'goemoji: present'
vgate_assert 05 serial-contains 'goemoji: stay on'
vgate_assert 05 serial-contains 'goemoji: filter q=fire n=1'
vgate_assert 05 serial-contains 'goemoji: pick U+1F525 fire'
vgate_assert 05 serial-contains 'goemoji: clip text/plain n=4'
vgate_assert 05 serial-contains 'goemoji: filter q=heart n=1'
vgate_assert 05 serial-contains 'goemoji: pick U+2764 heart'
vgate_assert 05 serial-contains 'goemoji: clip text/plain n=3'

vgate_assert 05 serial-contains 'goemoji: recents U+1F525'
vgate_assert 05 serial-contains 'goemoji: recents U+2764 U+1F525'

vgate_assert 05 serial-contains 'goemoji: favs U+1F525'

vgate_assert 05 serial-contains 'gotabwm: state ask id='
vgate_assert 05 serial-contains 'goemoji: state saved len='
vgate_assert 05 serial-contains 'gotabwm: state save id='
vgate_assert 05 serial-contains 'gotabwm: snapshot saved bytes='
vgate_assert 05 serial-contains 'rx-goemoji-05'
vgate_assert 05 serial-absent 'goemoji: clip refuse'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'

# run 06: the restore boot
# SESSION.TABS on the armed share still names GOEMOJI with the v2 blob, so this boot's seat
# restore IS the leg: loadSession re-execs the row, the picker's RestoreState decodes it (ver=2),
# and the app prints the same favs/recents lines the save leg ended on — the favorite and the
# recents row made it across.
vgate_file script-06.txt <<'EOF'
exec -u0 GOTABWM.ELF
EOF

vgate_file script2-06.txt <<'EOF'
echo rx-goemoji-06
EOF

vgate_run 06 -- \
    --screen '$RUN_DIR/screen-06' --via-virtio \
    --script '$RUN_DIR/script-06.txt' \
    --script2 '$RUN_DIR/script2-06.txt' \
    --script2-after 'goemoji: present' \
    --script-expect 'rx-goemoji-06' --timeout 300

vgate_assert 06 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 06 serial-contains 'gotabwm: mode live'
vgate_assert 06 serial-contains 'gotabwm: session load n=1 mode=restore'
vgate_assert 06 serial-contains 'gotabwm: session reexec n=1'

vgate_assert 06 serial-contains 'gotabwm: session exec GOEMOJI.ELF'
vgate_assert 06 serial-contains 'gotabwm: state restore id='
vgate_assert 06 serial-contains 'goemoji: open id='
vgate_assert 06 serial-contains 'goemoji: declare accepted'
vgate_assert 06 serial-contains 'goemoji: state restored favs=1 recents=2'
vgate_assert 06 serial-contains 'goemoji: favs U+1F525'
vgate_assert 06 serial-contains 'goemoji: recents U+2764 U+1F525'
vgate_assert 06 serial-contains 'goemoji: present'
vgate_assert 06 serial-contains 'rx-goemoji-06'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 serial-absent 'exited status=139'

# A run-scoped `--cvc-file` overrides the armed share for that boot only; enforce mode uses no
# user rows, so the compiled base rows decide.

vgate_setup_python_archive tools/gate/spec-support/go-emoji.pyar setup-03

vgate_file script-07.txt <<'EOF'
vf rm SESSION.TABS
vf rm SESSION.PANES
vf rm SNAPSHOT.BUNDLE
wm
exec -u0 GOTABWM.ELF
EOF

vgate_file script2-07.txt <<'EOF'
exec -u0 GOEMOJI.ELF
EOF

vgate_run 07 -- \
    --screen '$RUN_DIR/screen-07' --via-virtio \
    --cvc-file '$RUN_DIR/enf-share' \
    --script '$RUN_DIR/script-07.txt' \
    --script2 '$RUN_DIR/script2-07.txt' \
    --script2-after 'gotabwm: present' \
    --pointer-virtio '1120,45,d;1120,45,u' \
    --pointer-virtio-after 'goemoji: present' \
    --input-string $'fire\n' \
    --input-string-after 'goemoji: stay on' \
    --input-chords 'ctrl-shift-s' \
    --input-chords-after 'goemoji: clip text/plain n=4' \
    --script-expect 'gotabwm: snapshot saved bytes=' --timeout 300

vgate_assert 07 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 07 serial-contains 'gotabwm: mode live'
vgate_assert 07 serial-contains 'gotabwm: present'
vgate_assert 07 serial-contains 'exec: loaded GOEMOJI.ELF'
vgate_assert 07 serial-contains 'goemoji: open id='
vgate_assert 07 serial-contains 'goemoji: declare accepted'
vgate_assert 07 serial-contains 'goemoji: present'
vgate_assert 07 serial-contains 'goemoji: stay on'
vgate_assert 07 serial-contains 'goemoji: filter q=fire n=1'
vgate_assert 07 serial-contains 'goemoji: pick U+1F525 fire'
vgate_assert 07 serial-contains 'goemoji: clip text/plain n=4'
# `goemoji: state saved len=` prints only on the acked handoff — under a missing `file` word the
# APPSTATE.<win> write is refused EACCES and the marker never prints.
vgate_assert 07 serial-contains 'gotabwm: state ask id='
vgate_assert 07 serial-contains 'goemoji: state saved len='
vgate_assert 07 serial-contains 'gotabwm: state save id='
vgate_assert 07 serial-contains 'gotabwm: snapshot saved bytes='

vgate_assert 07 serial-absent 'refused:file_denied name=GOEMOJI.ELF'
vgate_assert 07 serial-absent 'refused:file_denied name=GOTABWM.ELF'
vgate_assert 07 serial-absent 'refused:'
vgate_assert 07 serial-absent 'verdict=audit:'
vgate_assert 07 serial-absent 'goemoji: clip refuse'
vgate_assert 07 serial-absent '[EXC] parking:'
vgate_assert 07 serial-absent 'exited status=139'

vgate_assert 07 python-archive tools/gate/spec-support/go-emoji.pyar assert-07-python-01
