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

**Colour grading** (`postprocess.wgsl`'s `graded`; soorat 2.2.0, ADR 0002 #91): the Reinhard scene once more with one
number of the grading set at a time, with a turn of more than a whole one backwards, with steps that cut off, and with
five set at once; the ranges follow the shader's steps, and which channel is the largest and on which side of a bound a
value lies must be decided by the intervals (the generator refuses a scene where it is not). The five at once also into
an sRGB target, where the shader encodes, grades and decodes, and the store encodes again, to within 0.6 of the exact byte
(gen_grid.py's rule). The vignette on a 32 × 16 picture of one colour, at twelve pixels, so a distance that ignores the
picture's proportions shows; tex_coords there is within 2^-18 of the pixel's centre: twice 2^-20 for the triangle's 0
to 2, and the vertex shader's division. The exact values are the six formulas of the issue in rationals, the hue's
through HSL as ranga writes it, not as the shader does.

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
import gen_grid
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


def f32q(x):
    """The f32 nearest the float x, as an exact rational."""
    return Q(struct.unpack("<f", struct.pack("<f", x))[0])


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


# ── colour grading ───────────────────────────────────────────────────────────────────

GREY = [Q(299, 1000), Q(587, 1000), Q(114, 1000)]
MIDDLE = Q(128, 255)
KNEE_E, KNEE_D = Q("0.0031308"), Q("0.04045")


# (name, brightness, contrast, saturation, vibrance, hue in degrees)
GRADINGS = [("brightness", f32q(0.1), Q(1), Q(1), Q(0), Q(0)), ("contrast", Q(0), Q(3, 2), Q(1), Q(0), Q(0)),
            ("saturation", Q(0), Q(1), Q(1, 4), Q(0), Q(0)), ("vibrance", Q(0), Q(1), Q(1), Q(3, 4), Q(0)),
            ("hue 100", Q(0), Q(1), Q(1), Q(0), Q(100)), ("hue −400", Q(0), Q(1), Q(1), Q(0), Q(-400)),
            ("cut off", Q(1, 4), Q(4), Q(2), Q(-1, 2), Q(0)),
            ("cut off before the contrast", Q(1, 2), Q(1, 2), Q(1), Q(0), Q(0)),
            ("cut off below before the contrast", Q(-1, 2), Q(1, 2), Q(1), Q(0), Q(0)),
            ("cut off before the saturation", Q(0), Q(4), Q(1, 2), Q(0), Q(0)),
            ("cut off before the vibrance", Q(0), Q(1), f32q(2.1), Q(-1, 2), Q(0)),
            ("all", f32q(0.05), Q(5, 4), f32q(0.8), Q(1, 2), Q(30))]
ALL = GRADINGS[-1]
VIGNETTE = Q(3, 4)
SRGB_EXPOSURE = Q(1, 4)               # the sRGB target's scene: encoded, 1.5 would cut two channels off at 1
VW, VH = 32, 16
VPIX = [(0, 0), (31, 0), (0, 15), (31, 15), (15, 0), (16, 15), (0, 7), (31, 8), (15, 7), (16, 8), (8, 4), (23, 11)]


def _unit(a):
    return clamp(a, 0, 1)


def _side(a, bound):
    """1 when the whole of a lies above bound, 0 when none of it does; refused when undecided."""
    assert a.lo > bound.hi or a.hi < bound.lo, f"undecided at {float(bound.lo)}: {a}"
    return a.lo > bound.hi


def srgb_encode(x):
    if not _side(x, lit(KNEE_E)):
        return rnd(_mul(x, lit(Q("12.92"))))
    p = pow_(x, div(I(1), lit(Q("2.4"))))
    return sub(rnd(_mul(lit(Q("1.055")), p)), lit(Q("0.055")))


def srgb_decode(x):
    if not _side(x, lit(KNEE_D)):
        return div(x, lit(Q("12.92")))
    return pow_(div(add_all([x, lit(Q("0.055"))]), lit(Q("1.055"))), lit(Q("2.4")))


def _grey(c):
    return add_all([rnd(_mul(c[i], lit(GREY[i]))) for i in range(3)])


def _apart(c, s):
    y = _grey(c)
    return [_unit(add_all([y, rnd(_mul(s, sub(v, y)))])) for v in c]


def _order(c):
    """The channels' indices, largest first; refused unless the intervals decide it."""
    o = sorted(range(3), key=lambda i: -c[i].lo)
    assert c[o[0]].lo > c[o[1]].hi and c[o[1]].lo > c[o[2]].hi, f"undecided order: {c}"
    return o


def turned(c, sixths):
    o = _order(c)
    largest, rang = c[o[0]], sub(c[o[0]], c[o[2]])
    r, g, b = c
    h = [div(sub(g, b), rang), add_all([div(sub(b, r), rang), I(2)]), add_all([div(sub(r, g), rang), I(4)])][o[0]]
    out = []
    for n in (5, 3, 1):
        k = add_all([I(n), h, sixths])
        turns = {(v.numerator // v.denominator) for v in (div(k, I(6)).lo, div(k, I(6)).hi)}
        assert len(turns) == 1, f"undecided turn: {k}"
        w = sub(k, I(6 * turns.pop()))
        low = I(min(w.lo, 4 - w.hi), min(w.hi, 4 - w.lo))
        out.append(sub(largest, rnd(_mul(rang, _unit(rnd(low))))))
    return out


def grade(c, g, encodes=False, vignette=None):
    """postprocess.wgsl's `graded` of the colour intervals c; vignette the interval of (strength · d²)."""
    _, bright, contrast, sat, vib, hue = g
    c = [_unit(v) for v in c]
    if encodes:
        c = [srgb_encode(v) for v in c]
    c = [_unit(add_all([v, I(bright)])) for v in c]
    mid = div(I(128), I(255))
    c = [_unit(add_all([rnd(_mul(sub(v, mid), I(contrast))), mid])) for v in c]
    c = _apart(c, I(sat))
    largest = I(max(v.lo for v in c), max(v.hi for v in c))
    smallest = I(min(v.lo for v in c), min(v.hi for v in c))
    assert largest.lo > Q(1, 1000)
    strong = div(sub(largest, smallest), largest)
    c = _apart(c, add_all([I(1), rnd(_mul(I(vib), sub(I(1), strong)))]))
    if hue != 0:
        c = turned(c, rnd(I((hue % 360) / 60)))
    if vignette is not None:
        c = [_unit(rnd(_mul(v, sub(I(1), vignette)))) for v in c]
    return [srgb_decode(v) for v in c] if encodes else c


def _exact_hue(c, deg):
    """c turned by deg degrees through HSL (ranga's hsl_to_srgba and _c_hue_to_rgb, in rationals)."""
    mx, mn = max(c), min(c)
    l = (mx + mn) / 2
    if mx == mn:
        return c
    d = mx - mn
    s = d / (2 - mx - mn) if l > Q(1, 2) else d / (mx + mn)
    if mx == c[0]:
        h = (c[1] - c[2]) / d % 6
    elif mx == c[1]:
        h = (c[2] - c[0]) / d + 2
    else:
        h = (c[0] - c[1]) / d + 4
    h = (h * 60 + deg) % 360 / 360
    q = l * (1 + s) if l < Q(1, 2) else l + s - l * s
    p = 2 * l - q

    def one(t):
        t = t + 1 if t < 0 else t - 1 if t > 1 else t
        if t < Q(1, 6):
            return p + (q - p) * 6 * t
        if t < Q(1, 2):
            return q
        return p + (q - p) * (Q(2, 3) - t) * 6 if t < Q(2, 3) else p
    return [one(h + Q(1, 3)), one(h), one(h - Q(1, 3))]


def exact_grade(c, g, vignette=Q(0)):
    """The issue's six formulas, one after the other, each cut off to 0..1, in rationals."""
    cut = lambda c: [min(max(v, Q(0)), Q(1)) for v in c]
    _, bright, contrast, sat, vib, hue = g
    c = cut([v + bright for v in cut(c)])
    c = cut([(v - MIDDLE) * contrast + MIDDLE for v in c])
    y = sum(v * w for v, w in zip(c, GREY))
    c = cut([y + sat * (v - y) for v in c])
    y = sum(v * w for v, w in zip(c, GREY))
    s = 1 + vib * (1 - ((max(c) - min(c)) / max(c) if max(c) > 0 else 0))
    c = cut([y + s * (v - y) for v in c])
    c = cut(_exact_hue(c, hue))
    return cut([v * (1 - vignette) for v in c])


def _exact_encode(q):
    """sRGB(q) in 60 digits, as a rational."""
    return q * Q("12.92") if q <= KNEE_E else Q("1.055") * _dpow(q, Q(5, 12)) - Q("0.055")


def graded_bytes(problems):
    """The five at once, at SRGB_EXPOSURE, into an sRGB target: per region and channel the bytes a store may
    write, and the exact value."""
    out = []
    for region, c in ((1, C1), (2, C2)):
        got = grade(tone(sampled(c), SRGB_EXPOSURE, False), ALL, encodes=True)
        exact = exact_grade([_exact_encode(v) for v in exact_tone(c, SRGB_EXPOSURE, False)], ALL)
        row = []
        for ch in range(3):
            lo, hi = gen_grid.byte_range(got[ch].lo, got[ch].hi, problems, f"graded sRGB region {region} channel {ch}")
            if not lo <= round(exact[ch] * 255) <= hi or hi - lo > 1:
                problems.append(f"graded sRGB region {region} channel {ch}: exact {float(exact[ch] * 255)}, [{lo}, {hi}]")
            row.append((lo, hi, exact[ch] * 255))
        out.append(row)
    return out


def vignetted(problems):
    """The vignette's pixels on the VW × VH picture of C1: (x, y, the f16 ranges, the exact values)."""
    out = []
    none = ("vignette", Q(0), Q(1), Q(1), Q(0), Q(0))
    slack = Q(1, 2 ** 18)
    for x, y in VPIX:
        off = []
        for v, n in ((x, VW), (y, VH)):
            t = widen(I(Q(2 * v + 1, 2 * n)), slack)
            off.append(rnd(_mul(sub(t, I(Q(1, 2))), I(n))))
        sq = [rnd(I(Q(0) if o.lo <= 0 <= o.hi else min(o.lo ** 2, o.hi ** 2), max(o.lo ** 2, o.hi ** 2))) for o in off]
        d2 = div(rnd(_mul(I(4), add_all(sq))), I(VW * VW + VH * VH))
        got = [stored(v) for v in grade(tone(sampled(C1), EXPOSURE, False), none, vignette=rnd(_mul(I(VIGNETTE), d2)))]
        e2 = Q((2 * x + 1 - VW) ** 2 + (2 * y + 1 - VH) ** 2, VW * VW + VH * VH)
        exact = exact_grade(exact_tone(C1, EXPOSURE, False), none, VIGNETTE * e2)
        for ch in range(3):
            lo, hi = got[ch]
            if not lo <= exact[ch] <= hi or (hi - lo) / ulp16(hi) > 6:
                problems.append(f"vignette pixel {x}, {y} channel {ch}: exact {float(exact[ch])}, [{float(lo)}, {float(hi)}]")
        out.append((x, y, got, exact))
    return out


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
        for g in GRADINGS:
            put(f"graded: {g[0]}", region, [stored(v) for v in grade(tone(sampled(c), EXPOSURE, False), g)],
                exact_grade(exact_tone(c, EXPOSURE, False), g))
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


NAMES = ["reinhard", "aces", "composite", "bright", "temp", "output", "ssao"] + [f"graded: {g[0]}" for g in GRADINGS]


# ── particles ────────────────────────────────────────────────────────────────────────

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
              "# plane, the same in both regions, 7 + k the grading gpo_grading's k says) in region r (1 or 2) into out, 8 words:",
              "# the f16 range (lo, hi) of r, g, b, a.",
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


def render_grading(rows, pixels):
    lines = [f"# The grading k (0 to {len(GRADINGS) - 1}; scene 7 + k of gpo_range) into out, 6 words (f32 bits): brightness, contrast,",
             "# saturation, vibrance, the hue's turn in degrees, and no vignette.",
             "fn gpo_grading(k, out) {",
             "    store64(out + 40, 0);"]
    for k, g in enumerate(GRADINGS):
        lines.append(f"    if (k == {k}) {{")
        lines.append(f"        # {g[0]}")
        for i, v in enumerate(g[1:]):
            lines.append(f"        store64(out + {i * 8}, 0x{f32b(v):08X});")
        lines += ["        return out;", "    }"]
    lines += ["    return 0;", "}", "",
              f"# The bytes (lo, hi) of r, g, b in region r (1 or 2) with grading {len(GRADINGS) - 1} at exposure {float(SRGB_EXPOSURE)} into an sRGB target,",
              "# into out, 6 words.",
              "fn gpo_graded_bytes(r, out) {"]
    for region, row in enumerate(rows, 1):
        lines.append(f"    if (r == {region}) {{")
        lines.append("        # exact " + ", ".join(f"{float(e):.6g}" for _, _, e in row))
        for ch, (lo, hi, _) in enumerate(row):
            lines.append(f"        store64(out + {ch * 16}, {lo});")
            lines.append(f"        store64(out + {ch * 16 + 8}, {hi});")
        lines += ["        return out;", "    }"]
    lines += ["    return 0;", "}", "",
              f"# The vignette ({float(VIGNETTE)}) on a {VW} × {VH} picture of C1 at exposure 1.5: pixel k (0 to {len(pixels) - 1}) into out, 8 words: x, y,",
              "# and the f16 range (lo, hi) of r, g, b.",
              "fn gpo_vignetted(k, out) {"]
    for k, (x, y, got, exact) in enumerate(pixels):
        lines.append(f"    if (k == {k}) {{")
        lines.append("        # exact " + ", ".join(f"{float(e):.7g}" for e in exact))
        lines.append(f"        store64(out, {x});")
        lines.append(f"        store64(out + 8, {y});")
        for ch, (lo, hi) in enumerate(got):
            lines.append(f"        store64(out + {16 + ch * 16}, 0x{f16_bits(lo):04X});")
            lines.append(f"        store64(out + {24 + ch * 16}, 0x{f16_bits(hi):04X});")
        lines += ["        return out;", "    }"]
    lines += ["    return 0;", "}", ""]
    return "\n".join(lines)


def main():
    out, problems = scenes()
    rows, pixels = graded_bytes(problems), vignetted(problems)
    damp, pranges, pproblems = particles()
    problems += pproblems
    for p in problems:
        print("gen_post:", p)
    if problems:
        return 1
    text = render(out) + "\n" + render_grading(rows, pixels) + "\n" + render_particles(damp, pranges)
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
