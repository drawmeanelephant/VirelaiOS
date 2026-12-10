# go-git.spec -- issue #1337 / M67b #1447 (clone) + #2203 (fetch/pull):
# GOTGIT.ELF clones a tiny fixture repo over HTTPS in-process (tls.Dial over
# vi.Dial, ADR 0029), then fetches and pulls against the same remote after
# it advances.
#
# Smart HTTP against a real `git http-backend` on the host, TLS 1.3 only.
# Never a cleartext GET. FETCHS.BIN is not exec'd. Kernel untouched.
# The fixture remote starts at commit one (HELLO + SECOND, a delta pair so
# `git repack` emits a depth-1 delta and class-B runs the delta path); a
# post-run python hook pushes commit two (HELLO punched, NEWS added), so
# the runs exercise: clone -> fetch (refs move, worktree does NOT) ->
# dirty pull (refuses, clobbers nothing) -> clean pull (files + branch ref
# advance) -> no-op fetch (one GET, no POST). Guest-facing TCP 24541 is the
# runner --net-tcp-respond pin (the TLS fixture family live-web boot 12 now
# owns, M71k #1570); a leftover listener is killed in setup AND in the last
# run's hook (collides with a concurrent go-git; per-run bind(:0) needs
# vgate_run to expand a generated host port).
#
# HOST PREREQUISITE: bash tools/go/build-git.sh --gate -> .build/go/
# GOTGIT-GATE.ELF plus `git` on PATH.
#
# exec-order: assert-proven -- every run ends on a marker only GOTGIT
# prints (`gotgit OK` or the dirty refusal); a program that never ran
# fails its run.

vgate_name go-git "issue #1337/#1447 clone + #2203 fetch/pull over in-process TLS from git http-backend"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script-clone.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOTGIT.ELF clone https://10.0.0.2:24541/g.git /host/G
EOF

vgate_file script-fetch.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOTGIT.ELF fetch https://10.0.0.2:24541/g.git /host/G
EOF

vgate_file script-pull.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec GOTGIT.ELF pull https://10.0.0.2:24541/g.git /host/G
EOF

vgate_setup_python_archive tools/gate/spec-support/go-git.pyar setup-01

# --- run 01: clone at commit one -------------------------------------------
vgate_run 01 -- --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:24541:relay --net-tcp-respond-relay 127.0.0.1:24541 \
    --script '$RUN_DIR/script-clone.txt' --script-expect 'gotgit OK' --timeout 240

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'exec: loaded GOTGIT.ELF'
vgate_assert 01 serial-contains 'gotgit: start'
vgate_assert 01 serial-contains 'gotgit: url https://10.0.0.2:24541/g.git'
vgate_assert 01 serial-contains 'gotgit: dial 10.0.0.2 24541 leaf.example.com GET'
vgate_assert 01 serial-contains 'gotgit: handshake ok'
vgate_assert 01 serial-count 'gotgit: handshake ok' 2
vgate_assert 01 serial-contains 'gotgit: dial 10.0.0.2 24541 leaf.example.com POST'
vgate_assert 01 serial-contains 'gotgit: refs '
vgate_assert 01 serial-contains 'gotgit: want '
vgate_assert 01 serial-contains 'gotgit: pack objects='
vgate_assert 01 serial-contains 'gotgit: blob '
vgate_assert 01 serial-contains 'gotgit: tree '
vgate_assert 01 serial-contains 'gotgit: commit '
vgate_assert 01 serial-contains 'gotgit: checkout HELLO'
vgate_assert 01 serial-contains 'gotgit: checkout SECOND'
vgate_assert 01 serial-contains 'gotgit: delta'
vgate_assert 01 serial-contains 'gotgit OK'
vgate_assert 01 serial-absent 'gotgit: error'
vgate_assert 01 serial-absent 'FETCHS.BIN'
vgate_assert 01 serial-absent 'GET / HTTP'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 share-equals 'G/HELLO' 'hello-c1'
vgate_assert 01 python-archive tools/gate/spec-support/go-git.pyar assert-01-python-01

# Advance the remote AFTER the clone: commit two punches HELLO and adds
# NEWS. Runs as a run-01 assert hook so it lands before the 02 boot; the
# fixture files it writes are what the later share-equals checks compare.
vgate_assert 01 python-archive tools/gate/spec-support/go-git.pyar assert-01-python-02

# --- run 02: fetch — refs move, worktree does NOT ---------------------------
vgate_run 02 -- --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:24541:relay --net-tcp-respond-relay 127.0.0.1:24541 \
    --script '$RUN_DIR/script-fetch.txt' --script-expect 'gotgit OK' --timeout 240

vgate_assert 02 serial-contains 'gotgit: start'
vgate_assert 02 serial-contains 'gotgit: dial 10.0.0.2 24541 leaf.example.com GET'
vgate_assert 02 serial-contains 'gotgit: dial 10.0.0.2 24541 leaf.example.com POST'
vgate_assert 02 serial-contains 'gotgit: refs '
vgate_assert 02 serial-contains 'gotgit: want refs/heads/main '
vgate_assert 02 serial-contains 'gotgit: have '
vgate_assert 02 serial-contains 'gotgit: pack objects='
vgate_assert 02 serial-contains 'gotgit: fetch '
vgate_assert 02 serial-contains 'gotgit OK'
vgate_assert 02 serial-absent 'gotgit: error'
vgate_assert 02 serial-absent 'gotgit: checkout '
vgate_assert 02 serial-absent 'gotgit: pull '
# fetch moved the tracking ref, not the branch, not the worktree.
vgate_assert 02 share-equals 'G/.git/refs/remotes/origin/main' 'sha2'
vgate_assert 02 share-equals 'G/.git/FETCH_HEAD' 'fetch-head-2'
vgate_assert 02 share-equals 'G/.git/refs/heads/main' 'sha1'
vgate_assert 02 share-equals 'G/HELLO' 'hello-c1'

# Dirty the checked-out file the next pull would overwrite.
vgate_assert 02 python-archive tools/gate/spec-support/go-git.pyar assert-02-python-01

# --- run 03: pull on a dirty tree refuses without touching it ---------------
vgate_run 03 -- --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:24541:relay --net-tcp-respond-relay 127.0.0.1:24541 \
    --script '$RUN_DIR/script-pull.txt' --script-expect 'gotgit: error dirty HELLO' --timeout 240

vgate_assert 03 serial-contains 'gotgit: refs '
vgate_assert 03 serial-contains 'gotgit: want refs/heads/main '
vgate_assert 03 serial-contains 'gotgit: error dirty HELLO'
vgate_assert 03 serial-absent 'gotgit: pull '
vgate_assert 03 serial-absent 'gotgit OK'
# The refusal leaves the local edit byte-exact and the branch ref at c1;
# the fetch half already landed (tracking ref at c2) — exactly where a
# real `git pull` leaves a dirty tree.
vgate_assert 03 share-equals 'G/HELLO' 'hello-dirty'
vgate_assert 03 share-equals 'G/.git/refs/heads/main' 'sha1'
vgate_assert 03 share-equals 'G/.git/refs/remotes/origin/main' 'sha2'

# Restore the clean c1 worktree for the green pull.
vgate_assert 03 python-archive tools/gate/spec-support/go-git.pyar assert-03-python-01

# --- run 04: pull — second commit's files appear, refs match ----------------
vgate_run 04 -- --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:24541:relay --net-tcp-respond-relay 127.0.0.1:24541 \
    --script '$RUN_DIR/script-pull.txt' --script-expect 'gotgit OK' --timeout 240

vgate_assert 04 serial-contains 'gotgit: want refs/heads/main '
vgate_assert 04 serial-contains 'gotgit: have '
vgate_assert 04 serial-contains 'gotgit: checkout HELLO'
vgate_assert 04 serial-contains 'gotgit: checkout NEWS'
vgate_assert 04 serial-contains 'gotgit: pull '
vgate_assert 04 serial-contains 'gotgit OK'
vgate_assert 04 serial-absent 'gotgit: error'
vgate_assert 04 share-equals 'G/HELLO' 'hello-c2'
vgate_assert 04 share-equals 'G/NEWS' 'news-c2'
vgate_assert 04 share-equals 'G/.git/refs/heads/main' 'sha2'
vgate_assert 04 share-equals 'G/.git/refs/remotes/origin/main' 'sha2'

# --- run 05: incremental fetch with nothing new is a clean no-op ------------
vgate_run 05 -- --net '$RUN_DIR/cap.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:24541:relay --net-tcp-respond-relay 127.0.0.1:24541 \
    --script '$RUN_DIR/script-fetch.txt' --script-expect 'gotgit OK' --timeout 240

vgate_assert 05 serial-contains 'gotgit: refs '
vgate_assert 05 serial-contains 'gotgit: up-to-date'
vgate_assert 05 serial-contains 'gotgit OK'
vgate_assert 05 serial-absent 'gotgit: error'
vgate_assert 05 serial-absent 'gotgit: dial 10.0.0.2 24541 leaf.example.com POST'
vgate_assert 05 serial-absent 'gotgit: pack objects='
vgate_assert 05 serial-absent 'gotgit: fetch '
# Last hook: retire the leftover listener on the 24541 pin.
vgate_assert 05 python-archive tools/gate/spec-support/go-git.pyar assert-05-python-01
