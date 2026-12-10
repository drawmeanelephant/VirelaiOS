# go-gostalgia-files.spec -- Gostalgia host-backed VFS confined on /host:
# document/config saves, crash-recoverable publish, path refusal class, and
# byte-identical behavior over custom-virtio seed and standard VirtioFS.
# The drill boot freezes after the fsynced temp is closed and the live file
# deleted but before rename; recovery must treat absent target plus `name~`
# as a complete pending publish and finish it without truncating data.
# Both transports run the same guest/assertions; share-equals byte identity
# is the comparison. Select with GOSTALGIA_FILES_SHARE=seed-virtiofs or the
# default VirtioFS arm.
# exec-order: assert-proven -- save/recover end on `gsvfs: done`; drill ends
# on the kernel kill receipt anchored to `gsvfs: drill-armed`, never timing.
# Setup stages the pin/overlay recipe and builds GSVFS.ELF.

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
