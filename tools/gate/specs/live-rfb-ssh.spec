# live-rfb-ssh.spec -- M220c (#4047, ADR 0045): authenticated RFB over SSH.
# The seat terminates SSH on 2223; the runner's SSH client pins the host key,
# authenticates with an authorized client key, opens direct-tcpip to the exact
# logical virelai-rfb:5900 target, and pipes that channel to the independent
# rfbprobe stdin/stdout harness. Run 01 is input-armed pixels+input and also
# SYNs bare 5900, which must never complete. Runs 02-04 are the bad-key, wrong-target,
# and view-only negatives. No private seed may appear in serial/runner output.
# Prereqs: .build/go/{GOTABWM.ELF,GOCALC.ELF,rfbprobe}.
# exec-order: assert-proven -- script2 waits for the seat's own window focus,
# and every leg ends on a marker only the seat endpoint/session can print.

vgate_name live-rfb-ssh "M220c: authenticated end-to-end RFB over SSH direct-tcpip, with key/target/view-only negatives"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script-armed.txt <<'EOF2'
net ip 10.0.0.1
net arp 10.0.0.2
set GOMAXPROCS=1
exec GOTABWM.ELF --rfb-ssh --input
EOF2

vgate_file script-view.txt <<'EOF2'
net ip 10.0.0.1
net arp 10.0.0.2
set GOMAXPROCS=1
exec GOTABWM.ELF --rfb-ssh
EOF2

vgate_file script2.txt <<'EOF2'
dui focus 0
exec GOCALC.ELF
EOF2

vgate_file rfbsshcheck.py <<'EOF2'
import os, sys

HOST_SEED = "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60"
GOOD_SEED = "4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb"
BAD_SEED = "c5aa8df43f9f837bedb7442f31dcb7b166d38535076f094b85ce3a2e0b4458f7"

def scan_key_leaks(tag):
    run = os.environ["RUN_DIR"]
    out = open(os.path.join(run, "run-" + tag + ".out"), errors="replace").read()
    ser = open(os.environ["VG_SER"], errors="replace").read()
    for seed in (HOST_SEED, GOOD_SEED, BAD_SEED):
        if seed in out or seed in ser:
            sys.exit("FAIL: private Ed25519 seed material appears in runner or serial output")
EOF2

vgate_setup_python <<'PY'
import os, shutil, subprocess, sys
run = os.environ["RUN_DIR"]
share = os.environ.get("VG_SHARE") or os.path.join(run, "share")
subprocess.run(["bash", "tools/go/rfbprobe/build.sh"], check=True)
for name, cmd in (("GOTABWM.ELF", "bash tools/go/build-gotabwm.sh"),
                  ("GOCALC.ELF", "bash tools/go/build-gocalc.sh")):
    src = os.path.join(".build", "go", name)
    if not os.path.isfile(src):
        sys.exit(name + " missing: " + cmd)
    shutil.copy(src, os.path.join(share, name))
# Disable autostart, then explicitly exec the opt-in seat from the monitor.
with open(os.path.join(share, "SETTINGS.TXT"), "w") as f:
    f.write("#v2\nwm=none\n")
# RFC 8032 §7.1 TEST 1 is the pinned seat host key. It is app-bound to the
# exactly owned GOTABWM.ELF image; TEST 2 is the authorized client key.
with open(os.path.join(share, "SECRETS.TXT"), "w") as f:
    f.write("#v1\n"
            "seat-rfb-host-ed25519\t1000\t9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60\tGOTABWM.ELF\n")
with open(os.path.join(share, "OWNERS.TXT"), "w") as f:
    f.write("#v1\n"
            "GOTABWM.ELF\t644\t0\t-\n"
            "GOCALC.ELF\t644\t0\t-\n")
os.makedirs(os.path.join(share, "SSH"), exist_ok=True)
with open(os.path.join(share, "SSH", "AUTHORIZED_KEYS"), "w") as f:
    f.write("#v1\n"
            "alice\tssh-ed25519\t3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c\n")
# The runner reads client seeds by path so argv and logs carry no key bytes.
with open(os.path.join(run, "ssh-user-good.key"), "w") as f:
    f.write("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb\n")
with open(os.path.join(run, "ssh-user-bad.key"), "w") as f:
    f.write("c5aa8df43f9f837bedb7442f31dcb7b166d38535076f094b85ce3a2e0b4458f7\n")
print("live-rfb-ssh: staged seat, Calc, host-key posture, authorized key, and file-held client seeds")
PY

# ---- 01: pinned host key + authorized key -> direct-tcpip -> pixels + armed input ----
vgate_run 01 -- \
    --screen '$RUN_DIR/screen-01' \
    --net '$RUN_DIR/cap-01.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:2223:ssh \
    --net-tcp-connect 10.0.0.1:5900 \
    --net-tcp-connect-ssh-direct virelai-rfb:5900 \
    --net-tcp-connect-ssh-userkey-file '$RUN_DIR/ssh-user-good.key' \
    --net-tcp-connect-ssh-session-file '$RUN_DIR/rfb-ssh-stream-01.bin' \
    --net-tcp-connect-stream '.build/go/rfbprobe' \
    --net-tcp-connect-after 'gotabwm: rfb-ssh listen 2223' \
    --script '$RUN_DIR/script-armed.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'gotabwm: win focus' \
    --script-expect 'gotabwm: rfb done' --script-expect-tail 4 --timeout 160

vgate_assert 01 serial-contains 'gotabwm: mode live'
vgate_assert 01 serial-contains 'gotabwm: rfb-ssh listen 2223'
vgate_assert 01 serial-contains 'gotabwm: rfb-ssh publickey accepted user=alice key=ssh-ed25519'
vgate_assert 01 serial-contains 'gotabwm: rfb-ssh channel open direct-tcpip confirmed'
vgate_assert 01 serial-contains 'gotabwm: rfb authed carrier=ssh user=alice input=on'
vgate_assert 01 serial-contains 'gocalc: present'
vgate_assert 01 serial-contains 'gotabwm: rfb ready'
vgate_assert 01 serial-contains 'gotabwm: rfb frame'
vgate_assert 01 serial-contains 'gotabwm: rfb key usage=44'
vgate_assert 01 serial-contains 'gotabwm: rfb pointer x=800 y=600 buttons=1'
vgate_assert 01 serial-contains 'gotabwm: launcher open n='
vgate_assert 01 serial-contains 'gotabwm: launcher dismiss'
vgate_assert 01 serial-contains 'gotabwm: rfb done'
vgate_assert 01 serial-absent 'gotabwm: rfb listen 5900 (None; hermetic only)'
vgate_assert 01 serial-absent 'gotabwm: rfb listen 5900 (VeNCrypt X509Plain; hermetic only)'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 output-contains 'SSH-CLI: ecdh reply accepted; host key pinned'
vgate_assert 01 output-contains 'SSH-CLI: publickey accepted user=alice key=ssh-ed25519'
vgate_assert 01 output-contains 'SSH-CLI: channel-open direct-tcpip virelai-rfb:5900'
vgate_assert 01 output-contains 'SSH-CLI: direct-tcpip channel open remote=42'
vgate_assert 01 output-contains 'RFBPROBE: RFB 3.8 None 1280x720 VirelaiOS'
vgate_assert 01 output-contains 'RFBPROBE: Calc BtnIdle 16x16 pixels = #2d3748'
vgate_assert 01 output-contains 'RFBPROBE: pixel and input exchange complete'
vgate_assert 01 output-contains 'NET-TCP-STREAM: probe exited status=0'
vgate_assert 01 output-contains 'SSH-CLI: direct-tcpip input eof'
vgate_assert 01 output-contains 'NET-TCP-CONNECT-SSH: session done; sent FIN'
vgate_assert 01 snapshot 'rfb-ssh-stream-01.bin' <<'PY'
import os, sys
path = sys.argv[1]
data = open(path, "rb").read()
if not data.startswith(b"RFB 003.008\n"):
    sys.exit("decrypted channel does not start with the RFB banner")
patch = bytes([0, 0, 0, 1, 0, 200, 0, 225, 0, 16, 0, 16, 0, 0, 0, 0])
if patch not in data:
    sys.exit("decrypted channel lacks the Calc patch FramebufferUpdate header")
print("decrypted direct-tcpip artifact holds RFB banner + Calc patch header (%d bytes)" % len(data))
PY
vgate_assert 01 python <<'PY'
import sys
sys.path.insert(0, __import__("os").environ["RUN_DIR"])
from rfbsshcheck import scan_key_leaks
scan_key_leaks("01")
import os
out = open(os.path.join(os.environ["RUN_DIR"], "run-01.out"), errors="replace").read()
if out.count("handshake complete") != 1:
    sys.exit("FAIL: expected only the SSH TCP handshake to complete; count=%d" % out.count("handshake complete"))
print("armed run: bare 5900 SYN never completed; no private seed material in serial or runner output")
PY

# ---- 02: an unauthorized client key is refused before any channel open ----
vgate_run 02 -- \
    --screen '$RUN_DIR/screen-02' \
    --net '$RUN_DIR/cap-02.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:2223:ssh \
    --net-tcp-connect-ssh-direct virelai-rfb:5900 \
    --net-tcp-connect-ssh-userkey-file '$RUN_DIR/ssh-user-bad.key' \
    --net-tcp-connect-after 'gotabwm: rfb-ssh listen 2223' \
    --script '$RUN_DIR/script-armed.txt' \
    --script-expect 'gotabwm: rfb done' --script-expect-tail 3 --timeout 100

vgate_assert 02 serial-contains 'gotabwm: rfb-ssh listen 2223'
vgate_assert 02 serial-contains 'gotabwm: rfb-ssh publickey rejected: key does not match AUTHORIZED_KEYS'
vgate_assert 02 serial-contains 'gotabwm: rfb done'
vgate_assert 02 serial-absent 'gotabwm: rfb-ssh channel open direct-tcpip confirmed'
vgate_assert 02 serial-absent 'gotabwm: rfb authed carrier=ssh'
vgate_assert 02 serial-absent 'gotabwm: rfb ready'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 output-contains 'SSH-CLI: ecdh reply accepted; host key pinned'
vgate_assert 02 output-contains 'SSH-CLI: protocol failure: publickey rejected'
vgate_assert 02 python <<'PY'
import os, sys
sys.path.insert(0, os.environ["RUN_DIR"])
from rfbsshcheck import scan_key_leaks
scan_key_leaks("02")
out = open(os.path.join(os.environ["RUN_DIR"], "run-02.out"), errors="replace").read()
if "channel-open direct-tcpip" in out:
    sys.exit("FAIL: bad-key run attempted a channel open")
print("bad key: authentication refused before any direct-tcpip open; no key leakage")
PY

# ---- 03: authentication succeeds, but a non-allowlisted target is refused ----
vgate_run 03 -- \
    --screen '$RUN_DIR/screen-03' \
    --net '$RUN_DIR/cap-03.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:2223:ssh \
    --net-tcp-connect-ssh-direct 127.0.0.1:5900 \
    --net-tcp-connect-ssh-userkey-file '$RUN_DIR/ssh-user-good.key' \
    --net-tcp-connect-after 'gotabwm: rfb-ssh listen 2223' \
    --script '$RUN_DIR/script-armed.txt' \
    --script-expect 'gotabwm: rfb done' --script-expect-tail 3 --timeout 100

vgate_assert 03 serial-contains 'gotabwm: rfb-ssh publickey accepted user=alice key=ssh-ed25519'
vgate_assert 03 serial-contains 'gotabwm: rfb-ssh channel open direct-tcpip refused'
vgate_assert 03 serial-contains 'gotabwm: rfb done'
vgate_assert 03 serial-absent 'gotabwm: rfb-ssh channel open direct-tcpip confirmed'
vgate_assert 03 serial-absent 'gotabwm: rfb authed carrier=ssh'
vgate_assert 03 serial-absent 'gotabwm: rfb ready'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 output-contains 'SSH-CLI: channel-open direct-tcpip 127.0.0.1:5900'
vgate_assert 03 output-contains 'SSH-CLI: channel open refused reason=1 message=direct-tcpip target refused'
vgate_assert 03 python <<'PY'
import sys
sys.path.insert(0, __import__("os").environ["RUN_DIR"])
from rfbsshcheck import scan_key_leaks
scan_key_leaks("03")
print("wrong target: administratively prohibited after auth; no key leakage")
PY

# ---- 04: view-only keeps the session but drops input with a named receipt ----
vgate_run 04 -- \
    --screen '$RUN_DIR/screen-04' \
    --net '$RUN_DIR/cap-04.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-connect 10.0.0.1:2223:ssh \
    --net-tcp-connect-ssh-direct virelai-rfb:5900 \
    --net-tcp-connect-ssh-userkey-file '$RUN_DIR/ssh-user-good.key' \
    --net-tcp-connect-ssh-session-file '$RUN_DIR/rfb-ssh-stream-04.bin' \
    --net-tcp-connect-stream '.build/go/rfbprobe' \
    --net-tcp-connect-after 'gotabwm: rfb-ssh listen 2223' \
    --script '$RUN_DIR/script-view.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'gotabwm: win focus' \
    --script-expect 'gotabwm: rfb done' --script-expect-tail 4 --timeout 160

vgate_assert 04 serial-contains 'gotabwm: rfb authed carrier=ssh user=alice input=off'
vgate_assert 04 serial-contains 'gotabwm: rfb ready'
vgate_assert 04 serial-contains 'gotabwm: rfb frame'
vgate_assert 04 serial-count 'gotabwm: rfb input refused view-only' 2
vgate_assert 04 serial-contains 'gotabwm: rfb done'
vgate_assert 04 serial-absent 'gotabwm: rfb key usage='
vgate_assert 04 serial-absent 'gotabwm: rfb pointer x='
vgate_assert 04 serial-absent 'gotabwm: launcher open n='
vgate_assert 04 serial-absent 'gotabwm: rfb listen 5900 (None; hermetic only)'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 output-contains 'RFBPROBE: Calc BtnIdle 16x16 pixels = #2d3748'
vgate_assert 04 output-contains 'RFBPROBE: pixel and input exchange complete'
vgate_assert 04 output-contains 'NET-TCP-STREAM: probe exited status=0'
vgate_assert 04 snapshot 'rfb-ssh-stream-04.bin' <<'PY'
import sys
data = open(sys.argv[1], "rb").read()
if not data.startswith(b"RFB 003.008\n"):
    sys.exit("view-only decrypted channel does not start with the RFB banner")
print("view-only decrypted channel holds RFB bytes (%d bytes)" % len(data))
PY
vgate_assert 04 python <<'PY'
import sys
sys.path.insert(0, __import__("os").environ["RUN_DIR"])
from rfbsshcheck import scan_key_leaks
scan_key_leaks("04")
print("view-only: frames served, key+pointer input dropped, no key leakage")
PY
