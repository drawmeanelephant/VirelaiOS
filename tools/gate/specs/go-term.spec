# go-term.spec — Go terminal over /dev/tty: shell execution, restart modes, hyperlinks, profiles, clipboard/search/menubar, notify, restore.
# WINDOWED tty bytes do not reach serial; execution proof is post-RunLine `goterm: done status=N`, including nonzero `cd /nosuchdir` negative control.
# Chords are restricted to characters in both macOS and HID key tables; that is why shell lines avoid unmapped punctuation.
# Profile snapshot/restore uses GOTABWM and pixel probes because serial markers alone do not prove palette repaint.
# Notify-on-finish negative controls matter: focused tabs and fast commands post nothing.
# HOST PREREQUISITES: setup checks GOTERM plus WEB/GOTABWM for legs that use them.
# exec-order: assert-proven — closing script output is gated on app restart/done markers.

vgate_name go-term "issue #1307 M58c + #3251: a Go terminal attaches /dev/tty selector 2 in Zig TABWM on VZ; notify-on-finish toasts a >5s command that ended unfocused"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt --shared tabwm-init

vgate_file script2.txt --shared goterm

vgate_file script3.txt <<'EOF'
dui close 2
echo rx-goterm-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/go-term.pyar setup-01

vgate_run 01 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --input-chords 'c,d,space,/,d,a,t,a,return,c,d,space,/,n,o,s,u,c,h,d,i,r,return,e,x,i,t,return' \
    --input-chords-after 'goterm: prompt' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'goterm: restart' \
    --script-expect 'rx-goterm-ok' --timeout 240

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'tabwm: starting TABWM.BIN'
vgate_assert 01 serial-contains 'tabwm: registered'
vgate_assert 01 serial-contains 'tabwm: sidebar-rendered'
vgate_assert 01 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 01 serial-contains 'goterm: open id='
vgate_assert 01 serial-contains 'goterm: declare accepted'
vgate_assert 01 serial-contains 'goterm: tty'
vgate_assert 01 serial-contains 'goterm: attached'
vgate_assert 01 serial-contains 'goterm: ready'
vgate_assert 01 serial-contains 'goterm: prompt'
vgate_assert 01 serial-contains 'goterm: line cd /data'
vgate_assert 01 serial-contains 'goterm: done status=0'
vgate_assert 01 serial-contains 'goterm: line cd /nosuchdir'
vgate_assert 01 serial-contains 'goterm: restart'
vgate_assert 01 serial-contains 'goterm: close'
vgate_assert 01 serial-contains 'goterm OK'
vgate_assert 01 serial-contains 'rx-goterm-ok'
# The file must still carry the three seeded lines AND the typed ones (an append that replaced
# would drop the seeded body), and the sacrificial temp must not be beside it.
vgate_assert 01 python-archive tools/gate/spec-support/go-term.pyar assert-01-python-01
# THE execution proof + the whole chain in order: prompt, submit 1, its done marker with
# status=0 (host.Chdir verified /data -- `data/` is seeded), submit 2, its done marker with a
# NONZERO status (the negative control: the status is the engine's, not a constant), then the
# WIN_CLOSE teardown the harness only sends after the restart marker.
vgate_assert 01 python-archive tools/gate/spec-support/go-term.pyar assert-01-python-02

# OSC-8 link -> click -> WEB.ELF, and named profiles

vgate_file linkboot.txt --shared boot-goterm

vgate_file linkclose.txt <<'EOF'
dui close 2
echo rx-goterm-link-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/go-term.pyar setup-02

vgate_run 02 -- --display --input \
    --screen '$RUN_DIR/screen-link' \
    --via-virtio \
    --script '$RUN_DIR/linkboot.txt' \
    --input-string $'source LINK.SH\nterm-profile dusk\necho LINKED\n' \
    --input-string-after 'goterm: prompt' \
    --pointer-virtio '92,88,c;92,88,c;92,88,c;84,72,c;84,72,c;84,72,c' \
    --pointer-virtio-after 'goterm: line echo LINKED' \
    --script3 '$RUN_DIR/linkclose.txt' \
    --script3-after 'web: ready' \
    --script-expect 'rx-goterm-link-ok' --timeout 300

vgate_assert 02 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 02 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 02 serial-contains 'goterm: attached'
vgate_assert 02 serial-contains 'goterm: ready'
vgate_assert 02 serial-contains 'goterm: prompt'
vgate_assert 02 serial-contains 'goterm: line source LINK.SH'
vgate_assert 02 serial-contains 'goterm: done status=0'
vgate_assert 02 serial-contains 'goterm: profile dusk'
vgate_assert 02 serial-contains 'goterm: line echo LINKED'
vgate_assert 02 serial-contains 'goterm: link refused scheme=ftp target=ftp://example.com/'
vgate_assert 02 serial-contains 'goterm: link open scheme=https target=https://example.com/ handler=WEB.ELF pid='
vgate_assert 02 serial-contains 'open: id=3 owner=2 rect=40,28 512x384'
vgate_assert 02 serial-contains 'web: url https://example.com/'
vgate_assert 02 serial-contains 'web: error dns'
vgate_assert 02 serial-contains 'web: ready'
vgate_assert 02 serial-contains 'goterm: close'
vgate_assert 02 serial-contains 'goterm OK'
vgate_assert 02 serial-contains 'rx-goterm-link-ok'
vgate_assert 02 share-contains SETTINGS.TXT 'theme=custom'
vgate_assert 02 share-contains SETTINGS.TXT 'palette_bg=0b1020'
vgate_assert 02 share-contains SETTINGS.TXT 'term_profile=dusk'

# Both boots click (10,2). Narrowing 80 to 64 columns wraps the history link
# onto row 2. The tail link has 21 lines and the prompt below it in 24 rows.
vgate_file narrow.txt <<'EOF'
dui kresize 2 -128 0
EOF

vgate_run tail -- --display --input --via-virtio \
    --screen '$RUN_DIR/screen-tail' --script '$RUN_DIR/linkboot.txt' \
    --input-string $'source GRID.SH\n' --input-string-after 'goterm: prompt' \
    --script2 '$RUN_DIR/narrow.txt' --script2-after 'goterm: done status=0' \
    --pointer-virtio '260,88,c;260,88,c;140,88,c;140,88,c' \
    --pointer-virtio-after 'dui kresize: id=2' \
    --script3 '$RUN_DIR/linkclose.txt' --script3-after 'web: ready' \
    --script-expect 'rx-goterm-link-ok' --timeout 120
vgate_assert tail serial-contains 'goterm: link miss cell=25,2'
vgate_assert tail serial-contains 'goterm: link open scheme=https target=https://tail.invalid/new handler=WEB.ELF pid='
vgate_assert tail serial-contains 'web: url https://tail.invalid/new'
vgate_assert tail serial-absent 'target=https://history.invalid/'

# 137 rows after reflow: 16 local pages of 8 reach the oldest of 113 offsets.
# Shift keeps paging local despite mouse mode. Copy is a serial barrier.
vgate_run history -- --display --input --via-virtio \
    --screen '$RUN_DIR/screen-history' --script '$RUN_DIR/linkboot.txt' \
    --input-string $'source GRID.SH\n' --input-string-after 'goterm: prompt' \
    --script2 '$RUN_DIR/narrow.txt' --script2-after 'goterm: done status=0' \
    --input-chords 'ctrl-shift-pageup,ctrl-shift-pageup,ctrl-shift-pageup,ctrl-shift-pageup,ctrl-shift-pageup,ctrl-shift-pageup,ctrl-shift-pageup,ctrl-shift-pageup,ctrl-shift-pageup,ctrl-shift-pageup,ctrl-shift-pageup,ctrl-shift-pageup,ctrl-shift-pageup,ctrl-shift-pageup,ctrl-shift-pageup,ctrl-shift-pageup,ctrl-shift-c' \
    --input-chords-after 'dui kresize: id=2' \
    --pointer-virtio '140,88,c;140,88,c;140,88,c' --pointer-virtio-after 'tty: copy ' \
    --script3 '$RUN_DIR/linkclose.txt' --script3-after 'web: ready' \
    --script-expect 'rx-goterm-link-ok' --timeout 120
vgate_assert history serial-contains 'goterm: link open scheme=https target=https://history.invalid/old handler=WEB.ELF pid='
vgate_assert history serial-contains 'web: url https://history.invalid/old'
vgate_assert history serial-absent 'target=https://tail.invalid/'

# profile cycle + remembered restore
vgate_file script-seat3.txt <<'EOF'
vf rm SESSION.TABS
vf rm SESSION.PANES
vf rm SNAPSHOT.BUNDLE
vf rm SNAPSHOT.RESTORE
set GOMAXPROCS=1
wm
exec -u0 GOTABWM.ELF
EOF

vgate_file script2-03.txt --shared u0-goterm

vgate_file script3-03.txt <<'EOF'
echo rx-goterm-03-ok
EOF

vgate_run 03 -- --display --input \
    --screen '$RUN_DIR/screen-03' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-03' \
    --script '$RUN_DIR/script-seat3.txt' \
    --script2 '$RUN_DIR/script2-03.txt' \
    --script2-after 'gotabwm: present' \
    --input-string $'term-profile dusk\nterm-profile next\nterm-profile\n' \
    --input-string-after 'goterm: prompt' \
    --input-chords 'ctrl-shift-s' \
    --input-chords-after 'goterm: profile list n=' \
    --snapshot-after 'rx-goterm-03-ok' \
    --script3 '$RUN_DIR/script3-03.txt' \
    --script3-after 'gotabwm: snapshot saved bytes=' \
    --script-expect 'rx-goterm-03-ok' --timeout 300

vgate_assert 03 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 03 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 03 serial-contains 'gotabwm: present'
vgate_assert 03 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 03 serial-contains 'goterm: declare accepted'
vgate_assert 03 serial-contains 'goterm: attached'
vgate_assert 03 serial-contains 'goterm: prompt'
# The named apply, then next cycled dusk -> day (file order): both merges landed crash-safe,
# each marked only after its write returned.
vgate_assert 03 serial-contains 'goterm: profile dusk'
vgate_assert 03 serial-contains 'goterm: profile day'
vgate_assert 03 serial-contains 'goterm: profile list n=2 active=day'
vgate_assert 03 serial-contains 'gotabwm: settings broadcast key=theme'
vgate_assert 03 serial-contains 'gotabwm: state ask id='
vgate_assert 03 serial-contains 'gotabwm: state save id='
vgate_assert 03 serial-contains 'gotabwm: snapshot saved bytes='
vgate_assert 03 serial-contains 'rx-goterm-03-ok'
vgate_assert 03 share-contains SETTINGS.TXT 'term_profile=day'
vgate_assert 03 share-contains SETTINGS.TXT 'theme=light'
vgate_assert 03 snapshot-archive 'snap-03-*.raw' tools/gate/spec-support/go-term.pyar assert-03-snapshot-01

vgate_file script-04.txt --shared u0-gotabwm

vgate_file script2-04.txt <<'EOF'
echo rx-goterm-04-ok
EOF

vgate_run 04 -- --display --input \
    --screen '$RUN_DIR/screen-04' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-04' \
    --script '$RUN_DIR/script-04.txt' \
    --script2 '$RUN_DIR/script2-04.txt' \
    --script2-after 'goterm: prompt' \
    --snapshot-after 'rx-goterm-04-ok' \
    --script-expect 'rx-goterm-04-ok' --timeout 300

vgate_assert 04 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 04 serial-contains 'gotabwm: mode live'
vgate_assert 04 serial-contains 'gotabwm: session load n=1 mode=restore'
vgate_assert 04 serial-contains 'gotabwm: session reexec n=1'
vgate_assert 04 serial-contains 'gotabwm: session exec GOTERM.ELF'
vgate_assert 04 serial-contains 'gotabwm: state restore id='
vgate_assert 04 serial-contains 'gotabwm: tokens theme=light'
vgate_assert 04 serial-contains 'goterm: open id='
vgate_assert 04 serial-contains 'goterm: attached'
vgate_assert 04 serial-contains 'goterm: profile day'
vgate_assert 04 serial-contains 'goterm: state restored'
vgate_assert 04 serial-absent 'goterm: state refused'
vgate_assert 04 serial-absent 'goterm: profile fallback'
vgate_assert 04 serial-contains 'goterm: prompt'
vgate_assert 04 serial-contains 'rx-goterm-04-ok'
vgate_assert 04 snapshot-archive 'snap-04-*.raw' tools/gate/spec-support/go-term.pyar assert-04-snapshot-01

# the daily loop, K=3
# The second chord batch waits for `goterm: find close` before Profile applies dusk by its
# dynamic row and cycles next/previous/next back through day (the serial receipts pin the active
# marker in both states), so the overlay-closing Esc can never swallow the next F10 in one tty
# read.
vgate_file script-seatd.txt <<'EOF'
vf rm SESSION.TABS
vf rm SESSION.PANES
vf rm SNAPSHOT.BUNDLE
vf rm SNAPSHOT.RESTORE
set GOMAXPROCS=1
wm
exec -u0 GOTABWM.ELF
EOF

vgate_file script2-d.txt --shared u0-goterm

vgate_file script3-d.txt <<'EOF'
clip
echo rx-d-clip-seen
EOF

vgate_setup_python_archive tools/gate/spec-support/go-term.pyar setup-03

vgate_run d1 -- --display --input \
    --screen '$RUN_DIR/screen-d1' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-d1' \
    --script '$RUN_DIR/script-seatd.txt' \
    --script2 '$RUN_DIR/script2-d.txt' \
    --script2-after 'gotabwm: present' \
    --input-string 'source DCLIP.SH'$'\n' \
    --input-string-after 'goterm: prompt' \
    --script3 '$RUN_DIR/script3-d.txt' \
    --script3-after 'goterm: line source DCLIP.SH' --script3-delay 1 \
    --input-chords 'ctrl-shift-v,return,ctrl-shift-f,s,e,e,k,1,5,4,d,escape,f10,v,f,s,e,e,k,1,5,4,d,return,escape' \
    --input-chords-after 'clip: echo row-alpha' \
    --input-chords2 'f10,p,return,f10,p,n,f10,p,v,f10,p,n,f10,e,p,return,f10,t,r,f10,t,r,e,c,h,o,space,d,f,i,n,return,e,c,h,o,space,d,d,u,n,return' \
    --input-chords2-after 'goterm: find close' \
    --snapshot-after 'goterm: line echo dfin' \
    --script-expect 'goterm: line echo ddun' --timeout 300

vgate_assert d1 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert d1 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert d1 serial-contains 'gotabwm: mode live'
vgate_assert d1 serial-contains 'gotabwm: present'
vgate_assert d1 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert d1 serial-contains 'goterm: attached'
vgate_assert d1 serial-contains 'goterm: prompt'
vgate_assert d1 serial-contains 'goterm: line source DCLIP.SH'
vgate_assert d1 serial-contains 'clip: echo row-alpha'
vgate_assert d1 serial-contains 'tty: paste 61 bytes'
vgate_assert d1 serial-contains 'goterm: menubar paste 49 bytes'
vgate_assert d1 serial-contains 'goterm: line echo row-alpha'
vgate_assert d1 serial-contains 'tty: search: '
vgate_assert d1 serial-contains 'goterm: menubar open'
vgate_assert d1 serial-contains 'goterm: menubar profiles *dusk day'
vgate_assert d1 serial-contains 'goterm: menubar profiles dusk *day'
vgate_assert d1 serial-contains 'goterm: menubar restart=stay'
vgate_assert d1 serial-contains 'goterm: menubar restart=exit'
vgate_assert d1 serial-contains 'goterm: find open'
vgate_assert d1 serial-contains 'goterm: find hit '
vgate_assert d1 serial-contains 'goterm: restart-policy exit'
vgate_assert d1 serial-contains 'goterm: restart-policy stay'
vgate_assert d1 serial-contains 'goterm: profile dusk'
vgate_assert d1 serial-contains 'goterm: profile day'
vgate_assert d1 serial-contains 'gotabwm: settings broadcast key=theme'
vgate_assert d1 serial-contains 'goterm: line echo dfin'
vgate_assert d1 serial-contains 'goterm: line echo ddun'
vgate_assert d1 share-contains SETTINGS.TXT 'term_profile=day'
vgate_assert d1 share-contains SETTINGS.TXT 'theme=light'
vgate_assert d1 share-contains SETTINGS.TXT 'term_restart=stay'
vgate_assert d1 python-archive tools/gate/spec-support/go-term.pyar assert-d1-python-01

vgate_assert d1 snapshot-archive 'snap-d1-*.raw' tools/gate/spec-support/go-term.pyar assert-d1-snapshot-01

vgate_run d2 -- --display --input \
    --screen '$RUN_DIR/screen-d2' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-d2' \
    --script '$RUN_DIR/script-seatd.txt' \
    --script2 '$RUN_DIR/script2-d.txt' \
    --script2-after 'gotabwm: present' \
    --input-string 'source DCLIP.SH'$'\n' \
    --input-string-after 'goterm: prompt' \
    --script3 '$RUN_DIR/script3-d.txt' \
    --script3-after 'goterm: line source DCLIP.SH' --script3-delay 1 \
    --input-chords 'ctrl-shift-v,return,ctrl-shift-f,s,e,e,k,1,5,4,d,escape,f10,v,f,s,e,e,k,1,5,4,d,return,escape' \
    --input-chords-after 'clip: echo row-alpha' \
    --input-chords2 'f10,p,return,f10,p,n,f10,p,v,f10,p,n,f10,e,p,return,f10,t,r,f10,t,r,e,c,h,o,space,d,f,i,n,return,e,c,h,o,space,d,d,u,n,return' \
    --input-chords2-after 'goterm: find close' \
    --snapshot-after 'goterm: line echo dfin' \
    --script-expect 'goterm: line echo ddun' --timeout 300

vgate_assert d2 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert d2 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert d2 serial-contains 'gotabwm: mode live'
vgate_assert d2 serial-contains 'gotabwm: present'
vgate_assert d2 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert d2 serial-contains 'goterm: attached'
vgate_assert d2 serial-contains 'goterm: prompt'
vgate_assert d2 serial-contains 'goterm: line source DCLIP.SH'
vgate_assert d2 serial-contains 'clip: echo row-alpha'
vgate_assert d2 serial-contains 'tty: paste 61 bytes'
vgate_assert d2 serial-contains 'goterm: menubar paste 49 bytes'
vgate_assert d2 serial-contains 'goterm: line echo row-alpha'
vgate_assert d2 serial-contains 'tty: search: '
vgate_assert d2 serial-contains 'goterm: menubar open'
vgate_assert d2 serial-contains 'goterm: menubar profiles *dusk day'
vgate_assert d2 serial-contains 'goterm: menubar profiles dusk *day'
vgate_assert d2 serial-contains 'goterm: menubar restart=stay'
vgate_assert d2 serial-contains 'goterm: menubar restart=exit'
vgate_assert d2 serial-contains 'goterm: find open'
vgate_assert d2 serial-contains 'goterm: find hit '
vgate_assert d2 serial-contains 'goterm: restart-policy exit'
vgate_assert d2 serial-contains 'goterm: restart-policy stay'
vgate_assert d2 serial-contains 'goterm: profile dusk'
vgate_assert d2 serial-contains 'goterm: profile day'
vgate_assert d2 serial-contains 'gotabwm: settings broadcast key=theme'
vgate_assert d2 serial-contains 'goterm: line echo dfin'
vgate_assert d2 serial-contains 'goterm: line echo ddun'
vgate_assert d2 share-contains SETTINGS.TXT 'term_profile=day'
vgate_assert d2 share-contains SETTINGS.TXT 'theme=light'
vgate_assert d2 share-contains SETTINGS.TXT 'term_restart=stay'
vgate_assert d2 python-archive tools/gate/spec-support/go-term.pyar assert-d2-python-01

vgate_assert d2 snapshot-archive 'snap-d2-*.raw' tools/gate/spec-support/go-term.pyar assert-d1-snapshot-01

vgate_run d3 -- --display --input \
    --screen '$RUN_DIR/screen-d3' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-d3' \
    --script '$RUN_DIR/script-seatd.txt' \
    --script2 '$RUN_DIR/script2-d.txt' \
    --script2-after 'gotabwm: present' \
    --input-string 'source DCLIP.SH'$'\n' \
    --input-string-after 'goterm: prompt' \
    --script3 '$RUN_DIR/script3-d.txt' \
    --script3-after 'goterm: line source DCLIP.SH' --script3-delay 1 \
    --input-chords 'ctrl-shift-v,return,ctrl-shift-f,s,e,e,k,1,5,4,d,escape,f10,v,f,s,e,e,k,1,5,4,d,return,escape' \
    --input-chords-after 'clip: echo row-alpha' \
    --input-chords2 'f10,p,return,f10,p,n,f10,p,v,f10,p,n,f10,e,p,return,f10,t,r,f10,t,r,e,c,h,o,space,d,f,i,n,return,e,c,h,o,space,d,d,u,n,return' \
    --input-chords2-after 'goterm: find close' \
    --snapshot-after 'goterm: line echo dfin' \
    --script-expect 'goterm: line echo ddun' --timeout 300

vgate_assert d3 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert d3 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert d3 serial-contains 'gotabwm: mode live'
vgate_assert d3 serial-contains 'gotabwm: present'
vgate_assert d3 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert d3 serial-contains 'goterm: attached'
vgate_assert d3 serial-contains 'goterm: prompt'
vgate_assert d3 serial-contains 'goterm: line source DCLIP.SH'
vgate_assert d3 serial-contains 'clip: echo row-alpha'
vgate_assert d3 serial-contains 'tty: paste 61 bytes'
vgate_assert d3 serial-contains 'goterm: menubar paste 49 bytes'
vgate_assert d3 serial-contains 'goterm: line echo row-alpha'
vgate_assert d3 serial-contains 'tty: search: '
vgate_assert d3 serial-contains 'goterm: menubar open'
vgate_assert d3 serial-contains 'goterm: menubar profiles *dusk day'
vgate_assert d3 serial-contains 'goterm: menubar profiles dusk *day'
vgate_assert d3 serial-contains 'goterm: menubar restart=stay'
vgate_assert d3 serial-contains 'goterm: menubar restart=exit'
vgate_assert d3 serial-contains 'goterm: find open'
vgate_assert d3 serial-contains 'goterm: find hit '
vgate_assert d3 serial-contains 'goterm: restart-policy exit'
vgate_assert d3 serial-contains 'goterm: restart-policy stay'
vgate_assert d3 serial-contains 'goterm: profile dusk'
vgate_assert d3 serial-contains 'goterm: profile day'
vgate_assert d3 serial-contains 'gotabwm: settings broadcast key=theme'
vgate_assert d3 serial-contains 'goterm: line echo dfin'
vgate_assert d3 serial-contains 'goterm: line echo ddun'
vgate_assert d3 share-contains SETTINGS.TXT 'term_profile=day'
vgate_assert d3 share-contains SETTINGS.TXT 'theme=light'
vgate_assert d3 share-contains SETTINGS.TXT 'term_restart=stay'
vgate_assert d3 python-archive tools/gate/spec-support/go-term.pyar assert-d2-python-01

vgate_assert d3 snapshot-archive 'snap-d3-*.raw' tools/gate/spec-support/go-term.pyar assert-d1-snapshot-01

# notify-on-finish
# The boot recipe is leg 03's — SESSION.TABS/PANES are removed so the seat comes up live, never
# restore.

vgate_file script-seat5.txt <<'EOF'
vf rm SESSION.TABS
vf rm SESSION.PANES
set GOMAXPROCS=1
wm
exec -u0 GOTABWM.ELF
EOF

vgate_file script2-05.txt --shared u0-goterm

vgate_file script3-05.txt --shared dui-cycle

vgate_run 05 -- --display --input \
    --screen '$RUN_DIR/screen-05' \
    --via-virtio \
    --script '$RUN_DIR/script-seat5.txt' \
    --script2 '$RUN_DIR/script2-05.txt' \
    --script2-after 'gotabwm: present' \
    --input-chords 's,l,e,e,p,space,6,return,s,l,e,e,p,space,7,return,c,d,space,/,d,a,t,a,return' \
    --input-chords-after 'goterm: prompt' \
    --script3 '$RUN_DIR/script3-05.txt' \
    --script3-after 'goterm: line sleep 7' \
    --script3-delay 5 \
    --pointer-virtio '112,702,d;112,702,u' \
    --pointer-virtio-after 'gotabwm: notify paint id=' \
    --script-expect 'gotabwm: notify dismiss id=' --timeout 300

vgate_assert 05 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 05 serial-contains 'gotabwm: mode live'
vgate_assert 05 serial-contains 'gotabwm: present'
vgate_assert 05 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 05 serial-contains 'goterm: attached'
vgate_assert 05 serial-contains 'goterm: prompt'
vgate_assert 05 serial-contains 'goterm: line sleep 6'
vgate_assert 05 serial-contains 'goterm: line sleep 7'
vgate_assert 05 serial-contains 'goterm: line cd /data'
# The blur landed while sleep 7 still owned the foreground.
vgate_assert 05 serial-contains 'dui: cycle focused='
vgate_assert 05 serial-contains 'goterm: notify sent sleep exited st=0 in '
vgate_assert 05 serial-absent 'goterm: notify refused'
vgate_assert 05 serial-contains 'gotabwm: notify paint id='
vgate_assert 05 serial-contains 'gotabwm: notify dismiss id='
vgate_assert 05 serial-contains 'gotabwm: tab focus id='
vgate_assert 05 serial-contains 'gotabwm: host focus id='

# The ordering + silence + identity proof in one pass: sleep 6 finished focused and posted
# nothing; the blur sat inside sleep 7's run; the toast that posted is sleep 7's — same window
# id queued, painted, dismissed and refocused — and cd /data's blurred-but-fast exit earned
# nothing either.
vgate_assert 05 python-archive tools/gate/spec-support/go-term.pyar assert-05-python-01

vgate_file script2-09.txt --shared goterm

vgate_file script3-09.txt <<'EOFS'
dui close 2
echo rx-goterm-menu-ok
EOFS

vgate_run 09 -- \
    --screen '$RUN_DIR/screen-09' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2-09.txt' --script2-after 'tabwm: sidebar-rendered' \
    --input-chords 'f10,right,right,down,return' \
    --input-chords-after 'goterm: prompt' \
    --script3 '$RUN_DIR/script3-09.txt' --script3-after 'goterm: hints n=' \
    --script-expect 'rx-goterm-menu-ok' --timeout 240

vgate_assert 09 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 09 serial-contains 'goterm: menubar open'
vgate_assert 09 serial-contains 'goterm: hints n=59'
vgate_assert 09 serial-contains 'goterm: close'
vgate_assert 09 serial-contains 'rx-goterm-menu-ok'

# ctrl-shift-g must ride batch 1 alone: the bar opens only on a single-byte BEL read, and coalesced input stays editor input.
# Batch 2 must end on escape: the bar consumes Esc and drops the rest of that read buffer, so post-close input in the same read dies silently.
# Hit row/top are corpus coordinates relative to the fold (negative means scrollback above the visible grid).

vgate_file script2-06.txt --shared u0-goterm

vgate_file script3-06.txt <<'EOF'
echo rx-goterm-find-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/go-term.pyar setup-04

vgate_run 06 -- --display --input \
    --screen '$RUN_DIR/screen-06' \
    --via-virtio \
    --script '$RUN_DIR/script-seat5.txt' \
    --script2 '$RUN_DIR/script2-06.txt' \
    --script2-after 'gotabwm: present' \
    --input-string $'source SEED191A.SH\n' \
    --input-string-after 'goterm: prompt' \
    --input-chords 'ctrl-shift-g' \
    --input-chords-after 'goterm: done status=0' \
    --input-chords2 's,e,e,d,1,9,1,a,return,n,N,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,tab,escape' \
    --input-chords2-after 'goterm: find open' \
    --pointer-virtio '320,200;320,200,w+5' \
    --pointer-virtio-after 'goterm: find hit  cur=2/60' \
    --screenshot-after 'goterm: find hit  cur=2/60' \
    --screenshot-after-delay 5 \
    --script3 '$RUN_DIR/script3-06.txt' \
    --script3-after 'goterm: find close' \
    --script-expect 'rx-goterm-find-ok' --timeout 300

vgate_assert 06 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 06 serial-contains 'gotabwm: present'
vgate_assert 06 serial-contains 'exec: loaded GOTERM.ELF'
vgate_assert 06 serial-contains 'goterm: attached'
vgate_assert 06 serial-contains 'goterm: prompt'
vgate_assert 06 serial-contains 'goterm: line source SEED191A.SH'
vgate_assert 06 serial-contains 'goterm: find open'
vgate_assert 06 serial-contains 'goterm: find n='
vgate_assert 06 serial-contains 'goterm: find hit '
vgate_assert 06 serial-contains 'goterm: find close'
vgate_assert 06 serial-contains 'rx-goterm-find-ok'
# the focused half of the dispatch assert — the chord is GOTERM's own app-scope row, so no seat
# row may fire alongside it.
vgate_assert 06 serial-absent 'gotabwm: freeze id='
vgate_assert 06 serial-absent 'gotabwm: thaw id='
# The whole chain in order, with the counts and geometry proven: open after the seed's done
# marker, the live count climbing to 60 (seeded rows only — the typed lines never contain the
# token), the first Step landing on a hit BELOW the fold (row<0: scrollback), the n/N cycle (cur
# 1 -> 2 -> 1), close, then the script's own receipt.
vgate_assert 06 python-archive tools/gate/spec-support/go-term.pyar assert-06-python-01
vgate_assert 06 snapshot-archive 'screen-06-after' tools/gate/spec-support/go-term.pyar assert-06-snapshot-01
