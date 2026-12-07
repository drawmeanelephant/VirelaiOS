# live-secrets.spec -- M50 TS5 class-B gate (issue #1139, ADR 0024 D8/D10),
# retargeted to GOSH by M68b (#1450).
#
# The secret store live on one share: the monitor and GOSH list key NAMEs
# only, SECRETS.TXT is denied at both file seams, and values never reach
# serial. M223d (#4101) extends the same share to the measured census at
# the 24-row bound: GOSH's filtered list crosses the paged slot-70 read,
# the rows load again on a second boot, a 25th direct provision refuses
# ENOSPC without eviction, and a stale generation refuses rotation by name.

vgate_name live-secrets "#1139 TS5 + #4101 M223d: secrets store — census, paging, reboot persistence, cap/stale-generation refusals, values never logged"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

# The EL1h monitor session: prove the direct-consumer seam first (`vf cat`
# is denied even for uid_system + CAP_FS_ANY), then the monitor `secrets`
# name listing, then hand the console to GOSH (serial front-end) for the EL0
# file-ABI + sys_secret_get session.
vgate_file script.txt <<'EOF'
secrets
vf cat SECRETS.TXT
exec GOSH.ELF serial
EOF

# Reboot persistence plus the mutation refusals. The probe is the only exec
# in this script and the run ends on output only that probe prints.
vgate_file script-probe.txt <<'EOF'
secrets
exec -u0 GOKEY.ELF bound-probe
EOF

vgate_setup_python <<'PY'
import os, shutil, sys
rd = os.environ["RUN_DIR"]
share = os.environ.get("VG_SHARE") or os.path.join(rd, "share")
src = os.path.join(".build", "go", "GOSH.ELF")
if not os.path.exists(src):
    sys.exit("GOSH.ELF missing (expected " + src + ") - build it first: "
             "bash tools/go/build-gosh.sh")
shutil.copy(src, os.path.join(share, "GOSH.ELF"))
print("staged GOSH.ELF (%d bytes) into share" % os.path.getsize(src))
PY

# Build the tiny mutation probe. The two attempt values are reconstructed
# from XOR byte arrays at runtime: neither the spec nor the probe ELF carries
# them as plaintext, while the gate still proves the redacted syscall path
# never echoes them. Seeded row values are generated independently below and
# never enter the probe at all.
vgate_setup_python <<'PY'
import hashlib, os, shutil, subprocess, sys
from pathlib import Path
run = Path(os.environ["RUN_DIR"])
share = Path(os.environ.get("VG_SHARE") or run / "share")
repo = Path.cwd()
fork = repo.parent / "go-virelai"
if not (fork / "bin/go").exists():
    sys.exit("missing GOOS=virelai fork toolchain at %s" % (fork / "bin/go"))

def value(label):
    return hashlib.sha256(("m223d-keychain-" + label).encode("utf-8")).hexdigest()

def xor_bytes(text):
    return ",".join(str(b ^ 0x5a) for b in text.encode("utf-8"))

cap_value = value("cap-overflow-attempt")
rotate_value = value("rotate-replacement-attempt")
gopath = run / "gopath-keyprobe"
pkg = gopath / "src" / "keyprobe"
pkg.mkdir(parents=True, exist_ok=True)
os.symlink(repo / "user/go", gopath / "src" / "virelai")
source = r'''package main

import "virelai/vi"

func reveal(e []byte) string {
	o := make([]byte, len(e))
	for i, c := range e { o[i] = c ^ 0x5a }
	return string(o)
}
func capValue() string { return reveal([]byte{@CAP_BYTES@}) }
func rotateValue() string { return reveal([]byte{@ROTATE_BYTES@}) }
func hasArg(s string) bool { for _, a := range vi.Args() { if a == s { return true } }; return false }
func result(tag string, rc int64) {
	vi.ConsoleLine("keyprobe: " + tag + " rc=" + vi.ErrnoName(rc) + ":" + vi.Itoa64(rc))
}

func main() {
	if hasArg("bound-probe") {
		result("cap", vi.SecretSet("cap-overflow\t0\t"+capValue()))
		result("rotate", vi.SecretRotateAsk(1, "rotate-target\t0\t"+rotateValue()))
		vi.ConsoleLine("keyprobe: done")
		return
	}
	vi.ConsoleLine("keyprobe: bad-mode")
}
'''
source = source.replace("@CAP_BYTES@", xor_bytes(cap_value))
source = source.replace("@ROTATE_BYTES@", xor_bytes(rotate_value))
(pkg / "main.go").write_text(source)
env = os.environ.copy()
env.update({
    "GOROOT": str(fork), "PATH": str(fork / "bin") + os.pathsep + env.get("PATH", ""),
    "GOTOOLCHAIN": "local", "GO111MODULE": "off", "GOFLAGS": "",
    "GOPATH": str(gopath), "CGO_ENABLED": "0", "GOOS": "virelai", "GOARCH": "arm64",
})
subprocess.check_call([str(fork / "bin/go"), "build", "-o", str(run / "GOKEY.ELF"), "-ldflags", "-s -w", "keyprobe"], env=env)
blob = (run / "GOKEY.ELF").read_bytes()
for canary in (cap_value.encode("utf-8"), rotate_value.encode("utf-8")):
    if canary in blob:
        sys.exit("probe binary embeds an attempt value as plaintext")
shutil.copy(run / "GOKEY.ELF", share / "GOKEY.ELF")
print("built and staged GOKEY.ELF; attempt values are runtime-constructed")
PY

vgate_setup_python <<'PY'
import hashlib, os
rd = os.environ["RUN_DIR"]
share = os.environ.get("VG_SHARE") or os.path.join(rd, "share")

def value(label):
    return hashlib.sha256(("m223d-keychain-" + label).encode("utf-8")).hexdigest()

# Host-seeded secret store. The first three rows keep the pinned TS5 values
# and bindings; the M223d census then carries the six session rows plus the
# six in-tree consumer rows named by ADR 0024. rotate-target is the explicit
# generation-2 row the stale-holder leg refuses, and census-fill-* complete
# exactly 24 valid rows so the next direct provision is bound-plus-one.
agent_hmac = value("agent-hmac")
rows = [
    ("netkey", 1000, "TS5-TOPSECRET-VALUE", "", None),
    ("goshkey", 1000, "GOSH-BOUND-SECRET", "GOSH.ELF", None),
    ("hostkey", 1000, "HOST-BOUND-SECRET", "GOSSHD.ELF", None),
    ("vsock-ctl", 0, value("vsock-ctl"), "", None),
    ("os-update", 1000, value("os-update"), "GOUPD.ELF", None),
    ("agent-hmac", 2000, agent_hmac, "AGENTD.ELF", None),
    ("agent-hmac", 1000, agent_hmac, "GOTOP.ELF", None),
    ("assist-hmac", 1000, value("assist-hmac"), "GOASSIST.ELF,GOTOP.ELF", None),
    ("host-int", 1000, value("host-int"), "GOTABWM.ELF", None),
    ("net-hmac", 1000, value("net-hmac"), "GOSH.ELF", None),
    ("flint-remote", 1000, value("flint-remote"), "FLINT.ELF,STORE.ELF", None),
    ("agent-sign", 1000, value("agent-sign"), "FLINT.ELF", None),
    ("httpd-admin", 1000, value("httpd-admin"), "", None),
    ("mail-desk", 1000, value("mail-desk"), "GOMAIL.ELF", None),
    ("irc-desk", 1000, value("irc-desk"), "GOIRC.ELF", None),
    ("rotate-target", 0, value("rotate-target"), "", 2),
]
rows += [
    ("census-fill-%02d" % i, 1000, value("census-fill-%02d" % i), "", None)
    for i in range(1, 9)
]
if len(rows) != 24:
    raise SystemExit("M223d census construction must carry exactly 24 rows")
lines = ["#v1"]
for key, uid, val, apps, generation in rows:
    fields = [key, str(uid), val]
    if apps or generation is not None:
        fields.append(apps)
    if generation is not None:
        fields.append(str(generation))
    lines.append("\t".join(fields))
open(os.path.join(share, "SECRETS.TXT"), "w").write("\n".join(lines) + "\n")
# The app binding is only honest while the metadata is operator-owned:
# OWNERS.TXT pins GOSH.ELF to uid_system (EL0 cannot author that row, and
# OWNERS.TXT itself is self-protected by construction).
open(os.path.join(share, "OWNERS.TXT"), "w").write(
    "#v1\n"
    "GOSH.ELF\t644\t0\t-\n"
)
# The EL0 shell session; CR (0x0d) submits on this seam.
open(os.path.join(rd, "edit.bin"), "wb").write(
    b"secrets\r"
    b"cat < SECRETS.TXT\r"
    b"echo ts5-done\r"
)
print("seeded 24-row M223d keychain census")
PY

vgate_run 01 -- --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/edit.bin' \
    --script2-after 'gosh: attached' \
    --script-expect 'ts5-done' \
    --script-expect-tail 16 \
    --timeout 90

# The key NAME is listable at BOTH seams: the EL1h monitor `secrets` command
# and the EL0 shell `secrets` builtin (via sys_secret_get).
vgate_assert 01 serial-contains 'secrets:'
vgate_assert 01 serial-count '  netkey' 2
# M97g (#2083) app binding: `goshkey` (bound to GOSH.ELF, image pinned
# uid_system) lists at BOTH seams; `hostkey` (bound to GOSSHD.ELF) lists at
# the monitor but is refused to GOSH — a plain app gets only its own keys.
vgate_assert 01 serial-count '  goshkey' 2
vgate_assert 01 serial-count '  hostkey' 1
# Direct-consumer seam: the monitor's own secret read is denied (the class
# holds by construction, so even with no OWNERS.TXT entry the file is denied).
vgate_assert 01 serial-contains 'vf cat: SECRETS.TXT: permission denied'
# EL0 file ABI: the only in-guest reader is sys_secret_get; cat is denied.
vgate_assert 01 serial-contains 'gosh: cannot open SECRETS.TXT: EACCES'
vgate_assert 01 serial-contains 'ts5-done'
# Never-logged contract: the known VALUE never reaches the serial transcript,
# while its NAME (above) does. Names travel; values do not.
vgate_assert 01 serial-absent 'TS5-TOPSECRET-VALUE'
vgate_assert 01 serial-absent 'GOSH-BOUND-SECRET'
vgate_assert 01 serial-absent 'HOST-BOUND-SECRET'
vgate_assert 01 serial-absent '\[EXC\]'
vgate_assert 01 serial-absent '[EXC] parking:'

# Exact census evidence. The monitor list is the full 24-row file order; the
# GOSH list is exactly the twelve rows visible to uid_user through GOSH.ELF.
# Twelve visible rows cross the eight-record page boundary in SecretList, so
# order and filtering are pinned across the multi-call read rather than by a
# one-page smoke test. The value scan reads the host share and never prints a
# value, even in a failure message.
vgate_assert 01 python <<'PY'
import hashlib, os, sys

def value(label):
    return hashlib.sha256(("m223d-keychain-" + label).encode("utf-8")).hexdigest()

monitor_want = [
    "netkey", "goshkey", "hostkey",
    "vsock-ctl", "os-update", "agent-hmac", "agent-hmac", "assist-hmac", "host-int",
    "net-hmac", "flint-remote", "agent-sign", "httpd-admin", "mail-desk", "irc-desk",
    "rotate-target",
] + ["census-fill-%02d" % i for i in range(1, 9)]
gosh_want = [
    "netkey", "goshkey", "net-hmac", "httpd-admin",
] + ["census-fill-%02d" % i for i in range(1, 9)]
serial = open(os.environ["VG_SER"], errors="replace").read()
lines = serial.replace("\r\n", "\n").replace("\r", "\n").split("\n")

def rows_after(marker):
    try:
        start = lines.index(marker) + 1
    except ValueError:
        sys.exit("missing marker " + marker)
    got = []
    for line in lines[start:]:
        if not line.startswith("  "):
            break
        got.append(line[2:])
    return got

monitor_got = rows_after("secrets:")
gosh_got = rows_after("gosh: line secrets")
if monitor_got != monitor_want:
    sys.exit("monitor census mismatch: got " + repr(monitor_got))
if gosh_got != gosh_want:
    sys.exit("gosh visible census mismatch: got " + repr(gosh_got))
values = []
with open(os.path.join(os.environ["VG_SHARE"], "SECRETS.TXT"), errors="replace") as f:
    for line in f:
        if line.startswith("#"):
            continue
        fields = line.rstrip("\n").split("\t")
        if len(fields) >= 3:
            values.append(fields[2])
values += [value("cap-overflow-attempt"), value("rotate-replacement-attempt")]
for secret in set(values):
    if secret and secret in serial:
        sys.exit("a secret value reached the serial transcript")
print("run-01 exact census: monitor=24 gosh=12 multi-page; no value in serial")
PY

# The host share still holds the seeded value untouched after the read-only
# first boot (no guest write path has run yet).
vgate_assert 01 python <<'PY'
import os, sys
p = os.path.join(os.environ["VG_SHARE"], "SECRETS.TXT")
try:
    body = open(p, errors="replace").read()
except OSError:
    sys.exit("FAIL: SECRETS.TXT missing from the host share")
if "netkey\t1000\tTS5-TOPSECRET-VALUE" not in body:
    sys.exit("FAIL: seeded SECRETS.TXT entry was modified")
print("secrets host inspection ok")
PY

# Second cold boot of the same armed share: the store is the share, so the
# monitor census reappearing is the reboot-persistence evidence. The uid-0
# probe then attempts bound-plus-one direct provisioning and a generation-1
# rotation against the generation-2 row. Both must be named refusals.
vgate_run 02 -- --script '$RUN_DIR/script-probe.txt' \
    --script-expect 'keyprobe: done' \
    --timeout 90

vgate_assert 02 serial-contains 'secrets:'
vgate_assert 02 serial-contains 'keyprobe: cap rc=ENOSPC:'
vgate_assert 02 serial-contains 'keyprobe: rotate rc=EAGAIN:'
vgate_assert 02 serial-contains 'keyprobe: done'
vgate_assert 02 serial-absent 'keyprobe: bad-mode'
vgate_assert 02 serial-absent '\[EXC\]'
vgate_assert 02 serial-absent '[EXC] parking:'

# The post-mutation host inspection is deliberately name/metadata-only in its
# output: the original 24 (key,uid) rows are intact, the 25th row is absent,
# and rotate-target still carries generation 2 with its seeded value. That is
# the no-eviction half of the ENOSPC contract and the no-write half of EAGAIN.
vgate_assert 02 python <<'PY'
import hashlib, os, sys
from collections import Counter

def value(label):
    return hashlib.sha256(("m223d-keychain-" + label).encode("utf-8")).hexdigest()

monitor_want = [
    "netkey", "goshkey", "hostkey",
    "vsock-ctl", "os-update", "agent-hmac", "agent-hmac", "assist-hmac", "host-int",
    "net-hmac", "flint-remote", "agent-sign", "httpd-admin", "mail-desk", "irc-desk",
    "rotate-target",
] + ["census-fill-%02d" % i for i in range(1, 9)]
serial = open(os.environ["VG_SER"], errors="replace").read()
lines = serial.replace("\r\n", "\n").replace("\r", "\n").split("\n")
try:
    start = lines.index("secrets:") + 1
except ValueError:
    sys.exit("missing reboot monitor census")
monitor_got = []
for line in lines[start:]:
    if not line.startswith("  "):
        break
    monitor_got.append(line[2:])
if monitor_got != monitor_want:
    sys.exit("reboot monitor census mismatch: got " + repr(monitor_got))

path = os.path.join(os.environ["VG_SHARE"], "SECRETS.TXT")
rows = []
with open(path, errors="replace") as f:
    for line in f:
        if line.startswith("#"):
            continue
        fields = line.rstrip("\n").split("\t")
        if len(fields) >= 3:
            rows.append(fields)
if len(rows) != 24:
    sys.exit("host keychain row count changed: " + str(len(rows)))
if any(row[0] == "cap-overflow" for row in rows):
    sys.exit("bound-plus-one row reached the host keychain")
want_pairs = Counter((name, "1000") for name in monitor_want)
want_pairs[("vsock-ctl", "1000")] -= 1
want_pairs[("rotate-target", "1000")] -= 1
want_pairs[("vsock-ctl", "0")] += 1
want_pairs[("rotate-target", "0")] += 1
want_pairs[("agent-hmac", "1000")] -= 1
want_pairs[("agent-hmac", "2000")] += 1
got_pairs = Counter((row[0], row[1]) for row in rows)
if got_pairs != want_pairs:
    sys.exit("host keychain rows changed after the refused mutations")
rotate = [row for row in rows if row[0] == "rotate-target" and row[1] == "0"]
if len(rotate) != 1 or len(rotate[0]) < 5 or rotate[0][4] != "2" or rotate[0][2] != value("rotate-target"):
    sys.exit("stale rotation changed the generation-2 row")
values = [row[2] for row in rows]
values += [value("cap-overflow-attempt"), value("rotate-replacement-attempt")]
for secret in set(values):
    if secret and secret in serial:
        sys.exit("a secret value reached the serial transcript")
print("run-02 reboot census persisted; ENOSPC/EAGAIN left all 24 rows intact; no value in serial")
PY
