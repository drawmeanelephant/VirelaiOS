# live-release.spec -- M112c (issue #2415) class-B gate: a release is a
# guest command — the guest assembles what the host boots.
#
# Run 01 is the M112a fleet leg verbatim in shape: `GOBUILD.ELF fleet` at
# the monitor's own nesting depth over the staged SRC tree, its products
# landing in BUNDLE/ and its manifest at FLEET.MF.
#
# Run 02 execs `GORELEASE.ELF assemble`: it verifies the sha-pinned host
# boot inputs (BOOTIN.MF vs the staged BOOTAA64.EFI/KERNEL.BIN), checks
# every built FLEET.MF row is in BUNDLE/ at its guest= sha256, collects the
# rest of the bundle (APPS.TXT + SETTINGS.TXT + the driver + staged
# assets), streams a GPT+FAT32 boot image to RELEASE.IMG, and writes the
# RELEASE.MF manifest. The kernel's FAT support is read-only
# (kernel/src/fat32_ro.zig) and never touches the boot volume, so the
# writer is userspace Go — user/go/release is a byte-exact port of
# image/mkfat32.py, which the run-02 asserts prove by building the
# reference image from the same inputs and comparing bytes.
#
# (The one-shot `gorelease release` verb still drives the fleet as a
# spawned child for standalone use; the gate splits it so the fleet churn
# does not run under an extra resident process — kernel max_tasks was 16,
# 64 after M129b / #2611.)
#
# Run 03 boots the guest-built image (--overlay-base RELEASE.IMG) with the
# guest-built bundle armed as the share (--cvc-file BUNDLE/) and execs the
# driver's own smoke verb: every kind=fleet manifest row is spawned and
# observed — the fleet smoke markers the card asks for.
#
# HOST PREREQUISITES (the setup fails honestly when any is missing):
#   bash tools/go/build-gorelease.sh   -> .build/go/GORELEASE.ELF
#   bash tools/go/build-gobuild.sh     -> .build/go/GOBUILD.ELF
#   bash tools/go/build-gotool.sh      -> .build/go/GOCMD*.ELF
#   bash tools/go/stage-selfhost.sh    -> .build/go/selfhost/
#   bash tools/go/build-*.sh           -> .build/go/<FLEET>.ELF (REF/ column)
#
# exec-order: assert-proven -- run 01 ends on `fleet: fleet ` (the driver's
# own summary line), runs 02/03 on the driver's `release: exit rc=` sentinel
# (printed on every path, so a failure ends promptly rather than riding the
# timeout). The green asserts require program-printed OK lines plus the
# guest-written artifacts on the share — a driver that never ran cannot go
# green (SPEC.md).

vgate_name live-release "M112c #2415: the guest assembles a bootable GPT/FAT32 image + share bundle; the host boots the result"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script.txt <<'EOF'
exec GOBUILD.ELF fleet -nosmoke -outdir /host/BUNDLE -manifest /host/FLEET.MF
EOF

vgate_file script2.txt <<'EOF'
exec GORELEASE.ELF assemble
EOF

vgate_file script3.txt <<'EOF'
exec GORELEASE.ELF smoke
EOF

vgate_setup_python_archive tools/gate/spec-support/live-release.pyar setup-01

# Run 01: the guest builds the fleet, at exactly M112a's nesting depth —
# monitor -> GOBUILD -> toolchain children. (The one-shot `gorelease release`
# verb still drives it as a spawned child for standalone use, but the gate
# does not hold an extra Go runtime resident through ~250 exec'd children:
# the kernel has 16 task slots and the M112a fleet build is already the
# shape that rides that ceiling — observed here as `newosproc: sys_thread
# create failed` inside compile children when a parent process adds slot
# pressure.)
vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-expect 'fleet: fleet ' --timeout 5400

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'exec: loaded GOBUILD.ELF'
vgate_assert 01 serial-contains 'fleet: GOCALC.ELF built sha256='
vgate_assert 01 serial-contains 'fleet: NOTE.ELF built sha256='
vgate_assert 01 serial-contains 'fleet: GOEDIT.ELF built sha256='
vgate_assert 01 serial-contains 'fleet: GOTERM.ELF built sha256='
vgate_assert 01 serial-contains 'fleet: WEB.ELF built sha256='
vgate_assert 01 serial-contains 'fleet: GOSH.ELF built sha256='
vgate_assert 01 serial-contains 'fleet: GOTOP.ELF built sha256='
vgate_assert 01 serial-contains 'fleet: GOSET.ELF built sha256='
vgate_assert 01 serial-contains 'fleet: GODIFF.ELF built sha256='
vgate_assert 01 serial-contains 'fleet: GOVIEW.ELF built sha256='
vgate_assert 01 serial-contains 'fleet: GOSOUND.ELF built sha256='
vgate_assert 01 serial-contains 'fleet: FLINT.ELF built sha256='
vgate_assert 01 serial-contains 'fleet: AGENTD.ELF built sha256='
vgate_assert 01 serial-contains 'fleet: GOBUILD.ELF built sha256='
# Named refusals (M112a semantics): GOFILES/PULSE/GOHELP need image/color,
# which has no staged archive; GOSTALGIA is an external-tree row. STORE.ELF
# builds via virelai/store/main — the fleet.txt row was pointed at
# the package dir under this card (#2414); assert the built row, not a refusal.
vgate_assert 01 serial-contains 'fleet: GOFILES.ELF refused dep_unsupported'
vgate_assert 01 serial-contains 'fleet: PULSE.ELF refused dep_unsupported'
vgate_assert 01 serial-contains 'fleet: GOHELP.ELF refused dep_unsupported'
vgate_assert 01 serial-contains 'fleet: GOSTALGIA.ELF refused external_tree'
vgate_assert 01 serial-contains 'fleet: STORE.ELF built sha256='
# The OK line's counts are derived (M207a): built = fleet.txt rows minus
# the pinned refusal table. serial-contains takes fixed strings only, so
# the expected line is computed here instead.
vgate_assert 01 python-archive tools/gate/spec-support/live-release.pyar assert-01-python-01
vgate_assert 01 serial-absent 'fleet: fleet INCOMPLETE'
vgate_assert 01 serial-absent 'release: FAIL'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'
vgate_assert 01 serial-absent 'cannot allocate memory'

# Run 02: a fresh boot runs the assemble leg — pin-verify the host boot
# payload, check every built fleet row is bundled at its guest= sha256,
# stream the GPT+FAT32 image to the share through the publish-safe sink,
# and write RELEASE.MF (share root + inside the bundle).
vgate_run 02 -- --script '$RUN_DIR/script2.txt' --script-expect 'release: exit rc=' --timeout 1800

vgate_assert 02 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 02 serial-contains 'exec: loaded GORELEASE.ELF'
vgate_assert 02 serial-contains 'release: inputs BOOTAA64.EFI sha256='
vgate_assert 02 serial-contains 'release: inputs KERNEL.BIN sha256='
# Same derivation as run 01's fleet OK line, on the release driver's own
# report.
vgate_assert 02 python-archive tools/gate/spec-support/live-release.pyar assert-02-python-01
vgate_assert 02 serial-contains 'release: bundle '
vgate_assert 02 serial-contains 'release: image RELEASE.IMG bytes='
vgate_assert 02 serial-contains 'release: manifest RELEASE.MF rows='
vgate_assert 02 serial-contains 'release: release OK'
vgate_assert 02 serial-absent 'release: FAIL'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'
vgate_assert 02 serial-absent 'cannot allocate memory'

# The image is a real GPT+FAT32 volume: the reference tool lists it, its
# members carry the pinned hashes, AND — because both builders are
# deterministic — the guest image is byte-identical to a reference built
# from the same inputs.
vgate_assert 02 python-archive tools/gate/spec-support/live-release.pyar assert-02-python-02

# The manifest + the bundle: every row verifies against the share, every
# built FLEET.MF row is in the bundle at its guest= sha256, and the bundle
# carries what run 03 needs (driver, settings, apps manifest).
vgate_assert 02 python-archive tools/gate/spec-support/live-release.pyar assert-02-python-03

# R4-F1 (#3390): AGENTD.ELF is the principal-binding name — exec refuses
# name_unprovisioned (EACCES) unless the armed share's OWNERS.TXT pins it
# uid_system-owned with no non-owner write bit. The bundle is wholly
# guest-built, so the provision is staged host-side here — the operator,
# not the artifact, authors the metadata system_owned_key trusts (the
# same row go-agentd's alt shares carry).
vgate_assert 02 python-archive tools/gate/spec-support/live-release.pyar assert-02-python-04

# Run 03: the host boots what the guest built — the image as the overlay
# base and the bundle as the armed share. The driver runs its smoke verb
# against the bundle's fleet rows: spawn, bounded wait, verdict per ELF.
vgate_run 03 -- --overlay-base '$RUN_DIR/share/RELEASE.IMG' --cvc-file '$RUN_DIR/share/BUNDLE' --script '$RUN_DIR/script3.txt' --script-expect 'release: exit rc=' --timeout 900

vgate_assert 03 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 03 serial-contains 'exec: loaded GORELEASE.ELF'
vgate_assert 03 serial-contains 'release: smoke GOCALC.ELF'
vgate_assert 03 serial-contains 'release: smoke GOSH.ELF'
vgate_assert 03 serial-contains 'release: smoke GOBUILD.ELF'
vgate_assert 03 serial-contains 'release: smoke AGENTD.ELF'
# The provisioned row must land: the guest-built image measured + exec'd
# as the agent principal — never the EACCES the unprovisioned name earns.
vgate_assert 03 serial-contains 'verdict=measured name=AGENTD.ELF uid=2000'
vgate_assert 03 serial-absent 'release: smoke AGENTD.ELF spawn='
vgate_assert 03 serial-absent 'verdict=refused:name_unprovisioned'
vgate_assert 03 serial-contains 'release: smoke OK ran='
vgate_assert 03 serial-absent 'release: FAIL'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'
vgate_assert 03 serial-absent 'cannot allocate memory'
