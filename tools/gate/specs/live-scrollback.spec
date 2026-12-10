# live-scrollback.spec -- window-terminal scrollback depth and Ctrl+Shift+F
# search: sourced output overflows grid into history, view scroll reaches
# the top, and search finds exactly one hit.
# TERM.BIN is required because scroll/search chrome exists only on input.zig's
# focused-terminal route; serial console cannot enter it. Keys ride synthesized
# custom-virtio input (`--via-virtio`), not the dead host view path; the input
# report must show dropped=0.
# Sourced lines are grid-only: `term: line` means an interactive editor submit.
# The interactive FILL-COMPLETE echo proves synchronous runSource finished;
# keep FILL.SH within the 2048-byte buffer.
# `tty: search: 1 matches` is depth proof: the token exists once in unified
# history+grid and 151 rows exceed the 128-row grid.
# events=111 is pinned observed truth (112 minus one stably swallowed edge).
# Do not "fix" it.

vgate_name live-scrollback "milestone-eighteen card T1 class-B gate (issue #404) + M73k depth/search (issue #1637):"
vgate_repeat 1 BOOTS
vgate_runner_flags -Xswiftc -DSPIKE
vgate_share seed

vgate_setup_python_archive tools/gate/spec-support/live-scrollback.pyar setup-01

vgate_file script.txt <<'EOF'
exec GOTERM.ELF
EOF

# The `input` report is a MONITOR command (monitor.zig cmd_input), so it
# rides script2 to the serial console after the chord tail proves delivery
# — not the chords themselves (which type into TERM.BIN's session).
vgate_file input.txt <<'EOF'
input
EOF

vgate_setup_python_archive tools/gate/spec-support/live-scrollback.pyar setup-02

# input-string: the source line THEN the interactive barrier echo — each
# submits through the editor (klog + done), and runSource finishes inside
# line one, so `term: line echo FILL-COMPLETE` is the fill-complete
# barrier. Click (68,76 = live-term-depth's proven in-window point, dui
# click-to-focus + selection, both harmless: searchOpen clears selection)
# and the 77 chords key off that same marker; the search-critical f token
# is stroke ~44 (~12 s in), long after focus lands (dui tick ~2 s).
#
# 77 chord tokens: 40 PageUp (320 lines of view travel -> row 0, clamped)
# + 3 PageDown (both directions at depth) + ctrl-shift-f + the 12-char
# pattern `veryoldalpha` + escape (captured by the open bar, never pushed)
# + `echo scroll keys ok` + return (submitted -> klog = the tail assert
# and the script2 trigger). The `input` command moved to script2.
vgate_run 01 -- --display --input --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --input-string 'source FILL.SH'$'\n''echo FILL-COMPLETE'$'\n' \
    --input-string-after 'goterm: attached' \
    --pointer-virtio '68,76,c' \
    --pointer-virtio-after 'goterm: line echo FILL-COMPLETE' \
    --input-chords "pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pageup,pagedown,pagedown,pagedown,ctrl-shift-f,v,e,r,y,o,l,d,a,l,p,h,a,escape,e,c,h,o,space,s,c,r,o,l,l,space,k,e,y,s,space,o,k,return" \
    --input-chords-after 'goterm: line echo FILL-COMPLETE' \
    --input-chords-delay 0.3 \
    --script2 '$RUN_DIR/input.txt' \
    --script2-after 'goterm: line echo scroll keys ok' \
    --script-expect "input: armed=1 fifo=0/64 dropped=0 events=111" \
    --timeout 300

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'goterm: attached'
vgate_assert 01 serial-contains 'goterm: line source FILL.SH'
vgate_assert 01 serial-contains 'goterm: line echo FILL-COMPLETE'
vgate_assert 01 serial-contains 'tty: search: 1 matches'
vgate_assert 01 serial-contains 'goterm: line echo scroll keys ok'
vgate_assert 01 serial-contains 'input: armed=1 fifo=0/64 dropped=0 events=111'
vgate_assert 01 serial-absent '[EXC] parking:'
