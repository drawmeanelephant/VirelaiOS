package main

// view_test.go — the class-A half of M208a: the window's model over the
// map-backed share — pane loads, selection, the body render rules, pane
// navigation, and Fetch's status-line contract — no socket, no window.

import (
	"errors"
	"reflect"
	"testing"

	"virelai/vi"
	"virelai/widgets"
)

// seedViewCache loads the fake share the gate's fixture mirrors: two
// listed boxes plus an envelope row and a body under the second one.
func seedViewCache(f *fakeCacheHost) {
	f.put("BOXES", "INBOX\nLists\n")
	f.put("HDRS", "Lists\t7\tdana@fixture.local\tweekly digest\tWed\t7\t7\n")
	f.put("BODIES", "@Lists\t7\t1\ttext/plain\t18\nweekly digest body\n")
}

func newTestView(cfg Config) *mailView {
	return &mailView{cfg: cfg, fetchFn: func(Config, string, []int) error {
		return errors.New("fetchFn not stubbed")
	}}
}

func TestViewLoadReadsCache(t *testing.T) {
	f := swapCache(t)
	seedViewCache(f)

	v := newTestView(Config{})
	v.load()
	if len(v.boxes) != 2 || v.boxes[0] != "INBOX" || v.boxes[1] != "Lists" {
		t.Fatalf("boxes %v", v.boxes)
	}
	// No USE row: resolveBox's INBOX default wins the initial pick.
	if v.curBox() != "INBOX" {
		t.Fatalf("initial box %q", v.curBox())
	}
	if len(v.hdrs) != 0 {
		t.Fatalf("INBOX hdrs %v", v.hdrs)
	}
	// The remembered selection overrides the default on a fresh open.
	f.put("USE", "Lists\n")
	v2 := newTestView(Config{})
	v2.load()
	if v2.curBox() != "Lists" || len(v2.hdrs) != 1 || v2.hdrs[0].seq != 7 {
		t.Fatalf("use-restored box %q hdrs %v", v2.curBox(), v2.hdrs)
	}
	// A reload keeps the box the user is on — the USE row does not
	// steal the selection back.
	v2.boxSel = 0
	v2.load()
	if v2.curBox() != "INBOX" {
		t.Fatalf("reload stole box %q", v2.curBox())
	}
}

func TestViewBoxSelectListsHeaders(t *testing.T) {
	f := swapCache(t)
	seedViewCache(f)

	v := newTestView(Config{})
	v.load()
	v.pane = paneBoxes
	v.move(1) // INBOX -> Lists
	if v.curBox() != "Lists" {
		t.Fatalf("box %q", v.curBox())
	}
	if len(v.hdrs) != 1 || v.hdrs[0].from != "dana@fixture.local" ||
		v.hdrs[0].subject != "weekly digest" {
		t.Fatalf("hdrs %+v", v.hdrs)
	}
	// The picked header's body opened with it.
	if len(v.body) != 1 || v.body[0] != "weekly digest body" {
		t.Fatalf("body %v", v.body)
	}
}

func TestViewBodyRules(t *testing.T) {
	f := swapCache(t)
	f.put("BOXES", "B\n")
	f.put("HDRS", "B\t1\ta\tplain\tWed\nB\t2\tb\thtml\tWed\nB\t3\tc\tmissing\tWed\n")
	f.put("BODIES", "@B\t1\t1\ttext/plain\t9\nline one\n"+
		"@B\t2\t1\ttext/html\t13\n<p>markup</p>\n")

	v := newTestView(Config{})
	v.load()
	if len(v.hdrs) != 3 {
		t.Fatalf("hdrs %+v", v.hdrs)
	}
	if len(v.body) != 1 || v.body[0] != "line one" {
		t.Fatalf("plain body %v", v.body)
	}
	// The HTML-only body names itself instead of rendering markup.
	v.pane = paneHdrs
	v.move(1)
	if len(v.body) != 1 || v.body[0] != "text/html body — not rendered" {
		t.Fatalf("html body %v", v.body)
	}
	if v.status != "gomail: not-rendered text/html 2" {
		t.Fatalf("html status %q", v.status)
	}
	// An envelope with no cached body is a cache-miss, never invented.
	v.move(1)
	if len(v.body) != 1 || v.body[0] != "(no cached body — f fetches)" {
		t.Fatalf("missing body %v", v.body)
	}
	if v.status != "gomail: cache-miss B 3" {
		t.Fatalf("miss status %q", v.status)
	}
}

func TestViewNavClamps(t *testing.T) {
	f := swapCache(t)
	seedViewCache(f)

	v := newTestView(Config{})
	v.load()
	v.pane = paneBoxes
	v.move(-1) // clamps at 0
	if v.boxSel != 0 {
		t.Fatalf("clamp lo %d", v.boxSel)
	}
	v.move(5) // clamps at the last row
	if v.boxSel != 1 {
		t.Fatalf("clamp hi %d", v.boxSel)
	}
	// Pane cycling stays inside the ring.
	v.setPane(9)
	if v.pane != paneCount-1 {
		t.Fatalf("pane hi %d", v.pane)
	}
	v.setPane(-2)
	if v.pane != 0 {
		t.Fatalf("pane lo %d", v.pane)
	}
}

func TestViewFetchRunsPathAndNamesStatus(t *testing.T) {
	f := swapCache(t)
	seedViewCache(f)

	var gotBox string
	var gotSeqs []int
	v := newTestView(Config{Host: "10.0.0.2", User: "gate"})
	v.fetchFn = func(cfg Config, box string, seqs []int) error {
		gotBox, gotSeqs = box, seqs
		// The wire path's own markers ride say() — the tap catches them.
		say("gomail: select " + box + " exists=3")
		say("gomail: hdr 4 erin@fixture.local: fresh mail")
		cacheSaveHdrs(box, []Header{hdrRow(4, "erin@fixture.local", "fresh mail")}, 7)
		return nil
	}
	v.load()
	v.pane = paneBoxes
	v.move(1) // Lists, hdrSel=0 (seq 7)
	v.fetch()
	if gotBox != "Lists" || len(gotSeqs) != 1 || gotSeqs[0] != 7 {
		t.Fatalf("fetch target %q seqs %v", gotBox, gotSeqs)
	}
	// The status line names the last marker the path emitted — the
	// publish row, which the real fetch path also ends on.
	if v.status != "gomail: cache /host/MAIL/HDRS" {
		t.Fatalf("status %q", v.status)
	}
	// The panes repainted from the refreshed cache — the new row is in.
	if len(v.hdrs) != 1 || v.hdrs[0].subject != "fresh mail" {
		t.Fatalf("reloaded hdrs %+v", v.hdrs)
	}
}

func TestViewFetchRefusalIsAStatusNotAnExit(t *testing.T) {
	f := swapCache(t)
	seedViewCache(f)

	v := newTestView(Config{Host: "10.0.0.2", User: "gate"})
	v.fetchFn = func(Config, string, []int) error {
		say("gomail: refuse plaintext")
		return protoErr("refuse plaintext", "")
	}
	v.load()
	v.pane = paneBoxes
	v.move(1)
	v.fetch()
	if v.status != "gomail: refuse plaintext" {
		t.Fatalf("status %q", v.status)
	}
	// A refusal repaints nothing — the cached rows still hold.
	if len(v.hdrs) != 1 || v.hdrs[0].subject != "weekly digest" {
		t.Fatalf("hdrs after refusal %+v", v.hdrs)
	}
}

func TestViewFetchEdgeCases(t *testing.T) {
	f := swapCache(t)
	seedViewCache(f)

	// No account host — the same named line the CLI prints.
	v := newTestView(Config{})
	v.fetchFn = func(Config, string, []int) error {
		t.Fatal("fetchFn ran with no host")
		return nil
	}
	v.load()
	v.pane = paneBoxes
	v.move(1)
	v.fetch()
	if v.status != "gomail: account missing host" {
		t.Fatalf("host status %q", v.status)
	}

	// No boxes at all — a cache-miss by name, never a dial.
	f.files = map[string][]byte{}
	v.load()
	v.fetch()
	if v.status != "gomail: cache-miss boxes" {
		t.Fatalf("boxes status %q", v.status)
	}
}

func TestDraftSaveRefusal(t *testing.T) {
	f := swapCache(t)
	u := &mailUI{}
	v := &u.v
	v.composePrefill("reply", actionPrefill{
		to: []string{"a@fixture.local"}, subject: "Re: test", quote: "> original",
		extra: []string{"In-Reply-To: <m@fixture.local>"},
	}, 1)
	v.comp.field = compFieldBody
	v.comp.attach = []byte("/host/A.TXT")
	f.failWrites = map[string]bool{draftSlotPath(1): true}
	u.key(vi.Event{Arg1: 'Z'})
	want := draftFromCompose(v.comp)
	esc := vi.Event{Arg0: 0x29}
	newDraft := vi.Event{Arg0: 0x11, Flags: vi.ModCtrl}
	check := func(action string) {
		t.Helper()
		if !v.comp.live || v.comp.draftSlot != 1 || v.comp.field != compFieldBody ||
			!reflect.DeepEqual(draftFromCompose(v.comp), want) || v.status != "gomail: refuse draft publish" {
			t.Fatalf("%s: compose=%+v status=%q", action, v.comp, v.status)
		}
	}
	u.key(esc)
	check("Escape")
	u.key(newDraft)
	check("New")
	u.key(vi.Event{Arg0: 0x15, Flags: vi.ModCtrl})
	check("Resume Draft")
	if len(u.drafts) != 0 {
		t.Fatal("failed save opened the draft list")
	}
	v.composeStart()
	check("menu reopen")
	v.composePrefill("forward", actionPrefill{}, 2)
	check("forward")
	f.failWrites = map[string]bool{draftSlotPath(2): true}
	u.key(newDraft)
	check("new slot refused")

	f.failWrites = map[string]bool{draftSlotPath(1): true}
	u.key(vi.Event{Arg1: '!'})
	want.body = "Z!"
	f.failWrites = nil
	u.key(esc)
	if v.comp.live || f.get("DRAFT-1") != string(encodeDraft(want)) {
		t.Fatal("retry did not close with the edited bytes")
	}
	v.composeStart()
	if !v.comp.live || !reflect.DeepEqual(draftFromCompose(v.comp), want) {
		t.Fatalf("reopened %+v", v.comp)
	}
	f.failWrites = map[string]bool{draftSlotPath(1): true}
	v.comp.field = compFieldBody
	u.key(vi.Event{Arg1: '?'})
	discard := vi.Event{Arg0: 0x07, Flags: vi.ModCtrl}
	u.key(discard)
	u.key(vi.Event{Kind: vi.EvKeyDown, Arg0: keyEnter})
	if !v.comp.live || string(v.comp.body) != "Z!?" || f.get("DRAFT-1") == "" {
		t.Fatal("default discard lost the draft")
	}
	u.key(discard)
	u.key(vi.Event{Kind: vi.EvKeyDown, Arg0: keyTab})
	u.key(vi.Event{Kind: vi.EvKeyDown, Arg0: keyEnter})
	if v.comp.live || f.get("DRAFT-1") != "" {
		t.Fatal("confirmed discard kept the draft")
	}
}

func TestResumeSavedDrafts(t *testing.T) {
	f := swapCache(t)
	// Slot reuse puts creation order out of step with file names.
	records := []draftRecord{
		{at: 5, subject: "newest"},
		{at: 2, to: "a@fixture.local", body: "oldest"},
		{at: 3, subject: "third"},
		{at: 4, subject: "fourth"},
	}
	for i, d := range records {
		f.put(draftSlotName(i+1), string(encodeDraft(d)))
	}
	u := &mailUI{}
	v := &u.v
	if !v.restoreLatestDraft() || v.comp.draftSlot != 1 {
		t.Fatal("relaunch did not open newest")
	}
	resume := vi.Event{Arg0: 0x15, Flags: vi.ModCtrl}
	key := func(code uint32) { u.key(vi.Event{Kind: vi.EvKeyDown, Arg0: code}) }
	u.key(resume)
	want := []string{"DRAFT-1  newest", "DRAFT-4  fourth", "DRAFT-3  third", "DRAFT-2  a@fixture.local"}
	if got := u.draftList(widgets.Rect{}).Items; !reflect.DeepEqual(got, want) {
		t.Fatalf("draft choices: %v", got)
	}
	key(keyDown)
	key(0x29)
	if !v.comp.live || v.comp.draftSlot != 1 {
		t.Fatal("cancel changed the composer")
	}
	for row, slot := range []int{1, 4, 3, 2} {
		u.key(resume)
		for i := 0; i < row; i++ {
			key(keyTab)
		}
		key(keyEnter)
		if !v.comp.live || v.comp.draftSlot != slot || !reflect.DeepEqual(draftFromCompose(v.comp), records[slot-1]) {
			t.Fatalf("row %d restored %+v", row, v.comp)
		}
	}
	var sent string
	v.sendFn = func(_ Config, o options) error { sent = o.body; return nil }
	u.key(vi.Event{Arg0: 0x16, Flags: vi.ModCtrl})
	if sent != "oldest" || f.get("DRAFT-2") != "" {
		t.Fatalf("sent %q, remaining files %v", sent, f.files)
	}
	f.put("DRAFT-2", "corrupt")
	u.key(resume)
	key(keyUp)
	key(keyEnter)
	if v.comp.draftSlot != 3 {
		t.Fatal("corrupt slot not skipped")
	}
	u.key(vi.Event{Arg0: 0x07, Flags: vi.ModCtrl})
	key(keyTab)
	key(keyEnter)
	if f.get("DRAFT-3") != "" || f.get("DRAFT-2") != "corrupt" ||
		f.get("DRAFT-1") != string(encodeDraft(records[0])) || f.get("DRAFT-4") != string(encodeDraft(records[3])) {
		t.Fatalf("wrong remaining files %v", f.files)
	}
	v.composeStart()
	if v.comp.draftSlot != 1 {
		t.Fatal("quick resume did not open newest")
	}
}

func TestViewReplyPrefillDraftRestartAndSend(t *testing.T) {
	f := swapCache(t)
	seedViewCache(f)
	v := newTestView(Config{Host: "10.0.0.2", User: "me@fixture.local"})
	v.prefillFn = func(cfg Config, h cachedHdr, verb string) (actionPrefill, error) {
		if h.box != "Lists" || h.seq != 7 || h.uid != 7 || h.uidv != 7 || verb != "reply" {
			t.Fatalf("prefill target %+v %q", h, verb)
		}
		return actionPrefill{
			to: []string{"dana@fixture.local"}, subject: "Re: weekly digest",
			quote: "On Wed wrote:\n> weekly digest body",
			extra: []string{"In-Reply-To: <m7@fixture.local>", "References: <m7@fixture.local>"},
		}, nil
	}
	v.load()
	v.pane = paneBoxes
	v.move(1)
	v.actionPrefill("reply")
	if !v.comp.live || string(v.comp.to) != "dana@fixture.local" ||
		string(v.comp.subject) != "Re: weekly digest" || len(v.comp.quote) == 0 {
		t.Fatalf("prefill comp %+v", v.comp)
	}
	if len(v.comp.extraHeaders) != 2 {
		t.Fatalf("thread headers %v", v.comp.extraHeaders)
	}
	if len(f.get("DRAFT-1")) == 0 {
		t.Fatal("prefill draft not published")
	}

	// The relaunch half reads the file, not the old model.
	v2 := newTestView(Config{})
	v2.restoreLatestDraft()
	if !v2.comp.live || v2.comp.draftSlot != 1 || string(v2.comp.subject) != "Re: weekly digest" {
		t.Fatalf("restored comp %+v", v2.comp)
	}

	var sent options
	v2.sendFn = func(cfg Config, o options) error {
		sent = o
		return nil
	}
	v2.comp.body = []byte("typed")
	v2.composeSend()
	if sent.body != "typed\n\nOn Wed wrote:\n> weekly digest body" {
		t.Fatalf("sent body %q", sent.body)
	}
	if len(sent.extraHeaders) != 2 {
		t.Fatalf("sent headers %v", sent.extraHeaders)
	}
	if len(f.get("DRAFT-1")) != 0 {
		t.Fatalf("draft not dropped files=%v", f.files)
	}
}

func TestViewDeleteRequiresConfirmYes(t *testing.T) {
	f := swapCache(t)
	seedViewCache(f)
	v := newTestView(Config{Host: "10.0.0.2"})
	calls := 0
	confirmed := false
	v.deleteFn = func(cfg Config, h cachedHdr, expunge, confirm bool) error {
		calls++
		confirmed = confirm
		if h.box != "Lists" || h.seq != 7 || h.uid != 7 || h.uidv != 7 || expunge {
			t.Fatalf("delete target %+v expunge=%v", h, expunge)
		}
		return nil
	}
	v.load()
	v.pane = paneBoxes
	v.move(1)
	u := &mailUI{v: *v}

	u.askDelete()
	if u.dlg == nil || !u.dlg.Open {
		t.Fatal("delete did not open confirm")
	}
	// Enter alone is the safe default No: no mutation, no second session.
	u.key(vi.Event{Kind: vi.EvKeyDown, Arg0: keyEnter})
	if calls != 0 {
		t.Fatalf("default Enter deleted (%d calls)", calls)
	}

	u.askDelete()
	u.key(vi.Event{Kind: vi.EvKeyDown, Arg0: keyTab})
	u.key(vi.Event{Kind: vi.EvKeyDown, Arg0: keyEnter})
	if calls != 1 || !confirmed {
		t.Fatalf("confirmed delete calls=%d confirm=%v", calls, confirmed)
	}
}

func TestViewActionKeysAndMovePrompt(t *testing.T) {
	for ch, want := range map[byte]string{'r': "reply", 'R': "reply-all", 'w': "forward"} {
		f := swapCache(t)
		seedViewCache(f)
		v := newTestView(Config{Host: "10.0.0.2"})
		verb := ""
		v.prefillFn = func(cfg Config, h cachedHdr, got string) (actionPrefill, error) {
			verb = got
			return actionPrefill{to: []string{"a@fixture.local"}, subject: "Re: x"}, nil
		}
		v.load()
		v.pane = paneBoxes
		v.move(1)
		u := &mailUI{v: *v}
		u.key(vi.Event{Kind: vi.EvKeyDown, Arg1: uint32(ch)})
		if verb != want || !u.v.comp.live {
			t.Fatalf("%q verb %q live=%v", ch, verb, u.v.comp.live)
		}
	}

	f := swapCache(t)
	seedViewCache(f)
	v := newTestView(Config{Host: "10.0.0.2"})
	moved := ""
	v.moveFn = func(cfg Config, h cachedHdr, dest string) error {
		moved = dest
		if h.box != "Lists" || h.seq != 7 || h.uid != 7 || h.uidv != 7 {
			t.Fatalf("move target %+v", h)
		}
		return nil
	}
	v.load()
	v.pane = paneBoxes
	v.move(1)
	u := &mailUI{v: *v}
	u.key(vi.Event{Kind: vi.EvKeyDown, Arg1: 'm'})
	if u.dlg == nil || u.dlgAct != dlgMove {
		t.Fatal("move prompt did not open")
	}
	for _, ch := range "Trash" {
		u.key(vi.Event{Kind: vi.EvKeyDown, Arg1: uint32(ch)})
	}
	u.key(vi.Event{Kind: vi.EvKeyDown, Arg0: keyEnter})
	if moved != "Trash" {
		t.Fatalf("move dest %q", moved)
	}
}
