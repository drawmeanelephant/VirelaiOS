# go-fileman.spec -- GOFILES.ELF file manager over /dev/tty and the Go seat:
# navigation/preview/rename, open dispatch, host-change feed, lease-aware
# delete, manage journeys, document/comms/script opens, and drag-drop archives.
# Frame markers flush only after paint; close scripts wait for settle markers
# so teardown/screenshots cannot race the asserted frame.
# The watch leg mutates the live share only after `watch armed`; the guest
# event, not timing, is the ordering proof.
# A foreign live lease must make delete fail ErrEAGAIN and preserve bytes —
# the silent-loss control. Drag/drop uses collision alternates, never overwrite.
# exec-order: assert-proven -- runs close on script markers gated by app output.
# Setup checks GOTABWM and the helper ELFs.

vgate_name go-fileman "M74a + M81a #1761 + M125c #2588 + M124b #2581 + M124d #2583 + M134b #2760 + M149a #2806 + M155a #2929 + M155b #2930 + M155c #2931 + M155d #2932 + M167a #2989 + M167b #2992 + M167c #2993 + M160c #2994 + M192e #3250 + M193c #3255 + M193d #3256 + #3915: GOFILES navigates, previews, renames, trashes, restores, opens files, picks paths, resumes its session, opens with the right-click menu, lists the kernel mount table, spacebar-QuickLooks image, text and a PDF's page one, answers file properties with its ctime, birth, on-disk bytes and volume free facts, batch-moves and batch-deletes a marked set, and content-searches a seeded subtree within bounds, and runs the props + batch-move + search journey three times over, and toggles a thumbnail grid of cell-mosaic tiles with the focused image as a real sixel, and pins folders into FILES.FAV favorites that list with gone pins named missing, and browses a .tar in place as a read-only virtual directory with QuickLook on its members, and carries a dragged directory as a complete bounded tar into a second GOFILES window that saves it without overwrite and browses its nested files and empty directory, and routes a .vcf through the opens=text/vcard manifest row into a painted contact-card face whose email row hands off to GOMAIL's send --to — the chain leg carrying an account so the exec'd argv completes a real SMTP+TLS submit, and runs a staged .js through the Script mime dispatch to QJS.BIN — M200b #3384 — the script's print output landing on the named console sink, and chains the M224e workbook/PDF round trip: edit-save, Unicode export, zip, extract, reopen, copy, and CSV display projection"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
exec GOFILES.ELF /host/FM
EOF

vgate_file script2.txt <<'EOF'
dui
EOF

vgate_file script3.txt <<'EOF'
dui close 2
echo rx-go-fileman-ok
EOF

vgate_file script6.txt <<'EOF'
exec GOFILES.ELF /host/FM2
EOF

vgate_file script4.txt <<'EOF'
dui
EOF

vgate_file script5.txt <<'EOF'
dui close 2
echo rx-go-fileman-open-ok
EOF

vgate_file script7.txt <<'EOF'
exec GOFILES.ELF /host/FM3
EOF

vgate_file script8.txt <<'EOF'
dui close 3
dui close 2
echo rx-go-fileman-default-open-ok
EOF

vgate_file script10.txt <<'EOF'
exec GOFILES.ELF /host/FM4
EOF

vgate_file script13.txt <<'EOF'
exec GOFILES.ELF /host/FM5
EOF

vgate_file script15.txt <<'EOF'
dui close 2
echo rx-go-fileman-watch-ok
EOF

vgate_file script16.txt <<'EOF'
exec GOFILES.ELF /host/FM6 --lease-fixture=/host/FM6/NOTE.TXT
EOF

vgate_file script17.txt <<'EOF'
dui close 2
echo rx-go-fileman-lease-ok
EOF

vgate_file script18.txt <<'EOF'
exec GOFILES.ELF pick /host/FM8
EOF

vgate_file script19.txt <<'EOF'
echo rx-go-fileman-pick-ok
EOF

vgate_file script-10.txt <<'EOF'
exec GOFILES.ELF /host/FM9
EOF

vgate_file script3-10.txt <<'EOF'
dui close 3
dui close 2
echo rx-go-fileman-openwith-ok
EOF

vgate_file script11.txt <<'EOF'
dui
EOF

vgate_file script12.txt <<'EOF'
dui close 2
echo rx-go-fileman-trash-ok
EOF

vgate_file fm4.expected <<'EOF'
trash-and-restore-exact
original bytes stay intact
EOF

vgate_setup_python_archive tools/gate/spec-support/go-fileman.pyar setup-01

vgate_run 01 -- \
    --screen '$RUN_DIR/fileman-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --input-chords 'return,backspace,j,r,n,e,w,n,a,m,e,.,t,x,t,return' \
    --input-chords-after 'gofiles: ready' \
    --screenshot-after 'gofiles: renamed KNOWN.TXT -> newname.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'gofiles: renamed KNOWN.TXT -> newname.txt' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'gofiles: settled after rename' \
    --script-expect 'gofiles OK' --timeout 240

# serial: the app ran, navigated, previewed, acted
vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 01 serial-contains 'gofiles: open id='
vgate_assert 01 serial-contains 'gofiles: declare refused'
vgate_assert 01 serial-contains 'gofiles: attached'
vgate_assert 01 serial-contains 'gofiles: painted'
vgate_assert 01 serial-contains 'gofiles: ready'
vgate_assert 01 serial-contains 'gofiles: present'

vgate_assert 01 serial-contains 'dui[4]: user user rect=32,32,512,384'

vgate_assert 01 serial-contains 'gofiles: list /host/FM n=2'
vgate_assert 01 serial-contains 'gofiles: entry SUB dir'
vgate_assert 01 serial-contains 'gofiles: entry KNOWN.TXT file'
vgate_assert 01 serial-contains 'gofiles: found KNOWN.TXT'
vgate_assert 01 serial-contains 'gofiles: list icon qoi n=2'

vgate_assert 01 serial-contains 'gofiles: cd /host/FM/SUB'
vgate_assert 01 serial-contains 'gofiles: view INNER.TXT bytes='
vgate_assert 01 serial-contains 'gofiles: key return'
vgate_assert 01 serial-contains 'gofiles: key backspace'
vgate_assert 01 serial-contains 'gofiles: key j'
vgate_assert 01 serial-contains 'gofiles: view KNOWN.TXT bytes='

vgate_assert 01 serial-contains 'gofiles: renamed KNOWN.TXT -> newname.txt'
vgate_assert 01 serial-contains 'gofiles: list /host/FM n=2'
vgate_assert 01 serial-contains 'gofiles: entry newname.txt file'
vgate_assert 01 serial-contains 'gofiles: view newname.txt bytes='
vgate_assert 01 serial-contains 'gofiles: settled after rename'

vgate_assert 01 serial-contains 'gofiles: close'
vgate_assert 01 serial-contains 'gofiles OK'
vgate_assert 01 serial-contains 'rx-go-fileman-ok'

# serial: the refusals that must NOT happen
vgate_assert 01 serial-absent 'gofiles: rename refused'
vgate_assert 01 serial-absent 'gofiles: list error'
vgate_assert 01 serial-absent 'gofiles: no /dev/tty'
vgate_assert 01 serial-absent 'gofiles: attach failed'
# selection precedence: with ?1000/?1006 enabled, a plain pointer never falls through to kernel
# selection.
vgate_assert 01 serial-absent 'dui: term sel begin'
vgate_assert 01 serial-absent 'dui: term sel end'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'

# scanout: the preview pane's exact accent in the REAL framebuffer
vgate_assert 01 snapshot-archive 'fileman-screen-after' tools/gate/spec-support/go-fileman.pyar assert-01-snapshot-01

# run 02, the OPEN dispatch
vgate_run 02 -- \
    --screen '$RUN_DIR/fileman-open-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script6.txt' \
    --input-chords 'o,1' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script4.txt' \
    --script2-after 'gofiles: open with PIC.QOI type=image candidates=3' \
    --script3 '$RUN_DIR/script5.txt' \
    --script3-after 'gofiles: open launched PIC.QOI handler=GOVIEW.ELF pid=' \
    --script-expect 'rx-go-fileman-open-ok' --timeout 240

vgate_assert 02 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 02 serial-contains 'gofiles: list /host/FM2 n=2'
vgate_assert 02 serial-contains 'gofiles: entry PIC.QOI file'
vgate_assert 02 serial-contains 'gofiles: entry SONG.OGG file'

vgate_assert 02 serial-contains 'gofiles: open with PIC.QOI type=image candidates=3'
vgate_assert 02 serial-contains 'gofiles: open chose PIC.QOI type=image handler=GOVIEW.ELF'

vgate_assert 02 serial-contains 'gofiles: open launched PIC.QOI handler=GOVIEW.ELF pid='
# There is no `exec: loaded GOVIEW.ELF` line to assert — that marker belongs to the MONITOR's
# exec builtin, and a guest-initiated vi.Exec never prints it (observed: only `gofiles: open
# launched … pid=<n>` and GOVIEW's own lines).
vgate_assert 02 serial-contains 'gview: open id='
vgate_assert 02 serial-contains 'gview: loaded PIC.QOI'

vgate_assert 02 serial-absent 'gofiles: open file SONG.OGG'
vgate_assert 02 serial-absent 'gofiles: open launch refused'

vgate_assert 02 serial-contains 'rx-go-fileman-open-ok'

# the refusals that must NOT happen
vgate_assert 02 serial-absent 'gofiles: no /dev/tty'
vgate_assert 02 serial-absent 'gofiles: attach failed'
vgate_assert 02 serial-absent 'gofiles: list error'
vgate_assert 02 serial-absent 'exited status=139'

# GOFILES takes the shared default-open path
vgate_run 03 -- \
    --screen '$RUN_DIR/fileman-default-open-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script7.txt' \
    --input-chords 'space,o' \
    --input-chords-after 'gofiles: ready' \
    --script3 '$RUN_DIR/script8.txt' \
    --script3-after 'goedit: present' \
    --script-expect 'rx-go-fileman-default-open-ok' --timeout 240

vgate_assert 03 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 03 serial-contains 'gofiles: list /host/FM3 n=1'
vgate_assert 03 serial-contains 'gofiles: quicklook README.TXT kind=text lines=1'
vgate_assert 03 serial-contains 'gofiles: open file README.TXT type=text handler=GOEDIT.ELF'
vgate_assert 03 serial-contains 'gofiles: open launched README.TXT handler=GOEDIT.ELF pid='
vgate_assert 03 serial-contains 'goedit: open id='
vgate_assert 03 serial-contains 'goedit: read /host/FM3/README.TXT n=19'
vgate_assert 03 serial-contains 'goedit: present'
vgate_assert 03 serial-contains 'dui close: closed=3'
vgate_assert 03 serial-contains 'dui close: closed=2'
vgate_assert 03 serial-contains 'rx-go-fileman-default-open-ok'
vgate_assert 03 serial-absent 'gofiles: open refused README.TXT'
vgate_assert 03 serial-absent 'gofiles: open launch refused'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'

# run 04, trash then restore
vgate_run 04 -- \
    --screen '$RUN_DIR/fileman-trash-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script10.txt' \
    --input-chords 'd,y,u' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script11.txt' \
    --script2-after 'gofiles: deleted NOTE.TXT trash=' \
    --script3 '$RUN_DIR/script12.txt' \
    --script3-after 'gofiles: restored NOTE.TXT trash=' \
    --script-expect 'rx-go-fileman-trash-ok' --timeout 240

vgate_assert 04 serial-contains 'gofiles: delete arm NOTE.TXT'
vgate_assert 04 serial-contains 'gofiles: deleted NOTE.TXT trash='
vgate_assert 04 serial-contains 'gofiles: restored NOTE.TXT trash='
vgate_assert 04 serial-contains 'gofiles: list /host/FM4 n=1'
vgate_assert 04 serial-contains 'gofiles: entry NOTE.TXT file'
vgate_assert 04 serial-contains 'rx-go-fileman-trash-ok'
vgate_assert 04 share-equals FM4/NOTE.TXT fm4.expected
vgate_assert 04 share-contains RECENT/LOG.TXT '|delete|'
vgate_assert 04 share-contains RECENT/LOG.TXT '|restore|'
vgate_assert 04 serial-absent 'gofiles: delete refused NOTE.TXT rc='
vgate_assert 04 serial-absent 'gofiles: restore refused rc='
vgate_assert 04 serial-absent 'exited status=139'

# run 05, the change feed
# GOFILES in /host/FM5 with no chords typed at all: the watch is armed from the app's IDLE loop
# (first poll takes the baseline listing and prints `gofiles: watch armed`), the runner mutates
# the share macOS-side when that marker appears, and the feed must name the mutation on a later
# poll with the refreshed listing behind it.
vgate_run 05 -- \
    --screen '$RUN_DIR/fileman-watch-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script13.txt' \
    --host-write 'FM5/LATE.TXT' \
    --host-write-content 'host wrote this line mid-boot' \
    --host-write-after 'gofiles: watch armed' \
    --script3 '$RUN_DIR/script15.txt' \
    --script3-after 'gofiles: watch created LATE.TXT' \
    --script-expect 'rx-go-fileman-watch-ok' --timeout 240

vgate_assert 05 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 05 serial-contains 'gofiles: list /host/FM5 n=1'
vgate_assert 05 serial-contains 'gofiles: watch armed'
vgate_assert 05 output-contains 'HOST-WRITE: wrote FM5/LATE.TXT'
vgate_assert 05 share-contains FM5/LATE.TXT 'host wrote this line mid-boot'

vgate_assert 05 serial-contains 'gofiles: watch created LATE.TXT'
vgate_assert 05 serial-contains 'gofiles: list /host/FM5 n=2'
vgate_assert 05 serial-contains 'gofiles: entry BASE.TXT file size='
vgate_assert 05 serial-contains 'gofiles: entry LATE.TXT file size='
vgate_assert 05 serial-contains 'rx-go-fileman-watch-ok'

# The refusals that must NOT happen: the watch never fires a path-gone (the dir stays put), the
# mutation never fails, and the listing never errors.
vgate_assert 05 serial-absent 'gofiles: watch path gone'
vgate_assert 05 serial-absent 'gofiles: list error'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'

# run 06, the leased file is not deletable
vgate_run 06 -- \
    --screen '$RUN_DIR/fileman-lease-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script16.txt' \
    --input-chords 'd,y' \
    --input-chords-after 'gofiles: ready' \
    --script3 '$RUN_DIR/script17.txt' \
    --script3-after 'gofiles: delete refused NOTE.TXT rc=-11' \
    --script-expect 'rx-go-fileman-lease-ok' --timeout 240

vgate_assert 06 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 06 serial-contains 'gofiles: lease fixture /host/FM6/NOTE.TXT'
vgate_assert 06 serial-contains 'gofiles: list /host/FM6 n=1'
vgate_assert 06 serial-contains 'gofiles: entry NOTE.TXT file'

vgate_assert 06 serial-contains 'gofiles: delete arm NOTE.TXT'
vgate_assert 06 serial-contains 'gofiles: delete refused NOTE.TXT rc=-11'
vgate_assert 06 serial-contains 'rx-go-fileman-lease-ok'
vgate_assert 06 serial-absent 'gofiles: deleted NOTE.TXT'
vgate_assert 06 serial-absent 'gofiles: restore refused'
vgate_assert 06 serial-absent 'gofiles: no /dev/tty'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 serial-absent 'exited status=139'

# The load-bearing assert: NOTE.TXT still holds its exact seeded bytes — the delete never
# reached the trash, so the holder's next save cannot resurrect a file the user deleted.
vgate_assert 06 python-archive tools/gate/spec-support/go-fileman.pyar assert-06-python-01

# run 07, session SAVE on the snapshot chord
vgate_file script-07.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm SNAPSHOT.BUNDLE
wm
exec GOTABWM.ELF
EOF

vgate_file script2-07.txt <<'EOF'
dui focus 0
exec GOFILES.ELF /host/FM7
EOF

vgate_file script3-07.txt <<'EOF'
wm
dui
echo rx-go-fileman-state-save-ok
EOF

vgate_run 07 -- \
    --screen '$RUN_DIR/fileman-state-screen' \
    --via-virtio \
    --script '$RUN_DIR/script-07.txt' \
    --script2 '$RUN_DIR/script2-07.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'return,j,tab,s,ctrl-shift-s' \
    --input-chords-after 'gofiles: ready' \
    --script3 '$RUN_DIR/script3-07.txt' \
    --script3-after 'gotabwm: snapshot saved' \
    --script-expect 'rx-go-fileman-state-save-ok' --timeout 300

vgate_assert 07 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 07 serial-contains 'gotabwm: registered'
vgate_assert 07 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 07 serial-contains 'gofiles: declare accepted'
vgate_assert 07 serial-absent 'gofiles: state restored'
vgate_assert 07 serial-absent 'gofiles: state refused'
vgate_assert 07 serial-contains 'gofiles: cd /host/FM7/SUB7'
vgate_assert 07 serial-contains 'gofiles: view DEEP2.TXT'
vgate_assert 07 serial-contains 'gofiles: viewmode list'
vgate_assert 07 serial-contains 'gofiles: sort name'
vgate_assert 07 serial-contains 'gotabwm: state ask id='
vgate_assert 07 serial-contains 'gotabwm: state save id='
vgate_assert 07 serial-contains 'len=23 ver=1'
vgate_assert 07 serial-contains 'gofiles: state save /host/FM7/SUB7 sel=1 top=0 view=1 sort=1 len=23'
vgate_assert 07 serial-contains 'gotabwm: snapshot saved '
vgate_assert 07 serial-absent 'gotabwm: state drop'
vgate_assert 07 python-archive tools/gate/spec-support/go-fileman.pyar assert-07-python-01
vgate_assert 07 serial-contains 'rx-go-fileman-state-save-ok'
vgate_assert 07 serial-absent '[EXC] parking:'
vgate_assert 07 serial-absent 'exited status=139'

# run 08, the RESTORE half
vgate_file script-08.txt <<'EOF'
set GOMAXPROCS=1
vf rm SNAPSHOT.BUNDLE
wm
exec GOTABWM.ELF
EOF

vgate_file script2-08.txt <<'EOF'
dui focus 0
EOF

vgate_file script3-08.txt <<'EOF'
wm
dui
echo rx-go-fileman-state-restore-ok
EOF

vgate_run 08 -- \
    --screen '$RUN_DIR/fileman-restore-screen' \
    --via-virtio \
    --script '$RUN_DIR/script-08.txt' \
    --script2 '$RUN_DIR/script2-08.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-08.txt' \
    --script3-after 'gofiles: state restored' \
    --script-expect 'rx-go-fileman-state-restore-ok' --timeout 300

vgate_assert 08 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 08 serial-contains 'gotabwm: registered'
vgate_assert 08 serial-contains 'gotabwm: session load n=1 mode=restore'
vgate_assert 08 serial-contains 'gotabwm: session reexec n=1'
vgate_assert 08 serial-contains 'gotabwm: session exec GOFILES.ELF'
vgate_assert 08 serial-contains 'gotabwm: session live n=1'
vgate_assert 08 serial-contains 'gofiles: declare accepted'
vgate_assert 08 serial-contains 'gotabwm: state restore id='
vgate_assert 08 serial-contains 'len=23 ver=1'
vgate_assert 08 serial-contains 'gofiles: state restored /host/FM7/SUB7 sel=1 top=0 view=1 sort=1'
vgate_assert 08 serial-contains 'gofiles: list /host/FM7/SUB7 n=2'
vgate_assert 08 serial-contains 'gofiles: view DEEP2.TXT'
vgate_assert 08 serial-contains 'gofiles: ready'
vgate_assert 08 serial-absent 'gofiles: state refused'
# No fallback: the saved cwd still exists, so `state cwd` must not print.
vgate_assert 08 serial-absent 'gofiles: state cwd '
vgate_assert 08 serial-absent 'gotabwm: state drop'
vgate_assert 08 serial-contains 'rx-go-fileman-state-restore-ok'
vgate_assert 08 serial-absent '[EXC] parking:'
vgate_assert 08 serial-absent 'exited status=139'

vgate_run 09 -- \
    --screen '$RUN_DIR/fileman-pick-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script18.txt' \
    --input-chords 'P,I,C,K,M,E,.,T,X,T,return' \
    --input-chords-after 'gofiles: pick mode ' \
    --script2 '$RUN_DIR/script19.txt' \
    --script2-after 'gofiles: picked /host/FM8/PICKME.TXT' \
    --script-expect 'rx-go-fileman-pick-ok' --timeout 240

vgate_assert 09 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 09 serial-contains 'gofiles: attached'
vgate_assert 09 serial-contains 'gofiles: pick mode /host/FM8'
vgate_assert 09 serial-contains 'gofiles: repainted'
vgate_assert 09 serial-contains 'gofiles: picked /host/FM8/PICKME.TXT'
vgate_assert 09 serial-contains 'gofiles: close'
vgate_assert 09 serial-contains 'gofiles OK'
vgate_assert 09 serial-contains 'rx-go-fileman-pick-ok'
vgate_assert 09 serial-absent 'gofiles: pick cancel'
vgate_assert 09 serial-absent 'gofiles: list error'
vgate_assert 09 serial-absent '[EXC] parking:'
vgate_assert 09 serial-absent 'exited status=139'

# run 10, the right-click Open With… submenu
# GOFILES in /host/FM9 on the kernel desktop (the run 01–06 shape: no seat, window at 32,32,
# client origin y=48, SGR cell 8x16).
vgate_run 10 -- \
    --screen '$RUN_DIR/fileman-openwith-screen' \
    --via-virtio \
    --script '$RUN_DIR/script-10.txt' \
    --pointer-virtio '40,88,rc;68,104,c;172,120,c' \
    --pointer-virtio-after 'gofiles: ready' \
    --script3 '$RUN_DIR/script3-10.txt' \
    --script3-after 'gofiles: open launched NOTES.TXT handler=GOEDIT.ELF pid=' \
    --script-expect 'rx-go-fileman-openwith-ok' --timeout 300

vgate_assert 10 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 10 serial-contains 'gofiles: list /host/FM9 n=1'
vgate_assert 10 serial-contains 'gofiles: entry NOTES.TXT file'

vgate_assert 10 serial-contains 'gofiles: mouse b=2'
vgate_assert 10 serial-contains 'gofiles: menu NOTES.TXT mime=text/plain apps=4'

vgate_assert 10 serial-contains 'gofiles: menu openwith NOTES.TXT mime=text/plain candidates=4'

vgate_assert 10 serial-contains 'gofiles: open chose NOTES.TXT type=text handler=GOEDIT.ELF'
vgate_assert 10 serial-contains 'gofiles: open launched NOTES.TXT handler=GOEDIT.ELF pid='
vgate_assert 10 serial-contains 'goedit: open id='
vgate_assert 10 serial-contains 'goedit: read /host/FM9/NOTES.TXT n=13'

vgate_assert 10 serial-contains 'dui close: closed=3'
vgate_assert 10 serial-contains 'dui close: closed=2'
vgate_assert 10 serial-contains 'rx-go-fileman-openwith-ok'

# The refusals that must NOT happen: no launch refusal, no dismiss after the pick (a `menu
# closed` would mean a press missed the plate), and the menu must not fall through to the list
# underneath.
vgate_assert 10 serial-absent 'gofiles: open launch refused'
vgate_assert 10 serial-absent 'gofiles: menu closed'
vgate_assert 10 serial-absent 'gofiles: open file NOTES.TXT'
vgate_assert 10 serial-absent '[EXC] parking:'
vgate_assert 10 serial-absent 'exited status=139'

# run 11: the empty listing's shared empty state
vgate_file script-11.txt <<'EOS'
exec GOFILES.ELF /host/FME
EOS

vgate_file script2-11.txt <<'EOS'
dui close 2
echo rx-go-fileman-empty-ok
EOS

vgate_setup_python_archive tools/gate/spec-support/go-fileman.pyar setup-02

vgate_run 11 -- \
    --screen '$RUN_DIR/fileman-empty-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script-11.txt' \
    --screenshot-after 'gofiles: empty /host/FME' \
    --script2 '$RUN_DIR/script2-11.txt' \
    --script2-after 'gofiles: empty /host/FME' \
    --script-expect 'rx-go-fileman-empty-ok' --timeout 240

vgate_assert 11 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 11 serial-contains 'gofiles: list /host/FME n=0'
vgate_assert 11 serial-contains 'gofiles: empty /host/FME'
vgate_assert 11 serial-contains 'gofiles: ready'
vgate_assert 11 serial-contains 'rx-go-fileman-empty-ok'
vgate_assert 11 serial-absent 'gofiles: list error'
vgate_assert 11 serial-absent '[EXC] parking:'
vgate_assert 11 serial-absent 'exited status=139'

vgate_assert 11 snapshot-archive 'fileman-empty-screen-after' tools/gate/spec-support/go-fileman.pyar assert-11-snapshot-01

# run 12: rename conflict -> banner -> Replace/Cancel
vgate_file script-12.txt <<'EOS'
exec GOFILES.ELF /host/FMR
EOS

vgate_file script2-12.txt <<'EOS'
dui close 2
echo rx-go-fileman-banner-ok
EOS

vgate_setup_python_archive tools/gate/spec-support/go-fileman.pyar setup-03

vgate_run 12 -- \
    --screen '$RUN_DIR/fileman-banner-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script-12.txt' \
    --input-chords 'j,r,k,n,o,w,n,.,t,x,t,return,1,r,k,n,o,w,n,.,t,x,t,return,2' \
    --input-chords-after 'gofiles: ready' \
    --screenshot-after 'gofiles: banner rename known.txt exists' \
    --script2 '$RUN_DIR/script2-12.txt' \
    --script2-after 'gofiles: banner act cancel' \
    --script-expect 'rx-go-fileman-banner-ok' --timeout 240

vgate_assert 12 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 12 serial-contains 'gofiles: list /host/FMR n=3'
vgate_assert 12 serial-contains 'gofiles: rename refused other.txt -> known.txt exists'
vgate_assert 12 serial-contains 'gofiles: banner rename known.txt exists'
vgate_assert 12 serial-contains 'gofiles: banner act replace known.txt'
vgate_assert 12 serial-contains 'gofiles: renamed other.txt -> known.txt'
vgate_assert 12 serial-contains 'gofiles: rename refused third.txt -> known.txt exists'
vgate_assert 12 serial-contains 'gofiles: banner act cancel'
vgate_assert 12 serial-contains 'gofiles: entry third.txt file'
vgate_assert 12 serial-contains 'rx-go-fileman-banner-ok'
vgate_assert 12 serial-absent 'gofiles: renamed third.txt'
vgate_assert 12 serial-absent '[EXC] parking:'
vgate_assert 12 serial-absent 'exited status=139'

vgate_assert 12 snapshot-archive 'fileman-banner-screen-after' tools/gate/spec-support/go-fileman.pyar assert-12-snapshot-01

# run 13: exec refusal -> banner
vgate_file script-13.txt <<'EOS'
exec GOFILES.ELF /host/FMX
EOS

vgate_file script2-13.txt <<'EOS'
dui close 2
echo rx-go-fileman-execrefusal-ok
EOS

vgate_setup_python_archive tools/gate/spec-support/go-fileman.pyar setup-04

# Keyboard traversal after the right-click keeps the leg about refusal behavior, not plate
# geometry; the NOTES.TXT row geometry is (40,88).
vgate_run 13 -- \
    --screen '$RUN_DIR/fileman-execrefusal-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script-13.txt' \
    --pointer-virtio '40,88,rc' \
    --pointer-virtio-after 'gofiles: ready' \
    --input-chords 'down,right,down,down,down,return,escape' \
    --input-chords-after 'gofiles: menu NOTES.TXT mime=text/plain' \
    --script2 '$RUN_DIR/script2-13.txt' \
    --script2-after 'gofiles: banner act dismiss' \
    --script-expect 'rx-go-fileman-execrefusal-ok' --timeout 300

vgate_assert 13 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 13 serial-contains 'gofiles: list /host/FMX n=1'
vgate_assert 13 serial-contains 'gofiles: mouse b=2'
vgate_assert 13 serial-contains 'gofiles: menu NOTES.TXT mime=text/plain apps=4'
vgate_assert 13 serial-contains 'gofiles: menu openwith NOTES.TXT mime=text/plain candidates=4'
vgate_assert 13 serial-contains 'gofiles: open chose NOTES.TXT type=text handler=MISSING.ELF'
vgate_assert 13 serial-contains 'gofiles: open launch refused NOTES.TXT handler=MISSING.ELF'
vgate_assert 13 serial-contains 'gofiles: banner exec MISSING.ELF refused:'
vgate_assert 13 serial-contains 'gofiles: banner act dismiss'
vgate_assert 13 serial-contains 'rx-go-fileman-execrefusal-ok'
vgate_assert 13 serial-absent 'gofiles: open launched NOTES.TXT handler=MISSING.ELF'
vgate_assert 13 serial-absent '[EXC] parking:'
vgate_assert 13 serial-absent 'exited status=139'

# run 14: the '?' chord-hint overlay
vgate_file script-14.txt <<'EOFX'
exec GOFILES.ELF /host/FM
EOFX

vgate_file script3-14.txt <<'EOFX'
dui close 2
echo rx-go-fileman-hints-ok
EOFX

vgate_run 14 -- \
    --screen '$RUN_DIR/fileman-screen-14' \
    --input --via-virtio \
    --script '$RUN_DIR/script-14.txt' \
    --input-chords '?,escape,q' \
    --input-chords-after 'gofiles: ready' \
    --script-expect 'gofiles OK' --timeout 240

vgate_assert 14 serial-contains 'gofiles: ready'
vgate_assert 14 serial-contains 'gofiles: hints n=59'
vgate_assert 14 serial-contains 'gofiles: hints row ctrl+shift+p summon the command palette'
vgate_assert 14 serial-contains 'gofiles: hints row ctrl+shift+c copy the terminal selection'
vgate_assert 14 serial-contains 'gofiles: hints row ctrl+shift+k clear the terminal scrollback'
vgate_assert 14 serial-contains 'gofiles: hints close'
vgate_assert 14 serial-contains 'gofiles OK'
vgate_assert 14 serial-absent '[EXC] parking:'
vgate_assert 14 serial-absent 'exited status=139'

# run 15: the mount table + pins
vgate_file script-15.txt <<'EOFM'
exec GOFILES.ELF /host/FM
EOFM

vgate_file script2-15.txt <<'EOFM'
echo rx-go-fileman-mounts-ok
EOFM

vgate_file fav15.expected <<'EOFM'
/host/FM
/host/GONE
/host/FM/SUB
EOFM

vgate_run 15 -- \
    --screen '$RUN_DIR/fileman-screen-15' \
    --input --via-virtio \
    --script '$RUN_DIR/script-15.txt' \
    --input-chords 'f,return,b,v,j,return,j,j,return,q' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-15.txt' \
    --script2-after 'gofiles: close' \
    --script-expect 'rx-go-fileman-mounts-ok' --timeout 240

vgate_assert 15 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 15 serial-contains 'gofiles: favs loaded n=2 bad=0'
vgate_assert 15 serial-contains 'gofiles: cd (favorites)'
vgate_assert 15 serial-contains 'gofiles: favs n=2 missing=1'
vgate_assert 15 serial-contains 'gofiles: entry GONE missing'
vgate_assert 15 serial-contains 'gofiles: fav /host/GONE missing'
vgate_assert 15 serial-contains 'gofiles: cd /host/FM'
vgate_assert 15 serial-contains 'gofiles: fav add /host/FM/SUB n=3'
vgate_assert 15 share-equals FILES.FAV fav15.expected
vgate_assert 15 serial-contains 'gofiles: cd /'
vgate_assert 15 serial-contains 'gofiles: list / n=7'
vgate_assert 15 serial-contains 'gofiles: entry host dir'
vgate_assert 15 serial-contains 'gofiles: entry disk dir'
vgate_assert 15 serial-contains 'gofiles: entry usb file'
vgate_assert 15 serial-contains 'gofiles: entry usb1 dir'
vgate_assert 15 serial-contains 'gofiles: entry usb4 dir'
vgate_assert 15 serial-contains 'gofiles: volume host mounted rw'
vgate_assert 15 serial-contains 'gofiles: volume disk not_mounted'
vgate_assert 15 serial-contains 'gofiles: volume usb not_mounted'
vgate_assert 15 serial-contains 'gofiles: volume usb4 not_mounted'
vgate_assert 15 serial-contains 'gofiles: volume refused disk not_mounted'
vgate_assert 15 serial-contains 'gofiles: volume refused usb1 not_mounted'
vgate_assert 15 serial-contains 'gofiles: close'
vgate_assert 15 serial-contains 'gofiles OK'
vgate_assert 15 serial-absent '[EXC] parking:'
vgate_assert 15 serial-absent 'exited status=139'

# runs 16/17: the spacebar QuickLook pane
vgate_file script-16.txt <<'EOFQ'
exec GOFILES.ELF /host/FMQ
EOFQ

vgate_file script2-16.txt <<'EOFQ'
dui close 2
echo rx-go-fileman-quicklook-ok
EOFQ

vgate_file script-17.txt <<'EOFQ'
exec GOFILES.ELF /host/FMQ
EOFQ

vgate_file script2-17.txt <<'EOFQ'
dui close 2
echo rx-go-fileman-quicklook-text-ok
EOFQ

vgate_setup_python_archive tools/gate/spec-support/go-fileman.pyar setup-05

# End on `gofiles OK`, not the script echo: close markers trail `dui close 2`, and echo-first
# raced teardown.
vgate_run 16 -- \
    --screen '$RUN_DIR/fileman-quicklook-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script-16.txt' \
    --input-chords 'space,=,h,escape,t' \
    --input-chords-after 'gofiles: ready' \
    --screenshot-after 'gofiles: grid tiles decoded=1' \
    --script2 '$RUN_DIR/script2-16.txt' \
    --script2-after 'gofiles: grid tiles decoded=1' \
    --script-expect 'gofiles OK' --timeout 240

vgate_assert 16 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 16 serial-contains 'gofiles: list /host/FMQ n=3'
vgate_assert 16 serial-contains 'gofiles: entry LOOK.QOI file'
vgate_assert 16 serial-contains 'gofiles: entry SAMPLE.TAR file'
vgate_assert 16 serial-contains 'gofiles: entry WORDS.TXT file'
vgate_assert 16 serial-contains 'gofiles: list icon qoi n=2'
vgate_assert 16 serial-contains 'gofiles: quicklook LOOK.QOI kind=image 16x16 thumb=64x64'
vgate_assert 16 serial-contains 'gofiles: quicklook LOOK.QOI zoom=2x pan=16,32 view=96x64'
vgate_assert 16 serial-contains 'gofiles: quicklook LOOK.QOI zoom=2x pan=8,32 view=96x64'
vgate_assert 16 serial-contains 'gofiles: quicklook close'

vgate_assert 16 serial-contains 'gofiles: grid on cols=2 rows=3'
vgate_assert 16 serial-contains 'gofiles: grid focus LOOK.QOI thumb=64x64'
vgate_assert 16 serial-contains 'gofiles: grid tiles decoded=1 failed=0'
vgate_assert 16 serial-contains 'gofiles: grid icons n=1'

vgate_assert 16 serial-contains 'gofiles: close'
vgate_assert 16 serial-contains 'gofiles OK'
vgate_assert 16 serial-contains 'rx-go-fileman-quicklook-ok'
vgate_assert 16 serial-absent '[EXC] parking:'
vgate_assert 16 serial-absent 'exited status=139'

vgate_assert 16 snapshot-archive 'fileman-quicklook-screen-after' tools/gate/spec-support/go-fileman.pyar assert-16-snapshot-01

# Same `gofiles OK` teardown barrier as run 16 (the echo raced the app's exit markers).
vgate_run 17 -- \
    --screen '$RUN_DIR/fileman-quicklook-text' \
    --input --via-virtio \
    --script '$RUN_DIR/script-17.txt' \
    --input-chords 'j,j,space,space,k,return,j,space,space,d,h' \
    --input-chords-after 'gofiles: ready' \
    --screenshot-after 'gofiles: quicklook WORDS.TXT kind=text' \
    --pointer-virtio '120,120,w+2' \
    --pointer-virtio-after 'gofiles: cd /host/FMQ' \
    --script2 '$RUN_DIR/script2-17.txt' \
    --script2-after 'gofiles: cd /host/FMQ' \
    --script2-delay 6 \
    --script-expect 'gofiles OK' --timeout 240

vgate_assert 17 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 17 serial-contains 'gofiles: list /host/FMQ n=3'
vgate_assert 17 serial-contains 'gofiles: entry SAMPLE.TAR file'
vgate_assert 17 serial-contains 'gofiles: view WORDS.TXT bytes='
vgate_assert 17 serial-contains 'gofiles: quicklook WORDS.TXT kind=text lines=40'
vgate_assert 17 serial-contains 'gofiles: quicklook close'

vgate_assert 17 serial-contains 'gofiles: tar open SAMPLE.TAR entries=3'
vgate_assert 17 serial-contains 'gofiles: list /host/FMQ/SAMPLE.TAR/ n=3'
vgate_assert 17 serial-contains 'gofiles: entry DEEP dir'
vgate_assert 17 serial-contains 'gofiles: entry INNER.TXT file'
vgate_assert 17 serial-contains 'gofiles: quicklook INNER.TXT kind=text'
vgate_assert 17 serial-contains 'gofiles: tar read-only delete'
vgate_assert 17 serial-contains 'gofiles: tar close SAMPLE.TAR'
vgate_assert 17 serial-contains 'gofiles: cd /host/FMQ'

vgate_assert 17 python-archive tools/gate/spec-support/go-fileman.pyar assert-17-python-01

vgate_assert 17 serial-contains 'gofiles: close'
vgate_assert 17 serial-contains 'gofiles OK'
vgate_assert 17 serial-contains 'rx-go-fileman-quicklook-text-ok'
vgate_assert 17 serial-absent '[EXC] parking:'
vgate_assert 17 serial-absent 'exited status=139'

vgate_assert 17 snapshot-archive 'fileman-quicklook-text-after' tools/gate/spec-support/go-fileman.pyar assert-17-snapshot-01

# run 18: the `i` properties card
# The run's whole point is the marker's mtime= — the host stages FMP/PROPS.TXT at a pinned epoch
# and the stat wire must carry that exact second through, or the marker cannot match.
vgate_file script-18.txt <<'EOFR'
exec GOFILES.ELF /host/FMP
EOFR

vgate_file script2-18.txt <<'EOFR'
dui close 2
echo rx-go-fileman-props-ok
EOFR

vgate_setup_python_archive tools/gate/spec-support/go-fileman.pyar setup-06

vgate_run 18 -- \
    --screen '$RUN_DIR/fileman-props-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script-18.txt' \
    --input-chords 'i,escape' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-18.txt' \
    --script2-after 'files: props close' \
    --script-expect 'rx-go-fileman-props-ok' --timeout 240

vgate_assert 18 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 18 serial-contains 'gofiles: list /host/FMP n=1'
vgate_assert 18 serial-contains 'gofiles: entry PROPS.TXT file'
# The open receipt: the staged epoch second, the stat wire's ctime, the op-15 allocated bytes,
# the slot-37 free space, the 512-byte sniff's "text", and the share's mount row.
# ctime/alloc/free cannot be pinned — the python assert holds the marker's numbers against the
# host's own stat of the staged file (ctime exactly, alloc positive, free numeric).
vgate_assert 18 serial-contains 'files: props /host/FMP/PROPS.TXT mtime=1700000000 ctime='
vgate_assert 18 python-archive tools/gate/spec-support/go-fileman.pyar assert-18-python-01
vgate_assert 18 serial-contains 'files: props close'
vgate_assert 18 serial-contains 'rx-go-fileman-props-ok'
vgate_assert 18 serial-absent '[EXC] parking:'
vgate_assert 18 serial-absent 'exited status=139'

# run 19: marks + batch move and batch delete
vgate_file script-19.txt <<'EOFB'
exec GOFILES.ELF /host/FMB
EOFB

vgate_file script2-19.txt <<'EOFB'
dui close 2
echo rx-go-fileman-batch-ok
EOFB

vgate_setup_python_archive tools/gate/spec-support/go-fileman.pyar setup-07

# Teardown is script2's dui close, not a trailing 'q': an in-flight quit raced the rx echo and
# flaked the leg (observed 2026-10-21, M155c fixup).
vgate_run 19 -- \
    --screen '$RUN_DIR/fileman-batch-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script-19.txt' \
    --input-chords 'j,m,j,m,j,m,x,k,k,k,return,p,backspace,j,m,j,m,d,y' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-19.txt' \
    --script2-after 'files: batch done n=2' \
    --script-expect 'gofiles OK' --timeout 240

vgate_assert 19 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 19 serial-contains 'gofiles: list /host/FMB n=6'
vgate_assert 19 serial-contains 'gofiles: entry INTO dir'

vgate_assert 19 serial-contains 'files: mark A1.TXT n=1'
vgate_assert 19 serial-contains 'files: mark A2.TXT n=2'
vgate_assert 19 serial-contains 'files: mark A3.TXT n=3'
vgate_assert 19 serial-contains 'gofiles: clip cut set n=3'

vgate_assert 19 serial-contains 'gofiles: cd /host/FMB/INTO'
vgate_assert 19 serial-contains 'gofiles: empty /host/FMB/INTO'
vgate_assert 19 serial-contains 'files: batch start move n=3'
vgate_assert 19 serial-contains 'gofiles: pasted A1.TXT'
vgate_assert 19 serial-contains 'files: batch move 1/3 A1.TXT'
vgate_assert 19 serial-contains 'files: batch move 2/3 A2.TXT'
vgate_assert 19 serial-contains 'files: batch move 3/3 A3.TXT'
vgate_assert 19 serial-contains 'files: batch done n=3'
vgate_assert 19 serial-contains 'gofiles: list /host/FMB/INTO n=3'

# No Go seat on the kernel desktop: each batch named the refused progress post once — the report
# was attempted, never assumed.
vgate_assert 19 serial-count 'files: batch progress refused' 2

vgate_assert 19 serial-contains 'gofiles: list /host/FMB n=3'
vgate_assert 19 serial-contains 'files: mark B1.TXT n=1'
vgate_assert 19 serial-contains 'files: mark B2.TXT n=2'
vgate_assert 19 serial-contains 'gofiles: delete arm n=2'
vgate_assert 19 serial-contains 'files: batch start delete n=2'
vgate_assert 19 serial-contains 'gofiles: deleted B1.TXT trash='
vgate_assert 19 serial-contains 'gofiles: deleted B2.TXT trash='
vgate_assert 19 serial-contains 'files: batch delete 1/2 B1.TXT'
vgate_assert 19 serial-contains 'files: batch delete 2/2 B2.TXT'
vgate_assert 19 serial-contains 'files: batch done n=2'
vgate_assert 19 serial-contains 'gofiles: list /host/FMB n=1'

vgate_assert 19 serial-contains 'gofiles: close'
vgate_assert 19 serial-contains 'gofiles OK'
vgate_assert 19 serial-contains 'rx-go-fileman-batch-ok'
vgate_assert 19 serial-absent 'files: batch stop'
vgate_assert 19 serial-absent 'files: batch refused'
vgate_assert 19 serial-absent '[EXC] parking:'
vgate_assert 19 serial-absent 'exited status=139'

vgate_assert 19 python-archive tools/gate/spec-support/go-fileman.pyar assert-19-python-01

# run 20: bounded content search
vgate_file script-20.txt <<'EOFS'
exec GOFILES.ELF /host/FMS
EOFS

vgate_file script2-20.txt <<'EOFS'
dui close 2
echo rx-go-fileman-search-ok
EOFS

vgate_setup_python_archive tools/gate/spec-support/go-fileman.pyar setup-08

vgate_run 20 -- \
    --screen '$RUN_DIR/fileman-search-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script-20.txt' \
    --input-chords '/,i,n,v,o,i,c,e,return,escape,return,/,i,n,v,o,i,c,e,return' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-20.txt' \
    --script2-after 'files: search refused binary' \
    --script-expect 'gofiles OK' --timeout 240

vgate_assert 20 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 20 serial-contains 'gofiles: list /host/FMS n=3'

vgate_assert 20 serial-contains 'files: search hits=2 scanned=2 skipped=2'
vgate_assert 20 serial-contains 'files: search hit /host/FMS/NOTE.TXT:2'
vgate_assert 20 serial-contains 'files: search hit /host/FMS/DEEP/INVOICE.TXT:2'
vgate_assert 20 serial-contains 'files: search close'

vgate_assert 20 serial-contains 'gofiles: cd /host/FMS/BINALL'
vgate_assert 20 serial-contains 'gofiles: list /host/FMS/BINALL n=2'
vgate_assert 20 serial-contains 'files: search refused binary'

vgate_assert 20 serial-contains 'gofiles: close'
vgate_assert 20 serial-contains 'gofiles OK'
vgate_assert 20 serial-contains 'rx-go-fileman-search-ok'
vgate_assert 20 serial-absent 'files: search refused root'
vgate_assert 20 serial-absent 'files: search hits=0'
vgate_assert 20 serial-absent '[EXC] parking:'
vgate_assert 20 serial-absent 'exited status=139'

# runs d1-d3: the manage journey, K=3
# Teardown is run 03's shape: script2 waits on 'goedit: present', then closes the editor and the
# manager — no trailing 'q' to race the echo.
vgate_file script-d1.txt <<'EOFD'
exec GOFILES.ELF /host/FMD1
EOFD

vgate_file script-d2.txt <<'EOFD'
exec GOFILES.ELF /host/FMD2
EOFD

vgate_file script-d3.txt <<'EOFD'
exec GOFILES.ELF /host/FMD3
EOFD

vgate_file script2-journey.txt <<'EOFD'
dui close 3
dui close 2
echo rx-go-fileman-journey-ok
EOFD

vgate_setup_python_archive tools/gate/spec-support/go-fileman.pyar setup-09

vgate_run d1 -- \
    --screen '$RUN_DIR/fileman-d1-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script-d1.txt' \
    --input-chords 'j,j,i,escape,k,m,j,m,j,m,x,k,k,k,return,p,/,z,e,p,h,y,r,return,return' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-journey.txt' \
    --script2-after 'goedit: present' \
    --script-expect 'gofiles OK' --timeout 240

vgate_assert d1 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert d1 serial-contains 'gofiles: list /host/FMD1 n=4'
vgate_assert d1 serial-contains 'gofiles: entry INTO dir'

vgate_assert d1 serial-contains 'files: props /host/FMD1/M2.TXT mtime=1700000000 ctime='
vgate_assert d1 serial-contains 'files: props close'

vgate_assert d1 serial-contains 'files: mark M1.TXT n=1'
vgate_assert d1 serial-contains 'files: mark M2.TXT n=2'
vgate_assert d1 serial-contains 'files: mark M3.TXT n=3'
vgate_assert d1 serial-contains 'gofiles: clip cut set n=3'
vgate_assert d1 serial-contains 'gofiles: cd /host/FMD1/INTO'
vgate_assert d1 serial-contains 'gofiles: empty /host/FMD1/INTO'
vgate_assert d1 serial-contains 'files: batch start move n=3'
vgate_assert d1 serial-contains 'gofiles: pasted M1.TXT'
vgate_assert d1 serial-contains 'files: batch move 1/3 M1.TXT'
vgate_assert d1 serial-contains 'files: batch move 2/3 M2.TXT'
vgate_assert d1 serial-contains 'files: batch move 3/3 M3.TXT'
vgate_assert d1 serial-contains 'files: batch done n=3'
vgate_assert d1 serial-count 'files: batch progress refused' 1
vgate_assert d1 serial-contains 'gofiles: list /host/FMD1/INTO n=3'

vgate_assert d1 serial-contains 'files: search hits=1 scanned=3 skipped=0'
vgate_assert d1 serial-contains 'files: search hit /host/FMD1/INTO/M2.TXT:2'
vgate_assert d1 serial-contains 'gofiles: open file M2.TXT type=text handler=GOEDIT.ELF'
vgate_assert d1 serial-contains 'gofiles: open launched M2.TXT handler=GOEDIT.ELF pid='
vgate_assert d1 serial-contains 'goedit: open id='
vgate_assert d1 serial-contains 'goedit: read /host/FMD1/INTO/M2.TXT n='
vgate_assert d1 serial-contains 'goedit: present'

vgate_assert d1 serial-contains 'dui close: closed=3'
vgate_assert d1 serial-contains 'dui close: closed=2'
vgate_assert d1 serial-contains 'gofiles: close'
vgate_assert d1 serial-contains 'gofiles OK'
vgate_assert d1 serial-contains 'rx-go-fileman-journey-ok'
vgate_assert d1 serial-absent 'files: batch stop'
vgate_assert d1 serial-absent 'files: batch refused'
vgate_assert d1 serial-absent 'files: search refused'
vgate_assert d1 serial-absent 'gofiles: open refused M2.TXT'
vgate_assert d1 serial-absent '[EXC] parking:'
vgate_assert d1 serial-absent 'exited status=139'

vgate_assert d1 python-archive tools/gate/spec-support/go-fileman.pyar assert-d1-python-01

vgate_run d2 -- \
    --screen '$RUN_DIR/fileman-d2-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script-d2.txt' \
    --input-chords 'j,j,i,escape,k,m,j,m,j,m,x,k,k,k,return,p,/,z,e,p,h,y,r,return,return' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-journey.txt' \
    --script2-after 'goedit: present' \
    --script-expect 'gofiles OK' --timeout 240

vgate_assert d2 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert d2 serial-contains 'gofiles: list /host/FMD2 n=4'
vgate_assert d2 serial-contains 'gofiles: entry INTO dir'

vgate_assert d2 serial-contains 'files: props /host/FMD2/M2.TXT mtime=1700000000 ctime='
vgate_assert d2 serial-contains 'files: props close'

vgate_assert d2 serial-contains 'files: mark M1.TXT n=1'
vgate_assert d2 serial-contains 'files: mark M2.TXT n=2'
vgate_assert d2 serial-contains 'files: mark M3.TXT n=3'
vgate_assert d2 serial-contains 'gofiles: clip cut set n=3'
vgate_assert d2 serial-contains 'gofiles: cd /host/FMD2/INTO'
vgate_assert d2 serial-contains 'gofiles: empty /host/FMD2/INTO'
vgate_assert d2 serial-contains 'files: batch start move n=3'
vgate_assert d2 serial-contains 'gofiles: pasted M1.TXT'
vgate_assert d2 serial-contains 'files: batch move 1/3 M1.TXT'
vgate_assert d2 serial-contains 'files: batch move 2/3 M2.TXT'
vgate_assert d2 serial-contains 'files: batch move 3/3 M3.TXT'
vgate_assert d2 serial-contains 'files: batch done n=3'
vgate_assert d2 serial-count 'files: batch progress refused' 1
vgate_assert d2 serial-contains 'gofiles: list /host/FMD2/INTO n=3'

vgate_assert d2 serial-contains 'files: search hits=1 scanned=3 skipped=0'
vgate_assert d2 serial-contains 'files: search hit /host/FMD2/INTO/M2.TXT:2'
vgate_assert d2 serial-contains 'gofiles: open file M2.TXT type=text handler=GOEDIT.ELF'
vgate_assert d2 serial-contains 'gofiles: open launched M2.TXT handler=GOEDIT.ELF pid='
vgate_assert d2 serial-contains 'goedit: open id='
vgate_assert d2 serial-contains 'goedit: read /host/FMD2/INTO/M2.TXT n='
vgate_assert d2 serial-contains 'goedit: present'

vgate_assert d2 serial-contains 'dui close: closed=3'
vgate_assert d2 serial-contains 'dui close: closed=2'
vgate_assert d2 serial-contains 'gofiles: close'
vgate_assert d2 serial-contains 'gofiles OK'
vgate_assert d2 serial-contains 'rx-go-fileman-journey-ok'
vgate_assert d2 serial-absent 'files: batch stop'
vgate_assert d2 serial-absent 'files: batch refused'
vgate_assert d2 serial-absent 'files: search refused'
vgate_assert d2 serial-absent 'gofiles: open refused M2.TXT'
vgate_assert d2 serial-absent '[EXC] parking:'
vgate_assert d2 serial-absent 'exited status=139'

vgate_assert d2 python-archive tools/gate/spec-support/go-fileman.pyar assert-d2-python-01

vgate_run d3 -- \
    --screen '$RUN_DIR/fileman-d3-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script-d3.txt' \
    --input-chords 'j,j,i,escape,k,m,j,m,j,m,x,k,k,k,return,p,/,z,e,p,h,y,r,return,return' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-journey.txt' \
    --script2-after 'goedit: present' \
    --script-expect 'gofiles OK' --timeout 240

vgate_assert d3 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert d3 serial-contains 'gofiles: list /host/FMD3 n=4'
vgate_assert d3 serial-contains 'gofiles: entry INTO dir'

vgate_assert d3 serial-contains 'files: props /host/FMD3/M2.TXT mtime=1700000000 ctime='
vgate_assert d3 serial-contains 'files: props close'

vgate_assert d3 serial-contains 'files: mark M1.TXT n=1'
vgate_assert d3 serial-contains 'files: mark M2.TXT n=2'
vgate_assert d3 serial-contains 'files: mark M3.TXT n=3'
vgate_assert d3 serial-contains 'gofiles: clip cut set n=3'
vgate_assert d3 serial-contains 'gofiles: cd /host/FMD3/INTO'
vgate_assert d3 serial-contains 'gofiles: empty /host/FMD3/INTO'
vgate_assert d3 serial-contains 'files: batch start move n=3'
vgate_assert d3 serial-contains 'gofiles: pasted M1.TXT'
vgate_assert d3 serial-contains 'files: batch move 1/3 M1.TXT'
vgate_assert d3 serial-contains 'files: batch move 2/3 M2.TXT'
vgate_assert d3 serial-contains 'files: batch move 3/3 M3.TXT'
vgate_assert d3 serial-contains 'files: batch done n=3'
vgate_assert d3 serial-count 'files: batch progress refused' 1
vgate_assert d3 serial-contains 'gofiles: list /host/FMD3/INTO n=3'

vgate_assert d3 serial-contains 'files: search hits=1 scanned=3 skipped=0'
vgate_assert d3 serial-contains 'files: search hit /host/FMD3/INTO/M2.TXT:2'
vgate_assert d3 serial-contains 'gofiles: open file M2.TXT type=text handler=GOEDIT.ELF'
vgate_assert d3 serial-contains 'gofiles: open launched M2.TXT handler=GOEDIT.ELF pid='
vgate_assert d3 serial-contains 'goedit: open id='
vgate_assert d3 serial-contains 'goedit: read /host/FMD3/INTO/M2.TXT n='
vgate_assert d3 serial-contains 'goedit: present'

vgate_assert d3 serial-contains 'dui close: closed=3'
vgate_assert d3 serial-contains 'dui close: closed=2'
vgate_assert d3 serial-contains 'gofiles: close'
vgate_assert d3 serial-contains 'gofiles OK'
vgate_assert d3 serial-contains 'rx-go-fileman-journey-ok'
vgate_assert d3 serial-absent 'files: batch stop'
vgate_assert d3 serial-absent 'files: batch refused'
vgate_assert d3 serial-absent 'files: search refused'
vgate_assert d3 serial-absent 'gofiles: open refused M2.TXT'
vgate_assert d3 serial-absent '[EXC] parking:'
vgate_assert d3 serial-absent 'exited status=139'

vgate_assert d3 python-archive tools/gate/spec-support/go-fileman.pyar assert-d3-python-01

vgate_setup_python_archive tools/gate/spec-support/go-fileman.pyar setup-10

vgate_file script-21.txt <<'EOF'
exec GOFILES.ELF /host/FMV
EOF

vgate_file script2-21.txt <<'EOF'
dui focus 3
EOF

vgate_file script3-21.txt <<'EOF'
dui close 3
dui close 2
echo rx-go-fileman-contact-ok
EOF

vgate_run 21 -- \
    --screen '$RUN_DIR/fileman-contact-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script-21.txt' \
    --pointer-virtio '40,88,rc;68,104,c;172,136,c' \
    --pointer-virtio-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-21.txt' \
    --script2-after 'gofiles: contact done cards=1' \
    --input-chords 'return' \
    --input-chords-after 'dui focus: focused=3' \
    --script3 '$RUN_DIR/script3-21.txt' \
    --script3-after 'gomail: closed' \
    --script-expect 'rx-go-fileman-contact-ok' --timeout 300

vgate_assert 21 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 21 serial-contains 'gofiles: list /host/FMV n=1'
vgate_assert 21 serial-contains 'gofiles: entry CONTACT.VCF file'

vgate_assert 21 serial-contains 'gofiles: menu CONTACT.VCF mime=text/vcard apps=5'
vgate_assert 21 serial-contains 'gofiles: menu openwith CONTACT.VCF mime=text/vcard candidates=5'

vgate_assert 21 serial-contains 'gofiles: open chose CONTACT.VCF type=text handler=GOFILES.ELF'
vgate_assert 21 serial-contains 'gofiles: open launched CONTACT.VCF handler=GOFILES.ELF pid='
vgate_assert 21 serial-contains 'gofiles: list /host/FMV n=1'

vgate_assert 21 serial-contains 'gofiles: quicklook CONTACT.VCF kind=contact'
vgate_assert 21 serial-contains 'gofiles: contact fn=Grace Hopper'
vgate_assert 21 serial-contains 'gofiles: contact org=Cognition'
vgate_assert 21 serial-contains 'gofiles: contact tel=+1-555-0100'
vgate_assert 21 serial-contains 'gofiles: contact email=grace@example.com'
vgate_assert 21 serial-contains 'gofiles: contact also=N=1'
vgate_assert 21 serial-contains 'gofiles: contact done cards=1'

# The mail hand-off: Enter on the highlighted email row names the exec line, the launch outcome
# follows, and GOMAIL's own receipt prints — no GOMAIL.TXT staged, so 'account missing host' is
# the honest answer. ('exec: loaded' is the console's own marker; an in-app launch never earns
# one — the gomail: pair IS the exec's evidence.)
vgate_assert 21 serial-contains 'gofiles: contact mail grace@example.com handler=GOMAIL.ELF'
vgate_assert 21 serial-contains 'gofiles: open launched grace@example.com handler=GOMAIL.ELF pid='
vgate_assert 21 serial-contains 'gomail: account missing host'
vgate_assert 21 serial-contains 'gomail: closed'

vgate_assert 21 serial-contains 'dui close: closed=3'
vgate_assert 21 serial-contains 'dui close: closed=2'
vgate_assert 21 serial-contains 'rx-go-fileman-contact-ok'
vgate_assert 21 serial-absent 'gofiles: open launch refused'
vgate_assert 21 serial-absent 'gofiles: menu closed'
vgate_assert 21 serial-absent 'gofiles: contact refused'
vgate_assert 21 serial-absent '[EXC] parking:'
vgate_assert 21 serial-absent 'exited status=139'
# run 22: QuickLook's document arm
vgate_file script-22.txt <<'EOFQ'
exec GOFILES.ELF /host/FMPDF
EOFQ

vgate_file script2-22.txt <<'EOFQ'
dui close 2
echo rx-go-fileman-quicklook-pdf-ok
EOFQ

vgate_setup_python_archive tools/gate/spec-support/go-fileman.pyar setup-11

vgate_run 22 -- \
    --screen '$RUN_DIR/fileman-quicklook-pdf' \
    --input --via-virtio \
    --script '$RUN_DIR/script-22.txt' \
    --input-chords 'space,escape,j,space,n' \
    --input-chords-after 'gofiles: ready' \
    --screenshot-after 'gofiles: quicklook PAGE.PDF page 2/2' \
    --screenshot-after-delay 1 \
    --script2 '$RUN_DIR/script2-22.txt' \
    --script2-after 'gofiles: quicklook PAGE.PDF page 2/2' \
    --script2-delay 3 \
    --script-expect 'gofiles OK' --timeout 240

vgate_assert 22 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 22 serial-contains 'gofiles: list /host/FMPDF n=2'
vgate_assert 22 serial-contains 'gofiles: entry BAD.PDF file'
vgate_assert 22 serial-contains 'gofiles: entry PAGE.PDF file'
vgate_assert 22 serial-contains 'gofiles: quicklook BAD.PDF kind=card type=document refused=UnsupportedStructure'
vgate_assert 22 serial-contains 'gofiles: quicklook close'
vgate_assert 22 serial-contains 'gofiles: quicklook PAGE.PDF kind=pdf 96x64 thumb=96x64'
vgate_assert 22 serial-contains 'gofiles: quicklook PAGE.PDF page 2/2 96x64 thumb=96x64'
vgate_assert 22 serial-contains 'gofiles: close'
vgate_assert 22 serial-contains 'gofiles OK'
vgate_assert 22 serial-contains 'rx-go-fileman-quicklook-pdf-ok'
vgate_assert 22 serial-absent '[EXC] parking:'
vgate_assert 22 serial-absent 'exited status=139'

vgate_assert 22 snapshot-archive 'fileman-quicklook-pdf-after' tools/gate/spec-support/go-fileman.pyar assert-22-snapshot-01
# runs c1-c3 — the comms chain leg, K=3
vgate_setup_python_archive tools/gate/spec-support/go-fileman.pyar setup-12

vgate_file script-c.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
vf rm SESSION.TABS
vf rm GOMAIL.TXT
vf clone CHAINMAIL.TXT GOMAIL.TXT
exec GOFILES.ELF /host/FMV
EOF

vgate_file script2-c.txt <<'EOF'
dui focus 3
EOF

vgate_file script3-c.txt <<'EOF'
dui close 3
dui close 2
echo rx-go-fileman-chain-ok
EOF

vgate_run c1 -- \
    --screen '$RUN_DIR/fileman-chain-c1' \
    --input --via-virtio \
    --net '$RUN_DIR/cap-c1.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:465:relay --net-tcp-respond-relay 127.0.0.1:27465 \
    --script '$RUN_DIR/script-c.txt' \
    --pointer-virtio '40,88,rc;68,104,c;172,136,c' \
    --pointer-virtio-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-c.txt' \
    --script2-after 'gofiles: contact done cards=1' \
    --input-chords 'return' \
    --input-chords-after 'dui focus: focused=3' \
    --script3 '$RUN_DIR/script3-c.txt' \
    --script3-after 'gomail: closed' \
    --script-expect 'rx-go-fileman-chain-ok' --timeout 300

vgate_run c2 -- \
    --screen '$RUN_DIR/fileman-chain-c2' \
    --input --via-virtio \
    --net '$RUN_DIR/cap-c2.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:465:relay --net-tcp-respond-relay 127.0.0.1:27465 \
    --script '$RUN_DIR/script-c.txt' \
    --pointer-virtio '40,88,rc;68,104,c;172,136,c' \
    --pointer-virtio-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-c.txt' \
    --script2-after 'gofiles: contact done cards=1' \
    --input-chords 'return' \
    --input-chords-after 'dui focus: focused=3' \
    --script3 '$RUN_DIR/script3-c.txt' \
    --script3-after 'gomail: closed' \
    --script-expect 'rx-go-fileman-chain-ok' --timeout 300

vgate_run c3 -- \
    --screen '$RUN_DIR/fileman-chain-c3' \
    --input --via-virtio \
    --net '$RUN_DIR/cap-c3.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:465:relay --net-tcp-respond-relay 127.0.0.1:27465 \
    --script '$RUN_DIR/script-c.txt' \
    --pointer-virtio '40,88,rc;68,104,c;172,136,c' \
    --pointer-virtio-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-c.txt' \
    --script2-after 'gofiles: contact done cards=1' \
    --input-chords 'return' \
    --input-chords-after 'dui focus: focused=3' \
    --script3 '$RUN_DIR/script3-c.txt' \
    --script3-after 'gomail: closed' \
    --script-expect 'rx-go-fileman-chain-ok' --timeout 300

vgate_assert c1 serial-contains 'vf: clone CHAINMAIL.TXT -> GOMAIL.TXT ok'
vgate_assert c1 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert c1 serial-contains 'gofiles: list /host/FMV n=1'
vgate_assert c1 serial-contains 'gofiles: entry CONTACT.VCF file'
vgate_assert c1 serial-contains 'gofiles: menu CONTACT.VCF mime=text/vcard apps=5'
vgate_assert c1 serial-contains 'gofiles: menu openwith CONTACT.VCF mime=text/vcard candidates=5'
vgate_assert c1 serial-contains 'gofiles: open chose CONTACT.VCF type=text handler=GOFILES.ELF'
vgate_assert c1 serial-contains 'gofiles: open launched CONTACT.VCF handler=GOFILES.ELF pid='
vgate_assert c1 serial-contains 'gofiles: quicklook CONTACT.VCF kind=contact'
vgate_assert c1 serial-contains 'gofiles: contact fn=Grace Hopper'
vgate_assert c1 serial-contains 'gofiles: contact email=grace@example.com'
vgate_assert c1 serial-contains 'gofiles: contact done cards=1'
vgate_assert c1 serial-contains 'gofiles: contact mail grace@example.com handler=GOMAIL.ELF'
vgate_assert c1 serial-contains 'gofiles: open launched grace@example.com handler=GOMAIL.ELF pid='
vgate_assert c1 serial-contains 'gomail: account /host/GOMAIL.TXT'
vgate_assert c1 serial-contains 'gomail: secret mail-gate'
vgate_assert c1 serial-contains 'gomail: dial 10.0.0.2 465 tls'
vgate_assert c1 serial-contains 'gomail: smtp ready'
vgate_assert c1 serial-contains 'gomail: mail gate@fixture.local'
vgate_assert c1 serial-contains 'gomail: rcpt grace@example.com'
vgate_assert c1 serial-contains 'gomail: sent bytes='
vgate_assert c1 serial-contains 'gomail: closed'
vgate_assert c1 serial-contains 'dui close: closed=3'
vgate_assert c1 serial-contains 'dui close: closed=2'
vgate_assert c1 serial-contains 'rx-go-fileman-chain-ok'
vgate_assert c1 serial-absent 'gomail: account missing host'
vgate_assert c1 serial-absent 'gomail: refuse'
vgate_assert c1 serial-absent 'gomail: error'
vgate_assert c1 serial-absent 'gofiles: contact refused'
vgate_assert c1 serial-absent '[EXC] parking:'
vgate_assert c1 serial-absent 'exited status=139'
vgate_assert c1 python-archive tools/gate/spec-support/go-fileman.pyar assert-c1-python-01

vgate_assert c2 serial-contains 'vf: clone CHAINMAIL.TXT -> GOMAIL.TXT ok'
vgate_assert c2 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert c2 serial-contains 'gofiles: list /host/FMV n=1'
vgate_assert c2 serial-contains 'gofiles: entry CONTACT.VCF file'
vgate_assert c2 serial-contains 'gofiles: menu CONTACT.VCF mime=text/vcard apps=5'
vgate_assert c2 serial-contains 'gofiles: menu openwith CONTACT.VCF mime=text/vcard candidates=5'
vgate_assert c2 serial-contains 'gofiles: open chose CONTACT.VCF type=text handler=GOFILES.ELF'
vgate_assert c2 serial-contains 'gofiles: open launched CONTACT.VCF handler=GOFILES.ELF pid='
vgate_assert c2 serial-contains 'gofiles: quicklook CONTACT.VCF kind=contact'
vgate_assert c2 serial-contains 'gofiles: contact fn=Grace Hopper'
vgate_assert c2 serial-contains 'gofiles: contact email=grace@example.com'
vgate_assert c2 serial-contains 'gofiles: contact done cards=1'
vgate_assert c2 serial-contains 'gofiles: contact mail grace@example.com handler=GOMAIL.ELF'
vgate_assert c2 serial-contains 'gofiles: open launched grace@example.com handler=GOMAIL.ELF pid='
vgate_assert c2 serial-contains 'gomail: account /host/GOMAIL.TXT'
vgate_assert c2 serial-contains 'gomail: secret mail-gate'
vgate_assert c2 serial-contains 'gomail: dial 10.0.0.2 465 tls'
vgate_assert c2 serial-contains 'gomail: smtp ready'
vgate_assert c2 serial-contains 'gomail: mail gate@fixture.local'
vgate_assert c2 serial-contains 'gomail: rcpt grace@example.com'
vgate_assert c2 serial-contains 'gomail: sent bytes='
vgate_assert c2 serial-contains 'gomail: closed'
vgate_assert c2 serial-contains 'dui close: closed=3'
vgate_assert c2 serial-contains 'dui close: closed=2'
vgate_assert c2 serial-contains 'rx-go-fileman-chain-ok'
vgate_assert c2 serial-absent 'gomail: account missing host'
vgate_assert c2 serial-absent 'gomail: refuse'
vgate_assert c2 serial-absent 'gomail: error'
vgate_assert c2 serial-absent 'gofiles: contact refused'
vgate_assert c2 serial-absent '[EXC] parking:'
vgate_assert c2 serial-absent 'exited status=139'
vgate_assert c2 python-archive tools/gate/spec-support/go-fileman.pyar assert-c2-python-01

vgate_assert c3 serial-contains 'vf: clone CHAINMAIL.TXT -> GOMAIL.TXT ok'
vgate_assert c3 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert c3 serial-contains 'gofiles: list /host/FMV n=1'
vgate_assert c3 serial-contains 'gofiles: entry CONTACT.VCF file'
vgate_assert c3 serial-contains 'gofiles: menu CONTACT.VCF mime=text/vcard apps=5'
vgate_assert c3 serial-contains 'gofiles: menu openwith CONTACT.VCF mime=text/vcard candidates=5'
vgate_assert c3 serial-contains 'gofiles: open chose CONTACT.VCF type=text handler=GOFILES.ELF'
vgate_assert c3 serial-contains 'gofiles: open launched CONTACT.VCF handler=GOFILES.ELF pid='
vgate_assert c3 serial-contains 'gofiles: quicklook CONTACT.VCF kind=contact'
vgate_assert c3 serial-contains 'gofiles: contact fn=Grace Hopper'
vgate_assert c3 serial-contains 'gofiles: contact email=grace@example.com'
vgate_assert c3 serial-contains 'gofiles: contact done cards=1'
vgate_assert c3 serial-contains 'gofiles: contact mail grace@example.com handler=GOMAIL.ELF'
vgate_assert c3 serial-contains 'gofiles: open launched grace@example.com handler=GOMAIL.ELF pid='
vgate_assert c3 serial-contains 'gomail: account /host/GOMAIL.TXT'
vgate_assert c3 serial-contains 'gomail: secret mail-gate'
vgate_assert c3 serial-contains 'gomail: dial 10.0.0.2 465 tls'
vgate_assert c3 serial-contains 'gomail: smtp ready'
vgate_assert c3 serial-contains 'gomail: mail gate@fixture.local'
vgate_assert c3 serial-contains 'gomail: rcpt grace@example.com'
vgate_assert c3 serial-contains 'gomail: sent bytes='
vgate_assert c3 serial-contains 'gomail: closed'
vgate_assert c3 serial-contains 'dui close: closed=3'
vgate_assert c3 serial-contains 'dui close: closed=2'
vgate_assert c3 serial-contains 'rx-go-fileman-chain-ok'
vgate_assert c3 serial-absent 'gomail: account missing host'
vgate_assert c3 serial-absent 'gomail: refuse'
vgate_assert c3 serial-absent 'gomail: error'
vgate_assert c3 serial-absent 'gofiles: contact refused'
vgate_assert c3 serial-absent '[EXC] parking:'
vgate_assert c3 serial-absent 'exited status=139'
vgate_assert c3 python-archive tools/gate/spec-support/go-fileman.pyar assert-c3-python-01

# run 23 — a .js opens through the Script dispatch
# QJS object operations require virtio-fs; custom-virtio lacks them, so this leg uses the
# same-dir --cvc-file + --virtio-fs pattern.
vgate_setup_python_archive tools/gate/spec-support/go-fileman.pyar setup-13

vgate_file script-23.txt <<'EOF'
exec GOFILES.ELF /host/FMJS
EOF

vgate_file script3-23.txt <<'EOF'
dui close 2
echo rx-go-fileman-js-ok
EOF

vgate_run 23 -- \
    --screen '$RUN_DIR/fileman-js-screen' \
    --input --via-virtio \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-23.txt' \
    --input-chords 'return' \
    --input-chords-after 'gofiles: ready' \
    --script3 '$RUN_DIR/script3-23.txt' \
    --script3-after 'procs QJS.BIN exited status=0' \
    --script-expect 'rx-go-fileman-js-ok' --timeout 240

vgate_assert 23 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 23 serial-contains 'gofiles: list /host/FMJS n=1'
vgate_assert 23 serial-contains 'gofiles: entry HELLO.JS file'

vgate_assert 23 serial-contains 'gofiles: open file HELLO.JS type=script handler=QJS.BIN'
vgate_assert 23 serial-contains 'gofiles: open console HELLO.JS'
vgate_assert 23 serial-contains 'gofiles: open launched HELLO.JS handler=QJS.BIN pid='

vgate_assert 23 serial-contains 'fileman-js-opened'
vgate_assert 23 serial-contains 'qjs: clean'
vgate_assert 23 serial-contains 'procs QJS.BIN exited status=0'

vgate_assert 23 serial-contains 'dui close: closed=2'
vgate_assert 23 serial-contains 'rx-go-fileman-js-ok'
vgate_assert 23 serial-absent 'gofiles: open refused HELLO.JS'
vgate_assert 23 serial-absent 'gofiles: open launch refused'
vgate_assert 23 serial-absent '[EXC] parking:'
vgate_assert 23 serial-absent 'exited status=139'

# OUTSIDE.TXT is the negative control; the receiver's pre-existing SUB.TAR bytes must survive.
vgate_setup_python_archive tools/gate/spec-support/go-fileman.pyar setup-14

vgate_file script-24.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
wm
exec GOTABWM.ELF
EOF

vgate_file script2-24.txt <<'EOF'
dui focus 0
exec GOFILES.ELF /host/FMC
EOF

vgate_file script3-24.txt <<'EOF'
exec GOFILES.ELF /host/FMDROP
EOF

vgate_run 24 -- \
    --screen '$RUN_DIR/fileman-carry-screen' \
    --via-virtio \
    --script '$RUN_DIR/script-24.txt' \
    --script2 '$RUN_DIR/script2-24.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-24.txt' \
    --script3-after 'gofiles: ready' \
    --input-chords 'ctrl-1,ctrl-shift-v' \
    --input-chords-after 'gofiles: list /host/FMDROP n=1' \
    --pointer-virtio '40,84,d;200,222;320,262;480,302;900,382,u' \
    --pointer-virtio-after 'gotabwm: split v' \
    --input-chords2 'ctrl-2,ctrl-2,ctrl-2,ctrl-2,ctrl-2,ctrl-2,ctrl-2,ctrl-2,ctrl-2,return' \
    --input-chords2-after 'gofiles: tar open SUB-1.TAR entries=5' \
    --screenshot-after 'gofiles: entry INNER.TXT file' \
    --script-expect 'gofiles: entry INNER.TXT file' --script-expect-tail 8 --timeout 300

vgate_assert 24 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 24 serial-contains 'gotabwm: registered'
vgate_assert 24 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 24 serial-contains 'gotabwm: split v'
vgate_assert 24 serial-contains 'x=640 y=22 w=640 h=670'
vgate_assert 24 serial-contains 'gofiles: list /host/FMC n=2'
vgate_assert 24 serial-contains 'gofiles: entry SUB dir'
vgate_assert 24 serial-contains 'gofiles: entry OUTSIDE.TXT file'
vgate_assert 24 serial-contains 'gofiles: drag arm SUB archive len=4608'
vgate_assert 24 serial-contains 'gotabwm: drag arm id='
vgate_assert 24 serial-contains ' mime=archive len=4608'
vgate_assert 24 serial-contains 'gotabwm: drag over id='
vgate_assert 24 serial-contains 'accept=1'
vgate_assert 24 serial-contains 'gotabwm: drag drop id='
vgate_assert 24 serial-contains ' mime=archive'
vgate_assert 24 serial-contains 'gofiles: drag end delivered win='
vgate_assert 24 serial-contains 'gofiles: list /host/FMDROP n=1'
vgate_assert 24 serial-contains 'gofiles: drop saved SUB-1.TAR bytes=4608 entries=5 root=SUB'
vgate_assert 24 serial-contains 'gofiles: list /host/FMDROP n=2'
vgate_assert 24 serial-contains 'gofiles: tar open SUB-1.TAR entries=5'
vgate_assert 24 serial-contains 'gofiles: cd /host/FMDROP/SUB-1.TAR/SUB/'
vgate_assert 24 serial-contains 'gofiles: entry DEEP dir'
vgate_assert 24 serial-contains 'gofiles: entry EMPTY dir'
vgate_assert 24 serial-contains 'gofiles: entry INNER.TXT file'
vgate_assert 24 serial-absent 'gofiles: drag refused SUB'
vgate_assert 24 serial-absent 'gofiles: drop refused'
vgate_assert 24 serial-absent 'gofiles: tar refused SUB-1.TAR'
vgate_assert 24 serial-absent '[EXC] parking:'
vgate_assert 24 serial-absent 'exited status=139'

vgate_assert 24 python-archive tools/gate/spec-support/go-fileman.pyar assert-24-python-01

vgate_assert 24 snapshot-archive 'fileman-carry-screen-after' tools/gate/spec-support/go-fileman.pyar assert-24-snapshot-01

# runs 25/26: bounded ZIP browse/extract/create
vgate_file script-25.txt <<'EOFZ'
exec GOFILES.ELF /host/FMZB
EOFZ

vgate_file script2-25.txt <<'EOFZ'
dui close 2
echo rx-go-fileman-zip-ok
EOFZ

vgate_file script-26.txt <<'EOFZ'
exec GOFILES.ELF /host/FMZC
EOFZ

vgate_file script2-26.txt <<'EOFZ'
dui close 2
echo rx-go-fileman-zip-create-ok
EOFZ

vgate_file script-27.txt <<'EOFZ'
exec GOFILES.ELF /host/FMZBIG
EOFZ

vgate_file script2-27.txt <<'EOFZ'
dui close 2
echo rx-go-fileman-zip-big-ok
EOFZ

vgate_file script-28.txt <<'EOFZ'
exec GOFILES.ELF /host/FMZLN
EOFZ

vgate_file script2-28.txt <<'EOFZ'
dui close 2
echo rx-go-fileman-zip-special-ok
EOFZ

vgate_file script-29.txt <<'EOFZ'
exec GOFILES.ELF /disk
EOFZ

vgate_file script2-29.txt <<'EOFZ'
vf cat /disk/MARKS.ZIP
dui close 2
echo rx-go-fileman-zip-disk-ok
EOFZ

vgate_file ziproot.expected <<'EOFZ'
zip-root-body
EOFZ

vgate_setup_python_archive tools/gate/spec-support/go-fileman.pyar setup-15

vgate_run 25 -- \
    --screen '$RUN_DIR/fileman-zip-screen' \
    --input --via-virtio \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-25.txt' \
    --input-chords 'j,return,j,return,return,j,space,space,backspace,z,/,o,u,t,return,backspace' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-25.txt' \
    --script2-after 'gofiles: zip close IN.ZIP' \
    --script-expect 'rx-go-fileman-zip-ok' --timeout 240

vgate_assert 25 serial-contains 'gofiles: zip refused BAD.ZIP trailing_data'
vgate_assert 25 serial-contains 'gofiles: zip open IN.ZIP entries=3'
vgate_assert 25 serial-contains 'gofiles: entry ROOT.TXT file'
vgate_assert 25 serial-contains 'gofiles: quicklook INNER.TXT kind=text lines=1'
vgate_assert 25 serial-contains 'gofiles: zip extract IN.ZIP files=2 dir=out'
vgate_assert 25 serial-contains 'gofiles: zip close IN.ZIP'
vgate_assert 25 serial-contains 'rx-go-fileman-zip-ok'
vgate_assert 25 share-equals FMZB/out/ROOT.TXT ziproot.expected
vgate_assert 25 python-archive tools/gate/spec-support/go-fileman.pyar assert-25-python-01
vgate_assert 25 serial-absent 'gofiles: zip read-only extract'
vgate_assert 25 serial-absent '[EXC] parking:'
vgate_assert 25 serial-absent 'exited status=139'

vgate_run 26 -- \
    --screen '$RUN_DIR/fileman-zip-create-screen' \
    --input --via-virtio \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-26.txt' \
    --input-chords 'm,j,m,j,m,z' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-26.txt' \
    --script2-after 'gofiles: zip create MARKS.ZIP entries=4' \
    --script-expect 'rx-go-fileman-zip-create-ok' --timeout 240

vgate_assert 26 serial-contains 'gofiles: zip create MARKS.ZIP entries=4 bytes='
vgate_assert 26 serial-contains 'rx-go-fileman-zip-create-ok'
vgate_assert 26 python-archive tools/gate/spec-support/go-fileman.pyar assert-26-python-01
vgate_assert 26 serial-absent 'gofiles: zip create refused'
vgate_assert 26 serial-absent '[EXC] parking:'
vgate_assert 26 serial-absent 'exited status=139'

vgate_run 27 -- \
    --screen '$RUN_DIR/fileman-zip-big-screen' \
    --input --via-virtio \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-27.txt' \
    --input-chords 'm,z' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-27.txt' \
    --script2-after 'gofiles: zip create MARKS.ZIP entries=1' \
    --script-expect 'rx-go-fileman-zip-big-ok' --timeout 300

vgate_assert 27 serial-contains 'gofiles: zip create MARKS.ZIP entries=1 bytes='
vgate_assert 27 serial-contains 'rx-go-fileman-zip-big-ok'
vgate_assert 27 python-archive tools/gate/spec-support/go-fileman.pyar assert-27-python-01
vgate_assert 27 serial-absent 'gofiles: zip create refused'
vgate_assert 27 serial-absent '[EXC] parking:'
vgate_assert 27 serial-absent 'exited status=139'

vgate_run 28 -- \
    --screen '$RUN_DIR/fileman-zip-special-screen' \
    --input --via-virtio \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-28.txt' \
    --input-chords 'm,z,m,j,m,z' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-28.txt' \
    --script2-after 'gofiles: zip create refused unsupported_entry' \
    --script-expect 'rx-go-fileman-zip-special-ok' --timeout 240

vgate_assert 28 serial-contains 'gofiles: zip create refused device_entry'
vgate_assert 28 serial-contains 'gofiles: zip create refused unsupported_entry'
vgate_assert 28 serial-contains 'rx-go-fileman-zip-special-ok'
vgate_assert 28 serial-absent 'gofiles: zip create MARKS.ZIP'
vgate_assert 28 serial-absent '[EXC] parking:'
vgate_assert 28 serial-absent 'exited status=139'

vgate_run 29 -- \
    --screen '$RUN_DIR/fileman-zip-disk-screen' \
    --input --via-virtio \
    --virtio-fs '$RUN_DIR/share' \
    --data-disk '$RUN_DIR/zip-vlfs.img' \
    --script '$RUN_DIR/script-29.txt' \
    --input-chords 'm,z' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-29.txt' \
    --script2-after 'gofiles: zip create MARKS.ZIP entries=2' \
    --script-expect 'rx-go-fileman-zip-disk-ok' --timeout 240

vgate_assert 29 serial-contains 'vlfs: mounted /disk'
vgate_assert 29 serial-contains 'gofiles: zip create MARKS.ZIP entries=2 bytes=266'
vgate_assert 29 serial-contains 'vf: cat ok bytes=266'
vgate_assert 29 serial-contains 'cksum=0xe6bd'
vgate_assert 29 serial-contains 'rx-go-fileman-zip-disk-ok'
vgate_assert 29 serial-absent 'gofiles: zip create refused'
vgate_assert 29 serial-absent '[EXC] parking:'
vgate_assert 29 serial-absent 'exited status=139'

# runs 30-34: the round-trip journey

vgate_file script-30.txt <<'EOFR'
exec GOFILES.ELF /host/FMRT/BUNDLE
EOFR

vgate_file script3-30.txt <<'EOFR'
dui close 3
dui close 2
echo rx-go-fileman-roundtrip-sheet-save
EOFR

vgate_file script-31.txt <<'EOFR'
exec GOEDIT.ELF /host/FMRT/SEED/UNISEED.TXT
EOFR

vgate_file script3-31.txt <<'EOFR'
dui close 2
echo rx-go-fileman-roundtrip-pdf-export
EOFR

vgate_file script-32.txt <<'EOFR'
exec GOFILES.ELF /host/FMRT/BUNDLE
EOFR

vgate_file script2-32.txt <<'EOFR'
dui close 2
echo rx-go-fileman-roundtrip-zip-ok
EOFR

vgate_file script-33.txt <<'EOFR'
exec GOFILES.ELF /host/FMRT/BUNDLE/OUT
EOFR

vgate_file script3-33.txt <<'EOFR'
dui close 3
dui close 2
echo rx-go-fileman-roundtrip-csv-ok
EOFR

vgate_file script-34.txt <<'EOFR'
exec -u0 GOREADER.ELF /host/FMRT/BUNDLE/OUT/UNICODE.PDF
EOFR

vgate_file script3-34.txt <<'EOFR'
clip
dui close 2
EOFR

vgate_file script4-34.txt <<'EOFR'
echo rx-go-fileman-roundtrip-copy-ok
EOFR

vgate_setup_python_archive tools/gate/spec-support/go-fileman.pyar setup-16

vgate_run 30 -- \
    --screen '$RUN_DIR/fileman-roundtrip-sheet-screen' \
    --input --via-virtio \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-30.txt' \
    --input-chords 'j,return' \
    --input-chords-after 'gofiles: list /host/FMRT/BUNDLE n=2' \
    --input-chords2 '3,return,ctrl-s' \
    --input-chords2-after 'gosheet: workbook formulas n=2' \
    --script3 '$RUN_DIR/script3-30.txt' \
    --script3-after 'gosheet: workbook save /host/FMRT/BUNDLE/WORK.SHEET' \
    --script-expect 'rx-go-fileman-roundtrip-sheet-save' --timeout 240

vgate_assert 30 serial-contains 'gofiles: open file WORK.SHEET type=workbook handler=GOSHEET.ELF'
vgate_assert 30 serial-contains 'gofiles: open launched WORK.SHEET handler=GOSHEET.ELF pid='
vgate_assert 30 serial-contains 'gosheet: workbook open /host/FMRT/BUNDLE/WORK.SHEET cells=3 fmts=0'
vgate_assert 30 serial-contains "gosheet: workbook formulas n=2 B1='=a1+a1'->4 C1='=b1+a1'->6"
vgate_assert 30 serial-contains "gosheet: set A1 := '3' -> 3"
vgate_assert 30 serial-contains 'gosheet: recalc B1 -> 6'
vgate_assert 30 serial-contains 'gosheet: recalc C1 -> 9'
vgate_assert 30 serial-contains 'gosheet: workbook save /host/FMRT/BUNDLE/WORK.SHEET n='
vgate_assert 30 serial-contains 'rx-go-fileman-roundtrip-sheet-save'
vgate_assert 30 serial-contains 'dui close: closed=3'
vgate_assert 30 serial-contains 'dui close: closed=2'
vgate_assert 30 share-contains 'FMRT/BUNDLE/WORK.SHEET' '=a1+a1'
vgate_assert 30 share-contains 'FMRT/BUNDLE/WORK.SHEET' '=b1+a1'
vgate_assert 30 serial-absent 'gosheet: workbook save refused'
vgate_assert 30 serial-absent '[EXC] parking:'
vgate_assert 30 serial-absent 'exited status=139'

vgate_run 31 -- \
    --screen '$RUN_DIR/fileman-roundtrip-pdf-screen' \
    --input --via-virtio \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-31.txt' \
    --input-chords 'ctrl-shift-s,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,/,h,o,s,t,/,F,M,R,T,/,B,U,N,D,L,E,/,U,N,I,C,O,D,E,.,P,D,F,return' \
    --input-chords-after 'goedit: present' \
    --script3 '$RUN_DIR/script3-31.txt' \
    --script3-after 'edit: export pdf /host/FMRT/BUNDLE/UNICODE.PDF' \
    --script-expect 'rx-go-fileman-roundtrip-pdf-export' --timeout 240

vgate_assert 31 serial-contains 'goedit: read /host/FMRT/SEED/UNISEED.TXT n=18'
vgate_assert 31 serial-contains 'goedit: pick save /host/FMRT/BUNDLE/UNICODE.PDF'
vgate_assert 31 serial-contains 'edit: export pdf /host/FMRT/BUNDLE/UNICODE.PDF pages=1 bytes='
vgate_assert 31 serial-contains ' subs=0'
vgate_assert 31 serial-contains 'rx-go-fileman-roundtrip-pdf-export'
vgate_assert 31 serial-contains 'dui close: closed=2'
vgate_assert 31 serial-absent 'edit: export refused'
vgate_assert 31 serial-absent '[EXC] parking:'
vgate_assert 31 serial-absent 'exited status=139'
vgate_assert 31 python-archive tools/gate/spec-support/go-fileman.pyar assert-31-python-01

vgate_run 32 -- \
    --screen '$RUN_DIR/fileman-roundtrip-zip-screen' \
    --input --via-virtio \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-32.txt' \
    --input-chords 'j,m,j,m,z,M,home,j,z,/,O,U,T,return,backspace' \
    --input-chords-after 'gofiles: list /host/FMRT/BUNDLE n=3' \
    --script2 '$RUN_DIR/script2-32.txt' \
    --script2-after 'gofiles: zip extract MARKS.ZIP files=2 dir=OUT' \
    --script-expect 'rx-go-fileman-roundtrip-zip-ok' --timeout 240

vgate_assert 32 serial-contains 'gofiles: zip create MARKS.ZIP entries=2 bytes='
vgate_assert 32 serial-contains 'gofiles: zip open MARKS.ZIP entries=2'
vgate_assert 32 serial-contains 'gofiles: zip extract MARKS.ZIP files=2 dir=OUT'
vgate_assert 32 serial-contains 'rx-go-fileman-roundtrip-zip-ok'
vgate_assert 32 serial-absent 'gofiles: zip create refused'
vgate_assert 32 serial-absent 'gofiles: zip extract MARKS.ZIP refused'
vgate_assert 32 serial-absent '[EXC] parking:'
vgate_assert 32 serial-absent 'exited status=139'
vgate_assert 32 python-archive tools/gate/spec-support/go-fileman.pyar assert-32-python-01

# The raw formulas recalculate to the edited values, and ctrl-e remains the CSV projection: host
# bytes carry display values, never formula source.
vgate_run 33 -- \
    --screen '$RUN_DIR/fileman-roundtrip-csv-screen' \
    --input --via-virtio \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-33.txt' \
    --input-chords 'j,return' \
    --input-chords-after 'gofiles: list /host/FMRT/BUNDLE/OUT n=2' \
    --input-chords2 'ctrl-e,/,h,o,s,t,/,F,M,R,T,/,V,A,L,U,E,S,.,C,S,V,return' \
    --input-chords2-after 'gosheet: workbook formulas n=2' \
    --script3 '$RUN_DIR/script3-33.txt' \
    --script3-after 'gosheet: export /host/FMRT/VALUES.CSV' \
    --script-expect 'rx-go-fileman-roundtrip-csv-ok' --timeout 240

vgate_assert 33 serial-contains 'gofiles: open file WORK.SHEET type=workbook handler=GOSHEET.ELF'
vgate_assert 33 serial-contains 'gofiles: open launched WORK.SHEET handler=GOSHEET.ELF pid='
vgate_assert 33 serial-contains 'gosheet: workbook open /host/FMRT/BUNDLE/OUT/WORK.SHEET cells=3 fmts=0'
vgate_assert 33 serial-contains "gosheet: workbook formulas n=2 B1='=a1+a1'->6 C1='=b1+a1'->9"
vgate_assert 33 serial-contains 'gosheet: export /host/FMRT/VALUES.CSV n=7'
vgate_assert 33 serial-contains 'rx-go-fileman-roundtrip-csv-ok'
vgate_assert 33 serial-contains 'dui close: closed=3'
vgate_assert 33 serial-contains 'dui close: closed=2'
vgate_assert 33 share-contains 'FMRT/BUNDLE/OUT/WORK.SHEET' '=a1+a1'
vgate_assert 33 share-contains 'FMRT/BUNDLE/OUT/WORK.SHEET' '=b1+a1'
vgate_assert 33 serial-absent 'gosheet: workbook open refused'
vgate_assert 33 serial-absent '[EXC] parking:'
vgate_assert 33 serial-absent 'exited status=139'
vgate_assert 33 python-archive tools/gate/spec-support/go-fileman.pyar assert-33-python-01

# Run 34: GOREADER opens the extracted PDF with the clipboard-capable exec (the bare boot has no
# seat primary lane).
vgate_run 34 -- \
    --screen '$RUN_DIR/fileman-roundtrip-copy-screen' \
    --input --via-virtio \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-34.txt' \
    --pointer-virtio '80,95,d;80,95;80,95;80,95;300,95,u' \
    --pointer-virtio-after 'goreader: ready' \
    --input-string 'c' \
    --input-string-after 'goreader: select n=17' \
    --script3 '$RUN_DIR/script3-34.txt' \
    --script3-after 'goreader: copy text/plain n=17' \
    --script4 '$RUN_DIR/script4-34.txt' \
    --script4-after 'dui close: closed=2' \
    --script-expect 'rx-go-fileman-roundtrip-copy-ok' --timeout 240

vgate_assert 34 serial-contains 'goreader: loaded UNICODE.PDF pages=1 816x1056 bytes='
vgate_assert 34 serial-contains 'goreader: ready'
vgate_assert 34 serial-contains 'goreader: select n=17'
vgate_assert 34 serial-contains 'goreader: copy text/plain n=17'
vgate_assert 34 serial-contains 'clip: U é Γ ש ح あ'
vgate_assert 34 serial-contains 'rx-go-fileman-roundtrip-copy-ok'
vgate_assert 34 serial-contains 'dui close: closed=2'
vgate_assert 34 serial-absent 'goreader: copy refused'
vgate_assert 34 serial-absent 'goreader: refuse'
vgate_assert 34 serial-absent '[EXC] parking:'
vgate_assert 34 serial-absent 'exited status=139'
