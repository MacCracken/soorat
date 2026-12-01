#!/usr/bin/env python3
"""P16b's checker (Part 0c, ADR 0003): src/batch.cyr's quad corners against the exact value.

    python3 -I -B scripts/probes/math/p16_check.py build/logs/p16-quad.log

P16b (`p16_quad.tcyr`) prints the inputs and the 8 positions of 20,000 seeded sprites. Each position is compared
with scripts/oracle/validate.py's quad_positions_ref (exact, its precision raised until the rounding is decided).

The checker also replays src/batch.cyr's fast path in Python floats, which is the same IEEE binary64 arithmetic:
(p·u + q·v) + (b + hf) and its bound 2^-48·Σ|term|. It counts the positions whose interval narrows to two f32s, which
the port decides on its accurate path, and the positions where narrowing the f64 alone would be wrong. A zero rotation
is exact in the port (b plus 0 or w), so it counts none there. For sin and cos it takes the correctly rounded f64
(validate.py's cr_sin and cr_cos). The port's are its fast kernel's, within a few ulps of those (probe P17), so the
counts are the port's to within a few positions. The bound's extra (|p| + |q|)·err term is
left out. Stdlib only.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.argv = [sys.argv[0], ROOT] + sys.argv[1:]
sys.path.insert(0, os.path.join(ROOT, "scripts", "oracle"))
import validate as V  # noqa: E402

SIGNS = ((-1, -1), (1, -1), (1, 1), (-1, 1))


def fast_path(x, y, w, h, rot):
    """For each of the 8 positions: (decided, f64 narrowed), as src/batch.cyr's _sr_quad_pos computes them."""
    if rot == 0.0:
        sn, cs = 0.0, 1.0
    else:
        sn, cs = V.cr_sin(rot), V.cr_cos(rot)
    hw, hh = w * 0.5, h * 0.5
    out = []
    for sx, sy in SIGNS:
        kx, ky = (hw if sx > 0 else -hw), (hh if sy > 0 else -hh)   # a sign flip, as src/batch.cyr's
        for b, hf, p, u, q, v in ((x, hw, kx, cs, -ky, sn), (y, hh, kx, sn, ky, cs)):
            t1, t2 = p * u, q * v
            e = (t1 + t2) + (b + hf)
            mag = ((abs(t1) + abs(t2)) + abs(b)) + abs(hf)
            if not math.isfinite(mag) or mag == 0.0 or rot == 0.0:
                out.append((True, V.r32(e)))
                continue
            err = mag * 2.0 ** -48
            lo, hi = V.r32(e - err), V.r32(e + err)
            out.append((V.bits(lo) == V.bits(hi), V.r32(e)))
    return out


def main():
    with open(sys.argv[2], encoding="utf-8") as f:
        lines = [l.strip() for l in f]
    n = bad = undecided = f64_wrong = 0
    kinds = {"cancelling": [0, 0, 0], "other": [0, 0, 0]}
    i = 0
    while i < len(lines):
        if lines[i] != "Q":
            i += 1
            continue
        vals = [V.from_bits(int(t, 16)) for t in lines[i + 1:i + 14]]
        i += 14
        x, y, w, h, rot = vals[0:5]
        got = vals[5:13]
        want = V.quad_positions_ref(x, y, w, h, rot)
        fp = fast_path(x, y, w, h, rot)
        cancel = (V.bits(x) == V.bits(-w) and h == 0.0) or (V.bits(y) == V.bits(-h) and w == 0.0)
        kind = "cancelling" if cancel else "other"
        for j in range(8):
            n += 1
            k = kinds[kind]
            k[0] += 1
            if not V.same([got[j]], [want[j]]):
                bad += 1
                print(f"MISMATCH sprite ({x!r}, {y!r}, {w!r}, {h!r}, {rot!r}) position {j}: "
                      f"port {V.bits(got[j]):#010x}, exact {V.bits(want[j]):#010x}")
            if not fp[j][0]:
                undecided += 1
                k[1] += 1
            if not V.same([fp[j][1]], [want[j]]):
                f64_wrong += 1
                k[2] += 1
    print(f"P16b: {n // 8} sprites, {n} positions: {n - bad} correctly rounded, {bad} not")
    print(f"  accurate path (the fast interval spans two f32s): {undecided} positions; narrowing the f64 alone "
          f"is wrong on {f64_wrong}")
    for kind, (m, u, wr) in kinds.items():
        print(f"  {kind:10}: {m:6} positions, {u:5} on the accurate path, {wr:5} where the f64 alone is wrong")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
