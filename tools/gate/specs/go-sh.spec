# go-sh.spec -- M68a (issue #1449) class-B gate: GOSH, the Go shell, hosts
# the M49 daily-use bar as a tabapp window in Zig TABWM. The seeded
# STARTUP.SH drives the scripting subset through the same engine a typed
# line uses: env/variables, one pipe, and > redirects (each read back ON
# THE HOST, byte-equal), a foreground exec whose status arrives through $?,
# and a background job cycled through jobs/fg. Then the harness types at
# the prompt: a fresh line, a Backspace edit, and a reverse-i-search recall
# edited by one character -- each visible as its own `gosh: line ` marker.
#
# HOST PREREQUISITE (fails the gate honestly when missing):
#   bash tools/go/build-gosh.sh   ->  .build/go/GOSH.ELF
#
# exec-order: assert-proven -- the run ends on `rx-gosh-ok`, which only the
# stage script prints, and the stage gate waits on `gosh: line echo ay`,
# which only the typed recall can produce; a shell that never ran cannot pass.
vgate_name go-sh "issue #1449 M68a: GOSH runs the M49 bar as a tab (exec, pipe, redirect, jobs/fg, editing) on VZ"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
tabwm
tabwm start
EOF

vgate_file script2.txt <<'EOF'
exec GOSH.ELF
EOF

vgate_file script3.txt <<'EOF'
dui close 2
echo rx-gosh-ok
EOF

# Each boot opens exactly one app; the stage gate waits for that app's own first-frame marker
# before the monitor closes its window.
vgate_file open-file.txt <<'EOF'
exec GOSH.ELF -c "open README.TXT"
EOF

vgate_file close-opened-file.txt <<'EOF'
dui close 2
echo rx-gosh-open-file-ok
EOF

vgate_file open-https.txt <<'EOF'
exec GOSH.ELF -c "open https://example.com/"
EOF

vgate_file close-opened-web.txt <<'EOF'
dui close 2
echo rx-gosh-open-https-ok
EOF

vgate_file log-help.expected <<'EOF'
log — read one app's bounded log ring, or all app rings
usage: log [APP]
EOF

vgate_file open-unknown.txt <<'EOF'
exec GOSH.ELF -c "open SAVE.ZIP"
EOF

vgate_file finish-open-unknown.txt <<'EOF'
echo rx-gosh-open-unknown-ok
EOF

# `>` is now a crash-safe publish, so `echo shrunk-body > /host/GOOSHSHRINK.TXT` runs against a
# body the setup hook seeded LONG (800 B) and must leave EXACTLY the 13 B new body -- the
# share-equals assert is byte-equal, so a surviving tail fails rather than passes.

vgate_file GOSH-HISTORY.TXT <<'EOF'
echo history-seed
EOF
# Do not put comments inside STARTUP.SH: GOSH submits them as shell lines and they perturb history recall.
# Exactly two children: foreground `exit 7` pins `$?`; background `echo nested-child-ok` exercises
# jobs/fg and child console output. A third sequential exec currently dies in Go runtime schedinit.
vgate_file STARTUP.SH <<'EOF'
echo gosh-startup-ran
help log > /host/GOSHHELP.TXT
date > /host/GOSHDATE.TXT
set GREET=hello-vars
echo V=$GREET > /host/GOSHVARS.TXT
echo shrunk-body > /host/GOOSHSHRINK.TXT
echo first-appended >> /host/GOSHVARS.TXT
cat <<HDOC > /host/GOSHHDOC.TXT
expanded $GREET
HDOC
cat <<'QT' >> /host/GOSHHDOC.TXT
literal $GREET
QT
echo alpha-beta | grep alpha > /host/GOSHPIPE.TXT
exec GOSH.ELF -c "exit 7"
echo rc=$? > /host/GOSHRC.TXT
log > /host/GOSHLOG.TXT
exec GOSH.ELF -c "echo nested-child-ok" &
jobs
fg 1
echo jobrc=$? > /host/GOSHJOB.TXT
EOF

vgate_setup_python_archive tools/gate/spec-support/go-sh.pyar setup-01

vgate_run 01 -- \
    --screen '$RUN_DIR/screen' \
    --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --input-chords 'up,return,e,c,h,o,space,a,b,c,return,ctrl-r,e,c,h,o,return,backspace,backspace,z,return,ctrl-r,e,c,h,o,return,backspace,y,return' \
    --input-chords-after 'gosh: prompt' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'gosh: line echo ay' \
    --script-expect 'rx-gosh-ok' --timeout 240

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'tabwm: starting TABWM.BIN'
vgate_assert 01 serial-contains 'tabwm: registered'
vgate_assert 01 serial-contains 'tabwm: sidebar-rendered'
vgate_assert 01 serial-contains 'exec: loaded GOSH.ELF'
vgate_assert 01 serial-contains 'gosh: ready'
vgate_assert 01 serial-contains 'gosh: open id='
vgate_assert 01 serial-contains 'gosh: declare accepted'
vgate_assert 01 serial-contains 'gosh: tty'
vgate_assert 01 serial-contains 'gosh: attached'

vgate_assert 01 serial-contains 'gosh: line echo gosh-startup-ran'
vgate_assert 01 serial-contains 'gosh: line date > /host/GOSHDATE.TXT'
vgate_assert 01 serial-contains 'gosh: prompt'
vgate_assert 01 serial-contains 'gosh: line echo history-seed'
vgate_assert 01 serial-contains 'gosh: job 1 pid='
vgate_assert 01 serial-contains 'gosh: job 1 done exit=0'
# The guest's console write races the kernel's own log writes, which land on the tail of the
# same serial line.
vgate_assert 01 python-archive tools/gate/spec-support/go-sh.pyar assert-01-python-01
vgate_assert 01 serial-contains 'gosh: close'
vgate_assert 01 serial-contains 'gosh OK'
vgate_assert 01 serial-contains 'rx-gosh-ok'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'

vgate_assert 01 serial-contains 'gosh: line cat <<HDOC > /host/GOSHHDOC.TXT'
vgate_assert 01 share-equals GOSHHDOC.TXT $'expanded hello-vars\nliteral $GREET\n'
vgate_assert 01 share-equals GOSHVARS.TXT $'V=hello-vars\nfirst-appended\n'
vgate_assert 01 share-equals GOSHPIPE.TXT $'alpha-beta\n'
vgate_assert 01 share-equals GOSHRC.TXT $'rc=7\n'
vgate_assert 01 share-contains GOSHLOG.TXT 'GOSH.ELF:'
vgate_assert 01 share-equals GOSHHELP.TXT log-help.expected
vgate_assert 01 share-equals GOSHJOB.TXT $'jobrc=0\n'

vgate_assert 01 python-archive tools/gate/spec-support/go-sh.pyar assert-01-python-02
# `>` published crash-safe, so over a 800 B pre-existing body the file must read back as EXACTLY
# the 13 B new body -- byte-equal, so a surviving tail fails rather than passes.
vgate_assert 01 share-equals GOOSHSHRINK.TXT $'shrunk-body\n'
vgate_assert 01 python-archive tools/gate/spec-support/go-sh.pyar assert-01-python-03

# --- the shared GOSH `open` contract ---
# The handler's own frame marker is the close barrier, and the exit script closes its first user
# window.
vgate_run 02 -- \
    --screen '$RUN_DIR/screen-open-file' \
    --script '$RUN_DIR/open-file.txt' \
    --script2 '$RUN_DIR/close-opened-file.txt' \
    --script2-after 'goedit: present' \
    --script-expect 'rx-gosh-open-file-ok' --timeout 240

vgate_assert 02 serial-contains 'gosh: open launched scheme=file target=/host/README.TXT handler=GOEDIT.ELF pid='
vgate_assert 02 serial-contains 'goedit: read /host/README.TXT n=19'
vgate_assert 02 serial-contains 'goedit: present'
vgate_assert 02 serial-contains 'dui close: closed=2'
vgate_assert 02 serial-contains 'rx-gosh-open-file-ok'
vgate_assert 02 serial-absent 'gosh: open refused'
vgate_assert 02 serial-absent '[EXC] parking:'
vgate_assert 02 serial-absent 'exited status=139'

vgate_run 03 -- \
    --screen '$RUN_DIR/screen-open-https' \
    --script '$RUN_DIR/open-https.txt' \
    --script2 '$RUN_DIR/close-opened-web.txt' \
    --script2-after 'web: ready' \
    --script-expect 'rx-gosh-open-https-ok' --timeout 240

vgate_assert 03 serial-contains 'gosh: open launched scheme=https target=https://example.com/ handler=WEB.ELF pid='
vgate_assert 03 serial-contains 'web: url https://example.com/'
vgate_assert 03 serial-contains 'web: error dns'
vgate_assert 03 serial-contains 'web: ready'
vgate_assert 03 serial-contains 'dui close: closed=2'
vgate_assert 03 serial-contains 'rx-gosh-open-https-ok'
vgate_assert 03 serial-absent 'gosh: open refused'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'

# A type with no handler is a named refusal, and must not spawn an app.
vgate_run 04 -- \
    --screen '$RUN_DIR/screen-open-unknown' \
    --script '$RUN_DIR/open-unknown.txt' \
    --script2 '$RUN_DIR/finish-open-unknown.txt' \
    --script2-after 'gosh: open refused target=SAVE.ZIP reason=no handler for archive' \
    --script-expect 'rx-gosh-open-unknown-ok' --timeout 240

vgate_assert 04 serial-contains 'gosh: open refused target=SAVE.ZIP reason=no handler for archive'
vgate_assert 04 serial-contains 'gosh: open: SAVE.ZIP: no handler for archive'
vgate_assert 04 serial-contains 'rx-gosh-open-unknown-ok'
vgate_assert 04 serial-absent 'gosh: open launched'
vgate_assert 04 serial-absent '[EXC] parking:'
vgate_assert 04 serial-absent 'exited status=139'

# --- a heredoc with no body is a named refusal ---
# The kernel monitor itself collects `<<` bodies (kernel/src/shell.zig), so an unterminated case
# typed as `exec GOSH.ELF -c "cat <<DONE"` would be eaten by the MONITOR's own heredoc reader
# and never reach GOSH.
vgate_file GOSHUNTERM.SH <<'EOF'
cat <<DONE
this body never ends
EOF

vgate_file heredoc-unterm.txt <<'EOF'
exec GOSH.ELF -c "source /host/GOSHUNTERM.SH"
EOF

vgate_file finish-heredoc-unterm.txt <<'EOF'
echo rx-gosh-heredoc-unterm-ok
EOF

vgate_run 06 -- \
    --screen '$RUN_DIR/screen-heredoc-unterm' \
    --via-virtio \
    --script '$RUN_DIR/heredoc-unterm.txt' \
    --script2 '$RUN_DIR/finish-heredoc-unterm.txt' \
    --script2-after 'gosh: heredoc: unterminated <DONE>' \
    --script-expect 'rx-gosh-heredoc-unterm-ok' --timeout 240

vgate_assert 06 serial-contains 'gosh: heredoc: unterminated <DONE>'
vgate_assert 06 serial-contains 'rx-gosh-heredoc-unterm-ok'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 serial-absent 'exited status=139'

# --- date under a SECOND zone ---
# Run 01 pinned the UTC default; this boot stores `timezone=UTC+05:30` through the kernel's own
# crash-safe `settings set` BEFORE the shell starts, so the same startup `date` line must come
# out shifted and labelled.
vgate_file script-05.txt <<'EOF'
settings set timezone UTC+05:30
tabwm
tabwm start
EOF

vgate_file script2-05.txt <<'EOF'
exec GOSH.ELF
EOF

vgate_file script3-05.txt <<'EOF'
dui close 2
echo rx-m83c-tz-ok
EOF

vgate_run 05 -- \
    --screen '$RUN_DIR/screen-05' \
    --via-virtio \
    --script '$RUN_DIR/script-05.txt' \
    --script2 '$RUN_DIR/script2-05.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --script3 '$RUN_DIR/script3-05.txt' \
    --script3-after 'gosh: prompt' \
    --script-expect 'rx-m83c-tz-ok' --timeout 240

vgate_assert 05 serial-contains 'settings: timezone=UTC+05:30 (persisted)'
vgate_assert 05 serial-contains 'gosh: line date > /host/GOSHDATE.TXT'
vgate_assert 05 serial-contains 'rx-m83c-tz-ok'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'
vgate_assert 05 python-archive tools/gate/spec-support/go-sh.pyar assert-05-python-01

# --- date under a NAMED zone ---
vgate_file script-07.txt <<'EOF'
settings set timezone Europe/Berlin
tabwm
tabwm start
EOF

vgate_file script2-07.txt <<'EOF'
exec GOSH.ELF
EOF

vgate_file script3-07.txt <<'EOF'
dui close 2
echo rx-m178c-tz-ok
EOF

vgate_run 07 -- \
    --screen '$RUN_DIR/screen-07' \
    --via-virtio \
    --script '$RUN_DIR/script-07.txt' \
    --script2 '$RUN_DIR/script2-07.txt' \
    --script2-after 'tabwm: sidebar-rendered' \
    --script3 '$RUN_DIR/script3-07.txt' \
    --script3-after 'gosh: prompt' \
    --script-expect 'rx-m178c-tz-ok' --timeout 240

vgate_assert 07 serial-contains 'settings: timezone=Europe/Berlin (persisted)'
vgate_assert 07 serial-contains 'gosh: line date > /host/GOSHDATE.TXT'
vgate_assert 07 serial-contains 'rx-m178c-tz-ok'
vgate_assert 07 serial-absent '[EXC] parking:'
vgate_assert 07 serial-absent 'exited status=139'
vgate_assert 07 python-archive tools/gate/spec-support/go-sh.pyar assert-07-python-01

# --- the cwd round-trips the appver-1 envelope ---
vgate_file script-08.txt <<'EOF'
echo rx-gosh-cwd-boot
EOF

vgate_file script2-08.txt <<'EOF'
exec GOSH.ELF
EOF

vgate_file script3-08.txt <<'EOF'
echo rx-gosh-cwd-ok
EOF

vgate_run 08 -- \
    --screen '$RUN_DIR/screen-08' \
    --via-virtio \
    --script '$RUN_DIR/script-08.txt' \
    --script2 '$RUN_DIR/script2-08.txt' \
    --script2-after 'gotabwm: mode live' \
    --input-chords 'c,d,space,/,h,o,s,t,/,G,O,S,H,C,W,D,return' \
    --input-chords-after 'gosh: prompt' \
    --input-chords2 'ctrl-shift-w,ctrl-shift-t' \
    --input-chords2-after 'Sh — GOSHCWD' \
    --script3 '$RUN_DIR/script3-08.txt' \
    --script3-after 'gosh: state restored cwd=' \
    --script3-delay 5 \
    --script-expect 'rx-gosh-cwd-ok' --timeout 300

vgate_assert 08 serial-contains 'wm: autostart gotabwm (settings wm=gotabwm)'
vgate_assert 08 serial-contains 'gotabwm: mode live'
vgate_assert 08 serial-contains 'exec: loaded GOSH.ELF'
vgate_assert 08 serial-contains 'gosh: ready'
vgate_assert 08 serial-contains 'gosh: open id='
vgate_assert 08 serial-contains 'gosh: declare accepted'
vgate_assert 08 serial-contains 'gosh: attached'
vgate_assert 08 serial-contains 'gosh: line cd /host/GOSHCWD'

vgate_assert 08 serial-contains 'Sh — GOSHCWD'

vgate_assert 08 serial-contains 'gotabwm: state ask id='
vgate_assert 08 serial-contains 'gotabwm: state save id='
vgate_assert 08 serial-contains ' ver=1'
vgate_assert 08 serial-contains 'gotabwm: tab close id='
vgate_assert 08 serial-contains 'gosh: close'
vgate_assert 08 serial-contains 'gosh OK'

vgate_assert 08 serial-contains 'gotabwm: reopen GOSH.ELF'
vgate_assert 08 serial-contains 'gotabwm: state restore id='
vgate_assert 08 serial-contains 'gosh: state restored cwd=/host/GOSHCWD'
vgate_assert 08 serial-contains 'rx-gosh-cwd-ok'

vgate_assert 08 python-archive tools/gate/spec-support/go-sh.pyar assert-08-python-01
vgate_assert 08 serial-absent 'gosh: state stale'
vgate_assert 08 serial-absent 'gosh: state refused'
vgate_assert 08 serial-absent 'gotabwm: state drop'
vgate_assert 08 serial-absent '[EXC] parking:'
vgate_assert 08 serial-absent 'exited status=139'

# --- the shell set rides the session share ---
# SKIP_BUILD=1 reuses the.build/go products the ensure pass below just verified; NO_GOTABWM=1
# keeps the seat out of the staging — the tools are machine wiring, not seat passengers.
vgate_setup_python_archive tools/gate/spec-support/go-sh.pyar setup-02

# Each `exec NAME.ELF` below is the MONITOR's load: `exec: loaded NAME.ELF` only prints when the
# kernel's own exec resolves the binary out of the share — a file session.sh never staged would
# answer `NAME.ELF: not found on the host share` instead, which the leg also asserts absent.
vgate_file script-09.txt <<'EOF'
exec GOPING.ELF
exec GOFETCH.ELF
exec GONETSTAT.ELF
exec GODNS.ELF
exec GOTRACEROUTE.ELF
exec GOTGIT.ELF
echo rx-shell-set-ok
EOF

vgate_run 09 -- \
    --script '$RUN_DIR/script-09.txt' \
    --script-expect 'rx-shell-set-ok' --timeout 120

vgate_assert 09 serial-contains 'exec: loaded GOPING.ELF'
vgate_assert 09 serial-contains 'exec: loaded GOFETCH.ELF'
vgate_assert 09 serial-contains 'exec: loaded GONETSTAT.ELF'
vgate_assert 09 serial-contains 'exec: loaded GODNS.ELF'
vgate_assert 09 serial-contains 'exec: loaded GOTRACEROUTE.ELF'
vgate_assert 09 serial-contains 'exec: loaded GOTGIT.ELF'
vgate_assert 09 serial-contains 'rx-shell-set-ok'
vgate_assert 09 serial-absent ': not found on the host share'

vgate_assert 09 python-archive tools/gate/spec-support/go-sh.pyar assert-09-python-01
vgate_assert 09 serial-absent '[EXC] parking:'
vgate_assert 09 serial-absent 'exited status=139'
