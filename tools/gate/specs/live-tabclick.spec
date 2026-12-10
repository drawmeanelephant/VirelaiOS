# live-tabclick.spec -- M37 DQ3 tab mouse interaction (issue #839)
#
# M71g (#1566): the tab HOST here is GOTOP.ELF, the Go successor to Zig
# TOP.BIN (user/go/top). It declares the SAME 40,40 512x384 rect TOP declared,
# so every coordinate below is unchanged. The subject is the strip's HIT-TEST
# geometry and its cells, which is app-agnostic — but the coordinates are not:
# they are derived from the host's own rect. GOTOP declares 40,40 512x384
# (user/go/top/main.go), so the strip is y 56..78 (host_y + title_bar_h 16) and
# its two cells are x 40..296 (container) / 296..552 (attached child), because
# paint_tab_strip lays the container's cell first. Same host and geometry as
# live-tabstrip.spec.

vgate_name live-tabclick "M37 DQ3 tab mouse interaction: click switches, × detaches, drag detaches"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_allow_rc A 0 1
vgate_allow_rc B 0 1
vgate_allow_rc C 0 1

# Use DEVCONS.BIN and keep both openers in one burst: a late attach to a slow Go host can leave
# the strip unclickable. DEVCONS declares 260,24 400x300, so the strip is y=40..62 and its cells
# are x=260..460/460..660; every coordinate assumes that geometry.
vgate_file script-A.txt <<'EOF'
wnd start
exec DEVCONS.BIN
exec TABHOLD.BIN
EOF

# boot A: click cell body → activate
vgate_setup_python_archive tools/gate/spec-support/live-tabclick.pyar setup-01

vgate_run A -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-A.txt' \
    --pointer-virtio "560,51,c" --pointer-virtio-after "tabhold: cycled" \
    --script-expect "tabhold: done" --timeout 240

# Cell 1 is the child because the container paints first; center x=560 follows the DEVCONS
# geometry. Parse the child id from this boot's attach line because the open census varies.
vgate_assert A python-archive tools/gate/spec-support/live-tabclick.pyar assert-A-python-01
vgate_assert A python-archive tools/gate/spec-support/live-tabclick.pyar assert-A-python-02

# boot B: click × → detach, no drag
vgate_run B -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-A.txt' \
    --pointer-virtio "653,50,c" --pointer-virtio-after "tabhold: cycled" \
    --script-expect "tabhold: done" --timeout 240

vgate_assert B python-archive tools/gate/spec-support/live-tabclick.pyar assert-B-python-01
vgate_assert B serial-absent "wnd: tab-drag"
vgate_assert B python-archive tools/gate/spec-support/live-tabclick.pyar assert-B-python-02

# boot C: drag out → detach at drop
vgate_run C -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-A.txt' \
    --pointer-virtio "560,51,d;560,169,u" --pointer-virtio-after "tabhold: cycled" \
    --script-expect "tabhold: done" --timeout 240

vgate_assert C serial-contains "wnd: tab-drag"

vgate_assert C python-archive tools/gate/spec-support/live-tabclick.pyar assert-C-python-01
