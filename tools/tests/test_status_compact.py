"""Keep session-orientation files compact.

`AGENTS.md` is loaded into every agent session and `docs/status.md` is the
first project file it sends agents to. Status has already grown back once
from a compact table into a verbose ledger, so these bounds are the
regression test: closed-card narrative belongs on the issue tracker, in an
ADR, or in git history — not in orientation files.
"""
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
STATUS = ROOT / "docs" / "status.md"

MAX_BYTES = 24_000
MAX_LINES = 220
MAX_LINE_CHARS = 700
README_STATUS_MAX_BYTES = 4_000
README_STATUS_MAX_LINES = 60
AGENTS_MAX_BYTES = 7_000
SKILL_MAX_BYTES = 4_500
SKILL_PATH = ROOT / ".factory" / "skills" / "virelai-gate-authoring" / "SKILL.md"

# Hard-rule markers AGENTS.md must keep regardless of how it is reworded:
# the license ban, the no-POSIX/libc/QEMU identity, evidence honesty, the
# coordination machine fields, the class-B ruling, and the env-check routing.
AGENTS_REQUIRED_MARKERS = [
    "GPL",
    "POSIX",
    "QEMU",
    "Virtualization.framework",
    "observed",
    "fabricate",
    "Touches",
    "Owner",
    "verify-coordination",
    "class-B",
    "env-check",
    "verify-*.sh",
    "boot-default",
]


class TestStatusCompact(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = STATUS.read_text()
        cls.lines = cls.text.splitlines()

    def test_status_stays_small(self):
        size = STATUS.stat().st_size
        self.assertLessEqual(
            size,
            MAX_BYTES,
            f"docs/status.md is {size} bytes; cap is {MAX_BYTES}. "
            "Move closed-card narrative to the issue/ADR/git history.",
        )
        self.assertLessEqual(
            len(self.lines),
            MAX_LINES,
            f"docs/status.md is {len(self.lines)} lines; cap is {MAX_LINES}.",
        )

    def test_no_mega_rows(self):
        long_lines = [
            f"{lineno}: {len(line)} chars"
            for lineno, line in enumerate(self.lines, 1)
            if len(line) > MAX_LINE_CHARS
        ]
        self.assertEqual(
            [],
            long_lines,
            "docs/status.md lines exceed "
            f"{MAX_LINE_CHARS} chars: " + ", ".join(long_lines),
        )

    def test_agents_stays_session_sized(self):
        size = (ROOT / "AGENTS.md").stat().st_size
        self.assertLessEqual(
            size,
            AGENTS_MAX_BYTES,
            f"AGENTS.md is {size} bytes; cap is {AGENTS_MAX_BYTES}. "
            "Move detail into the targeted reference it owns.",
        )

    def test_gate_authoring_skill_stays_compact(self):
        size = SKILL_PATH.stat().st_size
        self.assertLessEqual(
            size,
            SKILL_MAX_BYTES,
            f"{SKILL_PATH.relative_to(ROOT)} is {size} bytes; cap is "
            f"{SKILL_MAX_BYTES}. Route detail to SPEC.md/AGENTS.md instead.",
        )

    def test_agents_keeps_hard_rule_markers(self):
        text = (ROOT / "AGENTS.md").read_text()
        missing = [m for m in AGENTS_REQUIRED_MARKERS if m not in text]
        self.assertEqual(
            [],
            missing,
            "AGENTS.md lost hard-rule markers: " + ", ".join(missing),
        )

    def test_readme_status_stays_pointer_sized(self):
        readme = (ROOT / "README.md").read_text()
        start = readme.index("## Status\n")
        end = readme.index("\n## ", start + 1)
        section = readme[start:end]
        line_count = len(section.splitlines())
        size = len(section.encode())
        self.assertLessEqual(
            size,
            README_STATUS_MAX_BYTES,
            f"README status section is {size} bytes; cap is "
            f"{README_STATUS_MAX_BYTES}. Keep milestone detail in docs/status.md.",
        )
        self.assertLessEqual(
            line_count,
            README_STATUS_MAX_LINES,
            f"README status section is {line_count} lines; cap is "
            f"{README_STATUS_MAX_LINES}.",
        )

    def test_active_arcs_are_not_a_closed_work_ledger(self):
        try:
            start = self.lines.index("## Active arcs") + 1
        except ValueError:
            self.fail("docs/status.md must keep a compact '## Active arcs' section")
        end = next(
            (i for i in range(start, len(self.lines)) if self.lines[i].startswith("## ")),
            len(self.lines),
        )
        closed_rows = []
        for lineno in range(start + 1, end + 1):
            line = self.lines[lineno - 1]
            if line.startswith("|") and ("**Closed**" in line or "| Closed |" in line):
                closed_rows.append(str(lineno))
        self.assertEqual(
            [],
            closed_rows,
            "closed arcs in the active table at lines " + ", ".join(closed_rows)
            + "; close the arc row or move it to the milestone ledger",
        )


if __name__ == "__main__":
    unittest.main()
