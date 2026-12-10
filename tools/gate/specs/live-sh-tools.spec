# live-sh-tools.spec -- M49 card SD3 class-B gate (issue #1130).
#
# The freestanding tool multicall (lib/toolbox.zig) two ways:
#   1. the standalone TOOL.BIN from the monitor (`exec TOOL.BIN wc -l FILE`),
#      with the first argument selecting the tool;
#   2. the same engine as shell builtins, sourced from a share script by the
#      Go shell (M68b #1450 retarget: the lane used to exec SH.BIN):
#      head/wc/grep/sort/cut/printf/test/[/case/read plus a pipe
#      (`env | grep PWD`) and redirection (`read RV < DATA.TXT`).
# Boot default unchanged; markers single writes.
#
# HOST PREREQ: bash tools/go/build-gosh.sh -> .build/go/GOSH.ELF

vgate_name live-sh-tools "#1130 SD3: TOOL.BIN multicall + shell tool builtins over the host share"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
exec TOOL.BIN wc -l DATA.TXT
EOF

vgate_setup_python_archive tools/gate/spec-support/live-sh-tools.pyar setup-01

vgate_setup_python_archive tools/gate/spec-support/live-sh-tools.pyar setup-02

vgate_run 01 -- --screen '$RUN_DIR/screen' --script '$RUN_DIR/script.txt' --script2 '$RUN_DIR/edit2.bin' --script2-after 'tool: done status=0' --script3 '$RUN_DIR/edit3.bin' --script3-after 'gosh: attached' --script-expect 'TOOLS-END' --timeout 120

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'tool: ready'
vgate_assert 01 serial-contains 'tool: done status=0'
vgate_assert 01 serial-contains '3 DATA.TXT'
vgate_assert 01 serial-contains 'gosh: attached'
vgate_assert 01 serial-contains 'TOOLS-START'
vgate_assert 01 serial-contains 'alpha'
vgate_assert 01 serial-contains 'gamma'
vgate_assert 01 serial-contains 'TOOL-OK'
vgate_assert 01 serial-contains 'CASE-B'
vgate_assert 01 serial-contains 'READ=beta'
vgate_assert 01 serial-contains 'PWD=/'
vgate_assert 01 serial-contains 'TOOLS-END'
vgate_assert 01 serial-absent 'CASE-X'
vgate_assert 01 serial-absent '\[EXC\]'
vgate_assert 01 serial-absent '[EXC] parking:'

# Never expect an echoed needle: substring matching sees the typed echo and tears down early.
# gosh `sleep` cannot substitute (100 ticks/s vs the 1 Hz kernel timer), so HELLO.ELF's banner
# is the real late marker.
vgate_file pipevictim.txt <<'EOF'
exec GOSH.ELF -c "for i in a b c d e f g h; do echo PIPE-OK | grep PIPE-OK >> /host/PIPED.TXT; sort /host/APPS.TXT; done"
EOF

vgate_file pipehammer.txt <<'EOF'
exec TOOL.BIN grep PIPE-OK
exec TOOL.BIN grep PIPE-OK
exec TOOL.BIN grep PIPE-OK
exec TOOL.BIN grep PIPE-OK
exec TOOL.BIN grep PIPE-OK
exec TOOL.BIN grep PIPE-OK
exec TOOL.BIN grep PIPE-OK
exec TOOL.BIN grep PIPE-OK
exec HELLO.ELF
EOF

vgate_run 02 -- --script '$RUN_DIR/pipevictim.txt' --script2 '$RUN_DIR/pipehammer.txt' --script2-after 'exec: loaded GOSH.ELF' --script-expect 'elf: hello from HELLO.ELF' --timeout 120

vgate_assert 02 serial-contains 'elf: hello from HELLO.ELF'
vgate_assert 02 serial-count 'tool: done status=1' 8
vgate_assert 02 serial-absent 'tool: done status=0'
vgate_assert 02 share-equals PIPED.TXT $'PIPE-OK\nPIPE-OK\nPIPE-OK\nPIPE-OK\nPIPE-OK\nPIPE-OK\nPIPE-OK\nPIPE-OK\n'
vgate_assert 02 serial-absent '[EXC] parking:'
