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

vgate_setup_python <<'PY'
import os, shutil, subprocess
from pathlib import Path
subprocess.run(["bash", "tools/go/build-svfixture.sh"], check=True)
for script in ("build-init.sh", "build-gotabwm.sh", "build-goset.sh",
               "build-gohttpd.sh", "build-flintd.sh", "build-gotop.sh"):
    subprocess.run(["bash", "tools/go/" + script], check=True)
share = Path(os.environ["RUN_DIR"]) / "share"
share.joinpath("SETTINGS.TXT").write_text("#v2\nwm=none\n")
for name in ("SVFIX.ELF", "SVFIXCH.ELF", "SVFIXNV.ELF", "SVFIXMEM.ELF", "SVFIXCPU.ELF"):
    shutil.copyfile(".build/go/SVFIX.ELF", share / name)
print("staged fresh pinned-fork supervisor, child names, and uncooperative resource fixtures")
for name in ("INIT", "GOTABWM", "GOSET", "GOHTTPD", "FLINTD", "GOTOP"):
    shutil.copyfile(".build/go/" + name + ".ELF", share / (name + ".ELF"))
subprocess.run(["python3", "tests/fixtures/init/boot/native.py", str(share)], check=True)
PY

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

vgate_assert 01 python <<'PY'
import os, re, shutil
from pathlib import Path
run = Path(os.environ["RUN_DIR"])
serial = Path(os.environ["VG_SER"]).read_text(errors="replace")
# A kernel line printed in several parts can be split by an EL0 write, which
# glues its tail ("10", "irq_ticks=") in front of our one-write marker. Match
# the marker and its line end, not the line start.
def matches(pattern):
    return list(re.finditer(pattern + r"\r?$", serial, re.M))
assert serial.count("svfixture: complete") == 1, "complete marker count"
starts = matches(r"svc: start name=SVFIX-RESTART pid=(\d+) t_ns=(\d+)")
exits = matches(r"svc: exit name=SVFIX-RESTART status=137 t_ns=(\d+)")
backoffs = matches(r"svc: backoff name=SVFIX-RESTART k=(\d+) delay_s=(\d+) t_ns=(\d+)")
failed = matches(r"svc: failed name=SVFIX-RESTART reason=restart-limit t_ns=(\d+)")
assert len(starts) == 6 and len(exits) == 6 and len(backoffs) == 5 and len(failed) == 1, \
    ("restart counts", len(starts), len(exits), len(backoffs), len(failed))
assert len({m[1] for m in starts}) == 6, "pid reused instead of a new child"
# The client commands above kill these pids; a moved sequence must fail closed.
assert [int(m[1]) for m in starts] == [2, 3, 4, 5, 6, 7], \
    ("pid sequence moved: update the kill targets", [m[1] for m in starts])
never_starts = matches(r"svc: start name=SVFIX-NEVER pid=(\d+) t_ns=\d+")
assert len(never_starts) == 1, "never respawned"
assert int(never_starts[0][1]) == 8, ("never pid moved", never_starts[0][1])
assert len(matches(r"svc: exit name=SVFIX-NEVER status=137 t_ns=\d+")) == 1, "never not killed"
assert "svc: backoff name=SVFIX-NEVER" not in serial
intervals = []
for i, (backoff, base_delay) in enumerate(zip(backoffs, (2, 4, 8, 8, 8))):
    k, delay, stamp = map(int, backoff.groups())
    assert k == i + 1 and base_delay <= delay < base_delay + 2, ("jitter", k, delay)
    assert starts[i].start() < exits[i].start() < backoff.start() < starts[i+1].start()
    interval = (int(starts[i+1][2]) - stamp) / 1e9
    assert delay <= interval <= base_delay + 2 + 1, ("interval", k, interval, delay)
    intervals.append((k, delay, interval))
assert starts[5].start() < exits[5].start() < failed[0].start(), "give-up ordering"
for i in range(1, 7):
    marker = "svfixture: ready mode=restart n=%d" % i
    # The monitor prints "kill: <name> armed" in parts, so match its prefix; a
    # refused kill prints "error: <name> already exited" and never this prefix.
    kill = "kill: SVFIXCH.ELF"
    ready = serial.index(marker)
    armed = serial.index(kill, ready)
    assert starts[i-1].start() < ready < armed < exits[i-1].start(), ("external kill", i)
assert serial.count("kill: SVFIXCH.ELF") == 6
assert serial.count("kill: SVFIXNV.ELF") == 1
for name, expected in [
    ("launch", "svfixture: ready mode=restart n=1"),
    *[("kill%d" % i, "svc: backoff name=SVFIX-RESTART k=%d " % i) for i in range(1, 6)],
    ("kill6", "svc: failed name=SVFIX-RESTART reason=restart-limit "),
    ("never", "svfixture: complete"),
]:
    assert expected in (run / ("client-%s.out" % name)).read_text(errors="replace"), \
        "external client failed: " + name
receipt5 = Path(os.environ["VG_SHARE"]) / "SVFIX5.TXT"
expected = ("app=SVFIXCH\noutcome=restart=5/5 status=137 backoff_s=%d\nlast-log:\n" %
            int(backoffs[4][2])).encode()
assert receipt5.read_bytes() == expected, "fifth receipt bytes"
# Preserve the checkpoint and measured intervals before the private share dies.
artifacts = Path("artifacts")
suffix = os.environ.get("VIRELAI_GATE_SUFFIX", "")
shutil.copyfile(receipt5, artifacts / ("live-supervise" + suffix + "-receipt5.txt"))
report = "\n".join("restart=%d delay_s=%d observed_interval_s=%.9f" % row for row in intervals) + "\n"
(artifacts / ("live-supervise" + suffix + "-intervals.txt")).write_text(report)
print(report, end="")
PY

# GOSET's HID edits and corrupt refusal share one init-owned boot. A valid
# empty session leaves the reserved shell's four tasks available to GOSET.
vgate_assert 01 python <<'PY'
import json, os
from pathlib import Path
share = Path(os.environ["VG_SHARE"])
(share / "SETTINGS.TXT").write_text("#v2\nwm=gotabwm\ninit=on\n")
(share / "SESSION.TABS").write_bytes(bytes([2, 0, 0, 1, 0, 0]))
(share / "INIT").mkdir(exist_ok=True)
m = {"version": 1, "services": [
    {"name": "seat", "argv": ["GOTABWM.ELF"], "restart": {"restart": "never"}, "class": "boot"},
    {"name": "boot", "argv": ["INITPRE.BIN"], "restart": {"restart": "never"}, "class": "boot"},
    {"name": "probe", "argv": ["INITDEP.BIN"], "restart": {"restart": "always",
        "backoff_base_s": 1, "backoff_cap_s": 1, "max_restarts": 3, "window": 32},
        "class": "on-demand", "enabled": False},
]}
(share / "INIT/SERVICES.JSON").write_text(json.dumps(m))
PY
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
vgate_assert toggle python <<'PY'
import json, os, re, shutil
from pathlib import Path
serial = Path(os.environ["VG_SER"]).read_text(errors="replace")
share = Path(os.environ["VG_SHARE"])
saved = share / "INIT/SAVED.JSON"
m = json.loads(saved.read_text())
states = {s["name"]: s.get("enabled", True) for s in m["services"]}
assert states == {"seat": True, "boot": False, "probe": False}, states
assert len(re.findall(r"svc: start name=probe pid=\d+ t_ns=\d+", serial)) == 1
assert len(re.findall(r"svc: exit name=probe status=137 t_ns=\d+", serial)) == 1
assert serial.index("goset: service saved name=probe enabled=on") < serial.index("svc: start name=probe ")
assert serial.index("svc: start name=probe ") < serial.index("init: stop name=probe reason=config")
assert serial.index("init: stop name=probe reason=config") < serial.index("svc: exit name=probe ")
assert "svc: backoff name=probe" not in serial
assert not (share / "CRASH/INITDEP.BIN.TXT").exists(), "explicit stop made a crash receipt"
assert "init: stop name=boot" not in serial, "boot toggle stopped live service"
assert len(re.findall(r"svc: start name=(?:boot|seat) ", serial)) == 2
assert re.search(r"procs: [^\n]*name=INITPRE.BIN [^\n]*state=running", serial)
assert re.search(r"procs: [^\n]*name=INITDEP.BIN [^\n]*state=exited", serial)
refusal = serial.index("init: reload refuse invalid-json")
assert not re.search(r"svc: (?:start|exit|backoff) ", serial[refusal:]), "corruption changed running set"
suffix = os.environ.get("VIRELAI_GATE_SUFFIX", "")
shutil.copyfile(saved, Path("artifacts") / ("live-supervise-services-saved.json" + suffix))
print("one boot: HID on/off, no restart or receipt, deferred boot, whole corrupt refusal")
PY
# Restore only the exact GOSET-published checkpoint, not a host-rebuilt config.
vgate_assert toggle python <<'PY'
import os, shutil
from pathlib import Path
share = Path(os.environ["VG_SHARE"])
shutil.copyfile(share / "INIT/SAVED.JSON", share / "INIT/SERVICES.JSON")
(share / "SESSION.TABS").write_bytes(bytes([2, 0, 0, 1, 0, 0]))
PY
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
vgate_assert persisted python <<'PY'
import os, re
from pathlib import Path
serial = Path(os.environ["VG_SER"]).read_text(errors="replace")
assert len(re.findall(r"svc: start name=seat ", serial)) == 1
assert re.search(r"procs: [^\n]*name=GOTABWM.ELF [^\n]*state=running", serial)
assert not re.search(r"procs: [^\n]*name=INIT(?:PRE|DEP).BIN", serial)
print("second boot: exact persisted boot/off and on-demand/off states observed")
PY


# #4043 K=3: three independent boots of the same schema-v2 resource leg.
# The SVFIXMEM/SVFIXCPU workloads never parse the retired limit argv contract.
# Init's one-added-ELF task budget makes the proof sequential: memory runs as
# the enabled on-demand service behind the seat, then the gate publishes the
# already-staged manifest that disables it and enables CPU. Kernel-armed
# ceilings must still reap both as statuses 140/141 with unchanged restarts and
# bounded tails.
vgate_assert persisted python <<'PY'
import json, os
from pathlib import Path
share = Path(os.environ["VG_SHARE"])
(share / "SETTINGS.TXT").write_text("#v2\nwm=gotabwm\ninit=on\n")
(share / "SESSION.TABS").write_bytes(bytes([2, 0, 0, 1, 0, 0]))
(share / "INIT").mkdir(exist_ok=True)
restart = {"restart": "always", "backoff_base_s": 1, "backoff_cap_s": 1,
    "max_restarts": 2, "window": 30}
def manifest(mem_enabled, cpu_enabled):
    return {"version": 2, "services": [
        {"name": "memuncoop", "argv": ["SVFIXMEM.ELF", "memhog"], "restart": restart,
            "requires": ["seat"], "class": "on-demand", "enabled": mem_enabled,
            "mem": {"pages": 768}, "log": {"bytes": 512}},
        {"name": "cpuuncoop", "argv": ["SVFIXCPU.ELF", "cpuburn"], "restart": restart,
            "class": "on-demand", "enabled": cpu_enabled,
            "cpu": {"ticks": 1}, "log": {"bytes": 512}},
        {"name": "seat", "argv": ["GOTABWM.ELF"], "restart": {"restart": "never"}, "class": "boot"},
    ]}
(share / "INIT/SERVICES.JSON").write_text(json.dumps(manifest(True, False)))
(share / "INIT/CPU.JSON").write_text(json.dumps(manifest(False, True)))
print("schema-v2 uncooperative memory manifest staged; CPU handoff staged")
PY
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
vgate_assert resource1 python <<'PY'
import json, os, re, shutil
from pathlib import Path
serial = Path(os.environ["VG_SER"]).read_text(errors="replace")
share = Path(os.environ["VG_SHARE"])
restart = {"restart": "always", "backoff_base_s": 1, "backoff_cap_s": 1,
    "max_restarts": 2, "window": 30}
def manifest(mem_enabled, cpu_enabled):
    return {"version": 2, "services": [
        {"name": "memuncoop", "argv": ["SVFIXMEM.ELF", "memhog"], "restart": restart,
            "requires": ["seat"], "class": "on-demand", "enabled": mem_enabled,
            "mem": {"pages": 768}, "log": {"bytes": 512}},
        {"name": "cpuuncoop", "argv": ["SVFIXCPU.ELF", "cpuburn"], "restart": restart,
            "class": "on-demand", "enabled": cpu_enabled,
            "cpu": {"ticks": 1}, "log": {"bytes": 512}},
        {"name": "seat", "argv": ["GOTABWM.ELF"], "restart": {"restart": "never"}, "class": "boot"},
    ]}
# Reset the next independent boot before any assertion can end this hook.
(share / "INIT/SERVICES.JSON").write_text(json.dumps(manifest(True, False)))
(share / "INIT/CPU.JSON").write_text(json.dumps(manifest(False, True)))

def service_chain(name, status):
    starts = list(re.finditer(r"svc: start name=" + name + r" pid=(\d+) t_ns=\d+", serial))
    exits = list(re.finditer(r"svc: exit name=" + name + r" status=(\d+) t_ns=\d+", serial))
    backoffs = list(re.finditer(r"svc: backoff name=" + name + r" k=(\d+) delay_s=\d+ t_ns=\d+", serial))
    failed = list(re.finditer(r"svc: failed name=" + name + r" reason=restart-limit t_ns=\d+", serial))
    assert len(starts) == 3, (name, "starts", len(starts))
    assert len(exits) == 3, (name, "exits", len(exits))
    assert [int(m[1]) for m in exits] == [status] * 3, (name, "statuses", [m[1] for m in exits])
    assert len(backoffs) == 2, (name, "budgeted restarts", len(backoffs))
    assert [int(m[1]) for m in backoffs] == [1, 2], (name, "restart ordinals")
    assert len(failed) == 1, (name, "restart exhaustion")
    for i in range(3):
        assert starts[i].start() < exits[i].start(), (name, "start/exit", i)
        if i < 2:
            assert exits[i].start() < backoffs[i].start() < starts[i+1].start(), (name, "restart ordering", i)
    assert exits[2].start() < failed[0].start(), (name, "final failure ordering")
    return starts, exits, backoffs, failed

mem_starts, mem_exits, mem_backoffs, mem_failed = service_chain("memuncoop", 140)
cpu_starts, cpu_exits, cpu_backoffs, cpu_failed = service_chain("cpuuncoop", 141)
mv = serial.index("vf: mv INIT/CPU.JSON -> INIT/SERVICES.JSON ok")
applied = serial.index("init: reload applied")
assert mem_failed[0].start() < mv < applied < cpu_starts[0].start(), "CPU service did not come from the post-memory reload"
assert serial.index("init: seated") < mem_exits[0].start(), "memory enforcement began before seating"
assert serial.count("init: reload applied") == 1, "reload count"
assert "init: reload refuse task-budget" not in serial, "handoff exceeded init's task budget"
assert len(re.findall(r"procs SVFIXMEM\.ELF exited status=140", serial)) == 3, "kernel memory reap reports"
assert len(re.findall(r"procs SVFIXCPU\.ELF exited status=141", serial)) == 3, "kernel CPU reap reports"
tag = os.environ["VG_TAG"]
suffix = os.environ.get("VIRELAI_GATE_SUFFIX", "")
for stem, service in (("SVFIXMEM", "memuncoop"), ("SVFIXCPU", "cpuuncoop")):
    tail_path = share / ("APPLOG/" + stem + ".TAIL")
    tail = tail_path.read_bytes()
    assert len(tail) == 512, (stem, "tail length", len(tail))
    assert tail.endswith(b"fill-end\n"), (stem, "tail does not retain the output end")
    assert b"fill-start" not in tail, (stem, "tail failed to drop the output prefix")
    assert b"fatal error" not in tail, (stem, "runtime failure text captured")
    assert b"completed without enforcement" not in tail, (stem, "workload outlived its ceiling")
    assert not (share / ("INIT/SVC-" + service + ".OUT")).exists(), (stem, "transient capture spool survived")
    assert re.search(r"procs: [^\n]*name=" + stem + r"\.ELF [^\n]*state=exited", serial), (stem, "exited row absent")
    shutil.copyfile(tail_path, Path("artifacts") / ("live-supervise-" + tag + "-" + stem.lower() + "-tail.bin" + suffix))
    tail_path.unlink()
    crash_path = share / ("CRASH/" + stem + ".TXT")
    if crash_path.exists():
        crash_path.unlink()
print("resource leg: memory 140 then live CPU handoff, 3 starts each, 2 restarts each, bounded tails")

PY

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
vgate_assert resource2 python <<'PY'
import json, os, re, shutil
from pathlib import Path
serial = Path(os.environ["VG_SER"]).read_text(errors="replace")
share = Path(os.environ["VG_SHARE"])
restart = {"restart": "always", "backoff_base_s": 1, "backoff_cap_s": 1,
    "max_restarts": 2, "window": 30}
def manifest(mem_enabled, cpu_enabled):
    return {"version": 2, "services": [
        {"name": "memuncoop", "argv": ["SVFIXMEM.ELF", "memhog"], "restart": restart,
            "requires": ["seat"], "class": "on-demand", "enabled": mem_enabled,
            "mem": {"pages": 768}, "log": {"bytes": 512}},
        {"name": "cpuuncoop", "argv": ["SVFIXCPU.ELF", "cpuburn"], "restart": restart,
            "class": "on-demand", "enabled": cpu_enabled,
            "cpu": {"ticks": 1}, "log": {"bytes": 512}},
        {"name": "seat", "argv": ["GOTABWM.ELF"], "restart": {"restart": "never"}, "class": "boot"},
    ]}
# Reset the next independent boot before any assertion can end this hook.
(share / "INIT/SERVICES.JSON").write_text(json.dumps(manifest(True, False)))
(share / "INIT/CPU.JSON").write_text(json.dumps(manifest(False, True)))

def service_chain(name, status):
    starts = list(re.finditer(r"svc: start name=" + name + r" pid=(\d+) t_ns=\d+", serial))
    exits = list(re.finditer(r"svc: exit name=" + name + r" status=(\d+) t_ns=\d+", serial))
    backoffs = list(re.finditer(r"svc: backoff name=" + name + r" k=(\d+) delay_s=\d+ t_ns=\d+", serial))
    failed = list(re.finditer(r"svc: failed name=" + name + r" reason=restart-limit t_ns=\d+", serial))
    assert len(starts) == 3, (name, "starts", len(starts))
    assert len(exits) == 3, (name, "exits", len(exits))
    assert [int(m[1]) for m in exits] == [status] * 3, (name, "statuses", [m[1] for m in exits])
    assert len(backoffs) == 2, (name, "budgeted restarts", len(backoffs))
    assert [int(m[1]) for m in backoffs] == [1, 2], (name, "restart ordinals")
    assert len(failed) == 1, (name, "restart exhaustion")
    for i in range(3):
        assert starts[i].start() < exits[i].start(), (name, "start/exit", i)
        if i < 2:
            assert exits[i].start() < backoffs[i].start() < starts[i+1].start(), (name, "restart ordering", i)
    assert exits[2].start() < failed[0].start(), (name, "final failure ordering")
    return starts, exits, backoffs, failed

mem_starts, mem_exits, mem_backoffs, mem_failed = service_chain("memuncoop", 140)
cpu_starts, cpu_exits, cpu_backoffs, cpu_failed = service_chain("cpuuncoop", 141)
mv = serial.index("vf: mv INIT/CPU.JSON -> INIT/SERVICES.JSON ok")
applied = serial.index("init: reload applied")
assert mem_failed[0].start() < mv < applied < cpu_starts[0].start(), "CPU service did not come from the post-memory reload"
assert serial.index("init: seated") < mem_exits[0].start(), "memory enforcement began before seating"
assert serial.count("init: reload applied") == 1, "reload count"
assert "init: reload refuse task-budget" not in serial, "handoff exceeded init's task budget"
assert len(re.findall(r"procs SVFIXMEM\.ELF exited status=140", serial)) == 3, "kernel memory reap reports"
assert len(re.findall(r"procs SVFIXCPU\.ELF exited status=141", serial)) == 3, "kernel CPU reap reports"
tag = os.environ["VG_TAG"]
suffix = os.environ.get("VIRELAI_GATE_SUFFIX", "")
for stem, service in (("SVFIXMEM", "memuncoop"), ("SVFIXCPU", "cpuuncoop")):
    tail_path = share / ("APPLOG/" + stem + ".TAIL")
    tail = tail_path.read_bytes()
    assert len(tail) == 512, (stem, "tail length", len(tail))
    assert tail.endswith(b"fill-end\n"), (stem, "tail does not retain the output end")
    assert b"fill-start" not in tail, (stem, "tail failed to drop the output prefix")
    assert b"fatal error" not in tail, (stem, "runtime failure text captured")
    assert b"completed without enforcement" not in tail, (stem, "workload outlived its ceiling")
    assert not (share / ("INIT/SVC-" + service + ".OUT")).exists(), (stem, "transient capture spool survived")
    assert re.search(r"procs: [^\n]*name=" + stem + r"\.ELF [^\n]*state=exited", serial), (stem, "exited row absent")
    shutil.copyfile(tail_path, Path("artifacts") / ("live-supervise-" + tag + "-" + stem.lower() + "-tail.bin" + suffix))
    tail_path.unlink()
    crash_path = share / ("CRASH/" + stem + ".TXT")
    if crash_path.exists():
        crash_path.unlink()
print("resource leg: memory 140 then live CPU handoff, 3 starts each, 2 restarts each, bounded tails")

PY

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
vgate_assert resource3 python <<'PY'
import json, os, re, shutil
from pathlib import Path
serial = Path(os.environ["VG_SER"]).read_text(errors="replace")
share = Path(os.environ["VG_SHARE"])
restart = {"restart": "always", "backoff_base_s": 1, "backoff_cap_s": 1,
    "max_restarts": 2, "window": 30}
def manifest(mem_enabled, cpu_enabled):
    return {"version": 2, "services": [
        {"name": "memuncoop", "argv": ["SVFIXMEM.ELF", "memhog"], "restart": restart,
            "requires": ["seat"], "class": "on-demand", "enabled": mem_enabled,
            "mem": {"pages": 768}, "log": {"bytes": 512}},
        {"name": "cpuuncoop", "argv": ["SVFIXCPU.ELF", "cpuburn"], "restart": restart,
            "class": "on-demand", "enabled": cpu_enabled,
            "cpu": {"ticks": 1}, "log": {"bytes": 512}},
        {"name": "seat", "argv": ["GOTABWM.ELF"], "restart": {"restart": "never"}, "class": "boot"},
    ]}
# Reset the next independent boot before any assertion can end this hook.
(share / "INIT/SERVICES.JSON").write_text(json.dumps(manifest(True, False)))
(share / "INIT/CPU.JSON").write_text(json.dumps(manifest(False, True)))

def service_chain(name, status):
    starts = list(re.finditer(r"svc: start name=" + name + r" pid=(\d+) t_ns=\d+", serial))
    exits = list(re.finditer(r"svc: exit name=" + name + r" status=(\d+) t_ns=\d+", serial))
    backoffs = list(re.finditer(r"svc: backoff name=" + name + r" k=(\d+) delay_s=\d+ t_ns=\d+", serial))
    failed = list(re.finditer(r"svc: failed name=" + name + r" reason=restart-limit t_ns=\d+", serial))
    assert len(starts) == 3, (name, "starts", len(starts))
    assert len(exits) == 3, (name, "exits", len(exits))
    assert [int(m[1]) for m in exits] == [status] * 3, (name, "statuses", [m[1] for m in exits])
    assert len(backoffs) == 2, (name, "budgeted restarts", len(backoffs))
    assert [int(m[1]) for m in backoffs] == [1, 2], (name, "restart ordinals")
    assert len(failed) == 1, (name, "restart exhaustion")
    for i in range(3):
        assert starts[i].start() < exits[i].start(), (name, "start/exit", i)
        if i < 2:
            assert exits[i].start() < backoffs[i].start() < starts[i+1].start(), (name, "restart ordering", i)
    assert exits[2].start() < failed[0].start(), (name, "final failure ordering")
    return starts, exits, backoffs, failed

mem_starts, mem_exits, mem_backoffs, mem_failed = service_chain("memuncoop", 140)
cpu_starts, cpu_exits, cpu_backoffs, cpu_failed = service_chain("cpuuncoop", 141)
mv = serial.index("vf: mv INIT/CPU.JSON -> INIT/SERVICES.JSON ok")
applied = serial.index("init: reload applied")
assert mem_failed[0].start() < mv < applied < cpu_starts[0].start(), "CPU service did not come from the post-memory reload"
assert serial.index("init: seated") < mem_exits[0].start(), "memory enforcement began before seating"
assert serial.count("init: reload applied") == 1, "reload count"
assert "init: reload refuse task-budget" not in serial, "handoff exceeded init's task budget"
assert len(re.findall(r"procs SVFIXMEM\.ELF exited status=140", serial)) == 3, "kernel memory reap reports"
assert len(re.findall(r"procs SVFIXCPU\.ELF exited status=141", serial)) == 3, "kernel CPU reap reports"
tag = os.environ["VG_TAG"]
suffix = os.environ.get("VIRELAI_GATE_SUFFIX", "")
for stem, service in (("SVFIXMEM", "memuncoop"), ("SVFIXCPU", "cpuuncoop")):
    tail_path = share / ("APPLOG/" + stem + ".TAIL")
    tail = tail_path.read_bytes()
    assert len(tail) == 512, (stem, "tail length", len(tail))
    assert tail.endswith(b"fill-end\n"), (stem, "tail does not retain the output end")
    assert b"fill-start" not in tail, (stem, "tail failed to drop the output prefix")
    assert b"fatal error" not in tail, (stem, "runtime failure text captured")
    assert b"completed without enforcement" not in tail, (stem, "workload outlived its ceiling")
    assert not (share / ("INIT/SVC-" + service + ".OUT")).exists(), (stem, "transient capture spool survived")
    assert re.search(r"procs: [^\n]*name=" + stem + r"\.ELF [^\n]*state=exited", serial), (stem, "exited row absent")
    shutil.copyfile(tail_path, Path("artifacts") / ("live-supervise-" + tag + "-" + stem.lower() + "-tail.bin" + suffix))
    tail_path.unlink()
    crash_path = share / ("CRASH/" + stem + ".TXT")
    if crash_path.exists():
        crash_path.unlink()
print("resource leg: memory 140 then live CPU handoff, 3 starts each, 2 restarts each, bounded tails")

PY
# M225a (#4109): measure each shipped network service alone. The boot starts
# seat-only, captures the quiet resources baseline, then reloads exactly one
# service into the live manifest. The post-listen resources read happens
# BEFORE GOTOP.ELF is exec'd, so the task/table delta belongs to the service;
# GOTOP's rows are the sys_procs v2 resident-memory evidence.
vgate_assert resource3 python <<'PY'
import json, os
from pathlib import Path
share = Path(os.environ["VG_SHARE"])
(share / "SETTINGS.TXT").write_text("#v2\nwm=gotabwm\ninit=on\n")
(share / "SESSION.TABS").write_bytes(bytes([2, 0, 0, 1, 0, 0]))
(share / "INIT").mkdir(exist_ok=True)
(share / "FLINT/streams").mkdir(parents=True, exist_ok=True)
restart = {"restart": "on-failure", "backoff_base_s": 2, "backoff_cap_s": 16,
    "max_restarts": 32, "window": 300}
seat = {"name": "seat", "argv": ["GOTABWM.ELF"], "restart": {"restart": "never"}, "class": "boot"}
def service_rows(binary):
    if binary == "GOHTTPD.ELF":
        return {"name": "httpd", "argv": [binary], "restart": restart,
            "requires": ["seat"], "class": "on-demand", "enabled": True,
            "caps": ["file", "net"]}
    return {"name": "flintd", "argv": [binary, "--advertise=flint"], "restart": restart,
        "requires": ["seat"], "class": "on-demand", "enabled": True,
        "caps": ["file", "net", "net-mdns"]}
(share / "INIT/SERVICES.JSON").write_text(json.dumps({"version": 1, "services": [seat]}))
(share / "INIT/HTTPD.JSON").write_text(json.dumps({"version": 1, "services": [seat, service_rows("GOHTTPD.ELF")]}))
(share / "INIT/FLINTD.JSON").write_text(json.dumps({"version": 1, "services": [seat, service_rows("FLINTD.ELF")]}))
overbudget = service_rows("GOHTTPD.ELF")
overbudget["mem"] = {"pages": 130000}
(share / "INIT/HTTPD-OVERBUDGET.JSON").write_text(json.dumps({"version": 2, "services": [seat, overbudget]}))
print("measurement manifests staged: seat-only baseline, single-service reloads, numeric refusal")
PY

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
vgate_assert measure-http python <<'PY'
import json, os, re
from pathlib import Path
serial = Path(os.environ["VG_SER"]).read_text(errors="replace")
tasks = [int(x) for x in re.findall(r"resources: tasks=(\d+)/64 zombies=\d+", serial)]
tables = [int(x) for x in re.findall(r"resources: tables=(\d+)/512", serial)]
assert len(tasks) >= 2 and len(tables) >= 2, ("resources samples", tasks, tables)
base_tasks, live_tasks = tasks[0], tasks[1]
base_tables, live_tables = tables[0], tables[1]
row = re.search(r"top: row pid=\d+ name=GOHTTPD\.ELF state=running cpu=\d+ cpux10=\d+ mem=(\d+)", serial)
assert row, "GOHTTPD.ELF sys_procs v2 row absent"
mem_bytes = int(row.group(1))
mem_pages = (mem_bytes + 4095) // 4096
thread_rows = len(re.findall(r"(?m)^  GOHTTPD\.ELF\s+saves=", serial))
task_cost = 1 + thread_rows
pool_delta = live_tasks - base_tasks
table_cost = live_tables - base_tables
assert task_cost == 4, ("httpd service tasks", task_cost, thread_rows)
assert task_cost == pool_delta, ("httpd task accounting", task_cost, pool_delta)
assert 680 <= mem_pages <= 755, ("httpd resident pages outside pinned tolerance", mem_pages)
admission_mem_pages = mem_pages + (task_cost - 1) * 48
assert admission_mem_pages <= 899, ("httpd admission memory cost", admission_mem_pages)
assert 24 <= table_cost <= 31, ("httpd table delta", table_cost, tables)
pages_row = re.search(r"pages: armed=1 total=0x([0-9a-f]+) free=0x([0-9a-f]+) excluded=0x([0-9a-f]+)", serial)
assert pages_row, "allocator pages row absent"
total_pages, excluded_pages = int(pages_row.group(1), 16), int(pages_row.group(3), 16)
assert total_pages == 0x1febf, ("512 MiB pooled denominator", hex(total_pages))
assert 0 < excluded_pages <= 8192, ("kernel exclusion reserve", excluded_pages)

def ceil_page(n):
    return (n + 4095) // 4096

def static_elf_memory_pages(path):
    with path.open("rb") as f:
        head = f.read(16384)
    assert len(head) >= 64 and head[:4] == b"\x7fELF" and head[4] == 2 and head[5] == 1, \
        "GOTABWM.ELF is not the expected ELF64 little-endian image"
    u16 = lambda off: int.from_bytes(head[off:off + 2], "little")
    u32 = lambda off: int.from_bytes(head[off:off + 4], "little")
    u64 = lambda off: int.from_bytes(head[off:off + 8], "little")
    assert u16(18) == 0xb7, "GOTABWM.ELF is not AArch64"
    phoff = u64(32)
    phentsize, phnum = u16(54), u16(56)
    assert phentsize == 56 and phnum > 0 and phoff + phentsize * phnum <= len(head), \
        "GOTABWM.ELF program header table is outside the admission window"
    loads = []
    for i in range(phnum):
        rec = phoff + i * phentsize
        typ = u32(rec)
        assert typ != 3, "GOTABWM.ELF is not a static image"
        if typ == 1:
            loads.append((u64(rec + 16), u64(rec + 32), u64(rec + 40)))
    assert 0 < len(loads) <= 3, "GOTABWM.ELF PT_LOAD count is outside the loader bound"
    gap = loads[0][0] != 0x400000 or any(
        cur[0] != prev[0] + prev[2] for prev, cur in zip(loads, loads[1:]))
    memory_pages = 0
    for i, (vaddr, filesz, memsz) in enumerate(loads):
        assert filesz <= memsz, "GOTABWM.ELF PT_LOAD memory span is smaller than its file span"
        span = ceil_page(memsz)
        if gap and i == len(loads) - 1:
            block = ((memsz + 7) // 8) * 8
            span = max(span, ceil_page(block + 4096))
        memory_pages += span
    return memory_pages

def go_memory_pages(gomaxprocs):
    return 1462 + (gomaxprocs + 1) * 48

seat_image_pages = static_elf_memory_pages(Path(os.environ["VG_SHARE"]) / "GOTABWM.ELF")
default_memory = go_memory_pages(2)
used_want = go_memory_pages(1) + 2 * default_memory + seat_image_pages
declared_pages = 130000 + (130000 - 4096 + 508) // 509
needed_want = 755 + 3 * 48 + declared_pages
memory_limit = total_pages - 8192 - 9 * default_memory
available_want = memory_limit - used_want
refusals = re.findall(r"init: reload refuse task-budget memory-pages used=(\d+) needed=(\d+) available=(\d+)(?:\r?\n|$)", serial)
assert len(refusals) == 1, ("numeric refusal count", len(refusals))
refusal_got = tuple(int(x) for x in refusals[0])
refusal_want = (used_want, needed_want, available_want)
assert refusal_got == refusal_want, \
    ("numeric refusal arithmetic", refusal_got, refusal_want, "seat_image_pages", seat_image_pages)
print("numeric refusal exact: seat_image_pages=%d used=%d needed=%d available=%d" %
    (seat_image_pages, used_want, needed_want, available_want))
suffix = os.environ.get("VIRELAI_GATE_SUFFIX", "")
report = ("service=GOHTTPD.ELF tasks=%d thread_rows=%d resident_pages=%d admission_memory_pages=%d mem_bytes=%d table_pages=%d "
    "task_pool_delta=%d base_tasks=%d live_tasks=%d base_tables=%d live_tables=%d excluded_pages=%d\n" %
    (task_cost, thread_rows, mem_pages, admission_mem_pages, mem_bytes, table_cost, pool_delta, base_tasks, live_tasks, base_tables, live_tables, excluded_pages))
Path("artifacts", "live-supervise-measure-httpd" + suffix + ".txt").write_text(report)
print(report, end="")
starts = re.findall(r"svc: start name=httpd ", serial)
assert len(starts) == 1, ("over-budget reload spawned or restarted httpd", len(starts))
# Reset the share for the FLINTD-only boot before any later assertion can fail.
share = Path(os.environ["VG_SHARE"])
m = json.loads((share / "INIT/SERVICES.JSON").read_text())
m["services"] = [row for row in m["services"] if row["name"] == "seat"]
(share / "INIT/SERVICES.JSON").write_text(json.dumps(m))
(share / "SESSION.TABS").write_bytes(bytes([2, 0, 0, 1, 0, 0]))
for rel in ("CRASH/GOHTTPD.TXT", "CRASH/FLINTD.TXT", "WINDOWS.SAV"):
    (share / rel).unlink(missing_ok=True)
PY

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
vgate_assert measure-flint python <<'PY'
import os, re
from pathlib import Path
serial = Path(os.environ["VG_SER"]).read_text(errors="replace")
tasks = [int(x) for x in re.findall(r"resources: tasks=(\d+)/64 zombies=\d+", serial)]
tables = [int(x) for x in re.findall(r"resources: tables=(\d+)/512", serial)]
assert len(tasks) >= 2 and len(tables) >= 2, ("resources samples", tasks, tables)
base_tasks, live_tasks = tasks[0], tasks[1]
base_tables, live_tables = tables[0], tables[1]
row = re.search(r"top: row pid=\d+ name=FLINTD\.ELF state=running cpu=\d+ cpux10=\d+ mem=(\d+)", serial)
assert row, "FLINTD.ELF sys_procs v2 row absent"
mem_bytes = int(row.group(1))
mem_pages = (mem_bytes + 4095) // 4096
thread_rows = len(re.findall(r"(?m)^  FLINTD\.ELF\s+saves=", serial))
task_cost = 1 + thread_rows
pool_delta = live_tasks - base_tasks
table_cost = live_tables - base_tables
assert task_cost == 4, ("flintd service tasks", task_cost, thread_rows)
assert task_cost == pool_delta, ("flintd task accounting", task_cost, pool_delta)
assert 896 <= mem_pages <= 995, ("flintd resident pages outside pinned tolerance", mem_pages)
admission_mem_pages = mem_pages + (task_cost - 1) * 48
assert admission_mem_pages <= 1139, ("flintd admission memory cost", admission_mem_pages)
assert 24 <= table_cost <= 32, ("flintd table delta", table_cost, tables)
pages_row = re.search(r"pages: armed=1 total=0x([0-9a-f]+) free=0x([0-9a-f]+) excluded=0x([0-9a-f]+)", serial)
assert pages_row, "allocator pages row absent"
total_pages, excluded_pages = int(pages_row.group(1), 16), int(pages_row.group(3), 16)
assert total_pages == 0x1febf, ("512 MiB pooled denominator", hex(total_pages))
assert 0 < excluded_pages <= 8192, ("kernel exclusion reserve", excluded_pages)
suffix = os.environ.get("VIRELAI_GATE_SUFFIX", "")
report = ("service=FLINTD.ELF tasks=%d thread_rows=%d resident_pages=%d admission_memory_pages=%d mem_bytes=%d table_pages=%d "
    "task_pool_delta=%d base_tasks=%d live_tasks=%d base_tables=%d live_tables=%d excluded_pages=%d\n" %
    (task_cost, thread_rows, mem_pages, admission_mem_pages, mem_bytes, table_cost, pool_delta, base_tasks, live_tasks, base_tables, live_tables, excluded_pages))
Path("artifacts", "live-supervise-measure-flintd" + suffix + ".txt").write_text(report)
print(report, end="")
PY
