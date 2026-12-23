// bench_test.go — M245a (#4274): host CPU benchmarks for the seat's paint
// path and accessibility-outline seam. Fixture setup and resets sit outside
// the timer; each case restores the seat globals through the same reset
// helper every host test uses. The host present call fails (the host has no
// WmctlRequestPresent), so these numbers cover composition, not VZ
// scanout or presentation latency.
package main

import (
	"testing"

	"virelai/vi"
)

const benchScanBytes = vi.ScanoutWidth * vi.ScanoutHeight * 4

func benchReset(b *testing.B) {
	b.Helper()
	captureSeatDefaults()
	applySeatReset()
	b.Cleanup(applySeatReset)
}

func benchNewScan() []byte {
	return make([]byte, benchScanBytes)
}

// benchTabs opens n live tabs (ids 4..3+n) and focuses the first.
func benchTabs(n int) {
	openNTabs(&tabs, n)
	tabs.FocusTab(4)
}

// benchSplitEight builds a depth-3 balanced tree holding 8 panes from 8
// opened tabs and leaves focus on a placed leaf. It fails the benchmark if
// the tree does not reach 8 leaves, so a fixture that silently stops
// splitting cannot report a cheaper case.
func benchSplitEight(b *testing.B) {
	b.Helper()
	openNTabs(&tabs, 8)
	split := func(id uint32) {
		tabs.FocusTab(id)
		if !tabs.SplitPane(SplitVert, uint32(vi.ScanoutWidth), uint32(vi.ScanoutHeight)) {
			b.Fatalf("SplitPane refused for tab %d (leaves=%d)", id, tabs.leafCount())
		}
	}
	// id 4 focused by OpenTab: 4|5; split 4 again: (4|6)|5; split 5: (4|6)|(5|7);
	// split each depth-3 leaf once: (4|8)|(6|9) | (5|10)|(7|11).
	for _, id := range []uint32{4, 4, 5, 4, 6, 5, 7} {
		split(id)
	}
	if got := tabs.leafCount(); got != 8 {
		b.Fatalf("split fixture has %d leaves, want 8", got)
	}
	tabs.FocusTab(4)
}

func benchLauncherOpen() {
	launch = launcherState{
		open: true,
		catalog: []AppEntry{
			{Bin: "GOCALC.ELF", Label: "Calculator"},
			{Bin: "GOEDIT.ELF", Label: "Edit"},
		},
		filtered: []int{0, 1},
		reasons:  []string{"", ""},
		sel:      1,
	}
}

func benchToasts() {
	notifyQueue = []notifyToast{
		{tabID: 4, text: "older"},
		{tabID: 5, text: "middle"},
		{tabID: 6, text: "newer"},
	}
}

func benchmarkCompositePaint(b *testing.B, setup func(*testing.B)) {
	b.Helper()
	benchReset(b)
	setup(b)
	scan := benchNewScan()
	presents := 0
	// Warm package-local caches (font resolution, first-frame latches)
	// outside the timer.
	compositePaint(scan, 1, &presents)
	b.ReportAllocs()
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		compositePaint(scan, uint64(i+2), &presents)
	}
}

func BenchmarkCompositePaint(b *testing.B) {
	cases := []struct {
		name  string
		setup func(*testing.B)
	}{
		{"empty", func(b *testing.B) {}},
		{"1tab", func(b *testing.B) { benchTabs(1) }},
		{"16tabs", func(b *testing.B) { benchTabs(16) }},
		{"split8", func(b *testing.B) { benchSplitEight(b) }},
		{"launcher", func(b *testing.B) { benchTabs(16); benchLauncherOpen() }},
		{"toasts3", func(b *testing.B) { benchTabs(16); benchToasts() }},
	}
	for _, tc := range cases {
		b.Run(tc.name, func(b *testing.B) { benchmarkCompositePaint(b, tc.setup) })
	}
}

func BenchmarkPaintRail(b *testing.B) {
	benchReset(b)
	benchTabs(16)
	scan := benchNewScan()
	paintRail(scan, vi.ScanoutWidth, vi.ScanoutHeight, RailHeight, &tabs, -1, -1)
	b.ReportAllocs()
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		paintRail(scan, vi.ScanoutWidth, vi.ScanoutHeight, RailHeight, &tabs, -1, -1)
	}
}

func BenchmarkPaintChrome(b *testing.B) {
	benchReset(b)
	benchTabs(16)
	scan := benchNewScan()
	paintChrome(scan, vi.ScanoutWidth, vi.ScanoutHeight, "12:34:56")
	b.ReportAllocs()
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		paintChrome(scan, vi.ScanoutWidth, vi.ScanoutHeight, "12:34:56")
	}
}

func BenchmarkPaintFocusBadge(b *testing.B) {
	benchReset(b)
	benchTabs(16)
	scan := benchNewScan()
	paintFocusBadge(scan, vi.ScanoutWidth, vi.ScanoutHeight)
	b.ReportAllocs()
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		paintFocusBadge(scan, vi.ScanoutWidth, vi.ScanoutHeight)
	}
}

func BenchmarkSeatA11yOutline(b *testing.B) {
	benchReset(b)
	benchTabs(16)
	if n := len(seatA11yOutline()); n != 22 {
		b.Fatalf("outline nodes = %d, want 22 (root + rail + 16 tabs + 4 chrome controls)", n)
	}
	b.ReportAllocs()
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		_ = seatA11yOutline()
	}
}

func BenchmarkSeatA11yPublish(b *testing.B) {
	b.Run("changed", func(b *testing.B) {
		benchReset(b)
		benchTabs(16)
		writes := 0
		seatA11yWrite = func(string, []byte) int64 {
			writes++
			return 0
		}
		// Seed the dedup cache so every measured call takes the changed
		// path: encode + write seam + marker.
		seatA11yPublish(true)
		writes = 0
		b.ReportAllocs()
		b.ResetTimer()
		for i := 0; i < b.N; i++ {
			seatA11yLast = ""
			seatA11yPublish(true)
		}
		b.StopTimer()
		if writes != b.N {
			b.Fatalf("writes = %d, want %d — changed path did not publish", writes, b.N)
		}
	})
	b.Run("identical", func(b *testing.B) {
		benchReset(b)
		benchTabs(16)
		writes := 0
		seatA11yWrite = func(string, []byte) int64 {
			writes++
			return 0
		}
		seatA11yPublish(true)
		if writes != 1 {
			b.Fatalf("seed publish writes = %d, want 1", writes)
		}
		b.ReportAllocs()
		b.ResetTimer()
		for i := 0; i < b.N; i++ {
			seatA11yPublish(true)
		}
		b.StopTimer()
		if writes != 1 {
			b.Fatalf("writes = %d, want 1 — identical outline was restaged", writes)
		}
	})
}
