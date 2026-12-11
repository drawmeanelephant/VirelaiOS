# live-trust-grants.spec — live grant-table behavior over host-seeded GRANTS.TXT rows.
# Audit mode is the key invariant: confined net use must emit audit:net_denied yet still
# connect; audit records a would-be denial rather than refusing.
# Granted narrowing is word-scoped, not app-scoped: net may pass while debug stays denied.
# Hash rows are measured-exec binding checks: mismatched bytes refuse grant_stale before a
# process is born; matching bytes bind and apply the row mask.
# GRANTS.TXT itself must be unreadable/unwritable through both monitor and EL0 file seams.
# Rows key the recorded image name, so byte-identical copies are the controlled variable.

vgate_name live-trust-grants "#2419 M113c: GRANTS.TXT secret-class + measured exec + word-gate audit receipts on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_fmt kernel/src/*.zig user/src/*.zig build.zig

vgate_setup_python_archive tools/gate/spec-support/live-trust-grants.pyar setup-01

vgate_file script-01.txt <<'EOF'
vf cat GRANTS.TXT
exec TOOL.BIN head GRANTS.TXT
exec ASM.BIN PROG.S GRANTS.TXT
exec TCP.BIN
net ip 10.0.0.1
net arp 10.0.0.2
exec CONFINE.BIN
echo legs-typed
EOF

vgate_run 01 -- --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 --net-tcp-respond 10.0.0.2:9999 --script '$RUN_DIR/script-01.txt' --script-expect 'procs CONFINE.BIN exited status=18' --timeout 90

vgate_file script-02.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GRANTD.BIN
echo grantd-typed
EOF

vgate_run 02 -- --net '$RUN_DIR/cap2.bin' --net-arp-respond 10.0.0.2 --net-tcp-respond 10.0.0.2:9999 --script '$RUN_DIR/script-02.txt' --script-expect 'procs GRANTD.BIN exited status=18' --timeout 90

vgate_file script-03.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec BOUND.BIN
echo bound-typed
EOF

vgate_run 03 -- --net '$RUN_DIR/cap3.bin' --net-arp-respond 10.0.0.2 --net-tcp-respond 10.0.0.2:9999 --script '$RUN_DIR/script-03.txt' --script-expect 'procs BOUND.BIN exited status=18' --timeout 90

# --- the secret-class file: denied at both seams, untouched host-side ---
vgate_assert 01 serial-contains 'vf cat: GRANTS.TXT: permission denied'
vgate_assert 01 serial-contains 'head: GRANTS.TXT: no such file'
vgate_assert 01 serial-contains 'asm: cannot create output'
vgate_assert 01 share-contains 'GRANTS.TXT' 'CONFINE.BIN'
vgate_assert 01 share-contains 'GRANTS.TXT' '#v1'

# --- measured exec: the swapped ELF refuses by name --------------------
vgate_assert 01 serial-contains 'verdict=refused:grant_stale'
vgate_assert 01 serial-contains 'grant_stale'
# No process was born of the stale image: `name=TCP.BIN` never
# measured in — CONFINE's identical bytes are the only `tcp:` banner on
# this run.
vgate_assert 01 serial-absent 'verdict=measured name=TCP.BIN'

# --- the confined app: audit receipts AND the call still landed --------
# (status 18 is TCP.BIN's full connect/send/echo/close success path; the
# receipts can interleave inside the app's banner, so the asserts use
# the markers that survive it.)
vgate_assert 01 serial-contains 'verdict=measured name=CONFINE.BIN'
# M173c (#3044): the receipt names its principal — a monitor exec is
# uid_user, so CONFINE.BIN's measured receipt must carry uid=1000.
vgate_assert 01 serial-contains 'verdict=measured name=CONFINE.BIN uid=1000'
vgate_assert 01 serial-contains 'audit:net_denied name=CONFINE.BIN word=net'
vgate_assert 01 serial-contains 'audit:debug_denied name=CONFINE.BIN word=debug'
vgate_assert 01 serial-contains 'tcp: connected'
vgate_assert 01 serial-contains 'procs CONFINE.BIN exited status=18'

# --- the granted app: unaffected in `net`, narrowed only where rowed ---
vgate_assert 02 serial-contains 'verdict=measured name=GRANTD.BIN'
vgate_assert 02 serial-contains 'tcp: connected'
vgate_assert 02 serial-contains 'procs GRANTD.BIN exited status=18'
vgate_assert 02 serial-absent 'name=GRANTD.BIN word=net'
vgate_assert 02 serial-contains 'name=GRANTD.BIN word=debug'

# --- the hash-bound app: the row's digest matches, so the mask applies --
# A wrong digest would refuse `grant_stale` (the TCP.BIN leg); a matching
# one measures in and applies — net is granted (the connect lands, no
# `net` denial) while `debug` receipts under the narrowed mask. Same
# bytes as CONFINE/GRANTD: the binding, not the image, is the variable.
vgate_assert 03 serial-contains 'verdict=measured name=BOUND.BIN'
vgate_assert 03 serial-absent 'verdict=refused'
vgate_assert 03 serial-contains 'tcp: connected'
vgate_assert 03 serial-contains 'procs BOUND.BIN exited status=18'
vgate_assert 03 serial-absent 'name=BOUND.BIN word=net'
vgate_assert 03 serial-contains 'name=BOUND.BIN word=debug'
