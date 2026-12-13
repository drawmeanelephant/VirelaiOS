# live-gobuild.spec -- GOBUILD.ELF in-guest build driver: graph walking,
# importcfg generation, compile/link children, captured diagnostics, product
# execution, cache behavior, and graph-phase refusals.
# The fixture compiles main plus five local packages (seven children from one
# parent) past the historical sequential-exec wall, with real staged selfhost
# artifacts and nested share paths.
# dep_unsupported and closure_too_large must refuse before any compile line.
# Assert-time cache/share mutation is choreography only: it follows a completed
# build marker and is validated by the next boot's output.
# The six-package product runs in a separate boot. The default Terminal
# builds and runs two revisions of a smaller program in one session.
# exec-order: assert-proven -- runs end on driver/product markers printed
# after the relevant child chain. Setup checks GOBUILD, GOCMD*, and selfhost archives.

vgate_name live-gobuild "Six-package build, cache recovery, reverse-slice rebuild and consecutive builds in the default Terminal"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 2 BOOTS

vgate_file script.txt <<'EOF'
exec GOBUILD.ELF /host/WSP -o /host/WSPPROG.ELF
EOF

vgate_file script-cache-hit.txt <<'EOF'
exec GOBUILD.ELF /host/WSP -o /host/WSPPROG2.ELF
EOF

vgate_file script-cache-corrupt.txt <<'EOF'
exec GOBUILD.ELF /host/WSP -o /host/WSPPROGC.ELF
EOF

vgate_file script-cache-edit.txt <<'EOF'
exec GOBUILD.ELF /host/WSP -o /host/WSPPROG3.ELF
EOF

vgate_file script-cache-clean.txt <<'EOF'
exec GOBUILD.ELF cache clean /host/WSP
EOF

vgate_file script2.txt <<'EOF'
exec WSPPROG.ELF
EOF

vgate_file script3.txt <<'EOF'
exec GOBUILD.ELF /host/BAD
EOF

vgate_file script4.txt <<'EOF'
exec GOBUILD.ELF /host/DENIED
EOF

vgate_file script5.txt <<'EOF'
exec GOBUILD.ELF /host/OVERCAP
EOF

vgate_setup_python_archive tools/gate/spec-support/live-gobuild.pyar setup-01

# Run 01: the build
vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-expect 'gobuild: build OK' --timeout 900

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'exec: loaded GOBUILD.ELF'
vgate_assert 01 serial-contains 'gobuild: compile helper GOCMDCOMPILE.ELF status=0'
vgate_assert 01 serial-contains 'gobuild: compile join GOCMDCOMPILE.ELF status=0'
vgate_assert 01 serial-contains 'gobuild: compile main GOCMDCOMPILE.ELF status=0'
vgate_assert 01 serial-contains 'gobuild: link GOCMDLINK.ELF status=0'
vgate_assert 01 serial-contains 'gobuild: build OK -> /host/WSPPROG.ELF'
vgate_assert 01 serial-absent 'gobuild: FAIL'
vgate_assert 01 serial-absent 'gobuild: diag'
vgate_assert 01 serial-absent 'cannot allocate memory'

vgate_assert 01 python-archive tools/gate/spec-support/live-gobuild.pyar assert-01-python-01

vgate_run 01hit -- --script '$RUN_DIR/script-cache-hit.txt' --script-expect 'gobuild: build OK' --timeout 300

vgate_assert 01hit serial-contains 'exec: loaded GOBUILD.ELF'
vgate_assert 01hit serial-contains 'gobuild: cache hits=7 misses=0 rebuilds=0'
vgate_assert 01hit serial-contains 'gobuild: build OK -> /host/WSPPROG2.ELF'
vgate_assert 01hit serial-absent 'gobuild: compile '
vgate_assert 01hit serial-absent 'gobuild: link '
vgate_assert 01hit serial-absent 'gobuild: FAIL'
vgate_assert 01hit serial-absent 'cannot allocate memory'
vgate_assert 01hit python-archive tools/gate/spec-support/live-gobuild.pyar assert-01hit-python-01

# Run 01corrupt: the host-side one-byte object corruption must be named as a cache corrupt event,
# removed, and rebuilt.
vgate_run 01corrupt -- --script '$RUN_DIR/script-cache-corrupt.txt' --script-expect 'gobuild: build OK' --timeout 300

vgate_assert 01corrupt serial-contains 'exec: loaded GOBUILD.ELF'
vgate_assert 01corrupt serial-contains 'gobuild: cache corrupt helper'
vgate_assert 01corrupt serial-contains 'hash_mismatch'
vgate_assert 01corrupt serial-contains 'gobuild: compile helper GOCMDCOMPILE.ELF status=0'
vgate_assert 01corrupt serial-contains 'gobuild: cache hits=6 misses=1 rebuilds=1 corrupt=1'
vgate_assert 01corrupt serial-contains 'gobuild: build OK -> /host/WSPPROGC.ELF'
vgate_assert 01corrupt serial-absent 'gobuild: compile twice '
vgate_assert 01corrupt serial-absent 'gobuild: compile shout '
vgate_assert 01corrupt serial-absent 'gobuild: compile join '
vgate_assert 01corrupt serial-absent 'gobuild: compile punct '
vgate_assert 01corrupt serial-absent 'gobuild: compile main '
vgate_assert 01corrupt serial-absent 'gobuild: link '
vgate_assert 01corrupt serial-absent 'gobuild: FAIL'
vgate_assert 01corrupt serial-absent 'cannot allocate memory'
vgate_assert 01corrupt share-contains 'WSP/.BUILD/CACHE.TXT' 'hits=6 misses=1 rebuilds=1 corrupt=1'
vgate_assert 01corrupt python-archive tools/gate/spec-support/live-gobuild.pyar assert-01corrupt-python-01

# Run 01edit: the leaf edit must rebuild exactly twice -> shout -> helper -> main plus the link.
vgate_run 01edit -- --script '$RUN_DIR/script-cache-edit.txt' --script-expect 'gobuild: build OK' --timeout 600

vgate_assert 01edit serial-contains 'exec: loaded GOBUILD.ELF'
vgate_assert 01edit serial-contains 'gobuild: compile twice GOCMDCOMPILE.ELF status=0'
vgate_assert 01edit serial-contains 'gobuild: compile shout GOCMDCOMPILE.ELF status=0'
vgate_assert 01edit serial-contains 'gobuild: compile helper GOCMDCOMPILE.ELF status=0'
vgate_assert 01edit serial-contains 'gobuild: compile main GOCMDCOMPILE.ELF status=0'
vgate_assert 01edit serial-contains 'gobuild: link GOCMDLINK.ELF status=0'
vgate_assert 01edit serial-contains 'gobuild: cache hits=2 misses=5 rebuilds=5'
vgate_assert 01edit serial-contains 'gobuild: build OK -> /host/WSPPROG3.ELF'
vgate_assert 01edit serial-absent 'gobuild: compile join '
vgate_assert 01edit serial-absent 'gobuild: compile punct '
vgate_assert 01edit serial-absent 'gobuild: FAIL'
vgate_assert 01edit serial-absent 'cannot allocate memory'
vgate_assert 01edit share-contains 'WSP/.BUILD/CACHE.TXT' 'hits=2 misses=5 rebuilds=5'
vgate_assert 01edit python-archive tools/gate/spec-support/live-gobuild.pyar assert-01edit-python-01

vgate_run 01clean -- --script '$RUN_DIR/script-cache-clean.txt' --script-expect 'gobuild: cache clean' --timeout 120

vgate_assert 01clean serial-contains 'exec: loaded GOBUILD.ELF'
vgate_assert 01clean serial-contains 'gobuild: cache clean /host/WSP/.BUILD/C'
vgate_assert 01clean serial-absent 'gobuild: cache clean failed'
vgate_assert 01clean serial-absent 'cannot allocate memory'
vgate_assert 01clean python-archive tools/gate/spec-support/live-gobuild.pyar assert-01clean-python-01

vgate_run 02 -- --script '$RUN_DIR/script2.txt' --script-expect 'wsp-build: OKOK! [42] 2' --timeout 300

vgate_assert 02 serial-contains 'exec: loaded'
vgate_assert 02 serial-contains 'wsp-build: OKOK! [42] 2'
vgate_assert 02 serial-absent 'cannot allocate memory'

vgate_run 03 -- --script '$RUN_DIR/script3.txt' --script-expect 'gobuild: FAIL' --timeout 300

vgate_assert 03 serial-contains 'exec: loaded GOBUILD.ELF'
vgate_assert 03 serial-contains 'gobuild: compile helper GOCMDCOMPILE.ELF status='
vgate_assert 03 serial-contains 'gobuild: diag'
vgate_assert 03 serial-contains 'bad.go:'
vgate_assert 03 serial-contains 'gobuild: FAIL'
vgate_assert 03 serial-absent 'cannot allocate memory'
vgate_assert 03 share-contains 'BAD/.BUILD/ERRORS.TXT' 'bad.go'

# DENIED imports crypto/x509, which GOPKGS.TXT carries as `denied` — the driver must print
# dep_unsupported naming the package and the table's reason, land the same in ERRORS.TXT, and
# never spawn a compile child.
vgate_run 04 -- --script '$RUN_DIR/script4.txt' --script-expect 'gobuild: FAIL' --timeout 120

vgate_assert 04 serial-contains 'exec: loaded GOBUILD.ELF'
vgate_assert 04 serial-contains 'dep_unsupported'
vgate_assert 04 serial-contains 'crypto/x509'
vgate_assert 04 serial-contains 'cert-root'
vgate_assert 04 serial-contains 'gobuild: FAIL'
vgate_assert 04 serial-absent 'gobuild: compile '
vgate_assert 04 serial-absent 'gobuild: link '
vgate_assert 04 serial-absent 'cannot allocate memory'
vgate_assert 04 serial-absent 'panic:'
vgate_assert 04 share-contains 'DENIED/.BUILD/ERRORS.TXT' 'dep_unsupported'
vgate_assert 04 share-contains 'DENIED/.BUILD/ERRORS.TXT' 'crypto/x509'

# OVERCAP is main + 64 local packages = 65 locals > the driver's 64 cap; the refusal is
# closure_too_large before a single GOCMDCOMPILE.ELF spawn — a pathological closure must not get
# to spend the boot budget on sequential compiles.
vgate_run 05 -- --script '$RUN_DIR/script5.txt' --script-expect 'gobuild: FAIL' --timeout 120

vgate_assert 05 serial-contains 'exec: loaded GOBUILD.ELF'
vgate_assert 05 serial-contains 'closure_too_large'
vgate_assert 05 serial-contains 'cap 64'
vgate_assert 05 serial-contains 'gobuild: FAIL'
vgate_assert 05 serial-absent 'gobuild: compile '
vgate_assert 05 serial-absent 'gobuild: link '
vgate_assert 05 serial-absent 'cannot allocate memory'
vgate_assert 05 share-contains 'OVERCAP/.BUILD/ERRORS.TXT' 'closure_too_large'

# GOTERM runs the script in its own shell. Save $? before any other command
# and copy diagnostics before the next build replaces them. Clear only this
# fixture's cache so each vgate_repeat exercises real compile/link children.
vgate_file share/TRY.SH <<'EOF'
echo 'package main; func main(){ println(missingName) }' > /host/TRY/main.go
exec GOBUILD.ELF /host/TRY -o /host/TRY.ELF
echo bad=$? > /host/TRY.RC
cat /host/TRY/.BUILD/ERRORS.TXT > /host/TRY.BAD
echo 'package main; func main(){ println("try: corrected") }' > /host/TRY/main.go
exec GOBUILD.ELF /host/TRY -o /host/TRY.ELF
echo fixed=$? >> /host/TRY.RC
cat /host/TRY/.BUILD/ERRORS.TXT > /host/TRY.GOOD
echo diagnostics=$? >> /host/TRY.RC
exec TRY.ELF
echo run=$? >> /host/TRY.RC
echo 'package main; func main(){ println("try: repeated") }' > /host/TRY/main.go
exec GOBUILD.ELF /host/TRY -o /host/TRY.ELF
echo again=$? >> /host/TRY.RC
exec TRY.ELF
echo rerun=$? >> /host/TRY.RC
exec GOBUILD.ELF cache clean /host/TRY
echo clean=$? >> /host/TRY.RC
EOF

vgate_file try.expected <<'EOF'
bad=1
fixed=0
diagnostics=0
run=0
again=0
rerun=0
clean=0
EOF

vgate_file observe.txt <<'EOF'
wm
EOF

vgate_run term -- --screen '$RUN_DIR/screen' --via-virtio \
    --script '$RUN_DIR/observe.txt' --script-after 'goterm: prompt' \
    --input-string $'source /host/TRY.SH\necho alive\n' --input-string-after 'goterm: prompt' \
    --script-expect 'goterm: line echo alive' --timeout 300

vgate_assert term serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert term serial-contains 'gotabwm: startup terminal presented'
vgate_assert term serial-contains 'goterm: attached'
vgate_assert term serial-contains 'goterm: line source /host/TRY.SH'
vgate_assert term serial-contains 'gobuild: diag /host/TRY/main.go:1:36: undefined: missingName'
vgate_assert term share-contains TRY.BAD 'main.go:1:36: undefined: missingName'
vgate_assert term share-equals TRY.GOOD ''
vgate_assert term share-equals TRY/.BUILD/ERRORS.TXT ''
vgate_assert term serial-count 'gobuild: compile main GOCMDCOMPILE.ELF status=0' 2
vgate_assert term serial-count 'gobuild: link GOCMDLINK.ELF status=0' 2
vgate_assert term serial-exact 'try: corrected' 1
vgate_assert term serial-exact 'try: repeated' 1
vgate_assert term share-equals TRY.RC try.expected
vgate_assert term serial-contains 'goterm: done status=0'
vgate_assert term serial-contains 'goterm: line echo alive'
vgate_assert term serial-absent 'gotabwm: startup terminal lost'
vgate_assert term serial-absent 'cannot allocate memory'
