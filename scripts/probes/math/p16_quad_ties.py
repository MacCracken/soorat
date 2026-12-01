#!/usr/bin/env python3
"""P16a (Part 0c, ADR 0003): sprite quad corners within a hair of an f32 midpoint, for tests/golden/sprite.tsv.

    python3 -I -B scripts/probes/math/p16_quad_ties.py [count]      # count rotations per seed (default 1500)

A sprite with x = y = 0, height 0 and width w = W·2^-20 has three kinds of corner coordinate that depend on one
transcendental factor only:
- `x+`: the right corners' x, w/2·(1 + cos θ);
- `x-`: the left corners' x, w/2·(1 − cos θ);
- `y`: the right corners' y, w/2·sin θ.

For a given θ, each is W·γ in units of its f32 ulp, with γ fixed while W stays in one binade. The search takes seeded
f32 rotations θ. For each, it finds the integer W in that range with W·γ nearest a half-integer, which is a 2-D
closest-vector problem: a Lagrange-reduced basis, then Babai's point and its neighbours. sin and cos come from
scripts/oracle/validate.py's `_sincos_q` (decimal, no libm).

For each kind it prints the inputs whose exact value is closest to its midpoint, as (θ bits, W, kind), with:
- the distance, in f32 ulps;
- whether the f64 corner narrows to the wrong f32. That corner is what src/batch.cyr's fast path computes, from
  correctly rounded f64 sin and cos, in Rust's order.

validate.py's P16_QUAD_TIES holds the chosen ones as emitted rows. Its reference decides each row independently,
and the port must take its accurate path on them. Stdlib only.
"""
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
COUNT = int(sys.argv[1]) if len(sys.argv) > 1 else 1500
sys.argv = [sys.argv[0], ROOT]
sys.path.insert(0, os.path.join(ROOT, "scripts", "oracle"))
import validate as V  # noqa: E402

Q = V._Q


def near_half_w(g, lo, hi):
    """(W, d): the integer W in [lo, hi) with W·g nearest a half-integer, and that distance d (g a Fraction)."""
    wc = (lo + hi) // 2
    hl = max(1, (hi - lo) // 2)
    s = hl * hl                                   # scales u and S·(u·g − n) alike, so the reduced basis is balanced
    a = wc * g - Q(1, 2)
    tau = a - math.floor(a)

    def vec(u, n):
        return (Q(u), s * (u * g - n))

    def dot(p, q):
        return p[0] * q[0] + p[1] * q[1]

    b = [(1, 0), (0, 1)]                          # the lattice's (u, n) coordinates
    v1, v2 = vec(*b[0]), vec(*b[1])
    while True:                                   # Lagrange (Gauss) reduction
        if dot(v1, v1) > dot(v2, v2):
            b = [b[1], b[0]]
            v1, v2 = v2, v1
        mu = round(dot(v1, v2) / dot(v1, v1))
        if mu == 0:
            break
        b[1] = (b[1][0] - mu * b[0][0], b[1][1] - mu * b[0][1])
        v2 = vec(*b[1])
    t = (Q(0), -s * tau)                          # u·g − n + tau ≈ 0, so W = wc + u has W·g ≈ n + floor(a) + 1/2
    det = v1[0] * v2[1] - v1[1] * v2[0]
    al = (t[0] * v2[1] - t[1] * v2[0]) / det
    be = (v1[0] * t[1] - v1[1] * t[0]) / det
    best = None
    for da in (-2, -1, 0, 1, 2):
        for db in (-2, -1, 0, 1, 2):
            u = (round(al) + da) * b[0][0] + (round(be) + db) * b[1][0]
            w = wc + u
            if lo <= w < hi:
                x = w * g - Q(1, 2)
                d = abs(x - round(x))
                if best is None or d < best[1]:
                    best = (w, d)
    return best


def unit_range(g):
    """(lo, hi, γ): the W in [2^23, 2^24) for which W·g stays in one binade, the longer of the two, and W·γ the value
    in units of its ulp."""
    j = 0
    while g >= 2:
        g /= 2
        j += 1
    while g < 1:
        g *= 2
        j -= 1
    cut = int(math.ceil(2 ** 24 / g))
    if cut - 2 ** 23 >= 2 ** 24 - cut:
        return 2 ** 23, cut, g
    return cut, 2 ** 24, g / 2


def sprite(th, w_units):
    """The 13 f32 of the probe sprite: x = y = 0, width W·2^-20, height 0, rotation θ, white, the full texture."""
    return [0.0, 0.0, w_units * 2.0 ** -20, 0.0, th, 1.0, 1.0, 1.0, 1.0, 0.0, 0.0, 1.0, 1.0]


# (corner, coordinate) of each kind in quad_positions_ref's 8 outputs: x of the top-right corner (1), x of the top-left
# (0), y of the top-right (1).
SLOT = {"x+": 2, "x-": 0, "y": 3}


def f64_corner(th, w_units, kind):
    """The f64 corner src/batch.cyr's fast path computes, (p·u + q·v) + (b + hf), narrowed to f32."""
    hw = w_units * 2.0 ** -20 * 0.5
    c, s = V.cr_cos(th), V.cr_sin(th)
    if kind == "x+":
        e = ((hw * c) + (0.0 * s)) + (0.0 + hw)
    elif kind == "x-":
        e = ((-hw * c) + (0.0 * s)) + (0.0 + hw)
    else:
        e = ((hw * s) + (-0.0 * c)) + (0.0 + 0.0)
    return V.r32(e)


def main():
    rnd = random.Random(20261120)
    found = {"x+": [], "x-": [], "y": []}
    for _ in range(COUNT):
        th = V.r32(rnd.uniform(0.05, 3.0))
        s, c, _err = V._sincos_q(th, 40)
        for kind, g in (("x+", 1 + c), ("x-", 1 - c), ("y", s)):
            lo, hi, gam = unit_range(g)
            best = near_half_w(gam, lo, hi)
            if best is not None:                  # None: no candidate in range (a range too short to matter)
                found[kind].append((best[1], th, best[0]))
    print(f"P16a: {COUNT} rotations from seed 20261120, the closest per kind (distance in f32 ulps):")
    for kind in ("x+", "x-", "y"):
        for d, th, w in sorted(found[kind])[:6]:
            want = V.quad_positions_ref(*sprite(th, w)[0:5])[SLOT[kind]]
            got = f64_corner(th, w, kind)
            wrong = "f64 narrows WRONG" if V.bits(got) != V.bits(want) else "f64 narrows right"
            print(f"  ({V.bits(th):#010x}, {w}, {kind!r})  2^{math.log2(d):6.2f} ulp  θ = {th!r}  {wrong}")


if __name__ == "__main__":
    main()
