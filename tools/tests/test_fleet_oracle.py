"""Fixture tests for the pinned class-B host-oracle resolver."""

import importlib.util
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
ORACLE_PATH = ROOT / "tools/lib/oracle.py"
SPEC = importlib.util.spec_from_file_location("fleet_oracle", ORACLE_PATH)
oracle = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(oracle)

BUILD_COMMAND = (
    "python3 -c \"from pathlib import Path; "
    "Path('bin').mkdir(exist_ok=True); "
    "Path('bin/tool').write_text('built')\""
)
STALE_REUSE_BUILD_COMMAND = (
    "python3 -c \"from pathlib import Path; "
    "p=Path('bin/tool'); "
    "p.parent.mkdir(exist_ok=True); "
    "p.write_text('pinned') if not p.exists() else None\""
)


class TestFleetOracle(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.tmp = Path(self.directory.name)
        self.repo_root = self.tmp / "virelaios"
        self.repo_root.mkdir()
        self.oracle_name = "demo-oracle"
        self.checkout = self.tmp / self.oracle_name
        self.table = self.tmp / "oracles.tsv"

    def write_table(self, revision, build=BUILD_COMMAND):
        self.table.write_text(
            "# fixture\n"
            "name\tenv_var\turl\trevision\tlicense\tbuild\tartifact\tconsuming_specs\n"
            + "\t".join((
                self.oracle_name,
                "DEMO_ORACLE_DIR",
                "https://example.invalid/demo-oracle",
                revision,
                "Fixture-License",
                build,
                "bin/tool",
                "demo-spec",
            ))
            + "\n",
            encoding="utf-8",
        )

    def git(self, root, *args, check=True):
        result = subprocess.run(
            ["git", "-C", str(root), *args],
            text=True,
            capture_output=True,
        )
        if check and result.returncode != 0:
            self.fail("git %s failed:\n%s%s" % (" ".join(args), result.stdout, result.stderr))
        return result

    def make_checkout(self, path=None):
        path = Path(path) if path is not None else self.checkout
        path.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(path)], check=True)
        (path / ".gitignore").write_text("bin/\n", encoding="utf-8")
        (path / "README").write_text("fixture\n", encoding="utf-8")
        self.git(path, "add", ".gitignore", "README")
        self.git(
            path,
            "-c", "user.name=Fixture",
            "-c", "user.email=fixture@example.invalid",
            "commit", "-qm", "initial",
        )
        return self.git(path, "rev-parse", "HEAD").stdout.strip()

    def resolve(self, environ=None):
        return oracle.resolve(
            self.oracle_name,
            repo_root=self.repo_root,
            environ={} if environ is None else environ,
            pins_path=self.table,
        )

    def test_missing_checkout_is_blocked_with_the_exact_prepare_commands(self):
        self.write_table("0" * 40)
        with self.assertRaises(oracle.OracleBlocked) as caught:
            self.resolve()
        message = str(caught.exception)
        self.assertIn("checkout missing", message)
        self.assertIn(
            "git clone https://example.invalid/demo-oracle %s" % self.checkout.resolve(),
            message,
        )
        self.assertIn(
            "git -C %s checkout %s" % (self.checkout.resolve(), "0" * 40),
            message,
        )
        self.assertNotIn("git clone", message.splitlines()[0])

    def test_wrong_revision_is_blocked_before_building(self):
        pinned = self.make_checkout()
        self.write_table(pinned)
        (self.checkout / "README").write_text("fixture\nsecond\n", encoding="utf-8")
        self.git(self.checkout, "add", "README")
        self.git(
            self.checkout,
            "-c", "user.name=Fixture",
            "-c", "user.email=fixture@example.invalid",
            "commit", "-qm", "drift",
        )
        drifted = self.git(self.checkout, "rev-parse", "HEAD").stdout.strip()
        with self.assertRaises(oracle.OracleBlocked) as caught:
            self.resolve()
        message = str(caught.exception)
        self.assertIn("revision drift", message)
        self.assertIn("HEAD=%s pinned=%s" % (drifted, pinned), message)
        self.assertIn("git -C %s checkout %s" % (self.checkout.resolve(), pinned), message)
        self.assertFalse((self.checkout / "bin/tool").exists())

        stderr = io.StringIO()
        with patch("sys.stderr", stderr):
            with self.assertRaises(SystemExit) as boundary:
                oracle.resolve_or_exit(
                    self.oracle_name,
                    repo_root=self.repo_root,
                    environ={"VGATE_RC_BLOCKED_PREREQ": "3"},
                    pins_path=self.table,
                )
        self.assertEqual(boundary.exception.code, 3)
        self.assertIn("revision drift", stderr.getvalue())

    def test_dirty_checkout_is_blocked_before_building(self):
        pinned = self.make_checkout()
        self.write_table(pinned)
        (self.checkout / "noise").write_text("dirty\n", encoding="utf-8")
        with self.assertRaises(oracle.OracleBlocked) as caught:
            self.resolve()
        message = str(caught.exception)
        self.assertIn("checkout is dirty", message)
        self.assertIn("?? noise", message)
        self.assertFalse((self.checkout / "bin/tool").exists())

    def test_dirty_checkout_cannot_hide_untracked_files_in_git_config(self):
        pinned = self.make_checkout()
        self.write_table(pinned)
        (self.checkout / "noise").write_text("dirty\n", encoding="utf-8")
        self.git(self.checkout, "config", "status.showUntrackedFiles", "no")
        with self.assertRaises(oracle.OracleBlocked) as caught:
            self.resolve()
        self.assertIn("?? noise", str(caught.exception))
        self.assertFalse((self.checkout / "bin/tool").exists())

    def test_right_revision_clean_checkout_builds_and_stays_rerunnable(self):
        pinned = self.make_checkout()
        self.write_table(pinned)
        resolved = self.resolve()
        self.assertEqual(resolved.source_root, self.checkout.resolve())
        self.assertNotEqual(resolved.root, resolved.source_root)
        self.assertEqual(resolved.revision, pinned)
        self.assertEqual(resolved.artifact, resolved.root / "bin/tool")
        self.assertEqual(resolved.artifact.read_text(encoding="utf-8"), "built")
        self.assertFalse((self.checkout / "bin/tool").exists())
        again = self.resolve()
        self.assertEqual(again.revision, pinned)
        self.assertNotEqual(again.root, resolved.root)

    def test_env_var_override_wins_over_the_default_sibling_path(self):
        elsewhere = self.tmp / "elsewhere"
        pinned = self.make_checkout(elsewhere)
        self.write_table(pinned)
        resolved = self.resolve({"DEMO_ORACLE_DIR": str(elsewhere)})
        self.assertEqual(resolved.source_root, elsewhere.resolve())

    def test_assume_unchanged_tracked_content_is_blocked(self):
        pinned = self.make_checkout()
        self.write_table(pinned)
        (self.checkout / "README").write_text("tampered\n", encoding="utf-8")
        self.git(self.checkout, "update-index", "--assume-unchanged", "README")
        with self.assertRaises(oracle.OracleBlocked) as caught:
            self.resolve()
        message = str(caught.exception)
        self.assertIn("index flags", message)
        self.assertIn("README", message)

    def test_skip_worktree_tracked_content_is_blocked(self):
        pinned = self.make_checkout()
        self.write_table(pinned)
        (self.checkout / "README").write_text("tampered\n", encoding="utf-8")
        self.git(self.checkout, "update-index", "--skip-worktree", "README")
        with self.assertRaises(oracle.OracleBlocked) as caught:
            self.resolve()
        message = str(caught.exception)
        self.assertIn("index flags", message)
        self.assertIn("README", message)

    def test_ignored_nested_directory_inside_a_clean_repo_is_not_an_oracle(self):
        pinned = self.make_checkout()
        self.write_table(pinned)
        nested = self.checkout / "bin" / "fake-oracle"
        nested.mkdir(parents=True)
        with self.assertRaises(oracle.OracleBlocked) as caught:
            self.resolve({"DEMO_ORACLE_DIR": str(nested)})
        self.assertIn("worktree top-level", str(caught.exception))

    def test_preexisting_ignored_artifact_never_enters_the_resolved_artifact(self):
        pinned = self.make_checkout()
        self.write_table(pinned, build=STALE_REUSE_BUILD_COMMAND)
        (self.checkout / "bin").mkdir()
        (self.checkout / "bin/tool").write_text("foreign", encoding="utf-8")
        resolved = self.resolve()
        self.assertEqual(resolved.artifact.read_text(encoding="utf-8"), "pinned")
        self.assertEqual((self.checkout / "bin/tool").read_text(encoding="utf-8"), "foreign")

    def test_run_scoped_build_roots_are_unique_across_resolutions(self):
        pinned = self.make_checkout()
        self.write_table(pinned)
        run_dir = self.tmp / "run"
        run_dir.mkdir()
        first = self.resolve({"RUN_DIR": str(run_dir)})
        second = self.resolve({"RUN_DIR": str(run_dir)})
        self.assertNotEqual(first.root, second.root)
        self.assertTrue(first.root.is_relative_to(run_dir.resolve()))
        self.assertTrue(second.root.is_relative_to(run_dir.resolve()))

    def test_symlinked_env_override_resolves_the_real_worktree_top(self):
        elsewhere = self.tmp / "elsewhere"
        pinned = self.make_checkout(elsewhere)
        self.write_table(pinned)
        link = self.tmp / "oracle-link"
        link.symlink_to(elsewhere, target_is_directory=True)
        resolved = self.resolve({"DEMO_ORACLE_DIR": str(link)})
        self.assertEqual(resolved.source_root, elsewhere.resolve())
        self.assertEqual(resolved.artifact.read_text(encoding="utf-8"), "built")

    def test_linked_worktree_is_a_valid_oracle_root(self):
        pinned = self.make_checkout()
        self.write_table(pinned)
        linked = self.tmp / "linked-oracle"
        self.git(self.checkout, "worktree", "add", "--detach", str(linked), pinned)
        resolved = self.resolve({"DEMO_ORACLE_DIR": str(linked)})
        self.assertEqual(resolved.source_root, linked.resolve())
        self.assertEqual(resolved.artifact.read_text(encoding="utf-8"), "built")

    def test_setup_boundary_prints_remedy_and_exits_with_blocked_prereq_rc(self):
        self.write_table("0" * 40)
        stderr = io.StringIO()
        with patch("sys.stderr", stderr):
            with self.assertRaises(SystemExit) as caught:
                oracle.resolve_or_exit(
                    self.oracle_name,
                    repo_root=self.repo_root,
                    environ={"VGATE_RC_BLOCKED_PREREQ": "3"},
                    pins_path=self.table,
                )
        self.assertEqual(caught.exception.code, 3)
        self.assertIn("checkout missing", stderr.getvalue())
        self.assertIn("git clone https://example.invalid/demo-oracle", stderr.getvalue())

    def test_shipped_pin_table_covers_every_wired_oracle(self):
        pins = oracle.load_pins(ROOT / "tools/lib/oracles.tsv")
        self.assertEqual(set(pins), {"flint-server", "flint-client", "doom-engine"})
        self.assertEqual(
            pins["flint-server"].revision,
            "492ec039c81213f495d33af6eeeda8f39cd09e07",
        )
        self.assertEqual(
            pins["flint-client"].revision,
            "be21d96eddb67fe1b69acb173f2ea0b67c7f7d73",
        )
        self.assertEqual(
            pins["doom-engine"].revision,
            "7778be276c50cde60032fe5356f2453d78068df4",
        )
        self.assertIn("GPL", pins["doom-engine"].license)
        self.assertEqual(pins["flint-server"].artifact, "zig-out/bin/flintd")
        self.assertEqual(pins["flint-client"].artifact, "zig-out/bin/flint")
        self.assertEqual(pins["doom-engine"].artifact, "build/DOOM.ELF")
        self.assertEqual(oracle.default_repo_root(), ROOT)
        self.assertEqual(pins["flint-server"].consuming_specs, (
            "go-flint",
            "go-gostore",
            "go-paint",
            "live-agent-loop",
            "live-dev-loop",
            "live-doom",
            "live-flint-loop",
            "live-godiff-loop",
            "live-net-hub",
            "live-install-consent",
            "live-trust-journey",
        ))
        self.assertEqual(pins["flint-client"].consuming_specs, (
            "live-agent-loop",
            "live-dev-loop",
            "live-flint-loop",
            "live-godiff-loop",
        ))
        self.assertEqual(pins["doom-engine"].consuming_specs, (
            "live-doom",
            "live-doom-sound",
        ))

    def test_every_consuming_spec_calls_the_resolver_for_that_oracle(self):
        pins = oracle.load_pins(ROOT / "tools/lib/oracles.tsv")
        for pin in pins.values():
            for spec in pin.consuming_specs:
                text = (ROOT / "tools/gate/specs" / (spec + ".spec")).read_text(encoding="utf-8")
                self.assertIn(
                    'oracle.resolve_or_exit("%s")' % pin.name,
                    text,
                    "%s does not resolve %s through tools/lib/oracle.py" % (spec, pin.name),
                )


if __name__ == "__main__":
    unittest.main()
