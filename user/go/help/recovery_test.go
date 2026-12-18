package main

import (
	"strings"
	"testing"
)

func TestRecoverySearchAndReturn(t *testing.T) {
	for query, title := range map[string]string{
		"LOST": "Lost window", "missing window": "Lost window", "tab": "Lost window",
		"missing app": "Missing app", "find an app": "Missing app",
		"terminal": "Back to Terminal", "return to terminal": "Back to Terminal",
		"theme": "Change appearance", "appearance": "Change appearance",
		"welcome": "Reopen Welcome", "tour": "Reopen Welcome",
	} {
		t.Run(query, func(t *testing.T) {
			m := testModel()
			key(&m, runeKey('/'))
			for _, r := range query {
				key(&m, runeKey(r))
			}
			key(&m, kEnter)
			for i, row := range m.visible() {
				if row.Name == title {
					for range i {
						key(&m, kDown)
					}
					break
				}
			}
			key(&m, kEnter)
			if m.mode != modeDetail || m.detail.Name != title {
				t.Fatalf("wanted %s, got %s", title, m.detail.Name)
			}
			page := strings.Join(m.renderDetail(), "\n")
			if !strings.Contains(page, "q to close Help") {
				t.Fatalf("missing return path on native grid:\n%s", page)
			}
			key(&m, kEsc)
			if m.mode != modeBrowse || m.visible()[m.sel].Name != title {
				t.Fatal("lost search selection after returning")
			}
			key(&m, runeKey('q'))
			if !m.quit {
				t.Fatal("q did not leave Help")
			}
		})
	}
}
