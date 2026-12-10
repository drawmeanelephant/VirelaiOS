# go-fart.spec — FART.ELF sound gate: format negotiation, chunked playback, volume/mute,
# muted-drain identity, note sequencing, and the no-sound-device refusal contract.
# The blip deliberately exceeds the kernel audio_max_len, so vi.AudioPlay chunking is part
# of the proof; kernel sys_audio_play totals are checked as the sum of separate phases.
# `vol over=101 err=EINVAL` is a negative control: silent clamping would print CLAMPED.
# Muted and unmuted submissions use the same buffer; this proves kernel return behavior,
# never device silence (no host waveform capture exists).
# Run 02 boots without --sound: ready=0 and ENXIO are documented success outcomes, not failures.
# HOST PREREQUISITE: setup expects .build/go/FART.ELF and fails honestly when absent.
# exec-order: assert-proven — script markers are gated on the program's `fart: done` vocabulary.

vgate_name go-fart "issue #1327 M58f: a Go app plays a synthesized blip through slot 43 on VZ (and refuses honestly without a device)"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script.txt <<'EOF'
exec FART.ELF
EOF

vgate_file script2.txt <<'EOF'
syscalls
echo go-fart-live-ok
EOF

vgate_file script3.txt <<'EOF'
syscalls
echo go-fart-soundless-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/common.pyar stage-fart-elf

vgate_run 01 -- \
    --sound \
    --script '$RUN_DIR/script.txt' \
    --script-after 'tasks user-el0 exited status=7' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'fart: done' \
    --script2-delay 3 \
    --script-expect 'go-fart-live-ok' --timeout 150

vgate_run 02 -- \
    --script '$RUN_DIR/script.txt' \
    --script-after 'tasks user-el0 exited status=7' \
    --script2 '$RUN_DIR/script3.txt' \
    --script2-after 'fart: done' \
    --script2-delay 3 \
    --script-expect 'go-fart-soundless-ok' --timeout 150

vgate_assert 01 output-contains 'SOUND: virtio-snd attached'
vgate_assert 01 serial-contains 'exec: loaded FART.ELF'
vgate_assert 01 serial-contains 'fart: info fmt=19 rate=7 ch=2 period=4096 max=65536 ready=1'
vgate_assert 01 serial-contains 'fart: blip frames=26400 bytes=211200 played=211200 chunks=52 hash=4173224929'
vgate_assert 01 serial-contains 'fart: done'
vgate_assert 01 serial-contains '42 sys_audio_info calls=1'
vgate_assert 01 serial-contains 'fart: vol over=101 err=EINVAL'
vgate_assert 01 serial-contains 'fart: vol set=40 echo=40'
vgate_assert 01 serial-contains 'fart: tone frames=12000 bytes=96000 chunks=24 hash=2667358661'
vgate_assert 01 serial-contains 'fart: unmuted played=96000'
vgate_assert 01 serial-contains 'fart: mute on'
vgate_assert 01 serial-contains 'fart: muted played=96000'
vgate_assert 01 serial-contains 'fart: mute off'
vgate_assert 01 serial-absent 'CLAMPED'

# Two of the four notes are pinned with their digests (the ends of the arpeggio); the python
# block checks all four and their totals, so a middle note cannot drift unnoticed.
vgate_assert 01 serial-contains 'fart: note 1 f=262 dur=250 chunks=24 played=96000 hash=2033131025'
vgate_assert 01 serial-contains 'fart: note 2 f=330 dur=250 chunks=24 played=96000'
vgate_assert 01 serial-contains 'fart: note 3 f=392 dur=250 chunks=24 played=96000'
vgate_assert 01 serial-contains 'fart: note 4 f=523 dur=250 chunks=24 played=96000 hash=3291073141'
vgate_assert 01 serial-contains 'fart: seq notes=4 frames=48000 bytes=384000 played=384000 chunks=96'

vgate_assert 01 serial-contains '43 sys_audio_play calls=196'
vgate_assert 01 serial-contains '44 sys_audio_volume calls=2'
vgate_assert 01 serial-contains '45 sys_audio_mute calls=2'
vgate_assert 01 serial-contains 'go-fart-live-ok'
vgate_assert 01 serial-contains 'procs FART.ELF exited status=0'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'

# Run 02 is the negative half: one info call, one refused play call, exit 0.
vgate_assert 02 serial-contains 'exec: loaded FART.ELF'
vgate_assert 02 serial-contains 'fart: info fmt=255 rate=255 ch=0 period=4096 max=65536 ready=0'
vgate_assert 02 serial-contains 'fart: no audio device (ENXIO); soundless VM, nothing to fart'
vgate_assert 02 serial-contains 'fart: done'
vgate_assert 02 serial-contains '42 sys_audio_info calls=1'
vgate_assert 02 serial-contains '43 sys_audio_play calls=1'
# A soundless VM must not touch the controls either: the app's whole vol/mute phase is behind
# the ready=1 check, and this is where that is observed rather than assumed.
vgate_assert 02 serial-contains '44 sys_audio_volume calls=0'
vgate_assert 02 serial-contains '45 sys_audio_mute calls=0'
vgate_assert 02 serial-contains 'go-fart-soundless-ok'
vgate_assert 02 serial-contains 'procs FART.ELF exited status=0'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'

vgate_assert 01 python-archive tools/gate/spec-support/go-fart.pyar assert-01-python-01
