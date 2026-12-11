"""Ratchets for shared vgate_file payloads."""

from pathlib import Path
import re
import shlex
import unittest

from test_fleet_spec_shape import classify_spec_lines, heredoc_opener


ROOT = Path(__file__).resolve().parents[2]
SPECS = ROOT / "tools/gate/specs"
VGATE_FILE_OPENER = re.compile(
    r"^\s*vgate_file\s+(\S+)\s+<<(-?)(['\"]?)([A-Za-z0-9_.-]+)\3\s*(?:#.*)?$"
)
VGATE_FILE_SHARED = re.compile(r"^\s*vgate_file\s+(.+?\s+--shared\s+.+?)\s*(?:#.*)?$")


def inline_vgate_file_bodies(text):
    """Return (destination, body, line) triples for literal vgate_file blocks."""
    lines = text.splitlines(keepends=True)
    blocks = []
    in_heredoc = False
    delimiter = ""
    strip_tabs = False
    i = 0
    while i < len(lines):
        line = lines[i]
        if in_heredoc:
            end = line.lstrip("\t") if strip_tabs else line
            if end == delimiter + "\n":
                in_heredoc = False
            i += 1
            continue

        match = VGATE_FILE_OPENER.match(line.rstrip("\n"))
        if match:
            destination, strip, _quote, delimiter = match.groups()
            strip_tabs = bool(strip)
            start = i
            body_lines = []
            i += 1
            while i < len(lines):
                candidate = lines[i]
                end = candidate.lstrip("\t") if strip_tabs else candidate
                if end == delimiter + "\n":
                    break
                body_lines.append(candidate.lstrip("\t") if strip_tabs else candidate)
                i += 1
            else:
                raise ValueError("unterminated vgate_file heredoc at line %d" % (start + 1))
            blocks.append((destination, "".join(body_lines), start + 1))
            i += 1
            strip_tabs = False
            continue

        opener = heredoc_opener(line.rstrip("\n"))
        if opener:
            delimiter, strip_tabs = opener
            in_heredoc = True
        i += 1
    return blocks


def shared_references(text):
    kinds = classify_spec_lines(text)
    refs = []
    for number, (line, kind) in enumerate(zip(text.splitlines(), kinds), 1):
        if kind != "code":
            continue
        match = VGATE_FILE_SHARED.match(line)
        if match:
            refs.append((match.group(1), number))
    return refs


class TestVgateFileScanner(unittest.TestCase):
    def test_scanner_extracts_real_blocks_and_ignores_payload_text(self):
        text = """cat > /tmp/example <<'OUTER'
vgate_file fake.txt <<'EOF'
not a real block
EOF
OUTER
vgate_file real.txt <<'EOF'
real payload
EOF
"""
        self.assertEqual(
            [("real.txt", "real payload\n", 6)],
            inline_vgate_file_bodies(text),
        )


class TestFleetVgateFileShared(unittest.TestCase):
    def test_exact_vgate_file_bodies_do_not_cross_spec_boundaries(self):
        parse_errors = []
        uses = []
        for spec in sorted(SPECS.glob("*.spec")):
            try:
                blocks = inline_vgate_file_bodies(spec.read_text(encoding="utf-8"))
            except ValueError as error:
                parse_errors.append("%s: %s" % (spec.name, error))
                continue
            for destination, body, line in blocks:
                uses.append((body, spec.name, destination, line))
        self.assertEqual([], parse_errors)
        self.assertGreater(len(uses), 0)

        by_body = {}
        for body, spec, destination, line in uses:
            by_body.setdefault(body, []).append((spec, destination, line))

        cross_spec = []
        for body, occurrences in by_body.items():
            specs = sorted({spec for spec, _destination, _line in occurrences})
            if len(specs) > 1:
                first = body.splitlines()[0] if body.splitlines() else "<empty>"
                cross_spec.append(
                    "%d bytes across %s; first line %r" % (len(body.encode("utf-8")), ", ".join(specs), first)
                )
        self.assertEqual([], sorted(cross_spec))

        shared_payloads = {}
        for source in sorted((ROOT / "tools/gate/guest-scripts").iterdir()):
            if source.is_file():
                shared_payloads.setdefault(source.read_text(encoding="utf-8"), []).append(source.name)
        duplicate_shared_sources = [
            "shared scripts have identical payloads: " + ",".join(names)
            for names in shared_payloads.values()
            if len(names) > 1
        ]
        self.assertEqual([], duplicate_shared_sources)
        inline_shared = [
            "%s:%d duplicates shared script %s" % (spec, line, ",".join(shared_payloads[body]))
            for body, spec, _destination, line in uses
            if body in shared_payloads
        ]
        self.assertEqual([], inline_shared)

    def test_vgate_file_shared_sources_are_safe_newline_terminated_repo_files(self):
        errors = []
        for spec in sorted(SPECS.glob("*.spec")):
            for args_text, line in shared_references(spec.read_text(encoding="utf-8")):
                try:
                    args = shlex.split(args_text, comments=False, posix=True)
                except ValueError as error:
                    errors.append("%s:%d: cannot parse argv: %s" % (spec.name, line, error))
                    continue
                if len(args) != 3 or args[1] != "--shared":
                    errors.append("%s:%d: shared vgate_file requires NAME --shared SCRIPT" % (spec.name, line))
                    continue
                _dest, _marker, source = args
                if not source or "/" in source or source == "..":
                    errors.append("%s:%d: source is not one filename inside guest-scripts: %r" % (spec.name, line, source))
                    continue
                path = ROOT / "tools/gate/guest-scripts" / source
                if path.is_symlink() or not path.is_file():
                    errors.append("%s:%d: source is not a regular repo file: %s" % (spec.name, line, source))
                    continue
                payload = path.read_bytes()
                if not payload.endswith(b"\n"):
                    errors.append("%s:%d: source is not newline-terminated: %s" % (spec.name, line, source))
        self.assertEqual([], errors)


if __name__ == "__main__":
    unittest.main()
