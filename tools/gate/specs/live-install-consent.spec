# live-install-consent.spec -- M116c (#2469, ADR 0054 D10 + D12): the
# install-time consent gesture, live on VZ on one share provisioned with
# `GRANTS.TXT` `#v1 mode=enforce`:
#
#   * GRANTME.ELF — a signed release stream (`grantme`) declaring
#     ReleaseCaps file,memory,process,debug,net. GOSTORE -u0 (the
#     CAP_PROC_ADMIN half of the seat-or-cap admin gate, the go-flint
#     run-22 drive shape) installs it: the ask prints
#     (`store: grant propose`), the install-time prompt stands
#     (`gostore: consent name=GRANTME.ELF words=...`), the typed `g`
#     writes the hash-bound row through slot 89, and the exec'd probe
#     gets its words — file read lands, the dial reaches the wire.
#   * DENYME.ELF — same probe bytes, same ask, the prompt answered `d`:
#     NO row is written, and the exec falls to the M116b ambient floor —
#     `refused:file_denied`/`refused:net_denied` name the app and the
#     words, the syscall answers honest EACCES, and the app still prints
#     and exits (confined, not stuck).
#   * Runs 03-04 — the scriptable consent path plus the by-name
#     negatives: `store install badcaps` refuses `caps_unknown` (a
#     signed manifest whose ReleaseCaps names a word outside the
#     vocabulary), `store install badkey` refuses through the keyring
#     gate (`flint: refuse key_unknown`), an unprivileged `store
#     consent` answers `store: refuse eacces` (the seat-or-cap gate
#     stands), `store decline` writes nothing, and `-u0 store consent`
#     lands the row — the exec then runs granted.
#
# The rows key the RECORDED image name; the two fixture streams ship the
# same probe bytes so the consent/denial gesture is the experiment's
# controlled variable.
#
# HOST PREREQ:
#   bash tools/go/build-gotabwm.sh -> GOTABWM.ELF
#   bash tools/go/build-gostore.sh -> GOSTORE.ELF
#   bash tools/go/build-store.sh   -> STORE.ELF
#   bash tools/go/build-flint.sh   -> FLINT.ELF
#   bash tools/go/build-gosh.sh    -> GOSH.ELF
#   ../flint-server checkout (or FLINT_SERVER_DIR=...): the hook zig-builds
#   flintd and serves it on 127.0.0.1:4871 (this spec's own lane — sibling
#   gates must not share a port). flint-server is drawmeanelephant's repo
#   under the VirelaiOS proprietary source-available license (not
#   GPL-family). The probe ELF is built from the in-spec source via
#   tools/go/build-go.sh.
#
# exec-order: assert-proven -- runs 01/02/04 end on `probe: done` (the
# post-gesture execs) and run 03 ends on `store: refuse eacces` (the
# seat-or-cap gate answering the unprivileged consent).

vgate_name live-install-consent "#2469 M116c: install-time consent — prompt stands, consent writes the row, the app runs with the granted words only"
vgate_share none
vgate_runner_flags -Xswiftc -DSPIKE

# --- the probe: one binary exercising the two boundary words the consent
# row grants (file -> share read, net -> slot-80 dial). Runs granted AND
# refused from the same bytes: the row is the only variable. -----------
vgate_file consent_probe.go <<'EOF'
package main

import (
    "time"
    "virelai/vi"
    "virelai/vsys"
)

func errnoName(rc int64) string {
    switch -rc {
    case vi.ErrEACCES:
        return "EACCES"
    case vi.ErrENOENT:
        return "ENOENT"
    }
    return "errno" + vsys.Itoa64(-rc)
}

func main() {
    if _, rc := vi.ReadFileAll("PROBE.TXT", 64); rc < 0 {
        vsys.Println("probe: file refused " + errnoName(rc))
    } else {
        vsys.Println("probe: file read")
    }
    c, err := vi.DialTimeout("10.0.0.2", 4871, 5*time.Second)
    if err != nil {
        vsys.Println("probe: dial refused " + err.Error())
    } else {
        vsys.Println("probe: connected")
        _ = c.Close()
    }
    vsys.Println("probe: done")
    vsys.Exit(0)
}
EOF

# --- scripts -------------------------------------------------------------
vgate_file script-01a.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
EOF

vgate_file script-01x.txt <<'EOF'
exec -u0 GOSTORE.ELF --remote=10.0.0.2:4871 --channel=/host/DROP
EOF

vgate_file script-01b.txt <<'EOF'
exec GRANTME.ELF
EOF

vgate_file script-02a.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
EOF

vgate_file script-02x.txt <<'EOF'
exec -u0 GOSTORE.ELF --remote=10.0.0.2:4871 --channel=/host/DROP
EOF

vgate_file script-02b.txt <<'EOF'
exec DENYME.ELF
EOF

# Monitor `exec` is fire-and-forget — sequential legs chain through the
# script slots' -after markers, never through lines inside one file.
vgate_file script-03a.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec STORE.ELF install badcaps --remote=10.0.0.2:4871 --channel=/host/DROP
EOF

vgate_file script-03b.txt <<'EOF'
exec STORE.ELF install badkey --remote=10.0.0.2:4871 --channel=/host/DROP
EOF

vgate_file script-03c.txt <<'EOF'
exec STORE.ELF consent DENYME
EOF

vgate_file script-04a.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec STORE.ELF decline DENYME
EOF

vgate_file script-04b.txt <<'EOF'
exec -u0 STORE.ELF consent DENYME
EOF

vgate_file script-04c.txt <<'EOF'
exec DENYME.ELF
EOF

# --- setup -----------------------------------------------------------------
vgate_setup_python_archive tools/gate/spec-support/live-install-consent.pyar setup-01

# ---- 01: install -> prompt -> consent writes the row -> exec granted ------
vgate_run 01 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-01' \
    --cvc-file '$RUN_DIR/consent-share' \
    --virtio-fs '$RUN_DIR/consent-share' \
    --net '$RUN_DIR/cap01.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4871:relay --net-tcp-respond-relay 127.0.0.1:4871 \
    --script '$RUN_DIR/script-01a.txt' \
    --script-after 'gotabwm: holding seat' \
    --script2 '$RUN_DIR/script-01x.txt' \
    --script2-after 'gotabwm: present' \
    --input-string $'/grantme\ni' \
    --input-string-after 'gostore: ready' \
    --input-chords 'g' \
    --input-chords-after 'gostore: consent name=GRANTME.ELF' \
    --script3 '$RUN_DIR/script-01b.txt' \
    --script3-after 'gostore: grant written name=GRANTME.ELF' \
    --script-expect 'probe: done' --timeout 900

# The install's signed ask printed as the propose line, then the prompt
# stood on the seat app and the typed gesture landed the hash-bound row.
vgate_assert 01 serial-contains 'store: install ok GRANTME.ELF version=1.0.0'
vgate_assert 01 serial-contains 'store: grant propose GRANTME.ELF words=file,memory,process,debug,net'
vgate_assert 01 serial-contains 'gostore: consent name=GRANTME.ELF words=file,memory,process,debug,net'
vgate_assert 01 serial-contains 'gostore: grant written name=GRANTME.ELF words=file,memory,process,debug,net'
# The granted exec: measured, both boundary words land — "allowed"
# reached the wire (the relay answered the SYN), and no denied receipt
# names the app anywhere in the boot.
vgate_assert 01 serial-contains 'verdict=measured name=GRANTME.ELF'
vgate_assert 01 serial-contains 'probe: file read'
vgate_assert 01 serial-contains 'probe: connected'
vgate_assert 01 serial-contains 'probe: done'
vgate_assert 01 serial-contains 'GRANTME.ELF exited status=0'
vgate_assert 01 serial-absent 'denied name=GRANTME.ELF'
vgate_assert 01 serial-absent 'verdict=refused'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/live-install-consent.pyar assert-01-python-01

# ---- 02: install -> prompt -> denial leaves the ambient floor --------------
vgate_run 02 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-02' \
    --cvc-file '$RUN_DIR/consent-share' \
    --virtio-fs '$RUN_DIR/consent-share' \
    --net '$RUN_DIR/cap02.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4871:relay --net-tcp-respond-relay 127.0.0.1:4871 \
    --script '$RUN_DIR/script-02a.txt' \
    --script-after 'gotabwm: holding seat' \
    --script2 '$RUN_DIR/script-02x.txt' \
    --script2-after 'gotabwm: present' \
    --input-string $'/denyme\ni' \
    --input-string-after 'gostore: ready' \
    --input-chords 'd' \
    --input-chords-after 'gostore: consent name=DENYME.ELF' \
    --script3 '$RUN_DIR/script-02b.txt' \
    --script3-after 'gostore: grant declined name=DENYME.ELF' \
    --script-expect 'probe: done' --timeout 900

vgate_assert 02 serial-contains 'store: install ok DENYME.ELF version=1.0.0'
vgate_assert 02 serial-contains 'store: grant propose DENYME.ELF words=file,memory,process,debug,net'
vgate_assert 02 serial-contains 'gostore: consent name=DENYME.ELF words=file,memory,process,debug,net'
vgate_assert 02 serial-contains 'gostore: grant declined name=DENYME.ELF'
vgate_assert 02 serial-absent 'gostore: grant written name=DENYME.ELF'
# The denied exec falls to the ambient floor: file and net are refused
# BY NAME (the app and the word), the syscall answers honest EACCES the
# app prints itself, and the app still reaches exit — debug/memory/
# process are existence verbs the floor keeps.
vgate_assert 02 serial-contains 'verdict=measured name=DENYME.ELF'
vgate_assert 02 serial-contains 'refused:file_denied name=DENYME.ELF word=file'
vgate_assert 02 serial-contains 'refused:net_denied name=DENYME.ELF word=net'
vgate_assert 02 serial-contains 'probe: file refused EACCES'
vgate_assert 02 serial-contains 'probe: dial refused EACCES'
vgate_assert 02 serial-contains 'probe: done'
vgate_assert 02 serial-contains 'DENYME.ELF exited status=0'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 python-archive tools/gate/spec-support/live-install-consent.pyar assert-02-python-01

# ---- 03: the by-name negatives + the seat-or-cap gate on the verb ---------
# Monitor-driven, each leg gated by the previous refusal's marker: the
# caps-malformed manifest refuses caps_unknown by name, the unsigned
# stream refuses through the keyring gate inside the FLINT child, and an
# unprivileged `store consent` answers the seat-or-cap gate's EACCES —
# nothing the publisher signs becomes power off a script.
vgate_run 03 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-03' \
    --cvc-file '$RUN_DIR/consent-share' \
    --virtio-fs '$RUN_DIR/consent-share' \
    --net '$RUN_DIR/cap03.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4871:relay --net-tcp-respond-relay 127.0.0.1:4871 \
    --script '$RUN_DIR/script-03a.txt' \
    --script-after 'gotabwm: holding seat' \
    --script2 '$RUN_DIR/script-03b.txt' \
    --script2-after 'store: refuse caps_unknown' \
    --script3 '$RUN_DIR/script-03c.txt' \
    --script3-after 'store: refuse sync_failed' \
    --script-expect 'store: refuse eacces' --timeout 600

vgate_assert 03 serial-contains 'store: install badcaps'
vgate_assert 03 serial-contains 'store: refuse caps_unknown narnia'
vgate_assert 03 serial-contains 'store: install badkey'
vgate_assert 03 serial-contains 'flint: refuse key_unknown'
vgate_assert 03 serial-contains 'store: refuse sync_failed'
vgate_assert 03 serial-contains 'store: consent DENYME.ELF'
vgate_assert 03 serial-contains 'store: refuse eacces'
vgate_assert 03 serial-absent 'store: grant written name=DENYME.ELF'
vgate_assert 03 serial-absent '[EXC] parking:'

# ---- 04: the scriptable consent chain --------------------------------------
# decline writes nothing (the ambient floor stands), then the -u0
# consent lands the row the denied install left pending — the exec runs
# granted: the whole declare -> answer -> confined-run chain without a
# GUI in the loop.
vgate_run 04 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-04' \
    --cvc-file '$RUN_DIR/consent-share' \
    --virtio-fs '$RUN_DIR/consent-share' \
    --net '$RUN_DIR/cap04.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4871:relay --net-tcp-respond-relay 127.0.0.1:4871 \
    --script '$RUN_DIR/script-04a.txt' \
    --script-after 'gotabwm: holding seat' \
    --script2 '$RUN_DIR/script-04b.txt' \
    --script2-after 'store: consent declined name=DENYME.ELF' \
    --script3 '$RUN_DIR/script-04c.txt' \
    --script3-after 'store: grant written name=DENYME.ELF' \
    --script-expect 'probe: done' --timeout 600

vgate_assert 04 serial-contains 'store: decline DENYME.ELF'
vgate_assert 04 serial-contains 'store: consent declined name=DENYME.ELF'
vgate_assert 04 serial-contains 'store: consent DENYME.ELF'
vgate_assert 04 serial-contains 'store: grant written name=DENYME.ELF words=file,memory,process,debug,net'
vgate_assert 04 serial-contains 'verdict=measured name=DENYME.ELF'
vgate_assert 04 serial-contains 'probe: file read'
vgate_assert 04 serial-contains 'probe: connected'
vgate_assert 04 serial-contains 'probe: done'
vgate_assert 04 serial-contains 'DENYME.ELF exited status=0'
vgate_assert 04 serial-absent 'denied name=DENYME.ELF'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 python-archive tools/gate/spec-support/live-install-consent.pyar assert-04-python-01
