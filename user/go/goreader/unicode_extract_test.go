package main

import (
	"bytes"
	"os"
	"strings"
	"testing"

	"virelai/pdfwrite"
	"virelai/ttf"
)

var readerUnicodeFontPaths = []string{
	"../../../image/fonts/FiraCode-Regular.ttf",
	"../../../image/fonts/Inter-Regular.ttf",
	"../../../image/fonts/NotoSerif-Regular.ttf",
	"../../../image/fonts/NotoSansHebrew-Regular.ttf",
	"../../../image/fonts/NotoNaskhArabic-Regular.ttf",
	"../../../image/fonts/NotoSansJP-Regular.ttf",
}

func readerUnicodeSource(t *testing.T) pdfwrite.UnicodeSource {
	t.Helper()
	faces := make([]*ttf.Face, 0, len(readerUnicodeFontPaths))
	for _, path := range readerUnicodeFontPaths {
		data, err := os.ReadFile(path)
		if err != nil {
			t.Fatalf("read %s: %v", path, err)
		}
		face, err := ttf.Parse(data)
		if err != nil {
			t.Fatalf("parse %s: %v", path, err)
		}
		faces = append(faces, face)
	}
	return func(r rune, px int) (pdfwrite.UnicodeGlyph, bool) {
		for _, face := range faces {
			gid := face.GlyphIndex(r)
			if gid == 0 {
				continue
			}
			mask, _, err := face.Glyph(gid, px)
			if err != nil || mask == nil {
				return pdfwrite.UnicodeGlyph{}, false
			}
			return pdfwrite.UnicodeGlyph{
				Width: mask.Width, Height: mask.Height,
				BearingX: mask.BearingX, BearingY: mask.BearingY,
				Alpha: mask.Alpha,
			}, true
		}
		return pdfwrite.UnicodeGlyph{}, false
	}
}

func unicodeRoundTripDoc(t *testing.T, lines []string) ([]byte, int) {
	t.Helper()
	d := pdfwrite.New(pdfwrite.Meta{})
	subs, err := d.AddUnicodeTextPage(lines, pdfwrite.UnicodeTextOptions{Left: 32, Top: 32, LineAdvance: 12}, readerUnicodeSource(t))
	if err != nil {
		t.Fatalf("AddUnicodeTextPage: %v", err)
	}
	out, err := d.Bytes()
	if err != nil {
		t.Fatalf("Bytes: %v", err)
	}
	return out, subs
}

func TestUnicodeExtractionRoundTrip(t *testing.T) {
	lines := []string{
		"Latin-1: éàç",
		"Greek: Γαβ",
		"Hebrew: שלום",
		"Arabic: حير",
		"Japanese: あ日",
	}
	doc, subs := unicodeRoundTripDoc(t, lines)
	if subs != 0 {
		t.Fatalf("covered round-trip fixture substituted %d runes", subs)
	}
	pages := extractPages(doc)
	if len(pages) != 1 || pages[0].state != extractHasText {
		t.Fatalf("extract pages/state = %+v", pages)
	}
	want := strings.Join(lines, "\n")
	if got := string(pages[0].text); got != want {
		t.Fatalf("extracted text = %q want %q", got, want)
	}
}

func TestUnicodeSelectionRoundTrip(t *testing.T) {
	line := "Latin-1: éàç"
	doc, subs := unicodeRoundTripDoc(t, []string{line})
	if subs != 0 {
		t.Fatalf("covered selection fixture substituted %d runes", subs)
	}
	pages := extractPages(doc)
	if len(pages) != 1 || pages[0].state != extractHasText {
		t.Fatalf("extract pages/state = %+v", pages)
	}
	at := bytes.Index(pages[0].text, []byte("é"))
	if at < 0 {
		t.Fatalf("extracted text %q lacks é", pages[0].text)
	}
	var g glyphPos
	found := false
	for _, cand := range pages[0].glyphs {
		if cand.off == at {
			g, found = cand, true
			break
		}
	}
	if !found || glyphLen(g) != 2 {
		t.Fatalf("é glyph = %+v found=%v", g, found)
	}
	y := (int(g.y0) + int(g.y1)) / 2
	start, ok := caretOffsetAt(pages[0], int(g.x0), y)
	if !ok || start != at {
		t.Fatalf("left caret = %d,%v want %d", start, ok, at)
	}
	end, ok := caretOffsetAt(pages[0], int(g.x1)+1, y)
	if !ok || end != at+2 {
		t.Fatalf("right caret = %d,%v want %d", end, ok, at+2)
	}
	s, e, ok := orderedRange(start, end)
	if !ok || string(pages[0].text[s:e]) != "é" {
		t.Fatalf("selection = %q range %d,%d", pages[0].text[s:e], s, e)
	}
}
