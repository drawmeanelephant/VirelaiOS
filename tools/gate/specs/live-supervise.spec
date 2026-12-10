# Flat Go supervision: externally kill a child six times, admit five retries,
# pin jittered intervals and latest-only receipts, then prove never stays down.
# wm=none keeps supervisor + one multi-M child inside the existing task budget.
# The spec builds/stages its own fixture, without shared staging-tool changes.
# Kills go by pid: the monitor's `kill <name>` takes the LOWEST-id process of
# that name even when exited, so a name only ever reaches the first incarnation
# (second kill answers "already exited"). The registry hands out the first free
# slot and keeps exited rows, so the pids are boot-deterministic (0 demo, 1
# supervisor, 2-7 restart child, 8 never child); the python assert pins that.
# exec-order: assert-proven -- external monitor clients wait on supervisor
# readiness markers; program completion and receipts, not echoes, grade the run.
# Lanes: --console-tcp 24792 since #3909 (was 24788, which is live-quickjs's
# evals seat — two gates on one console port cannot both run).
vgate_name live-supervise "M92c/d retries/receipts/reload; M219c uncooperative resource enforcement"
vgate_share arm
vgate_runner_flags -Xswiftc -DSPIKE

vgate_setup_python_archive tools/gate/spec-support/live-supervise.pyar setup-01

vgate_file final-receipt.expected <<'EOF'
app=SVFIXCH
outcome=restart=5/5 status=137 backoff_s=0
last-log:
EOF
vgate_file never-receipt.expected <<'EOF'
app=SVFIXNV
outcome=restart=0/0 status=137 backoff_s=0
last-log:
EOF

vgate_run 01 -- --console-tcp '127.0.0.1:24792' --timeout 180
vgate_client 01 -- --addr '127.0.0.1:24792' --after 'virelai>' \
    --send-text 'exec SVFIX.ELF' --expect 'svfixture: ready mode=restart n=1' \
    --timeout 30 --out '$RUN_DIR/client-launch.out'
vgate_client 01 -- --addr '127.0.0.1:24792' --after 'svfixture: ready mode=restart n=1' --retry-busy \
    --send-text 'kill 2' --expect 'svc: backoff name=SVFIX-RESTART k=1 ' \
    --after-timeout 170 --timeout 30 --out '$RUN_DIR/client-kill1.out'
vgate_client 01 -- --addr '127.0.0.1:24792' --after 'svfixture: ready mode=restart n=2' --retry-busy \
    --send-text 'kill 3' --expect 'svc: backoff name=SVFIX-RESTART k=2 ' \
    --after-timeout 170 --timeout 30 --out '$RUN_DIR/client-kill2.out'
vgate_client 01 -- --addr '127.0.0.1:24792' --after 'svfixture: ready mode=restart n=3' --retry-busy \
    --send-text 'kill 4' --expect 'svc: backoff name=SVFIX-RESTART k=3 ' \
    --after-timeout 170 --timeout 30 --out '$RUN_DIR/client-kill3.out'
vgate_client 01 -- --addr '127.0.0.1:24792' --after 'svfixture: ready mode=restart n=4' --retry-busy \
    --send-text 'kill 5' --expect 'svc: backoff name=SVFIX-RESTART k=4 ' \
    --after-timeout 170 --timeout 30 --out '$RUN_DIR/client-kill4.out'
vgate_client 01 -- --addr '127.0.0.1:24792' --after 'svfixture: ready mode=restart n=5' --retry-busy \
    --send-text 'kill 6' --expect 'svc: backoff name=SVFIX-RESTART k=5 ' \
    --after-timeout 170 --timeout 30 --out '$RUN_DIR/client-kill5.out'
vgate_client 01 -- --addr '127.0.0.1:24792' --after 'svfixture: ready mode=restart n=6' --retry-busy \
    --send-text 'kill 7' --expect 'svc: failed name=SVFIX-RESTART reason=restart-limit ' \
    --after-timeout 170 --timeout 30 --out '$RUN_DIR/client-kill6.out'
vgate_client 01 -- --addr '127.0.0.1:24792' --after 'svfixture: ready mode=never n=1' --retry-busy \
    --send-text 'kill 8' --expect 'svfixture: complete' \
    --after-timeout 170 --timeout 30 --out '$RUN_DIR/client-never.out'

vgate_assert 01 serial-contains 'svfixture: complete'
vgate_assert 01 serial-contains 'svfixture: fifth receipt saved'
vgate_assert 01 serial-absent 'svfixture: FAIL'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'fatal error:'
vgate_assert 01 share-equals CRASH/SVFIXCH.TXT final-receipt.expected
vgate_assert 01 share-equals CRASH/SVFIXNV.TXT never-receipt.expected

vgate_assert 01 python-archive tools/gate/spec-support/live-supervise.pyar assert-01-python-01

# GOSET's HID edits and corrupt refusal share one init-owned boot. A valid
# empty session leaves the reserved shell's four tasks available to GOSET.
vgate_assert 01 python-archive tools/gate/spec-support/live-supervise.pyar assert-01-python-02
vgate_file services-launch.txt <<'EOF'
exec GOSET.ELF
EOF
vgate_file services-corrupt.txt <<'EOF'
vf clone INIT/SERVICES.JSON INIT/SAVED.JSON
vf open INIT/SERVICES.JSON
vf truncate 0 0
vf write 0 64
vf fsync 0
vf close 0
procs
echo m92d-corrupt-staged
EOF
vgate_run toggle -- --screen '$RUN_DIR/screen-toggle' --via-virtio \
    --script '$RUN_DIR/services-launch.txt' --script-after 'init: seated' \
    --input-string $'services\nprobe=on\nprobe=off\nboot=off\n' --input-string-after 'goset: ready ' \
    --script2 '$RUN_DIR/services-corrupt.txt' --script2-after 'init: next boot name=boot' \
    --script-expect 'goset: services refuse invalid-json' --script-expect-tail 4 --timeout 90
vgate_assert toggle serial-contains 'goset: services n=3'
vgate_assert toggle serial-contains 'svc: start name=probe '
vgate_assert toggle serial-contains 'init: stop name=probe reason=config'
vgate_assert toggle serial-contains 'init: next boot name=boot'
vgate_assert toggle serial-contains 'init: reload refuse invalid-json'
vgate_assert toggle serial-contains 'goset: services refuse invalid-json'
vgate_assert toggle serial-absent '[EXC] parking:'
vgate_assert toggle serial-absent 'fatal error:'
vgate_assert toggle python-archive tools/gate/spec-support/live-supervise.pyar assert-toggle-python-01
# Restore only the exact GOSET-published checkpoint, not a host-rebuilt config.
vgate_assert toggle python-archive tools/gate/spec-support/live-supervise.pyar assert-toggle-python-02
vgate_file services-reboot.txt <<'EOF'
procs
echo m92d-persisted-observed
EOF
vgate_run persisted -- --screen '$RUN_DIR/screen-persisted' \
    --script '$RUN_DIR/services-reboot.txt' --script-after 'init: seated' \
    --script-expect 'm92d-persisted-observed' --script-expect-tail 3 --timeout 45
vgate_assert persisted serial-contains 'init: manifest ok n=1'
vgate_assert persisted serial-contains 'init: seated'
vgate_assert persisted serial-absent 'svc: start name=boot '
vgate_assert persisted serial-absent 'svc: start name=probe '
vgate_assert persisted serial-absent 'initpre: ready'
vgate_assert persisted serial-absent 'initdep: ready'
vgate_assert persisted serial-absent '[EXC] parking:'
vgate_assert persisted python-archive tools/gate/spec-support/live-supervise.pyar assert-persisted-python-01


# #4043 K=3: three independent boots of the same schema-v2 resource leg.
# The SVFIXMEM/SVFIXCPU workloads never parse the retired limit argv contract.
# Init's one-added-ELF task budget makes the proof sequential: memory runs as
# the enabled on-demand service behind the seat, then the gate publishes the
# already-staged manifest that disables it and enables CPU. Kernel-armed
# ceilings must still reap both as statuses 140/141 with unchanged restarts and
# bounded tails.
vgate_assert persisted python-archive tools/gate/spec-support/live-supervise.pyar assert-persisted-python-02
vgate_file resource-switch.txt <<'EOF'
vf rm INIT/SERVICES.JSON
vf mv INIT/CPU.JSON INIT/SERVICES.JSON
EOF
vgate_file resource-observe.txt <<'EOF'
procs
echo resource-leg-observed
EOF
vgate_run resource1 -- --screen '$RUN_DIR/screen-resource1' \
    --script '$RUN_DIR/resource-switch.txt' --script-after 'svc: failed name=memuncoop reason=restart-limit ' \
    --script2 '$RUN_DIR/resource-observe.txt' --script2-after 'svc: failed name=cpuuncoop reason=restart-limit ' \
    --script-expect 'resource-leg-observed' --script-expect-tail 3 --timeout 120
vgate_assert resource1 serial-contains 'init: manifest ok n=2'
vgate_assert resource1 serial-contains 'init: seated'
vgate_assert resource1 serial-contains 'vf: mv INIT/CPU.JSON -> INIT/SERVICES.JSON ok'
vgate_assert resource1 serial-contains 'init: reload applied'
vgate_assert resource1 serial-absent 'init: refuse'
vgate_assert resource1 serial-absent 'svfixture: uncooperative'
vgate_assert resource1 serial-absent 'fatal error:'
vgate_assert resource1 share-contains CRASH/SVFIXMEM.TXT 'outcome=restart=2/2 status=140 backoff_s=0'
vgate_assert resource1 share-contains CRASH/SVFIXCPU.TXT 'outcome=restart=2/2 status=141 backoff_s=0'
vgate_assert resource1 python-archive tools/gate/spec-support/live-supervise.pyar assert-resource1-python-01

vgate_run resource2 -- --screen '$RUN_DIR/screen-resource2' \
    --script '$RUN_DIR/resource-switch.txt' --script-after 'svc: failed name=memuncoop reason=restart-limit ' \
    --script2 '$RUN_DIR/resource-observe.txt' --script2-after 'svc: failed name=cpuuncoop reason=restart-limit ' \
    --script-expect 'resource-leg-observed' --script-expect-tail 3 --timeout 120
vgate_assert resource2 serial-contains 'init: manifest ok n=2'
vgate_assert resource2 serial-contains 'init: seated'
vgate_assert resource2 serial-contains 'vf: mv INIT/CPU.JSON -> INIT/SERVICES.JSON ok'
vgate_assert resource2 serial-contains 'init: reload applied'
vgate_assert resource2 serial-absent 'init: refuse'
vgate_assert resource2 serial-absent 'svfixture: uncooperative'
vgate_assert resource2 serial-absent 'fatal error:'
vgate_assert resource2 share-contains CRASH/SVFIXMEM.TXT 'outcome=restart=2/2 status=140 backoff_s=0'
vgate_assert resource2 share-contains CRASH/SVFIXCPU.TXT 'outcome=restart=2/2 status=141 backoff_s=0'
vgate_assert resource2 python-archive tools/gate/spec-support/live-supervise.pyar assert-resource1-python-01

vgate_run resource3 -- --screen '$RUN_DIR/screen-resource3' \
    --script '$RUN_DIR/resource-switch.txt' --script-after 'svc: failed name=memuncoop reason=restart-limit ' \
    --script2 '$RUN_DIR/resource-observe.txt' --script2-after 'svc: failed name=cpuuncoop reason=restart-limit ' \
    --script-expect 'resource-leg-observed' --script-expect-tail 3 --timeout 120
vgate_assert resource3 serial-contains 'init: manifest ok n=2'
vgate_assert resource3 serial-contains 'init: seated'
vgate_assert resource3 serial-contains 'vf: mv INIT/CPU.JSON -> INIT/SERVICES.JSON ok'
vgate_assert resource3 serial-contains 'init: reload applied'
vgate_assert resource3 serial-absent 'init: refuse'
vgate_assert resource3 serial-absent 'svfixture: uncooperative'
vgate_assert resource3 serial-absent 'fatal error:'
vgate_assert resource3 share-contains CRASH/SVFIXMEM.TXT 'outcome=restart=2/2 status=140 backoff_s=0'
vgate_assert resource3 share-contains CRASH/SVFIXCPU.TXT 'outcome=restart=2/2 status=141 backoff_s=0'
vgate_assert resource3 python-archive tools/gate/spec-support/live-supervise.pyar assert-resource1-python-01
# M225a (#4109): measure each shipped network service alone. The boot starts
# seat-only, captures the quiet resources baseline, then reloads exactly one
# service into the live manifest. The post-listen resources read happens
# BEFORE GOTOP.ELF is exec'd, so the task/table delta belongs to the service;
# GOTOP's rows are the sys_procs v2 resident-memory evidence.
vgate_assert resource3 python-archive tools/gate/spec-support/live-supervise.pyar assert-resource3-python-02

vgate_file measure-net.txt <<'EOF'
net ip 10.0.0.1
EOF
vgate_file measure-http-enable.txt <<'EOF'
resources
vf rm INIT/SERVICES.JSON
vf mv INIT/HTTPD.JSON INIT/SERVICES.JSON
EOF
vgate_file measure-http-observe.txt <<'EOF'
tasks
resources
pages
exec GOTOP.ELF
EOF
vgate_file measure-flint-enable.txt <<'EOF'
resources
vf rm INIT/SERVICES.JSON
vf mv INIT/FLINTD.JSON INIT/SERVICES.JSON
EOF
vgate_file measure-flint-observe.txt <<'EOF'
tasks
resources
pages
exec GOTOP.ELF
EOF
vgate_file measure-http-overbudget.txt <<'EOF'
vf rm INIT/SERVICES.JSON
vf mv INIT/HTTPD-OVERBUDGET.JSON INIT/SERVICES.JSON
EOF

vgate_run measure-http -- --screen '$RUN_DIR/screen-measure-http' --net '$RUN_DIR/cap-measure-http.bin' --net-arp-respond 10.0.0.2 \
    --script '$RUN_DIR/measure-net.txt' \
    --script2 '$RUN_DIR/measure-http-enable.txt' --script2-after 'init: seated' \
    --script3 '$RUN_DIR/measure-http-observe.txt' --script3-after 'httpd: listening on port 8080' \
    --script4 '$RUN_DIR/measure-http-overbudget.txt' --script4-after 'top: ready' \
    --script-expect 'init: reload refuse task-budget memory-pages' --script-expect-tail 5 --timeout 90
vgate_assert measure-http serial-contains 'init: manifest ok n=1'
vgate_assert measure-http serial-contains 'init: seated'
vgate_assert measure-http serial-contains 'init: reload applied'
vgate_assert measure-http serial-contains 'svc: start name=httpd '
vgate_assert measure-http serial-contains 'httpd: listening on port 8080'
vgate_assert measure-http serial-contains 'top: ready'
vgate_assert measure-http serial-exact 'init: reload applied' 1
vgate_assert measure-http serial-absent 'init: stop name=httpd reason=config'
vgate_assert measure-http serial-absent 'svc: backoff name=httpd'
vgate_assert measure-http serial-absent 'fatal error:'
vgate_assert measure-http python-archive tools/gate/spec-support/live-supervise.pyar assert-measure-http-python-01

vgate_run measure-flint -- --screen '$RUN_DIR/screen-measure-flint' --net '$RUN_DIR/cap-measure-flint.bin' --net-arp-respond 10.0.0.2 \
    --script '$RUN_DIR/measure-net.txt' \
    --script2 '$RUN_DIR/measure-flint-enable.txt' --script2-after 'init: seated' \
    --script3 '$RUN_DIR/measure-flint-observe.txt' --script3-after 'flintd: listening port=4748' \
    --script-expect 'top: ready' --script-expect-tail 5 --timeout 90
vgate_assert measure-flint serial-contains 'init: manifest ok n=1'
vgate_assert measure-flint serial-contains 'init: seated'
vgate_assert measure-flint serial-contains 'init: reload applied'
vgate_assert measure-flint serial-contains 'svc: start name=flintd '
vgate_assert measure-flint serial-contains 'flintd: listening port=4748'
vgate_assert measure-flint serial-contains 'top: ready'
vgate_assert measure-flint serial-absent 'init: reload refuse task-budget'
vgate_assert measure-flint serial-absent 'svc: backoff name=flintd'
vgate_assert measure-flint serial-absent 'fatal error:'
vgate_assert measure-flint python-archive tools/gate/spec-support/live-supervise.pyar assert-measure-flint-python-01
