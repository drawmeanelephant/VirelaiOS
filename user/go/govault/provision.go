// provision.go — M196d (issue #3433): the vault's slot-96 provisioning
// verb. An unlocked vault entry can be asked into the kernel secret store
// under its own name — the consent-gated `sys_secret_set` ask path M196a
// landed — so a mail-<acct>/irc-<acct> row is provisioned through the
// seat's modal instead of a hand-edited SECRETS.TXT. The asker side is
// honest bookkeeping: the verb stages, the seat's modal decides, and the
// loop's once-per-pass status read reports the verdict the kernel
// recorded — grant, deny, or a named refusal. Receipts mirror that arc so
// the audit file carries the ask AND its answer, never just the request.
//
// The value crosses only kernel memory — the staged line lives in the
// pending-ask table until the gesture lands it, and the marker vocabulary
// plus the receipt rows carry the entry NAME only, the same discipline
// the rest of the markers keep.
package main

import (
	"strings"

	"virelai/vi"
)

// pendingOp is the slot-96 mutation a staged ask represents. The kernel's
// LIST marshal already names replace/revoke to the seat; this is the asker-
// side bookkeeping that lets the verdict receipt say which gesture was
// answered.
type pendingOp uint8

const (
	pendingProvision pendingOp = iota
	pendingRotate
	pendingRevoke
)

// pendingAsk is one staged slot-96 ask awaiting the seat's gesture. It is
// bookkeeping — the kernel's ask id plus the store key it names, both
// loggable — never session material, so it survives lock() and the poll
// still reports its verdict.
type pendingAsk struct {
	id  int64
	key string
	op  pendingOp
}

// askMaxPending mirrors the kernel's max_pending_asks (secret.zig): the
// consent queue is small by design — a human answers each row — so the
// fifth 'p' is refused here before spending an ENOSPC round-trip.
const askMaxPending = 4

// provisionApps is the app-binding the staged row asks for — the consumer
// the row exists FOR, derived from the M196b/c store-name convention:
// mail-<acct> serves GOMAIL, irc-<acct> serves GOIRC. Any other name
// stages unbound, the same uid-scope a hand-edited SECRETS.TXT line
// without the fourth field carries. The kernel refuses a list that names
// the COMMITTER, never the asker — GOVAULT staging another app's row is
// exactly the intended use.
func provisionApps(name string) string {
	switch {
	case strings.HasPrefix(name, "mail-"):
		return "GOMAIL.ELF"
	case strings.HasPrefix(name, "irc-"):
		return "GOIRC.ELF"
	}
	return ""
}

// storeRowBytesSafe is the slot-96 row-grammar boundary: key and value are
// concatenated into a tab-separated line, so a field carrying a tab or a
// line break has no faithful representation. Refusing here is what keeps a
// value suffix from becoming the row's apps field.
func storeRowBytesSafe(s string) bool {
	return !strings.ContainsAny(s, "\t\r\n")
}

// storeLogKey keeps a malformed name out of serial/status when the name is
// the byte string carrying row syntax. Ordinary names pass through verbatim.
func storeLogKey(name string) string {
	if storeRowBytesSafe(name) {
		return name
	}
	return "<unrepresentable-name>"
}

// provision is the list face's 'p': stage the selected entry into the
// kernel's pending-ask table under its own name. The store bounds are
// checked up front so the status line names the real problem (a 48-char
// vault name or a 256-byte secret can never fit a 32/64 store row) rather
// than echoing the kernel's EINVAL.
func (a *app) provision() {
	if a.m.sel < 0 || a.m.sel >= len(a.m.entries) {
		return
	}
	e := &a.m.entries[a.m.sel]
	name := string(e.Name)
	if len(e.Name) == 0 || len(e.Name) > vi.SecretKeyMax ||
		len(e.Secret) == 0 || len(e.Secret) > vi.SecretValMax {
		vi.ConsoleLine(markerProvRef + storeLogKey(name) + " bounds")
		a.status = "provision: name ≤32, secret 1–64"
		return
	}
	if !storeRowBytesSafe(name) || !storeRowBytesSafe(string(e.Secret)) {
		vi.ConsoleLine(markerProvRef + storeLogKey(name) + " syntax")
		a.status = "provision: tab/newline cannot be represented in a store row"
		return
	}
	if len(a.asks) >= askMaxPending {
		vi.ConsoleLine(markerProvRef + name + " queue")
		a.status = "provision queue full — answer the seat prompts"
		return
	}
	id := storeAsk(name, string(e.Secret), provisionApps(name))
	if id < 0 {
		vi.ConsoleLine(markerProvRef + name + " " + vi.ErrnoName(id))
		a.status = "provision refused: " + vi.ErrnoName(id)
		return
	}
	a.asks = append(a.asks, pendingAsk{id: id, key: name})
	vi.ConsoleLine(markerProvision + name)
	a.receipt(actProvision, []byte(name))
	a.status = "asked to provision " + name
}

// pollAsks reads each staged ask's verdict once per loop pass — the same
// site the state-ask poll keeps, so the answer lands even while the seat's
// modal owns the keyboard. A terminal verdict is consumed on read (#3406):
// mark it, receipt it, retire it. Pending simply waits; a vanished ask
// (ENOENT — the kernel reaped the row) or an unverdict-like result is the
// named refusal, never silence. Runs on every face: a locked vault still
// owes the store its answer.
func (a *app) pollAsks() {
	if len(a.asks) == 0 {
		return
	}
	kept := a.asks[:0]
	for _, p := range a.asks {
		op := "provision"
		grantMarker, denyMarker := markerProvGrant, markerProvDeny
		grantAction, denyAction := actProvGrant, actProvDeny
		refMarker := markerProvRef
		granted, denied := "provisioned ", "provision denied "
		if p.op == pendingRotate {
			op = "rotate"
			grantMarker, denyMarker = markerRotateGrant, markerRotateDeny
			grantAction, denyAction = actRotateGrant, actRotateDeny
			refMarker = markerRotateRef
			granted, denied = "rotated ", "rotate denied "
		} else if p.op == pendingRevoke {
			op = "revoke"
			grantMarker, denyMarker = markerRevokeGrant, markerRevokeDeny
			grantAction, denyAction = actRevokeGrant, actRevokeDeny
			refMarker = markerRevokeRef
			granted, denied = "revoked ", "revoke denied "
		}
		switch st := storeAskStatus(p.id); st {
		case vi.SecretAskPending:
			kept = append(kept, p)
		case vi.SecretAskCommitted:
			vi.ConsoleLine(grantMarker + p.key)
			a.receipt(grantAction, []byte(p.key))
			a.status = granted + p.key
		case vi.SecretAskDropped:
			vi.ConsoleLine(denyMarker + p.key)
			a.receipt(denyAction, []byte(p.key))
			a.status = denied + p.key
		case vi.SecretAskRefused:
			vi.ConsoleLine(refMarker + p.key + " commit")
			a.receipt(refAction(p.op), []byte(p.key))
			a.status = op + " refused " + p.key
			a.toast(a.status)
		default:
			if st < 0 {
				vi.ConsoleLine(refMarker + p.key + " " + vi.ErrnoName(st))
			} else {
				vi.ConsoleLine(refMarker + p.key + " verdict=" + vi.Itoa64(st))
			}
			a.status = op + " verdict lost " + p.key
		}
	}
	a.asks = kept
}

// refAction is the audit row for a consent that reached the kernel but was
// retired refused — the conditional-rotation stale/binding refusals the
// generation protocol is built to name.
func refAction(op pendingOp) string {
	if op == pendingRotate {
		return actRotateRef
	}
	if op == pendingRevoke {
		return actRevokeRef
	}
	return actProvRef
}
