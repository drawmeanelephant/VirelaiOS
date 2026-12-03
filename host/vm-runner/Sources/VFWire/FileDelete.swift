// #4086: the legacy file channel's delete helper, factored VZ-free so the
// mutation contract is testable without booting a VM.
import Foundation
#if canImport(Darwin)
import Darwin
#endif

extension VFWire {
    /// DELETE [path]: the payload is the raw root-relative path bytes. The
    /// operation acts on the leaf directory entry itself: unlinkat(2) for a
    /// non-directory (including a symlink), unlinkat(2)+AT_REMOVEDIR for a
    /// directory. There is deliberately no FileManager.removeItem call here —
    /// that API is recursive for a non-empty directory.
    public static func delete(root: URL, payload: [UInt8]) -> UInt8 {
        deleteForTesting(root: root, payload: payload, afterParentOpen: nil)
    }

    static func deleteForTesting(root: URL, payload: [UInt8], afterParentOpen: (() -> Void)?) -> UInt8 {
        guard let path = String(bytes: payload, encoding: .utf8),
              let target = deletePath(path: path) else {
            return stHostError
        }
        #if canImport(Darwin)
        let parent = openDeleteParent(root: root, components: target.parentComponents)
        guard parent.error == 0 else {
            return parent.error == ENOENT ? stNotFound : stHostError
        }
        defer { close(parent.fd) }

        afterParentOpen?()

        var sb = stat()
        var statError: Int32 = 0
        let statRC = target.leaf.withCString { leaf in
            let rc = fstatat(parent.fd, leaf, &sb, AT_SYMLINK_NOFOLLOW)
            if rc != 0 { statError = errno }
            return rc
        }
        guard statRC == 0 else {
            return statError == ENOENT ? stNotFound : stHostError
        }

        let flags = (sb.st_mode & S_IFMT) == S_IFDIR ? AT_REMOVEDIR : 0
        var unlinkError: Int32 = 0
        let unlinkRC = target.leaf.withCString { leaf in
            let rc = unlinkat(parent.fd, leaf, flags)
            if rc != 0 { unlinkError = errno }
            return rc
        }
        guard unlinkRC != 0 else { return stOk }
        return unlinkError == ENOENT ? stNotFound : stHostError
        #else
        // No platform-specific non-recursive primitive wired yet: refuse
        // before mutation rather than falling back to a recursive remove.
        return stUnsupported
        #endif
    }

    private struct DeletePath {
        let parentComponents: [String]
        let leaf: String
    }

    private static func deletePath(path: String) -> DeletePath? {
        guard !path.hasPrefix("/"), !path.utf8.contains(0) else { return nil }
        let components = path.split(separator: "/")
        guard let leaf = components.last, leaf != ".", leaf != "..",
              !components.contains(where: { $0 == ".." || $0.contains("\\") }) else {
            return nil
        }
        // Delete acts on the leaf entry, not its symlink target. The parent
        // chain is validated lexically here and pinned with no-follow
        // directory descriptors before the leaf is inspected or removed.
        return DeletePath(
            parentComponents: components.dropLast().map(String.init),
            leaf: String(leaf)
        )
    }

    #if canImport(Darwin)
    private static func openDeleteParent(root: URL, components: [String]) -> (fd: Int32, error: Int32) {
        // The root itself is host configuration: open(2) follows that
        // configured alias once, then the descriptor pins the directory.
        // Every guest-supplied parent component below it must be a real
        // directory, never a symlink.
        var openError: Int32 = 0
        var current = root.path.withCString { path in
            let fd = open(path, O_SEARCH | O_DIRECTORY | O_CLOEXEC)
            if fd < 0 { openError = errno }
            return fd
        }
        guard current >= 0 else { return (-1, openError) }

        for component in components where component != "." {
            var componentError: Int32 = 0
            let next = component.withCString { name in
                let fd = openat(current, name, O_SEARCH | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW)
                if fd < 0 { componentError = errno }
                return fd
            }
            guard next >= 0 else {
                close(current)
                return (-1, componentError)
            }
            close(current)
            current = next
        }
        return (current, 0)
    }
    #endif
}
