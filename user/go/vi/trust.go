// The M50 (ADR 0024) trust surface for Go userland: the read-only principal
// report (slot 68), owner-only chmod (slot 69) and the secret store's
// caller-visible entries (slot 70), plus the slot-96 consent-gated secret
// provisioning seam. Identity remains the kernel's to assign; secret writes
// move only through the bounded ask/set operations documented in ADR 0024 D8.
package vi

import "unsafe"

// The trust surface's fixed geometry, mirrored from user/src/lib/ui/abi.zig.
// A drift here would mis-parse the kernel's records rather than fail, so the
// host suite pins every one of them (trust_test.go).
const (
	// PrincipalBytes is the slot-68 result: two little-endian u32 words.
	PrincipalBytes = 8
	// SecretKeyMax / SecretValMax bound one store entry's name and value.
	SecretKeyMax = 32
	SecretValMax = 64
	// SecretEntryBytes is the frozen legacy sys_secret_get record: uid,
	// key_len, val_len, then the two bounds as fixed arrays.
	SecretEntryBytes = 4 + 4 + 4 + SecretKeyMax + SecretValMax
	// SecretEntryBytesV2 is the negotiated M223a record: a self-describing
	// version/stride pair, the legacy identity fields, storage class, the
	// u64 rotation generation, then the fixed key/value arrays.
	SecretEntryBytesV2 = 4 + 4 + 4 + 4 + 4 + 4 + 8 + SecretKeyMax + SecretValMax
	// SecretPageEntriesMax is one kernel page. SecretEntriesMax is the store's
	// total M223a bound; SecretList pages internally across slot 70.
	SecretPageEntriesMax = 8
	SecretEntriesMax     = 24
	// SecretClassBoot is the plaintext share-row storage class. Sealed is
	// reserved for M223b and is not servable in M223a.
	SecretClassBoot uint32 = 0
	// SecretRowVersion2 is the self-describing v2 row version.
	SecretRowVersion2 uint32 = 2
)

// The principal ids (ADR 0024 D1). Duplicated from the kernel because the
// kernel module is not reachable from the guest module graph; the same
// duplication user/src/lib/ui/abi.zig carries.
const (
	UidSystem uint32 = 0
	UidUser   uint32 = 1000
	// UidAgent is the kernel-assigned agent principal (ADR 0052 amendment,
	// index D15): AGENTD.ELF binds it by recorded name at exec and agent
	// children inherit it.
	UidAgent uint32 = 2000
)

// Principal reads the calling process's identity through slot 68. It returns
// ok=false when the call did not answer the full 8-byte record — which is
// what a host build (no `svc`) sees, so callers must treat !ok as "no
// identity available" rather than "uid 0". There is no setter.
//
// The `caps` word here is the principal capability BITMASK (cap_fs_any /
// cap_proc_admin / cap_clipboard — ADR 0024), NOT the grant word set: the
// per-process word mask the manifest caps= ceiling narrows (M188a) lives
// on the process's grant state and is never exposed through this slot.
func Principal() (uid uint32, caps uint32, ok bool) {
	var buf [PrincipalBytes]byte
	r := svc1(SlotPrincipal, uintptr(unsafe.Pointer(&buf[0])))
	if r != PrincipalBytes {
		return 0, 0, false
	}
	return le32(buf[0:]), le32(buf[4:]), true
}

// FileMode is owner-only chmod on an existing path (slot 69). mode is the
// 3-digit octal permission value; the group triplet is the kernel's and is
// stored zero. Returns 0, or the negative ADR 0007 error (EACCES when the
// caller does not own the entry, ENOENT absent, EINVAL bad path or mode,
// ENOSPC when the ownership table is full).
func FileMode(path string, mode uint16) int64 {
	return svc3(SlotFileMode, strPtr(path), uintptr(len(path)), uintptr(mode))
}

// SecretRecord is one sys_secret_get record decoded for callers: the entry's
// owner, the two lengths, both fixed fields, and the v2 metadata when the
// kernel supplies it. Legacy kernels leave Generation as 1 and Class as
// SecretClassBoot, the same semantics an unadorned #v1 row carries.
type SecretRecord struct {
	UID        uint32
	KeyLen     uint32
	ValLen     uint32
	Key        [SecretKeyMax]byte
	Val        [SecretValMax]byte
	Generation uint64
	Class      uint32
}

// KeyString is the entry's name, trimmed to its recorded length. Names are
// the only part of an entry a caller may log.
func (r *SecretRecord) KeyString() string { return cstrN(r.Key[:], int(r.KeyLen)) }

// ValString is the entry's value. It exists because a verifier must be able
// to consume it (the net front-end's credential); nothing may print it.
func (r *SecretRecord) ValString() string { return cstrN(r.Val[:], int(r.ValLen)) }

const (
	secretVersionShift = 56
	secretPageShift    = 48
)

func decodeLegacySecretRecord(dst *SecretRecord, row []byte) {
	*dst = SecretRecord{}
	dst.UID = le32(row[0:])
	dst.KeyLen = le32(row[4:])
	dst.ValLen = le32(row[8:])
	copy(dst.Key[:], row[12:12+SecretKeyMax])
	copy(dst.Val[:], row[12+SecretKeyMax:12+SecretKeyMax+SecretValMax])
	dst.Generation = 1
	dst.Class = SecretClassBoot
}

func decodeV2SecretRecord(dst *SecretRecord, row []byte) {
	*dst = SecretRecord{}
	dst.UID = le32(row[8:])
	dst.KeyLen = le32(row[12:])
	dst.ValLen = le32(row[16:])
	dst.Class = le32(row[20:])
	dst.Generation = getU64(row[24:])
	copy(dst.Key[:], row[32:32+SecretKeyMax])
	copy(dst.Val[:], row[32+SecretKeyMax:32+SecretKeyMax+SecretValMax])
}

// SecretList reads the CALLING principal's entries (slot 70) into dst,
// returning the entry count. It is the only in-guest reader of the store.
// M223a pages the negotiated v2 stream across as many fixed eight-record
// kernel calls as the store needs; the multi-call plumbing is internal, so
// existing callers keep this source-level shape. A pre-M223a kernel answers
// the tagged request as one legacy page and is decoded compatibly. Oversized
// reports, partial rows, inconsistent row headers, and legacy fallback after
// page zero are malformed host data and answer EIO rather than a partial
// decode.
func SecretList(dst []SecretRecord) (int, int64) {
	if len(dst) == 0 {
		return 0, 0
	}
	if len(dst) > SecretEntriesMax {
		dst = dst[:SecretEntriesMax]
	}
	buf := make([]byte, SecretPageEntriesMax*SecretEntryBytesV2)
	// The paging scratch is a second plaintext copy of every row the kernel
	// answered. The caller-owned destination is the only copy that may
	// outlive decoding, on success and on every malformed-framing exit.
	defer clear(buf)
	total := 0
	for page := 0; total < len(dst) && page < 256; page++ {
		control := uintptr(len(buf)) |
			uintptr(SecretRowVersion2)<<secretVersionShift |
			uintptr(page)<<secretPageShift
		r := svc2(SlotSecretGet, uintptr(unsafe.Pointer(&buf[0])), control)
		if r < 0 {
			return total, r
		}
		if r == 0 {
			break
		}
		if r > int64(len(buf)) {
			return total, -ErrEIO
		}
		got := int(r)
		version, stride := le32(buf[0:]), le32(buf[4:])
		if version == SecretRowVersion2 && stride == SecretEntryBytesV2 {
			if version != SecretRowVersion2 || stride != SecretEntryBytesV2 || got%SecretEntryBytesV2 != 0 {
				return total, -ErrEIO
			}
			n := got / SecretEntryBytesV2
			for i := 0; i < n; i++ {
				row := buf[i*SecretEntryBytesV2:]
				if le32(row[0:]) != SecretRowVersion2 || le32(row[4:]) != SecretEntryBytesV2 ||
					le32(row[12:]) > SecretKeyMax || le32(row[16:]) > SecretValMax {
					return total, -ErrEIO
				}
				if total < len(dst) {
					decodeV2SecretRecord(&dst[total], row)
					total++
				}
			}
			if n < SecretPageEntriesMax {
				break
			}
			continue
		}
		if page != 0 || got%SecretEntryBytes != 0 {
			return total, -ErrEIO
		}
		n := got / SecretEntryBytes
		for i := 0; i < n; i++ {
			row := buf[i*SecretEntryBytes:]
			if le32(row[4:]) > SecretKeyMax || le32(row[8:]) > SecretValMax {
				return total, -ErrEIO
			}
			if total < len(dst) {
				decodeLegacySecretRecord(&dst[total], row)
				total++
			}
		}
		break
	}
	return total, 0
}

// M196a (issue #3351, ADR 0024 D8 amendment): the slot-96 provisioning
// half. `ask` stages a `key\tuid\tvalue[\tapps]` line into the kernel's
// bounded pending table — unprivileged, but the line's uid must equal
// the caller's, so an app may only ask for itself. `list`/`commit`/
// `drop`/`set` are the consent gestures, gated to the registered WM seat
// or CAP_PROC_ADMIN like slot 89. `status` is the asker's own verdict
// read. The whole call is redacted like slot 70: an arg can carry a
// secret value.
const (
	SecretOpAsk    uintptr = 0
	SecretOpList   uintptr = 1
	SecretOpCommit uintptr = 2
	SecretOpDrop   uintptr = 3
	SecretOpStatus uintptr = 4
	SecretOpSet    uintptr = 5
	SecretOpRotate uintptr = 6
	SecretOpRevoke uintptr = 7
)

// The ask verdicts SecretAskStatus reports (the kernel's AskState).
const (
	SecretAskPending   int64 = 1
	SecretAskCommitted int64 = 2
	SecretAskDropped   int64 = 3
	SecretAskRefused   int64 = 4
)

// SecretAskLineMax is the widest line an ask/set op accepts
// (32-key + 10-uid + 64-value + 64-apps + separators); SecretAskMetaMax
// bounds one list marshal (id + pid + uid + image + key + mode + apps).
const (
	SecretAskLineMax = SecretKeyMax + 10 + SecretValMax + 64 + 4
	SecretAskMetaMax = 10 + 10 + 10 + 16 + SecretKeyMax + 8 + 64 + 6
)

// SecretAsk stages line for the seat's consent gesture. Returns the ask
// id (≥1) or the negative errno: EINVAL for a malformed line, a uid the
// caller does not hold or len > SecretAskLineMax; ENOSPC at the 4-ask
// cap; EFAULT for a bad pointer.
func SecretAsk(line string) int64 {
	return svc4(SlotSecretSet, SecretOpAsk, 0, strPtr(line), uintptr(len(line)))
}

// SecretRotateAsk stages a compare-and-rotate ask for an existing row. The
// expected generation rides arg1; the kernel compares it when the seat's
// commit lands, so a row rotated while consent stands is EAGAIN rather than
// silently overwritten. The line carries the v1 `key	uid	value[	apps]`
// write shape — generation and class are kernel-owned metadata, never input.
func SecretRotateAsk(expectedGeneration uint64, line string) int64 {
	return svc4(SlotSecretSet, SecretOpRotate, uintptr(expectedGeneration), strPtr(line), uintptr(len(line)))
}

// SecretRevokeAsk stages a conditional revocation ask. line is exactly
// `key	uid`; commit removes the row only while its generation still equals
// expectedGeneration. ENOENT names an unknown row, EAGAIN a stale holder.
func SecretRevokeAsk(expectedGeneration uint64, line string) int64 {
	return svc4(SlotSecretSet, SecretOpRevoke, uintptr(expectedGeneration), strPtr(line), uintptr(len(line)))
}

// SecretAskList marshals the index-th pending ask's metadata into buf —
// `id\tpid\tuid\timage\tkey\tmode[\tapps]`, names and policy only. mode is
// the operation signal: "new" or "replace" for a write (#3407), or
// "revoke" for conditional deletion. Returns the byte count; ENOENT past
// the last pending row; EACCES for a caller that is neither the seat nor
// CAP_PROC_ADMIN.
func SecretAskList(index uint32, buf []byte) (int, int64) {
	if len(buf) == 0 {
		return 0, -ErrEINVAL
	}
	r := svc4(SlotSecretSet, SecretOpList, uintptr(index),
		uintptr(unsafe.Pointer(&buf[0])), uintptr(len(buf)))
	if r < 0 {
		return 0, r
	}
	return int(r), r
}

// SecretAskCommit is the consent gesture: apply pending ask id into the
// store and persist it. 0, or the named refusal — ENOENT unknown or
// already answered, EACCES row names the writer, ENOSPC store cap, EIO
// persist failed (the ask stays pending). Seat-or-admin only.
func SecretAskCommit(id uint32) int64 {
	return svc4(SlotSecretSet, SecretOpCommit, uintptr(id), 0, 0)
}

// SecretAskDrop is the decline gesture: retire ask id without a store
// write. 0 or ENOENT. Seat-or-admin only.
func SecretAskDrop(id uint32) int64 {
	return svc4(SlotSecretSet, SecretOpDrop, uintptr(id), 0, 0)
}

// SecretAskStatus reads the CALLER's own ask verdict: SecretAskPending /
// SecretAskCommitted / SecretAskDropped / SecretAskRefused. A terminal verdict is consumed
// on read — the kernel retires the row with the answer (#3406), so a
// second read reports ENOENT like any vanished ask; ENOENT also when
// the id is not the caller's.
func SecretAskStatus(id uint32) int64 {
	return svc4(SlotSecretSet, SecretOpStatus, uintptr(id), 0, 0)
}

// SecretSet is the seat's direct provisioning gesture — the operator's
// own entry needs no machine asker. Same line grammar, writer-name
// refusal and persist as the commit path. Seat-or-admin only.
func SecretSet(line string) int64 {
	return svc4(SlotSecretSet, SecretOpSet, 0, strPtr(line), uintptr(len(line)))
}

// ErrnoName renders a syscall result as the kernel's own error name (the
// spelling the gates assert: "EACCES", "ENOENT"), or "" when r is not an
// error. Guest code should print this rather than a generic "not found": an
// ownership denial and an absent file are different facts, and M50's whole
// point is that the shell reports which one it hit.
func ErrnoName(r int64) string {
	if r >= 0 {
		return ""
	}
	return errno(-r).Error()
}

func le32(b []byte) uint32 {
	return uint32(b[0]) | uint32(b[1])<<8 | uint32(b[2])<<16 | uint32(b[3])<<24
}

// cstrN takes the first n bytes of a fixed field as a string (n is the
// recorded length, already bounded by the kernel).
func cstrN(b []byte, n int) string {
	if n < 0 {
		return ""
	}
	if n > len(b) {
		n = len(b)
	}
	return string(b[:n])
}
