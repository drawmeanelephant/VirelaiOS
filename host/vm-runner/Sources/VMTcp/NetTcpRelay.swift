// VMTcp — NetTcpRelay: the `:relay` responder's upstream plumbing, one
// instance per guest connection (M51 interop #1209, M99f #2184).
//
// Issue #2349 — the two relay bugs M101a (#2313) and M107d (#2321)
// worked around, fixed here for real:
//
//   1. Inbound starvation ("the ~1460-byte cliff"). The old pump gated
//      on `srvNxt == relayGuestAck`, and relayGuestAck was overwritten
//      unconditionally by every guest segment. A retransmitted guest
//      segment carries a STALE ack; once it landed, the equality gate
//      could never pass again — the runner had bytes buffered upstream,
//      the guest had acked everything it received, and neither side
//      spoke again: the response starved to ETIMEDOUT. Tracking now
//      follows TCP's rule: the peer's cumulative ack never retreats, and
//      the (ack, window) pair is adopted only from segments that do not
//      go backward. Pumping is window-driven instead of one-chunk-per-
//      ACK: segments are sized by the guest's advertised MSS (clamped to
//      the 1460-byte Ethernet bound) and as many fit inside the
//      advertised send window go out back-to-back.
//   2. No retransmit dedup. Every guest data segment's payload was
//      written to the upstream fd unconditionally, so a retransmitted
//      segment duplicated its bytes into the real server's stream
//      (flintd then saw the request line twice). Guest payload is now
//      delivered in-order exactly once: `rcvNxt` is the cumulative
//      in-order bound AND the upstream water mark — a wholly-covered
//      retransmit writes nothing, a partial-overlap writes only its
//      fresh suffix, and a segment ahead of the bound is dropped named
//      (the honest ACK of `rcvNxt` tells the guest to retransmit the
//      gap).
//
// Issue #3152 (M179c) — the relay now behaves like a real TCP peer
// under loss. Sent guest-bound bytes are RETAINED until the guest's
// cumulative ack covers them (previously `tx.removeFirst` discarded
// them at emit time, making any dropped frame unrecoverable). Loss is
// repaired two ways, matching the guest's own bounds
// (kernel/src/socket_core.zig rto_floor_ns/rto_ceiling_ns/retry_limit):
// an RTO timer (200 ms floor, doubling, 60 s ceiling) resends from the
// oldest unacknowledged byte, and three duplicate ACKs trigger a fast
// retransmit. After `retryLimit` attempts the stream is dead — the
// relay emits RST with a named log line, the role `stallLimit` served
// before retransmission existed.
//
// `VIRELAI_NET_DROP=<dir>:<n>` is the loss-injection switch: every
// n-th data segment in the named direction is discarded, counted and
// logged (`rx` = the guest-bound emits, `tx` = the guest's own
// segments; `rx:5,tx:5` arms both). Absent, nothing changes. Gate legs
// cannot set per-run environment — the DSL forwards runner argv only —
// so a leg arms the same switch by staging `net-drop-<tag>` into the
// run dir: the relay derives its tag from the harness-owned
// `--serial .../vm-serial-<tag>.log` argv and reads the rule beside
// it. The env switch always wins over the file.
//
// Honesty boundaries the relay still cannot cross: a dead upstream
// (connect failure, write error, a data segment for a closed relay) is
// an immediate named RST, not a silent sink. Upstream-initiated close
// propagates as FIN once the buffered bytes are sent.
//
// Threads: the capture thread calls begin/guestAckSegment/
// guestDataSegment/pump/shutdown; the upstream reader thread appends to
// `tx` and calls pump; the retransmission timer fires on `rtxQueue`.
// Everything serializes on `lock`.
import Foundation

public final class NetTcpRelay {
    /// What one guest data segment did to the upstream stream.
    public enum Delivery: Equatable {
        case forwarded(fresh: Int)  // this many bytes newly written upstream
        case duplicate              // wholly retransmitted — nothing written
        case gap                    // ahead of the in-order bound — dropped
        case closed                 // upstream EOF'd — dropped; buffered bytes + FIN still deliver
        case dead                   // no usable upstream — RST was emitted
        case dialing                // upstream connect in flight — buffered in order when possible; the rest retransmits
        case dropped                // injected loss (VIRELAI_NET_DROP tx) — the frame never arrived
    }

    /// The Ethernet MTU's TCP payload bound — the largest single segment
    /// the guest's RX path can hold (kernel/src/tcp.zig payload_max).
    /// A peer that advertised no MSS option keeps this fleet contract
    /// rather than the RFC 793 536-byte default.
    public static let payloadBound = 1460
    /// Retransmission bounds (M179c #3152), matching the guest's own in
    /// kernel/src/socket_core.zig: the 200 ms RTO floor, the 60 s
    /// ceiling, and `retryLimit` attempts before the stream is dead.
    /// Each RTO and each three-duplicate-ACK fast retransmit is one
    /// attempt; the bound hit means RST with a named log line — the
    /// role the old `stallLimit` counter served.
    public static let rtoFloor: TimeInterval = 0.2
    public static let rtoCeiling: TimeInterval = 60.0
    public static let retryLimit = 10
    /// The retransmit timer's tick cadence — far below the RTO floor,
    /// cheap enough to run per live connection.
    static let rtoTick: TimeInterval = 0.02
    /// The bound on `tx`, the upstream->guest staging buffer (#2368).
    /// Above it the reader parks, so TCP's own window — not host RAM —
    /// carries the backpressure to the upstream server. Large enough
    /// that release-sized pulls (go-flint) never see the cap.
    public static let txHighWater = 262144
    /// The drain level that un-parks a reader stopped at `txHighWater`.
    static let txLowWater = txHighWater / 4

    public var hostMAC: [UInt8] = [0x02, 0x00, 0x00, 0x00, 0x02]
    public var hostPort: UInt16 = 0
    public var serverIsn: UInt32 = 0
    /// Guest-bound frame sink — the runner wires this to the capture
    /// socket; the test harness collects frames.
    public var onFrame: (([UInt8]) -> Void)?
    public var onLog: (String) -> Void = { print($0) }

    private let lock = NSLock()
    private var fd: Int32 = -1
    private var gen = 0
    private var upstreamClosed = false
    /// The upstream->guest staging buffer. M179c: bytes are RETAINED
    /// until the guest's cumulative ack covers them — `tx[i]` carries
    /// sequence `txBase + i`, so `srvNxt - txBase` counts emitted bytes
    /// and `peerAck - txBase` the acked prefix eligible for compaction.
    private var tx: [UInt8] = []
    private var txBase: UInt32 = 0
    /// The most recent guest segment (starting with the SYN) — the frame
    /// every reply is templated from.
    private var template: [UInt8] = []
    /// Server send-next sequence.
    private var srvNxt: UInt32 = 0
    /// The cumulative in-order guest bound: the ACK value every outbound
    /// segment carries AND the upstream-delivery water mark.
    private var rcvNxt: UInt32 = 0
    /// The peer's cumulative ack — never retreats (a retransmitted
    /// segment's stale ack is ignored; issue #2349's pump deadlock).
    private var peerAck: UInt32 = 0
    /// The advertised window paired with `peerAck` — adopted only from a
    /// segment whose ack is not behind, so a stale window cannot widen
    /// the send allowance past what the guest's RX can hold.
    private var peerWnd: UInt16 = 0
    /// The guest's advertised MSS from its SYN (0 = none sent).
    private var peerMSS: UInt16 = 0
    private var finSent = false
    private var rstSent = false
    /// Consecutive duplicate acknowledgements (ack and window both not
    /// changing while bytes are in flight); three trigger one fast
    /// retransmit for that loss epoch — M179c's replacement for the old
    /// count-to-`stallLimit` stall death.
    private var dupAcks = 0
    /// The cumulative ack whose loss epoch already spent its fast
    /// retransmit; further duplicates wait on ACK progress or the RTO.
    private var fastRtxAck: UInt32?
    /// Retransmission attempts spent on the current unacked flight —
    /// RTO and fast-retransmit bursts share the budget; at `retryLimit`
    /// the stream is dead (named RST).
    private var rtxAttempts = 0
    /// The current retransmission timeout and its wall-clock deadline —
    /// nil when nothing is in flight.
    private var rto: TimeInterval = NetTcpRelay.rtoFloor
    private var rtxDeadline: Date?
    /// The timer driving RTO retransmits — created in `begin`, retired
    /// with the connection.
    private var rtxTimer: DispatchSourceTimer?
    private let rtxQueue = DispatchQueue(label: "net-tcp-relay-rtx")
    /// Clock seam for the test suite (#3340): RTO bookkeeping reads
    /// `now`, and `rtxTimerAutostart = false` leaves `begin` without a
    /// DispatchSourceTimer — the test steps `tick()` itself, so a
    /// loaded host cannot land a wall-clock retransmit inside an exact
    /// frame count. Both default to production behaviour; assign them
    /// before `begin`.
    var now: () -> Date = { Date() }
    var rtxTimerAutostart = true
    /// Test-only dial delay: lets the suite place guest payload squarely
    /// inside the async-connect window. Always zero in production.
    var connectDelay: TimeInterval = 0
    /// `VIRELAI_NET_DROP` state per direction — nil = direction clean.
    /// `seen` counts data segments; every n-th is discarded; `dropped`
    /// is the leg-visible tally.
    private var dropRx: (n: Int, seen: Int, dropped: Int)?
    private var dropTx: (n: Int, seen: Int, dropped: Int)?
    private var dead = false
    /// True while the reader thread's blocking connect is in flight —
    /// in-order guest payload is retained and flushed when the dial
    /// lands rather than written to a half-dialed socket (#2377).
    private var connecting = false
    /// Contiguous payload accepted while `connecting`, keyed by
    /// `rcvNxt` (the dial completes before any of it is written, so
    /// rcvNxt cannot move meanwhile). Bounded by the fixed 4096-byte
    /// window every relay reply advertises.
    private var preconnectRx: [UInt8] = []
    private static let preconnectCap = 4096
    /// False until `begin` ran (a lazy conn created by a stray segment
    /// answers RST — there is no handshake to continue).
    private var began = false
    /// The guest closed first (FIN/RST) — an upstream EOF after that must
    /// not emit a relay FIN on a connection the guest already ended.
    private var noFin = false

    public init() {}

    /// The sequence/ack pair a bare reply should carry — a single locked
    /// read so the capture thread never publishes a torn pair.
    public func currentSeqAck() -> (seq: UInt32, ack: UInt32) {
        lock.lock()
        defer { lock.unlock() }
        return (srvNxt, rcvNxt)
    }

    /// Adopt the connection state the guest's SYN establishes: the SYN
    /// frame becomes the reply template, its seq+1 the in-order bound,
    /// its window the initial allowance, its MSS option the segment cap.
    public func begin(synFrame buf: [UInt8], _ n: Int) {
        lock.lock()
        defer { lock.unlock() }
        template = Array(buf[0..<n])
        if let mss = Self.mssOption(buf, n) { peerMSS = mss }
        if n >= 54 { peerWnd = tcpWindow(buf) }
        rcvNxt = tcpSeq(buf) &+ 1
        srvNxt = serverIsn &+ 1
        txBase = srvNxt
        peerAck = 0
        finSent = false
        rstSent = false
        dupAcks = 0
        fastRtxAck = nil
        rtxAttempts = 0
        rto = Self.rtoFloor
        rtxDeadline = nil
        dropRx = nil
        dropTx = nil
        resolveDropLocked()
        dead = false
        noFin = false
        began = true
        // The RTO ticker: one per connection, cadence far below the
        // 200 ms floor. Weak self — a dead relay retires it below.
        if rtxTimer == nil && rtxTimerAutostart {
            let t = DispatchSource.makeTimerSource(queue: rtxQueue)
            t.schedule(deadline: .now() + Self.rtoTick, repeating: Self.rtoTick)
            t.setEventHandler { [weak self] in self?.tick() }
            rtxTimer = t
            t.resume()
        }
    }

    /// Dial the real upstream and spawn the reader that appends real
    /// bytes to the paced TX buffer. The blocking connect() runs on the
    /// reader thread, never the capture thread (#2377): a blackholed
    /// upstream cannot stall ARP/DNS/DHCP/every other guest lane for
    /// the OS connect timeout, and a failure is an immediate named RST
    /// rather than a silent dead relay. Only the reader closes its own
    /// fd (a generation counter retires a previous reader without an
    /// fd-reuse race).
    public func start(_ host: String, _ port: UInt16) {
        shutdown()
        let newFd = socket(AF_INET, SOCK_STREAM, 0)
        guard newFd >= 0 else {
            onLog("NET-TCP-RELAY: upstream socket() failed (errno \(errno)); the relay is dead for this connection")
            return
        }
        // A peer that vanishes between connect and write must be an
        // EPIPE, not a SIGPIPE to the runner.
        var noSigPipe: Int32 = 1
        _ = setsockopt(newFd, SOL_SOCKET, SO_NOSIGPIPE, &noSigPipe, socklen_t(MemoryLayout<Int32>.size))
        var addr = sockaddr_in()
        addr.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
        addr.sin_family = sa_family_t(AF_INET)
        addr.sin_port = port.bigEndian
        var a4 = in_addr()
        guard inet_pton(AF_INET, host, &a4) == 1 else {
            onLog("NET-TCP-RELAY: upstream '\(host)' is not a dotted-quad IPv4 address")
            close(newFd)
            return
        }
        addr.sin_addr = a4
        lock.lock()
        gen += 1
        let myGen = gen
        fd = newFd
        connecting = true
        upstreamClosed = false
        tx = []
        txBase = srvNxt
        preconnectRx = []
        let dialDelay = connectDelay
        lock.unlock()
        let reader = Thread { [weak self] in
            // The dial lives here so the capture thread never parks on
            // a blackholed upstream (#2377).
            if dialDelay > 0 { Thread.sleep(forTimeInterval: dialDelay) }
            var wire = addr
            let rc = withUnsafePointer(to: &wire) { ptr in
                ptr.withMemoryRebound(to: sockaddr.self, capacity: 1) { sa in
                    connect(newFd, sa, socklen_t(MemoryLayout<sockaddr_in>.size))
                }
            }
            guard let self else { close(newFd); return }
            self.lock.lock()
            // A shutdown or a newer start() retired this dial while
            // connect() was in flight — close it and go quietly.
            guard myGen == self.gen, self.fd == newFd, !self.dead else {
                self.lock.unlock()
                close(newFd)
                return
            }
            guard rc == 0 else {
                let e = errno
                self.connecting = false
                self.upstreamClosed = true
                // A dead upstream is an immediate named RST, not a
                // silent sink the guest discovers on its next data
                // segment (#2377).
                self.emitResetLocked()
                self.lock.unlock()
                close(newFd)
                self.onLog("NET-TCP-RELAY: upstream connect \(host):\(port) failed (errno \(e)); sent RST — the relay is dead for this connection")
                return
            }
            let flushed = self.flushPreconnectLocked()
            self.connecting = false
            self.lock.unlock()
            if !flushed {
                close(newFd)
                return
            }
            self.onLog("NET-TCP-RELAY: upstream \(host):\(port) connected (real server; bytes proxied, no crypto here)")
            var buf = [UInt8](repeating: 0, count: 4096)
            while true {
                self.lock.lock()
                var alive = myGen == self.gen && !self.dead && self.fd == newFd
                let full = self.unackedLocked >= Self.txHighWater
                self.lock.unlock()
                if !alive { close(newFd); return }
                if full {
                    // #2368: a full tx buffer parks the reader — TCP's own
                    // window then pushes the backpressure onto the
                    // upstream socket instead of host RAM growing
                    // without bound. It stays parked until the pending
                    // bytes drop below the low-water mark, so a drain
                    // just past the cap does not wake a read that
                    // immediately refills it. #2369: a dead or retired
                    // relay stops reading at once.
                    self.onLog("NET-TCP-RELAY: tx at high-water (\(Self.txHighWater) bytes); upstream reads paused")
                    while true {
                        Thread.sleep(forTimeInterval: 0.005)
                        self.lock.lock()
                        alive = myGen == self.gen && !self.dead && self.fd == newFd
                        let drained = self.unackedLocked < Self.txLowWater
                        self.lock.unlock()
                        if !alive { close(newFd); return }
                        if drained { break }
                    }
                }
                let n = read(newFd, &buf, buf.count)
                if n < 0 && errno == EINTR { continue }
                if n <= 0 {
                    self.lock.lock()
                    if myGen == self.gen {
                        self.upstreamClosed = true
                        if self.fd == newFd { self.fd = -1 }
                    }
                    self.lock.unlock()
                    close(newFd)
                    self.onLog("NET-TCP-RELAY: upstream \(host):\(port) closed (\(n == 0 ? "EOF" : "errno \(errno)"))")
                    // The guest still waits on bytes/a FIN — pump what
                    // drained plus the close.
                    self.pump()
                    return
                }
                self.lock.lock()
                let current = myGen == self.gen && !self.dead
                if current { self.tx.append(contentsOf: buf[0..<n]) }
                self.lock.unlock()
                if !current {
                    close(newFd)
                    return
                }
                self.onLog("NET-TCP-RELAY: upstream -> guest \(n) bytes buffered")
                // Real-server bytes arriving with no guest segment to
                // trigger the next chunk are pumped right here — the
                // guest's bounded reads cannot wait for the next guest
                // ACK alone.
                self.pump()
            }
        }
        reader.name = "net-tcp-relay-upstream"
        reader.start()
    }

    /// Write the contiguous bytes accepted while the dial was in flight,
    /// advance the receive bound over them, and send one bare ACK so the
    /// guest's window opens without waiting for its next retransmission.
    /// Returns false when the write failed and the relay emitted RST.
    /// Requires `lock`.
    private func flushPreconnectLocked() -> Bool {
        guard !preconnectRx.isEmpty else { return true }
        guard fd >= 0 else { return false }
        var written = 0
        while written < preconnectRx.count {
            let w = preconnectRx.withUnsafeBufferPointer { p in
                write(fd, p.baseAddress! + written, preconnectRx.count - written)
            }
            if w < 0 {
                if errno == EINTR { continue }
                upstreamClosed = true
                preconnectRx = []
                emitResetLocked()
                return false
            }
            if w == 0 {
                upstreamClosed = true
                preconnectRx = []
                emitResetLocked()
                return false
            }
            written += w
        }
        rcvNxt = rcvNxt &+ UInt32(written)
        preconnectRx = []
        emitLocked(flags: 0x10, payload: [], seq: srvNxt, ack: rcvNxt)
        return true
    }

    /// Half-close the upstream fd; the reader observes EOF and closes it.
    /// `suppressFin` marks guest-initiated closes (the guest's own
    /// FIN/RST) — the upstream EOF that follows must not emit a relay
    /// FIN on a connection the guest already ended.
    public func shutdown(suppressFin: Bool = false) {
        lock.lock()
        let old = fd
        fd = -1
        if suppressFin { noFin = true }
        lock.unlock()
        if old >= 0 { Darwin.shutdown(old, SHUT_RDWR) }
    }

    /// A guest segment that carries no payload (the handshake ACK, a
    /// cumulative ack, a window update). Refreshes the reply template,
    /// the paired ack/window, and detects the unrecoverable stall.
    /// Returns true when the segment killed the connection (RST sent).
    @discardableResult
    public func guestAckSegment(_ buf: [UInt8], _ n: Int) -> Bool {
        lock.lock()
        defer { lock.unlock() }
        let killed = observeLocked(buf, n, countStall: true)
        if !killed, !began {
            emitResetLocked()
            onLog("NET-TCP-RELAY: guest ACK for a connection that never handshook; sent RST")
            return true
        }
        return killed
    }

    /// A guest segment carrying payload: dedup against the in-order
    /// bound, write only the fresh suffix upstream, and apply the same
    /// observe rules. Retransmits cost nothing; a gap is dropped named
    /// (the guest's retransmit fills it); a dead upstream is an RST.
    @discardableResult
    public func guestDataSegment(_ buf: [UInt8], _ n: Int) -> Delivery {
        lock.lock()
        defer { lock.unlock() }
        // Injected loss (VIRELAI_NET_DROP tx): every n-th payload-bearing
        // guest segment never arrived — the template, the ack state and
        // the in-order bound all stay untouched, so the honest ACK the
        // guest sees next tells it to retransmit.
        let dataOff = n >= 54 ? 34 + max(5, Int(buf[46] >> 4)) * 4 : 54
        if n - dataOff > 0, var d = dropTx {
            d.seen += 1
            dropTx = d
            if d.seen % d.n == 0 {
                d.dropped += 1
                dropTx = d
                onLog("NET-TCP-RELAY: VIRELAI_NET_DROP dropped guest->host segment #\(d.seen) (seq 0x\(hex32(tcpSeq(buf))), \(n - dataOff) bytes; total dropped tx=\(d.dropped))")
                return .dropped
            }
        }
        // A fresh-payload segment is liveness, not stall evidence — stall
        // counting stays on the pure-ACK path (a guest that pipelines
        // requests carries the same ack legitimately).
        if observeLocked(buf, n, countStall: false) { return .dead }
        guard began else {
            emitResetLocked()
            onLog("NET-TCP-RELAY: guest data for a connection that never handshook; sent RST")
            return .dead
        }
        let payloadLen = n > dataOff ? n - dataOff : 0
        let seq = tcpSeq(buf)
        let rel = Int32(bitPattern: seq &- rcvNxt)
        // A wrapped delta of exactly 2^31 (Int32.min) is direction-
        // ambiguous and never a legitimate retransmit — and negating it
        // would trap the whole runner. It answers .gap either way
        // (#2366); magnitude cannot trap for the rest.
        if rel == Int32.min || (!connecting && rel > 0) {
            onLog("NET-TCP-RELAY: dropped a \(payloadLen)-byte guest segment ahead of the in-order bound (seq 0x\(hex32(seq)), expecting 0x\(hex32(rcvNxt))) — not forwarded upstream; the guest's retransmit fills the gap")
            return .gap
        }
        let skip = rel < 0 ? min(Int(rel.magnitude), payloadLen) : 0
        let fresh = payloadLen - skip
        guard fresh > 0 else {
            onLog("NET-TCP-RELAY: deduplicated a retransmitted guest segment (seq 0x\(hex32(seq)), \(payloadLen) bytes already delivered upstream)")
            return .duplicate
        }
        if connecting {
            // The dial runs on the reader thread. Until it lands,
            // retain the contiguous prefix the guest already offered
            // (bounded by the fixed 4096-byte window the relay
            // advertises); it flushes upstream as one ordered stream
            // when connect() succeeds. Bytes ahead of that prefix are
            // still dropped — accepting holes here would grow a second
            // reassembly machinery for a sub-window race (#2377).
            let freshSeq = seq &+ UInt32(skip)
            let end = rcvNxt &+ UInt32(preconnectRx.count)
            let relBuffered = Int32(bitPattern: freshSeq &- end)
            var off = dataOff + skip
            var freshLen = fresh
            if relBuffered < 0 {
                let covered = min(Int(relBuffered.magnitude), freshLen)
                off += covered
                freshLen -= covered
                if freshLen == 0 {
                    onLog("NET-TCP-RELAY: deduplicated a retransmitted guest segment while dialing upstream (seq 0x\(hex32(seq)))")
                    return .dialing
                }
            }
            guard relBuffered <= 0 else {
                onLog("NET-TCP-RELAY: dropped \(freshLen) guest bytes ahead of the dialing prefix (seq 0x\(hex32(seq)), expecting 0x\(hex32(end))) — the guest's retransmit fills the gap")
                return .dialing
            }
            let room = Self.preconnectCap - preconnectRx.count
            let take = min(freshLen, room)
            if take > 0 {
                preconnectRx.append(contentsOf: buf[off..<off + take])
                onLog("NET-TCP-RELAY: buffered \(take) guest bytes while dialing upstream")
            }
            if take < freshLen {
                onLog("NET-TCP-RELAY: dropped \(freshLen - take) guest bytes beyond the dialing window; the guest's retransmit lands once connected")
            }
            return .dialing
        }
        guard fd >= 0, !dead else {
            if upstreamClosed {
                // A graceful EOF: the buffered reply + FIN still deliver,
                // but these guest bytes can never be answered — drop
                // them (rcvNxt does not advance, so the ACK reports the
                // honest bound) rather than RST the draining stream.
                onLog("NET-TCP-RELAY: dropped \(fresh) guest bytes — upstream is already closed; the buffered reply + FIN still deliver")
                return .closed
            }
            emitResetLocked()
            onLog("NET-TCP-RELAY: guest data arrived with no upstream (the relay is dead for this connection); sent RST")
            return .dead
        }
        var off = dataOff + skip
        var written = 0
        while written < fresh {
            let w = buf.withUnsafeBufferPointer { p in
                write(fd, p.baseAddress! + off, fresh - written)
            }
            if w < 0 {
                if errno == EINTR { continue }
                upstreamClosed = true
                emitResetLocked()
                onLog("NET-TCP-RELAY: upstream write failed (errno \(errno)); sent RST — the relay is dead for this connection")
                return .dead
            }
            off += w
            written += w
        }
        rcvNxt = rcvNxt &+ UInt32(fresh)
        onLog("NET-TCP-RELAY: guest -> upstream \(fresh) bytes\(skip > 0 ? " (\(skip) retransmitted bytes skipped)" : "")")
        return .forwarded(fresh: fresh)
    }

    /// Pump as many guest-bound segments as the advertised window
    /// allows, each capped by the guest's MSS (the fleet's 1460-byte
    /// bound when the SYN carried none). Nothing goes out before a guest
    /// segment acks the SYN-ACK — the guest drops anything that precedes
    /// it. An upstream close drains the buffer then emits one FIN.
    /// Returns true when at least one frame went out.
    @discardableResult
    public func pump() -> Bool {
        lock.lock()
        defer { lock.unlock() }
        guard template.count >= 54, !dead else { return false }
        // Nothing before the handshake lands: the guest's SYN-ACK ack is
        // the first (ack, window) pair worth sending against.
        guard Int32(bitPattern: peerAck &- (serverIsn &+ 1)) >= 0 else { return false }
        var sent = false
        var sentOff = Int(srvNxt &- txBase)
        while sentOff < tx.count {
            let edge = peerAck &+ UInt32(peerWnd)
            let avail = Int32(bitPattern: edge &- srvNxt)
            guard avail > 0 else { break }
            let mss = peerMSS == 0 ? Self.payloadBound : min(Int(peerMSS), Self.payloadBound)
            let count = min(min(mss, Int(avail)), tx.count - sentOff)
            emitLocked(flags: 0x10, payload: Array(tx[sentOff..<sentOff + count]), seq: srvNxt, ack: rcvNxt)
            srvNxt = srvNxt &+ UInt32(count)
            sentOff += count
            sent = true
            armRtxLocked()
            onLog("NET-TCP-RELAY: sent \(count) bytes to the guest (seq 0x\(hex32(srvNxt &- UInt32(count))))")
        }
        // M179c: no compaction here — sent bytes stay until `peerAck`
        // covers them (observeLocked does it), because a dropped frame
        // is retransmitted, not mourned.
        if !finSent, !noFin, upstreamClosed, sentOff == tx.count {
            emitLocked(flags: 0x11, payload: [], seq: srvNxt, ack: rcvNxt)
            srvNxt = srvNxt &+ 1
            finSent = true
            sent = true
            armRtxLocked()
            onLog("NET-TCP-RELAY: upstream drained and closed; sent FIN (seq 0x\(hex32(srvNxt &- 1)))")
        }
        return sent
    }

    /// Bytes buffered upstream->guest the guest has not yet
    /// acknowledged — emitted or still queued, all of it owed (#3152):
    /// the high-water check's input. Internal for the test suite; the
    /// runner watches the logs.
    var pendingUpstreamBytes: Int {
        lock.lock()
        defer { lock.unlock() }
        return unackedLocked
    }

    /// Buffered bytes not yet covered by `peerAck` — the retention
    /// bound AND the high-water input. Requires `lock`.
    private var unackedLocked: Int {
        let acked = Int32(bitPattern: peerAck &- txBase)
        return tx.count - max(0, Int(acked))
    }

    /// Whether the connection was torn down (stall RST or dead-upstream
    /// RST); a bare ACK to a dead relay would only invite another.
    public var isDead: Bool {
        lock.lock()
        defer { lock.unlock() }
        return dead || rstSent
    }

    // Save the reply template and adopt the segment's (ack, window) pair
    // under TCP's rule that the cumulative ack never retreats: a pair
    // behind `peerAck` is a retransmission's stale snapshot and moves
    // nothing; a pair at the same ack is a legitimate window update.
    // `countStall` limits the counter to pure-ACK segments. Returns true
    // when the stall bound tripped and the RST went out.
    private func observeLocked(_ buf: [UInt8], _ n: Int, countStall: Bool) -> Bool {
        guard n >= 54 else { return dead }
        template = Array(buf[0..<n])
        guard !dead else { return true }
        if let mss = Self.mssOption(buf, n) { peerMSS = mss }
        guard (tcpFlags(buf) & 0x10) != 0 else { return false }
        let ack = tcpAck(buf)
        let wnd = tcpWindow(buf)
        let adv = Int32(bitPattern: ack &- peerAck)
        if adv > 0 {
            if Int32(bitPattern: ack &- srvNxt) > 0 {
                // #2377: an ACK for bytes never sent earns no credit
                // past send-next — RFC 793's "ACK of unsent data" is
                // adopted as the window update it also is, never as the
                // altitude it claims.
                onLog("NET-TCP-RELAY: guest ack 0x\(hex32(ack)) ran \(Int32(bitPattern: ack &- srvNxt)) bytes past send-next 0x\(hex32(srvNxt)); clamped to the advertised window")
                peerAck = srvNxt
            } else {
                peerAck = ack
            }
            peerWnd = wnd
            dupAcks = 0
            fastRtxAck = nil
            // Retention bookkeeping (M179c): free the acked prefix of
            // `tx` — it is the head the reader's high-water check
            // watches — and reset the retransmission state (progress
            // proves the flight is alive). Fully-acked flights disarm.
            let covered = Int(peerAck &- txBase)
            if covered > 0 {
                tx.removeFirst(min(covered, tx.count))
                txBase = peerAck
            }
            rtxAttempts = 0
            rto = Self.rtoFloor
            rtxDeadline = peerAck == srvNxt ? nil : now().addingTimeInterval(rto)
        } else if adv == 0 {
            let sameWindow = wnd == peerWnd
            peerWnd = wnd
            if countStall, Int32(bitPattern: srvNxt &- ack) > 0 {
                // RFC 5681's duplicate-ACK test includes an unchanged
                // advertised window: a same-ack window change is a window
                // update, never loss evidence.
                if sameWindow {
                    dupAcks += 1
                    if dupAcks >= 3 {
                        dupAcks = 0
                        if fastRtxAck != ack {
                            fastRtxAck = ack
                            retransmitLocked("three duplicate ACKs")
                            return dead
                        }
                    }
                } else {
                    dupAcks = 0
                }
            } else {
                dupAcks = 0
            }
        }
        return false
    }

    private func emitLocked(flags: UInt8, payload: [UInt8], seq: UInt32, ack: UInt32) {
        // Injected loss (VIRELAI_NET_DROP rx): every n-th payload-bearing
        // guest-bound segment is counted and discarded — still "sent"
        // sequence-wise, so the guest never acknowledges it and the
        // retransmission path gets exercised exactly like a wire drop.
        if !payload.isEmpty, var d = dropRx {
            d.seen += 1
            dropRx = d
            if d.seen % d.n == 0 {
                d.dropped += 1
                dropRx = d
                onLog("NET-TCP-RELAY: VIRELAI_NET_DROP dropped guest-bound segment #\(d.seen) (seq 0x\(hex32(seq)), \(payload.count) bytes; total dropped rx=\(d.dropped))")
                return
            }
        }
        var reply: [UInt8] = []
        let len = buildTcpReply(&reply, template, template.count, hostMAC, hostPort, seq, ack, flags, payload)
        onFrame?(Array(reply[0..<len]))
    }

    /// (Re)arm the retransmission deadline — called on every emission of
    /// NEW sequence space (a fresh segment or the FIN); retransmits
    /// manage their own backoff. Requires `lock`.
    private func armRtxLocked() {
        if rtxDeadline == nil { rto = Self.rtoFloor }
        if rtxDeadline == nil || rtxDeadline! < now() {
            rtxDeadline = now().addingTimeInterval(rto)
        }
    }

    /// The timer's tick: fire one RTO retransmit when the deadline
    /// passed with bytes still unacknowledged. Internal (not private)
    /// so the test suite steps it by hand under `rtxTimerAutostart =
    /// false` (#3340).
    func tick() {
        lock.lock()
        defer { lock.unlock() }
        guard !dead, began, let deadline = rtxDeadline, now() >= deadline else { return }
        retransmitLocked("RTO \(Int(rto * 1000)) ms")
    }

    /// One retransmission: resend at most one already-emitted,
    /// window- and MSS-capped segment from the oldest unacknowledged
    /// byte (or the FIN when it is that oldest item), or — with the
    /// attempts budget spent — end the stream with the named RST the old
    /// `stallLimit` used to emit. Requires `lock`.
    private func retransmitLocked(_ reason: String) {
        guard Int32(bitPattern: srvNxt &- peerAck) > 0 else {
            rtxDeadline = nil
            return
        }
        guard began, !dead else { return }
        guard rtxAttempts < Self.retryLimit else {
            emitResetLocked()
            onLog("NET-TCP-RELAY: 0x\(hex32(srvNxt &- peerAck)) bytes unacknowledged after \(rtxAttempts) retransmission attempts — the guest cannot confirm them; sent RST")
            return
        }
        rtxAttempts += 1
        let mss = peerMSS == 0 ? Self.payloadBound : min(Int(peerMSS), Self.payloadBound)
        let edge = peerAck &+ UInt32(peerWnd)
        let seq = peerAck
        var resent = 0
        // Data comes only from sequence space emitted before `srvNxt`;
        // the still-queued tail of `tx` is new data, not a retransmit.
        let sentCount = min(tx.count, Int(srvNxt &- txBase))
        let dataEnd = txBase &+ UInt32(sentCount)
        if Int32(bitPattern: seq &- dataEnd) < 0 {
            let avail = Int32(bitPattern: edge &- seq)
            if avail > 0 {
                let off = Int(seq &- txBase)
                let count = min(mss, min(Int(avail), Int(dataEnd &- seq)))
                if count > 0 {
                    emitLocked(flags: 0x10, payload: Array(tx[off..<off + count]), seq: seq, ack: rcvNxt)
                    resent += count
                }
            }
        }
        if finSent, seq == (srvNxt &- 1) {
            emitLocked(flags: 0x11, payload: [], seq: seq, ack: rcvNxt)
        }
        rto = min(rto * 2, Self.rtoCeiling)
        rtxDeadline = now().addingTimeInterval(rto)
        onLog("NET-TCP-RELAY: retransmitted \(resent) bytes from seq 0x\(hex32(peerAck)) (\(reason); attempt \(rtxAttempts)/\(Self.retryLimit))")
    }

    /// Resolve `VIRELAI_NET_DROP` for this connection: the environment
    /// switch first; absent, a `net-drop-<tag>` file beside the run's
    /// serial log (the gate DSL's only per-run channel into the runner —
    /// the tag comes from the harness-owned `--serial .../vm-serial-<tag>.log`
    /// argv, which this process can read itself). Absent both, nothing
    /// changes. Requires `lock`.
    private func resolveDropLocked() {
        var spec: String?
        // getenv, not ProcessInfo.environment: the snapshot is taken at
        // launch, and the test suite (and any operator re-arming a live
        // process) needs the value read when the connection begins.
        if let env = getenv("VIRELAI_NET_DROP") {
            spec = String(cString: env)
        } else {
            spec = Self.dropSpecFromArgv()
        }
        guard let spec else { return }
        guard let rules = parseNetDropSpec(spec) else {
            onLog("NET-TCP-RELAY: ignoring malformed VIRELAI_NET_DROP '\(spec)' (want <rx|tx>:<n>)")
            return
        }
        for rule in rules {
            switch rule.dir {
            case .rx: dropRx = (n: rule.n, seen: 0, dropped: 0)
            case .tx: dropTx = (n: rule.n, seen: 0, dropped: 0)
            }
        }
        onLog("NET-TCP-RELAY: VIRELAI_NET_DROP armed (\(rules.map { "\($0.dir == .rx ? "rx" : "tx"):\($0.n)" }.joined(separator: ","))) — every n-th data segment in those directions is discarded")
    }

    /// The gate leg's drop rule: the run tag comes from the
    /// `--serial .../vm-serial-<tag>.log` argv; the rule file is
    /// `net-drop-<tag>` (then `net-drop-<base>` with a `-NN` repeat
    /// suffix stripped) in the same directory. nil outside a vgate run.
    private static func dropSpecFromArgv() -> String? {
        let args = ProcessInfo.processInfo.arguments
        guard let i = args.firstIndex(of: "--serial"), i + 1 < args.count else { return nil }
        let serial = args[i + 1] as NSString
        let base = serial.lastPathComponent
        guard base.hasPrefix("vm-serial-"), base.hasSuffix(".log") else { return nil }
        var tag = String(base.dropFirst("vm-serial-".count).dropLast(".log".count))
        let dir = serial.deletingLastPathComponent
        for candidate in [tag, tag.replacingOccurrences(of: #"-\d+$"#, with: "", options: .regularExpression)] {
            if let body = try? String(contentsOfFile: dir + "/net-drop-" + candidate, encoding: .utf8) {
                return body
            }
        }
        return nil
    }

    private func emitResetLocked() {
        guard !rstSent, template.count >= 54 else { return }
        rstSent = true
        dead = true
        rtxTimer?.cancel()
        rtxTimer = nil
        // Every death path tears the upstream down (#2369): hand the fd
        // back and half-close it so the reader's EOF/exit checks can
        // finish the job — a live socket held past the RST is a
        // per-connection fd + thread + tx buffer leak.
        let old = fd
        fd = -1
        emitLocked(flags: 0x14, payload: [], seq: srvNxt, ack: rcvNxt)
        if old >= 0 { Darwin.shutdown(old, SHUT_RDWR) }
    }

    /// The MSS option (kind 2, length 4) in a segment's option area —
    /// absent, or nil on a malformed option list.
    private static func mssOption(_ buf: [UInt8], _ n: Int) -> UInt16? {
        guard n >= 54 else { return nil }
        let doff = Int(buf[46] >> 4)
        guard doff > 5 else { return nil }
        let end = min(n, 34 + doff * 4)
        var i = 54
        while i < end {
            let kind = buf[i]
            if kind == 0 { return nil }                    // end of list
            if kind == 1 { i += 1; continue }              // NOP
            guard i + 1 < end else { return nil }
            let len = Int(buf[i + 1])
            if len < 2 || i + len > end { return nil }
            if kind == 2 && len == 4 {
                return (UInt16(buf[i + 2]) << 8) | UInt16(buf[i + 3])
            }
            i += len
        }
        return nil
    }
}
