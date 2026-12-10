# live-quote.spec -- quoting & escaping: single-quote grouping,
# double-quote expansion, backslash and quoted/escaped operators.
# Mirrors tools/verify-live-quote.sh (M19 P5, issue #294).

vgate_name live-quote "quoting and escaping on VZ"
vgate_repeat 1 BOOTS
vgate_fmt boot/src/*.zig kernel/src/*.zig build.zig

vgate_file script.txt <<'EOF'
echo 'hello world'
set FOO=bar
echo "value $FOO"
echo '$FOO'
echo \$FOO
echo a\;b
echo 'q;b'
echo quote-done
EOF

vgate_run 01 -- --script '$RUN_DIR/script.txt' --script-expect 'quote-done' --timeout 30

vgate_assert 01 serial-contains 'VirelaiOS kernel'
vgate_assert 01 serial-exact 'hello world' 1
vgate_assert 01 serial-exact '$FOO' 2
vgate_assert 01 serial-exact 'a;b' 1
vgate_assert 01 serial-exact 'q;b' 1
vgate_assert 01 serial-contains 'quote-done'
vgate_assert 01 python-archive tools/gate/spec-support/live-quote.pyar assert-01-python-01
