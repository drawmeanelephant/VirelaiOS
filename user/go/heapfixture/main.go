package main

import (
	"runtime"
	"strings"
	"time"

	"virelai/heap"
	"virelai/supervise"
	"virelai/vi"
)

const blockBytes = 512 * 1024
const iterations = 8

var retained [][]byte
var checksum byte

//go:noinline
func allocate(leak bool, iteration int) {
	block := make([]byte, blockBytes)
	for i := range block {
		block[i] = byte(i + iteration)
	}
	checksum ^= block[iteration]
	if leak {
		retained = append(retained, block)
	}
	runtime.KeepAlive(block)
}

func main() {
	args := vi.Args()
	if (len(args) != 2 && len(args) != 3) || (args[1] != "leak" && args[1] != "clean") {
		vi.ConsoleLine("heapfixture: usage leak|clean")
		vi.Exit(1)
	}
	// ADR 0042 schema v2: sys_setrlimit is self-only, so supervise delivers
	// the manifest ceilings as its typed final argv slot and the service arms
	// them before touching the workload heap.
	resourceMode := len(args) == 3
	if resourceMode {
		mem, cpu, ok := supervise.ParseLimitArgument(args[2])
		if !ok {
			vi.ConsoleLine("heapfixture: bad resource contract")
			vi.Exit(1)
		}
		if mem != 0 && vi.Setrlimit(vi.ResourceMemoryPages, mem) < 0 {
			vi.ConsoleLine("heapfixture: memory limit refused")
			vi.Exit(1)
		}
		if cpu != 0 && vi.Setrlimit(vi.ResourceCPUTicks, cpu) < 0 {
			vi.ConsoleLine("heapfixture: cpu limit refused")
			vi.Exit(1)
		}
		vi.ConsoleLine("heapfixture: limits armed")
	}
	publisher, err := heap.NewPublisher("HEAPFIX.ELF")
	if err != nil {
		vi.ConsoleLine(err.Error())
		vi.Exit(1)
	}
	// The FIRST guest job proves forced GC + ReadMemStats before the workload.
	if _, err := publisher.Capture(); err != nil {
		vi.ConsoleLine(err.Error())
		vi.Exit(1)
	}
	vi.ConsoleLine("heapfixture: ready mode=" + args[1])
	if resourceMode {
		// Resource-contract mode also proves the bounded output tail. This
		// deterministic line is larger than the 512-byte gate cap and is the
		// last output before the fatal allocation workload, so the durable
		// tail must contain the end while dropping the start.
		vi.ConsoleLine("heapfixture: fill-start " + strings.Repeat("x", 600) + " fill-end")
	}
	for i := 0; i < iterations; i++ {
		allocate(args[1] == "leak", i)
		time.Sleep(2 * time.Second)
		if !resourceMode {
			if _, err := publisher.Capture(); err != nil {
				vi.ConsoleLine(err.Error())
				vi.Exit(1)
			}
		}
	}
	vi.ConsoleLine("heapfixture: complete mode=" + args[1])
	// Keep the target live while the viewer takes its final snapshot.
	time.Sleep(60 * time.Second)
	runtime.KeepAlive(retained)
}
