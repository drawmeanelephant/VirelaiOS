import CryptoKit
import Foundation
import Virtualization

// MARK: - VSockInput — the M221c (#4051) saveable input endpoint
//
// `virelai-input/1` mirrors the virelai-ctl/1 pre-auth shape with a
// distinct port, HMAC domain and SECRETS.TXT row. After authentication the
// stream carries the fixed 16-byte records of custom-virtio queue 3
// verbatim: kind 1 keyboard boot report, kind 2 absolute pointer, kind 5
// wheel. Writes preserve script order on one serial session queue; the
// pending-write bound plus vsock flow control are the backpressure edge.
// Keys, challenges, MACs and payload bytes are never logged.

enum VSockInputWire {
    static let proto = "virelai-input/1"
    static let authDomain = "VIRELAI-INPUT/1 hmac-sha256"
    static let secretName = "vsock-input"
    static let secretUID = "0"
    static let defaultPort: UInt32 = 1210
    static let preAuthLimit = 256
    static let maxPendingWrites = 256
    static let inputMsgLen = 16

    static func loadKey(shareDir: URL) -> Data? {
        let url = shareDir.appendingPathComponent("SECRETS.TXT")
        guard let raw = try? String(contentsOf: url, encoding: .utf8) else { return nil }
        var lines = raw.split(separator: "\n", omittingEmptySubsequences: false).map(String.init)
        guard let first = lines.first, first.trimmingCharacters(in: .whitespacesAndNewlines) == "#v1" else { return nil }
        lines.removeFirst()
        for line in lines {
            let fields = line.replacingOccurrences(of: "\r", with: "").split(separator: "\t", omittingEmptySubsequences: false).map(String.init)
            guard fields.count >= 3, fields[0] == secretName, fields[1] == secretUID else { continue }
            let key = Data(fields[2].utf8)
            if !key.isEmpty { return key }
        }
        return nil
    }

    static func macHex(key: Data, challenge: [UInt8]) -> String {
        var msg = Data(authDomain.utf8)
        msg.append(0)
        msg.append(contentsOf: challenge)
        let mac = HMAC<SHA256>.authenticationCode(for: msg, using: SymmetricKey(data: key))
        return mac.map { String(format: "%02x", $0) }.joined()
    }

    static func authMAC(fromLine line: String) -> String? {
        guard let at = line.range(of: "\"auth\":\"") else { return nil }
        let rest = line[at.upperBound...]
        guard let end = rest.firstIndex(of: "\"") else { return nil }
        let mac = String(rest[..<end])
        guard mac.count == 64, mac.allSatisfy({ $0.isHexDigit }), mac == mac.lowercased() else { return nil }
        return mac
    }

    static func keyboardMessage(mods: UInt8, usage: UInt8, isDown: Bool) -> Data {
        var msg = Data(repeating: 0, count: inputMsgLen)
        msg[0] = 1
        msg[2] = 8
        if isDown {
            msg[4] = mods
            msg[6] = usage
        }
        return msg
    }

    static func pointerMessage(x: UInt16, y: UInt16, buttons: UInt8) -> Data {
        var msg = Data(repeating: 0, count: inputMsgLen)
        msg[0] = 2
        msg[2] = 5
        msg[4] = buttons
        msg[5] = UInt8(x & 0xff)
        msg[6] = UInt8((x >> 8) & 0xff)
        msg[7] = UInt8(y & 0xff)
        msg[8] = UInt8((y >> 8) & 0xff)
        return msg
    }

    static func wheelMessage(x: UInt16, y: UInt16, dx: Int16, dy: Int16) -> Data {
        var msg = Data(repeating: 0, count: inputMsgLen)
        msg[0] = 5
        msg[2] = 8
        msg[4] = UInt8(x & 0xff)
        msg[5] = UInt8((x >> 8) & 0xff)
        msg[6] = UInt8(y & 0xff)
        msg[7] = UInt8((y >> 8) & 0xff)
        let udy = UInt16(bitPattern: dy)
        let udx = UInt16(bitPattern: dx)
        msg[8] = UInt8(udy & 0xff)
        msg[9] = UInt8((udy >> 8) & 0xff)
        msg[10] = UInt8(udx & 0xff)
        msg[11] = UInt8((udx >> 8) & 0xff)
        return msg
    }
}

final class VSockInputSession {
    private let connection: VZVirtioSocketConnection
    private let key: Data
    fileprivate let queue = DispatchQueue(label: "vsock-input-session")
    private let onDone: (VSockInputSession) -> Void
    private let lock = NSLock()
    private var pendingWrites = 0
    private var authed = false

    init(connection: VZVirtioSocketConnection, key: Data, onDone: @escaping (VSockInputSession) -> Void) {
        self.connection = connection
        self.key = key
        self.onDone = onDone
    }

    func start() { queue.async { [self] in runAuth() } }

    private func writeAll(_ data: Data) -> Bool {
        data.withUnsafeBytes { raw in
            var sent = 0
            while sent < data.count {
                let n = Darwin.write(connection.fileDescriptor, raw.baseAddress! + sent, data.count - sent)
                if n <= 0 { return false }
                sent += n
            }
            return true
        }
    }

    private func readLine(limit: Int) -> [UInt8]? {
        var pending = [UInt8]()
        var chunk = [UInt8](repeating: 0, count: 256)
        while pending.count < limit {
            let n = chunk.withUnsafeMutableBytes { raw in
                Darwin.read(connection.fileDescriptor, raw.baseAddress!, raw.count)
            }
            if n <= 0 { return nil }
            pending.append(contentsOf: chunk[..<n])
            if let nl = pending.firstIndex(of: 0x0a) { return Array(pending[..<nl]) }
        }
        return nil
    }

    private func runAuth() {
        print("VSOCK-INPUT: session opened dport=\(connection.destinationPort) sport=\(connection.sourcePort)")
        var tv = timeval(tv_sec: 10, tv_usec: 0)
        _ = setsockopt(connection.fileDescriptor, SOL_SOCKET, SO_RCVTIMEO, &tv, socklen_t(MemoryLayout<timeval>.size))
        var one: Int32 = 1
        _ = setsockopt(connection.fileDescriptor, SOL_SOCKET, SO_NOSIGPIPE, &one, socklen_t(MemoryLayout<Int32>.size))
        _ = fcntl(connection.fileDescriptor, F_SETNOSIGPIPE, 1)

        var rng = SystemRandomNumberGenerator()
        let challenge = (0..<32).map { _ in UInt8.random(in: .min ... .max, using: &rng) }
        let hex = challenge.map { String(format: "%02x", $0) }.joined()
        guard writeAll(Data("{\"proto\":\"virelai-input/1\",\"challenge\":\"\(hex)\"}\n".utf8)) else { close(); return }
        guard let lineBytes = readLine(limit: VSockInputWire.preAuthLimit) else {
            _ = writeAll(Data("{\"ok\":false,\"error\":{\"code\":\"auth_timeout\"}}\n".utf8))
            print("VSOCK-INPUT: refuse code=auth_timeout")
            close()
            return
        }
        let line = String(decoding: lineBytes, as: UTF8.self)
        let got = VSockInputWire.authMAC(fromLine: line) ?? ""
        let want = VSockInputWire.macHex(key: key, challenge: challenge)
        guard got.count == 64, got == want else {
            _ = writeAll(Data("{\"ok\":false,\"error\":{\"code\":\"auth_failed\"}}\n".utf8))
            print("VSOCK-INPUT: refuse code=auth_failed")
            close()
            return
        }
        guard writeAll(Data("{\"ok\":true}\n".utf8)) else { close(); return }
        lock.lock(); authed = true; lock.unlock()
        print("VSOCK-INPUT: authed")
        VSockInputHub.shared.adopt(self)
    }

    /// Queue one already-framed input record. FIFO order is the session
    /// queue; the caller's retry sees false only when the bounded pending
    /// write set is full or the stream is not authenticated yet.
    func enqueueFrame(_ data: Data, completion: @escaping (Bool) -> Void) -> Bool {
        lock.lock()
        guard authed, pendingWrites < VSockInputWire.maxPendingWrites else {
            lock.unlock()
            return false
        }
        pendingWrites += 1
        lock.unlock()
        queue.async { [self] in
            let ok = writeAll(data)
            lock.lock(); pendingWrites -= 1; lock.unlock()
            completion(ok)
        }
        return true
    }

    private func close() {
        connection.close()
        onDone(self)
    }

    func end() { close() }
}

/// The process-wide seam ScriptEngine uses: the currently authenticated
/// input session. Only one input session is admitted at a time.
final class VSockInputHub {
    static let shared = VSockInputHub()
    private let lock = NSLock()
    private var session: VSockInputSession?

    func adopt(_ session: VSockInputSession) {
        lock.lock(); self.session = session; lock.unlock()
    }

    func drop(_ session: VSockInputSession) {
        lock.lock()
        if self.session === session { self.session = nil }
        lock.unlock()
    }

    func enqueueFrame(_ data: Data, completion: @escaping (Bool) -> Void = { _ in }) -> Bool {
        lock.lock()
        let s = session
        lock.unlock()
        guard let s else { return false }
        return s.enqueueFrame(data, completion: completion)
    }
}

final class VSockInputListenerDelegate: NSObject, VZVirtioSocketListenerDelegate {
    private let key: Data
    private var session: VSockInputSession?

    init(key: Data) { self.key = key }

    func listener(_ listener: VZVirtioSocketListener,
                  shouldAcceptNewConnection connection: VZVirtioSocketConnection,
                  from socketDevice: VZVirtioSocketDevice) -> Bool {
        guard session == nil else { return false }
        let s = VSockInputSession(connection: connection, key: key) { [weak self] done in
            self?.session = nil
            VSockInputHub.shared.drop(done)
        }
        session = s
        s.start()
        return true
    }
}
