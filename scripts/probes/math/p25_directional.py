#!/usr/bin/env python3
"""P25 (Part 0c, ADR 0003): directional light matrices whose f64 evaluation narrows to the wrong f32, for
tests/golden/shadow.tsv.

    python3 -I -B scripts/probes/math/p25_directional.py

dir64 is Rust's formula in f64 from the f32 inputs, rounded once (the port before Part 0c). Against directional_exact
(validate.py: every entry its exact value rounded once) it is right on every recorded row, and wrong where a decision
or an entry lies closer to its boundary than f64's roundings:
- **The up switch.** |d̂.y| > 0.99f32 is d_y² > c²·|d|² (c = 0.99f32 = 4152361/2^22). With d = (X, Y, z) for integers
  Y and X = ⌊Y·√(1/c² − 1)⌋, the rest R = Y²(1/c² − 1) − X² is small when Y·√(1/c² − 1) is just above an integer;
  z = √R rounded to f32 (and its neighbours) puts |d̂.y| within about 2^-55 of c, where f64's normalization decides
  either way. Equality is impossible: it needs M = 2^44 − 4152361² to be a sum of two squares, and 3 divides M once.
- **The zero-length guard.** |d| < 1e-10f32 is |d|² < L². a an ulp or so below L, s = √(L² − a²) and b = √(L² − a²
  − s²) rounded to f32 (and b's neighbours) put |d|² within 2^-70 of L², where f64's sum decides either way.
- **A rotation entry near a midpoint.** right.x = −d_z/√(d_x² + d_z²) (d_y = 0). For an f32 midpoint μ, the
  continued fraction of √(1/μ² − 1) gives integers d_x/d_z whose ratio puts −right.x within 2^-50 of μ: a
  convergent followed by a large partial quotient. Some of them narrow wrong in f64.
- **The translations near a midpoint, against the port's own fast path** (fast_model: its f64 operations on the
  exact numerators, before its slack). With integer d and c the numerators are integers N: the x translation
  N/√(d_x² + d_z²) (d_y = 0) and the y translation N/√(A·B) (d_y = 1) take N = the integer nearest μ·√W, the
  centre solving the linear equation (extended Euclid); the z translation (N/√A − near)/(1 − near) takes near to
  cancel N/√A's distance from μ; d̂_x/(far − near) takes far nearest d_x/(μ·√A) and near its 2^-36 rest, so far −
  near is inexact in f64 (and its low part decides the comparison). The searches keep those that fast_model narrows
  wrong.

validate.py's P25_* constants keep what this prints as emitted rows; its shadow_extra_rows adds the hand-built
cases (exact zeros, ties, cancellations, the span guard at 2^-149, infinite bounds), which this checks too. Stdlib
only.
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
C = Q(V.F32_0_99)
L = Q(V.F32_1E_10)


def dir64(d, c, e, n, f):
    return [V.r32(x) for x in V.directional_ref(d, c, e, n, f, V.ident)]


def exact(d, c, e, n, f):
    return V.directional_exact(d, c, e, n, f)


def hexs(v):
    return " ".join(f"{V.bits(x):08x}" for x in v)


def odd_part_check():
    """The primes ≡ 3 mod 4 dividing M = 2^44 − 4152361² to an odd power (any one rules out an exact tie)."""
    m = 2 ** 44 - 4152361 ** 2
    bad, p = [], 2
    while p * p <= m:
        k = 0
        while m % p == 0:
            m //= p
            k += 1
        if k % 2 and p % 4 == 3:
            bad.append(p)
        p += 1
    if m > 1 and m % 4 == 3:
        bad.append(m)
    return bad


def switch_search(rng, want):
    k2 = 1 / (C * C) - 1
    found = []
    for _ in range(200000):
        if len(found) >= want:
            break
        y = rng.randrange(1 << 23, 1 << 24)
        t = y * y * k2
        x = math.isqrt(t.numerator // t.denominator)
        r = t - x * x
        if r <= 0 or r > Q(x) / 64:
            continue
        z0 = V.r32(math.sqrt(float(r)))
        for dk in range(-2, 3):
            z = V._next32(z0, dk)
            s = Q(-1, 1 << 24)
            d = [V.r32(float(x * -s)), V.r32(float(y * -s)), V.r32(float(Q(z) * -s))]
            a = sum(Q(v) ** 2 for v in d)
            ex = Q(d[1]) ** 2 > C * C * a
            dd = V.normalize3(d, V.ident)
            f64 = abs(dd[1]) > V.F32_0_99
            if ex != f64:
                found.append((d, ex))
                break
    return found


def guard_search(want):
    found = []
    for j in range(1, 400):
        if len(found) >= want:
            break
        a = V._next32(V.F32_1E_10, -j)
        r = L * L - Q(a) ** 2
        s = V.r32(math.sqrt(float(r)))
        r2 = r - Q(s) ** 2
        if r2 <= 0:
            continue
        b0 = V.r32(math.sqrt(float(r2)))
        for dk in range(-3, 4):
            b = V._next32(b0, dk)
            d = [a, s, b]
            ex = sum(Q(v) ** 2 for v in d) < L * L
            ln = math.sqrt((a * a + s * s) + b * b)
            if ex != (ln < V.F32_1E_10):
                found.append((d, ex))
                break
    return found


def cf_convergents(num, den, qmax):
    """The convergents p/q (q ≤ qmax, p ≤ qmax) of the rational num/den."""
    out = []
    p0, q0, p1, q1 = 0, 1, 1, 0
    while den:
        a = num // den
        num, den = den, num - a * den
        p0, q0, p1, q1 = p1, q1, a * p1 + p0, a * q1 + q0
        if q1 > qmax or p1 > qmax:
            break
        out.append((p1, q1))
    return out


def midpoint_search(rng, want):
    found = []
    for _ in range(20000):
        if len(found) >= want:
            break
        j = rng.randrange(1 << 23, 1 << 24)
        mu = Q(2 * j + 1, 1 << 25)                       # a midpoint in [0.5, 1)
        a2 = (1 - mu * mu) / (mu * mu)                    # α² = d_x²/d_z²
        sc = 1 << 240
        al = math.isqrt(a2.numerator * sc // a2.denominator)   # α·2^120
        for p, q in cf_convergents(al, 1 << 120, (1 << 24) - 1)[-3:]:
            v2 = Q(q * q, p * p + q * q)
            if abs(v2 / (mu * mu) - 1) > Q(1, 1 << 49):
                continue
            d = [V.r32(p / 2 ** 24), 0.0, V.r32(q / 2 ** 24)]
            c0 = [0.0, 0.0, 0.0]
            got, ex = dir64(d, c0, 1.0, 0.0, 1.0), exact(d, c0, 1.0, 0.0, 1.0)
            if not V.same(got, ex):
                found.append((d, got, ex))
                break
    return found


def fast_model(d, c, e, n, f):
    """The port's fast path (src/shadow_math.cyr) in f64 without its slack: entries 2, 12, 13 and 14."""
    x, y, z = d
    a = (x * x + y * y) + z * z
    u0, u1 = (1.0, 0.0) if y * y > (V.F32_0_99 ** 2) * a else (0.0, 1.0)
    e0, e1, e2 = y * 0.0 - z * u1, z * u0 - x * 0.0, x * u1 - y * u0
    b = (e0 * e0 + e1 * e1) + e2 * e2
    g0, g1, g2 = e1 * z - e2 * y, e2 * x - e0 * z, e0 * y - e1 * x
    p12 = (e0 * c[0] + e1 * c[1]) + e2 * c[2]
    p13 = (g0 * c[0] + g1 * c[1]) + g2 * c[2]
    p14 = (x * c[0] + y * c[1]) + z * c[2]
    d1 = f - n
    return {2: x / (d1 * math.sqrt(a)), 12: -p12 / (e * math.sqrt(b)), 13: -p13 / (e * math.sqrt(a * b)),
            14: (-(p14 / math.sqrt(a)) - n) / d1}


def sqrt_q(q, bits=200):
    """√q to 2^-bits (a Fraction)."""
    return Q(math.isqrt(q.numerator * (1 << (2 * bits)) // q.denominator), 1 << bits)


def egcd(a, b):
    if b == 0:
        return a, 1, 0
    g, u, v = egcd(b, a % b)
    return g, v, u - (a // b) * v


def solve2(p, q, rhs):
    """Integers (s, t) with p·s + q·t = rhs and |s| ≤ q/2, for coprime p, q > 0."""
    _, u, v = egcd(p, q)
    s, t = u * rhs, v * rhs
    k = s // q
    s, t = s - k * q, t + k * p
    if s > q // 2:
        s, t = s - q, t + p
    return s, t


def is32(v):
    return V.r32(float(v)) == v


def odd24(rng, lo, hi):
    return rng.randrange(1 << lo, 1 << hi) | 1


def fast_wrong(d, c, e, n, f, idx):
    return V.r32(fast_model(d, c, e, n, f)[idx]) != exact(d, c, e, n, f)[idx]


def x_search(rng, want):
    """d = (x, 0, z), c = (c0, 0, c2): the x translation (z·c0 − x·c2)/√B within 2^-6 of μ·√B's integer."""
    found = []
    for _ in range(200000):
        if len(found) >= want:
            break
        x, z = odd24(rng, 23, 24), odd24(rng, 23, 24)
        if math.gcd(x, z) != 1:
            continue
        mu = Q(2 * rng.randrange(1 << 23, 1 << 24) + 1, 16)          # a midpoint in [2^20, 2^21)
        t = mu * sqrt_q(Q(x * x + z * z))
        nn = round(t)
        if abs(nn - t) > Q(1, 64):
            continue
        c0, c2 = solve2(z, x, nn)
        d, c = [float(x), 0.0, float(z)], [float(c0), 0.0, float(-c2)]
        if is32(c0) and is32(-c2) and fast_wrong(d, c, 1.0, 0.0, 1.0, 12):
            found.append((d, c, 0.0, 1.0))
    return found


def y_search(rng, want):
    """d = (x, 1, z), g = (−x, x² + z², −z): the y translation −(g·c)/√(A·B), g·c the integer nearest −μ·√(A·B)."""
    found = []
    for _ in range(200000):
        if len(found) >= want:
            break
        x, z = odd24(rng, 22, 23), odd24(rng, 22, 23)
        if math.gcd(x, z) != 1:
            continue
        a, b = x * x + 1 + z * z, x * x + z * z
        mu = Q(2 * rng.randrange(1 << 23, 1 << 24) + 1, 1 << 26)      # a midpoint in [2^-2, 2^-1)
        nn = -round(mu * sqrt_q(Q(a * b)))
        c1 = round(Q(nn, b))
        c0, c2 = solve2(x, z, -(nn - b * c1))
        d, c = [float(x), 1.0, float(z)], [float(c0), float(c1), float(c2)]
        if all(is32(v) for v in (c0, c1, c2)) and fast_wrong(d, c, 1.0, 0.0, 1.0, 13):
            found.append((d, c, 0.0, 1.0))
    return found


def z_search(rng, want):
    """d = (x, 1, z), c = (c0, 0, c2), far 1: near cancels −(d·c)/√A's distance from μ."""
    found = []
    for _ in range(200000):
        if len(found) >= want:
            break
        x, z = odd24(rng, 23, 24), odd24(rng, 23, 24)
        if math.gcd(x, z) != 1:
            continue
        sa = sqrt_q(Q(x * x + 1 + z * z))
        mu = Q(2 * rng.randrange(1 << 23, 1 << 24) + 1, 1 << 27)      # a midpoint in [2^-3, 2^-2)
        nn = -round(mu * sa)
        c0, c2 = solve2(x, z, nn)
        if not (is32(c0) and is32(c2)):
            continue
        near = V.r32(float((mu + Q(nn) / sa) / (mu - 1)))
        d, c = [float(x), 1.0, float(z)], [float(c0), 0.0, float(c2)]
        if fast_wrong(d, c, 1.0, near, 1.0, 14):
            found.append((d, c, near, 1.0))
    return found


def depth_search(rng, want):
    """d̂_x/(far − near) within 2^-58 of μ: far the f32 nearest d_x/(μ·√A), near its rest (far − near = d1 + d2, inexact
    in f64), kept where d2 decides the comparison d_x² against μ²·(d1 + d2)²·A (without 2·d1·d2 it would flip)."""
    found = []
    for _ in range(400000):
        if len(found) >= want:
            break
        d = [V.r32(rng.uniform(0.2, 1.0)) for _ in range(3)]
        mu = Q(2 * rng.randrange(1 << 23, 1 << 24) + 1, 1 << 25)      # a midpoint in [0.5, 1)
        dt = Q(d[0]) / (mu * sqrt_q(sum(Q(v) ** 2 for v in d)))
        f = V.r32(float(dt))
        rest = Q(f) - dt
        if rest == 0 or abs(rest) > dt / (1 << 36):
            continue
        n = V.r32(float(rest))
        span = Q(f) - Q(n)
        if n == 0 or span == Q(f - n) or not fast_wrong(d, [0.0, 0.0, 0.0], 1.0, n, f, 2):
            continue
        d1 = Q(f - n)
        d2 = span - d1
        a = sum(Q(v) ** 2 for v in d)
        full = V._sgn(Q(d[0]) ** 2, mu * mu * span * span * a)
        part = V._sgn(Q(d[0]) ** 2, mu * mu * (d1 * d1 + d2 * d2) * a)
        if full != part:
            found.append((d, [0.0, 0.0, 0.0], n, f))
    return found


def einf_pick(rng):
    """(x, z) with RN(x² + z²) above x² + z² (x near 1, z near 2^-20): d = (x, 1, z) and c = (x, 1, z⁺) make g·c =
    −z·ulp(z), below the f64 rounding of g_y, whose sign f64 gives wrong."""
    while True:
        x, z = V.r32(rng.uniform(1.0, 2.0)), V.r32(rng.uniform(2.0 ** -20, 2.0 ** -19))
        if Q(x * x + z * z) > Q(x) ** 2 + Q(z) ** 2:
            return x, z


def hand_rows():
    """validate.py's hand-built directional rows: (d, c, extent, near, far, what)."""
    return V.P25_HAND


def main():
    rng = random.Random(25)
    print(f"P25 up switch: M's primes ≡ 3 mod 4 to an odd power: {odd_part_check()} (any one: no exact tie)")
    for d, ex in switch_search(rng, 3):
        c0 = [0.0, 0.0, 0.0]
        print(f"  d ({', '.join(f'0x{V.bits(x):08x}' for x in d)}): exact switch {ex}")
        print(f"      f64 {hexs(dir64(d, c0, 1.0, 0.0, 1.0))}")
        print(f"      exact {hexs(exact(d, c0, 1.0, 0.0, 1.0))}")
    print("P25 zero-length guard:")
    for d, ex in guard_search(3):
        c0 = [0.0, 0.0, 0.0]
        print(f"  d ({', '.join(f'0x{V.bits(x):08x}' for x in d)}): |d| < 1e-10f32 exactly: {ex}")
        print(f"      f64 {hexs(dir64(d, c0, 1.0, 0.0, 1.0))}")
        print(f"      exact {hexs(exact(d, c0, 1.0, 0.0, 1.0))}")
    print("P25 right.x near a midpoint (d_y = 0):")
    for d, got, ex in midpoint_search(rng, 3):
        print(f"  d ({', '.join(f'0x{V.bits(x):08x}' for x in d)})")
        print(f"      f64 {hexs(got)}")
        print(f"      exact {hexs(ex)}")
    for label, fn in (("x translation", x_search), ("y translation", y_search), ("z translation", z_search),
                      ("d̂_x/(far − near), far − near inexact", depth_search)):
        print(f"P25 the {label} near a midpoint, where the port's fast path narrows wrong without its slack:")
        for d, c, n, f in fn(rng, 2):
            print(f"  d ({', '.join(f'0x{V.bits(x):08x}' for x in d)}), c ({', '.join(f'0x{V.bits(x):08x}' for x in c)}),"
                  f" near 0x{V.bits(n):08x}, far 0x{V.bits(f):08x}")
    x, z = einf_pick(rng)
    print(f"P25 g·c below f64's rounding: x 0x{V.bits(x):08x}, z 0x{V.bits(z):08x}, z⁺ 0x{V.bits(V._next32(z)):08x}")
    print("P25 hand-built rows (f64 against exact):")
    for d, c, e, n, f, what in hand_rows():
        c = [0.0, 0.0, 0.0] if c is None else c
        got, ex = dir64(d, c, e, n, f), exact(d, c, e, n, f)
        diff = [i for i in range(16) if not V.same([got[i]], [ex[i]])]
        print(f"  {what}: f64 differs at {diff}")


if __name__ == "__main__":
    main()
