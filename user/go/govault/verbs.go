// verbs.go — the verb loop: handle() routes one event to the face that owns
// it, the key* handlers are the faces' input contracts, and the verbs they
// invoke (unlock, create, copy, commitAdd, exportBundle, importBundle,
// receipt, openReceipts) carry the card's marker vocabulary to the serial
// line. Session mechanics — save, rearm, lock, the clipboard lease — live
// in session.go; this file calls them, never reimplements them.
package main

import (
	"strings"
	"unicode/utf8"

	"virelai/appkit"
	"virelai/vaultlib"
	"virelai/vi"
)

// handle routes one event. Timer events are the deadline driver; every
// other event is activity while the vault is unlocked.
func (a *app) handle(ev vi.Event) bool {
	if ev.Kind == vi.EvTimer {
		return a.onTimer()
	}
	if unlockedScreen(a.m.scr) {
		a.m.dl.activity(nowFn())
		defer a.rearm()
	}
	if ev.Kind != vi.EvKeyDown {
		return false
	}
	// The picker is a modal over the unlocked list: it owns every key while
	// open, and its Result lands the export/import passphrase faces.
	if a.picking {
		return a.pickerKey(ev)
	}
	switch a.m.scr {
	case scrNew:
		return a.keyNew(ev)
	case scrLocked:
		return a.keyLocked(ev)
	case scrBadFile:
		if ev.Arg0 == hidEsc {
			a.quit = true
		}
		return false
	case scrList:
		return a.keyList(ev)
	case scrAdd:
		return a.keyAdd(ev)
	case scrEdit:
		return a.keyEdit(ev)
	case scrDelete:
		return a.keyDelete(ev)
	case scrReceipts:
		return a.keyReceipts(ev)
	case scrExport:
		return a.keyExport(ev)
	case scrImport:
		return a.keyImport(ev)
	}
	return false
}

// --- the faces -------------------------------------------------------------

func (a *app) fields() []*field {
	if a.m.scr == scrNew || a.m.scr == scrExport {
		return []*field{&a.pass, &a.conf}
	}
	return []*field{&a.pass}
}

// keyField feeds one key to the field list of a passphrase face: printable
// text inserts, backspace/delete erase, tab/return either advance the focus
// or run submit (the last field). Escape is the caller's business.
func (a *app) keyField(ev vi.Event, submit func()) bool {
	fs := a.fields()
	f := fs[a.focus]
	switch ev.Arg0 {
	case hidUp:
		if a.focus > 0 {
			a.focus--
			return true
		}
	case hidDown, hidTab:
		if a.focus < len(fs)-1 {
			a.focus++
			return true
		}
	}
	if ev.Arg1 == codeTab {
		if a.focus < len(fs)-1 {
			a.focus++
			return true
		}
	}
	if ev.Arg1 == codeBackspace || ev.Arg1 == codeDelete {
		return f.backspace()
	}
	if ev.Arg1 == codeReturn || ev.Arg1 == codeNewline {
		if a.focus < len(fs)-1 {
			a.focus++
			return true
		}
		submit()
		return true
	}
	if r, ok := printable(ev); ok {
		return f.insert(r)
	}
	return false
}

func (a *app) keyNew(ev vi.Event) bool {
	if ev.Arg0 == hidEsc {
		a.quit = true
		return false
	}
	return a.keyField(ev, a.create)
}

func (a *app) keyLocked(ev vi.Event) bool {
	if ev.Arg0 == hidEsc {
		a.quit = true
		return false
	}
	return a.keyField(ev, a.unlock)
}

// unlock is the locked face's submit: open the stored file under the typed
// passphrase. The refusal is exactly one line — wrong passphrase and a
// tampered seal are the same answer by design.
func (a *app) unlock() {
	pass := append([]byte(nil), a.pass.buf...)
	defer vaultlib.Zero(pass)
	entries, key, salt, iters, err := vaultlib.Open(pass, a.file)
	a.pass.clear()
	if err == vaultlib.ErrBadFile {
		a.m.scr = scrBadFile
		vi.ConsoleLine(markerBad)
		return
	}
	if err != nil {
		a.receipt(actUnlockFail, nil)
		vi.ConsoleLine(markerUnlockBad)
		a.status = "unlock failed"
		return
	}
	a.m.unlocked(entries, key, salt, iters, nowFn())
	a.receipt(actUnlock, nil)
	a.rearm()
	a.status = ""
	vi.ConsoleLine(markerUnlocked + vi.Itoa64(int64(len(entries))))
	if a.m.hasTotp() {
		a.clockMarker()
	}
}

// create is the new-vault submit: a matching pair, the measured iteration
// count (~1 s of PBKDF2 on this VM, recorded in the header), CSPRNG salt and
// nonce, sealed and published.
func (a *app) create() {
	if !vaultlib.EqualBytes(a.pass.buf, a.conf.buf) || len(a.pass.buf) == 0 {
		a.pass.clear()
		a.conf.clear()
		a.focus = 0
		vi.ConsoleLine(markerMismatch)
		a.status = "passphrases do not match"
		return
	}
	pass := append([]byte(nil), a.pass.buf...)
	defer vaultlib.Zero(pass)
	a.pass.clear()
	a.conf.clear()

	salt := make([]byte, vaultlib.SaltLen)
	nonce := make([]byte, vaultlib.NonceLen)
	if !randFill(salt) || !randFill(nonce) {
		vi.ConsoleLine(markerSaveErr + vi.Itoa64(-int64(vi.ErrENOSYS)))
		return
	}
	// The measurement is one calibration derive; vaultlib.CalibrateIterations scales
	// it to about a second and clamps it honest.
	start := nowFn()
	probe, err := vaultlib.DeriveKey(pass, salt, vaultlib.CalibrateIters)
	iters := vaultlib.CalibrateIterations(nowFn() - start)
	vaultlib.Zero(probe)
	if err != nil {
		vi.ConsoleLine(markerSaveErr + vi.Itoa64(-int64(vi.ErrEINVAL)))
		return
	}
	key, err := vaultlib.DeriveKey(pass, salt, iters)
	if err != nil {
		vi.ConsoleLine(markerSaveErr + vi.Itoa64(-int64(vi.ErrEINVAL)))
		return
	}
	if !ensureDirs(a.path) {
		// ensureDirs already printed the refusal with its rc.
		vaultlib.Zero(key)
		return
	}
	a.m.unlocked(nil, key, salt, iters, nowFn())
	vi.ConsoleLine(markerIters + vi.Itoa64(int64(iters)))
	if !a.save() {
		// The session exists but the file did not publish: the honest face
		// is still the unlocked list — the save marker says the disk side.
		a.rearm()
		vi.ConsoleLine(markerUnlocked + vi.Itoa64(0))
		return
	}
	a.rearm()
	vi.ConsoleLine(markerUnlocked + vi.Itoa64(0))
}

// ensureDirs creates the /host/<APP> directory chain — the same EEXIST-is-a-
// pass triple the recorder uses, and the same mount-root skip: segs[1] is
// the mount itself ("/host"), which answers the mkdir triple with EINVAL,
// not EEXIST — it is never "created". The file-cap app's WriteFileSafe
// reports the open error on the write either way; this only makes the
// common case land.
func ensureDirs(filePath string) bool {
	segs := strings.Split(filePath, "/")
	dir := ""
	for i := 1; i < len(segs)-1; i++ {
		dir += "/" + segs[i]
		if i == 1 {
			continue
		}
		h, rc := fileOpen(dir, vi.ModeWrite|vi.ModeCreate|vi.ModeDir)
		if rc >= 0 {
			fileClose(h)
		} else if rc != int64(vi.ErrFileExists) {
			vi.ConsoleLine(markerSaveErr + vi.Itoa64(rc) + " " + dir)
			return false
		}
	}
	return true
}

func (a *app) keyList(ev vi.Event) bool {
	if ev.Flags&modCtrl != 0 && (ev.Arg1 == keyCtrlL || ev.Arg1 == keyL) {
		a.lockSession(false)
		a.rearm()
		return true
	}
	switch ev.Arg0 {
	case hidEsc:
		// Escape on the unlocked face LOCKS — the safe direction. Quit lives
		// one screen deeper, on the locked face.
		a.lockSession(false)
		a.rearm()
		return true
	case hidUp:
		return a.m.move(-1)
	case hidDown:
		return a.m.move(1)
	}
	switch ev.Arg1 {
	case 'r', codeReturn, codeNewline:
		if a.m.toggleReveal() {
			if a.m.revealed(a.m.sel) {
				a.receipt(actReveal, a.m.entries[a.m.sel].Name)
				vi.ConsoleLine(markerRevealed)
				a.clockMarker()
			} else {
				vi.ConsoleLine(markerHidden)
			}
			return true
		}
	case 'c':
		a.copy()
		return true
	case 'p':
		a.provision()
		return true
	case 'R':
		a.rotate()
		return true
	case 'X':
		a.revoke()
		return true
	case 'v':
		a.openReceipts()
		return true
	case 'a':
		a.clearEntryFields()
		a.mutSel = -1
		a.m.scr = scrAdd
		a.status = ""
		return true
	case 'E':
		return a.startEdit()
	case 'd':
		return a.startDelete()
	case 'e':
		a.openPick(appkit.PickSave)
		return true
	case 'i':
		a.openPick(appkit.PickOpen)
		return true
	}
	return false
}

// openPick raises the shared file picker over the list face — save mode for
// the GVLX export, open mode for the bundle import. The start directory is
// the vault's own /host/GOVAULT dir.
func (a *app) openPick(kind appkit.PickerKind) {
	dir := dirOf(a.path)
	if dir == "" {
		dir = "/host"
	}
	a.pick = appkit.NewFilePicker(kind, dir)
	a.picking = true
	a.status = ""
}

// pickerKey routes one key to the open picker and lands its Result: a save
// pick moves to the export passphrase face, an open pick to the import one,
// and a cancel hands the keyboard back to the list. The picked path is a
// marker receipt like GOEDIT's — a path is not secret material.
func (a *app) pickerKey(ev vi.Event) bool {
	if _, done := a.pick.HandleKey(ev); !done {
		return true
	}
	res := a.pick.Result
	a.picking = false
	if res == "cancel" {
		vi.ConsoleLine(markerPickCancel)
		return true
	}
	a.pickPath = res
	a.pass.clear()
	a.conf.clear()
	a.focus = 0
	if a.pick.Kind == appkit.PickSave {
		vi.ConsoleLine(markerPickSave + res)
		a.m.scr = scrExport
	} else {
		vi.ConsoleLine(markerPickOpen + res)
		a.m.scr = scrImport
	}
	return true
}

// dirOf strips a path's last segment; the share root is the floor (the same
// rule the picker keeps internally).
func dirOf(path string) string {
	i := strings.LastIndexByte(path, '/')
	if i <= len("/host") {
		return "/host"
	}
	return path[:i]
}

// --- the bundle faces (M156c) -------------------------------------------------

func (a *app) keyExport(ev vi.Event) bool {
	if ev.Arg0 == hidEsc {
		a.pass.clear()
		a.conf.clear()
		a.m.scr = scrList
		a.status = "export cancelled"
		return true
	}
	return a.keyField(ev, a.exportBundle)
}

func (a *app) keyImport(ev vi.Event) bool {
	if ev.Arg0 == hidEsc {
		a.pass.clear()
		a.m.scr = scrList
		a.status = "import cancelled"
		return true
	}
	return a.keyField(ev, a.importBundle)
}

// exportBundle seals the session under the bundle passphrase — its own salt,
// nonce and calibrated iteration count, never the vault's key — and writes
// the GVLX frame through WriteFileSafe at the picked path. Marker per the
// card: 'govault: export n=<entries> bytes=<n>'.
func (a *app) exportBundle() {
	if !vaultlib.EqualBytes(a.pass.buf, a.conf.buf) || len(a.pass.buf) == 0 {
		a.pass.clear()
		a.conf.clear()
		a.focus = 0
		vi.ConsoleLine(markerMismatch)
		a.status = "passphrases do not match"
		return
	}
	pass := append([]byte(nil), a.pass.buf...)
	a.pass.clear()
	a.conf.clear()
	defer vaultlib.Zero(pass)

	salt := make([]byte, vaultlib.SaltLen)
	nonce := make([]byte, vaultlib.NonceLen)
	if !randFill(salt) || !randFill(nonce) {
		vi.ConsoleLine(markerExportErr + vi.Itoa64(-int64(vi.ErrENOSYS)))
		return
	}
	start := nowFn()
	probe, err := vaultlib.DeriveKey(pass, salt, vaultlib.CalibrateIters)
	iters := vaultlib.CalibrateIterations(nowFn() - start)
	vaultlib.Zero(probe)
	if err != nil {
		vi.ConsoleLine(markerExportErr + vi.Itoa64(-int64(vi.ErrEINVAL)))
		return
	}
	key, err := vaultlib.DeriveKey(pass, salt, iters)
	if err != nil {
		vi.ConsoleLine(markerExportErr + vi.Itoa64(-int64(vi.ErrEINVAL)))
		return
	}
	bundle, err := vaultlib.SealWithKey(vaultlib.ExportMagic, vaultlib.FileVersion, key, salt, nonce, iters, a.m.entries)
	vaultlib.Zero(key)
	if err != nil {
		vi.ConsoleLine(markerExportErr + vi.Itoa64(-int64(vi.ErrEINVAL)))
		return
	}
	if rc := writeSafe(a.pickPath, bundle); rc < 0 {
		vaultlib.Zero(bundle)
		vi.ConsoleLine(markerExportErr + vi.Itoa64(rc))
		a.status = "export refused"
		return
	}
	a.receipt(actExport, nil)
	vi.ConsoleLine(markerExport + vi.Itoa64(int64(len(a.m.entries))) +
		" bytes=" + vi.Itoa64(int64(len(bundle))))
	vaultlib.Zero(bundle)
	a.m.scr = scrList
	a.status = "exported " + vi.Itoa64(int64(len(a.m.entries))) + " entries"
}

// importBundle opens the picked GVLX under its own passphrase and merges it
// into the session: new names append, a name the vault already holds keeps
// the vault's copy and counts skipped — nothing is silently overwritten. The
// bundle's derived key is used for the open and then dropped: the vault's
// own key stays the session's.
func (a *app) importBundle() {
	pass := append([]byte(nil), a.pass.buf...)
	a.pass.clear()
	defer vaultlib.Zero(pass)

	data, rc := readAll(a.pickPath, vaultlib.MaxFile+1)
	if rc < 0 {
		vi.ConsoleLine(markerImportErr + vi.Itoa64(rc))
		a.status = "import refused"
		return
	}
	entries, key, _, _, err := vaultlib.OpenExport(pass, data)
	vaultlib.Zero(key)
	if err == vaultlib.ErrBadFile {
		vi.ConsoleLine(markerImportBad)
		a.status = "import: not a GVLX bundle"
		return
	}
	if err != nil {
		vi.ConsoleLine(markerImportErr + vi.Itoa64(-int64(vi.ErrEINVAL)))
		a.status = "import: unlock failed"
		return
	}
	staged := a.stageMutation()
	added, skipped := staged.mergeEntries(entries)
	vaultlib.ZeroEntries(entries)
	if !a.publishMutation(staged) {
		a.status = "save refused — import not published"
		return
	}
	a.receipt(actImport, []byte("added="+vi.Itoa64(int64(added))+" skipped="+vi.Itoa64(int64(skipped))))
	vi.ConsoleLine(markerImport + "added=" + vi.Itoa64(int64(added)) +
		" skipped=" + vi.Itoa64(int64(skipped)))
	if a.m.hasTotp() {
		a.clockMarker()
	}
	a.m.scr = scrList
	a.status = "imported " + vi.Itoa64(int64(added)) + ", skipped " +
		vi.Itoa64(int64(skipped))
}

// copy publishes the selected secret to the seat's primary selection and
// arms the 30-second lease. The refusal is the seat's answer — a missing
// selection=primary opt-in or no seat — named, never assumed.
func (a *app) copy() {
	if a.m.sel < 0 || a.m.sel >= len(a.m.entries) {
		return
	}
	secret := a.m.entries[a.m.sel].Secret
	if !a.publishSel(secret) {
		vi.ConsoleLine(markerCopyErr)
		a.status = "copy refused"
		return
	}
	a.m.ctag = setClipTag(secret)
	a.m.dl.armClip(nowFn())
	a.rearm()
	a.receipt(actCopy, a.m.entries[a.m.sel].Name)
	vi.ConsoleLine(markerCopied)
	a.status = "copied — clears in 30 s"
	notifyFn(a.ta, "copied; clears 30s")
}

// startEdit opens the shared entry form over the selected row. Every field
// is copied into the bounded input buffers — the secret and seed stay masked
// in the UI — so an untouched field honestly submits the value it already
// held, and clearing a field is an intentional edit rather than an ambiguity.
func (a *app) startEdit() bool {
	if a.m.sel < 0 || a.m.sel >= len(a.m.entries) {
		return false
	}
	e := &a.m.entries[a.m.sel]
	a.clearEntryFields()
	a.add[0].set(e.Name)
	a.add[1].set(e.Secret)
	a.add[2].set(e.Note)
	a.add[3].set(e.Totp)
	a.mutSel = a.m.sel
	a.m.scr = scrEdit
	a.status = ""
	return true
}

// startDelete arms the explicit confirm over the selected row. No bytes are
// copied for the prompt; the face reads the row's public metadata in place.
func (a *app) startDelete() bool {
	if a.m.sel < 0 || a.m.sel >= len(a.m.entries) {
		return false
	}
	a.mutSel = a.m.sel
	a.m.scr = scrDelete
	a.status = ""
	return true
}

// keyEntryForm is the add/edit form's one input contract. Escape cancels
// into the list with every copied byte wiped; ctrl-l is the safe-direction
// lock even while a mutation stands.
func (a *app) keyEntryForm(ev vi.Event, submit func()) bool {
	if ev.Flags&modCtrl != 0 && (ev.Arg1 == keyCtrlL || ev.Arg1 == keyL) {
		a.lockSession(false)
		a.rearm()
		return true
	}
	fs := []*field{&a.add[0], &a.add[1], &a.add[2], &a.add[3]}
	f := fs[a.focus]
	switch ev.Arg0 {
	case hidEsc:
		status := "add cancelled"
		if a.m.scr == scrEdit {
			status = "edit cancelled"
		}
		a.clearEntryFields()
		a.mutSel = -1
		a.m.scr = scrList
		a.status = status
		return true
	case hidUp:
		if a.focus > 0 {
			a.focus--
			return true
		}
	case hidDown, hidTab:
		if a.focus < len(fs)-1 {
			a.focus++
			return true
		}
	}
	if ev.Arg1 == codeTab {
		if a.focus < len(fs)-1 {
			a.focus++
			return true
		}
	}
	if ev.Arg1 == codeBackspace || ev.Arg1 == codeDelete {
		return f.backspace()
	}
	if ev.Arg1 == codeReturn || ev.Arg1 == codeNewline {
		if a.focus < len(fs)-1 {
			a.focus++
			return true
		}
		submit()
		return true
	}
	if r, ok := printable(ev); ok {
		return f.insert(r)
	}
	return false
}

func (a *app) keyAdd(ev vi.Event) bool {
	return a.keyEntryForm(ev, a.commitAdd)
}

func (a *app) keyEdit(ev vi.Event) bool {
	return a.keyEntryForm(ev, a.commitEdit)
}

// formTotp parses the optional fourth field once for both mutation verbs.
// The empty field honestly means no seed; a non-empty field must parse or
// the whole form refuses before any entry bytes are touched.
func (a *app) formTotp() ([]byte, bool) {
	if len(a.add[3].buf) == 0 {
		return nil, true
	}
	return parseOTPSecret(a.add[3].buf)
}

// refuseFormTotp is the shared named refusal: bad seed text never lands half
// in the vault. The form's copies are still wiped on the way out.
func (a *app) refuseFormTotp() {
	a.clearEntryFields()
	a.mutSel = -1
	vi.ConsoleLine(markerRefused + "bad totp")
	a.status = "totp: not a base32 seed"
	a.m.scr = scrList
}

// commitAdd stores the four fields as a vaultlib.Entry through the same
// save-then-commit protocol as edit/delete. The field buffers stay armed after
// a refused publish so the user can retry or cancel honestly; a successful
// publish commits memory before the success marker.
func (a *app) commitAdd() {
	totp, valid := a.formTotp()
	if !valid {
		a.refuseFormTotp()
		return
	}
	defer vaultlib.Zero(totp)
	staged := a.stageMutation()
	if !staged.addEntry(a.add[0].buf, a.add[1].buf, a.add[2].buf, totp) {
		vaultlib.ZeroEntries(staged.entries)
		a.clearEntryFields()
		vi.ConsoleLine(markerRefused + "empty name")
		a.status = "name required"
		return
	}
	if !a.publishMutation(staged) {
		a.status = "save refused — add not published"
		return
	}
	a.clearEntryFields()
	a.m.scr = scrList
	a.status = ""
	vi.ConsoleLine(markerAdded)
}

// commitEdit validates the form, stages the replacement row, and publishes
// that staged vault before any live session state changes. Only a successful
// durable write commits the edit, writes the audit row, and prints the success
// marker; a refused write leaves the armed form intact for correction or retry.
func (a *app) commitEdit() {
	index := a.mutSel
	if index < 0 || index >= len(a.m.entries) {
		a.clearEntryFields()
		a.mutSel = -1
		a.m.scr = scrList
		a.status = "edit cancelled"
		return
	}
	totp, valid := a.formTotp()
	if !valid {
		a.refuseFormTotp()
		return
	}
	defer vaultlib.Zero(totp)
	if !entryFieldsValid(a.add[0].buf, a.add[1].buf, a.add[2].buf, totp) {
		vi.ConsoleLine(markerRefused + "empty name")
		a.status = "name required"
		return
	}
	staged := a.stageMutation()
	if !staged.editEntry(index, a.add[0].buf, a.add[1].buf, a.add[2].buf, totp) {
		vaultlib.ZeroEntries(staged.entries)
		a.clearEntryFields()
		a.mutSel = -1
		a.m.scr = scrList
		vi.ConsoleLine(markerRefused + "edit")
		a.status = "edit refused"
		return
	}
	if !a.publishMutation(staged) {
		a.status = "save refused — edit not published"
		return
	}
	a.clearEntryFields()
	a.mutSel = -1
	a.m.scr = scrList
	a.status = ""
	a.receipt(actEdit, a.m.entries[index].Name)
	vi.ConsoleLine(markerEdited)
}

// keyDelete is the confirm face's whole contract: y yes, n/escape no. Any
// other key leaves the prompt standing rather than being mistaken for an
// answer.
func (a *app) keyDelete(ev vi.Event) bool {
	if ev.Flags&modCtrl != 0 && (ev.Arg1 == keyCtrlL || ev.Arg1 == keyL) {
		a.lockSession(false)
		a.rearm()
		return true
	}
	if ev.Arg0 == hidEsc {
		a.cancelDelete()
		return true
	}
	switch ev.Arg1 {
	case 'y', 'Y':
		a.commitDelete()
		return true
	case 'n', 'N':
		a.cancelDelete()
		return true
	}
	return false
}

func (a *app) cancelDelete() {
	a.mutSel = -1
	a.m.scr = scrList
	a.status = "delete cancelled"
	vi.ConsoleLine(markerDeleteCancel)
}

// commitDelete stages exactly the row removal the prompt was armed over and
// publishes that staged vault before any live session state changes. Only a
// successful durable write removes the row, writes the audit row, and prints
// the success marker; a refused write leaves the confirm armed for retry or
// an explicit cancel. The name copy exists only long enough to write the
// audit row after publication; the serial marker carries no name.
func (a *app) commitDelete() {
	index := a.mutSel
	if index < 0 || index >= len(a.m.entries) {
		a.mutSel = -1
		a.m.scr = scrList
		a.status = "delete cancelled"
		return
	}
	name := append([]byte(nil), a.m.entries[index].Name...)
	staged := a.stageMutation()
	if !staged.deleteEntry(index) {
		vaultlib.ZeroEntries(staged.entries)
		vaultlib.Zero(name)
		a.mutSel = -1
		a.m.scr = scrList
		vi.ConsoleLine(markerRefused + "delete")
		a.status = "delete refused"
		return
	}
	if !a.publishMutation(staged) {
		vaultlib.Zero(name)
		a.status = "save refused — delete not published"
		return
	}
	a.mutSel = -1
	a.m.scr = scrList
	a.status = ""
	a.receipt(actDelete, name)
	vaultlib.Zero(name)
	vi.ConsoleLine(markerDeleted)
}

// receipt appends one row to the vault's own receipts file: time, action,
// vaultlib.Entry name — never secret material (M148b). The write is a real append,
// not a rewrite — the file is a log, and WriteFilePublish's append arm never
// truncates it. The /host/GOVAULT directory already exists at every receipt
// site (a vault file lives there, or create() just made it), so no mkdir
// pass runs here — a refused append names itself by kernel code, and the
// action it records still stands: the audit trail is a witness, not a gate.
func (a *app) receipt(action string, name []byte) {
	line := receiptLine(timeFn(), action, string(name))
	if rc := rcptAppend(receiptPath, line); rc < 0 {
		vi.ConsoleLine(markerRcptRef + vi.Itoa64(rc))
		a.status = "receipt refused"
	}
}

// openReceipts loads the receipts file and moves to the Receipts face. An
// absent file is an empty view, not an error — a vault that was never
// unlocked has honestly earned no receipts. The serial listing mirrors what
// the face draws (index + action per row, never a name); `receipts end`
// prints LAST so a gate that ends the run on it still sees every row.
func (a *app) openReceipts() {
	data, rc := readAll(receiptPath, maxReceipts)
	if rc < 0 && rc != -int64(vi.ErrENOENT) {
		vi.ConsoleLine(markerRcptRef + vi.Itoa64(rc))
		a.status = "receipts refused"
		return
	}
	rows := parseReceipts(data)
	a.m.rcpts = rows
	a.m.scr = scrReceipts
	a.status = ""
	vi.ConsoleLine(markerRcpts + vi.Itoa64(int64(len(rows))))
	for i := range rows {
		vi.ConsoleLine(markerRcpt + vi.Itoa64(int64(i)) + " " + rows[i].action)
	}
	vi.ConsoleLine(markerRcptsEnd)
}

func (a *app) keyReceipts(ev vi.Event) bool {
	if ev.Flags&modCtrl != 0 && (ev.Arg1 == keyCtrlL || ev.Arg1 == keyL) {
		a.lockSession(false)
		a.rearm()
		return true
	}
	switch ev.Arg0 {
	case hidEsc:
		a.m.scr = scrList
		return true
	}
	if ev.Arg1 == 'v' {
		a.m.scr = scrList
		return true
	}
	return false
}

// printable maps a key event to its text rune — the same arg1 contract the
// notepad documents (Unicode codepoint, ASCII printable + Latin-1 up).
func printable(ev vi.Event) (rune, bool) {
	if ev.Kind != vi.EvKeyDown || ev.Flags&modCtrl != 0 {
		return 0, false
	}
	if (ev.Arg1 >= 0x20 && ev.Arg1 < 0x7f || ev.Arg1 >= 0xa0) &&
		ev.Arg1 <= utf8.MaxRune &&
		(ev.Arg1 < 0xd800 || ev.Arg1 > 0xdfff) {
		return rune(ev.Arg1), true
	}
	return 0, false
}
