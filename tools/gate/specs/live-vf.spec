# live-vf.spec -- M34 HF1+HF2+HF3+HF4+HF7 (issues #735-#738/#741)
#
# class-B gate: the HOST FILE CHANNEL over custom-virtio queue 5 on VZ.
#
#   Phase 1 (HF1): the guest's VF_PROBE spike proves the ONE unproven
#   transport fact -- a full 32,768-byte device-WRITE reply. Serial shows
#   `vf: probe 32k ok len=0x8000 cksum=0x0000 free=0020` (the XOR-symmetric
#   pattern genuinely folds to 0x0000; the guest Zig, Swift, and python
#   all agree); the runner prints `VF-PROBE: wrote 32768/32768 bytes`.
#
#   Phase 2 (HF2): the guest lists the share and streams a >32 KiB fixture
#   byte-exactly across >= 2 READ round trips -- `vf cat` prints the STAT
#   byte count FIRST, then `vf: cat ok bytes=N rts>=2 cksum=0x<...>` where
#   the checksum (RFC-1071 over the stream) must equal the gate's python
#   computation over the same fixture. LIST + STAT + READ all exercised; a
#   subdirectory proves /-paths.
#
#   Phase 3 (HF3 -- issue #737): MUTATION, one phase per boot:
#     mutate:   vf mkdir hf3 -> open hf3/new.bin -> write 100k pattern bytes
#               -> fsync -> mv -> open append -> write 4 bytes -> fsync -> close.
#     readback: vf cat hf3/renamed.bin -> verified byte-exact after reboot.
#     delete:   vf rm hf3/renamed.bin -> verified gone; hf3 dir survived;
#               a non-empty hf3del refuses with its file still readable,
#               then file + empty-dir deletes succeed.
#
#   Phase 4 (HF4 -- issue #738): APP DELIVERY, one boot: drop-and-exec
#   HF4APP.ELF with no image rebuild; headless GOSH reads the two-row
#   /host/APPS.TXT manifest over the same host file channel.
#
#   Phase 5/6 (HF7 -- issue #741): CLONE -> clonefile COW dedup:
#     clone: 3 worktrees cloned via `vf clone repo wtN`.
#     edit:  append 512 pattern bytes to wt1/README; verify wt2/wt3 stay
#            byte-identical to repo and wt1 differs ONLY in README.

vgate_name live-vf "host file channel over custom-virtio queue 5 on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1

vgate_file hf4app.zig <<'EOF'
export fn _start() callconv(.naked) noreturn {
    asm volatile (
        \\mov x0, #1
        \\adr x1, 1f
        \\mov x2, #20
        \\mov x8, #1
        \\svc #0
        \\mov x0, #43
        \\mov x8, #3
        \\svc #0
        \\1:
        \\.ascii "hf4: hello from host"
        \\.byte 10
    );
}
EOF

vgate_file script-mutate.txt <<'EOF'
vf ls
vf cat big.bin
vf ls sub
vf ls repo/lib
vf cat sub/hello.txt
vf mkdir hf3
vf open hf3/new.bin
vf write 0 100000
vf fsync 0
vf mv hf3/new.bin hf3/renamed.bin
vf open hf3/renamed.bin append
vf write 1 4
vf fsync 1
vf close 1
vf close 0
vf open hf3/existing.bin
vf write 0 3
vf close 0
vf mv hf3/renamed.bin hf3/existing.bin
vf ls
echo rx-vf3-mutate
EOF

vgate_file script-readback.txt <<'EOF'
vf ls
vf cat big.bin
vf ls sub
vf cat sub/hello.txt
vf cat hf3/renamed.bin
echo rx-vf3-readback
EOF

vgate_file script-delete.txt <<'EOF'
vf ls
vf cat big.bin
vf ls sub
# M221a: the custom channel follows the host share's case-folded path too.
vf cat SUB/HELLO.TXT
vf rm hf3/renamed.bin
vf rm hf3/existing.bin
vf mkdir hf3
vf mkdir hf3del
vf open hf3del/keep.bin
vf write 0 1
vf close 0
vf rm hf3del
vf cat hf3del/keep.bin
vf rm hf3del/keep.bin
vf rm hf3del
echo rx-vf3-delete
EOF

vgate_file script-app.txt <<'EOF'
vf ls
vf cat big.bin
vf ls sub
vf cat sub/hello.txt
vf ls
exec HF4APP.ELF
EOF

vgate_file script-app2.txt <<'EOF'
exec GOSH.ELF -c "cat /host/APPS.TXT"
EOF

vgate_file script-app3.txt <<'EOF'
echo rx-hf4-app
EOF

vgate_file script-clone.txt <<'EOF'
vf ls
vf cat big.bin
vf ls sub
vf cat sub/hello.txt
vf clone repo wt1
vf clone repo wt2
vf clone repo wt3
vf ls
echo rx-vf7-clone
EOF

vgate_file script-edit.txt <<'EOF'
vf ls
vf cat big.bin
vf ls sub
vf cat sub/hello.txt
vf open wt1/README append
vf write 0 512
vf fsync 0
vf close 0
vf cat wt1/README
echo rx-vf7-edit
EOF

vgate_setup_python_archive tools/gate/spec-support/live-vf.pyar setup-01

# --- Run 1: mutate ---
vgate_run mutate -- --script '$RUN_DIR/script-mutate.txt' --script-after "tasks user-el0 exited status=7" --timeout 90
vgate_allow_rc mutate 0 1
vgate_assert mutate serial-contains "VirelaiOS kernel has seized control."
vgate_assert mutate serial-contains "vf: probe 32k ok len=0x8000 cksum=0x0000 free=0020"
vgate_assert mutate serial-contains "big.bin"
vgate_assert mutate serial-contains "vf: cat big.bin size=100000"
vgate_assert mutate serial-contains "vf: cat ok bytes=100000 rts="
vgate_assert mutate serial-contains "vf: cat-rate bytes=100000 ns="
vgate_assert mutate serial-contains "vf: write-rate bytes=100000 ns="
vgate_assert mutate serial-contains "cksum=0xd986"
vgate_assert mutate serial-contains "sub/"
# #2853: repeated dir_open/page/close sequences on one share — the second
# and later listings must serve THEIR directory's rows, not an error or a
# stale snapshot. The wedge signature is a non-ok reply surfaced as
# "host file-channel error"; row checks pin sub/ (second sequence, fewer
# rows than the root's multi-page listing) and repo/lib (depth 2, third
# sequence), and the final `vf ls` proves reuse after interleaved
# OPEN/WRITE/FSYNC/RENAME/CLOSE handle traffic.
vgate_assert mutate serial-contains "hello.txt  10"
vgate_assert mutate serial-contains "small0.bin"
vgate_assert mutate serial-exact "sub/ 0" 2
vgate_assert mutate serial-absent "host file-channel error"
vgate_assert mutate serial-contains "vf: cat ok bytes=10 rts=1 cksum=0x249d"
vgate_assert mutate serial-absent "vf: probe 32k FAILED"
vgate_assert mutate serial-exact "vf: open hf3/new.bin h=0" 1
vgate_assert mutate serial-exact "vf: write 0 n=100000 wrote=100000 chunks=4" 1
vgate_assert mutate serial-exact "vf: fsync 0 ok" 1
vgate_assert mutate serial-exact "vf: mv hf3/new.bin -> hf3/renamed.bin ok" 1
vgate_assert mutate serial-exact "vf: open hf3/renamed.bin append h=1" 1
vgate_assert mutate serial-exact "vf: write 1 n=4 wrote=4 chunks=1" 1
vgate_assert mutate serial-exact "vf: fsync 1 ok" 1
vgate_assert mutate serial-exact "vf: close 1 ok" 1
vgate_assert mutate serial-exact "vf: close 0 ok" 2
vgate_assert mutate serial-exact "error: vf mv: hf3/renamed.bin: already exists on the host share" 1
vgate_assert mutate serial-exact "rx-vf3-mutate" 1
vgate_assert mutate output-contains "VF-PROBE: wrote 32768/32768 bytes (write buffers 32768)"
vgate_assert mutate output-contains "VF-FILE: RENAME hf3/new.bin"
vgate_assert mutate output-contains "VF-FILE: OPEN hf3/"
vgate_assert mutate output-contains "VF-FILE: WRITE h="
vgate_assert mutate python-archive tools/gate/spec-support/live-vf.pyar assert-mutate-python-01

# --- Run 2: readback ---
vgate_run readback -- --script '$RUN_DIR/script-readback.txt' --script-after "tasks user-el0 exited status=7" --timeout 90
vgate_allow_rc readback 0 1
vgate_assert readback serial-contains "VirelaiOS kernel has seized control."
vgate_assert readback serial-contains "vf: probe 32k ok len=0x8000 cksum=0x0000 free=0020"
vgate_assert readback serial-contains "big.bin"
vgate_assert readback serial-contains "vf: cat big.bin size=100000"
vgate_assert readback serial-contains "vf: cat ok bytes=100000 rts="
vgate_assert readback serial-contains "cksum=0xd986"
vgate_assert readback serial-contains "sub/"
vgate_assert readback serial-contains "vf: cat ok bytes=10 rts=1 cksum=0x249d"
vgate_assert readback serial-absent "vf: probe 32k FAILED"
vgate_assert readback serial-exact "vf: cat hf3/renamed.bin size=100004" 1
vgate_assert readback serial-contains "vf: cat ok bytes=100004 rts="
vgate_assert readback serial-contains "cksum=0x1ccb"
vgate_assert readback serial-exact "rx-vf3-readback" 1
vgate_assert readback python-archive tools/gate/spec-support/live-vf.pyar assert-readback-python-01

# --- Run 3: delete ---
vgate_run delete -- --script '$RUN_DIR/script-delete.txt' --script-after "tasks user-el0 exited status=7" --timeout 90
vgate_allow_rc delete 0 1
vgate_assert delete serial-contains "VirelaiOS kernel has seized control."
vgate_assert delete serial-contains "vf: probe 32k ok len=0x8000 cksum=0x0000 free=0020"
vgate_assert delete serial-contains "big.bin"
vgate_assert delete serial-contains "vf: cat big.bin size=100000"
vgate_assert delete serial-contains "vf: cat ok bytes=100000 rts="
vgate_assert delete serial-contains "cksum=0xd986"
vgate_assert delete serial-contains "sub/"
vgate_assert delete serial-contains "vf: cat ok bytes=10 rts=1 cksum=0x249d"
vgate_assert delete serial-absent "vf: probe 32k FAILED"
vgate_assert delete serial-exact "vf: rm hf3/renamed.bin ok" 1
vgate_assert delete serial-exact "vf: rm hf3/existing.bin ok" 1
vgate_assert delete serial-contains "already exists on the host share"
vgate_assert delete serial-exact "error: vf rm: hf3del: host file-channel error" 1
vgate_assert delete serial-exact "vf: cat hf3del/keep.bin size=1" 1
vgate_assert delete serial-exact "vf: cat ok bytes=1 rts=1 cksum=0xffff" 1
vgate_assert delete serial-exact "vf: rm hf3del/keep.bin ok" 1
vgate_assert delete serial-exact "vf: rm hf3del ok" 1
vgate_assert delete serial-exact "rx-vf3-delete" 1
vgate_assert delete output-contains "VF-FILE: DELETE hf3/renamed.bin"
vgate_assert delete python-archive tools/gate/spec-support/live-vf.pyar assert-delete-python-01

# --- Run 4: app ---
vgate_run app -- --script '$RUN_DIR/script-app.txt' --script-after "tasks user-el0 exited status=7" --script2 '$RUN_DIR/script-app2.txt' --script2-after 'tasks user-exec exited status=43' --script3 '$RUN_DIR/script-app3.txt' --script3-after 'tasks user-exec exited status=0' --script-expect 'rx-hf4-app' --timeout 180
vgate_allow_rc app 0 1
vgate_assert app serial-contains "VirelaiOS kernel has seized control."
vgate_assert app serial-contains "vf: probe 32k ok len=0x8000 cksum=0x0000 free=0020"
vgate_assert app serial-contains "big.bin"
vgate_assert app serial-contains "vf: cat big.bin size=100000"
vgate_assert app serial-contains "vf: cat ok bytes=100000 rts="
vgate_assert app serial-contains "cksum=0xd986"
vgate_assert app serial-contains "sub/"
vgate_assert app serial-contains "vf: cat ok bytes=10 rts=1 cksum=0x249d"
vgate_assert app serial-absent "vf: probe 32k FAILED"
vgate_assert app serial-contains "exec: loaded HF4APP.ELF size="
vgate_assert app serial-contains "hf4: hello from host"
vgate_assert app serial-exact "tasks user-exec exited status=43" 1
vgate_assert app serial-contains "exec: loaded GOSH.ELF"
# GOSH's headless exec/cat mode intentionally has no interactive ready marker.
vgate_assert app serial-contains "HF4APP.ELF | Host Hello | h"
vgate_assert app serial-contains "GOCALC.ELF | 64-bit Calc | c"
vgate_assert app serial-exact "tasks user-exec exited status=0" 1
vgate_assert app serial-exact "rx-hf4-app" 1
vgate_assert app output-contains "VF-FILE: READ HF4APP.ELF"
vgate_assert app output-contains "VF-FILE: READ APPS.TXT"
vgate_assert app output-contains "VF-FILE: STAT HF4APP.ELF"
vgate_assert app python-archive tools/gate/spec-support/live-vf.pyar assert-app-python-01

# --- Run 5: clone ---
vgate_run clone -- --script '$RUN_DIR/script-clone.txt' --script-after "tasks user-el0 exited status=7" --timeout 90
vgate_allow_rc clone 0 1
vgate_assert clone serial-contains "VirelaiOS kernel has seized control."
vgate_assert clone serial-contains "vf: probe 32k ok len=0x8000 cksum=0x0000 free=0020"
vgate_assert clone serial-contains "big.bin"
vgate_assert clone serial-contains "vf: cat big.bin size=100000"
vgate_assert clone serial-contains "vf: cat ok bytes=100000 rts="
vgate_assert clone serial-contains "cksum=0xd986"
vgate_assert clone serial-contains "sub/"
vgate_assert clone serial-contains "vf: cat ok bytes=10 rts=1 cksum=0x249d"
vgate_assert clone serial-absent "vf: probe 32k FAILED"
vgate_assert clone serial-exact "vf: clone repo -> wt1 ok" 1
vgate_assert clone serial-exact "vf: clone repo -> wt2 ok" 1
vgate_assert clone serial-exact "vf: clone repo -> wt3 ok" 1
vgate_assert clone serial-contains "wt1"
vgate_assert clone serial-contains "wt2"
vgate_assert clone serial-contains "wt3"
vgate_assert clone serial-exact "rx-vf7-clone" 1
vgate_assert clone output-contains "VF-FILE: CLONE repo"

# --- Run 6: edit ---
vgate_run edit -- --script '$RUN_DIR/script-edit.txt' --script-after "tasks user-el0 exited status=7" --timeout 90
vgate_allow_rc edit 0 1
vgate_assert edit serial-contains "VirelaiOS kernel has seized control."
vgate_assert edit serial-contains "vf: probe 32k ok len=0x8000 cksum=0x0000 free=0020"
vgate_assert edit serial-contains "big.bin"
vgate_assert edit serial-contains "vf: cat big.bin size=100000"
vgate_assert edit serial-contains "vf: cat ok bytes=100000 rts="
vgate_assert edit serial-contains "cksum=0xd986"
vgate_assert edit serial-contains "sub/"
vgate_assert edit serial-contains "vf: cat ok bytes=10 rts=1 cksum=0x249d"
vgate_assert edit serial-absent "vf: probe 32k FAILED"
vgate_assert edit serial-exact "vf: open wt1/README append h=0" 1
vgate_assert edit serial-exact "vf: write 0 n=512 wrote=512 chunks=1" 1
vgate_assert edit serial-exact "vf: fsync 0 ok" 1
vgate_assert edit serial-exact "vf: close 0 ok" 1
vgate_assert edit serial-exact "vf: cat wt1/README size=529" 1
vgate_assert edit serial-contains "bytes=529 rts="
vgate_assert edit serial-contains "cksum=0xda53"
vgate_assert edit serial-exact "rx-vf7-edit" 1
vgate_assert edit python-archive tools/gate/spec-support/live-vf.pyar assert-edit-python-01

# --- M134a (#2759): STAT carries mtime; the legacy 31-byte LIST loses
#     its last kernel consumers -------------------------------------------

vgate_file m134stat.zig <<'EOF'
// M134a probe: reads /host/pinned-mtime.txt through the metadata syscall
// (slot 79 op 0 — the stat record's mtime sits at offset 48) and lists
// /host/long through the v2 directory ABI (slot 27) so a 40-byte host
// name's survival is observed at EL0, not host-side.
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

var wire: [96]u8 align(8) = @splat(0);
var page: [16 + 16 * 272]u8 align(8) = @splat(0);

export fn _start() void {
    const rc = svc6(79, 0, @intFromPtr("/host"), 5, @intFromPtr("pinned-mtime.txt"), 16, @intFromPtr(&wire));
    puts("m134-stat rc=");
    if (rc < 0) {
        pnum(@bitCast(-rc));
        puts(" mtime_sec=?\n");
    } else {
        puts("0 mtime_sec=");
        pnum(u64le(wire[48..56]));
        puts("\n");
    }
    const tok = svc6(27, @intFromPtr("/host/long"), 10, 0, (@as(u64, 1) << 63) | 1, 0, 0);
    if (tok > 0) {
        var off: u64 = 0;
        while (true) {
            const n = svc6(27, @as(u64, @bitCast(tok)), off, @intFromPtr(&page), (@as(u64, 1) << 63) | 2, 16, 0);
            if (n <= 0) break;
            const next = u64le(page[0..8]);
            const last = page[12] == 1;
            const count: usize = page[8];
            var at: usize = 16;
            var i: usize = 0;
            while (i < count) : (i += 1) {
                const nlen = @as(usize, page[at + 264]) | (@as(usize, page[at + 265]) << 8);
                puts("m134-name ");
                if (nlen <= 256) puts(page[at .. at + nlen]);
                puts("\n");
                at += 272;
            }
            if (last) break;
            off = next;
        }
        _ = svc6(27, @as(u64, @bitCast(tok)), 0, 0, (@as(u64, 1) << 63) | 3, 0, 0);
    } else {
        puts("m134-dirv2-open-failed\n");
    }
    _ = svc6(3, 0, 0, 0, 0, 0, 0);
    unreachable;
}
EOF

# exec-order: assert-proven -- `vf ls long`/`vf cat` precede the exec;
# every assert after it reads output only M134.ELF produces (m134-stat,
# m134-name), so a probe that never ran fails the leg, never passes it.
vgate_file script-m134.txt <<'EOF'
vf ls
vf cat pinned-mtime.txt
vf ls long
exec M134.ELF
echo rx-m134
EOF

vgate_setup_python_archive tools/gate/spec-support/live-vf.pyar setup-02

# --- Run: mtime + long-name legs ---

vgate_run mtime -- --script '$RUN_DIR/script-m134.txt' --script-after "tasks user-el0 exited status=7" --timeout 90
vgate_allow_rc mtime 0 1
vgate_assert mtime serial-contains "m134-stat rc=0 mtime_sec=1700000123"
vgate_assert mtime serial-contains "m134-name a-very-long-host-file-name-123456789.txt"
vgate_assert mtime serial-contains "vf ls: long: host file-channel error"
vgate_assert mtime serial-contains "vf: cat ok"
vgate_assert mtime serial-contains "rx-m134"
vgate_assert mtime output-contains "VF-FILE: STAT pinned-mtime.txt → file size=7 mtime=1700000123"
# Arm the old-shape STAT switch for the next leg (test-only marker).
vgate_assert mtime python-archive tools/gate/spec-support/live-vf.pyar assert-mtime-python-01

# --- Run: old-shape peer still lists/reads/stats, mtime absent ---

vgate_run oldshape -- --script '$RUN_DIR/script-m134.txt' --script-after "tasks user-el0 exited status=7" --timeout 90
vgate_allow_rc oldshape 0 1
vgate_assert oldshape serial-contains "m134-stat rc=0 mtime_sec=0"
vgate_assert oldshape serial-contains "m134-name a-very-long-host-file-name-123456789.txt"
vgate_assert oldshape serial-contains "vf: cat ok"
vgate_assert oldshape serial-contains "rx-m134"
vgate_assert oldshape output-contains "VF-FILE: STAT pinned-mtime.txt → file size=7 (v1 shape)"
vgate_assert oldshape python-archive tools/gate/spec-support/live-vf.pyar assert-oldshape-python-01
