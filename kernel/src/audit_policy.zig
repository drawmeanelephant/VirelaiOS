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

/// The conservative event-coverage predicate for hot-path non-event filtering.
/// The current audited lanes are process lifecycle create/exit, authority
/// authorize/grant/revoke transitions, and denied denial-plane outcomes. An
/// allowed input/window route is the representative non-event: filtering it
/// must never write a journal record.
pub fn coversEvent(
    plane: audit_envelope.Plane,
    object_kind: audit_envelope.ObjectKind,
    verb: audit_envelope.Verb,
    result: audit_envelope.Result,
) bool {
    return switch (plane) {
        .authority => verb == .authorize or verb == .grant or verb == .revoke,
        .denial => result == .denied,
        .lifecycle => object_kind == .process and (verb == .create or verb == .exit),
        .durable, .input_window => false,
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
