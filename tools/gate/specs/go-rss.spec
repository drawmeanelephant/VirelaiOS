# go-rss.spec -- the VirelaiOS RSS/Atom reader (RSS.ELF).
#
# Boot 01: the reader launches as a tabapp window on a bound /dev/tty, renders
# the subscriptions and cached articles from /host/RSS.OPML + /host/RSS.CACHE,
# fetches a real RSS 2.0 document relayed from a host HTTP server, repaints on a
# real HID key, and exits cleanly. The capture is the default GOTABWM scanout,
# so the ink proves the frame reached the scanout.
#
# Boot 02: a subscription whose port is closed is opened and must fail LEGIBLY:
# `rss: error`, cached articles still on screen, no crash, no hang.
#
# HOST PREREQUISITE: .build/go/RSS.ELF (`bash tools/go/build-rss.sh`).
#
# The feed server is a real host PROCESS (Popen), not a thread: a thread inside
# the setup hook dies when the hook returns, which leaves the relay with no
# upstream and the guest's connect times out. It is not `python -m http.server`:
# /feed.xml answers 301, /rss.xml is chunked, and a Host header without the
# port is refused.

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
