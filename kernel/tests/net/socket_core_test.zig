//! Injected B6 protocol/ownership tests, not syscall or live-network evidence.
const std = @import("std");
const core = @import("socket_core");
const wire = core.wire;
const t = std.testing;
const local: core.Endpoint = .{ .ip = .{ 10, 0, 0, 1 }, .port = 8090 };
const remote: core.Endpoint = .{ .ip = .{ 10, 0, 0, 2 }, .port = 5000 };
const other: core.Endpoint = .{ .ip = .{ 10, 0, 0, 3 }, .port = 5000 };
const guest_mac = [6]u8{ 2, 0, 0, 0, 0, 1 };
const peer_mac = [6]u8{ 2, 0, 0, 0, 0, 2 };

pub const Frame = struct {
    bytes: [wire.frame_max]u8 = undefined,
    len: usize,
    fn init(src: core.Endpoint, seq: u32, ack: u32, flags: u8, body: []const u8) Frame {
        return initTo(local, src, seq, ack, flags, body);
    }
    /// M99f (#2184): a frame addressed to any table endpoint — extra
    /// listeners and active-open connections sit on ports `init` cannot
    /// name.
    fn initTo(dst: core.Endpoint, src: core.Endpoint, seq: u32, ack: u32, flags: u8, body: []const u8) Frame {
        var segment: [wire.segment_max]u8 = undefined;
        const slen = wire.build_segment(&segment, src.ip, dst.ip, src.port, dst.port, seq, ack, flags, body);
        var frame: Frame = .{ .len = 0 };
        frame.len = wire.build_frame(&frame.bytes, &peer_mac, src.ip, guest_mac, dst.ip, segment[0..slen]);
        return frame;
    }
    fn inject(self: *const Frame, c: *core.Core, now: u64) !void {
        try c.receive(self.bytes[0..self.len], now, 100);
    }
    fn window(self: *Frame, value: u16) void {
        std.mem.writeInt(u16, self.bytes[48..50], value, .big);
        @memset(self.bytes[50..52], 0);
        std.mem.writeInt(u16, self.bytes[50..52], wire.checksum_tcp(remote.ip, local.ip, self.bytes[34..self.len]), .big);
    }
};
const Capture = struct {
    bytes: [wire.segment_max]u8 = undefined,
    len: usize = 0,
    endpoint: core.Endpoint = remote,
    mac: [6]u8 = undefined,
    fail: bool = false,
    calls: usize = 0,
    fn transmit(ctx: ?*anyopaque, out: core.Outbound) bool {
        const self: *Capture = @ptrCast(@alignCast(ctx.?));
        self.calls += 1;
        if (self.fail) return false;
        @memcpy(self.bytes[0..out.bytes.len], out.bytes);
        self.len = out.bytes.len;
        self.endpoint = out.remote;
        self.mac = out.remote_mac;
        // Independent checksum verification uses the emitted endpoints.
        std.debug.assert(wire.checksum_tcp(out.local.ip, out.remote.ip, out.bytes) == 0);
        return true;
    }
    fn drain(self: *Capture, c: *core.Core) void {
        for (0..core.conn_limit + 2) |_| if (c.flush(self, transmit) != .sent) return;
        unreachable;
    }
};
fn establish(c: *core.Core, cap: *Capture, endpoint: core.Endpoint, now: u64) !core.Handle {
    var frame = Frame.init(endpoint, 10, 0, wire.flag_syn, "");
    try frame.inject(c, now);
    cap.drain(c);
    frame = Frame.init(endpoint, 11, 101, wire.flag_ack, "");
    try frame.inject(c, now);
    return c.accept(7, c.listener.?.handle);
}
fn init(c: *core.Core) !core.Handle {
    c.* = .{};
    return c.listen(7, local, 0);
}

test "socket core: service-matrix bounds include owned wire scratch and refuse unsupported surfaces" {
    try t.expectEqual(@as(usize, 4), core.listener_limit);
    try t.expectEqual(@as(usize, 8), core.conn_limit);
    try t.expectEqual(@as(usize, 4), core.owner_limit);
    try t.expect(core.conn_slot_base + core.conn_limit <= core.dns_slot);
    try t.expect(@sizeOf(core.Core) + wire.frame_max <= core.core_limit);
    var c: core.Core = .{};
    try t.expectError(error.Unsupported, c.lookup("example.test"));
    try t.expectError(error.Unsupported, c.connect(remote));
    try t.expectError(error.InvalidArgument, c.listen(7, .{ .ip = .{ 127, 0, 0, 1 }, .port = 8090 }, 0));
    try t.expectError(error.InvalidArgument, c.listen(7, .{ .ip = local.ip, .port = 0 }, 0));
}
test "socket core: listener admission, ownership, typed and stale tokens" {
    var c: core.Core = .{};
    const listener = try init(&c);
    try t.expectError(error.Capacity, c.listen(8, local, 0));
    try t.expectError(error.AccessDenied, c.accept(8, listener));
    try t.expectError(error.AccessDenied, c.close(8, listener));
    try t.expectError(error.InvalidHandle, c.send(7, listener, "x", 0));
    try t.expectError(error.WouldBlock, c.accept(7, listener));
    try c.close(7, listener);
    const newer = try c.listen(7, local, 0);
    try t.expect(newer.value != listener.value);
    try t.expectError(error.InvalidHandle, c.ready(7, listener));
    c.next_generation = (std.math.maxInt(u64) >> core.slot_bits) + 1;
    try c.close(7, newer);
    try t.expectError(error.Capacity, c.listen(7, local, 0));
}
test "socket core: two children, third refusal uses its own address and counts overflow" {
    var c: core.Core = .{};
    const listener = try init(&c);
    var cap: Capture = .{};
    const one = try establish(&c, &cap, remote, 0);
    const two = try establish(&c, &cap, other, 0);
    try t.expectEqual(@as(usize, 2), c.liveChildren());
    try t.expectError(error.InvalidHandle, c.accept(7, one));
    try t.expectError(error.AccessDenied, c.ready(8, one));
    try t.expectError(error.AccessDenied, c.read(8, one, &.{}, 0));
    try t.expectError(error.AccessDenied, c.send(8, one, "", 0));
    try t.expectError(error.AccessDenied, c.shutdown(8, one, 0));
    try t.expectError(error.AccessDenied, c.close(8, one));
    try t.expectEqual(@as(usize, 4), try c.send(7, one, "hold", 0));
    cap.drain(&c);
    var saved: [wire.segment_max]u8 = undefined;
    const held = &c.children[0].?.tpool.segs[c.children[0].?.tx_head];
    const len = held.len;
    @memcpy(saved[0..len], held.bytes[0..len]);
    const third: core.Endpoint = .{ .ip = .{ 10, 0, 0, 9 }, .port = 6000 };
    var frame = Frame.init(third, 0xffffffff, 0, wire.flag_syn, "");
    try frame.inject(&c, 0);
    frame = Frame.init(.{ .ip = .{ 10, 0, 0, 8 }, .port = 6001 }, 50, 0, wire.flag_syn, "");
    try frame.inject(&c, 0);
    try t.expectEqual(@as(u64, 2), c.counters.capacity_refused);
    try t.expectEqual(@as(u64, 1), c.counters.refusal_dropped);
    cap.drain(&c);
    try t.expectEqualDeep(third, cap.endpoint);
    try t.expectEqualSlices(u8, &peer_mac, &cap.mac);
    try t.expectEqual(@as(u32, 0), std.mem.readInt(u32, cap.bytes[8..12], .big));
    try t.expectEqual(@as(u8, wire.flag_rst | wire.flag_ack), cap.bytes[13]);
    try t.expectEqualSlices(u8, saved[0..len], c.children[0].?.tpool.segs[c.children[0].?.tx_head].bytes[0..len]);
    try c.close(7, two);
    frame = Frame.init(third, 30, 0, wire.flag_syn, "");
    try frame.inject(&c, 0);
    try t.expectEqual(@as(usize, 2), c.liveChildren());
    try t.expectError(error.InvalidHandle, c.ready(7, two));
    try c.close(7, listener);
    try t.expectEqual(@as(usize, 0), c.liveChildren());
}
test "socket core: the named child bound saturates by name — lsat counts, RST answers, accept is WouldBlock" {
    var c: core.Core = .{};
    const listener = try init(&c);
    var cap: Capture = .{};
    // Two half-open children charge the bound; nothing is established,
    // so accept has nothing to hand out — the seam's eagain row.
    var frame = Frame.init(remote, 10, 0, wire.flag_syn, "");
    try frame.inject(&c, 0);
    frame = Frame.init(other, 20, 0, wire.flag_syn, "");
    try frame.inject(&c, 0);
    try t.expectEqual(@as(usize, core.child_limit), c.liveChildren());
    try t.expectError(error.WouldBlock, c.accept(7, listener));
    cap.drain(&c); // flush the two SYN-ACKs so the refusal is last
    // The N+1th SYN is the named refusal: lsat counts it, the refusal
    // slot answers RST+ACK to the third peer's own address, and no
    // child was minted.
    const third: core.Endpoint = .{ .ip = .{ 10, 0, 0, 9 }, .port = 6000 };
    frame = Frame.init(third, 30, 0, wire.flag_syn, "");
    try frame.inject(&c, 0);
    try t.expectEqual(@as(u64, 1), c.counters.listen_saturated);
    try t.expectEqual(@as(u64, 1), c.counters.capacity_refused);
    try t.expectEqual(@as(usize, core.child_limit), c.liveChildren());
    cap.drain(&c);
    try t.expectEqualDeep(third, cap.endpoint);
    try t.expectEqual(@as(u8, wire.flag_rst | wire.flag_ack), cap.bytes[13]);
    // The bound stays named and measured on repeat overflow.
    frame = Frame.init(third, 40, 0, wire.flag_syn, "");
    try frame.inject(&c, 0);
    try t.expectEqual(@as(u64, 2), c.counters.listen_saturated);
    try c.close(7, listener);
    try t.expectEqual(@as(usize, 0), c.liveChildren());
}
test "socket core: the owner bound caps wire-driven children — a peer cannot push an owner over bound" {
    var c: core.Core = .{};
    const listener = try init(&c);
    var cap: Capture = .{};
    // Three active-open connections charge owner 7 to owner_limit while
    // the listener itself has zero siblings — the per-listener bound
    // alone cannot see this saturation.
    const opened = [3]core.Handle{
        try c.open(7, .{ .ip = .{ 10, 0, 0, 1 }, .port = 8001 }, .{ .ip = .{ 10, 0, 0, 4 }, .port = 9001 }, peer_mac, 0, 700),
        try c.open(7, .{ .ip = .{ 10, 0, 0, 1 }, .port = 8002 }, .{ .ip = .{ 10, 0, 0, 4 }, .port = 9002 }, peer_mac, 0, 800),
        try c.open(7, .{ .ip = .{ 10, 0, 0, 1 }, .port = 8003 }, .{ .ip = .{ 10, 0, 0, 4 }, .port = 9003 }, peer_mac, 0, 900),
    };
    try t.expectEqual(@as(usize, core.owner_limit), c.ownedSockets(7));
    try t.expectEqual(@as(usize, 3), c.liveChildren());
    cap.drain(&c); // flush the three outbound SYNs so the refusal is last
    // A SYN for the unsaturated listener (siblings=0 < child_limit, one
    // child slot still free) is refused by the owner bound — the same
    // RST+ACK answer the per-listener bound gives, counted by name.
    var frame = Frame.init(remote, 10, 0, wire.flag_syn, "");
    try frame.inject(&c, 0);
    try t.expectEqual(@as(u64, 1), c.counters.owner_saturated);
    try t.expectEqual(@as(u64, 0), c.counters.listen_saturated);
    try t.expectEqual(@as(u64, 1), c.counters.capacity_refused);
    try t.expectEqual(@as(usize, 3), c.liveChildren());
    try t.expectEqual(@as(usize, core.owner_limit), c.ownedSockets(7));
    cap.drain(&c);
    try t.expectEqualDeep(remote, cap.endpoint);
    try t.expectEqual(@as(u8, wire.flag_rst | wire.flag_ack), cap.bytes[13]);
    // Freeing one socket re-opens admission — the next SYN charges the
    // last slot, landing the owner exactly at the bound.
    try c.close(7, opened[0]);
    frame = Frame.init(other, 20, 0, wire.flag_syn, "");
    try frame.inject(&c, 0);
    try t.expectEqual(@as(usize, 3), c.liveChildren());
    try t.expectEqual(@as(usize, core.owner_limit), c.ownedSockets(7));
    frame = Frame.init(remote, 30, 0, wire.flag_syn, "");
    try frame.inject(&c, 0);
    try t.expectEqual(@as(u64, 2), c.counters.owner_saturated);
    try t.expectEqual(@as(usize, core.owner_limit), c.ownedSockets(7));
    c.closeOwner(7);
    try t.expectEqual(@as(usize, 0), c.liveChildren());
    try t.expectError(error.InvalidHandle, c.accept(7, listener));
}
test "socket core: RST mid-accept frees the slot outright — no zombie against the bound" {
    var c: core.Core = .{};
    const listener = try init(&c);
    var cap: Capture = .{};
    // SYN -> SYN-ACK: a half-open child is charged one slot.
    var frame = Frame.init(remote, 10, 0, wire.flag_syn, "");
    try frame.inject(&c, 0);
    cap.drain(&c);
    try t.expectEqual(@as(usize, 1), c.liveChildren());
    // The peer's RST at rcv_nxt (instead of the handshake ACK) tears the
    // never-accepted child down: the slot frees, accept is WouldBlock,
    // and the bound admits two fresh children afterwards — nothing
    // leaked.
    frame = Frame.init(remote, 11, 101, wire.flag_rst | wire.flag_ack, "");
    try frame.inject(&c, 0);
    try t.expectEqual(@as(usize, 0), c.liveChildren());
    try t.expectError(error.WouldBlock, c.accept(7, listener));
    frame = Frame.init(remote, 40, 0, wire.flag_syn, "");
    try frame.inject(&c, 0);
    frame = Frame.init(other, 50, 0, wire.flag_syn, "");
    try frame.inject(&c, 0);
    try t.expectEqual(@as(usize, core.child_limit), c.liveChildren());
    // An established-but-never-accepted child frees the same way — the
    // handle never escaped the table.
    try c.close(7, listener);
    try t.expectEqual(@as(usize, 0), c.liveChildren());
    _ = try init(&c);
    frame = Frame.init(remote, 60, 0, wire.flag_syn, "");
    try frame.inject(&c, 0);
    cap.drain(&c);
    frame = Frame.init(remote, 61, 101, wire.flag_ack, "");
    try frame.inject(&c, 0); // handshake completes: established, unaccepted
    try t.expectEqual(@as(usize, 1), c.liveChildren());
    frame = Frame.init(remote, 61, 101, wire.flag_rst | wire.flag_ack, "");
    try frame.inject(&c, 0);
    try t.expectEqual(@as(usize, 0), c.liveChildren());
    try t.expectError(error.WouldBlock, c.accept(7, c.listener.?.handle));
}
test "socket core: RST teardown keeps the accepted/active-open/legacy terminal contracts" {
    var c: core.Core = .{};
    _ = try init(&c);
    var cap: Capture = .{};
    const h = try establish(&c, &cap, remote, 0); // established + accepted
    // A wrong-sequence RST is a duplicate, not a teardown.
    var frame = Frame.init(remote, 99, 101, wire.flag_rst | wire.flag_ack, "");
    try frame.inject(&c, 0);
    try t.expectEqual(@as(u64, 1), c.counters.duplicates);
    try t.expectEqual(@as(usize, 1), c.liveChildren());
    // In-sequence RST on an ACCEPTED child: terminal .reset, still
    // charged until close — the owner holds the handle.
    frame = Frame.init(remote, 11, 101, wire.flag_rst | wire.flag_ack, "");
    try frame.inject(&c, 0);
    try t.expect((try c.ready(7, h)).terminal);
    try t.expectEqual(core.Outcome.reset, try c.status(7, h));
    try t.expectEqual(@as(usize, 1), c.liveChildren());
    try c.close(7, h);
    try t.expectEqual(@as(usize, 0), c.liveChildren());
    // An active-open connection holds its handle the same way.
    const opened = try c.open(8, .{ .ip = .{ 10, 0, 0, 1 }, .port = 8000 }, .{ .ip = .{ 10, 0, 0, 2 }, .port = 9000 }, peer_mac, 0, 700);
    cap.drain(&c);
    frame = Frame.initTo(.{ .ip = .{ 10, 0, 0, 1 }, .port = 8000 }, .{ .ip = .{ 10, 0, 0, 2 }, .port = 9000 }, 0, 701, wire.flag_rst | wire.flag_ack, "");
    try frame.inject(&c, 0);
    try t.expectEqual(@as(usize, 1), c.liveChildren());
    try t.expectEqual(core.Outcome.reset, try c.status(8, opened));
    try c.close(8, opened);
    // A legacy listener's ESTABLISHED unaccepted child keeps the
    // terminal verdict the slot-30 drain arm reads; only its half-open
    // children free outright.
    const legacy = try init(&c);
    try c.markLegacy(7, legacy);
    frame = Frame.init(remote, 60, 0, wire.flag_syn, "");
    try frame.inject(&c, 0);
    cap.drain(&c);
    frame = Frame.init(remote, 61, 101, wire.flag_ack, "");
    try frame.inject(&c, 0);
    frame = Frame.init(remote, 61, 101, wire.flag_rst | wire.flag_ack, "");
    try frame.inject(&c, 0);
    try t.expectEqual(@as(usize, 1), c.liveChildren());
    const dead = try c.accept(7, legacy);
    try t.expectEqual(core.Outcome.reset, try c.status(7, dead));
    try c.close(7, dead);
    frame = Frame.init(remote, 70, 0, wire.flag_syn, "");
    try frame.inject(&c, 0);
    frame = Frame.init(remote, 71, 101, wire.flag_rst | wire.flag_ack, "");
    try frame.inject(&c, 0);
    try t.expectEqual(@as(usize, 0), c.liveChildren());
    try c.close(7, legacy);
}
test "socket core: partial reads, the honest window and exact sequence prevent duplicate delivery" {
    var c: core.Core = .{};
    _ = try init(&c);
    var cap: Capture = .{};
    const h = try establish(&c, &cap, remote, 0);
    var frame = Frame.init(remote, 11, 101, wire.flag_ack, "abcdef");
    try frame.inject(&c, 1);
    cap.drain(&c);
    // M99h (#2186, h2): the advertised window is the queue's real free
    // space — six buffered bytes shrink it, never zero it.
    try t.expectEqual(@as(u16, core.recv_window - 6), std.mem.readInt(u16, cap.bytes[14..16], .big));
    var buf: [8]u8 = undefined;
    try t.expectEqual(@as(usize, 2), try c.read(7, h, buf[0..2], 1));
    try t.expectEqualStrings("ab", buf[0..2]);
    try t.expect((try c.ready(7, h)).read);
    // A retransmitted duplicate re-ACKs and counts — the stream is not
    // delivered twice.
    try frame.inject(&c, 1);
    try t.expectEqual(@as(u64, 1), c.counters.duplicates);
    // The next in-order segment appends to the contiguous prefix (a
    // partial read leaves the tail queued — "cdefnext" is one buffer).
    frame = Frame.init(remote, 17, 101, wire.flag_ack, "next");
    try frame.inject(&c, 1);
    try t.expectEqual(@as(usize, 4), try c.read(7, h, buf[0..4], 1));
    try t.expectEqualStrings("cdef", buf[0..4]);
    cap.drain(&c);
    // The drained ACK is the read-triggered window update — four bytes
    // were still queued when it was built.
    try t.expectEqual(@as(u16, core.recv_window - 4), std.mem.readInt(u16, cap.bytes[14..16], .big));
    try t.expectEqual(@as(usize, 4), try c.read(7, h, &buf, 1));
    try t.expectEqualStrings("next", buf[0..4]);
    try t.expectError(error.WouldBlock, c.read(7, h, &buf, 1));
}
test "socket core: full IPv4 tuple and malformed packets cannot mutate a child" {
    var c: core.Core = .{};
    _ = try init(&c);
    var cap: Capture = .{};
    const h = try establish(&c, &cap, remote, 0);
    var frame = Frame.init(other, 11, 101, wire.flag_ack, "foreign");
    try frame.inject(&c, 0);
    try t.expect(!(try c.ready(7, h)).read);
    frame = Frame.init(remote, 11, 101, wire.flag_ack, "good");
    for (0..frame.len) |cut| try c.receive(frame.bytes[0..cut], 0, 100);
    try t.expect(!(try c.ready(7, h)).read);
    var bad = frame;
    bad.bytes[50] ^= 1;
    try bad.inject(&c, 0);
    bad = frame;
    bad.bytes[46] = 0x60;
    try bad.inject(&c, 0);
    bad = frame;
    bad.bytes[20] = 0x20;
    try bad.inject(&c, 0);
    bad = frame;
    bad.bytes[14] = 0x46;
    try bad.inject(&c, 0);
    bad = frame;
    bad.bytes[33] = 9;
    try bad.inject(&c, 0);
    try t.expect(!(try c.ready(7, h)).read);
    try frame.inject(&c, 0);
    var buf: [8]u8 = undefined;
    try t.expectEqual(@as(usize, 4), try c.read(7, h, &buf, 0));
}
test "socket core: send enforces window backpressure and short counts without replacing pending data" {
    var c: core.Core = .{};
    _ = try init(&c);
    var cap: Capture = .{};
    const h = try establish(&c, &cap, remote, 0);
    const body: [wire.payload_max + 1]u8 = @splat('z');
    // M213b (#3877): the send window — not a lone in-flight segment — is
    // the backpressure bound. The injected peer advertises wire.window
    // (4096), tighter than cwnd: two full segments and a 1176-byte
    // partial fill it; the edge short-counts, then the bound refuses.
    try t.expectEqual(@as(usize, wire.payload_max), try c.send(7, h, &body, 0));
    try t.expect((try c.ready(7, h)).write);
    try t.expectEqual(@as(usize, wire.payload_max), try c.send(7, h, &body, 0));
    try t.expectEqual(@as(usize, 4096 - 2 * wire.payload_max), try c.send(7, h, &body, 0));
    try t.expect(!(try c.ready(7, h)).write);
    try t.expectError(error.WouldBlock, c.send(7, h, "overwrite", 0));
    cap.fail = true;
    try t.expectEqual(core.Flush.refused, c.flush(&cap, Capture.transmit));
    try t.expect(!c.children[0].?.tpool.segs[c.children[0].?.tx_head].sent);
    cap.fail = false;
    cap.drain(&c);
    // A mid-segment ack honestly frees its already-covered bytes — the
    // window opens before the whole segment retires.
    var frame = Frame.init(remote, 11, 101 + wire.payload_max - 1, wire.flag_ack, "");
    try frame.inject(&c, 0);
    try t.expect((try c.ready(7, h)).write);
    // Cover the first segment: its ring slot retires.
    frame = Frame.init(remote, 11, 101 + wire.payload_max, wire.flag_ack, "");
    try frame.inject(&c, 0);
    try t.expectEqual(@as(u8, 2), c.children[0].?.tx_count);
    try t.expect((try c.ready(7, h)).write);
    // Cover the whole queue: the window reopens whole.
    frame = Frame.init(remote, 11, 101 + 4096, wire.flag_ack, "");
    try frame.inject(&c, 0);
    try t.expectEqual(@as(u8, 0), c.children[0].?.tx_count);
    try t.expect((try c.ready(7, h)).write);
}
test "socket core: byte-identical retransmission and ACK stop, failed TX retries fairly" {
    var c: core.Core = .{};
    _ = try init(&c);
    var cap: Capture = .{};
    const h = try establish(&c, &cap, remote, 0);
    _ = try establish(&c, &cap, other, 0);
    _ = try c.send(7, h, "hello", 0);
    cap.drain(&c);
    const original = cap.bytes;
    const len = cap.len;
    // M99h (#2186, h3): the handshake ACK sampled r = 0, so the adaptive
    // RTO sits at the 200 ms floor — the retransmission clock is the
    // estimator's, not the fixed 3 s.
    try c.poll(core.rto_floor_ns - 1);
    try t.expectEqual(core.Flush.empty, c.flush(&cap, Capture.transmit));
    try c.poll(core.rto_floor_ns);
    cap.fail = true;
    try t.expectEqual(core.Flush.refused, c.flush(&cap, Capture.transmit));
    try t.expectEqual(@as(u8, 0), c.children[0].?.tpool.segs[c.children[0].?.tx_head].retries);
    cap.fail = false;
    cap.drain(&c);
    try t.expectEqualSlices(u8, original[0..len], cap.bytes[0..cap.len]);
    try t.expectEqual(@as(u64, 1), c.counters.retransmitted);
    try t.expectEqual(core.rto_floor_ns * 2, c.children[0].?.rto_ns_cur); // §5.5 backoff
    var frame = Frame.init(remote, 11, 106, wire.flag_ack, "");
    try frame.inject(&c, core.rto_floor_ns);
    try c.poll(core.rto_ns * 2);
    try t.expectEqual(core.Flush.empty, c.flush(&cap, Capture.transmit));
}
test "socket core: half-open deadline boundary retains a charged, acceptable failure" {
    var c: core.Core = .{};
    const listener = try init(&c);
    var frame = Frame.init(remote, 10, 0, wire.flag_syn, "");
    try frame.inject(&c, 0);
    try frame.inject(&c, 0);
    try t.expectEqual(@as(usize, 1), c.liveChildren());
    try c.poll(core.deadline_ns - 1);
    try t.expect(!(try c.ready(7, listener)).accept);
    try c.poll(core.deadline_ns);
    try t.expect((try c.ready(7, listener)).accept);
    const h = try c.accept(7, listener);
    try t.expectEqual(core.Outcome.timeout, try c.status(7, h));
    try t.expectError(error.TimedOut, c.send(7, h, "x", core.deadline_ns));
    var buffer: [1]u8 = undefined;
    try t.expectError(error.TimedOut, c.read(7, h, &buffer, core.deadline_ns));
    try t.expectEqual(@as(usize, 1), c.liveChildren());
    try c.close(7, h);
    try t.expectEqual(@as(usize, 0), c.liveChildren());
}
test "socket core: read/write/close deadlines expire without a transport or scheduler" {
    for (0..3) |mode| {
        var c: core.Core = .{};
        _ = try init(&c);
        var cap: Capture = .{};
        const h = try establish(&c, &cap, remote, 0);
        if (mode == 1) {
            _ = try c.send(7, h, "pending", 0);
            // Isolate the write timeout from the read timeout.
            var frame = Frame.init(remote, 11, 101, wire.flag_ack, "r");
            try frame.inject(&c, 1);
            var byte: [1]u8 = undefined;
            _ = try c.read(7, h, &byte, 1);
        }
        if (mode == 2) try c.shutdown(7, h, 1);
        const expires = core.deadline_ns + @as(u64, if (mode == 2) 1 else 0);
        try c.poll(expires - 1);
        try t.expect(!(try c.ready(7, h)).terminal);
        try c.poll(expires);
        try t.expect((try c.ready(7, h)).terminal);
        try t.expectEqual(core.Outcome.timeout, try c.status(7, h));
        try t.expectEqual(@as(u8, 0), c.children[0].?.tx_count);
        try t.expectEqual(@as(usize, 1), c.liveChildren());
        c.closeOwner(7);
        try t.expectEqual(@as(usize, 0), c.liveChildren());
    }
}
test "socket core: clean FIN drains payload, reset differs from EOF, graceful FIN completes" {
    var c: core.Core = .{};
    _ = try init(&c);
    var cap: Capture = .{};
    const h = try establish(&c, &cap, remote, 0);
    var frame = Frame.init(remote, 11, 101, wire.flag_ack | wire.flag_fin, "last");
    try frame.inject(&c, 0);
    try t.expect(!(try c.ready(7, h)).write);
    var buf: [8]u8 = undefined;
    try t.expectEqual(@as(usize, 4), try c.read(7, h, &buf, 0));
    try t.expectEqualStrings("last", buf[0..4]);
    try t.expectEqual(@as(usize, 0), try c.read(7, h, &buf, 0));
    cap.drain(&c);
    frame = Frame.init(remote, 16, 102, wire.flag_ack, "");
    try frame.inject(&c, 0);
    try t.expectEqual(core.Outcome.eof, try c.status(7, h));
    try c.close(7, h);
    const reset = try establish(&c, &cap, remote, 0);
    frame = Frame.init(remote, 11, 101, wire.flag_rst | wire.flag_ack, "");
    try frame.inject(&c, 0);
    try t.expectError(error.PeerReset, c.read(7, reset, &buf, 0));
    try t.expect((try c.ready(7, reset)).terminal);
    try c.close(7, reset);
    const closing = try establish(&c, &cap, remote, 0);
    try c.shutdown(7, closing, 0);
    cap.drain(&c);
    frame = Frame.init(remote, 11, 102, wire.flag_fin | wire.flag_ack, "");
    try frame.inject(&c, 0);
    try t.expectEqual(core.Outcome.eof, try c.status(7, closing));
}
test "socket core: owner death covers every state and never reuses a stale token" {
    for (0..4) |mode| {
        var c: core.Core = .{};
        const l = try init(&c);
        var cap: Capture = .{};
        if (mode != 0) {
            if (mode == 1) {
                var frame = Frame.init(remote, 10, 0, wire.flag_syn, "");
                try frame.inject(&c, 0);
            } else {
                const h = try establish(&c, &cap, remote, 0);
                if (mode == 3) try c.shutdown(7, h, 0);
            }
        }
        c.closeOwner(8);
        try t.expect(c.listener != null);
        c.closeOwner(7);
        c.closeOwner(7);
        try t.expect(c.listener == null);
        try t.expectEqual(@as(usize, 0), c.liveChildren());
        const next = try c.listen(7, local, 0);
        try t.expect(next.value != l.value);
        try t.expectError(error.InvalidHandle, c.close(7, l));
    }
}
test "socket core: monotonic time and overflowing deadline arithmetic are bounded" {
    var c: core.Core = .{};
    _ = try c.listen(7, local, std.math.maxInt(u64) - 1);
    var frame = Frame.init(remote, 10, 0, wire.flag_syn, "");
    try frame.inject(&c, std.math.maxInt(u64) - 1);
    try t.expectError(error.ClockWentBackwards, c.poll(0));
    try c.poll(std.math.maxInt(u64));
    try t.expectEqual(core.State.terminal, c.children[0].?.state);
}

test "socket core: expired receive and application operations cannot bypass poll deadlines" {
    for (0..3) |mode| {
        var c: core.Core = .{};
        const l = try init(&c);
        var cap: Capture = .{};
        if (mode == 0) {
            var frame = Frame.init(remote, 10, 0, wire.flag_syn, "");
            try frame.inject(&c, 0);
            cap.drain(&c);
            frame = Frame.init(remote, 11, 101, wire.flag_ack, "late");
            try frame.inject(&c, core.deadline_ns);
            const h = try c.accept(7, l);
            try t.expectEqual(core.Outcome.timeout, try c.status(7, h));
        } else {
            const h = try establish(&c, &cap, remote, 0);
            if (mode == 1) {
                try t.expectError(error.TimedOut, c.send(7, h, "late", core.deadline_ns));
            } else {
                var buffer: [8]u8 = undefined;
                try t.expectError(error.TimedOut, c.read(7, h, &buffer, core.deadline_ns));
            }
        }
    }
}
test "socket core: the retry ceiling is subordinate to the thirty-second outer deadline" {
    var c: core.Core = .{};
    _ = try init(&c);
    var cap: Capture = .{};
    const h = try establish(&c, &cap, remote, 0);
    _ = try c.send(7, h, "dark", 0);
    cap.drain(&c);
    // M99h (#2186, h3): the estimator sampled r = 0, so the RTO walks
    // the §5.5 backoff ladder 0.2 + 0.4 + ... — the next due time is
    // each connection's own `rto_ns_cur`. The 30 s deadline still wins:
    // 25.4 s of backoff admits exactly seven retransmissions before the
    // eighth (due at 51 s) loses to the deadline.
    var now: u64 = 0;
    for (0..core.retry_limit) |_| {
        now += c.children[0].?.rto_ns_cur;
        try c.poll(now);
        cap.drain(&c);
    }
    try t.expectEqual(@as(u64, 7), c.counters.retransmitted);
    try t.expectEqual(core.Flush.empty, c.flush(&cap, Capture.transmit));
    try t.expectEqual(core.Outcome.timeout, try c.status(7, h));
    try t.expect(c.counters.retransmitted <= core.retry_limit);
}
test "socket core: stalled TX does not block other child or refusal progress" {
    var c: core.Core = .{};
    _ = try init(&c);
    var cap: Capture = .{};
    const first = try establish(&c, &cap, remote, 0);
    const second = try establish(&c, &cap, other, 0);
    _ = try c.send(7, first, "stalled", 0);
    _ = try c.send(7, second, "progress", 0);
    cap.fail = true;
    try t.expectEqual(core.Flush.refused, c.flush(&cap, Capture.transmit));
    cap.fail = false;
    try t.expectEqual(core.Flush.sent, c.flush(&cap, Capture.transmit));
    try t.expectEqualDeep(other, cap.endpoint);
    try t.expect(!c.children[0].?.tpool.segs[c.children[0].?.tx_head].sent and
        c.children[1].?.tpool.segs[c.children[1].?.tx_head].sent);
    var frame = Frame.init(other, 11, 109, wire.flag_ack, "");
    try frame.inject(&c, 0);
    try t.expect((try c.ready(7, second)).write);
    // M213b: the stalled child's segment still occupies its slot — the
    // sibling's ack freed nothing of ITS queue (its window has room, so
    // write-readiness is not the hold-up; the failed transmit is).
    try t.expectEqual(@as(u8, 1), c.children[0].?.tx_count);
    try t.expect(!c.children[0].?.tpool.segs[c.children[0].?.tx_head].sent);
}
test "socket core: repeated close/death fully recovers bounded capacity without token aliasing" {
    var c: core.Core = .{};
    var previous: ?core.Handle = null;
    var cap: Capture = .{};
    for (0..64) |_| {
        const listener = try c.listen(7, local, 0);
        const h = try establish(&c, &cap, remote, 0);
        if (previous) |stale| try t.expectError(error.InvalidHandle, c.send(7, stale, "stale", 0));
        previous = h;
        try c.close(7, listener);
        try t.expectEqual(@as(usize, 0), c.liveChildren());
        try t.expect(c.listener == null and c.refusal == null);
        c.closeOwner(7);
    }
}
test "socket core: clean FIN retains unread bytes across graceful completion" {
    var c: core.Core = .{};
    _ = try init(&c);
    var cap: Capture = .{};
    const h = try establish(&c, &cap, remote, 0);
    var frame = Frame.init(remote, 11, 101, wire.flag_fin | wire.flag_ack, "tail");
    try frame.inject(&c, 0);
    cap.drain(&c);
    frame = Frame.init(remote, 16, 102, wire.flag_ack, "");
    try frame.inject(&c, 0);
    try t.expectEqual(core.Outcome.eof, try c.status(7, h));
    var output: [8]u8 = undefined;
    try t.expectEqual(@as(usize, 4), try c.read(7, h, &output, 0));
    try t.expectEqualStrings("tail", output[0..4]);
    try t.expectEqual(@as(usize, 0), try c.read(7, h, &output, 0));
}

test "socket core: peer zero-window backpressure and short-window writes are explicit" {
    var c: core.Core = .{};
    _ = try init(&c);
    var cap: Capture = .{};
    const h = try establish(&c, &cap, remote, 0);
    var frame = Frame.init(remote, 11, 101, wire.flag_ack, "");
    frame.window(0);
    try frame.inject(&c, 0);
    try t.expect(!(try c.ready(7, h)).write);
    try t.expectError(error.WouldBlock, c.send(7, h, "hello", 0));
    frame.window(2);
    try frame.inject(&c, 0);
    try t.expect((try c.ready(7, h)).write);
    try t.expectEqual(@as(usize, 2), try c.send(7, h, "hello", 0));
    // An ACK must not retire data before the transport accepted it.
    frame = Frame.init(remote, 11, 103, wire.flag_ack, "");
    try frame.inject(&c, 0);
    try t.expectEqual(@as(u16, 22), c.children[0].?.tpool.segs[c.children[0].?.tx_head].len);
    cap.drain(&c);
    try frame.inject(&c, 0);
    try t.expect((try c.ready(7, h)).write);
}

test "socket core: repeated SYNs cannot bypass ten retries or overflow the retry counter" {
    var c: core.Core = .{};
    const listener = try init(&c);
    var cap: Capture = .{};
    var frame = Frame.init(remote, 10, 0, wire.flag_syn, "");
    try frame.inject(&c, 0);
    cap.drain(&c);
    for (0..300) |_| {
        try frame.inject(&c, 0);
        cap.drain(&c);
    }
    try t.expectEqual(@as(u64, core.retry_limit), c.counters.retransmitted);
    const h = try c.accept(7, listener);
    try t.expectEqual(core.Outcome.timeout, try c.status(7, h));
    try t.expectEqual(@as(usize, 1), c.liveChildren());
    // A charged terminal tuple must refuse reconnect, not silently replace it.
    const previous = c.children[0].?.handle;
    try frame.inject(&c, 0);
    cap.drain(&c);
    try t.expectEqualDeep(remote, cap.endpoint);
    try t.expectEqual(@as(u8, wire.flag_rst | wire.flag_ack), cap.bytes[13]);
    try t.expectEqual(previous.value, c.children[0].?.handle.value);
}
test "socket core: unexpected SYN-ACK cannot retire established pending data" {
    var c: core.Core = .{};
    _ = try init(&c);
    var cap: Capture = .{};
    const h = try establish(&c, &cap, remote, 0);
    _ = try c.send(7, h, "hold", 0);
    cap.drain(&c);
    var frame = Frame.init(remote, 11, 105, wire.flag_syn | wire.flag_ack, "");
    try frame.inject(&c, 0);
    try t.expectEqual(@as(u16, 24), c.children[0].?.tpool.segs[c.children[0].?.tx_head].len);
    try t.expectEqual(@as(u8, 1), c.children[0].?.tx_count);
}

test "socket core: checksum-valid fragments and reserved IPv4 flags are refused" {
    var c: core.Core = .{};
    _ = try init(&c);
    var cap: Capture = .{};
    const h = try establish(&c, &cap, remote, 0);
    var frame = Frame.init(remote, 11, 101, wire.flag_ack, "valid");
    for ([_]u16{ 0x2000, 1, 0x8000 }) |flags| {
        var bad = frame;
        std.mem.writeInt(u16, bad.bytes[20..22], flags, .big);
        @memset(bad.bytes[24..26], 0);
        std.mem.writeInt(u16, bad.bytes[24..26], wire.fold(wire.sum_words(bad.bytes[14..34])), .big);
        try bad.inject(&c, 0);
        try t.expect(!(try c.ready(7, h)).read);
    }
    try t.expectEqual(@as(u64, 3), c.counters.malformed);
    // DF is the only accepted flag and does not make this packet a fragment.
    std.mem.writeInt(u16, frame.bytes[20..22], 0x4000, .big);
    @memset(frame.bytes[24..26], 0);
    std.mem.writeInt(u16, frame.bytes[24..26], wire.fold(wire.sum_words(frame.bytes[14..34])), .big);
    try frame.inject(&c, 0);
    try t.expect((try c.ready(7, h)).read);
}

// --- M99f (#2184): the real per-process socket table -------------------------

test "socket core: four listeners fill, the fifth refuses, and close reclaims the slot" {
    var c: core.Core = .{};
    var handles: [core.listener_limit]core.Handle = undefined;
    for (0..core.listener_limit) |i| {
        handles[i] = try c.listen(@intCast(7 + i), .{ .ip = local.ip, .port = @intCast(8090 + i) }, 0);
    }
    const first = handles[0];
    const second = handles[1];
    // The system listener bound, the one-listener-per-owner bound and the
    // shared-port refusal are all honest Capacity, not silent sharing.
    try t.expectError(error.Capacity, c.listen(20, .{ .ip = local.ip, .port = 8099 }, 0));
    try t.expectError(error.Capacity, c.listen(8, .{ .ip = local.ip, .port = 8098 }, 0));
    try t.expectError(error.Capacity, c.listen(20, local, 0));
    try t.expect((first.value & core.slot_mask) != (second.value & core.slot_mask));
    // Closing a mid-table listener frees its slot and port; the stale token
    // is dead even after a new listener lands in it (the generation turns).
    try c.close(8, second);
    const newer = try c.listen(20, .{ .ip = local.ip, .port = 8091 }, 0);
    try t.expectError(error.InvalidHandle, c.ready(8, second));
    try t.expect((newer.value & core.slot_mask) == (second.value & core.slot_mask));
    try t.expect(newer.value != second.value);
    try c.close(7, first);
    var live: usize = 0;
    for ([_]u64{ 9, 10, 11, 12, 20 }) |owner| live += c.ownedSockets(owner);
    try t.expectEqual(core.listener_limit - 1, live);
}

test "socket core: children across two listeners demux by tuple and close reclaims only siblings" {
    var c: core.Core = .{};
    const first = try c.listen(7, local, 0);
    const second_l: core.Endpoint = .{ .ip = local.ip, .port = 8091 };
    const second = try c.listen(8, second_l, 0);
    var cap: Capture = .{};
    var f = Frame.init(remote, 10, 0, wire.flag_syn, "");
    try f.inject(&c, 0);
    var g = Frame.initTo(second_l, other, 20, 0, wire.flag_syn, "");
    try g.inject(&c, 0);
    try t.expectEqual(@as(usize, 2), c.liveChildren());
    cap.drain(&c);
    f = Frame.init(remote, 11, 101, wire.flag_ack, "");
    try f.inject(&c, 0);
    const child0 = try c.accept(7, first);
    g = Frame.initTo(second_l, other, 21, 101, wire.flag_ack, "");
    try g.inject(&c, 0);
    const child1 = try c.accept(8, second);
    try t.expect((child0.value & core.slot_mask) != (child1.value & core.slot_mask));
    // Payload to listener-1's tuple never reaches listener-0's child.
    g = Frame.initTo(second_l, other, 21, 101, wire.flag_ack, "hi");
    try g.inject(&c, 0);
    var buf: [8]u8 = undefined;
    try t.expectError(error.WouldBlock, c.read(7, child0, &buf, 0));
    try t.expectEqual(@as(usize, 2), try c.read(8, child1, &buf, 0));
    try t.expectEqualStrings("hi", buf[0..2]);
    // Closing one listener reclaims only ITS children — the other
    // listener's connection is untouched.
    try c.close(7, first);
    try t.expectError(error.InvalidHandle, c.status(7, child0));
    try t.expectEqual(core.Outcome.none, try c.status(8, child1));
    try t.expectEqual(@as(usize, 1), c.liveChildren());
    try c.close(8, second);
    try t.expectEqual(@as(usize, 0), c.liveChildren());
}

test "socket core: active open SYN-ACK establishes, stale conn token dies on reuse" {
    var c: core.Core = .{};
    var cap: Capture = .{};
    const isn: u32 = 0x11111111;
    const server: core.Endpoint = .{ .ip = .{ 10, 0, 0, 2 }, .port = 80 };
    const h = try c.open(7, .{ .ip = local.ip, .port = 8000 }, server, peer_mac, 0, isn);
    cap.drain(&c); // the queued SYN goes out to the server tuple
    try t.expectEqualDeep(server, cap.endpoint);
    try t.expectEqual(@as(u8, wire.flag_syn), cap.bytes[13]);
    try t.expectEqual(isn, std.mem.readInt(u32, cap.bytes[4..8], .big));
    try t.expectEqual(@as(usize, 1), c.liveChildren());
    try t.expectEqual(core.no_parent, c.children[0].?.parent);
    // A SYN-ACK covering our SYN completes the handshake and queues the ACK.
    var frame = Frame.initTo(.{ .ip = local.ip, .port = 8000 }, server, 77, isn +% 1, wire.flag_syn | wire.flag_ack, "");
    try frame.inject(&c, 0);
    try t.expectEqual(core.State.established, c.children[0].?.state);
    cap.drain(&c);
    try t.expectEqual(@as(u8, wire.flag_ack), cap.bytes[13]);
    try t.expect((try c.ready(7, h)).write);
    // Data flows both ways on the one table engine.
    try t.expectEqual(@as(usize, 2), try c.send(7, h, "hi", 0));
    cap.drain(&c);
    frame = Frame.initTo(.{ .ip = local.ip, .port = 8000 }, server, 78, isn +% 3, wire.flag_ack, "yo");
    try frame.inject(&c, 0);
    var buf: [8]u8 = undefined;
    try t.expectEqual(@as(usize, 2), try c.read(7, h, &buf, 0));
    try t.expectEqualStrings("yo", buf[0..2]);
    // Close + re-open into the same slot: the old handle is dead.
    try c.close(7, h);
    const again = try c.open(7, .{ .ip = local.ip, .port = 8000 }, server, peer_mac, 0, isn);
    try t.expectError(error.InvalidHandle, c.send(7, h, "x", 0));
    try t.expect((again.value & core.slot_mask) == (h.value & core.slot_mask));
    try c.close(7, again);
    try t.expectEqual(@as(usize, 0), c.liveChildren());
}

test "socket core: owner and system bounds are honest Capacity, owner death reclaims" {
    var c: core.Core = .{};
    var cap: Capture = .{};
    const server: core.Endpoint = .{ .ip = .{ 10, 0, 0, 2 }, .port = 80 };
    const second_l: core.Endpoint = .{ .ip = local.ip, .port = 8091 };
    _ = try c.listen(7, local, 0);
    // Owner 7: listener + two children = 3 sockets; a fourth fits.
    _ = try establish(&c, &cap, remote, 0);
    _ = try establish(&c, &cap, other, 0);
    _ = try c.open(7, .{ .ip = local.ip, .port = 8000 }, server, peer_mac, 0, 5);
    // The fifth socket for the same owner is refused at the door.
    try t.expectError(error.Capacity, c.open(7, .{ .ip = local.ip, .port = 8001 }, server, peer_mac, 0, 5));
    // No silent port sharing: another owner cannot claim a live local port.
    try t.expectError(error.Capacity, c.open(8, local, server, peer_mac, 0, 5));
    // A second listener with no children lets the system connection bound
    // be the refusal cause — neither its child nor owner bound is full.
    _ = try c.listen(8, second_l, 0);
    for (0..2) |i| {
        _ = try c.open(8, .{ .ip = local.ip, .port = @intCast(8002 + i) }, server, peer_mac, 0, 5);
    }
    for (0..3) |i| {
        _ = try c.open(9, .{ .ip = local.ip, .port = @intCast(8004 + i) }, server, peer_mac, 0, 5);
    }
    try t.expectEqual(core.conn_limit, c.liveChildren());
    try t.expectError(error.Capacity, c.open(10, .{ .ip = local.ip, .port = 8007 }, server, peer_mac, 0, 5));
    cap.drain(&c); // queued outbound SYNs leave the refusal as the only pending TX
    const third: core.Endpoint = .{ .ip = .{ 10, 0, 0, 9 }, .port = 6000 };
    var frame = Frame.initTo(second_l, third, 30, 0, wire.flag_syn, "");
    try frame.inject(&c, 0);
    try t.expectEqual(@as(u64, 1), c.counters.capacity_refused);
    try t.expectEqual(@as(u64, 0), c.counters.listen_saturated);
    try t.expectEqual(@as(u64, 0), c.counters.owner_saturated);
    cap.drain(&c);
    try t.expectEqualDeep(third, cap.endpoint);
    try t.expectEqual(@as(u8, wire.flag_rst | wire.flag_ack), cap.bytes[13]);
    // Owner death reclaims all of one owner's sockets and nothing else's.
    c.closeOwner(7);
    try t.expectEqual(@as(usize, 0), c.ownedSockets(7));
    try t.expectEqual(core.conn_limit - 3, c.liveChildren());
}

test "socket core: a full connection table reclaims on close and on owner death" {
    var c: core.Core = .{};
    const server: core.Endpoint = .{ .ip = .{ 10, 0, 0, 2 }, .port = 80 };
    var handles: [core.conn_limit]core.Handle = undefined;
    var owners: [core.conn_limit]u64 = undefined;
    for (0..core.conn_limit) |i| {
        const owner: u64 = @intCast(20 + i / core.owner_limit);
        owners[i] = owner;
        handles[i] = try c.open(owner, .{ .ip = local.ip, .port = @intCast(8100 + i) }, server, peer_mac, 0, @intCast(1000 + i));
    }
    try t.expectEqual(core.conn_limit, c.liveChildren());
    try t.expectError(error.Capacity, c.open(99, .{ .ip = local.ip, .port = 8200 }, server, peer_mac, 0, 2000));

    // Explicit close frees exactly one slot at the system bound; the next
    // mint reuses the slot without aliasing the dead generation.
    try c.close(owners[0], handles[0]);
    try t.expectEqual(core.conn_limit - 1, c.liveChildren());
    const reopened = try c.open(99, .{ .ip = local.ip, .port = 8200 }, server, peer_mac, 0, 2000);
    try t.expectEqual(core.conn_limit, c.liveChildren());
    try t.expect((reopened.value & core.slot_mask) == (handles[0].value & core.slot_mask));
    try t.expectError(error.InvalidHandle, c.close(owners[0], handles[0]));
    try t.expectError(error.Capacity, c.open(98, .{ .ip = local.ip, .port = 8201 }, server, peer_mac, 0, 2001));

    // Owner death reclaims every remaining socket of that owner, no more.
    c.closeOwner(20);
    try t.expectEqual(@as(usize, 0), c.ownedSockets(20));
    try t.expectEqual(core.conn_limit - 3, c.liveChildren());
    c.closeOwner(21);
    try t.expectEqual(@as(usize, 0), c.ownedSockets(21));
    try t.expectEqual(@as(usize, 1), c.liveChildren());
    try c.close(99, reopened);
    try t.expectEqual(@as(usize, 0), c.liveChildren());
}

// --- M99h (#2186): options, the bounded reassembly window, adaptive RTO -

test "socket core: the active-open SYN advertises MSS 1460; the passive SYN-ACK does too" {
    var c: core.Core = .{};
    var cap: Capture = .{};
    const server: core.Endpoint = .{ .ip = .{ 10, 0, 0, 2 }, .port = 80 };
    const h = try c.open(7, .{ .ip = local.ip, .port = 8000 }, server, peer_mac, 0, 0x11111111);
    cap.drain(&c);
    // The SYN carries the data-offset-6 option area: kind 2, len 4, 1460.
    try t.expectEqual(@as(u8, 0x60), cap.bytes[12]);
    try t.expectEqualSlices(u8, &wire.mss_option, cap.bytes[20..24]);
    try c.close(7, h);

    _ = try init(&c);
    var frame = Frame.init(remote, 10, 0, wire.flag_syn, "");
    try frame.inject(&c, 0);
    cap.drain(&c);
    try t.expectEqual(@as(u8, wire.flag_syn | wire.flag_ack), cap.bytes[13]);
    try t.expectEqual(@as(u8, 0x60), cap.bytes[12]);
    try t.expectEqualSlices(u8, &wire.mss_option, cap.bytes[20..24]);
}

test "socket core: a peer SYN-ACK with options records the MSS and clamps the send" {
    var c: core.Core = .{};
    var cap: Capture = .{};
    const server: core.Endpoint = .{ .ip = .{ 10, 0, 0, 2 }, .port = 80 };
    const h = try c.open(7, .{ .ip = local.ip, .port = 8000 }, server, peer_mac, 0, 0x11111111);
    cap.drain(&c);
    // SYN-ACK with NOP NOP MSS 1200 + EOL padding — parsed, never dropped.
    var segment: [wire.segment_max]u8 = undefined;
    const slen = wire.build_segment_opts(&segment, server.ip, local.ip, server.port, 8000, 77, 0x11111112, wire.flag_syn | wire.flag_ack, &.{ 1, 1, 2, 4, 0x04, 0xb0, 0, 0 }, "");
    var frame: Frame = .{ .len = 0 };
    frame.len = wire.build_frame(&frame.bytes, &peer_mac, server.ip, guest_mac, local.ip, segment[0..slen]);
    try frame.inject(&c, 0);
    try t.expectEqual(core.State.established, c.children[0].?.state);
    try t.expectEqual(@as(u16, 1200), c.children[0].?.peer_mss);
    // The send path honors it — a payload_max write truncates to 1200.
    const body: [wire.payload_max]u8 = @splat('m');
    try t.expectEqual(@as(usize, 1200), try c.send(7, h, &body, 0));
}

test "socket core: malformed option lists drop the segment in their own counter" {
    var c: core.Core = .{};
    _ = try init(&c);
    var cap: Capture = .{};
    const h = try establish(&c, &cap, remote, 0);
    for ([_][]const u8{
        &.{ 2, 0, 0, 0 }, // a length byte of 0
        &.{ 30, 8, 0, 0 }, // a length that overruns the option area
        &.{ 2, 3, 1, 2 }, // an MSS kind with the wrong length
    }, 0..) |bad_opts, i| {
        var segment: [wire.segment_max]u8 = undefined;
        const slen = wire.build_segment_opts(&segment, remote.ip, local.ip, remote.port, local.port, 11, 101, wire.flag_ack, bad_opts, "x");
        var frame: Frame = .{ .len = 0 };
        frame.len = wire.build_frame(&frame.bytes, &peer_mac, remote.ip, guest_mac, local.ip, segment[0..slen]);
        try frame.inject(&c, 0);
        try t.expectEqual(@as(u64, i + 1), c.counters.dropped_options);
        try t.expectEqual(@as(u64, 0), c.counters.malformed);
        try t.expect(!(try c.ready(7, h)).read);
    }
}

test "socket core: the reassembly window holds out-of-order bytes and splices them contiguous" {
    var c: core.Core = .{};
    _ = try init(&c);
    var cap: Capture = .{};
    const h = try establish(&c, &cap, remote, 0);
    var buf: [16]u8 = undefined;
    // Two future segments arrive first — held, ACKed, never delivered.
    var frame = Frame.init(remote, 15, 101, wire.flag_ack, "EFGH");
    try frame.inject(&c, 0);
    frame = Frame.init(remote, 19, 101, wire.flag_ack, "IJ");
    try frame.inject(&c, 0);
    try t.expectEqual(@as(u64, 2), c.counters.ooo_held);
    try t.expectError(error.WouldBlock, c.read(7, h, &buf, 0));
    // The window field counts held bytes as occupied space.
    cap.drain(&c);
    try t.expectEqual(@as(u16, core.recv_window - 6), std.mem.readInt(u16, cap.bytes[14..16], .big));
    // The gap fills — the held bytes splice in wire order.
    frame = Frame.init(remote, 11, 101, wire.flag_ack, "ABCD");
    try frame.inject(&c, 0);
    try t.expectEqual(@as(usize, 10), try c.read(7, h, &buf, 0));
    try t.expectEqualStrings("ABCDEFGHIJ", buf[0..10]);
    // A byte-level overlapping retransmit is idempotent — the bitmap
    // never double-counts or double-delivers.
    frame = Frame.init(remote, 13, 101, wire.flag_ack, "CDEF");
    try frame.inject(&c, 0);
    try t.expectEqual(@as(u64, 1), c.counters.duplicates);
    try t.expectError(error.WouldBlock, c.read(7, h, &buf, 0));
}

test "socket core: the reassembly window is bounded — edge trims and beyond-window refusals" {
    var c: core.Core = .{};
    _ = try init(&c);
    var cap: Capture = .{};
    const h = try establish(&c, &cap, remote, 0);
    // The window only admits a segment that STARTS inside the free
    // space, so a full out-of-order fill lands far-to-near: eleven
    // contiguous segments down from the window's edge, then the tail —
    // 16383 held bytes at seqs 12..16395, one gap byte free.
    const body: [wire.payload_max]u8 = @splat('x');
    var frame: Frame = undefined;
    for (0..11) |k| {
        const start: u32 = @intCast(11 + core.recv_window - (k + 1) * wire.payload_max);
        frame = Frame.init(remote, start, 101, wire.flag_ack, &body);
        try frame.inject(&c, 0);
    }
    const tail: [core.recv_window - 1 - 11 * wire.payload_max]u8 = @splat('x');
    frame = Frame.init(remote, 12, 101, wire.flag_ack, &tail);
    try frame.inject(&c, 0);
    try t.expectEqual(@as(u64, 12), c.counters.ooo_held);
    try t.expectEqual(@as(u64, 0), c.counters.rx_full);
    cap.drain(&c);
    try t.expectEqual(@as(u16, 1), std.mem.readInt(u16, cap.bytes[14..16], .big));
    // A byte wholly past the edge is malformed, never held.
    frame = Frame.init(remote, 11 + core.recv_window, 101, wire.flag_ack, "y");
    try frame.inject(&c, 0);
    try t.expectEqual(@as(u64, 1), c.counters.malformed);
    // The gap segment lands in order: its one free byte is held, the
    // tail is trimmed at the edge — then the whole held window splices
    // into a 16 KiB contiguous prefix and the next byte is refused.
    const gap: [wire.payload_max]u8 = @splat('G');
    frame = Frame.init(remote, 11, 101, wire.flag_ack, &gap);
    try frame.inject(&c, 0);
    try t.expectEqual(@as(u64, 1), c.counters.rx_full); // the trimmed tail
    frame = Frame.init(remote, 11 + core.recv_window, 101, wire.flag_ack, "y");
    try frame.inject(&c, 0);
    try t.expectEqual(@as(u64, 2), c.counters.rx_full);
    var buf: [core.recv_window]u8 = undefined;
    try t.expectEqual(core.recv_window, try c.read(7, h, &buf, 0));
    try t.expectEqual(@as(u8, 'G'), buf[0]);
    try t.expectEqual(@as(u8, 'x'), buf[1]);
    try t.expectEqual(@as(u8, 'x'), buf[core.recv_window - 1]);
}

test "socket core: a FIN ahead of the stream applies only when contiguous" {
    var c: core.Core = .{};
    _ = try init(&c);
    var cap: Capture = .{};
    const h = try establish(&c, &cap, remote, 0);
    var frame = Frame.init(remote, 13, 101, wire.flag_ack | wire.flag_fin, "");
    try frame.inject(&c, 0);
    try t.expect(!c.children[0].?.peer_fin);
    frame = Frame.init(remote, 11, 101, wire.flag_ack, "ab");
    try frame.inject(&c, 0);
    try t.expect(c.children[0].?.peer_fin);
    try t.expectEqual(core.State.closing, c.children[0].?.state);
    var buf: [8]u8 = undefined;
    try t.expectEqual(@as(usize, 2), try c.read(7, h, &buf, 0));
    try t.expectEqualStrings("ab", buf[0..2]);
}

test "socket core: RTT samples feed the estimator; Karn's rule keeps retries out" {
    var c: core.Core = .{};
    _ = try init(&c);
    var cap: Capture = .{};
    // The handshake ACK 100 ms after the SYN-ACK: first sample r = 100ms
    // -> SRTT 100ms, RTTVAR 50ms, RTO = 300ms.
    var frame = Frame.init(remote, 10, 0, wire.flag_syn, "");
    try frame.inject(&c, 0);
    cap.drain(&c);
    frame = Frame.init(remote, 11, 101, wire.flag_ack, "");
    try frame.inject(&c, 100_000_000);
    const h = try c.accept(7, c.listener.?.handle);
    try t.expectEqual(@as(u64, 300_000_000), c.children[0].?.rto_ns_cur);
    try t.expect(c.children[0].?.rtt_valid);
    // A clean data sample updates the filters (alpha 1/8, beta 1/4):
    // r = 300ms -> rttvar = (3x50 + 200)/4 = 87.5ms; srtt = 125ms.
    _ = try c.send(7, h, "ping", 400_000_000);
    cap.drain(&c);
    frame = Frame.init(remote, 11, 105, wire.flag_ack, "");
    try frame.inject(&c, 700_000_000);
    try t.expectEqual(@as(u64, 125_000_000), c.children[0].?.srtt_ns);
    try t.expectEqual(@as(u64, 87_500_000), c.children[0].?.rttvar_ns);
    // Retransmission + ACK: Karn's rule — no sample, backoff persists.
    _ = try c.send(7, h, "pong", 700_000_000);
    cap.drain(&c);
    const rto = c.children[0].?.rto_ns_cur;
    try c.poll(700_000_000 + rto);
    cap.drain(&c);
    try t.expectEqual(@as(u64, 1), c.counters.retransmitted);
    frame = Frame.init(remote, 11, 109, wire.flag_ack, "");
    try frame.inject(&c, 1_300_000_000);
    try t.expectEqual(@as(u64, 125_000_000), c.children[0].?.srtt_ns); // unchanged
    try t.expectEqual(@min(core.rto_ceiling_ns, rto * 2), c.children[0].?.rto_ns_cur);
}

// --- M179d (#3156): the 16 KiB receive window from the static pool ---

test "socket core: the window's backing lives in the pool, priced outside the core bound" {
    try t.expectEqual(@as(usize, 16 * 1024), core.recv_window);
    try t.expect(@sizeOf(core.Core) + wire.frame_max <= core.core_limit);
    // A slot is the ring plus its per-byte validity map — no third
    // structure, and nothing this size inside `Core` itself.
    try t.expectEqual(@as(usize, 16 * 1024 + (16 * 1024 / 64) * 8), @sizeOf(core.RxSlot));
    try t.expect(@sizeOf(core.Connection) < @sizeOf(core.RxSlot));
}

test "socket core: in-order fill reaches 16 KiB; the window is the honest free space" {
    var c: core.Core = .{};
    _ = try init(&c);
    var cap: Capture = .{};
    const h = try establish(&c, &cap, remote, 0);
    // The fresh connection advertises the whole 16 KiB — ~eleven
    // payload_max segments in flight where the old bound allowed one.
    try t.expectEqual(@as(u16, core.recv_window), std.mem.readInt(u16, cap.bytes[14..16], .big));
    var body: [wire.payload_max]u8 = undefined;
    var seq: u32 = 11;
    for (0..11) |k| {
        @memset(&body, @intCast(k));
        const frame = Frame.init(remote, seq, 101, wire.flag_ack, &body);
        try frame.inject(&c, 0);
        seq += wire.payload_max;
    }
    const tail_len = core.recv_window - 11 * wire.payload_max;
    const tail: [tail_len]u8 = @splat(0x0b);
    const last = Frame.init(remote, seq, 101, wire.flag_ack, &tail);
    try last.inject(&c, 0);
    try t.expectEqual(core.recv_window, c.children[0].?.rx_len);
    cap.drain(&c);
    // Window exactly full: the ACK advertises zero and the next byte —
    // even in order — is refused, not silently misordered.
    try t.expectEqual(@as(u16, 0), std.mem.readInt(u16, cap.bytes[14..16], .big));
    const over = Frame.init(remote, seq + @as(u32, @intCast(tail_len)), 101, wire.flag_ack, "y");
    try over.inject(&c, 0);
    try t.expectEqual(@as(u64, 1), c.counters.rx_full);
    // The whole window reads back in order, each segment's fill intact.
    var buf: [core.recv_window]u8 = undefined;
    try t.expectEqual(core.recv_window, try c.read(7, h, &buf, 0));
    for (0..11) |k| {
        for (buf[k * wire.payload_max .. (k + 1) * wire.payload_max]) |b|
            try t.expectEqual(@as(u8, @intCast(k)), b);
    }
    for (buf[11 * wire.payload_max ..]) |b| try t.expectEqual(@as(u8, 0x0b), b);
    // Drained: the read-triggered window update re-advertises 16 KiB.
    cap.drain(&c);
    try t.expectEqual(@as(u16, core.recv_window), std.mem.readInt(u16, cap.bytes[14..16], .big));
}

test "socket core: pool slots are reclaimed on close and on reset" {
    var c: core.Core = .{};
    _ = try init(&c);
    var cap: Capture = .{};
    const h = try establish(&c, &cap, remote, 0);
    var buf: [8]u8 = undefined;
    // Charge slot 0's pool with held out-of-order bytes, then close.
    var frame = Frame.init(remote, 15, 101, wire.flag_ack, "EFGH");
    try frame.inject(&c, 0);
    try t.expectEqual(@as(u64, 1), c.counters.ooo_held);
    try c.close(7, h);
    // The next mint rebinds the same pool slot clean: a whole-window
    // advertisement, nothing readable, no stale held byte.
    const h2 = try establish(&c, &cap, remote, 0);
    try t.expectEqual(@as(u16, core.recv_window), std.mem.readInt(u16, cap.bytes[14..16], .big));
    try t.expectError(error.WouldBlock, c.read(7, h2, &buf, 0));
    // A mid-stream reset frees the same way — finish clears the map on
    // the spot, before close reclaims the table entry.
    frame = Frame.init(remote, 11, 101, wire.flag_ack, "data");
    try frame.inject(&c, 0);
    frame = Frame.init(remote, 15, 101, wire.flag_rst | wire.flag_ack, "");
    try frame.inject(&c, 0);
    try t.expectEqual(core.Outcome.reset, try c.status(7, h2));
    try t.expectEqual(@as(usize, 0), c.children[0].?.rx_len);
    try t.expectEqual(@as(u16, 0), c.children[0].?.ooo_bytes);
    try c.close(7, h2);
    const h3 = try establish(&c, &cap, remote, 0);
    try t.expectEqual(@as(u16, core.recv_window), std.mem.readInt(u16, cap.bytes[14..16], .big));
    try t.expectError(error.WouldBlock, c.read(7, h3, &buf, 0));
}

// --- M213b (#3877): the send window + the smallest honest cwnd ---

test "socket core: the send window pipelines segments and frees them by cumulative ack" {
    var c: core.Core = .{};
    _ = try init(&c);
    var cap: Capture = .{};
    const h = try establish(&c, &cap, remote, 0);
    // Raise the peer's advertised window past cwnd so the CONGESTION
    // bound — not the peer — is the limiter being measured.
    var frame = Frame.init(remote, 11, 101, wire.flag_ack, "");
    frame.window(64000);
    try frame.inject(&c, 0);
    // Three segments queue back-to-back and emit without an ack between
    // — the stop-and-wait law is gone inside the window.
    const body: [wire.payload_max]u8 = @splat('p');
    for (0..3) |_| try t.expectEqual(@as(usize, wire.payload_max), try c.send(7, h, &body, 0));
    try t.expectEqual(@as(u8, 3), c.children[0].?.tx_count);
    var seqs: [3]u32 = undefined;
    for (0..3) |i| {
        try t.expectEqual(core.Flush.sent, c.flush(&cap, Capture.transmit));
        seqs[i] = std.mem.readInt(u32, cap.bytes[4..8], .big);
    }
    try t.expectEqual(@as(u32, 101), seqs[0]);
    try t.expectEqual(@as(u32, 101 + wire.payload_max), seqs[1]);
    try t.expectEqual(@as(u32, 101 + 2 * wire.payload_max), seqs[2]);
    try t.expectEqual(core.Flush.empty, c.flush(&cap, Capture.transmit));
    // A cumulative ack covering the first two releases exactly them.
    frame = Frame.init(remote, 11, 101 + 2 * wire.payload_max, wire.flag_ack, "");
    frame.window(64000);
    try frame.inject(&c, 0);
    try t.expectEqual(@as(u8, 1), c.children[0].?.tx_count);
    try t.expectEqual(@as(u32, 101 + 2 * wire.payload_max), c.children[0].?.snd_una);
    // The ring fills its twelve slots and wraps onto the freed head —
    // then the segment bound itself refuses, honestly. (The SYN-ACK
    // held slot 0; the head sits one past the last queued index.)
    for (0..11) |_| _ = try c.send(7, h, &body, 0);
    try t.expectError(error.WouldBlock, c.send(7, h, &body, 0));
    try t.expectEqual(@as(u8, core.send_max_segs), c.children[0].?.tx_count);
    try t.expectEqual(@as(u8, 3), c.children[0].?.tx_head);
}

test "socket core: RTO halves cwnd and clean acks regrow it additively" {
    var c: core.Core = .{};
    _ = try init(&c);
    var cap: Capture = .{};
    const h = try establish(&c, &cap, remote, 0);
    const conn = &c.children[0].?;
    // The injected peer advertises 4096 < send_window: shrink cwnd into
    // the test's reach — loss halves it, clean acks regrow it.
    conn.cwnd = 2 * wire.payload_max;
    const body: [wire.payload_max]u8 = @splat('w');
    _ = try c.send(7, h, &body, 0);
    _ = try c.send(7, h, &body, 0);
    try t.expectError(error.WouldBlock, c.send(7, h, &body, 0)); // cwnd full
    cap.drain(&c);
    // Loss: the RTO marks the head due and halves the window — the
    // second segment stays out until room returns.
    const rto = conn.rto_ns_cur;
    try c.poll(rto);
    try t.expectEqual(@as(u32, wire.payload_max), conn.cwnd);
    try t.expect(conn.tpool.segs[conn.tx_head].due);
    cap.drain(&c);
    try t.expectEqual(@as(u64, 1), c.counters.retransmitted);
    // Recovery is additive per newly-acked byte, ~smss^2/cwnd each —
    // the ack of the retransmitted segment already regrows one segment
    // (the pipe demonstrably moved), the next clean ack adds a fraction.
    var frame = Frame.init(remote, 11, 101 + wire.payload_max, wire.flag_ack, "");
    try frame.inject(&c, rto + 1);
    try t.expectEqual(@as(u32, 2 * wire.payload_max), conn.cwnd);
    frame = Frame.init(remote, 11, 101 + 2 * wire.payload_max, wire.flag_ack, "");
    try frame.inject(&c, rto + 2);
    try t.expectEqual(@as(u8, 0), conn.tx_count);
    // 2920 + 1460*1460/2920 = 3650: additive, well under doubling.
    try t.expectEqual(@as(u32, 3650), conn.cwnd);
    // And never past the named bound.
    conn.cwnd = core.send_window;
    frame = Frame.init(remote, 11, 101 + 2 * wire.payload_max, wire.flag_ack, "x");
    try frame.inject(&c, rto + 2);
    try t.expectEqual(@as(u32, core.send_window), conn.cwnd);
}

test "socket core: shutdown FIN tails pending data; peer-FIN close-out queues behind the window" {
    var c: core.Core = .{};
    _ = try init(&c);
    var cap: Capture = .{};
    const h = try establish(&c, &cap, remote, 0);
    _ = try c.send(7, h, "tail", 0);
    // The old one-slot law WouldBlocked here; now the FIN takes a slot.
    try c.shutdown(7, h, 0);
    try t.expectEqual(@as(u8, 2), c.children[0].?.tx_count);
    try t.expect(c.children[0].?.fin_queued);
    try t.expectEqual(core.State.closing, c.children[0].?.state);
    cap.drain(&c);
    try t.expectEqual(@as(u8, wire.flag_fin | wire.flag_ack), cap.bytes[13]);
    // The peer's ack of everything plus its own FIN completes .eof.
    var frame = Frame.init(remote, 11, 101 + 5, wire.flag_ack | wire.flag_fin, "");
    try frame.inject(&c, 0);
    try t.expectEqual(core.Outcome.eof, try c.status(7, h));

    const h2 = try establish(&c, &cap, other, 0);
    _ = try c.send(7, h2, "hold", 0);
    // A peer FIN while our data is in flight: the close-out FIN tails
    // the queue immediately — no waiting for the drain first.
    frame = Frame.init(other, 11, 101, wire.flag_ack | wire.flag_fin, "");
    try frame.inject(&c, 0);
    try t.expect(c.children[1].?.fin_queued);
    try t.expectEqual(core.State.closing, c.children[1].?.state);
    try t.expectEqual(@as(u8, 2), c.children[1].?.tx_count);
    // Only the full cumulative ack finishes the dance — and the peer's
    // ack only counts once the queue actually reached the wire.
    cap.drain(&c);
    frame = Frame.init(other, 12, 101 + 5, wire.flag_ack, "");
    try frame.inject(&c, 0);
    try t.expectEqual(core.Outcome.eof, try c.status(7, h2));
}
