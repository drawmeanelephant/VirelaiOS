# go-rss.spec — RSS/Atom reader on the Go seat: OPML/cache render, real HTTP fetch, HID repaint,
# clean exit, and legible failure for a closed subscription port.
# Boot 02 is the negative control: `rss: error` with cached articles still visible, no crash/hang.
# The feed server must remain a separate host process; a setup-hook thread dies when the hook
# returns and leaves the relay without upstream.
# The relay intentionally exercises real HTTP behavior: /feed.xml redirects, /rss.xml is chunked,
# and Host headers missing the port are refused.
# HOST PREREQUISITE: setup expects .build/go/RSS.ELF.

vgate_name go-rss "RSS.ELF: the in-guest Go RSS/Atom reader renders, fetches, takes HID keys, and fails legibly"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script1.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
exec RSS.ELF
EOF

vgate_file script2.txt <<'EOF'
dui close 2
EOF

vgate_setup_python_archive tools/gate/spec-support/go-rss.pyar setup-01

# Boot 01: the staged cache is already on screen (lastfeed is the URL).
# `r` refreshes that feed. Return would open the cached article instead.
vgate_run 01 -- \
    --screen '$RUN_DIR/rss-screen' \
    --input --via-virtio \
    --net '$RUN_DIR/cap1.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:18099:relay --net-tcp-respond-relay 127.0.0.1:18099 \
    --script '$RUN_DIR/script1.txt' \
    --input-chords r \
    --input-chords-after 'rss: ready' \
    --screenshot-after 'rss: repainted' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'rss: repainted' \
    --script-expect 'rss: close' --timeout 240

vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'exec: loaded RSS.ELF'
vgate_assert 01 serial-contains 'rss: open id='
vgate_assert 01 serial-contains 'rss: attached'
vgate_assert 01 serial-contains 'rss: storage /host/RSS.OPML'
vgate_assert 01 serial-contains 'rss: loaded feeds=2'
vgate_assert 01 serial-contains 'rss: cache entries=1 first=Cached One'
vgate_assert 01 serial-contains 'rss: painted'
vgate_assert 01 serial-contains 'rss: ready'
vgate_assert 01 serial-contains 'rss: fetch http://10.0.0.2:18099/feed.xml'
vgate_assert 01 serial-contains 'feed: redirect http://10.0.0.2:18099/rss.xml'
vgate_assert 01 serial-contains 'rss: got '
vgate_assert 01 serial-contains 'rss: repainted'
vgate_assert 01 serial-contains 'rss: close'
vgate_assert 01 serial-contains 'rss OK'
vgate_assert 01 serial-absent 'exited status=139'
vgate_assert 01 serial-absent 'panic:'

vgate_assert 01 snapshot-archive 'rss-screen-after' tools/gate/spec-support/go-rss.pyar assert-01-snapshot-01

# Boot 02: the cache restore opens on the article list, so Esc returns to
# the subscriptions, Down selects the closed port, Return opens it.
vgate_run 02 -- \
    --screen '$RUN_DIR/rss-screen2' \
    --input --via-virtio \
    --net '$RUN_DIR/cap2.bin' --net-arp-respond 10.0.0.2 \
    --script '$RUN_DIR/script1.txt' \
    --input-chords 'escape,down,return' \
    --input-chords-after 'rss: ready' \
    --screenshot-after 'rss: error' \
    --script-expect 'rss: error' --timeout 240

vgate_assert 02 serial-contains 'rss: fetch http://10.0.0.2:9/feed.xml'
vgate_assert 02 serial-contains 'rss: error'
vgate_assert 02 serial-absent 'exited status=139'
vgate_assert 02 serial-absent 'panic:'
