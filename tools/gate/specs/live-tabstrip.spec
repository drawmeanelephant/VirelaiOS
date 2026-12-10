# live-tabstrip.spec — kernel/WM tab-strip chrome pixels, using GOTOP as the host app.
# GOTOP is deliberate: under a WM seat NOTE produced no observable chrome, so it cannot host
# this app-agnostic chrome proof; GOTOP declares its own rect and accepts TABHOLD.
# Pixel geometry must derive from the host declaration: TOP declares 40,40 512x384, with
# strip samples inside x=host_x..host_x+width and y after the 16px title band within the
# 22px tab bar.
# Do not resurrect the retired 56,56 coordinate assumptions; they put samples outside the strip.

vgate_name live-tabstrip "M37 DQ2 tab-strip chrome: attached tabs paint visible strip"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

# M71g (#1566): the two openers are SPLIT across script stages. Measured on
# the first retarget attempt: as one burst, TABHOLD.BIN (Zig, opens in
# milliseconds) reached the kernel's tab-attach BEFORE the Go client's window
# existed — `wnd: tab-attach child=2 parent=3` landed ahead of
# `open: id=3 owner=2` — and the container then composited nothing at all (the
# frame carried the desktop fill and no client pixels anywhere). Exec'ing
# TABHOLD only after the client's own `top: ready` puts the attach after the
# container exists, which is the order these coordinates were derived from.
vgate_file script-A.txt <<'EOF'
wnd start
exec GOTOP.ELF
EOF

vgate_file script2-A.txt <<'EOF'
exec TABHOLD.BIN
EOF

# HOST PREREQUISITE (fails the gate honestly when missing):
#   bash tools/go/build-gotop.sh   ->  .build/go/GOTOP.ELF
vgate_setup_python_archive tools/gate/spec-support/common.pyar stage-gotop-elf

vgate_run A -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-A' \
    --script '$RUN_DIR/script-A.txt' \
    --script2 '$RUN_DIR/script2-A.txt' --script2-after "top: ready" \
    --snapshot-after "tabhold: cycled" \
    --script-expect "tabhold: done" --timeout 240

# vgate_assert A serial-contains "wnd: tab-attach child=3 parent=2"
# Census-tolerant form: the attach's child/parent ids depend on window-open
# order. Kernel ids are free-slot order from user_window_id_base=2, and the
# retired Zig notepad's M42 SX4 open waited on a host theme-sync round trip
# before win_open — that regression could land TABHOLD at id 2 with the text
# client at id 3. Under NOTE.ELF either order is still possible, so the check
# stays census-based: WND prints `wnd: tab-attach` ONLY on a successful
# attach, so its existence with child != parent is the proof: TABHOLD
# attached to the text client, never itself.
vgate_assert A python-archive tools/gate/spec-support/live-tabstrip.pyar assert-A-python-01
vgate_assert A serial-contains "tabhold: cycled"
vgate_assert A serial-absent "[EXC] parking:"

vgate_assert A snapshot-archive 'snap-A-*.raw' tools/gate/spec-support/live-tabstrip.pyar assert-A-snapshot-01
