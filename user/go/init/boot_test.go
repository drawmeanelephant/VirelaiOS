package main

import (
	"encoding/binary"
	"errors"
	"os"
	"reflect"
	"strings"
	"testing"
	"unsafe"

	"virelai/supervise"
	"virelai/svcmanifest"
	"virelai/vi"
)

const testMachineMemoryPages = 0x1febf

type admissionOpenFile struct {
	body []byte
	pos  int
}

type admissionTestKernel struct {
	totalPages uint64
	files      map[string][]byte
	opens      map[uint32]*admissionOpenFile
	nextHandle uint32
}

func testELF64RX(vaddr, filesz, memsz uint64) []byte {
	const phoff = 64
	const payload = 4096
	body := make([]byte, int(payload+filesz))
	copy(body[0:4], []byte{0x7f, 'E', 'L', 'F'})
	body[4], body[5], body[6] = 2, 1, 1
	binary.LittleEndian.PutUint16(body[16:], 2)
	binary.LittleEndian.PutUint16(body[18:], 0xb7)
	binary.LittleEndian.PutUint32(body[20:], 1)
	binary.LittleEndian.PutUint64(body[24:], vaddr)
	binary.LittleEndian.PutUint64(body[32:], phoff)
	binary.LittleEndian.PutUint16(body[52:], 64)
	binary.LittleEndian.PutUint16(body[54:], 56)
	binary.LittleEndian.PutUint16(body[56:], 1)
	binary.LittleEndian.PutUint32(body[phoff:], 1)
	binary.LittleEndian.PutUint32(body[phoff+4:], 5)
	binary.LittleEndian.PutUint64(body[phoff+8:], payload)
	binary.LittleEndian.PutUint64(body[phoff+16:], vaddr)
	binary.LittleEndian.PutUint64(body[phoff+32:], filesz)
	binary.LittleEndian.PutUint64(body[phoff+40:], memsz)
	return body
}

func testMinimalELF() []byte { return testELF64RX(0x1000, 4096, 4096) }

func newAdmissionTestKernel(totalPages uint64) *admissionTestKernel {
	return &admissionTestKernel{totalPages: totalPages,
		files: make(map[string][]byte), opens: make(map[uint32]*admissionOpenFile)}
}

func hookString(ptr, length uintptr) string {
	if length == 0 {
		return ""
	}
	return string(unsafe.Slice((*byte)(unsafe.Pointer(ptr)), int(length)))
}

func (k *admissionTestKernel) hook(num uintptr, a0, a1, a2, a3 uintptr) int64 {
	switch num {
	case vi.SlotProcs:
		row := unsafe.Slice((*byte)(unsafe.Pointer(a0)), vi.ProcRowBytesV2)
		for i := range row {
			row[i] = 0
		}
		row[0] = byte(vi.ProcRowVersion2)
		binary.LittleEndian.PutUint32(row[4:], uint32(vi.ProcRowBytesV2))
		binary.LittleEndian.PutUint64(row[8:], 1)
		binary.LittleEndian.PutUint64(row[16:], vi.ProcRunning)
		copy(row[32:48], "INIT.ELF")
		binary.LittleEndian.PutUint32(row[72:], 1)
		binary.LittleEndian.PutUint32(row[76:], uint32(k.totalPages))
		return 1
	case vi.SlotFileOpen:
		path := strings.ToUpper(hookString(a0, a1))
		body, ok := k.files[path]
		if !ok && strings.HasSuffix(path, ".ELF") {
			body, ok = testMinimalELF(), true
		}
		if !ok {
			return -vi.ErrENOENT
		}
		k.nextHandle++
		h := k.nextHandle
		k.opens[h] = &admissionOpenFile{body: body}
		return int64(h)
	case vi.SlotFileRead:
		open := k.opens[uint32(a0)]
		if open == nil {
			return -vi.ErrEBADF
		}
		if open.pos >= len(open.body) || a2 == 0 {
			return 0
		}
		n := int(a2)
		if remain := len(open.body) - open.pos; n > remain {
			n = remain
		}
		copy(unsafe.Slice((*byte)(unsafe.Pointer(a1)), int(a2)), open.body[open.pos:open.pos+n])
		open.pos += n
		return int64(n)
	case vi.SlotFileClose:
		delete(k.opens, uint32(a0))
		return 0
	}
	return -vi.ErrENOSYS
}

func admissionMemoryHook(totalPages uint64) func(uintptr, uintptr, uintptr, uintptr, uintptr) int64 {
	return newAdmissionTestKernel(totalPages).hook
}

func installAdmissionELFFiles(t *testing.T, files map[string][]byte) {
	t.Helper()
	k := newAdmissionTestKernel(testMachineMemoryPages)
	for name, body := range files {
		k.files[strings.ToUpper("/host/"+name)] = body
	}
	previous := vi.SetSyscallHookForTest(k.hook)
	t.Cleanup(func() { vi.SetSyscallHookForTest(previous) })
}

func installAdmissionMemory(t *testing.T, totalPages uint64) {
	t.Helper()
	previous := vi.SetSyscallHookForTest(admissionMemoryHook(totalPages))
	t.Cleanup(func() { vi.SetSyscallHookForTest(previous) })
}

func installAdmissionMemoryUnavailable(t *testing.T) {
	t.Helper()
	kernel := newAdmissionTestKernel(testMachineMemoryPages)
	previous := vi.SetSyscallHookForTest(func(num uintptr, a0, a1, a2, a3 uintptr) int64 {
		if num == vi.SlotProcs {
			return -vi.ErrENOSYS
		}
		return kernel.hook(num, a0, a1, a2, a3)
	})
	t.Cleanup(func() { vi.SetSyscallHookForTest(previous) })
}

func TestMain(m *testing.M) {
	previous := vi.SetSyscallHookForTest(admissionMemoryHook(testMachineMemoryPages))
	code := m.Run()
	vi.SetSyscallHookForTest(previous)
	os.Exit(code)
}

type fakeBoot struct {
	now       int64
	rows      []supervise.Process
	launches  []string
	argv      [][]string
	resources []supervise.ResourceCeilings
	kills     []uint64
	markers   []string
	failExec  bool
}

func (f *fakeBoot) hooks() supervise.Hooks {
	return supervise.Hooks{
		Now:   func() int64 { return f.now },
		Table: func() ([]supervise.Process, error) { return f.rows, nil },
		Exec: func(binary string, resources supervise.ResourceCeilings, args ...string) (int64, error) {
			f.launches = append(f.launches, binary)
			f.argv = append(f.argv, append([]string(nil), args...))
			f.resources = append(f.resources, resources)
			if f.failExec {
				return -1, errors.New("exec")
			}
			pid := int64(len(f.rows) + 1)
			f.rows = append(f.rows, supervise.Process{PID: pid, Running: true})
			return pid, nil
		},
		Kill: func(pid uint64) int64 {
			f.kills = append(f.kills, pid)
			for i := range f.rows {
				if uint64(f.rows[i].PID) == pid {
					f.rows[i].Running, f.rows[i].Exited = false, true
					f.rows[i].Status = 137
				}
			}
			return 0
		},
		Random:  func(buf []byte) (int, error) { clear(buf); return len(buf), nil },
		Receipt: func(string, string) int64 { return 0 },
		Serial:  func(line string) { f.markers = append(f.markers, line) },
	}
}

func service(name, binary string, requires ...string) svcmanifest.Service {
	return svcmanifest.Service{Name: name, Argv: []string{binary},
		Requires: requires, Restart: svcmanifest.Policy{Restart: "never"}, Class: "boot", Enabled: true}
}

func manifest() svcmanifest.Manifest {
	return svcmanifest.Manifest{Version: 1, Services: []svcmanifest.Service{
		service("seat", "GOTABWM.ELF", "a-dep"),
		service("a-dep", "INITDEP.BIN", "z-pre"),
		service("z-pre", "INITPRE.BIN"),
	}}
}

func tick(t *testing.T, b *Boot, f *fakeBoot) {
	t.Helper()
	f.now += 1e9
	if err := b.Tick(); err != nil {
		t.Fatal(err)
	}
}

func TestPollReadinessAndDeterministicOrder(t *testing.T) {
	f := &fakeBoot{}
	b, err := NewBoot(manifest(), "GOTABWM.ELF", false, f.hooks())
	if err != nil {
		t.Fatal(err)
	}
	for i := 0; i < 3; i++ {
		tick(t, b, f)
		if len(f.launches) != i+1 {
			t.Fatalf("poll %d launches %v", i, f.launches)
		}
		if b.SeatReady() {
			t.Fatal("seat ready before subsequent poll")
		}
	}
	tick(t, b, f)
	if !b.SeatReady() || b.seated {
		t.Fatal("readiness does not establish registration")
	}
	b.Seated()
	b.Seated()
	if !reflect.DeepEqual(f.launches, []string{"INITPRE.BIN", "INITDEP.BIN", "GOTABWM.ELF"}) {
		t.Fatal(f.launches)
	}
	want := []string{"init: manifest ok n=3", "init: start name=z-pre order=1",
		"init: ready name=z-pre", "init: start name=a-dep order=2",
		"init: ready name=a-dep", "init: start name=seat order=3", "init: ready name=seat", "init: seated"}
	var markers []string
	for _, line := range f.markers {
		if strings.HasPrefix(line, "init:") {
			markers = append(markers, line)
		}
	}
	if !reflect.DeepEqual(markers, want) {
		t.Fatalf("markers %v", markers)
	}
}

func TestCompletedNeverOneShotSatisfiesDependency(t *testing.T) {
	f := &fakeBoot{}
	b, _ := NewBoot(manifest(), "GOTABWM.ELF", false, f.hooks())
	tick(t, b, f)
	f.rows[0].Running, f.rows[0].Exited = false, true
	tick(t, b, f)
	if len(f.launches) != 2 {
		t.Fatal(f.launches)
	}
}

func TestAdmissionRefusesBeforeAnyExec(t *testing.T) {
	for _, tc := range []struct {
		name  string
		edit  func(*svcmanifest.Manifest)
		login bool
	}{
		{"unknown-native", func(m *svcmanifest.Manifest) { m.Services[1].Argv[0] = "DAEMON.BIN" }, false},
		{"duplicate-shell", func(m *svcmanifest.Manifest) { m.Services[1].Argv[0] = "GOSH.ELF" }, false},
		{"missing-seat", func(m *svcmanifest.Manifest) { m.Services[0].Enabled = false }, false},
		{"cycle", func(m *svcmanifest.Manifest) { m.Services[2].Requires = []string{"seat"} }, false},
		{"disabled-required", func(m *svcmanifest.Manifest) { m.Services[2].Enabled = false }, false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			m, f := manifest(), &fakeBoot{}
			tc.edit(&m)
			if _, err := NewBoot(m, "GOTABWM.ELF", tc.login, f.hooks()); err == nil {
				t.Fatal("accepted")
			}
			if len(f.launches) != 0 {
				t.Fatal("partial activation")
			}
		})
	}
}

// M225a (#4109): ordinary Go services no longer collide with the old
// fixed eighteen-task cap. The reserved desktop budget admits the seat,
// a measured managed service, and a serial login shell together;
// the budget refusal is therefore tested with a real over-budget resource
// request below rather than with a fourth small Go runtime.
func TestAdmissionSerialLoginAndManagedGoService(t *testing.T) {
	daemon := svcmanifest.Service{Name: "httpd", Argv: []string{"GOHTTPD.ELF"},
		Restart: svcmanifest.Policy{Restart: "on-failure", BackoffBaseS: 2,
			BackoffCapS: 16, MaxRestarts: 32, Window: 300},
		Class: "boot", Enabled: true}
	m := svcmanifest.Manifest{Version: 1, Services: []svcmanifest.Service{
		service("seat", "GOTABWM.ELF"), daemon}}
	f := &fakeBoot{}
	b, err := NewBoot(m, "GOTABWM.ELF", false, f.hooks())
	if err != nil {
		t.Fatal(err)
	}
	tick(t, b, f)
	if !reflect.DeepEqual(f.launches, []string{"GOHTTPD.ELF", "GOTABWM.ELF"}) {
		t.Fatal(f.launches)
	}
	m.Services[1].Enabled = false
	if _, err := NewBoot(m, "GOTABWM.ELF", true, f.hooks()); err != nil {
		t.Fatal("disabled managed service must not consume the budget", err)
	}
	m.Services[1].Enabled = true
	if _, err := NewBoot(m, "GOTABWM.ELF", true, f.hooks()); err != nil {
		t.Fatal("seat + login shell + measured managed service must admit", err)
	}
}

func TestInitialFailureAndReverseCleanup(t *testing.T) {
	f := &fakeBoot{}
	b, _ := NewBoot(manifest(), "GOTABWM.ELF", false, f.hooks())
	for i := 0; i < 2; i++ {
		tick(t, b, f)
	}
	f.failExec = true
	if err := b.Tick(); err == nil || err.Error() != "unstartable" {
		t.Fatal(err)
	}
	if err := b.Stop(); err != nil {
		t.Fatal(err)
	}
	tick(t, b, f)
	if !b.Stopped() || !reflect.DeepEqual(f.kills, []uint64{2, 1}) {
		t.Fatal(f.kills)
	}
}

func TestPreSeatOnFailureRetryRetainsDependentAndHoldsSeat(t *testing.T) {
	m, f := manifest(), &fakeBoot{}
	m.Services[0].Requires = []string{"a-dep", "z-pre"}
	m.Services[2].Restart = svcmanifest.Policy{Restart: "on-failure", BackoffBaseS: 2,
		BackoffCapS: 8, MaxRestarts: 5, Window: 1000}
	hooks := f.hooks()
	var receipts []string
	hooks.Receipt = func(name, outcome string) int64 {
		receipts = append(receipts, name+" "+outcome)
		return 0
	}
	b, err := NewBoot(m, "GOTABWM.ELF", false, hooks)
	if err != nil {
		t.Fatal(err)
	}
	tick(t, b, f)
	tick(t, b, f)
	f.rows[0].Running, f.rows[0].Exited, f.rows[0].Status = false, true, 137
	tick(t, b, f)
	view, _ := b.services["z-pre"].child.Snapshot("z-pre")
	if view.State != supervise.Backoff || view.Starts != 1 || view.Restart != 1 ||
		view.DelayS != 2 || b.SeatReady() || b.seated {
		t.Fatal("retryable pre-seat failure", view)
	}
	if !reflect.DeepEqual(receipts, []string{"INITPRE.BIN restart=1/5 status=137 backoff_s=2"}) {
		t.Fatal(receipts)
	}
	tick(t, b, f) // still inside backoff
	if len(f.launches) != 2 || len(f.kills) != 0 || !f.rows[1].Running {
		t.Fatal("backoff stopped dependent or spawned early", f.launches, f.kills)
	}
	tick(t, b, f) // restart is not readiness in the same poll
	view, _ = b.services["z-pre"].child.Snapshot("z-pre")
	if view.Starts != 2 || view.Restart != 1 || view.Observed || len(f.launches) != 3 {
		t.Fatal("seat started before fresh prerequisite observation", view, f.launches)
	}
	tick(t, b, f)
	if !reflect.DeepEqual(f.launches, []string{"INITPRE.BIN", "INITDEP.BIN", "INITPRE.BIN", "GOTABWM.ELF"}) ||
		len(f.kills) != 0 || !f.rows[1].Running || b.SeatReady() {
		t.Fatal("dependent restarted or seat readiness inferred", f.launches, f.kills)
	}
	tick(t, b, f)
	b.Seated()
	if !b.seated {
		t.Fatal("recovered boot did not seat")
	}
	var markers []string
	for _, line := range f.markers {
		if strings.HasPrefix(line, "init:") {
			markers = append(markers, line)
		}
	}
	want := []string{"init: manifest ok n=3", "init: start name=z-pre order=1",
		"init: ready name=z-pre", "init: start name=a-dep order=2", "init: ready name=a-dep",
		"init: start name=z-pre order=1", "init: ready name=z-pre",
		"init: start name=seat order=3", "init: ready name=seat", "init: seated"}
	if !reflect.DeepEqual(markers, want) {
		t.Fatal("fresh readiness/order", markers)
	}
}

func TestPreSeatOnDemandAlwaysBackoffDoesNotAbortBoot(t *testing.T) {
	m := svcmanifest.Manifest{Version: 2, Services: []svcmanifest.Service{
		service("seat", "GOTABWM.ELF"),
		{Name: "hog", Argv: []string{"SVFIXMEM.ELF", "memhog"}, Requires: []string{"seat"},
			Restart: svcmanifest.Policy{Restart: "always", BackoffBaseS: 1,
				BackoffCapS: 1, MaxRestarts: 2, Window: 30},
			Class: "on-demand", Enabled: true, Mem: &svcmanifest.MemoryResource{Pages: 768}},
	}}
	f := &fakeBoot{}
	b, err := NewBoot(m, "GOTABWM.ELF", false, f.hooks())
	if err != nil {
		t.Fatal(err)
	}
	tick(t, b, f) // seat starts
	tick(t, b, f) // seat is observed ready; the enabled on-demand hog starts
	if len(f.rows) != 2 || !f.rows[1].Running {
		t.Fatal("on-demand hog did not start behind the seat", f.rows, f.launches)
	}
	f.rows[1].Running, f.rows[1].Exited, f.rows[1].Status = false, true, 140
	if err := b.Tick(); err != nil {
		t.Fatal("pre-seat on-demand backoff aborted boot", err)
	}
	view, _ := b.services["hog"].child.Snapshot("hog")
	if view.State != supervise.Backoff || view.Starts != 1 || view.Restart != 1 {
		t.Fatal("on-demand retry state", view)
	}
	if !f.rows[0].Running {
		t.Fatal("seat was stopped by on-demand backoff", f.rows)
	}
}

func TestInitialRestartingSpawnFailureRemainsUnstartable(t *testing.T) {
	for _, policy := range []string{"on-failure", "always"} {
		t.Run(policy, func(t *testing.T) {
			m, f := manifest(), &fakeBoot{}
			m.Services[0].Restart = svcmanifest.Policy{Restart: policy, BackoffBaseS: 2,
				BackoffCapS: 8, MaxRestarts: 5, Window: 1000}
			b, err := NewBoot(m, "GOTABWM.ELF", false, f.hooks())
			if err != nil {
				t.Fatal(err)
			}
			tick(t, b, f)
			tick(t, b, f)
			f.failExec = true
			if err := b.Tick(); err == nil || err.Error() != "unstartable" {
				t.Fatal(err)
			}
			view, _ := b.services["seat"].child.Snapshot("seat")
			if view.Starts != 0 || view.State != supervise.Backoff {
				t.Fatal(view)
			}
			if err := b.Stop(); err != nil {
				t.Fatal(err)
			}
			tick(t, b, f)
			if !b.Stopped() || !reflect.DeepEqual(f.kills, []uint64{2, 1}) {
				t.Fatal(f.kills)
			}
		})
	}
}

func TestPreSeatOnFailureExhaustionRemainsUnstartable(t *testing.T) {
	m, f := manifest(), &fakeBoot{}
	m.Services[0].Requires = []string{"a-dep", "z-pre"}
	m.Services[2].Restart = svcmanifest.Policy{Restart: "on-failure", BackoffBaseS: 1,
		BackoffCapS: 1, MaxRestarts: 1, Window: 10}
	b, err := NewBoot(m, "GOTABWM.ELF", false, f.hooks())
	if err != nil {
		t.Fatal(err)
	}
	tick(t, b, f)
	tick(t, b, f)
	f.rows[0].Running, f.rows[0].Exited, f.rows[0].Status = false, true, 137
	tick(t, b, f)
	tick(t, b, f)
	f.rows[2].Running, f.rows[2].Exited, f.rows[2].Status = false, true, 137
	if err := b.Tick(); err == nil || err.Error() != "unstartable" {
		t.Fatal(err)
	}
	view, _ := b.services["z-pre"].child.Snapshot("z-pre")
	if view.State != supervise.Failed || view.Starts != 2 || view.Restart != 1 || b.SeatReady() {
		t.Fatal("exhausted boot retried or seated", view)
	}
	if err := b.Stop(); err != nil {
		t.Fatal(err)
	}
	tick(t, b, f)
	if !b.Stopped() || !reflect.DeepEqual(f.kills, []uint64{2}) {
		t.Fatal(f.kills)
	}
}

func TestRetryWaitsForPrerequisiteWithoutStoppingDependent(t *testing.T) {
	m := manifest()
	for i := range m.Services {
		m.Services[i].Restart = svcmanifest.Policy{Restart: "on-failure", BackoffBaseS: 1, BackoffCapS: 1, MaxRestarts: 3, Window: 10}
	}
	f := &fakeBoot{}
	b, _ := NewBoot(m, "GOTABWM.ELF", false, f.hooks())
	for i := 0; i < 4; i++ {
		tick(t, b, f)
	}
	b.Seated()
	f.rows[0].Running, f.rows[0].Exited, f.rows[0].Status = false, true, 137
	tick(t, b, f)
	if len(f.kills) != 0 {
		t.Fatal("prerequisite death stopped a dependent")
	}
	f.rows[1].Running, f.rows[1].Exited, f.rows[1].Status = false, true, 137
	tick(t, b, f) // prerequisite retries; dependent schedules backoff
	before := len(f.launches)
	f.rows[len(f.rows)-1].Running = false // prerequisite has not been observed running
	tick(t, b, f)
	if len(f.launches) != before {
		t.Fatal("dependent restarted before prerequisite readiness")
	}
	f.rows[len(f.rows)-1].Running = true
	tick(t, b, f)
	view, _ := b.services["a-dep"].child.Snapshot("a-dep")
	if view.Starts != 2 || view.Restart != 1 {
		t.Fatal(view)
	}
}

// TestShippedManifestKeepsFlintdOptIn pins the shipped default posture:
// the FLINTD row exists with an ordinary argv and on-failure policy, is
// disabled, and the default seat boot admits it without starting it. M225a's
// measured cost table admits both shipped network services together.
func TestShippedManifestKeepsFlintdOptIn(t *testing.T) {
	body, err := os.ReadFile("SERVICES.JSON")
	if err != nil {
		t.Fatal(err)
	}
	if len(body) > svcmanifest.MaxBytes {
		t.Fatalf("shipped manifest is %d bytes (max %d)", len(body), svcmanifest.MaxBytes)
	}
	m, err := svcmanifest.Parse(body)
	if err != nil {
		t.Fatalf("shipped manifest: %v", err)
	}
	if err := svcmanifest.Validate(m); err != nil {
		t.Fatalf("shipped manifest validate: %v", err)
	}
	var flintd, httpd *svcmanifest.Service
	for i := range m.Services {
		switch m.Services[i].Name {
		case "flintd":
			flintd = &m.Services[i]
		case "httpd":
			httpd = &m.Services[i]
		}
	}
	if flintd == nil {
		t.Fatal("shipped manifest has no flintd row")
	}
	if flintd.Enabled {
		t.Fatal("flintd row must be disabled by default")
	}
	if flintd.Class != "on-demand" {
		t.Fatalf("flintd class = %q, want on-demand (live opt-in)", flintd.Class)
	}
	if len(flintd.Argv) < 2 || flintd.Argv[0] != "FLINTD.ELF" || flintd.Argv[1] != "--advertise=flint" {
		t.Fatalf("flintd argv = %v", flintd.Argv)
	}
	if flintd.Restart.Restart != "on-failure" || flintd.Restart.MaxRestarts == 0 ||
		flintd.Restart.BackoffBaseS == 0 || flintd.Restart.BackoffCapS < flintd.Restart.BackoffBaseS {
		t.Fatalf("flintd restart policy = %+v", flintd.Restart)
	}
	// The default boot (seat only) admits and starts nothing else.
	plan, _, seat, err := admit(m, "GOTABWM.ELF", false, true)
	if err != nil || seat != "seat" {
		t.Fatalf("default admit: seat=%q err=%v", seat, err)
	}
	if !reflect.DeepEqual(plan.Order, []string{"seat"}) {
		t.Fatalf("default boot plan = %v, want seat only", plan.Order)
	}
	// Explicit opt-in: one added ELF beside the seat fits the measured budget.
	opted := manifest()
	opted.Version = 1
	opted.Services = nil
	for _, s := range m.Services {
		if s.Name == "flintd" {
			s.Enabled = true
		}
		opted.Services = append(opted.Services, s)
	}
	if _, _, _, err := admit(opted, "GOTABWM.ELF", false, true); err != nil {
		t.Fatalf("opt-in admit: %v", err)
	}
	// The two shipped network services fit the measured budget together.
	// Pin the numbers behind that outcome, not just the absence of a refusal:
	// tasks 10 fixed + 4 seat + 4 httpd + 4 flintd = 22 of the 28 post-desktop9
	// task budget; memory and page-table use also remain inside their lanes.
	httpCost, _ := measuredServiceCost("GOHTTPD.ELF")
	flintCost, _ := measuredServiceCost("FLINTD.ELF")
	seatCost := defaultGoCost()
	used := admissionCost{tasks: 10 + seatCost.tasks + httpCost.tasks + flintCost.tasks,
		memoryPages: startupGoCost().memoryPages + defaultGoCost().memoryPages + seatCost.memoryPages + httpCost.memoryPages + flintCost.memoryPages,
		tablePages:  kernelTablePages + startupGoCost().tablePages + defaultGoCost().tablePages + seatCost.tablePages + httpCost.tablePages + flintCost.tablePages}
	if used != (admissionCost{tasks: 22, memoryPages: 6808, tablePages: 199}) {
		t.Fatalf("both-services measured use = %+v", used)
	}
	limit := admissionLimit()
	if limit.tasks != 28 || limit.memoryPages != 108105 || limit.tablePages != 224 {
		t.Fatalf("post-desktop9 limits = %+v", limit)
	}
	if httpd == nil {
		t.Fatal("shipped manifest lost the httpd row")
	}
	both := manifest()
	both.Version = 1
	both.Services = nil
	for _, s := range m.Services {
		if s.Name == "httpd" || s.Name == "flintd" {
			s.Enabled = true
		}
		both.Services = append(both.Services, s)
	}
	if _, _, _, err := admit(both, "GOTABWM.ELF", false, true); err != nil {
		t.Fatalf("both shipped network services must admit with measured costs: %v", err)
	}
}

func testELF64Sparse3() []byte {
	const phoff = 64
	body := make([]byte, 8192)
	copy(body[0:4], []byte{0x7f, 'E', 'L', 'F'})
	body[4], body[5], body[6] = 2, 1, 1
	binary.LittleEndian.PutUint16(body[16:], 2)
	binary.LittleEndian.PutUint16(body[18:], 0xb7)
	binary.LittleEndian.PutUint32(body[20:], 1)
	binary.LittleEndian.PutUint64(body[24:], 0x1000)
	binary.LittleEndian.PutUint64(body[32:], phoff)
	binary.LittleEndian.PutUint16(body[52:], 64)
	binary.LittleEndian.PutUint16(body[54:], 56)
	binary.LittleEndian.PutUint16(body[56:], 3)
	segments := []struct {
		vaddr uint64
		flags uint32
	}{
		{0x1000, 5},
		{0x4000000, 4},
		{0xf000000, 6},
	}
	for i, seg := range segments {
		rec := phoff + i*56
		binary.LittleEndian.PutUint32(body[rec:], 1)
		binary.LittleEndian.PutUint32(body[rec+4:], seg.flags)
		binary.LittleEndian.PutUint64(body[rec+8:], uint64(4096+i))
		binary.LittleEndian.PutUint64(body[rec+16:], seg.vaddr)
		binary.LittleEndian.PutUint64(body[rec+32:], 1)
		binary.LittleEndian.PutUint64(body[rec+40:], 4096)
	}
	return body
}

func testELF64Dynamic() []byte {
	const phoff = 64
	body := make([]byte, 8192)
	copy(body[0:4], []byte{0x7f, 'E', 'L', 'F'})
	body[4], body[5], body[6] = 2, 1, 1
	binary.LittleEndian.PutUint16(body[16:], 2)
	binary.LittleEndian.PutUint16(body[18:], 0xb7)
	binary.LittleEndian.PutUint32(body[20:], 1)
	binary.LittleEndian.PutUint64(body[24:], 0x400000)
	binary.LittleEndian.PutUint64(body[32:], phoff)
	binary.LittleEndian.PutUint16(body[52:], 64)
	binary.LittleEndian.PutUint16(body[54:], 56)
	binary.LittleEndian.PutUint16(body[56:], 2)
	binary.LittleEndian.PutUint32(body[phoff:], 3)
	binary.LittleEndian.PutUint64(body[phoff+8:], 2048)
	binary.LittleEndian.PutUint64(body[phoff+32:], 6)
	copy(body[2048:], "LD.SO\x00")
	rec := phoff + 56
	binary.LittleEndian.PutUint32(body[rec:], 1)
	binary.LittleEndian.PutUint32(body[rec+4:], 5)
	binary.LittleEndian.PutUint64(body[rec+8:], 4096)
	binary.LittleEndian.PutUint64(body[rec+16:], 0x400000)
	binary.LittleEndian.PutUint64(body[rec+32:], 4096)
	binary.LittleEndian.PutUint64(body[rec+40:], 4096)
	return body
}

func TestAdmissionELFImageMeasurementShapes(t *testing.T) {
	installAdmissionELFFiles(t, map[string][]byte{
		"MINIMAL.ELF": testMinimalELF(),
		"SPARSE.ELF":  testELF64Sparse3(),
		"INVALID.ELF": []byte("not an elf"),
		"DYNAMIC.ELF": testELF64Dynamic(),
		"LD.SO":       testELF64RX(0x800000, 4096, 4096),
	})
	minimal := measureAdmissionELFImage("MINIMAL.ELF", 1)
	if minimal.memoryPages != 2 || minimal.tableSlots != 1 {
		t.Fatalf("minimal image = %+v, want 2 memory pages and 1 table slot", minimal)
	}
	sparse := measureAdmissionELFImage("SPARSE.ELF", 1)
	if sparse.memoryPages != 4 || sparse.tableSlots != 3 {
		t.Fatalf("sparse image = %+v, want 4 memory pages and 3 table slots", sparse)
	}
	dynamic := measureAdmissionELFImage("DYNAMIC.ELF", 1)
	if dynamic.memoryPages != 130 || dynamic.tableSlots != 3 {
		t.Fatalf("dynamic image = %+v, want 130 memory pages and 3 table slots", dynamic)
	}
	invalid := measureAdmissionELFImage("INVALID.ELF", 1)
	if invalid.memoryPages < 32000 || invalid.tableSlots != 128 {
		t.Fatalf("unmeasurable image fallback = %+v", invalid)
	}
}

func TestAdmissionMemoryCeilingChargesOnlyEagerImagePages(t *testing.T) {
	installAdmissionELFFiles(t, map[string][]byte{
		"BSS.ELF": testELF64RX(0x1000, 4096, 31*1024*1024),
	})
	image := measureAdmissionELFImage("BSS.ELF", 1)
	if image.memoryPages != 7937 || image.eagerPages != 2 ||
		image.tableSlots != 16 || image.initialTableSlots != 2 {
		t.Fatalf("bss image geometry = %+v", image)
	}
	uncapped := serviceCost(service("bss", "BSS.ELF"))
	cappedService := service("bss", "BSS.ELF")
	cappedService.Mem = &svcmanifest.MemoryResource{Pages: 768}
	capped := serviceCost(cappedService)
	if uncapped.memoryPages <= capped.memoryPages {
		t.Fatalf("ceiling did not replace demand-tail pricing: uncapped %+v capped %+v", uncapped, capped)
	}
	wantCapped := defaultGoCost()
	wantCapped.memoryPages += 2 + 768
	wantCapped.tablePages += 2 + declaredTablePages(768)
	if capped != wantCapped {
		t.Fatalf("capped bss cost = %+v, want %+v", capped, wantCapped)
	}
}

func TestAdmissionMeasuresLegalLargeELFImage(t *testing.T) {
	installAdmissionELFFiles(t, map[string][]byte{
		"LARGE.ELF": testELF64RX(0x1000, 31*1024*1024, 31*1024*1024),
	})
	cost := serviceCost(service("large", "LARGE.ELF"))
	baseline := defaultGoCost()
	if cost.memoryPages < baseline.memoryPages+7935 {
		t.Fatalf("large unmeasured ELF memory price = %+v, baseline %+v", cost, baseline)
	}
	if cost.tablePages < baseline.tablePages+15 {
		t.Fatalf("large unmeasured ELF table price = %+v, baseline %+v", cost, baseline)
	}
}

func TestMeasuredServiceCosts(t *testing.T) {
	for _, tc := range []struct {
		binary string
		want   admissionCost
	}{
		{"GOHTTPD.ELF", admissionCost{tasks: 4, memoryPages: 899, tablePages: 31}},
		{"FLINTD.ELF", admissionCost{tasks: 4, memoryPages: 1139, tablePages: 32}},
	} {
		got, ok := measuredServiceCost(tc.binary)
		if !ok || got != tc.want {
			t.Fatalf("%s cost = %+v, %v; want %+v", tc.binary, got, ok, tc.want)
		}
	}
}

func TestAdmissionUnpricedNativeRefusesWithNumbers(t *testing.T) {
	m := manifest()
	m.Services[1].Argv[0] = "DAEMON.BIN"
	_, _, _, err := admit(m, "GOTABWM.ELF", false, true)
	want := "task-budget tasks used=14 needed=64 available=14"
	if err == nil || err.Error() != want {
		t.Fatalf("unpriced native refusal = %v, want %q", err, want)
	}
}

func TestAdmissionOverBudgetRefusesWithNumbers(t *testing.T) {
	hog := service("hog", "HEAPFIX.ELF")
	hog.Mem = &svcmanifest.MemoryResource{Pages: 130000}
	m := svcmanifest.Manifest{Version: 2, Services: []svcmanifest.Service{
		service("seat", "GOTABWM.ELF"), hog}}
	_, _, _, err := admit(m, "GOTABWM.ELF", false, true)
	want := "task-budget memory-pages used=4772 needed=131856 available=103333"
	if err == nil || err.Error() != want {
		t.Fatalf("over-budget refusal = %v, want %q", err, want)
	}
}

func TestAdmissionSeatMemoryCeilingRefusesBeforeExec(t *testing.T) {
	seat := service("seat", "GOTABWM.ELF")
	seat.Mem = &svcmanifest.MemoryResource{Pages: 130000}
	m := svcmanifest.Manifest{Version: 2, Services: []svcmanifest.Service{seat}}
	f := &fakeBoot{}
	_, err := NewBoot(m, "GOTABWM.ELF", false, f.hooks())
	want := "task-budget memory-pages used=3164 needed=131856 available=104941"
	if err == nil || err.Error() != want {
		t.Fatalf("seat ceiling refusal = %v, want %q", err, want)
	}
	if len(f.launches) != 0 {
		t.Fatal("over-budget seat partially activated", f.launches)
	}
}

func TestAdmissionShellAliasAndMeasuredImageCase(t *testing.T) {
	m := manifest()
	m.Services[1].Argv[0] = "gosh.ELF"
	f := &fakeBoot{}
	_, err := NewBoot(m, "GOTABWM.ELF", false, f.hooks())
	want := "task-budget tasks used=14 needed=64 available=14"
	if err == nil || err.Error() != want {
		t.Fatalf("gosh.ELF refusal = %v, want %q", err, want)
	}
	if len(f.launches) != 0 {
		t.Fatal("case-aliased shell partially activated", f.launches)
	}
	cost, ok := measuredServiceCost("gohttpd.ELF")
	if !ok || cost != (admissionCost{tasks: 4, memoryPages: 899, tablePages: 31}) {
		t.Fatalf("case-aliased measured cost = %+v, %v", cost, ok)
	}
}

func TestAdmissionUnavailableMachineMemoryRefuses(t *testing.T) {
	installAdmissionMemoryUnavailable(t)
	f := &fakeBoot{}
	_, err := NewBoot(manifest(), "GOTABWM.ELF", false, f.hooks())
	want := "task-budget memory-pages used=3164 needed=1608 available=0"
	if err == nil || err.Error() != want {
		t.Fatalf("unknown-memory refusal = %v, want %q", err, want)
	}
	if len(f.launches) != 0 {
		t.Fatal("unknown-capacity boot partially activated", f.launches)
	}
}

func TestAdmissionSmallGuestMemoryBoundary(t *testing.T) {
	daemon := service("httpd", "GOHTTPD.ELF")
	daemon.Class = "on-demand"
	daemon.Mem = &svcmanifest.MemoryResource{Pages: 11000}
	m := svcmanifest.Manifest{Version: 2, Services: []svcmanifest.Service{
		service("seat", "GOTABWM.ELF"), daemon}}

	// The review reproduction: the 128 MiB pooled denominator is 32,447.
	installAdmissionMemory(t, 32447)
	_, _, _, err := admit(m, "GOTABWM.ELF", false, true)
	want := "task-budget memory-pages used=4772 needed=11913 available=5029"
	if err == nil || err.Error() != want {
		t.Fatalf("128 MiB refusal = %v, want %q", err, want)
	}
}

func TestAdmissionExactMemoryBoundary(t *testing.T) {
	daemon := service("httpd", "GOHTTPD.ELF")
	daemon.Class = "on-demand"
	daemon.Mem = &svcmanifest.MemoryResource{Pages: 11000}
	m := svcmanifest.Manifest{Version: 2, Services: []svcmanifest.Service{
		service("seat", "GOTABWM.ELF"), daemon}}

	installAdmissionMemory(t, 39331)
	if _, _, _, err := admit(m, "GOTABWM.ELF", false, true); err != nil {
		t.Fatalf("exact-fit boundary refused: %v", err)
	}

	installAdmissionMemory(t, 39330)
	_, _, _, err := admit(m, "GOTABWM.ELF", false, true)
	want := "task-budget memory-pages used=4772 needed=11913 available=11912"
	if err == nil || err.Error() != want {
		t.Fatalf("one-page-under refusal = %v, want %q", err, want)
	}
}

func TestDeclaredMemoryPagesIncludesOwnershipOverflow(t *testing.T) {
	for _, tc := range []struct {
		pages uint64
		want  uint64
	}{
		{4096, 4096},
		{4097, 4098},
		{130000, 130248},
	} {
		if got := declaredMemoryPages(tc.pages); got != tc.want {
			t.Fatalf("declaredMemoryPages(%d) = %d, want %d", tc.pages, got, tc.want)
		}
	}
}

func TestDeclaredTablePagesBoundsSparseDemandPlacement(t *testing.T) {
	// The review probe touched 384 pages at a 2 MiB stride and materialized
	// 384 fresh leaf tables while admission charged one. The repaired price is
	// the kernel-enforced placement budget: one packed leaf plus the sixteen-table
	// fragmentation margin. Sparse placement beyond that budget now refuses at
	// runtime, so seventeen is the whole chargeable envelope — not a contiguous-shape
	// assumption and not the 384-table sparse worst case.
	if got := declaredTablePages(384); got != 17 {
		t.Fatalf("sparse-bounded mem.pages=384 tables = %d, want 17", got)
	}
	for _, tc := range []struct {
		pages uint64
		want  uint64
	}{
		{1, 17},
		{768, 18},
		{4096, 24},
		{262144, admissionTableCapacity},
	} {
		if got := declaredTablePages(tc.pages); got != tc.want {
			t.Fatalf("declaredTablePages(%d) = %d, want %d", tc.pages, got, tc.want)
		}
	}
}

func TestDeclaredTablePagesDoesNotChargeSparseWorstCaseToContiguousGrowth(t *testing.T) {
	// Contiguous demand placement needs only one fresh leaf per 512 pages.
	// Admission carries only the fixed sixteen-page placement margin above that
	// envelope; it must not charge the one-table-per-data-page sparse worst
	// case to a contiguous Go heap.
	for _, pages := range []uint64{384, 512, 768, 4096} {
		packed := ceilDiv(pages, pagesPerLeafTable)
		got := declaredTablePages(pages)
		if got != packed+demandTablePlacementMargin {
			t.Fatalf("declaredTablePages(%d) = %d, want packed %d + margin %d", pages, got, packed, demandTablePlacementMargin)
		}
		if got >= pages {
			t.Fatalf("declaredTablePages(%d) = %d, regressed to sparse one-table-per-page pricing", pages, got)
		}
	}
}

func TestAdmissionPageTableGrowthBoundary(t *testing.T) {
	manifestWithPages := func(pages uint64) svcmanifest.Manifest {
		hog := service("hog", "HEAPFIX.ELF")
		hog.Class = "on-demand"
		hog.Mem = &svcmanifest.MemoryResource{Pages: pages}
		return svcmanifest.Manifest{Version: 2, Services: []svcmanifest.Service{
			service("seat", "GOTABWM.ELF"), hog}}
	}
	if _, _, _, err := admit(manifestWithPages(19456), "GOTABWM.ELF", false, true); err != nil {
		t.Fatalf("38-packed-leaf declaration refused: %v", err)
	}
	_, _, _, err := admit(manifestWithPages(19457), "GOTABWM.ELF", false, true)
	want := "task-budget table-pages used=137 needed=88 available=87"
	if err == nil || err.Error() != want {
		t.Fatalf("39-packed-leaf refusal = %v, want %q", err, want)
	}
}

func TestResourceFieldsReachSupervisor(t *testing.T) {
	bf := &fakeBoot{}
	var capturePath string
	var captureArgs []string
	hooks := bf.hooks()
	var captureResources supervise.ResourceCeilings
	hooks.CaptureExec = func(binary, path string, resources supervise.ResourceCeilings, args ...string) (int64, error) {
		capturePath = path
		captureResources = resources
		captureArgs = append([]string(nil), args...)
		pid := int64(len(bf.rows) + 1)
		bf.rows = append(bf.rows, supervise.Process{PID: pid, Running: true})
		return pid, nil
	}
	hooks.OutputTail = func(string, string, int64, uint64) {}
	m := svcmanifest.Manifest{Version: 2, Services: []svcmanifest.Service{
		service("seat", "GOTABWM.ELF"),
		{Name: "leak", Argv: []string{"HEAPFIX.ELF", "leak"}, Class: "boot", Enabled: true,
			Restart: svcmanifest.Policy{Restart: "on-failure", BackoffBaseS: 1, BackoffCapS: 1, MaxRestarts: 1, Window: 10},
			Mem:     &svcmanifest.MemoryResource{Pages: 384}, CPU: &svcmanifest.CPUResource{Ticks: 900},
			Log: &svcmanifest.LogResource{Bytes: 512}},
	}}
	b, err := NewBoot(m, "GOTABWM.ELF", false, hooks)
	if err != nil {
		t.Fatal(err)
	}
	tick(t, b, bf)
	tick(t, b, bf)
	if capturePath != supervise.CapturePath("leak") {
		t.Fatalf("capture path = %q", capturePath)
	}
	if len(captureArgs) != 1 || captureArgs[0] != "leak" {
		t.Fatalf("capture args = %v", captureArgs)
	}
	if captureResources != (supervise.ResourceCeilings{MemPages: 384, CPUTicks: 900}) {
		t.Fatalf("mapped resources = %+v", captureResources)
	}
}
