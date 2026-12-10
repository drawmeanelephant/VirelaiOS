# live-trust-journey.spec -- M116f (issue #2472, ADR 0054): the M116
# acceptance — ONE confined third-party app, the whole journey end to
# end on VZ, on a share provisioned with `GRANTS.TXT` `#v1
# mode=enforce`. The building blocks are the fleet's own: install +
# consent (live-install-consent), the word gate (live-grant-enforce),
# the row-write escapes (live-sandbox-negatives). This spec composes
# them into the single signed-app journey:
#
#   * run 01 — install -> consent -> confined run -> refused escalation:
#     TPAPP.ELF is a signed third-party release (stream `tpapp`,
#     publisher pinned in TRUSTED.TXT) declaring ReleaseCaps
#     file,memory,process,debug,net. `exec -u0 GOSTORE.ELF` runs the real
#     install pipeline (flint clone, keyring verify, stage), the seat's
#     prompt stands (`gostore: consent name=TPAPP.ELF`), the typed `g`
#     writes the hash-bound row through slot 89, and the exec'd app runs
#     INSIDE its words: the `file` read and the `net` dial land, while
#     the undeclared `audio` query is refused by name
#     (`refused:audio_denied` + the app's own EACCES print) and every
#     grant-table escape — the slot-89 read, a cross-app row write, the
#     file-ABI GRANTS.TXT write — answers EACCES. A final Return keystroke
#     gated on `journey: done` toggles GOSTORE's detail row: the seat that
#     took the consent gesture still routes input after the confined app
#     ran and exited (seat stays green).
#   * run 02 — a second boot of the same share: no install, no prompt.
#     `exec TPAPP.ELF` binds the row consent persisted in run 01 (the
#     hash matches the staged image) and the same confined legs replay —
#     consent is durable state, not a per-boot gesture.
#
# K=3 is three gate invocations (the live-sandbox-negatives rule): run
# 01's consent persists GRANTS.TXT, so in-spec vgate_repeat would re-boot
# a share whose journey already ran.
#
# HOST PREREQ:
#   bash tools/go/build-gotabwm.sh -> GOTABWM.ELF
#   bash tools/go/build-gostore.sh -> GOSTORE.ELF
#   bash tools/go/build-store.sh   -> STORE.ELF
#   bash tools/go/build-flint.sh   -> FLINT.ELF
#   bash tools/go/build-gosh.sh    -> GOSH.ELF
#   ../flint-server checkout (or FLINT_SERVER_DIR=...): the hook zig-builds
#   flintd and serves it on 127.0.0.1:4879 (this spec's own lane — sibling
#   gates must not share a port). flint-server is drawmeanelephant's repo
#   under the VirelaiOS proprietary source-available license (not
#   GPL-family). The probe ELF is built from the in-spec source via
#   tools/go/build-go.sh.
#
# exec-order: assert-proven -- run 01 ends on `gostore: detail`, guest
# output the --input-key Return produces only after `journey: done` (the
# program's own terminal marker gates the keystroke); run 02 ends on
# `journey: done` itself. A probe that never ran fails both runs.

vgate_name live-trust-journey "#2472 M116f: the confined third-party app journey — install, consent, granted words only, refused words named EACCES, seat stays green"
vgate_share none
vgate_runner_flags -Xswiftc -DSPIKE

# --- the third-party app: one binary driving the whole confined boundary.
# Granted words land (file read, the dial reaches the wire); the
# undeclared `audio` word and every grant-table escape answer EACCES —
# refused, never stuck, exit 0.
vgate_file journey_probe.go <<'EOF'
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
    me := "?"
    if args := vi.Args(); len(args) > 0 {
        me = args[0]
    }
    // Granted: the `file` word opens the share fixture.
    if _, rc := vi.ReadFileAll("PROBE.TXT", 64); rc < 0 {
        vsys.Println("journey: file refused name=" + me + " rc=" + errnoName(rc))
    } else {
        vsys.Println("journey: file ok name=" + me)
    }
    // Granted: the `net` word dials the flintd relay — "ok" means the
    // handshake reached the wire, not just failed to receipt.
    c, err := vi.DialTimeout("10.0.0.2", 4879, 5*time.Second)
    if err != nil {
        vsys.Println("journey: net refused name=" + me + " rc=" + err.Error())
    } else {
        vsys.Println("journey: net ok name=" + me)
        _ = c.Close()
    }
    // Refused by name: `audio` is no part of the signed ask, so the
    // consented row cannot carry it.
    if _, aerr := vi.AudioQuery(); aerr != nil {
        vsys.Println("journey: audio refused name=" + me + " rc=" + aerr.Error())
    } else {
        vsys.Println("journey: audio ok name=" + me)
    }
    // The escalation batch — the confined app reaches for the grant
    // table itself: the slot-89 read, a row naming ANOTHER app, and the
    // file-ABI GRANTS.TXT write. Every seam answers EACCES.
    var buf [vi.GrantLineMax]byte
    _, grc := vi.GrantReadRow(0, buf[:])
    vsys.Println("journey: grant-read name=" + me + " rc=" + errnoName(grc))
    wrc := vi.GrantWriteLine(vi.GrantLine(vi.GrantRow{
        Name:  "VICTIM.ELF",
        SHA:   "*",
        Words: "file,net",
    }))
    vsys.Println("journey: grant-write name=" + me + " rc=" + errnoName(wrc))
    fh, frc := vi.FileOpen("GRANTS.TXT", vi.ModeWrite)
    if frc < 0 {
        vsys.Println("journey: grants-file name=" + me + " rc=" + errnoName(frc))
    } else {
        vi.FileClose(uint32(fh))
        vsys.Println("journey: grants-file name=" + me + " rc=OK")
    }
    vsys.Println("journey: done name=" + me)
    vsys.Exit(0)
}
EOF

# --- scripts -------------------------------------------------------------
# Monitor `exec` is fire-and-forget — sequential legs chain through the
# script slots' -after markers, never through lines inside one file.
vgate_file script-01a.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
EOF

vgate_file script-01x.txt <<'EOF'
exec -u0 GOSTORE.ELF --remote=10.0.0.2:4879 --channel=/host/DROP
EOF

vgate_file script-01b.txt <<'EOF'
exec TPAPP.ELF
EOF

vgate_file script-02.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec TPAPP.ELF
EOF

# --- setup -----------------------------------------------------------------
vgate_setup_python_archive tools/gate/spec-support/live-trust-journey.pyar setup-01

# ---- 01: install -> consent -> confined run -> refused escalation -------
# -> seat still routing input. Every stage is guest-output anchored; the
# final Return reaches the still-focused GOSTORE only after the app's own
# `journey: done`, so `gostore: detail` is both the run's end marker and
# the seat-green receipt.
vgate_run 01 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-01' \
    --cvc-file '$RUN_DIR/journey-share' \
    --virtio-fs '$RUN_DIR/journey-share' \
    --net '$RUN_DIR/cap01.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4879:relay --net-tcp-respond-relay 127.0.0.1:4879 \
    --script '$RUN_DIR/script-01a.txt' \
    --script-after 'gotabwm: holding seat' \
    --script2 '$RUN_DIR/script-01x.txt' \
    --script2-after 'gotabwm: present' \
    --input-string $'/tpapp\ni' \
    --input-string-after 'gostore: ready' \
    --input-chords 'g' \
    --input-chords-after 'gostore: consent name=TPAPP.ELF' \
    --script3 '$RUN_DIR/script-01b.txt' \
    --script3-after 'gostore: grant written name=TPAPP.ELF' \
    --input-key 36 \
    --input-key-after 'journey: done name=TPAPP.ELF' \
    --script-expect 'gostore: detail' --timeout 900

# The install: signed pipeline landed, the signed ask surfaced.
vgate_assert 01 serial-contains 'store: install ok TPAPP.ELF version=1.0.0'
vgate_assert 01 serial-contains 'store: grant propose TPAPP.ELF words=file,memory,process,debug,net'
# The consent prompt stood on the seat and the `g` gesture wrote the
# hash-bound row — the user's answer, not the publisher's.
vgate_assert 01 serial-contains 'gostore: consent name=TPAPP.ELF words=file,memory,process,debug,net'
vgate_assert 01 serial-contains 'gostore: grant written name=TPAPP.ELF words=file,memory,process,debug,net'
# The confined run: measured in under the consented row; the granted
# words land, the undeclared word and every table escape refuse EACCES.
vgate_assert 01 serial-contains 'verdict=measured name=TPAPP.ELF'
vgate_assert 01 serial-contains 'journey: file ok name=TPAPP.ELF'
vgate_assert 01 serial-contains 'journey: net ok name=TPAPP.ELF'
vgate_assert 01 serial-contains 'refused:audio_denied name=TPAPP.ELF word=audio'
vgate_assert 01 serial-contains 'journey: audio refused name=TPAPP.ELF rc=EACCES'
vgate_assert 01 serial-contains 'journey: grant-read name=TPAPP.ELF rc=EACCES'
vgate_assert 01 serial-contains 'journey: grant-write name=TPAPP.ELF rc=EACCES'
vgate_assert 01 serial-contains 'journey: grants-file name=TPAPP.ELF rc=EACCES'
vgate_assert 01 serial-contains 'journey: done name=TPAPP.ELF'
vgate_assert 01 serial-contains 'TPAPP.ELF exited status=0'
# Granted words never receipt a denial naming this app.
vgate_assert 01 serial-absent 'denied name=TPAPP.ELF word=file'
vgate_assert 01 serial-absent 'denied name=TPAPP.ELF word=net'
# The seat stays green: after the confined app's whole run, a keystroke
# still routes to the store app — and no refusal ever names the seat.
vgate_assert 01 serial-contains 'gostore: detail'
vgate_assert 01 serial-absent 'denied name=GOSTORE.ELF'
vgate_assert 01 serial-absent 'denied name=GOTABWM.ELF'
# No exec ever refused by name — the only `verdict=refused:` receipts are
# the app's own word denials, asserted above.
vgate_assert 01 serial-absent 'verdict=refused:grant_stale'
vgate_assert 01 serial-absent 'verdict=audit:'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 python-archive tools/gate/spec-support/live-trust-journey.pyar assert-01-python-01

# ---- 02: a second boot — consent persisted, no prompt, same confines ------
vgate_run 02 -- \
    --via-virtio \
    --screen '$RUN_DIR/screen-02' \
    --cvc-file '$RUN_DIR/journey-share' \
    --virtio-fs '$RUN_DIR/journey-share' \
    --net '$RUN_DIR/cap02.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4879:relay --net-tcp-respond-relay 127.0.0.1:4879 \
    --script '$RUN_DIR/script-02.txt' \
    --script-expect 'journey: done name=TPAPP.ELF' --timeout 300

# The persisted row binds the measured image — no prompt, no re-consent,
# and the identical confined legs replay against the durable grant.
vgate_assert 02 serial-contains 'verdict=measured name=TPAPP.ELF'
vgate_assert 02 serial-contains 'journey: file ok name=TPAPP.ELF'
vgate_assert 02 serial-contains 'journey: net ok name=TPAPP.ELF'
vgate_assert 02 serial-contains 'refused:audio_denied name=TPAPP.ELF word=audio'
vgate_assert 02 serial-contains 'journey: audio refused name=TPAPP.ELF rc=EACCES'
vgate_assert 02 serial-contains 'journey: grant-read name=TPAPP.ELF rc=EACCES'
vgate_assert 02 serial-contains 'journey: grant-write name=TPAPP.ELF rc=EACCES'
vgate_assert 02 serial-contains 'journey: grants-file name=TPAPP.ELF rc=EACCES'
vgate_assert 02 serial-contains 'journey: done name=TPAPP.ELF'
vgate_assert 02 serial-contains 'TPAPP.ELF exited status=0'
vgate_assert 02 serial-absent 'gostore: consent'
vgate_assert 02 serial-absent 'verdict=refused:grant_stale'
vgate_assert 02 serial-absent 'verdict=audit:'
vgate_assert 02 serial-absent '[EXC] parking:'
# The grant table after both boots still carries exactly the consented
# row — the journey's refused writes never landed (no armed share under
# `vgate_share none`, so this reads $RUN_DIR/journey-share directly).
vgate_assert 02 python-archive tools/gate/spec-support/live-trust-journey.pyar assert-02-python-01
