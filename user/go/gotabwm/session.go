// /host/SESSION.TABS uses the host tabcodec v2 layout (tabsv2.go).
// Only a missing file permits first-boot defaults. Corrupt data fails
// closed, and an empty restore must not overwrite the saved session.
package main

import "virelai/vi"

const (
	sessionPath   = "/host/SESSION.TABS"
	sessionIDBase = uint32(0x100) // placeholder ids; records have no window id
)

type sessionLoadState uint8

const (
	sessionMissing sessionLoadState = iota
	sessionRestored
	sessionCorrupt
)

var (
	sessionSeq uint16 = 1
	// sessionDirty tracks unpublished changes, not permission to write.
	// A failed publish or empty strip leaves it set. Callers skip no-ops.
	sessionDirty bool
)

func sessionTitlesLine(s *TabStrip) string {
	titles := ""
	pins := "pin="
	for i := 0; i < s.count; i++ {
		if i > 0 {
			titles += ","
			pins += ","
		}
		titles += s.tabs[i].Title
		if s.tabs[i].Pinned {
			pins += "1"
		} else {
			pins += "0"
		}
	}
	a := 0
	if s.count > 0 {
		a = s.focus
	}
	return titles + " " + pins + " active=" + dec(uint32(a))
}

// Use a synced temporary file so a crash cannot leave a partial session
// or layout at the live path. Host tests replace the guest-only writer.
var writeHostFile = func(path string, data []byte) bool {
	return vi.WriteFileSafe(path, data) == 0
}

// Host tests replace readSessionFile because ReadFileAll returns -ENOSYS there.
var readSessionFile = func(path string, max int) ([]byte, int64) {
	return vi.ReadFileAll(path, max)
}

// sessionRows excludes pending placeholders. Persisting them as live tabs
// could accumulate duplicates across boots. If the focused row is omitted,
// record no active tab.
func (s *TabStrip) sessionRows() TabStrip {
	var out TabStrip
	fid, has := s.Focused()
	for i := 0; i < s.count; i++ {
		t0 := s.tabs[i]
		if t0.ID >= sessionIDBase {
			continue
		}
		// Do not relaunch the welcome tour on every restore. The close stack
		// still allows an explicit reopen.
		if t0.Bin == welcomeBin {
			continue
		}
		if !out.openTab(t0.ID, t0.Title, t0.Bin) {
			return TabStrip{}
		}
		j := out.count - 1
		out.tabs[j].Pinned = t0.Pinned
		out.tabs[j].Frozen = t0.Frozen
		out.tabs[j].State = t0.State
		out.tabs[j].StateVer = t0.StateVer
	}
	out.focus = -1 // set AFTER the loop: openTab focuses the first row
	if has {
		if i := out.index(fid); i >= 0 {
			out.focus = i
		}
	}
	return out
}

// noteSessionMutation writes each change immediately. The seat has no
// debounce timer and may exit without a final save.
func noteSessionMutation() bool {
	sessionDirty = true
	return writeSession()
}

// writeSession groups records by space and marks the live focus active.
// Refuse an empty session to preserve the last usable snapshot.
func writeSession() bool {
	if startupTerminal.window != 0 {
		return false
	}
	recs, active, ok := sessionRecordsV2()
	if !ok {
		return false
	}
	raw, dropped, ok := encodeRecordsV2(sessionSeq, recs, active)
	if !ok {
		vi.ConsoleLine("gotabwm: session write fail")
		return false
	}
	for _, d := range dropped {
		vi.ConsoleLine(MarkerStateDrop + d + " full")
	}
	if !writeHostFile(sessionPath, raw) {
		vi.ConsoleLine("gotabwm: session write fail")
		return false
	}
	sessionDirty = false
	sessionSeq++
	vi.ConsoleLine(MarkerSessionWrite + vi.Itoa64(int64(len(recs))))
	if spaceN > 1 {
		vi.ConsoleLine(MarkerSessionSpaces + "n=" + vi.Itoa64(int64(spaceN)))
	}
	// Update or clear the pane sidecar after publishing the records.
	writePanesFile()
	return true
}

// restoreSessionBytes distributes records by group and selects the live
// space. Distinguish a missing file from a corrupt or valid empty file.
func restoreSessionBytes(strip *TabStrip, b []byte, readResult int64) (uint16, sessionLoadState) {
	if readResult == vi.ErrFileNotFound {
		return 0, sessionMissing
	}
	if readResult < 0 || b == nil {
		return 0, sessionCorrupt
	}
	seq, ok := applySpacesV2(b)
	if !ok {
		return 0, sessionCorrupt
	}
	*strip = tabs
	return seq, sessionRestored
}

// loadSession decodes the saved spaces before launching their clients.
func loadSession() sessionLoadState {
	b, r := readSessionFile(sessionPath, tabsV2MaxBytes)
	seq, state := restoreSessionBytes(&tabs, b, r)
	// Capture the recorded titles and focus before launches can drop rows.
	sessionEcho = sessionTitlesLine(&tabs)
	if state == sessionMissing {
		return state
	}
	if state == sessionCorrupt {
		vi.ConsoleLine(MarkerSessionBad)
		return state
	}
	sessionSeq = seq + 1
	if tabs.Count() == 0 {
		return state
	}
	// Resolve sidecar indices before adoption replaces placeholder IDs.
	loadPanesFile()
	// Placeholder ids (sessionIDBase+) are not kernel windows. Leave
	// hostedApp=0 so a later Wmctl* cannot aim at 0x100+i until adoption
	// swaps in a real id. stripDone skips the live choreography that
	// would close/split the restored strip.
	hostedApp = 0
	stripDone = true
	loadN := 0
	for si := 0; si < spaceN; si++ {
		loadN += stripOf(si).Count()
	}
	vi.ConsoleLine(MarkerSessionLoad + vi.Itoa64(int64(loadN)) + " mode=restore")
	vi.ConsoleLine(MarkerSessionTitles + sessionEcho)
	if spaceN > 1 {
		vi.ConsoleLine(MarkerSessionSpaces + "n=" + vi.Itoa64(int64(spaceN)) +
			" cur=" + spaces[spaceCur].Name)
	}
	// Keep the frozen count separate. Consumers match the titles line exactly.
	vi.ConsoleLine(MarkerSessionFreeze + vi.Itoa64(int64(tabs.FrozenCount())))
	dumpOrder()
	_ = writeLayoutFile()
	vi.ConsoleLine(MarkerSessionReexec + vi.Itoa64(int64(reexecSession())))
	return state
}

// sessionReexecHold bounds the wait for a declaration in composite ticks.
const sessionReexecHold = hostTicks

// reexecWait identifies a pending row by PID and space. Adoption also
// checks the executable because the kernel can reuse PIDs. A display
// title can change and is never proof of ownership.
type reexecWait struct {
	pid   uint8
	space uint8
	id    uint32 // the placeholder window id the row still carries
}

var (
	reexecPending [MaxSpaces * MaxTabs]reexecWait
	reexecN       int
	reexecHold    int
	// sessionEcho preserves the decoded snapshot for restoreWitnessLine.
	sessionEcho string
)

// dropRestoredRow removes a placeholder locally. It has no kernel window
// to close. The reopen stack lets the user retry a refused launch.
func dropRestoredRow(si int, t0 Tab, why string) {
	name := t0.Title
	if name == "" {
		name = t0.Bin
	}
	vi.ConsoleLine(MarkerSessionDrop + name + " " + why)
	_ = stripOf(si).CloseTab(t0.ID)
}

// reexecPendingID drives the spinner only while a declaration is pending.
func reexecPendingID(id uint32) bool {
	for i := 0; i < reexecN; i++ {
		if reexecPending[i].id == id {
			return true
		}
	}
	return false
}

// reexecSession returns the number of launches across all spaces.
// Drop rows without executables and rows the task pool refuses.
func reexecSession() int {
	issued := 0
	for si := 0; si < spaceN; si++ {
		s := stripOf(si)
		var rows [MaxTabs]Tab
		n := s.Count()
		copy(rows[:], s.tabs[:n])
		for i := 0; i < n; i++ {
			t0 := rows[i]
			if t0.Bin == "" {
				dropRestoredRow(si, t0, "unbacked")
				continue
			}
			pid, err := execApp(t0.Bin)
			if err != nil || pid <= 0 || pid > 255 {
				seatRefusalErr(err, "exec "+t0.Bin, t0.Bin)
				dropRestoredRow(si, t0, "exec")
				continue
			}
			vi.ConsoleLine(MarkerSessionExec + t0.Bin)
			reexecPending[reexecN] = reexecWait{
				pid: uint8(pid), space: uint8(si), id: t0.ID}
			reexecN++
			issued++
		}
	}
	if reexecN > 0 {
		reexecHold = sessionReexecHold
		reexecSettleArmed = true
	}
	return issued
}

// adoptReexec replaces the placeholder ID without changing the saved
// position, title, flags or focus. Hide windows on dormant spaces at once.
// Return -1 for an unmatched or late declaration so it joins as a new tab.
func adoptReexec(pid uint8, id uint32, bin string) int {
	for i := 0; i < reexecN; i++ {
		if reexecPending[i].pid != pid {
			continue
		}
		phid := reexecPending[i].id
		si := int(reexecPending[i].space)
		reexecPending[i] = reexecPending[reexecN-1]
		reexecPending[reexecN-1] = reexecWait{}
		reexecN--
		s := stripOf(si)
		idx := s.index(phid)
		if idx < 0 {
			return -1
		}
		if bin == "" || bin != s.tabs[idx].Bin {
			// A recycled PID must not inherit another app's state.
			dropRestoredRow(si, s.tabs[idx], "owner")
			return -1
		}
		s.tabs[idx].ID = id
		s.retreeID(phid, id)
		if len(s.tabs[idx].State) > 0 && id <= 255 {
			// The session record's blob is an unclaimed handoff until
			// this instance's own restore_state asks for it — a save
			// landing first could only carry pre-restore defaults, so
			// serveStateSave refuses it like the reopen path's (#3737).
			stateAdoptPend[id] = true
		}
		if si != spaceCur {
			wmctlSetVisible(id, false)
		}
		return idx
	}
	return -1
}

// procsAlive is the pid-liveness seam for the reap half: vi.Procs in the
// guest, a stub in tests. Failing open (true) on an unreadable table keeps
// a pending row from being reaped by an unavailable answer — the tick
// deadline below is the backstop either way.
var procsAlive = func(pid uint8) bool {
	var rows [64]vi.ProcRow
	n, r := vi.Procs(rows[:])
	if r < 0 {
		return true
	}
	for i := 0; i < n; i++ {
		if uint8(rows[i].PID) == pid {
			return rows[i].State == vi.ProcCreated || rows[i].State == vi.ProcRunning
		}
	}
	return false
}

// procsCpuTicks reads one pid's cumulative scheduler-work counter from the
// ADR 0047 v2 snapshot (#2703's app-quiet probe: the focused tab's cpu_ticks
// is the only seat-visible measure of work it is still doing on already-
// delivered input). ok=false on an unreadable table, a missing pid, or a
// kernel that answered a v1 stream — a caller that cannot probe has no
// evidence of busyness, not proof of quiet.
var procsCpuTicks = func(pid uint8) (uint64, bool) {
	var rows [64]vi.ProcRow
	n, r := vi.ProcsV2(rows[:])
	if r < 0 {
		return 0, false
	}
	for i := 0; i < n; i++ {
		if uint8(rows[i].PID) == pid {
			return rows[i].CpuTicks, rows[i].RowVer >= vi.ProcRowVersion2
		}
	}
	return 0, false
}

// reapSessionReexec runs on the composite cadence while restores are
// outstanding: a pid that died before declaring drops its row now, and a
// pid still pending when the hold expires drops its row too — a declare
// that arrives afterwards joins as an ordinary new tab. When the set
// drains, finishReexec lands the recorded focus and the live dumps.
func reapSessionReexec() {
	for i := 0; i < reexecN; {
		if procsAlive(reexecPending[i].pid) {
			i++
			continue
		}
		s := stripOf(int(reexecPending[i].space))
		if idx := s.index(reexecPending[i].id); idx >= 0 {
			dropRestoredRow(int(reexecPending[i].space), s.At(idx), "dead")
		}
		reexecPending[i] = reexecPending[reexecN-1]
		reexecPending[reexecN-1] = reexecWait{}
		reexecN--
	}
	if reexecN > 0 && reexecHold > 0 {
		reexecHold--
		if reexecHold == 0 {
			for reexecN > 0 {
				si := int(reexecPending[reexecN-1].space)
				s := stripOf(si)
				if idx := s.index(reexecPending[reexecN-1].id); idx >= 0 {
					dropRestoredRow(si, s.At(idx), "late")
				}
				reexecN--
			}
		}
	}
	maybeFinishReexec()
}

// reexecSettleArmed is the once-latch for the settle: armed by a restore
// that issued execs, consumed when the pending set has fully drained —
// by adoption or by the reap. A boot that never armed it never settles.
var reexecSettleArmed bool

func maybeFinishReexec() {
	if reexecSettleArmed && reexecN == 0 {
		reexecSettleArmed = false
		finishReexec()
	}
}

// finishReexec lands the recorded focus once the pending set has drained:
// the focused row's live window gets the real raise (a later-declaring
// window may have held kernel focus through the fan-out). If the focused
// row never came back, the first live row takes it. The order and layout
// dumps then go out with the real window ids.
func finishReexec() {
	fid, ok := tabs.Focused()
	if !ok || fid >= sessionIDBase {
		fid = 0
		for i := 0; i < tabs.Count(); i++ {
			if id := tabs.At(i).ID; id < sessionIDBase {
				fid = id
				break
			}
		}
	}
	live := 0
	for si := 0; si < spaceN; si++ {
		s := stripOf(si)
		for i := 0; i < s.Count(); i++ {
			if s.At(i).ID < sessionIDBase {
				live++
			}
		}
	}
	if fid != 0 {
		_ = tabs.FocusTab(fid)
		hostedApp = fid
		if focusRaise(fid) == 0 {
			vi.ConsoleLine(MarkerTabFocus + vi.Itoa64(int64(fid)))
			vi.ConsoleLine(MarkerHostFocus + vi.Itoa64(int64(fid)))
		}
	}
	vi.ConsoleLine(MarkerSessionLive + vi.Itoa64(int64(live)))
	// Hide dormant windows again in case of early declarations or ID reuse.
	for si := 0; si < spaceN; si++ {
		if si == spaceCur {
			continue
		}
		spaceSetVisible(&spaces[si].Strip, false)
	}
	// Apply pane geometry only after the placeholder IDs have settled.
	if tabs.treeN != 0 {
		_ = applyTreeRects()
	}
	dumpOrder()
	_ = writeLayoutFile()
}

// firstBootWorkspace is only for the default Go seat. A deliberately selected
// shim-only seat (wm=none) may exec GOTABWM for a gate, and the Zig fallback
// (wm=tabwm) owns its own startup path. A present session takes precedence
// even when its apps could not be restored.
func firstBootWorkspace(state sessionLoadState, wm string) bool {
	return state == sessionMissing && wm == "gotabwm"
}

func hasLiveGuestELF(rows []vi.ProcRow) bool {
	for _, row := range rows {
		if row.State != vi.ProcCreated && row.State != vi.ProcRunning {
			continue
		}
		name := row.Name()
		// Init supervises the seat; it is not a competing workspace client.
		if name != "GOTABWM.ELF" && name != "INIT.ELF" && len(name) > 4 && name[len(name)-4:] == ".ELF" {
			return true
		}
	}
	return false
}

// anotherGuestProgram prevents an explicitly started app (for example,
// GOSH in a gate script) from being duplicated by the first-boot default.
func anotherGuestProgram() bool {
	var rows [64]vi.ProcRow
	n, r := vi.Procs(rows[:])
	return r >= 0 && hasLiveGuestELF(rows[:n])
}
