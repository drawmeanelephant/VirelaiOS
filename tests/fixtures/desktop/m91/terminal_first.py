"""Verify terminal output using the glyphs the guest actually renders."""

from pathlib import Path
import re


def atlas_medium():
    source = Path("kernel/src/font_atlas_data.zig").read_text()
    medium = source.split("pub const medium = struct {", 1)[1].split("};", 1)[0]
    return bytes(int(byte, 16) for byte in re.findall(r"\\x([0-9a-f]{2})", medium))


def check(path):
    raw = Path(path).read_bytes()
    width, height = 1280, 720
    assert len(raw) == width * height * 4, "missing full guest scanout"
    atlas = atlas_medium()

    def pixel(x, y):
        offset = (y * width + x) * 4
        return tuple(raw[offset:offset + 3])

    def glyph_at(ch, x, y):
        # The medium terminal ladder is 8x16, with 4-bit atlas alpha.
        pixels = [pixel(x + dx, y + dy) for dy in range(16) for dx in range(8)]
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

    def line_at(text, x, y):
        return all(glyph_at(ch, x + 8 * index, y) for index, ch in enumerate(text))

    # The result starts at the left edge of its own line. The echoed
    # command has the prompt and "echo " before qzxq, so it cannot match.
    result = next(((x, y) for y in range(100) for x in range(5)
                   if line_at("qzxq", x, y)), None)
    assert result, "qzxq output missing from its own terminal row"
    x, y = result
    assert y >= 16 and line_at("gosh>", x, y - 16), "prompt missing above the output"
    assert pixel(1200, 20) == pixel(1200, 680), "terminal background did not fill the viewport"
    print("focused terminal prompt and qzxq output are visible in the full guest scanout")
