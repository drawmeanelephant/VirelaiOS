//! Kernel-owned ADR 0062 action journal core.
//!
//! Five bounded plane rings sit behind one serialized writer. Every accepted
//! record takes one boot-local global sequence and one monotonic nanosecond
//! timestamp before entering only its named plane. The writer never allocates,
//! formats, blocks on host I/O, or emits serial text. No libc, no POSIX.

const std = @import("std");
const builtin = @import("builtin");
const alloc = @import("alloc.zig");
const audit_envelope = @import("audit_envelope.zig");
const audit_policy = @import("audit_policy.zig");
const audit_ring = @import("audit_ring.zig");
const socket_core = @import("socket_core.zig");
const spinlock = @import("spinlock.zig");
const timer = @import("timer.zig");

pub const plane_count = audit_envelope.plane_count;
pub const records_per_plane = audit_envelope.default_records_per_plane;
pub const record_bytes = audit_envelope.record_bytes;

const PlaneRing = audit_ring.Ring(record_bytes, records_per_plane);
pub const Entry = PlaneRing.Entry;
pub const ReadResult = PlaneRing.ReadResult;

/// Kernel-invariant authority ids used by the first wired lanes. These are
/// compact audit authority ids, not syscall or grant-vocabulary values.
pub const KernelInvariant = enum(u8) {
    process_lifecycle = 1,
    settings_commit = 2,
    object_ownership = 3,
    socket_wire_teardown = 4,
    grant_self_widening_prohibition = 5,
    image_measurement = 6,
    grant_measurement_binding = 7,
    system_owned_image = 8,
    exec_ambient_floor = 9,
    grant_row_match = 10,
    grant_scope_constraint = 11,
    audit_mode_nonenforcement = 12,
};

pub fn kernelPrincipal() u64 {
    return audit_envelope.principalToken(.kernel, 0);
}

pub fn bootSystemPrincipal() u64 {
    return audit_envelope.principalToken(.boot_system, 0);
}

pub fn processPrincipal(instance: u56) u64 {
    return audit_envelope.principalToken(.process, instance);
}

pub fn uidPrincipal(uid: u32) u64 {
    return audit_envelope.principalToken(.uid, uid);
}

pub fn seatPrincipal(id: u56) u64 {
    return audit_envelope.principalToken(.seat, id);
}

pub fn servicePrincipal(id: u56) u64 {
    return audit_envelope.principalToken(.service, id);
}

pub fn kernelInvariantAuthority(invariant: KernelInvariant) u64 {
    return audit_envelope.authorityToken(.kernel_invariant, @intCast(@backingInt(invariant)));
}

pub fn permissionWordAuthority(index: u56) u64 {
    return audit_envelope.authorityToken(.permission_word, index);
}

pub fn capabilityBitAuthority(index: u56) u64 {
    return audit_envelope.authorityToken(.capability_bit, index);
}

pub fn seatRoleAuthority(role: u56) u64 {
    return audit_envelope.authorityToken(.seat_role, role);
}

/// The principal and authority facts every typed lane writer needs. These
/// are already packed audit tokens; construction of those tokens stays with
/// the helpers above so decision sites never format identity bytes.
pub const Attribution = struct {
    actor: u64,
    owner: u64,
    authority: u64,
};

/// The cost unit and delta charged to the owner. The envelope refuses
/// `.none` with a nonzero delta; other kinds may honestly measure zero.
pub const Charge = struct {
    kind: audit_envelope.ChargeKind,
    delta: i64,
};

/// Reuse-resistant binary identity of a file object for the durable lane.
pub const FileIdentity = struct {
    filesystem: u64,
    inode: u64,
    generation: u64,
};

pub const SocketTransitionVerb = enum { bind, listen, connect, accept, close };
pub const GrantRowVerb = enum { grant, revoke };
pub const ExecImageVerb = enum { measure, execute };

fn socketTransitionEnvelopeVerb(verb: SocketTransitionVerb) audit_envelope.Verb {
    return switch (verb) {
        .bind => .bind,
        .listen => .listen,
        .connect => .connect,
        .accept => .accept,
        .close => .close,
    };
}

fn grantRowEnvelopeVerb(verb: GrantRowVerb) audit_envelope.Verb {
    return switch (verb) {
        .grant => .grant,
        .revoke => .revoke,
    };
}

fn execImageEnvelopeVerb(verb: ExecImageVerb) audit_envelope.Verb {
    return switch (verb) {
        .measure => .measure,
        .execute => .execute,
    };
}

/// The one typed-writer seam. A denied outcome never enters the lane's own
/// plane (ADR 0062 D4/D5): it is written to the denial plane with the lane's
/// object and verb, where the D5 coalescing and suppression policy bounds an
/// identical flood. Every other outcome goes to the lane's plane. Either way
/// the coverage predicate must admit the resulting tuple before any write.
fn writeTyped(
    attribution: Attribution,
    object_generation: u64,
    lane: audit_envelope.Plane,
    object_kind: audit_envelope.ObjectKind,
    verb: audit_envelope.Verb,
    result: audit_envelope.Result,
    charge: Charge,
    object_key: audit_envelope.ObjectKey,
) WriteError!u64 {
    const plane: audit_envelope.Plane = if (result == .denied) .denial else lane;
    if (!audit_policy.coversEvent(plane, object_kind, verb, result)) return error.InvalidEnvelope;
    return writeOverwrite(.{
        .actor = attribution.actor,
        .owner = attribution.owner,
        .authority = attribution.authority,
        .object_generation = object_generation,
        .charge_delta = charge.delta,
        .plane = plane,
        .object_kind = object_kind,
        .verb = verb,
        .result = result,
        .charge_kind = charge.kind,
        .object_key = object_key,
    });
}

/// Write one successful file-object create. `identity` must come from the
/// backend's reply to the creating request itself (the VirtioFS CREATE reply,
/// or its MKNOD fallback reply), never from an advisory LOOKUP: that reply is
/// the only protocol result binding the new node and its generation to the
/// mutation. Delete and rename have no lane because no current backend binds
/// the affected object's identity to those mutations (ADR 0062 D3b). Zero
/// filesystem, inode, or generation is refused as absent identity evidence.
pub fn writeFileCreate(attribution: Attribution, identity: FileIdentity, charge: Charge) WriteError!u64 {
    if (identity.filesystem == 0 or identity.inode == 0 or identity.generation == 0) return error.InvalidEnvelope;
    return writeTyped(
        attribution,
        identity.generation,
        .durable,
        .file,
        .create,
        .allowed,
        charge,
        audit_envelope.ObjectKey.file(identity.filesystem, identity.inode),
    );
}

/// Write one accepted kernel settings commit. The key is the exact bounded
/// settings-key byte string and generation is the kernel settings commit
/// counter value assigned to that commit; generation zero is refused as an
/// uncommitted value. EL0 writes to SETTINGS.TXT are not this lane; they are
/// file mutations.
pub fn writeSettingsCommit(attribution: Attribution, key: []const u8, generation: u64, charge: Charge) WriteError!u64 {
    if (key.len == 0 or generation == 0) return error.InvalidEnvelope;
    const object_key = audit_envelope.ObjectKey.fromBytes(key) catch return error.InvalidEnvelope;
    return writeTyped(attribution, generation, .durable, .settings_key, .commit, .allowed, charge, object_key);
}

/// Whether `verb` can name a handle in `slot`, from the socket core's slot
/// map: listeners occupy `0..listener_limit`, connections (active-open or
/// accepted children) `conn_slot_base..conn_slot_base + conn_limit`. Every
/// other slot is either unmintable by the core or socket_native's DNS
/// transaction seat, which this lane does not audit.
fn socketSlotNamesVerb(verb: SocketTransitionVerb, slot: u64) bool {
    const listener = slot < socket_core.listener_limit;
    const connection = slot >= socket_core.conn_slot_base and slot < socket_core.conn_slot_base + socket_core.conn_limit;
    return switch (verb) {
        .bind, .listen => listener,
        .connect, .accept => connection,
        .close => listener or connection,
    };
}

/// Write one socket ownership transition. The object key is the whole handle
/// as the socket core minted it (`generation << slot_bits | slot`) and the
/// generation field is its high bits; generation zero is never minted. The
/// verb must name a slot the core mints for it: `bind`/`listen` a listener,
/// `connect` an active-open connection, `accept` the child connection that a
/// successful `Core.accept` returned (never the listener), and `close` either.
/// Only a successful transition is a lifecycle record. A refused `close` of a
/// live handle is the one denial that names a minted socket, so it goes to the
/// denial plane; refused bind/listen/connect/accept mint nothing, so they are
/// not socket records (a decision site that records them names the network
/// namespace). No socket-core failure names a minted object, so `.failed` is
/// refused.
pub fn writeSocketTransition(attribution: Attribution, handle: u64, verb: SocketTransitionVerb, result: audit_envelope.Result, charge: Charge) WriteError!u64 {
    const generation = handle >> socket_core.slot_bits;
    if (generation == 0 or !socketSlotNamesVerb(verb, handle & socket_core.slot_mask)) return error.InvalidEnvelope;
    const admitted = switch (result) {
        .allowed => true,
        .denied => verb == .close,
        .failed => false,
    };
    if (!admitted) return error.InvalidEnvelope;
    return writeTyped(
        attribution,
        generation,
        .lifecycle,
        .socket,
        socketTransitionEnvelopeVerb(verb),
        result,
        charge,
        audit_envelope.ObjectKey.socket(handle),
    );
}

/// Write one enforced scoped-connect refusal. The mint never happens, so
/// ADR 0062's creation-denial rule names the fixed network namespace rather
/// than inventing a socket key: empty object key, generation zero, no charge.
/// The verb is the attempted transition (`connect`); endpoint and payload
/// metadata are never object identity. The decision is a grant-scope authority
/// decision, so the authority lane is named even though the shared seam routes
/// every denied outcome to the denial plane before the coverage predicate
/// admits it. Only `.denied` is a scoped-connect refusal — an allowed connect
/// mints a socket and is `writeSocketTransition`'s lifecycle record instead.
pub fn writeConnectScopeDenial(attribution: Attribution) WriteError!u64 {
    return writeTyped(
        attribution,
        0,
        .authority,
        .network_namespace,
        .connect,
        .denied,
        .{ .kind = .none, .delta = 0 },
        audit_envelope.ObjectKey.empty(),
    );
}

/// Write one slot-89 grant-row mutation decision. The audited object is the
/// machine-scoped grant-policy singleton, not a row name or table slot: the
/// frozen taxonomy has no grant-row object kind and the table has no
/// reuse-safe row id/revision. Row content remains policy data, not identity.
/// Allowed and failed outcomes are authority-plane evidence, since only an
/// authorized principal reaches the row write; a failed one is an authorized
/// write the table refused. A denied write goes to the denial plane through
/// the shared seam, keeping its verb and the machine object.
pub fn writeGrantRowDecision(attribution: Attribution, verb: GrantRowVerb, result: audit_envelope.Result, charge: Charge) WriteError!u64 {
    return writeTyped(
        attribution,
        0,
        .authority,
        .machine,
        grantRowEnvelopeVerb(verb),
        result,
        charge,
        audit_envelope.ObjectKey.empty(),
    );
}

/// Write one measured-exec image decision. The object is the content-addressed
/// raw-image digest, so its generation is canonically zero; actor/owner tokens
/// carry the process or system principal responsible for the execution
/// decision. `measured_digest` carries measurement presence explicitly: null
/// is an absent or failed measurement and is refused before anything is
/// written, for every verb and result. The all-zero digest is the exec path's
/// missing-measurement sentinel and is refused too, so it can never become
/// content identity. `measure` records only a successful measurement;
/// `execute` records the allowed decision, or the denied one on the denial
/// plane through the shared seam. A load failure after the decision is not an
/// authority decision and is refused.
pub fn writeMeasuredExecImage(attribution: Attribution, measured_digest: ?*const [audit_envelope.key_bytes]u8, verb: ExecImageVerb, result: audit_envelope.Result, charge: Charge) WriteError!u64 {
    const digest = measured_digest orelse return error.InvalidEnvelope;
    if (std.mem.allEqual(u8, digest, 0)) return error.InvalidEnvelope;
    const admitted = switch (verb) {
        .measure => result == .allowed,
        .execute => result != .failed,
    };
    if (!admitted) return error.InvalidEnvelope;
    return writeTyped(
        attribution,
        0,
        .authority,
        .content,
        execImageEnvelopeVerb(verb),
        result,
        charge,
        audit_envelope.ObjectKey.digest(digest),
    );
}

/// One uncoalesced journal input. Sequence, timestamp, flags, and the count
/// are owned by the journal core; writers cannot supply or format them.
pub const EventInput = struct {
    actor: u64,
    owner: u64,
    authority: u64,
    object_generation: u64,
    charge_delta: i64,
    plane: audit_envelope.Plane,
    object_kind: audit_envelope.ObjectKind,
    verb: audit_envelope.Verb,
    result: audit_envelope.Result,
    charge_kind: audit_envelope.ChargeKind,
    object_key: audit_envelope.ObjectKey,
};

pub const WriteError = error{
    InvalidEnvelope,
    SequenceExhausted,
    Suppressed,
};

pub const WriterAccounting = struct {
    calls: u64 = 0,
    accepted: u64 = 0,
    encode_refused: u64 = 0,
    sequence_exhausted: u64 = 0,
    cost_ns_total: u64 = 0,
    cost_ns_max: u64 = 0,
};

pub const PlaneAccounting = struct {
    written: u64 = 0,
    overwritten: u64 = 0,
    dropped: u64 = 0,
    retained: usize = 0,
    retained_bytes: usize = 0,
    coalesced: u64 = 0,
    suppressed: u64 = 0,
};

pub const Accounting = struct {
    newest_sequence: u64 = 0,
    writer: WriterAccounting = .{},
    planes: [plane_count]PlaneAccounting = @as([plane_count]PlaneAccounting, @splat(PlaneAccounting{})),
};

var plane_rings: [plane_count]PlaneRing = @as([plane_count]PlaneRing, @splat(PlaneRing{}));
var plane_coalesced: [plane_count]u64 = @as([plane_count]u64, @splat(@as(u64, 0)));
var plane_suppressed: [plane_count]u64 = @as([plane_count]u64, @splat(@as(u64, 0)));
var journal_lock: spinlock.IrqSaveSpinlock = .{};
var next_sequence: u64 = 1;
var last_timestamp_ns: u64 = 0;
var writer_accounting: WriterAccounting = .{};

const CostAccounting = struct {
    ticks_total: u64 = 0,
    ticks_max: u64 = 0,
};

var writer_cost: CostAccounting = .{};

fn planeIndex(plane: audit_envelope.Plane) usize {
    return @intCast(@backingInt(plane));
}

/// Reset the journal (boot and host-test fixture setup). Never a runtime
/// erase operation: runtime readers use watermarks and sequence gaps instead.
pub fn init() void {
    const daif = journal_lock.lock();
    defer journal_lock.unlock(daif);
    for (&plane_rings) |*ring| ring.reset();
    plane_coalesced = @as([plane_count]u64, @splat(@as(u64, 0)));
    plane_suppressed = @as([plane_count]u64, @splat(@as(u64, 0)));
    next_sequence = 1;
    last_timestamp_ns = 0;
    writer_accounting = .{};
    writer_cost = .{};
}

const DenialMatch = struct {
    slot: usize,
    record: audit_envelope.Record,
};

/// The production journal state. The writer core is generic only so the
/// diagnostic self-cost benchmark can execute the same write path against a
/// separate in-memory fixture without overwriting the live evidence planes.
const ProductionWriter = struct {
    pub const use_denial_policy = true;

    fn lock() *spinlock.IrqSaveSpinlock {
        return &journal_lock;
    }

    fn writer() *WriterAccounting {
        return &writer_accounting;
    }

    fn cost() *CostAccounting {
        return &writer_cost;
    }

    fn nextSequence() *u64 {
        return &next_sequence;
    }

    fn lastTimestamp() *u64 {
        return &last_timestamp_ns;
    }

    fn ringFor(plane: audit_envelope.Plane) *PlaneRing {
        return &plane_rings[planeIndex(plane)];
    }

    fn coalescedFor(plane: audit_envelope.Plane) *u64 {
        return &plane_coalesced[planeIndex(plane)];
    }

    fn suppressedFor(plane: audit_envelope.Plane) *u64 {
        return &plane_suppressed[planeIndex(plane)];
    }
};

/// Find the newest retained denial summary with exactly this input's ADR 0062
/// coalescing identity. The scan is bounded by the plane's 192-record capacity
/// and runs under the writer lock, so the returned slot cannot be rewritten
/// before the policy decision uses it.
fn findDenialMatch(comptime Writer: type, record: *const audit_envelope.Record) ?DenialMatch {
    const ring = Writer.ringFor(.denial);
    if (ring.len == 0) return null;
    var back: usize = 0;
    while (back < ring.len) : (back += 1) {
        const slot = (ring.oldest_index + ring.len - 1 - back) % records_per_plane;
        const retained = audit_envelope.decode(&ring.records[slot]) catch continue;
        if (audit_envelope.coalesceIdentityMatches(&retained, record)) {
            return .{ .slot = slot, .record = retained };
        }
    }
    return null;
}

fn accountCost(comptime Writer: type, start_ticks: u64) void {
    const end_ticks = timer.cntvct();
    const delta = if (end_ticks >= start_ticks) end_ticks - start_ticks else 0;
    const cost = Writer.cost();
    cost.ticks_total +|= delta;
    cost.ticks_max = @max(cost.ticks_max, delta);
}

/// D4/D5 containment is a property of the one write path, not of each caller:
/// a denied outcome addressed to any plane but the denial plane is refused
/// like any other invalid envelope.
fn encodeAdmitted(record: audit_envelope.Record, out: *[record_bytes]u8) audit_envelope.EnvelopeError!void {
    if (!audit_policy.planeAdmits(record.plane, record.result)) return error.InvalidEnvelope;
    return audit_envelope.encode(record, out);
}

/// Accept one uncoalesced event into exactly its named plane. Full planes use
/// the ring's bounded overwrite primitive; the overwrite counters and global
/// sequence gaps expose that loss. A denied input addressed to any plane but
/// the denial plane is refused before it takes a sequence. A denied
/// denial-plane input first tries the D5 containment policy: an identical
/// retained summary is rewritten in place with the aggregate count/charge, a
/// summary at its input budget suppresses the input explicitly, and only a
/// distinct or non-coalescible input consumes a new global sequence. Other
/// planes always write new records.
fn writeOverwriteCore(comptime Writer: type, input: EventInput) WriteError!u64 {
    const cost_start_ticks = timer.cntvct();
    const lock = Writer.lock();
    const daif = lock.lock();
    defer lock.unlock(daif);

    const writer = Writer.writer();
    writer.calls +|= 1;
    if (Writer.nextSequence().* == std.math.maxInt(u64)) {
        writer.sequence_exhausted +|= 1;
        accountCost(Writer, cost_start_ticks);
        return error.SequenceExhausted;
    }

    const timestamp_ns = @max(timer.now_fast_ns(), Writer.lastTimestamp().*);
    const sequence = Writer.nextSequence().*;
    const record = audit_envelope.Record{
        .sequence = sequence,
        .timestamp_ns = timestamp_ns,
        .actor = input.actor,
        .owner = input.owner,
        .authority = input.authority,
        .object_generation = input.object_generation,
        .charge_delta = input.charge_delta,
        .coalesce_count = 1,
        .plane = input.plane,
        .object_kind = input.object_kind,
        .verb = input.verb,
        .result = input.result,
        .charge_kind = input.charge_kind,
        .flags = 0,
        .object_key = input.object_key,
    };
    var bytes: [record_bytes]u8 = undefined;
    encodeAdmitted(record, &bytes) catch {
        writer.encode_refused +|= 1;
        accountCost(Writer, cost_start_ticks);
        return error.InvalidEnvelope;
    };

    if (Writer.use_denial_policy and audit_policy.applies(&record)) {
        if (findDenialMatch(Writer, &record)) |match| {
            switch (audit_policy.decideAgainstRetained(match.record, record)) {
                .coalesce => |merged| {
                    var merged_bytes: [record_bytes]u8 = undefined;
                    audit_envelope.encode(merged, &merged_bytes) catch unreachable;
                    Writer.ringFor(.denial).records[match.slot] = merged_bytes;
                    Writer.coalescedFor(.denial).* +|= 1;
                    Writer.lastTimestamp().* = timestamp_ns;
                    writer.accepted +|= 1;
                    accountCost(Writer, cost_start_ticks);
                    return merged.sequence;
                },
                .suppress => {
                    Writer.suppressedFor(.denial).* +|= 1;
                    Writer.lastTimestamp().* = timestamp_ns;
                    accountCost(Writer, cost_start_ticks);
                    return error.Suppressed;
                },
                .write_new => {},
            }
        }
    }

    Writer.ringFor(input.plane).writeOverwrite(&bytes);
    Writer.nextSequence().* += 1;
    Writer.lastTimestamp().* = timestamp_ns;
    writer.accepted +|= 1;
    accountCost(Writer, cost_start_ticks);
    return sequence;
}

pub fn writeOverwrite(input: EventInput) WriteError!u64 {
    return writeOverwriteCore(ProductionWriter, input);
}

/// Copy whole records newer than the caller's per-plane ring watermark. The
/// entry sequence is the plane-local storage sequence; cross-plane ordering is
/// carried by the global sequence inside each 104-byte payload. This internal
/// bounded snapshot primitive is not a syscall ABI or export lane.
pub fn readPlaneSince(plane: audit_envelope.Plane, watermark: u64, out: []Entry) ReadResult {
    const daif = journal_lock.lock();
    defer journal_lock.unlock(daif);
    return plane_rings[planeIndex(plane)].readSince(watermark, out);
}

fn costTicksToNs(ticks: u64) u64 {
    if (builtin.is_test) return ticks;
    return timer.ticksToNs(ticks);
}

/// Snapshot writer and plane loss/retention accounting. Coalesce counts inputs
/// merged into an existing summary after its first write; suppression counts
/// inputs refused by the denial-plane budget; overwrite/drop counters remain
/// the ring's storage-loss accounting.
pub fn accounting() Accounting {
    const daif = journal_lock.lock();
    defer journal_lock.unlock(daif);
    var out = Accounting{
        .newest_sequence = next_sequence - 1,
        .writer = writer_accounting,
    };
    out.writer.cost_ns_total = costTicksToNs(writer_cost.ticks_total);
    out.writer.cost_ns_max = costTicksToNs(writer_cost.ticks_max);
    for (&plane_rings, 0..) |*ring, i| {
        const s = ring.stats();
        out.planes[i] = .{
            .written = s.written,
            .overwritten = s.overwritten,
            .dropped = s.dropped,
            .retained = s.retained,
            .retained_bytes = s.retained_bytes,
            .coalesced = plane_coalesced[i],
            .suppressed = plane_suppressed[i],
        };
    }
    return out;
}

fn writeProcessLifecycle(pid: usize, instance: u56, verb: audit_envelope.Verb, charge_delta: i64) WriteError!u64 {
    return writeOverwrite(.{
        .actor = if (verb == .exit) processPrincipal(instance) else kernelPrincipal(),
        .owner = processPrincipal(instance),
        .authority = kernelInvariantAuthority(.process_lifecycle),
        .object_generation = instance,
        .charge_delta = charge_delta,
        .plane = .lifecycle,
        .object_kind = .process,
        .verb = verb,
        .result = .allowed,
        .charge_kind = .objects,
        .object_key = audit_envelope.ObjectKey.fromU64(pid),
    });
}

/// Exact process-create lane record. The kernel is the actor because the
/// registry transition is kernel-owned; the new process instance is the owner
/// charged for the object. The process id is only the namespace-local object
/// key — reuse resistance comes from the instance in the generation field and
/// owner token.
pub fn writeProcessCreate(pid: usize, instance: u56) WriteError!u64 {
    return writeProcessLifecycle(pid, instance, .create, 1);
}

/// Exact process-exit lane record. The exiting instance is the actor and
/// remains the owner charged for the object leaving the registry (delta -1).
pub fn writeProcessExit(pid: usize, instance: u56) WriteError!u64 {
    return writeProcessLifecycle(pid, instance, .exit, -1);
}

pub const SelfCostReport = struct {
    write_mean_ns: u64,
    write_p95_ns: u64,
    write_max_ns: u64,
    guard_mean_ns: u64,
    sustained_overhead_ppm: u64,
    sustained_events_per_second: u64,
    sustained_off_ns: u64,
    sustained_on_ns: u64,
    drain_mean_us: u64,
    drain_max_us: u64,
};

pub const SelfCostError = error{
    ClockUnavailable,
    FixtureUnavailable,
    WriterRejected,
    DrainIncomplete,
};

// Host tests smoke the same control flow at reduced iteration counts; the
// monitor benchmark keeps the pinned production sample sizes.
const bench_write_samples: usize = if (builtin.is_test) 256 else 16_384;
const bench_guard_iterations: usize = if (builtin.is_test) 1_000 else 100_000;
const bench_guard_repeats: usize = if (builtin.is_test) 1 else 5;
const bench_work_iterations: usize = if (builtin.is_test) 20_000 else 10_000_000;
const bench_work_repeats: usize = if (builtin.is_test) 1 else 5;
const bench_target_events_per_second: u64 = 1000;
const bench_drain_repeats: usize = if (builtin.is_test) 2 else 16;

const GuardInput = struct {
    plane: audit_envelope.Plane,
    object_kind: audit_envelope.ObjectKind,
    verb: audit_envelope.Verb,
    result: audit_envelope.Result,
};

const BenchFixture = struct {
    rings: [plane_count]PlaneRing,
    entries: [records_per_plane]Entry,
    write_durations: [bench_write_samples]u64,
    guard_inputs: [1024]GuardInput,
};

const bench_fixture_pages: u64 = (@sizeOf(BenchFixture) + alloc.page_size - 1) / alloc.page_size;

var bench_plane_coalesced: [plane_count]u64 = @as([plane_count]u64, @splat(@as(u64, 0)));
var bench_plane_suppressed: [plane_count]u64 = @as([plane_count]u64, @splat(@as(u64, 0)));
var bench_lock: spinlock.IrqSaveSpinlock = .{};
var bench_next_sequence: u64 = 1;
var bench_last_timestamp_ns: u64 = 0;
var bench_writer_accounting: WriterAccounting = .{};
var bench_writer_cost: CostAccounting = .{};
var bench_fixture: *BenchFixture = undefined;
var bench_fixture_base: u64 = 0;
var bench_fixture_ready = false;
var bench_work_sink: u64 = 0;
var guard_opaque_index: u32 = 0;

fn guardOpaqueIndex(raw: u32) u32 {
    // A volatile round-trip keeps the host compiler from proving the finite
    // non-event matrix constant. Both guardLoop modes pay the same access,
    // so the differenced measurement remains the coverage predicate alone.
    @as(*volatile u32, &guard_opaque_index).* = raw;
    return @as(*volatile u32, &guard_opaque_index).*;
}

fn acquireBenchFixture() SelfCostError!void {
    if (bench_fixture_ready) return;
    if (comptime builtin.is_test) {
        bench_fixture = std.heap.page_allocator.create(BenchFixture) catch return error.FixtureUnavailable;
        bench_fixture_base = 0;
        bench_fixture_ready = true;
        return;
    }
    const base = alloc.alloc_pages(bench_fixture_pages) orelse return error.FixtureUnavailable;
    bench_fixture = @ptrFromInt(base);
    bench_fixture_base = base;
    bench_fixture_ready = true;
}

fn releaseBenchFixture() void {
    if (!bench_fixture_ready) return;
    bench_fixture_ready = false;
    if (comptime builtin.is_test) {
        std.heap.page_allocator.destroy(bench_fixture);
    } else {
        _ = alloc.free_pages(bench_fixture_base, bench_fixture_pages);
    }
    bench_fixture_base = 0;
}

const BenchWriter = struct {
    pub const use_denial_policy = true;

    fn lock() *spinlock.IrqSaveSpinlock {
        return &bench_lock;
    }

    fn writer() *WriterAccounting {
        return &bench_writer_accounting;
    }

    fn cost() *CostAccounting {
        return &bench_writer_cost;
    }

    fn nextSequence() *u64 {
        return &bench_next_sequence;
    }

    fn lastTimestamp() *u64 {
        return &bench_last_timestamp_ns;
    }

    fn ringFor(plane: audit_envelope.Plane) *PlaneRing {
        return &bench_fixture.rings[planeIndex(plane)];
    }

    fn coalescedFor(plane: audit_envelope.Plane) *u64 {
        return &bench_plane_coalesced[planeIndex(plane)];
    }

    fn suppressedFor(plane: audit_envelope.Plane) *u64 {
        return &bench_plane_suppressed[planeIndex(plane)];
    }
};

fn resetBenchFixture() void {
    const daif = bench_lock.lock();
    defer bench_lock.unlock(daif);
    for (&bench_fixture.rings) |*ring| ring.reset();
    bench_plane_coalesced = @as([plane_count]u64, @splat(@as(u64, 0)));
    bench_plane_suppressed = @as([plane_count]u64, @splat(@as(u64, 0)));
    bench_next_sequence = 1;
    bench_last_timestamp_ns = 0;
    bench_writer_accounting = .{};
    bench_writer_cost = .{};
}

fn benchLifecycleInput(index: u64) EventInput {
    return .{
        .actor = kernelPrincipal(),
        .owner = processPrincipal(@truncate(index + 1)),
        .authority = kernelInvariantAuthority(.process_lifecycle),
        .object_generation = @truncate(index + 1),
        .charge_delta = 1,
        .plane = .lifecycle,
        .object_kind = .process,
        .verb = .create,
        .result = .allowed,
        .charge_kind = .objects,
        .object_key = audit_envelope.ObjectKey.fromU64(index + 1),
    };
}

fn benchWrite(index: u64) WriteError!u64 {
    return writeOverwriteCore(BenchWriter, benchLifecycleInput(index));
}

fn benchReadPlaneSince(plane: audit_envelope.Plane, watermark: u64, out: []Entry) ReadResult {
    const daif = bench_lock.lock();
    defer bench_lock.unlock(daif);
    return bench_fixture.rings[planeIndex(plane)].readSince(watermark, out);
}

fn u64Less(_: void, a: u64, b: u64) bool {
    return a < b;
}

fn medianSorted(values: []u64) u64 {
    std.sort.heap(u64, values, {}, u64Less);
    return values[values.len / 2];
}

fn guardInputFor(selector: u32) GuardInput {
    // Every tuple is a non-event, but the individual fields span covered
    // planes, objects, verbs, and results. The compiler therefore cannot
    // reduce the predicate to a constant merely from each field's domain.
    return switch (selector % 8) {
        0 => .{ .plane = .lifecycle, .object_kind = .process, .verb = .route, .result = .allowed },
        1 => .{ .plane = .lifecycle, .object_kind = .window, .verb = .create, .result = .allowed },
        2 => .{ .plane = .authority, .object_kind = .process, .verb = .create, .result = .allowed },
        3 => .{ .plane = .authority, .object_kind = .window, .verb = .authorize, .result = .allowed },
        4 => .{ .plane = .denial, .object_kind = .file, .verb = .open, .result = .allowed },
        5 => .{ .plane = .lifecycle, .object_kind = .network_namespace, .verb = .connect, .result = .denied },
        6 => .{ .plane = .durable, .object_kind = .process, .verb = .create, .result = .allowed },
        else => .{ .plane = .input_window, .object_kind = .window, .verb = .route, .result = .allowed },
    };
}

fn fillGuardInputs(seed: u64) void {
    for (&bench_fixture.guard_inputs, 0..) |*slot, i| {
        slot.* = guardInputFor(@truncate(seed +% i));
    }
}

fn guardLoop(comptime with_guard: bool, iterations: usize) u64 {
    var acc: u64 = 0;
    var i: usize = 0;
    while (i < iterations) : (i += 1) {
        const opaque_raw = guardOpaqueIndex(@truncate(i));
        const input = bench_fixture.guard_inputs[opaque_raw & (bench_fixture.guard_inputs.len - 1)];
        acc +%= @as(u64, @backingInt(input.plane)) +%
            @as(u64, @backingInt(input.object_kind)) +%
            @as(u64, @backingInt(input.verb)) +%
            @as(u64, @backingInt(input.result));
        if (with_guard) {
            acc +%= @intFromBool(audit_policy.coversEvent(input.plane, input.object_kind, input.verb, input.result));
        }
    }
    return acc;
}

fn measureGuardDelta(iterations: usize) u64 {
    const control_start = timer.cntvct();
    const control_checksum = guardLoop(false, iterations);
    const control_end = timer.cntvct();
    @as(*volatile u64, &bench_work_sink).* = control_checksum;

    const guard_start = timer.cntvct();
    const guard_checksum = guardLoop(true, iterations);
    const guard_end = timer.cntvct();
    @as(*volatile u64, &bench_work_sink).* = guard_checksum;

    const control_ns = costTicksToNs(control_end -| control_start);
    const guard_ns = costTicksToNs(guard_end -| guard_start);
    return guard_ns -| control_ns;
}

fn xorshiftNext(x: *u64) void {
    x.* ^= x.* << 13;
    x.* ^= x.* >> 7;
    x.* ^= x.* << 17;
}

noinline fn fixedWork(iterations: usize, seed: u64) u64 {
    var x = seed | 1;
    var i: usize = 0;
    while (i < iterations) : (i += 1) {
        xorshiftNext(&x);
    }
    return x;
}

noinline fn fixedWorkWithWrites(iterations: usize, spacing: usize, seed: u64, writes: *u64) u64 {
    var x = seed | 1;
    var next_write: usize = spacing;
    writes.* = 0;
    var i: usize = 1;
    while (i <= iterations) : (i += 1) {
        xorshiftNext(&x);
        if (i == next_write) {
            if (benchWrite(writes.*)) |_| {
                writes.* += 1;
            } else |_| {}
            next_write += spacing;
        }
    }
    return x;
}

fn benchMaskIrqs() u64 {
    if (comptime builtin.is_test or builtin.cpu.arch != .aarch64) return 0;
    var daif: u64 = 0;
    asm volatile ("mrs %[v], daif"
        : [v] "=r" (daif),
    );
    asm volatile ("msr daifset, #2");
    return daif;
}

fn benchRestoreIrqs(daif: u64) void {
    if (comptime builtin.is_test or builtin.cpu.arch != .aarch64) return;
    asm volatile ("msr daif, %[v]"
        :
        : [v] "r" (daif),
    );
}

fn measureFixedWork(iterations: usize, seed: u64) u64 {
    const daif = benchMaskIrqs();
    const start = timer.cntvct();
    const checksum = fixedWork(iterations, seed);
    const end = timer.cntvct();
    benchRestoreIrqs(daif);
    @as(*volatile u64, &bench_work_sink).* = checksum;
    return costTicksToNs(end -| start);
}

fn measureFixedWorkWithWrites(iterations: usize, spacing: usize, seed: u64, writes: *u64) u64 {
    const daif = benchMaskIrqs();
    const start = timer.cntvct();
    const checksum = fixedWorkWithWrites(iterations, spacing, seed, writes);
    const end = timer.cntvct();
    benchRestoreIrqs(daif);
    @as(*volatile u64, &bench_work_sink).* = checksum;
    return costTicksToNs(end -| start);
}

fn measureWriteCost() SelfCostError!void {
    resetBenchFixture();
    var failures: u64 = 0;
    for (&bench_fixture.write_durations, 0..) |*duration, i| {
        const start = timer.cntvct();
        if (benchWrite(@intCast(i))) |_| {} else |_| {
            failures += 1;
        }
        const end = timer.cntvct();
        duration.* = costTicksToNs(end -| start);
    }
    if (failures != 0) return error.WriterRejected;
}

fn writeCostStats() struct { mean: u64, p95: u64, max: u64 } {
    var total: u64 = 0;
    var max: u64 = 0;
    for (bench_fixture.write_durations) |duration| {
        total +|= duration;
        max = @max(max, duration);
    }
    std.sort.heap(u64, &bench_fixture.write_durations, {}, u64Less);
    const p95_index = (bench_write_samples * 95 + 99) / 100 - 1;
    return .{
        .mean = total / bench_write_samples,
        .p95 = bench_fixture.write_durations[p95_index],
        .max = max,
    };
}

fn measureGuardCost() u64 {
    fillGuardInputs(0x6d32313764206265);
    var deltas: [bench_guard_repeats]u64 = undefined;
    for (&deltas, 0..) |*delta, repeat| {
        fillGuardInputs(0x6d32313764206265 + repeat);
        delta.* = measureGuardDelta(bench_guard_iterations);
    }
    const total_delta = medianSorted(&deltas);
    return (total_delta + bench_guard_iterations / 2) / bench_guard_iterations;
}

fn measureSustainedCost() struct { overhead_ppm: u64, events_per_second: u64, off_ns: u64, on_ns: u64 } {
    var off_durations: [bench_work_repeats]u64 = undefined;
    var on_durations: [bench_work_repeats]u64 = undefined;
    var overheads: [bench_work_repeats]u64 = undefined;
    var writes_total: u64 = 0;
    var on_total: u64 = 0;
    for (0..bench_work_repeats) |repeat| {
        const seed = 0x776f726b6c6f6164 + repeat;
        const off_ns = measureFixedWork(bench_work_iterations, seed);
        const spacing: usize = @intCast(@max(@as(u128, 1), (@as(u128, bench_work_iterations) * std.time.ns_per_s) / (@as(u128, bench_target_events_per_second) * @max(@as(u128, 1), off_ns))));
        var writes: u64 = 0;
        const on_ns = measureFixedWorkWithWrites(bench_work_iterations, spacing, seed, &writes);
        off_durations[repeat] = off_ns;
        on_durations[repeat] = on_ns;
        writes_total += writes;
        on_total += on_ns;
        overheads[repeat] = if (on_ns > off_ns)
            @intCast((@as(u128, on_ns - off_ns) * 1_000_000) / off_ns)
        else
            0;
    }
    return .{
        .overhead_ppm = medianSorted(&overheads),
        .events_per_second = @intCast((@as(u128, writes_total) * std.time.ns_per_s) / @max(@as(u128, 1), on_total)),
        .off_ns = medianSorted(&off_durations),
        .on_ns = medianSorted(&on_durations),
    };
}

fn measureDrainCost() SelfCostError!struct { mean_us: u64, max_us: u64 } {
    resetBenchFixture();
    for (0..records_per_plane) |i| {
        _ = benchWrite(@intCast(i)) catch return error.WriterRejected;
    }
    var durations: [bench_drain_repeats]u64 = undefined;
    var total: u64 = 0;
    var max: u64 = 0;
    for (&durations) |*duration| {
        const start = timer.cntvct();
        const result = benchReadPlaneSince(.lifecycle, 0, &bench_fixture.entries);
        const end = timer.cntvct();
        if (result.count != records_per_plane) return error.DrainIncomplete;
        duration.* = costTicksToNs(end -| start);
        total +|= duration.*;
        max = @max(max, duration.*);
    }
    return .{
        .mean_us = total / bench_drain_repeats / std.time.ns_per_us,
        .max_us = (max + std.time.ns_per_us - 1) / std.time.ns_per_us,
    };
}

/// Measure the journal writer against a separate in-memory fixture using the
/// same writer core and lock discipline as production. The fixture is required
/// because a benchmark must never overwrite or coalesce the live evidence
/// planes. The sustained-work comparison is fixed xorshift work with and
/// without writes paced to approximately 1000 events/second.
pub fn measureSelfCost() SelfCostError!SelfCostReport {
    if (timer.now_fast_ns() == 0 and timer.now_fast_ns() == 0) return error.ClockUnavailable;
    try acquireBenchFixture();
    defer releaseBenchFixture();

    try measureWriteCost();
    const writes = writeCostStats();
    const guard_mean_ns = measureGuardCost();
    const sustained = measureSustainedCost();
    const drain = try measureDrainCost();
    return .{
        .write_mean_ns = writes.mean,
        .write_p95_ns = writes.p95,
        .write_max_ns = writes.max,
        .guard_mean_ns = guard_mean_ns,
        .sustained_overhead_ppm = sustained.overhead_ppm,
        .sustained_events_per_second = sustained.events_per_second,
        .sustained_off_ns = sustained.off_ns,
        .sustained_on_ns = sustained.on_ns,
        .drain_mean_us = drain.mean_us,
        .drain_max_us = drain.max_us,
    };
}

var test_clock_ns: u64 = 0;

fn testNowNs() u64 {
    test_clock_ns += 25;
    return test_clock_ns;
}

fn installTestClock() void {
    test_clock_ns = 0;
    timer.counter_ticks_hook = testNowNs;
    timer.now_ns_hook = testNowNs;
}

fn removeTestClock() void {
    timer.counter_ticks_hook = null;
    timer.now_ns_hook = null;
    test_clock_ns = 0;
}

fn lifecycleInput(instance: u56) EventInput {
    return .{
        .actor = processPrincipal(instance),
        .owner = processPrincipal(instance),
        .authority = kernelInvariantAuthority(.process_lifecycle),
        .object_generation = instance,
        .charge_delta = 1,
        .plane = .lifecycle,
        .object_kind = .process,
        .verb = .create,
        .result = .allowed,
        .charge_kind = .objects,
        .object_key = audit_envelope.ObjectKey.fromU64(0),
    };
}

fn denialInput() EventInput {
    return .{
        .actor = kernelPrincipal(),
        .owner = bootSystemPrincipal(),
        .authority = permissionWordAuthority(7),
        .object_generation = 0,
        .charge_delta = 0,
        .plane = .denial,
        .object_kind = .network_namespace,
        .verb = .connect,
        .result = .denied,
        .charge_kind = .none,
        .object_key = audit_envelope.ObjectKey.empty(),
    };
}

fn typedTestAttribution() Attribution {
    return .{
        .actor = processPrincipal(0x123),
        .owner = uidPrincipal(7),
        .authority = permissionWordAuthority(3),
    };
}

fn expectExactPlaneRecord(plane: audit_envelope.Plane, index: usize, expected: audit_envelope.Record) !void {
    var entries: [8]Entry = undefined;
    const read_result = readPlaneSince(plane, 0, &entries);
    try std.testing.expect(read_result.complete);
    try std.testing.expect(index < read_result.count);

    const actual = try audit_envelope.decode(&entries[index].payload);
    var want = expected;
    want.sequence = actual.sequence;
    want.timestamp_ns = actual.timestamp_ns;

    var want_bytes: [record_bytes]u8 = undefined;
    var actual_bytes: [record_bytes]u8 = undefined;
    try audit_envelope.encode(want, &want_bytes);
    try audit_envelope.encode(actual, &actual_bytes);
    try std.testing.expectEqualSlices(u8, want_bytes[0..], actual_bytes[0..]);
    try std.testing.expectEqualSlices(u8, want_bytes[0..], entries[index].payload[0..]);
}

fn typedRecordBase() audit_envelope.Record {
    const attribution = typedTestAttribution();
    return .{
        .sequence = 0,
        .timestamp_ns = 0,
        .actor = attribution.actor,
        .owner = attribution.owner,
        .authority = attribution.authority,
        .object_generation = 0,
        .charge_delta = 0,
        .coalesce_count = 1,
        .plane = .denial,
        .object_kind = .machine,
        .verb = .open,
        .result = .allowed,
        .charge_kind = .none,
        .flags = 0,
        .object_key = audit_envelope.ObjectKey.empty(),
    };
}

fn expectPlaneEmpty(plane: audit_envelope.Plane) !void {
    var entries: [1]Entry = undefined;
    try std.testing.expectEqual(@as(usize, 0), readPlaneSince(plane, 0, &entries).count);
}

fn expectNoJournalWrite() !void {
    const account = accounting();
    try std.testing.expectEqual(@as(u64, 0), account.writer.calls);
    try std.testing.expectEqual(@as(u64, 0), account.newest_sequence);
    for (0..plane_count) |index| try expectPlaneEmpty(@fromBackingInt(@intCast(index)));
}

test "audit_journal: typed file create helper emits exact durable encoding and generation round trip" {
    init();
    installTestClock();
    defer removeTestClock();

    const identity: FileIdentity = .{
        .filesystem = 0x0102_0304_0506_0708,
        .inode = 0x1112_1314_1516_1718,
        .generation = 0x2122_2324_2526_2728,
    };
    const sequence = try writeFileCreate(typedTestAttribution(), identity, .{ .kind = .objects, .delta = 1 });
    try std.testing.expectEqual(@as(u64, 1), sequence);

    var expected = typedRecordBase();
    expected.plane = .durable;
    expected.object_kind = .file;
    expected.verb = .create;
    expected.object_generation = identity.generation;
    expected.charge_kind = .objects;
    expected.charge_delta = 1;
    expected.object_key = audit_envelope.ObjectKey.file(identity.filesystem, identity.inode);
    try expectExactPlaneRecord(.durable, 0, expected);
}

test "audit_journal: typed settings commit helper emits exact key bytes and generation round trip" {
    init();
    installTestClock();
    defer removeTestClock();

    const key = "display.scale";
    const generation = 0x3132_3334_3536_3738;
    const sequence = try writeSettingsCommit(typedTestAttribution(), key, generation, .{ .kind = .bytes, .delta = key.len });
    try std.testing.expectEqual(@as(u64, 1), sequence);

    var expected = typedRecordBase();
    expected.plane = .durable;
    expected.object_kind = .settings_key;
    expected.verb = .commit;
    expected.object_generation = generation;
    expected.charge_kind = .bytes;
    expected.charge_delta = key.len;
    expected.object_key = try audit_envelope.ObjectKey.fromBytes(key);
    try expectExactPlaneRecord(.durable, 0, expected);
}

fn mintTestSocketHandles(core: *socket_core.Core) !struct { listener: u64, connection: u64 } {
    core.* = .{};
    core.next_generation = 0x0012_3456_789a_bcde;
    const listener = try core.listen(7, socket_core.ep4(.{ 10, 0, 0, 1 }, 8090), 0);
    const connection = try core.open(7, socket_core.ep4(.{ 10, 0, 0, 1 }, 8091), socket_core.ep4(.{ 10, 0, 0, 2 }, 9000), .{ 2, 0, 0, 0, 0, 2 }, 0, 700);
    return .{ .listener = listener.value, .connection = connection.value };
}

test "audit_journal: typed socket helper keys real core handles by their full little-endian value" {
    init();
    installTestClock();
    defer removeTestClock();

    var core: socket_core.Core = undefined;
    const handles = try mintTestSocketHandles(&core);
    try std.testing.expectEqual(@as(u64, 0x0123_4567_89ab_cde0), handles.listener);
    try std.testing.expectEqual(@as(u64, 0x0123_4567_89ab_cdf4), handles.connection);

    try std.testing.expectEqual(@as(u64, 1), try writeSocketTransition(typedTestAttribution(), handles.listener, .listen, .allowed, .{ .kind = .objects, .delta = 1 }));
    try std.testing.expectEqual(@as(u64, 2), try writeSocketTransition(typedTestAttribution(), handles.connection, .accept, .allowed, .{ .kind = .objects, .delta = 1 }));

    const listener_key = [_]u8{ 0xe0, 0xcd, 0xab, 0x89, 0x67, 0x45, 0x23, 0x01 };
    const connection_key = [_]u8{ 0xf4, 0xcd, 0xab, 0x89, 0x67, 0x45, 0x23, 0x01 };

    var expected = typedRecordBase();
    expected.plane = .lifecycle;
    expected.object_kind = .socket;
    expected.verb = .listen;
    expected.object_generation = 0x0012_3456_789a_bcde;
    expected.charge_kind = .objects;
    expected.charge_delta = 1;
    expected.object_key = try audit_envelope.ObjectKey.fromBytes(&listener_key);
    try expectExactPlaneRecord(.lifecycle, 0, expected);

    expected.verb = .accept;
    expected.object_generation = 0x0012_3456_789a_bcdf;
    expected.object_key = try audit_envelope.ObjectKey.fromBytes(&connection_key);
    try expectExactPlaneRecord(.lifecycle, 1, expected);

    var entries: [2]Entry = undefined;
    _ = readPlaneSince(.lifecycle, 0, &entries);
    try std.testing.expectEqualSlices(u8, &listener_key, entries[0].payload[audit_envelope.object_key_offset..][0..8]);
    try std.testing.expectEqualSlices(u8, &connection_key, entries[1].payload[audit_envelope.object_key_offset..][0..8]);
}

test "audit_journal: typed socket helper refuses verb and slot pairs the core cannot mint" {
    init();
    installTestClock();
    defer removeTestClock();

    var core: socket_core.Core = undefined;
    const handles = try mintTestSocketHandles(&core);
    const attribution = typedTestAttribution();
    const charge: Charge = .{ .kind = .objects, .delta = 1 };

    try std.testing.expectError(error.InvalidEnvelope, writeSocketTransition(attribution, handles.listener, .accept, .allowed, charge));
    try std.testing.expectError(error.InvalidEnvelope, writeSocketTransition(attribution, handles.listener, .connect, .allowed, charge));
    try std.testing.expectError(error.InvalidEnvelope, writeSocketTransition(attribution, handles.connection, .bind, .allowed, charge));
    try std.testing.expectError(error.InvalidEnvelope, writeSocketTransition(attribution, handles.connection, .listen, .allowed, charge));

    try std.testing.expect(socket_core.dns_slot >= socket_core.conn_slot_base + socket_core.conn_limit and socket_core.dns_slot <= socket_core.slot_mask);
    const generation_bits = handles.connection & ~socket_core.slot_mask;
    var slot: u64 = socket_core.conn_slot_base + socket_core.conn_limit;
    while (slot <= socket_core.slot_mask) : (slot += 1) {
        for ([_]SocketTransitionVerb{ .bind, .listen, .connect, .accept, .close }) |verb| {
            try std.testing.expectError(error.InvalidEnvelope, writeSocketTransition(attribution, generation_bits | slot, verb, .allowed, charge));
        }
    }
    try std.testing.expectError(error.InvalidEnvelope, writeSocketTransition(attribution, socket_core.conn_slot_base, .close, .allowed, charge));

    try std.testing.expectError(error.InvalidEnvelope, writeSocketTransition(attribution, handles.connection, .accept, .failed, charge));
    try std.testing.expectError(error.InvalidEnvelope, writeSocketTransition(attribution, handles.connection, .close, .failed, charge));
    try std.testing.expectError(error.InvalidEnvelope, writeSocketTransition(attribution, handles.connection, .accept, .denied, charge));
    try std.testing.expectError(error.InvalidEnvelope, writeSocketTransition(attribution, handles.listener, .listen, .denied, charge));
    try std.testing.expectError(error.InvalidEnvelope, writeSocketTransition(attribution, handles.connection, .connect, .denied, charge));

    try expectNoJournalWrite();
}

test "audit_journal: typed grant and measured-exec helpers emit exact authority encodings" {
    init();
    installTestClock();
    defer removeTestClock();

    try std.testing.expectEqual(@as(u64, 1), try writeGrantRowDecision(typedTestAttribution(), .grant, .allowed, .{ .kind = .events, .delta = 1 }));
    try std.testing.expectEqual(@as(u64, 2), try writeGrantRowDecision(typedTestAttribution(), .revoke, .failed, .{ .kind = .events, .delta = 1 }));

    var digest: [audit_envelope.key_bytes]u8 = undefined;
    for (&digest, 0..) |*byte, index| byte.* = @intCast(index);
    try std.testing.expectEqual(@as(u64, 3), try writeMeasuredExecImage(typedTestAttribution(), &digest, .measure, .allowed, .{ .kind = .cpu_nanoseconds, .delta = 99 }));
    try std.testing.expectEqual(@as(u64, 4), try writeMeasuredExecImage(typedTestAttribution(), &digest, .execute, .allowed, .{ .kind = .cpu_nanoseconds, .delta = 1234 }));

    var grant_expected = typedRecordBase();
    grant_expected.plane = .authority;
    grant_expected.object_kind = .machine;
    grant_expected.verb = .grant;
    grant_expected.charge_kind = .events;
    grant_expected.charge_delta = 1;
    try expectExactPlaneRecord(.authority, 0, grant_expected);
    grant_expected.verb = .revoke;
    grant_expected.result = .failed;
    try expectExactPlaneRecord(.authority, 1, grant_expected);

    var exec_expected = typedRecordBase();
    exec_expected.plane = .authority;
    exec_expected.object_kind = .content;
    exec_expected.verb = .measure;
    exec_expected.charge_kind = .cpu_nanoseconds;
    exec_expected.charge_delta = 99;
    exec_expected.object_key = audit_envelope.ObjectKey.digest(&digest);
    try expectExactPlaneRecord(.authority, 2, exec_expected);
    exec_expected.verb = .execute;
    exec_expected.charge_delta = 1234;
    try expectExactPlaneRecord(.authority, 3, exec_expected);
    try expectPlaneEmpty(.denial);
}

test "audit_journal: typed denials route to the denial plane keeping their verb and proven object" {
    init();
    installTestClock();
    defer removeTestClock();

    var core: socket_core.Core = undefined;
    const handles = try mintTestSocketHandles(&core);
    var digest: [audit_envelope.key_bytes]u8 = undefined;
    for (&digest, 0..) |*byte, index| byte.* = @intCast(0x80 + index);

    try std.testing.expectEqual(@as(u64, 1), try writeGrantRowDecision(typedTestAttribution(), .revoke, .denied, .{ .kind = .events, .delta = 1 }));
    try std.testing.expectEqual(@as(u64, 2), try writeMeasuredExecImage(typedTestAttribution(), &digest, .execute, .denied, .{ .kind = .events, .delta = 1 }));
    try std.testing.expectEqual(@as(u64, 3), try writeSocketTransition(typedTestAttribution(), handles.connection, .close, .denied, .{ .kind = .events, .delta = 1 }));

    var expected = typedRecordBase();
    expected.plane = .denial;
    expected.result = .denied;
    expected.charge_kind = .events;
    expected.charge_delta = 1;
    expected.object_kind = .machine;
    expected.verb = .revoke;
    try expectExactPlaneRecord(.denial, 0, expected);

    expected.object_kind = .content;
    expected.verb = .execute;
    expected.object_key = audit_envelope.ObjectKey.digest(&digest);
    try expectExactPlaneRecord(.denial, 1, expected);

    expected.object_kind = .socket;
    expected.verb = .close;
    expected.object_generation = 0x0012_3456_789a_bcdf;
    expected.object_key = try audit_envelope.ObjectKey.fromBytes(&[_]u8{ 0xf4, 0xcd, 0xab, 0x89, 0x67, 0x45, 0x23, 0x01 });
    try expectExactPlaneRecord(.denial, 2, expected);

    try expectPlaneEmpty(.authority);
    try expectPlaneEmpty(.lifecycle);
}

test "audit_journal: an allowed grant survives an identical typed denial flood" {
    init();
    installTestClock();
    defer removeTestClock();

    const attribution = typedTestAttribution();
    const charge: Charge = .{ .kind = .events, .delta = 1 };
    const allowed_sequence = try writeGrantRowDecision(attribution, .grant, .allowed, charge);
    try std.testing.expectEqual(@as(u64, 1), allowed_sequence);

    var suppressed: u64 = 0;
    for (0..records_per_plane) |_| {
        if (writeGrantRowDecision(attribution, .grant, .denied, charge)) |sequence| {
            try std.testing.expectEqual(@as(u64, 2), sequence);
        } else |err| {
            try std.testing.expectEqual(error.Suppressed, err);
            suppressed += 1;
        }
    }

    var allowed = typedRecordBase();
    allowed.plane = .authority;
    allowed.object_kind = .machine;
    allowed.verb = .grant;
    allowed.charge_kind = .events;
    allowed.charge_delta = 1;
    try expectExactPlaneRecord(.authority, 0, allowed);

    var summary = allowed;
    summary.plane = .denial;
    summary.result = .denied;
    summary.coalesce_count = audit_policy.denial_series_input_budget;
    summary.charge_delta = @intCast(audit_policy.denial_series_input_budget);
    try expectExactPlaneRecord(.denial, 0, summary);

    const authority_index: usize = @intCast(@backingInt(audit_envelope.Plane.authority));
    const denial_index: usize = @intCast(@backingInt(audit_envelope.Plane.denial));
    const account = accounting();
    try std.testing.expectEqual(@as(u64, 2), account.newest_sequence);
    try std.testing.expectEqual(@as(u64, records_per_plane) - audit_policy.denial_series_input_budget, suppressed);
    try std.testing.expectEqual(@as(u64, 1), account.planes[authority_index].written);
    try std.testing.expectEqual(@as(u64, 0), account.planes[authority_index].overwritten);
    try std.testing.expectEqual(@as(usize, 1), account.planes[authority_index].retained);
    try std.testing.expectEqual(@as(u64, 1), account.planes[denial_index].written);
    try std.testing.expectEqual(audit_policy.denial_series_input_budget - 1, account.planes[denial_index].coalesced);
    try std.testing.expectEqual(suppressed, account.planes[denial_index].suppressed);
    try std.testing.expectEqual(@as(u64, 0), account.planes[denial_index].overwritten);
}

test "audit_journal: absent exec measurement writes no record for any decision" {
    init();
    installTestClock();
    defer removeTestClock();

    const attribution = typedTestAttribution();
    const charge: Charge = .{ .kind = .events, .delta = 1 };
    const sentinel: [audit_envelope.key_bytes]u8 = @splat(0);
    for ([_]ExecImageVerb{ .measure, .execute }) |verb| {
        for ([_]audit_envelope.Result{ .allowed, .denied, .failed }) |result| {
            try std.testing.expectError(error.InvalidEnvelope, writeMeasuredExecImage(attribution, null, verb, result, charge));
            try std.testing.expectError(error.InvalidEnvelope, writeMeasuredExecImage(attribution, &sentinel, verb, result, charge));
        }
    }
    try expectNoJournalWrite();
}

test "audit_journal: the writer core refuses a denied outcome outside the denial plane" {
    init();
    installTestClock();
    defer removeTestClock();

    for ([_]audit_envelope.Plane{ .authority, .lifecycle, .durable, .input_window }) |plane| {
        var input = denialInput();
        input.plane = plane;
        try std.testing.expectError(error.InvalidEnvelope, writeOverwrite(input));
        try expectPlaneEmpty(plane);
    }
    const account = accounting();
    try std.testing.expectEqual(@as(u64, 0), account.newest_sequence);
    try std.testing.expectEqual(@as(u64, 4), account.writer.encode_refused);
    try std.testing.expectEqual(@as(u64, 0), account.writer.accepted);
    try std.testing.expectEqual(@as(u64, 1), try writeOverwrite(denialInput()));
}

test "audit_journal: self-cost harness smoke-runs against an isolated fixture" {
    installTestClock();
    defer removeTestClock();

    const report = try measureSelfCost();
    try std.testing.expect(report.write_mean_ns > 0);
    try std.testing.expect(report.write_p95_ns > 0);
    try std.testing.expect(report.write_max_ns >= report.write_p95_ns);
}

test "audit_journal: typed lane helpers reject malformed object identity before writing" {
    init();
    installTestClock();
    defer removeTestClock();

    const attribution = typedTestAttribution();
    try std.testing.expectError(error.InvalidEnvelope, writeFileCreate(attribution, .{ .filesystem = 0, .inode = 1, .generation = 1 }, .{ .kind = .objects, .delta = 1 }));
    try std.testing.expectError(error.InvalidEnvelope, writeFileCreate(attribution, .{ .filesystem = 1, .inode = 0, .generation = 1 }, .{ .kind = .objects, .delta = 1 }));
    try std.testing.expectError(error.InvalidEnvelope, writeFileCreate(attribution, .{ .filesystem = 1, .inode = 1, .generation = 0 }, .{ .kind = .objects, .delta = 1 }));
    try std.testing.expectError(error.InvalidEnvelope, writeSocketTransition(attribution, 3, .bind, .allowed, .{ .kind = .objects, .delta = 1 }));
    try std.testing.expectError(error.InvalidEnvelope, writeSettingsCommit(attribution, "", 1, .{ .kind = .bytes, .delta = 0 }));
    try std.testing.expectError(error.InvalidEnvelope, writeSettingsCommit(attribution, "display.scale", 0, .{ .kind = .bytes, .delta = 0 }));
    try std.testing.expectError(error.InvalidEnvelope, writeSettingsCommit(attribution, "abcdefghijklmnopqrstuvwxyzabcdefg", 1, .{ .kind = .bytes, .delta = 0 }));
    var digest: [audit_envelope.key_bytes]u8 = @splat(1);
    try std.testing.expectError(error.InvalidEnvelope, writeMeasuredExecImage(attribution, &digest, .measure, .failed, .{ .kind = .events, .delta = 1 }));
    try std.testing.expectError(error.InvalidEnvelope, writeMeasuredExecImage(attribution, &digest, .measure, .denied, .{ .kind = .events, .delta = 1 }));
    try std.testing.expectError(error.InvalidEnvelope, writeMeasuredExecImage(attribution, &digest, .execute, .failed, .{ .kind = .events, .delta = 1 }));
    try expectNoJournalWrite();
}

test "audit_policy: coverage truth table accepts exactly the named lane triples and rejects the input hot path" {
    const Case = struct {
        plane: audit_envelope.Plane,
        object_kind: audit_envelope.ObjectKind,
        verb: audit_envelope.Verb,
        result: audit_envelope.Result,
        covered: bool,
    };
    const cases = [_]Case{
        .{ .plane = .durable, .object_kind = .file, .verb = .create, .result = .allowed, .covered = true },
        .{ .plane = .durable, .object_kind = .settings_key, .verb = .commit, .result = .allowed, .covered = true },
        .{ .plane = .lifecycle, .object_kind = .process, .verb = .create, .result = .allowed, .covered = true },
        .{ .plane = .lifecycle, .object_kind = .process, .verb = .exit, .result = .allowed, .covered = true },
        .{ .plane = .lifecycle, .object_kind = .socket, .verb = .bind, .result = .allowed, .covered = true },
        .{ .plane = .lifecycle, .object_kind = .socket, .verb = .listen, .result = .allowed, .covered = true },
        .{ .plane = .lifecycle, .object_kind = .socket, .verb = .connect, .result = .allowed, .covered = true },
        .{ .plane = .lifecycle, .object_kind = .socket, .verb = .accept, .result = .allowed, .covered = true },
        .{ .plane = .lifecycle, .object_kind = .socket, .verb = .close, .result = .allowed, .covered = true },
        .{ .plane = .authority, .object_kind = .machine, .verb = .grant, .result = .allowed, .covered = true },
        .{ .plane = .authority, .object_kind = .machine, .verb = .revoke, .result = .allowed, .covered = true },
        .{ .plane = .authority, .object_kind = .machine, .verb = .grant, .result = .failed, .covered = true },
        .{ .plane = .authority, .object_kind = .content, .verb = .measure, .result = .allowed, .covered = true },
        .{ .plane = .authority, .object_kind = .content, .verb = .execute, .result = .allowed, .covered = true },
        .{ .plane = .denial, .object_kind = .network_namespace, .verb = .connect, .result = .denied, .covered = true },
        .{ .plane = .denial, .object_kind = .file, .verb = .open, .result = .denied, .covered = true },
        .{ .plane = .denial, .object_kind = .machine, .verb = .revoke, .result = .denied, .covered = true },
        .{ .plane = .denial, .object_kind = .content, .verb = .execute, .result = .denied, .covered = true },
        .{ .plane = .denial, .object_kind = .socket, .verb = .close, .result = .denied, .covered = true },
        .{ .plane = .authority, .object_kind = .machine, .verb = .revoke, .result = .denied, .covered = false },
        .{ .plane = .authority, .object_kind = .content, .verb = .execute, .result = .denied, .covered = false },
        .{ .plane = .lifecycle, .object_kind = .socket, .verb = .close, .result = .denied, .covered = false },
        .{ .plane = .lifecycle, .object_kind = .process, .verb = .create, .result = .denied, .covered = false },
        .{ .plane = .lifecycle, .object_kind = .process, .verb = .exit, .result = .denied, .covered = false },
        .{ .plane = .lifecycle, .object_kind = .process, .verb = .create, .result = .failed, .covered = false },
        .{ .plane = .lifecycle, .object_kind = .process, .verb = .exit, .result = .failed, .covered = false },
        .{ .plane = .durable, .object_kind = .file, .verb = .create, .result = .denied, .covered = false },
        .{ .plane = .durable, .object_kind = .file, .verb = .destroy, .result = .allowed, .covered = false },
        .{ .plane = .durable, .object_kind = .file, .verb = .rename, .result = .allowed, .covered = false },
        .{ .plane = .durable, .object_kind = .file, .verb = .create, .result = .failed, .covered = false },
        .{ .plane = .lifecycle, .object_kind = .socket, .verb = .accept, .result = .failed, .covered = false },
        .{ .plane = .authority, .object_kind = .content, .verb = .measure, .result = .failed, .covered = false },
        .{ .plane = .authority, .object_kind = .content, .verb = .execute, .result = .failed, .covered = false },
        .{ .plane = .durable, .object_kind = .file, .verb = .commit, .result = .allowed, .covered = false },
        .{ .plane = .durable, .object_kind = .file, .verb = .open, .result = .allowed, .covered = false },
        .{ .plane = .durable, .object_kind = .settings_key, .verb = .create, .result = .allowed, .covered = false },
        .{ .plane = .durable, .object_kind = .socket, .verb = .bind, .result = .allowed, .covered = false },
        .{ .plane = .lifecycle, .object_kind = .file, .verb = .create, .result = .allowed, .covered = false },
        .{ .plane = .lifecycle, .object_kind = .socket, .verb = .route, .result = .allowed, .covered = false },
        .{ .plane = .lifecycle, .object_kind = .window, .verb = .create, .result = .allowed, .covered = false },
        .{ .plane = .authority, .object_kind = .machine, .verb = .execute, .result = .allowed, .covered = false },
        .{ .plane = .authority, .object_kind = .machine, .verb = .authorize, .result = .allowed, .covered = false },
        .{ .plane = .authority, .object_kind = .content, .verb = .grant, .result = .allowed, .covered = false },
        .{ .plane = .authority, .object_kind = .process, .verb = .grant, .result = .allowed, .covered = false },
        .{ .plane = .authority, .object_kind = .process, .verb = .authorize, .result = .allowed, .covered = false },
        .{ .plane = .lifecycle, .object_kind = .machine, .verb = .start, .result = .allowed, .covered = false },
        .{ .plane = .denial, .object_kind = .file, .verb = .open, .result = .allowed, .covered = false },
        .{ .plane = .input_window, .object_kind = .window, .verb = .route, .result = .allowed, .covered = false },
    };
    for (cases) |case| {
        try std.testing.expectEqual(case.covered, audit_policy.coversEvent(case.plane, case.object_kind, case.verb, case.result));
    }
}

test "audit_journal: global sequence and monotonic timestamps order records across planes" {
    init();
    installTestClock();
    defer removeTestClock();

    var authority_input = lifecycleInput(7);
    authority_input.plane = .authority;
    authority_input.verb = .authorize;
    const first = try writeOverwrite(authority_input);
    const second = try writeOverwrite(lifecycleInput(8));
    try std.testing.expectEqual(@as(u64, 1), first);
    try std.testing.expectEqual(@as(u64, 2), second);

    var authority_entries: [1]Entry = undefined;
    var lifecycle_entries: [1]Entry = undefined;
    const authority_read = readPlaneSince(.authority, 0, &authority_entries);
    const lifecycle_read = readPlaneSince(.lifecycle, 0, &lifecycle_entries);
    try std.testing.expect(authority_read.complete);
    try std.testing.expect(lifecycle_read.complete);
    try std.testing.expectEqual(@as(usize, 1), authority_read.count);
    try std.testing.expectEqual(@as(usize, 1), lifecycle_read.count);
    try std.testing.expectEqual(@as(u64, 1), authority_entries[0].sequence);
    try std.testing.expectEqual(@as(u64, 1), lifecycle_entries[0].sequence);

    const authority_record = try audit_envelope.decode(&authority_entries[0].payload);
    const lifecycle_record = try audit_envelope.decode(&lifecycle_entries[0].payload);
    try std.testing.expectEqual(first, authority_record.sequence);
    try std.testing.expectEqual(second, lifecycle_record.sequence);
    try std.testing.expect(authority_record.timestamp_ns <= lifecycle_record.timestamp_ns);

    const account = accounting();
    try std.testing.expectEqual(@as(u64, 2), account.newest_sequence);
    try std.testing.expectEqual(@as(u64, 2), account.writer.calls);
    try std.testing.expectEqual(@as(u64, 2), account.writer.accepted);
    try std.testing.expectEqual(@as(u64, 0), account.writer.encode_refused);
}

test "audit_journal: identical denial flood coalesces in place without consuming sequences" {
    init();
    installTestClock();
    defer removeTestClock();

    var input = denialInput();
    input.charge_kind = .events;
    input.charge_delta = 2;
    const first = try writeOverwrite(input);
    try std.testing.expectEqual(@as(u64, 1), first);

    var initial_entries: [1]Entry = undefined;
    _ = readPlaneSince(.denial, 0, &initial_entries);
    const initial_record = try audit_envelope.decode(&initial_entries[0].payload);
    const first_timestamp = initial_record.timestamp_ns;

    var i: u64 = 1;
    while (i < audit_policy.denial_series_input_budget) : (i += 1) {
        try std.testing.expectEqual(first, try writeOverwrite(input));
    }

    var entries: [1]Entry = undefined;
    const read = readPlaneSince(.denial, 0, &entries);
    try std.testing.expect(read.complete);
    try std.testing.expectEqual(@as(usize, 1), read.count);
    const record = try audit_envelope.decode(&entries[0].payload);
    try std.testing.expectEqual(first, record.sequence);
    try std.testing.expectEqual(first_timestamp, record.timestamp_ns);
    try std.testing.expectEqual(audit_policy.denial_series_input_budget, record.coalesce_count);
    try std.testing.expectEqual(@as(i64, 2 * @as(i64, @intCast(audit_policy.denial_series_input_budget))), record.charge_delta);

    const denial_index: usize = @intCast(@backingInt(audit_envelope.Plane.denial));
    const account = accounting();
    try std.testing.expectEqual(@as(u64, 1), account.newest_sequence);
    try std.testing.expectEqual(audit_policy.denial_series_input_budget, account.writer.calls);
    try std.testing.expectEqual(audit_policy.denial_series_input_budget, account.writer.accepted);
    try std.testing.expectEqual(@as(u64, 1), account.planes[denial_index].written);
    try std.testing.expectEqual(audit_policy.denial_series_input_budget - 1, account.planes[denial_index].coalesced);
    try std.testing.expectEqual(@as(u64, 0), account.planes[denial_index].suppressed);
    try std.testing.expectEqual(@as(u64, 0), account.planes[denial_index].overwritten);

    const lifecycle_sequence = try writeOverwrite(lifecycleInput(44));
    try std.testing.expectEqual(@as(u64, 2), lifecycle_sequence);
}

test "audit_journal: denial inputs past the series budget suppress without consuming sequence" {
    init();

    const first = try writeOverwrite(denialInput());
    var i: u64 = 1;
    while (i < audit_policy.denial_series_input_budget) : (i += 1) {
        _ = try writeOverwrite(denialInput());
    }

    var extra: usize = 0;
    while (extra < 3) : (extra += 1) {
        try std.testing.expectError(error.Suppressed, writeOverwrite(denialInput()));
    }

    var distinct = denialInput();
    distinct.authority = permissionWordAuthority(8);
    const second = try writeOverwrite(distinct);
    try std.testing.expectEqual(first + 1, second);
    try std.testing.expectEqual(@as(u64, 2), second);

    var entries: [2]Entry = undefined;
    const read = readPlaneSince(.denial, 0, &entries);
    try std.testing.expect(read.complete);
    try std.testing.expectEqual(@as(usize, 2), read.count);
    const summary = try audit_envelope.decode(&entries[0].payload);
    const distinct_record = try audit_envelope.decode(&entries[1].payload);
    try std.testing.expectEqual(@as(u64, 1), summary.sequence);
    try std.testing.expectEqual(audit_policy.denial_series_input_budget, summary.coalesce_count);
    try std.testing.expectEqual(@as(u64, 2), distinct_record.sequence);
    try std.testing.expectEqual(@as(u64, 1), distinct_record.coalesce_count);

    const denial_index: usize = @intCast(@backingInt(audit_envelope.Plane.denial));
    const account = accounting();
    try std.testing.expectEqual(@as(u64, 2), account.newest_sequence);
    try std.testing.expectEqual(audit_policy.denial_series_input_budget + 4, account.writer.calls);
    try std.testing.expectEqual(audit_policy.denial_series_input_budget + 1, account.writer.accepted);
    try std.testing.expectEqual(@as(u64, 2), account.planes[denial_index].written);
    try std.testing.expectEqual(audit_policy.denial_series_input_budget - 1, account.planes[denial_index].coalesced);
    try std.testing.expectEqual(@as(u64, 3), account.planes[denial_index].suppressed);
}

test "audit_journal: aggregate overflow starts a disjoint denial summary rather than wrapping" {
    init();

    var input = denialInput();
    input.charge_kind = .events;
    input.charge_delta = std.math.maxInt(i64);
    const first = try writeOverwrite(input);
    const second = try writeOverwrite(input);
    try std.testing.expectEqual(first + 1, second);

    var entries: [2]Entry = undefined;
    const read = readPlaneSince(.denial, 0, &entries);
    try std.testing.expectEqual(@as(usize, 2), read.count);
    for (entries) |entry| {
        const record = try audit_envelope.decode(&entry.payload);
        try std.testing.expectEqual(@as(u64, 1), record.coalesce_count);
        try std.testing.expectEqual(std.math.maxInt(i64), record.charge_delta);
    }

    const denial_index: usize = @intCast(@backingInt(audit_envelope.Plane.denial));
    const account = accounting();
    try std.testing.expectEqual(@as(u64, 2), account.planes[denial_index].written);
    try std.testing.expectEqual(@as(u64, 0), account.planes[denial_index].coalesced);
}

test "audit_journal: plane overwrite loss cannot evict another plane's records" {
    init();
    var i: usize = 0;
    while (i < records_per_plane + 1) : (i += 1) {
        var input = denialInput();
        input.authority = permissionWordAuthority(@intCast(i + 1));
        _ = try writeOverwrite(input);
    }
    const lifecycle_sequence = try writeOverwrite(lifecycleInput(99));

    var lifecycle_entries: [1]Entry = undefined;
    const lifecycle_read = readPlaneSince(.lifecycle, 0, &lifecycle_entries);
    try std.testing.expect(lifecycle_read.complete);
    try std.testing.expectEqual(@as(usize, 1), lifecycle_read.count);
    const lifecycle_record = try audit_envelope.decode(&lifecycle_entries[0].payload);
    try std.testing.expectEqual(lifecycle_sequence, lifecycle_record.sequence);
    try std.testing.expectEqual(@as(u64, records_per_plane + 2), lifecycle_record.sequence);

    var denial_entries: [records_per_plane]Entry = undefined;
    const denial_read = readPlaneSince(.denial, 0, &denial_entries);
    try std.testing.expect(denial_read.complete);
    try std.testing.expectEqual(@as(usize, records_per_plane), denial_read.count);
    try std.testing.expectEqual(@as(u64, 1), denial_read.missed);
    const first_denial = try audit_envelope.decode(&denial_entries[0].payload);
    const last_denial = try audit_envelope.decode(&denial_entries[records_per_plane - 1].payload);
    try std.testing.expectEqual(@as(u64, 2), first_denial.sequence);
    try std.testing.expectEqual(@as(u64, records_per_plane + 1), last_denial.sequence);

    const account = accounting();
    try std.testing.expectEqual(@as(u64, records_per_plane + 1), account.planes[@intCast(@backingInt(audit_envelope.Plane.denial))].written);
    try std.testing.expectEqual(@as(u64, 1), account.planes[@intCast(@backingInt(audit_envelope.Plane.denial))].overwritten);
    try std.testing.expectEqual(@as(u64, 1), account.planes[@intCast(@backingInt(audit_envelope.Plane.lifecycle))].written);
    try std.testing.expectEqual(@as(u64, 0), account.planes[@intCast(@backingInt(audit_envelope.Plane.lifecycle))].overwritten);
}

test "audit_journal: process lifecycle records use the exact fixed-size envelope layout" {
    init();
    installTestClock();
    defer removeTestClock();

    const create_sequence = try writeProcessCreate(3, 0x1234);
    const exit_sequence = try writeProcessExit(3, 0x1234);
    try std.testing.expectEqual(create_sequence + 1, exit_sequence);

    var entries: [2]Entry = undefined;
    const read = readPlaneSince(.lifecycle, 0, &entries);
    try std.testing.expect(read.complete);
    try std.testing.expectEqual(@as(usize, 2), read.count);

    const create_record = try audit_envelope.decode(&entries[0].payload);
    try std.testing.expectEqual(create_sequence, create_record.sequence);
    try std.testing.expectEqual(kernelPrincipal(), create_record.actor);
    try std.testing.expectEqual(processPrincipal(0x1234), create_record.owner);
    try std.testing.expectEqual(kernelInvariantAuthority(.process_lifecycle), create_record.authority);
    try std.testing.expectEqual(@as(u64, 0x1234), create_record.object_generation);
    try std.testing.expectEqual(@as(i64, 1), create_record.charge_delta);
    try std.testing.expectEqual(@as(u64, 1), create_record.coalesce_count);
    try std.testing.expectEqual(audit_envelope.Plane.lifecycle, create_record.plane);
    try std.testing.expectEqual(audit_envelope.ObjectKind.process, create_record.object_kind);
    try std.testing.expectEqual(audit_envelope.Verb.create, create_record.verb);
    try std.testing.expectEqual(audit_envelope.Result.allowed, create_record.result);
    try std.testing.expectEqual(audit_envelope.ChargeKind.objects, create_record.charge_kind);
    try std.testing.expectEqual(@as(u8, 8), create_record.object_key.len);
    try std.testing.expectEqual(@as(u64, 3), std.mem.readInt(u64, entries[0].payload[audit_envelope.object_key_offset..][0..8], .little));
    for (entries[0].payload[audit_envelope.object_key_offset + 8 .. audit_envelope.object_key_offset + audit_envelope.key_bytes]) |b| {
        try std.testing.expectEqual(@as(u8, 0), b);
    }

    const exit_record = try audit_envelope.decode(&entries[1].payload);
    try std.testing.expectEqual(exit_sequence, exit_record.sequence);
    try std.testing.expectEqual(audit_envelope.Verb.exit, exit_record.verb);
    try std.testing.expectEqual(@as(i64, -1), exit_record.charge_delta);
    try std.testing.expectEqual(processPrincipal(0x1234), exit_record.actor);
    try std.testing.expectEqual(create_record.owner, exit_record.owner);
    try std.testing.expectEqual(create_record.object_generation, exit_record.object_generation);
    try std.testing.expect(create_record.timestamp_ns <= exit_record.timestamp_ns);

    try std.testing.expectEqual(@as(usize, record_bytes), entries[0].payload.len);
    try std.testing.expectEqual(create_sequence, std.mem.readInt(u64, entries[0].payload[audit_envelope.sequence_offset..][0..8], .little));
    try std.testing.expectEqual(processPrincipal(0x1234), std.mem.readInt(u64, entries[0].payload[audit_envelope.owner_offset..][0..8], .little));
    try std.testing.expectEqual(@as(u64, 1), std.mem.readInt(u64, entries[0].payload[audit_envelope.coalesce_count_offset..][0..8], .little));
}

test "audit_journal: invalid input and sequence exhaustion are refused with measured writer cost" {
    init();
    installTestClock();
    defer removeTestClock();

    var invalid = lifecycleInput(1);
    invalid.object_key.len = audit_envelope.key_bytes + 1;
    try std.testing.expectError(error.InvalidEnvelope, writeOverwrite(invalid));

    next_sequence = std.math.maxInt(u64);
    try std.testing.expectError(error.SequenceExhausted, writeOverwrite(lifecycleInput(1)));

    const account = accounting();
    try std.testing.expectEqual(@as(u64, 2), account.writer.calls);
    try std.testing.expectEqual(@as(u64, 0), account.writer.accepted);
    try std.testing.expectEqual(@as(u64, 1), account.writer.encode_refused);
    try std.testing.expectEqual(@as(u64, 1), account.writer.sequence_exhausted);
    // The injected clock advances 25 ns at every read. Encode refusal reads
    // entry, timestamp, and cost sample; sequence exhaustion skips timestamp.
    try std.testing.expectEqual(@as(u64, 50), account.writer.cost_ns_max);
    try std.testing.expectEqual(@as(u64, 75), account.writer.cost_ns_total);
}

test "audit_journal: typed principal and authority helpers preserve the frozen kind split" {
    try std.testing.expectEqual(audit_envelope.PrincipalKind.kernel, audit_envelope.principalKind(kernelPrincipal()).?);
    try std.testing.expectEqual(@as(u56, 0), audit_envelope.principalId(kernelPrincipal()));
    try std.testing.expectEqual(audit_envelope.PrincipalKind.process, audit_envelope.principalKind(processPrincipal(0xabc)).?);
    try std.testing.expectEqual(@as(u56, 0xabc), audit_envelope.principalId(processPrincipal(0xabc)));
    try std.testing.expectEqual(audit_envelope.AuthorityKind.kernel_invariant, audit_envelope.authorityKind(kernelInvariantAuthority(.process_lifecycle)).?);
    try std.testing.expectEqual(@as(u56, 1), audit_envelope.authorityId(kernelInvariantAuthority(.process_lifecycle)));
    try std.testing.expectEqual(audit_envelope.AuthorityKind.permission_word, audit_envelope.authorityKind(permissionWordAuthority(9)).?);
    try std.testing.expectEqual(@as(u56, 9), audit_envelope.authorityId(permissionWordAuthority(9)));
}
