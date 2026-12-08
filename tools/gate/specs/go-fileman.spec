# go-fileman.spec -- M74a (issue #1644): GOFILES.ELF is a Bubble Tea TUI over
# the bound /dev/tty: one chord batch navigates into a seeded dir, comes back,
# selects KNOWN.TXT (preview pane), renames it, and the re-list shows the
# change. The screenshot asserts the preview pane's exact truecolour accent
# (M73h) in the real scanout — not a host ANSI render.
#
# Shape: go-charmhello — direct exec on the kernel desktop (no `tabwm start`
# seat), native 512x384 window = the kernel grid's 64x23 client (cols <= the
# grid's 80-col cap), chords over the real HID path, `dui` rect proof, and a
# screenshot barrier on the app's own post-rename marker. This spec RETIRES
# go-files.spec (M58a): one file manager, one spec.
#
# Marker discipline is load-bearing: the app flushes each frame's markers
# only AFTER painting it, so the screenshot at `gofiles: renamed …` sees the
# renamed frame, and `gofiles: settled after rename` (one yield later) is
# what script3 waits on before closing — the teardown can never race the
# capture.
#
# M81b (#1762) adds run 02: the OPEN dispatch. The same app, a second boot
# with a QOI and an OGG seeded beside the text file, and one chord batch that
# walks the whole decision — list the handlers (`o`), cancel, dispatch the
# default (Enter → GOVIEW.ELF launched), then hit the type nothing opens and
# read the named refusal. The proof is the pair of markers: the DECISION
# (`gofiles: open file … type=image handler=GOVIEW.ELF`) and the OUTCOME
# (`gofiles: open launched … pid=<n>`), which main prints only after vi.Exec
# returned. GOVIEW.ELF's own `goview: open id=` line is the third reporter: the
# image viewer really opened the file the manager named.
#
# M81a (#1761) adds run 04: confirmed delete to TRASH followed by `u` restore,
# with a host byte comparison of FM4/NOTE.TXT and RECENT action checks.
#
# M81f (#1766) adds run 05: the change feed. The app boots in its own dir
# (FM5), arms the vi watcher from its idle loop (`gofiles: watch armed` — the
# baseline listing is taken), and the RUNNER mutates the share macOS-side once
# that marker appears (`--host-write` + `--host-write-content` +
# `--host-write-after`, the same anchor discipline as --screenshot-after; the
# mutation is a real host-side write into the live share). The feed's event
# marker (`gofiles: watch created LATE.TXT`) follows within the idle cadence —
# 5 quiet ticks per poll, so a few tens of ms — and is the anchor for the
# closing script: a feed that never observes the host's write can never reach
# the expect line, so the bound is structural, not a timing hope. The probe
# measured WHY the feed is guest-side (queue 5 is a stateless request/reply
# transport; a host push would need a kernel seam): recorded on the card.
#
# M81d (#1764) adds run 06: the lease half of the convention. A foreign LIVE
# lease record (`--lease-fixture=`, the named fixture verb — the GOSELF
# --panic-receipt-fixture precedent) stands on FM6/NOTE.TXT, so the confirmed
# delete is refused with the emit marker `delete refused NOTE.TXT rc=-11`
# (-ErrEAGAIN, the lease row) and the file's bytes stay on the share — the
# exact silent-loss shape (editor holds the file, manager deletes it, the
# editor's next save resurrects it) the lease makes visible.
#
# M125c (#2588) adds runs 07/08: the session save/restore leg on the M125a
# protocol — the same app under GOTABWM (the go-wm-tabs runs 12/13 shape).
# Run 07 navigates into FM7/SUB7, moves the cursor, flips view mode and
# sort, then ctrl-shift-s snapshots: the seat's kind-20 ask collects the
# app's five-field blob into SESSION.TABS's `AS` trailer (asserted
# byte-level). Run 08 is a fresh boot: the seat restores the file, re-execs
# GOFILES.ELF, and the app's own `state restored` marker names the cwd,
# cursor, scroll, view and sort it decoded — the same session resumed.
#
# M124d (#2583) adds run 10: the right-click context menu. A real pointer
# sequence (the `rc` step mode this card adds to --pointer-virtio) opens
# the menu on NOTES.TXT's row, descends "Open With…", and picks GOEDIT.ELF
# out of the opens=text submenu — the same decision/outcome marker pair
# every open leg carries, plus GOEDIT's own read of the file it was handed.
#
# M155c (#2931) adds run 20: bounded content search. `/` prompts for a
# substring over the cwd's subtree (depth 4, 256 files, 1 MiB a file,
# 64 hits), mime.Sniff keeps binaries out of the scan, and the markers
# carry the accounting: `files: search hits= scanned= skipped=` plus one
# `search hit <path>:<line>` per collected hit. A second leg inside a
# folder whose every file is binary answers `files: search refused
# binary` instead of an empty set.
#
# M155d (#2932) adds runs d1-d3: the manage journey, K=3 — the M155a-c
# verbs composed in a single boot, run three times on three identical
# staged trees. Each FMD<k> holds INTO/ plus M1..M3.TXT (M2 pinned at
# epoch 1700000000 and carrying the seeded `zephyr` token on line 2):
# `i` answers M2's properties, `m` marks the three files, `x` cuts, the
# app descends into INTO/ and `p` runs the move one item per pass; still
# in the destination, `/` walks it for the token and Enter opens the
# single hit through the mime open path (GOEDIT.ELF comes up as the
# third window). Three identical tagged runs is the acceptance itself:
# the journey either passes unchanged on every boot or it is not done.
#
# M192e (#3250) adds run 22: the document arm of the spacebar pane.
# FMPDF holds a seeded two-tone single-page PDF and a .pdf-named text
# file. Space on the non-document earns the card arm with the engine's
# refusal named on the marker; the real document renders page one
# through the M89 engine and paints it through the same sixel path at
# the same 96x64 bank bound — the scanout reads the two field fills.
# The kind=pdf marker flushes the instant the pane's frame is painted,
# so the capture deliberately trails it by a second — the kernel's cell
# render lands in that gap — and the close script's settle is stretched
# past it so the pane still stands when the framebuffer is read.
#
# M193c (#3255) adds run 21: a seeded CONTACT.VCF opens through the
# opens=text/vcard manifest row into a painted contact-card face, and
# Enter on the email row execs `GOMAIL.ELF send --to grace@example.com`
# — the receipt is GOMAIL's own 'account missing host' because no
# account file is aboard.
#
# M193d (#3256) adds runs c1-c3: the comms-chain leg, K=3. The same
# .vcf -> card -> mail-them path, but each boot script first clones a
# staged CHAINMAIL.TXT onto GOMAIL.TXT (a clone inside the leg's own
# boot, so run 21's missing-account refusal keeps its coverage): the
# exec'd `send --to` dials the SMTP fixture over TLS and submits, and
# the wire transcript's RCPT TO:<grace@example.com> is the argv-level
# proof — no compose window exists, so the exec line is the honest
# surface.
#
# M200b (#3384) adds run 23: a staged .js opens through the new Script
# mime family — Enter execs QJS.BIN on the bare script path (the argv
# policy's own shape), and the console-only engine's print output lands
# on the sink the decision marker names: the child's inherited console
# stream (`fileman-js-opened` on serial beside every other marker).
# `procs QJS.BIN exited status=0` is the kernel's own third reporter —
# the engine really ran to completion.
#
# #3915 adds run 24: a directory drag carries. Two GOFILES windows under an
# explicit GOTABWM split v — the sender in FMC over SUB/ (a nested file, a
# deeper file, an EMPTY directory and a parent-level OUTSIDE.TXT), the
# receiver in FMDROP over a pre-existing SUB.TAR. One real HID drag off SUB's
# row arms `archive len=4608` at the sender, the seat admits it against the
# receiver's opens=text/vcard,archive row, and the receiver validates the
# tar, saves SUB-1.TAR (non-overwriting collision alternate), refreshes and
# opens it in the existing archive browser. ctrl-2 + Return descends the
# saved root so DEEP/EMPTY/INNER.TXT list without extraction; the host-side
# assertions read the saved bytes with Python's tarfile and confirm the
# colliding destination kept its original bytes.
#
# exec-order: assert-proven -- each run ends on its own `rx-go-fileman-*`
# marker, which only its closing script prints, and that script waits on the
# app's own marker; an app that never ran, never renamed, never settled or
# never refused cannot pass.

vgate_name go-fileman "M74a + M81a #1761 + M125c #2588 + M124b #2581 + M124d #2583 + M134b #2760 + M149a #2806 + M155a #2929 + M155b #2930 + M155c #2931 + M155d #2932 + M167a #2989 + M167b #2992 + M167c #2993 + M160c #2994 + M192e #3250 + M193c #3255 + M193d #3256 + #3915: GOFILES navigates, previews, renames, trashes, restores, opens files, picks paths, resumes its session, opens with the right-click menu, lists the kernel mount table, spacebar-QuickLooks image, text and a PDF's page one, answers file properties with its ctime, birth, on-disk bytes and volume free facts, batch-moves and batch-deletes a marked set, and content-searches a seeded subtree within bounds, and runs the props + batch-move + search journey three times over, and toggles a thumbnail grid of cell-mosaic tiles with the focused image as a real sixel, and pins folders into FILES.FAV favorites that list with gone pins named missing, and browses a .tar in place as a read-only virtual directory with QuickLook on its members, and carries a dragged directory as a complete bounded tar into a second GOFILES window that saves it without overwrite and browses its nested files and empty directory, and routes a .vcf through the opens=text/vcard manifest row into a painted contact-card face whose email row hands off to GOMAIL's send --to — the chain leg carrying an account so the exec'd argv completes a real SMTP+TLS submit, and runs a staged .js through the Script mime dispatch to QJS.BIN — M200b #3384 — the script's print output landing on the named console sink, and chains the M224e workbook/PDF round trip: edit-save, Unicode export, zip, extract, reopen, copy, and CSV display projection"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE

vgate_file script.txt <<'EOF'
exec GOFILES.ELF /host/FM
EOF

vgate_file script2.txt <<'EOF'
dui
EOF

vgate_file script3.txt <<'EOF'
dui close 2
echo rx-go-fileman-ok
EOF

vgate_file script6.txt <<'EOF'
exec GOFILES.ELF /host/FM2
EOF

vgate_file script4.txt <<'EOF'
dui
EOF

vgate_file script5.txt <<'EOF'
dui close 2
echo rx-go-fileman-open-ok
EOF

vgate_file script7.txt <<'EOF'
exec GOFILES.ELF /host/FM3
EOF

vgate_file script8.txt <<'EOF'
dui close 3
dui close 2
echo rx-go-fileman-default-open-ok
EOF

vgate_file script10.txt <<'EOF'
exec GOFILES.ELF /host/FM4
EOF

vgate_file script13.txt <<'EOF'
exec GOFILES.ELF /host/FM5
EOF

vgate_file script15.txt <<'EOF'
dui close 2
echo rx-go-fileman-watch-ok
EOF

vgate_file script16.txt <<'EOF'
exec GOFILES.ELF /host/FM6 --lease-fixture=/host/FM6/NOTE.TXT
EOF

vgate_file script17.txt <<'EOF'
dui close 2
echo rx-go-fileman-lease-ok
EOF

vgate_file script18.txt <<'EOF'
exec GOFILES.ELF pick /host/FM8
EOF

vgate_file script19.txt <<'EOF'
echo rx-go-fileman-pick-ok
EOF

vgate_file script-10.txt <<'EOF'
exec GOFILES.ELF /host/FM9
EOF

vgate_file script3-10.txt <<'EOF'
dui close 3
dui close 2
echo rx-go-fileman-openwith-ok
EOF

vgate_file script11.txt <<'EOF'
dui
EOF

vgate_file script12.txt <<'EOF'
dui close 2
echo rx-go-fileman-trash-ok
EOF

vgate_file fm4.expected <<'EOF'
trash-and-restore-exact
original bytes stay intact
EOF

vgate_setup_python <<'PY'
import os, shutil, sys
rd = os.environ["RUN_DIR"]
share = os.environ.get("VG_SHARE") or os.path.join(rd, "share")
src = os.path.join(".build", "go", "GOFILES.ELF")
if not os.path.exists(src):
    sys.exit("GOFILES.ELF missing (expected " + src + ") - build it first: "
             "bash tools/go/build-files.sh")
shutil.copy(src, os.path.join(share, "GOFILES.ELF"))
fm = os.path.join(share, "FM")
os.makedirs(fm, exist_ok=True)
known = os.path.join(fm, "KNOWN.TXT")
with open(known, "w") as f:
    f.write("hello-from-gofiles\npreview-line-alpha\npreview-line-beta\n")
sub = os.path.join(fm, "SUB")
os.makedirs(sub, exist_ok=True)
inner = os.path.join(sub, "INNER.TXT")
with open(inner, "w") as f:
    f.write("inner-file-preview\n")
# M167b (#2992): the pin store — one live pin (FM) and one pin to a folder
# that does not exist, so run 15's `f` leg reads favs n=2 missing=1 and
# `b` on SUB publishes the third line.
with open(os.path.join(share, "FILES.FAV"), "w") as f:
    f.write("/host/FM\n/host/GONE\n")
# M81b (#1762): the handler run 02 dispatches to, plus the two fixtures that
# make the decision observable — an image the registry opens, and a sound file
# that nothing on the system opens. GOVIEW.ELF is copied whole; a missing
# build is named here rather than surfacing as a refused launch.
view = os.path.join(".build", "go", "GOVIEW.ELF")
if not os.path.exists(view):
    sys.exit("GOVIEW.ELF missing (expected " + view + ") - build it first: "
             "bash tools/go/build-goview.sh")
shutil.copy(view, os.path.join(share, "GOVIEW.ELF"))
edit = os.path.join(".build", "go", "GOEDIT.ELF")
if not os.path.exists(edit):
    sys.exit("GOEDIT.ELF missing (expected " + edit + ") - build it first: "
             "bash tools/go/build-goedit.sh")
shutil.copy(edit, os.path.join(share, "GOEDIT.ELF"))
# Run 02 starts the app in its OWN directory (FM2) so run 01's seeded listing
# — and every assert pinned on its two entries — is untouched by this card.
# A real 4x4 QOI: header, QOI_OP_RGB per pixel, the 8-byte end marker. Only the
# first 16 bytes are sniffed, but the whole file must decode for GOVIEW to open
# it — the sniff is not the interesting half of this run.
W = H = 4
qoi = bytearray(b"qoif") + (W).to_bytes(4, "big") + (H).to_bytes(4, "big") + bytes([4, 0])
for y in range(H):
    for x in range(W):
        qoi += bytes([0xfe, 0x30 + 20 * x, 0x60 + 20 * y, 0x90])
qoi += bytes([0, 0, 0, 0, 0, 0, 0, 1])
om = os.path.join(share, "FM2")
os.makedirs(om, exist_ok=True)
pic = os.path.join(om, "PIC.QOI")
with open(pic, "wb") as f:
    f.write(bytes(qoi))
# OggS magic: an audio type the registry has no handler for, so the run can
# read the named refusal instead of only the happy path.
ogg = os.path.join(om, "SONG.OGG")
with open(ogg, "wb") as f:
    f.write(b"OggS\x00\x02" + bytes(58))
fm3 = os.path.join(share, "FM3")
os.makedirs(fm3, exist_ok=True)
readme = os.path.join(fm3, "README.TXT")
with open(readme, "w") as f:
    f.write("open-contract-text\n")
fm4 = os.path.join(share, "FM4")
os.makedirs(fm4, exist_ok=True)
with open(os.path.join(fm4, "NOTE.TXT"), "w") as f:
    f.write("trash-and-restore-exact\noriginal bytes stay intact\n")
# M81f (#1766): run 05's watched directory — one file at boot. LATE.TXT is
# written INTO the live share by the runner mid-run (--host-write-after),
# which is exactly the host-side mutation the feed must observe; it must not
# exist at boot, or the run proves nothing.
fm5 = os.path.join(share, "FM5")
os.makedirs(fm5, exist_ok=True)
base5 = os.path.join(fm5, "BASE.TXT")
with open(base5, "w") as f:
    f.write("watch-baseline\n")
if os.path.exists(os.path.join(fm5, "LATE.TXT")):
    sys.exit("FM5/LATE.TXT already staged - run 05 would prove nothing")
# M81d (#1764): run 06's one-file directory. NOTE.TXT is the leased path; the
# foreign live record itself is written in-guest by the app's fixture verb,
# which is what keeps the drill on the guest's own file ABI.
fm6 = os.path.join(share, "FM6")
os.makedirs(fm6, exist_ok=True)
note6 = os.path.join(fm6, "NOTE.TXT")
with open(note6, "w") as f:
    f.write("leased-file-body\nsecond line\n")
# M124b (#2581): run 09's pick-mode directory — one file so the typed-name
# pick is unambiguous (the multi-byte arrow path stays unreliable on the tty,
# so the leg types the name into the picker's path field instead).
fm8 = os.path.join(share, "FM8")
os.makedirs(fm8, exist_ok=True)
with open(os.path.join(fm8, "PICKME.TXT"), "w") as f:
    f.write("pick-me-please\n")
# M124d (#2583): run 10's context-menu directory — one text file so the
# right-click row, the submenu membership, and the launched read all pin
# to the same name. APPS.TXT itself is seeded by gate_seed_share_contents,
# so the opens= rows the menu decodes are the shipping manifest's.
fm9 = os.path.join(share, "FM9")
os.makedirs(fm9, exist_ok=True)
with open(os.path.join(fm9, "NOTES.TXT"), "w") as f:
    f.write("open-with-me\n")
# M125c (#2588): runs 07/08 — the session save/restore leg. FM7 holds one
# subdirectory to descend into (SUB7, two files so `j` provably moves the
# cursor onto DEEP2.TXT) plus a top-level file. The leg rides the Go seat,
# so GOTABWM.ELF is staged here alongside the app.
fm7 = os.path.join(share, "FM7")
sub7 = os.path.join(fm7, "SUB7")
os.makedirs(sub7, exist_ok=True)
with open(os.path.join(sub7, "DEEP1.TXT"), "w") as f:
    f.write("deep-one\n")
with open(os.path.join(sub7, "DEEP2.TXT"), "w") as f:
    f.write("deep-two\n")
with open(os.path.join(fm7, "A7.TXT"), "w") as f:
    f.write("a7\n")
wm = os.path.join(".build", "go", "GOTABWM.ELF")
if not os.path.exists(wm):
    sys.exit("GOTABWM.ELF missing (expected " + wm + ") - build it first: "
             "bash tools/go/build-gotabwm.sh")
shutil.copy(wm, os.path.join(share, "GOTABWM.ELF"))
# Runs 07/08 need the SEAT to be the scripted `exec GOTABWM.ELF`, not the
# kernel's wm=gotabwm autostart default (M59 #1298): an autostarted seat
# restores SESSION.TABS before the host share is staged for its re-exec,
# and the restore leg must read the file run 07 left — not a second seat
# that registers after the share is already up. go-wm-tabs seeds the same
# schema-v2 file for the same reason.
with open(os.path.join(share, "SETTINGS.TXT"), "w") as f:
    f.write("#v2\nwm=none\n")

print("staged GOFILES.ELF (%d bytes), GOEDIT.ELF (%d bytes), %s (%d bytes), "
      "%s (%d bytes), GOVIEW.ELF (%d bytes), %s (%d bytes), %s (%d bytes), "
      "%s (%d bytes), %s (%d bytes)" %
      (os.path.getsize(os.path.join(share, "GOFILES.ELF")),
       os.path.getsize(os.path.join(share, "GOEDIT.ELF")),
       known, os.path.getsize(known), inner, os.path.getsize(inner),
       os.path.getsize(os.path.join(share, "GOVIEW.ELF")),
       pic, os.path.getsize(pic), ogg, os.path.getsize(ogg),
       readme, os.path.getsize(readme), base5, os.path.getsize(base5)))
PY

# The chord batch, in full (17 strokes at the cv-input transport's fixed
# 0.25 s): enter the sorted-first dir SUB, come back up, use `j` to select
# KNOWN.TXT (dirs sort first), open the EMPTY rename prompt, type the new
# name one rune at a time, commit. Lowercase avoids any shift ambiguity in
# the HID chord table; `j` avoids the unreliable multi-byte arrow input path.
vgate_run 01 -- \
    --screen '$RUN_DIR/fileman-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script.txt' \
    --input-chords 'return,backspace,j,r,n,e,w,n,a,m,e,.,t,x,t,return' \
    --input-chords-after 'gofiles: ready' \
    --screenshot-after 'gofiles: renamed KNOWN.TXT -> newname.txt' \
    --script2 '$RUN_DIR/script2.txt' \
    --script2-after 'gofiles: renamed KNOWN.TXT -> newname.txt' \
    --script3 '$RUN_DIR/script3.txt' \
    --script3-after 'gofiles: settled after rename' \
    --script-expect 'gofiles OK' --timeout 240

# --- serial: the app ran, navigated, previewed, acted -----------------------
vgate_assert 01 serial-contains 'VirelaiOS kernel has seized control.'
vgate_assert 01 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 01 serial-contains 'gofiles: open id='
# The fullscreen declare is best-effort (tabapp doc): on the kernel
# desktop no TABWM exists to accept it, and the shim refuses honestly —
# the app keeps its native presentation.
vgate_assert 01 serial-contains 'gofiles: declare refused'
vgate_assert 01 serial-contains 'gofiles: attached'
vgate_assert 01 serial-contains 'gofiles: painted'
vgate_assert 01 serial-contains 'gofiles: ready'
vgate_assert 01 serial-contains 'gofiles: present'

# The window itself: native rect on the kernel desktop (dui from script2,
# fired at the rename barrier, so it describes the live window) — the
# charmhello dui row shape, plus the kernel's own blit counters showing the
# tty band was composited.
vgate_assert 01 serial-contains 'dui[4]: user user rect=32,32,512,384'

# First listing of the seeded dir: dirs-first order (SUB before KNOWN.TXT)
# and the M58a found-marker.
vgate_assert 01 serial-contains 'gofiles: list /host/FM n=2'
vgate_assert 01 serial-contains 'gofiles: entry SUB dir'
vgate_assert 01 serial-contains 'gofiles: entry KNOWN.TXT file'
vgate_assert 01 serial-contains 'gofiles: found KNOWN.TXT'
# #3348 (#1257): the staged filetype family paints the list rows too —
# SUB takes FT_FOLD's strip, KNOWN.TXT FT_TEXT's; the receipt counts the
# painted rows and re-emits on each re-list like the `list` markers it
# rides.
vgate_assert 01 serial-contains 'gofiles: list icon qoi n=2'

# Navigate: enter SUB (preview INNER.TXT), come back, select KNOWN.TXT.
vgate_assert 01 serial-contains 'gofiles: cd /host/FM/SUB'
vgate_assert 01 serial-contains 'gofiles: view INNER.TXT bytes='
vgate_assert 01 serial-contains 'gofiles: key return'
vgate_assert 01 serial-contains 'gofiles: key backspace'
vgate_assert 01 serial-contains 'gofiles: key j'
vgate_assert 01 serial-contains 'gofiles: view KNOWN.TXT bytes='

# Act: rename commits (the syscall returned) and the re-list shows the new
# name; the preview follows the renamed entry.
vgate_assert 01 serial-contains 'gofiles: renamed KNOWN.TXT -> newname.txt'
vgate_assert 01 serial-contains 'gofiles: list /host/FM n=2'
vgate_assert 01 serial-contains 'gofiles: entry newname.txt file'
vgate_assert 01 serial-contains 'gofiles: view newname.txt bytes='
vgate_assert 01 serial-contains 'gofiles: settled after rename'

# Clean teardown through the window-close path.
vgate_assert 01 serial-contains 'gofiles: close'
vgate_assert 01 serial-contains 'gofiles OK'
vgate_assert 01 serial-contains 'rx-go-fileman-ok'

# --- serial: the refusals that must NOT happen ------------------------------
vgate_assert 01 serial-absent 'gofiles: rename refused'
vgate_assert 01 serial-absent 'gofiles: list error'
vgate_assert 01 serial-absent 'gofiles: no /dev/tty'
vgate_assert 01 serial-absent 'gofiles: attach failed'
# M73i selection precedence: with ?1000/?1006 enabled, a plain pointer
# never falls through to kernel selection.
vgate_assert 01 serial-absent 'dui: term sel begin'
vgate_assert 01 serial-absent 'dui: term sel end'
vgate_assert 01 serial-absent '[EXC] parking:'
vgate_assert 01 serial-absent 'exited status=139'

# --- scanout: the preview pane's exact accent in the REAL framebuffer -------
# The barrier is the rename marker itself (printed AFTER its frame painted).
# At that frame the selection sits on newname.txt and its preview text —
# painted by the kernel's truecolour path at exactly (122,162,255) — is in
# the right pane; the selected-row background is (44,58,76). Tolerances
# The capture path shifts its tagged color space: source (122,162,255) is
# observed around (116,143,220). A bounded max-channel tolerance of 40 covers
# that measured shift; the ROI and minimum pixel count still require preview
# text ink, while the selection background remains a separate assertion.
vgate_assert 01 snapshot 'fileman-screen-after' <<'PY'
import struct, sys, zlib

d = open(sys.argv[1], "rb").read()
assert d[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG scanout"
pos = 8
idat = b""
w = h = ct = 0
while pos < len(d):
    n, typ = struct.unpack(">I4s", d[pos:pos + 8])
    chunk = d[pos + 8:pos + 8 + n]
    if typ == b"IHDR":
        w, h, depth, ct = struct.unpack(">IIBB", chunk[:10])
        assert depth == 8, "unexpected PNG depth"
    elif typ == b"IDAT":
        idat += chunk
    pos += 12 + n
assert (w, h) == (2560, 1440), "wanted 2560x1440 scanout, got %dx%d" % (w, h)
bpp = 4 if ct == 6 else 3
raw = zlib.decompress(idat)
stride = w * bpp
out = bytearray()
prev = bytearray(stride)
i = 0
for _ in range(h):
    filt = raw[i]
    i += 1
    row = bytearray(raw[i:i + stride])
    i += stride
    if filt == 1:
        for x in range(bpp, stride):
            row[x] = (row[x] + row[x - bpp]) & 0xff
    elif filt == 2:
        for x in range(stride):
            row[x] = (row[x] + prev[x]) & 0xff
    elif filt == 3:
        for x in range(stride):
            left = row[x - bpp] if x >= bpp else 0
            row[x] = (row[x] + ((left + prev[x]) >> 1)) & 0xff
    elif filt == 4:
        for x in range(stride):
            left = row[x - bpp] if x >= bpp else 0
            up = prev[x]
            up_left = prev[x - bpp] if x >= bpp else 0
            p = left + up - up_left
            pa, pb, pc = abs(p - left), abs(p - up), abs(p - up_left)
            pred = (left if pa <= pb and pa <= pc else up if pb <= pc else up_left)
            row[x] = (row[x] + pred) & 0xff
    out += row
    prev = row

# The capture is 2x Retina: the native 512x384 window at (32,32) occupies
# x=64..1088, y=64..832, and its client starts at y=96. Each 8x16 terminal
# cell is 16x32 capture pixels. listWidth(64)=28, the separator is col 28,
# and the preview starts at col 29 (x=528); its three fixture lines occupy
# rows 2..4 (y=160..256). The capture path blends glyph pixels, so the
# measured preview accent is counted within +/-24 of (122,162,255) there.
# The selected-row background band is (44,58,76).
accent = selbg = 0
for y in range(96, 96 + 736):
    for x in range(64, 64 + 1024):
        k = (y * w + x) * bpp
        r, g, b = out[k], out[k + 1], out[k + 2]
        if (
            528 <= x < 1088
            and 160 <= y < 256
            and max(abs(r - 122), abs(g - 162), abs(b - 255)) <= 40
        ):
            accent += 1
        if abs(r - 44) <= 6 and abs(g - 58) <= 6 and abs(b - 76) <= 6:
            selbg += 1
# #3348 (#1257): the icon strip on the unselected SUB row — body row 0 is
# screen row 2 (y=160..192), the strip cells cols 2..3 (x=96..128). The
# staged FT_FOLD raster's two-cell downsample means (112,82,48) and
# (106,78,47); the +-40 bound is the capture's hue-preserving shift, the
# same tolerance the accent assert keeps. Either half alone would prove
# the strip; the AND keeps it from passing on a flat band.
fold0 = fold1 = 0
for y in range(164, 188):
    for x in range(98, 126):
        k = (y * w + x) * bpp
        r, g, b = out[k], out[k + 1], out[k + 2]
        if x < 112 and max(abs(r - 112), abs(g - 82), abs(b - 48)) <= 40:
            fold0 += 1
        if x >= 112 and max(abs(r - 106), abs(g - 78), abs(b - 47)) <= 40:
            fold1 += 1
print("fileman scanout: preview-accent=%d sel-bg=%d fold=%d/%d" % (accent, selbg, fold0, fold1))
assert accent >= 40, "preview pane accent (122,162,255) absent from the client rect"
assert selbg >= 100, "selected-row background (44,58,76) absent from the client rect"
assert fold0 >= 100 and fold1 >= 100, "SUB row's FT_FOLD icon strip absent (the two painted cells)"
PY

# --- M81b (#1762): run 02, the OPEN dispatch -------------------------------
# Same app, same share, new boot — started in /host/FM2, a directory holding
# exactly the two files the decision turns on (PIC.QOI, SONG.OGG; the first is
# selected on arrival). The batch is two chords long:
#
#   o           the Open-with… list on PIC.QOI (three candidates: GOVIEW,
#               GOEDIT on the raw bytes, then M132b's reserved GOPAINT)
#   1           take the FIRST entry of that list → GOVIEW.ELF on PIC.QOI
#
# Two chords, and the launch is the last one. vi.Exec blocks while the kernel
# loads and maps a 1.2 MB image, and input that arrives inside that window is
# not guaranteed to reach the app (observed on the first run 02 attempt: the
# trailing chords were lost and the run ended on the expect timeout). The
# closing script fires on the launch marker — the last thing the app says.
#
# The refusal half of the decision (a type with no handler) is NOT here: it
# needs a second selection, and this run's value is proving the whole list ->
# choice -> launch chain in ONE frame-budget. `gofiles: open refused SONG.OGG
# type=audio` is pinned on the host instead (files/open_test.go:
# TestOpenFileRefusesATypeNothingOpens), and the UNKNOWN row of the go-selftest
# `mime` receipt is the class-B proof that unknown stays unhandled.
vgate_run 02 -- \
    --screen '$RUN_DIR/fileman-open-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script6.txt' \
    --input-chords 'o,1' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script4.txt' \
    --script2-after 'gofiles: open with PIC.QOI type=image candidates=3' \
    --script3 '$RUN_DIR/script5.txt' \
    --script3-after 'gofiles: open launched PIC.QOI handler=GOVIEW.ELF pid=' \
    --script-expect 'rx-go-fileman-open-ok' --timeout 240

# The app ran, and the listing this run acts on really held both new fixtures.
vgate_assert 02 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 02 serial-contains 'gofiles: list /host/FM2 n=2'
vgate_assert 02 serial-contains 'gofiles: entry PIC.QOI file'
vgate_assert 02 serial-contains 'gofiles: entry SONG.OGG file'

# Open with…: the candidate list is real (all three registered image
# handlers — GOVIEW, the GOEDIT raw-bytes fallback, and M132b's GOPAINT
# reservation) and the digit took the first entry of it.
vgate_assert 02 serial-contains 'gofiles: open with PIC.QOI type=image candidates=3'
vgate_assert 02 serial-contains 'gofiles: open chose PIC.QOI type=image handler=GOVIEW.ELF'

# The dispatch: the DECISION (model) and the OUTCOME (after vi.Exec returned).
vgate_assert 02 serial-contains 'gofiles: open launched PIC.QOI handler=GOVIEW.ELF pid='
# The second reporter: the image viewer really started and opened the file the
# manager named (GOVIEW's own marker prefix is `gview:`). There is no
# `exec: loaded GOVIEW.ELF` line to assert — that marker belongs to the
# MONITOR's exec builtin, and a guest-initiated vi.Exec never prints it
# (observed: only `gofiles: open launched … pid=<n>` and GOVIEW's own lines).
vgate_assert 02 serial-contains 'gview: open id='
vgate_assert 02 serial-contains 'gview: loaded PIC.QOI'

# Nothing may be launched for a type with no handler, and no launch may fail
# quietly: the SONG.OGG fixture is in the listing precisely so the run can
# prove nothing was dispatched to it.
vgate_assert 02 serial-absent 'gofiles: open file SONG.OGG'
vgate_assert 02 serial-absent 'gofiles: open launch refused'

vgate_assert 02 serial-contains 'rx-go-fileman-open-ok'

# --- M81b: the refusals that must NOT happen ------------------------------
vgate_assert 02 serial-absent 'gofiles: no /dev/tty'
vgate_assert 02 serial-absent 'gofiles: attach failed'
vgate_assert 02 serial-absent 'gofiles: list error'
vgate_assert 02 serial-absent 'exited status=139'

# --- M81c (#1763): GOFILES takes the shared default-open path ---------------
# Enter on a text file selects the same virelai/mime.Open resolver as GOSH's
# `open` builtin. The host builds and stages GOEDIT.ELF so a successful
# marker is backed by the handler actually reading the path.
vgate_run 03 -- \
    --screen '$RUN_DIR/fileman-default-open-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script7.txt' \
    --input-chords 'space,o' \
    --input-chords-after 'gofiles: ready' \
    --script3 '$RUN_DIR/script8.txt' \
    --script3-after 'goedit: present' \
    --script-expect 'rx-go-fileman-default-open-ok' --timeout 240

vgate_assert 03 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 03 serial-contains 'gofiles: list /host/FM3 n=1'
vgate_assert 03 serial-contains 'gofiles: quicklook README.TXT kind=text lines=1'
vgate_assert 03 serial-contains 'gofiles: open file README.TXT type=text handler=GOEDIT.ELF'
vgate_assert 03 serial-contains 'gofiles: open launched README.TXT handler=GOEDIT.ELF pid='
vgate_assert 03 serial-contains 'goedit: open id='
vgate_assert 03 serial-contains 'goedit: read /host/FM3/README.TXT n=19'
vgate_assert 03 serial-contains 'goedit: present'
vgate_assert 03 serial-contains 'dui close: closed=3'
vgate_assert 03 serial-contains 'dui close: closed=2'
vgate_assert 03 serial-contains 'rx-go-fileman-default-open-ok'
vgate_assert 03 serial-absent 'gofiles: open refused README.TXT'
vgate_assert 03 serial-absent 'gofiles: open launch refused'
vgate_assert 03 serial-absent '[EXC] parking:'
vgate_assert 03 serial-absent 'exited status=139'

# --- M81a (#1761): run 04, trash then restore -------------------------------
# Keep this independent of the newer default-open run 03. The one-file
# directory makes the move and restoration unambiguous; share-equals proves
# the original bytes came back exactly.
vgate_run 04 -- \
    --screen '$RUN_DIR/fileman-trash-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script10.txt' \
    --input-chords 'd,y,u' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script11.txt' \
    --script2-after 'gofiles: deleted NOTE.TXT trash=' \
    --script3 '$RUN_DIR/script12.txt' \
    --script3-after 'gofiles: restored NOTE.TXT trash=' \
    --script-expect 'rx-go-fileman-trash-ok' --timeout 240

vgate_assert 04 serial-contains 'gofiles: delete arm NOTE.TXT'
vgate_assert 04 serial-contains 'gofiles: deleted NOTE.TXT trash='
vgate_assert 04 serial-contains 'gofiles: restored NOTE.TXT trash='
vgate_assert 04 serial-contains 'gofiles: list /host/FM4 n=1'
vgate_assert 04 serial-contains 'gofiles: entry NOTE.TXT file'
vgate_assert 04 serial-contains 'rx-go-fileman-trash-ok'
vgate_assert 04 share-equals FM4/NOTE.TXT fm4.expected
vgate_assert 04 share-contains RECENT/LOG.TXT '|delete|'
vgate_assert 04 share-contains RECENT/LOG.TXT '|restore|'
vgate_assert 04 serial-absent 'gofiles: delete refused NOTE.TXT rc='
vgate_assert 04 serial-absent 'gofiles: restore refused rc='
vgate_assert 04 serial-absent 'exited status=139'

# --- M81f (#1766): run 05, the change feed ----------------------------------
# GOFILES in /host/FM5 with no chords typed at all: the watch is armed from
# the app's IDLE loop (first poll takes the baseline listing and prints
# `gofiles: watch armed`), the runner mutates the share macOS-side when that
# marker appears, and the feed must name the mutation on a later poll with
# the refreshed listing behind it. No input path is involved — the proof is
# that the app learned about a change it did not cause.
vgate_run 05 -- \
    --screen '$RUN_DIR/fileman-watch-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script13.txt' \
    --host-write 'FM5/LATE.TXT' \
    --host-write-content 'host wrote this line mid-boot' \
    --host-write-after 'gofiles: watch armed' \
    --script3 '$RUN_DIR/script15.txt' \
    --script3-after 'gofiles: watch created LATE.TXT' \
    --script-expect 'rx-go-fileman-watch-ok' --timeout 240

# The app ran, armed the feed, and the runner really mutated the share.
vgate_assert 05 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 05 serial-contains 'gofiles: list /host/FM5 n=1'
vgate_assert 05 serial-contains 'gofiles: watch armed'
vgate_assert 05 output-contains 'HOST-WRITE: wrote FM5/LATE.TXT'
vgate_assert 05 share-contains FM5/LATE.TXT 'host wrote this line mid-boot'

# The feed observed it: the event marker, then the refreshed listing that
# backs it (the two-entry dir with LATE.TXT among them).
vgate_assert 05 serial-contains 'gofiles: watch created LATE.TXT'
vgate_assert 05 serial-contains 'gofiles: list /host/FM5 n=2'
vgate_assert 05 serial-contains 'gofiles: entry BASE.TXT file size='
vgate_assert 05 serial-contains 'gofiles: entry LATE.TXT file size='
vgate_assert 05 serial-contains 'rx-go-fileman-watch-ok'

# The refusals that must NOT happen: the watch never fires a path-gone (the
# dir stays put), the mutation never fails, and the listing never errors.
vgate_assert 05 serial-absent 'gofiles: watch path gone'
vgate_assert 05 serial-absent 'gofiles: list error'
vgate_assert 05 serial-absent '[EXC] parking:'
vgate_assert 05 serial-absent 'exited status=139'

# --- M81d (#1764): run 06, the leased file is not deletable -----------------
# GOFILES in /host/FM6 with a foreign LIVE lease standing on NOTE.TXT (the
# fixture verb writes it before the TUI starts, and names it on the console).
# One chord batch: `d` arms the confirm, `y` commits — the op refuses with the
# EAGAIN row instead of trashing the file out from under its holder.
vgate_run 06 -- \
    --screen '$RUN_DIR/fileman-lease-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script16.txt' \
    --input-chords 'd,y' \
    --input-chords-after 'gofiles: ready' \
    --script3 '$RUN_DIR/script17.txt' \
    --script3-after 'gofiles: delete refused NOTE.TXT rc=-11' \
    --script-expect 'rx-go-fileman-lease-ok' --timeout 240

# The app ran, the fixture record is on the share's contract path, and the
# listing this run acts on really held the leased file.
vgate_assert 06 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 06 serial-contains 'gofiles: lease fixture /host/FM6/NOTE.TXT'
vgate_assert 06 serial-contains 'gofiles: list /host/FM6 n=1'
vgate_assert 06 serial-contains 'gofiles: entry NOTE.TXT file'

# The refusal: the confirmed delete reports the lease row (-ErrEAGAIN = -11).
vgate_assert 06 serial-contains 'gofiles: delete arm NOTE.TXT'
vgate_assert 06 serial-contains 'gofiles: delete refused NOTE.TXT rc=-11'
vgate_assert 06 serial-contains 'rx-go-fileman-lease-ok'
# Nothing may be trashed behind the refusal, and nothing may be restored.
vgate_assert 06 serial-absent 'gofiles: deleted NOTE.TXT'
vgate_assert 06 serial-absent 'gofiles: restore refused'
vgate_assert 06 serial-absent 'gofiles: no /dev/tty'
vgate_assert 06 serial-absent '[EXC] parking:'
vgate_assert 06 serial-absent 'exited status=139'

# The load-bearing assert: NOTE.TXT still holds its exact seeded bytes — the
# delete never reached the trash, so the holder's next save cannot resurrect
# a file the user deleted.
vgate_assert 06 python <<'PY'
import os
share = os.environ["VG_SHARE"]
path = os.path.join(share, "FM6", "NOTE.TXT")
want = b"leased-file-body\nsecond line\n"
got = open(path, "rb").read()
if got != want:
    print("LEASED FILE WAS MUTATED: got %r want %r" % (got, want))
    raise SystemExit(1)
print("leased file verified untouched on the host (%d bytes)" % len(got))
PY

# --- M125c (#2588): run 07, session SAVE on the snapshot chord -------------
# The same app under the Go seat (the go-wm-tabs run 12 shape): GOFILES
# descends into FM7/SUB7, moves the cursor onto DEEP2.TXT, flips to the
# full-width list view and name sort — so all five serialized fields are
# non-trivial — then ctrl-shift-s. The seat posts the kind-20 ask, the app
# stages `u8 fmtver | u16 pathLen | path | u16 sel | u16 top | u8 view |
# u8 sort` at the rendezvous file and posts the request; the seat stores
# the blob on the tab's SESSION.TABS record. The trailer is asserted
# byte-level: AS magic, appver=1, and every field decoded back.
vgate_file script-07.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
vf rm SNAPSHOT.BUNDLE
wm
exec GOTABWM.ELF
EOF

vgate_file script2-07.txt <<'EOF'
dui focus 0
exec GOFILES.ELF /host/FM7
EOF

vgate_file script3-07.txt <<'EOF'
wm
dui
echo rx-go-fileman-state-save-ok
EOF

vgate_run 07 -- \
    --screen '$RUN_DIR/fileman-state-screen' \
    --via-virtio \
    --script '$RUN_DIR/script-07.txt' \
    --script2 '$RUN_DIR/script2-07.txt' \
    --script2-after 'gotabwm: win focus' \
    --input-chords 'return,j,tab,s,ctrl-shift-s' \
    --input-chords-after 'gofiles: ready' \
    --script3 '$RUN_DIR/script3-07.txt' \
    --script3-after 'gotabwm: snapshot saved' \
    --script-expect 'rx-go-fileman-state-save-ok' --timeout 300

vgate_assert 07 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 07 serial-contains 'gotabwm: registered'
vgate_assert 07 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 07 serial-contains 'gofiles: declare accepted'
# A fresh tab honestly has no stored state — no restore marker may print.
vgate_assert 07 serial-absent 'gofiles: state restored'
vgate_assert 07 serial-absent 'gofiles: state refused'
# The navigation and the two mode chords all landed.
vgate_assert 07 serial-contains 'gofiles: cd /host/FM7/SUB7'
vgate_assert 07 serial-contains 'gofiles: view DEEP2.TXT'
vgate_assert 07 serial-contains 'gofiles: viewmode list'
vgate_assert 07 serial-contains 'gofiles: sort name'
# The SEAT's half: the snapshot chord asked the bound tab; the app staged
# 23 bytes at appver 1 (ver 1 + u16 len + 14-byte path + u16 sel + u16 top
# + view + sort) and the seat stored + republished the session carrying it.
vgate_assert 07 serial-contains 'gotabwm: state ask id='
vgate_assert 07 serial-contains 'gotabwm: state save id='
vgate_assert 07 serial-contains 'len=23 ver=1'
vgate_assert 07 serial-contains 'gofiles: state save /host/FM7/SUB7 sel=1 top=0 view=1 sort=1 len=23'
vgate_assert 07 serial-contains 'gotabwm: snapshot saved '
vgate_assert 07 serial-absent 'gotabwm: state drop'
# Byte-level on the share: the .tabs v2 AS trailer framing and the blob's
# own five fields — byte identity is the card's claim, not a checksum.
vgate_assert 07 python <<'PY'
import os, sys
b = open(os.path.join(os.environ["VG_SHARE"], "SESSION.TABS"), "rb").read()
if b[0] != 2 or b[2] != 1:
    sys.exit("SESSION.TABS header ver=%d count=%d" % (b[0], b[2]))
off = 6 + 69
if len(b) < off + 6 + 8 + 23:
    sys.exit("SESSION.TABS too short for a state trailer: %d" % len(b))
if b[off:off+2] != b"AS" or b[off+2] != 1 or b[off+3] != 1:
    sys.exit("app_state header %r" % b[off:off+6])
ent = b[off+6:off+14]
if ent[0] != 0 or ent[1] != 1:
    sys.exit("app_state entry index=%d appver=%d" % (ent[0], ent[1]))
ln = int.from_bytes(ent[4:8], "little")
blob = b[off+14:off+14+ln]
# GOFILES blob v1: u8 fmtver | u16 pathLen LE | path | u16 sel LE |
# u16 top LE | u8 view | u8 sort.
if len(blob) != 23 or blob[0] != 1:
    sys.exit("blob len=%d fmtver=%d" % (len(blob), blob[0] if blob else -1))
plen = int.from_bytes(blob[1:3], "little")
path = blob[3:3 + plen].decode()
o = 3 + plen
sel = int.from_bytes(blob[o:o+2], "little")
top = int.from_bytes(blob[o+2:o+4], "little")
view, sort = blob[o+4], blob[o+5]
if path != "/host/FM7/SUB7":
    sys.exit("saved cwd %r is not where the gate navigated" % path)
if sel != 1 or top != 0 or view != 1 or sort != 1:
    sys.exit("saved fields sel=%d top=%d view=%d sort=%d "
             "want 1/0/1/1" % (sel, top, view, sort))
print("SESSION.TABS app_state: idx=0 appver=1 len=%d cwd=%s sel=%d top=%d "
      "view=list sort=name" % (ln, path, sel, top))
PY
vgate_assert 07 serial-contains 'rx-go-fileman-state-save-ok'
vgate_assert 07 serial-absent '[EXC] parking:'
vgate_assert 07 serial-absent 'exited status=139'

# --- M125c (#2588): run 08, the RESTORE half -------------------------------
# A FRESH boot on the share run 07 left: the seat loads SESSION.TABS,
# re-execs GOFILES.ELF (no argv — the recorded row carries only the bin),
# and the app's restore_state request gets the blob back byte-intact.
# The proof is the app's own verdicts: `state restored /host/FM7/SUB7`
# names the cwd, `sel=1` the cursor — visible again as the DEEP2.TXT
# preview — and view=1 sort=1 the two mode bytes.
vgate_file script-08.txt <<'EOF'
set GOMAXPROCS=1
vf rm SNAPSHOT.BUNDLE
wm
exec GOTABWM.ELF
EOF

vgate_file script2-08.txt <<'EOF'
dui focus 0
EOF

vgate_file script3-08.txt <<'EOF'
wm
dui
echo rx-go-fileman-state-restore-ok
EOF

vgate_run 08 -- \
    --screen '$RUN_DIR/fileman-restore-screen' \
    --via-virtio \
    --script '$RUN_DIR/script-08.txt' \
    --script2 '$RUN_DIR/script2-08.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-08.txt' \
    --script3-after 'gofiles: state restored' \
    --script-expect 'rx-go-fileman-state-restore-ok' --timeout 300

vgate_assert 08 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 08 serial-contains 'gotabwm: registered'
vgate_assert 08 serial-contains 'gotabwm: session load n=1 mode=restore'
vgate_assert 08 serial-contains 'gotabwm: session reexec n=1'
vgate_assert 08 serial-contains 'gotabwm: session exec GOFILES.ELF'
vgate_assert 08 serial-contains 'gotabwm: session live n=1'
vgate_assert 08 serial-contains 'gofiles: declare accepted'
# The seat staged the stored blob for the re-exec'd tab and the app's own
# decode applied it — the full protocol leg.
vgate_assert 08 serial-contains 'gotabwm: state restore id='
vgate_assert 08 serial-contains 'len=23 ver=1'
vgate_assert 08 serial-contains 'gofiles: state restored /host/FM7/SUB7 sel=1 top=0 view=1 sort=1'
# cwd restored: the first listing is the descended directory, and the
# cursor is back on DEEP2.TXT (the preview names the selected entry).
vgate_assert 08 serial-contains 'gofiles: list /host/FM7/SUB7 n=2'
vgate_assert 08 serial-contains 'gofiles: view DEEP2.TXT'
vgate_assert 08 serial-contains 'gofiles: ready'
vgate_assert 08 serial-absent 'gofiles: state refused'
# No fallback: the saved cwd still exists, so `state cwd` must not print.
vgate_assert 08 serial-absent 'gofiles: state cwd '
vgate_assert 08 serial-absent 'gotabwm: state drop'
vgate_assert 08 serial-contains 'rx-go-fileman-state-restore-ok'
vgate_assert 08 serial-absent '[EXC] parking:'
vgate_assert 08 serial-absent 'exited status=139'

# M124b (#2581) adds run 09: the pick mode — `exec GOFILES.ELF pick /host/FM8`
# runs the shared appkit.FilePicker over the bound tty instead of the
# file-manager model. Typed runes land in the picker's path field (the only
# single-byte-input leg the tty transport keeps honest — there is no `j`
# here, the field IS the move); Return resolves the name against the
# picker's cwd, the picked path prints as the serial receipt the invoker
# reads, and the app exits through the same shutdown as the manager.
vgate_run 09 -- \
    --screen '$RUN_DIR/fileman-pick-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script18.txt' \
    --input-chords 'P,I,C,K,M,E,.,T,X,T,return' \
    --input-chords-after 'gofiles: pick mode ' \
    --script2 '$RUN_DIR/script19.txt' \
    --script2-after 'gofiles: picked /host/FM8/PICKME.TXT' \
    --script-expect 'rx-go-fileman-pick-ok' --timeout 240

vgate_assert 09 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 09 serial-contains 'gofiles: attached'
vgate_assert 09 serial-contains 'gofiles: pick mode /host/FM8'
vgate_assert 09 serial-contains 'gofiles: repainted'
vgate_assert 09 serial-contains 'gofiles: picked /host/FM8/PICKME.TXT'
vgate_assert 09 serial-contains 'gofiles: close'
vgate_assert 09 serial-contains 'gofiles OK'
vgate_assert 09 serial-contains 'rx-go-fileman-pick-ok'
vgate_assert 09 serial-absent 'gofiles: pick cancel'
vgate_assert 09 serial-absent 'gofiles: list error'
vgate_assert 09 serial-absent '[EXC] parking:'
vgate_assert 09 serial-absent 'exited status=139'

# --- M124d (#2583): run 10, the right-click Open With… submenu -----------
# GOFILES in /host/FM9 on the kernel desktop (the run 01–06 shape: no
# seat, window at 32,32, client origin y=48, SGR cell 8x16). The gesture
# is one --pointer-virtio sequence of three clicks:
#
#   40,88,rc    right-click NOTES.TXT's row (list row 0 = SGR row 3, so
#               the app reports `mouse b=2` and arms the menu anchored at
#               the clicked cell)
#   68,104,c    left-click the plate's "Open With…" row (top item 1 → SGR
#               row 4) — descends into the opens= submenu
#   172,120,c   left-click the submenu's second row (GOEDIT.ELF, marked
#               "(default)" — the registry's text handler)
#
# The proof is the pair of markers every open leg carries — the DECISION
# (`open chose … handler=GOEDIT.ELF`, which the menu emits for a manifest
# pick exactly as the `o` list does for a registry pick) and the OUTCOME
# (`open launched … pid=` after vi.Exec returned) — plus GOEDIT's own
# `goedit: read` of the file the menu handed it. The menu's own markers
# name the mime spelling opens= matched (text/plain) and the candidate
# count (NOTE.ELF + GOEDIT.ELF, the manifest's two opens=text rows).
vgate_run 10 -- \
    --screen '$RUN_DIR/fileman-openwith-screen' \
    --via-virtio \
    --script '$RUN_DIR/script-10.txt' \
    --pointer-virtio '40,88,rc;68,104,c;172,120,c' \
    --pointer-virtio-after 'gofiles: ready' \
    --script3 '$RUN_DIR/script3-10.txt' \
    --script3-after 'gofiles: open launched NOTES.TXT handler=GOEDIT.ELF pid=' \
    --script-expect 'rx-go-fileman-openwith-ok' --timeout 300

vgate_assert 10 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 10 serial-contains 'gofiles: list /host/FM9 n=1'
vgate_assert 10 serial-contains 'gofiles: entry NOTES.TXT file'

# The right-press arrived as SGR button 2 and armed the menu on the row.
# (M123d run 13 appends a third opens=text row — MISSING.ELF — and M132b's
# GOSHEET reservation adds a fourth, so apps= and candidates= count them;
# the clicked row is unchanged — GOEDIT sits second regardless.)
vgate_assert 10 serial-contains 'gofiles: mouse b=2'
vgate_assert 10 serial-contains 'gofiles: menu NOTES.TXT mime=text/plain apps=4'

# The submenu: the opens=text manifest rows, and the descent named the
# candidate count.
vgate_assert 10 serial-contains 'gofiles: menu openwith NOTES.TXT mime=text/plain candidates=4'

# The pick and the launch: decision marker, outcome marker, and GOEDIT's
# own report that it read the file the menu named.
vgate_assert 10 serial-contains 'gofiles: open chose NOTES.TXT type=text handler=GOEDIT.ELF'
vgate_assert 10 serial-contains 'gofiles: open launched NOTES.TXT handler=GOEDIT.ELF pid='
vgate_assert 10 serial-contains 'goedit: open id='
vgate_assert 10 serial-contains 'goedit: read /host/FM9/NOTES.TXT n=13'

# Clean teardown: both windows close through dui, the run marker prints.
vgate_assert 10 serial-contains 'dui close: closed=3'
vgate_assert 10 serial-contains 'dui close: closed=2'
vgate_assert 10 serial-contains 'rx-go-fileman-openwith-ok'

# The refusals that must NOT happen: no launch refusal, no dismiss after
# the pick (a `menu closed` would mean a press missed the plate), and the
# menu must not fall through to the list underneath.
vgate_assert 10 serial-absent 'gofiles: open launch refused'
vgate_assert 10 serial-absent 'gofiles: menu closed'
vgate_assert 10 serial-absent 'gofiles: open file NOTES.TXT'
vgate_assert 10 serial-absent '[EXC] parking:'
vgate_assert 10 serial-absent 'exited status=139'

# --- M123b (#2576) run 11: the empty listing's shared empty state ----------
# GOFILES boots on FME, a directory with no entries: the list pane renders
# the shared widgets.EmptyState (icon, headline, chord hints) through the
# kit's Lines form instead of bare rows, and the model emits
# `gofiles: empty <path>` with the list marker family — markers flush only
# after the frame they describe is painted, so the serial line is itself
# the render receipt. The screenshot then counts the hint ink (120,130,144)
# in the body's middle band, where nothing else on an empty listing paints.
vgate_file script-11.txt <<'EOS'
exec GOFILES.ELF /host/FME
EOS

vgate_file script2-11.txt <<'EOS'
dui close 2
echo rx-go-fileman-empty-ok
EOS

vgate_setup_python <<'PY'
import os, sys
share = os.environ.get("VG_SHARE") or os.path.join(os.environ["RUN_DIR"], "share")
fme = os.path.join(share, "FME")
os.makedirs(fme, exist_ok=True)
if os.listdir(fme):
    sys.exit("FME must be empty - the leg renders the zero-entry listing")
print("staged empty dir FME")
PY

vgate_run 11 -- \
    --screen '$RUN_DIR/fileman-empty-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script-11.txt' \
    --screenshot-after 'gofiles: empty /host/FME' \
    --script2 '$RUN_DIR/script2-11.txt' \
    --script2-after 'gofiles: empty /host/FME' \
    --script-expect 'rx-go-fileman-empty-ok' --timeout 240

vgate_assert 11 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 11 serial-contains 'gofiles: list /host/FME n=0'
vgate_assert 11 serial-contains 'gofiles: empty /host/FME'
vgate_assert 11 serial-contains 'gofiles: ready'
vgate_assert 11 serial-contains 'rx-go-fileman-empty-ok'
vgate_assert 11 serial-absent 'gofiles: list error'
vgate_assert 11 serial-absent '[EXC] parking:'
vgate_assert 11 serial-absent 'exited status=139'

# The scanout: 2x capture, window client x=64..1088 y=96..832, cell 16x32.
# The empty state's centred stack lands in body rows 9..13 -> y=384..544 of
# the capture, list pane x=64..512 (64-col grid, 45% pane). The hint rows
# are the only dim (120,130,144) paint in that band on an empty listing.
vgate_assert 11 snapshot 'fileman-empty-screen-after' <<'PY'
import struct, sys, zlib

d = open(sys.argv[1], "rb").read()
assert d[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG scanout"
pos = 8
idat = b""
w = h = ct = 0
while pos < len(d):
    n, typ = struct.unpack(">I4s", d[pos:pos + 8])
    chunk = d[pos + 8:pos + 8 + n]
    if typ == b"IHDR":
        w, h, depth, ct = struct.unpack(">IIBB", chunk[:10])
        assert depth == 8
    elif typ == b"IDAT":
        idat += chunk
    pos += 12 + n
bpp = 4 if ct == 6 else 3
raw = zlib.decompress(idat)
stride = w * bpp
out = bytearray()
prev = bytearray(stride)
i = 0
for _ in range(h):
    filt = raw[i]
    i += 1
    row = bytearray(raw[i:i + stride])
    i += stride
    if filt == 1:
        for x in range(bpp, stride):
            row[x] = (row[x] + row[x - bpp]) & 0xff
    elif filt == 2:
        for x in range(stride):
            row[x] = (row[x] + prev[x]) & 0xff
    elif filt == 3:
        for x in range(stride):
            left = row[x - bpp] if x >= bpp else 0
            row[x] = (row[x] + ((left + prev[x]) >> 1)) & 0xff
    elif filt == 4:
        for x in range(stride):
            left = row[x - bpp] if x >= bpp else 0
            up = prev[x]
            up_left = prev[x - bpp] if x >= bpp else 0
            p = left + up - up_left
            pa, pb, pc = abs(p - left), abs(p - up), abs(p - up_left)
            pred = (left if pa <= pb and pa <= pc else up if pb <= pc else up_left)
            row[x] = (row[x] + pred) & 0xff
    out += row
    prev = row

dim = 0
for y in range(384, 544):
    for x in range(64, 512):
        k = (y * w + x) * bpp
        if max(abs(out[k] - 120), abs(out[k+1] - 130), abs(out[k+2] - 144)) <= 40:
            dim += 1
print("fileman empty leg: hint-ink pixels=%d" % dim)
assert dim >= 30, "empty-state hint ink absent from the list pane's body band"
PY

# --- M123d (#2578) run 12: rename conflict -> banner -> Replace/Cancel ----
# GOFILES boots on FMR (three plain files): a rename onto an existing name
# raises the shared error banner on the status row — the DECISION marker
# `gofiles: banner rename known.txt exists` rides pending, so it lands only
# after the frame that shows the strip. `1` runs Replace (the incumbent
# goes to TRASH, the held rename lands: `gofiles: banner act replace` +
# `gofiles: renamed`); a second conflict answered with `2` is the Cancel
# arm (`gofiles: banner act cancel`, nothing moved). The screenshot at the
# first banner marker counts the warn ink (255,200,80) in the status band —
# row 21 of the 64x23 grid -> y=768..800 of the 2x capture.
vgate_file script-12.txt <<'EOS'
exec GOFILES.ELF /host/FMR
EOS

vgate_file script2-12.txt <<'EOS'
dui close 2
echo rx-go-fileman-banner-ok
EOS

vgate_setup_python <<'PY'
import os
share = os.environ.get("VG_SHARE") or os.path.join(os.environ["RUN_DIR"], "share")
fmr = os.path.join(share, "FMR")
os.makedirs(fmr, exist_ok=True)
for name in ("known.txt", "other.txt", "third.txt"):
    with open(os.path.join(fmr, name), "w") as f:
        f.write(name + "\n")
print("staged FMR with three files")
PY

vgate_run 12 -- \
    --screen '$RUN_DIR/fileman-banner-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script-12.txt' \
    --input-chords 'j,r,k,n,o,w,n,.,t,x,t,return,1,r,k,n,o,w,n,.,t,x,t,return,2' \
    --input-chords-after 'gofiles: ready' \
    --screenshot-after 'gofiles: banner rename known.txt exists' \
    --script2 '$RUN_DIR/script2-12.txt' \
    --script2-after 'gofiles: banner act cancel' \
    --script-expect 'rx-go-fileman-banner-ok' --timeout 240

vgate_assert 12 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 12 serial-contains 'gofiles: list /host/FMR n=3'
vgate_assert 12 serial-contains 'gofiles: rename refused other.txt -> known.txt exists'
vgate_assert 12 serial-contains 'gofiles: banner rename known.txt exists'
vgate_assert 12 serial-contains 'gofiles: banner act replace known.txt'
vgate_assert 12 serial-contains 'gofiles: renamed other.txt -> known.txt'
# The second conflict's Cancel arm: refused pair named, act marker, and no
# second rename may have landed (third.txt still stands).
vgate_assert 12 serial-contains 'gofiles: rename refused third.txt -> known.txt exists'
vgate_assert 12 serial-contains 'gofiles: banner act cancel'
vgate_assert 12 serial-contains 'gofiles: entry third.txt file'
vgate_assert 12 serial-contains 'rx-go-fileman-banner-ok'
vgate_assert 12 serial-absent 'gofiles: renamed third.txt'
vgate_assert 12 serial-absent '[EXC] parking:'
vgate_assert 12 serial-absent 'exited status=139'

vgate_assert 12 snapshot 'fileman-banner-screen-after' <<'PY'
import struct, sys, zlib

d = open(sys.argv[1], "rb").read()
assert d[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG scanout"
pos = 8
idat = b""
w = h = ct = 0
while pos < len(d):
    n, typ = struct.unpack(">I4s", d[pos:pos + 8])
    chunk = d[pos + 8:pos + 8 + n]
    if typ == b"IHDR":
        w, h, depth, ct = struct.unpack(">IIBB", chunk[:10])
        assert depth == 8
    elif typ == b"IDAT":
        idat += chunk
    pos += 12 + n
bpp = 4 if ct == 6 else 3
raw = zlib.decompress(idat)
stride = w * bpp
out = bytearray()
prev = bytearray(stride)
i = 0
for _ in range(h):
    filt = raw[i]
    i += 1
    row = bytearray(raw[i:i + stride])
    i += stride
    if filt == 1:
        for x in range(bpp, stride):
            row[x] = (row[x] + row[x - bpp]) & 0xff
    elif filt == 2:
        for x in range(stride):
            row[x] = (row[x] + prev[x]) & 0xff
    elif filt == 3:
        for x in range(stride):
            left = row[x - bpp] if x >= bpp else 0
            row[x] = (row[x] + ((left + prev[x]) >> 1)) & 0xff
    elif filt == 4:
        for x in range(stride):
            left = row[x - bpp] if x >= bpp else 0
            up = prev[x]
            up_left = prev[x - bpp] if x >= bpp else 0
            p = left + up - up_left
            pa, pb, pc = abs(p - left), abs(p - up), abs(p - up_left)
            pred = (left if pa <= pb and pa <= pc else up if pb <= pc else up_left)
            row[x] = (row[x] + pred) & 0xff
    out += row
    prev = row

# The banner takeover paints the status row in colWarn (255,96,96) — the
# strip's own ink, not the idle status line's amber. ±48: the glyphs are
# thin antialiased strokes, so the shoulders blend toward the dark field.
warn = 0
for y in range(768, 800):
    for x in range(64, 1088):
        k = (y * w + x) * bpp
        if max(abs(out[k] - 255), abs(out[k+1] - 96), abs(out[k+2] - 96)) <= 48:
            warn += 1
print("fileman banner leg: warn-ink pixels=%d" % warn)
assert warn >= 20, "banner text absent from the status band"
PY

# --- M123d (#2578) run 13: exec refusal -> banner --------------------------
# A staged APPS.TXT tail row names a handler binary that does not exist:
# MISSING.ELF accepts opens=text, so the right-click Open With… submenu
# offers "Missing App" as its third row; picking it is a REAL vi.Exec
# refusal (ENOENT) — `gofiles: open launch refused` then the in-app
# `gofiles: banner exec MISSING.ELF refused:` strip, dismissed by Escape
# (`gofiles: banner act dismiss`). The manifest append is additive: the
# real rows still serve run 10's leg (its candidate count moves 2 -> 3).
vgate_file script-13.txt <<'EOS'
exec GOFILES.ELF /host/FMX
EOS

vgate_file script2-13.txt <<'EOS'
dui close 2
echo rx-go-fileman-execrefusal-ok
EOS

vgate_setup_python <<'PY'
import os
share = os.environ.get("VG_SHARE") or os.path.join(os.environ["RUN_DIR"], "share")
fmx = os.path.join(share, "FMX")
os.makedirs(fmx, exist_ok=True)
with open(os.path.join(fmx, "NOTES.TXT"), "w") as f:
    f.write("hi from fmx\n")
# The bogus handler row: v=2 schema, opens=text — appended to the manifest
# gate-run seeded, so the real roster rows still serve the other legs.
apps = os.path.join(share, "APPS.TXT")
with open(apps) as f:
    body = f.read()
if "MISSING.ELF" not in body:
    if not body.endswith("\n"):
        body += "\n"
    body += "MISSING.ELF | Missing App | x | dock=false | v=2 | opens=text\n"
    with open(apps, "w") as f:
        f.write(body)
print("staged FMX + MISSING.ELF manifest row")
PY

# The gesture is pointer + chords: the right-press arms the menu on
# NOTES.TXT's row (40,88 = list row 0, the run 10 geometry), then the
# keyboard walks it — down to "Open With…", right descends, three downs
# land on the last row (MISSING.ELF — M132b's GOSHEET reservation sits a
# row above it), return commits the exec, and escape dismisses the
# refusal banner once it stands. Driving the submenu by keys instead of
# a third pixel click keeps the leg honest about WHAT it proves: the
# refusal, not the plate geometry.
vgate_run 13 -- \
    --screen '$RUN_DIR/fileman-execrefusal-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script-13.txt' \
    --pointer-virtio '40,88,rc' \
    --pointer-virtio-after 'gofiles: ready' \
    --input-chords 'down,right,down,down,down,return,escape' \
    --input-chords-after 'gofiles: menu NOTES.TXT mime=text/plain' \
    --script2 '$RUN_DIR/script2-13.txt' \
    --script2-after 'gofiles: banner act dismiss' \
    --script-expect 'rx-go-fileman-execrefusal-ok' --timeout 300

vgate_assert 13 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 13 serial-contains 'gofiles: list /host/FMX n=1'
vgate_assert 13 serial-contains 'gofiles: mouse b=2'
# Four opens=text rows now: NOTE.ELF, GOEDIT.ELF, M132b's GOSHEET
# reservation, and the staged MISSING.ELF.
vgate_assert 13 serial-contains 'gofiles: menu NOTES.TXT mime=text/plain apps=4'
vgate_assert 13 serial-contains 'gofiles: menu openwith NOTES.TXT mime=text/plain candidates=4'
vgate_assert 13 serial-contains 'gofiles: open chose NOTES.TXT type=text handler=MISSING.ELF'
vgate_assert 13 serial-contains 'gofiles: open launch refused NOTES.TXT handler=MISSING.ELF'
vgate_assert 13 serial-contains 'gofiles: banner exec MISSING.ELF refused:'
vgate_assert 13 serial-contains 'gofiles: banner act dismiss'
vgate_assert 13 serial-contains 'rx-go-fileman-execrefusal-ok'
vgate_assert 13 serial-absent 'gofiles: open launched NOTES.TXT handler=MISSING.ELF'
vgate_assert 13 serial-absent '[EXC] parking:'
vgate_assert 13 serial-absent 'exited status=139'

# --- M121c (#2566) run 14: the '?' chord-hint overlay ----------------------
# A bare '?' rune opens the registry-fed overlay inside GOFILES's own ANSI
# frame; Esc hands the keyboard back to the list. n= is the row count:
# no GOFILES app rows + the seat's globals + the kernel terminal chrome
# (a tty-bound window answers those chords too) — 49 rows as of
# M132b's manifest/mime/clipboard additions. The `hints row` lines are
# the serial-readable copy of the plate, pinned against the shipped table.
vgate_file script-14.txt <<'EOFX'
exec GOFILES.ELF /host/FM
EOFX

vgate_file script3-14.txt <<'EOFX'
dui close 2
echo rx-go-fileman-hints-ok
EOFX

vgate_run 14 -- \
    --screen '$RUN_DIR/fileman-screen-14' \
    --input --via-virtio \
    --script '$RUN_DIR/script-14.txt' \
    --input-chords '?,escape,q' \
    --input-chords-after 'gofiles: ready' \
    --script-expect 'gofiles OK' --timeout 240

vgate_assert 14 serial-contains 'gofiles: ready'
vgate_assert 14 serial-contains 'gofiles: hints n=59'
vgate_assert 14 serial-contains 'gofiles: hints row ctrl+shift+p summon the command palette'
vgate_assert 14 serial-contains 'gofiles: hints row ctrl+shift+c copy the terminal selection'
vgate_assert 14 serial-contains 'gofiles: hints row ctrl+shift+k clear the terminal scrollback'
vgate_assert 14 serial-contains 'gofiles: hints close'
# 'q' is the quitting key — onKey returns before the `key` marker can
# print, so the marker is unobservable by construction; `gofiles OK`
# asserts the clean exit itself.
vgate_assert 14 serial-contains 'gofiles OK'
vgate_assert 14 serial-absent '[EXC] parking:'
vgate_assert 14 serial-absent 'exited status=139'

# --- M134b (#2760) + M167b (#2992) run 15: the mount table + pins -----
# `v` enumerates sys_dir_list("/") — one row per mount: host, disk, usb,
# usb1..usb4 — each row's reserved bytes carrying the live state, kind and
# read-only flag. With no --data-disk and no MSC, every absent row names
# `not_mounted`; entering the disk row and a usbN slot refuses by name.
#
# M167b leads the same boot with the favorites leg: the setup staged
# FILES.FAV with one live pin (FM) and one pin to a folder that does not
# exist (GONE). `f` lists the pins pseudo-listing (favs n=2 missing=1),
# Enter opens the live pin's real listing, and `b` on its SUB row pins a
# third path — the share-side share-equals then reads the published store
# back byte-exact.
vgate_file script-15.txt <<'EOFM'
exec GOFILES.ELF /host/FM
EOFM

vgate_file script2-15.txt <<'EOFM'
echo rx-go-fileman-mounts-ok
EOFM

# The store after `b` pins FM's SUB row: the two staged pins plus the new
# one, in pin order, one absolute path per line.
vgate_file fav15.expected <<'EOFM'
/host/FM
/host/GONE
/host/FM/SUB
EOFM

# f -> the pins listing; return opens the live FM pin (FM/SUB is the
# cursor's dir row); b pins it; v -> the mount-table root; j lands on the
# disk row (row 1) whose enter refuses not_mounted; j,j reaches usb1
# (row 3) — same named refusal; q out.
vgate_run 15 -- \
    --screen '$RUN_DIR/fileman-screen-15' \
    --input --via-virtio \
    --script '$RUN_DIR/script-15.txt' \
    --input-chords 'f,return,b,v,j,return,j,j,return,q' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-15.txt' \
    --script2-after 'gofiles: close' \
    --script-expect 'rx-go-fileman-mounts-ok' --timeout 240

vgate_assert 15 serial-contains 'exec: loaded GOFILES.ELF'
# The M167b leg: the store read named two pins with nothing malformed, the
# listing counted the gone one, Enter opened the live pin, and `b` added
# the third — the share file proves the publish landed.
vgate_assert 15 serial-contains 'gofiles: favs loaded n=2 bad=0'
vgate_assert 15 serial-contains 'gofiles: cd (favorites)'
vgate_assert 15 serial-contains 'gofiles: favs n=2 missing=1'
vgate_assert 15 serial-contains 'gofiles: entry GONE missing'
vgate_assert 15 serial-contains 'gofiles: fav /host/GONE missing'
vgate_assert 15 serial-contains 'gofiles: cd /host/FM'
vgate_assert 15 serial-contains 'gofiles: fav add /host/FM/SUB n=3'
vgate_assert 15 share-equals FILES.FAV fav15.expected
vgate_assert 15 serial-contains 'gofiles: cd /'
vgate_assert 15 serial-contains 'gofiles: list / n=7'
vgate_assert 15 serial-contains 'gofiles: entry host dir'
vgate_assert 15 serial-contains 'gofiles: entry disk dir'
vgate_assert 15 serial-contains 'gofiles: entry usb file'
vgate_assert 15 serial-contains 'gofiles: entry usb1 dir'
vgate_assert 15 serial-contains 'gofiles: entry usb4 dir'
# Every row names its live state — the share mounted rw, the absent
# volumes not_mounted by name (no probing a second channel).
vgate_assert 15 serial-contains 'gofiles: volume host mounted rw'
vgate_assert 15 serial-contains 'gofiles: volume disk not_mounted'
vgate_assert 15 serial-contains 'gofiles: volume usb not_mounted'
vgate_assert 15 serial-contains 'gofiles: volume usb4 not_mounted'
# Opening an absent row refuses BY NAME, twice — a VLFS slot and a FAT32
# slot answer with the same word the mount table carries.
vgate_assert 15 serial-contains 'gofiles: volume refused disk not_mounted'
vgate_assert 15 serial-contains 'gofiles: volume refused usb1 not_mounted'
vgate_assert 15 serial-contains 'gofiles: close'
vgate_assert 15 serial-contains 'gofiles OK'
vgate_assert 15 serial-absent '[EXC] parking:'
vgate_assert 15 serial-absent 'exited status=139'

# --- M149a (#2806) runs 16/17: the spacebar QuickLook pane --------------
# Space on the selection takes over the frame with a mime-sniffed pane:
# a decodable image paints through the terminal's sixel image layer
# (webrender.DecodeImage + the kernel's image cells), a text file shows
# its first 40 lines in the preview accent, and space or Esc hands the
# frame back. FMQ holds one of each so one boot proves both: LOOK.QOI
# sorts first (name asc — no nav needed), `j` lands on WORDS.TXT, and the
# second chord closes the pane so the run also reads `quicklook close`.
# The screenshot barriers on the kind marker — the pane stands until the
# next chord repaints, the same margin M123d's banner leg holds.
vgate_file script-16.txt <<'EOFQ'
exec GOFILES.ELF /host/FMQ
EOFQ

vgate_file script2-16.txt <<'EOFQ'
dui close 2
echo rx-go-fileman-quicklook-ok
EOFQ

vgate_file script-17.txt <<'EOFQ'
exec GOFILES.ELF /host/FMQ
EOFQ

vgate_file script2-17.txt <<'EOFQ'
dui close 2
echo rx-go-fileman-quicklook-text-ok
EOFQ

vgate_setup_python <<'PY'
import os
share = os.environ.get("VG_SHARE") or os.path.join(os.environ["RUN_DIR"], "share")
fmq = os.path.join(share, "FMQ")
os.makedirs(fmq, exist_ok=True)
# A real 16x16 QOI in quadrant colours — header, QOI_OP_RGB per pixel, the
# 8-byte end marker (the FM2 shape). The pane scales it to a 64x64 thumb:
# 8x4 cells of the 8x16 rung, so the scanout holds whole pixel quadrants.
W = H = 16
quads = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0)]
qoi = bytearray(b"qoif") + (W).to_bytes(4, "big") + (H).to_bytes(4, "big") + bytes([4, 0])
for y in range(H):
    for x in range(W):
        r, g, b = quads[(y >= H // 2) * 2 + (x >= W // 2)]
        qoi += bytes([0xfe, r, g, b])
qoi += bytes([0, 0, 0, 0, 0, 0, 0, 1])
with open(os.path.join(fmq, "LOOK.QOI"), "wb") as f:
    f.write(bytes(qoi))
with open(os.path.join(fmq, "WORDS.TXT"), "w") as f:
    for i in range(1, 46):
        f.write("quicklook-line-%02d\n" % i)
# M167c (#2993): SAMPLE.TAR rides the same boot — a ustar archive (a text
# file, the same QOI image, one empty subdirectory) built with Python's
# tarfile, so the run-17 leg can Enter it, QuickLook a member, hit the
# read-only refusal, and leave. entries=3: DEEP/, INNER.TXT, PIC.QOI.
import tarfile, io
tf = tarfile.open(os.path.join(fmq, "SAMPLE.TAR"), "w",
                  format=tarfile.USTAR_FORMAT)
def tarent(name, data):
    ti = tarfile.TarInfo(name)
    ti.size = len(data)
    ti.mtime = 1700000000
    tf.addfile(ti, io.BytesIO(data))
td = tarfile.TarInfo("DEEP")
td.type = tarfile.DIRTYPE
td.mtime = 1700000000
tf.addfile(td)
tarent("INNER.TXT", b"tar-inner-alpha\ntar-inner-beta\ntar-inner-gamma\n")
tarent("PIC.QOI", bytes(qoi))
tf.close()
print("staged FMQ: LOOK.QOI 16x16 quadrants, WORDS.TXT 45 lines, SAMPLE.TAR")
PY

# Run 16: space on the image (sel=0) opens the sixel arm; escape closes.
# The run ends on `gofiles OK`, not the script echo — the app's exit
# markers (`gofiles: close`/`gofiles OK`) trail `dui close 2` by one
# window-close round trip, so expecting the echo raced the teardown and
# flaked the two close asserts (M155a fixup, observed 2026-10-21).
#
# M167a (#2989) extends the same boot: `t` after the QuickLook leg opens
# the thumbnail grid in FMQ — LOOK.QOI's tile mosaic and its focus sixel
# in the preview pane, WORDS.TXT a muted mime-word tile. The marker
# capture and the close script both barrier on the lazy pass's stats
# receipt: at `grid tiles decoded=1` every tile stands resolved and the
# frame that shows them is already painted (markers flush post-paint).
vgate_run 16 -- \
    --screen '$RUN_DIR/fileman-quicklook-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script-16.txt' \
    --input-chords 'space,=,h,escape,t' \
    --input-chords-after 'gofiles: ready' \
    --screenshot-after 'gofiles: grid tiles decoded=1' \
    --script2 '$RUN_DIR/script2-16.txt' \
    --script2-after 'gofiles: grid tiles decoded=1' \
    --script-expect 'gofiles OK' --timeout 240

vgate_assert 16 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 16 serial-contains 'gofiles: list /host/FMQ n=3'
vgate_assert 16 serial-contains 'gofiles: entry LOOK.QOI file'
vgate_assert 16 serial-contains 'gofiles: entry SAMPLE.TAR file'
vgate_assert 16 serial-contains 'gofiles: entry WORDS.TXT file'
# #3348 (#1257): the same family paints the LIST rows before `t` — LOOK.QOI
# (FT_IMG) and WORDS.TXT (FT_TEXT) carry their two-cell strips; SAMPLE.TAR
# sniffs Unknown and keeps the typographic row (the blank column holds its
# alignment).
vgate_assert 16 serial-contains 'gofiles: list icon qoi n=2'
# The DECISION marker names the arm and the decoded dims the pane scaled.
vgate_assert 16 serial-contains 'gofiles: quicklook LOOK.QOI kind=image 16x16 thumb=64x64'
# = zooms the fit raster to 2x around its centre; h pans that bounded
# viewport left. Both markers are post-paint receipts for re-encoded sixels.
vgate_assert 16 serial-contains 'gofiles: quicklook LOOK.QOI zoom=2x pan=16,32 view=96x64'
vgate_assert 16 serial-contains 'gofiles: quicklook LOOK.QOI zoom=2x pan=8,32 view=96x64'
# Esc closed the pane; the window then tore down through dui close.
vgate_assert 16 serial-contains 'gofiles: quicklook close'

# M167a: `t` opened the grid — the tile field is 2 cols x 3 rows on the
# 64x23 frame (a (10+1)x(5+1) pitch in the 28-cell list pane), the focus
# marker names LOOK.QOI with its QuickLook-bounds thumb, and the lazy
# pass's accounting counts the one staged image as decoded.
vgate_assert 16 serial-contains 'gofiles: grid on cols=2 rows=3'
vgate_assert 16 serial-contains 'gofiles: grid focus LOOK.QOI thumb=64x64'
vgate_assert 16 serial-contains 'gofiles: grid tiles decoded=1 failed=0'
# #3348: the staged filetype family paints WORDS.TXT (FT_TEXT) as an icon
# mosaic — SAMPLE.TAR sniffs Unknown (the .tar ext is the browser's own
# detector, not the mime table's) and keeps its word tile.
vgate_assert 16 serial-contains 'gofiles: grid icons n=1'

vgate_assert 16 serial-contains 'gofiles: close'
vgate_assert 16 serial-contains 'gofiles OK'
vgate_assert 16 serial-contains 'rx-go-fileman-quicklook-ok'
vgate_assert 16 serial-absent '[EXC] parking:'
vgate_assert 16 serial-absent 'exited status=139'

# The scanout: 2x capture, client x=64..1088 y=96..832, cell 16x32 px. The
# M167a capture is the GRID frame at `grid tiles decoded=1` — two proofs
# in one frame:
#  * the tile mosaic: LOOK.QOI's tile is cells cols 0..9 x rows 2..6 ->
#    x=64..224, y=160..288. The 16x16 quadrant source lands cells 0..4
#    left / 5..9 right, mosaic rows 0..1 top / 3..4 bottom (row 2 mixes —
#    dodged). Each cell is one flat 16x32 capture block.
#  * the focus sixel: the same 64x64 thumb, centred in the preview pane —
#    cells cols 42..49 x rows 9..12 -> x=736..864, y=384..512. Same
#    quadrant layout the QuickLook pane's assert proved; the boxes below
#    are that assert's, relocated to the pane.
# Interiors dodge the tile edges; dominance survives the capture path's
# hue-preserving shift where absolute RGB does not.
vgate_assert 16 snapshot 'fileman-quicklook-screen-after' <<'PY'
import struct, sys, zlib

d = open(sys.argv[1], "rb").read()
assert d[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG scanout"
pos = 8
idat = b""
w = h = ct = 0
while pos < len(d):
    n, typ = struct.unpack(">I4s", d[pos:pos + 8])
    chunk = d[pos + 8:pos + 8 + n]
    if typ == b"IHDR":
        w, h, depth, ct = struct.unpack(">IIBB", chunk[:10])
        assert depth == 8
    elif typ == b"IDAT":
        idat += chunk
    pos += 12 + n
bpp = 4 if ct == 6 else 3
raw = zlib.decompress(idat)
stride = w * bpp
out = bytearray()
prev = bytearray(stride)
i = 0
for _ in range(h):
    filt = raw[i]
    i += 1
    row = bytearray(raw[i:i + stride])
    i += stride
    if filt == 1:
        for x in range(bpp, stride):
            row[x] = (row[x] + row[x - bpp]) & 0xff
    elif filt == 2:
        for x in range(stride):
            row[x] = (row[x] + prev[x]) & 0xff
    elif filt == 3:
        for x in range(stride):
            left = row[x - bpp] if x >= bpp else 0
            row[x] = (row[x] + ((left + prev[x]) >> 1)) & 0xff
    elif filt == 4:
        for x in range(stride):
            left = row[x - bpp] if x >= bpp else 0
            up = prev[x]
            up_left = prev[x - bpp] if x >= bpp else 0
            p = left + up - up_left
            pa, pb, pc = abs(p - left), abs(p - up), abs(p - up_left)
            pred = (left if pa <= pb and pa <= pc else up if pb <= pc else up_left)
            row[x] = (row[x] + pred) & 0xff
    out += row
    prev = row

# The capture path's colour shift is hue-preserving but NOT channel-small:
# a pure (255,0,0) quadrant is observed ~(234,51,35) and (0,255,0) as
# ~(117,251,76) — over 100 on some channels (measured). Dominance survives
# the shift where absolute RGB does not, so each quadrant asserts its own
# channel ordering instead of a fixture colour.
def count(x0, x1, y0, y1, pred):
    n = 0
    for y in range(y0, y1):
        for x in range(x0, x1):
            k = (y * w + x) * bpp
            if pred(out[k], out[k + 1], out[k + 2]):
                n += 1
    return n

# The tile mosaic: LOOK.QOI's quadrant colours on LOOK.QOI's tile —
# cells 0..4 left / 5..9 right, screen rows 2..3 top / 5..6 bottom.
tred = count(70, 140, 168, 216,
             lambda r, g, b: r >= 150 and r >= g + 60 and r >= b + 60)
tgreen = count(150, 220, 168, 216,
               lambda r, g, b: g >= 150 and g >= r + 60 and g >= b + 60)
tblue = count(70, 140, 260, 284,
              lambda r, g, b: b >= 150 and b >= r + 60 and b >= g + 60)
tyellow = count(150, 220, 260, 284,
                lambda r, g, b: r >= 150 and g >= 150 and r >= b + 60 and g >= b + 60)
print("grid tile scanout: red=%d green=%d blue=%d yellow=%d" %
      (tred, tgreen, tblue, tyellow))
assert tred >= 2000, "tile top-left quadrant ink absent from the grid"
assert tgreen >= 2000, "tile top-right quadrant ink absent from the grid"
assert tblue >= 1000, "tile bottom-left quadrant ink absent from the grid"
assert tyellow >= 1000, "tile bottom-right quadrant ink absent from the grid"

# The focus sixel in the preview pane — the same dominance boxes the
# QuickLook pane's assert carried, relocated to the pane's centred thumb.
red = count(744, 792, 392, 440,
            lambda r, g, b: r >= 150 and r >= g + 60 and r >= b + 60)
green = count(808, 856, 392, 440,
              lambda r, g, b: g >= 150 and g >= r + 60 and g >= b + 60)
blue = count(744, 792, 456, 504,
             lambda r, g, b: b >= 150 and b >= r + 60 and b >= g + 60)
yellow = count(808, 856, 456, 504,
               lambda r, g, b: r >= 150 and g >= 150 and r >= b + 60 and g >= b + 60)
print("grid focus sixel: red=%d green=%d blue=%d yellow=%d" %
      (red, green, blue, yellow))
assert red >= 1000, "sixel top-left quadrant ink absent from the pane"
assert green >= 1000, "sixel top-right quadrant ink absent from the pane"
assert blue >= 1000, "sixel bottom-left quadrant ink absent from the pane"
assert yellow >= 1000, "sixel bottom-right quadrant ink absent from the pane"
PY

# Run 17: j j lands on WORDS.TXT (SAMPLE.TAR sorts between LOOK.QOI and
# it), space opens the 40-line text arm, the second space closes it —
# Esc's sibling binding. Same `gofiles OK` teardown barrier as run 16
# (the echo raced the app's exit markers).
#
# M167c (#2993) extends the same boot: k steps back onto SAMPLE.TAR,
# Enter scans it into a read-only virtual directory (entries=3), j +
# space QuickLooks the text member through the same pane, d reads the
# read-only refusal, and h at the archive root hands FMQ back — the
# `cd /host/FMQ` marker is the closing script's anchor.
vgate_run 17 -- \
    --screen '$RUN_DIR/fileman-quicklook-text' \
    --input --via-virtio \
    --script '$RUN_DIR/script-17.txt' \
    --input-chords 'j,j,space,space,k,return,j,space,space,d,h' \
    --input-chords-after 'gofiles: ready' \
    --screenshot-after 'gofiles: quicklook WORDS.TXT kind=text' \
    --pointer-virtio '120,120,w+2' \
    --pointer-virtio-after 'gofiles: cd /host/FMQ' \
    --script2 '$RUN_DIR/script2-17.txt' \
    --script2-after 'gofiles: cd /host/FMQ' \
    --script2-delay 6 \
    --script-expect 'gofiles OK' --timeout 240

vgate_assert 17 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 17 serial-contains 'gofiles: list /host/FMQ n=3'
vgate_assert 17 serial-contains 'gofiles: entry SAMPLE.TAR file'
# The j really landed on the text file (the list preview re-read it).
vgate_assert 17 serial-contains 'gofiles: view WORDS.TXT bytes='
# 45 seeded lines cap at the pane's 40 — the count IS the bound's proof.
vgate_assert 17 serial-contains 'gofiles: quicklook WORDS.TXT kind=text lines=40'
# The second space closed the pane.
vgate_assert 17 serial-contains 'gofiles: quicklook close'

# M167c: the archive browsed in place — open receipt with the member
# count and stream bytes, the virtual listing's rows, a member QuickLook
# through the same text arm, the read-only refusal on d, and the h-leave
# back onto the real listing.
vgate_assert 17 serial-contains 'gofiles: tar open SAMPLE.TAR entries=3'
vgate_assert 17 serial-contains 'gofiles: list /host/FMQ/SAMPLE.TAR/ n=3'
vgate_assert 17 serial-contains 'gofiles: entry DEEP dir'
vgate_assert 17 serial-contains 'gofiles: entry INNER.TXT file'
vgate_assert 17 serial-contains 'gofiles: quicklook INNER.TXT kind=text'
vgate_assert 17 serial-contains 'gofiles: tar read-only delete'
vgate_assert 17 serial-contains 'gofiles: tar close SAMPLE.TAR'
vgate_assert 17 serial-contains 'gofiles: cd /host/FMQ'

# M216j (#3949): after `h` returns to /host/FMQ (sel=0 on LOOK.QOI), wheel-down
# +2 over the list client area moves selection to WORDS.TXT and loads its preview.
vgate_assert 17 python <<'PY'
import os, sys
ser = open(os.environ["VG_SER"], errors="replace").read()
cd_pos = ser.find("gofiles: cd /host/FMQ")
if cd_pos < 0:
    sys.exit("missing 'gofiles: cd /host/FMQ'")
tail = ser[cd_pos:]
if "gofiles: view WORDS.TXT bytes=" not in tail:
    sys.exit("wheel step 120,120,w+2 after cd /host/FMQ did not scroll list to WORDS.TXT")
print("go-fileman 17 wheel: scrolled from LOOK.QOI to WORDS.TXT after cd /host/FMQ")
PY

vgate_assert 17 serial-contains 'gofiles: close'
vgate_assert 17 serial-contains 'gofiles OK'
vgate_assert 17 serial-contains 'rx-go-fileman-quicklook-text-ok'
vgate_assert 17 serial-absent '[EXC] parking:'
vgate_assert 17 serial-absent 'exited status=139'

# The scanout: the text arm paints its lines in the preview accent
# (122,162,255) across the body band — rows 2..20 -> y=160..736 of the
# capture, inside the client rect. The count needs only line ink, the
# same tolerance the run-01 preview probe carries.
vgate_assert 17 snapshot 'fileman-quicklook-text-after' <<'PY'
import struct, sys, zlib

d = open(sys.argv[1], "rb").read()
assert d[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG scanout"
pos = 8
idat = b""
w = h = ct = 0
while pos < len(d):
    n, typ = struct.unpack(">I4s", d[pos:pos + 8])
    chunk = d[pos + 8:pos + 8 + n]
    if typ == b"IHDR":
        w, h, depth, ct = struct.unpack(">IIBB", chunk[:10])
        assert depth == 8
    elif typ == b"IDAT":
        idat += chunk
    pos += 12 + n
bpp = 4 if ct == 6 else 3
raw = zlib.decompress(idat)
stride = w * bpp
out = bytearray()
prev = bytearray(stride)
i = 0
for _ in range(h):
    filt = raw[i]
    i += 1
    row = bytearray(raw[i:i + stride])
    i += stride
    if filt == 1:
        for x in range(bpp, stride):
            row[x] = (row[x] + row[x - bpp]) & 0xff
    elif filt == 2:
        for x in range(stride):
            row[x] = (row[x] + prev[x]) & 0xff
    elif filt == 3:
        for x in range(stride):
            left = row[x - bpp] if x >= bpp else 0
            row[x] = (row[x] + ((left + prev[x]) >> 1)) & 0xff
    elif filt == 4:
        for x in range(stride):
            left = row[x - bpp] if x >= bpp else 0
            up = prev[x]
            up_left = prev[x - bpp] if x >= bpp else 0
            p = left + up - up_left
            pa, pb, pc = abs(p - left), abs(p - up), abs(p - up_left)
            pred = (left if pa <= pb and pa <= pc else up if pb <= pc else up_left)
            row[x] = (row[x] + pred) & 0xff
    out += row
    prev = row

accent = 0
for y in range(160, 736):
    for x in range(64, 1088):
        k = (y * w + x) * bpp
        if max(abs(out[k] - 122), abs(out[k+1] - 162),
               abs(out[k+2] - 255)) <= 40:
            accent += 1
print("quicklook text leg: accent pixels=%d" % accent)
assert accent >= 100, "text-arm ink absent from the pane's body band"
PY

# --- M155a (#2929) run 18: the `i` properties card ----------------------
# `i` on the cursor row opens the properties card: name, path, kind, size,
# the M134a slot-79 mtime as UTC ISO-8601, the 512-byte mime sniff, and the
# mount-table row the path's volume names. The run's whole point is the
# marker's mtime= — the host stages FMP/PROPS.TXT at a pinned epoch and the
# stat wire must carry that exact second through, or the marker cannot
# match. Esc closes; the `files: props` prefix is the card's own spelling.
# M160c (#2994) extends the marker with the facts the v3 STAT, op-15 and
# slot-37 wires now answer: ctime= is the host's own st_ctime, alloc= the
# allocated bytes, free= the share's free space — the python assert reads
# all three against the staged file since none can be pinned.
vgate_file script-18.txt <<'EOFR'
exec GOFILES.ELF /host/FMP
EOFR

vgate_file script2-18.txt <<'EOFR'
dui close 2
echo rx-go-fileman-props-ok
EOFR

vgate_setup_python <<'PY'
import os
share = os.environ.get("VG_SHARE") or os.path.join(os.environ["RUN_DIR"], "share")
fmp = os.path.join(share, "FMP")
os.makedirs(fmp, exist_ok=True)
props = os.path.join(fmp, "PROPS.TXT")
with open(props, "w") as f:
    f.write("props-card-body\n")
# Pinned mtime: the props marker's mtime= must equal this staged epoch —
# asserting anything else would let the stat wire smuggle a "now" stamp.
os.utime(props, (1700000000, 1700000000))
print("staged FMP/PROPS.TXT mtime=1700000000")
PY

vgate_run 18 -- \
    --screen '$RUN_DIR/fileman-props-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script-18.txt' \
    --input-chords 'i,escape' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-18.txt' \
    --script2-after 'files: props close' \
    --script-expect 'rx-go-fileman-props-ok' --timeout 240

vgate_assert 18 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 18 serial-contains 'gofiles: list /host/FMP n=1'
vgate_assert 18 serial-contains 'gofiles: entry PROPS.TXT file'
# The open receipt: the staged epoch second, the stat wire's ctime, the
# op-15 allocated bytes, the slot-37 free space, the 512-byte sniff's
# "text", and the share's mount row. ctime/alloc/free cannot be pinned —
# the python assert holds the marker's numbers against the host's own
# stat of the staged file (ctime exactly, alloc positive, free numeric).
vgate_assert 18 serial-contains 'files: props /host/FMP/PROPS.TXT mtime=1700000000 ctime='
vgate_assert 18 python <<'PY'
import os, re
ser = open(os.environ["VG_SER"], errors="replace").read()
st = os.stat(os.path.join(os.environ["VG_SHARE"], "FMP", "PROPS.TXT"))
m = re.search(
    r"files: props /host/FMP/PROPS\.TXT mtime=1700000000 "
    r"ctime=(\d+) alloc=(\d+) free=(\d+) mime=text vol=host", ser)
assert m, "props marker with the M160c facts not in serial"
assert int(m.group(1)) == st.st_ctime_ns // 1_000_000_000, \
    "ctime=" + m.group(1) + " vs host st_ctime=" + repr(st.st_ctime)
assert int(m.group(2)) > 0, "alloc= must be the positive on-disk bytes"
print("props facts: ctime=" + m.group(1) +
      " alloc=" + m.group(2) + " free=" + m.group(3))
PY
vgate_assert 18 serial-contains 'files: props close'
vgate_assert 18 serial-contains 'rx-go-fileman-props-ok'
vgate_assert 18 serial-absent '[EXC] parking:'
vgate_assert 18 serial-absent 'exited status=139'

# --- M155b (#2930) run 19: marks + batch move and batch delete -----------
# The card's gesture end to end: `m` marks three files (the gutter glyph
# and the status count are the visible half), `x` queues the set, the app
# descends into INTO/, and `p` runs the move one item per loop pass — the
# `files: batch move <k>/<n>` lines are the progress receipts the seat's
# kind-22 row mirrors (refused by name on this seatless boot, once per
# batch). `files: batch done n=3` closes it and a share-side python check
# finds all three bodies at the destination. The second leg marks B1/B2,
# answers the ONE count-carrying confirm, and the delete batch removes
# both — `files: batch done n=2`.
vgate_file script-19.txt <<'EOFB'
exec GOFILES.ELF /host/FMB
EOFB

vgate_file script2-19.txt <<'EOFB'
dui close 2
echo rx-go-fileman-batch-ok
EOFB

vgate_setup_python <<'PY'
import os
share = os.environ.get("VG_SHARE") or os.path.join(os.environ["RUN_DIR"], "share")
fmb = os.path.join(share, "FMB")
os.makedirs(os.path.join(fmb, "INTO"), exist_ok=True)
for name in ("A1.TXT", "A2.TXT", "A3.TXT"):
    with open(os.path.join(fmb, name), "w") as f:
        f.write("batch-" + name.lower() + "\n")
for name in ("B1.TXT", "B2.TXT"):
    with open(os.path.join(fmb, name), "w") as f:
        f.write("delete-" + name.lower() + "\n")
print("staged FMB: INTO/ empty, A1..A3 for the move set, B1/B2 for delete")
PY

# Chords: j onto A1 (dirs sort first so INTO is row 0), m j m j m marks
# A1..A3, x queues the set, k k k back to INTO, return descends, p runs
# the batch (one item per pass between strokes). backspace returns to FMB
# where B1/B2 remain; j m j m marks them, d asks once with the count, y
# commits. The batch steps all land inside the fixed 0.25 s stroke
# cadence — each item is one loop pass, a few ms. Teardown is script2's
# dui close, not a trailing 'q': an in-flight quit raced the rx echo and
# flaked the leg (observed 2026-10-21, M155c fixup).
vgate_run 19 -- \
    --screen '$RUN_DIR/fileman-batch-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script-19.txt' \
    --input-chords 'j,m,j,m,j,m,x,k,k,k,return,p,backspace,j,m,j,m,d,y' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-19.txt' \
    --script2-after 'files: batch done n=2' \
    --script-expect 'gofiles OK' --timeout 240

vgate_assert 19 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 19 serial-contains 'gofiles: list /host/FMB n=6'
vgate_assert 19 serial-contains 'gofiles: entry INTO dir'

# The marks: one receipt per toggle, the count climbing.
vgate_assert 19 serial-contains 'files: mark A1.TXT n=1'
vgate_assert 19 serial-contains 'files: mark A2.TXT n=2'
vgate_assert 19 serial-contains 'files: mark A3.TXT n=3'
vgate_assert 19 serial-contains 'gofiles: clip cut set n=3'

# The move batch: armed by p in the destination, one item per step.
vgate_assert 19 serial-contains 'gofiles: cd /host/FMB/INTO'
vgate_assert 19 serial-contains 'gofiles: empty /host/FMB/INTO'
vgate_assert 19 serial-contains 'files: batch start move n=3'
vgate_assert 19 serial-contains 'gofiles: pasted A1.TXT'
vgate_assert 19 serial-contains 'files: batch move 1/3 A1.TXT'
vgate_assert 19 serial-contains 'files: batch move 2/3 A2.TXT'
vgate_assert 19 serial-contains 'files: batch move 3/3 A3.TXT'
vgate_assert 19 serial-contains 'files: batch done n=3'
vgate_assert 19 serial-contains 'gofiles: list /host/FMB/INTO n=3'

# No Go seat on the kernel desktop: each batch named the refused progress
# post once — the report was attempted, never assumed.
vgate_assert 19 serial-count 'files: batch progress refused' 2

# The delete batch: one confirm carrying the count, two items, done n=2.
vgate_assert 19 serial-contains 'gofiles: list /host/FMB n=3'
vgate_assert 19 serial-contains 'files: mark B1.TXT n=1'
vgate_assert 19 serial-contains 'files: mark B2.TXT n=2'
vgate_assert 19 serial-contains 'gofiles: delete arm n=2'
vgate_assert 19 serial-contains 'files: batch start delete n=2'
vgate_assert 19 serial-contains 'gofiles: deleted B1.TXT trash='
vgate_assert 19 serial-contains 'gofiles: deleted B2.TXT trash='
vgate_assert 19 serial-contains 'files: batch delete 1/2 B1.TXT'
vgate_assert 19 serial-contains 'files: batch delete 2/2 B2.TXT'
vgate_assert 19 serial-contains 'files: batch done n=2'
# The post-delete re-list shows INTO alone — both B files are gone.
vgate_assert 19 serial-contains 'gofiles: list /host/FMB n=1'

vgate_assert 19 serial-contains 'gofiles: close'
vgate_assert 19 serial-contains 'gofiles OK'
vgate_assert 19 serial-contains 'rx-go-fileman-batch-ok'
vgate_assert 19 serial-absent 'files: batch stop'
vgate_assert 19 serial-absent 'files: batch refused'
vgate_assert 19 serial-absent '[EXC] parking:'
vgate_assert 19 serial-absent 'exited status=139'

# The share-side proof the card asks for: all three moved bodies landed at
# the destination byte-exact, their sources are gone, and the delete batch
# removed both marked files — the filesystem saw what the markers claim.
vgate_assert 19 python <<'PY'
import os
share = os.environ["VG_SHARE"]
fmb = os.path.join(share, "FMB")
into = os.path.join(fmb, "INTO")
for name in ("A1.TXT", "A2.TXT", "A3.TXT"):
    dst = os.path.join(into, name)
    assert os.path.isfile(dst), name + " missing at the destination"
    body = open(dst).read()
    assert body == "batch-" + name.lower() + "\n", \
        name + " body = " + repr(body)
    assert not os.path.exists(os.path.join(fmb, name)), \
        name + " still at the source after a move batch"
for name in ("B1.TXT", "B2.TXT"):
    assert not os.path.exists(os.path.join(fmb, name)), \
        name + " survived the delete batch"
print("FMB verified: A1..A3 moved into INTO byte-exact, B1/B2 trashed")
PY

# --- M155c (#2931) run 20: bounded content search ------------------------
# FMS holds the whole decision in one tree: NOTE.TXT and DEEP/INVOICE.TXT
# each carry "invoice" on line 2 (the top-level hit scans before the
# descent — the walk does files first, then subdirs in listed order), and
# BINALL/ is a folder whose every file Sniff puts out of candidacy
# (ELF magic -> binary, qoif magic -> image), so the second leg's search
# there answers the named refusal. One boot proves both halves: the
# counting marker and the file:line hit markers, then the refusal.
vgate_file script-20.txt <<'EOFS'
exec GOFILES.ELF /host/FMS
EOFS

vgate_file script2-20.txt <<'EOFS'
dui close 2
echo rx-go-fileman-search-ok
EOFS

vgate_setup_python <<'PY'
import os
share = os.environ.get("VG_SHARE") or os.path.join(os.environ["RUN_DIR"], "share")
fms = os.path.join(share, "FMS")
os.makedirs(os.path.join(fms, "DEEP"), exist_ok=True)
os.makedirs(os.path.join(fms, "BINALL"), exist_ok=True)
with open(os.path.join(fms, "NOTE.TXT"), "w") as f:
    f.write("plain\ninvoice for march\nend\n")
with open(os.path.join(fms, "DEEP", "INVOICE.TXT"), "w") as f:
    f.write("nested\nsecond invoice line\n")
# BINALL: only files Sniff keeps out of the scan — ELF magic answers
# binary, qoif magic image. Nothing decodable is required; the sniff
# reads the magic, never the payload.
with open(os.path.join(fms, "BINALL", "APP.ELF"), "wb") as f:
    f.write(b"\x7fELF\x02\x01\x01\x00" + bytes(56))
with open(os.path.join(fms, "BINALL", "PIC.QOI"), "wb") as f:
    f.write(b"qoif\x00\x00\x00\x04\x00\x00\x00\x04\x04\x00")
print("staged FMS: NOTE.TXT + DEEP/INVOICE.TXT hits, BINALL binary-only")
PY

# Chords: `/` prompts, "invoice" + return runs the walk (hits=2
# scanned=2 skipped=2 — BINALL's pair is sniffed out before DEEP's hit),
# escape closes the results frame, return descends into BINALL (sel=0,
# dirs sort first), and the same prompt + needle there answers the named
# refusal. The walk is synchronous inside the Enter keystroke — a
# handful of queue-5 round trips well inside the 0.25 s stroke cadence.
# Teardown is script2's dui close, not a trailing 'q': an in-flight
# quit races the rx echo (the same flake shape run 19 took).
vgate_run 20 -- \
    --screen '$RUN_DIR/fileman-search-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script-20.txt' \
    --input-chords '/,i,n,v,o,i,c,e,return,escape,return,/,i,n,v,o,i,c,e,return' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-20.txt' \
    --script2-after 'files: search refused binary' \
    --script-expect 'gofiles OK' --timeout 240

vgate_assert 20 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 20 serial-contains 'gofiles: list /host/FMS n=3'

# The walk's accounting: NOTE.TXT and DEEP/INVOICE.TXT scanned, BINALL's
# pair sniffed out — every count named.
vgate_assert 20 serial-contains 'files: search hits=2 scanned=2 skipped=2'
# One hit marker per collected hit, naming the file and the line.
vgate_assert 20 serial-contains 'files: search hit /host/FMS/NOTE.TXT:2'
vgate_assert 20 serial-contains 'files: search hit /host/FMS/DEEP/INVOICE.TXT:2'
vgate_assert 20 serial-contains 'files: search close'

# The second leg: the cursor enters BINALL and the all-binary folder
# answers the named refusal — no result set, no hits marker.
vgate_assert 20 serial-contains 'gofiles: cd /host/FMS/BINALL'
vgate_assert 20 serial-contains 'gofiles: list /host/FMS/BINALL n=2'
vgate_assert 20 serial-contains 'files: search refused binary'

vgate_assert 20 serial-contains 'gofiles: close'
vgate_assert 20 serial-contains 'gofiles OK'
vgate_assert 20 serial-contains 'rx-go-fileman-search-ok'
vgate_assert 20 serial-absent 'files: search refused root'
vgate_assert 20 serial-absent 'files: search hits=0'
vgate_assert 20 serial-absent '[EXC] parking:'
vgate_assert 20 serial-absent 'exited status=139'

# --- M155d (#2932) runs d1-d3: the manage journey, K=3 -----------------
# Card 4 of 4: the three M155 verbs working together, three times. The
# runs are identical down to the chord string — only the staged root
# (FMD1/FMD2/FMD3) changes, so each boot proves the journey on a fresh,
# untouched tree while the earlier runs' mutations stay visible on the
# share.
#
# One chord burst does the whole journey (the rows are INTO then M1..M3,
# dirs first):
#   j j            cursor onto M2.TXT
#   i, escape      props card -> 'files: props .../M2.TXT mtime=1700000000
#                  mime=text vol=host', then 'files: props close'
#   k              back to M1.TXT
#   m j m j m      marks M1..M3 — 'files: mark <n> n=1..3'
#   x              'gofiles: clip cut set n=3'
#   k k k, return  INTO -> 'gofiles: cd /host/FMD<k>/INTO' + empty
#   p              batch move: 'files: batch move 1/3..3/3' + 'done n=3'
#   / z e p h y r, return   search the destination for the token:
#                  'files: search hits=1 scanned=3 skipped=0' +
#                  'files: search hit /host/FMD<k>/INTO/M2.TXT:2'
#   return         openHit: 'gofiles: open file M2.TXT ... handler=
#                  GOEDIT.ELF' + 'open launched'; GOEDIT's own
#                  'goedit: present' is the third reporter — the file
#                  the search named really opened.
# Teardown is run 03's shape: script2 waits on 'goedit: present', then
# closes the editor and the manager — no trailing 'q' to race the echo.
vgate_file script-d1.txt <<'EOFD'
exec GOFILES.ELF /host/FMD1
EOFD

vgate_file script-d2.txt <<'EOFD'
exec GOFILES.ELF /host/FMD2
EOFD

vgate_file script-d3.txt <<'EOFD'
exec GOFILES.ELF /host/FMD3
EOFD

vgate_file script2-journey.txt <<'EOFD'
dui close 3
dui close 2
echo rx-go-fileman-journey-ok
EOFD

vgate_setup_python <<'PY'
import os
share = os.environ.get("VG_SHARE") or os.path.join(os.environ["RUN_DIR"], "share")
for tag in ("FMD1", "FMD2", "FMD3"):
    root = os.path.join(share, tag)
    os.makedirs(os.path.join(root, "INTO"), exist_ok=True)
    for name in ("M1.TXT", "M2.TXT", "M3.TXT"):
        body = "journey-" + name.lower() + "\n"
        if name == "M2.TXT":
            body += "zephyr march anchor\nend\n"
        with open(os.path.join(root, name), "w") as f:
            f.write(body)
    # Pinned mtime: the props marker's mtime= must equal this staged
    # epoch — the same stat-wire discipline run 18 pins on FMP. The
    # ctime= check reads the recorded stage-time st_ctime: the journey
    # moves M2 afterward, and a rename bumps ctime — post-run os.stat
    # can never see the stamp the props card did.
    m2 = os.path.join(root, "M2.TXT")
    os.utime(m2, (1700000000, 1700000000))
    with open(os.path.join(os.environ["RUN_DIR"], "fmd-ctimes.txt"), "a") as f:
        f.write(tag + " " + str(os.stat(m2).st_ctime_ns) + "\n")
print("staged FMD1/FMD2/FMD3: INTO/ empty, M2 mtime=1700000000 + zephyr")
PY

vgate_run d1 -- \
    --screen '$RUN_DIR/fileman-d1-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script-d1.txt' \
    --input-chords 'j,j,i,escape,k,m,j,m,j,m,x,k,k,k,return,p,/,z,e,p,h,y,r,return,return' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-journey.txt' \
    --script2-after 'goedit: present' \
    --script-expect 'gofiles OK' --timeout 240

vgate_assert d1 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert d1 serial-contains 'gofiles: list /host/FMD1 n=4'
vgate_assert d1 serial-contains 'gofiles: entry INTO dir'

# The props leg: the staged epoch second rides the stat wire through;
# the python hook below holds ctime=/alloc=/free= against the stage-time
# record (the same M160c check run 18 owns on FMP).
vgate_assert d1 serial-contains 'files: props /host/FMD1/M2.TXT mtime=1700000000 ctime='
vgate_assert d1 serial-contains 'files: props close'

# The move leg: three marks, one cut, one batch into the destination.
vgate_assert d1 serial-contains 'files: mark M1.TXT n=1'
vgate_assert d1 serial-contains 'files: mark M2.TXT n=2'
vgate_assert d1 serial-contains 'files: mark M3.TXT n=3'
vgate_assert d1 serial-contains 'gofiles: clip cut set n=3'
vgate_assert d1 serial-contains 'gofiles: cd /host/FMD1/INTO'
vgate_assert d1 serial-contains 'gofiles: empty /host/FMD1/INTO'
vgate_assert d1 serial-contains 'files: batch start move n=3'
vgate_assert d1 serial-contains 'gofiles: pasted M1.TXT'
vgate_assert d1 serial-contains 'files: batch move 1/3 M1.TXT'
vgate_assert d1 serial-contains 'files: batch move 2/3 M2.TXT'
vgate_assert d1 serial-contains 'files: batch move 3/3 M3.TXT'
vgate_assert d1 serial-contains 'files: batch done n=3'
vgate_assert d1 serial-count 'files: batch progress refused' 1
vgate_assert d1 serial-contains 'gofiles: list /host/FMD1/INTO n=3'

# The search leg: the destination subtree answers one hit and Enter
# dispatches it — GOEDIT's open/read/present is the third reporter.
vgate_assert d1 serial-contains 'files: search hits=1 scanned=3 skipped=0'
vgate_assert d1 serial-contains 'files: search hit /host/FMD1/INTO/M2.TXT:2'
vgate_assert d1 serial-contains 'gofiles: open file M2.TXT type=text handler=GOEDIT.ELF'
vgate_assert d1 serial-contains 'gofiles: open launched M2.TXT handler=GOEDIT.ELF pid='
vgate_assert d1 serial-contains 'goedit: open id='
vgate_assert d1 serial-contains 'goedit: read /host/FMD1/INTO/M2.TXT n='
vgate_assert d1 serial-contains 'goedit: present'

vgate_assert d1 serial-contains 'dui close: closed=3'
vgate_assert d1 serial-contains 'dui close: closed=2'
vgate_assert d1 serial-contains 'gofiles: close'
vgate_assert d1 serial-contains 'gofiles OK'
vgate_assert d1 serial-contains 'rx-go-fileman-journey-ok'
vgate_assert d1 serial-absent 'files: batch stop'
vgate_assert d1 serial-absent 'files: batch refused'
vgate_assert d1 serial-absent 'files: search refused'
vgate_assert d1 serial-absent 'gofiles: open refused M2.TXT'
vgate_assert d1 serial-absent '[EXC] parking:'
vgate_assert d1 serial-absent 'exited status=139'

# The share-side proof: all three bodies at the destination byte-exact
# and gone from the source — the filesystem saw what the markers claim.
# And the props marker's M160c facts: ctime is the recorded stage-time
# st_ctime (the move bumped it after the card read it), alloc positive,
# free numeric.
vgate_assert d1 python <<'PY'
import os, re
share = os.environ["VG_SHARE"]
root = os.path.join(share, "FMD1")
into = os.path.join(root, "INTO")
for name in ("M1.TXT", "M2.TXT", "M3.TXT"):
    dst = os.path.join(into, name)
    assert os.path.isfile(dst), name + " missing at the destination"
    body = open(dst).read()
    want = "journey-" + name.lower() + "\n"
    if name == "M2.TXT":
        want += "zephyr march anchor\nend\n"
    assert body == want, name + " body = " + repr(body)
    assert not os.path.exists(os.path.join(root, name)), \
        name + " still at the source after a move batch"
ser = open(os.environ["VG_SER"], errors="replace").read()
rec = dict(l.split() for l in
           open(os.path.join(os.environ["RUN_DIR"], "fmd-ctimes.txt")))
m = re.search(
    r"files: props /host/FMD1/M2\.TXT mtime=1700000000 "
    r"ctime=(\d+) alloc=(\d+) free=(\d+) mime=text vol=host", ser)
assert m, "props marker with the M160c facts not in serial"
assert int(m.group(1)) == int(rec["FMD1"]) // 1_000_000_000, \
    "ctime=" + m.group(1) + " vs staged st_ctime " + rec["FMD1"]
assert int(m.group(2)) > 0, "alloc= must be the positive on-disk bytes"
print("FMD1 verified: M1..M3 moved into INTO byte-exact; " +
      "props facts ctime=" + m.group(1) +
      " alloc=" + m.group(2) + " free=" + m.group(3))
PY

vgate_run d2 -- \
    --screen '$RUN_DIR/fileman-d2-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script-d2.txt' \
    --input-chords 'j,j,i,escape,k,m,j,m,j,m,x,k,k,k,return,p,/,z,e,p,h,y,r,return,return' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-journey.txt' \
    --script2-after 'goedit: present' \
    --script-expect 'gofiles OK' --timeout 240

vgate_assert d2 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert d2 serial-contains 'gofiles: list /host/FMD2 n=4'
vgate_assert d2 serial-contains 'gofiles: entry INTO dir'

vgate_assert d2 serial-contains 'files: props /host/FMD2/M2.TXT mtime=1700000000 ctime='
vgate_assert d2 serial-contains 'files: props close'

vgate_assert d2 serial-contains 'files: mark M1.TXT n=1'
vgate_assert d2 serial-contains 'files: mark M2.TXT n=2'
vgate_assert d2 serial-contains 'files: mark M3.TXT n=3'
vgate_assert d2 serial-contains 'gofiles: clip cut set n=3'
vgate_assert d2 serial-contains 'gofiles: cd /host/FMD2/INTO'
vgate_assert d2 serial-contains 'gofiles: empty /host/FMD2/INTO'
vgate_assert d2 serial-contains 'files: batch start move n=3'
vgate_assert d2 serial-contains 'gofiles: pasted M1.TXT'
vgate_assert d2 serial-contains 'files: batch move 1/3 M1.TXT'
vgate_assert d2 serial-contains 'files: batch move 2/3 M2.TXT'
vgate_assert d2 serial-contains 'files: batch move 3/3 M3.TXT'
vgate_assert d2 serial-contains 'files: batch done n=3'
vgate_assert d2 serial-count 'files: batch progress refused' 1
vgate_assert d2 serial-contains 'gofiles: list /host/FMD2/INTO n=3'

vgate_assert d2 serial-contains 'files: search hits=1 scanned=3 skipped=0'
vgate_assert d2 serial-contains 'files: search hit /host/FMD2/INTO/M2.TXT:2'
vgate_assert d2 serial-contains 'gofiles: open file M2.TXT type=text handler=GOEDIT.ELF'
vgate_assert d2 serial-contains 'gofiles: open launched M2.TXT handler=GOEDIT.ELF pid='
vgate_assert d2 serial-contains 'goedit: open id='
vgate_assert d2 serial-contains 'goedit: read /host/FMD2/INTO/M2.TXT n='
vgate_assert d2 serial-contains 'goedit: present'

vgate_assert d2 serial-contains 'dui close: closed=3'
vgate_assert d2 serial-contains 'dui close: closed=2'
vgate_assert d2 serial-contains 'gofiles: close'
vgate_assert d2 serial-contains 'gofiles OK'
vgate_assert d2 serial-contains 'rx-go-fileman-journey-ok'
vgate_assert d2 serial-absent 'files: batch stop'
vgate_assert d2 serial-absent 'files: batch refused'
vgate_assert d2 serial-absent 'files: search refused'
vgate_assert d2 serial-absent 'gofiles: open refused M2.TXT'
vgate_assert d2 serial-absent '[EXC] parking:'
vgate_assert d2 serial-absent 'exited status=139'

vgate_assert d2 python <<'PY'
import os, re
share = os.environ["VG_SHARE"]
root = os.path.join(share, "FMD2")
into = os.path.join(root, "INTO")
for name in ("M1.TXT", "M2.TXT", "M3.TXT"):
    dst = os.path.join(into, name)
    assert os.path.isfile(dst), name + " missing at the destination"
    body = open(dst).read()
    want = "journey-" + name.lower() + "\n"
    if name == "M2.TXT":
        want += "zephyr march anchor\nend\n"
    assert body == want, name + " body = " + repr(body)
    assert not os.path.exists(os.path.join(root, name)), \
        name + " still at the source after a move batch"
ser = open(os.environ["VG_SER"], errors="replace").read()
rec = dict(l.split() for l in
           open(os.path.join(os.environ["RUN_DIR"], "fmd-ctimes.txt")))
m = re.search(
    r"files: props /host/FMD2/M2\.TXT mtime=1700000000 "
    r"ctime=(\d+) alloc=(\d+) free=(\d+) mime=text vol=host", ser)
assert m, "props marker with the M160c facts not in serial"
assert int(m.group(1)) == int(rec["FMD2"]) // 1_000_000_000, \
    "ctime=" + m.group(1) + " vs staged st_ctime " + rec["FMD2"]
assert int(m.group(2)) > 0, "alloc= must be the positive on-disk bytes"
print("FMD2 verified: M1..M3 moved into INTO byte-exact; " +
      "props facts ctime=" + m.group(1) +
      " alloc=" + m.group(2) + " free=" + m.group(3))
PY

vgate_run d3 -- \
    --screen '$RUN_DIR/fileman-d3-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script-d3.txt' \
    --input-chords 'j,j,i,escape,k,m,j,m,j,m,x,k,k,k,return,p,/,z,e,p,h,y,r,return,return' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-journey.txt' \
    --script2-after 'goedit: present' \
    --script-expect 'gofiles OK' --timeout 240

vgate_assert d3 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert d3 serial-contains 'gofiles: list /host/FMD3 n=4'
vgate_assert d3 serial-contains 'gofiles: entry INTO dir'

vgate_assert d3 serial-contains 'files: props /host/FMD3/M2.TXT mtime=1700000000 ctime='
vgate_assert d3 serial-contains 'files: props close'

vgate_assert d3 serial-contains 'files: mark M1.TXT n=1'
vgate_assert d3 serial-contains 'files: mark M2.TXT n=2'
vgate_assert d3 serial-contains 'files: mark M3.TXT n=3'
vgate_assert d3 serial-contains 'gofiles: clip cut set n=3'
vgate_assert d3 serial-contains 'gofiles: cd /host/FMD3/INTO'
vgate_assert d3 serial-contains 'gofiles: empty /host/FMD3/INTO'
vgate_assert d3 serial-contains 'files: batch start move n=3'
vgate_assert d3 serial-contains 'gofiles: pasted M1.TXT'
vgate_assert d3 serial-contains 'files: batch move 1/3 M1.TXT'
vgate_assert d3 serial-contains 'files: batch move 2/3 M2.TXT'
vgate_assert d3 serial-contains 'files: batch move 3/3 M3.TXT'
vgate_assert d3 serial-contains 'files: batch done n=3'
vgate_assert d3 serial-count 'files: batch progress refused' 1
vgate_assert d3 serial-contains 'gofiles: list /host/FMD3/INTO n=3'

vgate_assert d3 serial-contains 'files: search hits=1 scanned=3 skipped=0'
vgate_assert d3 serial-contains 'files: search hit /host/FMD3/INTO/M2.TXT:2'
vgate_assert d3 serial-contains 'gofiles: open file M2.TXT type=text handler=GOEDIT.ELF'
vgate_assert d3 serial-contains 'gofiles: open launched M2.TXT handler=GOEDIT.ELF pid='
vgate_assert d3 serial-contains 'goedit: open id='
vgate_assert d3 serial-contains 'goedit: read /host/FMD3/INTO/M2.TXT n='
vgate_assert d3 serial-contains 'goedit: present'

vgate_assert d3 serial-contains 'dui close: closed=3'
vgate_assert d3 serial-contains 'dui close: closed=2'
vgate_assert d3 serial-contains 'gofiles: close'
vgate_assert d3 serial-contains 'gofiles OK'
vgate_assert d3 serial-contains 'rx-go-fileman-journey-ok'
vgate_assert d3 serial-absent 'files: batch stop'
vgate_assert d3 serial-absent 'files: batch refused'
vgate_assert d3 serial-absent 'files: search refused'
vgate_assert d3 serial-absent 'gofiles: open refused M2.TXT'
vgate_assert d3 serial-absent '[EXC] parking:'
vgate_assert d3 serial-absent 'exited status=139'

vgate_assert d3 python <<'PY'
import os, re
share = os.environ["VG_SHARE"]
root = os.path.join(share, "FMD3")
into = os.path.join(root, "INTO")
for name in ("M1.TXT", "M2.TXT", "M3.TXT"):
    dst = os.path.join(into, name)
    assert os.path.isfile(dst), name + " missing at the destination"
    body = open(dst).read()
    want = "journey-" + name.lower() + "\n"
    if name == "M2.TXT":
        want += "zephyr march anchor\nend\n"
    assert body == want, name + " body = " + repr(body)
    assert not os.path.exists(os.path.join(root, name)), \
        name + " still at the source after a move batch"
ser = open(os.environ["VG_SER"], errors="replace").read()
rec = dict(l.split() for l in
           open(os.path.join(os.environ["RUN_DIR"], "fmd-ctimes.txt")))
m = re.search(
    r"files: props /host/FMD3/M2\.TXT mtime=1700000000 "
    r"ctime=(\d+) alloc=(\d+) free=(\d+) mime=text vol=host", ser)
assert m, "props marker with the M160c facts not in serial"
assert int(m.group(1)) == int(rec["FMD3"]) // 1_000_000_000, \
    "ctime=" + m.group(1) + " vs staged st_ctime " + rec["FMD3"]
assert int(m.group(2)) > 0, "alloc= must be the positive on-disk bytes"
print("FMD3 verified: M1..M3 moved into INTO byte-exact; " +
      "props facts ctime=" + m.group(1) +
      " alloc=" + m.group(2) + " free=" + m.group(3))
PY

# --- M193c (#3255): run 21 — the .vcf contact-card face + GOMAIL hand-off --
# GOFILES in /host/FMV on the kernel desktop (the run 01–10 shape),
# right-click CONTACT.VCF, descend "Open With…". The manifest's opens=
# rows decide the submenu: text/vcard draws the text-family acceptors
# plus GOFILES's own opens=text/vcard subtype row — five candidates,
# the manager itself at row 2. Picking it
# execs the opens= route's line (`GOFILES.ELF <path>.vcf`), whose face is
# now real: a second GOFILES window opens on the parent dir with the
# pane painting the parsed card — FN/ORG/TEL/EMAIL rows, N named-counted
# on the `also` row — and the highlighted email row carrying the 'mail
# this address' hand-off. `dui focus 3` hands the new window the keys
# (the same anchor every phase-1 boot uses), and Enter execs
# `GOMAIL.ELF send --to grace@example.com` — the only compose entrypoint
# GOMAIL owns; its serial receipt (account line or the named refusal
# with no GOMAIL.TXT staged) is the third reporter. The pointer clicks
# mirror run 10's: same window origin, same list row, the submenu row
# one step deeper (GOFILES sits under GOEDIT in manifest order).
vgate_setup_python <<'PY'
import os, shutil, sys
share = os.environ.get("VG_SHARE") or os.path.join(os.environ["RUN_DIR"], "share")
fmv = os.path.join(share, "FMV")
os.makedirs(fmv, exist_ok=True)
with open(os.path.join(fmv, "CONTACT.VCF"), "w", newline="") as f:
    f.write("\r\n".join([
        "BEGIN:VCARD",
        "VERSION:4.0",
        "FN:Grace Hopper",
        "ORG:Cognition",
        "TEL;TYPE=cell:+1-555-0100",
        "EMAIL:grace@example.com",
        "N:Hopper;Grace;;;",
        "END:VCARD",
        ""]))
# The hand-off's target: GOMAIL-GATE is the gate-roots build (the
# go-mail.spec pattern) staged under the name the opens= argv names.
gomail = os.path.join(".build", "go", "GOMAIL-GATE.ELF")
if not os.path.exists(gomail):
    sys.exit("GOMAIL-GATE.ELF missing (expected " + gomail + ") - build it "
             "first: bash tools/go/build-web.sh gomail GOMAIL --gate")
shutil.copy(gomail, os.path.join(share, "GOMAIL.ELF"))
print("staged FMV/CONTACT.VCF + GOMAIL.ELF")
PY

vgate_file script-21.txt <<'EOF'
exec GOFILES.ELF /host/FMV
EOF

vgate_file script2-21.txt <<'EOF'
dui focus 3
EOF

vgate_file script3-21.txt <<'EOF'
dui close 3
dui close 2
echo rx-go-fileman-contact-ok
EOF

vgate_run 21 -- \
    --screen '$RUN_DIR/fileman-contact-screen' \
    --input --via-virtio \
    --script '$RUN_DIR/script-21.txt' \
    --pointer-virtio '40,88,rc;68,104,c;172,136,c' \
    --pointer-virtio-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-21.txt' \
    --script2-after 'gofiles: contact done cards=1' \
    --input-chords 'return' \
    --input-chords-after 'dui focus: focused=3' \
    --script3 '$RUN_DIR/script3-21.txt' \
    --script3-after 'gomail: closed' \
    --script-expect 'rx-go-fileman-contact-ok' --timeout 300

vgate_assert 21 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 21 serial-contains 'gofiles: list /host/FMV n=1'
vgate_assert 21 serial-contains 'gofiles: entry CONTACT.VCF file'

# The menu read the subtype spelling and the manifest rows: the bare
# text family plus the new text/vcard row — five candidates.
vgate_assert 21 serial-contains 'gofiles: menu CONTACT.VCF mime=text/vcard apps=5'
vgate_assert 21 serial-contains 'gofiles: menu openwith CONTACT.VCF mime=text/vcard candidates=5'

# The pick and the launch: the decision/outcome marker pair — the second
# GOFILES is the contact face's window, listing the card's parent dir.
vgate_assert 21 serial-contains 'gofiles: open chose CONTACT.VCF type=text handler=GOFILES.ELF'
vgate_assert 21 serial-contains 'gofiles: open launched CONTACT.VCF handler=GOFILES.ELF pid='
vgate_assert 21 serial-contains 'gofiles: list /host/FMV n=1'

# The painted card's serial mirror: the DECISION row then the shown
# card's fields — the `also` row name-counting the N the bound skips.
vgate_assert 21 serial-contains 'gofiles: quicklook CONTACT.VCF kind=contact'
vgate_assert 21 serial-contains 'gofiles: contact fn=Grace Hopper'
vgate_assert 21 serial-contains 'gofiles: contact org=Cognition'
vgate_assert 21 serial-contains 'gofiles: contact tel=+1-555-0100'
vgate_assert 21 serial-contains 'gofiles: contact email=grace@example.com'
vgate_assert 21 serial-contains 'gofiles: contact also=N=1'
vgate_assert 21 serial-contains 'gofiles: contact done cards=1'

# The mail hand-off: Enter on the highlighted email row names the exec
# line, the launch outcome follows, and GOMAIL's own receipt prints —
# no GOMAIL.TXT staged, so 'account missing host' is the honest answer.
# ('exec: loaded' is the console's own marker; an in-app launch never
# earns one — the gomail: pair IS the exec's evidence.)
vgate_assert 21 serial-contains 'gofiles: contact mail grace@example.com handler=GOMAIL.ELF'
vgate_assert 21 serial-contains 'gofiles: open launched grace@example.com handler=GOMAIL.ELF pid='
vgate_assert 21 serial-contains 'gomail: account missing host'
vgate_assert 21 serial-contains 'gomail: closed'

vgate_assert 21 serial-contains 'dui close: closed=3'
vgate_assert 21 serial-contains 'dui close: closed=2'
vgate_assert 21 serial-contains 'rx-go-fileman-contact-ok'
vgate_assert 21 serial-absent 'gofiles: open launch refused'
vgate_assert 21 serial-absent 'gofiles: menu closed'
vgate_assert 21 serial-absent 'gofiles: contact refused'
vgate_assert 21 serial-absent '[EXC] parking:'
vgate_assert 21 serial-absent 'exited status=139'
# --- M192e (#3250) run 22: QuickLook's document arm -------------------
# FMPDF holds two rows, name-sorted: BAD.PDF (a text file wearing the
# extension — the engine's UnsupportedStructure is the card's named
# refusal) then PAGE.PDF (a real two-page document on the 72x48 pt
# MediaBox that rasterizes at exactly the pane's 96x64 bank bound). Space
# on BAD.PDF cards it with the refusal named on the marker; escape hands
# the frame back; j + space lands page one in the pane, and n steps to
# page two. The page-step marker is the LAST event before teardown, so it
# anchors both the scanout and the close script — the pane still stands
# when the capture reads it (the run-16 barrier pattern: markers flush
# post-paint).
vgate_file script-22.txt <<'EOFQ'
exec GOFILES.ELF /host/FMPDF
EOFQ

vgate_file script2-22.txt <<'EOFQ'
dui close 2
echo rx-go-fileman-quicklook-pdf-ok
EOFQ

vgate_setup_python <<'PY'
import os
share = os.environ.get("VG_SHARE") or os.path.join(os.environ["RUN_DIR"], "share")
fmpdf = os.path.join(share, "FMPDF")
os.makedirs(fmpdf, exist_ok=True)
# A minimal document inside the engine's closed classic-xref subset —
# the same byte discipline pdf's own document() helper emits: exact
# ascending object offsets, a Size/Root trailer, the %%EOF tail. The
# 72x48 pt MediaBox rasterizes at 96x64 — the pane's bank bound — so
# the thumbnail passes through unscaled.
contents = [
    # Page one keeps the original red/blue proof; page two is green/yellow
    # so the scanout can only match after the n page step re-renders it.
    "1 0 0 rg 0 0 36 48 re f 0 0 1 rg 36 0 36 48 re f",
    "0 1 0 rg 0 0 36 48 re f 1 1 0 rg 36 0 36 48 re f",
]
objects = ["<< /Type /Catalog /Pages 2 0 R >>", None]
kids = []
for i, content in enumerate(contents):
    page_obj, content_obj = 3 + i * 2, 4 + i * 2
    kids.append("%d 0 R" % page_obj)
    objects += [
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 72 48] /Contents %d 0 R >>" % content_obj,
        "<< /Length %d >>\nstream\n%s\nendstream" % (len(content), content),
    ]
objects[1] = "<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join(kids), len(contents))
pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
offsets = []
for i, o in enumerate(objects):
    offsets.append(len(pdf))
    pdf += ("%d 0 obj\n%s\nendobj\n" % (i + 1, o)).encode("latin-1")
start = len(pdf)
pdf += ("xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)).encode("latin-1")
for off in offsets:
    pdf += ("%010d 00000 n \n" % off).encode("latin-1")
pdf += ("trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
        % (len(objects) + 1, start)).encode("latin-1")
with open(os.path.join(fmpdf, "PAGE.PDF"), "wb") as f:
    f.write(bytes(pdf))
with open(os.path.join(fmpdf, "BAD.PDF"), "wb") as f:
    f.write(b"a text file that borrowed a .pdf name\n")
print("staged FMPDF: BAD.PDF + two-page PAGE.PDF (%d bytes)" % len(pdf))
PY

vgate_run 22 -- \
    --screen '$RUN_DIR/fileman-quicklook-pdf' \
    --input --via-virtio \
    --script '$RUN_DIR/script-22.txt' \
    --input-chords 'space,escape,j,space,n' \
    --input-chords-after 'gofiles: ready' \
    --screenshot-after 'gofiles: quicklook PAGE.PDF page 2/2' \
    --screenshot-after-delay 1 \
    --script2 '$RUN_DIR/script2-22.txt' \
    --script2-after 'gofiles: quicklook PAGE.PDF page 2/2' \
    --script2-delay 3 \
    --script-expect 'gofiles OK' --timeout 240

vgate_assert 22 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 22 serial-contains 'gofiles: list /host/FMPDF n=2'
vgate_assert 22 serial-contains 'gofiles: entry BAD.PDF file'
vgate_assert 22 serial-contains 'gofiles: entry PAGE.PDF file'
# The non-document wears the engine's refusal by name on the card marker.
vgate_assert 22 serial-contains 'gofiles: quicklook BAD.PDF kind=card type=document refused=UnsupportedStructure'
vgate_assert 22 serial-contains 'gofiles: quicklook close'
# Page one armed the sixel path at the bank bound; n re-rendered page two
# through the same bounded path, with the honest 2/2 position in the receipt.
vgate_assert 22 serial-contains 'gofiles: quicklook PAGE.PDF kind=pdf 96x64 thumb=96x64'
vgate_assert 22 serial-contains 'gofiles: quicklook PAGE.PDF page 2/2 96x64 thumb=96x64'
vgate_assert 22 serial-contains 'gofiles: close'
vgate_assert 22 serial-contains 'gofiles OK'
vgate_assert 22 serial-contains 'rx-go-fileman-quicklook-pdf-ok'
vgate_assert 22 serial-absent '[EXC] parking:'
vgate_assert 22 serial-absent 'exited status=139'

# The scanout: the same 2x capture the run-16 assert reads (client
# x=64..1088 y=96..832, cell 16x32 px). The 96x64 thumb centres in the
# body band: 12x4 cells at the 8x16 rung, origin cell row 9 col 26 ->
# x=480..672, y=384..512. Page one's two fills land red on the left
# half (x<576) and blue on the right — the same hue-preserving-shift
# dominance the M149a boxes carry, inset past the cell edges.
vgate_assert 22 snapshot 'fileman-quicklook-pdf-after' <<'PY'
import struct, sys, zlib

d = open(sys.argv[1], "rb").read()
assert d[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG scanout"
pos = 8
idat = b""
w = h = ct = 0
while pos < len(d):
    n, typ = struct.unpack(">I4s", d[pos:pos + 8])
    chunk = d[pos + 8:pos + 8 + n]
    if typ == b"IHDR":
        w, h, depth, ct = struct.unpack(">IIBB", chunk[:10])
        assert depth == 8
    elif typ == b"IDAT":
        idat += chunk
    pos += 12 + n
bpp = 4 if ct == 6 else 3
raw = zlib.decompress(idat)
stride = w * bpp
out = bytearray()
prev = bytearray(stride)
i = 0
for _ in range(h):
    filt = raw[i]
    i += 1
    row = bytearray(raw[i:i + stride])
    i += stride
    if filt == 1:
        for x in range(bpp, stride):
            row[x] = (row[x] + row[x - bpp]) & 0xff
    elif filt == 2:
        for x in range(stride):
            row[x] = (row[x] + prev[x]) & 0xff
    elif filt == 3:
        for x in range(stride):
            left = row[x - bpp] if x >= bpp else 0
            row[x] = (row[x] + ((left + prev[x]) >> 1)) & 0xff
    elif filt == 4:
        for x in range(stride):
            left = row[x - bpp] if x >= bpp else 0
            up = prev[x]
            up_left = prev[x - bpp] if x >= bpp else 0
            p = left + up - up_left
            pa, pb, pc = abs(p - left), abs(p - up), abs(p - up_left)
            pred = (left if pa <= pb and pa <= pc else up if pb <= pc else up_left)
            row[x] = (row[x] + pred) & 0xff
    out += row
    prev = row

def count(x0, x1, y0, y1, pred):
    n = 0
    for y in range(y0, y1):
        for x in range(x0, x1):
            k = (y * w + x) * bpp
            if pred(out[k], out[k + 1], out[k + 2]):
                n += 1
    return n

# Page two's fills: green on the thumb's left half, yellow on the right.
green = count(490, 560, 392, 504,
              lambda r, g, b: g >= 150 and g >= r + 60 and g >= b + 60)
yellow = count(592, 662, 392, 504,
               lambda r, g, b: r >= 150 and g >= 150 and r >= b + 60 and g >= b + 60)
print("pdf page-two sixel: green=%d yellow=%d" % (green, yellow))
assert green >= 2000, "page-two left field ink absent from the pane"
assert yellow >= 2000, "page-two right field ink absent from the pane"
PY
# --- M193d (#3256): runs c1-c3 — the comms chain leg, K=3 --------------
# The run-21 path again — seeded CONTACT.VCF, right-click "Open With…",
# the painted contact face, Enter on the email row — but each of these
# boots carries an account: the script clears any GOMAIL.TXT a sibling
# iteration left and clones the staged CHAINMAIL.TXT into place (a clone
# inside the leg's own boot, so run 21's 'account missing host' refusal
# keeps its coverage). The exec'd `GOMAIL.ELF send --to
# grace@example.com` — no flags, the exact argv the face produces —
# dials the SMTP fixture over TLS and submits. 'gomail: rcpt
# grace@example.com' is the argv's own echo and the fixture
# transcript's RCPT TO:<grace@example.com> is the wire-level receipt:
# the exec line IS the assert, there is no compose window. Three
# identical tagged runs is the acceptance itself (the d1-d3 pattern):
# the chain passes unchanged on every boot or it is not done.
vgate_setup_python <<'PY'
import os, shutil, subprocess, sys, time

run = os.environ["RUN_DIR"]
share = os.environ.get("VG_SHARE") or os.path.join(run, "share")

gomail = os.path.join(".build", "go", "GOMAIL-GATE.ELF")
if not os.path.exists(gomail):
    sys.exit("GOMAIL-GATE.ELF missing (expected " + gomail + ") - build it "
             "first: bash tools/go/build-web.sh gomail GOMAIL --gate")
shutil.copy(gomail, os.path.join(share, "GOMAIL.ELF"))

# The account the chain boots clone into place — tls=on is the stored
# transport answer, so the flag-free exec'd argv dials SMTP:465 over
# TLS at 10.0.0.2 with the pinned fixture chain's SNI. And deliberately
# WITHOUT a pass= row: since M196b GOMAIL refuses a plaintext credential
# by name, and the store row mail-<user> is the only source it reads.
with open(os.path.join(share, "CHAINMAIL.TXT"), "w") as f:
    f.write("# go-fileman chain-leg account\n"
            "host=10.0.0.2\n"
            "user=gate\n"
            "from=gate@fixture.local\n"
            "sni=leaf.example.com\n"
            "tls=on\n")
print("staged CHAINMAIL.TXT (account for the chain boots' clone, no pass=)")

# M196b: the credential row, app-bound to GOMAIL.ELF — the same pair
# go-mail.spec seeds for its dial legs. An apps-allowlist entry is
# visible only when the named image is operator-owned on /host (kernel
# secret.zig visible() -> trust.system_owned_key), so OWNERS.TXT pins
# GOMAIL.ELF uid_system 0644.
with open(os.path.join(share, "SECRETS.TXT"), "w") as f:
    f.write("#v1\nmail-gate\t1000\tgate-pass\tGOMAIL.ELF\n")
with open(os.path.join(share, "OWNERS.TXT"), "w") as f:
    f.write("#v1\nGOMAIL.ELF\t644\t0\t-\n")
print("seeded SECRETS.TXT mail-gate (app-bound) + OWNERS.TXT")

# A multi-connection SMTP+TLS fixture — the go-mail.spec pattern,
# trimmed to submission only; c1-c3 each open one session.
fixture = os.path.join(run, "chainmaild.py")
with open(fixture, "w") as f:
    f.write('''
import socket, ssl, sys, time

port, logpath, cert, key = int(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
logf = open(logpath, "w", buffering=1)

def log(s):
    logf.write(s + "\\n")

def send(conn, line):
    conn.sendall(line.encode() + b"\\r\\n")
    log("tx " + line)

def recvline(conn, buf):
    while b"\\n" not in buf:
        chunk = conn.recv(4096)
        if not chunk:
            return None, buf
        buf += chunk
    line, buf = buf.split(b"\\n", 1)
    return line.decode("utf-8", "replace").rstrip("\\r"), buf

ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.minimum_version = ssl.TLSVersion.TLSv1_3
ctx.maximum_version = ssl.TLSVersion.TLSv1_3
ctx.load_cert_chain(cert, key)

srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("127.0.0.1", port))
srv.listen(4)
srv.settimeout(1800)
log("listening smtp-tls")

for idx in range(4):
    conn, _ = srv.accept()
    conn = ctx.wrap_socket(conn, server_side=True)
    log("c%d tls ok" % idx)
    send(conn, "220 fixture ESMTP ready")
    buf = b""
    data = False
    deadline = time.time() + 120
    while time.time() < deadline:
        conn.settimeout(max(1.0, deadline - time.time()))
        try:
            line, buf = recvline(conn, buf)
        except socket.timeout:
            break
        if line is None:
            break
        log("c%d rx %s" % (idx, line))
        if data:
            if line == ".":
                data = False
                send(conn, "250 2.0.0 queued as m001")
            continue
        verb = line.split(" ", 1)[0].upper()
        if verb in ("EHLO", "HELO"):
            send(conn, "250-fixture greets virelai")
            send(conn, "250 AUTH PLAIN")
        elif verb == "AUTH":
            send(conn, "235 2.7.0 authenticated")
        elif verb == "MAIL":
            send(conn, "250 2.1.0 sender ok")
        elif verb == "RCPT":
            send(conn, "250 2.1.5 rcpt ok")
        elif verb == "DATA":
            send(conn, "354 end with <CR><LF>.<CR><LF>")
            data = True
        elif verb == "QUIT":
            send(conn, "221 2.0.0 bye")
            break
    conn.close()
    log("c%d close" % idx)
srv.close()
log("fixture done")
''')

# The same pinned leaf.example.com chain go-mail's TLS legs serve.
cfx = os.path.join("user", "src", "lib", "tls", "vectors", "fx")
chain = os.path.join(cfx, "chain-ec.pem")
mailkey = os.path.join(cfx, "leaf-ec.key")
if not os.path.exists(chain) or not os.path.exists(mailkey):
    sys.exit("pinned fixture chain missing under %s" % cfx)

subprocess.run([sys.executable,
                os.path.join("tools", "lib", "port_guard.py"),
                "27465"],
               check=True)
logpath = os.path.join(run, "chainmaild-27465.log")
open(logpath, "w").close()
proc = subprocess.Popen([sys.executable, fixture, "27465", logpath,
                         chain, mailkey],
                        stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
                        start_new_session=True)
print("chain fixture smtp-tls pid=%d on 127.0.0.1:27465" % proc.pid)
time.sleep(0.4)
if proc.poll() is not None:
    sys.exit("chain fixture exited early rc=%s" % proc.returncode)
PY

vgate_file script-c.txt <<'EOF'
net ip 10.0.0.1
net arp 10.0.0.2
vf rm SESSION.TABS
vf rm GOMAIL.TXT
vf clone CHAINMAIL.TXT GOMAIL.TXT
exec GOFILES.ELF /host/FMV
EOF

vgate_file script2-c.txt <<'EOF'
dui focus 3
EOF

vgate_file script3-c.txt <<'EOF'
dui close 3
dui close 2
echo rx-go-fileman-chain-ok
EOF

vgate_run c1 -- \
    --screen '$RUN_DIR/fileman-chain-c1' \
    --input --via-virtio \
    --net '$RUN_DIR/cap-c1.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:465:relay --net-tcp-respond-relay 127.0.0.1:27465 \
    --script '$RUN_DIR/script-c.txt' \
    --pointer-virtio '40,88,rc;68,104,c;172,136,c' \
    --pointer-virtio-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-c.txt' \
    --script2-after 'gofiles: contact done cards=1' \
    --input-chords 'return' \
    --input-chords-after 'dui focus: focused=3' \
    --script3 '$RUN_DIR/script3-c.txt' \
    --script3-after 'gomail: closed' \
    --script-expect 'rx-go-fileman-chain-ok' --timeout 300

vgate_run c2 -- \
    --screen '$RUN_DIR/fileman-chain-c2' \
    --input --via-virtio \
    --net '$RUN_DIR/cap-c2.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:465:relay --net-tcp-respond-relay 127.0.0.1:27465 \
    --script '$RUN_DIR/script-c.txt' \
    --pointer-virtio '40,88,rc;68,104,c;172,136,c' \
    --pointer-virtio-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-c.txt' \
    --script2-after 'gofiles: contact done cards=1' \
    --input-chords 'return' \
    --input-chords-after 'dui focus: focused=3' \
    --script3 '$RUN_DIR/script3-c.txt' \
    --script3-after 'gomail: closed' \
    --script-expect 'rx-go-fileman-chain-ok' --timeout 300

vgate_run c3 -- \
    --screen '$RUN_DIR/fileman-chain-c3' \
    --input --via-virtio \
    --net '$RUN_DIR/cap-c3.bin' --net-arp-respond 10.0.0.2 \
    --net-tcp-respond 10.0.0.2:465:relay --net-tcp-respond-relay 127.0.0.1:27465 \
    --script '$RUN_DIR/script-c.txt' \
    --pointer-virtio '40,88,rc;68,104,c;172,136,c' \
    --pointer-virtio-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-c.txt' \
    --script2-after 'gofiles: contact done cards=1' \
    --input-chords 'return' \
    --input-chords-after 'dui focus: focused=3' \
    --script3 '$RUN_DIR/script3-c.txt' \
    --script3-after 'gomail: closed' \
    --script-expect 'rx-go-fileman-chain-ok' --timeout 300

vgate_assert c1 serial-contains 'vf: clone CHAINMAIL.TXT -> GOMAIL.TXT ok'
vgate_assert c1 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert c1 serial-contains 'gofiles: list /host/FMV n=1'
vgate_assert c1 serial-contains 'gofiles: entry CONTACT.VCF file'
vgate_assert c1 serial-contains 'gofiles: menu CONTACT.VCF mime=text/vcard apps=5'
vgate_assert c1 serial-contains 'gofiles: menu openwith CONTACT.VCF mime=text/vcard candidates=5'
vgate_assert c1 serial-contains 'gofiles: open chose CONTACT.VCF type=text handler=GOFILES.ELF'
vgate_assert c1 serial-contains 'gofiles: open launched CONTACT.VCF handler=GOFILES.ELF pid='
vgate_assert c1 serial-contains 'gofiles: quicklook CONTACT.VCF kind=contact'
vgate_assert c1 serial-contains 'gofiles: contact fn=Grace Hopper'
vgate_assert c1 serial-contains 'gofiles: contact email=grace@example.com'
vgate_assert c1 serial-contains 'gofiles: contact done cards=1'
vgate_assert c1 serial-contains 'gofiles: contact mail grace@example.com handler=GOMAIL.ELF'
vgate_assert c1 serial-contains 'gofiles: open launched grace@example.com handler=GOMAIL.ELF pid='
vgate_assert c1 serial-contains 'gomail: account /host/GOMAIL.TXT'
# The credential resolved through the slot-70 store row, not a file.
vgate_assert c1 serial-contains 'gomail: secret mail-gate'
vgate_assert c1 serial-contains 'gomail: dial 10.0.0.2 465 tls'
vgate_assert c1 serial-contains 'gomail: smtp ready'
vgate_assert c1 serial-contains 'gomail: mail gate@fixture.local'
vgate_assert c1 serial-contains 'gomail: rcpt grace@example.com'
vgate_assert c1 serial-contains 'gomail: sent bytes='
vgate_assert c1 serial-contains 'gomail: closed'
vgate_assert c1 serial-contains 'dui close: closed=3'
vgate_assert c1 serial-contains 'dui close: closed=2'
vgate_assert c1 serial-contains 'rx-go-fileman-chain-ok'
vgate_assert c1 serial-absent 'gomail: account missing host'
vgate_assert c1 serial-absent 'gomail: refuse'
vgate_assert c1 serial-absent 'gomail: error'
vgate_assert c1 serial-absent 'gofiles: contact refused'
vgate_assert c1 serial-absent '[EXC] parking:'
vgate_assert c1 serial-absent 'exited status=139'
vgate_assert c1 python <<'PY'
import os, sys
log = open(os.path.join(os.environ["RUN_DIR"], "chainmaild-27465.log")).read()
need = ["c0 tls ok", "c0 rx EHLO virelai",
        "c0 rx AUTH PLAIN AGdhdGUAZ2F0ZS1wYXNz",
        "c0 rx MAIL FROM:<gate@fixture.local>",
        "c0 rx RCPT TO:<grace@example.com>",
        "c0 rx DATA", "c0 rx .", "c0 rx QUIT",
        "tx 250 2.0.0 queued as m001"]
missing = [n for n in need if n not in log]
if missing:
    sys.exit("chain smtp fixture transcript missing: %r\n%s" % (missing, log))
PY

vgate_assert c2 serial-contains 'vf: clone CHAINMAIL.TXT -> GOMAIL.TXT ok'
vgate_assert c2 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert c2 serial-contains 'gofiles: list /host/FMV n=1'
vgate_assert c2 serial-contains 'gofiles: entry CONTACT.VCF file'
vgate_assert c2 serial-contains 'gofiles: menu CONTACT.VCF mime=text/vcard apps=5'
vgate_assert c2 serial-contains 'gofiles: menu openwith CONTACT.VCF mime=text/vcard candidates=5'
vgate_assert c2 serial-contains 'gofiles: open chose CONTACT.VCF type=text handler=GOFILES.ELF'
vgate_assert c2 serial-contains 'gofiles: open launched CONTACT.VCF handler=GOFILES.ELF pid='
vgate_assert c2 serial-contains 'gofiles: quicklook CONTACT.VCF kind=contact'
vgate_assert c2 serial-contains 'gofiles: contact fn=Grace Hopper'
vgate_assert c2 serial-contains 'gofiles: contact email=grace@example.com'
vgate_assert c2 serial-contains 'gofiles: contact done cards=1'
vgate_assert c2 serial-contains 'gofiles: contact mail grace@example.com handler=GOMAIL.ELF'
vgate_assert c2 serial-contains 'gofiles: open launched grace@example.com handler=GOMAIL.ELF pid='
vgate_assert c2 serial-contains 'gomail: account /host/GOMAIL.TXT'
vgate_assert c2 serial-contains 'gomail: secret mail-gate'
vgate_assert c2 serial-contains 'gomail: dial 10.0.0.2 465 tls'
vgate_assert c2 serial-contains 'gomail: smtp ready'
vgate_assert c2 serial-contains 'gomail: mail gate@fixture.local'
vgate_assert c2 serial-contains 'gomail: rcpt grace@example.com'
vgate_assert c2 serial-contains 'gomail: sent bytes='
vgate_assert c2 serial-contains 'gomail: closed'
vgate_assert c2 serial-contains 'dui close: closed=3'
vgate_assert c2 serial-contains 'dui close: closed=2'
vgate_assert c2 serial-contains 'rx-go-fileman-chain-ok'
vgate_assert c2 serial-absent 'gomail: account missing host'
vgate_assert c2 serial-absent 'gomail: refuse'
vgate_assert c2 serial-absent 'gomail: error'
vgate_assert c2 serial-absent 'gofiles: contact refused'
vgate_assert c2 serial-absent '[EXC] parking:'
vgate_assert c2 serial-absent 'exited status=139'
vgate_assert c2 python <<'PY'
import os, sys
log = open(os.path.join(os.environ["RUN_DIR"], "chainmaild-27465.log")).read()
need = ["c1 tls ok", "c1 rx EHLO virelai",
        "c1 rx AUTH PLAIN AGdhdGUAZ2F0ZS1wYXNz",
        "c1 rx MAIL FROM:<gate@fixture.local>",
        "c1 rx RCPT TO:<grace@example.com>",
        "c1 rx DATA", "c1 rx .", "c1 rx QUIT",
        "tx 250 2.0.0 queued as m001"]
missing = [n for n in need if n not in log]
if missing:
    sys.exit("chain smtp fixture transcript missing: %r\n%s" % (missing, log))
PY

vgate_assert c3 serial-contains 'vf: clone CHAINMAIL.TXT -> GOMAIL.TXT ok'
vgate_assert c3 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert c3 serial-contains 'gofiles: list /host/FMV n=1'
vgate_assert c3 serial-contains 'gofiles: entry CONTACT.VCF file'
vgate_assert c3 serial-contains 'gofiles: menu CONTACT.VCF mime=text/vcard apps=5'
vgate_assert c3 serial-contains 'gofiles: menu openwith CONTACT.VCF mime=text/vcard candidates=5'
vgate_assert c3 serial-contains 'gofiles: open chose CONTACT.VCF type=text handler=GOFILES.ELF'
vgate_assert c3 serial-contains 'gofiles: open launched CONTACT.VCF handler=GOFILES.ELF pid='
vgate_assert c3 serial-contains 'gofiles: quicklook CONTACT.VCF kind=contact'
vgate_assert c3 serial-contains 'gofiles: contact fn=Grace Hopper'
vgate_assert c3 serial-contains 'gofiles: contact email=grace@example.com'
vgate_assert c3 serial-contains 'gofiles: contact done cards=1'
vgate_assert c3 serial-contains 'gofiles: contact mail grace@example.com handler=GOMAIL.ELF'
vgate_assert c3 serial-contains 'gofiles: open launched grace@example.com handler=GOMAIL.ELF pid='
vgate_assert c3 serial-contains 'gomail: account /host/GOMAIL.TXT'
vgate_assert c3 serial-contains 'gomail: secret mail-gate'
vgate_assert c3 serial-contains 'gomail: dial 10.0.0.2 465 tls'
vgate_assert c3 serial-contains 'gomail: smtp ready'
vgate_assert c3 serial-contains 'gomail: mail gate@fixture.local'
vgate_assert c3 serial-contains 'gomail: rcpt grace@example.com'
vgate_assert c3 serial-contains 'gomail: sent bytes='
vgate_assert c3 serial-contains 'gomail: closed'
vgate_assert c3 serial-contains 'dui close: closed=3'
vgate_assert c3 serial-contains 'dui close: closed=2'
vgate_assert c3 serial-contains 'rx-go-fileman-chain-ok'
vgate_assert c3 serial-absent 'gomail: account missing host'
vgate_assert c3 serial-absent 'gomail: refuse'
vgate_assert c3 serial-absent 'gomail: error'
vgate_assert c3 serial-absent 'gofiles: contact refused'
vgate_assert c3 serial-absent '[EXC] parking:'
vgate_assert c3 serial-absent 'exited status=139'
vgate_assert c3 python <<'PY'
import os, sys
log = open(os.path.join(os.environ["RUN_DIR"], "chainmaild-27465.log")).read()
need = ["c2 tls ok", "c2 rx EHLO virelai",
        "c2 rx AUTH PLAIN AGdhdGUAZ2F0ZS1wYXNz",
        "c2 rx MAIL FROM:<gate@fixture.local>",
        "c2 rx RCPT TO:<grace@example.com>",
        "c2 rx DATA", "c2 rx .", "c2 rx QUIT",
        "tx 250 2.0.0 queued as m001"]
missing = [n for n in need if n not in log]
if missing:
    sys.exit("chain smtp fixture transcript missing: %r\n%s" % (missing, log))
PY

# --- M200b (#3384): run 23 — a .js opens through the Script dispatch -----
# GOFILES in /host/FMJS on the kernel desktop (the run 01–10 shape), one
# file so Enter's target is unambiguous. The mime table's new Script
# family names the bytes application/javascript, the registry default
# execs QJS.BIN on the bare script path, and the console-only engine's
# print output lands on the sink the decision marker names — the child's
# inherited console stream, serial-observable. (`--receipt=` was the
# other candidate; the desk's share is custom-virtio, where the
# receipt's createExclusive answers Unsupported — a sink the share
# cannot keep is not a sink this leg names.) QJS.BIN's contained opens
# need object ops the custom channel lacks (virtio_file.zig: ops==null),
# so this leg arms the seeded share on virtio-fs too — the live-dev-loop
# --cvc-file + --virtio-fs same-dir pattern — which is also the honest
# desk answer: script runs need the virtio-fs share. The closing script
# waits on the kernel's own `procs QJS.BIN exited status=0` — the engine
# really ran to completion — before tearing the window down.
vgate_setup_python <<'PY'
import os, shutil, subprocess, sys
share = os.environ.get("VG_SHARE") or os.path.join(os.environ["RUN_DIR"], "share")
# QJS.BIN is the offline product link — build it the way live-quickjs does.
subprocess.run([sys.executable, "tools/js-client/build.py", "build",
                "--output", ".build/js-client/QJS.BIN"], check=True)
shutil.copy(".build/js-client/QJS.BIN", os.path.join(share, "QJS.BIN"))
fmjs = os.path.join(share, "FMJS")
os.makedirs(fmjs, exist_ok=True)
with open(os.path.join(fmjs, "HELLO.JS"), "w") as f:
    f.write("print('fileman-js-opened');\n")
print("staged QJS.BIN + FMJS/HELLO.JS")
PY

vgate_file script-23.txt <<'EOF'
exec GOFILES.ELF /host/FMJS
EOF

vgate_file script3-23.txt <<'EOF'
dui close 2
echo rx-go-fileman-js-ok
EOF

vgate_run 23 -- \
    --screen '$RUN_DIR/fileman-js-screen' \
    --input --via-virtio \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-23.txt' \
    --input-chords 'return' \
    --input-chords-after 'gofiles: ready' \
    --script3 '$RUN_DIR/script3-23.txt' \
    --script3-after 'procs QJS.BIN exited status=0' \
    --script-expect 'rx-go-fileman-js-ok' --timeout 240

vgate_assert 23 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 23 serial-contains 'gofiles: list /host/FMJS n=1'
vgate_assert 23 serial-contains 'gofiles: entry HELLO.JS file'

# The dispatch: the DECISION (model) pairs with the named console sink,
# then the OUTCOME marker after vi.Exec returned.
vgate_assert 23 serial-contains 'gofiles: open file HELLO.JS type=script handler=QJS.BIN'
vgate_assert 23 serial-contains 'gofiles: open console HELLO.JS'
vgate_assert 23 serial-contains 'gofiles: open launched HELLO.JS handler=QJS.BIN pid='

# The output lands where the card said it would: the script's print on
# the inherited console stream; the engine's own clean-exit line plus
# the kernel's exit report close the proof.
vgate_assert 23 serial-contains 'fileman-js-opened'
vgate_assert 23 serial-contains 'qjs: clean'
vgate_assert 23 serial-contains 'procs QJS.BIN exited status=0'

vgate_assert 23 serial-contains 'dui close: closed=2'
vgate_assert 23 serial-contains 'rx-go-fileman-js-ok'
vgate_assert 23 serial-absent 'gofiles: open refused HELLO.JS'
vgate_assert 23 serial-absent 'gofiles: open launch refused'
vgate_assert 23 serial-absent '[EXC] parking:'
vgate_assert 23 serial-absent 'exited status=139'

# --- #3915: run 24 — a directory drag carries, a second GOFILES receives ---
# Two real GOFILES windows under an explicit GOTABWM, split v. The sender
# sits in FMC over a folder with a nested file, a deeper file, and an EMPTY
# directory (plus OUTSIDE.TXT that must NOT ride along); the receiver sits in
# FMDROP over a pre-existing SUB.TAR whose bytes must survive. One HID drag off
# the SUB row carries `archive`; the seat admits it against the receiver's
# expanded opens= row, the receiver validates and saves SUB-1.TAR (the
# root-derived name takes the collision alternate), refreshes, and opens it
# in the existing archive browser. The chord lane waits on the RECEIVER's own
# first listing, so both windows are registered and the collision is visible
# before the split. ctrl-2 (the dogfood dwell: the seat's focus lands on its
# queue drain, not on the injection) focuses the receiver, Return descends the
# saved archive's root member — the listed DEEP/EMPTY/INNER.TXT rows are the
# no-extraction proof.
vgate_setup_python <<'PY'
import os, sys
share = os.environ.get("VG_SHARE") or os.path.join(os.environ["RUN_DIR"], "share")
fmc = os.path.join(share, "FMC")
sub = os.path.join(fmc, "SUB")
deep = os.path.join(sub, "DEEP")
empty = os.path.join(sub, "EMPTY")
os.makedirs(deep, exist_ok=True)
os.makedirs(empty, exist_ok=True)
with open(os.path.join(sub, "INNER.TXT"), "w") as f:
    f.write("carry-inner-alpha\n")
with open(os.path.join(deep, "NESTED.TXT"), "w") as f:
    f.write("nested-carry\n")
# Outside the dragged subtree: a complete carry must not sweep the parent.
with open(os.path.join(fmc, "OUTSIDE.TXT"), "w") as f:
    f.write("outside-the-carry\n")
fmdrop = os.path.join(share, "FMDROP")
os.makedirs(fmdrop, exist_ok=True)
with open(os.path.join(fmdrop, "SUB.TAR"), "wb") as f:
    f.write(b"PRIOR-DESTINATION-MUST-SURVIVE\n")
# The archive length is fixed by the seeded bytes: 2 terminator blocks +
# five headers (SUB, DEEP, EMPTY and the two files) + the two 512-byte
# padded file bodies. INNER.TXT is 18 B, NESTED.TXT 13 B.
want = 1024 + 5 * 512 + 512 + 512
print("staged FMC/SUB{DEEP/NESTED.TXT,EMPTY,INNER.TXT} + FMDROP/SUB.TAR; "
      "expected archive bytes=%d" % want)
PY

vgate_file script-24.txt <<'EOF'
set GOMAXPROCS=1
vf rm GOTABWM.DEMO
vf rm SESSION.TABS
wm
exec GOTABWM.ELF
EOF

vgate_file script2-24.txt <<'EOF'
dui focus 0
exec GOFILES.ELF /host/FMC
EOF

vgate_file script3-24.txt <<'EOF'
exec GOFILES.ELF /host/FMDROP
EOF

vgate_run 24 -- \
    --screen '$RUN_DIR/fileman-carry-screen' \
    --via-virtio \
    --script '$RUN_DIR/script-24.txt' \
    --script2 '$RUN_DIR/script2-24.txt' \
    --script2-after 'gotabwm: win focus' \
    --script3 '$RUN_DIR/script3-24.txt' \
    --script3-after 'gofiles: ready' \
    --input-chords 'ctrl-1,ctrl-shift-v' \
    --input-chords-after 'gofiles: list /host/FMDROP n=1' \
    --pointer-virtio '40,84,d;200,222;320,262;480,302;900,382,u' \
    --pointer-virtio-after 'gotabwm: split v' \
    --input-chords2 'ctrl-2,ctrl-2,ctrl-2,ctrl-2,ctrl-2,ctrl-2,ctrl-2,ctrl-2,ctrl-2,return' \
    --input-chords2-after 'gofiles: tar open SUB-1.TAR entries=5' \
    --screenshot-after 'gofiles: entry INNER.TXT file' \
    --script-expect 'gofiles: entry INNER.TXT file' --script-expect-tail 8 --timeout 300

vgate_assert 24 serial-contains 'exec: loaded GOTABWM.ELF'
vgate_assert 24 serial-contains 'gotabwm: registered'
vgate_assert 24 serial-contains 'exec: loaded GOFILES.ELF'
vgate_assert 24 serial-contains 'gotabwm: split v'
vgate_assert 24 serial-contains 'x=640 y=22 w=640 h=670'
# The sender: SUB is a dirs-first row 0, and the held move armed the archive
# offer with the complete encoded length.
vgate_assert 24 serial-contains 'gofiles: list /host/FMC n=2'
vgate_assert 24 serial-contains 'gofiles: entry SUB dir'
vgate_assert 24 serial-contains 'gofiles: entry OUTSIDE.TXT file'
vgate_assert 24 serial-contains 'gofiles: drag arm SUB archive len=4608'
# The seat's half: the archive MIME is admitted by the receiver's opens= row
# and delivered with the same staged bytes.
vgate_assert 24 serial-contains 'gotabwm: drag arm id='
vgate_assert 24 serial-contains ' mime=archive len=4608'
vgate_assert 24 serial-contains 'gotabwm: drag over id='
vgate_assert 24 serial-contains 'accept=1'
vgate_assert 24 serial-contains 'gotabwm: drag drop id='
vgate_assert 24 serial-contains ' mime=archive'
vgate_assert 24 serial-contains 'gofiles: drag end delivered win='
# The receiver: the collision took SUB-1.TAR, the archive opened in place,
# and descending its root listed the nested file and the empty directory.
vgate_assert 24 serial-contains 'gofiles: list /host/FMDROP n=1'
vgate_assert 24 serial-contains 'gofiles: drop saved SUB-1.TAR bytes=4608 entries=5 root=SUB'
vgate_assert 24 serial-contains 'gofiles: list /host/FMDROP n=2'
vgate_assert 24 serial-contains 'gofiles: tar open SUB-1.TAR entries=5'
vgate_assert 24 serial-contains 'gofiles: cd /host/FMDROP/SUB-1.TAR/SUB/'
vgate_assert 24 serial-contains 'gofiles: entry DEEP dir'
vgate_assert 24 serial-contains 'gofiles: entry EMPTY dir'
vgate_assert 24 serial-contains 'gofiles: entry INNER.TXT file'
# No refusal and no extraction: the sender carried, nothing was torn down.
vgate_assert 24 serial-absent 'gofiles: drag refused SUB'
vgate_assert 24 serial-absent 'gofiles: drop refused'
vgate_assert 24 serial-absent 'gofiles: tar refused SUB-1.TAR'
vgate_assert 24 serial-absent '[EXC] parking:'
vgate_assert 24 serial-absent 'exited status=139'

# The share is the byte-level proof: the pre-existing SUB.TAR kept its bytes,
# the saved SUB-1.TAR is a readable archive with exactly the seeded members,
# and no member was extracted beside it.
vgate_assert 24 python <<'PY'
import os, sys, tarfile
share = os.environ["VG_SHARE"]
fmdrop = os.path.join(share, "FMDROP")
prior = open(os.path.join(fmdrop, "SUB.TAR"), "rb").read()
if prior != b"PRIOR-DESTINATION-MUST-SURVIVE\n":
    sys.exit("colliding destination was rewritten: %r" % prior)
saved = os.path.join(fmdrop, "SUB-1.TAR")
data = open(saved, "rb").read()
if len(data) != 1024 + 5 * 512 + 512 + 512:
    sys.exit("saved archive length %d" % len(data))
with tarfile.open(saved, "r:") as tf:
    members = tf.getmembers()
    names = [m.name for m in members]
    want = ["SUB", "SUB/DEEP", "SUB/DEEP/NESTED.TXT",
            "SUB/EMPTY", "SUB/INNER.TXT"]
    if names != want:
        sys.exit("saved archive members %r != %r" % (names, want))
    kinds = {m.name: ("dir" if m.isdir() else "file") for m in members}
    if kinds["SUB"] != "dir" or kinds["SUB/EMPTY"] != "dir":
        sys.exit("directory members lost their kind: %r" % kinds)
    body = {m.name: tf.extractfile(m).read() for m in members if m.isfile()}
    if body["SUB/INNER.TXT"] != b"carry-inner-alpha\n":
        sys.exit("INNER.TXT bytes %r" % body["SUB/INNER.TXT"])
    if body["SUB/DEEP/NESTED.TXT"] != b"nested-carry\n":
        sys.exit("NESTED.TXT bytes %r" % body["SUB/DEEP/NESTED.TXT"])
    if "SUB/OUTSIDE.TXT" in names or "OUTSIDE.TXT" in names:
        sys.exit("the carry swept the parent: %r" % names)
listing = sorted(os.listdir(fmdrop))
if listing != ["SUB-1.TAR", "SUB.TAR"]:
    sys.exit("receiver directory holds extracted/extra entries: %r" % listing)
print("carry bytes: prior SUB.TAR intact, SUB-1.TAR %d bytes, members %r, "
      "no extraction" % (len(data), names))
PY

# The receiver pane really paints the opened archive (not just a serial
# receipt): count ink in the right pane's body band of the real scanout.
# The split's hosted pane starts at the scanout top (layout y=0), so the
# 2x capture puts the title/toolbar at y=44..90 and the rows just below;
# the band spans the pane's client rows, not the rail.
vgate_assert 24 snapshot 'fileman-carry-screen-after' <<'PY'
import struct, sys, zlib

d = open(sys.argv[1], "rb").read()
assert d[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG scanout"
pos = 8
idat = b""
w = h = ct = 0
while pos < len(d):
    n, typ = struct.unpack(">I4s", d[pos:pos + 8])
    chunk = d[pos + 8:pos + 8 + n]
    if typ == b"IHDR":
        w, h, depth, ct = struct.unpack(">IIBB", chunk[:10])
        assert depth == 8, "unexpected PNG depth"
    elif typ == b"IDAT":
        idat += chunk
    pos += 12 + n
assert (w, h) == (2560, 1440), "wanted 2560x1440 scanout, got %dx%d" % (w, h)
bpp = 4 if ct == 6 else 3
raw = zlib.decompress(idat)
stride = w * bpp
out = bytearray()
prev = bytearray(stride)
i = 0
for _ in range(h):
    filt = raw[i]
    i += 1
    row = bytearray(raw[i:i + stride])
    i += stride
    if filt == 1:
        for x in range(bpp, stride):
            row[x] = (row[x] + row[x - bpp]) & 0xff
    elif filt == 2:
        for x in range(stride):
            row[x] = (row[x] + prev[x]) & 0xff
    elif filt == 3:
        for x in range(stride):
            left = row[x - bpp] if x >= bpp else 0
            row[x] = (row[x] + ((left + prev[x]) >> 1)) & 0xff
    elif filt == 4:
        for x in range(stride):
            left = row[x - bpp] if x >= bpp else 0
            up = prev[x]
            up_left = prev[x - bpp] if x >= bpp else 0
            p = left + up - up_left
            pa, pb, pc = abs(p - left), abs(p - up), abs(p - up_left)
            pred = (left if pa <= pb and pa <= pc else up if pb <= pc else up_left)
            row[x] = (row[x] + pred) & 0xff
    out += row
    prev = row

ink = 0
for y in range(88, 600):
    for x in range(1290, 2540):
        k = (y * w + x) * bpp
        r, g, b = out[k], out[k + 1], out[k + 2]
        if max(r, g, b) >= 120 and r + g + b >= 320:
            ink += 1
print("directory-carry receiver paint: ink pixels=%d" % ink)
assert ink >= 150, "the receiver pane painted no archive rows"
PY

# --- M224c (#4105) runs 25/26: bounded ZIP browse/extract/create -----------
# Run 25 first reads one hostile container's named refusal (a byte after the
# exact EOCD), then browses the good archive, QuickLooks its text member, and
# extracts with `z`. Run 26 marks two real files and creates MARKS.ZIP; the
# host Python assert parses the emitted archive byte-for-byte as a ZIP and
# checks determinism-critical stored method, order, CRCs, and payload bytes.
vgate_file script-25.txt <<'EOFZ'
exec GOFILES.ELF /host/FMZB
EOFZ

vgate_file script2-25.txt <<'EOFZ'
dui close 2
echo rx-go-fileman-zip-ok
EOFZ

vgate_file script-26.txt <<'EOFZ'
exec GOFILES.ELF /host/FMZC
EOFZ

vgate_file script2-26.txt <<'EOFZ'
dui close 2
echo rx-go-fileman-zip-create-ok
EOFZ

vgate_file script-27.txt <<'EOFZ'
exec GOFILES.ELF /host/FMZBIG
EOFZ

vgate_file script2-27.txt <<'EOFZ'
dui close 2
echo rx-go-fileman-zip-big-ok
EOFZ

vgate_file script-28.txt <<'EOFZ'
exec GOFILES.ELF /host/FMZLN
EOFZ

vgate_file script2-28.txt <<'EOFZ'
dui close 2
echo rx-go-fileman-zip-special-ok
EOFZ

vgate_file script-29.txt <<'EOFZ'
exec GOFILES.ELF /disk
EOFZ

vgate_file script2-29.txt <<'EOFZ'
vf cat /disk/MARKS.ZIP
dui close 2
echo rx-go-fileman-zip-disk-ok
EOFZ

vgate_file ziproot.expected <<'EOFZ'
zip-root-body
EOFZ

vgate_setup_python <<'PY'
import os, zipfile
share = os.environ.get("VG_SHARE") or os.path.join(os.environ["RUN_DIR"], "share")
fmzb = os.path.join(share, "FMZB")
os.makedirs(fmzb, exist_ok=True)
os.makedirs(os.path.join(fmzb, "out"), exist_ok=True)
good = os.path.join(fmzb, "IN.ZIP")
with zipfile.ZipFile(good, "w", compression=zipfile.ZIP_STORED) as z:
    z.writestr("ROOT.TXT", b"zip-root-body\n")
    z.writestr("DEEP/INNER.TXT", b"zip-inner-body\n")
    z.writestr("DEEP/EMPTY/", b"")
with open(good, "rb") as f:
    badbytes = f.read() + b"X"
with open(os.path.join(fmzb, "BAD.ZIP"), "wb") as f:
    f.write(badbytes)
fmzc = os.path.join(share, "FMZC")
os.makedirs(fmzc, exist_ok=True)
with open(os.path.join(fmzc, "A.TXT"), "w") as f:
    f.write("zip-create-a\n")
with open(os.path.join(fmzc, "B.TXT"), "w") as f:
    f.write("zip-create-b\n")
os.makedirs(os.path.join(fmzc, "TREE", "SUB"), exist_ok=True)
os.makedirs(os.path.join(fmzc, "TREE", "EMPTY"), exist_ok=True)
with open(os.path.join(fmzc, "TREE", "SUB", "LEAF.TXT"), "w") as f:
    f.write("zip-create-leaf\n")

# Run 27: one 300 KiB input, deliberately above the 256 KiB document
# ceiling that once truncated creation input but below ZIP's 2 MiB member cap.
fmzbig = os.path.join(share, "FMZBIG")
os.makedirs(fmzbig, exist_ok=True)
with open(os.path.join(fmzbig, "BIG.BIN"), "wb") as f:
    f.write(bytes((i * 37 + 11) % 251 for i in range(300 * 1024)))

# Run 28: real VirtioFS special inputs. The symlink is exactly the case
# slot-79 can only surface as EACCES; the FIFO proves a metadata kind the
# backend does expose is still named device_entry.
fmzln = os.path.join(share, "FMZLN")
os.makedirs(fmzln, exist_ok=True)
with open(os.path.join(fmzln, "TARGET.TXT"), "w") as f:
    f.write("zip-link-target\n")
os.symlink("TARGET.TXT", os.path.join(fmzln, "LINK.TXT"))
os.mkfifo(os.path.join(fmzln, "FIFO"))

# Run 29: the populated 16 MiB VLFS golden carries a static recursive DOCS
# tree, so creation exercises the production /disk listing and pinned
# publication path rather than a host fake.
from pathlib import Path
img = None
for line in Path("kernel/src/vlfs/testdata/populated-16m.regions").read_text().splitlines():
    if not line or line.startswith("#") or line == "vlfs-regions 1":
        continue
    if line.startswith("bytes "):
        img = bytearray(int(line[6:]))
        continue
    off, hexs = line.split(" ", 1)
    img[int(off):int(off) + len(hexs) // 2] = bytes.fromhex(hexs)
assert img is not None and len(img) == 16 * 1024 * 1024
Path(os.environ["RUN_DIR"], "zip-vlfs.img").write_bytes(bytes(img))
PY

vgate_run 25 -- \
    --screen '$RUN_DIR/fileman-zip-screen' \
    --input --via-virtio \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-25.txt' \
    --input-chords 'j,return,j,return,return,j,space,space,backspace,z,/,o,u,t,return,backspace' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-25.txt' \
    --script2-after 'gofiles: zip close IN.ZIP' \
    --script-expect 'rx-go-fileman-zip-ok' --timeout 240

vgate_assert 25 serial-contains 'gofiles: zip refused BAD.ZIP trailing_data'
vgate_assert 25 serial-contains 'gofiles: zip open IN.ZIP entries=3'
vgate_assert 25 serial-contains 'gofiles: entry ROOT.TXT file'
vgate_assert 25 serial-contains 'gofiles: quicklook INNER.TXT kind=text lines=1'
vgate_assert 25 serial-contains 'gofiles: zip extract IN.ZIP files=2 dir=out'
vgate_assert 25 serial-contains 'gofiles: zip close IN.ZIP'
vgate_assert 25 serial-contains 'rx-go-fileman-zip-ok'
vgate_assert 25 share-equals FMZB/out/ROOT.TXT ziproot.expected
vgate_assert 25 python <<'PY'
import os, sys
base = os.path.join(os.environ["VG_SHARE"], "FMZB", "out")
inner = os.path.join(base, "DEEP", "INNER.TXT")
if open(inner, "rb").read() != b"zip-inner-body\n":
    sys.exit("nested extraction bytes wrong")
if not os.path.isdir(os.path.join(base, "DEEP", "EMPTY")):
    sys.exit("explicit empty directory was not preserved")
print("zip extraction: nested file bytes and empty directory present")
PY
vgate_assert 25 serial-absent 'gofiles: zip read-only extract'
vgate_assert 25 serial-absent '[EXC] parking:'
vgate_assert 25 serial-absent 'exited status=139'

vgate_run 26 -- \
    --screen '$RUN_DIR/fileman-zip-create-screen' \
    --input --via-virtio \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-26.txt' \
    --input-chords 'm,j,m,j,m,z' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-26.txt' \
    --script2-after 'gofiles: zip create MARKS.ZIP entries=4' \
    --script-expect 'rx-go-fileman-zip-create-ok' --timeout 240

vgate_assert 26 serial-contains 'gofiles: zip create MARKS.ZIP entries=4 bytes='
vgate_assert 26 serial-contains 'rx-go-fileman-zip-create-ok'
vgate_assert 26 python <<'PY'
import os, zipfile
path = os.path.join(os.environ["VG_SHARE"], "FMZC", "MARKS.ZIP")
with zipfile.ZipFile(path, "r") as z:
    names = z.namelist()
    assert names == ["A.TXT", "B.TXT", "TREE/EMPTY/", "TREE/SUB/LEAF.TXT"], "entry order %r" % names
    assert z.read("A.TXT") == b"zip-create-a\n"
    assert z.read("B.TXT") == b"zip-create-b\n"
    assert z.read("TREE/SUB/LEAF.TXT") == b"zip-create-leaf\n"
    assert z.getinfo("TREE/EMPTY/").is_dir()
    assert "TREE/" not in names and "TREE/SUB/" not in names, "non-empty parents must be implicit"
    for info in z.infolist():
        assert info.compress_type == zipfile.ZIP_STORED, "non-stored method"
        assert info.create_version == 20 and info.extract_version == 10
        assert info.date_time == (1980, 1, 1, 0, 0, 0), info.date_time
print("created zip: stored deterministic entries %r" % names)
PY
vgate_assert 26 serial-absent 'gofiles: zip create refused'
vgate_assert 26 serial-absent '[EXC] parking:'
vgate_assert 26 serial-absent 'exited status=139'

# Run 27 closes the large-file oracle in the VM: the input is 300 KiB,
# beyond the legacy 256 KiB document ceiling, and Python verifies the whole
# payload round-tripped into MARKS.ZIP rather than a valid-CRC prefix.
vgate_run 27 -- \
    --screen '$RUN_DIR/fileman-zip-big-screen' \
    --input --via-virtio \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-27.txt' \
    --input-chords 'm,z' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-27.txt' \
    --script2-after 'gofiles: zip create MARKS.ZIP entries=1' \
    --script-expect 'rx-go-fileman-zip-big-ok' --timeout 300

vgate_assert 27 serial-contains 'gofiles: zip create MARKS.ZIP entries=1 bytes='
vgate_assert 27 serial-contains 'rx-go-fileman-zip-big-ok'
vgate_assert 27 python <<'PY'
import binascii, os, zipfile
want = bytes((i * 37 + 11) % 251 for i in range(300 * 1024))
path = os.path.join(os.environ["VG_SHARE"], "FMZBIG", "MARKS.ZIP")
with zipfile.ZipFile(path, "r") as z:
    assert z.namelist() == ["BIG.BIN"], z.namelist()
    got = z.read("BIG.BIN")
assert len(got) == len(want), "large member length %d" % len(got)
assert got == want, "large member bytes differ"
print("large zip member round-trip: bytes=%d crc=0x%08x" % (len(got), binascii.crc32(got) & 0xffffffff))
PY
vgate_assert 27 serial-absent 'gofiles: zip create refused'
vgate_assert 27 serial-absent '[EXC] parking:'
vgate_assert 27 serial-absent 'exited status=139'

# Run 28 proves the production refusal shape for real VirtioFS special
# inputs: FIFO metadata is visible and names device_entry; a symlink is
# indistinguishable from access denial at the slot-79 errno boundary and
# therefore honestly names unsupported_entry rather than symlink_entry.
vgate_run 28 -- \
    --screen '$RUN_DIR/fileman-zip-special-screen' \
    --input --via-virtio \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-28.txt' \
    --input-chords 'm,z,m,j,m,z' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-28.txt' \
    --script2-after 'gofiles: zip create refused unsupported_entry' \
    --script-expect 'rx-go-fileman-zip-special-ok' --timeout 240

vgate_assert 28 serial-contains 'gofiles: zip create refused device_entry'
vgate_assert 28 serial-contains 'gofiles: zip create refused unsupported_entry'
vgate_assert 28 serial-contains 'rx-go-fileman-zip-special-ok'
vgate_assert 28 serial-absent 'gofiles: zip create MARKS.ZIP'
vgate_assert 28 serial-absent '[EXC] parking:'
vgate_assert 28 serial-absent 'exited status=139'

# Run 29 creates from the populated VLFS golden's recursive DOCS tree.
# After GOFILES publishes MARKS.ZIP beneath the pinned /disk root, `vf cat`
# reports the exact stream size and RFC-1071 checksum of the deterministic
# archive expected from the two emitted file rows (non-empty directories
# are implicit under D7).
vgate_run 29 -- \
    --screen '$RUN_DIR/fileman-zip-disk-screen' \
    --input --via-virtio \
    --virtio-fs '$RUN_DIR/share' \
    --data-disk '$RUN_DIR/zip-vlfs.img' \
    --script '$RUN_DIR/script-29.txt' \
    --input-chords 'm,z' \
    --input-chords-after 'gofiles: ready' \
    --script2 '$RUN_DIR/script2-29.txt' \
    --script2-after 'gofiles: zip create MARKS.ZIP entries=2' \
    --script-expect 'rx-go-fileman-zip-disk-ok' --timeout 240

vgate_assert 29 serial-contains 'vlfs: mounted /disk'
vgate_assert 29 serial-contains 'gofiles: zip create MARKS.ZIP entries=2 bytes=266'
vgate_assert 29 serial-contains 'vf: cat ok bytes=266'
vgate_assert 29 serial-contains 'cksum=0xe6bd'
vgate_assert 29 serial-contains 'rx-go-fileman-zip-disk-ok'
vgate_assert 29 serial-absent 'gofiles: zip create refused'
vgate_assert 29 serial-absent '[EXC] parking:'
vgate_assert 29 serial-absent 'exited status=139'

# --- M224e (#4107) runs 30-34: the round-trip journey ----------------------
# One share carries the document chain across five boots: GOFILES opens a
# seeded native workbook into GOSHEET, the sheet is edited and saved in
# place; GOEDIT exports the Unicode seed into the same bundle; GOFILES zips
# exactly those two artifacts and extracts the archive into the bundle's
# empty OUT directory; the extracted workbook reopens with its raw formulas
# and projects DISPLAY values to CSV; the extracted PDF renders in GOREADER
# and its text selection copies back to the kernel clipboard byte-for-byte.
# The chain uses the runs 25/26 bare-desktop shape: one app invocation per
# boot, markers stage every later input batch, and the share is the handoff.

vgate_file script-30.txt <<'EOFR'
exec GOFILES.ELF /host/FMRT/BUNDLE
EOFR

vgate_file script3-30.txt <<'EOFR'
dui close 3
dui close 2
echo rx-go-fileman-roundtrip-sheet-save
EOFR

vgate_file script-31.txt <<'EOFR'
exec GOEDIT.ELF /host/FMRT/SEED/UNISEED.TXT
EOFR

vgate_file script3-31.txt <<'EOFR'
dui close 2
echo rx-go-fileman-roundtrip-pdf-export
EOFR

vgate_file script-32.txt <<'EOFR'
exec GOFILES.ELF /host/FMRT/BUNDLE
EOFR

vgate_file script2-32.txt <<'EOFR'
dui close 2
echo rx-go-fileman-roundtrip-zip-ok
EOFR

vgate_file script-33.txt <<'EOFR'
exec GOFILES.ELF /host/FMRT/BUNDLE/OUT
EOFR

vgate_file script3-33.txt <<'EOFR'
dui close 3
dui close 2
echo rx-go-fileman-roundtrip-csv-ok
EOFR

vgate_file script-34.txt <<'EOFR'
exec -u0 GOREADER.ELF /host/FMRT/BUNDLE/OUT/UNICODE.PDF
EOFR

vgate_file script3-34.txt <<'EOFR'
clip
dui close 2
EOFR

vgate_file script4-34.txt <<'EOFR'
echo rx-go-fileman-roundtrip-copy-ok
EOFR

vgate_setup_python <<'PY'
import os, shutil, sys, zlib

share = os.environ.get("VG_SHARE") or os.path.join(os.environ["RUN_DIR"], "share")
for name, build in (("GOSHEET.ELF", "bash tools/go/build-gosheet.sh"),
                    ("GOREADER.ELF", "bash tools/go/build-goreader.sh")):
    src = os.path.join(".build", "go", name)
    if not os.path.exists(src):
        sys.exit(name + " missing (expected " + src + ") - build it first: " + build)
    shutil.copy(src, os.path.join(share, name))

# GOEDIT's Unicode export rasterizes through the bundled face cascade. The
# generic seed carries only part of it, so stage the complete frozen 8.3 set.
for share_name, repo_name in (
    ("FIRACODE.TTF", "FiraCode-Regular.ttf"),
    ("INTER.TTF", "Inter-Regular.ttf"),
    ("NOTOSERF.TTF", "NotoSerif-Regular.ttf"),
    ("NOTOHEB.TTF", "NotoSansHebrew-Regular.ttf"),
    ("NOTOARAB.TTF", "NotoNaskhArabic-Regular.ttf"),
    ("NOTOCJK.TTF", "NotoSansJP-Regular.ttf"),
):
    shutil.copy(os.path.join("image", "fonts", repo_name),
                os.path.join(share, share_name))

fmrt = os.path.join(share, "FMRT")
bundle = os.path.join(fmrt, "BUNDLE")
outdir = os.path.join(bundle, "OUT")
seed = os.path.join(fmrt, "SEED")
os.makedirs(outdir, exist_ok=True)
os.makedirs(seed, exist_ok=True)

# ADR 0063 v1: the body is the gosheet v2 state envelope. A1=2 with the
# cross-cell formulas B1=A1+A1 and C1=B1+A1; the cursor starts on A1 so the
# journey's first typed digit is a real edit, not navigation state.
def u16(n):
    return n.to_bytes(2, "little")
body = bytearray([2, 0, 0])
body += u16(0) + u16(0) + u16(3)
for col, row, raw in ((0, 0, b"2"), (1, 0, b"=a1+a1"), (2, 0, b"=b1+a1")):
    body += bytes([col, row]) + u16(len(raw)) + raw
body += b"\0"
book = bytearray(b"VLSHEET\0" + bytes([1]))
book += (zlib.crc32(bytes(body)) & 0xffffffff).to_bytes(4, "little") + body
with open(os.path.join(bundle, "WORK.SHEET"), "wb") as f:
    f.write(book)

line = "U é Γ ש ح あ"
assert len(line.encode("utf-8")) == 17
with open(os.path.join(seed, "UNISEED.TXT"), "wb") as f:
    f.write((line + "\n").encode("utf-8"))
print("round-trip staged: workbook=%dB unicode-seed=18B faces+apps ready" % len(book))
PY

# Run 30: the bundle listing puts OUT first and WORK.SHEET second. Enter on
# the workbook rows through the workbook MIME default into GOSHEET; typing 3
# over the seeded A1 and ctrl-s publishes the edited native document in place.
vgate_run 30 -- \
    --screen '$RUN_DIR/fileman-roundtrip-sheet-screen' \
    --input --via-virtio \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-30.txt' \
    --input-chords 'j,return' \
    --input-chords-after 'gofiles: list /host/FMRT/BUNDLE n=2' \
    --input-chords2 '3,return,ctrl-s' \
    --input-chords2-after 'gosheet: workbook formulas n=2' \
    --script3 '$RUN_DIR/script3-30.txt' \
    --script3-after 'gosheet: workbook save /host/FMRT/BUNDLE/WORK.SHEET' \
    --script-expect 'rx-go-fileman-roundtrip-sheet-save' --timeout 240

vgate_assert 30 serial-contains 'gofiles: open file WORK.SHEET type=workbook handler=GOSHEET.ELF'
vgate_assert 30 serial-contains 'gofiles: open launched WORK.SHEET handler=GOSHEET.ELF pid='
vgate_assert 30 serial-contains 'gosheet: workbook open /host/FMRT/BUNDLE/WORK.SHEET cells=3 fmts=0'
vgate_assert 30 serial-contains "gosheet: workbook formulas n=2 B1='=a1+a1'->4 C1='=b1+a1'->6"
vgate_assert 30 serial-contains "gosheet: set A1 := '3' -> 3"
vgate_assert 30 serial-contains 'gosheet: recalc B1 -> 6'
vgate_assert 30 serial-contains 'gosheet: recalc C1 -> 9'
vgate_assert 30 serial-contains 'gosheet: workbook save /host/FMRT/BUNDLE/WORK.SHEET n='
vgate_assert 30 serial-contains 'rx-go-fileman-roundtrip-sheet-save'
vgate_assert 30 serial-contains 'dui close: closed=3'
vgate_assert 30 serial-contains 'dui close: closed=2'
vgate_assert 30 share-contains 'FMRT/BUNDLE/WORK.SHEET' '=a1+a1'
vgate_assert 30 share-contains 'FMRT/BUNDLE/WORK.SHEET' '=b1+a1'
vgate_assert 30 serial-absent 'gosheet: workbook save refused'
vgate_assert 30 serial-absent '[EXC] parking:'
vgate_assert 30 serial-absent 'exited status=139'

# Run 31: GOEDIT exports the UTF-8 seed as a PDF inside the bundle. The
# picker pretypes UNISEED.TXT (11 runes); the absolute path keeps the source
# text outside the two-file bundle the ZIP leg marks.
vgate_run 31 -- \
    --screen '$RUN_DIR/fileman-roundtrip-pdf-screen' \
    --input --via-virtio \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-31.txt' \
    --input-chords 'ctrl-shift-s,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,backspace,/,h,o,s,t,/,F,M,R,T,/,B,U,N,D,L,E,/,U,N,I,C,O,D,E,.,P,D,F,return' \
    --input-chords-after 'goedit: present' \
    --script3 '$RUN_DIR/script3-31.txt' \
    --script3-after 'edit: export pdf /host/FMRT/BUNDLE/UNICODE.PDF' \
    --script-expect 'rx-go-fileman-roundtrip-pdf-export' --timeout 240

vgate_assert 31 serial-contains 'goedit: read /host/FMRT/SEED/UNISEED.TXT n=18'
vgate_assert 31 serial-contains 'goedit: pick save /host/FMRT/BUNDLE/UNICODE.PDF'
vgate_assert 31 serial-contains 'edit: export pdf /host/FMRT/BUNDLE/UNICODE.PDF pages=1 bytes='
vgate_assert 31 serial-contains ' subs=0'
vgate_assert 31 serial-contains 'rx-go-fileman-roundtrip-pdf-export'
vgate_assert 31 serial-contains 'dui close: closed=2'
vgate_assert 31 serial-absent 'edit: export refused'
vgate_assert 31 serial-absent '[EXC] parking:'
vgate_assert 31 serial-absent 'exited status=139'
vgate_assert 31 python <<'PY'
import os
path = os.path.join(os.environ["VG_SHARE"], "FMRT", "BUNDLE", "UNICODE.PDF")
data = open(path, "rb").read()
if not data.startswith(b"%PDF-1."):
    raise SystemExit("UNICODE.PDF bad header %r" % data[:16])
for name in (b"/uni00E9", b"/uni0393", b"/uni05E9", b"/uni062D", b"/uni3042"):
    if name not in data:
        raise SystemExit("exported PDF lacks Type3 Unicode glyph name " + repr(name))
print("round-trip Unicode export: %d bytes, uniXXXX glyph names present" % len(data))
PY

# Run 32: mark exactly the workbook and PDF (OUT is the unmarked directory
# row), create MARKS.ZIP, clear the marks, then z on the archive row extracts
# into the existing empty OUT directory through the zip prompt's /OUT suffix.
vgate_run 32 -- \
    --screen '$RUN_DIR/fileman-roundtrip-zip-screen' \
    --input --via-virtio \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-32.txt' \
    --input-chords 'j,m,j,m,z,M,home,j,z,/,O,U,T,return,backspace' \
    --input-chords-after 'gofiles: list /host/FMRT/BUNDLE n=3' \
    --script2 '$RUN_DIR/script2-32.txt' \
    --script2-after 'gofiles: zip extract MARKS.ZIP files=2 dir=OUT' \
    --script-expect 'rx-go-fileman-roundtrip-zip-ok' --timeout 240

vgate_assert 32 serial-contains 'gofiles: zip create MARKS.ZIP entries=2 bytes='
vgate_assert 32 serial-contains 'gofiles: zip open MARKS.ZIP entries=2'
vgate_assert 32 serial-contains 'gofiles: zip extract MARKS.ZIP files=2 dir=OUT'
vgate_assert 32 serial-contains 'rx-go-fileman-roundtrip-zip-ok'
vgate_assert 32 serial-absent 'gofiles: zip create refused'
vgate_assert 32 serial-absent 'gofiles: zip extract MARKS.ZIP refused'
vgate_assert 32 serial-absent '[EXC] parking:'
vgate_assert 32 serial-absent 'exited status=139'
vgate_assert 32 python <<'PY'
import os, zipfile
base = os.path.join(os.environ["VG_SHARE"], "FMRT", "BUNDLE")
path = os.path.join(base, "MARKS.ZIP")
with zipfile.ZipFile(path, "r") as z:
    names = z.namelist()
    if names != ["UNICODE.PDF", "WORK.SHEET"]:
        raise SystemExit("round-trip zip entries %r" % names)
    for name in names:
        want = open(os.path.join(base, name), "rb").read()
        if z.read(name) != want:
            raise SystemExit(name + " archived bytes differ")
        got = open(os.path.join(base, "OUT", name), "rb").read()
        if got != want:
            raise SystemExit(name + " extracted bytes differ")
print("round-trip zip: entries %r archive and extracted bytes exact" % names)
PY

# Run 33: GOFILES opens the extracted workbook through the workbook MIME
# row. The raw formulas recalculate to the edited values, and ctrl-e remains
# the CSV projection: host bytes carry display values, never formula source.
vgate_run 33 -- \
    --screen '$RUN_DIR/fileman-roundtrip-csv-screen' \
    --input --via-virtio \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-33.txt' \
    --input-chords 'j,return' \
    --input-chords-after 'gofiles: list /host/FMRT/BUNDLE/OUT n=2' \
    --input-chords2 'ctrl-e,/,h,o,s,t,/,F,M,R,T,/,V,A,L,U,E,S,.,C,S,V,return' \
    --input-chords2-after 'gosheet: workbook formulas n=2' \
    --script3 '$RUN_DIR/script3-33.txt' \
    --script3-after 'gosheet: export /host/FMRT/VALUES.CSV' \
    --script-expect 'rx-go-fileman-roundtrip-csv-ok' --timeout 240

vgate_assert 33 serial-contains 'gofiles: open file WORK.SHEET type=workbook handler=GOSHEET.ELF'
vgate_assert 33 serial-contains 'gofiles: open launched WORK.SHEET handler=GOSHEET.ELF pid='
vgate_assert 33 serial-contains 'gosheet: workbook open /host/FMRT/BUNDLE/OUT/WORK.SHEET cells=3 fmts=0'
vgate_assert 33 serial-contains "gosheet: workbook formulas n=2 B1='=a1+a1'->6 C1='=b1+a1'->9"
vgate_assert 33 serial-contains 'gosheet: export /host/FMRT/VALUES.CSV n=7'
vgate_assert 33 serial-contains 'rx-go-fileman-roundtrip-csv-ok'
vgate_assert 33 serial-contains 'dui close: closed=3'
vgate_assert 33 serial-contains 'dui close: closed=2'
vgate_assert 33 share-contains 'FMRT/BUNDLE/OUT/WORK.SHEET' '=a1+a1'
vgate_assert 33 share-contains 'FMRT/BUNDLE/OUT/WORK.SHEET' '=b1+a1'
vgate_assert 33 serial-absent 'gosheet: workbook open refused'
vgate_assert 33 serial-absent '[EXC] parking:'
vgate_assert 33 serial-absent 'exited status=139'
vgate_assert 33 python <<'PY'
import os
path = os.path.join(os.environ["VG_SHARE"], "FMRT", "VALUES.CSV")
want = b"3,6,9\r\n"
got = open(path, "rb").read()
if got != want:
    raise SystemExit("VALUES.CSV got %r want %r" % (got, want))
print("round-trip CSV projection: display values %r" % got)
PY

# Run 34: GOREADER opens the extracted PDF with the clipboard-capable exec
# (the bare boot has no seat primary lane). The pointer drag selects the one
# Unicode line; c publishes text/plain and monitor `clip` prints the bytes.
vgate_run 34 -- \
    --screen '$RUN_DIR/fileman-roundtrip-copy-screen' \
    --input --via-virtio \
    --virtio-fs '$RUN_DIR/share' \
    --script '$RUN_DIR/script-34.txt' \
    --pointer-virtio '80,95,d;80,95;80,95;80,95;300,95,u' \
    --pointer-virtio-after 'goreader: ready' \
    --input-string 'cq' \
    --input-string-after 'goreader: select n=17' \
    --script3 '$RUN_DIR/script3-34.txt' \
    --script3-after 'goreader: copy text/plain n=17' \
    --script4 '$RUN_DIR/script4-34.txt' \
    --script4-after 'dui close: closed=2' \
    --script-expect 'rx-go-fileman-roundtrip-copy-ok' --timeout 240

vgate_assert 34 serial-contains 'goreader: loaded UNICODE.PDF pages=1 816x1056 bytes='
vgate_assert 34 serial-contains 'goreader: ready'
vgate_assert 34 serial-contains 'goreader: select n=17'
vgate_assert 34 serial-contains 'goreader: copy text/plain n=17'
vgate_assert 34 serial-contains 'clip: U é Γ ש ح あ'
vgate_assert 34 serial-contains 'rx-go-fileman-roundtrip-copy-ok'
vgate_assert 34 serial-contains 'dui close: closed=2'
vgate_assert 34 serial-absent 'goreader: copy refused'
vgate_assert 34 serial-absent 'goreader: refuse'
vgate_assert 34 serial-absent '[EXC] parking:'
vgate_assert 34 serial-absent 'exited status=139'
