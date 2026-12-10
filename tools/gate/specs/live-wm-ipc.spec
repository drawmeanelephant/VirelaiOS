# live-wm-ipc.spec -- M32 WMS7 (issue #627) app<->WM mailbox protocol (WM_RPC) on VZ
# M66c (#1445 retarget, #1485 retirement): the client is NOTE.ELF, the Go
# successor to the Zig notepad, and the Zig binary itself is now GONE. The
# lifecycle vocabulary is shared by design (`note:` mirrors `notepad:`), so the
# assertions below moved by prefix alone. The coverage that app alone had moved
# to GOEDIT.ELF (find/goto, the unsaved-decline contract) or GOCOMP.ELF (its
# clipboard+timer composition); the theme-token boots were retired with it.
#
# HOST PREREQUISITE: bash tools/go/build-note.sh -> .build/go/NOTE.ELF

vgate_name live-wm-ipc "M32 WMS7: app<->WM mailbox protocol (WM_RPC) on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file sB.txt <<'EOF'
exec WMRPC.BIN
EOF

vgate_file script-A.txt <<'EOF'
wnd start
exec NOTE.ELF
EOF

vgate_file s2-A.txt <<'EOF'
exec WMRPC.BIN
echo wmipc-a-go
EOF

vgate_file s3-A.txt <<'EOF'
dui
wm
echo wmipc-a-done
EOF

vgate_setup_python_archive tools/gate/spec-support/common.pyar stage-note-elf

vgate_run B -- --screen '$RUN_DIR/screen' --via-virtio --cvc-snap --script '$RUN_DIR/sB.txt' --script-expect 'wmrpc: no-wm' --timeout 180

vgate_assert B serial-contains 'wmrpc: no-wm'
vgate_assert B serial-absent '[EXC] parking:'

vgate_run A -- --screen '$RUN_DIR/screen' --via-virtio --cvc-snap --script '$RUN_DIR/script-A.txt' --script2 '$RUN_DIR/s2-A.txt' --script2-after 'note: ready' --script2-delay 6 --script3 '$RUN_DIR/s3-A.txt' --script3-after 'wmrpc: done' --script3-delay 8 --script-expect 'wmipc-a-done' --timeout 240

vgate_assert A serial-contains 'wnd: mail kind=1 id=2 seq=1 applied=yes'
vgate_assert A serial-contains 'wnd: mail kind=2 id=2 seq=2 applied=yes title=wm-rpc'
vgate_assert A serial-contains 'wmrpc: raise-ack applied=yes'
vgate_assert A serial-contains 'wmrpc: config-ack applied=yes'
vgate_assert A python-archive tools/gate/spec-support/live-wm-ipc.pyar assert-A-python-01
vgate_assert A serial-contains 'wnd: present'
vgate_assert A serial-absent '[EXC] parking:'
