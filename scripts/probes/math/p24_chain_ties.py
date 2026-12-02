#!/usr/bin/env python3
"""P24 (Part 0c, ADR 0003): mip chains whose per-level f32 rounding gives the wrong byte, for tests/golden/env.tsv.

    python3 -I -B scripts/probes/math/p24_chain_ties.py

Rust's face_mip_chain decodes to f32, box-filters in f32 at each level and encodes each level's f32 values
(validate.py's env_chain models it). The correct chain (env_chain_exact) averages the exactly decoded texels and
encodes each level once. On the recorded faces they agree; a level that lands near a byte boundary separates them:
- **sRGB colour near a threshold.** Seeded random 2×2 and 4×4 faces, kept where a level's exact average lies within
  2^-20 of a threshold (relatively) and Rust's byte differs.
- **Ties.** A level's value exactly on k + ½ where the exact byte rounds half away and Rust's f32 path does not: alpha
  (a weighted byte average) and the sRGB colours of bytes ≤ 10 (the rational branch, where a tie is the byte average's).
- **f16.** (2048 + 1 + 2^-24 + 0)/4 = 512.25 + 2^-26, which Rust's f32 sum loses, so its binary16 is the tie's even
  neighbour; the exact value rounds up.

validate.py's P24_* constants keep what this prints as emitted rows. Stdlib only.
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

D = [float(V._srgb_dec_d(b, 30)) for b in range(256)]
T = [float(V._srgb_thr_d(k, 30)) for k in range(1, 256)]


def near(v):
    """The relative distance from v to the nearest threshold."""
    return min(abs(v - t) / t for t in T)


def colour_search(rng, size, want):
    found = []
    tries = 0
    while len(found) < want and tries < 200000:
        tries += 1
        face = [rng.randrange(256) for _ in range(4 * size * size)]
        level, ls = [[D[face[4 * k]]] for k in range(size * size)], size
        close = False
        while ls > 1:
            nl = []
            half = ls // 2
            for y in range(half):
                for x in range(half):
                    nl.append([(level[2 * y * ls + 2 * x][0] + level[2 * y * ls + 2 * x + 1][0]
                                + level[(2 * y + 1) * ls + 2 * x][0] + level[(2 * y + 1) * ls + 2 * x + 1][0]) / 4])
            level, ls = nl, half
            if any(near(v[0]) < 2.0 ** -20 for v in level):
                close = True
        if close and V.env_chain(0, face, size) != V.env_chain_exact(0, face, size):
            found.append(face)
    return found, tries


def tie_search(rng, which, want):
    found = []
    for _ in range(200000):
        if len(found) == want:
            break
        if which == "alpha":
            bytes4 = [rng.randrange(256) for _ in range(4)]
            face = sum(([0, 0, 0, b] for b in bytes4), [])
        else:
            bytes4 = [rng.randrange(11) for _ in range(4)]
            face = sum(([b, b, b, 255] for b in bytes4), [])
        if sum(bytes4) % 4 != 2:
            continue
        if V.env_chain(0, face, 2) != V.env_chain_exact(0, face, 2):
            found.append(face)
    return found


def main():
    rng = random.Random(24)
    for size in (2, 4):
        found, tries = colour_search(rng, size, 2)
        print(f"P24 sRGB colour near a threshold, {size}×{size}: {len(found)} in {tries} faces")
        for f in found:
            print(f"  {f}")
            print(f"    rust {V.env_chain(0, f, size)}  exact {V.env_chain_exact(0, f, size)}")
    for which in ("alpha", "colour ≤ 10"):
        found = tie_search(rng, which, 1)
        print(f"P24 {which} on k + ½ (2×2): {len(found)}")
        for f in found:
            print(f"  {f}")
            print(f"    rust {V.env_chain(0, f, 2)}  exact {V.env_chain_exact(0, f, 2)}")
    h = []
    for v in (0x6800, 0x3C00, 0x0001, 0x0000):
        h += [v & 0xFF, v >> 8] * 4
    print(f"P24 f16 (2048 + 1 + 2^-24 + 0)/4: rust {V.env_chain(1, h, 2)}  exact {V.env_chain_exact(1, h, 2)}")


if __name__ == "__main__":
    main()
