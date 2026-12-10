# go-godiff.spec -- fleet gate for GODIFF.ELF: real unified diffs over share
# files, identical/refusal/usage surfaces, `-u`, and the no-newline marker.
# Legs chain on the kernel's `procs GODIFF.ELF exited status=N` line because
# monitor exec is asynchronous; waiting for the previous process death is the
# sequencing mechanism. Three phases fit per run, hence the two-boot split.
# exec-order is assert-proven by those exit lines and the program output; the
# in-guest provenance capstone belongs to live-godiff-loop.spec.

vgate_name go-godiff "M107e #2322: GODIFF.ELF fleet spec - unified context diff over share files"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

# ---- fixtures -------------------------------------------------------------------
# A/B: an ordinary mid-file change. C/D: two changes a -u1 merge refuses
# to merge (3 keep lines > 2*1), so -u3 merges and -u1 splits. E/ENOeol:
# the unterminated-last-line case.
vgate_setup_python_archive tools/gate/spec-support/go-godiff.pyar setup-01

vgate_file script-leg1.txt <<'EOF'
exec GODIFF.ELF /host/A.TXT /host/B.TXT
EOF
vgate_file script-leg2.txt <<'EOF'
exec GODIFF.ELF /host/A.TXT /host/A.TXT
EOF
vgate_file script-leg3.txt <<'EOF'
exec GODIFF.ELF /host/A.TXT /host/MISSING.TXT
EOF
vgate_file script-leg4.txt <<'EOF'
exec GODIFF.ELF
EOF
vgate_file script-leg5.txt <<'EOF'
exec GODIFF.ELF -u1 /host/C.TXT /host/D.TXT
EOF
vgate_file script-leg6.txt <<'EOF'
exec GODIFF.ELF /host/E.TXT /host/ENOEOL.TXT
EOF

# ---- 01: change + identical + io refusal ---------------------------------------
vgate_run 01 -- \
    --script '$RUN_DIR/script-leg1.txt' \
    --script2 '$RUN_DIR/script-leg2.txt' --script2-after 'procs GODIFF.ELF exited status=1' \
    --script3 '$RUN_DIR/script-leg3.txt' --script3-after 'procs GODIFF.ELF exited status=0' \
    --script-expect 'godiff: read /host/MISSING.TXT refused' --script-expect-tail 6 \
    --timeout 240

vgate_assert 01 serial-contains 'exec: loaded GODIFF.ELF'
# leg1: the real unified diff, headers carrying the argv spellings.
vgate_assert 01 serial-contains '--- /host/A.TXT'
vgate_assert 01 serial-contains '+++ /host/B.TXT'
vgate_assert 01 serial-contains '@@ -1,5 +1,5 @@'
vgate_assert 01 serial-contains '-gamma'
vgate_assert 01 serial-contains '+GAMMA'
vgate_assert 01 serial-contains 'godiff: files differ hunks=1'
vgate_assert 01 serial-contains 'procs GODIFF.ELF exited status=1'
# leg2: identical inputs exit 0 with the named marker.
vgate_assert 01 serial-contains 'godiff: /host/A.TXT and /host/A.TXT are identical'
vgate_assert 01 serial-contains 'procs GODIFF.ELF exited status=0'
# leg3: a missing file is a named refusal, exit 3.
vgate_assert 01 serial-contains 'godiff: read /host/MISSING.TXT refused rc='
vgate_assert 01 serial-contains 'procs GODIFF.ELF exited status=3'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'

# ---- 02: usage + -u split + "\ No newline" -------------------------------------
vgate_run 02 -- \
    --script '$RUN_DIR/script-leg4.txt' \
    --script2 '$RUN_DIR/script-leg5.txt' --script2-after 'procs GODIFF.ELF exited status=2' \
    --script3 '$RUN_DIR/script-leg6.txt' --script3-after 'godiff: files differ hunks=2' \
    --script-expect 'No newline at end of file' --script-expect-tail 6 \
    --timeout 240

vgate_assert 02 serial-contains 'godiff: usage: GODIFF.ELF [-u<n>] <a> <b>'
vgate_assert 02 serial-contains 'procs GODIFF.ELF exited status=2'
# leg5: -u1 keeps the two changes in separate hunks (the >2*1 gap rule).
vgate_assert 02 serial-contains '@@ -1,2 +1,2 @@'
vgate_assert 02 serial-contains '@@ -4,2 +4,2 @@'
vgate_assert 02 serial-contains 'godiff: files differ hunks=2'
# leg6: "tail\n" vs "tail" -- the ending difference is reported, and the
# marker lands under the unterminated side.
vgate_assert 02 serial-contains '-tail'
vgate_assert 02 serial-contains '+tail'
vgate_assert 02 serial-contains '\ No newline at end of file'
vgate_assert 02 serial-contains 'procs GODIFF.ELF exited status=1'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'
