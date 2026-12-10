#!/usr/bin/env python3
"""Length-prefixed archives for Python bodies owned by vgate specs."""

import argparse
import re
import sys
from pathlib import Path

MAGIC = "# vgate-python-archive v1"
UNIT_RE = re.compile(r"^# unit ([A-Za-z0-9_.-]+) lines=([0-9]+)$")
END_RE = re.compile(r"^# end ([A-Za-z0-9_.-]+)$")


class ArchiveError(Exception):
    pass


def read_units(path):
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        raise ArchiveError(f"{path}: cannot read archive: {error}") from error
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].rstrip("\n") != MAGIC:
        raise ArchiveError(f"{path}: missing `{MAGIC}` header")
    units = {}
    order = []
    i = 1
    while i < len(lines):
        header = lines[i].rstrip("\n")
        match = UNIT_RE.match(header)
        if not match:
            raise ArchiveError(f"{path}:{i + 1}: expected unit header, got {header!r}")
        name, count_text = match.groups()
        if name in units:
            raise ArchiveError(f"{path}:{i + 1}: duplicate unit {name!r}")
        count = int(count_text)
        i += 1
        if i + count >= len(lines) + 1:
            raise ArchiveError(f"{path}:{i + 1}: unit {name!r} is truncated")
        body_lines = lines[i:i + count]
        i += count
        if i >= len(lines) or lines[i].rstrip("\n") != f"# end {name}":
            raise ArchiveError(f"{path}:{i + 1}: unit {name!r} line count does not end at its end marker")
        i += 1
        units[name] = "".join(body_lines)
        order.append(name)
    if not order:
        raise ArchiveError(f"{path}: archive has no units")
    return order, units


def format_units(units):
    out = [MAGIC + "\n"]
    for name, body in units:
        if not UNIT_RE.match("# unit " + name + " lines=0"):
            raise ArchiveError(f"unsafe unit name {name!r}")
        if body and not body.endswith("\n"):
            body += "\n"
        count = len(body.splitlines())
        out.append(f"# unit {name} lines={count}\n")
        out.append(body)
        out.append(f"# end {name}\n")
    return "".join(out)


def extract(path, unit):
    _, units = read_units(path)
    try:
        return units[unit]
    except KeyError as error:
        raise ArchiveError(f"{path}: no unit {unit!r}") from error


def check(path):
    order, units = read_units(path)
    for name in order:
        body = units[name]
        try:
            compile(body, f"{path}:{name}", "exec")
        except SyntaxError as error:
            raise ArchiveError(f"{path}:{name}: Python syntax error: {error}") from error
    return order


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("extract", "extract-shell", "check", "units"))
    parser.add_argument("path")
    parser.add_argument("unit", nargs="?")
    args = parser.parse_args(argv)
    try:
        if args.command in ("extract", "extract-shell"):
            if not args.unit:
                parser.error("extract requires a unit")
            body = extract(args.path, args.unit)
            sys.stdout.write(body)
            if args.command == "extract-shell":
                # shell command substitution cannot otherwise distinguish an
                # empty body or preserve trailing newlines; the caller strips
                # this final sentinel byte.
                sys.stdout.write("x")
        elif args.command == "check":
            check(args.path)
        else:
            print("\n".join(read_units(args.path)[0]))
    except ArchiveError as error:
        print(f"pyarchive: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
