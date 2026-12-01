#!/usr/bin/env python3
"""P19 (Part 0c, ADR 0003): sphere normals within a hair of an f32 midpoint, for tests/golden/primitives.tsv.

    python3 -I -B scripts/probes/math/p19_sphere_ties.py

`sphere(segments, rings)`'s normal has the products sin φ·cos θ and sin φ·sin θ, with φ = π·y/rings and
θ = 2π·x/segments. Unlike a circle, a sphere has no free scale to tune, so P19 scans every sphere with
3 ≤ segments ≤ 64 and 2 ≤ rings ≤ 64. It computes each product in f64 from libm's sin and cos (a screen only, about
2^-52 off) and keeps those within 2^-20 f32 ulps of a midpoint: near enough that src/primitives.cyr's fast path,
whose bound is 2^-46 of the product (about 2^-22 ulp), may leave them to its accurate path. Each kept one is then settled exactly by validate.py's
_prod_ref (decimal), which gives:
- its distance from the midpoint, in f32 ulps;
- whether the product of the correctly rounded f64 factors, narrowed, is the wrong f32. That is what an f64
  evaluation without src/primitives.cyr's accurate path would give.

validate.py's P19_SPHERE_TIES keeps the chosen spheres as emitted rows. Stdlib only.
"""
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.argv = [sys.argv[0], ROOT]
sys.path.insert(0, os.path.join(ROOT, "scripts", "oracle"))
import validate as V  # noqa: E402

Q = V._Q


def mid_dist(p):
    """|p − m| / ulp for the f32 midpoint m nearest the f64 p, as a float (libm-level screen)."""
    r = V.r32(p)
    nb = V._next32(r) if p > r else V._next32(r, -1)
    m = (r + nb) / 2
    return abs(p - m) / abs(nb - r)


def exact_dist(t1, t2, w2):
    """The exact distance, in f32 ulps, from sin(2π·t1)·(cos or sin)(2π·t2) to its nearest f32 midpoint (decimal)."""
    s1, _c1, _e = V._sc2pi(t1, 60)
    s2, c2, _e2 = V._sc2pi(t2, 60)
    v = s1 * (c2 if w2 == 1 else s2)
    r = V._rn32_q(v)
    a, b = (r, V._next32(r)) if Q(r) <= v else (V._next32(r, -1), r)
    m = (Q(a) + Q(b)) / 2
    return float(abs(v - m) / (Q(b) - Q(a)))


def main():
    hits = []
    for seg in range(3, 65):
        cs = [(math.cos(2 * math.pi * x / seg), math.sin(2 * math.pi * x / seg)) for x in range(seg + 1)]
        for rings in range(2, 65):
            for y in range(1, rings):
                sp = math.sin(math.pi * y / rings)
                for x in range(seg + 1):
                    for w, f in ((1, cs[x][0]), (0, cs[x][1])):
                        p = sp * f
                        if p != 0.0 and mid_dist(p) < 2.0 ** -20:
                            hits.append((seg, rings, x, y, w))
    print(f"P19: {len(hits)} screened products within 2^-20 ulp of an f32 midpoint; settled exactly:")
    rows = []
    for seg, rings, x, y, w in hits:
        t1, t2 = Q(y, 2 * rings), Q(x, seg)
        d = exact_dist(t1, t2, w)
        want = V._prod_ref(Q(1), [(t1, 0), (t2, w)])
        f1 = float(V._sc2pi(t1, 40)[0])           # the correctly rounded f64 factors
        f2 = float(V._sc2pi(t2, 40)[1 if w == 1 else 0])
        wrong = V.bits(V.r32(f1 * f2)) != V.bits(want)
        rows.append((d, seg, rings, x, y, w, wrong))
    rows.sort()
    for d, seg, rings, x, y, w, wrong in rows[:16]:
        kind = "sin φ·cos θ" if w == 1 else "sin φ·sin θ"
        verdict = "f64 narrows WRONG" if wrong else "f64 narrows right"
        print(f"  sphere({seg}, {rings}) vertex ({x}, {y}) {kind}: 2^{math.log2(d):6.2f} ulp  {verdict}")


if __name__ == "__main__":
    main()
