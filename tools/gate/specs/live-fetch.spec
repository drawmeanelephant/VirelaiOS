# live-fetch.spec -- GOFETCH.ELF (exec'd) performs the cleartext HTTP/1.0
# fetch over the host TCP responder: headers before body, 200 OK, the host
# body on the wire, exit 42.
# M78b (#1683): the Zig FETCH.BIN this gate used to exec is retired. The
# fetch rows moved onto GOFETCH.ELF's explicit http:// mode (user/go/fetch
# legacy.go): same `fetch:` markers, same header-before-body order, same
# exit 42. The https:// mode of GOFETCH is untouched and stays pinned by
# go-fetch-https / live-web.
#
# HOST PREREQUISITE (fails the gate honestly when missing):
#   bash tools/go/build-web.sh fetch GOFETCH -> .build/go/GOFETCH.ELF

vgate_name live-fetch "GOFETCH.ELF cleartext HTTP/1.0 fetch from EL0 on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_setup_python_archive tools/gate/spec-support/common.pyar stage-gofetch-elf

vgate_file script-1.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOFETCH.ELF http://10.0.0.2/
echo fetch-launched
EOF

vgate_file script-2.txt <<'EOF'
procs
echo fetch-ok
EOF

vgate_run 01 -- --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 --net-tcp-respond 10.0.0.2:80 --script '$RUN_DIR/script-1.txt' --script2 '$RUN_DIR/script-2.txt' --script2-after 'fetch: done' --script-expect 'tasks user-exec reaped' --timeout 90

vgate_assert 01 serial-contains 'net ip: ip=10.0.0.1'
vgate_assert 01 serial-contains 'fetch: starting'
vgate_assert 01 serial-contains 'fetch: connected'
vgate_assert 01 serial-contains 'fetch: request sent'
vgate_assert 01 serial-contains 'HTTP/1.0 200 OK'
vgate_assert 01 serial-contains 'Hello from VirelaiOS Host!'
vgate_assert 01 serial-contains 'fetch: done'
vgate_assert 01 serial-contains 'fetch: headers'
vgate_assert 01 serial-contains '--- response headers ---'
vgate_assert 01 serial-contains '--- response body ---'
vgate_assert 01 serial-contains 'echo fetch-ok'
vgate_assert 01 output-contains "NET-TCP: answered the guest's SYN"
vgate_assert 01 output-contains "NET-TCP: answered the guest's HTTP request with 200 OK"
vgate_assert 01 output-contains 'net-tcp-respond: ENABLED'
vgate_assert 01 python-archive tools/gate/spec-support/live-fetch.pyar assert-01-python-01

# --- boot 02 (M135b #2764): HTTP/1.1 keep-alive — two requests, one conn --
# A :packet responder streams a 301 to /two then the 200 body; GOFETCH's
# HTTP/1.1 client follows the redirect on the SAME connection. The runner
# must count exactly one accepted connection for the two requests.
vgate_setup_python_archive tools/gate/spec-support/live-fetch.pyar setup-02

vgate_file script-3.txt <<'EOF'
procs
echo fetch-ka-ok
EOF

vgate_run 02 -- --net '$RUN_DIR/cap2.bin' --net-arp-respond 10.0.0.2 --net-tcp-respond '10.0.0.2:80:packet' --net-tcp-respond-payload '$RUN_DIR/keepalive-payload.bin' --script '$RUN_DIR/script-1.txt' --script2 '$RUN_DIR/script-3.txt' --script2-after 'fetch: done' --script-expect 'tasks user-exec reaped' --timeout 90

vgate_assert 02 serial-contains 'net ip: ip=10.0.0.1'
vgate_assert 02 serial-contains 'fetch: starting'
vgate_assert 02 serial-exact 'fetch: connected' 1
vgate_assert 02 serial-exact 'fetch: request sent' 2
vgate_assert 02 serial-contains 'fetch: redirect 1 http://10.0.0.2/two'
vgate_assert 02 serial-contains 'HTTP/1.1 200 OK'
vgate_assert 02 serial-contains 'Hello again from VirelaiOS Host!'
vgate_assert 02 serial-contains 'fetch: done'
vgate_assert 02 serial-contains 'echo fetch-ka-ok'
vgate_assert 02 output-contains 'net-tcp-respond: ENABLED'
vgate_assert 02 python-archive tools/gate/spec-support/live-fetch.pyar assert-02-python-01
