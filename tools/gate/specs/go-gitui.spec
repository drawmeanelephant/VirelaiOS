# go-gitui.spec -- GOGITUI renders status/log/diff from a real dirty git repository over the bound /dev/tty, with keyboard and mouse coverage.
# The seed deliberately uses loose objects only: pack names/paths exceed the guest's 32-byte dirent and 64-byte path bounds, while loose object paths fit the reader.
# The index is real `git add` output, closing a layout loop host tests can only approximate.
# View proof is serial data markers plus PNG color counts with exclusivity zeros; each view has its own color class, so the wrong view fails twice.
# The mouse click targets the log tab by cell geometry and must arrive as press/release without kernel selection consuming it (`term sel` absent).
# Input, screenshot, dui and close stages are gated on markers emitted after the corresponding frame/write/window operations.

vgate_name go-gitui "M74b: in-guest Git TUI over local .git — status/log/diff over a real dirty repo, HID keys and an M73i tab click"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
exec GOGITUI.ELF /host/R
EOF

vgate_file script2.txt <<'EOF'
dui
EOF

vgate_file script3.txt <<'EOF'
dui close 2
EOF

vgate_file scriptL.txt <<'EOF'
exec GOGITUI.ELF /host/R
EOF

vgate_file scriptL2.txt <<'EOF'
dui
EOF

vgate_file scriptL3.txt <<'EOF'
dui close 2
EOF

vgate_file scriptD.txt <<'EOF'
exec GOGITUI.ELF /host/R
EOF

vgate_file scriptD2.txt <<'EOF'
dui
EOF

vgate_file scriptD3.txt <<'EOF'
dui close 2
EOF

vgate_setup_python_archive tools/gate/spec-support/go-gitui.pyar setup-01

# --- run 01: status view, then an M73i click on the `log` tab ------------
vgate_run 01 -- \
    --screen '$RUN_DIR/gitui-status-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --input-chords '1' \
    --input-chords-after 'gitui: ready' \
    --screenshot-after 'gitui: view status' \
    --pointer-virtio '124,52,c' \
    --pointer-virtio-after 'gitui: repainted' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'gitui: mouse b=32' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'dui: windows=' \
    --script-expect 'gitui: close' --timeout 240

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'exec: loaded GOGITUI.ELF'
vgate_assert 01 serial-contains 'gitui: repo /host/R'
vgate_assert 01 serial-contains 'gitui: status staged=1 modified=1 untracked=1'
vgate_assert 01 serial-contains 'gitui: entry A staged.txt'
vgate_assert 01 serial-contains 'gitui: entry M hello.txt'
vgate_assert 01 serial-contains 'gitui: entry ? loose.txt'
vgate_assert 01 serial-contains 'gitui: log n=2'
vgate_assert 01 serial-contains 'gitui: subject seed: second'
vgate_assert 01 serial-contains 'gitui: subject seed: first'
vgate_assert 01 serial-contains 'gitui: diff hello.txt'
vgate_assert 01 serial-contains 'gitui: diff staged.txt'
vgate_assert 01 serial-contains 'gitui: open id='
vgate_assert 01 serial-contains 'gitui: attached'
vgate_assert 01 serial-contains 'gitui: painted'
vgate_assert 01 serial-contains 'gitui: ready'
vgate_assert 01 serial-contains 'gitui: key 1'
vgate_assert 01 serial-contains 'gitui: view status'
vgate_assert 01 serial-contains 'gitui: repainted'
# M73i: press and release over the tab strip, both reported to the app,
# and the release on `log` switches the view (repaint follows).
vgate_assert 01 serial-contains 'gitui: mouse b=0 x=12 y=1'
vgate_assert 01 serial-contains 'gitui: mouse b=32 x=12 y=1'
vgate_assert 01 serial-contains 'gitui: view log'
vgate_assert 01 serial-absent 'dui: term sel begin'
vgate_assert 01 serial-absent 'dui: term sel end'
vgate_assert 01 serial-contains 'gitui: close'
vgate_assert 01 serial-contains 'gitui OK'
vgate_assert 01 serial-absent 'gitui: error'
vgate_assert 01 serial-absent 'SESSION.TXT.FRAMES'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'
# Window geometry, observed on this seat (not assumed): dui[4] prints the
# declared rect 32,32,640,400 — the 640x400 classic that gives 80 client
# columns, same rect as go-charmhello.
vgate_assert 01 serial-contains 'dui[4]: user user rect=32,32,640,400'

# The status frame: magenta header (app identity), the three status colours
# over their exact rows, and the counts line's digits. Snapshot names are
# the runner's <screen>-after convention (go-charmhello).
vgate_assert 01 snapshot-archive 'gitui-status-screen-after' tools/gate/spec-support/go-gitui.pyar assert-01-snapshot-01

# --- run 02: log view (key '2') ------------------------------------------
vgate_run 02 -- \
    --screen '$RUN_DIR/gitui-log-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/scriptL.txt' \
    --input-chords '2' \
    --input-chords-after 'gitui: ready' \
    --screenshot-after 'gitui: view log' \
    --script2 '$RUN_DIR/scriptL2.txt' \
    --script2-after 'gitui: repainted' \
    --script3 '$RUN_DIR/scriptL3.txt' \
    --script3-after 'dui: windows=' \
    --script-expect 'gitui: close' --timeout 240

vgate_assert 02 serial-contains 'exec: loaded GOGITUI.ELF'
vgate_assert 02 serial-contains 'gitui: ready'
vgate_assert 02 serial-contains 'gitui: key 2'
vgate_assert 02 serial-contains 'gitui: view log'
vgate_assert 02 serial-contains 'gitui: log n=2'
vgate_assert 02 serial-contains 'gitui: subject seed: second'
vgate_assert 02 serial-contains 'gitui: subject seed: first'
vgate_assert 02 serial-contains 'gitui: close'
vgate_assert 02 serial-contains 'gitui OK'
vgate_assert 02 serial-absent 'gitui: error'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'

vgate_assert 02 snapshot-archive 'gitui-log-screen-after' tools/gate/spec-support/go-gitui.pyar assert-02-snapshot-01

# --- run 03: diff view (key '3') -----------------------------------------
vgate_run 03 -- \
    --screen '$RUN_DIR/gitui-diff-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/scriptD.txt' \
    --input-chords '3' \
    --input-chords-after 'gitui: ready' \
    --screenshot-after 'gitui: view diff' \
    --script2 '$RUN_DIR/scriptD2.txt' \
    --script2-after 'gitui: repainted' \
    --script3 '$RUN_DIR/scriptD3.txt' \
    --script3-after 'dui: windows=' \
    --script-expect 'gitui: close' --timeout 240

vgate_assert 03 serial-contains 'exec: loaded GOGITUI.ELF'
vgate_assert 03 serial-contains 'gitui: ready'
vgate_assert 03 serial-contains 'gitui: key 3'
vgate_assert 03 serial-contains 'gitui: view diff'
vgate_assert 03 serial-contains 'gitui: diff hello.txt'
vgate_assert 03 serial-contains 'gitui: diff staged.txt'
vgate_assert 03 serial-contains 'gitui: close'
vgate_assert 03 serial-contains 'gitui OK'
vgate_assert 03 serial-absent 'gitui: error'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'

vgate_assert 03 snapshot-archive 'gitui-diff-screen-after' tools/gate/spec-support/go-gitui.pyar assert-03-snapshot-01
