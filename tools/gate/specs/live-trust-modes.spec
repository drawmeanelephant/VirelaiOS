# live-trust-modes.spec -- M50 TS2 class-B gate (issue #1136, ADR 0024 D3/D4/D8),
# retargeted to GOSH by M68b (#1450).
#
# The ownership/mode boundary live, on one share with a host-seeded
# `OWNERS.TXT`: (1) a uid_system-owned 0600 file is EACCES for uid_user
# through the file ABI (`cat < FILE`); (2) an UNLISTED file follows the
# documented default policy (0644, owner uid_user) and reads — the empty
# table is today's behavior; (3) the owner `chmod`s it and the guest-written
# `OWNERS.TXT` is inspected ON THE HOST; (4) a secret-class `SECRETS.TXT` is
# denied at BOTH seams (the monitor's `vf cat` and the EL0 file ABI) and its
# value never appears in the transcript. Boot default unchanged: no new
# syscall is on the boot path; a clean share has no OWNERS.TXT.

vgate_name live-trust-modes "#1136 TS2: ownership/mode EACCES, owner chmod persists to OWNERS.TXT, secret class denied"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
vf cat SECRETS.TXT
sh SECRETS.TXT
exec GOSH.ELF serial
EOF

vgate_setup_python_archive tools/gate/spec-support/live-trust-modes.pyar setup-01

vgate_setup_python_archive tools/gate/spec-support/live-trust-modes.pyar setup-02

vgate_run 01 -- --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/edit.bin' \
    --script2-after 'gosh: attached' \
    --script-expect 'ts2-done' \
    --script-expect-tail 16 \
    --timeout 90

vgate_assert 01 serial-contains 'vf cat: SECRETS.TXT: permission denied'
vgate_assert 01 serial-contains 'sh: SECRETS.TXT: permission denied'
# The count is 2 on purpose -- `cat TARGET.TXT` and `cat < TARGET.TXT` are different code paths
# in the shell (bCat's own open vs the redirect's), and each must report the same kernel errno.
vgate_assert 01 serial-count 'gosh: cannot open TARGET.TXT: EACCES' 2
vgate_assert 01 serial-contains 'gosh: cannot open GONE.TXT: ENOENT'
vgate_assert 01 serial-contains 'ts2-plain-content'
vgate_assert 01 serial-contains 'chmod: ok'
# Secret class: file-ABI read denied even though it is uid_system-owned 0600.
vgate_assert 01 serial-contains 'gosh: cannot open SECRETS.TXT: EACCES'
vgate_assert 01 serial-contains 'ts2-done'
# The secret value never reaches the serial transcript.
vgate_assert 01 serial-absent 'ts2-secret-value'
vgate_assert 01 serial-absent '\[EXC\]'
vgate_assert 01 serial-absent '[EXC] parking:'

# The guest-written OWNERS.TXT, inspected on the host: the chmod persisted a canonical entry
# (group triplet zero), the pre-existing system-owned entry survived, and the secret class was
# not stripped.
vgate_assert 01 python-archive tools/gate/spec-support/live-trust-modes.pyar assert-01-python-01

# From inside: a uid_user file reads (other-triplet), the 0600 VAULT.BIN refuses EACCES, a
# mutation and a create outside AGENT/ refuse, a write inside the agent-owned root lands, and a
# kill on the uid_user GOTOP refuses EACCES.

vgate_file script-agent.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec -u2000 AGENTD.ELF --allow-exec
procs
EOF

vgate_file script-gotop.txt <<'EOF'
exec GOTOP.ELF
EOF

vgate_file script-post.txt <<'EOF'
procs
echo modes-agent-done
EOF

# Run 02 rides its OWN share (--cvc-file overrides the armed share for that boot, the go-agentd
# posture-leg pattern): run 01's OWNERS.TXT and SECRETS.TXT rows are the TS2 fixture and must
# not be disturbed.
vgate_setup_python_archive tools/gate/spec-support/live-trust-modes.pyar setup-03

vgate_run 02 -- --cvc-file '$RUN_DIR/agent-share' \
    --display --input \
    --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:4747 \
    --net-tcp-connect-stream 'tools/agentctl/agentctl.py' \
    --net-tcp-connect-stream-arg harness \
    --net-tcp-connect-stream-arg '--journey=boundary' \
    --net-tcp-connect-stream-arg '--key-file=$RUN_DIR/devin.key' \
    --net-tcp-connect-after 'agentd: listen 4747' \
    --script '$RUN_DIR/script-agent.txt' \
    --script2 '$RUN_DIR/script-gotop.txt' --script2-after 'agentd: listen 4747' \
    --input-string 'k' --input-string-after 'agentd: session end reason=client_close' \
    --script3 '$RUN_DIR/script-post.txt' --script3-after 'tasks user-exec exited status=137' \
    --script-expect 'modes-agent-done' --script-expect-tail 8 --timeout 240

vgate_assert 02 serial-contains 'agentd: start exec=on'
vgate_assert 02 serial-contains 'agentd: listen 4747'
vgate_assert 02 serial-contains 'agentd: auth ok agent=devin'
vgate_assert 02 serial-contains 'procs: id=1 name=AGENTD.ELF uid=2000 caps=0'
vgate_assert 02 serial-contains 'RCPT stage=exec'
vgate_assert 02 serial-contains 'verb=gosh.run ok'
vgate_assert 02 serial-contains 'agentd: session end reason=client_close'
vgate_assert 02 output-contains 'AGENTCTL: PASS boundary'
vgate_assert 02 serial-contains 'top: kill pid=1'
vgate_assert 02 serial-absent 'top: kill pid=1 err='
vgate_assert 02 serial-contains 'tasks user-exec exited status=137'
vgate_assert 02 serial-contains 'name=AGENTD.ELF uid=2000 caps=0 state=exited'
vgate_assert 02 serial-contains 'name=GOTOP.ELF uid=1000 caps=0 state=running'
vgate_assert 02 serial-absent '\[EXC\]'
vgate_assert 02 serial-absent '[EXC] parking:'

# Host side: the agent's write landed inside its root, the outside-sandbox write never
# materialized, the user file is untouched, and every dispatch left a MAC'd receipt in the
# agent-owned audit lane.
vgate_assert 02 python-archive tools/gate/spec-support/live-trust-modes.pyar assert-02-python-01

vgate_file caps_probe.go <<'EOF'
package main

import (
    "virelai/vi"
    "virelai/vsys"
)

func main() {
    if _, rc := vi.ReadFileAll("PROBE.TXT", 64); rc < 0 {
        vsys.Println("capsprobe: file refused " + vi.ErrnoName(rc))
    } else {
        vsys.Println("capsprobe: file read")
    }
    // Slot 9 (net word): a listen-table bind needs no wire state — when
    // granted it just succeeds, when caps-stripped it returns EACCES.
    if rc := vi.UDPListen(4871); rc < 0 {
        vsys.Println("capsprobe: listen refused " + vi.ErrnoName(rc))
    } else {
        vsys.Println("capsprobe: listen ok")
    }
    vsys.Println("capsprobe: done")
    vsys.Exit(0)
}
EOF

vgate_setup_python_archive tools/gate/spec-support/live-trust-modes.pyar setup-04

vgate_file script-03a.txt <<'PYEOF'
exec CAPSP.ELF
PYEOF

vgate_file script-03b.txt <<'PYEOF'
exec NOCAPS.ELF
PYEOF

vgate_file script-03c.txt <<'PYEOF'
echo caps-run-done
PYEOF

vgate_run 03 -- --cvc-file '$RUN_DIR/caps-share' \
    --script '$RUN_DIR/script-03a.txt' \
    --script2 '$RUN_DIR/script-03b.txt' --script2-after 'capsprobe: done' \
    --script3 '$RUN_DIR/script-03c.txt' --script3-after 'NOCAPS.ELF exited status=0' \
    --script-expect 'caps-run-done' --timeout 120

vgate_assert 03 serial-contains 'verdict=measured name=CAPSP.ELF'
vgate_assert 03 serial-count 'capsprobe: file read' 2
vgate_assert 03 serial-contains 'capsprobe: listen refused EACCES'
vgate_assert 03 serial-contains 'verdict=refused:caps_denied name=CAPSP.ELF word=net'
vgate_assert 03 serial-contains 'CAPSP.ELF exited status=0'
vgate_assert 03 serial-contains 'capsprobe: listen ok'
vgate_assert 03 serial-contains 'NOCAPS.ELF exited status=0'
vgate_assert 03 serial-absent 'denied name=NOCAPS.ELF'
vgate_assert 03 serial-contains 'caps-run-done'
vgate_assert 03 serial-absent '\[EXC\]'
