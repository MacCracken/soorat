#!/usr/bin/env python3
"""P26 (Part 0c, ADR 0003): cascade splits that the f64 evaluation narrows wrong, for tests/golden/shadow.tsv.

    python3 -I -B scripts/probes/math/p26_splits.py

once is Rust's formula in f64 from the f32 inputs with a correctly rounded pow, rounded once (the port before Part
0c); exact is validate.py's splits_exact. A split is λ·near·R + (1 − λ)·U, R = (far/near)^(i/n) and U = near + (far −
near)·i/n. f64 decides an exact tie right (a midpoint is an f64, and the roundings stay below half its ulp), so its
failures are near-ties: a midpoint plus a share too small for f64 to keep.
- **Recorded (81 rows).** near 0.001 and far 3·10^38: (1 − λ)·far·i/n is a midpoint, near's share lies 2^-138 above
  it, and f64 rounds the tie to even.
- **λ = 2^-149, U a midpoint.** With n = 2, U = (near + far)/2 is an f32 midpoint when near + far has its last bit one
  place below f32's ulp; the split is U − λ·(U − near·R), just below it (near·R ≤ U by the AM–GM inequality), and f64
  rounds the tie to even. far/near not a square makes R irrational (the exact comparator raises both sides to the
  q-th power); far/near = (1 + 2^-11)² makes it rational (the comparator's exact branch for a rational R).
- **Ties.** near 3, far 24, n 3: R = 2 at i = 1 and the split 10 − 4λ, an f32 midpoint for λ = 0.5 − (2k + 1)·2^-23:
  f64 gets these right; the port's comparator must return the tie.
- **Long and extreme rows.** far/near = 2^100 with n = 100 (R = 2^i, rational at every i); n = 97 and 300 (q prime
  or large); near 2^-149 with far at f32's largest; λ = 2^-149 and −0; far = near.

validate.py's P26_* constants keep these as emitted rows. Stdlib only.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.argv = [sys.argv[0], ROOT]
sys.path.insert(0, os.path.join(ROOT, "scripts", "oracle"))
import validate as V  # noqa: E402

Q = V._Q
TINY = V.from_bits(1)


def once(n, f, c, lam):
    return [V.r32(v) for v in V.splits_ref(n, f, c, lam, V.ident, lambda x, y, k: V.cr_pow(x, y))]


def rust(n, f, c, lam):
    return V.splits_ref(n, f, c, lam, V.r32, lambda x, y, k: V.r32(math.pow(x, y)) if not math.isinf(x) else math.inf)


def wrong(a, b):
    return [i for i, (x, y) in enumerate(zip(a, b)) if not V.same([x], [y])]


def show(label, args):
    ex = V.splits_exact(*args)
    print(f"  {label}: near 0x{V.bits(args[0]):08x}, far 0x{V.bits(args[1]):08x}, count {args[2]}, "
          f"lambda 0x{V.bits(args[3]):08x}: f64 wrong at {wrong(once(*args), ex)}, Rust at {len(wrong(rust(*args), ex))}"
          f" of {len(ex)}")


def recorded():
    path = os.path.join(ROOT, "tests", "golden", "shadow.tsv")
    n_rows = bad = 0
    for line in open(path, encoding="utf-8"):
        p = line.rstrip("\n").split("\t")
        if line.startswith("#") or p[0] != "compute_practical_splits" or p[4].startswith(V.EMITTED):
            continue
        rd = V.Rd(p[2])
        args = (rd.g(), rd.g(), rd.i(), rd.g())
        n_rows += 1
        bad += bool(wrong(once(*args), V.splits_exact(*args)))
    return n_rows, bad


def lambda_tiny(square):
    """(near, far) with n = 2 and U = (near + far)/2 an f32 midpoint whose even neighbour lies above it, so that f64
    (rounding U − 2^-149·(U − near·R) to U, then the tie to even) rounds up where the exact split rounds down."""
    if square:
        cands = [(0.75 * k, 0.75 * k * (1 + 2.0 ** -11) ** 2) for k in (1, 1.25, 1.5, 1.75)]
    else:
        cands = [(1.0, 1.0 + odd * 2.0 ** -23) for odd in range(1, 400, 2)]
    for n, f in cands:
        if V.r32(n) != n or V.r32(f) != f:
            continue
        args = (n, f, 2, TINY)
        ex = V.splits_exact(*args)
        if wrong(once(*args), ex):
            return args
    return None


def main():
    n_rows, bad = recorded()
    print(f"P26 recorded rows: f64 wrong on {bad} of {n_rows}")
    print("P26 λ = 2^-149, U = (near + far)/2 a midpoint:")
    for square in (False, True):
        args = lambda_tiny(square)
        if args is None:
            print(f"  {'rational' if square else 'irrational'} R: none found")
        else:
            show("rational R" if square else "irrational R", args)
    print("P26 ties (near 3, far 24, count 3, λ = 0.5 − (2k + 1)·2^-23):")
    for k in (0, 1):
        args = (3.0, 24.0, 3, 0.5 - (2 * k + 1) * 2.0 ** -23)
        ex = V.splits_exact(*args)
        mid = Q(ex[1]) != 10 - 4 * Q(args[3])
        show(f"k {k} (split 1 exactly 10 − 4λ, a midpoint: {mid})", args)
    print("P26 long and extreme rows:")
    for label, args in (("far/near 2^100, n 100", (1.0, 2.0 ** 100, 100, 0.75)),
                        ("n 97", (1.0, 3.0, 97, 0.3)), ("n 300", (0.5, 1e6, 300, 0.9)),
                        ("near 2^-149, far max, n 8", (TINY, V.from_bits(0x7F7FFFFF), 8, 0.5)),
                        ("near 2^-149, far max, λ 1", (TINY, V.from_bits(0x7F7FFFFF), 3, 1.0)),
                        ("λ 2^-149", (0.1, 100.0, 4, TINY)), ("λ −0", (0.1, 100.0, 4, -0.0)),
                        ("far = near", (5.0, 5.0, 4, 0.5))):
        show(label, tuple(V.r32(x) if isinstance(x, float) else x for x in args))


if __name__ == "__main__":
    main()
