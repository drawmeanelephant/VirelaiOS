package shlib

import (
	"bytes"
	"fmt"
	"slices"
	"strings"
	"testing"
)

func (f *fakeHost) ReadHistory(path string, consume func([]byte)) error {
	if name, ok := f.denied[path]; ok {
		return NewOpenError(path, name)
	}
	for b := f.files[path]; len(b) > 0; {
		n := min(len(b), 4096)
		consume(b[:n])
		b = b[n:]
	}
	return nil
}

func TestHistoryReopen(t *testing.T) {
	t.Setenv("BRACKETED_PASTE", "")
	for _, tc := range []struct {
		name                  string
		sessions, count, size int
		fill                  string
	}{
		{"restarts", 3, 24, 1900, "x"},
		{"full", 1, 64, 2048, "x"},
		{"multiline", 2, 33, 2048, "\n"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			f := newFakeHost()
			var want []string
			for range tc.sessions {
				h, s := &History{}, &HistorySink{}
				LoadHistory(f, h, s)
				e := NewEditor("> ", h)
				for range tc.count {
					line := fmt.Sprintf("echo %02d ", len(want)) + strings.Repeat(tc.fill, tc.size-8)
					_, ev := e.Feed([]byte("\x1b[200~" + line + "\x1b[201~\r"))
					if ev.Kind != EvSubmit || ev.Line != line {
						t.Fatal("paste changed before save")
					}
					SaveHistory(f, h, ev.Line, s)
					want = append(want, line)
				}
			}
			before := bytes.Clone(f.files[histPath])
			if bytes.Count(before, []byte("\n")) != historyMax || len(before) > maxHistoryBytes {
				t.Errorf("history exceeds ring budget: %d bytes, %d rows", len(before), bytes.Count(before, []byte("\n")))
			}
			h, s := &History{}, &HistorySink{}
			LoadHistory(f, h, s)
			if !slices.Equal(h.Entries(), want[len(want)-historyMax:]) {
				t.Fatal("did not recover newest 64 commands")
			}
			e := NewEditor("> ", h)
			e.Feed([]byte("\x1b[A"))
			_, ev := e.Feed([]byte("\r"))
			if ev.Kind != EvSubmit || ev.Line != want[len(want)-1] {
				t.Fatal("Up + Enter changed the command")
			}
			SaveHistory(f, h, ev.Line, s)
			if !bytes.Equal(before, f.files[histPath]) {
				t.Fatal("duplicate persisted")
			}
		})
	}
}

func TestHistoryLegacyAndTornTail(t *testing.T) {
	f := newFakeHost()
	var want []string
	for i := range 300 {
		line := fmt.Sprintf("echo %d ", i) + strings.Repeat("x", 1900)
		f.files[histPath] = append(f.files[histPath], line+"\r\n"...)
		want = append(want, line)
	}
	f.files[histPath] = append(f.files[histPath], "broken"...)
	h, s := &History{}, &HistorySink{}
	LoadHistory(f, h, s)
	if !slices.Equal(h.Entries(), want[len(want)-64:]) {
		t.Fatal("lost complete records beyond the read cap")
	}
	SaveHistory(f, h, "next", s)
	reloaded := &History{}
	LoadHistory(f, reloaded, &HistorySink{})
	if !slices.Equal(reloaded.Entries(), append(want[len(want)-63:], "next")) {
		t.Fatal("torn tail survived compaction")
	}
}

func TestHistoryLiteralAndInterruptedAppend(t *testing.T) {
	f := newFakeHost()
	literal := `GOSH1:ZWNobyBhCmVjaG8gYg== \n \\`
	f.files[histPath] = []byte(literal + "\r\none\ntwo\n")
	h, s := &History{}, &HistorySink{}
	LoadHistory(f, h, s)
	SaveHistory(f, h, "echo a\necho b", s)
	f.files[histPath] = f.files[histPath][:len(f.files[histPath])-1]
	h, s = &History{}, &HistorySink{}
	LoadHistory(f, h, s)
	SaveHistory(f, h, "new", s)
	SaveHistory(f, h, "\x00GOSH1:ZWNobyBhCmVjaG8gYg==", s)
	got := &History{}
	LoadHistory(f, got, &HistorySink{})
	if !slices.Equal(got.Entries(), []string{literal, "one", "two", "new", "\x00GOSH1:ZWNobyBhCmVjaG8gYg=="}) {
		t.Fatalf("recalled %q", got.Entries())
	}
}

type interruptedHistory struct{ *fakeHost }

func (f interruptedHistory) ReadHistory(path string, consume func([]byte)) error {
	consume(f.files[path][:len("first\n")])
	return ErrNotFound
}

func TestHistoryReadFailure(t *testing.T) {
	f := interruptedHistory{newFakeHost()}
	const original = "first\nunread\n"
	f.files[histPath] = []byte(original)
	h, s := &History{}, &HistorySink{}
	LoadHistory(f, h, s)
	for i := range 70 {
		SaveHistory(f, h, fmt.Sprint(i), s)
	}
	if string(f.files[histPath]) != original || len(h.Entries()) != 64 {
		t.Fatal("failed read must leave disk untouched and session usable")
	}
}
