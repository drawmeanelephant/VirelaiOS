# live-sound-playback.spec -- claim 5877 (Milestone 15 Card A2): PCM playback on VZ.
# The runner boots with --sound and executes `beep 440 300`. The guest drives virtio-snd
# PCM_INFO -> PCM_SET_PARAMS -> PCM_PREPARE -> PCM_START -> TX submission (4096-B
# periods of FLOAT/stereo/48 kHz) -> drain -> PCM_STOP -> PCM_RELEASE.

vgate_name live-sound-playback "M15 A2 PCM playback on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script.txt <<'EOF'
beep 440 300
sound
EOF

vgate_run 01 -- --sound --script '$RUN_DIR/script.txt' --script-after 'tasks user-el0 exited status=7' --script-expect 'beep: ok' --timeout 150

vgate_assert 01 output-contains 'SOUND: virtio-snd attached'
vgate_assert 01 serial-contains 'snd: pre-rearm st=0f'
vgate_assert 01 serial-contains 'beep: info st=0x0000000000008000'
vgate_assert 01 serial-contains 'formats=0x00000000000a0020'
vgate_assert 01 serial-contains 'rates=0x0000000000000480'
vgate_assert 01 serial-contains 'ch=1..2 dir=0'
vgate_assert 01 serial-contains 'beep: params fmt=19 rate=7 ch=2'
vgate_assert 01 serial-contains 'st=0x0000000000008000 prepare=0x0000000000008000 start=0x0000000000008000'
vgate_assert 01 serial-contains 'beep: tx submitted=115200 drained=115200 frames=14400'
vgate_assert 01 serial-contains 'pcm_status=0x0000000000008000'
vgate_assert 01 serial-contains 'beep: stop=0x0000000000008000 release=0x0000000000008000'
vgate_assert 01 serial-contains 'beep: ok'
vgate_assert 01 serial-absent '[EXC] parking'

vgate_assert 01 python-archive tools/gate/spec-support/live-sound-playback.pyar assert-01-python-01

# This is ownership/accounting evidence, not capture or a low-latency guarantee.
vgate_setup_python_archive tools/gate/spec-support/live-sound-playback.pyar setup-01

vgate_file pcm.txt <<'EOF'
exec PCM.BIN
EOF
vgate_file pcm-done.txt <<'EOF'
echo b7-gate-done
EOF

vgate_run stream -- --sound --script '$RUN_DIR/pcm.txt' \
    --script-after 'tasks user-el0 exited status=7' \
    --script2 '$RUN_DIR/pcm-done.txt' --script2-after 'b7: done' \
    --script2-delay 3 --script-expect 'b7-gate-done' --timeout 150
vgate_assert stream output-contains 'SOUND: virtio-snd attached'
vgate_assert stream serial-contains 'b7: bounds=4x4096 backpressure=EAGAIN accepted=16384 copy-rollback=0 legacy=EAGAIN'
vgate_assert stream serial-contains 'b7: cap=4 open5=ENOSPC refused=1 sources=1'
vgate_assert stream serial-contains 'b7: overlap sources=2 peak=4 both-advanced'
vgate_assert stream serial-contains 'b7: peer accepted=65536 submitted=65536 completed=65536 sources=2'
vgate_assert stream serial-contains 'b7: owner exits with queued PCM'
vgate_assert stream serial-contains 'b7: owner-death teardown sources=1 survivor-advances'
vgate_assert stream serial-contains 'b7: underrun counted no-XRUN resume=ok'
vgate_assert stream serial-contains 'b7: continuous accepted=131072 submitted=131072 completed=131072 starts=1 stops=1 releases=1 resets=0'
vgate_assert stream serial-contains 'b7: output only, no capture or low-latency claim'
vgate_assert stream serial-contains 'b7: done'
vgate_assert stream serial-absent 'b7: FAIL'
vgate_assert stream serial-absent 'b7: PANIC'
vgate_assert stream serial-absent '[EXC] parking'
vgate_assert stream serial-absent 'exited status=139'
vgate_assert stream python-archive tools/gate/spec-support/live-sound-playback.pyar assert-stream-python-01

vgate_run absent -- --script '$RUN_DIR/pcm.txt' \
    --script-after 'tasks user-el0 exited status=7' \
    --script2 '$RUN_DIR/pcm-done.txt' --script2-after 'b7: done' \
    --script2-delay 3 --script-expect 'b7-gate-done' --timeout 150
vgate_assert absent serial-contains 'b7: NO AUDIO DEVICE (ENXIO), playback refused'
vgate_assert absent serial-contains 'b7: done'
vgate_assert absent serial-contains 'procs PCM.BIN exited status=0'
vgate_assert absent serial-absent 'b7: continuous'
vgate_assert absent serial-absent 'b7: FAIL'
vgate_assert absent serial-absent 'b7: PANIC'
vgate_assert absent serial-absent '[EXC] parking'

# The accounting asserts are the card's: the seat's counters must equal the file's expected
# post-resample byte count exactly.
vgate_setup_python_archive tools/gate/spec-support/live-sound-playback.pyar setup-02

vgate_file gosound-open.txt <<'EOF'
exec GOFILES.ELF /host/SND
EOF
vgate_file gosound-peer.txt <<'EOF'
exec PCM.BIN peer
EOF
vgate_file gosound-done.txt <<'EOF'
echo m99c-gate-done
EOF
vgate_file gosound-exec.txt <<'EOF'
exec GOSOUND.ELF /host/SND/TONE.WAV
EOF

# `gosound:` markers print only after the syscall they report.
vgate_run wav -- --sound \
    --screen '$RUN_DIR/gosound-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/gosound-open.txt' \
    --input-chords 'return' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/gosound-peer.txt' \
    --script2-after 'gosound: streaming gen=' \
    --script3 '$RUN_DIR/gosound-done.txt' \
    --script3-after 'gosound: done ' \
    --script-expect 'm99c-gate-done' --timeout 240

vgate_assert wav output-contains 'SOUND: virtio-snd attached'
vgate_assert wav serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert wav serial-contains 'gofiles: list /host/SND n=1'
vgate_assert wav serial-contains 'gofiles: open file TONE.WAV type=audio handler=GOSOUND.ELF'
vgate_assert wav serial-contains 'gofiles: open launched TONE.WAV handler=GOSOUND.ELF pid='

vgate_assert wav serial-contains 'gosound: open id='
vgate_assert wav serial-contains 'gosound: loaded TONE.WAV fmt=pcm16 ch=2 rate=44100 frames=132300'
vgate_assert wav serial-contains 'gosound: out f32 rate=48000 ch=2 frames=144000'
vgate_assert wav serial-contains 'gosound: streaming gen='

vgate_assert wav serial-contains 'b7: peer accepted=65536 submitted=65536 completed=65536 sources=2'
vgate_assert wav serial-contains 'procs PCM.BIN exited status=0'

vgate_assert wav serial-absent 'gosound: refused'
vgate_assert wav serial-absent 'gosound: no decoder'
vgate_assert wav serial-absent 'gosound: drain failed'
vgate_assert wav serial-absent 'gosound: stream err'
vgate_assert wav serial-absent 'gofiles: open refused'
vgate_assert wav serial-absent 'gofiles: open launch refused'
vgate_assert wav serial-absent 'b7: FAIL'
vgate_assert wav serial-absent '[EXC] parking'
vgate_assert wav serial-absent 'exited status=139'
vgate_assert wav serial-contains 'm99c-gate-done'

# The counter identity, recomputed from the fixture rather than pinned: the resampler's output
# frame count is ceil(in*48000/44100), the seat must report accepted == submitted == completed
# == frames * 8 B (FLOAT stereo), and the overlap must have raised the mixer's concurrent-source
# peak to 2.
vgate_assert wav python-archive tools/gate/spec-support/live-sound-playback.pyar assert-wav-python-01

vgate_run wav-nodev -- \
    --screen '$RUN_DIR/gosound-screen-nodev' \
    --input --via-virtio \
    --script '$RUN_DIR/gosound-exec.txt' \
    --script-expect 'procs GOSOUND.ELF exited status=0' --timeout 120
vgate_assert wav-nodev serial-contains 'gosound: open id='
vgate_assert wav-nodev serial-contains 'gosound: loaded TONE.WAV fmt=pcm16 ch=2 rate=44100 frames=132300'
vgate_assert wav-nodev serial-contains 'gosound: no audio device'
vgate_assert wav-nodev serial-contains 'procs GOSOUND.ELF exited status=0'
vgate_assert wav-nodev serial-absent 'gosound: streaming'
vgate_assert wav-nodev serial-absent 'gosound: refused'
vgate_assert wav-nodev serial-absent '[EXC] parking'

# The staged TONE.WAV is the wav leg's own fixture — the picker's verdict is the probe's, never
# faked.
vgate_file gosound-bare.txt <<'EOF'
exec GOSOUND.ELF
EOF

vgate_run bare -- --sound \
    --screen '$RUN_DIR/bare-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/gosound-bare.txt' \
    --input-chords 'o' \
    --input-chords-after 'gosound: chooser' \
    --input-string $'/host/SND/TONE.WAV\n' \
    --input-string-after 'gosound: pick open' \
    --script-expect 'gosound: done ' --timeout 240

vgate_assert bare output-contains 'SOUND: virtio-snd attached'
vgate_assert bare serial-contains 'exec: loaded GOSOUND.ELF'
vgate_assert bare serial-contains 'gosound: empty (no args)'
vgate_assert bare serial-contains 'gosound: open id='
vgate_assert bare serial-contains 'gosound: chooser'
vgate_assert bare serial-contains 'gosound: pick open /host/SND/TONE.WAV'
vgate_assert bare serial-contains 'gosound: loaded TONE.WAV fmt=pcm16 ch=2 rate=44100 frames=132300'
vgate_assert bare serial-contains 'gosound: out f32 rate=48000 ch=2 frames=144000'
vgate_assert bare serial-contains 'gosound: streaming gen='
vgate_assert bare serial-contains 'gosound: done '
vgate_assert bare serial-absent 'gosound: refused'
vgate_assert bare serial-absent 'gosound: pick cancel'
vgate_assert bare serial-absent 'gosound: no decoder'
vgate_assert bare serial-absent '[EXC] parking'
vgate_assert bare serial-absent 'exited status=139'

vgate_setup_python_archive tools/gate/spec-support/live-sound-playback.pyar setup-03

vgate_file adpcm-open.txt <<'EOF'
exec GOFILES.ELF /host/SND3
EOF

vgate_run wav-adpcm -- --sound \
    --screen '$RUN_DIR/adpcm-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/adpcm-open.txt' \
    --input-chords 'return' \
    --input-chords-after 'gofiles: ready' \
    --script-expect 'gosound: done ' --timeout 240

vgate_assert wav-adpcm output-contains 'SOUND: virtio-snd attached'
vgate_assert wav-adpcm serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert wav-adpcm serial-contains 'gofiles: list /host/SND3 n=1'
vgate_assert wav-adpcm serial-contains 'gofiles: open file ADPCM.WAV type=audio handler=GOSOUND.ELF'
vgate_assert wav-adpcm serial-contains 'gofiles: open launched ADPCM.WAV handler=GOSOUND.ELF pid='

vgate_assert wav-adpcm serial-contains 'gosound: open id='
vgate_assert wav-adpcm serial-contains 'gosound: loaded ADPCM.WAV fmt=ima-adpcm ch=2 rate=22050 frames=67353'
vgate_assert wav-adpcm serial-contains 'gosound: resampler=sinc'
vgate_assert wav-adpcm serial-contains 'gosound: streaming gen='

vgate_assert wav-adpcm serial-absent 'gosound: refused'
vgate_assert wav-adpcm serial-absent 'gosound: no decoder'
vgate_assert wav-adpcm serial-absent 'gosound: drain failed'
vgate_assert wav-adpcm serial-absent 'gosound: stream err'
vgate_assert wav-adpcm serial-absent 'b7: FAIL'
vgate_assert wav-adpcm serial-absent '[EXC] parking'
vgate_assert wav-adpcm serial-absent 'exited status=139'

vgate_assert wav-adpcm python-archive tools/gate/spec-support/live-sound-playback.pyar assert-wav-adpcm-python-01

# The toast chain below is the regression surface: every chord edge must reach the seat (the
# key-marker count assert), and the kind-12 post must paint + play inside the stream.
vgate_setup_python_archive tools/gate/spec-support/live-sound-playback.pyar setup-04

vgate_file script-seat.txt <<'EOF'
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF

vgate_file script-notify.txt <<'EOF'
dui focus 0
set GOMAXPROCS=1
exec GOFILES.ELF /host/NOTIFY
EOF

vgate_file script-snd2.txt <<'EOF'
set GOMAXPROCS=1
exec GOFILES.ELF /host/SND2
EOF

vgate_run wav-toast -- \
    --sound --screen '$RUN_DIR/toast-screen' --input --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-seat.txt' \
    --script2 '$RUN_DIR/script-notify.txt' \
    --script2-after 'gotabwm: notify-sound ready' \
    --script3 '$RUN_DIR/script-snd2.txt' \
    --script3-after 'gofiles: nav declare /host/NOTIFY' \
    --input-string $'\n' --input-string-after 'gofiles: list /host/SND2' \
    --input-chords 'alt-tab,end,end,c,c,home,home,return,p,p,home,home,return,return,p,p' \
    --input-chords-after 'gosound: streaming gen=' \
    --script-expect 'gosound: done ' --timeout 240

vgate_assert wav-toast serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert wav-toast serial-contains 'gotabwm: holding seat'
vgate_assert wav-toast serial-contains 'gotabwm: notify-sound ready bytes='
vgate_assert wav-toast serial-contains 'gofiles: list /host/SND2'
vgate_assert wav-toast serial-contains 'gofiles: open launched LONG.WAV handler=GOSOUND.ELF'
vgate_assert wav-toast serial-contains 'gosound: open id='
vgate_assert wav-toast serial-contains 'gosound: loaded LONG.WAV fmt=pcm16 ch=2 rate=44100 frames=2646000'
vgate_assert wav-toast serial-contains 'gosound: streaming gen='

vgate_assert wav-toast serial-contains 'gofiles: list /host/NOTIFY'
vgate_assert wav-toast serial-contains 'gofiles: pasted SOURCE'
vgate_assert wav-toast serial-contains 'gotabwm: notify id='
vgate_assert wav-toast serial-contains 'gotabwm: notify paint id='
vgate_assert wav-toast serial-contains 'gotabwm: notify-sound played bytes='
vgate_assert wav-toast serial-contains 'gosound: done '
vgate_assert wav-toast python-archive tools/gate/spec-support/live-sound-playback.pyar assert-wav-toast-python-01
vgate_assert wav-toast serial-absent 'gotabwm: notify-sound skipped'
vgate_assert wav-toast serial-absent 'gosound: refused'
vgate_assert wav-toast serial-absent 'gosound: drain failed'
vgate_assert wav-toast serial-absent '[EXC] parking'
vgate_assert wav-toast serial-absent 'exited status=139'

vgate_assert wav-toast python-archive tools/gate/spec-support/live-sound-playback.pyar assert-wav-toast-python-02
