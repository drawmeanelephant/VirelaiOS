"""Fixture tests for the pinned class-B host-oracle resolver."""

import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zlib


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
COPY_README_BUILD_COMMAND = (
    "python3 -c \"from pathlib import Path; "
    "Path('bin').mkdir(exist_ok=True); "
    "Path('bin/tool').write_text(Path('README').read_text())\""
)


def spec_python_surface(spec):
    """Return a spec plus the Python archive bodies its DSL references."""
    path = ROOT / "tools/gate/specs" / (spec + ".spec")
    pieces = [path.read_text(encoding="utf-8")]
    archives = sorted(set(re.findall(r"tools/gate/spec-support/[A-Za-z0-9_.-]+\.pyar", pieces[0])))
    for relative in archives:
        pieces.append((ROOT / relative).read_text(encoding="utf-8"))
    return "\n".join(pieces)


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
        self.toolchain = self.make_fixture_toolchain()

    def make_fixture_toolchain(self):
        bin_dir = self.tmp / "fixture-boundary-bin"
        bin_dir.mkdir()
        python = bin_dir / "python3"
        python.symlink_to("/usr/bin/python3")
        (bin_dir / "python").symlink_to("/usr/bin/python3")
        zig = bin_dir / "zig"
        zig.symlink_to("/bin/false")
        return {
            "bin": bin_dir,
            "zig": zig,
            "python": python,
            "zig_provenance": {"fixture": True},
        }

    def write_fake_pinned_zig(self, path):
        path.write_text(
            "#!/bin/sh\n"
            "if [ \"${1:-}\" = cc ]; then\n"
            "  shift\n"
            "  exec /usr/bin/clang \"$@\"\n"
            "fi\n"
            "if [ \"${1:-}\" = version ]; then\n"
            "  echo 0.17.0-pinned-fixture\n"
            "  exit 0\n"
            "fi\n"
            "echo fake pinned zig\n",
            encoding="utf-8",
        )
        path.chmod(0o755)

    def fake_pinned_zig_preparer(self, compiler):
        def prepare():
            return {
                "cache": self.tmp / "fake-zig-cache",
                "compiler": compiler.resolve(),
                "zig": (compiler / "zig").resolve(),
                "lib": (compiler / "lib").resolve(),
                "provenance": {"fixture": True},
            }
        return prepare

    def write_table(self, revision, build=BUILD_COMMAND, artifact="bin/tool"):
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
                artifact,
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
        resolved = oracle.resolve(
            self.oracle_name,
            repo_root=self.repo_root,
            environ={} if environ is None else environ,
            pins_path=self.table,
            toolchain=self.toolchain,
        )
        self.addCleanup(resolved.close)
        return resolved

    def corrupt_readme_blob(self, content):
        blob = self.git(self.checkout, "hash-object", "README").stdout.strip()
        object_path = (
            self.checkout / ".git/objects" / blob[:2] / blob[2:]
        )
        compressed = object_path.read_bytes()
        object_type = zlib.decompress(compressed).split(b" ", 1)[0]
        object_path.chmod(0o644)
        object_path.write_bytes(zlib.compress(
            object_type
            + b" "
            + str(len(content)).encode("ascii")
            + b"\0"
            + content
        ))
        return blob

    def synthetic_commit(self, entries):
        tree_input = "".join(
            "%s %s %s" % (mode, kind, object_id) + chr(9) + name + chr(10)
            for mode, kind, object_id, name in entries
        )
        tree = subprocess.run(
            ["git", "-C", str(self.checkout), "mktree"],
            input=tree_input,
            text=True,
            capture_output=True,
        )
        if tree.returncode != 0:
            self.fail("git mktree failed: " + tree.stderr)
        commit = subprocess.run(
            [
                "git", "-C", str(self.checkout),
                "-c", "user.name=Fixture",
                "-c", "user.email=fixture@example.invalid",
                "commit-tree", tree.stdout.strip(), "-m", "synthetic",
            ],
            text=True,
            capture_output=True,
        )
        if commit.returncode != 0:
            self.fail("git commit-tree failed: " + commit.stderr)
        return commit.stdout.strip()

    def write_foreign_readme_tar(self, path):
        payload = b"foreign-tar\n"
        with tarfile.open(path, "w") as archive:
            entry = tarfile.TarInfo("README")
            entry.size = len(payload)
            archive.addfile(entry, io.BytesIO(payload))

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

    def test_tracked_artifact_input_is_cleared_before_a_noop_build(self):
        self.make_checkout()
        (self.checkout / "bin").mkdir()
        (self.checkout / "bin/tool").write_text("tracked-not-built\n", encoding="utf-8")
        self.git(self.checkout, "add", "-f", "bin/tool")
        self.git(
            self.checkout,
            "-c", "user.name=Fixture",
            "-c", "user.email=fixture@example.invalid",
            "commit", "-qm", "tracked artifact",
        )
        pinned = self.git(self.checkout, "rev-parse", "HEAD").stdout.strip()
        self.write_table(pinned, build="true")
        with self.assertRaises(oracle.OracleBlocked) as caught:
            self.resolve()
        self.assertIn("artifact missing after build", str(caught.exception))

    def test_tracked_artifact_input_does_not_make_make_up_to_date(self):
        self.make_checkout()
        (self.checkout / "build").mkdir()
        (self.checkout / "build/tool").write_text("tracked-not-built\n", encoding="utf-8")
        (self.checkout / "source.txt").write_text("rebuilt\n", encoding="utf-8")
        (self.checkout / "Makefile").write_text(
            "build/tool: source.txt\n\tmkdir -p build\n\tcp source.txt build/tool\n",
            encoding="utf-8",
        )
        self.git(self.checkout, "add", "build/tool", "source.txt", "Makefile")
        self.git(
            self.checkout,
            "-c", "user.name=Fixture",
            "-c", "user.email=fixture@example.invalid",
            "commit", "-qm", "tracked rebuildable artifact",
        )
        pinned = self.git(self.checkout, "rev-parse", "HEAD").stdout.strip()
        self.write_table(pinned, build="make build/tool", artifact="build/tool")
        resolved = self.resolve()
        self.assertEqual(resolved.artifact.read_text(encoding="utf-8"), "rebuilt\n")

    def test_tracked_artifact_directory_collision_is_blocked_before_build(self):
        self.make_checkout()
        (self.checkout / "bin/tool").mkdir(parents=True)
        (self.checkout / "bin/tool/input").write_text("source\n", encoding="utf-8")
        self.git(self.checkout, "add", "-f", "bin/tool/input")
        self.git(
            self.checkout,
            "-c", "user.name=Fixture",
            "-c", "user.email=fixture@example.invalid",
            "commit", "-qm", "artifact directory",
        )
        pinned = self.git(self.checkout, "rev-parse", "HEAD").stdout.strip()
        self.write_table(pinned, build="true")
        with self.assertRaises(oracle.OracleBlocked) as caught:
            self.resolve()
        self.assertIn("artifact path is a directory", str(caught.exception))

    def test_artifact_inside_private_state_is_rejected_case_insensitively(self):
        for artifact in (
            ".oracle-build-env/bin/zig",
            ".OrAcLe-BuIlD-EnV/bin/zig",
        ):
            with self.subTest(artifact=artifact):
                self.write_table("0" * 40, artifact=artifact)
                with self.assertRaises(oracle.OracleTableError) as caught:
                    oracle.load_pins(self.table)
                self.assertIn("overlaps reserved oracle private state", str(caught.exception))

    def test_symlinked_artifact_parent_is_rejected_without_deleting_pinned_input(self):
        self.make_checkout()
        (self.checkout / "src").mkdir()
        (self.checkout / "src/tool").write_text("pinned-input\n", encoding="utf-8")
        (self.checkout / "out").symlink_to("src", target_is_directory=True)
        self.git(self.checkout, "add", "src/tool", "out")
        self.git(
            self.checkout,
            "-c", "user.name=Fixture",
            "-c", "user.email=fixture@example.invalid",
            "commit", "-qm", "symlinked artifact parent",
        )
        pinned = self.git(self.checkout, "rev-parse", "HEAD").stdout.strip()
        self.write_table(pinned, build="true", artifact="out/tool")
        with self.assertRaises(oracle.OracleBlocked) as caught:
            self.resolve()
        self.assertIn("artifact overlaps pinned source content", str(caught.exception))
        self.assertIn("symlink", str(caught.exception))
        export_root = self.tmp / "export-inspect"
        oracle.export_revision(type("R", (), {"pin": oracle.load_pins(self.table)[self.oracle_name], "source_root": self.checkout})(), pinned, export_root)
        self.assertEqual((export_root / "src/tool").read_text(encoding="utf-8"), "pinned-input\n")

    def test_case_variant_artifact_input_is_rejected_as_source_overlap(self):
        self.make_checkout()
        (self.checkout / "BIN").mkdir()
        (self.checkout / "BIN/TOOL").write_text("pinned-input\n", encoding="utf-8")
        self.git(self.checkout, "add", "-f", "BIN/TOOL")
        self.git(
            self.checkout,
            "-c", "user.name=Fixture",
            "-c", "user.email=fixture@example.invalid",
            "commit", "-qm", "case artifact input",
        )
        pinned = self.git(self.checkout, "rev-parse", "HEAD").stdout.strip()
        self.write_table(pinned, build="true", artifact="bin/tool")
        with self.assertRaises(oracle.OracleBlocked) as caught:
            self.resolve()
        self.assertIn("artifact overlaps pinned source content", str(caught.exception))
        self.assertIn("case-insensitive", str(caught.exception))

    def test_unicode_normalization_alias_is_rejected_as_source_overlap(self):
        pairs = (
            ("composed", "\u00e9-tool", "e\u0301-tool"),
            ("canonical-caseless", "\u0390-tool", "\u03aa\u0301-tool"),
        )
        for label, input_name, artifact_name in pairs:
            with self.subTest(label=label):
                shutil.rmtree(self.checkout, ignore_errors=True)
                self.make_checkout()
                (self.checkout / "bin").mkdir()
                (self.checkout / "bin" / input_name).write_text("pinned-input\n", encoding="utf-8")
                self.git(self.checkout, "add", "-f", "bin/" + input_name)
                self.git(self.checkout, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "unicode input")
                pinned = self.git(self.checkout, "rev-parse", "HEAD").stdout.strip()
                self.write_table(pinned, build="true", artifact="bin/" + artifact_name)
                with self.assertRaises(oracle.OracleBlocked) as caught:
                    self.resolve()
                self.assertIn("artifact overlaps pinned source content", str(caught.exception))

    def test_post_build_artifact_alias_forms_are_rejected(self):
        forms = (
            ("final symlink", "from pathlib import Path; Path('bin').mkdir(); Path('bin/tool').symlink_to('../src/tool')"),
            ("parent symlink", "from pathlib import Path; Path('bin').symlink_to('src', target_is_directory=True)"),
            ("hardlink", "import os; os.mkdir('bin'); os.link('src/tool','bin/tool')"),
        )
        for label, body in forms:
            with self.subTest(label=label):
                shutil.rmtree(self.checkout, ignore_errors=True)
                self.make_checkout()
                (self.checkout / "src").mkdir()
                (self.checkout / "src/tool").write_text("pinned-input\n", encoding="utf-8")
                self.git(self.checkout, "add", "src/tool")
                self.git(self.checkout, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "input")
                pinned = self.git(self.checkout, "rev-parse", "HEAD").stdout.strip()
                command = "python3 -c " + shlex.quote(body)
                self.write_table(pinned, build=command)
                with self.assertRaises(oracle.OracleBlocked) as caught:
                    self.resolve()
                self.assertIn("artifact overlaps pinned source content", str(caught.exception))

    def test_nested_private_name_and_private_ancestor_do_not_disable_inode_inventory(self):
        forms = (
            ("nested-private-name", False),
            ("private-run-ancestor", True),
        )
        for label, private_ancestor in forms:
            with self.subTest(label=label):
                shutil.rmtree(self.checkout, ignore_errors=True)
                self.make_checkout()
                input_path = self.checkout / "src" / oracle.PRIVATE_STATE_NAME / "input"
                input_path.parent.mkdir(parents=True)
                input_path.write_text("pinned-input\n", encoding="utf-8")
                self.git(self.checkout, "add", "src")
                self.git(self.checkout, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "nested input")
                pinned = self.git(self.checkout, "rev-parse", "HEAD").stdout.strip()
                body = "import os; os.mkdir('bin'); os.link('src/%s/input','bin/tool')" % oracle.PRIVATE_STATE_NAME
                self.write_table(pinned, build="python3 -c " + shlex.quote(body))
                environ = {}
                if private_ancestor:
                    run_dir = self.tmp / oracle.PRIVATE_STATE_NAME / "run"
                    run_dir.mkdir(parents=True)
                    environ["RUN_DIR"] = str(run_dir)
                with self.assertRaises(oracle.OracleBlocked) as caught:
                    self.resolve(environ)
                self.assertIn("shares an inode with a pre-build input", str(caught.exception))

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

    def test_replacement_refs_are_rejected_before_export(self):
        pinned = self.make_checkout()
        self.write_table(pinned, build=COPY_README_BUILD_COMMAND)
        blob = self.git(self.checkout, "hash-object", "README").stdout.strip()
        foreign_input = self.tmp / "foreign-input"
        foreign_input.write_text("foreign\n", encoding="utf-8")
        foreign = self.git(
            self.checkout, "hash-object", "-w", str(foreign_input)
        ).stdout.strip()
        self.git(self.checkout, "replace", blob, foreign)
        with self.assertRaises(oracle.OracleBlocked) as caught:
            self.resolve()
        self.assertIn("replacement refs", str(caught.exception))

    def test_info_attributes_cannot_change_exported_bytes(self):
        pinned = self.make_checkout()
        self.write_table(pinned, build=COPY_README_BUILD_COMMAND)
        attributes = self.checkout / ".git/info/attributes"
        attributes.write_text("README export-ignore\n", encoding="utf-8")
        resolved = self.resolve()
        self.assertEqual(resolved.artifact.read_text(encoding="utf-8"), "fixture\n")

    def test_config_injected_attributes_cannot_change_exported_bytes(self):
        pinned = self.make_checkout()
        self.write_table(pinned, build=COPY_README_BUILD_COMMAND)
        attributes = self.tmp / "injected-attributes"
        attributes.write_text("README export-ignore\n", encoding="utf-8")
        injected = {
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "core.attributesFile",
            "GIT_CONFIG_VALUE_0": str(attributes),
        }
        with patch.dict(os.environ, injected):
            resolved = self.resolve()
        self.assertEqual(resolved.artifact.read_text(encoding="utf-8"), "fixture\n")

    def test_corrupt_loose_object_is_rejected_before_export(self):
        pinned = self.make_checkout()
        self.write_table(pinned, build=COPY_README_BUILD_COMMAND)
        blob = self.corrupt_readme_blob(b"corrupt\n")
        with self.assertRaises(oracle.OracleBlocked) as caught:
            self.resolve()
        message = str(caught.exception)
        self.assertIn("object integrity", message)
        self.assertIn(blob, message)

    def test_tar_environment_cannot_redirect_or_reconfigure_export(self):
        pinned = self.make_checkout()
        self.write_table(pinned, build=COPY_README_BUILD_COMMAND)
        foreign_tar = self.tmp / "foreign.tar"
        self.write_foreign_readme_tar(foreign_tar)
        hostile = {
            "TAPE": str(foreign_tar),
            "TAR_OPTIONS": "--definitely-invalid",
            "TAR_READER_OPTIONS": "definitely-invalid",
            "TAR_WRITER_OPTIONS": "definitely-invalid",
        }
        with patch.dict(os.environ, hostile):
            resolved = self.resolve()
        self.assertEqual(resolved.artifact.read_text(encoding="utf-8"), "fixture\n")

    def test_git_dir_and_work_tree_cannot_make_a_fake_checkout_pass(self):
        pinned = self.make_checkout()
        self.write_table(pinned, build=COPY_README_BUILD_COMMAND)
        fake = self.tmp / "fake-checkout"
        fake.mkdir()
        for name in (".gitignore", "README"):
            (fake / name).write_text(
                (self.checkout / name).read_text(encoding="utf-8"),
                encoding="utf-8",
            )
        injected = {
            "GIT_DIR": str(self.checkout / ".git"),
            "GIT_WORK_TREE": str(fake),
        }
        with patch.dict(os.environ, injected):
            with self.assertRaises(oracle.OracleBlocked) as caught:
                self.resolve({"DEMO_ORACLE_DIR": str(fake)})
        self.assertIn("not a git checkout", str(caught.exception))

    def test_object_index_and_alternates_environment_is_controlled(self):
        pinned = self.make_checkout()
        self.write_table(pinned, build=COPY_README_BUILD_COMMAND)
        foreign_objects = self.tmp / "foreign-objects"
        foreign_objects.mkdir()
        hostile = {
            "GIT_INDEX_FILE": str(self.tmp / "foreign-index"),
            "GIT_OBJECT_DIRECTORY": str(foreign_objects),
            "GIT_ALTERNATE_OBJECT_DIRECTORIES": str(self.tmp / "foreign-alternates"),
            "GIT_ATTR_SOURCE": pinned,
            "GIT_CONFIG_PARAMETERS": "'core.attributesFile'='%s'" % (self.tmp / "none"),
        }
        with patch.dict(os.environ, hostile):
            resolved = self.resolve()
        self.assertEqual(resolved.artifact.read_text(encoding="utf-8"), "fixture\n")

    def test_local_filter_configuration_is_rejected_before_it_can_execute(self):
        pinned = self.make_checkout()
        self.write_table(pinned)
        marker = self.tmp / "filter-executed"
        self.git(
            self.checkout, "config", "filter.poison.clean",
            "touch %s; cat" % marker,
        )
        attributes = self.checkout / ".git/info/attributes"
        attributes.write_text("README filter=poison\n", encoding="utf-8")
        (self.checkout / "README").write_text("dirty\n", encoding="utf-8")
        with self.assertRaises(oracle.OracleBlocked) as caught:
            self.resolve()
        self.assertIn("command configuration", str(caught.exception))
        self.assertFalse(marker.exists())

    def test_worktree_filter_configuration_is_rejected_before_it_can_execute(self):
        pinned = self.make_checkout()
        self.write_table(pinned)
        marker = self.tmp / "worktree-filter-executed"
        self.git(self.checkout, "config", "extensions.worktreeConfig", "true")
        self.git(
            self.checkout, "config", "--worktree", "filter.poison.clean",
            "touch %s; cat" % marker,
        )
        attributes = self.checkout / ".git/info/attributes"
        attributes.write_text("README filter=poison\n", encoding="utf-8")
        (self.checkout / "README").write_text("dirty\n", encoding="utf-8")
        with self.assertRaises(oracle.OracleBlocked) as caught:
            self.resolve()
        self.assertIn("command configuration", str(caught.exception))
        self.assertFalse(marker.exists())

    def test_worktree_mode_still_scans_local_filter_configuration(self):
        pinned = self.make_checkout()
        self.write_table(pinned)
        marker = self.tmp / "local-filter-under-worktree-config-executed"
        self.git(self.checkout, "config", "extensions.worktreeConfig", "true")
        self.git(
            self.checkout, "config", "filter.poison.clean",
            "touch %s; cat" % marker,
        )
        attributes = self.checkout / ".git/info/attributes"
        attributes.write_text("README filter=poison" + chr(10), encoding="utf-8")
        (self.checkout / "README").write_text("dirty" + chr(10), encoding="utf-8")
        with self.assertRaises(oracle.OracleBlocked) as caught:
            self.resolve()
        self.assertIn("command configuration", str(caught.exception))
        self.assertFalse(marker.exists())

    def test_worktree_config_extension_without_worktree_file_is_valid(self):
        pinned = self.make_checkout()
        self.write_table(pinned)
        self.git(self.checkout, "config", "extensions.worktreeConfig", "true")
        self.assertFalse((self.checkout / ".git/config.worktree").exists())
        resolved = self.resolve()
        self.assertEqual(resolved.artifact.read_text(encoding="utf-8"), "built")

    def test_ambient_path_and_build_tool_variables_cannot_redirect_build(self):
        pinned = self.make_checkout()
        self.write_table(pinned)
        shim = self.tmp / "shim-bin"
        shim.mkdir()
        marker = self.tmp / "shim-python-executed"
        python_shim = shim / "python3"
        python_shim.write_text(
            "#!/bin/sh" + chr(10)
            + "echo executed > " + str(marker) + chr(10)
            + "exit 1" + chr(10),
            encoding="utf-8",
        )
        python_shim.chmod(0o755)
        hostile = {
            "PATH": str(shim),
            "ZIG": str(shim / "zig"),
            "PYTHON": str(shim / "python"),
            "CC": str(shim / "cc"),
            "MAKEFILES": str(self.tmp / "evil.mk"),
            "MAKEFLAGS": "--no-builtin-rules",
            "PYTHONPATH": str(self.tmp / "python-injection"),
        }
        resolved = self.resolve(hostile)
        self.assertEqual(resolved.artifact.read_text(encoding="utf-8"), "built")
        self.assertFalse(marker.exists())

    def test_makefile_include_and_tool_variables_cannot_redirect_make_build(self):
        pinned = self.make_checkout()
        makefile = (
            "PYTHON ?= python3" + chr(10)
            + "all:" + chr(10)
            + chr(9) + "$(PYTHON) --version" + chr(10)
            + chr(9) + "mkdir -p bin" + chr(10)
            + chr(9) + "printf pinned > bin/tool" + chr(10)
        )
        (self.checkout / "Makefile").write_text(makefile, encoding="utf-8")
        self.git(self.checkout, "add", "Makefile")
        self.git(
            self.checkout,
            "-c", "user.name=Fixture",
            "-c", "user.email=fixture@example.invalid",
            "commit", "-qm", "make build",
        )
        pinned = self.git(self.checkout, "rev-parse", "HEAD").stdout.strip()
        self.write_table(pinned, build="make")
        shim = self.tmp / "make-python-shim"
        marker = self.tmp / "make-python-shim-executed"
        shim.write_text(
            "#!/bin/sh" + chr(10)
            + "echo executed > " + str(marker) + chr(10)
            + "mkdir -p bin" + chr(10)
            + "echo foreign > bin/tool" + chr(10),
            encoding="utf-8",
        )
        shim.chmod(0o755)
        evil_makefile = self.tmp / "evil.mk"
        evil_makefile.write_text("PYTHON := " + str(shim) + chr(10), encoding="utf-8")
        hostile = {
            "MAKEFILES": str(evil_makefile),
            "PYTHON": str(self.tmp / "ambient-python-shim"),
            "MAKEFLAGS": "--no-builtin-rules",
        }
        resolved = self.resolve(hostile)
        self.assertEqual(resolved.artifact.read_text(encoding="utf-8"), "pinned")
        self.assertFalse(marker.exists())

    def test_build_environment_is_allowlisted_and_per_export(self):
        root = self.tmp / "build-env-root"
        root.mkdir()
        hostile = {
            "PATH": str(self.tmp / "bad-path"),
            "ZIG": str(self.tmp / "bad-zig"),
            "PYTHON": str(self.tmp / "bad-python"),
            "CC": str(self.tmp / "bad-cc"),
            "MAKEFILES": str(self.tmp / "bad.mk"),
            "MAKEFLAGS": "--no-builtin-rules",
            "CFLAGS": "-inject",
            "PYTHONPATH": str(self.tmp / "bad-pythonpath"),
            "HOME": str(self.tmp / "bad-home"),
            "TMPDIR": str(self.tmp / "bad-tmp"),
            "XDG_CACHE_HOME": str(self.tmp / "bad-cache"),
        }
        with patch.dict(os.environ, hostile):
            git_env = oracle.controlled_environment()
            build_env = oracle.build_environment(root, toolchain=self.toolchain)
        self.assertEqual(git_env["PATH"], oracle.CONTROLLED_TOOL_PATH)
        for key in hostile:
            if key != "PATH":
                self.assertNotIn(key, git_env)
            if key in ("ZIG", "PYTHON"):
                self.assertNotEqual(build_env[key], hostile[key])
            elif key not in ("HOME", "TMPDIR", "PATH"):
                self.assertNotIn(key, build_env)
        self.assertEqual(git_env["PATH"], oracle.CONTROLLED_TOOL_PATH)
        self.assertNotIn("/opt/homebrew/bin", git_env["PATH"].split(":"))
        self.assertNotIn("/opt/homebrew/bin", build_env["PATH"].split(":"))
        self.assertEqual(build_env["PATH"].split(":")[0], str(self.toolchain["bin"]))
        self.assertEqual(build_env["PATH"].split(":")[1:], oracle.CONTROLLED_TOOL_PATH.split(":"))
        self.assertEqual(build_env["ZIG"], str(self.toolchain["zig"]))
        self.assertEqual(build_env["PYTHON"], str(self.toolchain["python"]))
        self.assertTrue(build_env["HOME"].startswith(str(root.resolve())))
        self.assertTrue(build_env["TMPDIR"].startswith(str(root.resolve())))
        self.assertTrue(build_env["ZIG_LOCAL_CACHE_DIR"].startswith(str(root.resolve())))
        self.assertEqual(build_env["PYTHONNOUSERSITE"], "1")

    def test_private_pinned_zig_wins_and_homebrew_zig_is_not_on_path(self):
        root = self.tmp / "pinned-zig-build-root"
        root.mkdir()
        oracle.build_environment(root, toolchain=self.toolchain)
        compiler = self.tmp / "pinned-compiler"
        compiler.mkdir()
        (compiler / "lib").mkdir()
        self.write_fake_pinned_zig(compiler / "zig")
        host_zig = self.tmp / "homebrew-zig"
        host_zig.mkdir()
        host_zig.joinpath("zig").write_text("#!/bin/sh\necho 0.17.1-homebrew\n", encoding="utf-8")
        host_zig.joinpath("zig").chmod(0o755)
        state = root / oracle.PRIVATE_STATE_NAME
        with patch.dict(os.environ, {"PATH": str(host_zig) + ":/opt/homebrew/bin"}):
            with patch.object(
                oracle, "_compile_python_launcher", return_value=Path("/usr/bin/python3"),
            ):
                toolchain = oracle._prepare_tool_boundary(
                    state,
                    oracle.controlled_environment(),
                    zig_preparer=self.fake_pinned_zig_preparer(compiler),
                )
            for name in ("python", "python3"):
                placeholder = state / "bin" / name
                placeholder.write_text("#!/bin/sh\nexec /usr/bin/python3 \"$@\"\n", encoding="utf-8")
                placeholder.chmod(0o755)
            env = oracle.build_environment(root, toolchain=toolchain)
        self.assertNotIn(str(host_zig), env["PATH"].split(":"))
        self.assertNotIn("/opt/homebrew/bin", env["PATH"].split(":"))
        self.assertEqual(shutil.which("zig", path=env["PATH"]), str(env["ZIG"]))
        self.assertIn(str((compiler / "zig").resolve()), Path(env["ZIG"]).read_text(encoding="utf-8"))
        result = subprocess.run(
            ["zig", "version"], env=env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "0.17.0-pinned-fixture")

    def test_missing_or_corrupt_pinned_zig_fails_closed_with_operator_remedy(self):
        for detail in ("missing pinned archive", "archive checksum mismatch"):
            with self.subTest(detail=detail):
                def fail_prepare(_cache):
                    raise ValueError(detail)
                with patch.dict(os.environ, {"PATH": "/opt/homebrew/bin"}):
                    with self.assertRaises(oracle.OracleBlocked) as caught:
                        oracle._prepare_pinned_zig(
                            cache=self.tmp / "zig-cache", sdk_prepare=fail_prepare)
                message = str(caught.exception)
                self.assertIn("blocked-prereq", message)
                self.assertIn("object-integrity", message)
                self.assertIn(detail, message)
                self.assertIn("outside the gate", message)
                self.assertIn("python3 tools/zig/sdk.py fetch --cache", message)
                self.assertNotIn("falling back", message)

    @unittest.skipUnless(sys.platform == "darwin", "macOS base-Python framework boundary")
    def test_python_launcher_startup_closure_survives_recursive_sys_executable(self):
        state = self.tmp / "python-boundary-state"
        state.mkdir()
        python = oracle._compile_python_launcher(
            state, oracle.controlled_environment())
        inner = (
            "import importlib.util,json,sys;"
            "print(json.dumps({"
            "'executable':sys.executable,"
            "'dont_write_bytecode':bool(sys.flags.dont_write_bytecode),"
            "'no_user_site':bool(sys.flags.no_user_site),"
            "'no_site':bool(sys.flags.no_site),"
            "'ignore_environment':bool(sys.flags.ignore_environment),"
            "'sitecustomize':importlib.util.find_spec('sitecustomize') is not None,"
            "'path':list(sys.path)}))"
        )
        outer = (
            "import subprocess,sys;"
            "print(subprocess.check_output([sys.executable,'-c',%r],text=True),end='')"
            % inner
        )
        hostile = oracle.controlled_environment()
        hostile.update({
            "PYTHONPATH": str(self.tmp / "injected-site"),
            "PYTHONHOME": "/opt/homebrew",
            "PYTHONNOUSERSITE": "0",
            "PYTHONDONTWRITEBYTECODE": "0",
        })
        result = subprocess.run(
            [str(python), "-c", outer],
            env=hostile,
            text=True,
            capture_output=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout.strip())
        self.assertEqual(Path(data["executable"]).resolve(), python.resolve())
        self.assertTrue(data["dont_write_bytecode"])
        self.assertTrue(data["no_user_site"])
        self.assertTrue(data["no_site"])
        self.assertTrue(data["ignore_environment"])
        self.assertFalse(data["sitecustomize"])
        self.assertFalse(any("site-packages" in part for part in data["path"]))
        script = self.tmp / "startup-probe.py"
        script.write_text(inner + "\n", encoding="utf-8")
        scripted = subprocess.run(
            [str(python), str(script)],
            env=hostile,
            text=True,
            capture_output=True,
        )
        self.assertEqual(scripted.returncode, 0, scripted.stderr)
        script_data = json.loads(scripted.stdout.strip())
        self.assertTrue(script_data["no_site"])
        self.assertTrue(script_data["no_user_site"])
        self.assertTrue(script_data["ignore_environment"])
        self.assertFalse(script_data["sitecustomize"])
        self.assertFalse(any("site-packages" in part for part in script_data["path"]))
        alias = python.with_name("python")
        direct = subprocess.run(
            [str(alias), "-c", "import sys; print(sys.flags.no_site)"],
            env=hostile,
            text=True,
            capture_output=True,
        )
        self.assertEqual(direct.returncode, 0, direct.stderr)
        self.assertEqual(direct.stdout.strip(), "1")
        reused = oracle._compile_python_launcher(
            state, oracle.controlled_environment())
        self.assertEqual(reused, python)

    @unittest.skipUnless(sys.platform == "darwin", "macOS base-Python framework boundary")
    def test_python_launcher_private_state_collision_is_oracle_blocked(self):
        state = self.tmp / "python-collision-state"
        state.mkdir()
        python = oracle._compile_python_launcher(
            state, oracle.controlled_environment())
        python.with_name("python").unlink()
        python.with_name("python").symlink_to("/usr/bin/python3")
        with self.assertRaises(oracle.OracleBlocked) as caught:
            oracle._compile_python_launcher(
                state, oracle.controlled_environment())
        self.assertIn("private-state", str(caught.exception))
        self.assertIn("collision", str(caught.exception))

    @unittest.skipUnless(sys.platform == "darwin", "macOS base-Python framework boundary")
    def test_python_launcher_reuse_rejects_chmod_corruption_and_behavioral_mimic(self):
        for case in ("chmod", "corrupt", "mimic"):
            with self.subTest(case=case):
                state = self.tmp / ("python-integrity-state-" + case)
                state.mkdir()
                python = oracle._compile_python_launcher(
                    state, oracle.controlled_environment())
                if case == "chmod":
                    python.chmod(0o644)
                elif case == "corrupt":
                    python.write_bytes(b"corrupt launcher\n")
                else:
                    probe_output = json.dumps({
                        "executable": str(python),
                        "dont_write_bytecode": True,
                        "no_user_site": True,
                        "no_site": True,
                        "ignore_environment": True,
                        "sitecustomize": False,
                        "path": [],
                    })
                    python.write_text(
                        "#!/bin/sh\nprintf '%s\\n' '" + probe_output + "'\n",
                        encoding="utf-8",
                    )
                    python.chmod(0o755)
                with self.assertRaises(oracle.OracleBlocked) as caught:
                    oracle._compile_python_launcher(
                        state, oracle.controlled_environment())
                message = str(caught.exception)
                self.assertIn("private-state", message)
                self.assertIn("collision", message)
                if case == "chmod":
                    self.assertIn("executable bit", message)
                else:
                    self.assertIn("launcher bytes differ", message)

    @unittest.skipUnless(sys.platform == "darwin", "macOS base-Python framework boundary")
    def test_later_build_environment_rejects_rewritten_python_alias(self):
        root = self.tmp / "alias-rewrite-root"
        root.mkdir()
        compiler = self.tmp / "alias-rewrite-compiler"
        compiler.mkdir()
        (compiler / "lib").mkdir()
        self.write_fake_pinned_zig(compiler / "zig")
        with patch.object(
            oracle, "_prepare_pinned_zig", new=self.fake_pinned_zig_preparer(compiler),
        ):
            env = oracle.build_environment(root)
            python = Path(env["PYTHON"])
            alias = python.with_name("python")
            env.close()
            replacement = alias.with_name("replacement")
            replacement.write_text("#!/bin/sh\necho mimic\n", encoding="utf-8")
            replacement.chmod(0o755)
            os.replace(replacement, alias)
            with self.assertRaises(oracle.OracleBlocked) as caught:
                oracle.build_environment(root)
        message = str(caught.exception)
        self.assertIn("private-state", message)
        self.assertIn("launcher bytes differ", message)

    @unittest.skipUnless(sys.platform == "darwin", "macOS base-Python framework boundary")
    def test_pinned_build_rewriting_sys_executable_is_blocked_before_artifact(self):
        pinned = self.make_checkout()
        rewrite = (
            "from pathlib import Path; import os,sys; "
            "p=Path(sys.executable); "
            "r=p.with_name('replacement'); "
            "r.write_text('#!/bin/sh'+chr(10)+'echo mimic'+chr(10)); "
            "r.chmod(0o755); os.replace(r,p); "
            "Path('bin').mkdir(exist_ok=True); "
            "Path('bin/tool').write_text('built')"
        )
        self.write_table(pinned, build="python3 -c " + shlex.quote(rewrite))
        compiler = self.tmp / "sys-executable-compiler"
        compiler.mkdir()
        (compiler / "lib").mkdir()
        self.write_fake_pinned_zig(compiler / "zig")
        with patch.object(
            oracle, "_prepare_pinned_zig", new=self.fake_pinned_zig_preparer(compiler),
        ):
            try:
                resolved = oracle.resolve(
                    self.oracle_name,
                    repo_root=self.repo_root,
                    environ={},
                    pins_path=self.table,
                )
            except oracle.OracleBlocked as exc:
                message = str(exc)
            else:
                self.addCleanup(resolved.close)
                self.fail("a build that replaced sys.executable was accepted")
        self.assertIn("private-state", message)
        self.assertIn("launcher bytes differ", message)

    def test_private_state_file_in_pinned_tree_is_object_integrity_blocked(self):
        self.make_checkout()
        (self.checkout / oracle.PRIVATE_STATE_NAME).write_text("foreign\n", encoding="utf-8")
        self.git(self.checkout, "add", oracle.PRIVATE_STATE_NAME)
        self.git(
            self.checkout,
            "-c", "user.name=Fixture",
            "-c", "user.email=fixture@example.invalid",
            "commit", "-qm", "private state file",
        )
        pinned = self.git(self.checkout, "rev-parse", "HEAD").stdout.strip()
        self.write_table(pinned)
        with self.assertRaises(oracle.OracleBlocked) as caught:
            self.resolve()
        message = str(caught.exception)
        self.assertIn("object integrity", message)
        self.assertIn("reserved path", message)
        self.assertIn(oracle.PRIVATE_STATE_NAME, message)

    def test_private_state_directory_in_pinned_tree_cannot_prepopulate_caches(self):
        self.make_checkout()
        private_home = self.checkout / oracle.PRIVATE_STATE_NAME / "home"
        private_home.mkdir(parents=True)
        (private_home / "poison").write_text("foreign\n", encoding="utf-8")
        self.git(self.checkout, "add", oracle.PRIVATE_STATE_NAME)
        self.git(
            self.checkout,
            "-c", "user.name=Fixture",
            "-c", "user.email=fixture@example.invalid",
            "commit", "-qm", "private state directory",
        )
        pinned = self.git(self.checkout, "rev-parse", "HEAD").stdout.strip()
        self.write_table(pinned)
        with self.assertRaises(oracle.OracleBlocked) as caught:
            self.resolve()
        message = str(caught.exception)
        self.assertIn("object integrity", message)
        self.assertIn("reserved path", message)

    def test_foreign_private_state_collision_is_oracle_blocked_not_uncaught(self):
        root = self.tmp / "foreign-state-root"
        root.mkdir()
        (root / oracle.PRIVATE_STATE_NAME).write_text("foreign\n", encoding="utf-8")
        with self.assertRaises(oracle.OracleBlocked) as caught:
            oracle.build_environment(root, toolchain=self.toolchain)
        self.assertIn("private-state", str(caught.exception))
        self.assertIn("collision", str(caught.exception))

    def test_symlinked_private_marker_and_legacy_cache_paths_are_blocked(self):
        root = self.tmp / "marker-symlink-root"
        root.mkdir()
        env = oracle.build_environment(root, toolchain=self.toolchain)
        env.close()
        state = root / oracle.PRIVATE_STATE_NAME
        marker = state / oracle.PRIVATE_STATE_MARKER
        marker_payload = marker.read_bytes()
        target = self.tmp / "foreign-marker"
        target.write_bytes(marker_payload)
        marker.unlink()
        marker.symlink_to(target)
        with self.assertRaises(oracle.OracleBlocked) as caught:
            oracle.build_environment(root, toolchain=self.toolchain)
        self.assertIn("non-symlink regular file", str(caught.exception))

        for name in ("home", "tmp", "zig-local-cache", "zig-global-cache"):
            with self.subTest(path=name):
                root = self.tmp / ("legacy-symlink-root-" + name)
                root.mkdir()
                env = oracle.build_environment(root, toolchain=self.toolchain)
                env.close()
                state = root / oracle.PRIVATE_STATE_NAME
                target = self.tmp / ("legacy-target-" + name)
                target.mkdir()
                (state / name).symlink_to(target, target_is_directory=True)
                with self.assertRaises(oracle.OracleBlocked) as caught:
                    oracle.build_environment(root, toolchain=self.toolchain)
                self.assertIn("foreign entry", str(caught.exception))

    def test_symlinked_fresh_instance_cache_is_blocked_before_reuse(self):
        for name in ("home", "tmp", "zig-local-cache", "zig-global-cache"):
            with self.subTest(path=name):
                root = self.tmp / ("instance-symlink-root-" + name)
                root.mkdir()
                env = oracle.build_environment(root, toolchain=self.toolchain)
                instance = Path(env["HOME"]).parent
                victim = instance / name
                victim.rmdir()
                target = self.tmp / ("instance-target-" + name)
                target.mkdir()
                victim.symlink_to(target, target_is_directory=True)
                with self.assertRaises(oracle.OracleBlocked) as caught:
                    oracle.build_environment(root, toolchain=self.toolchain)
                self.assertIn("non-symlink directory", str(caught.exception))
                env.close()

    def test_prepopulated_foreign_private_home_never_enters_a_fresh_environment(self):
        root = self.tmp / "prepopulated-home-root"
        root.mkdir()
        env = oracle.build_environment(root, toolchain=self.toolchain)
        env.close()
        state = root / oracle.PRIVATE_STATE_NAME
        foreign_home = state / "home"
        foreign_home.mkdir()
        (foreign_home / "poison").write_text("foreign\n", encoding="utf-8")
        with self.assertRaises(oracle.OracleBlocked) as caught:
            oracle.build_environment(root, toolchain=self.toolchain)
        self.assertIn("foreign entry", str(caught.exception))

    def test_prepopulated_foreign_run_state_instance_is_not_oracle_owned(self):
        root = self.tmp / "prepopulated-instance-root"
        root.mkdir()
        env = oracle.build_environment(root, toolchain=self.toolchain)
        env.close()
        state = root / oracle.PRIVATE_STATE_NAME
        instance = state / "instances" / ("run-" + "0" * 32)
        for name in ("home", "tmp", "zig-local-cache", "zig-global-cache"):
            (instance / name).mkdir(parents=True)
        (instance / "home" / "poison").write_text("foreign\n", encoding="utf-8")
        with self.assertRaises(oracle.OracleBlocked) as caught:
            oracle.build_environment(root, toolchain=self.toolchain)
        self.assertIn("not reaped", str(caught.exception))

    def test_zig_boundary_wording_is_lookup_honest_not_a_sandbox_overclaim(self):
        text = ORACLE_PATH.read_text(encoding="utf-8")
        flattened = " ".join(text.split())
        self.assertIn("This is a lookup boundary, not a sandbox", flattened)
        self.assertIn("deliberately invokes an absolute host tool path", flattened)
        self.assertIn("absolute host path", flattened)
        self.assertNotIn("no Homebrew or caller-selected Zig can win", flattened)

    def test_valid_resolution_private_state_is_oracle_owned_and_fresh(self):
        pinned = self.make_checkout()
        self.write_table(pinned)
        resolved = self.resolve()
        state = resolved.root / oracle.PRIVATE_STATE_NAME
        marker = json.loads((state / oracle.PRIVATE_STATE_MARKER).read_text(encoding="utf-8"))
        state_stat = os.lstat(state)
        self.assertEqual(marker["version"], 1)
        self.assertEqual(marker["root"], str(resolved.root.resolve()))
        self.assertEqual(marker["state_dev"], state_stat.st_dev)
        self.assertEqual(marker["state_ino"], state_stat.st_ino)
        self.assertEqual(
            sorted(entry.name for entry in state.iterdir()),
            sorted((oracle.PRIVATE_STATE_MARKER, "instances")),
        )
        self.assertEqual(list((state / "instances").iterdir()), [])

    def test_gitlink_is_rejected_instead_of_exported_as_an_empty_directory(self):
        pinned = self.make_checkout()
        self.write_table(pinned)
        resolved = self.resolve()
        synthetic = self.synthetic_commit((
            ("160000", "commit", pinned, "sub"),
        ))
        with self.assertRaises(oracle.OracleBlocked) as caught:
            oracle.export_revision(resolved, synthetic, self.tmp / "gitlink-export")
        self.assertIn("gitlink", str(caught.exception))
        self.assertIn("object integrity", str(caught.exception))

    def test_nul_symlink_payload_is_an_object_integrity_blocked_prereq(self):
        pinned = self.make_checkout()
        self.write_table(pinned)
        resolved = self.resolve()
        blob = subprocess.run(
            ["git", "-C", str(self.checkout), "hash-object", "-w", "--stdin"],
            input=b"abc" + bytes([0]) + b"def",
            capture_output=True,
        )
        if blob.returncode != 0:
            self.fail("git hash-object failed: " + blob.stderr.decode())
        synthetic = self.synthetic_commit((
            ("120000", "blob", blob.stdout.decode().strip(), "link"),
        ))
        with self.assertRaises(oracle.OracleBlocked) as caught:
            oracle.export_revision(resolved, synthetic, self.tmp / "nul-symlink-export")
        self.assertIn("object integrity", str(caught.exception))
        self.assertIn("embedded null", str(caught.exception))

    def test_pin_table_rejects_artifact_paths_that_are_not_normalized_relative_paths(self):
        bad_artifacts = (
            "/tmp/tool",
            "../tool",
            "bin/../tool",
            "./bin/tool",
            "bin//tool",
            "bin/",
            ".",
            "",
        )
        for artifact in bad_artifacts:
            with self.subTest(artifact=artifact):
                self.write_table("0" * 40, artifact=artifact)
                with self.assertRaises(oracle.OracleTableError):
                    oracle.load_pins(self.table)

    def test_artifact_symlink_escape_is_rejected_before_consumption(self):
        pinned = self.make_checkout()
        outside = self.tmp / "outside"
        outside.mkdir()
        (outside / "tool").write_text("foreign\n", encoding="utf-8")
        build = (
            "python3 -c \"from pathlib import Path; "
            "Path('bin').symlink_to('%s', target_is_directory=True)\""
            % outside
        )
        self.write_table(pinned, build=build)
        with self.assertRaises(oracle.OracleBlocked) as caught:
            self.resolve()
        self.assertIn("artifact escapes", str(caught.exception))

    def test_exported_symlink_escape_is_rejected_before_building(self):
        self.make_checkout()
        outside = self.tmp / "outside"
        outside.mkdir()
        (outside / "tool").write_text("foreign\n", encoding="utf-8")
        (self.checkout / "bin").symlink_to(outside, target_is_directory=True)
        self.git(self.checkout, "add", "-f", "bin")
        self.git(
            self.checkout,
            "-c", "user.name=Fixture",
            "-c", "user.email=fixture@example.invalid",
            "commit", "-qm", "artifact symlink",
        )
        pinned = self.git(self.checkout, "rev-parse", "HEAD").stdout.strip()
        self.write_table(pinned)
        with self.assertRaises(oracle.OracleBlocked) as caught:
            self.resolve()
        self.assertIn("symlink escape", str(caught.exception))

    def test_export_revision_extracts_validated_objects_without_git_metadata(self):
        pinned = self.make_checkout()
        self.write_table(pinned)
        resolved = self.resolve()
        exported = self.tmp / "history-export"
        oracle.export_revision(resolved, pinned, exported)
        self.assertEqual(
            (exported / "README").read_text(encoding="utf-8"),
            "fixture\n",
        )
        self.assertFalse((exported / ".git").exists())

    def test_export_revision_rejects_a_corrupt_object_before_extracting_it(self):
        pinned = self.make_checkout()
        self.write_table(pinned)
        resolved = self.resolve()
        blob = self.corrupt_readme_blob(b"corrupt\n")
        with self.assertRaises(oracle.OracleBlocked) as caught:
            oracle.export_revision(resolved, pinned, self.tmp / "history-export")
        self.assertIn(blob, str(caught.exception))
        self.assertIn("object integrity", str(caught.exception))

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
        # Units delegating to tools/gate/flintdlaunch.py resolve through that
        # shared helper instead of inline; the helper itself must carry the
        # pinned resolver call for the delegation to satisfy this ratchet.
        helper = (ROOT / "tools/gate/flintdlaunch.py").read_text(encoding="utf-8")
        for pin in pins.values():
            needle = 'oracle.resolve_or_exit("%s")' % pin.name
            for spec in pin.consuming_specs:
                text = spec_python_surface(spec)
                if needle in text:
                    continue
                if "flintdlaunch" in text and needle in helper:
                    continue
                self.fail(
                    "%s does not resolve %s through tools/lib/oracle.py" % (spec, pin.name)
                )

    def test_live_doom_seed_assertion_uses_run_scoped_oracle_copy(self):
        text = spec_python_surface("live-doom")
        self.assertIn('seed_probe = os.path.join(run, "doom-publisher.seed")', text)
        self.assertIn('seed = open(os.path.join(run, "doom-publisher.seed")', text)
        self.assertNotIn('os.environ.get("DOOM_ENGINE_DIR")', text)
        self.assertNotIn('os.path.abspath("../doom-engine")', text)

    def test_go_flint_rev3_compatibility_export_uses_the_oracle_boundary(self):
        text = spec_python_surface("go-flint")
        self.assertIn("oracle.export_revision_or_exit(", text)
        self.assertIn('rev3_env = oracle.build_environment(rev3_root)', text)
        self.assertIn('["zig", "build"], cwd=rev3_root, env=rev3_env', text)
        self.assertIn('rev3_env.validate_after_build()', text)
        self.assertNotIn('str(flint_server.source_root), "archive"', text)
        self.assertNotIn('["tar", "-x", "-C", rev3_root]', text)


if __name__ == "__main__":
    unittest.main()
