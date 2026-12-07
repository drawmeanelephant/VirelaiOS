package main

import (
	"bytes"
	"strings"
	"testing"
	"unsafe"

	"virelai/rss/keys"
	"virelai/vi"
	vzip "virelai/zip"
)

func zipFixture(t *testing.T) []byte {
	t.Helper()
	b, r := vzip.Build([]vzip.Input{
		{Name: "DEEP/EMPTY/", Dir: true},
		{Name: "DEEP/INNER.TXT", Data: []byte("zip-inner\n")},
		{Name: "ROOT.TXT", Data: []byte("zip-root\n")},
	})
	if r != "" {
		t.Fatalf("zip fixture build: %s", r)
	}
	return b
}

func TestZipOpenBrowseQuickLookAndLeave(t *testing.T) {
	fix := zipFixture(t)
	tarBacker(t, map[string][]byte{"/host/FM/SAMPLE.ZIP": fix})
	m := testModel(entry("SAMPLE.ZIP", false))
	m.handleKey(keys.Event{Key: keys.KeyEnter})
	got := pendingJoined(&m)
	for _, want := range []string{
		"gofiles: zip open SAMPLE.ZIP entries=3 bytes=",
		"gofiles: list /host/FM/SAMPLE.ZIP/ n=2",
		"gofiles: entry DEEP dir",
		"gofiles: entry ROOT.TXT file",
	} {
		if !strings.Contains(got, want) {
			t.Fatalf("missing %q in markers:\n%s", want, got)
		}
	}
	m.handleKey(keys.Event{Key: keys.KeyEnter}) // descend DEEP
	m.handleKey(keys.Event{Key: keys.KeyDown})
	m.openQuickLook()
	frame := pendingJoined(&m)
	if !strings.Contains(frame, "gofiles: quicklook INNER.TXT kind=text lines=1") {
		t.Fatalf("zip member QuickLook missing: %q", frame)
	}
	m.closeQuickLook()
	m.handleKey(keys.Event{Key: keys.KeyBackspace}) // archive root
	m.handleKey(keys.Event{Key: keys.KeyBackspace}) // real listing
	if m.tar != nil || m.path != "/host/FM" {
		t.Fatalf("leave zip: tar=%v path=%q", m.tar != nil, m.path)
	}
	if !strings.Contains(pendingJoined(&m), "gofiles: zip close SAMPLE.ZIP") {
		t.Fatal("zip close marker missing")
	}
}

func TestZipHostileBrowseRefusal(t *testing.T) {
	bad := append([]byte(nil), zipFixture(t)...)
	bad = append(bad, 0) // trailing byte after the exact EOCD
	tarBacker(t, map[string][]byte{"/host/FM/BAD.ZIP": bad})
	m := testModel(entry("BAD.ZIP", false))
	m.handleKey(keys.Event{Key: keys.KeyEnter})
	got := pendingJoined(&m)
	if !strings.Contains(got, "gofiles: zip refused BAD.ZIP trailing_data") {
		t.Fatalf("hostile zip refusal missing: %q", got)
	}
	if m.tar != nil {
		t.Fatal("a refused zip opened the virtual browser")
	}
}

// zipFakeFS models the pinned backend: pins are references to directory paths
// in the fake tree, creates are exclusive, renames preserve existing targets,
// and every mutation is made through pin ids rather than path strings.
type zipFakeFS struct {
	kinds map[string]int
	bods  map[string][]byte
	pins  map[uint64]string
	fds   map[int64]string
	nextP uint64
	nextF int64
}

func zipJoinFake(base, rel string) string {
	if rel == "" {
		return base
	}
	return strings.TrimSuffix(base, "/") + "/" + rel
}

func withZipFS(t *testing.T, kinds map[string]int) *zipFakeFS {
	t.Helper()
	f := &zipFakeFS{kinds: map[string]int{}, bods: map[string][]byte{}, pins: map[uint64]string{}, fds: map[int64]string{}, nextP: 1, nextF: 100}
	for k, v := range kinds {
		f.kinds[k] = v
	}
	old := zipFS
	zipFS = f
	t.Cleanup(func() { zipFS = old })
	return f
}

func (f *zipFakeFS) stat(root, rel string) (int, int64) {
	k, ok := f.kinds[zipJoinFake(root, rel)]
	if !ok {
		return zipKindAbsent, 0
	}
	// Production slot-79 refuses a symlink during its no-follow walk and the
	// public errno collapses that rejection with access denial to EACCES.
	if k == zipKindSymlink {
		return zipKindOther, -vi.ErrEACCES
	}
	return k, 0
}
func (f *zipFakeFS) pinOpen(path string) (uint64, int64) {
	if f.kinds[path] != zipKindDir {
		return 0, -vi.ErrENOENT
	}
	id := f.nextP
	f.nextP++
	f.pins[id] = path
	return id, 0
}
func (f *zipFakeFS) pinChild(pin uint64, name string) (uint64, int64) {
	p := zipJoinFake(f.pins[pin], name)
	if f.kinds[p] == zipKindSymlink {
		return 0, -vi.ErrEACCES
	}
	if f.kinds[p] != zipKindDir {
		return 0, -vi.ErrENOENT
	}
	id := f.nextP
	f.nextP++
	f.pins[id] = p
	return id, 0
}
func (f *zipFakeFS) pinClose(pin uint64) { delete(f.pins, pin) }
func (f *zipFakeFS) pinMkdir(pin uint64, name string) (uint64, int64) {
	p := zipJoinFake(f.pins[pin], name)
	if _, ok := f.kinds[p]; ok {
		return 0, vi.ErrFileExists
	}
	f.kinds[p] = zipKindDir
	id := f.nextP
	f.nextP++
	f.pins[id] = p
	return id, 0
}
func (f *zipFakeFS) pinCreate(pin uint64, name string) (int64, int64) {
	p := zipJoinFake(f.pins[pin], name)
	if _, ok := f.kinds[p]; ok {
		return -1, vi.ErrFileExists
	}
	f.kinds[p] = zipKindFile
	f.bods[p] = nil
	fd := f.nextF
	f.nextF++
	f.fds[fd] = p
	return fd, 0
}
func (f *zipFakeFS) pinRemove(pin uint64, name string, dir bool) int64 {
	p := zipJoinFake(f.pins[pin], name)
	delete(f.kinds, p)
	delete(f.bods, p)
	return 0
}
func (f *zipFakeFS) pinRename(fromPin uint64, from string, toPin uint64, to string) int64 {
	src := zipJoinFake(f.pins[fromPin], from)
	dst := zipJoinFake(f.pins[toPin], to)
	if _, ok := f.kinds[dst]; ok {
		return vi.ErrFileExists
	}
	f.kinds[dst] = f.kinds[src]
	f.bods[dst] = f.bods[src]
	delete(f.kinds, src)
	delete(f.bods, src)
	return 0
}

func (f *zipFakeFS) list(path string) ([]vi.DirItem, int64) {
	if f.kinds[path] != zipKindDir {
		return nil, -vi.ErrENOENT
	}
	prefix := strings.TrimSuffix(path, "/") + "/"
	var out []vi.DirItem
	for p, kind := range f.kinds {
		if !strings.HasPrefix(p, prefix) {
			continue
		}
		rest := p[len(prefix):]
		if rest == "" || strings.Contains(rest, "/") {
			continue
		}
		// fs_metadata.Snapshot.append rejects one symlink row by failing the
		// whole snapshot; it does not expose a successful symlink row.
		if kind == zipKindSymlink {
			return nil, -vi.ErrEACCES
		}
		wireKind := uint32(3)
		switch kind {
		case zipKindFile:
			wireKind = 0
		case zipKindDir:
			wireKind = 1
		case zipKindSymlink:
			wireKind = 2
		}
		out = append(out, vi.DirItem{Name: rest, IsDir: kind == zipKindDir, Kind: wireKind})
	}
	return out, 0
}

func (f *zipFakeFS) writeAll(fd int64, body []byte) int64 {
	p := f.fds[fd]
	f.bods[p] = append([]byte(nil), body...)
	return 0
}
func (f *zipFakeFS) syncClose(fd int64) int64 {
	delete(f.fds, fd)
	return 0
}

func TestZipExtractPublishesContainedTree(t *testing.T) {
	za, r := vzip.Parse(zipFixture(t))
	if r != "" {
		t.Fatal(r)
	}
	f := withZipFS(t, map[string]int{"/host/FM/SAMPLE": zipKindDir})
	n, refuse := extractZipArchive(za, "/host/FM/SAMPLE")
	if refuse != "" || n != 2 {
		t.Fatalf("extract n=%d refuse=%q", n, refuse)
	}
	if string(f.bods["/host/FM/SAMPLE/ROOT.TXT"]) != "zip-root\n" ||
		string(f.bods["/host/FM/SAMPLE/DEEP/INNER.TXT"]) != "zip-inner\n" {
		t.Fatalf("published bodies wrong: %#v", f.bods)
	}
	if f.kinds["/host/FM/SAMPLE/DEEP"] != zipKindDir {
		t.Fatalf("directory missing: %#v", f.kinds)
	}
	if len(f.pins) != 0 || len(f.fds) != 0 {
		t.Fatalf("extraction leaked pins/fds: pins=%v fds=%v", f.pins, f.fds)
	}
}

func TestZipExtractExistingFileIsConflictBeforeWrite(t *testing.T) {
	za, _ := vzip.Parse(zipFixture(t))
	f := withZipFS(t, map[string]int{
		"/host/FM/SAMPLE":          zipKindDir,
		"/host/FM/SAMPLE/ROOT.TXT": zipKindFile,
	})
	n, refuse := extractZipArchive(za, "/host/FM/SAMPLE")
	if refuse != vzip.RefuseTargetExists || n != 0 {
		t.Fatalf("extract conflict n=%d refuse=%q", n, refuse)
	}
	if len(f.bods) != 0 {
		t.Fatalf("a conflict still staged or published: %#v", f.bods)
	}
}

func TestZipCreateFromMarksDeterministic(t *testing.T) {
	f := withZipFS(t, map[string]int{"/host/FM": zipKindDir, "/host/FM/A.TXT": zipKindFile, "/host/FM/B.TXT": zipKindFile})
	ordir, ord := carryListDir, zipReadFile
	carryListDir = func(string) ([]vi.DirItem, error) { return nil, nil }
	zipReadFile = func(path string, max int) ([]byte, int64) {
		if strings.HasSuffix(path, "B.TXT") {
			return []byte("bee"), 3
		}
		return []byte("aye"), 3
	}
	t.Cleanup(func() { carryListDir, zipReadFile = ordir, ord })
	m := testModel(entry("A.TXT", false), entry("B.TXT", false))
	m.handleKey(runeKey('m'))
	m.handleKey(runeKey('j'))
	m.handleKey(runeKey('m'))
	m.zipVerb()
	got := pendingJoined(&m)
	if !strings.Contains(got, "gofiles: zip create MARKS.ZIP entries=2 bytes=") {
		t.Fatalf("create marker missing: %q", got)
	}
	blob := f.bods["/host/FM/MARKS.ZIP"]
	za, r := vzip.Parse(blob)
	if r != "" || za.Valid() != "" || len(za.Entries) != 2 {
		t.Fatalf("published archive invalid parse=%q valid=%q entries=%d", r, za.Valid(), len(za.Entries))
	}
}

func TestZipReadWholeCrossesDocumentCeiling(t *testing.T) {
	body := bytes.Repeat([]byte("z"), 300*1024)
	pos := 0
	prev := vi.SetSyscallHookForTest(func(num uintptr, a0, a1, a2, a3 uintptr) int64 {
		switch num {
		case vi.SlotFileOpen:
			return 7
		case vi.SlotFileRead:
			if a0 != 7 {
				return -vi.ErrEINVAL
			}
			out := unsafe.Slice((*byte)(unsafe.Pointer(a1)), int(a2))
			n := copy(out, body[pos:])
			pos += n
			return int64(n)
		case vi.SlotFileClose:
			return 0
		}
		return -vi.ErrENOSYS
	})
	defer vi.SetSyscallHookForTest(prev)
	got, rc := zipReadWhole("/host/FM/BIG.BIN", vzip.MaxEntryBytes+1)
	if rc < 0 || len(got) != len(body) || !bytes.Equal(got, body) {
		t.Fatalf("read whole len=%d rc=%d equal=%v", len(got), rc, bytes.Equal(got, body))
	}
}

func TestZipCreateInputShapeTypesAndDisk(t *testing.T) {
	f := withZipFS(t, map[string]int{
		"/host/FM":            zipKindDir,
		"/host/FM/D":          zipKindDir,
		"/host/FM/D/FILE.TXT": zipKindFile,
		"/host/FM/EMPTY":      zipKindDir,
		"/host/FM/LINK":       zipKindSymlink,
		"/host/FM/FIFO":       zipKindOther,
		"/disk/IN":            zipKindDir,
		"/disk/IN/LEAF.TXT":   zipKindFile,
	})
	_ = f
	old := zipReadFile
	zipReadFile = func(string, int) ([]byte, int64) { return []byte("x"), 0 }
	t.Cleanup(func() { zipReadFile = old })

	var rows []vzip.Input
	if r := zipAppendTree("/host/FM", "D", true, &rows, 1); r != "" {
		t.Fatalf("non-empty dir walk: %s", r)
	}
	if len(rows) != 1 || rows[0].Name != "D/FILE.TXT" || rows[0].Dir {
		t.Fatalf("non-empty directory was explicit or file missing: %#v", rows)
	}
	rows = nil
	if r := zipAppendTree("/host/FM", "EMPTY", true, &rows, 1); r != "" {
		t.Fatalf("empty dir walk: %s", r)
	}
	if len(rows) != 1 || rows[0].Name != "EMPTY/" || !rows[0].Dir {
		t.Fatalf("empty directory row missing: %#v", rows)
	}
	rows = nil
	if r := zipAppendTree("/disk", "IN", true, &rows, 1); r != "" {
		t.Fatalf("/disk recursive input refused: %s", r)
	}
	if len(rows) != 1 || rows[0].Name != "IN/LEAF.TXT" {
		t.Fatalf("/disk rows wrong: %#v", rows)
	}
	for _, tc := range []struct{ name, want string }{
		{"LINK", vzip.RefuseUnsupportedEntry},
		{"FIFO", vzip.RefuseDevice},
	} {
		rows = nil
		if r := zipAppendTree("/host/FM", tc.name, false, &rows, 1); r != tc.want {
			t.Fatalf("%s refusal %q want %q", tc.name, r, tc.want)
		}
	}
}

func TestZipExtractVolumeRootAndVLFSDepth(t *testing.T) {
	za, r := vzip.Parse(zipFixture(t))
	if r != "" {
		t.Fatal(r)
	}
	f := withZipFS(t, map[string]int{"/host": zipKindDir})
	if n, refuse := extractZipArchive(za, "/host"); refuse != "" || n != 2 {
		t.Fatalf("/host root extraction n=%d refuse=%q", n, refuse)
	}
	if len(f.pins) != 0 {
		t.Fatalf("root extraction leaked pins: %v", f.pins)
	}
	deep := []vzip.Input{{Name: "1/2/3/4/5/6/7.TXT", Data: []byte("x")}}
	blob, br := vzip.Build(deep)
	if br != "" {
		t.Fatal(br)
	}
	da, _ := vzip.Parse(blob)
	withZipFS(t, map[string]int{"/disk": zipKindDir, "/disk/A": zipKindDir, "/disk/A/B": zipKindDir})
	if _, refuse := extractZipArchive(da, "/disk/A/B"); refuse != vzip.RefuseTargetInvalid {
		t.Fatalf("VLFS depth overbound refusal %q", refuse)
	}
}

func TestZipCreateEntrySizeBoundaryUsesWholeInput(t *testing.T) {
	withZipFS(t, map[string]int{"/host/FM": zipKindDir, "/host/FM/BIG.BIN": zipKindFile})
	old := zipReadFile
	t.Cleanup(func() { zipReadFile = old })
	in := bytes.Repeat([]byte("q"), 300*1024)
	zipReadFile = func(string, int) ([]byte, int64) { return append([]byte(nil), in...), 0 }
	var rows []vzip.Input
	if r := zipAppendTree("/host/FM", "BIG.BIN", false, &rows, 1); r != "" {
		t.Fatalf("300 KiB input refused: %s", r)
	}
	if len(rows) != 1 || len(rows[0].Data) != len(in) || !bytes.Equal(rows[0].Data, in) {
		t.Fatalf("300 KiB input not whole: rows=%d len=%d", len(rows), len(rows[0].Data))
	}
	zipReadFile = func(string, int) ([]byte, int64) {
		return make([]byte, vzip.MaxEntryBytes+1), 0
	}
	rows = nil
	if r := zipAppendTree("/host/FM", "BIG.BIN", false, &rows, 1); r != vzip.RefuseEntryTooLarge {
		t.Fatalf("over-2MiB refusal %q", r)
	}
}

func TestZipExtractPreflightSeesCaseAlias(t *testing.T) {
	za, r := vzip.Parse(zipFixture(t))
	if r != "" {
		t.Fatal(r)
	}
	f := withZipFS(t, map[string]int{
		"/host/FM/SAMPLE":          zipKindDir,
		"/host/FM/SAMPLE/root.txt": zipKindFile,
	})
	if _, refuse := extractZipArchive(za, "/host/FM/SAMPLE"); refuse != vzip.RefuseTargetExists {
		t.Fatalf("case-alias conflict refusal %q", refuse)
	}
	if len(f.bods) != 0 {
		t.Fatalf("alias conflict still wrote: %#v", f.bods)
	}
}

func TestZipCreateNestedSymlinkUsesProductionSnapshotShape(t *testing.T) {
	withZipFS(t, map[string]int{
		"/host/FM":          zipKindDir,
		"/host/FM/D":        zipKindDir,
		"/host/FM/D/LINK":   zipKindSymlink,
		"/host/FM/D/OK.TXT": zipKindFile,
	})
	var rows []vzip.Input
	if r := zipAppendTree("/host/FM", "D", true, &rows, 1); r != vzip.RefuseUnsupportedEntry {
		t.Fatalf("nested symlink refusal %q", r)
	}
	if len(rows) != 0 {
		t.Fatalf("nested refusal still collected rows: %#v", rows)
	}
}

func TestZipPublishExistingOutputPreflightsBeforeStaging(t *testing.T) {
	f := withZipFS(t, map[string]int{
		"/host/FM":           zipKindDir,
		"/host/FM/MARKS.ZIP": zipKindFile,
	})
	if r := publishZipOutput("/host/FM", "MARKS.ZIP", []byte("zip")); r != vzip.RefuseTargetExists {
		t.Fatalf("existing output refusal %q", r)
	}
	for p := range f.kinds {
		if strings.Contains(p, ".zipout-") {
			t.Fatalf("static output conflict staged %q", p)
		}
	}
}

type zipRaceExistsFS struct{ *zipFakeFS }

func (f zipRaceExistsFS) stat(root, rel string) (int, int64) {
	if rel == "MARKS.ZIP" {
		return zipKindAbsent, 0
	}
	return f.zipFakeFS.stat(root, rel)
}

func TestZipPublishLateOutputConflictRemovesStage(t *testing.T) {
	base := withZipFS(t, map[string]int{
		"/host/FM":           zipKindDir,
		"/host/FM/MARKS.ZIP": zipKindFile,
	})
	old := zipFS
	zipFS = zipRaceExistsFS{base}
	t.Cleanup(func() { zipFS = old })
	if r := publishZipOutput("/host/FM", "MARKS.ZIP", []byte("zip")); r != vzip.RefuseTargetExists {
		t.Fatalf("late output refusal %q", r)
	}
	for p := range base.kinds {
		if strings.Contains(p, ".zipout-") {
			t.Fatalf("rename conflict stranded stage %q", p)
		}
	}
}

type zipFutureSymlinkFS struct{ *zipFakeFS }

func (f zipFutureSymlinkFS) stat(root, rel string) (int, int64) {
	if rel == "LINK.TXT" {
		return zipKindSymlink, 0
	}
	return f.zipFakeFS.stat(root, rel)
}

func TestZipExtractPreflightCoversSuccessfulSymlinkKind(t *testing.T) {
	blob, br := vzip.Build([]vzip.Input{{Name: "LINK.TXT", Data: []byte("x")}, {Name: "A.TXT", Data: []byte("a")}})
	if br != "" {
		t.Fatal(br)
	}
	za, r := vzip.Parse(blob)
	if r != "" {
		t.Fatal(r)
	}
	base := withZipFS(t, map[string]int{"/host/FM/SAMPLE": zipKindDir, "/host/FM/SAMPLE/LINK.TXT": zipKindSymlink})
	old := zipFS
	zipFS = zipFutureSymlinkFS{base}
	t.Cleanup(func() { zipFS = old })
	if _, refuse := extractZipArchive(za, "/host/FM/SAMPLE"); refuse != vzip.RefuseTargetInvalid {
		t.Fatalf("successful symlink kind preflight refusal %q", refuse)
	}
	if len(base.bods) != 0 {
		t.Fatalf("preflight hole published a file first: %#v", base.bods)
	}
}

func patchZipCentralSymlink(t *testing.T, blob []byte) []byte {
	t.Helper()
	cdoff := int(binaryLE32(blob[len(blob)-6:]))
	blob[cdoff+38] = 0x00
	blob[cdoff+39] = 0x00
	blob[cdoff+40] = 0xed
	blob[cdoff+41] = 0xa1
	return blob
}

func binaryLE32(b []byte) uint32 {
	return uint32(b[0]) | uint32(b[1])<<8 | uint32(b[2])<<16 | uint32(b[3])<<24
}

func TestZipBrowseRowRendersRefusalReason(t *testing.T) {
	blob, br := vzip.Build([]vzip.Input{{Name: "LINK", Data: []byte("target")}})
	if br != "" {
		t.Fatal(br)
	}
	patchZipCentralSymlink(t, blob)
	tarBacker(t, map[string][]byte{"/host/FM/LINKS.ZIP": blob})
	m := testModel(entry("LINKS.ZIP", false))
	m.handleKey(keys.Event{Key: keys.KeyEnter})
	frame := m.render()
	if !strings.Contains(frame, "LINK (symlink_entry)") {
		t.Fatalf("zip row does not render its refusal reason:\n%s", frame)
	}
	if strings.Contains(frame, "LINK (refused)") || strings.Contains(frame, "LINK ->") {
		t.Fatalf("zip refusal was flattened into a generic/link row:\n%s", frame)
	}
}

func TestZipBrowseImpliedDirectoryDoesNotInheritMemberRefusal(t *testing.T) {
	blob, br := vzip.Build([]vzip.Input{{Name: "D/LINK", Data: []byte("target")}})
	if br != "" {
		t.Fatal(br)
	}
	patchZipCentralSymlink(t, blob)
	tarBacker(t, map[string][]byte{"/host/FM/NESTED.ZIP": blob})
	m := testModel(entry("NESTED.ZIP", false))
	m.handleKey(keys.Event{Key: keys.KeyEnter})
	frame := m.render()
	if strings.Contains(frame, "D (symlink_entry)") {
		t.Fatalf("implied directory inherited member refusal:\n%s", frame)
	}
	m.handleKey(keys.Event{Key: keys.KeyEnter})
	frame = m.render()
	if !strings.Contains(frame, "LINK (symlink_entry)") {
		t.Fatalf("exact member row lost refusal reason:\n%s", frame)
	}
}
