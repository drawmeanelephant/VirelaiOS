# live-sound-record.spec -- GOREC.ELF records the v1 capture tuple
# (S16/48 kHz/mono, slot 92) to a crash-safe RIFF/WAVE file.
# The no-device boot must fail closed: slot 91 reports ready=0, slot 92
# answers ENXIO, and no file appears. With SoundInProbe armed, host-side
# assertions validate the 44-byte PCM header, recomputed duration, and the
# guest-printed sha256 against share bytes.
# Whether frames arrive depends on host microphone consent, so both honest
# outcomes are pinned: consented byte proof, or bounded ETIMEDOUT with no file.
# Setup checks GOREC.ELF and GOTABWM.ELF.

vgate_name live-sound-record "M118d (#2482) + #4080: GOREC.ELF records N s to WAV via the shared capture pipeline — the host recomputes header, duration and sha256 off the share — and the windowed face picks bounded durations and atomic numbered clip names"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script.txt <<'EOF'
exec GOREC.ELF 2 /host/GOREC/absent.wav
EOF

vgate_setup_python_archive tools/gate/spec-support/live-sound-record.pyar setup-01

# Run 01 -- the stock VM's named refusal. No --sound device on the bus, so
# the capture request answers ENXIO before the tuple is even checked.
# `gorec: done` is the program's own terminal marker (SPEC.md idiom 1),
# printed on the refusal path too.
vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-expect 'gorec: done' --timeout 90

vgate_assert 01 serial-contains 'exec: loaded GOREC.ELF'
vgate_assert 01 serial-contains 'gorec: cap ready=0'
vgate_assert 01 serial-contains 'gorec: refused ENXIO at=0 of=192000'
vgate_assert 01 serial-contains 'gorec: done'
vgate_assert 01 serial-absent 'gorec: wrote'
vgate_assert 01 serial-absent '[EXC] parking'

# A refused record leaves nothing behind on the share — the guest's file
# channel is the second reporter, and its silence must agree with serial.
vgate_assert 01 python-archive tools/gate/spec-support/live-sound-record.pyar assert-01-python-01

# Run 02 -- M122c (#2572) + #4080: a BARE `exec GOREC.ELF` is the
# launcher's click. It must open the windowed view — `gorec: view open id=`
# on serial — never fall to the usage line. The injected `1,r,escape`
# chooses the 1 s preset, records against the no-audio ENXIO refusal, and
# closes. With CLIP.WAV already occupied the pre-capture scan hint must be CLIP-2.WAV
# and the seed must survive byte-for-byte: the live leg honestly proves choice,
# not publication, because this boot has no capture device. The leg boots
# the seat like its sibling bare-launch legs: GOTABWM.ELF on the share, a
# scanout for the compositor, and the exec held until `gotabwm: mode live`.
vgate_file script-view.txt <<'EOF'
exec GOREC.ELF
EOF

vgate_file clipseed.expected <<'EOF'
seeded clip - do not overwrite
EOF

vgate_run 02 -- --screen '$RUN_DIR/screen-02' --input --via-virtio --script '$RUN_DIR/script-view.txt' --script-after 'gotabwm: mode live' --input-chords '1,r,escape' --input-chords-after 'gorec: view open id=' --script-expect 'gorec: done' --timeout 180

vgate_assert 02 serial-contains 'gotabwm: mode live'
vgate_assert 02 serial-contains 'exec: loaded GOREC.ELF'
vgate_assert 02 serial-contains 'gorec: view open id='
vgate_assert 02 serial-contains 'gorec: duration seconds=1'
vgate_assert 02 serial-contains 'gorec: clip scan /host/GOREC/CLIP-2.WAV'
vgate_assert 02 serial-contains 'gorec: cap ready=0'
vgate_assert 02 serial-contains 'gorec: refused ENXIO at=0 of=96000'
vgate_assert 02 serial-contains 'gorec: done'
vgate_assert 02 share-equals GOREC/CLIP.WAV clipseed.expected
vgate_assert 02 serial-absent 'gorec: wrote'
vgate_assert 02 serial-absent 'gorec: window refused'
vgate_assert 02 serial-absent 'gorec: usage:'
vgate_assert 02 serial-absent '[EXC] parking'

# The capture leg -- SoundInProbe --sound-in --share: the input stream at
# index 0, the VirtioFS share as exec's app source and the WAV's /host. The
# guest takes 2 s of the v1 tuple (192000 B = 3 bounded slot-92 calls) and
# publishes through WriteFileSafe. A consented host lands a file the host
# re-verifies byte for byte; a denied host prints the bounded ETIMEDOUT and
# the share stays empty — never a hang, never a truncated WAV.
vgate_assert 01 python-archive tools/gate/spec-support/live-sound-record.pyar assert-01-python-02
