//! Canonical fixed-size audit event envelope for ADR 0062.
//!
//! The journal record is a 104-byte packed byte encoding, never the native
//! layout of `Record`. Every integer is little-endian; the charge delta is
//! signed two's complement. The canonical object
//! key is always stored in a 32-byte zero-padded slot; its length travels in
//! the packed taxonomy word, so keys that share a byte prefix do not alias.
//!
//! This module is an encoding and taxonomy boundary only. It has no live
//! writer, no retention/coalescing policy, no reader syscall, no formatting,
//! no allocation, no libc, and no POSIX.

const std = @import("std");

pub const record_bytes: usize = 104;
pub const key_bytes: usize = 32;

pub const sequence_offset: usize = 0;
pub const timestamp_offset: usize = 8;
pub const actor_offset: usize = 16;
pub const owner_offset: usize = 24;
pub const authority_offset: usize = 32;
pub const object_generation_offset: usize = 40;
pub const charge_delta_offset: usize = 48;
pub const coalesce_count_offset: usize = 56;
pub const taxonomy_offset: usize = 64;
pub const object_key_offset: usize = 72;

pub const plane_count: usize = 5;
pub const default_records_per_plane: usize = 192;
pub const default_ring_payload_bytes: usize = plane_count * default_records_per_plane * record_bytes;
pub const max_resident_audit_bytes: usize = 128 * 1024;

comptime {
    if (object_key_offset + key_bytes != record_bytes) @compileError("audit envelope layout must be exactly 104 bytes");
    if (default_ring_payload_bytes != 99_840) @compileError("ADR 0062 ring payload budget changed");
    if (@backingInt(Plane.input_window) > 0x7) @compileError("plane taxonomy exceeds its packed field");
    if (@backingInt(ObjectKind.service) > 0x3f) @compileError("object taxonomy exceeds its packed field");
    if (@backingInt(Verb.@"suspend") > 0x3f) @compileError("verb taxonomy exceeds its packed field");
    if (@backingInt(Result.failed) > 0x3) @compileError("result taxonomy exceeds its packed field");
    if (@backingInt(ChargeKind.events) > 0xf) @compileError("charge taxonomy exceeds its packed field");
}

/// The first plane split required by ADR 0062 D4. Numeric values are the
/// frozen wire taxonomy; they are not a native enum-layout accident.
pub const Plane = enum(u8) {
    authority = 0,
    denial = 1,
    lifecycle = 2,
    durable = 3,
    input_window = 4,
};

/// Object identity classes named by ADR 0062 D3. Zero is deliberately not a
/// valid object kind. Values 14–63 are reserved and are rejected, not
/// tolerated as unknown future kinds.
pub const ObjectKind = enum(u8) {
    process = 1,
    window = 2,
    surface = 3,
    session = 4,
    snapshot = 5,
    file = 6,
    socket = 7,
    network_namespace = 8,
    settings_key = 9,
    content = 10,
    machine = 11,
    seat = 12,
    service = 13,
};

/// Action verbs named by ADR 0062 D2. Zero is deliberately invalid; values
/// 29–63 are reserved and rejected.
pub const Verb = enum(u8) {
    create = 1,
    destroy = 2,
    transfer = 3,
    authorize = 4,
    bind = 5,
    listen = 6,
    connect = 7,
    accept = 8,
    close = 9,
    rename = 10,
    commit = 11,
    publish = 12,
    capture = 13,
    route = 14,
    snapshot = 15,
    restore = 16,
    @"resume" = 17,
    execute = 18,
    exit = 19,
    request = 20,
    grant = 21,
    revoke = 22,
    measure = 23,
    authenticate = 24,
    open = 25,
    start = 26,
    stop = 27,
    @"suspend" = 28,
};

pub const Result = enum(u8) {
    allowed = 0,
    denied = 1,
    failed = 2,
};

/// The unit represented by `charge_delta`. `none` requires a zero delta;
/// the other units may legitimately measure a zero-cost instance.
pub const ChargeKind = enum(u8) {
    none = 0,
    bytes = 1,
    cpu_nanoseconds = 2,
    objects = 3,
    events = 4,
};

/// Principal token kind, occupying token bits 63–56. The low 56 bits are the
/// kind-specific id or reuse-resistant instance bits.
pub const PrincipalKind = enum(u8) {
    kernel = 1,
    boot_system = 2,
    process = 3,
    uid = 4,
    seat = 5,
    service = 6,
};

/// Authority token kind, occupying token bits 63–56. The low 56 bits are the
/// kind-specific compact decision id: permission-word index, capability-bit
/// index, seat-role number, or kernel-invariant id.
pub const AuthorityKind = enum(u8) {
    kernel_invariant = 1,
    permission_word = 2,
    capability_bit = 3,
    seat_role = 4,
};

pub const principal_kind_shift: u6 = 56;
pub const principal_id_mask: u64 = (@as(u64, 1) << principal_kind_shift) - 1;
pub const authority_kind_shift: u6 = 56;
pub const authority_id_mask: u64 = (@as(u64, 1) << authority_kind_shift) - 1;

pub fn principalToken(kind: PrincipalKind, id: u56) u64 {
    return (@as(u64, @backingInt(kind)) << principal_kind_shift) | @as(u64, id);
}

pub fn principalKind(token: u64) ?PrincipalKind {
    return switch (token >> principal_kind_shift) {
        1 => .kernel,
        2 => .boot_system,
        3 => .process,
        4 => .uid,
        5 => .seat,
        6 => .service,
        else => null,
    };
}

pub fn principalId(token: u64) u56 {
    return @intCast(token & principal_id_mask);
}

pub fn authorityToken(kind: AuthorityKind, id: u56) u64 {
    return (@as(u64, @backingInt(kind)) << authority_kind_shift) | @as(u64, id);
}

pub fn authorityKind(token: u64) ?AuthorityKind {
    return switch (token >> authority_kind_shift) {
        1 => .kernel_invariant,
        2 => .permission_word,
        3 => .capability_bit,
        4 => .seat_role,
        else => null,
    };
}

pub fn authorityId(token: u64) u56 {
    return @intCast(token & authority_id_mask);
}

/// Canonical object-key bytes. `len` is the significant prefix length; every
/// byte after it must be zero in a canonical record. The array is a value, so
/// constructing or encoding a record never retains a pointer to caller storage.
pub const ObjectKey = struct {
    bytes: [key_bytes]u8,
    len: u8,

    pub fn empty() ObjectKey {
        return .{ .bytes = @as([key_bytes]u8, @splat(@as(u8, 0))), .len = 0 };
    }

    /// Copy bounded canonical identity bytes into zero-padded fixed storage.
    pub fn fromBytes(bytes: []const u8) error{InvalidKey}!ObjectKey {
        if (bytes.len > key_bytes) return error.InvalidKey;
        var out = ObjectKey.empty();
        for (bytes, 0..) |b, i| out.bytes[i] = b;
        out.len = @intCast(bytes.len);
        return out;
    }

    /// Canonical 8-byte namespace-local id key: one little-endian u64.
    pub fn fromU64(id: u64) ObjectKey {
        var out = ObjectKey.empty();
        std.mem.writeInt(u64, out.bytes[0..8], id, .little);
        out.len = 8;
        return out;
    }

    /// Canonical socket key: the full little-endian generation-tagged handle.
    /// The handle's generation bits also travel in the record's generation
    /// field; this key is the handle value exactly as minted.
    pub fn socket(handle: u64) ObjectKey {
        return fromU64(handle);
    }

    /// Canonical file key: filesystem id u64 LE followed by inode u64 LE.
    pub fn file(filesystem: u64, inode: u64) ObjectKey {
        var out = ObjectKey.empty();
        std.mem.writeInt(u64, out.bytes[0..8], filesystem, .little);
        std.mem.writeInt(u64, out.bytes[8..16], inode, .little);
        out.len = 16;
        return out;
    }

    /// Canonical content-addressed key: exactly the 32 digest bytes.
    pub fn digest(bytes: *const [key_bytes]u8) ObjectKey {
        var out = ObjectKey.empty();
        out.bytes = bytes.*;
        out.len = key_bytes;
        return out;
    }

    pub fn slice(self: *const ObjectKey) []const u8 {
        return self.bytes[0..self.len];
    }
};

/// Logical decoded record. This struct is not the wire representation; use
/// `encode` and `decode` for the packed canonical bytes.
pub const Record = struct {
    sequence: u64,
    timestamp_ns: u64,
    actor: u64,
    owner: u64,
    authority: u64,
    object_generation: u64,
    charge_delta: i64,
    coalesce_count: u64,
    plane: Plane,
    object_kind: ObjectKind,
    verb: Verb,
    result: Result,
    charge_kind: ChargeKind,
    flags: u8,
    object_key: ObjectKey,
};

pub const EnvelopeError = error{InvalidEnvelope};

fn validKeyLength(kind: ObjectKind, len: usize) bool {
    return switch (kind) {
        .process, .window, .surface, .session, .snapshot, .socket, .seat, .service => len == 8,
        .file => len == 16,
        .settings_key => len >= 1 and len <= key_bytes,
        .content => len == key_bytes,
        .network_namespace, .machine => len == 0,
    };
}

fn validateRecord(record: *const Record) EnvelopeError!void {
    if (record.sequence == 0) return error.InvalidEnvelope;
    if (record.coalesce_count == 0) return error.InvalidEnvelope;
    if (principalKind(record.actor) == null) return error.InvalidEnvelope;
    if (principalKind(record.owner) == null) return error.InvalidEnvelope;
    if (authorityKind(record.authority) == null) return error.InvalidEnvelope;
    if (record.flags != 0) return error.InvalidEnvelope;
    if (record.charge_kind == .none and record.charge_delta != 0) return error.InvalidEnvelope;

    const len: usize = record.object_key.len;
    if (len > key_bytes) return error.InvalidEnvelope;
    if (!validKeyLength(record.object_kind, len)) return error.InvalidEnvelope;
    for (record.object_key.bytes[len..]) |b| {
        if (b != 0) return error.InvalidEnvelope;
    }

    switch (record.object_kind) {
        .network_namespace, .machine, .content => {
            if (record.object_generation != 0) return error.InvalidEnvelope;
        },
        else => {},
    }
}

fn put64(out: *[record_bytes]u8, offset: usize, value: u64) void {
    std.mem.writeInt(u64, out[offset..][0..8], value, .little);
}

fn get64(bytes: []const u8, offset: usize) u64 {
    return std.mem.readInt(u64, bytes[offset..][0..8], .little);
}

fn packTaxonomy(record: *const Record) u64 {
    return @as(u64, @backingInt(record.plane)) |
        (@as(u64, @backingInt(record.object_kind)) << 3) |
        (@as(u64, @backingInt(record.verb)) << 9) |
        (@as(u64, @backingInt(record.result)) << 15) |
        (@as(u64, @backingInt(record.charge_kind)) << 17) |
        (@as(u64, record.object_key.len) << 21) |
        (@as(u64, record.flags) << 27);
}

fn planeFromBits(bits: u64) ?Plane {
    return switch (bits) {
        0 => .authority,
        1 => .denial,
        2 => .lifecycle,
        3 => .durable,
        4 => .input_window,
        else => null,
    };
}

fn objectKindFromBits(bits: u64) ?ObjectKind {
    return switch (bits) {
        1 => .process,
        2 => .window,
        3 => .surface,
        4 => .session,
        5 => .snapshot,
        6 => .file,
        7 => .socket,
        8 => .network_namespace,
        9 => .settings_key,
        10 => .content,
        11 => .machine,
        12 => .seat,
        13 => .service,
        else => null,
    };
}

fn verbFromBits(bits: u64) ?Verb {
    return switch (bits) {
        1 => .create,
        2 => .destroy,
        3 => .transfer,
        4 => .authorize,
        5 => .bind,
        6 => .listen,
        7 => .connect,
        8 => .accept,
        9 => .close,
        10 => .rename,
        11 => .commit,
        12 => .publish,
        13 => .capture,
        14 => .route,
        15 => .snapshot,
        16 => .restore,
        17 => .@"resume",
        18 => .execute,
        19 => .exit,
        20 => .request,
        21 => .grant,
        22 => .revoke,
        23 => .measure,
        24 => .authenticate,
        25 => .open,
        26 => .start,
        27 => .stop,
        28 => .@"suspend",
        else => null,
    };
}

fn resultFromBits(bits: u64) ?Result {
    return switch (bits) {
        0 => .allowed,
        1 => .denied,
        2 => .failed,
        else => null,
    };
}

fn chargeKindFromBits(bits: u64) ?ChargeKind {
    return switch (bits) {
        0 => .none,
        1 => .bytes,
        2 => .cpu_nanoseconds,
        3 => .objects,
        4 => .events,
        else => null,
    };
}

/// Encode one validated canonical record. `record` is deliberately taken by
/// value: the fixed input is copied before the output is written, so the wire
/// encoding cannot observe or retain aliased caller storage.
pub fn encode(record: Record, out: *[record_bytes]u8) EnvelopeError!void {
    try validateRecord(&record);
    put64(out, sequence_offset, record.sequence);
    put64(out, timestamp_offset, record.timestamp_ns);
    put64(out, actor_offset, record.actor);
    put64(out, owner_offset, record.owner);
    put64(out, authority_offset, record.authority);
    put64(out, object_generation_offset, record.object_generation);
    put64(out, charge_delta_offset, @bitCast(record.charge_delta));
    put64(out, coalesce_count_offset, record.coalesce_count);
    put64(out, taxonomy_offset, packTaxonomy(&record));
    out[object_key_offset..][0..key_bytes].* = record.object_key.bytes;
}

/// Decode one exact-length canonical record. Truncation, trailing bytes,
/// reserved taxonomy bits, unknown enum values, non-zero key padding, invalid
/// token kinds, zero sequence/coalesce counts, and non-canonical key shapes
/// are all the same refusal: no partial record is ever produced.
pub fn decode(bytes: []const u8) EnvelopeError!Record {
    if (bytes.len != record_bytes) return error.InvalidEnvelope;

    const taxonomy = get64(bytes, taxonomy_offset);
    const plane = planeFromBits((taxonomy >> 0) & 0x7) orelse return error.InvalidEnvelope;
    const object_kind = objectKindFromBits((taxonomy >> 3) & 0x3f) orelse return error.InvalidEnvelope;
    const verb = verbFromBits((taxonomy >> 9) & 0x3f) orelse return error.InvalidEnvelope;
    const result = resultFromBits((taxonomy >> 15) & 0x3) orelse return error.InvalidEnvelope;
    const charge_kind = chargeKindFromBits((taxonomy >> 17) & 0xf) orelse return error.InvalidEnvelope;
    const key_len: u8 = @intCast((taxonomy >> 21) & 0x3f);
    const flags: u8 = @intCast((taxonomy >> 27) & 0xff);
    if ((taxonomy >> 35) != 0) return error.InvalidEnvelope;

    var object_key = ObjectKey.empty();
    object_key.bytes = bytes[object_key_offset..][0..key_bytes].*;
    object_key.len = key_len;

    const record = Record{
        .sequence = get64(bytes, sequence_offset),
        .timestamp_ns = get64(bytes, timestamp_offset),
        .actor = get64(bytes, actor_offset),
        .owner = get64(bytes, owner_offset),
        .authority = get64(bytes, authority_offset),
        .object_generation = get64(bytes, object_generation_offset),
        .charge_delta = @bitCast(get64(bytes, charge_delta_offset)),
        .coalesce_count = get64(bytes, coalesce_count_offset),
        .plane = plane,
        .object_kind = object_kind,
        .verb = verb,
        .result = result,
        .charge_kind = charge_kind,
        .flags = flags,
        .object_key = object_key,
    };
    try validateRecord(&record);
    return record;
}

/// The ADR 0062 coalescing identity: actor, owner, authority, plane, the
/// whole object triple, verb, result, and charge kind must be identical.
/// Sequence, timestamp, charge delta, and count are deliberately excluded.
pub fn coalesceIdentityMatches(a: *const Record, b: *const Record) bool {
    return a.actor == b.actor and
        a.owner == b.owner and
        a.authority == b.authority and
        a.plane == b.plane and
        a.object_kind == b.object_kind and
        a.object_generation == b.object_generation and
        std.mem.eql(u8, &a.object_key.bytes, &b.object_key.bytes) and
        a.object_key.len == b.object_key.len and
        a.verb == b.verb and
        a.result == b.result and
        a.charge_kind == b.charge_kind;
}

/// Canonical aggregate arithmetic for a writer that chooses to coalesce.
/// The aggregate keeps the sequence and clock sample of the first represented
/// input's accepted record; later inputs are represented only by the summed
/// charge delta and count. Overflow or a different coalescing identity is a
/// refusal, never a wrapped or merged approximation. This is not a retention
/// policy.
pub fn coalesce(existing: Record, incoming: Record) ?Record {
    validateRecord(&existing) catch return null;
    validateRecord(&incoming) catch return null;
    if (!coalesceIdentityMatches(&existing, &incoming)) return null;

    var out = existing;
    out.charge_delta = std.math.add(i64, existing.charge_delta, incoming.charge_delta) catch return null;
    out.coalesce_count = std.math.add(u64, existing.coalesce_count, incoming.coalesce_count) catch return null;
    return out;
}

const audit_ring = @import("audit_ring.zig");

const vector1_bytes = [record_bytes]u8{
    0x08, 0x07, 0x06, 0x05, 0x04, 0x03, 0x02, 0x01,
    0x88, 0x77, 0x66, 0x55, 0x44, 0x33, 0x22, 0x11,
    0x2a, 0x10, 0x00, 0x00, 0x00, 0x00, 0x00, 0x03,
    0x22, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x04,
    0x2a, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x02,
    0x08, 0x07, 0x06, 0x05, 0x04, 0x03, 0x02, 0x01,
    0xdc, 0x05, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x32, 0x14, 0x06, 0x02, 0x00, 0x00, 0x00, 0x00,
    0x08, 0x07, 0x06, 0x05, 0x04, 0x03, 0x02, 0x01,
    0x88, 0x77, 0x66, 0x55, 0x44, 0x33, 0x22, 0x11,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
};

const vector2_bytes = [record_bytes]u8{
    0xfe, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x01,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x02,
    0x07, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x01,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x01, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x41, 0x8e, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
};

const vector3_bytes = [record_bytes]u8{
    0x03, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0xca, 0x9a, 0x3b, 0x00, 0x00, 0x00, 0x00,
    0x07, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x03,
    0x07, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x03,
    0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x01,
    0x02, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff,
    0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x0a, 0x26, 0x06, 0x01, 0x00, 0x00, 0x00, 0x00,
    0x07, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
};

fn vector1Record() Record {
    return .{
        .sequence = 0x0102030405060708,
        .timestamp_ns = 0x1122334455667788,
        .actor = principalToken(.process, 0x102a),
        .owner = principalToken(.uid, 0x22),
        .authority = authorityToken(.permission_word, 0x2a),
        .object_generation = 0x0102030405060708,
        .charge_delta = 1500,
        .coalesce_count = 1,
        .plane = .lifecycle,
        .object_kind = .file,
        .verb = .rename,
        .result = .allowed,
        .charge_kind = .objects,
        .flags = 0,
        .object_key = ObjectKey.file(0x0102030405060708, 0x1122334455667788),
    };
}

fn vector2Record() Record {
    return .{
        .sequence = 0xfffffffffffffffe,
        .timestamp_ns = 0,
        .actor = principalToken(.kernel, 0),
        .owner = principalToken(.boot_system, 0),
        .authority = authorityToken(.kernel_invariant, 7),
        .object_generation = 0,
        .charge_delta = 0,
        .coalesce_count = 257,
        .plane = .denial,
        .object_kind = .network_namespace,
        .verb = .connect,
        .result = .denied,
        .charge_kind = .none,
        .flags = 0,
        .object_key = ObjectKey.empty(),
    };
}

fn vector3Record() Record {
    return .{
        .sequence = 3,
        .timestamp_ns = 1_000_000_000,
        .actor = principalToken(.process, 7),
        .owner = principalToken(.process, 7),
        .authority = authorityToken(.kernel_invariant, 1),
        .object_generation = 2,
        .charge_delta = -1,
        .coalesce_count = 1,
        .plane = .lifecycle,
        .object_kind = .process,
        .verb = .exit,
        .result = .allowed,
        .charge_kind = .objects,
        .flags = 0,
        .object_key = ObjectKey.fromU64(7),
    };
}

fn expectRecordEqual(expected: *const Record, actual: *const Record) !void {
    try std.testing.expectEqual(expected.sequence, actual.sequence);
    try std.testing.expectEqual(expected.timestamp_ns, actual.timestamp_ns);
    try std.testing.expectEqual(expected.actor, actual.actor);
    try std.testing.expectEqual(expected.owner, actual.owner);
    try std.testing.expectEqual(expected.authority, actual.authority);
    try std.testing.expectEqual(expected.object_generation, actual.object_generation);
    try std.testing.expectEqual(expected.charge_delta, actual.charge_delta);
    try std.testing.expectEqual(expected.coalesce_count, actual.coalesce_count);
    try std.testing.expectEqual(expected.plane, actual.plane);
    try std.testing.expectEqual(expected.object_kind, actual.object_kind);
    try std.testing.expectEqual(expected.verb, actual.verb);
    try std.testing.expectEqual(expected.result, actual.result);
    try std.testing.expectEqual(expected.charge_kind, actual.charge_kind);
    try std.testing.expectEqual(expected.flags, actual.flags);
    try std.testing.expectEqual(expected.object_key.len, actual.object_key.len);
    try std.testing.expectEqual(expected.object_key.bytes, actual.object_key.bytes);
}

fn taxonomyWord(bytes: *const [record_bytes]u8) u64 {
    return std.mem.readInt(u64, bytes[taxonomy_offset..][0..8], .little);
}

fn setTaxonomyWord(bytes: *[record_bytes]u8, word: u64) void {
    std.mem.writeInt(u64, bytes[taxonomy_offset..][0..8], word, .little);
}

fn replaceTaxonomyBits(bytes: *[record_bytes]u8, shift: u6, mask: u64, value: u64) void {
    const word = taxonomyWord(bytes);
    setTaxonomyWord(bytes, (word & ~(mask << shift)) | ((value & mask) << shift));
}

test "audit_envelope: byte-exact file rename vector encodes and decodes" {
    const expected = vector1Record();
    var out: [record_bytes]u8 = undefined;
    try encode(expected, &out);
    try std.testing.expectEqual(vector1_bytes, out);

    const decoded = try decode(&vector1_bytes);
    try expectRecordEqual(&expected, &decoded);
}

test "audit_envelope: byte-exact denial singleton vector encodes and decodes" {
    const expected = vector2Record();
    var out: [record_bytes]u8 = undefined;
    try encode(expected, &out);
    try std.testing.expectEqual(vector2_bytes, out);

    const decoded = try decode(&vector2_bytes);
    try expectRecordEqual(&expected, &decoded);
}

test "audit_envelope: byte-exact signed charge vector pins two's-complement encoding" {
    const expected = vector3Record();
    var out: [record_bytes]u8 = undefined;
    try encode(expected, &out);
    try std.testing.expectEqual(vector3_bytes, out);

    const decoded = try decode(&vector3_bytes);
    try expectRecordEqual(&expected, &decoded);
    try std.testing.expectEqual(@as(i64, -1), decoded.charge_delta);
}

test "audit_envelope: principal and authority tokens use frozen high-byte kind split" {
    const principal = principalToken(.process, std.math.maxInt(u56));
    try std.testing.expectEqual(@as(u64, 0x03ffffffffffffff), principal);
    try std.testing.expectEqual(PrincipalKind.process, principalKind(principal).?);
    try std.testing.expectEqual(std.math.maxInt(u56), principalId(principal));
    try std.testing.expectEqual(@as(?PrincipalKind, null), principalKind(0));
    try std.testing.expectEqual(@as(?PrincipalKind, null), principalKind(@as(u64, 7) << 56));

    const authority = authorityToken(.capability_bit, 63);
    try std.testing.expectEqual(@as(u64, 0x030000000000003f), authority);
    try std.testing.expectEqual(AuthorityKind.capability_bit, authorityKind(authority).?);
    try std.testing.expectEqual(@as(u56, 63), authorityId(authority));
    try std.testing.expectEqual(@as(?AuthorityKind, null), authorityKind(0));
}

test "audit_envelope: round-trip covers id, settings, content, and singleton key shapes" {
    var key_material: [key_bytes]u8 = undefined;
    for (&key_material, 0..) |*b, i| b.* = @intCast(i + 1);

    var process = vector1Record();
    process.object_kind = .process;
    process.verb = .exit;
    process.object_key = ObjectKey.fromU64(0x8877665544332211);
    process.object_generation = 9;
    process.charge_delta = -1;

    var settings = vector1Record();
    settings.plane = .durable;
    settings.object_kind = .settings_key;
    settings.verb = .commit;
    settings.charge_kind = .bytes;
    settings.charge_delta = 3;
    settings.object_generation = 44;
    settings.object_key = try ObjectKey.fromBytes(key_material[0..3]);

    var content = vector1Record();
    content.object_kind = .content;
    content.verb = .publish;
    content.object_generation = 0;
    content.object_key = ObjectKey.digest(&key_material);

    var machine = vector2Record();
    machine.plane = .lifecycle;
    machine.object_kind = .machine;
    machine.verb = .start;
    machine.result = .allowed;

    const cases = [_]Record{ process, settings, content, machine };
    for (cases) |case| {
        var out: [record_bytes]u8 = undefined;
        try encode(case, &out);
        const decoded = try decode(&out);
        try expectRecordEqual(&case, &decoded);
    }
}

test "audit_envelope: canonical key copies input and trailing-zero length does not alias" {
    var source = [3]u8{ 'a', 'b', 'c' };
    const copied = try ObjectKey.fromBytes(source[0..]);
    source[0] = 'z';
    try std.testing.expectEqual(@as(u8, 'a'), copied.bytes[0]);

    var with_zero = [4]u8{ 'a', 'b', 'c', 0 };
    const short = copied;
    const long = try ObjectKey.fromBytes(with_zero[0..]);
    try std.testing.expectEqual(@as(u8, 3), short.len);
    try std.testing.expectEqual(@as(u8, 4), long.len);
    try std.testing.expectEqual(short.bytes, long.bytes);

    var a = vector1Record();
    a.plane = .durable;
    a.object_kind = .settings_key;
    a.verb = .commit;
    a.charge_kind = .bytes;
    a.charge_delta = 3;
    a.object_key = short;
    var b = a;
    b.object_key = long;

    try std.testing.expect(!coalesceIdentityMatches(&a, &b));
    var a_bytes: [record_bytes]u8 = undefined;
    var b_bytes: [record_bytes]u8 = undefined;
    try encode(a, &a_bytes);
    try encode(b, &b_bytes);
    try std.testing.expect(taxonomyWord(&a_bytes) != taxonomyWord(&b_bytes));
    try std.testing.expectEqual(@as(u8, 3), (try decode(&a_bytes)).object_key.len);
    try std.testing.expectEqual(@as(u8, 4), (try decode(&b_bytes)).object_key.len);
}

test "audit_envelope: encode writes fixed storage with no key-tail leakage" {
    var record = vector1Record();
    record.plane = .durable;
    record.object_kind = .settings_key;
    record.verb = .commit;
    record.charge_kind = .bytes;
    record.charge_delta = 3;
    record.object_generation = 1;
    record.object_key = try ObjectKey.fromBytes("abc");

    var out: [record_bytes]u8 = @as([record_bytes]u8, @splat(@as(u8, 0xa5)));
    try encode(record, &out);
    try std.testing.expectEqual(@as(u8, 'a'), out[object_key_offset]);
    try std.testing.expectEqual(@as(u8, 'b'), out[object_key_offset + 1]);
    try std.testing.expectEqual(@as(u8, 'c'), out[object_key_offset + 2]);
    for (out[object_key_offset + 3 .. record_bytes]) |b| {
        try std.testing.expectEqual(@as(u8, 0), b);
    }

    record.object_key.bytes[3] = 0x5a;
    try std.testing.expectError(error.InvalidEnvelope, encode(record, &out));
}

test "audit_envelope: non-canonical scalar fields refuse encode or decode" {
    var invalid = vector1Record();
    var out: [record_bytes]u8 = undefined;

    invalid.sequence = 0;
    try std.testing.expectError(error.InvalidEnvelope, encode(invalid, &out));
    invalid = vector1Record();
    invalid.coalesce_count = 0;
    try std.testing.expectError(error.InvalidEnvelope, encode(invalid, &out));
    invalid = vector1Record();
    invalid.charge_kind = .none;
    invalid.charge_delta = 1;
    try std.testing.expectError(error.InvalidEnvelope, encode(invalid, &out));
    invalid = vector1Record();
    invalid.flags = 1;
    try std.testing.expectError(error.InvalidEnvelope, encode(invalid, &out));
    invalid = vector1Record();
    invalid.actor = 0;
    try std.testing.expectError(error.InvalidEnvelope, encode(invalid, &out));

    try std.testing.expectError(error.InvalidEnvelope, decode(vector1_bytes[0 .. record_bytes - 1]));
    try std.testing.expectError(error.InvalidEnvelope, decode(vector1_bytes[0..] ++ [_]u8{0}));
}

test "audit_envelope: reserved taxonomy values and padding refuse decode" {
    var bytes = vector1_bytes;

    replaceTaxonomyBits(&bytes, 0, 0x7, 5); // plane outside 0..4
    try std.testing.expectError(error.InvalidEnvelope, decode(&bytes));

    bytes = vector1_bytes;
    replaceTaxonomyBits(&bytes, 3, 0x3f, 14); // reserved object kind
    try std.testing.expectError(error.InvalidEnvelope, decode(&bytes));

    bytes = vector1_bytes;
    replaceTaxonomyBits(&bytes, 9, 0x3f, 29); // reserved verb
    try std.testing.expectError(error.InvalidEnvelope, decode(&bytes));

    bytes = vector1_bytes;
    replaceTaxonomyBits(&bytes, 15, 0x3, 3); // reserved result
    try std.testing.expectError(error.InvalidEnvelope, decode(&bytes));

    bytes = vector1_bytes;
    replaceTaxonomyBits(&bytes, 17, 0xf, 5); // reserved charge kind
    try std.testing.expectError(error.InvalidEnvelope, decode(&bytes));

    bytes = vector1_bytes;
    replaceTaxonomyBits(&bytes, 21, 0x3f, 33); // impossible canonical key length
    try std.testing.expectError(error.InvalidEnvelope, decode(&bytes));

    bytes = vector1_bytes;
    replaceTaxonomyBits(&bytes, 27, 0xff, 1); // no flag bits are assigned
    try std.testing.expectError(error.InvalidEnvelope, decode(&bytes));

    bytes = vector1_bytes;
    setTaxonomyWord(&bytes, taxonomyWord(&bytes) | (@as(u64, 1) << 35));
    try std.testing.expectError(error.InvalidEnvelope, decode(&bytes));

    bytes = vector1_bytes;
    bytes[object_key_offset + 16] = 1;
    try std.testing.expectError(error.InvalidEnvelope, decode(&bytes));

    bytes = vector1_bytes;
    bytes[actor_offset + 7] = 0;
    try std.testing.expectError(error.InvalidEnvelope, decode(&bytes));

    bytes = vector1_bytes;
    bytes[authority_offset + 7] = 0;
    try std.testing.expectError(error.InvalidEnvelope, decode(&bytes));
}

test "audit_envelope: object key shapes and singleton generations are canonical" {
    var record = vector1Record();
    var out: [record_bytes]u8 = undefined;

    record.object_kind = .process;
    record.object_key = ObjectKey.fromU64(1);
    try encode(record, &out);

    record.object_key = try ObjectKey.fromBytes("too-short");
    try std.testing.expectError(error.InvalidEnvelope, encode(record, &out));

    record = vector1Record();
    record.object_kind = .network_namespace;
    record.object_key = ObjectKey.empty();
    record.object_generation = 1;
    try std.testing.expectError(error.InvalidEnvelope, encode(record, &out));

    record.object_generation = 0;
    record.object_key = ObjectKey.fromU64(1);
    try std.testing.expectError(error.InvalidEnvelope, encode(record, &out));
}

test "audit_envelope: coalesce arithmetic sums count and charge without overflow" {
    var first = vector1Record();
    first.sequence = 10;
    first.timestamp_ns = 100;
    first.charge_delta = 40;
    first.coalesce_count = 2;
    var second = first;
    second.sequence = 11;
    second.timestamp_ns = 110;
    second.charge_delta = 30;
    second.coalesce_count = 3;

    const merged = coalesce(first, second).?;
    try std.testing.expectEqual(@as(u64, 10), merged.sequence);
    try std.testing.expectEqual(@as(u64, 100), merged.timestamp_ns);
    try std.testing.expectEqual(@as(i64, 70), merged.charge_delta);
    try std.testing.expectEqual(@as(u64, 5), merged.coalesce_count);

    var negative_first = first;
    negative_first.charge_delta = -40;
    var negative_second = second;
    negative_second.charge_delta = -30;
    const negative_merged = coalesce(negative_first, negative_second).?;
    try std.testing.expectEqual(@as(i64, -70), negative_merged.charge_delta);

    var different = second;
    different.object_generation +%= 1;
    try std.testing.expectEqual(@as(?Record, null), coalesce(first, different));

    var overflowing_charge = second;
    overflowing_charge.charge_delta = std.math.maxInt(i64);
    try std.testing.expectEqual(@as(?Record, null), coalesce(first, overflowing_charge));

    var negative_overflow = second;
    negative_overflow.charge_delta = std.math.minInt(i64);
    try std.testing.expectEqual(@as(?Record, null), coalesce(negative_first, negative_overflow));

    var overflowing_count = second;
    overflowing_count.charge_delta = 0;
    first.charge_delta = 0;
    overflowing_count.coalesce_count = std.math.maxInt(u64);
    try std.testing.expectEqual(@as(?Record, null), coalesce(first, overflowing_count));
}

test "audit_envelope: records survive the fixed-size ring whole" {
    const R = audit_ring.Ring(record_bytes, default_records_per_plane);
    var ring: R = .{};
    const record = vector1Record();
    var bytes: [record_bytes]u8 = undefined;
    try encode(record, &bytes);
    ring.writeOverwrite(&bytes);

    var entries: [1]R.Entry = undefined;
    const read = ring.readSince(0, &entries);
    try std.testing.expect(read.complete);
    try std.testing.expectEqual(@as(usize, 1), read.count);
    try std.testing.expectEqual(@as(u64, 1), entries[0].sequence);
    try std.testing.expectEqual(bytes, entries[0].payload);

    const decoded = try decode(&entries[0].payload);
    try expectRecordEqual(&record, &decoded);
    try std.testing.expectEqual(record.sequence, decoded.sequence);
}

test "audit_envelope: 104-byte record and five-plane ring stay inside ADR budgets" {
    try std.testing.expectEqual(@as(usize, 104), record_bytes);
    try std.testing.expectEqual(@as(usize, 99_840), default_ring_payload_bytes);
    try std.testing.expect(default_ring_payload_bytes <= max_resident_audit_bytes);

    const R = audit_ring.Ring(record_bytes, default_records_per_plane);
    try std.testing.expect(@sizeOf(R) * plane_count <= max_resident_audit_bytes);
}
