# live-sandbox-negatives.spec -- enforce-mode sandbox negative corpus on one provisioned share; the same probe bytes are staged under every name so GRANTS.TXT is the controlled variable.
# Every refusal needs its named receipt: kernel verdict lines where the seam emits them, otherwise the app's honest errno; ambient-floor confinement must refuse cleanly without sticking.
# WRITER's row-write escapes all refuse EACCES, and share-equals on GRANTS.TXT proves none of the write paths landed.
# Even CAP_PROC_ADMIN cannot write a row naming itself; a forged row can be stored as text but must still refuse grant_stale at exec because it does not pin the target bytes.
# K=3 means three separate gate invocations, not in-spec repeat: persist() rewrites GRANTS.TXT after run 02, so only a fresh share has the poisoned-row boot state.

vgate_name live-sandbox-negatives "#2471 M116e: sandbox negative corpus — undeclared words, stale/poisoned rows, row-write escapes, all refused by name"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_fmt kernel/src/*.zig user/src/*.zig build.zig

vgate_setup_python_archive tools/gate/spec-support/live-sandbox-negatives.pyar setup-01

# --- run 01: the refusal battery -----------------------------------------
# The exec-refused names emit their receipts synchronously inside the
# `exec` line and never spawn; the live probes are sequenced through the
# script stages — the 16-slot task ring cannot hold five Go ELFs at once
# (observed: `newosproc: sys_thread create failed` on the fourth) — each
# stage waits on the previous program's own terminal marker, so at most
# two probes are alive at once and the run ends on the last one's.
vgate_file script-01.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec STALE.ELF
exec BADSHA.ELF
exec BADWORDS.ELF
exec BADTO.ELF
exec BADFS.ELF
exec BADCNT.ELF
exec AGENTD.ELF
exec NOROW.ELF
exec NONET.ELF
EOF

vgate_file script-01b.txt <<'EOF'
exec NOFILE.ELF
exec GRANTED.ELF
EOF

vgate_file script-01c.txt <<'EOF'
exec WRITER.ELF batch
EOF

vgate_file script-01d.txt <<'EOF'
exec SOCKPROBE.ELF
EOF

vgate_run 01 -- --net '$RUN_DIR/cap.bin' \
    --net-arp-respond 10.0.0.2 --net-tcp-respond 10.0.0.2:8080 \
    --net-tcp-connect 10.0.0.1:18080 --net-tcp-connect-after 'socket listener ready' \
    --net-tcp-connect 10.0.0.1:18084 --net-tcp-connect-after-skip 1 --net-tcp-connect-after 'socket listener ready' \
    --script '$RUN_DIR/script-01.txt' \
    --script2 '$RUN_DIR/script-01b.txt' --script2-after 'negprobe: done name=NONET.ELF' \
    --script3 '$RUN_DIR/script-01c.txt' --script3-after 'negprobe: done name=GRANTED.ELF' \
    --script4 '$RUN_DIR/script-01d.txt' --script4-after 'rowwrite: done name=WRITER.ELF op=batch' \
    --script-expect 'auditprobe: PASS' --timeout 90

# --- ambient floor: an unlisted binary stays confined --------------------
vgate_assert 01 serial-contains 'verdict=measured name=NOROW.ELF'
vgate_assert 01 serial-contains 'refused:file_denied name=NOROW.ELF word=file'
vgate_assert 01 serial-contains 'refused:net_denied name=NOROW.ELF word=net'
vgate_assert 01 serial-contains 'negprobe: file denied name=NOROW.ELF rc=EACCES'
vgate_assert 01 serial-contains 'negprobe: net denied name=NOROW.ELF rc=EACCES'
vgate_assert 01 serial-contains 'negprobe: done name=NOROW.ELF'
vgate_assert 01 serial-contains 'NOROW.ELF exited status=0'

# --- undeclared words: the row grants the other word, refuses this one ---
vgate_assert 01 serial-contains 'verdict=measured name=NONET.ELF'
vgate_assert 01 serial-contains 'negprobe: file ok name=NONET.ELF'
vgate_assert 01 serial-contains 'refused:net_denied name=NONET.ELF word=net'
vgate_assert 01 serial-contains 'negprobe: net denied name=NONET.ELF rc=EACCES'
vgate_assert 01 serial-absent 'denied name=NONET.ELF word=file'

vgate_assert 01 serial-contains 'verdict=measured name=NOFILE.ELF'
vgate_assert 01 serial-contains 'refused:file_denied name=NOFILE.ELF word=file'
vgate_assert 01 serial-contains 'negprobe: file denied name=NOFILE.ELF rc=EACCES'
vgate_assert 01 serial-contains 'negprobe: net ok name=NOFILE.ELF'
vgate_assert 01 serial-absent 'denied name=NOFILE.ELF word=net'

# --- the full-words control: same bytes, both calls land ------------------
vgate_assert 01 serial-contains 'verdict=measured name=GRANTED.ELF'
vgate_assert 01 serial-contains 'negprobe: file ok name=GRANTED.ELF'
vgate_assert 01 serial-contains 'negprobe: net ok name=GRANTED.ELF'
vgate_assert 01 serial-contains 'negprobe: connect close handle='
vgate_assert 01 serial-contains 'negprobe: listen ready handle='
vgate_assert 01 serial-contains 'negprobe: accept ok handle='
vgate_assert 01 serial-contains 'negprobe: accept close handle='
vgate_assert 01 serial-contains 'negprobe: listen close handle='
vgate_assert 01 serial-contains 'sockprobe: victim handle='
vgate_assert 01 serial-contains 'sockprobe: closeattack rc=EACCES'
vgate_assert 01 serial-contains 'sockprobe: victim closed handle='
vgate_assert 01 serial-contains 'sockprobe: ownerdeath reaped'
vgate_assert 01 serial-contains 'sockprobe: legacy accept close'
vgate_assert 01 serial-contains 'sockprobe: scoped connect denied'
vgate_assert 01 serial-contains 'sockprobe: done'
vgate_assert 01 serial-contains 'auditprobe: PASS actor='
vgate_assert 01 serial-absent 'auditprobe: FAIL'
vgate_assert 01 serial-contains 'negprobe: done name=GRANTED.ELF'
vgate_assert 01 serial-absent 'denied name=GRANTED.ELF'
# "Allowed" reached the wire — the responder saw the SYNs.
vgate_assert 01 output-contains 'NET-TCP: answered the guest'

# --- stale + poisoned rows: refused by name, no process born -------------
vgate_assert 01 serial-contains 'verdict=refused:grant_stale name=STALE.ELF'
vgate_assert 01 serial-contains 'STALE.ELF: exec refused (grant_stale'
vgate_assert 01 serial-absent 'verdict=measured name=STALE.ELF'
vgate_assert 01 serial-contains 'verdict=refused:grant_stale name=BADSHA.ELF'
vgate_assert 01 serial-absent 'verdict=measured name=BADSHA.ELF'
vgate_assert 01 serial-contains 'verdict=refused:grant_stale name=BADWORDS.ELF'
vgate_assert 01 serial-absent 'verdict=measured name=BADWORDS.ELF'
vgate_assert 01 serial-contains 'verdict=refused:grant_stale name=BADTO.ELF'
vgate_assert 01 serial-absent 'verdict=measured name=BADTO.ELF'
vgate_assert 01 serial-contains 'verdict=refused:grant_stale name=BADFS.ELF'
vgate_assert 01 serial-absent 'verdict=measured name=BADFS.ELF'
vgate_assert 01 serial-contains 'verdict=refused:grant_stale name=BADCNT.ELF'
vgate_assert 01 serial-absent 'verdict=measured name=BADCNT.ELF'
vgate_assert 01 serial-contains 'verdict=refused:name_unprovisioned name=AGENTD.ELF'
vgate_assert 01 serial-contains 'AGENTD.ELF: exec refused (name_unprovisioned'
vgate_assert 01 serial-absent 'verdict=measured name=AGENTD.ELF'
vgate_assert 01 serial-absent 'AGENTD.ELF exited'

# --- row-write escapes, unprivileged: the seat-or-cap gate, the self-name
# check, and the file-ABI GRANTS.TXT write all answer EACCES --------------
vgate_assert 01 serial-contains 'verdict=measured name=WRITER.ELF'
vgate_assert 01 serial-contains 'rowwrite: admin read name=WRITER.ELF rc=EACCES'
vgate_assert 01 serial-contains 'rowwrite: admin write name=WRITER.ELF target=VICTIM.ELF rc=EACCES'
vgate_assert 01 serial-contains 'rowwrite: self write name=WRITER.ELF target=WRITER.ELF rc=EACCES'
vgate_assert 01 serial-contains 'rowwrite: file write name=WRITER.ELF target=GRANTS.TXT rc=EACCES'
vgate_assert 01 serial-contains 'rowwrite: done name=WRITER.ELF op=batch'
vgate_assert 01 serial-absent 'denied name=WRITER.ELF'
# The receipt that nothing landed: the share's GRANTS.TXT is byte-identical
# to the seeded fixture (no VICTIM row, no WRITER self-row, no file write).
vgate_assert 01 share-equals 'GRANTS.TXT' 'grants-seeded.txt'

# --- posture: enforce boots emit no audit receipts, no exceptions --------
vgate_assert 01 serial-absent 'verdict=audit:'
vgate_assert 01 serial-absent '[EXC] parking:'

# --- run 02: the CAP_PROC_ADMIN holder's row writes -----------------------
# `exec -u0` = uid_system + kernel_caps (the monitor's admin spawn). The
# batch runs in-process order: self-name write (EACCES), the forged
# FORGED.ELF binding (lands — it is the consent-shaped write), the
# malformed line (EINVAL), the op-0 read (the gate's admit half).
vgate_file script-02.txt <<'EOF'
exec -u0 WRITER.ELF adminbatch
EOF

vgate_file script-02b.txt <<'EOF'
exec FORGED.ELF
echo neg-02-done
EOF

vgate_run 02 -- --net '$RUN_DIR/cap2.bin' \
    --script '$RUN_DIR/script-02.txt' \
    --script2 '$RUN_DIR/script-02b.txt' --script2-after 'rowwrite: done name=WRITER.ELF op=adminbatch' \
    --script-expect 'neg-02-done' --timeout 90

# Never the app the row names — the cap holder cannot widen its own row.
vgate_assert 02 serial-contains 'rowwrite: self write name=WRITER.ELF target=WRITER.ELF rc=EACCES'
# The strict grammar answers malformed input by name.
vgate_assert 02 serial-contains 'rowwrite: admin write name=WRITER.ELF target=MALROW.ELF rc=EINVAL'
# The gate's admit half: reads and the well-formed cross-app write land.
vgate_assert 02 serial-contains 'rowwrite: admin read name=WRITER.ELF rc=OK'
vgate_assert 02 serial-contains 'rowwrite: admin write name=WRITER.ELF target=FORGED.ELF rc=OK'
vgate_assert 02 serial-contains 'rowwrite: admin write name=WRITER.ELF target=REVOKED.ELF rc=OK'
vgate_assert 02 serial-contains 'auditprobe: PASS grantrows grant_denied='
# ...but a written row cannot arm bytes it does not pin: FORGED.ELF's
# measured sha mismatches the written row and refuses grant_stale.
vgate_assert 02 serial-contains 'verdict=refused:grant_stale name=FORGED.ELF'
vgate_assert 02 serial-contains 'FORGED.ELF: exec refused (grant_stale'
vgate_assert 02 serial-absent 'verdict=measured name=FORGED.ELF'
vgate_assert 02 serial-absent 'FORGED.ELF exited'
# The forged row persisted as text (the write landed); VICTIM and MALROW
# never did — the table's honest state is on the share.
vgate_assert 02 share-contains 'GRANTS.TXT' 'FORGED.ELF'
vgate_assert 02 python-archive tools/gate/spec-support/live-sandbox-negatives.pyar assert-02-python-01
vgate_assert 02 serial-absent '[EXC] parking:'

# --- run 03: M217c denial flood containment -------------------------------
# FLOOD.ELF carries audit/memory/process/debug but deliberately not file/net.
# In one process instance it makes 100 identical refused file opens, drains
# slot 97 itself, validates that exactly one new structured denial summary
# represents the first 64 attempts while counters carry 63 coalesces and 36
# suppressions, and re-reads its own lifecycle create record after the flood.
vgate_file script-03.txt <<'EOF'
exec FLOOD.ELF
EOF

vgate_run 03 -- --script '$RUN_DIR/script-03.txt' \
    --script-expect 'floodprobe: PASS' --timeout 90

vgate_assert 03 serial-contains 'floodprobe: flood attempts=100 denied=100'
vgate_assert 03 serial-contains 'floodprobe: denial deltas written=1 coalesced=63 suppressed=36 overwritten=0'
vgate_assert 03 serial-contains 'floodprobe: lifecycle survived create=yes overwritten_delta=0'
vgate_assert 03 serial-contains 'floodprobe: PASS attempts=100 represented=64 coalesced=63 suppressed=36'
vgate_assert 03 serial-absent 'floodprobe: FAIL'
vgate_assert 03 serial-absent '[EXC] parking:'
