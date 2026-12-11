# live-scripting.spec -- scripting + tab completion: `sh` runs a
# share file once (no re-execution, no nested scripts, missing file
# diagnosed) and Tab completes commands/cycles candidates/completes
# args and share filenames. The script carries TAB bytes, so it is a
# generated fixture (a heredoc cannot show tabs honestly).
# Mirrors tools/verify-live-scripting.sh (M18 T16 + issue #783).

vgate_name live-scripting "sh scripts + tab completion on VZ"
vgate_share arm
vgate_runner_flags -Xswiftc -DSPIKE
vgate_fmt boot/src/*.zig kernel/src/*.zig build.zig
vgate_repeat 1 BOOTS

vgate_setup_python_archive tools/gate/spec-support/live-scripting.pyar setup-01

vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-expect 't16-completion-ok' --timeout 30

vgate_assert 01 serial-contains 'VirelaiOS kernel'
vgate_assert 01 serial-contains 'sh: scripts cannot call scripts'
vgate_assert 01 serial-contains 'sh: MISSING.TXT: not found (no such file on the host share)'
vgate_assert 01 serial-contains 'virelai-kernel'
vgate_assert 01 serial-contains 'usage: cat <file|path>'
vgate_assert 01 serial-contains 'color: on'
vgate_assert 01 serial-contains 't16-compl-file-ok'
vgate_assert 01 serial-contains 't16-completion-ok'
vgate_assert 01 python-archive tools/gate/spec-support/live-scripting.pyar assert-01-python-01
