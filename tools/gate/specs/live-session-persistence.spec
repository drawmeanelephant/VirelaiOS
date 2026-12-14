# live-session-persistence.spec — session persistence using the real `just session` mint.
# Setup must call tools/session.sh --provision-only itself: profile, SECRETS/OWNERS rows,
# update pubkey pin, and vlfs formatting are not reconstructed gate-locally.
# The two boot postures intentionally differ: virtio-fs save is save-capable/armed, while
# custom-virtio cvc honestly reports suspend unsupported.
# Both transports must authenticate on the control channel and mount the session-minted VLFS
# at /disk.
# HOST PREREQUISITES: none beyond the gate preamble; missing fork-built GOUPD/AGENTD staging
# is warn-only by design.

vgate_name live-session-persistence "Session profiles: authenticated control and VLFS on both transports, GOEDIT draft recovery after vm.stop"
vgate_share none
vgate_runner_flags -Xswiftc -DSPIKE

# Provision through the session script itself: an absent bundle is minted
# (manifest+config), the share gets every credential row and owner, the
# update trust pin matches the os-update row, and vlfs.img comes out
# formatted. The assertions read names and fields only — never values.
vgate_setup_python_archive tools/gate/spec-support/live-session-persistence.pyar setup-01

# The save-capable boot: the bundle's share rides virtio-fs — the session
# script's --save-capable launch line minus the window. The ctl listener
# must report suspend=armed (validateSaveRestoreSupport accepts this
# device set), the guest must auth, and the session-minted vlfs.img must
# mount and take a journaled write.
vgate_file script-save.txt <<'EOF'
write /disk/S-LIVE.TXT session-vlfs-bytes
vf cat /disk/S-LIVE.TXT
vsock ctl frobnicate
echo save-leg-done
EOF

vgate_run save -- --profile '$RUN_DIR/session.virelaivm' \
  --virtio-fs '$RUN_DIR/session.virelaivm/share' --vsock --vsock-ctl \
  --script '$RUN_DIR/script-save.txt' --script-expect 'save-leg-done' --timeout 90
vgate_assert save output-contains 'VSOCK-CTL: host listener armed port=1209 suspend=armed'
vgate_assert save serial-contains 'vlfs: mounted /disk'
vgate_assert save serial-contains 'write: ok'
vgate_assert save serial-contains 'vf: cat ok bytes='
vgate_assert save serial-count 'vsock-ctl: authed' 1
vgate_assert save serial-contains 'vsock-ctl: reply id=1 ok=false code=unknown_verb'
vgate_assert save serial-absent '[EXC]'

# The default boot: no share flag at all — the profile's devices.share
# arms --cvc-file exactly like a plain `just session`. The ctl channel
# still auths (the row serves on either transport) but suspend answers
# the honest `unsupported`: a custom-virtio share cannot be saved.
vgate_file script-cvc.txt <<'EOF'
vf cat /disk/S-LIVE.TXT
vsock ctl suspend
echo cvc-leg-done
EOF

vgate_run cvc -- --profile '$RUN_DIR/session.virelaivm' --vsock --vsock-ctl \
  --script '$RUN_DIR/script-cvc.txt' --script-expect 'cvc-leg-done' --timeout 90
vgate_assert cvc output-contains 'VSOCK-CTL: host listener armed port=1209 suspend=unsupported'
vgate_assert cvc serial-contains 'vlfs: mounted /disk'
vgate_assert cvc serial-contains 'vsock-ctl: suspend quiesce vlfs=synced'
vgate_assert cvc serial-contains 'vf: cat ok bytes='
vgate_assert cvc serial-count 'vsock-ctl: authed' 1
vgate_assert cvc serial-contains 'vsock-ctl: reply id=1 ok=false code=unsupported'
vgate_assert cvc serial-absent '[EXC]'

vgate_file wm.txt --shared tabwm-init
vgate_file edit.txt --shared goedit-seed
# Keep the crashed editor's lease PID distinct from the next boot's editor.
vgate_file ps.txt <<'EOF'
exec PS.BIN
EOF

vgate_run crash -- --profile '$RUN_DIR/draft.virelaivm' --screen '$RUN_DIR/crash' --via-virtio \
  --script '$RUN_DIR/wm.txt' --script2 '$RUN_DIR/ps.txt' --script2-after 'tabwm: sidebar-rendered' \
  --script3 '$RUN_DIR/edit.txt' --script3-after 'ps: ready' \
  --input-chords 'X,ctrl-shift-o,B,return,ctrl-r,o,l,d,tab,f,r,e,s,h,ctrl-a' --input-chords-after 'goedit: present' \
  --input-chords2 'ctrl-shift-o,C,return,Y,ctrl-shift-o,D,return,Z' --input-chords2-after 'goedit: checkpoint /host/EDIT/B' \
  --script-expect 'goedit: checkpoint /host/EDIT/D' --script-expect-tail 0 --timeout 120
vgate_assert crash output-contains 'vm-stop: state=0'
vgate_assert crash serial-contains 'vlfs: mounted /disk'
vgate_assert crash serial-contains 'goedit: checkpoint /host/EDIT/SEED.TXT'
vgate_assert crash serial-contains "goedit: replace-all 'old' -> 'fresh' n=8192"
vgate_assert crash serial-contains 'goedit: checkpoint /host/EDIT/B'
vgate_assert crash serial-contains 'goedit: checkpoint /host/EDIT/C'
vgate_assert crash serial-contains 'goedit: checkpoint /host/EDIT/D'
vgate_assert crash serial-absent 'goedit: saved '
vgate_assert crash serial-absent 'goedit: close'
vgate_assert crash serial-absent 'goedit OK'
vgate_assert crash capture-equals actual-SEED.TXT SEED.TXT
vgate_assert crash capture-equals actual-B B
vgate_assert crash capture-equals actual-C C
vgate_assert crash capture-equals actual-D D

vgate_file change.txt <<'EOF'
write EDIT/C other
tabwm start
EOF

vgate_run recover -- --profile '$RUN_DIR/draft.virelaivm' --screen '$RUN_DIR/recover' --via-virtio \
  --script '$RUN_DIR/change.txt' --script2 '$RUN_DIR/edit.txt' --script2-after 'tabwm: sidebar-rendered' \
  --input-chords '1,1,1,3,ctrl-s' --input-chords-after 'goedit: banner Draft: SEED.TXT' \
  --input-chords2 'ctrl-shift-pageup,ctrl-shift-s,X,return,ctrl-shift-pageup,ctrl-shift-s,backspace,backspace,backspace,O,U,T,return' \
  --input-chords2-after 'goedit: saved /host/EDIT/C.recovered' \
  --script-expect 'goedit: saved /host/EDIT/SEED.OUT' --timeout 120
vgate_assert recover serial-contains 'vlfs: mounted /disk'
vgate_assert recover serial-contains 'goedit: restored draft /host/EDIT/SEED.TXT'
vgate_assert recover serial-contains 'goedit: restored draft /host/EDIT/B'
vgate_assert recover serial-contains 'goedit: restored draft /host/EDIT/C.recovered'
vgate_assert recover serial-contains 'goedit: banner Draft: D  /host/EDIT/D'
vgate_assert recover serial-contains 'goedit: banner act discard'
vgate_assert recover serial-absent 'goedit: banner Draft deferred:'
vgate_assert recover serial-contains 'goedit: saved /host/EDIT/BX n=90112'
vgate_assert recover capture-equals actual-SEED.OUT SEED.TXT.expected
vgate_assert recover capture-equals actual-BX B.expected
vgate_assert recover capture-equals actual-C.recovered C.expected
vgate_assert recover capture-equals actual-SEED.TXT SEED.TXT
vgate_assert recover capture-equals actual-B B
vgate_assert recover capture-equals actual-C external
vgate_assert recover capture-equals actual-D D

vgate_run relaunch -- --profile '$RUN_DIR/draft.virelaivm' --screen '$RUN_DIR/relaunch' --via-virtio \
  --script '$RUN_DIR/wm.txt' --script2 '$RUN_DIR/edit.txt' --script2-after 'tabwm: sidebar-rendered' \
  --script-expect 'goedit: status line=' --timeout 90
vgate_assert relaunch serial-contains 'vlfs: mounted /disk'
vgate_assert relaunch serial-contains 'goedit: read /host/EDIT/SEED.TXT n=4'
vgate_assert relaunch serial-absent 'goedit: banner Draft:'
