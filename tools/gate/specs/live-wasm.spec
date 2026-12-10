# live-wasm.spec -- M35 W2+W3+W4+W5 + rustc cross-language app in-guest

vgate_name live-wasm "M35 W2+W3+W4+W5 + rustc nl in-guest"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file hello.c <<'EOF'
__attribute__((import_module("env"), import_name("exit")))
__attribute__((noreturn)) void exit(int status);
__attribute__((import_module("env"), import_name("write")))
int write(int fd, const void *buf, unsigned long n);
void _start(void) {
    write(1, "hello, wasm!\n", 13);
    exit(55);
}
EOF

vgate_file script1.txt <<'EOF'
exec WASM.BIN FLOATAPP.WASM
echo rx-w4-float
exec WASM.BIN FILEAPP.WASM
echo rx-w3-file
exec WASM.BIN HELLO.WASM
echo rx-wasm-hello
exec WASM.BIN WC.WASM
echo rx-w5-wc
exec WASM.BIN TRIO.WASM
echo rx-m70e-trio
exec WASM.BIN WINAPP.WASM
echo rx-w3-win
EOF

vgate_file script2.txt <<'EOF'
dui
echo rx-w3-dui
dui raise 2
echo rx-w3-raised
dui move 2 100 100
echo rx-w3-moved
dui raise 2
echo rx-w3-raised2
dui move 2 100 100
echo rx-w3-moved2
dui raise 2
echo rx-w3-raised3
dui
echo rx-w3-dui
echo rx-wasm-ok
EOF

vgate_file script3.txt <<'EOF'
dui close 2
echo rx-w3-closed
exec WASM.BIN NL.WASM
echo rx-rust-nl
EOF

vgate_setup_python_archive tools/gate/spec-support/live-wasm.pyar setup-01

vgate_run 01 -- --display --screen '$RUN_DIR/gpu-screen' --script '$RUN_DIR/script1.txt' --script-after "tasks user-el0 exited status=7" --script2 '$RUN_DIR/script2.txt' --script2-after "w3: win ok" --script3 '$RUN_DIR/script3.txt' --script3-after "rx-wasm-ok" --screenshot-after "rx-wasm-ok" --timeout 120

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'hello, wasm!'
vgate_assert 01 serial-contains 'tasks user-exec exited status=55'
vgate_assert 01 serial-contains 'rx-wasm-hello'
vgate_assert 01 serial-contains 'w3: win open='
vgate_assert 01 serial-contains 'w3: win ok'
# M70e (#1457): the v2 module ran under §9.2 admission (its row was generated
# from the delivered bytes above), and its file/window/timer results are the
# kernel's answers: 40 bytes read, the geometry read BACK through win_get,
# and the longest-timer arm cancelled before it can fire.
vgate_assert 01 serial-contains 'trio: bytes=40'
vgate_assert 01 serial-contains 'trio: win rect=40,40,96,48'
vgate_assert 01 serial-contains 'trio: timers armed=1 canceled=1'
vgate_assert 01 serial-contains 'trio: ok'
vgate_assert 01 serial-contains 'tasks user-exec exited status=40'
vgate_assert 01 serial-contains 'rx-m70e-trio'
# The winapp now holds its window open (polling win_query) until script3's
# `dui close 2` releases it (issue #1020: the old spin-count hold collapsed
# to milliseconds once the interpreter outgrew its calibration, so the
# window died before script2 ever ran). The dui row assert pins the FULL
# live row — comma-form rect (the dui dump form), registry index 4 after
# the four fixed surfaces, owner NOT pinned (pid varies with the burst).
vgate_assert 01 serial-contains 'dui[4]: user user rect=100,100,96,48'
vgate_assert 01 serial-contains 'dui close: closed=2'
vgate_assert 01 serial-contains 'tasks user-exec exited status=21'
vgate_assert 01 serial-contains 'rect=100,100,96,48'
vgate_assert 01 serial-contains 'tasks user-exec exited status=512'
vgate_assert 01 serial-contains 'w3-filerocks!!!'
vgate_assert 01 serial-contains 'tasks user-exec exited status=590'
vgate_assert 01 serial-contains 'mC 100000 = 212.00'
vgate_assert 01 serial-contains 'bits64 c2f 21.50 = 4051accccccccccd'
vgate_assert 01 serial-contains 'f2c 98.60 = 37.00'
vgate_assert 01 serial-contains 'f32 f2c -4.00 = -20.00'
vgate_assert 01 serial-contains 'sext chk = -66'
vgate_assert 01 serial-contains 'rx-w4-float'
vgate_assert 01 serial-contains '  8  32 320 /host/WC.TXT'
vgate_assert 01 serial-contains 'tasks user-exec exited status=320'
vgate_assert 01 serial-contains 'rx-w5-wc'
vgate_assert 01 serial-contains '     1  w5 wc capstone fixture'
vgate_assert 01 serial-contains '     3  long-token-0001-abcdefghijklmnopqrstuvwxyz-this-token-is-longer-than-the-64-byte-reader-buffer-so-the-word-state-must-survive-the-chunk-seam'
vgate_assert 01 serial-contains '     7    leading spaces too'
vgate_assert 01 serial-contains '     8  last line ends with a word'
vgate_assert 01 serial-contains 'tasks user-exec exited status=383'
vgate_assert 01 serial-contains 'rx-rust-nl'
vgate_assert 01 serial-contains 'rx-wasm-ok'
vgate_assert 01 serial-contains 'dui: windows='
vgate_assert 01 serial-contains 'blits='
vgate_assert 01 serial-absent 'wasm: open failed'
vgate_assert 01 serial-absent 'wasm: parse error'
vgate_assert 01 serial-absent 'wasm: validate error'
vgate_assert 01 serial-absent 'wasm: mmap failed'
vgate_assert 01 serial-absent 'wasm: trap'
vgate_assert 01 serial-absent 'wasm: instantiate trap'
vgate_assert 01 serial-absent '[EXC] parking:'

vgate_assert 01 snapshot-archive 'gpu-screen-after' tools/gate/spec-support/live-wasm.pyar assert-01-snapshot-01
