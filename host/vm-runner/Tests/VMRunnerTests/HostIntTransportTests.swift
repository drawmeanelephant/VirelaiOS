import XCTest

@testable import VMRunner

/// M221b (#4050): the host-integration lanes are signed files in the armed
/// share, not custom-virtio clients. The runner's transport resolution must
/// accept either host file transport and still refuse a shareless lane
/// loudly.
final class HostIntTransportTests: XCTestCase {
    func testCvcFileShareResolves() {
        XCTAssertEqual(
            hostIntShareDir(cvcFileShareDir: "/tmp/cvc", virtioFSShareDir: nil),
            "/tmp/cvc")
    }

    func testVirtioFSShareResolves() {
        XCTAssertEqual(
            hostIntShareDir(cvcFileShareDir: nil, virtioFSShareDir: "/tmp/vfs"),
            "/tmp/vfs")
    }

    func testCvcFileKeepsPrecedenceWhenBothTransportsAreArmed() {
        XCTAssertEqual(
            hostIntShareDir(cvcFileShareDir: "/tmp/cvc", virtioFSShareDir: "/tmp/vfs"),
            "/tmp/cvc")
    }

    func testEitherTransportSatisfiesEveryLane() {
        for flag in ["--host-clipboard", "--host-drop", "--host-notify",
                     "--host-outbox", "--host-speech", "--host-print"] {
            XCTAssertNil(hostIntTransportRefusal(
                flag: flag, cvcFileShareDir: nil, virtioFSShareDir: "/tmp/vfs"), flag)
        }
    }

    func testSharelessLaneRefusalNamesEveryTransport() {
        let refusal = hostIntTransportRefusal(
            flag: "--host-clipboard", cvcFileShareDir: nil, virtioFSShareDir: nil)
        XCTAssertNotNil(refusal)
        XCTAssertTrue(refusal?.contains("--cvc-file <share-dir>") == true)
        XCTAssertTrue(refusal?.contains("--virtio-fs <share-dir>") == true)
        XCTAssertTrue(refusal?.contains("profile share") == true)
    }
}
