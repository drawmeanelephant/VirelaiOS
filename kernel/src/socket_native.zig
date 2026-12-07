//! B6 native service — now the ONE TCP socket table (M99f #2184, ADR 0007).
//! Up to four listeners (one per owner) and four connections in the bounded
//! core, plus one separately owned DNS transaction. The legacy slot 30–33/76
//! surface is a thin per-process view over this table (`legacy*` below); the
//! kernel-internal `tcp.zig` singleton stays for the monitor/front-end.
//! Handles are generation-tagged, process-owned, never file descriptors.
//! All operations probe; EL0 sleeps between probes. No scheduler entry here.
pub const core = @import("socket_core.zig");
const std = @import("std");
const timer = @import("timer.zig");
const builtin = @import("builtin");
const udp = @import("udp.zig");
const csprng = @import("csprng.zig");
const ipv6 = @import("ipv6.zig"); // M117c (#2475): the v6 TCP claim + legacyOpen6
const grant = @import("grant.zig"); // M117e (#2477): the net-scope check at the open ops
const process = @import("process.zig");
const audit_journal = @import("audit_journal.zig");
const audit_envelope = @import("audit_envelope.zig");
const klog = @import("klog.zig"); // M135c (#2765): the listen-saturated serial marker
pub var sockets: core.Core = .{};
/// M97e-F5 (#2104): the DNS transaction's client port is a FRESH
/// ephemeral draw per query (the IANA dynamic range 49152..65535) — a
/// fixed port let an off-path attacker spray replies at a known
/// destination; a per-transaction draw means a forged reply must guess
/// the port as well as the query id. `dns_port` is gone; `Dns.port`
/// carries the bound port.
pub const ephemeral_lo: u16 = 49152;
pub const ephemeral_span: u16 = 16384;
pub const dns_max = 64;
pub const Dns = struct {
    owner: u64,
    handle: core.Handle,
    server: [4]u8,
    id: u16,
    port: u16,
    deadline: u64,
    /// The outstanding query's question section (bytes 12.. of the
    /// encoded query) — the reply must echo it byte-exact (M97e-F5).
    question: [dns_max]u8 = undefined,
    question_len: usize = 0,
    reply: [dns_max]u8 = undefined,
    len: usize = 0,
    failed: bool = false,
    timed_out: bool = false,
};
pub var dns: ?Dns = null;
pub var test_now: u64 = 0;

pub fn now() u64 {
    if (builtin.is_test) return test_now;
    if (timer.freq == 0) return timer.ticks *| timer.period_ns;
    return @intCast(@min(std.math.maxInt(u64), @as(u128, timer.cntpct()) * timer.period_ns / timer.freq));
}
/// M99f (#2184): the RX claim `tcp.zig`'s `handle_rx` offers every TCP
/// frame to FIRST. True = the frame named a table-owned port and the
/// table consumed it (its own parse/counts — the singleton never sees it).
/// Registered the first time the table is polled; the kernel-internal
/// singleton is untouched until then.
/// M135c (#2765): one serial marker per saturating SYN — the counter
/// diff names the event, the port names the saturated listener, the
/// bound names itself. klog is a polled-uart write, safe inside the RX
/// drain's domain hold.
fn noteSaturated(lsat_before: u64, osat_before: u64, port: u16) void {
    var buf: [80]u8 = undefined;
    if (sockets.counters.listen_saturated != lsat_before) {
        const line = std.fmt.bufPrint(&buf, "net: listen-saturated port={d} bound={d}\n", .{ port, core.child_limit }) catch "net: listen-saturated\n";
        klog.line(line);
    }
    // The owner bound names itself the same way — a SYN refused because
    // the listener's owner was already at owner_limit, not because the
    // listener's own child bound tripped.
    if (sockets.counters.owner_saturated != osat_before) {
        const line = std.fmt.bufPrint(&buf, "net: owner-saturated port={d} bound={d}\n", .{ port, core.owner_limit }) catch "net: owner-saturated\n";
        klog.line(line);
    }
}
/// #2875: the ONE table receive — every inbound path that feeds
/// `sockets.receive` wraps it in the saturated diff so `net:
/// listen-saturated` prints wherever the saturating SYN lands: tcp.zig's
/// claim, ipv6's, and ipv4.zig's slot-0 fast path (which calls this
/// directly — a direct `sockets.receive` there silently counted the
/// refusal without the marker). Other traffic leaves the counter alone
/// and the note is a no-op.
pub fn receiveTcp(frame: []const u8, port: u16) void {
    const lsat = sockets.counters.listen_saturated;
    const osat = sockets.counters.owner_saturated;
    const wire_children = snapshotWireChildren();
    sockets.receive(frame, now(), @truncate(csprng.random_u64())) catch unreachable;
    noteWireChildDestruction(wire_children);
    noteSaturated(lsat, osat, port);
}
fn claimTcpFrame(frame: []const u8) bool {
    if (frame.len < core.wire.frame_min or frame[12] != 8 or frame[13] != 0 or
        frame[14] != 0x45 or frame[23] != core.wire.protocol_tcp) return false;
    const port = std.mem.readInt(u16, frame[36..38], .big);
    if (!sockets.tableOwns(port)) return false;
    receiveTcp(frame, port);
    return true;
}
/// M117c (#2475): the v6 half of `claimTcpFrame` — `ipv6.zig`'s terminal
/// dispatch hands VALIDATED v6/TCP frames (fixed header, next-header 6)
/// here; the claim gates on an owned dst address + a table-owned dst
/// port before the table's own parse sees it. Registered by
/// `registerTableRx` — the same delegate shape, on `ipv6.tcp6_rx`.
fn claimTcp6Frame(frame: []const u8) bool {
    if (frame.len < 14 + ipv6.ipv6_hdr_len + core.wire.tcp_hdr_len or
        frame[14] >> 4 != 6 or frame[20] != core.wire.protocol_tcp) return false;
    const dst = ipv6.dst_addr(frame);
    if (!ipv6.is_owned(&dst)) return false; // not ours — foreign, not a drop
    const port = std.mem.readInt(u16, frame[14 + ipv6.ipv6_hdr_len + 2 ..][0..2], .big);
    if (!sockets.tableOwns(port)) return false;
    receiveTcp(frame, port);
    return true;
}
pub fn registerTableRx() void {
    if (core.wire.table_rx == null) core.wire.table_rx = claimTcpFrame;
    if (ipv6.tcp6_rx == null) ipv6.tcp6_rx = claimTcp6Frame;
    if (ipv6.udp6_rx == null) ipv6.udp6_rx = udp.handle_rx6;
}
pub fn poll() void {
    registerTableRx();
    sockets.poll(now()) catch unreachable;
    if (dns) |*d| {
        if (d.len == 0 and !d.failed and now() >= d.deadline) d.timed_out = true;
    }
}
fn processToken(owner: u64) ?u64 {
    if (owner == unowned or owner >= process.max_processes) return null;
    const pid: usize = @intCast(owner);
    const pr = process.principal(pid) orelse return null;
    const inst = process.instance(pid) orelse 0;
    return if (inst != 0) audit_journal.processPrincipal(inst) else audit_journal.uidPrincipal(pr.uid);
}

fn netAuthority() u64 {
    return audit_journal.permissionWordAuthority(@intCast(@ctz(grant.word_net)));
}

/// Open-side authority is the `net` permission word only when the caller
/// actually holds it in its effective word mask. The dispatch seam's audit
/// posture receipts a missing-word call and lets it through, so a
/// successful transition by such a caller is legitimate because of
/// non-enforcement, not because of a word it never held. Enforce mode never
/// produces this record for a missing-word caller: the syscall refuses
/// before the transition happens, so the invariant cannot masquerade as an
/// enforce-mode grant.
fn openAuthority(owner: u64) u64 {
    if (owner != unowned and owner < process.max_processes) {
        const pid: usize = @intCast(owner);
        if ((process.word_mask(pid) & grant.word_net) != 0) return netAuthority();
    }
    return audit_journal.kernelInvariantAuthority(.audit_mode_nonenforcement);
}

fn socketAttribution(owner: u64, verb: audit_journal.SocketTransitionVerb) ?audit_journal.Attribution {
    const actor = processToken(owner) orelse return null;
    const authority = switch (verb) {
        .accept, .close => audit_journal.kernelInvariantAuthority(.object_ownership),
        else => openAuthority(owner),
    };
    return .{ .actor = actor, .owner = actor, .authority = authority };
}

fn writeSocket(attribution: audit_journal.Attribution, handle: core.Handle, verb: audit_journal.SocketTransitionVerb, result: audit_envelope.Result, charge: audit_journal.Charge) void {
    _ = audit_journal.writeSocketTransition(attribution, handle.value, verb, result, charge) catch 0;
}

fn auditSocket(owner: u64, handle: core.Handle, verb: audit_journal.SocketTransitionVerb, charge_delta: i64) void {
    const attribution = socketAttribution(owner, verb) orelse return;
    writeSocket(attribution, handle, verb, .allowed, .{ .kind = .objects, .delta = charge_delta });
}

/// Kernel-driven socket destruction: the dead process remains the object's
/// owner for charging, but the actor is the kernel and the authority is the
/// lifecycle/teardown invariant that actually caused the close.
fn auditKernelClose(owner: u64, handle: core.Handle, invariant: audit_journal.KernelInvariant) void {
    const object_owner = processToken(owner) orelse return;
    writeSocket(.{
        .actor = audit_journal.kernelPrincipal(),
        .owner = object_owner,
        .authority = audit_journal.kernelInvariantAuthority(invariant),
    }, handle, .close, .allowed, .{ .kind = .objects, .delta = -1 });
}

const close_audit_max = core.listener_limit + core.conn_limit;
const CloseAudit = struct {
    len: usize = 0,
    handles: [close_audit_max]core.Handle = undefined,
    owners: [close_audit_max]u64 = undefined,
};

fn appendCloseAudit(out: *CloseAudit, owner: u64, handle: core.Handle) void {
    if (out.len >= close_audit_max) return;
    out.handles[out.len] = handle;
    out.owners[out.len] = owner;
    out.len += 1;
}

fn snapshotSlotClose(slot: u64, exact_handle: ?u64) CloseAudit {
    var out: CloseAudit = .{};
    if (slot < core.listener_limit) {
        if (sockets.listenerAt(slot)) |listener| {
            if (exact_handle != null and listener.handle.value != exact_handle.?) return out;
            appendCloseAudit(&out, listener.owner, listener.handle);
            for (&sockets.children) |*entry| if (entry.*) |*child| {
                if (child.parent == slot) appendCloseAudit(&out, child.owner, child.handle);
            };
        }
        return out;
    }
    if (slot >= core.conn_slot_base and slot < core.conn_slot_base + core.conn_limit) {
        if (sockets.children[slot - core.conn_slot_base]) |*child| {
            if (exact_handle == null or child.handle.value == exact_handle.?) {
                appendCloseAudit(&out, child.owner, child.handle);
            }
        }
    }
    return out;
}

fn snapshotHandleClose(handle: core.Handle) CloseAudit {
    return snapshotSlotClose(handle.value & core.slot_mask, handle.value);
}

fn writeCloseAudit(snapshot: CloseAudit) void {
    for (snapshot.handles[0..snapshot.len], snapshot.owners[0..snapshot.len]) |handle, owner| {
        auditSocket(owner, handle, .close, -1);
    }
}

fn writeKernelCloseAudit(snapshot: CloseAudit, invariant: audit_journal.KernelInvariant) void {
    for (snapshot.handles[0..snapshot.len], snapshot.owners[0..snapshot.len]) |handle, owner| {
        auditKernelClose(owner, handle, invariant);
    }
}

/// The denied close that ADR 0062 names: the handle proved a live socket,
/// but the caller was not its owner. Actor and owner are therefore distinct;
/// authority is the kernel object-ownership invariant, not the already-held
/// net word, and the object charge is zero because nothing was destroyed.
fn writeDeniedClose(caller: u64, snapshot: CloseAudit) void {
    if (snapshot.len == 0) return;
    const actor = processToken(caller) orelse return;
    const object_owner = processToken(snapshot.owners[0]) orelse return;
    writeSocket(.{
        .actor = actor,
        .owner = object_owner,
        .authority = audit_journal.kernelInvariantAuthority(.object_ownership),
    }, snapshot.handles[0], .close, .denied, .{ .kind = .none, .delta = 0 });
}

/// Reclaim one table slot and write the close evidence for the object it
/// held. A listener slot's children are part of the same destruction:
/// the core reclaims them with the listener, so they are recorded too.
pub fn releaseSlot(slot: u64) void {
    const snapshot = snapshotSlotClose(slot, null);
    sockets.releaseAt(slot);
    writeCloseAudit(snapshot);
}

/// Passive open through the audited native seam. The atomic table operation
/// is both the address bind and the listen transition: bind carries the
/// object charge, listen records the zero-delta state transition that follows.
pub fn listen(owner: u64, local: core.Endpoint, now_ns: u64) core.Error!core.Handle {
    const handle = try sockets.listen(owner, local, now_ns);
    auditSocket(owner, handle, .bind, 1);
    auditSocket(owner, handle, .listen, 0);
    return handle;
}

/// A bypassed scope refusal is the connect-only second non-enforcement
/// layer bind/listen never have: the destination was outside the row's
/// scope, so the transition exists only because audit posture did not
/// enforce the refusal — the held `net` word never admitted THIS
/// destination. Enforce mode refuses before the mint, so reaching emission
/// with a bypassed verdict is proof of the audit posture.
fn auditConnect(owner: u64, handle: core.Handle, scope_bypassed: bool) void {
    const actor = processToken(owner) orelse return;
    const authority = if (scope_bypassed)
        audit_journal.kernelInvariantAuthority(.audit_mode_nonenforcement)
    else
        openAuthority(owner);
    writeSocket(.{ .actor = actor, .owner = actor, .authority = authority }, handle, .connect, .allowed, .{ .kind = .objects, .delta = 1 });
}

fn openConnection(owner: u64, local: core.Endpoint, remote: core.Endpoint, remote_mac: [6]u8, now_ns: u64, isn: u32, scope_bypassed: bool) core.Error!core.Handle {
    const handle = try sockets.open(owner, local, remote, remote_mac, now_ns, isn);
    auditConnect(owner, handle, scope_bypassed);
    return handle;
}

/// Explicit accept through the audited native seam. The accepted child is
/// the object keyed by the record, never the listener it came from.
pub fn accept(owner: u64, handle: core.Handle) core.Error!core.Handle {
    const child = try sockets.accept(owner, handle);
    auditSocket(owner, child, .accept, 1);
    return child;
}

pub fn closeOwner(owner: u64) void {
    var snapshot: CloseAudit = .{};
    for (0..core.listener_limit) |slot| if (sockets.listenerAt(slot)) |listener| {
        if (listener.owner == owner) appendCloseAudit(&snapshot, owner, listener.handle);
    };
    for (&sockets.children) |*entry| if (entry.*) |*child| {
        if (child.owner == owner) appendCloseAudit(&snapshot, owner, child.handle);
    };
    sockets.closeOwner(owner);
    writeKernelCloseAudit(snapshot, .process_lifecycle);
    if (dns) |d| if (d.owner == owner) {
        _ = udp.close_port(d.port);
        dns = null;
    };
}
pub fn close(owner: u64, handle: core.Handle) core.Error!void {
    if ((handle.value & core.slot_mask) != core.dns_slot) {
        const snapshot = snapshotHandleClose(handle);
        sockets.close(owner, handle) catch |err| {
            if (err == error.AccessDenied) writeDeniedClose(owner, snapshot);
            return err;
        };
        writeCloseAudit(snapshot);
        return;
    }
    const d = try dnsFor(owner, handle);
    _ = udp.close_port(d.port);
    dns = null;
}

/// Wire-visible never-accepted listener children. The core may destroy one
/// in-place on an in-sequence RST before a handle can escape; the native RX
/// funnel snapshots only these object identities around the core transition,
/// never packet payloads or byte flow.
const WireChild = struct {
    present: bool = false,
    owner: u64 = 0,
    handle: core.Handle = undefined,
};

fn snapshotWireChildren() [core.conn_limit]WireChild {
    var out: [core.conn_limit]WireChild = @splat(WireChild{});
    for (&sockets.children, 0..) |*entry, i| if (entry.*) |*child| {
        if (!child.accepted and child.parent != core.no_parent and child.state != .terminal) {
            out[i] = .{ .present = true, .owner = child.owner, .handle = child.handle };
        }
    };
    return out;
}

fn noteWireChildDestruction(before: [core.conn_limit]WireChild) void {
    for (before, 0..) |prior, i| {
        if (!prior.present) continue;
        const gone = if (sockets.children[i]) |*child|
            child.handle.value != prior.handle.value
        else
            true;
        if (gone) auditKernelClose(prior.owner, prior.handle, .socket_wire_teardown);
    }
}

/// M97e-F5 (#2104): draw a fresh ephemeral client port and bind it in
/// the bounded listen table. `null` after a bounded number of draws
/// (a table full of listeners, or a run of collisions) — an honest
/// Capacity, never a silent shared port.
fn ephemeralPort() ?u16 {
    var tries: usize = 0;
    while (tries < 8) : (tries += 1) {
        const port = ephemeral_lo + @as(u16, @truncate(csprng.random_u64())) % ephemeral_span;
        if (udp.listen_port(port)) return port;
    }
    return null;
}
pub fn beginDns(owner: u64, server: [4]u8, query: []const u8) core.Error!core.Handle {
    if (server[0] == 0 or server[0] == 127 or server[0] >= 224 or query.len < 17 or query.len > dns_max)
        return error.InvalidArgument;
    // M117e (#2477, ADR 0057 D12): the resolver's address is a
    // destination — the row's `if=` scope applies (a LAN resolver is a
    // `bridged` peer, the island's forwarder is `nat` fabric). M116d
    // (#2470): the `to=` tuple is (server, 53) — the resolver's only
    // destination port.
    if (grant.net_open(owner, .{ .v4 = server }, 53) != .allow and grant.enforceMode())
        return error.AccessDenied;
    if (dns != null or sockets.next_generation > std.math.maxInt(i64) >> core.slot_bits) return error.Capacity;
    // Pin one legacy listen-table seat so nobody can bind it concurrently.
    // A pre-existing bind is a capacity refusal, never silently intercepted.
    const port = ephemeralPort() orelse return error.Capacity;
    const handle: core.Handle = .{ .value = sockets.next_generation << core.slot_bits | core.dns_slot };
    sockets.next_generation += 1;
    var d = Dns{ .owner = owner, .handle = handle, .server = server, .id = std.mem.readInt(u16, query[0..2], .big), .port = port, .deadline = now() +| core.deadline_ns };
    @memcpy(d.question[0 .. query.len - 12], query[12..]); // the question echo the reply must carry
    d.question_len = query.len - 12;
    dns = d;
    return handle;
}
fn dnsFor(owner: u64, handle: core.Handle) core.Error!*Dns {
    const d = if (dns) |*d| d else return error.InvalidHandle;
    if (handle.value != d.handle.value) return error.InvalidHandle;
    if (owner != d.owner) return error.AccessDenied;
    return d;
}
pub fn readDns(owner: u64, handle: core.Handle, output: []u8) core.Error!usize {
    const d = try dnsFor(owner, handle);
    if (d.timed_out) return error.TimedOut;
    if (d.failed) return error.InvalidArgument;
    if (d.len == 0) return error.WouldBlock;
    if (output.len < d.len) return error.InvalidArgument;
    @memcpy(output[0..d.len], d.reply[0..d.len]);
    return d.len; // level-triggered until explicit close, never silently consumed
}
/// Called only after IPv4 checksum/destination/fragment validation.
pub fn receiveDns(frame: []const u8) bool {
    if (frame.len < 42 or frame[23] != 17) return false;
    // Sev-C (#3401): a resolver's reply is never broadcast-addressed —
    // refuse the claim so the udp layer counts its named drop instead
    // of the datagram landing in the transaction's reply buffer.
    if (std.mem.eql(u8, frame[30..34], &udp.bcast_addr)) return false;
    const d = if (dns) |*d| d else return false;
    if (std.mem.readInt(u16, frame[36..38], .big) != d.port) return false;
    if (d.timed_out or d.len != 0 or d.failed) return true;
    const total = std.mem.readInt(u16, frame[16..18], .big);
    const length = std.mem.readInt(u16, frame[38..40], .big);
    if (total < 28 or @as(usize, total) + 14 > frame.len or length < 20 or length != total - 20 or
        !std.mem.eql(u8, frame[26..30], &d.server) or std.mem.readInt(u16, frame[34..36], .big) != 53) return true;
    const segment = frame[34 .. 14 + @as(usize, total)];
    // M97e-F5 (#2104): a ZERO UDP checksum is refused — IPv4 tolerates
    // it, but a resolver must not accept an unchecksummed datagram (the
    // sum is the only integrity check on the wire shape). A nonzero
    // field must verify.
    if (std.mem.readInt(u16, segment[6..8], .big) == 0 or
        udp.checksum_udp(d.server, frame[30..34].*, segment) != 0) return true;
    const reply = segment[8..];
    if (std.mem.readInt(u16, reply[0..2], .big) != d.id or reply[2] & 0x80 == 0) return true;
    // M97e-F5: the question section must echo the outstanding query's
    // byte-exact — a forged answer carrying the right id but a
    // DIFFERENT name is refused (RFC 1035 servers echo the question
    // verbatim; a case-rewritten echo is the honest bound).
    if (reply.len < 12 + d.question_len or
        !std.mem.eql(u8, reply[12 .. 12 + d.question_len], d.question[0..d.question_len])) return true;
    if (reply.len > dns_max) {
        d.failed = true;
    } else {
        @memcpy(d.reply[0..reply.len], reply);
        d.len = reply.len;
    }
    return true;
}
pub fn ready(owner: u64, handle: core.Handle) core.Error!u64 {
    if ((handle.value & core.slot_mask) == core.dns_slot) {
        const d = try dnsFor(owner, handle);
        return if (d.len != 0 or d.failed or d.timed_out) 1 else 0;
    }
    const r = try sockets.ready(owner, handle);
    // A readiness probe is the owner's liveness touch: callers that wait by
    // polling ready must not hit the abandonment deadline while watching.
    if ((handle.value & core.slot_mask) >= core.conn_slot_base)
        sockets.children[(handle.value & core.slot_mask) - core.conn_slot_base].?.read_deadline = now() +| core.deadline_ns;
    return @as(u64, @intFromBool(r.read)) | (@as(u64, @intFromBool(r.write)) << 1) |
        (@as(u64, @intFromBool(r.accept)) << 2) | (@as(u64, @intFromBool(r.terminal)) << 3);
}
pub fn peer(owner: u64, handle: core.Handle) core.Error!u64 {
    _ = try sockets.status(owner, handle);
    const c = sockets.children[(handle.value & core.slot_mask) - core.conn_slot_base].?;
    // M117c: the word marshal is v4-shaped; a v6 peer's address does not
    // fit, so only its port is reported (a v6 conn's caller already knows
    // the literal it dialed).
    if (c.remote.family == .v6) return c.remote.port;
    return ipWord(c.remote.ip) << 16 | c.remote.port;
}
pub fn ownedCount(owner: u64) u64 {
    var n: u64 = sockets.ownedSockets(owner);
    if (dns) |d| if (d.owner == owner) {
        n += 1;
    };
    return n;
}
pub fn ipWord(ip: [4]u8) u64 {
    return @as(u64, ip[0]) << 24 | @as(u64, ip[1]) << 16 | @as(u64, ip[2]) << 8 | ip[3];
}
pub fn ipBytes(value: u64) [4]u8 {
    return .{ @truncate(value >> 24), @truncate(value >> 16), @truncate(value >> 8), @truncate(value) };
}

// ---------------------------------------------------------------------------
// M99f (#2184): the legacy slot 30–33/76 shim — a handle-less per-process
// view over the ONE table. The handle ABI (slot 80) is unchanged; the
// kernel-internal tcp.zig singleton still serves the monitor/front-end.
// ---------------------------------------------------------------------------

/// Owner key for a pid-less caller (kernel/test dispatch) — unreachable by
/// any real process, matching "nobody owns it" for legacy purposes.
pub const unowned: u64 = std.math.maxInt(u64);

/// Every TCP local port that is taken system-wide: the table's listeners
/// and connections plus the kernel-internal singleton's listen/client port.
pub fn tcpPortClaimed(port: u16) bool {
    if (sockets.portClaimed(port)) return true;
    const t = core.wire;
    if (t.state != .idle and t.state != .closed) {
        if (t.is_server) return t.listen_port == port;
        return port == t.default_src_port;
    }
    return false;
}

/// The caller's legacy listener slot, if it holds one.
pub fn legacyListenerSlot(owner: u64) ?u64 {
    for (0..core.listener_limit) |slot| if (sockets.listenerAt(slot)) |l| {
        if (l.owner == owner and l.legacy) return slot;
    };
    return null;
}

/// The handle-less "current connection" slots 31–33/76 operate on: the
/// caller's active-open socket wins; else its legacy listener's children —
/// the serving (already-claimed) child first, then a terminal child whose
/// verdict the transport still needs, and only then an unaccepted one.
/// Order matters now that multiplicity admits a second child: the session
/// being served keeps the shim (a later connection WAITS), and a terminal
/// child's .closed verdict outranks a queued accept so waitPeerGone still
/// exits on the mask it watched the singleton produce. Implicit accept
/// marks the child (a shim listener's handle never escapes the kernel, so
/// slot-80 accept cannot double-serve). Explicit close/release frees it.
pub fn legacyConn(owner: u64) ?*core.Connection {
    for (&sockets.children) |*entry| if (entry.*) |*c| {
        if (c.owner == owner and c.parent == core.no_parent) return c;
    };
    const slot = legacyListenerSlot(owner) orelse return null;
    var serving: ?*core.Connection = null;
    var draining: ?*core.Connection = null;
    var pending: ?*core.Connection = null;
    for (&sockets.children) |*entry| if (entry.*) |*c| {
        if (c.parent != slot or c.state == .half_open) continue;
        if (c.state == .terminal) {
            if (draining == null) draining = c;
        } else if (c.accepted) {
            if (serving == null) serving = c;
        } else if (pending == null) {
            pending = c;
        }
    };
    if (serving) |c| return c;
    if (draining) |c| return c;
    if (pending) |c| {
        c.accepted = true;
        auditSocket(owner, c.handle, .accept, 1);
        return c;
    }
    return null;
}

/// The connection's own table slot — callers pass the pointer `legacyConn`
/// returned, then close/release by handle-free slot id.
pub fn connSlot(c: *core.Connection) u64 {
    for (&sockets.children, 0..) |*entry, i| {
        if (entry.*) |*e| if (e == c) return core.conn_slot_base + i;
    }
    unreachable; // a live conn's slot always exists
}
/// Free a connection slot the shim owns (post-outcome or explicit close).
pub fn releaseConn(c: *core.Connection) void {
    releaseSlot(connSlot(c));
}

/// Passive open for legacy slot 30: re-bind replaces the caller's own
/// legacy listener (today's `tcp.listen` semantics); any other claim on
/// the port — a table listener/connection, another owner's legacy
/// listener, or the kernel-internal singleton — is ENOSPC.
pub fn legacyListen(owner: u64, local_ip: [4]u8, port: u16) core.Error!void {
    registerTableRx(); // an extra-slot listener's SYNs arrive before any poll
    if (legacyListenerSlot(owner)) |slot| releaseSlot(slot);
    if (tcpPortClaimed(port)) return error.Capacity;
    const handle = try listen(owner, core.ep4(local_ip, port), now());
    try sockets.markLegacy(owner, handle);
}

/// Active open for legacy slot 30: allocate the caller's outbound
/// connection with the SYN already queued in its bounded TX slot — the
/// same engine, deadline and RTO every child carries. Local port is the
/// deterministic 8000 when free, else an honest ephemeral draw that
/// skips every claimed TCP port.
pub fn legacyOpen(owner: u64, local_ip: [4]u8, remote_ip: [4]u8, remote_port: u16, remote_mac: [6]u8, isn: u32) core.Error!core.Handle {
    // M117e (#2477, ADR 0057 D12): the grant row's `net` scope — a
    // `bridged`-class destination (an L2-adjacent peer) outside the row's
    // `if=` set is refused by name; M116d (#2470) adds the `to=`
    // (literal, port) allowlist on the same check. `audit` receipts and
    // proceeds; `enforce` is an honest EACCES before any slot is spent.
    const scope_verdict = grant.net_open(owner, .{ .v4 = remote_ip }, remote_port);
    if (scope_verdict != .allow and grant.enforceMode()) {
        grant.write_connect_scope_denial(owner);
        return error.AccessDenied;
    }
    registerTableRx(); // the outbound conn's SYN-ACK can arrive before any poll
    const port = allocLocalPort() orelse return error.Capacity;
    return openConnection(owner, core.ep4(local_ip, port), core.ep4(remote_ip, remote_port), remote_mac, now(), isn, scope_verdict != .allow);
}

/// M117c (#2475, ADR 0057 D8/D10): the v6 half of `legacyOpen` — the
/// slot-80 op-10 marshal hands the caller's v6 literal (the pointer-
/// carried 16 bytes); `local6` is the kernel's select_src answer and
/// `remote_mac` the resolved NEXT HOP (the peer on-link, the router
/// off-link). One bounded connection slot and the same port claim as
/// v4 — the family's bounds are shared.
pub fn legacyOpen6(owner: u64, local6: ipv6.Addr, remote6: ipv6.Addr, remote_port: u16, remote_mac: [6]u8, isn: u32) core.Error!core.Handle {
    // M117e (#2477, ADR 0057 D12): the v6 half of the scope check — the
    // literal is matched against the row's `v6=` prefixes AND its path
    // class against `if=`; M116d (#2470) adds the `to=` (literal, port)
    // allowlist — `to=[v6]:port` entries gate v6 connects the same way.
    // Off-policy refuses by name (enforce) or receipts it (audit).
    const scope_verdict = grant.net_open(owner, .{ .v6 = remote6 }, remote_port);
    if (scope_verdict != .allow and grant.enforceMode()) {
        grant.write_connect_scope_denial(owner);
        return error.AccessDenied;
    }
    registerTableRx(); // the outbound conn's SYN-ACK can arrive before any poll
    const port = allocLocalPort() orelse return error.Capacity;
    return openConnection(owner, core.ep6(local6, port), core.ep6(remote6, remote_port), remote_mac, now(), isn, scope_verdict != .allow);
}
fn allocLocalPort() ?u16 {
    if (!tcpPortClaimed(core.wire.default_src_port)) return core.wire.default_src_port;
    var tries: usize = 0;
    while (tries < 8) : (tries += 1) {
        const port = ephemeral_lo + @as(u16, @truncate(csprng.random_u64())) % ephemeral_span;
        if (!tcpPortClaimed(port)) return port;
    }
    return null;
}

/// slot 76's readiness over the shim view — the singleton's ready_mask
/// shape: bit0 = a read outcome is pending (queued bytes, EOF, close, a
/// peer FIN/RST), bit1 = established with nothing unacked in flight.
/// WouldBlock when the caller holds no socket (the handler maps EAGAIN).
/// #2436 diagnostics: the last bit-0 probe's full shape — whether the
/// caller's "readable-but-empty = peer gone" verdict fired on queued
/// RX data (a race between the 0-recv and the probe) or an honest
/// FIN/terminal/closing. Bounded: one record + a count.
pub const ReadyProbe = struct {
    rx_len: usize,
    peer_fin: bool,
    state: core.State,
    outcome: core.Outcome,
    lport: u16,
    rport: u16,
    in_flight: u32,
};
pub var ready_mask1_count: u64 = 0;
pub var ready_mask1_probe: ReadyProbe = .{
    .rx_len = 0,
    .peer_fin = false,
    .state = .terminal,
    .outcome = .none,
    .lport = 0,
    .rport = 0,
    .in_flight = 0,
};

pub fn legacyReady(owner: u64) core.Error!u64 {
    const c = legacyConn(owner) orelse {
        if (legacyListenerSlot(owner) != null) return 0;
        return error.WouldBlock;
    };
    // The probe is a read-only query on the wire, but it is still the
    // owner's liveness touch — the drain-driven transport and vi.Conn.Recv
    // both keep a conn alive by polling ready alone. Without this slide a
    // silently-waited conn would hit the 30 s abandonment deadline while
    // its owner watches it (the singleton had no such deadline).
    c.read_deadline = now() +| core.deadline_ns;
    var mask: u64 = 0;
    if (c.rx_len != 0 or c.peer_fin or c.state == .terminal or c.state == .closing) mask |= 1;
    if (core.txWritable(c)) mask |= 2;
    if (mask & 1 != 0) {
        ready_mask1_count +%= 1;
        ready_mask1_probe = .{
            .rx_len = c.rx_len,
            .peer_fin = c.peer_fin,
            .state = c.state,
            .outcome = c.outcome,
            .lport = c.local.port,
            .rport = c.remote.port,
            .in_flight = c.snd_nxt -% c.snd_una,
        };
    }
    return mask;
}

const TestTcpFrame = struct { bytes: [core.wire.frame_max]u8, len: usize };

fn testTcpFrame(src_ip: [4]u8, dst_ip: [4]u8, src_port: u16, dst_port: u16, seq: u32, ack: u32, flags: u8) TestTcpFrame {
    var out: TestTcpFrame = undefined;
    var seg: [core.wire.segment_max]u8 = undefined;
    const seg_len = core.wire.build_segment(&seg, src_ip, dst_ip, src_port, dst_port, seq, ack, flags, &.{});
    const src_mac = [6]u8{ 0x02, 0, 0, 0, 0, 2 };
    const dst_mac = [6]u8{ 0x02, 0, 0, 0, 0, 1 };
    out.len = core.wire.build_frame(&out.bytes, &src_mac, src_ip, dst_mac, dst_ip, seg[0..seg_len]);
    return out;
}

fn testProcess(name: []const u8) usize {
    return process.create(name, .{}, .{}, .{}) orelse unreachable;
}

fn resetSocketAuditFixture() void {
    audit_journal.init();
    process.init();
    sockets = .{};
}

fn socketRecord(entries: []const audit_journal.Entry, handle: core.Handle, verb: audit_envelope.Verb, result: audit_envelope.Result) ?audit_envelope.Record {
    for (entries) |*entry| {
        const record = audit_envelope.decode(&entry.payload) catch continue;
        if (record.object_kind == .socket and record.object_key.len == 8 and
            std.mem.readInt(u64, record.object_key.bytes[0..8], .little) == handle.value and record.verb == verb and record.result == result)
        {
            return record;
        }
    }
    return null;
}

test "M222c (#4095): wire RST destruction is observed at the native RX boundary" {
    resetSocketAuditFixture();
    defer resetSocketAuditFixture();
    const pid = testProcess("WIRET.ELF");
    const instance = process.instance(pid).?;
    const guest = [4]u8{ 10, 0, 0, 1 };
    const host = [4]u8{ 10, 0, 0, 2 };
    const listener = try listen(pid, core.ep4(guest, 18090), now());
    _ = listener;

    const syn = testTcpFrame(host, guest, 40_000, 18_090, 100, 0, core.wire.flag_syn);
    receiveTcp(syn.bytes[0..syn.len], 18_090);
    var child_handle: ?core.Handle = null;
    var rcv_nxt: u32 = 0;
    for (&sockets.children) |*entry| if (entry.*) |*child| {
        if (!child.accepted and child.parent != core.no_parent) {
            child_handle = child.handle;
            rcv_nxt = child.rcv_nxt;
        }
    };
    const handle = child_handle orelse return error.MissingChild;
    try std.testing.expectEqual(@as(u32, 101), rcv_nxt);

    const rst = testTcpFrame(host, guest, 40_000, 18_090, rcv_nxt, 0, core.wire.flag_rst);
    receiveTcp(rst.bytes[0..rst.len], 18_090);
    for (&sockets.children) |*entry| if (entry.*) |*child| {
        if (child.handle.value == handle.value) return error.ChildSurvived;
    };

    var entries: [8]audit_journal.Entry = undefined;
    const batch = audit_journal.readPlaneSince(.lifecycle, 0, &entries);
    try std.testing.expect(batch.complete);
    const record = socketRecord(entries[0..batch.count], handle, .close, .allowed) orelse return error.MissingCloseRecord;
    try std.testing.expectEqual(audit_envelope.Verb.close, record.verb);
    try std.testing.expectEqual(audit_journal.kernelPrincipal(), record.actor);
    try std.testing.expectEqual(audit_journal.processPrincipal(instance), record.owner);
    try std.testing.expectEqual(audit_envelope.AuthorityKind.kernel_invariant, audit_envelope.authorityKind(record.authority).?);
    try std.testing.expectEqual(@as(u56, @backingInt(audit_journal.KernelInvariant.socket_wire_teardown)), audit_envelope.authorityId(record.authority));
    try std.testing.expectEqual(handle.value >> core.slot_bits, record.object_generation);
    try std.testing.expectEqual(audit_envelope.ChargeKind.objects, record.charge_kind);
    try std.testing.expectEqual(@as(i64, -1), record.charge_delta);
}

test "M222c (#4095): open-side authority is net only when held, else audit-mode nonenforcement" {
    resetSocketAuditFixture();
    defer resetSocketAuditFixture();
    const unprivileged = testProcess("NONETW.ELF");
    const unpriv_handle = try listen(unprivileged, core.ep4(.{ 10, 0, 0, 1 }, 18_092), 1_000);
    var entries: [8]audit_journal.Entry = undefined;
    const batch = audit_journal.readPlaneSince(.lifecycle, 0, &entries);
    try std.testing.expect(batch.complete);
    for (&[_]audit_envelope.Verb{ .bind, .listen }) |verb| {
        const record = socketRecord(entries[0..batch.count], unpriv_handle, verb, .allowed) orelse return error.MissingOpenRecord;
        try std.testing.expectEqual(audit_envelope.AuthorityKind.kernel_invariant, audit_envelope.authorityKind(record.authority).?);
        try std.testing.expectEqual(@as(u56, @backingInt(audit_journal.KernelInvariant.audit_mode_nonenforcement)), audit_envelope.authorityId(record.authority));
    }

    resetSocketAuditFixture();
    const privileged = testProcess("HASNET.ELF");
    process.set_grant(privileged, grant.word_net, grant.word_net, @as([32]u8, @splat(@as(u8, 0))), false);
    const priv_handle = try listen(privileged, core.ep4(.{ 10, 0, 0, 1 }, 18_093), 1_000);
    var entries2: [8]audit_journal.Entry = undefined;
    const batch2 = audit_journal.readPlaneSince(.lifecycle, 0, &entries2);
    try std.testing.expect(batch2.complete);
    for (&[_]audit_envelope.Verb{ .bind, .listen }) |verb| {
        const record = socketRecord(entries2[0..batch2.count], priv_handle, verb, .allowed) orelse return error.MissingOpenRecord;
        try std.testing.expectEqual(audit_envelope.AuthorityKind.permission_word, audit_envelope.authorityKind(record.authority).?);
        try std.testing.expectEqual(@as(u56, 7), audit_envelope.authorityId(record.authority));
    }
}

test "M222c (#4095): audit-mode scope-bypassed connect names nonenforcement, in-scope names net" {
    resetSocketAuditFixture();
    defer resetSocketAuditFixture();
    grant.init();
    defer grant.init();
    _ = grant.load("#v1\nSCOPEP.ELF\t*\tnet\tto=10.0.0.2:8080\n");
    const pid = testProcess("SCOPEP.ELF");
    process.set_grant(pid, grant.word_net, grant.word_net, @as([32]u8, @splat(@as(u8, 0))), false);
    const zero_mac = [6]u8{ 0, 0, 0, 0, 0, 0 };

    const bypassed = try legacyOpen(pid, .{ 10, 0, 0, 1 }, .{ 10, 0, 0, 2 }, 8081, zero_mac, 1000);
    const admitted = try legacyOpen(pid, .{ 10, 0, 0, 1 }, .{ 10, 0, 0, 2 }, 8080, zero_mac, 2000);

    var entries: [8]audit_journal.Entry = undefined;
    const batch = audit_journal.readPlaneSince(.lifecycle, 0, &entries);
    try std.testing.expect(batch.complete);
    const bypassed_record = socketRecord(entries[0..batch.count], bypassed, .connect, .allowed) orelse return error.MissingConnectRecord;
    try std.testing.expectEqual(audit_envelope.AuthorityKind.kernel_invariant, audit_envelope.authorityKind(bypassed_record.authority).?);
    try std.testing.expectEqual(@as(u56, @backingInt(audit_journal.KernelInvariant.audit_mode_nonenforcement)), audit_envelope.authorityId(bypassed_record.authority));
    const admitted_record = socketRecord(entries[0..batch.count], admitted, .connect, .allowed) orelse return error.MissingConnectRecord;
    try std.testing.expectEqual(audit_envelope.AuthorityKind.permission_word, audit_envelope.authorityKind(admitted_record.authority).?);
    try std.testing.expectEqual(@as(u56, 7), audit_envelope.authorityId(admitted_record.authority));
}

test "M222c (#4095): denied close names object ownership and owner-death close names kernel teardown" {
    resetSocketAuditFixture();
    defer resetSocketAuditFixture();
    const victim = testProcess("VICTIM.ELF");
    const attacker = testProcess("ATTACK.ELF");
    const victim_instance = process.instance(victim).?;
    const attacker_instance = process.instance(attacker).?;
    const handle = try listen(victim, core.ep4(.{ 10, 0, 0, 1 }, 18_091), 1_000);

    try std.testing.expectError(error.AccessDenied, close(attacker, handle));
    var denials: [4]audit_journal.Entry = undefined;
    const denial_batch = audit_journal.readPlaneSince(.denial, 0, &denials);
    try std.testing.expect(denial_batch.complete);
    const denied = socketRecord(denials[0..denial_batch.count], handle, .close, .denied) orelse return error.MissingDeniedClose;
    try std.testing.expectEqual(audit_envelope.Verb.close, denied.verb);
    try std.testing.expectEqual(audit_journal.processPrincipal(attacker_instance), denied.actor);
    try std.testing.expectEqual(audit_journal.processPrincipal(victim_instance), denied.owner);
    try std.testing.expectEqual(@as(u56, @backingInt(audit_journal.KernelInvariant.object_ownership)), audit_envelope.authorityId(denied.authority));
    try std.testing.expectEqual(audit_envelope.ChargeKind.none, denied.charge_kind);
    try std.testing.expectEqual(@as(i64, 0), denied.charge_delta);
    try std.testing.expectEqual(handle.value >> core.slot_bits, denied.object_generation);

    closeOwner(victim);
    var life: [8]audit_journal.Entry = undefined;
    const life_batch = audit_journal.readPlaneSince(.lifecycle, 0, &life);
    try std.testing.expect(life_batch.complete);
    const closed = socketRecord(life[0..life_batch.count], handle, .close, .allowed) orelse return error.MissingOwnerDeathClose;
    try std.testing.expectEqual(audit_envelope.Verb.close, closed.verb);
    try std.testing.expectEqual(audit_journal.kernelPrincipal(), closed.actor);
    try std.testing.expectEqual(audit_journal.processPrincipal(victim_instance), closed.owner);
    try std.testing.expectEqual(@as(u56, 1), audit_envelope.authorityId(closed.authority));
    try std.testing.expectEqual(@as(i64, -1), closed.charge_delta);
}
