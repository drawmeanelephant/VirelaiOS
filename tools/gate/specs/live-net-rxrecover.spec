# live-net-rxrecover.spec -- #3895: the VZ dead-RX attachment auto-recovery,
# exercised through the fault-injection seam (the real wedge is an Apple-side
# dead state we cannot induce on demand — see the card's evidence comment).
#
# --net-rx-dead replays the observed signature at the last hop: host->guest
# frames count sent AND pair-consumed while never reaching VZ, so the guest
# re-sends the identical solicitation and the host detector proves dead-RX
# (repeats each backed by a consumed delivery). It then writes `net rxreset`
# into the guest console — the bounded transport_init + re-arm.
#
# rxok:  'until-reset' — the fault clears at the dispatch; the post-reset
#        solicitation completes, the NET-RECOVER recovery marker fires.
# rxref: 'stall' — the fault never clears; two bounded attempts fail and the
#        named refusal stands (never a silent reset loop).

vgate_name live-net-rxrecover "#3895: dead-RX detect -> bounded re-init -> NET-RECOVER markers/refusal"

vgate_file legs.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
net arp
EOF
vgate_file legs2.txt <<'EOF'
net arp 10.0.0.4
net arp
echo rxrecover-ok
EOF

vgate_repeat 3

vgate_run rxok -- --net '$RUN_DIR/rxok.cap' --net-arp-respond 10.0.0.2 \
    --net-rx-dead until-reset \
    --script '$RUN_DIR/legs.txt' --script2 '$RUN_DIR/legs2.txt' \
    --script2-after 'net rxreset: ok' --script-expect rxrecover-ok \
    --script-expect-tail 12 --timeout 90

# No `--script-expect`: the refusal is host-side, so the run ends at `--timeout` and the asserts
# are the verdict.
vgate_run rxref -- --net '$RUN_DIR/rxref.cap' --net-arp-respond 10.0.0.2 \
    --net-rx-dead stall \
    --script '$RUN_DIR/legs.txt' --timeout 90

# rxok: detection, bounded re-init, named recovery marker

vgate_assert rxok output-contains 'NET-RECOVER: dead-rx'

vgate_assert rxok serial-contains 'net rxreset: ok'

vgate_assert rxok serial-contains 'net arp: 10.0.0.2 -> 02:00:00:00:00:02'

vgate_assert rxok output-contains 'NET-RECOVER: rx delivery restored'
vgate_assert rxok serial-contains 'rxrecover-ok'
# Post-restore re-arm is intentional: a still-dead segment may trigger one more bounded episode,
# never a silent loop.
vgate_assert rxok python-archive tools/gate/spec-support/live-net-rxrecover.pyar assert-rxok-python-01

# rxref: the fault never clears -> bounded attempts -> named refusal

vgate_assert rxref output-contains 'NET-RECOVER: dead-rx'

vgate_assert rxref output-contains 'NET-RECOVER: refusing further attachment re-inits'
vgate_assert rxref python-archive tools/gate/spec-support/live-net-rxrecover.pyar assert-rxref-python-01
# Timeout is expected; no learn line may appear for the wedged solicitation target.
vgate_assert rxref serial-absent 'net arp: 10.0.0.2 -> 02:00:00:00:00:02'
