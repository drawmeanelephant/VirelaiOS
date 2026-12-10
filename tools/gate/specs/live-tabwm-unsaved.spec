# live-tabwm-unsaved.spec — dirty-tab close interception and the unsaved-changes dialog end to end.
# Both boots dirty GOEDIT headlessly, click the fixed tab close box (158,70), and use fixed 1280x720
# dialog button centers: Save (580,390), Don't Save (660,390), Cancel (715,390).
# The two clicks ride one pointer chain after one marker; fixed runner pacing is intentional, while
# all load-bearing assertions remain marker-based.
# Save must publish before WIN_UNSAVED handling and then close through WMCTL_WIN_CLOSE; the unconsumed
# kernel WIN_CLOSE is expected in that path.
# Discard must not save and must not use TABWM's local close: the kernel's DIALOG user_close releases
# the window, the client receives WIN_CLOSE, and `dui: windows=4` proves release.

vgate_name live-tabwm-unsaved "M42 UX r2: TABWM unsaved-changes dialog (dirty close interception, save + discard paths)"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
tabwm start
exec GOEDIT.ELF
EOF

vgate_file script2.txt <<'EOF'
dui unsaved 2 1
wm
echo dirty-go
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
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2.txt' --script2-after "goedit: present" --script2-delay 15 \
    --pointer-virtio "158,70,c;580,390,c" --pointer-virtio-after "dirty-go" \
    --script3 '$RUN_DIR/script3-save.txt' --script3-after "goedit: saved " --script3-delay 20 \
    --script-expect "unsaved-ok" --timeout 260

# The dirty close was INTERCEPTED: dialog opened, no immediate close.
vgate_assert save serial-contains 'tabwm: unsaved-dialog id=2'
# The Save choice: marker FIRST, then DIALOG 4 (kernel posts WIN_UNSAVED).
vgate_assert save serial-contains 'tabwm: unsaved-save'
# The client published the seeded 10 bytes before it went anywhere.
vgate_assert save serial-contains 'goedit: saved /host/EDIT/SEED.TXT n=10'
# The WM closed the tab through the kernel seam (the save-path asymmetry;
# the owner exits on WIN_UNSAVED before consuming the WIN_CLOSE push).
vgate_assert save serial-contains 'tabwm: win-close id=2 closed=1'
vgate_assert save serial-contains 'goedit: win_unsaved'
vgate_assert save serial-contains 'goedit OK'
# The kernel DIALOG counters moved (script3's `wm` counter line prints
# ` dialog=` among the WM counters - NOT `wm: dialog=`).
vgate_assert save serial-contains ' dialog='
vgate_assert save serial-absent '[EXC] parking:'
vgate_assert save python-archive tools/gate/spec-support/live-tabwm-unsaved.pyar assert-save-python-01

# --- boot B: the DISCARD path ---
vgate_run discard -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2.txt' --script2-after "goedit: present" --script2-delay 15 \
    --pointer-virtio "158,70,c;660,390,c" --pointer-virtio-after "dirty-go" \
    --script3 '$RUN_DIR/script3-discard.txt' --script3-after "goedit OK" --script3-delay 20 \
    --script-expect "discard-ok" --timeout 260

vgate_assert discard serial-contains 'tabwm: unsaved-dialog id=2'
# The Don't Save choice: the KERNEL closes the window inside DIALOG 5.
vgate_assert discard serial-contains 'tabwm: unsaved-discard'
vgate_assert discard serial-contains 'goedit: close'
vgate_assert discard serial-contains 'goedit OK'
# The kernel registry released the window: the four fixed layers only.
vgate_assert discard serial-contains 'dui: windows=4'
# The asymmetry, negatively proven: NEITHER the save marker NOR the dialog's
# own response fires on this boot - "Don't Save" means the bytes stay unpublished.
vgate_assert discard serial-absent 'tabwm: unsaved-save'
vgate_assert discard serial-absent 'goedit: saved '
vgate_assert discard serial-absent 'goedit: win_unsaved'
vgate_assert discard serial-absent '[EXC] parking:'
