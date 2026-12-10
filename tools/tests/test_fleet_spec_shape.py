"""Fleet-wide shape ratchets for vgate spec files."""

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[2]
SPECS = ROOT / "tools/gate/specs"
MAX_HEADER_LINES = 15
MAX_FLEET_SPEC_COMMENT_BYTES = 1_128_714


def heredoc_opener(line):
    """Return (delimiter, strip_tabs) for an unquoted shell heredoc operator."""
    in_single = False
    in_double = False
    escaped = False
    i = 0
    while i + 1 < len(line):
        ch = line[i]
        if in_single:
            if ch == "'":
                in_single = False
            i += 1
            continue
        if in_double:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_double = False
            i += 1
            continue
        if ch == "#" and (i == 0 or line[i - 1].isspace()):
            return None
        if ch == "'":
            in_single = True
            i += 1
            continue
        if ch == '"':
            in_double = True
            i += 1
            continue
        if ch != "<" or line[i + 1] != "<":
            i += 1
            continue
        j = i + 2
        if j < len(line) and line[j] == "<":
            i = j + 1
            continue
        strip_tabs = False
        if j < len(line) and line[j] == "-":
            strip_tabs = True
            j += 1
        while j < len(line) and line[j] in " \t":
            j += 1
        quote = ""
        if j < len(line) and line[j] in "'\"":
            quote = line[j]
            j += 1
        start = j
        while j < len(line) and re.match(r"[A-Za-z0-9_.-]", line[j]):
            j += 1
        delimiter = line[start:j]
        if not delimiter:
            return None
        if quote:
            if j >= len(line) or line[j] != quote:
                return None
        return delimiter, strip_tabs
    return None


def classify_spec_lines(text):
    """Classify lines as code/comment/blank outside heredocs, or payload."""
    kinds = []
    in_heredoc = False
    delimiter = ""
    strip_tabs = False
    for line in text.splitlines():
        if in_heredoc:
            end = line.lstrip("\t") if strip_tabs else line
            if end == delimiter:
                kinds.append("code")
                in_heredoc = False
            else:
                kinds.append("payload")
            continue
        if not line.strip():
            kinds.append("blank")
        elif line.lstrip().startswith("#"):
            kinds.append("comment")
        else:
            kinds.append("code")
        opener = heredoc_opener(line)
        if opener and kinds[-1] == "code":
            delimiter, strip_tabs = opener
            in_heredoc = True
    if in_heredoc:
        raise ValueError("unterminated heredoc")
    return kinds


def executable_surface(text):
    """Spec text minus spec-level comments/blank lines; payloads stay exact."""
    lines = text.splitlines()
    kinds = classify_spec_lines(text)
    kept = [line for line, kind in zip(lines, kinds) if kind in ("code", "payload")]
    return "\n".join(kept) + ("\n" if text.endswith("\n") else "")


class TestSpecShapeScanner(unittest.TestCase):
    def test_quoted_heredoc_text_does_not_open_a_payload(self):
        text = "vgate_assert 01 serial-contains 'gosh: line cat <<HDOC > /host/X'\n# comment\n"
        self.assertEqual(["code", "comment"], classify_spec_lines(text))

    def test_payload_bytes_survive_comment_surface_removal(self):
        text = """# spec comment
vgate_file script.txt <<'EOF'
# payload comment stays

echo hi
EOF

# another spec comment
vgate_assert 01 serial-contains x
"""
        self.assertEqual(
            """vgate_file script.txt <<'EOF'
# payload comment stays

echo hi
EOF
vgate_assert 01 serial-contains x
""",
            executable_surface(text),
        )


class TestFleetSpecShape(unittest.TestCase):
    def test_spec_headers_stay_within_the_spec_format_budget(self):
        offenders = []
        for spec in sorted(SPECS.glob("*.spec")):
            lines = spec.read_text(encoding="utf-8").splitlines()
            try:
                name_line = next(i for i, line in enumerate(lines) if line.startswith("vgate_name "))
            except StopIteration:
                offenders.append((spec.name, "missing vgate_name"))
                continue
            if name_line > MAX_HEADER_LINES:
                offenders.append((spec.name, "%d header lines > %d" % (name_line, MAX_HEADER_LINES)))
            non_comment = [
                line for line in lines[:name_line]
                if line.strip() and not line.startswith("#")
            ]
            if non_comment:
                offenders.append((spec.name, "non-comment before vgate_name: %r" % non_comment[0]))
        self.assertEqual([], offenders)

    def test_fleet_specs_have_no_unterminated_heredoc_surface(self):
        errors = []
        for spec in sorted(SPECS.glob("*.spec")):
            try:
                classify_spec_lines(spec.read_text(encoding="utf-8"))
            except ValueError as error:
                errors.append((spec.name, str(error)))
        self.assertEqual([], errors)

    def test_spec_comments_have_a_fleet_byte_budget(self):
        total = 0
        rows = []
        for spec in sorted(SPECS.glob("*.spec")):
            text = spec.read_text(encoding="utf-8")
            lines = text.splitlines()
            kinds = classify_spec_lines(text)
            count = sum(len(line) + 1 for line, kind in zip(lines, kinds) if kind == "comment")
            total += count
            rows.append((count, spec.name))
        worst = ", ".join("%s=%d" % (name, count) for count, name in sorted(rows, reverse=True)[:8])
        self.assertLessEqual(
            total,
            MAX_FLEET_SPEC_COMMENT_BYTES,
            "compress spec-level comments to operational constraints, not narrative; worst: " + worst,
        )


if __name__ == "__main__":
    unittest.main()
