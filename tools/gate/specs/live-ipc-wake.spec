# live-ipc-wake.spec -- issue #3901: IPC delivery wakes a
# sys_wait_event-blocked consumer. IPCWAKE.BIN arms a 12-tick app timer
# (the only OTHER event a headless process can receive), then blocks in
# sys_wait_event; COUNTER.BIN bursts sends into its mailbox. Without the
# kind-23 IPC_MAIL push the only possible wake is the TIMER event ~4 s
# in -- the leg reads `ipcwake: tick-waited` and fails. With it, the
# first delivery wakes the waiter on the next scheduler pass:
# `ipcwake: mail` + `ipcwake: ok` land while the timer is still armed --
# the armed deadline is the sub-tick bound, no wall-clock needed.
# --script2-after holds the mbox snapshot until the first drain, so the
# row shows a live recv count.

vgate_name live-ipc-wake "mailbox delivery wakes a wait_event-blocked consumer sub-tick"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 3 BOOTS

vgate_file script1.txt <<'EOF'
exec IPCWAKE.BIN
exec COUNTER.BIN 1
echo ipcwake-phase1
EOF

vgate_file script2.txt <<'EOF'
mbox
echo ipcwake-run-done
EOF

vgate_run 01 -- --cpus 1 --script '$RUN_DIR/script1.txt' --script2 '$RUN_DIR/script2.txt' --script2-after 'ipcwake: ok' --script-expect 'ipcwake-run-done' --script-expect-tail 20 --timeout 60

vgate_assert 01 serial-exact 'VirelaiOS kernel has seized control.' 1
vgate_assert 01 serial-exact 'ipcwake: armed' 1
vgate_assert 01 serial-exact 'ipcwake: ok' 1
vgate_assert 01 serial-absent 'ipcwake: tick-waited'
vgate_assert 01 serial-absent 'ipcwake: waitfail'
vgate_assert 01 serial-absent 'ipcwake: no-mail'
vgate_assert 01 python-archive tools/gate/spec-support/live-ipc-wake.pyar assert-01-python-01
