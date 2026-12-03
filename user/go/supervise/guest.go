package supervise

import (
	"errors"

	"virelai/vi"
)

// GuestHooks uses the existing vi ABI, including WriteCrashReceipt unchanged.
// There is no sys_wait, death notification, or dependency/manifest import.
func GuestHooks() Hooks {
	return Hooks{
		Now: vi.Nanos, Kill: vi.Kill, Random: vi.Random,
		Exec: func(binary string, resources ResourceCeilings, args ...string) (int64, error) {
			return vi.ExecWithSpawnControls(binary, vi.InheritStreams, spawnOverrides(resources), args...)
		},
		Receipt: vi.WriteCrashReceipt, Serial: vi.ConsoleLine,
		CaptureExec: captureExec, OutputTail: outputTail,
		Table: func() ([]Process, error) {
			var rows [64]vi.ProcRow
			n, rc := vi.Procs(rows[:])
			if rc < 0 {
				return nil, errors.New("supervise: process table unavailable")
			}
			out := make([]Process, n)
			for i := range out {
				out[i] = Process{PID: int64(rows[i].PID),
					Running: rows[i].State == vi.ProcRunning,
					Exited:  rows[i].State == vi.ProcExited, Status: int64(rows[i].ExitStatus)}
			}
			return out, nil
		},
	}
}

func spawnOverrides(ceilings ResourceCeilings) vi.ExecResourceOverrides {
	var overrides vi.ExecResourceOverrides
	if ceilings.MemPages != 0 {
		overrides.ArmMemory = true
		overrides.MemPages = ceilings.MemPages
	}
	if ceilings.CPUTicks != 0 {
		overrides.ArmCPU = true
		overrides.CPUTicks = ceilings.CPUTicks
	}
	return overrides
}

// captureExec redirects the child's stdout (stream 1) into the transient
// service spool. The Go runtime's fatal/pre-crash writes also use stream 1 in
// this fork, so this captures the operational bytes that matter for a crash
// tail. A successful exec consumes the parent's handle; on refusal the parent
// closes it here.
func captureExec(binary, capturePath string, resources ResourceCeilings, args ...string) (int64, error) {
	// Recreate the transient spool as an append-only stream: a capture is by
	// nature append-only (the M81e2 publish guard's append exemption), and the
	// durable tail is separately republished with WriteFileSafe after the
	// child exits. A delete failure is fatal here — reusing a prior
	// incarnation's scratch would contaminate this tail.
	if rc := vi.FileDelete(capturePath); rc < 0 && rc != vi.ErrFileNotFound {
		return 0, errors.New("supervise: capture reset")
	}
	// INIT exists in the boot flow that owns this path, but create it here so
	// the supervise package's capture contract does not depend on caller order.
	if dh, rc := vi.FileOpen("/host/INIT", vi.ModeWrite|vi.ModeCreate|vi.ModeDir); rc >= 0 {
		vi.FileClose(uint32(dh))
	}
	h, rc := vi.FileOpen(capturePath, vi.ModeWrite|vi.ModeCreate|vi.ModeAppend)
	if rc < 0 {
		return 0, errors.New("supervise: capture open")
	}
	streams := vi.InheritStreams
	streams[1] = uint64(h)
	pid, err := vi.ExecWithSpawnControls(binary, streams, spawnOverrides(resources), args...)
	if err != nil {
		vi.FileClose(uint32(h))
		return 0, err
	}
	return pid, nil
}

func readTail(path string, max uint64) ([]byte, int64) {
	h, rc := vi.FileOpen(path, vi.ModeRead)
	if rc < 0 {
		return nil, rc
	}
	defer vi.FileClose(uint32(h))
	tail := make([]byte, 0, max)
	buf := make([]byte, 4096)
	for {
		n, rr := vi.FileRead(uint32(h), buf)
		if rr < 0 {
			return nil, rr
		}
		if n == 0 {
			return tail, 0
		}
		tail = append(tail, buf[:n]...)
		if uint64(len(tail)) > max {
			copy(tail, tail[len(tail)-int(max):])
			tail = tail[:int(max)]
		}
	}
}

// outputTail publishes exactly the retained output bytes — no header — so the
// manifest byte bound is the whole durable artifact's bound. Publication is
// crash-safe. A failure is reported on serial but intentionally does not feed
// back into service failure or restart accounting.
func outputTail(serviceName, binary string, status int64, logBytes uint64) {
	if logBytes == 0 || logBytes > MaxLogBytes {
		return
	}
	rawPath := CapturePath(serviceName)
	tail, rc := readTail(rawPath, logBytes)
	if rc < 0 {
		vi.ConsoleLine("svc: logtail-failed name=" + serviceName)
		return
	}
	// APPLOG may not exist on a first boot before any receipt/log producer.
	if dh, rc := vi.FileOpen(vi.AppLogDir, vi.ModeWrite|vi.ModeCreate|vi.ModeDir); rc >= 0 {
		vi.FileClose(uint32(dh))
	}
	if rc := vi.WriteFileSafe(OutputTailPath(binary), tail); rc < 0 {
		vi.ConsoleLine("svc: logtail-failed name=" + serviceName)
		return
	}
	if rc := vi.FileDelete(rawPath); rc < 0 && rc != vi.ErrFileNotFound {
		vi.ConsoleLine("svc: logtail-cleanup-failed name=" + serviceName)
	}
}
