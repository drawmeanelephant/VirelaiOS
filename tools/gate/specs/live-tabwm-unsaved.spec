# live-tabwm-unsaved.spec — dirty-tab close interception and the unsaved-changes dialog end to end.
# Click the fixed tab close box (158,70), and use fixed 1280x720
# dialog button centers: Save (580,390), Don't Save (660,390), Cancel (715,390).
# The two clicks ride one pointer chain after one marker; fixed runner pacing is intentional, while
# all load-bearing assertions remain marker-based.
# Save must publish before WIN_UNSAVED handling and then close through WMCTL_WIN_CLOSE; the unconsumed
# kernel WIN_CLOSE is expected in that path.
# Discard must not save and must not use TABWM's local close: the kernel's DIALOG user_close releases
# the window after signalling discard. Remount the same disk to check the next launch.

vgate_name live-tabwm-unsaved "M42 UX r2: TABWM unsaved-changes dialog (dirty close interception, save + discard paths)"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file save.txt <<'EOF'
tabwm start
exec GOEDIT.ELF /host/EDIT/SAVE.TXT
EOF

vgate_file script.txt <<'EOF'
tabwm start
exec -u1000 GOEDIT.ELF
EOF

vgate_file expected.txt <<'EOF'
seed-line
EOF

vgate_file generic.txt <<'EOF'
dui close 2
EOF

vgate_file relaunch.txt <<'EOF'
vf ls /disk/GOEDIT
tabwm start
exec -u1000 GOEDIT.ELF
EOF

vgate_file script3-save.txt <<'EOF'
wm
echo unsaved-ok
EOF

vgate_file script3-discard.txt <<'EOF'
dui
wm
echo discard-ok
EOF

vgate_setup_python_archive tools/gate/spec-support/live-tabwm-unsaved.pyar setup-01

# --- boot A: the SAVE path ---
vgate_run save -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/save.txt' \
    --input-chords X --input-chords-after 'goedit: present' \
    --pointer-virtio "158,70,c;580,390,c" --pointer-virtio-after "goedit: dirty" \
    --script3 '$RUN_DIR/script3-save.txt' --script3-after "goedit: saved " --script3-delay 20 \
    --script-expect "unsaved-ok" --timeout 260

# The dirty close was INTERCEPTED: dialog opened, no immediate close.
vgate_assert save serial-contains 'tabwm: unsaved-dialog id=2'
# The Save choice: marker FIRST, then DIALOG 4 (kernel posts WIN_UNSAVED).
vgate_assert save serial-contains 'tabwm: unsaved-save'
vgate_assert save serial-contains 'goedit: saved /host/EDIT/SAVE.TXT n=11'
# The WM closed the tab through the kernel seam (the save-path asymmetry;
# the owner exits on WIN_UNSAVED before consuming the WIN_CLOSE push).
vgate_assert save serial-contains 'tabwm: win-close id=2 closed=1'
vgate_assert save serial-contains 'goedit: win_unsaved'
vgate_assert save serial-contains 'goedit OK'
# The kernel DIALOG counters moved (script3's `wm` counter line prints
# ` dialog=` among the WM counters - NOT `wm: dialog=`).
vgate_assert save serial-contains ' dialog='
vgate_assert save python-archive tools/gate/spec-support/live-tabwm-unsaved.pyar assert-save-python-01

# --- boot B: the DISCARD path ---
vgate_run discard -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script.txt' \
    --data-disk '$RUN_DIR/drafts.img' \
    --input-chords X --input-chords-after 'goedit: present' \
    --pointer-virtio "158,70,c;660,390,c" --pointer-virtio-after "goedit: checkpoint /host/EDIT/SEED.TXT" \
    --script3 '$RUN_DIR/script3-discard.txt' --script3-after "goedit OK" --script3-delay 20 \
    --script-expect "discard-ok" --timeout 260

vgate_assert discard serial-contains 'tabwm: unsaved-dialog id=2'
# The Don't Save choice: the KERNEL closes the window inside DIALOG 5.
vgate_assert discard serial-contains 'tabwm: unsaved-discard'
vgate_assert discard serial-contains 'goedit: close'
vgate_assert discard serial-contains 'goedit OK'
# The kernel registry released the window: the four fixed layers only.
vgate_assert discard serial-contains 'dui: windows=4'
vgate_assert discard serial-contains 'goedit: checkpoint /host/EDIT/SEED.TXT'
vgate_assert discard serial-absent 'tabwm: unsaved-save'
vgate_assert discard serial-absent 'goedit: saved '
vgate_assert discard serial-contains 'goedit: win_unsaved'
vgate_assert discard share-equals EDIT/SEED.TXT expected.txt

vgate_run clean -- \
    --screen '$RUN_DIR/clean' --via-virtio --data-disk '$RUN_DIR/drafts.img' \
    --script '$RUN_DIR/relaunch.txt' --script-expect 'goedit: status line=' --timeout 90
vgate_assert clean serial-contains 'vlfs: mounted /disk'
vgate_assert clean serial-contains 'goedit: read /host/EDIT/SEED.TXT n=10'
vgate_assert clean serial-absent 'vf ls:'
vgate_assert clean serial-absent '1000-0  '
vgate_assert clean serial-absent 'goedit: banner Draft:'

vgate_run cancel -- \
    --screen '$RUN_DIR/cancel' --via-virtio --cvc-snap --data-disk '$RUN_DIR/drafts.img' \
    --script '$RUN_DIR/script.txt' \
    --input-chords X --input-chords-after 'goedit: present' \
    --pointer-virtio "158,70,c;715,390,c" --pointer-virtio-after "goedit: checkpoint /host/EDIT/SEED.TXT" \
    --script3 '$RUN_DIR/generic.txt' --script3-after 'tabwm: unsaved-cancel' \
    --script-expect 'goedit OK' --timeout 90
vgate_assert cancel serial-contains 'tabwm: unsaved-cancel'
vgate_assert cancel serial-contains 'dui close: closed=2'
vgate_assert cancel serial-absent 'goedit: win_unsaved'
vgate_assert cancel share-equals EDIT/SEED.TXT expected.txt

vgate_run retained -- \
    --screen '$RUN_DIR/retained' --via-virtio --data-disk '$RUN_DIR/drafts.img' \
    --script '$RUN_DIR/relaunch.txt' --script-expect 'goedit: status line=' --timeout 90
vgate_assert retained serial-contains '1000-0  '
vgate_assert retained serial-contains 'goedit: banner Draft: SEED.TXT'
