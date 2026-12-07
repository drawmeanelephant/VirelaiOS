// zip.go — ADR 0063's bounded ZIP container: the central directory is the
// only directory, the final 22 bytes are exactly the EOCD, and local records
// must tile the byte range ahead of it. Nothing is guessed, scanned for, or
// recovered: a malformed container is a refusal, never a partial parse.
package zip

import (
	"encoding/binary"
	"hash/crc32"
	"sort"
	"strings"
	"unicode/utf8"

	"virelai/flate"
)

const (
	MaxArchiveBytes = 64 * 1024 * 1024
	MaxEntries      = 512
	MaxNameBytes    = 255
	MaxDepth        = 8
	MaxEntryBytes   = 2 * 1024 * 1024
	MaxTotalBytes   = 16 * 1024 * 1024
	MaxRatio        = 100

	MethodStored  = 0
	MethodDeflate = 8
)

// Refusal vocabulary: the exact strings are the contract surface. The
// browser carries per-entry refusals on their rows; extraction refuses the
// whole archive if any row carries one.
const (
	RefuseMalformed          = "malformed"
	RefuseTruncated          = "truncated"
	RefuseUnsupportedEntry   = "unsupported_entry"
	RefuseUnsupportedMethod  = "unsupported_method"
	RefuseUnsupportedVersion = "unsupported_version"
	RefuseUnsupportedFeature = "unsupported_feature"
	RefuseEncrypted          = "encrypted"
	RefuseZip64              = "zip64"
	RefuseMultiDisk          = "multi_disk"
	RefuseEntryTooLarge      = "entry_too_large"
	RefuseArchiveTooLarge    = "archive_too_large"
	RefuseTooManyEntries     = "too_many_entries"
	RefuseTotalTooLarge      = "total_too_large"
	RefuseRatio              = "ratio_too_large"
	RefuseNameTooLong        = "name_too_long"
	RefuseNameTooDeep        = "name_too_deep"
	RefuseNameInvalid        = "name_invalid"
	RefuseAbsolutePath       = "absolute_name"
	RefuseDrivePath          = "drive_name"
	RefuseParentName         = "parent_name"
	RefuseBackslash          = "backslash_name"
	RefuseSymlink            = "symlink_entry"
	RefuseDevice             = "device_entry"
	RefuseDuplicateName      = "duplicate_name"
	RefuseCRCMismatch        = "crc_mismatch"
	RefuseTrailingData       = "trailing_data"
	RefuseTargetInvalid      = "target_invalid"
	RefuseTargetExists       = "target_exists"
	RefuseTargetIO           = "target_io"
)

const (
	eocdSize = 22
	cenSize  = 46
	locSize  = 30
)

// Entry is one central-directory row. Name is the validated archive spelling
// with '/' separators and, for a directory, exactly one trailing slash. Data
// offsets are private: callers use Data so decode length and CRC stay checked.
type Entry struct {
	Name     string
	Method   uint16
	Flags    uint16
	CRC      uint32
	CSize    uint32
	USize    uint32
	Dir      bool
	Refuse   string // "" for an ordinary member
	localOff uint32
}

// Archive is one parsed container. Entries is central-directory order. The
// original bytes are retained because ZIP is an archive of byte ranges, not
// a stream the central rows can reinterpret.
type Archive struct {
	Entries []Entry
	raw     []byte
	cdOff   uint32
}

func u16(b []byte) uint16 { return binary.LittleEndian.Uint16(b) }
func u32(b []byte) uint32 { return binary.LittleEndian.Uint32(b) }
func u64(b []byte) uint64 { return binary.LittleEndian.Uint64(b) }

// structural is a whole-container refusal; per-row policy failures are kept
// on entries instead so browsing can degrade honestly.
type structural string

func (e structural) Error() string { return string(e) }

func extraRefusal(x []byte) string {
	for len(x) >= 4 {
		id, n := u16(x), int(u16(x[2:]))
		x = x[4:]
		if n > len(x) {
			return RefuseMalformed
		}
		if id == 0x0001 {
			return RefuseZip64
		}
		x = x[n:]
	}
	if len(x) != 0 {
		return RefuseMalformed
	}
	return ""
}

// validateName applies D5's path grammar. It is deliberately independent of
// ZIP attribute bits: names are validated before any target exists, and the
// same vocabulary is used for browsing, extraction, and writing.
func validateName(name string) (depth int, refusal string) {
	if len(name) > MaxNameBytes {
		return 0, RefuseNameTooLong
	}
	if strings.HasPrefix(name, "/") {
		return 0, RefuseAbsolutePath
	}
	if len(name) >= 2 && name[1] == ':' &&
		((name[0] >= 'A' && name[0] <= 'Z') || (name[0] >= 'a' && name[0] <= 'z')) {
		return 0, RefuseDrivePath
	}
	if strings.IndexByte(name, '\\') >= 0 {
		return 0, RefuseBackslash
	}
	if !utf8.ValidString(name) || strings.IndexByte(name, 0) >= 0 {
		return 0, RefuseNameInvalid
	}
	for i := 0; i < len(name); i++ {
		if name[i] < 0x20 || name[i] == 0x7f {
			return 0, RefuseNameInvalid
		}
	}
	trim := strings.TrimSuffix(name, "/")
	if trim == "" {
		return 0, RefuseNameInvalid
	}
	parts := strings.Split(trim, "/")
	depth = len(parts)
	if depth > MaxDepth {
		return 0, RefuseNameTooDeep
	}
	for _, p := range parts {
		switch p {
		case "..":
			return 0, RefuseParentName
		case "", ".":
			return 0, RefuseNameInvalid
		}
	}
	return depth, ""
}

func modeKind(attrs uint32) uint32 { return (attrs >> 16) & 0xf000 }

// truncatedPrefix recognizes only the strict byte layout this reader already
// requires: contiguous local records, then contiguous central records. It is
// a refusal-classification pass when no complete EOCD exists; it never
// recovers or partially accepts an archive.
func truncatedPrefix(raw []byte) bool {
	pos := 0
	for {
		if pos == len(raw) {
			return true
		}
		if len(raw)-pos < 4 {
			return true
		}
		switch u32(raw[pos:]) {
		case 0x04034b50:
			if len(raw)-pos < locSize {
				return true
			}
			h := raw[pos:]
			nlen, xlen := uint64(u16(h[26:])), uint64(u16(h[28:]))
			end := uint64(pos) + locSize + nlen + xlen + uint64(u32(h[18:]))
			if end > uint64(len(raw)) {
				return true
			}
			if end <= uint64(pos) {
				return false
			}
			pos = int(end)
		case 0x02014b50:
			for entries := 0; entries <= MaxEntries; entries++ {
				if pos == len(raw) {
					return true
				}
				if len(raw)-pos < 4 {
					return true
				}
				if u32(raw[pos:]) != 0x02014b50 {
					return zip64TailTruncated(raw, pos)
				}
				if len(raw)-pos < cenSize {
					return true
				}
				h := raw[pos:]
				rec := cenSize + int(u16(h[28:])) + int(u16(h[30:])) + int(u16(h[32:]))
				if len(raw)-pos < rec {
					return true
				}
				pos += rec
			}
			return false
		default:
			return false
		}
	}
}

// zip64TailTruncated recognizes a partial ZIP64 extension chain after a
// complete central directory in classification-only prefix validation.
func zip64TailTruncated(raw []byte, pos int) bool {
	if len(raw) >= eocdSize && u32(raw[len(raw)-eocdSize:]) == 0x06054b50 {
		return false
	}
	if u32(raw[pos:]) != 0x06064b50 {
		return false
	}
	if len(raw)-pos < 56 {
		return true
	}
	h := raw[pos:]
	size := u64(h[4:])
	if size < 44 || size > ^uint64(0)-12 {
		return false
	}
	total := size + 12
	if uint64(len(raw)-pos) < total {
		return true
	}
	pos += int(total)
	if pos == len(raw) || len(raw)-pos < 4 {
		return true
	}
	if u32(raw[pos:]) != 0x07064b50 {
		return false
	}
	if len(raw)-pos < 20 {
		return true
	}
	pos += 20
	return pos == len(raw) || len(raw)-pos < eocdSize
}

// centralShape validates exactly n central records occupying [start,end).
func centralShape(raw []byte, start, end uint64, n uint64) bool {
	if start > end || end > uint64(len(raw)) {
		return false
	}
	span := end - start
	if n > span/cenSize {
		return false
	}
	pos := start
	for i := uint64(0); i < n; i++ {
		if end-pos < cenSize || u32(raw[int(pos):]) != 0x02014b50 {
			return false
		}
		h := raw[int(pos):]
		rec := uint64(cenSize + int(u16(h[28:])) + int(u16(h[30:])) + int(u16(h[32:])))
		if end-pos < rec {
			return false
		}
		pos += rec
	}
	return pos == end
}

// zip64Record validates a minimum-or-larger ZIP64 EOCD record whose bytes
// must fit inside [off,limit). It returns the complete record length.
func zip64Record(raw []byte, off, limit uint64) (uint64, bool) {
	if off > limit || limit > uint64(len(raw)) || limit-off < 56 {
		return 0, false
	}
	h := raw[int(off):]
	if u32(h) != 0x06064b50 {
		return 0, false
	}
	size := u64(h[4:])
	if size < 44 || size > ^uint64(0)-12 {
		return 0, false
	}
	total := size + 12
	if total > limit-off {
		return 0, false
	}
	return total, true
}

type zip64Info struct {
	off, cdOff, cdSize, count uint64
}

// zip64BeforeEOCD recognizes only a coherent extension chain immediately
// before a classical EOCD candidate: record bytes, coherent record length,
// and (for the normal layout) a locator pointing back at the record.
func zip64BeforeEOCD(raw []byte, at int) (zip64Info, bool) {
	var z zip64Info
	if at >= 20 && u32(raw[at-20:]) == 0x07064b50 {
		loc := at - 20
		off := u64(raw[loc+8:])
		total, ok := zip64Record(raw, off, uint64(loc))
		if ok && off+total == uint64(loc) {
			h := raw[int(off):]
			z = zip64Info{off: off, cdOff: u64(h[48:]), cdSize: u64(h[40:]), count: u64(h[32:])}
			return z, true
		}
	}
	// A complete minimum record directly before the classical EOCD is still
	// a present ZIP64 structure, even without its locator.
	if at >= 56 {
		off := uint64(at - 56)
		total, ok := zip64Record(raw, off, uint64(at))
		if ok && total == 56 {
			h := raw[int(off):]
			z = zip64Info{off: off, cdOff: u64(h[48:]), cdSize: u64(h[40:]), count: u64(h[32:])}
			return z, true
		}
	}
	return z, false
}

// analyzeEOCD proves or disproves an EOCD candidate by anchoring any ZIP64
// chain in the outer central-directory parse. ZIP64-shaped bytes consumed as
// central metadata never become structures.
func analyzeEOCD(raw []byte, at int) (valid bool, zip64 bool) {
	if at < 0 || at+eocdSize > len(raw) {
		return false, false
	}
	e := raw[at:]
	if at+eocdSize+int(u16(e[20:])) > len(raw) {
		return false, false
	}
	cdSize, cdOff := u32(e[12:]), u32(e[16:])
	n := uint64(u16(e[8:]))
	cdEnd := uint64(cdOff) + uint64(cdSize)
	outerSpan := n != 0xffff && centralShape(raw, uint64(cdOff), cdEnd, n)
	z, has64 := zip64BeforeEOCD(raw, at)
	zSelfValid := false
	if has64 && z.cdOff <= z.off && z.off-z.cdOff == z.cdSize {
		zSelfValid = centralShape(raw, z.cdOff, z.off, z.count)
	}
	if outerSpan {
		if cdEnd == uint64(at) {
			// The outer central directory consumes every byte before this
			// EOCD. Anything ZIP64-shaped within it was metadata, not structure.
			return true, false
		}
		if has64 && zSelfValid && z.off == cdEnd {
			return true, true
		}
		return false, false
	}
	if !has64 || !zSelfValid {
		return false, false
	}
	// Sentinel-valued classical fields defer to the ZIP64 record. Otherwise
	// tolerate a corrupted classical offset only when the outer count/size and
	// ZIP64 fields independently prove the same physical central span.
	if n == 0xffff || cdSize == 0xffffffff || cdOff == 0xffffffff {
		return true, true
	}
	if z.off < uint64(cdSize) {
		return false, false
	}
	start := z.off - uint64(cdSize)
	proved := start == z.cdOff && uint64(cdSize) == z.cdSize && n == z.count && centralShape(raw, start, z.off, n)
	return proved, proved
}

// rejectedEOCD scans candidates only to classify rejected input. Acceptance
// remains fixed at the final EOCD; no candidate here opens an archive.
func rejectedEOCD(raw []byte) (string, bool) {
	incomplete := false
	for i := len(raw) - 4; i >= 0; i-- {
		if u32(raw[i:]) != 0x06054b50 {
			continue
		}
		if i+eocdSize > len(raw) {
			incomplete = true
			continue
		}
		valid, z64 := analyzeEOCD(raw, i)
		if !valid {
			continue
		}
		if z64 {
			return RefuseZip64, true
		}
		end := i + eocdSize + int(u16(raw[i+20:]))
		if end == len(raw) && u16(raw[i+20:]) != 0 {
			return RefuseUnsupportedFeature, true
		}
		return RefuseTrailingData, true
	}
	if incomplete || truncatedPrefix(raw) {
		return RefuseTruncated, true
	}
	return RefuseMalformed, true
}

func parseCentral(raw []byte) (*Archive, string) {
	if len(raw) > MaxArchiveBytes {
		return nil, RefuseArchiveTooLarge
	}
	if len(raw) < eocdSize {
		return nil, RefuseTruncated
	}
	eocd := raw[len(raw)-eocdSize:]
	if u32(eocd) != 0x06054b50 {
		r, _ := rejectedEOCD(raw)
		return nil, r
	}
	valid, z64candidate := analyzeEOCD(raw, len(raw)-eocdSize)
	if valid && z64candidate {
		return nil, RefuseZip64
	}
	cdSize, cdOff := u32(eocd[12:]), u32(eocd[16:])
	cdEnd := uint64(cdOff) + uint64(cdSize)
	if u16(eocd[20:]) != 0 {
		return nil, RefuseUnsupportedFeature // archive comments are not accepted
	}
	if u16(eocd[4:]) != 0 || u16(eocd[6:]) != 0 {
		return nil, RefuseMultiDisk
	}
	n1, n2 := u16(eocd[8:]), u16(eocd[10:])
	if n1 != n2 {
		return nil, RefuseMultiDisk
	}
	if n1 == 0xffff || cdSize == 0xffffffff || cdOff == 0xffffffff {
		return nil, RefuseZip64
	}
	if int(n1) > MaxEntries {
		return nil, RefuseTooManyEntries
	}
	if !valid {
		r, _ := rejectedEOCD(raw)
		return nil, r
	}
	end := cdEnd
	if end > uint64(len(raw)-eocdSize) {
		return nil, RefuseTruncated
	}
	if end != uint64(len(raw)-eocdSize) || cdSize < uint32(n1)*cenSize {
		if truncatedPrefix(raw) {
			return nil, RefuseTruncated
		}
		return nil, RefuseMalformed
	}
	a := &Archive{raw: raw, cdOff: cdOff}
	pos := int(cdOff)
	for i := 0; i < int(n1); i++ {
		h := raw[pos : pos+cenSize]
		if u32(h) != 0x02014b50 {
			return nil, RefuseMalformed
		}
		nlen, xlen, clen := int(u16(h[28:])), int(u16(h[30:])), int(u16(h[32:]))
		rec := cenSize + nlen + xlen + clen
		if pos+rec > int(cdOff)+int(cdSize) {
			return nil, RefuseMalformed
		}
		name := string(h[cenSize : cenSize+nlen])
		extra := h[cenSize+nlen : cenSize+nlen+xlen]
		e := Entry{
			Name:     name,
			Method:   u16(h[10:]),
			Flags:    u16(h[8:]),
			CRC:      u32(h[16:]),
			CSize:    u32(h[20:]),
			USize:    u32(h[24:]),
			localOff: u32(h[42:]),
		}
		flags, need, attrs := u16(h[8:]), u16(h[6:]), u32(h[38:])
		switch {
		case u16(h[34:]) != 0:
			e.Refuse = RefuseMultiDisk
		case flags&1 != 0:
			e.Refuse = RefuseEncrypted
		case e.CSize == 0xffffffff || e.USize == 0xffffffff || e.localOff == 0xffffffff:
			e.Refuse = RefuseZip64
		default:
			e.Refuse = extraRefusal(extra)
		}
		if e.Refuse == "" {
			if flags&^uint16(1<<11) != 0 {
				e.Refuse = RefuseUnsupportedFeature
			} else if e.Method != MethodStored && e.Method != MethodDeflate {
				e.Refuse = RefuseUnsupportedMethod
			} else if need > 20 {
				e.Refuse = RefuseUnsupportedVersion
			}
		}
		if e.Refuse == "" {
			depth, nr := validateName(name)
			e.Dir = strings.HasSuffix(name, "/")
			if nr != "" {
				e.Refuse = nr
			} else {
				kind := modeKind(attrs)
				switch kind {
				case 0:
					// DOS-only attributes: the trailing slash is the type.
				case 0x4000:
					if !e.Dir {
						e.Refuse = RefuseMalformed
					}
				case 0x8000:
					if e.Dir {
						e.Refuse = RefuseMalformed
					}
				case 0xa000:
					e.Refuse = RefuseSymlink
				case 0x2000, 0x6000, 0x1000, 0xc000:
					e.Refuse = RefuseDevice
				default:
					e.Refuse = RefuseUnsupportedEntry
				}
				_ = depth
			}
		}
		if e.Refuse == "" {
			switch {
			case e.USize > MaxEntryBytes:
				e.Refuse = RefuseEntryTooLarge
			case e.Method == MethodDeflate && e.CSize == 0 && e.USize != 0:
				e.Refuse = RefuseMalformed
			case e.Method == MethodDeflate && e.CSize != 0 && uint64(e.USize) > uint64(e.CSize)*MaxRatio:
				e.Refuse = RefuseRatio
			case e.Dir && (e.CSize != 0 || e.USize != 0 || e.CRC != 0):
				e.Refuse = RefuseMalformed
			}
		}
		a.Entries = append(a.Entries, e)
		pos += rec
	}
	if pos != int(cdOff)+int(cdSize) {
		return nil, RefuseMalformed
	}
	markDuplicates(a)
	for _, e := range a.Entries {
		if e.Refuse == RefuseZip64 {
			return nil, RefuseZip64
		}
	}
	if r := checkLocalRecords(a); r != "" {
		return nil, r
	}
	return a, ""
}

func foldKey(name string) string {
	// D5's ZIP duplicate rule is byte-oriented ASCII case folding after
	// removing the single directory-terminating slash. Non-ASCII UTF-8 is
	// opaque here; backend normalization is handled separately in D6.
	trim := strings.TrimSuffix(name, "/")
	b := []byte(trim)
	for i, c := range b {
		if c >= 'A' && c <= 'Z' {
			b[i] = c + ('a' - 'A')
		}
	}
	return string(b)
}

func markDuplicates(a *Archive) {
	seen := make(map[string]bool)
	for i := range a.Entries {
		key := foldKey(a.Entries[i].Name)
		if seen[key] && a.Entries[i].Refuse == "" {
			a.Entries[i].Refuse = RefuseDuplicateName
		}
		seen[key] = true
	}
}

func checkLocalRecords(a *Archive) string {
	type span struct{ lo, hi uint32 }
	spans := make([]span, 0, len(a.Entries))
	for i := range a.Entries {
		e := &a.Entries[i]
		off := uint64(e.localOff)
		if off+locSize > uint64(len(a.raw)) || off >= uint64(a.cdOff) {
			return RefuseMalformed
		}
		h := a.raw[off:]
		if u32(h) != 0x04034b50 {
			return RefuseMalformed
		}
		nlen, xlen := int(u16(h[26:])), int(u16(h[28:]))
		fixed := uint64(locSize) + uint64(nlen) + uint64(xlen)
		end := off + fixed + uint64(e.CSize)
		if end > uint64(a.cdOff) || nlen != len(e.Name) {
			return RefuseMalformed
		}
		if string(h[locSize:locSize+nlen]) != e.Name {
			return RefuseMalformed
		}
		if u16(h[6:]) != e.Flags || u16(h[8:]) != e.Method ||
			u32(h[14:]) != e.CRC || u32(h[18:]) != e.CSize || u32(h[22:]) != e.USize {
			return RefuseMalformed
		}
		if r := extraRefusal(h[locSize+nlen : locSize+nlen+xlen]); r != "" && e.Refuse == "" {
			if r == RefuseZip64 {
				e.Refuse = RefuseZip64
			} else {
				return RefuseMalformed
			}
		}
		spans = append(spans, span{uint32(off), uint32(end)})
	}
	sort.Slice(spans, func(i, j int) bool { return spans[i].lo < spans[j].lo })
	next := uint32(0)
	for _, s := range spans {
		if s.lo != next {
			return RefuseMalformed
		}
		next = s.hi
	}
	if next != a.cdOff {
		return RefuseMalformed
	}
	return ""
}

// Parse validates the whole container shape. It does not decode payload bytes;
// Data does that per member and ValidatePayloads covers extraction's all-or-
// preflight rule.
func Parse(raw []byte) (*Archive, string) { return parseCentral(raw) }

// Valid reports the first entry-level refusal. A nonempty result refuses
// extraction/creation validation even though browsing may still list rows.
func (a *Archive) Valid() string {
	for _, e := range a.Entries {
		if e.Refuse != "" {
			return e.Refuse
		}
	}
	return ""
}

// Data decodes one member after enforcing its declared extent and CRC.
func (a *Archive) Data(i int) ([]byte, string) {
	if i < 0 || i >= len(a.Entries) {
		return nil, RefuseMalformed
	}
	e := a.Entries[i]
	if e.Refuse != "" {
		return nil, e.Refuse
	}
	if e.Dir {
		return nil, RefuseMalformed
	}
	lo := uint64(e.localOff) + locSize + uint64(len(e.Name))
	// local extra length is recovered from the cross-checked local header.
	h := a.raw[e.localOff:]
	xlen := uint64(u16(h[28:]))
	lo += xlen
	hi := lo + uint64(e.CSize)
	if hi > uint64(len(a.raw)) || hi > uint64(a.cdOff) {
		return nil, RefuseMalformed
	}
	comp := a.raw[lo:hi]
	var out []byte
	switch e.Method {
	case MethodStored:
		if e.CSize != e.USize {
			return nil, RefuseMalformed
		}
		out = append([]byte(nil), comp...)
	case MethodDeflate:
		out = make([]byte, int(e.USize))
		n, consumed, err := flate.Inflate(out, comp)
		if err != nil || n != int(e.USize) || consumed != len(comp) {
			return nil, RefuseMalformed
		}
	default:
		return nil, RefuseUnsupportedMethod
	}
	if crc32.ChecksumIEEE(out) != e.CRC {
		return nil, RefuseCRCMismatch
	}
	return out, ""
}

// ValidatePayloads decodes every ordinary file before extraction writes a
// byte. The total bound is rechecked against accepted rows here because it is
// meaningful only after per-entry rows are known.
func (a *Archive) ValidatePayloads() string {
	if r := a.Valid(); r != "" {
		return r
	}
	var total uint64
	for i := range a.Entries {
		e := a.Entries[i]
		if e.Dir {
			continue
		}
		total += uint64(e.USize)
		if total > MaxTotalBytes {
			return RefuseTotalTooLarge
		}
		if _, r := a.Data(i); r != "" {
			return r
		}
	}
	return ""
}
