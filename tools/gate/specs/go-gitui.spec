# go-gitui.spec -- M74b #1645: GOGITUI.ELF opens a REAL repository at
# /host/R and renders status, log and diff views into its window over the
# bound /dev/tty (tea.Model, M72c loop shape). The seed is host `git`
# (go-git.spec precedent): two commits with pinned dates, one staged add,
# one unstaged edit, one untracked file — all LOOSE objects, deliberately
# not repacked: a pack filename is 50 bytes against vi.DirEntry.Name[32]
# and a pack path needs 76 bytes against file_table.max_path_len (64), so
# the guest can neither enumerate nor open packs (deliverable 4 #1645
# records both measured bounds and the kernel-side change they imply).
# Loose object paths are 62 bytes here — exactly the fit store.go's
# maxPath was designed for — and a GOTGIT clone writes loose objects too,
# so this is the shape a clone integration will actually read; the pack
# path is covered host-side (gitread tests parse real packs, deltas
# included). The index the reader parses is real `git add` output,
# closing the layout loop host tests can only approximate.
#
# Views are proven by serial data markers (entries, subjects, diff paths)
# AND by PNG colour counts with exclusivity zeros: each view paints only
# its own colour class (status green/yellow/red, log cyan shas, diff
# green/red/blue hunks; the magenta header is the app identity), so a
# screenshot that showed the wrong view fails on BOTH counts.
#
# Mouse: M73i ?1000/?1006 enabled by the app; run 01 clicks the `log` tab
# (cell x=12 y=1 = screen 124,52 over the 32,32 rect with 16 px title) and
# must switch views — press b=0 and release b=32 are both reported, never
# consumed by kernel selection (`term sel` must stay absent).
#
# exec-order: assert-proven -- input waits for ready, the screenshot waits
# for the view marker (emitted AFTER the frame write + yield), dui waits on
# its own marker, the close waits for `dui: windows=`.
#
# HOST PREREQUISITE (fails honestly when missing):
#   bash tools/go/build-gitui.sh -> .build/go/GOGITUI.ELF plus `git` on
#   PATH for the seed.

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
