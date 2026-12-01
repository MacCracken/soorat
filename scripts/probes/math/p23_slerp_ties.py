#!/usr/bin/env python3
"""P23 (Part 0c, ADR 0003): slerps whose f64 evaluation narrows to the wrong f32, for tests/golden/animation.tsv.

    python3 -I -B scripts/probes/math/p23_slerp_ties.py

slerp64 is Rust's formula in f64 from the f32 inputs, with correctly rounded acos and sin, narrowed once: the port's
before Part 0c. Against slerp_exact (validate.py: the formula's exact value rounded once) it is right on every
recorded row, and wrong where a component cancels:
- **Cancellations.** For random unit a and b and t, q_j = sin((1 − t)θ)·a_j + sin(tθ)·b_j. Newton on b_j (θ follows
  it through c) finds the root of q_j; its f32 neighbours cancel q_j to about 2^-24 of its terms, so the f64 terms'
  roundings (2^-53 of them) move x_j by about 2^-29 relatively, and on some draws narrow it to the wrong f32. The
  search keeps such draws for slerp (t an f32), for t far outside [0, 1] (10^6 and −3·10^12, where the arguments'
  reduction matters), and for interpolate_rotation with keys at 0 and 3 (t = time/3, not dyadic).
- **nlerp cancellations.** Above c = 0.9995f32 q_j = (1 − t)·a_j + t·b_j. With a_j small (so c stays above
  0.9995f32), b_j = −(1 − t)·a_j/t rounded to f32 (and its neighbours) cancels q_j. For t near 0.01, 1 − t has about
  30 bits (an f32 t with an odd 24-bit significand), so the f64 product (1 − t)·a_j rounds and the f64 evaluation narrows wrong on some draws (for t = 0.3, the
  products are exact and only their sum rounds, once). The search keeps them for slerp and for keys at 0 and 3.
- **Three squares.** A rational output (the nlerp branch, t = 0, ½ or 1) is never an f32 midpoint: q_j/|q| = M/2^E
  (M odd, E ≥ 2; every midpoint below 1 has E ≥ 25) with q_j integers would need Σ_{k≠j} q_k² = 4^i·(8l + 7), which no
  three squares sum to (Legendre). A brute force over every q in [−12, 12]^4 finds no q_j/|q| of that shape.

validate.py's P23_* constants keep what this prints as emitted rows. Stdlib only.
"""
import itertools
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


def unit4(rng):
    """A random unit quaternion, its components rounded to f32."""
    v = [rng.gauss(0.0, 1.0) for _ in range(4)]
    n = math.sqrt(sum(x * x for x in v))
    return [V.r32(x / n) for x in v]


def q_f64(a, b, t, j):
    """q_j = sin((1 − t)θ)·a_j + sin(tθ)·b_j in f64 (b and c negated when c < 0)."""
    c = ((a[0] * b[0] + a[1] * b[1]) + a[2] * b[2]) + a[3] * b[3]
    if c < 0.0:
        b, c = [-y for y in b], -c
    th = math.acos(min(c, 1.0))
    return math.sin((1.0 - t) * th) * a[j] + math.sin(t * th) * b[j]


def cancel(rng, t, time=None, tries=400):
    """(a, b, j, f64, exact) with q_j cancelled near its root, where the f64 evaluation narrows wrong: slerp at the
    f32 t, or (time given) interpolate_rotation with keys at 0 and 3, t = time/3, whose f64 evaluation took bracket's
    rounded t."""
    tf = t if time is None else time / 3.0
    for _ in range(tries):
        a, b = unit4(rng), unit4(rng)
        c = sum(x * y for x, y in zip(a, b))
        if not 0.05 < abs(c) < 0.95:
            continue
        j = rng.randrange(4)
        bj = b[j]
        for _ in range(30):
            b2 = list(b)
            b2[j] = bj
            g = q_f64(a, b2, tf, j)
            h = 1e-7 * max(abs(bj), 1e-3)
            b2[j] = bj + h
            dg = (q_f64(a, b2, tf, j) - g) / h
            if dg == 0.0:
                break
            step = g / dg
            bj -= step
            if abs(step) < 1e-17:
                break
        for k in (-1, 0, 1):
            b2 = list(b)
            b2[j] = V._next32(V.r32(bj), k)
            if time is None:
                got, exact = V.slerp64(a, b2, t), V.slerp_exact(a, b2, t)
            else:
                keys = [(0.0, list(a)), (3.0, list(b2))]
                got = V.slerp64(a, b2, V._t_out(V._bracket_exact(keys, time)[3]))
                exact = V.rotation_keys_exact(keys, time)
            if not V.same(got, exact):
                return a, b2, j, got, exact
    return None


def nlerp_cancel(rng, t, time=None, tries=20000):
    """(a, b, f64, exact) in the nlerp branch with x cancelling, where the f64 evaluation narrows wrong: slerp at the
    f32 t, or (time given) interpolate_rotation with keys at 0 and 3."""
    tf = t if time is None else time / 3.0
    for _ in range(tries):
        a = unit4(rng)
        lim = math.sqrt(0.0004 * tf / (1.0 - tf))
        a[0] = V.r32(rng.uniform(0.25, 1.0) * lim * (1 if rng.random() < 0.5 else -1))
        b = [V.r32(x + rng.uniform(-1e-5, 1e-5)) for x in a]
        bx = V.r32(-(1.0 - tf) * a[0] / tf)
        for k in (-1, 0, 1):
            b2 = [V._next32(bx, k)] + b[1:]
            if not sum(V._Q(x) * V._Q(y) for x, y in zip(a, b2)) > V._Q_9995:
                continue
            if time is None:
                got, exact = V.slerp64(a, b2, t), V.slerp_exact(a, b2, t)
            else:
                keys = [(0.0, list(a)), (3.0, list(b2))]
                got = V.slerp64(a, b2, V._t_out(V._bracket_exact(keys, time)[3]))
                exact = V.rotation_keys_exact(keys, time)
            if not V.same(got, exact):
                return a, b2, got, exact
    return None


def show(label, a, b, extra, got, exact):
    print(f"  {label}: a ({', '.join(f'0x{V.bits(x):08x}' for x in a)}), b ({', '.join(f'0x{V.bits(x):08x}' for x in b)})"
          f"{extra}")
    print(f"      f64 {' '.join(f'{V.bits(x):08x}' for x in got)}  exact {' '.join(f'{V.bits(x):08x}' for x in exact)}")


def main():
    rng = random.Random(23)
    print("P23 slerp cancellations where the f64 evaluation narrows wrong:")
    for t in (0.3, 0.7, 0.45, 1e6, -3e12):
        t32 = V.r32(t)
        hit = cancel(rng, t32)
        if hit is None:
            print(f"  t {t32}: none found")
            continue
        a, b, j, got, exact = hit
        show(f"t 0x{V.bits(t32):08x} (component {j})", a, b, "", got, exact)
    print("P23 interpolate_rotation (keys at 0 and 3, t = time/3) cancellations:")
    for time in (0.9, 2.2):
        hit = cancel(rng, None, V.r32(time))
        if hit is None:
            print(f"  time {time}: none found")
            continue
        a, b, j, got, exact = hit
        show(f"time 0x{V.bits(V.r32(time)):08x} (component {j})", a, b, "", got, exact)
    print("P23 nlerp cancellations (x) where the f64 evaluation narrows wrong:")
    for tb in (0x3C4985F1,):                           # t near 0.0123: an odd significand (24 bits)
        hit = nlerp_cancel(rng, V.from_bits(tb))
        if hit is None:
            print(f"  t 0x{tb:08x}: none found")
            continue
        a, b, got, exact = hit
        show(f"t 0x{tb:08x}", a, b, "", got, exact)
    hit = nlerp_cancel(rng, None, V.r32(1.3))
    if hit is None:
        print("  keys at 0 and 3: none found")
    else:
        a, b, got, exact = hit
        show(f"keys at 0 and 3, time 0x{V.bits(V.r32(1.3)):08x}", a, b, "", got, exact)
    mids = 0
    for q in itertools.product(range(-12, 13), repeat=4):
        s = sum(x * x for x in q)
        r = math.isqrt(s)
        if s == 0 or r * r != s:
            continue
        for x in q:
            f = Q(x, r)
            d = f.denominator
            if f.numerator % 2 and d >= 4 and d & (d - 1) == 0:
                mids += 1
    print(f"P23 three squares: {mids} components q_j/|q| shaped as a midpoint in [−12, 12]^4 (expected 0)")


if __name__ == "__main__":
    main()
