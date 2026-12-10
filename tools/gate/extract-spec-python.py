#!/usr/bin/env python3
"""Move inline vgate Python heredocs into length-prefixed spec archives."""

import argparse
import re
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pyarchive

SETUP_RE = re.compile(r"^(\s*)vgate_setup_python\s+<<'([A-Za-z0-9_]+)'\s*$")
ASSERT_RE = re.compile(r"^(\s*)vgate_assert\s+(\S+)\s+(python|snapshot)(.*?)\s*<<'([A-Za-z0-9_]+)'\s*$")
UNIT_SAFE = re.compile(r"[^A-Za-z0-9_.-]+")


def safe_part(text):
    return UNIT_SAFE.sub("_", text).strip("_") or "unit"


def extract_spec(path):
    path = Path(path)
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    spec_id = path.name[:-len(".spec")] if path.name.endswith(".spec") else path.stem
    archive_path = Path("tools/gate/spec-support") / f"{spec_id}.pyar"
    out = []
    units = []
    setup_count = 0
    assert_counts = {}
    extracted = 0
    i = 0
    while i < len(lines):
        line = lines[i]
        setup = SETUP_RE.match(line)
        assertion = ASSERT_RE.match(line)
        if not setup and not assertion:
            out.append(line)
            i += 1
            continue
        if setup:
            indent, delim = setup.groups()
        else:
            indent, tag, kind, middle, delim = assertion.groups()
        body_lines = []
        i += 1
        while i < len(lines) and lines[i].rstrip("\n") != delim:
            body_lines.append(lines[i])
            i += 1
        if i >= len(lines):
            raise ValueError(f"{path}: unterminated heredoc {delim!r} opened by {line.strip()!r}")
        i += 1
        body = "".join(body_lines)
        if setup:
            setup_count += 1
            unit = f"setup-{setup_count:02d}"
            replacement = f"{indent}vgate_setup_python_archive {archive_path} {unit}\n"
        else:
            key = (tag, kind)
            assert_counts[key] = assert_counts.get(key, 0) + 1
            unit = "assert-{}-{}-{:02d}".format(safe_part(tag), kind, assert_counts[key])
            if kind == "python":
                if middle.strip():
                    raise ValueError(f"{path}: python heredoc has unexpected arguments: {line.strip()!r}")
                replacement = f"{indent}vgate_assert {tag} python-archive {archive_path} {unit}\n"
            else:
                glob_text = middle.strip()
                if not glob_text:
                    raise ValueError(f"{path}: snapshot heredoc is missing its glob: {line.strip()!r}")
                try:
                    glob_words = shlex.split(glob_text)
                except ValueError as error:
                    raise ValueError(f"{path}: snapshot glob does not parse: {line.strip()!r}") from error
                if len(glob_words) != 1:
                    raise ValueError(f"{path}: snapshot heredoc glob is not exactly one shell word: {line.strip()!r}")
                replacement = f"{indent}vgate_assert {tag} snapshot-archive {glob_text} {archive_path} {unit}\n"
        units.append((unit, body))
        out.append(replacement)
        extracted += 1
    if not extracted:
        raise ValueError(f"{path}: no inline setup/python/snapshot heredocs found")
    return archive_path, "".join(out), units, extracted


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("specs", nargs="+", help="spec files to rewrite")
    parser.add_argument("--write", action="store_true", help="rewrite specs and archives in place")
    args = parser.parse_args(argv)
    total = 0
    for spec in args.specs:
        archive, rewritten, units, count = extract_spec(spec)
        total += count
        before = Path(spec).read_text(encoding="utf-8")
        after_bytes = len(rewritten.encode("utf-8"))
        archive_text = pyarchive.format_units(units)
        print(f"{spec}: {count} Python blocks -> {archive} "
              f"({len(before.encode('utf-8'))} -> {after_bytes} spec bytes)")
        if args.write:
            archive.parent.mkdir(parents=True, exist_ok=True)
            archive.write_text(archive_text, encoding="utf-8")
            Path(spec).write_text(rewritten, encoding="utf-8")
            pyarchive.check(archive)
    if not args.write:
        print(f"dry run: {total} blocks would move; pass --write to rewrite")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, pyarchive.ArchiveError) as error:
        print(f"extract-spec-python: {error}", file=sys.stderr)
        raise SystemExit(2)
