#!/usr/bin/env python3
"""P20 (Part 0c, ADR 0003): normalizations whose f64 evaluation narrows to the wrong f32, for tests/golden/viz.tsv.

    python3 -I -B scripts/probes/math/p20_viz_ties.py

`unit_t` is (v − min) / (max − min) in f64, narrowed to f32 (Rust's formula, and the port's before Part 0c). The f64
quotient is a rounding of the exact one, so narrowing it rounds twice. Where the f64 quotient lands exactly on an f32
midpoint m and the exact quotient does not, ties-to-even picks a neighbour regardless of the side the exact value is on.
`signed_t` (v / s) and `magnitude_t` (|v| / s) do the same with one f64 rounding.

The search builds such inputs directly:
- it takes an f32 midpoint m, normal (m in [2^-10, 1)) or subnormal (m < 2^-149·2^8);
- it takes a range or scale with a full 53-bit significand (min and max in [−100, 100], or s in [1, 1000));
- v is the f64 nearest min + m·(max − min), or m·s.
It keeps the inputs where the f64 evaluation's f32 differs from the exact quotient's (validate.py's unit_t_exact and
signed_t_exact). The seed is fixed, so the output is reproducible. validate.py's P20_VIZ_TIES keeps all 20 as emitted
rows. Stdlib only.
"""
import os
import random
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.argv = [sys.argv[0], ROOT]
sys.path.insert(0, os.path.join(ROOT, "scripts", "oracle"))
import validate as V  # noqa: E402

Q = V._Q


def f64_bits(x):
    return struct.unpack("<Q", struct.pack("<d", x))[0]


def full53(rng, lo, hi):
    """A random f64 in [lo, hi) whose significand's low bit is set (53 significant bits)."""
    x = rng.uniform(lo, hi)
    return struct.unpack("<d", struct.pack("<Q", f64_bits(x) | 1))[0]


def midpoint(rng, sub):
    """A random f32 midpoint: between two subnormals (sub) or two normals in [2^-10, 1)."""
    b = rng.randrange(0, 256) if sub else rng.randrange(0x3A800000, 0x3F7FFFFF)
    return (Q(V.from_bits(b)) + Q(V.from_bits(b + 1))) / 2


def f64_path(fn, v, mn, mx):
    """Rust's f64 evaluation (validate.py's model of it), narrowed and clamped."""
    return V.unit_t_ref(v, mn, mx) if fn == "unit_t" else V.signed_t_ref(v, mn, mx, fn == "magnitude_t")


def exact(fn, v, mn, mx):
    return V.unit_t_exact(v, mn, mx) if fn == "unit_t" else V.signed_t_exact(v, mn, mx, fn == "magnitude_t")


def search(rng, fn, sub, want, tries=400000):
    found = []
    for _ in range(tries):
        m = midpoint(rng, sub)
        if fn == "unit_t":
            a, b = full53(rng, -100.0, 100.0), full53(rng, -100.0, 100.0)
            mn, mx = min(a, b), max(a, b)
            v = float(Q(mn) + m * (Q(mx) - Q(mn)))
        else:
            s = full53(rng, 1.0, 1000.0)
            mn, mx = -s / 2, s
            v = float(m * Q(s))
            if fn == "magnitude_t" or rng.random() < 0.5:
                v = -v
        if V.bits(exact(fn, v, mn, mx)) != V.bits(f64_path(fn, v, mn, mx)):
            found.append((v, mn, mx))
            if len(found) == want:
                break
    return found


def main():
    rng = random.Random(20)
    for fn in ("unit_t", "signed_t", "magnitude_t"):
        for sub in (False, True):
            if fn == "unit_t" and sub:                    # a subnormal t needs v within 2^-149·(max − min) of min
                continue
            hits = search(rng, fn, sub, 4)
            kind = "subnormal" if sub else "normal"
            print(f"P20 {fn} ({kind} midpoints): {len(hits)} found")
            for v, mn, mx in hits:
                print(f"  ({fn!r}, 0x{f64_bits(v):016x}, 0x{f64_bits(mn):016x}, 0x{f64_bits(mx):016x}),  "
                      f"exact {V.bits(exact(fn, v, mn, mx)):08x}, f64 {V.bits(f64_path(fn, v, mn, mx)):08x}")


if __name__ == "__main__":
    main()
