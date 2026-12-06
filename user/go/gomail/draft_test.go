package main

// draft_test.go — the class-A half of M227b's local-draft contract: strict
// versioned files, fixed-slot capacity, corrupt bytes never disappearing by
// overwrite, crash-safe publication through the host seam, and relaunch
// restoration without a socket or window.

import (
	"strings"
	"testing"
)

func TestDraftCodecRoundTripAndStrictness(t *testing.T) {
	in := draftRecord{
		at: 42, to: "alice@fixture.local", subject: "Re: hello",
		body: "typed\nreply", quote: "On x wrote:\n> original",
		attach: "/host/A.TXT", extra: []string{"In-Reply-To: <m1@fixture.local>", "References: <m1@fixture.local>"},
	}
	out, ok := decodeDraft(encodeDraft(in))
	if !ok {
		t.Fatal("round trip refused")
	}
	if out.at != in.at || out.to != in.to || out.subject != in.subject ||
		out.body != in.body || out.quote != in.quote || out.attach != in.attach ||
		len(out.extra) != 2 || out.extra[0] != in.extra[0] {
		t.Fatalf("round trip %+v", out)
	}
	bad := append(encodeDraft(in), 0)
	if _, ok := decodeDraft(bad); ok {
		t.Fatal("trailing byte accepted")
	}
	bad = append([]byte(nil), encodeDraft(in)...)
	bad[len(bad)-1] = '\r'
	if _, ok := decodeDraft(bad); ok {
		t.Fatal("injected header accepted")
	}
	if _, ok := decodeDraft([]byte("GOMAIL-DRAFT v0\n")); ok {
		t.Fatal("wrong version accepted")
	}
}

func TestDraftSlotsRestoreAndCapacity(t *testing.T) {
	f := swapCache(t)
	slot, err := allocDraftSlot()
	if err != nil || slot != 1 {
		t.Fatalf("alloc %d %v", slot, err)
	}
	c := composeModel{draftSlot: slot, to: []byte("a@fixture.local"), subject: []byte("Re: x"), body: []byte("typed"), quote: []byte("> quoted")}
	if err := saveDraft(c); err != nil {
		t.Fatalf("save %v", err)
	}
	if len(f.get("DRAFT-1")) == 0 {
		t.Fatal("draft file absent")
	}
	st, ok := latestDraft()
	if !ok || st.slot != 1 || st.rec.body != "typed" || st.rec.quote != "> quoted" {
		t.Fatalf("latest %+v ok=%v", st, ok)
	}
	if err := deleteDraft(slot); err != nil {
		t.Fatalf("delete %v", err)
	}
	if len(f.files) != 0 {
		t.Fatalf("delete left files %v", f.files)
	}

	// Even corrupt bytes occupy their slot: capacity must never overwrite
	// what it cannot decode. Four fixed slots then refuse by name.
	for i := 1; i <= draftCountMax; i++ {
		f.files[f.dir+"/"+draftSlotName(i)] = []byte("corrupt")
	}
	if _, err := allocDraftSlot(); err == nil || !strings.Contains(err.Error(), "refuse draft full") {
		t.Fatalf("full refusal %v", err)
	}
}

func TestDraftOversizeNamedRefusal(t *testing.T) {
	swapCache(t)
	c := composeModel{draftSlot: 1, quote: []byte(strings.Repeat("x", draftBytesMax))}
	if err := saveDraft(c); err == nil || !strings.Contains(err.Error(), "refuse draft too-large") {
		t.Fatalf("oversize %v", err)
	}
}
