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

vgate_setup_python_archive tools/gate/spec-support/live-fs.pyar setup-01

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
vgate_assert B python-archive tools/gate/spec-support/live-fs.pyar assert-B-python-01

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

vgate_setup_python_archive tools/gate/spec-support/live-fs.pyar setup-02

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
vgate_assert absent python-archive tools/gate/spec-support/live-fs.pyar assert-absent-python-01
# M160b (#2990): slot 37 answers per row — the share's STATFS avail on
# the host row (within 64 MiB of the host's own statvfs, read in the same
# step) and ENOENT on the never-mounted disk row. Op 15 answers the host
# file's birth+alloc; /disk's op-15 surface names its refusal.
vgate_assert absent serial-contains 'm134d-free host='
vgate_assert absent serial-contains 'disk=ENOENT'
vgate_assert absent serial-contains 'm134d-facts alloc='
vgate_assert absent serial-contains 'm134d-dfacts rc=-4'
vgate_assert absent python-archive tools/gate/spec-support/live-fs.pyar assert-absent-python-02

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
vgate_assert mounted python-archive tools/gate/spec-support/live-fs.pyar assert-mounted-python-01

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
