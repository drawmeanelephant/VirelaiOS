package main

// M104h (#2275) composite goldens for the seat rail: paintRail's whole
// strip on a draw.BytesCanvas — the §2.3.6 focused cell (Selection fill +
// 3px Accent marker), the idle and hovered cells, the Warning frozen
// badge, and the close glyph in both faces: the VirelaiChrome PUA
// window-close on the resolved registry, and the bitmap 'x' degrade on a
// missing manifest (§3.4). The strip alone is the surface — the rail is
// the seat's design-language chrome.

import (
	"fmt"
	"os"
	"path/filepath"
	"testing"

	"virelai/testutil/golden"
	"virelai/theme"
	"virelai/ttf"
	"virelai/vi"
)

// A diff is never auto-accepted. GOTABWM_UPDATE_GOLDEN=1 explicitly
// regenerates the pinned images for review — the draw/golden_test.go idiom.
func checkSeatGolden(t *testing.T, name string, scan []byte, w, h int) {
	golden.CheckPixels(t, "GOTABWM_UPDATE_GOLDEN", name, asUint32(scan), w, h)
}

// seatRegistryFromRepo builds the registry the guest builds — the staged
// FONTS.TXT parsed verbatim, faces loaded lazily from the same TTFs the
// share copies — so the pinned rail is the fonted seat, not a mock.
func seatRegistryFromRepo(t *testing.T) *ttf.Registry {
	t.Helper()
	data, err := os.ReadFile("../../../image/fonts/fonts.txt")
	if err != nil {
		t.Fatal(err)
	}
	specs, err := ttf.ParseManifest(data)
	if err != nil {
		t.Fatal(err)
	}
	// The share's 8.3 names -> the repo files session.sh copies them from.
	repo := map[string]string{
		"INTER.TTF":    "Inter-Regular.ttf",
		"INTERB.TTF":   "Inter-Bold.ttf",
		"INTERI.TTF":   "Inter-Italic.ttf",
		"INTERBI.TTF":  "Inter-BoldItalic.ttf",
		"FIRACODE.TTF": "FiraCode-Regular.ttf",
		"NOTOSERF.TTF": "NotoSerif-Regular.ttf",
		"CHROME.TTF":   "VirelaiChrome-Regular.ttf",
		"NOTOCJK.TTF":  "NotoSansJP-Regular.ttf",
	}
	return ttf.NewRegistry(specs, func(file string) (*ttf.Face, error) {
		name, ok := repo[file]
		if !ok {
			return nil, fmt.Errorf("no repo font for share file %s", file)
		}
		b, err := os.ReadFile(filepath.Join("../../../image/fonts", name))
		if err != nil {
			return nil, err
		}
		return ttf.Parse(b)
	})
}

// stubSeatRegistry points the seat's font resolution at reg (nil = the
// missing-manifest degrade) for one test and restores both the loader and
// the resolved-face cache.
func stubSeatRegistry(t *testing.T, reg *ttf.Registry) {
	t.Helper()
	orig, saved := loadSeatRegistry, seatFonts
	loadSeatRegistry = func() (*ttf.Registry, string) {
		if reg == nil {
			return nil, "manifest=missing"
		}
		return reg, "manifest=ok faces=9 (test)"
	}
	seatFonts.tried, seatFonts.ui, seatFonts.glyph = false, nil, nil
	t.Cleanup(func() {
		loadSeatRegistry = orig
		seatFonts = saved
	})
}

// goldenStrip is one strip carrying every rail state: cell 0 hovered,
// cell 1 focused (Selection + the Accent marker), cell 2 frozen (Warning
// badge), cell 3's close zone under the pointer (Danger tint).
func goldenStrip(t *testing.T) *TabStrip {
	t.Helper()
	var strip TabStrip
	for i, title := range []string{"Calc", "Edit", "Term", "Files"} {
		if !strip.OpenTab(uint32(10+i), title) {
			t.Fatalf("OpenTab %q", title)
		}
	}
	if !strip.FocusTab(11) {
		t.Fatal("FocusTab")
	}
	if !strip.Freeze(12) {
		t.Fatal("Freeze")
	}
	return &strip
}

func paintGoldenRail(t *testing.T, strip *TabStrip, hover, closeHover int) []byte {
	t.Helper()
	scan := make([]byte, vi.ScanoutWidth*RailHeight*4)
	if paintRail(scan, vi.ScanoutWidth, vi.ScanoutHeight, RailHeight, strip, hover, closeHover) == 0 {
		t.Fatal("paintRail wrote nothing")
	}
	return scan
}

func TestRailCompositeGolden(t *testing.T) {
	resetSeatForTest(t)
	tok := theme.Current
	theme.Current = theme.Dark
	t.Cleanup(func() { theme.Current = tok })

	stubSeatRegistry(t, seatRegistryFromRepo(t))
	scan := paintGoldenRail(t, goldenStrip(t), 0, 3)
	checkSeatGolden(t, "seat-rail", scan, vi.ScanoutWidth, RailHeight)
}

// The §3.4 degrade on the same strip: no manifest, so the close control
// falls back to the bitmap 'x' — still a full-canvas rail, pinned so the
// fallback path can't silently drift from the fonted one's geometry.
func TestRailCompositeGoldenDegrade(t *testing.T) {
	resetSeatForTest(t)
	tok := theme.Current
	theme.Current = theme.Dark
	t.Cleanup(func() { theme.Current = tok })

	stubSeatRegistry(t, nil)
	scan := paintGoldenRail(t, goldenStrip(t), 0, 3)
	checkSeatGolden(t, "seat-rail-degrade", scan, vi.ScanoutWidth, RailHeight)
}

// withSpaces pins the space table for one golden paint: resetSpaces gives
// the default "1".."4" names, then the caller's counts land, and cleanup
// puts the single-space table back for the next test.
func withSpaces(t *testing.T, n, cur int) {
	t.Helper()
	savedSpaces, savedN, savedCur := spaces, spaceN, spaceCur
	resetSpaces()
	spaceN, spaceCur = n, cur
	t.Cleanup(func() { spaces, spaceN, spaceCur = savedSpaces, savedN, savedCur })
}

// M151b (#2913): the space switcher on the same composite strip — one
// pill per live space at the rail's right edge, the current space on the
// Accent plate, dormant spaces recessed in the trough's Bg fill. Two
// spaces is the smallest switcher; the single-space seat-rail golden
// above stays byte-identical (spaceN==1 paints no pills).
func TestRailCompositeGoldenSpaces2(t *testing.T) {
	resetSeatForTest(t)
	tok := theme.Current
	theme.Current = theme.Dark
	t.Cleanup(func() { theme.Current = tok })

	withSpaces(t, 2, 0)
	stubSeatRegistry(t, seatRegistryFromRepo(t))
	scan := paintGoldenRail(t, goldenStrip(t), -1, -1)
	checkSeatGolden(t, "seat-rail-spaces2", scan, vi.ScanoutWidth, RailHeight)
}

// The full MaxSpaces strip, with the highlight on a middle pill so the
// golden proves the current-space treatment is positional, not an edge
// case.
func TestRailCompositeGoldenSpaces4(t *testing.T) {
	resetSeatForTest(t)
	tok := theme.Current
	theme.Current = theme.Dark
	t.Cleanup(func() { theme.Current = tok })

	withSpaces(t, 4, 2)
	stubSeatRegistry(t, seatRegistryFromRepo(t))
	scan := paintGoldenRail(t, goldenStrip(t), -1, -1)
	checkSeatGolden(t, "seat-rail-spaces4", scan, vi.ScanoutWidth, RailHeight)
}

// The §3.4 degrade twin: no manifest, so the pills' names and geometry
// come from the 8px bitmap face — the same measurements the class-B
// gate's seeded share (no FONTS.TXT) drives the --pointer-virtio click
// from.
func TestRailCompositeGoldenSpaces4Degrade(t *testing.T) {
	resetSeatForTest(t)
	tok := theme.Current
	theme.Current = theme.Dark
	t.Cleanup(func() { theme.Current = tok })

	withSpaces(t, 4, 2)
	stubSeatRegistry(t, nil)
	scan := paintGoldenRail(t, goldenStrip(t), -1, -1)
	checkSeatGolden(t, "seat-rail-spaces4-degrade", scan, vi.ScanoutWidth, RailHeight)
}
