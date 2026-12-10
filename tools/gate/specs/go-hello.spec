# go-hello.spec -- issue #1163, GOOS=virelai phase 0a: the gc Go runtime
# runs on VirelaiOS. Runs 01-03 (M70c-K, #1504): svc #0 console + sbrk heap +
# GC; a >9 MiB image STREAMED into its mapped pages; the two refusals by name.
# Run 04 (M70c, #1455): the guest reads that same 9.5 MiB from the share
# end to end at the ABI's 32 KiB read cap (2048 B before card #3035) —
# bytes, call count and FNV hash asserted against the file on macOS, the
# rate reported (ADR 0035 measures it).
# Run 05 (M70c-S1L, #1540): the std fixture — a Go program whose file I/O goes
# through `os`/`fmt` (the #1525 port) instead of the guest SDK — RUNS. Its own
# output is held to the file on macOS: the whole 9.5 MiB image read through
# os.File and hashed, os.Mkdir/WriteFile/ReadDir/Stat/Remove exercised in a
# directory the fixture creates (so the entry counts are exact), and the
# removes checked from the host's copy of the share afterwards. The aperture
# that used to refuse this image is fixed in the runtime's break base, and the
# run also pins the two port bugs it caught (ADR 0035 amendment 4).
# Runs 06-08 (M70c-S1T, #1543): the guest's OWN cmd/compile and cmd/link build
# tools/go/hello.go in the guest (object -> ELF), and the ELF the guest linked
# runs and prints the pinned lines. The in-guest memory samples (run 06/07) are
# the ADR 0035 D6 figure: reported, not asserted, because a footprint is a
# property of the machine.
# Runs 11-12 (M72a, #1579; redefined M171a, card #3032): the loader's TWO
# bounds, on one real Go image — a `gobig.go`-shaped file plus 40 MiB of
# `.noptrbss` (the shape `crypto/internal/fips140/drbg`'s 32 MiB
# `entropy.ScratchBuffer` gives every Charm-sized binary). That image once
# refused as `segment_too_large`, because the single acceptance bound
# charged MAPPED bytes: zero-initialized bytes cost no file bytes, so an
# image the file could not even hold was refused for being big on disk.
# Run 11 pins the fix — the 9.1 MiB file maps 48 MiB and EXECS, reading
# both ends of its 40 MiB tail back — and, since M171a, holds the guest's
# `mappedpages=` (VIRTUAL span) to the image's own headers while
# `datapages=` (RESIDENT at exec) stays within the file-backed count plus
# the argv headroom page: the tail is demand-zero, not eagerly resident.
# Run 12 pins that the bound MOVED rather than disappeared: the same bytes
# with `p_memsz` rewritten to 1 GiB are still refused, by a message that
# names the mapped-memory bound and never says "staging buffer" (the lie
# the old fall-through told about this exact shape).
# HOST PREREQUISITE, in addition to the list below:
# `.build/go/GOLOADBSS.ELF` (`just go-toolchain` builds it).
# Runs 09-10 (M69e, #1532): the DAILY LOOP, and the only boots here where a
# compiler runs because of the guest's own action. Run 09 has the guest author
# a Go source on /host with the monitor's `write` verb; the Mac compiles THAT
# file between the two boots (a python hook on run 09, so the compile sits
# after the edit and before the run); run 10 executes the image the Mac built
# from the guest's own bytes. The guest never sees a compiler - both runs
# assert the host's own receipt line absent from their serial.
# Run 13 (#2354): GOBIGREAD.ELF reads GOBIG.ELF through os.ReadFile — the
# growing-buffer shape that lands a read chunk ACROSS the armed
# region boundary where the Go runtime's sbrk chain grows the heap
# (observed live: `read /host/GPKG_runtime.a: bad address` ~4.4 MiB into a
# 12 MiB archive on the pure cv channel, live-godiff-loop run 06). Every
# other big-read fixture uses a fixed 2-4 KiB buffer that never straddles.
# The bytes are held to the file on macOS (FNV-1a-64), and a deep+mid
# ReadAt pair proves the port's shadow pull after the sequential pass.
# HOST PREREQUISITE: `.build/go/{GOHELLO,GOBIG,GOREAD,GOSYSCALL,GOBIGREAD}.ELF`
# must exist first via `bash tools/go/build-go.sh tools/go/hello.go
# tools/go/gobig.go tools/go/goread.go tools/go/gosyscall.go
# tools/go/gobigread.go` (fork prerequisites in
# tools/go/README.md); runs 06-08 additionally need `bash tools/go/build-gotool.sh`
# (the GOOS=virelai toolchain images) and `bash tools/go/stage-selfhost.sh`
# (the import config + package archives the guest's linker resolves against).
# Runs 09-10 need only that same fork toolchain: the harness compiles in the
# gate, and refuses (before any boot) when `$GO_FORK_DIR/bin/go` is missing.
# exec-order: assert-proven — a run cannot go green without the program's own output. See tools/gate/SPEC.md.

vgate_name go-hello "issue #1163 GOOS=virelai phase 0a: gc Go runtime first target on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

# Issue #1163 A2 review follow-up: the run waits on the PROGRAM's own
# final line (below) — the old `echo go-hello-done` raced the VM shutdown
# against the exec'd process's first scheduling (observed live once on
# go-args), a flaky FAIL by construction.
vgate_file script.txt <<'EOF'
exec GOHELLO.ELF
EOF

vgate_file script2.txt <<'EOF'
exec GOBIG.ELF
EOF

vgate_file script3.txt <<'EOF'
exec XL.ELF
exec TRUNC.ELF
EOF

# M70c (#1455) run 04: GOREAD.ELF reads GOBIG.ELF back out of the share, end
# to end, at the guest SDK's own chunk size (vsys.MaxFileIOBytes = the kernel's
# 32 KiB per-call read cap since card #3035, 2048 B before). It hashes every
# byte as it arrives and prints
# what that cost; the host recomputes the hash and the call arithmetic over the
# file it staged. Nothing here is timing-dependent — the rate is reported, not
# asserted.
vgate_file script4.txt <<'EOF'
exec GOREAD.ELF /host/GOBIG.ELF
EOF

# M70c-S1L (issue #1540) run 05: the same image, read through the STANDARD
# LIBRARY instead of the guest SDK — os.File/os.ReadDir/os.WriteFile/os.Remove
# over the #1525 syscall+os port, printed with fmt into os.Stdout.
vgate_file script5.txt <<'EOF'
exec GOSYSCALL.ELF
EOF

# #2354 run 13: the straddle reproducer — os.ReadFile's growing destination
# plus a deep ReadAt pull, against the same 9.5 MiB image run 04 hashes.
vgate_file script17.txt <<'EOF'
exec GOBIGREAD.ELF /host/GOBIG.ELF
EOF

vgate_setup_python_archive tools/gate/spec-support/go-hello.pyar setup-01

vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-expect 'virelai-go OK' --timeout 120

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'exec: loaded GOHELLO.ELF'
vgate_assert 01 serial-contains 'hello from virelai'
vgate_assert 01 serial-contains 'heap: wrote 1048576 bytes'
vgate_assert 01 serial-contains 'gc: cycle completed'
vgate_assert 01 serial-contains 'virelai-go OK'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'

# M70c-K (issue #1504) run 02: GOBIG.ELF is a real GOOS=virelai Go image of
# 9.5 MiB whose LAST segment carries 8.0 MiB of initialized data, so the old
# loader refused it outright (`image too large`) — a staged load would have had
# to hold the whole file in a 2 MiB array. The banner the program prints is
# read back at runtime from 1, 4 and 8 MiB into that payload: it is 'A B C E D'
# only if every streamed page arrived, and zeros or a fault otherwise.
vgate_run 02 -- --script '$RUN_DIR/script2.txt' --script-expect 'virelai-go big OK' --timeout 180

vgate_assert 02 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 02 serial-contains 'exec: loaded GOBIG.ELF'
vgate_assert 02 serial-contains 'big: blob bytes 8388608'
vgate_assert 02 serial-contains 'big: banner A B C E D'
vgate_assert 02 serial-contains 'big: sum 335'
vgate_assert 02 serial-contains 'virelai-go big OK'
vgate_assert 02 serial-absent ': image too large'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'

# M70c-K (issue #1504) run 03: the bound MOVED, it did not disappear. Both
# refusals are asserted by their own message, and the run ends on the
# second one — so a loader that silently accepted either fixture, or that
# stopped after the first refusal instead of returning to the prompt, cannot
# go green. The truncated case here is the parse-time detection (a payload
# range past the volume's STAT size); the mid-read detection (a file that
# shrinks between that parse and the streamed read) needs a host-side seam
# and is pinned by `kernel/tests/monitor_test.zig` instead.
vgate_run 03 -- --script '$RUN_DIR/script3.txt' --script-expect 'TRUNC.ELF: truncated image' --timeout 180

vgate_assert 03 serial-contains 'XL.ELF: image too large (acceptance bound'
vgate_assert 03 serial-contains 'TRUNC.ELF: truncated image'
vgate_assert 03 serial-absent 'XL.ELF: truncated image'
vgate_assert 03 serial-absent 'TRUNC.ELF: image too large'
vgate_assert 03 serial-absent 'exec: loaded XL.ELF'
vgate_assert 03 serial-absent 'exec: loaded TRUNC.ELF'
vgate_assert 03 serial-absent 'staging buffer'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 python-archive tools/gate/spec-support/go-hello.pyar assert-03-python-01
# M171a (card #3032): the streamed 8 MiB data segment is RESIDENT, its
# zero-fill tail is NOT. `datapages=` is held to the writable segment's
# own headers on the host: at least the file-backed pages (the streamed
# data) and never more than that plus the argv/envp run (two pages bound).
# `mappedpages=` reports the VIRTUAL span — the page-rounded p_memsz plus
# any headroom the argv block needs past it.
vgate_assert 02 python-archive tools/gate/spec-support/go-hello.pyar assert-02-python-01

# M70c (#1455) run 04: the transfer half of the card's "measure the honest
# transfer and mmap story" — the guest reads a multi-MB file out of the host
# share with nothing staged in between.
#
# The assert is the guest's own byte stream, held to the file on macOS: the
# exact byte count, the call count the kernel's 32 KiB per-call read cap
# implies (ceil(bytes/32768) — reachable only if a call really moves 32 KiB),
# and the FNV-1a hash of the bytes READ. A short read, a dropped chunk, a
# read from the wrong offset or a page of zeros all produce a different hash,
# and none of them can be printed into place. The rate is extracted and
# reported (it lands in this run's log, which is what ADR 0035 quotes); it is
# deliberately NOT asserted, because a throughput is a property of the machine.
vgate_run 04 -- --script '$RUN_DIR/script4.txt' --script-expect 'goread: GOREAD OK' --timeout 300

vgate_assert 04 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 04 serial-contains 'exec: loaded GOREAD.ELF'
vgate_assert 04 serial-contains 'goread: GOREAD OK'
vgate_assert 04 serial-absent 'goread: FAIL'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'
vgate_assert 04 python-archive tools/gate/spec-support/go-hello.pyar assert-04-python-01

# M70c-S1L (issue #1540) run 05: an `os`-importing image runs at all.
#
# The run is the assertion that the aperture story moved: before this card the
# same binary loaded and then died in `runtime.mallocinit` with "cannot allocate
# memory", because its break base landed inside the data aperture the kernel
# protects through the argv+envp block. Nothing about the guest's arithmetic is
# asserted here — the card's claim is that a std program executes, and the
# fixture's own output is what proves it. Where a number has to come from
# somewhere other than the guest, it comes from the file on macOS: the 9.5 MiB
# image is read through os.File and folded into FNV-1a by the host too, the
# second raw read is checked against the staged file's own byte at that offset,
# the directory it walks is one it created (so the exact entry counts are
# assertable), and the remove is checked from the host side of the share.
vgate_run 05 -- --script '$RUN_DIR/script5.txt' --script-expect 'gosyscall: GOSYSCALL OK' --timeout 300

vgate_assert 05 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 05 serial-contains 'exec: loaded GOSYSCALL.ELF'
vgate_assert 05 serial-contains 'gosyscall: os mkdir ok'
vgate_assert 05 serial-contains 'gosyscall: read 2048'
vgate_assert 05 serial-contains 'gosyscall: absent no such file or directory'
vgate_assert 05 serial-contains 'gosyscall: os remove ok 2'
vgate_assert 05 serial-contains 'gosyscall: GOSYSCALL OK'
vgate_assert 05 serial-absent 'gosyscall: MISMATCH'
vgate_assert 05 serial-absent 'gosyscall: FAIL'
vgate_assert 05 serial-absent 'cannot allocate memory'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'
vgate_assert 05 python-archive tools/gate/spec-support/go-hello.pyar assert-05-python-01

# --- M70c-S1T (issue #1543): the guest builds, with its own toolchain --------
#
# The chain is three boots because the monitor's `exec` returns immediately
# (tools/gate/SPEC.md): the share carries the intermediate between runs, and
# each run ends on the guest's own exit-status line, which the scheduler prints
# (`procs <name> exited status=<n>`). The intermediate is a real artifact of
# the guest: run 07 links the object run 06 compiled, and run 08 executes the
# ELF run 07 produced.
#
# The argv is what the kernel's 8x256-byte block allows (kernel/src/exec.zig
# max_exec_args/arg_slot_bytes; 255 bytes usable per arg, M71m #1572), which is why the flags are terse and the
# import config is one flat file in the share; tools/go/stage-selfhost.sh
# checks those lines against the budget before a boot is spent on them.
vgate_file script6.txt <<'EOF'
exec GOCMDCOMPILE.ELF -o /host/HELLO.o -importcfg /host/GOIMPORT.CFG /host/HELLO.GO
EOF

vgate_file script7.txt <<'EOF'
sysinfo
EOF

vgate_file script8.txt <<'EOF'
sysinfo
syscalls
echo selfhost-compile-done
EOF

vgate_file script9.txt <<'EOF'
exec GOCMDLINK.ELF -importcfg /host/GOIMPORT.CFG -tmpdir /host -o /host/HELLO2.ELF /host/HELLO.o
EOF

vgate_file script10.txt <<'EOF'
sysinfo
EOF

vgate_file script11.txt <<'EOF'
sysinfo
syscalls
echo selfhost-link-done
EOF

vgate_file script12.txt <<'EOF'
exec HELLO2.ELF
EOF

# Runs 06-08's staging: the toolchain images, and the import config + package
# archives the guest's linker resolves symbols against. Both are host
# prerequisites with their own scripts, so this fails closed with the script
# to run rather than booting a guest that cannot find its inputs.
vgate_setup_python_archive tools/gate/spec-support/go-hello.pyar setup-02

# Run 06: the guest's cmd/compile compiles the pinned hello. It prints nothing
# on success, so the evidence is the object it wrote (read back on macOS) and
# its own exit status. The object is an ar archive whose header line names the
# target it was compiled for: `go object virelai arm64 go1.27.1 ...` is not a
# line a copied binary or a no-op compile can produce.
vgate_run 06 -- --script '$RUN_DIR/script6.txt' --script2 '$RUN_DIR/script7.txt' --script2-after 'exec: loaded GOCMDCOMPILE.ELF' --script3 '$RUN_DIR/script8.txt' --script3-after 'procs GOCMDCOMPILE.ELF exited status=0' --script-expect 'selfhost-compile-done' --timeout 300

vgate_assert 06 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 06 serial-contains 'exec: loaded GOCMDCOMPILE.ELF'
vgate_assert 06 serial-contains 'procs GOCMDCOMPILE.ELF exited status=0'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 serial-absent 'cannot allocate memory'
vgate_assert 06 serial-absent 'panic:'
vgate_assert 06 python-archive tools/gate/spec-support/go-hello.pyar assert-06-python-01

# Run 07: the guest's cmd/link links that object into an ELF, resolving
# symbols out of the package archives staged in the share. The host then holds
# the result to the SAME loader rules the kernel enforces before run 08 is
# allowed to execute it — segment count, sum of memsz, gap ceiling, W^X order,
# entry-inside-segment-0 and the argv+envp page slack.
vgate_run 07 -- --script '$RUN_DIR/script9.txt' --script2 '$RUN_DIR/script10.txt' --script2-after 'exec: loaded GOCMDLINK.ELF' --script3 '$RUN_DIR/script11.txt' --script3-after 'procs GOCMDLINK.ELF exited status=0' --script-expect 'selfhost-link-done' --timeout 900

vgate_assert 07 serial-contains 'exec: loaded GOCMDLINK.ELF'
vgate_assert 07 serial-contains 'procs GOCMDLINK.ELF exited status=0'
vgate_assert 07 serial-absent '[EXC] parking:'
vgate_assert 07 serial-absent 'cannot allocate memory'
vgate_assert 07 serial-absent 'panic:'
vgate_assert 07 python-archive tools/gate/spec-support/go-hello.pyar assert-07-python-01

# Run 08: the binary the GUEST produced runs on the kernel. This is the
# end-to-end claim of the card: compile in-guest, link in-guest, execute the
# result. The pinned lines are the fixture's own vocabulary (phase 0a's
# runtime surface: console, sbrk heap growth, a GC cycle).
#
# No `procs HELLO2.ELF exited status=0` assert here: the run stops ON the
# program's last pinned line, which is printed before the process is reaped,
# so the exit line races the stop rather than reporting on the program. The
# absent-exception asserts are what rule out a crash.
vgate_run 08 -- --script '$RUN_DIR/script12.txt' --script-expect 'virelai-go OK' --timeout 300

vgate_assert 08 serial-contains 'exec: loaded HELLO2.ELF'
vgate_assert 08 serial-contains 'hello from virelai'
vgate_assert 08 serial-contains 'GOOS=virelai GOARCH=arm64 gc runtime alive'
vgate_assert 08 serial-contains 'heap: wrote 1048576 bytes'
vgate_assert 08 serial-contains 'gc: cycle completed'
vgate_assert 08 serial-contains 'virelai-go OK'
vgate_assert 08 serial-absent '[EXC] parking:'
vgate_assert 08 serial-absent 'exited status=139'
vgate_assert 08 serial-absent 'cannot allocate memory'

# --- M69e (issue #1532): the daily loop, one boot per step --------------------
#
# The card's loop is edit -> compile -> run, and unlike the selfhost chain above
# the STEPS ARE SEQUENCED: the harness evaluates a run's asserts between runs,
# so run 09's hook compiles the file the guest just wrote and run 10 runs the
# result. What the guest authored is a ONE-LINE program (it has to be: the
# monitor's `write` joins its arguments and appends no newline), so the loop
# fixture lives on the share instead of in `tools/go/` - there is nothing to
# keep in sync, and no new demo app.
#
# D1 (the compiler is the Mac) is pinned rather than promised: the compile's
# receipt line `loop: host-built ...` is printed by the HOST into the gate log,
# and both runs assert that line absent from their own serial, so a future
# version that types a compiler banner into the guest console fails here.
#
# Run 09 writes, and stops on the monitor's own persistence report. That report
# carries the byte count, which the hook holds to the file it reads on macOS -
# the guest's claim about its edit and the host's copy of it have to agree.
vgate_file script13.txt <<'EOF'
write LOOP.GO 'package main; func main() { println("loop-m69e: guest-authored source") }'
EOF

# Run 10 is the run half: the image exists only because the hook on run 09 built
# it from that same file, and the hook deletes any earlier LOOP.ELF first, so a
# share left over from a previous gate run cannot satisfy this boot. The run
# stops on the SCHEDULER's exit line for the program (printed after its last
# write, unlike the program's own line, which only marks the print).
vgate_file script14.txt <<'EOF'
exec LOOP.ELF
EOF

# The fork must be provisioned BEFORE a boot, not built inside one: no
# make.bash in a gate (the rule tools/go/README.md states). Two files of the
# previous gate run cannot leak into this one.
vgate_setup_python_archive tools/gate/spec-support/go-hello.pyar setup-03

vgate_run 09 -- --script '$RUN_DIR/script13.txt' --script-expect 'write: ok (persisted' --timeout 120

vgate_assert 09 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 09 serial-absent ': not persisted - '
vgate_assert 09 serial-absent 'unterminated quote'
vgate_assert 09 serial-absent '[EXC] parking:'
vgate_assert 09 serial-absent 'build-go:'
vgate_assert 09 serial-absent 'loop: host-built'
# The harness's own share reader (not the hook below) sees the guest's file,
# and lifts it into evidence: artifacts/go-hello-share-LOOP.GO is the bytes the
# Mac compiled in this very run.
vgate_assert 09 share-contains LOOP.GO 'func main()'
vgate_assert 09 python-archive tools/gate/spec-support/go-hello.pyar assert-09-python-01

vgate_run 10 -- --script '$RUN_DIR/script14.txt' --script-expect 'procs LOOP.ELF exited status=0' --timeout 180

vgate_assert 10 serial-contains 'exec: loaded LOOP.ELF'
vgate_assert 10 serial-contains 'procs LOOP.ELF exited status=0'
vgate_assert 10 serial-contains-file loop-marker.txt
vgate_assert 10 serial-absent '[EXC] parking:'
vgate_assert 10 serial-absent 'exited status=139'
vgate_assert 10 serial-absent 'build-go:'
vgate_assert 10 serial-absent 'loop: host-built'
vgate_assert 10 python-archive tools/gate/spec-support/go-hello.pyar assert-10-python-01
# ---------------------------------------------------------------------------
# M72a (issue #1579) runs 11-12: the mapped-memory bound, on a real Go image.
# Two boots, because the two halves are different questions and one boot
# cannot order them: a program's output is asynchronous to the next monitor
# line, so the refusal (parse-time) would land before the fixture's banner.
# Each run therefore waits on its OWN causal marker.
# ---------------------------------------------------------------------------

# Run 11: the image the old bound refused EXECS. The wait is the program's
# own final line, so a loader that refused the file cannot go green here.
vgate_file script15.txt <<'EOF'
exec GOLOADBSS.ELF
EOF

# Run 12: ...and the bound MOVED, it did not disappear. The wait is the
# sysinfo header AFTER the refusal, so this run also proves the monitor kept
# reading input (a refusal that parked the monitor cannot pass), and its
# allocator line is where the log's free-page number comes from.
vgate_file script16.txt <<'EOF'
exec HUGEBSS.ELF
sysinfo
EOF

vgate_setup_python_archive tools/gate/spec-support/go-hello.pyar setup-04

vgate_run 11 -- --script '$RUN_DIR/script15.txt' --script-expect 'virelai-go loadbss OK' --timeout 300

# The 9.1 MiB file maps 48 MiB and RUNS: its own banner, and both ends of the
# 40 MiB tail read back (the program writes byte 0 and byte scratchBytes-1
# and prints them), so a short mapping faults or prints the wrong byte.
vgate_assert 11 serial-contains 'exec: loaded GOLOADBSS.ELF'
vgate_assert 11 serial-contains 'loadbss: blob bytes 8388608 scratch bytes 41943040'
vgate_assert 11 serial-contains 'loadbss: banner A B C E D'
vgate_assert 11 serial-contains 'loadbss: scratch ends 1 2'
vgate_assert 11 serial-contains 'virelai-go loadbss OK'
vgate_assert 11 serial-absent '[EXC] parking:'
vgate_assert 11 serial-absent 'exited status=139'

# M171a (card #3032): the mapping is still held to the image's own headers,
# but on TWO numbers now. `mappedpages=` is the VIRTUAL span — the
# page-rounded RW p_memsz plus any argv/envp headroom (for this fixture's
# page-aligned memsz, exactly ceil(memsz/4096) + 1). `datapages=` is the
# RESIDENT count at exec — the file-backed pages plus the argv run (two
# pages bound), never the 40 MiB tail: that memory now exists only once
# the program touches it. Both are asserted as numbers, not as "it ran".
vgate_assert 11 python-archive tools/gate/spec-support/go-hello.pyar assert-11-python-01

vgate_run 12 -- --script '$RUN_DIR/script16.txt' --script-expect 'VirelaiOS AArch64 support snapshot' --timeout 300

# The refusal NAMES the bound it crossed, and `staging buffer` is absent on
# purpose: that sentence is what the old fall-through printed about this very
# shape, and it was false (the image is a gap-layout static ELF; it would
# have streamed). The 9.1 MiB file is under the acceptance bound either way,
# so only the mapped total can refuse it.
vgate_assert 12 serial-contains 'HUGEBSS.ELF: image maps too much memory (map bound'
vgate_assert 12 serial-absent 'exec: loaded HUGEBSS.ELF'
vgate_assert 12 serial-absent 'staging buffer'
vgate_assert 12 serial-absent 'HUGEBSS.ELF: image too large'
vgate_assert 12 serial-absent '[EXC] parking:'
vgate_assert 12 serial-absent 'exited status=139'
# Reported, not asserted: a free-page count is a property of the machine
# (ADR 0035 D6's footprint samples), and the point of printing it is that the
# number is in the log rather than in a sentence somewhere.
vgate_assert 12 serial-contains 'allocator:  armed=1'
vgate_assert 12 python-archive tools/gate/spec-support/go-hello.pyar assert-12-python-01

# #2354 run 13: the large-read straddle regression leg, on the pure cv
# channel (the spec's `seed` share). GOREAD/GOSYSCALL hash their file
# through a fixed cap-sized buffer (2048 B, then 32 KiB since card #3035)
# that lands inside ONE armed region every call; os.ReadFile's destination
# grows across the whole file, so its chunks eventually straddle the
# boundary between two of the Go
# heap's adjacent sbrk regions — the exact copy_out range that used to
# EFAULT. The assert holds the guest's own byte count + FNV-1a-64 to the
# file on macOS, and the ReadAt pair proves the port's post-read shadow
# serves backward offsets too.
vgate_run 13 -- --script '$RUN_DIR/script17.txt' --script-expect 'gobigread: BIGREAD OK' --timeout 300

vgate_assert 13 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 13 serial-contains 'exec: loaded GOBIGREAD.ELF'
vgate_assert 13 serial-contains 'gobigread: readat deep+mid ok'
vgate_assert 13 serial-contains 'gobigread: BIGREAD OK'
vgate_assert 13 serial-absent 'gobigread: FAIL'
vgate_assert 13 serial-absent 'bad address'
vgate_assert 13 serial-absent '[EXC] parking:'
vgate_assert 13 serial-absent 'exited status=139'
vgate_assert 13 python-archive tools/gate/spec-support/go-hello.pyar assert-13-python-01
