#!/usr/bin/env python3
"""The processor's half of temporal anti-aliasing (ADR 0002 #105; src/jitter.cyr), for tests/jitter.tcyr. Writes
tests/taa_cases.cyr.

    python3 -I -B scripts/oracle/gen_taa.py .           # write tests/taa_cases.cyr
    python3 -I -B scripts/oracle/gen_taa.py . --check   # exit 1 if it is stale or a self-check fails

**The mathematics**, all in exact fractions, each result rounded once to f32:
- the places within a pixel: Halton's sequence in the bases 2 and 3 (a number's digits mirrored behind the point), its
  members 1 to 16, less 1/2;
- a matrix whose picture is moved by (x, y) pixels: to clip space's x is added 2x/width times its w, and from y taken
  2y/height times w, which moves what is drawn by x pixels to the right and y down;
- what takes one frame's picture to the frame before: before times the inverse of now, by Gauss and Jordan;
- what a depth means: with h the ratio of the third row's direction to the fourth's and g what is left of their last
  numbers, depth = h + g / distance. For a camera with near and far plane those are far/(far - near) and -near times it.

The cameras stand anywhere, some 10 km from the middle of the world, and look anywhere; their matrices are made in
fractions of f64 numbers and rounded to f32, as a game's are. Stdlib only.
"""
import math
import os
import random
import struct
import sys
from fractions import Fraction as F

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else ".")
CHECK = "--check" in sys.argv
OUT = os.path.join(ROOT, "tests", "taa_cases.cyr")


def bits(x):
    return struct.unpack("<I", struct.pack("<f", x))[0]


def value(b):
    return F(struct.unpack("<f", struct.pack("<I", b))[0])


def rounded(x):
    """The f32 nearest the fraction x (bits), ties to even."""
    x = F(x)
    if x == 0:
        return 0
    sign, x = (0x80000000, -x) if x < 0 else (0, x)
    e = max(x.numerator.bit_length() - x.denominator.bit_length(), -126)
    while F(2) ** e > x and e > -126:
        e -= 1
    while F(2) ** (e + 1) <= x:
        e += 1
    q = x / F(2) ** (e - 23)
    n = q.numerator // q.denominator
    rest = q - n
    if rest > F(1, 2) or (rest == F(1, 2) and n % 2 == 1):
        n += 1
    return sign | (((e + 126) << 23) + n)


def halton(k, base):
    x, part = F(0), F(1, base)
    while k:
        x += part * (k % base)
        k //= base
        part /= base
    return x


def camera(rng, at, far_plane):
    """A camera's matrix, column-major, as f32 bits, and its near and far plane."""
    yaw, pitch, roll = rng.uniform(-3, 3), rng.uniform(-1.4, 1.4), rng.uniform(-3, 3)
    cy, sy, cp, sp, cr, sr = (f(a) for a in (yaw, pitch, roll) for f in (math.cos, math.sin))
    right0, up0, ahead = (cy, 0.0, -sy), (sy * sp, cp, cy * sp), (-sy * cp, sp, -cy * cp)
    right = [cr * a + sr * b for a, b in zip(right0, up0)]
    up = [cr * b - sr * a for a, b in zip(right0, up0)]
    tan, aspect, near = rng.uniform(0.3, 1.2), rng.uniform(0.5, 2.4), rng.choice([0.05, 0.1, 0.25])
    sz = far_plane / (far_plane - near)
    rows = [(right, 1 / (tan * aspect), 0.0), (up, 1 / tan, 0.0), (ahead, sz, near), (ahead, 1.0, 0.0)]
    m = [0] * 16
    for r, (axis, scale, less) in enumerate(rows):
        for c in range(3):
            m[c * 4 + r] = bits(axis[c] * scale)
        m[12 + r] = bits((-sum(a * p for a, p in zip(axis, at)) - less) * scale)
    return m, near, far_plane


def inverse(m):
    """The exact inverse of the column-major m (16 fractions)."""
    a = [[m[c * 4 + r] for c in range(4)] + [F(int(r == k)) for k in range(4)] for r in range(4)]
    for c in range(4):
        p = next(r for r in range(c, 4) if a[r][c] != 0)
        a[c], a[p] = a[p], a[c]
        a[c] = [x / a[c][c] for x in a[c]]
        for r in range(4):
            if r != c:
                a[r] = [x - a[r][c] * y for x, y in zip(a[r], a[c])]
    return [a[r][4 + c] for c in range(4) for r in range(4)]


def product(a, b):
    return [sum(a[k * 4 + r] * b[c * 4 + k] for k in range(4)) for c in range(4) for r in range(4)]


def jittered(m, x, y, w, h):
    out = list(m)
    for c in range(4):
        last = value(m[c * 4 + 3])
        out[c * 4] = rounded(value(m[c * 4]) + 2 * value(x) / w * last)
        out[c * 4 + 1] = rounded(value(m[c * 4 + 1]) - 2 * value(y) / h * last)
    return out


def words(name, what, rows):
    """A Cyrius function that writes row k's f32 bits at out."""
    s = [f"# {what}", f"fn {name}(k, out) {{"]
    for k, row in enumerate(rows):
        s.append(f"    if (k == {k}) {{")
        s += [f"        store32(out + {4 * j}, 0x{b:08X});" for j, b in enumerate(row)]
        s.append("    }")
    return s + ["    return out;", "}", ""]


def main():
    rng = random.Random(20270101)
    places = [[rounded(halton(k, 2) - F(1, 2)), rounded(halton(k, 3) - F(1, 2))] for k in range(1, 17)]
    moved, back, depths = [], [], []
    for k in range(8):
        at = [rng.uniform(-1, 1) * 10 ** rng.uniform(0, 4) for _ in range(3)]
        m, near, far_plane = camera(rng, at, rng.choice([100.0, 1000.0, 20000.0]))
        w, h = rng.choice([(1920, 1080), (640, 360), (3840, 2160), (1, 1), (333, 777)])
        x, y = bits(rng.uniform(-0.5, 0.5)), bits(rng.uniform(-0.5, 0.5))
        j = jittered(m, x, y, w, h)
        moved.append(m + [x, y, w, h] + j)
        # A step to the side and a turn since the frame before.
        step = [a + rng.uniform(-0.05, 0.05) for a in at]
        rng2 = random.Random(k)
        before, _n, _f = camera(rng2, step, far_plane)
        now, near2, far2 = camera(random.Random(k), at, far_plane)
        now = jittered(now, x, y, 1920, 1080)
        r = product([value(b) for b in before], inverse([value(b) for b in now]))
        size = max(abs(v) for v in r)
        assert size < 10 ** 9
        back.append(before + now + [rounded(v) for v in r])
        depths.append(now + [bits(near2), bits(far2)])
    text = "\n".join(
        ["# taa_cases.cyr — generated by scripts/oracle/gen_taa.py; do not edit (regenerate: python3 -I -B",
         "# scripts/oracle/gen_taa.py .). Places within a pixel, matrices moved by them, and ways back to the frame before,",
         "# each number exact and rounded once (see the script's docstring).",
         "",
         "const TAC_CASES = 8;",
         ""]
        + words("tac_place", "Place k of 16 within a pixel: x and y, 2 f32.", places)
        + words("tac_moved", "Case k: a camera's matrix (16 f32), x and y (f32), the width and height (u32), and the "
                "matrix moved.", moved)
        + words("tac_back", "Case k: what a camera saw before and sees now (16 f32 each), and the first times the "
                "second's inverse.", back)
        + words("tac_depth", "Case k: a camera's matrix, and its near and its far plane (f32).", depths))
    if CHECK:
        try:
            with open(OUT, encoding="utf-8") as f:
                same = f.read() == text
        except FileNotFoundError:
            same = False
        if not same:
            print("tests/taa_cases.cyr: stale (run scripts/oracle/gen_taa.py . to regenerate)")
            return 1
    else:
        with open(OUT, "w", encoding="utf-8") as f:
            f.write(text)
        print("wrote tests/taa_cases.cyr")
    print("gen_taa: ok (16 places, 8 cameras)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
