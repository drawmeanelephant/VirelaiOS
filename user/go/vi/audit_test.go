package vi

import (
	"encoding/binary"
	"strings"
	"testing"
	"unsafe"
)

func testAuditRecord(sequence uint64, plane AuditPlane, object AuditObjectKind, verb AuditVerb, result AuditResult) []byte {
	buf := make([]byte, AuditRecordBytes)
	binary.LittleEndian.PutUint64(buf[0:8], sequence)
	binary.LittleEndian.PutUint64(buf[8:16], 123456)
	actor := uint64(AuditPrincipalProcess)<<56 | 77
	authority := uint64(AuditAuthorityPermissionWord)<<56 | 10
	binary.LittleEndian.PutUint64(buf[16:24], actor)
	binary.LittleEndian.PutUint64(buf[24:32], actor)
	binary.LittleEndian.PutUint64(buf[32:40], authority)
	binary.LittleEndian.PutUint64(buf[56:64], 1)
	keyLen := uint64(0)
	if object != AuditObjectMachine && object != AuditObjectNetworkNamespace {
		keyLen = 8
		binary.LittleEndian.PutUint64(buf[72:80], 99)
	}
	tax := uint64(plane) |
		uint64(object)<<3 |
		uint64(verb)<<9 |
		uint64(result)<<15 |
		uint64(AuditChargeNone)<<17 |
		keyLen<<21
	binary.LittleEndian.PutUint64(buf[64:72], tax)
	return buf
}

func testAuditBatch(first, count uint64, complete uint64) []byte {
	buf := make([]byte, AuditReadHeaderBytes+int(count)*AuditRecordBytes)
	vals := []uint64{
		AuditReadVersion, uint64(AuditPlaneLifecycle), first, first + count - 1,
		count, complete, 0, 3, 0, 0, 0, 0,
	}
	for i, v := range vals {
		binary.LittleEndian.PutUint64(buf[i*8:(i+1)*8], v)
	}
	for i := uint64(0); i < count; i++ {
		rec := testAuditRecord(first+i, AuditPlaneLifecycle, AuditObjectMachine, AuditVerbRequest, AuditResultAllowed)
		copy(buf[AuditReadHeaderBytes+int(i)*AuditRecordBytes:], rec)
	}
	return buf
}

func TestAuditDecodeBatch(t *testing.T) {
	raw := testAuditBatch(1, 2, 0)
	b, err := DecodeAuditBatch(raw)
	if err != nil {
		t.Fatal(err)
	}
	if b.Header.Watermark != 2 || b.Header.Count != 2 || b.Header.Complete() {
		t.Fatalf("header watermark=%d count=%d complete=%v", b.Header.Watermark, b.Header.Count, b.Header.Complete())
	}
	if len(b.Records) != 2 || b.Records[0].Sequence != 1 || b.Records[1].Sequence != 2 {
		t.Fatalf("records=%v", b.Records)
	}
	if b.Records[0].ActorKind() != uint8(AuditPrincipalProcess) || b.Records[0].ActorID() != 77 {
		t.Fatalf("actor kind=%d id=%d", b.Records[0].ActorKind(), b.Records[0].ActorID())
	}
	if b.Records[0].AuthorityKind() != uint8(AuditAuthorityPermissionWord) || b.Records[0].AuthorityID() != 10 {
		t.Fatalf("authority kind=%d id=%d", b.Records[0].AuthorityKind(), b.Records[0].AuthorityID())
	}
}

func TestAuditDecodeReaderDenialName(t *testing.T) {
	rec, err := DecodeAuditRecord(testAuditRecord(4, AuditPlaneDenial, AuditObjectMachine, AuditVerbRequest, AuditResultDenied))
	if err != nil {
		t.Fatal(err)
	}
	if !rec.IsAuditReaderDenial() {
		t.Fatal("machine/request/denied under audit permission word was not named as the audit-reader refusal")
	}
	rec.Result = AuditResultAllowed
	if rec.IsAuditReaderDenial() {
		t.Fatal("allowed record misnamed as audit-reader refusal")
	}
}

func TestAuditDecodeRejectsMalformedInputs(t *testing.T) {
	if _, err := DecodeAuditBatch(make([]byte, AuditReadHeaderBytes-1)); err == nil {
		t.Fatal("short header accepted")
	}
	raw := testAuditBatch(1, 1, 1)
	badVersion := append([]byte(nil), raw...)
	badVersion[0] = 2
	if _, err := DecodeAuditBatch(badVersion); err == nil {
		t.Fatal("bad version accepted")
	}
	badCount := append([]byte(nil), raw...)
	binary.LittleEndian.PutUint64(badCount[32:40], 2)
	if _, err := DecodeAuditBatch(badCount); err == nil {
		t.Fatal("count/record mismatch accepted")
	}
	badPadding := append([]byte(nil), raw...)
	badPadding[AuditReadHeaderBytes+72+8] = 1
	if _, err := DecodeAuditBatch(badPadding); err == nil {
		t.Fatal("non-zero machine key padding accepted")
	}
	partial := raw[:len(raw)-1]
	if _, err := DecodeAuditBatch(partial); err == nil {
		t.Fatal("partial record accepted")
	}
}

func TestAuditReadSyscallShape(t *testing.T) {
	raw := testAuditBatch(1, 1, 1)
	old := SetSyscallHookForTest(func(num uintptr, a0, a1, a2, a3 uintptr) int64 {
		if num != SlotAuditRead {
			t.Fatalf("slot=%d want %d", num, SlotAuditRead)
		}
		if a0 != uintptr(AuditPlaneLifecycle) || a1 != 9 || a3 != AuditReadMaxBytes {
			t.Fatalf("args plane=%d watermark=%d len=%d", a0, a1, a3)
		}
		copy(unsafe.Slice((*byte)(unsafe.Pointer(a2)), len(raw)), raw)
		return int64(len(raw))
	})
	defer SetSyscallHookForTest(old)
	b, rc, err := AuditReadBatch(AuditPlaneLifecycle, 9)
	if rc != 0 || err != nil {
		t.Fatalf("rc=%d err=%v", rc, err)
	}
	if b.Header.Watermark != 1 || len(b.Records) != 1 {
		t.Fatalf("watermark=%d records=%d", b.Header.Watermark, len(b.Records))
	}
}

func TestAuditReadHostRefusal(t *testing.T) {
	old := SetSyscallHookForTest(nil)
	defer SetSyscallHookForTest(old)
	_, rc, err := AuditReadBatch(AuditPlaneLifecycle, 0)
	if rc != -ErrENOSYS || err != nil {
		t.Fatalf("host rc=%d err=%v, want -ENOSYS nil", rc, err)
	}
}

func TestAuditPlaneString(t *testing.T) {
	if got := AuditPlaneInputWindow.String(); got != "input_window" {
		t.Fatalf("plane string %q", got)
	}
	if !strings.Contains(AuditObjectMachine.String(), "machine") {
		t.Fatal("object string missing machine")
	}
}
