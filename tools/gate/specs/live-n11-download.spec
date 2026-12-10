# live-n11-download.spec -- GOFETCH.ELF --download (exec'd) fetches the
# cleartext HTTP body over the host TCP responder and persists it to
# /host/DOWNLOAD.OUT -- the host-disk file is the ground truth (a
# serial-only proof would pass on an unpersisted claim).
# M78b (#1683): the Zig DOWNLOAD.BIN this gate used to exec is retired. The
# download rows moved onto GOFETCH.ELF's --download mode (user/go/fetch
# legacy.go): same `download:` markers, same default destination, same
# exit 0. The Go save is crash-safe (temp + fsync + publish), so a failed
# save can never leave a partial DOWNLOAD.OUT behind.
#
# HOST PREREQUISITE (fails the gate honestly when missing):
#   bash tools/go/build-web.sh fetch GOFETCH -> .build/go/GOFETCH.ELF

vgate_name live-n11-download "GOFETCH.ELF --download HTTP fetch persisted to the host share on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_setup_python_archive tools/gate/spec-support/live-n11-download.pyar setup-01

vgate_file script-1.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOFETCH.ELF --download
echo download-launched
EOF

vgate_file script-2.txt <<'EOF'
procs
echo download-ok
EOF

vgate_run 01 -- --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 --net-tcp-respond 10.0.0.2:80 --script '$RUN_DIR/script-1.txt' --script2 '$RUN_DIR/script-2.txt' --script2-after 'download: complete' --script-expect 'tasks user-exec reaped' --timeout 60

vgate_assert 01 serial-contains 'net ip: ip=10.0.0.1'
vgate_assert 01 serial-contains 'download: starting'
vgate_assert 01 serial-contains 'download: connected'
vgate_assert 01 serial-contains 'download: request sent'
vgate_assert 01 serial-contains 'download: file opened'
vgate_assert 01 serial-contains 'download: status 200'
vgate_assert 01 serial-contains 'download: saving to file'
vgate_assert 01 serial-contains 'download: complete'
vgate_assert 01 serial-contains 'echo download-ok'
vgate_assert 01 python-archive tools/gate/spec-support/live-n11-download.pyar assert-01-python-01
