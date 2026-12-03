#!/usr/bin/env python3
"""Class G's post-chain scenes (ADR 0003 #7, decided at M8: uniform regions): the f16 values a conforming device may
write for each scene of tests/gpu_post.cyr, derived, never measured. Writes tests/post_cases.cyr.

    python3 -I -B scripts/oracle/gen_post.py .           # write tests/post_cases.cyr
    python3 -I -B scripts/oracle/gen_post.py . --check   # exit 1 if it is stale or a self-check fails

**The scenes.** Every input is a 32 × 32 Rgba16Float checkerboard of two regions split at column 16 and row 16: region
1 (the top-left and bottom-right quarters) holds the colour C1 and region 2 (the other two) C2, f16-exact. A full-screen
pass samples its input at the interpolated texture coordinate of each pixel's centre, linearly filtered. Only pixels
whose every sample, and each sample's filter neighbour (±1 texel), lies on texels of one region that the pass before
decided are checked:
- a pass that samples once (tone mapping, the threshold): columns and rows 0–14 and 17–31;
- the horizontal blur (taps ±4 columns) of the threshold's target: columns 0–9 and 22–31, rows 0–13 and 18–31;
- the vertical blur (taps ±4 rows) of the horizontal blur's target: columns 0–8 and 23–31, rows 0–8 and 23–31.
There every sample filters texels of one value, or of values within one derived interval (a target written by an
earlier pass), which the one stated assumption covers: a filtered value lies within 2^-20 of the exact interpolation
(ADR 0003 #7, M7's extension: texture filtering as interpolation). The split in both directions makes the blurs'
directions show: a vertical first blur would cross row 16 where the horizontal one keeps to its row.
- **Tone mapping** (`postprocess.wgsl`, `fs_no_bloom`): color · exposure, then Reinhard color / (color + 1) or ACES
  clamp((x(2.51x + 0.03)) / (x(2.43x + 0.59) + 0.14), 0, 1), alpha the literal 1.
- **The composite** (`fs_main`): color + bloom · intensity first, the bloom texture uniform.
- **Bloom** (`bloom.wgsl`): the threshold's luminance dot(c, (0.2126, 0.7152, 0.0722)) and soft knee
  clamp((lum − t + s) / (2s + 1e-7), 0, 1), bright = c · contribution; each blur Σ of the nine taps times WEIGHTS
  (0.227027 and twice each of 0.1945946, 0.1216216, 0.054054, 0.016216), whose sum is 0.9999994: the blur's weights
  are seen only through it (the decision). Each target is Rgba16Float, so each pass's output is stored to either
  neighbouring f16 before the next pass samples it.

**SSAO's flat plane** (`ssao.wgsl`; ADR 0003 #7's M8 decision: the one decidable scene). A 16 × 16 depth buffer
cleared to ½ and a normal texture of (½, ½, 1, 1), both sampled nearest (exact: depth ½, normal (0, 0, 1)), projection
and inverse projection the identity. A pixel's position is (x, y, ½) to a few ulps (`view.xyz / view.w`, w exactly 1).
Each sample's offset is (cos a·r, sin a·r, h·radius) with h = fract(…) ≥ 0, oriented by sign(dot(offset, normal)) =
sign(h·radius): the sample lies at or in front of the plane, and its depth, read from the uniform buffer, is ½ to a few
ulps; so `sample_z >= sample_pos.z + bias` fails by the bias (0.025) at least, whatever `hash` returns (its `sin` past
±π is unbounded by WGSL; a NaN or ∞ makes every comparison false too). The occlusion stays exactly 0, and the output is
1.0 − (0 / count) · intensity: WGSL's 0 / count may be a signed subnormal, so the stored f16 is 1 or a neighbour.

**Particles** (`gpu_particles.wgsl`'s `cs_update`, M8 part c): each step of each live particle (life above 0, decided
at every step by the inputs' choice) takes `v.y += gravity·dt`, k = 1 for dt ≤ 0, 0 for damping ≤ 0, else
pow(damping, dt·60) (inherited from exp2(y·log2(x))), `v *= (k, k, k, 1)`, `p.xyz += v.xyz·dt` and `life -= dt`; a dead
particle is untouched. The intervals carry from step to step (a device's step-k result is some f32 in its range).
Rust's `particle_damping_is_frame_rate_independent` is three single steps (`gpk_damping`); the scene (`gpk_scene`) six
particles over five steps of `simulate(1/60)`'s defaults (gravity −9.81, damping 0.98): one dies in step 3, two start
dead. The exact values (real arithmetic, pow in 60-digit decimal) must lie in the ranges. WGSL bounds `log2` near 1
only absolutely (2^-21), so k = pow(0.98, ~1) is uncertain by a few ulps a step, which five steps carry through the
velocities into the positions: the ranges reach about 125 f32 ulps (the self-check refuses past 256), still far inside
what a wrong formula would move.

**The rules** are gen_lit.py's (its docstring): WGSL's accuracy table (correctly rounded ops to either neighbouring f32,
`/` 2.5 ULP, literals either neighbour, reassociation bounded), the stores to either neighbouring f16, no blending (the
pipelines write their colour). Each scene also carries its exact value (real arithmetic, the literals exact), which its
range must hold. Stdlib only; gen_lit.py's interval kit is imported from beside this file.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen_lit import (I, Q, DELTA, rnd, widen, lit, chain, add_all, sub, div, clamp, f16_down, f16_up, f16_bits,  # noqa
                     ulp16, _mul, pow_, f32_down, f32_up, bits32, ulp32)
import struct
from decimal import Decimal, getcontext

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else ".")
CHECK = "--check" in sys.argv
OUT = os.path.join(ROOT, "tests", "post_cases.cyr")

# The scenes' inputs: region colours (f16-exact, alpha 1), the bloom texture's colour, and the uniforms.
C1 = [Q(2), Q(1, 2), Q(1, 4)]
C2 = [Q(3, 4), Q(3), Q(3, 2)]
BLOOM = [Q(1, 2), Q(1), Q(2)]
EXPOSURE = Q(3, 2)                    # the Reinhard and composite scenes
ACES_EXPOSURE = Q(1)
INTENSITY = Q(1, 4)                   # the composite's bloom intensity
THRESHOLD, SOFT = Q(1), Q(1, 2)
SSAO_COUNT, SSAO_INTENSITY = 16, Q(1)          # SSAO's flat plane: the default sample count, intensity 1
WEIGHTS = ["0.227027", "0.1945946", "0.1216216", "0.054054", "0.016216"]


def sampled(c):
    """A filtered sample of a region holding the values c (points or intervals): within 2^-20 of them."""
    out = []
    for x in c:
        x = x if isinstance(x, I) else I(x)
        out.append(widen(x, DELTA * x.mag()))
    return out


def stored(c):
    """The f16 values a store of the f32 interval c may write: (lo, hi) as exact rationals."""
    return (f16_down(c.lo), f16_up(c.hi))


def as_interval(r):
    return I(r[0], r[1])


def tone(color, exposure, aces):
    """postprocess.wgsl's exposure and tone map of the colour intervals."""
    e = I(exposure)
    x = [rnd(_mul(c, e)) for c in color]
    if aces:
        a, b, cc, d, ee = (lit(Q(v)) for v in ("2.51", "0.03", "2.43", "0.59", "0.14"))
        out = []
        for v in x:
            num = chain([v, add_all([rnd(_mul(a, v)), b])])
            den = add_all([chain([v, add_all([rnd(_mul(cc, v)), d])]), ee])
            out.append(clamp(div(num, den), 0, 1))
        return out
    return [div(v, add_all([v, I(1)])) for v in x]


def threshold(color):
    """bloom.wgsl's fs_threshold: bright = color · contribution."""
    lw = [lit(Q(v)) for v in ("0.2126", "0.7152", "0.0722")]
    lum = add_all([rnd(_mul(color[k], lw[k])) for k in range(3)])
    t, s = I(THRESHOLD), I(SOFT)
    num = add_all([lum, I(-t.hi, -t.lo), s])
    den = add_all([rnd(_mul(I(2), s)), lit(Q("1e-7"))])
    contrib = clamp(div(num, den), 0, 1)
    return [rnd(_mul(c, contrib)) for c in color], contrib


def blur(color):
    """A blur of a region whose every texel lies in color (intervals): Σ of the nine weighted taps."""
    w = [lit(Q(v)) for v in WEIGHTS]
    taps = sampled(color)
    out = []
    for c in taps:
        terms = [rnd(_mul(c, w[0]))] + [rnd(_mul(c, w[i])) for i in range(1, 5) for _ in (0, 1)]
        out.append(add_all(terms))
    return out


def exact_tone(c, exposure, aces, bloom=None, k=0):
    x = [(c[i] + (bloom[i] * k if bloom else 0)) * exposure for i in range(3)]
    if aces:
        a, b, cc, d, e = Q("2.51"), Q("0.03"), Q("2.43"), Q("0.59"), Q("0.14")
        return [min(max(v * (a * v + b) / (v * (cc * v + d) + e), Q(0)), Q(1)) for v in x]
    return [v / (v + 1) for v in x]


def exact_bloom(c):
    lum = Q("0.2126") * c[0] + Q("0.7152") * c[1] + Q("0.0722") * c[2]
    contrib = min(max((lum - THRESHOLD + SOFT) / (2 * SOFT + Q("1e-7")), Q(0)), Q(1))
    bright = [v * contrib for v in c]
    wsum = Q(WEIGHTS[0]) + 2 * sum(Q(v) for v in WEIGHTS[1:])
    temp = [v * wsum for v in bright]
    return bright, temp, [v * wsum for v in temp]


def scenes():
    """Each scene's per-region f16 ranges (r, g, b, a) and exact values; problems if one misses its exact value."""
    out, problems = {}, []
    one = (Q(1), Q(1))

    def put(name, region, ranges, exact):
        for ch in range(3):
            lo, hi = ranges[ch]
            if not lo <= exact[ch] <= hi:
                problems.append(f"{name} region {region} channel {ch}: exact {float(exact[ch])} outside "
                                f"[{float(lo)}, {float(hi)}]")
            if (hi - lo) / ulp16(hi) > 6:
                problems.append(f"{name} region {region} channel {ch}: {float((hi - lo) / ulp16(hi))} f16 ULPs, too wide")
        out[(name, region)] = (ranges[:3] + [one], exact)

    for region, c in ((1, C1), (2, C2)):
        put("reinhard", region, [stored(v) for v in tone(sampled(c), EXPOSURE, False)], exact_tone(c, EXPOSURE, False))
        put("aces", region, [stored(v) for v in tone(sampled(c), ACES_EXPOSURE, True)], exact_tone(c, ACES_EXPOSURE, True))
        comp = [add_all([s, rnd(_mul(b, I(INTENSITY)))]) for s, b in zip(sampled(c), sampled(BLOOM))]
        put("composite", region, [stored(v) for v in tone(comp, EXPOSURE, False)],
            exact_tone(c, EXPOSURE, False, BLOOM, INTENSITY))
        bright, _ = threshold(sampled(c))
        b_st = [stored(v) for v in bright]
        t_st = [stored(v) for v in blur([as_interval(r) for r in b_st])]
        o_st = [stored(v) for v in blur([as_interval(r) for r in t_st])]
        eb, et, eo = exact_bloom(c)
        put("bright", region, b_st, eb)
        put("temp", region, t_st, et)
        put("output", region, o_st, eo)
    # SSAO's flat plane: occlusion an exact 0, then 1 − (0 / count) · intensity.
    occ = rnd(_mul(div(I(0), I(SSAO_COUNT)), I(SSAO_INTENSITY)))
    v = stored(sub(I(1), occ))
    put("ssao", 1, [v, v, v], [Q(1), Q(1), Q(1)])
    put("ssao", 2, [v, v, v], [Q(1), Q(1), Q(1)])
    return out, problems


NAMES = ["reinhard", "aces", "composite", "bright", "temp", "output", "ssao"]


# ── particles ────────────────────────────────────────────────────────────────────────

def f32q(x):
    """The f32 nearest the float x, as an exact rational."""
    return Q(struct.unpack("<f", struct.pack("<f", x))[0])


DT60 = f32q(1.0 / 60.0)                # Rust's `1.0 / 60.0`: 1/60 rounded once (SimParams' default)
GRAVITY, DAMPING = f32q(-9.81), f32q(0.98)


def _dpow(b, e):
    """b^e for rationals b > 0, e, in 60-digit decimal, as a rational."""
    getcontext().prec = 60
    db = Decimal(b.numerator) / Decimal(b.denominator)
    de = Decimal(e.numerator) / Decimal(e.denominator)
    return Q((de * db.ln()).exp())


def step(p, dt, g, damping):
    """One cs_update of particle p (pos, vel, col: lists of four intervals); a dead one is returned as it is."""
    pos, vel, col = p
    life = pos[3]
    if life.hi <= 0:
        return p
    assert life.lo > 0, f"a life straddles 0: {life}"
    vy = add_all([vel[1], rnd(_mul(I(g), I(dt)))])
    if dt <= 0:
        k = I(1)
    elif damping <= 0:
        k = I(0)
    else:
        k = pow_(I(damping), rnd(_mul(I(dt), I(60))))
    v = [rnd(_mul(vel[0], k)), rnd(_mul(vy, k)), rnd(_mul(vel[2], k)), vel[3]]
    newpos = [add_all([pos[i], rnd(_mul(v[i], I(dt)))]) for i in range(3)] + [add_all([life, I(-dt)])]
    return (newpos, v, col)


def step_exact(p, dt, g, damping):
    pos, vel, col = p
    if pos[3] <= 0:
        return p
    vy = vel[1] + g * dt
    k = Q(1) if dt <= 0 else (Q(0) if damping <= 0 else _dpow(damping, dt * 60))
    v = [vel[0] * k, vy * k, vel[2] * k, vel[3]]
    return ([pos[i] + v[i] * dt for i in range(3)] + [pos[3] - dt], v, col)


def particle(pos, vel, col):
    return [f32q(x) for x in pos], [f32q(x) for x in vel], [f32q(x) for x in col]


DAMP_CASES = [(1.0 / 60.0, 0.5), (1.0 / 30.0, 0.25), (0.0, 1.0)]          # Rust's (dt, expected factor)
SCENE = [particle((0, 0, 0, 10), (1, 2, -0.5, 0.1), (0.25, 0.5, 0.75, 1)),
         particle((1.5, -2, 3, 0.04), (-0.5, 4, 1, 0.5), (1, 0, 0, 1)),
         particle((5, 5, 5, 0), (1, 1, 1, 0.2), (0, 1, 0, 1)),
         particle((-1, -1, -1, -1), (2, 2, 2, 0.3), (0, 0, 1, 1)),
         particle((10, 20, 30, 1), (0, 0, 0, 1), (1, 1, 1, 0.5)),
         particle((0.125, -0.25, 0.5, 2), (-3, 0.5, 7, 0.25), (0.5, 0.5, 0.5, 0.5))]
STEPS = 5


def f32_range(iv):
    """An interval of f32 values as (lo bits, hi bits)."""
    return (f32_down(iv.lo), f32_up(iv.hi))


def particles():
    """Rust's damping cases and the scene: their f32 ranges, and problems if an exact value lies outside."""
    problems = []
    damp = []
    for dt_f, factor in DAMP_CASES:
        dt = f32q(dt_f)
        p = ([I(0), I(0), I(0), I(10)], [I(1), I(0), I(0), I(f32q(0.1))], [I(1)] * 4)
        r = step(p, dt, Q(0), Q(1, 2))
        ex = step_exact(([Q(0), Q(0), Q(0), Q(10)], [Q(1), Q(0), Q(0), f32q(0.1)], [Q(1)] * 4), dt, Q(0), Q(1, 2))
        lo, hi = f32_range(r[0][0])
        if not lo <= ex[0][0] <= hi:
            problems.append(f"damping dt {dt_f}: exact x {float(ex[0][0])} outside [{float(lo)}, {float(hi)}]")
        damp.append((dt, lo, hi, ex[0][0]))
    state = [([I(x) for x in pos], [I(x) for x in vel], [I(x) for x in col]) for pos, vel, col in SCENE]
    exact = [(list(pos), list(vel), list(col)) for pos, vel, col in SCENE]
    for _ in range(STEPS):
        state = [step(p, DT60, GRAVITY, DAMPING) for p in state]
        exact = [step_exact(p, DT60, GRAVITY, DAMPING) for p in exact]
    ranges = []
    for k, (p, e) in enumerate(zip(state, exact)):
        vals = p[0] + p[1] + p[2]
        evals = e[0] + e[1] + e[2]
        for i, (iv, ev) in enumerate(zip(vals, evals)):
            lo, hi = f32_range(iv)
            if not lo <= ev <= hi:
                problems.append(f"particle {k} value {i}: exact {float(ev)} outside [{float(lo)}, {float(hi)}]")
            if hi > lo and (hi - lo) / ulp32(max(abs(lo), abs(hi))) > 256:
                problems.append(f"particle {k} value {i}: {float((hi - lo) / ulp32(hi))} f32 ULPs, too wide")
            ranges.append((lo, hi))
    return damp, ranges, problems


def f32b(q):
    return bits32(float(q))


def render(out):
    lines = ["# post_cases.cyr — generated by scripts/oracle/gen_post.py; do not edit (regenerate: python3 -I -B",
             "# scripts/oracle/gen_post.py .). The post-chain scenes of tests/gpu_post.cyr: their inputs (f16 bits) and the f16",
             "# values (bits, inclusive) each channel may hold in each region, derived from WGSL's and Vulkan's rules (see the",
             "# script's docstring).",
             "",
             "# The scenes' inputs into out, 16 words: C1 (r, g, b, a), C2, the bloom colour (f16 bits each); then exposure,",
             "# the ACES exposure, the bloom intensity, the threshold and the soft threshold (f32 bits).",
             "fn gpo_inputs(out) {"]
    vals = ([f16_bits(v) for v in C1] + [0x3C00] + [f16_bits(v) for v in C2] + [0x3C00]
            + [f16_bits(v) for v in BLOOM] + [0x3C00])
    import struct
    f32b = lambda q: struct.unpack("<I", struct.pack("<f", float(q)))[0]
    for i, v in enumerate(vals):
        lines.append(f"    store64(out + {i * 8}, 0x{v:04X});")
    for i, q in enumerate((EXPOSURE, ACES_EXPOSURE, INTENSITY, THRESHOLD, SOFT)):
        lines.append(f"    store64(out + {(12 + i) * 8}, 0x{f32b(q):08X});")
    lines += ["    return out;", "}", "",
              "# Scene s (0 reinhard, 1 aces, 2 composite, 3 bloom's bright target, 4 its blur temp, 5 its output, 6 SSAO's flat",
              "# plane, the same in both regions) in region r (1 or 2) into out, 8 words: the f16 range (lo, hi) of r, g, b, a.",
              "fn gpo_range(s, r, out) {"]
    for si, name in enumerate(NAMES):
        for region in (1, 2):
            ranges, exact = out[(name, region)]
            lines.append(f"    if (s == {si} && r == {region}) {{")
            lines.append(f"        # {name}, region {region}: exact " + ", ".join(f"{float(e):.7g}" for e in exact))
            for ch, (lo, hi) in enumerate(ranges):
                lines.append(f"        store64(out + {ch * 16}, 0x{f16_bits(lo):04X});")
                lines.append(f"        store64(out + {ch * 16 + 8}, 0x{f16_bits(hi):04X});")
            lines += ["        return out;", "    }"]
    lines += ["    return 0;", "}", ""]
    return "\n".join(lines)


def render_particles(damp, ranges):
    lines = ["# Rust's damping case k (0: dt 1/60, 1: dt 1/30, 2: dt 0) into out, 3 words: dt (f32 bits) and the f32 range",
             "# (lo, hi bits, signed f32) of the particle's x after one step.",
             "fn gpk_damping(k, out) {"]
    for k, (dt, lo, hi, ex) in enumerate(damp):
        lines.append(f"    if (k == {k}) {{")
        lines.append(f"        # exact x {float(ex):.9g}")
        lines.append(f"        store64(out, 0x{f32b(dt):08X});")
        lines.append(f"        store64(out + 8, 0x{f32b(lo):08X});")
        lines.append(f"        store64(out + 16, 0x{f32b(hi):08X});")
        lines += ["        return out;", "    }"]
    lines += ["    return 0;", "}", "",
              f"# The scene's {len(SCENE)} particles (SrGpuParticle, 48 bytes each) into out.",
              "fn gpk_scene_input(out) {"]
    for k, (pos, vel, col) in enumerate(SCENE):
        for i, v in enumerate(pos + vel + col):
            lines.append(f"    store32(out + {k * 48 + i * 4}, 0x{f32b(v):08X});")
    lines += ["    return out;", "}", "",
              f"# The scene's f32 ranges after {STEPS} steps of simulate(1/60) into out: for each particle and each of its 12",
              "# values (position, life, velocity, size, colour), lo then hi (signed f32 bits), 2 words.",
              "fn gpk_scene_ranges(out) {"]
    for i, (lo, hi) in enumerate(ranges):
        lines.append(f"    store64(out + {i * 16}, 0x{f32b(lo):08X});")
        lines.append(f"    store64(out + {i * 16 + 8}, 0x{f32b(hi):08X});")
    lines += ["    return out;", "}", ""]
    return "\n".join(lines)


def main():
    out, problems = scenes()
    damp, pranges, pproblems = particles()
    problems += pproblems
    for p in problems:
        print("gen_post:", p)
    if problems:
        return 1
    text = render(out) + "\n" + render_particles(damp, pranges)
    if CHECK:
        with open(OUT, encoding="utf-8") as f:
            if f.read() != text:
                print(f"gen_post: {os.path.relpath(OUT, ROOT)} is stale (run without --check)")
                return 1
        print(f"gen_post: ok ({len(NAMES)} scenes in two regions, every exact value inside its accepted range)")
        return 0
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"gen_post: wrote {os.path.relpath(OUT, ROOT)}")
    for dt, lo, hi, ex in damp:
        print(f"  damping dt {float(dt):.6g}: x in [{float(lo):.9g}, {float(hi):.9g}] ∋ {float(ex):.9g}")
    print(f"  scene: {len(pranges)} values, widest {max(float((h - l) / ulp32(max(abs(l), abs(h)))) for l, h in pranges):.1f} ulps")
    for (name, region), (ranges, exact) in out.items():
        print(f"  {name} {region}:", "  ".join(f"[{float(lo):.6g}, {float(hi):.6g}]∋{float(e):.6g}"
                                               for (lo, hi), e in zip(ranges, exact + [1])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
