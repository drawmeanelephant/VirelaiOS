# go-gostalgia-files.spec -- M95d (#2012): Gostalgia's host-backed VFS
# confined on /host, recoverable document saves, byte-identical results
# on both share transports.
#
# One spec, three boots over ONE armed share:
#   save    -- the full pinned boot (runtime.Boot over vfs.NewHost =
#              gsport/vfs, not gssmoke's memfs substitute), then document
#              create/edit/save/readback through the fs service over the
#              env's own IPC, config persistence through the same
#              publish, plus the whole refusal class (escapes, the
#              reserved "~" suffix, over-long and over-deep names).
#   drill   -- a second boot that writes DRILL.TXT, then freezes inside
#              the publish at "target-delete" (fsynced temp closed, live
#              file gone, rename not yet run) and is killed there -- the
#              worst crash point of the sequence.
#   recover -- a third boot whose first read of DRILL.TXT completes the
#              pending publish and returns the NEW bytes; the config
#              value set in "save" must also be back.
#
# Old-or-new semantics (gsport/vfs): a live document is never truncated
# in place; "absent target + present `name~`" is provably a complete
# pending publish and the next access finishes the rename. The drill
# run's share asserts pin the intermediate state byte-exactly.
#
# Both transports: vgate_share is env-selectable. The guest program and
# every assertion are identical either way; byte-identity on the host
# side is what share-equals checks.
#   just gate go-gostalgia-files                                  # custom virtio (seed)
#   GOSTALGIA_FILES_SHARE=seed-virtiofs just gate go-gostalgia-files  # standard VirtioFS
#
# The driver ELF is a host prerequisite staged in setup: the overlay
# recipe (tools/go/build-gostalgia.sh, not in this card's Touches) is
# invoked unmodified to stage pin+overlays and emit the transient
# modfile, then ./cmd/gsvfs is built against that stage into
# .build/go/GSVFS.ELF.
#
# exec-order: assert-proven -- "save" and "recover" end on `gsvfs: done`,
# a marker only the program emits after every step succeeded; "drill"
# ends on the kernel's own kill receipt (`GSVFS.ELF exited status=137`),
# and its kill script is anchored on the program's `gsvfs: drill-armed`
# marker via --script2-after, never on timing.

vgate_name go-gostalgia-files "M95d: confined host VFS docs, recoverable saves, byte-identical on both transports"
vgate_share ${GOSTALGIA_FILES_SHARE:-seed}
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 1 BOOTS

vgate_file script-save.txt <<'EOF'
strace exec GSVFS.ELF save
EOF

vgate_file script-drill.txt <<'EOF'
strace exec GSVFS.ELF drill
EOF

vgate_file script-drill-kill.txt <<'EOF'
kill GSVFS.ELF
EOF

vgate_file script-recover.txt <<'EOF'
strace exec GSVFS.ELF recover
EOF

# Byte-exact expectations for share-equals (vgate_file bodies are
# newline-terminated, matching the driver's constants).
vgate_file note.expected <<'EOF'
field journal
first entry: the port holds.
second entry: edited through fs/write, saved whole.
EOF

vgate_file drill.expected <<'EOF'
drill new draft - fsynced before the kill, published by the next reader.
EOF

vgate_setup_python_archive tools/gate/spec-support/go-gostalgia-files.pyar setup-01

# --- run save ------------------------------------------------------------
vgate_run save -- \
    --script '$RUN_DIR/script-save.txt' \
    --script-expect 'gsvfs: done' --timeout 240

vgate_assert save serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert save serial-contains 'strace: armed'
vgate_assert save serial-contains 'gsvfs: ready endpoint=mem://gostalgia-'
vgate_assert save serial-contains 'gsvfs: wrote sha256='
vgate_assert save serial-contains 'gsvfs: edited sha256='
vgate_assert save serial-contains 'gsvfs: readback sha256='
vgate_assert save serial-contains 'gsvfs: mkdir+remove ok'
vgate_assert save serial-contains 'gsvfs: config sha256='
vgate_assert save serial-contains 'gsvfs: done'
vgate_assert save serial-absent 'gsvfs: FAIL'
vgate_assert save serial-absent '[EXC] parking:'
vgate_assert save serial-absent 'exited status=139'

# The refusal class, each refused by name.
vgate_assert save serial-contains 'gsvfs: refused escape-read'
vgate_assert save serial-contains 'gsvfs: refused escape-write'
vgate_assert save serial-contains 'gsvfs: refused tilde-suffix'
vgate_assert save serial-contains 'gsvfs: refused overlong-name'
vgate_assert save serial-contains 'gsvfs: refused over-depth'

# Byte identity on the armed share -- the transport (custom virtio or
# standard VirtioFS) is invisible to the assertion by design.
vgate_assert save share-equals 'GSVFS/vfs/users/guest/documents/NOTE.TXT' note.expected

# Slot evidence via the decoded strace names, same shape as
# go-gostalgia.spec: the publish sequence's slots must all burn and no
# adapted path may answer ENOSYS (the pin's Openat backend dying on
# ENOSYS is what this card replaces).
vgate_assert save python-archive tools/gate/spec-support/go-gostalgia-files.pyar assert-save-python-01

# Confinement: the share may only ever hold GSVFS/ content plus the files
# the harness seeded — no escape write anywhere else, and nothing named
# 'outside.txt' or 'escape.txt' inside it either.
vgate_assert save python-archive tools/gate/spec-support/go-gostalgia-files.pyar assert-save-python-02

# --- run drill -----------------------------------------------------------
vgate_run drill -- \
    --script '$RUN_DIR/script-drill.txt' \
    --script2 '$RUN_DIR/script-drill-kill.txt' \
    --script2-after 'gsvfs: drill-armed' \
    --script-expect 'GSVFS.ELF exited status=137' --timeout 240

vgate_assert drill serial-contains 'gsvfs: drill old sha256='
# The fsync stage printed BEFORE the armed stage -- the temp on the
# share was durable when the kill landed.
vgate_assert drill serial-contains 'gsvfs: staged temp-fsync'
vgate_assert drill serial-contains 'gsvfs: staged target-delete'
vgate_assert drill serial-contains 'gsvfs: drill-armed'
vgate_assert drill serial-contains 'kill: GSVFS.ELF armed'
vgate_assert drill serial-contains 'GSVFS.ELF exited status=137'
vgate_assert drill serial-absent 'gsvfs: FAIL'
vgate_assert drill serial-absent '[EXC] parking:'

# The pinned mid-publish state: live file absent, temp byte-complete.
# NOTE.TXT from the save run is untouched.
vgate_assert drill share-equals 'GSVFS/vfs/users/guest/documents/NOTE.TXT' note.expected
vgate_assert drill share-equals 'GSVFS/vfs/users/guest/documents/DRILL.TXT~' drill.expected
vgate_assert drill python-archive tools/gate/spec-support/go-gostalgia-files.pyar assert-drill-python-01

# The config published in the save run must still be on the share after
# the drill kill — the drill freezes a document publish, not a config
# one. Pins where a cross-run loss happens if the kill ever eats it.
vgate_assert drill python-archive tools/gate/spec-support/go-gostalgia-files.pyar assert-drill-python-02

# --- run recover ---------------------------------------------------------
vgate_run recover -- \
    --script '$RUN_DIR/script-recover.txt' \
    --script-expect 'gsvfs: done' --timeout 240

vgate_assert recover serial-contains 'gsvfs: ready endpoint=mem://gostalgia-'
vgate_assert recover serial-contains 'gsvfs: recover publish users/guest/documents/DRILL.TXT'
vgate_assert recover serial-contains 'gsvfs: recovered sha256='
vgate_assert recover serial-contains 'gsvfs: config persisted wallpaper=dusk'
vgate_assert recover serial-contains 'gsvfs: done'
vgate_assert recover serial-absent 'gsvfs: FAIL'
vgate_assert recover serial-absent '[EXC] parking:'
vgate_assert recover serial-absent 'exited status=139'

# Recovery committed the NEW bytes; the temp is gone.
vgate_assert recover share-equals 'GSVFS/vfs/users/guest/documents/DRILL.TXT' drill.expected
vgate_assert recover share-equals 'GSVFS/vfs/users/guest/documents/NOTE.TXT' note.expected
vgate_assert recover python-archive tools/gate/spec-support/go-gostalgia-files.pyar assert-recover-python-01
