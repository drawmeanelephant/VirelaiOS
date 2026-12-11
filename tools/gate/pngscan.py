#!/usr/bin/env python3
"""Shared PNG scanout decoder for vgate archive probes.

The decoder intentionally preserves the fleet probes' historical lax chunk
handling and channel packing. legacy_m21 preserves the distinct filter
arithmetic used by the four live-m21 window-placement probes.
"""

import struct
import zlib


def decode_png(data, legacy_m21=False):
    pos = 8
    idat = b""
    w = h = ct = depth = 0
    while pos < len(data):
        size, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + size]
        if kind == b"IHDR":
            w, h, depth, ct = struct.unpack(">IIBB", body[:10])
        elif kind == b"IDAT":
            idat += body
        pos += 12 + size
    raw = zlib.decompress(idat)
    bpp = 4 if ct == 6 else 3
    stride = w * bpp
    out = bytearray()
    prev = bytearray(stride)
    at = 0
    for _ in range(h):
        filt = raw[at]
        at += 1
        row = bytearray(raw[at:at + stride])
        at += stride
        if filt == 1:
            for x in range(bpp, stride):
                row[x] = (row[x] + row[x - bpp]) & 0xff
        elif filt == 2:
            for x in range(stride):
                row[x] = (row[x] + prev[x]) & 0xff
        elif filt == 3:
            for x in range(stride):
                left = row[x - bpp] if x >= bpp else 0
                up = prev[x] if not legacy_m21 or x >= bpp else 0
                row[x] = (row[x] + ((left + up) >> 1)) & 0xff
        elif filt == 4:
            for x in range(stride):
                left = row[x - bpp] if x >= bpp else 0
                up = prev[x]
                up_left = prev[x - bpp] if x >= bpp else 0
                if legacy_m21:
                    pa = abs(up - up_left)
                    pb = abs(left - up_left)
                    pc = abs(left + up - 2 * up_left)
                else:
                    p = left + up - up_left
                    pa, pb, pc = abs(p - left), abs(p - up), abs(p - up_left)
                pred = left if pa <= pb and pa <= pc else up if pb <= pc else up_left
                row[x] = (row[x] + pred) & 0xff
        out += row
        prev = row
    return w, h, bpp, ct, depth, out
