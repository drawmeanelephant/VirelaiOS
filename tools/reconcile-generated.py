"""Rebuild generated merge results without changing the index."""
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "docs/component-registry.md"
BASELINE = ROOT / "tools/gate/spec-lint-baseline.tsv"
SITE = "tools/render-component-site.py"
LINT = "tools/gate/spec-lint.py"


def git(*args):
    return subprocess.check_output(["git", *args])


def changed(*args):
    return {ROOT / os.fsdecode(p) for p in git("diff", "--name-only", "-z", *args).split(b"\0") if p}


def refresh(conflicted):
    # Never use the marker-filled working copy, or combine parent allowances.
    name = BASELINE.relative_to(ROOT)
    with TemporaryDirectory() as tmp:
        results = []
        for stage in (2, 3) if conflicted else (0,):
            candidate = Path(tmp) / f"stage-{stage}.tsv"
            candidate.write_bytes(git("show", f":{stage}:{name}"))
            subprocess.run([sys.executable, LINT, "--baseline", candidate,
                            "--refresh-baseline"], check=True)
            results.append(candidate.read_bytes())
        if results[0] != results[-1]:
            sys.exit(f"{name}: parents disagree on reasons or admissions; review both baselines")
        return results[0]


def check_region(text, begin, end):
    before, _, rest = text.partition(begin + "\n")
    region, marker, after = rest.partition(end + "\n")
    if (not marker or text.count(begin) != 1 or text.count(end) != 1
            or (before and not before.endswith("\n")) or not region.endswith("\n")
            or re.search(r"^(?:<{7}|={7}|>{7}|\|{7})", before + after, re.M)):
        sys.exit("site/components.md: resolve handwritten conflicts and check table markers")


def current(path):
    if path.resolve() != path or path.is_symlink():
        sys.exit(f"{path}: refusing symlink")
    if not path.exists():
        return None
    if not path.is_file():
        sys.exit(f"{path}: expected a regular file")
    return path.read_bytes()


def check_target(path, old, tree):
    name = path.relative_to(ROOT)
    # AUTO_MERGE records Git's original marker text, unlike the index stages.
    entry = git("ls-tree", tree, "--", name)
    if not entry and old is None:
        return
    if (not entry.startswith(b"100644 blob ") or old is None
            or old != git("show", f"{tree}:{name}")):
        sys.exit(f"{name}: save local edits or restore the generated file first")


def replace(path, old, fresh):
    with TemporaryDirectory(dir=path.parent) as tmp:
        candidate = Path(tmp) / path.name
        candidate.write_bytes(fresh)
        if current(path) != old:
            sys.exit(f"{path}: changed during reconciliation")
        candidate.replace(path)


def main():
    os.chdir(ROOT)
    conflicts = changed("--diff-filter=U")
    tree = "AUTO_MERGE" if subprocess.run(
        ["git", "rev-parse", "--verify", "-q", "AUTO_MERGE"],
        stdout=subprocess.DEVNULL).returncode == 0 else "HEAD"
    if conflicts and tree == "HEAD":
        sys.exit("No AUTO_MERGE snapshot; resolve conflicts manually")

    page = ROOT / "site/components.md"
    sources = conflicts - {REGISTRY, BASELINE, page, ROOT / "themes/virelaios/layouts/apps.html"}
    sources -= set((ROOT / "site/apps").glob("*.md"))
    if sources:
        sys.exit(f"Resolve source conflicts first: {min(sources).relative_to(ROOT)}")

    site = SimpleNamespace(**runpy.run_path(SITE))
    expected = {REGISTRY: site.registry_text().encode()}
    check_region((current(page) or b"").decode(), site.BEGIN, site.END)
    rows = site.app_rows()
    slugs = [site.slug(row["binary"]) for row in rows]
    if len(set(slugs + ["index"])) != len(slugs) + 1:
        sys.exit("Duplicate app page slug; check registry fragments")
    pages = site.expected_files(rows)
    orphans = site.generated_pages_on_disk() - pages.keys()
    if orphans:
        sys.exit(f"Review and remove orphan page manually: {min(orphans).relative_to(ROOT)}")
    for path, text in pages.items():
        if path not in (site.SITE_PAGE, site.LAYOUT_APPS) and path.parent != site.APPS_DIR:
            sys.exit(f"Invalid app page path: {path}")
        expected[path] = text.encode()
    expected[BASELINE] = refresh(BASELINE in conflicts)

    staged = changed("--cached", "--no-renames", "--diff-filter=u", tree)
    changes = {}
    for path, fresh in expected.items():
        old = current(path)
        if old == fresh:
            continue
        if path in staged:
            sys.exit(f"{path.relative_to(ROOT)}: review staged changes first")
        check_target(path, old, tree)
        changes[path] = old

    written = []
    try:
        for path, old in changes.items():
            replace(path, old, expected[path])
            written.append(path)
        for command in (["tools/component-registry/compile.py", "--check"],
                        [SITE, "--check"], [LINT]):
            subprocess.run([sys.executable, *command], check=True)
    except BaseException:
        for path in written:
            if current(path) == expected[path]:
                if changes[path] is None:
                    path.unlink()
                else:
                    replace(path, expected[path], changes[path])
        raise
    print(f"Updated {len(written)} file(s). Review and stage generated results manually.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"reconcile-generated: {error}")
