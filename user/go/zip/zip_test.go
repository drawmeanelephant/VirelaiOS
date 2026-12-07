package zip

import (
	"bytes"
	"compress/flate"
	"encoding/binary"
	"hash/crc32"
	"strings"
	"testing"
)

func mustBuild(t *testing.T, rows []Input) []byte {
	t.Helper()
	b, r := Build(rows)
	if r != "" {
		t.Fatalf("Build: %s", r)
	}
	return b
}

func parseOK(t *testing.T, b []byte) *Archive {
	t.Helper()
	a, r := Parse(b)
	if r != "" {
		t.Fatalf("Parse: %s", r)
	}
	if r := a.Valid(); r != "" {
		t.Fatalf("Valid: %s", r)
	}
	return a
}

func TestBuildStoredRoundTripAndDeterministic(t *testing.T) {
	rows := []Input{{Name: "B.TXT", Data: []byte("bee")}, {Name: "DIR/", Dir: true}, {Name: "A.TXT", Data: []byte("aye")}, {Name: "DIR/IN.TXT", Data: []byte("inner")}, {Name: "DIR/EMPTY/", Dir: true}}
	b1 := mustBuild(t, rows)
	b2 := mustBuild(t, []Input{rows[4], rows[1], rows[3], rows[0], rows[2]})
	if !bytes.Equal(b1, b2) {
		t.Fatal("Build output is not name-order deterministic")
	}
	a := parseOK(t, b1)
	want := []string{"A.TXT", "B.TXT", "DIR/EMPTY/", "DIR/IN.TXT"}
	if len(a.Entries) != len(want) {
		t.Fatalf("entries=%d", len(a.Entries))
	}
	for i, w := range want {
		if a.Entries[i].Name != w {
			t.Fatalf("entry %d = %q, want %q", i, a.Entries[i].Name, w)
		}
		if !a.Entries[i].Dir {
			d, r := a.Data(i)
			if r != "" || string(d) != string(rowsData(rows, w)) {
				t.Fatalf("%s data %q refusal %q", w, d, r)
			}
		}
	}
	if r := a.ValidatePayloads(); r != "" {
		t.Fatalf("ValidatePayloads: %s", r)
	}
}

func rowsData(rows []Input, name string) []byte {
	for _, r := range rows {
		if r.Name == name {
			return r.Data
		}
	}
	return nil
}

func rawDeflate(t *testing.T, body []byte) []byte {
	t.Helper()
	var out bytes.Buffer
	w, err := flate.NewWriter(&out, flate.BestCompression)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := w.Write(body); err != nil {
		t.Fatal(err)
	}
	if err := w.Close(); err != nil {
		t.Fatal(err)
	}
	return out.Bytes()
}

// craftDeflate writes one raw-deflate member in the strict tiling layout.
func craftDeflate(t *testing.T, body []byte) []byte {
	comp := rawDeflate(t, body)
	name := "D.TXT"
	crc := crc32.ChecksumIEEE(body)
	out := make([]byte, 0, 512)
	lh := make([]byte, 30)
	binary.LittleEndian.PutUint32(lh, 0x04034b50)
	binary.LittleEndian.PutUint16(lh[4:], 20)
	binary.LittleEndian.PutUint16(lh[6:], 1<<11)
	binary.LittleEndian.PutUint16(lh[8:], MethodDeflate)
	binary.LittleEndian.PutUint16(lh[12:], 33)
	binary.LittleEndian.PutUint32(lh[14:], crc)
	binary.LittleEndian.PutUint32(lh[18:], uint32(len(comp)))
	binary.LittleEndian.PutUint32(lh[22:], uint32(len(body)))
	binary.LittleEndian.PutUint16(lh[26:], uint16(len(name)))
	out = append(out, lh...)
	out = append(out, name...)
	out = append(out, comp...)
	cdoff := len(out)
	ch := make([]byte, 46)
	binary.LittleEndian.PutUint32(ch, 0x02014b50)
	binary.LittleEndian.PutUint16(ch[4:], 20)
	binary.LittleEndian.PutUint16(ch[6:], 20)
	binary.LittleEndian.PutUint16(ch[8:], 1<<11)
	binary.LittleEndian.PutUint16(ch[10:], MethodDeflate)
	binary.LittleEndian.PutUint16(ch[12:], 33)
	binary.LittleEndian.PutUint32(ch[16:], crc)
	binary.LittleEndian.PutUint32(ch[20:], uint32(len(comp)))
	binary.LittleEndian.PutUint32(ch[24:], uint32(len(body)))
	binary.LittleEndian.PutUint16(ch[28:], uint16(len(name)))
	out = append(out, ch...)
	out = append(out, name...)
	e := make([]byte, 22)
	binary.LittleEndian.PutUint32(e, 0x06054b50)
	binary.LittleEndian.PutUint16(e[8:], 1)
	binary.LittleEndian.PutUint16(e[10:], 1)
	binary.LittleEndian.PutUint32(e[12:], uint32(len(out)-cdoff))
	binary.LittleEndian.PutUint32(e[16:], uint32(cdoff))
	return append(out, e...)
}

func TestDeflateRoundTrip(t *testing.T) {
	body := []byte(strings.Repeat("deflate-me ", 200))
	a := parseOK(t, craftDeflate(t, body))
	if a.Entries[0].Method != MethodDeflate {
		t.Fatalf("method=%d", a.Entries[0].Method)
	}
	got, r := a.Data(0)
	if r != "" || !bytes.Equal(got, body) {
		t.Fatalf("data len=%d refusal=%q", len(got), r)
	}
}

func corruptCRC(b []byte) []byte {
	out := append([]byte(nil), b...)
	out[14] ^= 0xff // local CRC low byte; central must be patched to cross-check
	// Patch central CRC too, leaving payload wrong: this isolates crc_mismatch.
	cdoff := binary.LittleEndian.Uint32(out[len(out)-6:])
	out[cdoff+16] ^= 0xff
	return out
}

func mutateEOCDCount(b []byte, n uint16) []byte {
	out := append([]byte(nil), b...)
	binary.LittleEndian.PutUint16(out[len(out)-14:], n)
	binary.LittleEndian.PutUint16(out[len(out)-12:], n)
	return out
}

func makeSymlink(t *testing.T) []byte {
	b := mustBuild(t, []Input{{Name: "LINK", Data: []byte("target")}})
	cdoff := binary.LittleEndian.Uint32(b[len(b)-6:])
	out := append([]byte(nil), b...)
	binary.LittleEndian.PutUint32(out[cdoff+38:], 0xa1ed0000) // unix symlink mode
	return out
}

func mutateEncrypted(t *testing.T) []byte {
	t.Helper()
	b := mustBuild(t, []Input{{Name: "A.TXT", Data: []byte("aye")}})
	out := append([]byte(nil), b...)
	out[6] |= 1 // local flags bit 0
	cdoff := binary.LittleEndian.Uint32(out[len(out)-6:])
	out[cdoff+8] |= 1 // central flags bit 0
	return out
}

func makeZip64Layout(t *testing.T) []byte {
	t.Helper()
	good := mustBuild(t, []Input{{Name: "A.TXT", Data: []byte("aye")}})
	cdOff := binary.LittleEndian.Uint32(good[len(good)-6:])
	cdSize := binary.LittleEndian.Uint32(good[len(good)-10:])
	z64off := uint64(cdOff + cdSize)
	z64 := make([]byte, 56)
	binary.LittleEndian.PutUint32(z64, 0x06064b50)
	binary.LittleEndian.PutUint64(z64[4:], 44)
	binary.LittleEndian.PutUint16(z64[12:], 45)
	binary.LittleEndian.PutUint16(z64[14:], 45)
	binary.LittleEndian.PutUint64(z64[24:], 1)
	binary.LittleEndian.PutUint64(z64[32:], 1)
	binary.LittleEndian.PutUint64(z64[40:], uint64(cdSize))
	binary.LittleEndian.PutUint64(z64[48:], uint64(cdOff))
	loc := make([]byte, 20)
	binary.LittleEndian.PutUint32(loc, 0x07064b50)
	binary.LittleEndian.PutUint64(loc[8:], z64off)
	binary.LittleEndian.PutUint32(loc[16:], 1)
	out := append([]byte(nil), good[:len(good)-eocdSize]...)
	out = append(out, z64...)
	out = append(out, loc...)
	out = append(out, good[len(good)-eocdSize:]...)
	return out
}

func makeZip64RecordOnly(t *testing.T) []byte {
	t.Helper()
	full := makeZip64Layout(t)
	// Drop the 20-byte locator while retaining the ZIP64 EOCD record before
	// the classical EOCD.
	return append(full[:len(full)-eocdSize-20], full[len(full)-eocdSize:]...)
}

func TestHostileCorpus(t *testing.T) {
	good := mustBuild(t, []Input{{Name: "A.TXT", Data: []byte("aye")}})
	cases := []struct {
		name string
		blob []byte
		want string
		row  bool
	}{
		{"zip-slip parent", mustBuildRaw(t, "../EVIL.TXT", []byte("x")), RefuseParentName, true},
		{"absolute path", mustBuildRaw(t, "/TMP/EVIL.TXT", []byte("x")), RefuseAbsolutePath, true},
		{"symlink", makeSymlink(t), RefuseSymlink, true},
		{"duplicate names", mustBuildDup(t), RefuseDuplicateName, true},
		{"truncated central directory", good[:len(good)-8], RefuseTruncated, false},
		{"crc mismatch", corruptCRC(good), RefuseCRCMismatch, false},
		{"encrypted", mutateEncrypted(t), RefuseEncrypted, true},
		{"bomb ratio", craftDeflate(t, bytes.Repeat([]byte("Z"), 128*1024)), RefuseRatio, true},
		{"archive comment", append(append([]byte(nil), good[:len(good)-2]...), 1, 0), RefuseUnsupportedFeature, false},
		{"trailing data", append(append([]byte(nil), good...), 0), RefuseTrailingData, false},
		{"multi-disk", mutateDisk(good), RefuseMultiDisk, false},
		{"zip64 count", mutateEOCDCount(good, 0xffff), RefuseZip64, false},
		{"zip64 locator layout", makeZip64Layout(t), RefuseZip64, false},
		{"zip64 eocd record", makeZip64RecordOnly(t), RefuseZip64, false},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			a, r := Parse(tc.blob)
			if tc.row {
				if r != "" {
					t.Fatalf("structural refusal %q, wanted row %q", r, tc.want)
				}
				found := ""
				for _, e := range a.Entries {
					if e.Refuse != "" {
						found = e.Refuse
						break
					}
				}
				if found != tc.want {
					t.Fatalf("row refusal %q, want %q", found, tc.want)
				}
				if a.Valid() != tc.want {
					t.Fatalf("archive valid %q", a.Valid())
				}
				return
			}
			if tc.name == "crc mismatch" {
				if r != "" {
					t.Fatalf("structural refusal %q before payload validation", r)
				}
				if vr := a.ValidatePayloads(); vr != tc.want {
					t.Fatalf("payload refusal %q, want %q", vr, tc.want)
				}
				return
			}
			if r != tc.want {
				t.Fatalf("refusal %q, want %q", r, tc.want)
			}
		})
	}
}

func TestZip64StructureClassification(t *testing.T) {
	layout := makeZip64Layout(t)
	binary.LittleEndian.PutUint32(layout[len(layout)-6:], 0) // corrupt classical cd_off
	if _, r := Parse(layout); r != RefuseZip64 {
		t.Fatalf("zip64 with corrupt classical offset refusal %q", r)
	}
	good := mustBuild(t, []Input{{Name: "A.TXT", Data: []byte("aye")}})
	for _, n := range []int{4, 8, 20, 55} {
		frag := append([]byte{0x50, 0x4b, 0x06, 0x06}, make([]byte, n-4)...)
		blob := append([]byte(nil), good[:len(good)-eocdSize]...)
		blob = append(blob, frag...)
		blob = append(blob, good[len(good)-eocdSize:]...)
		if _, r := Parse(blob); r != RefuseMalformed {
			t.Fatalf("%d-byte zip64 fragment refusal %q", n, r)
		}
	}
}

func TestDifferingEOCDCountsAreMultiDisk(t *testing.T) {
	blob := append([]byte(nil), mustBuild(t, []Input{{Name: "A.TXT", Data: []byte("aye")}})...)
	binary.LittleEndian.PutUint16(blob[len(blob)-14:], 0) // entries on this disk
	if _, r := Parse(blob); r != RefuseMultiDisk {
		t.Fatalf("differing EOCD counts refusal %q", r)
	}
}

func TestZip64SignaturesInPayloadAreData(t *testing.T) {
	payload := []byte{0x50, 0x4b, 0x06, 0x06, 0x50, 0x4b, 0x07, 0x06}
	blob := mustBuild(t, []Input{{Name: "SIGS.BIN", Data: payload}})
	if _, r := Parse(blob); r != "" {
		t.Fatalf("payload signatures refused as %q", r)
	}
}

func TestTruncatedPrefixesNameTruncated(t *testing.T) {
	good := mustBuild(t, []Input{{Name: "A.TXT", Data: []byte("aye")}})
	eocdPayload := append([]byte{0x50, 0x4b, 0x05, 0x06}, make([]byte, 18)...)
	shaped := mustBuild(t, []Input{{Name: "PAYLOAD.BIN", Data: eocdPayload}})
	for _, blob := range [][]byte{good, shaped} {
		for n := 0; n < len(blob); n++ {
			if _, r := Parse(blob[:n]); r != RefuseTruncated {
				t.Fatalf("prefix %d/%d refusal %q, want %q", n, len(blob), r, RefuseTruncated)
			}
		}
		if _, r := Parse(blob); r != "" {
			t.Fatalf("complete archive refusal %q", r)
		}
	}
	if _, r := Parse([]byte("not a zip container at all")); r != RefuseMalformed {
		t.Fatalf("malformed non-zip refusal %q", r)
	}
}

func insertCentralBytes(t *testing.T, good, data []byte, comment bool) []byte {
	t.Helper()
	cd := int(binary.LittleEndian.Uint32(good[len(good)-6:]))
	nlen := int(binary.LittleEndian.Uint16(good[cd+28:]))
	at := cd + cenSize + nlen
	if !comment {
		xlen := int(binary.LittleEndian.Uint16(good[cd+30:]))
		at += xlen
		binary.LittleEndian.PutUint16(good[cd+30:], uint16(xlen+len(data)))
	} else {
		clen := int(binary.LittleEndian.Uint16(good[cd+32:]))
		at += clen
		binary.LittleEndian.PutUint16(good[cd+32:], uint16(clen+len(data)))
	}
	out := append([]byte(nil), good[:at]...)
	out = append(out, data...)
	out = append(out, good[at:]...)
	cdsize := binary.LittleEndian.Uint32(out[len(out)-10:])
	binary.LittleEndian.PutUint32(out[len(out)-10:], cdsize+uint32(len(data)))
	return out
}

func extendZip64Record(t *testing.T, blob []byte, size uint64) []byte {
	t.Helper()
	cdEnd := int(binary.LittleEndian.Uint32(blob[len(blob)-6:]) + binary.LittleEndian.Uint32(blob[len(blob)-10:]))
	old := int(binary.LittleEndian.Uint64(blob[cdEnd+4:])) + 12
	add := int(size) + 12 - old
	out := append([]byte(nil), blob[:cdEnd+old]...)
	out = append(out, make([]byte, add)...)
	out = append(out, blob[cdEnd+old:]...)
	binary.LittleEndian.PutUint64(out[cdEnd+4:], size)
	return out
}

func TestRound7OpaqueZIP64ShapedMetadata(t *testing.T) {
	good := mustBuild(t, []Input{{Name: "A.TXT", Data: []byte("aye")}})
	z64 := makeZip64Layout(t)
	cdEnd := int(binary.LittleEndian.Uint32(z64[len(z64)-6:]) + binary.LittleEndian.Uint32(z64[len(z64)-10:]))
	rec := append([]byte(nil), z64[cdEnd:cdEnd+56]...)
	extra := append([]byte{0x99, 0x99, 56, 0}, rec...)
	if _, r := Parse(insertCentralBytes(t, append([]byte(nil), good...), extra, false)); r != "" {
		t.Fatalf("valid ZIP64-shaped extra metadata refusal %q", r)
	}
	self := append([]byte(nil), rec...)
	binary.LittleEndian.PutUint64(self[24:], 0)
	binary.LittleEndian.PutUint64(self[32:], 0)
	binary.LittleEndian.PutUint64(self[40:], 0)
	binary.LittleEndian.PutUint64(self[48:], uint64(cdEnd))
	extra = append([]byte{0x99, 0x99, 56, 0}, self...)
	if _, r := Parse(insertCentralBytes(t, append([]byte(nil), good...), extra, false)); r != "" {
		t.Fatalf("self-referential ZIP64-shaped extra metadata refusal %q", r)
	}

	cd := int(binary.LittleEndian.Uint32(good[len(good)-6:]))
	cdSize := int(binary.LittleEndian.Uint32(good[len(good)-10:]))
	nlen := int(binary.LittleEndian.Uint16(good[cd+28:]))
	insertAt := cd + cenSize + nlen
	fakeCentral := append([]byte(nil), good[cd:cd+cdSize]...)
	zoff := uint64(insertAt + len(fakeCentral))
	loc := make([]byte, 20)
	binary.LittleEndian.PutUint32(loc, 0x07064b50)
	binary.LittleEndian.PutUint64(loc[8:], zoff)
	binary.LittleEndian.PutUint32(loc[16:], 1)
	comment := append(append(fakeCentral, rec...), loc...)
	if _, r := Parse(insertCentralBytes(t, append([]byte(nil), good...), comment, true)); r != "" {
		t.Fatalf("ZIP64-shaped central comment metadata refusal %q", r)
	}
}

func TestZIP64StrictPrefixesAreTruncated(t *testing.T) {
	z64 := makeZip64Layout(t)
	shapes := [][]byte{z64, makeZip64RecordOnly(t), extendZip64Record(t, append([]byte(nil), z64...), 45)}
	for si, blob := range shapes {
		for n := 0; n < len(blob); n++ {
			if _, r := Parse(blob[:n]); r != RefuseTruncated {
				t.Fatalf("shape %d prefix %d/%d refusal %q", si, n, len(blob), r)
			}
		}
	}
}

func TestRound6StructuralProbes(t *testing.T) {
	good := mustBuild(t, []Input{{Name: "A.TXT", Data: []byte("aye")}})
	z64sigPayload := append([]byte{0x50, 0x4b, 0x06, 0x06}, make([]byte, 52)...)
	extra := append([]byte{0x99, 0x99, 56, 0}, z64sigPayload...)
	if _, r := Parse(insertCentralBytes(t, append([]byte(nil), good...), extra, false)); r != "" {
		t.Fatalf("central extra zip64-shaped payload refusal %q", r)
	}
	commentBytes := append([]byte{0x50, 0x4b, 0x06, 0x07}, make([]byte, 16)...)
	if _, r := Parse(insertCentralBytes(t, append([]byte(nil), good...), commentBytes, true)); r == RefuseZip64 {
		t.Fatal("central comment misclassified as zip64 locator")
	}

	empty := append([]byte{0x50, 0x4b, 0x05, 0x06}, make([]byte, 18)...)
	for n := 1; n <= len(empty); n++ {
		blob := append(append([]byte(nil), good...), empty[:n]...)
		if _, r := Parse(blob); r != RefuseTrailingData {
			t.Fatalf("empty EOCD trailing prefix %d refusal %q", n, r)
		}
	}
	z64 := makeZip64Layout(t)
	for n := 1; n <= len(empty); n++ {
		blob := append(append([]byte(nil), z64...), empty[:n]...)
		if _, r := Parse(blob); r != RefuseZip64 {
			t.Fatalf("zip64 empty EOCD trailing prefix %d refusal %q", n, r)
		}
	}

	for _, size := range []uint64{45, 56} {
		variant := extendZip64Record(t, append([]byte(nil), z64...), size)
		for _, suffix := range [][]byte{nil, {0}} {
			probe := append(append([]byte(nil), variant...), suffix...)
			if _, r := Parse(probe); r != RefuseZip64 {
				t.Fatalf("zip64 record size %d suffix %d refusal %q", size, len(suffix), r)
			}
		}
	}
	corrupt := append([]byte(nil), z64...)
	binary.LittleEndian.PutUint32(corrupt[len(corrupt)-6:], 0)
	if _, r := Parse(append(append([]byte(nil), corrupt...), 0)); r != RefuseZip64 {
		t.Fatalf("corrupt classical zip64 trailing refusal %q", r)
	}
}

func TestRound5StructuralProbes(t *testing.T) {
	good := mustBuild(t, []Input{{Name: "A.TXT", Data: []byte("aye")}})
	// Hostile locator offset arithmetic must not wrap into a panic.
	loc := make([]byte, 20)
	binary.LittleEndian.PutUint32(loc, 0x07064b50)
	binary.LittleEndian.PutUint64(loc[8:], 0xffffffffffffffd8)
	probe := append(make([]byte, 21), loc...)
	probe = append(probe, good[len(good)-eocdSize:]...)
	_, _ = Parse(probe)

	huge := make([]byte, 56)
	binary.LittleEndian.PutUint32(huge, 0x06064b50)
	binary.LittleEndian.PutUint64(huge[4:], 0xffffffffffffffff)
	hb := append([]byte(nil), good[:len(good)-eocdSize]...)
	hb = append(append(hb, huge...), good[len(good)-eocdSize:]...)
	if _, r := Parse(hb); r == RefuseZip64 {
		t.Fatal("incomplete maximal-size ZIP64 record classified zip64")
	}

	trail := append(append([]byte(nil), good...), []byte("xxPK\x05\x06")...)
	if _, r := Parse(trail); r != RefuseTrailingData {
		t.Fatalf("incomplete trailing EOCD refusal %q", r)
	}
	comment := append([]byte(nil), good...)
	binary.LittleEndian.PutUint16(comment[len(comment)-2:], 30)
	comment = append(comment, []byte("abcdefghijklmnopqrstuvwxyzPK\x05\x06")...)
	if _, r := Parse(comment); r != RefuseUnsupportedFeature {
		t.Fatalf("comment ending in EOCD sig refusal %q", r)
	}
	z64 := makeZip64Layout(t)
	if _, r := Parse(append(append([]byte(nil), z64...), 0)); r != RefuseZip64 {
		t.Fatalf("zip64 trailing refusal %q", r)
	}
	zc := append([]byte(nil), z64...)
	binary.LittleEndian.PutUint16(zc[len(zc)-2:], 1)
	zc = append(zc, 'x')
	if _, r := Parse(zc); r != RefuseZip64 {
		t.Fatalf("zip64 comment refusal %q", r)
	}
}

func TestArchiveCommentIsUnsupportedFeature(t *testing.T) {
	blob := append([]byte(nil), mustBuild(t, []Input{{Name: "A.TXT", Data: []byte("aye")}})...)
	binary.LittleEndian.PutUint16(blob[len(blob)-2:], 1)
	blob = append(blob, 'x')
	if _, r := Parse(blob); r != RefuseUnsupportedFeature {
		t.Fatalf("archive comment refusal %q", r)
	}
}

func TestHostileNameGrammarAndBounds(t *testing.T) {
	for _, tc := range []struct{ name, want string }{
		{"C:/WIN/SYSTEM32.DLL", RefuseDrivePath},
		{"A\\B.TXT", RefuseBackslash},
		{"A//B.TXT", RefuseNameInvalid},
		{"./B.TXT", RefuseNameInvalid},
		{strings.Repeat("A", 256), RefuseNameTooLong},
		{"1/2/3/4/5/6/7/8/9.TXT", RefuseNameTooDeep},
		{"BAD\x01.TXT", RefuseNameInvalid},
	} {
		if _, r := Build([]Input{{Name: tc.name}}); r != tc.want {
			t.Errorf("%q refusal %q, want %q", tc.name, r, tc.want)
		}
	}
	bomb := make([]byte, 2*1024*1024+1)
	if _, r := Build([]Input{{Name: "BIG.BIN", Data: bomb}}); r != RefuseEntryTooLarge {
		t.Fatalf("entry bound refusal %q", r)
	}
	if _, r := Build([]Input{{Name: strings.Repeat("A", 256)}}); r != RefuseNameTooLong {
		t.Fatalf("name bound refusal %q", r)
	}
}

// mustBuildRaw bypasses Build's input validation while retaining exact local
// and central agreement, so hostile name rows can exercise Parse itself.
func mustBuildRaw(t *testing.T, name string, data []byte) []byte {
	t.Helper()
	good := mustBuild(t, []Input{{Name: "A.TXT", Data: data}})
	if len(name) != len("A.TXT") {
		// Rebuild a same-layout row manually only for equal-length names is too
		// narrow; use a tiny strict writer helper below.
	}
	_ = good
	return buildOne(t, name, data)
}

func buildOne(t *testing.T, name string, data []byte) []byte {
	t.Helper()
	crc := crc32.ChecksumIEEE(data)
	out := make([]byte, 0, 256)
	lh := make([]byte, 30)
	binary.LittleEndian.PutUint32(lh, 0x04034b50)
	binary.LittleEndian.PutUint16(lh[4:], 10)
	binary.LittleEndian.PutUint16(lh[6:], 1<<11)
	binary.LittleEndian.PutUint16(lh[8:], MethodStored)
	binary.LittleEndian.PutUint16(lh[12:], 33)
	binary.LittleEndian.PutUint32(lh[14:], crc)
	binary.LittleEndian.PutUint32(lh[18:], uint32(len(data)))
	binary.LittleEndian.PutUint32(lh[22:], uint32(len(data)))
	binary.LittleEndian.PutUint16(lh[26:], uint16(len(name)))
	out = append(out, lh...)
	out = append(out, name...)
	out = append(out, data...)
	cdoff := len(out)
	ch := make([]byte, 46)
	copy(ch, lh[:0]) // keeps govet quiet about the intentionally independent header
	binary.LittleEndian.PutUint32(ch, 0x02014b50)
	binary.LittleEndian.PutUint16(ch[4:], 20)
	binary.LittleEndian.PutUint16(ch[6:], 10)
	binary.LittleEndian.PutUint16(ch[8:], 1<<11)
	binary.LittleEndian.PutUint16(ch[10:], MethodStored)
	binary.LittleEndian.PutUint16(ch[12:], 33)
	binary.LittleEndian.PutUint32(ch[16:], crc)
	binary.LittleEndian.PutUint32(ch[20:], uint32(len(data)))
	binary.LittleEndian.PutUint32(ch[24:], uint32(len(data)))
	binary.LittleEndian.PutUint16(ch[28:], uint16(len(name)))
	out = append(out, ch...)
	out = append(out, name...)
	e := make([]byte, 22)
	binary.LittleEndian.PutUint32(e, 0x06054b50)
	binary.LittleEndian.PutUint16(e[8:], 1)
	binary.LittleEndian.PutUint16(e[10:], 1)
	binary.LittleEndian.PutUint32(e[12:], uint32(len(out)-cdoff))
	binary.LittleEndian.PutUint32(e[16:], uint32(cdoff))
	return append(out, e...)
}

func mustBuildDup(t *testing.T) []byte {
	t.Helper()
	one := buildOne(t, "A.TXT", []byte("one"))
	two := buildOne(t, "A.TXT", []byte("two"))
	// BuildOne emits an EOCD. Concatenating two one-entry containers is not a
	// valid container, so construct the two records by transplanting the
	// second local record before the first central directory and rewriting the
	// EOCD. The second name/record length is identical, making the layout exact.
	cdoff1 := binary.LittleEndian.Uint32(one[len(one)-6:])
	localLen := int(cdoff1)
	cdLen := int(binary.LittleEndian.Uint32(one[len(one)-10:]))
	central1 := append([]byte(nil), one[localLen:localLen+46]...)
	central2 := append([]byte(nil), two[localLen:localLen+46]...)
	_ = cdLen
	out := append([]byte(nil), one[:localLen]...)
	off2 := uint32(len(out))
	out = append(out, two[:localLen]...)
	cdoff := uint32(len(out))
	c1 := append([]byte(nil), central1...)
	c2 := append([]byte(nil), central2...)
	binary.LittleEndian.PutUint32(c2[42:], off2)
	out = append(out, c1...)
	out = append(out, "A.TXT"...)
	out = append(out, c2...)
	out = append(out, "A.TXT"...)
	e := make([]byte, 22)
	binary.LittleEndian.PutUint32(e, 0x06054b50)
	binary.LittleEndian.PutUint16(e[8:], 2)
	binary.LittleEndian.PutUint16(e[10:], 2)
	binary.LittleEndian.PutUint32(e[12:], uint32(len(out))-cdoff)
	binary.LittleEndian.PutUint32(e[16:], cdoff)
	return append(out, e...)
}

func mutateDisk(b []byte) []byte {
	out := append([]byte(nil), b...)
	out[len(out)-18] = 1 // disk number low byte in the fixed EOCD tail
	return out
}
