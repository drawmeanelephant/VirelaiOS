# go-hello.spec -- the gc Go runtime's first class-B target: console/sbrk/GC, streamed large images, share and stdlib I/O, in-guest compile+link, loader bounds, daily loop and boundary-crossing reads.
# Loader bounds are charged on mapped memory, not file bytes; zero-filled `.noptrbss` may be large without being eagerly resident.
# Run 11 pins the virtual/resident split (`mappedpages` from headers, `datapages` bounded by file-backed pages plus argv headroom).
# Run 12 proves the bound moved rather than disappeared: a rewritten 1 GiB memsz refuses with the mapped-memory message, never the old staging-buffer lie.
# In-guest compile memory samples are reported, not asserted, because footprint is machine-dependent.
# Runs 09-10 are the daily loop: the guest writes source, the Mac compiles it between boots, and the guest only executes the result.
# Both daily-loop boots assert no host compiler receipt appears in guest serial.
# Run 13 uses os.ReadFile because its growing buffer can straddle the armed-region boundary where the runtime extends the heap; fixed-small-buffer fixtures miss that shape.
# exec-order is assert-proven: green runs require the programs' own output.

vgate_name go-hello "issue #1163 GOOS=virelai phase 0a: gc Go runtime first target on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

# The run waits on the program's own final line: echoing a done marker raced VM shutdown against
# exec scheduling.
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

vgate_file script4.txt <<'EOF'
exec GOREAD.ELF /host/GOBIG.ELF
EOF

# run 05: the same image, read through the STANDARD LIBRARY instead of the guest SDK —
# os.File/os.ReadDir/os.WriteFile/os.Remove over the syscall+os port, printed with fmt into
# os.Stdout.
vgate_file script5.txt <<'EOF'
exec GOSYSCALL.ELF
EOF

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

# Both refusals are asserted by their own message, and the run ends on the second one — so a
# loader that silently accepted either fixture, or that stopped after the first refusal instead
# of returning to the prompt, cannot go green.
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
# `datapages=` is held to the writable segment's own headers on the host: at least the
# file-backed pages (the streamed data) and never more than that plus the argv/envp run (two
# pages bound).
vgate_assert 02 python-archive tools/gate/spec-support/go-hello.pyar assert-02-python-01

vgate_run 04 -- --script '$RUN_DIR/script4.txt' --script-expect 'goread: GOREAD OK' --timeout 300

vgate_assert 04 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 04 serial-contains 'exec: loaded GOREAD.ELF'
vgate_assert 04 serial-contains 'goread: GOREAD OK'
vgate_assert 04 serial-absent 'goread: FAIL'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'
vgate_assert 04 python-archive tools/gate/spec-support/go-hello.pyar assert-04-python-01

# The run is the assertion that the aperture story moved: before this card the same binary
# loaded and then died in `runtime.mallocinit` with "cannot allocate memory", because its break
# base landed inside the data aperture the kernel protects through the argv+envp block.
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

# the guest builds, with its own toolchain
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

vgate_setup_python_archive tools/gate/spec-support/go-hello.pyar setup-02

vgate_run 06 -- --script '$RUN_DIR/script6.txt' --script2 '$RUN_DIR/script7.txt' --script2-after 'exec: loaded GOCMDCOMPILE.ELF' --script3 '$RUN_DIR/script8.txt' --script3-after 'procs GOCMDCOMPILE.ELF exited status=0' --script-expect 'selfhost-compile-done' --timeout 300

vgate_assert 06 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 06 serial-contains 'exec: loaded GOCMDCOMPILE.ELF'
vgate_assert 06 serial-contains 'procs GOCMDCOMPILE.ELF exited status=0'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 serial-absent 'cannot allocate memory'
vgate_assert 06 serial-absent 'panic:'
vgate_assert 06 python-archive tools/gate/spec-support/go-hello.pyar assert-06-python-01

vgate_run 07 -- --script '$RUN_DIR/script9.txt' --script2 '$RUN_DIR/script10.txt' --script2-after 'exec: loaded GOCMDLINK.ELF' --script3 '$RUN_DIR/script11.txt' --script3-after 'procs GOCMDLINK.ELF exited status=0' --script-expect 'selfhost-link-done' --timeout 900

vgate_assert 07 serial-contains 'exec: loaded GOCMDLINK.ELF'
vgate_assert 07 serial-contains 'procs GOCMDLINK.ELF exited status=0'
vgate_assert 07 serial-absent '[EXC] parking:'
vgate_assert 07 serial-absent 'cannot allocate memory'
vgate_assert 07 serial-absent 'panic:'
vgate_assert 07 python-archive tools/gate/spec-support/go-hello.pyar assert-07-python-01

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

# the daily loop, one boot per step
vgate_file script13.txt <<'EOF'
write LOOP.GO 'package main; func main() { println("loop-m69e: guest-authored source") }'
EOF

# Run 10 is the run half: the image exists only because the hook on run 09 built it from that
# same file, and the hook deletes any earlier LOOP.ELF first, so a share left over from a
# previous gate run cannot satisfy this boot.
vgate_file script14.txt <<'EOF'
exec LOOP.ELF
EOF

# Two files of the previous gate run cannot leak into this one.
# The fork must be provisioned BEFORE a boot, not built inside one: no make.bash in a gate (the
# rule tools/go/README.md states).
vgate_setup_python_archive tools/gate/spec-support/go-hello.pyar setup-03

vgate_run 09 -- --script '$RUN_DIR/script13.txt' --script-expect 'write: ok (persisted' --timeout 120

vgate_assert 09 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 09 serial-absent ': not persisted - '
vgate_assert 09 serial-absent 'unterminated quote'
vgate_assert 09 serial-absent '[EXC] parking:'
vgate_assert 09 serial-absent 'build-go:'
vgate_assert 09 serial-absent 'loop: host-built'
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
# Two boots, because the two halves are different questions and one boot cannot order them: a
# program's output is asynchronous to the next monitor line, so the refusal (parse-time) would
# land before the fixture's banner.

# The wait is the program's own final line, so a loader that refused the file cannot go green
# here.
vgate_file script15.txt <<'EOF'
exec GOLOADBSS.ELF
EOF

# The wait is the sysinfo header AFTER the refusal, so this run also proves the monitor kept
# reading input (a refusal that parked the monitor cannot pass), and its allocator line is where
# the log's free-page number comes from.
vgate_file script16.txt <<'EOF'
exec HUGEBSS.ELF
sysinfo
EOF

vgate_setup_python_archive tools/gate/spec-support/go-hello.pyar setup-04

vgate_run 11 -- --script '$RUN_DIR/script15.txt' --script-expect 'virelai-go loadbss OK' --timeout 300

vgate_assert 11 serial-contains 'exec: loaded GOLOADBSS.ELF'
vgate_assert 11 serial-contains 'loadbss: blob bytes 8388608 scratch bytes 41943040'
vgate_assert 11 serial-contains 'loadbss: banner A B C E D'
vgate_assert 11 serial-contains 'loadbss: scratch ends 1 2'
vgate_assert 11 serial-contains 'virelai-go loadbss OK'
vgate_assert 11 serial-absent '[EXC] parking:'
vgate_assert 11 serial-absent 'exited status=139'

# `datapages=` is the RESIDENT count at exec — the file-backed pages plus the argv run (two
# pages bound), never the 40 MiB tail: that memory now exists only once the program touches it.
vgate_assert 11 python-archive tools/gate/spec-support/go-hello.pyar assert-11-python-01

vgate_run 12 -- --script '$RUN_DIR/script16.txt' --script-expect 'VirelaiOS AArch64 support snapshot' --timeout 300

vgate_assert 12 serial-contains 'HUGEBSS.ELF: image maps too much memory (map bound'
vgate_assert 12 serial-absent 'exec: loaded HUGEBSS.ELF'
vgate_assert 12 serial-absent 'staging buffer'
vgate_assert 12 serial-absent 'HUGEBSS.ELF: image too large'
vgate_assert 12 serial-absent '[EXC] parking:'
vgate_assert 12 serial-absent 'exited status=139'
vgate_assert 12 serial-contains 'allocator:  armed=1'
vgate_assert 12 python-archive tools/gate/spec-support/go-hello.pyar assert-12-python-01

# The assert holds the guest's own byte count + FNV-1a-64 to the file on macOS, and the ReadAt
# pair proves the port's post-read shadow serves backward offsets too.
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
