"""Ratchet and unit coverage for harness-owned default crash assertions."""

import importlib.util
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[2]
SPECS = ROOT / "tools/gate/specs"
MODULE_PATH = ROOT / "tools/gate/default-asserts.py"

spec = importlib.util.spec_from_file_location("default_asserts", MODULE_PATH)
default_asserts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(default_asserts)


class TestDefaultAssertParsing(unittest.TestCase):
    def test_single_and_double_quoted_exact_defaults_normalize_identically(self):
        single = "vgate_assert 01 serial-absent '[EXC] parking:'"
        double = 'vgate_assert 01 serial-absent "exited status=139"'
        self.assertEqual("[EXC] parking:", default_asserts.exact_default_line(single, "demo.spec", 1))
        self.assertEqual("exited status=139", default_asserts.exact_default_line(double, "demo.spec", 1))

    def test_backslash_escaped_needle_is_not_an_exact_default_duplicate(self):
        line = r"vgate_assert 01 serial-absent '\[EXC\] parking:'"
        self.assertIsNone(default_asserts.exact_default_line(line, "demo.spec", 1))

    def test_capture_records_exact_lines_and_optout_suppresses_duplicates(self):
        enabled = """vgate_name demo
vgate_run 01 -- true
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'
"""
        captures = default_asserts.capture_variants(enabled.encode("utf-8"))
        keys = default_asserts.duplicate_assert_keys(captures)
        self.assertIn((3, "[EXC] parking:"), keys)
        self.assertIn((4, "exited status=139"), keys)

        opted_out = """vgate_name demo
vgate_run 01 --no-default-asserts -- true
vgate_assert 01 serial-absent '[EXC] parking:'
"""
        captures = default_asserts.capture_variants(opted_out.encode("utf-8"))
        self.assertEqual(set(), default_asserts.duplicate_assert_keys(captures))

    def test_runner_flag_after_separator_is_not_a_harness_optout(self):
        self.assertTrue(default_asserts.run_defaults_enabled(("01", "--", "--no-default-asserts")))
        self.assertFalse(default_asserts.run_defaults_enabled(("01", "--no-default-asserts", "--")))


class TestFleetDefaultAssertRatchet(unittest.TestCase):
    def test_no_spec_pastes_an_exact_duplicate_of_a_harness_default_assert(self):
        offenders = []
        for spec_path in sorted(SPECS.glob("*.spec")):
            text = spec_path.read_text(encoding="utf-8")
            rows = default_asserts.pasted_default_assert_rows(text, spec_path.name)
            if not rows:
                continue
            try:
                captures = default_asserts.capture_variants(spec_path.read_bytes())
            except Exception as error:  # capture failure is itself a ratchet failure
                offenders.append("%s: capture failed: %s" % (spec_path.name, error))
                continue
            duplicate_keys = default_asserts.duplicate_assert_keys(captures)
            for line_no, tag, needle in rows:
                if (line_no, needle) in duplicate_keys:
                    offenders.append(
                        "%s:%d: run %s pastes harness default serial-absent %r"
                        % (spec_path.name, line_no, tag, needle)
                    )
        self.assertEqual([], offenders)


if __name__ == "__main__":
    unittest.main()
