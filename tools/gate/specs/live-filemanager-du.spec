# live-filemanager-du.spec -- M25 F4: recursive disk usage (`du`) on VZ.
# Walks root directory recursively across subdirectories on host share and
# measures /EFI subtree with non-zero byte totals, matching du contract.

vgate_name live-filemanager-du "M25 F4: recursive disk usage on VZ"
vgate_share arm
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_setup_python_archive tools/gate/spec-support/live-filemanager-du.pyar setup-01

vgate_file script.txt <<'EOF'
du /
du /EFI
echo m25-du-ok
EOF

vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-expect 'm25-du-ok' --timeout 90

vgate_assert 01 serial-contains 'm25-du-ok'
vgate_assert 01 serial-contains 'du: /'
vgate_assert 01 serial-contains 'du: /EFI'
vgate_assert 01 serial-absent '[EXC] parking'

vgate_assert 01 python-archive tools/gate/spec-support/live-filemanager-du.pyar assert-01-python-01
