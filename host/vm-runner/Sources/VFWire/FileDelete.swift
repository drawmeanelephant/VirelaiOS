// #4086: the legacy file channel's delete helper, factored VZ-free so the
// mutation contract is testable without booting a VM.
import Foundation
#if canImport(Darwin)
import Darwin
#endif

extension VFWire {
    /// DELETE [path]: the payload is the raw root-relative path bytes. The
    /// operation acts on the leaf directory entry itself: unlink(2) for a
    /// non-directory (including a symlink), rmdir(2) for a directory. There
    /// is deliberately no FileManager.removeItem call here — that API is
    /// recursive for a non-empty directory.
    public static func delete(root: URL, payload: [UInt8]) -> UInt8 {
        guard let path = String(bytes: payload, encoding: .utf8),
              let url = deletePath(root: root, path: path) else {
            return stHostError
        }
        #if canImport(Darwin)
        var sb = stat()
        guard lstat(url.path, &sb) == 0 else {
            return errno == ENOENT ? stNotFound : stHostError
        }
        let rc = (sb.st_mode & S_IFMT) == S_IFDIR ? rmdir(url.path) : unlink(url.path)
        guard rc != 0 else { return stOk }
        return errno == ENOENT ? stNotFound : stHostError
        #else
        // No platform-specific non-recursive primitive wired yet: refuse
        // before mutation rather than falling back to a recursive remove.
        return stUnsupported
        #endif
    }

    private static func deletePath(root: URL, path: String) -> URL? {
        guard !path.hasPrefix("/"), !path.utf8.contains(0) else { return nil }
        let components = path.split(separator: "/")
        guard let leaf = components.last, leaf != ".", leaf != "..",
              !components.contains(where: { $0 == ".." || $0.contains("\\") }),
              let parent = resolveSubpath(root: root, path: components.dropLast().joined(separator: "/")) else {
            return nil
        }
        // Delete acts on the leaf entry, not its symlink target. Resolving
        // only the parent keeps an in-root symlink removable without touching
        // the object it names, while an intermediate symlink escape is still
        // refused by resolveSubpath.
        return parent.appendingPathComponent(String(leaf))
    }
}
