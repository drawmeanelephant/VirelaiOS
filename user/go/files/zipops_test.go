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
		out = append(out, vi.DirItem{Name: rest, IsDir: kind == zipKindDir, Kind: uint32(kind)})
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
		{"LINK", vzip.RefuseSymlink},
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
