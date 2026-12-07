//! VirelaiOS M50 TS5 (issue #1139, ADR 0024 D8/D10): the secret-class store.
//!
//! `SECRETS.TXT` on the host share is the secret-class counterpart of
//! `SETTINGS.TXT`: the SAME bounded key/value engine semantics
//! (`max_key_len` = 32, `max_val_len` = 64, `#v1` header — 64 chars hold a
//! 32-byte key or Ed25519 seed in hex exactly), with `max_secret_entries` =
//! 24 after M223a's measured census and a DISTINCT file. Unlike settings, the FILE itself is secret-class:
//! it is denied through the file ABI and the monitor `vf` seam for every
//! actor (D8), and the ONLY in-guest reader is `sys_secret_get` (slot 70),
//! which returns the calling principal's entries into caller memory.
//!
//! ## Line format
//!
//! One entry per line: `key<TAB>uid<TAB>value[<TAB>apps[<TAB>generation
//! [<TAB>class]]]`; the generation/class trailer is M223a's additive v2
//! metadata and absent from rows using only v1 features. The `uid`
//! scopes each entry to a principal (ADR 0024 D1); `sys_secret_get`
//! returns only the caller's entries (today every EL0 process is
//! `uid_user`; `uid_system` is the kernel's authority and is served to
//! system-principal processes only). Malformed lines are SKIPPED (the file
//! is host-provisioned and the file ABI cannot read it; a bad host line is
//! a provisioning error, not guest reachable). A table at the bounded cap
//! refuses further entries (never eviction).
//!
//! ## App binding (M97g, issue #2083)
//!
//! uid scoping alone is vacuous — every ordinary EL0 app is `uid_user`.
//! The optional fourth field is a comma-separated allowlist of image
//! names (`GOSH.ELF,GOSSHD.ELF`): an entry carrying one is served only to
//! a caller whose recorded image name matches a listed name AND whose
//! image file is `uid_system`-owned in `OWNERS.TXT` with no non-owner
//! write bit (`trust.system_owned_key`). Both halves are needed: the name
//! alone is forgeable (EL0 can `exec` any string it names), and ownership
//! alone names no app — but an EL0 process can neither create a
//! `uid_system` row (runtime `set_mode` mints `uid_user` rows only) nor
//! write `OWNERS.TXT` to forge one (the metadata file is self-protected
//! by construction, `trust.ensure_meta_file`), so a matching name against
//! a protected file means the operator provisioned that binary. An entry
//! without the field keeps the legacy uid-scope behavior.
//!
//! ## Secret class BY CONSTRUCTION (not only hand-seeded OWNERS.TXT)
//!
//! The file ABI denial in `trust.check` keys off the metadata table. TS2
//! seeded the class through `OWNERS.TXT`; TS5 must guarantee it even when
//! no hand-written `OWNERS.TXT` names `SECRETS.TXT`. `init_from_share()`
//! therefore calls `trust.ensure_secret_file()` BEFORE it reads a single
//! byte: the class is registered by construction, and if the (bounded,
//! 64-entry) metadata table is so full that the class cannot be registered,
//! the store REFUSES to load (fail closed — an unclassified `SECRETS.TXT`
//! would be an ordinary 0644 file the file ABI could read).
//!
//! ## Never-logged contract (D8 acceptance)
//!
//! Secret VALUES must never appear in the serial transcript, shell history,
//! env, monitor `settings`/`vf` output, `sys_procs` snapshots, crash
//! tombstones, or syscall strace. The monitor may print secret NAMES only.
//! This module exposes names only through `entry_at`; the `sys_secret_get`
//! handler copies values into caller memory through uaccess and is excluded
//! from strace in `syscall.dispatch`.
//!
//! ## Provisioning (M196a, issue #3351, ADR 0024 D8 amendment)
//!
//! `sys_secret_set` (slot 96) is the write half, in the M116c consent
//! shape: ANY EL0 process may `ask` — it stages a parsed line in a bounded
//! pending-ask table with the asker's recorded identity, per-principal
//! scoped (the line's uid must equal the caller's). The seat-or-admin
//! gestures `list`/`commit`/`drop` answer the standing ask
//! (`grant_admin_authorized` shape — the registered WM seat or
//! CAP_PROC_ADMIN), and `set` is the seat's own direct provisioning
//! gesture. `commit`/`set` refuse a line whose apps allowlist names the
//! WRITER's image (the D11 analog: never the app the row names) and never
//! evict — the 8-entry cap is a refusal (`ENOSPC`), while a same-(uid,key)
//! overwrite costs no slot. An overwrite can never silently strip a second
//! access control (#3407): a line that OMITS `apps` preserves a bound
//! allowlist rather than reverting the entry to uid-scope (only an
//! explicit new list rewrites the binding), and the LIST marshal marks a
//! would-be overwrite `replace` so the consent gesture is asked with the
//! decisive fact. A landed write persists through
//! `save_to_share()`. The asker learns the verdict through `status`; the
//! value itself crosses only caller memory — the pending table keeps it
//! in the kernel, never on a channel another party reads.
//!
//! Boot default unchanged: `init_from_share()` is a no-op when no host
//! channel or no `SECRETS.TXT` exists; nothing reads a secret at boot on a
//! default share, and no boot transcript line is emitted.

const std = @import("std");
const virtio_file = @import("virtio_file.zig");
const trust = @import("trust.zig");
const process = @import("process.zig");
const measure = @import("measure.zig");
const aead = @import("aead.zig");
const kdf = @import("kdf.zig");
const csprng = @import("csprng.zig");
const file_table = @import("file_table.zig");
const vlfs_disk = @import("vlfs/disk.zig");
const vlfs_format = @import("vlfs/vlfs.zig");

pub const filename = "SECRETS.TXT";
/// Crash-safe publication staging: same directory, secret-class before the
/// first plaintext byte, atomically renamed over `filename` only after fsync.
pub const staging_filename = "SECRETS.TXT~";
/// M223b (#4099, ADR 0061 D8): the sealed-class home inside an unsealed
/// v2 `/disk`. The staging name is renamed over it inside the encrypted
/// volume; neither spelling ever exists on the plaintext share.
pub const sealed_filename = "KEYCHAIN.TXT";
pub const sealed_staging_filename = "KEYCHAIN.TXT~";

/// The keychain object is not plaintext rows in a guest-readable file. It
/// is a fixed-shape AEAD blob: magic, fresh nonce, tag, then the encrypted
/// fixed-size plaintext package. The passphrase-derived key exists only in
/// kernel RAM after unseal, so file bytes alone neither disclose rows nor
/// mint a replacement the next unseal will trust.
const keychain_magic = "VKEY001\x00";
const keychain_aad = "virelai-keychain-v1";
const keychain_kdf_iters: u32 = 4096;
const keychain_plain_len: usize = file_max - 4;
pub const keychain_blob_len: usize = 8 + aead.nonce_len + aead.tag_len + file_max;

/// ADR 0024 D8: the secret store bounds. A 64-char value holds a 32-byte
/// key or Ed25519 seed in hex exactly.
pub const max_key_len: usize = 32;
pub const max_val_len: usize = 64;
/// M223a (#4098): the measured store-v2 bound. The in-tree census peaks at
/// 12 rows in one session; 24 covers that census with 2× headroom and is
/// priced in BSS on the card.
pub const max_secret_entries: usize = 24;
/// M97g (#2083): the optional fourth field — a comma-separated allowlist
/// of image names — is kernel-side policy only, never on the wire.
pub const max_apps_len: usize = 64;
/// The widest decimal u64 generation and class token in the v2 trailer.
pub const max_generation_len: usize = 20;
pub const max_class_len: usize = 6;

/// The share payload bound: entries × (32-key + uid + 64-value + 64-apps +
/// u64 generation + class + separators) plus the `#v1\n` header
/// and the optional generation-watermark control line.
pub const file_max: usize = max_secret_entries *
    (max_key_len + 1 + 10 + 1 + max_val_len + 1 + max_apps_len + 1 + max_generation_len + 1 + max_class_len + 1) + 8 + 40;

pub const StorageClass = enum(u32) { boot = 0, sealed = 1 };

pub const Entry = struct {
    uid: u32 = process.uid_user,
    key: [max_key_len]u8 = @as([max_key_len]u8, @splat(@as(u8, 0))),
    key_len: u8 = 0,
    val: [max_val_len]u8 = @as([max_val_len]u8, @splat(@as(u8, 0))),
    val_len: u8 = 0,
    /// M97g (#2083): comma-separated image-name allowlist. Empty = the
    /// legacy uid-scope-only entry.
    apps: [max_apps_len]u8 = @as([max_apps_len]u8, @splat(@as(u8, 0))),
    apps_len: u8 = 0,
    /// M223a (#4098): the rotation generation. It is monotonic for a live
    /// (uid,key); the writer bumps it whenever the value changes, and the
    /// conditional rotate op refuses a stale expected value.
    generation: u64 = 1,
    /// Whether the generation came from — and therefore round-trips into —
    /// the share grammar. Legacy v1 rows keep generation 1 in memory but do
    /// not gain bytes when serialized unchanged.
    generation_written: bool = false,
    /// A cross-home duplicate found while loading. The conflict is not a
    /// migration or a precedence question: the name fails closed for every
    /// reader until the operator resolves the provisioning conflict.
    conflicted: bool = false,
    class: StorageClass = .boot,
};

/// `load` outcome. `full` means the file carried more valid entries than
/// the measured cap (what fit was kept, never evicted).
pub const LoadResult = enum { ok, full };

/// The frozen legacy `sys_secret_get` wire record (ADR 0007 slot 70):
/// uid + key_len + val_len + key + val.
pub const record_bytes: usize = 4 + 4 + 4 + max_key_len + max_val_len;
pub const SecretRecord = extern struct {
    uid: u32,
    key_len: u32,
    val_len: u32,
    key: [max_key_len]u8,
    val: [max_val_len]u8,
};

/// M223a (#4098): the negotiated v2 record. The leading version/stride pair
/// makes the stream self-describing (the ADR 0047 pattern); the metadata tail
/// carries the rotation generation and storage class. One page is eight rows,
/// the same bound one legacy call carried.
pub const record_version_v2: u32 = 2;
pub const record_bytes_v2: usize = 4 + 4 + 4 + 4 + 4 + 4 + 8 + max_key_len + max_val_len;
pub const page_records: usize = 8;
pub const SecretRecordV2 = extern struct {
    row_version: u32,
    row_bytes: u32,
    uid: u32,
    key_len: u32,
    val_len: u32,
    storage_class: u32,
    generation: u64,
    key: [max_key_len]u8,
    val: [max_val_len]u8,
};
comptime {
    if (@sizeOf(SecretRecord) != record_bytes) @compileError("legacy secret record geometry drifted");
    if (@sizeOf(SecretRecordV2) != record_bytes_v2) @compileError("v2 secret record geometry drifted");
}

/// Fixed BSS scratch for the share read (no allocation; the syscall and
/// boot paths run without a large stack frame).
var scratch: [file_max]u8 = undefined;
var keychain_scratch: [keychain_blob_len]u8 = undefined;

var entries: [max_secret_entries]Entry = @as([max_secret_entries]Entry, @splat(@as(Entry, .{})));
var entry_count: usize = 0;
var initialized: bool = false;

/// One store-wide, non-reusable generation watermark. Row generations are
/// minted from this counter rather than reset per key; deletion therefore
/// cannot make a later row collide with an older conditional ask. The
/// watermark is published in the v2 grammar as a comment-shaped control
/// line which v1 readers skip as malformed input.
var generation_watermark: u64 = 0;
var generation_watermark_written: bool = false;

/// Rollback scratch for one mutation publication. Slot 96 is serialized by
/// the kernel service lock; the scratch is wiped before every release.
var undo_entries: [max_secret_entries]Entry = undefined;
var undo_count: usize = 0;

pub fn wipeBytes(buf: []u8) void {
    for (buf) |*b| {
        const p: *volatile u8 = b;
        p.* = 0;
    }
}

fn wipeEntry(e: *Entry) void {
    wipeBytes(std.mem.asBytes(e));
}

fn snapshot_store() void {
    @memcpy(std.mem.asBytes(&undo_entries), std.mem.asBytes(&entries));
    undo_count = entry_count;
}

fn rollback_store() void {
    @memcpy(std.mem.asBytes(&entries), std.mem.asBytes(&undo_entries));
    entry_count = undo_count;
    wipeBytes(std.mem.asBytes(&undo_entries));
}

fn clear_rollback() void {
    wipeBytes(std.mem.asBytes(&undo_entries));
    undo_count = 0;
}

fn note_generation(generation: u64, written: bool) void {
    if (generation > generation_watermark) generation_watermark = generation;
    if (written) generation_watermark_written = true;
}

fn fresh_generation() ?u64 {
    if (generation_watermark == std.math.maxInt(u64)) return null;
    generation_watermark += 1;
    generation_watermark_written = true;
    return generation_watermark;
}

pub fn init() void {
    entries = @as([max_secret_entries]Entry, @splat(@as(Entry, .{})));
    entry_count = 0;
    generation_watermark = 0;
    generation_watermark_written = false;
    clear_pending_publication();
    clear_pending_write();
    undo_count = 0;
    asks = @as([max_pending_asks]Ask, @splat(@as(Ask, .{})));
    next_ask_id = 1;
    initialized = true;
}

pub fn ensure_init() void {
    if (!initialized) init();
}

pub fn count() usize {
    ensure_init();
    return entry_count;
}

/// The store is empty (the class may still be registered; the path is
/// denied regardless of whether any entry exists).
pub fn empty() bool {
    ensure_init();
    return entry_count == 0;
}

/// Read-only access to one entry's key NAME (never the value) for the
/// monitor `secrets` command and host tests.
pub fn entry_at(i: usize) ?struct { key: []const u8, uid: u32 } {
    ensure_init();
    if (i >= entry_count) return null;
    const e = &entries[i];
    return .{ .key = e.key[0..e.key_len], .uid = e.uid };
}

/// M97g (#2083): the `sys_secret_get` caller, as the kernel recorded it —
/// the principal's uid plus the exec'd image name (the process registry's
/// verbatim copy of the path handed to exec).
pub const Reader = struct {
    uid: u32,
    image: []const u8 = "",
};

/// M97g (#2083): an entry is visible to `r` when the uid scopes match and,
/// for an app-bound entry, the caller's recorded image is on the entry's
/// allowlist AND names an operator-provisioned file. The ownership half is
/// what makes the name honest: EL0 cannot manufacture a `uid_system` row.
fn visible(e: *const Entry, r: Reader) bool {
    if (e.conflicted) return false;
    if (e.uid != r.uid) return false;
    if (e.apps_len == 0) return true;
    const parsed = file_table.parse_path(r.image) orelse return false;
    if (parsed.partition != .host) return false;
    const key = parsed.path[0..parsed.parsed_len()];
    var matched = false;
    var it = std.mem.splitScalar(u8, e.apps[0..e.apps_len], ',');
    while (it.next()) |app| {
        if (app.len == 0) return false; // malformed list: fail closed
        if (std.ascii.eqlIgnoreCase(app, key)) matched = true;
    }
    return matched and trust.system_owned_key(key);
}

/// The number of entries `r` may read (the `sys_secret_get` filter).
pub fn count_for(r: Reader) usize {
    ensure_init();
    var n: usize = 0;
    for (entries[0..entry_count]) |*e| {
        if (visible(e, r)) n += 1;
    }
    return n;
}

fn validateFields(key: []const u8, val: []const u8, apps: []const u8) ?SetResult {
    if (key.len == 0 or key.len > max_key_len) return .invalid_key;
    if (val.len == 0 or val.len > max_val_len) return .invalid_value;
    if (apps.len > max_apps_len) return .invalid_value;
    return null;
}

fn find_entry(uid: u32, key: []const u8) ?*Entry {
    for (entries[0..entry_count]) |*x| {
        if (x.uid == uid and std.mem.eql(u8, x.key[0..x.key_len], key)) return x;
    }
    return null;
}

fn install_value(e: *Entry, val: []const u8) void {
    // A shortened overwrite must not leave the old secret's tail behind.
    wipeBytes(&e.val);
    @memcpy(e.val[0..val.len], val);
    e.val_len = @intCast(val.len);
}

fn install_apps(e: *Entry, apps: []const u8, preserve_when_empty: bool) void {
    // #3407: an OMITTED apps field preserves a bound allowlist — an
    // overwrite can never silently revert an app-bound entry to uid-scope.
    // In the write grammar an empty fourth field is indistinguishable from
    // omission, so only a non-empty list rewrites the binding. The host file
    // loader also preserves it: duplicate legacy rows merge by the
    // pre-v2 rule rather than widening a bound credential to uid-scope.
    if (apps.len == 0 and preserve_when_empty) return;
    e.apps_len = @intCast(apps.len);
    if (apps.len != 0) @memcpy(e.apps[0..apps.len], apps);
}

fn set_loaded(uid: u32, key: []const u8, val: []const u8, apps: []const u8, generation: u64, generation_written: bool, class: StorageClass) SetResult {
    if (validateFields(key, val, apps)) |err| return err;
    var e = find_entry(uid, key) orelse blk: {
        if (entry_count >= max_secret_entries) return .table_full;
        const ne = &entries[entry_count];
        ne.* = .{ .uid = uid };
        @memcpy(ne.key[0..key.len], key);
        ne.key_len = @intCast(key.len);
        entry_count += 1;
        break :blk ne;
    };
    install_value(e, val);
    install_apps(e, apps, true);
    e.generation = generation;
    e.generation_written = generation_written;
    note_generation(generation, generation_written);
    e.class = class;
    return .ok;
}

fn set_internal(uid: u32, key: []const u8, val: []const u8, apps: []const u8) SetResult {
    return set_internal_class(uid, key, val, apps, .boot);
}

fn set_internal_class(uid: u32, key: []const u8, val: []const u8, apps: []const u8, class: StorageClass) SetResult {
    if (validateFields(key, val, apps)) |err| return err;
    var is_new = false;
    if (find_entry(uid, key)) |existing| {
        // Storage class is immutable for a live (uid,key): a write may
        // rewrite the row only inside its existing home. Moving it is a
        // revoke plus a new provisioning act, never silent migration.
        if (existing.class != class) return .invalid_value;
    }
    var e = find_entry(uid, key) orelse blk: {
        if (entry_count >= max_secret_entries) return .table_full;
        const ne = &entries[entry_count];
        ne.* = .{ .uid = uid };
        @memcpy(ne.key[0..key.len], key);
        ne.key_len = @intCast(key.len);
        entry_count += 1;
        is_new = true;
        break :blk ne;
    };
    const value_changed = is_new or e.val_len != val.len or !std.mem.eql(u8, e.val[0..e.val_len], val);
    const binding_changed = !is_new and apps.len != 0 and
        (e.apps_len != apps.len or !std.mem.eql(u8, e.apps[0..e.apps_len], apps));
    const next_generation = if (value_changed or binding_changed)
        (fresh_generation() orelse {
            if (is_new) {
                wipeEntry(e);
                entry_count -= 1;
            }
            return .generation_exhausted;
        })
    else
        e.generation;
    install_value(e, val);
    install_apps(e, apps, true);
    e.class = class;
    if (value_changed or binding_changed) {
        e.generation = next_generation;
        e.generation_written = true;
    }
    return .ok;
}

/// The conditional rotation write: the value is replaced and the generation
/// advances even when the bytes happen to be identical — rotation is the act,
/// not a diff. The caller has already compared the expected generation.
fn rotate_entry(e: *Entry, val: []const u8, apps: []const u8) bool {
    const next = fresh_generation() orelse return false;
    install_value(e, val);
    install_apps(e, apps, true);
    e.generation = next;
    e.generation_written = true;
    return true;
}

fn remove_entry(uid: u32, key: []const u8) bool {
    var i: usize = 0;
    while (i < entry_count) : (i += 1) {
        const e = &entries[i];
        if (e.uid == uid and std.mem.eql(u8, e.key[0..e.key_len], key)) {
            var j = i + 1;
            while (j < entry_count) : (j += 1) entries[j - 1] = entries[j];
            wipeEntry(&entries[entry_count - 1]);
            entry_count -= 1;
            // Deletion is destructive metadata too: even when no
            // generation-bearing row remains, the high-watermark must be
            // published so reboot/re-provisioning can never reuse the
            // removed row's generation.
            generation_watermark_written = true;
            return true;
        }
    }
    return false;
}

pub const SetResult = enum { ok, invalid_key, invalid_value, table_full, generation_exhausted };

/// Parse a `#v1\n` + one entry per line. Malformed lines are skipped
/// (host-provisioning errors are not guest reachable). A VALID line that
/// finds the bounded table full is `full` (refused, never eviction). A
/// non-`#v1` schema refuses the WHOLE file (fail closed — a differently
/// schemed `SECRETS.TXT` is never partially trusted). Returns `ok` even
/// with zero valid entries.
pub fn parse(text: []const u8) LoadResult {
    return parseHome(text, .share, true);
}

const ParseHome = enum { share, sealed };

/// Parse one home's rows. `share` is the plaintext SECRETS.TXT grammar and
/// refuses sealed-class rows outright; `sealed` is the /disk keychain and
/// accepts only rows explicitly marked sealed. Parsing the keychain is
/// additive — it happens after the boot rows are already live.
fn parseHome(text: []const u8, home: ParseHome, reset: bool) LoadResult {
    if (reset) init();
    var seen_header = false;
    var overflow = false;
    var it = std.mem.splitScalar(u8, text, '\n');
    while (it.next()) |raw| {
        const line = std.mem.trimEnd(u8, raw, "\r");
        if (line.len == 0) continue;
        if (!seen_header) {
            seen_header = true;
            if (std.mem.eql(u8, line, "#v1")) continue;
            return .ok; // unknown schema: refuse the whole file (already empty)
        }
        if (parseGenerationControl(line)) continue;
        if (parseLineHome(line, home) == .table_full) overflow = true;
    }
    return if (overflow) .full else .ok;
}

/// The decoded store line (slices borrow the input). The v1 grammar is
/// `key<TAB>uid<TAB>value[<TAB>apps]`; v2 may append `<TAB>generation
/// [<TAB>class]`. When a v2 trailer is present the apps field may be empty,
/// which is the explicit unbound placeholder needed to keep the trailer in
/// its positional slots. `sealed` is a recognized reserved spelling in
/// M223a but admits no row until M223b gives it a sealed home.
const Fields = struct {
    uid: u32,
    key: []const u8,
    val: []const u8,
    apps: []const u8,
    generation: u64 = 1,
    generation_written: bool = false,
    class: StorageClass = .boot,
    has_class: bool = false,
};

const generation_control_prefix = "#generation\t";

fn parseGenerationControl(line: []const u8) bool {
    if (!std.mem.startsWith(u8, line, generation_control_prefix)) return false;
    // `#generation` is also a valid v1 key. Only a complete decimal u64
    // suffix is control metadata; any other spelling falls through to the
    // ordinary row parser instead of capturing the key namespace.
    const generation = std.fmt.parseUnsigned(u64, line[generation_control_prefix.len..], 10) catch return false;
    if (generation == 0) return false;
    note_generation(generation, true);
    return true;
}

fn parseFields(line: []const u8) ?Fields {
    return parseFieldsMode(line, false);
}

fn parseFieldsMode(line: []const u8, write_input: bool) ?Fields {
    var fields: [6][]const u8 = .{ "", "", "", "", "", "" };
    var nfields: usize = 0;
    var it = std.mem.splitScalar(u8, line, '\t');
    while (it.next()) |f| {
        if (nfields < fields.len) fields[nfields] = f;
        nfields += 1;
    }
    if (nfields < 3 or nfields > fields.len) return null;
    if (fields[1].len == 0) return null;
    const uid = std.fmt.parseUnsigned(u32, fields[1], 10) catch return null;

    // M97g (#2083): the optional apps allowlist is a comma-separated set of
    // image names; an empty member makes the whole line invalid (fail
    // closed — a half-parsed policy is worse than a skipped one). A v2 row
    // alone may use an empty fourth field as the unbound placeholder.
    if (nfields >= 4) {
        if (fields[3].len == 0 and nfields == 4) return null;
        if (fields[3].len != 0) {
            var ait = std.mem.splitScalar(u8, fields[3], ',');
            while (ait.next()) |app| {
                if (app.len == 0) return null;
            }
        }
    }

    var generation: u64 = 1;
    var generation_written = false;
    var class: StorageClass = .boot;
    var has_class = false;
    if (nfields >= 5) {
        if (fields[4].len == 0) {
            // Slot-96 input may leave the generation slot empty to name a
            // class in its positional sixth field; the kernel still mints
            // the generation. On disk the empty spelling is malformed.
            if (!write_input or nfields != 6) return null;
        } else {
            generation = std.fmt.parseUnsigned(u64, fields[4], 10) catch return null;
            if (generation == 0) return null;
            generation_written = true;
        }
    }
    if (nfields == 6) {
        if (std.mem.eql(u8, fields[5], "boot")) {
            class = .boot;
        } else if (std.mem.eql(u8, fields[5], "sealed")) {
            class = .sealed;
        } else {
            return null;
        }
        has_class = true;
    }
    return .{
        .uid = uid,
        .key = fields[0],
        .val = fields[2],
        .apps = if (nfields >= 4) fields[3] else "",
        .generation = generation,
        .generation_written = generation_written,
        .class = class,
        .has_class = has_class,
    };
}

/// Slot-96 writes cannot mint a generation. They carry the v1 shape, plus
/// M223b's positional class selector: an EMPTY fifth field followed by
/// `boot` or `sealed` in the sixth. The empty slot is not generation input —
/// it is the placeholder that keeps class in the file grammar's position.
pub fn validWriteLine(line: []const u8) bool {
    return std.mem.indexOfAny(u8, line, "\r\n") == null;
}

fn parseWriteFields(line: []const u8) ?Fields {
    const f = parseFieldsMode(line, true) orelse return null;
    if (f.generation_written) return null;
    return f;
}

fn parseLineHome(line: []const u8, home: ParseHome) SetResult {
    const f = parseFields(line) orelse return .invalid_value;
    switch (home) {
        // No plaintext resurrection: a sealed-class row in SECRETS.TXT is a
        // refused provisioning line, never a boot-row fallback.
        .share => if (f.class != .boot) return .invalid_value,
        // The keychain has one purpose. A boot row hidden inside it is not a
        // second plaintext-store copy and is refused as malformed input.
        .sealed => if (f.class != .sealed) return .invalid_value,
    }
    if (find_entry(f.uid, f.key)) |existing| {
        // A cross-class duplicate is a provisioning conflict, not a migration.
        // Mark the live row conflicted so the plaintext twin can never win by
        // virtue of loading first; the name fails closed for every reader.
        if (existing.class != f.class) {
            existing.conflicted = true;
            return .invalid_value;
        }
    }
    return set_loaded(f.uid, f.key, f.val, f.apps, f.generation, f.generation_written, f.class);
}

/// Serialize the store as `#v1\n` + one line per entry. Rows using only v1
/// features serialize byte-identically: no generation/class bytes appear
/// unless the row already carried them or a rotation made the generation
/// security-relevant. Returns bytes written (0 when `out` is too small even
/// for the header).
pub fn serialize(out: []u8) usize {
    return serializeClass(.boot, out);
}

pub fn serializeSealed(out: []u8) usize {
    return serializeClass(.sealed, out);
}

fn serializeClass(class: StorageClass, out: []u8) usize {
    ensure_init();
    const header = "#v1\n";
    if (header.len > out.len) return 0;
    @memcpy(out[0..header.len], header);
    var pos: usize = header.len;
    if (generation_watermark_written) {
        var wbuf: [generation_control_prefix.len + max_generation_len + 1]u8 = undefined;
        const control = std.fmt.bufPrint(&wbuf, generation_control_prefix ++ "{d}\n", .{generation_watermark}) catch unreachable;
        if (pos + control.len > out.len) return 0;
        @memcpy(out[pos .. pos + control.len], control);
        pos += control.len;
    }
    for (entries[0..entry_count]) |*e| {
        if (e.class != class) continue;
        const trailer = e.generation_written or e.generation != 1 or e.class != .boot;
        const line_len = e.key_len + 1 + digitsOf(e.uid) + 1 + e.val_len + 1 +
            (if (e.apps_len != 0 or trailer) e.apps_len + 1 else 0) +
            (if (trailer) digitsOf(e.generation) + 1 else 0) +
            (if (e.class != .boot) @as(usize, 7) else 0);
        if (pos + line_len > out.len) break;
        @memcpy(out[pos .. pos + e.key_len], e.key[0..e.key_len]);
        pos += e.key_len;
        out[pos] = '\t';
        pos += 1;
        var ubuf: [10]u8 = undefined;
        const ulen = std.fmt.bufPrint(&ubuf, "{d}", .{e.uid}) catch unreachable;
        @memcpy(out[pos .. pos + ulen.len], ulen);
        pos += ulen.len;
        out[pos] = '\t';
        pos += 1;
        @memcpy(out[pos .. pos + e.val_len], e.val[0..e.val_len]);
        pos += e.val_len;
        if (e.apps_len != 0 or trailer) {
            out[pos] = '\t';
            pos += 1;
            @memcpy(out[pos .. pos + e.apps_len], e.apps[0..e.apps_len]);
            pos += e.apps_len;
        }
        if (trailer) {
            out[pos] = '\t';
            pos += 1;
            var gbuf: [max_generation_len]u8 = undefined;
            const glen = std.fmt.bufPrint(&gbuf, "{d}", .{e.generation}) catch unreachable;
            @memcpy(out[pos .. pos + glen.len], glen);
            pos += glen.len;
        }
        if (e.class != .boot) {
            out[pos] = '\t';
            pos += 1;
            const name = switch (e.class) {
                .boot => "boot",
                .sealed => "sealed",
            };
            @memcpy(out[pos .. pos + name.len], name);
            pos += name.len;
        }
        if (pos + 1 > out.len) break;
        out[pos] = '\n';
        pos += 1;
    }
    return pos;
}

fn digitsOf(v: u64) usize {
    var n: usize = 1;
    var t: u64 = v;
    while (t >= 10) : (t /= 10) n += 1;
    return n;
}

/// Marshal the CALLING principal's VISIBLE entries into a fixed
/// `SecretRecord` array (the `sys_secret_get` wire shape). Returns the
/// number of records filled; 0 when the caller owns nothing it may read.
/// Values travel ONLY through caller memory; nothing here is ever logged.
pub fn records_for(r: Reader, out: *[max_secret_entries]SecretRecord) usize {
    ensure_init();
    var n: usize = 0;
    for (entries[0..entry_count]) |*e| {
        if (!visible(e, r)) continue;
        if (n >= page_records) break;
        out[n].uid = e.uid;
        out[n].key_len = e.key_len;
        out[n].val_len = e.val_len;
        @memset(&out[n].key, 0);
        @memset(&out[n].val, 0);
        @memcpy(out[n].key[0..e.key_len], e.key[0..e.key_len]);
        @memcpy(out[n].val[0..e.val_len], e.val[0..e.val_len]);
        n += 1;
    }
    return n;
}

/// Marshal one fixed-size page of the caller-visible entries in the v2 wire
/// shape. `page` counts whole eight-record pages AFTER the uid/app filter;
/// a short page is the end, and a page past the end fills zero records. The
/// paging view is a sequence of filtered rows, not a transactional snapshot —
/// revocation or provisioning between calls is a live-store race the caller
/// retries or tolerates by rereading.
pub fn records_page_for(r: Reader, page: usize, out: *[page_records]SecretRecordV2) usize {
    ensure_init();
    const start = page * page_records;
    var seen: usize = 0;
    var n: usize = 0;
    for (entries[0..entry_count]) |*e| {
        if (!visible(e, r)) continue;
        if (seen >= start) {
            out[n] = .{
                .row_version = record_version_v2,
                .row_bytes = record_bytes_v2,
                .uid = e.uid,
                .key_len = e.key_len,
                .val_len = e.val_len,
                .storage_class = @backingInt(e.class),
                .generation = e.generation,
                .key = @as([max_key_len]u8, @splat(@as(u8, 0))),
                .val = @as([max_val_len]u8, @splat(@as(u8, 0))),
            };
            @memcpy(out[n].key[0..e.key_len], e.key[0..e.key_len]);
            @memcpy(out[n].val[0..e.val_len], e.val[0..e.val_len]);
            n += 1;
            if (n == page_records) break;
        }
        seen += 1;
    }
    return n;
}

/// Boot + gate path: read `SECRETS.TXT` from the host share and parse it.
/// The secret class is registered BY CONSTRUCTION (`trust.ensure_secret_file`)
/// BEFORE the read; if the bounded metadata table cannot hold the class the
/// store refuses to load (fail closed). Returns true only when a file was
/// read and parsed; a default share (no file) is a silent no-op, and no boot
/// transcript line is emitted (boot-default-unchanged).
pub fn init_from_share() bool {
    init();
    if (!virtio_file.available()) return false;
    if (!trust.ensure_secret_file()) return false; // class must hold first
    if (!trust.ensure_secret_staging_file()) return false;
    // M97g (#2083): the app-binding trust check needs the metadata file
    // self-protected too — an EL0-writable OWNERS.TXT could mint the
    // uid_system row `system_owned_key` looks for.
    _ = trust.ensure_meta_file();
    const n = virtio_file.read_whole(filename, &scratch) orelse return false;
    defer wipeBytes(scratch[0..]);
    _ = parse(scratch[0..n]);
    return true;
}

// --- M223b (#4099): the sealed `/disk` keychain home -------------------------
//
// The public mount state is the first boundary: a v1 /disk, a locked sealed
// disk, and no disk are all the same answer here — no sealed home. The second
// boundary is cryptographic: KEYCHAIN.TXT is an AEAD object under a key
/// derived from the unseal passphrase and held only in kernel RAM. A guest
/// file reader can copy ciphertext bytes, but cannot read rows through them
/// or replace them with a valid attacker-chosen keychain.
var pass_capture: [127]u8 = undefined;
var pass_capture_len: usize = 0;
var pass_capture_ready: bool = false;
var pass_skip_lf: bool = false;
var keychain_key: [aead.key_len]u8 = @splat(0);
var keychain_key_ready: bool = false;

/// The unseal prompt's input callback is the only caller. Capture each line
/// exactly as seal.zig will see it; the successful boot path derives and then
/// wipes this buffer. Wrong attempts simply overwrite the prior line.
pub fn noteUnsealPassphraseByte(b: u8) void {
    if (b == '\r' or b == '\n') {
        if (pass_capture_len == 0 and b == '\n' and pass_skip_lf) {
            pass_skip_lf = false;
            return;
        }
        pass_skip_lf = b == '\r';
        pass_capture_ready = true;
        return;
    }
    pass_skip_lf = false;
    if (b == 0x08 or b == 0x7f) {
        if (pass_capture_len > 0) pass_capture_len -= 1;
        return;
    }
    if (pass_capture_ready) {
        // A line after CR/LF is a new attempt, not a suffix of the last one.
        wipeBytes(pass_capture[0..pass_capture_len]);
        pass_capture_len = 0;
    }
    pass_capture_ready = false;
    if (pass_capture_len < pass_capture.len) {
        pass_capture[pass_capture_len] = b;
        pass_capture_len += 1;
    }
}

fn wipePassCapture() void {
    wipeBytes(pass_capture[0..pass_capture_len]);
    pass_capture_len = 0;
    pass_capture_ready = false;
    pass_skip_lf = false;
}

fn armKeychainKey() bool {
    if (keychain_key_ready) return true;
    if (!pass_capture_ready) return false;
    kdf.pbkdf2_hmac_sha256(pass_capture[0..pass_capture_len], keychain_aad, keychain_kdf_iters, &keychain_key);
    keychain_key_ready = true;
    wipePassCapture();
    return true;
}

fn packKeychain(plain_rows: []const u8, out: *[keychain_blob_len]u8) bool {
    if (!keychain_key_ready or plain_rows.len > keychain_plain_len) return false;
    var plain: [file_max]u8 = @splat(0);
    defer wipeBytes(plain[0..]);
    std.mem.writeInt(u32, plain[0..4], @intCast(plain_rows.len), .little);
    @memcpy(plain[4 .. 4 + plain_rows.len], plain_rows);
    var nonce: [aead.nonce_len]u8 = undefined;
    csprng.random_bytes(&nonce);
    var tag: [aead.tag_len]u8 = undefined;
    var cipher: [file_max]u8 = undefined;
    aead.seal(&cipher, &tag, &plain, keychain_aad, &nonce, &keychain_key);
    @memcpy(out[0..8], keychain_magic);
    @memcpy(out[8..20], &nonce);
    @memcpy(out[20..36], &tag);
    @memcpy(out[36..], &cipher);
    return true;
}

fn openKeychain(blob: []const u8, out: *[file_max]u8) ?usize {
    if (!keychain_key_ready or blob.len != keychain_blob_len) return null;
    if (!std.mem.eql(u8, blob[0..8], keychain_magic)) return null;
    const nonce: *const [aead.nonce_len]u8 = blob[8..20];
    const tag: *const [aead.tag_len]u8 = blob[20..36];
    if (!aead.open(out, blob[36..], tag, keychain_aad, nonce, &keychain_key)) return null;
    const len = std.mem.readInt(u32, out[0..4], .little);
    if (len > keychain_plain_len) return null;
    for (out[4 + len ..]) |b| if (b != 0) return null;
    std.mem.copyForwards(u8, out[0..len], out[4 .. 4 + len]);
    wipeBytes(out[len .. 4 + len]);
    return len;
}

const SealedReadFn = *const fn ([]const u8, []u8) ?usize;
const SealedWriteFn = *const fn ([]const u8, []const u8) bool;
const SealedRenameFn = *const fn ([]const u8, []const u8) bool;
var test_sealed_available: ?bool = null;
var test_sealed_read: ?SealedReadFn = null;
var test_sealed_write: ?SealedWriteFn = null;
var test_sealed_rename: ?SealedRenameFn = null;

fn sealed_available() bool {
    if (@import("builtin").is_test and test_sealed_available != null) return test_sealed_available.?;
    return vlfs_disk.sealState() == .unsealed;
}

fn sealed_read(path: []const u8, out: []u8) ?usize {
    if (@import("builtin").is_test and test_sealed_read != null) return test_sealed_read.?(path, out);
    if (!sealed_available()) return null;
    const found = vlfs_disk.lookup(path) catch return null;
    if (found.kind == vlfs_format.kind_dir) return null;
    const st = vlfs_disk.statInode(found.inode) catch return null;
    if (st.size > out.len) return null;
    var off: u64 = 0;
    var total: usize = 0;
    while (off < st.size) {
        const n = vlfs_disk.read(found.inode, off, out[total..]) catch return null;
        if (n == 0) return null;
        off += n;
        total += n;
    }
    return total;
}

fn sealed_write(path: []const u8, bytes: []const u8) bool {
    if (@import("builtin").is_test and test_sealed_write != null) return test_sealed_write.?(path, bytes);
    if (!sealed_available()) return false;
    vlfs_disk.writeWhole(path, bytes) catch return false;
    return true;
}

fn sealed_rename(from: []const u8, to: []const u8) bool {
    if (@import("builtin").is_test and test_sealed_rename != null) return test_sealed_rename.?(from, to);
    if (!sealed_available()) return false;
    vlfs_disk.rename(from, to, true) catch return false;
    return true;
}

/// Load the sealed rows after a successful `/disk` unseal. This is additive
/// to the already-loaded boot rows and silent when no keychain exists; the
/// mount state itself decides whether the file is even consulted.
pub fn init_from_sealed_disk() bool {
    ensure_init();
    if (!sealed_available()) return false;
    if (!armKeychainKey()) return false;
    const n = sealed_read(sealed_filename, &keychain_scratch) orelse return false;
    defer wipeBytes(keychain_scratch[0..]);
    const len = openKeychain(keychain_scratch[0..n], &scratch) orelse return false;
    defer wipeBytes(scratch[0..]);
    _ = parseHome(scratch[0..len], .sealed, false);
    return true;
}

fn sealed_file_exact(bytes: []const u8) bool {
    var probe: [keychain_blob_len]u8 = undefined;
    defer wipeBytes(probe[0..]);
    const n = sealed_read(sealed_filename, &probe) orelse return false;
    return n == bytes.len and std.mem.eql(u8, probe[0..n], bytes);
}

/// Publish the sealed-class slice inside the encrypted volume. Staging is a
/// sibling name on the same volume and replacement is VLFS's journaled rename;
/// the plaintext share is not touched in either success or failure.
pub fn save_to_sealed() SaveResult {
    ensure_init();
    if (!sealed_available() or !keychain_key_ready) return .unpublished;
    var buf: [file_max]u8 = undefined;
    const len = serializeSealed(&buf);
    defer wipeBytes(buf[0..len]);
    if (len == 0 or len > keychain_plain_len) return .unpublished;
    var blob: [keychain_blob_len]u8 = undefined;
    defer wipeBytes(blob[0..]);
    if (!packKeychain(buf[0..len], &blob)) return .unpublished;
    if (!sealed_write(sealed_staging_filename, blob[0..])) return .unpublished;
    if (!sealed_rename(sealed_staging_filename, sealed_filename)) return .unpublished;
    return if (sealed_file_exact(blob[0..])) .published else .uncertain;
}

/// Serialize the store back to `SECRETS.TXT` on the share. There is no
/// guest path that calls this today (no `sys_secret_set`, per D8); it exists
/// for the host-side provisioning loop and round-trip verification.
const WriteWholeFn = *const fn ([]const u8, []const u8) virtio_file.WriteWholeResult;
const ReplaceFn = *const fn ([]const u8, []const u8) virtio_file.RenameResult;
const ReadWholeFn = *const fn ([]const u8, []u8) ?usize;
var test_write_whole: ?WriteWholeFn = null;
var test_replace: ?ReplaceFn = null;
var test_read_whole: ?ReadWholeFn = null;
var test_replace_quiescent: ?*const fn (virtio_file.ReplaceLease) bool = null;
var test_write_quiescent: ?*const fn (virtio_file.WriteFence) bool = null;

fn publish_write(path: []const u8, data: []const u8) virtio_file.WriteWholeResult {
    if (@import("builtin").is_test and test_write_whole != null) return test_write_whole.?(path, data);
    return virtio_file.write_whole_detailed(path, data);
}

fn publish_replace(from: []const u8, to: []const u8) virtio_file.RenameResult {
    if (@import("builtin").is_test and test_replace != null) return test_replace.?(from, to);
    return virtio_file.replace_detailed(from, to);
}

fn publish_read(path: []const u8, out: []u8) ?usize {
    if (@import("builtin").is_test and test_read_whole != null) return test_read_whole.?(path, out);
    return virtio_file.read_whole(path, out);
}

fn publish_available() bool {
    if (@import("builtin").is_test and test_write_whole != null and test_replace != null) return true;
    return virtio_file.available();
}

fn publish_replace_quiescent(lease: virtio_file.ReplaceLease) bool {
    if (@import("builtin").is_test and test_replace_quiescent != null) return test_replace_quiescent.?(lease);
    return virtio_file.replace_lease_quiescent(lease);
}

fn publish_write_quiescent(fence: virtio_file.WriteFence) bool {
    if (@import("builtin").is_test and test_write_quiescent != null) return test_write_quiescent.?(fence);
    return virtio_file.write_fence_quiescent(fence);
}

pub const SaveResult = enum { published, unpublished, uncertain };

/// Identity of the bytes whose atomic replacement has an unknown host
/// outcome. SHA-256 avoids keeping a second long-lived plaintext image of
/// the whole store while the ambiguity is outstanding; both halves are wiped
/// as soon as the operation is resolved. While unresolved, only a digest-
/// identical retry may publish again only after the replacement lease is
/// quiescent: a newer store image must wait, because overwriting the source
/// or racing a different rename could let the older in-flight replacement
/// win last.
var pending_publication_hash: [measure.digest_len]u8 = undefined;
var pending_publication_len: usize = 0;
var pending_publication_lease: virtio_file.ReplaceLease = .{};

/// Identity and completion fence of a composite staging write whose outcome
/// could not be decided without leaving a host-owned mutation in flight. The
/// fixed staging object cannot be rewritten or renamed until this fence is
/// quiescent, even when the write's synchronous status was a failure.
var pending_write_hash: [measure.digest_len]u8 = undefined;
var pending_write_len: usize = 0;
var pending_write_fence: virtio_file.WriteFence = .{};
var pending_write_complete: bool = false;

fn hash_publication(out: *[measure.digest_len]u8, bytes: []const u8) void {
    measure.hash(out, bytes);
}

fn mark_pending_publication(bytes: []const u8, lease: virtio_file.ReplaceLease) void {
    hash_publication(&pending_publication_hash, bytes);
    pending_publication_len = bytes.len;
    pending_publication_lease = lease;
}

fn clear_pending_publication() void {
    if (pending_publication_len != 0) wipeBytes(&pending_publication_hash);
    pending_publication_len = 0;
    pending_publication_lease = .{};
}

fn mark_pending_write(bytes: []const u8, fence: virtio_file.WriteFence, complete: bool) void {
    hash_publication(&pending_write_hash, bytes);
    pending_write_len = bytes.len;
    pending_write_fence = fence;
    pending_write_complete = complete;
}

fn clear_pending_write() void {
    if (pending_write_len != 0) wipeBytes(&pending_write_hash);
    pending_write_len = 0;
    pending_write_fence = .{};
    pending_write_complete = false;
}

fn probe_publication(path: []const u8, len: usize, expected: *const [measure.digest_len]u8) bool {
    var probe: [file_max]u8 = undefined;
    defer wipeBytes(probe[0..]);
    const n = publish_read(path, &probe) orelse return false;
    if (n != len) return false;
    var actual: [measure.digest_len]u8 = undefined;
    defer wipeBytes(&actual);
    hash_publication(&actual, probe[0..n]);
    return std.mem.eql(u8, &actual, expected);
}

/// Resolve an ambiguous replacement failure without assuming the transport's
/// error means the rename did not happen. Only byte-exact live read-back is
/// positive proof; the inverse is not knowable while a late host-side rename
/// may still be in flight. Anything else is uncertainty, which the caller
/// treats as possibly committed rather than resurrecting the old row.
fn probe_exact(path: []const u8, attempted: []const u8) bool {
    var probe: [file_max]u8 = undefined;
    defer wipeBytes(probe[0..]);
    const n = publish_read(path, &probe) orelse return false;
    return n == attempted.len and std.mem.eql(u8, probe[0..n], attempted);
}

fn reconcile_publication(attempted: []const u8) SaveResult {
    // Only byte-exact read-back is proof of publication. The inverse is not
    // provable here: a timed-out mutation may still be in flight at the host,
    // and a probe that momentarily sees the old live file (or the staging
    // file) can be overtaken by that late rename. Treat every non-proof as
    // possibly committed; never roll RAM back on that guess.
    return if (probe_exact(filename, attempted)) .published else .uncertain;
}

/// Serialize the store and publish it as one atomic replacement. plaintext
/// first lands only in the secret-class staging file; the live `SECRETS.TXT`
/// is never truncated. The staging write is a composite transaction, so a
/// write failure is negative only after every open/truncate/write/fsync/close
/// mutation in its fence is quiescent. While any leg may still complete late,
/// the fixed staging object is neither rewritten nor renamed and the result is
/// uncertainty. A replacement is likewise classified by outcome; even a
/// successful rename is not commitment until the live bytes authenticate
/// byte-exactly against the image that was intended. The backend's rename is
/// atomic, not a directory-fsync crash-transaction — the honest bound of the
/// share channel.
pub fn save_to_share() SaveResult {
    ensure_init();
    if (!publish_available()) return .unpublished;
    if (!trust.ensure_secret_file()) return .unpublished;
    if (!trust.ensure_secret_staging_file()) return .unpublished;
    var buf: [file_max]u8 = undefined;
    const len = serialize(&buf);
    defer wipeBytes(buf[0..len]);
    if (len == 0) return .unpublished;
    var attempted_hash: [measure.digest_len]u8 = undefined;
    defer wipeBytes(&attempted_hash);
    hash_publication(&attempted_hash, buf[0..len]);

    // A composite staging write is negative only when no content-affecting
    // leg can still complete late. Until then the fixed staging object is
    // shared with that host-owned transaction: a same-image retry remains
    // uncertain, and a divergent image is refused before submission.
    var reusable_staging = false;
    if (pending_write_len != 0) {
        const same_image = len == pending_write_len and std.mem.eql(u8, &attempted_hash, &pending_write_hash);
        if (!publish_write_quiescent(pending_write_fence)) {
            return if (same_image) .uncertain else .unpublished;
        }
        reusable_staging = same_image and pending_write_complete;
        clear_pending_write();
    }

    // Resolve or constrain an earlier ambiguous replacement before starting
    // a new one. Neither transport offers cancellation or fencing, so even a
    // byte-identical retry waits for the first replacement lease to quiesce;
    // positive read-back alone cannot prove that an in-flight rename is done.
    var retrying_pending = false;
    if (pending_publication_len != 0) {
        const same_image = len == pending_publication_len and std.mem.eql(u8, &attempted_hash, &pending_publication_hash);
        if (!publish_replace_quiescent(pending_publication_lease)) {
            return if (same_image) .uncertain else .unpublished;
        }
        if (probe_publication(filename, pending_publication_len, &pending_publication_hash)) {
            clear_pending_publication();
            if (same_image) return .published;
        } else {
            if (!same_image) return .unpublished;
            retrying_pending = true;
        }
    }
    if (retrying_pending) reusable_staging = true;

    // Only a retry whose original write completed the fsynced composite may
    // reuse byte-exact staging residue. Fresh publication and failed-write
    // residue are always rewritten so rename never bypasses the fsync leg.
    if (!reusable_staging or !probe_exact(staging_filename, buf[0..len])) {
        const written = publish_write(staging_filename, buf[0..len]);
        if (!publish_write_quiescent(written.fence)) {
            mark_pending_write(buf[0..len], written.fence, written.status == virtio_file.st_ok);
            return .uncertain;
        }
        if (written.status != virtio_file.st_ok) {
            // The fence is quiescent, so no leg of this composite write can
            // overtake a later image. Leave the secret-class residue in place:
            // deleting it would start another unfenced mutation on the same
            // fixed name, while the next quiesced write can safely overwrite it.
            return .unpublished;
        }
    }
    const replaced = publish_replace(staging_filename, filename);
    if (replaced.status == virtio_file.st_ok) {
        // Rename success proves only that some staging bytes were renamed.
        // Commitment requires the intended bytes to be the live bytes; a
        // mismatch or an unverifiable read enters reconciliation instead.
        if (probe_exact(filename, buf[0..len]) and publish_replace_quiescent(replaced.lease)) {
            if (retrying_pending) clear_pending_publication();
            return .published;
        }
        mark_pending_publication(buf[0..len], replaced.lease);
        return .uncertain;
    }
    // Positive read-back is outcome evidence only once the replacement lease
    // is quiescent; before that it does not bound the in-flight operation's
    // remaining lifetime.
    if (probe_exact(filename, buf[0..len]) and publish_replace_quiescent(replaced.lease)) {
        if (retrying_pending) clear_pending_publication();
        return .published;
    }
    if (replaced.outcome != .uncertain) {
        if (retrying_pending) return .uncertain;
        // A pre-send refusal or a well-formed host error reply is a complete
        // negative outcome. As with a failed write, the fixed staging residue
        // is left secret-class rather than deleted beneath a completion that
        // this channel cannot fence.
        return .unpublished;
    }
    // Do not delete the staging file here: the original rename may still be
    // in flight at the host, and deleting its source cannot decide that race.
    const reconciled = reconcile_publication(buf[0..len]);
    if (reconciled == .published and publish_replace_quiescent(replaced.lease)) {
        if (retrying_pending) clear_pending_publication();
        return .published;
    }
    mark_pending_publication(buf[0..len], replaced.lease);
    return .uncertain;
}

// ---------------------------------------------------------------------------
// M196a (issue #3351, ADR 0024 D8 amendment): the consent-gated pending-ask
// table behind `sys_secret_set` (slot 96)
// ---------------------------------------------------------------------------

/// Slot-96 op vocabulary (ADR 0007 amendment). `ask` is the unprivileged
/// half — staging is not consent; `list`/`commit`/`drop`/`set` are the
/// seat-or-admin gestures (`grant_admin_authorized` shape); `status` is
/// the asker's own verdict read.
pub const op_ask: u64 = 0;
pub const op_list: u64 = 1;
pub const op_commit: u64 = 2;
pub const op_drop: u64 = 3;
pub const op_status: u64 = 4;
pub const op_set: u64 = 5;
/// M223a (#4098): conditional rotation and revocation asks. Both are
/// unprivileged staging ops like `ask`; the seat's existing `commit`/`drop`
/// gesture answers them, so no consent-surface ABI or syscall slot is added.
pub const op_rotate: u64 = 6;
pub const op_revoke: u64 = 7;

/// The ask verdicts `op_status` reports (the asker's own asks only).
pub const ask_pending: u64 = 1;
pub const ask_committed: u64 = 2;
pub const ask_dropped: u64 = 3;
pub const ask_refused: u64 = 4;

/// The pending-ask table bound: a staged ask waits for a human gesture,
/// so the queue is small by design — an app flooding it gets ENOSPC, and
/// a dead asker's rows are reaped lazily at the next op.
pub const max_pending_asks: usize = 4;
/// The widest line an `ask`/`set` op accepts: 32-key + 10-uid + 64-value +
/// 64-apps + 3 tabs, rounded.
pub const ask_line_max: usize = max_key_len + 10 + max_val_len + max_apps_len + max_class_len + 6;
/// The widest LIST marshal: id + pid + uid + image + key + mode + apps + tabs.
pub const ask_meta_max: usize = 10 + 10 + 10 + process.name_max + max_key_len + 8 + max_apps_len + 6;

/// The ask lifecycle — `pending` stands until the seat gestures; the
/// terminal states stay recorded until the asker's `status` read learns
/// the verdict, which CONSUMES the row (a vanished ask reports ENOENT,
/// not a lie — #3406). A dead asker's row frees regardless of state.
pub const AskState = enum(u8) { pending = 1, committed = 2, dropped = 3, refused = 4 };
pub const AskKind = enum(u8) { write = 0, rotate = 1, revoke = 2 };

/// A staged ask: the parsed entry fields plus the asker's recorded
/// identity. The seat needs WHO is asking (`pid`/`image`) and the NAME
/// the entry would take (`key`) — the LIST marshal never carries the
/// value.
pub const Ask = struct {
    state: AskState = .pending,
    id: u32 = 0,
    pid: usize = 0,
    image: [process.name_max]u8 = @as([process.name_max]u8, @splat(@as(u8, 0))),
    image_len: u8 = 0,
    entry: Entry = .{},
    kind: AskKind = .write,
    expected_generation: u64 = 0,
    /// The target row's effective binding when a conditional ask was staged.
    /// A later binding rewrite invalidates the ask rather than letting one
    /// consent sentence survive a different access-control fact.
    target_apps: [max_apps_len]u8 = @as([max_apps_len]u8, @splat(@as(u8, 0))),
    target_apps_len: u8 = 0,
    /// Set after the RAM mutation is applied while publication remains
    /// uncertain. A retry publishes that same state instead of applying the
    /// mutation again (a second rotation must not mint a second generation).
    mutation_applied: bool = false,
};

var asks: [max_pending_asks]Ask = @as([max_pending_asks]Ask, @splat(@as(Ask, .{})));
var next_ask_id: u32 = 1;

/// The commit/set persistence call, wrapped so a host test can pin the
/// virtio-less boot (save unavailable → EIO, the ask stays pending) AND
/// the landed-write path without a fake device.
var test_persist: ?bool = null;

fn persist(class: StorageClass) SaveResult {
    if (@import("builtin").is_test and test_persist != null) return if (test_persist.?) .published else .unpublished;
    return switch (class) {
        .boot => save_to_share(),
        .sealed => save_to_sealed(),
    };
}

/// A dead asker's row frees regardless of state: a pending ask can never
/// be consented honestly, and a terminal verdict can never be read —
/// either way the slot is a leak, not a standing record (#3406). Lazy:
/// runs at the top of each op rather than hooking the exit path (a dead
/// asker between ops is a `list`/`commit`-visible row, not a leak).
fn reap_dead_asks() void {
    for (&asks) |*a| {
        if (a.id == 0) continue;
        const live = if (process.info(a.pid)) |pi| pi.state != .exited else false;
        if (!live) {
            wipeEntry(&a.entry);
            a.* = .{};
        }
    }
}

/// The `apps` field names the caller's image? `caller_image` is the
/// writer's recorded exec image (the same verbatim path `visible` parses);
/// a row whose allowlist covers the WRITER is refused at commit/set — the
/// D11 analog: never the app the row names.
fn names_caller(apps: []const u8, caller_image: []const u8) bool {
    if (apps.len == 0 or caller_image.len == 0) return false;
    const parsed = file_table.parse_path(caller_image) orelse return false;
    if (parsed.partition != .host) return false;
    const key = parsed.path[0..parsed.parsed_len()];
    var it = std.mem.splitScalar(u8, apps, ',');
    while (it.next()) |app| {
        if (std.ascii.eqlIgnoreCase(app, key)) return true;
    }
    return false;
}

pub const AskResult = union(enum) { id: u32, err: enum { invalid, table_full, enoent, eagain } };

fn stage_ask(pid: usize, image: []const u8, f: Fields, kind: AskKind, expected_generation: u64, target_apps: []const u8) AskResult {
    for (&asks) |*a| {
        if (a.id != 0) continue;
        a.* = .{
            .id = next_ask_id,
            .pid = pid,
            .entry = .{ .uid = f.uid },
            .kind = kind,
            .expected_generation = expected_generation,
        };
        next_ask_id +%= 1;
        if (next_ask_id == 0) next_ask_id = 1;
        const itake = @min(image.len, process.name_max);
        @memcpy(a.image[0..itake], image[0..itake]);
        a.image_len = @intCast(itake);
        @memcpy(a.entry.key[0..f.key.len], f.key);
        a.entry.key_len = @intCast(f.key.len);
        @memcpy(a.entry.val[0..f.val.len], f.val);
        a.entry.val_len = @intCast(f.val.len);
        @memcpy(a.entry.apps[0..f.apps.len], f.apps);
        a.entry.apps_len = @intCast(f.apps.len);
        a.entry.class = f.class;
        @memcpy(a.target_apps[0..target_apps.len], target_apps);
        a.target_apps_len = @intCast(target_apps.len);
        return .{ .id = a.id };
    }
    return .{ .err = .table_full };
}

fn validate_write_fields(f: Fields, uid: u32) bool {
    return f.key.len != 0 and f.key.len <= max_key_len and
        f.val.len != 0 and f.val.len <= max_val_len and
        f.uid == uid;
}

/// op 0 — `ask(line)`: stage a parsed line for the calling principal.
/// Unprivileged by design (staging is not consent), but per-principal
/// scoped: the line's uid must equal the caller's — an app may only ask
/// for itself. Returns the ask id; `invalid` for a malformed line or a
/// uid the caller does not hold; `table_full` at the ask cap.
pub fn ask(pid: usize, uid: u32, image: []const u8, line: []const u8) AskResult {
    ensure_init();
    reap_dead_asks();
    const f = parseWriteFields(line) orelse return .{ .err = .invalid };
    if (!validate_write_fields(f, uid)) return .{ .err = .invalid };
    return stage_ask(pid, image, f, .write, 0, "");
}

/// op 6 — `rotate(expected_generation, line)`: stage a compare-and-rotate
/// ask for an existing row. The comparison happens at COMMIT time, not at
/// staging time, because the row may rotate while the human consent stands.
pub fn rotate_ask(pid: usize, uid: u32, image: []const u8, expected_generation: u64, line: []const u8) AskResult {
    ensure_init();
    reap_dead_asks();
    const f = parseWriteFields(line) orelse return .{ .err = .invalid };
    if (!validate_write_fields(f, uid)) return .{ .err = .invalid };
    const current = find_entry(f.uid, f.key) orelse return .{ .err = .enoent };
    if (!visible(current, .{ .uid = uid, .image = image })) return .{ .err = .enoent };
    if (current.generation != expected_generation) return .{ .err = .eagain };
    if (f.has_class and f.class != current.class) return .{ .err = .invalid };
    var ef = f;
    ef.class = current.class;
    return stage_ask(pid, image, ef, .rotate, expected_generation, current.apps[0..current.apps_len]);
}

const NameFields = struct { uid: u32, key: []const u8 };

fn parseNameFields(line: []const u8) ?NameFields {
    var fields: [2][]const u8 = .{ "", "" };
    var nfields: usize = 0;
    var it = std.mem.splitScalar(u8, line, '\t');
    while (it.next()) |f| {
        if (nfields < fields.len) fields[nfields] = f;
        nfields += 1;
    }
    if (nfields != 2 or fields[0].len == 0 or fields[0].len > max_key_len) return null;
    const uid = std.fmt.parseUnsigned(u32, fields[1], 10) catch return null;
    return .{ .uid = uid, .key = fields[0] };
}

/// op 7 — `revoke(expected_generation, key<TAB>uid)`: stage a conditional
/// revocation ask. The consent commit removes the row only when the current
/// generation still equals the expected one; a stale holder is EAGAIN.
pub fn revoke_ask(pid: usize, uid: u32, image: []const u8, expected_generation: u64, line: []const u8) AskResult {
    ensure_init();
    reap_dead_asks();
    const f = parseNameFields(line) orelse return .{ .err = .invalid };
    if (f.uid != uid) return .{ .err = .invalid };
    const current = find_entry(f.uid, f.key) orelse return .{ .err = .enoent };
    if (!visible(current, .{ .uid = uid, .image = image })) return .{ .err = .enoent };
    if (current.generation != expected_generation) return .{ .err = .eagain };
    const ef: Fields = .{ .uid = f.uid, .key = f.key, .val = "", .apps = "", .class = current.class, .has_class = true };
    return stage_ask(pid, image, ef, .revoke, expected_generation, current.apps[0..current.apps_len]);
}

fn find_ask(id: u32) ?*Ask {
    for (&asks) |*a| {
        if (a.id == id and a.id != 0) return a;
    }
    return null;
}

/// Whether `(uid,key)` already holds an entry — the replace signal the
/// LIST marshal carries so an overwrite can never pose as an add (#3407).
fn exists(uid: u32, key: []const u8) bool {
    for (entries[0..entry_count]) |*e| {
        if (e.uid == uid and std.mem.eql(u8, e.key[0..e.key_len], key)) return true;
    }
    return false;
}

/// op 1 — `list(index)`: marshal the `index`-th PENDING ask as
/// `id\tpid\tuid\timage\tkey\tmode[\tapps]` — names and policy only, never
/// the value. `mode` is `new` or `replace` for a write (#3407) and
/// `revoke` for a conditional deletion, so the seat's consent names the
/// operation honestly. Returns the byte count, or null past
/// the last pending row (the caller iterates until ENOENT, the grant-admin
/// op-0 shape).
pub fn ask_line(index: usize, out: []u8) ?usize {
    ensure_init();
    reap_dead_asks();
    var seen: usize = 0;
    for (&asks) |*a| {
        if (a.id == 0 or a.state != .pending) continue;
        if (seen == index) {
            const mode: []const u8 = switch (a.kind) {
                .revoke => "revoke",
                else => if (exists(a.entry.uid, a.entry.key[0..a.entry.key_len])) "replace" else "new",
            };
            var nbuf: [30]u8 = undefined;
            const nums = std.fmt.bufPrint(&nbuf, "{d}\t{d}\t{d}\t", .{ a.id, a.pid, a.entry.uid }) catch return null;
            var pos: usize = 0;
            const shown_apps: []const u8 = if (a.entry.apps_len != 0)
                a.entry.apps[0..a.entry.apps_len]
            else if (a.kind != .write)
                a.target_apps[0..a.target_apps_len]
            else
                "";
            const need = nums.len + a.image_len + 1 + a.entry.key_len + 1 + mode.len +
                (if (shown_apps.len != 0) shown_apps.len + 1 else 0);
            if (need > out.len) return null;
            @memcpy(out[pos .. pos + nums.len], nums);
            pos += nums.len;
            @memcpy(out[pos .. pos + a.image_len], a.image[0..a.image_len]);
            pos += a.image_len;
            out[pos] = '\t';
            pos += 1;
            @memcpy(out[pos .. pos + a.entry.key_len], a.entry.key[0..a.entry.key_len]);
            pos += a.entry.key_len;
            out[pos] = '\t';
            pos += 1;
            @memcpy(out[pos .. pos + mode.len], mode);
            pos += mode.len;
            if (shown_apps.len != 0) {
                out[pos] = '\t';
                pos += 1;
                @memcpy(out[pos .. pos + shown_apps.len], shown_apps);
                pos += shown_apps.len;
            }
            return pos;
        }
        seen += 1;
    }
    return null;
}

fn same_binding(a: *const Ask, e: *const Entry) bool {
    return a.target_apps_len == e.apps_len and std.mem.eql(u8, a.target_apps[0..a.target_apps_len], e.apps[0..e.apps_len]);
}

fn asker_still_visible(a: *const Ask, e: *const Entry) bool {
    const pi = process.info(a.pid) orelse return false;
    return visible(e, .{ .uid = pi.uid, .image = pi.name });
}

fn retire_refused(a: *Ask) void {
    a.state = .refused;
    wipeEntry(&a.entry);
}

fn effective_binding(staged: []const u8, current: ?*const Entry) []const u8 {
    if (staged.len != 0) return staged;
    if (current) |e| return e.apps[0..e.apps_len];
    return "";
}

pub const CommitResult = enum { ok, enoent, enospc, eacces, einval, eio, eagain };

/// op 2 — `commit(id)`: the consent gesture. Applies the pending ask into
/// the store and persists it. A proven-unpublished failure rolls the mutation
/// back in its original order; ambiguous publication keeps it as possibly
/// committed. Either failure leaves the ask standing for an honest retry.
/// Refuses a row whose effective apps list names the WRITER's image. An overwrite keeps a
/// bound allowlist when the staged line omits `apps` (#3407). A landed
/// verdict scrubs the staged plaintext (#3406).
pub fn commit(id: u32, caller_image: []const u8) CommitResult {
    ensure_init();
    reap_dead_asks();
    const a = find_ask(id) orelse return .enoent;
    if (a.state != .pending) return .enoent;
    const e = &a.entry;
    const key = e.key[0..e.key_len];
    const existing = find_entry(e.uid, key);
    var persist_class = e.class;
    if (existing) |target| {
        if (a.kind == .write and target.class != e.class) return .einval;
        persist_class = target.class;
    }

    const was_applied = a.mutation_applied;
    if (!was_applied and a.kind != .write) {
        const target = existing orelse {
            retire_refused(a);
            return .enoent;
        };
        if (!same_binding(a, target) or !asker_still_visible(a, target)) {
            retire_refused(a);
            return .eagain;
        }
        if (target.generation != a.expected_generation) {
            retire_refused(a);
            return .eagain;
        }
    }
    if (names_caller(effective_binding(e.apps[0..e.apps_len], existing), caller_image)) return .eacces;

    if (!was_applied) {
        snapshot_store();
        switch (a.kind) {
            .write => switch (set_internal_class(e.uid, key, e.val[0..e.val_len], e.apps[0..e.apps_len], e.class)) {
                .ok => {},
                .table_full => {
                    clear_rollback();
                    return .enospc;
                },
                .generation_exhausted => {
                    clear_rollback();
                    return .enospc;
                },
                else => {
                    clear_rollback();
                    return .einval;
                },
            },
            .rotate => {
                const target = find_entry(e.uid, key) orelse unreachable;
                if (e.val_len == 0 or !rotate_entry(target, e.val[0..e.val_len], e.apps[0..e.apps_len])) {
                    clear_rollback();
                    return if (e.val_len == 0) .einval else .enospc;
                }
            },
            .revoke => {
                if (!remove_entry(e.uid, key)) {
                    clear_rollback();
                    retire_refused(a);
                    return .enoent;
                }
            },
        }
        a.mutation_applied = true;
    }
    a.state = .committed;
    switch (persist(persist_class)) {
        .published => {},
        .unpublished => {
            if (!was_applied) {
                rollback_store();
                a.mutation_applied = false;
            }
            a.state = .pending;
            return .eio;
        },
        .uncertain => {
            // Possibly committed means never resurrecting the pre-mutation
            // row. The ask remains pending so the seat can publish the same
            // already-applied state again; it is not a second mutation.
            clear_rollback();
            a.state = .pending;
            return .eio;
        },
    }
    clear_rollback();
    // The verdict stands; the staged plaintext is residue — scrub it
    // (#3406). The retry path above keeps the entry for the retry.
    wipeEntry(&a.entry);
    return .ok;
}
/// op 3 — `drop(id)`: the decline gesture. The staged line never lands;
/// the ask stays recorded so the asker's `status` reads `dropped`, and
/// the staged plaintext is scrubbed with the verdict (#3406).
pub fn drop(id: u32) CommitResult {
    ensure_init();
    reap_dead_asks();
    const a = find_ask(id) orelse return .enoent;
    if (a.state != .pending) return .enoent;
    a.state = .dropped;
    wipeEntry(&a.entry);
    return .ok;
}

/// op 4 — `status(id)`: the asker's own verdict, and nobody else's —
/// another pid's ask reports ENOENT (an ask's existence is not a
/// broadcast). A terminal verdict is CONSUMED on read (#3406): the row
/// retires with the answer, so the bounded table is not consume-once
/// per boot — a second read reports ENOENT like any vanished ask.
/// `pending` never retires; the ask still waits on the seat. Returns
/// the AskState value.
pub fn status(id: u32, pid: usize) ?u64 {
    ensure_init();
    reap_dead_asks();
    const a = find_ask(id) orelse return null;
    if (a.pid != pid) return null;
    const verdict = @backingInt(a.state);
    if (a.state != .pending) {
        wipeEntry(&a.entry);
        a.* = .{};
    }
    return verdict;
}

/// op 5 — `set(line)`: the seat's direct provisioning gesture (the
/// operator's own entry needs no machine asker). Same line grammar and
/// the same names-the-writer refusal as `commit`; a persist failure reports
/// EIO, rolling back only a proven-unpublished mutation and keeping an
/// ambiguous one as possibly committed. The same overwrite rule
/// holds (#3407): an omitted `apps` field preserves a bound allowlist.
pub fn set_direct(caller_image: []const u8, line: []const u8) CommitResult {
    ensure_init();
    const f = parseWriteFields(line) orelse return .einval;
    const existing = find_entry(f.uid, f.key);
    if (existing) |target| {
        if (target.class != f.class) return .einval;
    }
    if (names_caller(effective_binding(f.apps, existing), caller_image)) return .eacces;
    snapshot_store();
    switch (set_internal_class(f.uid, f.key, f.val, f.apps, f.class)) {
        .ok => {},
        .table_full, .generation_exhausted => {
            clear_rollback();
            return .enospc;
        },
        .invalid_key, .invalid_value => {
            clear_rollback();
            return .einval;
        },
    }
    switch (persist(f.class)) {
        .published => {},
        .unpublished => {
            rollback_store();
            return .eio;
        },
        .uncertain => {
            clear_rollback();
            return .eio;
        },
    }
    clear_rollback();
    return .ok;
}
// ---------------------------------------------------------------------------
// Host tests (pure; no syscalls, no filesystem)
// ---------------------------------------------------------------------------

test "secret: defaults and the two principals" {
    init();
    try std.testing.expect(empty());
    try std.testing.expectEqual(@as(usize, 0), count());
    try std.testing.expectEqual(@as(usize, 0), count_for(.{ .uid = process.uid_user }));
    try std.testing.expectEqual(@as(usize, 0), count_for(.{ .uid = process.uid_system }));
}

test "secret: set/parse bounds — 32/64 field caps and measured store cap" {
    init();
    var key: [max_key_len + 1]u8 = @as([(max_key_len + 1)]u8, @splat(@as(u8, 'k')));
    var val: [max_val_len + 1]u8 = @as([(max_val_len + 1)]u8, @splat(@as(u8, 'v')));
    try std.testing.expectEqual(SetResult.invalid_key, set_internal(process.uid_user, key[0..], "v", ""));
    try std.testing.expectEqual(SetResult.invalid_value, set_internal(process.uid_user, "k", val[0..], ""));
    // A 64-char value (a 32-byte Ed25519 seed in hex exactly) is accepted.
    const seed = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";
    try std.testing.expectEqual(SetResult.ok, set_internal(process.uid_user, "netkey", seed, ""));
    // The measured cap: the remaining distinct entries fill the table, the
    // next is refused, never evicts.
    var i: usize = 0;
    while (i < max_secret_entries - 1) : (i += 1) {
        var nb: [16]u8 = undefined;
        const name = std.fmt.bufPrint(&nb, "key{d}", .{i}) catch unreachable;
        try std.testing.expectEqual(SetResult.ok, set_internal(process.uid_user, name, "v", ""));
    }
    try std.testing.expectEqual(SetResult.table_full, set_internal(process.uid_user, "overflow", "v", ""));
    try std.testing.expectEqual(@as(usize, max_secret_entries), count());
    // The pre-existing entries were NOT evicted.
    var recs: [max_secret_entries]SecretRecord = undefined;
    try std.testing.expectEqual(@as(usize, page_records), records_for(.{ .uid = process.uid_user }, &recs));
}

test "secret: round-trip parse/serialize preserves values per uid" {
    const src = "#v1\nnetkey\t1000\t0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef\naudkey\t0\t000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f\n";
    try std.testing.expectEqual(LoadResult.ok, parse(src));
    try std.testing.expectEqual(@as(usize, 2), count());
    var buf: [file_max]u8 = undefined;
    const n = serialize(&buf);
    try std.testing.expect(n > 0);
    const out = buf[0..n];
    try std.testing.expect(std.mem.startsWith(u8, out, "#v1\n"));
    try std.testing.expect(std.mem.indexOf(u8, out, "netkey\t1000\t0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef\n") != null);
    try std.testing.expect(std.mem.indexOf(u8, out, "audkey\t0\t000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f\n") != null);
    // Re-loading the serialized form reproduces the same per-uid filter.
    try std.testing.expectEqual(LoadResult.ok, parse(out));
    var recs: [max_secret_entries]SecretRecord = undefined;
    try std.testing.expectEqual(@as(usize, 1), records_for(.{ .uid = process.uid_user }, &recs));
    try std.testing.expectEqualStrings("netkey", recs[0].key[0..recs[0].key_len]);
    try std.testing.expectEqualStrings("0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef", recs[0].val[0..recs[0].val_len]);
    try std.testing.expectEqual(@as(usize, 1), records_for(.{ .uid = process.uid_system }, &recs));
    try std.testing.expectEqualStrings("audkey", recs[0].key[0..recs[0].key_len]);
    // A third principal owns nothing.
    try std.testing.expectEqual(@as(usize, 0), records_for(.{ .uid = 2000 }, &recs));
}

test "secret: sys_secret_get wire records are fixed-size and value-carrying" {
    init();
    const seed = "abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789";
    try std.testing.expectEqual(SetResult.ok, set_internal(process.uid_user, "seed", seed, ""));
    var recs: [max_secret_entries]SecretRecord = undefined;
    try std.testing.expectEqual(@as(usize, 1), records_for(.{ .uid = process.uid_user }, &recs));
    try std.testing.expectEqual(@as(u32, 4), recs[0].key_len);
    try std.testing.expectEqual(@as(u32, 64), recs[0].val_len);
    try std.testing.expectEqual(process.uid_user, recs[0].uid);
    try std.testing.expect(std.mem.eql(u8, "seed", recs[0].key[0..4]));
    try std.testing.expect(std.mem.eql(u8, seed, recs[0].val[0..64]));
}

test "secret: malformed lines are skipped; unknown schema refuses the file" {
    init();
    // Bad line shapes (missing field, bad uid) are skipped; the valid
    // entry survives. No cap was hit, so the load is `ok` (not `full`).
    const src = "#v1\ngood\t1000\tsomevalue\nmalformed-no-tabs\nbaduid\tzzz\tvalue\n";
    try std.testing.expectEqual(LoadResult.ok, parse(src));
    try std.testing.expectEqual(@as(usize, 1), count());
    var recs: [max_secret_entries]SecretRecord = undefined;
    try std.testing.expectEqual(@as(usize, 1), records_for(.{ .uid = process.uid_user }, &recs));
    try std.testing.expectEqualStrings("good", recs[0].key[0..recs[0].key_len]);

    // A valid entry past the measured bound is the cap refusal: `.full`,
    // never eviction.
    init();
    var body: [2048]u8 = undefined;
    var pos: usize = 0;
    @memcpy(body[0..4], "#v1\n");
    pos = 4;
    var i: usize = 0;
    while (i < max_secret_entries + 1) : (i += 1) {
        const line = std.fmt.bufPrint(body[pos..], "k{d}\t1000\tv\n", .{i}) catch unreachable;
        pos += line.len;
    }
    try std.testing.expectEqual(LoadResult.full, parse(body[0..pos]));
    try std.testing.expectEqual(@as(usize, max_secret_entries), count());

    // A non-#v1 schema refuses the WHOLE file (fail closed).
    init();
    const v2 = "#v2\nnetkey\t1000\tvalue\n";
    try std.testing.expectEqual(LoadResult.ok, parse(v2));
    try std.testing.expect(empty());
}

test "secret: app-bound entries (#2083) need name match AND system-owned image" {
    trust.init();
    init();
    // Operator provisioning: GOSSHD.ELF is pinned to uid_system with no
    // non-owner write bit; EVIL.ELF is an ordinary uid_user file.
    try std.testing.expectEqual(trust.LoadResult.ok, trust.load(
        "#v1\nGOSSHD.ELF\t644\t0\t-\nEVIL.ELF\t644\t1000\t-\n",
    ));
    try std.testing.expectEqual(SetResult.ok, set_internal(process.uid_user, "ssh-host", "hv", "GOSSHD.ELF"));
    try std.testing.expectEqual(SetResult.ok, set_internal(process.uid_user, "open-key", "ov", ""));
    var recs: [max_secret_entries]SecretRecord = undefined;

    // The authorized app reads both its bound key and the unbound one.
    try std.testing.expectEqual(@as(usize, 2), records_for(.{ .uid = process.uid_user, .image = "GOSSHD.ELF" }, &recs));
    // A name-matching process whose image is NOT system-owned is refused.
    trust.init();
    try std.testing.expectEqual(trust.LoadResult.ok, trust.load("#v1\n"));
    try std.testing.expectEqual(@as(usize, 1), records_for(.{ .uid = process.uid_user, .image = "GOSSHD.ELF" }, &recs));
    try std.testing.expectEqualStrings("open-key", recs[0].key[0..recs[0].key_len]);
    // Restore the provisioning and prove the wrong app is refused.
    try std.testing.expectEqual(trust.LoadResult.ok, trust.load(
        "#v1\nGOSSHD.ELF\t644\t0\t-\nEVIL.ELF\t644\t1000\t-\n",
    ));
    try std.testing.expectEqual(@as(usize, 1), records_for(.{ .uid = process.uid_user, .image = "EVIL.ELF" }, &recs));
    try std.testing.expectEqualStrings("open-key", recs[0].key[0..recs[0].key_len]);
    // A uid mismatch is refused even for the authorized image.
    try std.testing.expectEqual(@as(usize, 0), records_for(.{ .uid = process.uid_system, .image = "GOSSHD.ELF" }, &recs));
    // The bound name compares case-insensitively (the APFS share does).
    try std.testing.expectEqual(@as(usize, 2), records_for(.{ .uid = process.uid_user, .image = "gosshd.elf" }, &recs));
    // A uid_user-WRITABLE image is never authoritative, even name-matched.
    try std.testing.expectEqual(@as(usize, 1), records_for(.{ .uid = process.uid_user, .image = "EVIL.ELF" }, &recs));
}

test "secret: app allowlist parse + serialize round-trip (#2083)" {
    trust.init();
    init();
    const src = "#v1\nhostkey\t1000\tdeadbeef\tGOSSHD.ELF,TOOL.ELF\nplain\t1000\tcafe\n";
    try std.testing.expectEqual(LoadResult.ok, parse(src));
    try std.testing.expectEqual(@as(usize, 2), count());
    var buf: [file_max]u8 = undefined;
    const n = serialize(&buf);
    try std.testing.expect(std.mem.indexOf(u8, buf[0..n], "hostkey\t1000\tdeadbeef\tGOSSHD.ELF,TOOL.ELF\n") != null);
    try std.testing.expect(std.mem.indexOf(u8, buf[0..n], "plain\t1000\tcafe\n") != null);
    // The round-trip keeps the allowlist, so the gate survives a re-load.
    try std.testing.expectEqual(LoadResult.ok, parse(buf[0..n]));
    var recs: [max_secret_entries]SecretRecord = undefined;
    try std.testing.expectEqual(@as(usize, 1), records_for(.{ .uid = process.uid_user, .image = "TOOL.ELF" }, &recs));
    // TOOL.ELF has no OWNERS.TXT row, so the bound key is refused even for
    // a listed name — the ownership half is mandatory.
    try std.testing.expectEqualStrings("plain", recs[0].key[0..recs[0].key_len]);
    // Malformed allowlists (empty member) are provisioning errors: skipped.
    init();
    try std.testing.expectEqual(LoadResult.ok, parse("#v1\nbad\t1000\tv\tGOSH.ELF,\n"));
    try std.testing.expectEqual(@as(usize, 0), count());
}

test "secret: the measured cap counts the table, not one principal" {
    init();
    var i: usize = 0;
    while (i < max_secret_entries) : (i += 1) {
        var nb: [16]u8 = undefined;
        const name = std.fmt.bufPrint(&nb, "k{d}", .{i}) catch unreachable;
        // Alternate owners; the cap is on the table, not per uid.
        const owner: u32 = if (i % 2 == 0) process.uid_user else process.uid_system;
        try std.testing.expectEqual(SetResult.ok, set_internal(owner, name, "v", ""));
    }
    try std.testing.expectEqual(@as(usize, max_secret_entries), count());
    var recs: [max_secret_entries]SecretRecord = undefined;
    try std.testing.expectEqual(@as(usize, page_records), records_for(.{ .uid = process.uid_user }, &recs));
    try std.testing.expectEqual(@as(usize, page_records), records_for(.{ .uid = process.uid_system }, &recs));
}

test "secret: slot-96 ask/list/commit/drop/status — the consent lifecycle (#3351)" {
    init();
    test_persist = true;
    defer test_persist = null;
    const pid = process.create_as("ASKER.ELF", .{}, .{}, .{}, .{ .uid = process.uid_user }).?;
    const seat = "/host/GOTABWM.ELF";

    // Per-principal staging: the line's uid must equal the caller's.
    const r1 = ask(pid, process.uid_user, "ASKER.ELF", "mail-x\t1000\tpw\tGOMAIL.ELF");
    try std.testing.expectEqual(@as(u32, 1), r1.id);
    try std.testing.expectEqual(@as(u64, ask_pending), status(1, pid).?);
    try std.testing.expectEqual(AskResult{ .err = .invalid }, ask(pid, process.uid_user, "ASKER.ELF", "k\t0\tv"));
    // A second principal's malformed ask — oversized key and value.
    var kbuf: [max_key_len + 1]u8 = @splat('k');
    var vbuf: [max_val_len + 1]u8 = @splat('v');
    var linebuf: [ask_line_max]u8 = undefined;
    const bad = std.fmt.bufPrint(&linebuf, "{s}\t1000\t{s}", .{ kbuf[0..], vbuf[0..] }) catch unreachable;
    try std.testing.expectEqual(AskResult{ .err = .invalid }, ask(pid, process.uid_user, "ASKER.ELF", bad));

    // LIST marshals names and policy only — never the value; mode names
    // the row an add (`new`) or an overwrite (`replace`, #3407).
    var buf: [ask_meta_max]u8 = undefined;
    const n = ask_line(0, &buf).?;
    const want = std.fmt.bufPrint(&linebuf, "1\t{d}\t1000\tASKER.ELF\tmail-x\tnew\tGOMAIL.ELF", .{pid}) catch unreachable;
    try std.testing.expectEqualStrings(want, buf[0..n]);
    try std.testing.expect(ask_line(1, &buf) == null);
    try std.testing.expect(std.mem.indexOf(u8, buf[0..n], "pw") == null);

    // The seat's consent lands the entry; status now reports committed.
    try std.testing.expectEqual(CommitResult.ok, commit(1, seat));
    try std.testing.expectEqual(@as(u64, ask_committed), status(1, pid).?);
    try std.testing.expectEqual(@as(usize, 1), count());
    try std.testing.expectEqualStrings("mail-x", entry_at(0).?.key);
    try std.testing.expectEqual(CommitResult.enoent, commit(1, seat));

    // The decline gesture leaves a verdict, not a write.
    const r2 = ask(pid, process.uid_user, "ASKER.ELF", "irc\t1000\tsasl");
    try std.testing.expectEqual(@as(u32, 2), r2.id);
    try std.testing.expectEqual(CommitResult.ok, drop(2));
    try std.testing.expectEqual(@as(u64, ask_dropped), status(2, pid).?);
    try std.testing.expectEqual(@as(usize, 1), count());
    // Another pid's ask is invisible to status.
    const pid2 = process.create_as("NOSEY.ELF", .{}, .{}, .{}, .{ .uid = process.uid_user }).?;
    try std.testing.expect(status(2, pid2) == null);
}

test "secret: slot-96 refusals — writer-named rows, caps, dead askers (#3351)" {
    init();
    test_persist = true;
    defer test_persist = null;
    const pid = process.create_as("ASKER.ELF", .{}, .{}, .{}, .{ .uid = process.uid_user }).?;
    const seat = "/host/GOTABWM.ELF";

    // A row whose apps list names the WRITER is refused — commit and set.
    _ = ask(pid, process.uid_user, "ASKER.ELF", "mine\t1000\tv\tGOTABWM.ELF");
    try std.testing.expectEqual(CommitResult.eacces, commit(1, seat));
    try std.testing.expectEqual(CommitResult.eacces, set_direct(seat, "mine\t1000\tv\tGOTABWM.ELF"));
    try std.testing.expectEqual(@as(usize, 0), count());
    // The asker naming ITSELF in apps is fine — the gesture still lands.
    _ = ask(pid, process.uid_user, "ASKER.ELF", "mail\t1000\tv\tASKER.ELF");
    try std.testing.expectEqual(CommitResult.ok, commit(2, seat));

    // The store cap is a refusal, never eviction — commit reports ENOSPC.
    init();
    var i: usize = 0;
    while (i < max_secret_entries) : (i += 1) {
        var nb: [16]u8 = undefined;
        const nm = std.fmt.bufPrint(&nb, "k{d}", .{i}) catch unreachable;
        try std.testing.expectEqual(SetResult.ok, set_internal(process.uid_user, nm, "v", ""));
    }
    const r3 = ask(pid, process.uid_user, "ASKER.ELF", "late\t1000\tv");
    try std.testing.expectEqual(CommitResult.enospc, commit(r3.id, seat));
    try std.testing.expectEqual(CommitResult.enospc, set_direct(seat, "late\t1000\tv"));
    // An overwrite of an existing (uid,key) costs no slot — it lands.
    try std.testing.expectEqual(CommitResult.ok, set_direct(seat, "k0\t1000\tnewval"));

    // A dead asker's row is reaped: the commit reports ENOENT.
    init();
    const dead = ask(999, process.uid_user, "GHOST.ELF", "k\t1000\tv");
    try std.testing.expectEqual(@as(u32, 1), dead.id);
    var buf: [ask_meta_max]u8 = undefined;
    try std.testing.expect(ask_line(0, &buf) == null); // reaped on the next op
    try std.testing.expectEqual(CommitResult.enoent, commit(1, seat));

    // The ask table itself is bounded: four staged, the fifth refused.
    init();
    var a: usize = 0;
    while (a < max_pending_asks) : (a += 1) {
        var nb: [16]u8 = undefined;
        const nm = std.fmt.bufPrint(&nb, "a{d}", .{a}) catch unreachable;
        var lb: [32]u8 = undefined;
        const ln = std.fmt.bufPrint(&lb, "{s}\t1000\tv", .{nm}) catch unreachable;
        try std.testing.expect(ask(pid, process.uid_user, "ASKER.ELF", ln) == .id);
    }
    try std.testing.expectEqual(AskResult{ .err = .table_full }, ask(pid, process.uid_user, "ASKER.ELF", "fifth\t1000\tv"));
}

test "secret: overwrite preserves the apps binding; LIST marks replace (#3407)" {
    init();
    test_persist = true;
    defer test_persist = null;
    const pid = process.create_as("ASKER.ELF", .{}, .{}, .{}, .{ .uid = process.uid_user }).?;
    const seat = "/host/GOTABWM.ELF";

    // A host-provisioned app-bound entry stands; an ask that omits the
    // apps field targets the same (uid,key).
    try std.testing.expectEqual(SetResult.ok, set_internal(process.uid_user, "net-hmac", "hostseed", "GOSSHD.ELF"));
    const r = ask(pid, process.uid_user, "ASKER.ELF", "net-hmac\t1000\tattacker-val");
    try std.testing.expectEqual(@as(u32, 1), r.id);

    // The LIST marshal carries the replace signal — the overwrite cannot
    // pose as an ordinary add to the consenting seat.
    var buf: [ask_meta_max]u8 = undefined;
    const n = ask_line(0, &buf).?;
    var want: [ask_meta_max]u8 = undefined;
    const wl = std.fmt.bufPrint(&want, "1\t{d}\t1000\tASKER.ELF\tnet-hmac\treplace", .{pid}) catch unreachable;
    try std.testing.expectEqualStrings(wl, buf[0..n]);

    // Consent lands the new value but the omitted apps field does NOT
    // strip the binding — the entry stays app-bound, never reverts to
    // uid-scope. The serialized row still names GOSSHD.ELF.
    try std.testing.expectEqual(CommitResult.ok, commit(1, seat));
    var out: [file_max]u8 = undefined;
    const sn = serialize(&out);
    try std.testing.expect(std.mem.indexOf(u8, out[0..sn], "net-hmac\t1000\tattacker-val\tGOSSHD.ELF\t2\n") != null);
    try std.testing.expect(std.mem.indexOf(u8, out[0..sn], "net-hmac\t1000\tattacker-val\n") == null);

    // The seat's own `set` follows the same rule: value rotates, the
    // binding survives an omitted field; an explicit list rewrites it.
    try std.testing.expectEqual(CommitResult.ok, set_direct(seat, "net-hmac\t1000\trotated"));
    const s2n = serialize(&out);
    try std.testing.expect(std.mem.indexOf(u8, out[0..s2n], "net-hmac\t1000\trotated\tGOSSHD.ELF\t3\n") != null);
    try std.testing.expectEqual(CommitResult.ok, set_direct(seat, "net-hmac\t1000\trotated\tTOOL.ELF"));
    const s3n = serialize(&out);
    try std.testing.expect(std.mem.indexOf(u8, out[0..s3n], "net-hmac\t1000\trotated\tTOOL.ELF\t4\n") != null);

    // An unbound entry stays unbound — omitting apps on its overwrite is
    // a plain uid-scope value swap, and LIST still calls it replace.
    const r2 = ask(pid, process.uid_user, "ASKER.ELF", "other\t1000\tv1");
    try std.testing.expectEqual(@as(u32, 2), r2.id);
    try std.testing.expectEqual(CommitResult.ok, commit(2, seat));
    const r3 = ask(pid, process.uid_user, "ASKER.ELF", "other\t1000\tv2");
    try std.testing.expectEqual(@as(u32, 3), r3.id);
    const n3 = ask_line(0, &buf).?;
    const wl3 = std.fmt.bufPrint(&want, "3\t{d}\t1000\tASKER.ELF\tother\treplace", .{pid}) catch unreachable;
    try std.testing.expectEqualStrings(wl3, buf[0..n3]);
    try std.testing.expectEqual(CommitResult.ok, commit(3, seat));
    const s4n = serialize(&out);
    try std.testing.expect(std.mem.indexOf(u8, out[0..s4n], "other\t1000\tv2\t\t6\n") != null);
}

test "secret: slot-96 terminal rows retire — the verdict read frees the slot (#3406)" {
    init();
    test_persist = true;
    defer test_persist = null;
    const pid = process.create_as("ASKER.ELF", .{}, .{}, .{}, .{ .uid = process.uid_user }).?;
    const seat = "/host/GOTABWM.ELF";

    // The audit's consume-once shape: four asks fill the table and a
    // fifth is refused — and answering all four frees nothing by itself,
    // the verdict has to be readable by a live asker.
    var ids: [max_pending_asks]u32 = undefined;
    var i: usize = 0;
    while (i < max_pending_asks) : (i += 1) {
        var lb: [40]u8 = undefined;
        const ln = std.fmt.bufPrint(&lb, "k{d}\t1000\tsecretval{d}", .{ i, i }) catch unreachable;
        ids[i] = ask(pid, process.uid_user, "ASKER.ELF", ln).id;
    }
    try std.testing.expectEqual(AskResult{ .err = .table_full }, ask(pid, process.uid_user, "ASKER.ELF", "fifth\t1000\tv"));
    try std.testing.expectEqual(CommitResult.ok, commit(ids[0], seat));
    try std.testing.expectEqual(CommitResult.ok, drop(ids[1]));
    try std.testing.expectEqual(CommitResult.ok, commit(ids[2], seat));
    try std.testing.expectEqual(CommitResult.ok, drop(ids[3]));
    try std.testing.expectEqual(AskResult{ .err = .table_full }, ask(pid, process.uid_user, "ASKER.ELF", "fifth\t1000\tv"));

    // The terminal transitions scrubbed the staged plaintext — the asks
    // BSS no longer holds a copy of a landed or declined value.
    for (&asks) |*a| {
        try std.testing.expectEqual(@as(u8, 0), a.entry.val_len);
        try std.testing.expect(std.mem.allEqual(u8, &a.entry.val, 0));
    }

    // Each verdict is delivered exactly once — the read retires the row,
    // so a second read reports ENOENT like any vanished ask.
    try std.testing.expectEqual(@as(u64, ask_committed), status(ids[0], pid).?);
    try std.testing.expectEqual(@as(u64, ask_dropped), status(ids[1], pid).?);
    try std.testing.expect(status(ids[0], pid) == null);
    try std.testing.expectEqual(@as(u64, ask_committed), status(ids[2], pid).?);
    try std.testing.expectEqual(@as(u64, ask_dropped), status(ids[3], pid).?);

    // The fifth ask now fits: the table recovers inside the boot, and
    // the two consents landed in the store.
    const r5 = ask(pid, process.uid_user, "ASKER.ELF", "fifth\t1000\tv");
    try std.testing.expect(r5 == .id);
    try std.testing.expectEqual(@as(usize, 2), count());
}

test "secret: slot-96 persist failure keeps the ask standing (EIO) (#3351)" {
    init();
    test_persist = false;
    defer test_persist = null;
    const pid = process.create_as("ASKER.ELF", .{}, .{}, .{}, .{ .uid = process.uid_user }).?;
    _ = ask(pid, process.uid_user, "ASKER.ELF", "k\t1000\tv");
    try std.testing.expectEqual(CommitResult.eio, commit(1, "GOTABWM.ELF"));
    // The in-memory mutation rolled back with the unpublished write; the ask
    // stays pending for a retry, and status still reads pending.
    try std.testing.expectEqual(@as(usize, 0), count());
    try std.testing.expectEqual(@as(u64, ask_pending), status(1, pid).?);
    try std.testing.expectEqual(CommitResult.eio, set_direct("GOTABWM.ELF", "j\t1000\tw"));
}

test "secret: v1-only files round-trip byte-identically (#4098)" {
    init();
    const src = "#v1\nplain\t1000\tvalue\nbound\t0\tseed\tGOSH.ELF,TOOL.ELF\n";
    try std.testing.expectEqual(LoadResult.ok, parse(src));
    var out: [file_max]u8 = undefined;
    const n = serialize(&out);
    try std.testing.expectEqualStrings(src, out[0..n]);
}

test "secret: v2 generation grammar parses, preserves unbound rows, and skips malformed rows (#4098)" {
    init();
    const src = "#v1\nhostkey\t1000\tdeadbeef\tGOSSHD.ELF\t7\nunbound\t1000\tcafe\t\t9\nbadgen\t1000\tv\t\tnot-a-number\nsealed\t1000\tv\t\t1\tsealed\n";
    try std.testing.expectEqual(LoadResult.ok, parse(src));
    try std.testing.expectEqual(@as(usize, 2), count());
    var out: [file_max]u8 = undefined;
    const n = serialize(&out);
    try std.testing.expect(std.mem.indexOf(u8, out[0..n], "hostkey\t1000\tdeadbeef\tGOSSHD.ELF\t7\n") != null);
    try std.testing.expect(std.mem.indexOf(u8, out[0..n], "unbound\t1000\tcafe\t\t9\n") != null);
    var page: [page_records]SecretRecordV2 = undefined;
    try std.testing.expectEqual(@as(u64, 7), entries[0].generation);
    try std.testing.expectEqual(@as(usize, 1), records_page_for(.{ .uid = process.uid_user }, 0, &page));
    try std.testing.expectEqual(@as(u64, 9), page[0].generation);
    try std.testing.expectEqual(record_version_v2, page[0].row_version);
    try std.testing.expectEqual(@as(u32, @intCast(record_bytes_v2)), page[0].row_bytes);
    try std.testing.expectEqual(@as(u32, @backingInt(StorageClass.boot)), page[0].storage_class);
}

test "secret: v2 paged records cross the old eight-row one-call bound (#4098)" {
    init();
    var i: usize = 0;
    while (i < 10) : (i += 1) {
        var nb: [16]u8 = undefined;
        const name = std.fmt.bufPrint(&nb, "k{d}", .{i}) catch unreachable;
        try std.testing.expectEqual(SetResult.ok, set_internal(process.uid_user, name, "v", ""));
    }
    var page: [page_records]SecretRecordV2 = undefined;
    try std.testing.expectEqual(@as(usize, page_records), records_page_for(.{ .uid = process.uid_user }, 0, &page));
    try std.testing.expectEqualStrings("k0", page[0].key[0..page[0].key_len]);
    try std.testing.expectEqualStrings("k7", page[7].key[0..page[7].key_len]);
    try std.testing.expectEqual(@as(usize, 2), records_page_for(.{ .uid = process.uid_user }, 1, &page));
    try std.testing.expectEqualStrings("k8", page[0].key[0..page[0].key_len]);
    try std.testing.expectEqualStrings("k9", page[1].key[0..page[1].key_len]);
    try std.testing.expectEqual(@as(usize, 0), records_page_for(.{ .uid = process.uid_user }, 2, &page));
}

test "secret: rotation generation refuses stale rotate/revoke holders by name (#4098)" {
    init();
    test_persist = true;
    defer test_persist = null;
    const pid = process.create_as("ROTATER.ELF", .{}, .{}, .{}, .{ .uid = process.uid_user }).?;
    const seat = "/host/GOTABWM.ELF";
    try std.testing.expectEqual(SetResult.ok, set_internal(process.uid_user, "mail-a", "old", ""));

    const r1 = rotate_ask(pid, process.uid_user, "ROTATER.ELF", 1, "mail-a\t1000\tnew");
    try std.testing.expect(r1 == .id);
    try std.testing.expectEqual(CommitResult.ok, commit(r1.id, seat));
    var page: [page_records]SecretRecordV2 = undefined;
    try std.testing.expectEqual(@as(usize, 1), records_page_for(.{ .uid = process.uid_user }, 0, &page));
    try std.testing.expectEqual(@as(u64, 2), page[0].generation);
    try std.testing.expectEqualStrings("new", page[0].val[0..page[0].val_len]);

    // Generation 1 is now stale: both mutation kinds refuse EAGAIN and the
    // row is neither overwritten nor removed.
    try std.testing.expectEqual(AskResult{ .err = .eagain }, rotate_ask(pid, process.uid_user, "ROTATER.ELF", 1, "mail-a\t1000\tstale"));
    try std.testing.expectEqual(AskResult{ .err = .eagain }, revoke_ask(pid, process.uid_user, "ROTATER.ELF", 1, "mail-a\t1000"));
    try std.testing.expectEqual(@as(usize, 1), count());
    _ = records_page_for(.{ .uid = process.uid_user }, 0, &page);
    try std.testing.expectEqualStrings("new", page[0].val[0..page[0].val_len]);

    // A torn rotate persist rolls the row back so the same consent can be
    // retried honestly at the same generation.
    test_persist = false;
    const torn = rotate_ask(pid, process.uid_user, "ROTATER.ELF", 2, "mail-a\t1000\ttorn");
    try std.testing.expect(torn == .id);
    try std.testing.expectEqual(CommitResult.eio, commit(torn.id, seat));
    test_persist = true;
    try std.testing.expectEqual(CommitResult.ok, commit(torn.id, seat));
    _ = records_page_for(.{ .uid = process.uid_user }, 0, &page);
    try std.testing.expectEqualStrings("torn", page[0].val[0..page[0].val_len]);
    try std.testing.expectEqual(@as(u64, 4), page[0].generation);

    // The current generation revokes; after that the name is ENOENT to a
    // rotate ask rather than silently serviced.
    const revoke = revoke_ask(pid, process.uid_user, "ROTATER.ELF", 4, "mail-a\t1000");
    try std.testing.expect(revoke == .id);
    try std.testing.expectEqual(CommitResult.ok, commit(revoke.id, seat));
    try std.testing.expectEqual(@as(usize, 0), count());
    try std.testing.expectEqual(AskResult{ .err = .enoent }, rotate_ask(pid, process.uid_user, "ROTATER.ELF", 4, "mail-a\t1000\tnewer"));
}

test "secret: legacy duplicate rows preserve the earlier app binding" {
    init();
    const src = "#v1\nbound\t1000\tfirst\tGOSSHD.ELF\nbound\t1000\tsecond\n";
    try std.testing.expectEqual(LoadResult.ok, parse(src));
    try std.testing.expectEqual(@as(usize, 1), count());
    try std.testing.expectEqualStrings("GOSSHD.ELF", entries[0].apps[0..entries[0].apps_len]);
    try std.testing.expectEqualStrings("second", entries[0].val[0..entries[0].val_len]);
}

test "secret: generations are not reused across revoke and re-provisioning" {
    init();
    test_persist = true;
    defer test_persist = null;
    const pid = process.create_as("ROTATER.ELF", .{}, .{}, .{}, .{ .uid = process.uid_user }).?;
    const seat = "/host/GOTABWM.ELF";
    try std.testing.expectEqual(SetResult.ok, set_internal(process.uid_user, "mail-a", "old", ""));
    const standing = rotate_ask(pid, process.uid_user, "ROTATER.ELF", 1, "mail-a\t1000\treplay");
    try std.testing.expect(standing == .id);
    const rev = revoke_ask(pid, process.uid_user, "ROTATER.ELF", 1, "mail-a\t1000");
    try std.testing.expect(rev == .id);
    try std.testing.expectEqual(CommitResult.ok, commit(rev.id, seat));
    try std.testing.expectEqual(CommitResult.ok, set_direct(seat, "mail-a\t1000\tnew"));
    const row = find_entry(process.uid_user, "mail-a").?;
    try std.testing.expect(row.generation > 1);
    // The standing compare was staged before deletion. Committing it now
    // must not match the re-provisioned incarnation merely because it is the
    // same (uid,key); the ask retires refused and the replacement survives.
    try std.testing.expectEqual(CommitResult.eagain, commit(standing.id, seat));
    try std.testing.expectEqual(@as(u64, ask_refused), status(standing.id, pid).?);
    try std.testing.expectEqualStrings("new", row.val[0..row.val_len]);
}

test "secret: a binding rewrite invalidates a standing conditional ask" {
    init();
    test_persist = true;
    defer test_persist = null;
    const pid = process.create_as("ROTATER.ELF", .{}, .{}, .{}, .{ .uid = process.uid_user }).?;
    const seat = "/host/GOTABWM.ELF";
    try std.testing.expectEqual(SetResult.ok, set_internal(process.uid_user, "mail-a", "old", ""));
    const r = rotate_ask(pid, process.uid_user, "ROTATER.ELF", 1, "mail-a\t1000\tnew");
    try std.testing.expect(r == .id);
    try std.testing.expectEqual(CommitResult.ok, set_direct(seat, "mail-a\t1000\told\tTOOL.ELF"));
    try std.testing.expectEqual(CommitResult.eagain, commit(r.id, seat));
    try std.testing.expectEqual(@as(u64, ask_refused), status(r.id, pid).?);
}

const PublicationMock = struct {
    var stage: [file_max]u8 = undefined;
    var stage_len: usize = 0;
    var stage_exists: bool = false;
    var live: [file_max]u8 = undefined;
    var live_len: usize = 0;
    var live_exists: bool = false;
    var fail_replace: bool = false;
    var transport_fail_replace: bool = false;
    var apply_then_fail_replace: bool = false;
    var rename_corrupts_live: bool = false;
    var fail_read: bool = false;
    var fail_write_after_accept: bool = false;
    var write_count: usize = 0;
    var replace_count: usize = 0;
    var lease_token: u64 = 0;
    var lease_open: bool = false;
    var write_fence_open: bool = false;
    var stale_write: [file_max]u8 = undefined;
    var stale_write_len: usize = 0;
    var stale_write_pending: bool = false;

    fn reset() void {
        stage_len = 0;
        stage_exists = false;
        live_len = 0;
        live_exists = false;
        fail_replace = false;
        transport_fail_replace = false;
        apply_then_fail_replace = false;
        rename_corrupts_live = false;
        fail_read = false;
        fail_write_after_accept = false;
        write_count = 0;
        replace_count = 0;
        lease_token = 0;
        lease_open = false;
        write_fence_open = false;
        stale_write_len = 0;
        stale_write_pending = false;
    }

    fn write(_: []const u8, data: []const u8) virtio_file.WriteWholeResult {
        write_count += 1;
        @memcpy(stage[0..data.len], data);
        stage_len = data.len;
        stage_exists = true;
        var write_status = virtio_file.st_ok;
        if (fail_write_after_accept) {
            fail_write_after_accept = false;
            @memcpy(stale_write[0..data.len], data);
            stale_write_len = data.len;
            stale_write_pending = true;
            write_fence_open = true;
            write_status = virtio_file.st_host_error;
        }
        return .{
            .status = write_status,
            .fence = if (write_fence_open) .{ .backend = .legacy, .first = 41, .last = 42 } else .{},
        };
    }

    fn uncertain_result() virtio_file.RenameResult {
        return .{
            .status = virtio_file.st_host_error,
            .outcome = .uncertain,
            .lease = if (lease_token != 0) .{ .backend = .legacy, .token = lease_token } else .{},
        };
    }

    fn replace(_: []const u8, _: []const u8) virtio_file.RenameResult {
        replace_count += 1;
        if (fail_replace) return .{ .status = virtio_file.st_host_error, .outcome = .host_reply };
        if (transport_fail_replace) return uncertain_result();
        if (stale_write_pending) {
            @memcpy(stage[0..stale_write_len], stale_write[0..stale_write_len]);
            stage_len = stale_write_len;
            stage_exists = true;
            stale_write_pending = false;
        }
        @memcpy(live[0..stage_len], stage[0..stage_len]);
        live_len = stage_len;
        live_exists = true;
        if (rename_corrupts_live and live_len != 0) live[0] = '!';
        stage_exists = false;
        stage_len = 0;
        if (apply_then_fail_replace) return uncertain_result();
        return .{ .status = virtio_file.st_ok, .outcome = .host_reply };
    }

    fn quiescent(lease: virtio_file.ReplaceLease) bool {
        return lease.token == 0 or lease.token != lease_token or !lease_open;
    }

    fn write_quiescent(fence: virtio_file.WriteFence) bool {
        return fence.first == 0 or !write_fence_open;
    }

    fn read(path: []const u8, out: []u8) ?usize {
        if (fail_read) return null;
        if (std.mem.eql(u8, path, filename)) {
            if (!live_exists or live_len > out.len) return null;
            @memcpy(out[0..live_len], live[0..live_len]);
            return live_len;
        }
        if (std.mem.eql(u8, path, staging_filename)) {
            if (!stage_exists or stage_len > out.len) return null;
            @memcpy(out[0..stage_len], stage[0..stage_len]);
            return stage_len;
        }
        return null;
    }
};

fn install_publication_mock() void {
    PublicationMock.reset();
    test_write_whole = PublicationMock.write;
    test_replace = PublicationMock.replace;
    test_read_whole = PublicationMock.read;
    test_replace_quiescent = PublicationMock.quiescent;
    test_write_quiescent = PublicationMock.write_quiescent;
}

fn clear_publication_mock() void {
    test_write_whole = null;
    test_replace = null;
    test_read_whole = null;
    test_replace_quiescent = null;
    test_write_quiescent = null;
}

test "secret: boot construction makes staging residue secret-class" {
    init();
    trust.init();
    const files = [_]virtio_file.TestFile{};
    virtio_file.set_test_share(&files);
    defer virtio_file.set_test_share(null);
    try std.testing.expect(!init_from_share());
    try std.testing.expectEqual(trust.Verdict.eacces, trust.check(.{ .uid = process.uid_user, .caps = 0 }, .host, staging_filename, .read));
    try std.testing.expectEqual(trust.Verdict.eacces, trust.check(.{ .uid = process.uid_user, .caps = 0 }, .host, staging_filename, .write));
}

test "secret: positive read-back cannot clear an unquiesced replacement lease" {
    init();
    trust.init();
    install_publication_mock();
    defer clear_publication_mock();
    const seat = "/host/GOTABWM.ELF";

    PublicationMock.transport_fail_replace = true;
    PublicationMock.fail_read = true;
    PublicationMock.lease_token = 77;
    PublicationMock.lease_open = true;
    try std.testing.expectEqual(CommitResult.eio, set_direct(seat, "first\t1000\toriginal"));
    try std.testing.expectEqual(@as(usize, 1), PublicationMock.write_count);
    try std.testing.expectEqual(@as(usize, 1), PublicationMock.replace_count);
    try std.testing.expect(pending_publication_len != 0);

    // The first rename's bytes are now visible, but its completion has not
    // been reaped. Positive proof is not quiescence: neither a duplicate
    // rename nor a divergent staging rewrite may be submitted yet.
    @memcpy(PublicationMock.live[0..PublicationMock.stage_len], PublicationMock.stage[0..PublicationMock.stage_len]);
    PublicationMock.live_len = PublicationMock.stage_len;
    PublicationMock.live_exists = true;
    PublicationMock.fail_read = false;
    try std.testing.expectEqual(SaveResult.uncertain, save_to_share());
    try std.testing.expectEqual(@as(usize, 1), PublicationMock.replace_count);
    try std.testing.expect(pending_publication_len != 0);

    try std.testing.expectEqual(CommitResult.eio, set_direct(seat, "second\t1000\tlater"));
    try std.testing.expect(find_entry(process.uid_user, "second") == null);
    try std.testing.expectEqual(@as(usize, 1), PublicationMock.write_count);
    try std.testing.expectEqual(@as(usize, 1), PublicationMock.replace_count);

    PublicationMock.transport_fail_replace = false;
    PublicationMock.lease_open = false;
    try std.testing.expectEqual(CommitResult.ok, set_direct(seat, "second\t1000\tlater"));
    try std.testing.expectEqual(@as(usize, 2), PublicationMock.write_count);
    try std.testing.expectEqual(@as(usize, 2), PublicationMock.replace_count);
    try std.testing.expectEqual(@as(usize, 0), pending_publication_len);
}

test "secret: a late staging write cannot overtake a published image" {
    init();
    trust.init();
    install_publication_mock();
    defer clear_publication_mock();
    const seat = "/host/GOTABWM.ELF";

    PublicationMock.fail_write_after_accept = true;
    try std.testing.expectEqual(CommitResult.eio, set_direct(seat, "first\t1000\toriginal"));
    try std.testing.expectEqual(@as(usize, 1), PublicationMock.write_count);
    try std.testing.expectEqual(@as(usize, 0), PublicationMock.replace_count);

    // The first composite write is still unquiesced when the divergent image
    // arrives. Neither a second write nor a rename may be submitted yet.
    try std.testing.expectEqual(CommitResult.eio, set_direct(seat, "second\t1000\tlater"));
    try std.testing.expectEqual(@as(usize, 1), PublicationMock.write_count);
    try std.testing.expectEqual(@as(usize, 0), PublicationMock.replace_count);
    try std.testing.expect(!PublicationMock.live_exists);

    // Completion of the first write is the fence's quiescence point. After it
    // is reaped, a later full image may overwrite the staging object safely.
    @memcpy(PublicationMock.stage[0..PublicationMock.stale_write_len], PublicationMock.stale_write[0..PublicationMock.stale_write_len]);
    PublicationMock.stage_len = PublicationMock.stale_write_len;
    PublicationMock.stage_exists = true;
    PublicationMock.stale_write_pending = false;
    PublicationMock.write_fence_open = false;
    try std.testing.expectEqual(CommitResult.ok, set_direct(seat, "second\t1000\tlater"));
    try std.testing.expectEqual(@as(usize, 2), PublicationMock.write_count);
    try std.testing.expectEqual(@as(usize, 1), PublicationMock.replace_count);
    try std.testing.expect(std.mem.indexOf(u8, PublicationMock.live[0..PublicationMock.live_len], "second\t1000\tlater") != null);
    try std.testing.expectEqual(@as(usize, 0), pending_write_len);
}

test "secret: a successful staging write still waits for close quiescence" {
    init();
    trust.init();
    install_publication_mock();
    defer clear_publication_mock();
    const seat = "/host/GOTABWM.ELF";

    // write_whole historically ignores CLOSE's status. The fence is what
    // prevents that ignored close from racing the rename of the fixed object.
    PublicationMock.write_fence_open = true;
    try std.testing.expectEqual(CommitResult.eio, set_direct(seat, "closewait\t1000\tfenced"));
    try std.testing.expectEqual(@as(usize, 1), PublicationMock.write_count);
    try std.testing.expectEqual(@as(usize, 0), PublicationMock.replace_count);
    try std.testing.expect(pending_write_len != 0);

    PublicationMock.write_fence_open = false;
    try std.testing.expectEqual(SaveResult.published, save_to_share());
    try std.testing.expectEqual(@as(usize, 1), PublicationMock.write_count);
    try std.testing.expectEqual(@as(usize, 1), PublicationMock.replace_count);
    try std.testing.expectEqual(@as(usize, 0), pending_write_len);
}

test "secret: failed-write residue is rewritten before any rename" {
    init();
    trust.init();
    install_publication_mock();
    defer clear_publication_mock();
    const seat = "/host/GOTABWM.ELF";

    PublicationMock.fail_write_after_accept = true;
    try std.testing.expectEqual(CommitResult.eio, set_direct(seat, "rewrite\t1000\tfsynced"));
    try std.testing.expectEqual(@as(usize, 1), PublicationMock.write_count);
    try std.testing.expectEqual(@as(usize, 0), PublicationMock.replace_count);

    // Even though the late write left byte-exact residue, its composite did
    // not complete successfully. The retry must run write+fsync again rather
    // than renaming residue whose durability leg never succeeded.
    PublicationMock.write_fence_open = false;
    PublicationMock.stale_write_pending = false;
    try std.testing.expectEqual(SaveResult.published, save_to_share());
    try std.testing.expectEqual(@as(usize, 2), PublicationMock.write_count);
    try std.testing.expectEqual(@as(usize, 1), PublicationMock.replace_count);
}

test "secret: rename success requires byte-authenticated live image" {
    init();
    trust.init();
    install_publication_mock();
    defer clear_publication_mock();
    const seat = "/host/GOTABWM.ELF";

    PublicationMock.rename_corrupts_live = true;
    try std.testing.expectEqual(CommitResult.eio, set_direct(seat, "authenticated\t1000\tintended"));
    try std.testing.expectEqual(@as(usize, 1), PublicationMock.write_count);
    try std.testing.expectEqual(@as(usize, 1), PublicationMock.replace_count);
    try std.testing.expect(pending_publication_len != 0);
    try std.testing.expect(find_entry(process.uid_user, "authenticated") != null);

    PublicationMock.rename_corrupts_live = false;
    try std.testing.expectEqual(SaveResult.published, save_to_share());
    try std.testing.expectEqual(@as(usize, 2), PublicationMock.write_count);
    try std.testing.expectEqual(@as(usize, 2), PublicationMock.replace_count);
    try std.testing.expect(std.mem.indexOf(u8, PublicationMock.live[0..PublicationMock.live_len], "authenticated\t1000\tintended") != null);
    try std.testing.expectEqual(@as(usize, 0), pending_publication_len);
}

test "secret: atomic publication failure keeps the previously published file" {
    init();
    trust.init();
    install_publication_mock();
    defer clear_publication_mock();
    try std.testing.expectEqual(SetResult.ok, set_internal(process.uid_user, "first", "one", ""));
    try std.testing.expectEqual(SaveResult.published, save_to_share());
    const before_len = PublicationMock.live_len;
    try std.testing.expect(before_len != 0);
    try std.testing.expectEqual(SetResult.ok, set_internal(process.uid_user, "second", "two", ""));
    PublicationMock.fail_replace = true;
    try std.testing.expectEqual(SaveResult.unpublished, save_to_share());
    try std.testing.expectEqual(before_len, PublicationMock.live_len);
    try std.testing.expect(std.mem.indexOf(u8, PublicationMock.live[0..PublicationMock.live_len], "second") == null);
    try std.testing.expect(std.mem.indexOf(u8, PublicationMock.live[0..PublicationMock.live_len], "first") != null);
    // Reloading the still-published file sees the pre-failure store, not a
    // torn write or the rolled-back in-memory mutation.
    try std.testing.expectEqual(LoadResult.ok, parse(PublicationMock.live[0..PublicationMock.live_len]));
    try std.testing.expectEqual(@as(usize, 1), count());
    try std.testing.expectEqualStrings("first", entries[0].key[0..entries[0].key_len]);
}

test "secret: the frozen legacy view stays at eight rows" {
    init();
    var i: usize = 0;
    while (i < 10) : (i += 1) {
        var nb: [16]u8 = undefined;
        const name = std.fmt.bufPrint(&nb, "k{d}", .{i}) catch unreachable;
        try std.testing.expectEqual(SetResult.ok, set_internal(process.uid_user, name, "v", ""));
    }
    var recs: [max_secret_entries]SecretRecord = undefined;
    try std.testing.expectEqual(@as(usize, page_records), records_for(.{ .uid = process.uid_user }, &recs));
    try std.testing.expectEqualStrings("k7", recs[7].key[0..recs[7].key_len]);
}

test "secret: write lines reject row delimiters" {
    try std.testing.expect(!validWriteLine("k\t1000\tone\nmalicious\t1000\ttwo"));
    try std.testing.expect(!validWriteLine("k\t1000\tone\rmalicious"));
    try std.testing.expect(validWriteLine("k\t1000\tone"));
}

test "secret: the generation watermark survives the v2 file round-trip" {
    init();
    try std.testing.expectEqual(LoadResult.ok, parse("#v1\nmail-a\t1000\told\t\t7\n"));
    var buf: [file_max]u8 = undefined;
    const n = serialize(&buf);
    try std.testing.expect(std.mem.indexOf(u8, buf[0..n], "#generation\t7\n") != null);
    try std.testing.expectEqual(LoadResult.ok, parse(buf[0..n]));
    try std.testing.expectEqual(SetResult.ok, set_internal(process.uid_user, "mail-a", "new", ""));
    const row = find_entry(process.uid_user, "mail-a").?;
    try std.testing.expectEqual(@as(u64, 8), row.generation);
}

test "secret: a failed revoke restores the original page order" {
    init();
    test_persist = false;
    defer test_persist = null;
    const pid = process.create_as("ROTATER.ELF", .{}, .{}, .{}, .{ .uid = process.uid_user }).?;
    try std.testing.expectEqual(LoadResult.ok, parse("#v1\na\t1000\t1\nb\t1000\t2\nc\t1000\t3\n"));
    const r = revoke_ask(pid, process.uid_user, "ROTATER.ELF", 1, "b\t1000");
    try std.testing.expect(r == .id);
    try std.testing.expectEqual(CommitResult.eio, commit(r.id, "/host/GOTABWM.ELF"));
    var buf: [file_max]u8 = undefined;
    const n = serialize(&buf);
    try std.testing.expect(std.mem.indexOf(u8, buf[0..n], "a\t1000\t1\nb\t1000\t2\nc\t1000\t3\n") != null);
    for (std.mem.asBytes(&undo_entries)) |b| try std.testing.expectEqual(@as(u8, 0), b);
}

test "secret: shortening overwrite clears the old value tail" {
    init();
    try std.testing.expectEqual(SetResult.ok, set_internal(process.uid_user, "k", "abcdefghijklmnopqrstuvwxyz", ""));
    try std.testing.expectEqual(SetResult.ok, set_internal(process.uid_user, "k", "short", ""));
    const e = find_entry(process.uid_user, "k").?;
    try std.testing.expectEqualStrings("short", e.val[0..e.val_len]);
    for (e.val[e.val_len..]) |b| try std.testing.expectEqual(@as(u8, 0), b);
}

test "secret: app-bound rows hide generation verdicts and revalidate eligibility" {
    trust.init();
    init();
    test_persist = true;
    defer test_persist = null;
    try std.testing.expectEqual(trust.LoadResult.ok, trust.load("#v1\nGOSSHD.ELF\t644\t0\t-\nEVIL.ELF\t644\t1000\t-\n"));
    try std.testing.expectEqual(SetResult.ok, set_internal(process.uid_user, "ssh-host", "old", "GOSSHD.ELF"));
    const evil = process.create_as("EVIL.ELF", .{}, .{}, .{}, .{ .uid = process.uid_user }).?;
    try std.testing.expectEqual(AskResult{ .err = .enoent }, rotate_ask(evil, process.uid_user, "EVIL.ELF", 1, "ssh-host\t1000\tnew"));
    try std.testing.expectEqual(AskResult{ .err = .enoent }, revoke_ask(evil, process.uid_user, "EVIL.ELF", 1, "ssh-host\t1000"));

    const good = process.create_as("GOSSHD.ELF", .{}, .{}, .{}, .{ .uid = process.uid_user }).?;
    const r = rotate_ask(good, process.uid_user, "GOSSHD.ELF", 1, "ssh-host\t1000\tnew");
    try std.testing.expect(r == .id);
    var meta: [ask_meta_max]u8 = undefined;
    const meta_n = ask_line(0, &meta).?;
    try std.testing.expect(std.mem.indexOf(u8, meta[0..meta_n], "\treplace\tGOSSHD.ELF") != null);
    // Ownership is part of the binding: removing it while consent stands
    // makes the staged ask impossible, so commit retires it as refused.
    trust.init();
    try std.testing.expectEqual(trust.LoadResult.ok, trust.load("#v1\n"));
    try std.testing.expectEqual(CommitResult.eagain, commit(r.id, "/host/GOTABWM.ELF"));
    try std.testing.expectEqual(@as(u64, ask_refused), status(r.id, good).?);
    try std.testing.expectEqualStrings("old", entries[0].val[0..entries[0].val_len]);
}

test "secret: v1 acceptance is canonicalizing, not byte-preserving, outside canonical LF" {
    init();
    const noncanonical = "#v1\r\nname\t01000\tvalue\r\n";
    try std.testing.expectEqual(LoadResult.ok, parse(noncanonical));
    var buf: [file_max]u8 = undefined;
    const n = serialize(&buf);
    try std.testing.expectEqualStrings("#v1\nname\t1000\tvalue\n", buf[0..n]);
    try std.testing.expect(n != noncanonical.len);
}

test "secret: #generation is still a valid canonical v1 key" {
    init();
    try std.testing.expectEqual(LoadResult.ok, parse("#v1\n#generation\t1000\tvalue\n"));
    try std.testing.expectEqual(@as(usize, 1), count());
    var recs: [max_secret_entries]SecretRecord = undefined;
    try std.testing.expectEqual(@as(usize, 1), records_for(.{ .uid = process.uid_user }, &recs));
    try std.testing.expectEqualStrings("#generation", recs[0].key[0..recs[0].key_len]);
    try std.testing.expectEqualStrings("value", recs[0].val[0..recs[0].val_len]);
}

test "secret: revoking a legacy row publishes the generation watermark" {
    init();
    test_persist = true;
    defer test_persist = null;
    const pid = process.create_as("ROTATER.ELF", .{}, .{}, .{}, .{ .uid = process.uid_user }).?;
    try std.testing.expectEqual(LoadResult.ok, parse("#v1\nlegacy\t1000\tvalue\n"));
    const r = revoke_ask(pid, process.uid_user, "ROTATER.ELF", 1, "legacy\t1000");
    try std.testing.expect(r == .id);
    try std.testing.expectEqual(CommitResult.ok, commit(r.id, "/host/GOTABWM.ELF"));
    try std.testing.expectEqual(@as(usize, 0), count());

    var buf: [file_max]u8 = undefined;
    const n = serialize(&buf);
    try std.testing.expect(std.mem.indexOf(u8, buf[0..n], "#generation\t1\n") != null);
    // Simulated reboot: only the durable bytes survive. Re-provisioning the
    // same key must continue after the watermark, not reopen generation 1.
    try std.testing.expectEqual(LoadResult.ok, parse(buf[0..n]));
    try std.testing.expectEqual(SetResult.ok, set_internal(process.uid_user, "legacy", "new", ""));
    const row = find_entry(process.uid_user, "legacy").?;
    try std.testing.expectEqual(@as(u64, 2), row.generation);
}

test "secret: ambiguous replacement that landed reconciles as published" {
    init();
    trust.init();
    install_publication_mock();
    defer clear_publication_mock();
    PublicationMock.apply_then_fail_replace = true;

    try std.testing.expectEqual(CommitResult.ok, set_direct("/host/GOTABWM.ELF", "rotated\t1000\tnew-value"));
    const row = find_entry(process.uid_user, "rotated").?;
    try std.testing.expectEqualStrings("new-value", row.val[0..row.val_len]);
    try std.testing.expect(PublicationMock.live_exists);
    try std.testing.expect(std.mem.indexOf(u8, PublicationMock.live[0..PublicationMock.live_len], "rotated\t1000\tnew-value") != null);
}

test "secret: unverifiable replacement keeps the possibly committed mutation" {
    init();
    trust.init();
    install_publication_mock();
    defer clear_publication_mock();
    PublicationMock.transport_fail_replace = true;
    PublicationMock.fail_read = true;

    try std.testing.expectEqual(CommitResult.eio, set_direct("/host/GOTABWM.ELF", "maybe\t1000\tnew-value"));
    // Security-conservative uncertainty handling: the row is not resurrected
    // or rolled back on a guess, because the rename may already have landed.
    const row = find_entry(process.uid_user, "maybe").?;
    try std.testing.expectEqualStrings("new-value", row.val[0..row.val_len]);
}

test "secret: retrying an uncertain rotate publishes without reapplying it" {
    init();
    trust.init();
    install_publication_mock();
    defer clear_publication_mock();
    const pid = process.create_as("ROTATER.ELF", .{}, .{}, .{}, .{ .uid = process.uid_user }).?;
    const seat = "/host/GOTABWM.ELF";
    try std.testing.expectEqual(SetResult.ok, set_internal(process.uid_user, "mail-a", "old", ""));
    const r = rotate_ask(pid, process.uid_user, "ROTATER.ELF", 1, "mail-a\t1000\tnew");
    try std.testing.expect(r == .id);

    PublicationMock.transport_fail_replace = true;
    PublicationMock.fail_read = true;
    try std.testing.expectEqual(CommitResult.eio, commit(r.id, seat));
    var row = find_entry(process.uid_user, "mail-a").?;
    try std.testing.expectEqual(@as(u64, 2), row.generation);
    try std.testing.expectEqualStrings("new", row.val[0..row.val_len]);

    PublicationMock.transport_fail_replace = false;
    PublicationMock.fail_read = false;
    try std.testing.expectEqual(CommitResult.ok, commit(r.id, seat));
    row = find_entry(process.uid_user, "mail-a").?;
    // The retry republished the already-applied rotation. It did not rotate
    // a second time merely because the first transport outcome was unknown.
    try std.testing.expectEqual(@as(u64, 2), row.generation);
    // The retry reused the intact identical staging object instead of
    // truncating it beneath the first, possibly still in-flight rename.
    try std.testing.expectEqual(@as(usize, 1), PublicationMock.write_count);
    try std.testing.expectEqual(@as(u64, ask_committed), status(r.id, pid).?);
}

test "secret: a divergent store image waits behind an unresolved replacement" {
    init();
    trust.init();
    install_publication_mock();
    defer clear_publication_mock();
    const seat = "/host/GOTABWM.ELF";

    PublicationMock.transport_fail_replace = true;
    PublicationMock.fail_read = true;
    try std.testing.expectEqual(CommitResult.eio, set_direct(seat, "first\t1000\toriginal"));
    try std.testing.expectEqual(@as(usize, 1), PublicationMock.write_count);
    try std.testing.expectEqual(@as(usize, 1), PublicationMock.replace_count);
    try std.testing.expect(pending_publication_len != 0);

    PublicationMock.transport_fail_replace = false;
    PublicationMock.fail_read = false;
    // The new mutation is rolled back because its different store image was
    // never submitted; it must not overwrite or race the staging object
    // while the first replacement is unresolved.
    try std.testing.expectEqual(CommitResult.eio, set_direct(seat, "second\t1000\tlater"));
    try std.testing.expect(find_entry(process.uid_user, "second") == null);
    try std.testing.expect(find_entry(process.uid_user, "first") != null);
    try std.testing.expectEqual(@as(usize, 1), PublicationMock.write_count);
    try std.testing.expectEqual(@as(usize, 1), PublicationMock.replace_count);

    // Simulate the late first rename landing. Once read-back proves that
    // outcome, the newer image may publish normally.
    @memcpy(PublicationMock.live[0..PublicationMock.stage_len], PublicationMock.stage[0..PublicationMock.stage_len]);
    PublicationMock.live_len = PublicationMock.stage_len;
    PublicationMock.live_exists = true;
    PublicationMock.stage_exists = false;
    PublicationMock.stage_len = 0;
    try std.testing.expectEqual(CommitResult.ok, set_direct(seat, "second\t1000\tlater"));
    try std.testing.expectEqual(@as(usize, 2), PublicationMock.write_count);
    try std.testing.expectEqual(@as(usize, 2), PublicationMock.replace_count);
    try std.testing.expectEqual(@as(usize, 0), pending_publication_len);
    try std.testing.expect(std.mem.indexOf(u8, PublicationMock.live[0..PublicationMock.live_len], "first\t1000\toriginal") != null);
    try std.testing.expect(std.mem.indexOf(u8, PublicationMock.live[0..PublicationMock.live_len], "second\t1000\tlater") != null);
}

test "secret: sealed write grammar stays out of the plaintext serialization" {
    init();
    test_persist = true;
    defer test_persist = null;
    const seat = "/host/GOTABWM.ELF";

    try std.testing.expectEqual(CommitResult.ok, set_direct(seat, "sealed-test\t1000\tsealed-value\t\t\tsealed"));
    const row = find_entry(process.uid_user, "sealed-test").?;
    try std.testing.expectEqual(StorageClass.sealed, row.class);

    var bootbuf: [file_max]u8 = undefined;
    const bn = serialize(&bootbuf);
    try std.testing.expect(std.mem.indexOf(u8, bootbuf[0..bn], "sealed-test") == null);
    var sealbuf: [file_max]u8 = undefined;
    const sn = serializeSealed(&sealbuf);
    try std.testing.expect(std.mem.indexOf(u8, sealbuf[0..sn], "sealed-test\t1000\tsealed-value") != null);
    try std.testing.expect(std.mem.indexOf(u8, sealbuf[0..sn], "\tsealed\n") != null);

    // A live row cannot be silently rehomed; an omitted class means boot and
    // therefore mismatches the sealed row it names.
    try std.testing.expectEqual(CommitResult.einval, set_direct(seat, "sealed-test\t1000\tother"));
}

test "secret: keychain and plaintext homes reject cross-class rows" {
    init();
    try std.testing.expectEqual(LoadResult.ok, parse("#v1\nboot-row\t1000\tboot-value\nplain-sealed\t1000\tno\t\t1\tsealed\n"));
    try std.testing.expect(find_entry(process.uid_user, "boot-row") != null);
    try std.testing.expect(find_entry(process.uid_user, "plain-sealed") == null);

    try std.testing.expectEqual(LoadResult.ok, parseHome("#v1\nsealed-row\t1000\tsealed-value\t\t1\tsealed\nboot-in-keychain\t1000\tno\n", .sealed, false));
    const row = find_entry(process.uid_user, "sealed-row").?;
    try std.testing.expectEqual(StorageClass.sealed, row.class);
    try std.testing.expect(find_entry(process.uid_user, "boot-in-keychain") == null);
}

test "secret: keychain blob hides rows and rejects tampering" {
    init();
    keychain_key = @splat(0x5a);
    keychain_key_ready = true;
    defer {
        wipeBytes(&keychain_key);
        keychain_key_ready = false;
    }
    const rows = "#v1\nhide-me\t1000\ttamper-evident-value\t\t1\tsealed\n";
    var blob: [keychain_blob_len]u8 = undefined;
    try std.testing.expect(packKeychain(rows, &blob));
    try std.testing.expect(std.mem.indexOf(u8, &blob, "hide-me") == null);
    try std.testing.expect(std.mem.indexOf(u8, &blob, "tamper-evident-value") == null);

    var plain: [file_max]u8 = undefined;
    const n = openKeychain(&blob, &plain).?;
    try std.testing.expectEqualStrings(rows, plain[0..n]);

    blob[keychain_blob_len - 1] ^= 1;
    try std.testing.expect(openKeychain(&blob, &plain) == null);
}

test "secret: cross-home duplicate fails closed instead of preferring plaintext" {
    init();
    try std.testing.expectEqual(LoadResult.ok, parse("#v1\ntwin\t1000\tplaintext\n"));
    const reader: Reader = .{ .uid = process.uid_user };
    try std.testing.expectEqual(@as(usize, 1), count_for(reader));

    try std.testing.expectEqual(LoadResult.ok, parseHome("#v1\ntwin\t1000\tsealed\t\t1\tsealed\n", .sealed, false));
    const row = find_entry(process.uid_user, "twin").?;
    try std.testing.expect(row.conflicted);
    try std.testing.expectEqual(StorageClass.boot, row.class);
    try std.testing.expectEqual(@as(usize, 0), count_for(reader));
}
