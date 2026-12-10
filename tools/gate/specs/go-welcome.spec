# go-welcome.spec — GOWELCOME acceptance under the live Go seat.
# It covers read-only tour state restore, the interactive TRY flow, and the Help button's
# real GOHELP open chain.
# TRY relies on the seat's first-boot autostart producing exactly one instance; monitor exec
# would create a second target and invalidate chord routing.
# Rows whose evidence cannot be driven in the boot are intentionally skipped; the launcher
# button click is the final row's pointer evidence.
# The done-flag behavior is pinned by host tests because this gate's evidence is serial
# markers, not repeated close/reopen cycles.

vgate_name go-welcome "M195b #3307 + #3769: GOWELCOME.ELF — read walk + try-it steps, done screen (MSC_CELB), envelope round-trip"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script-01.txt <<'EOF'
echo rx-go-welcome-boot
EOF

# GOMAXPROCS=1 is the run-22 (go-wm-default) Go-runtime headroom setting,
# kept for this app's exec.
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

# The seat autostarts (wm=gotabwm default); exec GOWELCOME --read once the
# seat is live. chords1 walks the tour one step once its ready marker says
# the frame settled; chords2 closes then reopens once the step marker
# proves the advance landed; script3 rides the restore marker.
vgate_run 01 -- \
    --screen '$RUN_DIR/welcome-screen' \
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
vgate_assert 01 serial-contains 'gowelcome: open id='
vgate_assert 01 serial-contains 'gowelcome: declare accepted'
vgate_assert 01 serial-contains 'gowelcome: present'
vgate_assert 01 serial-contains 'gowelcome: ready'
# The --read argv names the flow — the autostart instance (try) prints
# its own 'mode try', and this assert names the exec'd one.
vgate_assert 01 serial-contains 'gowelcome: mode read'
# M203 (#3338): the delivered wave pose decoded off the share.
vgate_assert 01 serial-contains 'gowelcome: mascot qoi 64x64'

# The advance: one arrow press walks the tour off its first row.
vgate_assert 01 serial-contains 'gowelcome: step 1'

# Close: the seat's ask is answered (appver-1 envelope staged and stored),
# then the tab close lands.
vgate_assert 01 serial-contains 'gotabwm: state ask id='
vgate_assert 01 serial-contains 'gowelcome: state saved step=1'
vgate_assert 01 serial-contains 'gotabwm: state save id='
vgate_assert 01 serial-contains ' ver=1'
vgate_assert 01 serial-contains 'gotabwm: tab close id='
vgate_assert 01 serial-contains 'gowelcome: close'
vgate_assert 01 serial-contains 'gowelcome OK'

# Reopen: the seat re-execs the recorded bin, restore_state hands the blob
# back (its own copy is consumed on staging), and the app reports the
# round-trip — the tour resumes on the step the close saved.
vgate_assert 01 serial-contains 'gotabwm: reopen GOWELCOME.ELF'
vgate_assert 01 serial-contains 'gotabwm: state restore id='
vgate_assert 01 serial-contains 'gowelcome: state restored step=1'
vgate_assert 01 serial-contains 'rx-go-welcome-restored'

vgate_assert 01 serial-absent 'gowelcome: state refused'
vgate_assert 01 serial-absent 'gotabwm: state drop'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'

# Boot two: the autostart tour is the only instance — every chord lands
# on the same window. The choreography avoids Esc entirely (an Esc that
# races a modal's focus grab lands on the app, where it is the quit
# verb): the launcher toggles shut on a second ctrl-space, and the 'a'
# verb skips everything still pending once focus is home.
#
#   ready             -> pointer-virtio click on the Terminal button
#                        (press evidence -> try 0 done press, try 1
#                        armed; the exec refuses — GOTERM is not staged)
#   try 1 armed       -> chords1: ctrl-space,ctrl-space (the sink takes
#                        focus -> try 1 done blur; the toggle dismisses
#                        and restores it)
#   launcher dismiss  -> chords2: a (skip-all — each remaining row
#                        named; the unobservable drag can only ever
#                        take this path)
#   done mascot qoi   -> script3's echo ends the run
#
# Button geometry: the seat proposes the full 1280x720 viewport, so the
# 512x384 natural canvas scales x2.5/y1.875 — the launcher row divides
# the 488-wide content into five 91-wide buttons, so the Terminal
# button's natural (309,308,91,48) lands at screen (772,577,227,90),
# centre (886,622).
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
    --script3-after 'gowelcome: done mascot qoi' \
    --script-expect 'rx-go-welcome-done' --timeout 300

vgate_assert 02 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 02 serial-contains 'gotabwm: mode live'
# M122b: the LIVE first-boot autostart opened the tour itself — no
# monitor exec, so this run has exactly one instance.
vgate_assert 02 serial-contains 'gotabwm: welcome tour'
vgate_assert 02 serial-contains 'gowelcome: open id='
vgate_assert 02 serial-contains 'gowelcome: declare accepted'
vgate_assert 02 serial-contains 'gowelcome: present'
vgate_assert 02 serial-contains 'gowelcome: mode try'
vgate_assert 02 serial-contains 'gowelcome: try 0 armed'
vgate_assert 02 serial-contains 'gowelcome: ready'

# The press: GOTERM.ELF is not staged on this share, so the exec's own
# refusal line reports it — the button push itself is the step's
# evidence, and it counts.
vgate_assert 02 serial-contains 'gowelcome: launch fail GOTERM.ELF'
vgate_assert 02 serial-contains 'gowelcome: try 0 done press'
vgate_assert 02 serial-contains 'gowelcome: try 1 armed'

# The blur: the launcher's focus sink took the keys — the armed row's
# own report names the observed event, and the toggle's dismiss hands
# focus home.
vgate_assert 02 serial-contains 'gotabwm: launcher focus sink='
vgate_assert 02 serial-contains 'gowelcome: try 1 done blur'
vgate_assert 02 serial-contains 'gotabwm: launcher dismiss'

# The honest skip: the rail-drag row is unobservable by declaration —
# the skip-all verb names it, and every other pending row, on the wire.
vgate_assert 02 serial-contains 'gowelcome: try 3 skip'

# Completion: the observed counts (the seat's blur delivery decides how
# many rows tried vs skipped, so the pin is the reported line, not a
# guessed number), then the done screen's MSC_CELB decode receipt
# (#3687's mascot convention).
vgate_assert 02 serial-contains 'gowelcome: done tried='
vgate_assert 02 serial-contains 'gowelcome: done mascot qoi 64x64'
vgate_assert 02 serial-contains 'rx-go-welcome-done'

vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'

# --- #3790 run 03: the designed Help button -------------------------------
#
# The autostart tour is again the only instance. GOHELP.ELF is staged on
# this share (the setup loop above), so the click's exec runs for real:
# the launch receipt, then the opened app's own markers, are the
# activation evidence — an in-guest exec never prints the monitor's
# `exec: loaded` (the go-wm-default run-22 comment's rule), so the pin is
# `gohelp:`'s open chain. The new tab taking focus is also a blur the
# next armed row counts.
#
# Button geometry, same math as run 02: five 91-wide buttons over the
# 488-wide content put Help at natural (408,308,91,48), screen
# (1020,577,227,90) — centre (1134,622).
vgate_run 03 -- \
    --screen '$RUN_DIR/welcome-help-screen' \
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

# The press on Help: the launch receipt names the bin, the armed row
# counts the press, and no refusal line ever prints — GOHELP was staged.
vgate_assert 03 serial-contains 'gowelcome: launch GOHELP.ELF'
vgate_assert 03 serial-contains 'gowelcome: try 0 done press'
vgate_assert 03 serial-absent 'gowelcome: launch fail'

# The activation: the exec'd browser runs its own boot chain on the seat
# (open -> catalog -> ready), and its tab grab is the blur that resolves
# the tour's next armed row.
vgate_assert 03 serial-contains 'gohelp: open id='
vgate_assert 03 serial-contains 'gohelp: catalog n='
vgate_assert 03 serial-contains 'gohelp: ready'
vgate_assert 03 serial-contains 'gowelcome: try 1 done blur'
vgate_assert 03 serial-contains 'rx-go-welcome-help'

vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'
