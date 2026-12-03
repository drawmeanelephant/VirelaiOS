import Foundation
import XCTest

@testable import VMRunner
import VSCtl

final class VSockInputTests: XCTestCase {
    func testInputFramesAreQueueThreeByteShape() {
        let keyDown = VSockInputWire.keyboardMessage(mods: 0x02, usage: 0x04, isDown: true)
        XCTAssertEqual(Array(keyDown), [1, 0, 8, 0, 0x02, 0, 0x04, 0, 0, 0, 0, 0, 0, 0, 0, 0])
        let keyUp = VSockInputWire.keyboardMessage(mods: 0, usage: 0, isDown: false)
        XCTAssertEqual(Array(keyUp), [1, 0, 8, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
        let ptr = VSockInputWire.pointerMessage(x: 0x4000, y: 0x1234, buttons: 1)
        XCTAssertEqual(Array(ptr), [2, 0, 5, 0, 1, 0x00, 0x40, 0x34, 0x12, 0, 0, 0, 0, 0, 0, 0])
        let wheel = VSockInputWire.wheelMessage(x: 0x4000, y: 0x1234, dx: 2, dy: -3)
        XCTAssertEqual(Array(wheel), [5, 0, 8, 0, 0x00, 0x40, 0x34, 0x12, 0xfd, 0xff, 0x02, 0x00, 0, 0, 0, 0])
    }

    func testInputSecretLoadsOnlyItsOwnV1Row() throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }
        try "#v1\nvsock-ctl\t0\twrong\nvsock-input\t0\tabcdef\n".write(to: dir.appendingPathComponent("SECRETS.TXT"), atomically: true, encoding: .utf8)
        XCTAssertEqual(VSockInputWire.loadKey(shareDir: dir), Data("abcdef".utf8))
        try "#v1\nvsock-ctl\t0\twrong\n".write(to: dir.appendingPathComponent("SECRETS.TXT"), atomically: true, encoding: .utf8)
        XCTAssertNil(VSockInputWire.loadKey(shareDir: dir))
    }

    func testInputAuthDomainAndMACShapeAreDistinct() {
        XCTAssertEqual(VSockInputWire.authDomain, "VIRELAI-INPUT/1 hmac-sha256")
        XCTAssertNotEqual(VSockInputWire.authDomain, VSCtl.authDomain)
        let mac = VSockInputWire.macHex(key: Data("key".utf8), challenge: Array(repeating: 0xa5, count: 32))
        XCTAssertEqual(mac.count, 64)
        XCTAssertTrue(mac.allSatisfy { $0.isHexDigit })
        XCTAssertEqual(VSockInputWire.authMAC(fromLine: "{\"auth\":\"\(mac)\"}\n"), mac)
        XCTAssertNil(VSockInputWire.authMAC(fromLine: "{\"auth\":\"zz\"}"))
    }
}
