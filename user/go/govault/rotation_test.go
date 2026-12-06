package main

// M223c (#4100): the rotation/revocation host legs. Every kernel boundary is
// a seam, so these tests pin the exact wire line, the generation compare,
// the writer-image rule, and the refusal toast without booting a VM.
import (
	"strings"
	"testing"

	"virelai/tabapp"
	"virelai/vaultlib"
	"virelai/vi"
)

func secretRecord(name, value string, generation uint64) vi.SecretRecord {
	var r vi.SecretRecord
	copy(r.Key[:], name)
	copy(r.Val[:], value)
	r.KeyLen = uint32(len(name))
	r.ValLen = uint32(len(value))
	r.Generation = generation
	r.UID = vi.UidUser
	return r
}

func stubRotationSeams(t *testing.T, rows []vi.SecretRecord) (receipts *string, toasts *string) {
	t.Helper()
	oldPrincipal, oldList := storePrincipal, storeList
	oldRotate, oldRevoke := storeRotateAsk, storeRevokeAsk
	oldTime, oldAppend, oldNotify := timeFn, rcptAppend, notifyFn
	t.Cleanup(func() {
		storePrincipal, storeList = oldPrincipal, oldList
		storeRotateAsk, storeRevokeAsk = oldRotate, oldRevoke
		timeFn, rcptAppend, notifyFn = oldTime, oldAppend, oldNotify
	})
	storePrincipal = func() (uint32, uint32, bool) { return vi.UidUser, 0, true }
	storeList = func(dst []vi.SecretRecord) (int, int64) {
		n := copy(dst, rows)
		return n, 0
	}
	timeFn = func() int64 { return 1729440000 }
	var rcpts, tst string
	receipts, toasts = &rcpts, &tst
	rcptAppend = func(path string, b []byte) int64 {
		rcpts += string(b)
		return 0
	}
	notifyFn = func(ta *tabapp.TabApp, text string) bool {
		tst += text + "\n"
		return true
	}
	return receipts, toasts
}

// Rotation stages only a compare-and-rotate ask: no direct write, the exact
// generation slot 70 reported, and a v1 three-field line with no apps field.
// The absent fourth field is the writer-image rule made structural — the
// gesture cannot bind the row back to GOVAULT.ELF.
func TestRotateStagesConditionalAskWithoutSelfBinding(t *testing.T) {
	rows, _ := stubRotationSeams(t, []vi.SecretRecord{secretRecord("bank", "old", 9)})
	var expected uint64
	var line string
	storeRotateAsk = func(gen uint64, l string) int64 {
		expected, line = gen, l
		return 7
	}

	a := vaultApp(vaultlib.Entry{Name: []byte("bank"), Secret: []byte("fresh-value")})
	a.rotate()

	if expected != 9 || line != "bank\t1000\tfresh-value" {
		t.Fatalf("rotate ask gen=%d line=%q, want gen=9 bank\\t1000\\tfresh-value", expected, line)
		if len(a.asks) != 1 || a.asks[0].op != pendingRotate || a.asks[0].id != 7 {
			t.Fatalf("asks=%+v, want pending rotate id=7", a.asks)
		}
	}
	if strings.Contains(line, "GOVAULT.ELF") || len(strings.Split(line, "\t")) != 3 {
		t.Fatalf("rotation line %q must carry no writer/consumer binding", line)
	}
	if len(a.asks) != 1 || a.asks[0] != (pendingAsk{id: 7, key: "bank", op: pendingRotate}) {
		t.Fatalf("asks=%+v, want the staged rotate", a.asks)
	}
	if *rows != "1729440000 rotate bank\n" {
		t.Fatalf("receipts=%q, want the names-only rotate row", *rows)
	}
	if strings.Contains(*rows, "fresh-value") || strings.Contains(a.status, "fresh-value") {
		t.Fatal("a secret value reached the receipt or status surface")
	}
}

// Rotation refuses row-syntax bytes before the generation read or the ask.
// The tabbed value is the confidentiality/binding attack: if concatenated,
// its suffix would become the fourth/apps field. The central storeLine
// guard is pinned too, so a future caller cannot bypass the gesture-level
// refusal.
func TestRotateRefusesRowSyntaxBytes(t *testing.T) {
	_, toasts := stubRotationSeams(t, []vi.SecretRecord{secretRecord("bank", "old", 9)})
	calls := 0
	storeRotateAsk = func(gen uint64, line string) int64 {
		calls++
		return 1
	}

	if line, rc := storeLine("bank", "prefix\tGOSSHD.ELF", false); rc != -vi.ErrEINVAL || line != "" {
		t.Fatalf("storeLine accepted the tabbed value as %q rc=%d", line, rc)
	}

	a := vaultApp(vaultlib.Entry{Name: []byte("bank"), Secret: []byte("prefix\tGOSSHD.ELF")})
	a.rotate()
	if calls != 0 || len(a.asks) != 0 {
		t.Fatalf("tabbed value reached the rotate seam: calls=%d asks=%v", calls, a.asks)
	}
	want := "rotate: tab/newline cannot be represented in a store row"
	if a.status != want || strings.Contains(a.status, "GOSSHD.ELF") || strings.Contains(*toasts, "GOSSHD.ELF") {
		t.Fatalf("status=%q toasts=%q, want the syntax refusal without value bytes", a.status, *toasts)
	}

	a = vaultApp(vaultlib.Entry{Name: []byte("bank\tbad"), Secret: []byte("fresh")})
	a.rotate()
	if calls != 0 || len(a.asks) != 0 || a.status != want {
		t.Fatalf("tabbed key: calls=%d asks=%v status=%q", calls, a.asks, a.status)
	}
}

// Revocation carries no value, but the key is still row syntax: a tabbed
// name must refuse before the conditional ask is staged.
func TestRevokeRefusesRowSyntaxBytes(t *testing.T) {
	stubRotationSeams(t, []vi.SecretRecord{secretRecord("bank", "old", 9)})
	calls := 0
	storeRevokeAsk = func(gen uint64, line string) int64 {
		calls++
		return 1
	}

	a := vaultApp(vaultlib.Entry{Name: []byte("bank\tbad"), Secret: []byte("fresh")})
	a.revoke()
	want := "revoke: tab/newline cannot be represented in a store row"
	if calls != 0 || len(a.asks) != 0 || a.status != want {
		t.Fatalf("tabbed key: calls=%d asks=%v status=%q", calls, a.asks, a.status)
	}
}

// Revocation is the same consent-gated compare, with exactly `key<TAB>uid`
// on the wire — no value and no binding input.
func TestRevokeStagesConditionalAsk(t *testing.T) {
	rows, _ := stubRotationSeams(t, []vi.SecretRecord{secretRecord("bank", "old", 11)})
	var expected uint64
	var line string
	storeRevokeAsk = func(gen uint64, l string) int64 {
		expected, line = gen, l
		return 8
	}

	a := vaultApp(vaultlib.Entry{Name: []byte("bank"), Secret: []byte("new")})
	a.revoke()

	if expected != 11 || line != "bank\t1000" {
		t.Fatalf("revoke ask gen=%d line=%q, want gen=11 bank\\t1000", expected, line)
	}
	if len(a.asks) != 1 || a.asks[0] != (pendingAsk{id: 8, key: "bank", op: pendingRevoke}) {
		t.Fatalf("asks=%+v, want the staged revoke", a.asks)
	}
	if *rows != "1729440000 revoke bank\n" {
		t.Fatalf("receipts=%q, want the names-only revoke row", *rows)
	}
}

// Unknown rows and stale generations are preflight/kernel refusals, never
// silently serviced: no ask is staged and the user gets a toast naming the
// row. The unknown case is also the post-revoke servability probe — a row
// absent from slot 70 cannot be rotated again.
func TestMutationRefusalToastsForUnknownRows(t *testing.T) {
	_, toasts := stubRotationSeams(t, nil)
	calls := 0
	storeRotateAsk = func(gen uint64, line string) int64 { calls++; return 1 }

	a := vaultApp(vaultlib.Entry{Name: []byte("bank"), Secret: []byte("new")})
	a.rotate()
	if calls != 0 || len(a.asks) != 0 || a.status != "rotate unknown bank" {
		t.Fatalf("unknown rotate: calls=%d asks=%v status=%q", calls, a.asks, a.status)
	}
	if !strings.Contains(*toasts, "rotate unknown bank\n") {
		t.Fatalf("toasts=%q, want the unknown-row toast", *toasts)
	}
}

func TestMutationRefusalToastsForStaleRows(t *testing.T) {
	_, toasts := stubRotationSeams(t, []vi.SecretRecord{secretRecord("bank", "old", 4)})
	storeRotateAsk = func(gen uint64, line string) int64 { return -vi.ErrEAGAIN }

	a := vaultApp(vaultlib.Entry{Name: []byte("bank"), Secret: []byte("new")})
	a.rotate()
	if len(a.asks) != 0 || a.status != "rotate stale bank" {
		t.Fatalf("stale rotate: asks=%v status=%q", a.asks, a.status)
	}
	if !strings.Contains(*toasts, "rotate stale bank\n") {
		t.Fatalf("toasts=%q, want the stale-row toast", *toasts)
	}
}

// The verdict poll keeps the operations distinct: a granted rotate, a denied
// revoke, and a commit-time conditional refusal all receipt their own arc.
func TestPollAsksMutationVerdicts(t *testing.T) {
	rows := stubAskSeams(t, nil, func(id int64) int64 {
		switch id {
		case 1:
			return vi.SecretAskCommitted
		case 2:
			return vi.SecretAskDropped
		}
		return vi.SecretAskRefused
	})
	var toasts string
	oldNotify := notifyFn
	t.Cleanup(func() { notifyFn = oldNotify })
	notifyFn = func(ta *tabapp.TabApp, text string) bool { toasts += text + "\n"; return true }

	a := vaultApp()
	a.asks = []pendingAsk{
		{id: 1, key: "bank", op: pendingRotate},
		{id: 2, key: "bank", op: pendingRevoke},
		{id: 3, key: "bank", op: pendingRotate},
	}
	a.pollAsks()

	if len(a.asks) != 0 {
		t.Fatalf("asks=%+v, want all terminal verdicts consumed", a.asks)
	}
	for _, want := range []string{
		"1729440000 rotate-grant bank\n",
		"1729440000 revoke-deny bank\n",
		"1729440000 rotate-refused bank\n",
	} {
		if !strings.Contains(*rows, want) {
			t.Fatalf("receipts=%q, missing %q", *rows, want)
		}
	}
	if !strings.Contains(toasts, "rotate refused bank\n") {
		t.Fatalf("toasts=%q, want the commit refusal toast", toasts)
	}
}
