# live-doom.spec -- class-B gate (M130c/e, #2620/#2622, ADR 0058): DOOM.ELF
# from the sibling doom-engine repo (ozkl/doomgeneric, GPLv2) execs as a real
# EL0 app off the virtio share, opens a shim-composited window, and runs the
# real game loop at tic rate. Scripted cv-input drives the player: 'w' held =
# forward, chords for use (space)/fire (ctrl-x)/turn (left). Raw scanout
# snapshots pixel-assert the E1M1 scene + HUD and a scene delta.
#
# Run 02 (M130e): the stranger's-app journey made real — doom-engine signs
# the `doom` release stream under its own publisher key (pinned name=doom in
# the consumer TRUSTED.TXT), a fresh share installs it through STORE off a
# host flintd + channel drop, the signed ReleaseCaps ask is proposed and a
# GOSET consent writes the hash-bound grant row, and the installed
# DOOM.ELF launches to TITLEPIC (pixel-asserted). The IWAD + the GPL
# LICENSE ride the channel as signed ReleaseAssetSHA256-pinned members and
# the app opens the WAD in place — STORE has no asset fetch (out of scope:
# a store change would be its own card).
#
# Run 03 (M130f): the acceptance journey on a second fresh consumer —
# install, scripted `store consent`, launch, then scripted keys ride
# TITLEPIC→demo1 (the melt reserve-x18 fixed) → menu → E1M1: move, open
# the exit door, fire, kill, and menu-quit to a clean task exit.
#
# Nothing GPL lands in this repo or image: the resolver exports the pinned
# doom-engine commit into a fresh build tree, builds DOOM.ELF there, verifies
# the shareware doom1.wad sha256, and stages both into the RUN share. The guest
# resolves bare paths against /host, so `exec DOOM.ELF -iwad doom1.wad` is
# the store-path equivalent the card asks for.
#
# HOST PREREQ (run 02): bash tools/go/build-flint.sh / build-gosh.sh /
# build-store.sh / build-goset.sh -> .build/go/{FLINT,GOSH,STORE,GOSET}.ELF;
# ../flint-server checkout (or FLINT_SERVER_DIR=...) — the hook zig-builds
# flintd and serves the signed doom stream on 127.0.0.1:4763.
# Lane: 4763 since #3909 (was 4749, which is go-flint's flintd — the old
# `lsof|kill -9` setup sweep let this spec kill a running go-flint gate).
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

# exec-order: assert-proven -- every leg lands on vldoom: serial markers.
#
#   The shim composite paints on console/input wake-ups (the shell idle
#   drain does not free-run while an app spins), so every snapshot is
#   preceded by a host-visible input or serial poke.
#   --input-key 13 = 'w' keyDown-only (held forward) at f=140: sustained
#     movement spanning BOTH snapshots; WASD are movement aliases.
#   --input-chords left/space/ctrl-x at f=210: turn/use/fire taps (the
#     release reports also drop the held 'w' shortly after).
#   --snapshot-after f=175 (moving baseline) + f=280 (post-turn/fire):
#     two raw BGRX scanout streams of the shim composite.
#   script2's echo at f=245 pokes the console so the composite ahead of
#     the f=280 snapshot ships a fresh frame; script3 ends the run.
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

# Snap 0 (~1 s into E1M1): the DOOM window composits at (320,160) on the
# 1280x720 scanout: a ~16 px accent title band (the kernel's window chrome),
# then the 640x400 client — browns/grays of the hangar scene plus the
# nukage blues, and the skin-tone/tan status bar over the last ~64 rows.
vgate_assert 01 snapshot-archive 'doom-screen-snap-0*.raw' tools/gate/spec-support/live-doom.pyar assert-01-snapshot-01

# Snap 1 (~5 s later): same structural floor, and a real scene delta vs
# snap 0 -- the held 'w' + turn/use/fire chords moved the player.
vgate_assert 01 snapshot-archive 'doom-screen-snap-1*.raw' tools/gate/spec-support/live-doom.pyar assert-01-snapshot-02

# ---- 02: M130e (#2622) — the signed `doom` release installs through ----
# ---- STORE on a fresh share and launches to TITLEPIC ------------------
# exec-order: assert-proven. doom-store-share is a fresh consumer keyed
# only for the engine repo's own publisher (name=doom — ADR 0058 D6's
# distinct Ed25519 key): `store ls` folds the signed catalog entry off
# the staged replica, `store install doom` verifies the manifest's signed
# atom set + the ELF sha and publishes DOOM.ELF at the share root, the
# ReleaseCaps ask is proposed, GOSET (foreground inside the -u0 gosh —
# the run-25 consent-chain shape) writes the hash-bound row through the
# admin slot on the typed `grant DOOM.ELF`, two Esc exits hand the .SH
# back, and the installed app opens the WAD straight out of the channel
# member it rode in on. TITLEPIC pages for ~170 tics, so the f=70
# heartbeat is mid-title; the run ends on the f=105 marker.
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

# catalog + install: the signed consts render off the stream's head, the
# publisher fingerprint is the derived name=doom keyring label, and the
# ELF lands pinned to the signed sha.
vgate_assert 02 serial-contains 'store: stream doom release name=DOOM version=1.0.0 category=game'
vgate_assert 02 serial-contains 'publisher_name=doom publisher_state=trusted'
vgate_assert 02 serial-contains 'store: ls ok entries=1'
vgate_assert 02 serial-contains 'DOOM.ELF version=1.0.0'
vgate_assert 02 serial-contains 'm130e: declared'
# consent: the signed ask is proposed, the pane renders it pending, the
# typed grant writes the hash-bound row through the admin slot.
# (the signed stream verifies on every boot; `install`/`propose` are
# first-boot lines — on repeats the share keeps its state and the store
# reports 'already installed' with the row already granted)
vgate_assert 02 serial-contains 'store: verified doom'
vgate_assert 02 serial-contains 'goset: grants n='
vgate_assert 02 serial-contains 'goset: grant row name=DOOM.ELF declared=file,window,audio,timer,memory,debug'
vgate_assert 02 serial-contains 'goset: grant written name=DOOM.ELF words=file,window,audio,timer,memory,debug'
# launch: the measured exec receipts the row's digest and the engine
# reaches TITLEPIC — the f=70 snapshot below pixel-asserts it. (gosh
# spawns DOOM.ELF directly — no `exec:` verb line; the RCPT above is
# the exec receipt.)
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

# TITLEPIC (shareware 1.9): the DOOM logo over the brown planetscape —
# warm browns/oranges across every band (~40% of the frame), ~18% dark
# sky, the full 256-entry palette, and NO status bar. Asserted on the
# 640x400 client under the kernel's accent title band.
vgate_assert 02 snapshot-archive 'doomstore-screen-snap-0*.raw' tools/gate/spec-support/live-doom.pyar assert-02-snapshot-01

# ---- 03: M130f (#2623) — acceptance: the journey a stranger's machine ----
# ---- makes. Fresh consumer share -> signed store install -> scripted  ----
# ---- consent -> launch -> scripted E1M1 walkthrough (move, open door, ----
# ---- fire, kill) -> clean exit.                                       ----
# exec-order: assert-proven -- every leg lands on vldoom:/store: markers
# the scripts do not produce.
#
#   E3.SH answers the pending ask with `store consent` (the scriptable
#   M116c gesture, the same slot-89 row GOSET writes) so no UI typing is
#   needed at all: the walkthrough is a fixed-input demo instead.
#
#   walk.lmp is a synthesized vanilla v109 demo (skill=HMP, ep1, map1 +
#   per-tic {forwardmove,sidemove,angleturn,buttons}) generated by the
#   setup hook below. `-playdemo` makes DOOM replay it deterministically
#   (fixed rng + fixed tic stream): spawn -> N across the hangar (move)
#   -> SE around the stub wall -> N through the slot corridor to the
#   niche door at (1544,-2500) -> USE taps (open door) -> E into the
#   north room -> held fire on the zombiemen (fire, kill). The route
#   reaches the door pocket — exercised on the doom-engine hosttest
#   mock. `singledemo` means the demo's own end runs G_CheckDemoStatus
#   -> I_Quit -> exit(0) -> vl_exit: the clean-exit leg is the app's
#   own quit path, not a window kill.
#
#   Audio gives every walkthrough verb a serial marker: the pistol shot
#   (dspistol), a monster death (dspodth), a door opening (dsdoropn), and
#   the doomgeneric f=/t= heartbeat lands the replay on serial markers.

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

# install + scripted consent (the M130e evidence shape, minus GOSET).
vgate_assert 03 serial-contains 'store: stream doom release name=DOOM version=1.0.0 category=game'
vgate_assert 03 serial-contains 'publisher_name=doom publisher_state=trusted'
vgate_assert 03 serial-contains 'store: ls ok entries=1'
vgate_assert 03 serial-contains 'DOOM.ELF version=1.0.0'
vgate_assert 03 serial-contains 'm130f: declared'
vgate_assert 03 serial-contains 'store: verified doom'
vgate_assert 03 serial-contains 'store: consent DOOM.ELF'
vgate_assert 03 serial-contains 'store: grant written name=DOOM.ELF words=file,window,audio,timer,memory,debug'
# launch through the signed channel's argv, measured.
vgate_assert 03 serial-contains 'exec: loaded DOOM.ELF'
vgate_assert 03 serial-contains 'verdict=measured name=DOOM.ELF'
vgate_assert 03 serial-contains 'boot argc='
vgate_assert 03 serial-contains 'vldoom: win id='
vgate_assert 03 serial-contains 'W_Init: Init WADfiles.'
vgate_assert 03 serial-contains 'vldoom: snd fmt='
# the walkthrough replayed: level entry, the demo stream, heartbeat.
vgate_assert 03 serial-contains 'vldoom: level'
vgate_assert 03 serial-contains 'Playing demo /host/walk.lmp.'
vgate_assert 03 serial-contains 'vldoom: f=70'
vgate_assert 03 serial-contains 'vldoom: f=1400'
vgate_assert 03 serial-contains 'vldoom: f=1435'
# walkthrough verbs on the audio seat: pistol fire, a monster death,
# a door opening (E1M1's niche door is the slow door — dsdoropn).
vgate_assert 03 serial-contains 'vldoom: sfx dspistol'
vgate_assert 03 serial-contains 'vldoom: sfx dspodth'
vgate_assert 03 serial-contains 'vldoom: sfx dsdoropn'
# clean exit: singledemo ran I_Quit -> exit(0) -> the task retired 0,
# and E3.SH's trailing echo proves DOOM.ELF returned.
vgate_assert 03 serial-contains 'm130f: consented'
vgate_assert 03 serial-contains 'procs DOOM.ELF exited status=0'
vgate_assert 03 serial-absent 'store: refuse'
vgate_assert 03 serial-absent 'verdict=refused'
vgate_assert 03 serial-absent 'flint: refuse'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'
vgate_assert 03 serial-absent 'abababababababababababababababababababababababababababababababab'

# snap 0 (~f=175): fresh E1M1 hangar view, early in the replay —
# scene palette + status bar (f=70 raced a blank present on one boot).
vgate_assert 03 snapshot-archive 'doomacc-screen-snap-0*.raw' tools/gate/spec-support/live-doom.pyar assert-03-snapshot-01

# snap 2 (the dspodth kill): late in the replay — the viewport is still a live
# E1M1 scene (post-door/post-fire) and MUST differ from snap 0, i.e.
# the player actually moved through the level.
vgate_assert 03 snapshot-archive 'doomacc-screen-snap-2*.raw' tools/gate/spec-support/live-doom.pyar assert-03-snapshot-02
