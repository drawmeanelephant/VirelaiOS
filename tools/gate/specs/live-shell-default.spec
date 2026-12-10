# live-shell-default.spec -- M45 card SH8 class-B gate (issue #1084, ADR 0021 D5),
# retargeted to GOSH by M68b (#1450).
#
# The default-shell flip. Boot 1 (share has no SETTINGS.TXT) lands in the
# kernel monitor: `settings set shell sh` + `settings set prompt SH8PROMPT`
# persist a SETTINGS.TXT, then `reboot`. Boot 2 reads it, and the boot login
# hands the raw console to the shell seat (`login: shell=sh -> GOSH.ELF
# serial`) -- which attaches the serial front-end, adopts the persisted prompt,
# and runs a typed command. The untouched default (boot 1) stays the monitor;
# the existing live-sh* gates prove the monitor default on a clean share.
#
# The setting VALUE is still `sh`: it names the shell seat, not the binary, so
# a persisted share does not need a schema migration.
#
# HOST PREREQ: bash tools/go/build-gosh.sh -> .build/go/GOSH.ELF

vgate_name live-shell-default "#1084 SH8 default-shell flip: shell=sh boots into GOSH.ELF, default stays the monitor"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
settings set prompt SH8PROMPT
settings set shell sh
reboot
EOF

vgate_file edit.txt <<'EOF'
echo sh8-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/live-shell-default.pyar setup-01

vgate_run 01 -- --screen '$RUN_DIR/screen' \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/edit.txt' \
    --script2-after 'gosh: attached' \
    --script-expect 'sh8-ok' \
    --timeout 120

# Boot 1 = the untouched default: the monitor ran the settings + reboot.
vgate_assert 01 serial-count 'kernel has seized control' 2
vgate_assert 01 serial-contains 'settings: shell=sh (persisted)'
vgate_assert 01 serial-contains 'settings: prompt=SH8PROMPT (persisted)'
# Boot 2 = shell=sh: the login handed the console to the shell seat.
vgate_assert 01 serial-contains 'login: shell=sh -> GOSH.ELF serial'
vgate_assert 01 serial-contains 'gosh: ready'
vgate_assert 01 serial-contains 'gosh: attached'
vgate_assert 01 serial-contains 'sh8-ok'
vgate_assert 01 serial-absent '\[EXC\]'
vgate_assert 01 serial-absent '[EXC] parking:'

vgate_assert 01 python-archive tools/gate/spec-support/live-shell-default.pyar assert-01-python-01
