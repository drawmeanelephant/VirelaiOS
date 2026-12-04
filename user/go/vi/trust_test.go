package vi

import (
	"testing"
	"unsafe"
)

// The trust slot numbers are the kernel's (ADR 0007 slot 68/69/70); pin them
// so a drift fails the host suite instead of the VM gate.
func TestTrustSlotNumbers(t *testing.T) {
	if SlotPrincipal != 68 || SlotFileMode != 69 || SlotSecretGet != 70 {
		t.Fatalf("trust slots = %d/%d/%d want 68/69/70",
			SlotPrincipal, SlotFileMode, SlotSecretGet)
	}
}

// The record geometry is the kernel's wire format: a drift would mis-parse
// the byte stream rather than fail, so every bound is pinned.
func TestTrustGeometry(t *testing.T) {
	if PrincipalBytes != 8 {
		t.Fatalf("PrincipalBytes = %d want 8", PrincipalBytes)
	}
	if SecretEntryBytes != 108 {
		t.Fatalf("SecretEntryBytes = %d want 108", SecretEntryBytes)
	}
	if SecretKeyMax != 32 || SecretValMax != 64 || SecretEntriesMax != 24 {
		t.Fatalf("secret bounds = %d/%d/%d want 32/64/24",
			SecretKeyMax, SecretValMax, SecretEntriesMax)
	}
	if SecretEntryBytesV2 != 128 || SecretPageEntriesMax != 8 {
		t.Fatalf("v2 geometry = %d/%d want 128/8", SecretEntryBytesV2, SecretPageEntriesMax)
	}
	if UidSystem != 0 || UidUser != 1000 || UidAgent != 2000 {
		t.Fatalf("uids = %d/%d/%d want 0/1000/2000", UidSystem, UidUser, UidAgent)
	}
}

// Off-guest there is no kernel: the principal report cannot answer its full
// record, so Principal must report ok=false rather than a fabricated uid 0.
func TestPrincipalUnavailableOffGuest(t *testing.T) {
	if uid, caps, ok := Principal(); ok {
		t.Fatalf("host Principal = (%d,%d,ok) want ok=false", uid, caps)
	}
}

// The principal record is two little-endian u32 words: uid then caps.
func TestPrincipalParsesTheRecord(t *testing.T) {
	prev := SetSyscallHookForTest(func(num uintptr, a0, a1, a2, a3 uintptr) int64 {
		if num != SlotPrincipal {
			t.Fatalf("called slot %d want %d", num, SlotPrincipal)
		}
		buf := unsafe.Slice((*byte)(unsafe.Pointer(a0)), PrincipalBytes)
		buf[0], buf[1] = 0xe8, 0x03 // 1000
		buf[4] = 0x00               // caps 0
		return PrincipalBytes
	})
	defer SetSyscallHookForTest(prev)

	uid, caps, ok := Principal()
	if !ok || uid != UidUser || caps != 0 {
		t.Fatalf("Principal = (%d,%d,%v) want (1000,0,true)", uid, caps, ok)
	}
}

// A short answer is not an identity: the kernel returns the byte count, so
// anything but 8 must be refused.
func TestPrincipalRefusesAShortRecord(t *testing.T) {
	prev := SetSyscallHookForTest(func(num uintptr, a0, a1, a2, a3 uintptr) int64 {
		return 4
	})
	defer SetSyscallHookForTest(prev)
	if _, _, ok := Principal(); ok {
		t.Fatal("Principal accepted a 4-byte record")
	}
}

// chmod forwards (path, len, mode) to slot 69 and returns the kernel's result
// untouched.
func TestFileModeForwardsTheTriplet(t *testing.T) {
	prev := SetSyscallHookForTest(func(num uintptr, a0, a1, a2, a3 uintptr) int64 {
		if num != SlotFileMode {
			t.Fatalf("called slot %d want %d", num, SlotFileMode)
		}
		got := unsafe.String((*byte)(unsafe.Pointer(a0)), int(a1))
		if got != "PLAIN.TXT" {
			t.Fatalf("path = %q want PLAIN.TXT", got)
		}
		if a2 != 0o600 {
			t.Fatalf("mode = %o want 600", a2)
		}
		return 0
	})
	defer SetSyscallHookForTest(prev)
	if r := FileMode("PLAIN.TXT", 0o600); r != 0 {
		t.Fatalf("FileMode = %d want 0", r)
	}
}

// An ownership denial must come back as the kernel's own errno, not folded
// into a generic failure: the shell prints this name.
func TestFileModePropagatesEACCES(t *testing.T) {
	prev := SetSyscallHookForTest(func(num uintptr, a0, a1, a2, a3 uintptr) int64 {
		return -ErrEACCES
	})
	defer SetSyscallHookForTest(prev)
	if r := FileMode("TARGET.TXT", 0o600); r != -ErrEACCES {
		t.Fatalf("FileMode = %d want %d", r, -ErrEACCES)
	}
}

// The secret records parse into names and values with the recorded lengths,
// and a caller with nothing gets zero entries (not an error).
func TestSecretListParsesRecords(t *testing.T) {
	prev := SetSyscallHookForTest(func(num uintptr, a0, a1, a2, a3 uintptr) int64 {
		if num != SlotSecretGet {
			t.Fatalf("called slot %d want %d", num, SlotSecretGet)
		}
		wantControl := uintptr(SecretPageEntriesMax*SecretEntryBytesV2) |
			uintptr(SecretRowVersion2)<<56
		if a1 != wantControl {
			t.Fatalf("control = %#x want %#x", a1, wantControl)
		}
		buf := unsafe.Slice((*byte)(unsafe.Pointer(a0)), SecretPageEntriesMax*SecretEntryBytesV2)
		putU32(buf[0:], UidUser)
		putU32(buf[4:], 6) // "netkey"
		putU32(buf[8:], 9) // "shh-value"
		copy(buf[12:], "netkey")
		copy(buf[12+SecretKeyMax:], "shh-value")
		off := SecretEntryBytes
		putU32(buf[off:], UidUser)
		putU32(buf[off+4:], 5) // "other"
		putU32(buf[off+8:], 3) // "abc"
		copy(buf[off+12:], "other")
		copy(buf[off+12+SecretKeyMax:], "abc")
		return int64(2 * SecretEntryBytes)
	})
	defer SetSyscallHookForTest(prev)

	var dst [SecretEntriesMax]SecretRecord
	n, r := SecretList(dst[:])
	if r < 0 || n != 2 {
		t.Fatalf("SecretList = %d/%d want 2 records", n, r)
	}
	if dst[0].KeyString() != "netkey" || dst[0].ValString() != "shh-value" {
		t.Fatalf("record 0 = %q/%q", dst[0].KeyString(), dst[0].ValString())
	}
	if dst[1].KeyString() != "other" || dst[1].ValString() != "abc" {
		t.Fatalf("record 1 = %q/%q", dst[1].KeyString(), dst[1].ValString())
	}
	if dst[0].UID != UidUser {
		t.Fatalf("record 0 uid = %d want %d", dst[0].UID, UidUser)
	}
	if dst[0].Generation != 1 || dst[0].Class != SecretClassBoot {
		t.Fatalf("legacy metadata = %d/%d want 1/boot", dst[0].Generation, dst[0].Class)
	}
}

func emitSecretV2Row(buf []byte, i int, uid uint32, key, val string, generation uint64) {
	off := i * SecretEntryBytesV2
	putU32(buf[off:], SecretRowVersion2)
	putU32(buf[off+4:], SecretEntryBytesV2)
	putU32(buf[off+8:], uid)
	putU32(buf[off+12:], uint32(len(key)))
	putU32(buf[off+16:], uint32(len(val)))
	putU32(buf[off+20:], SecretClassBoot)
	putU64(buf[off+24:], generation)
	copy(buf[off+32:], key)
	copy(buf[off+32+SecretKeyMax:], val)
}

// The v2 reader walks fixed eight-row kernel pages until a short page, while
// preserving the caller-facing single-call source shape.
func TestSecretListPagesV2Rows(t *testing.T) {
	calls := 0
	installHook(t, func(num uintptr, a0, a1, a2, a3 uintptr) int64 {
		if num != SlotSecretGet {
			t.Fatalf("called slot %d want %d", num, SlotSecretGet)
		}
		calls++
		page := (a1 >> 48) & 0xff
		if a1>>56 != uintptr(SecretRowVersion2) {
			t.Fatalf("version tag = %#x want 2", a1>>56)
		}
		if a1&((1<<48)-1) != SecretPageEntriesMax*SecretEntryBytesV2 {
			t.Fatalf("byte capacity = %#x", a1&((1<<48)-1))
		}
		buf := unsafe.Slice((*byte)(unsafe.Pointer(a0)), SecretPageEntriesMax*SecretEntryBytesV2)
		switch page {
		case 0:
			for i := 0; i < SecretPageEntriesMax; i++ {
				emitSecretV2Row(buf, i, UidUser, "key"+string(rune('a'+i)), "v", uint64(i+1))
			}
			return int64(SecretPageEntriesMax * SecretEntryBytesV2)
		case 1:
			emitSecretV2Row(buf, 0, UidUser, "keyi", "rotated", 9)
			emitSecretV2Row(buf, 1, UidUser, "keyj", "v", 10)
			return int64(2 * SecretEntryBytesV2)
		default:
			return 0
		}
	})
	var dst [SecretEntriesMax]SecretRecord
	n, r := SecretList(dst[:])
	if r < 0 || n != 10 {
		t.Fatalf("SecretList = %d/%d want 10 records", n, r)
	}
	if calls != 2 {
		t.Fatalf("slot calls = %d want 2", calls)
	}
	if dst[8].KeyString() != "keyi" || dst[8].Generation != 9 {
		t.Fatalf("page boundary record = %q gen %d", dst[8].KeyString(), dst[8].Generation)
	}
	if dst[9].KeyString() != "keyj" || dst[9].Generation != 10 {
		t.Fatalf("last record = %q gen %d", dst[9].KeyString(), dst[9].Generation)
	}
}

// The record count is bounded by the caller's buffer, never by what the
// kernel claims to have written.
func TestSecretListBoundsTheCount(t *testing.T) {
	prev := SetSyscallHookForTest(func(num uintptr, a0, a1, a2, a3 uintptr) int64 {
		return int64(SecretEntriesMax * SecretEntryBytes)
	})
	defer SetSyscallHookForTest(prev)
	var one [1]SecretRecord
	n, r := SecretList(one[:])
	if n != 0 || r != -ErrEIO {
		t.Fatalf("oversized report = %d/%d want 0/-EIO", n, r)
	}
}

// Malformed v2 framing is refused before decode: short remainders,
// inconsistent row headers, legacy fallback after page zero, and reports
// beyond the supplied page are all host/data errors rather than partial rows.
func TestSecretListRejectsMalformedFraming(t *testing.T) {
	cases := []struct {
		name   string
		bytes  int
		mutate func([]byte)
		page   uintptr
	}{
		{"v2 remainder", SecretEntryBytesV2 + 1, func(b []byte) { emitSecretV2Row(b, 0, UidUser, "k", "v", 1) }, 0},
		{"bad stride", SecretEntryBytesV2, func(b []byte) { emitSecretV2Row(b, 0, UidUser, "k", "v", 1); putU32(b[4:], 127) }, 0},
		{"legacy remainder", SecretEntryBytes + 1, nil, 0},
		{"oversize", SecretPageEntriesMax*SecretEntryBytesV2 + 1, nil, 0},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			installHook(t, func(num uintptr, a0, a1, a2, a3 uintptr) int64 {
				if tc.mutate != nil {
					buf := unsafe.Slice((*byte)(unsafe.Pointer(a0)), SecretPageEntriesMax*SecretEntryBytesV2)
					tc.mutate(buf)
				}
				return int64(tc.bytes)
			})
			var dst [2]SecretRecord
			if n, r := SecretList(dst[:]); r != -ErrEIO || n != 0 {
				t.Fatalf("SecretList = %d/%d want 0/-EIO", n, r)
			}
		})
	}
}

// A nil destination is a no-op, not a syscall with a null pointer.
func TestSecretListEmptyDestination(t *testing.T) {
	prev := SetSyscallHookForTest(func(num uintptr, a0, a1, a2, a3 uintptr) int64 {
		t.Fatalf("slot %d called with an empty buffer", num)
		return 0
	})
	defer SetSyscallHookForTest(prev)
	if n, r := SecretList(nil); n != 0 || r != 0 {
		t.Fatalf("SecretList(nil) = %d/%d want 0/0", n, r)
	}
}

// ErrnoName is what the shell prints, so it must spell the kernel's names and
// stay silent for a success result.
func TestErrnoName(t *testing.T) {
	if got := ErrnoName(-ErrEACCES); got != "EACCES" {
		t.Fatalf("ErrnoName(-EACCES) = %q want EACCES", got)
	}
	if got := ErrnoName(-ErrENOENT); got != "ENOENT" {
		t.Fatalf("ErrnoName(-ENOENT) = %q want ENOENT", got)
	}
	if got := ErrnoName(0); got != "" {
		t.Fatalf("ErrnoName(0) = %q want empty", got)
	}
}

// TestSecretSetDispatchesSlot96 pins the M196a (#3351) wire: the op in
// a0, the ask id or row index in a1, the caller buffer in a2/a3 — and a
// line handed across as bytes, never a pointer into the kernel.
func TestSecretSetDispatchesSlot96(t *testing.T) {
	var calls [][4]uintptr
	installHook(t, func(num uintptr, a0, a1, a2, a3 uintptr) int64 {
		if num != SlotSecretSet {
			t.Fatalf("slot=%d want %d", num, SlotSecretSet)
		}
		calls = append(calls, [4]uintptr{a0, a1, a2, a3})
		switch a0 {
		case SecretOpAsk, SecretOpSet:
			if a2 == 0 || a3 == 0 {
				t.Fatal("op carried no line")
			}
			return 7
		case SecretOpList:
			line := "3\t41\t1000\tAPP.ELF\tmail-x\tnew\tGOMAIL.ELF"
			copy(unsafe.Slice((*byte)(unsafe.Pointer(a2)), a3), line)
			return int64(len(line))
		default:
			return 0
		}
	})
	if id := SecretAsk("k\t1000\tv"); id != 7 {
		t.Fatalf("ask rc=%d want 7", id)
	}
	var buf [SecretAskMetaMax]byte
	n, rc := SecretAskList(0, buf[:])
	if rc < 0 || n == 0 {
		t.Fatalf("list n=%d rc=%d", n, rc)
	}
	if string(buf[:n]) != "3\t41\t1000\tAPP.ELF\tmail-x\tnew\tGOMAIL.ELF" {
		t.Fatalf("line %q", buf[:n])
	}
	_ = SecretAskCommit(3)
	_ = SecretAskDrop(3)
	_ = SecretAskStatus(3)
	_ = SecretSet("k\t0\tv")
	_ = SecretRotateAsk(7, "k\t1000\tnew")
	_ = SecretRevokeAsk(7, "k\t1000")
	want := [][4]uintptr{
		{SecretOpAsk, 0, calls[0][2], uintptr(len("k\t1000\tv"))},
		{SecretOpList, 0, calls[1][2], SecretAskMetaMax},
		{SecretOpCommit, 3, 0, 0},
		{SecretOpDrop, 3, 0, 0},
		{SecretOpStatus, 3, 0, 0},
		{SecretOpSet, 0, calls[5][2], uintptr(len("k\t0\tv"))},
		{SecretOpRotate, 7, calls[6][2], uintptr(len("k\t1000\tnew"))},
		{SecretOpRevoke, 7, calls[7][2], uintptr(len("k\t1000"))},
	}
	if len(calls) != len(want) {
		t.Fatalf("calls = %d want %d", len(calls), len(want))
	}
	for i, w := range want {
		if calls[i] != w {
			t.Fatalf("call %d args=%v want %v", i, calls[i], w)
		}
	}
}

// A legacy uid that numerically equals the v2 row version is still legacy:
// rowVersion=2 alone is not a v2 header without the 128-byte stride.
func TestSecretListLegacyUidTwoIsNotMisreadAsV2(t *testing.T) {
	installHook(t, func(num uintptr, a0, a1, a2, a3 uintptr) int64 {
		buf := unsafe.Slice((*byte)(unsafe.Pointer(a0)), SecretPageEntriesMax*SecretEntryBytesV2)
		putU32(buf[0:], 2)
		putU32(buf[4:], 1)
		putU32(buf[8:], 1)
		copy(buf[12:], "k")
		copy(buf[12+SecretKeyMax:], "v")
		return int64(SecretEntryBytes)
	})
	var dst [1]SecretRecord
	n, r := SecretList(dst[:])
	if r != 0 || n != 1 || dst[0].UID != 2 || dst[0].KeyString() != "k" || dst[0].ValString() != "v" {
		t.Fatalf("legacy uid2 = %d/%d %+v", n, r, dst[0])
	}
}

// The paging scratch is transport plaintext, not caller-owned output. It is
// zeroed on a successful decode and on the malformed-framing error paths.
func TestSecretListWipesPagingScratch(t *testing.T) {
	for _, tc := range []struct {
		name      string
		malformed bool
	}{
		{"success", false},
		{"malformed", true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			var scratch []byte
			installHook(t, func(num uintptr, a0, a1, a2, a3 uintptr) int64 {
				scratch = unsafe.Slice((*byte)(unsafe.Pointer(a0)), SecretPageEntriesMax*SecretEntryBytesV2)
				emitSecretV2Row(scratch, 0, UidUser, "wipe-me", "plain-text", 7)
				if tc.malformed {
					putU32(scratch[4:], 127)
				}
				return int64(SecretEntryBytesV2)
			})
			var dst [1]SecretRecord
			n, r := SecretList(dst[:])
			if tc.malformed {
				if n != 0 || r != -ErrEIO {
					t.Fatalf("malformed SecretList = %d/%d want 0/-EIO", n, r)
				}
			} else if n != 1 || r != 0 || dst[0].ValString() != "plain-text" {
				t.Fatalf("SecretList = %d/%d %+v", n, r, dst[0])
			}
			if scratch == nil {
				t.Fatal("hook did not observe the paging scratch")
			}
			for i, b := range scratch {
				if b != 0 {
					t.Fatalf("scratch byte %d = %#x after return", i, b)
				}
			}
		})
	}
}
