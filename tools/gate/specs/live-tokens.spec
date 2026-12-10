# live-tokens.spec -- M37 DQ4 design tokens & cohesion

vgate_name live-tokens "M37 DQ4 design tokens & cohesion"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

# M66c / #1485: A0/B0 (exec the deleted Zig notepad) retired with it.
# The kernel theme table and its hex values stay pinned by A5/B5 (DEVCONS);
# A4/B4 (SYSMON) retired with SYSMON.BIN in M71g — see the note below.

# M60 / #1297: A2/B2 (exec EDIT.BIN) retired with the Zig editor.
# M60 / #1374: A3/B3 (exec FILE.BIN) retired with Zig FILE.BIN.
# M62h / #1406: A1/B1 (exec CALC.BIN) retired with Zig CALC.BIN. The remaining
# runs pin DEVCONS tokens.

# M71g (#1566): A4/B4 (exec SYSMON.BIN) RETIRED with SYSMON.BIN itself — the
# Zig system monitor is gone and its Go successor GOTOP.ELF paints the Go token
# table, not the Zig one, so it cannot carry a cross-language pin. Named
# coverage lost: SYSMON's own content-area pixels (its header surface, active
# tab, content surface) in dark and light. What SURVIVES, and is why this is a
# retirement rather than a gap: A5/B5 still exec a Zig app (DEVCONS.BIN), still
# assert the kernel theme table's hex values in both themes, and still scan the
# window chrome the kernel paints (title, surface, muted separator, bg, shadow)
# in dark and light — the same table the retired runs pinned.
vgate_file script-A5.txt <<'EOF'
settings set theme dark
settings set shadow on
exec DEVCONS.BIN
EOF

vgate_run A5 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-A5' \
    --script '$RUN_DIR/script-A5.txt' \
    --snapshot-after 'devcons: settled' \
    --script-expect 'devcons: settled' --timeout 150

vgate_assert A5 serial-contains 'devcons: tokens theme=dark bg=0x182026 surface=0x222d35 border=0x334155 accent=0x3b82f6'
vgate_assert A5 serial-absent '[EXC] parking:'
vgate_assert A5 python-archive tools/gate/spec-support/live-tokens.pyar assert-A5-python-01

vgate_file script-B5.txt <<'EOF'
settings set theme light
settings set shadow on
exec DEVCONS.BIN
EOF

vgate_run B5 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-B5' \
    --script '$RUN_DIR/script-B5.txt' \
    --snapshot-after 'devcons: settled' \
    --script-expect 'devcons: settled' --timeout 150

vgate_assert B5 serial-contains 'devcons: tokens theme=light bg=0xf1f5f9 surface=0xffffff border=0xcbd5e1 accent=0x2563eb'
vgate_assert B5 serial-absent '[EXC] parking:'
vgate_assert B5 python-archive tools/gate/spec-support/live-tokens.pyar assert-B5-python-01
