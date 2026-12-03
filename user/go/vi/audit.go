package vi

import (
	"encoding/binary"
	"errors"
	"fmt"
	"unsafe"
)

// M217b (#4032, ADR 0062/0007/0054): the Go half of slot 97
// sys_audit_read(plane, watermark, ptr, len) plus the strict decoder for
// the kernel's canonical audit records. The syscall returns a 96-byte
// little-endian batch header followed by whole 104-byte records only.
// The reader authority is the measured `audit` grant word; on a host
// build the raw call degrades to -ENOSYS like every other vi seam.

const (
	AuditReadVersion     uint64 = 1
	AuditReadHeaderBytes        = 96
	AuditRecordBytes            = 104
	AuditObjectKeyBytes         = 32
	AuditReadMaxRecords         = 32
	AuditReadMinBytes           = AuditReadHeaderBytes + AuditRecordBytes
	AuditReadMaxBytes           = AuditReadHeaderBytes + AuditReadMaxRecords*AuditRecordBytes
)

type AuditPlane uint8

const (
	AuditPlaneAuthority   AuditPlane = 0
	AuditPlaneDenial      AuditPlane = 1
	AuditPlaneLifecycle   AuditPlane = 2
	AuditPlaneDurable     AuditPlane = 3
	AuditPlaneInputWindow AuditPlane = 4
)

func (p AuditPlane) String() string {
	switch p {
	case AuditPlaneAuthority:
		return "authority"
	case AuditPlaneDenial:
		return "denial"
	case AuditPlaneLifecycle:
		return "lifecycle"
	case AuditPlaneDurable:
		return "durable"
	case AuditPlaneInputWindow:
		return "input_window"
	default:
		return fmt.Sprintf("plane_%d", uint8(p))
	}
}

type AuditObjectKind uint8

const (
	AuditObjectProcess          AuditObjectKind = 1
	AuditObjectWindow           AuditObjectKind = 2
	AuditObjectSurface          AuditObjectKind = 3
	AuditObjectSession          AuditObjectKind = 4
	AuditObjectSnapshot         AuditObjectKind = 5
	AuditObjectFile             AuditObjectKind = 6
	AuditObjectSocket           AuditObjectKind = 7
	AuditObjectNetworkNamespace AuditObjectKind = 8
	AuditObjectSettingsKey      AuditObjectKind = 9
	AuditObjectContent          AuditObjectKind = 10
	AuditObjectMachine          AuditObjectKind = 11
	AuditObjectSeat             AuditObjectKind = 12
	AuditObjectService          AuditObjectKind = 13
)

func (k AuditObjectKind) String() string {
	switch k {
	case AuditObjectProcess:
		return "process"
	case AuditObjectWindow:
		return "window"
	case AuditObjectSurface:
		return "surface"
	case AuditObjectSession:
		return "session"
	case AuditObjectSnapshot:
		return "snapshot"
	case AuditObjectFile:
		return "file"
	case AuditObjectSocket:
		return "socket"
	case AuditObjectNetworkNamespace:
		return "network_namespace"
	case AuditObjectSettingsKey:
		return "settings_key"
	case AuditObjectContent:
		return "content"
	case AuditObjectMachine:
		return "machine"
	case AuditObjectSeat:
		return "seat"
	case AuditObjectService:
		return "service"
	default:
		return fmt.Sprintf("object_%d", uint8(k))
	}
}

type AuditVerb uint8

const (
	AuditVerbCreate       AuditVerb = 1
	AuditVerbDestroy      AuditVerb = 2
	AuditVerbTransfer     AuditVerb = 3
	AuditVerbAuthorize    AuditVerb = 4
	AuditVerbBind         AuditVerb = 5
	AuditVerbListen       AuditVerb = 6
	AuditVerbConnect      AuditVerb = 7
	AuditVerbAccept       AuditVerb = 8
	AuditVerbClose        AuditVerb = 9
	AuditVerbRename       AuditVerb = 10
	AuditVerbCommit       AuditVerb = 11
	AuditVerbPublish      AuditVerb = 12
	AuditVerbCapture      AuditVerb = 13
	AuditVerbRoute        AuditVerb = 14
	AuditVerbSnapshot     AuditVerb = 15
	AuditVerbRestore      AuditVerb = 16
	AuditVerbResume       AuditVerb = 17
	AuditVerbExecute      AuditVerb = 18
	AuditVerbExit         AuditVerb = 19
	AuditVerbRequest      AuditVerb = 20
	AuditVerbGrant        AuditVerb = 21
	AuditVerbRevoke       AuditVerb = 22
	AuditVerbMeasure      AuditVerb = 23
	AuditVerbAuthenticate AuditVerb = 24
	AuditVerbOpen         AuditVerb = 25
	AuditVerbStart        AuditVerb = 26
	AuditVerbStop         AuditVerb = 27
	AuditVerbSuspend      AuditVerb = 28
)

func (v AuditVerb) String() string {
	names := map[AuditVerb]string{
		AuditVerbCreate: "create", AuditVerbDestroy: "destroy", AuditVerbTransfer: "transfer",
		AuditVerbAuthorize: "authorize", AuditVerbBind: "bind", AuditVerbListen: "listen",
		AuditVerbConnect: "connect", AuditVerbAccept: "accept", AuditVerbClose: "close",
		AuditVerbRename: "rename", AuditVerbCommit: "commit", AuditVerbPublish: "publish",
		AuditVerbCapture: "capture", AuditVerbRoute: "route", AuditVerbSnapshot: "snapshot",
		AuditVerbRestore: "restore", AuditVerbResume: "resume", AuditVerbExecute: "execute",
		AuditVerbExit: "exit", AuditVerbRequest: "request", AuditVerbGrant: "grant",
		AuditVerbRevoke: "revoke", AuditVerbMeasure: "measure", AuditVerbAuthenticate: "authenticate",
		AuditVerbOpen: "open", AuditVerbStart: "start", AuditVerbStop: "stop", AuditVerbSuspend: "suspend",
	}
	if s, ok := names[v]; ok {
		return s
	}
	return fmt.Sprintf("verb_%d", uint8(v))
}

type AuditResult uint8

const (
	AuditResultAllowed AuditResult = 0
	AuditResultDenied  AuditResult = 1
	AuditResultFailed  AuditResult = 2
)

func (r AuditResult) String() string {
	switch r {
	case AuditResultAllowed:
		return "allowed"
	case AuditResultDenied:
		return "denied"
	case AuditResultFailed:
		return "failed"
	default:
		return fmt.Sprintf("result_%d", uint8(r))
	}
}

type AuditChargeKind uint8

const (
	AuditChargeNone           AuditChargeKind = 0
	AuditChargeBytes          AuditChargeKind = 1
	AuditChargeCPUNanoseconds AuditChargeKind = 2
	AuditChargeObjects        AuditChargeKind = 3
	AuditChargeEvents         AuditChargeKind = 4
)

type AuditPrincipalKind uint8

const (
	AuditPrincipalKernel     AuditPrincipalKind = 1
	AuditPrincipalBootSystem AuditPrincipalKind = 2
	AuditPrincipalProcess    AuditPrincipalKind = 3
	AuditPrincipalUID        AuditPrincipalKind = 4
	AuditPrincipalSeat       AuditPrincipalKind = 5
	AuditPrincipalService    AuditPrincipalKind = 6
)

type AuditAuthorityKind uint8

const (
	AuditAuthorityKernelInvariant AuditAuthorityKind = 1
	AuditAuthorityPermissionWord  AuditAuthorityKind = 2
	AuditAuthorityCapabilityBit   AuditAuthorityKind = 3
	AuditAuthoritySeatRole        AuditAuthorityKind = 4
)

// AuditBatchHeader is the fixed 96-byte batch header. Watermark is the
// next plane-local input for the following call. CompleteWord is 1 when
// every currently retained newer record fit; Missed is the plane-local
// overwrite gap before the first retained record.
type AuditBatchHeader struct {
	Version       uint64
	Plane         uint64
	FirstSequence uint64
	Watermark     uint64
	Count         uint64
	CompleteWord  uint64
	Missed        uint64
	Written       uint64
	Overwritten   uint64
	Dropped       uint64
	Coalesced     uint64
	Suppressed    uint64
}

func (h AuditBatchHeader) Complete() bool { return h.CompleteWord == 1 }

// AuditRecord is the decoded canonical 104-byte ADR 0062 record.
type AuditRecord struct {
	Sequence         uint64
	TimestampNS      uint64
	Actor            uint64
	Owner            uint64
	Authority        uint64
	ObjectGeneration uint64
	ChargeDelta      int64
	CoalesceCount    uint64
	Plane            AuditPlane
	ObjectKind       AuditObjectKind
	Verb             AuditVerb
	Result           AuditResult
	ChargeKind       AuditChargeKind
	Flags            uint8
	ObjectKey        [AuditObjectKeyBytes]byte
	ObjectKeyLen     uint8
}

func auditTokenKind(token uint64) uint8 { return uint8(token >> 56) }
func auditTokenID(token uint64) uint64  { return token & ((uint64(1) << 56) - 1) }

func (r AuditRecord) ActorKind() uint8     { return auditTokenKind(r.Actor) }
func (r AuditRecord) ActorID() uint64      { return auditTokenID(r.Actor) }
func (r AuditRecord) OwnerKind() uint8     { return auditTokenKind(r.Owner) }
func (r AuditRecord) OwnerID() uint64      { return auditTokenID(r.Owner) }
func (r AuditRecord) AuthorityKind() uint8 { return auditTokenKind(r.Authority) }
func (r AuditRecord) AuthorityID() uint64  { return auditTokenID(r.Authority) }

func (r AuditRecord) ObjectKeyBytes() []byte {
	return r.ObjectKey[:r.ObjectKeyLen]
}

// IsAuditReaderDenial names the M217b unauthorized-reader refusal: a
// machine-scoped request denied under permission-word audit (bit 10).
func (r AuditRecord) IsAuditReaderDenial() bool {
	return r.Plane == AuditPlaneDenial &&
		r.ObjectKind == AuditObjectMachine &&
		r.Verb == AuditVerbRequest &&
		r.Result == AuditResultDenied &&
		r.AuthorityKind() == uint8(AuditAuthorityPermissionWord) &&
		r.AuthorityID() == 10
}

// AuditBatch is one decoded syscall response. Records is a fresh slice;
// no bytes alias the caller's staging buffer.
type AuditBatch struct {
	Header  AuditBatchHeader
	Records []AuditRecord
}

var errInvalidAuditBatch = errors.New("invalid audit batch")

func invalidAuditBatch(format string, args ...any) error {
	return fmt.Errorf("%w: "+format, append([]any{errInvalidAuditBatch}, args...)...)
}

func validAuditObjectKeyLength(kind AuditObjectKind, n int) bool {
	switch kind {
	case AuditObjectProcess, AuditObjectWindow, AuditObjectSurface, AuditObjectSession,
		AuditObjectSnapshot, AuditObjectSocket, AuditObjectSeat, AuditObjectService:
		return n == 8
	case AuditObjectFile:
		return n == 16
	case AuditObjectSettingsKey:
		return n >= 1 && n <= AuditObjectKeyBytes
	case AuditObjectContent:
		return n == AuditObjectKeyBytes
	case AuditObjectNetworkNamespace, AuditObjectMachine:
		return n == 0
	default:
		return false
	}
}

func validPrincipalKind(kind uint8) bool { return kind >= 1 && kind <= 6 }
func validAuthorityKind(kind uint8) bool { return kind >= 1 && kind <= 4 }

// DecodeAuditRecord strictly decodes one canonical 104-byte record. Bad
// length, reserved taxonomy bits, unknown enum values, non-zero key
// padding, invalid token kinds, zero sequence/coalesce counts, and
// non-canonical key shapes are all refusals — never partial records.
func DecodeAuditRecord(buf []byte) (AuditRecord, error) {
	var r AuditRecord
	if len(buf) != AuditRecordBytes {
		return r, invalidAuditBatch("record bytes=%d want %d", len(buf), AuditRecordBytes)
	}
	tax := binary.LittleEndian.Uint64(buf[64:72])
	if tax>>35 != 0 {
		return r, invalidAuditBatch("reserved taxonomy bits set")
	}
	plane := AuditPlane(tax & 0x7)
	if plane > AuditPlaneInputWindow {
		return r, invalidAuditBatch("unknown plane %d", plane)
	}
	objectKind := AuditObjectKind((tax >> 3) & 0x3f)
	if objectKind < AuditObjectProcess || objectKind > AuditObjectService {
		return r, invalidAuditBatch("unknown object kind %d", objectKind)
	}
	verb := AuditVerb((tax >> 9) & 0x3f)
	if verb < AuditVerbCreate || verb > AuditVerbSuspend {
		return r, invalidAuditBatch("unknown verb %d", verb)
	}
	result := AuditResult((tax >> 15) & 0x3)
	if result > AuditResultFailed {
		return r, invalidAuditBatch("unknown result %d", result)
	}
	chargeKind := AuditChargeKind((tax >> 17) & 0xf)
	if chargeKind > AuditChargeEvents {
		return r, invalidAuditBatch("unknown charge kind %d", chargeKind)
	}
	keyLen := uint8((tax >> 21) & 0x3f)
	flags := uint8((tax >> 27) & 0xff)
	if keyLen > AuditObjectKeyBytes {
		return r, invalidAuditBatch("object key length %d", keyLen)
	}
	if !validAuditObjectKeyLength(objectKind, int(keyLen)) {
		return r, invalidAuditBatch("non-canonical %s key length %d", objectKind, keyLen)
	}
	copy(r.ObjectKey[:], buf[72:104])
	for _, b := range r.ObjectKey[keyLen:] {
		if b != 0 {
			return r, invalidAuditBatch("non-zero object key padding")
		}
	}
	r.Sequence = binary.LittleEndian.Uint64(buf[0:8])
	r.TimestampNS = binary.LittleEndian.Uint64(buf[8:16])
	r.Actor = binary.LittleEndian.Uint64(buf[16:24])
	r.Owner = binary.LittleEndian.Uint64(buf[24:32])
	r.Authority = binary.LittleEndian.Uint64(buf[32:40])
	r.ObjectGeneration = binary.LittleEndian.Uint64(buf[40:48])
	r.ChargeDelta = int64(binary.LittleEndian.Uint64(buf[48:56]))
	r.CoalesceCount = binary.LittleEndian.Uint64(buf[56:64])
	r.Plane = plane
	r.ObjectKind = objectKind
	r.Verb = verb
	r.Result = result
	r.ChargeKind = chargeKind
	r.Flags = flags
	r.ObjectKeyLen = keyLen
	if r.Sequence == 0 || r.CoalesceCount == 0 {
		return r, invalidAuditBatch("zero sequence or coalesce count")
	}
	if !validPrincipalKind(r.ActorKind()) || !validPrincipalKind(r.OwnerKind()) {
		return r, invalidAuditBatch("invalid principal token kind")
	}
	if !validAuthorityKind(r.AuthorityKind()) {
		return r, invalidAuditBatch("invalid authority token kind")
	}
	if flags != 0 {
		return r, invalidAuditBatch("non-zero flags")
	}
	if chargeKind == AuditChargeNone && r.ChargeDelta != 0 {
		return r, invalidAuditBatch("charge delta without a charge kind")
	}
	if (objectKind == AuditObjectNetworkNamespace || objectKind == AuditObjectMachine || objectKind == AuditObjectContent) && r.ObjectGeneration != 0 {
		return r, invalidAuditBatch("generation on generationless object kind")
	}
	return r, nil
}

// DecodeAuditBatch decodes the exact byte count returned by AuditRead.
// The header count must match the whole records that follow exactly.
func DecodeAuditBatch(buf []byte) (AuditBatch, error) {
	var b AuditBatch
	if len(buf) < AuditReadHeaderBytes {
		return b, invalidAuditBatch("short header bytes=%d", len(buf))
	}
	if (len(buf)-AuditReadHeaderBytes)%AuditRecordBytes != 0 {
		return b, invalidAuditBatch("partial record in %d bytes", len(buf))
	}
	h := AuditBatchHeader{
		Version:       binary.LittleEndian.Uint64(buf[0:8]),
		Plane:         binary.LittleEndian.Uint64(buf[8:16]),
		FirstSequence: binary.LittleEndian.Uint64(buf[16:24]),
		Watermark:     binary.LittleEndian.Uint64(buf[24:32]),
		Count:         binary.LittleEndian.Uint64(buf[32:40]),
		CompleteWord:  binary.LittleEndian.Uint64(buf[40:48]),
		Missed:        binary.LittleEndian.Uint64(buf[48:56]),
		Written:       binary.LittleEndian.Uint64(buf[56:64]),
		Overwritten:   binary.LittleEndian.Uint64(buf[64:72]),
		Dropped:       binary.LittleEndian.Uint64(buf[72:80]),
		Coalesced:     binary.LittleEndian.Uint64(buf[80:88]),
		Suppressed:    binary.LittleEndian.Uint64(buf[88:96]),
	}
	if h.Version != AuditReadVersion {
		return b, invalidAuditBatch("version=%d want %d", h.Version, AuditReadVersion)
	}
	if h.Plane > uint64(AuditPlaneInputWindow) {
		return b, invalidAuditBatch("plane=%d", h.Plane)
	}
	if h.CompleteWord > 1 {
		return b, invalidAuditBatch("complete=%d", h.CompleteWord)
	}
	records := (len(buf) - AuditReadHeaderBytes) / AuditRecordBytes
	if h.Count != uint64(records) {
		return b, invalidAuditBatch("count=%d records=%d", h.Count, records)
	}
	if h.Count == 0 && h.FirstSequence != 0 {
		return b, invalidAuditBatch("empty batch first_sequence=%d", h.FirstSequence)
	}
	b.Header = h
	b.Records = make([]AuditRecord, 0, records)
	for i := 0; i < records; i++ {
		start := AuditReadHeaderBytes + i*AuditRecordBytes
		r, err := DecodeAuditRecord(buf[start : start+AuditRecordBytes])
		if err != nil {
			return AuditBatch{}, err
		}
		b.Records = append(b.Records, r)
	}
	return b, nil
}

// AuditRead calls slot 97 into buf and returns the exact byte count the
// kernel copied. A negative second return is the kernel errno unmangled:
// -EACCES when the measured audit word is absent (with the refusal itself
// journaled), -EINVAL for a bad plane or undersized buffer, -EFAULT for an
// unmapped output range, and -ENOSYS off the guest.
func AuditRead(plane AuditPlane, watermark uint64, buf []byte) (int, int64) {
	if len(buf) == 0 {
		return 0, -ErrEINVAL
	}
	r := svc4(SlotAuditRead, uintptr(plane), uintptr(watermark),
		uintptr(unsafe.Pointer(&buf[0])), uintptr(len(buf)))
	if r < 0 {
		return 0, r
	}
	return int(r), r
}

// AuditReadBatch is the bounded convenience form: one max-size staging
// buffer, one syscall, strict decode. Incomplete batches are honest in
// Header.Complete(); callers repeat with Header.Watermark when they need
// more retained records.
func AuditReadBatch(plane AuditPlane, watermark uint64) (AuditBatch, int64, error) {
	buf := make([]byte, AuditReadMaxBytes)
	n, rc := AuditRead(plane, watermark, buf)
	if rc < 0 {
		return AuditBatch{}, rc, nil
	}
	b, err := DecodeAuditBatch(buf[:n])
	if err != nil {
		return AuditBatch{}, -ErrEINVAL, err
	}
	return b, 0, nil
}
