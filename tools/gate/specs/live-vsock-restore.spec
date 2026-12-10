# live-vsock-restore.spec — whether Apple's VZVirtioSocketDevice and listener connections
# survive real save/restore; custom-virtio devices are rejected for save/restore.
# The plain boot leg is required control evidence: listener accept on port 1208 and RST on
# an unlistened port prove the channel independent of restore.
# Save and load are separate processes; after restore the guest must issue a fresh connect,
# not merely replay serial state.
# `vsock: ready did=0x1053` is intentionally a fixed re-printable witness line so it can recur
# post-restore.
# VZErrorDomain Code=12 saturation is the recorded host bound: when observed, assert that
# refusal verbatim instead of treating it as a fightable gate failure.

vgate_name live-vsock-restore "M115a: VZVirtioSocketDevice across save/restore — post-restore guest connect accepted, or the Code=12 bound"
vgate_share none

vgate_file script.txt <<'EOF'
vsock
vsock 1208
vsock 9
echo vsock-boot-done
EOF

# Channel works at all: device enumerates, the guest connect reaches the
# host listener, and an unlistened port is refused honestly.
# warm-cold: boot (b) this leg's job is producing a REAL cold-boot state
#   for save/load to exercise — a checkpoint-restored boot leg would change
#   the provenance the spec exists to measure (ADR 0059 D7(b))
vgate_run boot -- --vsock --script '$RUN_DIR/script.txt' --script-expect 'vsock-boot-done' --timeout 90
vgate_assert boot serial-contains 'vsock: ready did=0x1053'
vgate_assert boot serial-contains 'vsock: connected port=1208'
vgate_assert boot serial-contains 'vsock: refused port=9'
vgate_assert boot output-contains 'VSOCK: ENABLED host-listen-port=1208'
vgate_assert boot output-contains 'VSOCK: host listener armed port=1208'
vgate_assert boot output-contains 'VSOCK: listener accepted guest connect dport=1208'
vgate_assert boot serial-absent '[EXC]'

# Save half: validation accepts the socket device, the guest boots and
# arms it, and the state is persisted for the load process.
vgate_run save -- --vz-restore --vsock --vz-restore-save '$RUN_DIR/vsv' \
  --vz-restore-witness 'vsock: ready did=0x1053' --timeout 90
vgate_assert save output-contains 'VZ-RESTORE: devices=vsock mode=save'
vgate_assert save output-contains 'VZ-RESTORE: validateSaveRestoreSupport passed'
vgate_assert save output-contains 'VZ-RESTORE: saveMachineStateTo completed state=2'
vgate_assert save output-contains 'VZ-RESTORE: SAVE PASS'
vgate_assert save serial-contains 'vsock: ready did=0x1053'
vgate_assert save serial-absent '[EXC]'

# Load half: a NEW process restores, resumes, and the verify command
# issues a fresh guest connect. rc 0 = the full verdict (CROSS-PROCESS
# PASS + the host listener accepting the post-restore connect); rc 1 is
# accepted ONLY for the M119e bound — `VZErrorDomain Code=12` at
# restoreMachineStateFrom, pinned verbatim by the python assert. Anything
# else FAILs.
vgate_run load -- --vz-restore --vsock --vz-restore-load '$RUN_DIR/vsv' \
  --vz-restore-witness 'vsock: ready did=0x1053' \
  --vz-restore-verify-command 'vsock 1208' \
  --vz-restore-verify-output 'vsock: connected port=1208' --timeout 90
vgate_allow_rc load 0 1
vgate_assert load output-contains 'VZ-RESTORE: devices=vsock mode=load'
vgate_assert load output-contains 'VZ-RESTORE: validateSaveRestoreSupport passed'
vgate_assert load python-archive tools/gate/spec-support/live-vsock-restore.pyar assert-load-python-01
