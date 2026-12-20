# VirelaiOS

[![CI](https://github.com/drawmeanelephant/VirelaiOS/actions/workflows/ci.yml/badge.svg)](https://github.com/drawmeanelephant/VirelaiOS/actions/workflows/ci.yml)

A from-scratch AArch64 operating system. It boots under real UEFI firmware on
**Apple silicon**, hosted by Apple's **Virtualization.framework**
(**macOS 27 or newer**). It is **not Linux, not Unix, and not QEMU** — no
libc, no POSIX, no existing guest OS, no emulator in the boot path. The guest
is freestanding [Zig](https://ziglang.org/); the host launcher is Swift.

The name is a joke. The engineering is not: every subsystem is either verified
deterministically or **live-gated** on real hardware.

📚 **Documentation site: <https://drawmeanelephant.github.io/VirelaiOS/>**
(compiled by [Boris](https://github.com/drawmeanelephant/boris) and published
to GitHub Pages).

## Status

The canonical project ledger is [`docs/status.md`](docs/status.md); active
cards and claims live on the GitHub issue tracker. As of the 2026-12-07
compaction, the ledger has advanced through **M221** and the active wave is
**M222–M227**.

What is on main now:

- **Terminal-first boot:** a fresh Go-seat session opens Terminal, with the
  graphical Desktop and Apps still discoverable (#4143).
- **A Go userspace on a from-scratch kernel:** the seat, shell, editor,
  files, terminal, browser, mail, services, and tooling surface are Go EL0
  programs running without libc or POSIX.
- **A machine that can keep and extend itself:** VLFS storage, signed FLINT
  source distribution, in-guest build/dev-loop lanes, host clipboard/file
  integration, authenticated remote framebuffer over SSH, and warm
  save/restore evidence.

The first milestones proved the boot pipeline, kernel handoff, userspace,
networking, graphics, input, filesystem, desktop, and shell. Their detailed
history is condensed in [`docs/archive/era-m0-m51.md`](docs/archive/era-m0-m51.md);
later closed-arc detail is pinned in git history from `docs/status.md` rather
than duplicated here.

## Quick start

### On your Mac

Use Apple silicon with macOS 27 or newer. Install the Xcode command-line
tools, Python 3, Zig, `just`, and stock Go 1.27.x. For the shell tools, run
`brew install bash gnu-sed jq yq`. Follow any PATH instructions from the
environment check before continuing.

```bash
git clone https://github.com/drawmeanelephant/VirelaiOS.git
cd VirelaiOS
source tools/env-check.sh
just orient
```

Read the **last line**. “Terminal first” predicts the guest workspace even
when the Mac still needs setup. `just orient` uses host Go to read settings
without changing the share, running startup commands, or booting a VM.

If you see `Launch blocked`, follow the printed fix. On a clean clone with
no Go fork, run these commands once from the repository root. They copy
stock Go into `../go-virelai`, patch the copy for VirelaiOS, and build the
toolchain. Allow several minutes.

```bash
bash tools/go/apply.sh && just go-toolchain
just orient
```

When the forecast ends with `Next: just session`, the host checks have
passed. Run this on the Mac to build and stage the apps and open the VM.
The first launch takes longer. Use `just session --dry-run` to inspect
the build plan without starting it.

```bash
just session
```

### Inside VirelaiOS

A fresh Go desktop opens **Terminal** first. Welcome waits for you to
start it so you can type immediately. At the prompt **inside the VM**, type
`orient start` and press Enter. Press **Escape** to return to typing.

After a restore or a dismissed invitation, reopen the tour with the same
command or choose **Apps → Welcome**. From Terminal, press **Ctrl+Space**
to open Apps or click **Desktop** to show the tab rail and **Apps**.
An existing `.virelairc` can still select Zig TABWM after a Go rebuild.

### Session details

`just session` is the supported local host launch. It builds the guest, disk
image and runner, seeds the persistent share at `artifacts/session.virelaivm/share`,
and launches a per-run, ad-hoc-signed `VirelaiOS.app` with bundle identity
`org.virelaios.host`. No installation or permission change is performed.
The app requests activation and makes its VM view the first responder when
the window becomes key. Click its **VirelaiOS** window if macOS keeps another
app active. Native AppKit dispatch handles keyboard and mouse events.

Select the Terminal tab to return to your shell. By default, `exit` starts a
new shell in the same tab. If Terminal closes, reopen it from **Apps**.

The Go seat restores a saved desktop session on the next launch. To start
in the desktop even on an empty share, open **Apps → Settings**, type
`startup_view=desktop`, press Enter to save, and relaunch. Use
`startup_view=auto` to restore the fresh-share Terminal default.

The title/status shows **Starting VM**, then **VirelaiOS** once VZ starts.
A runner preflight/startup/runtime error stays visible until dismissed;
build/staging errors appear in the launching terminal.
Close the window, choose **Quit VirelaiOS** (Cmd-Q), or press Ctrl-C in the
launching terminal to stop the owned VM and drain its serial output. The
command waits for the runner before removing its temporary app/EFI vars;
the runner discards its writable disk overlay. Rerun the same command to
relaunch: VM RAM does not survive, but share documents/settings do.
The generated app is not a standalone Finder launch/install artifact.
The unbundled `VMRunner` CLI remains the gate entrypoint.

Guest serial output is saved to
`artifacts/session-serial.log`. This is an interactive class-C session, so it
does not run in CI.

Session options (set before `just session`):

```bash
just session --save-capable        # virtio-fs share posture: suspend/snapshot armed
just session --resume              # continue a suspended machine
just session --no-host-int         # windowed desktop, host lanes off
VIRELAI_SESSION_SHARE=/path/to/share just session
VIRELAI_SESSION_NO_TABWM=1 just session
VIRELAI_SESSION_NO_GOTABWM=1 just session
VIRELAI_SESSION_SKIP_BUILD=1 bash tools/session.sh
```

`VIRELAI_SESSION_SHARE` relocates the persistent share. On a share without an
existing `.virelairc`, `VIRELAI_SESSION_NO_TABWM=1` starts the classic floating
window manager; `VIRELAI_SESSION_NO_GOTABWM=1` skips the Go seat and writes a
startup file for the Zig TABWM fallback. Existing `.virelairc` files are kept
as-is. `VIRELAI_SESSION_SKIP_BUILD=1` skips the script's own build steps when
calling `tools/session.sh` directly; the runner, `artifacts/disk.img`, and
staged files must already exist. `just session` retains its normal Zig image
dependency.

### Remote-only terminal through host SSH

On the Apple-silicon VM host, start a foreground service with a **dedicated**
absolute share (not your desktop share):

```bash
bash tools/remote-terminal.sh serve --share /absolute/remote-share
```

In another host terminal, or from a different machine through OpenSSH:

```bash
bash tools/remote-terminal.sh attach --share /absolute/remote-share
ssh -tt operator@vm-host 'cd /absolute/VirelaiOS && bash tools/remote-terminal.sh attach --share /absolute/remote-share'
```

The operator must already have authorized SSH key access and Remote Login
enabled on the host. Use the same host account for serve and attach.
Verify the host-key fingerprint through a trusted
channel before accepting it; never disable host-key checking. These tools do
not enable SSH, install servers, use sudo, or change firewall/router settings.
SSH supplies remote encryption. The loopback HMAC bridge authenticates but
does **not** encrypt; host-account authorization grants guest-console authority.

`serve` builds/checks the image, SPIKE runner and source-fresh GOSH. It seeds
`#v2`, `wm=none`, `shell=sh`, GOSH and serial support files, without a GUI
seat or a boot-default change. Documents and `GOSH-HISTORY.TXT` persist.
Executable/support files refresh on service restart. Incompatible settings,
an active `.virelairc`, or a nonempty unconfigured share are refused, never
rewritten. `--port 24681` is the default, validated and always loopback-only.
Private session state and the file-only random secret live outside the share
under `~/.virelai/remote-terminal/`; reattachments reuse the live secret.
The build needs the provisioned `GOOS=virelai` fork (`bash tools/go/apply.sh`
then `just go-toolchain`); set `GO_FORK_DIR` when it is outside the checkout's
parent directory.

Ctrl-C in **attach** cancels the guest line; Ctrl-] disconnects only the
client. Reattach reaches the same live VM, and a disconnected partial line
is cancelled. Ctrl-C in **serve** stops the VM and cleans only its temporary
state/vars/overlay, not the share. Ctrl-D on an empty GOSH line, `exit`, or
`monitor` hands serial back to the kernel monitor; that is not a GOSH
acceptance. From the still-connected monitor, `exec GOSH.ELF serial` returns
to GOSH, or restart the service. A second client gets a busy refusal.

This is a host terminal rendering serial bytes, not guest SSH, Screen,
PTY-size negotiation, graphics, resize, or expanded TUI compatibility.
The required **real two-machine** fixture and its precise blockers are in
[`docs/testing.md`](docs/testing.md#remote-terminal-m87).

For serial-only development or deterministic builds, use the lower-level
commands:

```bash
zig build            # compile the AArch64 UEFI application
zig build image      # build the GPT+FAT32 disk image
zig build run        # serial takeover path
```

`zig build run` writes kernel serial output to `artifacts/vm-serial.log`.
`zig build console` opens an interactive `virelai>` console, and
`zig build test-console` runs the deterministic transcript test.

**Requirements:** Apple silicon, macOS 27+, Zig 0.17.0, `just`, Swift + Xcode
command-line tools, Python 3, bash, and the Homebrew `bash`, `gnu-sed`, `jq`,
and `yq` tools. No root, no `mtools`, no Linux/QEMU path.

**Zig toolchain:** the compiler is pinned to 0.17.0 — `tools/zig/lock.json`
carries the archive URLs + sha256s and `tools/zig/sdk.py` fetches and
materializes the pinned SDK into `.build/zig-guest` (offline-by-default —
only `sdk.py fetch` touches the network — checksum-verified, and it refuses
concurrent substitution). Gates put the materialized directory first on PATH
(e.g. `tools/verify-ttf-fonts.sh`); a shadowing `zig` elsewhere on PATH —
e.g. Homebrew — must not win. An unpinned Homebrew 0.17 broke
`verify-portable` during the M91 recheck and broke `live-web`'s kernel build
during M93g. Known upstream caveat: ZLS does not work with 0.17.0 (the
maker/configurer split) — not a VirelaiOS bug, do not file it.

## Verification

For the Quick Start, check the host plan with
`python3 -m unittest tools.tests.test_session_apps` and the guest desktop
with `just gate go-wm-default`.

The project separates two classes of evidence:

- **Class A** — deterministic (formatting, unit tests, a byte-identical console
  transcript, the build pipeline). Runs in CI on every push.
- **Class B** — **live-gated**: boots a real Virtualization.framework VM on
  Apple silicon and asserts on what the kernel reports. CI cannot run these.

```bash
just verify-portable   # class A, mirrors CI
just verify-vz         # class B, Apple silicon, boots real VMs
```

## Layout

- `boot/` — the AArch64 UEFI boot loader.
- `kernel/` — the freestanding kernel and every subsystem.
- `user/` — EL0 programs: flat `.BIN` images, dynamic `.ELF` executables,
  and the `LD.SO`/`LIBUI.SO`/`LIBFONT.SO` shared libraries.
- `host/vm-runner/` — the Swift Virtualization.framework launcher.
- `site/` — the public documentation corpus (compiled by Boris).
- `docs/` — the engineering warehouse: claims, decisions (ADRs), status,
  hardware contract, gate inventory, and the [memorial to `calm-lavoisier`](docs/archive/calm-lavoisier-memorial.md).
- [`docs/app-authoring.md`](docs/app-authoring.md) — the short path from an
  empty Go app to a staged, gated EL0 client.

See `AGENTS.md` for the project rules, and the
[development guide](https://drawmeanelephant.github.io/VirelaiOS/development.html)
for how the pieces fit.

## License

VirelaiOS is **source-available, not open source** — the code is publicly
visible so it can be reviewed and learned from, but you may not use, modify,
redistribute, or incorporate it without written permission. Forks are not
freedom. The binding terms are [`LICENSE`](LICENSE); a plain-language summary
is on the [documentation site](https://drawmeanelephant.github.io/VirelaiOS/license.html).
