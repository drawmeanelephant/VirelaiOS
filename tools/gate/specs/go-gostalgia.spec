# go-gostalgia.spec — Gostalgia as a GOOS=virelai guest: adapter proof, Bubble Tea shell
# over a GOTABWM tty, launcher packaging, durable-home write/readback, and the full journey.
# Input is real HID only; synthetic app input would not prove the terminal chain.
# Runs depend on seat focus handoff after launcher exec — never hardcode recycled window ids.
# Resize proof has two distinct seams: ctrl-shift-v relayout and kernel font-zoom WIN_RESIZE.
# The clipboard `call fs/read` and fs/write legs prove byte channels through the shell, not
# merely painted output; durable-home readback must come from a fresh boot over the same share.
# `--no-overlay` is the fail-before control because the staged pin lacks cmd/gssmoke.
# HOST PREREQUISITES: setup checks GSSMOKE/GOSTALGIA built by tools/go/build-gostalgia.sh.
# exec-order: assert-proven — runs end only on program/kernel exit markers, not script echoes.

vgate_name go-gostalgia "M95b/c: pinned Gostalgia on Virelai — gsport adapters + Bubble Tea v1 on a bound GOTABWM window tty"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script.txt <<'EOF'
strace exec GSSMOKE.ELF
EOF

vgate_file script-02.txt <<'EOF'
exec GOSTALGIA.ELF
EOF

# script-02c's bare `dui` registry dump doubles as the post-echo repaint barrier: it runs 2 s
# after the echo reply marker, so the guest-side snapshot (on `dui[`) reads the repainted grid.
vgate_file script-02c.txt <<'EOF'
dui
EOF

vgate_file script-05.txt <<'EOF'
exec GOSTALGIA.ELF
EOF

# The seat's own adoption handoff (`tab open`/`host focus`) leaves the new tab focused; the python
# assert below correlates the ids instead.
vgate_file script-05b.txt <<'EOF'
font large
EOF

vgate_file script-05c.txt <<'EOF'
dui
EOF

vgate_file script-03.txt <<'EOF'
exec GOSTALGIA.ELF
EOF

vgate_file script-03b.txt <<'EOF'
exec CHARMHELLO.ELF
EOF

# `dui` first (geometry evidence + the screenshot marker); the close is the seat's own
# ctrl-shift-w chords after `dui[` — one per tab, never a hardcoded window id (ids recycle — the
# clock can hold the pinned one).
vgate_file script-03c.txt <<'EOF'
dui
EOF

vgate_file script-04.txt <<'EOF'
exec GOSTALGIA.ELF
EOF

vgate_file script-04c.txt <<'EOF'
clip
EOF

# boots 06/07 inputs
# Baseline process snapshot before the launcher runs anything: its `procs: count=` line doubles as
# the chords anchor, since script delivery is already gated on the seat's first present.
vgate_file script-06.txt <<'EOF'
procs
EOF

# The kernel registry dump while GOSTALGIA is hosted — the dui[ row set is what the post-exit dump
# is diffed against.
vgate_file script-06b.txt <<'EOF'
dui
EOF

vgate_file script-06c.txt <<'EOF'
procs
dui
procs receipt GOSTALGIA.ELF
EOF

vgate_setup_python_archive tools/gate/spec-support/go-gostalgia.pyar setup-01

vgate_run 01 -- \
    --script '$RUN_DIR/script.txt' \
    --script-expect 'gssmoke: done' --timeout 180

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'strace: armed'

vgate_assert 01 serial-contains 'gssmoke: ready endpoint=mem://gostalgia-'
vgate_assert 01 serial-contains 'gssmoke: file ok'
vgate_assert 01 serial-contains 'gssmoke: spawn pid='
vgate_assert 01 serial-contains 'status=42'
vgate_assert 01 serial-contains 'gssmoke: clock now='
vgate_assert 01 serial-contains 'gssmoke: echo msg="m95b smoke"'
vgate_assert 01 serial-contains 'gssmoke: shutdown'
vgate_assert 01 serial-contains 'gssmoke: done'
vgate_assert 01 serial-absent 'gssmoke: FAIL'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'

vgate_assert 01 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-01-python-01

vgate_assert 01 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-01-python-02

# boot 02: render + echo + `exit`
# The chain, each step gated on a marker only the guest produces: gotabwm: present -> script-02
# `exec GOSTALGIA.ELF`: the seat anchor is not optional — an exec that races the seat's boot
# declares into an unregistered WM mailbox, so the window is never adopted and no grant arrives.
vgate_run 02 -- \
    --screen '$RUN_DIR/gos-02' \
    --input --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/gos-02-snap' \
    --script '$RUN_DIR/script-02.txt' \
    --script-after 'gotabwm: present' \
    --input-string $'echo m95c tty echo ok\n' \
    --input-string-after 'gostalgia: call app/list ok' \
    --screenshot-after 'gostalgia: call app/com.gostalgia.echo/echo ok' \
    --script3 '$RUN_DIR/script-02c.txt' \
    --script3-after 'gostalgia: call app/com.gostalgia.echo/echo ok' --script3-delay 2 \
    --snapshot-after 'gostalgia: call app/com.gostalgia.echo/echo ok' \
    --input-chords 'e,x,i,t,return' \
    --input-chords-after 'dui[' \
    --script-expect 'procs GOSTALGIA.ELF exited status=0' --timeout 240

vgate_assert 02 serial-contains 'gostalgia: tty attached window='
vgate_assert 02 serial-contains 'gotabwm: tab open id='

vgate_assert 02 serial-contains 'gostalgia: size 80x24'
vgate_assert 02 serial-contains 'gostalgia: size 80x40'

vgate_assert 02 serial-contains 'tty: input n='
vgate_assert 02 serial-contains 'gostalgia: call app/list ok'
vgate_assert 02 serial-contains 'gostalgia: call app/com.gostalgia.echo/echo ok'
vgate_assert 02 serial-contains 'gostalgia: shutdown reason='
vgate_assert 02 serial-contains 'gostalgia: done'
vgate_assert 02 serial-contains 'procs GOSTALGIA.ELF exited status=0'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'
vgate_assert 02 serial-absent 'panic:'

vgate_assert 02 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-02-python-01

vgate_assert 02 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-02-python-02

vgate_assert 02 snapshot-archive 'gos-02-after' tools/gate/spec-support/go-gostalgia.pyar assert-02-snapshot-01

# A resize the app never saw would leave it painting the 80x40 layout into the re-flowed 31-row
# grid — wrapped borders and a drowned prompt, not this.
vgate_assert 02 snapshot-archive 'gos-02-snap-*.raw' tools/gate/spec-support/go-gostalgia.pyar assert-02-snapshot-02

# boot 03: seat relayout resize + WIN_CLOSE
# exec GOSTALGIA.ELF -> hosted, grants 80x40. gostalgia: ready endpoint= -> script-03b execs
# CHARMHELLO: the strip's second tab — ctrl-shift-v only splits with >= 2 tabs (hid.go).
# charmhello: ready -> --input-chords ctrl-shift-v x2: the seat's live split cycle none -> V -> H.
vgate_run 03 -- \
    --screen '$RUN_DIR/gos-03' \
    --input --via-virtio \
    --script '$RUN_DIR/script-03.txt' \
    --script-after 'gotabwm: present' \
    --script2 '$RUN_DIR/script-03b.txt' \
    --script2-after 'gostalgia: ready endpoint=' \
    --input-chords 'ctrl-shift-v,ctrl-shift-v' \
    --input-chords-after 'charmhello: ready' \
    --screenshot-after 'dui[' \
    --script3 '$RUN_DIR/script-03c.txt' \
    --script3-after 'gotabwm: split h' --script3-delay 6 \
    --input-chords2 'ctrl-shift-w,ctrl-shift-w' \
    --input-chords2-after 'dui[' \
    --script-expect 'procs GOSTALGIA.ELF exited status=0' --timeout 240

vgate_assert 03 serial-contains 'gostalgia: tty attached window='
vgate_assert 03 serial-contains 'gostalgia: size 80x40'
vgate_assert 03 serial-contains 'gotabwm: split v'
vgate_assert 03 serial-contains 'gotabwm: split h'
vgate_assert 03 serial-contains 'gostalgia: size 80x19'
vgate_assert 03 serial-contains 'gostalgia: shutdown reason='
vgate_assert 03 serial-contains 'gostalgia: done'
vgate_assert 03 serial-contains 'procs GOSTALGIA.ELF exited status=0'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'
vgate_assert 03 serial-absent 'panic:'

vgate_assert 03 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-02-python-01

vgate_assert 03 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-03-python-02

# The post-split frame (3 s after the relayout, before the close): the shell border survives in
# whichever half-pane the seat assigned it, and the OTHER half carries no border ink — a repaint
# the resize never triggered would leave the old layout clipped or spilled, not a clean
# pane-bounded frame.
vgate_assert 03 snapshot-archive 'gos-03-after' tools/gate/spec-support/go-gostalgia.pyar assert-03-snapshot-01

# boot 04: text-grid readback + ctrl-c
vgate_run 04 -- \
    --screen '$RUN_DIR/gos-04' \
    --input --via-virtio \
    --script '$RUN_DIR/script-04.txt' \
    --script-after 'gotabwm: present' \
    --input-string $'echo m95c readback echo\n' \
    --input-string-after 'gostalgia: call app/list ok' \
    --pointer-virtio '24,142,d;1100,190;1100,190,u' \
    --pointer-virtio-after 'gostalgia: call app/com.gostalgia.echo/echo ok' \
    --input-chords 'ctrl-shift-c,ctrl-c' \
    --input-chords-after 'dui: term sel end' \
    --screenshot-after 'tty: copy ' \
    --script3 '$RUN_DIR/script-04c.txt' \
    --script3-after 'tty: copy ' \
    --input-chords2 'ctrl-shift-w' \
    --input-chords2-after 'tty: copy ' \
    --script-expect 'procs GOSTALGIA.ELF exited status=0' --timeout 240

vgate_assert 04 serial-contains 'gostalgia: tty attached window='
vgate_assert 04 serial-contains 'gotabwm: tab open id='
vgate_assert 04 serial-contains 'gostalgia: call app/com.gostalgia.echo/echo ok'
vgate_assert 04 serial-contains 'dui: term sel begin'
vgate_assert 04 serial-contains 'dui: term sel end'
vgate_assert 04 serial-contains 'gostalgia: shutdown reason='
vgate_assert 04 serial-contains 'gostalgia: done'
vgate_assert 04 serial-contains 'procs GOSTALGIA.ELF exited status=0'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'
vgate_assert 04 serial-absent 'panic:'

vgate_assert 04 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-02-python-01

vgate_assert 04 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-04-python-02

vgate_assert 04 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-04-python-03

# boot 05: font-zoom resize + `exit`
vgate_run 05 -- \
    --screen '$RUN_DIR/gos-05' \
    --input --via-virtio \
    --script '$RUN_DIR/script-05.txt' \
    --script-after 'gotabwm: present' \
    --script2 '$RUN_DIR/script-05b.txt' \
    --script2-after 'gostalgia: size 80x40' --script2-delay 2 \
    --script3 '$RUN_DIR/script-05c.txt' \
    --script3-after 'gostalgia: size 80x31' --script3-delay 6 \
    --screenshot-after 'gostalgia: size 80x31' --screenshot-after-delay 5 \
    --input-chords 'e,x,i,t,return' \
    --input-chords-after 'dui[' \
    --script-expect 'procs GOSTALGIA.ELF exited status=0' --timeout 240

vgate_assert 05 serial-contains 'gostalgia: tty attached window='
vgate_assert 05 serial-contains 'gotabwm: tab open id='
vgate_assert 05 serial-contains 'gostalgia: size 80x24'
vgate_assert 05 serial-contains 'gostalgia: size 80x40'
# The font-zoom leg: NoteResize re-read TerminalCell and reported the 10x21 rung's cells — the
# resize path the seat's pixel payload cannot express on its own.
vgate_assert 05 serial-contains 'gostalgia: size 80x31'
vgate_assert 05 serial-contains 'gostalgia: shutdown reason='
vgate_assert 05 serial-contains 'gostalgia: done'
vgate_assert 05 serial-contains 'procs GOSTALGIA.ELF exited status=0'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'
vgate_assert 05 serial-absent 'panic:'

# Semantics, not a pinned id: the window the app attached is the window the seat adopted AND the
# window it host-focused — the exit chords land on the bound tty without a `dui focus <n>` (which
# once refocused the recycled id the seat's leak probe was holding).
vgate_assert 05 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-02-python-01

vgate_assert 05 snapshot-archive 'gos-05-after' tools/gate/spec-support/go-gostalgia.pyar assert-05-snapshot-01

vgate_assert 05 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-05-python-02

# boot 06: launcher exec + typed `exit`
vgate_run 06 -- \
    --screen '$RUN_DIR/gos-06' \
    --input --via-virtio \
    --script '$RUN_DIR/script-06.txt' \
    --script-after 'gotabwm: present' \
    --input-chords 'ctrl-space,g,o,s,t,a,l,g,i,a,return' \
    --input-chords-after 'procs: count=' \
    --script2 '$RUN_DIR/script-06b.txt' \
    --script2-after 'gostalgia: call app/list ok' \
    --input-string $'exit\n' \
    --input-string-after 'gostalgia: call app/list ok' \
    --script3 '$RUN_DIR/script-06c.txt' \
    --script3-after 'procs GOSTALGIA.ELF exited status=0' --script3-delay 3 \
    --input-key 36 \
    --input-key-after 'runtime-receipt' \
    --script-expect 'procs GOSTALGIA.ELF exited status=0' \
    --script-expect-tail 16 --timeout 240

vgate_assert 06 serial-contains 'gotabwm: launcher open n='
vgate_assert 06 serial-contains 'gotabwm: launcher filter q=gostalgia n=2'
vgate_assert 06 serial-contains 'gotabwm: launcher files q=gostalgia n=0'
vgate_assert 06 serial-contains 'gotabwm: launcher exec GOSTALGIA.ELF argv=shell --root /host/GS'
vgate_assert 06 serial-absent 'gotabwm: launcher missing'

vgate_assert 06 serial-contains 'gotabwm: tab open id='
vgate_assert 06 serial-contains 'gotabwm: session write n='
vgate_assert 06 serial-contains 'gostalgia: tty attached window='
vgate_assert 06 serial-contains 'gostalgia: ready endpoint='
vgate_assert 06 serial-contains 'gostalgia: call app/list ok'

vgate_assert 06 serial-contains 'gostalgia: shutdown reason='
vgate_assert 06 serial-contains 'gostalgia: done'
vgate_assert 06 serial-contains 'procs GOSTALGIA.ELF exited status=0'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 serial-absent 'exited status=139'
vgate_assert 06 serial-absent 'panic:'

vgate_assert 06 share-contains SESSION.TABS 'Gostalgia'

vgate_assert 06 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-06-python-01

vgate_assert 06 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-06-python-02

vgate_assert 06 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-06-python-03

# boot 07: launcher exec + rail close-x
vgate_run 07 -- \
    --screen '$RUN_DIR/gos-07' \
    --input --via-virtio \
    --script '$RUN_DIR/script-06.txt' \
    --script-after 'gotabwm: present' \
    --input-chords 'ctrl-space,g,o,s,t,a,l,g,i,a,return' \
    --input-chords-after 'procs: count=' \
    --script2 '$RUN_DIR/script-06b.txt' \
    --script2-after 'gostalgia: call app/list ok' \
    --pointer-virtio '1272,10,c' \
    --pointer-virtio-after 'gostalgia: call app/list ok' \
    --script3 '$RUN_DIR/script-06c.txt' \
    --script3-after 'procs GOSTALGIA.ELF exited status=0' --script3-delay 3 \
    --input-key 36 \
    --input-key-after 'runtime-receipt' \
    --script-expect 'procs GOSTALGIA.ELF exited status=0' \
    --script-expect-tail 16 --timeout 240

vgate_assert 07 serial-contains 'gotabwm: launcher open n='
vgate_assert 07 serial-contains 'gotabwm: launcher filter q=gostalgia n=2'
vgate_assert 07 serial-contains 'gotabwm: launcher exec GOSTALGIA.ELF argv=shell --root /host/GS'
vgate_assert 07 serial-absent 'gotabwm: launcher missing'
vgate_assert 07 serial-contains 'gotabwm: tab open id='
vgate_assert 07 serial-contains 'gotabwm: session write n='
vgate_assert 07 serial-contains 'gostalgia: tty attached window='
vgate_assert 07 serial-contains 'gostalgia: ready endpoint='
vgate_assert 07 serial-contains 'gostalgia: call app/list ok'

vgate_assert 07 serial-contains 'gotabwm: host close id='
vgate_assert 07 serial-contains 'gotabwm: tab close id='
vgate_assert 07 serial-contains 'gotabwm: tabs empty'
vgate_assert 07 serial-contains 'gostalgia: shutdown reason='
vgate_assert 07 serial-contains 'gostalgia: done'
vgate_assert 07 serial-contains 'procs GOSTALGIA.ELF exited status=0'
vgate_assert 07 serial-absent '[EXC] parking:'
vgate_assert 07 serial-absent 'exited status=139'
vgate_assert 07 serial-absent 'panic:'
vgate_assert 07 share-contains SESSION.TABS 'Gostalgia'

vgate_assert 07 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-07-python-01

vgate_assert 07 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-06-python-02

vgate_assert 07 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-07-python-03

# boot 08: acceptance journey
# Boot 08 assumes the medium font rung; restore defaults after run 05 because `font large`
# persists. The raw IPC command is clipboard-seeded because HID cannot type quotes/braces, and
# each command carries a space settle tail because the model drops keys while busy. The scanout is
# timer-proven after repaint settle, and `cvspike: snap n=1` must precede exit so close cannot
# race the framebuffer stream.
vgate_setup_python_archive tools/gate/spec-support/go-gostalgia.pyar setup-02

vgate_file script-08.txt <<'EOF'
procs
EOF

vgate_file script-08b.txt <<'EOF'
clip call fs/read '{"path":"/apps/manifests/com.gostalgia.echo.json"}'
dui
EOF

vgate_file script-08c.txt <<'EOF'
procs
dui
procs receipt GOSTALGIA.ELF
clip
tty
input
EOF

vgate_file script-08d.txt <<'EOF'
timer probe 2000
EOF

vgate_run 08 -- \
    --screen '$RUN_DIR/gos-08' \
    --input --via-virtio \
    --script '$RUN_DIR/script-08.txt' \
    --script-after 'gotabwm: present' \
    --input-key 36 \
    --input-key-after 'procs: count=' \
    --input-string $'gostalgia\n' \
    --input-string-after 'gotabwm: launcher open n=' \
    --script2 '$RUN_DIR/script-08b.txt' \
    --script2-after 'gostalgia: call app/list ok' --script2-delay 2 \
    --screenshot-after 'dui[' \
    --input-chords 'space,space,space,space,space,space,space,space,s,t,o,p,space,c,o,m,.,g,o,s,t,a,l,g,i,a,.,e,c,h,o,return,space,space,space,space,space,space,space,space,space,space,space,space,l,a,u,n,c,h,space,c,o,m,.,g,o,s,t,a,l,g,i,a,.,e,c,h,o,return,space,space,space,space,space,space,space,space,space,space,space,space,e,c,h,o,space,m,9,5,g,-,t,o,k,e,n,return,space,space,space,space,space,space,space,space,space,space,space,space,d,i,r,space,/,return,space,space,space,space,space,space,space,space,space,space,space,space,t,y,p,e,space,/,a,p,p,s,/,m,a,n,i,f,e,s,t,s,/,c,o,m,.,g,o,s,t,a,l,g,i,a,.,e,c,h,o,.,j,s,o,n,return,space,space,space,space,space,space,space,space,space,space,space,space,a,p,p,s,return,space,space,space,space,space,space,space,space,space,space,space,space,s,t,o,p,space,c,o,m,.,g,o,s,t,a,l,g,i,a,.,e,c,h,o,return,space,space,space,space,space,space,space,space,space,space,space,space,a,p,p,s,return,space,space,space,space,space,space,space,space,space,space,space,space,c,l,s,return,space,space,space,space,ctrl-shift-v,return,space,space,space,space,space,space,space,space,space,space,space,space,c,a,l,l,space,s,y,s,/,p,i,n,g,return' \
    --input-chords-after 'gostalgia: call app/list ok' \
    --input-chords2 'e,x,i,t,return' \
    --input-chords2-after 'cvspike: snap n=1' \
    --cvc-snap \
    --snapshot-after 'timer probe ms=2000 late_us=' \
    --script4 '$RUN_DIR/script-08d.txt' \
    --script4-after 'gostalgia: call sys/ping ok' \
    --snapshot-out '$RUN_DIR/snap-08' \
    --script3 '$RUN_DIR/script-08c.txt' \
    --script3-after 'procs GOSTALGIA.ELF exited status=0' --script3-delay 3 \
    --script-expect 'procs GOSTALGIA.ELF exited status=0' \
    --script-expect-tail 10 --timeout 300

vgate_assert 08 serial-contains 'gotabwm: present'
vgate_assert 08 serial-contains 'procs: count='
vgate_assert 08 serial-contains 'gotabwm: launcher open n='
vgate_assert 08 serial-contains 'gotabwm: launcher filter q=gostalgia n=2'
vgate_assert 08 serial-contains 'gotabwm: launcher exec GOSTALGIA.ELF argv=shell --root /host/GS'
vgate_assert 08 serial-absent 'gotabwm: launcher missing'

vgate_assert 08 serial-contains 'gotabwm: tab open id='
vgate_assert 08 serial-contains 'gotabwm: session write n='
vgate_assert 08 serial-contains 'gostalgia: tty attached window='
vgate_assert 08 serial-contains 'gostalgia: size 80x40'
vgate_assert 08 serial-contains 'gostalgia: ready endpoint='
vgate_assert 08 serial-contains 'tty: input n='

vgate_assert 08 serial-contains 'gostalgia: call app/list ok'
vgate_assert 08 serial-count 'gostalgia: call app/stop ok' 2
vgate_assert 08 serial-contains 'gostalgia: call app/launch ok'
vgate_assert 08 serial-contains 'gostalgia: call app/com.gostalgia.echo/echo ok'
vgate_assert 08 serial-contains 'gostalgia: call fs/list ok'
vgate_assert 08 serial-count 'gostalgia: call fs/read ok' 2
vgate_assert 08 serial-contains 'gostalgia: call sys/ping ok'

vgate_assert 08 serial-contains 'tty: paste '

vgate_assert 08 serial-contains 'gostalgia: shutdown reason=shell exited'
vgate_assert 08 serial-contains 'gostalgia: done'
vgate_assert 08 serial-contains 'procs GOSTALGIA.ELF exited status=0'
vgate_assert 08 serial-absent '[EXC] parking:'
vgate_assert 08 serial-absent 'exited status=139'
vgate_assert 08 serial-absent 'panic:'
vgate_assert 08 serial-absent ' err='
vgate_assert 08 share-contains SESSION.TABS 'Gostalgia'

vgate_assert 08 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-08-python-01

vgate_assert 08 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-08-python-02

# Row content only (cols 1..76): the lipgloss `│`/`─` frame cells are skipped structurally so
# their non-ASCII fallbacks cannot inject noise.
vgate_assert 08 snapshot-archive 'snap-08-*.raw' tools/gate/spec-support/go-gostalgia.pyar assert-08-snapshot-01

vgate_assert 08 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-08-python-03

vgate_assert 08 snapshot-archive 'gos-08-after' tools/gate/spec-support/go-gostalgia.pyar assert-08-snapshot-02

vgate_assert 08 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-05-python-02

# boot 09: durable /users/guest — the write half
vgate_file script-09.txt <<'EOF'
procs
EOF

vgate_file script-09b.txt <<'EOF'
clip call fs/write '{"path":"/users/guest/keep.txt","data_base64":"bTE5NWEgZHVyYWJsZSBob21lCg=="}'
EOF

vgate_file keep-09.expected <<'EOF'
m195a durable home
EOF

vgate_run 09 -- \
    --screen '$RUN_DIR/gos-09' \
    --input --via-virtio \
    --script '$RUN_DIR/script-09.txt' \
    --script-after 'gotabwm: present' \
    --input-key 36 \
    --input-key-after 'procs: count=' \
    --input-string $'gostalgia\n' \
    --input-string-after 'gotabwm: launcher open n=' \
    --script2 '$RUN_DIR/script-09b.txt' \
    --script2-after 'gostalgia: ready endpoint=' --script2-delay 1 \
    --input-chords 'space,space,space,space,space,space,space,space,ctrl-shift-v,return,space,space,space,space,space,space,space,space' \
    --input-chords-after 'gostalgia: call app/list ok' \
    --input-chords2 'space,space,space,space,space,space,space,space,space,space,space,space,e,x,i,t,space,space,space,space,space,space,space,space,return' \
    --input-chords2-after 'gostalgia: call fs/write ok' \
    --script-expect 'procs GOSTALGIA.ELF exited status=0' --timeout 240

vgate_assert 09 serial-contains 'gotabwm: launcher exec GOSTALGIA.ELF'
vgate_assert 09 serial-contains 'gostalgia: tty attached window='
vgate_assert 09 serial-contains 'gostalgia: home durable root=/host/GS/home'
vgate_assert 09 serial-absent 'gostalgia: home memory'
vgate_assert 09 serial-contains 'tty: paste '
vgate_assert 09 serial-contains 'gostalgia: call fs/write ok'
vgate_assert 09 serial-contains 'gostalgia: shutdown reason=shell exited'
vgate_assert 09 serial-contains 'gostalgia: done'
vgate_assert 09 serial-contains 'procs GOSTALGIA.ELF exited status=0'
vgate_assert 09 serial-absent '[EXC] parking:'
vgate_assert 09 serial-absent 'exited status=139'
vgate_assert 09 serial-absent 'panic:'
vgate_assert 09 share-equals 'GS/home/keep.txt' keep-09.expected

vgate_assert 09 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-09-python-01

# boot 10: durable home — the readback half
# A fresh boot over the same share: the shell mounts the same host root (`home durable` again),
# and `type keep.txt` — all lowercase, so plain chords carry it — answers `call fs/read ok`: bytes
# written by a process that no longer exists, on a boot that never ran it.
vgate_file script-10.txt <<'EOF'
procs
EOF

vgate_run 10 -- \
    --screen '$RUN_DIR/gos-10' \
    --input --via-virtio \
    --script '$RUN_DIR/script-10.txt' \
    --script-after 'gotabwm: present' \
    --input-key 36 \
    --input-key-after 'procs: count=' \
    --input-string $'gostalgia\n' \
    --input-string-after 'gotabwm: launcher open n=' \
    --input-chords 'space,space,space,space,space,space,space,space,t,y,p,e,space,k,e,e,p,.,t,x,t,return,space,space,space,space,space,space,space,space' \
    --input-chords-after 'gostalgia: call app/list ok' \
    --input-chords2 'space,space,space,space,space,space,space,space,space,space,space,space,e,x,i,t,space,space,space,space,space,space,space,space,return' \
    --input-chords2-after 'gostalgia: call fs/read ok' \
    --script-expect 'procs GOSTALGIA.ELF exited status=0' --timeout 240

vgate_assert 10 serial-contains 'gotabwm: launcher exec GOSTALGIA.ELF'
vgate_assert 10 serial-contains 'gostalgia: tty attached window='
vgate_assert 10 serial-contains 'gostalgia: home durable root=/host/GS/home'
vgate_assert 10 serial-contains 'gostalgia: call fs/read ok'
vgate_assert 10 serial-contains 'gostalgia: shutdown reason=shell exited'
vgate_assert 10 serial-contains 'gostalgia: done'
vgate_assert 10 serial-contains 'procs GOSTALGIA.ELF exited status=0'
vgate_assert 10 serial-absent '[EXC] parking:'
vgate_assert 10 serial-absent 'exited status=139'
vgate_assert 10 serial-absent 'panic:'

vgate_assert 10 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-05-python-02
