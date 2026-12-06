package main

import (
	"strings"
	"testing"

	"virelai/rss/keys"
	"virelai/vi"
	vzip "virelai/zip"
)

func zipFixture(t *testing.T) []byte {
	t.Helper()
	b, r := vzip.Build([]vzip.Input{
		{Name: "DEEP/", Dir: true},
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
func (f *zipFakeFS) pinMkdir(pin uint64, name string) int64 {
	p := zipJoinFake(f.pins[pin], name)
	if _, ok := f.kinds[p]; ok {
		return vi.ErrFileExists
	}
	f.kinds[p] = zipKindDir
	return 0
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
	f := withZipFS(t, map[string]int{"/host/FM": zipKindDir})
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
