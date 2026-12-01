#!/usr/bin/env python3
"""P21 (Part 0c, ADR 0003): height-field normals within a hair of an f32 midpoint, for tests/golden/viz.tsv and
terrain.tsv.

    python3 -I -B scripts/probes/math/p21_normal_ties.py

A two-sample height field (spacing 1, one row) has the slope s = h0 − h1 at both vertices and the normal
(s, 1, 0)/√(1 + s²). For an f32 midpoint m, the x component is m at s* = m/√(1 − m²) and the y component at
s* = √(1/m² − 1). P21 takes h0 = s* rounded to f32 and h1 = h0 − s* rounded to f32, so h0 − h1 (exact, up to 48 bits)
lies within about 2^-48 of s*, relatively: the component then lies within about 2^-24 of an f32 ulp of m. That is
inside src/viz.cyr's fast-path band (2^-48 of the component), so its exact path decides it. For each it reports:
- the distance from m, in f32 ulps (decimal, 60 digits);
- whether the f64 evaluation (the slope, 1 + s², its square root, the quotient, narrowed) is the wrong f32. That is
  what an f64 evaluation without the exact path would give.

Midpoints are drawn with a fixed seed from [2^-8, 1). validate.py's P21_NORMAL_TIES keeps the first 2 wrong ones of
each component as emitted rows. Stdlib only.
"""
import decimal
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.argv = [sys.argv[0], ROOT]
sys.path.insert(0, os.path.join(ROOT, "scripts", "oracle"))
import validate as V  # noqa: E402

Q = V._Q
D = decimal.Decimal
decimal.getcontext().prec = 60


def midpoint(rng):
    b = rng.randrange(0x3B800000, 0x3F7FFFFF)
    return (Q(V.from_bits(b)) + Q(V.from_bits(b + 1))) / 2


def dec(q):
    return D(q.numerator) / D(q.denominator)


def heights(which, m):
    """(h0, h1), f32, with h0 − h1 within about 2^-48 of the slope that puts component `which` at m."""
    md = dec(m)
    s = md / (1 - md * md).sqrt() if which == "x" else (1 / (md * md) - 1).sqrt()
    h0 = V.r32(float(s))
    h1 = V.r32(float(D(h0) - s))
    return h0, h1


def component(which, h0, h1):
    """The exact component (validate.py's _out) and the f64 evaluation's f32."""
    sq = Q(h0) - Q(h1)
    w = 1 + sq * sq
    exact = V._out((sq, 1 if sq < 0 else 0), w) if which == "x" else V._out(V._Z1, w)
    sx = h0 - h1
    ln = math.sqrt(sx * sx + 1.0)
    f64 = V.r32(sx / ln if which == "x" else 1.0 / ln)
    return exact, f64


def distance(which, h0, h1, exact):
    """|component − m| in f32 ulps, m the f32 midpoint nearest it."""
    sd = D(h0) - D(h1)
    v = sd / (1 + sd * sd).sqrt() if which == "x" else 1 / (1 + sd * sd).sqrt()
    r = exact
    a, b = (r, V._next32(r)) if D(r) <= v else (V._next32(r, -1), r)
    m = (D(a) + D(b)) / 2
    return float(abs(v - m) / (D(b) - D(a)))


def main():
    rng = random.Random(21)
    for which in ("x", "y"):
        found, tried = [], 0
        while len(found) < 6 and tried < 20000:
            tried += 1
            h0, h1 = heights(which, midpoint(rng))
            exact, f64 = component(which, h0, h1)
            if V.bits(exact) != V.bits(f64):
                found.append((h0, h1, distance(which, h0, h1, exact), exact, f64))
        print(f"P21 {which}: {len(found)} wrong f64 narrowings in {tried} near-ties")
        for h0, h1, d, exact, f64 in found:
            print(f"  ({which!r}, 0x{V.bits(h0):08x}, 0x{V.bits(h1):08x}),  2^{math.log2(d):6.2f} ulp, "
                  f"exact {V.bits(exact):08x}, f64 {V.bits(f64):08x}")


if __name__ == "__main__":
    main()
