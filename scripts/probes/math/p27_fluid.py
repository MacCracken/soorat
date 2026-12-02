#!/usr/bin/env python3
"""P27 (Part 0c, ADR 0003): fluid renderers that the f64 evaluation narrows wrong, for tests/golden/fluid_render.tsv.

    python3 -I -B scripts/probes/math/p27_fluid.py

once is the port before Part 0c (validate.py's quads_ref, boards_ref and water_ref with f32 False: the formula in f64
from pravash's values, pravash's own speed, t narrowed before the heat map, the water's dx and heights narrowed
before heightfield_mesh); rust is Rust's f32 sequence (f32 True); exact is fluid_render_reference. f64 rounds an exact
tie right, so its failures are near-ties, and the casts and sub-calls it rounds early:
- **A quad corner.** x = 1 + 3·2^-24 (an f32 midpoint, odd below), size 2^-59: x − size/2 lies 2^-60 below it, which
  f64 drops, then rounds the tie to even (up).
- **A billboard normal.** right = (0, 3, 2^-40), up = (0, 2^-40, 1 + 2^-23): n.x = 3·(1 + 2^-23) − 2^-80, a midpoint
  less a share f64 drops.
- **pravash's speed.** velocity (ε, 3m, 4m): |v| = 5m + δ with δ just under half an f64 ulp, so the correct speed is
  5m and, with max_velocity 20, the heat map's green is m, an f32 midpoint: a tie. pravash's √((x² + y²) + z²) rounds
  its squares and sum, and for some m lands an ulp past 5m, off the tie. The search keeps such (m, ε).
- **h·y_scale near a midpoint.** h = mid/y_scale rounded to f64 (and its neighbours), y_scale 3: f64 rounds the product
  onto the midpoint where the exact one lies beside it.
- **Zero heights under signed scales.** Heights mixing +0, −0 and equal nonzero values under y_scale −2, −0 and 0: the
  slopes' zero signs (−0 only for a −0 less a +0 of the scaled heights; +0 for a cancellation).

validate.py's P27_* constants keep these as emitted rows. Stdlib only.
"""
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


def wrong(a, b):
    return [i for i, (x, y) in enumerate(zip(a, b)) if not V.same([x], [y])] if len(a) == len(b) else ["length"]


def part(pos, vel=(0.0, 0.0, 0.0), d=1000.0, pr=0.0):
    return (list(pos), list(vel), d, pr)


def quads(parts, size, mode, mv, f32=None):
    base = [1.0, 1.0, 1.0, 1.0]
    if f32 is None:
        return V.flat(V.quads_exact(parts, size, mode, base, mv, 1000.0, 1000.0)[0])
    return V.flat(V.quads_ref(parts, size, mode, base, mv, 1000.0, 1000.0, f32)[0])


def speed_search(rng):
    """(m, ε): m an f32 midpoint in (0.5, 1) and ε with |(ε, 3m, 4m)| = 5m + δ, δ just under half an f64 ulp of 5m, so
    the correct speed is 5m (green = m, a tie) while pravash's rounded squares and sums carry its √ an ulp past it, and
    the narrowed colour differs."""
    for _ in range(200000):
        m = (2 * rng.randrange(1 << 23, 1 << 24) + 1) * 2.0 ** -25
        eps = math.sqrt(10 * m * rng.uniform(0.40, 0.4999) * math.ulp(5 * m))
        vel = [eps, 3 * m, 4 * m]
        sp = math.sqrt((vel[0] * vel[0] + vel[1] * vel[1]) + vel[2] * vel[2])
        if V.fl_speed(vel) != 5 * m or sp == 5 * m:
            continue
        p = [part((0.0, 0.0, 0.0), vel)]
        if wrong(quads(p, 1.0, 1, 20.0, False), quads(p, 1.0, 1, 20.0)):
            return m, eps
    return None


def product_search(ys):
    """h (f64) with h·ys within f64's reach of an f32 midpoint, where once's narrowed product is wrong."""
    for j in range(1, 2000):
        mid = 2.0 + (2 * j + 1) * 2.0 ** -23
        h0 = mid / ys
        for k in range(-3, 4):
            h = h0 + k * 2.0 ** -51
            exact = V._out(V._zmul(V._z(h), V._z(ys)))
            if V.r32(h * ys) != exact:
                return h
    return None


def main():
    x = 1.0 + 3 * 2.0 ** -24
    p = [part((x, 0.0, 0.0))]
    ex, once, rust = quads(p, 2.0 ** -59, 0, 10.0), quads(p, 2.0 ** -59, 0, 10.0, False), quads(p, 2.0 ** -59, 0, 10.0, True)
    print(f"P27 quad corner x − 2^-60 below a midpoint: f64 wrong at {wrong(once, ex)}, Rust at {wrong(rust, ex)}")
    rv, uv = [0.0, 3.0, 2.0 ** -40], [0.0, 2.0 ** -40, 1.0 + 2.0 ** -23]
    base = [1.0, 1.0, 1.0, 1.0]
    args = ([part((0.0, 0.0, 0.0))], 1.0, rv, uv, 0, base, 10.0, 1000.0, 1000.0)
    ex = V.flat(V.boards_exact(*args)[0])
    once, rust = V.flat(V.boards_ref(*args, False)[0]), V.flat(V.boards_ref(*args, True)[0])
    print(f"P27 billboard normal n.x a midpoint less 2^-80: f64 wrong at {wrong(once, ex)[:4]}, Rust at {wrong(rust, ex)[:4]}")
    hit = speed_search(random.Random(27))
    if hit is None:
        print("P27 pravash's speed off the tie: none found")
    else:
        m, eps = hit
        print(f"P27 pravash's speed off the tie: m {m!r} = {m.hex()}, ε {eps!r} = {eps.hex()} (velocity (ε, 3m, 4m))")
    for ys in (3.0, 5.0):
        h = product_search(ys)
        print(f"P27 h·y_scale near a midpoint, y_scale {ys}: h {h!r}" + (f" = {h.hex()}" if h else ""))


if __name__ == "__main__":
    main()
