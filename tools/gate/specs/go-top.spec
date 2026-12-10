# go-top.spec — GOTOP acceptance: list/kill, filtering, CPU/memory truth, PULSE, GPU stats, trust posture, snapshot/restore.
# Kill target pid is parsed from GOTOP's row, never pinned; closing echo is gated on kernel `status=137`.
# GOSCALE is the honest busy fixture because it holds real runnable Ms; post-`goscale: released` snapshots must show nonzero cpu_ticks.
# GPU busy/queued are instantaneous broker flags and may stay zero after synchronous RUN; assert ledger fields, not those flags.
# Trust-tab posture depends on real GRANTS.TXT rows and CAP_PROC_ADMIN (`exec -u0`).
# Runs 10/11 require GOTABWM; SETTINGS keeps wm=none for other runs so autostart cannot alter their boot shape.
# HOST PREREQUISITES: setup checks GOTOP/GOSCALE/PULSE/GPUTRIANGLE/GOTABWM ELFs.
# exec-order: assert-proven — markers are guest/kernel output or echoes gated on them.

vgate_name go-top "issue #1566 M71g: GOTOP.ELF lists a live pid and kills it in Zig TABWM on VZ; #2197: `/` filter leg; #2411: `c` gpu tab over real slot-90 counters; #2421: `t` trust tab — real grant posture + receipts; #3249: appver-1 sort+tab persistence under the Go seat; #4074: PULSE bidirectional tabs + reverse sort"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
tabwm
tabwm start
EOF

vgate_file script2.txt <<'EOF'
exec COUNTER.BIN
exec GOTOP.ELF
EOF

# `procs` is the kernel's OWN table read-back: the killed pid must show exited/137 there, which is
# what makes the kill more than a marker.
vgate_file script3.txt <<'EOF'
procs
dui close 2
echo rx-gotop-ok
EOF

# Run 02's close rides on the filter's own last marker: the clear is on the serial log before the
# window goes away.
vgate_file script3f.txt <<'EOF'
dui close 2
echo rx-gotop-filter-ok
EOF

# Run 03's busy fixture + GOTOP launch: the exec waits on `goscale: busy m=4` so both snapshots
# land inside the ~6 s spin window — the workers' pids have real per-core tick charges by then,
# while the process row is still live.
vgate_file script2u.txt <<'EOF'
exec GOSCALE.ELF
EOF

vgate_file script3u.txt <<'EOF'
exec GOTOP.ELF
EOF

vgate_setup_python_archive tools/gate/spec-support/go-top.pyar setup-01

vgate_run 01 -- \
    --screen '$RUN_DIR/screen' \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --input-string 'k' \
    --input-string-after 'top: ready' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'tasks user-exec exited status=137' \
    --script-expect 'rx-gotop-ok' --timeout 150

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'tabwm: registered'
vgate_assert 01 serial-contains 'tabwm: sidebar-rendered'
vgate_assert 01 serial-contains 'exec: loaded GOTOP.ELF'
vgate_assert 01 serial-contains 'top: open id='
vgate_assert 01 serial-contains 'top: tab-aware (full-viewport)'
vgate_assert 01 serial-contains 'top: procs n='
vgate_assert 01 serial-contains 'name=COUNTER.BIN state=running'
vgate_assert 01 serial-contains 'top: kill pid='
vgate_assert 01 serial-contains 'tasks user-exec exited status=137'
vgate_assert 01 serial-contains 'top: refreshed ok'
vgate_assert 01 serial-contains 'top: win_close'
vgate_assert 01 serial-contains 'top: exiting 43'
vgate_assert 01 serial-contains 'rx-gotop-ok'
vgate_assert 01 serial-absent '[EXC] parking:'

vgate_assert 01 python-archive tools/gate/spec-support/go-top.pyar assert-01-python-01

# The kernel's open-attribution record (`open:`) carries the DECLARED rect, immune to the seat's
# later full-viewport resize; tying it to the id the app's own `top: open id=` reported keeps the
# pin on GOTOP's window, not any neighbour's.
vgate_assert 01 python-archive tools/gate/spec-support/go-top.pyar assert-01-python-02

vgate_run 02 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --input-chords '/,c,o,u,n,t,e,r,return,/,escape' \
    --input-chords-after 'top: ready' \
    --script3 '$RUN_DIR/script3f.txt' \
    --script3-after 'top: filter cleared' \
    --script-expect 'rx-gotop-filter-ok' --timeout 150

vgate_assert 02 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 02 serial-contains 'tabwm: sidebar-rendered'
vgate_assert 02 serial-contains 'exec: loaded GOTOP.ELF'
vgate_assert 02 serial-contains 'top: ready'
vgate_assert 02 serial-contains 'top: filter open'
vgate_assert 02 serial-contains 'top: filter=counter n=1'
vgate_assert 02 serial-contains 'top: filter commit'
vgate_assert 02 serial-contains 'top: filter cleared'
vgate_assert 02 serial-contains 'top: win_close'
vgate_assert 02 serial-contains 'top: exiting 43'
vgate_assert 02 serial-contains 'rx-gotop-filter-ok'
vgate_assert 02 serial-absent '[EXC] parking:'

vgate_assert 02 python-archive tools/gate/spec-support/go-top.pyar assert-02-python-01

# Run 03: real CPU/MEM figures against a busy fixture
# The run ends on `top: refreshed ok` from the post-'r' dump, which is program output —
# assert-proven, because no pre-refresh output can emit it.
vgate_run 03 -- \
    --screen '$RUN_DIR/screen' \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2u.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --script3 '$RUN_DIR/script3u.txt' \
    --script3-after 'goscale: busy m=4' \
    --input-string 'r' \
    --input-string-after 'top: ready' \
    --script-expect 'top: refreshed ok' --timeout 240

vgate_assert 03 serial-contains 'tabwm: sidebar-rendered'
vgate_assert 03 serial-contains 'exec: loaded GOSCALE.ELF'
vgate_assert 03 serial-contains 'goscale: busy m=4'
vgate_assert 03 serial-contains 'exec: loaded GOTOP.ELF'
vgate_assert 03 serial-contains 'top: ready'
vgate_assert 03 serial-contains 'top: usage cpux10='
vgate_assert 03 serial-contains 'top: refreshed ok'
vgate_assert 03 serial-absent '[EXC] parking:'

vgate_assert 03 python-archive tools/gate/spec-support/go-top.pyar assert-03-python-01

# Run 04: PULSE renders the same real figures
# The `2` chord must ride after `pulse: tick`; a ready-anchored chord can outrun HID routing on a
# busy guest. The close waits for `pulse: key S`.
vgate_file script4p.txt <<'EOS'
exec GOSCALE.ELF
EOS

vgate_file script4q.txt <<'EOS'
exec PULSE.ELF
EOS

vgate_file script4r.txt <<'EOS'
dui close 2
EOS

vgate_run 04 -- \
    --screen '$RUN_DIR/screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script4p.txt' \
    --script2 '$RUN_DIR/script4q.txt' \
    --script2-after 'goscale: released m=4' \
    --input-chords '2,l,h,s,S' \
    --input-chords-after 'pulse: tick' \
    --script3 '$RUN_DIR/script4r.txt' \
    --script3-after 'pulse: key S' \
    --script-expect 'pulse OK' --timeout 240

vgate_assert 04 serial-contains 'exec: loaded GOSCALE.ELF'
vgate_assert 04 serial-contains 'exec: loaded PULSE.ELF'
vgate_assert 04 serial-contains 'pulse: ready'
vgate_assert 04 serial-contains 'pulse: procs '
vgate_assert 04 serial-contains 'pulse: usage cpux10='
vgate_assert 04 serial-contains 'pulse: key 2'
vgate_assert 04 serial-contains 'pulse: key l'
vgate_assert 04 serial-contains 'pulse: key h'
vgate_assert 04 serial-contains 'pulse: key s'
vgate_assert 04 serial-contains 'pulse: key S'
vgate_assert 04 serial-contains 'pulse: tab=network'
vgate_assert 04 serial-contains 'pulse: sort col=name dir=asc'
vgate_assert 04 serial-contains 'pulse: sort col=name dir=desc'
vgate_assert 04 serial-contains 'pulse: repainted'
vgate_assert 04 serial-contains 'pulse: tick'
vgate_assert 04 serial-contains 'pulse: close'
vgate_assert 04 serial-contains 'pulse OK'
vgate_assert 04 serial-absent '[EXC] parking:'

vgate_assert 04 python-archive tools/gate/spec-support/go-top.pyar assert-04-python-01

# Run 05: the agent-activity tab renders the audit lane
# The leg fails before the tab exists: `top: tab=agent` and the `top: agent` markers are never
# printed.
vgate_file script5a.txt <<'EOS'
dui close 2
echo rx-gotop-agent-ok
EOS

vgate_run 05 -- \
    --screen '$RUN_DIR/screen' \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --input-string 'g' \
    --input-string-after 'top: ready' \
    --script3 '$RUN_DIR/script5a.txt' \
    --script3-after 'top: agent rcpt lane=agent agent=- verb=session result=ok mark=v' \
    --script-expect 'rx-gotop-agent-ok' --timeout 150

vgate_assert 05 serial-contains 'exec: loaded GOTOP.ELF'
vgate_assert 05 serial-contains 'top: ready'
vgate_assert 05 serial-contains 'top: tab=agent'
vgate_assert 05 serial-contains 'top: agent n=6 verified=4 bad=2 key=yes'
vgate_assert 05 serial-absent 'auditj life=err'
vgate_assert 05 serial-absent 'auditj denial=err'
vgate_assert 05 python-archive tools/gate/spec-support/go-top.pyar assert-05-python-01
vgate_assert 05 serial-contains 'top: agent rcpt lane=agent agent=viewer verb=fs.read result=cap_required:file mark=v'
# A replayed push receipt whose name does not recompute from its epoch+seq is refused and never
# re-toasts.
vgate_assert 05 serial-contains 'top: agent rcpt lane=agent agent=devin verb=fs.write result=ok mark=!'
vgate_assert 05 serial-contains 'top: agent rcpt lane=agent agent=mallory verb=gosh.run result=ok mark=!'
vgate_assert 05 serial-contains 'top: agent rcpt lane=agent agent=ghost verb=proc.list result=ok mark=v'
vgate_assert 05 serial-contains 'top: agent rcpt lane=agent agent=- verb=session result=ok mark=v'

vgate_assert 05 serial-contains 'assist n=2 verified=1 bad=1 akey=yes'
vgate_assert 05 serial-contains 'top: agent rcpt lane=assist agent=C0001 caller=GOASSIST.ELF verb=proc.list result=ok mark=v'
vgate_assert 05 serial-contains 'top: agent rcpt lane=assist agent=C0001 caller=GOASSIST.ELF verb=fs.read result=ok mark=!'
vgate_assert 05 serial-contains 'top: win_close'
vgate_assert 05 serial-contains 'top: exiting 43'
vgate_assert 05 serial-contains 'rx-gotop-agent-ok'
vgate_assert 05 serial-absent '[EXC] parking:'

# Run 06: the gpu tab shows real slot-90 counters
# GOTOP then opens on the same boot and `c` switches to the gpu tab; the `top: gpu` marker prints
# only after the handle-free STATS op returned the broker's block.
vgate_file script6a.txt <<'EOF2'
exec GPUTRIANGLE.ELF gemm
EOF2

vgate_file script6b.txt <<'EOF2'
exec GOTOP.ELF
EOF2

vgate_run 06 -- \
    --screen '$RUN_DIR/screen' \
    --gpu3d-metal \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script6a.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --script3 '$RUN_DIR/script6b.txt' \
    --script3-after 'gputri: gemm c=19,22,43,50' \
    --input-string 'c' \
    --input-string-after 'top: ready' \
    --script-expect 'top: gpu busy=' --timeout 180

vgate_assert 06 serial-contains 'gpu3d: armed did=0x1083'
vgate_assert 06 serial-contains 'exec: loaded GPUTRIANGLE.ELF'
vgate_assert 06 serial-contains 'gputri: gemm c=19,22,43,50 submits=1 completed=1'
vgate_assert 06 serial-contains 'exec: loaded GOTOP.ELF'
vgate_assert 06 serial-contains 'top: ready'
vgate_assert 06 serial-contains 'top: tab=gpu'
vgate_assert 06 serial-contains 'top: gpu busy='
vgate_assert 06 serial-absent 'top: gpu err='
vgate_assert 06 serial-absent '[EXC] parking:'
# The runner advertised the second capset and a REAL compute pipeline; one submit reached Metal —
# the host's own ledger, not the guest's claim.
vgate_assert 06 output-contains 'VIC1 capset 0x56494331'
vgate_assert 06 output-contains 'compute=1'
vgate_assert 06 output-contains 'compute-submits=1'

vgate_assert 06 python-archive tools/gate/spec-support/go-top.pyar assert-06-python-01

# Run 07: the trust tab renders real posture
# The run's expect is CONFINE's own rendered denial: it cannot match until a refresh has observed
# a FRESH receipt inside the ring window, and the --expect-tail holds the boot for GRANTD's
# (earlier-receipted) entry and the summary to land too.
vgate_file script7a.txt <<'EOS'
net ip 10.0.0.1
net arp 10.0.0.2
exec CONFINE.BIN
exec GRANTD.BIN
exec -u0 GOTOP.ELF
EOS

vgate_file script7b.txt <<'EOS'
exec GRANTD.BIN
exec CONFINE.BIN
EOS

vgate_run 07 -- \
    --screen '$RUN_DIR/screen' \
    --net '$RUN_DIR/cap7.bin' \
    --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:9999 \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script7a.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --script3 '$RUN_DIR/script7b.txt' \
    --script3-after 'top: ready' \
    --input-string 'ta' \
    --input-string-after 'top: ready' \
    --script-expect 'top: trust denial app=CONFINE.BIN verdict=audit word=net' \
    --script-expect-tail 5 --timeout 180

vgate_assert 07 serial-contains 'exec: loaded CONFINE.BIN'
vgate_assert 07 serial-contains 'exec: loaded GRANTD.BIN'
vgate_assert 07 serial-contains 'exec: loaded GOTOP.ELF'
vgate_assert 07 serial-contains 'top: ready'
vgate_assert 07 serial-contains 'top: tab=trust'
vgate_assert 07 serial-contains 'top: trust n='
vgate_assert 07 serial-contains 'top: trust app name=CONFINE.BIN'
vgate_assert 07 serial-contains 'top: trust app name=GRANTD.BIN'
vgate_assert 07 serial-contains 'top: trust rcpt RCPT stage=kernel'
vgate_assert 07 serial-contains 'top: trust denial app=CONFINE.BIN verdict=audit word=net'
vgate_assert 07 serial-contains 'top: trust denial app=GRANTD.BIN verdict=audit word=debug'
vgate_assert 07 serial-contains 'top: trust denials n='
vgate_assert 07 serial-absent 'top: trust denials err='
vgate_assert 07 serial-absent 'top: trust table=err='
vgate_assert 07 serial-absent '[EXC] parking:'

# The confined app's rendered posture vs the kernel's own receipts: GOTOP shows granted=file and a
# denied set carrying net — and the kernel DID receipt audit:net_denied for that same app on the
# same boot.
vgate_assert 07 python-archive tools/gate/spec-support/go-top.pyar assert-07-python-01

# Run 08: the profile-info line — guest-visible identity
# GOTOP opens on the profile's own share over --virtio-fs with the ctl listener armed; the `top:
# profile` marker prints only after the slot-93 session answered — a boot in which the verb never
# reached the host, or the kernel dropped `result`, cannot emit it (assert-proven, run 03's
# convention).
vgate_file script8.txt <<'EOF'
exec GOTOP.ELF
EOF

vgate_run 08 -- --profile '$RUN_DIR/prof.virelaivm' \
    --overlay-base '$RUN_DIR/base.img' \
    --vsock --vsock-ctl \
    --screen '$RUN_DIR/screen' \
    --script '$RUN_DIR/script8.txt' \
    --script-expect 'top: profile name=prof base=base.img rollback=yes snaps=2' --timeout 150

vgate_assert 08 output-contains 'VSOCK-CTL: host listener armed port=1209'
vgate_assert 08 output-contains 'identity=org.virelaios.vm.prof (loaded)'
vgate_assert 08 serial-contains 'vsock-ctl: authed'
vgate_assert 08 serial-contains 'exec: loaded GOTOP.ELF'
vgate_assert 08 serial-contains 'top: ready'
vgate_assert 08 serial-contains 'top: profile name=prof base=base.img rollback=yes snaps=2'
vgate_assert 08 serial-absent 'top: profile refused'
vgate_assert 08 serial-absent '[EXC] parking:'

# Run 09: the mounts tab carries real free space
# The host row must carry numeric free space from the slot-37 STATFS answer, never the old EINVAL
# placeholder.
vgate_file script9.txt <<'EOS'
exec GOTOP.ELF
EOS

vgate_run 09 -- \
    --screen '$RUN_DIR/screen' \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script9.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --input-string 'm' \
    --input-string-after 'top: ready' \
    --script-expect 'top: mount host' --timeout 120

vgate_assert 09 serial-contains 'exec: loaded GOTOP.ELF'
vgate_assert 09 serial-contains 'top: ready'
vgate_assert 09 serial-contains 'top: tab=mounts'
vgate_assert 09 serial-contains 'top: mounts n='
vgate_assert 09 serial-contains 'top: mount host'
vgate_assert 09 serial-absent '[EXC] parking:'
vgate_assert 09 python-archive tools/gate/spec-support/go-top.pyar assert-09-python-01

# Run 10: the appver-1 envelope's SAVE half
# The go-fileman run 07 shape under the Go seat: GOTABWM seats the boot, `2 2` sorts the procs tab
# by NAME descending (non-default column AND direction), `r` dumps the live order, `m` makes
# mounts the active tab, then ctrl-shift-s.
vgate_file script-10.txt <<'EOF'
set GOMAXPROCS=1
vf rm SESSION.TABS
vf rm SESSION.PANES
vf rm SNAPSHOT.BUNDLE
vf rm SNAPSHOT.RESTORE
wm
exec GOTABWM.ELF
EOF

vgate_file script2-10.txt <<'EOF'
dui focus 0
exec GOTOP.ELF
EOF

vgate_file script3-10.txt <<'EOF'
wm
dui
echo rx-gotop-state-save-ok
EOF

vgate_run 10 -- \
    --screen '$RUN_DIR/screen-10' \
    --via-virtio \
    --script '$RUN_DIR/script-10.txt' \
    --script2 '$RUN_DIR/script2-10.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords '2,2,r,m,ctrl-shift-s' \
    --input-chords-after 'top: ready' \
    --script3 '$RUN_DIR/script3-10.txt' \
    --script3-after 'gotabwm: snapshot saved' \
    --script-expect 'rx-gotop-state-save-ok' --timeout 300

vgate_assert 10 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 10 serial-contains 'gotabwm: registered'
vgate_assert 10 serial-contains 'exec: loaded GOTOP.ELF'
vgate_assert 10 serial-contains 'top: tab-aware (full-viewport)'
vgate_assert 10 serial-contains 'top: ready'

vgate_assert 10 serial-absent 'top: state restored'
vgate_assert 10 serial-absent 'top: state refused'

vgate_assert 10 serial-contains 'top: refreshed ok'
vgate_assert 10 serial-contains 'top: tab=mounts'
vgate_assert 10 serial-contains 'top: mounts n='

vgate_assert 10 serial-contains 'gotabwm: state ask id='
vgate_assert 10 serial-contains 'gotabwm: state save id='
vgate_assert 10 serial-contains 'len=4 ver=1'
vgate_assert 10 serial-contains 'top: state save tab=mounts sort=name dir=desc len=4'
vgate_assert 10 serial-contains 'gotabwm: snapshot saved '
vgate_assert 10 serial-absent 'gotabwm: state drop'

vgate_assert 10 python-archive tools/gate/spec-support/go-top.pyar assert-10-python-01

vgate_assert 10 python-archive tools/gate/spec-support/go-top.pyar assert-10-python-02
vgate_assert 10 serial-contains 'rx-gotop-state-save-ok'
vgate_assert 10 serial-absent '[EXC] parking:'
vgate_assert 10 serial-absent 'exited status=139'

# Run 11: the RESTORE half
# A FRESH boot on the share run 10 left: the seat loads SESSION.TABS, re-execs GOTOP.ELF (no argv
# — the recorded row carries only the bin), and the app's restore_state request gets the blob back
# byte-intact.
vgate_file script-11.txt <<'EOF'
set GOMAXPROCS=1
vf rm SNAPSHOT.BUNDLE
wm
exec GOTABWM.ELF
EOF

vgate_file script2-11.txt <<'EOF'
dui focus 0
EOF

vgate_file script3-11.txt <<'EOF'
wm
dui
echo rx-gotop-state-restore-ok
EOF

vgate_run 11 -- \
    --screen '$RUN_DIR/screen-11' \
    --via-virtio \
    --script '$RUN_DIR/script-11.txt' \
    --script2 '$RUN_DIR/script2-11.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-11.txt' \
    --script3-after 'top: state restored' \
    --script-expect 'rx-gotop-state-restore-ok' --timeout 300

vgate_assert 11 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 11 serial-contains 'gotabwm: registered'
vgate_assert 11 serial-contains 'gotabwm: session load n=1 mode=restore'
vgate_assert 11 serial-contains 'gotabwm: session reexec n=1'
vgate_assert 11 serial-contains 'gotabwm: session exec GOTOP.ELF'
vgate_assert 11 serial-contains 'gotabwm: session live n=1'

vgate_assert 11 serial-contains 'top: open id='
vgate_assert 11 serial-contains 'top: tab-aware (full-viewport)'

vgate_assert 11 serial-contains 'gotabwm: state restore id='
vgate_assert 11 serial-contains 'len=4 ver=1'
vgate_assert 11 serial-contains 'top: tab=mounts'
vgate_assert 11 serial-contains 'top: state restored tab=mounts sort=name dir=desc'
vgate_assert 11 serial-contains 'top: mounts n='
vgate_assert 11 serial-contains 'top: procs n='
vgate_assert 11 serial-contains 'top: ready'
vgate_assert 11 serial-absent 'top: state refused'
vgate_assert 11 serial-absent 'gotabwm: state drop'
# Same ordering: the startup dump between the restore marker and `top: ready` is the post-restore
# listing — non-increasing names, and NOT the pid-ascending default a cold start would print.
vgate_assert 11 python-archive tools/gate/spec-support/go-top.pyar assert-11-python-01
vgate_assert 11 serial-contains 'rx-gotop-state-restore-ok'
vgate_assert 11 serial-absent '[EXC] parking:'
vgate_assert 11 serial-absent 'exited status=139'
