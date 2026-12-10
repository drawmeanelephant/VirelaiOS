# live-sh-profile.spec -- M49 card SD2 class-B gate (issue #1129),
# retargeted to GOSH by M68b (#1450).
#
# The unified shell startup order: STARTUP.SH first, then the optional
# host-share PROFILE.SH, both run once before the shell's first prompt. The
# gate seeds both files, execs the shell over the SERIAL front-end
# (`GOSH.ELF serial`), and asserts the outputs and their order
# (START-UP < PRO-FILE < the typed profile-done). GOSH implements the same
# shared order (main.go startupLines); `TERM.BIN` runs it too
# (lib/startup.zig); the kernel monitor's `.virelairc` stays monitor-scope
# (documented in docs/status.md).
#
# HOST PREREQUISITE (fails the gate honestly when missing):
#   bash tools/go/build-gosh.sh   ->  .build/go/GOSH.ELF

vgate_name live-sh-profile "#1129 SD2: the shell runs STARTUP.SH then PROFILE.SH before the first prompt"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
exec GOSH.ELF serial
EOF

vgate_setup_python_archive tools/gate/spec-support/live-sh-profile.pyar setup-01

vgate_setup_python_archive tools/gate/spec-support/live-sh-profile.pyar setup-02

vgate_run 01 -- --screen '$RUN_DIR/screen' --script '$RUN_DIR/script.txt' --script2 '$RUN_DIR/edit.bin' --script2-after 'gosh: attached' --script-expect 'profile-done' --timeout 90

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'gosh: ready'
vgate_assert 01 serial-contains 'gosh: attached'
vgate_assert 01 serial-contains 'START-UP'
vgate_assert 01 serial-contains 'PRO-FILE'
vgate_assert 01 serial-contains 'profile-done'
vgate_assert 01 serial-absent '\[EXC\]'
vgate_assert 01 serial-absent '[EXC] parking:'

vgate_assert 01 python-archive tools/gate/spec-support/live-sh-profile.pyar assert-01-python-01
