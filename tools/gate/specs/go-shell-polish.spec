# go-shell-polish.spec -- M98i (issue #2135) class-B acceptance gate: the
# whole M98 arc on VZ in one spec, one leg per card so a single regression
# names its card. Boot 01 rides serial GOSH end to end (cwd, glob, alias,
# history, dirstack, toolbox, jobs/Ctrl-C, contextual Tab, time CMD, the \?
# prompt); boot 02 rides the DEFAULT Go seat for the window-only legs (tab
# title follows cwd, Ctrl-X Ctrl-E through hosted GOEDIT). Legs that move
# the cwd restore it before the next leg.
#
# HOST PREREQUISITES (fail the gate honestly when missing): .build/go/
#   GOSH.ELF (tools/go/build-gosh.sh), GOEDIT.ELF (build-goedit.sh),
#   GOTABWM.ELF (build-gotabwm.sh).
# exec-order: assert-proven -- boot 01 ends on m98i-01-done, printed only by
# the post-interrupt burst; boot 02 ends on rx-polish-02-ok, gated on the
# post-GOEDIT submit marker.

vgate_name go-shell-polish "issue #2135 M98i: the M98 arc's acceptance journey -- every card's leg on VZ (serial GOSH + hosted seat)"
# Boot 02 stays pure cv like every seat spec: its legs need no directory listing, and the wm
# autostart's exec lookup races the FUSE session init when virtiofs is armed (observed:
# "GOTABWM.ELF not on the share" on an armed, seeded dir).
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script-01a.txt <<'EOF'
settings set prompt [\\?]
exec GOSH.ELF serial
EOF

vgate_file script-02a.txt <<'EOF'
dui focus 0
EOF

# Boot 02, phase 2 (monitor): release GOEDIT's hosted window after its own `goedit: present`
# (printed after the window exists and the first frame is up).
vgate_file script-02b.txt <<'EOF'
dui close 5
EOF

# Boot 02, phase 3 (monitor): end marker, gated on the edited line's submit.
vgate_file script-02c.txt <<'EOF'
echo rx-polish-02-ok
EOF

# 's tee payload, byte-equal on the host after the pipe runs.
vgate_file tee-expected.txt <<'EOF'
a
b
EOF

# The alias STARTUP.SH defines runs in both boots; it is the only startup line, so the typed
# choreography below owns history ordering.
vgate_file STARTUP.SH <<'EOF'
alias hi='echo alias-ok'
EOF

vgate_setup_python_archive tools/gate/spec-support/go-shell-polish.pyar setup-01

# The foreground COUNTER.BIN is LAST: it never returns, so nothing in this burst may follow it.
# script-01c carries the Ctrl-C byte, gated on the child's own `counter: alive` so the interrupt
# lands while it runs (the spike lesson: a same-burst \x03 queues behind the child and never
# reaches the interrupter).
vgate_setup_python_archive tools/gate/spec-support/go-shell-polish.pyar setup-02

vgate_run 01 -- \
    --screen '$RUN_DIR/screen-01' \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-01a.txt' \
    --script2 '$RUN_DIR/typed-01.bin' --script2-after 'gosh: attached' \
    --script3 '$RUN_DIR/typed-01c.bin' --script3-after 'counter: alive' \
    --script-expect 'm98i-01-done' --timeout 240

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'gosh: attached'

vgate_assert 01 python-archive tools/gate/spec-support/go-shell-polish.pyar assert-01-python-01

vgate_assert 01 serial-contains 'gosh: job 1 done exit=137'
vgate_assert 01 serial-contains 'gosh: interrupt pid='
vgate_assert 01 share-equals M98TEE.TXT tee-expected.txt
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'fatal error: runtime:'

# --- boot 02: the DEFAULT Go seat (title sync + Ctrl-X Ctrl-E) ---
vgate_run 02 -- \
    --screen '$RUN_DIR/screen-02' \
    --via-virtio \
    --script '$RUN_DIR/script-02a.txt' \
    --script-after 'gotabwm: win focus' \
    --input-chords 'c,d,space,M,9,8,D,I,R,return,c,d,space,.,/,M,9,8,D,I,R,ctrl-x,ctrl-e' \
    --input-chords-after 'gosh: prompt' \
    --script2 '$RUN_DIR/script-02b.txt' \
    --script2-after 'goedit: present' \
    --script3 '$RUN_DIR/script-02c.txt' \
    --script3-after 'gosh: line cd ./M98DIR' \
    --script-expect 'rx-polish-02-ok' --timeout 300

vgate_assert 02 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 02 serial-contains 'gosh: attached'
vgate_assert 02 serial-contains 'goedit: present'
vgate_assert 02 serial-contains 'goedit: close'

vgate_assert 02 serial-contains 'gotabwm: title id=3 Sh — M98DIR'

vgate_assert 02 python-archive tools/gate/spec-support/go-shell-polish.pyar assert-02-python-01
vgate_assert 02 share-contains GOSH-HISTORY.TXT 'cd ./M98DIR'

vgate_assert 02 python-archive tools/gate/spec-support/go-shell-polish.pyar assert-02-python-02

vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'fatal error: runtime:'
