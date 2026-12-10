# go-gostalgia.spec -- M95b (#2010) + M95c (#2011) + M95f (#2014): the
# pinned Gostalgia tree built as a GOOS=virelai guest through the overlay
# mechanism. Run 01 is the M95b adapter gate (mem:// IPC, file primitives,
# sys_exec'd child, in-band shutdown) and is unchanged. Runs 02-04 are the
# M95c terminal backend gate: GOSTALGIA.ELF's Bubble Tea v1 shell on a
# GOTABWM-hosted window tty, driven by real HID keystrokes — never
# synthetic app input. Runs 06-07 are the M95f packaging gate: the
# APPS.TXT v2 row launched from the seat's own launcher over real HID,
# the hosted window on the strip + kernel registry with its title, and
# clean exit back to the desktop.
#
#   run 02: render + echo + typed `exit` -> status 0. The exec waits for
#           `gotabwm: present` — the seat's adoption handoff then leaves
#           the new tab focused with no `dui focus <n>` (window ids
#           recycle; the seat's own chrome can hold a pinned one).
#   run 03: seat relayout resize + WIN_CLOSE. ctrl-shift-v cycles the
#           live seat's split (needs the staged CHARMHELLO tab), both
#           panes re-rect through wm_apply_rect -> WIN_RESIZE -> 80x19.
#   run 04: text-grid readback — kernel selection -> ctrl-shift-c copy ->
#           monitor `clip` — proves typed commands reached the shell and
#           its replies painted the grid; ctrl-c exits via the sig seam.
#   run 05: font-zoom resize — `font large` is the kernel's own WIN_RESIZE
#           delivery (M80i): the bound grid re-flows to the 10x21 rung and
#           the app re-reads TerminalCell — 80x40 -> 80x31.
#   run 06: launcher exec — ctrl-space + typed filter `gostalgia` + Return
#           over real HID runs the APPS.TXT v2 row's argv; `exit` typed on
#           the bound tty exits 0; a post-exit Enter on the emptied strip
#           re-opens the launcher (desktop took the keyboard back).
#   run 07: same launch, then the rail close-x click (rightmost 16 px of
#           the single cell, y<22) drives closeTabByID -> WmctlWinClose ->
#           WIN_CLOSE -> the same in-band shutdown seam -> status 0.
#   run 08: M95g acceptance (#2015) — the full guest journey in one cold
#           boot: seat -> launcher exec -> the marker-paced shell session
#           (launch + echo, dir + type on the seeded manifest, apps
#           LIVE/READY, a clipboard-pasted `call fs/read` byte channel)
#           -> a marker-triggered raw-framebuffer snapshot whose glyph
#           decode proves the seeded document byte-exact -> typed `exit`
#           -> status 0, window gone, focus on the desktop.
#   run 09: M195a (#3306) durable home, write half — a launcher-exec'd
#           shell (the seat hands focus, no hardcoded window id) pastes a
#           clip-seeded `call fs/write` that lands keep.txt under
#           /users/guest, which the card's mount binds to /host/GS/home;
#           share-equals proves the bytes are on the armed share (a
#           memory-backed env could never put them there).
#   run 10: durable home, readback half — a fresh boot over the same
#           share mounts the same host root and `type keep.txt` answers
#           fs/read ok: bytes written by a process that no longer exists,
#           on a boot that never ran it.
#
# HOST PREREQUISITE: `.build/go/GSSMOKE.ELF` and `.build/go/GOSTALGIA.ELF`
# via `bash tools/go/build-gostalgia.sh` (overlay leg; --no-overlay is the
# fail-before leg — the staged pin has no cmd/gssmoke and refuses).
#
# exec-order: assert-proven -- every run ends on markers only the exec'd
# program emits (`gostalgia: done`, `procs GOSTALGIA.ELF exited status=0`,
# `gssmoke: done`); no script-supplied echo gates a run's end.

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

# script-02c's bare `dui` registry dump doubles as the post-echo repaint
# barrier: it runs 2 s after the echo reply marker, so the guest-side
# snapshot (on `dui[`) reads the repainted grid.
vgate_file script-02c.txt <<'EOF'
dui
EOF

vgate_file script-05.txt <<'EOF'
exec GOSTALGIA.ELF
EOF

# No `dui focus <n>`: a hardcoded id can land on seat chrome (window ids
# are recycled — 2026-10-25 the seat's M52 client-death probe held id 3).
# The seat's own adoption handoff (`tab open`/`host focus`) leaves the new
# tab focused; the python assert below correlates the ids instead.
vgate_file script-05b.txt <<'EOF'
font large
EOF

# `dui` runs 2 s after the 80x31 marker — the post-zoom repaint barrier,
# same shape as script-02c.
vgate_file script-05c.txt <<'EOF'
dui
EOF

vgate_file script-03.txt <<'EOF'
exec GOSTALGIA.ELF
EOF

vgate_file script-03b.txt <<'EOF'
exec CHARMHELLO.ELF
EOF

# `dui` first (geometry evidence + the screenshot marker); the close is
# the seat's own ctrl-shift-w chords after `dui[` — one per tab, never a
# hardcoded window id (ids recycle — the clock can hold the pinned one).
vgate_file script-03c.txt <<'EOF'
dui
EOF

vgate_file script-04.txt <<'EOF'
exec GOSTALGIA.ELF
EOF

# `clip` prints the clipboard lines on the console — the readback half of
# the echo proof. The boot's failsafe close is a real seat chord, not
# `dui close <n>`: ctrl-shift-w after `tty: copy` drops WIN_CLOSE on the
# focused tab, so a stalled ctrl-c still ends the run at status 0.
vgate_file script-04c.txt <<'EOF'
clip
EOF

# --- M95f run-06/07 inputs ---------------------------------------------------
# Baseline process snapshot before the launcher runs anything: its
# `procs: count=` line doubles as the chords anchor, since script delivery
# is already gated on the seat's first present.
vgate_file script-06.txt <<'EOF'
procs
EOF

# The kernel registry dump while GOSTALGIA is hosted — the dui[ row set is
# what the post-exit dump is diffed against.
vgate_file script-06b.txt <<'EOF'
dui
EOF

# Post-exit snapshot. `procs` proves the registry returned to its
# pre-launch rows; `dui` proves the window is gone and kernel focus fell
# back to the desktop (`focused=0`); `procs receipt` emits the one-shot
# `runtime-receipt` line that anchors the post-exit Enter keystroke.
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
# `strace exec` bypasses the monitor's "exec: loaded" print (it calls
# esp_exec.exec_file directly); "gssmoke: ready" is the load evidence.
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

# Slot evidence: decode the strace records, map sys_* names to ADR 0007
# slot numbers, and require the adapter set. This deliberately does NOT
# assert argument layout — only that the program burned the named slots
# and that no adapted path came back ENOSYS.
vgate_assert 01 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-01-python-01

# Between-run restore for boots 02-05 (evaluated after run 01, before run
# 02 — vgate.sh's tag-filtered assert loop): drop the wm=none override so
# the default GOTABWM seat autostarts and the window-tty legs can bind a
# hosted window. The same write on tag 02 guarantees the medium rung for
# 03-05's cell math.
vgate_assert 01 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-01-python-02

# --- boot 02: render + echo + `exit` ---------------------------------------
# The chain, each step gated on a marker only the guest produces:
#   gotabwm: present   -> script-02 `exec GOSTALGIA.ELF`: the seat anchor
#                        is not optional — an exec that races the seat's
#                        boot declares into an unregistered WM mailbox,
#                        the window is never adopted, and no grant ever
#                        arrives (the run-05 defect class). Post-present,
#                        every chrome window already exists, so the seat's
#                        adoption handoff (`tab open`/`host focus`) leaves
#                        the new tab focused — no `dui focus <n>` (ids
#                        recycle; the clock can hold the pinned one).
#   exec GOSTALGIA.ELF  -> the app opens its .user window, the seat hosts
#                        it (content-viewport grant -> WIN_RESIZE -> 80x40),
#                        gsport/tty binds /dev/tty to the window and the
#                        Bubble Tea shell starts. `gostalgia:` markers ride
#                        the kernel console (fd 1), never the tty.
#   call app/list ok    -> --input-string types `echo m95c tty echo ok`:
#                        real HID key reports -> bound-tty bytes (the
#                        adapter maps the kernel's LF Enter to the CR the
#                        Charm key table names `enter`) -> the shell's IPC
#                        round trip to the echo app. The gate is the
#                        Init discovery call, not the focus marker: the
#                        model's `busy` flag drops every key until
#                        `app/list` returns (observed r2: focus held,
#                        keys fanned out to the seat AND the bound tty,
#                        no `call ...echo ok` — typed inside the busy
#                        window). Focus still held: nothing re-opens a
#                        window between `dui focus` and this marker.
#   call ...echo ok     -> --screenshot-after captures the repainted frame.
#   call ...echo ok +2s -> script-02c `dui`: registry dump (geometry
#                        evidence) and the `dui[` marker that the
#                        guest-side snapshot and the exit chords key on —
#                        2 s guarantees the app's own repaint is what the
#                        snapshot sees.
#   dui[                -> --input-chords types `exit` + Return ->
#                        sys/shutdown -> the in-band seam -> closedMsg ->
#                        tea.Quit -> teardown -> status 0.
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
# The two size markers pin the declared rect's cells and the seat's
# full-viewport grant (the font-zoom rung change lives on run 05).
vgate_assert 02 serial-contains 'gostalgia: size 80x24'
vgate_assert 02 serial-contains 'gostalgia: size 80x40'
# gsport/tty's one-shot marker on the first non-empty tty read — the
# kernel's key push reached the bound terminal and the app drained it.
vgate_assert 02 serial-contains 'tty: input n='
vgate_assert 02 serial-contains 'gostalgia: call app/list ok'
vgate_assert 02 serial-contains 'gostalgia: call app/com.gostalgia.echo/echo ok'
vgate_assert 02 serial-contains 'gostalgia: shutdown reason='
vgate_assert 02 serial-contains 'gostalgia: done'
vgate_assert 02 serial-contains 'procs GOSTALGIA.ELF exited status=0'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'
vgate_assert 02 serial-absent 'panic:'

# Semantics, not a pinned id: the window the app attached is the window
# the seat adopted AND the window it host-focused — the typed echo and
# the exit chords land on the bound tty (run 05's python assert pins the
# same correlation; `dui focus <n>` was dropped because ids recycle).
vgate_assert 02 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-02-python-01

# Between-run restore for boots 03-05: guarantee the medium rung — the
# cell math below (80x19 splits, the readback drag, the 80x31 zoom)
# assumes it, and a persisted font_size survives across these boots.
# Same block deletes SESSION.TABS: the seat restores it on the NEXT boot
# and the restored tab is a placeholder row — a real strip cell whose
# window id is dead. Run 03's applySplit then rects tabs.At(0) (the
# ghost) through WmctlSetWindowRect, fails honestly, and the split never
# happens (observed r3: `session load n=1 mode=restore`, `rail n=2`, two
# chord WM_KEYs, no `split` marker). go-dogfood boots 03->04 hit the same
# class and use this same between-run-assert slot for the delete (the
# setup hooks all run before boot 01, so there is nowhere earlier to put
# it); vgate.sh does the harness-level equivalent for WINDOWS.SAV.
vgate_assert 02 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-02-python-02

# The render frame at the medium rung: lipgloss' rounded border in ANSI 62
# (0x5f5fd7 = the kernel's xterm256 palette, terminal.zig xterm256Rgb)
# around the whole grid plus the accent line in 117 (0x87d7ff). The
# scanout is 2x the 1280x720 logical geometry; the 80-col grid occupies
# the left 640 logical px at 8x16 cells.
vgate_assert 02 snapshot-archive 'gos-02-after' tools/gate/spec-support/go-gostalgia.pyar assert-02-snapshot-01

# The post-zoom frame, from the guest's own composed scanout 2 s after the
# resize marker: same border and accent at the 10x21 rung (grid now
# 80x31 -> 800x667 px inside the window). A resize the app never saw would
# leave it painting the 80x40 layout into the re-flowed 31-row grid —
# wrapped borders and a drowned prompt, not this.
vgate_assert 02 snapshot-archive 'gos-02-snap-*.raw' tools/gate/spec-support/go-gostalgia.pyar assert-02-snapshot-02

# --- boot 03: seat relayout resize + WIN_CLOSE ----------------------------
#   exec GOSTALGIA.ELF            -> hosted, grants 80x40.
#   gostalgia: ready endpoint=    -> script-03b execs CHARMHELLO: the
#                                  strip's second tab — ctrl-shift-v only
#                                  splits with >= 2 tabs (hid.go).
#   charmhello: ready             -> --input-chords ctrl-shift-v x2: the
#                                  seat's live split cycle none -> V ->
#                                  H. Each press also reaches the
#                                  kernel's focused-terminal paste chord —
#                                  `tty: paste 0 bytes` with the empty
#                                  clipboard, harmless.
#   gotabwm: split h              -> both panes re-rect through
#                                  wm_apply_rect -> WIN_RESIZE to the
#                                  owners -> `gostalgia: size 80x19`
#                                  (1280x335 pane, (335-16)/16).
#   split h + 3 s                 -> script-03c `dui` (dump + the `dui[`
#                                  marker the screenshot keys on, after
#                                  the repaint) then the chords2 close:
#                                  ctrl-shift-w twice — the seat's own
#                                  close chord drops WIN_CLOSE on each
#                                  focused tab (charmhello, then
#                                  Gostalgia) -> the in-band seam ->
#                                  status 0. No window id is pinned.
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

# Same semantic correlation as runs 02/05: gostalgia's bound window is
# the seat's first adopted+focused tab (charmhello adopts second).
vgate_assert 03 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-03-python-01

# Same between-run delete as tag 02: run 03's declares (gostalgia +
# charmhello) wrote two SESSION.TABS rows; boot 04 would otherwise
# restore two dead-id placeholder tabs.
vgate_assert 03 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-03-python-02

# The post-split frame (3 s after the relayout, before the close): the
# shell border survives in whichever half-pane the seat assigned it, and
# the OTHER half carries no border ink — a repaint the resize never
# triggered would leave the old layout clipped or spilled, not a clean
# pane-bounded frame.
vgate_assert 03 snapshot-archive 'gos-03-after' tools/gate/spec-support/go-gostalgia.pyar assert-03-snapshot-01

# --- boot 04: text-grid readback + ctrl-c ---------------------------------
#   exec GOSTALGIA.ELF -> hosted shell; `call app/list ok` means the model
#   is interactive.
#   gotabwm: present   -> script-04 `exec GOSTALGIA.ELF` — the adoption
#   handoff focuses the bound window; no `dui focus <n>` (ids recycle).
#   call app/list ok   -> --input-string types `echo m95c readback echo`
#   (the Init-discovery marker — the model drops keys while `busy`, same
#   as run 02).
#   call ...echo ok    -> --pointer-virtio drags over the transcript rows
#   (content top = the kernel's ~24 px title band; the drag spans rows ~6-8
#   at the 8x16 rung — the command + reply rows — sized to fit inside the
#   512 B clipboard with the reply intact) -> `dui: term sel begin/end`.
#   sel end            -> --input-chords ctrl-shift-c copies the focused
#   window's selection (`tty: copy N bytes`), then ctrl-c lands 0x03 in
#   the bound tty -> gsport/tty's seam + the model's ctrl+c key -> clean
#   quit.
#   tty: copy          -> script-04c `clip` prints the clipboard lines on
#   the console — the text-grid readback half of the echo proof (the reply
#   text the app painted is read back cell-for-cell) — then a
#   ctrl-shift-w failsafe so a stalled ctrl-c still ends the boot.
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

# Same semantic correlation as runs 02/03/05.
vgate_assert 04 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-04-python-01

# The readback: `clip` prints the whole clipboard after one `clip: ` prefix,
# so a multi-row copy lands as the `clip:` line plus continuation rows. The
# typed command's reply — `m95c readback echo [echo #1]` — must appear
# inside the copied span, which proves the full round trip in grid cells:
# HID bytes -> shell -> IPC -> paint -> cells -> selection -> clipboard.
# `tty: copy` reports a nonzero byte count.
vgate_assert 04 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-04-python-02

# Same between-run delete as tags 02/03 before boot 05.
vgate_assert 04 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-04-python-03

# --- boot 05: font-zoom resize + `exit` -------------------------------------
# The font-zoom half of the resize contract, on its own boot so every step
# keeps a marker gate:
#   gotabwm: present   -> script-05 `exec GOSTALGIA.ELF`. The seat anchor
#                        is not optional: an exec that races the seat's
#                        boot declares into an unregistered WM mailbox —
#                        DeclareFullscreen is refused, the window is never
#                        adopted, and no full-viewport grant ever arrives
#                        (observed 2026-10-25: attach ahead of `mode
#                        live`, no `tab open`, the leg stuck at the
#                        declared 640x400 — `size 64x18` at the zoom).
#   size 80x40         -> script-05b `font large`: gated on the grant
#                        itself, never a delay — the kernel's own
#                        WIN_RESIZE fan-out (apply_grid_font_size) ->
#                        NoteResize re-reads the now-10x21 rung ->
#                        `gostalgia: size 80x31`.
#   size 80x31 + 2 s   -> script-05c `dui`: registry dump + the `dui[`
#                        barrier for the large-font screenshot and exit.
#   dui[               -> --screenshot-after captures the repainted frame;
#                        --input-chords types `exit` -> status 0.
# The `gotabwm: win leak id=` line is the seat's deliberate M52
# client-death probe (a window opened and never closed so the kernel's
# exit seam must reap it) — present on every live-seat boot, not a bug.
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
# The font-zoom leg: NoteResize re-read TerminalCell and reported the
# 10x21 rung's cells — the resize path the seat's pixel payload cannot
# express on its own.
vgate_assert 05 serial-contains 'gostalgia: size 80x31'
vgate_assert 05 serial-contains 'gostalgia: shutdown reason='
vgate_assert 05 serial-contains 'gostalgia: done'
vgate_assert 05 serial-contains 'procs GOSTALGIA.ELF exited status=0'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'
vgate_assert 05 serial-absent 'panic:'

# Semantics, not a pinned id: the window the app attached is the window
# the seat adopted AND the window it host-focused — the exit chords land
# on the bound tty without a `dui focus <n>` (which once refocused the
# recycled id the seat's leak probe was holding).
vgate_assert 05 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-05-python-01

# The large-font frame still carries the lipgloss border (ANSI 62) and the
# accent line (117): a repaint that never ran would leave the border at the
# old rung's glyph rows; the counts stay well above the medium-rung floor.
vgate_assert 05 snapshot-archive 'gos-05-after' tools/gate/spec-support/go-gostalgia.pyar assert-05-snapshot-01

# Repeat-cycle hygiene: on BOOTS>1 the next cycle's boot 02 would restore
# this boot's Gostalgia tab as a dead-id placeholder otherwise.
vgate_assert 05 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-05-python-02

# --- boot 06: launcher exec + typed `exit` (M95f) ----------------------------
# The chain, each step gated on a marker only the guest produces:
#   gotabwm: present   -> script-06 `procs`: the pre-launch process rows;
#                        `procs: count=` is the chords anchor.
#   procs: count=      -> --input-chords types ctrl-space, the filter
#                        `gostalgia`, Return: the seat's own launcher
#                        decodes APPS.TXT (decode receipt reports the v2
#                        field counts), filters to one row, and execs
#                        `GOSTALGIA.ELF shell --root /host/GS`.
#   launcher exec      -> the app declares a fullscreen hosted window
#                        (`gotabwm: tab open id=`, `gotabwm: session
#                        write n=`), gsport/tty binds it, Bubble Tea runs.
#   call app/list ok   -> script-06b `dui` (kernel window registry while
#                        hosted) AND --input-string types `exit` — the
#                        Init-discovery marker means the model's busy
#                        window is past and the declare's focus handoff
#                        settled.
#   exited status=0 +3s-> script-06c `procs` + `dui` + `procs receipt`:
#                        post-exit registry, focus, and process dumps.
#   runtime-receipt    -> --input-key Return on the emptied strip: the
#                        start surface's keyboard affordance re-opens the
#                        launcher — the desktop took the keyboard back.
#                        The receipt lands deep into the tail under load
#                        (script-06c's three dumps run ~4 s past the 3 s
#                        delay), so the tail is 16 s: the injected key
#                        must leave real drain budget for the seat to
#                        consume it and print `launcher open` again.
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

# Launcher path: the seat opened its launcher, decoded the manifest's v2
# fields (a v2 row with argv/caps bumps those counts), filtered to exactly
# the Gostalgia row, and exec'd it with the row's fixed argv. The filter
# marker reports len(filtered): app rows + file hits + the M165f/M191b
# "Search files for '<q>'" row every non-empty query appends — so
# q=gostalgia is n=2 (one app + the search row; `files` reports zero name
# hits), the same +1 convention go-dogfood's q=term n=2 and go-wm-hid's
# q=zzzqq n=1 already pin.
vgate_assert 06 serial-contains 'gotabwm: launcher open n='
vgate_assert 06 serial-contains 'gotabwm: launcher filter q=gostalgia n=2'
vgate_assert 06 serial-contains 'gotabwm: launcher files q=gostalgia n=0'
vgate_assert 06 serial-contains 'gotabwm: launcher exec GOSTALGIA.ELF argv=shell --root /host/GS'
vgate_assert 06 serial-absent 'gotabwm: launcher missing'
# Window-list evidence: the seat's strip gained a tab and persisted the
# session; SESSION.TABS carries the declared title in its fixed-width
# field.
vgate_assert 06 serial-contains 'gotabwm: tab open id='
vgate_assert 06 serial-contains 'gotabwm: session write n='
vgate_assert 06 serial-contains 'gostalgia: tty attached window='
vgate_assert 06 serial-contains 'gostalgia: ready endpoint='
vgate_assert 06 serial-contains 'gostalgia: call app/list ok'
# Clean exit through the in-band seam.
vgate_assert 06 serial-contains 'gostalgia: shutdown reason='
vgate_assert 06 serial-contains 'gostalgia: done'
vgate_assert 06 serial-contains 'procs GOSTALGIA.ELF exited status=0'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 serial-absent 'exited status=139'
vgate_assert 06 serial-absent 'panic:'
# The persisted window list names the tab by title.
vgate_assert 06 share-contains SESSION.TABS 'Gostalgia'

# Registry/geometry diff, both sides of the exit: the dui[ dump while
# hosted carries a row owned by the Gostalgia pid (correlated from the
# kernel's per-name records — runtime-receipt / zombie procs row — not a
# guessed pid); the post-exit dump has no row for that owner, reports
# focused=0 (kernel focus fell back to the terminal/desktop), `procs:
# count=` returned to its pre-launch value with no GOSTALGIA row left,
# and the seat opened its launcher a second time on the post-exit Enter.
vgate_assert 06 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-06-python-01

# No crash receipt: the supervisor writes CRASH/*.TXT only for failed
# children; a clean shell exit must leave both plausible roots empty.
vgate_assert 06 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-06-python-02

# Between-run cleanup so boot 07 does not restore boot 06's dead-id tab.
vgate_assert 06 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-06-python-03

# --- boot 07: launcher exec + rail close-x (M95f) ----------------------------
# Same launcher chain as run 06; the exit leg is the seat's real close
# affordance instead of a typed command:
#   call app/list ok -> --pointer-virtio clicks 1272,10: with one tab the
#                      cell paints [0,1280) and railCloseZoneAt puts the
#                      close-x in the rightmost 16 px -> applyRailClose ->
#                      closeTabByID -> WmctlWinClose -> WIN_CLOSE -> the
#                      same in-band shutdown seam -> status 0.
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
# The close affordance markers: the seat issued the close through the WM
# seam and the strip went empty.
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

# Same registry/focus/process diff as run 06 — the WIN_CLOSE path must
# leave the desktop in the same state the typed `exit` did.
vgate_assert 07 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-07-python-01

vgate_assert 07 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-07-python-02

# Repeat-cycle hygiene, same as tag 05. Run 05's `font large` persists in
# SETTINGS.TXT across boots (the same hazard the boot-03 restore guards
# against); boot 08's cell math (8x16 medium rung, `size 80x40`, the
# raw-snap glyph decode) assumes medium, so restore the defaults here.
vgate_assert 07 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-07-python-03


# --- boot 08: M95g acceptance journey --------------------------------------
# The card's end-to-end journey in ONE cold boot on the default seat, every
# step marker-gated (issue #2015):
#   gotabwm: present   -> script-08 `procs` prints the pre-launch process
#                        rows; `procs: count=` anchors the summon chord.
#   procs: count=      -> --input-key Return on the empty strip: the start
#                        surface's keyboard affordance opens the launcher
#                        (same empty-strip path run 06's post-exit Enter
#                        uses) — real HID, never a script line.
#   launcher open      -> --input-string types the `gostalgia` filter +
#                        Return; the seat decodes the v2 row and execs
#                        `GOSTALGIA.ELF shell --root /host/GS`.
#   call app/list ok   -> the Init-discovery refresh: the model's busy
#                        window is past, the declare's focus handoff has
#                        settled. script-08b seeds the kernel clipboard
#                        with the raw-IPC command line — `clip <text>` is
#                        the only channel that carries `"`/`{`/`}` (the
#                        HID chord table has no such glyphs, and the
#                        tokenizer's single-quote arm keeps the JSON
#                        byte-exact) — and dumps the hosted registry;
#                        --screenshot-after `dui[` captures the shell at
#                        its prompt for the pixel assert. --input-chords
#                        begins the session at the fixed 0.25 s/stroke
#                        cv-input pace. The model drops keys while busy
#                        and one command's busy window covers its own IPC
#                        call plus the trailing app/list refresh — ~1.4 s
#                        measured — so every command carries a `space`x12
#                        settle tail (a dropped space is free, an
#                        accepted one pads an empty line the next
#                        submit's TrimSpace eats):
#     stop com.gostalgia.echo      normalize the auto-started app -> READY
#     launch com.gostalgia.echo    the card's `launch` leg (app/launch)
#     echo m95g-token              the card's `echo` leg (the in-process
#                                  echo app reflects the token — the call
#                                  marker is contract; the reply row is
#                                  on-screen)
#     dir /                        root of the seeded env VFS (fs/list)
#     type /apps/manifests/com.gostalgia.echo.json
#                                  the host-seeded document (fs/read —
#                                  the runtime writes the echo manifest
#                                  into /apps/manifests at compose time;
#                                  deterministic bytes asserted exactly
#                                  below)
#     apps                         registry lists echo LIVE · PID (app/list)
#     stop com.gostalgia.echo      the card's `stop` leg (app/stop)
#     apps                         registry lists echo READY again
#     cls                          wipes the transcript synchronously so
#                                  the reply block that follows paints
#                                  top-anchored inside the frame
#     <ctrl-shift-v>               pastes `call fs/read {"path":...}` —
#                                  the raw IPC call returns the seeded
#                                  document as base64 inside the grid:
#                                  the byte-exact readback channel
#     call sys/ping                UNIQUE terminal marker — every other
#                                  method fires earlier in the session,
#                                  so its receipt proves the pasted
#                                  fs/read command completed. The receipt
#                                  itself is emitted inside the IPC call,
#                                  before Bubble Tea necessarily paints
#                                  the result, so it is NOT the scanout
#                                  trigger: script-08d arms a kernel
#                                  `timer probe 2000` after it, and the
#                                  probe's deadline output fires the
#                                  kind-4 scanout request only after the
#                                  repainted rows have had a timer-proven
#                                  settle window. The guest streams the
#                                  real 1280x720 BGRX framebuffer back
#                                  over queue 4 and the snapshot assert
#                                  glyph-decodes the `data_base64` block
#                                  straight off the pixels — the byte
#                                  proof never touches pointer input, so
#                                  the seat's drop-oldest event queue
#                                  cannot eat it under the keystroke
#                                  flood the way the earlier drag-based
#                                  proof could.
#     cvspike: snap n=1            the guest's stream-completion receipt;
#                                  only then does --input-chords2 type
#                                  `exit` <return>, so the close can never
#                                  race the scanout request. `exit` ->
#                                  tea.Quit -> the seam: shutdown
#                                  reason=shell exited -> done -> status 0.
#   exited status=0 +3s-> script-08c: `procs` + `dui` (post-exit registry,
#                        focus) + `procs receipt` (clean-exit record) +
#                        `clip` (the clipboard still holds the seeded
#                        paste line) + `tty` (the binding list is empty
#                        post-exit: `tty: none`) + `input` (HID counters).
#
# The medium-atlas glyph table the snapshot assert decodes against is
# lifted out of kernel/src/font_atlas_data.zig at setup time (setup
# python runs at the repo root) — the gate tests the font the kernel
# actually renders, not a stale copy.
vgate_setup_python_archive tools/gate/spec-support/go-gostalgia.pyar setup-02

vgate_file script-08.txt <<'EOF'
procs
EOF

# `clip <text>` seeds the clipboard with the raw-IPC command line for the
# ctrl-shift-v paste leg (single-quoted: the JSON survives the tokenizer
# byte-exact); `dui` is the hosted-registry dump AND the screenshot
# marker (`dui[` fires once the shell is painted and idle).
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

# script4 carries no scripted delay knob; it does not need one. The
# monitor's timer probe itself is the deterministic delay: this command
# returns immediately, and its completion line prints only when the kernel
# deadline fires roughly two seconds later.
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

# The seat presented itself and the launcher walked the v2 row over HID.
vgate_assert 08 serial-contains 'gotabwm: present'
vgate_assert 08 serial-contains 'procs: count='
vgate_assert 08 serial-contains 'gotabwm: launcher open n='
vgate_assert 08 serial-contains 'gotabwm: launcher filter q=gostalgia n=2'
vgate_assert 08 serial-contains 'gotabwm: launcher exec GOSTALGIA.ELF argv=shell --root /host/GS'
vgate_assert 08 serial-absent 'gotabwm: launcher missing'
# The hosted window landed on the strip and in the session file.
vgate_assert 08 serial-contains 'gotabwm: tab open id='
vgate_assert 08 serial-contains 'gotabwm: session write n='
vgate_assert 08 serial-contains 'gostalgia: tty attached window='
vgate_assert 08 serial-contains 'gostalgia: size 80x40'
vgate_assert 08 serial-contains 'gostalgia: ready endpoint='
vgate_assert 08 serial-contains 'tty: input n='
# The journey's call legs, each through loggedCaller's receipt.
vgate_assert 08 serial-contains 'gostalgia: call app/list ok'
vgate_assert 08 serial-count 'gostalgia: call app/stop ok' 2
vgate_assert 08 serial-contains 'gostalgia: call app/launch ok'
vgate_assert 08 serial-contains 'gostalgia: call app/com.gostalgia.echo/echo ok'
vgate_assert 08 serial-contains 'gostalgia: call fs/list ok'
vgate_assert 08 serial-count 'gostalgia: call fs/read ok' 2
vgate_assert 08 serial-contains 'gostalgia: call sys/ping ok'
# The paste delivered the raw-IPC line into the bound tty.
vgate_assert 08 serial-contains 'tty: paste '
# Clean shutdown through the in-band seam.
vgate_assert 08 serial-contains 'gostalgia: shutdown reason=shell exited'
vgate_assert 08 serial-contains 'gostalgia: done'
vgate_assert 08 serial-contains 'procs GOSTALGIA.ELF exited status=0'
vgate_assert 08 serial-absent '[EXC] parking:'
vgate_assert 08 serial-absent 'exited status=139'
vgate_assert 08 serial-absent 'panic:'
vgate_assert 08 serial-absent ' err='
vgate_assert 08 share-contains SESSION.TABS 'Gostalgia'

# Step order: every leg's receipt must land after the one before it —
# presence alone does not prove the journey ran in sequence.
vgate_assert 08 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-08-python-01

# Window/focus/process diff — same pid-correlated contract as run 06:
# hosted while running, gone after exit, focus fell back, and `procs`
# returned to baseline modulo one clean zombie.
vgate_assert 08 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-08-python-02

# Byte-exact document proof off the real framebuffer: the snapshot
# trigger fired on the timer-probe completion after `call sys/ping ok` —
# after `cls` re-anchored the transcript, the pasted `call fs/read` reply,
# and every earlier leg — so the streamed 1280x720 BGRX frame shows the
# whole reply block, and the exit chord cannot race the capture.
# Each of the 40x76 content cells is glyph-decoded against the medium
# atlas staged at setup (binary ink mask, argmin Hamming over cp 32..126 —
# calibrated on a captured session: ~0.1 s, lossless on this palette).
# Row content only (cols 1..76): the lipgloss `│`/`─` frame cells are
# skipped structurally so their non-ASCII fallbacks cannot inject noise.
# Squashing every decoded row to the base64 alphabet rejoins the
# hard-wrapped payload seamlessly — the expected 296-char payload must be
# a literal substring, then its decode must equal the exact manifest
# bytes apps.SeedManifests writes at compose time
# (json.MarshalIndent(echo.Manifest()) + '\n', computed on the host).
vgate_assert 08 snapshot-archive 'snap-08-*.raw' tools/gate/spec-support/go-gostalgia.pyar assert-08-snapshot-01

# No crash receipt, and none may name GOSTALGIA* — the supervisor writes
# CRASH/*.TXT only for failed children; a clean shell exit leaves both
# plausible roots empty of Gostalgia-named files.
vgate_assert 08 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-08-python-03

# The real-scanout pixel assert at the prompt: script-08b's `dui[` fires
# while the shell sits idle at `C:\users\guest>` — the lipgloss border
# (ANSI 62), the accent header (117), and the gold prompt/badge (221)
# must all be on the framebuffer.
vgate_assert 08 snapshot-archive 'gos-08-after' tools/gate/spec-support/go-gostalgia.pyar assert-08-snapshot-02

# Repeat-cycle hygiene, same as tags 05-07.
vgate_assert 08 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-08-python-04

# --- boot 09: durable /users/guest — the write half (M195a #3306) --------
# The card's mount binds the shell's home to a gsport/vfs HostFS over
# /host/GS/home. This boot proves the write half: a file created through
# the shell's own fs service lands ON THE SHARE — a memory-backed env
# could never put it there. Boot 10's fresh shell reads it back.
# Launch goes through the seat's own launcher (run 08's path), never a
# monitor exec + `dui focus <n>` — the hosted window's id is the boot's
# own numbering, and a hardcoded id can hand focus to a chrome window.
#   procs: count=         -> --input-key Return on the empty strip: the
#                          start surface's affordance opens the launcher.
#   launcher open         -> --input-string types the `gostalgia` filter +
#                          Return; the seat execs the v2 row's argv and
#                          hands the new window keyboard focus itself.
#   ready endpoint=       -> script-09b seeds the kernel clipboard with
#                          `call fs/write {"path":"/users/guest/keep.txt",
#                          ...}` — `clip <text>` is the only channel that
#                          carries JSON byte-exact (run 08's lesson).
#   call app/list ok      -> --input-chords: settle spaces, ctrl-shift-v +
#                          Return — the pasted write submits while the
#                          model is idle.
#   call fs/write ok      -> --input-chords2: `exit` — the write receipt
#                          is the honest gate; a refused write leaves the
#                          chords unfired and the run to its timeout.
#   exited status=0       -> KEEP.TXT must still be on the share for
#                          boot 10 — share-equals pins its bytes.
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

# Between-run hygiene for boot 10 — same two writes as tags 02-08: a
# SESSION.TABS row from this boot's declare would restore a dead-id
# placeholder, and the medium rung is the cell math's assumption.
vgate_assert 09 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-09-python-01

# --- boot 10: durable home — the readback half ---------------------------
# A fresh boot over the same share: the shell mounts the same host root
# (`home durable` again), and `type keep.txt` — all lowercase, so plain
# chords carry it — answers `call fs/read ok`: bytes written by a process
# that no longer exists, on a boot that never ran it. The exit chords
# wait on that receipt, so a missing file ends the run on the timeout,
# never a false pass.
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

# Repeat-cycle hygiene, same as tags 05-08.
vgate_assert 10 python-archive tools/gate/spec-support/go-gostalgia.pyar assert-10-python-01
