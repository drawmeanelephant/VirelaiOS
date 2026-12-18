# go-help.spec — GOHELP Bubble Tea catalog on a bound tty: browsing, full-text `/` filter,
# detail pages, argv deep-links, truecolour scanout probe, and honest miss behavior.
# Runs execute directly on the kernel desktop (no seat); native 512x384 window geometry and
# real HID chords are part of the proof.
# The detail marker precedes host scanout. Capture on the settled frame;
# script3's forwarding delay keeps the window open for the screenshot.
# Run 02 execs the topic deep-link twice: hit lands on detail; miss stays on index with a
# status-line refusal.
# exec-order: assert-proven — final script echoes are gated on app settle/exit evidence.

vgate_name go-help "M74c #1646: the GOHELP.ELF Charm help browser group-jumps, filters, browses /host/docs and pixel-asserts a detail page over the bound tty"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
exec GOHELP.ELF
EOF

vgate_file script2.txt --shared dui

vgate_file script3.txt <<'EOF'
dui close 2
echo rx-gohelp-ok
EOF

# run 02: the argv deep-link, hit then honest miss
vgate_file script-argv.txt <<'EOF'
exec GOHELP.ELF help
EOF

vgate_file script-argv-miss.txt <<'EOF'
exec GOHELP.ELF nosuchtopic
EOF

vgate_file script-argv-done.txt <<'EOF'
echo rx-gohelp-argv-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/go-help.pyar setup-01

vgate_run 01 -- \
    --screen '$RUN_DIR/help-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --input-chords 'l,h,d,return,backspace,backspace,/,d,i,r,e,c,t,o,r,y,escape,j,j,j,return' \
    --input-chords-after 'gohelp: ready' \
    --screenshot-after 'gohelp: settled after detail' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'gohelp: ready' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'gohelp: settled after detail' \
    --script-expect 'rx-gohelp-ok' --timeout 240

# serial: the app ran, jumped, browsed, filtered, opened a detail
vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'exec: loaded GOHELP.ELF'
vgate_assert 01 serial-contains 'gohelp: open id='
vgate_assert 01 serial-contains 'gohelp: attached'
vgate_assert 01 serial-contains 'gohelp: painted'
vgate_assert 01 serial-contains 'gohelp: ready'
vgate_assert 01 serial-contains 'gohelp: present'

vgate_assert 01 serial-contains 'gohelp: catalog n=69'
vgate_assert 01 serial-contains 'gohelp: docs n=2'

# The window itself: native rect on the kernel desktop (dui from script2, fired at `gohelp:
# ready` — the rect never changes, and firing this early leaves seconds of headroom before
# script3's close can race it; observed 2026-10-26: a detail-barrier dui can lose to `dui close
# 2` and list four windows) — the charmhello/fileman dui row shape.
vgate_assert 01 serial-contains 'dui[4]: user user rect=32,32,512,384'

vgate_assert 01 serial-contains 'gohelp: focus . group=files'
vgate_assert 01 serial-contains 'gohelp: focus alias group=shell'
vgate_assert 01 serial-contains 'gohelp: key l'
vgate_assert 01 serial-contains 'gohelp: key h'

vgate_assert 01 serial-contains 'gohelp: docs open'
vgate_assert 01 serial-contains 'gohelp: docfocus GUIDE.TXT'
vgate_assert 01 serial-contains 'gohelp: doc GUIDE.TXT bytes=26'

vgate_assert 01 serial-contains 'gohelp: browse'
vgate_assert 01 serial-contains 'gohelp: filter on'
vgate_assert 01 serial-contains 'gohelp: filter directory n=5'
vgate_assert 01 serial-contains 'gohelp: filter cleared n=69'

vgate_assert 01 serial-contains 'gohelp: key d'
vgate_assert 01 serial-contains 'gohelp: key /'
vgate_assert 01 serial-contains 'gohelp: key escape'

vgate_assert 01 serial-contains 'gohelp: focus echo group=shell'
vgate_assert 01 serial-contains 'gohelp: detail echo usage=echo [ARG...]'
vgate_assert 01 serial-contains 'gohelp: key j'
vgate_assert 01 serial-contains 'gohelp: settled after detail'

vgate_assert 01 serial-contains 'gohelp: close'
vgate_assert 01 serial-contains 'gohelp OK'
vgate_assert 01 serial-contains 'rx-gohelp-ok'

# serial: the refusals that must NOT happen
vgate_assert 01 serial-absent 'gohelp: no /dev/tty'
vgate_assert 01 serial-absent 'gohelp: attach failed'
vgate_assert 01 serial-absent 'gohelp: doc error'
# selection precedence: with ?1000/?1006 enabled, a plain pointer never falls through to kernel
# selection.
vgate_assert 01 serial-absent 'dui: term sel begin'
vgate_assert 01 serial-absent 'dui: term sel end'

# scanout: the detail page's exact accent in the REAL framebuffer
# Geometry (observed, same 2x Retina capture as go-fileman): the PNG is 2560x1440 while `dui`'s
# rect is in LOGICAL points, so the native 512x384 window at (32,32) occupies x=64..1088,
# y=64..832 and the client starts at y=96.
vgate_assert 01 snapshot-archive 'help-screen-after' tools/gate/spec-support/go-help.pyar assert-01-snapshot-01

# run 02: argv deep-link, hit then honest miss
vgate_run 02 -- \
    --screen '$RUN_DIR/help-argv-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script-argv.txt' \
    --input-chords 'backspace,q' \
    --input-chords-after 'gohelp: settled after detail' \
    --script2 '$RUN_DIR/script-argv-miss.txt' \
    --script2-after 'gohelp OK' \
    --input-chords2 'q' \
    --input-chords2-after 'gohelp: deeplink miss nosuchtopic' \
    --script3 '$RUN_DIR/script-argv-done.txt' \
    --script3-after 'gohelp: deeplink miss nosuchtopic' \
    --script3-delay 3 \
    --script-expect 'rx-gohelp-argv-ok' --timeout 240

vgate_assert 02 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 02 serial-contains 'exec: loaded GOHELP.ELF'
vgate_assert 02 serial-contains 'gohelp: attached'
vgate_assert 02 serial-contains 'gohelp: ready'
vgate_assert 02 serial-contains 'gohelp: deeplink help'
vgate_assert 02 serial-contains 'gohelp: detail help usage=help [CMD|GROUP]'
vgate_assert 02 serial-contains 'gohelp: settled after detail'
vgate_assert 02 serial-contains 'gohelp: browse'
vgate_assert 02 serial-contains 'gohelp: key backspace'

vgate_assert 02 serial-contains 'gohelp: deeplink miss nosuchtopic'
vgate_assert 02 serial-count 'gohelp: catalog n=69' 2
vgate_assert 02 serial-count 'gohelp: docs n=2' 2
vgate_assert 02 serial-count 'gohelp: focus alias group=shell' 2
vgate_assert 02 serial-count 'gohelp: detail ' 1

vgate_assert 02 serial-count 'gohelp: close' 2
vgate_assert 02 serial-count 'gohelp OK' 2
vgate_assert 02 serial-contains 'rx-gohelp-argv-ok'

# The refusals that must NOT happen on either exec.
vgate_assert 02 serial-absent 'gohelp: no /dev/tty'
vgate_assert 02 serial-absent 'gohelp: attach failed'

# A share alone must not imply that the optional data disk is mounted.
vgate_file storage.txt <<'EOF'
exec GOHELP.ELF storage
EOF
vgate_run storage -- --screen '$RUN_DIR/storage' \
    --script '$RUN_DIR/storage.txt' --screenshot-after 'gohelp: settled after detail' \
    --script-expect 'gohelp: settled after detail' --timeout 90
vgate_assert storage serial-contains 'gohelp: deeplink storage'
vgate_assert storage serial-contains 'gohelp: storage /host: Mac share; /disk: not mounted'
vgate_assert storage serial-absent 'vlfs: mounted /disk'

# Search after dismissal, follow the guide's return keys and reach the caller.
vgate_file recover.txt <<'EOF'
write GOWELCOME.STATE dismissed
exec GOHELP.ELF
EOF
vgate_file returned.txt <<'EOF'
echo recovery-returned
EOF
vgate_run recover -- --screen '$RUN_DIR/recover' --input --via-virtio \
    --script '$RUN_DIR/recover.txt' \
    --input-chords '/,l,o,s,t,return,return' --input-chords-after 'gohelp: ready' \
    --screenshot-after 'gohelp: settled after detail' \
    --input-chords2 'escape,q' --input-chords2-after 'gohelp: settled after detail' \
    --script2 '$RUN_DIR/returned.txt' --script2-after 'gohelp OK' \
    --script-expect 'recovery-returned' --timeout 90
vgate_assert recover serial-contains 'write: ok'
vgate_assert recover serial-contains 'gohelp: filter lost n='
vgate_assert recover serial-contains 'gohelp: detail Lost window usage=Find a missing window or tab'
vgate_assert recover serial-contains 'gohelp: settled after detail'
vgate_assert recover serial-contains 'gohelp: browse'
vgate_assert recover serial-contains 'gohelp OK'
vgate_assert recover serial-contains 'recovery-returned'
vgate_assert recover serial-absent 'gowelcome: ready'
vgate_assert recover share-equals GOWELCOME.STATE dismissed
