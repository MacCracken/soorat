#!/usr/bin/env python3
"""Class G's lit scenes (ADR 0003 #7, M6 part b): the f16 values a conforming device may write for each lit case of
tests/gpu_lit.cyr, derived, never measured. Writes tests/lit_cases.cyr.

    python3 -I -B scripts/oracle/gen_lit.py .           # write tests/lit_cases.cyr
    python3 -I -B scripts/oracle/gen_lit.py . --check   # exit 1 if it is stale or a self-check fails

**The scene.** A quad over the whole rgba16float target (NDC corners (±1, ±1), z ½, counter-clockwise), drawn by the
mesh pipeline with pbr.wgsl (Rust's, verbatim): every vertex the same normal, colour (1, 1, 1, 1) and uv (0, 0); a 1 × 1
white material texture, sampled nearest; the camera's view_proj and model the identity, its normal-matrix rows the
identity's, camera_pos (0, 0, 2^40); one directional light; the ambient intensity 0, so the image-based lighting
(black textures) is a finite value times an exact 0; the shadow pass's light_view_proj all zero, so every shadow
coordinate's w is 0 and `sample_shadow` returns 1 at once; the target cleared to (0, 0, 0, 0).

**What governs each step** (ADR 0003 #7; the specifications' sources, 2026-12-03):
- **The shader's arithmetic**: WGSL's accuracy table, f32. `+ - *` and negation, `max`, `min`, `clamp`: correctly
  rounded, which WGSL defines as either neighbouring f32 (it sets no rounding mode). `x / y`: 2.5 ULP. `inverseSqrt`:
  2 ULP; `sqrt` inherited from `1.0 / inverseSqrt(x)`; `length` from `sqrt(dot(x, x))`; `normalize` from `x / length(x)`;
  `dot` from the sum of the products; `mix(x, y, z)` from `x * (1.0 - z) + y * z`; `pow(x, y)` from `exp2(y * log2(x))`;
  `log2`: absolute 2^-21 on [0.5, 2], else 3 ULP; `exp2`: 3 + 2|x| ULP. A literal (PI, 1e-7, 0.04, 0.001) is its value
  rounded to either neighbouring f32. An implementation may reassociate: so a chain of products and quotients is
  bounded by its exact value times (1 ± 2^-23) per product and (1 ± 2.5·2^-23) per quotient, and a sum of n terms by
  (n − 1) ULPs of the sum of their magnitudes, whatever the order; fusion is allowed only where at least as accurate.
  Flushing subnormals can't arise: every value here is 0 exactly or above 2^-60. ULP(x) is taken as 2^(⌊log2 |x|⌋ − 23),
  never below WGSL's definition.
- **Interpolated vertex outputs**: unbounded by WebGPU and Vulkan. The one stated assumption (the maintainer's call,
  2026-12-03): each component lies within 2^-20 · (its largest magnitude over the triangle's vertices) of the exact
  barycentric value. Here the normal, colour and uv are the same at every vertex, the shadow coordinates exactly 0, and
  the world position enters the shading only through v = normalize(camera_pos − p), whose x and y it moves by 2^-40.
- **The texture**: Vulkan's unorm rule, a texel byte c reads as c/(2^b − 1); 255 is 1.0 (nearest, one texel).
- **Blending and the store** (rgba16float, ALPHA_BLENDING over a zero destination): Vulkan's fixed-function rules
  1·x = x, x·0 = 0, x + 0 = x make dst·(1 − a) vanish and the alpha a; the colour's src·a is computed at no less than
  the destination's precision (one f16 ULP at most), and the store rounds to either neighbouring f16.

The derivation is an interval evaluation of pbr.wgsl's path through `fs_main` for these inputs, each operation widened
by its rule: the accepted f16 values per channel are every f16 a device obeying those rules may store. Each case also
carries the formula's exact value at the quad's centre (inputs exact, PI and the literals exact, real arithmetic), which
the accepted range must hold. Stdlib only.
"""
import math
import os
import struct
import sys
from decimal import Decimal, getcontext
from fractions import Fraction as Q

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else ".")
CHECK = "--check" in sys.argv
OUT = os.path.join(ROOT, "tests", "lit_cases.cyr")   # not tests/gpu_*.cyr: scripts/gpu_test.sh runs those as programs

getcontext().prec = 80
_PAD = Q(1, 10 ** 70)                     # outward padding of every Decimal root, log and exponential (relative)
DELTA = Q(1, 2 ** 20)                     # the interpolation assumption
U32 = Q(1, 2 ** 23)


# ── f32 and f16 grids (exact) ─────────────────────────────────────────────────────────

def f32(x):
    """The f32 nearest the float x."""
    return struct.unpack("<f", struct.pack("<f", x))[0]


def bits32(x):
    return struct.unpack("<I", struct.pack("<f", x))[0]


def _grid_down(q, mant, emin):
    """The largest binary float with `mant` fraction bits and least normal exponent emin that is ≤ q (q finite)."""
    if q == 0:
        return Q(0)
    if q < 0:
        return -_grid_up(-q, mant, emin)
    e = q.numerator.bit_length() - q.denominator.bit_length()
    if Q(2) ** e > q:
        e -= 1
    e = max(e, emin)
    step = Q(2) ** (e - mant)
    return (q // step) * step


def _grid_up(q, mant, emin):
    if q == 0:
        return Q(0)
    if q < 0:
        return -_grid_down(-q, mant, emin)
    d = _grid_down(q, mant, emin)
    if d == q:
        return d
    e = q.numerator.bit_length() - q.denominator.bit_length()
    if Q(2) ** e > q:
        e -= 1
    e = max(e, emin)
    return d + Q(2) ** (e - mant)


def f32_down(q):
    return _grid_down(q, 23, -126)


def f32_up(q):
    return _grid_up(q, 23, -126)


def f16_down(q):
    return _grid_down(q, 10, -14)


def f16_up(q):
    return _grid_up(q, 10, -14)


def ulp_of(q, mant, emin):
    """2^(⌊log2 |q|⌋ − mant), at least the subnormal spacing: never below WGSL's ULP(q)."""
    q = abs(q)
    if q == 0:
        return Q(2) ** (emin - mant)
    e = q.numerator.bit_length() - q.denominator.bit_length()
    if Q(2) ** e > q:
        e -= 1
    return Q(2) ** (max(e, emin) - mant)


def ulp32(q):
    return ulp_of(q, 23, -126)


def ulp16(q):
    return ulp_of(q, 10, -14)


def f16_bits(q):
    """The binary16 bits of the f16 value q (exact, finite)."""
    return struct.unpack("<H", struct.pack("<e", float(q)))[0]


# ── intervals ────────────────────────────────────────────────────────────────────────

class I:
    """A closed interval [lo, hi] of exact rationals."""
    def __init__(self, lo, hi=None):
        self.lo = Q(lo)
        self.hi = Q(lo if hi is None else hi)
        assert self.lo <= self.hi, (self.lo, self.hi)

    def mag(self):
        return max(abs(self.lo), abs(self.hi))

    def zero(self):
        return self.lo == 0 and self.hi == 0

    def __repr__(self):
        return f"[{float(self.lo):.9g}, {float(self.hi):.9g}]"


def rnd(a):
    """Either neighbouring f32 of every value in a (WGSL's correctly rounded)."""
    return I(f32_down(a.lo), f32_up(a.hi))


def widen(a, e):
    return I(a.lo - e, a.hi + e)


def lit(x):
    """A WGSL f32 literal written as the decimal (or exact) x: either neighbouring f32."""
    return rnd(I(x, x))


def lit_pi():
    """PI = 3.14159265358979323846 written as an f32 constant: either neighbour of that decimal."""
    return lit(Q("3.14159265358979323846"))


def _mul(a, b):
    p = [a.lo * b.lo, a.lo * b.hi, a.hi * b.lo, a.hi * b.hi]
    return I(min(p), max(p))


def _recip(b):
    assert b.lo > 0 or b.hi < 0, f"division by an interval holding 0: {b}"
    return I(1 / b.hi, 1 / b.lo)


def _scale_rel(a, k_mul, k_div):
    """a widened relatively for k_mul faithful products and k_div 2.5-ULP quotients (any order)."""
    if a.zero():
        return a
    assert a.lo > 0 or a.hi < 0 or a.mag() > Q(1, 2 ** 60), a
    f = (1 + U32) ** k_mul * (1 + Q(5, 2) * U32) ** k_div
    lo = a.lo / f if a.lo > 0 else a.lo * f
    hi = a.hi * f if a.hi > 0 else a.hi / f
    return I(lo, hi)


def chain(factors, divisors=()):
    """Π factors / Π divisors as one reassociable chain of products and quotients."""
    v = I(1)
    for f in factors:
        v = _mul(v, f)
    for d in divisors:
        v = _mul(v, _recip(d))
    if v.zero():
        return v
    return rnd(_scale_rel(v, max(len(factors) - 1, 0), len(divisors)))


def add_all(terms):
    """Σ terms as one reassociable sum: exact, then (n − 1) ULPs of Σ|t| (exact zeros dropped: x + 0 = x)."""
    terms = [t for t in terms if not t.zero()]
    if not terms:
        return I(0)
    v = I(sum(t.lo for t in terms), sum(t.hi for t in terms))
    if len(terms) == 1:
        return terms[0]
    s = sum(t.mag() for t in terms)
    return rnd(widen(v, (len(terms) - 1) * ulp32(s)))


def sub(a, b):
    return add_all([a, I(-b.hi, -b.lo)])


def neg(a):
    return I(-a.hi, -a.lo)


def vmax(a, b):
    return I(max(a.lo, b.lo), max(a.hi, b.hi))


def clamp(a, lo, hi):
    return I(min(max(a.lo, lo), hi), min(max(a.hi, lo), hi))


def div(a, b):
    """x / y: 2.5 ULP (|y| within [2^-126, 2^126] here)."""
    assert b.mag() < Q(2) ** 126 and min(abs(b.lo), abs(b.hi)) > Q(2) ** -126
    v = _mul(a, _recip(b))
    return rnd(widen(v, Q(5, 2) * ulp32(v.mag())))


def _dsqrt(q, up):
    d = (Decimal(q.numerator) / Decimal(q.denominator)).sqrt()
    r = Q(d)
    return r * (1 + _PAD) if up else r * (1 - _PAD)


def inverse_sqrt(a):
    """inverseSqrt: 2 ULP."""
    assert a.lo > 0
    v = I(1 / _dsqrt(a.hi, True), 1 / _dsqrt(a.lo, False))
    return rnd(widen(v, 2 * ulp32(v.mag())))


def sqrt(a):
    """Inherited from 1.0 / inverseSqrt(x)."""
    return div(I(1), inverse_sqrt(a))


def dot(a, b):
    return add_all([rnd(_mul(x, y)) for x, y in zip(a, b)])


def length(a):
    return sqrt(dot(a, a))


def normalize(a):
    n = length(a)
    return [div(x, n) for x in a]


_LN2 = Decimal(2).ln()


def _dlog2(q, up):
    d = (Decimal(q.numerator) / Decimal(q.denominator)).ln() / _LN2
    r = Q(d)
    return r + abs(r) * _PAD + (_PAD if r == 0 else 0) if up else r - abs(r) * _PAD - (_PAD if r == 0 else 0)


def log2(a):
    """log2: absolute 2^-21 on [0.5, 2], else 3 ULP (the wider where a straddles)."""
    assert a.lo > 0
    v = I(_dlog2(a.lo, False), _dlog2(a.hi, True))
    e = Q(0)
    if a.lo <= 2 and a.hi >= Q(1, 2):
        e = max(e, Q(1, 2 ** 21))
    if a.lo < Q(1, 2) or a.hi > 2:
        e = max(e, 3 * ulp32(v.mag()))
    return rnd(widen(v, e))


def _dexp2(q, up):
    d = (Decimal(q.numerator) / Decimal(q.denominator) * _LN2).exp()
    r = Q(d)
    return r * (1 + _PAD) if up else r * (1 - _PAD)


def exp2(a):
    """exp2: 3 + 2|x| ULP."""
    v = I(_dexp2(a.lo, False), _dexp2(a.hi, True))
    return rnd(widen(v, (3 + 2 * a.mag()) * ulp32(v.mag())))


def pow_(x, y):
    """Inherited from exp2(y * log2(x))."""
    return exp2(rnd(_mul(y, log2(x))))


def mix(x, y, z):
    """Inherited from x * (1.0 - z) + y * z."""
    return add_all([rnd(_mul(x, sub(I(1), z))), rnd(_mul(y, z))])


# ── pbr.wgsl's lit path ──────────────────────────────────────────────────────────────

def vertex_normal(n):
    """vs_main's world_normal at a vertex: normalize(dot(row_i, n)) with the identity's rows (1·n_i exact, the zero
    products dropped), the same at every vertex."""
    return normalize([I(c) for c in n])


def interpolated(vals):
    """A vertex output equal at every vertex, interpolated: each component within 2^-20 of its magnitude."""
    return [widen(v, DELTA * v.mag()) for v in vals]


def fs_lit(case):
    """The fragment shader's output (r, g, b, a) intervals for one case (see the module docstring)."""
    m, r = I(case["metallic"]), I(case["roughness"])
    factor = [I(x) for x in case["factor"]]
    light_dir = [I(x) for x in case["light_dir"]]
    light_ci = [I(x) for x in case["light_color"]] + [I(case["intensity"])]
    n_in = interpolated(vertex_normal(case["normal"]))
    p_in = [widen(I(-1, 1), DELTA), widen(I(-1, 1), DELTA), widen(I(Q(1, 2)), DELTA * Q(1, 2))]
    colour = interpolated([I(1), I(1), I(1), I(1)])
    cam = [I(0), I(0), I(Q(2) ** 40)]
    # base_color = tex_color * in.color * material.base_color_factor (tex_color = 1.0: one white texel).
    base = [chain([I(1), colour[k], factor[k]]) for k in range(4)]
    albedo = base[:3]
    rough = vmax(r, lit(Q("0.04")))
    n = normalize(n_in)
    v = normalize([sub(cam[k], p_in[k]) for k in range(3)])
    n_dot_v = vmax(dot(n, v), lit(Q("0.001")))
    f0 = [mix(lit(Q("0.04")), albedo[k], m) for k in range(3)]
    # The image-based-lighting term is multiplied by ambient.a = 0: its value only has to be finite, which needs
    # pow(1 − clamp(n_dot_v), 5) away from log2(0).
    assert n_dot_v.hi < 1, f"n·v may reach 1 (pow(0, 5) leaves the finite range): {n_dot_v}"
    # compute_light_contribution, directional: l = −normalize(direction), attenuation 1.
    l = [neg(x) for x in normalize(light_dir)]
    h = normalize([add_all([v[k], l[k]]) for k in range(3)])
    n_dot_l = vmax(dot(n, l), I(0))
    n_dot_h = vmax(dot(n, h), I(0))
    h_dot_v = vmax(dot(h, v), I(0))
    assert n_dot_l.lo > 0 and h_dot_v.hi < 1, (n_dot_l, h_dot_v)   # lit, and pow(1 − h·v, 5) finite
    # distribution_ggx
    a = chain([rough, rough])
    a2 = chain([a, a])
    ndh = clamp(n_dot_h, 0, 1)
    denom = add_all([chain([ndh, ndh, sub(a2, I(1))]), I(1)])
    d = div(a2, add_all([chain([lit_pi(), denom, denom]), lit(Q("1e-7"))]))
    # fresnel_schlick
    ct = clamp(h_dot_v, 0, 1)
    pw = pow_(sub(I(1), ct), I(5))
    f = [add_all([f0[k], rnd(_mul(sub(I(1), f0[k]), pw))]) for k in range(3)]
    # geometry_smith
    rr = add_all([rough, I(1)])
    kk = chain([rr, rr], [I(8)])

    def ggx(x):
        nd = clamp(x, 0, 1)
        return div(nd, add_all([chain([nd, sub(I(1), kk)]), kk, lit(Q("1e-7"))]))

    g = chain([ggx(n_dot_v), ggx(n_dot_l)])
    spec_den = vmax(chain([I(4), n_dot_v, n_dot_l]), lit(Q("0.001")))
    specular = [chain([d, g, f[k]], [spec_den]) for k in range(3)]
    k_d = [chain([sub(I(1), f[k]), sub(I(1), m)]) for k in range(3)]
    diffuse = [chain([k_d[k], albedo[k]], [lit_pi()]) for k in range(3)]
    radiance = [chain([light_ci[k], light_ci[3], I(1)]) for k in range(3)]
    out = [chain([add_all([diffuse[k], specular[k]]), radiance[k], n_dot_l]) for k in range(3)]
    # × sample_shadow (1.0 exactly), + vec3(0) and + ambient_ibl (0): exact.
    return out + [base[3]]


def accepted(case):
    """The f16 values each channel may hold after blending over (0, 0, 0, 0) and the store: (lo, hi) per channel."""
    o = fs_lit(case)
    a = o[3]
    res = []
    for c in o[:3]:
        p = _mul(c, a)                                        # src · a, at no less than f16's precision
        p = widen(p, ulp16(p.mag()))
        res.append((f16_down(p.lo), f16_up(p.hi)))
    res.append((f16_down(a.lo), f16_up(a.hi)))                # a·1 + 0·(1 − a) = a, then stored
    return res


# ── the formula exactly, at the quad's centre ───────────────────────────────────────

def exact_centre(case):
    """The shading formula in exact real arithmetic (80-digit Decimal) at p = (0, 0, ½), inputs exact, π and the
    literals exact: the reference the accepted range must hold."""
    D = Decimal
    pi = D("3.14159265358979323846264338327950288419716939937510582097494459230781640628620899")

    def nrm(v):
        s = sum(x * x for x in v).sqrt()
        return [x / s for x in v]

    def dt(a, b):
        return sum(x * y for x, y in zip(a, b))

    n = nrm(nrm([D(x) for x in case["normal"]]))
    v = nrm([D(0), D(0), D(2) ** 40 - D("0.5")])
    l = [-x for x in nrm([D(x) for x in case["light_dir"]])]
    h = nrm([v[k] + l[k] for k in range(3)])
    rough = max(D(case["roughness"]), D("0.04"))
    m = D(case["metallic"])
    albedo = [D(x) for x in case["factor"][:3]]
    ndv = max(dt(n, v), D("0.001"))
    ndl, ndh, hdv = max(dt(n, l), D(0)), max(dt(n, h), D(0)), max(dt(h, v), D(0))
    a2 = (rough * rough) ** 2
    denom = ndh * ndh * (a2 - 1) + 1
    d = a2 / (pi * denom * denom + D("1e-7"))
    kk = (rough + 1) ** 2 / 8

    def ggx(x):
        return x / (x * (1 - kk) + kk + D("1e-7"))

    g = ggx(ndv) * ggx(ndl)
    fpow = (1 - hdv) ** 5
    out = []
    for k in range(3):
        f0 = D("0.04") * (1 - m) + albedo[k] * m
        f = f0 + (1 - f0) * fpow
        spec = d * g * f / max(4 * ndv * ndl, D("0.001"))
        diff = (1 - f) * (1 - m) * albedo[k] / pi
        out.append((diff + spec) * D(case["light_color"][k]) * D(case["intensity"]) * ndl)
    return out + [D(case["factor"][3])]


# ── a plain f32 run of the shader (a self-check) ─────────────────────────────────────

def f32_run(case, p):
    """pbr.wgsl's lit path in f32, round to nearest, in the written order, at world position p: one conforming
    evaluation, which the accepted ranges must hold (a check on the interval evaluator, not a reference)."""
    r = f32

    def nrm(v):
        s = r(r(r(v[0] * v[0]) + r(v[1] * v[1])) + r(v[2] * v[2]))
        inv = r(1.0 / math.sqrt(s))
        ln = r(1.0 / inv)
        return [r(x / ln) for x in v]

    def dt(a, b):
        return r(r(r(a[0] * b[0]) + r(a[1] * b[1])) + r(a[2] * b[2]))

    def pw(x, y):
        return r(2.0 ** r(y * r(math.log2(x))))

    PI = r(3.14159265358979323846)
    n = nrm(nrm(case["normal"]))
    v = nrm([r(0.0 - p[0]), r(0.0 - p[1]), r(2.0 ** 40 - p[2])])
    m = case["metallic"]
    rough = max(case["roughness"], r(0.04))
    albedo = [r(r(1.0 * 1.0) * x) for x in case["factor"][:3]]
    ndv = max(dt(n, v), r(0.001))
    l = [-x for x in nrm(case["light_dir"])]
    h = nrm([r(v[k] + l[k]) for k in range(3)])
    ndl, ndh, hdv = max(dt(n, l), 0.0), max(dt(n, h), 0.0), max(dt(h, v), 0.0)
    a = r(rough * rough)
    a2 = r(a * a)
    dn = r(r(r(ndh * ndh) * r(a2 - 1.0)) + 1.0)
    d = r(a2 / r(r(r(PI * dn) * dn) + r(1e-7)))
    fp = pw(r(1.0 - min(max(hdv, 0.0), 1.0)), 5.0)
    rr = r(rough + 1.0)
    kk = r(r(rr * rr) / 8.0)

    def ggx(x):
        return r(x / r(r(r(x * r(1.0 - kk)) + kk) + r(1e-7)))

    g = r(ggx(ndv) * ggx(ndl))
    out = []
    for k in range(3):
        f0 = r(r(r(0.04) * r(1.0 - m)) + r(albedo[k] * m))
        f = r(f0 + r(r(1.0 - f0) * fp))
        spec = r(r(r(d * g) * f) / max(r(r(4.0 * ndv) * ndl), r(0.001)))
        diff = r(r(r(r(1.0 - f) * r(1.0 - m)) * albedo[k]) / PI)
        rad = r(r(case["light_color"][k] * case["intensity"]) * 1.0)
        out.append(r(r(r(diff + spec) * rad) * ndl))
    return out


# ── the cases ────────────────────────────────────────────────────────────────────────

def _c(**kw):
    """A case with every value made an f32 (as the test uploads it)."""
    out = {}
    for k, v in kw.items():
        if isinstance(v, str):
            out[k] = v
        else:
            out[k] = [f32(x) for x in v] if isinstance(v, (list, tuple)) else f32(v)
    return out


CASES = [
    _c(name="dielectric, rough", metallic=0.0, roughness=0.5, factor=[0.8, 0.6, 0.4, 1.0], normal=[0.0, 0.6, 0.8],
       light_dir=[-0.3, -0.5, -1.0], light_color=[1.0, 1.0, 1.0], intensity=2.0),
    _c(name="metal, smooth", metallic=1.0, roughness=0.25, factor=[0.95, 0.64, 0.54, 1.0], normal=[0.0, 0.6, 0.8],
       light_dir=[0.2, -0.4, -1.0], light_color=[1.0, 0.9, 0.8], intensity=3.0),
    _c(name="half metal, very rough", metallic=0.5, roughness=0.75, factor=[0.3, 0.7, 0.5, 1.0], normal=[0.3, 0.2, 0.9],
       light_dir=[-0.6, 0.1, -0.8], light_color=[0.6, 0.8, 1.0], intensity=1.5),
    _c(name="grazing: h·v ½, so Fresnel's (1 − h·v)^5 counts", metallic=0.0, roughness=0.3,
       factor=[0.5, 0.5, 0.5, 1.0], normal=[0.7, 0.2, 0.68], light_dir=[-0.8660254, 0.0, 0.5],
       light_color=[1.0, 1.0, 1.0], intensity=4.0),
    _c(name="roughness under the 0.04 floor", metallic=0.0, roughness=0.01, factor=[0.9, 0.9, 0.9, 1.0],
       normal=[0.1, 0.2, 0.9], light_dir=[-0.1, -0.2, -1.0], light_color=[1.0, 1.0, 1.0], intensity=1.0),
]


def derive():
    """Each case's accepted f16 ranges and exact centre value; problems if a range misses its exact value or is too
    wide to test anything (more than 6 f16 values)."""
    rows, problems = [], []
    for k, case in enumerate(CASES):
        acc = accepted(case)
        ex = exact_centre(case)
        for ch, ((lo, hi), e) in enumerate(zip(acc, ex)):
            eq = Q(e)
            if not lo <= eq <= hi:
                problems.append(f"case {k} channel {ch}: exact {float(eq)} outside [{float(lo)}, {float(hi)}]")
            span = (hi - lo) / ulp16(hi)
            if span > 6:
                problems.append(f"case {k} channel {ch}: {float(span)} f16 ULPs accepted, too wide")
        for p in ((-1.0, -1.0, 0.5), (1.0, 1.0, 0.5), (-1.0, 1.0, 0.5), (0.0, 0.0, 0.5)):
            for ch, x in enumerate(f32_run(case, p)):
                lo, hi = acc[ch]
                if not lo <= Q(x) <= hi:
                    problems.append(f"case {k} channel {ch}: a plain f32 run at {p} gives {x}, outside "
                                    f"[{float(lo)}, {float(hi)}]")
        rows.append((case, acc, ex))
    return rows, problems


def render(rows):
    out = ["# lit_cases.cyr — generated by scripts/oracle/gen_lit.py; do not edit (regenerate: python3 -I -B",
           "# scripts/oracle/gen_lit.py .). Each lit case of tests/gpu_lit.cyr: its inputs as f32 bits and the f16 values",
           "# (bits, inclusive) each channel may hold, derived from WGSL's and Vulkan's rules (see the script's docstring).",
           "",
           "# The number of cases.",
           "fn gli_count(): i64 {",
           f"    return {len(rows)};",
           "}",
           "",
           "# Case k into out (16 words of f32 bits, then 8 of f16 bits): metallic, roughness, factor (4), normal (3),",
           "# light direction (3), light colour (3), intensity; the accepted f16 range of r, g, b, a (lo, hi each).",
           "fn gli_case(k, out) {"]
    for k, (case, acc, ex) in enumerate(rows):
        vals = ([case["metallic"], case["roughness"]] + case["factor"] + case["normal"] + case["light_dir"]
                + case["light_color"] + [case["intensity"]])
        out.append(f"    if (k == {k}) {{")
        out.append(f"        # {case['name']}")
        out.append("        # exact value at the centre (r, g, b, a): " + ", ".join(f"{float(e):.7g}" for e in ex))
        for i, x in enumerate(vals):
            out.append(f"        store64(out + {i * 8}, 0x{bits32(x):08X});")
        for ch, (lo, hi) in enumerate(acc):
            out.append(f"        store64(out + {(16 + 2 * ch) * 8}, 0x{f16_bits(lo):04X});")
            out.append(f"        store64(out + {(17 + 2 * ch) * 8}, 0x{f16_bits(hi):04X});")
        out.append("        return out;")
        out.append("    }")
    out += ["    return 0;", "}", ""]
    return "\n".join(out)


def main():
    rows, problems = derive()
    text = render(rows)
    for p in problems:
        print("gen_lit:", p)
    if problems:
        return 1
    if CHECK:
        with open(OUT, encoding="utf-8") as f:
            if f.read() != text:
                print(f"gen_lit: {os.path.relpath(OUT, ROOT)} is stale (run without --check)")
                return 1
        print(f"gen_lit: ok ({len(rows)} cases, every exact value inside its accepted range)")
        return 0
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"gen_lit: wrote {os.path.relpath(OUT, ROOT)} ({len(rows)} cases)")
    for case, acc, ex in rows:
        print(f"  {case['name']}:", "  ".join(f"[{float(lo):.6g}, {float(hi):.6g}]∋{float(e):.6g}"
                                               for (lo, hi), e in zip(acc, ex)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
