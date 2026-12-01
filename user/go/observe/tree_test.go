package observe

import (
	"strings"
	"testing"

	"virelai/vi"
)

func execRecord(pid, child uint64, image string) vi.TraceRecord {
	r := vi.TraceRecord{Version: vi.ObserveVersion, PID: pid, Number: 28, Result: int64(child)}
	r.StringMask = 1
	r.StringLengths[0] = uint16(copy(r.Strings[0][:], image))
	return r
}

func exitRecord(pid uint64, status uint64) vi.TraceRecord {
	return vi.TraceRecord{Version: vi.ObserveVersion, PID: pid, Number: 3,
		Args: [6]uint64{status}, Flags: vi.TraceNoReturn}
}

func TestTreeFollowsSuccessfulExecAndExit(t *testing.T) {
	tr := newTreeTracker(10, 2, true, "GOSH.ELF", 100)
	events := tr.observe(execRecord(10, 11, "GOHELLO.ELF"), 110)
	if len(events) != 1 || events[0].kind != treeEventExec {
		t.Fatalf("exec events=%v", events)
	}
	if len(tr.nodes) != 2 || len(tr.active) != 2 || !tr.filterDirty {
		t.Fatalf("nodes=%d active=%d dirty=%v", len(tr.nodes), len(tr.active), tr.filterDirty)
	}
	child := tr.nodes[1]
	if child.pid != 11 || child.ppid != 10 || child.image != "GOHELLO.ELF" {
		t.Fatalf("child=%+v", child)
	}
	events = tr.observe(exitRecord(11, 7), 200)
	if len(events) != 1 || events[0].kind != treeEventExit || events[0].source != "trace" {
		t.Fatalf("exit events=%v", events)
	}
	if child.syscalls != 1 || !child.exitVisible || child.exit != 7 || child.visibleNs() != 90 {
		t.Fatalf("child evidence=%+v visible=%d", child, child.visibleNs())
	}
	if got := child.summaryLine(); !strings.Contains(got, "pid=11") ||
		!strings.Contains(got, "ppid=10") || !strings.Contains(got, "image=GOHELLO.ELF") ||
		!strings.Contains(got, "visible_ns=90") || !strings.Contains(got, "syscalls_observed=1") ||
		!strings.Contains(got, "exit=7") {
		t.Fatal(got)
	}
}

func TestTreeLifetimeUsesCounterEvidenceWhenBothRecordsSurvive(t *testing.T) {
	old := traceTicksToNanos
	traceTicksToNanos = func(ticks uint64) int64 { return int64(ticks) * 10 }
	defer func() { traceTicksToNanos = old }()

	tr := newTreeTracker(10, 2, true, "GOSH.ELF", 100)
	exec := execRecord(10, 11, "GOHELLO.ELF")
	exec.CNTPCT = 1000
	tr.observe(exec, 110)
	exit := exitRecord(11, 0)
	exit.CNTPCT = 1009
	tr.observe(exit, 500)
	child := tr.nodes[1]
	lifetime, ok := child.lifetimeNs()
	if !ok || lifetime != 90 {
		t.Fatalf("lifetime=%d ok=%v child=%+v", lifetime, ok, child)
	}
	if got := child.summaryLine(); !strings.Contains(got, "lifetime_ns=90") {
		t.Fatal(got)
	}
}

func TestTreeLifetimeIsAbsentWithoutBothCounterStamps(t *testing.T) {
	tr := newTreeTracker(10, 2, true, "GOSH.ELF", 100)
	exec := execRecord(10, 11, "GOHELLO.ELF")
	exec.CNTPCT = 1000
	tr.observe(exec, 110)
	tr.observe(exitRecord(11, 0), 500)
	if _, ok := tr.nodes[1].lifetimeNs(); ok {
		t.Fatalf("zero exit counter became lifetime evidence: %+v", tr.nodes[1])
	}
}

func TestTreeIgnoresFailedExec(t *testing.T) {
	tr := newTreeTracker(10, 2, true, "GOSH.ELF", 100)
	r := execRecord(10, 0, "NOPE.ELF")
	r.Result = -6
	r.Errno = 6
	if events := tr.observe(r, 110); len(events) != 0 || len(tr.nodes) != 1 || tr.execs != 0 {
		t.Fatalf("events=%v nodes=%d execs=%d", events, len(tr.nodes), tr.execs)
	}
}

func TestTreeActiveBoundIsNamedAndExitsFreeFilterSlots(t *testing.T) {
	tr := newTreeTracker(1, 0, false, "ROOT.ELF", 100)
	for pid := uint64(2); pid <= 8; pid++ {
		tr.observe(execRecord(1, pid, "CHILD.ELF"), 100+int64(pid))
	}
	if len(tr.active) != vi.ObserveMaxPIDs {
		t.Fatalf("active=%d", len(tr.active))
	}
	events := tr.observe(execRecord(1, 9, "NINTH.ELF"), 200)
	if tr.tooLarge != 1 || len(events) != 1 || events[0].kind != treeEventOverflow || events[0].bound != "active" {
		t.Fatalf("overflow=%d events=%v", tr.tooLarge, events)
	}
	tr.observe(exitRecord(2, 0), 210)
	tr.observe(execRecord(1, 9, "NINTH.ELF"), 220)
	if tr.tooLarge != 1 || len(tr.nodes) != 9 || tr.active[9] == nil {
		t.Fatalf("after free: overflow=%d nodes=%d active=%v", tr.tooLarge, len(tr.nodes), tr.active)
	}
	for _, pid := range tr.filterPIDs() {
		if pid == 2 {
			t.Fatalf("exited pid stayed in filter: %v", tr.filterPIDs())
		}
	}
}

func TestTreePIDReuseNamesLostExitInsteadOfOverwriting(t *testing.T) {
	tr := newTreeTracker(1, 0, false, "ROOT.ELF", 100)
	tr.observe(execRecord(1, 2, "FIRST.ELF"), 110)
	events := tr.observe(execRecord(1, 2, "SECOND.ELF"), 120)
	if len(events) != 2 || events[0].kind != treeEventUnresolved || events[1].kind != treeEventExec {
		t.Fatalf("events=%v", events)
	}
	if tr.unresolved != 1 || len(tr.nodes) != 3 || tr.active[2] != tr.nodes[2] {
		t.Fatalf("unresolved=%d nodes=%d active=%+v", tr.unresolved, len(tr.nodes), tr.active)
	}
	if !tr.nodes[1].unresolved || tr.nodes[2].image != "SECOND.ELF" {
		t.Fatalf("nodes=%+v %+v", tr.nodes[1], tr.nodes[2])
	}
}

func TestTreeTotalBoundIsNamed(t *testing.T) {
	tr := newTreeTracker(1, 0, false, "ROOT.ELF", 100)
	for i := 1; i < maxTreeNodes; i++ {
		pid := uint64(i + 1)
		tr.observe(execRecord(1, pid, "CHILD.ELF"), 100+int64(i))
		tr.observe(exitRecord(pid, 0), 200+int64(i))
	}
	if len(tr.nodes) != maxTreeNodes {
		t.Fatalf("nodes=%d", len(tr.nodes))
	}
	events := tr.observe(execRecord(1, 99, "OVER.ELF"), 1000)
	if tr.tooLarge != 1 || len(events) != 1 || events[0].kind != treeEventOverflow || events[0].bound != "total" {
		t.Fatalf("overflow=%d events=%v", tr.tooLarge, events)
	}
}

func TestTreeReconcileUsesProcExitWhenTraceRecordWasLost(t *testing.T) {
	tr := newTreeTracker(10, 2, true, "GOSH.ELF", 100)
	tr.observe(execRecord(10, 11, "GOHELLO.ELF"), 110)
	row := vi.ProcRow{PID: 11, State: vi.ProcExited, ExitStatus: 3}
	events := tr.reconcile([]vi.ProcRow{row}, 500)
	if len(events) != 1 || events[0].kind != treeEventExit || events[0].source != "procs" {
		t.Fatalf("events=%v", events)
	}
	child := tr.nodes[1]
	if !child.exitVisible || child.exit != 3 || child.syscalls != 0 {
		t.Fatalf("child=%+v", child)
	}
}

func TestTreeReconcileUnresolvedOnlyAfterGrace(t *testing.T) {
	tr := newTreeTracker(10, 2, true, "GOSH.ELF", 100)
	if events := tr.reconcile(nil, 500); len(events) != 0 || tr.nodes[0].missingSince != 500 {
		t.Fatalf("first miss events=%v missing=%d", events, tr.nodes[0].missingSince)
	}
	if events := tr.reconcile(nil, 500+treeMissingGraceNs); len(events) != 1 ||
		events[0].kind != treeEventUnresolved || !tr.nodes[0].unresolved {
		t.Fatalf("events=%v root=%+v", events, tr.nodes[0])
	}
}

func TestExecRecordImageTruthfullyMarksMissingAndTruncated(t *testing.T) {
	r := execRecord(1, 2, "SHORT.ELF")
	if got := execRecordImage(r); got != "SHORT.ELF" {
		t.Fatal(got)
	}
	r.TruncatedMask = 1
	if got := execRecordImage(r); !strings.HasSuffix(got, "...") {
		t.Fatal(got)
	}
	r.FaultMask = 1
	if got := execRecordImage(r); got != "<image-unknown>" {
		t.Fatal(got)
	}
}
