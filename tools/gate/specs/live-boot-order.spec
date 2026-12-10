# Declarative cold boot survives an external prerequisite kill before seating.
# Keep its already-started dependent; hold the seat until fresh readiness.
# Two single-task native services keep the ADR 0042 desktop budget's
# task-pool occupancy bounded (the pool is 64 after M129b; the leg
# asserts zombies=0, not a pinned count).
# The negative boots must relinquish init's tasks before direct fallback.
# exec-order: assert-proven -- observation scripts run only after the hosted shell prompt.
# M183b: the balloon leg boots the flag-attached device and drives a host
# target shrink + restore; `pages` free= is the observed drop/recover.
vgate_name live-boot-order "M92: mid-boot restart, dependency order, kill receipt and single-seat fallback"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_setup_python_archive tools/gate/spec-support/live-boot-order.pyar setup-01
vgate_file prerequisites.py <<'PY'
import json, os, pathlib, re
serial = pathlib.Path(os.environ["VG_SER"]).read_text(errors="replace")
starts = re.findall(r"init: start name=(\S+) order=(\d+)\r?$", serial, re.M)
assert len(starts) == serial.count("init: start name="), "incomplete start marker"
if starts:
    manifest = json.loads(pathlib.Path(os.environ["VG_SHARE"], "INIT/SERVICES.JSON").read_text())
    nodes = {s["name"]: s for s in manifest["services"] if s.get("enabled", True)}
    # These fixtures use required edges only; do not infer optional-edge drops.
    assert all(not s.get("wants") for s in nodes.values()), "ungraded optional edges"
    order, pending = [], set(nodes)
    while pending:
        available = sorted(n for n in pending if all(p in order for p in nodes[n].get("requires", [])))
        assert available, "required cycle in started manifest"
        order.append(available[0])
        pending.remove(available[0])
    ready, running, completed = set(), set(), set()
    events = list(re.finditer(
        r"init: start name=(\S+) order=(\d+)\r?$|"
        r"init: ready name=(\S+)\r?$|"
        r"svc: exit name=(\S+) status=(-?\d+) t_ns=\d+\r?$", serial, re.M))
    assert sum(m[3] is not None for m in events) == serial.count("init: ready name="), \
        "incomplete ready marker"
    assert sum(m[4] is not None for m in events) == serial.count("svc: exit name="), \
        "incomplete exit marker"
    for event in events:
        name, ordinal, observed, exited, status = event.groups()
        if name:
            assert name in nodes and int(ordinal) == order.index(name) + 1, ("ordinal", name, ordinal)
            for prerequisite in nodes[name].get("requires", []):
                assert prerequisite in ready, ("start before current readiness", name, prerequisite)
            ready.discard(name)
            completed.discard(name)
            running.add(name)
        elif observed:
            assert observed in running or observed in completed, ("ready without live start", observed)
            ready.add(observed)
        else:
            assert exited in nodes, ("exit for unknown service", exited)
            was_running = exited in running
            running.discard(exited)
            if was_running and int(status) == 0 and nodes[exited]["restart"]["restart"] == "never":
                completed.add(exited)
            else:
                ready.discard(exited)
    print("every init start follows its prerequisites' current-boot readiness:", starts)
else:
    print("no init starts in", os.environ["VG_TAG"])
PY
vgate_file observe.txt <<'EOF'
procs
tasks
wm
echo m92e-boot-observed
EOF
vgate_run cold -- --screen '$RUN_DIR/screen-cold' --script '$RUN_DIR/observe.txt' --script-after 'goterm: prompt' --script-expect 'm92e-boot-observed' --script-expect-tail 4 --timeout 90
vgate_assert cold serial-contains 'init: manifest ok n=3'
vgate_assert cold serial-contains 'init: seated'
vgate_assert cold serial-contains 'gotabwm: registered'
vgate_assert cold serial-contains 'goterm: prompt'
vgate_assert cold serial-absent 'wm: autostart gotabwm'
vgate_assert cold serial-absent '[EXC] parking:'
vgate_assert cold python-archive tools/gate/spec-support/live-boot-order.pyar assert-cold-python-01
vgate_assert cold python-archive tools/gate/spec-support/live-boot-order.pyar assert-cold-python-02
vgate_assert cold python-archive tools/gate/spec-support/live-boot-order.pyar assert-cold-python-03
vgate_file kill-service.txt <<'EOF'
kill INITPRE.BIN
EOF
vgate_run killed -- --screen '$RUN_DIR/screen-killed' --script '$RUN_DIR/kill-service.txt' --script-after 'init: start name=a-dep ' --script2 '$RUN_DIR/observe.txt' --script2-after 'goterm: prompt' --script-expect 'm92e-boot-observed' --script-expect-tail 4 --timeout 90
vgate_assert killed serial-contains 'init: manifest ok n=3'
vgate_assert killed serial-contains 'kill: INITPRE.BIN armed'
vgate_assert killed serial-contains 'svc: exit name=z-pre status=137 '
vgate_assert killed serial-contains 'svc: backoff name=z-pre k=1 '
vgate_assert killed serial-contains 'init: seated'
vgate_assert killed serial-contains 'gotabwm: registered'
vgate_assert killed serial-contains 'goterm: prompt'
vgate_assert killed serial-absent 'init: refuse'
vgate_assert killed serial-absent 'init: fallback direct'
vgate_assert killed serial-absent 'wm: autostart gotabwm'
vgate_assert killed serial-absent '[EXC] parking:'
vgate_assert killed share-contains CRASH/INITPRE.BIN.TXT 'restart=1/5'
vgate_assert killed share-contains CRASH/INITPRE.BIN.TXT 'status=137'
vgate_assert killed python-archive tools/gate/spec-support/live-boot-order.pyar assert-killed-python-01
vgate_assert killed python-archive tools/gate/spec-support/live-boot-order.pyar assert-killed-python-02
vgate_assert killed python-archive tools/gate/spec-support/live-boot-order.pyar assert-killed-python-03
vgate_run off -- --screen '$RUN_DIR/screen-off' --script '$RUN_DIR/observe.txt' --script-after 'goterm: prompt' --script-expect 'm92e-boot-observed' --script-expect-tail 2 --timeout 90
vgate_assert off serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert off serial-contains 'goterm: prompt'
vgate_assert off serial-absent 'init:'
vgate_assert off python-archive tools/gate/spec-support/live-boot-order.pyar assert-off-python-01
vgate_assert off python-archive tools/gate/spec-support/live-boot-order.pyar assert-off-python-02
vgate_run missing -- --screen '$RUN_DIR/screen-missing' --script '$RUN_DIR/observe.txt' --script-after 'goterm: prompt' --script-expect 'm92e-boot-observed' --script-expect-tail 2 --timeout 90
vgate_assert missing serial-contains 'init: refuse missing-manifest'
vgate_assert missing serial-contains 'init: fallback direct (init exited)'
vgate_assert missing serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert missing serial-contains 'goterm: prompt'
vgate_assert missing python-archive tools/gate/spec-support/live-boot-order.pyar assert-missing-python-01
vgate_assert missing python-archive tools/gate/spec-support/live-boot-order.pyar assert-missing-python-02
vgate_run cycle -- --screen '$RUN_DIR/screen-cycle' --script '$RUN_DIR/observe.txt' --script-after 'goterm: prompt' --script-expect 'm92e-boot-observed' --script-expect-tail 2 --timeout 90
vgate_assert cycle serial-contains 'init: refuse cycle: a-dep -> z-pre -> seat -> a-dep'
vgate_assert cycle serial-contains 'init: fallback direct (init exited)'
vgate_assert cycle serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert cycle serial-contains 'goterm: prompt'
vgate_assert cycle serial-absent 'init: start'
vgate_assert cycle serial-absent '[EXC] parking:'
vgate_assert cycle python-archive tools/gate/spec-support/live-boot-order.pyar assert-cycle-python-01
vgate_assert cycle python-archive tools/gate/spec-support/live-boot-order.pyar assert-cycle-python-02
vgate_run noinit -- --screen '$RUN_DIR/screen-noinit' --script '$RUN_DIR/observe.txt' --script-after 'goterm: prompt' --script-expect 'm92e-boot-observed' --script-expect-tail 2 --timeout 90
vgate_assert noinit serial-contains 'init: refuse missing-init'
vgate_assert noinit serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert noinit serial-contains 'goterm: prompt'
vgate_assert noinit python-archive tools/gate/spec-support/live-boot-order.pyar assert-noinit-python-01
vgate_assert noinit python-archive tools/gate/spec-support/live-boot-order.pyar assert-noinit-python-02
vgate_run invalid -- --screen '$RUN_DIR/screen-invalid' --script '$RUN_DIR/observe.txt' --script-after 'goterm: prompt' --script-expect 'm92e-boot-observed' --script-expect-tail 2 --timeout 90
vgate_assert invalid serial-contains 'init: refuse null-field'
vgate_assert invalid serial-contains 'init: fallback direct (init exited)'
vgate_assert invalid serial-contains 'goterm: prompt'
vgate_assert invalid serial-absent 'init: start'
vgate_assert invalid python-archive tools/gate/spec-support/live-boot-order.pyar assert-invalid-python-01
vgate_assert invalid python-archive tools/gate/spec-support/live-boot-order.pyar assert-invalid-python-02
vgate_run oversize -- --screen '$RUN_DIR/screen-oversize' --script '$RUN_DIR/observe.txt' --script-after 'goterm: prompt' --script-expect 'm92e-boot-observed' --script-expect-tail 2 --timeout 90
vgate_assert oversize serial-contains 'init: refuse oversize'
vgate_assert oversize serial-contains 'init: fallback direct (init exited)'
vgate_assert oversize serial-contains 'goterm: prompt'
vgate_assert oversize python-archive tools/gate/spec-support/live-boot-order.pyar assert-oversize-python-01
vgate_assert oversize python-archive tools/gate/spec-support/live-boot-order.pyar assert-oversize-python-02
vgate_run budget -- --screen '$RUN_DIR/screen-budget' --script '$RUN_DIR/observe.txt' --script-after 'goterm: prompt' --script-expect 'm92e-boot-observed' --script-expect-tail 2 --timeout 90
vgate_assert budget serial-contains 'init: refuse task-budget'
vgate_assert budget serial-contains 'init: fallback direct (init exited)'
vgate_assert budget serial-contains 'goterm: prompt'
vgate_assert budget serial-absent 'init: start'
vgate_assert budget python-archive tools/gate/spec-support/live-boot-order.pyar assert-budget-python-01
vgate_assert budget python-archive tools/gate/spec-support/live-boot-order.pyar assert-budget-python-02
vgate_run spawn -- --screen '$RUN_DIR/screen-spawn' --script '$RUN_DIR/observe.txt' --script-after 'goterm: prompt' --script-expect 'm92e-boot-observed' --script-expect-tail 2 --timeout 90
vgate_assert spawn serial-contains 'init: refuse unstartable'
vgate_assert spawn serial-contains 'init: fallback direct (init exited)'
vgate_assert spawn serial-contains 'goterm: prompt'
vgate_assert spawn serial-absent 'init: start name=seat'
vgate_assert spawn python-archive tools/gate/spec-support/live-boot-order.pyar assert-spawn-python-01
vgate_assert spawn python-archive tools/gate/spec-support/live-boot-order.pyar assert-spawn-python-02
vgate_file kill-init.txt <<'EOF'
kill INIT.ELF
EOF
vgate_run died -- --screen '$RUN_DIR/screen-died' --script '$RUN_DIR/kill-init.txt' --script-after 'init: start name=z-pre ' --script2 '$RUN_DIR/observe.txt' --script2-after 'goterm: prompt' --script-expect 'm92e-boot-observed' --script-expect-tail 2 --timeout 90
vgate_assert died serial-contains 'kill: INIT.ELF armed'
vgate_assert died serial-contains 'init: fallback direct (init exited)'
vgate_assert died serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert died serial-contains 'goterm: prompt'
vgate_assert died serial-absent 'init: seated'
vgate_assert died python-archive tools/gate/spec-support/live-boot-order.pyar assert-died-python-01
vgate_assert died python-archive tools/gate/spec-support/live-boot-order.pyar assert-died-python-02
# M183b (issue #3172): the virtio-balloon reclaim leg. --balloon attaches
# VZ's traditional memory-balloon device; the two --balloon-target-after
# triggers are the host's writes to targetVirtualMachineMemorySize — a
# shrink to 448 MiB (inflate 64 MiB = 16384 pages) on the m183b-pre echo,
# a restore to 512 MiB (full deflate) on m183b-inflated. The guest's
# `pages` free= readout is the observed drop and recover.
vgate_setup_python_archive tools/gate/spec-support/live-boot-order.pyar setup-02

vgate_file balloon-observe.txt <<'EOS'
pages
echo m183b-pre
EOS
vgate_file balloon-inflated.txt <<'EOS'
pages
echo m183b-inflated
EOS
vgate_file balloon-deflated.txt <<'EOS'
pages
echo m183b-deflated
EOS
# Measure after the boot probe is reaped. INIT was allocating pages between
# the three samples even before the seat could start a shell.
vgate_run balloon -- --cvc-file '$RUN_DIR/balloon-share' \
    --balloon --balloon-target-after 'm183b-pre:448' --balloon-target-after 'm183b-inflated:512' \
    --script '$RUN_DIR/balloon-observe.txt' --script-after 'tasks user-el0 reaped' \
    --script2 '$RUN_DIR/balloon-inflated.txt' --script2-after 'balloon: inflate' \
    --script3 '$RUN_DIR/balloon-deflated.txt' --script3-after 'balloon: deflate' \
    --script-expect 'm183b-deflated' --timeout 120
vgate_assert balloon serial-contains 'balloon: armed did='
vgate_assert balloon serial-contains 'balloon: inflate pages='
vgate_assert balloon serial-contains 'balloon: deflate pages='
vgate_assert balloon serial-absent 'init: autostart'
vgate_assert balloon serial-absent 'wm: autostart'
vgate_assert balloon python-archive tools/gate/spec-support/live-boot-order.pyar assert-balloon-python-01
