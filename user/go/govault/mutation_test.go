package main

// The M4072 mutation legs: edit/delete cancel and commit behavior, the named
// invalid-TOTP refusal, form zeroization on lock, and persistence round-trip
// through the same WriteFileSafe path the app uses in the guest. Everything
// here is class-A: time, randomness, file publication and receipts are seams.
import (
	"bytes"
	"testing"

	"virelai/vaultlib"
	"virelai/vi"
)

const mutationSeed = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"

type mutationCapture struct {
	writes   [][]byte
	receipts []byte
	attempts int
	fail     bool
}

func mutationEntries() []vaultlib.Entry {
	return []vaultlib.Entry{
		{Name: []byte("wifi"), Secret: []byte("s3cr3t"), Note: []byte("home"), Totp: []byte(mutationSeed)},
		{Name: []byte("bank"), Secret: []byte("hunter2"), Note: []byte("savings")},
	}
}

func mutationApp(t *testing.T) *app {
	t.Helper()
	key, err := vaultlib.DeriveKey(testPass, testSalt, testIters)
	if err != nil {
		t.Fatalf("DeriveKey: %v", err)
	}
	a := &app{path: vaultPath, mutSel: -1}
	a.add[0] = newField("name", vaultlib.MaxName, false)
	a.add[1] = newField("secret", vaultlib.MaxSecret, true)
	a.add[2] = newField("note", vaultlib.MaxNote, false)
	a.add[3] = newField("totp", vaultlib.MaxTotp, true)
	a.m.unlocked(mutationEntries(), key, append([]byte(nil), testSalt...), testIters, 0)
	return a
}

func installMutationSeams(t *testing.T) *mutationCapture {
	t.Helper()
	cap := &mutationCapture{}
	oldRand, oldWrite, oldMode := randFill, writeSafe, fileMode
	oldTime, oldAppend := timeFn, rcptAppend
	t.Cleanup(func() {
		randFill, writeSafe, fileMode = oldRand, oldWrite, oldMode
		timeFn, rcptAppend = oldTime, oldAppend
	})
	randFill = func(b []byte) bool {
		for i := range b {
			b[i] = byte(i + 1)
		}
		return true
	}
	writeSafe = func(path string, b []byte) int64 {
		if path != vaultPath {
			t.Errorf("write path = %q, want %q", path, vaultPath)
		}
		cap.attempts++
		if cap.fail {
			return -vi.ErrENOSPC
		}
		cap.writes = append(cap.writes, append([]byte(nil), b...))
		return 0
	}
	fileMode = func(path string, mode uint16) int64 { return 0 }
	timeFn = func() int64 { return 1729440000 }
	rcptAppend = func(path string, b []byte) int64 {
		if path != receiptPath {
			t.Errorf("receipt path = %q, want %q", path, receiptPath)
		}
		cap.receipts = append(cap.receipts, b...)
		return 0
	}
	return cap
}

func runeKey(r rune) vi.Event {
	return vi.Event{Kind: vi.EvKeyDown, Arg1: uint32(r)}
}

func keyCode(c uint32) vi.Event {
	return vi.Event{Kind: vi.EvKeyDown, Arg1: c}
}

func hidKey(hid uint32) vi.Event {
	return vi.Event{Kind: vi.EvKeyDown, Arg0: hid}
}

func typeRunes(key func(vi.Event) bool, s string) {
	for _, r := range s {
		key(runeKey(r))
	}
}

func assertFieldsZero(t *testing.T, a *app) {
	t.Helper()
	for i := range a.add {
		if len(a.add[i].buf) != 0 {
			t.Fatalf("field %d still holds %q", i, a.add[i].buf)
		}
		for j, b := range a.add[i].buf[:cap(a.add[i].buf)] {
			if b != 0 {
				t.Fatalf("field %d capacity byte %d survived the wipe", i, j)
			}
		}
	}
}

func assertEntryZeroed(t *testing.T, e vaultlib.Entry) {
	t.Helper()
	for field, b := range map[string][]byte{
		"name": e.Name, "secret": e.Secret, "note": e.Note, "totp": e.Totp,
	} {
		for i, v := range b {
			if v != 0 {
				t.Fatalf("%s byte %d survived the mutation wipe", field, i)
			}
		}
	}
}

func openLastWrite(t *testing.T, cap *mutationCapture) []vaultlib.Entry {
	t.Helper()
	if len(cap.writes) == 0 {
		t.Fatal("mutation did not publish through writeSafe")
	}
	entries, key, _, iters, err := vaultlib.Open(testPass, cap.writes[len(cap.writes)-1])
	if err != nil {
		t.Fatalf("published vault does not round-trip: %v", err)
	}
	defer vaultlib.Zero(key)
	if iters != testIters {
		t.Fatalf("published iters=%d, want %d", iters, testIters)
	}
	return entries
}

// Escape from the edit face is the cancel path: no mutation lands, the list
// returns, and every copied form byte — including the masked secret copy —
// is wiped. The vault entry itself is untouched.
func TestEditCancelWipesCopiedFields(t *testing.T) {
	a := mutationApp(t)
	if !a.keyList(runeKey('E')) || a.m.scr != scrEdit {
		t.Fatalf("'E' did not open the edit face: scr=%d", a.m.scr)
	}
	if string(a.add[0].buf) != "wifi" || string(a.add[1].buf) != "s3cr3t" ||
		string(a.add[2].buf) != "home" || string(a.add[3].buf) != mutationSeed {
		t.Fatalf("edit form was not prefilled honestly: %q/%q/%q/%q",
			a.add[0].buf, a.add[1].buf, a.add[2].buf, a.add[3].buf)
	}
	a.keyEdit(runeKey('X'))
	if !a.keyEdit(hidKey(hidEsc)) {
		t.Fatal("escape on the edit face must be handled as cancel")
	}
	if a.m.scr != scrList || a.status != "edit cancelled" {
		t.Fatalf("cancel: scr=%d status=%q", a.m.scr, a.status)
	}
	if string(a.m.entries[0].Name) != "wifi" || string(a.m.entries[0].Secret) != "s3cr3t" ||
		string(a.m.entries[0].Note) != "home" || string(a.m.entries[0].Totp) != mutationSeed {
		t.Fatalf("cancel mutated the entry: %+v", a.m.entries[0])
	}
	assertFieldsZero(t, a)
}

// Editing only the secret leaves the other fields byte-for-byte intact,
// hides any previous reveal of the row, appends the audit row, and publishes
// a vault that reopens to exactly the mutated entries. The sealed write and
// the state blob carry no plaintext entry material.
func TestEditCommitPreservesUntouchedFieldsAndRoundTrips(t *testing.T) {
	cap := installMutationSeams(t)
	a := mutationApp(t)
	old := a.m.entries[0]
	a.m.shown[0] = true

	if !a.keyList(runeKey('E')) {
		t.Fatal("'E' did not open the edit face")
	}
	a.keyEdit(keyCode(codeTab)) // name -> secret
	a.keyEdit(runeKey('!'))     // the only intentional mutation
	a.keyEdit(keyCode(codeTab)) // secret -> note
	a.keyEdit(keyCode(codeTab)) // note -> totp, the submit field
	if !a.keyEdit(keyCode(codeReturn)) {
		t.Fatal("return on the edit form must submit")
	}

	if a.m.scr != scrList {
		t.Fatalf("commit left scr=%d, want the list", a.m.scr)
	}
	e := a.m.entries[0]
	if string(e.Name) != "wifi" || string(e.Secret) != "s3cr3t!" ||
		string(e.Note) != "home" || string(e.Totp) != mutationSeed {
		t.Fatalf("edited entry = %q/%q/%q/%q", e.Name, e.Secret, e.Note, e.Totp)
	}
	if a.m.revealed(0) {
		t.Fatal("the edited row stayed revealed — a new secret must not face up implicitly")
	}
	assertEntryZeroed(t, old)
	assertFieldsZero(t, a)

	round := openLastWrite(t, cap)
	if len(round) != 2 || string(round[0].Name) != "wifi" || string(round[0].Secret) != "s3cr3t!" ||
		string(round[0].Note) != "home" || string(round[0].Totp) != mutationSeed ||
		string(round[1].Name) != "bank" || string(round[1].Secret) != "hunter2" {
		t.Fatalf("round-trip entries = %+v", round)
	}
	wantReceipt := "1729440000 edit wifi\n"
	if string(cap.receipts) != wantReceipt {
		t.Fatalf("receipts = %q, want %q", cap.receipts, wantReceipt)
	}
	for _, pt := range [][]byte{[]byte("s3cr3t!"), []byte("hunter2"), []byte(mutationSeed), testPass} {
		if bytes.Contains(cap.writes[len(cap.writes)-1], pt) {
			t.Fatalf("plaintext material %q in the sealed mutation write", pt)
		}
		if bytes.Contains(a.saveBlob(), pt) {
			t.Fatalf("plaintext material %q in the state blob", pt)
		}
	}
	if string(a.saveBlob()) != vaultPath {
		t.Fatalf("state blob = %q, want only the vault path", a.saveBlob())
	}
}

// A seed that does not parse is refused by name before mutation: the entry
// is unchanged, nothing publishes, and the copied form bytes still wipe.
func TestEditInvalidTotpRefusesWithoutMutation(t *testing.T) {
	cap := installMutationSeams(t)
	a := mutationApp(t)
	if !a.keyList(runeKey('E')) {
		t.Fatal("'E' did not open the edit face")
	}
	a.keyEdit(keyCode(codeTab))
	a.keyEdit(keyCode(codeTab))
	a.keyEdit(keyCode(codeTab))
	a.keyEdit(runeKey('!')) // appending makes the canonical seed undecodable
	a.keyEdit(keyCode(codeReturn))

	if a.m.scr != scrList || a.status != "totp: not a base32 seed" {
		t.Fatalf("invalid totp: scr=%d status=%q", a.m.scr, a.status)
	}
	e := a.m.entries[0]
	if string(e.Name) != "wifi" || string(e.Secret) != "s3cr3t" ||
		string(e.Note) != "home" || string(e.Totp) != mutationSeed {
		t.Fatalf("invalid totp mutated the entry: %+v", e)
	}
	if len(cap.writes) != 0 {
		t.Fatalf("invalid totp published %d writes, want none", len(cap.writes))
	}
	if len(cap.receipts) != 0 {
		t.Fatalf("invalid totp wrote receipts %q", cap.receipts)
	}
	assertFieldsZero(t, a)
}

// Delete is a two-step verb: 'd' only arms the confirm, 'n'/escape sheds it
// without mutation, and 'y' removes exactly the selected row. The committed
// removal wipes the dropped entry, receipts the name, and round-trips.
func TestDeleteRequiresConfirmAndRoundTrips(t *testing.T) {
	cap := installMutationSeams(t)
	a := mutationApp(t)
	old := a.m.entries[0]

	if !a.keyList(runeKey('d')) || a.m.scr != scrDelete {
		t.Fatalf("'d' did not arm the delete confirm: scr=%d", a.m.scr)
	}
	if a.keyDelete(runeKey('x')) || a.m.scr != scrDelete {
		t.Fatal("an unrelated key answered the delete confirm")
	}
	if !a.keyDelete(runeKey('n')) {
		t.Fatal("'n' must answer the delete confirm")
	}
	if a.m.scr != scrList || len(a.m.entries) != 2 || a.status != "delete cancelled" {
		t.Fatalf("cancel: scr=%d entries=%d status=%q", a.m.scr, len(a.m.entries), a.status)
	}
	if len(cap.writes) != 0 || len(cap.receipts) != 0 {
		t.Fatal("a cancelled delete mutated storage or receipts")
	}

	if !a.keyList(runeKey('d')) {
		t.Fatal("'d' did not re-arm the delete confirm")
	}
	if !a.keyDelete(hidKey(hidEsc)) {
		t.Fatal("escape must answer the delete confirm as cancel")
	}
	if len(a.m.entries) != 2 {
		t.Fatal("escape-cancelled delete removed an entry")
	}

	if !a.keyList(runeKey('d')) {
		t.Fatal("'d' did not arm the delete confirm for the commit leg")
	}
	if !a.keyDelete(runeKey('y')) {
		t.Fatal("'y' must confirm the delete")
	}
	if a.m.scr != scrList || len(a.m.entries) != 1 {
		t.Fatalf("delete commit: scr=%d entries=%d", a.m.scr, len(a.m.entries))
	}
	if string(a.m.entries[0].Name) != "bank" || string(a.m.entries[0].Secret) != "hunter2" {
		t.Fatalf("remaining entry = %+v", a.m.entries[0])
	}
	if a.m.sel != 0 || len(a.m.shown) != 0 {
		t.Fatalf("delete left sel=%d shown=%v", a.m.sel, a.m.shown)
	}
	assertEntryZeroed(t, old)

	round := openLastWrite(t, cap)
	if len(round) != 1 || string(round[0].Name) != "bank" || string(round[0].Secret) != "hunter2" {
		t.Fatalf("round-trip entries after delete = %+v", round)
	}
	wantReceipt := "1729440000 delete wifi\n"
	if string(cap.receipts) != wantReceipt {
		t.Fatalf("receipts = %q, want %q", cap.receipts, wantReceipt)
	}
}

// The edit face holds a second plaintext copy of the row while it stands.
// Locking with that face open must wipe both copies and land on the locked
// face — an edit-shaped screen with zeroed entries underneath is not a
// survivable state.
func TestLockWhileEditingWipesFormAndSession(t *testing.T) {
	a := mutationApp(t)
	if !a.keyList(runeKey('E')) {
		t.Fatal("'E' did not open the edit face")
	}
	a.lockSession(false)
	if a.m.scr != scrLocked {
		t.Fatalf("lock while editing left scr=%d, want locked", a.m.scr)
	}
	if a.m.entries != nil || a.m.key != nil {
		t.Fatal("lock left session material installed")
	}
	assertFieldsZero(t, a)
}

// A rename uses the same form and receipts the post-edit name. Because the
// input buffers are copies, cancelling after mutating a buffered byte cannot
// reach back into the vault row that prefill copied from.
func TestEditRenameAndPrefillDoesNotAliasEntry(t *testing.T) {
	cap := installMutationSeams(t)
	a := mutationApp(t)
	if !a.keyList(runeKey('E')) {
		t.Fatal("'E' did not open the edit face")
	}
	a.keyEdit(runeKey('2')) // caret starts after the prefilled name: wifi -> wifi2
	a.keyEdit(keyCode(codeTab))
	a.keyEdit(keyCode(codeTab))
	a.keyEdit(keyCode(codeTab))
	a.keyEdit(keyCode(codeReturn))
	e := a.m.entries[0]
	if string(e.Name) != "wifi2" || string(e.Secret) != "s3cr3t" ||
		string(e.Note) != "home" || string(e.Totp) != mutationSeed {
		t.Fatalf("rename entry = %+v", e)
	}
	if string(cap.receipts) != "1729440000 edit wifi2\n" {
		t.Fatalf("rename receipts = %q", cap.receipts)
	}

	// Re-open and scribble in the copied input buffer directly. Escape must
	// prove the form never aliased the vault row: only the copy is zeroed.
	if !a.keyList(runeKey('E')) {
		t.Fatal("'E' did not reopen the edit face")
	}
	a.add[0].buf[0] = 'X'
	a.add[1].buf[0] = 'X'
	if !a.keyEdit(hidKey(hidEsc)) {
		t.Fatal("escape did not cancel the reopened edit")
	}
	if string(a.m.entries[0].Name) != "wifi2" || string(a.m.entries[0].Secret) != "s3cr3t" {
		t.Fatalf("cancelled input copy aliased the entry: %+v", a.m.entries[0])
	}
	assertFieldsZero(t, a)
}

// Removing the tail row cannot leave selection one past the end. Removing a
// middle row cannot let the next row inherit the removed row's reveal bit:
// reveal state is row identity, not an integer that shifts underneath it.
func TestDeleteSelectionClampAndRevealIdentity(t *testing.T) {
	entries := []vaultlib.Entry{
		{Name: []byte("one"), Secret: []byte("s1")},
		{Name: []byte("two"), Secret: []byte("s2")},
		{Name: []byte("three"), Secret: []byte("s3")},
	}
	m := &model{entries: entries, sel: 2, shown: map[int]bool{2: true}}
	oldTail := m.entries[2]
	if !m.deleteEntry(2) {
		t.Fatal("deleteEntry(2) refused a live tail row")
	}
	if len(m.entries) != 2 || m.sel != 1 || len(m.shown) != 0 {
		t.Fatalf("tail delete: len=%d sel=%d shown=%v", len(m.entries), m.sel, m.shown)
	}
	assertEntryZeroed(t, oldTail)

	entries = []vaultlib.Entry{
		{Name: []byte("one"), Secret: []byte("s1")},
		{Name: []byte("two"), Secret: []byte("s2")},
		{Name: []byte("three"), Secret: []byte("s3")},
	}
	m = &model{entries: entries, sel: 0, shown: map[int]bool{0: true, 1: true, 2: true}}
	oldHead := m.entries[0]
	if !m.deleteEntry(0) {
		t.Fatal("deleteEntry(0) refused a live head row")
	}
	if len(m.entries) != 2 || string(m.entries[0].Name) != "two" ||
		!m.shown[0] || !m.shown[1] || len(m.shown) != 2 {
		t.Fatalf("head delete: entries=%v shown=%v", m.entries, m.shown)
	}
	assertEntryZeroed(t, oldHead)
}

// Add uses the same save-then-commit protocol as the mutation verbs: a
// refused publish leaves the live vault untouched and keeps the form armed,
// and the retry is the publish that commits memory and durable storage together.
func TestAddSaveFailureDoesNotCommitAndCanRetry(t *testing.T) {
	cap := installMutationSeams(t)
	a := mutationApp(t)
	if !a.keyList(runeKey('a')) || a.m.scr != scrAdd {
		t.Fatalf("'a' did not open the add face: scr=%d", a.m.scr)
	}
	typeRunes(a.keyAdd, "new")
	a.keyAdd(keyCode(codeTab))
	typeRunes(a.keyAdd, "newsecret")
	a.keyAdd(keyCode(codeTab))
	typeRunes(a.keyAdd, "newnote")
	a.keyAdd(keyCode(codeTab))
	cap.fail = true
	a.keyAdd(keyCode(codeReturn))

	if a.m.scr != scrAdd || a.status != "save refused — add not published" {
		t.Fatalf("failed add publish: scr=%d status=%q", a.m.scr, a.status)
	}
	if len(a.m.entries) != 2 || string(a.m.entries[0].Name) != "wifi" {
		t.Fatalf("failed add publish mutated live memory: %+v", a.m.entries)
	}
	if cap.attempts != 1 || len(cap.writes) != 0 || len(cap.receipts) != 0 {
		t.Fatalf("failed add publish: attempts=%d writes=%d receipts=%q", cap.attempts, len(cap.writes), cap.receipts)
	}

	cap.fail = false
	a.keyAdd(keyCode(codeReturn))
	if a.m.scr != scrList || len(a.m.entries) != 3 || string(a.m.entries[2].Name) != "new" ||
		string(a.m.entries[2].Secret) != "newsecret" {
		t.Fatalf("retry after add failure: scr=%d entries=%+v", a.m.scr, a.m.entries)
	}
	if cap.attempts != 2 || len(cap.writes) != 1 {
		t.Fatalf("retry publish count: attempts=%d writes=%d", cap.attempts, len(cap.writes))
	}
	round := openLastWrite(t, cap)
	if len(round) != 3 || string(round[2].Name) != "new" || string(round[2].Secret) != "newsecret" {
		t.Fatalf("published retry entries = %+v", round)
	}
}

// Import is an entry mutation too: its audit row and success marker belong
// only to a merge that reached the vault file. A refused publish leaves the
// live vault untouched, and the import face can be retried with the bundle
// passphrase re-entered.
func TestImportSaveFailureDoesNotCommitAndCanRetry(t *testing.T) {
	cap := installMutationSeams(t)
	a := mutationApp(t)

	bundleKey, err := vaultlib.DeriveKey(testPass, testSalt, testIters)
	if err != nil {
		t.Fatalf("DeriveKey: %v", err)
	}
	bundle, err := vaultlib.SealWithKey(vaultlib.ExportMagic, vaultlib.FileVersion, bundleKey, testSalt, testNonce, testIters,
		[]vaultlib.Entry{{Name: []byte("imported"), Secret: []byte("importsec")}})
	vaultlib.Zero(bundleKey)
	if err != nil {
		t.Fatalf("SealWithKey: %v", err)
	}
	importPath := "/host/GOVAULT/IMPORT.GVLX"
	oldRead := readAll
	t.Cleanup(func() { readAll = oldRead })
	readAll = func(path string, max int) ([]byte, int64) {
		if path != importPath {
			t.Errorf("read path = %q, want %q", path, importPath)
		}
		return append([]byte(nil), bundle...), int64(len(bundle))
	}

	a.pickPath = importPath
	a.m.scr = scrImport
	a.pass.set(testPass)
	cap.fail = true
	a.importBundle()

	if a.m.scr != scrImport || a.status != "save refused — import not published" {
		t.Fatalf("failed import publish: scr=%d status=%q", a.m.scr, a.status)
	}
	if len(a.m.entries) != 2 || string(a.m.entries[0].Name) != "wifi" {
		t.Fatalf("failed import publish mutated live memory: %+v", a.m.entries)
	}
	if cap.attempts != 1 || len(cap.writes) != 0 || len(cap.receipts) != 0 {
		t.Fatalf("failed import publish: attempts=%d writes=%d receipts=%q", cap.attempts, len(cap.writes), cap.receipts)
	}

	a.pass.set(testPass)
	cap.fail = false
	a.importBundle()
	if a.m.scr != scrList || len(a.m.entries) != 3 || string(a.m.entries[2].Name) != "imported" ||
		string(a.m.entries[2].Secret) != "importsec" {
		t.Fatalf("retry after import failure: scr=%d entries=%+v", a.m.scr, a.m.entries)
	}
	if cap.attempts != 2 || len(cap.writes) != 1 {
		t.Fatalf("retry publish count: attempts=%d writes=%d", cap.attempts, len(cap.writes))
	}
	if string(cap.receipts) != "1729440000 import added=1 skipped=0\n" {
		t.Fatalf("retry receipts = %q", cap.receipts)
	}
	round := openLastWrite(t, cap)
	if len(round) != 3 || string(round[2].Name) != "imported" || string(round[2].Secret) != "importsec" {
		t.Fatalf("published retry entries = %+v", round)
	}
}

// A refused publish is not an edit. The live row, the audit log and the
// success marker path all stay untouched; because the form remains armed,
// correcting the storage failure and submitting again is a real retry rather
// than a silent loss of the user's input.
func TestEditSaveFailureDoesNotCommitAndCanRetry(t *testing.T) {
	cap := installMutationSeams(t)
	a := mutationApp(t)
	if !a.keyList(runeKey('E')) {
		t.Fatal("'E' did not open the edit face")
	}
	a.keyEdit(keyCode(codeTab)) // name -> secret
	a.keyEdit(runeKey('!'))
	a.keyEdit(keyCode(codeTab)) // secret -> note
	a.keyEdit(keyCode(codeTab)) // note -> totp
	cap.fail = true
	a.keyEdit(keyCode(codeReturn))

	if a.m.scr != scrEdit || a.mutSel != 0 || a.status != "save refused — edit not published" {
		t.Fatalf("failed edit publish: scr=%d mutSel=%d status=%q", a.m.scr, a.mutSel, a.status)
	}
	if string(a.m.entries[0].Secret) != "s3cr3t" {
		t.Fatalf("failed edit publish mutated live memory: %+v", a.m.entries[0])
	}
	if cap.attempts != 1 || len(cap.writes) != 0 || len(cap.receipts) != 0 {
		t.Fatalf("failed edit publish: attempts=%d writes=%d receipts=%q", cap.attempts, len(cap.writes), cap.receipts)
	}

	cap.fail = false
	a.keyEdit(keyCode(codeReturn))
	if a.m.scr != scrList || string(a.m.entries[0].Secret) != "s3cr3t!" {
		t.Fatalf("retry after publish failure: scr=%d entry=%+v", a.m.scr, a.m.entries[0])
	}
	if cap.attempts != 2 || len(cap.writes) != 1 {
		t.Fatalf("retry publish count: attempts=%d writes=%d", cap.attempts, len(cap.writes))
	}
	if string(cap.receipts) != "1729440000 edit wifi\n" {
		t.Fatalf("retry receipts = %q", cap.receipts)
	}
	round := openLastWrite(t, cap)
	if string(round[0].Secret) != "s3cr3t!" {
		t.Fatalf("published retry secret = %q", round[0].Secret)
	}
}

// Delete has the same save-then-commit contract: a refused publish leaves
// the row live and the confirm armed, with no audit row claiming a removal
// that did not reach the vault file.
func TestDeleteSaveFailureDoesNotCommitAndCanRetry(t *testing.T) {
	cap := installMutationSeams(t)
	a := mutationApp(t)
	if !a.keyList(runeKey('d')) {
		t.Fatal("'d' did not arm the delete confirm")
	}
	cap.fail = true
	a.keyDelete(runeKey('y'))

	if a.m.scr != scrDelete || a.mutSel != 0 || a.status != "save refused — delete not published" {
		t.Fatalf("failed delete publish: scr=%d mutSel=%d status=%q", a.m.scr, a.mutSel, a.status)
	}
	if len(a.m.entries) != 2 || string(a.m.entries[0].Name) != "wifi" {
		t.Fatalf("failed delete publish mutated live memory: %+v", a.m.entries)
	}
	if cap.attempts != 1 || len(cap.writes) != 0 || len(cap.receipts) != 0 {
		t.Fatalf("failed delete publish: attempts=%d writes=%d receipts=%q", cap.attempts, len(cap.writes), cap.receipts)
	}

	cap.fail = false
	a.keyDelete(runeKey('y'))
	if a.m.scr != scrList || len(a.m.entries) != 1 || string(a.m.entries[0].Name) != "bank" {
		t.Fatalf("retry after delete failure: scr=%d entries=%+v", a.m.scr, a.m.entries)
	}
	if cap.attempts != 2 || len(cap.writes) != 1 {
		t.Fatalf("retry publish count: attempts=%d writes=%d", cap.attempts, len(cap.writes))
	}
	if string(cap.receipts) != "1729440000 delete wifi\n" {
		t.Fatalf("retry receipts = %q", cap.receipts)
	}
}

// An empty-name refusal leaves the edit form armed and correctable. The row
// is not mutated, nothing publishes, and fixing the visible mistake can land
// without reopening or re-entering the rest of the form.
func TestEditEmptyNameStaysArmedAndCorrectable(t *testing.T) {
	cap := installMutationSeams(t)
	a := mutationApp(t)
	if !a.keyList(runeKey('E')) {
		t.Fatal("'E' did not open the edit face")
	}
	for range "wifi" {
		a.keyEdit(keyCode(codeBackspace))
	}
	a.keyEdit(keyCode(codeTab))
	a.keyEdit(keyCode(codeTab))
	a.keyEdit(keyCode(codeTab))
	a.keyEdit(keyCode(codeReturn))

	if a.m.scr != scrEdit || a.mutSel != 0 || a.status != "name required" {
		t.Fatalf("empty-name refusal: scr=%d mutSel=%d status=%q", a.m.scr, a.mutSel, a.status)
	}
	if string(a.m.entries[0].Name) != "wifi" || cap.attempts != 0 || len(cap.receipts) != 0 {
		t.Fatalf("empty-name refusal mutated state: entry=%+v attempts=%d receipts=%q", a.m.entries[0], cap.attempts, cap.receipts)
	}

	for range "123" {
		a.keyEdit(hidKey(hidUp))
	}
	a.keyEdit(runeKey('x'))
	a.keyEdit(keyCode(codeTab))
	a.keyEdit(keyCode(codeTab))
	a.keyEdit(keyCode(codeTab))
	a.keyEdit(keyCode(codeReturn))
	if a.m.scr != scrList || string(a.m.entries[0].Name) != "x" {
		t.Fatalf("corrected edit: scr=%d entry=%+v", a.m.scr, a.m.entries[0])
	}
	if string(cap.receipts) != "1729440000 edit x\n" {
		t.Fatalf("corrected edit receipts = %q", cap.receipts)
	}
}
