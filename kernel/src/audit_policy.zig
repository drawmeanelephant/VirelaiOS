//! ADR 0062 D5 writer policy for the denial plane.
//!
//! The envelope owns canonical identity and aggregate arithmetic; this module
//! owns the bounded loss decision. One identical denial series may represent at
//! most `denial_series_input_budget` inputs in its retained summary. Inputs past
//! that budget are suppressed explicitly instead of becoming one new ring write
//! per protest. Non-denial planes never use this policy.
//!
//! No allocation, no formatting, no libc, no POSIX.

const audit_envelope = @import("audit_envelope.zig");

/// The maximum number of inputs represented by one identical denial summary.
/// The first input creates the summary; at most budget-1 later inputs coalesce
/// into it, and every later identical input is accounted as suppressed.
pub const denial_series_input_budget: u64 = 64;

pub fn applies(record: *const audit_envelope.Record) bool {
    return record.plane == .denial and record.result == .denied;
}

/// ADR 0062 D4/D5 containment: a denied outcome is admitted only into the
/// denial plane, so denial noise can never overwrite authority/grant,
/// lifecycle, durable, or routing evidence. The journal core enforces this
/// for every writer, not only the typed lane helpers.
pub fn planeAdmits(plane: audit_envelope.Plane, result: audit_envelope.Result) bool {
    return result != .denied or plane == .denial;
}

/// The event-coverage predicate for hot-path non-event filtering. Covered
/// tuples are exactly the lanes named by ADR 0062 D3b: allowed or failed
/// machine grant/revoke and allowed content measure/execute authority
/// decisions, allowed process lifecycle create/exit, allowed socket
/// bind/listen/connect/accept/close, allowed file create, and allowed
/// settings-key commit. The denial plane remains outcome-shaped rather than
/// triple-shaped: a denied outcome is an event there and nowhere else. An
/// allowed input/window route is the representative non-event: filtering it
/// must never write a journal record.
pub fn coversEvent(
    plane: audit_envelope.Plane,
    object_kind: audit_envelope.ObjectKind,
    verb: audit_envelope.Verb,
    result: audit_envelope.Result,
) bool {
    if (!planeAdmits(plane, result)) return false;
    return switch (plane) {
        .authority => switch (object_kind) {
            .machine => verb == .grant or verb == .revoke,
            .content => result == .allowed and (verb == .measure or verb == .execute),
            else => false,
        },
        .denial => result == .denied,
        .lifecycle => switch (object_kind) {
            .process => result == .allowed and (verb == .create or verb == .exit),
            .socket => result == .allowed and (verb == .bind or verb == .listen or verb == .connect or verb == .accept or verb == .close),
            else => false,
        },
        .durable => result == .allowed and switch (object_kind) {
            .file => verb == .create,
            .settings_key => verb == .commit,
            else => false,
        },
        .input_window => false,
    };
}

pub const MatchingDecision = union(enum) {
    /// Merge the input into the retained summary carried by the union payload.
    coalesce: audit_envelope.Record,
    /// The retained summary is at its bounded input budget; lose this input
    /// explicitly through the plane's suppression counter.
    suppress,
    /// Coalescing is not valid (different identity or aggregate overflow), so
    /// the input must be handled as a new record candidate instead.
    write_new,
};

/// Decide one incoming denial against a retained record. The identity check is
/// repeated here rather than trusted to the caller: a policy decision never
/// merges records whose ADR 0062 coalescing identity differs. Aggregate
/// overflow starts a disjoint summary rather than wrapping or approximating.
pub fn decideAgainstRetained(existing: audit_envelope.Record, incoming: audit_envelope.Record) MatchingDecision {
    if (!applies(&existing) or !applies(&incoming)) return .write_new;
    if (!audit_envelope.coalesceIdentityMatches(&existing, &incoming)) return .write_new;
    if (existing.coalesce_count >= denial_series_input_budget) return .suppress;
    const merged = audit_envelope.coalesce(existing, incoming) orelse return .write_new;
    if (merged.coalesce_count > denial_series_input_budget) return .suppress;
    return .{ .coalesce = merged };
}
