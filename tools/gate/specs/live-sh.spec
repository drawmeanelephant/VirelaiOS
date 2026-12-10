# live-sh.spec -- GOSH serial shell core: /dev/tty attach, prompt, builtins,
# expansion, external case-insensitive resolution, foreground exec, history,
# help/discovery, and unknown-verb shape.
# Run 02 is persistent recall: it types only Up+Enter on the same share, so
# `status43: alive` can come solely from a line read back from GOSH-HISTORY.TXT
# and executed. That negative typing shape is the evidence.
# `GOSH.ELF serial` is the deliberate owner of the serial console; assertions
# are about shell behavior, not the hosting binary.
# Setup checks GOSH.ELF.

vgate_name live-sh "#1078 SH2 userland shell: builtins, cd, external app + Up-history over /dev/tty"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
exec GOSH.ELF serial
EOF

vgate_setup_python_archive tools/gate/spec-support/live-sh.pyar setup-01

vgate_setup_python_archive tools/gate/spec-support/live-sh.pyar setup-02

vgate_run 01 -- --screen '$RUN_DIR/screen' --script '$RUN_DIR/script.txt' --script2 '$RUN_DIR/edit.bin' --script2-after 'gosh: attached' --script-expect 'status43: alive' --script-expect-tail 16 --timeout 90

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'gosh: ready'
vgate_assert 01 serial-contains 'gosh: attached'
vgate_assert 01 serial-contains 'sh-echo-ok'
vgate_assert 01 serial-contains 'PWD=/data'
vgate_assert 01 serial-contains 'status43: alive'
vgate_assert 01 serial-count 'status43: alive' 2

vgate_assert 01 serial-contains 'builtins:'

vgate_assert 01 serial-contains 'shell: alias clear date echo exit help history log monitor suspend time unalias'
vgate_assert 01 serial-contains 'identity: chmod id secrets whoami'
vgate_assert 01 serial-contains 'usage: printf FORMAT [ARGS...]'
vgate_assert 01 serial-contains 'subset: one pipe per line'
vgate_assert 01 serial-contains "unknown command 'nosuchverb'"
vgate_assert 01 serial-absent '\[EXC\]'
vgate_assert 01 serial-absent '[EXC] parking:'
# The editor paints the fresh prompt only after RunLine returns; output must never appear inline
# behind the next prompt.
vgate_assert 01 python-archive tools/gate/spec-support/live-sh.pyar assert-01-python-01

vgate_assert 01 share-equals GOSH-HISTORY.TXT $'echo sh-echo-ok\ncd /data\necho PWD=$PWD\nhelp\nhelp printf\nhelp nosuchverb\nstatus43\n'

# Run 02: the same share, a new boot, one Up arrow
vgate_run 02 -- --screen '$RUN_DIR/screen2' --script '$RUN_DIR/script.txt' --script2 '$RUN_DIR/recall.bin' --script2-after 'gosh: attached' --script-expect 'status43: alive' --script-expect-tail 8 --timeout 90

vgate_assert 02 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 02 serial-contains 'gosh: ready'
vgate_assert 02 serial-contains 'gosh: attached'
vgate_assert 02 serial-contains 'gosh: prompt'
vgate_assert 02 serial-contains 'status43: alive'
vgate_assert 02 serial-count 'status43: alive' 1
vgate_assert 02 serial-absent '\[EXC\]'
vgate_assert 02 serial-absent '[EXC] parking:'
