# go-gostore.spec -- M110c (#2405) class-B: GOSTORE, the GUI store. Browse,
# search, detail, install, update, remove and rollback as a tab on the
# DEFAULT Go seat, driving the same signed legs STORE.ELF runs (verify ->
# fetch -> sha -> publish -> .prev) through package virelai/store linked
# in-process. STORE stays the scriptable path and the only implementation
# of the legs — GOSTORE never execs STORE.ELF: seat + GOSTORE + STORE +
# FLINT would be four concurrent Go runtimes (16 > 13 user slots); linking
# keeps seat + GOSTORE + FLINT at the proven three-runtime envelope
# (M65d/#1442). The GUI is driven by --input-string keys; the mid-publish
# kill is the --kill-at=prev marker hook. The visual check is a class-C
# owner leg, not this gate.
#
# Runs (one share, state persists):
#   01  browse/search/detail + install, legs visible + GOHELLO exec
#   02  replica advance + update -> v2 exec
#   03  rollback -> v1 exec
#   04  update killed mid-publish (--kill-at=prev): .prev.new survives
#   05  rollback after the kill -> v1 exec (the .prev target survived)
#   06  elf_mismatch        07  release_mismatch    08  key_unknown+key_revoked
#   09  prev_mismatch       10  state_mismatch x2   11  remove
#   12  install v2 then pin to the prior signed head (v1) -> v1 exec
#   13  ReleaseDepends resolved install: NEEDY pulls BOUNCE first
#   14  ReleaseDepends dep_missing refusal
#
# HOST PREREQ:
#   bash tools/go/build-gotabwm.sh -> GOTABWM.ELF
#   bash tools/go/build-gostore.sh -> GOSTORE.ELF
#   bash tools/go/build-store.sh   -> STORE.ELF
#   bash tools/go/build-flint.sh   -> FLINT.ELF
#   bash tools/go/build-gosh.sh    -> GOSH.ELF
#   bash tools/go/build-go.sh      -> GOHELLO.ELF
#   ../flint-server checkout (or FLINT_SERVER_DIR=...): the hook zig-builds
#   flintd and serves it on 127.0.0.1:4857 (go-gostore's own lane, like
#   go-flint's 4749 — sibling gates must not share a port, see the LANES
#   table in tools/lib/port_guard.py).
#
# exec-order: assert-proven -- every phase anchors on a guest marker, and
# each run ends on a script-owned echo or the killed process's reap line.

vgate_name go-gostore "M110c #2405: GOSTORE GUI — browse/search/detail/install/update/remove/rollback through STORE's signed legs on the default seat"
vgate_share none
vgate_runner_flags -Xswiftc -DSPIKE

# --- scripts -----------------------------------------------------------------
# Phase a always configures the hermetic net before anything dials, then
# execs GOSTORE (or the one GOSH -c step some legs need).
vgate_file script-01a.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
EOF

vgate_file script-01x.txt <<'EOF'
exec GOSTORE.ELF --remote=10.0.0.2:4857 --channel=/host/DROP
EOF

vgate_file script-01b.txt <<'EOF'
exec GOHELLO.ELF
EOF

vgate_file script-02a.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
EOF

vgate_file script-02b.txt <<'EOF'
exec GOSTORE.ELF --remote=10.0.0.2:4858 --channel=/host/DROPV2
EOF

vgate_file script-02c.txt <<'EOF'
exec GOHELLO.ELF
EOF

vgate_file script-03a.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
EOF

vgate_file script-03x.txt <<'EOF'
exec GOSTORE.ELF --remote=10.0.0.2:4857 --channel=/host/DROPV2
EOF

vgate_file script-03b.txt <<'EOF'
exec GOHELLO.ELF
EOF

vgate_file script-04a.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
EOF

vgate_file script-04x.txt <<'EOF'
exec GOSTORE.ELF --remote=10.0.0.2:4858 --channel=/host/DROPV2 --kill-at=prev
EOF

vgate_file script-04b.txt <<'EOF'
kill GOSTORE.ELF
EOF

vgate_file script-05a.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
EOF

vgate_file script-05x.txt <<'EOF'
exec GOSTORE.ELF --remote=10.0.0.2:4857 --channel=/host/DROPV2
EOF

vgate_file script-05b.txt <<'EOF'
exec GOHELLO.ELF
EOF

vgate_file script-06a.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
EOF

vgate_file script-06x.txt <<'EOF'
exec GOSTORE.ELF --remote=10.0.0.2:4858 --channel=/host/DROPV2BAD
EOF

vgate_file script-06b.txt <<'EOF'
echo rx-gostore-06-ok
EOF

vgate_file script-07a.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
EOF

vgate_file script-07x.txt <<'EOF'
exec GOSTORE.ELF --remote=10.0.0.2:4857 --channel=/host/DROPBADDESC
EOF

vgate_file script-07b.txt <<'EOF'
echo rx-gostore-07-ok
EOF

vgate_file script-08a.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
EOF

vgate_file script-08x.txt <<'EOF'
exec GOSTORE.ELF --remote=10.0.0.2:4857 --channel=/host/DROP
EOF

vgate_file script-08b.txt <<'EOF'
echo rx-gostore-08-ok
EOF

vgate_file script-08c.txt <<'EOF'
echo rx-gostore-08-done
EOF

vgate_file script-09a.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
EOF

vgate_file script-09b.txt <<'EOF'
exec GOSTORE.ELF --remote=10.0.0.2:4857 --channel=/host/DROPV2 --tear=/host/GOHELLO.ELF.prev
EOF

vgate_file script-09c.txt <<'EOF'
echo rx-gostore-09-ok
EOF

vgate_file script-10a.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
EOF

vgate_file script-10b.txt <<'EOF'
exec GOSTORE.ELF --remote=10.0.0.2:4858 --channel=/host/DROPV2 --tear=/host/GOHELLO.ELF
EOF

vgate_file script-10c.txt <<'EOF'
echo rx-gostore-10-ok
EOF

vgate_file script-11a.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
EOF

vgate_file script-11x.txt <<'EOF'
exec GOSTORE.ELF --remote=10.0.0.2:4857 --channel=/host/DROPV2
EOF

vgate_file script-11b.txt <<'EOF'
echo rx-gostore-11-ok
EOF

vgate_file script-12a.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
EOF

vgate_file script-12x.txt <<'EOF'
exec GOSTORE.ELF --remote=10.0.0.2:4858 --channel=/host/DROPV2
EOF

vgate_file script-12b.txt <<'EOF'
exec GOHELLO.ELF
EOF

vgate_file script-13a.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
EOF

vgate_file script-13x.txt <<'EOF'
exec GOSTORE.ELF --remote=10.0.0.2:4857 --channel=/host/DROP
EOF

vgate_file script-13b.txt <<'EOF'
exec NEEDY.ELF
EOF

vgate_file script-14a.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
EOF

vgate_file script-14x.txt <<'EOF'
exec GOSTORE.ELF --remote=10.0.0.2:4857 --channel=/host/DROP
EOF

vgate_file script-14b.txt <<'EOF'
echo rx-gostore-14-ok
EOF

# --- setup -------------------------------------------------------------------
vgate_setup_python_archive tools/gate/spec-support/go-gostore.pyar setup-01

# ---- 01: browse -> search -> detail -> install, each leg visible -----------
vgate_run 01 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-01' \
    --cvc-file '$RUN_DIR/store-share' \
    --virtio-fs '$RUN_DIR/store-share' \
    --net '$RUN_DIR/cap01.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4857:relay --net-tcp-respond-relay 127.0.0.1:4857 \
    --script '$RUN_DIR/script-01a.txt' \
    --script-after 'gotabwm: holding seat' \
    --script2 '$RUN_DIR/script-01x.txt' \
    --script2-after 'gotabwm: present' \
    --input-string $'/gohello\ni' \
    --input-string-after 'gostore: ready' \
    --script3 '$RUN_DIR/script-01b.txt' \
    --script3-after 'store: install ok' \
    --script-expect 'virelai-go OK' --timeout 900

vgate_assert 01 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 01 serial-contains 'gotabwm: registered'
vgate_assert 01 serial-absent 'gotabwm: first-boot workspace'
vgate_assert 01 serial-contains 'exec: loaded GOSTORE.ELF'
vgate_assert 01 serial-contains 'gostore: open id='
vgate_assert 01 serial-contains 'gostore: declare accepted'
vgate_assert 01 serial-contains 'gostore: ready'
vgate_assert 01 serial-contains 'gostore: list rows='
vgate_assert 01 serial-contains 'gostore: stream rel release'
vgate_assert 01 serial-contains 'gostore: stream main no-release'
vgate_assert 01 serial-contains 'gostore: stream badkey sync-failed'
vgate_assert 01 serial-contains 'gostore: stream revkey sync-failed'
# The two keyring negatives refuse inside the FLINT children the GUI's own
# catalog sync spawned — the live negatives on the happy-path boot.
vgate_assert 01 serial-count 'flint: refuse key_unknown' 1
vgate_assert 01 serial-count 'flint: refuse key_revoked' 1
# install + every leg of the signed pipeline visible in the GUI's narration.
vgate_assert 01 serial-contains 'gostore: install rel'
vgate_assert 01 serial-contains 'gostore: leg sync'
vgate_assert 01 serial-contains 'gostore: leg verify'
vgate_assert 01 serial-contains 'gostore: leg fetch'
vgate_assert 01 serial-contains 'gostore: leg sha'
vgate_assert 01 serial-contains 'gostore: leg publish'
vgate_assert 01 serial-contains 'store: install ok GOHELLO.ELF version=1.0.0'
vgate_assert 01 serial-contains 'gostore: install rc=0'
# #3348: the install-done verdict stands the staged celebrate pose — the
# decode receipt prints on the first frame the line paints with it.
vgate_assert 01 serial-contains 'gostore: install mascot qoi 64x64'
vgate_assert 01 serial-contains 'virelai-go OK'
vgate_assert 01 serial-absent 'store: refuse'
vgate_assert 01 serial-absent 'sig_invalid'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/go-gostore.pyar assert-01-python-01

vgate_assert 01 python-archive tools/gate/spec-support/go-gostore.pyar assert-01-python-02

# ---- 02: replica advance + update through the GUI -> v2 runs --------------
vgate_run 02 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-02' \
    --cvc-file '$RUN_DIR/store-share' \
    --virtio-fs '$RUN_DIR/store-share' \
    --net '$RUN_DIR/cap02.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4858:relay --net-tcp-respond-relay 127.0.0.1:4858 \
    --script '$RUN_DIR/script-02a.txt' \
    --script-after 'gotabwm: holding seat' \
    --script2 '$RUN_DIR/script-02b.txt' \
    --script2-after 'gotabwm: present' \
    --input-string $'/gohello\nu' \
    --input-string-after 'gostore: ready' \
    --script3 '$RUN_DIR/script-02c.txt' \
    --script3-after 'store: update ok' \
    --script-expect 'virelai-go V2' --timeout 900

vgate_assert 02 serial-contains 'gostore: update GOHELLO'
vgate_assert 02 serial-contains 'gostore: leg sync'
vgate_assert 02 serial-contains 'gostore: leg verify'
vgate_assert 02 serial-contains 'gostore: leg fetch'
vgate_assert 02 serial-contains 'gostore: leg sha'
vgate_assert 02 serial-contains 'gostore: leg publish'
vgate_assert 02 serial-contains 'gostore: leg prev'
vgate_assert 02 serial-contains 'store: update ok GOHELLO.ELF version=2.0.0'
vgate_assert 02 serial-contains 'gostore: update rc=0'
vgate_assert 02 serial-contains 'virelai-go V2'
vgate_assert 02 serial-absent 'store: refuse'
vgate_assert 02 serial-absent 'sig_invalid'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 python-archive tools/gate/spec-support/go-gostore.pyar assert-02-python-01

vgate_assert 02 python-archive tools/gate/spec-support/go-gostore.pyar assert-02-python-02

# ---- 03: rollback through the GUI -> v1 runs -------------------------------
vgate_run 03 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-03' \
    --cvc-file '$RUN_DIR/store-share' \
    --virtio-fs '$RUN_DIR/store-share' \
    --net '$RUN_DIR/cap03.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4857:relay --net-tcp-respond-relay 127.0.0.1:4857 \
    --script '$RUN_DIR/script-03a.txt' \
    --script-after 'gotabwm: holding seat' \
    --script2 '$RUN_DIR/script-03x.txt' \
    --script2-after 'gotabwm: present' \
    --input-string $'/gohello\nr' \
    --input-string-after 'gostore: ready' \
    --script3 '$RUN_DIR/script-03b.txt' \
    --script3-after 'store: rollback ok' \
    --script-expect 'virelai-go OK' --timeout 900

vgate_assert 03 serial-contains 'gostore: rollback GOHELLO'
vgate_assert 03 serial-contains 'gostore: leg prev'
vgate_assert 03 serial-contains 'gostore: leg publish'
vgate_assert 03 serial-contains 'store: rollback ok GOHELLO.ELF'
vgate_assert 03 serial-contains 'gostore: rollback rc=0'
vgate_assert 03 serial-contains 'virelai-go OK'
vgate_assert 03 serial-absent 'virelai-go V2'
vgate_assert 03 serial-absent 'store: refuse'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 python-archive tools/gate/spec-support/go-gostore.pyar assert-03-python-01

vgate_assert 03 python-archive tools/gate/spec-support/go-gostore.pyar assert-03-python-02

# ---- 04: update killed mid-publish — the .prev target must survive ---------
vgate_run 04 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-04' \
    --cvc-file '$RUN_DIR/store-share' \
    --virtio-fs '$RUN_DIR/store-share' \
    --net '$RUN_DIR/cap04.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4858:relay --net-tcp-respond-relay 127.0.0.1:4858 \
    --script '$RUN_DIR/script-04a.txt' \
    --script-after 'gotabwm: holding seat' \
    --script2 '$RUN_DIR/script-04x.txt' \
    --script2-after 'gotabwm: present' \
    --input-string $'/gohello\nu' \
    --input-string-after 'gostore: ready' \
    --script3 '$RUN_DIR/script-04b.txt' \
    --script3-after 'gostore: pause prev' \
    --script-expect 'kill: GOSTORE.ELF armed' \
    --script-expect-tail 3 --timeout 900

vgate_assert 04 serial-contains 'gostore: update GOHELLO'
vgate_assert 04 serial-contains 'gostore: leg publish'
vgate_assert 04 serial-contains 'gostore: pause prev'
vgate_assert 04 serial-contains 'kill: GOSTORE.ELF armed'
vgate_assert 04 serial-contains 'exited status=137'
vgate_assert 04 serial-absent 'store: update ok'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 python-archive tools/gate/spec-support/go-gostore.pyar assert-04-python-01

vgate_assert 04 python-archive tools/gate/spec-support/go-gostore.pyar assert-04-python-02

# ---- 05: rollback after the kill — the .prev target re-materializes --------
vgate_run 05 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-05' \
    --cvc-file '$RUN_DIR/store-share' \
    --virtio-fs '$RUN_DIR/store-share' \
    --net '$RUN_DIR/cap05.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4857:relay --net-tcp-respond-relay 127.0.0.1:4857 \
    --script '$RUN_DIR/script-05a.txt' \
    --script-after 'gotabwm: holding seat' \
    --script2 '$RUN_DIR/script-05x.txt' \
    --script2-after 'gotabwm: present' \
    --input-string $'/gohello\nr' \
    --input-string-after 'gostore: ready' \
    --script3 '$RUN_DIR/script-05b.txt' \
    --script3-after 'store: rollback ok' \
    --script-expect 'virelai-go OK' --timeout 900

vgate_assert 05 serial-contains 'gostore: rollback GOHELLO'
vgate_assert 05 serial-contains 'gostore: leg prev'
vgate_assert 05 serial-contains 'store: rollback ok GOHELLO.ELF'
vgate_assert 05 serial-contains 'virelai-go OK'
vgate_assert 05 serial-absent 'store: refuse'
vgate_assert 05 serial-absent 'store: refuse prev_missing'
vgate_assert 05 serial-absent 'store: refuse prev_mismatch'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 python-archive tools/gate/spec-support/go-gostore.pyar assert-05-python-01

vgate_assert 05 python-archive tools/gate/spec-support/go-gostore.pyar assert-05-python-02

# ---- 06: elf_mismatch through the GUI update --------------------------------
vgate_run 06 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-06' \
    --cvc-file '$RUN_DIR/store-share' \
    --virtio-fs '$RUN_DIR/store-share' \
    --net '$RUN_DIR/cap06.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4858:relay --net-tcp-respond-relay 127.0.0.1:4858 \
    --script '$RUN_DIR/script-06a.txt' \
    --script-after 'gotabwm: holding seat' \
    --script2 '$RUN_DIR/script-06x.txt' \
    --script2-after 'gotabwm: present' \
    --input-string $'/gohello\nu' \
    --input-string-after 'gostore: ready' \
    --script-expect 'gostore: update rc=1' \
    --script-expect-tail 3 --timeout 900

vgate_assert 06 serial-contains 'gostore: leg sha'
vgate_assert 06 serial-contains 'store: refuse elf_mismatch GOHELLO.ELF'
vgate_assert 06 serial-contains 'gostore: refuse elf_mismatch GOHELLO.ELF'
vgate_assert 06 serial-contains 'gostore: update rc=1'
vgate_assert 06 serial-absent 'store: update ok'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 python-archive tools/gate/spec-support/go-gostore.pyar assert-06-python-01

vgate_assert 06 python-archive tools/gate/spec-support/go-gostore.pyar assert-06-python-02

# ---- 07: release_mismatch — the tampered manifest refuses at browse --------
vgate_run 07 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-07' \
    --cvc-file '$RUN_DIR/store-share' \
    --virtio-fs '$RUN_DIR/store-share' \
    --net '$RUN_DIR/cap07.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4857:relay --net-tcp-respond-relay 127.0.0.1:4857 \
    --script '$RUN_DIR/script-07a.txt' \
    --script-after 'gotabwm: holding seat' \
    --script2 '$RUN_DIR/script-07x.txt' \
    --script2-after 'gotabwm: present' \
    --input-string $'/rel\n\n' \
    --input-string-after 'gostore: ready' \
    --script-expect 'gostore: detail rel open' --timeout 900

vgate_assert 07 serial-contains 'gostore: stream rel catalog-invalid release_mismatch'
vgate_assert 07 serial-contains 'gostore: detail rel open'
vgate_assert 07 serial-absent 'gostore: stream rel release'
vgate_assert 07 serial-absent 'store: install ok'
vgate_assert 07 serial-absent '[EXC] parking:'

vgate_assert 07 python-archive tools/gate/spec-support/go-gostore.pyar assert-07-python-01

# ---- 08: key_unknown + key_revoked — GUI install attempts refuse by name ---
vgate_run 08 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-08' \
    --cvc-file '$RUN_DIR/store-share' \
    --virtio-fs '$RUN_DIR/store-share' \
    --net '$RUN_DIR/cap08.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4857:relay --net-tcp-respond-relay 127.0.0.1:4857 \
    --script '$RUN_DIR/script-08a.txt' \
    --script-after 'gotabwm: holding seat' \
    --script2 '$RUN_DIR/script-08x.txt' \
    --script2-after 'gotabwm: present' \
    --input-string $'/badkey\nijjjiq' \
    --input-string-after 'gostore: ready' \
    --script-expect 'gostore OK' \
    --script-expect-tail 2 --timeout 900

vgate_assert 08 serial-count 'flint: refuse key_unknown' 1
vgate_assert 08 serial-count 'flint: refuse key_revoked' 1
vgate_assert 08 serial-count 'store: refuse sync_failed' 2
vgate_assert 08 serial-count 'gostore: install rc=1' 2
vgate_assert 08 serial-absent 'store: install ok'
vgate_assert 08 serial-absent '[EXC] parking:'

vgate_assert 08 python-archive tools/gate/spec-support/go-gostore.pyar assert-08-python-01

# ---- 09: prev_mismatch — torn .prev refuses the GUI rollback ---------------
vgate_run 09 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-09' \
    --cvc-file '$RUN_DIR/store-share' \
    --virtio-fs '$RUN_DIR/store-share' \
    --net '$RUN_DIR/cap09.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4857:relay --net-tcp-respond-relay 127.0.0.1:4857 \
    --script '$RUN_DIR/script-09a.txt' \
    --script-after 'gotabwm: holding seat' \
    --script2 '$RUN_DIR/script-09b.txt' \
    --script2-after 'gotabwm: present' \
    --input-string $'/gohello\nr' \
    --input-string-after 'gostore: ready' \
    --script-expect 'gostore: rollback rc=1' --timeout 900

vgate_assert 09 serial-contains 'gostore: leg prev'
vgate_assert 09 serial-contains 'store: refuse prev_mismatch GOHELLO.ELF'
vgate_assert 09 serial-contains 'gostore: refuse prev_mismatch GOHELLO.ELF'
vgate_assert 09 serial-contains 'gostore: rollback rc=1'
vgate_assert 09 serial-absent 'store: rollback ok'
vgate_assert 09 serial-absent '[EXC] parking:'

vgate_assert 09 python-archive tools/gate/spec-support/go-gostore.pyar assert-09-python-01

# ---- 10: state_mismatch — torn live ELF refuses update AND rollback --------
vgate_run 10 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-10' \
    --cvc-file '$RUN_DIR/store-share' \
    --virtio-fs '$RUN_DIR/store-share' \
    --net '$RUN_DIR/cap10.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4858:relay --net-tcp-respond-relay 127.0.0.1:4858 \
    --script '$RUN_DIR/script-10a.txt' \
    --script-after 'gotabwm: holding seat' \
    --script2 '$RUN_DIR/script-10b.txt' \
    --script2-after 'gotabwm: present' \
    --input-string $'/gohello\nur' \
    --input-string-after 'gostore: ready' \
    --script-expect 'gostore: rollback rc=1' --timeout 900

vgate_assert 10 serial-count 'store: refuse state_mismatch GOHELLO.ELF' 2
vgate_assert 10 serial-contains 'gostore: update rc=1'
vgate_assert 10 serial-contains 'gostore: rollback rc=1'
vgate_assert 10 serial-absent 'store: update ok'
vgate_assert 10 serial-absent 'store: rollback ok'
vgate_assert 10 serial-absent '[EXC] parking:'

vgate_assert 10 python-archive tools/gate/spec-support/go-gostore.pyar assert-10-python-01

# ---- 11: remove through the GUI --------------------------------------------
vgate_run 11 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-11' \
    --cvc-file '$RUN_DIR/store-share' \
    --virtio-fs '$RUN_DIR/store-share' \
    --net '$RUN_DIR/cap11.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4857:relay --net-tcp-respond-relay 127.0.0.1:4857 \
    --script '$RUN_DIR/script-11a.txt' \
    --script-after 'gotabwm: holding seat' \
    --script2 '$RUN_DIR/script-11x.txt' \
    --script2-after 'gotabwm: present' \
    --input-string $'/gohello\nd' \
    --input-string-after 'gostore: ready' \
    --script-expect 'gostore: remove rc=0' --timeout 900

vgate_assert 11 serial-contains 'gostore: remove GOHELLO'
vgate_assert 11 serial-contains 'gostore: leg publish'
vgate_assert 11 serial-contains 'store: remove ok GOHELLO.ELF'
vgate_assert 11 serial-contains 'gostore: remove rc=0'
vgate_assert 11 serial-absent 'store: refuse'
vgate_assert 11 serial-absent '[EXC] parking:'
vgate_assert 11 python-archive tools/gate/spec-support/go-gostore.pyar assert-11-python-01

vgate_assert 11 python-archive tools/gate/spec-support/go-gostore.pyar assert-11-python-02

# ---- 12: install the v2 head, then pin to the prior signed head (v1) -------
vgate_run 12 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-12' \
    --cvc-file '$RUN_DIR/store-share' \
    --virtio-fs '$RUN_DIR/store-share' \
    --net '$RUN_DIR/cap12.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4858:relay --net-tcp-respond-relay 127.0.0.1:4858 \
    --script '$RUN_DIR/script-12a.txt' \
    --script-after 'gotabwm: holding seat' \
    --script2 '$RUN_DIR/script-12x.txt' \
    --script2-after 'gotabwm: present' \
    --input-string $'/gohello\nip' \
    --input-string-after 'gostore: ready' \
    --script3 '$RUN_DIR/script-12b.txt' \
    --script3-after 'store: pin ok' \
    --script-expect 'virelai-go OK' --timeout 900

vgate_assert 12 serial-contains 'store: install ok GOHELLO.ELF version=2.0.0'
vgate_assert 12 serial-contains 'gostore: pin GOHELLO'
vgate_assert 12 serial-contains 'gostore: leg deps'
vgate_assert 12 serial-contains 'gostore: leg fetch'
vgate_assert 12 serial-contains 'gostore: leg sha'
vgate_assert 12 serial-contains 'gostore: leg publish'
vgate_assert 12 serial-contains 'gostore: leg prev'
vgate_assert 12 serial-contains 'store: pin ok GOHELLO.ELF head='
vgate_assert 12 serial-contains 'gostore: pin rc=0'
vgate_assert 12 serial-contains 'virelai-go OK'
vgate_assert 12 serial-absent 'store: refuse'
vgate_assert 12 serial-absent '[EXC] parking:'
vgate_assert 12 python-archive tools/gate/spec-support/go-gostore.pyar assert-12-python-01

vgate_assert 12 python-archive tools/gate/spec-support/go-gostore.pyar assert-12-python-02

# ---- 13: ReleaseDepends resolved — NEEDY pulls BOUNCE first ----------------
vgate_run 13 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-13' \
    --cvc-file '$RUN_DIR/store-share' \
    --virtio-fs '$RUN_DIR/store-share' \
    --net '$RUN_DIR/cap13.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4857:relay --net-tcp-respond-relay 127.0.0.1:4857 \
    --script '$RUN_DIR/script-13a.txt' \
    --script-after 'gotabwm: holding seat' \
    --script2 '$RUN_DIR/script-13x.txt' \
    --script2-after 'gotabwm: present' \
    --input-string $'/needy\ni' \
    --input-string-after 'gostore: ready' \
    --script3 '$RUN_DIR/script-13b.txt' \
    --script3-after 'store: install ok NEEDY.ELF' \
    --script-expect 'virelai-go DP' --timeout 900

vgate_assert 13 serial-contains 'gostore: install rel3'
vgate_assert 13 serial-contains 'gostore: leg deps'
vgate_assert 13 serial-contains 'store: dep BOUNCE -> rel2'
vgate_assert 13 serial-contains 'store: install ok BOUNCE.ELF'
vgate_assert 13 serial-contains 'store: install ok NEEDY.ELF'
vgate_assert 13 serial-contains 'gostore: install rc=0'
vgate_assert 13 serial-contains 'virelai-go DP'
vgate_assert 13 serial-absent '[EXC] parking:'
vgate_assert 13 python-archive tools/gate/spec-support/go-gostore.pyar assert-13-python-01

vgate_assert 13 python-archive tools/gate/spec-support/go-gostore.pyar assert-13-python-02

# ---- 14: dep_missing — ORPHAN names a release no stream carries ------------
vgate_run 14 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-14' \
    --cvc-file '$RUN_DIR/store-share' \
    --virtio-fs '$RUN_DIR/store-share' \
    --net '$RUN_DIR/cap14.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4857:relay --net-tcp-respond-relay 127.0.0.1:4857 \
    --script '$RUN_DIR/script-14a.txt' \
    --script-after 'gotabwm: holding seat' \
    --script2 '$RUN_DIR/script-14x.txt' \
    --script2-after 'gotabwm: present' \
    --input-string $'/orphan\ni' \
    --input-string-after 'gostore: ready' \
    --script-expect 'gostore: install rc=1' \
    --script-expect-tail 3 --timeout 900

vgate_assert 14 serial-contains 'gostore: install rel4'
vgate_assert 14 serial-contains 'gostore: leg deps'
vgate_assert 14 serial-contains 'store: refuse dep_missing NOSUCHAPP'
vgate_assert 14 serial-contains 'gostore: refuse dep_missing NOSUCHAPP'
vgate_assert 14 serial-contains 'gostore: install rc=1'
vgate_assert 14 serial-absent 'store: install ok ORPHAN'
vgate_assert 14 serial-absent '[EXC] parking:'
vgate_assert 14 python-archive tools/gate/spec-support/go-gostore.pyar assert-14-python-01
