package main

import (
	"testing"

	"virelai/tabapp"
	"virelai/theme"
)

// syntax_test.go pins #3999's bounded classifier and paint colors. The
// pixel assertions read the same fill stream as the dead-key tests: a color
// reaches the document cell only when the painter really emitted it.

func TestViewportClassificationMatchesWholeBufferLexer(t *testing.T) {
	buf := []byte("package main\n/* above\ninside */ var s = `raw`\n// tail\nfunc f() { println(\"hi\") }\n")
	whole := classifyGo(buf)
	for lo := 0; lo < len(buf); lo += 7 {
		for n := 3; n < len(buf)-lo+1; n += 11 {
			hi := lo + n
			got := classifyGoViewport(buf, lo, hi)
			for i := range got {
				if got[i] != whole[lo+i] {
					t.Fatalf("lo=%d hi=%d byte=%d class=%d want %d", lo, hi, lo+i, got[i], whole[lo+i])
				}
			}
		}
	}
}

func TestViewportClassifierCarriesOpenCommentState(t *testing.T) {
	buf := []byte("package main\n/* open\ninside */ var x = 1\n")
	lo := lineOffset(buf, 3)
	cls := classifyGoViewport(buf, lo, len(buf))
	if cls[0] != clsCmt || cls[len("inside")] != clsCmt {
		t.Fatalf("the visible tail of the block comment is not comment: %v", cls[:len("inside */")])
	}
	codeAt := len("inside */ ")
	if cls[codeAt] != clsCode {
		t.Fatalf("code after the close classified %d", cls[codeAt])
	}
}

func TestSyntaxPaintUsesDistinctColorsInGoBuffers(t *testing.T) {
	body := "package main // func\nfunc main() {\n\ts := \"var\"\n}\n"
	e := usEditor(body)
	e.path = "/host/EDIT/SYN.GO"
	e.ta = &tabapp.TabApp{Win: 1, W: natW, H: natH}
	s := record(e)
	theme.Current = theme.Dark
	e.draw()
	row0, row1, row2 := textY(0), textY(1), textY(2)
	accent, success, warning := theme.Dark.Accent, theme.Dark.Success, theme.Dark.Warning
	if s.count(accent, textX(0), textX(7), row0, row0+8) == 0 {
		t.Fatal("package did not paint in the keyword accent")
	}
	// The comment starts after "package main " at cell 13. Its embedded
	// `func` must remain comment-colored, never reclassified as a keyword.
	if s.count(success, textX(13), textX(22), row0, row0+8) == 0 {
		t.Fatal("the line comment did not paint green")
	}
	if s.count(accent, textX(17), textX(21), row0, row0+8) != 0 {
		t.Fatal("a keyword inside the comment painted as code")
	}
	if s.count(accent, textX(0), textX(4), row1, row1+8) == 0 {
		t.Fatal("func did not paint in the keyword accent")
	}
	if s.count(warning, textX(8), textX(13), row2, row2+8) == 0 {
		t.Fatal("the string literal did not paint in the warning color")
	}
}

func TestSyntaxPaintStaysOutOfNonGoBuffers(t *testing.T) {
	e := usEditor("package main // note\n")
	e.path = "/host/EDIT/PLAIN.TXT"
	e.ta = &tabapp.TabApp{Win: 1, W: natW, H: natH}
	s := record(e)
	theme.Current = theme.Dark
	e.draw()
	row := textY(0)
	if s.count(theme.Dark.Accent, textX(0), textX(30), row, row+8) != 0 ||
		s.count(theme.Dark.Success, textX(0), textX(30), row, row+8) != 0 {
		t.Fatal("plain text painted syntax colors")
	}
	if s.count(theme.Dark.Ink, textX(0), textX(10), row, row+8) == 0 {
		t.Fatal("plain text did not paint in document ink")
	}
}

func TestUnterminatedTrailingEscapeCannotIndexPastEnd(t *testing.T) {
	buf := []byte("package main\nvar s = \"hi\\")
	_ = classifyGo(buf)
	_ = classifyGoViewport(buf, 0, len(buf))
}
