#!/usr/bin/env python3
"""P22 (Part 0c, ADR 0003): keyframe brackets and local transforms Rust's f32 sequence gets wrong, for
tests/golden/animation.tsv.

    python3 -I -B scripts/probes/math/p22_bracket_ties.py

- **Brackets.** Rust's t is ((time − ta) as f32 / (tb − ta) as f32) in f32: three roundings. Against
  (time − ta)/(tb − ta) rounded once (validate.py's _bracket_exact), a seeded search over keys a tiny ta from zero (so
  the subtractions round) finds times where Rust's t is the wrong f32.
- **Unsorted tracks.** Rust's partition point moves its base only onto a key ≤ time, and the key after the base it
  returns was probed and found > time (or is the last key, which a Between time precedes). So ta ≤ time < tb on any
  track, sorted or not: t lies in [0, 1), tb − ta > 0, and bracket's clamp never acts (nor a −0 t). A brute force over
  every track of 3 to 5 keys with times 0 to 4 and half-step query times checks it.
- **Lerp near-ties.** va + (vb − va)·t with keys at 0 and 1: for an f32 midpoint m and a time, vb·time carries m and a
  small va tunes the rest, so the exact value lies about 2^-48 of m away. Where the f64 evaluation (its four products
  exact, its sums rounded) narrows to the wrong f32, src/animation.cyr's fast path leaves it to its exact path.
- **Cancelling rotations.** compose_trs's 1 − 2(y² + z²) for y the f32 nearest 1/√2 and z the f32 that brings the
  sum nearest 1/2 from below: once about 2^-30 short (Rust's f32 sum rounds it to 0), once as close as z allows, where
  the f64 evaluation (the port's before Part 0c) narrows to the wrong f32 too.

validate.py's P22_* constants keep what this prints as emitted rows. Stdlib only.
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


def rust_t(keys, time):
    br = V.bracket_ref(keys, time)
    return br[3] if br and br[0] == "Between" else None


def exact_t(keys, time):
    br = V._bracket_exact(keys, time)
    return V._t_out(br[3]) if br and br[0] == "Between" else None


def main():
    rng = random.Random(22)
    found = []
    while len(found) < 3:
        ta = V.r32(-rng.uniform(2.0 ** -40, 2.0 ** -20))
        tb = V.r32(rng.uniform(0.5, 4.0))
        time = V.r32(rng.uniform(0.0, float(tb)))
        keys = [(ta, [0.0]), (tb, [1.0])]
        r, e = rust_t(keys, time), exact_t(keys, time)
        if r is not None and V.bits(r) != V.bits(e):
            found.append((ta, tb, time, r, e))
    print("P22 brackets where Rust's f32 t is wrong (ta, tb, time):")
    for ta, tb, time, r, e in found:
        print(f"  (0x{V.bits(ta):08x}, 0x{V.bits(tb):08x}, 0x{V.bits(time):08x}),  rust {V.bits(r):08x}, exact "
              f"{V.bits(e):08x}")
    clamped = 0
    for n in range(3, 6):
        for times in itertools.product(range(5), repeat=n):
            keys = [(float(t), [float(k)]) for k, t in enumerate(times)]
            for th in range(10):
                time = th / 2.0
                if len(keys) > 1 and keys[0][0] < time < keys[-1][0]:
                    hi = min(max(V.partition_point(keys, time), 1), n - 1)
                    if not keys[hi - 1][0] <= time < keys[hi][0]:
                        clamped += 1
    print(f"P22 unsorted tracks: {clamped} brackets outside ta ≤ time < tb (expected 0)")
    lerps = []
    while len(lerps) < 3:
        m = (Q(V.from_bits(b := rng.randrange(0x3E800000, 0x3F7FFFFF))) + Q(V.from_bits(b + 1))) / 2
        time = V.r32(rng.uniform(0.25, 0.75))
        vb = V.r32(float(m / Q(time)))
        va = V.r32(float((m - Q(vb) * Q(time)) / (1 - Q(time))))
        keys = [(0.0, [va]), (1.0, [vb])]
        exact = V._lerp_exact(V._bracket_exact(keys, time))[0]
        f64 = V.r32(((va * 1.0 - va * time) + vb * time) - vb * 0.0)
        if V.bits(exact) != V.bits(f64):
            lerps.append((va, vb, time, exact, f64))
    print("P22 lerps (keys at 0 and 1) where the f64 evaluation narrows wrong (va, vb, time):")
    for va, vb, time, exact, f64 in lerps:
        print(f"  (0x{V.bits(va):08x}, 0x{V.bits(vb):08x}, 0x{V.bits(time):08x}),  exact {V.bits(exact):08x}, f64 "
              f"{V.bits(f64):08x}")
    y = V.from_bits(0x3F3504F3)
    r0 = 1 - 2 * Q(y) ** 2
    z = V.r32(math.sqrt(float((r0 - Q(1, 2 ** 30)) / 2)))
    b = 1 - 2 * (Q(y) ** 2 + Q(z) ** 2)
    rust = V.r32(1.0 - V.r32(2.0 * V.r32(V.r32(y * y) + V.r32(z * z))))
    print(f"P22 cancelling rotation: y 0x{V.bits(y):08x}, z 0x{V.bits(z):08x}: 1 − 2(y² + z²) = {float(b):.6e}, "
          f"Rust's f32 {rust:.6e}")
    zc = V.r32(math.sqrt(float(r0 / 2)))
    best = None
    for k in range(-64, 65):
        zk = V._next32(zc, k)
        bk = 1 - 2 * (Q(y) ** 2 + Q(zk) ** 2)
        if bk > 0 and (best is None or bk < best[1]):
            best = (zk, bk)
    zk, bk = best
    f64 = V.r32(1.0 - 2.0 * (y * y + zk * zk))
    print(f"P22 closest rotation: z 0x{V.bits(zk):08x}: 1 − 2(y² + z²) = {float(bk):.6e} (f32 "
          f"{V.bits(V._rn32_q(bk)):08x}), the f64 evaluation's f32 {V.bits(f64):08x}")


if __name__ == "__main__":
    main()
