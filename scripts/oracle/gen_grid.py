#!/usr/bin/env python3
"""Class G's example grid (ADR 0003 #7, decided at M9: sRGB stores within 0.6 of the exact byte): the bytes a
conforming device may store for Rust 1.2.0's examples/basic.rs sprite grid, derived, never measured. Writes
tests/grid_cases.cyr, which tests/gpu_grid.cyr (offscreen) and tests/gpu_window.cyr (the presented frame) include.

    python3 -I -B scripts/oracle/gen_grid.py .           # write tests/grid_cases.cyr
    python3 -I -B scripts/oracle/gen_grid.py . --check   # exit 1 if it is stale or a self-check fails

**The scene** (basic.rs): 25 sprites, 64 × 64 at (100 + 80·col, 100 + 80·row) for row and col 0–4, each tinted
`Color::RED.lerp(Color::BLUE, t)` with t = (row·5 + col) as f32 / 24.0, over a 1 × 1 white texture, cleared to
`Color::CORNFLOWER_BLUE` (0.392, 0.584, 0.929, 1.0), drawn into an sRGB target. The sprites don't overlap, so their
z-order doesn't show.

**The colours** are CPU values, class A, derived here from those definitions: t_k = k / 24 rounded once to f32 (an
integer converts exactly, `/` is correctly rounded), and a + (b − a)·t per channel rounded once (the port's lerp is the
correctly rounded one, ADR 0002 #33): r = f32(1 − t), g = 0, b = t, a = 1. The clear's channels are its decimals
rounded once to f32. The GPU tests compare soorat's values with these, bit for bit.

**The stores.** A covered pixel's fragment is the white texel times the sprite's colour. The texel is sRGB 255 sampled
nearest from a 1 × 1 texture: exactly 1 (sRGB's transfer function fixes 1, as M6's class G took it), so the product
is the interpolated colour exactly. The colour is constant over the sprite, so it interpolates to within 2^-20 of it
(the stated interpolation assumption, ADR 0003 #7). Alpha blending with a source alpha within 2^-20 of 1 moves a channel
by at most 2^-20 more (src·(1 − α) + dst·(1 − α), both at most 1). So a channel x reaches the store as some value in
[x − 2^-19, x + 2^-19] ∩ [0, 1]. The clear's value reaches it exactly. The sRGB store writes a byte within 0.6 of
255 × sRGB(v), computed exactly (the M9 decision, Direct3D 11.3's FLOAT → SRGB bound). sRGB (IEC 61966-2-1) is
12.92·v up to 0.0031308, else 1.055·v^(5/12) − 0.055, here in 80-digit decimal. So each channel's bytes are
[ceil(255·sRGB(lo) − 0.6), floor(255·sRGB(hi) + 0.6)]. Alpha is stored as unorm: 1 is 255 exactly (Vulkan's
conversion returns an integer result exactly), and α + 1·(1 − α) is 1 for any α.

**Coverage** is M6's rule: the sprites sit on whole pixels, so a pixel is covered exactly when its centre lies inside.

The self-checks refuse a bound within 10^-30 of an integer (where the rounding would be undecided at this precision)
and check that each exact byte, round(255·sRGB(x)), lies in its range.
"""
import os
import sys
from decimal import Decimal, getcontext
from fractions import Fraction as Q

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else ".")
CHECK = "--check" in sys.argv
OUT = os.path.join(ROOT, "tests", "grid_cases.cyr")

getcontext().prec = 80
SLACK = Q(1, 2 ** 19)          # the interpolation (2^-20) plus the blend's (2^-20)
STORE = Q(3, 5)                # the M9 decision: within 0.6 of the exact byte
KNEE = Q(31308, 10 ** 7)


def f32(q):
    """q (a non-negative Fraction below 2^128) rounded once to f32, ties to even, as a Fraction."""
    if q == 0:
        return Q(0)
    e = q.numerator.bit_length() - q.denominator.bit_length()
    while Q(2) ** e > q:
        e -= 1
    while Q(2) ** (e + 1) <= q:
        e += 1
    ulp = Q(2) ** max(e - 23, -149)
    m = q / ulp
    n = m.numerator // m.denominator
    rem = m - n
    if rem > Q(1, 2) or (rem == Q(1, 2) and n % 2 == 1):
        n += 1
    return n * ulp


def bits(q):
    """The f32 bits of the f32-exact Fraction q (non-negative, normal or zero)."""
    if q == 0:
        return 0
    e = q.numerator.bit_length() - q.denominator.bit_length()
    while Q(2) ** e > q:
        e -= 1
    while Q(2) ** (e + 1) <= q:
        e += 1
    m = q / Q(2) ** e
    frac = (m - 1) * 2 ** 23
    assert frac.denominator == 1, q
    return ((e + 127) << 23) | int(frac)


def dec(q):
    return Decimal(q.numerator) / Decimal(q.denominator)


def srgb255(q):
    """255 × sRGB(q) for 0 ≤ q ≤ 1, as an 80-digit Decimal."""
    if q <= KNEE:
        return dec(q * 255 * Q(1292, 100))
    v = dec(q)
    p = (v.ln() * Decimal(5) / Decimal(12)).exp()
    return Decimal(255) * (Decimal("1.055") * p - Decimal("0.055"))


def byte_range(lo, hi, problems, what):
    lo = max(lo, Q(0))
    hi = min(hi, Q(1))
    a = srgb255(lo) - dec(STORE)
    b = srgb255(hi) + dec(STORE)
    eps = Decimal("1e-30")
    for v in (a, b):
        if abs(v - v.to_integral_value()) < eps:
            problems.append(f"{what}: a bound {v} is within 1e-30 of an integer")
    blo = max(0, int(a.to_integral_value(rounding="ROUND_CEILING")))
    bhi = min(255, int(b.to_integral_value(rounding="ROUND_FLOOR")))
    return blo, bhi


def colours():
    """The 25 sprite colours (r, g, b, a as Fractions), k = row·5 + col."""
    out = []
    for k in range(25):
        t = f32(Q(k, 24))
        out.append((f32(1 - t), Q(0), t, Q(1)))
    return out


CLEAR = (f32(Q(392, 1000)), f32(Q(584, 1000)), f32(Q(929, 1000)), Q(1))


def derive():
    problems = []
    rows = []
    for k, c in enumerate(colours()):
        ranges = []
        for ch in range(3):
            lo, hi = byte_range(c[ch] - SLACK, c[ch] + SLACK, problems, f"sprite {k} channel {ch}")
            exact = int((srgb255(c[ch])).to_integral_value())
            if not lo <= exact <= hi:
                problems.append(f"sprite {k} channel {ch}: the exact byte {exact} is outside [{lo}, {hi}]")
            ranges.append((lo, hi))
        rows.append((c, ranges))
    clear = []
    for ch in range(3):
        lo, hi = byte_range(CLEAR[ch], CLEAR[ch], problems, f"clear channel {ch}")
        clear.append((lo, hi))
    return rows, clear, problems


def render(rows, clear):
    lines = ["# grid_cases.cyr — generated by scripts/oracle/gen_grid.py; do not edit (regenerate: python3 -I -B",
             "# scripts/oracle/gen_grid.py .). Rust 1.2.0's examples/basic.rs sprite grid: its colours (f32 bits) and the",
             "# bytes (inclusive) an sRGB store may write for each channel, derived from the M9 decision's 0.6 bound and the",
             "# interpolation assumption (see the script's docstring). Alpha is 255 everywhere.",
             "",
             "# Sprite k's colour (k = row·5 + col; k = 25 the clear) into out, 4 words: r, g, b, a as f32 bits.",
             "fn grid_colour(k, out) {"]
    allc = [c for c, _ in rows] + [CLEAR]
    for k, c in enumerate(allc):
        lines.append(f"    if (k == {k}) {{")
        for ch in range(4):
            lines.append(f"        store64(out + {ch * 8}, 0x{bits(c[ch]):08X});")
        lines += ["        return out;", "    }"]
    lines += ["    return 0;", "}", "",
              "# The bytes sprite k's pixels may hold (k = 25 the clear's) into out, 6 words: lo, hi for r, g, b.",
              "fn grid_range(k, out) {"]
    allr = [r for _, r in rows] + [clear]
    for k, rr in enumerate(allr):
        lines.append(f"    if (k == {k}) {{")
        for ch, (lo, hi) in enumerate(rr):
            lines.append(f"        store64(out + {ch * 16}, {lo});")
            lines.append(f"        store64(out + {ch * 16 + 8}, {hi});")
        lines += ["        return out;", "    }"]
    lines += ["    return 0;", "}", ""]
    return "\n".join(lines)


def main():
    rows, clear, problems = derive()
    for p in problems:
        print("gen_grid:", p)
    if problems:
        return 1
    text = render(rows, clear)
    if CHECK:
        try:
            with open(OUT, encoding="utf-8") as f:
                if f.read() != text:
                    print(f"gen_grid: {os.path.relpath(OUT, ROOT)} is stale (run without --check)")
                    return 1
        except FileNotFoundError:
            print(f"gen_grid: {os.path.relpath(OUT, ROOT)} is missing (run without --check)")
            return 1
        print("gen_grid: ok (25 sprite colours and the clear, every exact byte inside its range)")
        return 0
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"gen_grid: wrote {os.path.relpath(OUT, ROOT)}")
    for k, (c, rr) in enumerate(rows):
        print(f"  sprite {k:2}: r {float(c[0]):.9g} b {float(c[2]):.9g}  bytes "
              + "  ".join(f"[{lo}, {hi}]" for lo, hi in rr))
    print("  clear: " + "  ".join(f"{float(v):.9g} [{lo}, {hi}]" for v, (lo, hi) in zip(CLEAR, clear)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
