#!/usr/bin/env bash
#
# inventory-gates.sh -- spec-order and warm-census guards for the gate fleet
# (claim #1193; warm-census M131d #2641).
#
# The generated gate-fleet inventory snapshot was removed (context-debt
# audit #4281): the class-B fleet is discovered live from tools/gate/specs/
# by tools/gate/fleet.sh, so no tracked render is needed. This script keeps
# the guards that used to ride along with --check:
#
#   * check_spec_order -- spec-shape guard over tools/gate/specs/*.spec
#     (see below), plus its self-tests under tools/gate/fixtures/exec-order/.
#   * warm-census self-tests under tools/gate/fixtures/warm-census/ against
#     tools/gate/fleet-census.py, including the locale-invariance check.
#
# Usage:
#   bash tools/inventory-gates.sh          # run the guards (same as --check)
#   bash tools/inventory-gates.sh --check  # run the guards
#   just inventory-gates [--check]
#
# Exit status: 0 when every guard and self-test passes, 1 when any fails,
# 2 on an unknown argument.
#
# Locale pin (issue #1177): LC_ALL=C is pinned for the whole run so sorting
# and comparison are byte-deterministic; the warm-census self-test also
# renders under en_US.UTF-8 and fails when the two disagree.
#
set -euo pipefail

export LC_ALL=C

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

case "${1:-}" in
    ""|--check) ;;
    -h|--help)
        sed -n '/^# Usage:/,/^# Exit status:/p' "$0" | sed 's/^# \{0,1\}//'
        exit 0 ;;
    *)
        echo "usage: bash tools/inventory-gates.sh [--check]" >&2
        exit 2 ;;
esac

# check_spec_order -- spec-shape guard (claim #1193).
#
# `exec` LOADS a program and SPAWNS it, then returns: it does not wait for the
# program to run, let alone finish. A boot script that launches a program while
# an earlier one is still starting has therefore lost whatever ordering it
# assumed, even though the serial log looks interleaved-but-complete. That
# landed as a real bug in live-oliver (#1188): `exec OLIVER.BIN`, then a
# `vf rm` in the same script, raced the first program's write and the gate
# reported the file as missing.
#
# The two mechanically detectable shapes are checked here:
#
#   ungated-echo-end    the run's `--script-expect` marker is one the SCRIPT
#                       supplies, and no stage gate anchors the run on guest
#                       output (`--script-after` / `--script2-after` /
#                       `--script3-after` / `--input-string-after` with at
#                       least one marker no script in the run supplies). The
#                       runner stops the VM on that echo, so a program launched
#                       by the same script can still be coming up while
#                       assertions are evaluated.
#   file-op-after-exec  a `vf <verb>` file-channel operation follows an `exec`
#                       in the same script, so it can race that program's own
#                       writes (the #1188 shape exactly).
#
# A spec may state why such a shape is safe in its header:
#
#   # exec-order: <class> -- <reason>
#
# with <class> one of:
#   intentional      the author vouches for the ordering and says why -- the
#                    bucket for a provable case the parser cannot see, e.g. an
#                    exec whose binary does not exist, so the refusal is
#                    synchronous and no program is ever running
#   self-sequenced   the script itself blocks on the program (`fg N`, the
#                    only blocking job verb the guest shell has), so the echo
#                    cannot precede the program's completion
#   timeout-ordered  the run is bounded by --timeout and its asserts are
#                    order-independent (they need no program output at all)
#   assert-proven    the run ends on a script echo, but its asserts read
#                    output only the program produces, so the stop trigger
#                    is not what makes the run green -- a program that never
#                    ran still fails the run (this shape can flake late; it
#                    cannot pass unproven)
#
# The class must be one of those four (a typo cannot silently exempt a spec),
# and declared exemptions are printed so they stay visible in CI output.
#
# check_spec_order [DIR] -- DIR defaults to tools/gate/specs. The --check
# self-test points it at tools/gate/fixtures/exec-order/{fail,pass} to prove
# the guard still catches the shapes it exists for, and that the declarations
# still clear them.
check_spec_order() {
    local spec_dir="${1:-$ROOT/tools/gate/specs}"
    python3 - "$ROOT" "$spec_dir" <<'PY'
import os
import re
import sys

root = sys.argv[1]
spec_dir = sys.argv[2]

FILE_RE = re.compile(r"^vgate_file\s+(\S+)\s+<<'([A-Z]+)'\s*$")
RUN_RE = re.compile(r"^vgate_run\s+(\S+)\s+--\s*(.*)$")
DECL_RE = re.compile(r"^#\s*exec-order:\s*(\S+)\s*--\s*(\S.*)$")
VF_RE = re.compile(
    r"^\s*vf\s+(ls|cat|rm|mv|mkdir|clone|open|close|write|truncate|fsync)\b")
EXEC_RE = re.compile(r"^\s*(?:strace\s+)?exec\s")

CLASSES = ("intentional", "self-sequenced", "timeout-ordered", "assert-proven")
# A stage gate is any flag that holds the run until the GUEST prints a marker;
# `--script-expect` is deliberately not one: it ENDS the run.
STAGE_FLAGS = ("--script-after", "--script2-after", "--script3-after",
               "--input-string-after")
STAGE_HINT = "/".join(STAGE_FLAGS)


def scan(path):
    """(heredoc bodies by name, logical vgate_run lines) from one spec."""
    with open(path, encoding="utf-8", errors="replace") as fh:
        raw = fh.read().split("\n")
    bodies = {}
    runs = []
    decls = []
    i = 0
    pending = ""
    while i < len(raw):
        line = raw[i]
        m = FILE_RE.match(line)
        if m:
            name, term = m.group(1), m.group(2)
            body = []
            i += 1
            while i < len(raw) and raw[i].strip() != term:
                body.append(raw[i])
                i += 1
            bodies[name] = body
            i += 1
            continue
        # Long vgate_run lines are continued with a trailing backslash, so
        # join logical lines outside heredocs before matching a run.
        if line.rstrip().endswith("\\"):
            pending += line.rstrip()[:-1]
        else:
            logical = pending + line
            pending = ""
            r = RUN_RE.match(logical)
            if r:
                runs.append((r.group(1), r.group(2)))
            d = DECL_RE.match(line)
            if d:
                decls.append((d.group(1), d.group(2)))
        i += 1
    return bodies, runs, decls


def quote_arg(flags, name):
    """Values of FLAG in any of the three spellings the fleet uses: 'single
    quoted', "double quoted", or a bare single token. (Requiring one quote
    style silently misses the other -- and the miss is invisible, since a
    missing marker looks like a spec that has none.)"""
    pat = re.compile(re.escape(name) + r"\s+(?:'([^']*)'|\"([^\"]*)\"|(\S+))")
    return [a or b or c for a, b, c in pat.findall(flags)]


def has_exec(body):
    return any(EXEC_RE.match(line) for line in body)


def script_names(flags):
    """Names of the vgate_file scripts the run forwards. `--script[23]?`
    deliberately excludes --script-expect / --script-after / --script-delay,
    and the quote is optional for the same reason as in quote_arg."""
    return re.findall(r"--script[23]?\s+(?:'|\")?\$RUN_DIR/([A-Za-z0-9_.-]+)", flags)


def script_produces(body, marker):
    """True when MARKER can reach the serial because the SCRIPT puts it
    there. The console echoes every command line the shell runs (observed: a
    serial log carries the `exec OLIVER.BIN ...` line verbatim), so any script
    line containing the marker is script-supplied evidence -- an `echo MARKER`
    line is only the explicit form of the same thing."""
    return any(marker in line for line in body)


def main():
    violations = []
    declared = []
    nspecs = 0
    bad_class = []
    for fname in sorted(os.listdir(spec_dir)):
        if not fname.endswith(".spec"):
            continue
        nspecs += 1
        path = os.path.join(spec_dir, fname)
        bodies, runs, decls = scan(path)
        for word, reason in decls:
            if word not in CLASSES:
                bad_class.append((fname, word))
            else:
                declared.append((fname, word, reason))
        for tag, flags in runs:
            bodies_here = [bodies[s] for s in script_names(flags) if s in bodies]
            # A run that launches no program has no ordering to lose: an
            # echo-ended script is then perfectly safe, and legitimately common.
            if not any(has_exec(b) for b in bodies_here):
                continue
            # A stage gate holds the NEXT script back until a marker appears.
            # That only sequences the run if the marker must come from the
            # GUEST: a gate on a marker the scripts themselves supply fires on
            # the script's own echo and is a delay, not a gate (live-wm3-taskbar
            # gates --script3-after on `taskbar-go`, which its own s2 script
            # echoes). So the excuse holds only when at least one gate marker
            # is one no script in the run supplies.
            stage_markers = [m for f in STAGE_FLAGS for m in quote_arg(flags, f)]
            if any(not any(script_produces(b, m) for b in bodies_here)
                   for m in stage_markers):
                continue
            for marker in quote_arg(flags, "--script-expect"):
                if any(script_produces(b, marker) for b in bodies_here):
                    violations.append((fname, "run %s" % tag,
                        "run %s launches a program but ends on --script-expect "
                        "'%s', which the script itself supplies, and no stage gate "
                        "anchors the run on guest output: the VM stops while that "
                        "program is still starting, so the run can pass without "
                        "proof it ran. End the run on a program marker through a "
                        "stage gate (%s), or declare `# exec-order: <class> -- "
                        "<reason>`." % (tag, marker, STAGE_HINT)))
        for name, body in bodies.items():
            seen_exec = False
            for line in body:
                if EXEC_RE.match(line):
                    seen_exec = True
                elif seen_exec and VF_RE.match(line):
                    violations.append((fname, "script %s" % name,
                        "`%s` follows an exec in the same script: exec returns "
                        "before the program runs, so the file operation can race "
                        "that program's own writes (the #1188 shape). Split it into "
                        "a later staged script, or declare `# exec-order: "
                        "<class> -- <reason>`." % line.strip()))
    declared_files = {d[0]: d[1] for d in declared}
    undeclared = [v for v in violations if v[0] not in declared_files]
    excused = [v for v in violations if v[0] in declared_files]
    print("spec-order: %d spec file(s) in %s; %d declared exemption(s), "
          "%d excused violation(s)"
          % (nspecs, os.path.relpath(spec_dir, root), len(declared), len(excused)))
    for fname, word, reason in declared:
        print("  declared  %-34s %-16s %s" % (fname, word, reason[:60]))
    for fname, where in sorted({(v[0], v[1]) for v in excused}):
        print("  excused   %-34s %s" % (fname, where))
    for fname, word in bad_class:
        print("  FAIL      %-34s declaration class '%s' is not one of %s"
              % (fname, word, "|".join(CLASSES)))
    for fname, where, detail in undeclared:
        print("  VIOLATION %s (%s):\n            %s" % (fname, where, detail))
    if undeclared or bad_class:
        print("spec-order: FAIL -- %d violation(s) need a fix or a declaration"
              % (len(undeclared) + len(bad_class)))
        return 1
    print("spec-order: OK (no ungated echo-ended run, no file op racing an exec)")
    return 0


sys.exit(main())
PY
}

rc=0

# Spec-shape guard (claim #1193): `exec` spawns a program and returns, so a
# boot script that ends a run on its own echo while a program it launched is
# still starting has lost the ordering it assumed. Pure spec text -- no VM,
# no host state -- so it is enforced here, on the class-A path
# (`just verify-portable`).
check_spec_order "$ROOT/tools/gate/specs" || rc=1

# ...and the guard's own self-test. A rule that quietly stops matching the
# shape it was written for would keep reporting OK, so the fixtures under
# tools/gate/fixtures/exec-order/ (never fleet members -- never executed)
# must still fail on the two bad shapes and still pass once declared.
order_fixtures="$ROOT/tools/gate/fixtures/exec-order"
if order_fail_out="$(check_spec_order "$order_fixtures/fail" 2>&1)"; then
    echo "inventory-gates --check: FAIL -- the spec-order guard passed its FAIL fixtures."
    printf '%s\n' "$order_fail_out"
    rc=1
else
    while IFS='|' read -r fixture needle; do
        if ! grep -qF "$fixture" <<<"$order_fail_out" || \
           ! grep -qF "$needle" <<<"$order_fail_out"; then
            echo "inventory-gates --check: spec-order self-test FAILED -- $fixture no longer trips ('$needle' absent from its output)."
            printf '%s\n' "$order_fail_out"
            rc=1
        fi
    done <<'PAIRS'
ungated-echo-end.spec|no stage gate
exec-then-vf.spec|follows an exec
vacuous-gate.spec|no stage gate
bad-class.spec|declaration class
PAIRS
    if [ "$rc" -eq 0 ]; then
        echo "inventory-gates --check: OK (spec-order self-test: 4 FAIL fixtures still flagged)"
    fi
fi
if ! order_pass_out="$(check_spec_order "$order_fixtures/pass" 2>&1)"; then
    echo "inventory-gates --check: FAIL -- the spec-order guard flagged its PASS fixtures " \
         "(a declaration stopped clearing, or the rule over-fires on a launch-free run)."
    printf '%s\n' "$order_pass_out"
    rc=1
fi

# warm-census self-test (M131d #2641): fixtures under
# tools/gate/fixtures/warm-census/ (never fleet members -- never executed).
# pass/ must render expected.txt byte-for-byte under LC_ALL=C and the
# probe locale, and every fail/ fixture must trip its named error.
census_fixtures="$ROOT/tools/gate/fixtures/warm-census"
census_py="$ROOT/tools/gate/fleet-census.py"
if census_pass="$(LC_ALL=C python3 "$census_py" --spec-dir "$census_fixtures/pass" 2>&1)" && \
   [ "$census_pass" = "$(cat "$census_fixtures/expected.txt")" ]; then
    census_ok=1
else
    echo "inventory-gates --check: FAIL -- warm-census pass fixtures no longer render expected.txt"
    printf '%s\n' "$census_pass"
    rc=1
    census_ok=0
fi
if [ "$census_ok" -eq 1 ] && \
   grep -qixE 'en_US\.utf-?8' <<< "$(locale -a 2>/dev/null || true)"; then
    census_utf8="$(LC_ALL=en_US.UTF-8 LC_CTYPE=en_US.UTF-8 python3 "$census_py" --spec-dir "$census_fixtures/pass")"
    if [ "$census_utf8" != "$census_pass" ]; then
        echo "inventory-gates --check: FAIL -- warm-census render depends on the locale."
        rc=1
    fi
fi
if census_fail_out="$(python3 "$census_py" --spec-dir "$census_fixtures/fail" 2>&1)"; then
    echo "inventory-gates --check: FAIL -- the warm census passed its FAIL fixtures."
    printf '%s\n' "$census_fail_out"
    rc=1
else
    while IFS='|' read -r fixture needle; do
        if ! grep -qF "$fixture" <<<"$census_fail_out" || \
           ! grep -qF "$needle" <<<"$census_fail_out"; then
            echo "inventory-gates --check: warm-census self-test FAILED -- $fixture no longer trips ('$needle' absent from its output)."
            printf '%s\n' "$census_fail_out"
            rc=1
        fi
    done <<'PAIRS'
bad-class.spec|is not one of a-f
declared-adopted.spec|is adopted
declared-twice.spec|declared twice
malformed-decl.spec|malformed
no-separator.spec|missing -- separator
unknown-leg.spec|names no vgate_run
PAIRS
    if [ "$rc" -eq 0 ]; then
        echo "inventory-gates --check: OK (warm-census self-test: pass fixtures render + 6 FAIL fixtures flagged)"
    fi
fi

exit "$rc"
