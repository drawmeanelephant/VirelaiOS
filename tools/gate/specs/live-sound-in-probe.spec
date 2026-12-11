# live-sound-in-probe.spec -- M118a (issue #2479): the `--sound-in` probe.
# `--sound-in` attaches VZVirtioSoundDeviceInputStreamConfiguration +
# VZHostAudioInputStreamSource; the guest enumerates INPUT topology via its
# stream-0 PCM_INFO query (VZ does not populate the devcfg stream count, so
# the driver asks the control queue; input is attached at index 0 because
# snd_pcm_probe is hardcoded start_id=0 — no kernel changes on this card).
#
# The flag lives on the SoundInProbe executable (same package, same swift
# build, same ad-hoc entitlements signature): VMRunner's argument loop is a
# flat `arg ==` chain with no extension point, so a VMRunner flag cannot
# exist without editing main.swift, which is held by #2475/#2476. The probe
# legs below boot that binary from python hooks; run 01 pins the stock
# runner's flag-off named refusal and its byte-identical default VM.

vgate_name live-sound-in-probe "M118a virtio-snd input-stream probe"
vgate_repeat 1 BOOTS

vgate_file script.txt <<'EOF'
sound
beep 440 100
EOF

# Run 01 -- flag off, stock VMRunner: no sound flags, so `sound` and `beep`
# answer the guest's named refusal (no virtio-snd device on the bus).
# warm sweep (M131d #2641, ADR 0059): single-leg spec on share=none —
# the leg's evidence is leg-epoch serial markers only, so it converts;
# its first --script-after names a boot marker that D5 re-bases onto
# the post-restore handshake.
vgate_checkpoint sp --
vgate_run 01 --from-checkpoint sp -- --script '$RUN_DIR/script.txt' --script-after 'tasks user-el0 exited status=7' --script-expect 'beep:' --timeout 90

vgate_assert 01 serial-contains 'sound: no virtio-snd device (DID 0x1059 not found on bus 0)'
vgate_assert 01 serial-contains 'error: beep: no virtio-snd device (DID 0x1059 not found on bus 0)'
vgate_assert 01 serial-absent 'sound: ready'

# Flag on -- SoundInProbe --sound-in: the guest's PCM_INFO(0) reports the
# INPUT direction row (dir=1) with VZ's advertised formats/rates/channels,
# and `beep` then refuses honestly — an input stream is not a playable
# output. Observed live on macOS 27.2 (26B5112a): formats=0xa0020
# (S16|S32|FLOAT), rates=0x480 (48k|96k), ch=1..2, dir=1.
vgate_assert 01 python-archive tools/gate/spec-support/live-sound-in-probe.pyar assert-01-python-01

# Flag off on the probe binary itself: no --sound-in, no --sound — the same
# guest answers the same named refusal, proving the flag is what arms the
# input stream rather than the binary always attaching it.
vgate_assert 01 python-archive tools/gate/spec-support/live-sound-in-probe.pyar assert-01-python-02
