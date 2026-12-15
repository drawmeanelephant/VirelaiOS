#!/usr/bin/env bash
#
# session.sh -- boot an INTERACTIVE, WINDOWED VirelaiOS desktop.
#
# This is the human front door the gate fleet never needed: the class-B/C
# gates boot a VM, drive it with scripts, assert serial evidence, and exit.
# A person who just wants to *use* the machine had to reconstruct the gate
# harness by hand. This script packages the missing pieces:
#
#   1. build the guest + image + the SPIKE runner (the host file channel
#      `--cvc-file` implies the custom-virtio device shape, which only the
#      SPIKE build declares) and the GO apps -- M122a (issue #2570): the
#      app loop is INCREMENTAL, driven by tools/go/ensure-guest-elf.sh's
#      source+ELF hash stamps, so a warm `just session` rebuilds only what
#      changed instead of re-running ~19 unconditional builders. A
#      toolchain doctor runs before any build and names the one command
#      that fixes a missing piece (zig, swift, the GOOS=virelai fork)
#      rather than letting it die deep in a build log or silently booting
#      the Zig-seat fallback;
#   2. seed a PERSISTENT host share (apps, APPS.TXT, wallpaper, fonts, the
#      Go seat, and the named machine tools — GOUPD/AGENTD plus the shell
#      set `help` advertises, M201b #3417) -- M34/HF6 removed the apps from
#      the disk image, so without this the shell has nothing to `exec`;
#   3. boot with the GPU window + USB keyboard/pointing devices attached
#      (`--display --input`);
#   4. arm the host-integration lanes by DEFAULT (M114c #2456, M127d #2602):
#      provision the `host-int` credential in the share's SECRETS.TXT
#      (app-bound to GOTABWM.ELF, which OWNERS.TXT names uid_system-owned)
#      and boot with `--host-clipboard --host-drop --host-notify
#      --host-outbox --sound --net-nat`. `--no-host-int` disarms the four
#      lanes (and skips the credential); `--no-sound`/`--no-net-nat` switch
#      their own feature;
#   5. let the compiled boot default apply: M59 (issue #1298) flipped `wm`
#      to the GO seat, so a boot lands in GOTABWM.ELF. The `.virelairc` in
#      the share says so and offers the two escapes -- `settings set wm
#      tabwm` for the Zig desktop, VIRELAI_SESSION_NO_TABWM=1
#      for the classic floating-window WM. When the Go seat or its starter
#      shell cannot be built, the rc falls back to `tabwm start` and says so.
#
# M115c (issue #2462): the session is a PERSISTENT machine. Everything that
# used to be thrown away per run lives in a `.virelaivm` profile bundle
# (default artifacts/session.virelaivm): the EFI variable store, the ASIF
# overlay over the read-only gate image (boot-disk writes now survive a
# relaunch), the vlfs.img data disk, the share/ directory, the machine
# identifier, and the saved-state/ dir reserved for M115d. The bundle's
# manifest also pins a stable identity the packaged session app stamps as
# its CFBundleIdentifier at a stable path, so macOS TCC sees ONE
# responsible process across sessions and sound/notify grants stick.
# User files, settings, history, and the wallpaper live in the profile's
# share/ and persist between sessions.
#
# Apple silicon + macOS 27+ only (Virtualization.framework + DiskImageKit).
# This is NOT a gate and is not run in CI.
#
# Usage:
#   bash tools/session.sh            # windowed desktop + host lanes armed
#   bash tools/session.sh --no-host-int   # windowed desktop, lanes off
#   just session
#
# Flags:
#   --no-host-int    do NOT arm --host-clipboard/--host-drop/--host-notify/
#                    --host-outbox (and skip the host-int credential
#                    provisioning)
#   --no-sound       do not attach the audio device
#   --no-net-nat     do not attach the NAT network device
#   --save-capable   ride the share on Apple's virtio-fs instead of
#                    --cvc-file so VZ save/restore does not refuse the
#                    device set (M120a): suspend/snapshot are ARMED, but
#                    the cvc-only host lanes (clipboard/drop/notify/outbox)
#                    and the app-bound credentials (host-int, os-update,
#                    agent-hmac) cannot be served on this posture.
#   --resume         boot the profile's saved-state/ (the continuation of
#                    a ctl suspend); implies --save-capable
#   --provision-only mint + seed + provision, then exit before packaging
#                    or launching (the class-B gate drives its own boots)
#   --rotate-secret NAME rotate one session-minted credential in place
#                    (vsock-ctl, os-update, agent-hmac, assist-hmac,
#                    host-int), then continue with the selected mode;
#                    SECRETS.TXT maintenance is STOPPED-MACHINE ONLY and
#                    refuses while a VM using the profile/share is live
#   --dry-run        report what a run would do — the toolchain doctor plus
#                    each Go app's fresh/stale/missing/nobuilder plan row —
#                    then exit before any build, staging, or boot
#
# M120a (issue #2558): the session always boots with --vsock --vsock-ctl
# and always carries the vsock-ctl credential, so the PWR menu's Suspend
# gets an honest verdict instead of `no_device`. The share transport is
# the M115g split made a flag: cvc-file for the app-bound lanes (the
# default), virtio-fs when save/restore must not be refused.
#
# Environment:
#   VIRELAI_SESSION_PROFILE=<path>   .virelaivm bundle (default artifacts/session.virelaivm)
#   VIRELAI_SESSION_SHARE=<dir>      share directory (default <profile>/share)
#   VIRELAI_SESSION_NO_TABWM=1       no seat autostart: the floating-window WM
#   VIRELAI_SESSION_NO_GOTABWM=1     do not build/stage the Go seat and shell
#                                    (the rc then falls back to `tabwm start`)
#   VIRELAI_SESSION_SKIP_BUILD=1     skip EVERY build step — zig, swift, the
#                                    Go app builders, and the QJS.BIN product
#                                    link — reusing the last .build output
#                                    (staged files, the runner, and
#                                    artifacts/disk.img must already exist)
#
# Controls: close the VM window, choose Quit VirelaiOS (Cmd-Q), or press
# Ctrl-C in this terminal to stop the VM. Rerun the command to relaunch.
# Guest serial output is written to
# artifacts/session-serial.log.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

HOST_INT=1
SOUND=1
NET_NAT=1
SAVE_CAPABLE=0
RESUME=0
PROVISION_ONLY=0
DRY_RUN=0
ORIENT=0
ROTATE_SECRET=""
while [ "$#" -gt 0 ]; do
    case "$1" in
        --help|-h)
            echo "just orient             Forecast a cold launch without changing the share."
            echo "just session            Build and launch the desktop."
            echo "just session --dry-run  Show the build plan and toolchain checks."
            echo "Options: --save-capable --resume --no-host-int --no-sound --no-net-nat --provision-only --rotate-secret NAME"
            exit 0 ;;
        --orient) ORIENT=1 ;;
        --no-host-int)    HOST_INT=0 ;;
        --no-sound)       SOUND=0 ;;
        --no-net-nat)     NET_NAT=0 ;;
        --save-capable)   SAVE_CAPABLE=1 ;;
        --resume)         RESUME=1; SAVE_CAPABLE=1 ;;
        --provision-only) PROVISION_ONLY=1 ;;
        --dry-run)        DRY_RUN=1 ;;
        --rotate-secret)
            [ "$#" -ge 2 ] || { echo "session: --rotate-secret needs a credential name" >&2; exit 2; }
            ROTATE_SECRET="$2"
            shift
            ;;
        *) echo "session: unknown argument '$1' (supported: --no-host-int --no-sound --no-net-nat --save-capable --resume --provision-only --dry-run --rotate-secret NAME)" >&2; exit 2 ;;
    esac
    shift
done
if [ -n "$ROTATE_SECRET" ]; then
    case "$ROTATE_SECRET" in
        vsock-ctl|os-update|agent-hmac|assist-hmac|host-int) ;;
        *) echo "session: --rotate-secret only rotates the credentials this script mints (vsock-ctl, os-update, agent-hmac, assist-hmac, host-int); refused '$ROTATE_SECRET'" >&2; exit 2 ;;
    esac
fi

PROFILE="${VIRELAI_SESSION_PROFILE:-$ROOT/artifacts/session.virelaivm}"
SHARE="${VIRELAI_SESSION_SHARE:-$PROFILE/share}"
SERIAL_LOG="$ROOT/artifacts/session-serial.log"
RUNNER="host/vm-runner/.build/release/VMRunner"
ENSURE="$ROOT/tools/go/ensure-guest-elf.sh"
SKIP_BUILD=0
if [ "${VIRELAI_SESSION_SKIP_BUILD:-0}" = "1" ]; then SKIP_BUILD=1; fi

# --- 0. the Go app rebuild plan + toolchain doctor (M122a #2570) -------------
# NAME is the existing manifest executable field, not a new schema. The seat
# and first-boot shell are the only non-catalog prerequisites; the M120a
# persistence tools (GOUPD/AGENTD — the credentials below bind to them) are
# not manifest apps and stage even under VIRELAI_SESSION_NO_GOTABWM=1, which
# disables the SEAT, not the machine's own wiring.
#
# M201b (#3417): the shell set joins the machine tools. GOSH's `help`
# catalog advertises GOPING/GOFETCH/GONETSTAT/GODNS/GOTRACEROUTE/GOTGIT and
# the fleet audit's "stage as named tool" rows (issue #3397) add
# GOSSH/GOSSHD/GOHTTPD — staged tools like GOUPD/AGENTD, not catalog rows.
# They stage on every session share because `exec NAME.ELF` resolves out
# of the share whatever seat or shell is running.
SESSION_MACHINE_TOOLS="GOUPD.ELF AGENTD.ELF GOPING.ELF GOFETCH.ELF GONETSTAT.ELF GODNS.ELF GOTRACEROUTE.ELF GOTGIT.ELF GOSSH.ELF GOSSHD.ELF GOHTTPD.ELF"

session_go_apps() {
    python3 - "$ROOT/image/apps.txt" "${VIRELAI_SESSION_NO_GOTABWM:-0}" "$SESSION_MACHINE_TOOLS" <<'PY'
import pathlib, sys
names = []
if sys.argv[2] != "1":
    names = ["GOTABWM.ELF", "GOSH.ELF"]
    for line in pathlib.Path(sys.argv[1]).read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "|" not in line:
            continue
        name = line.split("|", 1)[0].strip()
        if name.endswith(".ELF") and name not in names:
            names.append(name)
# The machine tools (argv[3]): staged on every session share, seat or not.
for tool in sys.argv[3].split():
    if tool not in names:
        names.append(tool)
# M122c (#2572): catalog rows open a window, so the pure-CLI tools left
# the manifest — but they stay staged, because `exec GOSNAP.ELF ls` /
# `exec GODIFF.ELF a b` in a shell are how they are honestly driven.
for tool in ("GOSNAP.ELF", "GODIFF.ELF"):
    if tool not in names:
        names.append(tool)
print("\n".join(names))
PY
}

go_app_builder() {  # NAME.ELF -> tools/go/build-*.sh (session-side mirror of ensure's builder_rel)
    case "$1" in
        GOFILES.ELF) echo "tools/go/build-files.sh" ;;
        GOHELP.ELF)  echo "tools/go/build-help.sh" ;;
        GOSSH.ELF)   echo "tools/go/build-ssh.sh" ;;
        GOSSHD.ELF)  echo "tools/go/build-sshd.sh" ;;
        GONETSTAT.ELF|GODNS.ELF|GOTRACEROUTE.ELF)
                     echo "tools/go/build-netdiag.sh" ;;
        GOTGIT.ELF)  echo "tools/go/build-git.sh" ;;
        *) echo "tools/go/build-$(printf '%s\n' "${1%.ELF}" | tr '[:upper:]' '[:lower:]').sh" ;;
    esac
}

GO_APPS="$(session_go_apps)"
# One ensure-guest-elf pass: "APP fresh|stale|missing|nobuilder builder" per
# line. A missing ensure-guest-elf degenerates to build-everything, the
# pre-M122a behaviour.
if [ -f "$ENSURE" ]; then
    APP_PLAN="$(bash "$ENSURE" plan $GO_APPS)"
else
    APP_PLAN=""
    echo "session: WARNING — $ENSURE is missing; freshness checks are off (every app rebuilds)" >&2
fi
app_status() {  # NAME.ELF -> fresh|stale|missing|nobuilder|unknown (plan rows key on the base name)
    printf '%s\n' "$APP_PLAN" | awk -v app="${1%.ELF}" '$1 == app { print $2; found=1; exit } END { if (!found) print "unknown" }'
}

doctor_fix=""
doctor() {
if [ "$SKIP_BUILD" = "1" ]; then
    echo "session: doctor: skipped — VIRELAI_SESSION_SKIP_BUILD=1 reuses the last build"
else
    if command -v zig >/dev/null 2>&1; then
        echo "session: doctor: zig ok"
    else
        echo "session: doctor: zig MISSING — the guest build needs it (fix: brew install zig)"
        doctor_fix="brew install zig"
    fi
    if command -v swift >/dev/null 2>&1; then
        echo "session: doctor: swift ok"
    else
        echo "session: doctor: swift MISSING — the SPIKE VMRunner needs it (fix: install the Xcode Command Line Tools: xcode-select --install)"
        doctor_fix="${doctor_fix:-xcode-select --install}"
    fi
    # The GOOS=virelai fork matters only when a staged app must (re)build —
    # a warm cache needs no Go toolchain at all. That is the point of the
    # incremental build: do not demand a toolchain the run will not invoke.
    need_build=0
    for app in $GO_APPS; do
        case "$(app_status "$app")" in
            stale|missing|unknown) need_build=$((need_build + 1)) ;;
        esac
    done
    FORK_DIR="${GO_FORK_DIR:-$(dirname "$ROOT")/go-virelai}"
    if [ "$need_build" -eq 0 ]; then
        echo "session: doctor: go-fork not needed — every staged app is fresh"
    elif grep -q '"virelai"' "$FORK_DIR/src/internal/syslist/syslist.go" 2>/dev/null; then
        if [ -x "$FORK_DIR/bin/go" ]; then
            echo "session: doctor: go-fork ok ($FORK_DIR)"
        else
            echo "session: doctor: go-fork PATCHED BUT UNBUILT — $FORK_DIR/bin/go is missing and $need_build app(s) need a build"
            echo "session: doctor:   fix: just go-toolchain"
            doctor_fix="${doctor_fix:-just go-toolchain}"
        fi
    else
        echo "session: doctor: go-fork MISSING/UNPATCHED at $FORK_DIR — $need_build app(s) need a build"
        echo "session: doctor:   fix: bash tools/go/apply.sh && just go-toolchain"
        doctor_fix="${doctor_fix:-bash tools/go/apply.sh && just go-toolchain}"
    fi
    # mkfs.vlfs is the host-built data-disk formatter (M120a); it needs the
    # stock host `go`, not the fork. Missing stays a warning — the session
    # still boots, /disk just will not mount this run.
    if [ -x "$ROOT/.build/go/mkfs.vlfs" ]; then
        echo "session: doctor: mkfs.vlfs ok"
    elif command -v go >/dev/null 2>&1; then
        echo "session: doctor: mkfs.vlfs builds on demand via tools/go/vlfs/build.sh (host go ok)"
    else
        echo "session: doctor: mkfs.vlfs MISSING and no host go to build it (fix: brew install go) — vlfs.img stays unformatted"
    fi
fi

}

# Only a missing startup file gets a launcher-selected manager.
new_rc_mode() {
    if [ "${VIRELAI_SESSION_NO_TABWM:-0}" = 1 ]; then
        echo wnd
    elif [ "$1" = 1 ]; then
        echo default
    else
        echo tabwm
    fi
}

migrates_share() {
    [ -z "${VIRELAI_SESSION_SHARE:-}" ] && [ -d "$ROOT/artifacts/session-share" ] &&
        [ -z "$(ls -A "$SHARE" 2>/dev/null)" ]
}

planned_app() {
    local app="$1"
    [ -s "$SHARE/$app" ] && return 0
    grep -Fxq "$app" <<< "$GO_APPS" || return 1
    if [ "$SKIP_BUILD" = 1 ]; then [ -s "$ROOT/.build/go/$app" ]; return; fi
    [ "$(app_status "$app")" != nobuilder ]
}

if [ "$ORIENT" = 1 ]; then
    doctor >/dev/null
    printf 'Cold launch forecast\nProfile: %s\nShare: %s\n' "$PROFILE" "$SHARE"
    if migrates_share; then
        SHARE="$ROOT/artifacts/session-share"
        echo "Startup files will migrate from $SHARE."
    fi
    if [ "$SKIP_BUILD" = 1 ] && { [ ! -x "$RUNNER" ] || [ ! -f "$ROOT/artifacts/disk.img" ]; }; then
        doctor_fix="unset VIRELAI_SESSION_SKIP_BUILD && just session"
    fi
    if ! command -v go >/dev/null; then
        echo "Manager and workspace unknown: host Go is needed to read settings."
        echo "Next: brew install go"
        exit 0
    fi
    seat=missing; terminal=missing; staged=0
    planned_app GOTABWM.ELF && seat=available
    planned_app GOTERM.ELF && terminal=available
    if [ "${VIRELAI_SESSION_NO_GOTABWM:-0}" != 1 ] && [ "$seat" = available ] && planned_app GOSH.ELF; then
        staged=1
    fi
    go -C user/go run "$ROOT/tools/go/orient.go" "$ROOT" "$SHARE" "$(new_rc_mode "$staged")" "$seat" "$terminal"
    if [ -n "$doctor_fix" ]; then echo "Launch blocked. Next: $doctor_fix"
    else echo "Next: just session"; fi
    exit 0
fi
doctor

if [ "$DRY_RUN" = "1" ]; then
    echo "session: --dry-run — nothing is built, staged, provisioned, or booted"
    if [ "$SKIP_BUILD" = "1" ]; then
        echo "session:   build step: skipped (VIRELAI_SESSION_SKIP_BUILD=1)"
    else
        echo "session:   build step: zig build; zig build image; swift build (SPIKE VMRunner) would run"
    fi
    echo "session:   Go apps (ensure-guest-elf plan):"
    plan_fresh=0; plan_rebuild=0; plan_nobuilder=0
    for app in $GO_APPS; do
        status="$(app_status "$app")"
        case "$status" in
            fresh)
                if [ "$SKIP_BUILD" != "1" ] && { [ ! -f "$SHARE/$app" ] || ! cmp -s "$ROOT/.build/go/$app" "$SHARE/$app"; }; then
                    printf 'session:     %-14s fresh — up-to-date build, would restage into the share\n' "$app"
                else
                    printf 'session:     %-14s fresh — skip\n' "$app"
                fi
                plan_fresh=$((plan_fresh + 1)) ;;
            nobuilder)
                printf 'session:     %-14s no builder (%s) — stays unavailable\n' "$app" "$(go_app_builder "$app")"
                plan_nobuilder=$((plan_nobuilder + 1)) ;;
            *)
                if [ "$SKIP_BUILD" = "1" ]; then
                    printf 'session:     %-14s %s — build skipped (VIRELAI_SESSION_SKIP_BUILD=1)\n' "$app" "$status"
                else
                    printf 'session:     %-14s %s — would rebuild via %s\n' "$app" "$status" "$(go_app_builder "$app")"
                fi
                plan_rebuild=$((plan_rebuild + 1)) ;;
        esac
    done
    qjs_status="nobuilder"
    if [ -f "$ROOT/tools/js-client/build.py" ]; then
        qjs_status="$(python3 "$ROOT/tools/js-client/build.py" stale --output "$ROOT/.build/js-client/QJS.BIN" 2>/dev/null | awk '{print $NF}')"
    fi
    printf 'session:     %-14s %s\n' "QJS.BIN" "${qjs_status:-unknown}"
    printf 'session:   plan: %d fresh, %d would rebuild, %d without a builder\n' "$plan_fresh" "$plan_rebuild" "$plan_nobuilder"
    exit 0
fi

if [ -n "$doctor_fix" ]; then
    echo "session: ERROR — the toolchain doctor found a MISSING piece (above). Fix it and rerun; nothing was built or booted." >&2
    echo "session:   to reuse the previous build's output instead: VIRELAI_SESSION_SKIP_BUILD=1 just session" >&2
    exit 1
fi

# --- 1. build ---------------------------------------------------------------
if [ "$SKIP_BUILD" != "1" ]; then
    echo "session: building guest + image (zig build, zig build image)"
    zig build
    zig build image
    echo "session: building the SPIKE VMRunner (host file channel needs the custom-virtio shape)"
    swift build --package-path host/vm-runner --configuration release -Xswiftc -DSPIKE
    codesign --force --sign - --entitlements host/vm-runner/entitlements.plist "$RUNNER"
fi

[ -x "$RUNNER" ] || { echo "session: ERROR — $RUNNER is missing; run 'just session' without VIRELAI_SESSION_SKIP_BUILD=1 (or build it with 'swift build --package-path host/vm-runner --configuration release -Xswiftc -DSPIKE')"; exit 1; }
[ -f "$ROOT/artifacts/disk.img" ] || { echo "session: ERROR — artifacts/disk.img is missing; create it with 'zig build image'"; exit 1; }

# --- 1b. mint/validate the profile bundle BEFORE seeding --------------------
# --profile-init exits after create-or-load: an absent path is minted, an
# existing bundle is validated, and a corrupt manifest refuses by name here
# rather than mid-boot.
"$RUNNER" --profile "$PROFILE" --profile-init
# Pin the boot base image absolutely so the bundle boots from any cwd.
python3 - "$PROFILE/config.json" "$ROOT/artifacts/disk.img" <<'PY'
import json, os, sys, tempfile
cfg_path, base = sys.argv[1], os.path.abspath(sys.argv[2])
with open(cfg_path) as f:
    cfg = json.load(f)
if cfg.get("baseImage") != base:
    cfg["baseImage"] = base
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(cfg_path))
    with os.fdopen(fd, "w") as f:
        json.dump(cfg, f, indent=2, sort_keys=True)
        f.write("\n")
    os.replace(tmp, cfg_path)
PY
# One-time migration: a pre-M115c default share moves into the bundle.
if migrates_share; then
    echo "session: migrating artifacts/session-share into $SHARE"
    cp -R "$ROOT/artifacts/session-share/." "$SHARE/"
fi

# --- 1c. format the profile's vlfs.img data disk (M120a #2558) ----------
# Create the persistent share before the formatter probe as well: a profile-
# external VIRELAI_SESSION_SHARE is legitimate, and every later provisioning
# step already treats the directory as existing. mkdir is idempotent.
mkdir -p "$SHARE"
# A fresh bundle has no vlfs.img at all (the mint only creates dirs), so
# the guest's /disk mount refuses not_vlfs and nothing persists. Format it
# once with the same mkfs.vlfs the VLFS gates drive. The --check probe is
# the gate: an absent/unformatted image is minted, a clean volume (even
# one with an unreplayed journal — informational, rc 0) is kept, and a
# structurally CORRUPT volume is warned about but NEVER reformatted —
# silently rewriting it would destroy data.
MKFS="$ROOT/.build/go/mkfs.vlfs"
if [ ! -x "$MKFS" ] && [ -f "$ROOT/tools/go/vlfs/build.sh" ]; then
    bash "$ROOT/tools/go/vlfs/build.sh" || true
fi
VLFS_IMG="$PROFILE/vlfs.img"
if [ -x "$MKFS" ]; then
    vlfs_check="$("$MKFS" --check "$VLFS_IMG" 2>&1)" || true
    if [ ! -f "$VLFS_IMG" ] || printf '%s' "$vlfs_check" | grep -q 'not_vlfs'; then
        "$MKFS" "$VLFS_IMG" && echo "session: formatted $VLFS_IMG (VLFS data disk)"
    elif ! printf '%s' "$vlfs_check" | grep -q 'check: clean'; then
        echo "session: WARNING — $VLFS_IMG fails its VLFS check and was NOT reformatted (that would destroy data):"
        printf '%s\n' "$vlfs_check" | head -5 | sed 's/^/session:           /'
    fi
else
    echo "session: WARNING — mkfs.vlfs unavailable (no .build/go/mkfs.vlfs and tools/go/vlfs/build.sh missing or failed); the profile's data disk stays unformatted and /disk will not mount"
fi

# --- 2. seed the persistent share (idempotent; never clobbers user files) ---

# Refresh executable assets only. The bundle is not a document/settings
# backup and must never recursively overwrite the persistent share.
if [ -d "$ROOT/zig-out/bin" ]; then
    for src in "$ROOT"/zig-out/bin/*.BIN "$ROOT"/zig-out/bin/*.ELF "$ROOT"/zig-out/bin/*.SO; do
        [ -f "$src" ] || continue
        cp "$src" "$SHARE/"
    done
fi
# Freshly generated ELF fixtures (static + the M30/M31 dynamic set) so the
# dynamic apps resolve even when the last image build predates them.
if [ -f "$ROOT/tools/mkhello-elf.py" ]; then
    python3 "$ROOT/tools/mkhello-elf.py" "$SHARE/HELLO.ELF" 2>/dev/null || true
    python3 "$ROOT/tools/mkhello-elf.py" --crash "$SHARE/CRASH.ELF" 2>/dev/null || true
fi
if [ -f "$ROOT/tools/mkdyn-elf.py" ]; then
    python3 "$ROOT/tools/mkdyn-elf.py" "$SHARE" 2>/dev/null || true
fi
# Desktop manifest + wallpaper (the guest reads /host/APPS.TXT and /host/WALLPAPER.QOI).
[ -f "$ROOT/image/apps.txt" ] && cp "$ROOT/image/apps.txt" "$SHARE/APPS.TXT"
[ -f "$ROOT/image/WALLPAPER.QOI" ] && cp "$ROOT/image/WALLPAPER.QOI" "$SHARE/WALLPAPER.QOI"
# Launcher emblem (#2054): the mascot QOI fixture, read at /host/SEXIBURGER.QOI.
[ -f "$ROOT/user/src/lib/fixtures/qoi/mascot_64x64.qoi" ] && cp "$ROOT/user/src/lib/fixtures/qoi/mascot_64x64.qoi" "$SHARE/SEXIBURGER.QOI"
# M203 (#3338) staged art: the vendored design masters (#3783,
# design/art/virelai/) adopted to QOI, read at /host/ART/<NAME>.QOI.
# Repo files already carry the 8.3 names (image/art/ART.TXT is the manifest);
# the copy only case-folds — no rename at the seam.
if [ -d "$ROOT/image/art" ]; then
    mkdir -p "$SHARE/ART"
    for src in "$ROOT"/image/art/*/*.qoi; do
        [ -f "$src" ] || continue
        cp "$src" "$SHARE/ART/$(basename "$src" | tr 'a-z' 'A-Z')"
    done
fi
# TrueType fonts (Inter Regular/Bold/Italic for UI, Fira Code for the terminal).
# Share names frozen by M69d #1531 D1.
[ -f "$ROOT/image/fonts/Inter-Regular.ttf" ] && cp "$ROOT/image/fonts/Inter-Regular.ttf" "$SHARE/INTER.TTF"
[ -f "$ROOT/image/fonts/Inter-Bold.ttf" ] && cp "$ROOT/image/fonts/Inter-Bold.ttf" "$SHARE/INTERB.TTF"
[ -f "$ROOT/image/fonts/Inter-Italic.ttf" ] && cp "$ROOT/image/fonts/Inter-Italic.ttf" "$SHARE/INTERI.TTF"
[ -f "$ROOT/image/fonts/Inter-BoldItalic.ttf" ] && cp "$ROOT/image/fonts/Inter-BoldItalic.ttf" "$SHARE/INTERBI.TTF"
[ -f "$ROOT/image/fonts/FiraCode-Regular.ttf" ] && cp "$ROOT/image/fonts/FiraCode-Regular.ttf" "$SHARE/FIRACODE.TTF"
# M86d: the appkit dialog's tinted chrome glyphs share this companion face.
[ -f "$ROOT/image/fonts/VirelaiChrome-Regular.ttf" ] && cp "$ROOT/image/fonts/VirelaiChrome-Regular.ttf" "$SHARE/CHROME.TTF"
# M99l (#2189): the font registry manifest. Go consumers read /host/FONTS.TXT;
# the frozen Zig engine ignores it (ADR 0034).
[ -f "$ROOT/image/fonts/fonts.txt" ] && cp "$ROOT/image/fonts/fonts.txt" "$SHARE/FONTS.TXT"
# M99m (#2190) coverage faces: the serif role primary and the CJK cascade tail.
[ -f "$ROOT/image/fonts/NotoSerif-Regular.ttf" ] && cp "$ROOT/image/fonts/NotoSerif-Regular.ttf" "$SHARE/NOTOSERF.TTF"
[ -f "$ROOT/image/fonts/NotoSansJP-Regular.ttf" ] && cp "$ROOT/image/fonts/NotoSansJP-Regular.ttf" "$SHARE/NOTOCJK.TTF"
# M178a (#3144): the Hebrew face for the bidi arc.
[ -f "$ROOT/image/fonts/NotoSansHebrew-Regular.ttf" ] && cp "$ROOT/image/fonts/NotoSansHebrew-Regular.ttf" "$SHARE/NOTOHEB.TTF"
# M186b (#3179): the Arabic face for the presentation-form shaper.
[ -f "$ROOT/image/fonts/NotoNaskhArabic-Regular.ttf" ] && cp "$ROOT/image/fonts/NotoNaskhArabic-Regular.ttf" "$SHARE/NOTOARAB.TTF"

# stage_go_app <NAME.ELF> — the M122a incremental build step. The plan above
# already knows each app's freshness: a `fresh` ELF is never rebuilt and a
# share copy identical to .build/go is never rewritten, so a warm run stages
# nothing. `stale`/`missing` go through ensure-guest-elf, which rebuilds,
# stamps, and re-checks (a builder that writes the wrong bytes still fails
# closed). A failed builder never copies a stale output or reports success;
# a binary already on a persistent share remains user-owned — exec still
# validates that image and reports a real load failure.
stage_go_app() {
    local app="$1" script status out
    script="$ROOT/$(go_app_builder "$app")"
    if [ "$SKIP_BUILD" = "1" ]; then
        # The skip flag covers the Go builders too: reuse the last .build/go
        # output verbatim — or the share's own copy when even that is gone.
        if [ -s "$ROOT/.build/go/$app" ]; then
            :
        elif [ -s "$SHARE/$app" ]; then
            echo "session: $app kept from the share (build skipped)"
            return 0
        else
            echo "session: WARNING — $app unavailable: no prior build (VIRELAI_SESSION_SKIP_BUILD=1)"
            return 0
        fi
    else
        status="$(app_status "$app")"
        if [ "$status" != "fresh" ]; then
            local var="ENSURE_GUEST_ELF_BUILD_${app%.ELF}"
            if [ ! -f "$script" ] && [ -z "${!var:-}" ]; then
                echo "session: WARNING — $app unavailable: missing builder $script"
                return 0
            fi
            echo "session: building $app — $status (bash $(go_app_builder "$app"))"
            if ! out="$(bash "$ENSURE" ensure "${app%.ELF}" 2>&1)"; then
                # The builder exiting nonzero keeps ensure's own "cannot
                # stamp" from firing; an exit-0 builder with no output dies
                # at the stamp step instead. Name which happened.
                case "$out" in
                    *"ensure-guest-elf: cannot stamp"*) reason="builder produced no binary" ;;
                    *) reason="builder failed" ;;
                esac
                echo "session: WARNING — $app unavailable: $reason ($script)"
                printf '%s\n' "$out" | tail -8 | sed 's/^/session:           /'
                return 0
            fi
        fi
        if [ ! -s "$ROOT/.build/go/$app" ]; then
            echo "session: WARNING — $app unavailable: builder produced no binary ($script)"
            return 0
        fi
    fi
    if [ -f "$SHARE/$app" ] && cmp -s "$ROOT/.build/go/$app" "$SHARE/$app"; then
        echo "session: $app up-to-date"
    else
        cp "$ROOT/.build/go/$app" "$SHARE/$app"
        echo "session: staged $app"
    fi
}

# The GO seat (M59, issue #1298): the compiled `wm` default is `gotabwm`, so
# a default boot looks for GOTABWM.ELF ON THE SHARE. Build it with the
# GOOS=virelai fork toolchain and stage it; if that is unavailable the
# session still opens, with an honest warning and the Zig TABWM fallback (the
# rc below says which). GOTERM.ELF owns the terminal-first view. GOSH.ELF
# remains the starter for an explicitly selected desktop-first boot.
GO_SEAT_STAGED=0
if [ "${VIRELAI_SESSION_NO_GOTABWM:-0}" != "1" ]; then
    while IFS= read -r app; do
        [ -n "$app" ] || continue
        case " $SESSION_MACHINE_TOOLS " in *" $app "*) continue ;; esac
        stage_go_app "$app"
    done <<< "$GO_APPS"
    if [ -s "$SHARE/GOTABWM.ELF" ] && [ -s "$SHARE/GOSH.ELF" ]; then
        GO_SEAT_STAGED=1
    else
        echo "session: WARNING — the Go seat or its GOSH.ELF desktop shell is unavailable."
        echo "session:           build commands: 'bash tools/go/build-gotabwm.sh' and 'bash tools/go/build-gosh.sh'."
        echo "session:           if the fork toolchain is missing, provision it with 'bash tools/go/apply.sh && just go-toolchain'."
        echo "session:           the Zig TABWM seat is the fallback when this share has no .virelairc."
    fi
    if [ "$GO_SEAT_STAGED" = "1" ] && [ ! -s "$SHARE/GOTERM.ELF" ]; then
        echo "session: WARNING — GOTERM.ELF is unavailable. The Go seat will open the desktop."
    fi
fi

# The machine tools (M120a #2558, M201b #3417): not manifest apps. GOUPD.ELF
# signs staged OS updates under the `os-update` row; AGENTD.ELF serves the
# agent channel under `agent-hmac` — a session without them carries dead
# credential rows. The rest are the help-advertised shell set the audit
# sorted into "stage as named tool" (issue #3397): the desk's `help` said
# they existed while the share never carried them. They stage outside the
# NO_GOTABWM guard: --no-gotabwm disables the SEAT, not the machine's own
# wiring, and `exec` resolves them whatever seat the boot lands in.
# Same contract as the manifest apps: warn-only, never copy a stale output.
for app in $SESSION_MACHINE_TOOLS; do
    stage_go_app "$app"
done

# --- 2c. stage QJS.BIN (M200a, issue #3352) --------------------------------
# The ADR 0039 engine joins the staged tools: not a manifest app, but on the
# share so `exec QJS.BIN /host/X.JS` works on a real desk. tools/js-client/
# build.py emits the product link at .build/js-client/QJS.BIN (+ .BIN.json
# provenance); its `stale` verdict compares the pinned input hashes so a warm
# `just session` relinks only when the engine's inputs moved. Same contract
# as the Go tools: warn-only, and never copy a stale output over share bytes
# the user owns. QLAUNCH.BIN/QBOUNDS.BIN stay gate-only fixtures.
stage_qjs() {
    local product="$ROOT/.build/js-client/QJS.BIN" status
    if [ "$SKIP_BUILD" = "1" ]; then
        if [ ! -s "$product" ]; then
            if [ -s "$SHARE/QJS.BIN" ]; then
                echo "session: QJS.BIN kept from the share (build skipped)"
            else
                echo "session: WARNING — QJS.BIN unavailable: no prior build (VIRELAI_SESSION_SKIP_BUILD=1)"
            fi
            return 0
        fi
    else
        if [ ! -f "$ROOT/tools/js-client/build.py" ]; then
            echo "session: WARNING — QJS.BIN unavailable: missing builder tools/js-client/build.py"
            return 0
        fi
        status="$(python3 "$ROOT/tools/js-client/build.py" stale --output "$product" 2>/dev/null | awk '{print $NF}')"
        if [ "$status" != "fresh" ]; then
            echo "session: building QJS.BIN — ${status:-unknown} (python3 tools/js-client/build.py build)"
            if ! python3 "$ROOT/tools/js-client/build.py" build --output "$product" > "$ROOT/.build/qjs-build.log" 2>&1; then
                echo "session: WARNING — QJS.BIN unavailable: builder failed (tools/js-client/build.py)"
                tail -8 "$ROOT/.build/qjs-build.log" 2>/dev/null | sed 's/^/session:           /'
                return 0
            fi
        fi
    fi
    if [ -f "$SHARE/QJS.BIN" ] && cmp -s "$product" "$SHARE/QJS.BIN"; then
        echo "session: QJS.BIN up-to-date"
    else
        cp "$product" "$SHARE/QJS.BIN"
        echo "session: staged QJS.BIN"
    fi
}
stage_qjs

# --- 2d. stage shipped scripts (card d / index #3334, issue #3441) ---------
# image/scripts/ is the shipped-workflow seam: every .js there lands on the
# share under SCRIPTS/ so `exec QJS.BIN /host/SCRIPTS/REPORT.JS` works on a
# real desk — the same convention GOFILES' application/javascript open and
# the help row name. Repo files carry 8.3 names; the copy only case-folds,
# like the art drop. On the default custom-virtio share the exec answers
# `qjs: Unsupported` (the .js open needs object ops that channel lacks —
# card b / #3384); a --save-capable virtio-fs session runs it.
if [ -d "$ROOT/image/scripts" ]; then
    mkdir -p "$SHARE/SCRIPTS"
    for src in "$ROOT"/image/scripts/*.js; do
        [ -f "$src" ] || continue
        cp "$src" "$SHARE/SCRIPTS/$(basename "$src" | tr 'a-z' 'A-Z')"
    done
fi

# --- 3. the session startup file (only written when absent) -----------------
RC_FILE="$SHARE/.virelairc"
if [ ! -f "$RC_FILE" ]; then
    mode="$(new_rc_mode "$GO_SEAT_STAGED")"
    if [ "$mode" = wnd ]; then
        # No seat at all: the classic floating-window WND desktop.
        printf '%s\n' \
            '# VirelaiOS session startup — edit freely. Each line runs at boot.' \
            '# "wnd start" boots the classic floating-window WM and suppresses the' \
            '# boot-default seat. Remove the line to get the Go seat instead.' \
            'wnd start' > "$RC_FILE"
    elif [ "$mode" = default ]; then
        # M59 (issue #1298): the compiled default is the GO seat, so this file
        # deliberately starts NO manager — the boot default decides. Naming a
        # seat here would override it (the rc runs before the idle autostart).
        printf '%s\n' \
            '# VirelaiOS session startup — edit freely. Each line runs at boot.' \
            '# No WM line here on purpose: the boot default starts the Go seat' \
            '# (GOTABWM.ELF, `settings set wm gotabwm`).' \
            '#   desktop first:             settings set startup_view desktop' \
            '#   older tabbed Zig desktop:  settings set wm tabwm' \
            '#   classic floating windows:  settings set wm none  +  wnd start' \
            '#   back to the Go seat:       settings set wm gotabwm' > "$RC_FILE"
    else
        # No Go seat on this machine: keep the pre-M59 behaviour rather than
        # autostarting a seat that is not there.
        printf '%s\n' \
            '# VirelaiOS session startup — edit freely. Each line runs at boot.' \
            '# GOTABWM.ELF could not be built, so this session boots the Zig' \
            '# TABWM seat: uncomment/keep the next line.' \
            'tabwm start' > "$RC_FILE"
    fi
fi

# --- 3b. the real clock seed ------------------------------------------------
# The guest has no RTC and the kernel has no time-of-day source, so record
# the host's LOCAL time-of-day as seconds since midnight. TABWM reads
# /host/.clock and advances it with its 1 Hz session tick (falling back to
# honest uptime when the file is absent). Rewritten every session so it is
# current at boot.
clock_secs=$(( 10#$(date +%H) * 3600 + 10#$(date +%M) * 60 + 10#$(date +%S) ))
printf '%s\n' "$clock_secs" > "$SHARE/.clock"

# --- 3c. the session credentials (M114c #2456, M120a #2558) -------------
# Four credentials as SECRETS.TXT rows, all idempotent: an existing row
# is KEPT (the credential persists across sessions, matching the share's
# persistence), an existing file keeps every other row, and no value is
# ever logged.
#   vsock-ctl   uid_system, app-unbound — the ctl channel's HMAC key; the
#               host reads the share's file directly so the row serves on
#               EITHER share transport (ADR 0056 D2).
#   os-update   the Ed25519 seed GOUPD.ELF signs staged updates with
#               (app-bound; the profile's config.updatePubkey pins the
#               public half — derived below, never minted twice).
#   agent-hmac  the agent channel key (ADR 0052 D4) — TWO same-key rows
#               since M173d (#3159): uid_agent for AGENTD.ELF, uid_user
#               for GOTOP.ELF's receipt verification (the sys_secret_get
#               uid scope, the live-hostint.spec split).
#   assist-hmac GOASSIST's receipt key (M205d #3811, ADR 0052 amendment)
#               — ONE row on a two-app allowlist, uid_user for
#               GOASSIST.ELF and GOTOP.ELF. Not the M173d two-row split:
#               the kernel store dedupes on (name,uid), so a second
#               uid-1000 row would overwrite this row's binding and
#               GOASSIST would never be served. AGENTD never holds it.
#   host-int    the M108 lanes' VHI1 HMAC key, bound to GOTABWM.ELF
#               (M114c, ADR 0051) — provisioned only under --host-int.
# Every bound row also needs its app named uid_system-owned in OWNERS.TXT
# (ADR 0024 D8). On a --save-capable boot the bound rows still exist but
# are unservable by design — OWNERS.TXT and the bound-secret path live on
# the cvc queue-5 arming point (the M115g transport split).
SECRETS_FILE="$SHARE/SECRETS.TXT"
OWNERS_FILE="$SHARE/OWNERS.TXT"
secrets_v1=1
owners_v1=1
if [ -f "$SECRETS_FILE" ] && [ "$(head -n1 "$SECRETS_FILE")" != "#v1" ]; then
    secrets_v1=0
    echo "session: WARNING — $SECRETS_FILE is not a #v1 secrets file; no session credentials were provisioned (vsock-ctl sessions will refuse no_credential)"
fi
if [ -f "$OWNERS_FILE" ] && [ "$(head -n1 "$OWNERS_FILE")" != "#v1" ]; then
    owners_v1=0
    echo "session: WARNING — $OWNERS_FILE is not a #v1 owners file; app-bound credentials may not be served"
fi

# SECRETS.TXT is stopped-machine maintenance state. Provisioning appends,
# migration cloning, rotation rewrite, and the os-update public-key pin all
# serialize on one share-keyed flock: VIRELAI_SESSION_SHARE is relocatable, so
# the share — not any one profile — is the lock identity. The lock file is
# host-side metadata only and carries no secret bytes.
SECRETS_LOCK_FILE="$SHARE/.secrets.lock"
SECRETS_LOCK_PID=""
VM_PID_FILE="$SHARE/.session-vm.pid"
RUNNER_PID=""
VM_PID_OWNER=""
# flock(2) is the correctness primitive: the lock belongs to the share, is
# released when either side of this tiny owner/watchdog pair dies, and never
# requires breaking stale lock residue. Python holds the descriptor while the
# shell performs the maintenance critical section; it exits when its owner
# shell disappears so SIGKILL cannot wedge later stopped-machine runs.
secrets_lock() {
    [ -z "$SECRETS_LOCK_PID" ] || return 0
    local ready
    ready="$(mktemp "$PROFILE/.secrets-lock-ready.XXXXXX")"
    python3 - "$SECRETS_LOCK_FILE" "$ready" "$$" <<'LOCKPY' &
import fcntl
import os
import sys
import time

path, ready, owner = sys.argv[1:4]
fd = os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
fcntl.flock(fd, fcntl.LOCK_EX)
with open(ready, "w", encoding="utf-8") as f:
    f.write("ready\n")
owner = int(owner)
parent = os.getppid()
while os.getppid() == parent:
    try:
        os.kill(owner, 0)
    except OSError:
        break
    time.sleep(0.1)
os.close(fd)
LOCKPY
    SECRETS_LOCK_PID=$!
    while [ ! -s "$ready" ]; do
        if ! kill -0 "$SECRETS_LOCK_PID" 2>/dev/null; then
            rm -f "$ready"
            SECRETS_LOCK_PID=""
            echo "session: ERROR — could not acquire the SECRETS.TXT writer lock" >&2
            return 1
        fi
        sleep 0.05
    done
    rm -f "$ready"
}
secrets_unlock() {
    [ -n "$SECRETS_LOCK_PID" ] || return 0
    kill "$SECRETS_LOCK_PID" 2>/dev/null || true
    wait "$SECRETS_LOCK_PID" 2>/dev/null || true
    SECRETS_LOCK_PID=""
}
cleanup_session_markers() {
    secrets_unlock
    if [ -n "$VM_PID_OWNER" ] && [ -f "$VM_PID_FILE" ] && \
        [ "$(cat "$VM_PID_FILE" 2>/dev/null)" = "$VM_PID_OWNER" ]; then
        rm -f "$VM_PID_FILE"
    fi
}
trap cleanup_session_markers EXIT

# A live kernel can publish SECRETS.TXT through SECRETS.TXT~ and cannot take
# this host lock. The maintenance contract is therefore stopped-machine-only;
# the launcher records its owning session pid in the share before releasing
# the writer lock, so --provision-only (which never reaches runner startup)
# still refuses before mutating the file.
scan_live_vm_pid() {
    ps axww -o pid=,args= 2>/dev/null | while read -r pid args; do
        [ -n "$args" ] || continue
        case "$args" in
            */VirelaiOS\ *|*/VMRunner\ *)
                case "$args" in
                    *"$PROFILE"*|*"$SHARE"*) printf '%s\n' "$pid"; break ;;
                esac
                ;;
        esac
    done
}

refuse_live_vm_for_secrets() {
    local scanned
    scanned="$(scan_live_vm_pid)"
    if [ -n "$scanned" ]; then
        echo "session: ERROR — SECRETS.TXT provisioning/rotation is stopped-machine maintenance; VM pid $scanned is live. Stop the VM first." >&2
        exit 2
    fi
    [ -f "$VM_PID_FILE" ] || return 0
    local pid args
    pid="$(cat "$VM_PID_FILE" 2>/dev/null)"
    if [[ "$pid" =~ ^[0-9]+$ ]] && kill -0 "$pid" 2>/dev/null; then
        args="$(ps -p "$pid" -o args= 2>/dev/null)"
        case "$args" in
            *VirelaiOS*|*session.sh*)
                echo "session: ERROR — SECRETS.TXT provisioning/rotation is stopped-machine maintenance; VM pid $pid is live. Stop the VM first." >&2
                exit 2
                ;;
        esac
    fi
    rm -f "$VM_PID_FILE"
}

# ensure_secret <name> <uid> [binding] — mint a fresh random row when the
# name is absent; keep an existing row verbatim (warn when its uid is not
# the one the channel requires).
ensure_secret() {
    local name="$1" uid="$2" bind="${3:-}"
    [ "$secrets_v1" = "1" ] || return 0
    if grep -q "^${name}"$'\t' "$SECRETS_FILE" 2>/dev/null; then
        if ! grep -q "^${name}"$'\t'"${uid}"$'\t' "$SECRETS_FILE" 2>/dev/null; then
            echo "session: WARNING — the ${name} row in $SECRETS_FILE does not carry uid ${uid}; the channel that needs it will refuse"
        fi
        return 0
    fi
    local key
    key="$(od -An -tx1 -N32 /dev/urandom | tr -d ' \n')"
    [ -f "$SECRETS_FILE" ] || printf '#v1\n' > "$SECRETS_FILE"
    if [ -n "$bind" ]; then
        printf '%s\t%s\t%s\t%s\n' "$name" "$uid" "$key" "$bind" >> "$SECRETS_FILE"
        echo "session: provisioned the ${name} credential in $SECRETS_FILE (app-bound to $bind)"
    else
        printf '%s\t%s\t%s\n' "$name" "$uid" "$key" >> "$SECRETS_FILE"
        echo "session: provisioned the ${name} credential in $SECRETS_FILE"
    fi
}

# ensure_secret_uid <name> <uid> <binding> — a second-principal row for a
# credential another uid already carries: the (name,uid) pair is minted by
# REUSING the existing row's key (one credential, several readers — the
# M173d agent-hmac split) and kept verbatim once present. A no-op when the
# name is absent entirely; ensure_secret owns the first mint.
ensure_secret_uid() {
    local name="$1" uid="$2" bind="$3"
    [ "$secrets_v1" = "1" ] || return 0
    grep -q "^${name}"$'\t'"${uid}"$'\t' "$SECRETS_FILE" 2>/dev/null && return 0
    local key
    key="$(awk -F'\t' -v n="$name" '$1 == n { print $3; exit }' "$SECRETS_FILE" 2>/dev/null)"
    [ -n "$key" ] || return 0
    printf '%s\t%s\t%s\t%s\n' "$name" "$uid" "$key" "$bind" >> "$SECRETS_FILE"
    echo "session: provisioned the ${name} uid-${uid} row in $SECRETS_FILE under the existing credential (app-bound to $bind)"
}

# ensure_owner <app> — the uid_system OWNERS.TXT row a bound credential
# needs to be served to that app (same keep-and-warn contract).
ensure_owner() {
    local app="$1"
    [ "$owners_v1" = "1" ] || return 0
    if ! grep -q "^${app}"$'\t' "$OWNERS_FILE" 2>/dev/null; then
        [ -f "$OWNERS_FILE" ] || printf '#v1\n' > "$OWNERS_FILE"
        printf '%s\t644\t0\t-\n' "$app" >> "$OWNERS_FILE"
    elif ! grep -q "^${app}"$'\t'"644"$'\t'"0"$'\t' "$OWNERS_FILE" 2>/dev/null; then
        echo "session: WARNING — $OWNERS_FILE owns $app to a non-system uid; sys_secret_get will refuse its bound rows (ADR 0024 D8)"
    fi
}

secrets_lock
# Recheck inside the critical section: a contender may have queued on the
# flock while another session finished maintenance and published its live-VM
# marker. The stopped-machine refusal is part of the serialized critical
# section, not a stale pre-lock observation.
refuse_live_vm_for_secrets
ensure_secret vsock-ctl 0
ensure_secret os-update 1000 GOUPD.ELF
# The uid_agent clone runs FIRST: on a pre-M173d share the kept uid_user
# row's key is re-scoped to the daemon's principal (the credential survives
# the migration — receipts stay verifiable on every reader); on a fresh
# share the clone is a no-op and ensure_secret mints the row instead.
ensure_secret_uid agent-hmac 2000 AGENTD.ELF
ensure_secret agent-hmac 2000 AGENTD.ELF
ensure_secret_uid agent-hmac 1000 GOTOP.ELF
# M205d (#3811): GOASSIST's receipt lane keys under its own credential —
# the channel's agent-hmac row stays AGENTD's alone (ADR 0044).
ensure_secret assist-hmac 1000 GOASSIST.ELF,GOTOP.ELF
ensure_owner GOUPD.ELF
ensure_owner GOTOP.ELF
ensure_owner AGENTD.ELF
ensure_owner GOASSIST.ELF
if [ "$HOST_INT" = "1" ]; then
    ensure_secret host-int 1000 GOTABWM.ELF
    ensure_owner GOTABWM.ELF
fi

# rotate_session_secret — the explicit M223c maintenance gesture. It rewrites
# only rows whose first field is the requested session credential, gives the
# logical credential one fresh random value (so the agent-hmac uid pair stays
# one credential), and consumes one store-wide generation per row. The output
# file keeps the #v1 header and v2's trailing generation grammar; the secret
# value is never printed. Plaintext stages only at SECRETS.TXT~ — the name the
# kernel's secret-class rule protects before the first byte — and publication
# is the same-directory atomic replace that name exists for.
rotate_session_secret() {
    python3 - "$SECRETS_FILE" "$ROTATE_SECRET" <<'ROTATE_PY'
import os
import secrets
import stat
import sys

path, name = sys.argv[1:3]
# The caller holds the share-keyed writer lock across provisioning, this
# read/rewrite/replace sequence, and the os-update pin publication.
try:
    data = open(path, "r", encoding="utf-8", newline="").read()
except OSError as e:
    sys.exit("session: rotate-secret %s cannot read %s: %s" % (name, path, e.strerror))
lines = data.splitlines()
if not lines or lines[0] != "#v1":
    sys.exit("session: rotate-secret %s refused: %s is not a #v1 secrets file" % (name, path))

def control_value(line):
    prefix = "#generation	"
    if not line.startswith(prefix):
        return None
    token = line[len(prefix):]
    return int(token) if token.isdigit() and int(token) > 0 else None

watermark = 1
body = []
for line in lines[1:]:
    ctl = control_value(line)
    if ctl is not None:
        watermark = max(watermark, ctl)
        continue
    fields = line.split("	")
    if len(fields) >= 5 and fields[4].isdigit():
        watermark = max(watermark, int(fields[4]))
    body.append(line)

fresh = secrets.token_hex(32)
rotated = 0
out = []
for line in body:
    fields = line.split("	")
    if len(fields) >= 3 and fields[0] == name:
        watermark += 1
        fields[2] = fresh
        while len(fields) < 4:
            fields.append("")
        if len(fields) < 5:
            fields.append(str(watermark))
        else:
            fields[4] = str(watermark)
        rotated += 1
        line = "	".join(fields)
    out.append(line)
if rotated == 0:
    sys.exit("session: rotate-secret %s refused: no provisioned row by that name in %s" % (name, path))

rendered = ["#v1", "#generation\t%d" % watermark, *out]
staging = os.path.join(os.path.dirname(path), "SECRETS.TXT~")
# A crashed prior run may leave SECRETS.TXT~; that residue is already in
# the kernel's protected staging class, and because every well-behaved
# writer holds the lock above it is safe to retire here before restaging.
try:
    os.unlink(staging)
except FileNotFoundError:
    pass
fd = os.open(staging, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
try:
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
        f.write("\n".join(rendered) + "\n")
        f.flush()
        os.fsync(f.fileno())
    try:
        os.chmod(staging, stat.S_IMODE(os.stat(path).st_mode))
    except OSError:
        pass
    os.replace(staging, path)
    # Best-effort directory durability: the file payload is already fsynced;
    # this asks the host filesystem to persist the rename itself where the
    # filesystem supports directory fsync.
    try:
        dirfd = os.open(os.path.dirname(path) or ".", os.O_RDONLY)
        try:
            os.fsync(dirfd)
        finally:
            os.close(dirfd)
    except OSError:
        pass
except BaseException:
    try:
        os.unlink(staging)
    except OSError:
        pass
    raise
print("session: rotated the %s credential in %s (%d row%s; generation advanced)" %
      (name, path, rotated, "" if rotated == 1 else "s"))
ROTATE_PY
}

if [ -n "$ROTATE_SECRET" ]; then
    rotate_session_secret
fi

# Pin config.updatePubkey to the os-update row's public half so
# --apply-update verifies GOUPD's signatures without --update-key. The
# seed is read from whatever row survived (ours or a user's), derived
# with agentctl's stdlib Ed25519. Provisioning only FILLS an absent pin —
# a mismatch is named, never silently rewritten — while the explicit
# os-update rotation moves the pin with the credential it just rotated.
if [ "$secrets_v1" = "1" ]; then
    python3 - "$PROFILE/config.json" "$SECRETS_FILE" "$ROOT/tools/agentctl" "$ROTATE_SECRET" <<'PY' || \
        echo "session: WARNING — could not pin config.updatePubkey from the os-update row; --apply-update will need --update-key"
import json, os, sys, tempfile
cfg_path, secrets_path, agentctl_dir, rotated = sys.argv[1:5]
seed = None
try:
    with open(secrets_path) as f:
        for line in f:
            fields = line.rstrip("\n").split("\t")
            if len(fields) >= 3 and fields[0] == "os-update":
                seed = fields[2]
                break
except OSError:
    pass
if seed is None:
    sys.exit(0)
sys.path.insert(0, agentctl_dir)
import agentctl
pub = agentctl.ed_public_key(bytes.fromhex(seed)).hex()
with open(cfg_path) as f:
    cfg = json.load(f)
if not cfg.get("updatePubkey") or (rotated == "os-update" and cfg["updatePubkey"] != pub):
    replacing = bool(cfg.get("updatePubkey"))
    cfg["updatePubkey"] = pub
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(cfg_path))
    with os.fdopen(fd, "w") as f:
        json.dump(cfg, f, indent=2, sort_keys=True)
        f.write("\n")
    os.replace(tmp, cfg_path)
    if replacing:
        print("session: moved config.updatePubkey with the rotated os-update credential")
    else:
        print("session: pinned config.updatePubkey to the os-update row's public key")
elif cfg["updatePubkey"] != pub:
    print("session: WARNING — config.updatePubkey does not match the os-update "
          "row's public key; --apply-update would refuse sig_invalid (fix one "
          "of them by hand)", file=sys.stderr)
PY
fi
if [ "$PROVISION_ONLY" != "1" ]; then
    printf '%s\n' "$$" > "$VM_PID_FILE"
    VM_PID_OWNER="$$"
fi
secrets_unlock

# --- 4. boot ----------------------------------------------------------------
if [ "$PROVISION_ONLY" = "1" ]; then
    echo "session: provisioning complete profile=$PROFILE share=$SHARE save_capable=$SAVE_CAPABLE"
    exit 0
fi

if [ "$RESUME" = "1" ] && [ ! -f "$PROFILE/saved-state/state.vzsave" ]; then
    echo "session: ERROR — --resume needs a suspended machine, but $PROFILE/saved-state/state.vzsave is absent (nothing has suspended into this profile)" >&2
    exit 1
fi

# The only per-run scratch is run/session-start.txt inside the bundle; EFI
# vars, the boot overlay, vlfs.img, share/ and machine-id.bin persist.
# The Go seat's startup probe waits for a focus-loss event after opening its
# own window. In an automated gate the harness focuses the monitor window;
# provide the same one-shot handoff here so a fresh desktop reaches its shell
# workspace without requiring a startup click.
mkdir -p "$PROFILE/run"
printf '%s\n' 'dui focus 0' > "$PROFILE/run/session-start.txt"

# Package the runner INSIDE the profile at a stable path, stamped with the
# manifest's identity as CFBundleIdentifier. A stable path + a stable bundle
# id + a signature refreshed only when the binary changes is what keeps
# macOS TCC treating every session as ONE responsible process. Launch the
# executable directly so the terminal owns/waits for the VM process (not
# `open`'s helper). The raw VMRunner remains the CLI gate entrypoint.
SESSION_APP="$PROFILE/VirelaiOS.app"
mkdir -p "$SESSION_APP/Contents/MacOS"
python3 - "$ROOT/host/vm-runner/Resources/Session-Info.plist" \
          "$SESSION_APP/Contents/Info.plist" "$PROFILE/manifest.json" <<'PY'
import json, plistlib, sys
with open(sys.argv[1], "rb") as f:
    plist = plistlib.load(f)
with open(sys.argv[3]) as f:
    plist["CFBundleIdentifier"] = json.load(f)["identity"]
with open(sys.argv[2], "wb") as f:
    plistlib.dump(plist, f)
PY
if ! cmp -s "$RUNNER" "$SESSION_APP/Contents/MacOS/VirelaiOS" || ! codesign --verify "$SESSION_APP" >/dev/null 2>&1; then
    cp "$RUNNER" "$SESSION_APP/Contents/MacOS/VirelaiOS"
    codesign --force --sign - --entitlements "$ROOT/host/vm-runner/entitlements.plist" "$SESSION_APP"
fi

# M128c (#2607): the assembled app is the .virelaivm document handler —
# register it with LaunchServices so a Finder double-click resolves it.
# A package-nested bundle is never scanned into the LS database on its
# own and session.sh execs the binary directly (not via `open`), so the
# handler registration has to happen here. warn-only: a failed register
# keeps the session bootable, just not document-openable.
LSREGISTER="$(command -v lsregister || echo /System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister)"
if [ -x "$LSREGISTER" ]; then
    "$LSREGISTER" -f "$SESSION_APP" >/dev/null 2>&1 \
        && echo "session: registered the .virelaivm document handler ($SESSION_APP)" \
        || echo "session: WARNING — lsregister -f $SESSION_APP failed; double-click open will not resolve"
fi

RUNNER_PID=""
end_session() {
    local sig="$1" code="$2"
    trap '' INT TERM HUP
    if [ -n "$RUNNER_PID" ]; then
        kill -"$sig" "$RUNNER_PID" 2>/dev/null || true
        # Never remove the bundle/vars while the child still owns a VM.
        wait "$RUNNER_PID" || true
    fi
    exit "$code"
}
trap 'end_session INT 130' INT
trap 'end_session TERM 143' TERM
trap 'end_session HUP 129' HUP

# The share transport is the M115g split made a flag (M120a #2558):
# --cvc-file is the custom-virtio device VZ save/restore refuses, so a
# save-capable run rides the bundle's share on Apple's virtio-fs instead
# — and the cvc-only host lanes go with the transport they need.
SHARE_FLAGS=()
LANE_FLAGS=()
if [ "$SAVE_CAPABLE" = "1" ]; then
    SHARE_FLAGS+=(--virtio-fs "$SHARE")
    if [ "$HOST_INT" = "1" ]; then
        echo "session: --save-capable rides virtio-fs: the cvc-only host lanes (clipboard/drop/notify/outbox) are OFF this boot"
    fi
else
    SHARE_FLAGS+=(--cvc-file "$SHARE")
    if [ "$HOST_INT" = "1" ]; then
        LANE_FLAGS+=(--host-clipboard --host-drop --host-notify --host-outbox)
    fi
fi
if [ "$SOUND" = "1" ]; then LANE_FLAGS+=(--sound); fi
if [ "$NET_NAT" = "1" ]; then LANE_FLAGS+=(--net-nat); fi

# --vsock --vsock-ctl arm the virelai-ctl/1 channel on every posture: the
# PWR menu's Suspend then gets an honest verdict — `unsupported` on the
# cvc transport, a real save on virtio-fs — instead of `no_device`.
VSOCK_FLAGS=(--vsock --vsock-ctl)

# A resume continues a machine mid-syscall: the first-boot focus script
# has no monitor to talk to (and its 'gotabwm: win focus' anchor never
# reprints), so the scripted-input flags stay off the resume command.
BOOT_INPUT_FLAGS=()
RESUME_FLAGS=()
if [ "$RESUME" = "1" ]; then
    RESUME_FLAGS+=(--resume "$PROFILE")
else
    BOOT_INPUT_FLAGS+=(--script "$PROFILE/run/session-start.txt" --script-after 'gotabwm: win focus')
fi

cat <<EOF

>>>>>>>>>> VirelaiOS session <<<<<<<<<<

A 1280x720 VM window is opening. A fresh default Go seat opens Terminal.
Choose Desktop to reach Apps, or set startup_view=desktop in Settings for
desktop-first boots. The Zig TABWM seat is selectable with \`settings set wm tabwm\`.

  * the seat's markers and the guest shell output are in
      artifacts/session-serial.log
EOF
if [ "$HOST_INT" = "1" ] && [ "$SAVE_CAPABLE" != "1" ]; then
    cat <<EOF
  * host lanes armed: clipboard + file-drop + notify + export (Integration
    menu has live suspend/resume toggles + "Send File to INBOX";
    --no-host-int disarms). Exports land in ~/Downloads. macOS may ask
    once for notification permission.
EOF
fi
if [ "$SAVE_CAPABLE" = "1" ]; then
    cat <<EOF
  * share posture: virtio-fs (save-capable) — the PWR menu's Suspend and
    snapshots are armed; the cvc-only host lanes are OFF this boot.
    Relaunch without --save-capable/--resume for the
    clipboard/drop/notify/outbox lanes and the app-bound credentials
    (host-int, os-update, agent-hmac).
EOF
else
    cat <<EOF
  * share posture: cvc-file — the host lanes and every app-bound
    credential are live; the PWR menu's Suspend answers 'unsupported'
    (a cvc share cannot be saved). Relaunch with --save-capable for
    save/restore, or --resume to continue a suspended machine.
EOF
fi
cat <<EOF

The guest serial log is written to artifacts/session-serial.log.
The machine persists in: $PROFILE
  (boot overlay, EFI vars, vlfs.img, share/, machine id, saved-state/)
Close the VM window, choose Quit VirelaiOS (Cmd-Q), or press Ctrl-C here
to stop the VM. Rerun this command to relaunch; VM RAM is not persisted
unless you suspend it (PWR menu, --save-capable posture).

EOF

# A GUI parent's bundle identity belongs to that app, not this CLI runner.
# Do not let macOS associate the independent VM window with Factory/Terminal.
env -u __CFBundleIdentifier "$SESSION_APP/Contents/MacOS/VirelaiOS" \
    --profile "$PROFILE" \
    "${RESUME_FLAGS[@]}" \
    --serial "$SERIAL_LOG" \
    "${SHARE_FLAGS[@]}" \
    "${VSOCK_FLAGS[@]}" \
    "${BOOT_INPUT_FLAGS[@]}" \
    --display --input --host-session \
    "${LANE_FLAGS[@]}" \
    --timeout 0 &
RUNNER_PID=$!
printf '%s\n' "$RUNNER_PID" > "$VM_PID_FILE"
VM_PID_OWNER="$RUNNER_PID"
echo "session: owned VM pid=$RUNNER_PID app=$SESSION_APP"
if wait "$RUNNER_PID"; then
    exit 0
else
    code=$?
    echo "session: VM runner exited with status $code; see the terminal diagnostics and $SERIAL_LOG" >&2
    exit "$code"
fi
