package main

import (
	"strings"
	"testing"
)

func TestOSC8UnderlineAcrossWrites(t *testing.T) {
	for _, term := range []string{"\a", "\x1b\\"} {
		open, close := "\x1b]8;id=x;https://a/;b"+term, "\x1b]8;;"+term
		other := "\x1b]0;title\a\x1b]52;c;AAAA\a\x1b[2J\r\n"
		in := open + "label" + close + other
		want := open + "\x1b[4mlabel" + close + "\x1b[24m" + other
		for i := 0; i <= len(in); i++ {
			var f underlineFilter
			got := string(f.filter([]byte(in[:i]))) + string(f.filter([]byte(in[i:])))
			if got != want {
				t.Fatalf("split %d: %q, want %q", i, got, want)
			}
		}
	}
}

func TestIncompleteOSC8PassesThrough(t *testing.T) {
	var f underlineFilter
	in := "\x1b]8;;https://a/\x18\a\x1b]8;;https://b/" + strings.Repeat("x", 768) + "\a"
	if got := string(f.filter([]byte(in))); got != in {
		t.Fatal("cancelled or oversized OSC changed output")
	}
}

func TestMouseFilterExtract(t *testing.T) {
	m := newMouseFilter()
	in := "ab\x1b[<0;5;2Mcd\x1b[<32;5;2m"
	clean, reps := m.extract([]byte(in))
	if string(clean) != "abcd" {
		t.Fatalf("clean = %q want abcd", clean)
	}
	if len(reps) != 2 || reps[0].btn != 0 || reps[0].col != 5 || reps[0].row != 2 ||
		reps[0].release || !reps[1].release {
		t.Fatalf("reps = %+v", reps)
	}
	lookup := func(int, int) string { return "https://a/" }
	if _, ok := m.clickLink(reps[0], lookup); ok {
		t.Fatal("press alone clicked")
	}
	if uri, ok := m.clickLink(reps[1], lookup); !ok || uri != "https://a/" {
		t.Fatalf("release = %q,%v", uri, ok)
	}
}

func TestMouseFilterPartialAndPassThrough(t *testing.T) {
	m := newMouseFilter()
	clean, reps := m.extract([]byte("\x1b[<0;5;"))
	if len(clean) != 0 || len(reps) != 0 {
		t.Fatalf("partial leaked: %q %+v", clean, reps)
	}
	clean, reps = m.extract([]byte("2Mx"))
	if len(reps) != 1 || reps[0].col != 5 {
		t.Fatalf("split report = %+v clean=%q", reps, clean)
	}
	if string(clean) != "x" {
		t.Fatalf("clean = %q", clean)
	}
	// Arrows pass through byte-identically.
	m2 := newMouseFilter()
	clean, reps = m2.extract([]byte("\x1b[A\x1b[B"))
	if string(clean) != "\x1b[A\x1b[B" || len(reps) != 0 {
		t.Fatalf("arrows = %q %+v", clean, reps)
	}
}

func TestClickCellDragDoesNotOpen(t *testing.T) {
	m := newMouseFilter()
	press := mouseRep{btn: 0, col: 5, row: 2}
	lookup := func(int, int) string { return "https://a/" }
	if _, ok := m.clickLink(press, lookup); ok {
		t.Fatal("press clicked")
	}
	rel := mouseRep{btn: 32, col: 9, row: 2, release: true}
	if _, ok := m.clickLink(rel, lookup); ok {
		t.Fatal("drag released as click")
	}
}

func TestClickRequiresStableTarget(t *testing.T) {
	for _, tc := range []struct{ down, up, want string }{
		{"https://a/", "https://a/", "https://a/"},
		{"https://a/", "https://b/", ""},
		{"", "https://b/", ""},
		{"https://a/", "", ""},
	} {
		m := newMouseFilter()
		target := tc.down
		lookup := func(col, row int) string {
			if col != 3 || row != 4 {
				t.Fatalf("wrong cell %d,%d", col, row)
			}
			return target
		}
		r := mouseRep{col: 3, row: 4}
		if _, clicked := m.clickLink(r, lookup); clicked {
			t.Fatal("press clicked")
		}
		r.release, target = true, tc.up
		if got, clicked := m.clickLink(r, lookup); !clicked || got != tc.want {
			t.Fatalf("%+v: got %q, clicked=%v", tc, got, clicked)
		}
	}
}

func TestWebArgvSplits(t *testing.T) {
	short, ok := webArgv("https://a/b")
	if !ok || len(short) != 1 || short[0] != "https://a/b" {
		t.Fatalf("short = %v", short)
	}
	long := "https://" + strings.Repeat("x", 600)
	args, ok := webArgv(long)
	if !ok || len(args) != 3 {
		t.Fatalf("long = %d args", len(args))
	}
	if got := args[0] + args[1] + args[2]; got != long {
		t.Fatal("argv join lost bytes")
	}
	if _, ok := webArgv("https://" + strings.Repeat("x", 3000)); ok {
		t.Fatal("over-limit target accepted")
	}
}

func TestSchemeName(t *testing.T) {
	for in, want := range map[string]string{
		"https://a/": "https",
		"HTTP://a/":  "http",
		"ftp://a/":   "ftp",
		"nosch":      "",
		"file:///x":  "file",
		"a b://x":    "",
	} {
		if got := linkURIScheme(in); got != want {
			t.Errorf("scheme(%q) = %q want %q", in, got, want)
		}
	}
}
