#!/usr/bin/env python3
"""P30 (Part 0c, ADR 0003): acoustic ray paths and pressure slices that the f64 evaluation gets wrong, for
tests/golden/acoustic_render.tsv.

    python3 -I -B scripts/probes/math/p30_acoustic.py

once is the port before Part 0c (validate.py's ray_lines and pressure_slice_ref with f32 False: the band average in
f64 rounded to f32, then Rust's f32 lerp; the slice's t narrowed before the heat map); rust is Rust's f32 sequence;
exact is ray_exact and pressure_slice_exact. The rows carry f32 inputs (goonj 1.4's), so a near-tie needs an f32 far
below its neighbours:
- **A ray colour.** a + (b − a)·(1 − e) with e = Σ energies / 8. Energies (4 − 3·2^-22, 2^-60, 0, …) give
  t = m − 2^-63 for m = ½ + 3·2^-25, an f32 midpoint: f64's sum drops the 2^-60, lands on the tie and rounds it to
  even (up), where the exact value rounds down. The tie itself, m + 2^-63, and the clamp's ends (S = 8 and 0 exactly,
  and 2^-60 either side) go with it.
- **A slice's colour.** f32 values can't put a channel within f64's reach of a midpoint (v/(max − min) would need a
  25-bit significand), so the slice rows test the band edges exactly, signed zeros and non-finite values.

validate.py's acoustic_render_extra holds the rows. Stdlib only.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.argv = [sys.argv[0], ROOT]
sys.path.insert(0, os.path.join(ROOT, "scripts", "oracle"))
import validate as V  # noqa: E402


def wrong(a, b):
    return [i for i, (x, y) in enumerate(zip(a, b)) if not V.same([x], [y])] if len(a) == len(b) else ["length"]


def main():
    for fn, ins, _, note in V.acoustic_render_extra():
        rd = V.Rd(ins)
        if fn == "ray_paths_to_lines":
            src = rd.gs()
            paths = [[(rd.gs(), rd.gs()) for _ in range(rd.i())] for _ in range(rd.i())]
            ca, cb = rd.gs(), rd.gs()
            ex = V.ray_exact(src, paths, ca, cb)
            once, rust = V.ray_lines(src, paths, ca, cb, False), V.ray_lines(src, paths, ca, cb, True)
        else:
            a = ([rd.i(), rd.i(), rd.i()], rd.gs(), rd.gs(), rd.g(), rd.i(), rd.i(), rd.g())
            ex = V.flat(V.pressure_slice_exact(*a)[0])
            once, rust = V.flat(V.pressure_slice_ref(*a, False)[0]), V.flat(V.pressure_slice_ref(*a, True)[0])
        print(f"P30 {fn} ({note[len(V.EMITTED) + 11:][:60]}…): f64-once wrong at {len(wrong(once, ex))}, "
              f"Rust at {len(wrong(rust, ex))} of {len(ex)}")


if __name__ == "__main__":
    main()
