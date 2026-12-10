# go-snap.spec -- GOSNAP named snapshots, consent-gated restore/rm, crash auto-snapshots, and named-store retention eviction on one minted profile.
# Save-capable legs attach the share by virtio-fs because custom-virtio shares fail validateSaveRestoreSupport.
# Each scripted phase has exactly one `exec GOSNAP.ELF`: monitor exec is asynchronous, bursts interleave, and a GOSH parent can die execing a third child.
# Marker-gated phases are therefore mandatory ordering, not style.
# The clipboard is the RAM witness across restore: pre-save content must survive the rewind and the post-save set must disappear.
# Missing `confirm` must leave both snapshot bytes and staged restore state untouched, while `..` is rejected locally before the wire.
# Crash recovery depends on the released-mirror hook seeing status=137, parking CRASH0, writing the one-shot offer, and re-execing into the pre-crash blob.
# Retention eviction must drop oldest unpinned snapshots while the pinned survivor remains restorable.
# Restore legs accept either the full restored transcript or `restore refused code=12`; that VZErrorDomain saturation is the named host bound.

vgate_name go-snap "M115e #2464: GOSNAP.ELF named snapshots — ls/save/restore/rm, consent-gated, staged --resume restore; #3369 named-store cap eviction + pin"
vgate_share none

# The offer run never saves, so a cv device is legal there; the crash run stays pure-VZ because
# its vzsave refuses cv.
vgate_runner_flags -Xswiftc -DSPIKE

# The profile is minted INSIDE the setup hook (hooks precede every run) — same shape as
# live-suspend-resume: the credential and the app land on the bundle's own share; devices.share
# is flipped OFF in config.json so the profile boots WITHOUT the cvc-file attachment a save
# cannot survive — the boot runs pass --virtio-fs instead.
vgate_setup_python_archive tools/gate/spec-support/go-snap.pyar setup-01

vgate_run setup -- --profile '$RUN_DIR/prof.virelaivm' --profile-init --timeout 60
vgate_assert setup output-contains 'profile: loaded'

# ops-a: ls empty, save BASE, ls lists it
vgate_file a1.txt <<'EOF'
clip snap-clip-1
exec GOSNAP.ELF ls
EOF
vgate_file a2.txt <<'EOF'
exec GOSNAP.ELF save BASE
EOF
vgate_file a3.txt <<'EOF'
exec GOSNAP.ELF ls
clip snap-clip-2
EOF

vgate_run ops-a -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --vsock --vsock-ctl \
  --script '$RUN_DIR/a1.txt' \
  --script2 '$RUN_DIR/a2.txt' --script2-after 'gosnap: ls n=0' \
  --script3 '$RUN_DIR/a3.txt' --script3-after 'gosnap: save BASE ok' \
  --script-expect 'gosnap: ls n=1' --timeout 240
vgate_assert ops-a serial-contains 'vsock: ready did=0x1053'
vgate_assert ops-a output-contains 'VSOCK-CTL: host listener armed port=1209'
vgate_assert ops-a output-contains 'VSOCK-CTL: snapshot=armed restore=armed'
vgate_assert ops-a serial-contains 'gosnap: ls n=0'
vgate_assert ops-a serial-contains 'vsock-ctl: authed'
vgate_assert ops-a serial-contains 'vsock-ctl: reply id=1 ok=true'
vgate_assert ops-a output-contains 'VSOCK-CTL: snapshot saved BASE.vzsave'
vgate_assert ops-a output-contains 'VSOCK-CTL: reply ok=true verb=snapshot'
vgate_assert ops-a output-contains 'VSOCK-CTL: snapshot resumed'
vgate_assert ops-a serial-contains 'gosnap: save BASE ok'
vgate_assert ops-a serial-contains 'gosnap: snap name=BASE bytes='
vgate_assert ops-a serial-absent '[EXC]'

# ops-b: exists refusal, name grammar, consent ask on rm
vgate_file b1.txt <<'EOF'
exec GOSNAP.ELF save BASE
EOF
vgate_file b2.txt <<'EOF'
exec GOSNAP.ELF save ..
EOF
vgate_file b3.txt <<'EOF'
exec GOSNAP.ELF rm BASE
EOF

vgate_run ops-b -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --vsock --vsock-ctl \
  --script '$RUN_DIR/b1.txt' \
  --script2 '$RUN_DIR/b2.txt' --script2-after 'gosnap: save BASE refused exists' \
  --script3 '$RUN_DIR/b3.txt' --script3-after 'gosnap: save .. refused name_rejected' \
  --script-expect 'gosnap: rm BASE refused consent_required' --timeout 240
vgate_assert ops-b serial-contains 'vsock-ctl: reply id=1 ok=false code=exists'
vgate_assert ops-b serial-contains 'gosnap: save BASE refused exists'
vgate_assert ops-b serial-contains 'gosnap: save .. refused name_rejected'
vgate_assert ops-b serial-contains 'gosnap: consent rm BASE'
vgate_assert ops-b serial-contains 'gosnap: rm BASE refused consent_required'
vgate_assert ops-b serial-absent '[EXC]'
vgate_assert ops-b python-archive tools/gate/spec-support/go-snap.pyar assert-ops-b-python-01

# ops-c: consent ask on restore, staged restore, consent'd rm
vgate_file c1.txt <<'EOF'
exec GOSNAP.ELF restore BASE
EOF
vgate_file c2.txt <<'EOF'
exec GOSNAP.ELF restore BASE confirm
EOF
vgate_file c3.txt <<'EOF'
exec GOSNAP.ELF rm BASE confirm
EOF

vgate_run ops-c -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --vsock --vsock-ctl \
  --script '$RUN_DIR/c1.txt' \
  --script2 '$RUN_DIR/c2.txt' --script2-after 'gosnap: restore BASE refused consent_required' \
  --script3 '$RUN_DIR/c3.txt' --script3-after 'gosnap: restore BASE staged' \
  --script-expect 'gosnap: rm BASE ok' --timeout 240
vgate_assert ops-c serial-contains 'gosnap: consent restore BASE'
vgate_assert ops-c serial-contains 'gosnap: restore BASE refused consent_required'
vgate_assert ops-c output-contains 'VSOCK-CTL: restore staged name=BASE'
vgate_assert ops-c serial-contains 'gosnap: restore BASE staged'
vgate_assert ops-c serial-contains 'gosnap: rm BASE ok'
vgate_assert ops-c serial-absent '[EXC]'
vgate_assert ops-c python-archive tools/gate/spec-support/go-snap.pyar assert-ops-c-python-01

# ld: the restore drill
# --resume reads the staged copy (BASE's image), the guest resumes inside `gosnap save BASE`,
# the stale ctl session ends, and `clip` reads the PRE-snapshot clipboard — snap-clip-2 was set
# only after the save, so a restored machine proves the rewind.
vgate_file ld.txt <<'EOF'
clip
echo gosnap-ld-done
EOF

vgate_run ld -- --resume '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --vsock --vsock-ctl \
  --script-after 'vsock-ctl: closed' --script '$RUN_DIR/ld.txt' \
  --script-expect 'gosnap-ld-done' --timeout 120
vgate_allow_rc ld 0 1
vgate_assert ld output-contains 'SUSPEND-RESUME: armed state='
vgate_assert ld python-archive tools/gate/spec-support/go-snap.pyar assert-ld-python-01

vgate_file crash1.txt <<'EOF'
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF
vgate_file crash2.txt <<'EOF'
dui focus 0
exec GOTABAPP.ELF
EOF
vgate_file crash3.txt <<'EOF'
kill GOTABAPP.ELF
EOF

vgate_run crash -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --vsock --vsock-ctl --screen '$RUN_DIR/screen' --input \
  --script '$RUN_DIR/crash1.txt' \
  --script2 '$RUN_DIR/crash2.txt' --script2-after 'gotabwm: win focus' \
  --script3 '$RUN_DIR/crash3.txt' --script3-after 'gotabwm: state save id=' \
  --script-expect 'gotabapp: state restored' --script-expect-tail 3 --timeout 300

vgate_assert crash serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert crash serial-contains 'gotabapp: declare accepted'
vgate_assert crash serial-contains 'gotabwm: state save id='
vgate_assert crash serial-contains 'GOTABAPP.ELF exited status=137'
vgate_assert crash serial-contains 'gotabwm: crash id='
vgate_assert crash serial-contains 'status=137'
vgate_assert crash serial-contains 'gotabwm: crashsnap save CRASH0 ok'
vgate_assert crash output-contains 'VSOCK-CTL: snapshot saved CRASH0.vzsave'
vgate_assert crash serial-contains 'gotabwm: crash restart GOTABAPP.ELF'
vgate_assert crash serial-contains 'gotabapp: state restored len=30'
vgate_assert crash serial-absent 'gotabapp: state mismatch'
vgate_assert crash serial-absent '[EXC]'
vgate_assert crash python-archive tools/gate/spec-support/go-snap.pyar assert-crash-python-01

vgate_file offer1.txt <<'EOF'
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF
vgate_file offer2.txt <<'EOF'
echo rx-crash-offer-ok
EOF

vgate_run offer -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --vsock --vsock-ctl --screen '$RUN_DIR/screen' --input \
  --script '$RUN_DIR/offer1.txt' \
  --pointer-virtio '112,702,c' \
  --pointer-virtio-after 'gotabwm: notify paint' \
  --script2 '$RUN_DIR/offer2.txt' --script2-after 'gotabwm: crashsnap restore CRASH0 ok' \
  --script-expect 'rx-crash-offer-ok' --timeout 300

vgate_assert offer serial-contains 'gotabwm: registered'
vgate_assert offer serial-contains 'gotabwm: crashsnap offer CRASH0'
vgate_assert offer serial-contains 'gotabwm: notify paint'
vgate_assert offer serial-contains 'gotabwm: notify dismiss'
vgate_assert offer serial-contains 'gotabwm: crashsnap restore CRASH0 ok'
vgate_assert offer output-contains 'VSOCK-CTL: restore staged name=CRASH0'
vgate_assert offer serial-contains 'rx-crash-offer-ok'
vgate_assert offer serial-absent '[EXC]'
vgate_assert offer python-archive tools/gate/spec-support/go-snap.pyar assert-offer-python-01

vgate_file ldc.txt <<'EOF'
echo rx-crash-ld-done
EOF

vgate_run ld-crash -- --resume '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --vsock --vsock-ctl --screen '$RUN_DIR/screen' --input \
  --script-after 'vsock-ctl: closed' --script '$RUN_DIR/ldc.txt' \
  --script-expect 'gotabapp: state restored' --timeout 180
vgate_allow_rc ld-crash 0 1
vgate_assert ld-crash output-contains 'SUSPEND-RESUME: armed state='
vgate_assert ld-crash python-archive tools/gate/spec-support/go-snap.pyar assert-ld-crash-python-01

# Pure-VZ like crash: the run's own `gosnap save` must survive validateSaveRestoreSupport, so no
# cv input rides along — the leg needs none (monitor execs only).

vgate_file win1.txt <<'EOF'
set GOMAXPROCS=1
wm
exec GOTABWM.ELF
EOF
vgate_file win2.txt <<'EOF'
exec GOSNAP.ELF
EOF
vgate_file win3.txt <<'EOF'
exec GOSNAP.ELF save WINBASE
EOF

vgate_run windowed -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --vsock --vsock-ctl --screen '$RUN_DIR/screen-win' --input \
  --script '$RUN_DIR/win1.txt' \
  --script2 '$RUN_DIR/win2.txt' --script2-after 'gotabwm: win focus' \
  --script3 '$RUN_DIR/win3.txt' --script3-after 'gosnap: ready n=1' \
  --script-expect 'gosnap: ls n=2' --timeout 300

vgate_assert windowed serial-contains 'gotabwm: registered'
vgate_assert windowed serial-contains 'gosnap: open id='
vgate_assert windowed serial-contains 'gosnap: declare accepted'
vgate_assert windowed serial-contains 'gosnap: present'
vgate_assert windowed serial-contains 'gosnap: ready n=1'
vgate_assert windowed serial-contains 'gosnap: snap name=CRASH0 bytes='
vgate_assert windowed serial-contains 'gosnap: save WINBASE ok'
vgate_assert windowed serial-contains 'gosnap: snap name=WINBASE bytes='
vgate_assert windowed serial-contains 'gosnap: ls n=2'
vgate_assert windowed serial-absent '[EXC]'
vgate_assert windowed python-archive tools/gate/spec-support/go-snap.pyar assert-windowed-python-01

# The seat execs GOSNAP.ELF (no Snapshots tab is open), which opens, declares and lists. cv
# input is legal here exactly like offer: the run never saves.

vgate_file pwr1.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
wm
exec GOTABWM.ELF
EOF
vgate_file pwr2.txt <<'EOF'
echo rx-gosnap-pwr-ok
EOF

vgate_run pwr -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --cvc-file '$RUN_DIR/prof.virelaivm/share' \
  --vsock --vsock-ctl --screen '$RUN_DIR/screen-pwr' --input \
  --script '$RUN_DIR/pwr1.txt' \
  --pointer-virtio '338,702,c;308,655,c' \
  --pointer-virtio-after 'gotabwm: win focus' \
  --script2 '$RUN_DIR/pwr2.txt' --script2-after 'gosnap: ready n=' \
  --script-expect 'rx-gosnap-pwr-ok' --timeout 300

vgate_assert pwr serial-contains 'gotabwm: power open'
vgate_assert pwr serial-contains 'gotabwm: power snapshot exec GOSNAP.ELF'
vgate_assert pwr serial-contains 'gosnap: open id='
vgate_assert pwr serial-contains 'gosnap: declare accepted'
vgate_assert pwr serial-contains 'gosnap: present'
vgate_assert pwr serial-contains 'gosnap: snap name='
vgate_assert pwr serial-contains 'gosnap: ready n='
vgate_assert pwr serial-contains 'rx-gosnap-pwr-ok'
vgate_assert pwr serial-absent '[EXC]'

vgate_file st1.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
wm
exec GOTABWM.ELF
EOF
vgate_file st2.txt <<'EOF'
exec GOSNAP.ELF
EOF
vgate_file st3.txt <<'EOF'
echo rx-gosnap-state-ok
EOF

vgate_run winstate -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --cvc-file '$RUN_DIR/prof.virelaivm/share' \
  --vsock --vsock-ctl --screen '$RUN_DIR/screen-state' --via-virtio \
  --script '$RUN_DIR/st1.txt' \
  --script2 '$RUN_DIR/st2.txt' --script2-after 'gotabwm: win focus' \
  --input-chords 'down,w,ctrl-shift-w,ctrl-shift-t' \
  --input-chords-after 'gosnap: ready n=2' \
  --script3 '$RUN_DIR/st3.txt' --script3-after 'gosnap: state restored ' \
  --script-expect 'rx-gosnap-state-ok' --timeout 300

vgate_assert winstate serial-contains 'gotabwm: registered'
vgate_assert winstate serial-contains 'exec: loaded GOSNAP.ELF'
vgate_assert winstate serial-contains 'gosnap: open id='
vgate_assert winstate serial-contains 'gosnap: declare accepted'
vgate_assert winstate serial-contains 'gosnap: snap name=CRASH0 bytes='
vgate_assert winstate serial-contains 'gosnap: ready n=2'
vgate_assert winstate serial-contains 'gotabwm: state ask id='
vgate_assert winstate serial-contains 'gosnap: state saved sel=CRASH0 field=w'
vgate_assert winstate serial-contains 'gotabwm: state save id='
vgate_assert winstate serial-contains 'gotabwm: tab close id='
vgate_assert winstate serial-contains 'gotabwm: reopen GOSNAP.ELF'
vgate_assert winstate serial-contains 'gotabwm: state restore id='
vgate_assert winstate serial-contains 'gosnap: state restored sel=CRASH0 field=w'
vgate_assert winstate serial-contains 'rx-gosnap-state-ok'
vgate_assert winstate serial-absent 'gosnap: state refused'
vgate_assert winstate serial-absent 'gotabwm: state drop'
vgate_assert winstate serial-absent '[EXC]'

vgate_file cap1.txt <<'EOF'
vsock ctl snapshot CAP0
vsock ctl snapshot CAP1
vsock ctl snapshot CAP2
vsock ctl snapshot CAP3
vsock ctl snapshot CAP4
vsock ctl snapshot CAP5
clip cap-witness-6
vsock ctl snapshot CAP6
exec GOSNAP.ELF pin CAP6
EOF
vgate_file cap2.txt <<'EOF'
vsock ctl snapshot CAP7
vsock ctl snapshot CAP8
exec GOSNAP.ELF save CAP9
EOF
vgate_file cap3.txt <<'EOF'
exec GOSNAP.ELF restore CAP6 confirm
EOF

vgate_run cap -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --vsock --vsock-ctl \
  --script '$RUN_DIR/cap1.txt' \
  --script2 '$RUN_DIR/cap2.txt' --script2-after 'gosnap: pin CAP6 ok' \
  --script3 '$RUN_DIR/cap3.txt' --script3-after 'gosnap: save CAP9 ok' \
  --script-expect 'gosnap: restore CAP6 staged' --timeout 480

vgate_assert cap serial-contains 'vsock-ctl: reply id=1 ok=true'
vgate_assert cap serial-contains 'gosnap: pin CAP6 ok'
vgate_assert cap output-contains 'VSOCK-CTL: snapshot evicted WINBASE.vzsave'
vgate_assert cap output-contains 'VSOCK-CTL: snapshot evicted CAP0.vzsave'
vgate_assert cap output-contains 'VSOCK-CTL: snapshot evicted CAP1.vzsave'
vgate_assert cap output-contains 'VSOCK-CTL: snapshot saved CAP9.vzsave'
vgate_assert cap serial-contains 'gosnap: evicted CAP1'
vgate_assert cap serial-contains 'gosnap: save CAP9 ok'
vgate_assert cap serial-contains 'gosnap: restore CAP6 staged'
vgate_assert cap serial-absent '[EXC]'
vgate_assert cap python-archive tools/gate/spec-support/go-snap.pyar assert-cap-python-01

vgate_file capld.txt <<'EOF'
clip
echo gosnap-capld-done
EOF

vgate_run capld -- --resume '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --vsock --vsock-ctl \
  --script-after 'vsock-ctl: closed' --script '$RUN_DIR/capld.txt' \
  --script-expect 'gosnap-capld-done' --timeout 180
vgate_allow_rc capld 0 1
vgate_assert capld output-contains 'SUSPEND-RESUME: armed state='
vgate_assert capld python-archive tools/gate/spec-support/go-snap.pyar assert-capld-python-01

vgate_file neg1.txt <<'EOF'
exec GOSH.ELF serial
EOF

vgate_run neg -- --profile '$RUN_DIR/prof.virelaivm' --virtio-fs '$RUN_DIR/prof.virelaivm/share' \
  --vsock --vsock-ctl \
  --script '$RUN_DIR/neg1.txt' \
  --script2 '$RUN_DIR/gosh-neg.bin' --script2-after 'gosh: attached' \
  --script-expect 'neg-done' --timeout 120
vgate_assert neg serial-contains 'gosh: attached'
vgate_assert neg serial-contains 'suspend: EACCES'
vgate_assert neg serial-contains 'gosnap: save NEG1 refused EACCES'
vgate_assert neg serial-contains 'gosnap: restore NEG1 refused EACCES'
vgate_assert neg serial-contains 'neg-done'
vgate_assert neg serial-absent 'vsock-ctl: authed'
vgate_assert neg serial-absent 'gosnap: save NEG1 ok'
vgate_assert neg serial-absent 'gosnap: restore NEG1 staged'
vgate_assert neg serial-absent '[EXC]'
vgate_assert neg python-archive tools/gate/spec-support/go-snap.pyar assert-neg-python-01
