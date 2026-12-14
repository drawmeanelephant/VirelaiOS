# 0064 - Exclusive regular-file creation

Slot 79 needs pinned objects, unavailable on the default CVC share. A
directory per save would consume another path component and require a
different write scope. Use the existing slot 23 path and authorization
checks instead. Only `WRITE | CREATE | EXCLUSIVE` (`0x0026`) is valid
with the new bit. Older kernels reject unknown bits.

CVC opcode `0x12` takes a relative path, zero flags and the OPEN reply
shape. Older servers reject unknown operations but ignore unknown OPEN
flags. Never retry as OPEN. The host returns the descriptor from Swift
System exclusive creation. Virtio-fs uses MKNOD then OPEN by returned
node ID; VLFS uses its journaled create directly. No backend truncates.

Only success conveys a writable handle. A collision is file-domain
`-9` (also ENXIO for an absent volume). Failure after creation can leave
residue; never clean up an unowned name. This does not pin a pathname
against subsequent replacement or transfer target permissions. Secret
data remains excluded from staging.

M238a (#4216) adds acquisition only. `live-vlfs-write` must show one
winner, untouched residue, directory refusal and the 512-byte boundary
on CVC, virtio-fs and writable VLFS. M238b (#4217) owns publisher adoption.
