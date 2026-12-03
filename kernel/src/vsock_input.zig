//! The `virelai-input/1` guest-side client (M221c, issue #4051, ADR 0056
//! amendment) — the saveable virtio-vsock input injection channel.
//!
//! One explicit monitor command (`vsock input`) opens one long-lived,
//! guest-initiated stream to the host's `--vsock-input-port` listener. The
//! pre-auth shape mirrors `virelai-ctl/1` with a distinct HMAC domain and a
//! distinct SECRETS.TXT row; after authentication the stream carries the
//! same fixed 16-byte keyboard/pointer/wheel records as custom-virtio queue
//! 3. The idle pump drains a bounded burst, the transport FIFO is the
//! backpressure boundary, and malformed fixed records are counted rather
//! than dispatched. Never logged: key, challenge, MAC, or payload bytes.

const std = @import("std");
const console = @import("console.zig");
const input = @import("input.zig");
const measure = @import("measure.zig");
const secret = @import("secret.zig");
const spinlock = @import("spinlock.zig");
const virtio_vsock = @import("virtio_vsock.zig");

pub const input_port: u32 = 1210;
pub const auth_domain = "VIRELAI-INPUT/1 hmac-sha256";
pub const secret_key = "vsock-input";
pub const secret_uid: u32 = 0;
pub const frame_size: usize = 16;
pub const payload_cap: usize = 12;

pub const kind_keyboard: u8 = 1;
pub const kind_pointer: u8 = 2;
pub const kind_wheel: u8 = 5;

var session_lock: spinlock.Spinlock = spinlock.Spinlock.init();
var conn: virtio_vsock.Conn = .{};
var active: bool = false;
var frames_ok: u64 = 0;
var frames_malformed: u64 = 0;
var bytes_consumed: u64 = 0;
var frame_buf: [frame_size]u8 = undefined;
var frame_len: usize = 0;

pub fn is_active() bool {
    session_lock.lock();
    defer session_lock.unlock();
    return active;
}

pub fn malformed_count() u64 {
    session_lock.lock();
    defer session_lock.unlock();
    return frames_malformed;
}

pub fn frame_count() u64 {
    session_lock.lock();
    defer session_lock.unlock();
    return frames_ok;
}

fn inputKey(out: *[64]u8) ?[]const u8 {
    var recs: [secret.max_secret_entries]secret.SecretRecord = undefined;
    const n = secret.records_for(.{ .uid = secret_uid }, &recs);
    for (recs[0..n]) |*r| {
        const k = r.key[0..@as(usize, r.key_len)];
        if (std.mem.eql(u8, k, secret_key)) {
            const v = r.val[0..@as(usize, r.val_len)];
            if (v.len > out.len) return null;
            @memcpy(out[0..v.len], v);
            return out[0..v.len];
        }
    }
    return null;
}

fn hmacSha256(key: []const u8, msg: []const u8, out: *[measure.digest_len]u8) void {
    var kpad: [64]u8 = @splat(0);
    if (key.len > 64) {
        var kh: [measure.digest_len]u8 = undefined;
        measure.hash(&kh, key);
        @memcpy(kpad[0..measure.digest_len], &kh);
    } else {
        @memcpy(kpad[0..key.len], key);
    }
    var inner = measure.Sha256.init();
    var pad: [64]u8 = undefined;
    for (kpad, 0..) |b, i| pad[i] = b ^ 0x36;
    inner.update(&pad);
    inner.update(msg);
    var ih: [measure.digest_len]u8 = undefined;
    inner.final(&ih);
    var outer = measure.Sha256.init();
    for (kpad, 0..) |b, i| pad[i] = b ^ 0x5c;
    outer.update(&pad);
    outer.update(&ih);
    outer.final(out);
}

fn hexNibble(c: u8) ?u8 {
    if (c >= '0' and c <= '9') return c - '0';
    if (c >= 'a' and c <= 'f') return c - 'a' + 10;
    if (c >= 'A' and c <= 'F') return c - 'A' + 10;
    return null;
}

fn jsonStr(line: []const u8, key: []const u8) ?[]const u8 {
    var pat: [32]u8 = undefined;
    if (key.len + 3 > pat.len) return null;
    const pat_str = std.fmt.bufPrint(&pat, "\"{s}\":\"", .{key}) catch return null;
    const at = std.mem.indexOf(u8, line, pat_str) orelse return null;
    const rest = line[at + pat_str.len ..];
    const end = std.mem.indexOfScalar(u8, rest, '"') orelse return null;
    return rest[0..end];
}

fn jsonOk(line: []const u8) ?bool {
    const at = std.mem.indexOf(u8, line, "\"ok\":") orelse return null;
    const rest = line[at + 5 ..];
    if (rest.len >= 4 and std.mem.eql(u8, rest[0..4], "true")) return true;
    if (rest.len >= 5 and std.mem.eql(u8, rest[0..5], "false")) return false;
    return null;
}

fn challengeFrom(line: []const u8, out: *[32]u8) bool {
    const hex = jsonStr(line, "challenge") orelse return false;
    if (hex.len != 64) return false;
    for (0..32) |i| {
        const hi = hexNibble(hex[i * 2]) orelse return false;
        const lo = hexNibble(hex[i * 2 + 1]) orelse return false;
        out[i] = hi << 4 | lo;
    }
    return true;
}

const RecvLine = union(enum) { line: usize, eof, reset, timeout, too_long };

fn recvLine(buf: []u8) RecvLine {
    var len: usize = 0;
    var spins: usize = 0;
    var packet: [512]u8 = undefined;
    while (spins < 320_000_000) : (spins += 1) {
        const r = virtio_vsock.recv(&conn, &packet);
        switch (r.verdict) {
            .none => continue,
            .reset => return .reset,
            .eof => return if (len == 0) .eof else .{ .line = len },
            .data => {
                for (packet[0..r.len]) |b| {
                    if (b == '\n') return .{ .line = len };
                    if (len >= buf.len) return .too_long;
                    buf[len] = b;
                    len += 1;
                }
            },
        }
    }
    return .timeout;
}

/// Fixed queue-3 record validity: the byte length field must exactly match
/// the payload shape the existing input decoders consume. Unknown kinds and
/// bad lengths are malformed, never guessed or partially dispatched.
pub fn validFrame(kind: u8, len: u8) bool {
    return switch (kind) {
        kind_keyboard => len == input.keyboard_report_len,
        kind_pointer => len == input.pointer_report_len,
        kind_wheel => len == input.wheel_report_len,
        else => false,
    };
}

fn dispatchFrame() void {
    const kind = frame_buf[0];
    const len = frame_buf[2];
    if (frame_buf[1] != 0 or frame_buf[3] != 0 or !validFrame(kind, len)) {
        frames_malformed +%= 1;
        return;
    }
    var payload: [payload_cap]u8 = @splat(0);
    @memcpy(payload[0..len], frame_buf[4 .. 4 + len]);
    if (input.inject_custom_report(kind, payload[0..len])) {
        frames_ok +%= 1;
    } else {
        frames_malformed +%= 1;
    }
}

fn consumeBytes(bytes: []const u8) void {
    for (bytes) |b| {
        if (frame_len < frame_size) {
            frame_buf[frame_len] = b;
            frame_len += 1;
        }
        if (frame_len == frame_size) {
            dispatchFrame();
            frame_len = 0;
        }
    }
    bytes_consumed +%= bytes.len;
}

/// Bounded nonblocking idle-pass drain. At most four transport packets are
/// polled per pass; virtio flow control plus the fixed per-connection FIFO
/// are the backpressure boundary, and no input frame can block the shell.
pub fn pump() void {
    session_lock.lock();
    defer session_lock.unlock();
    if (!active) return;
    var packet: [512]u8 = undefined;
    var polls: usize = 0;
    while (polls < 4) : (polls += 1) {
        const r = virtio_vsock.recv(&conn, &packet);
        switch (r.verdict) {
            .data => consumeBytes(packet[0..r.len]),
            .none => break,
            .eof, .reset => {
                active = false;
                virtio_vsock.close(&conn);
                break;
            },
        }
    }
}

pub const StartResult = enum { armed, already_armed, no_device, no_credential, connect_refused, connect_timeout, bad_greeting, auth_failed, io_error };

/// Open and authenticate the long-lived input session. Synchronous and
/// bounded like one ctl connect; after `.armed`, `pump()` owns the stream.
pub fn start() StartResult {
    session_lock.lock();
    const was_active = active;
    session_lock.unlock();
    if (was_active) return .already_armed;
    if (!virtio_vsock.vs_ready) return .no_device;
    var keybuf: [64]u8 = undefined;
    const key = inputKey(&keybuf) orelse return .no_credential;

    frames_ok = 0;
    frames_malformed = 0;
    bytes_consumed = 0;
    frame_len = 0;
    const ocr = virtio_vsock.open(input_port, &conn);
    switch (ocr) {
        .connected => {},
        .refused => return .connect_refused,
        .timeout => return .connect_timeout,
    }

    var line: [256]u8 = undefined;
    var challenge: [32]u8 = undefined;
    switch (recvLine(&line)) {
        .line => |n| {
            if (!challengeFrom(line[0..n], &challenge)) {
                virtio_vsock.rst(&conn);
                return .bad_greeting;
            }
        },
        else => {
            virtio_vsock.rst(&conn);
            return .io_error;
        },
    }

    var mac: [measure.digest_len]u8 = undefined;
    var msg: [64]u8 = undefined;
    const dn = auth_domain.len;
    @memcpy(msg[0..dn], auth_domain);
    msg[dn] = 0;
    @memcpy(msg[dn + 1 .. dn + 33], &challenge);
    hmacSha256(key, msg[0 .. dn + 33], &mac);
    var hexbuf: [64]u8 = undefined;
    _ = measure.hex_digest(&hexbuf, &mac);
    var auth_line: [96]u8 = undefined;
    const auth_len = (std.fmt.bufPrint(&auth_line, "{{\"auth\":\"{s}\"}}\n", .{hexbuf[0..64]}) catch unreachable).len;
    if (virtio_vsock.send(&conn, auth_line[0..auth_len]) != .ok) {
        virtio_vsock.rst(&conn);
        return .io_error;
    }

    switch (recvLine(&line)) {
        .line => |n| {
            if (jsonOk(line[0..n]) == true) {
                session_lock.lock();
                active = true;
                session_lock.unlock();
                return .armed;
            }
            virtio_vsock.rst(&conn);
            return .auth_failed;
        },
        else => {
            virtio_vsock.rst(&conn);
            return .auth_failed;
        },
    }
}

pub fn stop() void {
    session_lock.lock();
    defer session_lock.unlock();
    if (!active) return;
    virtio_vsock.shutdown(&conn);
    virtio_vsock.close(&conn);
    active = false;
}

pub fn print_status(c: console.Console) void {
    session_lock.lock();
    defer session_lock.unlock();
    c.puts("vsock-input: ");
    c.puts(if (active) "armed" else "disarmed");
    c.puts(" frames=");
    c.print_u64(frames_ok);
    c.puts(" malformed=");
    c.print_u64(frames_malformed);
    c.puts(" dropped=");
    c.print_u64(conn.rx_overflow);
    c.puts("\n");
}

test "vsock-input frame validity matches queue-3 payload shapes" {
    try std.testing.expect(validFrame(kind_keyboard, input.keyboard_report_len));
    try std.testing.expect(validFrame(kind_pointer, input.pointer_report_len));
    try std.testing.expect(validFrame(kind_wheel, input.wheel_report_len));
    try std.testing.expect(!validFrame(kind_keyboard, input.pointer_report_len));
    try std.testing.expect(!validFrame(7, input.keyboard_report_len));
    try std.testing.expect(!validFrame(kind_wheel, payload_cap + 1));
}
