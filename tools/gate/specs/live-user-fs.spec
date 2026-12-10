# live-user-fs.spec — userland storage ABI & utilities on VZ.
# Proves round-trip persistence across two boots sharing the host share:
# Boot A: headless GOSH redirection writes /host/hello.txt through the file ABI.
# Boot B: headless GOSH cat reads the payload back and GOFILES lists /host.
# B1's kernel-owned native probe independently checks redirected EOF,
# separate HTML/JSON destinations, inheritance, close/panic and short writes.
# exec-order: assert-proven -- stream boot waits for the probe's exit.
# B2 runs one raw native fixture on both backends, with independent
# share-byte validation, real continuation/EOF and post-death page recovery.
# B4: one raw native-ABI probe runs against each backend. The host compares
# both publications, retained stages, failure receipts and trust metadata.
# Shared SDK: rich pages, native containment, honest refusals, publication
# and mixed-resource limits through the real Zig 0.16 EL0 adapter.
# B5 (#1895): pinned create/mkdir/remove/rename and handle metadata run a
# Boris-style stage/swap/park publication raw and through the SDK; the host
# checks the resulting tree, untouched refusals and reclaimed pins.

vgate_name live-user-fs "userland storage ABI & utilities on VZ"
vgate_share arm
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 PAIRS

vgate_setup_python_archive tools/gate/spec-support/live-user-fs.pyar setup-01

vgate_file script-A.txt <<'EOF'
set GOMAXPROCS=1
exec GOSH.ELF -c "echo Hello from VirelaiOS EL0 Storage! > /host/hello.txt"
EOF

vgate_file script-A2.txt <<'EOF'
procs
echo done-user-fs-write
EOF

vgate_file script-B.txt <<'EOF'
set GOMAXPROCS=1
exec GOSH.ELF -c "cat /host/hello.txt"
EOF

vgate_file script-B2.txt <<'EOF'
exec GOFILES.ELF /host
EOF

vgate_file script-B3.txt <<'EOF'
procs
echo done-user-fs-read
EOF

vgate_run A -- --script '$RUN_DIR/script-A.txt' --script-after 'tasks user-el0 exited status=7' --script2 '$RUN_DIR/script-A2.txt' --script2-after 'tasks user-exec exited status=0' --script-expect 'done-user-fs-write' --timeout 60
vgate_run B -- --display --screen '$RUN_DIR/screen' --via-virtio --script '$RUN_DIR/script-B.txt' --script-after 'tasks user-el0 exited status=7' --script2 '$RUN_DIR/script-B2.txt' --script2-after 'tasks user-exec exited status=0' --input-chords 'q' --input-chords-after 'gofiles: ready' --script3 '$RUN_DIR/script-B3.txt' --script3-after 'gofiles OK' --script-expect 'done-user-fs-read' --timeout 120

vgate_file script-streams.txt <<'EOF'
pages
exec STREAMS.BIN
EOF
vgate_file script-streams-after.txt <<'EOF'
pages
procs
syscalls
echo done-user-fs-streams
EOF
vgate_run streams -- --script '$RUN_DIR/script-streams.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/script-streams-after.txt' --script2-after 'b1: streams done' --script2-delay 1 --script-expect 'done-user-fs-streams' --timeout 90
vgate_assert streams serial-contains 'b1: streams done'
vgate_assert streams serial-absent 'b1: FAIL'
vgate_assert streams serial-absent '[EXC] parking'
vgate_assert streams serial-absent '{"kind":"b1","eof":true}'
vgate_assert streams serial-absent 'b1: panic'
vgate_assert streams share-equals B1.OUT.A expected-A.html
vgate_assert streams share-equals B1.OUT.B expected-B.html
vgate_assert streams share-equals B1.ERR.A expected-diagnostic.json
vgate_assert streams share-equals B1.ERR.B expected-diagnostic.json
vgate_assert streams share-equals B1.PANIC.OUT expected-empty.txt
vgate_assert streams share-equals B1.PANIC.ERR expected-panic.txt
vgate_assert streams python-archive tools/gate/spec-support/live-user-fs.pyar assert-streams-python-01

vgate_assert A serial-contains 'exec: loaded GOSH.ELF'
vgate_assert A serial-contains 'tasks user-exec exited status=0'
vgate_assert A serial-contains 'procs GOSH.ELF exited status=0'
vgate_assert A serial-contains 'done-user-fs-write'
vgate_assert A serial-absent '[EXC] parking'

vgate_assert B serial-contains 'Hello from VirelaiOS EL0 Storage!'
vgate_assert B serial-contains 'procs GOSH.ELF exited status=0'
vgate_assert B serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert B serial-contains 'gofiles: list /host'
vgate_assert B serial-contains 'gofiles: entry hello.txt file'
vgate_assert B serial-contains 'gofiles: ready'
vgate_assert B serial-contains 'gofiles: close'
vgate_assert B serial-contains 'gofiles OK'
vgate_assert B serial-contains 'procs GOFILES.ELF exited status=0'
vgate_assert B serial-contains 'done-user-fs-read'
vgate_assert B serial-absent '[EXC] parking'

vgate_assert B python-archive tools/gate/spec-support/live-user-fs.pyar assert-B-python-01

vgate_setup_python_archive tools/gate/spec-support/live-user-fs.pyar setup-02

vgate_file b2-start.txt <<'EOF'
pages
exec B2.ELF
EOF

vgate_file b2-after.txt <<'EOF'
pages
procs
echo done-b2
EOF

vgate_run b2-legacy -- --cvc-file '$RUN_DIR/b2-legacy-share' --script '$RUN_DIR/b2-start.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/b2-after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'done-b2' --timeout 120
# VirtioFS wins backend selection when both devices exist. Stage an
# independent identical share; the harness still owns the legacy device.
vgate_run b2-virtiofs -- --virtio-fs '$RUN_DIR/virtio-share' --script '$RUN_DIR/b2-start.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/b2-after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'done-b2' --timeout 120

vgate_assert b2-legacy serial-exact 'b2: lossless count=40 pages=6 eof=1' 1
vgate_assert b2-legacy serial-exact 'b2: entries 256 accepted 257 refused' 1
vgate_assert b2-legacy serial-exact 'b2: path 512 accepted 513 refused depth 8 accepted 9 refused acl denied' 1
vgate_assert b2-legacy serial-exact 'b2: stable snapshot mutation ok' 1
vgate_assert b2-legacy serial-exact 'b2: capacity close ok death cursors=8' 1
vgate_assert b2-legacy serial-exact 'tasks user-exec exited status=0' 1
vgate_assert b2-legacy serial-absent 'b2: FAIL'
vgate_assert b2-legacy serial-absent '[EXC]'
vgate_assert b2-legacy python-archive tools/gate/spec-support/live-user-fs.pyar assert-b2-legacy-python-01

vgate_assert b2-virtiofs serial-exact 'b2: lossless count=40 pages=6 eof=1' 1
vgate_assert b2-virtiofs serial-exact 'b2: entries 256 accepted 257 refused' 1
vgate_assert b2-virtiofs serial-exact 'b2: path 512 accepted 513 refused depth 8 accepted 9 refused acl denied' 1
vgate_assert b2-virtiofs serial-exact 'b2: stable snapshot mutation ok' 1
vgate_assert b2-virtiofs serial-exact 'b2: capacity close ok death cursors=8' 1
vgate_assert b2-virtiofs serial-exact 'tasks user-exec exited status=0' 1
vgate_assert b2-virtiofs serial-absent 'b2: FAIL'
vgate_assert b2-virtiofs serial-absent '[EXC]'
vgate_assert b2-virtiofs python-archive tools/gate/spec-support/live-user-fs.pyar assert-b2-virtiofs-python-01

# This is a gate-only ABI probe, not an additional Zig product/SDK adapter.
vgate_file publish.ld <<'EOF'
ENTRY(_start)
PHDRS {
    text PT_LOAD FLAGS(5);
    data PT_LOAD FLAGS(6);
}
SECTIONS {
    . = 0x00400000;
    .text : { *(.text .text.*) } :text
    .rodata : { *(.rodata .rodata.*) } :text
    . = ALIGN(4096) + 4096;
    .data : { BYTE(0); *(.data .data.*) } :data
    .bss (NOLOAD) : { *(.bss .bss.*) } :data
    /DISCARD/ : { *(.note.*) *(.eh_frame .eh_frame_hdr) }
}
EOF

vgate_file publish.zig <<'EOF'
const replace_bit: u64 = @as(u64, 1) << 63;

fn svc(number: u64, a0: u64, a1: u64, a2: u64, a3: u64) i64 {
    var result: i64 = undefined;
    asm volatile ("svc #0"
        : [result] "={x0}" (result),
        : [number] "{x8}" (number),
          [a0] "{x0}" (a0),
          [a1] "{x1}" (a1),
          [a2] "{x2}" (a2),
          [a3] "{x3}" (a3),
          [unused4] "{x4}" (@as(u64, 0x1234)),
          [unused5] "{x5}" (@as(u64, 0x5678)),
        : .{ .memory = true });
    return result;
}

fn say(message: []const u8) void {
    _ = svc(1, 1, @intFromPtr(message.ptr), message.len, 0);
}

fn expect(result: i64, wanted: i64) void {
    if (result != wanted) {
        say("b4: FAIL native result\n");
        _ = svc(3, 1, 0, 0, 0);
        while (true) {}
    }
}

fn write(path: []const u8, body: []const u8) void {
    const fd = svc(23, @intFromPtr(path.ptr), path.len, 6, 0);
    if (fd < 0) expect(fd, 0);
    expect(svc(25, @intCast(fd), @intFromPtr(body.ptr), body.len, 0), @intCast(body.len));
    expect(svc(77, @intCast(fd), 0, 0, 0), 0);
    expect(svc(26, @intCast(fd), 0, 0, 0), 0);
}

fn read(path: []const u8, body: []const u8) void {
    read_checked(path, body, null);
}

fn read_checked(path: []const u8, body: []const u8, copy: ?[]const u8) void {
    const fd = svc(23, @intFromPtr(path.ptr), path.len, 1, 0);
    if (fd < 0) expect(fd, 0);
    var bytes: [128]u8 = undefined;
    expect(svc(24, @intCast(fd), @intFromPtr(&bytes), bytes.len, 0), @intCast(body.len));
    for (body, 0..) |byte, i| expect(bytes[i], byte);
    expect(svc(26, @intCast(fd), 0, 0, 0), 0);
    if (copy) |copy_path| write(copy_path, bytes[0..body.len]);
}

fn rename(from: []const u8, to: []const u8, replace: bool) i64 {
    const length = from.len | (if (replace) replace_bit else @as(u64, 0));
    return svc(35, @intFromPtr(from.ptr), length, @intFromPtr(to.ptr), to.len);
}

export fn b4_main() noreturn {
    write("/host/B4/stage", "first publication\n");
    expect(rename("/host/B4/stage", "/host/B4/output", true), 0);
    read_checked("/host/B4/output", "first publication\n", "/host/B4/first.copy");
    write("/host/B4/stage", "second publication\n");
    expect(rename("/host/B4/stage", "/host/B4/output", true), 0);
    read("/host/B4/output", "second publication\n");
    say("b4: two publications ok\n");

    write("/host/B4/stage", "retained stage\n");
    expect(rename("/host/B4/stage", "/host/B4/output", false), -9);
    read("/host/B4/output", "second publication\n");
    read("/host/B4/stage", "retained stage\n");
    expect(rename("/host/B4/stage", "/host/B4/fresh", false), 0);
    read("/host/B4/fresh", "retained stage\n");
    say("b4: no-overwrite EEXIST and fresh rename ok\n");

    // Inject a missing-stage failure, then an actual backend type conflict.
    expect(rename("/host/B4/missing", "/host/B4/output", true), -6);
    expect(rename("/host/B4/directory", "/host/B4/output", true), -1);
    read("/host/B4/output", "second publication\n");
    say("b4: replacement ENOENT and EINVAL preserve output\n");

    // Four both-end policy failures, through the actual native syscall.
    expect(rename("/host/B4/denied-src", "/host/B4/output", true), -7);
    write("/host/B4/stage", "retained stage\n");
    expect(rename("/host/B4/stage", "/host/B4/denied-dst", true), -7);
    expect(rename("/host/B4/secret-src", "/host/B4/output", true), -7);
    expect(rename("/host/B4/stage", "/host/B4/secret-dst", true), -7);
    // The preserve-existing operation has the same policy, not a bypass.
    expect(rename("/host/B4/denied-src", "/host/B4/output", false), -7);
    expect(rename("/host/B4/stage", "/host/B4/denied-dst", false), -7);
    read("/host/B4/stage", "retained stage\n");
    read("/host/B4/output", "second publication\n");
    say("b4: both-end permission and secret EACCES ok\n");

    const source = "/host/B4/stage";
    const destination = "/host/B4/output";
    expect(svc(35, @intFromPtr(source.ptr), source.len | replace_bit | (@as(u64, 1) << 62),
        @intFromPtr(destination.ptr), destination.len), -1);
    expect(svc(35, 0xfffffffffffff000, source.len | replace_bit,
        @intFromPtr(destination.ptr), destination.len), -3);
    expect(svc(35, @intFromPtr(source.ptr), source.len | replace_bit,
        0xfffffffffffff000, destination.len), -3);
    read("/host/B4/output", "second publication\n");
    write("/host/B4/receipt", "publications=2 refusals=12 failed=0\n");
    say("b4: PASS publications=2 refusals=12\n");
    _ = svc(3, 0, 0, 0, 0);
    while (true) {}
}

export fn _start() callconv(.naked) noreturn {
    asm volatile (
        \\bl b4_main
    );
}
EOF

vgate_file script-publish.txt <<'EOF'
settings set hostname b4-first
settings set hostname b4-second
exec B4PUB.ELF
EOF

vgate_file script-publish-done.txt <<'EOF'
echo done-b4-publication
EOF

vgate_file b4-first.txt <<'EOF'
first publication
EOF
vgate_file b4-second.txt <<'EOF'
second publication
EOF
vgate_file b4-stage.txt <<'EOF'
retained stage
EOF
vgate_file b4-receipt.txt <<'EOF'
publications=2 refusals=12 failed=0
EOF

vgate_setup_python_archive tools/gate/spec-support/live-user-fs.pyar setup-03

vgate_run publish-legacy -- --script '$RUN_DIR/script-publish.txt' \
    --script-after 'tasks user-el0 exited status=7' \
    --script2 '$RUN_DIR/script-publish-done.txt' \
    --script2-after 'tasks user-exec exited status=0' \
    --script-expect 'done-b4-publication' --timeout 60
vgate_assert publish-legacy serial-contains 'b4: PASS publications=2 refusals=12'
vgate_assert publish-legacy serial-contains 'settings: hostname=b4-first (persisted)'
vgate_assert publish-legacy serial-contains 'settings: hostname=b4-second (persisted)'
vgate_assert publish-legacy serial-absent 'b4: FAIL'
vgate_assert publish-legacy serial-absent '[EXC] parking'
vgate_assert publish-legacy output-contains 'VF-FILE: REPLACE B4/stage'
vgate_assert publish-legacy share-equals B4/first.copy $'first publication\n'
vgate_assert publish-legacy share-equals B4/output $'second publication\n'
vgate_assert publish-legacy share-equals B4/stage $'retained stage\n'
vgate_assert publish-legacy share-equals B4/fresh $'retained stage\n'
vgate_assert publish-legacy share-equals B4/receipt b4-receipt.txt
vgate_assert publish-legacy share-equals B4/denied-src $'denied source\n'
vgate_assert publish-legacy share-equals B4/denied-dst $'denied destination\n'
vgate_assert publish-legacy share-equals B4/secret-src $'secret source\n'
vgate_assert publish-legacy share-equals B4/secret-dst $'secret destination\n'
vgate_assert publish-legacy share-contains OWNERS.TXT $'B4/secret-dst\t600\t0\tsecret'
vgate_assert publish-legacy share-contains SETTINGS.TXT 'hostname=b4-second'
vgate_assert publish-legacy python-archive tools/gate/spec-support/live-user-fs.pyar assert-publish-legacy-python-01

vgate_run publish-virtiofs -- --virtio-fs '$RUN_DIR/virtiofs' \
    --script '$RUN_DIR/script-publish.txt' \
    --script-after 'tasks user-el0 exited status=7' \
    --script2 '$RUN_DIR/script-publish-done.txt' \
    --script2-after 'tasks user-exec exited status=0' \
    --script-expect 'done-b4-publication' --timeout 60
vgate_assert publish-virtiofs serial-contains 'b4: PASS publications=2 refusals=12'
vgate_assert publish-virtiofs serial-contains 'settings: hostname=b4-first (persisted)'
vgate_assert publish-virtiofs serial-contains 'settings: hostname=b4-second (persisted)'
vgate_assert publish-virtiofs serial-absent 'b4: FAIL'
vgate_assert publish-virtiofs serial-absent '[EXC] parking'
vgate_assert publish-virtiofs serial-contains 'virtio-fs: ready did=0x105a'
vgate_assert publish-virtiofs python-archive tools/gate/spec-support/live-user-fs.pyar assert-publish-virtiofs-python-01
vgate_assert publish-virtiofs capture-equals virtiofs-first.copy b4-first.txt
vgate_assert publish-virtiofs capture-equals virtiofs-output b4-second.txt
vgate_assert publish-virtiofs capture-equals virtiofs-stage b4-stage.txt
vgate_assert publish-virtiofs capture-equals virtiofs-fresh b4-stage.txt
vgate_assert publish-virtiofs capture-equals virtiofs-receipt b4-receipt.txt

# B3: raw EL0 metadata/containment, not a host-side scanner or C-card SDK.
vgate_setup_python_archive tools/gate/spec-support/live-user-fs.pyar setup-04

vgate_file b3-start.txt <<'EOF'
pages
exec B3.ELF
EOF
vgate_file b3-after.txt <<'EOF'
pages
procs
echo done-b3
EOF
vgate_run b3-legacy -- --cvc-file '$RUN_DIR/b3-legacy' --script '$RUN_DIR/b3-start.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/b3-after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'done-b3' --timeout 120
vgate_run b3-virtiofs -- --virtio-fs '$RUN_DIR/b3-virtiofs' --script '$RUN_DIR/b3-start.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/b3-after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'done-b3' --timeout 120
vgate_assert b3-legacy serial-exact 'b3: legacy explicitly unsupported operations=5' 1
vgate_assert b3-legacy serial-exact 'b5: legacy explicitly unsupported pin=1 path-fd=1 unbound=1' 1
vgate_assert b3-legacy serial-absent 'b3: FAIL'
vgate_assert b3-legacy serial-absent '[EXC]'
vgate_assert b3-legacy python-archive tools/gate/spec-support/live-user-fs.pyar assert-b3-legacy-python-01
vgate_assert b3-virtiofs serial-exact 'b3: nested discovery directories=3 stable distinct' 1
vgate_assert b3-virtiofs serial-exact 'b3: directory rows=23 pages=4 long-names=2 fresh metadata' 1
vgate_assert b3-virtiofs serial-exact 'b3: Boris-style discovery directories=3 entries=25 cycles=0' 1
vgate_assert b3-virtiofs serial-exact 'b3: no-follow refusals=17 root intermediate leaf dangling' 1
vgate_assert b3-virtiofs serial-exact 'b3: watch independent mtime and size changes detected' 1
vgate_assert b3-virtiofs serial-exact 'b3: replacement races pinned reads survive and rebound mutation refused' 1
vgate_assert b3-virtiofs serial-exact 'b3: ownership and secret refusals=7' 1
vgate_assert b3-virtiofs serial-exact 'b5: pin metadata own-object path-fd unsupported symlink refused' 1
vgate_assert b3-virtiofs serial-exact 'b5: staged directories=2 files=2 exclusive EEXIST=2' 1
vgate_assert b3-virtiofs serial-exact 'b5: Boris publish EEXIST=2 park swap remove stale-refusals=2' 1
vgate_assert b3-virtiofs serial-exact 'b5: atomic replace preserve EEXIST replace ok slot-35 stales pins' 1
vgate_assert b3-virtiofs serial-exact 'b5: stale-inode write truncate sync refuse a rebound name' 1
vgate_assert b3-virtiofs serial-exact 'b5: refusals names=6 registers=7 policy=7 tokens=4' 1
vgate_assert b3-virtiofs serial-contains 'b3: PASS checks='
vgate_assert b3-virtiofs serial-absent 'b3: FAIL'
vgate_assert b3-virtiofs serial-absent '[EXC]'
vgate_assert b3-virtiofs python-archive tools/gate/spec-support/live-user-fs.pyar assert-b3-virtiofs-python-01

vgate_setup_python_archive tools/gate/spec-support/live-user-fs.pyar setup-05

vgate_file sdk-legacy.txt <<'EOF'
pages
exec ZFS.BIN legacy
EOF
vgate_file sdk-virtiofs.txt <<'EOF'
pages
exec ZFS.BIN virtiofs
EOF
vgate_file sdk-bounds.txt <<'EOF'
pages
exec ZFS.BIN bounds
EOF
vgate_file sdk-over.txt <<'EOF'
pages
exec ZFS.BIN over
EOF
vgate_file sdk-after.txt <<'EOF'
pages
procs
echo done-zig-fs
EOF
vgate_run sdk-legacy -- --cvc-file '$RUN_DIR/sdk-legacy' --script '$RUN_DIR/sdk-legacy.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/sdk-after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'done-zig-fs' --timeout 120
vgate_run sdk-virtiofs -- --virtio-fs '$RUN_DIR/sdk-virtiofs' --script '$RUN_DIR/sdk-virtiofs.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/sdk-after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'done-zig-fs' --timeout 120
vgate_run sdk-bounds -- --virtio-fs '$RUN_DIR/sdk-virtiofs' --script '$RUN_DIR/sdk-bounds.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/sdk-after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'done-zig-fs' --timeout 120
vgate_run sdk-over -- --virtio-fs '$RUN_DIR/sdk-virtiofs' --script '$RUN_DIR/sdk-over.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/sdk-after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'done-zig-fs' --timeout 120
vgate_assert sdk-legacy serial-contains 'zig-fs: legacy unsupported=8 no leaked records'
vgate_assert sdk-legacy serial-contains 'zig-fs: publications=2 failure-preservation refusals=8'
vgate_assert sdk-legacy serial-contains 'zig-fs: PASS'
vgate_assert sdk-legacy serial-absent 'zig-fs: FAIL'
vgate_assert sdk-legacy serial-absent '[EXC]'
vgate_assert sdk-legacy python-archive tools/gate/spec-support/live-user-fs.pyar assert-sdk-legacy-python-01
vgate_assert sdk-virtiofs serial-contains 'zig-fs: rich rows=24 pages=4 long-names=3 identities=stable'
vgate_assert sdk-virtiofs serial-contains 'zig-fs: nofollow and guest permissions refused=15'
vgate_assert sdk-virtiofs serial-contains 'zig-fs: pinned reads/writes/fd-metadata survive replacement; File.stat refused'
vgate_assert sdk-virtiofs serial-contains 'zig-fs: pinned publication staged=4 swapped parked-removed stale-refusals=2'
vgate_assert sdk-virtiofs serial-contains 'zig-fs: pinned atomic replace; names symlinks and ACLs refused=11'
vgate_assert sdk-virtiofs serial-contains 'zig-fs: resources=8 overflow refused finish-cursors=4'
vgate_assert sdk-virtiofs serial-contains 'zig-fs: PASS'
vgate_assert sdk-virtiofs serial-absent 'zig-fs: FAIL'
vgate_assert sdk-virtiofs serial-absent '[EXC]'
vgate_assert sdk-virtiofs python-archive tools/gate/spec-support/live-user-fs.pyar assert-sdk-virtiofs-python-01
vgate_assert sdk-virtiofs capture-equals sdk-actual-names sdk-names
vgate_assert sdk-bounds serial-contains 'zig-fs: path=512 name=255 depth=8 entries=256 path-over refused'
vgate_assert sdk-bounds serial-contains 'zig-fs: PASS'
vgate_assert sdk-bounds serial-absent 'zig-fs: FAIL'
vgate_assert sdk-bounds serial-absent '[EXC]'
vgate_assert sdk-over serial-contains 'zig-fs: entries=257 refused no leaked records'
vgate_assert sdk-over serial-contains 'zig-fs: PASS'
vgate_assert sdk-over serial-absent 'zig-fs: FAIL'
vgate_assert sdk-over serial-absent '[EXC]'
