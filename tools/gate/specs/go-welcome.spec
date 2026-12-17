# go-welcome.spec — GOWELCOME acceptance under the live Go seat.
# Read and direct practice start dismissed. Fresh profiles enter the
# introduction from the desktop or from a live Terminal with pending input.

vgate_name go-welcome "GOWELCOME.ELF: restore, Files practice, local feedback, skips and Help"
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

vgate_file direct-try.txt <<'EOF'
exec GOWELCOME.ELF --try
EOF

vgate_file sentinel.txt <<'EOF'
dui
clip sentinel
EOF

vgate_file check-clip.txt <<'EOF'
dui
clip
EOF

vgate_file returned.txt <<'EOF'
dui
echo rx-welcome-return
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

# No Files binary. Try the Files shortcut, retry availability, discard a
# preview, then skip all only after the monitor reads the original clipboard.
vgate_run 02 -- \
    --screen '$RUN_DIR/welcome-try-screen' \
    --via-virtio \
    --script '$RUN_DIR/direct-try.txt' --script-after 'gotabwm: present' \
    --script2 '$RUN_DIR/sentinel.txt' --script2-after 'gowelcome: ready' \
    --input-chords '2,1,r,r,i,d' \
    --input-chords-after 'clip: stored 8 bytes' \
    --input-chords2 'a' \
    --input-chords2-after 'clip: sentinel' \
    --script3 '$RUN_DIR/check-clip.txt' \
    --script3-after 'gowelcome: note discarded' \
    --script-expect 'gowelcome OK' --timeout 120

vgate_assert 02 serial-absent 'gowelcome: launch fail GOFILES.ELF'
vgate_assert 02 serial-absent 'gowelcome: launch GOFILES.ELF'
vgate_assert 02 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 02 serial-contains 'gotabwm: mode live'

vgate_assert 02 serial-absent 'gotabwm: welcome tour'
vgate_assert 02 serial-absent 'gowelcome: mode intro'
vgate_assert 02 serial-contains 'gowelcome: open id='
vgate_assert 02 serial-contains 'gowelcome: declare accepted'
vgate_assert 02 serial-contains 'gowelcome: present'
vgate_assert 02 serial-contains 'gowelcome: mode try'
vgate_assert 02 serial-contains 'gowelcome: try 0 armed'
vgate_assert 02 serial-contains 'gowelcome: ready'

vgate_assert 02 serial-exact 'gowelcome: unavailable GOFILES.ELF' 1
vgate_assert 02 serial-exact 'gowelcome: launch fail GOSET.ELF' 1
vgate_assert 02 serial-count 'gowelcome: check Files unavailable in Apps.' 3
vgate_assert 02 serial-contains 'gowelcome: note preview'
vgate_assert 02 serial-contains 'gowelcome: note discarded'
vgate_assert 02 serial-contains 'clip: sentinel'
# The first present allocates both seat windows before the direct launch.
vgate_assert 02 serial-contains 'gowelcome: open id=4'
vgate_assert 02 serial-count 'dui: windows=7 focused=4 ' 2
vgate_assert 02 serial-count 'visible=1 z=5 owner=2 ws=0 ' 2
vgate_assert 02 serial-absent 'gowelcome: note copied'
vgate_assert 02 serial-absent 'gotabwm: sel pub'
vgate_assert 02 serial-absent 'gowelcome: try 1 armed'
vgate_assert 02 serial-absent 'gofiles: open'
vgate_assert 02 serial-absent 'gotabwm: tab close'

vgate_assert 02 serial-contains 'gowelcome: skip all'
vgate_assert 02 serial-contains 'gowelcome: close'
vgate_assert 02 serial-absent 'gowelcome: done'
vgate_assert 02 share-equals GOWELCOME.STATE skipped-all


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
vgate_assert 03 serial-contains 'gowelcome: mode intro'
vgate_assert 03 serial-contains 'gowelcome: ready'

vgate_assert 03 serial-contains 'gowelcome: launch GOHELP.ELF'
vgate_assert 03 serial-absent 'gowelcome: try 1 armed'
vgate_assert 03 serial-absent 'gowelcome: launch fail'

vgate_assert 03 serial-contains 'gohelp: open id='
vgate_assert 03 serial-contains 'gohelp: catalog n='
vgate_assert 03 serial-contains 'gohelp: ready'
vgate_assert 03 serial-absent 'gowelcome: done'
vgate_assert 03 serial-contains 'rx-go-welcome-help'

# Advancing each step individually reaches the end without claiming success.
vgate_run 04 -- \
    --screen '$RUN_DIR/welcome-partial-screen' --cvc-file '$RUN_DIR/partial' \
    --via-virtio --script '$RUN_DIR/script-02.txt' \
    --input-chords 'f,s,s,s,s,s,s' --input-chords-after 'gowelcome: ready' \
    --script3 '$RUN_DIR/script3-02.txt' \
    --script3-after 'gowelcome: done mascot qoi' \
    --script-expect 'rx-go-welcome-done' --timeout 120
vgate_assert 04 serial-contains 'gowelcome: try 3 skip'
vgate_assert 04 serial-contains 'gowelcome: done tried=0 skipped=6'
vgate_assert 04 serial-contains 'gowelcome: done mascot qoi 64x64'

# Each input batch depends on a receipt from the actual surface. Only
# Welcome can receive T after Files closes; focus alone never advances it.
vgate_run 05 -- \
    --screen '$RUN_DIR/welcome-files-screen' --cvc-file '$RUN_DIR/files' \
    --via-virtio --script '$RUN_DIR/script-02.txt' \
    --input-chords 'f,i,c,ctrl-space,f,i,l,e,s,return' --input-chords-after 'gowelcome: ready' \
    --input-chords2 'ctrl-shift-w' --input-chords2-after 'gofiles: ready' \
    --input-string 't' --input-string-after 'gofiles OK' \
    --script3 '$RUN_DIR/returned.txt' --script3-after 'gowelcome: try 1 armed' \
    --script-expect 'rx-welcome-return' --timeout 120
vgate_assert 05 serial-contains 'gowelcome: open id=3'
vgate_assert 05 serial-contains 'gotabwm: welcome tour'
vgate_assert 05 serial-exact 'gowelcome: mode intro' 1
vgate_assert 05 serial-exact 'gowelcome: mode try' 1
vgate_assert 05 serial-contains 'gowelcome: note copied'
vgate_assert 05 serial-exact 'gotabwm: sel pub id=3 len=85' 1
vgate_assert 05 serial-contains 'gowelcome: check Files listed; task not verified.'
vgate_assert 05 serial-contains 'gotabwm: launcher presented'
vgate_assert 05 serial-contains 'gotabwm: launcher filter q=files'
vgate_assert 05 serial-contains 'gotabwm: launcher exec GOFILES.ELF'
vgate_assert 05 serial-exact 'gofiles: present' 1
vgate_assert 05 serial-contains 'gofiles: open id='
vgate_assert 05 serial-contains 'gotabwm: tab close id='
vgate_assert 05 serial-count 'gotabwm: tab focus id=3' 2
vgate_assert 05 serial-contains 'dui: windows=7 focused=3 '
vgate_assert 05 serial-contains 'gofiles OK'
vgate_assert 05 serial-contains 'gowelcome: try 0 self-reported'
vgate_assert 05 serial-absent 'gowelcome: done'

# Type the first letter before Take a tour and only the suffix on return.
# A lost or duplicated key cannot produce the command that reopens Welcome.
vgate_run 06 -- \
    --screen '$RUN_DIR/welcome-terminal-screen' --cvc-file '$RUN_DIR/terminal' \
    --via-virtio --script '$RUN_DIR/script-01.txt' \
    --input-chords 'o' --input-chords-after 'goterm: prompt' \
    --pointer-virtio '410,702,d;410,702,u' --pointer-virtio-after 'gotabwm: key' \
    --input-chords2 'f,t,escape' --input-chords2-after 'gowelcome: ready' \
    --input-string $'rient start\n' --input-string-after 'gotabwm: welcome return id=' \
    --script-expect 'gowelcome: replay ready' --timeout 120
vgate_assert 06 serial-exact 'gotabwm: startup terminal presented' 1
vgate_assert 06 serial-exact 'gotabwm: orient hint' 1
vgate_assert 06 serial-absent 'gotabwm: welcome tour'
vgate_assert 06 serial-exact 'gowelcome: mode intro' 2
vgate_assert 06 serial-exact 'gowelcome: mode terminal' 1
vgate_assert 06 serial-exact 'gowelcome: ready' 2
vgate_assert 06 serial-exact 'gowelcome: close' 1
vgate_assert 06 serial-contains 'gotabwm: welcome return id='
vgate_assert 06 serial-exact 'goterm: line orient start' 1
vgate_assert 06 serial-exact 'gowelcome: replay ready' 1
vgate_assert 06 serial-absent 'gowelcome: mode try'
vgate_assert 06 serial-absent 'gowelcome: launch '
vgate_assert 06 serial-absent 'gowelcome: done'
