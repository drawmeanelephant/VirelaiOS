# live-doom-sound.spec -- class-B gate (M130d, #2621, ADR 0058): DOOM's WAD
# PCM sound-effect lumps reach sys_audio. Sibling doom-engine builds DOOM.ELF;
# the engine's vl_sound module decodes DMX lumps, mixes channels, resamples to
# the negotiated tuple, and streams bounded periods through the slot-43 bit-63
# mixer ABI. Scripted input fires the weapon (ctrl-x); serial markers prove a
# decoded ds* lump rode real PCM bytes through the seat's counters. A second
# soundless run proves the named refusals (no device, no music synth).
#
# Nothing GPL lands in this repo or image: the resolver exports the pinned
# doom-engine commit into a fresh build tree, builds DOOM.ELF there, verifies
# the shareware doom1.wad sha256, and stages both into the RUN share.
vgate_name live-doom-sound "M130d: DOOM sfx -> sys_audio; music refused by name"
vgate_share arm
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_setup_python_archive tools/gate/spec-support/live-doom-sound.pyar setup-01

vgate_file script.txt <<'EOF'
exec DOOM.ELF -iwad doom1.wad -warp 1 1
EOF

vgate_file script-poke.txt <<'EOF'
echo rx-doomsnd-poke
EOF

vgate_file script-done.txt <<'EOF'
echo rx-doomsnd-done
EOF

# exec-order: assert-proven -- the --sound leg. --input-key 3 ('f', HID usage 0x09) posts a
# keyDown with no keyUp at f=140 — DOOM fires while the fire key is HELD,
# so a held 'f' refires the pistol for the rest of the run: deterministic
# dspistol lumps -> channel -> mixed period -> seat queue -> device. (A
# ctrl-x chord tap was observed to produce no attack — the tap's down/up
# pair can land inside one event-drain window, 2026-10-19. --input-key is
# a single flag, so the held 'w' from M130c is dropped here; the turn/use
# chords stay.)
# Poke/done scripts pace the console while the run continues.
vgate_run 01 -- \
    --sound \
    --screen '$RUN_DIR/doomsnd-screen' \
    --input-key 3 --input-key-after 'vldoom: f=140' \
    --input-chords 'left,space' --input-chords-after 'vldoom: f=210' \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script-poke.txt' --script2-after 'vldoom: f=245' \
    --script3 '$RUN_DIR/script-done.txt' --script3-after 'vldoom: f=315' \
    --script-expect 'rx-doomsnd-done' --timeout 240

vgate_assert 01 output-contains 'SOUND: virtio-snd attached'
vgate_assert 01 serial-contains 'exec: loaded DOOM.ELF'
vgate_assert 01 serial-contains 'vldoom: level'
# the seat opened on the negotiated tuple
vgate_assert 01 serial-contains 'vldoom: snd fmt='
# a real WAD ds* lump decoded and bound to a channel
vgate_assert 01 serial-contains 'vldoom: sfx ds'
# the named music refusal (no synthesizer on this platform)
vgate_assert 01 serial-contains 'vldoom: music unsupported'
vgate_assert 01 serial-contains 'vldoom: key dn hid=0x09 doom=0xa3'
vgate_assert 01 serial-contains 'rx-doomsnd-done'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'

# The acceptance identity: after the fire chord, a pcm counter line reports
# submitted > 0 (periods accepted), nonzero > 0 (periods carrying mixed sfx),
# and completed > 0 (the kernel mixer actually played this seat's bytes).
vgate_assert 01 python-archive tools/gate/spec-support/live-doom-sound.pyar assert-01-python-01

# The soundless twin: no --sound device. DOOM still boots, reaches the level,
# and the module names its refusal instead of pretending to play.
vgate_run 02 -- \
    --screen '$RUN_DIR/doomsnd-screen-nodev' \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script-poke.txt' --script2-after 'vldoom: f=105' \
    --script3 '$RUN_DIR/script-done.txt' --script3-after 'vldoom: f=140' \
    --script-expect 'rx-doomsnd-done' --timeout 180

vgate_assert 02 serial-contains 'vldoom: level'
vgate_assert 02 serial-contains 'vldoom: snd nodev'
vgate_assert 02 serial-contains 'vldoom: music unsupported'
vgate_assert 02 serial-contains 'vldoom: f=140 t='
vgate_assert 02 serial-absent 'vldoom: snd fmt='
vgate_assert 02 serial-absent 'vldoom: sfx ds'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'
