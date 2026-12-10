# live-godiff-loop.spec -- M107e (#2322) class-B: THE CAPSTONE PROOF. A real
# fleet program (GODIFF.ELF, unified context diff) is developed ENTIRELY in
# the guest on VZ: FLINT.ELF init, every source byte entered through GOEDIT
# editor sessions, GOBUILD.ELF compiles the guest's own toolchain output,
# the guest-built product runs and diffs, and in-guest FLINT add/diff/
# commit/push lands the history on flintd.
#
# flintd lane: 127.0.0.1:4752 — its own lane since #3909. It used to share
# 4748 with live-dev-loop and live-flint-loop, whose setup hooks killed the
# incumbent listener; tools/lib/port_guard.py now reaps only orphans and
# refuses a live holder by name.
#
# Run 09 (M138c #2777): the guest-built GODIFF.ELF's `-i` viewer opens
# under the seat, an 's' chord toggles the side-by-side mode, and a
# scanout probe pins the aligned-hunk signature: on every painted row
# that carries both change colors, the red removal cell sits strictly
# left of the green addition cell. The host then verifies the
# pushed stream byte-for-byte, `flint verify --all`, and pins every
# Change's author key to the guest's agent-sign key.
#
# ---- how source enters the workspace (the card's definition, verbatim) ----
# "After `flint init`, every source byte entered the workspace through an
#  in-guest editor session (GOEDIT, typed by a human or driven by runner
#  --input-string/--script or AGENTD). There must be no host copy into the
#  workspace dir."
#
# The driver here is --script + GOEDIT's own paste, riding the M108b
# clipboard lane: a setup-spawned feeder (clipfeed.py, written into
# $RUN_DIR) publishes SIGNED VHI1 CLIP_IN records into the share's
# HOSTINT/ lane directory — the same signed-record path live-host-clipboard
# .spec's refusal plants exercise, keyed to the session epoch the seat
# prints (`gotabwm: hostint armed epoch=`). The seat applies at most one
# record per composite tick, so the kernel clipboard cycles chunk-by-chunk
# while the --input-chords' ctrl-v tokens paste each through GOEDIT's real
# paste op (the `-u0` exec carries cap_clipboard — the M97g gate — the same
# way go-edit.spec's clipboard leg drove it) and ctrl-s saves.
#
# Determinism: pastes pace the lane, not vice versa. The feeder emits the
# NEXT chunk only after the previous chunk's `goedit: paste` receipt, and
# the seat polls the lane on every dispatched key event (the M107e
# consumeSeatEvent hook — a host clipboard item now lands within the
# keystroke that asked for it instead of waiting up to a whole composite
# tick), so each filler chord between two ctrl-v's is also a lane poll
# that applies the just-emitted record before the next paste reads it.
# The per-run asserts count `clip-in seq=` == `paste n=` == chunk count
# AND the saved file byte-compares equal to the canonical source, so a
# raced paste fails the run instead of silently splicing the wrong chunk.
#
# Chunks are ~500 B — GOEDIT's clipRead was widened to vsys.ClipboardGetInto
# (this card) so a paste can carry the kernel clipboard's full 512 bytes;
# without it the 256-byte vsys staging bound would silently truncate every
# M108b host paste.
#
# exec-order: multi-exec, marker-sequenced. Each stage's program is exec'd
# only after the previous stage's own serial marker (`gotabwm: hostint
# armed`, `goedit: saved`, `flint: commit ok`) proves the prior step
# finished — the async exec contract is never raced. Gosh `source` scripts
# keep multi-command steps sequential inside the guest (each external run
# waits, the go-flint pattern).
#
# HOST PREREQS:
#   bash tools/go/build-goedit.sh   -> .build/go/GOEDIT.ELF (with the
#       ClipboardGetInto read — the 512 B paste)
#   bash tools/go/build-gotabwm.sh  -> .build/go/GOTABWM.ELF
#   bash tools/go/build-gosh.sh     -> .build/go/GOSH.ELF
#   bash tools/go/build-flint.sh    -> .build/go/FLINT.ELF
#   bash tools/go/build-gobuild.sh  -> .build/go/GOBUILD.ELF
#   bash tools/go/build-gotool.sh   -> .build/go/GOCMD{COMPILE,LINK}.ELF
#   bash tools/go/stage-selfhost.sh -> .build/go/selfhost/{GOIMPORT.CFG,
#                                      GOPKGS.TXT,GPKG_*.a}
#   ../flint-server + ../flint-client checkouts (see live-flint-loop.spec)

vgate_name live-godiff-loop "M107e #2322: capstone — app authored+built+committed entirely in-guest (GOEDIT paste authoring, GOBUILD, FLINT push)"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

# ---- monitor scripts ----------------------------------------------------------
vgate_file script-init-seat.txt <<'EOF'
vf mkdir GODIFF
exec FLINT.ELF init --name=godiff --src=/host/GODIFF
exec GOTABWM.ELF
EOF

vgate_file script-seat.txt <<'EOF'
exec GOTABWM.ELF
EOF

vgate_file script-open-diff.txt <<'EOF'
exec -u0 GOEDIT.ELF /host/GODIFF/diff.go
EOF

vgate_file script-open-main.txt <<'EOF'
exec -u0 GOEDIT.ELF /host/GODIFF/main.go
EOF

vgate_file script-open-test.txt <<'EOF'
exec -u0 GOEDIT.ELF /host/GODIFF/diff_test.go
EOF

vgate_file script-commit1.txt <<'EOF'
exec GOSH.ELF -c "source /host/COMMIT1.SH"
EOF

vgate_file script-commit2.txt <<'EOF'
exec GOSH.ELF -c "source /host/COMMIT2.SH"
EOF

vgate_file script-buildrun.txt <<'EOF'
exec GOSH.ELF -c "source /host/BUILD.SH"
EOF

vgate_file script-side.txt <<'EOF'
exec GODIFF.ELF -i /host/DA.TXT /host/DB.TXT
EOF

vgate_file script-push.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
vf ls
vf ls FLINT
vf ls FLINT/streams
exec GOSH.ELF -c "source /host/PUSH.SH"
EOF

# ---- setup --------------------------------------------------------------------
vgate_setup_python_archive tools/gate/spec-support/live-godiff-loop.pyar setup-01

# ---- 01: flint init + GOEDIT authors diff.go (18 chunks, ~500 B each) ------
# init runs before the seat so the workspace exists when the editor opens
# it; the init exec and seat exec are independent tasks.
vgate_run 01 -- \
    --screen '$RUN_DIR/screen-01' \
    --script '$RUN_DIR/script-init-seat.txt' \
    --script2 '$RUN_DIR/script-open-diff.txt' --script2-after 'gotabwm: hostint armed' \
    --host-clipboard --host-pasteboard 'virelai-gate-godiff' \
    --via-virtio \
    --input-chords 'ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,ctrl-s' \
    --input-chords-after 'gotabwm: hostint clip-in seq=1' \
    --script-expect 'goedit: saved /host/GODIFF/diff.go' --script-expect-tail 4 \
    --timeout 300

vgate_assert 01 serial-contains 'flint: init ok ws=godiff stream=main'
vgate_assert 01 serial-contains 'goedit: present'
vgate_assert 01 serial-count 'gotabwm: hostint clip-in seq=' 18
vgate_assert 01 serial-count 'goedit: paste n=' 18
vgate_assert 01 serial-contains 'goedit: saved /host/GODIFF/diff.go'
vgate_assert 01 serial-absent '[EXC] parking:'
# The workspace file must be byte-identical to the canonical source — the
# proof every byte went lane -> clipboard -> GOEDIT paste -> save.
vgate_assert 01 python-archive tools/gate/spec-support/live-godiff-loop.pyar assert-01-python-01

# ---- 02: GOEDIT authors main.go (13 chunks) ----------------------------------
vgate_run 02 -- \
    --screen '$RUN_DIR/screen-02' \
    --script '$RUN_DIR/script-seat.txt' \
    --script2 '$RUN_DIR/script-open-main.txt' --script2-after 'gotabwm: hostint armed' \
    --host-clipboard --host-pasteboard 'virelai-gate-godiff' \
    --via-virtio \
    --input-chords 'ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,ctrl-s' \
    --input-chords-after 'gotabwm: hostint clip-in seq=1' \
    --script-expect 'goedit: saved /host/GODIFF/main.go' --script-expect-tail 4 \
    --timeout 240

vgate_assert 02 serial-count 'gotabwm: hostint clip-in seq=' 13
vgate_assert 02 serial-count 'goedit: paste n=' 13
vgate_assert 02 serial-contains 'goedit: saved /host/GODIFF/main.go'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 python-archive tools/gate/spec-support/live-godiff-loop.pyar assert-02-python-01

# ---- 03: GOEDIT authors diff_test.go minus the last test (5 chunks) --------
vgate_run 03 -- \
    --screen '$RUN_DIR/screen-03' \
    --script '$RUN_DIR/script-seat.txt' \
    --script2 '$RUN_DIR/script-open-test.txt' --script2-after 'gotabwm: hostint armed' \
    --host-clipboard --host-pasteboard 'virelai-gate-godiff' \
    --via-virtio \
    --input-chords 'ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,ctrl-s' \
    --input-chords-after 'gotabwm: hostint clip-in seq=1' \
    --script-expect 'goedit: saved /host/GODIFF/diff_test.go' --script-expect-tail 4 \
    --timeout 240

vgate_assert 03 serial-count 'gotabwm: hostint clip-in seq=' 5
vgate_assert 03 serial-count 'goedit: paste n=' 5
vgate_assert 03 serial-contains 'goedit: saved /host/GODIFF/diff_test.go'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 python-archive tools/gate/spec-support/live-godiff-loop.pyar assert-03-python-01

# ---- 04: in-guest add + commit (Change 1) ------------------------------------
# Seat-less: GOSH sources the two-step journey so add finishes before
# commit starts.
vgate_run 04 -- \
    --script '$RUN_DIR/script-commit1.txt' \
    --script-expect 'COMMIT1-DONE' --script-expect-tail 4 --timeout 180

vgate_assert 04 serial-contains 'flint: add files=3 new='
vgate_assert 04 serial-contains 'flint: commit ok id='
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'

# ---- 05: GOEDIT appends the test tail (the fixup edit, 6 chunks) -------------
vgate_run 05 -- \
    --screen '$RUN_DIR/screen-05' \
    --script '$RUN_DIR/script-seat.txt' \
    --script2 '$RUN_DIR/script-open-test.txt' --script2-after 'gotabwm: hostint armed' \
    --host-clipboard --host-pasteboard 'virelai-gate-godiff' \
    --via-virtio \
    --input-chords 'ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,f5,f5,ctrl-v,f5,f5,ctrl-s' \
    --input-chords-after 'gotabwm: hostint clip-in seq=1' \
    --script-expect 'goedit: saved /host/GODIFF/diff_test.go' --script-expect-tail 4 \
    --timeout 240

vgate_assert 05 serial-count 'goedit: paste n=' 6
vgate_assert 05 serial-contains 'goedit: saved /host/GODIFF/diff_test.go'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 python-archive tools/gate/spec-support/live-godiff-loop.pyar assert-05-python-01

# ---- 06: GOBUILD.ELF builds the authored tree; the product diffs ------------
# --virtio-fs for the link: the in-guest GOCMDLINK reads ~12 MiB of GPKG
# archives; a mid-stream read fault (`read /host/GPKG_runtime.a: bad
# address`, ~4.4 MiB in) was observed on the pure cv channel, while the
# same link under virtio-fs links clean. live-gobuild covers cvc builds.
vgate_run 06 -- \
    --script '$RUN_DIR/script-buildrun.txt' \
    --virtio-fs '$RUN_DIR/share' \
    --script-expect 'BUILD-RUN-DONE' --script-expect-tail 5 --timeout 600

vgate_assert 06 serial-contains 'gobuild: build OK'
vgate_assert 06 serial-contains 'godiff: files differ hunks=1'
vgate_assert 06 serial-contains 'procs GODIFF.ELF exited status=1'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 serial-absent 'exited status=139'
# The product ELF exists and was written by the guest build — a NEW share
# file the build run created, not anything the host staged.
vgate_assert 06 python-archive tools/gate/spec-support/live-godiff-loop.pyar assert-06-python-01

# ---- 07: in-guest add + commit (Change 2) ------------------------------------
vgate_run 07 -- \
    --script '$RUN_DIR/script-commit2.txt' \
    --script-expect 'COMMIT2-DONE' --script-expect-tail 4 --timeout 180

vgate_assert 07 serial-contains 'flint: commit ok id='
vgate_assert 07 serial-absent '[EXC] parking:'

# ---- 08: push to flintd; host verifies the all-guest history -----------------
# This leg mounts --virtio-fs on the armed share because FLINT's store index
# lists streams/ for name->record resolution: the slot-79 paged listing is
# virtiofs-only (virtio_file.metadata_backend refuses the cv channel), and
# the v1 DirList fallback truncates names at 31 bytes, which hides
# `streams/<uuid>.json` (41 chars) -> `flint: refuse stream_missing`. Earlier
# legs stay pure cv like every seat spec (the FUSE-session/exec-lookup race
# documented in go-shell-polish.spec); only push needs name-faithful listing.
vgate_run 08 -- \
    --net '$RUN_DIR/cap08.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:4752:relay --net-tcp-respond-relay 127.0.0.1:4752 \
    --script '$RUN_DIR/script-push.txt' \
    --virtio-fs '$RUN_DIR/share' \
    --script-expect 'PUSH-DONE' --script-expect-tail 4 --timeout 300

vgate_assert 08 serial-contains 'flint: push ok stream=main changes=2'
vgate_assert 08 serial-contains 'flint: push up to date'
vgate_assert 08 serial-absent '[EXC] parking:'
vgate_assert 08 python-archive tools/gate/spec-support/live-godiff-loop.pyar assert-08-python-01

# ---- 09: M138c (#2777) — `-i` viewer + 's' toggles side-by-side -----------
# The product of run 06 is already on the share (state persists across
# boots): the seat comes up first, then the app opens its window, an 's'
# chord flips unified -> side-by-side, and the post-repaint scanout is the
# pixel proof of aligned hunks — red cells strictly left of green cells on
# every row that carries both.
vgate_run 09 -- \
    --screen '$RUN_DIR/screen-09' \
    --input --via-virtio \
    --script '$RUN_DIR/script-seat.txt' \
    --script2 '$RUN_DIR/script-side.txt' --script2-after 'gotabwm: hostint armed' \
    --input-chords 's' \
    --input-chords-after 'godiff: ready' \
    --screenshot-after 'godiff: repainted' \
    --script-expect 'godiff: repainted' --script-expect-tail 4 --timeout 300

vgate_assert 09 serial-contains 'exec: loaded GODIFF.ELF'
vgate_assert 09 serial-contains 'godiff: open id='
vgate_assert 09 serial-contains 'godiff: attached'
vgate_assert 09 serial-contains 'godiff: painted'
vgate_assert 09 serial-contains 'godiff: ready'
vgate_assert 09 serial-contains 'godiff: key s'
vgate_assert 09 serial-contains 'godiff: view side-by-side'
vgate_assert 09 serial-contains 'godiff: repainted'
vgate_assert 09 serial-absent 'godiff: error'
vgate_assert 09 serial-absent '[EXC] parking:'
vgate_assert 09 serial-absent 'exited status=139'
# The pixel probe: side-by-side paints each change row as red-removal on
# the left cell and green-addition on the right cell, so every scanline
# carrying BOTH colors must show all its red strictly left of all its
# green; the unified view this run toggled AWAY from never produces a
# two-color row. At least one qualifying row must exist (the -beta/+BETA
# pair in DA.TXT/DB.TXT).
vgate_assert 09 snapshot-archive 'screen-09-after' tools/gate/spec-support/live-godiff-loop.pyar assert-09-snapshot-01
