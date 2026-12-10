# live-vlfs-write.spec -- M100d (issue #2309, ADR 0050 D4/D6) class-B
#
# gate: the journaled write path on real VZ hardware. Run A formats nothing —
# the setup hook rebuilds the 16 MiB golden volume from
# kernel/src/vlfs/testdata/empty-16m.regions — boots with it as --data-disk,
# and drives the monitor verbs through real virtio-blk commits: whole-file
# write, chunked pattern write, mkdir, cross-directory rename, fsync
# (VIRTIO_BLK_T_FLUSH), and an oversized truncate that must refuse
# `txn_too_large` by name. Run B boots the SAME image — the remount leg —
# and cats both files back with their stream checksums; the byte-exactness
# assert is a recomputed expectation, not a pattern match. B then fills the
# device: `vf write` past capacity must stop with the named `no_space`
# refusal, and the earlier files still read back byte-exact after it.
# Leg C (M134c #2761): a corrupted image is refused by name at mount —
# `vlfs: mount refused check=inode_checksum` — and the boot continues
# share-only (/disk verbs answer not_mounted, the monitor keeps running).
# What this proves: commit ordering + fsync barrier + persistence across a
# remount at completed-request granularity, plus three named refusals. What
# it does NOT prove: crash-ordered replay (M100e's kill gate owns that).

vgate_name live-vlfs-write "M100d (#2309) class-B: journaled write->flush->readback->remount on VZ"
# M188b (#3187): the armed share exists for leg D's `exec GOSH.ELF`
# principals — exec loads the program off the host file channel, which a
# share-less boot does not have. Legs A–C's device shape is unchanged
# (the empty armed share mounts /host but nothing on it runs).
vgate_share arm
# The custom-virtio share channel needs the SPIKE runner build — the same
# declaration every share-arming spec makes (go-fileman, go-agentd).
vgate_runner_flags -Xswiftc -DSPIKE

vgate_setup_python_archive tools/gate/spec-support/live-vlfs-write.pyar setup-01

vgate_file script-A.txt <<'EOF'
write /disk/GATE.TXT virelai vlfs write gate
vf write /disk/PAT.BIN 20000
vf mkdir /disk/SUB
vf mv /disk/GATE.TXT /disk/SUB/MOVED.TXT
vf truncate /disk/PAT.BIN 300000
vf fsync /disk
vf cat /disk/PAT.BIN
vf cat /disk/SUB/MOVED.TXT
vf ls /disk
echo vlfs-write-a-done
EOF

vgate_file script-B.txt <<'EOF'
vf ls /disk
vf cat /disk/PAT.BIN
vf cat /disk/SUB/MOVED.TXT
vf write /disk/FILL.BIN 20000000
vf cat /disk/PAT.BIN
vf cat /disk/SUB/MOVED.TXT
vf cat /disk/FILL.BIN
vf ls /disk
echo vlfs-write-b-done
EOF

vgate_run A -- --data-disk '$RUN_DIR/vlfs.img' --script '$RUN_DIR/script-A.txt' --script-expect 'vlfs-write-a-done' --timeout 90
# warm-cold: B (f) reads files leg A wrote into the shared vlfs.img — a prior leg's side effects (ADR 0059 D7(f)); the image is outside the bundle so warm isolation never carries it
vgate_run B -- --data-disk '$RUN_DIR/vlfs.img' --script '$RUN_DIR/script-B.txt' --script-expect 'vlfs-write-b-done' --timeout 180

vgate_assert A output-contains 'data-disk: ENABLED'
vgate_assert A serial-contains 'vlfs: mounted /disk'
vgate_assert A serial-contains 'write: ok (journaled 23 bytes to disk:GATE.TXT)'
vgate_assert A serial-contains 'vf: write disk:PAT.BIN n=20000 wrote=20000 chunks=1'
vgate_assert A serial-contains 'vf: mkdir disk:SUB ok'
vgate_assert A serial-contains 'vf: mv disk:GATE.TXT -> SUB/MOVED.TXT ok'
vgate_assert A serial-contains 'vf truncate: disk:PAT.BIN: txn_too_large'
vgate_assert A serial-contains 'vf: fsync /disk ok (FLUSH completed)'
vgate_assert A serial-contains 'vf: cat ok bytes=20000'
vgate_assert A serial-contains 'vf: cat ok bytes=23'
vgate_assert A serial-absent '[EXC] parking:'
vgate_assert A python-archive tools/gate/spec-support/live-vlfs-write.pyar assert-A-python-01

vgate_assert B output-contains 'data-disk: ENABLED'
vgate_assert B serial-contains 'vlfs: mounted /disk'
vgate_assert B serial-contains 'vf write: disk:FILL.BIN: no_space after '
vgate_assert B serial-contains 'vf: cat ok bytes=20000'
vgate_assert B serial-contains 'vf: cat ok bytes=23'
vgate_assert B serial-absent '[EXC] parking:'
vgate_assert B python-archive tools/gate/spec-support/live-vlfs-write.pyar assert-B-python-01

# --- leg C: mount-time check refuses a corrupt image by name (M134c) ------
vgate_file script-C.txt <<'EOF'
vf ls /disk
vf cat /disk/GATE.TXT
echo vlfs-corrupt-refusal-done
EOF

vgate_run C -- --data-disk '$RUN_DIR/corrupt.img' --script '$RUN_DIR/script-C.txt' --script-expect 'vlfs-corrupt-refusal-done' --timeout 90

vgate_assert C output-contains 'data-disk: ENABLED'
vgate_assert C serial-contains 'vlfs: mount refused check=inode_checksum'
vgate_assert C serial-absent 'vlfs: mounted /disk'
vgate_assert C serial-contains 'vf ls: disk:/: not_mounted'
vgate_assert C serial-contains 'vf cat: disk:GATE.TXT: not_mounted'
vgate_assert C serial-absent '[EXC] parking:'

# M188b (#3187): the cross-uid ownership leg — an agent-created file is
# owner-claimed at create (uid 2000), uid_user's read refuses e_perm
# (EACCES through the app, never silent), the owner proceeds, and an
# unowned (uid-0-minted) file stays world-accessible.
# exec-order: assert-proven -- each exec's turn is stage-gated on the
# previous program's own marker; the run ends on the owner-read marker
# only the program prints.
vgate_file script-D.txt <<'EOS'
write /disk/WORLD.TXT world-bytes
exec -u2000 GOSH.ELF -c "echo agent-bytes > /disk/AGENT.TXT && echo owner-write-done"
EOS
vgate_file script-D2.txt <<'EOS'
exec -u1000 GOSH.ELF -c "cat /disk/AGENT.TXT; echo x > /disk/AGENT.TXT; cat /disk/WORLD.TXT; echo user-attempts-done"
EOS
vgate_file script-D3.txt <<'EOS'
exec -u2000 GOSH.ELF -c "cat /disk/AGENT.TXT; echo owner-read-done"
exec -u0 GOFILES.ELF vol
EOS
vgate_run D -- --data-disk '$RUN_DIR/vlfs.img' --script '$RUN_DIR/script-D.txt' --script2 '$RUN_DIR/script-D2.txt' --script2-after 'owner-write-done' --script3 '$RUN_DIR/script-D3.txt' --script3-after 'user-attempts-done' --script-expect 'gofiles: vol create=' --timeout 90
vgate_assert D output-contains 'data-disk: ENABLED'
vgate_assert D serial-contains 'vlfs: mounted /disk'
vgate_assert D serial-contains 'owner-write-done'
vgate_assert D serial-contains 'gosh: cannot open /disk/AGENT.TXT: EACCES'
vgate_assert D serial-contains 'world-bytes'
vgate_assert D serial-contains 'agent-bytes'
vgate_assert D serial-contains 'user-attempts-done'
vgate_assert D serial-contains 'owner-read-done'
vgate_assert D serial-contains 'gofiles: vol disk mounted vlfs rw'
vgate_assert D serial-contains 'gofiles: vol create=mkfs.vlfs--seal unlock=boot-passphrase-prompt'
vgate_assert D serial-absent '[EXC] parking:'
