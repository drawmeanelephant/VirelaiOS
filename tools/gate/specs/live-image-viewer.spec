# live-image-viewer.spec -- M136d (#2770): five formats in one viewer, K=3.
# Third retarget of the M36 IMG5 gate (M71h #1567 moved it onto GOVIEW.ELF,
# M93e/M136b/M136c added the PNG/JPEG/GIF legs): vgate_repeat is spec-global,
# and this card's iteration IS one boot, so the seven per-format boots close
# into a single journey boot replayed three times.
#
# Each boot first raises WND.BIN (`wnd start`) — under a registered WM the
# composite paces on the scheduler tick, so the scanout is fresh while the
# shell is busy (the shim composite only runs in the shell's idle loop —
# snaps taken on it captured the bare desktop, observed). Then PNG, JPEG,
# GIF, SVG and QOI fixtures open in GOVIEW in sequence — the five viewers
# coexist (the window cap is 8), each new exec's window landing on top of
# the last. Every `gview: loaded` receipt is followed by an `fg` dwell
# (paint + composite settle), then an `echo snap-<fmt>` marker that fires
# that leg's kind-4 BGRX scanout snap, then a SECOND `fg` dwell that
# keeps the next exec ~5s away while the 3.5 MiB stream runs — the
# marker-settle idiom from go-calc run 05. Firing on the dwell's own END
# line raced the next `open:`: the request is queued host-side while the
# guest keeps running, and the observed snap showed the NEW window's
# `dui3` title over its still-empty client — an unfaded frame occluding
# the painted leg beneath. The padding dwell removes the race entirely.
# JPROG is the JPEG fixture with its SOF0 byte flipped to SOF2 in setup;
# its named refusal `gview: unsupported JPEG` is where the one `q` chord
# lands, ending the boot on the viewer's own exit 43. The SVG comes by
# path (GOFILES mime dispatch is M132b's row, covered by M143b); GOVIEW
# sniffs no SVG header, so it opens the 320x240 default window and its
# receipt honestly tags `???` while the decoded 64x64 still proves the
# raster. Issue #2975 made the GIF leg animated: TEST.GIF is the
# three-frame anim3_160x120.gif, and `--input-string '..'` presses the
# frame stepper twice so the serial carries `gview: frame 1/3`, `2/3`,
# `3/3` with three distinct pixel sums; the two presses now ride
# `--input-chords '.,.'` because Issue #2986's save-as leg owns the
# input-string channel: `$'sOUT.QOI\n'` is anchored to `snap-png` — AFTER
# the PNG snapshot, inside the padding dwell while the PNG viewer is still
# topmost — `s` raises GOVIEW's save picker, the typed name resolves to
# /host/OUT.QOI, Enter writes it. The anchor matters: cv-input paces even
# string chars per keystroke, and anchoring the picker to the same
# `snap-png` marker let its plate straddle snap-0 (observed 0/3, and a
# repeat black-client failure under host load). `snap-png-shot` is echoed
# after one full padding dwell, so the scanout has drained before the
# picker opens and the remaining dwell still completes the save. Then a
# SIXTH exec reopens OUT.QOI so
# `gview: loaded` proves the bytes we wrote are the bytes we show. The `q`
# for JPROG moved onto `--input-key` (keycode 12) because the chords
# channel now carries the frame steps.
#
# Issue #3155 (M180a) adds run 02 — the MOV leg, one boot replayed the
# same K=3 times: CLIP.MOV is stepped (the `.,.` chords anchored to its
# own loaded receipt), `-play`'d (two dwells over several 1 s loops of
# ten 100 ms samples, receipt `gview: video frames=10 elapsed_ms=
# decode_us_max=`), and refused by name as AVC1.MOV (`unsupported MOV
# codec=avc1` anchors the q that ends the boot on exit 43).
#
# Issue #3350 (M202a) adds run 03 — the Adam7 leg. Run 01's window cap is
# full, so IPNG.PNG (the pinned 160x120 RGB interlaced vector) gets its
# own boot: exec, marker-settle snap, `q` on the snap marker, exit 43.
# The scanout probe anchors the window like the PNG/JPEG probes and
# samples the raster against the vector's integer expressions.
#
# Issue #3385 (M202b) adds run 04 — the soun-track leg, on a `--sound`
# boot. AUD.MOV is CLIP.MOV grown a PCM sound track in setup (ten 4410 B
# sowt s16-mono samples = 22050 frames at 22050 Hz, exactly the video
# loop's one second, a 440 Hz sine). `-play` opens a mixer seat, decodes
# the track through virelai/pcm and pumps it paced by the queue's own
# EAGAIN; the loop receipt carries the mixer's completed-frame count and
# the named drift bound against the video clock. MP4A.MOV is the same
# shape with its sound entry fourcc named mp4a — the coded-codec
# refusal, pinned as `audio=skipped codec=mp4a` on its loaded receipt.
#
# Issue #3039 (M170e) adds a SEVENTH exec — the playback leg. Every
# scripted input channel is spent above (chords on the frame steps, the
# string on save-as, the key on JPROG's q), so play starts by argv:
# `GOVIEW.ELF -play /host/PLAY.GIF &` opens the ten-frame 50 ms fixture
# already playing on slot 95. Two `fg 5` dwells then cover several loops
# before JPROG's exec ends the boot; each wrap prints `gview: play
# frames=10 elapsed_ms=<t>` and the window assert (400–1500 ms) admits
# one busy-core loop under D3's no-forced-preemption rule. The stepper
# receipts stay pinned because playback advances silently — the loop
# receipt is its evidence, not a `gview: frame` line per tick.
#
# Issue #3994 adds run 05 — the folder-browsing leg. BRWS/ holds the
# stable order 01.PNG, 02.QOI, 03.JPG and malformed 04BAD.PNG beside
# non-image NOTES.TXT. Opening 02.QOI, the scripted n,n,p,f,r burst proves
# next, malformed exclusion by name, explicit wrap in both directions,
# fit-to-window geometry distinct from the zoom table, and the GOFILES
# reveal handoff.
#
# HOST PREREQUISITES (fail the gate honestly when missing):
#   bash tools/go/build-goview.sh   ->  .build/go/GOVIEW.ELF
#   bash tools/go/build-files.sh    ->  .build/go/GOFILES.ELF
#
# exec-order: assert-proven -- runs 01-02 end on `user-exec exited
# status=43`, which only the last foreground viewer's `q`-driven quit
# produces. Runs 03-04 launch their viewers as background jobs, so their
# exit evidence is the kernel's `procs GOVIEW.ELF exited status=43` row;
# run 05 ends on its guest shell marker after bounded `fg` dwells. Every
# acceptance fact is a serial assertion on output only the guest produces.

vgate_name live-image-viewer "M136d (#2770): one boot decodes PNG+JPEG+GIF+SVG+QOI in GOVIEW in sequence — size markers, scanout pixel probes, JPROG named refusal — K=3; run 03 (M202a #3350) pixel-compares an Adam7 interlaced PNG"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_repeat 3 BOOTS

vgate_setup_python <<'PYEOF'
import os, shutil, sys
rd = os.environ["RUN_DIR"]
share = os.environ.get("VG_SHARE") or os.path.join(rd, "share")
src = os.path.join(".build", "go", "GOVIEW.ELF")
if not os.path.exists(src):
    sys.exit("GOVIEW.ELF missing (expected " + src + ") - build it first: "
             "bash tools/go/build-goview.sh")
shutil.copy(src, os.path.join(share, "GOVIEW.ELF"))
# Run 05's reveal handoff execs the real file manager, not a marker stub.
files_src = os.path.join(".build", "go", "GOFILES.ELF")
if not os.path.exists(files_src):
    sys.exit("GOFILES.ELF missing (expected " + files_src + ") - build it first: "
             "bash tools/go/build-files.sh")
shutil.copy(files_src, os.path.join(share, "GOFILES.ELF"))
shutil.copy("tests/fixtures/png/viewer_160x120.png", os.path.join(share, "TEST.PNG"))
shutil.copy("user/go/webrender/testdata/jpeg/viewer_160x120.jpg",
            os.path.join(share, "TEST.JPG"))
shutil.copy("user/go/webrender/testdata/gif/anim3_160x120.gif",
            os.path.join(share, "TEST.GIF"))
shutil.copy("tests/fixtures/svg/acceptance/rect.svg", os.path.join(share, "TEST.SVG"))
shutil.copy("tests/fixtures/qoi/viewer_160x120.qoi", os.path.join(share, "TEST.QOI"))
shutil.copy("user/go/view/testdata/play10_160x120.gif",
            os.path.join(share, "PLAY.GIF"))
# Run 02's MOV legs: the committed ten-frame clip as CLIP.MOV, and AVC1 —
# the same file with its stsd sample-entry fourcc flipped jpeg->avc1,
# built exactly like JPROG (our own fixture, no external MOV needed).
shutil.copy("user/go/view/testdata/clip_160x120.mov",
            os.path.join(share, "CLIP.MOV"))
mov = open("user/go/view/testdata/clip_160x120.mov", "rb").read()
pos = mov.find(b"stsd")
assert pos > 0 and mov[pos + 16:pos + 20] == b"jpeg", \
    "MOV fixture lost its stsd jpeg sample entry"
avc = bytearray(mov)
avc[pos + 16:pos + 20] = b"avc1"
open(os.path.join(share, "AVC1.MOV"), "wb").write(bytes(avc))
# JPROG: the same JPEG with the SOF0 marker byte flipped to SOF2 — a
# progressive refusal built from our own fixture, no external JPEG needed.
jpg = open("user/go/webrender/testdata/jpeg/viewer_160x120.jpg", "rb").read()
pos = jpg.find(b"\xff\xc0")
assert pos > 0, "baseline fixture lost its SOF0 marker"
prog = bytearray(jpg)
prog[pos + 1] = 0xc2
open(os.path.join(share, "JPROG.JPG"), "wb").write(bytes(prog))
# M202a (#3350): run 03's fixture is the webrender corpus's pinned Adam7
# vector — the same bytes TestOwnedAdam7Corpus regenerates and
# stdlib-compares, so the gate and the host tests pin ONE fixture. The
# interlace byte (IHDR body[12], offset 28) is asserted here so a
# non-interlaced fixture can never stage this leg vacuously.
ipng = open("user/go/webrender/testdata/png/adam7-160x120.png", "rb").read()
assert ipng[:8] == b"\x89PNG\r\n\x1a\n" and ipng[12:16] == b"IHDR" \
    and ipng[28] == 1, "adam7 fixture lost its interlaced IHDR"
open(os.path.join(share, "IPNG.PNG"), "wb").write(ipng)
# M202b (#3385): run 04's MOV+audio legs. AUD.MOV is CLIP.MOV grown a
# soun track — the video trak travels verbatim, the audio samples land
# at the end of mdat, and both stco tables are repointed for the grown
# moov. MP4A.MOV is the same shape with the entry fourcc named mp4a.
import math, struct
def box(t, p): return struct.pack(">I", 8 + len(p)) + t + p
u32 = lambda v: struct.pack(">I", v)
u16 = lambda v: struct.pack(">H", v)
moov_at = mov.find(b"moov") - 4
mdat_at = mov.find(b"mdat") - 4
assert 0 < moov_at < mdat_at, "clip fixture lost its box layout"
ftyp, moov, mdat = mov[:moov_at], mov[moov_at:mdat_at], mov[mdat_at:]
moov_body, mdat_body = moov[8:], mdat[8:]
unity = (u32(0x10000) + u32(0) + u32(0) + u32(0) + u32(0x10000) + u32(0)
         + u32(0) + u32(0) + u32(0x40000000))
def soun_trak(codec, ch, bits, rate, nsamp, samp_bytes, samp_dur):
    # A real sound track carries a 0x0 tkhd — the demux records dims,
    # it no longer refuses them.
    tkhd = box(b"tkhd", u32(7) + u32(0) + u32(0) + u32(2) + u32(0)
               + u32(nsamp * samp_dur) + b"\0" * 8 + u16(0) * 4
               + unity + u32(0) + u32(0))
    mdhd = box(b"mdhd", u32(0) + u32(0) + u32(0) + u32(rate)
               + u32(nsamp * samp_dur) + u16(0x55c4) + u16(0))
    hdlr = box(b"hdlr", u32(0) + u32(0) + b"soun" + b"\0" * 12)
    smhd = box(b"smhd", u32(0) + u16(0) + u16(0))
    dinf = box(b"dinf", box(b"dref", u32(0) + u32(1) + box(b"url ", u32(1))))
    entry = (b"\0" * 6 + u16(1) + u16(0) + u16(0) + u32(0)
             + u16(ch) + u16(bits) + u16(0) + u16(0) + u32(rate << 16))
    stsd = box(b"stsd", u32(0) + u32(1) + box(codec, entry))
    stts = box(b"stts", u32(0) + u32(1) + u32(nsamp) + u32(samp_dur))
    stsc = box(b"stsc", u32(0) + u32(1) + u32(1) + u32(nsamp) + u32(1))
    stsz = box(b"stsz", u32(0) + u32(samp_bytes) + u32(nsamp))
    stco = box(b"stco", u32(0) + u32(1) + u32(0))
    stbl = box(b"stbl", stsd + stts + stsc + stsz + stco)
    minf = box(b"minf", smhd + dinf + stbl)
    mdia = box(b"mdia", mdhd + hdlr + minf)
    return box(b"trak", tkhd + mdia)
def mov_with_audio(codec):
    # ten 4410-byte sowt s16-mono samples: 22050 frames at 22050 Hz —
    # exactly the video loop's one second, a 440 Hz sine at 0.3 amp.
    rate, nsamp, frames = 22050, 10, 2205
    audio = bytearray()
    for i in range(nsamp * frames):
        audio += struct.pack("<h",
            int(0.3 * 32767 * math.sin(2 * math.pi * 440 * i / rate)))
    trak = soun_trak(codec, 1, 16, rate, nsamp, 2 * frames, frames)
    new_moov = bytearray(box(b"moov", moov_body + trak))
    new_mdat = box(b"mdat", mdat_body + bytes(audio))
    voff = moov_at + len(new_moov) + 8
    aoff = voff + len(mdat_body)
    i = new_moov.find(b"stco"); new_moov[i + 12:i + 16] = u32(voff)
    j = new_moov.rfind(b"stco"); new_moov[j + 12:j + 16] = u32(aoff)
    return ftyp + bytes(new_moov) + new_mdat
aud = mov_with_audio(b"sowt")
mp4a = mov_with_audio(b"mp4a")
open(os.path.join(share, "AUD.MOV"), "wb").write(aud)
open(os.path.join(share, "MP4A.MOV"), "wb").write(mp4a)
# Run 05's folder: three good images in a numeric stable order, one
# malformed image-admission name, and one non-image file the sibling
# receipt must account by name. The directory itself is small so every
# excluded name fits the receipt without hitting its bounded +N form.
brws = os.path.join(share, "BRWS")
os.makedirs(brws, exist_ok=True)
shutil.copy(os.path.join(share, "TEST.PNG"), os.path.join(brws, "01.PNG"))
shutil.copy(os.path.join(share, "TEST.QOI"), os.path.join(brws, "02.QOI"))
shutil.copy(os.path.join(share, "TEST.JPG"), os.path.join(brws, "03.JPG"))
png = open(os.path.join(share, "TEST.PNG"), "rb").read()
open(os.path.join(brws, "04BAD.PNG"), "wb").write(png[:24] + b"truncated")
open(os.path.join(brws, "NOTES.TXT"), "w").write("not an image\n")
print("staged GOVIEW.ELF + GOFILES.ELF + TEST.PNG/JPG/GIF/SVG/QOI + PLAY.GIF + JPROG.JPG "
      "+ CLIP.MOV + AVC1.MOV + IPNG.PNG + AUD.MOV + MP4A.MOV (GIF leg is "
      "the three-frame anim3; PLAY.GIF is ten frames at 50 ms; CLIP.MOV is "
      "ten MJPEG frames at 100 ms; IPNG.PNG is the Adam7 160x120 RGB "
      "vector, %d bytes; AUD.MOV adds a 22050-frame sowt s16-mono soun "
      "track, %d bytes; MP4A.MOV renames it mp4a, %d bytes)"
      % (len(ipng), len(aud), len(mp4a)))
PYEOF

# The sequence per leg: `exec ... &`, a bounded ~5-tick `fg` dwell (the
# viewers only exit on input, so it always runs its full course — the
# open+decode+present+composite all land inside it), then a unique
# `echo snap-<fmt>` marker, then a SECOND `fg` dwell that holds the next
# exec ~5s away. The kind-4 request fires on the marker and streams the
# scanout inside that second dwell, so the leg's window is still topmost
# and fully painted — the marker-settle idiom from go-calc run 05, and
# the fix for the observed race where a snap taken at the dwell's END
# caught the NEXT window's unfaded frame occluding the leg's own (the
# PNG snap showed a fresh `dui3` title over a black client). Legs 1-4
# take job slots 1-4 (all stay alive); QOI's dwells ride job 1. JPROG
# rides no `&` — the `q` chord quits it.
vgate_file script-wm.txt <<'EOF'
wnd start
EOF

vgate_file script.txt <<'EOF'
exec GOVIEW.ELF /host/TEST.PNG &
fg 1
echo snap-png
fg 1
echo snap-png-shot
fg 1
exec GOVIEW.ELF /host/TEST.JPG &
fg 2
echo snap-jpg
fg 2
exec GOVIEW.ELF /host/TEST.GIF &
fg 3
echo snap-gif
fg 3
exec GOVIEW.ELF /host/TEST.SVG &
fg 4
echo snap-svg
fg 4
exec GOVIEW.ELF /host/TEST.QOI
fg 1
echo snap-qoi
fg 1
exec GOVIEW.ELF /host/OUT.QOI
fg 1
fg 1
exec GOVIEW.ELF -play /host/PLAY.GIF &
fg 5
fg 5
exec GOVIEW.ELF /host/JPROG.JPG
EOF

# --- run 02's script (M180a #3155): step, play and refuse a MOV --------
# One boot, three viewers: the stepper leg opens CLIP.MOV and rides the
# `--input-chords '.,.'` presses anchored to ITS loaded receipt (they
# land inside `fg 1`, while it is still the only viewer), the playback
# leg opens the same file with -play and gets two `fg 2` dwells covering
# several 1 s loops, and the refusal leg opens AVC1.MOV in the
# foreground — `gview: unsupported MOV codec=avc1` anchors the
# `--input-key 12` q that ends the boot on exit 43.
vgate_file script-mov.txt <<'EOF'
exec GOVIEW.ELF /host/CLIP.MOV &
fg 1
exec GOVIEW.ELF -play /host/CLIP.MOV &
fg 2
fg 2
exec GOVIEW.ELF /host/AVC1.MOV
EOF

# --- The five-format journey, one boot -----------------------------------
# Five --snapshot-after triggers, one unique echo marker per leg; each
# fires during that leg's padding dwell (see above).
vgate_run 01 -- \
    --display --screen '$RUN_DIR/gpu-screen' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap' \
    --snapshot-after 'snap-png' \
    --snapshot-after 'snap-jpg' \
    --snapshot-after 'snap-gif' \
    --snapshot-after 'snap-svg' \
    --snapshot-after 'snap-qoi' \
    --script '$RUN_DIR/script-wm.txt' --script-after "virelai> " \
    --script2 '$RUN_DIR/script.txt' --script2-after "wnd: registered" \
    --input-string $'sOUT.QOI\n' --input-string-after "snap-png-shot" \
    --input-chords ".,." --input-chords-after "gview: loaded TEST.GIF" \
    --input-key 12 --input-key-after "gview: unsupported JPEG" \
    --script-expect "user-exec exited status=43" --timeout 240

vgate_assert 01 serial-contains "VirelaiOS kernel has seized control."
vgate_assert 01 serial-contains "wnd: registered"
vgate_assert 01 serial-contains "gview: not-tab-aware (shim or WND desktop)"
vgate_assert 01 serial-count "exec: loaded GOVIEW.ELF" 8
# The size markers — filename, decoded geometry, format tag, byte count.
vgate_assert 01 serial-contains "gview: loaded TEST.PNG 160x120 PNG bytes=420"
vgate_assert 01 serial-contains "gview: loaded TEST.JPG 160x120 JPEG bytes=1987"
vgate_assert 01 serial-contains "gview: loaded TEST.GIF 160x120 GIF bytes=23271 frames=3"
vgate_assert 01 serial-contains "gview: loaded TEST.SVG 64x64 ??? bytes=287"
vgate_assert 01 serial-contains "gview: loaded TEST.QOI 160x120 QOI bytes=340"
vgate_assert 01 serial-contains "gview: loaded PLAY.GIF 160x120 GIF bytes=24121 frames=10"
# Every snap marker echoed this boot — a snap file can then never be a
# stale sibling from an earlier iteration.
vgate_assert 01 serial-contains "snap-png"
vgate_assert 01 serial-contains "snap-png-shot"
vgate_assert 01 serial-contains "snap-jpg"
vgate_assert 01 serial-contains "snap-gif"
vgate_assert 01 serial-contains "snap-svg"
vgate_assert 01 serial-contains "snap-qoi"
# The frame stepper (issue #2975): `--input-string '..'` types two `.` key
# presses into the focused GIF viewer right after its loaded receipt — the
# second input channel, since --input-chords is spent on JPROG's `q`. Frame
# 1's receipt prints at load; the two presses walk it to 3/3. The GIF leg's
# pixel probe below still passes whichever frame the snap catches: all
# three are the same dense pattern family.
vgate_assert 01 serial-contains "gview: frame 1/3 delay=100 sum="
vgate_assert 01 serial-contains "gview: frame 2/3 delay=100 sum="
vgate_assert 01 serial-contains "gview: frame 3/3 delay=100 sum="
# The save-as leg (issue #2986): `s` raised the picker on the PNG window,
# the typed OUT.QOI resolved under /host, the write reported the QOI path
# and the pixel FNV, and the sixth exec reopened it — same window size,
# same geometry, honest QOI tag.
vgate_assert 01 serial-contains "gview: pick save"
vgate_assert 01 serial-contains "gview: pick save /host/OUT.QOI"
vgate_assert 01 serial-contains "gview: saved /host/OUT.QOI fmt=qoi"
vgate_assert 01 serial-contains "gview: loaded OUT.QOI 160x120 QOI"
# The playback leg (issue #3039): the `-play` exec armed slot 95 at load,
# so the first completed loop's receipt is already on the serial inside
# the two `fg 5` dwells — ten 50 ms frames, so ~500 ms is expected and
# 400–1500 admits a busy core under D3 (the exact value is the python
# assert's job below, like the frame sums).
vgate_assert 01 serial-contains "gview: play frames=10 elapsed_ms="
# The named refusal, then the viewer's own quit.
vgate_assert 01 serial-contains "gview: unsupported JPEG"
vgate_assert 01 serial-contains "gview: quit"
vgate_assert 01 serial-contains "user-exec exited status=43"
vgate_assert 01 serial-absent "[EXC] parking:"
vgate_assert 01 python <<'PY'
import os, re, sys
ser = open(os.environ["VG_SER"], errors="replace").read()
# The sequence itself: the five loaded receipts in the card's order and
# nothing else loading — JPROG never reports one.
order = ["gview: loaded TEST.%s" % n for n in ("PNG", "JPG", "GIF", "SVG", "QOI")] \
    + ["gview: loaded OUT.QOI", "gview: loaded PLAY.GIF"]
pos = [ser.find(m) for m in order]
if -1 in pos or pos != sorted(pos):
    sys.exit("loaded receipts missing or out of order: %r" % (pos,))
if "gview: loaded JPROG" in ser or ser.count("gview: loaded ") != 7:
    sys.exit("loaded-receipt count wrong (JPROG must not load)")
# Exactly one refusal, from the hostile leg, and one honest quit.
if ser.count("gview: unsupported ") != 1:
    sys.exit("unsupported refusal count != 1")
if ser.count("gview: quit") != 1 or ser.count("user-exec exited status=43") != 1:
    sys.exit("expected exactly one quit -> status=43 (the JPROG viewer)")
# Window sizing: the four sniffed rasters + JPROG + the reopened OUT.QOI
# + the 160x120 PLAY.GIF open 328x264; the headerless SVG takes the
# 320x240 default.
if len(re.findall(r"gview: open id=\d+ 328x264", ser)) != 7:
    sys.exit("expected seven 328x264 opens (PNG/JPG/GIF/QOI/JPROG + OUT.QOI + PLAY.GIF)")
if len(re.findall(r"gview: open id=\d+ 320x240", ser)) != 1:
    sys.exit("expected one 320x240 default open (SVG)")
# The stepper's three receipts must carry three DISTINCT pixel sums —
# anim3's frames differ per frame, so an equal pair means a step repainted
# stale pixels.
sums = re.findall(r"gview: frame (\d+)/3 delay=100 sum=([0-9a-f]+)", ser)
if [i for i, _ in sums] != ["1", "2", "3"] or len({s for _, s in sums}) != 3:
    sys.exit("frame receipts wrong: %r" % (sums,))
# The playback leg (issue #3039): one loop of ten 50 ms frames is ~500
# ms. The 400–1500 window admits a busy core's D3 jitter but still fails
# a tick-paced fallback (~10 s a loop) or a broken arm (no line at all).
plays = re.findall(r"gview: play frames=10 elapsed_ms=(\d+)", ser)
if not plays or not (400 <= int(plays[0]) <= 1500):
    sys.exit("play elapsed_ms out of the 400-1500 window: %r" % (plays,))
print("sequence, refusals, exits, window sizes, frame sums and play elapsed all pinned")
PY

# --- the save-as receipt, checked against the bytes on the share --------
# A short reference decoder for each side, no libraries: QOI's op loop
# (with the in-tree hash — the project's dialect omits the alpha term, and
# matching it is the point: this assert proves OUR stream round-trips OUR
# pixels) and PNG's inflate+unfilter (the fixture is RGB type 2 and uses
# every filter). OUT.QOI's decoded pixels must equal TEST.PNG's, and the
# marker's sum= must be the FNV-1a-64 of those pixels — byte order
# B,G,R,A, the same word order frameSum/feed order uses.
vgate_assert 01 python <<'PY'
import os, re, sys, zlib
ser = open(os.environ["VG_SER"], errors="replace").read()
share = os.environ["VG_SHARE"]

m = re.search(r"gview: saved /host/OUT\.QOI fmt=qoi n=(\d+) sum=([0-9a-f]{16})", ser)
if not m:
    sys.exit("no `gview: saved ... fmt=qoi` receipt")
n_bytes, marker_sum = int(m.group(1)), int(m.group(2), 16)

def qhash(px):
    # qoi.go's Hash: r*3+g*5+b*7 (the alpha*11 term the reference format
    # carries is absent in-tree — the encoder and decoder share it, so the
    # INDEX op is consistent either way; #2986 keeps the pinned dialect).
    return (((px >> 16) & 0xff) * 3 + ((px >> 8) & 0xff) * 5 + (px & 0xff) * 7) & 63

def qoi_pixels(data):
    assert data[:4] == b"qoif", "OUT.QOI: bad magic"
    w = int.from_bytes(data[4:8], "big"); h = int.from_bytes(data[8:12], "big")
    px = 0xff000000
    index = [0] * 64
    out = []
    p = 14
    while len(out) < w * h:
        b1 = data[p]; p += 1
        if b1 == 0xfe:                                  # QOI_OP_RGB
            px = 0xff000000 | data[p] << 16 | data[p+1] << 8 | data[p+2]; p += 3
        elif b1 == 0xff:                                # QOI_OP_RGBA
            px = data[p+3] << 24 | data[p] << 16 | data[p+1] << 8 | data[p+2]; p += 4
        elif b1 >> 6 == 0:                              # QOI_OP_INDEX
            px = index[b1 & 63]
        elif b1 >> 6 == 1:                              # QOI_OP_DIFF
            dr, dg, db = ((b1 >> 4) & 3) - 2, ((b1 >> 2) & 3) - 2, (b1 & 3) - 2
            px = (px & 0xff000000) | (((px >> 16 & 0xff) + dr) & 0xff) << 16 \
                | (((px >> 8 & 0xff) + dg) & 0xff) << 8 | ((px & 0xff) + db) & 0xff
        elif b1 >> 6 == 2:                              # QOI_OP_LUMA
            b2 = data[p]; p += 1
            vg = (b1 & 0x3f) - 32
            dr, db = (b2 >> 4) - 8 + vg, (b2 & 0x0f) - 8 + vg
            px = (px & 0xff000000) | (((px >> 16 & 0xff) + dr) & 0xff) << 16 \
                | (((px >> 8 & 0xff) + vg) & 0xff) << 8 | ((px & 0xff) + db) & 0xff
        else:                                           # QOI_OP_RUN
            out.extend([px] * ((b1 & 0x3f) + 1))
            index[qhash(px)] = px
            continue
        out.append(px)
        index[qhash(px)] = px
    return w, h, out

def png_pixels(data):
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "TEST.PNG: bad magic"
    pos, idat, w, h = 8, b"", 0, 0
    while pos < len(data):
        n = int.from_bytes(data[pos:pos+4], "big")
        name = data[pos+4:pos+8]
        body = data[pos+8:pos+8+n]
        if name == b"IHDR":
            w = int.from_bytes(body[:4], "big"); h = int.from_bytes(body[4:8], "big")
            assert body[8:] == b"\x08\x02\x00\x00\x00", "want 8-bit RGB non-interlaced: %r" % body[8:]
        elif name == b"IDAT":
            idat += body
        elif name == b"IEND":
            break
        pos += 12 + n
    raw = zlib.decompress(idat)
    stride = w * 3 + 1
    prev = bytearray(w * 3)
    out = []
    for y in range(h):
        row = bytearray(raw[y*stride+1:(y+1)*stride])
        f = raw[y*stride]
        for i in range(len(row)):
            a = row[i-3] if i >= 3 else 0
            b = prev[i]
            c = prev[i-3] if i >= 3 else 0
            if f == 1:    row[i] = (row[i] + a) & 0xff
            elif f == 2:  row[i] = (row[i] + b) & 0xff
            elif f == 3:  row[i] = (row[i] + (a + b) // 2) & 0xff
            elif f == 4:
                p_ = a + b - c
                pa, pb, pc = abs(p_ - a), abs(p_ - b), abs(p_ - c)
                pr = a if pa <= pb and pa <= pc else (b if pb <= pc else c)
                row[i] = (row[i] + pr) & 0xff
        prev = row
        for x in range(w):
            out.append(0xff000000 | row[x*3] << 16 | row[x*3+1] << 8 | row[x*3+2])
    return w, h, out

def fnv1a(pix):
    h = 0xcbf29ce484222325
    for p in pix:
        for v in (p & 0xff, (p >> 8) & 0xff, (p >> 16) & 0xff, p >> 24):
            h = (h ^ v) * 0x100000001b3 & 0xffffffffffffffff
    return h

qpath = os.path.join(share, "OUT.QOI")
if not os.path.exists(qpath):
    sys.exit("OUT.QOI not on the share — the picker's write never landed")
out = open(qpath, "rb").read()
if len(out) != n_bytes:
    sys.exit("OUT.QOI is %d bytes, receipt said n=%d" % (len(out), n_bytes))
qw, qh, qpix = qoi_pixels(out)
pw, ph, ppix = png_pixels(open(os.path.join(share, "TEST.PNG"), "rb").read())
if (qw, qh) != (pw, ph):
    sys.exit("OUT.QOI dims %dx%d != TEST.PNG %dx%d" % (qw, qh, pw, ph))
if qpix != ppix:
    bad = sum(1 for a, b in zip(qpix, ppix) if a != b)
    sys.exit("OUT.QOI pixels differ from TEST.PNG at %d positions" % bad)
if fnv1a(qpix) != marker_sum:
    sys.exit("marker sum %016x != FNV of decoded pixels %016x" % (marker_sum, fnv1a(qpix)))
print("OUT.QOI: %d bytes, %dx%d, pixels == TEST.PNG, sum=%016x verified" % (len(out), qw, qh, marker_sum))
PY

# --- the probes' anchor --------------------------------------------------
# WND places a window where the desktop wants it (rect varies run to
# run), so the probes never guess a position: the kernel logs
# `open: id=N owner=P rect=X,Y WxH` for every win_open and GOVIEW logs
# `gview: open id=N` immediately before each `gview: loaded` receipt, so
# each leg's on-scanout rect is recovered from the serial (it sits next
# to the snapshot in RUN_DIR as vm-serial-*.log). Inside the window the
# layout is the app's own contract: the canvas covers the whole rect,
# the kernel paints its 16px title band and 2px border over it, and the
# image centers in the viewport (title band 16 + status 12) at 100% —
# the checks below verify the fixture's structure at those computed
# pixels. The leg's window is focused-and-topmost at snap time (opaque
# client), but the probes still read hues rather than absolute colors —
# a rest-alpha change must not break the gate. The checkerboard behind
# the image is the viewer's own transparent-pixel backdrop.

# --- pixel probe 1: PNG — warm left half, gray right half ----------------
vgate_assert 01 snapshot 'snap-0.raw' <<'PY'
import glob, os, re, sys
raw = open(sys.argv[1], "rb").read()
W, H = 1280, 720
if len(raw) < W * H * 4:
    sys.exit("snapshot is %d bytes, want %dx%d BGRX" % (len(raw), W, H))
def px(x, y):
    k = (y * W + x) * 4
    return (raw[k + 2], raw[k + 1], raw[k])
rd = os.path.dirname(os.path.abspath(sys.argv[1]))
sers = glob.glob(os.path.join(rd, "vm-serial-*.log"))
if not sers:
    sys.exit("no vm-serial-*.log beside the snapshot")
# vgate_repeat writes one serial per iteration (vm-serial-01-0N.log) —
# the newest is THIS boot's, the anchor must not read a stale sibling.
ser = open(max(sers, key=os.path.getmtime), errors="replace").read()
pos = ser.find("gview: loaded TEST.PNG")
if pos < 0:
    sys.exit("PNG loaded receipt missing from serial")
ids = re.findall(r"gview: open id=(\d+)", ser[:pos])
m = re.search(r"open: id=%s owner=\d+ rect=(\d+),(\d+) (\d+)x(\d+)" % ids[-1], ser)
if not m:
    sys.exit("no kernel open rect for viewer window id=%s" % ids[-1])
rx, ry, rw, rh = map(int, m.groups())
im = re.search(r"gview: loaded TEST\.PNG (\d+)x(\d+)", ser)
iw, ih = int(im.group(1)), int(im.group(2))
ix = rx + max(0, (rw - iw) // 2)
iy = ry + 16 + max(0, (rh - 28 - ih) // 2)
if ix < 0 or iy < 0 or ix + iw > W or iy + ih > H:
    sys.exit("anchored image rect (%d,%d %dx%d) escapes the scanout" % (ix, iy, iw, ih))
def warm(c):
    r, g, b = c
    return r > 140 and r > g + 40 and g > b + 20
def gray(c):
    r, g, b = c
    return 60 < r < 190 and abs(r - g) < 20 and abs(g - b) < 20
def frac(x0, x1, y0, y1, f):
    n = ok = 0
    for y in range(y0, y1, 6):
        for x in range(x0, x1, 6):
            n += 1
            ok += f(px(x, y))
    return ok / max(n, 1)
mid = ix + iw // 2
wf = frac(ix + 6, mid - 4, iy + 8, iy + ih - 8, warm)
gf = frac(mid + 4, ix + iw - 6, iy + 8, iy + ih - 8, gray)
if wf < 0.6 or gf < 0.6:
    sys.exit("PNG halves wrong: warm=%.2f gray=%.2f at img (%d,%d %dx%d)" % (wf, gf, ix, iy, iw, ih))
print("PNG-PIXELS-OK img=(%d,%d) %dx%d warm=%.2f gray=%.2f" % (ix, iy, iw, ih, wf, gf))
PY

# --- pixel probe 2: JPEG — red left half, green/blue right half ----------
# (the fixture's center also carries a magenta/cyan checker; the quadrant
# reads are the load-bearing half — JPEG is lossy, so the hue margins are
# wide and the quorum is a half, not exact colors).
vgate_assert 01 snapshot 'snap-1.raw' <<'PY'
import glob, os, re, sys
raw = open(sys.argv[1], "rb").read()
W, H = 1280, 720
if len(raw) < W * H * 4:
    sys.exit("snapshot is %d bytes, want %dx%d BGRX" % (len(raw), W, H))
def px(x, y):
    k = (y * W + x) * 4
    return (raw[k + 2], raw[k + 1], raw[k])
rd = os.path.dirname(os.path.abspath(sys.argv[1]))
sers = glob.glob(os.path.join(rd, "vm-serial-*.log"))
if not sers:
    sys.exit("no vm-serial-*.log beside the snapshot")
# vgate_repeat writes one serial per iteration (vm-serial-01-0N.log) —
# the newest is THIS boot's, the anchor must not read a stale sibling.
ser = open(max(sers, key=os.path.getmtime), errors="replace").read()
pos = ser.find("gview: loaded TEST.JPG")
if pos < 0:
    sys.exit("JPG loaded receipt missing from serial")
ids = re.findall(r"gview: open id=(\d+)", ser[:pos])
m = re.search(r"open: id=%s owner=\d+ rect=(\d+),(\d+) (\d+)x(\d+)" % ids[-1], ser)
if not m:
    sys.exit("no kernel open rect for viewer window id=%s" % ids[-1])
rx, ry, rw, rh = map(int, m.groups())
im = re.search(r"gview: loaded TEST\.JPG (\d+)x(\d+)", ser)
iw, ih = int(im.group(1)), int(im.group(2))
ix = rx + max(0, (rw - iw) // 2)
iy = ry + 16 + max(0, (rh - 28 - ih) // 2)
if ix < 0 or iy < 0 or ix + iw > W or iy + ih > H:
    sys.exit("anchored image rect (%d,%d %dx%d) escapes the scanout" % (ix, iy, iw, ih))
def red(c):
    r, g, b = c
    return r > 110 and r > g + 60 and r > b + 60
def green(c):
    r, g, b = c
    return g > 90 and g > r + 50 and g > b + 30
def blue(c):
    r, g, b = c
    return b > 110 and b > r + 60 and b > g + 40
def frac(x0, x1, y0, y1, f):
    n = ok = 0
    for y in range(y0, y1, 6):
        for x in range(x0, x1, 6):
            n += 1
            ok += f(px(x, y))
    return ok / max(n, 1)
mx = ix + iw // 2
my = iy + ih // 2
rf = frac(ix + 6, mx - 4, iy + 8, iy + ih - 8, red)
gf = frac(mx + 4, ix + iw - 6, iy + 8, my - 4, green)
bf = frac(mx + 4, ix + iw - 6, my + 4, iy + ih - 8, blue)
if rf < 0.5 or gf < 0.5 or bf < 0.5:
    sys.exit("JPEG zones wrong: red=%.2f green=%.2f blue=%.2f at img (%d,%d %dx%d)" % (rf, gf, bf, ix, iy, iw, ih))
print("JPEG-PIXELS-OK img=(%d,%d) %dx%d red=%.2f green=%.2f blue=%.2f" % (ix, iy, iw, ih, rf, gf, bf))
PY

# --- pixel probe 3: GIF — a dense many-hue palette pattern ---------------
vgate_assert 01 snapshot 'snap-2.raw' <<'PY'
import glob, os, re, sys
raw = open(sys.argv[1], "rb").read()
W, H = 1280, 720
if len(raw) < W * H * 4:
    sys.exit("snapshot is %d bytes, want %dx%d BGRX" % (len(raw), W, H))
def px(x, y):
    k = (y * W + x) * 4
    return (raw[k + 2], raw[k + 1], raw[k])
rd = os.path.dirname(os.path.abspath(sys.argv[1]))
sers = glob.glob(os.path.join(rd, "vm-serial-*.log"))
if not sers:
    sys.exit("no vm-serial-*.log beside the snapshot")
# vgate_repeat writes one serial per iteration (vm-serial-01-0N.log) —
# the newest is THIS boot's, the anchor must not read a stale sibling.
ser = open(max(sers, key=os.path.getmtime), errors="replace").read()
pos = ser.find("gview: loaded TEST.GIF")
if pos < 0:
    sys.exit("GIF loaded receipt missing from serial")
ids = re.findall(r"gview: open id=(\d+)", ser[:pos])
m = re.search(r"open: id=%s owner=\d+ rect=(\d+),(\d+) (\d+)x(\d+)" % ids[-1], ser)
if not m:
    sys.exit("no kernel open rect for viewer window id=%s" % ids[-1])
rx, ry, rw, rh = map(int, m.groups())
im = re.search(r"gview: loaded TEST\.GIF (\d+)x(\d+)", ser)
iw, ih = int(im.group(1)), int(im.group(2))
ix = rx + max(0, (rw - iw) // 2)
iy = ry + 16 + max(0, (rh - 28 - ih) // 2)
if ix < 0 or iy < 0 or ix + iw > W or iy + ih > H:
    sys.exit("anchored image rect (%d,%d %dx%d) escapes the scanout" % (ix, iy, iw, ih))
# The fixture is a 16-entry palette pattern — a rendered decode is dense
# AND varied; a black or single-hue frame is not.
colors = set()
for y in range(iy + 4, iy + ih - 4, 4):
    for x in range(ix + 4, ix + iw - 4, 4):
        colors.add(px(x, y))
def colorful(c):
    return max(c) - min(c) > 40
ncolor = sum(1 for c in colors if colorful(c))
if len(colors) < 10 or ncolor < 8:
    sys.exit("GIF pattern too flat: %d colors, %d colorful at img (%d,%d %dx%d)" % (len(colors), ncolor, ix, iy, iw, ih))
# Adjacent-pixel churn: the pattern index changes every ~3px, so most
# neighbour samples must differ — a gradient would fail this.
same = diff = 0
for y in range(iy + 8, iy + ih - 8, 8):
    for x in range(ix + 8, ix + iw - 12, 8):
        if px(x, y) == px(x + 4, y):
            same += 1
        else:
            diff += 1
if diff <= same:
    sys.exit("GIF pattern has no churn: %d diff vs %d same" % (diff, same))
print("GIF-PIXELS-OK img=(%d,%d) %dx%d colors=%d colorful=%d churn=%d/%d" % (ix, iy, iw, ih, len(colors), ncolor, diff, diff + same))
PY

# --- pixel probe 4: SVG — rect.svg's four fills, inside the 64x64 --------
vgate_assert 01 snapshot 'snap-3.raw' <<'PY'
import glob, os, re, sys
raw = open(sys.argv[1], "rb").read()
W, H = 1280, 720
if len(raw) < W * H * 4:
    sys.exit("snapshot is %d bytes, want %dx%d BGRX" % (len(raw), W, H))
def px(x, y):
    k = (y * W + x) * 4
    return (raw[k + 2], raw[k + 1], raw[k])
rd = os.path.dirname(os.path.abspath(sys.argv[1]))
sers = glob.glob(os.path.join(rd, "vm-serial-*.log"))
if not sers:
    sys.exit("no vm-serial-*.log beside the snapshot")
# vgate_repeat writes one serial per iteration (vm-serial-01-0N.log) —
# the newest is THIS boot's, the anchor must not read a stale sibling.
ser = open(max(sers, key=os.path.getmtime), errors="replace").read()
pos = ser.find("gview: loaded TEST.SVG")
if pos < 0:
    sys.exit("SVG loaded receipt missing from serial")
ids = re.findall(r"gview: open id=(\d+)", ser[:pos])
m = re.search(r"open: id=%s owner=\d+ rect=(\d+),(\d+) (\d+)x(\d+)" % ids[-1], ser)
if not m:
    sys.exit("no kernel open rect for viewer window id=%s" % ids[-1])
rx, ry, rw, rh = map(int, m.groups())
im = re.search(r"gview: loaded TEST\.SVG (\d+)x(\d+)", ser)
iw, ih = int(im.group(1)), int(im.group(2))
ix = rx + max(0, (rw - iw) // 2)
iy = ry + 16 + max(0, (rh - 28 - ih) // 2)
if ix < 0 or iy < 0 or ix + iw > W or iy + ih > H:
    sys.exit("anchored image rect (%d,%d %dx%d) escapes the scanout" % (ix, iy, iw, ih))
# rect.svg's four fills, at image-relative interior points (the rasterizer
# may anti-alias edges, so each probe is a 5x5 majority vote at the rect's
# centre): steel #2468ac (2,2,16x16), tan #c84 (22,2,18x18), green
# (44,2,18x18), blue (8,30,48x28).
def steel(c):
    r, g, b = c
    return r < 110 and b > 120 and b > g + 30 and g > r + 30
def tan(c):
    r, g, b = c
    return r > 140 and g > 80 and g < r and b < g - 30
def green(c):
    r, g, b = c
    return g > 80 and g > r * 2 and g > b * 2
def blue(c):
    r, g, b = c
    return b > 140 and b > r * 3 and b > g * 3
def patch(cx, cy, f):
    n = ok = 0
    for y in range(cy - 2, cy + 3):
        for x in range(cx - 2, cx + 3):
            n += 1
            ok += f(px(ix + x, iy + y))
    return ok / max(n, 1)
s = patch(10, 10, steel)
t = patch(31, 11, tan)
g = patch(53, 11, green)
b = patch(32, 44, blue)
if s < 0.6 or t < 0.6 or g < 0.6 or b < 0.6:
    sys.exit("SVG fills wrong: steel=%.2f tan=%.2f green=%.2f blue=%.2f at img (%d,%d)" % (s, t, g, b, ix, iy))
print("SVG-PIXELS-OK img=(%d,%d) %dx%d steel=%.2f tan=%.2f green=%.2f blue=%.2f" % (ix, iy, iw, ih, s, t, g, b))
PY

# --- pixel probe 5: QOI — warm top half, steel bottom half ----------------
vgate_assert 01 snapshot 'snap-4.raw' <<'PY'
import glob, os, re, sys
raw = open(sys.argv[1], "rb").read()
W, H = 1280, 720
if len(raw) < W * H * 4:
    sys.exit("snapshot is %d bytes, want %dx%d BGRX" % (len(raw), W, H))
def px(x, y):
    k = (y * W + x) * 4
    return (raw[k + 2], raw[k + 1], raw[k])
rd = os.path.dirname(os.path.abspath(sys.argv[1]))
sers = glob.glob(os.path.join(rd, "vm-serial-*.log"))
if not sers:
    sys.exit("no vm-serial-*.log beside the snapshot")
# vgate_repeat writes one serial per iteration (vm-serial-01-0N.log) —
# the newest is THIS boot's, the anchor must not read a stale sibling.
ser = open(max(sers, key=os.path.getmtime), errors="replace").read()
pos = ser.find("gview: loaded TEST.QOI")
if pos < 0:
    sys.exit("QOI loaded receipt missing from serial")
ids = re.findall(r"gview: open id=(\d+)", ser[:pos])
m = re.search(r"open: id=%s owner=\d+ rect=(\d+),(\d+) (\d+)x(\d+)" % ids[-1], ser)
if not m:
    sys.exit("no kernel open rect for viewer window id=%s" % ids[-1])
rx, ry, rw, rh = map(int, m.groups())
im = re.search(r"gview: loaded TEST\.QOI (\d+)x(\d+)", ser)
iw, ih = int(im.group(1)), int(im.group(2))
ix = rx + max(0, (rw - iw) // 2)
iy = ry + 16 + max(0, (rh - 28 - ih) // 2)
if ix < 0 or iy < 0 or ix + iw > W or iy + ih > H:
    sys.exit("anchored image rect (%d,%d %dx%d) escapes the scanout" % (ix, iy, iw, ih))
def warm(c):
    r, g, b = c
    return r > 140 and r > g + 40 and g > b + 20
def steel(c):
    r, g, b = c
    return b > 90 and b > r + 60 and g > r + 20
def frac(x0, x1, y0, y1, f):
    n = ok = 0
    for y in range(y0, y1, 6):
        for x in range(x0, x1, 6):
            n += 1
            ok += f(px(x, y))
    return ok / max(n, 1)
my = iy + ih // 2
wf = frac(ix + 6, ix + iw - 6, iy + 8, my - 4, warm)
sf = frac(ix + 6, ix + iw - 6, my + 4, iy + ih - 8, steel)
if wf < 0.6 or sf < 0.6:
    sys.exit("QOI halves wrong: warm=%.2f steel=%.2f at img (%d,%d %dx%d)" % (wf, sf, ix, iy, iw, ih))
print("QOI-PIXELS-OK img=(%d,%d) %dx%d warm=%.2f steel=%.2f" % (ix, iy, iw, ih, wf, sf))
PY

# --- run 02: step, play and refuse a MOV (M180a #3155) -------------------
# Same one-boot shape, no snapshots: every scripted channel spends the
# same way (chords on the stepper presses, the key on AVC1's q). The
# clip's ten 100 ms samples decode through the same JPEG decoder the
# host tests run, so the stepper receipts pin the sums mov_test.go
# pins. The -play leg's loops print `gview: video frames=10
# elapsed_ms=<t> decode_us_max=<u>` — ~1000 ms per loop, the 800-3000 ms
# window admits D3's jitter like run 01's.
vgate_run 02 -- \
    --display --screen '$RUN_DIR/gpu-screen-mov' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-wm.txt' --script-after "virelai> " \
    --script2 '$RUN_DIR/script-mov.txt' --script2-after "wnd: registered" \
    --input-chords ".,." --input-chords-after "gview: loaded CLIP.MOV" \
    --input-key 12 --input-key-after "gview: unsupported MOV codec=avc1" \
    --script-expect "user-exec exited status=43" --timeout 240

vgate_assert 02 serial-contains "VirelaiOS kernel has seized control."
vgate_assert 02 serial-contains "wnd: registered"
vgate_assert 02 serial-contains "gview: not-tab-aware (shim or WND desktop)"
vgate_assert 02 serial-count "exec: loaded GOVIEW.ELF" 3
vgate_assert 02 serial-contains "gview: loaded CLIP.MOV 160x120 MOV bytes=51377 frames=10"
# M202b: a video-only MOV names the honest no-track case.
vgate_assert 02 serial-contains "audio=skipped"
# The stepper walked frame 1 -> 2 -> 3 on the pinned sums — the same
# decoder renders the samples host-side and guest-side.
vgate_assert 02 serial-contains "gview: frame 1/10 delay=100 sum=841b31cc2db2c534"
vgate_assert 02 serial-contains "gview: frame 2/10 delay=100 sum=f535f76c11a59fbc"
vgate_assert 02 serial-contains "gview: frame 3/10 delay=100 sum=ef521a8d3b1da9d4"
# The playback leg's loop receipt carries the decode meter.
vgate_assert 02 serial-contains "gview: video frames=10 elapsed_ms="
vgate_assert 02 serial-contains "decode_us_max="
vgate_assert 02 serial-contains "gview: unsupported MOV codec=avc1"
vgate_assert 02 serial-contains "gview: quit"
vgate_assert 02 serial-contains "user-exec exited status=43"
vgate_assert 02 serial-absent "[EXC] parking:"
vgate_assert 02 python <<'PY'
import os, re, sys
ser = open(os.environ["VG_SER"], errors="replace").read()
# Both CLIP.MOV viewers load (step leg + play leg), AVC1 never does.
if ser.count("gview: loaded CLIP.MOV 160x120 MOV") != 2:
    sys.exit("CLIP.MOV loaded-receipt count != 2")
if "gview: loaded AVC1" in ser or ser.count("gview: loaded ") != 2:
    sys.exit("AVC1 must not load (or an unexpected file did)")
# Exactly one codec refusal, and the frame-step receipts ran in order
# with three distinct sums.
if ser.count("gview: unsupported MOV codec=avc1") != 1:
    sys.exit("codec=avc1 refusal count != 1")
frames = re.findall(r"gview: frame (\d+)/10 delay=100 sum=([0-9a-f]{16})", ser)
# Every receipt must carry the pinned sum for its index — a step that
# decoded the wrong sample, or a tick that printed, breaks this. The
# step leg's walk is the first three receipts (the play leg's load
# announces its own frame 1 after them).
want = {"1": "841b31cc2db2c534", "2": "f535f76c11a59fbc", "3": "ef521a8d3b1da9d4"}
walk = []
for i, s in frames:
    if i not in want or s != want[i]:
        sys.exit("frame receipt %s sum=%s is not the pinned decode" % (i, s))
    walk.append(i)
if walk[:3] != ["1", "2", "3"]:
    sys.exit("step leg did not walk 1->2->3: %r" % (walk,))
# One loop of ten 100 ms samples is ~1 s; the 800-3000 window admits a
# busy core's D3 jitter like run 01's play window.
plays = re.findall(r"gview: video frames=10 elapsed_ms=(\d+)", ser)
if not plays or not (800 <= int(plays[0]) <= 3000):
    sys.exit("video elapsed_ms out of the 800-3000 window: %r" % (plays,))
if ser.count("gview: quit") != 1 or ser.count("user-exec exited status=43") != 1:
    sys.exit("expected exactly one quit -> status=43 (the AVC1 viewer)")
print("MOV: two loads, ordered distinct stepper sums, video loop window, one refusal, clean exit")
PY

# --- run 03: an Adam7 interlaced PNG through DecodeImage (M202a #3350) ----
# Before this card an Adam7 IHDR was a named `image-unsupported` refusal —
# a large share of the PNGs browsers meet. Run 01's boot is full (the
# 8-window cap), so the leg is its own boot on the same shape: one exec, a
# marker-settle snap, the viewer's own `q` via --input-key anchored to the
# ipng-done echo (the snap streams inside the two dwells first), exit 43. The pixel assert is the card's "interlaced fixture
# through DecodeImage pixel-compared": the image rect is anchored the same
# way as run 01's probes (serial open rect -> centered image), then the
# scanout is sampled against the vector's integer expressions — pixels only
# a working seven-pass walk can scatter into place. The viewer runs as the
# shell's background job, so its exit evidence is the kernel's GOVIEW
# status=43 process row rather than the foreground user-exec row.
vgate_file script-ipng.txt <<'EOF'
exec GOVIEW.ELF /host/IPNG.PNG &
fg 1
echo snap-ipng
fg 1
fg 1
echo ipng-done
EOF

vgate_run 03 -- \
    --display --screen '$RUN_DIR/gpu-screen-ipng' \
    --via-virtio --cvc-snap \
    --snapshot-out '$RUN_DIR/snap-ipng' \
    --snapshot-after 'snap-ipng' \
    --script '$RUN_DIR/script-wm.txt' --script-after "virelai> " \
    --script2 '$RUN_DIR/script-ipng.txt' --script2-after "wnd: registered" \
    --input-key 12 --input-key-after "ipng-done" \
    --script-expect "procs GOVIEW.ELF exited status=43" --timeout 240

vgate_assert 03 serial-contains "VirelaiOS kernel has seized control."
vgate_assert 03 serial-contains "wnd: registered"
vgate_assert 03 serial-contains "gview: not-tab-aware (shim or WND desktop)"
vgate_assert 03 serial-count "exec: loaded GOVIEW.ELF" 1
vgate_assert 03 serial-contains "gview: loaded IPNG.PNG 160x120 PNG bytes=1569"
vgate_assert 03 serial-contains "snap-ipng"
vgate_assert 03 serial-contains "gview: quit"
vgate_assert 03 serial-contains "procs GOVIEW.ELF exited status=43"
vgate_assert 03 serial-absent "gview: unsupported"
vgate_assert 03 serial-absent "gview: image-"
vgate_assert 03 serial-absent "[EXC] parking:"
# The pixel-compared fixture: IPNG.PNG is the pinned 160x120 RGB Adam7
# vector (webrender testdata, pngRawPixels: channel x*37+y*53+c*19, all
# opaque). The scanout samples the image rect's interior on a stride —
# every sampled pixel must be its vector value exactly (opaque, 1:1 blit).
vgate_assert 03 snapshot 'snap-ipng-0.raw' <<'PY'
import glob, os, re, sys
raw = open(sys.argv[1], "rb").read()
W, H = 1280, 720
if len(raw) < W * H * 4:
    sys.exit("snapshot is %d bytes, want %dx%d BGRX" % (len(raw), W, H))
def px(x, y):
    k = (y * W + x) * 4
    return (raw[k + 2], raw[k + 1], raw[k])
rd = os.path.dirname(os.path.abspath(sys.argv[1]))
sers = glob.glob(os.path.join(rd, "vm-serial-*.log"))
if not sers:
    sys.exit("no vm-serial-*.log beside the snapshot")
ser = open(max(sers, key=os.path.getmtime), errors="replace").read()
pos = ser.find("gview: loaded IPNG.PNG")
if pos < 0:
    sys.exit("IPNG loaded receipt missing from serial")
ids = re.findall(r"gview: open id=(\d+)", ser[:pos])
m = re.search(r"open: id=%s owner=\d+ rect=(\d+),(\d+) (\d+)x(\d+)" % ids[-1], ser)
if not m:
    sys.exit("no kernel open rect for viewer window id=%s" % ids[-1])
rx, ry, rw, rh = map(int, m.groups())
im = re.search(r"gview: loaded IPNG\.PNG (\d+)x(\d+)", ser)
iw, ih = int(im.group(1)), int(im.group(2))
ix = rx + max(0, (rw - iw) // 2)
iy = ry + 16 + max(0, (rh - 28 - ih) // 2)
if ix < 0 or iy < 0 or ix + iw > W or iy + ih > H:
    sys.exit("anchored image rect (%d,%d %dx%d) escapes the scanout" % (ix, iy, iw, ih))
def vec(x, y):
    return ((x * 37 + y * 53) & 0xff, (x * 37 + y * 53 + 19) & 0xff,
            (x * 37 + y * 53 + 38) & 0xff)
n = ok = 0
for y in range(2, ih - 2, 3):
    for x in range(2, iw - 2, 3):
        n += 1
        ok += px(ix + x, iy + y) == vec(x, y)
frac = ok / max(n, 1)
if frac < 0.95:
    sys.exit("IPNG pixels wrong: %.3f of %d samples match the vector at img "
             "(%d,%d %dx%d) — the Adam7 pass walk did not scatter "
             "correctly" % (frac, n, ix, iy, iw, ih))
print("IPNG-PIXELS-OK img=(%d,%d) %dx%d vec=%.3f" % (ix, iy, iw, ih, frac))
PY

# --- run 04: a MOV with a soun track, played through the mixer (M202b #3385)
# The same one-boot shape on a `--sound` device: MP4A.MOV execs first —
# its video loads (the codec refusal is audio-side, never the file's) and
# its receipt names `audio=skipped codec=mp4a` — then AUD.MOV opens
# `-play` on top: the demux receipt names `audio=sowt ch=1 rate=22050`,
# the decode+negotiate lands on `gview: audio sowt ... out=f32 rate=48000
# ch=2`, and the seat reports `gview: audio streaming gen=`. Three `fg 2`
# dwells cover several 1 s loops; each wrap's video receipt carries
# `audio_frames=` (the mixer's own completed output frames — 48000 a
# second at the negotiated f32/stereo/48 kHz), `drift_ms=` (the absolute
# drift between the audio clock and the video loop's cumulative playing
# time) and `underruns=`. The named drift bound is 250 ms: the seat's
# four-period queue is ~43 ms of drain, so anything inside the window is
# scheduling noise and anything outside is a broken feed. `q` on the
# aud-done marker quits the topmost (AUD) viewer for exit 43; because both
# viewers are background jobs the kernel's `procs GOVIEW.ELF exited
# status=43` row is the exit evidence here, not the foreground user-exec
# row runs 01/02 own. MP4A stays parked like run 01's legs.
vgate_file script-aud.txt <<'EOF'
exec GOVIEW.ELF /host/MP4A.MOV &
exec GOVIEW.ELF -play /host/AUD.MOV &
fg 2
fg 2
fg 2
echo aud-done
EOF

vgate_run 04 -- \
    --display --screen '$RUN_DIR/gpu-screen-aud' \
    --sound \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-wm.txt' --script-after "virelai> " \
    --script2 '$RUN_DIR/script-aud.txt' --script2-after "wnd: registered" \
    --input-key 12 --input-key-after "aud-done" \
    --script-expect "procs GOVIEW.ELF exited status=43" --timeout 240

vgate_assert 04 output-contains 'SOUND: virtio-snd attached'
vgate_assert 04 serial-contains "VirelaiOS kernel has seized control."
vgate_assert 04 serial-contains "wnd: registered"
vgate_assert 04 serial-count "exec: loaded GOVIEW.ELF" 2
vgate_assert 04 serial-contains "gview: loaded MP4A.MOV 160x120 MOV bytes=95861 frames=10 audio=skipped codec=mp4a"
vgate_assert 04 serial-contains "gview: loaded AUD.MOV 160x120 MOV bytes=95861 frames=10 audio=sowt ch=1 rate=22050"
vgate_assert 04 serial-contains "gview: audio sowt ch=1 rate=22050 out=f32 rate=48000 ch=2"
vgate_assert 04 serial-contains "gview: audio streaming gen="
vgate_assert 04 serial-contains "gview: video frames=10 elapsed_ms="
vgate_assert 04 serial-contains "audio_frames="
vgate_assert 04 serial-contains "drift_ms="
vgate_assert 04 serial-contains "gview: quit"
vgate_assert 04 serial-contains "procs GOVIEW.ELF exited status=43"
vgate_assert 04 serial-absent "gview: audio refused"
vgate_assert 04 serial-absent "gview: audio stream err"
vgate_assert 04 serial-absent "[EXC] parking:"
vgate_assert 04 python <<'PY'
import os, re, sys
ser = open(os.environ["VG_SER"], errors="replace").read()
# The named drift bound: every loop receipt's drift_ms stays under
# 250 ms — the seat's queue is ~43 ms of drain, so an overrun means the
# audio feed stalled or the video clock lied.
drifts = [int(d) for d in re.findall(r"drift_ms=(\d+)", ser)]
if not drifts:
    sys.exit("no drift receipts in serial")
bad = [d for d in drifts if d > 250]
if bad:
    sys.exit("drift_ms %r over the 250 ms bound" % (bad,))
frames = [int(f) for f in re.findall(r"audio_frames=(\d+)", ser)]
if len(frames) != len(drifts):
    sys.exit("audio_frames/drift_ms receipt count mismatch")
# The device actually played: completed frames grow monotonically and
# the last receipt shows at least one full audio loop (48000 frames at
# the negotiated 48 kHz).
if frames != sorted(frames) or frames[-1] < 48000:
    sys.exit("audio_frames not advancing a full loop: %r" % (frames,))
if re.search(r"gview: video frames=10 elapsed_ms=(\d+)", ser) is None:
    sys.exit("no video loop receipt")
if ser.count("gview: quit") != 1 or ser.count("procs GOVIEW.ELF exited status=43") != 1:
    sys.exit("expected exactly one AUD quit -> GOVIEW status=43")
print("MOV audio: %d loop receipts, last audio_frames=%d, drift max %d ms (bound 250)"
      % (len(drifts), frames[-1], max(drifts)))
PY

# --- run 05: folder-aware browsing, fit and reveal (#3994) ---------------
# The chord burst is one input channel because every leg's events are
# ordered input to the same viewer: n walks 02 -> 03, the next n meets
# malformed 04BAD.PNG (named and excluded) before wrapping to 01, p wraps
# back to 03, f derives fit from the current viewport, and r execs GOFILES
# on the containing folder. This boot runs WND.BIN rather than the tabbed
# seat, so there is no fullscreen relayout to wait for: the burst anchors
# on `gview: ready`, with the fixture window at its deterministic 328x264
# open size. r is last because its handoff may take focus. The shell's
# bounded fg rows are the same dwell idiom run 01 uses, keeping the boot
# alive while the burst lands; no snapshot — the evidence is the ordered
# load/sibling/fit/reveal receipt sequence.
vgate_run 05 -- \
    --display --screen '$RUN_DIR/gpu-screen-browse' \
    --via-virtio --cvc-snap \
    --script '$RUN_DIR/script-wm.txt' --script-after "virelai> " \
    --script2 '$RUN_DIR/script-browse.txt' --script2-after "wnd: registered" \
    --input-chords 'n,n,p,f,r' --input-chords-after "gview: ready" \
    --script-expect "browse-done" --timeout 240

vgate_file script-browse.txt <<'EOF'
exec GOVIEW.ELF /host/BRWS/02.QOI &
fg 1
fg 1
fg 1
echo browse-done
EOF

vgate_assert 05 serial-contains "VirelaiOS kernel has seized control."
vgate_assert 05 serial-contains "wnd: registered"
vgate_assert 05 serial-count "exec: loaded GOVIEW.ELF" 1
vgate_assert 05 serial-contains "verdict=measured name=GOFILES.ELF"
vgate_assert 05 serial-contains "gofiles: nav declare /host/BRWS"
vgate_assert 05 serial-contains "gofiles: ready"
vgate_assert 05 serial-contains "gview: siblings n=4 current=2/4 excluded=NOTES.TXT(non-image)"
vgate_assert 05 serial-contains "gview: loaded 02.QOI 160x120 QOI bytes=340"
vgate_assert 05 serial-contains "gview: loaded 03.JPG 160x120 JPEG bytes=1987"
vgate_assert 05 serial-contains "gview: sibling next 03.JPG 3/4"
vgate_assert 05 serial-contains "gview: sibling skip 04BAD.PNG malformed"
vgate_assert 05 serial-contains "gview: loaded 01.PNG 160x120 PNG bytes=420"
vgate_assert 05 serial-contains "gview: sibling next 01.PNG 1/3 wrap"
vgate_assert 05 serial-contains "gview: sibling previous 03.JPG 3/3 wrap"
vgate_assert 05 serial-contains "gview: fit 314x236"
vgate_assert 05 serial-contains "gview: reveal 03.JPG in /host/BRWS pid="
vgate_assert 05 serial-absent "gview: decode err"
vgate_assert 05 serial-absent "[EXC] parking:"
vgate_assert 05 python <<'PY'
import os, re, sys
ser = open(os.environ["VG_SER"], errors="replace").read()
need = [
    "gview: siblings n=4 current=2/4 excluded=NOTES.TXT(non-image)",
    "gview: loaded 02.QOI",
    "gview: sibling next 03.JPG 3/4",
    "gview: sibling skip 04BAD.PNG malformed",
    "gview: sibling next 01.PNG 1/3 wrap",
    "gview: sibling previous 03.JPG 3/3 wrap",
    "gview: fit 314x236",
    "gview: reveal 03.JPG in /host/BRWS pid=",
]
pos = [ser.find(x) for x in need]
if -1 in pos or pos != sorted(pos):
    sys.exit("browse receipt order wrong: %r" % (pos,))
# 04BAD.PNG must never produce a loaded receipt, and the GOVIEW walk must
# name its exclusion exactly once. GOFILES' own listing may honestly name the
# same file after the reveal, so count only GOVIEW's sibling lines.
if "gview: loaded 04BAD.PNG" in ser:
    sys.exit("malformed sibling loaded")
if ser.count("gview: sibling skip 04BAD.PNG malformed") != 1:
    sys.exit("malformed sibling must be accounted exactly once by name")
if sum(1 for line in ser.splitlines() if "gview: sibling" in line and "04BAD.PNG" in line) != 1:
    sys.exit("malformed sibling remained in the walk after exclusion")
# The reveal must exec exactly one measured GOFILES process.
gofiles_execs = re.findall(r"RCPT stage=exec [^\n]*verdict=measured name=GOFILES\.ELF\b", ser)
if len(gofiles_execs) != 1:
    sys.exit("GOFILES exec count = %d, want 1" % len(gofiles_execs))
# Fit is geometry, not a zoom-table rung: the fit leg must not leave a
# numeric zoom receipt, since f never walks the zoom table.
if "gview: zoom z=" in ser:
    sys.exit("the browsing leg must not leave fit through a numeric zoom key")
print("browse order, malformed exclusion, wrap receipts, fit geometry and reveal all pinned")
PY
