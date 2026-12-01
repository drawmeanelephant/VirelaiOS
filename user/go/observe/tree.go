package observe

import (
	"fmt"

	"virelai/vi"
	"virelai/vsys"
)

// Process-tree sessions are deliberately bounded twice: the trace ABI can
// follow at most ObserveMaxPIDs live pids, and the observer retains at most
// maxTreeNodes lifecycle rows for its final report. Overflow is accounted
// by name rather than silently dropping the shape of a build.
const (
	maxTreeNodes         = 64
	maxTreeOverflowLines = 4
	treeDeadline         = int64(300) * 1e9
	treePollNs           = uint64(2_000_000)
	treeScanNs           = int64(50_000_000)
	treeMissingGraceNs   = int64(2) * 1e9
)

type treeNode struct {
	id           int
	pid          uint64
	ppid         uint64
	hasPPID      bool
	image        string
	bornObserved int64
	endObserved  int64
	bornTicks    uint64
	endTicks     uint64
	hasBornTicks bool
	hasEndTicks  bool
	syscalls     uint64
	exit         int64
	exitVisible  bool
	ended        bool
	unresolved   bool
	peakPages    uint64
	peakSeen     bool
	missingSince int64
}

func (n *treeNode) visibleNs() int64 {
	if n.bornObserved == 0 || n.endObserved <= n.bornObserved {
		return 0
	}
	return n.endObserved - n.bornObserved
}

// traceTicksToNanos is the clock conversion seam; host tests replace it
// because a host build has no EL0 counter frequency.
var traceTicksToNanos = vsys.TicksToNanos

// lifetimeNs is the process lifetime bounded by the entering exec and
// entering exit counter stamps. It is absent unless both records survived;
// visible_ns above is only the observer's processing window and may be much
// shorter when the bounded ring is backlogged.
func (n *treeNode) lifetimeNs() (int64, bool) {
	if !n.hasBornTicks || !n.hasEndTicks || n.endTicks < n.bornTicks {
		return 0, false
	}
	return traceTicksToNanos(n.endTicks - n.bornTicks), true
}

func optionalUint(value uint64, ok bool) string {
	if !ok {
		return "?"
	}
	return fmt.Sprintf("%d", value)
}

func optionalInt(value int64, ok bool) string {
	if !ok {
		return "?"
	}
	return fmt.Sprintf("%d", value)
}

func (n *treeNode) summaryLine() string {
	line := fmt.Sprintf("observe: node id=%d pid=%d ppid=%s image=%s visible_ns=%d peak_pages=%s syscalls_observed=%d exit=%s",
		n.id, n.pid, optionalUint(n.ppid, n.hasPPID), n.image, n.visibleNs(),
		optionalUint(n.peakPages, n.peakSeen), n.syscalls, optionalInt(n.exit, n.exitVisible))
	if lifetime, ok := n.lifetimeNs(); ok {
		line += fmt.Sprintf(" lifetime_ns=%d", lifetime)
	}
	return line
}

type treeEventKind int

const (
	treeEventExec treeEventKind = iota
	treeEventExit
	treeEventOverflow
	treeEventUnresolved
)

type treeEvent struct {
	kind   treeEventKind
	node   *treeNode
	pid    uint64
	ppid   uint64
	image  string
	source string
	bound  string
}

// treeTracker is the pure lifecycle side of an exec session. Trace records
// are evidence, not truth by assertion: a missed exec/exit is never
// invented, and records_dropped stays visible in the final summary.
type treeTracker struct {
	nodes       []*treeNode
	active      map[uint64]*treeNode
	execs       int
	exits       int
	tooLarge    int
	unresolved  int
	filterDirty bool
}

func newTreeTracker(rootPID, observerPID uint64, hasObserverPID bool, image string, now int64) *treeTracker {
	t := &treeTracker{active: make(map[uint64]*treeNode)}
	root := &treeNode{
		id:           0,
		pid:          rootPID,
		ppid:         observerPID,
		hasPPID:      hasObserverPID,
		image:        image,
		bornObserved: now,
	}
	t.nodes = append(t.nodes, root)
	t.active[rootPID] = root
	return t
}

func execRecordImage(r vi.TraceRecord) string {
	if r.StringMask&1 == 0 || r.FaultMask&1 != 0 || r.StringLengths[0] == 0 {
		return "<image-unknown>"
	}
	image := string(r.Strings[0][:r.StringLengths[0]])
	if r.TruncatedMask&1 != 0 {
		return image + "..."
	}
	return image
}

func successfulExec(r vi.TraceRecord) bool {
	return r.Number == 28 && r.Flags&(vi.TraceRedacted|vi.TraceNoReturn) == 0 &&
		r.Result >= 0 && r.Errno == 0
}

func (t *treeTracker) addChild(ppid, pid uint64, image string, now int64) (*treeNode, *treeEvent) {
	if len(t.nodes) >= maxTreeNodes || len(t.active) >= vi.ObserveMaxPIDs {
		t.tooLarge++
		bound := "active"
		if len(t.nodes) >= maxTreeNodes {
			bound = "total"
		}
		if t.tooLarge <= maxTreeOverflowLines {
			return nil, &treeEvent{kind: treeEventOverflow, pid: pid, ppid: ppid, image: image, bound: bound}
		}
		return nil, nil
	}
	n := &treeNode{
		id:           len(t.nodes),
		pid:          pid,
		ppid:         ppid,
		hasPPID:      true,
		image:        image,
		bornObserved: now,
	}
	t.nodes = append(t.nodes, n)
	t.active[pid] = n
	t.filterDirty = true
	return n, &treeEvent{kind: treeEventExec, node: n}
}

func (t *treeTracker) markExit(n *treeNode, status int64, now int64, source string) *treeEvent {
	if n.ended {
		return nil
	}
	n.ended = true
	n.exit = status
	n.exitVisible = true
	n.endObserved = now
	delete(t.active, n.pid)
	t.exits++
	t.filterDirty = true
	return &treeEvent{kind: treeEventExit, node: n, source: source}
}

func (t *treeTracker) markUnresolved(n *treeNode, now int64) *treeEvent {
	if n.ended {
		return nil
	}
	n.ended = true
	n.unresolved = true
	n.endObserved = now
	delete(t.active, n.pid)
	t.unresolved++
	t.filterDirty = true
	return &treeEvent{kind: treeEventUnresolved, node: n}
}

// observe applies one trace record. The exec record belongs to the parent;
// its successful result is the child pid. The child itself is added only
// from that evidence — never merely because an unknown pid appears.
func (t *treeTracker) observe(r vi.TraceRecord, now int64) []*treeEvent {
	var events []*treeEvent
	node := t.active[r.PID]
	if node != nil {
		node.syscalls++
	}
	if successfulExec(r) {
		t.execs++
		childPID := uint64(r.Result)
		// The kernel never hands out a live pid twice. If tracking still
		// believes that pid is active, the earlier occupant's exit evidence
		// was lost; name that ambiguity instead of overwriting the node.
		if previous := t.active[childPID]; previous != nil {
			if event := t.markUnresolved(previous, now); event != nil {
				events = append(events, event)
			}
		}
		_, event := t.addChild(r.PID, childPID, execRecordImage(r), now)
		if event != nil {
			if event.node != nil && r.CNTPCT != 0 {
				event.node.bornTicks = r.CNTPCT
				event.node.hasBornTicks = true
			}
			events = append(events, event)
		}
	}
	if r.Number == 3 && node != nil {
		if event := t.markExit(node, int64(r.Args[0]), now, "trace"); event != nil {
			if r.CNTPCT != 0 {
				event.node.endTicks = r.CNTPCT
				event.node.hasEndTicks = true
			}
			events = append(events, event)
		}
	}
	return events
}

// reconcile is the loss-aware backstop for a ring overwrite: the process
// registry can still prove an exit status after the sys_exit record itself
// was dropped. Absence alone is not instant proof — exec publication and a
// procs scan can race — so disappearance has a bounded grace period.
func (t *treeTracker) reconcile(rows []vi.ProcRow, now int64) []*treeEvent {
	var events []*treeEvent
	active := make([]*treeNode, 0, len(t.active))
	for _, n := range t.nodes {
		if t.active[n.pid] == n {
			active = append(active, n)
		}
	}
	for _, n := range active {
		found := false
		for _, row := range rows {
			if row.PID != n.pid {
				continue
			}
			found = true
			n.missingSince = 0
			if row.State == vi.ProcExited {
				if event := t.markExit(n, int64(row.ExitStatus), now, "procs"); event != nil {
					events = append(events, event)
				}
			}
			break
		}
		if found || t.active[n.pid] != n {
			continue
		}
		if n.missingSince == 0 {
			n.missingSince = now
			continue
		}
		if now-n.missingSince >= treeMissingGraceNs {
			if event := t.markUnresolved(n, now); event != nil {
				events = append(events, event)
			}
		}
	}
	return events
}

func (t *treeTracker) filterPIDs() []uint64 {
	pids := make([]uint64, 0, len(t.active))
	for _, n := range t.nodes {
		if !n.ended {
			pids = append(pids, n.pid)
		}
	}
	return pids
}

func printTreeEvent(event *treeEvent) {
	switch event.kind {
	case treeEventExec:
		n := event.node
		vi.ConsoleLine(fmt.Sprintf("observe: exec pid=%d ppid=%d image=%s", n.pid, n.ppid, n.image))
	case treeEventExit:
		n := event.node
		vi.ConsoleLine(fmt.Sprintf("observe: exit pid=%d status=%d source=%s", n.pid, n.exit, event.source))
	case treeEventOverflow:
		vi.ConsoleLine(fmt.Sprintf("observe: tree_too_large pid=%d ppid=%d image=%s bound=%s",
			event.pid, event.ppid, event.image, event.bound))
	case treeEventUnresolved:
		vi.ConsoleLine(fmt.Sprintf("observe: unresolved pid=%d image=%s", event.node.pid, event.node.image))
	}
}
