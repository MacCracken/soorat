#!/usr/bin/env python3
"""P29 (Part 0c, ADR 0003): thermal networks and flux arrows that f64 gets wrong, for tests/golden/thermo_render.tsv.

    python3 -I -B scripts/probes/math/p29_network.py

once is the port before Part 0c (validate.py's network_lines with f32 False: angle 2π_f32·i/n with its cos and sin
correctly rounded, positions in f64 rounded once, each place narrowed before the f32 colour math); rust is Rust's f32
sequence; exact is network_exact (angle 2πi/n exactly, TAU being 2π under the constants rule). Beyond the angle,
which moves every position off the f32 π's by up to ~1.7·10^-7 relative:
- **The second line's test** needs no change: Rust draws it where cond / max_cond, rounded, exceeds 0.5, and that is
  exact. An f64 cond above max/2 (exact: max ≥ f64::EPSILON) is at least one of its own ulps above, so the quotient
  exceeds 0.5 by at least 2^-54 strictly (max lies below twice cond's binade), past the rounding boundary. The search
  confirms it: no (cond, max) with cond/max rounding to 0.5 while above it.
- **Circle near-ties.** Probe P18's vertices (a network's node i is a circle's vertex i): x within 2^-34 ulp of an f32
  midpoint, and the cross's ends x ± 2^-17 (a multiple of the ulp) with it.

**Flux arrows** (built by hand in thermo_render_extra): a coordinate is B + W/√R and a channel p·√(|q|²/max²) + q0.
With qy = a·2^-30, |q| = a·(1 + 2^-61) − …, which f64 rounds to a: where |q| = a would put a channel on a midpoint, f64
lands on the tie and the exact value lies just past it (each band); likewise a clamped tip 3·2^-24 + (1 − 2^-61). Two
nearly equal maxima (|q| = 5 against √(25 + 2^-60)) need the exact comparison; q = (7, 24) over a stored 32 makes a tip
exactly 0 that Rust's order in f64 puts at 2.8·10^-17.

thermo_render_extra adds the rows. Stdlib only.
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


def threshold_search(rng):
    """(cond, max) with cond/max rounding to 0.5 while the exact quotient exceeds it: max over wide binades, cond the
    f64 just above max/2 and a few steps further. None found is the claim."""
    for _ in range(200000):
        mx = math.ldexp(1.0 + rng.randrange(1 << 52) * 2.0 ** -52, rng.randrange(-52, 1000))
        c = mx / 2
        for _ in range(rng.randrange(1, 4)):
            c = math.nextafter(c, math.inf)
        if c / mx == 0.5 and Q(c) / Q(mx) > Q(1, 2):
            return c, mx
    return None


def wrong(a, b):
    return [i for i, (x, y) in enumerate(zip(a, b)) if not V.same([x], [y])] if len(a) == len(b) else ["length"]


def main():
    hit = threshold_search(random.Random(29))
    if hit is None:
        print("P29 threshold: none found in 200,000 (Rust's rounded cond/max > 0.5 is exact)")
    else:
        c, mx = hit
        print(f"P29 threshold: cond {c!r} = {c.hex()}, max {mx!r} = {mx.hex()}: cond/max rounds to 0.5, exact "
              f"{float(Q(c) / Q(mx) - Q(1, 2))!r} above it")
        args = ([1.0, 2.0, 3.0], [[0, 1], [1, 2]], [c, mx], [0.0, 0.0, 0.0], 1.0, 0.1)
        ex = V.network_exact(*args)
        rust = V.network_lines(*args, True, V.network_positions(3, args[3], 1.0, True))
        print(f"  lines: exact {len(ex) // 14}, Rust {len(rust) // 14}")
    for n, i, w, _ in V.P18_CIRCLE_TIES:
        r = w * 2.0 ** -20
        args = ([300.0] * n, [[0, i]], [], [0.0, 5.0, 0.0], r, 2.0 ** -17)
        ex = V.network_exact(*args)
        once = V.network_lines(*args, False, V.network_positions(n, args[3], r, False))
        print(f"P29 P18 tie n {n}, node {i}: the f64-once port wrong on {len(wrong(once, ex))} of {len(ex)} values")


if __name__ == "__main__":
    main()
