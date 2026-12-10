# C4: actual pinned fart-app pure synth, not the existing Go FART app.
# Independent host-engine WAV bytes, exact limits and finite native PCM.
# exec-order: assert-proven -- every run waits for the application's reap.
# PCM digest proves the submitted buffer, not audible output/capture.

vgate_name live-zig-fart "C4 bounded deterministic native fart-app synthesis"
# M221b (#4050): static scan — the share carries fixtures in and
# evidence/goldens out only; no file-channel transport semantics are the
# behavior under test. The unsupported leg also performs the cross-leg
# evidence sweep, so its sibling dependence stays explicit.
# warm-cold: unsupported (f) its python assert reads every sibling leg's serial log for the fleet-wide receipt sweep (ADR 0059 D7(f))
vgate_share arm-virtiofs
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS
vgate_note "Finite PCM confirmation and native device refusal are reported separately; no audible/capture claim."
vgate_fmt user/zig/fart.zig user/zig/fart_probe.zig user/zig/fart/port.zig user/zig/fart/pcm.zig user/zig/fart/tests.zig user/zig/fart/oracle.zig

vgate_setup_python_archive tools/gate/spec-support/live-zig-fart.pyar setup-01

vgate_file after.txt <<'EOF'
pages
procs
syscalls
echo done-zig-fart
EOF

vgate_run a -- --script '$RUN_DIR/a.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'done-zig-fart' --timeout 90
vgate_run phrase -- --script '$RUN_DIR/phrase.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'done-zig-fart' --timeout 90
vgate_run repeat -- --script '$RUN_DIR/repeat.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'done-zig-fart' --timeout 90
vgate_run breath -- --script '$RUN_DIR/breath.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'done-zig-fart' --timeout 90
vgate_run cluster -- --script '$RUN_DIR/cluster.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'done-zig-fart' --timeout 90
vgate_run seed0 -- --script '$RUN_DIR/seed0.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'done-zig-fart' --timeout 90
vgate_run seed42 -- --script '$RUN_DIR/seed42.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'done-zig-fart' --timeout 90
vgate_run seedmax -- --script '$RUN_DIR/seedmax.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'done-zig-fart' --timeout 90
vgate_run limit -- --script '$RUN_DIR/limit.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'done-zig-fart' --timeout 90
vgate_run input -- --script '$RUN_DIR/input.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/after.txt' --script2-after 'fart-probe: phrase 255 accepted, 256 refused; done' --script2-delay 1 --script-expect 'done-zig-fart' --timeout 90
vgate_run over -- --script '$RUN_DIR/over.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'done-zig-fart' --timeout 90
vgate_run missing -- --script '$RUN_DIR/play.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'done-zig-fart' --timeout 90
vgate_run play -- --sound --cpus 1 --script '$RUN_DIR/play.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'done-zig-fart' --timeout 90
vgate_run play-over -- --sound --script '$RUN_DIR/play-over.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'done-zig-fart' --timeout 90
vgate_run invalid -- --script '$RUN_DIR/invalid.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'done-zig-fart' --timeout 90
vgate_run unsupported -- --script '$RUN_DIR/unsupported.txt' --script-after 'tasks user-el0 reaped' --script2 '$RUN_DIR/after.txt' --script2-after 'tasks user-exec reaped' --script-expect 'done-zig-fart' --timeout 90

vgate_assert a share-equals a.wav goldens/a.wav
vgate_assert phrase share-equals phrase.wav goldens/phrase.wav
vgate_assert repeat share-equals repeat.wav goldens/phrase.wav
vgate_assert breath share-equals breath.wav goldens/breath.wav
vgate_assert cluster share-equals cluster.wav goldens/cluster.wav
vgate_assert seed0 share-equals seed0.wav goldens/seed0.wav
vgate_assert seed42 share-equals seed42.wav goldens/seed42.wav
vgate_assert seedmax share-equals seedmax.wav goldens/seedmax.wav
vgate_assert limit share-equals limit.wav goldens/limit.wav
vgate_assert input share-equals input.wav goldens/input.wav
vgate_assert input share-equals STDOUT.WAV goldens/seed0.wav
vgate_assert input share-contains STDERR.TXT 'fart-synth: wav=20330'
vgate_assert input serial-contains 'fart-probe: OutOfMemory at arena=4194304, reused'
vgate_assert input serial-contains 'fart-probe: phrase 255 accepted, 256 refused; done'
vgate_assert over share-equals PRESERVE.WAV prior-good-output
vgate_assert over serial-contains 'fart-synth: DurationLimit'
vgate_assert missing serial-contains 'fart-synth: NoSoundDevice'
vgate_assert missing serial-contains '43 sys_audio_play calls=0'
vgate_assert play serial-contains '43 sys_audio_play calls=1'
vgate_assert play-over serial-contains 'fart-synth: PlaybackLimit'
vgate_assert play-over serial-contains '43 sys_audio_play calls=0'
vgate_assert invalid serial-contains 'fart-synth: InvalidSeed'
vgate_assert invalid share-equals PRESERVE.WAV prior-good-output
vgate_assert unsupported serial-contains 'fart-synth: UnsupportedOperation'

vgate_assert unsupported python-archive tools/gate/spec-support/live-zig-fart.pyar assert-unsupported-python-01
