// #4086: the legacy file channel's delete helper, factored VZ-free so the
// mutation contract is testable without booting a VM.
import Foundation
#if canImport(Darwin)
import Darwin
#endif

extension VFWire {
    /// DELETE [path]: the payload is the raw root-relative path bytes. The
    /// share root is pinned once as a directory descriptor, and the leaf is
    /// removed with unlinkat(2)+AT_RESOLVE_BENEATH rather than by rewalking
    /// a validated pathname. Plain unlink removes non-directories (including
    /// symlinks themselves); when macOS reports EPERM for a directory, the
    /// same path is retried with AT_RESOLVE_BENEATH|AT_REMOVEDIR. There is
    /// deliberately no FileManager.removeItem call here — that API is
    /// recursive for a non-empty directory.
    ///
    /// This is hardening, not a hostile-mutation proof: static escapes and
    /// replacements already in place before kernel resolution starts refuse,
    /// but an ancestor renamed during resolution can move the target
    /// namespace outside the share. Full containment under concurrent host
    /// filesystem mutation remains future B3-style work.
    public static func delete(root: URL, payload: [UInt8]) -> UInt8 {
        deleteForTesting(root: root, payload: payload, afterRootOpen: nil)
    }

    static func deleteForTesting(root: URL, payload: [UInt8], afterRootOpen: (() -> Void)?) -> UInt8 {
        guard let path = String(bytes: payload, encoding: .utf8),
              let relativePath = deletePath(path: path) else {
            return stHostError
        }
        #if canImport(Darwin)
        var openError: Int32 = 0
        let rootFD = root.path.withCString { rootPath in
            let fd = open(rootPath, O_SEARCH | O_DIRECTORY | O_CLOEXEC)
            if fd < 0 { openError = errno }
            return fd
        }
        guard rootFD >= 0 else {
            return openError == ENOENT ? stNotFound : stHostError
        }
        defer { close(rootFD) }

        afterRootOpen?()

        var firstError: Int32 = 0
        let firstRC = relativePath.withCString { leafPath in
            let rc = unlinkat(rootFD, leafPath, AT_RESOLVE_BENEATH)
            if rc != 0 { firstError = errno }
            return rc
        }
        if firstRC == 0 { return stOk }

        // macOS unlinkat(2) reports EPERM for a directory without
        // AT_REMOVEDIR (EISDIR is accepted defensively for the same shape).
        // Retrying the directory form is not a userspace type classification:
        // both attempts pass the same path to unlinkat with
        // AT_RESOLVE_BENEATH, and AT_REMOVEDIR is non-recursive. The
        // ancestor-rename residual documented above applies to both attempts.
        var finalError = firstError
        if firstError == EPERM || firstError == EISDIR {
            var secondError: Int32 = 0
            let secondRC = relativePath.withCString { leafPath in
                let rc = unlinkat(rootFD, leafPath, AT_RESOLVE_BENEATH | AT_REMOVEDIR)
                if rc != 0 { secondError = errno }
                return rc
            }
            if secondRC == 0 { return stOk }
            finalError = secondError
        }
        return finalError == ENOENT ? stNotFound : stHostError
        #else
        // No platform-specific non-recursive primitive wired yet: refuse
        // before mutation rather than falling back to a recursive remove.
        return stUnsupported
        #endif
    }

    private static func deletePath(path: String) -> String? {
        guard !path.hasPrefix("/"), !path.utf8.contains(0) else { return nil }
        let components = path.split(separator: "/")
        guard let leaf = components.last, leaf != ".", leaf != "..",
              !components.contains(where: { $0 == ".." || $0.contains("\\") }) else {
            return nil
        }
        // Delete acts on the leaf entry, not its symlink target. Relative
        // intermediate symlinks can resolve inside the pinned root. Absolute
        // intermediate symlink restarts refuse even when their target text is
        // inside the share: supporting them would require a userspace
        // readlink/rewrite pass, which is check-then-use resolution. Escaping
        // intermediate symlinks also refuse; concurrent ancestor renames are
        // the documented residual above, not a case this API pins.
        return components.map(String.init).joined(separator: "/")
    }
}
