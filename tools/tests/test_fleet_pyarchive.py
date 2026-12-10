"""Class-A tests for vgate Python archives and extraction."""

import importlib.util
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


pyarchive = load_module("pyarchive", ROOT / "tools/gate/pyarchive.py")
extractor = load_module("extract_spec_python", ROOT / "tools/gate/extract-spec-python.py")
spec_lint = load_module("spec_lint_for_pyarchive", ROOT / "tools/gate/spec-lint.py")


class TestPyarchive(unittest.TestCase):
    def test_real_specs_have_no_inline_python_hooks(self):
        offenders = []
        pattern = re.compile(
            r"^\s*(?:vgate_setup_python|vgate_assert\s+\S+\s+(?:python|snapshot)).*?<<",
            re.MULTILINE,
        )
        for spec in (ROOT / "tools/gate/specs").glob("*.spec"):
            if pattern.search(spec.read_text(encoding="utf-8")):
                offenders.append(spec.name)
        self.assertEqual([], offenders)

    def test_every_fleet_archive_unit_compiles(self):
        count = 0
        for archive in (ROOT / "tools/gate/spec-support").glob("*.pyar"):
            count += len(pyarchive.check(archive))
        self.assertGreater(count, 1600)

    def test_no_exact_duplicate_units_within_an_archive(self):
        offenders = []
        for archive in sorted((ROOT / "tools/gate/spec-support").glob("*.pyar")):
            order, bodies = pyarchive.read_units(archive)
            canonical = {}
            for name in order:
                body = bodies[name]
                if body in canonical:
                    offenders.append("%s:%s duplicates %s" % (archive.name, name, canonical[body]))
                else:
                    canonical[body] = name
        self.assertEqual([], offenders)

    def test_no_exact_duplicate_units_across_archives(self):
        offenders = []
        canonical = {}
        for archive in sorted((ROOT / "tools/gate/spec-support").glob("*.pyar")):
            order, bodies = pyarchive.read_units(archive)
            for name in order:
                body = bodies[name].encode("utf-8")
                first = canonical.get(body)
                if first is None:
                    canonical[body] = (archive.name, name)
                elif first[0] != archive.name:
                    offenders.append("%s:%s duplicates %s:%s" % (archive.name, name, first[0], first[1]))
        self.assertEqual([], offenders)

    def test_round_trip_preserves_exact_unit_bodies(self):
        units = [
            ("setup-01", "import sys\nprint(sys.argv)\n"),
            ("assert-01-python-01", "x = 1\n\nassert x == 1\n"),
            ("empty", ""),
        ]
        with tempfile.TemporaryDirectory() as tempdir:
            path = Path(tempdir) / "probe.pyar"
            path.write_text(pyarchive.format_units(units), encoding="utf-8")
            names, read = pyarchive.read_units(path)
            self.assertEqual(names, [unit[0] for unit in units])
            self.assertEqual(read, dict(units))
            for name, body in units:
                self.assertEqual(pyarchive.extract(path, name), body)

    def test_check_rejects_a_python_syntax_error_with_unit_context(self):
        with tempfile.TemporaryDirectory() as tempdir:
            path = Path(tempdir) / "bad.pyar"
            path.write_text(pyarchive.format_units([("bad", "def broken(:\n")]), encoding="utf-8")
            with self.assertRaisesRegex(pyarchive.ArchiveError, "bad.*syntax error"):
                pyarchive.check(path)

    def test_wrong_line_count_is_rejected(self):
        text = "# vgate-python-archive v1\n# unit u lines=2\nprint(1)\n# end u\n"
        with tempfile.TemporaryDirectory() as tempdir:
            path = Path(tempdir) / "bad.pyar"
            path.write_text(text, encoding="utf-8")
            with self.assertRaisesRegex(pyarchive.ArchiveError, "line count|truncated"):
                pyarchive.read_units(path)

    def test_extractor_rewrites_all_three_python_hooks_without_changing_bodies(self):
        setup_body = "import os\nprint(os.environ.get('RUN_DIR'))\n"
        python_body = "import sys\nassert sys.argv\n"
        snapshot_body = "import sys\nassert sys.argv[1].endswith('.raw')\n"
        spec_text = """vgate_name probe
vgate_setup_python <<'PY'
%sPY
vgate_run 01 -- --timeout 1
vgate_assert 01 python <<'PY'
%sPY
vgate_assert 01 snapshot 'snap-*.raw' <<'PY'
%sPY
""" % (setup_body, python_body, snapshot_body)
        with tempfile.TemporaryDirectory() as tempdir:
            spec = Path(tempdir) / "probe.spec"
            spec.write_text(spec_text, encoding="utf-8")
            archive, rewritten, units, count = extractor.extract_spec(spec)
            self.assertEqual(count, 3)
            self.assertEqual(dict(units)["setup-01"], setup_body)
            self.assertEqual(dict(units)["assert-01-python-01"], python_body)
            self.assertEqual(dict(units)["assert-01-snapshot-01"], snapshot_body)
            self.assertIn("vgate_setup_python_archive %s setup-01\n" % archive, rewritten)
            self.assertIn("vgate_assert 01 python-archive %s assert-01-python-01\n" % archive, rewritten)
            self.assertIn(
                "vgate_assert 01 snapshot-archive 'snap-*.raw' %s assert-01-snapshot-01\n" % archive,
                rewritten,
            )
            self.assertNotIn("<<'PY'", rewritten)

    def test_spec_lint_materializes_external_references(self):
        archive_rel = Path("artifacts/test-fleet-pyarchive/probe.pyar")
        archive_abs = ROOT / archive_rel
        shutil.rmtree(archive_abs.parent, ignore_errors=True)
        self.addCleanup(lambda: shutil.rmtree(archive_abs.parent, ignore_errors=True))
        archive_abs.parent.mkdir(parents=True, exist_ok=True)
        setup_body = "import socket\n"
        python_body = "print('assert')\n"
        archive_abs.write_text(pyarchive.format_units([
            ("setup-01", setup_body),
            ("assert-01-python-01", python_body),
        ]), encoding="utf-8")
        spec_text = """vgate_name probe
vgate_setup_python_archive {archive} setup-01
vgate_assert 01 python-archive {archive} assert-01-python-01
""".format(archive=archive_rel.as_posix())
        with tempfile.TemporaryDirectory() as tempdir:
            spec = Path(tempdir) / "probe.spec"
            spec.write_text(spec_text, encoding="utf-8")
            commands, inline = spec_lint.parse_spec(spec)
            external = spec_lint.external_reference_heredocs("probe", commands)
            self.assertEqual(inline, [])
            by_kind = {}
            for heredoc in external:
                by_kind.setdefault(heredoc.kind, []).append(heredoc)
            self.assertEqual(by_kind["setup"][0].body, setup_body)
            self.assertEqual(by_kind["assert"][0].body, python_body)

    def test_vgate_loads_archive_units_before_rejecting_a_runless_probe(self):
        probe_dir = ROOT / "artifacts/test-fleet-pyarchive-vgate"
        shutil.rmtree(probe_dir, ignore_errors=True)
        self.addCleanup(lambda: shutil.rmtree(probe_dir, ignore_errors=True))
        probe_dir.mkdir(parents=True)
        archive_rel = probe_dir.relative_to(ROOT) / "probe.pyar"
        archive_abs = ROOT / archive_rel
        archive_abs.write_text(pyarchive.format_units([
            ("setup-01", "print('setup body')\n"),
            ("assert-01-python-01", "print('assert body')\n"),
        ]), encoding="utf-8")
        spec = probe_dir / "probe.spec"
        spec.write_text("""vgate_name pyarchive-load-probe
vgate_setup_python_archive %s setup-01
vgate_assert 01 python-archive %s assert-01-python-01
""" % (archive_rel.as_posix(), archive_rel.as_posix()), encoding="utf-8")
        result = subprocess.run(
            ["bash", "tools/gate/vgate.sh", spec.relative_to(ROOT).as_posix()],
            cwd=ROOT,
            text=True,
            capture_output=True,
        )
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("spec declares no vgate_run", result.stderr + result.stdout)
        self.assertNotIn("cannot extract", result.stderr + result.stdout)


if __name__ == "__main__":
    unittest.main()
