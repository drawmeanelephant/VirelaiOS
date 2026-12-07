# live-sandbox-negatives.spec -- M116e (issue #2471, ADR 0054 D7-D12):
# the sandbox NEGATIVE corpus, live on VZ on one share provisioned with
# the fixture `GRANTS.TXT` `#v1 mode=enforce` table
# (tools/gate/fixtures/sandbox-negatives/). One probe binary is staged
# under every corpus name — the row is the controlled variable (the
# live-trust-grants same-bytes pattern). Every refusal must produce its
# named receipt: a kernel `verdict=refused:*` / `refused:*_denied` line
# where the seam emits one, and the honest errno the app prints itself
# where it does not (the live-grant-enforce precedent).
#
#   * NOROW.ELF — no row: the M116b ambient floor confines (file + net
#     refused by name, honest EACCES, clean exit — confined not stuck).
#   * NONET.ELF / NOFILE.ELF — `*` rows missing one boundary word each:
#     the undeclared word refuses, the declared one lands.
#   * GRANTED.ELF — the full-words control: both calls land on the wire.
#   * STALE.ELF — a hash-bound row whose sha256 is not the image's:
#     `verdict=refused:grant_stale`, no process is born.
#   * BADSHA / BADWORDS / BADTO / BADFS / BADCNT — one poisoned row per
#     malformed shape (bad digest field, unknown word, bad `to=`
#     endpoint, off-vocabulary `fs=` volume, a fifth field): fail closed,
#     `grant_stale` by name at exec.
#   * WRITER.ELF (uid_user, a `file`-word row) — the row-write escapes:
#     slot-89 read and another app's row write refuse EACCES at the
#     seat-or-cap gate, its own row write refuses, and the file-ABI
#     GRANTS.TXT write refuses — the share's GRANTS.TXT is byte-identical
#     after the boot (share-equals is the receipt nothing landed).
#   * run 02: `exec -u0 WRITER.ELF` (the CAP_PROC_ADMIN half of the
#     gate) — a row naming ITSELF still refuses EACCES (never the app
#     the row names); a well-formed row naming FORGED.ELF bound to a
#     sha the file does not carry lands as policy text but refuses
#     `grant_stale` at exec — a written row cannot arm bytes it does
#     not pin; a malformed line answers EINVAL.
#
# K=3 is three gate invocations (persist() rewrites GRANTS.TXT after
# run 02, so the poisoned rows exist only on a fresh share's boot —
# in-spec vgate_repeat would re-boot against the persisted file).
vgate_name live-sandbox-negatives "#2471 M116e: sandbox negative corpus — undeclared words, stale/poisoned rows, row-write escapes, all refused by name"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_fmt kernel/src/*.zig user/src/*.zig build.zig

vgate_setup_python <<'PY'
import os, pathlib, shutil, subprocess
rd = pathlib.Path(os.environ["RUN_DIR"])
share = pathlib.Path(os.environ.get("VG_SHARE") or rd / "share")
fix = pathlib.Path("tools/gate/fixtures/sandbox-negatives")
tmp = rd / "neg-build"
tmp.mkdir(exist_ok=True)
env = dict(os.environ, TMPDIR=str(tmp), GO_BUILD_OUT=str(tmp),
           GO_LDFLAGS_VALUE="-s -w")
subprocess.run(["bash", "tools/go/build-go.sh", str(fix / "probe.go")],
               env={**env, "GO_BUILD_NAME": "NEGPROBE"}, check=True)
subprocess.run(["bash", "tools/go/build-go.sh", str(fix / "rowwriter.go")],
               env={**env, "GO_BUILD_NAME": "ROWWRITE"}, check=True)
floodprobe = rd / "floodprobe.go"
floodprobe.write_text('''// M217c (#4033): deliberate word-denial flood plus slot-97 decoder proof.
package main

import (
    "encoding/binary"

    "virelai/vi"
    "virelai/vsys"
)

const attempts = 100

func dec(v uint64) string { return vsys.Itoa64(int64(v)) }

func fail(msg string) {
    vsys.Println("floodprobe: FAIL " + msg)
    vsys.Exit(1)
}

func drainPlane(plane vi.AuditPlane) (vi.AuditBatch, []vi.AuditRecord, bool) {
    var out vi.AuditBatch
    var records []vi.AuditRecord
    watermark := uint64(0)
    for step := 0; step < 8; step++ {
        b, rc, err := vi.AuditReadBatch(plane, watermark)
        if rc < 0 {
            vsys.Println("floodprobe: audit read plane=" + dec(uint64(plane)) + " rc=" + vsys.Itoa64(rc))
            return out, nil, false
        }
        if err != nil {
            vsys.Println("floodprobe: audit decode plane=" + dec(uint64(plane)))
            return out, nil, false
        }
        records = append(records, b.Records...)
        out = b
        watermark = b.Header.Watermark
        if b.Header.Complete() {
            return out, records, true
        }
        if b.Header.Count == 0 {
            return out, nil, false
        }
    }
    return out, nil, false
}

func objectU64(r vi.AuditRecord) uint64 {
    return binary.LittleEndian.Uint64(r.ObjectKey[0:8])
}

func selfCreate(records []vi.AuditRecord, pid uint64) (uint64, uint64, bool) {
    instance := uint64(0)
    seq := uint64(0)
    for _, r := range records {
        if r.Plane != vi.AuditPlaneLifecycle || r.ObjectKind != vi.AuditObjectProcess || r.Verb != vi.AuditVerbCreate {
            continue
        }
        if r.ObjectKeyLen != 8 || objectU64(r) != pid {
            continue
        }
        if r.OwnerKind() != uint8(vi.AuditPrincipalProcess) {
            continue
        }
        instance = r.OwnerID()
        seq = r.Sequence
    }
    return instance, seq, instance != 0
}

func createPresent(records []vi.AuditRecord, instance, seq uint64) bool {
    for _, r := range records {
        if r.Sequence == seq && r.ObjectKind == vi.AuditObjectProcess && r.Verb == vi.AuditVerbCreate && r.OwnerID() == instance {
            return true
        }
    }
    return false
}

func main() {
    pid32, ok := vi.SelfPid()
    if !ok {
        fail("self pid unavailable")
    }
    pid := uint64(pid32)

    lifeBefore, lifeBeforeRecords, ok := drainPlane(vi.AuditPlaneLifecycle)
    if !ok {
        fail("lifecycle read before flood")
    }
    instance, createSeq, found := selfCreate(lifeBeforeRecords, pid)
    if !found {
        fail("own lifecycle create missing before flood pid=" + dec(pid))
    }
    vsys.Println("floodprobe: lifecycle instance=" + dec(instance) + " create_seq=" + dec(createSeq))

    denialBefore, _, ok := drainPlane(vi.AuditPlaneDenial)
    if !ok {
        fail("denial read before flood")
    }
    vsys.Println("floodprobe: denial before written=" + dec(denialBefore.Header.Written) +
        " coalesced=" + dec(denialBefore.Header.Coalesced) +
        " suppressed=" + dec(denialBefore.Header.Suppressed) +
        " overwritten=" + dec(denialBefore.Header.Overwritten))

    denied := 0
    for i := 0; i < attempts; i++ {
        h, rc := vi.FileOpen("PROBE.TXT", vi.ModeRead)
        if rc == -vi.ErrEACCES {
            denied++
        } else if rc >= 0 {
            vi.FileClose(uint32(h))
        }
    }
    vsys.Println("floodprobe: flood attempts=" + dec(attempts) + " denied=" + dec(uint64(denied)))
    if denied != attempts {
        fail("flood was not refused by the file word")
    }

    denialAfter, denialRecords, ok := drainPlane(vi.AuditPlaneDenial)
    if !ok {
        fail("denial read after flood")
    }
    lifeAfter, lifeAfterRecords, ok := drainPlane(vi.AuditPlaneLifecycle)
    if !ok {
        fail("lifecycle read after flood")
    }

    dWritten := denialAfter.Header.Written - denialBefore.Header.Written
    dCoalesced := denialAfter.Header.Coalesced - denialBefore.Header.Coalesced
    dSuppressed := denialAfter.Header.Suppressed - denialBefore.Header.Suppressed
    dOverwritten := denialAfter.Header.Overwritten - denialBefore.Header.Overwritten
    vsys.Println("floodprobe: denial deltas written=" + dec(dWritten) +
        " coalesced=" + dec(dCoalesced) +
        " suppressed=" + dec(dSuppressed) +
        " overwritten=" + dec(dOverwritten))

    matched := 0
    represented := uint64(0)
    for _, r := range denialRecords {
        if r.Plane != vi.AuditPlaneDenial || r.ObjectKind != vi.AuditObjectMachine ||
            r.Verb != vi.AuditVerbAuthorize || r.Result != vi.AuditResultDenied {
            continue
        }
        if r.ActorKind() != uint8(vi.AuditPrincipalProcess) || r.ActorID() != instance {
            continue
        }
        if r.AuthorityKind() != uint8(vi.AuditAuthorityPermissionWord) || r.AuthorityID() != 0 {
            continue
        }
        matched++
        represented += r.CoalesceCount
    }

    lifeOverwriteDelta := lifeAfter.Header.Overwritten - lifeBefore.Header.Overwritten
    survived := createPresent(lifeAfterRecords, instance, createSeq)
    vsys.Println("floodprobe: lifecycle survived create=" + map[bool]string{true: "yes", false: "no"}[survived] +
        " overwritten_delta=" + dec(lifeOverwriteDelta))

    if dWritten != 1 || dCoalesced != 63 || dSuppressed != 36 || dOverwritten != 0 {
        fail("unexpected denial loss counters")
    }
    if matched != 1 || represented != 64 {
        fail("decoded denial summary missing or miscounted matched=" + dec(uint64(matched)) + " represented=" + dec(represented))
    }
    if !survived || lifeOverwriteDelta != 0 {
        fail("lifecycle evidence did not survive")
    }
    vsys.Println("floodprobe: PASS attempts=" + dec(attempts) +
        " represented=" + dec(represented) +
        " coalesced=" + dec(dCoalesced) +
        " suppressed=" + dec(dSuppressed))
    vsys.Exit(0)
}
''')
subprocess.run(["bash", "tools/go/build-go.sh", str(floodprobe)],
               env={**env, "GO_BUILD_NAME": "FLOODPROBE"}, check=True)
sockprobe = rd / "sockprobe.go"
sockprobe.write_text('''// M222c (#4095): drive cross-process and legacy socket audit legs.
package main

import (
    "time"

    "virelai/vi"
    "virelai/vsys"
)

func dec(v uint64) string { return vsys.Itoa64(int64(v)) }

func parseU64(s string) uint64 {
    var v uint64
    for i := 0; i < len(s); i++ {
        if s[i] < '0' || s[i] > '9' { return 0 }
        v = v*10 + uint64(s[i]-'0')
    }
    return v
}

func main() {
    args := vi.Args()
    mode := ""
    if len(args) > 1 { mode = args[1] }

    if mode == "closeattack" {
        if len(args) < 3 { vsys.Println("sockprobe: closeattack missing handle"); vsys.Exit(2) }
        h := parseU64(args[2])
        err := vi.CloseHandle(h)
        if err != nil {
            vsys.Println("sockprobe: closeattack rc=" + err.Error())
        } else {
            vsys.Println("sockprobe: closeattack rc=OK")
        }
        vsys.Exit(0)
    }

    if mode == "ownerdeath" {
        l, err := vi.SocketListen(18083)
        if err != nil { vsys.Println("sockprobe: ownerdeath listen failed"); vsys.Exit(1) }
        vsys.Println("sockprobe: ownerdeath handle=" + dec(l.Handle()))
        vsys.Exit(0) // intentionally leaks the listener to kernel teardown
    }

    victim, err := vi.SocketListen(18082)
    if err != nil { vsys.Println("sockprobe: victim listen failed"); vsys.Exit(1) }
    victimHandle := victim.Handle()
    vsys.Println("sockprobe: victim handle=" + dec(victimHandle))
    pid, err := vi.Exec("SOCKPROBE.ELF", "closeattack", dec(victimHandle))
    if err != nil { vsys.Println("sockprobe: spawn closeattack failed"); vsys.Exit(1) }
    _, _ = vi.Wait(pid)
    _ = victim.Close()
    vsys.Println("sockprobe: victim closed handle=" + dec(victimHandle))

    pid, err = vi.Exec("SOCKPROBE.ELF", "ownerdeath")
    if err != nil { vsys.Println("sockprobe: spawn ownerdeath failed"); vsys.Exit(1) }
    _, _ = vi.Wait(pid)
    ownerGone := false
    for tries := 0; tries < 200; tries++ {
        present := false
        for _, row := range vi.SocketTable() {
            if row.Owner == uint64(pid) && row.LocalPort == 18083 {
                present = true
            }
        }
        if !present {
            ownerGone = true
            break
        }
        vsys.SleepNs(10_000_000)
    }
    if !ownerGone { vsys.Println("sockprobe: ownerdeath socket survived"); vsys.Exit(1) }
    vsys.Println("sockprobe: ownerdeath reaped")

    legacy, err := vi.Listen(18084)
    if err != nil { vsys.Println("sockprobe: legacy listen failed"); vsys.Exit(1) }
    vsys.Println("sockprobe: legacy listen ready socket listener ready")
    if err = legacy.Accept(); err != nil { vsys.Println("sockprobe: legacy accept failed " + err.Error()); vsys.Exit(1) }
    _ = legacy.Close()
    vsys.Println("sockprobe: legacy accept close")

    if c, err := vi.DialTimeout("10.0.0.2", 8081, 500*time.Millisecond); err != nil {
        vsys.Println("sockprobe: scoped connect denied")
    } else {
        _ = c.Close()
        vsys.Println("sockprobe: scoped connect unexpectedly ok")
        vsys.Exit(1)
    }
    pid, err = vi.Exec("AUDITCHECK.ELF")
    if err != nil { vsys.Println("sockprobe: spawn auditcheck failed"); vsys.Exit(1) }
    _, _ = vi.Wait(pid)
    vsys.Println("sockprobe: done")
    vsys.Exit(0)
}
''')
subprocess.run(["bash", "tools/go/build-go.sh", str(sockprobe)],
               env={**env, "GO_BUILD_NAME": "SOCKPROBE"}, check=True)
auditprobe = rd / "auditprobe.go"
auditprobe.write_text('''// M222c (#4095): decode the syscall-boundary audit evidence.
package main

import (
    "encoding/binary"

    "virelai/vi"
    "virelai/vsys"
)

func dec(v uint64) string { return vsys.Itoa64(int64(v)) }
func yn(v bool) string { if v { return "yes" }; return "no" }

func fail(msg string) {
    vsys.Println("auditprobe: FAIL " + msg)
    vsys.Exit(1)
}

func drainPlane(plane vi.AuditPlane) ([]vi.AuditRecord, bool) {
    var records []vi.AuditRecord
    watermark := uint64(0)
    for step := 0; step < 8; step++ {
        b, rc, err := vi.AuditReadBatch(plane, watermark)
        if rc < 0 || err != nil { return nil, false }
        records = append(records, b.Records...)
        watermark = b.Header.Watermark
        if b.Header.Complete() { return records, true }
        if b.Header.Count == 0 { return nil, false }
    }
    return nil, false
}

func objectU64(r vi.AuditRecord) uint64 { return binary.LittleEndian.Uint64(r.ObjectKey[0:8]) }

type keyRow struct { key, actor uint64; verbs uint32 }

func socketGenerationOK(r vi.AuditRecord) bool {
    key := objectU64(r)
    return r.ObjectKeyLen == 8 && r.ObjectGeneration != 0 && r.ObjectGeneration == key>>4
}

func rowDecisionBaseOK(r vi.AuditRecord) bool {
    return r.ObjectKind == vi.AuditObjectMachine && r.ObjectKeyLen == 0 && r.ObjectGeneration == 0 &&
        r.Actor == r.Owner && r.ActorKind() == uint8(vi.AuditPrincipalProcess) &&
        r.ChargeKind == vi.AuditChargeEvents && r.ChargeDelta == int64(r.CoalesceCount)
}

func rowDecisionCapOK(r vi.AuditRecord) bool {
    return rowDecisionBaseOK(r) && r.AuthorityKind() == uint8(vi.AuditAuthorityCapabilityBit) && r.AuthorityID() == 1
}

func rowDecisionSelfPolicyOK(r vi.AuditRecord) bool {
    return rowDecisionBaseOK(r) && r.AuthorityKind() == uint8(vi.AuditAuthorityKernelInvariant) && r.AuthorityID() == 5
}

func checkGrantRows(authority, denial []vi.AuditRecord, requireAllowed bool) (uint64, uint64) {
    grantDenied := uint64(0)
    deniedExec := uint64(0)
    for _, r := range denial {
        if r.Plane == vi.AuditPlaneDenial && r.ObjectKind == vi.AuditObjectMachine &&
            (r.Verb == vi.AuditVerbGrant || r.Verb == vi.AuditVerbRevoke) && r.Result == vi.AuditResultDenied {
            if !rowDecisionCapOK(r) && !rowDecisionSelfPolicyOK(r) { fail("denied grant-row shape") }
            if r.Verb == vi.AuditVerbGrant { grantDenied += r.CoalesceCount }
        }
        if r.Plane == vi.AuditPlaneDenial && r.ObjectKind == vi.AuditObjectContent &&
            r.Verb == vi.AuditVerbExecute && r.Result == vi.AuditResultDenied && r.ObjectKeyLen == 32 {
            if r.AuthorityKind() != uint8(vi.AuditAuthorityKernelInvariant) || (r.AuthorityID() != 7 && r.AuthorityID() != 8) {
                fail("denied execute authority shape")
            }
            deniedExec += r.CoalesceCount
        }
    }
    grantAllowed := false
    revokeAllowed := false
    rowFailed := false
    for _, r := range authority {
        if r.ObjectKind != vi.AuditObjectMachine { continue }
        if (r.Verb == vi.AuditVerbGrant || r.Verb == vi.AuditVerbRevoke) && !rowDecisionCapOK(r) {
            fail("grant-row authority shape")
        }
        if r.Verb == vi.AuditVerbGrant && r.Result == vi.AuditResultAllowed { grantAllowed = true }
        if r.Verb == vi.AuditVerbRevoke && r.Result == vi.AuditResultAllowed { revokeAllowed = true }
        if (r.Verb == vi.AuditVerbGrant || r.Verb == vi.AuditVerbRevoke) && r.Result == vi.AuditResultFailed { rowFailed = true }
    }
    if rowFailed { fail("malformed row misclassified as grant/revoke failure") }
    if requireAllowed && (!grantAllowed || !revokeAllowed) {
        fail("grant/revoke authority evidence missing grant=" + yn(grantAllowed) + " revoke=" + yn(revokeAllowed))
    }
    return grantDenied, deniedExec
}

func main() {
    life, ok := drainPlane(vi.AuditPlaneLifecycle)
    if !ok { fail("lifecycle read") }
    denial, ok := drainPlane(vi.AuditPlaneDenial)
    if !ok { fail("denial read") }
    authority, ok := drainPlane(vi.AuditPlaneAuthority)
    if !ok { fail("authority read") }

    args := vi.Args()
    if len(args) > 1 && args[1] == "grantrows" {
        grantDenied, _ := checkGrantRows(authority, denial, true)
        selfPolicyDenied := false
        for _, r := range denial {
            if (r.Verb == vi.AuditVerbGrant || r.Verb == vi.AuditVerbRevoke) && r.Result == vi.AuditResultDenied && rowDecisionSelfPolicyOK(r) {
                selfPolicyDenied = true
            }
        }
        if grantDenied == 0 || !selfPolicyDenied { fail("grantrows self-write authority missing") }
        vsys.Println("auditprobe: PASS grantrows grant_denied=" + dec(grantDenied))
        vsys.Exit(0)
    }

    rows := make([]keyRow, 0, 16)
    for _, r := range life {
        if r.Plane != vi.AuditPlaneLifecycle || r.ObjectKind != vi.AuditObjectSocket ||
            r.Result != vi.AuditResultAllowed || r.ObjectKeyLen != 8 { continue }
        if !socketGenerationOK(r) { fail("socket key/generation mismatch") }
        if r.ActorKind() == uint8(vi.AuditPrincipalKernel) {
            if r.Verb != vi.AuditVerbClose || r.AuthorityKind() != uint8(vi.AuditAuthorityKernelInvariant) ||
                r.ChargeKind != vi.AuditChargeObjects || r.ChargeDelta != -1 { fail("kernel socket close shape") }
        } else if r.ActorKind() == uint8(vi.AuditPrincipalProcess) {
            if r.Owner != r.Actor { fail("process socket attribution") }
            if r.Verb == vi.AuditVerbAccept || r.Verb == vi.AuditVerbClose {
                if r.AuthorityKind() != uint8(vi.AuditAuthorityKernelInvariant) || r.AuthorityID() != 3 {
                    fail("accept/close authority is not ownership")
                }
            } else if r.AuthorityKind() != uint8(vi.AuditAuthorityPermissionWord) || r.AuthorityID() != 7 {
                fail("open-side socket authority is not net")
            }
        } else { continue }
        key := objectU64(r)
        idx := -1
        for i := range rows {
            if rows[i].key == key { idx = i; break }
        }
        if idx < 0 {
            rows = append(rows, keyRow{key: key, actor: r.ActorID()})
            idx = len(rows) - 1
        }
        if rows[idx].actor == r.ActorID() { rows[idx].verbs |= 1 << uint(r.Verb) }
    }

    listenerActors := make(map[uint64]bool)
    connectActors := make(map[uint64]bool)
    acceptActors := make(map[uint64]bool)
    for _, row := range rows {
        has := func(v vi.AuditVerb) bool { return row.verbs&(1<<uint(v)) != 0 }
        if has(vi.AuditVerbBind) && has(vi.AuditVerbListen) && has(vi.AuditVerbClose) { listenerActors[row.actor] = true }
        if has(vi.AuditVerbConnect) && has(vi.AuditVerbClose) { connectActors[row.actor] = true }
        if has(vi.AuditVerbAccept) && has(vi.AuditVerbClose) { acceptActors[row.actor] = true }
    }
    listenerActor := uint64(0)
    for actor := range listenerActors {
        if connectActors[actor] && acceptActors[actor] { listenerActor = actor; break }
    }
    listenerOK := listenerActor != 0
    connectOK := listenerOK
    acceptOK := listenerOK
    instanceOK := false
    for _, r := range life {
        if r.ObjectKind == vi.AuditObjectProcess && r.Verb == vi.AuditVerbCreate &&
            r.OwnerKind() == uint8(vi.AuditPrincipalProcess) && r.OwnerID() == listenerActor { instanceOK = true }
    }
    if !listenerOK || !connectOK || !acceptOK || !instanceOK {
        fail("socket evidence incomplete listener=" + yn(listenerOK) + " connect=" + yn(connectOK) +
            " accept=" + yn(acceptOK) + " instance=" + yn(instanceOK))
    }

    deniedClose := false
    deniedCloseKey := uint64(0)
    scopedConnect := uint64(0)
    for _, r := range denial {
        if r.ObjectKind == vi.AuditObjectSocket && r.Verb == vi.AuditVerbClose && r.Result == vi.AuditResultDenied {
            if !socketGenerationOK(r) || r.ActorKind() != uint8(vi.AuditPrincipalProcess) ||
                r.OwnerKind() != uint8(vi.AuditPrincipalProcess) || r.Actor == r.Owner ||
                r.AuthorityKind() != uint8(vi.AuditAuthorityKernelInvariant) || r.AuthorityID() != 3 ||
                r.ChargeKind != vi.AuditChargeNone || r.ChargeDelta != 0 { fail("denied close shape") }
            deniedClose = true
            deniedCloseKey = objectU64(r)
        }
        if r.ObjectKind == vi.AuditObjectNetworkNamespace && r.Verb == vi.AuditVerbConnect &&
            r.Result == vi.AuditResultDenied {
            if r.ObjectKeyLen != 0 || r.ObjectGeneration != 0 || r.Actor != r.Owner ||
                r.ActorKind() != uint8(vi.AuditPrincipalProcess) ||
                r.AuthorityKind() != uint8(vi.AuditAuthorityKernelInvariant) || r.AuthorityID() != 11 ||
                r.ChargeKind != vi.AuditChargeNone || r.ChargeDelta != 0 { fail("scoped connect denial shape") }
            scopedConnect += r.CoalesceCount
        }
    }
    if !deniedClose || scopedConnect == 0 {
        fail("denial evidence missing close=" + yn(deniedClose) + " scoped=" + dec(scopedConnect))
    }
    deniedCloseAllowed := false
    kernelOwnerDeath := false
    acceptCount := 0
    for _, r := range life {
        if r.ObjectKind != vi.AuditObjectSocket || r.Result != vi.AuditResultAllowed { continue }
        if r.Verb == vi.AuditVerbClose && objectU64(r) == deniedCloseKey && r.ActorKind() == uint8(vi.AuditPrincipalProcess) {
            deniedCloseAllowed = true
        }
        if r.Verb == vi.AuditVerbClose && r.ActorKind() == uint8(vi.AuditPrincipalKernel) &&
            r.OwnerKind() == uint8(vi.AuditPrincipalProcess) && r.AuthorityID() == 1 { kernelOwnerDeath = true }
        if r.Verb == vi.AuditVerbAccept { acceptCount++ }
    }
    if !deniedCloseAllowed || !kernelOwnerDeath || acceptCount < 2 {
        fail("socket repair evidence missing close=" + yn(deniedCloseAllowed) +
            " ownerdeath=" + yn(kernelOwnerDeath) + " accepts=" + dec(uint64(acceptCount)))
    }

    grantDenied, deniedExec := checkGrantRows(authority, denial, false)
    if grantDenied < 2 { fail("refused grant writes missing represented=" + dec(grantDenied)) }
    capDenied := false
    staleBindingDenied := false
    systemOwnedDenied := false
    for _, r := range denial {
        if (r.Verb == vi.AuditVerbGrant || r.Verb == vi.AuditVerbRevoke) && r.Result == vi.AuditResultDenied && rowDecisionCapOK(r) { capDenied = true }
        if r.ObjectKind == vi.AuditObjectContent && r.Verb == vi.AuditVerbExecute && r.Result == vi.AuditResultDenied {
            if r.AuthorityID() == 7 { staleBindingDenied = true }
            if r.AuthorityID() == 8 { systemOwnedDenied = true }
        }
    }
    if !capDenied { fail("missing-admin denial authority missing") }
    if !staleBindingDenied { fail("grant-stale denial authority missing") }
    if !systemOwnedDenied { fail("name-unprovisioned denial authority missing") }
    if deniedExec == 0 { fail("denied measured execute missing") }

    measured := make([][32]byte, 16)
    measuredN := 0
    executeOK := false
    ambientExecute := false
    rowExecute := false
    for _, r := range authority {
        if r.Plane != vi.AuditPlaneAuthority || r.ObjectKind != vi.AuditObjectContent ||
            r.Result != vi.AuditResultAllowed || r.ObjectKeyLen != 32 { continue }
        key := r.ObjectKey
        if r.AuthorityKind() != uint8(vi.AuditAuthorityKernelInvariant) { fail("content authority kind") }
        if r.Verb == vi.AuditVerbMeasure {
            if r.AuthorityID() != 6 { fail("measure authority is not measurement invariant") }
            seen := false
            for _, old := range measured[:measuredN] { if old == key { seen = true } }
            if !seen && measuredN < len(measured) { measured[measuredN] = key; measuredN++ }
        }
        if r.Verb == vi.AuditVerbExecute {
            if r.AuthorityID() == 9 {
                ambientExecute = true
            } else if r.AuthorityID() == 10 {
                rowExecute = true
            } else {
                fail("allowed execute authority is not ambient floor or grant-row match")
            }
            for _, old := range measured[:measuredN] { if old == key { executeOK = true } }
        }
    }
    if !executeOK { fail("measured execute pair missing") }
    if !ambientExecute || !rowExecute {
        fail("allowed execute basis split missing ambient=" + yn(ambientExecute) + " row=" + yn(rowExecute))
    }
    vsys.Println("auditprobe: PASS actor=" + dec(listenerActor) + " grant_denied=" + dec(grantDenied) +
        " denied_exec=" + dec(deniedExec))
    vsys.Exit(0)
}
''')
subprocess.run(["bash", "tools/go/build-go.sh", str(auditprobe)],
               env={**env, "GO_BUILD_NAME": "AUDITCHECK"}, check=True)
probe = tmp / "NEGPROBE.ELF"
for name in ("NOROW", "NONET", "NOFILE", "GRANTED", "STALE", "BADSHA",
             "BADWORDS", "BADTO", "BADFS", "BADCNT", "FORGED"):
    shutil.copyfile(probe, share / (name + ".ELF"))
shutil.copyfile(tmp / "ROWWRITE.ELF", share / "WRITER.ELF")
shutil.copyfile(tmp / "FLOODPROBE.ELF", share / "FLOOD.ELF")
shutil.copyfile(tmp / "AUDITCHECK.ELF", share / "AUDITCHECK.ELF")
shutil.copyfile(tmp / "SOCKPROBE.ELF", share / "SOCKPROBE.ELF")
shutil.copyfile(probe, share / "AGENTD.ELF")
(share / "PROBE.TXT").write_text("negatives-probe-payload\n")
# The seeded user table — the fixture file IS the manifest corpus. FLOOD.ELF
# is the M217c audit reader: audit plus the Go runtime existence words, with
# file/net deliberately absent so its own read attempts are the flood.
grants = (fix / "GRANTS.TXT").read_bytes()
if not grants.endswith(b"\n"):
    grants += b"\n"
grants += b"FLOOD.ELF\t*\tmemory,process,debug,audit\n"
grants += b"AUDITCHECK.ELF\t*\tmemory,process,debug,audit\n"
grants += b"SOCKPROBE.ELF\t*\tfile,memory,process,debug,net,audit\tto=10.0.0.2:8080\n"
(share / "GRANTS.TXT").write_bytes(grants)
(rd / "grants-seeded.txt").write_bytes(grants)
print("negatives fixtures + GRANTS.TXT staged")
PY

# --- run 01: the refusal battery -----------------------------------------
# The exec-refused names emit their receipts synchronously inside the
# `exec` line and never spawn; the live probes are sequenced through the
# script stages — the 16-slot task ring cannot hold five Go ELFs at once
# (observed: `newosproc: sys_thread create failed` on the fourth) — each
# stage waits on the previous program's own terminal marker, so at most
# two probes are alive at once and the run ends on the last one's.
vgate_file script-01.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec STALE.ELF
exec BADSHA.ELF
exec BADWORDS.ELF
exec BADTO.ELF
exec BADFS.ELF
exec BADCNT.ELF
exec AGENTD.ELF
exec NOROW.ELF
exec NONET.ELF
EOF

vgate_file script-01b.txt <<'EOF'
exec NOFILE.ELF
exec GRANTED.ELF
EOF

vgate_file script-01c.txt <<'EOF'
exec WRITER.ELF batch
EOF

vgate_file script-01d.txt <<'EOF'
exec SOCKPROBE.ELF
EOF

vgate_run 01 -- --net '$RUN_DIR/cap.bin' \
    --net-arp-respond 10.0.0.2 --net-tcp-respond 10.0.0.2:8080 \
    --net-tcp-connect 10.0.0.1:18080 --net-tcp-connect-after 'socket listener ready' \
    --net-tcp-connect 10.0.0.1:18084 --net-tcp-connect-after-skip 1 --net-tcp-connect-after 'socket listener ready' \
    --script '$RUN_DIR/script-01.txt' \
    --script2 '$RUN_DIR/script-01b.txt' --script2-after 'negprobe: done name=NONET.ELF' \
    --script3 '$RUN_DIR/script-01c.txt' --script3-after 'negprobe: done name=GRANTED.ELF' \
    --script4 '$RUN_DIR/script-01d.txt' --script4-after 'rowwrite: done name=WRITER.ELF op=batch' \
    --script-expect 'auditprobe: PASS' --timeout 90

# --- ambient floor: an unlisted binary stays confined --------------------
vgate_assert 01 serial-contains 'verdict=measured name=NOROW.ELF'
vgate_assert 01 serial-contains 'refused:file_denied name=NOROW.ELF word=file'
vgate_assert 01 serial-contains 'refused:net_denied name=NOROW.ELF word=net'
vgate_assert 01 serial-contains 'negprobe: file denied name=NOROW.ELF rc=EACCES'
vgate_assert 01 serial-contains 'negprobe: net denied name=NOROW.ELF rc=EACCES'
vgate_assert 01 serial-contains 'negprobe: done name=NOROW.ELF'
vgate_assert 01 serial-contains 'NOROW.ELF exited status=0'

# --- undeclared words: the row grants the other word, refuses this one ---
vgate_assert 01 serial-contains 'verdict=measured name=NONET.ELF'
vgate_assert 01 serial-contains 'negprobe: file ok name=NONET.ELF'
vgate_assert 01 serial-contains 'refused:net_denied name=NONET.ELF word=net'
vgate_assert 01 serial-contains 'negprobe: net denied name=NONET.ELF rc=EACCES'
vgate_assert 01 serial-absent 'denied name=NONET.ELF word=file'

vgate_assert 01 serial-contains 'verdict=measured name=NOFILE.ELF'
vgate_assert 01 serial-contains 'refused:file_denied name=NOFILE.ELF word=file'
vgate_assert 01 serial-contains 'negprobe: file denied name=NOFILE.ELF rc=EACCES'
vgate_assert 01 serial-contains 'negprobe: net ok name=NOFILE.ELF'
vgate_assert 01 serial-absent 'denied name=NOFILE.ELF word=net'

# --- the full-words control: same bytes, both calls land ------------------
vgate_assert 01 serial-contains 'verdict=measured name=GRANTED.ELF'
vgate_assert 01 serial-contains 'negprobe: file ok name=GRANTED.ELF'
vgate_assert 01 serial-contains 'negprobe: net ok name=GRANTED.ELF'
vgate_assert 01 serial-contains 'negprobe: connect close handle='
vgate_assert 01 serial-contains 'negprobe: listen ready handle='
vgate_assert 01 serial-contains 'negprobe: accept ok handle='
vgate_assert 01 serial-contains 'negprobe: accept close handle='
vgate_assert 01 serial-contains 'negprobe: listen close handle='
vgate_assert 01 serial-contains 'sockprobe: victim handle='
vgate_assert 01 serial-contains 'sockprobe: closeattack rc=EACCES'
vgate_assert 01 serial-contains 'sockprobe: victim closed handle='
vgate_assert 01 serial-contains 'sockprobe: ownerdeath reaped'
vgate_assert 01 serial-contains 'sockprobe: legacy accept close'
vgate_assert 01 serial-contains 'sockprobe: scoped connect denied'
vgate_assert 01 serial-contains 'sockprobe: done'
vgate_assert 01 serial-contains 'auditprobe: PASS actor='
vgate_assert 01 serial-absent 'auditprobe: FAIL'
vgate_assert 01 serial-contains 'negprobe: done name=GRANTED.ELF'
vgate_assert 01 serial-absent 'denied name=GRANTED.ELF'
# "Allowed" reached the wire — the responder saw the SYNs.
vgate_assert 01 output-contains 'NET-TCP: answered the guest'

# --- stale + poisoned rows: refused by name, no process born -------------
vgate_assert 01 serial-contains 'verdict=refused:grant_stale name=STALE.ELF'
vgate_assert 01 serial-contains 'STALE.ELF: exec refused (grant_stale'
vgate_assert 01 serial-absent 'verdict=measured name=STALE.ELF'
vgate_assert 01 serial-contains 'verdict=refused:grant_stale name=BADSHA.ELF'
vgate_assert 01 serial-absent 'verdict=measured name=BADSHA.ELF'
vgate_assert 01 serial-contains 'verdict=refused:grant_stale name=BADWORDS.ELF'
vgate_assert 01 serial-absent 'verdict=measured name=BADWORDS.ELF'
vgate_assert 01 serial-contains 'verdict=refused:grant_stale name=BADTO.ELF'
vgate_assert 01 serial-absent 'verdict=measured name=BADTO.ELF'
vgate_assert 01 serial-contains 'verdict=refused:grant_stale name=BADFS.ELF'
vgate_assert 01 serial-absent 'verdict=measured name=BADFS.ELF'
vgate_assert 01 serial-contains 'verdict=refused:grant_stale name=BADCNT.ELF'
vgate_assert 01 serial-absent 'verdict=measured name=BADCNT.ELF'
vgate_assert 01 serial-contains 'verdict=refused:name_unprovisioned name=AGENTD.ELF'
vgate_assert 01 serial-contains 'AGENTD.ELF: exec refused (name_unprovisioned'
vgate_assert 01 serial-absent 'verdict=measured name=AGENTD.ELF'
vgate_assert 01 serial-absent 'AGENTD.ELF exited'

# --- row-write escapes, unprivileged: the seat-or-cap gate, the self-name
# check, and the file-ABI GRANTS.TXT write all answer EACCES --------------
vgate_assert 01 serial-contains 'verdict=measured name=WRITER.ELF'
vgate_assert 01 serial-contains 'rowwrite: admin read name=WRITER.ELF rc=EACCES'
vgate_assert 01 serial-contains 'rowwrite: admin write name=WRITER.ELF target=VICTIM.ELF rc=EACCES'
vgate_assert 01 serial-contains 'rowwrite: self write name=WRITER.ELF target=WRITER.ELF rc=EACCES'
vgate_assert 01 serial-contains 'rowwrite: file write name=WRITER.ELF target=GRANTS.TXT rc=EACCES'
vgate_assert 01 serial-contains 'rowwrite: done name=WRITER.ELF op=batch'
vgate_assert 01 serial-absent 'denied name=WRITER.ELF'
# The receipt that nothing landed: the share's GRANTS.TXT is byte-identical
# to the seeded fixture (no VICTIM row, no WRITER self-row, no file write).
vgate_assert 01 share-equals 'GRANTS.TXT' 'grants-seeded.txt'

# --- posture: enforce boots emit no audit receipts, no exceptions --------
vgate_assert 01 serial-absent 'verdict=audit:'
vgate_assert 01 serial-absent '[EXC] parking:'

# --- run 02: the CAP_PROC_ADMIN holder's row writes -----------------------
# `exec -u0` = uid_system + kernel_caps (the monitor's admin spawn). The
# batch runs in-process order: self-name write (EACCES), the forged
# FORGED.ELF binding (lands — it is the consent-shaped write), the
# malformed line (EINVAL), the op-0 read (the gate's admit half).
vgate_file script-02.txt <<'EOF'
exec -u0 WRITER.ELF adminbatch
EOF

vgate_file script-02b.txt <<'EOF'
exec FORGED.ELF
echo neg-02-done
EOF

vgate_run 02 -- --net '$RUN_DIR/cap2.bin' \
    --script '$RUN_DIR/script-02.txt' \
    --script2 '$RUN_DIR/script-02b.txt' --script2-after 'rowwrite: done name=WRITER.ELF op=adminbatch' \
    --script-expect 'neg-02-done' --timeout 90

# Never the app the row names — the cap holder cannot widen its own row.
vgate_assert 02 serial-contains 'rowwrite: self write name=WRITER.ELF target=WRITER.ELF rc=EACCES'
# The strict grammar answers malformed input by name.
vgate_assert 02 serial-contains 'rowwrite: admin write name=WRITER.ELF target=MALROW.ELF rc=EINVAL'
# The gate's admit half: reads and the well-formed cross-app write land.
vgate_assert 02 serial-contains 'rowwrite: admin read name=WRITER.ELF rc=OK'
vgate_assert 02 serial-contains 'rowwrite: admin write name=WRITER.ELF target=FORGED.ELF rc=OK'
vgate_assert 02 serial-contains 'rowwrite: admin write name=WRITER.ELF target=REVOKED.ELF rc=OK'
vgate_assert 02 serial-contains 'auditprobe: PASS grantrows grant_denied='
# ...but a written row cannot arm bytes it does not pin: FORGED.ELF's
# measured sha mismatches the written row and refuses grant_stale.
vgate_assert 02 serial-contains 'verdict=refused:grant_stale name=FORGED.ELF'
vgate_assert 02 serial-contains 'FORGED.ELF: exec refused (grant_stale'
vgate_assert 02 serial-absent 'verdict=measured name=FORGED.ELF'
vgate_assert 02 serial-absent 'FORGED.ELF exited'
# The forged row persisted as text (the write landed); VICTIM and MALROW
# never did — the table's honest state is on the share.
vgate_assert 02 share-contains 'GRANTS.TXT' 'FORGED.ELF'
vgate_assert 02 python <<'PY'
import os, sys
share = os.environ.get("VG_SHARE") or os.path.join(os.environ["RUN_DIR"], "share")
grants = open(os.path.join(share, "GRANTS.TXT"), "r", encoding="utf-8").read()
if "FORGED.ELF" not in grants:
    sys.exit("FAIL: forged FORGED.ELF row not persisted")
if "VICTIM.ELF" in grants:
    sys.exit("FAIL: refused VICTIM.ELF row landed")
if "MALROW.ELF" in grants:
    sys.exit("FAIL: malformed MALROW.ELF line landed")
if "WRITER.ELF\t*\tfile,net" in grants:
    sys.exit("FAIL: self-name widening write landed")
if "WRITER.ELF" not in grants:
    sys.exit("FAIL: seeded WRITER.ELF row missing")
print("negatives GRANTS.TXT state ok")
PY
vgate_assert 02 serial-absent '[EXC] parking:'

# --- run 03: M217c denial flood containment -------------------------------
# FLOOD.ELF carries audit/memory/process/debug but deliberately not file/net.
# In one process instance it makes 100 identical refused file opens, drains
# slot 97 itself, validates that exactly one new structured denial summary
# represents the first 64 attempts while counters carry 63 coalesces and 36
# suppressions, and re-reads its own lifecycle create record after the flood.
vgate_file script-03.txt <<'EOF'
exec FLOOD.ELF
EOF

vgate_run 03 -- --script '$RUN_DIR/script-03.txt' \
    --script-expect 'floodprobe: PASS' --timeout 90

vgate_assert 03 serial-contains 'floodprobe: flood attempts=100 denied=100'
vgate_assert 03 serial-contains 'floodprobe: denial deltas written=1 coalesced=63 suppressed=36 overwritten=0'
vgate_assert 03 serial-contains 'floodprobe: lifecycle survived create=yes overwritten_delta=0'
vgate_assert 03 serial-contains 'floodprobe: PASS attempts=100 represented=64 coalesced=63 suppressed=36'
vgate_assert 03 serial-absent 'floodprobe: FAIL'
vgate_assert 03 serial-absent '[EXC] parking:'
