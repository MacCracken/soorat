#!/usr/bin/env python3
"""The screenshot encoders' oracle (ADR 0003 #7, decided at M8): decodes every fixture in tests/golden/screenshot/ with
stdlib decoders written from the formats' specifications, independently of the encoders.

    python3 -I -B scripts/oracle/check_screenshots.py . --check   # validate the fixtures (CI and the gate)
    python3 -I -B scripts/oracle/check_screenshots.py . --write   # validate build/screenshot/'s, then make them the fixtures

tests/screenshot.tcyr encodes eight patterns (PATTERNS, its `ss_pattern`) as PNG, BMP and JPEG with soorat's
`sr_encode_pixels` (selah 1.0.1's encoders, vendored), compares each encoding with its fixture byte for byte, and writes
each run's encodings to build/screenshot/. The fixtures are therefore the encoders' own output, and this script is what
makes them correct:
- **PNG** (ISO/IEC 15948, the W3C PNG specification): the signature; each chunk's length, type and CRC-32 (zlib's
  `crc32`, the specification's polynomial); IHDR first and once (the size, bit depth 8, colour type 6, compression,
  filter and interlace methods 0), the IDAT chunks consecutive, IEND last and empty; the IDAT stream inflated (zlib), one
  filter byte (0–4) and 4·width bytes a row, each row unfiltered (None, Sub, Up, Average, Paeth with its predictor as the
  specification gives it). The pixels must be the pattern's exactly.
- **BMP** (Microsoft's BITMAPFILEHEADER and BITMAPV4HEADER): 'BM', the file size, the pixel offset; a 108-byte V4 header
  with the size, one plane, 32 bits, BI_BITFIELDS (3) and the image size; the four masks, each channel read through its
  mask; rows bottom-up (a positive height), no padding at 32 bits. The pixels must be the pattern's exactly.
- **JPEG** (ITU-T T.81, JFIF): SOI first, EOI last; the marker segments well formed (each length within the file); a
  baseline SOF0 of precision 8, three components and the pattern's size; at least one DQT and one DHT before the scan;
  one SOS, then entropy-coded data in which every 0xFF is stuffed (0xFF00) or a restart marker, up to EOI. JPEG has no
  single correct output, so its bytes are the vendored encoder's own (tests/screenshot.tcyr checks that), and this
  checks the form and the size.
Stdlib only.
"""
import os
import shutil
import struct
import sys
import zlib

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else ".")
CHECK = "--check" in sys.argv
WRITE = "--write" in sys.argv
FIXTURES = os.path.join(ROOT, "tests", "golden", "screenshot")
BUILD = os.path.join(ROOT, "build", "screenshot")
EXTS = ["png", "jpg", "bmp"]

# (name, width, height, formula, colour): tests/screenshot.tcyr's ss_meta and ss_colour.
PATTERNS = [("rust5x3", 5, 3, 0, 0), ("red2x2", 2, 2, 1, 0xFF0000FF), ("black4x4", 4, 4, 1, 0),
            ("grad17x9", 17, 9, 2, 0), ("one1x1", 1, 1, 1, 0x4E382210), ("wide64x1", 64, 1, 2, 0),
            ("tall1x64", 1, 64, 2, 0), ("avg12x6", 12, 6, 3, 0)]


def pattern(w, h, f, colour):
    """The pattern's RGBA8 bytes, as tests/screenshot.tcyr's ss_pattern builds them."""
    out = bytearray()
    for i in range(w * h * 4):
        px, c = i // 4, i % 4
        x, y = px % w, px // w
        if f == 0:
            v = (i * 7) % 251
        elif f == 1:
            v = (colour >> (c * 8)) & 0xFF
        elif f == 2:
            v = (x * 13 + y * 29 + c * 71 + (x * y) % 17) & 0xFF
        elif y == 0:
            v = (x * 37 + c * 11 + 5) & 0xFF
        else:
            v = ((out[i - 4] if x > 0 else 0) + out[i - w * 4]) // 2
        out.append(v)
    return bytes(out)


class Bad(Exception):
    pass


def need(cond, what):
    if not cond:
        raise Bad(what)


def paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def decode_png(data):
    """The RGBA8 pixels and size of an 8-bit RGBA PNG (the module docstring's checks)."""
    need(data[:8] == b"\x89PNG\r\n\x1a\n", "the PNG signature")
    pos, chunks = 8, []
    while pos < len(data):
        need(pos + 12 <= len(data), "a chunk past the end")
        n = struct.unpack(">I", data[pos:pos + 4])[0]
        typ = data[pos + 4:pos + 8]
        need(pos + 12 + n <= len(data), f"chunk {typ!r} past the end")
        body = data[pos + 8:pos + 8 + n]
        crc = struct.unpack(">I", data[pos + 8 + n:pos + 12 + n])[0]
        need(crc == zlib.crc32(typ + body) & 0xFFFFFFFF, f"chunk {typ!r}'s CRC")
        chunks.append((typ, body))
        pos += 12 + n
    types = [t for t, _ in chunks]
    need(types[0] == b"IHDR" and types.count(b"IHDR") == 1, "IHDR first and once")
    need(types[-1] == b"IEND" and chunks[-1][1] == b"", "IEND last and empty")
    idat = [i for i, t in enumerate(types) if t == b"IDAT"]
    need(idat and idat == list(range(idat[0], idat[-1] + 1)), "the IDAT chunks consecutive")
    w, h, depth, ctype, comp, filt, inter = struct.unpack(">IIBBBBB", chunks[0][1])
    need(len(chunks[0][1]) == 13 and w > 0 and h > 0, "IHDR's size")
    need((depth, ctype, comp, filt, inter) == (8, 6, 0, 0, 0), "8-bit RGBA, methods 0")
    raw = zlib.decompress(b"".join(chunks[i][1] for i in idat))
    stride = 4 * w
    need(len(raw) == h * (1 + stride), "the inflated length")
    out, prev = bytearray(), bytes(stride)
    for y in range(h):
        ft = raw[y * (1 + stride)]
        row = bytearray(raw[y * (1 + stride) + 1:(y + 1) * (1 + stride)])
        need(ft <= 4, f"row {y}'s filter type {ft}")
        for x in range(stride):
            a = row[x - 4] if x >= 4 else 0
            b = prev[x]
            c = prev[x - 4] if x >= 4 else 0
            row[x] = (row[x] + (0, a, b, (a + b) // 2, paeth(a, b, c))[ft]) & 0xFF
        out += row
        prev = bytes(row)
    return bytes(out), w, h


def _mask_channel(v, mask):
    if mask == 0:
        return 255
    shift = (mask & -mask).bit_length() - 1
    return (v & mask) >> shift


def decode_bmp(data):
    """The RGBA8 pixels and size of a 32-bit BI_BITFIELDS BMP with a BITMAPV4HEADER (the module docstring's checks)."""
    need(data[:2] == b"BM", "'BM'")
    size, _r, off = struct.unpack("<IIi", data[2:14])
    need(size == len(data), "the file size field")
    hdr, w, h, planes, bpp, comp, isize = struct.unpack("<IiiHHII", data[14:38])
    need(hdr == 108, "a BITMAPV4HEADER (108 bytes)")
    need(off == 14 + hdr, "the pixel offset after the headers")
    need(w > 0 and h > 0, "a bottom-up size")
    need(planes == 1 and bpp == 32 and comp == 3, "one plane, 32 bits, BI_BITFIELDS")
    need(isize == w * h * 4 and off + isize == len(data), "the image size")
    rm, gm, bm, am = struct.unpack("<IIII", data[54:70])
    need(all(m and (m >> ((m & -m).bit_length() - 1)) == 0xFF for m in (rm, gm, bm, am)), "8-bit masks")
    out = bytearray()
    for y in range(h):
        row = off + (h - 1 - y) * w * 4
        for x in range(w):
            v = struct.unpack("<I", data[row + x * 4:row + x * 4 + 4])[0]
            out += bytes(_mask_channel(v, m) for m in (rm, gm, bm, am))
    return bytes(out), w, h


def check_jpeg(data):
    """The size of a baseline JPEG (the module docstring's checks)."""
    need(data[:2] == b"\xff\xd8", "SOI first")
    need(data[-2:] == b"\xff\xd9", "EOI last")
    pos, seen, size = 2, set(), None
    while True:
        need(pos + 4 <= len(data) and data[pos] == 0xFF, f"a marker at {pos}")
        m = data[pos + 1]
        n = struct.unpack(">H", data[pos + 2:pos + 4])[0]
        need(n >= 2 and pos + 2 + n <= len(data), f"marker {m:#x}'s length")
        body = data[pos + 4:pos + 2 + n]
        seen.add(m)
        if m == 0xC0:
            prec, hh, ww, nc = struct.unpack(">BHHB", body[:6])
            need(prec == 8 and nc == 3, "a baseline 8-bit, three-component frame")
            size = (ww, hh)
        need(m not in (0xC1, 0xC2, 0xC3), "baseline only")
        pos += 2 + n
        if m == 0xDA:
            break
    need(0xDB in seen and 0xC4 in seen and size is not None, "DQT, DHT and SOF0 before the scan")
    i = pos
    while i < len(data) - 2:
        if data[i] == 0xFF:
            need(data[i + 1] == 0x00 or 0xD0 <= data[i + 1] <= 0xD7, f"an unstuffed 0xFF at {i}")
            i += 2
        else:
            i += 1
    return size


def validate(dirpath):
    """Every pattern's three encodings in dirpath: a list of problems."""
    problems = []
    for name, w, h, f, colour in PATTERNS:
        want = pattern(w, h, f, colour)
        for ext in EXTS:
            path = os.path.join(dirpath, f"{name}.{ext}")
            if not os.path.exists(path):
                problems.append(f"{os.path.relpath(path, ROOT)}: missing")
                continue
            data = open(path, "rb").read()
            try:
                if ext == "png":
                    px, ww, hh = decode_png(data)
                    need((ww, hh) == (w, h) and px == want, "decodes back to the pattern exactly")
                elif ext == "bmp":
                    px, ww, hh = decode_bmp(data)
                    need((ww, hh) == (w, h) and px == want, "decodes back to the pattern exactly")
                else:
                    need(check_jpeg(data) == (w, h), "the frame's size is the pattern's")
            except (Bad, zlib.error, struct.error, IndexError) as e:
                problems.append(f"{os.path.relpath(path, ROOT)}: {e}")
    return problems


def main():
    if WRITE:
        problems = validate(BUILD)
        for p in problems:
            print("check_screenshots:", p)
        if problems:
            return 1
        os.makedirs(FIXTURES, exist_ok=True)
        for name, *_ in PATTERNS:
            for ext in EXTS:
                shutil.copyfile(os.path.join(BUILD, f"{name}.{ext}"), os.path.join(FIXTURES, f"{name}.{ext}"))
        print(f"check_screenshots: wrote {len(PATTERNS) * len(EXTS)} validated fixtures")
        return 0
    problems = validate(FIXTURES)
    for p in problems:
        print("check_screenshots:", p)
    if problems:
        return 1
    print(f"check_screenshots: ok ({len(PATTERNS)} patterns: PNG and BMP decode back exactly, JPEG well formed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
