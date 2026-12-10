# go-a11y.spec — class-B gate for GOA11Y.ELF under the live Go seat.
# Run 01 proves focus narration and speech end to end: announce markers, queued SAY
# intents, the gotabwm hostint handoff, and host-speech receipts in order.
# GODEMO must declare after GOA11Y or it steals focus/input. Exec order is concurrent,
# not declare order, so GODEMO is marker-gated on GOA11Y's accepted declare.
# Run 02 is the combined acceptance boot: live seat outline, ordered focus narration,
# reduce-motion reaching GOVIEW, and GOEDIT outline decode; vgate_repeat supplies K=3.
# The armed share persists across repeats, so the trailing python iteration hygiene is load-bearing.

vgate_name go-a11y "M197b #3382: GOA11Y narration verbs — announce order + speak path over VHI1, first owning gate; M197e #3420: the four-leg a11y journey; #4079 deep-outline scrolling, K=3"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 3 BOOTS

vgate_file script-01.txt <<'EOF'
exec GOTABWM.ELF
EOF

vgate_file script2-01.txt <<'EOF'
dui focus 0
exec GOA11Y.ELF -announce -say
EOF

vgate_file script3-01.txt <<'EOF'
echo rx-go-a11y-done
EOF

vgate_setup_python_archive tools/gate/spec-support/go-a11y.pyar setup-01

vgate_run 01 -- \
    --screen '$RUN_DIR/screen-01' \
    --via-virtio \
    --host-speech \
    --script '$RUN_DIR/script-01.txt' \
    --script2 '$RUN_DIR/script2-01.txt' \
    --script2-after 'gotabwm: hostint armed' \
    --host-serial-send 'exec GODEMO.ELF' \
    --host-cmd-after 'goa11y: declare accepted:send-serial' \
    --input-chords 'escape,f10,down,right,right,e,tab,down,down,right,return' \
    --input-chords-after 'godialog: painted' \
    --script3 '$RUN_DIR/script3-01.txt' \
    --script3-after 'goa11y: announce row 3 of 64' \
    --script-expect 'rx-go-a11y-done' --timeout 300

# --- the seat + the armed speech lane ---
vgate_assert 01 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 01 serial-contains 'gotabwm: registered'
vgate_assert 01 serial-contains 'gotabwm: mode live'
vgate_assert 01 serial-contains 'gotabwm: hostint armed epoch='
vgate_assert 01 serial-contains 'lanes=speech'

# --- the reader + the hosted demo ---
vgate_assert 01 serial-contains 'exec: loaded GOA11Y.ELF'
vgate_assert 01 serial-contains 'goa11y: open id='
vgate_assert 01 serial-contains 'goa11y: declare accepted'
vgate_assert 01 serial-contains 'goa11y: present'
# GODEMO's exec rode the host serial-send seam, fired by the reader's own accepted declare — the
# leg's ordering pin, receipt on stdout.
vgate_assert 01 output-contains 'host-ui: cmd=send-serial vm=1 state=performed sent=1'
vgate_assert 01 serial-contains 'exec: loaded GODEMO.ELF'
vgate_assert 01 serial-contains 'godialog: painted'
vgate_assert 01 serial-contains 'goa11y: focus win='

# --- the speak path, both receipts ---
vgate_assert 01 serial-contains 'goa11y: say queued len='
vgate_assert 01 serial-contains 'gotabwm: hostint speak seq=1'
vgate_assert 01 output-contains 'host-speech: speak seq=1'
vgate_assert 01 serial-absent 'goa11y: say refused'
vgate_assert 01 serial-absent 'goa11y: query '
vgate_assert 01 serial-absent 'goa11y: bad outline win='
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'

# --- the narration audit: focus moves announce in order ---
vgate_assert 01 python-archive tools/gate/spec-support/go-a11y.pyar assert-01-python-01

# --- iteration hygiene ---
# A leftover outline is dead data only until a window re-binds the same id — the next boot's
# GODEMO would then announce `row 3 of 64` BEFORE its drive ran (script3's gate fires early) or
# read a dedup-silent repeat (the utterance never re-announces).
# The armed share persists across the vgate_repeat boots and the VM stops mid-run, so
# UnpublishOutline never ran.
vgate_assert 01 python-archive tools/gate/spec-support/go-a11y.pyar assert-01-python-02

# --- Run 02: the acceptance journey — one boot, all four legs. ---
# The rest is run 01's menu drive verbatim, ending on return — announces Tree -> File -> Open ->
# Edit -> Expand All -> row 1..3 of 64 on GODEMO. script4 on `godemo: table activate r=2 c=1` —
# the drive's own synchronous end receipt, printed when the last injected key is consumed: exec
# GOSET.ELF.
# Read off the share, not a rail-chord detour: rail position is declare order, and a five-app
# exec burst can race a mid-window declare onto the wrong cell (observed on the first iteration
# — ctrl-2 landed on GOVIEW, which publishes nothing).

vgate_file script-02.txt <<'EOF'
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm SESSION.PANES
vf rm SNAPSHOT.BUNDLE
vf rm SNAPSHOT.RESTORE
exec GOTABWM.ELF
EOF

vgate_file script2-02.txt <<'EOF'
dui focus 0
exec GODEMO.ELF
EOF

vgate_file script3-02.txt <<'EOF'
exec GOA11Y.ELF -announce -say
exec GOEDIT.ELF
exec GOVIEW.ELF -play /host/PLAY.GIF
EOF

vgate_file script4-02.txt <<'EOF'
exec GOSET.ELF
EOF

vgate_setup_python_archive tools/gate/spec-support/go-a11y.pyar setup-02

vgate_run 02 -- \
    --screen '$RUN_DIR/screen-02' \
    --via-virtio \
    --host-speech \
    --script '$RUN_DIR/script-02.txt' \
    --script2 '$RUN_DIR/script2-02.txt' \
    --script2-after 'gotabwm: hostint armed' \
    --input-chords 'ctrl-shift-p,d,i,a,l,o,g,return,escape,f10,down,right,right,e,tab,down,down,right,return' \
    --input-chords-after 'dui focus: focused=0' \
    --script3 '$RUN_DIR/script3-02.txt' \
    --script3-after 'godialog: painted' \
    --script4 '$RUN_DIR/script4-02.txt' \
    --script4-after 'godemo: table activate r=2 c=1' \
    --host-serial-send 'dui focus 0' \
    --host-cmd-after 'gotabwm: rail n=4:send-serial' \
    --input-string $'access\na11y.reduce_motion=on\n' \
    --input-string-after 'goset: ready ' \
    --script-expect 'gview: motion reduced' --timeout 420

# --- the opt-in seat + the armed speech lane ---
vgate_assert 02 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 02 serial-contains 'gotabwm: registered'
vgate_assert 02 serial-contains 'gotabwm: mode live'
vgate_assert 02 serial-contains 'gotabwm: hostint armed epoch='
vgate_assert 02 serial-contains 'lanes=speech'
# --- the five runtimes of the journey ---
vgate_assert 02 serial-contains 'exec: loaded GOA11Y.ELF'
vgate_assert 02 serial-contains 'goa11y: open id='
vgate_assert 02 serial-contains 'goa11y: declare accepted'
vgate_assert 02 serial-contains 'goa11y: present'
vgate_assert 02 serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert 02 serial-contains 'exec: loaded GOVIEW.ELF'
vgate_assert 02 serial-contains 'exec: loaded GODEMO.ELF'
vgate_assert 02 serial-contains 'exec: loaded GOSET.ELF'
# GOSET's exec is fired by the drive's own end receipt over the host serial-send seam: ordering
# evidence, not exec order.
vgate_assert 02 output-contains 'host-ui: cmd=send-serial vm=1 state=performed sent=1'
vgate_assert 02 serial-contains 'dui focus: focused=0'
vgate_assert 02 serial-contains 'godialog: painted'
# --- the key drive landed (leg b's substrate) ---
vgate_assert 02 serial-contains 'godemo: menu expand-all'
vgate_assert 02 serial-contains 'godemo: table activate r=2 c=1'
# --- leg (a): the seat describes itself ---
vgate_assert 02 serial-contains 'gotabwm: a11y seat nodes='
# --- leg (c): the live flip, marker by marker ---
vgate_assert 02 serial-contains 'gview: loaded PLAY.GIF 160x120 GIF bytes=24121 frames=10'
vgate_assert 02 serial-contains 'gview: settings subscribed key=a11y.reduce_motion'

vgate_assert 02 serial-contains 'gview: play '
vgate_assert 02 serial-contains 'goset: declare accepted'
vgate_assert 02 serial-contains 'goset: ready keys='
vgate_assert 02 serial-contains 'goset: tab access'
vgate_assert 02 serial-contains 'goset: set a11y.reduce_motion=on'
vgate_assert 02 serial-contains 'goset: saved keys='
vgate_assert 02 serial-contains 'goset: settings notified key=a11y.reduce_motion'
vgate_assert 02 serial-contains 'gotabwm: settings broadcast key=a11y.reduce_motion listeners=1'
vgate_assert 02 serial-contains 'gview: motion reduced'
vgate_assert 02 share-contains 'SETTINGS.TXT' 'a11y.reduce_motion=on'
# --- leg (b): the speak path's receipts, both ends ---
vgate_assert 02 serial-contains 'goa11y: say queued len='
vgate_assert 02 serial-contains 'gotabwm: hostint speak seq=1'
vgate_assert 02 output-contains 'host-speech: speak seq=1'
vgate_assert 02 serial-absent 'goa11y: say refused'
vgate_assert 02 serial-absent 'goa11y: query '
vgate_assert 02 serial-absent 'goa11y: bad outline win='
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'

# --- leg (b) the audit: focus moves announce in key order ---
# The reader's announces are grouped under their `focus win=` context — a startup `document`
# announce off GOEDIT's declare window sits in its own stream and can never break GODEMO's
# chain.
vgate_assert 02 python-archive tools/gate/spec-support/go-a11y.pyar assert-02-python-01

# --- leg (a) the file: the seat's outline names the rail's live tabs ---
# A11Y.SEAT is the fixed rendezvous (the seat is not a kind-16 row — the reader never sees it as
# a window).
vgate_assert 02 python-archive tools/gate/spec-support/go-a11y.pyar assert-02-python-02

# --- leg (d) the adopted app's outline, off the share ---
vgate_assert 02 python-archive tools/gate/spec-support/go-a11y.pyar assert-02-python-03

# --- leg (c) the chain as an ordering pin, and the park as liveness ---
vgate_assert 02 python-archive tools/gate/spec-support/go-a11y.pyar assert-02-python-04

# --- iteration hygiene ---
# The next boot's GOVIEW must open with reduce_motion OFF or the flip is no longer a live
# off->on transition: GOSET's crash-safe publish persisted the row, so restage the seed
# byte-for-byte.
vgate_assert 02 python-archive tools/gate/spec-support/go-a11y.pyar assert-02-python-05

# --- Run 03: deep-outline viewport scrolling in the production shape. ---
# The wheel pair starts only after the seat's A11y focus marker, and the End/Home/PgDn/PgUp
# batch starts only after the wheel pair: every content key reaches GOA11Y after the focus
# transition has completed, while the mirrored target must remain GODEMO's outline — never the
# reader's own missing A11Y.<id> file.
# GOA11Y declares first, then a separate GODEMO -deep-a11y process declares, takes focus, and
# publishes its bounded 64-node outline at its own window id.

vgate_file script-03.txt <<'EOF'
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm SESSION.PANES
vf rm SNAPSHOT.BUNDLE
vf rm SNAPSHOT.RESTORE
exec GOTABWM.ELF
EOF

vgate_file script2-03.txt <<'EOF'
dui focus 0
exec GOA11Y.ELF
EOF

vgate_file script3-03.txt <<'EOF'
echo rx-go-a11y-scroll-done
EOF

vgate_setup_python_archive tools/gate/spec-support/go-a11y.pyar setup-03

vgate_run 03 -- \
    --screen '$RUN_DIR/screen-03' \
    --via-virtio \
    --cvc-file '$RUN_DIR/scroll-share' \
    --script '$RUN_DIR/script-03.txt' \
    --script2 '$RUN_DIR/script2-03.txt' \
    --script2-after 'gotabwm: mode live' \
    --host-serial-send 'exec GODEMO.ELF -deep-a11y' \
    --host-cmd-after 'goa11y: declare accepted:send-serial' \
    --input-chords 'ctrl-1' \
    --input-chords-after ' nodes=64' \
    --pointer-virtio '300,200,w+3;300,200,w-2' \
    --pointer-virtio-after 'gotabwm: alt-tab id=' \
    --input-chords2 'end,home,pagedown,pageup' \
    --input-chords2-after 'goa11y: scroll top=1 of=64' \
    --script3 '$RUN_DIR/script3-03.txt' \
    --script3-after 'goa11y: scroll top=1 of=64' \
    --script3-delay 4 \
    --script-expect 'rx-go-a11y-scroll-done' --timeout 180

vgate_assert 03 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 03 serial-contains 'gotabwm: mode live'
vgate_assert 03 serial-contains 'exec: loaded GOA11Y.ELF'
vgate_assert 03 serial-contains 'goa11y: declare accepted'
vgate_assert 03 serial-contains 'goa11y: present'
vgate_assert 03 output-contains 'host-ui: cmd=send-serial vm=1 state=performed sent=1'
vgate_assert 03 serial-contains 'exec: loaded GODEMO.ELF'
vgate_assert 03 serial-contains 'godialog: painted'
vgate_assert 03 serial-contains 'goa11y: focus win='
vgate_assert 03 serial-contains ' nodes=64'
vgate_assert 03 serial-contains 'goa11y: scroll top=0 of=64'
vgate_assert 03 serial-contains 'goa11y: scroll top=3 of=64'
vgate_assert 03 serial-contains 'goa11y: scroll top=1 of=64'
vgate_assert 03 serial-contains 'rx-go-a11y-scroll-done'
vgate_assert 03 serial-absent 'goa11y: no outline win='
vgate_assert 03 serial-absent 'goa11y: bad outline win='
vgate_assert 03 serial-absent 'goa11y: query '
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'

vgate_assert 03 python-archive tools/gate/spec-support/go-a11y.pyar assert-03-python-01

vgate_assert 03 python-archive tools/gate/spec-support/go-a11y.pyar assert-03-python-02
