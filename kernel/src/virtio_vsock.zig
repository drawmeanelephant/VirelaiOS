//! VirelaiOS virtio-vsock transport (M115a, issue #2460) — the probe for a
//! restore-safe guest↔host channel.
//!
//! The VZ device is Apple's standard `VZVirtioSocketDevice` — a modern
//! virtio-pci vsock device (VID 0x1af4, virtio device ID 19, DID 0x1053 per
//! the 0x1040 + device-id scheme shared by console/blk/net/gpu/snd/fs),
//! attached by the runner's `--vsock` flag. Unlike the custom-virtio spike
//! devices, `validateSaveRestoreSupport` accepts it (observed; see
//! docs/hardware-contract.md), so it is the candidate control channel for
//! the M115 suspend/snapshot arc — provided a guest connect still lands on
//! a host listener after `restoreMachineStateFrom`.
//!
//! The card needs ONE measured fact — a guest-initiated stream connect to a
//! host port reaching the host listener — so this driver is deliberately
//! minimal: PCI discovery pre-exit, three split rings (rx/tx/event) armed
//! post-MMU (the claim-6420 discipline: VZ resets virtio devices at
//! ExitBootServices, so the whole status/feature/queue sequence re-runs on
//! the pre-exit-resolved addresses), and a synchronous `connect` that
//! pushes one VIRTIO_VSOCK_OP_REQUEST on the tx queue and polls the rx
//! ring for the peer's OP_RESPONSE (accepted) or OP_RST (refused). No data
//! plane, no credit accounting, no connection table — one outstanding
//! connect at a time is the probe surface.
//!
//! No libc, no POSIX, no allocation, no interrupts.

const std = @import("std");
const mmio = @import("mmio.zig");
const mmu = @import("mmu.zig");
const pci = @import("pci.zig");
const spinlock = @import("spinlock.zig");
const evidence = @import("evidence.zig");

/// Modern virtio-pci DID for virtio device ID 19 (vsock): 0x1040 + 19.
pub const virtio_vsock_did: u32 = 0x1053;

/// The host end of every vsock connect (virtio spec §5.10: VMADDR_CID_HOST).
pub const host_cid: u64 = 2;

/// The runner's default `--vsock-port`; a connect lands only where VZ has
/// a `VZVirtioSocketListener` armed (any other port answers RST).
pub const default_port: u32 = 1208;

// virtio_vsock_hdr field offsets (44 bytes, all little-endian, §5.10.6.2).
const hdr_src_cid: usize = 0;
const hdr_dst_cid: usize = 8;
const hdr_src_port: usize = 16;
const hdr_dst_port: usize = 20;
const hdr_len: usize = 24;
const hdr_type: usize = 28;
const hdr_op: usize = 30;
const hdr_flags: usize = 32;
const hdr_buf_alloc: usize = 36;
const hdr_fwd_cnt: usize = 40;
const hdr_size: usize = 44;

const op_request: u16 = 1;
const op_response: u16 = 2;
const op_rst: u16 = 3;
const op_shutdown: u16 = 4;
const op_rw: u16 = 5;
const op_credit_update: u16 = 6;
const type_stream: u16 = 1;

/// SHUTDOWN flags field bits (§5.10.6.4): bit 0 = peer should stop
/// receiving (our RX), bit 1 = peer should stop sending (their TX).
const flag_shutdown_rx: u32 = 1;
const flag_shutdown_tx: u32 = 2;

/// rx buffers carry the peer's hdr + payload. The probe exchanges 44-byte
/// control packets only, but a host DATA packet could arrive on an open
/// connection, so the posted buffers stay message-sized.
const rx_buf_size: usize = 2048;
const rx_buf_count: usize = 4;
/// virtio_vsock_event is 8 bytes (§5.10.6.5); the buffers stay larger so a
/// surprising event shape is captured rather than truncated.
const ev_buf_size: usize = 64;
const ev_buf_count: usize = 2;

/// Credit the peer is told it may send (`buf_alloc` in the request header).
/// The probe transfers no payload; the value only needs to be honest.
const rx_credit: u32 = rx_buf_size * rx_buf_count;

/// Poll budget for one connect handshake — the fs channel's ~1.5-2 s
/// budget, so a loaded host's slow accept is not reported as a refusal.
const poll_budget: usize = 320_000_000;

const descriptor_count: usize = 8;
const max_queue: u16 = @intCast(descriptor_count);

const VirtqDesc = extern struct {
    addr: u64,
    len: u32,
    flags: u16,
    next: u16,
};

const VirtqAvail = extern struct {
    flags: u16,
    idx: u16,
    ring: [descriptor_count]u16,
    used_event: u16,
};

const VirtqUsedElem = extern struct {
    id: u32,
    len: u32,
};

const VirtqUsed = extern struct {
    flags: u16,
    idx: u16,
    ring: [descriptor_count]VirtqUsedElem,
    avail_event: u16,
};

const Queue = struct {
    desc: [descriptor_count]VirtqDesc align(64) = undefined,
    avail: VirtqAvail align(64) = undefined,
    used: VirtqUsed align(64) = undefined,
    last_used: u16 align(64) = 0,
    size: u16 = 0,
    notify_off: u16 = 0,
};

const flag_write: u16 = 2; // VIRTQ_DESC_F_WRITE (device writes the buffer)

/// Connect verdict — the three honest outcomes of one OP_REQUEST.
pub const ConnectResult = enum {
    /// The peer answered OP_RESPONSE; the host listener accepted.
    connected,
    /// The peer answered OP_RST — no listener on that port (or refused).
    refused,
    /// No response inside the poll budget — the packet never landed (the
    /// post-restore degraded case M115a measures).
    timeout,
};

pub var vs_dev: u32 = 32; // PCI device number (32 = absent)
pub var vs_common: u64 = 0; // common-config address (BAR + cap offset)
pub var vs_notify: u64 = 0; // notify region base
pub var vs_device_cfg: u64 = 0; // device-config address (guest_cid at +0)
pub var vs_notify_mult: u32 = 0;
pub var vs_ready: bool = false; // transport armed, connect usable
pub var vs_guest_cid: u64 = 0;
pub var vs_fail_stage: u8 = 0; // init() failure point, for evidence
pub var vs_last_src_port: u32 = 0; // source port of the last connect()
/// Counted drop (issue #3398): an OP_RW packet whose device-written
/// claims (`used.len`, header `len`) do not fit the physical rx slot.
/// The slot is reposted and the drain continues — never memcpy'd.
pub var rx_dropped_bad_len: u64 = 0;

var vs_common_bar: u64 = 0;
var vs_notify_bar: u64 = 0;
var vs_device_bar: u64 = 0;

var rx_queue: Queue = undefined; // queue 0: device → guest
var tx_queue: Queue = undefined; // queue 1: guest → device
var ev_queue: Queue = undefined; // queue 2: transport events

var rx_bufs: [rx_buf_count][rx_buf_size]u8 align(64) = undefined;
var ev_bufs: [ev_buf_count][ev_buf_size]u8 align(64) = undefined;
/// Header + one message-sized payload per tx descriptor. The device reads
/// asynchronously, so concurrent ctl/input traffic must never overwrite one
/// shared staging buffer before the used ring retires it.
var tx_bufs: [descriptor_count][hdr_size + rx_buf_size]u8 align(64) = undefined;
var tx_inuse: [descriptor_count]bool = @splat(false);
var tx_inflight: u16 = 0;
/// Test-only fixed-header scratch (the wire layout test predates per-slot
/// tx buffers).
var tx_buf: [hdr_size + rx_buf_size]u8 align(64) = undefined;
var tx_lock: spinlock.Spinlock = spinlock.Spinlock.init();
var rx_lock: spinlock.Spinlock = spinlock.Spinlock.init();
var connect_lock: spinlock.Spinlock = spinlock.Spinlock.init();

/// Ephemeral guest source ports, bumping per connect so consecutive
/// `vsock <port>` commands are distinct connections to the host.
var next_src_port: u32 = 30000;

fn common_read8(offset: u32) u8 {
    return mmio.mmio_read8(vs_common + offset);
}

fn common_write8(offset: u32, value: u8) void {
    mmio.mmio_write8(vs_common + offset, value);
}

fn common_read16(offset: u32) u16 {
    return mmio.mmio_read16(vs_common + offset);
}

fn common_write16(offset: u32, value: u16) void {
    mmio.mmio_write16(vs_common + offset, value);
}

fn common_read32(offset: u32) u32 {
    return mmio.mmio_read32(vs_common + offset);
}

fn common_write32(offset: u32, value: u32) void {
    mmio.mmio_write32(vs_common + offset, value);
}

fn read16(bytes: []const u8, off: usize) u16 {
    return @as(u16, bytes[off]) | @as(u16, bytes[off + 1]) << 8;
}

fn read32(bytes: []const u8, off: usize) u32 {
    return @as(u32, read16(bytes, off)) | @as(u32, read16(bytes, off + 2)) << 16;
}

fn read64(bytes: []const u8, off: usize) u64 {
    return @as(u64, read32(bytes, off)) | @as(u64, read32(bytes, off + 4)) << 32;
}

fn write16(bytes: []u8, off: usize, value: u16) void {
    bytes[off] = @truncate(value);
    bytes[off + 1] = @truncate(value >> 8);
}

fn write32(bytes: []u8, off: usize, value: u32) void {
    write16(bytes, off, @truncate(value));
    write16(bytes, off + 2, @truncate(value >> 16));
}

fn write64(bytes: []u8, off: usize, value: u64) void {
    write32(bytes, off, @truncate(value));
    write32(bytes, off + 4, @truncate(value >> 32));
}

/// Resolve `dev`'s BARs and the virtio common/notify/device-config
/// capabilities. PRE-EXIT only (config-space reads hang post-exit,
/// claim 0013). Mirrors virtio_fs.resolve_device: vsock's device config
/// is the 8-byte guest_cid, so the device cap must cover it.
fn resolve_device(dev: u32) bool {
    var bars: [6]u64 = @splat(0);
    var bi: usize = 0;
    while (bi < 6) : (bi += 1) {
        const low = pci.pci_read32(pci.pci_ecam, 0, dev, 0, 0x10 + @as(u32, @intCast(bi)) * 4);
        if ((low & 1) != 0) continue; // I/O space — ignored
        bars[bi] = low & ~@as(u32, 0xf);
        if (((low >> 1) & 0x3) == 2 and bi + 1 < 6) { // 64-bit BAR
            const high = pci.pci_read32(pci.pci_ecam, 0, dev, 0, 0x10 + @as(u32, @intCast(bi + 1)) * 4);
            bars[bi] |= @as(u64, high) << 32;
            bi += 1;
        }
    }

    var common_bar: u32 = 0xff;
    var common_off: u32 = 0;
    var notify_bar: u32 = 0xff;
    var notify_off: u32 = 0;
    var device_bar: u32 = 0xff;
    var device_off: u32 = 0;
    var device_len: u32 = 0;
    var mult: u32 = 0;
    var cap = pci.pci_read32(pci.pci_ecam, 0, dev, 0, 0x34) & 0xff;
    var count: usize = 0;
    while (cap != 0 and cap < 0x100 and (cap & 3) == 0 and count < 16) : (count += 1) {
        const header = pci.pci_read32(pci.pci_ecam, 0, dev, 0, cap);
        const id = header & 0xff;
        const next = (header >> 8) & 0xff;
        if (id == 0x09) {
            const kind = (header >> 24) & 0xff;
            const bar = pci.pci_read32(pci.pci_ecam, 0, dev, 0, cap + 4) & 0xff;
            const offset = pci.pci_read32(pci.pci_ecam, 0, dev, 0, cap + 8);
            const length = pci.pci_read32(pci.pci_ecam, 0, dev, 0, cap + 12);
            switch (kind) {
                1 => {
                    common_bar = bar;
                    common_off = offset;
                },
                2 => {
                    notify_bar = bar;
                    notify_off = offset;
                    mult = pci.pci_read32(pci.pci_ecam, 0, dev, 0, cap + 16);
                },
                4 => {
                    device_bar = bar;
                    device_off = offset;
                    device_len = length;
                },
                else => {},
            }
        }
        cap = next;
    }
    if (common_bar >= bars.len or notify_bar >= bars.len or
        device_bar >= bars.len or device_len < 8) return false;
    vs_common = bars[common_bar] + common_off;
    vs_notify = bars[notify_bar] + notify_off;
    vs_device_cfg = bars[device_bar] + device_off;
    vs_common_bar = bars[common_bar];
    vs_notify_bar = bars[notify_bar];
    vs_device_bar = bars[device_bar];
    vs_notify_mult = mult;
    return true;
}

/// PRE-EXIT PCI-only discovery. False means no VZVirtioSocketDevice — the
/// default boot attaches none, so nothing is printed and the output stays
/// byte-identical.
pub fn probe() bool {
    vs_ready = false;
    vs_dev = 32;
    if (pci.pci_ecam == 0) return false;
    var dev: u32 = 0;
    while (dev < 32) : (dev += 1) {
        const id = pci.pci_read32(pci.pci_ecam, 0, dev, 0, 0);
        if ((id & 0xffff) != 0x1af4 or id >> 16 != virtio_vsock_did) continue;
        vs_dev = dev;
        if (!resolve_device(dev)) {
            vs_dev = 32;
            return false;
        }
        return true;
    }
    return false;
}

/// The device's BAR windows for the post-MMU identity map (deduplicated —
/// VZ may pack several capabilities into one BAR).
pub fn add_device_windows(out: []mmu.DeviceWindow) usize {
    var count: usize = 0;
    const bases = [_]u64{ vs_common_bar, vs_notify_bar, vs_device_bar };
    for (bases, 0..) |base, i| {
        if (base == 0) continue;
        var duplicate = false;
        for (bases[0..i]) |prior| {
            if (prior == base) duplicate = true;
        }
        if (duplicate or count >= out.len) continue;
        out[count] = .{ .base = base, .len = 0x10000 };
        count += 1;
    }
    return count;
}

/// Device status (common cfg + 0x14); 0xff when never discovered.
pub fn vs_status() u8 {
    if (vs_common == 0) return 0xff;
    return common_read8(0x14);
}

fn highest_power_of_two_at_most(n: u16) u16 {
    var size: u16 = 1;
    while (size <= n / 2 and size < max_queue) size *= 2;
    return size;
}

/// Program one split ring (queue_select → size → GPA triple → enable) and
/// record its notify offset. Returns false on an absent/dead queue.
fn init_ring(q: *Queue, queue_index: u16, wanted: u16) bool {
    common_write16(0x16, queue_index);
    const device_size = common_read16(0x18);
    if (device_size == 0) return false;
    const size = @min(highest_power_of_two_at_most(device_size), wanted);
    if (size == 0) return false;
    q.* = .{};
    q.size = size;
    for (&q.desc) |*d| d.* = .{ .addr = 0, .len = 0, .flags = 0, .next = 0 };
    q.avail = .{ .flags = 0, .idx = 0, .ring = @as([descriptor_count]u16, @splat(@as(u16, 0))), .used_event = 0 };
    q.used = .{ .flags = 0, .idx = 0, .ring = @as([descriptor_count]VirtqUsedElem, @splat(@as(VirtqUsedElem, .{ .id = 0, .len = 0 }))), .avail_event = 0 };
    mmu.clean_dcache_range(@intFromPtr(&q.used), @sizeOf(VirtqUsed));
    const desc = mmu.to_phys(@intFromPtr(&q.desc));
    const avail = mmu.to_phys(@intFromPtr(&q.avail));
    const used = mmu.to_phys(@intFromPtr(&q.used));
    mmio.mmio_write32(vs_common + 0x20, @truncate(desc));
    mmio.mmio_write32(vs_common + 0x24, @truncate(desc >> 32));
    mmio.mmio_write32(vs_common + 0x28, @truncate(avail));
    mmio.mmio_write32(vs_common + 0x2c, @truncate(avail >> 32));
    mmio.mmio_write32(vs_common + 0x30, @truncate(used));
    mmio.mmio_write32(vs_common + 0x34, @truncate(used >> 32));
    common_write16(0x18, size);
    common_write16(0x1c, 1);
    q.notify_off = common_read16(0x1e);
    return common_read16(0x1c) == 1;
}

/// Offer one WRITE buffer to a device→guest queue (rx or event).
fn post_buffer(q: *Queue, buf: []u8, desc_index: u16) void {
    q.desc[desc_index] = .{
        .addr = mmu.to_phys(@intFromPtr(buf.ptr)),
        .len = @intCast(buf.len),
        .flags = flag_write,
        .next = 0,
    };
    q.avail.ring[q.avail.idx % q.size] = desc_index;
    q.avail.idx +%= 1;
}

fn kick(q: *const Queue, queue_index: u16) void {
    mmu.clean_dcache_range(@intFromPtr(&q.desc), @sizeOf([descriptor_count]VirtqDesc));
    mmu.clean_dcache_range(@intFromPtr(&q.avail), @sizeOf(VirtqAvail));
    mmio.mmio_write16(vs_notify + @as(u64, q.notify_off) * vs_notify_mult, queue_index);
}

/// POST-MMU arm (the claim-6420 discipline: VZ resets virtio devices at
/// ExitBootServices — the block device's status reads 0 post-exit — so the
/// whole reset → features → queues → DRIVER_OK sequence runs again on the
/// pre-exit-resolved capability addresses). Programs rx/tx/event and posts
/// the rx + event buffers the host needs to be able to fill before any
/// connect answer can land.
pub fn init() bool {
    vs_ready = false;
    vs_fail_stage = 1; // reset
    if (vs_dev >= 32 or vs_common == 0) return false;
    common_write8(0x14, 0);
    var spins: usize = 0;
    while (common_read8(0x14) != 0) : (spins += 1) {
        if (spins >= 1_000_000) return false;
    }
    common_write8(0x14, 1 | 2); // ACKNOWLEDGE | DRIVER

    vs_fail_stage = 2; // feature negotiation
    common_write32(0x00, 0);
    const feature_lo = common_read32(0x04);
    common_write32(0x00, 1);
    const feature_hi = common_read32(0x04);
    if ((feature_hi & 1) == 0) return false; // VIRTIO_F_VERSION_1
    // Accept STREAM (bit 0) when offered — the only packet shape this
    // probe sends — plus VERSION_1. SEQPACKET is left unclaimed.
    common_write32(0x08, 0);
    common_write32(0x0c, feature_lo & 1);
    common_write32(0x08, 1);
    common_write32(0x0c, 1);
    common_write8(0x14, 1 | 2 | 8); // FEATURES_OK
    if ((common_read8(0x14) & 8) == 0) return false;

    vs_fail_stage = 3; // queue bring-up (rx, tx, event)
    if (!init_ring(&rx_queue, 0, max_queue)) return false;
    if (!init_ring(&tx_queue, 1, max_queue)) return false;
    if (!init_ring(&ev_queue, 2, max_queue)) return false;
    common_write8(0x14, 1 | 2 | 8 | 4); // DRIVER_OK
    if ((common_read8(0x14) & 4) == 0) return false;

    vs_fail_stage = 4; // device config: the guest's own CID
    vs_guest_cid = @as(u64, mmio.mmio_read32(vs_device_cfg)) |
        @as(u64, mmio.mmio_read32(vs_device_cfg + 4)) << 32;

    // Post the buffers the device fills: every rx buffer plus a couple of
    // event slots. A connect REQUEST has no answer without a posted rx
    // buffer for the RESPONSE to land in.
    for (0..rx_buf_count) |i| {
        post_buffer(&rx_queue, rx_bufs[i][0..], @intCast(i));
    }
    kick(&rx_queue, 0);
    for (0..ev_buf_count) |i| {
        post_buffer(&ev_queue, ev_bufs[i][0..], @intCast(i));
    }
    kick(&ev_queue, 2);

    vs_fail_stage = 5;
    vs_ready = true;
    evidence.dump_str("VSOCK arm cid=");
    evidence.dump_hex(vs_guest_cid);
    evidence.dump_str("\n");
    return true;
}

/// Drain a used ring: returns the next completed (desc, len) pair or null.
/// Consumed rx buffers are reposted by the caller's packet path.
fn pop_used(q: *Queue) ?VirtqUsedElem {
    mmu.invalidate_dcache_range(@intFromPtr(&q.used), @sizeOf(VirtqUsed));
    if (q.used.idx == q.last_used) return null;
    const slot = q.last_used % q.size;
    const used = q.used.ring[slot];
    q.last_used +%= 1;
    return used;
}

/// Reclaim completed tx descriptors. Called only under tx_lock.
fn drain_tx_locked() void {
    while (tx_inflight > 0) {
        const used = pop_used(&tx_queue) orelse break;
        if (used.id < descriptor_count and tx_inuse[used.id]) {
            tx_inuse[used.id] = false;
            tx_inflight -= 1;
        }
    }
}

/// Allocate one tx slot whose backing store stays untouched until the used
/// ring retires it. A short bounded reclaim spin covers the normal case —
/// the device consumes a packet almost immediately — without letting a dead
/// device wedge the shell forever.
fn alloc_tx_locked() ?u16 {
    var spins: usize = 0;
    while (spins < 10_000) : (spins += 1) {
        drain_tx_locked();
        if (tx_inflight < tx_queue.size) {
            for (0..tx_queue.size) |i| {
                if (!tx_inuse[i]) {
                    tx_inuse[i] = true;
                    tx_inflight += 1;
                    return @intCast(i);
                }
            }
        }
    }
    return null;
}

/// One guest→host stream connect: OP_REQUEST on the tx queue, then poll
/// the rx ring for the peer's answer. A RESPONSE to this exact
/// (src_port, dst_port) pair is `.connected`, an OP_RST is `.refused`, and
/// an empty rx ring inside the budget is `.timeout` — the degraded verdict
/// the save/restore probe measures. Any rx packet the pair does not match
/// is consumed and its buffer reposted.
pub fn connect(dst_port: u32) ConnectResult {
    connect_lock.lock();
    defer connect_lock.unlock();
    if (!vs_ready) return .timeout;
    const src_port = next_src_port;
    next_src_port +%= 1;
    vs_last_src_port = src_port;
    connect_src_port = src_port;
    connect_dst_port = dst_port;
    connect_result = .timeout;

    tx_lock.lock();
    const desc_index = alloc_tx_locked() orelse {
        tx_lock.unlock();
        return .timeout;
    };
    const buf = &tx_bufs[desc_index];
    @memset(buf[0..hdr_size], 0);
    write64(buf, hdr_src_cid, vs_guest_cid);
    write64(buf, hdr_dst_cid, host_cid);
    write32(buf, hdr_src_port, src_port);
    write32(buf, hdr_dst_port, dst_port);
    write32(buf, hdr_len, 0);
    write16(buf, hdr_type, type_stream);
    write16(buf, hdr_op, op_request);
    write32(buf, hdr_flags, 0);
    write32(buf, hdr_buf_alloc, rx_credit);
    write32(buf, hdr_fwd_cnt, 0);
    mmu.clean_dcache_range(@intFromPtr(buf), hdr_size);

    tx_queue.desc[desc_index] = .{
        .addr = mmu.to_phys(@intFromPtr(buf)),
        .len = hdr_size,
        .flags = 0, // device reads the request header
        .next = 0,
    };
    tx_queue.avail.ring[tx_queue.avail.idx % tx_queue.size] = desc_index;
    tx_queue.avail.idx +%= 1;
    kick(&tx_queue, 1);
    tx_lock.unlock();

    var spins: usize = 0;
    var result: ConnectResult = .timeout;
    while (result == .timeout and spins < poll_budget) : (spins += 1) {
        drain_rx();
        if (connect_result != .timeout) result = connect_result;
    }
    // Flush the reposted rx buffers before the result is returned.
    kick(&rx_queue, 0);
    return result;
}

// ---------------------------------------------------------------------------
// M115b (#2461, ADR 0056) + M221c (#4051): stream connections. The transport
// keeps a small table of guest-initiated streams so the long-lived input
// session and short ctl sessions coexist; every rx packet is demuxed by its
// port pair into that connection's bounded FIFO. The table is fixed-size,
// BSS-resident, and never exposed to userspace.
// ---------------------------------------------------------------------------

pub const max_conns = 4;
pub const conn_rx_cap: usize = rx_credit;

/// A live stream connection's wire state and bounded receive FIFO.
pub const Conn = struct {
    src_port: u32 = 0,
    dst_port: u32 = 0,
    /// Payload bytes we have sent (our tx counter).
    tx_cnt: u32 = 0,
    /// Payload bytes the client has consumed — advertised as `fwd_cnt`.
    rx_cnt: u32 = 0,
    /// Payload bytes the device has delivered into the FIFO. The gap
    /// rx_received - rx_cnt is exactly the occupied receive window.
    rx_received: u32 = 0,
    /// Peer's advertised receive window and consumption counter, taken
    /// from the most recent matching packet (RESPONSE sets both).
    peer_buf_alloc: u32 = 0,
    peer_fwd_cnt: u32 = 0,
    /// Peer sent SHUTDOWN for its TX direction — no more data will come.
    peer_eof: bool = false,
    peer_reset: bool = false,
    active: bool = false,
    table_index: usize = max_conns,
    rx_head: usize = 0,
    rx_len: usize = 0,
    rx_overflow: u64 = 0,
    rx: [conn_rx_cap]u8 = undefined,

    fn push(self: *Conn, bytes: []const u8) void {
        for (bytes) |b| {
            if (self.rx_len == conn_rx_cap) {
                self.rx_overflow +%= 1;
                continue;
            }
            const pos = (self.rx_head + self.rx_len) % conn_rx_cap;
            self.rx[pos] = b;
            self.rx_len += 1;
        }
    }
};

var conn_table: [max_conns]?*Conn = @splat(null);

/// Set by open() right before it polls, so the RESPONSE handler can hand
/// the freshly connected pair's credit back out. Cleared after return.
var open_conn: ?*Conn = null;
var connect_src_port: u32 = 0;
var connect_dst_port: u32 = 0;
var connect_result: ConnectResult = .timeout;
var recv_hint_conn: ?*Conn = null;

fn attach_conn(conn: *Conn) void {
    if (conn.active) return;
    for (&conn_table, 0..) |*slot, i| {
        if (slot.* == null) {
            slot.* = conn;
            conn.table_index = i;
            conn.active = true;
            return;
        }
    }
}

/// Remove `conn` from the demux table. The caller owns the storage; packets
/// arriving after close are simply unmatched and their ring slots reposted.
pub fn close(conn: *Conn) void {
    rx_lock.lock();
    defer rx_lock.unlock();
    if (conn.table_index < max_conns and conn_table[conn.table_index] == conn) {
        conn_table[conn.table_index] = null;
    }
    conn.table_index = max_conns;
    conn.active = false;
}

fn conn_for_ports(src_port: u32, dst_port: u32) ?*Conn {
    for (conn_table) |slot| {
        if (slot) |conn| {
            if (conn.active and conn.src_port == dst_port and conn.dst_port == src_port) return conn;
        }
    }
    return null;
}

fn process_rx_packet(buf: []const u8, used_len: usize) void {
    if (used_len < hdr_size) return;
    const r_op = read16(buf, hdr_op);
    const r_src_port = read32(buf, hdr_src_port);
    const r_dst_port = read32(buf, hdr_dst_port);
    const plen: usize = @intCast(read32(buf, hdr_len));

    if (r_dst_port == connect_src_port and r_src_port == connect_dst_port) {
        if (r_op == op_response) {
            connect_result = .connected;
            if (open_conn) |conn| {
                conn.src_port = connect_src_port;
                conn.dst_port = connect_dst_port;
                conn.tx_cnt = 0;
                conn.rx_cnt = 0;
                conn.rx_received = 0;
                conn.peer_buf_alloc = read32(buf, hdr_buf_alloc);
                conn.peer_fwd_cnt = read32(buf, hdr_fwd_cnt);
                conn.peer_eof = false;
                conn.peer_reset = false;
                conn.rx_head = 0;
                conn.rx_len = 0;
                conn.rx_overflow = 0;
                attach_conn(conn);
            }
        }
        if (r_op == op_rst) connect_result = .refused;
    }

    var conn = conn_for_ports(r_src_port, r_dst_port);
    if (conn == null) {
        if (recv_hint_conn) |hint| {
            if (hint.src_port == r_dst_port and hint.dst_port == r_src_port) conn = hint;
        }
    }
    const c = conn orelse return;
    c.peer_buf_alloc = read32(buf, hdr_buf_alloc);
    c.peer_fwd_cnt = read32(buf, hdr_fwd_cnt);
    if (r_op == op_rst) {
        c.peer_reset = true;
        return;
    }
    if (r_op == op_shutdown) {
        c.peer_eof = true;
        return;
    }
    if (r_op == op_rw and plen > 0) {
        // used_len and plen are BOTH device-written claims — bound each by
        // the physical slot, never one by the other (issue #3398).
        if (plen > buf.len - hdr_size or used_len < hdr_size + plen) {
            rx_dropped_bad_len +%= 1;
            return;
        }
        c.push(buf[hdr_size .. hdr_size + plen]);
        c.rx_received +%= @intCast(plen);
    }
}

/// Bounded nonblocking drain of the rx ring into every registered stream.
/// Safe to call from the idle pump and from stream clients; the ring itself
/// is serialized by rx_lock and each completed slot is reposted exactly once.
pub fn drain_rx() void {
    if (!vs_ready) return;
    rx_lock.lock();
    defer rx_lock.unlock();
    var reposted = false;
    while (pop_used(&rx_queue)) |used| {
        if (used.id >= rx_buf_count) continue;
        const buf = rx_bufs[used.id][0..];
        mmu.invalidate_dcache_range(@intFromPtr(buf.ptr), @min(buf.len, used.len));
        process_rx_packet(buf, @intCast(used.len));
        post_buffer(&rx_queue, buf, @intCast(used.id));
        reposted = true;
    }
    if (reposted) kick(&rx_queue, 0);
}

/// Connect and keep the connection: same REQUEST/RESPONSE/RST poll as the
/// probe, but a `.connected` verdict leaves `conn` armed for send/recv —
/// the caller owns teardown (shutdown/rst plus close).
pub fn open(dst_port: u32, conn: *Conn) ConnectResult {
    conn.* = .{};
    open_conn = conn;
    connect_src_port = next_src_port;
    connect_dst_port = dst_port;
    connect_result = .timeout;
    defer {
        open_conn = null;
        connect_src_port = 0;
        connect_dst_port = 0;
        connect_result = .timeout;
    }
    return connect(dst_port);
}

/// Transmit `bytes` as one OP_RW inside the peer's advertised window.
/// `.no_credit` means the peer's buf_alloc cannot take it yet; `.ok`
/// advances the connection's tx counter.
pub fn send(conn: *Conn, bytes: []const u8) enum { ok, no_credit } {
    if (!vs_ready or !conn.active or bytes.len == 0 or bytes.len > rx_buf_size) return .no_credit;
    const in_flight = conn.tx_cnt -% conn.peer_fwd_cnt;
    if (conn.peer_buf_alloc < in_flight or bytes.len > conn.peer_buf_alloc - in_flight) {
        return .no_credit;
    }
    tx_lock.lock();
    defer tx_lock.unlock();
    const desc_index = alloc_tx_locked() orelse return .no_credit;
    const buf = &tx_bufs[desc_index];
    @memcpy(buf[hdr_size .. hdr_size + bytes.len], bytes);
    write64(buf, hdr_src_cid, vs_guest_cid);
    write64(buf, hdr_dst_cid, host_cid);
    write32(buf, hdr_src_port, conn.src_port);
    write32(buf, hdr_dst_port, conn.dst_port);
    write32(buf, hdr_len, @intCast(bytes.len));
    write16(buf, hdr_type, type_stream);
    write16(buf, hdr_op, op_rw);
    write32(buf, hdr_flags, 0);
    write32(buf, hdr_buf_alloc, rx_credit);
    write32(buf, hdr_fwd_cnt, conn.rx_cnt);
    mmu.clean_dcache_range(@intFromPtr(buf), hdr_size + bytes.len);

    tx_queue.desc[desc_index] = .{
        .addr = mmu.to_phys(@intFromPtr(buf)),
        .len = @intCast(hdr_size + bytes.len),
        .flags = 0,
        .next = 0,
    };
    tx_queue.avail.ring[tx_queue.avail.idx % tx_queue.size] = desc_index;
    tx_queue.avail.idx +%= 1;
    kick(&tx_queue, 1);
    conn.tx_cnt +%= @intCast(bytes.len);
    return .ok;
}

/// One nonblocking receive step against `conn`: first return bytes already
/// demuxed into its FIFO, then drain the rx ring once and check again.
/// `.data` reports consumed bytes (rx_cnt advanced and a CREDIT_UPDATE is
/// emitted), `.eof` is the peer's SHUTDOWN, `.reset` a peer RST, `.none` an
/// empty poll.
pub const RecvVerdict = enum { data, eof, reset, none };
pub const RecvResult = struct { verdict: RecvVerdict, len: usize = 0 };

fn pop_conn_bytes(conn: *Conn, out: []u8) usize {
    rx_lock.lock();
    defer rx_lock.unlock();
    const n = @min(out.len, conn.rx_len);
    for (out[0..n], 0..) |*dst, i| {
        dst.* = conn.rx[(conn.rx_head + i) % conn_rx_cap];
    }
    conn.rx_head = (conn.rx_head + n) % conn_rx_cap;
    conn.rx_len -= n;
    conn.rx_cnt +%= @intCast(n);
    return n;
}

pub fn recv(conn: *Conn, out: []u8) RecvResult {
    var n = pop_conn_bytes(conn, out);
    if (n == 0) {
        recv_hint_conn = conn;
        drain_rx();
        recv_hint_conn = null;
        n = pop_conn_bytes(conn, out);
    }
    if (n != 0) {
        write_ctl(conn, op_credit_update, 0);
        return .{ .verdict = .data, .len = n };
    }
    if (conn.peer_reset) return .{ .verdict = .reset };
    if (conn.peer_eof) return .{ .verdict = .eof };
    return .{ .verdict = .none };
}

/// Clean close: OP_SHUTDOWN for both directions. The peer may still RST;
/// the reply is drained by the caller's final recv poll, not here.
pub fn shutdown(conn: *Conn) void {
    write_ctl(conn, op_shutdown, flag_shutdown_rx | flag_shutdown_tx);
}

/// Abortive close: OP_RST — also the answer to a peer misbehaving.
pub fn rst(conn: *Conn) void {
    write_ctl(conn, op_rst, 0);
    close(conn);
}

fn write_ctl(conn: *Conn, op: u16, flags: u32) void {
    if (!vs_ready or !conn.active) return;
    tx_lock.lock();
    defer tx_lock.unlock();
    const desc_index = alloc_tx_locked() orelse return;
    const buf = &tx_bufs[desc_index];
    @memset(buf[0..hdr_size], 0);
    write64(buf, hdr_src_cid, vs_guest_cid);
    write64(buf, hdr_dst_cid, host_cid);
    write32(buf, hdr_src_port, conn.src_port);
    write32(buf, hdr_dst_port, conn.dst_port);
    write16(buf, hdr_type, type_stream);
    write16(buf, hdr_op, op);
    write32(buf, hdr_flags, flags);
    write32(buf, hdr_buf_alloc, rx_credit);
    write32(buf, hdr_fwd_cnt, conn.rx_cnt);
    mmu.clean_dcache_range(@intFromPtr(buf), hdr_size);
    tx_queue.desc[desc_index] = .{
        .addr = mmu.to_phys(@intFromPtr(buf)),
        .len = hdr_size,
        .flags = 0,
        .next = 0,
    };
    tx_queue.avail.ring[tx_queue.avail.idx % tx_queue.size] = desc_index;
    tx_queue.avail.idx +%= 1;
    kick(&tx_queue, 1);
}

// ---------------------------------------------------------------------------
// Host tests — the packet layout + constants are the spec shape
// ---------------------------------------------------------------------------

test "virtio_vsock: header layout and op codes are the virtio shape" {
    try std.testing.expectEqual(@as(usize, 44), hdr_size);
    try std.testing.expectEqual(@as(u16, 1), op_request);
    try std.testing.expectEqual(@as(u16, 2), op_response);
    try std.testing.expectEqual(@as(u16, 3), op_rst);
    try std.testing.expectEqual(@as(u16, 1), type_stream);
    try std.testing.expectEqual(@as(u64, 2), host_cid);
    try std.testing.expectEqual(@as(u32, 0x1053), virtio_vsock_did);

    // The encoded request header lands LE at the spec offsets.
    @memset(&tx_buf, 0);
    write64(&tx_buf, hdr_src_cid, 3);
    write64(&tx_buf, hdr_dst_cid, host_cid);
    write32(&tx_buf, hdr_src_port, 30000);
    write32(&tx_buf, hdr_dst_port, 1208);
    write16(&tx_buf, hdr_type, type_stream);
    write16(&tx_buf, hdr_op, op_request);
    try std.testing.expectEqual(@as(u64, 3), read64(&tx_buf, hdr_src_cid));
    try std.testing.expectEqual(@as(u64, 2), read64(&tx_buf, hdr_dst_cid));
    try std.testing.expectEqual(@as(u32, 30000), read32(&tx_buf, hdr_src_port));
    try std.testing.expectEqual(@as(u32, 1208), read32(&tx_buf, hdr_dst_port));
    try std.testing.expectEqual(@as(u16, op_request), read16(&tx_buf, hdr_op));
    // An unarmed transport reports timeout, never a hang.
    vs_ready = false;
    try std.testing.expectEqual(ConnectResult.timeout, connect(1208));
}

/// Arm just enough of the transport for recv()/connect() to run on the
/// host: a used ring over the real rx buffers and a writable notify word
/// (kick() stores one MMIO halfword; vs_notify starts as 0).
fn arm_test_rings(notify_sink: *[64]u8) void {
    vs_notify = @intFromPtr(notify_sink);
    vs_notify_mult = 1;
    rx_queue.size = @intCast(descriptor_count);
    rx_queue.notify_off = 0;
    rx_queue.last_used = 0;
    rx_queue.avail = .{
        .flags = 0,
        .idx = 0,
        .ring = @splat(0),
        .used_event = 0,
    };
    rx_queue.used = .{
        .flags = 0,
        .idx = 0,
        .ring = @splat(.{ .id = 0, .len = 0 }),
        .avail_event = 0,
    };
}

test "virtio_vsock: recv() bounds plen by the rx slot, not the claimed used.len" {
    var notify_sink: [64]u8 align(64) = @splat(0);
    arm_test_rings(&notify_sink);
    var conn: Conn = .{ .src_port = 30000, .dst_port = 1208 };
    vs_ready = true;
    defer vs_ready = false;
    const drops_before = rx_dropped_bad_len;
    var out: [512]u8 = undefined;

    // Issue #3398's shape: the device claims used.len = 4096 on the
    // 2048-byte slot, the OP_RW header claims len = 3000.
    @memset(&rx_bufs[0], 0);
    write32(&rx_bufs[0], hdr_src_port, conn.dst_port);
    write32(&rx_bufs[0], hdr_dst_port, conn.src_port);
    write16(&rx_bufs[0], hdr_type, type_stream);
    write16(&rx_bufs[0], hdr_op, op_rw);
    write32(&rx_bufs[0], hdr_len, 3000);
    rx_queue.used.ring[0] = .{ .id = 0, .len = 4096 };
    rx_queue.used.idx = 1;
    out = @splat(0xAA);
    var r = recv(&conn, &out);
    try std.testing.expectEqual(RecvVerdict.none, r.verdict);
    try std.testing.expectEqual(@as(usize, 0), r.len);
    try std.testing.expectEqual(drops_before + 1, rx_dropped_bad_len);
    for (out) |b| try std.testing.expectEqual(@as(u8, 0xAA), b);
    // The slot went back on the avail ring — a drop, not a leak.
    try std.testing.expectEqual(@as(u16, 1), rx_queue.avail.idx);

    // An honest used.len still drops when plen alone overruns the slot.
    @memset(&rx_bufs[1], 0);
    write32(&rx_bufs[1], hdr_src_port, conn.dst_port);
    write32(&rx_bufs[1], hdr_dst_port, conn.src_port);
    write16(&rx_bufs[1], hdr_type, type_stream);
    write16(&rx_bufs[1], hdr_op, op_rw);
    write32(&rx_bufs[1], hdr_len, 3000);
    rx_queue.used.ring[1] = .{ .id = 1, .len = 2048 };
    rx_queue.used.idx = 2;
    out = @splat(0xBB);
    r = recv(&conn, &out);
    try std.testing.expectEqual(RecvVerdict.none, r.verdict);
    try std.testing.expectEqual(drops_before + 2, rx_dropped_bad_len);
    for (out) |b| try std.testing.expectEqual(@as(u8, 0xBB), b);

    // plen inside the slot but past what the device claims it wrote —
    // the bytes would be stale slot memory, not payload. Dropped too.
    @memset(&rx_bufs[2], 0);
    write32(&rx_bufs[2], hdr_src_port, conn.dst_port);
    write32(&rx_bufs[2], hdr_dst_port, conn.src_port);
    write16(&rx_bufs[2], hdr_type, type_stream);
    write16(&rx_bufs[2], hdr_op, op_rw);
    write32(&rx_bufs[2], hdr_len, 100);
    rx_queue.used.ring[2] = .{ .id = 2, .len = 64 }; // < hdr_size + 100
    rx_queue.used.idx = 3;
    out = @splat(0xCC);
    r = recv(&conn, &out);
    try std.testing.expectEqual(RecvVerdict.none, r.verdict);
    try std.testing.expectEqual(drops_before + 3, rx_dropped_bad_len);
    for (out) |b| try std.testing.expectEqual(@as(u8, 0xCC), b);

    // A legitimate packet at the slot's edge still lands: plen = 2004
    // fills hdr_size..buf.len exactly.
    @memset(&rx_bufs[3], 0x5A);
    write32(&rx_bufs[3], hdr_src_port, conn.dst_port);
    write32(&rx_bufs[3], hdr_dst_port, conn.src_port);
    write16(&rx_bufs[3], hdr_type, type_stream);
    write16(&rx_bufs[3], hdr_op, op_rw);
    write32(&rx_bufs[3], hdr_len, rx_buf_size - hdr_size);
    rx_queue.used.ring[3] = .{ .id = 3, .len = rx_buf_size };
    rx_queue.used.idx = 4;
    out = @splat(0x00);
    r = recv(&conn, &out);
    try std.testing.expectEqual(RecvVerdict.data, r.verdict);
    try std.testing.expectEqual(@as(usize, 512), r.len); // out.len wins
    for (out) |b| try std.testing.expectEqual(@as(u8, 0x5A), b);
    try std.testing.expectEqual(@as(u32, 512), conn.rx_cnt);
    try std.testing.expectEqual(@as(u32, rx_buf_size - hdr_size), conn.rx_received);
}

test "virtio_vsock: connect() reads fixed header offsets under a lying used.len" {
    var notify_sink: [64]u8 align(64) = @splat(0);
    arm_test_rings(&notify_sink);
    tx_queue.size = @intCast(descriptor_count);
    tx_queue.notify_off = 0;
    tx_queue.avail = .{
        .flags = 0,
        .idx = 0,
        .ring = @splat(0),
        .used_event = 0,
    };

    // The connect path never slices by used.len — a used.len = 4096 claim
    // on a RESPONSE must still answer .connected. Debug bounds checks
    // stand in for ReleaseSmall: any OOB slice panics the test.
    vs_ready = true;
    defer vs_ready = false;
    next_src_port = 40000;
    @memset(&rx_bufs[0], 0);
    write32(&rx_bufs[0], hdr_src_port, 1208);
    write32(&rx_bufs[0], hdr_dst_port, 40000);
    write16(&rx_bufs[0], hdr_type, type_stream);
    write16(&rx_bufs[0], hdr_op, op_response);
    rx_queue.used.ring[0] = .{ .id = 0, .len = 4096 };
    rx_queue.used.idx = 1;

    try std.testing.expectEqual(ConnectResult.connected, connect(1208));
    try std.testing.expectEqual(@as(u32, 40000), vs_last_src_port);
}
