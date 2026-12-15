package main

import (
	"bytes"
	"encoding/binary"
	"hash/crc32"
	"strings"
	"testing"

	"virelai/vi"
)

// workbookFixture returns a small deterministic document whose envelope
// exercises cells, a cross-cell formula, a format, cursor, and scroll.
func workbookFixture(t *testing.T) *app {
	t.Helper()
	a := newTestApp(newSheet())
	if !a.sheet.setQuiet(refAt(0, 0), "5") ||
		!a.sheet.setQuiet(refAt(1, 1), "=A1*2") {
		t.Fatal("fixture cell refused")
	}
	a.sheet.cfmt[1] = fmtPct
	a.sheet.recalc()
	a.table.Col, a.table.Row = 2, 2
	a.table.ScrollTop, a.table.ScrollX = 4, 12
	return a
}

func workbookContainer(body []byte) []byte {
	out := make([]byte, workbookHdrLen+len(body))
	copy(out[:8], workbookMagic)
	out[8] = workbookVersion
	binary.LittleEndian.PutUint32(out[9:13], crc32.ChecksumIEEE(body))
	copy(out[workbookHdrLen:], body)
	return out
}

// D9's pinned byte vector: container magic/version/CRC and the v2 envelope
// in row-major cell order. Any encoder drift changes these exact bytes.
func TestWorkbookGoldenBytes(t *testing.T) {
	a := workbookFixture(t)
	got, refusal := encodeWorkbook(a)
	if refusal != "" {
		t.Fatalf("encode refused: %s", refusal)
	}
	wantHex := "564c53484545540001b589a6cc" +
		"02020204000c0002000000010035010105003d41312a32010103"
	want := make([]byte, len(wantHex)/2)
	for i := range want {
		want[i] = (hexNibble(wantHex[2*i]) << 4) | hexNibble(wantHex[2*i+1])
	}
	if !bytes.Equal(got, want) {
		t.Fatalf("workbook bytes mismatch\ngot  %x\nwant %x", got, want)
	}
}

func hexNibble(c byte) byte {
	switch {
	case c >= '0' && c <= '9':
		return c - '0'
	case c >= 'a' && c <= 'f':
		return c - 'a' + 10
	case c >= 'A' && c <= 'F':
		return c - 'A' + 10
	}
	panic("bad hex fixture")
}

func assertSheetSame(t *testing.T, want, got *Sheet) {
	t.Helper()
	wr, gr := want.sortedRefs(), got.sortedRefs()
	if len(gr) != len(wr) {
		t.Fatalf("filled refs = %d, want %d", len(gr), len(wr))
	}
	for i, r := range wr {
		if gr[i] != r {
			t.Fatalf("ref %d = %v, want %v", i, gr[i], r)
		}
		if got.raw(r) != want.raw(r) {
			t.Errorf("%s raw = %q, want %q", r, got.raw(r), want.raw(r))
		}
		if got.cells[r].val != want.cells[r].val {
			t.Errorf("%s value = %+v, want %+v", r, got.cells[r].val, want.cells[r].val)
		}
	}
	if got.cfmt != want.cfmt {
		t.Errorf("formats mismatch: got %v want %v", got.cfmt, want.cfmt)
	}
	wlo, whi, wok := want.usedBBox()
	glo, ghi, gok := got.usedBBox()
	if gok != wok || glo != wlo || ghi != whi {
		t.Errorf("used range = %v..%v,%v want %v..%v,%v", glo, ghi, gok, wlo, whi, wok)
	}
}

// Round-trip preserves raw formula source, values after recalculation,
// sparse placement/used range, formats, cursor, and scroll exactly.
func TestWorkbookRoundTripFixture(t *testing.T) {
	a := workbookFixture(t)
	enc, refusal := encodeWorkbook(a)
	if refusal != "" {
		t.Fatalf("encode refused: %s", refusal)
	}
	st, refusal := decodeWorkbook(enc)
	if refusal != "" {
		t.Fatalf("decode refused: %s", refusal)
	}
	got := sheetFromState(st)
	assertSheetSame(t, a.sheet, got)
	if st.cur != refAt(2, 2) || st.top != 4 || st.sx != 12 {
		t.Errorf("view = %v top=%d sx=%d", st.cur, st.top, st.sx)
	}
	if got.raw(refAt(1, 1)) != "=A1*2" || display(got.cells[refAt(1, 1)].val) != "10" {
		t.Errorf("formula round trip raw/value = %q/%q", got.raw(refAt(1, 1)), display(got.cells[refAt(1, 1)].val))
	}
}

// A CRC-valid workbook's cell bytes are authoritative even when they are
// not what interactive entry would canonicalize: padded literal text,
// whitespace-only text, and formula source carrying trailing space load as
// cells and re-encode byte-for-byte.
func TestWorkbookRoundTripWhitespaceBytesExact(t *testing.T) {
	padded := " padded "
	spacey := "   "
	formula := "=1 + 2 "
	body := []byte{stateFmtVer, 0, 0}
	body = putU16(body, 0)
	body = putU16(body, 0)
	body = putU16(body, 3)
	body = append(body, 0, 0)
	body = putU16(body, uint16(len(padded)))
	body = append(body, padded...)
	body = append(body, 1, 0)
	body = putU16(body, uint16(len(spacey)))
	body = append(body, spacey...)
	body = append(body, 2, 0)
	body = putU16(body, uint16(len(formula)))
	body = append(body, formula...)
	body = append(body, 0) // zero non-general format rows
	container := workbookContainer(body)

	st, refusal := decodeWorkbook(container)
	if refusal != "" {
		t.Fatalf("whitespace workbook refused: %s", refusal)
	}
	sheet := sheetFromState(st)
	if got := sheet.raw(refAt(0, 0)); got != padded {
		t.Fatalf("padded raw = %q, want %q", got, padded)
	}
	if got := sheet.raw(refAt(1, 0)); got != spacey {
		t.Fatalf("whitespace-only raw = %q, want %q", got, spacey)
	}
	if got := sheet.raw(refAt(2, 0)); got != formula {
		t.Fatalf("formula raw = %q, want %q", got, formula)
	}
	if got := display(sheet.cells[refAt(2, 0)].val); got != "3" {
		t.Fatalf("formula value = %q, want 3", got)
	}
	if sheet.filled() != 3 {
		t.Fatalf("filled = %d, want padded, whitespace-only, and formula cells", sheet.filled())
	}

	a := newTestApp(sheet)
	enc, refusal := encodeWorkbook(a)
	if refusal != "" {
		t.Fatalf("re-encode refused: %s", refusal)
	}
	if !bytes.Equal(enc, container) {
		t.Fatalf("whitespace workbook did not round-trip byte-for-byte\ngot  %x\nwant %x", enc, container)
	}
}

// Exact envelope bytes stay exact inside the model's copy/restore paths:
// fill copies a padded literal verbatim, and undo restores the same bytes
// rather than re-canonicalizing them away.
func TestWorkbookExactBytesSurviveFillAndUndo(t *testing.T) {
	a := newTestApp(newSheet())
	r := refAt(0, 0)
	padded := " padded "
	a.sheet.setQuietExact(r, padded)

	selectSpan(a, r, refAt(0, 2))
	a.fill(fillDown)
	if got := a.sheet.raw(refAt(0, 1)); got != padded {
		t.Fatalf("fill A2 = %q, want %q", got, padded)
	}
	if got := a.sheet.raw(refAt(0, 2)); got != padded {
		t.Fatalf("fill A3 = %q, want %q", got, padded)
	}

	before := a.sheet.raw(r)
	a.sheet.set(r, "x")
	a.commitUndo([]cellDiff{{r: r, raw: before}}, nil)
	if !a.undo() {
		t.Fatal("undo refused the exact-cell edit")
	}
	if got := a.sheet.raw(r); got != padded {
		t.Fatalf("undo restored %q, want %q", got, padded)
	}
}

// Deterministic random-grid property: literals, cross-cell formulas, parse,
// #REF and #DIV/0 errors, sparse placement, and every format survive.
func TestWorkbookRoundTripRandomGrids(t *testing.T) {
	for seed := 0; seed < 12; seed++ {
		t.Run(itoaDec(seed), func(t *testing.T) {
			s := newSheet()
			s.setQuiet(refAt(0, 0), "7")
			s.setQuiet(refAt(1, 1), "11")
			for i := 0; i < 240; i++ {
				r := refAt((i*37+seed)%NumCols, (i*11+seed)%NumRows)
				if r == refAt(0, 0) || r == refAt(1, 1) {
					continue
				}
				var raw string
				switch (i + seed) % 7 {
				case 0:
					raw = itoaDec((i*13+seed)%97 - 20)
				case 1:
					raw = "text," + itoaDec(i) + " \"quoted\""
				case 2:
					raw = "=A1+B2+" + itoaDec(i%9)
				case 3:
					raw = "=1/0"
				case 4:
					raw = "=A0"
				case 5:
					raw = "=)"
				default:
					raw = "=A1*" + itoaDec(2+i%5)
				}
				s.setQuiet(r, raw)
				s.cfmt[r.col] = colFmt((r.col + i + seed) % 4)
			}
			s.recalc()
			a := newTestApp(s)
			a.table.Col, a.table.Row = (seed*19)%NumCols, (seed*7)%NumRows
			a.table.ScrollTop, a.table.ScrollX = seed%NumRows, seed*37

			enc, refusal := encodeWorkbook(a)
			if refusal != "" {
				t.Fatalf("encode refused: %s", refusal)
			}
			st, refusal := decodeWorkbook(enc)
			if refusal != "" {
				t.Fatalf("decode refused: %s", refusal)
			}
			assertSheetSame(t, s, sheetFromState(st))
			if st.cur != refAt(a.table.Col, a.table.Row) || st.top != seed%NumRows || st.sx != seed*37 {
				t.Errorf("view mismatch")
			}
		})
	}
}

func validEnvelopeBody(t *testing.T) []byte {
	t.Helper()
	a := workbookFixture(t)
	enc, _ := encodeWorkbook(a)
	return append([]byte(nil), enc[workbookHdrLen:]...)
}

// The container accepts the older v1 envelope too: cells and view decode,
// values recalculate, and absent v2 format metadata means all-general.
func TestWorkbookRoundTripEnvelopeV1(t *testing.T) {
	body := []byte{stateVer1, 2, 2}
	body = putU16(body, 4)
	body = putU16(body, 12)
	body = putU16(body, 2)
	body = append(body, 0, 0)
	body = putU16(body, 1)
	body = append(body, '5')
	body = append(body, 1, 1)
	body = putU16(body, 5)
	body = append(body, "=A1*2"...)
	st, refusal := decodeWorkbook(workbookContainer(body))
	if refusal != "" {
		t.Fatalf("v1 container refused: %s", refusal)
	}
	if st.fmts != ([NumCols]colFmt{}) {
		t.Fatal("v1 decode invented column formats")
	}
	sheet := sheetFromState(st)
	if sheet.raw(refAt(1, 1)) != "=A1*2" || display(sheet.cells[refAt(1, 1)].val) != "10" {
		t.Fatalf("v1 formula raw/value = %q/%q", sheet.raw(refAt(1, 1)), display(sheet.cells[refAt(1, 1)].val))
	}
	if st.cur != refAt(2, 2) || st.top != 4 || st.sx != 12 {
		t.Fatalf("v1 view = %v/%d/%d", st.cur, st.top, st.sx)
	}
}

func TestWorkbookRefusalTokens(t *testing.T) {
	validBody := validEnvelopeBody(t)
	valid := workbookContainer(validBody)
	future := append([]byte(nil), valid...)
	future[8] = 2
	zeroVer := append([]byte(nil), valid...)
	zeroVer[8] = 0
	badMagic := append([]byte(nil), valid...)
	badMagic[0] = 'X'
	badCRC := append([]byte(nil), valid...)
	badCRC[len(badCRC)-1] ^= 0x40
	trailingBody := append(append([]byte(nil), validBody...), 0)
	trailing := workbookContainer(trailingBody)
	malformedBody := append([]byte(nil), validBody...)
	malformedBody[0] = 0
	malformed := workbookContainer(malformedBody)
	futureBody := append([]byte(nil), validBody...)
	futureBody[0] = stateFmtVer + 1
	futureEnv := workbookContainer(futureBody)
	oversize := make([]byte, vi.MaxFileBytes+1)
	copy(oversize, valid)

	cases := []struct {
		name string
		b    []byte
		want string
	}{
		{"empty", nil, "truncated"},
		{"short magic", valid[:7], "truncated"},
		{"bad magic", badMagic, "bad_magic"},
		{"version absent", valid[:8], "truncated"},
		{"version zero", zeroVer, "malformed"},
		{"future version", future, "unsupported_version"},
		{"header only", valid[:workbookHdrLen], "truncated"},
		{"crc mismatch", badCRC, "crc_mismatch"},
		{"malformed envelope", malformed, "malformed"},
		{"future envelope", futureEnv, "unsupported_version"},
		{"trailing data", trailing, "trailing_data"},
		{"oversize first", oversize, "workbook_too_large"},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			if st, got := decodeWorkbook(tc.b); got != tc.want || st != nil {
				t.Fatalf("decode refusal = %q state=%v, want %q", got, st != nil, tc.want)
			}
		})
	}
}

// The cap boundary is exact: a 256KiB container can decode, and the same
// shape one byte larger is workbook_too_large rather than truncated input.
func TestWorkbookExactCapAndOversize(t *testing.T) {
	lengths := []int{65535, 65535, 65535, 65500}
	body := []byte{stateFmtVer, 0, 0}
	body = putU16(body, 0)
	body = putU16(body, 0)
	body = putU16(body, uint16(len(lengths)))
	for i, ln := range lengths {
		body = append(body, byte(i), 0)
		body = putU16(body, uint16(ln))
		body = append(body, bytes.Repeat([]byte{'x'}, ln)...)
	}
	body = append(body, 0) // zero non-general format rows
	if len(body) != vi.MaxFileBytes-workbookHdrLen {
		t.Fatalf("fixture body len = %d, want %d", len(body), vi.MaxFileBytes-workbookHdrLen)
	}
	exact := workbookContainer(body)
	if len(exact) != vi.MaxFileBytes {
		t.Fatalf("exact len = %d, want %d", len(exact), vi.MaxFileBytes)
	}
	if _, refusal := decodeWorkbook(exact); refusal != "" {
		t.Fatalf("exact cap refused: %s", refusal)
	}
	over := append(append([]byte(nil), exact...), 0)
	if _, refusal := decodeWorkbook(over); refusal != "workbook_too_large" {
		t.Fatalf("oversize refusal = %q", refusal)
	}

	a := newTestApp(newSheet())
	for i, ln := range lengths {
		a.sheet.setQuiet(refAt(i, 0), strings.Repeat("x", ln))
	}
	a.sheet.setQuiet(refAt(4, 0), "x")
	if _, refusal := encodeWorkbook(a); refusal != "workbook_too_large" {
		t.Fatalf("encode refusal = %q, want workbook_too_large", refusal)
	}
}

type memoryReadFile struct {
	data []byte
	off  int
}

func swapWorkbookSeams(t *testing.T, files map[string]*memoryReadFile, written map[string][]byte, writeRC int64) {
	t.Helper()
	oldOpen, oldRead, oldClose := wbOpenFile, wbReadFile, wbCloseFile
	oldWrite, oldExists := wbWriteSafe, wbExists
	next := int64(1)
	handles := map[int64]*memoryReadFile{}
	wbOpenFile = func(path string, flags uint32) (int64, int64) {
		f := files[path]
		if f == nil {
			return -2, -2
		}
		h := next
		next++
		handles[h] = &memoryReadFile{data: f.data}
		return h, h
	}
	wbReadFile = func(h uint32, buf []byte) (int, int64) {
		f := handles[int64(h)]
		if f == nil {
			return 0, -9
		}
		if f.off >= len(f.data) {
			return 0, 0
		}
		n := copy(buf, f.data[f.off:])
		f.off += n
		return n, int64(n)
	}
	wbCloseFile = func(h uint32) { delete(handles, int64(h)) }
	wbWriteSafe = func(path string, b []byte) int64 {
		if writeRC == 0 {
			written[path] = append([]byte(nil), b...)
		}
		return writeRC
	}
	wbExists = func(path string) bool { return files[path] != nil || written[path] != nil }
	t.Cleanup(func() {
		wbOpenFile, wbReadFile, wbCloseFile = oldOpen, oldRead, oldClose
		wbWriteSafe, wbExists = oldWrite, oldExists
	})
}

// The publication seam is WriteFileSafe and only a successful publish clears
// the document's dirty state. A backend refusal changes neither.
func TestWorkbookSaveUsesSafePublishAndHonestDirty(t *testing.T) {
	files := map[string]*memoryReadFile{}
	written := map[string][]byte{}
	swapWorkbookSeams(t, files, written, 0)
	a := workbookFixture(t)
	a.setDirty(true)
	if !a.saveWorkbook("/host/T.SHEET") {
		t.Fatal("save refused memory backend")
	}
	if a.dirty || a.docPath != "/host/T.SHEET" {
		t.Fatalf("after save dirty=%v path=%q", a.dirty, a.docPath)
	}
	enc, _ := encodeWorkbook(a)
	if !bytes.Equal(written["/host/T.SHEET"], enc) {
		t.Fatal("WriteFileSafe payload differs from the encoded workbook")
	}

	bad := workbookFixture(t)
	bad.setDirty(true)
	wbWriteSafe = func(path string, b []byte) int64 { return -28 }
	if bad.saveWorkbook("/host/FAIL.SHEET") {
		t.Fatal("failed publish reported success")
	}
	if !bad.dirty || bad.docPath != "" {
		t.Fatalf("failed publish changed dirty/path to %v/%q", bad.dirty, bad.docPath)
	}
}

// Opening decodes into a fresh sheet only after validation. A corrupt file
// is refused whole: the prior cells, document path, and undo ring survive.
func TestWorkbookOpenAtomicAndCorruptRefusal(t *testing.T) {
	goodApp := workbookFixture(t)
	enc, _ := encodeWorkbook(goodApp)
	corrupt := append([]byte(nil), enc...)
	corrupt[len(corrupt)-1] ^= 1
	files := map[string]*memoryReadFile{
		"/host/G.SHEET": {data: enc},
		"/host/B.SHEET": {data: corrupt},
	}
	swapWorkbookSeams(t, files, map[string][]byte{}, 0)

	a := newTestApp(newSheet())
	a.sheet.setQuiet(refAt(3, 3), "sentinel")
	a.docPath = "/host/OLD.SHEET"
	a.ring.push(undoStep{cells: []cellDiff{{r: refAt(3, 3), raw: ""}}})
	a.setDirty(true)
	if a.loadPath("/host/B.SHEET", pickOpenBook) {
		t.Fatal("corrupt workbook opened")
	}
	if a.sheet.raw(refAt(3, 3)) != "sentinel" || a.docPath != "/host/OLD.SHEET" || a.ring.depth() != 1 || !a.dirty {
		t.Fatalf("refusal mutated the document: raw=%q path=%q depth=%d dirty=%v",
			a.sheet.raw(refAt(3, 3)), a.docPath, a.ring.depth(), a.dirty)
	}
	if !a.loadPath("/host/G.SHEET", pickOpenBook) {
		t.Fatal("valid workbook refused")
	}
	assertSheetSame(t, goodApp.sheet, a.sheet)
	if a.dirty || a.docPath != "/host/G.SHEET" || a.ring.depth() != 0 {
		t.Fatalf("opened document state dirty=%v path=%q depth=%d", a.dirty, a.docPath, a.ring.depth())
	}
}

func TestCSVOpenVersusImport(t *testing.T) {
	const book, csv = "/host/T.SHEET", "/host/OTHER.CSV"
	original := workbookFixture(t)
	enc, _ := encodeWorkbook(original)
	written := map[string][]byte{}
	swapWorkbookSeams(t, map[string]*memoryReadFile{
		book: {data: enc}, csv: {data: []byte("other,2")},
	}, written, 0)
	a := newTestApp(newSheet())
	if !a.loadPath(book, pickOpenBook) {
		t.Fatal("could not open native fixture")
	}
	a.startOpen(pickImportCSV)
	a.pick.Open, a.pick.Result = false, csv
	a.pickDone()
	if a.sheet.raw(refAt(0, 0)) != "other" || a.docPath != book || !a.dirty || a.ring.depth() != 1 || !a.undo() {
		t.Fatal("Import must be one undoable edit to the workbook")
	}
	assertSheetSame(t, original.sheet, a.sheet)
	a.ring.push(undoStep{cells: []cellDiff{{r: refAt(0, 0)}}})
	if !a.loadPath(csv, pickOpenBook) || a.sheet.raw(refAt(0, 0)) != "other" {
		t.Fatal("CSV Open failed")
	}
	a.startSave(false)
	if !a.pick.Open || a.pickWhy != pickSaveBook || a.pick.Input != "" || len(written) != 0 {
		t.Fatalf("Save did not ask for a new workbook: path=%q writes=%d", a.docPath, len(written))
	}
	a.pick.Open, a.pick.Result = false, "cancel"
	a.pickDone()
	if a.docPath != "" || !a.dirty || a.undo() || len(written) != 0 {
		t.Fatal("cancel must leave an unsaved, independent sheet and both files untouched")
	}
}

func TestCSVReadBoundary(t *testing.T) {
	const csv = "/host/LARGE.CSV"
	data := bytes.Repeat([]byte("x"), vi.MaxFileBytes+1)
	for _, tc := range []struct {
		name string
		size int
		fail bool
	}{
		{"exact", vi.MaxFileBytes, false},
		{"oversize", vi.MaxFileBytes + 1, false},
		{"partial", 17, true},
		{"probe", vi.MaxFileBytes, true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			swapWorkbookSeams(t, map[string]*memoryReadFile{csv: {data: data[:tc.size]}}, nil, 0)
			read := wbReadFile
			wbReadFile = func(h uint32, buf []byte) (int, int64) {
				n, rc := read(h, buf[:min(997, len(buf))])
				if n == 0 && tc.fail {
					return 0, -5
				}
				return n, rc
			}
			a := workbookFixture(t)
			a.docPath = "/host/T.SHEET"
			a.ring.push(undoStep{cells: []cellDiff{{r: refAt(0, 0), raw: "4"}}})
			if !tc.fail && tc.size == vi.MaxFileBytes {
				if !a.loadPath(csv, pickOpenBook) || len(a.sheet.raw(refAt(0, 0))) != vi.MaxFileBytes {
					t.Fatal("short chunks did not yield the full at-limit CSV")
				}
				return
			}
			if a.loadPath(csv, pickOpenBook) || a.loadPath(csv, pickImportCSV) {
				t.Fatal("accepted incomplete CSV")
			}
			if a.dirty || a.docPath != "/host/T.SHEET" || a.ring.depth() != 1 {
				t.Fatal("refusal changed document state")
			}
			assertSheetSame(t, workbookFixture(t).sheet, a.sheet)
			if !a.undo() || a.sheet.raw(refAt(0, 0)) != "4" {
				t.Fatal("refusal lost undo history")
			}
		})
	}
}

func TestWorkbookFormulaReportExactRawOrder(t *testing.T) {
	s := newSheet()
	s.setQuiet(refAt(2, 0), "=B1+A1")
	s.setQuiet(refAt(0, 0), "=1+1")
	s.setQuiet(refAt(1, 0), "literal")
	s.recalc()
	if got, want := workbookFormulaReport(s), "n=2 A1='=1+1'->2 C1='=B1+A1'->2"; got != want {
		t.Fatalf("formula report = %q, want %q", got, want)
	}
}

// Save-as conflict handling is explicit: an existing different target first
// opens the overwrite confirm, No publishes nothing, Yes uses the same safe
// publication path. Choosing the document's own path is ordinary save-in-place.
func TestWorkbookSaveAsConflictConfirm(t *testing.T) {
	target := []byte("incumbent")
	files := map[string]*memoryReadFile{"/host/HIT.SHEET": {data: target}}
	written := map[string][]byte{}
	swapWorkbookSeams(t, files, written, 0)
	a := workbookFixture(t)

	a.savePicked("/host/HIT.SHEET")
	if !a.dlg.Open || a.dialogAsk != "overwrite" {
		t.Fatalf("existing target did not raise overwrite confirm: open=%v ask=%q", a.dlg.Open, a.dialogAsk)
	}
	if written["/host/HIT.SHEET"] != nil {
		t.Fatal("target written before confirmation")
	}
	a.dlg.Result = "No"
	a.dlg.Open = false
	a.dialogDone()
	if written["/host/HIT.SHEET"] != nil {
		t.Fatal("No still replaced the incumbent")
	}

	a.savePicked("/host/HIT.SHEET")
	a.dlg.Result = "Yes"
	a.dlg.Open = false
	a.dialogDone()
	enc, _ := encodeWorkbook(a)
	if !bytes.Equal(written["/host/HIT.SHEET"], enc) {
		t.Fatal("Yes did not publish the confirmed workbook")
	}

	a.savePicked("/host/HIT.SHEET")
	if a.dlg.Open {
		t.Fatal("save-in-place asked for an overwrite confirm")
	}
}

// A dirty sheet cannot be replaced by one keystroke: ctrl-o/menu-open first
// asks. No keeps the picker closed; Yes is the explicit discard and opens it.
func TestWorkbookDirtyOpenConfirm(t *testing.T) {
	swapWorkbookSeams(t, map[string]*memoryReadFile{}, map[string][]byte{}, 0)
	a := workbookFixture(t)
	a.setDirty(true)
	a.startOpen(pickOpenBook)
	if a.pick.Open || !a.dlg.Open || a.dialogAsk != "open" {
		t.Fatalf("dirty open state pick=%v dlg=%v ask=%q", a.pick.Open, a.dlg.Open, a.dialogAsk)
	}
	a.dlg.Result = "No"
	a.dlg.Open = false
	a.dialogDone()
	if a.pick.Open {
		t.Fatal("No opened the picker anyway")
	}

	a.startOpen(pickOpenBook)
	a.dlg.Result = "Yes"
	a.dlg.Open = false
	a.dialogDone()
	if !a.pick.Open || a.pick.Kind != 0 || a.pickWhy != pickOpenBook {
		t.Fatalf("Yes did not continue into open picker: open=%v kind=%v why=%v", a.pick.Open, a.pick.Kind, a.pickWhy)
	}
}
