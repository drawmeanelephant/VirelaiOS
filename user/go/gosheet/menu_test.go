package main

import (
	"testing"

	"virelai/appkit"
)

func testTitleMnemonic(title string) byte {
	for i := 0; i+1 < len(title); i++ {
		if title[i] != '&' {
			continue
		}
		c := title[i+1]
		if c >= 'A' && c <= 'Z' {
			c += 'a' - 'A'
		}
		return c
	}
	return 0
}

// The real Sheet menu model keeps every top-level menu directly reachable:
// Alt+E Edit, Alt+F Format, Alt+L File. Before File moved off f, first-hit
// matching made Format consume Alt+F and left File with no mnemonic route.
func TestSheetMenuMnemonicsUniqueAndReachable(t *testing.T) {
	a := newTestApp(newSheet())
	menus := sheetMenus(a)
	seen := map[byte]int{}
	for i, m := range menus {
		mn := testTitleMnemonic(m.Title)
		if mn == 0 {
			t.Fatalf("menu %d title %q has no mnemonic", i, m.Title)
		}
		if prior, dup := seen[mn]; dup {
			t.Fatalf("menus %d and %d share mnemonic %q: %q / %q", prior, i, mn, menus[prior].Title, m.Title)
		}
		seen[mn] = i
	}
	for _, tc := range []struct {
		r     rune
		usage uint32
	}{
		{'e', 0x08},
		{'f', 0x09},
		{'l', 0x0f},
	} {
		want, ok := seen[byte(tc.r)]
		if !ok {
			t.Fatalf("no menu owns mnemonic %q", tc.r)
		}
		mb := &appkit.MenuBar{Menus: menus}
		if !mb.OnKey(appkit.Key{Usage: tc.usage, Rune: tc.r, Alt: true}) {
			t.Fatalf("alt-%c was not handled", tc.r)
		}
		if !mb.Open || mb.Bar != want {
			t.Errorf("alt-%c opened menu %d open=%v, want menu %d", tc.r, mb.Bar, mb.Open, want)
		}
	}
}
