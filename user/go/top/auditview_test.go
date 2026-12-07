package main

// ADR 0052 D4 / M109c: the agent-activity tab's decode, MAC verdicts,
// ordering, and marker text against a staged lane.

import (
	"encoding/binary"
	"strings"
	"testing"

	"virelai/shlib"
	"virelai/vi"
)

// agentTestKey is the lane key the fixtures are signed with;
// assistTestKey signs the M205d assist lane's fixtures under the
// second row GOTOP also reads.
var agentTestKey = []byte("a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5")
var assistTestKey = []byte("b5b5b5b5b5b5b5b5b5b5b5b5b5b5b5b5")

// rcptBody renders a staged receipt file: line 1 verbatim plus the MAC the
// writer would have emitted under key (or a forged one when forge=true).
func rcptBody(key []byte, line1 string, forge bool) []byte {
	mac := shlib.HMACSHA256(key, []byte(line1))
	digits := "0123456789abcdef"
	var b [64]byte
	for i := 0; i < 32; i++ {
		b[2*i] = digits[mac[i]>>4]
		b[2*i+1] = digits[mac[i]&0xf]
	}
	if forge {
		b[0] = '0'
		if mac[0]>>4 == 0 {
			b[0] = '1'
		}
	}
	return []byte(line1 + "\n" + string(b[:]) + "\n")
}

// fakeAgentLane installs the view's seams over an in-memory share: files
// maps "/host/AGENT/AUDIT/<name>" (and "/host/ASSIST/AUDIT/<name>" for
// the M205d lane) to bodies; listed=false makes the agent lane's read
// fail like a missing lane, and the assist lane lists only when the
// map carries its files. The assist key is served unless a test
// overrides agentKeyFn itself.
func fakeAgentLane(t *testing.T, files map[string][]byte, key []byte, listed bool) {
	t.Helper()
	prevL, prevR, prevK, prevD := agentListFn, agentReadFn, agentKeyFn, agentDenialsFn
	agentListFn = func(dir string) ([]vi.DirItem, error) {
		var pfx string
		switch dir {
		case agentCanon:
			if !listed {
				return nil, vi.ErrPeerGone
			}
			pfx = agentHostDir
		case assistCanon:
			pfx = assistHostDir
		default:
			t.Fatalf("ListDirAt(%q)", dir)
		}
		var items []vi.DirItem
		for p := range files {
			if strings.HasPrefix(p, pfx) {
				items = append(items, vi.DirItem{Name: p[len(pfx):]})
			}
		}
		if dir == assistCanon && len(items) == 0 {
			return nil, vi.ErrPeerGone // no staged lane reads as a missing lane
		}
		return items, nil
	}
	agentReadFn = func(path string, max int) ([]byte, int64) {
		b, ok := files[path]
		if !ok || b == nil {
			return nil, -vi.ErrENOENT
		}
		if len(b) > max {
			b = b[:max]
		}
		return append([]byte(nil), b...), int64(len(b))
	}
	agentKeyFn = func(name string, out []byte) int {
		switch name {
		case agentSecret:
			if key == nil {
				return -1
			}
			return copy(out, key)
		case assistSecret:
			return copy(out, assistTestKey)
		}
		return -1
	}
	// The ring defaults to the unprivileged answer: slot 89's gate is the
	// seat / CAP_PROC_ADMIN, so a plain GOTOP reads -EACCES. Tests that
	// need receipts install their own drain via fakeAgentRing.
	agentDenialsFn = func(c uint64) ([]string, uint64, uint64, int64) {
		return nil, c, 0, -vi.ErrEACCES
	}
	t.Cleanup(func() {
		agentListFn, agentReadFn, agentKeyFn, agentDenialsFn = prevL, prevR, prevK, prevD
	})
}

// fakeAgentRing stages the slot-89 op-2 drain: the verbatim receipt
// lines, the dropped count, and the return code.
func fakeAgentRing(t *testing.T, lines []string, dropped uint64, rc int64) {
	t.Helper()
	prev := agentDenialsFn
	agentDenialsFn = func(c uint64) ([]string, uint64, uint64, int64) {
		return lines, c + uint64(len(lines)), dropped, rc
	}
	t.Cleanup(func() { agentDenialsFn = prev })
}

func rcptLine(seq, agent, verb, args, result string) string {
	return `{"seq":` + seq + `,"epoch":"01020304","agent":"` + agent +
		`","verb":"` + verb + `","args":` + args +
		`,"ts":1761234567,"mono":42,"result":"` + result + `"}`
}

func TestAgentViewRendersReceipts(t *testing.T) {
	files := map[string][]byte{
		agentHostDir + "RCPT-01020304-00000001": rcptBody(agentTestKey,
			rcptLine("1", "-", "session", `{"event":"open"}`, "ok"), false),
		agentHostDir + "RCPT-01020304-00000002": rcptBody(agentTestKey,
			rcptLine("2", "devin", "fs.write", `{"path":"HELLO.TXT","size":27,"sha256_8":"01234567"}`, "ok"), false),
		agentHostDir + "RCPT-01020304-00000003": rcptBody(agentTestKey,
			rcptLine("3", "viewer", "fs.read", `{"path":"SEED.TXT"}`, "cap_required:file"), false),
		agentHostDir + "RCPT-01020304-00000004": rcptBody(agentTestKey,
			rcptLine("4", "mallory", "gosh.run", `{"cmd":"rm -rf /"}`, "ok"), true), // forged
		agentHostDir + "RCPT-01020304-00000005": []byte("not json\n" + strings.Repeat("0", 64) + "\n"),
		// F4 (#3391): a MAC-verified body under a name its own epoch+seq
		// does not recompute is a replay — flagged forged.
		agentHostDir + "RCPT-01020304-00000008": rcptBody(agentTestKey,
			rcptLine("2", "devin", "fs.write", `{"path":"HELLO.TXT","size":27,"sha256_8":"01234567"}`, "ok"), false),
		agentHostDir + "RCPT-01020304-0000000~": rcptBody(agentTestKey, "{}", false),
		agentHostDir + "OTHER.TXT":              rcptBody(agentTestKey, "{}", false),
	}
	fakeAgentLane(t, files, agentTestKey, true)
	v := NewAgentView()
	v.Refresh()
	if len(v.rows) != 6 {
		t.Fatalf("rows = %d (temps/foreign files must be skipped)", len(v.rows))
	}
	// Newest first, and the marks land: 3 verified, 2 forged, 1 malformed.
	if v.rows[0].mark != markForged {
		t.Fatalf("replayed row = %+v", v.rows[0])
	}
	if v.rows[1].mark != markMalformed {
		t.Fatalf("row1 = %+v", v.rows[1])
	}
	if v.rows[2].agent != "mallory" || v.rows[2].mark != markForged {
		t.Fatalf("row2 = %+v", v.rows[2])
	}
	if v.nVerif != 3 || v.nBad != 3 {
		t.Fatalf("verdicts = %d verified %d bad", v.nVerif, v.nBad)
	}
	m := v.Marker()
	if !strings.Contains(m, "top: agent n=6 verified=3 bad=3 key=yes") {
		t.Fatalf("marker = %q", m)
	}
	rm, ok := v.RowMarker(3)
	if !ok || rm != "top: agent rcpt lane=agent agent=viewer verb=fs.read result=cap_required:file mark=v" {
		t.Fatalf("row marker = %q ok=%v", rm, ok)
	}
	text := strings.Join(v.Lines(), "\n")
	for _, want := range []string{
		"devin    agent     fs.write      HELLO.TXT", "cap_required:file",
		"mallory  agent     gosh.run",
	} {
		if !strings.Contains(text, want) {
			t.Fatalf("lines missing %q:\n%s", want, text)
		}
	}
	if !strings.Contains(text, "rm -rf /") {
		t.Fatalf("cmd arg summary missing:\n%s", text)
	}
}

// --- M205d (#3811): the second lane -------------------------------------------

// assistRcptLine renders an assist-lane receipt line 1: the agentd
// shape plus the caller field GOASSIST writes.
func assistRcptLine(seq, agent, caller, verb, args, result string) string {
	return `{"seq":` + seq + `,"epoch":"10111213","agent":"` + agent +
		`","caller":"` + caller + `","verb":"` + verb + `","args":` + args +
		`,"ts":1761234567,"mono":42,"result":"` + result + `"}`
}

// The second lane reads beside the first: the assist receipts verify
// under assist-hmac (never agent-hmac), each row names its lane and its
// caller, and a one-byte tamper marks forged like any other planting.
func TestAgentViewAssistLane(t *testing.T) {
	tampered := assistRcptLine("2", "C0001", "GOASSIST.ELF", "proc.list", `{}`, "ok")
	tampered = tampered[:20] + "X" + tampered[21:] // one-byte edit, MAC intact
	files := map[string][]byte{
		agentHostDir + "RCPT-01020304-00000001": rcptBody(agentTestKey,
			rcptLine("1", "-", "session", `{"event":"open"}`, "ok"), false),
		assistHostDir + "RCPT-10111213-00000001": rcptBody(assistTestKey,
			assistRcptLine("1", "C0001", "GOASSIST.ELF", "proc.list", `{}`, "ok"), false),
		assistHostDir + "RCPT-10111213-00000002": rcptBody(assistTestKey, tampered, false),
		assistHostDir + "NOISE.TXT":              []byte("x\n"),
	}
	fakeAgentLane(t, files, agentTestKey, true)
	v := NewAgentView()
	v.Refresh()
	if !v.alisted || len(v.arows) != 2 {
		t.Fatalf("assist lane: listed=%v rows=%d", v.alisted, len(v.arows))
	}
	// Newest first: the tampered seq-2 receipt leads, seq-1 verifies.
	if v.arows[0].mark != markForged || v.arows[1].mark != markVerified {
		t.Fatalf("assist marks = %c %c", v.arows[0].mark, v.arows[1].mark)
	}
	if v.anVerif != 1 || v.anBad != 1 {
		t.Fatalf("assist verdicts = %d/%d", v.anVerif, v.anBad)
	}
	// The assist lane's own key, not agent-hmac: a body MAC'd under the
	// agent key would be forged here, and these verify.
	m := v.Marker()
	if !strings.Contains(m, "assist n=2 verified=1 bad=1 akey=yes") {
		t.Fatalf("marker = %q", m)
	}
	rm, ok := v.RowMarker(1) // row 0 is the agent lane's
	if !ok || !strings.Contains(rm, "lane=assist") || !strings.Contains(rm, "mark=!") {
		t.Fatalf("tampered assist row marker = %q ok=%v", rm, ok)
	}
	rm, ok = v.RowMarker(2)
	if !ok || rm != "top: agent rcpt lane=assist agent=C0001 caller=GOASSIST.ELF verb=proc.list result=ok mark=v" {
		t.Fatalf("assist row marker = %q ok=%v", rm, ok)
	}
	text := strings.Join(v.Lines(), "\n")
	for _, want := range []string{"assist lane", "assist C0001", "user"} {
		if !strings.Contains(text, want) {
			t.Fatalf("lines missing %q:\n%s", want, text)
		}
	}
	// The principal filter groups assist rows with the user's activity:
	// filter=agent hides them, filter=user keeps them.
	v.CycleFilter() // user
	if rm, ok = v.RowMarker(0); !ok || !strings.Contains(rm, "lane=assist") {
		t.Fatalf("user filter row0 = %q ok=%v", rm, ok)
	}
	v.CycleFilter() // agent
	if rm, ok = v.RowMarker(0); !ok || !strings.Contains(rm, "lane=agent") {
		t.Fatalf("agent filter row0 = %q ok=%v", rm, ok)
	}
	if _, ok = v.RowMarker(1); ok {
		t.Fatal("agent filter must hide the assist rows")
	}
}

// An unserved assist-hmac row downgrades the assist marks to '?' — the
// agent lane's verdicts are untouched (each key stands alone).
func TestAgentViewAssistNoKey(t *testing.T) {
	files := map[string][]byte{
		agentHostDir + "RCPT-01020304-00000001": rcptBody(agentTestKey,
			rcptLine("1", "devin", "proc.list", `{}`, "ok"), false),
		assistHostDir + "RCPT-10111213-00000001": rcptBody(assistTestKey,
			assistRcptLine("1", "C0001", "GOASSIST.ELF", "proc.list", `{}`, "ok"), false),
	}
	fakeAgentLane(t, files, agentTestKey, true)
	prev := agentKeyFn
	agentKeyFn = func(name string, out []byte) int {
		if name == agentSecret {
			return copy(out, agentTestKey)
		}
		return -1
	}
	t.Cleanup(func() { agentKeyFn = prev })
	v := NewAgentView()
	v.Refresh()
	if len(v.arows) != 1 || v.arows[0].mark != markUnknownKey {
		t.Fatalf("assist rows = %+v", v.arows)
	}
	if v.rows[0].mark != markVerified {
		t.Fatalf("agent row = %+v", v.rows[0])
	}
	if !strings.Contains(v.Marker(), "akey=no") {
		t.Fatalf("marker = %q", v.Marker())
	}
}

func TestAgentViewNoKeyMarksUnknown(t *testing.T) {
	files := map[string][]byte{
		agentHostDir + "RCPT-01020304-00000001": rcptBody(agentTestKey,
			rcptLine("1", "devin", "proc.list", `{}`, "ok"), false),
	}
	fakeAgentLane(t, files, nil, true) // the row is not served to GOTOP
	v := NewAgentView()
	v.Refresh()
	if len(v.rows) != 1 || v.rows[0].mark != markUnknownKey {
		t.Fatalf("rows = %+v", v.rows)
	}
	if v.nVerif != 0 || v.nBad != 0 {
		t.Fatalf("verdicts = %d/%d", v.nVerif, v.nBad)
	}
	if !strings.Contains(v.Marker(), "key=no") {
		t.Fatalf("marker = %q", v.Marker())
	}
}

// A name the listing carries but the share no longer holds (dropped
// between the list and the read — the writer's 64-bound rotation races
// the view) renders as "missing", not as a silently dropped row.
func TestAgentViewMissingNamed(t *testing.T) {
	files := map[string][]byte{
		agentHostDir + "RCPT-01020304-00000001": rcptBody(agentTestKey,
			rcptLine("1", "devin", "proc.list", `{}`, "ok"), false),
		agentHostDir + "RCPT-01020304-0000000f": nil, // listed, read fails
	}
	fakeAgentLane(t, files, agentTestKey, true)
	v := NewAgentView()
	v.Refresh()
	if len(v.rows) != 2 {
		t.Fatalf("rows = %d", len(v.rows))
	}
	if v.rows[0].result != "missing" || v.rows[0].mark != markMalformed {
		t.Fatalf("missing row = %+v", v.rows[0])
	}
	if v.nBad != 1 {
		t.Fatalf("bad = %d", v.nBad)
	}
}

func TestAgentViewNoLane(t *testing.T) {
	fakeAgentLane(t, nil, agentTestKey, false)
	v := NewAgentView()
	v.Refresh()
	if v.listed {
		t.Fatal("a missing lane must not list")
	}
	lines := v.Lines()
	if len(lines) == 0 || !strings.Contains(lines[0], "no audit lane") {
		t.Fatalf("lines = %v", lines)
	}
	// The kernel section still renders — the ring answers independently
	// of the lane (here: refused, the unprivileged GOTOP answer).
	if !strings.Contains(strings.Join(lines, "\n"), "kernel receipts") {
		t.Fatalf("kernel section missing:\n%v", lines)
	}
}

func TestReceiptNameFilter(t *testing.T) {
	for _, good := range []string{"RCPT-00000001-00000001", "RCPT-abcdef01-ABCDEF01"} {
		if !receiptNameOK(good) {
			t.Fatalf("receiptNameOK(%q) = false", good)
		}
	}
	for _, bad := range []string{
		"RCPT-00000001-00000001~", "RCPT-00000001-0000000", "RCPT-00000001-000000001",
		"RCPT-0000000g-00000001", "RCPT_00000001-00000001", "rcpt-00000001-00000001",
	} {
		if receiptNameOK(bad) {
			t.Fatalf("receiptNameOK(%q) = true", bad)
		}
	}
}

// The scanner refuses the shapes a planted file would carry (trailing
// junk, a broken string, an unclosed object) — never a half-read receipt.
func TestScanFlatRefusesDirty(t *testing.T) {
	if _, ok := scanFlat([]byte(`{"a":1,"b":"x"}`)); !ok {
		t.Fatal("a clean flat object refused")
	}
	f, ok := scanFlat([]byte(`{"a":{},"b":1}`))
	if !ok || len(f["a"]) != 2 {
		t.Fatalf("nested object scan = %v %v", f, ok)
	}
	for _, bad := range []string{
		`{"a":1}x`, `{"a":`, `{"a":"x`, `[1]`, `{"a":1,"a":2`, `nope`,
	} {
		if _, ok := scanFlat([]byte(bad)); ok {
			t.Fatalf("scanFlat(%q) accepted", bad)
		}
	}
}

// --- M173c (#3044): kernel receipts + the principal filter ---------------------

// agentTestRing is the staged drain the kernel would answer on this boot:
// one user denial, one agent denial, a system receipt, a pre-`uid=` line
// (decodes "?"), and a non-receipt line the parser must skip.
var agentTestRing = []string{
	"RCPT stage=exec sha256=aa verdict=audit:net_denied name=CONFINE.BIN word=net uid=1000",
	"RCPT stage=exec sha256=bb verdict=refused:debug_denied name=AGENTD.ELF word=debug uid=2000",
	"RCPT stage=kernel sha256=cc verdict=measured uid=0",
	"RCPT stage=exec sha256=dd verdict=audit:file_denied name=OLD.BIN word=file",
	"not a receipt",
}

func TestAgentViewKernelReceipts(t *testing.T) {
	files := map[string][]byte{
		agentHostDir + "RCPT-01020304-00000001": rcptBody(agentTestKey,
			rcptLine("1", "devin", "proc.list", `{}`, "ok"), false),
	}
	fakeAgentLane(t, files, agentTestKey, true)
	fakeAgentRing(t, agentTestRing, 4, 0)
	v := NewAgentView()
	v.Refresh()
	if len(v.krows) != 4 {
		t.Fatalf("krows = %d (the non-receipt line must be skipped)", len(v.krows))
	}
	want := []string{"user", "agent", "system", "?"}
	for i, c := range want {
		if v.krows[i].class != c {
			t.Fatalf("krows[%d].class = %q want %q", i, v.krows[i].class, c)
		}
	}
	if !strings.Contains(v.Marker(), "krcpts=4") || !strings.Contains(v.Marker(), "filter=all") {
		t.Fatalf("marker = %q", v.Marker())
	}
	text := strings.Join(v.Lines(), "\n")
	for _, want := range []string{
		"kernel receipts", "audit:net_denied", "CONFINE.BIN", "user",
		"refused:debug_denied", "AGENTD.ELF",
	} {
		if !strings.Contains(text, want) {
			t.Fatalf("lines missing %q:\n%s", want, text)
		}
	}
	// The kernel rows follow the lane rows in the marker dump.
	rm, ok := v.RowMarker(1)
	if !ok || rm != "top: agent krcpt uid=1000 class=user verdict=audit:net_denied name=CONFINE.BIN word=net" {
		t.Fatalf("kernel row marker = %q ok=%v", rm, ok)
	}
	rm, ok = v.RowMarker(3)
	if !ok || !strings.Contains(rm, "uid=0 class=system") {
		t.Fatalf("system row marker = %q ok=%v", rm, ok)
	}
	// The pre-uid receipt reports honestly: no uid field, class "?".
	rm, ok = v.RowMarker(4)
	if !ok || !strings.Contains(rm, "uid=- class=?") {
		t.Fatalf("legacy row marker = %q ok=%v", rm, ok)
	}
}

func TestAgentViewPrincipalFilter(t *testing.T) {
	files := map[string][]byte{
		agentHostDir + "RCPT-01020304-00000001": rcptBody(agentTestKey,
			rcptLine("1", "devin", "fs.write", `{"path":"A.TXT"}`, "ok"), false),
	}
	fakeAgentLane(t, files, agentTestKey, true)
	fakeAgentRing(t, agentTestRing, 0, 0)
	v := NewAgentView()
	v.Refresh()

	if got := v.CycleFilter(); got != "user" {
		t.Fatalf("filter = %q want user", got)
	}
	// user: the lane (all agent-class) hides; only the uid=1000 receipt stays.
	if m, ok := v.RowMarker(0); !ok || !strings.Contains(m, "uid=1000") {
		t.Fatalf("user row0 = %q ok=%v", m, ok)
	}
	if _, ok := v.RowMarker(1); ok {
		t.Fatal("user filter must leave exactly one visible row")
	}
	text := strings.Join(v.Lines(), "\n")
	if strings.Contains(text, "devin") || strings.Contains(text, "AGENTD.ELF") {
		t.Fatalf("user filter leaked agent rows:\n%s", text)
	}
	if !strings.Contains(v.Marker(), "filter=user") {
		t.Fatalf("marker = %q", v.Marker())
	}

	if got := v.CycleFilter(); got != "agent" {
		t.Fatalf("filter = %q want agent", got)
	}
	// agent: the lane row plus the uid=2000 receipt; uid=1000/system hide.
	rm, ok := v.RowMarker(0)
	if !ok || !strings.Contains(rm, "agent=devin") {
		t.Fatalf("agent row0 = %q ok=%v", rm, ok)
	}
	rm, ok = v.RowMarker(1)
	if !ok || !strings.Contains(rm, "uid=2000 class=agent") {
		t.Fatalf("agent row1 = %q ok=%v", rm, ok)
	}
	if _, ok = v.RowMarker(2); ok {
		t.Fatal("agent filter must leave exactly two visible rows")
	}

	if got := v.CycleFilter(); got != "all" {
		t.Fatalf("filter = %q want all", got)
	}
	if _, ok := v.RowMarker(4); !ok {
		t.Fatal("all must restore every visible row")
	}
}

func TestAgentViewRingRefused(t *testing.T) {
	files := map[string][]byte{
		agentHostDir + "RCPT-01020304-00000001": rcptBody(agentTestKey,
			rcptLine("1", "devin", "proc.list", `{}`, "ok"), false),
	}
	fakeAgentLane(t, files, agentTestKey, true)
	// The default seam already answers -EACCES (the unprivileged GOTOP
	// posture); an explicit install pins the intent.
	fakeAgentRing(t, nil, 0, -vi.ErrEACCES)
	v := NewAgentView()
	v.Refresh()
	if v.denialsErr == 0 || len(v.krows) != 0 {
		t.Fatalf("refused ring: err=%d rows=%d", v.denialsErr, len(v.krows))
	}
	if !strings.Contains(v.Marker(), "krcpts=?") {
		t.Fatalf("marker = %q", v.Marker())
	}
	if !strings.Contains(strings.Join(v.Lines(), "\n"), "refused: EACCES") {
		t.Fatalf("a refused ring must say so:\n%s", v.Lines())
	}
}

func fakeAgentAuditJournal(t *testing.T, batches map[vi.AuditPlane][]vi.AuditBatch) {
	t.Helper()
	prev := agentAuditReadFn
	calls := map[vi.AuditPlane][]uint64{}
	agentAuditReadFn = func(p vi.AuditPlane, watermark uint64) (vi.AuditBatch, int64, error) {
		calls[p] = append(calls[p], watermark)
		queue := batches[p]
		if len(queue) == 0 {
			return vi.AuditBatch{}, -vi.ErrEACCES, nil
		}
		b := queue[0]
		batches[p] = queue[1:]
		return b, 0, nil
	}
	t.Cleanup(func() {
		agentAuditReadFn = prev
		_ = calls
	})
}

func testTopAuditBatch(plane vi.AuditPlane, first, watermark, missed uint64, records ...vi.AuditRecord) vi.AuditBatch {
	return vi.AuditBatch{
		Header: vi.AuditBatchHeader{
			Version:       vi.AuditReadVersion,
			Plane:         uint64(plane),
			FirstSequence: first,
			Watermark:     watermark,
			Count:         uint64(len(records)),
			CompleteWord:  1,
			Missed:        missed,
			Written:       watermark,
			Overwritten:   missed,
		},
		Records: records,
	}
}

func TestAgentViewAuditJournalSection(t *testing.T) {
	files := map[string][]byte{}
	fakeAgentLane(t, files, nil, true)
	lifeRecord := vi.AuditRecord{
		Sequence:         7,
		Actor:            uint64(vi.AuditPrincipalProcess)<<56 | 44,
		Owner:            uint64(vi.AuditPrincipalProcess)<<56 | 44,
		Plane:            vi.AuditPlaneLifecycle,
		ObjectKind:       vi.AuditObjectProcess,
		Verb:             vi.AuditVerbCreate,
		Result:           vi.AuditResultAllowed,
		ObjectGeneration: 44,
		ObjectKeyLen:     8,
	}
	binary.LittleEndian.PutUint64(lifeRecord.ObjectKey[0:8], 44)
	denialRecord := vi.AuditRecord{
		Sequence:   8,
		Actor:      uint64(vi.AuditPrincipalProcess)<<56 | 45,
		Owner:      uint64(vi.AuditPrincipalProcess)<<56 | 45,
		Authority:  uint64(vi.AuditAuthorityPermissionWord)<<56 | 10,
		Plane:      vi.AuditPlaneDenial,
		ObjectKind: vi.AuditObjectMachine,
		Verb:       vi.AuditVerbRequest,
		Result:     vi.AuditResultDenied,
	}
	durableRecord := vi.AuditRecord{
		Sequence:         9,
		Actor:            uint64(vi.AuditPrincipalProcess)<<56 | 46,
		Owner:            uint64(vi.AuditPrincipalProcess)<<56 | 46,
		Plane:            vi.AuditPlaneDurable,
		ObjectKind:       vi.AuditObjectFile,
		Verb:             vi.AuditVerbCreate,
		Result:           vi.AuditResultAllowed,
		ObjectGeneration: 5,
		ObjectKeyLen:     16,
	}
	binary.LittleEndian.PutUint64(durableRecord.ObjectKey[0:8], 7)
	binary.LittleEndian.PutUint64(durableRecord.ObjectKey[8:16], 42)
	grantRecord := vi.AuditRecord{
		Sequence:   10,
		Actor:      uint64(vi.AuditPrincipalProcess)<<56 | 48,
		Owner:      uint64(vi.AuditPrincipalProcess)<<56 | 48,
		Plane:      vi.AuditPlaneAuthority,
		ObjectKind: vi.AuditObjectMachine,
		Verb:       vi.AuditVerbGrant,
		Result:     vi.AuditResultAllowed,
	}
	socketRecord := vi.AuditRecord{
		Sequence:         11,
		Actor:            uint64(vi.AuditPrincipalProcess)<<56 | 47,
		Owner:            uint64(vi.AuditPrincipalProcess)<<56 | 47,
		Plane:            vi.AuditPlaneLifecycle,
		ObjectKind:       vi.AuditObjectSocket,
		Verb:             vi.AuditVerbClose,
		Result:           vi.AuditResultAllowed,
		ObjectGeneration: 18,
		ObjectKeyLen:     8,
	}
	binary.LittleEndian.PutUint64(socketRecord.ObjectKey[0:8], 302)
	batches := map[vi.AuditPlane][]vi.AuditBatch{
		vi.AuditPlaneLifecycle: {testTopAuditBatch(vi.AuditPlaneLifecycle, 3, 6, 2, lifeRecord, socketRecord)},
		vi.AuditPlaneDenial:    {testTopAuditBatch(vi.AuditPlaneDenial, 1, 1, 0, denialRecord)},
		vi.AuditPlaneDurable:   {testTopAuditBatch(vi.AuditPlaneDurable, 4, 5, 1, durableRecord)},
		vi.AuditPlaneAuthority: {testTopAuditBatch(vi.AuditPlaneAuthority, 2, 3, 0, grantRecord)},
	}
	fakeAgentAuditJournal(t, batches)

	v := NewAgentView()
	v.Refresh()
	lines := strings.Join(v.Lines(), "\n")
	for _, want := range []string{
		"audit journal (slot 97):",
		"lifecycle wm=6 first=3 n=2 missed=2 written=6 overwritten=2",
		"denial wm=1 first=1 n=1 missed=0 written=1 overwritten=0",
		"durable wm=5 first=4 n=1 missed=1 written=5 overwritten=1",
		"authority wm=3 first=2 n=1 missed=0 written=3 overwritten=0",
		"lifecycle seq=7 process create allowed obj=id=44 gen=44 actor=process:44",
		"denial seq=8 machine request denied obj=machine-singleton gen=0 actor=process:45 refusal=audit-reader",
		"durable seq=9 file create allowed obj=fs=7 inode=42 gen=5 actor=process:46",
		"authority seq=10 machine grant allowed obj=grant-policy gen=0 actor=process:48",
		"lifecycle seq=11 socket close allowed obj=handle=302 gen=18 actor=process:47",
	} {
		if !strings.Contains(lines, want) {
			t.Fatalf("lines missing %q:\n%s", want, lines)
		}
	}
	marker := v.Marker()
	for _, want := range []string{"lifewm=6", "lifemissed=2", "lifeov=2", "denialwm=1", "denialov=0", "durablewm=5", "durablemissed=1", "durableov=1", "authoritywm=3", "authorityov=0"} {
		if !strings.Contains(marker, want) {
			t.Fatalf("marker missing %q: %s", want, marker)
		}
	}
}

func TestAgentViewAuditJournalRefusalIsVisible(t *testing.T) {
	files := map[string][]byte{}
	fakeAgentLane(t, files, nil, true)
	prev := agentAuditReadFn
	agentAuditReadFn = func(p vi.AuditPlane, watermark uint64) (vi.AuditBatch, int64, error) {
		return vi.AuditBatch{}, -vi.ErrENOSYS, nil
	}
	t.Cleanup(func() { agentAuditReadFn = prev })
	v := NewAgentView()
	v.Refresh()
	lines := strings.Join(v.Lines(), "\n")
	if !strings.Contains(lines, "lifecycle: refused ENOSYS") || !strings.Contains(lines, "denial: refused ENOSYS") {
		t.Fatalf("journal refusal not visible:\n%s", lines)
	}
	if !strings.Contains(v.Marker(), "life=err") {
		t.Fatalf("marker does not name refusal: %s", v.Marker())
	}
}
