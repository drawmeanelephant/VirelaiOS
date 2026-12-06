# live-fs.spec -- host-share storage (M34 HF6): run A writes
# hello.txt, lists it [host], cats it, lists the seeded subdir, and
# hits the honest 2 KiB direct-read cap; run B fresh-boots the SAME
# share and still lists + prints the file; the host-disk bytes are
# the ground truth. The ANSI-tailed script-expects ride $'...'
# (the merged wave-1a n8 pattern).
# Mirrors tools/verify-live-fs.sh (issue #740). Two harness notes:
# per-TAG efi-vars rm (legacy reuses A's store in B -- neutral for
# file paths) and no inter-run sleep (local APFS needs none).
# M134d (#2762) adds the K=3 acceptance journey: `absent` boots with no
# --data-disk (the pinned host mtime at EL0, the mount-table rows
# enumerated, /disk named not_mounted), `mounted` opts /disk in
# (journaled write, read-back, FLUSH), `corrupt` boots the
# inode-checksum fixture (the M134c mount-time check refuses it by
# name). REPEAT SEMANTICS: vgate_repeat 3 re-runs EVERY leg; the armed
# share and vlfs.img persist across iterations, so each write is an
# idempotent whole-file replace and each refusal deterministic. Legs
# end on `m134d-done`, a marker only the probe ELF prints -- exec
# ordering is proven, never assumed. M221a parity: `absent` also arms
# --virtio-fs, so its metadata/statfs/facts assertions exercise FUSE while
# the custom queue still carries bulk vf traffic; later legs omit it and
# repeat the facts/free-space assertions on the legacy channel.

vgate_name live-fs "write/ls/cat persist through reboot on the host share on VZ + M134d storage acceptance journey K=3"
vgate_share arm
vgate_runner_flags -Xswiftc -DSPIKE
vgate_fmt boot/src/*.zig kernel/src/*.zig build.zig
vgate_repeat 3 PAIRS

vgate_setup_python <<'PY'
import os
rd = os.environ["RUN_DIR"]
share = os.environ.get("VG_SHARE") or os.path.join(rd, "share")
os.makedirs(os.path.join(share, "sub"), exist_ok=True)
os.makedirs(os.path.join(share, "sub", "deeper"), exist_ok=True)
open(os.path.join(share, "sub", "hello.txt"), "w").write("hello from the seeded share")
open(os.path.join(share, "sub", "big.txt"), "wb").write(bytes((i * 7 + 3) & 0xff for i in range(4000)))
open(os.path.join(share, "sub", "deeper", "nested.txt"), "w").write("nested level 2\n")
print("fs fixtures ok")
PY

vgate_file script-A.txt <<'EOF'
write hello.txt hello world
ls
cat hello.txt
ls sub
cat sub/big.txt
version
EOF

vgate_file script-B.txt <<'EOF'
ls
cat hello.txt
version
EOF

vgate_run A -- --script '$RUN_DIR/script-A.txt' --script-expect $'direct read caps at 0x0000000000000800 bytes\n\x1b[31mvirelai> ' --timeout 40
vgate_run B -- --script '$RUN_DIR/script-B.txt' --script-expect $'hello world\n\x1b[32mvirelai> ' --timeout 40

vgate_assert A serial-contains 'write: ok (persisted'
vgate_assert A serial-contains 'ls: host=0x'
vgate_assert A serial-contains '  hello.txt'
vgate_assert A serial-contains 'ls: sub entries=0x'
vgate_assert A serial-contains 'direct read caps at 0x0000000000000800'
vgate_assert A serial-contains 'hello world'
vgate_assert A serial-contains 'vf: probe 32k ok'
vgate_assert B serial-contains 'ls: host=0x'
vgate_assert B serial-contains '  hello.txt'
vgate_assert B serial-contains 'hello world'
vgate_assert B serial-contains 'vf: probe 32k ok'
vgate_assert B python <<'PY'
import os, sys
# HF6-DISK: hello.txt on the host share still carries the exact bytes
# (legacy compares $(cat) ==, which strips trailing newlines).
p = os.path.join(os.environ["VG_SHARE"], "hello.txt")
try:
    data = open(p, "rb").read()
except OSError:
    sys.exit("FAIL: hello.txt missing from the host share")
if data.rstrip(b"\n") != b"hello world":
    sys.exit("FAIL: hello.txt content off: %r" % data[:40])
print("fs host-disk ok")
PY

# --- M134d (#2762): the storage acceptance journey -------------------------
#
# One probe ELF answers both EL0 surfaces the card names: the pinned host
# mtime and ctime (the slot-79 op-0 stat record — mtime_sec rides wire
# offset 48, the M134a v2 STAT; ctime_sec offset 64, filled from the
# M160a v3 STAT) and the kernel mount table (the slot-27
# dir_list("/") rows — the reserved triple {state, kind, flags} decoded
# to the M134b names). It prints m134d-done last, so --script-expect on
# that marker is the graded run end: the VM stops only after every
# evidence line the asserts read.

vgate_file m134d.zig <<'EOF'
// M134d probe: stat /host/pinned-mtime.txt through the metadata syscall
// (slot 79 op 0; the record carries mtime at offset 48, ctime at 64) and
// enumerate the mount table through sys_dir_list("/") (slot 27; 40-byte
// rows whose reserved triple is {state, kind, flags}). Prints
// m134d-done last.
fn svc6(num: u64, a0: u64, a1: u64, a2: u64, a3: u64, a4: u64, a5: u64) i64 {
    var res: i64 = undefined;
    asm volatile ("svc #0"
        : [res] "={x0}" (res),
        : [num] "{x8}" (num),
          [a0] "{x0}" (a0),
          [a1] "{x1}" (a1),
          [a2] "{x2}" (a2),
          [a3] "{x3}" (a3),
          [a4] "{x4}" (a4),
          [a5] "{x5}" (a5),
        : .{ .memory = true });
    return res;
}

fn puts(s: []const u8) void {
    _ = svc6(1, 1, @intFromPtr(s.ptr), s.len, 0, 0, 0);
}

fn pnum(v: u64) void {
    var buf: [20]u8 = undefined;
    var i: usize = 20;
    var x = v;
    while (true) {
        i -= 1;
        buf[i] = @intCast('0' + x % 10);
        x /= 10;
        if (x == 0) break;
    }
    puts(buf[i..]);
}

fn u64le(b: []const u8) u64 {
    var v: u64 = 0;
    var i: usize = 0;
    while (i < 8) : (i += 1) v |= @as(u64, b[i]) << @intCast(8 * i);
    return v;
}

fn stateWord(s: u8) []const u8 {
    return switch (s) {
        0 => "not_mounted",
        1 => "mounted",
        else => "?",
    };
}

fn kindWord(k: u8) []const u8 {
    return switch (k) {
        1 => "share",
        2 => "vlfs",
        3 => "block",
        4 => "fat32",
        else => "?",
    };
}

fn accWord(f: u8) []const u8 {
    return if (f & 1 != 0) "ro" else "rw";
}

var line: [96]u8 = undefined;
var line_len: usize = 0;

fn push(s: []const u8) void {
    @memcpy(line[line_len..][0..s.len], s);
    line_len += s.len;
}

fn emitLine() void {
    puts(line[0..line_len]);
    line_len = 0;
}

var wire: [96]u8 align(8) = @splat(0);
var mrows: [16 * 40]u8 align(8) = @splat(0);
var facts: [32]u8 align(8) = @splat(0);

// M160b: one slot-79 op-15 facts record — flags[0] birth, flags[1]
// alloc; absent facts print `?` alongside their cleared flag.
fn emitFacts() void {
    const flags = @as(u32, facts[0]) | @as(u32, facts[1]) << 8 |
        @as(u32, facts[2]) << 16 | @as(u32, facts[3]) << 24;
    puts("alloc=");
    if (flags & 2 != 0) pnum(u64le(facts[24..32])) else puts("?");
    puts(" birth=");
    if (flags & 1 != 0) pnum(u64le(facts[8..16])) else puts("?");
    puts("\n");
}

export fn _start() void {
    const rc = svc6(79, 0, @intFromPtr("/host"), 5, @intFromPtr("pinned-mtime.txt"), 16, @intFromPtr(&wire));
    puts("m134d-stat rc=");
    if (rc < 0) {
        pnum(@bitCast(-rc));
        puts(" mtime_sec=? ctime_sec=?\n");
    } else {
        puts("0 mtime_sec=");
        pnum(u64le(wire[48..56]));
        puts(" ctime_sec=");
        pnum(u64le(wire[64..72]));
        puts("\n");
    }
    const n = svc6(27, @intFromPtr("/"), 1, @intFromPtr(&mrows), 16, 0, 0);
    if (n < 0) {
        puts("m134d-mounts rc=-");
        pnum(@bitCast(-n));
        puts("\n");
    } else {
        puts("m134d-mounts n=");
        pnum(@intCast(n));
        puts("\n");
        var i: usize = 0;
        while (i < n) : (i += 1) {
            const row = mrows[i * 40 ..][0..40];
            var e: usize = 0;
            while (e < 32 and row[e] != 0) : (e += 1) {}
            // One write per row: the virtio-console TX posts every staged
            // chunk as its own descriptor, and mid-line bursts can lose a
            // unit on a contended device — a single post keeps the row
            // atomic on the wire.
            push("m134d-mount ");
            push(row[0..e]);
            push(" ");
            push(stateWord(row[37]));
            push(" ");
            push(kindWord(row[38]));
            push(" ");
            push(accWord(row[39]));
            push("\n");
            emitLine();
        }
    }
    // M160b: slot 37 per mount row — 0 host, 1 disk (ENOENT unmounted).
    const hf = svc6(37, 0, 0, 0, 0, 0, 0);
    const df = svc6(37, 1, 0, 0, 0, 0, 0);
    puts("m134d-free host=");
    if (hf < 0) {
        puts("rc=-");
        pnum(@bitCast(-hf));
    } else {
        pnum(@intCast(hf));
    }
    puts(" disk=");
    if (df == -6) {
        puts("ENOENT");
    } else if (df < 0) {
        puts("rc=-");
        pnum(@bitCast(-df));
    } else {
        pnum(@intCast(df));
    }
    puts("\n");
    // M160b: slot-79 op 15 — /host's STAT v3 birth+alloc, /disk's inode
    // alloc (no birth). The staged M134D.TXT is the mounted leg's file.
    const frc = svc6(79, 15, @intFromPtr("/host"), 5, @intFromPtr("pinned-mtime.txt"), 16, @intFromPtr(&facts));
    puts("m134d-facts ");
    if (frc < 0) {
        puts("rc=-");
        pnum(@bitCast(-frc));
        puts("\n");
    } else {
        emitFacts();
    }
    const drc = svc6(79, 15, @intFromPtr("/disk"), 5, @intFromPtr("M134D.TXT"), 9, @intFromPtr(&facts));
    puts("m134d-dfacts ");
    if (drc < 0) {
        puts("rc=-");
        pnum(@bitCast(-drc));
        puts("\n");
    } else {
        emitFacts();
    }
    puts("m134d-done\n");
    _ = svc6(3, 0, 0, 0, 0, 0, 0);
    unreachable;
}
EOF

vgate_file script-absent.txt <<'EOF'
vf ls /disk
vf cat /disk/M134D.TXT
exec M134D.ELF
EOF

vgate_file script-audit.txt <<'EOF'
exec AUDITPROBE.ELF
EOF

vgate_file script-mounted.txt <<'EOF'
vf ls /disk
write /disk/M134D.TXT m134d storage acceptance
vf cat /disk/M134D.TXT
vf fsync /disk
exec M134D.ELF
EOF

vgate_file script-corrupt.txt <<'EOF'
vf ls /disk
vf cat /disk/M134D.TXT
exec M134D.ELF
EOF

vgate_setup_python <<'PY'
import os, subprocess, sys
from pathlib import Path

run_dir = os.environ["RUN_DIR"]
share = os.path.join(run_dir, "share")

# A pinned mtime the guest-side stat can check byte-for-byte (the M134a
# pinned fixture, same epoch live-vf's m134 leg pins).
pinned = os.path.join(share, "pinned-mtime.txt")
with open(pinned, "w") as f:
    f.write("pinned\n")
os.utime(pinned, ns=(1_700_000_123_000_000_000, 1_700_000_123_000_000_000))

# The two data-disk images: the golden empty 16 MiB VLFS volume for leg
# `mounted`, the committed inode-checksum corrupt fixture for leg
# `corrupt` (the .regions format: "bytes N" then <offset> <hex> runs).
def regions_to_img(name):
    img = None
    src = Path("kernel/src/vlfs/testdata") / name
    for line in src.read_text().splitlines():
        if not line or line.startswith("#") or line == "vlfs-regions 1":
            continue
        if line.startswith("bytes "):
            img = bytearray(int(line[6:]))
            continue
        off, hexs = line.split(" ", 1)
        img[int(off):int(off) + len(hexs) // 2] = bytes.fromhex(hexs)
    assert img is not None and len(img) == 16 * 1024 * 1024
    return bytes(img)

Path(run_dir, "vlfs.img").write_bytes(regions_to_img("empty-16m.regions"))
print("vlfs.img rebuilt from golden regions")
Path(run_dir, "corrupt.img").write_bytes(regions_to_img("corrupt-inode-checksum.regions"))
print("corrupt.img rebuilt from the inode-checksum fixture")

# Build the stat/mount-table probe ELF onto the share. Raw-ELF exec
# requires the last PT_LOAD writable (kernel/src/elf.zig), so constants
# fold into the RX segment and .data/.bss take their own page (the
# live-vf m134 leg's linker shape).
m134d_src = os.path.join(run_dir, "m134d.zig")
m134d_dst = os.path.join(share, "M134D.ELF")
linker = os.path.join(run_dir, "m134d.ld")
with open(linker, "w") as f:
    f.write("""ENTRY(_start)
SECTIONS {
  . = 0x00400000;
  .text : ALIGN(16) { *(.text .text.*) *(.rodata .rodata.*) }
  . = ALIGN(4096) + 4096;
  .data : ALIGN(16) { *(.data .data.*) }
  .bss : ALIGN(16) { *(.bss .bss.*) }
  /DISCARD/ : { *(.note.*) *(.eh_frame .eh_frame_hdr) *(.ARM.exidx*) }
}
""")
res = subprocess.run([
    "zig", "build-exe", "-target", "aarch64-freestanding-none",
    "-O", "ReleaseSafe", "-fentry=_start", "-fno-PIE",
    "-fsingle-threaded", "-T", linker, m134d_src,
    f"-femit-bin={m134d_dst}"
], capture_output=True, text=True)
if res.returncode != 0:
    print(f"zig build-exe failed: {res.stderr}", file=sys.stderr)
    sys.exit(1)

# M222b (#4094): the durable-plane probe. It performs one ordinary VirtioFS
# create, then rename/delete mutations and one APPLOG-lane create; the only
# record ADR 0062 permits is the first create. GRANTS.TXT names both ELFs:
# mode=enforce would otherwise remove the file word from M134D.ELF too.
os.makedirs(os.path.join(share, "APPLOG"), exist_ok=True)
probe_src = os.path.join(run_dir, "auditprobe.go")
with open(probe_src, "w") as f:
    f.write('''// M222b durable-plane live probe (#4094).
package main

import (
    "encoding/binary"
    "unsafe"

    "virelai/vi"
    "virelai/vsys"
)

// The Go SDK has no pinned-directory wrapper yet. The probe needs op 11
// because that is the exclusive CREATE/MKNOD path whose reply proves the
// created object; ordinary create-open may legitimately ride the unproved
// legacy channel when both host channels are armed.
//
//go:linkname rawsvc6 virelai/vi.syscall6
func rawsvc6(num uintptr, a0, a1, a2, a3, a4, a5 uintptr) int64

func dec(v uint64) string { return vsys.Itoa64(int64(v)) }

func fail(msg string) {
    vsys.Println("auditprobe: FAIL " + msg)
    vsys.Exit(1)
}

func drainPlane(plane vi.AuditPlane, watermark uint64) (vi.AuditBatch, []vi.AuditRecord, bool) {
    var out vi.AuditBatch
    var records []vi.AuditRecord
    wm := watermark
    for step := 0; step < 8; step++ {
        b, rc, err := vi.AuditReadBatch(plane, wm)
        if rc < 0 || err != nil {
            return out, nil, false
        }
        records = append(records, b.Records...)
        out = b
        wm = b.Header.Watermark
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

func selfInstance() uint64 {
    pid32, ok := vi.SelfPid()
    if !ok {
        fail("self pid unavailable")
    }
    _, records, ok := drainPlane(vi.AuditPlaneLifecycle, 0)
    if !ok {
        fail("lifecycle drain")
    }
    pid := uint64(pid32)
    instance := uint64(0)
    for _, r := range records {
        if r.Plane == vi.AuditPlaneLifecycle && r.ObjectKind == vi.AuditObjectProcess &&
            r.Verb == vi.AuditVerbCreate && r.ObjectKeyLen == 8 && objectU64(r) == pid &&
            r.OwnerKind() == uint8(vi.AuditPrincipalProcess) {
            instance = r.OwnerID()
        }
    }
    if instance == 0 {
        fail("own process instance missing")
    }
    return instance
}

func pinOpen(relative string) int64 {
    root := "/host"
    var relPtr uintptr
    if len(relative) != 0 {
        relPtr = uintptr(unsafe.Pointer(unsafe.StringData(relative)))
    }
    return rawsvc6(79, 7,
        uintptr(unsafe.Pointer(unsafe.StringData(root))), uintptr(len(root)),
        relPtr, uintptr(len(relative)), 0)
}

func pinCreate(dir int64, name string) int64 {
    fd := rawsvc6(79, 11, uintptr(dir),
        uintptr(unsafe.Pointer(unsafe.StringData(name))), uintptr(len(name)), 0, 0)
    if fd < 0 {
        return fd
    }
    vi.FileClose(uint32(fd))
    return 0
}

func pinClose(dir int64) {
    _ = rawsvc6(79, 9, uintptr(dir), 0, 0, 0, 0)
}

func hostIdentity(relative string) (uint64, uint64, bool) {
    root := "/host"
    var out [16]byte
    rc := rawsvc6(79, 1,
        uintptr(unsafe.Pointer(unsafe.StringData(root))), uintptr(len(root)),
        uintptr(unsafe.Pointer(unsafe.StringData(relative))), uintptr(len(relative)),
        uintptr(unsafe.Pointer(&out[0])))
    if rc < 0 {
        return 0, 0, false
    }
    return binary.LittleEndian.Uint64(out[0:8]), binary.LittleEndian.Uint64(out[8:16]), true
}

func actorFileCounts(records []vi.AuditRecord, instance uint64) ([]vi.AuditRecord, uint64) {
    var creates []vi.AuditRecord
    forbidden := uint64(0)
    for _, r := range records {
        if r.Plane != vi.AuditPlaneDurable || r.ActorKind() != uint8(vi.AuditPrincipalProcess) || r.ActorID() != instance {
            continue
        }
        if r.ObjectKind == vi.AuditObjectFile && r.Verb == vi.AuditVerbCreate && r.Result == vi.AuditResultAllowed {
            creates = append(creates, r)
            continue
        }
        if r.ObjectKind == vi.AuditObjectFile && (r.Verb == vi.AuditVerbRename || r.Verb == vi.AuditVerbDestroy) {
            forbidden++
        }
    }
    return creates, forbidden
}

func main() {
    instance := selfInstance()
    before, _, ok := drainPlane(vi.AuditPlaneDurable, 0)
    if !ok {
        fail("durable drain before mutations")
    }
    watermark := before.Header.Watermark

    normal := "/host/M222B-AUDIT-A.TMP"
    renamed := "/host/M222B-AUDIT-R.TMP"
    excluded := "/host/APPLOG/AUDITPROBE.LOG"
    _ = vi.FileDelete(normal)
    _ = vi.FileDelete(renamed)
    _ = vi.FileDelete(excluded)

    hostPin := pinOpen("")
    if hostPin < 0 {
        fail("host pin rc=" + vsys.Itoa64(hostPin))
    }
    if rc := pinCreate(hostPin, "M222B-AUDIT-A.TMP"); rc < 0 {
        pinClose(hostPin)
        fail("normal pin-create rc=" + vsys.Itoa64(rc))
    }
    ordinaryFS, ordinaryInode, ok := hostIdentity("M222B-AUDIT-A.TMP")
    pinClose(hostPin)
    if !ok {
        fail("ordinary identity lookup")
    }

    createBatch, createRecords, ok := drainPlane(vi.AuditPlaneDurable, watermark)
    if !ok {
        fail("durable drain after ordinary create")
    }
    watermark = createBatch.Header.Watermark
    creates, forbidden := actorFileCounts(createRecords, instance)
    if len(creates) != 1 {
        fail("ordinary create records=" + dec(uint64(len(creates))))
    }
    if forbidden != 0 {
        fail("ordinary-stage rename/delete records=" + dec(forbidden))
    }
    found := creates[0]
    if found.ObjectKeyLen != 16 {
        fail("file key len=" + dec(uint64(found.ObjectKeyLen)))
    }
    filesystem := binary.LittleEndian.Uint64(found.ObjectKey[0:8])
    inode := binary.LittleEndian.Uint64(found.ObjectKey[8:16])
    if filesystem == 0 || inode == 0 || found.ObjectGeneration == 0 {
        fail("zero file identity")
    }
    if filesystem != ordinaryFS || inode != ordinaryInode {
        fail("ordinary object mismatch")
    }
    if found.OwnerKind() != uint8(vi.AuditPrincipalUID) || found.OwnerID() != 1000 {
        fail("owner is not uid_user")
    }
    if found.AuthorityKind() != uint8(vi.AuditAuthorityPermissionWord) || found.AuthorityID() != 0 {
        fail("authority is not file word")
    }
    if found.ChargeKind != vi.AuditChargeObjects || found.ChargeDelta != 1 {
        fail("create charge")
    }

    if rc := vi.FileRename(normal, renamed); rc < 0 {
        fail("rename rc=" + vsys.Itoa64(rc))
    }
    if rc := vi.FileDelete(renamed); rc < 0 {
        fail("delete rc=" + vsys.Itoa64(rc))
    }
    mutationBatch, mutationRecords, ok := drainPlane(vi.AuditPlaneDurable, watermark)
    if !ok {
        fail("durable drain after rename/delete")
    }
    watermark = mutationBatch.Header.Watermark
    creates, forbidden = actorFileCounts(mutationRecords, instance)
    if len(creates) != 0 || forbidden != 0 {
        fail("rename/delete durable records creates=" + dec(uint64(len(creates))) + " forbidden=" + dec(forbidden))
    }

    appPin := pinOpen("APPLOG")
    if appPin < 0 {
        fail("APPLOG pin rc=" + vsys.Itoa64(appPin))
    }
    if rc := pinCreate(appPin, "AUDITPROBE.LOG"); rc < 0 {
        pinClose(appPin)
        fail("excluded pin-create rc=" + vsys.Itoa64(rc))
    }
    pinClose(appPin)
    _ = vi.FileDelete(excluded)
    _, excludedRecords, ok := drainPlane(vi.AuditPlaneDurable, watermark)
    if !ok {
        fail("durable drain after excluded create")
    }
    creates, forbidden = actorFileCounts(excludedRecords, instance)
    if len(creates) != 0 || forbidden != 0 {
        fail("excluded durable records creates=" + dec(uint64(len(creates))) + " forbidden=" + dec(forbidden))
    }

    vsys.Println("auditprobe: PASS gen=" + dec(found.ObjectGeneration) +
        " fs=" + dec(filesystem) + " inode=" + dec(inode))
    vsys.Exit(0)
}

''')
env = dict(os.environ, TMPDIR=os.path.join(run_dir, "audit-go-build"), GO_BUILD_OUT=os.path.join(run_dir, "audit-go-build"), GO_LDFLAGS_VALUE="-s -w")
os.makedirs(env["TMPDIR"], exist_ok=True)
res = subprocess.run(["bash", "tools/go/build-go.sh", probe_src], env={**env, "GO_BUILD_NAME": "AUDITPROBE"}, capture_output=True, text=True)
if res.returncode != 0:
    print(res.stdout)
    print(res.stderr, file=sys.stderr)
    sys.exit(1)
import shutil
shutil.copyfile(os.path.join(run_dir, "audit-go-build", "AUDITPROBE.ELF"), os.path.join(share, "AUDITPROBE.ELF"))
with open(os.path.join(share, "GRANTS.TXT"), "w") as f:
    f.write("#v1 mode=enforce\n")
    f.write("M134D.ELF\t*\tfile,memory,process,debug\n")
    f.write("AUDITPROBE.ELF\t*\tfile,memory,process,debug,audit\n")
print("auditprobe staged")
PY

# --- leg absent: no --data-disk — mount rows enumerated, /disk not_mounted --
vgate_run absent -- --virtio-fs '$RUN_DIR/share' --script '$RUN_DIR/script-absent.txt' --script-expect 'm134d-done' --timeout 60
vgate_assert absent serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert absent serial-contains 'vf ls: disk:/: not_mounted'
vgate_assert absent serial-contains 'vf cat: disk:M134D.TXT: not_mounted'
vgate_assert absent serial-contains 'exec: loaded M134D.ELF'
vgate_assert absent serial-contains 'm134d-stat rc=0 mtime_sec=1700000123'
vgate_assert absent serial-contains 'm134d-mounts n=7'
vgate_assert absent serial-contains 'm134d-mount host mounted share rw'
vgate_assert absent serial-contains 'm134d-mount disk not_mounted vlfs rw'
vgate_assert absent serial-contains 'm134d-mount usb not_mounted block ro'
vgate_assert absent serial-contains 'm134d-mount usb4 not_mounted fat32 ro'
vgate_assert absent serial-contains 'm134d-done'
vgate_assert absent serial-absent 'vlfs: mounted /disk'
vgate_assert absent serial-absent '[EXC] parking:'
# M160a (#2981): the stat record's ctime_sec equals the staged file's
# host st_ctime, read after the run — nothing mutates it between the
# setup python's stage and this check, so the equality is exact.
vgate_assert absent python <<'PY'
import os, re, sys
ser = open(os.environ["VG_SER"], "rb").read()
m = re.search(rb"m134d-stat rc=0 mtime_sec=\d+ ctime_sec=(\d+)", ser)
if not m:
    sys.exit("FAIL: no m134d-stat ctime_sec on serial")
guest = int(m.group(1))
share = os.environ.get("VG_SHARE") or os.path.join(os.environ["RUN_DIR"], "share")
host = os.stat(os.path.join(share, "pinned-mtime.txt")).st_ctime_ns // 1_000_000_000
if guest != host:
    sys.exit("FAIL: guest ctime_sec=%d != host st_ctime=%d" % (guest, host))
print("m134d ctime_sec=%d == host st_ctime" % guest)
PY
# M160b (#2990): slot 37 answers per row — the share's STATFS avail on
# the host row (within 64 MiB of the host's own statvfs, read in the same
# step) and ENOENT on the never-mounted disk row. Op 15 answers the host
# file's birth+alloc; /disk's op-15 surface names its refusal.
vgate_assert absent serial-contains 'm134d-free host='
vgate_assert absent serial-contains 'disk=ENOENT'
vgate_assert absent serial-contains 'm134d-facts alloc='
vgate_assert absent serial-contains 'm134d-dfacts rc=-4'
vgate_assert absent python <<'PY'
import os, re, sys
ser = open(os.environ["VG_SER"], "rb").read()
m = re.search(rb"m134d-free host=(\d+) disk=ENOENT", ser)
if not m:
    sys.exit("FAIL: no m134d-free line on serial")
guest = int(m.group(1))
share = os.environ.get("VG_SHARE") or os.path.join(os.environ["RUN_DIR"], "share")
v = os.statvfs(share)
host = v.f_bavail * v.f_frsize
if abs(guest - host) > 64 * 1024 * 1024:
    sys.exit("FAIL: guest host free=%d not within 64 MiB of statvfs %d" % (guest, host))
f = re.search(rb"m134d-facts alloc=(\d+) birth=(\?)", ser)
if not f:
    sys.exit("FAIL: no virtiofs m134d-facts alloc with birth absent on serial")
if int(f.group(1)) < 7:
    sys.exit("FAIL: host alloc=%d below the staged file's size" % int(f.group(1)))
print("m134d virtiofs free host=%d within 64 MiB of statvfs %d; facts alloc=%d birth absent"
      % (guest, host, int(f.group(1))))
PY

# --- leg audit: M222b durable-plane create evidence -------------------------
# A separate run is the floodprobe shape: the script's graded end is the
# probe's own PASS marker, never a race with the unrelated M134D process.
vgate_run audit -- --virtio-fs '$RUN_DIR/share' --script '$RUN_DIR/script-audit.txt' --script-expect 'auditprobe: PASS gen=' --timeout 60
vgate_assert audit serial-contains 'exec: loaded AUDITPROBE.ELF'
vgate_assert audit serial-contains 'auditprobe: PASS gen='
vgate_assert audit serial-absent '[EXC] parking:'

# --- leg mounted: /disk opted in — journaled write, read-back, FLUSH -------
vgate_run mounted -- --data-disk '$RUN_DIR/vlfs.img' --script '$RUN_DIR/script-mounted.txt' --script-expect 'm134d-done' --timeout 90
vgate_assert mounted output-contains 'data-disk: ENABLED'
vgate_assert mounted serial-contains 'vlfs: mounted /disk'
vgate_assert mounted serial-contains 'write: ok (journaled 24 bytes to disk:M134D.TXT)'
vgate_assert mounted serial-contains 'vf: cat disk:M134D.TXT size=24'
vgate_assert mounted serial-contains 'vf: cat ok bytes=24 rts=1 cksum=0x57fa'
vgate_assert mounted serial-contains 'vf: fsync /disk ok (FLUSH completed)'
vgate_assert mounted serial-contains 'm134d-stat rc=0 mtime_sec=1700000123'
vgate_assert mounted serial-contains 'm134d-mount disk mounted vlfs rw'
vgate_assert mounted serial-contains 'm134d-mount host mounted share rw'
vgate_assert mounted serial-contains 'm134d-done'
vgate_assert mounted serial-absent '[EXC] parking:'
# M160b (#2990): the disk row answers from the mounted volume's bbitmap —
# positive and below the 16 MiB fixture size — and op 15 reads the VLFS
# inode's allocated blocks for the staged file (24 bytes → one block).
vgate_assert mounted serial-contains 'm134d-free host='
vgate_assert mounted serial-contains 'm134d-facts alloc='
vgate_assert mounted serial-contains 'm134d-dfacts alloc='
vgate_assert mounted python <<'PY'
import os, re, sys
ser = open(os.environ["VG_SER"], "rb").read()
m = re.search(rb"m134d-free host=\d+ disk=(\d+)", ser)
if not m:
    sys.exit("FAIL: no numeric m134d-free disk= on serial")
disk = int(m.group(1))
if disk <= 0 or disk >= 16 * 1024 * 1024:
    sys.exit("FAIL: disk free=%d outside (0, 16 MiB)" % disk)
f = re.search(rb"m134d-dfacts alloc=(\d+) birth=", ser)
if not f:
    sys.exit("FAIL: no m134d-dfacts alloc= on serial")
if int(f.group(1)) < 24:
    sys.exit("FAIL: disk alloc=%d below the staged file's 24 bytes" % int(f.group(1)))
print("m134d free disk=%d (< 16 MiB); dfacts alloc=%d" % (disk, int(f.group(1))))
hf = re.search(rb"m134d-facts alloc=(\d+) birth=(\d+)", ser)
if not hf:
    sys.exit("FAIL: custom-channel m134d-facts birth/alloc absent on serial")
print("m134d custom-channel facts alloc=%d birth=%d" % (int(hf.group(1)), int(hf.group(2))))
PY

# --- leg corrupt: the M134c mount-time check refuses by name ---------------
vgate_run corrupt -- --data-disk '$RUN_DIR/corrupt.img' --script '$RUN_DIR/script-corrupt.txt' --script-expect 'm134d-done' --timeout 90
vgate_assert corrupt output-contains 'data-disk: ENABLED'
vgate_assert corrupt serial-contains 'vlfs: mount refused check=inode_checksum'
vgate_assert corrupt serial-absent 'vlfs: mounted /disk'
vgate_assert corrupt serial-contains 'vf ls: disk:/: not_mounted'
vgate_assert corrupt serial-contains 'vf cat: disk:M134D.TXT: not_mounted'
vgate_assert corrupt serial-contains 'm134d-mount disk not_mounted vlfs rw'
vgate_assert corrupt serial-contains 'm134d-done'
vgate_assert corrupt serial-absent '[EXC] parking:'
# M160b (#2990): a refused mount is still the ENOENT row — never a number.
vgate_assert corrupt serial-contains 'disk=ENOENT'
vgate_assert corrupt serial-contains 'm134d-dfacts rc=-4'
