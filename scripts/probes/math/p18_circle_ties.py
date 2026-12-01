#!/usr/bin/env python3
"""P18 (Part 0c, ADR 0003): debug circle vertices within a hair of an f32 midpoint, for tests/golden/debug.tsv.

    python3 -I -B scripts/probes/math/p18_circle_ties.py

A circle about (0, 5, 0) of radius r = W·2^-20 has the vertex x_i = r·cos(2πi/n), and its z twin r·sin(2πi/n). For
each angle 2πi/n (n from 5 to 160, each angle once, 0 < i/n < 1/2 by symmetry) whose cosine is irrational (not a Niven angle), the search finds the W in one binade
with W·|cos| nearest a half-integer in units of the vertex's f32 ulp. It uses P16a's lattice search
(p16_quad_ties.py's near_half_w and unit_range), and validate.py's decimal sin and cos (no libm).

For the closest it prints (n, i, W) with:
- the distance, in f32 ulps;
- whether r times the correctly rounded f64 cosine, narrowed, is the wrong f32. That is what an f64 evaluation
  without src/debug_geom.cyr's accurate path would give.

validate.py's P18_CIRCLE_TIES keeps the chosen ones as emitted rows. Stdlib only.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.argv = [sys.argv[0], ROOT]
sys.path.insert(0, os.path.join(ROOT, "scripts", "oracle"))
sys.path.insert(0, HERE)
import validate as V  # noqa: E402

sys.argv = sys.argv[:1]                         # p16_quad_ties reads an optional count from argv
import p16_quad_ties as P16  # noqa: E402

Q = V._Q


def main():
    found, seen = [], set()
    for n in range(5, 161):
        for i in range(1, (n + 1) // 2):
            t = Q(i, n)
            if t in V._NIVEN_COS or t in seen:
                continue
            seen.add(t)
            _s, c, _err = V._sincos_2pi(t, 40)
            lo, hi, gam = P16.unit_range(abs(c))
            best = P16.near_half_w(gam, lo, hi)
            if best is None:
                continue
            w, d = best
            r = w * 2.0 ** -20
            want = V.circle_ref((0.0, 5.0, 0.0), r, n, [1.0, 1.0, 1.0, 1.0], False)[14 * (i - 1) + 7]
            got = V.r32(r * float(c))                # r times the correctly rounded f64 cosine
            found.append((float(d), n, i, w, V.bits(got) != V.bits(want)))
    found.sort()
    print(f"P18: {len(found)} distinct angles 2πi/n, n = 5 … 160; the closest (distance in f32 ulps):")
    for d, n, i, w, wrong in found[:16]:
        verdict = "f64 narrows WRONG" if wrong else "f64 narrows right"
        print(f"  ({n}, {i}, {w})  2^{math.log2(d):6.2f} ulp  {verdict}")


if __name__ == "__main__":
    main()
