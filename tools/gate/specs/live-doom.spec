# live-doom.spec — ADR 0058 DOOM store/install/play acceptance: signed payload, consent, pixels, gameplay, clean exit.
# No GPL bytes enter this repo or image; the pinned sibling doom-engine tree is exported, built, license/WAD-verified, and staged only into the run share.
# Run 02 is the stranger's-app path through fresh consumer, host flintd, STORE, ReleaseCaps ask, GOSET grant; run 03 is gameplay acceptance.
# Bare paths resolve against /host, so `exec DOOM.ELF -iwad doom1.wad` is this gate's store-path equivalent; STORE asset fetch is out of scope.
# Lane ownership is load-bearing: flintd uses 127.0.0.1:4763 (not go-flint's 4749) so this spec cannot kill an unrelated gate.
# HOST PREREQUISITES: setup checks signed stream inputs, FLINT/GOSH/STORE/GOSET ELFs, and flint-server checkout.

vgate_name live-doom "M130c: DOOM runs in-guest, input+frames proven"
vgate_share arm
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 3 BOOTS

vgate_setup_python_archive tools/gate/spec-support/live-doom.pyar setup-01

vgate_file script.txt <<'EOF'
exec DOOM.ELF -iwad doom1.wad -warp 1 1
EOF

vgate_file script-poke.txt <<'EOF'
echo rx-doom-poke
EOF

vgate_file script-done.txt <<'EOF'
echo rx-doom-done
EOF

# Input/snapshot timing is load-bearing: hold 'w' across both snapshots and poke the console
# before f=280 so the composite ships a fresh frame.
vgate_run 01 -- \
    --screen '$RUN_DIR/doom-screen' \
    --snapshot-after 'vldoom: f=175' \
    --snapshot-after 'vldoom: f=280' \
    --input-key 13 --input-key-after 'vldoom: f=140' \
    --input-chords 'left,space,ctrl-x' --input-chords-after 'vldoom: f=210' \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script-poke.txt' --script2-after 'vldoom: f=245' \
    --script3 '$RUN_DIR/script-done.txt' --script3-after 'vldoom: f=315' \
    --script-expect 'rx-doom-done' --timeout 240

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'gpu: setup ok scanout='
vgate_assert 01 serial-contains 'exec: loaded DOOM.ELF'
vgate_assert 01 serial-contains 'boot argc='
vgate_assert 01 serial-contains 'vldoom: win id='
vgate_assert 01 serial-contains 'W_Init: Init WADfiles.'
vgate_assert 01 serial-contains 'vldoom: level'
vgate_assert 01 serial-contains 'vldoom: f=175'
vgate_assert 01 serial-contains 'vldoom: f=280'
vgate_assert 01 serial-contains 'rx-doom-poke'
vgate_assert 01 serial-contains 'vldoom: key dn hid=0x1a doom=0xad'
vgate_assert 01 serial-contains 'vldoom: key dn hid=0x2c doom=0xa2'
vgate_assert 01 serial-contains 'vldoom: key dn hid=0x1b doom=0xa3'
vgate_assert 01 serial-contains 'vldoom: key up hid=0x1b doom=0xa3'
vgate_assert 01 serial-contains 'vldoom: key dn hid=0x50 doom=0xac'
vgate_assert 01 serial-contains 'rx-doom-done'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'

vgate_assert 01 snapshot-archive 'doom-screen-snap-0*.raw' tools/gate/spec-support/live-doom.pyar assert-01-snapshot-01

vgate_assert 01 snapshot-archive 'doom-screen-snap-1*.raw' tools/gate/spec-support/live-doom.pyar assert-01-snapshot-02

# 02: the signed `doom` release installs through STORE on a fresh share and launches to TITLEPIC
vgate_file script-store.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
EOF

vgate_file script2-store.txt <<'EOF'
exec -u0 GOSH.ELF -c "source /host/FLINTJ/E.SH"
EOF

vgate_file script2-accept.txt <<'EOF'
exec -u0 GOSH.ELF -c "source /host/FLINTJ/E3.SH"
EOF

vgate_run 02 -- \
    --via-virtio \
    --screen '$RUN_DIR/doomstore-screen' \
    --snapshot-after 'vldoom: f=70' \
    --cvc-file '$RUN_DIR/doom-store-share' \
    --virtio-fs '$RUN_DIR/doom-store-share' \
    --net '$RUN_DIR/cap-doomstore.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4763:relay --net-tcp-respond-relay 127.0.0.1:4763 \
    --script '$RUN_DIR/script-store.txt' \
    --script2 '$RUN_DIR/script2-store.txt' \
    --script2-after 'VirelaiOS kernel has seized control.' \
    --input-chords 'g,r,a,n,t,s,return,g,r,a,n,t,space,D,O,O,M,.,E,L,F,return,return,return,escape,escape' \
    --input-chords-after 'goset: ready ' \
    --script-expect 'vldoom: f=105' --timeout 420

vgate_assert 02 serial-contains 'store: stream doom release name=DOOM version=1.0.0 category=game'
vgate_assert 02 serial-contains 'publisher_name=doom publisher_state=trusted'
vgate_assert 02 serial-contains 'store: ls ok entries=1'
vgate_assert 02 serial-contains 'DOOM.ELF version=1.0.0'
vgate_assert 02 serial-contains 'm130e: declared'
# On repeats the share persists: `install`/`propose` are first-boot-only, and the store may
# instead report the release already installed with its row granted.
vgate_assert 02 serial-contains 'store: verified doom'
vgate_assert 02 serial-contains 'goset: grants n='
vgate_assert 02 serial-contains 'goset: grant row name=DOOM.ELF declared=file,window,audio,timer,memory,debug'
vgate_assert 02 serial-contains 'goset: grant written name=DOOM.ELF words=file,window,audio,timer,memory,debug'

vgate_assert 02 serial-contains 'verdict=measured name=DOOM.ELF'
vgate_assert 02 serial-contains 'boot argc='
vgate_assert 02 serial-contains 'vldoom: win id='
vgate_assert 02 serial-contains 'W_Init: Init WADfiles.'
vgate_assert 02 serial-contains 'vldoom: snd nodev'
vgate_assert 02 serial-contains 'vldoom: f=70'
vgate_assert 02 serial-contains 'vldoom: f=105'
vgate_assert 02 serial-absent 'store: refuse'
vgate_assert 02 serial-absent 'verdict=refused'
vgate_assert 02 serial-absent 'flint: refuse'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'
vgate_assert 02 serial-absent 'abababababababababababababababababababababababababababababababab'
vgate_assert 02 python-archive tools/gate/spec-support/live-doom.pyar assert-02-python-01

vgate_assert 02 snapshot-archive 'doomstore-screen-snap-0*.raw' tools/gate/spec-support/live-doom.pyar assert-02-snapshot-01

# 03: acceptance: the journey a stranger's machine makes
# walk.lmp is a fixed-input deterministic replay: move, open the door, fire/kill, then exit
# through DOOM's own I_Quit path; audio markers order the verbs on serial.

vgate_file script3-accept.txt <<'EOF'
exec DOOM.ELF -iwad /host/DROP/doom/doom1.wad -playdemo /host/walk.lmp
EOF

vgate_run 03 -- \
    --via-virtio \
    --sound \
    --screen '$RUN_DIR/doomacc-screen' \
    --snapshot-after 'vldoom: f=175' \
    --snapshot-after 'vldoom: f=1400' \
    --snapshot-after 'vldoom: sfx dspodth' \
    --cvc-file '$RUN_DIR/doom-accept-share' \
    --virtio-fs '$RUN_DIR/doom-accept-share' \
    --net '$RUN_DIR/cap-doomaccept.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4763:relay --net-tcp-respond-relay 127.0.0.1:4763 \
    --script '$RUN_DIR/script-store.txt' \
    --script2 '$RUN_DIR/script2-accept.txt' \
    --script2-after 'VirelaiOS kernel has seized control.' \
    --script3 '$RUN_DIR/script3-accept.txt' \
    --script3-after 'm130f: consented' \
    --script-expect 'procs DOOM.ELF exited status=' --timeout 420

vgate_assert 03 serial-contains 'store: stream doom release name=DOOM version=1.0.0 category=game'
vgate_assert 03 serial-contains 'publisher_name=doom publisher_state=trusted'
vgate_assert 03 serial-contains 'store: ls ok entries=1'
vgate_assert 03 serial-contains 'DOOM.ELF version=1.0.0'
vgate_assert 03 serial-contains 'm130f: declared'
vgate_assert 03 serial-contains 'store: verified doom'
vgate_assert 03 serial-contains 'store: consent DOOM.ELF'
vgate_assert 03 serial-contains 'store: grant written name=DOOM.ELF words=file,window,audio,timer,memory,debug'

vgate_assert 03 serial-contains 'exec: loaded DOOM.ELF'
vgate_assert 03 serial-contains 'verdict=measured name=DOOM.ELF'
vgate_assert 03 serial-contains 'boot argc='
vgate_assert 03 serial-contains 'vldoom: win id='
vgate_assert 03 serial-contains 'W_Init: Init WADfiles.'
vgate_assert 03 serial-contains 'vldoom: snd fmt='

vgate_assert 03 serial-contains 'vldoom: level'
vgate_assert 03 serial-contains 'Playing demo /host/walk.lmp.'
vgate_assert 03 serial-contains 'vldoom: f=70'
vgate_assert 03 serial-contains 'vldoom: f=1400'
vgate_assert 03 serial-contains 'vldoom: f=1435'

vgate_assert 03 serial-contains 'vldoom: sfx dspistol'
vgate_assert 03 serial-contains 'vldoom: sfx dspodth'
vgate_assert 03 serial-contains 'vldoom: sfx dsdoropn'

vgate_assert 03 serial-contains 'm130f: consented'
vgate_assert 03 serial-contains 'procs DOOM.ELF exited status=0'
vgate_assert 03 serial-absent 'store: refuse'
vgate_assert 03 serial-absent 'verdict=refused'
vgate_assert 03 serial-absent 'flint: refuse'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'
vgate_assert 03 serial-absent 'abababababababababababababababababababababababababababababababab'

vgate_assert 03 snapshot-archive 'doomacc-screen-snap-0*.raw' tools/gate/spec-support/live-doom.pyar assert-03-snapshot-01

vgate_assert 03 snapshot-archive 'doomacc-screen-snap-2*.raw' tools/gate/spec-support/live-doom.pyar assert-03-snapshot-02
