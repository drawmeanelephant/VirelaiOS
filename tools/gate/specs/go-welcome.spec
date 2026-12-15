# go-welcome.spec — GOWELCOME acceptance under the live Go seat.
# It covers read-only tour state restore, the interactive TRY flow, and the Help button's
# real GOHELP open chain.
# Only the read profile starts dismissed. Each TRY profile gets one
# first-boot instance so the seat routes input to the intended tour.

vgate_name go-welcome "M195b #3307 + #3769: GOWELCOME.ELF — read walk + try-it steps, done screen (MSC_CELB), envelope round-trip"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script-01.txt <<'EOF'
echo rx-go-welcome-boot
EOF

vgate_file script2-01.txt <<'EOF'
set GOMAXPROCS=1
exec GOWELCOME.ELF --read
EOF

vgate_file script3-01.txt <<'EOF'
echo rx-go-welcome-restored
EOF

vgate_file script-02.txt <<'EOF'
echo rx-go-welcome-try
EOF

vgate_file script3-02.txt <<'EOF'
echo rx-go-welcome-done
EOF

vgate_file script-03.txt <<'EOF'
echo rx-go-welcome-boot3
EOF

vgate_file script3-03.txt <<'EOF'
echo rx-go-welcome-help
EOF

vgate_setup_python_archive tools/gate/spec-support/go-welcome.pyar setup-01

vgate_run 01 -- \
    --screen '$RUN_DIR/welcome-screen' --cvc-file '$RUN_DIR/read' \
    --via-virtio \
    --script '$RUN_DIR/script-01.txt' \
    --script2 '$RUN_DIR/script2-01.txt' \
    --script2-after 'gotabwm: mode live' \
    --input-chords 'right' \
    --input-chords-after 'gowelcome: ready' \
    --input-chords2 'ctrl-shift-w,ctrl-shift-t' \
    --input-chords2-after 'gowelcome: step 1' \
    --script3 '$RUN_DIR/script3-01.txt' \
    --script3-after 'gowelcome: state restored' \
    --script-expect 'rx-go-welcome-restored' --timeout 300

vgate_assert 01 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 01 serial-contains 'gotabwm: mode live'
vgate_assert 01 serial-contains 'exec: loaded GOWELCOME.ELF'
vgate_assert 01 serial-absent 'gotabwm: welcome tour'
vgate_assert 01 serial-contains 'gowelcome: open id='
vgate_assert 01 serial-contains 'gowelcome: declare accepted'
vgate_assert 01 serial-contains 'gowelcome: present'
vgate_assert 01 serial-contains 'gowelcome: ready'

vgate_assert 01 serial-contains 'gowelcome: mode read'

vgate_assert 01 serial-contains 'gowelcome: mascot qoi 64x64'

vgate_assert 01 serial-contains 'gowelcome: step 1'

vgate_assert 01 serial-contains 'gotabwm: state ask id='
vgate_assert 01 serial-contains 'gowelcome: state saved step=1'
vgate_assert 01 serial-contains 'gotabwm: state save id='
vgate_assert 01 serial-contains ' ver=1'
vgate_assert 01 serial-contains 'gotabwm: tab close id='
vgate_assert 01 serial-contains 'gowelcome: close'
vgate_assert 01 serial-contains 'gowelcome OK'

vgate_assert 01 serial-contains 'gotabwm: reopen GOWELCOME.ELF'
vgate_assert 01 serial-contains 'gotabwm: state restore id='
vgate_assert 01 serial-contains 'gowelcome: state restored step=1'
vgate_assert 01 serial-contains 'rx-go-welcome-restored'

vgate_assert 01 serial-absent 'gowelcome: state refused'
vgate_assert 01 serial-absent 'gotabwm: state drop'

# Avoid Esc: it can race a modal focus grab and quit the app. Terminal geometry: the 512x384
# canvas scales x2.5/y1.875 into 1280x720; natural (309,308,91,48) -> centre (886,622).
vgate_run 02 -- \
    --screen '$RUN_DIR/welcome-try-screen' \
    --via-virtio \
    --script '$RUN_DIR/script-02.txt' \
    --pointer-virtio '886,622,d;886,622,u' \
    --pointer-virtio-after 'gowelcome: ready' \
    --input-chords 'ctrl-space,ctrl-space' \
    --input-chords-after 'gowelcome: try 1 armed' \
    --input-chords2 'a' \
    --input-chords2-after 'gotabwm: launcher dismiss' \
    --script3 '$RUN_DIR/script3-02.txt' \
    --script3-after 'gowelcome OK' \
    --script-expect 'rx-go-welcome-done' --timeout 300

vgate_assert 02 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 02 serial-contains 'gotabwm: mode live'

vgate_assert 02 serial-contains 'gotabwm: welcome tour'
vgate_assert 02 serial-contains 'gowelcome: open id='
vgate_assert 02 serial-contains 'gowelcome: declare accepted'
vgate_assert 02 serial-contains 'gowelcome: present'
vgate_assert 02 serial-contains 'gowelcome: mode try'
vgate_assert 02 serial-contains 'gowelcome: try 0 armed'
vgate_assert 02 serial-contains 'gowelcome: ready'

vgate_assert 02 serial-contains 'gowelcome: launch fail GOTERM.ELF'
vgate_assert 02 serial-contains 'gowelcome: try 0 done press'
vgate_assert 02 serial-contains 'gowelcome: try 1 armed'

vgate_assert 02 serial-contains 'gotabwm: launcher focus sink='
vgate_assert 02 serial-contains 'gowelcome: try 1 done blur'
vgate_assert 02 serial-contains 'gotabwm: launcher dismiss'

vgate_assert 02 serial-contains 'gowelcome: skip all'
vgate_assert 02 serial-contains 'gowelcome: close'
vgate_assert 02 serial-absent 'gowelcome: done'
vgate_assert 02 share-equals GOWELCOME.STATE skipped-all
vgate_assert 02 serial-contains 'rx-go-welcome-done'


# --- run 03: the designed Help button ---
# GOHELP is really staged, so activation evidence is its own open chain; in-guest exec never
# prints the monitor's `exec: loaded`. Help geometry: natural (408,308,91,48) -> centre (1134,622).
vgate_run 03 -- \
    --screen '$RUN_DIR/welcome-help-screen' --cvc-file '$RUN_DIR/help' \
    --via-virtio \
    --script '$RUN_DIR/script-03.txt' \
    --pointer-virtio '1134,622,d;1134,622,u' \
    --pointer-virtio-after 'gowelcome: ready' \
    --script3 '$RUN_DIR/script3-03.txt' \
    --script3-after 'gohelp: ready' \
    --script-expect 'rx-go-welcome-help' --timeout 300

vgate_assert 03 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 03 serial-contains 'gotabwm: mode live'
vgate_assert 03 serial-contains 'gotabwm: welcome tour'
vgate_assert 03 serial-contains 'gowelcome: open id='
vgate_assert 03 serial-contains 'gowelcome: mode try'
vgate_assert 03 serial-contains 'gowelcome: ready'

vgate_assert 03 serial-contains 'gowelcome: launch GOHELP.ELF'
vgate_assert 03 serial-contains 'gowelcome: try 0 done press'
vgate_assert 03 serial-absent 'gowelcome: launch fail'

vgate_assert 03 serial-contains 'gohelp: open id='
vgate_assert 03 serial-contains 'gohelp: catalog n='
vgate_assert 03 serial-contains 'gohelp: ready'
vgate_assert 03 serial-contains 'gowelcome: try 1 done blur'
vgate_assert 03 serial-contains 'rx-go-welcome-help'

# Advancing each step individually reaches the end without claiming success.
vgate_run 04 -- \
    --screen '$RUN_DIR/welcome-partial-screen' --cvc-file '$RUN_DIR/partial' \
    --via-virtio --script '$RUN_DIR/script-02.txt' \
    --input-chords 's,s,s,s,s,s' --input-chords-after 'gowelcome: ready' \
    --script3 '$RUN_DIR/script3-02.txt' \
    --script3-after 'gowelcome: done mascot qoi' \
    --script-expect 'rx-go-welcome-done' --timeout 120
vgate_assert 04 serial-contains 'gowelcome: try 3 skip'
vgate_assert 04 serial-contains 'gowelcome: done tried=0 skipped=6'
vgate_assert 04 serial-contains 'gowelcome: done mascot qoi 64x64'
