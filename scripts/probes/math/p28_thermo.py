#!/usr/bin/env python3
"""P28 (Part 0c, ADR 0003): thermal renderers that the f64 evaluation narrows wrong, for tests/golden/thermo_render.tsv.

    python3 -I -B scripts/probes/math/p28_thermo.py

once is the port before Part 0c (validate.py's thermal_grid_ref, profile_lines and cycle_lines with f32 False: the
formula in f64 from ushma's values, the grid's origin and spacing and a normalized place narrowed to f32 before the
f32 steps after them); rust is Rust's f32 sequence (f32 True); exact is thermo_render_reference. f64 rounds an exact
tie right, so its failures are near-ties, the casts it rounds early, and the overflows it meets:
- **A heat-map channel.** min 0 and max 3: t = v/3, so a channel (4t, 2 − 4t, 4t − 2 or 4 − 4t) is a midpoint m when
  v is m's preimage; v rounded to f64 lies within 2^-53 of it, which f64's v/3 drops onto the midpoint (each band).
- **AlphaBlend.** t·alpha with alpha = 0.1f32 near a midpoint, the same way.
- **The same channel in a profile** (two equal samples, so the mean place is v/3).
- **Edges, samples and diagram points** 2^-60 or so from a midpoint, cancellations, zero signs, ranges at
  f64::EPSILON and past f64's largest, and products past f64's largest (built by hand in validate.py's
  thermo_render_extra).

validate.py's P28_* constants keep the searched inputs as emitted rows. Stdlib only.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.argv = [sys.argv[0], ROOT]
sys.path.insert(0, os.path.join(ROOT, "scripts", "oracle"))
import validate as V  # noqa: E402

BASE = [1.0, 0.0, 0.0, 1.0]


def wrong(a, b):
    return [i for i, (x, y) in enumerate(zip(a, b)) if not V.same([x], [y])] if len(a) == len(b) else ["length"]


def grid(v, mode=0, alpha=1.0, f32=None, hi=3.0):
    a = ([1, 1], [v], [0.0, 0.0], [1.0, 1.0], 0.0, hi, 0.0, mode, BASE, alpha)
    if f32 is None:
        return V.flat(V.thermal_grid_exact(*a)[0])
    return V.flat(V.thermal_grid_ref(*a, f32)[0])


def profile(v, f32=None, hi=3.0):
    a = ([v, v], 1.0, [0.0, 0.0, 0.0], [1.0, 0.0, 0.0], 0.0, hi)
    return V.profile_exact(*a) if f32 is None else V.profile_lines(*a, f32)


# A channel c = k·t + q (k = ±4) is the midpoint m at t = (m − q)/k, so v = hi·t. Band 1's preimage 3m/4 is an f64
# (so its neighbours lie too far for f64 to drop), hence max 0.7 there.
BANDS = (("green, band 1", 4, 0), ("blue, band 2", -4, 2), ("red, band 3", 4, -2), ("green, band 4", -4, 4))


def channel_search(k, q, model, hi):
    """v (f64) near hi·(m − q)/k for an f32 midpoint m in (½, 1) where the f64-once colour is wrong."""
    for j in range(1, 4000):
        m = 0.5 + (2 * j + 1) * 2.0 ** -25
        t = (V._Q(m) - q) / k
        v0 = float(V._Q(hi) * t)
        for d in (-1, 1, -2, 2, 0):
            v = v0 + d * math.ulp(v0)
            if wrong(model(v, False, hi), model(v, None, hi)):
                return v
    return None


def alpha_search(alpha):
    """v with t·alpha (t = v/3) within f64's reach of an f32 midpoint, where once is wrong."""
    for j in range(1, 4000):
        m = 0.0625 + (2 * j + 1) * 2.0 ** -28
        v0 = float(3 * V._Q(m) / V._Q(alpha))
        if not 0.0 < v0 < 3.0:
            continue
        for d in (-1, 1, -2, 2, 0):
            v = v0 + d * math.ulp(v0)
            if wrong(grid(v, 1, alpha, False), grid(v, 1, alpha)):
                return v
    return None


def main():
    alpha = V.r32(0.1)
    for label, k, q in BANDS:
        hi = 0.7 if k == 4 and q == 0 else 3.0
        v = channel_search(k, q, lambda x, f32=None, h=3.0: grid(x, 0, 1.0, f32, h), hi)
        print(f"P28 grid {label}, max {hi}: v {v!r}" + (f" = {v.hex()}" if v is not None else ""))
    v = alpha_search(alpha)
    print(f"P28 grid alpha 0.1f32: v {v!r}" + (f" = {v.hex()}" if v is not None else ""))
    for label, k, q in BANDS[:2]:
        hi = 0.7 if k == 4 and q == 0 else 3.0
        v = channel_search(k, q, profile, hi)
        print(f"P28 profile {label}, max {hi}: v {v!r}" + (f" = {v.hex()}" if v is not None else ""))


if __name__ == "__main__":
    main()
