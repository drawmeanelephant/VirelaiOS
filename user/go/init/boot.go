package main

import (
	"errors"
	"strconv"
	"strings"

	"virelai/supervise"
	"virelai/svcgraph"
	"virelai/svcmanifest"
	"virelai/vi"
)

// Admission is arithmetic over the capacity table, not the old fixed
// eighteen-task cap. A default GOMAXPROCS=2 Go runtime costs four tasks
// (primary, sysmon, and two P workers); GOMAXPROCS=1 costs three. The
// measured-network-service table below is amended only from live-supervise
// evidence. Memory is charged in 4 KiB pages. The resident measurements
// include the primary task's kernel stack; every additional admitted task
// owns another 192 KiB kernel stack, so the solver adds that physical cost
// rather than mistaking sys_procs mem_bytes for the whole runtime. A
// schema-v2 mem.pages ceiling adds worst-case dynamic pages, their
// extensible ownership-record overhead, and the kernel-enforced post-spawn
// page-table placement allowance armed with that ceiling.
type admissionCost struct {
	tasks       uint64
	memoryPages uint64
	tablePages  uint64
}

type admissionBudget struct {
	tasks       uint64
	memoryPages uint64
	tablePages  uint64
}

const (
	admissionTaskCapacity         = 64
	admissionTableCapacity        = 512
	admissionProcessSnapshotWidth = 64

	// The pooled-page denominator includes the live kernel image, boot stack,
	// handoff, captured memory map, and fixed kernel commitments. sys_procs v2
	// does not export the excluded subset, so admission charges this named
	// conservative reserve instead of spending it. The 32 MiB bound covers the
	// architectural 32 MiB loader ceiling and the small boot fixed commitments;
	// live-supervise checks that the observed exclusions stay inside it.
	admissionKernelMemoryReservePages = 8192

	kernelThreadStackPages       = 48  // 192 KiB / 4 KiB (scheduler.task_stack_size)
	pagesPerLeafTable            = 512 // one 4 KiB L3 table covers 2 MiB
	demandTablePlacementMargin   = 16  // ADR 0042's bounded sparse-placement margin
	dynamicPageInlineCapacity    = 4096
	dynamicPagesPerOverflowBlock = 509

	defaultGOMAXPROCS    = 2
	defaultGoMemoryPages = 1462 // ceil(5,984,260 / 4096), the measured idled GOCALC row
	defaultGoRootPages   = 32   // largest measured Go service root/table cost
	nativeRootPages      = 21   // ceil of the measured ~20.8 small-native pages/root
	kernelTablePages     = 40   // rounded-up fixed table occupancy before user roots (38 observed)

	desktopRuntimeReserve = 9
)

func goTaskCost(gomaxprocs uint64) uint64 { return gomaxprocs + 2 }

func goRuntimeCost(gomaxprocs, memoryPages, tablePages uint64) admissionCost {
	tasks := goTaskCost(gomaxprocs)
	return admissionCost{tasks: tasks,
		memoryPages: memoryPages + (tasks-1)*kernelThreadStackPages,
		tablePages:  tablePages}
}

func startupGoCost() admissionCost {
	return goRuntimeCost(1, defaultGoMemoryPages, defaultGoRootPages)
}

func defaultGoCost() admissionCost {
	return goRuntimeCost(defaultGOMAXPROCS, defaultGoMemoryPages, defaultGoRootPages)
}

func failClosedServiceCost() admissionCost {
	cost := defaultGoCost()
	cost.tasks = admissionTaskCapacity
	return cost
}

func desktopReserve() admissionCost {
	cost := defaultGoCost()
	return admissionCost{tasks: cost.tasks * desktopRuntimeReserve,
		memoryPages: cost.memoryPages * desktopRuntimeReserve,
		tablePages:  cost.tablePages * desktopRuntimeReserve}
}

func subtractReserve(capacity, reserve uint64) uint64 {
	if reserve >= capacity {
		return 0
	}
	return capacity - reserve
}

// machineMemoryPages reads the pooled-page denominator exported by sys_procs
// v2. A v1-only kernel cannot tell INIT even the machine size, let alone the
// allocator exclusions; zero is the only honest capacity there, so every
// memory admission refuses numerically instead of borrowing a 512 MiB
// fallback that may exceed a small guest's whole RAM.
func machineMemoryPages() uint64 {
	var rows [admissionProcessSnapshotWidth]vi.ProcRow
	n, rc := vi.ProcsV2(rows[:])
	if rc >= 0 {
		for i := 0; i < n; i++ {
			if rows[i].TotalPages != 0 {
				return rows[i].TotalPages
			}
		}
	}
	return 0
}

func admissionLimit() admissionBudget {
	reserve := desktopReserve()
	allocatable := subtractReserve(machineMemoryPages(), admissionKernelMemoryReservePages)
	return admissionBudget{tasks: subtractReserve(admissionTaskCapacity, reserve.tasks),
		memoryPages: subtractReserve(allocatable, reserve.memoryPages),
		tablePages:  subtractReserve(admissionTableCapacity, reserve.tablePages)}
}

// measuredServiceCost is the M225a pinned measurement table. The values are
// upper envelopes of the live-supervise measurement legs recorded on #4109,
// not guesses at the runtime shape; unknown services keep the conservative
// default-GOMAXPROCS cost.
func measuredServiceCost(binary string) (admissionCost, bool) {
	switch binaryKey(binary) {
	case "GOHTTPD.ELF":
		return admissionCost{tasks: 4, memoryPages: 755 + 3*kernelThreadStackPages, tablePages: 31}, true
	case "FLINTD.ELF":
		return admissionCost{tasks: 4, memoryPages: 995 + 3*kernelThreadStackPages, tablePages: 32}, true
	}
	return admissionCost{}, false
}

// binaryKey canonicalizes the ASCII filename identity used by the host-share
// loader. VFAT image lookup does not distinguish letter case, so admission
// policy must not either: gosh.ELF is the same seat-owned shell as GOSH.ELF.
func binaryKey(binary string) string { return strings.ToUpper(binary) }

func sameBinary(a, b string) bool { return binaryKey(a) == binaryKey(b) }

func ceilDiv(n, divisor uint64) uint64 {
	if n == 0 {
		return 0
	}
	return (n-1)/divisor + 1
}

// declaredMemoryPages prices the physical pages hidden behind a dynamic-page
// ceiling: the user pages themselves plus the kernel's overflow ownership
// blocks after the inline 4096-entry record. The overflow blocks are not in
// the process ceiling, but they are real allocator memory.
func declaredMemoryPages(pages uint64) uint64 {
	if pages <= dynamicPageInlineCapacity {
		return pages
	}
	return pages + ceilDiv(pages-dynamicPageInlineCapacity, dynamicPagesPerOverflowBlock)
}

// declaredTablePages prices the runtime-enforced post-spawn table placement
// allowance armed by a schema-v2 memory ceiling: the packed contiguous leaf
// envelope plus the named sixteen-table placement margin, capped at the 512-page
// carve-out. The kernel charges every persistent intermediate/leaf table
// allocated after user code starts against the same budget. Sparse demand
// placement is therefore bounded by construction instead of being assumed
// away, while a contiguous stream still needs only its packed leaf tables.
func declaredTablePages(pages uint64) uint64 {
	if pages == 0 {
		return 0
	}
	tables := ceilDiv(pages, pagesPerLeafTable) + demandTablePlacementMargin
	if tables > admissionTableCapacity {
		return admissionTableCapacity
	}
	return tables
}

func withDeclaredMemory(cost admissionCost, mem *svcmanifest.MemoryResource) admissionCost {
	if mem != nil {
		cost.memoryPages += declaredMemoryPages(mem.Pages)
		cost.tablePages += declaredTablePages(mem.Pages)
	}
	return cost
}

func addCost(a, b admissionCost) admissionCost {
	return admissionCost{tasks: a.tasks + b.tasks,
		memoryPages: a.memoryPages + b.memoryPages,
		tablePages:  a.tablePages + b.tablePages}
}

func costOver(cost, used, limit uint64) bool {
	return cost > limit || used > limit-cost
}

func costAvailable(used, limit uint64) uint64 {
	if used >= limit {
		return 0
	}
	return limit - used
}

func budgetRefusal(dimension string, used, needed, available uint64) error {
	return errors.New("task-budget " + dimension +
		" used=" + strconv.FormatUint(used, 10) +
		" needed=" + strconv.FormatUint(needed, 10) +
		" available=" + strconv.FormatUint(available, 10))
}

func checkAdmissionCost(cost admissionCost, used admissionCost, limit admissionBudget) error {
	if costOver(cost.tasks, used.tasks, limit.tasks) {
		return budgetRefusal("tasks", used.tasks, cost.tasks, costAvailable(used.tasks, limit.tasks))
	}
	if costOver(cost.memoryPages, used.memoryPages, limit.memoryPages) {
		return budgetRefusal("memory-pages", used.memoryPages, cost.memoryPages, costAvailable(used.memoryPages, limit.memoryPages))
	}
	if costOver(cost.tablePages, used.tablePages, limit.tablePages) {
		return budgetRefusal("table-pages", used.tablePages, cost.tablePages, costAvailable(used.tablePages, limit.tablePages))
	}
	return nil
}

// A seat always reserves its first-boot shell. A .BIN suffix is not proof
// of a single-task program: only these two syscall-only fixtures qualify.
func serviceCost(service svcmanifest.Service) admissionCost {
	binary := binaryKey(service.Argv[0])
	var cost admissionCost
	if measured, ok := measuredServiceCost(binary); ok {
		cost = measured
	} else {
		switch binary {
		case "INITPRE.BIN", "INITDEP.BIN":
			cost = admissionCost{tasks: 1, memoryPages: defaultGoMemoryPages, tablePages: nativeRootPages}
		case "GOSH.ELF":
			// The login shell is seat-owned. A second manifest copy is not a
			// measurable service cost; price it as impossible so the refusal
			// remains a numeric task-budget rather than a partial activation.
			cost = failClosedServiceCost()
		default:
			if strings.HasSuffix(binary, ".ELF") {
				cost = imageMeasuredGoCost(service)
			} else {
				// An unpriced native image is fail-closed: charge the whole
				// scheduler pool so the numeric task check refuses it.
				cost = failClosedServiceCost()
			}
		}
	}
	return withDeclaredMemory(cost, service.Mem)
}

type bootService struct {
	config svcmanifest.Service
	child  *supervise.Supervisor
	ready  uint64
}

type Boot struct {
	plan       svcgraph.Plan
	services   map[string]*bootService
	seat       string
	hooks      supervise.Hooks
	rows       []supervise.Process
	seated     bool
	stopping   bool
	manifest   svcmanifest.Manifest
	seatBinary string
	loginShell bool
	retired    []*bootService
	reloadHold bool
}

func admit(m svcmanifest.Manifest, seatBinary string, loginShell, needSeat bool) (svcgraph.Plan, []svcgraph.Diagnostic, string, error) {
	if err := svcmanifest.Validate(m); err != nil {
		return svcgraph.Plan{}, nil, "", err
	}
	var nodes []svcgraph.Node
	for _, service := range m.Services {
		if service.Enabled {
			nodes = append(nodes, svcgraph.Node{Name: service.Name,
				Requires: service.Requires, Wants: service.Wants})
		}
	}
	plan, diagnostics, err := svcgraph.Resolve(nodes)
	if err != nil {
		return svcgraph.Plan{}, nil, "", err
	}
	seat := ""
	initCost := startupGoCost()
	shellReserve := defaultGoCost()
	used := admissionCost{tasks: 3 + initCost.tasks + shellReserve.tasks, // kernel, init, seat-owned GOSH
		memoryPages: initCost.memoryPages + shellReserve.memoryPages,
		tablePages:  kernelTablePages + initCost.tablePages + shellReserve.tablePages}
	limit := admissionLimit()
	if loginShell {
		login := defaultGoCost()
		if err := checkAdmissionCost(login, used, limit); err != nil {
			return svcgraph.Plan{}, nil, "", err
		}
		used = addCost(used, login)
	}
	for _, service := range m.Services {
		if !service.Enabled {
			continue
		}
		var cost admissionCost
		if sameBinary(service.Argv[0], seatBinary) {
			if seat != "" || service.Class != "boot" {
				return svcgraph.Plan{}, nil, "", errors.New("seat")
			}
			seat = service.Name
			cost = withDeclaredMemory(imageMeasuredGoCost(service), service.Mem)
		} else {
			cost = serviceCost(service)
		}
		if err := checkAdmissionCost(cost, used, limit); err != nil {
			return svcgraph.Plan{}, nil, "", err
		}
		used = addCost(used, cost)
	}
	if needSeat && seat == "" {
		return svcgraph.Plan{}, nil, "", errors.New("seat")
	}
	return plan, diagnostics, seat, nil
}

func NewBoot(m svcmanifest.Manifest, seatBinary string, loginShell bool, hooks supervise.Hooks) (*Boot, error) {
	plan, diagnostics, seat, err := admit(m, seatBinary, loginShell, true)
	if err != nil {
		return nil, err
	}
	b := &Boot{plan: plan, services: make(map[string]*bootService), hooks: hooks,
		seat: seat, seatBinary: seatBinary, loginShell: loginShell, manifest: cloneManifest(m)}
	for _, service := range m.Services {
		child, err := b.newService(service)
		if err != nil {
			return nil, err
		}
		b.services[service.Name] = child
	}
	for _, diagnostic := range diagnostics {
		hooks.Serial("init: " + diagnostic.Reason + " from=" + diagnostic.From + " to=" + diagnostic.To)
	}
	hooks.Serial("init: manifest ok n=" + strconv.Itoa(len(plan.Order)))
	return b, nil
}

func (b *Boot) newService(service svcmanifest.Service) (*bootService, error) {
	p := service.Restart
	hooks := b.hooks
	hooks.Table = func() ([]supervise.Process, error) { return b.rows, nil }
	memory, cpu, logBytes := uint64(0), uint64(0), uint64(0)
	if service.Mem != nil {
		memory = service.Mem.Pages
	}
	if service.CPU != nil {
		cpu = service.CPU.Ticks
	}
	if service.Log != nil {
		logBytes = service.Log.Bytes
	}
	child, err := supervise.New([]supervise.Service{{
		Name: service.Name, Binary: service.Argv[0], Args: service.Argv[1:],
		Policy: supervise.Policy{Restart: p.Restart, BackoffBaseS: p.BackoffBaseS,
			BackoffCapS: p.BackoffCapS, MaxRestarts: p.MaxRestarts, Window: p.Window},
		MemPages: memory, CPUTicks: cpu, LogBytes: logBytes,
	}}, hooks)
	return &bootService{config: cloneService(service), child: child}, err
}

func (b *Boot) satisfied(name string) bool {
	service := b.services[name]
	view, _ := service.child.Snapshot(name)
	return view.State == supervise.Running && view.Observed ||
		service.config.Restart.Restart == supervise.Never &&
			view.State == supervise.Exited && view.Status == 0
}

func (b *Boot) prerequisites(name string) bool {
	for _, prerequisite := range b.plan.Prerequisites[name] {
		if !b.satisfied(prerequisite) {
			return false
		}
	}
	return true
}

// Each child owns its unchanged restart counters. Hold Ready/Backoff ticks
// behind prerequisites, but always observe Running/Stopping children.
func (b *Boot) Tick() error {
	rows, err := b.hooks.Table()
	if err != nil {
		return err
	}
	b.rows = rows
	// Disabled and replaced children still own tasks until a subsequent
	// table poll sees their exit. Drain them before admitting new spawns.
	draining := b.reloadHold
	var retired []*bootService
	for _, service := range b.retired {
		if err := service.child.Tick(); err != nil {
			return err
		}
		if ownsProcess(service) {
			retired = append(retired, service)
			draining = true
		}
	}
	b.retired = retired
	for _, service := range b.services {
		if !service.config.Enabled {
			if err := service.child.Tick(); err != nil {
				return err
			}
		}
		view, _ := service.child.Snapshot(service.config.Name)
		draining = draining || view.State == supervise.Stopping
	}
	for order, name := range b.plan.Order {
		service := b.services[name]
		view, _ := service.child.Snapshot(name)
		allowed := b.prerequisites(name)
		if !b.stopping && !draining && view.State == supervise.Stopped && allowed {
			if err := service.child.Start(name); err != nil {
				return err
			}
			view, _ = service.child.Snapshot(name)
		}
		if (view.State == supervise.Ready || view.State == supervise.Backoff) && (!allowed || draining) {
			continue
		}
		// Supply one consistent table to all children. A newly exec'd pid
		// cannot be observed ready until the next outer poll.
		before := view.Starts
		if err := service.child.Tick(); err != nil {
			return err
		}
		view, _ = service.child.Snapshot(name)
		if view.Starts > before {
			b.hooks.Serial("init: start name=" + name + " order=" + strconv.Itoa(order+1))
		}
		if b.satisfied(name) && service.ready != view.Starts {
			service.ready = view.Starts
			b.hooks.Serial("init: ready name=" + name)
		}
		// A failed first exec of a boot-class service is unstartable; a
		// previously live on-failure boot child may recover before seating
		// without stopping its dependents. Enabled on-demand services are
		// not seat prerequisites merely because they start in the boot plan:
		// their supervisor owns the retry/failure lifecycle and an early
		// uncooperative exit must not tear down the seat before the monitor's
		// seating acknowledgement arrives.
		if !b.seated && !b.stopping && service.config.Class == "boot" &&
			(view.State == supervise.Failed ||
				view.State == supervise.Backoff && (view.Starts == 0 ||
					service.config.Restart.Restart != supervise.OnFailure) ||
				view.State == supervise.Exited && !b.satisfied(name)) {
			return errors.New("unstartable")
		}
	}
	return nil
}

// Registration is acknowledged by the kernel, not inferred from exec or
// from this process's running-row readiness contract.
func (b *Boot) SeatReady() bool { return b.satisfied(b.seat) }

func (b *Boot) Seated() {
	if !b.seated && b.SeatReady() {
		b.seated = true
		b.hooks.Serial("init: seated")
	}
}

func (b *Boot) Stop() error {
	b.stopping = true
	for i := len(b.plan.Order) - 1; i >= 0; i-- {
		name := b.plan.Order[i]
		if err := b.services[name].child.Stop(name); err != nil {
			return err
		}
	}
	for _, service := range b.retired {
		if err := service.child.Stop(service.config.Name); err != nil {
			return err
		}
	}
	return nil
}

func (b *Boot) Stopped() bool {
	for _, service := range b.services {
		if ownsProcess(service) {
			return false
		}
	}
	for _, service := range b.retired {
		if ownsProcess(service) {
			return false
		}
	}
	return true
}

func ownsProcess(service *bootService) bool {
	view, _ := service.child.Snapshot(service.config.Name)
	return view.State == supervise.Running || view.State == supervise.Stopping
}
