import Foundation
import XCTest
@testable import VFWire
#if canImport(Darwin)
import Darwin
#else
import Glibc
#endif

final class FileDeleteTests: XCTestCase {
    private func temporaryShare() throws -> URL {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        addTeardownBlock { try? FileManager.default.removeItem(at: root) }
        return root
    }

    private func write(_ root: URL, _ path: String, _ text: String) throws {
        try Data(text.utf8).write(to: root.appendingPathComponent(path))
    }

    private func read(_ root: URL, _ path: String) throws -> String {
        String(decoding: try Data(contentsOf: root.appendingPathComponent(path)), as: UTF8.self)
    }

    private func delete(_ root: URL, _ path: String) -> UInt8 {
        VFWire.delete(root: root, payload: Array(path.utf8))
    }

    private func entryExists(_ url: URL) -> Bool {
        var st = stat()
        return lstat(url.path, &st) == 0
    }

    #if canImport(Darwin)
    func testRegularFileDeletes() throws {
        let root = try temporaryShare()
        try write(root, "file.txt", "payload")
        XCTAssertEqual(delete(root, "file.txt"), VFWire.stOk)
        XCTAssertFalse(entryExists(root.appendingPathComponent("file.txt")))
    }

    func testEmptyDirectoryDeletes() throws {
        let root = try temporaryShare()
        let dir = root.appendingPathComponent("empty")
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: false)
        XCTAssertEqual(delete(root, "empty"), VFWire.stOk)
        XCTAssertFalse(entryExists(dir))
    }

    func testNonEmptyDirectoryRefusesAndPreservesEveryEntry() throws {
        let root = try temporaryShare()
        let dir = root.appendingPathComponent("tree")
        try FileManager.default.createDirectory(at: dir.appendingPathComponent("nested"), withIntermediateDirectories: true)
        try write(root, "tree/keep.txt", "keep")
        try write(root, "tree/nested/child.txt", "child")
        XCTAssertEqual(delete(root, "tree"), VFWire.stHostError)
        XCTAssertTrue(entryExists(dir))
        XCTAssertEqual(try read(root, "tree/keep.txt"), "keep")
        XCTAssertEqual(try read(root, "tree/nested/child.txt"), "child")
    }

    func testMissingPathIsNotFound() throws {
        let root = try temporaryShare()
        XCTAssertEqual(delete(root, "missing"), VFWire.stNotFound)
        XCTAssertEqual(delete(root, "missing/nested"), VFWire.stNotFound)
    }

    func testNonDirectoryIntermediateIsHostError() throws {
        let root = try temporaryShare()
        try write(root, "notdir", "file")
        XCTAssertEqual(delete(root, "notdir/leaf"), VFWire.stHostError)
        XCTAssertEqual(try read(root, "notdir"), "file")
    }

    func testExecuteOnlyParentStillDeletes() throws {
        let root = try temporaryShare()
        let dir = root.appendingPathComponent("execute-only")
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: false)
        try write(root, "execute-only/victim", "victim")
        XCTAssertEqual(chmod(dir.path, 0o300), 0)
        defer { chmod(dir.path, 0o700) }
        XCTAssertEqual(delete(root, "execute-only/victim"), VFWire.stOk)
        XCTAssertFalse(entryExists(dir.appendingPathComponent("victim")))
    }

    func testLeafSymlinkToFileDeletesOnlyTheLink() throws {
        let root = try temporaryShare()
        try write(root, "target.txt", "target")
        let link = root.appendingPathComponent("link")
        try FileManager.default.createSymbolicLink(atPath: link.path, withDestinationPath: "target.txt")
        XCTAssertEqual(delete(root, "link"), VFWire.stOk)
        XCTAssertFalse(entryExists(link))
        XCTAssertEqual(try read(root, "target.txt"), "target")
    }

    func testLeafSymlinkToNonEmptyDirectoryDeletesOnlyTheLink() throws {
        let root = try temporaryShare()
        try FileManager.default.createDirectory(at: root.appendingPathComponent("target"), withIntermediateDirectories: false)
        try write(root, "target/keep.txt", "keep")
        let link = root.appendingPathComponent("dirlink")
        try FileManager.default.createSymbolicLink(atPath: link.path, withDestinationPath: "target")
        XCTAssertEqual(delete(root, "dirlink"), VFWire.stOk)
        XCTAssertFalse(entryExists(link))
        XCTAssertTrue(entryExists(root.appendingPathComponent("target")))
        XCTAssertEqual(try read(root, "target/keep.txt"), "keep")
    }

    func testDanglingLeafSymlinkDeletes() throws {
        let root = try temporaryShare()
        let link = root.appendingPathComponent("dangling")
        try FileManager.default.createSymbolicLink(atPath: link.path, withDestinationPath: "missing")
        XCTAssertEqual(delete(root, "dangling"), VFWire.stOk)
        XCTAssertFalse(entryExists(link))
    }

    func testLeafSymlinkEscapeDeletesOnlyTheInsideLink() throws {
        let root = try temporaryShare()
        let outside = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: outside, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: outside) }
        try Data("outside".utf8).write(to: outside.appendingPathComponent("victim.txt"))
        let link = root.appendingPathComponent("outsidelink")
        try FileManager.default.createSymbolicLink(atPath: link.path, withDestinationPath: outside.path)
        XCTAssertEqual(delete(root, "outsidelink"), VFWire.stOk)
        XCTAssertFalse(entryExists(link))
        XCTAssertEqual(String(decoding: try Data(contentsOf: outside.appendingPathComponent("victim.txt")), as: UTF8.self), "outside")
    }

    func testIntermediateSymlinkEscapeIsRefused() throws {
        let root = try temporaryShare()
        let outside = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: outside, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: outside) }
        try Data("outside".utf8).write(to: outside.appendingPathComponent("victim.txt"))
        try FileManager.default.createSymbolicLink(atPath: root.appendingPathComponent("escape").path, withDestinationPath: outside.path)
        try FileManager.default.createSymbolicLink(atPath: root.appendingPathComponent("rel-escape").path, withDestinationPath: "../\(outside.lastPathComponent)")
        XCTAssertEqual(delete(root, "escape/victim.txt"), VFWire.stHostError)
        XCTAssertEqual(delete(root, "rel-escape/victim.txt"), VFWire.stHostError)
        XCTAssertTrue(entryExists(root.appendingPathComponent("escape")))
        XCTAssertTrue(entryExists(root.appendingPathComponent("rel-escape")))
        XCTAssertEqual(String(decoding: try Data(contentsOf: outside.appendingPathComponent("victim.txt")), as: UTF8.self), "outside")
    }

    func testInRootIntermediateSymlinkDeletesThroughBeneathResolution() throws {
        let root = try temporaryShare()
        try FileManager.default.createDirectory(at: root.appendingPathComponent("target"), withIntermediateDirectories: false)
        try write(root, "target/victim.txt", "victim")
        try FileManager.default.createDirectory(at: root.appendingPathComponent("target/empty"), withIntermediateDirectories: false)
        try FileManager.default.createSymbolicLink(atPath: root.appendingPathComponent("alias").path, withDestinationPath: "target")
        XCTAssertEqual(delete(root, "alias/victim.txt"), VFWire.stOk)
        XCTAssertEqual(delete(root, "alias/empty"), VFWire.stOk)
        XCTAssertFalse(entryExists(root.appendingPathComponent("target/victim.txt")))
        XCTAssertFalse(entryExists(root.appendingPathComponent("target/empty")))
        XCTAssertTrue(entryExists(root.appendingPathComponent("target")))
        XCTAssertTrue(entryExists(root.appendingPathComponent("alias")))
    }

    func testAbsoluteInRootIntermediateSymlinkIsRefusedAsIntentionalHardening() throws {
        // AT_RESOLVE_BENEATH refuses an absolute symlink restart even when the
        // target is inside the share. Supporting it would require readlink +
        // rewrite in userspace, a check-then-use resolver.
        let root = try temporaryShare()
        try FileManager.default.createDirectory(at: root.appendingPathComponent("target"), withIntermediateDirectories: false)
        try write(root, "target/victim.txt", "victim")
        try FileManager.default.createSymbolicLink(atPath: root.appendingPathComponent("absolute-alias").path, withDestinationPath: root.appendingPathComponent("target").path)

        XCTAssertEqual(delete(root, "absolute-alias/victim.txt"), VFWire.stHostError)
        XCTAssertEqual(try read(root, "target/victim.txt"), "victim")
        XCTAssertTrue(entryExists(root.appendingPathComponent("absolute-alias")))
    }

    func testPreResolutionParentRenameOutOfRootAfterOpenIsRefusedAndVictimPreserved() throws {
        // The hook runs after the root is pinned and before the first unlinkat
        // attempt. This pins the pre-resolution escaping replacement case only;
        // an ancestor renamed during kernel resolution is the documented residual.
        let root = try temporaryShare()
        let outside = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: outside, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: outside) }
        try FileManager.default.createDirectory(at: root.appendingPathComponent("real"), withIntermediateDirectories: false)
        try write(root, "real/victim", "inside")
        let real = root.appendingPathComponent("real")
        let moved = outside.appendingPathComponent("real")

        let status = VFWire.deleteForTesting(root: root, payload: Array("real/victim".utf8)) {
            XCTAssertEqual(Darwin.rename(real.path, moved.path), 0)
            XCTAssertEqual(Darwin.symlink(moved.path, real.path), 0)
        }

        XCTAssertEqual(status, VFWire.stHostError)
        XCTAssertEqual(String(decoding: try Data(contentsOf: moved.appendingPathComponent("victim")), as: UTF8.self), "inside")
        XCTAssertTrue(entryExists(real))
    }

    func testLeafReplacementBeforeUnlinkWithNonEmptyDirectoryNeverRecurses() throws {
        let root = try temporaryShare()
        try write(root, "leaf", "original")
        let leaf = root.appendingPathComponent("leaf")

        let status = VFWire.deleteForTesting(root: root, payload: Array("leaf".utf8)) {
            XCTAssertEqual(Darwin.unlink(leaf.path), 0)
            XCTAssertEqual(Darwin.mkdir(leaf.path, 0o700), 0)
            XCTAssertTrue(FileManager.default.createFile(atPath: leaf.appendingPathComponent("keep").path, contents: Data("keep".utf8)))
        }

        XCTAssertEqual(status, VFWire.stHostError)
        XCTAssertTrue(entryExists(leaf))
        XCTAssertEqual(try read(root, "leaf/keep"), "keep")
    }

    func testRootAliasesAreRefusedAndShareSurvives() throws {
        for path in ["", ".", "./"] {
            let root = try temporaryShare()
            try write(root, "keep.txt", "keep")
            XCTAssertEqual(delete(root, path), VFWire.stHostError)
            XCTAssertTrue(entryExists(root))
            XCTAssertEqual(try read(root, "keep.txt"), "keep")
        }
    }

    func testMalformedAndEscapingPathsNeverMutate() throws {
        let root = try temporaryShare()
        try write(root, "victim.txt", "victim")
        let absolute = Array(root.appendingPathComponent("victim.txt").path.utf8)
        for payload in [
            Array("victim.txt\0junk".utf8),
            absolute,
            Array("../victim.txt".utf8),
            Array("sub/../victim.txt".utf8),
            Array("victim.txt\\..\\escape".utf8),
            [0xff, 0xfe],
        ] {
            XCTAssertEqual(VFWire.delete(root: root, payload: payload), VFWire.stHostError)
            XCTAssertEqual(try read(root, "victim.txt"), "victim")
        }
    }
    #endif
}
