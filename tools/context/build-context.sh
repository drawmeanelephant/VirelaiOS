#!/usr/bin/env bash
#
# build-context.sh -- generate artifacts/context.md, a bounded orientation
# snapshot for human or LLM review.
#
# The default artifact is deliberately small: it embeds only the operating
# rules and current status, then indexes the large references instead of
# concatenating them. `--full` writes artifacts/context-full.md for the rare
# archival/deep-review case that explicitly wants the old exhaustive dump.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
mkdir -p artifacts

MODE="compact"
if [ "${1:-}" = "--full" ]; then
    MODE="full"
elif [ $# -ne 0 ]; then
    echo "usage: bash tools/context/build-context.sh [--full]" >&2
    exit 2
fi

section() { printf '\n## %s\n\n' "$1"; }

fence() {
    printf '\n```\n'
    if [ -f "$1" ]; then
        cat "$1"
    else
        echo "(missing: $1)"
    fi
    printf '\n```\n'
}

file_row() {
    local path="$1" lines bytes
    if [ -f "$path" ]; then
        lines=$(wc -l < "$path" | tr -d ' ')
        bytes=$(wc -c < "$path" | tr -d ' ')
        printf '| `%s` | %s | %s |\n' "$path" "$lines" "$bytes"
    else
        printf '| `%s` | missing | — |\n' "$path"
    fi
}

write_header() {
    section "VirelaiOS project context"
    printf 'Generated: %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    printf 'Host: %s, macOS %s\n' "$(uname -m)" "$(sw_vers -productVersion 2>/dev/null || echo unknown)"
    printf 'Zig: %s\n' "$(zig version 2>/dev/null || echo 'not found')"
    printf 'Swift: %s\n' "$(swift --version 2>&1 | head -1 || echo 'not found')"
}

write_git_summary() {
    section "Git status"
    if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
        printf '\n```\n'
        git status --short --branch
        printf '\n```\n'

        section "Recent commits"
        git log --oneline -10 2>/dev/null || echo "(no commits yet)"

        section "Diff summary (stat only)"
        printf '\n```\n'
        git diff --stat || true
        git diff --cached --stat || true
        printf '\n```\n'
    else
        echo "Not a git repository."
    fi
}

write_compact() {
    local out="artifacts/context.md"
    {
        write_header
        cat <<'EOF'

This is a bounded orientation artifact, not a whole-repository dump. It embeds
only the two files every reviewer needs first (`AGENTS.md` and
`docs/status.md`). Large references are indexed by size below; open the exact
section a task needs instead of loading the file wholesale. For an explicit
archival export, run `bash tools/context/build-context.sh --full` and use the
resulting `artifacts/context-full.md` only when that much context is truly the
input required.
EOF

        write_git_summary

        section "AGENTS.md (embedded operating rules)"
        fence AGENTS.md

        section "docs/status.md (embedded current status)"
        fence docs/status.md

        section "Reference index (not embedded)"
        printf '| Path | Lines | Bytes |\n|---|---:|---:|\n'
        for f in \
            README.md \
            docs/architecture.md \
            docs/roadmap.md \
            docs/testing.md \
            docs/hardware-contract.md \
            docs/gate-inventory.md \
            docs/gate-fleet-inventory.md \
            docs/app-authoring.md \
            docs/component-registry.md \
            build.zig \
            build.zig.zon \
            justfile \
            boot/src/main.zig \
            kernel/src/main.zig \
            kernel/src/syscall.zig \
            user/src/tabwm.zig \
            host/vm-runner/Package.swift \
            host/vm-runner/Sources/VMRunner/main.swift \
            image/make-image.sh \
            tools/inspect.sh; do
            file_row "$f"
        done

        section "Local artifact index (newest names and sizes only)"
        printf '| Path | Bytes |\n|---|---:|\n'
        python3 - <<'PY'
from pathlib import Path

files = [
    p for p in Path("artifacts").iterdir()
    if p.is_file() and p.name != "context.md"
]
files.sort(key=lambda p: (p.stat().st_mtime, p.name), reverse=True)
if not files:
    print("| (none) | — |")
for p in files[:32]:
    print(f"| `{p}` | {p.stat().st_size} |")
if len(files) > 32:
    print(f"| … {len(files) - 32} older artifacts omitted | — |")
PY
    } > "$out"

    local max_bytes=$((48 * 1024)) size
    size=$(wc -c < "$out" | tr -d ' ')
    if [ "$size" -gt "$max_bytes" ]; then
        echo "context.md is ${size} bytes; compact cap is ${max_bytes}." >&2
        echo "Do not concatenate large docs/sources/logs into the orientation artifact." >&2
        exit 1
    fi
    echo "context written to $out (${size} bytes)"
}

write_full() {
    local out="artifacts/context-full.md"
    {
        write_header
        cat <<'EOF'

Exhaustive archival export. This artifact is intentionally separate from the
bounded orientation snapshot because it can exceed one megabyte and is usually
the wrong input for an agent.
EOF

        write_git_summary

        section "Git diff (unstaged, full)"
        git diff 2>/dev/null || true

        section "Git diff (staged, full)"
        git diff --cached 2>/dev/null || true

        for f in \
            README.md \
            AGENTS.md \
            build.zig \
            build.zig.zon \
            justfile \
            .zigversion \
            docs/architecture.md \
            docs/hardware-contract.md \
            docs/roadmap.md \
            docs/testing.md \
            docs/status.md \
            docs/archive/era-m0-m51.md \
            docs/decisions/0001-arm64-uefi-zig.md \
            docs/decisions/0002-kernel-handoff.md \
            docs/decisions/0003-ci-and-branch-rules.md \
            docs/decisions/0004-kernel-proper.md \
            boot/src/main.zig \
            kernel/src/main.zig \
            kernel/linker.ld \
            tools/elf2bin.py \
            host/vm-runner/Package.swift \
            host/vm-runner/Sources/VMRunner/main.swift \
            image/make-image.sh \
            tools/inspect.sh; do
            section "$f"
            fence "$f"
        done

        section "Inspection output"
        if [ -f artifacts/inspect.txt ]; then
            fence artifacts/inspect.txt
        else
            echo "(none yet -- run: zig build inspect > artifacts/inspect.txt)"
        fi

        section "Runtime logs"
        local f
        for f in artifacts/*.log; do
            [ -e "$f" ] || continue
            fence "$f"
        done
    } > "$out"

    echo "full context written to $out ($(wc -c < "$out" | tr -d ' ') bytes)"
}

case "$MODE" in
    compact) write_compact ;;
    full) write_full ;;
esac
