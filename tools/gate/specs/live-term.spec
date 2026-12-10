# live-term.spec -- M45 card SH6 class-B gate (issue #1082, ADR 0020 A),
# retargeted by M73d (#1628) onto GOTERM.ELF — the canonical terminal; the
# Zig TERM.BIN front-end retires into M60's leftovers (the verbose status
# ledger is pinned in git history at ddd00578).
#
# GOTERM.ELF (EL0, tabapp client) opens a .user window, opens /dev/tty,
# attaches the window front-end via sys_tty_attach(2, id), and runs the
# shared shlib core (M73c #1627). The seam this gate proves is unchanged:
# the kernel drains the terminal output ring into a bounded grid and renders
# it into the bound window (A4); window keys are encoded by hid_to_bytes into
# the terminal input queue (A5); closing auto-detaches (A6). Boot default is
# unchanged -- the monitor keeps the raw console and GOTERM never touches
# it. Markers are emitted in single writes (the SMP heartbeat splits lines).
# GOTERM says `goterm:` where TERM.BIN said `term:`; every assertion below
# moved by prefix alone (the M66c/NOTE precedent) — none dropped: the SGR
# thresholds, the M73a-2 frame-rune proofs, and the M73h exact-RGB
# truecolour proofs keep their ORIGINAL coordinates, because GOTERM declares
# the classic terminal rect 64,48,640,400 — the rect TERM.BIN declared.
#
# The rect is load-bearing, not cosmetic (observed 2026-09-22, M73d):
# 640px = 80 grid columns = the kernel grid's default, so syncWindowCols
# never reflows (Screen.reflow early-outs when cols is unchanged). A 512px
# window forced an 80->64 reflow of live history and the window kept
# painting PRE-clear rows while the grid itself held the fresh content —
# the typed burst never reached the scanout. Retired TERM.BIN (always
# 640) never reflowed; every 512px tabapp client did (GOSH and GOTERM both
# went stale, control stayed green — the four-cell A/B).
#
# COMPOSITOR REGIME: this gate boots WITHOUT GOTABWM.ELF on the share, so
# `wm: autostart` falls back to shim compositing and GOTERM's kind-8
# declare is refused (asserted below; the plain .user window paints — the
# pre-retirement gate ran this same regime: the old header's "default
# GOTABWM seat" claim was aspirational, it never staged the binary).
# Capture is the M69b settle recipe (go-dogfood run 03): a monitor echo
# 4s after `goterm: done` releases --cvc-snap (a fresh guest capture), so
# the frame holds settled output instead of the boot frame.
#
# HOST PREREQUISITE (fails the gate honestly when missing):
#   bash tools/go/build-goterm.sh   ->  .build/go/GOTERM.ELF
#
# M80f (#1723) run 03: DSR query through the real window tty. The reply is
# synthesized by the kernel and enters the same bounded input FIFO as keys;
# the next shell read and completion marker prove it cannot wedge the session.
# The class-A corpus pins the exact reply bytes and queue ordering.
#
# M80g (#1715) run 05: OSC through the real window tty. The typed printf
# carries `ESC ] 0 ; osctitle-1715 BEL` (window title) and
# `ESC ] 52 ; c ; aGVsbG8= BEL` (clipboard copy). Both receipts print from
# the MONITOR after the kernel parsed the sequence out of the typed line:
# `dui`'s registry row shows the new title of record, `clip` prints the
# decoded bytes. The class-A corpus pins the parser itself (consumed,
# never painted); delivery rides the window pump beside the M80f replies.
#
# M73m (#1662) run 02 — the palette the USER chose, live: same boot shape,
# but after `goterm: done` has painted the DEFAULT (dark) grid, the monitor
# writes a NON-default palette through the REAL store (`settings set theme
# custom` + palette_fg/bg/accent) and `dui focus` composites. The very next
# frame must show the chosen colours on cells that were painted BEFORE the
# write — no reboot, no re-exec — at exact RGB (0x20ff9e on 0x0b1020), while
# the 38;2/48;2 truecolour pair keeps its exact app-driven RGB (Amendment E
# semantics: a palette never restyles an app's colours) and the old dark
# default green is gone from the client area. Run 01 is untouched and stays
# the dark-theme byte-parity evidence.

vgate_name live-term "#1082 SH6 + M72b + M73d #1628: GOTERM window tty paints SGR cells (classic rect, shim compositing)"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
set GOMAXPROCS=1
exec GOTERM.ELF
EOF

vgate_file script2.txt <<'EOF'
echo shot-term-pixels
dui
EOF

vgate_file script3.txt <<'EOF'
echo rx-live-term-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/live-term.pyar setup-01

vgate_run 01 -- --display --input --via-virtio --screen '$RUN_DIR/screen' \
    --script '$RUN_DIR/script.txt' \
    --input-string "printf '\\e[2J\\e[H\\e[31mRED\\e[0m \\e[1;44;97mBOLD\\e[0m\\n\\e[93m\\xE2\\x94\\x8C\\xE2\\x94\\x80\\xE2\\x94\\x90\\xE2\\x94\\x82\\xE2\\x94\\x94\\xE2\\x94\\x98 \\xC3\\xA9 \\xE4\\xBD\\xA0\\e[0m\\n\\e[38;2;255;128;71;48;2;17;34;51mTC\\e[0m'"$'\n' \
    --input-string-after 'goterm: attached' \
    --cvc-snap --snapshot-after 'shot-term-pixels' --snapshot-out '$RUN_DIR/snap' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'goterm: done' --script2-delay 4 \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'shot-term-pixels' \
    --script-expect 'rx-live-term-ok' \
    --timeout 150

vgate_assert 01 serial-contains 'goterm: ready'
vgate_assert 01 serial-contains 'goterm: attached'
vgate_assert 01 serial-contains 'goterm: declare refused'
vgate_assert 01 serial-contains 'goterm: line printf'
vgate_assert 01 serial-contains 'goterm: done status=0'
vgate_assert 01 serial-contains 'user user rect=64,48,640,400'
vgate_assert 01 serial-absent '\[EXC\]'
vgate_assert 01 serial-absent '[EXC] parking:'

vgate_assert 01 snapshot-archive 'snap-*.raw' tools/gate/spec-support/live-term.pyar assert-01-snapshot-01

# --- M73m (#1662) run 02: the user's palette, applied LIVE ------------------
# Same boot shape as run 01 (classic rect, shim compositing, one exec). The
# burst paints the DEFAULT (dark) grid first; only after `goterm: done` does
# the monitor write a non-default palette through the REAL store, and the
# `dui focus` line below composites — the snapshot therefore reads cells that
# were painted BEFORE the write, recoloured by it. The share assertions lift
# the SETTINGS.TXT that chose it.
vgate_file script2-palette.txt <<'EOF'
settings set theme custom
settings set palette_fg 20ff9e
settings set palette_bg 0b1020
settings set palette_accent ff7733
dui focus 0
dui
echo shot-palette
EOF

vgate_file script3-palette.txt <<'EOF'
echo rx-live-palette-ok
EOF

vgate_run 02 -- --display --input --via-virtio --screen '$RUN_DIR/screen-palette' \
    --script '$RUN_DIR/script.txt' \
    --input-string "printf '\\e[2J\\e[HDEFAULTINK \\e[38;2;255;128;71;48;2;17;34;51mTC\\e[0m\\n'"$'\n' \
    --input-string-after 'goterm: attached' \
    --script2 '$RUN_DIR/script2-palette.txt' \
    --script2-after 'goterm: done' --script2-delay 4 \
    --script3 '$RUN_DIR/script3-palette.txt' \
    --script3-after 'shot-palette' --script3-delay 4 \
    --cvc-snap --snapshot-after 'shot-palette' --snapshot-out '$RUN_DIR/palette' \
    --script-expect 'rx-live-palette-ok' \
    --timeout 150

vgate_file script3-dsr.txt <<'EOF'
echo rx-live-dsr-ok
EOF

vgate_run 03 -- --display --input --via-virtio --screen '$RUN_DIR/screen-dsr' \
    --script '$RUN_DIR/script.txt' \
    --input-string "printf '\\e[6n'"$'\n' \
    --input-string-after 'goterm: attached' \
    --script2 '$RUN_DIR/script3-dsr.txt' \
    --script2-after 'goterm: done status=0' --script2-delay 1 \
    --script-expect 'rx-live-dsr-ok' --timeout 150

vgate_assert 03 serial-contains 'goterm: attached'
vgate_assert 03 serial-contains 'goterm: line printf'
vgate_assert 03 serial-contains 'goterm: done status=0'
vgate_assert 03 serial-absent '\[EXC\]'
vgate_assert 03 serial-absent '[EXC] parking:'

# M80h (#1724): F5 travels through the real XHCI/custom-virtio input path
# into the bound GOTERM tty. The monitor report runs after the injected key
# and pins both the HID usage and the xterm final byte; class-A encoder tests
# pin the complete F1-F12/Insert vocabulary.
vgate_file script3-fkey.txt <<'EOF'
input
echo rx-live-fkey-ok
EOF

vgate_run 04 -- --display --input --screen '$RUN_DIR/screen-fkey' \
    --script '$RUN_DIR/script.txt' \
    --input-chords 'f5' \
    --input-chords-after 'goterm: attached' \
    --script3 '$RUN_DIR/script3-fkey.txt' \
    --script3-after 'goterm: prompt' --script3-delay 10 \
    --script-expect 'rx-live-fkey-ok' \
    --timeout 60

vgate_assert 04 serial-contains 'kb-usage=0x3f'
vgate_assert 04 serial-contains 'kb-byte=~'

# M80g (#1715): a title and a clipboard copy, both injected as a typed
# printf through the REAL tty seam. Receipts are read back from the
# kernel: the window title of record (`dui`) and the shared clipboard
# (`clip`). Markers follow the readback, never precede it.
vgate_file script2-osc.txt <<'EOF'
dui
clip
echo rx-live-osc-ok
EOF

vgate_run 05 -- --display --input --via-virtio --screen '$RUN_DIR/screen-osc' \
    --script '$RUN_DIR/script.txt' \
    --input-string "printf '\\e]0;osctitle-1715\\x07\\e]52;c;aGVsbG8=\\x07'"$'\n' \
    --input-string-after 'goterm: attached' \
    --script2 '$RUN_DIR/script2-osc.txt' \
    --script2-after 'goterm: done status=0' --script2-delay 4 \
    --script-expect 'rx-live-osc-ok' \
    --timeout 150

vgate_assert 05 serial-contains 'goterm: attached'
vgate_assert 05 serial-contains 'goterm: line printf'
vgate_assert 05 serial-contains 'goterm: done status=0'
vgate_assert 05 serial-contains 'osctitle-1715 user rect=64,48,640,400'
vgate_assert 05 serial-contains 'clip: hello'
vgate_assert 05 serial-absent '\[EXC\]'
vgate_assert 05 serial-absent '[EXC] parking:'

vgate_assert 02 serial-contains 'goterm: ready'
vgate_assert 02 serial-contains 'goterm: attached'
vgate_assert 02 serial-contains 'goterm: done status=0'
# The write went through the real store AND persisted to the share.
vgate_assert 02 serial-contains 'settings: theme=custom (persisted)'
vgate_assert 02 serial-contains 'settings: palette_fg=20ff9e (persisted)'
vgate_assert 02 serial-contains 'settings: palette_bg=0b1020 (persisted)'
vgate_assert 02 serial-contains 'settings: palette_accent=ff7733 (persisted)'
# The repaint trigger: focus the console terminal (window id 0 — this boot's
# registry has no clock, observed 2026-09-23) forces mark+composite, and the
# registry dump that follows shows the windows still dirty from the write.
vgate_assert 02 serial-contains 'dui focus: focused=0'
vgate_assert 02 serial-contains 'user user rect=64,48,640,400'
vgate_assert 02 serial-absent '\[EXC\]'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 share-contains SETTINGS.TXT 'theme=custom'

# Ordering is the live-apply claim: grid painted -> palette written ->
# composited -> snapshot. A write that raced ahead of the paint would put
# the custom colours on a first frame and prove nothing about LIVE apply.
vgate_assert 02 python-archive tools/gate/spec-support/live-term.pyar assert-02-python-01

vgate_assert 02 snapshot-archive 'palette-*.raw' tools/gate/spec-support/live-term.pyar assert-02-snapshot-01
