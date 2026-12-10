# live-sound-app.spec -- EL0 audio seam on VZ: negotiated sys_audio_info state
# and bounded chunked playback through sys_audio_play.
# JINGLE.BIN remains because this gate asserts the exact 14-note melody's
# per-note byte counts; FART.ELF covers the audio seam but not that content
# fixture. Do not retire this binary as a mere duplicate.
# The chime/control half is covered elsewhere; this spec's distinct evidence is
# the melody content and exact chunk accounting.

vgate_name live-sound-app "M15 A3 EL0 audio seam on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script.txt <<'EOF'
exec JINGLE.BIN
EOF

vgate_file script2.txt <<'EOF'
syscalls
echo sound-app-live-ok
EOF

vgate_run 01 -- --sound --script '$RUN_DIR/script.txt' --script-after 'tasks user-el0 exited status=7' --script2 '$RUN_DIR/script2.txt' --script2-after 'jingle: done' --script2-delay 3 --script-expect 'sound-app-live-ok' --timeout 150

vgate_assert 01 output-contains 'SOUND: virtio-snd attached'
vgate_assert 01 serial-contains 'jingle: info fmt=19 rate=7 ch=2 period=4096 max=65536'
vgate_assert 01 serial-contains 'jingle: done'
vgate_assert 01 serial-contains '42 sys_audio_info calls=1'
vgate_assert 01 serial-contains 'sound-app-live-ok'
vgate_assert 01 serial-absent '[EXC] parking'

vgate_assert 01 python-archive tools/gate/spec-support/live-sound-app.pyar assert-01-python-01
