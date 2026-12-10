# live-observe.spec — profiler overhead/combined observation boots using pinned selfhost inputs, fixed-work pairs, CNTV on both cores, monitor PROF.
# GOCMDPROFILE is a named compiler variant built -N -l with SSA checks amplifying a tiny pinned compile solely to supply sampler work; never normal build timing.
# Owner must release M94b's window first; no competing VM/build/test work, hold VZ lock, record uptime before/after because there is no load floor.
# Combined OBSERVE exists because separate viewers exceed task budget; it carries tracer, sampler, memory-series join in one four-task process.
# The <2% profiler-only and <3% combined-overhead bounds are separate evidence; do not merge or reinterpret them.
# exec-order: assert-proven — end markers are emitted by guest tools.

vgate_name live-observe "M94c: 100 Hz IRQ sampler, fixed-work overhead <2%, symbolized Go compile"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file overhead.txt <<'EOF'
set GOMAXPROCS=1
exec -c1 PROFFIX.ELF
EOF

vgate_file samples.txt <<'EOF'
set GOMAXPROCS=1
exec -c1 PROFFIX.ELF --samples
EOF

vgate_file compile.txt <<'EOF'
set GOMAXPROCS=1
exec PROF.ELF exec GOCMDPROFILE.ELF -d=ssa/check/on -o=/host/HELLO.o -importcfg=/host/GOIMPORT.CFG /host/HELLO.GO
EOF

vgate_setup_python_archive tools/gate/spec-support/live-observe.pyar setup-01

vgate_run samples -- --script '$RUN_DIR/samples.txt' \
    --script-expect 'proffixture: done' --timeout 60
vgate_assert samples serial-absent 'proffixture: FAIL'
vgate_assert samples serial-absent '[EXC] parking:'
vgate_assert samples python-archive tools/gate/spec-support/live-observe.pyar assert-samples-python-01

vgate_run overhead -- --script '$RUN_DIR/overhead.txt' \
    --script-expect 'proffixture: done' --timeout 180
vgate_assert overhead serial-contains 'prof: samples='
vgate_assert overhead serial-absent 'proffixture: FAIL'
vgate_assert overhead serial-absent '[EXC] parking:'
vgate_assert overhead python-archive tools/gate/spec-support/live-observe.pyar assert-overhead-python-01

vgate_run compile -- --script '$RUN_DIR/compile.txt' \
    --script-expect 'prof: done' --timeout 180
vgate_assert compile serial-contains 'prof: samples='
vgate_assert compile serial-absent 'prof: FAIL'
vgate_assert compile serial-absent '[EXC] parking:'
vgate_assert compile serial-absent 'exited status=139'
vgate_assert compile share-contains PROF/GOCMDPROFILE.folded 'cmd/compile/'
vgate_assert compile share-contains PROF/GOCMDPROFILE.top 'runtime.'
vgate_assert compile python-archive tools/gate/spec-support/live-observe.pyar assert-compile-python-01

# session: one OBSERVE over a real GOEDIT -heap session
# OBSERVE attaches after GOEDIT presents and chords wait on `observe: armed`, so all five
# edit/save cycles are inside the observation window. `observe: done` requires both saves>=5 and
# `heap: done`. GOEDITSYM.ELF is the unstripped symbol donor; `-watch` observes the WriteFileSafe
# rename landing.
vgate_setup_python_archive tools/gate/spec-support/live-observe.pyar setup-02

vgate_file observe-script.txt <<'EOF'
tabwm
tabwm start
EOF
vgate_file observe-script2.txt <<'EOF'
exec GOEDIT.ELF /host/EDIT/OBSERVE.TXT -heap
EOF
# script3 execs the observer, then asks the monitor for the task table in the same stage: exec
# returns at spawn, so `tasks` lands mid-session — seat up, GOEDIT up, OBSERVE up — while the
# chords are still gated on 'observe: armed'.
vgate_file observe-script3.txt <<'EOF'
exec OBSERVE.ELF -p GOEDIT.ELF -sym GOEDITSYM.ELF -watch /host/EDIT/OBSERVE.TXT
tasks
EOF

vgate_run session -- \
    --screen '$RUN_DIR/screen-session' --via-virtio \
    --script '$RUN_DIR/observe-script.txt' \
    --script2 '$RUN_DIR/observe-script2.txt' --script2-after 'tabwm: sidebar-rendered' \
    --script3 '$RUN_DIR/observe-script3.txt' --script3-after 'exec: loaded GOEDIT.ELF' \
    --input-chords 'A,B,C,D,E,F,G,H,I,J,ctrl-s,K,L,M,N,O,P,Q,R,S,T,ctrl-s,U,V,W,X,Y,Z,1,2,3,4,ctrl-s,5,6,7,8,9,a,b,c,d,e,ctrl-s,f,g,h,i,j,k,l,m,n,o,ctrl-s' \
    --input-chords-after 'observe: armed' \
    --script-expect 'observe: done' --timeout 240

vgate_assert session serial-contains 'tabwm: sidebar-rendered'
vgate_assert session serial-contains 'exec: loaded GOEDIT.ELF'
vgate_assert session serial-contains 'exec: loaded OBSERVE.ELF'
vgate_assert session serial-contains 'goedit: present'
vgate_assert session serial-contains 'observe: armed pid='
vgate_assert session serial-contains 'observe: summary'
vgate_assert session serial-contains 'observe: done'
vgate_assert session serial-absent 'observe: deadline'
vgate_assert session serial-absent 'observe: memstat'
vgate_assert session serial-absent '[EXC] parking:'
vgate_assert session serial-absent 'fatal error:'
vgate_assert session serial-absent 'exited status=139'

vgate_assert session serial-count 'sys_file_open(path="/host/EDIT/OBSERVE.TXT~"' 5
vgate_assert session serial-count 'sys_file_rename(arg0="/host/EDIT/OBSERVE.TXT~"' 5
vgate_assert session serial-contains 'sys_file_write(fd='
vgate_assert session serial-count 'goedit: saved /host/EDIT/OBSERVE.TXT' 5

vgate_assert session serial-contains 'heap: kernel app=GOEDIT.ELF'
vgate_assert session serial-contains 'heap: sample app=GOEDIT.ELF'
vgate_assert session serial-contains 'heap: done app=GOEDIT.ELF'
vgate_assert session serial-absent 'heap: leak suspected'
vgate_assert session serial-absent 'heap: publisher error'

vgate_assert session serial-contains 'prof: samples='
vgate_assert session serial-contains 'prof: top '
vgate_assert session share-contains 'PROF/GOEDIT.folded' ' '
vgate_assert session share-contains 'HEAP/GOEDIT.ELF.TXT' 'H1 '

vgate_assert session serial-contains 'tasks: enabled=1'
vgate_assert session serial-contains 'zombies='

vgate_assert session python-archive tools/gate/spec-support/live-observe.pyar assert-session-python-01

# process-tree exec session: shell child plus GOBUILD descendants
# Compile-child assertions join the driver's own step lines rather than a fixed count:
# incremental-build work may change the child count, but every reported child must still appear.
vgate_file tree-observe.txt <<'EOF'
exec OBSERVE.ELF exec GOSH.ELF -c "source /host/TREEFLOW.SH"
EOF

vgate_setup_python_archive tools/gate/spec-support/live-observe.pyar setup-03

vgate_run tree -- --script '$RUN_DIR/tree-observe.txt' \
    --script-expect 'observe: tree done' --timeout 300

vgate_assert tree serial-contains 'tree-child-ok'
vgate_assert tree serial-contains 'gobuild: build OK -> /host/TREEBUILD.ELF'
vgate_assert tree serial-contains 'observe: tree armed pid='
vgate_assert tree serial-contains 'observe: exec pid='
vgate_assert tree serial-contains 'observe: node id='
vgate_assert tree serial-contains 'observe: tree summary nodes='
vgate_assert tree serial-contains 'observe: tree done records_dropped='
vgate_assert tree serial-absent 'observe: tree_too_large'
vgate_assert tree serial-absent 'observe: tree deadline'
vgate_assert tree serial-absent '[EXC] parking:'
vgate_assert tree serial-absent 'fatal error:'
vgate_assert tree serial-absent 'exited status=139'
vgate_assert tree python-archive tools/gate/spec-support/live-observe.pyar assert-tree-python-01

# combined: fixed-work under tracer+sampler+heap poll
vgate_file observe-combined.txt <<'EOF'
set GOMAXPROCS=1
exec -c1 OBSERVE.ELF overhead
EOF

vgate_run combined -- --script '$RUN_DIR/observe-combined.txt' \
    --script-expect 'observe: overhead done' --timeout 180

vgate_assert combined serial-contains 'observe: overhead'
vgate_assert combined serial-contains 'observe: drops'
vgate_assert combined serial-absent '[EXC] parking:'
vgate_assert combined serial-absent 'fatal error:'
vgate_assert combined python-archive tools/gate/spec-support/live-observe.pyar assert-combined-python-01
