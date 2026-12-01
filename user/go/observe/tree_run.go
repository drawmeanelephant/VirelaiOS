package observe

import (
	"fmt"

	"virelai/strace"
	"virelai/vi"
)

// drainTree consumes every currently queued record without printing one
// serial line per syscall. The records themselves stay in the bounded ring;
// the observer's durable evidence is the bounded exec/exit/node accounting
// derived from them.
func drainTree(session *strace.Session, tracker *treeTracker) (uint64, error) {
	var dropped uint64
	for {
		records, loss, err := session.Read()
		if err != nil {
			return dropped, err
		}
		dropped = loss
		now := vi.Nanos()
		for _, record := range records {
			for _, event := range tracker.observe(record, now) {
				printTreeEvent(event)
				if event.kind == treeEventExit {
					pollTreePeak(event.node)
				}
			}
			// A full ring can keep every batch full for seconds. Publish an
			// exec-derived filter before draining the rest of that backlog,
			// or a child is followed only after it has already exited.
			if err := syncTreeFilter(session, tracker); err != nil {
				return dropped, err
			}
		}
		if len(records) < vi.ObserveMaxReadRecords {
			return dropped, nil
		}
	}
}

func pollTreePeak(n *treeNode) {
	stat, err := vi.HeapStat(n.pid)
	if err != nil {
		return
	}
	n.peakPages = stat.PeakPages
	n.peakSeen = true
}

func pollActiveTreePeaks(tracker *treeTracker) {
	for _, n := range tracker.active {
		pollTreePeak(n)
	}
}

func syncTreeFilter(session *strace.Session, tracker *treeTracker) error {
	if !tracker.filterDirty {
		return nil
	}
	if err := session.Filter(tracker.filterPIDs(), nil); err != nil {
		return err
	}
	tracker.filterDirty = false
	return nil
}

func scanTreeProcesses(tracker *treeTracker) error {
	var rows [64]vi.ProcRow
	n, rc := vi.Procs(rows[:])
	if rc < 0 {
		return fmt.Errorf("procs rc=%d", rc)
	}
	now := vi.Nanos()
	for _, event := range tracker.reconcile(rows[:n], now) {
		printTreeEvent(event)
		if event.kind == treeEventExit {
			pollTreePeak(event.node)
		}
	}
	return nil
}

// treeSession is the exec mode asked for by #4001: arm before the root's
// first syscall, then follow successful sys_exec results through the
// dynamic filter seam. It deliberately does not claim per-child CPU
// profiling: the profile ABI still takes a static pid set.
func treeSession(file string, args []string) error {
	start := vi.Nanos()
	observerPID, hasObserverPID := vi.SelfPid()
	session, rootPID, err := strace.ArmExec(file, args, nil)
	if err != nil {
		return fail(err)
	}
	tracker := newTreeTracker(rootPID, uint64(observerPID), hasObserverPID, file, start)
	vi.ConsoleLine(fmt.Sprintf("observe: tree armed pid=%d ppid=%s image=%s",
		rootPID, optionalUint(uint64(observerPID), hasObserverPID), file))

	finish := func() (uint64, error) {
		if err := session.Disarm(); err != nil {
			return 0, err
		}
		dropped, err := drainTree(session, tracker)
		for _, n := range tracker.nodes {
			pollTreePeak(n)
		}
		for _, n := range tracker.nodes {
			vi.ConsoleLine(n.summaryLine())
		}
		vi.ConsoleLine(fmt.Sprintf("observe: tree summary nodes=%d execs=%d exits=%d tree_too_large=%d records_dropped=%d unresolved=%d",
			len(tracker.nodes), tracker.execs, tracker.exits, tracker.tooLarge, dropped, tracker.unresolved))
		return dropped, err
	}

	lastScan, lastPeak := int64(0), int64(0)
	for {
		_, err := drainTree(session, tracker)
		if err != nil {
			_, _ = finish()
			return fail(err)
		}
		if err := syncTreeFilter(session, tracker); err != nil {
			_, _ = finish()
			return fail(err)
		}
		now := vi.Nanos()
		if now-lastScan >= treeScanNs {
			if err := scanTreeProcesses(tracker); err != nil {
				_, _ = finish()
				return fail(err)
			}
			if err := syncTreeFilter(session, tracker); err != nil {
				_, _ = finish()
				return fail(err)
			}
			lastScan = now
		}
		if now-lastPeak >= treeScanNs {
			pollActiveTreePeaks(tracker)
			lastPeak = now
		}
		if len(tracker.active) == 0 {
			break
		}
		if now-start > treeDeadline {
			finalDropped, finishErr := finish()
			if finishErr != nil {
				return fail(finishErr)
			}
			return fail(fmt.Errorf("tree deadline: active=%d records_dropped=%d", len(tracker.active), finalDropped))
		}
		vi.SleepNs(treePollNs)
	}

	finalDropped, err := finish()
	if err != nil {
		return fail(err)
	}
	vi.ConsoleLine(fmt.Sprintf("observe: tree done records_dropped=%d", finalDropped))
	return nil
}
