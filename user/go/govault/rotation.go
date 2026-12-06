// rotation.go — M223c (#4100): conditional rotation and revocation through
// slot 96. GOVAULT never writes either mutation directly: the gesture stages
// a compare-and-mutate ask carrying the generation slot 70 just proved, and
// the seat's consent dialog remains the only commit path. Serial, receipts,
// status text and toasts carry the row NAME and the kernel errno only —
// never a value.
package main

import (
	"virelai/vi"
)

// toast is the user-visible half of a refusal. notifyFn is a seam so host
// tests can prove the toast fired without a seat.
func (a *app) toast(text string) {
	notifyFn(a.ta, text)
}

// storeLine builds the caller-scoped v1 line for a conditional op. The apps
// field is deliberately omitted on rotation and absent by grammar on
// revocation: a conditional mutation must preserve the row's existing
// binding, and GOVAULT must never be able to use either gesture to bind a
// row to its own image.
func storeLine(name, value string, revoke bool) (string, int64) {
	uid, _, ok := storePrincipal()
	if !ok || !storeRowBytesSafe(name) || (!revoke && !storeRowBytesSafe(value)) {
		return "", -vi.ErrEINVAL
	}
	line := name + "\t" + vi.Itoa64(int64(uid))
	if !revoke {
		line += "\t" + value
	}
	return line, 0
}

// storeGeneration reads the caller-visible store once for one gesture and
// returns the named row's generation. Values arrive in the slot-70 records
// whether the gesture needs them or not, so the page is wiped before every
// return; only the generation survives.
func storeGeneration(name string) (generation uint64, found bool, rc int64) {
	var rows [vi.SecretEntriesMax]vi.SecretRecord
	defer func() {
		for i := range rows {
			rows[i] = vi.SecretRecord{}
		}
	}()
	n, r := storeList(rows[:])
	if r < 0 {
		return 0, false, r
	}
	for i := 0; i < n; i++ {
		if rows[i].KeyString() == name {
			return rows[i].Generation, true, 0
		}
	}
	return 0, false, 0
}

// refuseMutation is the shared refusal surface for rotate/revoke. EAGAIN
// and ENOENT get the card's explicit stale/unknown wording; every refusal
// is both the status line and a toast, and no value is part of either.
func (a *app) refuseMutation(op pendingOp, key string, rc int64) {
	word := "rotate"
	marker := markerRotateRef
	if op == pendingRevoke {
		word = "revoke"
		marker = markerRevokeRef
	}
	err := vi.ErrnoName(rc)
	if err == "" {
		err = "EINVAL"
	}
	vi.ConsoleLine(marker + key + " " + err)
	state := word + " refused " + key + ": " + err
	if rc == -vi.ErrEAGAIN {
		state = word + " stale " + key
	} else if rc == -vi.ErrENOENT {
		state = word + " unknown " + key
	}
	a.status = state
	a.toast(state)
}

// mutationQueueRefused reports the preflight refusals common to both
// conditional gestures. true means the refusal was already reported.
func (a *app) mutationQueueRefused(op pendingOp, key string) bool {
	if len(a.asks) < askMaxPending {
		return false
	}
	a.refuseMutation(op, key, -vi.ErrENOSPC)
	return true
}

// rotate is the list face's 'R': replace the kernel row's value with the
// selected vault entry's current secret, but only if the row is still at the
// generation this process just read. The value crosses in the staged ask;
// the seat's consent dialog decides whether it lands.
func (a *app) rotate() {
	if a.m.sel < 0 || a.m.sel >= len(a.m.entries) {
		return
	}
	e := &a.m.entries[a.m.sel]
	name := string(e.Name)
	if len(e.Name) == 0 || len(e.Name) > vi.SecretKeyMax ||
		len(e.Secret) == 0 || len(e.Secret) > vi.SecretValMax {
		vi.ConsoleLine(markerRotateRef + storeLogKey(name) + " bounds")
		a.status = "rotate: name ≤32, secret 1–64"
		a.toast(a.status)
		return
	}
	if !storeRowBytesSafe(name) || !storeRowBytesSafe(string(e.Secret)) {
		vi.ConsoleLine(markerRotateRef + storeLogKey(name) + " syntax")
		a.status = "rotate: tab/newline cannot be represented in a store row"
		a.toast(a.status)
		return
	}
	if a.mutationQueueRefused(pendingRotate, name) {
		return
	}
	generation, found, rc := storeGeneration(name)
	if rc < 0 {
		a.refuseMutation(pendingRotate, name, rc)
		return
	}
	if !found {
		a.refuseMutation(pendingRotate, name, -vi.ErrENOENT)
		return
	}
	line, rc := storeLine(name, string(e.Secret), false)
	if rc < 0 {
		a.refuseMutation(pendingRotate, name, rc)
		return
	}
	id := storeRotateAsk(generation, line)
	if id < 0 {
		a.refuseMutation(pendingRotate, name, id)
		return
	}
	a.asks = append(a.asks, pendingAsk{id: id, key: name, op: pendingRotate})
	vi.ConsoleLine(markerRotate + name)
	a.receipt(actRotate, []byte(name))
	a.status = "asked to rotate " + name
}

// revoke is the list face's 'X': remove the named kernel row at exactly the
// generation this process just read. The vault entry itself is untouched —
// revocation is a store operation, not deletion of the operator's vault row.
func (a *app) revoke() {
	if a.m.sel < 0 || a.m.sel >= len(a.m.entries) {
		return
	}
	e := &a.m.entries[a.m.sel]
	name := string(e.Name)
	if len(e.Name) == 0 || len(e.Name) > vi.SecretKeyMax {
		vi.ConsoleLine(markerRevokeRef + storeLogKey(name) + " bounds")
		a.status = "revoke: name ≤32"
		a.toast(a.status)
		return
	}
	if !storeRowBytesSafe(name) {
		vi.ConsoleLine(markerRevokeRef + storeLogKey(name) + " syntax")
		a.status = "revoke: tab/newline cannot be represented in a store row"
		a.toast(a.status)
		return
	}
	if a.mutationQueueRefused(pendingRevoke, name) {
		return
	}
	generation, found, rc := storeGeneration(name)
	if rc < 0 {
		a.refuseMutation(pendingRevoke, name, rc)
		return
	}
	if !found {
		a.refuseMutation(pendingRevoke, name, -vi.ErrENOENT)
		return
	}
	line, rc := storeLine(name, "", true)
	if rc < 0 {
		a.refuseMutation(pendingRevoke, name, rc)
		return
	}
	id := storeRevokeAsk(generation, line)
	if id < 0 {
		a.refuseMutation(pendingRevoke, name, id)
		return
	}
	a.asks = append(a.asks, pendingAsk{id: id, key: name, op: pendingRevoke})
	vi.ConsoleLine(markerRevoke + name)
	a.receipt(actRevoke, []byte(name))
	a.status = "asked to revoke " + name
}
