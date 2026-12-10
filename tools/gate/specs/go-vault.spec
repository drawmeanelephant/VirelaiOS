# go-vault.spec — GOVAULT acceptance under the Go seat: vault lifecycle, receipts, bundles, save_state, TOTP, provisioning consent, mutation, K=3.
# vgate_repeat reuses the armed share: reset vault/reference files only where designed; RECEIPTS.TXT intentionally accumulates as evidence.
# App copy uses the seat primary selection, not kernel clipboard; `clip: empty` is the invariant that secrets never enter the kernel buffer.
# Selection clearing overwrites with `[cleared]` because kind-27 refuses empty publishes.
# Provisioning is mode-new on iteration 1 and replace later; SECRETS.TXT persists and the file ABI cannot delete rows.
# Consent prompts are modal: pre-arm grant input and off-button pointer presses must not answer or focus through them.
# Run 09 consents exactly one ask per boot because the modal owns the keyboard while standing.
# HOST PREREQUISITES: setup checks vault/seat/mail/irc ELFs.
# exec-order: assert-proven — stage gates anchor only on seat/app output.

vgate_name go-vault "M148a #2804 + M148b #2805 + M196d #3433 + M196e #3445 + M216l #3951: PBKDF2/AES-GCM vault — masked unlock, entry store, per-entry reveal, copy-with-expiry on the seat selection, idle lock, named refusals, receipts file + Receipts view; K=3, + the slot-96 provision leg: 'p' asks, the seat consents, GOMAIL reads the bound row back, + the acceptance journey: two consent-provisioned rows (GOMAIL+GOIRC consume, ghost names secret_not_found), + the secret-ask arm delay: no grant before armed, pointer Grant/Deny answers, outside presses swallowed, + #4072 entry edit/delete mutation verbs with confirm, receipts, and persistence"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 3

# Every iteration must find no vault on the share, so the app boots into the create face again —
# 'govault: new vault' is the chords gate.
vgate_file script-01.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm GOVAULT/VAULT.BIN
wm
exec GOTABWM.ELF
EOF

vgate_file script2-01.txt <<'EOF'
dui focus 0
exec GOVAULT.ELF
EOF

vgate_file script-02.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm GOVAULT/VAULT.REF
vf clone GOVAULT/VAULT.BIN GOVAULT/VAULT.REF
wm
exec GOTABWM.ELF
EOF

vgate_file script2-02.txt <<'EOF'
dui focus 0
exec GOVAULT.ELF
EOF

vgate_file script3-02.txt <<'EOF'
clip
echo rx-vault-done
EOF

vgate_file script-03.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
wm
exec GOTABWM.ELF
EOF

vgate_file script2-03.txt <<'EOF'
dui focus 0
exec GOVAULT.ELF
EOF

# Tamper legs need no seat: the refusals live in the load/unlock path.
vgate_file script-04.txt <<'EOF'
vf rm GOVAULT/VAULT.BIN
vf clone GOVAULT/VAULT.REF GOVAULT/VAULT.BIN
vf open GOVAULT/VAULT.BIN
vf truncate 0 61
vf close 0
exec GOVAULT.ELF
EOF

vgate_file script-05.txt <<'EOF'
vf rm GOVAULT/VAULT.BIN
vf clone GOVAULT/VAULT.REF GOVAULT/VAULT.BIN
vf open GOVAULT/VAULT.BIN
vf write 0 4
vf close 0
exec GOVAULT.ELF
EOF

vgate_setup_python_archive tools/gate/spec-support/go-vault.pyar setup-01

# run 01: create, add, reveal, copy, lock, unlock, quit
vgate_run 01 -- \
    --screen '$RUN_DIR/vault-screen-01' \
    --via-virtio \
    --script '$RUN_DIR/script-01.txt' \
    --script2 '$RUN_DIR/script2-01.txt' \
    --script2-after 'gotabwm: registered' \
    --input-chords 'h,u,n,t,e,r,2,return,h,u,n,t,e,r,2,return,a,w,i,f,i,tab,s,3,c,r,3,t,tab,h,o,m,e,return,return,r,c,ctrl-l,h,u,n,t,e,r,2,return,escape,escape' \
    --input-chords-after 'govault: new vault' \
    --script-expect 'govault: exiting 0' --timeout 240

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'gotabwm: registered'
vgate_assert 01 serial-contains 'exec: loaded GOVAULT.ELF'
vgate_assert 01 serial-contains 'govault: open id='
vgate_assert 01 serial-contains 'govault: declare accepted'
vgate_assert 01 serial-contains 'govault: new vault'
vgate_assert 01 serial-contains 'govault: iterations '
vgate_assert 01 serial-contains 'govault: saved'
vgate_assert 01 serial-contains 'govault: unlocked n=0'
vgate_assert 01 serial-contains 'govault: added'
vgate_assert 01 serial-contains 'govault: revealed'
vgate_assert 01 serial-contains 'govault: copied'
vgate_assert 01 serial-contains 'govault: locked'
vgate_assert 01 serial-contains 'govault: unlocked n=1'
vgate_assert 01 serial-contains 'govault: close'
vgate_assert 01 serial-contains 'govault OK'
vgate_assert 01 serial-contains 'govault: exiting 0'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'
vgate_assert 01 serial-contains 'gotabwm: sel pub id='
vgate_assert 01 python-archive tools/gate/spec-support/go-vault.pyar assert-01-python-01
vgate_assert 01 python-archive tools/gate/spec-support/go-vault.pyar assert-01-python-02

# run 02: copy expiry — the 30 s lease overwrites the selection
vgate_run 02 -- \
    --screen '$RUN_DIR/vault-screen-02' \
    --via-virtio \
    --script '$RUN_DIR/script-02.txt' \
    --script2 '$RUN_DIR/script2-02.txt' \
    --script2-after 'gotabwm: registered' \
    --input-chords 'h,u,n,t,e,r,2,return,c' \
    --input-chords-after 'govault: locked' \
    --script3 '$RUN_DIR/script3-02.txt' \
    --script3-after 'govault: clip expired' \
    --script-expect 'rx-vault-done' --timeout 240

vgate_assert 02 serial-contains 'gotabwm: registered'
vgate_assert 02 serial-contains 'exec: loaded GOVAULT.ELF'
vgate_assert 02 serial-contains 'govault: locked'
vgate_assert 02 serial-contains 'govault: unlocked n=1'
vgate_assert 02 serial-contains 'govault: copied'
vgate_assert 02 serial-contains 'govault: clip expired'
vgate_assert 02 python-archive tools/gate/spec-support/go-vault.pyar assert-02-python-01
# The KERNEL clipboard was never touched — our lane is the selection.
vgate_assert 02 serial-contains 'clip: empty'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'

# run 03: wrong passphrase is `unlock failed`, nothing more specific
vgate_run 03 -- \
    --screen '$RUN_DIR/vault-screen-03' \
    --via-virtio \
    --script '$RUN_DIR/script-03.txt' \
    --script2 '$RUN_DIR/script2-03.txt' \
    --script2-after 'gotabwm: registered' \
    --input-chords 'b,a,d,p,a,s,s,return,h,u,n,t,e,r,2,return,escape,escape' \
    --input-chords-after 'govault: locked' \
    --script-expect 'govault: exiting 0' --timeout 240

vgate_assert 03 serial-contains 'exec: loaded GOVAULT.ELF'
vgate_assert 03 serial-contains 'govault: locked'
vgate_assert 03 serial-contains 'govault: unlock failed'
vgate_assert 03 serial-contains 'govault: unlocked n=1'
vgate_assert 03 serial-contains 'govault OK'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'

# run 04: ciphertext tamper refuses as `unlock failed`
vgate_run 04 -- \
    --screen '$RUN_DIR/vault-screen-04' \
    --via-virtio \
    --script '$RUN_DIR/script-04.txt' \
    --input-chords 'h,u,n,t,e,r,2,return,escape' \
    --input-chords-after 'govault: locked' \
    --script-expect 'govault: exiting 0' --timeout 240

vgate_assert 04 serial-contains 'vf: open GOVAULT/VAULT.BIN'
vgate_assert 04 serial-contains 'vf: truncate 0 size=61 ok'
vgate_assert 04 serial-contains 'exec: loaded GOVAULT.ELF'
vgate_assert 04 serial-contains 'govault: locked'
vgate_assert 04 serial-contains 'govault: unlock failed'
vgate_assert 04 serial-absent 'govault: bad file'
vgate_assert 04 serial-absent 'govault: unlocked'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'

# run 05: magic tamper refuses as `bad file`
vgate_run 05 -- \
    --screen '$RUN_DIR/vault-screen-05' \
    --via-virtio \
    --script '$RUN_DIR/script-05.txt' \
    --input-chords 'escape' \
    --input-chords-after 'govault: bad file' \
    --script-expect 'govault: exiting 0' --timeout 240

vgate_assert 05 serial-contains 'vf: write 0 n=4 wrote=4'
vgate_assert 05 serial-contains 'exec: loaded GOVAULT.ELF'
vgate_assert 05 serial-contains 'govault: bad file'
vgate_assert 05 serial-absent 'govault: unlock failed'
vgate_assert 05 serial-absent 'govault: unlocked'
vgate_assert 05 serial-contains 'govault OK'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'

# run 06: acceptance — the receipts face lists the journey in order
# The 'v' chord rides --input-string (printable-only) gated on 'govault: clip expired', so the
# receipts listing lands after the lease fire exactly as the card orders it; the run ends on
# 'govault: receipts end', which the app prints only after every row marker, so the assert sees
# the whole listing.
vgate_file script-06.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm GOVAULT/VAULT.BIN
wm
exec GOTABWM.ELF
EOF

vgate_file script2-06.txt <<'EOF'
dui focus 0
exec GOVAULT.ELF
EOF

vgate_run 06 -- \
    --screen '$RUN_DIR/vault-screen-06' \
    --via-virtio \
    --script '$RUN_DIR/script-06.txt' \
    --script2 '$RUN_DIR/script2-06.txt' \
    --script2-after 'gotabwm: registered' \
    --input-chords 'h,u,n,t,e,r,2,return,h,u,n,t,e,r,2,return,a,b,a,n,k,tab,h,u,n,t,e,r,3,tab,s,a,v,i,n,g,s,return,return,ctrl-l,h,u,n,t,e,r,2,return,r,c' \
    --input-chords-after 'govault: new vault' \
    --input-string 'v' \
    --input-string-after 'govault: clip expired' \
    --script-expect 'govault: receipts end' --timeout 240

vgate_assert 06 serial-contains 'gotabwm: registered'
vgate_assert 06 serial-contains 'exec: loaded GOVAULT.ELF'
vgate_assert 06 serial-contains 'govault: new vault'
vgate_assert 06 serial-contains 'govault: iterations '
vgate_assert 06 serial-contains 'govault: saved'
vgate_assert 06 serial-contains 'govault: unlocked n=0'
vgate_assert 06 serial-contains 'govault: added'
vgate_assert 06 serial-contains 'govault: locked'
vgate_assert 06 serial-contains 'govault: unlocked n=1'
vgate_assert 06 serial-contains 'govault: revealed'
vgate_assert 06 serial-contains 'govault: copied'
vgate_assert 06 serial-contains 'govault: clip expired'
vgate_assert 06 serial-contains 'govault: receipts end'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 serial-absent 'exited status=139'
vgate_assert 06 python-archive tools/gate/spec-support/go-vault.pyar assert-06-python-01
vgate_assert 06 share-contains GOVAULT/RECEIPTS.TXT 'reveal bank'
vgate_assert 06 share-contains GOVAULT/RECEIPTS.TXT 'copy bank'
# Every row is "<epoch> <action> <name>", the tail is the leg's journey in order, the names are
# the stored entry's — and no secret material ever lands in it.
vgate_assert 06 python-archive tools/gate/spec-support/go-vault.pyar assert-06-python-02
vgate_assert 06 python-archive tools/gate/spec-support/go-vault.pyar assert-06-python-03

# run 07: export -> fresh vault -> import, one boot
vgate_file script-07.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm GOVAULT/EXPORT.GVLX
wm
exec GOTABWM.ELF
EOF

vgate_file script2-07.txt <<'EOF'
dui focus 0
exec GOVAULT.ELF
EOF

vgate_file script3-07.txt <<'EOF'
vf rm GOVAULT/VAULT.BIN
dui focus 0
exec GOVAULT.ELF
EOF

vgate_run 07 -- \
    --screen '$RUN_DIR/vault-screen-07' \
    --via-virtio --cvc-snap --snapshot-out '$RUN_DIR/snap-07' \
    --snapshot-after 'govault: import added=3 skipped=0' \
    --snapshot-after 'govault: revealed' \
    --snapshot-after 'govault: copied' \
    --snapshot-after 'govault: state saved' \
    --snapshot-after 'gotabwm: snapshot saved' \
    --script '$RUN_DIR/script-07.txt' \
    --script2 '$RUN_DIR/script2-07.txt' \
    --script2-after 'gotabwm: registered' \
    --input-string $'hunter2\namail\nletmein\nwork\nGEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ\napad\nabcd\nside\n\neEXPORT.GVLX\nxport1\nxport1\n' \
    --input-string-after 'govault: locked' \
    --script3 '$RUN_DIR/script3-07.txt' \
    --script3-after 'govault: export n=3' \
    --input-chords 'f,r,e,s,h,9,return,f,r,e,s,h,9,return,i,E,X,P,O,R,T,.,G,V,L,X,return,x,p,o,r,t,1,return,up,up,r,c,ctrl-shift-s' \
    --input-chords-after 'govault: new vault' \
    --script-expect 'gotabwm: snapshot saved' --timeout 300

vgate_assert 07 serial-contains 'gotabwm: registered'
vgate_assert 07 serial-contains 'exec: loaded GOVAULT.ELF'
vgate_assert 07 serial-contains 'govault: locked'
vgate_assert 07 serial-contains 'govault: unlocked n=1'
vgate_assert 07 serial-contains 'govault: added'
vgate_assert 07 serial-contains 'govault: pick save /host/GOVAULT/EXPORT.GVLX'
vgate_assert 07 serial-contains 'govault: export n=3 bytes='
vgate_assert 07 serial-contains 'govault: new vault'
vgate_assert 07 serial-contains 'govault: iterations '
vgate_assert 07 serial-contains 'govault: unlocked n=0'
vgate_assert 07 serial-contains 'govault: pick open /host/GOVAULT/EXPORT.GVLX'
vgate_assert 07 serial-contains 'govault: import added=3 skipped=0'
vgate_assert 07 serial-contains 'govault: revealed'
vgate_assert 07 serial-contains 'govault: copied'
vgate_assert 07 serial-contains 'gotabwm: state ask id='
vgate_assert 07 serial-contains 'govault: state saved'
vgate_assert 07 serial-contains 'gotabwm: state save id='
vgate_assert 07 serial-contains 'len=23 ver=1'
vgate_assert 07 serial-contains 'gotabwm: snapshot saved'
vgate_assert 07 serial-absent 'hunter3'
vgate_assert 07 serial-absent 'letmein'
vgate_assert 07 serial-absent 'GEZDGNBVGY3TQOJQ'
vgate_assert 07 serial-absent 'xport1'
vgate_assert 07 serial-absent '[EXC] parking:'
vgate_assert 07 serial-absent 'exited status=139'
# Import is an entry mutation: the crash-safe vault publish lands before the import success
# marker and audit row, never after them.
vgate_assert 07 python-archive tools/gate/spec-support/go-vault.pyar assert-07-python-01
vgate_assert 07 python-archive tools/gate/spec-support/go-vault.pyar assert-07-python-02
vgate_assert 07 python-archive tools/gate/spec-support/go-vault.pyar assert-07-python-03
vgate_assert 07 share-contains GOVAULT/RECEIPTS.TXT 'import added=3 skipped=0'
vgate_assert 07 share-contains SESSION.TABS '/host/GOVAULT/VAULT.BIN'
vgate_assert 07 snapshot-archive 'snap-07-*.raw' tools/gate/spec-support/go-vault.pyar assert-07-snapshot-01

# run 08: 'p' provisions through the slot-96 ask seam
# Consent is meaningful only after the presented prompt arms: early 'g' input is swallowed, while keyboard and pointer grants share the armed window. The dead 10.0.0.2 transport is never the verdict.
vgate_file script-08.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm GOVAULT/VAULT.BIN
wm
exec GOTABWM.ELF
EOF

vgate_file script2-08.txt <<'EOF'
dui focus 0
exec GOVAULT.ELF
EOF

vgate_file script3-08.txt <<'EOF'
exec GOMAIL.ELF boxes
EOF

vgate_run 08 -- \
    --screen '$RUN_DIR/vault-screen-08' \
    --via-virtio \
    --script '$RUN_DIR/script-08.txt' \
    --script2 '$RUN_DIR/script2-08.txt' \
    --script2-after 'gotabwm: registered' \
    --input-string $'hunter2\nhunter2\namail-gate\npw-gate-7\n\n\np' \
    --input-string-after 'govault: new vault' \
    --input-chords 'g' \
    --input-chords-after 'gotabwm: secret-ask name=GOVAULT.ELF key=mail-gate' \
    --pointer-virtio '710,45,c' \
    --pointer-virtio-after 'gotabwm: secret armed name=GOVAULT.ELF key=mail-gate' \
    --script3 '$RUN_DIR/script3-08.txt' \
    --script3-after 'govault: provision-grant mail-gate' \
    --script-expect 'gomail: secret mail-gate' --timeout 240

vgate_assert 08 serial-contains 'gotabwm: registered'
vgate_assert 08 serial-contains 'exec: loaded GOVAULT.ELF'
vgate_assert 08 serial-contains 'govault: new vault'
vgate_assert 08 serial-contains 'govault: added'
vgate_assert 08 serial-contains 'govault: provision mail-gate'
vgate_assert 08 serial-contains 'gotabwm: secret-ask name=GOVAULT.ELF key=mail-gate'
vgate_assert 08 serial-contains 'apps=GOMAIL.ELF'
vgate_assert 08 serial-contains 'gotabwm: secret armed name=GOVAULT.ELF key=mail-gate'
vgate_assert 08 serial-contains 'gotabwm: secret grant name=GOVAULT.ELF key=mail-gate'
# The asker's own verdict read, then the consumer's slot-70 read-back in the same boot.
vgate_assert 08 serial-contains 'govault: provision-grant mail-gate'
vgate_assert 08 serial-contains 'exec: loaded GOMAIL.ELF'
vgate_assert 08 serial-contains 'gomail: secret mail-gate'
# The secret never reaches serial — not in the ask marshal (names only), not in the modal, not
# in a marker.
vgate_assert 08 serial-absent 'pw-gate-7'
vgate_assert 08 serial-absent '[EXC] parking:'
vgate_assert 08 serial-absent 'exited status=139'
vgate_assert 08 python-archive tools/gate/spec-support/go-vault.pyar assert-08-python-01
vgate_assert 08 share-contains GOVAULT/RECEIPTS.TXT 'provision mail-gate'
vgate_assert 08 share-contains GOVAULT/RECEIPTS.TXT 'provision-grant mail-gate'
# Commit persisted: the share's SECRETS.TXT holds the app-bound row the kernel wrote (the host
# reads what the guest file ABI cannot — the class denial is in-guest by construction).
vgate_assert 08 python-archive tools/gate/spec-support/go-vault.pyar assert-08-python-02

# run 09: the acceptance journey — one boot, all legs
# The secrets stay off the wire: 'pw-gate-7' and 'sasl-gate-9' never print — the asks marshal
# names only, argv carries the row name, and SECRETS.TXT is the share's only copy of either
# value.
vgate_file script-09.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm GOVAULT/VAULT.BIN
wm
exec GOTABWM.ELF
EOF

vgate_file script2-09.txt <<'EOF'
dui focus 0
exec GOVAULT.ELF
EOF

vgate_file script3-09.txt <<'EOF'
exec GOIRC.ELF --host=10.0.0.2 --nick=gate --plain --sasl=gate --no-reconnect --max-ms 15000
exec GOMAIL.ELF --tls --user ghost fetch INBOX
exec GOMAIL.ELF boxes
EOF

vgate_run 09 -- \
    --screen '$RUN_DIR/vault-screen-09' \
    --via-virtio \
    --script '$RUN_DIR/script-09.txt' \
    --script2 '$RUN_DIR/script2-09.txt' \
    --script2-after 'gotabwm: registered' \
    --input-string $'hunter2\nhunter2\nairc-gate\nsasl-gate-9\n\n\np' \
    --input-string-after 'govault: new vault' \
    --input-chords 'g' \
    --input-chords-after 'gotabwm: secret armed name=GOVAULT.ELF key=irc-gate' \
    --script3 '$RUN_DIR/script3-09.txt' \
    --script3-after 'govault: provision-grant irc-gate' \
    --script-expect 'gomail: secret mail-gate' --timeout 300

vgate_assert 09 serial-contains 'gotabwm: registered'
vgate_assert 09 serial-contains 'exec: loaded GOVAULT.ELF'
vgate_assert 09 serial-contains 'govault: new vault'
vgate_assert 09 serial-contains 'govault: added'
vgate_assert 09 serial-contains 'govault: provision irc-gate'
vgate_assert 09 serial-contains 'gotabwm: secret-ask name=GOVAULT.ELF key=irc-gate'
vgate_assert 09 serial-contains 'apps=GOIRC.ELF'
vgate_assert 09 serial-contains 'gotabwm: secret armed name=GOVAULT.ELF key=irc-gate'
vgate_assert 09 serial-contains 'gotabwm: secret grant name=GOVAULT.ELF key=irc-gate'
vgate_assert 09 serial-contains 'govault: provision-grant irc-gate'
vgate_assert 09 serial-absent 'govault: provision mail-gate'
# The consumers' slot-70 read-backs in the same boot: GOIRC's dial boundary only prints after
# its row resolved; GOMAIL's marker is the run's own end gate.
vgate_assert 09 serial-contains 'exec: loaded GOMAIL.ELF'
vgate_assert 09 serial-contains 'exec: loaded GOIRC.ELF'
vgate_assert 09 serial-contains 'goirc: dial 10.0.0.2 6667 plain'
vgate_assert 09 serial-contains 'goirc: closed'
vgate_assert 09 serial-contains 'gomail: refuse secret_not_found mail-ghost'
vgate_assert 09 serial-contains 'gomail: secret mail-gate'
vgate_assert 09 serial-absent 'pw-gate-7'
vgate_assert 09 serial-absent 'sasl-gate-9'
vgate_assert 09 serial-absent 'goirc: sasl secret_not_found irc-gate'
vgate_assert 09 serial-absent 'goirc: refuse sasl-argv'
vgate_assert 09 serial-absent '[EXC] parking:'
vgate_assert 09 serial-absent 'exited status=139'
vgate_assert 09 python-archive tools/gate/spec-support/go-vault.pyar assert-09-python-01
vgate_assert 09 share-contains GOVAULT/RECEIPTS.TXT 'provision irc-gate'
vgate_assert 09 share-contains GOVAULT/RECEIPTS.TXT 'provision-grant irc-gate'
# Both rows persisted: irc-gate was written by THIS boot's consent, mail-gate by run 08's
# earlier in the iteration — the host reads what the guest file ABI cannot (the class denial is
# in-guest by construction).
vgate_assert 09 python-archive tools/gate/spec-support/go-vault.pyar assert-09-python-02

# run 10: the consent answers to the pointer
# The pointer answer leg: 'p' stages the entry mail-ptr, and the Grant button's press lands
# through --pointer-virtio at its plate coordinates — (710,45) is the Grant rect's center on the
# 1280x720 layout, shared with the hit-test's own geometry.
vgate_file script-10.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm GOVAULT/VAULT.BIN
wm
exec GOTABWM.ELF
EOF

vgate_file script2-10.txt <<'EOF'
dui focus 0
exec GOVAULT.ELF
EOF

vgate_file script3-10.txt <<'EOF'
exec GOMAIL.ELF --user ptr boxes
EOF

vgate_run 10 -- \
    --screen '$RUN_DIR/vault-screen-10' \
    --via-virtio \
    --script '$RUN_DIR/script-10.txt' \
    --script2 '$RUN_DIR/script2-10.txt' \
    --script2-after 'gotabwm: registered' \
    --input-string $'hunter2\nhunter2\namail-ptr\npw-ptr-3\n\n\np' \
    --input-string-after 'govault: new vault' \
    --pointer-virtio '710,45,c' \
    --pointer-virtio-after 'gotabwm: secret armed name=GOVAULT.ELF key=mail-ptr' \
    --script3 '$RUN_DIR/script3-10.txt' \
    --script3-after 'govault: provision-grant mail-ptr' \
    --script-expect 'gomail: secret mail-ptr' --timeout 240

vgate_assert 10 serial-contains 'gotabwm: registered'
vgate_assert 10 serial-contains 'exec: loaded GOVAULT.ELF'
vgate_assert 10 serial-contains 'govault: new vault'
vgate_assert 10 serial-contains 'govault: added'
vgate_assert 10 serial-contains 'govault: provision mail-ptr'
vgate_assert 10 serial-contains 'gotabwm: secret-ask name=GOVAULT.ELF key=mail-ptr'
vgate_assert 10 serial-contains 'gotabwm: secret armed name=GOVAULT.ELF key=mail-ptr'
vgate_assert 10 serial-contains 'gotabwm: secret grant name=GOVAULT.ELF key=mail-ptr'
vgate_assert 10 serial-contains 'govault: provision-grant mail-ptr'
vgate_assert 10 serial-contains 'exec: loaded GOMAIL.ELF'
vgate_assert 10 serial-contains 'gomail: secret mail-ptr'
vgate_assert 10 serial-absent 'pw-ptr-3'
vgate_assert 10 serial-absent '[EXC] parking:'
vgate_assert 10 serial-absent 'exited status=139'
vgate_assert 10 python-archive tools/gate/spec-support/go-vault.pyar assert-10-python-01
vgate_assert 10 share-contains GOVAULT/RECEIPTS.TXT 'provision mail-ptr'
vgate_assert 10 share-contains GOVAULT/RECEIPTS.TXT 'provision-grant mail-ptr'
vgate_assert 10 python-archive tools/gate/spec-support/go-vault.pyar assert-10-python-02

# run 11: an outside press is swallowed, not a dismiss -
# The modal leg for the pointer: 'p' stages mail-out, then four presses ride --pointer-virtio in
# order — (490,45) is INSIDE the plate but off the buttons, (100,11) is the rail's first cell,
# (338,702) is the PWR chrome button, and (772,45) is Deny.
vgate_file script-11.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm GOVAULT/VAULT.BIN
wm
exec GOTABWM.ELF
EOF

vgate_file script2-11.txt <<'EOF'
dui focus 0
exec GOVAULT.ELF
EOF

vgate_file script3-11.txt <<'EOF'
exec GOMAIL.ELF --user out boxes
EOF

vgate_run 11 -- \
    --screen '$RUN_DIR/vault-screen-11' \
    --via-virtio \
    --script '$RUN_DIR/script-11.txt' \
    --script2 '$RUN_DIR/script2-11.txt' \
    --script2-after 'gotabwm: registered' \
    --input-string $'hunter2\nhunter2\namail-out\npw-out-4\n\n\np' \
    --input-string-after 'govault: new vault' \
    --pointer-virtio '490,45,c;100,11,c;338,702,c;772,45,c' \
    --pointer-virtio-after 'gotabwm: secret-ask name=GOVAULT.ELF key=mail-out' \
    --script3 '$RUN_DIR/script3-11.txt' \
    --script3-after 'govault: provision-deny mail-out' \
    --script-expect 'gomail: refuse secret_not_found mail-out' --timeout 240

vgate_assert 11 serial-contains 'gotabwm: registered'
vgate_assert 11 serial-contains 'exec: loaded GOVAULT.ELF'
vgate_assert 11 serial-contains 'govault: new vault'
vgate_assert 11 serial-contains 'govault: added'
vgate_assert 11 serial-contains 'govault: provision mail-out'
vgate_assert 11 serial-contains 'gotabwm: secret-ask name=GOVAULT.ELF key=mail-out'
vgate_assert 11 serial-contains 'gotabwm: secret armed name=GOVAULT.ELF key=mail-out'
vgate_assert 11 serial-contains 'gotabwm: secret decline name=GOVAULT.ELF key=mail-out'
vgate_assert 11 serial-contains 'govault: provision-deny mail-out'
vgate_assert 11 serial-contains 'exec: loaded GOMAIL.ELF'
vgate_assert 11 serial-contains 'gomail: refuse secret_not_found mail-out'
vgate_assert 11 serial-absent 'gotabwm: secret grant name=GOVAULT.ELF key=mail-out'
vgate_assert 11 serial-absent 'pw-out-4'
vgate_assert 11 serial-absent '[EXC] parking:'
vgate_assert 11 serial-absent 'exited status=139'
# The off-plate presses must not have moved anything: no focus or chrome-open transition may
# appear between the ask marker and the decline — and on an unmodal build (where the decline
# never lands, so the window runs to the log's end) the escaped press's own marker is the
# failure the assert names, the card's second red half.
vgate_assert 11 python-archive tools/gate/spec-support/go-vault.pyar assert-11-python-01
vgate_assert 11 share-contains GOVAULT/RECEIPTS.TXT 'provision mail-out'
vgate_assert 11 share-contains GOVAULT/RECEIPTS.TXT 'provision-deny mail-out'

# run 12: edit/delete mutation verbs
vgate_file script-12.txt <<'EOF2'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm GOVAULT/VAULT.BIN
wm
exec GOTABWM.ELF
EOF2

vgate_file script2-12.txt <<'EOF2'
dui focus 0
exec GOVAULT.ELF
EOF2

vgate_run 12 -- \
    --screen '$RUN_DIR/vault-screen-12' \
    --via-virtio \
    --script '$RUN_DIR/script-12.txt' \
    --script2 '$RUN_DIR/script2-12.txt' \
    --script2-after 'gotabwm: registered' \
    --input-chords 'h,u,n,t,e,r,2,return,h,u,n,t,e,r,2,return,a,o,n,e,tab,o,l,d,p,a,s,s,tab,f,i,r,s,t,return,return,a,g,o,n,e,tab,k,i,l,l,m,e,tab,t,r,a,s,h,return,return,up,E,tab,tab,tab,0,return,E,tab,backspace,backspace,backspace,backspace,backspace,backspace,backspace,r,o,t,a,t,e,d,9,tab,tab,return,down,d,n,d,y,ctrl-l,h,u,n,t,e,r,2,return,escape,escape' \
    --input-chords-after 'govault: new vault' \
    --script-expect 'govault: exiting 0' --timeout 240

vgate_assert 12 serial-contains 'gotabwm: registered'
vgate_assert 12 serial-contains 'exec: loaded GOVAULT.ELF'
vgate_assert 12 serial-contains 'govault: new vault'
vgate_assert 12 serial-contains 'govault: added'
vgate_assert 12 serial-contains 'govault: refused bad totp'
vgate_assert 12 serial-contains 'govault: edited'
vgate_assert 12 serial-contains 'govault: delete cancelled'
vgate_assert 12 serial-contains 'govault: deleted'
vgate_assert 12 serial-contains 'govault: locked'
vgate_assert 12 serial-contains 'govault: unlocked n=1'
vgate_assert 12 serial-contains 'govault: exiting 0'
# The mutation/persistence ordering is the proof, not just marker presence: each mutation's
# crash-safe publish precedes its committed marker, and the re-opened vault still has exactly
# the one surviving row.
vgate_assert 12 python-archive tools/gate/spec-support/go-vault.pyar assert-12-python-01
# The receipt lane carries edit/delete metadata rows, never field material.
vgate_assert 12 share-contains GOVAULT/RECEIPTS.TXT 'edit one'
vgate_assert 12 share-contains GOVAULT/RECEIPTS.TXT 'delete gone'
vgate_assert 12 serial-absent 'hunter2'
vgate_assert 12 serial-absent 'oldpass'
vgate_assert 12 serial-absent 'rotated9'
vgate_assert 12 serial-absent 'killme'
vgate_assert 12 serial-absent '[EXC] parking:'
vgate_assert 12 serial-absent 'exited status=139'
vgate_assert 12 python-archive tools/gate/spec-support/go-vault.pyar assert-12-python-02

# runs 13-16: conditional rotate/revoke
vgate_file script-13.txt <<'EOF3'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm GOVAULT/VAULT.BIN
wm
exec GOTABWM.ELF
EOF3

vgate_file script2-13.txt <<'EOF3'
dui focus 0
exec GOVAULT.ELF
EOF3

vgate_run 13 -- \
    --screen '$RUN_DIR/vault-screen-13' \
    --via-virtio \
    --script '$RUN_DIR/script-13.txt' \
    --script2 '$RUN_DIR/script2-13.txt' \
    --script2-after 'gotabwm: registered' \
    --input-string $'hunter2\nhunter2\nabank-gate\nvault-one\n\n\np' \
    --input-string-after 'govault: new vault' \
    --input-chords 'g' \
    --input-chords-after 'gotabwm: secret armed name=GOVAULT.ELF key=bank-gate' \
    --script-expect 'govault: provision-grant bank-gate' --timeout 240

vgate_assert 13 serial-contains 'govault: provision bank-gate'
vgate_assert 13 serial-contains 'gotabwm: secret-ask name=GOVAULT.ELF key=bank-gate'
vgate_assert 13 serial-contains 'gotabwm: secret grant name=GOVAULT.ELF key=bank-gate'
vgate_assert 13 serial-contains 'govault: provision-grant bank-gate'
vgate_assert 13 serial-absent 'vault-one'
vgate_assert 13 serial-absent '[EXC] parking:'
vgate_assert 13 python-archive tools/gate/spec-support/go-vault.pyar assert-13-python-01

vgate_file script-14.txt <<'EOF3'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm GOVAULT/VAULT.BIN
wm
exec GOTABWM.ELF
EOF3

vgate_file script2-14.txt <<'EOF3'
dui focus 0
exec GOVAULT.ELF
EOF3

vgate_run 14 -- \
    --screen '$RUN_DIR/vault-screen-14' \
    --via-virtio \
    --script '$RUN_DIR/script-14.txt' \
    --script2 '$RUN_DIR/script2-14.txt' \
    --script2-after 'gotabwm: registered' \
    --input-string $'hunter2\nhunter2\nabank-gate\nvault-two\n\n\nR' \
    --input-string-after 'govault: new vault' \
    --input-chords 'g' \
    --input-chords-after 'gotabwm: secret armed name=GOVAULT.ELF key=bank-gate' \
    --script-expect 'govault: rotate-grant bank-gate' --timeout 240

vgate_assert 14 serial-contains 'govault: rotate bank-gate'
vgate_assert 14 serial-contains 'gotabwm: secret-ask name=GOVAULT.ELF key=bank-gate'
vgate_assert 14 serial-contains 'gotabwm: secret-ask name=GOVAULT.ELF key=bank-gate replace'
vgate_assert 14 serial-contains 'gotabwm: secret grant name=GOVAULT.ELF key=bank-gate'
vgate_assert 14 serial-contains 'govault: rotate-grant bank-gate'
vgate_assert 14 serial-absent 'vault-one'
vgate_assert 14 serial-absent 'vault-two'
vgate_assert 14 serial-absent '[EXC] parking:'
vgate_assert 14 share-contains GOVAULT/RECEIPTS.TXT 'rotate bank-gate'
vgate_assert 14 share-contains GOVAULT/RECEIPTS.TXT 'rotate-grant bank-gate'
vgate_assert 14 python-archive tools/gate/spec-support/go-vault.pyar assert-14-python-01

vgate_file script-15.txt <<'EOF3'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm GOVAULT/VAULT.BIN
wm
exec GOTABWM.ELF
EOF3

vgate_file script2-15.txt <<'EOF3'
dui focus 0
exec GOVAULT.ELF
EOF3

vgate_run 15 -- \
    --screen '$RUN_DIR/vault-screen-15' \
    --via-virtio \
    --script '$RUN_DIR/script-15.txt' \
    --script2 '$RUN_DIR/script2-15.txt' \
    --script2-after 'gotabwm: registered' \
    --input-string $'hunter2\nhunter2\nabank-gate\nvault-two\n\n\nX' \
    --input-string-after 'govault: new vault' \
    --input-chords 'g' \
    --input-chords-after 'gotabwm: secret armed name=GOVAULT.ELF key=bank-gate' \
    --script-expect 'govault: revoke-grant bank-gate' --timeout 240

vgate_assert 15 serial-contains 'govault: revoke bank-gate'
vgate_assert 15 serial-contains 'gotabwm: secret-ask name=GOVAULT.ELF key=bank-gate'
vgate_assert 15 serial-contains 'gotabwm: secret-ask name=GOVAULT.ELF key=bank-gate revoke'
vgate_assert 15 serial-contains 'gotabwm: secret grant name=GOVAULT.ELF key=bank-gate'
vgate_assert 15 serial-contains 'govault: revoke-grant bank-gate'
vgate_assert 15 serial-absent 'vault-two'
vgate_assert 15 serial-absent '[EXC] parking:'
vgate_assert 15 share-contains GOVAULT/RECEIPTS.TXT 'revoke bank-gate'
vgate_assert 15 share-contains GOVAULT/RECEIPTS.TXT 'revoke-grant bank-gate'
vgate_assert 15 python-archive tools/gate/spec-support/go-vault.pyar assert-15-python-01

vgate_file script-16.txt <<'EOF3'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm GOVAULT/VAULT.BIN
wm
exec GOTABWM.ELF
EOF3

vgate_file script2-16.txt <<'EOF3'
dui focus 0
exec GOVAULT.ELF
EOF3

vgate_run 16 -- \
    --screen '$RUN_DIR/vault-screen-16' \
    --via-virtio \
    --script '$RUN_DIR/script-16.txt' \
    --script2 '$RUN_DIR/script2-16.txt' \
    --script2-after 'gotabwm: registered' \
    --input-string $'hunter2\nhunter2\namail-gate\npw-gate-7\n\n\nabank-gate\nvault-two\n\n\nR' \
    --input-string-after 'govault: new vault' \
    --input-chords2 'up,R' \
    --input-chords2-after 'govault: rotate refused bank-gate ENOENT' \
    --script-expect 'govault: rotate refused mail-gate ENOENT' --timeout 240

vgate_assert 16 serial-contains 'govault: rotate refused bank-gate ENOENT'
vgate_assert 16 serial-contains 'govault: rotate refused mail-gate ENOENT'
vgate_assert 16 serial-absent 'gotabwm: secret-ask name=GOVAULT.ELF key=bank-gate'
vgate_assert 16 serial-absent 'gotabwm: secret-ask name=GOVAULT.ELF key=mail-gate'
vgate_assert 16 serial-absent 'vault-two'
vgate_assert 16 serial-absent 'pw-gate-7'
vgate_assert 16 serial-absent '[EXC] parking:'
# The second is the still-existing mail-gate row: its GOMAIL.ELF binding hides it from GOVAULT,
# so a vault writer cannot rotate a consumer- bound row or use rotation to rebind it to itself.
vgate_assert 16 python-archive tools/gate/spec-support/go-vault.pyar assert-16-python-01
