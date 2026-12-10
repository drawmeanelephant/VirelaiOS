#!/usr/bin/env python3
"""Retire exact duplicate units inside each vgate Python archive."""

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pyarchive

ROOT = Path(__file__).resolve().parents[2]
SPECS = ROOT / "tools/gate/specs"
SUPPORT = ROOT / "tools/gate/spec-support"


def duplicates(path):
    order, bodies = pyarchive.read_units(path)
    canonical = {}
    replacements = {}
    kept = []
    for name in order:
        body = bodies[name]
        if body in canonical:
            replacements[name] = canonical[body]
        else:
            canonical[body] = name
            kept.append((name, body))
    return replacements, kept


def rewrite_archive(path, write=False):
    replacements, kept = duplicates(path)
    if not replacements:
        return {}
    archive_rel = (Path("tools/gate/spec-support") / path.name).as_posix()
    changed_specs = []
    missing = []
    for spec in sorted(SPECS.glob("*.spec")):
        text = spec.read_text(encoding="utf-8")
        original = text
        for old, new in replacements.items():
            pattern = re.compile(
                r"(" + re.escape(archive_rel) + r"\s+)" + re.escape(old) + r"(?![A-Za-z0-9_.-])"
            )
            text = pattern.sub(r"\1" + new, text)
        if text != original:
            changed_specs.append(spec)
            if write:
                spec.write_text(text, encoding="utf-8")
    for old in replacements:
        pattern = re.compile(re.escape(archive_rel) + r"\s+" + re.escape(old) + r"(?![A-Za-z0-9_.-])")
        if not any(pattern.search(spec.read_text(encoding="utf-8")) for spec in changed_specs):
            # An unreferenced duplicate still carries no independent behavior and can
            # be dropped; a referenced one must have been rewritten above.
            referenced = False
            for spec in sorted(SPECS.glob("*.spec")):
                text = spec.read_text(encoding="utf-8") if not write else spec.read_text(encoding="utf-8")
                if pattern.search(text):
                    referenced = True
                    break
            if referenced:
                missing.append(old)
    if missing:
        raise pyarchive.ArchiveError("%s: failed to rewrite references to %s" % (path, ", ".join(missing)))
    if write:
        path.write_text(pyarchive.format_units(kept), encoding="utf-8")
        pyarchive.check(path)
    return replacements


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="rewrite archives and spec references")
    args = parser.parse_args(argv)
    total_units = 0
    total_lines = 0
    for archive in sorted(SUPPORT.glob("*.pyar")):
        replacements, _ = duplicates(archive)
        if not replacements:
            continue
        order, bodies = pyarchive.read_units(archive)
        total_units += len(replacements)
        total_lines += sum(len(bodies[name].splitlines()) for name in replacements)
        print("%s: %d duplicate units -> canonical units" % (archive, len(replacements)))
        rewrite_archive(archive, write=args.write)
    print("%s: %d duplicate units, %d lines" % (
        "written" if args.write else "dry run", total_units, total_lines))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except pyarchive.ArchiveError as error:
        print("dedupe-pyarchive: %s" % error, file=sys.stderr)
        raise SystemExit(2)
