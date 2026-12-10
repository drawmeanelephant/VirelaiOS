# go-top.spec -- M71g (issue #1566) class-B gate: GOTOP.ELF lists a live
# process, kills it with `k`, and closes -- full-viewport inside Zig TABWM.
#
# user/go/top is a tabapp client: init -> declare (kind-8 WM_RPC) -> sys_procs
# (slot 7) -> paint -> `k` arms the selected pid through sys_kill (slot 29) ->
# the kernel converts it into the reserved status 137 -> window close.
#
# The card's D2 is "kill is the live proof, not a pretty chart", so this spec
# proves the kill against a process it first listed by NAME (the pid is read
# out of GOTOP's own row line, not pinned, so the boot's pid allocation stays
# free to move). GOTOP.ELF is the successor to Zig TOP.BIN and SYSMON.BIN, both
# deleted by this card; it keeps TOP's `top:` marker vocabulary and its
# 40,40 512x384 declaration, so the retargeted live-* specs moved by binary
# name.
#
# exec-order: assert-proven -- the run ends on `rx-gotop-ok`, which only the
# script prints, and the stage gate that forwards the close waits on the
# kernel's own `tasks user-exec exited status=137` (the kill's consequence),
# so a boot in which the kill never landed cannot reach the echo.
#
# Run 02 (issue #2197) is the filter leg: TOP.BIN's retired text filter is
# back on the Go kit's widgets.TextInput. `/` opens the field, typed text
# live-narrows the table (the row dump then shows only matching names), Enter
# commits it, `/` reopens the committed text and Escape clears it -- the full
# list returns. The leg fails before the widget exists: none of its `top:
# filter*` markers are ever printed.
#
# Run 03 (issue #2198) is the real-figures leg: GOSCALE.ELF's four spinning
# workers saturate the cores for a ~6 s window, so a GOTOP snapshot taken
# after `goscale: released` MUST show that pid's cpu_ticks > 0 — under the
# pre-0047 kernel the `top: usage` marker and the cpu=/mem= row fields do not
# exist at all, so every assert below fails before this card. GOSCALE is the
# honest fixture: it holds real runnable Ms instead of parking between
# yields, which is exactly what tick-attributed accounting measures.
#
# Run 04 is the PULSE half — and, since M194f (#3286), PULSE's registry-
# pinned owning leg: PULSE.ELF's negotiated read prints
# `pulse: usage cpux10= memused= memtotal=` right after `pulse: ready` when
# the v2 rows arrived — absent on a v1 kernel — and a `2` chord repaints the
# Processes tab with real CPU%/MEM columns over the same busy guest. The
# `2` rides after `pulse: tick` (the armed 1 Hz timer's first marker). The
# same burst then proves #4074's navigation verbs: `l`/`h` cycle tabs in both
# directions, `s` advances the process sort column, and `S` reverses its
# direction. The close waits on `pulse: key S`, and the run ends on
# `pulse OK`, so the leg pins face + tick + keys + named quit.
#
# Run 06 (issue #2411, M111d) is the gpu tab leg: GPUTRIANGLE's `gemm`
# journey runs one real Metal compute submit first (slot-90 sys_gpucomp,
# --gpu3d-metal arms the VIC1 device), then GOTOP opens and `c` switches to
# the gpu tab. The `top: gpu` marker is printed only after the handle-free
# STATS op returned, so its submits/completed/lastus fields are nonzero
# evidence of a real kernel — the run ends on that marker (assert-proven,
# the same convention run 03 uses). busy/queued are the broker's
# instantaneous flags: a synchronous RUN leaves both at zero once its fence
# completes, so the assert pins the ledger, not the flags.
#
# Run 07 (issue #2421, M113e) is the trust tab leg: a confined app and a
# granted app run under real GRANTS.TXT rows first (CONFINE.BIN's socket
# path receipts the kernel's own audit:net_denied while still connecting —
# audit mode records, does not refuse), then GOTOP opens through the
# monitor's admin spawn (`exec -u0`, the CAP_PROC_ADMIN half of the slot-89
# gate) and `t` renders per-app posture: uid, declared-vs-granted words,
# the measured sha256 against the row's pin, the ADR 0055-derived
# publisher fingerprint, and the published RCPT.TXT receipts. The kernel's
# own denial receipts on the same serial log cross-prove the rendered
# denied-word sets are real.
#
# The old-row decode leg is pinned on the host, not here: a v2 kernel always
# answers a tagged request with v2 rows, so "v1 stream decodes correctly"
# is `go test ./vi ./top` (TestProcsV2OldKernel, TestUsageGoneOnV1) plus the
# kernel-side byte-frozen snapshot test.
#
# Runs 10/11 (issue #3249, M192d) are the appver-1 state legs, and they seat
# GOTABWM — the snapshot chord and SESSION.TABS restore are Go-seat features
# (Zig TABWM owns neither). Run 10 sorts the procs tab name-descending (`2
# 2`), dumps the order (`r`), makes mounts the active tab (`m`), then
# ctrl-shift-s asks the seat to take GOTOP's 4-byte blob — `u8 fmtver | u8
# page | u8 col | u8 dir` — into SESSION.TABS's app_state trailer. Run 11 is
# the fresh boot on that share: the seat session-reexecs GOTOP.ELF, the
# restore_state request hands the blob back at appver=1, and the startup row
# dump lands in the same name-descending order on the mounts tab — sorted
# like you left it. Staging GOTABWM.ELF arms the kernel's compiled
# wm=gotabwm autostart, so SETTINGS.TXT carries wm=none to keep runs 01-09
# booting exactly as before (the go-emoji/go-term idiom).
#
# HOST PREREQUISITES (fail the gate honestly when missing):
#   bash tools/go/build-gotop.sh                    -> .build/go/GOTOP.ELF
#   bash tools/go/build-go.sh tools/go/smpscale.go  -> .build/go/GOSCALE.ELF
#   bash tools/go/build-pulse.sh                    -> .build/go/PULSE.ELF
#   bash tools/go/build-gputriangle.sh              -> .build/go/GPUTRIANGLE.ELF
#   bash tools/go/build-gotabwm.sh                  -> .build/go/GOTABWM.ELF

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

# The close is driven from the harness only AFTER the kernel has reported the
# killed process's exit, so both the kill and its consequence are on the serial
# log before the window goes away. `procs` is the kernel's OWN table read-back:
# the killed pid must show exited/137 there, which is what makes the kill more
# than a marker.
vgate_file script3.txt <<'EOF'
procs
dui close 2
echo rx-gotop-ok
EOF

# Run 02's close rides on the filter's own last marker: the clear is on the
# serial log before the window goes away.
vgate_file script3f.txt <<'EOF'
dui close 2
echo rx-gotop-filter-ok
EOF

# Run 03's busy fixture + GOTOP launch: the exec waits on `goscale: busy m=4`
# so both snapshots land inside the ~6 s spin window — the workers' pids have
# real per-core tick charges by then, while the process row is still live.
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

# The kill is real: the pid GOTOP ARMED is the pid its own listing showed for
# COUNTER.BIN, the listing came first, and the counter stops afterwards.
vgate_assert 01 python-archive tools/gate/spec-support/go-top.pyar assert-01-python-01

# The declared window IS the design frame (issue #3792): apps-V1R00 draws
# GOTOP at 512x412 = the win_open rect + the seat's 28px titlebar. The
# kernel's open-attribution record (`open:`) carries the DECLARED rect,
# immune to the seat's later full-viewport resize; tying it to the id the
# app's own `top: open id=` reported keeps the pin on GOTOP's window, not
# any neighbour's. A shrunk or stretched declaration fails here before a
# review lane ever compares the face.
vgate_assert 01 python-archive tools/gate/spec-support/go-top.pyar assert-01-python-02

# Run 02 -- the `/` filter leg (issue #2197). One cv-input chord sequence does
# the whole dance: `/` opens the field, `counter` narrows the table to the one
# matching row, `return` commits it, `/` reopens the committed text and
# `escape` clears it -- the unfiltered list comes back. Each edit dumps the
# filtered rows (`top: row pid=`), so the serial holds the row names the list
# showed, not just a count.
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

# The filter really narrowed the LIVE table: between `top: filter open` and
# `top: filter cleared` every row line the app dumped names COUNTER.BIN and
# nothing else (non-match rows hidden), and after the clear the dumped list
# names the seat and GOTOP again -- the full table restored, not a reprint of
# the narrowed one.
vgate_assert 02 python-archive tools/gate/spec-support/go-top.pyar assert-02-python-01

# --- Run 03 (issue #2198): real CPU/MEM figures against a busy fixture ---------
#
# script2 execs GOSCALE.ELF once the seat is up; script3 execs GOTOP.ELF only
# after `goscale: released m=4` — by then the four spinning workers have held
# the cores for the whole ~6 s window, so the busy pid has real tick charges
# on whichever cores ran them (the per-core attribution is the point: a
# core-0-only charge would read 0 here). The run ends on `top: refreshed ok`
# from the post-'r' dump, which is program output — assert-proven, and the
# pre-0047 kernel cannot emit `top: usage` or cpu=/mem= row fields at all.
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


# --- Run 04 (issue #2198): PULSE renders the same real figures -----------------
#
# PULSE.ELF on the default seat: its usage seam negotiates the v2 row, so
# `pulse: usage` is the proof the bars have real numerators — it is absent
# on a pre-0047 kernel. The `2` chord repaints the Processes tab (CPU%/MEM
# columns) before the close. M194f (#3286) completes the owning-leg shape
# and repairs the chord race at once: the `2` rides AFTER `pulse: tick` —
# on a GOSCALE-busy guest the ready-anchored chord could outrun HID
# routing and never land. #4074 extends the same deterministic burst: `l`
# cycles processes -> network, `h` cycles back, `s` advances pid -> name,
# and shift-`S` reverses that column ascending -> descending. The close
# waits on `pulse: key S`, so the leg proves tick + keys + repaint before
# the named quit, and the run ends on `pulse OK`, the last line of the
# app's own exit path.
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


# --- Run 05 (M109c #2399): the agent-activity tab renders the audit lane ------
#
# A staged AGENT/AUDIT lane — three good receipts and one forged MAC —
# renders through the `g` chord: GOTOP marks each RCPT verified/forged
# under the shared agent-hmac row (served to GOTOP.ELF through the same
# app-bound SECRETS.TXT entry AGENTD uses). The leg fails before the tab
# exists: `top: tab=agent` and the `top: agent` markers are never printed.
# M217b (#4032) extends this leg: the same tab drains slot 97, so its
# marker must carry a nonzero lifecycle watermark plus overwrite/coalesce/
# suppression counter fields.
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
# #3391 F4: the replayed seq-2 body under the seq-8 name marks forged.
vgate_assert 05 serial-contains 'top: agent rcpt lane=agent agent=devin verb=fs.write result=ok mark=!'
vgate_assert 05 serial-contains 'top: agent rcpt lane=agent agent=mallory verb=gosh.run result=ok mark=!'
vgate_assert 05 serial-contains 'top: agent rcpt lane=agent agent=ghost verb=proc.list result=ok mark=v'
vgate_assert 05 serial-contains 'top: agent rcpt lane=agent agent=- verb=session result=ok mark=v'
# M205d (#3811): the second lane lists beside the first — the assist
# receipt verified under assist-hmac, its one-byte tamper marked
# bad-mac, and the summary carries both lanes' verdicts + key postures.
vgate_assert 05 serial-contains 'assist n=2 verified=1 bad=1 akey=yes'
vgate_assert 05 serial-contains 'top: agent rcpt lane=assist agent=C0001 caller=GOASSIST.ELF verb=proc.list result=ok mark=v'
vgate_assert 05 serial-contains 'top: agent rcpt lane=assist agent=C0001 caller=GOASSIST.ELF verb=fs.read result=ok mark=!'
vgate_assert 05 serial-contains 'top: win_close'
vgate_assert 05 serial-contains 'top: exiting 43'
vgate_assert 05 serial-contains 'rx-gotop-agent-ok'
vgate_assert 05 serial-absent '[EXC] parking:'


# --- Run 06 (M111d #2411): the gpu tab shows real slot-90 counters ------------
#
# GPUTRIANGLE.ELF's `gemm` journey does the real work first — a Metal GEMM
# submit through sys_gpucomp (slot 90) that the host's own counter line
# proves reached the device (compute-submits=1). GOTOP then opens on the
# same boot and `c` switches to the gpu tab; the `top: gpu` marker prints
# only after the handle-free STATS op returned the broker's block. The run
# ends on that marker — a boot in which the tab never sampled cannot reach
# it (assert-proven, run 03's convention).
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
# The runner advertised the second capset and a REAL compute pipeline; one
# submit reached Metal — the host's own ledger, not the guest's claim.
vgate_assert 06 output-contains 'VIC1 capset 0x56494331'
vgate_assert 06 output-contains 'compute=1'
vgate_assert 06 output-contains 'compute-submits=1'

# The marker's counters are real: a completed submit means submits/completed
# are nonzero and lastus carries the kernel's measured run time. busy and
# queued are instantaneous flags — honestly zero after the fence — and are
# pinned present, not nonzero.
vgate_assert 06 python-archive tools/gate/spec-support/go-top.pyar assert-06-python-01


# --- Run 07 (M113e #2421): the trust tab renders real posture -----------------
#
# script7a arms the echo peer and runs both fixture apps under their
# GRANTS.TXT rows: CONFINE.BIN (wildcard `file`) receipts audit:net_denied
# on its socket path AND still connects — audit records the would-be
# denial, it does not refuse — while GRANTD.BIN (hash-bound `file,net`)
# connects clean and receipts only audit:debug_denied. script7b then opens
# GOTOP through the monitor's ADMIN spawn (`exec -u0` — uid_system +
# kernel_caps, the CAP_PROC_ADMIN half of the slot-89 gate) so the grant
# table is actually served to the view; `t` switches to the trust tab.
#
# The markers are the view's own evidence: per app, the OWNERS.TXT uid,
# the declared-vs-granted word split (STORE.TXT ReleaseCaps vs the live
# grant row), the viewer-measured sha256 against the row's pin, and the
# publisher fingerprint derived off the FLINT stream replica — plus the
# kernel's RCPT.TXT receipts verbatim. The kernel's own serial receipts
# (`audit:*_denied name=...`) are the cross-proof that the rendered
# denied-word set is the real posture.
#
# Issue #2982 extends the leg: slot 89 op 2 drains the kernel's
# denial-receipt ring at EL0, so the trust tab now also renders the
# OBSERVED denials — `top: trust denial app=<n> verdict=<v> word=<w>`
# per (app, verdict, word) group, then the `top: trust denials n=<k>
# dropped=<d>` summary. The python assert pairs every rendered entry
# with the kernel's own `<v>:<w>_denied name=<n>` serial receipt — the
# same boot, the same denial.
#
# The ring is 32 entries deep and TABWM.BIN receipts audit:file_denied
# on a steady cadence (observed: ~800 while the fixture apps run), so
# receipts emitted early are evicted before GOTOP reads. script7a
# therefore execs GOTOP WITH the fixture apps and script7b — gated on
# `top: ready`, when the boot's flood has subsided — re-execs them
# (GRANTD first so its debug_denied lands ahead of CONFINE's
# net_denied). `ta` types `t` to render the trust tab and `a` to arm the
# 1 Hz auto-refresh, which re-drains the ring and reprints the marker
# block every tick. The run's expect is CONFINE's own rendered denial:
# it cannot match until a refresh has observed a FRESH receipt inside
# the ring window, and the --expect-tail holds the boot for GRANTD's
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

# The confined app's rendered posture vs the kernel's own receipts: GOTOP
# shows granted=file and a denied set carrying net — and the kernel
# DID receipt audit:net_denied for that same app on the same boot. The
# granted app: hash-bound pin matches GOTOP's own measurement of the
# staged bytes (verdict=match), declared==granted (file,net), and the
# publisher fingerprint is the staged replica's head-change author.
vgate_assert 07 python-archive tools/gate/spec-support/go-top.pyar assert-07-python-01


# --- Run 08 (M128d #2608): the profile-info line — guest-visible identity ----
#
# The minted fixture carries a KNOWN summary: profile `prof`, base
# `base.img`, its `.prev` sibling (rollback=yes), and two SNAPSHOTS/
# members (snaps=2). GOTOP opens on the profile's own share over
# --virtio-fs with the ctl listener armed; the `top: profile` marker
# prints only after the slot-93 session answered — a boot in which the
# verb never reached the host, or the kernel dropped `result`, cannot
# emit it (assert-proven, run 03's convention).
vgate_file script8.txt <<'EOF'
exec GOTOP.ELF
EOF

# --overlay-base repeats so the fixture's base.img (with its .prev
# sibling) is the effective base — the last flag wins, so the answer's
# base/rollback fields name the file the run actually booted.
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


# --- Run 09 (M160b #2990): the mounts tab carries real free space -----------
#
# `m` switches to the mounts tab; its per-row serial dump now ends in
# `free=<bytes|->`. The host row must carry a NUMERIC free — the slot-37
# STATFS answer, not the pre-M160b EINVAL painted as `-`.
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


# --- Run 10 (M192d #3249): the appver-1 envelope's SAVE half -----------------
#
# The go-fileman run 07 shape under the Go seat: GOTABWM seats the boot,
# `2 2` sorts the procs tab by NAME descending (non-default column AND
# direction), `r` dumps the live order, `m` makes mounts the active tab,
# then ctrl-shift-s. The seat posts the kind-20 ask; GOTOP stages
# `u8 fmtver | u8 page | u8 col | u8 dir` = 4 bytes at the rendezvous and
# posts the request; the seat stores the blob on the tab's SESSION.TABS
# record and republishes. The trailer is asserted byte-level: AS magic,
# appver=1, and the exact field bytes the chords produced.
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
# A fresh tab honestly has no stored state — no restore marker may print.
vgate_assert 10 serial-absent 'top: state restored'
vgate_assert 10 serial-absent 'top: state refused'
# The two sort chords and the refresh landed; the mounts tab is live.
vgate_assert 10 serial-contains 'top: refreshed ok'
vgate_assert 10 serial-contains 'top: tab=mounts'
vgate_assert 10 serial-contains 'top: mounts n='
# The SEAT's half: the snapshot chord asked the bound tab; GOTOP staged
# 4 bytes at appver 1 (fmtver + page=mounts + col=name + dir=desc) and the
# seat stored + republished the session carrying them.
vgate_assert 10 serial-contains 'gotabwm: state ask id='
vgate_assert 10 serial-contains 'gotabwm: state save id='
vgate_assert 10 serial-contains 'len=4 ver=1'
vgate_assert 10 serial-contains 'top: state save tab=mounts sort=name dir=desc len=4'
vgate_assert 10 serial-contains 'gotabwm: snapshot saved '
vgate_assert 10 serial-absent 'gotabwm: state drop'
# Byte-level on the share: the .tabs v2 AS trailer framing and the blob's
# own fields — byte identity is the card's claim, not a checksum.
vgate_assert 10 python-archive tools/gate/spec-support/go-top.pyar assert-10-python-01
# The `r` dump after the sort chords IS the saved ordering: every dumped
# name is >= the next under the app's case-insensitive comparator (name
# descending — the non-default sort the blob recorded).
vgate_assert 10 python-archive tools/gate/spec-support/go-top.pyar assert-10-python-02
vgate_assert 10 serial-contains 'rx-gotop-state-save-ok'
vgate_assert 10 serial-absent '[EXC] parking:'
vgate_assert 10 serial-absent 'exited status=139'


# --- Run 11 (M192d #3249): the RESTORE half ---------------------------------
#
# A FRESH boot on the share run 10 left: the seat loads SESSION.TABS,
# re-execs GOTOP.ELF (no argv — the recorded row carries only the bin),
# and the app's restore_state request gets the blob back byte-intact. The
# proof is the app's own verdicts: `state restored tab=mounts sort=name
# dir=desc` names the round trip, and the startup row dump — printed under
# the restored sort before any user key — lands in the same
# name-descending order run 10 saved.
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
# The seat's re-exec path, not the monitor `exec` builtin — the load's
# proof is the app's own open marker (`exec: loaded` is a monitor line).
vgate_assert 11 serial-contains 'top: open id='
vgate_assert 11 serial-contains 'top: tab-aware (full-viewport)'
# The seat staged the stored blob for the re-exec'd tab and the app's own
# decode applied it — the full protocol leg: the mounts tab is active and
# the sort is the saved name-descending.
vgate_assert 11 serial-contains 'gotabwm: state restore id='
vgate_assert 11 serial-contains 'len=4 ver=1'
vgate_assert 11 serial-contains 'top: tab=mounts'
vgate_assert 11 serial-contains 'top: state restored tab=mounts sort=name dir=desc'
vgate_assert 11 serial-contains 'top: mounts n='
vgate_assert 11 serial-contains 'top: procs n='
vgate_assert 11 serial-contains 'top: ready'
vgate_assert 11 serial-absent 'top: state refused'
vgate_assert 11 serial-absent 'gotabwm: state drop'
# Same ordering: the startup dump between the restore marker and `top:
# ready` is the post-restore listing — non-increasing names, and NOT the
# pid-ascending default a cold start would print.
vgate_assert 11 python-archive tools/gate/spec-support/go-top.pyar assert-11-python-01
vgate_assert 11 serial-contains 'rx-gotop-state-restore-ok'
vgate_assert 11 serial-absent '[EXC] parking:'
vgate_assert 11 serial-absent 'exited status=139'
