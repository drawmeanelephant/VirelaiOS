#!/usr/bin/env python3
"""Pixel checks for the terminal-first scanouts in go-wm-default run 23."""

from pathlib import Path
import re

WIDTH, HEIGHT = 1280, 720
RAIL_H = 22
TITLE_H = 16
CELL_W, CELL_H = 8, 16
CONTENT_Y = RAIL_H
CONTENT_H = 670
GRID_Y = CONTENT_Y + TITLE_H
GRID_ROWS = (CONTENT_H - TITLE_H) // CELL_H
BOTTOM_CONTROLS_Y = 692


def atlas_medium():
    source = Path("kernel/src/font_atlas_data.zig").read_text()
    medium = source.split("pub const medium =", 1)[1].split("pub const bold", 1)[0]
    return bytes(int(byte, 16) for byte in re.findall(r"\\x([0-9a-f]{2})", medium))


def scanout(path):
    raw = Path(path).read_bytes()
    assert len(raw) == WIDTH * HEIGHT * 4, "missing full guest scanout"
    return raw


def pixel(raw, x, y):
    offset = (y * WIDTH + x) * 4
    return tuple(raw[offset:offset + 3])


def glyph_at(raw, atlas, ch, x, y):
    # The medium terminal ladder is 8x16, with 4-bit atlas alpha.
    pixels = [pixel(raw, x + dx, y + dy) for dy in range(16) for dx in range(8)]
    bg = max(set(pixels), key=pixels.count)
    delta = [max(abs(a - b) for a, b in zip(p, bg)) for p in pixels]
    if max(delta) < 60:
        return False
    cutoff = max(delta) * 0.5
    start = (ord(ch) - 32) * 64
    packed = atlas[start:start + 64]
    alpha = [level for byte in packed for level in (byte >> 4, byte & 15)]
    half_alpha = max(alpha) * 0.5
    return sum((d >= cutoff) != (a >= half_alpha)
               for d, a in zip(delta, alpha)) <= 2


def line_at(raw, atlas, text, x, y):
    return all(glyph_at(raw, atlas, ch, x + CELL_W * index, y)
               for index, ch in enumerate(text))


def first_line(raw, atlas, text, max_y):
    return next(((x, y) for y in range(max_y) for x in range(5)
                 if line_at(raw, atlas, text, x, y)), None)


def count_pixels(raw, x0, y0, x1, y1, color):
    return sum(pixel(raw, x, y) == color for y in range(y0, y1) for x in range(x0, x1))


def row_bytes(raw, x, y, width):
    out = bytearray()
    for dy in range(CELL_H):
        start = ((y + dy) * WIDTH + x) * 4
        out += raw[start:start + width * 4]
    return bytes(out)


def check(path):
    raw = scanout(path)
    atlas = atlas_medium()

    # The result starts at the left edge of its own line. The typed source
    # command has the prompt before it, so it cannot match this x=0 shape.
    result = first_line(raw, atlas, "qzxq", 100)
    assert result, "qzxq output missing from its own terminal row"
    x, y = result
    assert y >= TITLE_H and line_at(raw, atlas, "gosh>", x, y - CELL_H), \
        "prompt missing above the first output"
    assert pixel(raw, 1200, 20) == pixel(raw, 1200, 680), \
        "terminal background did not fill the startup viewport"
    print("focused terminal prompt and qzxq output are visible in the full guest scanout")


def check_desktop(path):
    raw = scanout(path)
    atlas = atlas_medium()

    # QZXQ2.SH emits enough identical rows to scroll the restarted shell.
    # In the desktop viewport the first terminal grid row is scanout y=38;
    # if even its top six pixels were still hidden by the 22px rail, this
    # exact 16px glyph row would not match there.
    assert line_at(raw, atlas, "qzxq", 0, GRID_Y), \
        "terminal row 0 does not start below the rail at scanout y=%d" % GRID_Y
    first = row_bytes(raw, 0, GRID_Y, 4 * CELL_W)
    for row in (1, 2):
        y = GRID_Y + row * CELL_H
        assert line_at(raw, atlas, "qzxq", 0, y), \
            "repeated qzxq row %d missing" % row
        assert row_bytes(raw, 0, y, 4 * CELL_W) == first, \
            "row 0 differs from repeat %d; chrome clipped its pixels" % row

    # The fill script leaves the fresh prompt on the final grid row. Matching
    # the whole 16px prompt glyph run there proves the last terminal row ends
    # at scanout y=677, fourteen pixels above the floating bottom controls.
    last_y = GRID_Y + (GRID_ROWS - 1) * CELL_H
    assert line_at(raw, atlas, "gosh>", 0, last_y), \
        "last visible terminal prompt row is missing or clipped"
    assert last_y + CELL_H <= BOTTOM_CONTROLS_Y, \
        "terminal grid reaches the bottom-control band"

    # The glyph checks alone would also pass on a frame with the chrome
    # erased. Pin the dark-theme seat pixels too: the rail carries its
    # selection/button fills, and the bottom band carries the control
    # plates. Raw scanouts are BGRX, so these triples are byte order.
    selection_bgr = (0x60, 0x44, 0x2a)  # theme.Dark.Selection 0x2a4460
    button_bgr = (0x48, 0x37, 0x2d)     # theme.Dark.BtnIdle 0x2d3748
    chrome_bgr = (0x1c, 0x17, 0x11)     # theme.Dark.ChromeBg 0x11171c
    desktop_bgr = (0x26, 0x20, 0x18)    # theme.Dark.Bg 0x182026
    surface_bgr = (0x35, 0x2d, 0x22)    # theme.Dark.Surface 0x222d35
    rail_fills = count_pixels(raw, 0, 0, WIDTH, RAIL_H, selection_bgr)
    rail_fills += count_pixels(raw, 0, 0, WIDTH, RAIL_H, button_bgr)
    assert rail_fills > 1000, "desktop rail pixels are missing"
    bottom_plates = count_pixels(raw, 0, BOTTOM_CONTROLS_Y, WIDTH, HEIGHT, chrome_bgr)
    assert bottom_plates > 1000, "bottom control pixels are missing"
    bottom_bg = count_pixels(raw, 0, BOTTOM_CONTROLS_Y, WIDTH, HEIGHT, desktop_bgr)
    assert bottom_bg > 10000, "bottom chrome band was not repainted with the desktop background"
    launcher_stale = count_pixels(raw, 0, BOTTOM_CONTROLS_Y, 264, HEIGHT, surface_bgr)
    assert launcher_stale < 100, "dismissed launcher pixels remain in the bottom chrome band"
    print("desktop rail leaves terminal row 0 whole; last row clears the bottom controls")
