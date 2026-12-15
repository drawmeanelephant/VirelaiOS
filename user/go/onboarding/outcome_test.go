package onboarding

import "testing"

func TestProfileDecisions(t *testing.T) {
	oldRead, oldWrite := read, write
	defer func() { read, write = oldRead, oldWrite }()
	// Each guest sees only its own mounted share.
	first, second := map[string][]byte{}, map[string][]byte{}
	share := first
	read = func(name string, max int) ([]byte, int64) {
		b, ok := share[name]
		if !ok {
			return nil, -1
		}
		return b[:min(len(b), max)], int64(len(b))
	}
	write = func(name string, b []byte) int64 {
		share[name] = b
		return 0
	}
	for _, decision := range []Outcome{Dismissed, SkippedAll, FinishedWithSkips, Completed} {
		session := Load()
		if !session.Remember(decision) {
			t.Fatal("save failed")
		}
		if replay := Load(); !replay.Suppressed() || replay.Outcome() != decision {
			t.Fatalf("reopened %q as %q", decision, replay.Outcome())
		}
		share = second
		if Load().Suppressed() {
			t.Fatal("another profile inherited suppression")
		}
		share = first
	}
	share = second
	write = func(string, []byte) int64 { return -1 }
	session := Load()
	if session.Remember(Dismissed) || !session.Suppressed() || Load().Suppressed() {
		t.Fatal("failed write must suppress only the live session")
	}
	share[path] = []byte("completed-extra")
	if Load().Suppressed() {
		t.Fatal("accepted malformed decision")
	}
}
