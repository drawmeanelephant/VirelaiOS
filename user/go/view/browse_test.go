package main

import (
	"strings"
	"testing"

	"virelai/tabapp"
	"virelai/vi"
	"virelai/webrender"
)

func TestImageSiblingNameAdmitsViewableExtensions(t *testing.T) {
	for _, name := range []string{
		"A.QOI", "b.png", "C.JPG", "d.jpeg", "E.GIF", "f.svg",
		"clip.mov", "clip.mp4", "clip.m4v",
	} {
		if !imageSiblingName(name) {
			t.Errorf("imageSiblingName(%q) = false", name)
		}
	}
	for _, name := range []string{"README.TXT", "no-extension", ".hidden", "x.", "dir"} {
		if imageSiblingName(name) {
			t.Errorf("imageSiblingName(%q) = true", name)
		}
	}
}

func TestPlanSiblingsStableOrderAndNamedExclusions(t *testing.T) {
	plan := planSiblings([]siblingEntry{
		{Name: "b.PNG"},
		{Name: "NOTES.TXT"},
		{Name: "SUB", IsDir: true},
		{Name: "B.JPG"},
		{Name: "bad/name.PNG"},
		{Name: "a.QOI"},
		{Name: "A.JPG"},
	}, "b.PNG")
	want := []string{"A.JPG", "a.QOI", "B.JPG", "b.PNG"}
	if strings.Join(plan.Names, ",") != strings.Join(want, ",") {
		t.Fatalf("sibling order = %v, want %v", plan.Names, want)
	}
	if plan.Index != 3 {
		t.Fatalf("current index = %d, want 3", plan.Index)
	}
	if len(plan.Exclusions) != 2 {
		t.Fatalf("exclusions = %+v, want malformed + non-image", plan.Exclusions)
	}
	byName := map[string]string{}
	for _, x := range plan.Exclusions {
		byName[x.Name] = x.Reason
	}
	if byName["NOTES.TXT"] != "non-image" || byName["bad/name.PNG"] != "malformed" {
		t.Fatalf("exclusion reasons = %+v", plan.Exclusions)
	}
	for _, x := range plan.Exclusions {
		if x.Name == "SUB" {
			t.Fatal("directories are not non-image files and must not noise the account")
		}
	}
}

func TestSiblingOrderCaseFoldTieIsDeterministic(t *testing.T) {
	if !siblingOrderLess("A.PNG", "a.PNG") {
		t.Fatal("the byte-wise tie-break must order uppercase before lowercase")
	}
	if siblingOrderLess("b.PNG", "A.PNG") {
		t.Fatal("the case-folded primary order lost to the tie-break")
	}
}

func TestStepSiblingIndexWrapsExplicitly(t *testing.T) {
	for _, c := range []struct {
		cur, dir, n, want int
		wrapped           bool
	}{
		{0, 1, 3, 1, false},
		{2, 1, 3, 0, true},
		{0, -1, 3, 2, true},
		{2, -1, 3, 1, false},
		{0, 1, 1, 0, true},
	} {
		got, wrapped := stepSiblingIndex(c.cur, c.dir, c.n)
		if got != c.want || wrapped != c.wrapped {
			t.Errorf("stepSiblingIndex(%d,%d,%d) = (%d,%v), want (%d,%v)",
				c.cur, c.dir, c.n, got, wrapped, c.want, c.wrapped)
		}
	}
}

func TestJoinPathAndListDirCanon(t *testing.T) {
	if got := joinPath("/host/BRWS", "A.PNG"); got != "/host/BRWS/A.PNG" {
		t.Fatalf("joinPath nested = %q", got)
	}
	if got := joinPath("/host", "A.PNG"); got != "/host/A.PNG" {
		t.Fatalf("joinPath root = %q", got)
	}
	if got := listDirCanon("/host"); got != "/" {
		t.Fatalf("listDirCanon(/host) = %q", got)
	}
	if got := listDirCanon("/host/BRWS"); got != "/BRWS" {
		t.Fatalf("listDirCanon(/host/BRWS) = %q", got)
	}
}

func TestExclusionAccountNamesThenBounds(t *testing.T) {
	xs := []siblingExclusion{{Name: "A.TXT", Reason: "non-image"}}
	if got := exclusionAccount(xs); got != "A.TXT(non-image)" {
		t.Fatalf("one exclusion = %q", got)
	}
	xs = append(xs,
		siblingExclusion{Name: "B.TXT", Reason: "non-image"},
		siblingExclusion{Name: "C.TXT", Reason: "non-image"},
		siblingExclusion{Name: "D.TXT", Reason: "non-image"},
	)
	if got := exclusionAccount(xs); !strings.Contains(got, "+1") || !strings.Contains(got, "C.TXT(non-image)") {
		t.Fatalf("bounded account = %q", got)
	}
}

func TestFitSizePreservesAspectInsideViewport(t *testing.T) {
	if got := fitSize(160, 120, 328, 236); got != (winSize{314, 236}) {
		t.Fatalf("fitSize fixture viewport = %+v, want 314x236", got)
	}
	if got := fitSize(160, 120, 300, 300); got != (winSize{300, 225}) {
		t.Fatalf("fitSize wide viewport = %+v, want 300x225", got)
	}
	if got := fitSize(120, 160, 236, 328); got != (winSize{236, 314}) {
		t.Fatalf("fitSize portrait = %+v, want 236x314", got)
	}
	if got := fitSize(0, 120, 300, 300); got != (winSize{}) {
		t.Fatalf("fitSize zero image = %+v, want empty", got)
	}
}

func TestComposeTitleModeNamesFitInsteadOfAPercent(t *testing.T) {
	got := composeTitleMode("A.PNG", 160, 120, fmtPNG, 100, true)
	if got != "A.PNG 160x120 PNG fit" {
		t.Fatalf("fit title = %q", got)
	}
	if got := composeTitleMode("A.PNG", 160, 120, fmtPNG, 150, false); !strings.HasSuffix(got, "150%") {
		t.Fatalf("numeric title = %q", got)
	}
}

func installSiblingReadFixture(t *testing.T) {
	t.Helper()
	old := readImageFile
	files := map[string][]byte{
		"/host/BRWS/01.PNG":    readFixture(t, pngFixture),
		"/host/BRWS/02.QOI":    readFixture(t, qoiFixture),
		"/host/BRWS/03.JPG":    readFixture(t, jpegFixture),
		"/host/BRWS/04BAD.PNG": []byte("these bytes are not a png"),
	}
	readImageFile = func(path string) ([]byte, loadState) {
		if data, ok := files[path]; ok {
			return append([]byte(nil), data...), loadOkay
		}
		return nil, loadFailedOpen
	}
	t.Cleanup(func() { readImageFile = old })
}

func TestSiblingNavigationSkipsMalformedAndWraps(t *testing.T) {
	installSiblingReadFixture(t)
	a := &app{
		ta:           &tabapp.TabApp{W: 328, H: 264},
		siblingDir:   "/host/BRWS",
		siblingNames: []string{"01.PNG", "02.QOI", "03.JPG", "04BAD.PNG"},
		siblingIdx:   1,
		zoomIdx:      zoomDefaultIdx,
	}
	res := loadImageFile("/host/BRWS/02.QOI")
	a.adoptLoad("/host/BRWS/02.QOI", res)
	if a.st != loadOkay || a.name != "02.QOI" {
		t.Fatalf("initial load = st=%v name=%q", a.st, a.name)
	}
	a.ox, a.oy = 9, 7
	a.zoomIdx = zoomDefaultIdx + 1
	if !a.stepSibling(1) || a.name != "03.JPG" || a.siblingIdx != 2 {
		t.Fatalf("next did not land on 03.JPG: name=%q idx=%d", a.name, a.siblingIdx)
	}
	if a.ox != 0 || a.oy != 0 || a.zoomIdx != zoomDefaultIdx+1 {
		t.Fatalf("sibling navigation must reset pan but keep the zoom rung: ox=%d oy=%d zoomIdx=%d", a.ox, a.oy, a.zoomIdx)
	}
	if !a.stepSibling(1) || a.name != "01.PNG" || a.siblingIdx != 0 {
		t.Fatalf("next past malformed did not wrap to 01.PNG: name=%q idx=%d", a.name, a.siblingIdx)
	}
	if len(a.siblingNames) != 3 {
		t.Fatalf("malformed candidate was not excluded: %v", a.siblingNames)
	}
	for _, name := range a.siblingNames {
		if name == "04BAD.PNG" {
			t.Fatalf("malformed candidate still browsable: %v", a.siblingNames)
		}
	}
	if !a.stepSibling(-1) || a.name != "03.JPG" || a.siblingIdx != 2 {
		t.Fatalf("previous from first did not wrap to 03.JPG: name=%q idx=%d", a.name, a.siblingIdx)
	}
}

func TestLoadSiblingsUsesPagedListingAndPlansCurrent(t *testing.T) {
	old := siblingListDir
	siblingListDir = func(dir string) ([]vi.DirItem, error) {
		if dir != "/BRWS" {
			t.Fatalf("ListDirAt dir = %q, want canonical /BRWS", dir)
		}
		return []vi.DirItem{
			{Name: "02.QOI"}, {Name: "NOTES.TXT"}, {Name: "01.PNG"}, {Name: "SUB", IsDir: true},
		}, nil
	}
	t.Cleanup(func() { siblingListDir = old })
	a := &app{}
	a.loadSiblings("/host/BRWS/02.QOI")
	if strings.Join(a.siblingNames, ",") != "01.PNG,02.QOI" || a.siblingIdx != 1 {
		t.Fatalf("siblings = %v idx=%d", a.siblingNames, a.siblingIdx)
	}
}

func TestFitToggleAndNumericZoomAreDistinctModes(t *testing.T) {
	a := &app{
		ta:      &tabapp.TabApp{W: 328, H: 264},
		img:     &webrender.Image{Width: 160, Height: 120, Pix: make([]uint32, 160*120)},
		iw:      160,
		ih:      120,
		zoomIdx: zoomDefaultIdx,
		st:      loadOkay,
	}
	if !a.toggleFit() || !a.fit {
		t.Fatal("f must enter fit mode")
	}
	if got := a.displaySize(); got != (winSize{314, 236}) {
		t.Fatalf("fit display size = %+v, want 314x236", got)
	}
	a.ta.W, a.ta.H = 1280, 720
	if got := a.displaySize(); got != (winSize{922, 692}) {
		t.Fatalf("fit must re-derive after resize: got %+v, want 922x692", got)
	}
	a.ta.W, a.ta.H = 328, 264
	if !a.applyZoom(zoomIn) || a.fit || a.zoomIdx != zoomDefaultIdx+1 {
		t.Fatalf("numeric zoom must leave fit: fit=%v zoomIdx=%d", a.fit, a.zoomIdx)
	}
	if got := a.displaySize(); got != displayedSize(160, 120, 150) {
		t.Fatalf("numeric display size = %+v", got)
	}
}

func TestRevealInFilesHandsContainingFolderToGOFILES(t *testing.T) {
	old := revealExec
	var bin, dir string
	revealExec = func(name string, args ...string) (int64, error) {
		bin = name
		if len(args) == 1 {
			dir = args[0]
		}
		return 42, nil
	}
	t.Cleanup(func() { revealExec = old })
	a := &app{path: "/host/BRWS/02.QOI", name: "02.QOI"}
	a.revealInFiles()
	if bin != "GOFILES.ELF" || dir != "/host/BRWS" {
		t.Fatalf("reveal exec = %q %q, want GOFILES.ELF /host/BRWS", bin, dir)
	}
}
